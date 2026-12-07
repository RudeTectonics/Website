"""
Phase 3 museum: three sculptural concepts on the Phase 2 site (plan a 212..320, |s| < 100), each with a transparent
atrium through which the setting sun is seen from the arrival plaza.

The atrium is cut along the solstice sunset line, not along the plaza axis: the sun sets 2-6 deg left of the axis
(azimuth 294-298 deg at 6-1 deg elevation), so the atrium runs from (front) s = -4 to (back) s = -11. Its glazed
ends carry mullions and transoms placed off the sun's lines of sight for every sky in the sunset studies, so no
mullion cuts the sun.

Concepts (all are design studies, not the architect's work):
  A "Tidal wings"   two white concrete wings that rise toward the atrium and curl over it like a breaking wave;
  B "Strata canyon" a travertine mass in geological courses, split by a slot canyon (the atrium) whose walls step
                    and undulate course by course; a bridge crosses it high up;
  C "Floating shell" one thin white shell roof lifted over stone gallery pavilions, highest over the glass atrium.

Local frame: x = plan s, y = plan a - 264, z up; placed at plan (264, 0).
"""
from __future__ import annotations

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

CENTER_A = 264.0
FRONT_Y, BACK_Y = -50.0, 54.0
CAM = dict(a=-4.0, s=1.0, z=1.65)
# sun (azimuth - 300, elevation) for the skies of the sunset studies: ES037B, ES040B, and the re-aimed Qwantani and
# ES032B (2.1 deg, Belfast's elevation); see sky3.SKIES
SUNS = [(-2.07, 1.0), (-1.92, 0.8), (-2.89, 2.1)]


def sun_xz(y, cam=CAM):
    """Where each sun's line of sight from the hero camera crosses the plane y (local) -> list of (x, z)."""
    a = CENTER_A + y
    out = []
    for d, e in SUNS:
        da = a - cam["a"]
        out.append((cam["s"] + da * math.tan(math.radians(d)), cam["z"] + da / math.cos(math.radians(d)) * math.tan(math.radians(e))))
    return out


def canyon_x(y):
    """Centre line of the atrium (local x) along the sunset line, between the low and the high suns."""
    xs = [x for x, _ in sun_xz(y)]
    return 0.5 * (min(xs) + max(xs))


def _grid(x0, x1, y0, y1, z0, z1, step):
    xs = np.arange(x0, x1 + step, step)
    ys = np.arange(y0, y1 + step, step)
    zs = np.arange(z0, z1 + step, step)
    X, Y, Z = np.meshgrid(xs, ys, zs, indexing="ij")
    return X, Y, Z, (x0, y0, z0)


def _sdf_rect_plan(X, Y, hx, hy, r):
    qx = np.abs(X) - hx + r
    qy = np.abs(Y) - hy + r
    return np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r


# ------------------------------------------------------------------------------------------------ glazing

def glass_end(mb_glass, mb_frame, M, y, xl_fn, xr_fn, z0, z1, mat_glass, mat_frame, step_x=3.0, step_z=4.5,
              avoid=0.9, normal_sign=1):
    """A glazed end wall in the plane y between x = xl_fn(z) and xr_fn(z), from z0 to z1, with mullions and
    transoms kept clear of the suns' lines of sight."""
    zs = np.linspace(z0, z1, 40)
    left = np.array([[xl_fn(z), y, z] for z in zs])
    right = np.array([[xr_fn(z), y, z] for z in zs])
    ring = np.vstack([left, right[::-1]])
    # glass as quads between the two edges (robust for non-convex outlines)
    for i in range(len(zs) - 1):
        q = [left[i], right[i], right[i + 1], left[i + 1]]
        mb_glass.ngon(q if normal_sign > 0 else q[::-1], mat_glass)
    suns = sun_xz(y)
    xmin, xmax = left[:, 0].min(), right[:, 0].max()
    xs = np.arange(math.floor(xmin / step_x) * step_x, xmax, step_x)
    for x in xs:
        if any(abs(x - sx) < avoid for sx, _ in suns):
            continue
        # vertical mullion where x lies inside the opening
        inside = [(z) for z in zs if xl_fn(z) + 0.2 < x < xr_fn(z) - 0.2]
        if len(inside) < 2:
            continue
        mb_frame.box((x, y, (inside[0] + inside[-1]) / 2), (0.08, 0.45, inside[-1] - inside[0]), mat_frame)
    for z in np.arange(z0 + step_z, z1, step_z):
        if any(abs(z - sz) < avoid for _, sz in suns):
            # split the transom around the sun crossing instead of dropping it
            pass
        xa, xb = xl_fn(z) + 0.1, xr_fn(z) - 0.1
        cuts = sorted(sx for sx, sz in suns if abs(z - sz) < avoid)
        segs = [[xa, xb]]
        for c in cuts:
            nseg = []
            for s0, s1 in segs:
                if s0 < c - avoid and c + avoid < s1:
                    nseg += [[s0, c - avoid], [c + avoid, s1]]
                elif s0 < c + avoid < s1 and c - avoid <= s0:
                    nseg.append([c + avoid, s1])
                elif s0 < c - avoid < s1 and c + avoid >= s1:
                    nseg.append([s0, c - avoid])
                elif not (s0 >= c - avoid and s1 <= c + avoid):
                    nseg.append([s0, s1])
            segs = nseg
        for s0, s1 in segs:
            if s1 - s0 > 0.3:
                mb_frame.box(((s0 + s1) / 2, y, z), (s1 - s0, 0.4, 0.08), mat_frame)
    return ring


