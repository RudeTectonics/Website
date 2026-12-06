"""
Assemble the 384 film frames (numpy; Blender only as an image reader).

    python compose.py [--frames a:b] [--preview]

Shots A-B3 are the Cycles frames of render_paper.py (1600x900, upscaled here to 1920x1080 with a light
sharpen) under one film grade (gentle S-curve, warm highlights, vignette, fine luminance grain).

Sequence C (film frames 240-359) is built from stills that all share camera C (render_tower.py,
render_paper.py S0, and the clean line render made here from tower_lines.json), so every stage lines up:

    sketch on tracing paper  -> clean 3D linework   rising wavefront (screen height)
    linework                 -> clay massing        rising with the building's own height (AOV hz)
    clay                     -> material study      soft diagonal wipe from the light side
    material study           -> dusk                world opens out from the horizon; interiors switch on
                                                    floor by floor (height wavefront)

Two translucent tracing sheets (the plan and an elevation of the same tower) hang between the camera and
the sketch at different depths; the camera dollies through them (true parallax: scale = D / (D - travel)),
with defocus that grows as they pass. Handoff H (360-383): the push continues while the lens defocuses
and the exposure falls to the uniform warm graphite #0e0d0c; the last frames are exactly that colour.

Output: $PX_CINE_TMP/final/f_####.png (8-bit sRGB, 1920x1080).
"""
from __future__ import annotations

import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numpy as np  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

import cine_common as cc  # noqa: E402

FINAL = os.environ.get("PX_FINAL", os.path.join(cc.TMP, "final"))
STAGES = os.environ.get("PX_STAGES", os.path.join(cc.TMP, "stages"))
HAND = np.array(cc.HANDOFF_SRGB, np.float32) / 255.0


# ----------------------------------------------------------------------------- IO


def load(path):
    """Read any PNG (8/16 bit, RGB/RGBA) as raw float32 [0,1] (no colour conversion), top row first."""
    import bpy

    im = bpy.data.images.load(path, check_existing=False)
    im.colorspace_settings.name = "Non-Color"
    w, h = im.size
    a = np.empty(w * h * 4, np.float32)
    im.pixels.foreach_get(a)
    bpy.data.images.remove(im)
    return a.reshape(h, w, 4)[::-1].copy()


def save8(path, rgb):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.fromarray((np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8)).save(path)


def resize(img, w, h):
    return cc.upsample_to(img, h, w)


# ----------------------------------------------------------------------------- grade


