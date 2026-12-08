"""
Export the Phase 3 hero district to the real-time (three.js) scene (bpy).

    python export3.py BLEND TERRAIN_DIR TEX_DIR OUT_DIR

Unlike the Phase 2 comparison export (which reduced every material to one flat value), this keeps what the offline
scene is made of, in forms a browser can draw:

- geometry: plaza, museum, the six signature towers, Phase 2 supporting buildings and residences, terrain (18 m
  grid). The museum shell (marching cubes, ~0.8 M triangles) is decimated to ~0.15 M; everything else is exported
  as built. Box-projected UVs in metres are kept, so the same tiling holds in both renderers.
- materials: every material is written to `materials.json` as a recipe: the ambientCG texture set (CC0) and tile
  size, tint, roughness offset, normal strength, metalness, coat, emission; glass as tint and normal-incidence
  reflectance; lit interiors as a ceiling emitter whose on/off pattern is computed per bay in the shader; water as
  a planar reflector. The GLB carries plain stub materials with the same names; the page rebuilds the real ones.
- textures: the ambientCG maps, downsized (colour 1024 px, normal and roughness 512 px), shared by all materials.
- planting: instanced, not merged. Each prototype (Poly Haven, CC0) is decimated and exported once; the points
  (position, rotation, scale) go to `instances.bin`. Phase 2 hillside shrubs and grasses (~1 M points) are left out:
  only trees and the plaza planting are drawn.
- sky: the same photograph as Cycles, resampled into three.js's equirectangular convention with the same rotation,
  in two versions as in Cycles: with the sun (the visible background) and without it (image-based lighting), plus
  the sun lamp's direction, irradiance and colour for a directional light.
"""
from __future__ import annotations

import json
import math
import os
import struct
import sys

import bpy
import numpy as np
from mathutils import Euler, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "city2"))
import geom as G  # noqa: E402
import export_web as EW  # noqa: E402

KEEP = ("plaza", "plaza3", "museum3", "towers3", "downtown", "residences")
# Phase 2 instancers drawn in real time, with a cap (points nearest the hero axis first)
INSTANCERS = {"trees_j": 2000, "trees_i": 2000, "veg_island_tree_03": 1500, "grove_trees": None,
              "plaza_proto_grass_medium_02": None, "plaza_proto_shrub_04": None,
              "plaza_proto_crystalline_iceplant": None, "SIG_garden_plants_0": None, "SIG_garden_plants_1": None}
PROTO_TRIS = {"tree": 6000, "default": 900}
REGION = dict(a=(-200.0, 1500.0), s=(-450.0, 650.0))

GLASS = {"glass_low_iron": 0.05, "glass_blue_grey": 0.14, "glass_silver": 0.30, "glass_bronze": 0.12,
         "glass_green": 0.09, "glass_frit": 0.08, "glass_atrium": 0.04}


def b2t(p):
    return [float(p[0]), float(p[2]), float(-p[1])]


# ---------------------------------------------------------------- materials
def _node(nt, kind):
    return [n for n in nt.nodes if n.type == kind]