def glass_roof(mb_glass, mb_frame, M, y0, y1, xl_fn, xr_fn, z_fn, step=2.4):
    """A glazed roof over the atrium (slightly vaulted), with deep fins every `step` metres along y."""
    ys = np.arange(y0, y1 + 1e-6, step)
    nx = 12
    rows = []
    for y in ys:
        xl, xr = xl_fn(y), xr_fn(y)
        xs = np.linspace(xl, xr, nx)
        rows.append(np.array([[x, y, z_fn(y) + 1.6 * (1 - ((x - (xl + xr) / 2) / ((xr - xl) / 2 + 1e-6)) ** 2)] for x in xs]))
    for j in range(len(ys) - 1):
        for i in range(nx - 1):
            mb_glass.ngon([rows[j][i], rows[j][i + 1], rows[j + 1][i + 1], rows[j + 1][i]], M["glass_atrium"])
    for j, y in enumerate(ys):
        r = rows[j]
        for i in range(nx - 1):
            p0, p1 = r[i] - [0, 0, 0.5], r[i + 1] - [0, 0, 0.5]
            mb_frame.seg_box(p0, p1, 0.12, 1.0, M["white_metal"])


# ------------------------------------------------------------------------------------------------ concept B

def concept_B(M, coll, step=0.6):
    """Strata canyon: a travertine mesa in geological courses, split by a flowing slot canyon on the sunset line."""
    X, Y, Z, org = _grid(-104, 104, -62, 66, -1.0, 50.0, step)
    course = 3.2
    # outer walls: a slight batter and soft strata ledges (continuous, not stepped)
    led = 0.35 * np.sin(2 * np.pi * Z / course) + 0.5 * np.sin(Z / 5.0 + Y / 31.0) * np.sin(X / 23.0)
    plan = _sdf_rect_plan(X, Y + 2.0, 98.0 - 0.06 * Z, 54.0 - 0.06 * Z, 16.0) + led
    xc = np.vectorize(canyon_x)(Y[:, :, 0])[:, :, None]
    dx = X - xc
    # roof: a gently tilted mesa top rising toward the canyon lips (36 m at the ends, 43 m at the lips)
    roof = 43.0 - 7.0 * np.clip((np.abs(dx) - 16.0) / 80.0, 0, 1) ** 0.8 + 0.6 * np.sin(X / 13.0) * np.cos(Y / 17.0)
    solid = np.maximum(np.maximum(plan, Z - roof), -Z - 0.5)
    # the canyon: Antelope-like flowing walls, striated, flaring at both mouths, widening upward
    flare = 7.0 * np.clip((np.abs(Y - 2.0) - 36.0) / 18.0, 0, 1) ** 1.5
    wave = 2.4 * np.sin(Y / 13.0 + Z / 8.5) + 1.1 * np.sin(Y / 5.5 - Z / 4.3) + 0.25 * np.sin(2 * np.pi * Z / 1.6)
    wl = 12.0 + 2.5 * np.clip(Z / 44.0, 0, 1) + flare + wave
    wr = 12.0 + 2.5 * np.clip(Z / 44.0, 0, 1) + flare - wave * 0.8
    canyon = np.maximum(-dx - wl, dx - wr)
    solid = A.smax(solid, -canyon, 1.2)
    # long horizontal slit windows (galleries) on two courses of the outer walls, kept out of the canyon
    slit = np.minimum(np.abs(Z - (2 * course + 1.6)) - 0.9, np.abs(Z - (6 * course + 1.6)) - 0.7)
    void = np.maximum(np.maximum(slit, -plan - 1.8), 20.0 - np.abs(dx))
    solid = np.maximum(solid, -void)
    ob = A.sdf_mesh("museumB_mass", coll, solid, org, step, M["strata"], smooth=True)
    A.box_uv(ob)
    gl = A.MB("museumB_glass")
    fr = A.MB("museumB_frames")
    misc = A.MB("museumB_misc")

    def walls(y, z):
        fl = 7.0 * min(max((abs(y - 2.0) - 36.0) / 18.0, 0), 1) ** 1.5
        wv = 2.4 * math.sin(y / 13.0 + z / 8.5) + 1.1 * math.sin(y / 5.5 - z / 4.3)
        base = 12.0 + 2.5 * min(max(z / 44.0, 0), 1) + fl
        return base + wv, base - 0.8 * wv

    for y, sg in ((FRONT_Y + 6.0, -1), (BACK_Y - 6.0, 1)):
        xc0 = canyon_x(y)
        glass_end(gl, fr, M, y, lambda z, y=y, xc0=xc0: xc0 - walls(y, z)[0] + 0.6, lambda z, y=y, xc0=xc0: xc0 + walls(y, z)[1] - 0.6,
                  0.0, 42.0, M["glass_atrium"], M["bronze"], normal_sign=sg)
    glass_roof(gl, fr, M, FRONT_Y + 6.0, BACK_Y - 6.0, lambda y: canyon_x(y) - 15.5, lambda y: canyon_x(y) + 15.0,
               lambda y: 42.6)
    # the bridge: a bronze gallery bridge across the canyon, above the sun lines
    yb = -14.0
    xb = canyon_x(yb)
    misc.box((xb, yb, 35.8), (42.0, 6.0, 0.6), M["bronze"])
    misc.box((xb, yb, 38.9), (42.0, 6.0, 0.4), M["bronze"])
    gl.box((xb, yb, 37.3), (41.0, 6.1, 2.6), M["glass_bronze"])
    # slit-window glazing and warm gallery light behind it (not inside the canyon)
    for zc, hh in ((2 * course + 1.6, 0.9), (6 * course + 1.6, 0.7)):
        ring = A.resample(A.offset(A.rrect(196.0 - 0.12 * zc, 108.0 - 0.12 * zc, 16.0, 10), -1.3) + [0, -2.0], step=2.0)
        n = len(ring)
        for i in range(n):
            p, q = ring[i], ring[(i + 1) % n]
            if min(abs(p[0] - canyon_x(p[1])), abs(q[0] - canyon_x(q[1]))) < 21.0:
                continue
            misc.ngon([np.r_[p, zc - hh], np.r_[q, zc - hh], np.r_[q, zc + hh], np.r_[p, zc + hh]], M["lamp_soft"])
    ys = np.linspace(FRONT_Y - 8, BACK_Y + 6, 40)
    lft = np.array([[canyon_x(y) - 22.0, y, 0.02] for y in ys])
    rgt = np.array([[canyon_x(y) + 22.0, y, 0.02] for y in ys])
    for i in range(len(ys) - 1):
        misc.ngon([lft[i], rgt[i], rgt[i + 1], lft[i + 1]], M["travertine_pave"])
    return [ob, gl.build(coll), fr.build(coll), misc.build(coll)]


