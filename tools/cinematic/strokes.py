"""
Hand-drawn stroke generation for the drawing shots (pure numpy, no Blender).

    python strokes.py            # writes $PX_CINE_TMP/strokes/{plan,sketch,plan_under,sketch_under}.json

A stroke is an ideal path (polyline in millimetres on the sheet) turned into what a hand makes of it:

- overshoot: straight lines run 0.4-3 mm past their end points (architectural crossing corners),
- wobble: a low-frequency bow plus 1/f lateral drift and a fine physiological tremor (8-12 Hz),
- pressure: a landing accent, small variation along the line, and a lift taper at the end,
- timing: a minimum-jerk speed profile blended with constant speed, so long lines cruise and short flicks
  accelerate and decelerate; the pencil is lifted between strokes (handled by the renderer).

Every sample carries (x, y, t, p). The same samples drive the graphite reveal maps (raster.py), the pencil
animation (render_paper.py) and the soundtrack (sound.py), so line, pencil and sound are in exact sync.

Drawings:
    PLAN   the T08 floor plate at 1:500 (grid, slab edge, glass line, columns, core walls) — shots A, B1, B2
    SKETCH the perspective of T08 through camera C, from tower_lines.json — shot B3 and sequence C
    UNDER  faint underlays on the sheet beneath the tracing paper (an earlier plan study / an earlier sketch)

Stroke order follows an architect's habit: grid and construction lines first, then outlines, then the
inner walls; for the perspective: horizon, shore, axis and guides, context, silhouette, corners, floor
lines from the bottom up, and the water last.
"""
from __future__ import annotations

import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cine_common as cc  # noqa: E402

DS = 0.04  # sample spacing along a stroke (mm)


# ----------------------------------------------------------------------------- noise


def fbm1d(n, rng, wavelength_samples, octaves=3):
    """Smooth 1/f-ish noise of length n (values roughly in -1..1)."""
    out = np.zeros(n)
    amp = 1.0
    wl = max(2.0, wavelength_samples)
    total = 0.0
    for _ in range(octaves):
        k = int(n / wl) + 3
        knots = rng.normal(0, 1, k)
        x = np.arange(n) / wl
        i = np.floor(x).astype(int)
        f = x - i
        f = f * f * (3 - 2 * f)
        out += amp * (knots[i] * (1 - f) + knots[i + 1] * f)
        total += amp
        amp *= 0.5
        wl /= 2.2
        if wl < 2:
            break
    return out / total


# ----------------------------------------------------------------------------- the hand


class Style:
    def __init__(self, pressure=0.6, width=0.30, speed=80.0, over=(0.8, 1.2), wobble=0.06, bow=0.003,
                 tremor=0.006, taper_end=1.2, accent=0.12, minjerk=0.5, dark=1.0):
        self.pressure = pressure  # 0..1 mean pressure
        self.width = width  # mm at full pressure
        self.speed = speed  # mean speed (mm/s)
        self.over = over  # overshoot at start, end (mm); None for curves that stop on a point
        self.wobble = wobble  # lateral drift amplitude (mm)
        self.bow = bow  # bow sagitta as a fraction of the length
        self.tremor = tremor  # tremor amplitude (mm)
        self.taper_end = taper_end  # length of the lift taper (mm)
        self.accent = accent  # landing accent (extra pressure at the start)
        self.minjerk = minjerk  # 0 = constant speed, 1 = pure minimum-jerk
        self.dark = dark  # graphite grade factor (2H light .. 2B dark)


def _resample(path, ds):
    p = np.asarray(path, dtype=float)
    seg = np.linalg.norm(np.diff(p, axis=0), axis=1)
    keep = np.r_[True, seg > 1e-9]
    p = p[keep]
    seg = np.linalg.norm(np.diff(p, axis=0), axis=1)
    s = np.r_[0, np.cumsum(seg)]
    n = max(2, int(math.ceil(s[-1] / ds)) + 1)
    t = np.linspace(0, s[-1], n)
    return np.c_[np.interp(t, s, p[:, 0]), np.interp(t, s, p[:, 1])], s[-1]


