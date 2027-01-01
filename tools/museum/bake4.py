"""
The museum as real geometry for the browser (23 December 2026). Builds museum4.py's scene, then:

  1. joins the static architecture room by room (pavilion, architecture, gallery, drum, court, vision, exterior),
     removes faces nobody can ever see (undersides at the ground, tops of roofs), gives each group light-map UVs;
  2. bakes each group's final appearance in Cycles (materials, sun, sky, every bounce, emission; not the glossy
     reflection, which the browser draws itself on the floors) into one texture, denoised with OIDN;
  3. writes the textures log-encoded in 8-bit WebP (full and half size), the geometry as GLB (the floors as separate
     meshes so the browser can make them reflect), the glass and water as their own meshes, the vegetation once per
     species (decimated for the web) with the transform of every plant, a collision and floor-height grid, and
     world.json describing it all.

    blender-python bake4.py OUT TEX VEG [--gpu] [--samples 1024] [--max 4096] [--scale 1.0] [--groups a,b] [--preview]
                                        [--skip-bake]

Coordinates are Blender's (x east, y north, z up); the site converts to three.js (x, z, -y).
"""
import json
import math
import os
import runpy
import sys
import time

here = os.path.dirname(os.path.abspath(__file__))
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
OUT, TEX, VEG = argv[0], argv[1], argv[2]
opt = lambda k, d: argv[argv.index(k) + 1] if k in argv else d
GPU = "--gpu" in argv
SAMPLES = int(opt("--samples", 1024))
MAXRES = int(opt("--max", 4096))
SCALE = float(opt("--scale", 1.0))          # density multiplier (small for quick tests)
ONLY = opt("--groups", "all").split(",")
PREVIEW = "--preview" in argv
SKIP_BAKE = "--skip-bake" in argv
os.makedirs(os.path.join(OUT, "lm"), exist_ok=True)

sys.argv = ["museum4.py", "--", os.path.join(OUT, "_m4"), TEX, VEG, "--build-only"] + (["--gpu"] if GPU else []) + \
           (["--preview"] if PREVIEW else [])
t0 = time.time()
M = runpy.run_path(os.path.join(here, "museum4.py"), run_name="museum4")
print(f"[bake] scene built in {time.time() - t0:.0f} s", flush=True)

import bmesh  # noqa: E402
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Vector  # noqa: E402

sys.path.insert(0, here)
from oidn_bpy import denoise  # noqa: E402

sc = bpy.context.scene
GLASS_OBJ, HAZE_OBJ, FRAMES = M["GLASS_OBJ"], M["HAZE_OBJ"], M["FRAMES"]
VEG_ASSETS = {"island_tree_01", "island_tree_02", "island_tree_03", "tree_small_02", "jacaranda_tree", "searsia_lucida", "fern_02",
              "shrub_01", "shrub_02", "shrub_03", "shrub_04", "grass_medium_01", "grass_medium_02", "shrub_sorrel_01", "celandine_01",
              "periwinkle_plant", "moss_01", "olive_0", "olive_1", "olive_2", "olive_thin_0", "olive_thin_1", "olive_thin_2"}
ROCKS = {"boulder_01", "namaqualand_boulder_02", "namaqualand_boulder_04", "rock_moss_set_01", "rock_moss_set_02", "mountainside"}
WEB_TRIS = {"island_tree_01": 70000, "island_tree_02": 60000, "island_tree_03": 60000, "tree_small_02": 50000,
            "searsia_lucida": 24000, "fern_02": 5000, "shrub_01": 9000, "shrub_02": 9000, "shrub_03": 9000, "shrub_04": 9000,
            "grass_medium_01": 2500, "grass_medium_02": 2500, "shrub_sorrel_01": 2500, "celandine_01": 2500,
            "periwinkle_plant": 3000, "moss_01": 2000}
ROCK_TRIS = {"mountainside": 30000}
FLOOR_MATS = {"light_polished_concrete", "hall_limestone", "chamber_floor"}
# texels per metre per group (the outside needs little); and the room each group belongs to
DENSITY = {"pavilion": 26, "architecture": 30, "gallery": 32, "drum": 28, "court": 24, "bfwall": 30, "vision": 28, "exterior": 2.2}
ROOM_ID = {"pavilion": 1, "architecture": 2, "gallery": 3, "drum": 4, "court": 5, "bfwall": 5, "vision": 6, "exterior": 0}


def asset_of(o):
    n = o.name
    if not n.startswith("proto_"):
        return None
    base = n[len("proto_"):].split(".")[0]
    return base


def bbox_centre(o):
    cs = [o.matrix_world @ Vector(c) for c in o.bound_box]
    return sum(cs, Vector()) / 8