# ------------------------------------------------------------------------------------------------ concept A

# galleries carved from the wings: (side, from, to (distance from the atrium centre line), y0, y1, z0, z1)
ROOMS_A = [
    (-1, 17.0, 45.0, -32.0, 30.0, 0.3, 9.0),      # G1 painting gallery (double height), left wing
    (-1, 12.5, 18.5, -6.0, 6.0, 0.3, 6.0),        # G1 portal from the atrium
    (-1, 17.0, 40.0, -36.0, 12.0, 12.0, 27.0),    # G2 sculpture hall (triple height), above G1
    (-1, 11.0, 18.5, -30.0, 6.0, 14.0, 25.0),     # G2's window onto the atrium
    (1, 17.0, 46.0, -28.0, 30.0, 0.3, 9.0),       # G3 painting gallery, right wing
    (1, 12.5, 18.5, -8.0, 4.0, 0.3, 6.0),         # G3 portal
    (1, 17.0, 38.0, -24.0, 44.0, 12.0, 22.0),     # G5 upper gallery, right wing
    (1, 11.0, 18.5, -24.0, -16.0, 12.0, 15.5),    # G5 landing of the bridge
    (1, 11.0, 18.5, 22.0, 34.0, 12.0, 15.5),      # G5 landing of the ramp
    (-1, 11.0, 18.5, -24.0, -16.0, 12.0, 15.5),   # G2 landing of the bridge
] + [(-1, 22.0, 36.0, -33.0 + 8.0 * k, -31.8 + 8.0 * k, 26.0, 80.0) for k in range(6)]   # G2 skylight slots