def hand_stroke(path, t0, style: Style, rng, kind="line", phase=None):
    """Turn an ideal polyline (mm) into a timed, pressured, wobbly stroke starting at time t0."""
    p = np.asarray(path, dtype=float)
    if style.over is not None and len(p) >= 2:
        o0 = style.over[0] * rng.uniform(0.6, 1.3)
        o1 = style.over[1] * rng.uniform(0.6, 1.4)
        d0 = p[0] - p[1]
        d0 /= np.linalg.norm(d0) + 1e-12
        d1 = p[-1] - p[-2]
        d1 /= np.linalg.norm(d1) + 1e-12
        p = np.vstack([p[0] + d0 * o0, p, p[-1] + d1 * o1])
    q, L = _resample(p, DS)
    n = len(q)
    # tangent / normal
    tg = np.gradient(q, axis=0)
    tg /= np.linalg.norm(tg, axis=1, keepdims=True) + 1e-12
    nm = np.c_[-tg[:, 1], tg[:, 0]]
    s = np.linspace(0, 1, n)
    lateral = style.wobble * fbm1d(n, rng, 35.0 / DS, 3)  # drift with ~35 mm wavelength
    lateral += style.bow * L * rng.choice([-1, 1]) * 4 * s * (1 - s)
    lateral += 0.25 * style.wobble * fbm1d(n, rng, 4.0 / DS, 2)
    # tremor: ~10 Hz at the stroke's speed -> wavelength speed/10 mm
    lateral += style.tremor * fbm1d(n, rng, max(0.3, style.speed / 10.0) / DS, 2)
    q = q + nm * lateral[:, None]
    # pressure
    pr = style.pressure * (1 + 0.10 * fbm1d(n, rng, 12.0 / DS, 2))
    acc_len = 0.5 / max(L, 0.5)
    pr *= 1 + style.accent * np.exp(-s / max(acc_len, 1e-3))
    land = np.clip(s / (0.25 / max(L, 0.25)), 0, 1) ** 0.5
    tap = np.clip((1 - s) / (style.taper_end / max(L, style.taper_end)), 0, 1)
    pr *= land * (0.25 + 0.75 * tap ** 0.8)
    # timing
    T = max(0.05, L / style.speed)
    tau = np.linspace(0, 1, 400)
    mj = tau ** 3 * (10 - 15 * tau + 6 * tau ** 2)
    prog = style.minjerk * mj + (1 - style.minjerk) * tau
    t = t0 + np.interp(s, prog, tau) * T
    return dict(kind=kind, phase=phase, pts=q, t=t, p=np.clip(pr, 0, 1.2), width=style.width, dark=style.dark,
                t0=float(t[0]), t1=float(t[-1]), length=float(L))


def rounded_rect(cx, cy, w, h, r, n_arc=10, start="bl"):
    """Closed rounded rectangle polyline starting at the bottom edge, counter-clockwise."""
    pts = []
    corners = [(cx + w / 2 - r, cy - h / 2 + r, -90), (cx + w / 2 - r, cy + h / 2 - r, 0), (cx - w / 2 + r, cy + h / 2 - r, 90), (cx - w / 2 + r, cy - h / 2 + r, 180)]
    for (ox, oy, a0) in corners:
        for k in range(n_arc + 1):
            a = math.radians(a0 + 90 * k / n_arc)
            pts.append((ox + r * math.cos(a), oy + r * math.sin(a)))
    return np.array(pts)


def circle(cx, cy, r, a0=90, sweep=380, n=48):
    a = np.radians(a0 + np.linspace(0, sweep, n))
    return np.c_[cx + r * np.cos(a), cy + r * np.sin(a)]


# ----------------------------------------------------------------------------- PLAN (T08 floor plate, 1:500)


S500 = 2.0  # mm per metre at 1:500


