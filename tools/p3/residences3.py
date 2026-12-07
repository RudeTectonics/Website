"""
Phase 3 residences (bpy): three houses designed in detail, each replacing a Phase 2 massing study on the same site.

R1  Strata cliff house   headland, cliff site C1. Three travertine-floored bars set into the rock face, each fanned a
                         few degrees from the one below, cantilevering 6-11 m beyond the face; frameless glazing
                         recessed under deep roof plates; bronze fins on the flanks; a lap pool on the top bar's
                         roof; a board-formed stair core cast against the rock.
R2  Hillside terrace     upper hillside pad. Three long board-formed walls run down the slope and carry three
    villa                horizontal roof planes that step down with it; glass between the walls; planted roofs;
                         an infinity pool on the lowest terrace; a timber screen to the road.
R3  Shell house          headland, cliff site C8. A thin white shell roof (saddle surface on an oval plan) on six
                         slender columns over an oval glass pavilion; travertine plinth cantilevering past the rim.

All three have interiors (floors, a lit ceiling, a few furniture blocks) so the glazing has depth at dusk. Local frame
as in Phase 2: origin at the rim (or pad centre), +y out toward the view (over the water / downhill), z = 0 at the
plateau (or pad).
"""
from __future__ import annotations

import json
import math
import os
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "city2"))
import arch as A  # noqa: E402
import geom as G  # noqa: E402

R1_SITE = 1          # index in the Phase 2 cliff_sites list (c6.json)
R3_SITE = 8
R2_PAD = (888.09, 882.67)


def _box(mb, x0, x1, y0, y1, z0, z1, mat):
    mb.box(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), (x1 - x0, y1 - y0, z1 - z0), mat)


def _rot(pts, ang, about=(0.0, 0.0)):
    c, s = math.cos(ang), math.sin(ang)
    p = np.asarray(pts, float) - about
    return np.c_[p[:, 0] * c - p[:, 1] * s, p[:, 0] * s + p[:, 1] * c] + about


def _rect(x0, x1, y0, y1):
    return np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], float)


def _furniture(it, M, x0, x1, y0, y1, z, rng, n=4):
    for _ in range(n):
        cx, cy = rng.uniform(x0 + 2, x1 - 2), rng.uniform(y0 + 1.5, y1 - 2.5)
        w, d, h = rng.uniform(1.6, 3.2), rng.uniform(0.8, 1.2), rng.choice([0.42, 0.75, 0.9])
        it.box((cx, cy, z + h / 2), (w, d, h), M["int_core"] if rng.random() < 0.6 else M["wood"])


