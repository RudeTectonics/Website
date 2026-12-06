"""
PARALLAX - the architect's drawing, generated from the master scene (not from an image generator).

Every architectural line is a real edge of the master geometry projected through the entrance camera
(tools/master/entrance_camera.json) and kept only where the Cycles position pass proves it visible, so the drawing
is geometrically identical to the interactive opening view: same horizon, same vanishing points, same proportions.
On top of that structure the generator adds what a draughtsman adds by hand: regulating lines to the real vanishing
point, the horizon, foliage drawn from the trees' true silhouettes, hatching driven by the light study, and
handwritten notes that state facts of the design.

    python3 drawing.py build SET_DIR            -> SET_DIR/drawing/strokes.json, paper.png
    python3 drawing.py frame SET_DIR t OUT.png [--size 1280 720] [--layers ...]

Requires numpy, Pillow, scipy, contourpy. Fonts (OFL) are read from $PX_FONTS: ArchitectsDaughter-Regular.ttf.
"""
from __future__ import annotations

import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
REF_W, REF_H = 1920, 1080
FONTS = os.environ.get("PX_FONTS", "")
RNG = np.random.default_rng(1951)


# ---------------------------------------------------------------------------------------------- camera
class Camera:
    def __init__(self):
        c = json.load(open(os.path.join(HERE, "entrance_camera.json")))
        self.C = np.array(c["position_blender"], float)
        h = math.radians(c["heading_deg"])
        self.F = np.array([math.sin(h), math.cos(h), 0.0])
        self.R = np.array([math.cos(h), -math.sin(h), 0.0])
        self.U = np.array([0.0, 0.0, 1.0])
        self.t = c["sensorWidth_mm"] / 2 / c["focalLength_mm"]  # tan(hfov/2)
        self.shift = c["shiftY"]
        self.W, self.H = REF_W, REF_H

    def project(self, P):
        """P: (...,3) world -> (...,2) pixels (top-left origin, REF size), depth along forward, distance."""
        d = P - self.C
        xc, yc, zc = d @ self.R, d @ self.U, d @ self.F
        zc_safe = np.where(zc > 1e-6, zc, 1e-6)
        nx = (xc / zc_safe) / self.t
        ny = (yc / zc_safe) / self.t * self.W / self.H - 2 * self.shift * self.W / self.H
        px = (nx + 1) / 2 * self.W
        py = (1 - ny) / 2 * self.H
        return np.stack([px, py], -1), zc, np.linalg.norm(d, axis=-1)

    def vp(self, direction):
        p, z, _ = self.project(self.C + np.array(direction, float) * 1e7)
        return p


# ---------------------------------------------------------------------------------------------- strokes
def stroke(points, width, inten, layer, group, order=0.0, wobble=0.6, overshoot=0.0):
    pts = np.asarray(points, float)
    if overshoot > 0 and len(pts) >= 2:
        a, b = pts[0], pts[-1]
        d = b - a
        n = np.linalg.norm(d)
        if n > 1:
            u = d / n
            pts = np.vstack([a - u * overshoot * RNG.uniform(0.4, 1.0), pts[1:-1], b + u * overshoot * RNG.uniform(0.4, 1.0)]) if len(pts) > 2 else np.vstack([a - u * overshoot * RNG.uniform(0.4, 1.0), b + u * overshoot * RNG.uniform(0.4, 1.0)])
    if wobble > 0 and len(pts) >= 2:
        pts = resample(pts, 6.0)
        if len(pts) > 2:
            seg = np.diff(pts, axis=0)
            nrm = np.stack([-seg[:, 1], seg[:, 0]], -1)
            nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-6)
            nrm = np.vstack([nrm, nrm[-1:]])
            k = len(pts)
            phase = RNG.uniform(0, 6.28)
            freq = RNG.uniform(0.02, 0.06)
            s = np.arange(k) * 6.0
            off = wobble * (np.sin(s * freq + phase) * 0.7 + RNG.normal(0, 0.18, k))
            off[0] = off[-1] = 0
            pts = pts + nrm * off[:, None]
    return dict(p=np.round(pts, 2).tolist(), w=float(width), i=float(inten), layer=layer, group=group, order=float(order))


def resample(pts, step):
    pts = np.asarray(pts, float)
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    L = np.concatenate([[0], np.cumsum(seg)])
    if L[-1] < step:
        return pts
    s = np.linspace(0, L[-1], max(2, int(L[-1] / step) + 1))
    return np.stack([np.interp(s, L, pts[:, 0]), np.interp(s, L, pts[:, 1])], -1)


def length(pts):
    pts = np.asarray(pts, float)
    return float(np.linalg.norm(np.diff(pts, axis=0), axis=1).sum()) if len(pts) > 1 else 0.0