def plan_drawing():
    """All plan strokes with phases A, PRE_B1, B1, B2 and times local to the shot that draws them."""
    rng = np.random.default_rng(500)
    strokes = []
    grid = Style(pressure=0.42, width=0.22, speed=60, over=(2.5, 3.0), wobble=0.05, dark=0.8, minjerk=0.35)
    gx = [-17 * S500, 0.0, 17 * S500]
    gy = [-8 * S500, 8 * S500]
    # --- shot A: the first two lines, drawn slowly (the first line of the project)
    first = Style(pressure=0.7, width=0.34, speed=13.0, over=(0.0, 0.0), wobble=0.03, bow=0.0015, tremor=0.008,
                  taper_end=2.0, accent=0.25, minjerk=0.6, dark=0.95)
    strokes.append(hand_stroke([(-22.0, gy[1]), (4.5, gy[1])], 0.55, first, rng, "grid", "A"))
    cross = Style(pressure=0.75, width=0.34, speed=11.5, over=(0.0, 0.0), wobble=0.03, bow=0.002, tremor=0.008,
                  taper_end=1.5, accent=0.3, minjerk=0.6, dark=1.0)
    strokes.append(hand_stroke([(gx[1], gy[1] + 8.0), (gx[1], gy[1] - 8.0)], 2.95, cross, rng, "grid", "A"))
    # --- pre-existing at B1: the rest of the grid (continuing the two first lines), bubbles, slab edge,
    #     glass line, columns and the core outline
    t = 0.0
    for x in gx:
        if x == gx[1]:  # continues shot A's vertical line above and below it
            segs = [[(x, 42.0), (x, gy[1] + 7.4)], [(x, gy[1] - 7.4), (x, -40.0)]]
        else:
            segs = [[(x, 42.0), (x, -40.0)]]
        for sg in segs:
            strokes.append(hand_stroke(sg, t, grid, rng, "grid", "PRE")); t += 1.0
    for y in gy:
        if y == gy[1]:  # continues shot A's first line to both sides
            segs = [[(-66.0, y), (-21.0, y)], [(4.0, y), (64.0, y)]]
        else:
            segs = [[(-66.0, y), (64.0, y)]]
        for sg in segs:
            strokes.append(hand_stroke(sg, t, grid, rng, "grid", "PRE")); t += 1.0
    bub = Style(pressure=0.4, width=0.2, speed=40, over=None, wobble=0.03, dark=0.8)
    for x in gx:
        strokes.append(hand_stroke(circle(x, 46.5, 4.0, -90, 375), t, bub, rng, "bubble", "PRE")); t += 0.6
    for y in gy:
        strokes.append(hand_stroke(circle(-70.5, y, 4.0, 0, 375), t, bub, rng, "bubble", "PRE")); t += 0.6
    slab = Style(pressure=0.75, width=0.3, speed=55, over=(0.3, 0.6), wobble=0.04, dark=1.0, minjerk=0.4)
    rr = rounded_rect(0, 0, 44 * S500, 26 * S500, 6 * S500, n_arc=12)
    q = len(rr) // 4
    for k in range(4):
        seg = np.vstack([rr[k * q:(k + 1) * q + 1], rr[((k + 1) * q + 1) % len(rr)][None]])
        strokes.append(hand_stroke(seg, t, slab, rng, "slab", "PRE")); t += 0.8
    glass = Style(pressure=0.5, width=0.22, speed=55, over=(0.2, 0.4), wobble=0.04, dark=0.9)
    rr2 = rounded_rect(0, 0, 44 * S500 - 5.2, 26 * S500 - 5.2, 6 * S500 - 2.6, n_arc=12)
    for k in range(4):
        seg = np.vstack([rr2[k * q:(k + 1) * q + 1], rr2[((k + 1) * q + 1) % len(rr2)][None]])
        strokes.append(hand_stroke(seg, t, glass, rng, "glass", "PRE")); t += 0.7
    col = Style(pressure=0.9, width=0.3, speed=40, over=(0.05, 0.05), wobble=0.01, dark=1.1, taper_end=0.3)
    for x in gx:
        for y in gy:
            for k in range(5):  # filled column: a few short hatch strokes
                yy = y - 0.6 + k * 0.3
                strokes.append(hand_stroke([(x - 0.65, yy), (x + 0.65, yy + 0.05)], t, col, rng, "column", "PRE")); t += 0.12
    cw, ch = 16 * S500, 10 * S500
    x0, x1, y0, y1 = -cw / 2, cw / 2, -ch / 2, ch / 2
    wall = Style(pressure=0.85, width=0.3, speed=70, over=(1.0, 1.6), wobble=0.04, bow=0.002, dark=1.05, minjerk=0.55)
    for path in ([(x0, y1), (x1, y1)], [(x1, y1), (x1, y0)], [(x1, y0), (x0, y0)], [(x0, y0), (x0, y1)]):
        strokes.append(hand_stroke(path, t, wall, rng, "wall", "PRE")); t += 0.8
    # --- B1: the lift bank in the core: three shaft walls, the lobby wall, and the lift crosses (accelerated)
    part = Style(pressure=0.8, width=0.28, speed=72, over=(0.7, 1.1), wobble=0.03, bow=0.002, dark=1.0, minjerk=0.6)
    xcross = Style(pressure=0.55, width=0.22, speed=75, over=(0.2, 0.3), wobble=0.03, dark=0.9, minjerk=0.65)
    ys, yb = y1, 3.0
    tb = 0.10
    seq = [([(-9.0, ys), (-9.0, yb)], part), ([(-4.0, ys), (-4.0, yb)], part), ([(1.0, ys), (1.0, yb)], part),
           ([(x0, yb), (1.0, yb)], part),
           ([(x0 + 0.5, ys - 0.5), (-9.5, yb + 0.5)], xcross), ([(x0 + 0.5, yb + 0.5), (-9.5, ys - 0.5)], xcross),
           ([(-8.5, ys - 0.5), (-4.5, yb + 0.5)], xcross), ([(-8.5, yb + 0.5), (-4.5, ys - 0.5)], xcross)]
    for path, stl in seq:
        s_ = hand_stroke(path, tb, stl, rng, "wall", "B1")
        strokes.append(s_)
        tb = s_["t1"] + 0.09
    # --- B2: inner wall lines at the core's top-left corner (0.6 mm = 0.3 m wall), crossing with overshoots
    w = 0.3 * S500
    inner = Style(pressure=0.8, width=0.28, speed=22, over=(1.6, 0.4), wobble=0.025, bow=0.001, dark=1.0, minjerk=0.6)
    strokes.append(hand_stroke([(x0 + w, y1 - w), (x0 + 9.0, y1 - w)], 0.28, inner, rng, "wall", "B2"))
    strokes.append(hand_stroke([(x0 + w, y1 - w), (x0 + w, y1 - 7.0)], 1.10, inner, rng, "wall", "B2"))
    # inner walls of the other sides (pre-existing in later shots only; not visible)
    return strokes


