"""
Rasterise strokes into the per-shot graphite maps used by the paper shader (numpy + PIL, no Blender).

    python raster.py [A,B1,B2,B3]

For every drawing shot a rectangle of the sheet (mm) is rasterised at a density matched to the camera:

    <shot>_time.png   16-bit RGB: up to three overlapping stroke layers, each pixel holds the time (shot-local
                      seconds) at which the pencil passes it: value = (t + 1) / 8, 1.0 = never (t = 7 s).
                      Read with Closest interpolation; the shader shows a layer where time <= now.
    <shot>_cov.png    16-bit RGB: graphite coverage of the same three layers (width from pressure, density from
                      pressure x graphite grade x paper tooth, soft ragged edge).
    <shot>_under.png  8-bit: the drawing on the sheet beneath, already softened by the tracing paper.
    <shot>_tooth.png  8-bit: paper tooth used for the grain (also drives a tiny bump in the shader).
    <shot>_maps.json  rectangle (mm) and density, for the renderer.

Three layers are needed so that a line crossing an earlier line does not darken the crossing before the
pencil gets there (shot B2 shows exactly that moment).
"""
from __future__ import annotations

import math
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cine_common as cc  # noqa: E402

K = 3
NEVER = 7.0

# shot -> (drawing, rect mm (x0, y0, x1, y1), px per mm, phases drawn on camera, phases already on the paper)
MAPS = {
    "A": ("plan", (-30.0, 2.0, 14.0, 30.0), 110.0, ["A"], []),
    "B1": ("plan", (-62.0, -40.0, 62.0, 52.0), 42.0, ["B1"], ["A", "PRE"]),
    "B2": ("plan", (-31.0, -4.0, -1.0, 22.0), 150.0, ["B2"], ["A", "PRE", "B1"]),
    "B3": ("sketch", (0.0, 0.0, cc.SKETCH_MM[0], cc.SKETCH_MM[1]), 40.0, ["B3"], ["PRE"]),
    "S0": ("sketch", (0.0, 0.0, cc.SKETCH_MM[0], cc.SKETCH_MM[1]), 40.0, [], ["PRE", "B3", "POST"]),
}


def value_noise(h, w, cell, rng):
    gh, gw = int(h / cell) + 3, int(w / cell) + 3
    g = rng.random((gh, gw)).astype(np.float32)
    return cc.upsample_to(g, int(gh * cell), int(gw * cell))[:h, :w]


def tooth_map(h, w, ppmm, rng):
    """Paper tooth (0..1): fine isotropic grain + faint fibres stretched along x."""
    t = np.zeros((h, w), np.float32)
    amp = 0
    for cell_mm, a in ((0.025, 0.45), (0.06, 0.35), (0.16, 0.2)):
        c = max(1.0, cell_mm * ppmm)
        t += a * value_noise(h, w, c, rng)
        amp += a
    t /= amp
    # fibres: noise stretched 8:1
    cy = max(1.0, 0.05 * ppmm)
    gh, gw = int(h / cy) + 3, int(w / (cy * 8)) + 3
    g = rng.random((gh, gw)).astype(np.float32)
    f = cc.upsample_to(g, int(gh * cy), int(gw * cy * 8))[:h, :w]
    t = 0.75 * t + 0.25 * f
    t = (t - t.mean()) / (t.std() + 1e-6)
    return np.clip(0.5 + 0.22 * t, 0, 1)