# ---------------------------------------------------------------------------------------------- visibility
def visible_runs(cam, Dpad, a, b, W, H, step=1.5, tol_rel=0.012, tol_abs=0.06, lift=None):
    """Pixel runs of the world segment a-b that the Cycles position pass proves visible.
    lift: small world offset toward the camera for lines lying ON a surface (joints), so they test as visible."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    za, zb = (a - cam.C) @ cam.F, (b - cam.C) @ cam.F
    if za < 0.5 and zb < 0.5:
        return []
    if za < 0.5:
        a = a + (b - a) * (0.5 - za) / (zb - za)
    elif zb < 0.5:
        b = b + (a - b) * (0.5 - zb) / (za - zb)
    pa, _, _ = cam.project(a)
    pb, _, _ = cam.project(b)
    slen = float(np.linalg.norm(pb - pa))
    if slen < 2.5:
        return []
    n = int(min(4000, max(3, slen / step)))
    t = np.linspace(0, 1, n)[:, None]
    P = a + (b - a) * t
    pp, zc, dist = cam.project(P)
    xi = np.clip(np.rint(pp[:, 0]).astype(int), 0, W - 1) + 2
    yi = np.clip(np.rint(pp[:, 1]).astype(int), 0, H - 1) + 2
    best = np.full(n, np.inf)
    for dy in (-2, -1, 0, 1, 2):
        for dx in (-2, -1, 0, 1, 2):
            best = np.minimum(best, np.abs(Dpad[yi + dy, xi + dx] - dist))
    vis = (best < tol_rel * dist + tol_abs) & (pp[:, 0] >= 0) & (pp[:, 0] < W) & (pp[:, 1] >= 0) & (pp[:, 1] < H)
    runs, start = [], None
    for i, v in enumerate(vis):
        if v and start is None:
            start = i
        if (not v or i == n - 1) and start is not None:
            end = i if v else i - 1
            if end - start >= 2:
                runs.append((pp[start].copy(), pp[end].copy(), float(dist[(start + end) // 2])))
            start = None
    return runs


# ---------------------------------------------------------------------------------------------- build
def build(set_dir):
    cam = Camera()
    out_dir = os.path.join(set_dir, "drawing")
    os.makedirs(out_dir, exist_ok=True)
    pos = np.load(os.path.join(set_dir, "hd", "data_position.npy"))
    idx = np.rint(np.load(os.path.join(set_dir, "hd", "data_index.npy"))[..., 0]).astype(int)
    nrm = np.load(os.path.join(set_dir, "hd", "data_normal.npy"))
    H, W = idx.shape
    assert (W, H) == (REF_W, REF_H), (W, H)
    D = np.linalg.norm(pos - cam.C, axis=-1)
    D[idx == 0] = np.inf
    lines = json.load(open(os.path.join(set_dir, "lines.json")))["objects"]
    derived = json.load(open(os.path.join(set_dir, "entrance_camera.derived.json")))
    vpn = cam.vp((0, 1, 0))
    strokes = []

    # --- 1. visible architectural edges -----------------------------------------------------------------
    Dpad = np.pad(D, 2, constant_values=np.inf)
    hero = None
    for ob in lines:
        segs = np.array(ob["segs"], float).reshape(-1, 2, 3)
        name = ob["name"]
        if name in ("plaza", "ground_far", "plateau_face") or name.startswith("soil_"):
            continue  # construction seams of the slab model, not edges of the design
        for a, b in segs:
            # clip to the space in front of the camera
            za, zb = (a - cam.C) @ cam.F, (b - cam.C) @ cam.F
            if za < 0.5 and zb < 0.5:
                continue
            if za < 0.5:
                a = a + (b - a) * (0.5 - za) / (zb - za)
            elif zb < 0.5:
                b = b + (a - b) * (0.5 - zb) / (za - zb)
            pa, _, _ = cam.project(a)
            pb, _, _ = cam.project(b)
            slen = np.linalg.norm(pb - pa)
            if slen < 2.5:
                continue
            n = int(min(4000, max(3, slen / 1.5)))
            t = np.linspace(0, 1, n)[:, None]
            P = a + (b - a) * t
            pp, zc, dist = cam.project(P)
            inside = (pp[:, 0] >= -40) & (pp[:, 0] < W + 40) & (pp[:, 1] >= -40) & (pp[:, 1] < H + 40)
            xi = np.clip(np.rint(pp[:, 0]).astype(int), 0, W - 1) + 2
            yi = np.clip(np.rint(pp[:, 1]).astype(int), 0, H - 1) + 2
            best = np.full(n, np.inf)
            for dy in (-2, -1, 0, 1, 2):
                for dx in (-2, -1, 0, 1, 2):
                    best = np.minimum(best, np.abs(Dpad[yi + dy, xi + dx] - dist))
            tol = 0.012 * dist + 0.06
            vis = inside & (best < tol) & (pp[:, 0] >= 0) & (pp[:, 0] < W) & (pp[:, 1] >= 0) & (pp[:, 1] < H)
            # visible runs
            runs, start = [], None
            for i, v in enumerate(vis):
                if v and start is None:
                    start = i
                if (not v or i == n - 1) and start is not None:
                    end = i if v else i - 1
                    if end - start >= 2:
                        runs.append((start, end))
                    start = None
            for s0, s1 in runs:
                pts = pp[[s0, s1]]
                dmid = float(dist[(s0 + s1) // 2])
                w = float(np.clip(3.4 - 0.95 * math.log10(max(dmid, 1)), 0.7, 3.0))
                inten = float(np.clip(1.0 - 0.17 * math.log10(max(dmid, 1)), 0.45, 0.95))
                grp = classify(name, a, b)
                is_hero = name == "wall" and abs(a[2] - 12.0) < 0.05 and abs(b[2] - 12.0) < 0.05 and abs(a[0] - 6.0) < 0.05 and abs(b[0] - 6.0) < 0.05
                if is_hero:
                    # the continuous line: drawn from the near end toward the vanishing point, then carried on to it
                    p0, p1 = (pts[0], pts[1]) if np.linalg.norm(pts[0] - vpn) > np.linalg.norm(pts[1] - vpn) else (pts[1], pts[0])
                    hero = dict(p=[p0.tolist(), p1.tolist(), vpn.tolist()], w=2.6, i=0.95, layer="lines", group="hero", order=0.0)
                    continue
                strokes.append(stroke(pts, w, inten, "lines", grp, order=dmid, wobble=min(0.9, 0.25 + slen / 900), overshoot=6.0 if dmid < 150 else 2.0))
    if hero is None:
        raise SystemExit("hero line (wall top, west arris) not found")
    hp = np.array(hero["p"])
    L_edge = float(np.linalg.norm(hp[1] - hp[0])); L_ext = float(np.linalg.norm(hp[2] - hp[1]))
    hero_s = dict(hero)
    hero_s["p"] = np.round(resample(hp[:2], 3.0), 2).tolist()
    hero_s["frac"] = L_edge / (L_edge + L_ext)
    strokes.append(hero_s)
    strokes.append(dict(p=np.round(resample(hp[1:], 3.0), 2).tolist(), w=0.9, i=0.5, layer="construct", group="hero_ext", order=0.0))

    # --- 1b. the design's modules: formwork joints and tie holes on the wall, the 1.5 m paving grid ------
    WX = 6.0 - 0.003
    for z in np.arange(0.9, 12.0, 0.9):
        for p0, p1, dm in visible_runs(cam, Dpad, (WX, 18.0, z), (WX, 78.0, z), W, H):
            strokes.append(stroke([p0, p1], 0.6, float(np.clip(0.42 - 0.08 * math.log10(dm), 0.16, 0.36)), "lines", "wall_joints", order=dm, wobble=0.25))
    for y in np.arange(18.0 + 1.8, 78.0, 1.8):
        for p0, p1, dm in visible_runs(cam, Dpad, (WX, y, 0.04), (WX, y, 12.0), W, H):
            strokes.append(stroke([p0, p1], 0.55, float(np.clip(0.36 - 0.08 * math.log10(dm), 0.12, 0.3)), "lines", "wall_joints", order=dm, wobble=0.2))
    for y in np.arange(18.3, 44.0, 0.6):
        for z in np.arange(0.225, 12.0, 0.45):
            P = np.array([WX, y, z])
            p, zc, dist = cam.project(P)
            if zc < 1 or not (0 <= p[0] < W and 0 <= p[1] < H):
                continue
            if abs(D[int(p[1]), int(p[0])] - dist) > 0.012 * dist + 0.06:
                continue
            r = max(0.6, 2.6 * 14.0 / dist)
            if r < 0.7:
                continue
            ring = [[p[0] + r * math.cos(a), p[1] + r * 1.3 * math.sin(a)] for a in np.linspace(0, 6.3, 7)]
            strokes.append(stroke(ring, 0.7, 0.42, "lines", "wall_ties", order=dist, wobble=0.0))
    GZ = 0.004
    for x in np.arange(-36.0, 30.01, 1.5):
        for p0, p1, dm in visible_runs(cam, Dpad, (x, -16.0, GZ), (x, 118.0, GZ), W, H, tol_rel=0.02, tol_abs=0.08):
            strokes.append(stroke([p0, p1], 0.6, float(np.clip(0.5 - 0.1 * math.log10(dm), 0.18, 0.42)), "construct", "paving", order=dm, wobble=0.3))
    for y in np.arange(1.5, 118.0, 1.5):
        for p0, p1, dm in visible_runs(cam, Dpad, (-36.0, y, GZ), (30.0, y, GZ), W, H, tol_rel=0.02, tol_abs=0.08):
            if dm > 70:
                continue
            strokes.append(stroke([p0, p1], 0.6, float(np.clip(0.5 - 0.1 * math.log10(dm), 0.18, 0.42)), "construct", "paving", order=dm, wobble=0.3))

    # --- 2. construction: horizon, vanishing point, regulating lines ------------------------------------
    hz = derived["horizon_row"] * REF_H / derived["resolution"][1]
    strokes.append(stroke([[20, hz], [W - 20, hz]], 0.9, 0.42, "construct", "horizon", wobble=0.4))
    cx, cy = vpn
    ring = [[cx + 9 * math.cos(a), cy + 9 * math.sin(a)] for a in np.linspace(0, 2 * math.pi, 28)]
    strokes.append(stroke(ring, 1.0, 0.6, "construct", "vp", wobble=0.2))
    strokes.append(stroke([[cx, cy - 26], [cx, cy + 26]], 0.8, 0.45, "construct", "vp", wobble=0.1))
    keys = [(6.0, 18.0, 0.04), (6.0, 18.0, 12.0), (1.4, 20.0, 0.0), (5.4, 20.0, 0.0), (-36.0, -16.0, 0.0), (-21.0, 10.0, 0.0),
            (14.0, 92.0, 54.6), (-46.0, 100.0, 30.6), (-14.0, 104.0, 6.9), (6.0, 18.0, 6.0), (-7.5, 36.0, 0.12)]
    for k in keys:
        p, z, _ = cam.project(np.array(k, float))
        if z <= 0:
            continue
        d = p - vpn
        n = np.linalg.norm(d)
        if n < 5:
            continue
        u = d / n
        far = p + u * RNG.uniform(60, 220)
        near = vpn + u * RNG.uniform(-30, 10)
        strokes.append(stroke([near, far], 0.7, 0.33, "construct", "regulating", order=n, wobble=0.3))
    # vertical measuring lines at the wall's near end
    p0, _, _ = cam.project(np.array([6.0, 18.0, -1.5]))
    p1, _, _ = cam.project(np.array([6.0, 18.0, 14.5]))
    strokes.append(stroke([p0, p1], 0.7, 0.35, "construct", "regulating", wobble=0.2))
    for z in range(0, 13, 3):
        p, _, _ = cam.project(np.array([6.0, 18.0, float(z)]))
        strokes.append(stroke([p + [-14, 0], p + [-4, 0]], 0.8, 0.45, "construct", "ticks", wobble=0.0))

    # --- 3. vegetation from the true silhouettes ---------------------------------------------------------
    import contourpy
    from scipy import ndimage
    veg = (idx == 2).astype(float)
    vs = ndimage.gaussian_filter(veg, 2.2)
    gen = contourpy.contour_generator(z=vs)
    lum = shading(set_dir, W, H)
    for line in gen.lines(0.45):
        if len(line) < 12:
            continue
        big = length(line) > 140
        pts = line[:, ::1]
        pts = resample(pts, 4.0)
        # split long contours into hand-sized pieces with small breaks
        k = 0
        while k < len(pts) - 3:
            m = int(RNG.integers(10, 34))
            piece = pts[k:k + m]
            jitter = RNG.normal(0, 0.9, piece.shape)
            dmean = float(np.nanmean(np.where(np.isfinite(D[np.clip(piece[:, 1].astype(int), 0, H - 1), np.clip(piece[:, 0].astype(int), 0, W - 1)]), D[np.clip(piece[:, 1].astype(int), 0, H - 1), np.clip(piece[:, 0].astype(int), 0, W - 1)], np.nan)) or 40)
            strokes.append(stroke(piece + jitter, 1.3 if big else 0.9, 0.72 if big else 0.5, "veg", "veg_outline" if big else "veg_texture", order=dmean, wobble=0.0))
            k += m - 1 + int(RNG.integers(0, 3))
    # foliage texture: small looping clusters, denser where the canopy is in shade
    ys, xs = np.nonzero(veg[::6, ::6])
    for y, x in zip(ys * 6 + RNG.integers(-2, 3, len(ys)), xs * 6 + RNG.integers(-2, 3, len(xs))):
        y, x = int(np.clip(y, 0, H - 1)), int(np.clip(x, 0, W - 1))
        dark = 1 - lum[y, x]
        if RNG.random() > 0.25 + 0.75 * dark:
            continue
        # leaf masses: short angular zig-zags, tilted like a right-handed draughtsman's quick foliage
        ang = math.radians(RNG.normal(35, 18))
        u = np.array([math.cos(ang), -math.sin(ang)]); v = np.array([-u[1], u[0]])
        k = int(RNG.integers(3, 6)); amp = RNG.uniform(2.0, 4.0); stepu = RNG.uniform(2.0, 3.2)
        zz = [np.array([x, y], float) + u * (j * stepu) + v * (amp if j % 2 else -amp) + RNG.normal(0, 0.5, 2) for j in range(k)]
        strokes.append(stroke(zz, 0.8, 0.3 + 0.55 * dark, "veg", "veg_texture", order=float(D[y, x]) if np.isfinite(D[y, x]) else 60, wobble=0.0))

    # --- 4. hatching from the light study ---------------------------------------------------------------
    dark = np.clip((0.58 - lum) / 0.42, 0, 1)
    dark = ndimage.gaussian_filter(dark, 1.5)
    solid = (idx != 0) & (idx != 2)
    ground = solid & (nrm[..., 2] > 0.7)
    vert = solid & (np.abs(nrm[..., 2]) < 0.3)
    fams = [(ground & (dark > 0.30), 0.0, 9.0, 0.38, "hatch_ground"),
            (ground & (dark > 0.62), 8.0, 7.0, 0.42, "hatch_ground2"),
            (vert & (dark > 0.30), 45.0, 7.0, 0.40, "hatch_vertical"),
            (vert & (dark > 0.62), -45.0, 6.0, 0.45, "hatch_vertical2")]
    for mask, ang, spacing, inten, grp in fams:
        strokes += hatch(mask, ang, spacing, inten, grp, D)

    # --- 5. notes and margin studies (facts of the design, handwritten) -------------------------------
    notes = annotations(cam, vpn, hz)
    strokes += margin_studies(cam)

    # --- 6. timing ----------------------------------------------------------------------------------------
    schedule(strokes)
    json.dump(dict(strokes=strokes, notes=notes, hero=hero_s, vp=vpn.tolist(), horizon=hz), open(os.path.join(out_dir, "strokes.json"), "w"))
    Image.fromarray((paper(W * 2, H * 2) * 255).astype(np.uint8)).save(os.path.join(out_dir, "paper.png"))
    by = {}
    for s in strokes:
        by[s["group"]] = by.get(s["group"], 0) + 1
    print("[drawing] strokes", len(strokes), by)


def classify(name, a, b):
    if name == "wall":
        return "wall"
    if name.startswith(("G1", "G2", "G3")):
        if name.endswith(("_glass", "_roof", "_canopy")):
            return "glass_building"
        return "facade_detail"
    if name == "city":
        return "skyline"
    if name in ("plaza", "ground_far", "parapet", "plateau_face"):
        return "ground"
    if name.startswith(("coping", "pool", "basin", "water")):
        return "pool"
    if name.startswith(("sundial", "gnomon", "hour")):
        return "sundial"
    return "furniture"


def shading(set_dir, W, H):
    p = os.path.join(set_dir, "clay_lit.png")
    im = Image.open(p).convert("L").resize((W, H), Image.BICUBIC)
    return np.asarray(im, float) / 255.0


def hatch(mask, ang_deg, spacing, inten, grp, D):
    H, W = mask.shape
    out = []
    a = math.radians(ang_deg)
    u = np.array([math.cos(a), -math.sin(a)])  # screen direction (y down)
    n = np.array([-u[1], u[0]])
    corners = np.array([[0, 0], [W, 0], [0, H], [W, H]], float)
    proj_n = corners @ n
    proj_u = corners @ u
    for off in np.arange(proj_n.min(), proj_n.max(), spacing):
        o = off + RNG.normal(0, spacing * 0.12)
        s = np.arange(proj_u.min(), proj_u.max(), 2.0)
        pts = n * o + u[None, :] * s[:, None]
        ok = (pts[:, 0] >= 0) & (pts[:, 0] < W) & (pts[:, 1] >= 0) & (pts[:, 1] < H)
        pts, s2 = pts[ok], s[ok]
        if len(pts) < 3:
            continue
        m = mask[pts[:, 1].astype(int), pts[:, 0].astype(int)]
        start = None
        for i in range(len(m)):
            if m[i] and start is None:
                start = i
            if (not m[i] or i == len(m) - 1) and start is not None:
                end = i
                if end - start > 3:
                    seg = pts[[start, end]]
                    # hand hatching: strokes of limited length, slightly ragged ends
                    L = np.linalg.norm(seg[1] - seg[0])
                    k0 = 0.0
                    while k0 < L:
                        k1 = min(L, k0 + RNG.uniform(40, 110))
                        p0 = seg[0] + (seg[1] - seg[0]) * (k0 / L) + RNG.normal(0, 0.8, 2)
                        p1 = seg[0] + (seg[1] - seg[0]) * (k1 / L) + RNG.normal(0, 0.8, 2)
                        y, x = int(min(H - 1, max(0, p0[1]))), int(min(W - 1, max(0, p0[0])))
                        dd = float(D[y, x]) if np.isfinite(D[y, x]) else 500.0
                        out.append(stroke([p0, p1], 0.85, inten * RNG.uniform(0.75, 1.0), "hatch", grp, order=dd, wobble=0.0))
                        k0 = k1 + RNG.uniform(1, 6)
                start = None
    return out


def annotations(cam, vpn, hz):
    def P(x, y, z):
        return cam.project(np.array([x, y, z], float))[0].tolist()
    return [
        dict(text="H.L.  eye 1.65 m", at=[1700, hz + 10], size=21, rot=0, group="note_pre"),
        dict(text="V.P.", at=[vpn[0] + 12, vpn[1] + 14], size=21, rot=0, group="note_pre"),
        dict(text="the wall on the meridian - true N", at=[640, 150], size=25, rot=49, group="note_hero"),
        dict(text="60 x 12 m   5 : 1", at=[1585, 770], size=21, rot=0, group="note_pre"),
        dict(text="gnomon 34.05 = latitude", at=[520, 745], size=20, rot=0, group="note_pre"),
        dict(text="still water - holds the west light", at=[1180, 830], size=20, rot=-8, group="note_late"),
        dict(text="glass 1.5 m module", at=[430, 200], size=20, rot=0, group="note_late"),
        dict(text="slabs 1.5 m on the meridian grid", at=[140, 900], size=20, rot=0, group="note_pre"),
        dict(text="sun 6.5 deg  W-N-W", at=[1600, 505], size=20, rot=0, group="note_pre"),
        dict(text="plan", at=[1600, 40], size=20, rot=0, group="note_pre"),
    ]


def _unused_annotations(cam, vpn, hz):
    def P(x, y, z):
        return cam.project(np.array([x, y, z], float))[0].tolist()
    return [
        dict(text="H.L.  eye 1.65", at=[60, hz - 22], size=22, rot=0, group="note_pre"),
        dict(text="V.P.", at=[vpn[0] + 14, vpn[1] - 34], size=22, rot=0, group="note_pre"),
        dict(text="the wall on the meridian - true N", at=[P(6.0, 30.0, 12.0)[0] - 80, P(6.0, 30.0, 12.0)[1] - 64], size=24, rot=-9, group="note_hero"),
        dict(text="60 x 12 m  -  5 : 1", at=[P(6.0, 22.0, 0.0)[0] + 30, P(6.0, 22.0, 0.0)[1] + 50], size=20, rot=0, group="note_pre"),
        dict(text="gnomon 34.05 = latitude", at=[P(-7.5, 36.0, 0.0)[0] - 120, P(-7.5, 36.0, 0.0)[1] + 34], size=20, rot=0, group="note_pre"),
        dict(text="still water - carries the west light", at=[P(3.4, 24.0, 0.0)[0] - 60, P(3.4, 24.0, 0.0)[1] + 70], size=20, rot=0, group="note_late"),
        dict(text="glass 1.5 m module / 4.0 m floor", at=[P(14.0, 92.0, 40.0)[0] - 240, P(14.0, 92.0, 40.0)[1] - 30], size=20, rot=0, group="note_late"),
        dict(text="sun 6.5 deg  W-N-W", at=[1560, 330], size=20, rot=0, group="note_pre"),
    ]


def margin_studies(cam):
    """A plan of the plaza (north up) with the entrance view cone, and a section with the sun angle."""
    out = []
    ox, oy, s = 1700.0, 335.0, 2.2  # origin of the plan (plaza 0,0), px per metre
    def Q(x, y):
        return [ox + x * s, oy - y * s * 0.9]
    # frame of the study
    for a, b in ((Q(-36, -16), Q(30, -16)), (Q(30, -16), Q(30, 118)), (Q(30, 118), Q(-36, 118)), (Q(-36, 118), Q(-36, -16))):
        out.append(stroke([a, b], 0.6, 0.35, "construct", "plan", wobble=0.3))
    out.append(stroke([Q(6, 18), Q(6, 78)], 2.2, 0.9, "lines", "plan", wobble=0.2))      # the wall
    for a, b in ((Q(1.4, 20), Q(5.4, 20)), (Q(5.4, 20), Q(5.4, 76)), (Q(5.4, 76), Q(1.4, 76)), (Q(1.4, 76), Q(1.4, 20))):
        out.append(stroke([a, b], 0.7, 0.55, "lines", "plan", wobble=0.2))
    c = [Q(-7.5 + 2.4 * math.cos(t), 36 + 2.4 * math.sin(t)) for t in np.linspace(0, 6.3, 16)]
    out.append(stroke(c, 0.7, 0.6, "lines", "plan", wobble=0.0))
    for x0, y0, x1, y1 in ((14, 92, 40, 118), (-46, 100, -22, 122), (-14, 104, 1, 113)):
        x0 = max(x0, -36)
        pts = [Q(x0, y0), Q(x1, y0), Q(x1, min(y1, 118)), Q(x0, min(y1, 118)), Q(x0, y0)]
        out.append(stroke(pts, 0.8, 0.6, "lines", "plan", wobble=0.2))
    # the entrance: eye and view cone
    e = Q(-3, 0)
    h = math.radians(5.0)
    for da in (-36.87, 36.87):
        a = h + math.radians(da)
        out.append(stroke([e, Q(-3 + 60 * math.sin(a), 60 * math.cos(a))], 0.6, 0.4, "construct", "plan", wobble=0.2))
    out.append(stroke([[e[0] - 3, e[1]], [e[0] + 3, e[1]]], 1.5, 0.8, "lines", "plan", wobble=0.0))
    # north arrow
    na = [ox + 85, oy - 150]
    out.append(stroke([[na[0], na[1] + 28], [na[0], na[1] - 10]], 1.1, 0.75, "lines", "plan", wobble=0.0))
    out.append(stroke([[na[0] - 7, na[1] + 2], [na[0], na[1] - 12], [na[0] + 7, na[1] + 2]], 1.1, 0.75, "lines", "plan", wobble=0.0))
    # section: the wall and the low sun
    sx, sy = 1600.0, 480.0
    out.append(stroke([[sx, sy], [sx + 270, sy]], 0.8, 0.55, "lines", "section", wobble=0.3))
    out.append(stroke([[sx + 200, sy], [sx + 200, sy - 66], [sx + 206, sy - 66], [sx + 206, sy]], 1.4, 0.8, "lines", "section", wobble=0.0))
    a = math.radians(6.5)
    out.append(stroke([[sx + 10, sy - 66 - 190 * math.tan(a)], [sx + 200, sy - 66 + 0]], 0.7, 0.45, "construct", "section", wobble=0.0))
    arc = [[sx + 200 - 60 * math.cos(t), sy - 66 + 60 * math.sin(t)] for t in np.linspace(0, -a, 6)]
    out.append(stroke(arc, 0.6, 0.45, "construct", "section", wobble=0.0))
    return out


# ---------------------------------------------------------------------------------------------- timing
# Drawing time (s). PRE strokes are already on the page when the film reaches the sketchbook.
WINDOWS = {
    "horizon": (-30, -29), "vp": (-29, -28), "regulating": (-28, -20), "ticks": (-20, -19), "plan": (-19, -14), "section": (-14, -12),
    "ground": (-12, -8), "pool": (-8, -6), "sundial": (-6, -5), "glass_building": (-5, -3), "veg_outline": (-3, -1), "furniture": (-1, -0.5),
    "paving": (-11, -9),
    "hero": (0.0, 2.6),                                              # the continuous line, Shot 07 (edge then its run to the V.P.)
    "hero_ext": (2.6, 3.3),
    "wall_joints": (3.6, 5.2), "wall_ties": (4.4, 6.0),
    "wall": (3.4, 4.6), "facade_detail": (4.2, 7.2), "skyline": (4.8, 6.4), "veg_texture": (5.0, 8.0),
    "hatch_ground": (6.0, 8.4), "hatch_vertical": (6.4, 8.6), "hatch_ground2": (7.6, 9.2), "hatch_vertical2": (7.8, 9.4),
}


def schedule(strokes):
    by = {}
    for s in strokes:
        by.setdefault(s["group"], []).append(s)
    for g, ss in by.items():
        t0, t1 = WINDOWS.get(g, (-1, 0))
        if g in ("hero", "hero_ext"):
            for s in ss:
                s["t0"], s["t1"] = t0, t1
            continue
        # near to far, as a draughtsman builds a perspective; durations proportional to length, overlapping
        ss.sort(key=lambda s: s["order"])
        n = len(ss)
        for k, s in enumerate(ss):
            start = t0 + (t1 - t0) * (k / max(n, 1)) * 0.85
            dur = min((t1 - t0) * 0.5, 0.02 + length(s["p"]) / 2400.0)
            s["t0"], s["t1"] = start, min(t1, start + dur)


# ---------------------------------------------------------------------------------------------- raster
def paper(W, H, seed=7):
    r = np.random.default_rng(seed)
    from scipy import ndimage
    base = np.array([0.935, 0.918, 0.872])
    low = ndimage.gaussian_filter(r.normal(0, 1, (H // 8, W // 8)), 6)
    low = np.kron(low, np.ones((8, 8)))[:H, :W]
    fib = ndimage.gaussian_filter(r.normal(0, 1, (H, W)), (0.6, 3.5))
    tooth = ndimage.gaussian_filter(r.normal(0, 1, (H, W)), 0.7)
    yy, xx = np.mgrid[0:H, 0:W]
    vig = 1 - 0.05 * (((xx / W - 0.5) ** 2 + (yy / H - 0.5) ** 2) * 2.2)
    v = (1 + 0.005 * low / (low.std() + 1e-6) + 0.008 * fib / (fib.std() + 1e-6) + 0.010 * tooth / (tooth.std() + 1e-6)) * vig
    img = np.clip(base[None, None, :] * v[..., None], 0, 1)
    return img.astype(np.float32)


class Renderer:
    """Incremental raster of the drawing at any drawing time t (monotonic calls are fast)."""

    LAYERS = ("construct", "lines", "veg", "hatch")

    def __init__(self, set_dir, size=(1280, 720), layers=None, note_font=None):
        d = json.load(open(os.path.join(set_dir, "drawing", "strokes.json")))
        self.strokes = sorted(d["strokes"], key=lambda s: s["t1"])
        self.notes = d["notes"]
        self.hero = d["hero"]
        self.size = size
        self.ss = 2
        self.k = size[0] * self.ss / REF_W
        W, H = size[0] * self.ss, size[1] * self.ss
        self.layers = {l: Image.new("L", (W, H), 0) for l in self.LAYERS}
        self.done = 0
        self.t_last = -1e9
        self.allow = set(layers) if layers else None
        self.paper = np.asarray(Image.open(os.path.join(set_dir, "drawing", "paper.png")).resize((size[0], size[1]), Image.BICUBIC), np.float32) / 255.0
        from scipy import ndimage
        r = np.random.default_rng(3)
        self.tooth = np.clip(0.78 + 0.3 * ndimage.gaussian_filter(r.normal(0, 1, (size[1], size[0])), 0.6) / 0.35, 0.45, 1.15).astype(np.float32)
        fp = os.path.join(FONTS, "ArchitectsDaughter-Regular.ttf")
        self.font_path = fp if os.path.exists(fp) else None
        self.note_cache = {}

    def _draw(self, img, s, frac=1.0):
        pts = np.asarray(s["p"], float) * self.k
        if frac < 1.0:
            L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
            if L[-1] <= 0:
                return None
            cut = L[-1] * frac
            k = int(np.searchsorted(L, cut))
            if k <= 0:
                return None
            tail = pts[k - 1] + (pts[min(k, len(pts) - 1)] - pts[k - 1]) * ((cut - L[k - 1]) / max(L[min(k, len(L) - 1)] - L[k - 1], 1e-6))
            pts = np.vstack([pts[:k], tail])
        if len(pts) < 2:
            return None
        w = max(1, int(round(s["w"] * self.k * 1.0)))
        ImageDraw.Draw(img).line([tuple(p) for p in pts], fill=int(255 * s["i"]), width=w, joint="curve")
        return pts[-1] / self.k

    def darkness(self, t):
        if t < self.t_last:
            raise ValueError("Renderer is monotonic in t")
        self.t_last = t
        # bake finished strokes
        while self.done < len(self.strokes) and self.strokes[self.done]["t1"] <= t:
            s = self.strokes[self.done]
            if self.allow is None or s["layer"] in self.allow:
                tmp = Image.new("L", self.layers[s["layer"]].size, 0)
                self._draw(tmp, s)
                self.layers[s["layer"]] = ImageChops.lighter(self.layers[s["layer"]], tmp)
            self.done += 1
        frame = {k: v.copy() for k, v in self.layers.items()}
        tip = None
        for s in self.strokes[self.done:]:
            if s["t0"] < t < s["t1"] and (self.allow is None or s["layer"] in self.allow):
                tmp = Image.new("L", frame[s["layer"]].size, 0)
                p = self._draw(tmp, s, (t - s["t0"]) / (s["t1"] - s["t0"]))
                frame[s["layer"]] = ImageChops.lighter(frame[s["layer"]], tmp)
                if s["group"] in ("hero", "hero_ext"):
                    tip = p
        acc = Image.new("L", frame["lines"].size, 0)
        for v in frame.values():
            acc = ImageChops.lighter(acc, v)
        acc = acc.resize(self.size, Image.LANCZOS)
        D = np.asarray(acc, np.float32) / 255.0
        D = np.maximum(D, self.notes_layer(t))
        if self.hero and self.hero.get("t0", 0) <= t < self.hero.get("t1", 0):
            pass
        return D, tip

    def notes_layer(self, t):
        W, H = self.size
        out = np.zeros((H, W), np.float32)
        if not self.font_path:
            return out
        timing = {"note_pre": (-12, -10), "note_hero": (2.8, 3.6), "note_late": (8.2, 9.2)}
        for n in self.notes:
            t0, t1 = timing[n["group"]]
            if t <= t0:
                continue
            frac = min(1.0, (t - t0) / (t1 - t0))
            key = n["text"]
            if key not in self.note_cache:
                f = ImageFont.truetype(self.font_path, int(n["size"] * (self.size[0] / REF_W) * 2))
                bbox = f.getbbox(n["text"])
                im = Image.new("L", (bbox[2] + 8, bbox[3] + 8), 0)
                ImageDraw.Draw(im).text((4, 2), n["text"], font=f, fill=215)
                if n["rot"]:
                    im = im.rotate(n["rot"], expand=True, resample=Image.BICUBIC)
                im = im.resize((max(1, im.width // 2), max(1, im.height // 2)), Image.LANCZOS)
                self.note_cache[key] = np.asarray(im, np.float32) / 255.0
            a = self.note_cache[key]
            h, w = a.shape
            if frac < 1.0:
                a = a.copy()
                a[:, int(w * frac):] = 0
            k1 = self.size[0] / REF_W
            x, y = int(n["at"][0] * k1), int(n["at"][1] * k1)
            x0, y0 = max(0, x), max(0, y)
            x1, y1 = min(W, x + w), min(H, y + h)
            if x1 > x0 and y1 > y0:
                out[y0:y1, x0:x1] = np.maximum(out[y0:y1, x0:x1], a[y0 - y:y1 - y, x0 - x:x1 - x])
        return out

    def compose(self, D, paper=None):
        """Graphite on paper: the tooth catches graphite unevenly; a slight smudge softens the strokes."""
        from scipy import ndimage
        P = self.paper if paper is None else paper
        Dg = np.clip(D * self.tooth, 0, 1)
        Dg = 0.85 * Dg + 0.15 * ndimage.gaussian_filter(Dg, 1.2)
        graphite = np.array([0.20, 0.20, 0.215], np.float32)
        return P * (1 - Dg[..., None] * 0.92) + graphite * (Dg[..., None] * 0.92) * 0.25


def cmd_frame(set_dir, t, out, size=(1280, 720)):
    r = Renderer(set_dir, size)
    D, tip = r.darkness(t)
    img = r.compose(D)
    Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).save(out)
    print("[frame]", out, "tip", tip)


if __name__ == "__main__":
    if sys.argv[1] == "build":
        build(sys.argv[2])
    elif sys.argv[1] == "frame":
        size = (1280, 720)
        if "--size" in sys.argv:
            i = sys.argv.index("--size")
            size = (int(sys.argv[i + 1]), int(sys.argv[i + 2]))
        cmd_frame(sys.argv[2], float(sys.argv[3]), sys.argv[4], size)