# ----------------------------------------------------------------------------- SKETCH (perspective of T08)


def sketch_drawing():
    d = cc.load_json(cc.p("lines", "tower_lines.json"))
    Wmm, Hmm = cc.SKETCH_MM
    rng = np.random.default_rng(808)

    def mm(pts):
        a = np.asarray(pts, dtype=float)
        return np.c_[a[:, 0] * Wmm, a[:, 1] * Hmm]

    lines = d["lines"]
    st = {
        "horizon": Style(pressure=0.3, width=0.2, speed=150, over=(0, 0), wobble=0.09, bow=0.002, dark=0.7, minjerk=0.3),
        "shore": Style(pressure=0.42, width=0.22, speed=130, over=(0, 0), wobble=0.08, dark=0.8, minjerk=0.3),
        "axis": Style(pressure=0.25, width=0.18, speed=110, over=(2.0, 3.0), wobble=0.05, dark=0.7),
        "guide": Style(pressure=0.25, width=0.18, speed=110, over=(1.5, 2.5), wobble=0.05, dark=0.7),
        "context": Style(pressure=0.34, width=0.2, speed=70, over=(0.4, 0.8), wobble=0.06, dark=0.75),
        "lowrise": Style(pressure=0.3, width=0.2, speed=60, over=(0.2, 0.4), wobble=0.04, dark=0.75, minjerk=0.2),
        "sil": Style(pressure=0.78, width=0.3, speed=55, over=(0.5, 1.2), wobble=0.05, bow=0.0015, dark=1.05),
        "base": Style(pressure=0.8, width=0.3, speed=60, over=(1.5, 2.5), wobble=0.04, dark=1.05),
        "corner": Style(pressure=0.55, width=0.25, speed=60, over=(0.4, 0.8), wobble=0.04, dark=0.95),
        "plate": Style(pressure=0.5, width=0.22, speed=95, over=(0.35, 0.9), wobble=0.03, bow=0.004, dark=0.9,
                       taper_end=1.6, accent=0.18, minjerk=0.7),
        "crown": Style(pressure=0.7, width=0.27, speed=70, over=(0.4, 1.0), wobble=0.03, dark=1.05, minjerk=0.7),
        "water": Style(pressure=0.36, width=0.2, speed=120, over=(0, 0), wobble=0.03, dark=0.8, taper_end=3.0, minjerk=0.6),
    }
    out = []
    t = 0.0
    gap = 0.35

    def emit(path, style, kind, phase, split=None):
        nonlocal t
        P = mm(path)
        if split and len(P) > 4:
            # long outlines are drawn in overlapping pieces, as a hand does
            n = len(P)
            cuts = np.linspace(0, n - 1, split + 1).astype(int)
            for a, b in zip(cuts[:-1], cuts[1:]):
                a2 = max(0, a - 2)
                s = hand_stroke(P[a2:b + 1], t, style, rng, kind, phase)
                out.append(s)
                t = s["t1"] + gap * 0.6
        else:
            s = hand_stroke(P, t, style, rng, kind, phase)
            out.append(s)
            t = s["t1"] + gap

    by = lambda c: sorted([l for l in lines if l["cls"] == c], key=lambda l: l["order"])  # noqa: E731
    for l in by("horizon"):
        emit(l["pts"], st["horizon"], "horizon", "PRE")
    for l in by("shore"):
        emit(l["pts"], st["shore"], "shore", "PRE")
    for l in by("axis"):
        emit(l["pts"], st["axis"], "axis", "PRE")
    for l in by("guide"):
        emit(l["pts"], st["guide"], "guide", "PRE")
    for l in by("context"):
        emit(l["pts"], st["context"], "context", "PRE")
    for l in by("lowrise"):
        emit(l["pts"], st["lowrise"], "lowrise", "PRE")
    for c in ("sil_left", "sil_right"):
        for l in by(c):
            emit(l["pts"], st["sil"], "sil", "PRE", split=3)
    for l in by("base"):
        emit(l["pts"], st["base"], "base", "PRE")
    for l in by("corner"):
        emit(l["pts"], st["corner"], "corner", "PRE", split=2)
    plates = by("plate")
    # floor lines bottom-up; the last plate levels are drawn on camera in B3
    zs = sorted({round(l["z"], 2) for l in plates})
    b3_levels = set(zs[-6:-1])  # the very top plate (open crown) was drawn with the silhouette
    # B3-local timing: the plate flicks start at 0.15 s and come every ~0.25 s
    tb = 0.15
    for z in zs:
        group = sorted([l for l in plates if round(l["z"], 2) == z], key=lambda l: -np.mean(np.asarray(l["pts"])[:, 0]))
        group = sorted(group, key=lambda l: np.asarray(l["pts"])[:, 0].min())
        for l in group:
            pts = np.asarray(l["pts"])
            if pts[0, 0] > pts[-1, 0]:
                pts = pts[::-1]  # left to right
            style = st["crown"] if z > 188 else st["plate"]
            if z in b3_levels:
                s = hand_stroke(mm(pts), tb, style, rng, "plate", "B3")
                out.append(s)
                tb = s["t1"] + 0.07
            else:
                emit(pts, style, "plate", "PRE")
    for l in by("water"):
        emit(l["pts"], st["water"], "water", "POST")
    return out