class Layers:
    def __init__(self, h, w):
        self.T = np.full((K, h, w), np.inf, np.float32)
        self.C = np.zeros((K, h, w), np.float32)
        self.S = np.full((K, h, w), -1, np.int32)

    def merge(self, y0, x0, c, t, sid):
        h, w = c.shape
        sl = (slice(y0, y0 + h), slice(x0, x0 + w))
        m = c > 0.004
        if not m.any():
            return
        placed = np.zeros_like(m)
        for k in range(K):
            S = self.S[k][sl]
            T = self.T[k][sl]
            C = self.C[k][sl]
            same = m & ~placed & (S == sid)
            C[same] = np.maximum(C[same], c[same])
            T[same] = np.minimum(T[same], t[same])
            placed |= same
        for k in range(K):
            S = self.S[k][sl]
            T = self.T[k][sl]
            C = self.C[k][sl]
            empty = m & ~placed & (S == -1)
            S[empty] = sid
            C[empty] = c[empty]
            T[empty] = t[empty]
            placed |= empty
        rest = m & ~placed
        if rest.any():  # more than K strokes on one pixel: fold into the last layer
            S = self.S[K - 1][sl]
            T = self.T[K - 1][sl]
            C = self.C[K - 1][sl]
            C[rest] = 1 - (1 - C[rest]) * (1 - c[rest])
            T[rest] = np.minimum(T[rest], t[rest])


def raster_stroke(L: Layers, tooth, s, rect, ppmm, sid, t_override=None, chunk=48):
    x0m, y0m, x1m, y1m = rect
    H, W = tooth.shape
    xs = (np.asarray(s["x"]) - x0m) * ppmm
    ys = (y1m - np.asarray(s["y"])) * ppmm  # image rows grow downwards
    ts = np.asarray(s["t"]) if t_override is None else np.full(len(s["x"]), t_override)
    ps = np.asarray(s["p"])
    # densify to ~0.7 px
    seg = np.hypot(np.diff(xs), np.diff(ys))
    acc = np.r_[0, np.cumsum(seg)]
    n = max(2, int(acc[-1] / 0.7) + 1)
    a = np.linspace(0, acc[-1], n)
    X = np.interp(a, acc, xs)
    Y = np.interp(a, acc, ys)
    Tt = np.interp(a, acc, ts)
    P = np.interp(a, acc, ps)
    wmax = 0.5 * s["width"] * ppmm * 1.1 + 2.5
    if X.max() < -wmax or X.min() > W + wmax or Y.max() < -wmax or Y.min() > H + wmax:
        return
    for i0 in range(0, n - 1, chunk):
        i1 = min(n - 1, i0 + chunk)
        cx, cy = X[i0:i1 + 1], Y[i0:i1 + 1]
        bx0 = int(math.floor(cx.min() - wmax)); bx1 = int(math.ceil(cx.max() + wmax)) + 1
        by0 = int(math.floor(cy.min() - wmax)); by1 = int(math.ceil(cy.max() + wmax)) + 1
        bx0c, by0c = max(0, bx0), max(0, by0)
        bx1c, by1c = min(W, bx1), min(H, by1)
        if bx1c <= bx0c or by1c <= by0c:
            continue
        gy, gx = np.mgrid[by0c:by1c, bx0c:bx1c].astype(np.float32)
        gx += 0.5
        gy += 0.5
        ax, ay = cx[:-1], cy[:-1]
        dx, dy = np.diff(cx), np.diff(cy)
        ll = dx * dx + dy * dy + 1e-9
        px = gx[..., None] - ax
        py = gy[..., None] - ay
        u = np.clip((px * dx + py * dy) / ll, 0, 1)
        qx = px - u * dx
        qy = py - u * dy
        d2 = qx * qx + qy * qy
        j = np.argmin(d2, axis=-1)
        d = np.sqrt(np.take_along_axis(d2, j[..., None], -1)[..., 0])
        uu = np.take_along_axis(u, j[..., None], -1)[..., 0]
        idx = i0 + j
        tt = Tt[idx] * (1 - uu) + Tt[np.minimum(idx + 1, n - 1)] * uu
        pp = P[idx] * (1 - uu) + P[np.minimum(idx + 1, n - 1)] * uu
        r = 0.5 * s["width"] * ppmm * (0.55 + 0.45 * np.clip(pp, 0, 1.2))
        aa = 0.55 + 0.12 * r
        shape = np.clip((r - d) / aa + 0.5, 0, 1)
        if not (shape > 0).any():
            continue
        tooth_c = tooth[by0c:by1c, bx0c:bx1c]
        dens = np.clip(s["dark"] * (0.30 + 0.70 * pp), 0, 1.3)
        # graphite catches the tooth peaks first; firm pressure fills the valleys too
        dep = np.clip(dens * (0.72 + 0.62 * tooth_c) - 0.06, 0, 1)
        c = shape * dep
        L.merge(by0c, bx0c, c, tt, sid)