def concept_A(M, coll, step=0.5):
    """Tidal wings: two white concrete wings rising toward the atrium and curling over it."""
    X, Y, Z, org = _grid(-108, 108, -62, 66, -1.0, 70.0, step)
    xc = np.vectorize(canyon_x)(Y[:, :, 0])[:, :, None]
    side = np.sign(X - xc)
    side[side == 0] = 1
    xr = np.abs(X - xc)                                   # distance from the atrium centre line
    # per wing: peak height and length vary; the right (mountain) wing is lower and longer
    # the sea wing rises to a prow at the front; the mountain wing is lower and longer
    peak = np.where(side > 0, 44.0 + 6.0 * np.clip(-Y / 60.0, 0, 1), 50.0 + 14.0 * np.clip(-Y / 55.0, 0, 1))
    W = np.where(side > 0, 92.0, 84.0) - 10.0 * (Y / 60.0) ** 2
    w0 = 14.0                                             # atrium half-width at the ground
    u = np.clip((xr - w0) / (W - w0), 0, 1)               # 0 at the atrium edge, 1 at the outer edge
    h = peak * (1 - u ** 1.6) ** 0.8                       # the wave's back: rising toward the atrium
    over = 12.0 * np.clip(Z / peak, 0, 1) ** 2.6           # the curl: the wall leans over the atrium at the top
    d_top = Z - h
    d_in = (w0 - over) - xr                               # inner face (negative inside the wing)
    d_out = xr - W
    # plan ends: wings taper in plan toward front and back, the left one longer toward the sea
    yl = np.where(side > 0, 50.0, 58.0) - 6.0 * u
    d_y = np.abs(Y - 2.0) - yl
    solid = A.smax(A.smax(A.smax(d_top, d_in, 2.0), d_out, 3.0), d_y, 3.0)
    solid = np.maximum(solid, -Z - 0.5)
    # flutes: shallow vertical ribs across the shell, every 3 m (the precast panel module)
    solid = solid + 0.22 * (1 - np.abs(np.cos(np.pi * Y / 3.0))) * np.clip(u * 4, 0, 1)
    # a continuous glazed slot (gallery clerestory) along each wing's back, 6 m above the ground
    slot = np.maximum(np.abs(Z - 7.0) - 1.4, np.abs(u - 0.55) - 0.25)
    solid = np.maximum(solid, -slot)
    # the interior: galleries carved out of the wings (so their openings onto the atrium, skylights and oculus are
    # real holes in the shell), see ROOMS_A
    rooms = None
    for (side, d0, d1, y0, y1, z0, z1) in ROOMS_A:
        xa = xc + side * d0
        xb = xc + side * d1
        cx, hx = (xa + xb) / 2, np.abs(xb - xa) / 2
        box = np.maximum(np.maximum(np.abs(X - cx) - hx, np.abs(Y - (y0 + y1) / 2) - (y1 - y0) / 2),
                         np.abs(Z - (z0 + z1) / 2) - (z1 - z0) / 2)
        rooms = box if rooms is None else np.minimum(rooms, box)
    # the contemplative room: a drum with an oculus (right wing, back)
    xr0 = xc + 30.0
    drum = np.maximum(np.hypot(X - xr0, Y - 40.0) - 6.5, np.abs(Z - 6.3) - 6.0)
    ocul = np.maximum(np.hypot(X - xr0, Y - 40.0) - 1.3, np.abs(Z - 40.0) - 28.0)
    rooms = np.minimum(np.minimum(rooms, drum), ocul)
    solid = np.maximum(solid, -rooms)
    ob = A.sdf_mesh("museumA_shell", coll, solid, org, step, M["white_panel"], smooth=True)
    A.box_uv(ob)
    inter = interior_A(M, coll)
    gl = A.MB("museumA_glass")
    fr = A.MB("museumA_frames")
    misc = A.MB("museumA_misc")
    for y, sg in ((FRONT_Y + 2.0, -1), (BACK_Y - 2.0, 1)):
        xc0 = canyon_x(y)

        def xl(z, xc0=xc0):
            return xc0 - (w0 - 12.0 * min(z / 58.0, 1) ** 2.6) + 0.6

        def xr_(z, xc0=xc0):
            return xc0 + (w0 - 12.0 * min(z / 46.0, 1) ** 2.6) - 0.6
        glass_end(gl, fr, M, y, xl, xr_, 0.0, 40.0, M["glass_atrium"], M["stainless"], normal_sign=sg)
    glass_roof(gl, fr, M, FRONT_Y + 2.0, BACK_Y - 2.0, lambda y: canyon_x(y) - 4.5, lambda y: canyon_x(y) + 4.5,
               lambda y: 39.5)
    # warm light behind the clerestory slots
    ys = np.linspace(-50, 54, 40)
    for sgn in (-1, 1):
        pts = []
        for y in ys:
            xc0 = canyon_x(y)
            Wl = (92.0 if sgn > 0 else 84.0) - 10.0 * (y / 60.0) ** 2
            pts.append([xc0 + sgn * (w0 + 0.55 * (Wl - w0) + 1.5), y])
        pts = np.array(pts)
        for i in range(len(pts) - 1):
            misc.ngon([np.r_[pts[i], 5.6], np.r_[pts[i + 1], 5.6], np.r_[pts[i + 1], 8.4], np.r_[pts[i], 8.4]], M["lamp_soft"])
    ys = np.linspace(FRONT_Y - 6, BACK_Y, 30)
    lft = np.array([[canyon_x(y) - 14.0, y, 0.02] for y in ys])
    rgt = np.array([[canyon_x(y) + 14.0, y, 0.02] for y in ys])
    for i in range(len(ys) - 1):
        misc.ngon([lft[i], rgt[i], rgt[i + 1], lft[i + 1]], M["limestone_tiles"])
    return [ob, gl.build(coll), fr.build(coll), misc.build(coll)] + inter


