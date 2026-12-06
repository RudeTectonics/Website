"""
Downtown: street grid, a curated set of towers (sculptural landmarks and restrained, refined towers), podiums and
supporting mid-rise buildings, sidewalks and streets. bpy + numpy.

Every tower typology is its own generator (a different structural and formal idea, not a variation of one
model). Towers are authored in a local frame (+x = plan s, +y = plan a, z up) and placed in plan coordinates.

Typologies (sculptural): twist, ribbon twins with sky bridge, crystalline shard, pencil, flare with sky-garden
discs, void (portal) tower, diagrid exoskeleton, braid, aerodynamic tapered, cantilevered stack, wave (organic
balconies). Restrained: refined slab with fins, chamfered octagon, terraced tower, stepped supertall, podium blocks.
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

FLOOR = 4.0


# ------------------------------------------------------------------------------------------ mesh helpers

class Acc:
    """Accumulates many small solids into one mesh (fast to build, one object)."""

    def __init__(self):
        self.v, self.f, self.uv = [], [], []
        self.n = 0

    def add(self, verts, faces, uvs=None):
        verts = np.asarray(verts, float)
        self.v.append(verts)
        for k, f in enumerate(faces):
            self.f.append(np.asarray(f) + self.n)
            if uvs is not None:
                self.uv.extend(uvs[k])
            else:
                self.uv.extend([(verts[i][0] + verts[i][2], verts[i][1] + verts[i][2]) for i in f])
        self.n += len(verts)

    def prism(self, outline, z0, z1, uv=True):
        """Vertical extrusion of a closed CCW outline (K,2) from z0 to z1, with caps."""
        o = np.asarray(outline, float)
        x, y = o[:, 0], o[:, 1]
        if (x * np.roll(y, -1) - np.roll(x, -1) * y).sum() < 0:          # make it counter-clockwise
            o = o[::-1]
        K = len(o)
        V = np.vstack([np.c_[o, np.full(K, z0)], np.c_[o, np.full(K, z1)]])
        seg = np.linalg.norm(np.roll(o, -1, 0) - o, axis=1)
        cu = np.concatenate([[0], np.cumsum(seg)])
        faces, uvs = [], []
        for j in range(K):
            j2 = (j + 1) % K
            faces.append([j, j2, K + j2, K + j])
            uvs.append([(cu[j], z0), (cu[j + 1], z0), (cu[j + 1], z1), (cu[j], z1)])
        faces.append(list(range(K, 2 * K)))
        uvs.append([tuple(p) for p in o])
        faces.append(list(range(K))[::-1])
        uvs.append([tuple(p) for p in o[::-1]])
        self.add(V, faces, uvs)

    def box(self, cx, cy, z0, w, d, h, rot=0.0):
        c, s = math.cos(rot), math.sin(rot)
        o = np.array([(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)])
        o = o @ np.array([[c, s], [-s, c]]) + (cx, cy)
        self.prism(o, z0, z0 + h)

    def build(self, name, mat, coll, smooth=False):
        if not self.v:
            return None
        V = np.vstack(self.v)
        return G.fast_mesh(name, V, self.f, mat, coll, uvs=np.asarray(self.uv, float), smooth=smooth)


def loft_fn(name, outline_fn, H, mat, coll, step=FLOOR, z0=0.0, cap=True, smooth=True, count=None):
    zs = np.arange(z0, H + 1e-6, step)
    if zs[-1] < H - 1e-3:
        zs = np.append(zs, H)
    secs = []
    for z in zs:
        o = np.asarray(outline_fn((z - z0) / max(H - z0, 1e-6), z), float)
        secs.append(np.c_[o, np.full(len(o), z)])
    return G.loft(name, secs, mat, coll, cap_top=cap, cap_bottom=False, smooth=smooth)


def rot2(o, ang):
    c, s = math.cos(ang), math.sin(ang)
    return np.asarray(o) @ np.array([[c, s], [-s, c]])


def rtri(r, k=0.32, count=60):
    """Rounded triangle (Reuleaux-like) plan."""
    t = np.linspace(0, 2 * math.pi, count, endpoint=False)
    rr = r * (1 + k * np.cos(3 * t)) / (1 + k)
    return np.stack([rr * np.cos(t + math.pi / 2), rr * np.sin(t + math.pi / 2)], 1)


def offset_outline(o, d):
    """Offset a closed CCW outline outward by d (miter-limited)."""
    o = np.asarray(o, float)
    p, n = np.roll(o, 1, 0), np.roll(o, -1, 0)
    t1 = o - p; t1 /= np.linalg.norm(t1, axis=1, keepdims=True) + 1e-9
    t2 = n - o; t2 /= np.linalg.norm(t2, axis=1, keepdims=True) + 1e-9
    n1 = np.stack([t1[:, 1], -t1[:, 0]], 1)
    n2 = np.stack([t2[:, 1], -t2[:, 0]], 1)
    nn = n1 + n2
    nn /= np.linalg.norm(nn, axis=1, keepdims=True) + 1e-9
    cosh = np.clip((nn * n1).sum(1), 0.35, 1)
    return o + nn * (d / cosh)[:, None]


# ------------------------------------------------------------------------------------------ materials

class Mats:
    def __init__(self, A):
        self.A = A
        self.c = {}

    def get(self, key):
        if key in self.c:
            return self.c[key]
        A = self.A
        m = None
        if key.startswith("cw_"):
            p = dict(
                cw_neutral=dict(glass=(0.05, 0.065, 0.075), mullion=(0.6, 0.61, 0.62)),
                cw_silver=dict(glass=(0.085, 0.09, 0.095), mullion=(0.75, 0.75, 0.74), module=1.2, refl=0.95),
                cw_bronze=dict(glass=(0.075, 0.058, 0.042), mullion=(0.32, 0.25, 0.18), spandrel=(0.08, 0.06, 0.045)),
                cw_green=dict(glass=(0.045, 0.07, 0.065), mullion=(0.5, 0.52, 0.5)),
                cw_dark=dict(glass=(0.03, 0.034, 0.04), mullion=(0.12, 0.12, 0.13), spandrel=(0.03, 0.03, 0.035)),
                cw_white=dict(glass=(0.06, 0.07, 0.075), mullion=(0.85, 0.85, 0.83), metal_mullion=False, module=1.5),
                cw_resi=dict(glass=(0.05, 0.06, 0.065), mullion=(0.7, 0.7, 0.68), floor=3.4, spandrel_frac=0.3, lit=0.2),
                cw_retail=dict(glass=(0.05, 0.06, 0.06), mullion=(0.2, 0.2, 0.2), module=3.0, floor=5.5, spandrel_frac=0.06,
                               lit=0.85),
                cw_crown=dict(glass=(0.08, 0.085, 0.09), mullion=(0.7, 0.7, 0.7), lit=0.0, spandrel_frac=0.0),
            )[key]
            m = M2.curtain_wall(key, **p)
        elif key.startswith("ms_"):
            p = dict(
                ms_lime=dict(wall=(0.56, 0.52, 0.46)),
                ms_terracotta=dict(wall=(0.55, 0.32, 0.22), module=2.4, win_w=0.5),
                ms_precast=dict(wall=(0.52, 0.51, 0.49), module=3.6, win_w=0.7, win_h=0.66),
                ms_render=dict(wall=(0.64, 0.6, 0.54), module=3.2, win_w=0.45),
                ms_dark=dict(wall=(0.22, 0.22, 0.23), module=1.8, win_w=0.62, win_h=0.7),
                ms_sand=dict(wall=(0.6, 0.5, 0.38), module=3.0, win_w=0.6),
            )[key]
            m = M2.masonry_facade(key, **p)
        elif key == "white":
            m = M2.shell("white_struct", color=(0.82, 0.81, 0.78), rough=0.35, coat=0.2)
        elif key == "metal":
            m = M2.principled("metal_dark", (0.16, 0.16, 0.17), metallic=1.0, rough=0.35)
        elif key == "alu":
            m = M2.principled("aluminium", (0.7, 0.7, 0.7), metallic=1.0, rough=0.3)
        elif key == "planting":
            m = M2.principled("planting", (0.05, 0.09, 0.035), rough=0.9)
        elif key == "slab":
            m = M2.principled("slab_edge", (0.75, 0.74, 0.71), rough=0.5)
        elif key == "roof":
            m = M2.principled("roof", (0.42, 0.41, 0.4), rough=0.85)
        elif key == "asphalt":
            m = M2.textured(A, "asphalt", "asphalt_02", 5.0, tint=(0.8, 0.8, 0.8))
        elif key == "pavers":
            m = M2.textured(A, "pavers", "concrete_tiles_02", 3.0, tint=(0.95, 0.92, 0.86))
        elif key == "lightbar":
            m = M2.emitter("lightbar", (1.0, 0.8, 0.58), 6.0)
        elif key == "placeholder":
            m = M2.principled("project_placeholder", (0.74, 0.73, 0.7), rough=0.75)
        self.c[key] = m
        return m


# ------------------------------------------------------------------------------------------ typologies
# each returns a list of objects in local coordinates

def podium(M, coll, name, w, d, h=18.0, r=6.0, retail=True):
    obs = []
    out = G.rounded_rect(w, d, r)
    obs.append(loft_fn(name + "_retail", lambda t, z: out, 6.0, M.get("cw_retail"), coll, step=6.0))
    up = offset_outline(out, -1.5)
    obs.append(loft_fn(name + "_podium", lambda t, z: up, h, M.get("ms_lime"), coll, step=h - 6.0, z0=6.0))
    acc = Acc()
    acc.prism(offset_outline(out, 3.0), 6.0, 6.5)                 # canopy
    obs.append(acc.build(name + "_canopy", M.get("slab"), coll))
    return obs


def crown_fins(M, coll, name, outline, z0, h, every=2):
    """Vertical fins rising above the roof: a light, open crown."""
    acc = Acc()
    o = np.asarray(outline)
    for i in range(0, len(o), every):
        p, q = o[i], o[(i + 1) % len(o)]
        t = q - p; t /= np.linalg.norm(t) + 1e-9
        n = np.array([t[1], -t[0]])
        acc.prism(np.array([p - t * 0.3, p + t * 0.3, p + t * 0.3 + n * 1.2, p - t * 0.3 + n * 1.2]),
                  z0, z0 + h * (0.6 + 0.4 * math.sin(i / len(o) * math.pi * 2) ** 2))
    return acc.build(name + "_crown", M.get("alu"), coll)


def t_twist(M, coll, name, H=340.0, w=44.0, twist=95.0, taper=0.7, mat="cw_neutral"):
    base = G.superellipse(w, w * 0.92, 3.0, 56)
    fn = lambda t, z: rot2(base * (1 - (1 - taper) * t ** 1.3), math.radians(twist) * t)
    obs = [loft_fn(name, fn, H, M.get(mat), coll)]
    # the crown: the twisting skin continues 18 m above the roof as an open frame of fins
    top = fn(1.0, H)
    obs.append(crown_fins(M, coll, name, top, H, 18.0, every=3))
    obs += podium(M, coll, name, w * 1.6, w * 1.4)
    return obs


def t_ribbon_twins(M, coll, name, H=370.0, r=15.0, gap=34.0, mat="cw_silver"):
    H1, H2 = H, H * 0.84
    obs = []
    for k, (Hk, sgn) in enumerate(((H1, -1), (H2, 1))):
        def fn(t, z, sgn=sgn):
            o = rtri(r * (1 - 0.18 * t), 0.22)
            o = rot2(o, sgn * math.radians(40) * t)
            return o + np.array([sgn * (gap / 2 + 9 * t ** 2), 0])
        obs.append(loft_fn(f"{name}_{k}", fn, Hk, M.get(mat), coll))
        # white ribbons: three bands spiralling around each tower
        for j in range(3):
            pts = []
            for z in np.linspace(8, Hk + 10, 70):
                t = z / Hk
                o = fn(min(t, 1), z)
                ang = j * 2 * math.pi / 3 + sgn * 1.6 * t
                c = o.mean(0)
                rr = np.max(np.linalg.norm(o - c, axis=1)) * 0.93 + 1.2
                pts.append((c[0] + rr * math.cos(ang), c[1] + rr * math.sin(ang), z))
            prof = np.array([(-0.4, -1.6), (0.4, -1.6), (0.4, 1.6), (-0.4, 1.6)])
            obs.append(G.sweep(f"{name}_rib{k}{j}", pts, prof, M.get("white"), coll, smooth=True))
    # sky bridge at two thirds of the lower tower
    zb = H2 * 0.66
    acc = Acc()
    acc.box(0, 0, zb, gap + 18, 12, 9)
    obs.append(acc.build(name + "_bridge", M.get("cw_white"), coll))
    obs += podium(M, coll, name, gap + 60, 50)
    return obs


def t_shard(M, coll, name, H=270.0, r=26.0, mat="cw_silver", seed=3):
    rng = np.random.default_rng(seed)
    K = 7
    ang = np.sort(rng.uniform(0, 2 * math.pi, K)) if False else np.linspace(0, 2 * math.pi, K, endpoint=False) + rng.uniform(-0.25, 0.25, K)
    keys = [0.0, 0.42, 0.78, 1.0]
    radii = [r * rng.uniform(0.75, 1.1, K) for _ in keys]
    radii[-1] = radii[-1] * 0.12
    radii[-2] = radii[-2] * 0.62
    off = [np.zeros(2), np.zeros(2), np.array([4.0, 3.0]), np.array([9.0, 6.0])]

    def fn(t, z):
        i = min(int(np.searchsorted(keys, t, side="right")) - 1, len(keys) - 2)
        f = (t - keys[i]) / (keys[i + 1] - keys[i])
        rr = radii[i] * (1 - f) + radii[i + 1] * f
        o = off[i] * (1 - f) + off[i + 1] * f
        return np.stack([rr * np.cos(ang), rr * np.sin(ang)], 1) + o

    zs = np.array(keys) * H
    secs = [np.c_[fn(t, z), np.full(K, z)] for t, z in zip(keys, zs)]
    # sub-divide the faceted faces into floors (keeps the floor lines of the curtain wall straight)
    fine = []
    for z in np.arange(0, H + 1e-6, FLOOR * 2):
        t = z / H
        fine.append(np.c_[fn(t, z), np.full(K, z)])
    ob = G.loft(name, fine, M.get(mat), coll, cap_top=True, smooth=False)
    return [ob] + podium(M, coll, name, 2.2 * r, 2.0 * r)


def t_pencil(M, coll, name, H=330.0, w=24.0, mat="cw_bronze"):
    o = G.rounded_rect(w, w, 4.0, 4)
    obs = [loft_fn(name, lambda t, z: o, H, M.get(mat), coll, step=H / 4)]
    # vertical bronze fins on all faces (depth 0.9 m, every 3 m)
    acc = Acc()
    for side in range(4):
        for k in np.arange(-w / 2 + 3, w / 2 - 2, 3.0):
            p = rot2(np.array([[k, w / 2]]), side * math.pi / 2)[0]
            nrm = rot2(np.array([[0.0, 1.0]]), side * math.pi / 2)[0]
            tng = np.array([nrm[1], -nrm[0]])
            q = np.array([p - tng * 0.15, p + tng * 0.15, p + tng * 0.15 + nrm * 0.9, p - tng * 0.15 + nrm * 0.9])
            acc.prism(q, 6.0, H + 14.0)
    obs.append(acc.build(name + "_fins", M.get("metal"), coll))
    obs += podium(M, coll, name, 40, 40)
    return obs


def t_flare(M, coll, name, H=240.0, r0=17.0, r1=27.0, mat="cw_green"):
    fn = lambda t, z: G.superellipse(2 * (r0 + (r1 - r0) * t ** 1.8), 2 * (r0 + (r1 - r0) * t ** 1.8) * 0.9, 2.4, 64)
    obs = [loft_fn(name, fn, H, M.get(mat), coll)]
    acc, pl = Acc(), Acc()
    for zg in (H * 0.33, H * 0.62, H * 0.9):
        o = fn(zg / H, zg)
        disc = offset_outline(o, 6.0)
        acc.prism(disc, zg - 0.6, zg + 0.4)
        pl.prism(offset_outline(o, 4.5), zg + 0.4, zg + 1.6)          # planting band at the sky garden edge
    obs.append(acc.build(name + "_discs", M.get("white"), coll))
    obs.append(pl.build(name + "_gardens", M.get("planting"), coll))
    obs += podium(M, coll, name, 50, 44)
    return obs


def t_void(M, coll, name, H=255.0, w=62.0, d=26.0, mat="cw_neutral"):
    obs = []
    v0, v1 = H * 0.66, H * 0.86
    leg = w * 0.3
    for k, sx in enumerate((-1, 1)):
        o = G.rounded_rect(leg, d, 3.0) + np.array([sx * (w / 2 - leg / 2), 0])
        obs.append(loft_fn(f"{name}_leg{k}", lambda t, z, o=o: o, v1, M.get(mat), coll, step=v1))
    lower = G.rounded_rect(w, d, 3.0)
    obs.append(loft_fn(name + "_low", lambda t, z: lower, v0, M.get(mat), coll, step=v0))
    obs.append(loft_fn(name + "_top", lambda t, z: lower, H, M.get(mat), coll, step=H - v1, z0=v1))
    acc = Acc()
    acc.box(0, 0, v1 - 0.8, w - 2 * leg, d, 0.8)                     # lit soffit of the void
    obs.append(acc.build(name + "_soffit", M.get("lightbar"), coll))
    obs += podium(M, coll, name, w + 16, d + 24)
    return obs


def t_diagrid(M, coll, name, H=230.0, rx=24.0, ry=19.0, n=12, mat="cw_dark"):
    def rad(t):
        return 1 + 0.12 * math.sin(math.pi * t)
    fn = lambda t, z: G.superellipse(2 * rx * rad(t), 2 * ry * rad(t), 2.0, 72)
    obs = [loft_fn(name, fn, H, M.get(mat), coll)]
    prof = np.array([(-0.55, -0.55), (0.55, -0.55), (0.55, 0.55), (-0.55, 0.55)])
    turns = 0.85
    for k in range(n):
        for sgn in (1, -1):
            pts = []
            for z in np.linspace(0, H, 60):
                t = z / H
                a = 2 * math.pi * k / n + sgn * 2 * math.pi * turns * t
                pts.append(((rx * rad(t) + 1.0) * math.cos(a), (ry * rad(t) + 1.0) * math.sin(a), z))
            obs.append(G.sweep(f"{name}_dg{k}{'p' if sgn > 0 else 'm'}", pts, prof, M.get("white"), coll, smooth=False))
    acc = Acc()
    for z in np.arange(0, H + 1, H / 8):                                # ring beams where the diagonals cross
        o = fn(z / H, z)
        acc.prism(offset_outline(o, 1.6), z - 0.5, z + 0.5)
    obs.append(acc.build(name + "_rings", M.get("white"), coll))
    return obs


def t_braid(M, coll, name, H=290.0, r=13.0, R=11.0, mat="cw_neutral"):
    obs = []
    for k in range(3):
        def fn(t, z, k=k):
            a = 2 * math.pi * k / 3 + math.pi * t
            return G.superellipse(2 * r * (1 - 0.15 * t), 2 * r * (1 - 0.15 * t), 2.0, 40) + np.array(
                [R * math.cos(a), R * math.sin(a)])
        obs.append(loft_fn(f"{name}_{k}", fn, H - k * 22, M.get(mat), coll))
    obs += podium(M, coll, name, 56, 56)
    return obs


def t_aero(M, coll, name, H=215.0, r=24.0, mat="cw_neutral"):
    def fn(t, z):
        k = 0.25 + 0.35 * t ** 2                                         # sharpening toward the crown
        return rot2(rtri(r * (1 - 0.45 * t ** 1.5), k), math.radians(18) * t)
    obs = [loft_fn(name, fn, H, M.get(mat), coll)]
    # the blade crown: the skin rises 24 m past the last floor on one face
    top = fn(1, H)
    acc = Acc()
    blade = np.array([top[i] for i in range(0, 24)])
    acc.prism(np.vstack([blade, offset_outline(top, -1.2)[23::-1]]), H, H + 24)
    obs.append(acc.build(name + "_blade", M.get("cw_crown"), coll))
    obs += podium(M, coll, name, 52, 48)
    return obs


def t_cantilever(M, coll, name, H=185.0, mat="cw_white", seed=5):
    rng = np.random.default_rng(seed)
    obs = []
    z = 0.0
    nb = 6
    hs = np.full(nb, H / nb)
    for k in range(nb):
        w, d = rng.uniform(30, 40), rng.uniform(24, 30)
        ox, oy = (rng.uniform(-9, 9), rng.uniform(-7, 7)) if k else (0, 0)
        ang = rng.uniform(-0.2, 0.2) if k else 0
        o = rot2(G.rounded_rect(w, d, 1.5, 2), ang) + np.array([ox, oy])
        obs.append(loft_fn(f"{name}_{k}", lambda t, zz, o=o: o, z + hs[k], M.get(mat if k % 2 == 0 else "cw_neutral"), coll,
                           step=hs[k], z0=z))
        acc = Acc()
        acc.prism(offset_outline(o, 0.4), z + hs[k] - 0.8, z + hs[k])
        obs.append(acc.build(f"{name}_{k}_slab", M.get("slab"), coll))
        z += hs[k]
    return obs


def t_wave(M, coll, name, H=200.0, rx=22.0, ry=16.0, mat="cw_resi"):
    core = G.superellipse(2 * rx, 2 * ry, 2.2, 72)
    obs = [loft_fn(name, lambda t, z: core, H, M.get(mat), coll, step=H / 2)]
    acc = Acc()
    th = np.linspace(0, 2 * math.pi, 72, endpoint=False)
    for i, z in enumerate(np.arange(3.4, H, 3.4)):
        depth = 1.6 + 1.5 * np.sin(3 * th + z / 22.0) * np.sin(z / 37.0 + 1.0)   # balconies flow like water
        o = core + np.stack([np.cos(th), np.sin(th)], 1) * np.maximum(depth, 0.5)[:, None]
        acc.prism(o, z - 0.25, z)
    obs.append(acc.build(name + "_balconies", M.get("white"), coll, smooth=True))
    obs += podium(M, coll, name, 2 * rx + 14, 2 * ry + 16)
    return obs


def t_slab_fins(M, coll, name, H=150.0, w=46.0, d=22.0, mat="cw_neutral", fin=True):
    o = G.rounded_rect(w, d, 2.0, 3)
    obs = [loft_fn(name, lambda t, z: o, H, M.get(mat), coll, step=H)]
    if fin:
        acc = Acc()
        for k in np.arange(-w / 2 + 1.5, w / 2 - 1, 1.5 * 2):
            for sy in (1, -1):
                y0 = sy * d / 2
                q = np.array([(k - 0.12, y0), (k + 0.12, y0), (k + 0.12, y0 + sy * 0.7), (k - 0.12, y0 + sy * 0.7)])
                acc.prism(q, 6.0, H + 3.0)
        obs.append(acc.build(name + "_fins", M.get("alu"), coll))
    obs += podium(M, coll, name, w + 12, d + 26)
    return obs


def t_chamfer(M, coll, name, H=190.0, w=40.0, mat="cw_silver"):
    c = w * 0.28
    o = np.array([(-w / 2 + c, -w / 2), (w / 2 - c, -w / 2), (w / 2, -w / 2 + c), (w / 2, w / 2 - c), (w / 2 - c, w / 2),
                  (-w / 2 + c, w / 2), (-w / 2, w / 2 - c), (-w / 2, -w / 2 + c)])
    o = G.resample_closed(o, 64)
    obs = [loft_fn(name, lambda t, z: o * (1 - 0.12 * max(0, (t - 0.85) / 0.15)), H, M.get(mat), coll, step=H / 6)]
    obs.append(crown_fins(M, coll, name, o * 0.88, H, 12.0, every=4))
    obs += podium(M, coll, name, w + 14, w + 14)
    return obs


def t_terrace(M, coll, name, H=160.0, w=44.0, d=28.0, mat="cw_resi"):
    obs = []
    nst = 5
    acc, pl = Acc(), Acc()
    for k in range(nst):
        z0, z1 = H * k / nst, H * (k + 1) / nst
        dk = d * (1 - 0.13 * k)
        o = G.rounded_rect(w, dk, 2.0, 3) + np.array([0, -(d - dk) / 2])
        obs.append(loft_fn(f"{name}_{k}", lambda t, z, o=o: o, z1, M.get(mat), coll, step=z1 - z0, z0=z0))
        if k < nst - 1:
            dn = d * (1 - 0.13 * (k + 1))
            y_edge = -(d - dk) / 2 + dk / 2
            pl.box(0, y_edge - (dk - dn) / 2 + 0.8, z1, w - 2, (dk - dn) - 1.6, 1.0)     # terrace planters
            acc.prism(offset_outline(o, 0.3), z1 - 0.4, z1 + 0.1)
    obs.append(acc.build(name + "_slabs", M.get("slab"), coll))
    obs.append(pl.build(name + "_planters", M.get("planting"), coll))
    obs += podium(M, coll, name, w + 12, d + 24)
    return obs


def t_stepped(M, coll, name, H=240.0, w=46.0, mat="cw_neutral"):
    obs = []
    steps = [(0.0, 1.0), (0.4, 0.82), (0.66, 0.64), (0.85, 0.46)]
    for k, (f, sc) in enumerate(steps):
        z0 = H * f
        z1 = H * (steps[k + 1][0] if k + 1 < len(steps) else 1.0)
        o = G.rounded_rect(w * sc, w * sc * 0.86, 5.0 * sc, 4)
        obs.append(loft_fn(f"{name}_{k}", lambda t, z, o=o: o, z1, M.get(mat), coll, step=z1 - z0, z0=z0))
    acc = Acc()
    acc.box(0, 0, H, 3, 3, 40)                                            # mast
    obs.append(acc.build(name + "_mast", M.get("alu"), coll))
    obs += podium(M, coll, name, w + 16, w + 10)
    return obs


TYPES = dict(twist=t_twist, ribbon=t_ribbon_twins, shard=t_shard, pencil=t_pencil, flare=t_flare, void=t_void,
             diagrid=t_diagrid, braid=t_braid, aero=t_aero, cantilever=t_cantilever, wave=t_wave,
             slab=t_slab_fins, chamfer=t_chamfer, terrace=t_terrace, stepped=t_stepped)
SCULPTURAL = {"twist", "ribbon", "shard", "pencil", "flare", "void", "diagrid", "braid", "aero", "cantilever", "wave"}


# ------------------------------------------------------------------------------------------ downtown layout

S_LINES = [-240.0, -160.0, -78.0, 78.0, 165.0, 255.0, 345.0, 435.0]
A_LINES = [430.0 + 115.0 * k for k in range(9)]
STREET = 18.0
SIDEWALK = 5.0

# (row, col, type, height, extra) -- col indexes the blocks between S_LINES, skipping the central boulevard
CURATED = [
    (3, 1, "twist", 350, {}), (3, 2, "ribbon", 370, {}),
    (5, 1, "shard", 270, {}), (1, 3, "diagrid", 230, {}), (4, 4, "flare", 240, {}), (6, 2, "void", 255, {}),
    (5, 3, "pencil", 330, {}), (2, 0, "aero", 215, {}), (4, 0, "cantilever", 185, {}), (2, 4, "wave", 200, {}),
    (6, 4, "braid", 290, {}),
    (0, 1, "slab", 120, dict(mat="cw_neutral")), (0, 3, "chamfer", 140, {}), (0, 4, "terrace", 110, {}),
    (1, 1, "slab", 150, dict(mat="cw_dark")), (1, 4, "terrace", 165, {}), (1, 5, "slab", 120, dict(mat="cw_bronze")),
    (2, 1, "chamfer", 175, dict(mat="cw_neutral")), (2, 3, "chamfer", 190, {}), (3, 0, "slab", 150, dict(mat="cw_green")),
    (3, 3, "slab", 205, dict(mat="cw_silver")), (3, 5, "terrace", 135, {}), (4, 2, "chamfer", 200, dict(mat="cw_dark")),
    (4, 3, "slab", 160, dict(mat="cw_bronze")), (5, 0, "terrace", 140, {}), (5, 2, "slab", 220, dict(mat="cw_neutral")),
    (5, 4, "chamfer", 170, dict(mat="cw_green")), (6, 3, "slab", 210, dict(mat="cw_dark")), (7, 2, "terrace", 160, {}),
    (7, 4, "slab", 185, dict(mat="cw_silver")), (6, 5, "terrace", 130, {}), (7, 3, "stepped", 240, {}),
    (2, 5, "slab", 125, dict(mat="cw_green")), (4, 5, "chamfer", 140, dict(mat="cw_bronze")),
]
WATERFRONT_PARK = {(0, 0), (1, 0)}       # kept open: the bay and the headland stay visible from the plaza
COLS = [(S_LINES[0], S_LINES[1]), (S_LINES[1], S_LINES[2]), (S_LINES[3], S_LINES[4]), (S_LINES[4], S_LINES[5]),
        (S_LINES[5], S_LINES[6]), (S_LINES[6], S_LINES[7])]


def block_rect(row, col):
    a0, a1 = A_LINES[row] + STREET / 2, A_LINES[row + 1] - STREET / 2
    s0, s1 = COLS[col][0] + STREET / 2, COLS[col][1] - STREET / 2
    return a0, a1, s0, s1


def on_land(a0, a1, s0, s1, margin=14.0):
    return all(s0 > P.coast_s(a) + margin for a in np.linspace(a0, a1, 6))


def midrise(M, coll, name, rng, a0, a1, s0, s1, records, max_h=48.0, min_h=14.0):
    """A supporting building filling a lot: facade from the palette, retail ground floor, roof plant, setback."""
    w, d = s1 - s0, a1 - a0
    if w < 10 or d < 10:
        return []
    h = float(rng.uniform(min_h, max_h))
    fac = rng.choice(["ms_lime", "ms_terracotta", "ms_precast", "ms_render", "ms_dark", "ms_sand", "cw_neutral", "cw_resi"],
                     p=[0.2, 0.12, 0.16, 0.12, 0.08, 0.12, 0.1, 0.1])
    r = float(rng.choice([0.5, 0.5, 3.0, 8.0]))
    o = G.rounded_rect(w, d, min(r, w / 3, d / 3), 3)
    obs = [loft_fn(name + "_gf", lambda t, z: o, 5.0, M.get("cw_retail"), coll, step=5.0)]
    top = h if rng.random() < 0.6 else h * 0.8
    obs.append(loft_fn(name, lambda t, z: o, top, M.get(fac), coll, step=top - 5.0, z0=5.0))
    if top < h:                                                              # setback penthouse floors
        o2 = offset_outline(o, -4.0)
        obs.append(loft_fn(name + "_set", lambda t, z: o2, h, M.get("cw_resi"), coll, step=h - top, z0=top))
    acc = Acc()
    acc.prism(offset_outline(o, 1.6), 4.8, 5.3)                              # shop canopy
    for k in range(int(rng.integers(1, 4))):                                  # roof plant
        acc.box(float(rng.uniform(-w / 4, w / 4)), float(rng.uniform(-d / 4, d / 4)), h, float(rng.uniform(3, 8)),
                float(rng.uniform(3, 7)), float(rng.uniform(1.5, 3.5)))
    obs.append(acc.build(name + "_det", M.get("roof"), coll))
    e = G.parent_all(name + "_grp", obs, coll)
    G.place(e, (a0 + a1) / 2, (s0 + s1) / 2, 0.15, 0.0)
    records.append(dict(id=name, kind="midrise", height=round(h, 1), facade=str(fac),
                        footprint=[[a0, s0], [a1, s0], [a1, s1], [a0, s1]]))
    return obs


def fill_block(M, coll, name, rng, a0, a1, s0, s1, records, reserve=None, max_h=48.0):
    """Subdivide a block into lots along a and s; skip the reserved rectangle (a tower and its podium)."""
    inner = (a0 + SIDEWALK, a1 - SIDEWALK, s0 + SIDEWALK, s1 - SIDEWALK)
    ia0, ia1, is0, is1 = inner
    lots = []
    if reserve:
        ra0, ra1, rs0, rs1 = reserve
        if ra0 - ia0 > 16:
            lots.append((ia0, ra0 - 4, is0, is1))
        if ia1 - ra1 > 16:
            lots.append((ra1 + 4, ia1, is0, is1))
    else:
        n = int(rng.integers(2, 4))
        cuts = np.linspace(ia0, ia1, n + 1)
        for k in range(n):
            if rng.random() < 0.5 and (is1 - is0) > 50:
                mid = (is0 + is1) / 2 + rng.uniform(-8, 8)
                lots.append((cuts[k] + 2, cuts[k + 1] - 2, is0, mid - 3))
                lots.append((cuts[k] + 2, cuts[k + 1] - 2, mid + 3, is1))
            else:
                lots.append((cuts[k] + 2, cuts[k + 1] - 2, is0, is1))
    for k, (la0, la1, ls0, ls1) in enumerate(lots):
        midrise(M, coll, f"{name}_m{k}", rng, la0, la1, ls0, ls1, records, max_h=max_h)


def streets(M, coll, blocks, extent):
    """Asphalt road surface for the whole downtown, raised sidewalks with kerbs around every block."""
    a0, a1, s0, s1 = extent
    aa = np.arange(a0, a1 + 1e-6, 10.0)
    edge = np.array([max(P.coast_s(a) + 30.0, s0) for a in aa])
    ok = edge < s1 - 20
    aa, edge = aa[ok], edge[ok]
    outline = np.vstack([np.stack([aa, edge], 1), [[aa[-1], s1], [aa[0], s1]]])
    racc = Acc()
    racc.prism(G.P2W(outline[:, 0], outline[:, 1])[:, :2], -0.3, 0.02)
    road = racc.build("downtown_road", M.get("asphalt"), coll)
    road.pass_index = 1
    acc = Acc()
    for (ba0, ba1, bs0, bs1) in blocks:
        acc.prism(G.rounded_rect(bs1 - bs0, ba1 - ba0, 3.0, 3) + np.array([(bs0 + bs1) / 2, (ba0 + ba1) / 2]), 0.0, 0.15)
    ob = acc.build("sidewalks", M.get("pavers"), coll)
    e = G.parent_all("sidewalks_grp", [ob], coll)
    G.place(e, 0, 0, 0, 0)
    # lane markings: thin white dashes along the longitudinal streets
    mk = Acc()
    for sl in S_LINES[1:-1]:
        if abs(sl) < 80:
            continue
        for a in np.arange(a0 + 5, a1, 9.0):
            mk.box(sl, a, 0.021, 0.15, 3.0, 0.005)
    mo = mk.build("lane_marks", M2.principled("paint", (0.8, 0.8, 0.78), rough=0.6), coll)
    e2 = G.parent_all("lane_marks_grp", [mo], coll)
    G.place(e2, 0, 0, 0, 0)


def build(ctx):
    A = ctx["A"]
    coll = G.collection("downtown")
    M = Mats(A)
    ctx["mats"] = M
    rng = np.random.default_rng(21)
    records = []
    used = {}
    blocks = []
    for row in range(len(A_LINES) - 1):
        for col in range(len(COLS)):
            r = block_rect(row, col)
            if on_land(*r):
                blocks.append((row, col, r))
    valid = {(row, col) for row, col, _ in blocks}
    n_sculpt = 0
    for (row, col, typ, H, kw) in CURATED:
        if (row, col) not in valid:
            print("[towers] skip (water)", row, col, typ)
            continue
        a0, a1, s0, s1 = block_rect(row, col)
        ca, cs = (a0 + a1) / 2, (s0 + s1) / 2
        name = f"T{row}{col}_{typ}"
        obs = TYPES[typ](M, coll, name, H=float(H), **kw)
        obs = [o for o in obs if o is not None]
        rot = float(rng.uniform(-0.08, 0.08)) if typ not in ("twist", "ribbon") else 0.0
        e = G.parent_all(name + "_grp", obs, coll)
        G.place(e, ca, cs, 0.15, rot)
        n_sculpt += typ in SCULPTURAL
        # footprint record (approximate: the podium/ tower envelope)
        half_a, half_s = min(30, (a1 - a0) / 2 - SIDEWALK), min(30, (s1 - s0) / 2 - SIDEWALK)
        records.append(dict(id=name, kind="tower", type=typ, sculptural=typ in SCULPTURAL, height=H,
                            footprint=[[ca - half_a, cs - half_s], [ca + half_a, cs - half_s], [ca + half_a, cs + half_s],
                                       [ca - half_a, cs + half_s]]))
        used[(row, col)] = (ca - half_a, ca + half_a, cs - half_s, cs + half_s)
    for row, col, r in blocks:
        if (row, col) in WATERFRONT_PARK:
            continue
        fill_block(M, coll, f"B{row}{col}", rng, *r, records, reserve=used.get((row, col)))
    # the central boulevard (|s| < 78): a linear park; low pavilions only, to keep the sunset axis open
    park = Acc()
    for row in range(len(A_LINES) - 1):
        a0, a1 = A_LINES[row] + STREET / 2, A_LINES[row + 1] - STREET / 2
        if P.coast_s(a1) > -40:
            break
        park.prism(G.rounded_rect(2 * 66, a1 - a0, 6.0, 4) + np.array([0, (a0 + a1) / 2]), 0.0, 0.3)
    pk = park.build("boulevard_park", M2.textured(A, "park_lawn", "sparse_grass", 6.0, tint=(0.75, 0.8, 0.62)), coll)
    e = G.parent_all("boulevard_grp", [pk], coll)
    G.place(e, 0, 0, 0, 0)
    streets(M, coll, [r for _, _, r in blocks], (380.0, 1420.0, -250.0, 450.0))
    # the city between the museum and downtown, and to the right of the plaza: supporting fabric (no empty land)
    fringe = [(330.0, 420.0, 110.0, 440.0), (-120.0, 0.0, 170.0, 430.0),
              (10.0, 110.0, 175.0, 430.0), (120.0, 215.0, 175.0, 430.0), (225.0, 320.0, 130.0, 430.0),
              (-260.0, -130.0, 120.0, 430.0)]
    for k, (a0, a1, s0, s1) in enumerate(fringe):
        if on_land(a0, a1, s0, s1):
            fill_block(M, coll, f"F{k}", rng, a0, a1, s0, s1, records, max_h=34.0)
    # the rest of the city plain: low- and mid-rise urban fabric on a 100 x 90 m grid (no empty land)
    busy = [(-60.0, 340.0, -175.0, 175.0), (380.0, 1430.0, -260.0, 450.0)] + [(f[0] - 5, f[1] + 5, f[2] - 5, f[3] + 5) for f in fringe]
    nf = 0
    for a0 in np.arange(-700.0, 1500.0, 100.0):
        for s0 in np.arange(-320.0, 420.0, 90.0):
            a1, s1 = a0 + 100.0 - STREET, s0 + 90.0 - STREET
            if any(not (a1 < b[0] or a0 > b[1] or s1 < b[2] or s0 > b[3]) for b in busy):
                continue
            if not on_land(a0, a1, s0, s1, margin=45.0):
                continue
            fill_block(M, coll, f"G{int(a0)}_{int(s0)}", rng, a0, a1, s0, s1, records, max_h=26.0)
            nf += 1
    ctx["info"]["downtown"] = dict(fabric_blocks=nf, towers=sum(r["kind"] == "tower" for r in records), sculptural=n_sculpt,
                                   supporting=sum(r["kind"] == "midrise" for r in records))
    ctx["records"] = records
    out = os.path.join(os.path.dirname(ctx["T"].rstrip("/")), "buildings.json")
    json.dump(records, open(out, "w"))
    print("[towers]", ctx["info"]["downtown"])