def recipe(m):
    """A three.js material recipe from a Phase 3 (mats3) or Phase 2 material."""
    name = m.name
    base = name.split(".")[0]
    if base in GLASS:
        tr = _node(m.node_tree, "BSDF_TRANSPARENT")
        tint = list(tr[0].inputs["Color"].default_value)[:3] if tr else [0.8, 0.85, 0.85]
        return dict(kind="glass", tint=tint, f0=GLASS[base], frit=base == "glass_frit")
    if base.startswith("int_ceiling"):
        return dict(kind="ceiling", warm=base == "int_ceiling_res")
    if base.startswith("water"):
        return dict(kind="water")
    if base == "int_blind":
        return dict(kind="std", color=[0.75, 0.72, 0.66], roughness=0.8)
    if not m.use_nodes:
        c = m.diffuse_color
        return dict(kind="std", color=[c[0], c[1], c[2]], roughness=0.7)
    nt = m.node_tree
    r = dict(kind="std", color=[0.6, 0.6, 0.6], roughness=0.6, metalness=0.0)
    bs = _node(nt, "BSDF_PRINCIPLED")
    if bs:
        b = bs[0]
        if not b.inputs["Base Color"].is_linked:
            r["color"] = list(b.inputs["Base Color"].default_value)[:3]
        if not b.inputs["Roughness"].is_linked:
            r["roughness"] = float(b.inputs["Roughness"].default_value)
        if not b.inputs["Metallic"].is_linked:
            r["metalness"] = float(b.inputs["Metallic"].default_value)
        r["coat"] = float(b.inputs["Coat Weight"].default_value)
        es = float(b.inputs["Emission Strength"].default_value)
        if es > 0:
            r["emissive"] = list(b.inputs["Emission Color"].default_value)[:3]
            r["emissive_strength"] = es
    for t in _node(nt, "TEX_IMAGE"):
        if t.image is None:
            continue
        fp = bpy.path.abspath(t.image.filepath)
        if fp.endswith("_Color.jpg"):
            r["tex"] = os.path.basename(os.path.dirname(fp))
            mp = [n for n in nt.nodes if n.type == "MAPPING"]
            if mp:
                r["scale"] = 1.0 / float(mp[0].inputs["Scale"].default_value[0])
    for n in nt.nodes:
        if n.type == "MIX" and n.data_type == "RGBA" and n.blend_type == "MULTIPLY" and not n.inputs[7].is_linked:
            r["tint"] = list(n.inputs[7].default_value)[:3]
            break
    for n in nt.nodes:
        if n.type == "MATH" and n.operation == "MULTIPLY_ADD" and n.inputs[0].is_linked:
            src = n.inputs[0].links[0].from_node
            if src.type == "TEX_IMAGE" and src.image and "Roughness" in src.image.filepath:
                r["rough_mul"] = float(n.inputs[1].default_value)
                r["rough_add"] = float(n.inputs[2].default_value)
    nm = _node(nt, "NORMAL_MAP")
    if nm:
        r["normal"] = float(nm[0].inputs["Strength"].default_value)
    # Phase 3 procedural materials without a scanned map
    if "tex" not in r:
        if base == "concrete_board":
            r.update(tex="Concrete034", scale=3.0, tint=[0.95, 0.93, 0.9], normal=0.5, board=0.14)
        elif base.startswith("strata"):
            r.update(tex="Travertine009", scale=2.2, tint=[1.0, 0.96, 0.9], normal=0.4)
    # Phase 2 materials: role values; curtain walls get the window shader
    if name.startswith(("ms_", "cw_", "mat_", "web_")) or "tex" not in r and not bs:
        for keys, sp in EW.ROLES:
            if any(k in name.lower() for k in keys):
                col, met, rough, trans = sp
                r.update(color=list(col), metalness=met, roughness=rough)
                if trans > 0:
                    return dict(kind="glass", tint=[0.85, 0.9, 0.9], f0=0.05, frit=False)
                break
    if name.lower().startswith("cw_") or "curtain" in name.lower():
        r["windows"] = True
    return r


def stub(name, rec):
    m = bpy.data.materials.get("x3_" + name) or bpy.data.materials.new("x3_" + name)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    c = rec.get("color", [0.6, 0.6, 0.6])
    b.inputs["Base Color"].default_value = (*c, 1.0)
    return m


# ---------------------------------------------------------------- textures
def export_textures(tex_dirs, used, out):
    from PIL import Image
    os.makedirs(out, exist_ok=True)
    done = {}
    for tid in sorted(used):
        for root in tex_dirs:
            d = os.path.join(root, tid)
            if not os.path.isdir(d):
                continue
            maps = {}
            for kind, size in (("Color", 1024), ("NormalGL", 512), ("Roughness", 512)):
                f = [x for x in os.listdir(d) if x.endswith(f"_{kind}.jpg")]
                if not f:
                    continue
                im = Image.open(os.path.join(d, f[0])).convert("RGB" if kind != "Roughness" else "L")
                im = im.resize((size, size), Image.LANCZOS)
                dst = f"{tid}_{kind}.jpg"
                im.save(os.path.join(out, dst), quality=84)
                maps[kind] = dst
            done[tid] = maps
            break
    return done


# ---------------------------------------------------------------- sky
def write_rgbe(path, rgb):
    """Radiance .hdr, flat (not run-length encoded) scanlines, top row first."""
    H, W = rgb.shape[:2]
    v = rgb.max(-1)
    e = np.zeros((H, W), np.int32)
    m = v > 1e-32
    mant, ex = np.frexp(v[m])
    e[m] = ex
    scale = np.zeros((H, W), np.float64)
    scale[m] = mant * 256.0 / v[m]
    out = np.zeros((H, W, 4), np.uint8)
    out[..., :3] = np.clip(rgb * scale[..., None], 0, 255).astype(np.uint8)
    out[..., 3] = np.where(m, e + 128, 0).astype(np.uint8)
    with open(path, "wb") as f:
        f.write(f"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y {H} +X {W}\n".encode())
        f.write(out.tobytes())