def interior_A(M, coll):
    """Concept A's interior: floors, luminous ceilings, the atrium's ramp and bridge, artworks from the Phase 2
    registry (placeholders), sculpture plinths (placeholders), benches and people."""
    import people3
    sys.path.insert(0, os.path.join(HERE, "..", "city2"))
    import mats2 as M2
    import museum as MU
    xc0 = canyon_x(0.0)
    it = A.MB("museumA_interior")
    lt = A.MB("museumA_lights")
    xcf = canyon_x

    def rect_at(side, d0, d1, y0, y1, z, mat, up=True):
        ys = np.linspace(y0, y1, 8)
        L_ = np.array([[xcf(y) + side * d0, y, z] for y in ys])
        R_ = np.array([[xcf(y) + side * d1, y, z] for y in ys])
        for i in range(len(ys) - 1):
            q = [L_[i], R_[i], R_[i + 1], L_[i + 1]]
            if (side > 0) != up:
                q = q[::-1]
            (lt if mat is M["lum_ceiling"] else it).ngon(q, mat)

    # floors and luminous ceilings
    rect_at(-1, 17.0, 45.0, -32.0, 30.0, 0.32, M["wood_floor"])
    rect_at(1, 17.0, 46.0, -28.0, 30.0, 0.32, M["wood_floor"])
    rect_at(-1, 17.0, 40.0, -36.0, 12.0, 12.02, M["limestone_tiles"])
    rect_at(1, 17.0, 38.0, -24.0, 44.0, 12.02, M["wood_floor"])
    rect_at(-1, 18.0, 44.0, -31.0, 29.0, 8.85, M["lum_ceiling"], up=False)
    rect_at(1, 18.0, 45.0, -27.0, 29.0, 8.85, M["lum_ceiling"], up=False)
    rect_at(1, 18.0, 37.0, -23.0, 43.0, 21.85, M["lum_ceiling"], up=False)
    for k in range(6):                                  # G2: luminous bands between the skylight slots
        y0 = -32.0 + 8.0 * k + 1.2
        rect_at(-1, 18.0, 39.0, y0 + 0.4, y0 + 6.0, 26.85, M["lum_ceiling"], up=False)
    # the atrium: travertine floor (already in misc), a reception block, benches
    it.box((xcf(-30.0) + 9.5, -30.0, 0.85), (1.2, 5.0, 1.1), M["travertine"])
    for y in (-10.0, 10.0, 30.0):
        it.box((xcf(y) - 8.5, y, 0.25), (1.0, 6.0, 0.45), M["travertine"])
    # the ramp: a white helical ribbon on the right of the atrium, from the floor to the G5 landing (z 12)
    cx, cy, r = xcf(28.0) + 6.5, 28.0, 5.2
    ts = np.linspace(-0.5 * np.pi, 1.5 * np.pi + 0.35, 90)
    zz = np.linspace(0.3, 12.0, len(ts))
    inner = np.array([[cx + (r - 1.3) * math.cos(t), cy + (r - 1.3) * math.sin(t), z] for t, z in zip(ts, zz)])
    outer = np.array([[cx + (r + 1.3) * math.cos(t), cy + (r + 1.3) * math.sin(t), z] for t, z in zip(ts, zz)])
    for i in range(len(ts) - 1):
        it.ngon([inner[i], outer[i], outer[i + 1], inner[i + 1]], M["white_shell"])
        it.ngon([inner[i + 1] - [0, 0, 0.5], outer[i + 1] - [0, 0, 0.5], outer[i] - [0, 0, 0.5], inner[i] - [0, 0, 0.5]], M["white_shell"])
        it.ngon([outer[i] - [0, 0, 0.5], outer[i + 1] - [0, 0, 0.5], outer[i + 1] + [0, 0, 1.1], outer[i] + [0, 0, 1.1]], M["glass_clear"])
        it.ngon([outer[i] - [0, 0, 0.5], outer[i + 1] - [0, 0, 0.5], outer[i + 1], outer[i]], M["white_shell"])
    it.tube(np.array([[cx, cy, 0.0], [cx, cy, 13.0]]), 0.5, M["white_shell"], sides=16)
    # the bridge: a slender arched deck at y = -20 between G2 and G5 (above the suns' lines of sight)
    yb = -20.0
    xs = np.linspace(xcf(yb) - 15.0, xcf(yb) + 15.0, 24)
    arch = 0.5 * np.cos((xs - xcf(yb)) / 15.0 * np.pi / 2)
    top = [np.array([x, yb + sgn * 1.6, 12.0 + a]) for x, a in zip(xs, arch) for sgn in (-1, 1)]
    for i in range(len(xs) - 1):
        a0, b0, a1, b1 = top[2 * i], top[2 * i + 1], top[2 * i + 2], top[2 * i + 3]
        it.ngon([a0, a1, b1, b0], M["travertine_pave"])
        it.ngon([b0 - [0, 0, 0.55], b1 - [0, 0, 0.55], a1 - [0, 0, 0.55], a0 - [0, 0, 0.55]], M["white_shell"])
        for p0, p1 in ((a0, a1), (b0, b1)):
            it.ngon([p0 - [0, 0, 0.55], p1 - [0, 0, 0.55], p1 + [0, 0, 1.1], p0 + [0, 0, 1.1]], M["glass_clear"])
    # sculpture plinths in G2 (placeholders: simple abstract forms, not artworks)
    for k, (dd, y) in enumerate(((26.0, -28.0), (32.0, -16.0), (24.0, -6.0), (30.0, 4.0))):
        x = xcf(y) - dd
        it.box((x, y, 12.6), (1.6, 1.6, 1.2), M["travertine"])
        if k % 2 == 0:
            it.tube(np.array([[x, y, 13.2], [x + 0.4, y + 0.3, 15.5], [x - 0.2, y + 0.1, 17.4]]), [0.45, 0.3, 0.12], M["bronze_light"], sides=10)
        else:
            it.box((x, y, 14.6), (0.9, 0.9, 2.8), M["concrete_board"], rot=0.6)
    # artworks: the Phase 2 registry (all placeholders), on the long walls of G1 and G3
    reg = MU.ensure_registry(os.path.join(os.path.dirname(MU.REGISTRY), "art"))
    art_dir = os.path.join(os.environ.get("P3_BUILD", "/tmp"), "art")
    if not os.path.isdir(art_dir) or len(os.listdir(art_dir)) < 12:
        MU.placeholder_images(art_dir)
    walls = {"WL1": (-1, 44.9, +1), "WR1": (1, 45.9, -1), "WL2": (-1, 17.1, -1), "WR2": (1, 17.1, +1)}
    ys_slots = {"WL1": [-24.0, -14.0, -4.0, 6.0, 16.0, 24.0], "WR1": [-20.0, -10.0, 0.0, 10.0, 18.0, 25.0],
                "WL2": [-26.0, -16.0, 12.0, 20.0, 26.0], "WR2": [-22.0, -14.0, 10.0, 18.0, 25.0]}
    frame = M["dark_metal"]
    arts = A.MB("museumA_frames")
    obs = []
    for e in reg["artworks"]:
        wid, si = e["placement"]["wall"], e["placement"]["slot"]
        if wid not in walls or si >= len(ys_slots[wid]):
            continue
        side, dd, face = walls[wid]
        y = ys_slots[wid][si]
        x = xcf(y) + side * dd
        wc, hc = [d / 100.0 * 3.4 for d in e["dimensions_cm"]]
        zc = 3.9
        img = os.path.join(art_dir, os.path.basename(e["image"]))
        m = M2.image_mat("p3_art_" + e["id"], img, rough=0.55, emission=0.15)
        V = np.array([(x + face * 0.06, y - wc / 2, zc - hc / 2), (x + face * 0.06, y + wc / 2, zc - hc / 2),
                      (x + face * 0.06, y + wc / 2, zc + hc / 2), (x + face * 0.06, y - wc / 2, zc + hc / 2)])
        if face < 0:
            V = V[[1, 0, 3, 2]]
        ob = G.fast_mesh("p3_art_" + e["id"], V, [[0, 1, 2, 3]], m, coll, uvs=np.array([(0, 0), (1, 0), (1, 1), (0, 1)], float))
        obs.append(ob)
        arts.box((x + face * 0.03, y, zc), (0.06, wc + 0.1, hc + 0.1), frame)
    # people in the atrium and galleries (stand-ins)
    prng = np.random.default_rng(41)
    spots = []
    for _ in range(14):
        y = prng.uniform(-44, 46)
        spots.append((xcf(y) + prng.uniform(-9, 9), y, 0.3, prng.uniform(0, 6.28), "walk" if prng.random() < 0.6 else "stand"))
    for _ in range(6):
        y = prng.uniform(-8, 28)
        spots.append((xcf(y) - prng.uniform(22, 40), y, 0.32, prng.uniform(0, 6.28), "stand"))
    for _ in range(4):
        y = prng.uniform(-32, 8)
        spots.append((xcf(y) - prng.uniform(20, 36), y, 12.02, prng.uniform(0, 6.28), "stand"))
    obs.append(people3.crowd("museumA_people_STANDIN", coll, spots, seed=8))
    return obs + [it.build(coll), lt.build(coll), arts.build(coll)]