# ----------------------------------------------------------------------------- UNDERLAYS


def plan_underlay():
    """An earlier, looser study of the plan on the sheet below (offset and rotated): only shows through."""
    rng = np.random.default_rng(77)
    out = []
    loose = Style(pressure=0.6, width=0.35, speed=60, over=(2.0, 3.0), wobble=0.25, bow=0.006, dark=1.0)
    rot = math.radians(3.5)
    R = np.array([[math.cos(rot), -math.sin(rot)], [math.sin(rot), math.cos(rot)]])
    off = np.array([7.0, -5.0])

    def tf(p):
        return np.asarray(p) @ R.T + off

    rr = rounded_rect(0, 0, 92, 50, 16, n_arc=10)
    out.append(hand_stroke(tf(rr), 0, loose, rng, "under"))
    out.append(hand_stroke(tf(rounded_rect(0, 0, 30, 18, 3, n_arc=6)), 0, loose, rng, "under"))
    for x in (-36, -12, 12, 36):
        out.append(hand_stroke(tf([(x, 60), (x, -60)]), 0, loose, rng, "under"))
    for y in (-30, 30):
        out.append(hand_stroke(tf([(-90, y), (90, y)]), 0, loose, rng, "under"))
    # hatched zone
    for k in range(14):
        x = -40 + k * 1.6
        out.append(hand_stroke(tf([(x, 8), (x + 6, 20)]), 0, Style(pressure=0.45, width=0.3, speed=80, over=(0, 0), wobble=0.05), rng, "under"))
    # site context: a street edge and a few blocks
    for path in ([(-120, -48), (120, -55)], [(-120, -52), (120, -59)], [(60, 40), (110, 38), (112, 70)], [(-110, 45), (-60, 46), (-58, 80)]):
        out.append(hand_stroke(tf(path), 0, loose, rng, "under"))
    return out


