"""
Bake the launch precinct's light into textures and export it for the browser (bpy, Cycles).

    python bake.py PAV_BLEND OUT_DIR --tex TEXROOT [--spp 64] [--density 1.0] [--only L_a,L_b] [--export-only]

The far world is removed first (it is drawn in the browser from the panorama, see pano.py); the terrain, sea and
sky stay, so the precinct is still lit by the twilight sky and shadowed by its own volumes.

- Opaque surfaces (roles ground, concrete, interior): a second UV set `lm` (smart projection, packed) and a
  Cycles DIFFUSE bake (direct + indirect, without colour): the irradiance factor that the surface's own albedo
  multiplies. In three.js it is the material's lightMap (uv1), with lightMapIntensity = pi x scale.
- Frosted glass: a COMBINED bake (what the pane emits and transmits, seen along its normal), drawn unlit.
- Clear glass, water, steel, emitters and planting are not baked (see the page's material code).

Each bake is smoothed inside its own islands (a normalised Gaussian on the baked texels) and stored as an 8-bit
sRGB PNG, Reinhard-encoded: v = x / (1 + x), x = value / scale (scale in scene.json; the page decodes it). Down-facing faces of ground objects are deleted before
unwrapping (nobody sees them).

Writes OUT_DIR/launch.glb, scene.json, materials.json, lm/*.png, tex/*.jpg, protos/*.glb.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "p3"))
sys.path.insert(0, os.path.join(HERE, "..", "city2"))
import geom as G  # noqa: E402
import export3 as X  # noqa: E402

DENSITY = {"ground": 5.0, "concrete": 8.0, "interior": 14.0, "glass_frosted": 10.0}   # texels per metre
LAND_DENSITY = 2.0


def b2t(p):
    return [float(p[0]), float(p[2]), float(-p[1])]


def strip_far(keep_colls=("launch", "land", "garden")):
    keep = set()
    for cn in keep_colls:
        c = bpy.data.collections.get(cn)
        if c:
            keep |= {o.name for o in c.all_objects}
    n = 0
    for ob in list(bpy.data.objects):
        if ob.name not in keep and ob.name != "launch_root":
            bpy.data.objects.remove(ob, do_unlink=True)
            n += 1
    for _ in range(3):
        bpy.data.orphans_purge()
    return n


def drop_down_faces(ob):
    me = ob.data
    R = ob.matrix_world.to_3x3()
    sel = np.array([(R @ p.normal).z < -0.9 for p in me.polygons], bool)
    n = int(sel.sum())
    vs = np.zeros(len(me.vertices), bool)
    for p in np.nonzero(sel)[0]:
        vs[list(me.polygons[int(p)].vertices)] = True
    me.vertices.foreach_set("select", vs)
    ev = np.empty(len(me.edges) * 2, np.int32)
    me.edges.foreach_get("vertices", ev)
    me.edges.foreach_set("select", vs[ev.reshape(-1, 2)].all(1))
    me.polygons.foreach_set("select", sel)
    if n:
        select_only(ob)
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_mode(type="FACE")
        bpy.ops.mesh.delete(type="ONLY_FACE")
        bpy.ops.object.mode_set(mode="OBJECT")
    return n


def area(ob):
    me = ob.data
    s = ob.matrix_world.to_scale()
    return sum(p.area for p in me.polygons) * abs(s.x * s.y)


def select_only(ob):
    for o in bpy.context.view_layer.objects:
        o.select_set(o == ob)
    bpy.context.view_layer.objects.active = ob


def lm_uv(ob, size):
    me = ob.data
    base = me.uv_layers[0] if me.uv_layers else me.uv_layers.new(name="UVMap")
    base.active_render = True
    lm = me.uv_layers.get("lm") or me.uv_layers.new(name="lm")
    me.uv_layers.active = lm
    select_only(ob)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.0, area_weight=0.0,
                             correct_aspect=True, scale_to_bounds=False)
    bpy.ops.uv.pack_islands(rotate=True, margin=6.0 / size)
    bpy.ops.object.mode_set(mode="OBJECT")
    base.active_render = True
    me.uv_layers.active = base


def pow2(x, lo=256, hi=2048):
    return int(min(hi, max(lo, 2 ** math.ceil(math.log2(max(x, 1))))))


def smooth(px, sigma=1.4):
    """Normalised Gaussian over the baked texels only (unbaked texels are exactly zero)."""
    from scipy import ndimage
    rgb = px[..., :3]
    a = (rgb.sum(-1) > 0).astype(np.float32)
    num = np.stack([ndimage.gaussian_filter(rgb[..., k] * a, sigma) for k in range(3)], -1)
    den = ndimage.gaussian_filter(a, sigma)[..., None]
    out = np.where(den > 1e-3, num / np.maximum(den, 1e-6), rgb)
    return out, a


def bake(ob, size, kind, spp, out_png):
    img = bpy.data.images.new(f"lm_{ob.name}", size, size, alpha=True, float_buffer=True)
    img.generated_color = (0, 0, 0, 0)
    for slot in ob.material_slots:
        m = slot.material
        if m is None:
            continue
        m.use_nodes = True
        nt = m.node_tree
        n = nt.nodes.get("LM_BAKE") or nt.nodes.new("ShaderNodeTexImage")
        n.name = "LM_BAKE"
        n.image = img
        nt.nodes.active = n
    select_only(ob)
    ob.data.uv_layers.active = ob.data.uv_layers["lm"]
    sc = bpy.context.scene
    sc.cycles.samples = spp
    t0 = time.time()
    if kind == "radiance":
        bpy.ops.object.bake(type="COMBINED", margin=6, margin_type="EXTEND", use_clear=True, target="IMAGE_TEXTURES")
    else:
        bpy.ops.object.bake(type="DIFFUSE", pass_filter={"DIRECT", "INDIRECT"}, margin=6, margin_type="EXTEND",
                            use_clear=True, target="IMAGE_TEXTURES")
    dt = time.time() - t0
    ob.data.uv_layers.active = ob.data.uv_layers[0]
    px = np.empty(size * size * 4, np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(size, size, 4)
    rgb, mask = smooth(px)
    vals = rgb[mask > 0].mean(-1) if mask.any() else np.array([1.0])
    # Reinhard encoding, as the panorama: v = x / (1 + x), x = value / scale, scale = twice the median, so the dark
    # majority keeps its precision and hot spots near the lamps still fit
    scale = float(max(2.0 * np.median(vals), 1e-5))
    x = np.maximum(rgb, 0) / scale
    enc = x / (1.0 + x)
    srgb = np.where(enc <= 0.0031308, enc * 12.92, 1.055 * np.power(enc, 1 / 2.4) - 0.055)
    from PIL import Image
    Image.fromarray((srgb[::-1] * 255 + 0.5).astype(np.uint8)).save(out_png, optimize=True)
    for slot in ob.material_slots:
        if slot.material and slot.material.node_tree.nodes.get("LM_BAKE"):
            slot.material.node_tree.nodes.remove(slot.material.node_tree.nodes["LM_BAKE"])
    bpy.data.images.remove(img)
    return dict(scale=scale, seconds=round(dt, 1), size=size, coverage=float(mask.mean()),
                median=float(np.median(vals)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("blend")
    ap.add_argument("out")
    ap.add_argument("--tex", required=True)
    ap.add_argument("--spp", type=int, default=64)
    ap.add_argument("--density", type=float, default=1.0)
    ap.add_argument("--only", default="")
    ap.add_argument("--export-only", action="store_true", help="reuse lm/*.png and scene.json bake records")
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    a = ap.parse_args(argv)
    os.makedirs(os.path.join(a.out, "lm"), exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=a.blend)
    info_src = json.load(open(os.path.splitext(a.blend)[0] + ".json"))
    roles = info_src["roles"]
    removed = strip_far()
    print(f"[bake] far world removed: {removed} objects", flush=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.max_bounces = 6
    sc.cycles.diffuse_bounces = 3
    sc.cycles.transmission_bounces = 6
    sc.cycles.transparent_max_bounces = 12
    sc.cycles.sample_clamp_indirect = 6.0

    only = set(filter(None, a.only.split(",")))
    prev = {}
    jp = os.path.join(a.out, "scene.json")
    if os.path.exists(jp):
        prev = json.load(open(jp)).get("objects", {})
    objects = {}
    t_all = time.time()
    for name, role in roles.items():
        ob = bpy.data.objects.get(name)
        if ob is None or ob.type != "MESH":
            continue
        rec = dict(role=role)
        bakeable = role in DENSITY
        if role == "ground":
            rec["faces_dropped"] = drop_down_faces(ob)
        if bakeable:
            dens = (LAND_DENSITY if name == "L_land" else DENSITY[role]) * a.density
            size = pow2(math.sqrt(area(ob) * dens * dens / 0.62))
            lm_uv(ob, size)
            png = os.path.join(a.out, "lm", f"{name}.png")
            rec["lm"] = f"lm/{name}.png"
            if a.export_only or (only and name not in only):
                if name in prev and "lm_scale" in prev[name]:
                    rec.update({k: v for k, v in prev[name].items() if k.startswith("lm_")})
            else:
                r = bake(ob, size, "radiance" if role == "glass_frosted" else "irradiance", a.spp, png)
                rec.update(lm_scale=r["scale"], lm_size=r["size"], lm_seconds=r["seconds"],
                           lm_coverage=round(r["coverage"], 3), lm_median=r["median"],
                           lm_kind="radiance" if role == "glass_frosted" else "irradiance")
                print(f"[bake] {name} {role} {size}px {r['seconds']}s scale {r['scale']:.3f} "
                      f"cover {r['coverage']:.2f}", flush=True)
        objects[name] = rec

    # ---------------------------------------------------------------- export
    plants = [o for o in sc.objects if o.type == "MESH" and (o.name.split("_")[0] in ("island", "grass")
                                                             or o.data.name.startswith(("phproto_", "proto_palm_")))]
    inst = []
    protos = set()
    for o in plants:
        src = o.data.name
        if o.data.name.startswith(("phproto_", "proto_palm_")):     # the arrival garden's CC0 plants, rocks and palms
            proto = o.data.name
        else:
            proto = next((p for p in ("proto_island_tree_03", "proto_grass_medium_02") if p[6:] in o.name), None)
        if proto is None:
            continue
        mw = o.matrix_world
        loc, rot, scl = mw.decompose()
        inst.append(dict(proto=proto, p=b2t(loc), ry=float(rot.to_euler().z), s=float(scl.x)))
        protos.add(proto)
    for p in protos:                                   # the prototype objects themselves (they were stripped)
        if bpy.data.objects.get(p) is None:
            me = next(o.data for o in plants if o.data.name == p or p[6:] in o.name)
            ob = bpy.data.objects.new(p, me)
            sc.collection.objects.link(ob)
    proto_info = X.export_protos(protos, a.out)
    for p in protos:
        o = bpy.data.objects.get(p)
        if o is not None and o.users_collection and o.name not in roles:
            bpy.data.objects.remove(o, do_unlink=True)
    for o in plants:
        bpy.data.objects.remove(o, do_unlink=True)

    recipes, cache = {}, {}
    export = []
    for name in objects:
        ob = bpy.data.objects.get(name)
        if ob is None:
            continue
        export.append(ob)
        for slot in ob.material_slots:
            m = slot.material
            if m is None or m.name.startswith("x3_"):
                continue
            if m.name not in cache:
                r = X.recipe(m)
                if m.name.startswith("glass_frosted"):
                    r = dict(kind="frosted", color=[0.96, 0.96, 0.94])
                recipes[m.name] = r
                cache[m.name] = X.stub(m.name, r)
            slot.material = cache[m.name]
    used = {r["tex"] for r in recipes.values() if r.get("tex")}
    texinfo = X.export_textures([a.tex, os.path.join(a.tex, "..", "mat")], used, os.path.join(a.out, "tex"))
    for o in bpy.context.view_layer.objects:
        o.select_set(o in export)
    glb = os.path.join(a.out, "launch.glb")
    bpy.ops.export_scene.gltf(filepath=glb, export_format="GLB", use_selection=True, export_cameras=False,
                              export_lights=False, export_apply=True, export_yup=True, export_extras=False,
                              export_materials="EXPORT", export_texcoords=True, export_normals=True)
    tris = {o.name: sum(len(p.vertices) - 2 for p in o.data.polygons) for o in export}
    for k, v in tris.items():
        objects[k]["triangles"] = v
    stations = {}
    for k, v in info_src["stations"].items():
        e, t, lens = v["eye"], v["target"], v["lens"]
        stations[k] = dict(position=b2t(G.P2W(*e)), target=b2t(G.P2W(*t)), lens_mm=lens,
                           vfov_deg=math.degrees(2 * math.atan(12.0 / lens)))
    vols = {}
    for k, v in info_src["volumes"].items():
        a0, a1, s0, s1, z0, z1, kind = v
        corners = [b2t(G.P2W(aa, ss, z0)) for aa in (a0, a1) for ss in (s0, s1)]
        vols[k] = dict(kind=kind, z=[z0, z1], corners=corners, center=b2t(G.P2W((a0 + a1) / 2, (s0 + s1) / 2, (z0 + z1) / 2)))
    scene = dict(objects=objects, stations=stations, volumes=vols, instances=inst, protos=proto_info, textures=texinfo,
                 glb_kb=os.path.getsize(glb) // 1024, triangles=int(sum(tris.values())),
                 plan_rot_deg=math.degrees(G.plan_rot()),
                 plan=dict(a=b2t(G.P2W(1.0, 0.0, 0.0)), s=b2t(G.P2W(0.0, 1.0, 0.0)),
                           note="three.js position = a * plan.a + s * plan.s + (0, z, 0)"),
                 seconds=round(time.time() - t_all),
                 note="Generated by tools/launch/bake.py. three.js coordinates: x east, y up, z south.")
    json.dump(recipes, open(os.path.join(a.out, "materials.json"), "w"), indent=1)
    json.dump(scene, open(jp, "w"), indent=1)
    print(f"[bake] exported {len(export)} objects, {scene['triangles']} triangles, glb {scene['glb_kb']} KB, "
          f"{len(inst)} plant instances", flush=True)


if __name__ == "__main__":
    main()
