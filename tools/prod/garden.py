"""
The arrival garden: a contemporary, Japanese-inspired public garden on the arrival side of the glass precinct, the
first place a visitor stands. Composed for the arrival view (eye at plan (184, -237), looking toward the Meridian
tower at (832, -200)): foreground moss, rocks and pine framing; a dark reflecting pond that mirrors the tower, crossed
by stepping stones toward the museum; a raked-gravel dry garden with moss-covered rocks; moss mounds, pines and
ornamental trees; a board-formed concrete wall with a long slot window; flat stone paths, a bench, low warm lights.

    python garden.py IN.blend OUT.blend --tex P3/mat2k --ph PH_DIR [--ph2 PH_DIR2]

Works on any scene that holds the precinct (`launch_root`, `L_land`): the city world for stills and the standalone
precinct for the real-time bake. The garden's ground replaces the forecourt gravel and meadow inside GARDEN.

Plants and rocks are CC0 Poly Haven models (pine_sapling_medium, tree_small_02, jacaranda_tree,
shrub_01-04, fern_02, grass_medium_02, rock_moss_set_01/02, boulder_01, namaqualand_boulder_02, stone_01), imported
once and placed as linked duplicates.
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import os
import sys

import bpy
import bmesh  # noqa: E402  (after bpy)
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "p3"))
sys.path.insert(0, os.path.join(HERE, "..", "city2"))
import arch as A  # noqa: E402
import geom as G  # noqa: E402

TRI_BUDGET = {"pine_sapling_medium": 750000, "jacaranda_tree": 240000, "tree_small_02": 200000, "shrub_01": 60000}
GARDEN = dict(a0=150.0, a1=224.0, s0=-266.0, s1=-172.0)
EYE = (184.0, -237.0)            # arrival eye; the view looks along +a toward the Meridian tower (18 mm, pitched up 13 deg)
POND = dict(ca=210.0, cs=-238.0, ra=8.8, rs=16.5)
DRY = dict(a0=196.0, a1=223.0, s0=-268.0, s1=-257.0)        # raked gravel, left of the pond
MOUNDS = [(190.0, -249.0, 0.55, 5.5), (189.0, -226.0, 0.6, 5.0), (176.0, -246.0, 0.5, 6.0), (174.0, -226.0, 0.45, 6.0),
          (160.0, -206.0, 1.1, 9.0), (176.0, -192.0, 0.8, 7.0), (205.0, -192.0, 0.8, 8.0), (219.0, -184.0, 0.6, 6.0),
          (156.0, -244.0, 0.6, 6.0), (202.0, -214.0, 0.4, 5.0)]
STEPS = [(197.5, -241.0), (200.2, -242.4), (203.0, -241.2), (205.8, -242.6), (208.6, -241.4), (211.4, -242.8),
         (214.2, -241.6), (217.0, -243.0), (219.8, -241.8), (222.6, -243.0)]
PATH = [(152.0, -221.0), (156.0, -223.5), (160.5, -226.0), (165.0, -228.5), (169.5, -231.0), (174.0, -233.5),
        (178.0, -235.5), (181.5, -237.2), (185.0, -238.4), (188.5, -239.4), (192.0, -240.2), (195.0, -240.8)]
WALL = dict(a0=199.0, a1=224.0, s=-219.5, h=3.4, t=0.45, slot=(203.0, 220.0, 1.5, 1.9))
BENCH = (170.0, -219.0)
LIGHTS = [(159.0, -221.0), (168.0, -227.0), (176.0, -232.5), (186.0, -236.0), (193.5, -238.0), (198.5, -245.5),
          (222.0, -246.5), (199.0, -224.0), (212.0, -224.5), (205.0, -258.0)]
# Poly Haven placements: (asset, a, s, target height m, rotation deg). The view frame is about +-37 deg about +a.
PLANTS = [
    ("pine_sapling_medium", 195.5, -246.5, 6.5, 20),     # left frame: a pine leaning over the water
    ("pine_sapling_medium", 214.0, -262.0, 5.0, 140),    # beyond the dry garden
    ("pine_sapling_medium", 190.0, -228.5, 2.2, 0),
    ("tree_small_02", 194.0, -228.0, 5.8, 30),            # right frame: ornamental tree
    ("tree_small_02", 168.0, -244.0, 4.5, 190), ("tree_small_02", 160.0, -212.0, 4.0, 90),
    ("jacaranda_tree", 214.0, -210.0, 9.0, 0), ("jacaranda_tree", 152.0, -182.0, 8.0, 120),
]
ROCKS = [
    ("rock_moss_set_01", 192.5, -240.0, 0.9, 10), ("rock_moss_set_02", 199.0, -233.0, 0.8, 80),
    ("rock_moss_set_01", 219.0, -253.0, 0.8, 200), ("boulder_01", 204.0, -262.5, 1.2, 30),
    ("boulder_01", 213.5, -265.0, 0.8, 160), ("namaqualand_boulder_02", 208.0, -259.5, 0.9, 260),
    ("rock_moss_set_02", 221.0, -226.0, 0.6, 300), ("stone_01", 196.0, -251.0, 0.5, 40),
]
SCATTER = [  # (asset, count, region (a0, a1, s0, s1), height range)
    ("shrub_01", 10, (152.0, 222.0, -214.0, -176.0), (0.8, 1.4)),
    ("shrub_02", 14, (176.0, 200.0, -260.0, -244.0), (0.6, 1.1)),
    ("shrub_01", 6, (176.0, 192.0, -236.0, -224.0), (0.7, 1.2)),
    ("shrub_04", 8, (180.0, 200.0, -232.0, -222.0), (0.5, 0.9)),
    ("fern_02", 24, (186.0, 200.0, -236.0, -224.0), (0.4, 0.8)),
    ("grass_medium_02", 70, (198.0, 222.0, -258.0, -218.0), (0.5, 0.9)),
    ("grass_medium_02", 50, (184.0, 198.0, -254.0, -242.0), (0.4, 0.7)),
    ("grass_medium_02", 40, (176.0, 196.0, -236.0, -226.0), (0.4, 0.7)),
]


def pond_f(a, s):
    th = np.arctan2((s - POND["cs"]) / POND["rs"], (a - POND["ca"]) / POND["ra"])
    k = 1.0 + 0.12 * np.sin(2 * th + 0.7) + 0.07 * np.sin(3 * th + 2.1) + 0.05 * np.sin(5 * th)
    return np.sqrt(((a - POND["ca"]) / POND["ra"]) ** 2 + ((s - POND["cs"]) / POND["rs"]) ** 2) / k


def ground_h(a, s):
    a, s = np.asarray(a, float), np.asarray(s, float)
    h = np.full(np.broadcast(a, s).shape, 0.03)
    for ma, ms, mh, mr in MOUNDS:
        h += mh * np.exp(-(((a - ma) ** 2 + (s - ms) ** 2) / (mr * mr)))
    f = pond_f(a, s)
    rim = np.clip((1.12 - f) / 0.12, 0, 1)                     # rim: the mounds ease down to the water
    h = h * (1 - rim) + 0.03 * rim
    basin = np.clip((1.0 - f) / 0.18, 0, 1)
    h -= 0.55 * basin ** 1.5
    return h


def import_ph(asset, dirs):
    """Import a Poly Haven glTF once; return a single joined mesh object (origin at base centre, unit native)."""
    ob = bpy.data.objects.get("phproto_" + asset)
    if ob is not None:
        return ob
    cands = []
    for d in dirs:
        cands += glob.glob(os.path.join(d, asset, "**", "*.gltf"), recursive=True)
    if not cands:
        print("[garden] missing asset", asset)
        return None
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=sorted(cands)[-1])
    new = [o for o in bpy.data.objects if o not in before]
    new_names = [o.name for o in new]
    meshes = [o for o in new if o.type == "MESH"]
    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
    if len(meshes) > 1:
        bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    budget = TRI_BUDGET.get(asset, 120000)
    if len(ob.data.polygons) > budget:                 # film-resolution scans: decimate to a render budget
        md = ob.modifiers.new("dec", "DECIMATE")
        md.ratio = budget / len(ob.data.polygons)
        bpy.ops.object.modifier_apply(modifier="dec")
    keep = ob.name
    for n in new_names:
        o = bpy.data.objects.get(n)
        if o is not None and n != keep:
            bpy.data.objects.remove(o, do_unlink=True)
    vs = np.array([v.co[:] for v in ob.data.vertices])
    lo, hi = vs.min(0), vs.max(0)
    ob.data.transform(__import__("mathutils").Matrix.Translation((-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2])))
    ob.name = ob.data.name = "phproto_" + asset
    ob["native_height"] = float(hi[2] - lo[2])
    for c in ob.users_collection:
        c.objects.unlink(ob)
    pc = G.collection("garden_protos")
    pc.objects.link(ob)
    ob.location = (0, 0, -400)
    return ob


def mat(name, tex, tid, scale, tint, rough_add=0.0, normal=0.8):
    import mats3
    mats3.TEX = tex
    return bpy.data.materials.get(name) or mats3.pbr(name, tid, scale, tint=tint, rough_add=rough_add, normal=normal, vary=0.0)


def raked_gravel(tex):
    """Gravel with fine raked lines (a wave bump along s)."""
    m = bpy.data.materials.get("garden_gravel_raked")
    if m is not None:
        return m
    m = mat("garden_gravel_raked", tex, "Gravel022", 1.4, (0.78, 0.76, 0.72), rough_add=0.15, normal=0.5)
    nt = m.node_tree
    b = [n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"][0]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    wv = nt.nodes.new("ShaderNodeTexWave")
    wv.inputs["Scale"].default_value = 0.0
    wv.wave_type = "BANDS"
    wv.bands_direction = "Y"
    wv.inputs["Scale"].default_value = 1.6
    wv.inputs["Distortion"].default_value = 0.4
    nt.links.new(tc.outputs["Object"], wv.inputs["Vector"])
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.35
    bp.inputs["Distance"].default_value = 0.02
    nt.links.new(wv.outputs["Fac"], bp.inputs["Height"])
    if b.inputs["Normal"].is_linked:
        nt.links.new(b.inputs["Normal"].links[0].from_socket, bp.inputs["Normal"])
    nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    return m


def build_ground(coll, parent, tex, step=0.6):
    """Heightfield ground (local x = s, y = a) with moss, raked gravel and dark pond-bed materials."""
    moss = mat("garden_moss", tex, "Grass004", 2.2, (0.30, 0.40, 0.20), rough_add=0.15, normal=1.0)
    gravel = raked_gravel(tex)
    bed = mat("garden_pond_bed", tex, "Rock058", 2.0, (0.22, 0.21, 0.2), normal=0.8)
    a_s = np.arange(GARDEN["a0"], GARDEN["a1"] + 1e-6, step)
    s_s = np.arange(GARDEN["s0"], GARDEN["s1"] + 1e-6, step)
    AA, SS = np.meshgrid(a_s, s_s, indexing="ij")
    H = ground_h(AA, SS)
    na, ns = AA.shape
    V = np.stack([SS.ravel(), AA.ravel(), H.ravel()], -1)
    F, MI = [], []
    for i in range(na - 1):
        for j in range(ns - 1):
            q = [i * ns + j, i * ns + j + 1, (i + 1) * ns + j + 1, (i + 1) * ns + j]
            ca, cs = (a_s[i] + a_s[i + 1]) / 2, (s_s[j] + s_s[j + 1]) / 2
            if pond_f(ca, cs) < 1.03:
                k = 2
            elif DRY["a0"] < ca < DRY["a1"] and DRY["s0"] < cs < DRY["s1"] and pond_f(ca, cs) > 1.25:
                k = 1
            else:
                k = 0
            F.append(q)
            MI.append(k)
    ob = G.fast_mesh("L_garden_ground", V, np.array(F), mats=[moss, gravel, bed], mat_idx=np.array(MI), coll=coll)
    ob.parent = parent
    return ob


def build_hard(coll, parent, M, rng):
    """Pond water, stepping stones, path slabs, the wall, the bench, the light posts (local x = s, y = a)."""
    hard = A.MB("L_garden_stone")
    # stepping stones across the pond (granite, irregular)
    for (pa, ps) in STEPS:
        ring = A.superellipse(rng.uniform(1.0, 1.3), rng.uniform(0.8, 1.1), 2.4, 20)
        ring = A.rot2(ring, rng.uniform(0, math.pi)) + [ps, pa]
        hard.prism(ring, -0.08, 0.16 + rng.uniform(0, 0.04), M["granite"])
    # path: flat travertine slabs with moss joints, slightly rotated
    for (pa, ps) in PATH:
        ring = A.rot2(A.rrect(rng.uniform(1.6, 2.1), rng.uniform(0.9, 1.15), 0.08, 2), rng.uniform(-0.25, 0.25))
        ring = ring + [ps, pa]
        h = float(ground_h(pa, ps))
        hard.prism(ring, h - 0.15, h + 0.06, M["travertine_pave"])
    # the bench: a monolithic travertine block with a timber seat
    hard.prism(A.rrect(0.55, 3.6, 0.05, 2) + [BENCH[1], BENCH[0]], 0.0, 0.42, M["travertine"])
    hard.prism(A.rrect(0.62, 3.7, 0.04, 2) + [BENCH[1], BENCH[0]], 0.42, 0.47, M["wood"])
    stone = hard.build(coll)
    stone.parent = parent
    # board-formed concrete wall with a long slot window
    wall = A.MB("L_garden_wall")
    w = WALL
    t = w["t"] / 2
    sl = w["slot"]
    for (a0, a1, z0, z1) in [(w["a0"], w["a1"], 0.0, sl[2]), (w["a0"], w["a1"], sl[3], w["h"]),
                             (w["a0"], sl[0], sl[2], sl[3]), (sl[1], w["a1"], sl[2], sl[3])]:
        wall.prism(np.array([[w["s"] - t, a0], [w["s"] + t, a0], [w["s"] + t, a1], [w["s"] - t, a1]]), z0, z1,
                   M["concrete_board"])
    wl = wall.build(coll)
    wl.parent = parent
    # low light posts (warm), the light source itself is a small emissive lens
    lp = A.MB("L_garden_lum")
    for (pa, ps) in LIGHTS:
        h = float(ground_h(pa, ps))
        ring = A.superellipse(0.16, 0.16, 2.0, 12) + [ps, pa]
        lp.prism(ring, h, h + 0.5, M["dark_metal"])
        lp.prism(ring * 0.98 + [0, 0], h + 0.5, h + 0.56, M["lamp_warm"])
    lum = lp.build(coll)
    lum.parent = parent
    # pond water (a sheet over the basin, slightly below the rim)
    wt = A.MB("L_garden_water")
    th = np.linspace(0, 2 * np.pi, 96, endpoint=False)
    k = 1.0 + 0.12 * np.sin(2 * th + 0.7) + 0.07 * np.sin(3 * th + 2.1) + 0.05 * np.sin(5 * th)
    ring = np.stack([POND["cs"] + POND["rs"] * 1.02 * k * np.sin(th), POND["ca"] + POND["ra"] * 1.02 * k * np.cos(th)], -1)
    wt.fill(np.c_[ring, np.full(len(ring), -0.06)], M["water"], True)
    wo = wt.build(coll)
    wo.parent = parent
    # a real light in each post, so the stones and plants get warm pools of light (renders only)
    for i, (pa, ps) in enumerate(LIGHTS):
        h = float(ground_h(pa, ps))
        ld = bpy.data.lights.new(f"garden_light_{i}", "POINT")
        ld.energy = 18.0
        ld.color = (1.0, 0.72, 0.45)
        ld.shadow_soft_size = 0.08
        lo = bpy.data.objects.new(f"garden_light_{i}", ld)
        coll.objects.link(lo)
        lo.parent = parent
        lo.location = (ps, pa, h + 0.62)
    return [stone, wl, lum, wo]


def place_assets(coll, parent, dirs, rng):
    placed = {}
    items = list(PLANTS) + list(ROCKS)
    for (asset, n, reg, hr) in SCATTER:
        for _ in range(n):
            pa, ps = rng.uniform(reg[0], reg[1]), rng.uniform(reg[2], reg[3])
            if pond_f(pa, ps) < 1.1 or (DRY["a0"] < pa < DRY["a1"] and DRY["s0"] < ps < DRY["s1"]):
                continue
            items.append((asset, pa, ps, rng.uniform(*hr), rng.uniform(0, 360)))
    for (asset, pa, ps, height, rot) in items:
        src = import_ph(asset, dirs)
        if src is None:
            continue
        o = bpy.data.objects.new(f"garden_{asset}_{placed.get(asset, 0)}", src.data)
        coll.objects.link(o)
        o.parent = parent
        k = height / max(src["native_height"], 1e-3)
        o.scale = (k, k, k)
        o.location = (ps, pa, float(ground_h(pa, ps)) - (0.15 if "rock" in asset or "boulder" in asset else 0.02))
        o.rotation_euler = (0, 0, math.radians(rot))
        o["garden_asset"] = asset
        placed[asset] = placed.get(asset, 0) + 1
    return placed


def clear_land(rect):
    """Delete the forecourt gravel / meadow faces of L_land inside the garden rectangle (tested in plan coordinates)."""
    ob = bpy.data.objects.get("L_land")
    if ob is None:
        return 0
    mw = ob.matrix_world
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    gone = []
    for f in bm.faces:
        w = mw @ f.calc_center_median()
        pa, ps = G.W2P(w.x, w.y)[:2]
        if rect["a0"] - 0.1 < pa < rect["a1"] + 0.1 and rect["s0"] - 0.1 < ps < rect["s1"] + 0.1:
            gone.append(f)
    bmesh.ops.delete(bm, geom=gone, context="FACES")
    bm.to_mesh(ob.data)
    bm.free()
    return len(gone)


def build(tex, dirs, seed=3):
    import mats3
    sys.path.insert(0, os.path.join(HERE, "..", "prod"))
    from towers_p import materials
    M = materials(tex)
    M["concrete_board"] = bpy.data.materials.get("concrete_board") or mats3.board_formed()
    M["wood"] = bpy.data.materials.get("wood_warm") or mats3.library(tex)["wood"]
    parent = bpy.data.objects.get("launch_root")
    coll = G.collection("garden")
    rng = np.random.default_rng(seed)
    info = dict(cleared_faces=clear_land(GARDEN))
    build_ground(coll, parent, tex)
    build_hard(coll, parent, M, rng)
    info["assets"] = place_assets(coll, parent, dirs, rng)
    return info


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("blend"); ap.add_argument("out")
    ap.add_argument("--tex", required=True)
    ap.add_argument("--ph", action="append", required=True)
    a = ap.parse_args(argv)
    bpy.ops.wm.open_mainfile(filepath=a.blend)
    info = build(a.tex, a.ph)
    bpy.ops.wm.save_as_mainfile(filepath=a.out, compress=False)
    json.dump(info, open(os.path.splitext(a.out)[0] + "_garden.json", "w"), indent=1)
    print("[garden]", info)


if __name__ == "__main__":
    main()