def resample_sky(img, euler, W=2048, H=1024):
    """The world as Cycles sees it (image looked up through the Mapping rotation), in three.js's equirect layout."""
    iw, ih = img.size
    px = np.empty(iw * ih * 4, np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(ih, iw, 4)[..., :3]
    u = (np.arange(W) + 0.5) / W
    v = 1.0 - (np.arange(H) + 0.5) / H                      # row 0 = top
    az = (u - 0.5) * 2 * math.pi
    el = (v - 0.5) * math.pi
    ce = np.cos(el)[:, None]
    tx = ce * np.cos(az)[None, :]
    ty = np.broadcast_to(np.sin(el)[:, None], (H, W))
    tz = ce * np.sin(az)[None, :]
    d = np.stack([tx, -tz, ty], -1)                          # three (x, y, z) -> Blender (x, -z, y)
    R = np.array(Euler(euler, "XYZ").to_matrix())
    d = d @ R.T
    ub = 0.5 - np.arctan2(d[..., 1], d[..., 0]) / (2 * math.pi)
    vb = 0.5 + np.arcsin(np.clip(d[..., 2], -1, 1)) / math.pi
    # bilinear lookup (Blender rows bottom-up)
    x = (ub % 1.0) * iw - 0.5
    y = np.clip(vb * ih - 0.5, 0, ih - 1)
    x0 = np.floor(x).astype(int)
    y0 = np.floor(y).astype(int)
    fx = (x - x0)[..., None]
    fy = (y - y0)[..., None]
    x1 = (x0 + 1) % iw
    x0 %= iw
    y1 = np.minimum(y0 + 1, ih - 1)
    out = (px[y0, x0] * (1 - fx) * (1 - fy) + px[y0, x1] * fx * (1 - fy) + px[y1, x0] * (1 - fx) * fy
           + px[y1, x1] * fx * fy)
    return out


def export_sky(out):
    w = bpy.context.scene.world
    nt = w.node_tree
    mp = [n for n in nt.nodes if n.type == "MAPPING"][0]
    euler = tuple(mp.inputs["Rotation"].default_value)
    envs = [n for n in nt.nodes if n.type == "TEX_ENVIRONMENT"]
    nosun = [e for e in envs if e.image.name.endswith("_nosun")][0].image
    full = [e for e in envs if not e.image.name.endswith("_nosun")][0].image
    bg = [n for n in nt.nodes if n.type == "BACKGROUND"][0]
    strength = float(bg.inputs["Strength"].default_value)
    tint = [n for n in nt.nodes if n.type == "MIX" and n.blend_type == "MULTIPLY"]
    warm = np.array(tint[0].inputs[7].default_value[:3]) if tint else np.ones(3)
    a = resample_sky(full, euler) * warm * strength
    b = resample_sky(nosun, euler, 1024, 512) * warm * strength
    write_rgbe(os.path.join(out, "sky_bg.hdr"), a.astype(np.float32))
    write_rgbe(os.path.join(out, "sky_env.hdr"), b.astype(np.float32))
    # check: the brightest background pixel should lie on the sun lamp's direction
    r, c = np.unravel_index(np.argmax(a.sum(-1)), a.shape[:2])
    H, W = a.shape[:2]
    azp = ((c + 0.5) / W - 0.5) * 2 * math.pi
    elp = (0.5 - (r + 0.5) / H) * math.pi
    peak_dir = [math.cos(elp) * math.cos(azp), math.sin(elp), math.cos(elp) * math.sin(azp)]
    sun = bpy.data.objects["sun"]
    sd = (sun.matrix_world.to_3x3() @ Vector((0, 0, 1))).normalized()
    sdt = b2t(sd)
    err = math.degrees(math.acos(max(-1, min(1, sum(p * q for p, q in zip(peak_dir, sdt))))))
    return dict(background="sky_bg.hdr", environment="sky_env.hdr", sun_dir=sdt, sun_irradiance=float(sun.data.energy),
                sun_color=list(sun.data.color), sun_angle_deg=math.degrees(sun.data.angle), peak_vs_lamp_deg=err,
                image=full.name)


# ---------------------------------------------------------------- instances
def instancers(out, keep_protos):
    groups = []
    blob = bytearray()
    for ob in bpy.data.objects:
        md = [m for m in ob.modifiers if m.type == "NODES"]
        if not md or ob.name not in INSTANCERS:
            continue
        oi = [n for n in md[0].node_group.nodes if n.type == "OBJECT_INFO"]
        proto = oi[0].inputs["Object"].default_value if oi else None
        if proto is None:
            continue
        me = ob.data
        n = len(me.vertices)
        co = np.empty(n * 3, np.float32)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        mw = np.array(ob.matrix_world)
        co = co @ mw[:3, :3].T + mw[:3, 3]
        rot = np.empty(n, np.float32)
        scl = np.empty(n, np.float32)
        me.attributes["rotz"].data.foreach_get("value", rot)
        me.attributes["scl"].data.foreach_get("value", scl)
        a, s = G.W2P(co[:, 0], co[:, 1])
        sel = (a > REGION["a"][0]) & (a < REGION["a"][1]) & (s > REGION["s"][0]) & (s < REGION["s"][1])
        idx = np.nonzero(sel)[0]
        cap = INSTANCERS[ob.name]
        if cap and len(idx) > cap:
            idx = idx[np.argsort(np.abs(s[idx]) + 0.2 * np.abs(a[idx] - 400))[:cap]]
        rec = np.zeros((len(idx), 5), np.float32)
        rec[:, 0] = co[idx, 0]
        rec[:, 1] = co[idx, 2]
        rec[:, 2] = -co[idx, 1]
        rec[:, 3] = rot[idx]                                   # about Blender +z = three.js +y
        rec[:, 4] = scl[idx]
        groups.append(dict(name=ob.name, proto=proto.name, count=int(len(idx)), of=int(n), offset=len(blob)))
        blob += rec.tobytes()
        keep_protos.add(proto.name)
    with open(os.path.join(out, "instances.bin"), "wb") as f:
        f.write(blob)
    return groups


def export_protos(names, out):
    """Each prototype on its own, decimated, textures downsized, as protos/NAME.glb (origin at its base)."""
    res = {}
    pd = os.path.join(out, "protos")
    os.makedirs(pd, exist_ok=True)
    for nm in sorted(names):
        src = bpy.data.objects.get(nm)
        if src is None or src.type != "MESH":
            continue
        tris0 = sum(len(p.vertices) - 2 for p in src.data.polygons)
        target = (PROTO_TRIS["tree"] if any(k in nm for k in ("tree", "pine", "jacaranda", "palm"))
                  else 1500 if any(k in nm for k in ("rock", "boulder", "stone")) else PROTO_TRIS["default"])
        ob = src.copy()
        ob.data = src.data.copy()
        ob.location = (0, 0, 0)
        ob.rotation_euler = (0, 0, 0)
        bpy.context.scene.collection.objects.link(ob)
        if tris0 > target:
            d = ob.modifiers.new("dec", "DECIMATE")
            d.ratio = target / tris0
        for slot in ob.material_slots:
            m = slot.material
            if m and m.use_nodes:
                for t in m.node_tree.nodes:
                    if t.type == "TEX_IMAGE" and t.image and max(t.image.size) > 512:
                        t.image.scale(512, 512)
        for o in bpy.context.scene.objects:
            o.select_set(o == ob)
        bpy.context.view_layer.objects.active = ob
        f = os.path.join(pd, nm + ".glb")
        bpy.ops.export_scene.gltf(filepath=f, export_format="GLB", use_selection=True, export_apply=True,
                                  export_yup=True, export_image_format="JPEG", export_jpeg_quality=82,
                                  export_cameras=False, export_lights=False)
        tris = sum(len(p.vertices) - 2 for p in ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.polygons)
        res[nm] = dict(file=f"protos/{nm}.glb", triangles_source=tris0, triangles=tris, kb=os.path.getsize(f) // 1024)
        bpy.data.objects.remove(ob, do_unlink=True)
    return res


# ---------------------------------------------------------------- cameras
def cams():
    out = {}
    src = {
        "H1": "-2,1,1.65;264,-3,22;28", "H2": "60,-6,1.65;264,-5,24;24", "H3": "-40,3,7.5;264,-6,20;35",
        "atrium": "214,-4,1.65;318,-14.52,17;14", "ramp": "254,-15.84,1.65;292,-5.43,7;18",
        "aerial": "110,250,150;268,-6,12;28",
    }
    for k, v in src.items():
        e, t, lens = v.split(";")
        e = [float(x) for x in e.split(",")]
        t = [float(x) for x in t.split(",")]
        pe = G.P2W(e[0], e[1], e[2])
        pt = G.P2W(t[0], t[1], t[2])
        out[k] = dict(position=b2t(pe), target=b2t(pt), lens_mm=float(lens),
                      hfov_deg=math.degrees(2 * math.atan(18.0 / float(lens))), plan=v)
    return out


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    blend, tdir, texroot, out = argv[:4]
    bpy.ops.wm.open_mainfile(filepath=blend)
    os.makedirs(out, exist_ok=True)
    info = dict(source=os.path.basename(blend))
    info["sky"] = export_sky(out)
    protos = set()
    info["instances"] = instancers(out, protos)
    info["protos"] = export_protos(protos, out)
    sc = bpy.context.scene
    keep = set()
    for cn in KEEP:
        c = bpy.data.collections.get(cn)
        if c:
            keep |= {o.name for o in c.all_objects}
    # keep world placement: towers and houses are placed through parent empties, which are about to be removed
    for ob in sc.objects:
        if ob.parent is not None and ob.type == "MESH":
            mw = ob.matrix_world.copy()
            ob.parent = None
            ob.matrix_world = mw
    for ob in list(sc.objects):
        if ob.name not in keep or ob.type != "MESH" or any(m.type == "NODES" for m in ob.modifiers):
            bpy.data.objects.remove(ob, do_unlink=True)
    web = G.collection("web")
    terr = EW.terrain_mesh(tdir, web)
    terr.data.materials[0].name = "terrain"
    # decimate the marching-cubes shells
    for ob in sc.objects:
        n = sum(len(p.vertices) - 2 for p in ob.data.polygons)
        if ob.name.endswith("_shell") and n > 200000:
            d = ob.modifiers.new("dec", "DECIMATE")
            d.ratio = 150000 / n
    recipes, cache, tris = {}, {}, 0
    for ob in sc.objects:
        if ob.type != "MESH":
            continue
        for slot in ob.material_slots:
            m = slot.material
            if m is None or m.name.startswith("x3_"):
                continue
            if m.name not in cache:
                recipes[m.name] = recipe(m)
                cache[m.name] = stub(m.name, recipes[m.name])
            slot.material = cache[m.name]
    recipes["terrain"] = dict(kind="std", tex="Rock051", scale=24.0, tint=[0.55, 0.5, 0.42], roughness=0.95, normal=0.6)
    if "x3_terrain" not in bpy.data.materials:
        terr.data.materials[0] = stub("terrain", recipes["terrain"])
    # terrain UVs in metres
    me = terr.data
    if not me.uv_layers:
        me.uv_layers.new(name="UVMap")
    uv = me.uv_layers[0].data
    co = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    li = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get("vertex_index", li)
    uv.foreach_set("uv", co[li, :2].ravel())
    used = {r["tex"] for r in recipes.values() if r.get("tex")}
    info["textures"] = export_textures([os.path.join(texroot, "..", "mat2k"), texroot, os.path.join(texroot, "..", "mat")],
                                       used, os.path.join(out, "tex"))
    dg = bpy.context.evaluated_depsgraph_get()
    for ob in sc.objects:
        if ob.type == "MESH":
            tris += sum(len(p.vertices) - 2 for p in ob.evaluated_get(dg).data.polygons)
    glb = os.path.join(out, "p3_hero.glb")
    bpy.ops.export_scene.gltf(filepath=glb, export_format="GLB", export_cameras=False, export_lights=False,
                              export_apply=True, export_yup=True, export_extras=False, export_materials="EXPORT")
    info["glb_kb"] = os.path.getsize(glb) // 1024
    info["triangles"] = int(tris)
    info["cameras"] = cams()
    info["note"] = "Generated by tools/p3/export3.py. three.js coordinates: x east, y up, z south."
    json.dump(recipes, open(os.path.join(out, "materials.json"), "w"), indent=1)
    json.dump(info, open(os.path.join(out, "scene.json"), "w"), indent=1)
    print("[export3] triangles", tris, "materials", len(recipes), "glb", info["glb_kb"], "KB", "sky err",
          round(info["sky"]["peak_vs_lamp_deg"], 2))


if __name__ == "__main__":
    main()
