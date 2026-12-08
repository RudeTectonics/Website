"""
Production towers: the hero "Meridian" tower (the one the architect draws in the opening) and five further sculptural
towers that replace rectangular slab towers in downtown, so that about 40 % of the principal towers are sculptural.

    python towers_p.py IN.blend OUT.blend [--tex P3/mat2k] [--lines OUT_lines.json]
    python towers_p.py --lineup OUT.blend --tex P3/mat2k      # the six towers alone, for form studies

Built with the Phase 3 toolkit (tools/p3/arch.py: curtain walls with lit interiors, lofts, tubes) and the Phase 3
material library (reused from the scene by name when present, so the city stays one material family).

Local frame as in towers3.py: x = plan s, y = plan a, z up; placed at the block centre.

--lines writes the hero tower's feature lines (rib curves, floor rings, crown) in world coordinates, so the notebook
drawing in the opening is drawn from the real geometry.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "p3"))
sys.path.insert(0, os.path.join(HERE, "..", "city2"))
import arch as A  # noqa: E402
import geom as G  # noqa: E402

# the slab towers replaced, and what replaces each (block centre in plan a, s)
REPLACE = {
    "T30": ("meridian", 832.0, -200.0),
    "T33": ("twist", 832.0, 210.0),
    "T43": ("blade", 948.0, 210.0),
    "T52": ("swell", 1062.0, 122.0),
    "T63": ("needle", 1178.0, 210.0),
    "T11": ("twins", 603.0, -119.0),
}

MAT_NAMES = {
    "glass_clear": "glass_low_iron", "glass_blue": "glass_blue_grey", "glass_silver": "glass_silver",
    "glass_bronze": "glass_bronze", "glass_green": "glass_green", "white_metal": "white_metal",
    "dark_metal": "dark_metal", "bronze": "bronze_dark", "champagne": "champagne_metal", "stainless": "stainless",
    "alu_brushed": "aluminium_brushed", "travertine": "travertine_clad", "travertine_pave": "travertine_pave",
    "limestone": "limestone_clad", "granite": "granite_dark", "concrete_smooth": "concrete_smooth", "paving": "paving_stone",
    "water": "water_pool", "int_floor": "int_floor", "int_dark": "int_dark", "int_core": "int_core",
    "int_ceiling": "int_ceiling", "int_blind": "int_blind", "lamp_soft": "lamp_soft", "lamp_warm": "lamp_warm",
    "white_shell": "white_shell",
}


def materials(tex_root):
    """The Phase 3 material dict, reusing the scene's materials by name; builds the library only if they are missing."""
    M = {k: bpy.data.materials.get(v) for k, v in MAT_NAMES.items()}
    if any(m is None for m in M.values()):
        import mats3
        L = mats3.library(tex_root)
        for k in M:
            if M[k] is None:
                M[k] = L.get(k)
    return M


def floors_list(z0, z1, h):
    n = max(1, int(round((z1 - z0) / h)))
    return list(np.linspace(z0, z1, n + 1))


def tri_round(R, k=0.32, n=96):
    """A rounded triangle (trefoil-like) of mean radius R: three soft lobes."""
    th = np.linspace(0, 2 * np.pi, n, endpoint=False)
    r = R * (1 + k * np.cos(3 * th)) / (1 + k * 0.35)
    return np.stack([r * np.cos(th), r * np.sin(th)], -1)


def rot(o, ang):
    c, s = math.cos(ang), math.sin(ang)
    return o @ np.array([[c, s], [-s, c]])


# ------------------------------------------------------------------------------------------------ hero: Meridian