# ------------------------------------------------------------------ R1 strata cliff house
def strata_house(M, coll, face, top, rng):
    sk, gl, it, lt, br = A.MB("R1_structure"), A.MB("R1_glass"), A.MB("R1_interior"), A.MB("R1_lights"), A.MB("R1_bronze")
    bars = [dict(z0=0.0, w=28.0, proj=9.0, ang=0.0), dict(z0=-5.2, w=24.0, proj=6.5, ang=math.radians(-7)),
            dict(z0=-10.4, w=32.0, proj=11.0, ang=math.radians(6))]
    for k, b in enumerate(bars):
        z0 = b["z0"]
        yf = (face(top + z0 + 1.8) if k else 0.0) + b["proj"]        # front: beyond the rock face
        yb = min(yf - 13.0, -6.0)                                     # back: inside the rock / plateau
        w = b["w"]
        x0, x1 = -w / 2 + (k - 1) * 3.0, w / 2 + (k - 1) * 3.0
        ang = b["ang"]

        def P(poly, ang=ang):
            return _rot(poly, ang, about=(0.0, yb))
        # floor plate with a tapered nose, roof plate projecting 2.4 m past the glass
        sk.prism(P(_rect(x0 - 0.4, x1 + 0.4, yb, yf + 0.6)), z0 - 0.7, z0, M["travertine"])
        sk.prism(P(_rect(x0 - 1.0, x1 + 1.0, yb, yf + 2.4)), z0 + 3.9, z0 + 4.55, M["travertine"])
        sk.prism(P(_rect(x0 - 0.2, x1 + 0.2, yf + 2.2, yf + 2.4)), z0 + 3.6, z0 + 3.9, M["bronze"])     # fascia
        # glass skin, recessed 1.4 m behind the roof edge; frameless with thin bronze mullions every 3.2 m
        g0, g1 = x0 + 0.6, x1 - 0.6
        gl.prism(P(_rect(g0, g1, yf - 0.9, yf - 0.8)), z0, z0 + 3.9, M["glass_clear"])
        for side in (g0, g1):
            gl.prism(P(_rect(side - 0.05, side + 0.05, yf - 9.0, yf - 0.85)), z0, z0 + 3.9, M["glass_clear"])
        for x in np.arange(g0, g1 + 0.01, 3.2):
            br.prism(P(_rect(x - 0.04, x + 0.04, yf - 0.95, yf - 0.75)), z0, z0 + 3.9, M["bronze"])
        # bronze fins on the flanks, a side wall into the rock
        for side, sg in ((x0, -1), (x1, 1)):
            for y in np.arange(yf - 9.0, yf - 0.6, 0.9):
                br.prism(P(_rect(side + sg * 0.05, side + sg * 0.45, y, y + 0.08)), z0, z0 + 3.9, M["bronze"])
            sk.prism(P(_rect(side - 0.25, side + 0.25, yb, yf - 9.0)), z0 - 0.7, z0 + 4.55, M["concrete_board"])
        # interior: wood floor, lit ceiling, furniture, back wall
        it.prism(P(_rect(g0, g1, yb + 0.4, yf - 0.9)), z0, z0 + 0.04, M["wood_floor"], cap_bot=False)
        lt.prism(P(_rect(g0 + 0.5, g1 - 0.5, yf - 8.0, yf - 1.6)), z0 + 3.55, z0 + 3.6, M["int_ceiling_res"])
        it.prism(P(_rect(g0, g1, yb + 0.4, yb + 0.8)), z0, z0 + 3.9, M["travertine"])
        for _ in range(5):
            cx, cy = rng.uniform(g0 + 2, g1 - 2), rng.uniform(yf - 8.0, yf - 2.5)
            wd, dp, h = rng.uniform(1.6, 3.2), rng.uniform(0.8, 1.2), float(rng.choice([0.42, 0.75, 0.9]))
            it.prism(P(_rect(cx - wd / 2, cx + wd / 2, cy - dp / 2, cy + dp / 2)), z0 + 0.04, z0 + h,
                     M["int_core"] if rng.random() < 0.6 else M["wood"])
        if k == 0:                                                     # lap pool on the top roof, glass edge
            sk.prism(P(_rect(x0 + 3.0, x1 - 3.0, yf - 2.0, yf + 1.4)), z0 + 4.55, z0 + 5.4, M["travertine"])
            sk.prism(P(_rect(x0 + 3.3, x1 - 3.3, yf - 1.7, yf + 1.1)), z0 + 5.32, z0 + 5.36, M["water"])
            gl.prism(P(_rect(x0 + 3.0, x1 - 3.0, yf + 1.4, yf + 1.48)), z0 + 4.55, z0 + 5.5, M["glass_clear"])
    # stair and lift core: a board-formed fin cast against the rock along the east flank
    ylo = face(top - 9.0)
    sk.prism(_rect(16.5, 20.5, -8.0, ylo + 2.5), -15.5, 5.6, M["concrete_board"])
    # plateau: travertine entrance court, a low wall, the drive
    sk.prism(_rect(-18.0, 22.0, -22.0, -5.0), -0.6, 0.0, M["travertine_pave"])
    sk.prism(_rect(-18.0, 10.0, -22.4, -22.0), 0.0, 1.6, M["concrete_board"])
    return [mb.build(coll) for mb in (sk, gl, it, lt, br)]


