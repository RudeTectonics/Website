#!/usr/bin/env python3
"""
notebook.py -- the architect's graphite notebook page of the Meridian tower, its drawing animation, and the
"graphite -> luminous lines -> real view" transition.

Everything is procedural and reproducible from --seed.  The tower is never drawn as a CAD projection: every input
polyline becomes several hand strokes (low-frequency wobble, overshoot past the ends, 2-3 offset passes, pressure
tapering, lifted segments, accents), and that hand jitter is applied IN 3D (offsets measured in metres, scaled so they
read as pencil-sized pixel offsets in the sketch view).  Because of that the same strokes can be re-projected through
any camera and stay coherent -- which is what the transition does, and what sketch3d.json exports for WebGL.

    python notebook.py \
        --lines   .../prod/build/meridian_lines.json \
        --cameras .../prod/build/cameras.json \
        --out     .../prod/notebook \
        [--arrival-image render_1920x1080.png] [--seed 7] [--only page|anim|transition|all] [--workers 4]

Outputs (in --out):
    page_final.png            2400x3600 finished notebook page
    lines_white.png           2400x3600 RGBA, the page drawing as white lines on transparent
    page/page_%04d.jpg        104 frames 1600x2400: the page being drawn (last frame == page_final)
    pen.json                  per page frame: pencil tip {x,y (page-normalised, y down), pressure, down}
    transition/tr_%04d.jpg    96 frames 1920x1080: page -> luminous lines -> camera move -> arrival render
    transition.mp4 / .webm    (if ffmpeg exists)
    arrival_lines.png         1920x1080 RGBA, tower strokes through arrival_cam, white on transparent
    sketch3d.json             hand strokes as 3D world polylines (+kind, weight, order, pressure)
    review.jpg                contact sheet

--only page renders page_final/lines_white/sketch3d only; "anim" adds the page frames + pen.json (page_final is the
last anim frame, so "anim" implies "page"); "transition" needs page_final.png already present (or renders it).

Rendering model: strokes are resampled in screen space and stamped as soft discs into a 2x supersampled float
"graphite density" canvas (weight normalised so a stroke's centreline density == its pressure*weight); the canvas is
box-downsampled and tone-mapped against a paper-tooth texture (light pressure only catches the tooth peaks), then
multiplied onto the paper in graphite colour (40,40,44).  The paper is aged yellow tracing paper (cloudy fibre formation,
burnt edges, tide-mark stains, the ghost of a sheet underneath).  White-pencil / chalk highlights (lit fin edges,
crown, base arches) live on a separate canvas that sits on the tooth peaks and is laid over the graphite; they are
drawn last in the animation and export to sketch3d.json with layer "white".  The animation accumulates into that same canvas, so the
final animation frame is exactly the finished page.
"""
import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from scipy import ndimage
from scipy.interpolate import splprep, splev

PAGE_W, PAGE_H = 2400, 3600
SS = 2                                  # supersampling of the graphite canvas
GRAPHITE = np.array([40, 40, 44], np.float32) / 255.0
PAPER = np.array([224, 198, 152], np.float32) / 255.0
CHALK = np.array([250, 244, 230], np.float32) / 255.0
LIGHT = np.array([0xf4, 0xef, 0xe6], np.float32) / 255.0
DARK = np.array([0x07, 0x08, 0x0a], np.float32) / 255.0
FONT_DIR = "/usr/share/fonts/truetype/dejavu/"
N_PAGE_FRAMES = 104
N_TR_FRAMES = 96
FPS = 24
TR_W, TR_H = 1920, 1080


def log(*a):
    print("[notebook %6.1fs]" % (time.time() - T0), *a, flush=True)


T0 = time.time()