def t_meridian(M, coll, rng, H=440.0, Hg=372.0, R0=27.0):
    """Hero tower: a twisting rounded-triangle glass shaft held by six white ribs that splay into a tripod of arches at
    the ground and rise past the glass into a split, open crown."""
    name = "PRD_meridian"
    twist = math.radians(118)

    def radius(z):
        t = min(z / Hg, 1.0)
        return R0 * (1.0 + 0.13 * math.sin(math.pi * t * 1.25)) * (1 - 0.48 * t ** 1.4)

    def outline(z):
        return rot(tri_round(radius(z), 0.30, 96), twist * min(z / Hg, 1.0))

    fl = floors_list(24.0, Hg - 4.0, 4.2)
    out = A.facade(name, coll, outline, [24.0] + fl, M, rng, glass=M["glass_silver"], frame=M["dark_metal"],
                   spandrel=M["dark_metal"], band=0.55, fin_depth=0.14, fin_w=0.06, fin_every=3, lit=0.5)
    mb = A.MB(name + "_ribs")
    lines = []
    kk = 0.30
    zs = np.linspace(0.0, H - 2.0, 260)

    def r_out(z, th):
        """radius of the glass outline at plan angle th (world), height z"""
        t = min(z, Hg) / Hg
        return radius(min(z, Hg)) * (1 + kk * math.cos(3 * (th - twist * t))) / (1 + kk * 0.35)

    for k in range(9):
        lobe = (k // 3) * 2 * np.pi / 3 + ((k % 3) - 1) * 0.30      # three fins on each lobe
        rings, edge = [], []
        for z in zs:
            t = min(z / Hg, 1.0)
            th = lobe + twist * t
            if z < 26.0:                                           # base: the fins splay into arches to the ground
                u = (26.0 - z) / 26.0
                rin = r_out(26.0, th) + 0.3
                rex = rin + 3.4 + 24.0 * u ** 1.8
                th = th + ((k % 3) - 1) * 0.10 * u
            elif z <= Hg:
                rin = r_out(z, th) + 0.3
                rex = rin + 3.2 + 1.6 * ((k % 3) == 1)
            else:                                                  # crown: the fins of each lobe rise and gather
                u = (z - Hg) / (H - 2.0 - Hg)
                rin = max(0.6, r_out(Hg, th) * (1 - u) ** 1.2 - 0.5)
                rex = rin + (3.6 + 1.6 * ((k % 3) == 1)) * (1 - 0.7 * u)
                th = lobe + twist + ((k % 3) - 1) * 0.30 * (-u)     # the three fins close toward the lobe's centre
            c, sn = math.cos(th), math.sin(th)
            tg = np.array([-sn, c])
            w = 0.75 if z < Hg else 0.75 * (1 - 0.5 * min(1, (z - Hg) / (H - Hg)))
            pi_, pe = np.array([c, sn]) * rin, np.array([c, sn]) * rex
            ring = [np.r_[pi_ - tg * w, z], np.r_[pe - tg * w, z], np.r_[pe + tg * w, z], np.r_[pi_ + tg * w, z]]
            rings.append(np.array(ring))
            edge.append([pe[0], pe[1], z])
        mb.loft(rings, M["white_metal"], closed=True, smooth=False, cap_top=True)
        lines.append(np.array(edge))
    # floor rings every 6 floors show as delicate white bands proud of the glass
    for z in fl[::6]:
        ring = A.offset(outline(z), 0.45)
        mb.loft([np.c_[ring, np.full(len(ring), z - 0.25)], np.c_[ring, np.full(len(ring), z + 0.25)]],
                M["white_metal"], smooth=True)
        lines.append(np.c_[ring, np.full(len(ring), z)][::4])
    # lantern at the top of the glass, an open crown frame between the ribs, a needle
    top = outline(Hg - 4.0)
    mb.prism(A.offset(top, -0.6), Hg - 4.0, Hg + 6.0, M["lamp_soft"], cap_bot=False)
    mb.tube(np.array([[0, 0, Hg + 6.0], [0, 0, H + 18.0]]), [1.0, 0.12], M["stainless"], sides=10)
    # base: glass lobby under the tripod, travertine forecourt, a reflecting ring of water
    base = outline(24.0)
    mb.prism(A.offset(base, -1.0), 0.18, 24.0, M["glass_clear"], cap_top=False, cap_bot=False)
    mb.prism(A.offset(base, -9.0), 0.18, 24.0, M["travertine"])
    ring_o = tri_round(radius(24.0) * 1.3 + 34.0, 0.18, 96)
    ring_i = tri_round(radius(24.0) * 1.3 + 30.0, 0.18, 96)
    mb.prism(ring_o + 0.0, 0.0, 0.16, M["travertine_pave"])
    wat = A.MB(name + "_pool")
    wat.loft([np.c_[ring_i, np.full(96, 0.2)], np.c_[ring_o * 0.97, np.full(96, 0.2)]], M["water"], smooth=False)
    obs = out + [mb.build(coll), wat.build(coll)]
    return obs, H, lines


# ------------------------------------------------------------------------------------------------ five more

def t_twist(M, coll, rng, H=300.0):
    """Rounded square, 90 degree twist and taper, continuous white balcony bands floor by floor."""
    name = "PRD_twist"
    tw = math.radians(90)
    sq = A.resample(A.rrect(36.0, 36.0, 9.0, 8), count=96)

    def outline(z):
        t = z / H
        return rot(sq * (1 - 0.32 * t), tw * t)

    fl = floors_list(14.0, H - 10.0, 3.8)
    out = A.facade(name, coll, outline, [14.0] + fl, M, rng, glass=M["glass_blue"], frame=M["alu_brushed"],
                   band=0.0, fin_depth=0.1, fin_w=0.05, fin_every=4, lit=0.55)
    mb = A.MB(name + "_bands")
    for z in fl[:-1]:
        o = outline(z)
        e = A.offset(o, 1.6)
        mb.loft([np.c_[o, np.full(96, z - 0.3)], np.c_[e, np.full(96, z - 0.3)], np.c_[e, np.full(96, z + 0.12)],
                 np.c_[o, np.full(96, z + 0.12)]], M["white_metal"], smooth=True)
    mb.prism(A.offset(outline(H - 10.0), -0.5), H - 10.0, H, M["white_metal"])
    mb.prism(A.offset(outline(14.0), -4.0), 0.18, 14.0, M["limestone"])
    mb.prism(A.rrect(70.0, 70.0, 6.0, 4), 0.0, 0.18, M["paving"])
    return out + [mb.build(coll)], H


def t_blade(M, coll, rng, H=280.0):
    """A lozenge blade in silver glass with a raking crown cut, deep vertical fins on the long faces."""
    name = "PRD_blade"
    lz = np.array([[-28.0, 0.0], [0.0, -9.0], [28.0, 0.0], [0.0, 9.0]])
    lz = A.resample(lz, count=64)

    def outline(z):
        return lz * (1 - 0.1 * z / H)

    def ztop(x):                                          # inclined crown: higher on +y
        return H - 40.0 + 40.0 * (x[0] + 28.0) / 56.0

    fl = floors_list(10.0, H - 44.0, 3.9)
    out = A.facade(name, coll, outline, [10.0] + fl, M, rng, glass=M["glass_silver"], frame=M["dark_metal"],
                   spandrel=M["dark_metal"], band=0.5, fin_depth=0.9, fin_w=0.12, fin_every=2, lit=0.5)
    mb = A.MB(name + "_crown")
    top = outline(H - 44.0)
    hi = np.array([[x, y, ztop((x, y))] for x, y in top])
    lo = np.c_[top, np.full(len(top), H - 44.0)]
    mb.loft([lo, hi], M["glass_silver"], smooth=False)
    mb.ngon(hi[::-1], M["dark_metal"])
    mb.prism(A.offset(outline(10.0), -3.0), 0.18, 10.0, M["granite"])
    mb.prism(A.rrect(80.0, 64.0, 4.0, 4), 0.0, 0.18, M["paving"])
    return out + [mb.build(coll)], H


def t_swell(M, coll, rng, H=250.0):
    """A softly swelling superellipse in bronze glass wrapped in continuous vertical flutes."""
    name = "PRD_swell"
    base = A.superellipse(40.0, 30.0, 3.0, 120)

    def outline(z):
        t = z / H
        return base * (0.82 + 0.3 * math.sin(math.pi * min(t * 1.1, 1.0)) - 0.25 * t ** 3)

    fl = floors_list(12.0, H - 8.0, 3.8)
    out = A.facade(name, coll, outline, [12.0] + fl, M, rng, glass=M["glass_bronze"], frame=M["champagne"],
                   band=0.0, fin_depth=0.55, fin_w=0.16, fin_every=3, lit=0.55, fin_mat=M["champagne"])
    mb = A.MB(name + "_cap")
    mb.prism(A.offset(outline(H - 8.0), -0.3), H - 8.0, H, M["champagne"])
    mb.prism(A.offset(outline(12.0), -3.0), 0.18, 12.0, M["travertine"])
    mb.prism(A.rrect(66.0, 70.0, 6.0, 4), 0.0, 0.18, M["paving"])
    return out + [mb.build(coll)], H


def t_needle(M, coll, rng, H=330.0):
    """A slender tapering cylinder in blue glass, horizontal white rings every three floors, a needle."""
    name = "PRD_needle"
    n = 72
    ang = np.linspace(0, 2 * np.pi, n, endpoint=False)
    circ = np.stack([np.cos(ang), np.sin(ang)], -1)
    Hg = H - 60.0

    def outline(z):
        return circ * (19.0 * (1 - 0.62 * (z / Hg) ** 1.3) + 1.5)

    fl = floors_list(12.0, Hg, 4.0)
    out = A.facade(name, coll, outline, [12.0] + fl, M, rng, glass=M["glass_blue"], frame=M["alu_brushed"],
                   band=0.0, fin_depth=0.1, fin_w=0.05, fin_every=3, lit=0.55)
    mb = A.MB(name + "_rings")
    for z in fl[::3]:
        o, e = outline(z), A.offset(outline(z), 1.0)
        mb.loft([np.c_[o, np.full(n, z - 0.35)], np.c_[e, np.full(n, z - 0.35)], np.c_[e, np.full(n, z + 0.35)],
                 np.c_[o, np.full(n, z + 0.35)]], M["white_metal"], smooth=True)
    mb.tube(np.array([[0, 0, Hg], [0, 0, H]]), [outline(Hg)[0, 0] * 0.9, 0.2], M["white_metal"], sides=24)
    mb.prism(outline(12.0) * 0.8, 0.18, 12.0, M["limestone"])
    mb.prism(A.rrect(60.0, 60.0, 8.0, 4), 0.0, 0.18, M["paving"])
    return out + [mb.build(coll)], H


def t_twins(M, coll, rng, H1=260.0, H2=205.0):
    """Two elliptical shafts of different heights in green glass, joined by a sky bridge and a shared podium."""
    name = "PRD_twins"
    el = A.superellipse(26.0, 20.0, 2.0, 72)
    obs = []
    mb = A.MB(name + "_podium")
    for i, (dx, H) in enumerate(((-13.5, H1), (13.5, H2))):
        def outline(z, dx=dx, H=H):
            return el * (1 - 0.18 * z / H) + [dx, 0.0]
        fl = floors_list(16.0, H - 6.0, 3.8)
        obs += A.facade(f"{name}_{i}", coll, outline, [16.0] + fl, M, rng, glass=M["glass_green"],
                        frame=M["white_metal"], band=0.0, fin_depth=0.35, fin_w=0.1, fin_every=2, lit=0.55,
                        fin_mat=M["white_metal"])
        mb.prism(A.offset(outline(H - 6.0), -0.3), H - 6.0, H, M["white_metal"])
    mb.box((0.0, 0.0, 150.0), (14.0, 9.0, 8.0), M["glass_clear"])
    mb.box((0.0, 0.0, 146.0), (14.5, 9.5, 0.8), M["white_metal"])
    mb.prism(A.rrect(62.0, 30.0, 10.0, 6), 0.18, 16.0, M["glass_clear"])
    mb.prism(A.rrect(64.0, 32.0, 10.0, 6), 16.0, 17.2, M["white_metal"])
    mb.prism(A.rrect(70.0, 60.0, 6.0, 4), 0.0, 0.18, M["paving"])
    return obs + [mb.build(coll)], H1


TYPES = dict(meridian=t_meridian, twist=t_twist, blade=t_blade, swell=t_swell, needle=t_needle, twins=t_twins)


def remove_prefixes(prefixes):
    gone = 0
    for o in list(bpy.data.objects):
        if any(o.name == p or o.name.startswith(p + "_") for p in prefixes):
            bpy.data.objects.remove(o, do_unlink=True)
            gone += 1
    return gone


def build(M, coll, sites):
    rng = np.random.default_rng(57)
    info, lines_w = {}, None
    for key, (kind, a, s) in sites.items():
        res = TYPES[kind](M, coll, rng)
        obs, H = res[0], res[1]
        e = A.place([o for o in obs if o is not None], f"PRD_{kind}_grp", coll, a, s, 0.15, 0.0)
        info[kind] = dict(a=a, s=s, height=H, replaces=key)
        if kind == "meridian":
            # feature lines to world space: local (x = s, y = a) -> plan -> world
            lines_w = []
            for pts in res[2]:
                w = [list(map(float, G.P2W(a + p[1], s + p[0], p[2] + 0.15))) for p in pts]
                lines_w.append(w)
    return info, lines_w


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("blend", nargs="?")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--tex", default="")
    ap.add_argument("--lines", default="")
    ap.add_argument("--lineup", default="")
    a = ap.parse_args(argv)
    if a.lineup:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        M = materials(a.tex)
        coll = G.collection("towers_prod")
        sites = {f"L{i}": (k, 0.0, (i - 2.5) * 90.0) for i, k in enumerate(TYPES)}
        info, lines = build(M, coll, sites)
        bpy.ops.wm.save_as_mainfile(filepath=a.lineup)
        print("[towers_p] lineup", info)
        return
    bpy.ops.wm.open_mainfile(filepath=a.blend)
    gone = remove_prefixes(list(REPLACE))
    M = materials(a.tex)
    coll = G.collection("towers_prod")
    info, lines = build(M, coll, REPLACE)
    if a.lines and lines:
        json.dump(dict(tower="meridian", a=REPLACE["T30"][1], s=REPLACE["T30"][2], height=info["meridian"]["height"],
                       lines=lines), open(a.lines, "w"))
    bpy.ops.wm.save_as_mainfile(filepath=a.out)
    print("[towers_p] removed", gone, "objects;", info)


if __name__ == "__main__":
    main()
