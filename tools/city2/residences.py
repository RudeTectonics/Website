"""
Hillside and cliffside residences (bpy + numpy).

Hillside (Hollywood Hills / Malibu character): houses on the graded pads along the contour roads (terrain.py), each
facing downhill to the view. Eight typologies: minimalist concrete, glass pavilion, cantilevered, terraced,
courtyard, sculptural villa, embedded (earth-sheltered), multi-level. Every house stands on its pad; the downhill
edge has a concrete plinth or retaining wall that reaches into the slope, so nothing floats and nothing is buried.

Cliffside: houses on the headland's cliff edge, stepping down the rock face in two or three cantilevered levels
anchored by a concrete core set into the cliff, with a pool terrace on top and a stair.

Roads: asphalt ribbons along the contour roads; retaining walls on the uphill side where the cut is deep.
"""
from __future__ import annotations

import json
import math
import os

import bpy
import numpy as np

import geom as G
import mats2 as M2
import plan as P
from towers import Acc, offset_outline, rot2


def house_mats(A, MM):
    return dict(
        concrete=MM["precast"], wall=MM["wall"], glass=M2.curtain_wall("cw_house", glass=(0.05, 0.06, 0.06), mullion=(0.12, 0.12, 0.12),
                                                                        module=2.4, floor=3.3, spandrel_frac=0.1, lit=0.6,
                                                                        warmth=(1.0, 0.74, 0.48)),
        render=M2.principled("white_render", (0.82, 0.8, 0.76), rough=0.7),
        timber=M2.principled("timber_cladding", (0.34, 0.22, 0.13), rough=0.6),
        pool=M2.principled("pool_water", (0.06, 0.32, 0.36), rough=0.03, coat=0.6),
        deck=MM["paving"], roof=M2.principled("green_roof", (0.12, 0.14, 0.07), rough=0.95),
        stone=M2.textured(A, "stone_wall", "red_sandstone_wall", 3.0, tint=(0.95, 0.88, 0.8)),
        shell=M2.shell("villa_shell", color=(0.85, 0.84, 0.81), rough=0.32),
    )


def rect(w, d, cx=0.0, cy=0.0):
    return np.array([(cx - w / 2, cy - d / 2), (cx + w / 2, cy - d / 2), (cx + w / 2, cy + d / 2), (cx - w / 2, cy + d / 2)])


class House:
    """Collects solids per material in the house's local frame (+y = downhill / the view)."""

    def __init__(self):
        self.parts = {}

    def add(self, mat, outline, z0, z1):
        self.parts.setdefault(mat, Acc()).prism(outline, z0, z1)

    def build(self, name, mats, coll):
        obs = []
        for k, acc in self.parts.items():
            ob = acc.build(f"{name}_{k}", mats[k], coll)
            if ob is not None:
                ob.pass_index = 2
                obs.append(ob)
        return obs


def plinth(h, w, depth=7.0, y=9.0, mat="concrete"):
    """A concrete plinth under the downhill edge, reaching `depth` m into the falling slope."""
    h.add(mat, rect(w, 3.0, 0, y), -depth, 0.0)


def t_concrete(h, rng):
    w = rng.uniform(18, 24)
    h.add("wall", rect(w, 11, 0, -2), 0, 3.6)
    h.add("glass", rect(w - 1, 0.4, 0, 3.6), 0.2, 3.4)
    h.add("wall", rect(w * 0.6, 9, -w * 0.18, -4), 3.6, 7.0)
    h.add("glass", rect(w * 0.6 - 1, 0.4, -w * 0.18, 0.6), 3.8, 6.8)
    h.add("deck", rect(w + 2, 6, 0, 6.5), -0.3, 0.0)
    h.add("pool", rect(w * 0.7, 3.2, w * 0.1, 7.0), -0.25, -0.05)
    plinth(h, w + 2)