def sketch_underlay():
    """An earlier massing study of the tower beneath the sketch: a few loose verticals and a ground line."""
    d = cc.load_json(cc.p("lines", "tower_lines.json"))
    hb = d["meta"]["hero_bbox"]
    Wmm, Hmm = cc.SKETCH_MM
    rng = np.random.default_rng(91)
    loose = Style(pressure=0.65, width=0.4, speed=60, over=(3.0, 4.0), wobble=0.3, bow=0.008, dark=1.0)
    u0, u1, v0, v1 = hb["u0"] * Wmm, hb["u1"] * Wmm, hb["v0"] * Hmm, hb["v1"] * Hmm
    out = []
    for dx in (-6.0, -4.0, 2.0, 4.5):
        x = (u0 if dx < 0 else u1) + dx * 0.7 + 3.0
        out.append(hand_stroke([(x, v0 - 3), (x + 1.2, v1 - 8)], 0, loose, rng, "under"))
    out.append(hand_stroke([(20, v0 - 1.5), (180, v0 - 2.5)], 0, loose, rng, "under"))
    for k in range(8):
        y = v0 + (v1 - v0) * (0.15 + 0.1 * k)
        out.append(hand_stroke([(u0 - 1, y), (u1 + 5, y + 1.5)], 0, Style(pressure=0.5, width=0.35, speed=90, over=(1, 1), wobble=0.1), rng, "under"))
    return out


# ----------------------------------------------------------------------------- export


def pack(strokes):
    out = []
    for s in strokes:
        k = max(1, int(round(0.12 / DS)))  # store every ~0.12 mm (raster re-densifies)
        idx = np.r_[np.arange(0, len(s["pts"]) - 1, k), len(s["pts"]) - 1]
        out.append(dict(kind=s["kind"], phase=s["phase"], width=s["width"], dark=s["dark"], t0=s["t0"], t1=s["t1"],
                        length=s["length"], x=np.round(s["pts"][idx, 0], 4).tolist(), y=np.round(s["pts"][idx, 1], 4).tolist(),
                        t=np.round(s["t"][idx], 5).tolist(), p=np.round(s["p"][idx], 4).tolist()))
    return out


def main():
    plan = plan_drawing()
    sk = sketch_drawing()
    cc.save_json(cc.p("strokes", "plan.json"), pack(plan))
    cc.save_json(cc.p("strokes", "sketch.json"), pack(sk))
    cc.save_json(cc.p("strokes", "plan_under.json"), pack(plan_underlay()))
    cc.save_json(cc.p("strokes", "sketch_under.json"), pack(sketch_underlay()))
    for name, ss in (("plan", plan), ("sketch", sk)):
        ph = {}
        for s in ss:
            ph.setdefault(s["phase"], []).append(s)
        print(name, {k: (len(v), round(min(x["t0"] for x in v), 2), round(max(x["t1"] for x in v), 2)) for k, v in ph.items()})


if __name__ == "__main__":
    main()
