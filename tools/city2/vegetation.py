"""
Vegetation and street life (bpy + numpy).

- Hillside chaparral (Southern California palette: low shrubs, sage-like bushes, scattered oak-like trees in the
  canyons, ice plant on the coastal bluffs), scattered on the terrain by slope, height and noise, kept off roads
  and house pads. Instanced with Geometry Nodes (one point cloud per plant, the plant mesh shared).
- Plaza trees (two rows along the pool), street trees on every downtown street, the boulevard park.
- People and cars: simple stand-ins for scale (low detail by design; documented as such).

Plants are CC0 models from Poly Haven (see the asset register).
"""
from __future__ import annotations

import glob
import json
import math
import os

import bpy
import numpy as np

import geom as G
import mats2 as M2
import plan as P


def import_ph(A, pid):
    cands = sorted(glob.glob(os.path.join(A, "ph", pid, "*", f"{pid}_*.gltf")))
    if not cands:
        print("[veg] missing", pid)
        return None
    before = {o.name for o in bpy.data.objects}
    bpy.ops.import_scene.gltf(filepath=cands[-1])
    new = [n for n in (o.name for o in bpy.data.objects) if n not in before]
    meshes = [bpy.data.objects[n] for n in new if bpy.data.objects[n].type == "MESH"]
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    mw = ob.matrix_world.copy()
    ob.parent = None
    ob.matrix_world = mw
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    for n in new:
        if n != ob.name and n in bpy.data.objects:
            bpy.data.objects.remove(bpy.data.objects[n])
    ob.name = "proto_" + pid
    for c in list(ob.users_collection):
        c.objects.unlink(ob)
    protos = bpy.data.collections.get("protos") or bpy.data.collections.new("protos")
    if protos.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(protos)
    protos.hide_render = True
    protos.objects.link(ob)
    ob.pass_index = 3
    zs = np.array([v.co.z for v in ob.data.vertices])
    ob["height"] = float(zs.max() - zs.min()) if len(zs) else 1.0
    return ob