_rng = np.random.default_rng(2026)
_GRAIN = [_rng.normal(0, 1, (cc.H // 2, cc.W // 2)).astype(np.float32) for _ in range(6)]


def grain(i, amount):
    g = _GRAIN[i % 6]
    g = np.roll(np.roll(g, (i * 137) % (cc.H // 2), 0), (i * 251) % (cc.W // 2), 1)
    g = np.repeat(np.repeat(g, 2, 0), 2, 1)
    g = 0.45 * g + 0.55 * cc.blur(g, 0.9)
    return g * amount


_VIG = None


def vignette(strength):
    global _VIG
    if _VIG is None:
        y, x = np.mgrid[0:cc.H, 0:cc.W].astype(np.float32)
        x = (x - cc.W / 2) / (cc.W / 2)
        y = (y - cc.H / 2) / (cc.H / 2)
        r2 = (x * x * 0.75 + y * y * 0.95)
        _VIG = np.clip(1 - r2 * 0.5, 0, 1) ** 1.6
    return 1 - strength * (1 - _VIG)


def grade(rgb, warm=1.0, contrast=1.0, vig=0.28, lift=0.012):
    """Display-referred film grade: soft S-curve around mid grey, warm highlights, vignette, toe lift."""
    x = np.clip(rgb, 0, 1)
    if contrast != 1.0:
        m = 0.45
        x = np.clip(m + (x - m) * contrast, 0, 1)
        x = x * x * (3 - 2 * x) * 0.25 + x * 0.75  # gentle shoulder/toe
    lum = (0.2126 * x[..., 0] + 0.7152 * x[..., 1] + 0.0722 * x[..., 2])[..., None]
    tint_hi = np.array([1.025, 1.0, 0.965], np.float32) ** warm
    tint_lo = np.array([0.985, 1.0, 1.02], np.float32) ** warm
    x = x * (tint_lo + (tint_hi - tint_lo) * lum)
    x = x * vignette(vig)[..., None]
    x = lift + x * (1 - lift)
    return np.clip(x, 0, 1)


def finish(rgb, i, grain_amt=0.010):
    lum_w = np.clip(1.2 - np.abs(rgb.mean(axis=2) - 0.45) * 1.4, 0.3, 1.0)  # grain strongest in the mids
    g = grain(i, grain_amt)[..., None] * lum_w[..., None]
    return np.clip(rgb + g, 0, 1)


def sharpen(img, amt=0.35, sigma=1.0):
    return np.clip(img + amt * (img - cc.blur(img, sigma)), 0, 1)


# ----------------------------------------------------------------------------- paper shots


def paper_frame(f):
    for sh in ("A", "B1", "B2", "B3"):
        s = cc.SHOT[sh]
        if s["f0"] <= f < s["f0"] + s["n"]:
            break
    path = os.path.join(cc.TMP, "frames", sh, f"f_{f:04d}.png")
    a = load(path)[..., :3]
    if a.shape[1] != cc.W:
        a = sharpen(resize(a, cc.W, cc.H), 0.45, 0.9)
    t = (f - s["f0"]) / cc.FPS
    x = grade(a, warm=1.0, contrast=1.06, vig=0.30)
    if sh == "A":
        # true black at the start; the lamp brings the picture up (render) — keep the first frames at black
        k = cc.ease((t - 0.05) / 0.9)
        x = x * k
    return finish(x, f, 0.0065)


# ----------------------------------------------------------------------------- sequence C assets


class Assets:
    def __init__(self):
        self.K = load(os.path.join(STAGES, "sketch.png"))[..., :3]
        self.P = load(os.path.join(STAGES, "paper_blank.png"))[..., :3]
        self.CL = load(os.path.join(STAGES, "clay.png"))
        self.MT = load(os.path.join(STAGES, "material.png"))
        self.D0 = load(os.path.join(STAGES, "dusk_off.png"))[..., :3]
        self.D1 = load(os.path.join(STAGES, "dusk_on.png"))[..., :3]
        m = load(os.path.join(STAGES, "masks.png"))
        self.hz = m[..., 0] * 220.0
        self.cov = m[..., 3]
        self.H, self.W = self.K.shape[:2]
        lines = cc.load_json(os.path.join(cc.TMP, "lines", "tower_lines.json"))
        self.meta = lines["meta"]
        self.L = linework(lines, self.W, self.H)
        self.sheets = make_sheets()


def linework(lines, W, H, ss=2):
    """Clean, exact line render of the projected model edges (the 'CAD' stage), anti-aliased."""
    im = Image.new("L", (W * ss, H * ss), 0)
    dr = ImageDraw.Draw(im)
    widths = {"plate": 1.5, "corner": 1.6, "sil_exact": 2.2, "base": 2.2, "context": 1.3, "lowrise": 1.2,
              "horizon": 1.0, "shore": 1.3}
    vals = {"plate": 235, "corner": 235, "sil_exact": 255, "base": 255, "context": 150, "lowrise": 120,
            "horizon": 90, "shore": 150}
    for l in lines["lines"]:
        c = l["cls"]
        if c not in widths:
            continue
        pts = [(u * W * ss, (1 - v) * H * ss) for u, v in l["pts"]]
        if c == "plate":
            pts = pts  # exact visible edge
        dr.line(pts, fill=vals[c], width=max(1, int(round(widths[c] * ss))), joint="curve")
    a = np.asarray(im, np.float32) / 255.0
    a = cc.downsample(a, ss)
    return a


def make_sheets():
    """Two translucent tracing sheets for the parallax layers: the plan (from shot B1's graphite maps) and a
    hand-drawn front elevation of the tower (strokes.py style, from the plate extents in tower_lines)."""
    import raster
    import strokes as stk

    out = {}
    # plan: graphite coverage of B1's maps, everything drawn
    cov = load(os.path.join(cc.TMP, "maps", "B1_cov.png"))[..., :3]
    g = 1 - np.prod(1 - cov, axis=2)
    g = cc.downsample(g, 3)
    out["plan"] = g
    # elevation: plates as horizontal lines, profile lines, ground line, a few dimension ticks
    lines = cc.load_json(os.path.join(cc.TMP, "lines", "tower_lines.json"))
    elev = lines["meta"]["elevation"]
    rng = np.random.default_rng(5)
    sc = 0.5  # mm per metre (1:2000)
    W_mm, H_mm = 90.0, 130.0
    ox, oy = W_mm / 2, 12.0
    ss = []
    st_plate = stk.Style(pressure=0.55, width=0.22, speed=80, over=(0.4, 0.8), wobble=0.03, dark=0.9)
    st_out = stk.Style(pressure=0.8, width=0.3, speed=60, over=(0.8, 1.5), wobble=0.04, dark=1.05)
    for z, x0, x1 in elev:
        ss.append(stk.hand_stroke([(ox + x0 * sc, oy + z * sc), (ox + x1 * sc, oy + z * sc)], 0, st_plate, rng))
    left = [(ox + e[1] * sc, oy + e[0] * sc) for e in elev]
    right = [(ox + e[2] * sc, oy + e[0] * sc) for e in elev]
    ss.append(stk.hand_stroke(left, 0, st_out, rng))
    ss.append(stk.hand_stroke(right, 0, st_out, rng))
    ss.append(stk.hand_stroke([(6.0, oy), (W_mm - 6.0, oy)], 0, st_out, rng))
    for z in (0, 50, 100, 150, 200):
        ss.append(stk.hand_stroke([(W_mm - 14.0, oy + z * sc), (W_mm - 10.0, oy + z * sc)], 0, st_plate, rng))
    ss.append(stk.hand_stroke([(W_mm - 12.0, oy - 2), (W_mm - 12.0, oy + 202 * sc)], 0, st_plate, rng))
    ppmm = 14.0
    rect = (0.0, 0.0, W_mm, H_mm)
    Hh, Ww = int(H_mm * ppmm), int(W_mm * ppmm)
    L = raster.Layers(Hh, Ww)
    tooth = np.full((Hh, Ww), 0.6, np.float32)
    packed = stk.pack(ss)
    for i, s in enumerate(packed):
        raster.raster_stroke(L, tooth, s, rect, ppmm, i, t_override=0.0)
    out["elev"] = 1 - np.prod(1 - L.C, axis=0)
    return out


# ----------------------------------------------------------------------------- sequence C


def over(fg_rgba, bg):
    a = fg_rgba[..., 3:4]
    return fg_rgba[..., :3] * a + bg * (1 - a)  # PNG alpha is straight


def band(x, front, width):
    """1 below the front, 0 above, smooth over `width`."""
    return cc.smoothstep(front + width * 0.5, front - width * 0.5, x)


def c_composite(A, k):
    """Composite C-local frame k (0..143) at stage resolution (2304x1296), before the camera transform."""
    Hh, Ww = A.H, A.W
    yy, xx = np.mgrid[0:Hh, 0:Ww].astype(np.float32)
    u = xx / Ww
    v = 1 - yy / Hh
    t = k / cc.FPS
    noise = A.noise
    # stage images
    S0 = A.K
    S1 = A.P * (1 - 0.82 * A.L[..., None]) + np.array([0.0, 0.0, 0.0]) * A.L[..., None]
    S2 = over(A.CL, A.P) * (1 - 0.30 * A.L[..., None])
    S3 = over(A.MT, A.P) * (1 - 0.10 * A.L[..., None])
    # 0 -> 1 : rising front in screen height (with an organic edge), frames 6-28
    f01 = -0.15 + 1.35 * cc.ease((k - 6) / 22)
    m01 = band(v + 0.025 * noise, f01, 0.10)
    # 1 -> 2 : the clay rises with the building's height, frames 24-50
    h12 = -15 + 260 * cc.ease((k - 24) / 26)
    geo = A.cov
    m12g = band(A.hz, h12, 14.0) * geo
    m12 = np.maximum(m12g, cc.ease((k - 50) / 10) * (1 - geo) * 0)  # background stays paper
    # 2 -> 3 : diagonal wipe from the light side (left), frames 46-68
    s = 0.78 * u + 0.22 * (1 - v)
    f23 = -0.25 + 1.5 * cc.ease((k - 46) / 22)
    m23 = band(s + 0.02 * noise, f23, 0.22)
    # 3 -> 4 : the world opens from the horizon line, frames 64-90; interiors on floor by floor 74-100
    vh = (A.meta["horizon_v"])
    r34 = -0.16 + 1.42 * cc.ease((k - 64) / 26)
    m34 = band(np.abs(v - vh) * 1.3 + 0.03 * noise, r34, 0.22)
    hl = -10 + 240 * cc.ease((k - 74) / 26)
    ml = np.where(geo > 0.5, band(A.hz, hl, 10.0), cc.ease((k - 78) / 20))
    S4 = A.D0 * (1 - ml[..., None]) + A.D1 * ml[..., None]
    img = S0
    img = img * (1 - m01[..., None]) + S1 * m01[..., None]
    img = img * (1 - m12[..., None]) + S2 * m12[..., None]
    img = img * (1 - m23[..., None]) + S3 * m23[..., None]
    img = img * (1 - m34[..., None]) + S4 * m34[..., None]
    return img


def travel(k):
    """Camera travel (in units of the near-sheet distance scale) for C-local frame k."""
    t1 = 0.48 * cc.ease(k / 44)
    t2 = 0.14 * (min(max((k - 20) / 100, 0), 1))
    t3 = 0.85 * (max(0.0, (k - 118) / 26)) ** 2.2 if k > 118 else 0.0
    return t1 + t2 + t3


D_BASE, Z0 = 4.0, 0.86


def camera_sample(img, k, extra_blur=0.0):
    """Crop/scale the stage-res composite to the 1920x1080 film frame for the camera travel of frame k."""
    Hh, Ww = img.shape[:2]
    d = travel(k)
    z = Z0 * D_BASE / (D_BASE - d)  # zoom relative to the film frame
    drift = np.array([0.010, -0.006]) * cc.ease(k / 144)  # slight lateral drift (fraction of frame)
    if extra_blur > 0.3:
        img = cc.blur(img, extra_blur)
    ys, xs = np.mgrid[0:cc.H, 0:cc.W].astype(np.float32)
    # film pixel -> normalised film coords -> stage pixels
    fx = (xs + 0.5) / cc.W - 0.5 - drift[0]
    fy = (ys + 0.5) / cc.H - 0.5 - drift[1]
    sx = (fx / (z * cc.OVERSCAN) + 0.5) * Ww - 0.5
    sy = (fy / (z * cc.OVERSCAN) + 0.5) * Hh - 0.5
    return cc.sample_bilinear(img, sx, sy)


def sheets_layer(A, k, base):
    """Composite the tracing sheets (plan, elevation) in front of the film frame with parallax and defocus."""
    d = travel(k)
    out = base
    specs = [
        # name, depth, centre (film frac), width (film frac), rotation (deg), opacity
        ("elev", 0.64, (0.80, 0.46), 0.30, -2.5, 1.0),
        ("plan", 0.55, (0.28, 0.60), 0.62, 3.0, 1.0),
    ]
    for name, D, c, wfrac, rot, op in specs:
        if D - d < 0.06:
            continue
        s = D / (D - d)
        fade = 1 - cc.ease((s - 3.0) / 2.5)  # gone once it fills the lens
        if fade <= 0.01:
            continue
        g = A.sheets[name]
        h, w = g.shape
        # where the sheet sits: centre moves away from the frame centre with the scale
        cx = 0.5 + (c[0] - 0.5) * s
        cy = 0.5 + (c[1] - 0.5) * s
        width_px = wfrac * cc.W * s
        sc_ = width_px / w
        ys, xs = np.mgrid[0:cc.H, 0:cc.W].astype(np.float32)
        px = xs - cx * cc.W
        py = ys - cy * cc.H
        ca, sa = math.cos(math.radians(rot)), math.sin(math.radians(rot))
        lx = (ca * px + sa * py) / sc_ + w / 2
        ly = (-sa * px + ca * py) / sc_ + h / 2
        inside = ((lx >= 0) & (lx < w - 1) & (ly >= 0) & (ly < h - 1)).astype(np.float32)
        gl = cc.sample_bilinear(g, lx, ly) * inside
        # soft sheet edge
        edge = np.minimum(np.minimum(lx, w - 1 - lx), np.minimum(ly, h - 1 - ly)) * sc_
        inside = np.clip(edge / 3.0, 0, 1) * inside
        defocus = 2.2 * (1.0 / (D - d) - 1.0 / (D_BASE - d)) * 4.0
        sheet_a = (0.22 * inside + 0.70 * gl) * op * fade
        sheet_c = 0.86 * np.array([1.0, 0.96, 0.9], np.float32)
        col = sheet_c * (1 - gl[..., None]) + 0.14 * gl[..., None]
        prem = col * sheet_a[..., None]
        if defocus > 0.5:
            prem = cc.blur(prem, defocus)
            sheet_a = cc.blur(sheet_a, defocus)
        out = prem + out * (1 - sheet_a[..., None])
    return out


def c_frame(A, k, f):
    img = c_composite(A, k)
    blur = 0.0
    if k >= 120:
        blur = 26.0 * cc.ease((k - 120) / 18) ** 1.3
    film = camera_sample(img, k, blur)
    if k < 60:
        film = sheets_layer(A, k, film)
    x = grade(film, warm=1.0, contrast=1.04, vig=0.26)
    # handoff: abstraction -> uniform warm graphite
    if k >= 116:
        e = cc.ease((k - 116) / 22)
        lum = x.mean(axis=2, keepdims=True)
        x = x * (1 - 0.55 * e) + lum * 0.55 * e * 0  # desaturate a little
        x = x * (1 - e) ** 1.2 + HAND * (1 - (1 - e) ** 1.2)
        # faint memory of the lines on the dark field, low contrast, then gone
        lines = camera_sample(A.L[..., None].repeat(3, axis=2), k, 2.0)
        lw = 0.045 * math.sin(math.pi * min(1.0, max(0.0, (k - 124) / 14)))
        x = x + lw * lines
    gamt = 0.0060 * (1 - cc.ease((k - 122) / 14))
    x = finish(x, f, gamt)
    if k >= 138:
        x = np.broadcast_to(HAND, x.shape).copy()
    return x


# ----------------------------------------------------------------------------- main


def main():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    fr = (0, cc.NFRAMES, 1)
    for i, x in enumerate(a):
        if x == "--frames":
            p_, q_ = a[i + 1].split(":")[:2]
            st_ = int(a[i + 1].split(":")[2]) if a[i + 1].count(":") == 2 else 1
            fr = (int(p_), int(q_), st_)
    A = None
    for f in range(*fr):
        if f < cc.SHOT["C"]["f0"]:
            img = paper_frame(f)
        else:
            if A is None:
                A = Assets()
                rng = np.random.default_rng(4)
                A.noise = cc.upsample_to(rng.normal(0, 1, (A.H // 64 + 2, A.W // 64 + 2)).astype(np.float32), A.H, A.W)
            img = c_frame(A, f - cc.SHOT["C"]["f0"], f)
        save8(os.path.join(FINAL, f"f_{f:04d}.png"), img)
        print("frame", f, flush=True)


if __name__ == "__main__":
    main()