# ----------------------------------------------------------------------------------------------------------------- math
def smoothstep(a, b, x):
    t = np.clip((np.asarray(x, np.float64) - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def sstep(a, b, x):
    return float(smoothstep(a, b, x))


def ease_stroke(t):
    """hand speed profile along a stroke: slow start/end, fast middle"""
    t = np.clip(t, 0.0, 1.0)
    return 0.7 * (t * t * (3 - 2 * t)) + 0.3 * t


def arclen(P):
    d = np.linalg.norm(np.diff(P, axis=0), axis=1)
    return np.concatenate([[0.0], np.cumsum(d)])


def resample(P, n):
    s = arclen(P)
    if s[-1] <= 0:
        return np.repeat(P[:1], n, axis=0)
    t = np.linspace(0, s[-1], n)
    return np.stack([np.interp(t, s, P[:, k]) for k in range(P.shape[1])], -1)


def sub_polyline(P, a, b, n):
    """portion of polyline P between arc fractions a..b (may extend beyond [0,1] linearly), n points"""
    s = arclen(P)
    L = s[-1]
    t = np.linspace(a, b, n) * L
    out = np.stack([np.interp(np.clip(t, 0, L), s, P[:, k]) for k in range(P.shape[1])], -1)
    d0 = (P[1] - P[0]) / max(np.linalg.norm(P[1] - P[0]), 1e-9)
    d1 = (P[-1] - P[-2]) / max(np.linalg.norm(P[-1] - P[-2]), 1e-9)
    lo = t < 0
    hi = t > L
    out[lo] = P[0] + d0 * t[lo, None]
    out[hi] = P[-1] + d1 * (t[hi, None] - L)
    return out


def bezier(p0, p1, p2, p3, n=60):
    t = np.linspace(0, 1, n)[:, None]
    p0, p1, p2, p3 = (np.asarray(p, float) for p in (p0, p1, p2, p3))
    return (1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t * t * p2 + t ** 3 * p3


def noise1(rng, n, freqs, amps):
    """smooth 1D noise on u in [0,1] sampled at n points: sum of random-phase sinusoids"""
    u = np.linspace(0, 1, n)
    out = np.zeros(n)
    for f, a in zip(freqs, amps):
        ff = f * rng.uniform(0.7, 1.3)
        out += a * np.sin(2 * np.pi * (ff * u + rng.uniform()))
    return out


def fbm2(rng, h, w, sigmas, amps):
    out = np.zeros((h, w), np.float32)
    for s, a in zip(sigmas, amps):
        n = rng.standard_normal((h, w)).astype(np.float32)
        if s > 0:
            n = ndimage.gaussian_filter(n, s, mode="wrap")
        n /= n.std() + 1e-9
        out += a * n
    return out


# --------------------------------------------------------------------------------------------------------------- camera
class Cam:
    """Blender-style pinhole: looks from eye to target, world up +z.  proj() returns tangent-plane coords (x/d, y/d)."""

    def __init__(self, eye, target, lens=24.0, sensor=36.0):
        self.eye = np.asarray(eye, np.float64)
        self.target = np.asarray(target, np.float64)
        f = self.target - self.eye
        self.f = f / np.linalg.norm(f)
        r = np.cross(self.f, [0, 0, 1.0])
        self.r = r / np.linalg.norm(r)
        self.u = np.cross(self.r, self.f)
        self.k = lens / sensor             # focal length in image widths

    def proj(self, P):
        q = np.asarray(P) - self.eye
        d = q @ self.f
        dd = np.where(np.abs(d) < 1e-6, 1e-6, d)
        return np.stack([(q @ self.r) / dd, (q @ self.u) / dd], -1), d


class ScreenMap:
    """cam + 2D placement: screen_px = (ox + S*tx, oy - S*ty)"""

    def __init__(self, cam, S, ox, oy):
        self.cam, self.S, self.ox, self.oy = cam, S, ox, oy

    def __call__(self, P):
        t, d = self.cam.proj(P)
        return np.stack([self.ox + self.S * t[:, 0], self.oy - self.S * t[:, 1]], -1), d


# --------------------------------------------------------------------------------------------------------------- stroke
class Stroke:
    __slots__ = ("pts", "pres", "width", "weight", "kind", "phase", "order", "is3d", "layer", "keep", "new", "lum",
                 "zrank", "samples", "start", "dur", "seed")

    def __init__(self, pts, pres, width, weight, kind, phase, is3d, layer="main", keep=False, new=False, lum=1.0):
        self.pts = np.asarray(pts, np.float64)
        self.pres = np.asarray(pres, np.float64)
        self.width = float(width)            # page px (at 2400 wide) at full pressure
        self.weight = float(weight)          # darkness scale
        self.kind, self.phase, self.is3d = kind, phase, is3d
        self.layer, self.keep, self.new, self.lum = layer, keep, new, lum
        self.order = 0
        self.zrank = 0.5
        self.samples = None


def pressure_profile(rng, n, tin=(0.04, 0.12), tout=(0.08, 0.22), var=0.18, lifts=0.0, base=1.0, flick=False):
    u = np.linspace(0, 1, n)
    a = rng.uniform(*tin)
    b = rng.uniform(*tout)
    p = smoothstep(0, a, u) * (1 - smoothstep(1 - b, 1, u))
    if flick:  # quick hatch: lands firm, flicks off
        p = smoothstep(0, a * 0.5, u) * (1 - smoothstep(0.45, 1.0, u)) ** 0.8
    p = p * (1 + var * noise1(rng, n, [1.3, 3.7, 9.0], [0.6, 0.3, 0.15]))
    if lifts > 0:
        k = rng.poisson(lifts)
        for _ in range(k):
            c = rng.uniform(0.15, 0.85)
            w = rng.uniform(0.008, 0.035)
            depth = rng.uniform(0.75, 1.0)
            p *= 1 - depth * np.exp(-((u - c) / w) ** 8)
    return np.clip(p * base, 0, 1.3)


def wobble2(rng, n, amp, bow=0.0):
    """low-frequency hand wobble, (n,2) in px; amp is the main amplitude"""
    u = np.linspace(0, 1, n)
    ox = noise1(rng, n, [0.6, 1.7, 4.5, 23.0], [amp, amp * 0.45, amp * 0.18, amp * 0.06])
    oy = noise1(rng, n, [0.6, 1.7, 4.5, 23.0], [amp, amp * 0.45, amp * 0.18, amp * 0.06])
    if bow:
        b = bow * 4 * u * (1 - u) * rng.choice([-1, 1])
        return np.stack([ox, oy], -1), b
    return np.stack([ox, oy], -1), np.zeros(n)


# ======================================================================================================================
class Notebook:
    def __init__(self, lines_path, cams_path, seed):
        self.seed = seed
        d = json.load(open(lines_path))
        self.meta = {k: v for k, v in d.items() if k != "lines"}
        L = [np.asarray(l, np.float64) for l in d["lines"]]
        self.fins = [l for l in L if len(l) > 60]
        self.rings = [l for l in L if len(l) <= 60]
        self.height = float(d.get("height", 440.0))
        C = json.load(open(cams_path))
        cs, ca = C["sketch_cam"], C["arrival_cam"]
        self.cam_s = Cam(cs["eye"], cs["target"], cs["lens_mm"], cs["sensor_width_mm"])
        self.cam_a = Cam(ca["eye"], ca["target"], ca["lens_mm"], ca["sensor_width_mm"])
        F = np.stack(self.fins)
        self.axis = F[:, 0, :2].mean(0) * 0 + F[:, :, :2].reshape(-1, 2).mean(0)
        self.fit_page()
        self.strokes = []
        self.texts = []
        self.smudges = []     # (x, y, sx, sy, angle, density) page px

    # ---------------------------------------------------------------------------------------------------- page fit
    def fit_page(self):
        allp = np.concatenate(self.fins + self.rings)
        t, _ = self.cam_s.proj(allp)
        tx0, tx1 = t[:, 0].min(), t[:, 0].max()
        ty0, ty1 = t[:, 1].min(), t[:, 1].max()
        S = 0.64 * PAGE_H / (ty1 - ty0)
        ox = 0.575 * PAGE_W - S * 0.5 * (tx0 + tx1)
        oy = 0.135 * PAGE_H + S * ty1
        self.pmap = ScreenMap(self.cam_s, S, ox, oy)
        self.S_page = S
        q, _ = self.pmap(allp)
        self.tbox = (q[:, 0].min(), q[:, 1].min(), q[:, 0].max(), q[:, 1].max())
        log("page fit: S=%.0f tower box %s" % (S, np.round(self.tbox)))

    def m_per_px(self, P):
        """metres per page pixel at the depth of each point (sketch cam)"""
        _, d = self.cam_s.proj(P)
        return np.maximum(d, 5.0) / self.S_page

    def page_of(self, P):
        return self.pmap(P)[0]

    # -------------------------------------------------------------------------------------------------- stroke makers
    def hand3(self, base, rng, weight, width, kind, phase, wob=1.4, off=0.0, over=(0.03, 0.08), seg=(0, 1),
              n=None, pres_kw=None, vis=None, bow=1.5, **kw):
        """3D hand stroke along base polyline (world).  wob/off/bow in page px, applied in 3D."""
        L3 = arclen(base)[-1]
        if n is None:
            plen = arclen(self.page_of(base))[-1]
            n = int(np.clip(plen / 6, 12, 420))
        a = seg[0] - (rng.uniform(*over) if seg[0] <= 0.001 else rng.uniform(0.005, 0.03))
        b = seg[1] + (rng.uniform(*over) if seg[1] >= 0.999 else rng.uniform(0.005, 0.03))
        P = sub_polyline(base, a, b, n)
        w2, bw = wobble2(rng, n, wob, bow)
        # bow perpendicular to the stroke direction in page space
        q = self.page_of(P)
        dq = q[-1] - q[0]
        nrm = np.array([-dq[1], dq[0]]) / max(np.linalg.norm(dq), 1e-6)
        ang = rng.uniform(0, 2 * np.pi)
        o2 = w2 + bw[:, None] * nrm[None, :] + off * np.array([np.cos(ang), np.sin(ang)])[None, :]
        mpp = self.m_per_px(P)[:, None]
        # page x -> cam right, page y (down) -> -cam up
        P = P + mpp * (o2[:, :1] * self.cam_s.r[None, :] - o2[:, 1:] * self.cam_s.u[None, :])
        pk = dict(lifts=0.0)
        if pres_kw:
            pk.update(pres_kw)
        pres = pressure_profile(rng, n, **pk)
        if vis is not None:
            pres = pres * vis(P)
        s = Stroke(P, pres, width, weight, kind, phase, True, **kw)
        self.strokes.append(s)
        return s

    def hand2(self, base, rng, weight, width, kind, phase, wob=1.0, off=0.0, over=(0.03, 0.08), n=None,
              pres_kw=None, bow=1.0, closed=False, **kw):
        base = np.asarray(base, np.float64)
        plen = arclen(base)[-1]
        if n is None:
            n = int(np.clip(plen / 4, 6, 600))
        P = sub_polyline(base, -rng.uniform(*over), 1 + rng.uniform(*over), n)
        w2, bw = wobble2(rng, n, wob, bow)
        dq = P[-1] - P[0]
        if np.linalg.norm(dq) < 1e-6:
            nrm = np.array([0, 1.0])
        else:
            nrm = np.array([-dq[1], dq[0]]) / np.linalg.norm(dq)
        ang = rng.uniform(0, 2 * np.pi)
        P = P + w2 + bw[:, None] * nrm[None] + off * np.array([np.cos(ang), np.sin(ang)])[None]
        pk = dict(lifts=0.0)
        if pres_kw:
            pk.update(pres_kw)
        pres = pressure_profile(rng, n, **pk)
        s = Stroke(P, pres, width, weight, kind, phase, False, **kw)
        self.strokes.append(s)
        return s

    # ---------------------------------------------------------------------------------------------- visibility helpers
    def outward(self, P):
        o = P.copy()
        o[:, :2] -= self.axis
        o[:, 2] = 0
        return o / np.maximum(np.linalg.norm(o, axis=1, keepdims=True), 1e-6)

    def facing(self, P):
        """1 for surface points facing the sketch camera, ~0.4 for the far side (drawn lighter)"""
        v = self.cam_s.eye - P
        v /= np.linalg.norm(v, axis=1, keepdims=True)
        c = np.sum(self.outward(P) * v, axis=1)
        return 0.42 + 0.58 * smoothstep(-0.25, 0.2, c)

    # ======================================================================================================== CONTENT
    def build(self):
        rng = np.random.default_rng(self.seed)
        self.build_construction(np.random.default_rng(rng.integers(1 << 30)))
        self.build_fins(np.random.default_rng(rng.integers(1 << 30)))
        self.build_rings(np.random.default_rng(rng.integers(1 << 30)))
        self.build_hatching(np.random.default_rng(rng.integers(1 << 30)))
        self.build_studies(np.random.default_rng(rng.integers(1 << 30)))
        self.build_notes(np.random.default_rng(rng.integers(1 << 30)))
        self.build_extra_studies(np.random.default_rng(rng.integers(1 << 30)))
        self.build_highlights(np.random.default_rng(rng.integers(1 << 30)))
        self.build_transition_extras(np.random.default_rng(rng.integers(1 << 30)))
        log("strokes: %d (3d %d), texts %d" % (len(self.strokes), sum(s.is3d for s in self.strokes), len(self.texts)))

    # ---------------------------------------------------------------------------------------------- construction
    def build_construction(self, rng):
        cs = self.cam_s
        H = self.height
        ax = np.array([self.axis[0], self.axis[1], 0.0])
        # principal horizontal directions of the site (lobe axis at the base and its perpendicular)
        F = np.stack(self.fins)
        lobe = F[1, 0, :2] - self.axis
        a0 = math.atan2(lobe[1], lobe[0]) + 0.35
        d1 = np.array([math.cos(a0), math.sin(a0), 0])
        d2 = np.array([-math.sin(a0), math.cos(a0), 0])
        self.site_dirs = (d1, d2)
        # vanishing points (page px)
        self.vps = []
        for d in (d1, d2, -d1, -d2):
            t, dep = cs.proj(cs.eye[None] + d[None] * 1e5)
            if dep[0] > 0:
                self.vps.append(np.array([self.pmap.ox + self.pmap.S * t[0, 0], self.pmap.oy - self.pmap.S * t[0, 1]]))
        log("vanishing points (page px):", [np.round(v) for v in self.vps])
        w = 1.9
        # horizon: a far circle at eye height, spanning the view
        fa = math.atan2(cs.f[1], cs.f[0])
        for k in range(2):
            th = np.linspace(fa - 0.95, fa + 0.95, 90) + rng.uniform(-0.05, 0.05)
            R = 2.0e4
            hz = np.stack([cs.eye[0] + R * np.cos(th), cs.eye[1] + R * np.sin(th), np.full_like(th, cs.eye[2])], -1)
            s = self.hand3(hz, rng, 0.26 if k == 0 else 0.16, w, "construction", 0, wob=1.0, off=2.5 * k, n=160,
                           pres_kw=dict(lifts=2.0, tin=(0.0, 0.02), tout=(0.0, 0.03)), keep=(k == 0), bow=1.5)
            s.zrank = 0.0
        # ground plane lines through the base towards the two vanishing points (long, run off the page)
        for d, e in ((d1, d2), (d2, d1)):
            for off in (-62, 62):
                c = ax + e * off
                ln = np.stack([c - d * 380, c + d * 520])
                s = self.hand3(resample(ln, 60), rng, 0.2, w, "construction", 0, wob=1.2, n=90,
                               pres_kw=dict(lifts=1.5), keep=(off > 0 and d is d1))
        # crown and mid-height rays to the vanishing points
        for z, kk in ((H - 2, 0.16), (H * 0.6, 0.12), (24.0, 0.14)):
            c = np.array([self.axis[0], self.axis[1], z])
            for d in (d1, d2):
                ln = np.stack([c - d * 260, c + d * 340])
                self.hand3(resample(ln, 50), rng, kk, w * 0.9, "construction", 0, wob=1.0, n=80,
                           pres_kw=dict(lifts=1.0))
        # central axis (overshoots crown and ground) and the envelope verticals
        axl = np.stack([ax + [0, 0, -40], ax + [0, 0, H + 70]])
        self.hand3(resample(axl, 60), rng, 0.24, w, "construction", 0, wob=0.8, n=120, pres_kw=dict(lifts=2.0),
                   keep=True)
        for sgn in (-1, 1):
            c = ax + cs.r * sgn * 62
            ln = np.stack([c + [0, 0, -25], c + [0, 0, H * 0.82]])
            self.hand3(resample(ln, 40), rng, 0.13, w * 0.9, "construction", 0, wob=1.4, n=100,
                       pres_kw=dict(lifts=2.5))
        # plinth square at the ground, corners overshooting
        R0 = 70
        corners = [ax + R0 * (sx * d1 + sy * d2) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        for i in range(4):
            ln = np.stack([corners[i], corners[(i + 1) % 4]])
            self.hand3(resample(ln, 20), rng, 0.2, w, "construction", 0, wob=0.8, n=40, over=(0.08, 0.18))

    # ---------------------------------------------------------------------------------------------------- fins
    def build_fins(self, rng):
        F = self.fins
        cs = self.cam_s
        # silhouette: per height index which fin is extreme left/right on the page
        Q = np.stack([self.page_of(f) for f in F])          # (9, 260, 2)
        left = np.argmin(Q[:, :, 0], axis=0)
        right = np.argmax(Q[:, :, 0], axis=0)
        vis = self.facing
        order = np.argsort([Q[i, 120, 0] for i in range(len(F))])
        # ghost lines: an earlier, wider guess of the silhouette, later erased
        for side, idx in ((-1, int(order[0])), (1, int(order[-1]))):
            base = F[idx][20:220].copy()
            push = self.outward(base) * (6 + 10 * np.linspace(1, 0, len(base))[:, None] ** 1.5)
            base = base + push
            s = self.hand3(base, rng, 0.62, 3.0, "fin", 1, wob=2.0, off=3, layer="ghost",
                           pres_kw=dict(lifts=1.0))
            s.zrank = 0.4
        for rank, i in enumerate(order):
            f = F[i]
            # exploratory light pass (1-2 long pieces)
            cuts = [0, 1] if rng.uniform() < 0.5 else [0, rng.uniform(0.45, 0.6), 1]
            for a, b in zip(cuts[:-1], cuts[1:]):
                s = self.hand3(f, rng, 0.2, 2.0, "fin", 1, wob=2.6, off=rng.uniform(4, 9), seg=(a, b),
                               pres_kw=dict(lifts=2.5, var=0.3), vis=vis, bow=3)
            # main pass in 2-3 overlapping pieces (an artist doesn't pull a 2000px curve in one go)
            k = rng.integers(2, 4)
            cuts = np.sort(np.concatenate([[0, 1], rng.uniform(0.2, 0.8, k - 1)]))
            for a, b in zip(cuts[:-1], cuts[1:]):
                self.hand3(f, rng, rng.uniform(0.6, 0.85), 3.5, "fin", 1, wob=1.1, off=rng.uniform(0, 2),
                           seg=(a, b), pres_kw=dict(lifts=0.7, var=0.32), vis=vis, bow=1.2)
            # partial firmer re-statement
            if rng.uniform() < 0.75:
                a = rng.uniform(0.0, 0.45)
                b = min(1.0, a + rng.uniform(0.3, 0.6))
                self.hand3(f, rng, 0.42, 2.6, "fin", 1, wob=1.3, off=rng.uniform(1.5, 3.5), seg=(a, b),
                           pres_kw=dict(lifts=1.0), vis=vis)
        # crown: tangents extended up into the sky on two fins
        for i in (int(order[1]), int(order[-2])):
            f = F[i][-40:]
            d = f[-1] - f[-12]
            d /= np.linalg.norm(d)
            ln = np.stack([f[-1] - d * 10, f[-1] + d * rng.uniform(55, 85)])
            self.hand3(resample(ln, 20), rng, 0.2, 1.8, "construction", 1, wob=0.8, n=40)
        # accents on the silhouette (applied last, "final touches")
        for side, arr in (("L", left), ("R", right)):
            j = 0
            n = len(arr)
            while j < n:
                i = arr[j]
                k = j
                while k < n and arr[k] == i:
                    k += 1
                if k - j > 25:
                    f = F[i]
                    # accent only some ranges: base splay, lower shaft and crown
                    for a, b in ((0, 0.16), (0.16, 0.45), (0.78, 1.0)):
                        lo, hi = max(j / (n - 1), a), min((k - 1) / (n - 1), b)
                        if hi - lo > 0.04 and rng.uniform() < 0.85:
                            self.hand3(f, rng, 1.15, 5.4, "accent", 6, wob=0.7, off=0.6, seg=(lo, hi),
                                       over=(0.01, 0.04), pres_kw=dict(lifts=0.4, var=0.3))
                            # energetic overlapping re-statements: short, quick, slightly off the line
                            for _ in range(int(rng.integers(2, 5))):
                                c = rng.uniform(lo, hi)
                                h_ = rng.uniform(0.04, 0.12)
                                self.hand3(f, rng, rng.uniform(0.45, 0.8), rng.uniform(2.6, 4.0), "accent", 6,
                                           wob=1.6, off=rng.uniform(1.5, 5.0), seg=(max(c - h_, 0), min(c + h_, 1)),
                                           over=(0.02, 0.06), pres_kw=dict(var=0.35, tin=(0.02, 0.06)), bow=2.5)
                j = k
        # feet: little ground ticks where the fins land
        for f in F:
            p = f[0]
            for _ in range(1):
                ln = np.stack([p - cs.r * rng.uniform(3, 6), p + cs.r * rng.uniform(3, 7)])
                ln[:, 2] = 0
                self.hand3(resample(ln, 6), rng, 0.38, 2.2, "fin", 1, wob=0.5, n=12, over=(0.05, 0.15))

    # ---------------------------------------------------------------------------------------------------- rings
    def build_rings(self, rng):
        for ri, r in enumerate(self.rings):
            z = r[0, 2]
            p = r[:, :2]
            try:
                tck, _ = splprep([np.r_[p[:, 0], p[0, 0]], np.r_[p[:, 1], p[0, 1]]], s=len(p) * 0.6, per=1)
                uu = np.linspace(0, 1, 200, endpoint=False)
                x, y = splev(uu, tck)
            except Exception:
                x, y = p[:, 0], p[:, 1]
            base = np.stack([x, y, np.full_like(x, z)], -1)
            nb = len(base)
            for k in range(2 if rng.uniform() < 0.6 else 1):
                st = rng.integers(nb)
                turns = rng.uniform(1.04, 1.14) if k == 0 else rng.uniform(0.35, 0.7)
                m = int(nb * turns)
                idx = (st + np.arange(m)) % nb
                loop = base[idx]
                s = self.hand3(loop, rng, 0.48 if k == 0 else 0.3, 2.4, "ring", 2, wob=1.0, off=1.5 * k,
                               over=(0.0, 0.01), pres_kw=dict(lifts=1.2), vis=self.facing, bow=0.5)
                s.zrank = z / self.height

    # ---------------------------------------------------------------------------------------------------- hatching
    def build_hatching(self, rng):
        F = np.stack(self.fins)
        cs = self.cam_s
        Z = F[0, :, 2]
        # angular order around the axis
        mid = F[:, 100, :2] - self.axis
        ang = np.arctan2(mid[:, 1], mid[:, 0])
        ordr = list(np.argsort(ang))
        sun = -0.8 * cs.r - 0.25 * cs.f + 0.55 * np.array([0, 0, 1.0])
        self.sun = sun / np.linalg.norm(sun)
        hatches = 0
        for k in range(len(ordr)):
            ia, ib = ordr[k], ordr[(k + 1) % len(ordr)]
            A, B = F[ia], F[ib]
            band_noise = noise1(rng, len(Z), [1.5, 4.0, 9.0], [0.6, 0.35, 0.2])
            z = 10.0 + rng.uniform(0, 4)
            while z < 335:
                j = int(np.searchsorted(Z, z))
                a, b = A[j], B[j]
                dz = (A[min(j + 3, 259)] - A[max(j - 3, 0)])
                n = np.cross(b - a, dz)
                c = 0.5 * (a + b)
                o = c.copy()
                o[:2] -= self.axis
                o[2] = 0
                if n @ o < 0:
                    n = -n
                n /= np.linalg.norm(n) + 1e-9
                view = cs.eye - c
                view /= np.linalg.norm(view)
                lit = n @ self.sun
                facing = n @ view
                pa, pb = self.page_of(np.stack([a, b]))
                wpx = abs(pb[0] - pa[0])
                shade = smoothstep(0.25, -0.55, lit) * smoothstep(0.05, 0.3, facing)
                shade *= 0.55 + 0.6 * (1 - z / 340)          # deepens toward the base
                shade += 0.25 * band_noise[j]
                step_px = 15.0 - 7.0 * min(shade, 1.0) + rng.uniform(-2, 2)
                mpp = self.m_per_px(c[None])[0]
                # convert page-px spacing to metres along this face (vertical)
                if shade > 0.32 and wpx > 9:
                    left, right = (a, b) if pa[0] < pb[0] else (b, a)
                    Lf, Rf = (A, B) if pa[0] < pb[0] else (B, A)
                    slant = 0.95 * np.linalg.norm(right[:2] - left[:2]) * rng.uniform(0.75, 1.15)
                    t0 = rng.uniform(-0.06, 0.1)
                    t1 = rng.uniform(0.86, 1.08)
                    ts = np.linspace(t0, t1, 5)
                    pts = []
                    for t in ts:
                        zz = z + slant * t
                        jj = min(int(np.searchsorted(Z, zz)), 259)
                        pts.append((1 - t) * Lf[jj] + t * Rf[jj] + (1 - t) * 0 + 0)
                    pts = np.array(pts)
                    s = self.hand3(pts, rng, rng.uniform(0.34, 0.55) * min(1.0, 0.6 + shade * 0.5), 2.1, "hatch", 3,
                                   wob=0.5, n=10, over=(0.0, 0.03), pres_kw=dict(flick=True, var=0.15), bow=1.0)
                    s.zrank = z / self.height
                    hatches += 1
                    if shade > 0.85 and z < 170 and rng.uniform() < 0.8:   # cross hatch in the deepest part
                        pts2 = []
                        for t in ts:
                            zz = z + slant * 0.9 * (1 - t)
                            jj = min(int(np.searchsorted(Z, zz)), 259)
                            pts2.append((1 - t) * Lf[jj] + t * Rf[jj])
                        s = self.hand3(np.array(pts2), rng, 0.3, 1.9, "hatch", 3, wob=0.5, n=10, over=(0.0, 0.03),
                                       pres_kw=dict(flick=True), bow=1.0)
                        s.zrank = z / self.height
                        hatches += 1
                z += step_px * mpp * rng.uniform(0.85, 1.15)
        # cast shadow on the ground: horizontal strokes on z=0, right of the base
        sd = -self.sun.copy()
        sd[2] = 0
        sd /= np.linalg.norm(sd)
        g = cs.r.copy()
        g[2] = 0
        g /= np.linalg.norm(g)
        h = np.cross([0, 0, 1.0], g)
        c0 = np.array([self.axis[0], self.axis[1], 0.0])
        Ls, rad = 150.0, 42.0
        off = -35.0
        while off < 160:
            xs = np.linspace(-40, 300, 340)
            P = c0[None] + h[None] * off + g[None] * xs[:, None]
            rel = P - c0
            t = np.clip(rel @ sd, 0, Ls)
            dist = np.linalg.norm(rel - t[:, None] * sd[None], axis=1)
            inside = dist < rad * (1 - 0.55 * t / Ls)
            # spacing of rows measured on the page (the ground is strongly foreshortened from 25 m up)
            pa, pb = self.page_of(np.stack([c0 + h * off, c0 + h * (off + 1.0)]))
            dpx = max(abs(pb[1] - pa[1]), 0.05)
            step = rng.uniform(6.5, 11.0) / dpx
            fade = 1 - np.clip((off + 35) / 195, 0, 1)
            if inside.sum() >= 3 and rng.uniform() < 0.45 + 0.55 * fade:
                ii = np.where(inside)[0]
                x0_, x1_ = xs[ii[0]], xs[ii[-1]]
                # one to three pieces, uneven lengths, slightly tilted
                npc = rng.choice([1, 1, 2, 3])
                cuts = np.sort(rng.uniform(0, 1, npc - 1))
                edges = np.r_[0, cuts, 1]
                for e0, e1 in zip(edges[:-1], edges[1:]):
                    if rng.uniform() < 0.15:
                        continue
                    xa = x0_ + (x1_ - x0_) * e0 + rng.uniform(-6, 4)
                    xb = x0_ + (x1_ - x0_) * e1 + rng.uniform(-12, 2) * (1 + 2 * (1 - fade))
                    tilt = rng.normal(0, 0.6)
                    seg = np.stack([c0 + h * off + g * xa, c0 + h * (off + tilt) + g * xb])
                    s = self.hand3(resample(seg, 6), rng, rng.uniform(0.25, 0.45) * (0.45 + 0.55 * fade), 2.0,
                                   "hatch", 3, wob=0.8, n=14, over=(0.0, 0.04), pres_kw=dict(flick=True), bow=1.5)
                    s.zrank = 0.0
            off += step
        # graphite smudges: base shadow, the shaded side of the shaft, the valley under the arches
        x0, y0, x1, y1 = self.tbox
        base_pg = self.page_of(c0[None] + g[None] * 60)[0]
        self.smudges += [(base_pg[0] + 20, base_pg[1] + 6, 170, 26, -0.03, 0.13),
                         (base_pg[0] - 70, base_pg[1] - 10, 90, 18, 0.0, 0.08)]
        for zz, dens in ((50, 0.10), (120, 0.08), (200, 0.05)):
            p = c0 + np.array([0, 0, zz]) + g * 26
            q = self.page_of(p[None])[0]
            self.smudges.append((q[0], q[1], 26, 150, 0.1, dens))
        log("hatches:", hatches)

    # ---------------------------------------------------------------------------------------------------- studies
    def build_studies(self, rng):
        F = np.stack(self.fins)
        # ---- plan of the trefoil, three heights overlaid (the twist) -- top left
        pc = np.array([470.0, 640.0])
        sc = 4.3
        def plan_xy(p):
            return np.stack([pc[0] + (p[:, 0] - self.axis[0]) * sc, pc[1] - (p[:, 1] - self.axis[1]) * sc], -1)
        rings = self.rings
        for ri, wgt, wd in ((0, 0.78, 3.0), (6, 0.32, 2.2), (13, 0.45, 2.4)):
            r = rings[ri]
            p = r[:, :2]
            tck, _ = splprep([np.r_[p[:, 0], p[0, 0]], np.r_[p[:, 1], p[0, 1]]], s=len(p) * 0.6, per=1)
            x, y = splev(np.linspace(0, 1, 160, endpoint=False), tck)
            st = rng.integers(160)
            idx = (st + np.arange(int(160 * rng.uniform(1.03, 1.1)))) % 160
            loop = plan_xy(np.stack([x, y], -1)[idx])
            self.hand2(loop, rng, wgt, wd, "study", 4, wob=1.2, over=(0, 0.01), pres_kw=dict(lifts=0.8))
            if ri == 0:
                self.hand2(loop[: len(loop) // 2], rng, 0.35, 2.0, "study", 4, wob=1.6, off=3)
        # fin ticks at ground level and the splayed feet
        jlow = 14
        for i in range(9):
            a = plan_xy(F[i, jlow:jlow + 1, :2])[0]
            b = plan_xy(F[i, 0:1, :2])[0]
            d = (a - pc) / np.linalg.norm(a - pc)
            self.hand2(np.stack([a - d * 10, a + d * 24]), rng, 0.85, 3.0, "study", 4, wob=0.4, n=10)
            self.hand2(np.stack([a, b]), rng, 0.3, 2.0, "study", 4, wob=0.8, n=16)
        # centre cross and a light circumscribing circle
        for d in ((1, 0), (0, 1)):
            d = np.array(d, float)
            self.hand2(np.stack([pc - d * 300, pc + d * 300]), rng, 0.16, 1.8, "study", 4, wob=1.0, n=40,
                       pres_kw=dict(lifts=1.5))
        th = np.linspace(0, 2 * np.pi * 1.05, 120) + rng.uniform(0, 6)
        circ = pc + 250 * np.stack([np.cos(th), np.sin(th)], -1)
        self.hand2(circ, rng, 0.15, 1.8, "study", 4, wob=2.0, pres_kw=dict(lifts=2))
        # twist arc with arrow
        th = np.linspace(np.radians(-30), np.radians(-148), 50)
        arc = pc + 285 * np.stack([np.cos(th), np.sin(th)], -1)
        self.hand2(arc, rng, 0.62, 2.4, "study", 4, wob=0.8, over=(0.0, 0.02))
        tip = arc[-1]
        tdir = arc[-1] - arc[-4]
        tdir /= np.linalg.norm(tdir)
        nrm = np.array([-tdir[1], tdir[0]])
        for sgn in (-1, 1):
            self.hand2(np.stack([tip, tip - tdir * 26 + sgn * nrm * 12]), rng, 0.7, 2.4, "study", 4, wob=0.3, n=8)
        self.text("118°", pc + np.array([-215, -300]), 34, rng, angle=8, phase=4)
        self.text("PLAN  +24 / +176 / +351", pc + np.array([-250, 330]), 28, rng, angle=-1.5, phase=4)
        self.hand2(np.stack([pc + [-252, 352], pc + [90, 349]]), rng, 0.5, 2.0, "study", 4, wob=0.6, n=30)
        # north arrow
        na = pc + np.array([330, -200])
        self.hand2(np.stack([na + [0, 70], na + [0, -70]]), rng, 0.75, 2.6, "study", 4, wob=0.5, n=20)
        self.hand2(np.stack([na + [-22, -20], na + [0, -78], na + [22, -20]]), rng, 0.75, 2.6, "study", 4,
                   wob=0.4, n=20, over=(0.02, 0.06))
        th = np.linspace(0, 2 * np.pi * 1.08, 60)
        self.hand2(na + 34 * np.stack([np.cos(th), np.sin(th)], -1), rng, 0.3, 2.0, "study", 4, wob=1.0)
        self.text("N", na + np.array([-12, -130]), 40, rng, phase=4)

        # ---- sun-angle diagram -- left, middle
        sc0 = np.array([400.0, 1560.0])
        R = 230
        self.hand2(np.stack([sc0 + [-290, 0], sc0 + [300, 0]]), rng, 0.7, 2.6, "study", 4, wob=0.6, n=40)
        th = np.linspace(np.pi, 0, 80)
        dome = sc0 + R * np.stack([np.cos(th), -np.sin(th)], -1)
        self.hand2(dome, rng, 0.3, 2.0, "study", 4, wob=1.6, pres_kw=dict(lifts=1.5))
        th = np.linspace(np.radians(165), np.radians(15), 60)
        path = sc0 + np.stack([R * 0.92 * np.cos(th), -R * 0.62 * np.sin(th)], -1)
        self.hand2(path, rng, 0.42, 2.0, "study", 4, wob=1.2, pres_kw=dict(lifts=3))
        alt = np.radians(38)
        sp = sc0 + R * 0.95 * np.array([-math.cos(alt), -math.sin(alt)])
        for k in range(2):
            self.hand2(np.stack([sp, sc0 + [12, 0]]), rng, 0.55 - 0.2 * k, 2.2, "study", 4, wob=0.6, n=30, off=2 * k)
        th = np.linspace(0, 2 * np.pi * 1.1, 40)
        self.hand2(sp + 17 * np.stack([np.cos(th), np.sin(th)], -1), rng, 0.7, 2.4, "study", 4, wob=0.6)
        for a in np.linspace(0, 2 * np.pi, 9)[:-1] + 0.2:
            d = np.array([math.cos(a), math.sin(a)])
            self.hand2(np.stack([sp + d * 26, sp + d * 40]), rng, 0.5, 1.9, "study", 4, wob=0.2, n=6)
        th = np.linspace(np.pi, np.pi + alt, 24)
        self.hand2(sc0 + 95 * np.stack([np.cos(th), np.sin(th)], -1), rng, 0.55, 2.0, "study", 4, wob=0.5)
        self.text("38°", sc0 + np.array([-200, -78]), 30, rng, phase=4)
        # tiny tower on the dome diagram with its shadow
        tw = np.stack([sc0 + [6, 0], sc0 + [2, -60], sc0 + [-2, -118], sc0 + [-6, -60], sc0 + [-10, 0]])
        self.hand2(tw, rng, 0.75, 2.4, "study", 4, wob=0.4, over=(0.0, 0.03))
        for x in np.arange(12, 140, 9):
            self.hand2(np.stack([sc0 + [x, 6], sc0 + [x + 10, -4]]), rng, 0.35, 1.8, "study", 4, wob=0.2, n=6,
                       pres_kw=dict(flick=True))
        self.text("SUN  21 JUN", sc0 + np.array([-280, 40]), 26, rng, angle=-1, phase=4)
        self.smudges.append((sc0[0] + 75, sc0[1] + 2, 60, 9, 0.0, 0.12))

        # ---- base arch detail -- bottom left: orthographic view into the valley between two lobes
        mid = F[:, 100, :2] - self.axis
        ang = np.arctan2(mid[:, 1], mid[:, 0])
        o = list(np.argsort(ang))
        ia, ib = o[2], o[3]           # the two fins either side of a valley
        vdir = (F[ia, 0, :2] + F[ib, 0, :2]) * 0.5 - self.axis
        vdir /= np.linalg.norm(vdir)
        tdir = np.array([-vdir[1], vdir[0]])
        dc = np.array([470.0, 3330.0])
        sc2 = 5.2
        zmax = 78
        jmax = int(np.searchsorted(F[0, :, 2], zmax))

        def el(P):
            rel = P[:, :2] - self.axis
            return np.stack([dc[0] + (rel @ tdir) * sc2, dc[1] - P[:, 2] * sc2], -1)

        depth_rank = sorted(range(9), key=lambda i: -(F[i, jmax // 2, :2] - self.axis) @ vdir)
        for rnk, i in enumerate(depth_rank):
            front = (F[i, jmax // 2, :2] - self.axis) @ vdir > 0
            P = el(F[i, :jmax])
            wgt = 0.82 if front else 0.22
            self.hand2(P, rng, wgt, 3.0 if front else 2.0, "study", 4, wob=0.9, over=(0.02, 0.06),
                       pres_kw=dict(lifts=0.5))
            if front:
                self.hand2(P[: len(P) // 2], rng, 0.4, 2.4, "study", 4, wob=1.4, off=3)
        self.hand2(np.stack([dc + [-330, 0], dc + [340, 0]]), rng, 0.8, 2.8, "study", 4, wob=0.6, n=40)
        for x in np.arange(-320, 330, 14):
            if rng.uniform() < 0.8:
                self.hand2(np.stack([dc + [x, 3], dc + [x - 12, 15]]), rng, 0.3, 1.7, "study", 4, wob=0.2, n=5)
        # the glass shaft starts at the first floor ring: a lintel between the legs, and the dark void beneath
        fr = [i for i in range(9) if (F[i, jmax // 2, :2] - self.axis) @ vdir > 0]
        legs = sorted(fr, key=lambda i: (el(F[i, 5:6])[0, 0]))
        xs_mid = [el(F[i, 5:6])[0, 0] for i in legs]
        kk = int(np.argmin([abs(x - dc[0]) for x in xs_mid]))
        li, ri = (legs[kk], legs[kk + 1]) if xs_mid[kk] < dc[0] and kk + 1 < len(legs) else (legs[max(kk - 1, 0)],
                                                                                           legs[kk])
        zl = self.rings[0][0, 2]
        jz = int(np.searchsorted(F[0, :, 2], zl))
        pl, pr_ = el(F[li, jz:jz + 1])[0], el(F[ri, jz:jz + 1])[0]
        mid_ = (pl + pr_) / 2 + [0, -14]
        lint = np.stack([pl + [-30, 2], mid_, pr_ + [30, 2]])
        self.hand2(resample(lint, 20), rng, 0.7, 2.6, "study", 4, wob=0.6, n=30)
        self.hand2(resample(lint, 20) + [0, -7], rng, 0.3, 2.0, "study", 4, wob=0.9, n=30)
        zs = F[0, :jz, 2]
        xl = el(F[li, :jz])[:, 0]
        xr = el(F[ri, :jz])[:, 0]
        yy = dc[1] - 6.0
        while yy > pl[1] + 10:
            z = (dc[1] - yy) / sc2
            a_ = np.interp(z, zs, xl) + 6
            b_ = np.interp(z, zs, xr) - 6
            if b_ - a_ > 12:
                self.hand2(np.stack([[a_ + rng.uniform(-4, 8), yy + 9], [b_ - rng.uniform(-4, 10), yy - 9]]), rng,
                           rng.uniform(0.35, 0.5), 1.9, "study", 4, wob=0.4, n=12, pres_kw=dict(flick=True))
            yy -= rng.uniform(9, 13)
        dc_void = np.array([(pl[0] + pr_[0]) / 2, (dc[1] + pl[1]) / 2])
        self.smudges.append((dc_void[0], dc_void[1], 60, 45, 0.0, 0.10))
        # scale figure
        fx = np.array([pr_[0] + 70, dc[1]])
        self.hand2(np.stack([fx + [0, -2], fx + [1, -34]]), rng, 0.8, 2.6, "study", 4, wob=0.3, n=10)
        th = np.linspace(0, 2 * np.pi * 1.1, 20)
        self.hand2(fx + [1, -41] + 5.5 * np.stack([np.cos(th), np.sin(th)], -1), rng, 0.8, 2.2, "study", 4, wob=0.2)
        self.hand2(np.stack([fx + [-7, 0], fx + [0, -18], fx + [7, 0]]), rng, 0.6, 2.0, "study", 4, wob=0.2)
        self.text("BASE ARCH", dc + np.array([-320, 52]), 28, rng, phase=4)
        self.hand2(np.stack([dc + [-322, 88], dc + [-130, 86]]), rng, 0.45, 2.0, "study", 4, wob=0.5, n=20)

        # ---- tiny elevation study -- bottom right
        ec = np.array([2080.0, 3240.0])
        sc3 = 1.05
        e1 = self.site_dirs[0][:2]
        for i in range(9):
            P = F[i]
            q = np.stack([ec[0] + ((P[:, :2] - self.axis) @ e1) * sc3, ec[1] - P[:, 2] * sc3], -1)
            self.hand2(q, rng, 0.42, 1.9, "study", 4, wob=0.7, n=60, over=(0.02, 0.05))
        self.hand2(np.stack([ec + [-130, 0], ec + [130, 0]]), rng, 0.7, 2.4, "study", 4, wob=0.4, n=20)
        dx = ec[0] + 125
        self.hand2(np.stack([[dx, ec[1]], [dx, ec[1] - self.height * sc3]]), rng, 0.6, 2.0, "study", 4,
                   wob=0.5, n=30, over=(0.04, 0.08))
        for yy in (ec[1], ec[1] - self.height * sc3):
            self.hand2(np.stack([[dx - 9, yy + 9], [dx + 9, yy - 9]]), rng, 0.85, 2.6, "study", 4, wob=0.2, n=6)
            self.hand2(np.stack([[dx - 70, yy], [dx + 14, yy]]), rng, 0.18, 1.6, "study", 4, wob=0.3, n=12)
        self.text("440 m", np.array([dx + 22, ec[1] - self.height * sc3 * 0.55]), 30, rng, angle=-90, phase=4)
        self.text("ELEV.", ec + np.array([-128, 40]), 26, rng, phase=4)

    # ---------------------------------------------------------------------------------------------- notes / dims
    def build_notes(self, rng):
        x0, y0, x1, y1 = self.tbox
        F = np.stack(self.fins)
        top = self.page_of(F[:, -1])[0]
        base = self.page_of(np.array([[self.axis[0], self.axis[1], 0.0]]))[0]
        # main dimension line, right of the tower
        dx = x1 + 120
        yt, yb = top[1], base[1]
        self.hand2(np.stack([[dx, yb], [dx, yt]]), rng, 0.62, 2.4, "note", 5, wob=1.0, n=120, over=(0.03, 0.06))
        for yy, xa in ((yt, top[0] + 30), (yb, x1 - 20)):
            self.hand2(np.stack([[xa, yy], [dx + 30, yy]]), rng, 0.25, 1.8, "note", 5, wob=0.6, n=30)
            self.hand2(np.stack([[dx - 13, yy + 13], [dx + 13, yy - 13]]), rng, 0.9, 2.8, "note", 5, wob=0.2, n=6)
        self.text("440 m", np.array([dx + 26, (yt + yb) * 0.5 - 20]), 40, rng, angle=-2)
        # twist arrow wrapped around the shaft near the top
        z = 300.0
        th = np.linspace(-0.6, 3.6, 80)
        rr = 30.0
        ring3 = np.stack([self.axis[0] + rr * np.cos(th + 2.1), self.axis[1] + rr * np.sin(th + 2.1),
                          np.full_like(th, z)], -1)
        q = self.page_of(ring3)
        q = q + np.array([0, 0])
        self.hand2(q, rng, 0.55, 2.2, "note", 5, wob=0.8, over=(0.0, 0.02))
        tip = q[-1]
        td = (q[-1] - q[-5])
        td /= np.linalg.norm(td)
        nm = np.array([-td[1], td[0]])
        for sg in (-1, 1):
            self.hand2(np.stack([tip, tip - td * 24 + sg * nm * 11]), rng, 0.65, 2.3, "note", 5, wob=0.2, n=6)
        self.text("twist 118°", np.array([q[:, 0].max() + 60, q[:, 1].mean() - 70]), 38, rng, angle=-3)
        # leaders + notes
        fl = self.page_of(F[int(np.argmin(self.page_of(F[:, 0])[:, 0])), 8:9])[0]
        nt = np.array([330.0, 2290.0])
        self.hand2(bezier(nt + [380, 4], nt + [700, -10], fl - [60, 80], fl - [14, 6]), rng, 0.45, 2.0,
                   "note", 5, wob=1.0, over=(0.0, 0.03))
        self.text("fins splay to the ground", nt + np.array([-170, -20]), 36, rng, angle=-1.5)
        mid = self.page_of(np.array([[self.axis[0], self.axis[1], 190.0]]))[0]
        nt2 = np.array([330.0, 2020.0])
        self.hand2(bezier(nt2 + [300, -20], nt2 + [520, -90], mid - [250, 40], mid - [40, 0]), rng, 0.4, 2.0,
                   "note", 5, wob=1.2, over=(0.0, 0.03))
        self.text("light from within", nt2 + np.array([-150, -32]), 38, rng, angle=-2)
        # title
        self.text("MERIDIAN", np.array([1530.0, 300.0]), 64, rng, angle=-1.2, weight=0.9)
        self.hand2(np.stack([[1525.0, 372.0], [2050.0, 366.0]]), rng, 0.55, 2.4, "note", 5, wob=0.8, n=40)
        self.text("study 07  -  the garden view", np.array([1540.0, 395.0]), 28, rng, angle=-1)
        # horizon label
        self.text("h.l.", np.array([2210.0, self.hl_y(2210) - 40]), 26, rng)
        # pseudo-cursive notes
        self.cursive(np.array([1540.0, 470.0]), 640, 3, 15, rng)
        self.cursive(np.array([150.0, 1090.0]), 560, 3, 14, rng)
        self.cursive(np.array([140.0, 1760.0]), 480, 2, 14, rng)
        self.cursive(np.array([140.0, 2390.0]), 520, 2, 14, rng)
        self.cursive(np.array([1500.0, 3330.0]), 420, 3, 14, rng)

    def hl_y(self, x):
        cs = self.cam_s
        fa = math.atan2(cs.f[1], cs.f[0])
        th = np.linspace(fa - 0.9, fa + 0.9, 200)
        P = np.stack([cs.eye[0] + 2e4 * np.cos(th), cs.eye[1] + 2e4 * np.sin(th), np.full_like(th, cs.eye[2])], -1)
        q = self.page_of(P)
        o = np.argsort(q[:, 0])
        return float(np.interp(x, q[o, 0], q[o, 1]))

    # letter skeletons for the pseudo-cursive (x right, y up-negative, in x-heights); joined with Catmull-Rom
    LETTERS = {
        "e": ([(0.35, -0.4), (0.6, -0.8), (0.42, -0.95), (0.22, -0.6), (0.38, -0.08), (0.75, -0.05)], 0.14),
        "n": ([(0.12, -0.85), (0.16, -0.45), (0.15, -0.02), (0.3, -0.7), (0.5, -0.92), (0.62, -0.55), (0.63, -0.08),
               (0.85, -0.04)], 0.10),
        "a": ([(0.35, -0.8), (0.55, -0.9), (0.32, -0.95), (0.12, -0.55), (0.22, -0.05), (0.5, -0.45), (0.62, -0.92),
               (0.6, -0.25), (0.72, -0.02), (0.9, -0.05)], 0.10),
        "o": ([(0.3, -0.75), (0.5, -0.95), (0.68, -0.65), (0.5, -0.06), (0.28, -0.25), (0.32, -0.75), (0.62, -0.92),
               (0.9, -0.85)], 0.08),
        "i": ([(0.22, -0.8), (0.24, -0.25), (0.38, -0.02), (0.55, -0.08)], 0.10),
        "u": ([(0.1, -0.85), (0.12, -0.3), (0.3, -0.02), (0.52, -0.45), (0.6, -0.9), (0.6, -0.3), (0.72, -0.02),
               (0.88, -0.06)], 0.07),
        "r": ([(0.18, -0.8), (0.3, -0.92), (0.42, -0.7), (0.4, -0.1), (0.6, -0.05)], 0.06),
        "l": ([(0.4, -1.1), (0.58, -2.0), (0.42, -2.3), (0.26, -1.9), (0.3, -0.6), (0.45, -0.04), (0.75, -0.05)],
              0.08),
        "t": ([(0.3, -1.0), (0.38, -1.7), (0.35, -0.5), (0.42, -0.04), (0.7, -0.06)], 0.08),
        "m": ([(0.1, -0.85), (0.12, -0.05), (0.25, -0.75), (0.4, -0.9), (0.48, -0.5), (0.48, -0.05), (0.6, -0.75),
               (0.78, -0.9), (0.86, -0.5), (0.86, -0.06), (1.05, -0.04)], 0.05),
        "s": ([(0.3, -0.9), (0.42, -0.5), (0.35, -0.08), (0.18, -0.12), (0.5, -0.03), (0.7, -0.08)], 0.05),
        "d": ([(0.35, -0.8), (0.55, -0.9), (0.32, -0.95), (0.12, -0.55), (0.22, -0.05), (0.5, -0.45), (0.66, -1.4),
               (0.72, -2.1), (0.62, -0.25), (0.74, -0.02), (0.92, -0.05)], 0.04),
        "g": ([(0.35, -0.8), (0.55, -0.9), (0.32, -0.95), (0.12, -0.55), (0.22, -0.05), (0.5, -0.45), (0.62, -0.92),
               (0.6, 0.3), (0.5, 0.95), (0.28, 0.85), (0.45, 0.25), (0.9, -0.1)], 0.03),
        "h": ([(0.4, -1.1), (0.56, -2.0), (0.4, -2.3), (0.26, -1.9), (0.22, -0.6), (0.2, -0.02), (0.35, -0.7),
               (0.55, -0.9), (0.66, -0.5), (0.66, -0.06), (0.88, -0.04)], 0.03),
        "y": ([(0.1, -0.85), (0.12, -0.3), (0.3, -0.02), (0.52, -0.45), (0.6, -0.9), (0.58, 0.3), (0.45, 0.95),
               (0.25, 0.8), (0.45, 0.2), (0.88, -0.08)], 0.03),
    }

    def cursive_word(self, x, y, xh, nl, rng):
        keys = list(self.LETTERS)
        pr = np.array([self.LETTERS[k][1] for k in keys])
        pts = [(0.0, 0.05)]
        ox = 0.0
        extras = []
        for _ in range(nl):
            k = keys[rng.choice(len(keys), p=pr / pr.sum())]
            tpl = self.LETTERS[k][0]
            sc = rng.uniform(0.9, 1.1)
            for (px, py) in tpl:
                pts.append((ox + px * sc + rng.normal(0, 0.05), py * rng.uniform(0.88, 1.12) + rng.normal(0, 0.04)))
            if k in "it" and rng.uniform() < 0.7:
                extras.append((k, ox + tpl[0][0] * sc + 0.1, -1.25 if k == "i" else -1.05))
            ox = pts[-1][0]
        P = np.array(pts)
        # Catmull-Rom through the skeleton
        Pp = np.vstack([P[:1], P, P[-1:]])
        out = []
        for i in range(1, len(Pp) - 2):
            p0, p1, p2, p3 = Pp[i - 1], Pp[i], Pp[i + 1], Pp[i + 2]
            t = np.linspace(0, 1, 7, endpoint=False)[:, None]
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t ** 2 +
                              (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
        C = np.vstack(out + [P[-1:]])
        C[:, 0] += 0.3 * (-C[:, 1])                       # slant
        return np.stack([x + C[:, 0] * xh, y + C[:, 1] * xh], -1), ox * xh, \
            [(k, x + (ex + 0.3 * -ey) * xh, y + ey * xh) for k, ex, ey in extras]

    def cursive(self, org, width, nlines, xh, rng):
        """procedural pseudo-handwriting: letter skeletons joined by splines, word lifts, slant, drifting baseline"""
        for li in range(nlines):
            x = org[0] + rng.uniform(-6, 10) + (rng.uniform(30, 70) if li == 0 and rng.uniform() < 0.4 else 0)
            y = org[1] + li * xh * 3.3
            end = org[0] + width * (rng.uniform(0.45, 0.8) if li == nlines - 1 else rng.uniform(0.9, 1.02))
            slope = rng.uniform(-0.02, 0.008)
            sz = xh * rng.uniform(0.92, 1.08)
            while x < end - 30:
                nl = int(rng.integers(2, 8))
                P, w, extras = self.cursive_word(x, y + slope * (x - org[0]), sz, nl, rng)
                self.hand2(P, rng, rng.uniform(0.5, 0.7), 1.8, "note", 5, wob=0.35, over=(0.0, 0.01), n=len(P),
                           pres_kw=dict(var=0.3, tin=(0.02, 0.05), tout=(0.03, 0.08)), bow=0.4)
                for k, ex, ey in extras:
                    if k == "i":
                        self.hand2(np.stack([[ex, ey], [ex + 2.5, ey - 1.5]]), rng, 0.7, 2.2, "note", 5, wob=0.1, n=4)
                    else:
                        self.hand2(np.stack([[ex - 0.5 * sz, ey + 2], [ex + 0.6 * sz, ey - 2]]), rng, 0.55, 1.8,
                                   "note", 5, wob=0.2, n=6)
                x += w + sz * rng.uniform(0.9, 1.5)

    def text(self, s, pos, size, rng, angle=0.0, weight=0.82, phase=5):
        """architect's lettering from DejaVu, heavily jittered per glyph"""
        self.texts.append(dict(s=s, pos=np.asarray(pos, float), size=size, angle=angle, weight=weight,
                               seed=int(rng.integers(1 << 30)), phase=phase))

    # ------------------------------------------------------------------------------------- white pencil highlights
    def build_highlights(self, rng):
        """white chalk on the lit edges of the fins, the crown and the base arches (toned-paper drawing)"""
        F = np.stack(self.fins)
        cs = self.cam_s
        n = F.shape[1]
        shift = -cs.r * 1.0     # toward the light (sun is to the left in the sketch view)
        for i in range(len(F)):
            P = F[i]
            o = self.outward(P)
            lit = o @ self.sun
            v = cs.eye - P
            v /= np.linalg.norm(v, axis=1, keepdims=True)
            face = np.sum(o * v, axis=1)
            good = (lit > 0.05) & (face > -0.1)
            j = 0
            while j < n:
                if not good[j]:
                    j += 1
                    continue
                k = j
                while k < n and good[k]:
                    k += 1
                if k - j > 18:
                    for _ in range(int(rng.integers(1, 3))):
                        a = rng.uniform(j, j + 0.5 * (k - j)) / (n - 1)
                        b = min((k - 1) / (n - 1), a + rng.uniform(0.25, 0.7) * (k - j) / (n - 1))
                        mpp = self.m_per_px(P[[int(a * (n - 1))]])[0]
                        base = P + shift[None] * mpp * rng.uniform(2.5, 4.5)
                        s = self.hand3(base, rng, rng.uniform(0.55, 0.85), rng.uniform(3.2, 4.4), "fin", 7,
                                       wob=1.0, off=0.5, seg=(a, b), over=(0.0, 0.02),
                                       pres_kw=dict(lifts=3.0, var=0.4), layer="white", lum=0.55)
                        s.zrank = a
                j = k
            # base arch: the splayed foot, on every front fin
            if face[10] > -0.1:
                mpp = self.m_per_px(P[[8]])[0]
                s = self.hand3(P + shift[None] * mpp * 3.5, rng, 0.8, 4.2, "fin", 7, wob=0.8, seg=(0.0, 0.09),
                               over=(0.0, 0.02), pres_kw=dict(lifts=1.0, var=0.3), layer="white", lum=0.55)
                s.zrank = 0.0
        # crown glints: short strokes on the converging tips
        for i in range(len(F)):
            if rng.uniform() < 0.55:
                P = F[i]
                mpp = self.m_per_px(P[[-10]])[0]
                a = rng.uniform(0.84, 0.92)
                s = self.hand3(P + shift[None] * mpp * 2.5, rng, 0.9, 3.6, "fin", 7, wob=0.6, seg=(a, 1.0),
                               over=(0.0, 0.03), pres_kw=dict(var=0.3), layer="white", lum=0.55)
                s.zrank = 1.0
        # a few white hatches on the lit face of the shaft
        Z = F[0, :, 2]
        for _ in range(26):
            i = int(rng.integers(len(F)))
            j = int(rng.integers(30, 200))
            P = F[i]
            o = self.outward(P[j:j + 1])[0]
            if o @ self.sun < 0.25:
                continue
            q = P[j] + o * 1.0
            t = np.cross([0, 0, 1.0], o)
            mpp = self.m_per_px(q[None])[0]
            seg = np.stack([q - t * 9 * mpp - [0, 0, 6 * mpp], q + t * 9 * mpp + [0, 0, 6 * mpp]])
            self.hand3(resample(seg, 5), rng, 0.6, 2.6, "hatch", 7, wob=0.3, n=8, over=(0.0, 0.05),
                       pres_kw=dict(flick=True), layer="white", lum=0.4)

    # ----------------------------------------------------------------------------- Leonardo-ish extra annotations
    def arrow2(self, P, rng, weight=0.6, width=2.2, phase=5):
        P = np.asarray(P, float)
        self.hand2(P, rng, weight, width, "note", phase, wob=0.8, over=(0.0, 0.03))
        tip = P[-1]
        d = P[-1] - P[-4] if len(P) > 4 else P[-1] - P[0]
        d /= np.linalg.norm(d)
        nm = np.array([-d[1], d[0]])
        for sg in (-1, 1):
            self.hand2(np.stack([tip, tip - d * 22 + sg * nm * 10]), rng, weight + 0.1, width, "note", phase,
                       wob=0.2, n=6)

    def build_extra_studies(self, rng):
        F = np.stack(self.fins)
        # ---- crown variants A / B (right column, top)
        for vi, cx in enumerate((2075.0, 2265.0)):
            base_y = 1010.0
            sc = 1.5
            for i in range(9):
                P = F[i, 150:]
                e1 = self.site_dirs[0][:2]
                xx = (P[:, :2] - self.axis) @ e1
                zz = P[:, 2] - P[0, 2]
                if vi == 1:     # variant B: lobes split into three separate spires
                    lobe = i // 3
                    zz = zz * (0.85 + 0.12 * lobe)
                    xx = xx + (lobe - 1) * 14 * (zz / zz.max()) ** 1.5
                q = np.stack([cx + xx * sc, base_y - zz * sc], -1)
                self.hand2(q, rng, 0.5 if vi == 0 else 0.4, 2.0, "study", 4, wob=0.6, n=50, over=(0.02, 0.06))
            self.hand2(np.stack([[cx - 80, base_y + 4], [cx + 80, base_y + 2]]), rng, 0.4, 1.8, "study", 4,
                       wob=0.4, n=14)
            self.text("AB"[vi], np.array([cx - 12, base_y + 40]), 30, rng, phase=4)
        # check mark on A, question on B
        ck = np.array([2030.0, 1080.0])
        self.hand2(np.stack([ck, ck + [12, 14], ck + [38, -24]]), rng, 0.85, 2.8, "study", 4, wob=0.3, n=12)
        self.text("?", np.array([2290.0, 1052.0]), 34, rng, phase=4)
        self.text("crown splits ?", np.array([2000.0, 1150.0]), 28, rng, angle=-2, phase=4)
        # ---- section through a fin (right column, middle)
        fc = np.array([2170.0, 1330.0])
        t = np.linspace(0, 1, 50)
        half = 30 * (1 - t) ** 0.9 * np.minimum(1, t * 7) ** 0.5 + 1.5
        xs_ = fc[0] - 120 + 250 * t
        top = np.stack([xs_, fc[1] - half], -1)
        bot = np.stack([xs_, fc[1] + half], -1)[::-1]
        prof = np.vstack([top, bot, top[:1]])
        self.hand2(prof, rng, 0.85, 2.6, "study", 4, wob=0.5, over=(0.0, 0.03))
        for k in range(15):                                 # poche (cut section)
            xx = fc[0] - 112 + k * 15
            hh = np.interp(xx, xs_, half) - 3
            if hh > 4:
                self.hand2(np.stack([[xx - hh * 0.5, fc[1] + hh], [xx + hh * 0.5, fc[1] - hh]]), rng, 0.55, 1.8,
                           "study", 4, wob=0.1, n=5)
        arcy = np.linspace(-1, 1, 40)
        glass = np.stack([fc[0] - 122 + arcy ** 2 * 14, fc[1] + arcy * 120], -1)
        self.hand2(glass, rng, 0.6, 2.2, "study", 4, wob=0.6)
        self.hand2(glass + [-10, 0], rng, 0.32, 1.8, "study", 4, wob=0.8)
        self.text("glass", np.array([fc[0] - 200, fc[1] + 140]), 22, rng, phase=4)
        for xx in (fc[0] - 120, fc[0] + 130):
            self.hand2(np.stack([[xx, fc[1] + 40], [xx, fc[1] + 70]]), rng, 0.3, 1.6, "study", 4, wob=0.2, n=6)
        self.hand2(np.stack([[fc[0] - 132, fc[1] + 62], [fc[0] + 142, fc[1] + 62]]), rng, 0.45, 1.8, "study", 4,
                   wob=0.4, n=20)
        self.text("2.6 m", np.array([fc[0] - 20, fc[1] + 92]), 24, rng, phase=4)
        self.text("FIN SECT.", np.array([fc[0] - 110, fc[1] - 82]), 26, rng, phase=4)
        self.smudges.append((fc[0] - 30, fc[1] + 6, 70, 12, 0.0, 0.06))
        # ---- calculations (right column, lower)
        c0 = np.array([1975.0, 1760.0])
        self.text("440 / 9 = 48.9", c0, 28, rng, angle=-1.5)
        self.text("H : B = 8 : 1", c0 + [0, 52], 28, rng, angle=-1)
        self.text("440 / 55 = 8", c0 + [10, 100], 24, rng, angle=1)
        self.text("118° / 14 = 8.4°", c0 + [0, 150], 26, rng, angle=-2)
        # a small sum
        sm = np.array([2040.0, 2030.0])
        self.text("24.2", sm, 26, rng)
        self.text("+ 25.2", sm + [-34, 38], 26, rng)
        self.hand2(np.stack([sm + [-40, 62], sm + [80, 60]]), rng, 0.6, 2.0, "note", 5, wob=0.3, n=12)
        self.text("49.4", sm + [2, 88], 26, rng)
        self.hand2(np.stack([sm + [-6, 70], sm + [56, 68]]) + [0, 50], rng, 0.4, 1.8, "note", 5, wob=0.3, n=10)
        # shadow length calc under the sun diagram
        self.text("tan 38° = 0.78", np.array([140.0, 1668.0]), 24, rng, angle=-1)
        self.text("440 / 0.78 = 563 m", np.array([140.0, 1708.0]), 24, rng, angle=-1)
        # shaft diameter dimension across the tower at z ~ 120
        F_ = F[:, int(np.searchsorted(F[0, :, 2], 120))]
        q = self.page_of(F_)
        xl, xr = q[:, 0].min(), q[:, 0].max()
        yy = q[:, 1].mean() + 4
        self.hand2(np.stack([[xl - 20, yy], [xr + 20, yy]]), rng, 0.4, 1.9, "note", 5, wob=0.6, n=40)
        for xx in (xl, xr):
            self.hand2(np.stack([[xx - 10, yy + 10], [xx + 10, yy - 10]]), rng, 0.85, 2.6, "note", 5, wob=0.2, n=6)
        self.text("Ø 70", np.array([xr + 30, yy - 10]), 30, rng)
        # arrows: light rising through the shaft, and the twist sense at the base
        mid = self.page_of(np.array([[self.axis[0], self.axis[1], 230.0]]))[0]
        self.arrow2(bezier(mid + [-30, 260], mid + [-60, 160], mid + [-10, 80], mid + [0, 0], 30), rng, 0.45, 2.0)
        self.text("17 fl. / ring", np.array([1985.0, 2250.0]), 24, rng, angle=-1)
        self.arrow2(bezier([2060, 2290], [2010, 2330], [1900, 2330], [1840, 2300], 24), rng, 0.45, 2.0)

    def build_transition_extras(self, rng):
        """a few exploratory strokes that only appear while the lines turn to light (they extend the drawing)"""
        F = np.stack(self.fins)
        H = self.height
        ax = np.array([self.axis[0], self.axis[1], 0.0])
        d1, d2 = self.site_dirs
        for i in (0, 4, 7):
            p = F[i, -30]
            d = F[i, -1] - F[i, -30]
            d /= np.linalg.norm(d)
            ln = np.stack([p, F[i, -1] + d * 140])
            self.hand3(resample(ln, 30), rng, 0.3, 1.6, "construction", 0, wob=0.8, n=50, new=True)
        for d in (d1, -d2, d2):
            ln = np.stack([ax + d * 40, ax + d * 900])
            self.hand3(resample(ln, 60), rng, 0.26, 1.6, "construction", 0, wob=1.0, n=90, new=True,
                       pres_kw=dict(lifts=2))
        ln = np.stack([ax + [0, 0, H], ax + [0, 0, H + 260]])
        self.hand3(resample(ln, 30), rng, 0.3, 1.6, "construction", 0, wob=0.6, n=40, new=True)

    # ======================================================================================================== TEXT
    def render_text(self, t, scale):
        """returns (density patch at canvas scale, x0, y0, reveal_axis_vector).  deterministic per text item"""
        rng = np.random.default_rng(t["seed"])
        size = t["size"] * scale
        font = ImageFont.truetype(FONT_DIR + "DejaVuSans.ttf", int(round(size * 1.2)))
        pad = int(size * 1.5)
        n = len(t["s"])
        Wt = int(size * 1.0 * n + 2 * pad)
        Ht = int(size * 3 + 2 * pad)
        img = Image.new("L", (Wt, Ht), 0)
        x = pad
        base = pad + size * 1.8
        drift = 0.0
        for ch in t["s"]:
            if ch == " ":
                x += size * rng.uniform(0.38, 0.55)
                continue
            gs = rng.uniform(0.9, 1.1)
            gfont = ImageFont.truetype(FONT_DIR + "DejaVuSans.ttf", max(6, int(size * 1.2 * gs)))
            bb = gfont.getbbox(ch, anchor="ls")
            gx0, gy0 = int(size * 0.6), int(size * 2.0)       # glyph origin (left, baseline) in its tile
            g = Image.new("L", (int(size * 2.6), int(size * 2.8)), 0)
            ImageDraw.Draw(g).text((gx0, gy0), ch, font=gfont, anchor="ls", fill=int(255 * rng.uniform(0.7, 1.0)))
            sh = rng.uniform(0.12, 0.24)          # forward lean about the baseline
            g = g.transform(g.size, Image.AFFINE, (1, sh, -sh * gy0, 0, 1, 0), Image.BICUBIC)
            g = g.rotate(rng.uniform(-5, 5), Image.BICUBIC, expand=False, center=(gx0, gy0))
            g = g.resize((max(1, int(g.size[0] * 0.86)), g.size[1]), Image.BICUBIC)   # condensed
            drift += rng.normal(0, size * 0.02)
            drift = float(np.clip(drift, -size * 0.08, size * 0.08))
            yy = int(base - gy0 + drift + rng.normal(0, size * 0.025))
            region = Image.new("L", img.size, 0)
            region.paste(g, (int(x - gx0 * 0.86), yy))
            img = Image.fromarray(np.maximum(np.asarray(img), np.asarray(region)))
            x += (bb[2] - min(bb[0], 0)) * 0.86 + size * rng.uniform(0.06, 0.14)
        arr = np.asarray(img, np.float32) / 255.0
        ys, xs = np.nonzero(arr > 0.02)
        if len(xs) == 0:
            return None
        arr = arr[max(ys.min() - 4, 0):ys.max() + 5, max(xs.min() - 4, 0):xs.max() + 5]
        im = Image.fromarray((arr * 255).astype(np.uint8))
        if t["angle"]:
            im = im.rotate(t["angle"], Image.BICUBIC, expand=True)
        arr = np.asarray(im, np.float32) / 255.0
        # pencil: slight blur, thin the font a little, uneven pressure along the line
        arr = ndimage.gaussian_filter(arr, 0.5 * scale)
        arr = np.clip((arr - 0.18) / 0.82, 0, 1)
        h, w = arr.shape
        press = 0.82 + 0.18 * noise1(rng, w, [1.0, 3.0], [0.6, 0.4])[None, :]
        arr = arr * press * t["weight"] * 1.05
        a = math.radians(t["angle"])
        vec = np.array([math.cos(a), -math.sin(a)])
        x0 = t["pos"][0] * scale
        y0 = t["pos"][1] * scale - h * 0.5
        return arr.astype(np.float32), int(round(x0)), int(round(y0)), vec


# ====================================================================================================== RASTERISATION
def clip_segments(A, B, x0, y0, x1, y1):
    """Liang-Barsky clip of segments A->B (N,2) to rect; returns t0,t1 (N,), valid mask"""
    d = B - A
    t0 = np.zeros(len(A))
    t1 = np.ones(len(A))
    ok = np.ones(len(A), bool)
    for p, q in ((-d[:, 0], A[:, 0] - x0), (d[:, 0], x1 - A[:, 0]), (-d[:, 1], A[:, 1] - y0), (d[:, 1], y1 - A[:, 1])):
        par = np.abs(p) < 1e-12
        ok &= ~(par & (q < 0))
        with np.errstate(divide="ignore", invalid="ignore"):
            r = q / p
        neg = (p < 0) & ~par
        pos = (p > 0) & ~par
        t0 = np.where(neg, np.maximum(t0, r), t0)
        t1 = np.where(pos, np.minimum(t1, r), t1)
    ok &= t0 <= t1
    return t0, t1, ok


def sample_polyline(Q, attrs, valid, spacing, rect):
    """screen-space resampling of one or many polylines.
    Q (N,2) screen points, attrs (N,k) per-vertex attributes interpolated linearly, valid (N-1,) segment mask
    (False between strokes / behind camera).  returns samples (M,2), attrs (M,k)."""
    A, B = Q[:-1], Q[1:]
    t0, t1, ok = clip_segments(A, B, *rect)
    ok &= valid
    A, B, t0, t1 = A[ok], B[ok], t0[ok], t1[ok]
    aA, aB = attrs[:-1][ok], attrs[1:][ok]
    L = np.linalg.norm(B - A, axis=1) * (t1 - t0)
    n = np.maximum(np.ceil(L / spacing).astype(np.int64), 1)
    n = np.minimum(n, 20000)
    seg = np.repeat(np.arange(len(A)), n)
    start = np.repeat(np.cumsum(n) - n, n)
    k = np.arange(n.sum()) - start
    tt = t0[seg] + (t1[seg] - t0[seg]) * (k + 0.5) / n[seg]
    P = A[seg] + (B[seg] - A[seg]) * tt[:, None]
    at = aA[seg] + (aB[seg] - aA[seg]) * tt[:, None]
    return P, at


def stamp(canvas, x, y, r, w):
    """accumulate soft discs (centre x,y; radius r; weight w) into canvas (H,W) float32"""
    H, W = canvas.shape
    m = (w > 1e-5) & (x > -20) & (y > -20) & (x < W + 20) & (y < H + 20)
    x, y, r, w = x[m], y[m], r[m], w[m]
    if len(x) == 0:
        return
    flat = canvas.reshape(-1)
    K = (2 * np.ceil(r + 1.0) + 1).astype(np.int64)
    for kk in np.unique(K):
        sel = K == kk
        xs, ys, rs, ws = x[sel], y[sel], r[sel], w[sel]
        o = np.argsort(ys, kind="stable")
        xs, ys, rs, ws = xs[o], ys[o], rs[o], ws[o]
        h = kk // 2
        offs = np.arange(-h, h + 1)
        chunk = max(2000, int(2.0e6 / (kk * kk)))
        for c0 in range(0, len(xs), chunk):
            cx, cy, cr, cw = xs[c0:c0 + chunk], ys[c0:c0 + chunk], rs[c0:c0 + chunk], ws[c0:c0 + chunk]
            ix = np.floor(cx).astype(np.int64)
            iy = np.floor(cy).astype(np.int64)
            fx = (cx - ix - 0.5)
            fy = (cy - iy - 0.5)
            dx = offs[None, :] - fx[:, None]
            dy = offs[None, :] - fy[:, None]
            d = np.sqrt(dx[:, None, :] ** 2 + dy[:, :, None] ** 2)
            cov = np.clip(cr[:, None, None] + 0.5 - d, 0.0, 1.0) * cw[:, None, None]
            X = ix[:, None, None] + offs[None, None, :]
            Y = iy[:, None, None] + offs[None, :, None]
            ok = (X >= 0) & (X < W) & (Y >= 0) & (Y < H) & (cov > 0)
            idx = (Y * W + X)[ok]
            if len(idx) == 0:
                continue
            lo = idx.min()
            acc = np.bincount(idx - lo, weights=cov[ok])
            flat[lo:lo + len(acc)] += acc.astype(np.float32)


def stroke_samples(strokes, smap, scale, rect, spacing_k=0.4, width_scale=1.0, near=3.0, extra_attr=None):
    """resample a list of strokes through a screen map (3D) or a scale (2D page strokes).
    returns dict of arrays: x, y, r, w, u, sid."""
    pts, att, valid = [], [], []
    for i, s in enumerate(strokes):
        if s.is3d:
            q, d = smap(s.pts)
            good = d > near
        else:
            q = s.pts * scale
            good = np.ones(len(q), bool)
        n = len(q)
        u = np.linspace(0, 1, n)
        cols = [s.pres, u, np.full(n, float(i))]
        if extra_attr is not None:
            cols.append(extra_attr(s))
        pts.append(q)
        att.append(np.stack(cols, -1))
        v = good[:-1] & good[1:]
        valid.append(np.r_[v, False])
    Q = np.concatenate(pts)
    At = np.concatenate(att)
    V = np.concatenate(valid)[:-1]
    # spacing must follow the thinnest stroke; use a global fine spacing
    P, at = sample_polyline(Q, At, V, 0.6, rect)
    sid = np.round(at[:, 2]).astype(np.int64)
    widths = np.array([s.width for s in strokes]) * scale * width_scale
    weights = np.array([s.weight for s in strokes])
    p = at[:, 0]
    r = np.maximum(0.5 * widths[sid] * (0.55 + 0.45 * np.clip(p, 0, 1.2)), 0.55)
    # disc stamped every 0.6px: centreline sum ~ 2r/0.6 * w  -> normalise
    w = weights[sid] * np.clip(p, 0, 1.3) * 0.6 / (2 * r)
    out = dict(x=P[:, 0], y=P[:, 1], r=r, w=w, u=at[:, 1], sid=sid, p=p)
    if extra_attr is not None:
        out["extra"] = at[:, 3]
    return out


# ============================================================================================================ PAPER
def make_paper(W, H, seed):
    """aged yellow tracing paper: ochre, cloudy fibre formation, darker age edges, tide-mark stains, and the faint
    ghost of a drawing on a sheet underneath showing through"""
    rng = np.random.default_rng(seed + 991)
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)

    def up(a):
        return np.asarray(Image.fromarray(a.astype(np.float32)).resize((W, H), Image.BICUBIC))

    lo = up(fbm2(rng, H // 8, W // 8, [40, 14, 5], [1.0, 0.5, 0.25]))
    tone = 1 + 0.016 * lo
    # cloudy formation typical of tracing paper (flocs of fibre)
    floc = up(fbm2(rng, H // 2, W // 2, [1.2, 3.0], [0.7, 1.0]))
    tone += 0.011 * floc
    grain = fbm2(rng, H, W, [0.6, 1.4], [1.0, 0.6])
    tone += 0.009 * grain
    # fibres
    fib = Image.new("L", (W, H), 128)
    dr = ImageDraw.Draw(fib)
    for _ in range(int(W * H / 1800)):
        cx, cy = rng.uniform(0, W), rng.uniform(0, H)
        L = rng.uniform(10, 90)
        a = rng.uniform(0, np.pi)
        bend = rng.uniform(-0.7, 0.7)
        t = np.linspace(-0.5, 0.5, 7)
        px = cx + L * t * np.cos(a) - bend * L * t * t * np.sin(a)
        py = cy + L * t * np.sin(a) + bend * L * t * t * np.cos(a)
        v = int(128 + rng.choice([-1, 1], p=[0.4, 0.6]) * rng.uniform(5, 14))
        dr.line(list(zip(px, py)), fill=v, width=1)
    fib = np.asarray(fib.filter(ImageFilter.GaussianBlur(0.7)), np.float32) / 128.0 - 1
    tone += 0.25 * fib
    # the sheet underneath, seen through the translucent paper
    gh = Image.new("L", (W // 2, H // 2), 0)
    gd = ImageDraw.Draw(gh)
    ox, oy = rng.uniform(-60, 60), rng.uniform(-60, 60)
    for k in range(9):                                   # an old plan grid, slightly rotated
        xx = 120 + k * 125 + ox
        gd.line([(xx, 80 + oy), (xx + 30, 1700 + oy)], fill=255, width=2)
    for k in range(13):
        yy = 140 + k * 120 + oy
        gd.line([(60 + ox, yy), (1150 + ox, yy - 30)], fill=255, width=2)
    for _ in range(6):
        cx, cy, r = rng.uniform(150, 1050), rng.uniform(200, 1600), rng.uniform(60, 260)
        gd.arc([cx - r, cy - r, cx + r, cy + r], rng.uniform(0, 360), rng.uniform(0, 360) + 200, fill=255, width=3)
    for _ in range(10):                                   # blocks of someone's writing
        bx, by = rng.uniform(60, 1000), rng.uniform(100, 1700)
        for li in range(int(rng.integers(2, 6))):
            gd.line([(bx, by + li * 22), (bx + rng.uniform(80, 220), by + li * 22 + rng.uniform(-3, 3))],
                    fill=200, width=6)
    gh = np.asarray(gh.filter(ImageFilter.GaussianBlur(3.0)), np.float32) / 255.0
    tone -= 0.05 * up(gh)
    # tide-mark age stains
    st = np.zeros((H // 4, W // 4), np.float32)
    yy4, xx4 = np.mgrid[0:H // 4, 0:W // 4].astype(np.float32)
    n4 = fbm2(rng, H // 4, W // 4, [6, 2], [1.0, 0.4])
    for _ in range(4):
        cx, cy, r = rng.uniform(0, W / 4), rng.uniform(0, H / 4), rng.uniform(25, 80)
        d = np.sqrt((xx4 - cx) ** 2 + (yy4 - cy) ** 2) / r + 0.12 * n4
        st += 0.6 * np.exp(-((d - 1) / 0.03) ** 2) + 0.1 * (d < 1)
    st = ndimage.gaussian_filter(st, 1.2)
    stain = up(st)
    tone -= 0.035 * stain
    # age: darker, browner, uneven edges
    nedge = up(fbm2(rng, H // 8, W // 8, [3, 8], [0.6, 1.0]))
    dist = np.minimum(np.minimum(x, W - 1 - x), np.minimum(y, H - 1 - y)) + 30 * nedge
    edge = np.exp(-np.maximum(dist, 0) / 70.0) * 0.8 + np.exp(-np.maximum(dist, 0) / 300.0) * 0.2
    nx = (x / W - 0.5) * 2
    ny = (y / H - 0.5) * 2
    fy = 0.47 * H + 25 * np.sin(x / W * 3.1)
    dd = (y - fy) / H
    fold = -0.018 * np.exp(-(dd / 0.006) ** 2) * (dd > 0) + 0.01 * np.exp(-(dd / 0.002) ** 2) \
        - 0.01 * np.exp(-(dd / 0.03) ** 2) * (dd > 0)
    tone = tone - 0.03 * (nx ** 2 + ny ** 2) * 0.5 + fold
    col = PAPER[None, None, :] * tone[..., None]
    burn = np.array([0.78, 0.66, 0.5], np.float32)
    e = np.clip(edge + 0.25 * stain, 0, 1)[..., None]
    col = col * (1 - 0.24 * e) * (1 - e * 0.3 + e * 0.3 * burn[None, None, :] / burn.max())
    # tooth: tracing paper is smooth -- fine, low-contrast tooth
    tooth = fbm2(rng, H, W, [0.55, 1.1, 2.4], [1.0, 0.7, 0.35])
    tooth = tooth + 1.6 * fib + 0.4 * floc
    tooth = (tooth - tooth.mean()) / tooth.std()
    tooth = 1 / (1 + np.exp(-1.2 * tooth))
    return np.clip(col, 0, 1).astype(np.float32), tooth.astype(np.float32)


def graphite_dark(D, tooth):
    """graphite darkness 0..1 from density, modulated by paper tooth"""
    Dc = np.minimum(D, 1.0)
    thr = 0.5 - 0.45 * Dc
    m = smoothstep(thr - 0.3, thr + 0.3, tooth).astype(np.float32) * 0.7 + 0.45 * tooth
    return (1 - np.exp(-2.05 * D * m)).astype(np.float32)


def downsample(a, f):
    H, W = a.shape[:2]
    return a[:H - H % f, :W - W % f].reshape(H // f, f, W // f, f, *a.shape[2:]).mean(axis=(1, 3))


# ======================================================================================================= PAGE RENDER
class PageRenderer:
    def __init__(self, nb, out):
        self.nb = nb
        self.out = out
        self.cw, self.ch = PAGE_W * SS, PAGE_H * SS
        self.paper, self.tooth = make_paper(PAGE_W, PAGE_H, nb.seed)
        self.canvas = np.zeros((self.ch, self.cw), np.float32)
        self.ghost = np.zeros((self.ch, self.cw), np.float32)
        self.white = np.zeros((self.ch, self.cw), np.float32)
        # samples for all page strokes at canvas scale
        sm = ScreenMap(nb.cam_s, nb.pmap.S * SS, nb.pmap.ox * SS, nb.pmap.oy * SS)
        st = nb.strokes_page
        smp = stroke_samples(st, sm, SS, (-30, -30, self.cw + 30, self.ch + 30))
        o = np.lexsort((smp["u"], smp["sid"]))
        for k in smp:
            smp[k] = smp[k][o]
        self.smp = smp
        bounds = np.searchsorted(smp["sid"], np.arange(len(st) + 1))
        self.bounds = bounds
        self.drawn = np.zeros(len(st), np.int64)
        self.texts = [nb.render_text(t, SS) for t in nb.texts]
        self.text_drawn = [0] * len(self.texts)
        self.smudge = self.make_smudge()
        self.ghost_ds = None
        log("page samples: %d" % len(smp["x"]))

    def make_smudge(self):
        f = 4
        h, w = PAGE_H // f, PAGE_W // f
        S = np.zeros((h, w), np.float32)
        rng = np.random.default_rng(self.nb.seed + 5)
        y, x = np.mgrid[0:h, 0:w].astype(np.float32)
        for (cx, cy, sx, sy, a, dens) in self.nb.smudges:
            cx, cy, sx, sy = cx / f, cy / f, sx / f, sy / f
            ca, sa = math.cos(a), math.sin(a)
            X = (x - cx) * ca + (y - cy) * sa
            Y = -(x - cx) * sa + (y - cy) * ca
            g = np.exp(-0.5 * ((X / sx) ** 2 + (Y / sy) ** 2))
            S += dens * g
        S *= np.clip(1 + 0.45 * fbm2(rng, h, w, [1.5, 5], [0.7, 0.5]), 0.2, 2)
        S = np.clip(S, 0, None)
        S = np.asarray(Image.fromarray(S).resize((PAGE_W, PAGE_H), Image.BICUBIC))
        return np.clip(S, 0, None).astype(np.float32)

    def draw_until(self, prog, tprog):
        """prog: per-stroke target fraction u (0..1); tprog: per-text target fraction"""
        st = self.nb.strokes_page
        smp = self.smp
        sel_main, sel_ghost, sel_white = [], [], []
        for i, s in enumerate(st):
            a, b = self.bounds[i], self.bounds[i + 1]
            if b <= a:
                continue
            uu = smp["u"][a:b]
            k = a + int(np.searchsorted(uu, prog[i], side="right"))
            if k > a + self.drawn[i]:
                rng_ = np.arange(a + self.drawn[i], k)
                {"ghost": sel_ghost, "white": sel_white}.get(s.layer, sel_main).append(rng_)
                if s.layer == "ghost":
                    self.ghost_dirty = True
                self.drawn[i] = k - a
        for sel, cv in ((sel_main, self.canvas), (sel_ghost, self.ghost), (sel_white, self.white)):
            if sel:
                idx = np.concatenate(sel)
                stamp(cv, smp["x"][idx], smp["y"][idx], smp["r"][idx], smp["w"][idx])
        for j, t in enumerate(self.texts):
            if t is None:
                continue
            arr, x0, y0, vec = t
            h, w = arr.shape
            k = int(round(np.clip(tprog[j], 0, 1) * w))
            if k > self.text_drawn[j]:
                c0, c1 = self.text_drawn[j], k
                ys0, ys1 = max(y0, 0), min(y0 + h, self.ch)
                xs0, xs1 = max(x0 + c0, 0), min(x0 + c1, self.cw)
                if ys1 > ys0 and xs1 > xs0:
                    self.canvas[ys0:ys1, xs0:xs1] += arr[ys0 - y0:ys1 - y0, xs0 - x0:xs1 - x0]
                self.text_drawn[j] = k

    def compose(self, ghost_fac=1.0, erased=0.0, smudge_fac=1.0, return_dark=False):
        D = downsample(self.canvas, SS)
        if self.ghost_ds is None or self.ghost_dirty:
            self.ghost_ds = downsample(self.ghost, SS)
            self.ghost_smear = ndimage.gaussian_filter(self.ghost_ds, 5.0)
            self.ghost_dirty = False
        G = self.ghost_ds * (ghost_fac * (1 - erased) + 0.2 * erased) + self.ghost_smear * 0.35 * erased
        dark = graphite_dark(D + G, self.tooth)
        sm = self.smudge * smudge_fac
        ds = (1 - np.exp(-1.6 * sm * (0.35 + 0.9 * self.tooth))).astype(np.float32)
        dark = 1 - (1 - dark) * (1 - ds)
        # eraser leaves the paper slightly brighter where it rubbed
        paper = self.paper
        if erased > 0:
            paper = np.clip(paper + 0.02 * erased * np.clip(self.ghost_smear * 4, 0, 1)[..., None], 0, 1)
        rgb = paper * (1 - dark[..., None] * (1 - GRAPHITE[None, None, :]))
        # white pencil / chalk: sits on the tooth peaks, opaque-ish, over the graphite
        Wd = downsample(self.white, SS)
        mc = smoothstep(0.3, 0.8, self.tooth).astype(np.float32) * 0.85 + 0.2
        wh = (0.92 * (1 - np.exp(-2.4 * Wd * mc))).astype(np.float32)
        rgb = rgb * (1 - wh[..., None]) + CHALK[None, None, :] * wh[..., None]
        img = (np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8)
        if return_dark:
            return img, np.maximum(dark, wh)
        return img


# ======================================================================================================= SCHEDULE
PHASE_WIN = {0: (0, 13, 1.6), 1: (11, 46, 1.7), 2: (43, 58, 1.3), 3: (56, 74, 6.0), 4: (72, 90, 2.8),
             5: (86, 99, 2.6), 6: (96, 101.5, 2.6), 7: (99.5, 104, 3.0)}


def schedule(nb, rng):
    """assign start/duration (in frames) to every page stroke and text, in an artist's order"""
    st = nb.strokes_page
    q = [nb.page_of(s.pts) if s.is3d else s.pts for s in st]
    lens = np.array([arclen(qq)[-1] for qq in q])
    cen = np.array([qq.mean(0) for qq in q])
    items = []   # (phase, sortkey, kind, idx, length)

    def region(p):   # study clusters: plan (top-left), sun (left), arch (bottom-left), elevation (bottom-right)
        return 0 if p[1] < 1150 else (1 if p[1] < 2000 else (2 if p[0] < 1200 else 3))
    for i, s in enumerate(st):
        ph = s.phase
        if ph == 0:
            key = (0 if s.keep else 1, rng.uniform())
        elif ph == 1:
            # exploratory light passes first, then the main passes left->right, ghost early
            lvl = 0 if s.layer == "ghost" else (1 if s.weight < 0.3 else 2)
            key = (lvl, cen[i][0] + rng.uniform(-80, 80))
        elif ph == 2:
            key = (-cen[i][1],)        # rings bottom to top
        elif ph == 3:
            key = (round(cen[i][0] / 160), -cen[i][1] + rng.uniform(-30, 30))
        elif ph == 4:
            key = (region(cen[i]), cen[i][1], cen[i][0])
        elif ph == 5:
            key = (0, cen[i][1], cen[i][0])
        else:
            key = (rng.uniform(),)
        items.append((ph, key, "s", i, lens[i]))
    for j, t in enumerate(nb.texts):
        w = t["size"] * 0.75 * len(t["s"])
        key = (region(t["pos"]) if t["phase"] == 4 else 0, t["pos"][1] + 1.0, t["pos"][0])
        items.append((t["phase"], key, "t", j, w))
    starts_s = np.zeros(len(st))
    durs_s = np.ones(len(st))
    starts_t = np.zeros(len(nb.texts))
    durs_t = np.ones(len(nb.texts))
    for ph, (a, b, conc) in PHASE_WIN.items():
        its = [it for it in items if it[0] == ph]
        if not its:
            continue
        its.sort(key=lambda it: it[1])
        d = np.array([max(it[4], 10.0) ** 0.55 for it in its])
        tot = d[:-1].sum() / conc + d[-1]
        f = (b - a) / tot
        t = a
        for it, dd in zip(its, d):
            if it[2] == "s":
                starts_s[it[3]], durs_s[it[3]] = t, dd * f
            else:
                starts_t[it[3]], durs_t[it[3]] = t, dd * f
            t += dd * f / conc
    return starts_s, durs_s, starts_t, durs_t


# ======================================================================================================= MAIN STEPS
def render_page_and_anim(nb, out, anim=True):
    rng = np.random.default_rng(nb.seed + 17)
    pr = PageRenderer(nb, out)
    pr.ghost_dirty = True
    st = nb.strokes_page
    ss, ds, ts, dt = schedule(nb, rng)
    for r_, i in enumerate(np.argsort(ss, kind="stable")):
        st[i].order = int(r_)
    for s in nb.strokes:
        if s.new:
            s.order = len(st) + 1
    N = N_PAGE_FRAMES
    os.makedirs(os.path.join(out, "page"), exist_ok=True)
    pen = []
    pool = ThreadPoolExecutor(4)
    futs = []
    ERASE = (40.0, 43.0)
    smp = pr.smp

    def pos_of(i, u):
        a, b = pr.bounds[i], pr.bounds[i + 1]
        if b <= a:
            q = nb.page_of(st[i].pts[:1]) if st[i].is3d else st[i].pts[:1]
            return q[0] / [PAGE_W, PAGE_H], 0.0
        k = min(a + int(np.searchsorted(smp["u"][a:b], u)), b - 1)
        return np.array([smp["x"][k] / pr.cw, smp["y"][k] / pr.ch]), float(np.clip(smp["p"][k], 0, 1))

    # pen events: strokes & texts sorted by start
    ev = [(ss[i], ds[i], "s", i) for i in range(len(st))] + [(ts[j], dt[j], "t", j) for j in range(len(nb.texts))]
    ev.sort()

    def ev_pos(e, u):
        if e[2] == "s":
            return pos_of(e[3], u)
        t = pr.texts[e[3]]
        if t is None:
            return np.array([0.5, 0.5]), 0.0
        arr, x0, y0, vec = t
        h, w = arr.shape
        return np.array([(x0 + u * w) / pr.cw, (y0 + h * 0.62) / pr.ch]), 0.6

    frames = range(N) if anim else [N - 1]
    for f in frames:
        tt = f + 1.0 if f < N - 1 else 1e9
        prog = ease_stroke((tt - ss) / ds)
        tprog = np.clip((tt - ts) / dt, 0, 1)
        pr.draw_until(prog, tprog)
        erased = sstep(ERASE[0], ERASE[1], tt)
        smf = sstep(70, 80, tt)
        if f == N - 1:
            img, dark = pr.compose(1.0, 1.0, 1.0, return_dark=True)
            Image.fromarray(img).save(os.path.join(out, "page_final.png"), optimize=False)
            a = (np.clip(dark, 0, 1) * 255 + 0.5).astype(np.uint8)
            rgba = np.dstack([np.full_like(a, 255)] * 3 + [a])
            Image.fromarray(rgba, "RGBA").save(os.path.join(out, "lines_white.png"))
            log("page_final.png written")
        else:
            img = pr.compose(1.0, erased, smf)
        if anim:
            def save(img=img, f=f):
                Image.fromarray(img).resize((1600, 2400), Image.LANCZOS).save(
                    os.path.join(out, "page", "page_%04d.jpg" % f), quality=92)
            futs.append(pool.submit(save))
            # pen
            act = [e for e in ev if e[0] <= tt < e[0] + e[1]]
            if act:
                e = max(act, key=lambda e: e[0])
                u = float(ease_stroke((tt - e[0]) / e[1]))
                p, pres = ev_pos(e, u)
                pen.append(dict(x=round(float(p[0]), 5), y=round(float(p[1]), 5), pressure=round(pres, 3),
                                down=bool(pres > 0.02)))
            else:
                done = [e for e in ev if e[0] + e[1] <= tt]
                nxt = [e for e in ev if e[0] > tt]
                if done and nxt:
                    e0 = max(done, key=lambda e: e[0] + e[1])
                    e1 = min(nxt, key=lambda e: e[0])
                    pa, _ = ev_pos(e0, 1.0)
                    pb, _ = ev_pos(e1, 0.0)
                    k = sstep(e0[0] + e0[1], e1[0], tt)
                    p = pa + (pb - pa) * k
                elif done:
                    p, _ = ev_pos(max(done, key=lambda e: e[0] + e[1]), 1.0)
                    p = p + np.array([0.04, 0.03]) * sstep(100, 104, tt)    # hand lifts away at the end
                else:
                    p, _ = ev_pos(nxt[0], 0.0)
                pen.append(dict(x=round(float(p[0]), 5), y=round(float(p[1]), 5), pressure=0.0, down=False))
            if f % 10 == 0:
                log("page frame %d" % f)
    for fu in futs:
        fu.result()
    if anim:
        json.dump(dict(fps=FPS, frames=len(pen), page_size=[PAGE_W, PAGE_H], coords="page-normalised, y down",
                       pen=pen), open(os.path.join(out, "pen.json"), "w"))
    return pr


def write_sketch3d(nb, out):
    out3 = []
    npts = 0
    st3 = [s for s in nb.strokes if s.is3d]
    for s in st3:
        P = s.pts
        n = len(P)
        # decimate: keep enough points to hold the wobble, budget ~22k total
        step = max(1, int(round(n / max(4, min(n, 6 + arclen(nb.page_of(P))[-1] / 22)))))
        idx = np.unique(np.r_[np.arange(0, n, step), n - 1])
        npts += len(idx)
        out3.append(dict(kind={"accent": "fin", "fin": "fin", "ring": "ring", "construction": "construction",
                               "hatch": "hatch"}[s.kind],
                         accent=s.kind == "accent", weight=round(float(min(1.0, s.weight)), 3), order=int(s.order),
                         width=round(s.width / 4.3, 3), layer=s.layer, transition_only=bool(s.new),
                         points=np.round(P[idx], 2).tolist(), pressure=np.round(np.clip(s.pres[idx], 0, 1), 2).tolist()))
    json.dump(dict(tower=nb.meta.get("tower"), units="metres, world, z up", camera="sketch_cam", seed=nb.seed,
                   count=len(out3), points=npts, strokes=out3), open(os.path.join(out, "sketch3d.json"), "w"),
              separators=(",", ":"))
    log("sketch3d.json: %d strokes, %d points" % (len(out3), npts))


# ===================================================================================================== TRANSITION
_TR = {}


def lerp(a, b, t):
    return a + (b - a) * t


def tr_map(c, scale=1.0):
    """screen map for camera blend c in [0,1] at frame scale"""
    nb = _TR["nb"]
    e = lerp(nb.cam_s.eye, nb.cam_a.eye, c)
    t = lerp(nb.cam_s.target, nb.cam_a.target, c)
    cam = Cam(e, t, 24, 36)
    k0, k1 = nb.cam_s.k, nb.cam_a.k
    cam.k = lerp(k0, k1, c)
    S0, ox0, oy0 = _TR["S0"], _TR["ox0"], _TR["oy0"]
    S1, ox1, oy1 = k1 * TR_W, TR_W / 2, TR_H / 2
    S = math.exp(lerp(math.log(S0), math.log(S1), c))
    return ScreenMap(cam, S * scale, lerp(ox0, ox1, c) * scale, lerp(oy0, oy1, c) * scale)


def tr_lines(s_time, scale, c=None, only_tower=False, fixed_op=None):
    """luminous line intensity image at TR res (float) for time s_time (seconds)"""
    nb = _TR["nb"]
    st = _TR["strokes"]
    if c is None:
        c = float(ease_cam(s_time))
    sm = tr_map(c, scale)
    W, H = TR_W * scale, TR_H * scale
    canvas = np.zeros((H, W), np.float32)
    zr = np.array([s.zrank for s in st])
    use = []
    opac = []
    for i, s in enumerate(st):
        if only_tower and s.kind not in ("fin", "accent", "ring", "hatch"):
            continue
        if fixed_op is not None:
            o = fixed_op
        else:
            # lighting wave base -> crown
            d0 = 0.25 + 0.45 * zr[i] + (0.0 if s.kind != "construction" else -0.1)
            lit = sstep(d0, d0 + 0.4, s_time)
            fade_end = sstep(2.95, 3.9, s_time)
            if s.kind == "construction":
                endo = 0.42 if s.keep else 0.06
            elif s.kind == "hatch":
                endo = 0.08
            else:
                endo = 0.19
            o = lit * lerp(1.0, endo, fade_end)
            if s.new:
                o *= sstep(0.3, 0.5, s_time)
        if o > 0.003:
            use.append(i)
            opac.append(o * s.lum * (0.6 if s.kind == "hatch" else 1.0))
    if not use:
        return np.zeros((TR_H, TR_W), np.float32)
    sub = [st[i] for i in use]
    # page-outside reveal attribute: distance outside the page rect in page px (by sketch mapping)
    def outd(s):
        if not s.is3d:
            return np.zeros(len(s.pts))
        q = nb.page_of(s.pts)
        dx = np.maximum(np.maximum(-q[:, 0], q[:, 0] - PAGE_W), 0)
        dy = np.maximum(np.maximum(-q[:, 1], q[:, 1] - PAGE_H), 0)
        return np.hypot(dx, dy)
    ws = (1.0 / 3.03) * (1 + 0.35 * c) * scale
    smp = stroke_samples(sub, sm, 1.0, (-10, -10, W + 10, H + 10), width_scale=1.0, extra_attr=outd)
    # widths: page px -> frame px
    sid = smp["sid"]
    widths = np.array([s.width for s in sub]) * ws
    p = smp["p"]
    r = np.maximum(0.5 * widths[sid] * (0.55 + 0.45 * np.clip(p, 0, 1.2)), 0.5)
    w = np.array([s.weight for s in sub])[sid] * np.clip(p, 0, 1.3) * 0.6 / (2 * r) * np.array(opac)[sid]
    # reveal: progressive drawing for the 'new' strokes, and beyond-the-page extension
    R = 4000 * sstep(0.3, 1.5, s_time) ** 1.5 if fixed_op is None else 1e9
    keep = smp["extra"] <= R
    newp = np.array([s.new for s in sub])[sid]
    if fixed_op is None:
        keep &= ~newp | (smp["u"] <= float(ease_stroke((s_time - 0.35) / 0.9)))
    stamp(canvas, smp["x"][keep], smp["y"][keep], r[keep], w[keep])
    D = downsample(canvas, scale)
    return (1 - np.exp(-1.9 * D)).astype(np.float32)


def ease_cam(s):
    t = np.clip((s - 1.0) / 2.0, 0, 1)
    return t * t * t * (t * (6 * t - 15) + 10)


def tr_frame(k):
    nb = _TR["nb"]
    s = k / FPS
    I = tr_lines(s, 2)
    # restrained glow
    g = ndimage.gaussian_filter(I, 2.2) * 0.22 + ndimage.gaussian_filter(I, 9) * 0.09
    L = np.clip(I * 0.8 + g * 0.85, 0, 1.4)
    a = sstep(0.0, 0.85, s)
    pf = _TR["page_frame"]
    bg = _TR["dark_bg"]
    arr = _TR["arrival"]
    base = pf * (1 - a) + bg * a
    xd = sstep(3.0, 3.85, s)
    if xd > 0:
        base = base * (1 - xd) + arr * xd
    lc = LIGHT[None, None, :] * L[..., None]
    out = 1 - (1 - base) * (1 - np.clip(lc, 0, 1))
    img = (np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8)
    Image.fromarray(img).save(os.path.join(_TR["out"], "transition", "tr_%04d.jpg" % k), quality=93)
    return k


def setup_transition(nb, out, arrival_path):
    pg = Image.open(os.path.join(out, "page_final.png")).convert("RGB")
    ph = int(round(TR_H * 1.1))
    pw = int(round(ph * PAGE_W / PAGE_H))
    sc = ph / PAGE_H
    px0 = (TR_W - pw) / 2
    py0 = (TR_H - ph) / 2
    y, x = np.mgrid[0:TR_H, 0:TR_W].astype(np.float32)
    # dark desk with a soft pool of light, and the page's shadow
    rr = np.hypot((x - TR_W / 2) / TR_W, (y - TR_H / 2) / TR_H)
    desk = DARK[None, None, :] + np.array([0.035, 0.03, 0.024])[None, None, :] * np.exp(-(rr / 0.45) ** 2)[..., None]
    sh = np.zeros((TR_H, TR_W), np.float32)
    x0i, x1i = int(px0 + 14), int(px0 + pw + 14)
    sh[max(int(py0 + 18), 0):min(int(py0 + ph + 18), TR_H), x0i:x1i] = 1
    sh = ndimage.gaussian_filter(sh, 22)
    desk = desk * (1 - 0.65 * sh[..., None])
    pf = desk.copy()
    pimg = np.asarray(pg.resize((pw, ph), Image.LANCZOS), np.float32) / 255.0
    ys0 = int(round(py0))
    xs0 = int(round(px0))
    yy0, yy1 = max(ys0, 0), min(ys0 + ph, TR_H)
    pf[yy0:yy1, xs0:xs0 + pw] = pimg[yy0 - ys0:yy1 - ys0]
    _TR["page_frame"] = pf.astype(np.float32)
    dark = np.broadcast_to(DARK[None, None, :], (TR_H, TR_W, 3)).astype(np.float32)
    dark = dark + np.array([0.012, 0.012, 0.014])[None, None, :] * np.exp(-(rr / 0.6) ** 2)[..., None]
    _TR["dark_bg"] = dark.astype(np.float32)
    if arrival_path and os.path.exists(arrival_path):
        a = Image.open(arrival_path).convert("RGB").resize((TR_W, TR_H), Image.LANCZOS)
        _TR["arrival"] = np.asarray(a, np.float32) / 255.0
    else:
        t = (y / TR_H)[..., None]
        top = np.array([0.04, 0.05, 0.075])
        hor = np.array([0.13, 0.12, 0.13])
        gnd = np.array([0.035, 0.037, 0.04])
        hy = 0.62
        sky = top + (hor - top) * (t / hy) ** 1.6
        ground = hor + (gnd - hor) * np.clip((t - hy) / (1 - hy), 0, 1) ** 0.5
        _TR["arrival"] = np.where(t < hy, sky, ground).astype(np.float32)
    _TR["nb"] = nb
    _TR["out"] = out
    _TR["S0"] = nb.pmap.S * sc
    _TR["ox0"] = px0 + nb.pmap.ox * sc
    _TR["oy0"] = py0 + nb.pmap.oy * sc
    _TR["strokes"] = [s for s in nb.strokes if s.is3d and s.layer != "ghost"]


def render_transition(nb, out, arrival_path, workers):
    os.makedirs(os.path.join(out, "transition"), exist_ok=True)
    setup_transition(nb, out, arrival_path)
    import multiprocessing as mp
    ctx = mp.get_context("fork")
    with ctx.Pool(workers) as pool:
        for k in pool.imap_unordered(tr_frame, range(N_TR_FRAMES)):
            if k % 12 == 0:
                log("transition frame %d" % k)
    # arrival lines / RGBA
    I = tr_lines(5.0, 2, c=1.0, only_tower=True, fixed_op=1.0)
    a = (np.clip(I, 0, 1) * 255 + 0.5).astype(np.uint8)
    Image.fromarray(np.dstack([np.full_like(a, 255)] * 3 + [a]), "RGBA").save(os.path.join(out, "arrival_lines.png"))
    log("arrival_lines.png written")
    if shutil.which("ffmpeg"):
        pat = os.path.join(out, "transition", "tr_%04d.jpg")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", pat, "-c:v", "libx264",
                        "-pix_fmt", "yuv420p", "-crf", "18", "-preset", "slow", "-movflags", "+faststart",
                        os.path.join(out, "transition.mp4")], check=True)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", pat, "-c:v", "libvpx-vp9",
                        "-pix_fmt", "yuv420p", "-b:v", "0", "-crf", "30", "-row-mt", "1", "-deadline", "good",
                        "-cpu-used", "2", os.path.join(out, "transition.webm")], check=True)
        log("transition.mp4 / .webm written")
    else:
        log("ffmpeg not found: frames only")


def contact_sheet(out):
    try:
        ims = [Image.open(os.path.join(out, "page_final.png"))]
        for f in (20, 60, 103):
            ims.append(Image.open(os.path.join(out, "page", "page_%04d.jpg" % f)))
        trs = [Image.open(os.path.join(out, "transition", "tr_%04d.jpg" % f)) for f in (0, 30, 60, 95)]
    except FileNotFoundError as e:
        log("contact sheet skipped:", e)
        return
    th = 1050
    tw = int(th * 2 / 3)
    gap = 16
    W = 4 * tw + 5 * gap
    trw = (W - 3 * gap) // 2
    trh = int(trw * 9 / 16)
    H = th + 2 * trh + 4 * gap
    sheet = Image.new("RGB", (W, H), (18, 18, 20))
    for i, im in enumerate(ims):
        sheet.paste(im.convert("RGB").resize((tw, th), Image.LANCZOS), (gap + i * (tw + gap), gap))
    for i, im in enumerate(trs):
        sheet.paste(im.resize((trw, trh), Image.LANCZOS),
                    (gap + (i % 2) * (trw + gap), th + 2 * gap + (i // 2) * (trh + gap)))
    sheet.save(os.path.join(out, "review.jpg"), quality=90)
    log("review.jpg written")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--lines", required=True)
    ap.add_argument("--cameras", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--arrival-image", default=None)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--only", default="all", choices=["page", "anim", "transition", "all"])
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    nb = Notebook(a.lines, a.cameras, a.seed)
    nb.build()
    nb.strokes_page = [s for s in nb.strokes if not s.new]
    for i, s in enumerate(nb.strokes):
        s.order = i
    if a.only in ("page", "anim", "all"):
        render_page_and_anim(nb, a.out, anim=a.only in ("anim", "all"))
        # order = artist's drawing order (start time)
        write_sketch3d(nb, a.out)
    if a.only in ("transition", "all"):
        if not os.path.exists(os.path.join(a.out, "page_final.png")):
            render_page_and_anim(nb, a.out, anim=False)
        render_transition(nb, a.out, a.arrival_image, a.workers)
    if a.only in ("all", "transition"):
        contact_sheet(a.out)
    log("done")


if __name__ == "__main__":
    main()