# ------------------------------------------------------------------ R3 shell house
def shell_house(M, coll, face, top, rng):
    rx, ry = 17.0, 11.0
    cy = 3.0                                     # centre of the oval, toward the rim
    step = 0.3
    xs = np.arange(-rx - 3, rx + 3, step)
    ys = np.arange(cy - ry - 3, cy + ry + 3, step)
    zs = np.arange(2.5, 12.0, step)
    X, Y, Z = np.meshgrid(xs, ys, zs, indexing="ij")
    u, v = X / rx, (Y - cy) / ry
    surf = 6.4 + 2.6 * u ** 2 - 1.1 * v ** 2 + 0.6 * u          # saddle, lifted at the ends, higher toward +x
    r = np.sqrt(u ** 2 + v ** 2)
    thick = 0.16 + 0.22 * np.clip(1 - r, 0, 1)                    # thin at the edge, thicker over the columns
    f = np.abs(Z - surf) - thick
    edge = (np.sqrt((X / (rx * 1.0)) ** 2 + ((Y - cy) / (ry * 1.0)) ** 2) - 1.0) * min(rx, ry)
    f = np.maximum(f, edge)
    sh = A.sdf_mesh("R3_shell", coll, f, (xs[0], ys[0], zs[0]), step, M["white_shell"])
    sk, gl, it, lt = A.MB("R3_structure"), A.MB("R3_glass"), A.MB("R3_interior"), A.MB("R3_lights")
    # plinth: travertine, cantilevering 5 m past the rim
    t = np.linspace(0, 2 * np.pi, 64, endpoint=False)
    oval = lambda a, b, dy=0.0: np.c_[a * np.cos(t), cy + dy + b * np.sin(t)]
    sk.prism(oval(rx + 2.5, ry + 2.5), -1.0, 0.0, M["travertine"])
    sk.prism(_rect(-12.0, 12.0, ry + cy, ry + cy + 5.5), -0.9, 0.0, M["travertine"])          # terrace prow
    gl.prism(_rect(-12.0, 12.0, ry + cy + 5.5, ry + cy + 5.58), 0.0, 1.05, M["glass_clear"])
    # oval glass pavilion, inset 3.5 m under the shell; height follows the shell's underside (approx.)
    gin = oval(rx - 3.5, ry - 3.5)
    for i in range(len(gin)):
        p0, p1 = gin[i], gin[(i + 1) % len(gin)]
        uu, vv = (p0[0] + p1[0]) / 2 / rx, ((p0[1] + p1[1]) / 2 - cy) / ry
        zt = 6.4 + 2.6 * uu ** 2 - 1.1 * vv ** 2 + 0.6 * uu - 0.45
        q = np.array([[p0[0], p0[1], 0.0], [p1[0], p1[1], 0.0], [p1[0], p1[1], zt], [p0[0], p0[1], zt]])
        gl.ngon(q, M["glass_clear"])
    it.prism(oval(rx - 3.6, ry - 3.6), 0.0, 0.05, M["wood_floor"], cap_bot=False)
    lt.prism(oval(rx - 6.0, ry - 6.0), 5.2, 5.25, M["int_ceiling_res"])
    it.prism(_rect(-4.0, 4.0, cy - 2.0, cy + 1.0), 0.05, 3.2, M["travertine"])                  # core
    for _ in range(6):
        x, y = rng.uniform(-10, 10), rng.uniform(cy - 4, cy + 5)
        if abs(x) < 5 and abs(y - cy) < 2.5:
            continue
        it.box((x, y, 0.4), (rng.uniform(1.6, 3.0), 1.0, 0.8), M["int_core"] if rng.random() < 0.5 else M["wood"])
    # six slender columns where the shell is thickest
    for (px, py) in [(-9.0, cy - 5.0), (0.0, cy - 6.0), (9.0, cy - 5.0), (-9.0, cy + 5.0), (0.0, cy + 6.0), (9.0, cy + 5.0)]:
        uu, vv = px / rx, (py - cy) / ry
        zt = 6.4 + 2.6 * uu ** 2 - 1.1 * vv ** 2 + 0.6 * uu
        sk.tube(np.array([[px, py, 0.0], [px, py, zt]]), [0.16, 0.16], M["white_metal"], sides=12)
    # pool along the rim
    sk.prism(_rect(-14.0, -2.0, ry + cy + 1.0, ry + cy + 4.2), -0.4, -0.05, M["water"])
    return [sh] + [mb.build(coll) for mb in (sk, gl, it, lt)]