def gn_instancer(name, proto, pts, rot, scl, coll):
    """A point cloud whose Geometry Nodes modifier instances `proto` (rot: Z angle, scl: uniform scale)."""
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(pts))
    me.vertices.foreach_set("co", np.asarray(pts, np.float32).ravel())
    a = me.attributes.new("rotz", "FLOAT", "POINT")
    a.data.foreach_set("value", np.asarray(rot, np.float32))
    b = me.attributes.new("scl", "FLOAT", "POINT")
    b.data.foreach_set("value", np.asarray(scl, np.float32))
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    ng = bpy.data.node_groups.new(name + "_gn", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    nd = ng.nodes
    gi = nd.new("NodeGroupInput")
    go = nd.new("NodeGroupOutput")
    oi = nd.new("GeometryNodeObjectInfo")
    oi.inputs["Object"].default_value = proto
    oi.inputs["As Instance"].default_value = True
    inst = nd.new("GeometryNodeInstanceOnPoints")
    rz = nd.new("GeometryNodeInputNamedAttribute")
    rz.data_type = "FLOAT"
    rz.inputs["Name"].default_value = "rotz"
    sc = nd.new("GeometryNodeInputNamedAttribute")
    sc.data_type = "FLOAT"
    sc.inputs["Name"].default_value = "scl"
    cmb = nd.new("ShaderNodeCombineXYZ")
    ng.links.new(rz.outputs["Attribute"], cmb.inputs["Z"])
    e2r = nd.new("FunctionNodeEulerToRotation") if "FunctionNodeEulerToRotation" in dir(bpy.types) else None
    ng.links.new(gi.outputs[0], inst.inputs["Points"])
    ng.links.new(oi.outputs["Geometry"], inst.inputs["Instance"])
    if e2r is not None:
        ng.links.new(cmb.outputs[0], e2r.inputs[0])
        ng.links.new(e2r.outputs[0], inst.inputs["Rotation"])
    else:
        ng.links.new(cmb.outputs[0], inst.inputs["Rotation"])
    ng.links.new(sc.outputs["Attribute"], inst.inputs["Scale"])
    ng.links.new(inst.outputs["Instances"], go.inputs[0])
    md = ob.modifiers.new("scatter", "NODES")
    md.node_group = ng
    ob.pass_index = 3
    return ob


def height_sampler(T):
    meta = json.load(open(os.path.join(T, "terrain_meta.json")))
    g = meta["grid"]
    H = np.load(os.path.join(T, "height.npy"))
    res = g["res"]

    def h(a, s):
        r = np.clip((np.asarray(a) - g["a0"]) / res, 0, H.shape[0] - 1.001)
        c = np.clip((np.asarray(s) - g["s0"]) / res, 0, H.shape[1] - 1.001)
        r0, c0 = r.astype(int), c.astype(int)
        fr, fc = r - r0, c - c0
        return (H[r0, c0] * (1 - fr) * (1 - fc) + H[r0 + 1, c0] * fr * (1 - fc) + H[r0, c0 + 1] * (1 - fr) * fc
                + H[r0 + 1, c0 + 1] * fr * fc)
    return h, H, g


def keepout_mask(T, H, g):
    """Grid mask of roads (8 m + margins) and house pads, where no shrub grows."""
    res = g["res"]
    m = np.zeros(H.shape, bool)
    for rd in json.load(open(os.path.join(T, "roads.json"))):
        q = np.array(rd["pts"])
        r = ((q[:, 0] - g["a0"]) / res).astype(int)
        c = ((q[:, 1] - g["s0"]) / res).astype(int)
        for dr in range(-2, 3):
            for dc in range(-2, 3):
                m[np.clip(r + dr, 0, H.shape[0] - 1), np.clip(c + dc, 0, H.shape[1] - 1)] = True
    for pd in json.load(open(os.path.join(T, "pads.json"))):
        r = int((pd["a"] - g["a0"]) / res)
        c = int((pd["s"] - g["s0"]) / res)
        k = int(16 / res)
        m[max(r - k, 0):r + k + 1, max(c - k, 0):c + k + 1] = True
    return m


def hillside(A, T, coll, rng, density=1.0):
    h, H, g = height_sampler(T)
    keep = keepout_mask(T, H, g)
    res = g["res"]
    gy, gx = np.gradient(H, res)
    slope = np.degrees(np.arctan(np.hypot(gx, gy)))
    from scipy import ndimage
    from PIL import Image
    cov = np.flipud(np.asarray(Image.open(os.path.join(T, "cover.png")), np.float32) / 255.0)
    nz = ndimage.zoom(rng.random((60, 60)), (H.shape[0] / 60, H.shape[1] / 60), order=3)[:H.shape[0], :H.shape[1]]
    # where plants grow: above the shore, off the flat city, moderate slopes, patchy cover
    a_ax = g["a0"] + np.arange(H.shape[0]) * res
    s_ax = g["s0"] + np.arange(H.shape[1]) * res
    AA, SS = np.meshgrid(a_ax, s_ax, indexing="ij")
    zone = (AA > -900) & (AA < 3200) & (SS > -1700) & (SS < 3000)
    ground = (H > 1.5) & (slope < 42) & ~keep & zone
    cover = cov * ground
    protos = {k: import_ph(A, k) for k in ("shrub_01", "wild_rooibos_bush", "shrub_02", "shrub_04", "island_tree_03",
                                          "crystalline_iceplant", "grass_medium_02")}
    counts = {}
    # per cell (res m) Bernoulli by cover, jittered inside the cell
    rr, cc = np.nonzero(cover > 0)
    # chaparral closes its canopy: up to three plants per 4.5 m cell where the cover map is dense
    rr, cc = np.repeat(rr, 3), np.repeat(cc, 3)
    p = np.clip(cover[rr, cc] * 1.15 * density, 0, 1)
    sel = rng.random(len(rr)) < p
    rr, cc = rr[sel], cc[sel]
    pa = a_ax[rr] + rng.uniform(-res / 2, res / 2, len(rr))
    ps = s_ax[cc] + rng.uniform(-res / 2, res / 2, len(cc))
    z = h(pa, ps)
    is_canyon = nz[rr, cc] > 0.62
    is_coast = (H[rr, cc] < 14) & (slope[rr, cc] > 8)
    kinds = np.where(is_coast, "crystalline_iceplant",
                     np.where(is_canyon & (rng.random(len(rr)) < 0.22), "island_tree_03",
                              rng.choice(["shrub_01", "wild_rooibos_bush", "shrub_02", "shrub_04", "grass_medium_02"],
                                         len(rr), p=[0.3, 0.25, 0.17, 0.13, 0.15])))
    for k, proto in protos.items():
        if proto is None:
            continue
        m = kinds == k
        if not m.any():
            continue
        target = dict(shrub_01=2.2, wild_rooibos_bush=1.7, shrub_02=2.4, shrub_04=2.0, island_tree_03=8.0,
                      crystalline_iceplant=0.35, grass_medium_02=0.6)[k]
        base = target / max(proto["height"], 0.05)
        sc = base * rng.uniform(0.7, 1.5, m.sum())
        if k == "crystalline_iceplant":
            sc = sc * 3.0
        pts = G.P2W(pa[m], ps[m], z[m] - 0.15)
        gn_instancer("veg_" + k, proto, pts, rng.uniform(0, 2 * math.pi, m.sum()), sc, coll)
        counts[k] = int(m.sum())
    return counts, protos


def trees_plaza_and_streets(A, coll, rng, protos):
    jac = import_ph(A, "jacaranda_tree")
    isl = import_ph(A, "island_tree_02")
    pts, rot, scl = {"j": [], "i": []}, {"j": [], "i": []}, {"j": [], "i": []}

    def add(key, a, s, z, target):
        proto = jac if key == "j" else isl
        pts[key].append(G.P2W(a, s, z))
        rot[key].append(rng.uniform(0, 2 * math.pi))
        scl[key].append(target / max(proto["height"], 0.1) * rng.uniform(0.85, 1.15))

    k = 0
    for a in np.arange(P.TREE_ROWS["a"][0], P.TREE_ROWS["a"][1] + 1, P.TREE_ROWS["step"]):
        for s in P.TREE_ROWS["s"]:
            add("j" if k % 3 else "i", a, s, 0.0, 9.5)
            k += 1
    # downtown street trees: both sides of every longitudinal street, every 11 m
    from towers import S_LINES, A_LINES, STREET
    for sl in S_LINES:
        for side in (-1, 1):
            s = sl + side * (STREET / 2 + 2.2)
            for a in np.arange(A_LINES[0] + 6, A_LINES[-1], 11.0):
                if any(abs(a - al) < 12 for al in A_LINES):
                    continue
                if s < P.coast_s(a) + 36:
                    continue
                add("i" if (int(a) // 11) % 2 else "j", a + rng.uniform(-1, 1), s, 0.15, 8.0)
    # boulevard park: informal groves (kept off the central sightline |s| < 14)
    for a in np.arange(A_LINES[0] + 15, A_LINES[-1], 14.0):
        if P.coast_s(a) > -60:
            break
        for s in (-55, -38, -24, 24, 38, 55):
            if rng.random() < 0.7:
                add("j" if rng.random() < 0.5 else "i", a + rng.uniform(-4, 4), s + rng.uniform(-3, 3), 0.3, rng.uniform(7, 11))
    for key, proto in (("j", jac), ("i", isl)):
        if proto is not None and pts[key]:
            gn_instancer("trees_" + key, proto, np.array(pts[key]), rot[key], scl[key], coll)
    return {"jacaranda": len(pts["j"]), "island_tree_02": len(pts["i"])}


def people_and_cars(coll, rng):
    """Low-detail stand-ins for scale: people on the plaza and promenade, cars on the downtown streets."""
    from towers import Acc, S_LINES, A_LINES
    cloth = [M2.principled(f"cloth_{i}", c, rough=0.8) for i, c in
             enumerate([(0.05, 0.05, 0.06), (0.6, 0.58, 0.52), (0.12, 0.16, 0.3), (0.45, 0.12, 0.08), (0.8, 0.78, 0.72),
                        (0.2, 0.25, 0.18)])]
    skin = M2.principled("skin", (0.42, 0.28, 0.2), rough=0.6)
    bodies = [Acc() for _ in cloth]
    heads = Acc()
    n = 0
    # a lofted silhouette (legs, hips, waist, chest, shoulders, neck, head) reads as a person at a distance
    prof = [(0.0, 0.16, 0.09), (0.45, 0.15, 0.09), (0.86, 0.19, 0.11), (1.05, 0.16, 0.1), (1.3, 0.21, 0.12),
            (1.42, 0.23, 0.12), (1.47, 0.07, 0.06), (1.52, 0.09, 0.1), (1.7, 0.09, 0.1), (1.74, 0.0, 0.0)]
    th = np.linspace(0, 2 * math.pi, 12, endpoint=False)
    for k in range(110):
        a = rng.uniform(-20, 205)
        s = rng.choice([-1, 1]) * rng.uniform(7, 70)
        x, y = G.P2W(a, s)[:2]
        hs = rng.uniform(0.92, 1.06)
        ang = rng.uniform(0, math.pi)
        ca, sa = math.cos(ang), math.sin(ang)
        secs = []
        for z, rx, ry in prof:
            ex, ey = rx * np.cos(th), ry * np.sin(th)
            secs.append(np.c_[x + ca * ex - sa * ey, y + sa * ex + ca * ey, np.full(len(th), z * hs)])
        S = np.array(secs)
        acc = bodies[int(rng.integers(0, len(cloth)))]
        Kp = len(th)
        acc.v.append(S.reshape(-1, 3))
        base = acc.n
        for i in range(len(prof) - 1):
            for j in range(Kp):
                j2 = (j + 1) % Kp
                acc.f.append(np.array([i * Kp + j, i * Kp + j2, (i + 1) * Kp + j2, (i + 1) * Kp + j]) + base)
                acc.uv.extend([(0, 0)] * 4)
        acc.n += len(prof) * Kp
        n += 1
    for i, b in enumerate(bodies):
        o = b.build(f"people_{i}", cloth[i], coll, smooth=True)
        if o:
            o.pass_index = 6
    paint = [M2.principled(f"car_{i}", c, metallic=0.6, rough=0.25, coat=1.0) for i, c in
             enumerate([(0.02, 0.02, 0.025), (0.7, 0.7, 0.7), (0.35, 0.36, 0.38), (0.25, 0.04, 0.03), (0.05, 0.1, 0.2)])]
    glass = M2.principled("car_glass", (0.02, 0.02, 0.025), rough=0.05, coat=1.0)
    cars = [Acc() for _ in paint]
    tops = Acc()
    nc = 0
    for sl in S_LINES[1:-1]:
        if abs(sl) < 80:
            continue
        for lane in (-3.5, 3.5):
            for a in np.arange(A_LINES[0] + 5, A_LINES[-1] - 5, 1.0):
                if rng.random() > 0.035 or any(abs(a - al) < 11 for al in A_LINES):
                    continue
                s = sl + lane
                if s < P.coast_s(a) + 40:
                    continue
                L, W = rng.uniform(4.3, 5.0), 1.85
                q = G.P2W(np.array([a - L / 2, a + L / 2, a + L / 2, a - L / 2]), np.array([s - W / 2, s - W / 2, s + W / 2, s + W / 2]))[:, :2]
                cars[int(rng.integers(0, len(paint)))].prism(q, 0.25, 1.0)
                q2 = G.P2W(np.array([a - L / 4, a + L / 5, a + L / 5, a - L / 4]),
                           np.array([s - W / 2 + 0.1, s - W / 2 + 0.1, s + W / 2 - 0.1, s + W / 2 - 0.1]))[:, :2]
                tops.prism(q2, 1.0, 1.45)
                nc += 1
    for i, c in enumerate(cars):
        o = c.build(f"cars_{i}", paint[i], coll)
        if o:
            o.pass_index = 2
    o = tops.build("cars_glass", glass, coll)
    if o:
        o.pass_index = 2
    return dict(people=n, cars=nc)


def build(ctx):
    A, T = ctx["A"], ctx["T"]
    coll = G.collection("vegetation")
    rng = np.random.default_rng(77)
    counts, protos = hillside(A, T, coll, rng, density=ctx.get("veg_density", 1.0))
    counts.update(trees_plaza_and_streets(A, coll, rng, protos))
    counts.update(people_and_cars(G.collection("street_life"), rng))
    ctx["info"]["vegetation"] = counts
    print("[veg]", counts)