def group_of(o):
    n = o.name
    if n.startswith(("outside", "land_")) or asset_of(o) == "mountainside":
        return "exterior"
    if n.startswith("bf_wall"):                    # (3 January 2027) the board-formed walls: the site draws their boards
        return "bfwall"
    c = bbox_centre(o)
    x, y = c.x, c.y
    if 14.5 < x < 53 and y < 17.6:
        return "vision"
    if abs(x) <= 15.6 and -18.6 <= y <= 18.2:
        return "pavilion"
    if abs(x) <= 9.6 and 17.9 < y < 84:
        return "architecture"
    if -59.6 < x < -14.4 and y < 6.72:
        return "gallery"
    if x <= -58.9 and -12 < y < 13:
        return "drum"
    if -60 < x < -8.5 and 6.6 <= y <= 38.5:      # (3 January 2027) the garden now runs out to y 37
        return "court"
    return "exterior"


# ------------------------------------------------------------------------------------------------ sort the scene
for o in HAZE_OBJ:
    o.hide_render = True
glass_set = set(GLASS_OBJ)
# the glazing lets light through: in a bake Cycles treats refractive glass as opaque to shadow rays (no caustics), so the
# gallery's wall of glass, the atrium's slits and every pane would cast a full shadow. Invisible to all light paths here
# (the browser draws the glass itself); about 8 % of the light real glass would hold back is not modelled
for o in GLASS_OBJ:
    for k in ("visible_shadow", "visible_diffuse", "visible_glossy", "visible_transmission", "visible_volume_scatter"):
        if hasattr(o, k):
            setattr(o, k, False)
groups, organic, veg, water, emit = {}, {}, [], [], []
for o in list(bpy.data.objects):
    if o.type != "MESH" or o.hide_render:
        continue
    a = asset_of(o)
    if a in VEG_ASSETS:
        veg.append(o)
        continue
    if o in glass_set:
        continue
    if "_water" in o.name:
        water.append(o)
        continue
    if o.name.startswith("glow"):
        continue                                    # light sources inside the skylight wells: the browser shows sky
    if o.name == "concepts_luminous":
        emit.append(o)
        continue
    a = asset_of(o)
    if any(k in o.name for k in ("moss", "carpet")) or (a in ROCKS and a != "mountainside"):
        organic.setdefault(group_of(o), []).append(o)       # dense organic shapes: light baked per vertex
        continue
    groups.setdefault(group_of(o), []).append(o)
print("[bake] groups:", {k: len(v) for k, v in groups.items()}, "veg", len(veg), "water", len(water), flush=True)


def select_only(objs, active=None):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.hide_viewport = False
        o.hide_set(False)
        o.select_set(True)
    bpy.context.view_layer.objects.active = active or objs[0]


def join_group(name, objs):
    """One mesh per room: modifiers applied, heavy rocks and moss decimated, invisible faces removed."""
    select_only(objs)
    bpy.ops.object.make_single_user(object=True, obdata=True)
    for o in objs:
        a = asset_of(o)
        tris = sum(len(p.vertices) - 2 for p in o.data.polygons)
        budget = ROCK_TRIS.get(a, 9000 if (a in ROCKS or o.name.startswith("proto_")) else
                               26000 if ("moss" in o.name) else 0)
        if budget and tris > budget * 1.2:
            md = o.modifiers.new("web", "DECIMATE")
            md.ratio = budget / tris
    select_only(objs)
    bpy.ops.object.convert(target="MESH")
    # light-map UVs per object before joining: height fields (moss, soil) as one top-down island each, rocks in a few
    # large islands, boxes by faces; the joined mesh then packs them all at one texel density
    for o in objs:
        me = o.data
        keep = me.uv_layers.active_render.name if me.uv_layers and me.uv_layers.active_render else None
        lm = me.uv_layers.new(name="lm")
        me.uv_layers.active = lm
        if keep:
            me.uv_layers[keep].active_render = True
        if any(k in o.name for k in ("moss", "carpet", "soil")):
            mw = o.matrix_world
            bm = bmesh.new()                 # what lies below the soil would share the top's texels: removed
            bm.from_mesh(me)
            bmesh.ops.delete(bm, geom=[f for f in bm.faces if (mw @ f.calc_center_median()).z < -0.01], context="FACES")
            bm.to_mesh(me)
            bm.free()
            lm = me.uv_layers["lm"]
            for lp in me.loops:
                co = mw @ me.vertices[lp.vertex_index].co
                lm.data[lp.index].uv = (co.x * 0.05, co.y * 0.05)
            continue
        select_only([o])
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        # a bake gathers light along each face's normal: every solid's normals must point out of it (the drum's
        # ring walls were built facing inward, so their inner faces baked the inside of the wall)
        if not o.name.startswith("proto_"):
            bpy.ops.mesh.normals_make_consistent(inside=False)
        if o.name.startswith("proto_"):          # rocks: a cube projection keeps them to a few dozen islands
            bpy.ops.uv.cube_project(cube_size=max(o.dimensions) or 1.0, correct_aspect=True, scale_to_bounds=False)
        else:
            bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.0, area_weight=0.0, correct_aspect=True,
                                     scale_to_bounds=False)
        bpy.ops.object.mode_set(mode="OBJECT")
    select_only(objs)
    bpy.ops.object.join()
    g = bpy.context.view_layer.objects.active
    g.name = "G_" + name
    g.data.name = "G_" + name
    # faces nobody can see: undersides at or below the ground, the tops of roofs and ceilings
    bm = bmesh.new()
    bm.from_mesh(g.data)
    mw = g.matrix_world
    kill = []
    # (1 January 2027) except the upper level's floors (the mezzanine, the stair, the bridge, the balcony): seen from above
    up = M.get("UPPER", [])
    walked = lambda c: any(min(r[1], r[2]) - 0.3 <= c.x <= max(r[1], r[2]) + 0.3 and r[3] - 0.3 <= c.y <= r[4] + 0.3 and c.z < max(r[5], r[6]) + 0.6 for r in up)
    for f in bm.faces:
        n = (mw.to_3x3() @ f.normal).normalized()
        c = mw @ f.calc_center_median()
        if (n.z < -0.9 and c.z < 0.05) or (n.z > 0.9 and c.z > 3.2 and name != "exterior" and not walked(c)):
            kill.append(f)
    bmesh.ops.delete(bm, geom=kill, context="FACES")
    bm.to_mesh(g.data)
    bm.free()
    return g