def t_glass(h, rng):
    w = rng.uniform(16, 22)
    h.add("glass", rect(w - 2, 10, 0, -1), 0, 3.2)
    h.add("render", rect(w + 3, 14, 0, 0), 3.2, 3.6)         # floating roof slab, deep overhangs
    for x in (-w / 2, w / 2):
        for y in (-6.5, 5.5):
            h.add("render", rect(0.25, 0.25, x, y), 0, 3.2)
    h.add("deck", rect(w + 4, 7, 0, 7.5), -0.3, 0.0)
    h.add("pool", rect(4, 6, w / 2 - 2, 7.5), -0.25, -0.05)
    plinth(h, w + 4, y=10.5)


def t_cantilever(h, rng):
    L = rng.uniform(24, 30)
    h.add("stone", rect(10, 12, 0, -5), 0, 3.4)               # anchoring base on the pad
    h.add("timber", rect(8.5, L, 0, L / 2 - 8), 3.4, 7.0)     # the long box cantilevers toward the view
    h.add("glass", rect(8.0, 0.5, 0, L - 8 + 0.0), 3.6, 6.8)
    h.add("glass", rect(0.4, L - 14, 4.3, L / 2 - 4), 3.8, 6.6)
    h.add("concrete", rect(2.0, 2.0, 0, 6.0), -8.0, 3.4)     # a column and strut down to the slope
    h.add("deck", rect(12, 5, -9, 4), -0.3, 0.0)
    h.add("pool", rect(8, 3, -9, 4), -0.25, -0.05)


def t_terraced(h, rng):
    w = rng.uniform(18, 22)
    for k in range(3):
        y = -6 + k * 7.0
        z0 = -k * 3.4
        h.add("concrete", rect(w, 7.2, 0, y), z0, z0 + 3.3)
        h.add("glass", rect(w - 1.5, 0.4, 0, y + 3.6), z0 + 0.2, z0 + 3.1)
        h.add("roof", rect(w, 2.6, 0, y - 2.3), z0 + 3.3, z0 + 3.7)        # planted terrace roofs
        plinth(h, w, depth=6.0 + 3.4 * k, y=y + 3.0)
    h.add("pool", rect(w * 0.6, 2.8, 0, 16.5), -10.3, -10.1)


def t_courtyard(h, rng):
    w = rng.uniform(22, 26)
    d = 18
    h.add("render", rect(w, 5, 0, -d / 2 + 2.5), 0, 3.6)
    h.add("render", rect(5, d, -w / 2 + 2.5, 0), 0, 3.6)
    h.add("render", rect(5, d, w / 2 - 2.5, 0), 0, 3.6)
    h.add("glass", rect(w - 10.5, 0.4, 0, -d / 2 + 5.2), 0.2, 3.4)
    h.add("glass", rect(0.4, d - 6, -w / 2 + 5.2, 0.5), 0.2, 3.4)
    h.add("glass", rect(0.4, d - 6, w / 2 - 5.2, 0.5), 0.2, 3.4)
    h.add("deck", rect(w - 10, d - 5, 0, 2.5), -0.3, 0.0)
    h.add("pool", rect(w - 14, 5, 0, 3.5), -0.25, -0.05)
    plinth(h, w)


def t_villa(h, rng, coll, mats, name):
    """Sculptural villa: a curved shell roof over glass, white."""
    w = rng.uniform(20, 26)
    h.add("glass", rect(w - 3, 10, 0, -1), 0, 3.4)
    h.add("deck", rect(w + 2, 7, 0, 7.5), -0.3, 0.0)
    h.add("pool", rect(w * 0.5, 3, -w * 0.15, 8), -0.25, -0.05)
    plinth(h, w + 2, y=10.5)
    # the shell: a lofted canopy whose section rises toward the view and curls at the edge
    secs = []
    for x in np.linspace(-w / 2 - 1, w / 2 + 1, 13):
        t = (x + w / 2) / w
        lift = 0.8 * math.sin(math.pi * t)
        ys = np.linspace(-8.0, 7.5, 12)
        top = 3.6 + 0.6 * lift + 0.9 * ((ys + 8) / 15.5) ** 2
        loop = np.vstack([np.c_[ys, top], np.c_[ys[::-1], top[::-1] - 0.35]])
        secs.append(np.c_[np.full(len(loop), x), loop])
    return G.loft(name + "_shell", secs, mats["shell"], coll, cap_top=True, cap_bottom=True, smooth=True)