def build(shot: str, out_dir: str | None = None):
    drawing, rect, ppmm, live, pre = MAPS[shot]
    out_dir = out_dir or cc.p("maps", "x")
    out_dir = os.path.dirname(out_dir) if out_dir.endswith("x") else out_dir
    os.makedirs(out_dir, exist_ok=True)
    strokes = cc.load_json(cc.p("strokes", f"{drawing}.json"))
    x0, y0, x1, y1 = rect
    W = int(round((x1 - x0) * ppmm))
    H = int(round((y1 - y0) * ppmm))
    rng = np.random.default_rng(sum(ord(ch) * 31 ** i for i, ch in enumerate(shot)))
    tooth = tooth_map(H, W, ppmm, rng)
    L = Layers(H, W)
    sid = 0
    for s in strokes:
        if s["phase"] in pre:
            raster_stroke(L, tooth, s, rect, ppmm, sid, t_override=-1.0)
        elif s["phase"] in live:
            raster_stroke(L, tooth, s, rect, ppmm, sid)
        sid += 1
    T = np.where(np.isfinite(L.T), L.T, NEVER)
    tv = np.clip((T + 1.0) / 8.0, 0, 1)
    tv = np.where(L.C > 0.004, tv, 1.0)
    cc.write_png16(os.path.join(out_dir, f"{shot}_time.png"), np.moveaxis(tv, 0, -1))
    cc.write_png16(os.path.join(out_dir, f"{shot}_cov.png"), np.moveaxis(np.clip(L.C, 0, 1), 0, -1))
    Image.fromarray((tooth * 255).astype(np.uint8)).save(os.path.join(out_dir, f"{shot}_tooth.png"))
    # underlay: the sheet beneath, softened by the tracing paper (blur ~0.18 mm), at <= 30 px/mm
    under = cc.load_json(cc.p("strokes", f"{drawing}_under.json"))
    up = min(ppmm, 30.0)
    Wu, Hu = int((x1 - x0) * up), int((y1 - y0) * up)
    Lu = Layers(Hu, Wu)
    tu = np.full((Hu, Wu), 0.6, np.float32)
    for i, s in enumerate(under):
        raster_stroke(Lu, tu, s, rect, up, i, t_override=0.0)
    u = 1 - np.prod(1 - Lu.C, axis=0)
    u = cc.blur(u, 0.18 * up)
    Image.fromarray((np.clip(u, 0, 1) * 255).astype(np.uint8)).save(os.path.join(out_dir, f"{shot}_under.png"))
    meta = dict(shot=shot, drawing=drawing, rect=rect, ppmm=ppmm, size=[W, H], never=NEVER)
    cc.save_json(os.path.join(out_dir, f"{shot}_maps.json"), meta)
    # preview (final state) for review
    g = 1 - np.prod(1 - L.C, axis=0)
    prev = (1 - 0.85 * g) * (1 - 0.12 * u if u.shape == g.shape else 1)
    im = Image.fromarray((np.clip(prev, 0, 1) * 255).astype(np.uint8))
    im.thumbnail((2400, 2400))
    im.save(os.path.join(out_dir, f"{shot}_preview.jpg"), quality=85)
    print(f"{shot}: {W}x{H} px, {sum(1 for s in strokes if s['phase'] in live)} live strokes")


if __name__ == "__main__":
    shots = sys.argv[1].split(",") if len(sys.argv) > 1 else list(MAPS)
    for sh in shots:
        build(sh)