def area_of(o):
    return sum(p.area for p in o.data.polygons)


def lightmap_uv(g):
    me = g.data
    me.uv_layers.active = me.uv_layers["lm"]
    for nm in ("UVMap", "TEXCOORD_0"):
        if nm in me.uv_layers:
            me.uv_layers[nm].active_render = True        # imported rocks keep their own texture coordinates
    select_only([g])
    bpy.context.scene.tool_settings.use_uv_select_sync = True     # every island takes part (also those set from data)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.average_islands_scale()
    bpy.ops.uv.pack_islands(rotate=True, margin=0.003)
    bpy.ops.object.mode_set(mode="OBJECT")


def uv_usage(g):
    """fraction of the unit square covered by the light-map islands (for choosing the texture size)"""
    me = g.data
    lm = me.uv_layers["lm"].data
    tot = 0.0
    for p in me.polygons:
        uv = [lm[i].uv for i in p.loop_indices]
        a = 0.0
        for i in range(1, len(uv) - 1):
            a += abs((uv[i].x - uv[0].x) * (uv[i + 1].y - uv[0].y) - (uv[i + 1].x - uv[0].x) * (uv[i].y - uv[0].y)) / 2
        tot += a
    return tot


# ------------------------------------------------------------------------------------------------ bake
sc.cycles.samples = 16 if PREVIEW else SAMPLES
sc.cycles.use_denoising = False
sc.render.bake.margin = 8
sc.render.bake.margin_type = "EXTEND"
sc.render.bake.use_clear = True
sc.render.bake.target = "IMAGE_TEXTURES"
sc.render.bake.use_pass_direct = True
sc.render.bake.use_pass_indirect = True
sc.render.bake.use_pass_diffuse = True
sc.render.bake.use_pass_glossy = False
sc.render.bake.use_pass_transmission = True
sc.render.bake.use_pass_emit = True
sc.cycles.max_bounces = 8
sc.cycles.diffuse_bounces = 5

R0, RMAX = 0.02, 40.0          # log encoding: value = log2(1 + r / R0) / log2(1 + RMAX / R0); R0 0.02 (was 0.06): 3x finer steps in dark rooms (the shipped bake used 0.06, deblocked afterwards)
LOGMAX = math.log2(1 + RMAX / R0)


def encode(rgb):
    v = np.log2(1.0 + np.maximum(rgb, 0.0) / R0) / LOGMAX
    v = v * 255.0 + np.random.default_rng(3).uniform(-0.5, 0.5, v.shape)      # dither before 8-bit
    return np.clip(np.round(v), 0, 255).astype(np.uint8)


def save_webp(arr8, path, q=92):
    from PIL import Image
    Image.fromarray(np.flipud(arr8)).save(path, "WEBP", quality=q, method=6)