def t_embedded(h, rng):
    w = rng.uniform(20, 28)
    h.add("roof", rect(w + 4, 16, 0, -4), 3.2, 3.9)           # green roof continuous with the slope
    h.add("stone", rect(w + 4, 14, 0, -5), 0, 3.2)
    h.add("glass", rect(w, 0.5, 0, 2.3), 0.2, 3.1)
    h.add("deck", rect(w, 5, 0, 5), -0.3, 0.0)
    plinth(h, w + 4, y=7.5)


def t_multilevel(h, rng):
    w = rng.uniform(16, 20)
    h.add("concrete", rect(w, 10, 0, -2), 0, 3.4)
    h.add("glass", rect(w - 1, 0.4, 0, 3.1), 0.2, 3.2)
    upper = rot2(rect(w * 1.1, 9, 0, 0), rng.uniform(-0.35, 0.35)) + np.array([rng.uniform(-3, 3), 1.0])
    h.add("timber", upper, 3.4, 6.8)
    h.add("glass", rect(w * 0.8, 0.4, upper[:, 0].mean(), upper[:, 1].max()), 3.6, 6.6)
    h.add("render", offset_outline(upper, 0.8), 6.8, 7.1)
    h.add("deck", rect(w, 5, 0, 6), -0.3, 0.0)
    h.add("pool", rect(w * 0.6, 2.6, 0, 6.5), -0.25, -0.05)
    plinth(h, w + 1)


HILL_TYPES = ["concrete", "glass", "cantilever", "terraced", "courtyard", "villa", "embedded", "multilevel"]


def build_house(kind, name, rng, mats, coll):
    h = House()
    extra = None
    if kind == "villa":
        extra = t_villa(h, rng, coll, mats, name)
    else:
        dict(concrete=t_concrete, glass=t_glass, cantilever=t_cantilever, terraced=t_terraced, courtyard=t_courtyard,
             embedded=t_embedded, multilevel=t_multilevel)[kind](h, rng)
    obs = h.build(name, mats, coll)
    if extra is not None:
        extra.pass_index = 2
        obs.append(extra)
    return obs


def cliff_profile(hs, pa, ps, f, w):
    """Where the cliff face is, along the outward direction f, at the house's centre line and both flanks.

    Returns (lip, top, face(z)): the distance from (pa, ps) to the rim, the plateau height behind it, and a function
    giving, for a height z, how far out from the rim the rock face lies (the most outward of the three lines, so a
    level set to project beyond it projects across its whole width)."""
    f = np.asarray(f, float)
    n = np.array([-f[1], f[0]])
    d = np.arange(-30.0, 80.0, 0.5)
    lines = []
    for off in (-w / 2, 0.0, w / 2):
        q = np.array([pa, ps]) + n * off
        lines.append(hs(q[0] + f[0] * d, q[1] + f[1] * d))
    top = float(np.median([ln[(d > -25) & (d < -8)].mean() for ln in lines]))
    core = lines[1]
    below = np.nonzero((d > -10) & (core < top - 4.0))[0]
    lip = float(d[below[0]]) if len(below) else 0.0

    def face(z):
        out = []
        for ln in lines:
            k = np.nonzero((d > lip - 12) & (ln < z))[0]
            out.append(float(d[k[0]]) if len(k) else lip)
        return max(out) - lip
    return lip, top, face