# ------------------------------------------------------------------------------------------------ concept C

def concept_C(M, coll):
    """Floating shell: a thin white shell roof over stone gallery pavilions, highest over the glass atrium."""
    # the shell in polar form around the plan centre: rho = r / R(theta) in [0, 1] (a smooth scalloped outline)
    nth, nr = 240, 48
    th = np.linspace(0, 2 * np.pi, nth, endpoint=False)
    Rth = 1.0 + 0.055 * np.cos(7 * th + 0.4)
    rho = np.linspace(0.0, 1.0, nr) ** 0.8
    TH, RHO = np.meshgrid(th, rho, indexing="ij")
    Xg = 108.0 * RHO * Rth[:, None] * np.cos(TH)
    Yg = 2.0 + 66.0 * RHO * Rth[:, None] * np.sin(TH)
    xc = np.vectorize(canyon_x)(Yg)
    dx = Xg - xc
    edge_lift = 7.0 * np.clip((RHO - 0.72) / 0.28, 0, 1) ** 2          # the rim lifts: deep cantilevers
    zt = 23.0 + 21.0 * np.exp(-(dx / 24.0) ** 2) * np.exp(-((Yg - 2) / 90.0) ** 2) + edge_lift \
        + 1.6 * np.sin(Xg / 19.0) * np.cos(Yg / 23.0)
    thick = 0.35 + 1.5 * np.clip(1 - RHO, 0, 1) ** 1.5
    vt = np.stack([Xg, Yg, zt], -1).reshape(-1, 3)
    vb = np.stack([Xg, Yg, zt - thick], -1).reshape(-1, 3)
    nvt = len(vt)
    idx = np.arange(nth * nr).reshape(nth, nr)
    faces_t, faces_b, rim = [], [], []
    for i in range(nth):
        i2 = (i + 1) % nth
        for j in range(nr - 1):
            q = [idx[i, j], idx[i2, j], idx[i2, j + 1], idx[i, j + 1]]
            faces_t.append(q)
            faces_b.append([x + nvt for x in q[::-1]])
        a_, b_ = idx[i, nr - 1], idx[i2, nr - 1]
        rim.append([a_, b_, b_ + nvt, a_ + nvt])
    mb = A.MB("museumC_shell")
    mb.add(np.vstack([vt, vb]), faces_t + faces_b + rim, M["white_shell"], smooth=True)
    xs = np.linspace(-110, 110, 221)
    ys = np.linspace(-66, 70, 137)
    from scipy.interpolate import griddata
    pts2 = np.c_[Xg.ravel(), Yg.ravel()]
    XX, YY = np.meshgrid(xs, ys, indexing="ij")
    zt_g = griddata(pts2, zt.ravel(), (XX, YY), method="linear")
    th_g = griddata(pts2, thick.ravel(), (XX, YY), method="linear")
    inside = ~np.isnan(zt_g)
    zt, thick, Xg, nu = np.nan_to_num(zt_g, nan=0.0), np.nan_to_num(th_g, nan=0.0), XX, len(xs)
    # underside ribs: arcs every 8 m across the shell
    ribs = A.MB("museumC_ribs")
    for y in np.arange(-56, 60, 8.0):
        j = np.argmin(np.abs(ys - y))
        pts = [[Xg[i, j], ys[j], zt[i, j] - thick[i, j] - 0.4] for i in range(nu) if inside[i, j]]
        if len(pts) > 4:
            ribs.sweep(np.array(pts), np.array([[-0.18, 0], [0.18, 0], [0.12, 0.6], [-0.12, 0.6]])[:, [0, 1]] * [1, -1],
                       M["white_shell"], smooth=False)
    # gallery pavilions (travertine), leaving the atrium zone (|dx| < 18) glazed
    pav = A.MB("museumC_pavilions")
    rng = np.random.default_rng(3)
    for (x0, x1, y0, y1, h) in [(-96, -60, -48, -6, 16), (-92, -52, 4, 50, 19), (-50, -24, -52, -18, 12), (-48, -24, -6, 56, 21),
                                (20, 52, -50, -8, 14), (24, 60, 2, 54, 18), (62, 96, -40, 0, 12), (64, 98, 8, 46, 15)]:
        cx = canyon_x((y0 + y1) / 2)
        pav.prism(A.rrect(x1 - x0, y1 - y0, 3.0, 4) + [(x0 + x1) / 2 + (cx if abs(x0) < 60 else 0), (y0 + y1) / 2], 0.0, h,
                  M["travertine"])
    gl = A.MB("museumC_glass")
    fr = A.MB("museumC_frames")
    # glass enclosure under the shell: the atrium ends and a continuous glazed perimeter at the pavilions' line
    for y, sg in ((FRONT_Y + 2.0, -1), (BACK_Y - 2.0, 1)):
        xc0 = canyon_x(y)
        j = np.argmin(np.abs(ys - y))

        def zt_at(x, j=j):
            i = int(np.clip(np.searchsorted(xs, x), 0, nu - 1))
            return zt[i, j] - thick[i, j] - 0.8
        glass_end(gl, fr, M, y, lambda z, xc0=xc0: xc0 - 18.0, lambda z, xc0=xc0: xc0 + 18.0, 0.0,
                  min(zt_at(xc0 - 18), zt_at(xc0 + 18)), M["glass_atrium"], M["white_metal"], normal_sign=sg)
    # columns: a few tapered white columns where the shell spans furthest
    col = A.MB("museumC_columns")
    for (x, y) in [(-22, -40), (8, -40), (-22, 44), (8, 44), (-70, 0), (60, -4)]:
        i = np.argmin(np.abs(xs - x))
        j = np.argmin(np.abs(ys - y))
        top = zt[i, j] - thick[i, j]
        col.loft([np.c_[A.superellipse(1.6, 1.6, 2.0, 16) + [x, y], np.zeros(16)],
                  np.c_[A.superellipse(0.9, 0.9, 2.0, 16) + [x, y], np.full(16, top)]], M["white_shell"])
    ysx = np.linspace(FRONT_Y - 6, BACK_Y, 30)
    misc = A.MB("museumC_misc")
    lft = np.array([[canyon_x(y) - 18.0, y, 0.02] for y in ysx])
    rgt = np.array([[canyon_x(y) + 18.0, y, 0.02] for y in ysx])
    for i in range(len(ysx) - 1):
        misc.ngon([lft[i], rgt[i], rgt[i + 1], lft[i + 1]], M["travertine_pave"])
    return [mb.build(coll), ribs.build(coll), pav.build(coll), gl.build(coll), fr.build(coll), col.build(coll), misc.build(coll)]


def build(concept, M, coll_name="museum3"):
    coll = G.collection(coll_name)
    fn = dict(A=concept_A, B=concept_B, C=concept_C)[concept]
    obs = [o for o in fn(M, coll) if o is not None]
    e = A.place(obs, f"museum3_{concept}_grp", coll, CENTER_A, 0.0, 0.0, 0.0)
    return e, obs