def bake_pass(g, res, kind, samples, **kw):
    img = bpy.data.images.new(f"lm_{g.name}_{kind}", res, res, alpha=False, float_buffer=True)
    added = []
    for slot in g.material_slots:
        m = slot.material
        if m is None or not m.use_nodes:
            continue
        nt = m.node_tree
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = img
        nt.nodes.active = n
        added.append((nt, n))
    select_only([g])
    sc.cycles.samples = samples
    t = time.time()
    bpy.ops.object.bake(type=kind, margin=16, use_clear=True, **kw)
    px = np.empty(res * res * 4, np.float32)
    img.pixels.foreach_get(px)
    for nt, n in added:
        nt.nodes.remove(n)
    bpy.data.images.remove(img)
    print(f"[bake] {g.name} {kind} {res}px {samples} spp in {time.time() - t:.0f} s", flush=True)
    return px.reshape(res, res, 4)[:, :, :3].copy()


def bake_group(name, g, res):
    bake_state(name, g, res, "day", "")
    # Exhibition Mode (31 December 2026): the same room with only its artificial light, at half the resolution (spots,
    # lines of light and glowing models are soft; the site blends this map over a dimmed daylight one)
    if name != "exterior":
        M["set_light_state"]("exh")
        bake_state(name, g, max(256, res // 2), "exh", "_x")
        M["set_light_state"]("day")


def bake_state(name, g, res, state, suffix):
    spp = 16 if PREVIEW else (SAMPLES if name != "exterior" else max(64, SAMPLES // 2))
    # the denoiser's guides: the surfaces' colour and their normals (so it keeps to each island and each edge)
    sc.render.bake.use_pass_direct = sc.render.bake.use_pass_indirect = False
    sc.render.bake.use_pass_color = True
    albedo = bake_pass(g, res, "DIFFUSE", 4, pass_filter={"COLOR"})
    normal = bake_pass(g, res, "NORMAL", 1, normal_space="OBJECT") * 2.0 - 1.0
    sc.render.bake.use_pass_direct = sc.render.bake.use_pass_indirect = True
    sc.render.bake.use_pass_color = False
    rgb = bake_pass(g, res, "COMBINED", spp, pass_filter={"DIRECT", "INDIRECT", "DIFFUSE", "TRANSMISSION", "EMIT"})
    t = time.time()
    try:
        den = denoise(rgb, albedo=np.clip(albedo, 0, 1), normal=normal, hdr=True)
    except Exception as e:                       # never lose a bake to the denoiser
        print(f"[bake] {name} denoiser failed ({e}); kept as baked", flush=True)
        den = rgb
    # the denoiser cannot see island borders: keep it off the margins (pixels outside islands stay as baked)
    print(f"[bake] {name} {state} denoised in {time.time() - t:.0f} s; mean {float(den.mean()):.3f} max {float(den.max()):.1f}", flush=True)
    np.save(os.path.join(OUT, "lm", name + suffix + ".npy"), den.astype(np.float16))
    full = encode(den)
    save_webp(full, os.path.join(OUT, "lm", name + suffix + ".webp"))
    from PIL import Image
    half = np.asarray(Image.fromarray(full).resize((res // 2, res // 2), Image.LANCZOS))
    save_webp(half, os.path.join(OUT, "lm", name + (suffix + "s" if suffix else "_s") + ".webp"))


meta = {"version": 5, "units": "metres; Blender coordinates (x east, y north, z up); three.js = (x, z, -y)",
        "encode": {"r0": R0, "rmax": RMAX, "note": "linear radiance = r0 * (2^(v * log2(1 + rmax / r0)) - 1)"},
        "groups": [], "frames": FRAMES, "lines": M["LINES"], "sun_dir": list(M["sun_d"]),
        "spawn": M["STATIONS"]["hero"], "stations": M["STATIONS"], "room_ids": ROOM_ID,
        "room_boxes": {"pavilion": [-15, 15, -18, 18], "architecture": [-9, 9, 18, 83], "gallery": [-59, -15, -5, 6.7],
                       "drum": [-85, -59, -8, 13], "court": [-57, -9, 6.7, 37.5], "vision": [15, 52, -11, 17]},
        "line_cams": {"c0": M["wp"]((0, -M["HY"] + 0.25, 0.16), (0, M["AY1"], 0.0), 52),
                      "c1": M["wp"]((0, -14.6, 0.9), (0, M["AY1"], 2.6), 54)},
        "sky": {"strength": M["SKY_STRENGTH"], "horizon": [0.93, 0.93, 0.92], "mid": [0.70, 0.78, 0.90], "zenith": [0.30, 0.50, 0.86]},
        # (2 January 2027) the garden's grid of planters, for the underwater lights the site draws in the water
        "pond": {"box": list(M["POND"]), "grid_x": M["GRID_X"], "grid_y": M["GRID_Y"], "half": M["PHB"]},
        "signs": {"architecture": [0, M["HY"], M["PN"][1] + 1.1], "art": [-M["HX"], 3.0, M["PSH_W"] + 1.0],
                  "vision": [M["HX"], 3.0, M["PSH_E"] + 1.0]},
        # the shafts of sun the browser draws as faint haze (30 December 2026): aperture, direction, slats (museum4.py)
        "beams": M.get("BEAMS", [])}

def join_organic(name, objs):
    """moss, mounds and rocks of a room as one mesh whose light is baked into its vertices (log-encoded colour)"""
    select_only(objs)
    bpy.ops.object.make_single_user(object=True, obdata=True)
    for o in objs:
        a = asset_of(o)
        tris = sum(len(p.vertices) - 2 for p in o.data.polygons)
        budget = (40000 if max(o.dimensions) > 3.0 else 12000) if a else 30000     # the drum's monumental rock keeps its form
        if tris > budget * 1.2:
            md = o.modifiers.new("web", "DECIMATE")
            md.ratio = budget / tris
    select_only(objs)
    bpy.ops.object.convert(target="MESH")
    for o in objs:
        if "moss" in o.name or "carpet" in o.name:
            bm = bmesh.new()
            bm.from_mesh(o.data)
            bmesh.ops.delete(bm, geom=[f for f in bm.faces if (o.matrix_world @ f.calc_center_median()).z < -0.01], context="FACES")
            bm.to_mesh(o.data)
            bm.free()
    select_only(objs)
    bpy.ops.object.join()
    g = bpy.context.view_layer.objects.active
    g.name = g.data.name = "O_" + name
    for uv in list(g.data.uv_layers)[1:]:
        g.data.uv_layers.remove(uv)
    ca = g.data.color_attributes.new("lmv", "FLOAT_COLOR", "POINT")
    g.data.color_attributes.active_color = ca
    return g


def bake_vertices(name, g):
    spp = 16 if PREVIEW else SAMPLES * 2
    select_only([g])
    sc.cycles.samples = spp
    sc.render.bake.target = "VERTEX_COLORS"
    sc.render.bake.use_pass_direct = sc.render.bake.use_pass_indirect = True
    t = time.time()
    bpy.ops.object.bake(type="COMBINED", pass_filter={"DIRECT", "INDIRECT", "DIFFUSE", "TRANSMISSION", "EMIT"}, target="VERTEX_COLORS")
    sc.render.bake.target = "IMAGE_TEXTURES"
    ca = g.data.color_attributes["lmv"]
    c = np.empty(len(ca.data) * 4, np.float32)
    ca.data.foreach_get("color", c)
    c = c.reshape(-1, 4)
    v = np.log2(1.0 + np.maximum(c[:, :3], 0.0) / R0) / LOGMAX
    c[:, :3] = np.clip(v, 0, 1)
    c[:, 3] = 1.0
    ca.data.foreach_set("color", c.ravel())
    print(f"[bake] {name} vertices {len(ca.data)} at {spp} spp in {time.time() - t:.0f} s", flush=True)


export_objs = []
for name in ["pavilion", "architecture", "gallery", "drum", "court", "bfwall", "vision", "exterior"]:
    if organic.get(name):
        og = join_organic(name, organic[name])
        if not SKIP_BAKE and (ONLY == ["all"] or name in ONLY):
            bake_vertices(name, og)
        export_objs.append(og)
        meta.setdefault("organic", []).append({"name": name, "mesh": og.name, "room": ROOM_ID[name]})
    objs = groups.get(name, [])
    if not objs:
        continue
    g = join_group(name, objs)
    lightmap_uv(g)
    area = area_of(g)
    use = max(0.05, uv_usage(g))
    want = math.sqrt(area * (DENSITY[name] * SCALE) ** 2 / use)
    res = int(min(MAXRES, max(256, 2 ** math.ceil(math.log2(max(1.0, want)) - 0.15))))
    texel = math.sqrt(use * res * res / area)
    print(f"[bake] {name}: area {area:.0f} m2, uv use {use:.2f}, {res} px -> {texel:.1f} px/m", flush=True)
    if not SKIP_BAKE and (ONLY == ["all"] or name in ONLY):
        bake_group(name, g, res)
    # keep only the light-map UVs; split off the reflective floors
    me = g.data
    for uv in [u for u in me.uv_layers if u.name != "lm"]:
        me.uv_layers.remove(uv)
    floor_idx = [i for i, s in enumerate(g.material_slots) if s.material and s.material.name in FLOOR_MATS]
    parts = [g]
    if floor_idx:
        select_only([g])
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="DESELECT")
        bpy.ops.object.mode_set(mode="OBJECT")
        for p in me.polygons:
            p.select = p.material_index in floor_idx
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.separate(type="SELECTED")
        bpy.ops.object.mode_set(mode="OBJECT")
        fl = [o for o in bpy.context.selected_objects if o != g][0]
        fl.name = fl.data.name = "F_" + name
        parts.append(fl)
    export_objs += parts
    meta["groups"].append({"name": name, "meshes": [p.name for p in parts], "res": res, "texel": round(texel, 1),
                           "lightmap": f"lm/{name}.webp", "lightmap_small": f"lm/{name}_s.webp", "room": ROOM_ID[name],
                           **({"lightmap_x": f"lm/{name}_x.webp", "lightmap_x_small": f"lm/{name}_xs.webp"} if name != "exterior" else {})})

# glass, water, the luminous ceiling
def join_simple(objs, name):
    if not objs:
        return None
    dup = []
    for o in objs:
        c = o.copy()
        c.data = o.data.copy()
        bpy.context.collection.objects.link(c)
        dup.append(c)
    select_only(dup)
    bpy.ops.object.convert(target="MESH")
    bpy.ops.object.join()
    j = bpy.context.view_layer.objects.active
    j.name = j.data.name = name
    for uv in list(j.data.uv_layers):
        j.data.uv_layers.remove(uv)
    return j


for objs, nm in ((GLASS_OBJ, "glass"), (water, "water"), (emit, "luminous")):
    j = join_simple(objs, nm)
    if j:
        export_objs.append(j)
meta["luminous"] = {"colour": [1.0, 0.985, 0.96], "strength": 2.6}


# ------------------------------------------------------------------------------------------------ export geometry
def export_glb(objs, path, materials="NONE", images="NONE"):
    select_only(objs)
    kw = dict(filepath=path, use_selection=True, export_format="GLB", export_yup=True, export_apply=True,
              export_texcoords=True, export_normals=True, export_materials=materials, export_cameras=False,
              export_lights=False, export_extras=False)
    if materials == "NONE":
        kw["export_vertex_color"] = "ACTIVE"           # the organic meshes' baked light
    if materials == "EXPORT":
        kw["export_image_format"] = images
    for _ in range(4):
        try:
            bpy.ops.export_scene.gltf(**kw)
            return
        except TypeError as e:                   # an option this exporter does not know: drop it and try again
            bad = [k for k in kw if k in str(e)]
            if not bad:
                raise
            for k in bad:
                kw.pop(k)


export_glb(export_objs, os.path.join(OUT, "museum.glb"))
print("[bake] museum.glb", round(os.path.getsize(os.path.join(OUT, "museum.glb")) / 1e6, 1), "MB", flush=True)

# vegetation: one decimated mesh per species, with every plant's transform
protos, inst = {}, []
for o in veg:
    a = asset_of(o)
    if a not in protos:
        src = bpy.data.objects["proto_" + a]
        c = src.copy()
        c.data = src.data.copy()
        bpy.context.collection.objects.link(c)
        c.hide_render = False
        c.hide_viewport = False
        c.hide_set(False)
        c.matrix_world = __import__("mathutils").Matrix.Identity(4)
        tris = sum(len(p.vertices) - 2 for p in c.data.polygons)
        if tris > WEB_TRIS.get(a, 8000) * 1.15:
            md = c.modifiers.new("web", "DECIMATE")
            md.ratio = WEB_TRIS.get(a, 8000) / tris
            select_only([c])
            bpy.ops.object.modifier_apply(modifier="web")
        c.name = c.data.name = "V_" + a
        protos[a] = c
        for slot in c.material_slots:
            if slot.material and slot.material.use_nodes:
                for n in slot.material.node_tree.nodes:
                    im = getattr(n, "image", None)
                    if im is not None and max(im.size) > 1024:
                        k = 1024 / max(im.size)
                        im.scale(max(1, int(im.size[0] * k)), max(1, int(im.size[1] * k)))
    inst.append({"a": a, "m": [round(v, 5) for row in o.matrix_world for v in row]})
export_glb(list(protos.values()), os.path.join(OUT, "veg.glb"), materials="EXPORT", images="WEBP")
meta["veg"] = {"file": "veg.glb", "instances": inst}
print("[bake] veg.glb", round(os.path.getsize(os.path.join(OUT, "veg.glb")) / 1e6, 1), "MB,", len(inst), "plants", flush=True)

# ------------------------------------------------------------------------------------------------ collision grid
CELL, GX0_, GX1_, GY0_, GY1_ = 0.1, -86.0, 56.0, -22.0, 86.0
NX, NY = int((GX1_ - GX0_) / CELL), int((GY1_ - GY0_) / CELL)
walk = np.zeros((NY, NX), bool)
height = np.full((NY, NX), -1.0, np.float32)
block = np.zeros((NY, NX), bool)
room = np.zeros((NY, NX), np.uint8)
WALK_ONLY = ("moss", "step_", "court_path", "door_threshold", "pool_", "court_soil")


def cells_of_tri(p0, p1, p2):
    xs, ys = [p0[0], p1[0], p2[0]], [p0[1], p1[1], p2[1]]
    i0, i1 = max(0, int((min(xs) - GX0_) / CELL)), min(NX - 1, int((max(xs) - GX0_) / CELL))
    j0, j1 = max(0, int((min(ys) - GY0_) / CELL)), min(NY - 1, int((max(ys) - GY0_) / CELL))
    if i1 < i0 or j1 < j0:
        return None
    ii, jj = np.meshgrid(np.arange(i0, i1 + 1), np.arange(j0, j1 + 1))
    px, py = GX0_ + (ii + 0.5) * CELL, GY0_ + (jj + 0.5) * CELL
    d = (p1[1] - p2[1]) * (p0[0] - p2[0]) + (p2[0] - p1[0]) * (p0[1] - p2[1])
    if abs(d) < 1e-9:
        return None
    a = ((p1[1] - p2[1]) * (px - p2[0]) + (p2[0] - p1[0]) * (py - p2[1])) / d
    b = ((p2[1] - p0[1]) * (px - p2[0]) + (p0[0] - p2[0]) * (py - p2[1])) / d
    inside = (a >= -0.02) & (b >= -0.02) & (1 - a - b >= -0.02)
    return jj[inside], ii[inside], a[inside], b[inside]


def mark_line(p, q):
    n = max(2, int(math.dist(p[:2], q[:2]) / (CELL * 0.5)) + 1)
    for t in np.linspace(0, 1, n):
        x, y = p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t
        i, j = int((x - GX0_) / CELL), int((y - GY0_) / CELL)
        if 0 <= i < NX and 0 <= j < NY:
            block[j, i] = True


deps = bpy.context.evaluated_depsgraph_get()
solid = [o for o in export_objs if o.name.startswith(("G_", "F_", "O_"))] + [o for o in bpy.data.objects if o.name == "glass"]
water_obj = bpy.data.objects.get("water")
for o in solid + ([water_obj] if water_obj else []):
    me = o.evaluated_get(deps).to_mesh()
    me.calc_loop_triangles()
    mw = o.matrix_world
    vs = [mw @ v.co for v in me.vertices]
    rid = 0
    for gname in ROOM_ID:
        if o.name in ("G_" + gname, "F_" + gname, "O_" + gname):
            rid = ROOM_ID[gname]
    for t in me.loop_triangles:
        p = [vs[i] for i in t.vertices]
        nz = (p[1] - p[0]).cross(p[2] - p[0]).normalized().z
        zmin, zmax = min(v.z for v in p), max(v.z for v in p)
        if o == water_obj:
            r = cells_of_tri(p[0], p[1], p[2])
            if r:
                block[r[0], r[1]] = True
            continue
        if abs(nz) > 0.6 and zmax < 0.75 and nz > 0:             # a floor, a path, a stone, moss
            r = cells_of_tri(p[0], p[1], p[2])
            if r:
                jj, ii, a, b = r
                z = a * p[0].z + b * p[1].z + (1 - a - b) * p[2].z
                walk[jj, ii] = True
                height[jj, ii] = np.maximum(height[jj, ii], z)
                if rid:
                    room[jj, ii] = rid
            continue
        if zmax > 0.42 and zmin < 1.9:                            # anything in the way of a body (moss, stones and kerbs are not)
            mark_line(p[0], p[1]); mark_line(p[1], p[2]); mark_line(p[2], p[0])
            r = cells_of_tri(p[0], p[1], p[2])
            if r:
                block[r[0], r[1]] = True
    o.evaluated_get(deps).to_mesh_clear()
# plants with trunks block a small circle; ferns and grass do not
RAD = {"olive_0": 0.5, "olive_1": 0.5, "olive_2": 0.5, "olive_thin_0": 0.3, "olive_thin_1": 0.3, "olive_thin_2": 0.3, "island_tree_01": 0.45, "island_tree_02": 0.45, "island_tree_03": 0.45, "tree_small_02": 0.3, "searsia_lucida": 0.5,
       "shrub_01": 0.45, "shrub_02": 0.45,
       "shrub_03": 0.45, "shrub_04": 0.45, "jacaranda_tree": 0.4}
for o in veg:
    rr = RAD.get(asset_of(o))
    if not rr:
        continue
    c = o.matrix_world.translation
    i0, j0 = int((c.x - GX0_) / CELL), int((c.y - GY0_) / CELL)
    k = int(rr / CELL) + 1
    for dj in range(-k, k + 1):
        for di in range(-k, k + 1):
            if (di * di + dj * dj) * CELL * CELL <= rr * rr and 0 <= j0 + dj < NY and 0 <= i0 + di < NX:
                block[j0 + dj, i0 + di] = True
# (1 January 2027) the stair: closed on the ground but for its first treads (a ramp there, as on the upper level)
def rect_cells(x0, x1, y0, y1):
    i0, i1 = int((min(x0, x1) - GX0_) / CELL), int((max(x0, x1) - GX0_) / CELL)
    j0, j1 = int((min(y0, y1) - GY0_) / CELL), int((max(y0, y1) - GY0_) / CELL)
    return slice(max(0, j0), min(NY, j1 + 1)), slice(max(0, i0), min(NX, i1 + 1)), i0, j0


def ramp(x, x0, x1, za, zb):
    return za + (zb - za) * np.clip((x - x0) / (x1 - x0), 0, 1) if abs(x1 - x0) > 1e-6 else np.full_like(x, za)


# the garden's floating slabs cross the pond: floor over the water
for (nm, a0, a1, b0, b1) in M["SLABS"]:
    js, is_, _, _ = rect_cells(a0 + 0.05, a1 - 0.05, b0 + 0.05, b1 - 0.05)
    walk[js, is_] = True
    height[js, is_] = 0.12
    block[js, is_] = False
js, is_, _, _ = rect_cells(*M["STAIR_BLOCK0"])
block[js, is_] = True
x0f, x1f, y0f, y1f = M["STAIR_FOOT0"]
js, is_, i0, _ = rect_cells(x0f, x1f, y0f, y1f)
xs_ = GX0_ + (np.arange(is_.start, is_.stop) + 0.5) * CELL
up = {r[0]: r for r in M["UPPER"]}
_, a0, a1, _, _, za, zb, _ = up["stair1"]
walk[js, is_] = True
height[js, is_] = np.maximum(0.0, ramp(xs_, a0, a1, za, zb))[None, :]
block[js, is_] = False
from scipy.ndimage import distance_transform_edt  # noqa: E402
free = walk & ~block
clear = distance_transform_edt(free) * CELL                       # metres to the nearest wall or edge
from PIL import Image  # noqa: E402
rgba = np.zeros((NY, NX, 4), np.uint8)
rgba[:, :, 0] = np.clip(np.round(clear / 0.02), 0, 255)          # clearance, 2 cm units
rgba[:, :, 1] = np.where(walk, np.clip(np.round((height + 0.3) * 255.0), 0, 255), 0)   # floor height, -0.3..0.7 m
rgba[:, :, 2] = room
rgba[:, :, 3] = 255
Image.fromarray(np.flipud(rgba)).save(os.path.join(OUT, "grid.png"), optimize=True)
meta["grid"] = {"file": "grid.png", "cell": CELL, "x0": GX0_, "y0": GY0_, "w": NX, "h": NY,
                "r": "clearance in 2 cm units", "g": "floor height (v / 255 - 0.3 m)", "b": "room id",
                "note": "row 0 of the image is the north edge (y = y0 + h * cell)"}
# (1 January 2027) the upper level: the mezzanine, the stair, the bridge and the balcony, as a second layer of the same
# lattice. Its floors are museum4's UPPER rectangles (flat, or ramps along x for the flights); their edges are the guards
# and walls, so clearance is the distance to the nearest edge. The stair's foot is on both layers: there the walker
# hands from one to the other
walk1 = np.zeros((NY, NX), bool)
height1 = np.zeros((NY, NX), np.float32)
room1 = np.zeros((NY, NX), np.uint8)
for (nm, x0, x1, y0, y1, za, zb, rid) in M["UPPER"]:
    js, is_, _, _ = rect_cells(x0, x1, y0, y1)
    xs_ = GX0_ + (np.arange(is_.start, is_.stop) + 0.5) * CELL
    walk1[js, is_] = True
    height1[js, is_] = ramp(xs_, x0, x1, za, zb)[None, :]
    room1[js, is_] = rid
clear1 = distance_transform_edt(walk1) * CELL
H1MAX = 7.6
rgba = np.zeros((NY, NX, 4), np.uint8)
rgba[:, :, 0] = np.clip(np.round(clear1 / 0.02), 0, 255)
rgba[:, :, 1] = np.where(walk1, 1 + np.clip(np.round(height1 / H1MAX * 254.0), 0, 254), 0)
rgba[:, :, 2] = room1
rgba[:, :, 3] = 255
Image.fromarray(np.flipud(rgba)).save(os.path.join(OUT, "grid_up.png"), optimize=True)
meta["grid_up"] = {"file": "grid_up.png", "hmax": H1MAX, "r": "clearance in 2 cm units",
                   "g": "0: no floor; else floor height (v - 1) / 254 * hmax m", "b": "room id", "note": "same lattice as grid"}
json.dump(meta, open(os.path.join(OUT, "world.json"), "w"), separators=(",", ":"))
print(f"[bake] upper level {int(walk1.sum())} cells", flush=True)
print(f"[bake] grid {NX}x{NY}, walkable {int(free.sum())} cells; world.json written; total {time.time() - t0:.0f} s", flush=True)
print("[done]", flush=True)
