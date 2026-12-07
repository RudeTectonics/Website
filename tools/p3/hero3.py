"""
Assemble the Phase 3 hero district on top of the preserved Phase 2 city.

    python hero3.py --base c6.blend --tex TEXDIR --skies SKYDIR --out OUT.blend
                    [--museum A|B|C|none] [--sky ES037B] [--plaza] [--towers] [--trees]

Opens the Phase 2 scene (terrain, ocean, downtown, hills, planting), removes what Phase 3 replaces (the Phase 2
museum and plaza, six sculptural towers, trees and stand-in people on the plaza), and adds the Phase 3 sky, plaza,
museum concept and signature towers. The Phase 2 master plan, infrastructure and supporting buildings are kept.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time

import bpy
import bmesh
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "city2"))
sys.path.insert(0, os.path.join(HERE, "..", "master"))
import geom as G  # noqa: E402
import mats3  # noqa: E402
import sky3  # noqa: E402

# Phase 2 towers replaced by the six signature towers (block row/col -> prefix)
REPLACED_TOWERS = ["T31_", "T32_", "T62_", "T13_", "T24_", "T40_"]
CLEAR = dict(a=(-45.0, 330.0), s=(-135.0, 135.0))           # plaza + museum zone: old trees and stand-ins removed


def delete_objects(obs):
    for o in list(obs):
        if o is not None and o.name in bpy.data.objects:
            bpy.data.objects.remove(o, do_unlink=True)


def in_zone(co, zone):
    a, s = G.W2P(co[:, 0], co[:, 1])
    return (a > zone["a"][0]) & (a < zone["a"][1]) & (s > zone["s"][0]) & (s < zone["s"][1])


def near_sunline(co, half=13.0):
    """Points within `half` metres of the hero camera's lines of sight to the sunset studies' suns (beyond a = 300)."""
    import museum3
    a, s = G.W2P(co[:, 0], co[:, 1])
    cam = museum3.CAM
    hit = np.zeros(len(a), bool)
    for d, _ in museum3.SUNS:
        line = cam["s"] + (a - cam["a"]) * math.tan(math.radians(d))
        hit |= (a > 300.0) & (np.abs(s - line) < half)
    return hit


def delete_verts_in(ob, zone, sunline=False):
    me = ob.data
    co = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    mw = np.array(ob.matrix_world)
    cw = co @ mw[:3, :3].T + mw[:3, 3]
    kill = near_sunline(cw) if sunline else in_zone(cw, zone)
    if not kill.any():
        return 0
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.verts[i] for i in np.nonzero(kill)[0]], context="VERTS")
    bm.to_mesh(me)
    bm.free()
    return int(kill.sum())


def strip_phase2(info):
    removed = {}
    for cname in ("museum",):
        c = bpy.data.collections.get(cname)
        if c:
            removed[cname] = len(c.objects)
            delete_objects(list(c.objects))
    c = bpy.data.collections.get("plaza")
    if c:
        keep = {"city_ground"}
        obs = [o for o in c.objects if o.name not in keep]
        removed["plaza"] = len(obs)
        delete_objects(obs)
    tw = [o for o in bpy.data.objects if o.name.startswith(tuple(REPLACED_TOWERS))]
    removed["towers_objects"] = len(tw)
    delete_objects(tw)
    for name in ("trees_j", "trees_i"):
        ob = bpy.data.objects.get(name)
        if ob:
            removed[name] = delete_verts_in(ob, CLEAR)
            removed[name + "_sunline"] = delete_verts_in(ob, None, sunline=True)
    c = bpy.data.collections.get("street_life")
    if c:
        for ob in c.objects:
            if ob.name.startswith("people"):
                removed[ob.name] = delete_verts_in(ob, CLEAR)
    # the Phase 2 sun and world
    for o in [o for o in bpy.data.objects if o.type == "LIGHT"]:
        bpy.data.objects.remove(o, do_unlink=True)
    info["removed"] = removed


def city_ground_check():
    ob = bpy.data.objects.get("city_ground")
    if ob is None:
        return None
    zs = [v.co.z for v in ob.data.vertices]
    return dict(zmin=min(zs), zmax=max(zs))


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--tex", required=True)
    ap.add_argument("--skies", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--museum", default="B")
    ap.add_argument("--sky", default="ES037B")
    ap.add_argument("--sky-strength", type=float, default=None)
    ap.add_argument("--sun-mult", type=float, default=1.0)
    ap.add_argument("--parts", default="plaza,museum,towers,trees")
    a = ap.parse_args(argv)
    t0 = time.time()
    os.environ["P3_BUILD"] = os.path.dirname(os.path.abspath(a.out))
    bpy.ops.wm.open_mainfile(filepath=a.base)
    info = {}
    strip_phase2(info)
    info["city_ground"] = city_ground_check()
    M = mats3.library(a.tex)
    f, strength, warm, *rest = sky3.SKIES[a.sky]
    info["sky"] = sky3.build(os.path.join(a.skies, f), a.sky_strength or strength, sun_mult=a.sun_mult, warm=warm,
                             sun_el=rest[0] if rest else None)
    info["sky"]["name"] = a.sky
    parts = set(a.parts.split(","))
    ctx = dict(info=info)
    if "plaza" in parts:
        import plaza3
        _, trees = plaza3.build(ctx, M)
        if "trees" in parts:
            proto = bpy.data.objects.get("proto_jacaranda_tree")
            if proto is not None:
                co = np.empty(len(proto.data.vertices) * 3, np.float32)
                proto.data.vertices.foreach_get("co", co)
                zs = co[2::3]
                hgt = float(zs.max() - zs.min())
                ob = plaza3.grove_trees(ctx, trees, proto, G.collection("plaza3"))
                sc = ob.data.attributes["scl"]
                vals = np.empty(len(sc.data), np.float32)
                sc.data.foreach_get("value", vals)
                sc.data.foreach_set("value", (vals * 11.5 / hgt).astype(np.float32))
                info["grove_tree_height_m"] = 11.5
            info["planting"] = plaza3.ground_planting(ctx, G.collection("plaza3"))
    if "museum" in parts and a.museum != "none":
        import museum3
        museum3.build(a.museum, M)
        info["museum"] = a.museum
    if "towers" in parts:
        try:
            import towers3
            info["towers"] = towers3.build(M)
        except ImportError:
            info["towers"] = "not built"
    if "residences" in parts:
        import residences3
        here = os.path.dirname(os.path.abspath(a.base))
        info["residences3"] = residences3.build(M, os.path.join(here, "..", "terrain"), os.path.splitext(a.base)[0] + ".json")
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    info["build_seconds"] = round(time.time() - t0, 1)
    bpy.ops.wm.save_as_mainfile(filepath=a.out, compress=False)
    json.dump(info, open(os.path.splitext(a.out)[0] + ".json", "w"), indent=1, default=str)
    print("[hero3] saved", a.out, info["build_seconds"], "s")


if __name__ == "__main__":
    main()