def cliff_house(name, rng, mats, coll, top, face):
    """Levels stepping down the rock face below the rim (local +y = out over the water, origin at the rim, z = 0 at
    the plateau). Each level is a concrete tray whose back is set into the rock and whose glazed front projects a
    few metres beyond the face, so the house is anchored in the cliff rather than resting on it or hovering in front."""
    h = House()
    levels = int(rng.integers(3, 6))
    w = float(rng.uniform(16, 24))
    step = 4.3
    fronts = []
    for k in range(levels):
        z0 = -k * step                                                   # finished floor of level k
        if k == 0:
            yf = 6.0                                                     # the top level cantilevers past the rim
        else:
            yf = face(top + z0 + 1.6) + float(rng.uniform(2.5, 4.5))     # projects beyond the face at mid-height
        yb = min(yf - 9.5, -4.0 if k == 0 else yf - 9.5)                 # back of the level, inside the rock
        wk = w - (k % 2) * 3.0
        h.add("concrete", rect(wk + 0.8, yf - yb + 0.6, 0, (yf + yb) / 2 + 0.3), z0 - 0.45, z0)        # floor tray
        h.add("glass", rect(wk - 0.6, yf - yb - 0.4, 0, (yf + yb) / 2 - 0.2), z0, z0 + 3.35)
        h.add("concrete", rect(wk + 1.2, yf - yb + 1.0, 0, (yf + yb) / 2 + 0.5), z0 + 3.35, z0 + 3.85)  # roof / terrace
        for sx in (-1, 1):                                               # side walls that run back into the rock
            h.add("concrete", rect(0.45, yf - yb + 0.6, sx * (wk / 2 + 0.2), (yf + yb) / 2 + 0.3), z0 - 0.45, z0 + 3.85)
        fronts.append((yf, z0))
    # a stair and lift core along one flank, cast against the face from the lowest level to the plateau
    ylo = min(f for f, _ in fronts[1:]) if levels > 1 else 0.0
    h.add("concrete", rect(3.6, ylo + 9.0, w / 2 + 2.4, (ylo - 9.0) / 2 + 1.0), -(levels - 1) * step - 0.45, 4.6)
    h.add("deck", rect(w + 4, 10, 0, -9.0), -0.35, 0.0)                    # pool terrace on the plateau behind the rim
    h.add("concrete", rect(w + 4.4, 10.4, 0, -9.0), -3.5, -0.35)             # its plinth, into the ground
    h.add("pool", rect(w * 0.7, 3.4, 0, -7.6), -0.28, -0.04)
    return h.build(name, mats, coll), levels


def face_rot(fa, fs):
    """Plan rotation that turns the house's local +y toward plan direction (fa, fs)."""
    return math.atan2(-fs, fa)


def roads_and_walls(T, A, coll, MM):
    roads = json.load(open(os.path.join(T, "roads.json")))
    walls = json.load(open(os.path.join(T, "walls.json")))
    asphalt = M2.textured(A, "hill_asphalt", "asphalt_02", 5.0, tint=(0.75, 0.75, 0.74))
    V, F = [], []
    n = 0
    for rd in roads:
        q = np.array(rd["pts"])
        if len(q) < 3:
            continue
        tg = np.gradient(q, axis=0)
        tg /= np.linalg.norm(tg, axis=1, keepdims=True) + 1e-9
        nr = np.stack([-tg[:, 1], tg[:, 0]], 1)
        L, R = q + nr * 4.0, q - nr * 4.0
        z = rd["level"] + 0.12
        for i in range(len(q)):
            V += [G.P2W(L[i, 0], L[i, 1], z), G.P2W(R[i, 0], R[i, 1], z)]
        for i in range(len(q) - 1):
            a0 = n + 2 * i
            F.append([a0, a0 + 2, a0 + 3, a0 + 1])
        n += 2 * len(q)
    if V:
        ob = G.fast_mesh("hill_roads", np.array(V), np.array(F), asphalt, coll)
        ob.pass_index = 1
        me = ob.data
        nrm = np.empty(len(me.polygons) * 3, np.float32)
        me.polygons.foreach_get("normal", nrm)
        if nrm.reshape(-1, 3)[:, 2].mean() < 0:
            me.flip_normals()
    acc = Acc()
    for wl in walls:
        p = np.array(wl["pts"])
        for i in range(len(p) - 1):
            a0, s0, h0 = p[i]
            a1, s1, h1 = p[i + 1]
            tg = np.array([a1 - a0, s1 - s0])
            ln = np.linalg.norm(tg)
            if ln < 1e-3 or ln > 20:
                continue
            tg /= ln
            nr = np.array([-tg[1], tg[0]]) * 0.35
            quad = np.array([(a0, s0) + nr, (a1, s1) + nr, (a1, s1) - nr, (a0, s0) - nr])
            Wq = G.P2W(quad[:, 0], quad[:, 1])[:, :2]
            acc.prism(Wq, wl["level"] - 0.5, wl["level"] + max(h0, h1) + 0.6)
    wo = acc.build("retaining_walls", MM["wall"], coll)
    if wo is not None:
        wo.pass_index = 2