# ------------------------------------------------------------------ R2 hillside terrace villa
def terrace_villa(M, coll, hs, a, s, z, face, rng):
    """Local +y downhill. Ground heights relative to the pad from the terrain."""
    sk, gl, it, lt, pl = A.MB("R2_structure"), A.MB("R2_glass"), A.MB("R2_interior"), A.MB("R2_lights"), A.MB("R2_roofs")
    levels = [dict(y0=-14.0, y1=0.0, z=0.0), dict(y0=-2.0, y1=12.0, z=-3.8), dict(y0=10.0, y1=24.0, z=-7.6)]
    xs = [-17.0, -3.0, 13.0]                                   # three long walls
    for k, L in enumerate(levels):
        z0 = L["z"]
        x0, x1 = -21.0 + 2 * k, 17.0 - 1.5 * k
        sk.prism(_rect(x0 - 0.3, x1 + 0.3, L["y0"], L["y1"] + 0.3), z0 - 0.6, z0, M["concrete_board"])
        it.prism(_rect(x0, x1, L["y0"] + 0.2, L["y1"] - 1.2), z0, z0 + 0.04, M["travertine_pave"], cap_bot=False)
        # roof plane overshooting 4 m toward the view; planted except a strip of travertine
        sk.prism(_rect(x0 - 1.0, x1 + 1.0, L["y0"], L["y1"] + 4.0), z0 + 3.4, z0 + 3.85, M["concrete_smooth"])
        pl.prism(_rect(x0 - 0.4, x1 + 0.4, L["y0"] + 0.4, L["y1"] + 3.3), z0 + 3.85, z0 + 4.05, M["soil"])
        gl.prism(_rect(x0 + 0.3, x1 - 0.3, L["y1"] - 1.25, L["y1"] - 1.15), z0, z0 + 3.4, M["glass_clear"])
        for x in np.arange(x0 + 0.3, x1 - 0.2, 2.8):
            it.prism(_rect(x - 0.03, x + 0.03, L["y1"] - 1.3, L["y1"] - 1.1), z0, z0 + 3.4, M["dark_metal"])
        lt.prism(_rect(x0 + 1.0, x1 - 1.0, L["y0"] + 2.0, L["y1"] - 2.0), z0 + 3.3, z0 + 3.35, M["int_ceiling_res"])
        _furniture(it, M, x0, x1, L["y0"] + 2, L["y1"] - 2, z0 + 0.04, rng, 4)
    for x in xs:                                                # the walls run down the slope, past the glass
        for k, L in enumerate(levels):
            sk.prism(_rect(x - 0.35, x + 0.35, L["y0"] - 1.0, L["y1"] + 2.0), L["z"] - 2.0, L["z"] + 3.4,
                     M["concrete_board"])
    # infinity pool on the lowest terrace, and its deck
    L = levels[-1]
    sk.prism(_rect(-18.0, 14.0, L["y1"] + 0.3, L["y1"] + 9.0), L["z"] - 0.9, L["z"] + 0.0, M["travertine_pave"])
    sk.prism(_rect(-16.0, 6.0, L["y1"] + 3.0, L["y1"] + 8.6), L["z"] - 0.4, L["z"] - 0.06, M["water"])
    # timber screen to the road (uphill)
    for x in np.arange(-20.0, 16.0, 0.22):
        sk.prism(_rect(x, x + 0.08, -15.0, -14.8), -0.5, 3.4, M["wood"])
    obs = [mb.build(coll) for mb in (sk, gl, it, lt, pl)]
    return obs


# ------------------------------------------------------------------ build
def _face_rot(fa, fs):
    return math.atan2(-fs, fa)


def remove_phase2(names_prefix):
    n = 0
    for o in list(bpy.data.objects):
        if o.name.startswith(names_prefix):
            bpy.data.objects.remove(o, do_unlink=True)
            n += 1
    return n


def build(M, terrain_dir, c6_json, coll_name="residences3"):
    import residences as R2
    import vegetation as V
    coll = G.collection(coll_name)
    rng = np.random.default_rng(5)
    hs, _, _ = V.height_sampler(terrain_dir)
    info = {}
    sites = json.load(open(c6_json))["cliff_sites"]
    # Phase 2 names the cliff houses by their index in its own candidate list; match by position instead
    for key, idx, fn in (("R1", R1_SITE, strata_house), ("R3", R3_SITE, shell_house)):
        st = sites[idx]
        f = st["f"]
        # the Phase 2 house whose group empty sits on this rim point
        w = G.P2W(st["a"], st["s"], st["z"])
        hit = [o.name for o in bpy.data.objects
               if o.type == "EMPTY" and o.name.endswith("_cliff_grp") and np.linalg.norm(np.array(o.location) - w) < 3.0]
        for nm in hit:
            info[key + "_removed"] = remove_phase2(nm[: -len("_grp")])
        # the rock profile in the house's own frame (rim at the origin)
        lip, top, face = R2.cliff_profile(hs, st["a"], st["s"], f, 30.0)
        obs = fn(M, coll, face, st["z"], rng)
        e = G.parent_all(key + "_grp", obs, coll)
        G.place(e, st["a"], st["s"], st["z"], _face_rot(f[0], f[1]))
        info[key] = dict(a=st["a"], s=st["s"], z=st["z"], f=f)
    pads = json.load(open(os.path.join(terrain_dir, "pads.json")))
    k = int(np.argmin([math.hypot(p["a"] - R2_PAD[0], p["s"] - R2_PAD[1]) for p in pads]))
    pd = pads[k]
    info["R2_removed"] = remove_phase2(f"H{k}_")
    obs = terrace_villa(M, coll, hs, pd["a"], pd["s"], pd["z"], pd["face"], rng)
    e = G.parent_all("R2_grp", obs, coll)
    G.place(e, pd["a"], pd["s"], pd["z"], _face_rot(*pd["face"]))
    info["R2"] = dict(a=pd["a"], s=pd["s"], z=pd["z"], f=pd["face"], pad=k)
    print("[residences3]", info)
    return info

