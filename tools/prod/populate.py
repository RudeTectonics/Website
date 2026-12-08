"""
Populate the city: Los Angeles fan palms on the downtown streets, the coastal promenade and the hillside roads;
hundreds of further hillside houses (the Phase 2 house designs, re-used as linked duplicates and placed on the
terrain facing downhill, never on roads or on each other); trees and palms in their gardens.

    python populate.py IN.blend OUT.blend --terrain TERRAIN_DIR [--houses 480] [--seed 5]

TERRAIN_DIR holds height.npy, terrain_meta.json, roads.json and pads.json from tools/city2/terrain.py.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

import bpy
import numpy as np
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "city2"))
import geom as G  # noqa: E402
import plan as P  # noqa: E402
import palms  # noqa: E402

S_COLS = [(-231.0, -169.0), (-151.0, -87.0), (87.0, 156.0), (174.0, 246.0), (264.0, 336.0), (354.0, 426.0)]


def gn_instancer(name, proto, pts, rot, scl, coll):
    """A point cloud whose Geometry Nodes modifier instances `proto` (rot: Z angle, scl: uniform scale)."""
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(pts))
    me.vertices.foreach_set("co", np.asarray(pts, np.float32).ravel())
    for attr, vals in (("rotz", rot), ("scl", scl)):
        a = me.attributes.new(attr, "FLOAT", "POINT")
        a.data.foreach_set("value", np.asarray(vals, np.float32))
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    ng = bpy.data.node_groups.new(name + "_gn", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    nd = ng.nodes
    gi, go = nd.new("NodeGroupInput"), nd.new("NodeGroupOutput")
    oi = nd.new("GeometryNodeObjectInfo")
    oi.inputs["Object"].default_value = proto
    oi.inputs["As Instance"].default_value = True
    inst = nd.new("GeometryNodeInstanceOnPoints")
    rz = nd.new("GeometryNodeInputNamedAttribute"); rz.data_type = "FLOAT"; rz.inputs["Name"].default_value = "rotz"
    sc = nd.new("GeometryNodeInputNamedAttribute"); sc.data_type = "FLOAT"; sc.inputs["Name"].default_value = "scl"
    cmb = nd.new("ShaderNodeCombineXYZ")
    ng.links.new(rz.outputs["Attribute"], cmb.inputs["Z"])
    e2r = nd.new("FunctionNodeEulerToRotation")
    ng.links.new(gi.outputs[0], inst.inputs["Points"])
    ng.links.new(oi.outputs["Geometry"], inst.inputs["Instance"])
    ng.links.new(cmb.outputs[0], e2r.inputs[0])
    ng.links.new(e2r.outputs[0], inst.inputs["Rotation"])
    ng.links.new(sc.outputs["Attribute"], inst.inputs["Scale"])
    ng.links.new(inst.outputs["Instances"], go.inputs[0])
    md = ob.modifiers.new("scatter", "NODES")
    md.node_group = ng
    ob.pass_index = 3
    return ob


class Terrain:
    def __init__(self, T):
        meta = json.load(open(os.path.join(T, "terrain_meta.json")))
        self.g = meta["grid"]
        self.H = np.load(os.path.join(T, "height.npy"))
        self.res = self.g["res"]
        self.roads = [np.array(r["pts"])[:, :2] for r in json.load(open(os.path.join(T, "roads.json")))]
        self.pads = json.load(open(os.path.join(T, "pads.json")))

    def h(self, a, s):
        H, g, res = self.H, self.g, self.res
        r = np.clip((np.asarray(a, float) - g["a0"]) / res, 0, H.shape[0] - 1.001)
        c = np.clip((np.asarray(s, float) - g["s0"]) / res, 0, H.shape[1] - 1.001)
        r0, c0 = r.astype(int), c.astype(int)
        fr, fc = r - r0, c - c0
        return (H[r0, c0] * (1 - fr) * (1 - fc) + H[r0 + 1, c0] * fr * (1 - fc) + H[r0, c0 + 1] * (1 - fr) * fc
                + H[r0 + 1, c0 + 1] * fr * fc)

    def grad(self, a, s, e=4.0):
        return ((self.h(a + e, s) - self.h(a - e, s)) / (2 * e), (self.h(a, s + e) - self.h(a, s - e)) / (2 * e))

    def road_tree(self, step=3.0):
        pts = []
        for q in self.roads:
            for i in range(len(q) - 1):
                n = max(1, int(np.linalg.norm(q[i + 1] - q[i]) / step))
                for t in np.linspace(0, 1, n, endpoint=False):
                    pts.append(q[i] + (q[i + 1] - q[i]) * t)
        return cKDTree(np.array(pts))


# zones kept free of new planting/houses (plan a0, a1, s0, s1): the precinct and its garden, the plaza
KEEP_OUT = [(120.0, 480.0, -300.0, -120.0), (-40.0, 215.0, -80.0, 80.0)]


def kept_out(a, s):
    return any(a0 < a < a1 and s0 < s < s1 for a0, a1, s0, s1 in KEEP_OUT)


def downtown_palms(rng):
    """Palm-lined downtown: the central boulevard edges and every cross street, both sidewalks."""
    pts = []
    for a in np.arange(436.0, 1380.0, 13.0):                       # central boulevard, both edges
        for s in (-80.0, 80.0, -70.0, 70.0):
            if rng.random() < 0.8:
                pts.append((a + rng.uniform(-1, 1), s + rng.uniform(-0.6, 0.6), -0.05))
    for k in range(8):                                             # cross streets (a gaps between block rows)
        c = 537.5 + 115.0 * k
        for side in (-7.5, 7.5):
            for s in np.arange(-235.0, 430.0, 15.0):
                if any(lo - 2 < s < hi + 2 for lo, hi in [(-87, 87)]) or rng.random() < 0.35:
                    continue
                pts.append((c + side, s + rng.uniform(-1, 1), -0.05))
    for lo, hi in [(-169.0, -151.0), (156.0, 174.0), (246.0, 264.0), (336.0, 354.0)]:   # long streets
        c = (lo + hi) / 2
        for side in (-6.5, 6.5):
            for a in np.arange(440.0, 1380.0, 16.0):
                if rng.random() < 0.4:
                    continue
                pts.append((a + rng.uniform(-1, 1), c + side, -0.05))
    return pts


def coast_palms(T, rng):
    pts = []
    for a in np.arange(-420.0, 2100.0, 12.0):
        cs = P.coast_s(a)
        for off in (16.0, 24.0):
            aa, ss = a + rng.uniform(-2, 2), cs + off + rng.uniform(-1.5, 1.5)
            if kept_out(aa, ss) or rng.random() < 0.15:
                continue
            z = float(T.h(aa, ss))
            if z < 0.3:
                continue
            pts.append((aa, ss, z))
    return pts


def road_palms(T, rng):
    pts = []
    for q in T.roads:
        acc = 0.0
        for i in range(len(q) - 1):
            seg = q[i + 1] - q[i]
            L = float(np.linalg.norm(seg))
            if L < 1e-6:
                continue
            d = seg / L
            nrm = np.array([-d[1], d[0]])
            t = acc
            while t < L:
                p = q[i] + d * t
                for side in (-1, 1):
                    if rng.random() < 0.45:
                        continue
                    pp = p + nrm * side * rng.uniform(6.0, 8.0)
                    if kept_out(*pp):
                        continue
                    pts.append((float(pp[0]), float(pp[1]), float(T.h(*pp))))
                t += rng.uniform(18.0, 30.0)
            acc = t - L
    return pts


def house_sites(T, rng, n_target):
    """Terrain points for new houses: moderate slopes on the residential hills, near (not on) the roads, apart from
    the existing pads and from each other; facing downhill."""
    rt = T.road_tree()
    ex = cKDTree(np.array([[p["a"], p["s"]] for p in T.pads]))
    cand = []
    R = P.RESIDENTIAL
    for a in np.arange(R["a"][0] - 200, R["a"][1], 9.0):
        for s in np.arange(R["s"][0] - 260, R["s"][1] + 200, 9.0):
            a1, s1 = a + rng.uniform(-3, 3), s + rng.uniform(-3, 3)
            if kept_out(a1, s1):
                continue
            z = float(T.h(a1, s1))
            if not (8.0 < z < 240.0):
                continue
            ga, gs = T.grad(a1, s1)
            slope = math.hypot(ga, gs)
            if not (0.05 < slope < 0.62):
                continue
            dr, _ = rt.query([a1, s1])
            if not (11.0 < dr < 120.0):
                continue
            de, _ = ex.query([a1, s1])
            if de < 30.0:
                continue
            if s1 < P.coast_s(a1) + 40:
                continue
            cand.append((a1, s1, z, -ga / max(slope, 1e-6), -gs / max(slope, 1e-6), dr))
    rng.shuffle(cand)
    cand.sort(key=lambda c: c[5] + rng.uniform(0, 60))           # nearer the roads first: neighbourhoods grow along them
    chosen, cell = [], {}
    k = 26.0
    for c in cand:
        if len(chosen) >= n_target:
            break
        ci, cj = int(c[0] // k), int(c[1] // k)
        near = [q for di in (-1, 0, 1) for dj in (-1, 0, 1) for q in cell.get((ci + di, cj + dj), [])]
        if any(math.hypot(c[0] - q[0], c[1] - q[1]) < k for q in near):
            continue
        chosen.append(c)
        cell.setdefault((ci, cj), []).append(c)
    return chosen


def house_sources():
    """Existing hillside house groups (empties H<k>_<kind>_grp) and their parts."""
    out = []
    for ob in bpy.data.objects:
        if ob.type == "EMPTY" and ob.name.startswith("H") and ob.name.endswith("_grp") and ob.children:
            out.append(ob)
    return out


def duplicate_house(src, name, coll):
    e = bpy.data.objects.new(name, None)
    coll.objects.link(e)
    for ch in src.children:
        if ch.type != "MESH":
            continue
        o = bpy.data.objects.new(f"{name}_{ch.name.split('_')[-1]}", ch.data)
        o.matrix_parent_inverse = ch.matrix_parent_inverse.copy()
        o.matrix_basis = ch.matrix_basis.copy()
        o.parent = e
        o.pass_index = ch.pass_index
        coll.objects.link(o)
    return e


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("blend"); ap.add_argument("out")
    ap.add_argument("--terrain", required=True)
    ap.add_argument("--houses", type=int, default=480)
    ap.add_argument("--seed", type=int, default=5)
    a = ap.parse_args(argv)
    bpy.ops.wm.open_mainfile(filepath=a.blend)
    rng = np.random.default_rng(a.seed)
    T = Terrain(a.terrain)
    info = {}
    # --- houses
    hcoll = G.collection("residences_infill")
    srcs = house_sources()
    sites = house_sites(T, rng, a.houses)
    garden_trees, garden_palms = [], []
    for i, (ha, hs, hz, fa, fs, _) in enumerate(sites):
        src = srcs[int(rng.integers(0, len(srcs)))]
        e = duplicate_house(src, f"HI{i}_grp", hcoll)
        G.place(e, ha, hs, hz + 0.25, math.atan2(-fs, fa) + rng.uniform(-0.25, 0.25))
        # garden: a tree beside the house, palms on the downhill side
        for k in range(int(rng.integers(1, 3))):
            ang = rng.uniform(0, 2 * math.pi)
            ta, ts = ha + math.cos(ang) * rng.uniform(12, 20), hs + math.sin(ang) * rng.uniform(12, 20)
            garden_trees.append((ta, ts, float(T.h(ta, ts))))
        for k in range(int(rng.integers(1, 4))):
            pa_, ps_ = ha + fa * rng.uniform(9, 14) + rng.uniform(-9, 9), hs + fs * rng.uniform(9, 14) + rng.uniform(-9, 9)
            garden_palms.append((pa_, ps_, float(T.h(pa_, ps_))))
    info["houses_added"] = len(sites)
    info["house_sources"] = len(srcs)
    # --- palms
    pcoll = G.collection("palms")
    protos_coll = G.collection("palm_protos")
    protos = palms.prototypes(protos_coll)
    for ob in protos:
        ob.hide_render = False
        ob.location = (0, 0, -500)        # prototypes parked under the ground
    groups = dict(downtown=downtown_palms(rng), coast=coast_palms(T, rng), roads=road_palms(T, rng), gardens=garden_palms)
    for gname, pts in groups.items():
        if not pts:
            continue
        idx = rng.integers(0, len(protos), len(pts))
        for k, proto in enumerate(protos):
            sel = [p for p, j in zip(pts, idx) if j == k]
            if not sel:
                continue
            W = [G.P2W(p[0], p[1], p[2]) for p in sel]
            gn_instancer(f"palms_{gname}_{k}", proto, W, rng.uniform(0, 2 * math.pi, len(sel)),
                         rng.uniform(0.8, 1.18, len(sel)), pcoll)
        info[f"palms_{gname}"] = len(pts)
    # --- garden trees around the new houses (the city's existing tree prototypes)
    tree_protos = [o for o in bpy.data.objects if o.name.startswith("proto_") and "tree" in o.name and o.type == "MESH"]
    if tree_protos and garden_trees:
        idx = rng.integers(0, len(tree_protos), len(garden_trees))
        for k, proto in enumerate(tree_protos):
            sel = [p for p, j in zip(garden_trees, idx) if j == k]
            if sel:
                gn_instancer(f"trees_gardens_{k}", proto, [G.P2W(*p) for p in sel],
                             rng.uniform(0, 2 * math.pi, len(sel)), rng.uniform(0.7, 1.1, len(sel)), pcoll)
        info["garden_trees"] = len(garden_trees)
    bpy.ops.wm.save_as_mainfile(filepath=a.out, compress=False)
    json.dump(info, open(os.path.splitext(a.out)[0] + "_populate.json", "w"), indent=1)
    print("[populate]", info)


if __name__ == "__main__":
    main()