def cliff_sites(T, n=12, seed=9):
    meta = json.load(open(os.path.join(T, "terrain_meta.json")))
    g = meta["grid"]
    H = np.load(os.path.join(T, "height.npy"))
    res = g["res"]
    a = g["a0"] + np.arange(H.shape[0]) * res
    s = g["s0"] + np.arange(H.shape[1]) * res
    from scipy import ndimage
    low = H < 2.0
    dist_low = ndimage.distance_transform_edt(~low) * res
    hd, _ = P.headland_dist(*np.meshgrid(a, s, indexing="ij"))
    cand = (H > 50) & (dist_low > 14) & (dist_low < 32) & (hd > -60)
    rr, cc = np.nonzero(cand)
    rng = np.random.default_rng(seed)
    order = rng.permutation(len(rr))
    picked = []
    gy, gx = np.gradient(ndimage.gaussian_filter(H, 3))
    for i in order:
        pa, ps = a[rr[i]], s[cc[i]]
        if pa < 500 or pa > 1750:
            continue
        if any(math.hypot(pa - q[0], ps - q[1]) < 110 for q in picked):
            continue
        f = -np.array([gy[rr[i], cc[i]], gx[rr[i], cc[i]]])
        f /= np.linalg.norm(f) + 1e-9
        drop = float(H[rr[i], cc[i]])
        picked.append((pa, ps, drop, f))
        if len(picked) >= n:
            break
    return picked


def build(ctx):
    A, T = ctx["A"], ctx["T"]
    coll = G.collection("residences")
    MM = ctx.get("pmats")
    if MM is None:
        import master_scene as ms
        MM = ms.Mats(A).build()
        ctx["pmats"] = MM
    mats = house_mats(A, MM)
    roads_and_walls(T, A, coll, MM)
    pads = json.load(open(os.path.join(T, "pads.json")))
    rng = np.random.default_rng(31)
    n = 0
    placed = []
    counts = {}
    for k, pd in enumerate(pads):
        if not (-450 < pd["a"] < 2100):
            continue
        if any(math.hypot(pd["a"] - q[0], pd["s"] - q[1]) < 42 for q in placed):
            continue
        if rng.random() < 0.25:                                    # leave some lots to the chaparral
            continue
        kind = HILL_TYPES[int(rng.integers(0, len(HILL_TYPES)))]
        name = f"H{k}_{kind}"
        obs = build_house(kind, name, rng, mats, coll)
        e = G.parent_all(name + "_grp", obs, coll)
        G.place(e, pd["a"], pd["s"], pd["z"], face_rot(*pd["face"]))
        placed.append((pd["a"], pd["s"]))
        counts[kind] = counts.get(kind, 0) + 1
        n += 1
    cl = 0
    import vegetation
    hs, _, _ = vegetation.height_sampler(T)
    cliff_info = []
    for i, (pa, ps, drop, f) in enumerate(cliff_sites(T)):
        name = f"C{i}_cliff"
        lip, top, face = cliff_profile(hs, pa, ps, f, 22.0)
        if face(top - 14.0) > 14.0:                                      # not a sheer face here: leave it to the rock
            continue
        obs, lv = cliff_house(name, rng, mats, coll, top, face)
        e = G.parent_all(name + "_grp", obs, coll)
        ra, rs = pa + f[0] * lip, ps + f[1] * lip
        G.place(e, ra, rs, top, face_rot(f[0], f[1]))
        cliff_info.append(dict(a=float(ra), s=float(rs), z=float(top), f=[float(f[0]), float(f[1])], levels=lv))
        cl += 1
    ctx["info"]["cliff_sites"] = cliff_info
    ctx["info"]["residences"] = dict(hillside=n, by_type=counts, cliff=cl)
    print("[residences]", ctx["info"]["residences"])
