#!/usr/bin/env python3
"""Photo -> architectural graphite sketch, pixel-registered to the photograph.

Deterministic, classical image analysis only (no generative models, no network):

  1. load + optional auto-trim of portfolio-crop borders, upsample 2x (Lanczos)
  2. analysis: luminance, colour+value edge strength (Lab gradients, so equal-value colour boundaries
     count), edge-aware tone, MiDaS depth (given), sky / clutter / vegetation masks
  3. ruled lines: LSD segments -> collinear merge -> vanishing points (RANSAC)
     -> classify (profile / primary / detail) by depth discontinuity, sky contact, contrast, colour
     edge evidence, length and perspective consistency; every plate gets a clear weight hierarchy
     (rank-based promotion, length budgets); landscape edges one weight lighter -> snap to VPs
  4. major forms: long large-scale edges found at 1/4 size (a canopy's sweep, a bowl's tiers), each point
     snapped back to the strongest fine edge along its normal, drawn at profile / primary weight
  5. contours: sky silhouette, colour-region boundaries (graph segmentation of the mean-shift plate) and
     colour+value Canny edges, vectorised like a draughtsman's strokes (Douglas-Peucker, cut at corners,
     wiggles rejected), weighted by edge strength
  6. construction: perspective rays through key corners, horizon, corner overshoots
  7. tone: mean-shift value map (crisp, edge-aligned facets; lattices closed into masses) quantised
     into value bands capped by area (most of the paper stays white) -> block hatching, each patch along
     its own dominant edge direction, perspective-aligned cross-hatch in the darkest bands; sparse
     glass-reflection streaks
  8. raster: every stroke is a tapered, wobbling vector polyline rendered at 2x with coverage x
     paper-tooth grain response (graphite catches the tooth; ruled lines are pressed harder)

Line weights (STYLE) are sized for a plate shown ~1000-1500 px wide (profile ~2.5 px there).

Outputs (in --out), all at 2x the trimmed source, pixel-registered to each other:
  photo.jpg     trimmed photo, Lanczos 2x (the frame everything aligns to)
  sketch.png    RGB composite: paper, then tone, then lines (straight-alpha "over")
  lines.png     RGBA graphite lines (alpha = graphite coverage incl. paper-tooth grain)
  tone.png      RGBA hatching / shading only
  paper.png     1024^2 seamless paper tile, used 1:1 in sketch pixels, tiled from (0,0)
                (also copied once to the parent folder as a shared file)
  strokes.json  {w,h,strokes:[{pts (0..1), width (px at w x h), kind, order, pressure}]} in drawing
                order: construction -> profile -> primary -> detail -> hatch (light layers first)
  check.jpg     photo | sketch | 50% overlay
The log prints registration checks (see alignment_report).

    python3 sketch.py --in PHOTO --depth DEPTH --out DIR [--trim auto|none|L,T,R,B]
"""
import argparse
import json
import math
import os
import sys
import time
import zlib

import cv2
import numpy as np
from scipy import ndimage as ndi

cv2.setNumThreads(2)

GRAPHITE = np.array([62, 62, 67], np.float32)        # dark grey graphite (RGB), never pure black
PAPER_RGB = np.array([242, 237, 225], np.float32)    # warm off-white
PAPER_TILE = 1024
DETAIL_BUDGET = 18.0   # total length of 'detail' lines, in image diagonals
PRIMARY_BUDGET = 18.0  # ... of 'primary' lines (the excess becomes detail)
PROFILE_MIN = 1.2      # every plate gets at least this much profile-weight line (promoted by rank) ...
PRIMARY_MIN = 5.0      # ... and this much primary-weight line, when the evidence is there
CURVE_BUDGET = 22.0    # freehand contours (region boundaries, colour edges), in image diagonals
MIN_PIECE = 28.0       # shortest vectorised contour piece, px @2x
MAJOR_BUDGET = 5.0     # long large-scale form edges (found at 1/4 size, snapped to the fine edge)
HATCH_STEP = 3.2       # px @2x of the ruled hatching set: band 1 every 4th line, band 2 every 2nd, band 4 all
HATCH_W = 2.1          # hatching stroke width, px @2x: each stroke visible as a line, not grey fuzz
TONE_CAPS = (0.34, 0.20, 0.11, 0.05)   # max share of the (non-sky) drawing hatched at >= band 1..4
T0 = time.time()


def log(*a):
    print(f"[{time.time() - T0:6.1f}s]", *a, flush=True)


# ----------------------------------------------------------------------------- utils
def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def periodic_noise(n, rng, f_lo, f_hi, slope=0.0, aniso=1.0):
    """Tileable band-limited noise (FFT), rank-normalised to [0,1]."""
    fy = np.fft.fftfreq(n)[:, None]
    fx = np.fft.fftfreq(n)[None, :]
    f = np.sqrt((fx * aniso) ** 2 + fy ** 2) * n
    amp = np.where((f >= f_lo) & (f <= f_hi), 1.0, 0.0)
    amp = amp * np.maximum(f, 1e-6) ** (-slope)
    ph = rng.standard_normal((n, n)) + 1j * rng.standard_normal((n, n))
    z = np.real(np.fft.ifft2(amp * ph)).astype(np.float32)
    r = z.ravel().argsort().argsort().reshape(n, n).astype(np.float32)
    return r / (n * n - 1)


def sample(img, xs, ys, order=1):
    return ndi.map_coordinates(img, [np.asarray(ys, np.float64), np.asarray(xs, np.float64)],
                               order=order, mode='nearest')


# ----------------------------------------------------------------------------- paper
def make_paper(seed=7):
    """Tileable warm paper: low-frequency mottling + tooth + fibres. Returns (rgb float 0..255, tooth 0..1)."""
    n = PAPER_TILE
    rng = np.random.default_rng(seed)
    mott = periodic_noise(n, rng, 1, 14, slope=1.0) - 0.5
    cloud = periodic_noise(n, rng, 10, 60, slope=0.5) - 0.5
    # tooth: fine grain, slightly elongated (paper laid direction), plus a coarser "felt" component
    tooth_f = periodic_noise(n, rng, 120, 340, aniso=1.6)
    tooth_c = periodic_noise(n, rng, 40, 120)
    tooth = 0.68 * tooth_f + 0.32 * tooth_c
    tooth = tooth.ravel().argsort().argsort().reshape(n, n).astype(np.float32) / (n * n - 1)
    # fibres: short curved hairlines, wrapped so the tile stays seamless
    fib = np.zeros((n, n), np.float32)
    for _ in range(2600):
        x, y = rng.uniform(0, n, 2)
        L = rng.uniform(8, 55)
        a = rng.uniform(0, math.pi)
        curv = rng.normal(0, 0.03)
        k = max(3, int(L / 4))
        pts = []
        for i in range(k):
            pts.append((x, y))
            a += curv * 4
            x += math.cos(a) * L / k
            y += math.sin(a) * L / k
        pts = np.array(pts, np.float32)
        val = rng.choice([-1.0, 1.0], p=[0.35, 0.65]) * rng.uniform(0.4, 1.0)
        for dx in (-n, 0, n):
            for dy in (-n, 0, n):
                p = ((pts + (dx, dy)) * 16).astype(np.int32)
                cv2.polylines(fib, [p], False, float(val), 1, cv2.LINE_AA, shift=4)
    fib = cv2.GaussianBlur(fib, (0, 0), 0.6)
    lum = 1.0 + 0.012 * mott + 0.006 * cloud + 0.020 * (tooth - 0.5) + 0.018 * fib
    rgb = PAPER_RGB[None, None, :] * lum[..., None]
    rgb[..., 2] -= 2.0 * mott  # warm/cool drift in the mottling
    return np.clip(rgb, 0, 255).astype(np.float32), tooth


def tile(arr, H, W):
    n = arr.shape[0]
    ry, rx = -(-H // n), -(-W // n)
    reps = (ry, rx) + (1,) * (arr.ndim - 2)
    return np.tile(arr, reps)[:H, :W]


# ----------------------------------------------------------------------------- loading
def detect_trim(bgr):
    """Find portfolio-crop artefacts: a light panel strip with a ruled border hugging an edge,
    or uniform borders. Returns (l, t, r, b) pixels to remove."""
    g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
    h, w = g.shape
    out = []
    views = (g, g.T, g[:, ::-1], g[::-1].T)  # left, top, right, bottom -> that side at column 0
    for a in views:
        hh, ww = a.shape
        lim = max(3, int(0.06 * ww))
        dif = np.abs(np.diff(a[:, :lim + 1], axis=1))         # (hh, lim)
        frac = (dif > 35).mean(axis=0)
        cand = np.where(frac > 0.45)[0]
        cut = 0
        if len(cand):
            cut = int(cand.max()) + 2
        # uniform border columns (scanner/crop fill)
        k = 0
        while k < lim and a[:, k].std() < 3.0 and (a[:, k].mean() > 235 or a[:, k].mean() < 20):
            k += 1
        cut = max(cut, k)
        out.append(cut)
    return tuple(out)


def load(photo_path, depth_path, trim):
    bgr = cv2.imread(photo_path, cv2.IMREAD_COLOR)
    if bgr is None:
        sys.exit(f"cannot read {photo_path}")
    h0, w0 = bgr.shape[:2]
    if trim == 'auto':
        l, t, r, b = detect_trim(bgr)
    elif trim in (None, 'none', ''):
        l = t = r = b = 0
    else:
        l, t, r, b = [int(v) for v in trim.split(',')]
    log(f"photo {w0}x{h0}  trim l={l} t={t} r={r} b={b}")
    bgr = bgr[t:h0 - b, l:w0 - r]
    dep = None
    if depth_path and os.path.exists(depth_path):
        d = cv2.imread(depth_path, cv2.IMREAD_UNCHANGED)
        if d.ndim == 3:
            d = d[..., 0]
        d = d.astype(np.float32) / (65535.0 if d.dtype == np.uint16 else 255.0)
        d = cv2.resize(d, (w0, h0), interpolation=cv2.INTER_CUBIC)  # depth covers the untrimmed frame
        dep = d[t:h0 - b, l:w0 - r]
    h, w = bgr.shape[:2]
    H, W = 2 * h, 2 * w
    bgr2 = cv2.resize(bgr, (W, H), interpolation=cv2.INTER_LANCZOS4)
    if dep is None:
        dep = np.zeros((h, w), np.float32)
    dep2 = cv2.resize(dep, (W, H), interpolation=cv2.INTER_CUBIC)
    return bgr2, dep2, (l, t, r, b), (w0, h0)


# ----------------------------------------------------------------------------- analysis
class Scene:
    pass


def analyse(bgr, dep):
    S = Scene()
    S.bgr = bgr
    H, W = bgr.shape[:2]
    S.H, S.W = H, W
    S.diag = math.hypot(W, H)
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    L = lab[..., 0] / 255.0
    S.L = L
    S.Lsm = cv2.GaussianBlur(L, (0, 0), 1.2)
    S.Ltone = cv2.ximgproc.guidedFilter(L, L, 10, 0.004)
    S.Lflat = cv2.ximgproc.guidedFilter(L, cv2.GaussianBlur(L, (0, 0), 3), 28, 0.01)
    gx = cv2.Scharr(S.Lsm, cv2.CV_32F, 1, 0) / 16.0
    gy = cv2.Scharr(S.Lsm, cv2.CV_32F, 0, 1) / 16.0
    S.gx, S.gy = gx, gy
    S.gmag = np.sqrt(gx * gx + gy * gy)
    # depth: normalise robustly, near = 1
    lo, hi = np.percentile(dep, [0.5, 99.5])
    D = np.clip((dep - lo) / max(hi - lo, 1e-6), 0, 1)
    S.D = cv2.GaussianBlur(D, (0, 0), 1.5)
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV_FULL)
    S.hue = hsv[..., 0].astype(np.float32) * (360.0 / 256.0)
    S.sat = hsv[..., 1].astype(np.float32) / 255.0
    S.val = hsv[..., 2].astype(np.float32) / 255.0
    # local texture
    m1 = cv2.GaussianBlur(L, (0, 0), 5)
    m2 = cv2.GaussianBlur(L * L, (0, 0), 5)
    S.lstd = np.sqrt(np.maximum(m2 - m1 * m1, 0))
    # sky: far, smooth, bright-ish, blue or neutral, connected to the top edge
    blue = (S.hue > 180) & (S.hue < 300) & (S.sat > 0.15)          # blue .. twilight violet
    neutral_bright = (S.sat < 0.15) & (L > 0.62)                     # overcast / clouds
    green = (S.hue > 70) & (S.hue < 170) & (S.sat > 0.2)
    # depth leads: MiDaS puts sky at ~0; colour only vetoes foliage and dark masses
    cand = (S.D < 0.07) & (S.lstd < 0.06) & (L > 0.25) & ~green & (blue | neutral_bright | (S.D < 0.03))
    # MiDaS sometimes fails on flat render skies: accept very smooth blue regions in the far half too
    cand |= (S.lstd < 0.012) & blue & (L > 0.25) & (S.D < np.median(S.D))
    # ... and on very smooth, saturated blue/violet dusk skies wherever depth is (top-connected only, below)
    cand |= (S.lstd < 0.006) & blue & (S.sat > 0.3) & (L > 0.2)
    cand = cv2.morphologyEx(cand.astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    n, lab_cc = cv2.connectedComponents(cand, connectivity=4)
    top = np.unique(lab_cc[:max(2, H // 40), :])
    top = top[top > 0]
    # sky seen through openings (not touching the top): large, clearly blue, among the farthest
    n_c, _, st_s, _ = cv2.connectedComponentsWithStats(cand, connectivity=4)
    extra = [i for i in range(1, n_c) if st_s[i, cv2.CC_STAT_AREA] > 0.01 * H * W and i not in set(top)]
    extra = [i for i in extra if (blue[lab_cc == i].mean() > 0.6 and S.D[lab_cc == i].mean() < 0.06)]
    sky = np.isin(lab_cc, np.r_[top, extra].astype(int))
    sky = cv2.morphologyEx(sky.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8)).astype(bool)
    # fill small holes inside sky (birds, lamp heads)
    inv = (~sky).astype(np.uint8)
    n2, lab2, st2, _ = cv2.connectedComponentsWithStats(inv, connectivity=4)
    for i in range(1, n2):
        if st2[i, cv2.CC_STAT_AREA] < 0.006 * H * W and S.D[lab2 == i].mean() < 0.15:
            sky[lab2 == i] = True
    if sky.any():
        # snap the boundary onto the actual silhouette: watershed in the uncertain band
        k = np.ones((3, 3), np.uint8)
        sure = cv2.erode(sky.astype(np.uint8), k, iterations=4)
        maybe = cv2.dilate(sky.astype(np.uint8), k, iterations=14)
        markers = np.zeros((H, W), np.int32)
        markers[sure > 0] = 1
        markers[maybe == 0] = 2
        cv2.watershed(cv2.GaussianBlur(bgr, (0, 0), 1.0), markers)
        sky = markers == 1
        sky = cv2.morphologyEx(sky.astype(np.uint8), cv2.MORPH_OPEN, k).astype(bool)
    S.sky = sky
    S.skyf = cv2.GaussianBlur(sky.astype(np.float32), (0, 0), 2.0)
    # clutter: saturated warm safety colours (cones, barriers, cranes, signage)
    warm = ((S.hue < 50) | (S.hue > 345)) & (S.sat > 0.45) & (S.val > 0.25)
    yellow = (S.hue >= 40) & (S.hue < 70) & (S.sat > 0.5) & (S.val > 0.35)
    clutter = (warm | yellow).astype(np.uint8)
    clutter = cv2.morphologyEx(clutter, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    # only small blobs are clutter (cones, barriers, signs); large warm areas are architecture
    # (brick, rust-primed steel, timber) and stay in the drawing
    n, lab_c, st_c, _ = cv2.connectedComponentsWithStats(clutter, connectivity=8)
    big = np.where(st_c[:, cv2.CC_STAT_AREA] > 0.004 * H * W)[0]
    big = big[big > 0]
    if len(big):
        clutter[np.isin(lab_c, big)] = 0
    clutter = cv2.dilate(clutter, np.ones((9, 9), np.uint8))
    S.clutter = clutter.astype(bool)
    S.clutterf = cv2.GaussianBlur(S.clutter.astype(np.float32), (0, 0), 4)
    # glass: cool hue, moderately saturated, not sky
    S.glass = (~sky) & (S.hue > 150) & (S.hue < 250) & (S.sat > 0.12) & (S.D < 0.75)
    # vegetation (lawn, trees): landscape is drawn lighter than the architecture it frames
    veg = ((S.hue > 60) & (S.hue < 165) & (S.sat > 0.22) & (S.val > 0.12)).astype(np.uint8)
    veg = cv2.morphologyEx(veg, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    S.vegf = cv2.GaussianBlur(veg.astype(np.float32), (0, 0), 3.0)
    # structural edge strength: luminance AND colour (Lab) gradients, so edges between equal-value colours
    # (red roof on green lawn in a rendering) count as much as value steps; 1.0 ~ a strong edge of this plate
    labs = cv2.GaussianBlur(lab / 255.0, (0, 0), 1.6)
    e2 = np.zeros((H, W), np.float32)
    bx = np.zeros((H, W), np.float32)
    by = np.zeros((H, W), np.float32)
    bm = np.zeros((H, W), np.float32)
    for ch, wgt in ((0, 1.0), (1, 0.7), (2, 0.7)):
        cx = cv2.Scharr(labs[..., ch], cv2.CV_32F, 1, 0) / 16.0
        cy = cv2.Scharr(labs[..., ch], cv2.CV_32F, 0, 1) / 16.0
        m = wgt * (cx * cx + cy * cy)
        e2 += m
        sel = m > bm                         # strongest channel's gradient direction (for edge thinning)
        bm = np.where(sel, m, bm)
        sw = math.sqrt(wgt)
        bx = np.where(sel, cx * sw, bx)
        by = np.where(sel, cy * sw, by)
    E = np.sqrt(e2)
    ref = max(float(np.percentile(E[~sky] if (~sky).any() else E, 99.0)), 1e-6)
    S.E = np.clip(E / ref, 0, 1.5).astype(np.float32)
    S.Egx, S.Egy = bx / ref, by / ref
    log(f"analysis: sky {sky.mean():.1%} clutter {S.clutter.mean():.1%} glass {S.glass.mean():.1%}")
    return S


# ----------------------------------------------------------------------------- segments
def detect_segments(S):
    g8 = np.clip(S.Lsm * 255, 0, 255).astype(np.uint8)
    # local contrast equalisation so mullions on the shaded facade are found as well as sunlit ones
    g8 = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8)).apply(g8)
    lsd = cv2.createLineSegmentDetector(cv2.LSD_REFINE_STD)
    segs = []
    for scale_img, f in ((g8, 1.0), (cv2.resize(g8, (S.W // 2, S.H // 2), interpolation=cv2.INTER_AREA), 2.0)):
        out = lsd.detect(scale_img)[0]
        if out is not None:
            # pixel-centre convention: x_full = f * x_small + (f - 1) / 2
            segs.append(out.reshape(-1, 4) * f + 0.5 * (f - 1))
    seg = np.concatenate(segs, 0).astype(np.float64)
    ln = np.hypot(seg[:, 2] - seg[:, 0], seg[:, 3] - seg[:, 1])
    seg = seg[ln >= 10]
    log(f"LSD raw segments: {len(seg)}")
    return seg


def seg_geom(seg):
    d = seg[:, 2:4] - seg[:, 0:2]
    ln = np.hypot(d[:, 0], d[:, 1]) + 1e-9
    u = d / ln[:, None]
    th = np.arctan2(u[:, 1], u[:, 0]) % np.pi
    return u, ln, th


def edge_support(S, p0, p1, step=2.0):
    """Fraction of points along p0->p1 with a perpendicular gradient (edge evidence)."""
    d = p1 - p0
    L = math.hypot(*d)
    if L < 1:
        return 0.0
    n = np.array([-d[1], d[0]]) / L
    k = max(2, int(L / step))
    t = np.linspace(0, 1, k)
    xs = p0[0] + d[0] * t
    ys = p0[1] + d[1] * t
    best = 0
    for off in (-1.0, 0.0, 1.0):
        gx = sample(S.gx, xs + n[0] * off, ys + n[1] * off)
        gy = sample(S.gy, xs + n[0] * off, ys + n[1] * off)
        gperp = np.abs(gx * n[0] + gy * n[1])
        best = np.maximum(best, gperp)
    return float((best > 0.018).mean())


def merge_segments(S, seg, ang_tol=math.radians(1.2), dist_tol=1.8):
    """Greedy collinear merge with gap-evidence check. Returns (N,4) array."""
    seg = seg.copy()
    for _pass in range(3):
        u, ln, th = seg_geom(seg)
        order = np.argsort(-ln)
        alive = np.ones(len(seg), bool)
        out = []
        mids = (seg[:, 0:2] + seg[:, 2:4]) / 2
        for i in order:
            if not alive[i]:
                continue
            alive[i] = False
            a0, a1 = seg[i, 0:2].copy(), seg[i, 2:4].copy()
            changed = True
            while changed:
                changed = False
                d = a1 - a0
                L = math.hypot(*d)
                ui = d / L
                ni = np.array([-ui[1], ui[0]])
                thi = math.atan2(ui[1], ui[0]) % math.pi
                dth = np.abs(th - thi)
                dth = np.minimum(dth, math.pi - dth)
                cand = alive & (dth < np.maximum(ang_tol, np.arctan(2.0 / ln)))
                if not cand.any():
                    break
                idx = np.where(cand)[0]
                e0 = seg[idx, 0:2] - a0
                e1 = seg[idx, 2:4] - a0
                pd0 = np.abs(e0 @ ni)
                pd1 = np.abs(e1 @ ni)
                ok = (pd0 < dist_tol) & (pd1 < dist_tol)
                if not ok.any():
                    break
                idx = idx[ok]
                t0 = (seg[idx, 0:2] - a0) @ ui
                t1 = (seg[idx, 2:4] - a0) @ ui
                tmin = np.minimum(t0, t1)
                tmax = np.maximum(t0, t1)
                gap = np.maximum(tmin - L, -tmax)  # >0 means disjoint
                lmin = np.minimum(ln[idx], L)
                okg = gap < np.minimum(60.0, np.maximum(10.0, 0.6 * lmin))
                for j, tj0, tj1, gj in zip(idx[okg], tmin[okg], tmax[okg], gap[okg]):
                    if gj > 8.0:
                        # check edge evidence inside the gap
                        if tj0 > L:
                            g0, g1 = a0 + ui * L, a0 + ui * tj0
                        else:
                            g0, g1 = a0 + ui * tj1, a0
                        if edge_support(S, g0, g1) < 0.35:
                            continue
                    # merge: refit through all four endpoints (length-weighted)
                    pts = np.array([a0, a1, seg[j, 0:2], seg[j, 2:4]])
                    w = np.array([L, L, ln[j], ln[j]])
                    c = (pts * w[:, None]).sum(0) / w.sum()
                    cov = ((pts - c).T * w) @ (pts - c)
                    ev, evec = np.linalg.eigh(cov)
                    dirv = evec[:, 1]
                    if dirv @ ui < 0:
                        dirv = -dirv
                    tt = (pts - c) @ dirv
                    a0, a1 = c + dirv * tt.min(), c + dirv * tt.max()
                    alive[j] = False
                    changed = True
                    break
            out.append([a0[0], a0[1], a1[0], a1[1]])
        new = np.array(out)
        if len(new) == len(seg):
            seg = new
            break
        seg = new
    log(f"merged segments: {len(seg)}")
    return seg


# ----------------------------------------------------------------------------- vanishing points
def line_h(seg):
    p = np.c_[seg[:, 0:2], np.ones(len(seg))]
    q = np.c_[seg[:, 2:4], np.ones(len(seg))]
    l = np.cross(p, q)
    return l / (np.linalg.norm(l[:, :2], axis=1, keepdims=True) + 1e-12)


def vp_residual(seg, vp):
    """Angle (rad) between each segment and the ray from its midpoint to vp (homogeneous)."""
    mid = (seg[:, 0:2] + seg[:, 2:4]) / 2
    u, ln, th = seg_geom(seg)
    v = vp[None, :2] - mid * vp[2]
    v = v / (np.linalg.norm(v, axis=1, keepdims=True) + 1e-12)
    c = np.abs((u * v).sum(1))
    return np.arccos(np.clip(c, 0, 1))


def estimate_vps(seg, rng, n_vp=3, tol=math.radians(1.0), centre=(0.0, 0.0)):
    u, ln, th = seg_geom(seg)
    use = ln > 40
    idx_all = np.where(use)[0]
    remaining = idx_all.copy()
    vps = []
    for k in range(n_vp):
        if len(remaining) < 8:
            break
        s = seg[remaining]
        lh = line_h(s)
        w = ln[remaining]
        p = w / w.sum()
        best, bestvp = -1, None
        for _ in range(1500):
            i, j = rng.choice(len(s), 2, replace=False, p=p)
            vp = np.cross(lh[i], lh[j])
            nv = np.linalg.norm(vp)
            if nv < 1e-12:
                continue
            vp = vp / nv
            r = vp_residual(s, vp)
            sc = w[r < tol].sum()
            if sc > best:
                best, bestvp = sc, vp
        if bestvp is None:
            break
        # refine: least squares on inliers
        for _ in range(3):
            r = vp_residual(s, bestvp)
            inl = r < tol * 1.5
            if inl.sum() < 2:
                break
            A = lh[inl] * w[inl, None]
            _, _, vt = np.linalg.svd(A)
            bestvp = vt[-1] / np.linalg.norm(vt[-1])
        r = vp_residual(s, bestvp)
        inl = r < tol * 1.5
        if w[inl].sum() < 0.025 * ln[idx_all].sum():
            break
        remaining_dup = False
        for v in vps:  # same direction seen from the image centre -> a duplicate of a found VP
            c = np.array([centre[0], centre[1], 1.0])
            d1 = v[:2] - c[:2] * v[2]
            d2 = bestvp[:2] - c[:2] * bestvp[2]
            cosang = abs(d1 @ d2) / (np.linalg.norm(d1) * np.linalg.norm(d2) + 1e-12)
            if cosang > math.cos(math.radians(4)):
                remaining_dup = True
        remaining = remaining[~inl]
        if remaining_dup:
            continue
        vps.append(bestvp)
    return vps


def vp_point(vp):
    if abs(vp[2]) < 1e-9:
        return None
    return vp[:2] / vp[2]


# ----------------------------------------------------------------------------- line attributes
def line_attrs(S, seg, vps):
    u, ln, th = seg_geom(seg)
    N = len(seg)
    A = dict(len=ln, theta=th)
    k = 24
    t = np.linspace(0.04, 0.96, k)
    P = seg[:, None, 0:2] + (seg[:, None, 2:4] - seg[:, None, 0:2]) * t[None, :, None]  # N,k,2
    nrm = np.c_[-u[:, 1], u[:, 0]][:, None, :]
    def samp(img, off):
        q = P + nrm * off
        return sample(img, q[..., 0].ravel(), q[..., 1].ravel()).reshape(N, k)
    la, lb = samp(S.Lsm, 2.5), samp(S.Lsm, -2.5)
    lc = samp(S.Lsm, 0.0)
    step = np.median(np.abs(la - lb), axis=1)
    ridge = np.median(np.abs(lc - (la + lb) / 2), axis=1)  # thin mullions / joints are ridges, not steps
    lmean = np.median((la + lb) / 2, axis=1)
    # Weber-like normalisation: a mullion on the shaded facade matters as much as one in the light
    A['contrast'] = np.maximum(step, 1.6 * ridge) * 0.7 / (0.2 + lmean)
    da, db = samp(S.D, 9.0), samp(S.D, -9.0)
    A['ddepth'] = np.median(np.abs(da - db), axis=1)
    A['dmean'] = np.median(samp(S.D, 0.0), axis=1)
    sa, sb = samp(S.skyf, 4.0), samp(S.skyf, -4.0)
    A['sky_adj'] = (np.abs(sa - sb) > 0.5).mean(axis=1)
    A['in_sky'] = ((sa > 0.5) & (sb > 0.5)).mean(axis=1)
    A['clutter'] = (samp(S.clutterf, 0.0) > 0.3).mean(axis=1)
    A['veg'] = ((samp(S.vegf, 4.0) > 0.5) | (samp(S.vegf, -4.0) > 0.5)).mean(axis=1)
    A['glass'] = samp(S.glass.astype(np.float32), 0.0).mean(axis=1)
    gx, gy = samp(S.gx, 0.0), samp(S.gy, 0.0)
    gperp = np.abs(gx * nrm[..., 0] + gy * nrm[..., 1])
    for off in (-1.0, 1.0):
        gx2, gy2 = samp(S.gx, off), samp(S.gy, off)
        gperp = np.maximum(gperp, np.abs(gx2 * nrm[..., 0] + gy2 * nrm[..., 1]))
    A['support'] = (gperp > 0.018).mean(axis=1)
    ee = np.maximum(np.maximum(samp(S.E, -1.5), samp(S.E, 0.0)), samp(S.E, 1.5))
    A['E'] = np.median(ee, axis=1)                    # typical colour+value edge strength along the line
    A['Ecov'] = (ee > 0.22).mean(axis=1)              # fraction of the line with a real edge under it
    A['ymid'] = (seg[:, 1] + seg[:, 3]) / 2 / S.H
    vpid = -np.ones(N, int)
    best = np.full(N, 9.0)
    for i, vp in enumerate(vps):
        r = vp_residual(seg, vp)
        better = (r < math.radians(1.6)) & (r < best)
        vpid[better] = i
        best = np.minimum(best, r)
    A['vp'] = vpid
    A['vpres'] = best
    return A


def pencil_merge(S, seg, A, vps, tol_px=1.6):
    """Merge segments of one perspective family that lie on the same ray toward its vanishing point
    (mullions broken by reflections become one ruled line). Non-family segments pass through."""
    keep = A['vp'] < 0
    out = [seg[keep]]
    cx, cy = S.W / 2, S.H / 2
    for vi, vp in enumerate(vps):
        idx = np.where(A['vp'] == vi)[0]
        if len(idx) == 0:
            continue
        s = seg[idx]
        q = vp_point(vp)
        finite = q is not None and math.hypot(q[0] - cx, q[1] - cy) < 40 * S.diag
        if finite:
            ref = math.atan2(cy - q[1], cx - q[0])

            def to_c(p):
                d = p - q
                ph = (np.arctan2(d[:, 1], d[:, 0]) - ref + math.pi) % (2 * math.pi) - math.pi
                return ph, np.hypot(d[:, 0], d[:, 1])

            def from_c(ph, r):
                return np.array([q[0] + r * math.cos(ph + ref), q[1] + r * math.sin(ph + ref)])
        else:
            v = vp[:2] / np.linalg.norm(vp[:2])
            nv = np.array([-v[1], v[0]])

            def to_c(p):
                return p @ nv, p @ v

            def from_c(ph, r):
                return nv * ph + v * r
        p0, a0 = to_c(s[:, 0:2])
        p1, a1 = to_c(s[:, 2:4])
        pos = (p0 + p1) / 2
        lo, hi = np.minimum(a0, a1), np.maximum(a0, a1)
        ln = hi - lo
        scale = ((lo + hi) / 2) if finite else np.ones(len(s))  # pos units -> px
        order = np.argsort(pos)
        clusters = []
        cur = [order[0]]
        for j in order[1:]:
            w = ln[cur]
            m = (pos[cur] * w).sum() / w.sum()
            if abs(pos[j] - m) * scale[j] < tol_px:
                cur.append(j)
            else:
                clusters.append(cur)
                cur = [j]
        clusters.append(cur)
        for cl in clusters:
            cl = np.array(cl)
            w = ln[cl]
            ph = (pos[cl] * w).sum() / w.sum()
            iv = sorted(zip(lo[cl], hi[cl]))
            merged = [list(iv[0])]
            for a, b in iv[1:]:
                g = a - merged[-1][1]
                if g <= 0:
                    merged[-1][1] = max(merged[-1][1], b)
                    continue
                prev_len = merged[-1][1] - merged[-1][0]
                if g < min(90.0, 0.9 * min(prev_len, b - a) + 8):
                    ga, gb = from_c(ph, merged[-1][1]), from_c(ph, a)
                    if g < 10 or edge_support(S, ga, gb) > 0.3:
                        merged[-1][1] = max(merged[-1][1], b)
                        continue
                merged.append([a, b])
            for a, b in merged:
                pa, pb = from_c(ph, a), from_c(ph, b)
                out.append(np.array([[pa[0], pa[1], pb[0], pb[1]]]))
    res = np.concatenate(out, 0)
    log(f"pencil merge: {len(seg)} -> {len(res)}")
    return res


def snap_to_vp(seg, A, vps, max_shift=1.2):
    out = seg.copy()
    for i in range(len(seg)):
        if A['vp'][i] < 0:
            continue
        vp = vps[A['vp'][i]]
        a, b = seg[i, 0:2], seg[i, 2:4]
        m = (a + b) / 2
        v = vp[:2] - m * vp[2]
        nv = np.linalg.norm(v)
        if nv < 1e-9:
            continue
        v = v / nv
        if v @ (b - a) < 0:
            v = -v
        h = np.linalg.norm(b - a) / 2
        na, nb = m - v * h, m + v * h
        if max(np.linalg.norm(na - a), np.linalg.norm(nb - b)) <= max_shift:
            out[i, 0:2], out[i, 2:4] = na, nb
    return out


def classify(S, seg, A):
    N = len(seg)
    kind = np.array(['drop'] * N, dtype=object)
    imp = np.zeros(N)
    L = A['len']
    c = A['contrast']
    persp = A['vp'] >= 0
    # importance score: contrast, length, depth edge, sky contact, perspective consistency
    sc = (np.clip(c / 0.25, 0, 1.2) * 0.9 + np.clip(L / (0.25 * S.diag), 0, 1) * 0.8
          + np.clip(A['ddepth'] / 0.10, 0, 1.5) * 0.8 + A['sky_adj'] * 1.2 + persp * 0.35 + A['support'] * 0.4)
    sc -= A['clutter'] * 1.0
    imp[:] = sc
    profile = ((A['sky_adj'] > 0.45) & (L > 30) & (c > 0.06)) | \
              ((A['ddepth'] > 0.07) & (c > 0.10) & (L > 50) & (A['support'] > 0.5))
    sup = A['support']
    D = S.diag
    primary = (~profile) & (
        (persp & (L > 0.035 * D) & (((c > 0.06) & (sup > 0.3)) | ((c > 0.035) & (sup > 0.7)))) |
        ((L > 0.08 * D) & (c > 0.07) & (sup > 0.45)))
    detail = (~profile) & (~primary) & (L > max(30, 0.013 * D)) & (
        ((c > 0.05) & (sup > 0.4) & (persp | (c > 0.12))) | (persp & (c > 0.03) & (sup > 0.6)))
    kind[detail] = 'detail'
    kind[primary] = 'primary'
    kind[profile] = 'profile'
    # suppress: lines inside sky (clouds, cables), clutter (cones, cranes, signage), tiny stuff near frame
    bad = (A['in_sky'] > 0.6) | ((A['clutter'] > 0.4) & (L < 0.12 * S.diag))
    kind[bad] = 'drop'
    near_fg = (A['dmean'] > 0.80) & (L < 0.03 * S.diag) & (kind == 'detail')
    kind[near_fg] = 'drop'
    strong = (kind == 'primary') & (c > 0.2) & (L > 0.25 * S.diag) & persp
    kind[strong] = 'profile'
    # demote clutter-touching long lines
    dem = (A['clutter'] > 0.25) & (kind != 'drop')
    kind[dem & (kind == 'profile')] = 'primary'
    kind[dem & (kind == 'primary')] = 'detail'
    # colour + value edge evidence (S.E): soft plates (renderings, 75 dpi sources) have real edges whose
    # luminance step alone is too small for the rules above; rescue them, and rank by that evidence
    E, Ec = A['E'], A['Ecov']
    ev = np.clip(E / 0.6, 0, 1.6) + 0.6 * Ec
    imp += 0.6 * ev
    ok = ~bad & (A['clutter'] < 0.25) & ~near_fg
    resc_p = ok & (kind == 'drop') & (E > 0.5) & (Ec > 0.6) & (L > 0.04 * D)
    resc_d = ok & (kind == 'drop') & (E > 0.42) & (Ec > 0.55) & (L > max(30, 0.013 * D)) & (persp | (E > 0.6))
    kind[resc_d] = 'detail'
    kind[resc_p] = 'primary'
    # weight hierarchy by rank: every plate gets a clear set of principal lines, whatever its exposure
    def promote(src, dst, target, min_len, min_e):
        have = L[kind == dst].sum()
        if have >= target:
            return
        c = np.where((kind == src) & (L > min_len) & (E > min_e))[0]
        c = c[np.argsort(-(imp[c] + 0.5 * np.clip(L[c] / (0.2 * D), 0, 1)))]
        cum = have + np.cumsum(L[c])
        kind[c[cum - L[c] < target]] = dst
    # silhouettes against what lies behind (depth step) with a clear edge carry the heaviest line
    sil = ok & np.isin(kind, ['primary', 'detail']) & (A['ddepth'] > 0.06) & (E > 0.5) & (Ec > 0.6) & (L > 0.03 * D)
    kind[sil] = 'profile'
    promote('primary', 'profile', PROFILE_MIN * D, 0.05 * D, 0.7)
    promote('detail', 'primary', PRIMARY_MIN * D, 0.025 * D, 0.40)
    # landscape edges (lawn borders, tree masses) one weight lighter than the architecture
    vg = A['veg'] > 0.6
    kind[vg & (kind == 'primary')] = 'detail'
    kind[vg & (kind == 'profile')] = 'primary'
    imp[vg] -= 0.8
    # budgets: keep the most important, so busy plates do not turn into scribble
    for k, budget in (('primary', PRIMARY_BUDGET), ('detail', DETAIL_BUDGET)):
        det = np.where(kind == k)[0]
        det = det[np.argsort(-imp[det])]
        cum = np.cumsum(L[det])
        log(f"{k} length {cum[-1] / S.diag if len(cum) else 0:.1f} diag (budget {budget})")
        over = det[cum > budget * S.diag]
        kind[over] = 'detail' if k == 'primary' else 'drop'
    return kind, imp


# ----------------------------------------------------------------------------- stroke geometry
def smooth_noise(n, rng, scale):
    """1-D smooth random signal of length n, unit-ish amplitude, correlation ~ scale samples."""
    k = max(2, int(n / max(scale, 1)) + 3)
    knots = rng.standard_normal(k)
    x = np.linspace(0, k - 1, n)
    return np.interp(x, np.arange(k), knots)


def make_stroke(a, b, kind, base_w, base_p, rng, wobble=0.35, bow=0.0, step=8.0,
                attack=10.0, release=18.0, flick=False, start_dot=False, p_noise=0.10):
    a = np.asarray(a, np.float64)
    b = np.asarray(b, np.float64)
    d = b - a
    L = math.hypot(*d)
    if L < 1.5:
        return None
    u = d / L
    n = np.array([-u[1], u[0]])
    M = max(3, int(math.ceil(L / step)) + 1)
    t = np.linspace(0, 1, M)
    off = wobble * smooth_noise(M, rng, max(2, 140 / step)) + wobble * 0.4 * smooth_noise(M, rng, max(1.5, 30 / step))
    off += bow * 4 * t * (1 - t)
    pts = a[None, :] + d[None, :] * t[:, None] + n[None, :] * off[:, None]
    s = t * L
    env = smoothstep(0, max(attack, 1e-3), s) * 0.65 + 0.35
    tail = smoothstep(0, max(release, 1e-3), L - s)
    env = env * (0.15 + 0.85 * tail) if not flick else env * (0.05 + 0.95 * tail ** 1.5)
    if start_dot:
        env = env + 0.25 * np.exp(-s / 3.0)
    pr = base_p * env * (1 + p_noise * smooth_noise(M, rng, max(2, 60 / step)))
    hw = 0.5 * base_w * (0.55 + 0.45 * np.clip(env, 0, 1.2))
    return dict(kind=kind, pts=pts, hw=hw, p=np.clip(pr, 0, 1))


def make_polyline_stroke(P, kind, base_w, base_p, rng, wobble=0.5, attack=8.0, release=14.0):
    P = np.asarray(P, np.float64)
    seglen = np.hypot(*np.diff(P, axis=0).T)
    s = np.r_[0, np.cumsum(seglen)]
    L = s[-1]
    if L < 4:
        return None
    # resample at ~6px
    M = max(3, int(L / 6) + 1)
    ss = np.linspace(0, L, M)
    x = np.interp(ss, s, P[:, 0])
    y = np.interp(ss, s, P[:, 1])
    dx, dy = np.gradient(x), np.gradient(y)
    nn = np.hypot(dx, dy) + 1e-9
    off = wobble * smooth_noise(M, rng, 12)
    x = x - dy / nn * off
    y = y + dx / nn * off
    env = (smoothstep(0, attack, ss) * 0.65 + 0.35) * (0.15 + 0.85 * smoothstep(0, release, L - ss))
    pr = base_p * env * (1 + 0.1 * smooth_noise(M, rng, 8))
    hw = 0.5 * base_w * (0.55 + 0.45 * env)
    return dict(kind=kind, pts=np.c_[x, y], hw=hw, p=np.clip(pr, 0, 1))


STYLE = {
    # width (px @2x) pressure wobble overshoot(px). Sized for a plate shown ~1000-1500 px wide: at that
    # scale a profile reads ~2.5 px, a primary ~1.5 px, a detail ~0.8 px, construction a hairline
    'profile': (7.0, 1.00, 0.30, (8, 24)),
    'primary': (4.2, 0.97, 0.30, (4, 14)),
    'detail': (2.4, 0.80, 0.40, (1, 6)),
    'construction': (1.3, 0.42, 0.25, (0, 0)),
}


def build_line_strokes(S, seg, kind, imp, A, rng):
    strokes = []
    for i in np.argsort(-imp):
        k = kind[i]
        if k == 'drop':
            continue
        w, p, wob, (o0, o1) = STYLE[k]
        a, b = seg[i, 0:2].copy(), seg[i, 2:4].copy()
        L = A['len'][i]
        u = (b - a) / L
        # pressure / width modulation by evidence strength
        cfac = float(np.clip(0.75 + A['contrast'][i] * 1.2, 0.92 if k in ('profile', 'primary') else 0.75, 1.15))
        if k == 'detail':
            cfac *= float(np.clip(0.6 + L / 200, 0.6, 1.0))
        a2 = a - u * rng.uniform(o0, o1) * (1 if L > 40 else 0.4)
        b2 = b + u * rng.uniform(o0, o1) * (1 if L > 40 else 0.4)
        bow = float(np.clip(rng.normal(0, 0.0012 * L), -1.0, 1.0))
        st = make_stroke(a2, b2, k, w * min(cfac, 1.1), p * cfac, rng, wobble=wob, bow=bow,
                         attack=min(12, L * 0.1), release=min(22, L * 0.15), start_dot=(k == 'profile' and rng.random() < 0.3))
        if st is None:
            continue
        st['imp'] = float(imp[i])
        strokes.append(st)
        # occasional double stroke on strong lines
        if k in ('profile', 'primary') and L > 70 and rng.random() < (0.22 if k == 'profile' else 0.10):
            nrm = np.array([-u[1], u[0]])
            off = nrm * rng.choice([-1, 1]) * rng.uniform(0.7, 1.5)
            cut0 = rng.uniform(0.0, 0.25) * L
            cut1 = rng.uniform(0.0, 0.25) * L
            rot = rng.normal(0, 0.002)
            c2 = np.array([[math.cos(rot), -math.sin(rot)], [math.sin(rot), math.cos(rot)]])
            m = (a + b) / 2
            a3 = m + c2 @ (a2 + u * cut0 - m) + off
            b3 = m + c2 @ (b2 - u * cut1 - m) + off
            st2 = make_stroke(a3, b3, k, w * 0.7, p * 0.55, rng, wobble=wob * 1.3, bow=bow * 1.5,
                              attack=8, release=30, flick=True)
            if st2 is not None:
                st2['imp'] = float(imp[i]) - 0.01
                strokes.append(st2)
    return strokes


def clip_to_frame(p0, p1, W, H, margin=0):
    """Clip segment to the rectangle (Liang-Barsky); returns None if outside."""
    x0, y0 = p0
    x1, y1 = p1
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, x0 + margin), (dx, W - 1 - margin - x0), (-dy, y0 + margin), (dy, H - 1 - margin - y0)):
        if abs(p) < 1e-12:
            if q < 0:
                return None
        else:
            r = q / p
            if p < 0:
                t0 = max(t0, r)
            else:
                t1 = min(t1, r)
    if t0 >= t1:
        return None
    return np.array([x0 + dx * t0, y0 + dy * t0]), np.array([x0 + dx * t1, y0 + dy * t1])


def build_construction(S, seg, kind, A, vps, rng):
    strokes = []
    W, H = S.W, S.H
    w, p, wob, _ = STYLE['construction']
    prof = np.where(kind == 'profile')[0]
    prof = prof[np.argsort(-A['len'][prof])][:10]
    # key corner points: endpoints of the main profile lines
    keys = []
    for i in prof:
        for e in (seg[i, 0:2], seg[i, 2:4]):
            if all(np.linalg.norm(e - q) > 25 for q in keys):
                keys.append(e)
    keys = keys[:10]
    # 1) extend main profile lines well past the corners (crossing lines)
    for i in prof[:8]:
        a, b = seg[i, 0:2], seg[i, 2:4]
        L = A['len'][i]
        u = (b - a) / L
        for end, sgn in ((a, -1), (b, 1)):
            if rng.random() < 0.75:
                e = rng.uniform(25, 90)
                st = make_stroke(end - sgn * u * 4, end + sgn * u * e, 'construction', w, p * 1.1, rng,
                                 wobble=wob, attack=4, release=e * 0.6, flick=True)
                if st:
                    strokes.append(st)
    # 2) perspective rays from key corners toward each finite vanishing point
    for vi, vp in enumerate(vps):
        q = vp_point(vp)
        fam = np.where((A['vp'] == vi) & (kind != 'drop'))[0]
        if len(fam) == 0:
            continue
        for kp in keys:
            # only rays that agree with a drawn line through this corner
            d2 = []
            for j in fam:
                a, b = seg[j, 0:2], seg[j, 2:4]
                d2.append(min(np.linalg.norm(a - kp), np.linalg.norm(b - kp)))
            if min(d2) > 12:
                continue
            if q is None:
                dirv = vp[:2] / np.linalg.norm(vp[:2])
                far = kp + dirv * rng.uniform(0.15, 0.35) * S.diag
                near = kp - dirv * rng.uniform(20, 60)
            else:
                dirv = (q - kp)
                dist = np.linalg.norm(dirv)
                if dist < 1:
                    continue
                dirv /= dist
                far = kp + dirv * min(dist, rng.uniform(0.25, 0.6) * S.diag)
                near = kp - dirv * rng.uniform(20, 60)
            c = clip_to_frame(near, far, W, H, margin=2)
            if c is None:
                continue
            st = make_stroke(c[0], c[1], 'construction', w * 0.9, p * 0.8, rng, wobble=wob, attack=6, release=80,
                             flick=True, step=12)
            if st:
                strokes.append(st)
    # 3) horizon through the two (near-)horizontal vanishing points
    fin = [vp_point(v) for v in vps if vp_point(v) is not None]
    hor = [q for q in fin if abs(q[1] - H / 2) < 3 * H and (abs(q[0] - W / 2) > 0.3 * W)]
    if len(hor) >= 2:
        hor = sorted(hor, key=lambda q: q[0])
        a, b = hor[0], hor[-1]
        if abs((b[1] - a[1]) / max(abs(b[0] - a[0]), 1)) < 0.2:
            c = clip_to_frame(a, b, W, H, margin=2)
            if c is not None:
                st = make_stroke(c[0], c[1], 'construction', w, p * 0.9, rng, wobble=wob * 1.5, step=14,
                                 attack=20, release=60)
                if st:
                    st['horizon'] = True
                    strokes.append(st)
    return strokes


def turning(q, step=8.0):
    """Total absolute turning (rad) of a polyline resampled every `step` px: squiggles turn a lot,
    a drawn arc or a cornered edge only a little."""
    sl = np.r_[0, np.cumsum(np.hypot(*np.diff(q, axis=0).T))]
    if sl[-1] < 3 * step:
        return 0.0
    ss = np.arange(0, sl[-1], step)
    x, y = np.interp(ss, sl, q[:, 0]), np.interp(ss, sl, q[:, 1])
    a = np.arctan2(np.diff(y), np.diff(x))
    da = (np.diff(a) + math.pi) % (2 * math.pi) - math.pi
    return float(np.abs(da).sum())


def edge_chains(edge, min_px=12):
    """Open pixel chains (x, y) of a binary edge map, each skeleton pixel used once. The map is thinned
    and its contours walked (a contour of a 1-px curve goes out and back, through junctions); a chain is
    cut where the walk reaches a pixel already used, so every branch is drawn once, as long as possible."""
    sk = cv2.ximgproc.thinning((edge > 0).astype(np.uint8) * 255)
    cnts, _ = cv2.findContours(sk, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    used = np.zeros(sk.shape, bool)
    out = []
    for c in sorted(cnts, key=len, reverse=True):
        c = c[:, 0, :]
        if len(c) < min_px:
            continue
        cur = []
        for x, y in c:
            if used[y, x]:
                if len(cur) >= min_px:
                    out.append(np.array(cur, np.int32))
                cur = []
                continue
            used[y, x] = True
            cur.append((x, y))
        if len(cur) >= min_px:
            out.append(np.array(cur, np.int32))
    return out


def mean_shift(S):
    """Mean-shift filtered plate at working size (flat facets, crisp edges); computed once."""
    if getattr(S, 'ms', None) is None:
        S.ms = cv2.pyrMeanShiftFiltering(S.bgr, 12, 16, maxLevel=2)
    return S.ms


def region_edges(S):
    """Boundaries of colour regions (graph segmentation of the mean-shift plate), each boundary pixel
    weighted by the colour+value difference between the two regions' means (Lab, ~dE). Renderings and
    soft plates describe their forms by such regions (roof / wall / lawn) more than by sharp edges."""
    H, W = S.H, S.W
    ms = mean_shift(S)
    # segment at source scale (the 2x plate holds no finer regions), labels back to working size
    ms1 = cv2.resize(ms, (W // 2, H // 2), interpolation=cv2.INTER_AREA)
    gs = cv2.ximgproc.segmentation.createGraphSegmentation(sigma=0.6, k=400, min_size=int(0.0003 * H * W / 4))
    lab = cv2.resize(gs.processImage(ms1).astype(np.int32), (W, H), interpolation=cv2.INTER_NEAREST)
    n = int(lab.max()) + 1
    L = cv2.cvtColor(ms, cv2.COLOR_BGR2LAB).astype(np.float32)
    L[..., 0] *= 100.0 / 255.0
    L[..., 1:] -= 128.0
    cnt = np.maximum(np.bincount(lab.ravel(), minlength=n).astype(np.float32), 1)
    mean = np.stack([np.bincount(lab.ravel(), L[..., c].ravel(), n) / cnt for c in range(3)], 1)
    dE = np.zeros((H, W), np.float32)
    for dy, dx in ((0, 1), (1, 0), (1, 1), (1, -1)):
        ya, yb = slice(0, H - dy), slice(dy, H)
        xa, xb = (slice(0, W - dx), slice(dx, W)) if dx >= 0 else (slice(1, W), slice(0, W - 1))
        la, lb = lab[ya, xa], lab[yb, xb]
        d = np.linalg.norm((mean[la] - mean[lb]) * np.array([1.0, 0.7, 0.7], np.float32), axis=-1)
        d[la == lb] = 0
        np.maximum(dE[ya, xa], d, out=dE[ya, xa])
        np.maximum(dE[yb, xb], d, out=dE[yb, xb])
    dE[S.sky & (cv2.erode(S.sky.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0)] = 0
    log(f"regions: {n}, boundary dE p50 {np.median(dE[dE > 0]):.0f} p90 {np.percentile(dE[dE > 0], 90):.0f}")
    return dE


def build_major(S, heavy_mask, rng, budget=MAJOR_BUDGET):
    """The big forms of the composition (a canopy's sweeping soffit, a roof's long edge, a bowl's tiers):
    edges found at a quarter of the working size, where soft large-scale boundaries are crisp, traced
    as long chains, then each point snapped back to the strongest fine-scale edge along its normal
    (within a few px), so the stroke stays registered to the photograph. Drawn at profile / primary
    weight; anything already carried by a heavy ruled line is skipped."""
    H, W = S.H, S.W
    f = 4
    ms = cv2.resize(mean_shift(S), (W // f, H // f), interpolation=cv2.INTER_AREA)
    lab = cv2.cvtColor(ms, cv2.COLOR_BGR2LAB).astype(np.float32) / 255.0
    lab = cv2.GaussianBlur(lab, (0, 0), 0.8)
    bx = np.zeros(lab.shape[:2], np.float32)
    by = np.zeros_like(bx)
    bm = np.zeros_like(bx)
    for ch, wgt in ((0, 1.0), (1, 0.7), (2, 0.7)):
        cx = cv2.Scharr(lab[..., ch], cv2.CV_32F, 1, 0) / 16.0
        cy = cv2.Scharr(lab[..., ch], cv2.CV_32F, 0, 1) / 16.0
        m = wgt * (cx * cx + cy * cy)
        sel = m > bm
        bm = np.where(sel, m, bm)
        bx = np.where(sel, cx * math.sqrt(wgt), bx)
        by = np.where(sel, cy * math.sqrt(wgt), by)
    mag = np.sqrt(bm)
    sky_s = cv2.resize(S.sky.astype(np.uint8), (W // f, H // f), interpolation=cv2.INTER_NEAREST) > 0
    ref = max(float(np.percentile(mag[~sky_s] if (~sky_s).any() else mag, 97)), 1e-6)
    dx = np.clip(bx / ref * 1000, -32000, 32000).astype(np.int16)
    dy = np.clip(by / ref * 1000, -32000, 32000).astype(np.int16)
    ed = cv2.Canny(dx, dy, 450, 900, L2gradient=True)
    ed[cv2.erode(sky_s.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0] = 0
    chains = edge_chains(ed, min_px=int(0.035 * S.diag / f))
    Es = cv2.GaussianBlur(S.E, (0, 0), 1.0)
    cand = []
    for c in chains:
        c = c.astype(np.float64)
        sc = float(np.median(mag[c[:, 1].astype(int), c[:, 0].astype(int)])) / ref
        cand.append((len(c) * min(sc, 1.5), sc, c))
    cand.sort(key=lambda t: -t[0])
    heavy = cv2.dilate(heavy_mask.astype(np.uint8), np.ones((9, 9), np.uint8))
    strokes, total = [], 0.0
    why = {k: 0 for k in ('jagged', 'drawn', 'clutter', 'weak')}
    offs = np.arange(-5, 5.01, 0.5)
    for _score, sc, c in cand:
        if total > budget * S.diag:
            break
        if sc < 0.45:
            why['weak'] += 1
            continue
        P = f * ndi.gaussian_filter1d(c, 1.5, axis=0, mode='nearest') + (f - 1) / 2.0
        sl = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]
        if sl[-1] < 0.03 * S.diag:
            continue
        ss = np.arange(0, sl[-1], 4.0)
        P = np.c_[np.interp(ss, sl, P[:, 0]), np.interp(ss, sl, P[:, 1])]
        tg = np.gradient(P, axis=0)
        tg /= np.linalg.norm(tg, axis=1, keepdims=True) + 1e-9
        nr = np.c_[-tg[:, 1], tg[:, 0]]
        prof = np.stack([sample(Es, P[:, 0] + nr[:, 0] * o, P[:, 1] + nr[:, 1] * o) for o in offs], 1)
        best = offs[np.argmax(prof, axis=1)]
        best = ndi.median_filter(best, size=9, mode='nearest')
        best = ndi.gaussian_filter1d(best, 3.0, mode='nearest')
        P = P + nr * best[:, None]
        # one hand movement per ~300 px
        n_ch = max(1, int(round(len(P) * 4.0 / 300)))
        cuts = np.linspace(0, len(P), n_ch + 1).astype(int)
        for i0, i1 in zip(cuts[:-1], cuts[1:]):
            i1 = min(len(P), i1 + 2)
            q = P[i0:i1]
            if len(q) < 8:
                continue
            chord = np.linalg.norm(q[-1] - q[0])
            plen = np.hypot(*np.diff(q, axis=0).T).sum()
            if plen / max(chord, 1) > 1.35 or turning(ndi.gaussian_filter1d(q, 2.0, axis=0), 16.0) > 1.3 * max(1.0, plen / 300):
                why['jagged'] += 1
                continue
            xi = np.clip(q[:, 0].astype(int), 0, W - 1)
            yi = np.clip(q[:, 1].astype(int), 0, H - 1)
            if S.clutter[yi, xi].mean() > 0.2:
                why['clutter'] += 1
                continue
            if heavy[yi, xi].mean() > 0.5:
                why['drawn'] += 1
                continue
            k = 'profile' if sc > 0.9 else 'primary'
            w, p = STYLE[k][0] * (0.85 if k == 'profile' else 0.95), STYLE[k][1]
            Pq = cv2.approxPolyDP(q.astype(np.float32).reshape(-1, 1, 2), 1.0, False)[:, 0, :]
            st = make_polyline_stroke(Pq, k, w, p, rng, wobble=0.2, attack=12, release=20)
            if st:
                st['imp'] = 2.5 if k == 'profile' else 1.5
                strokes.append(st)
                cv2.polylines(heavy, [np.round(q).astype(np.int32)], False, 1, 9)
                total += plen
    log(f"major forms: {len(strokes)} strokes, {total / S.diag:.1f} diag; rejected {why}")
    return strokes


def vector_pieces(S, c, smap, sthr, drawn, rng, strokes, why, eps=2.5, corner=50.0, min_piece=MIN_PIECE):
    """Vectorise one edge chain the way a draughtsman would draw it: simplify to a polyline (Douglas-
    Peucker, `eps` px), cut it at its corners (turn > `corner` degrees) into separate strokes, each a
    ruled line (two points: drawn with a slight overshoot past the corner) or a gentle curve. Chains
    that need many vertices (foliage, people, reflections) are rejected outright. Returns the drawn
    length; appends to `strokes`, marks `drawn`."""
    H, W = S.H, S.W
    sm = ndi.gaussian_filter1d(c, 2.0, axis=0, mode='nearest')
    total_len = np.hypot(*np.diff(sm, axis=0).T).sum()
    if total_len < min_piece:
        return 0.0
    P = cv2.approxPolyDP(sm.astype(np.float32).reshape(-1, 1, 2), eps, False)[:, 0, :].astype(np.float64)
    # split at corners
    pieces, cur = [], [P[0]]
    for i in range(1, len(P) - 1):
        cur.append(P[i])
        a, b = P[i] - P[i - 1], P[i + 1] - P[i]
        ang = math.degrees(abs(math.atan2(a[0] * b[1] - a[1] * b[0], a @ b)))
        if ang > corner:
            pieces.append(np.array(cur))
            cur = [P[i]]
    cur.append(P[-1])
    pieces.append(np.array(cur))
    got = 0.0
    for q in pieces:
        L = np.hypot(*np.diff(q, axis=0).T).sum()
        if L < min_piece:
            why['short'] += 1
            continue
        if len(q) - 1 > max(1, L / 22.0) or (len(q) > 2 and turning(q, 6.0) > 1.2 * max(1.0, L / 200)):
            why['jagged'] += 1       # a wiggle (foliage, figures, reflections), not an edge of form
            continue
        # sample the piece densely for the checks
        sl = np.r_[0, np.cumsum(np.hypot(*np.diff(q, axis=0).T))]
        ss = np.linspace(0, sl[-1], max(4, int(L / 3)))
        qs = np.c_[np.interp(ss, sl, q[:, 0]), np.interp(ss, sl, q[:, 1])]
        xi = np.clip(np.round(qs[:, 0]).astype(int), 0, W - 1)
        yi = np.clip(np.round(qs[:, 1]).astype(int), 0, H - 1)
        if drawn[yi, xi].mean() > 0.4 or S.clutter[yi, xi].mean() > 0.2:
            why['drawn'] += 1
            continue
        # strength under the piece (best of each 3x3 neighbourhood: the polyline is within ~1 px of the edge)
        st_v = float(np.median(np.maximum.reduce([smap[np.clip(yi + dy, 0, H - 1), np.clip(xi + dx, 0, W - 1)]
                                                  for dy in (-1, 0, 1) for dx in (-1, 0, 1)])))
        if st_v < 0.55 * sthr:
            why['weak'] += 1
            continue
        k = 'primary' if st_v >= sthr and S.vegf[yi, xi].mean() < 0.4 else 'detail'
        w, p, wob, (o0, o1) = STYLE[k]
        w, p = w * 0.9, p * 0.95
        if len(q) == 2:
            u = (q[1] - q[0]) / max(L, 1e-6)
            o = rng.uniform(o0, o1) * 0.6
            st = make_stroke(q[0] - u * o, q[1] + u * o, k, w, p, rng, wobble=wob, attack=min(10, L * 0.1),
                             release=min(18, L * 0.15))
        else:
            st = make_polyline_stroke(q, k, w, p, rng, wobble=0.2)
        if st:
            st['imp'] = 1.0
            strokes.append(st)
            cv2.polylines(drawn, [np.round(q).astype(np.int32)], False, 1, 7)
            got += L
    return got


def build_contours(S, line_mask, rng, budget=CURVE_BUDGET):
    """Freehand strokes for the forms the ruled-line detector cannot express: the sky silhouette
    (profile weight), colour-region boundaries (roof / wall / lawn) and colour+value edges, weighted by
    their strength (primary or detail). Contours are cut into ~240 px chunks (one hand movement each);
    jagged chunks (cranes, foliage, people) are rejected and anything already drawn (ruled lines,
    earlier chunks) is skipped."""
    strokes = []
    H, W = S.H, S.W
    drawn = cv2.dilate(line_mask.astype(np.uint8), np.ones((7, 7), np.uint8))
    sources = []   # (edge map, kind, strength map or None, strength for primary weight, min length)
    if S.sky.any():
        sky_edge = cv2.morphologyEx(S.sky.astype(np.uint8), cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8))
        sources.append((sky_edge, 'profile', None, 0, 50))
    dE = region_edges(S)
    sources.append(((dE > 11).astype(np.uint8), 'primary', dE / 30.0, 1.0, 30))
    # edges of form: Canny (non-maximum suppression + hysteresis) on the colour+value gradient, so
    # equal-value colour boundaries (red roof on a green lawn) are found as well as value steps
    dx = np.clip(S.Egx * 1000, -32000, 32000).astype(np.int16)
    dy = np.clip(S.Egy * 1000, -32000, 32000).astype(np.int16)
    ed = cv2.Canny(dx, dy, 230, 430, L2gradient=True)
    ed[S.sky] = 0
    sources.append((ed, 'primary', S.E, 0.6, 0.014 * S.diag))
    total = 0.0
    mg = 4
    gmax = cv2.dilate(np.maximum(S.gmag, 0.05 * S.E), np.ones((7, 7), np.uint8))
    why = {k: 0 for k in ('short', 'jagged', 'drawn', 'noedge', 'border', 'weak')}
    for edge, kind, smap, sthr, minlen in sources:
        chains = [c for c in edge_chains(edge) if len(c) >= minlen]
        if smap is not None:   # strongest, longest first
            sc = [len(c) * min(1.5, float(np.median(smap[c[:, 1], c[:, 0]]))) for c in chains]
            chains = [chains[i] for i in np.argsort(sc)[::-1]]
        else:
            chains = sorted(chains, key=len, reverse=True)
        for c in chains:
            if total > budget * S.diag:
                break
            c = c.astype(np.float64)
            if smap is not None:
                total += vector_pieces(S, c, smap, sthr, drawn, rng, strokes, why)
                continue
            sm = ndi.gaussian_filter1d(c, 3.0, axis=0, mode='nearest')
            seglen = np.r_[0, np.cumsum(np.hypot(*np.diff(sm, axis=0).T))]
            n_ch = max(1, int(round(seglen[-1] / 240)))
            cuts = np.searchsorted(seglen, np.linspace(0, seglen[-1], n_ch + 1))
            for i0, i1 in zip(cuts[:-1], cuts[1:]):
                i1 = min(len(c), i1 + 3)
                q, raw = sm[i0:i1], c[i0:i1]
                if len(q) < 25:
                    continue
                chord = np.linalg.norm(q[-1] - q[0])
                if chord < 0.6 * minlen and chord < 60:
                    why['short'] += 1
                    continue
                tort = np.hypot(*np.diff(sm[i0:i1:6], axis=0).T).sum() / max(chord, 1)
                if tort > (1.3 if smap is None else 1.45) or turning(q) > 1.4 * max(1.0, (seglen[i1 - 1] - seglen[i0]) / 240):
                    why['jagged'] += 1
                    continue
                xi = np.clip(q[:, 0].astype(int), 0, W - 1)
                yi = np.clip(q[:, 1].astype(int), 0, H - 1)
                if drawn[yi, xi].mean() > 0.35 or S.clutter[yi, xi].mean() > 0.2:
                    why['drawn'] += 1
                    continue
                if gmax[yi, xi].mean() < (0.025 if kind == 'profile' else 0.012):  # a mask boundary with no visible edge (sky gradient)
                    why['noedge'] += 1
                    continue
                inb = (q[:, 0] > mg) & (q[:, 0] < W - 1 - mg) & (q[:, 1] > mg) & (q[:, 1] < H - 1 - mg)
                if inb.mean() < 0.8:
                    why['border'] += 1
                    continue
                q = q[inb]
                P = cv2.approxPolyDP(q.astype(np.float32).reshape(-1, 1, 2), 1.2, False)[:, 0, :]
                if len(P) < 2:
                    continue
                k2 = kind
                if smap is not None:
                    xr = np.clip(raw[:, 0].astype(int), 0, W - 1)
                    yr = np.clip(raw[:, 1].astype(int), 0, H - 1)
                    estr = float(np.median(smap[yr, xr]))
                    if estr < 0.55 * sthr:
                        why['weak'] += 1
                        continue
                    if estr < sthr:                  # a softer edge: secondary weight
                        k2 = 'detail'
                w2, p2 = STYLE[k2][0] * (0.85 if k2 == 'profile' else 0.9), STYLE[k2][1] * 0.95
                st = make_polyline_stroke(P, k2, w2, p2, rng, wobble=0.25)
                if st:
                    st['imp'] = 2.0 if kind == 'profile' else 1.0
                    strokes.append(st)
                    cv2.polylines(drawn, [np.round(P).astype(np.int32)], False, 1, 7)
                    total += seglen[i1 - 1] - seglen[i0]
                if total > budget * S.diag:
                    break
            if total > budget * S.diag:
                break
    log(f"curves: {len(strokes)} strokes, {total / S.diag:.1f} diag; rejected {why}")
    return strokes


# ----------------------------------------------------------------------------- tone & hatching
def tone_bands(S, edge_fade=True):
    """Value bands for hatching. The value map is mean-shift filtered (flat facets with crisp, edge-aligned
    boundaries instead of blurred blobs), and the bands are capped by area so most of the paper stays
    white: tone is for shadow, dark glass and deep openings, not for every mid-grey."""
    H, W = S.H, S.W
    Lm = cv2.cvtColor(mean_shift(S), cv2.COLOR_BGR2LAB)[..., 0].astype(np.float32) / 255.0
    # a light structure-scale smoothing: lattices (trusses, mullion grids) read as their mean value
    Lm = cv2.ximgproc.guidedFilter(Lm, cv2.GaussianBlur(Lm, (0, 0), 2.0), 12, 0.004)
    d = 1.0 - Lm
    # lattices (trusses, louvres, mullion grids) read as one mass: close the light gaps in dark structure
    d = cv2.morphologyEx(d, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (17, 17)))
    # plus a little local contrast: forms darker than their surroundings (a roof against its lawn, a
    # shadowed recess) separate, while broad uniform mid-tones stay paper
    d = d + 0.6 * (d - cv2.GaussianBlur(d, (0, 0), 0.04 * S.diag))
    valid = ~S.sky
    lo, hi = np.percentile(d[valid], [5, 99]) if valid.any() else (0, 1)
    dn = np.clip((d - lo) / max(hi - lo, 1e-6), 0, 1)
    dn[S.sky] = 0
    dn = dn * (1 - 0.6 * S.clutterf) * (1 - 0.3 * S.vegf)
    if edge_fade:
        yy, xx = np.mgrid[0:S.H, 0:S.W].astype(np.float32)
        m = 0.05 * min(S.W, S.H)
        f = (smoothstep(0, m, xx) * smoothstep(0, m, S.W - 1 - xx) * smoothstep(0, m, yy)
             * smoothstep(0, max(4 * m, 0.12 * S.H), S.H - 1 - yy))
        dn = dn * (0.35 + 0.65 * f)
    S.dark = dn
    # thresholds: the photo's own values, but no band may cover more than its share of the drawing
    v = dn[valid] if valid.any() else dn.ravel()
    caps = TONE_CAPS
    base = [0.30, 0.48, 0.62, 0.78]
    th = [max(b0, float(np.quantile(v, 1 - c))) for b0, c in zip(base, caps)]
    for i in range(1, 4):
        th[i] = max(th[i], th[i - 1] + 0.06)
    bands = np.zeros(dn.shape, np.uint8)
    for i, t in enumerate(th):
        bands[dn >= t] = i + 1
    bands = cv2.medianBlur(bands, 5)
    amin = int(0.00012 * H * W)      # keep small forms (a roof facet of an aerial view), drop specks
    for lev in range(1, 5):
        m = (bands >= lev).astype(np.uint8)
        # firm, simple edges: small openings/closings, then drop islands
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
        n, lab, st, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
        small = np.where(st[:, cv2.CC_STAT_AREA] < amin * (1 + 0.5 * lev))[0]
        small = small[small > 0]
        if len(small):
            m[np.isin(lab, small)] = 0
        bands[(bands >= lev) & (m == 0)] = lev - 1
    for lev in range(4, 0, -1):
        hole = ((bands < lev) & ~S.sky).astype(np.uint8)
        n, lab, st, _ = cv2.connectedComponentsWithStats(hole, connectivity=4)
        small = np.where(st[:, cv2.CC_STAT_AREA] < 3 * amin)[0]      # light gaps inside a toned mass
        small = small[small > 0]
        if len(small):
            sel = np.isin(lab, small)
            m = sel & (cv2.blur((bands >= lev).astype(np.float32), (61, 61)) > 0.5)
            bands[m] = lev
    log("bands: thresholds " + " ".join(f"{t:.2f}" for t in th) + "  area " +
        " ".join(f"{(bands == i).mean():.0%}" for i in range(5)))
    return bands


def family_field(S, seg, kind, A, vps):
    """Per pixel: which non-vertical VP family's lines dominate locally (-1 none)."""
    H, W = S.H, S.W
    vfam = vertical_family(S, vps)
    sc = 4
    h, w = H // sc + 1, W // sc + 1
    dens = []
    for vi in range(len(vps)):
        m = np.zeros((h, w), np.float32)
        if vi == vfam:
            dens.append(m)
            continue
        for i in np.where((A['vp'] == vi) & (kind != 'drop'))[0]:
            p0 = tuple(int(v) for v in (seg[i, 0:2] / sc))
            p1 = tuple(int(v) for v in (seg[i, 2:4] / sc))
            cv2.line(m, p0, p1, 1.0, 1)
        dens.append(cv2.GaussianBlur(m, (0, 0), 30))
    if not dens:
        return None
    dens = np.stack(dens)
    fam = np.argmax(dens, 0)
    fam[dens.max(0) < 0.02] = -1
    return cv2.resize(fam.astype(np.int16), (W, H), interpolation=cv2.INTER_NEAREST)


def scanlines_parallel(theta, spacing, W, H, rng):
    c, s = math.cos(theta), math.sin(theta)
    corners = np.array([[0, 0], [W, 0], [0, H], [W, H]], np.float64)
    v = -corners[:, 0] * s + corners[:, 1] * c
    uu = corners[:, 0] * c + corners[:, 1] * s
    for k, vv in enumerate(np.arange(v.min() + rng.uniform(0, spacing), v.max(), spacing)):
        vj = vv + rng.normal(0, spacing * 0.07)
        us = np.arange(uu.min(), uu.max(), 2.0)
        xs = us * c - vj * s
        ys = us * s + vj * c
        yield k, us, xs, ys


def scanlines_vp(q, spacing, W, H, rng):
    """Rays through finite point q, angular step so spacing holds at the image centre."""
    cx, cy = W / 2, H / 2
    R = math.hypot(cx - q[0], cy - q[1])
    corners = np.array([[0, 0], [W, 0], [0, H], [W, H]], np.float64)
    ang = np.arctan2(corners[:, 1] - q[1], corners[:, 0] - q[0])
    a0 = math.atan2(cy - q[1], cx - q[0])
    da = (ang - a0 + math.pi) % (2 * math.pi) - math.pi
    lo, hi = da.min(), da.max()
    if q[0] >= 0 and q[0] <= W and q[1] >= 0 and q[1] <= H:
        lo, hi = -math.pi, math.pi
    step = spacing / max(R, 1)
    dists = np.hypot(corners[:, 0] - q[0], corners[:, 1] - q[1])
    rmin = 0 if (0 <= q[0] <= W and 0 <= q[1] <= H) else max(0.0, dists.min() - max(W, H))
    rmax = dists.max()
    for k, a in enumerate(np.arange(lo + rng.uniform(0, step), hi, step)):
        aj = a0 + a + rng.normal(0, step * 0.07)
        us = np.arange(rmin, rmax, 2.0)
        xs = q[0] + us * math.cos(aj)
        ys = q[1] + us * math.sin(aj)
        yield k, us, xs, ys


def hatch(S, mask, lines_iter, kind_tag, base_w, base_p, block_len, rng, bow_bias=0.6, wobble=0.35,
          layer=0, min_len=9):
    """Block hatching along a family of scanlines. `mask` may be a list: scanline k uses mask[k % len]
    (interleaving: the light band takes every other line of the same ruled set, so densities nest)."""
    masks = mask if isinstance(mask, (list, tuple)) else [mask]
    press = base_p if isinstance(base_p, (list, tuple)) else [base_p] * len(masks)
    H, W = masks[0].shape
    out = []
    phase = rng.uniform(0, block_len)
    next_group = 0
    for k, us, xs, ys in lines_iter:
        mk = masks[k % len(masks)]
        bp = press[k % len(masks)]
        inside = (xs >= 0) & (xs < W - 1) & (ys >= 0) & (ys < H - 1)
        if not inside.any():
            continue
        us, xs, ys = us[inside], xs[inside], ys[inside]
        m = mk[ys.astype(int), xs.astype(int)]
        if not m.any():
            continue
        # hand-made patches: a group of ~10-20 strokes shares its block edges (with a slow drift);
        # the next group starts at a fresh offset, so seams never line up into a lattice
        if k >= next_group:
            phase = rng.uniform(0, block_len)
            next_group = k + int(rng.integers(10, 22))
        phase += rng.normal(0, 1.2)
        mi = m.astype(np.int8)
        edges = np.diff(np.r_[0, mi, 0])
        st_i = np.where(edges == 1)[0]
        en_i = np.where(edges == -1)[0] - 1
        for s0, s1 in zip(st_i, en_i):
            u0, u1 = us[s0], us[s1]
            if u1 - u0 < min_len:
                continue
            b0 = math.floor((u0 - phase) / block_len)
            b1 = math.floor((u1 - phase) / block_len)
            for bi in range(b0, b1 + 1):
                ua = max(u0 + abs(rng.normal(0, 1.5)), phase + bi * block_len + rng.uniform(-7, 5))
                ub = min(u1 - abs(rng.normal(0, 1.5)), phase + (bi + 1) * block_len + rng.uniform(-3, 11))
                if ub - ua < min_len:
                    continue
                ia = np.searchsorted(us, ua)
                ib = min(np.searchsorted(us, ub), len(us) - 1)
                ia = min(ia, ib)
                a = np.array([xs[ia], ys[ia]])
                b = np.array([xs[ib], ys[ib]])
                L = np.linalg.norm(b - a)
                if L < min_len:
                    continue
                if b[1] > a[1]:  # strokes go "up" the page (right-handed drawer)
                    a, b = b, a
                st = make_stroke(a, b, 'hatch', base_w, bp * rng.uniform(0.88, 1.06), rng, wobble=wobble,
                                 bow=rng.normal(bow_bias, 0.3) * min(1, L / 80), step=10, attack=4,
                                 release=min(L * 0.3, 16), flick=rng.random() < 0.35, p_noise=0.12)
                if st:
                    st['layer'] = layer
                    st['block'] = (bi, k)
                    st['tag'] = kind_tag
                    out.append(st)
    return out


def vertical_family(S, vps):
    best, bi = 0.0, -1
    for i, vp in enumerate(vps):
        d = vp[:2] - np.array([S.W / 2, S.H / 2]) * vp[2]
        d = d / (np.linalg.norm(d) + 1e-12)
        if abs(d[1]) > best:
            best, bi = abs(d[1]), i
    return bi if best > math.cos(math.radians(20)) else -1


def family_iter(S, vp, spacing, rng):
    q = vp_point(vp)
    if q is not None and math.hypot(q[0] - S.W / 2, q[1] - S.H / 2) < 30 * S.diag:
        return scanlines_vp(q, spacing, S.W, S.H, rng)
    return scanlines_parallel(math.atan2(vp[1], vp[0]), spacing, S.W, S.H, rng)


def patch_angles(S, mask, default, step=15):
    """Per pixel of `mask`: hatching angle (degrees, image coords) of its connected patch, from the
    structure tensor of the colour+value gradient inside the patch (dominant edge direction),
    quantised to `step` degrees; `default` (radians) where the patch has no clear orientation."""
    n, lab = cv2.connectedComponents(mask.astype(np.uint8), connectivity=8)
    gx, gy = S.Egx, S.Egy
    jxx = np.bincount(lab.ravel(), (gx * gx).ravel(), n)
    jxy = np.bincount(lab.ravel(), (gx * gy).ravel(), n)
    jyy = np.bincount(lab.ravel(), (gy * gy).ravel(), n)
    area = np.bincount(lab.ravel(), minlength=n)
    tg = 0.5 * np.arctan2(2 * jxy, jxx - jyy)             # dominant gradient direction
    coh = np.sqrt((jxx - jyy) ** 2 + 4 * jxy ** 2) / (jxx + jyy + 1e-9)
    edge = np.degrees(tg) + 90.0                            # strokes run along the edges
    d0 = math.degrees(default)
    ang = np.where((coh > 0.22) & (area > 400), edge, d0)
    ang = (np.round(ang / step) * step + 90.0) % 180.0 - 90.0
    ang[0] = d0
    log(f"hatch patches: {n - 1}, oriented {int(((coh > 0.22) & (area > 400))[1:].sum())}")
    return ang[lab].astype(np.float32)


def build_tone(S, bands, fam, vps, rng):
    strokes = []
    H, W = S.H, S.W
    th1 = math.radians(-56)     # "/" the default diagonal
    m1, m2, m4 = bands >= 1, bands >= 2, bands >= 4
    # each toned patch is hatched along its own dominant edge direction (a louvred canopy along its
    # louvres, a column along its height, a facade along its courses), so patches read as drawn planes,
    # not as one texture stamped over blobs; weakly oriented patches keep the conventional diagonal.
    # Within a patch one ruled set at HATCH_STEP: band 1 takes every 4th line, band 2 every 2nd,
    # band 4 all of them (densities nest exactly, no moire between passes)
    angles = patch_angles(S, m1, th1)
    S.hatch_angle = angles
    for ang in np.unique(angles[m1]):
        sel = m1 & (angles == ang)
        if sel.sum() < 50:
            continue
        a = math.radians(float(ang))
        strokes += hatch(S, [sel, sel & m4, sel & m2, sel & m4], scanlines_parallel(a, HATCH_STEP, W, H, rng),
                         'diag', HATCH_W, [0.80, 0.97, 0.88, 0.97], 230, rng, layer=1, wobble=0.22)
    vfam = vertical_family(S, vps)
    # band 3: cross-hatch following the local perspective (horizontal) family of each facade
    m3 = bands >= 3
    used = np.zeros_like(m3)
    if fam is not None:
        for vi, vp in enumerate(vps):
            if vi == vfam:
                continue
            mm = m3 & (fam == vi)
            if mm.mean() < 0.002:
                continue
            strokes += hatch(S, mm, family_iter(S, vp, 2 * HATCH_STEP + 0.8, rng), f'persp{vi}', HATCH_W, 0.97, 200,
                             rng, layer=3, bow_bias=0.2, wobble=0.22)
            used |= mm
    rest = m3 & ~used
    for ang in np.unique(angles[rest]) if rest.mean() > 0.001 else []:
        sel = rest & (angles == ang)
        if sel.sum() < 50:
            continue
        a = math.radians(float(ang) + 75.0)          # across the patch's own hatching
        strokes += hatch(S, sel, scanlines_parallel(a, 2 * HATCH_STEP + 0.8, W, H, rng), 'cross',
                         HATCH_W, 0.97, 200, rng, layer=3, wobble=0.22)
    # sky halo: a few loose diagonal strokes in the sky hugging the silhouette (makes the mass read)
    if S.sky.mean() > 0.05:
        dist = cv2.distanceTransform(S.sky.astype(np.uint8), cv2.DIST_L2, 5)
        nz = cv2.resize(rng.random((H // 64 + 2, W // 64 + 2)).astype(np.float32), (W, H),
                        interpolation=cv2.INTER_CUBIC)
        reach = 0.016 * S.diag * (0.3 + 1.4 * nz)
        yy = np.mgrid[0:H, 0:W][0]
        halo = S.sky & (dist > 6) & (dist < reach) & (yy > 0.04 * H)
        if halo.mean() > 0.002:
            strokes += hatch(S, [halo, np.zeros_like(halo)], scanlines_parallel(th1, 4.0, W, H, rng), 'halo',
                             1.3, 0.5, 70, rng, layer=0)
    return strokes


def build_reflections(S, rng, bands):
    """Sparse groups of steep parallel streaks on bright parts of glass (architect's glass convention)."""
    strokes = []
    if S.glass.mean() < 0.02:
        return strokes
    hi = S.Ltone - cv2.GaussianBlur(S.Ltone, (0, 0), 30)
    score = np.where(S.glass & (bands <= 2), hi, -1).astype(np.float32)
    score = cv2.GaussianBlur(score, (0, 0), 6)
    n_groups = int(np.clip(S.glass.mean() * S.H * S.W / 90000, 3, 14))
    taken = np.zeros_like(score, bool)
    th = math.radians(-62)
    u = np.array([math.cos(th), math.sin(th)])
    nv = np.array([-u[1], u[0]])
    for g in range(n_groups):
        sc = np.where(taken, -1, score)
        y, x = np.unravel_index(np.argmax(sc), sc.shape)
        if sc[y, x] < 0.02:
            break
        cv2.circle(taken.view(np.uint8), (int(x), int(y)), int(0.06 * S.diag), 1, -1)
        nl = rng.integers(3, 6)
        Lb = rng.uniform(0.025, 0.05) * S.diag
        for j in range(nl):
            Lj = Lb * (1 - 0.18 * abs(j - nl / 2)) * rng.uniform(0.8, 1.1)
            c = np.array([x, y], np.float64) + nv * (j - nl / 2) * rng.uniform(6, 9) + u * rng.normal(0, 4)
            a, b = c - u * Lj / 2, c + u * Lj / 2
            if b[1] > a[1]:
                a, b = b, a
            st = make_stroke(a, b, 'hatch', 1.4, 0.72, rng, wobble=0.3, bow=0.4, attack=3, release=Lj * 0.5,
                             flick=True)
            if st:
                st['layer'] = 5
                st['tag'] = 'reflect'
                st['block'] = (g, j)
                strokes.append(st)
    log(f"glass reflection groups: {len(set(s['block'][0] for s in strokes))}")
    return strokes


# ----------------------------------------------------------------------------- raster
def raster(strokes, H, W, tooth, solid=False):
    """Render strokes to graphite alpha. Coverage x pressure, then grain response with the paper tooth.
    solid: ruled lines are pressed harder, so the tooth breaks them up less and their cores fill."""
    grain, amax = (0.55, 0.97) if solid else (0.95, 0.93)
    T = np.ones((H, W), np.float32)
    for st in strokes:
        P, hw, pr = st['pts'], st['hw'], st['p']
        pad = float(hw.max()) + 2
        x0 = max(0, int(math.floor(P[:, 0].min() - pad)))
        x1 = min(W, int(math.ceil(P[:, 0].max() + pad)) + 1)
        y0 = max(0, int(math.floor(P[:, 1].min() - pad)))
        y1 = min(H, int(math.ceil(P[:, 1].max() + pad)) + 1)
        if x1 <= x0 or y1 <= y0:
            continue
        loc = np.zeros((y1 - y0, x1 - x0), np.float32)
        for i in range(len(P) - 1):
            a, b = P[i], P[i + 1]
            hm = max(hw[i], hw[i + 1]) + 1.5
            sx0 = max(x0, int(math.floor(min(a[0], b[0]) - hm)))
            sx1 = min(x1, int(math.ceil(max(a[0], b[0]) + hm)) + 1)
            sy0 = max(y0, int(math.floor(min(a[1], b[1]) - hm)))
            sy1 = min(y1, int(math.ceil(max(a[1], b[1]) + hm)) + 1)
            if sx1 <= sx0 or sy1 <= sy0:
                continue
            X = np.arange(sx0, sx1, dtype=np.float32)[None, :]
            Y = np.arange(sy0, sy1, dtype=np.float32)[:, None]
            dx, dy = b[0] - a[0], b[1] - a[1]
            l2 = dx * dx + dy * dy + 1e-9
            t = np.clip(((X - a[0]) * dx + (Y - a[1]) * dy) / l2, 0, 1)
            px = a[0] + t * dx - X
            py = a[1] + t * dy - Y
            d = np.sqrt(px * px + py * py)
            h = hw[i] + (hw[i + 1] - hw[i]) * t
            p = pr[i] + (pr[i + 1] - pr[i]) * t
            cov = np.clip(h + 0.5 - d, 0, 1) * p
            sub = loc[sy0 - y0:sy1 - y0, sx0 - x0:sx1 - x0]
            np.maximum(sub, cov, out=sub)
        tt = tooth[y0:y1, x0:x1]
        v = loc
        dep = v * np.clip(0.55 + 0.45 * v + grain * (tt - 0.5) * (1.35 - v), 0, 1)
        T[y0:y1, x0:x1] *= (1 - amax * dep)
    return 1 - T


# ----------------------------------------------------------------------------- output
def stroke_order(lines, cons, tone):
    kind_rank = {'construction': 0, 'profile': 1, 'primary': 2, 'detail': 3, 'hatch': 4}
    ordered = []
    ordered += sorted(cons, key=lambda s: (0 if s.get('horizon') else 1, -len(s['pts'])))
    for k in ('profile', 'primary', 'detail'):
        ordered += sorted([s for s in lines if s['kind'] == k], key=lambda s: -s.get('imp', 0))
    # hatching: by layer, then patch by patch, top to bottom
    def hkey(s):
        P = s['pts']
        return (s.get('layer', 0), int(P[:, 1].mean() // 160), int(P[:, 0].mean() // 160), s.get('block', (0, 0)))
    ordered += sorted(tone, key=hkey)
    return ordered


def write_outputs(out, bgr2, S, paper_tile, tooth, lines, cons, tone, a_lines, a_tone, meta):
    H, W = S.H, S.W
    os.makedirs(out, exist_ok=True)
    cv2.imwrite(os.path.join(out, 'photo.jpg'), bgr2, [cv2.IMWRITE_JPEG_QUALITY, 95])
    paper = tile(paper_tile, H, W)
    g = GRAPHITE[None, None, :]
    comp = paper * (1 - a_tone[..., None]) + g * a_tone[..., None]
    comp = comp * (1 - a_lines[..., None]) + g * a_lines[..., None]
    comp = np.clip(comp, 0, 255).astype(np.uint8)
    cv2.imwrite(os.path.join(out, 'sketch.png'), comp[..., ::-1])
    for name, a in (('lines.png', a_lines), ('tone.png', a_tone)):
        rgba = np.zeros((H, W, 4), np.uint8)
        rgba[..., :3] = GRAPHITE[::-1].astype(np.uint8)  # BGR order for cv2
        rgba[..., 3] = np.clip(a * 255 + 0.5, 0, 255).astype(np.uint8)
        cv2.imwrite(os.path.join(out, name), rgba)
    paper8 = np.clip(paper_tile, 0, 255).astype(np.uint8)[..., ::-1]
    cv2.imwrite(os.path.join(out, 'paper.png'), paper8)
    shared = os.path.join(os.path.dirname(os.path.abspath(out)), 'paper.png')
    if not os.path.exists(shared):
        cv2.imwrite(shared, paper8)
    # strokes.json
    ordered = stroke_order(lines, cons, tone)
    js = []
    for o, s in enumerate(ordered):
        P = s['pts']
        pts = np.c_[P[:, 0] / W, P[:, 1] / H].round(5).tolist()
        js.append(dict(pts=pts, width=round(float(2 * s['hw'].mean()), 2), kind=s['kind'], order=o,
                       pressure=round(float(s['p'].mean()), 3)))
    with open(os.path.join(out, 'strokes.json'), 'w') as f:
        json.dump(dict(w=W, h=H, units='width in px at w x h', meta=meta, strokes=js), f, separators=(',', ':'))
    # check.jpg: photo | sketch | 50% overlay
    ph = bgr2.astype(np.float32)
    sk = comp[..., ::-1].astype(np.float32)
    ov = 0.5 * ph + 0.5 * sk
    gap = np.full((H, 12, 3), 255, np.float32)
    chk = np.concatenate([ph, gap, sk, gap, ov], 1)
    sc = min(1.0, 2400.0 / chk.shape[1], 1800.0 / chk.shape[0])
    chk = cv2.resize(chk, (int(chk.shape[1] * sc), int(chk.shape[0] * sc)), interpolation=cv2.INTER_AREA)
    cv2.imwrite(os.path.join(out, 'check.jpg'), chk.astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 90])
    return comp, len(js)


def alignment_report(S, a_struct, seg, kind):
    """Registration checks (px at 2x).
    chamfer: distance from drawn (non-construction) line ink to the nearest photo Canny edge.
    offset: for every profile/primary line, the centroid of photo edge energy across the line
    (+-3 px) gives a signed perpendicular residual r_i; solving r_i = n_i . t in least squares gives
    the global drawing->photo translation t (0,0 = registered)."""
    g8 = np.clip(S.Lsm * 255, 0, 255).astype(np.uint8)
    edges = cv2.Canny(g8, 20, 60)
    dist = cv2.distanceTransform((edges == 0).astype(np.uint8), cv2.DIST_L2, 3)
    d = dist[a_struct > 0.5]
    rep = {}
    if d.size:
        rep.update(chamfer_median=round(float(np.median(d)), 2), chamfer_p90=round(float(np.percentile(d, 90)), 2),
                   ink_within_2px=round(float((d <= 2).mean()), 3))
    idx = np.where(np.isin(kind, ['profile', 'primary']))[0]
    offs = np.arange(-3, 3.01, 0.25)
    rows, res = [], []
    for i in idx:
        a, b = seg[i, 0:2], seg[i, 2:4]
        L = np.linalg.norm(b - a)
        u = (b - a) / L
        n = np.array([-u[1], u[0]])
        t = np.linspace(0.1, 0.9, 16)
        P = a[None] + (b - a)[None] * t[:, None]
        E = np.array([sample(S.gmag, P[:, 0] + n[0] * o, P[:, 1] + n[1] * o).mean() for o in offs])
        E = E - E.min()
        if E.sum() < 1e-6:
            continue
        r = float((E * offs).sum() / E.sum())
        rows.append(n * L)
        res.append(r * L)
    if len(rows) > 5:
        tvec, *_ = np.linalg.lstsq(np.array(rows), np.array(res), rcond=None)
        rr = np.array(res) / np.linalg.norm(np.array(rows), axis=1)
        rep.update(translation_px=[round(float(tvec[0]), 2), round(float(tvec[1]), 2)],
                   line_residual_median_abs=round(float(np.median(np.abs(rr))), 2), lines_checked=len(rows))
    return rep


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--in', dest='inp', required=True)
    ap.add_argument('--depth', default=None)
    ap.add_argument('--out', required=True)
    ap.add_argument('--trim', default='none', help="auto | none | L,T,R,B (pixels at source scale)")
    ap.add_argument('--seed', type=int, default=None)
    ap.add_argument('--debug', action='store_true')
    args = ap.parse_args()
    seed = args.seed if args.seed is not None else zlib.crc32(os.path.basename(args.inp).encode()) & 0xffff
    rng = np.random.default_rng(seed)

    bgr2, dep2, trim, src = load(args.inp, args.depth, args.trim)
    S = analyse(bgr2, dep2)
    H, W = S.H, S.W
    log(f"working size {W}x{H}")
    paper_tile, tooth_tile = make_paper()
    tooth = tile(tooth_tile, H, W)

    seg = detect_segments(S)
    seg = merge_segments(S, seg)
    u, ln, th = seg_geom(seg)
    seg = seg[ln >= 18]
    vps = estimate_vps(seg, rng, n_vp=4, centre=(W / 2, H / 2))
    for i, v in enumerate(vps):
        q = vp_point(v)
        log(f"VP{i}: " + (f"({q[0]:.0f},{q[1]:.0f})" if q is not None else f"inf dir {v[:2]}"))
    A = line_attrs(S, seg, vps)
    seg = pencil_merge(S, seg, A, vps)
    A = line_attrs(S, seg, vps)
    seg = snap_to_vp(seg, A, vps)
    kind, imp = classify(S, seg, A)
    log("lines: " + " ".join(f"{k}={int((kind == k).sum())}" for k in ('profile', 'primary', 'detail', 'drop')))

    lines = build_line_strokes(S, seg, kind, imp, A, rng)
    # mask of straight lines for contour de-duplication
    lm = np.zeros((H, W), np.uint8)
    for i in np.where(kind != 'drop')[0]:
        cv2.line(lm, tuple(int(v) for v in seg[i, 0:2]), tuple(int(v) for v in seg[i, 2:4]), 1, 3)
    hv = np.zeros((H, W), np.uint8)
    for i in np.where(np.isin(kind, ['profile', 'primary']))[0]:
        cv2.line(hv, tuple(int(v) for v in seg[i, 0:2]), tuple(int(v) for v in seg[i, 2:4]), 1, 3)
    major = build_major(S, hv.astype(bool), rng)
    lines += major
    for st in major:
        cv2.polylines(lm, [np.round(st['pts']).astype(np.int32)], False, 1, 3)
    lines += build_contours(S, lm.astype(bool), rng)
    cons = build_construction(S, seg, kind, A, vps, rng)

    bands = tone_bands(S)
    fam = family_field(S, seg, kind, A, vps)
    tone = build_tone(S, bands, fam, vps, rng)
    tone += build_reflections(S, rng, bands)
    log(f"strokes: lines {len(lines)} construction {len(cons)} tone {len(tone)}")

    a_lines = raster(cons + lines, H, W, tooth, solid=True)
    log("lines rastered")
    a_tone = raster(tone, H, W, tooth) * 0.86
    log("tone rastered")
    meta = dict(source=os.path.basename(args.inp), trim_ltrb=list(trim), source_size=list(src), scale=2,
                vps=[(vp_point(v).round(1).tolist() if vp_point(v) is not None else None) for v in vps])
    comp, n = write_outputs(args.out, bgr2, S, paper_tile, tooth, lines, cons, tone, a_lines, a_tone, meta)
    a_struct = raster(lines, H, W, tooth)
    rep = alignment_report(S, a_struct, seg, kind)
    log(f"wrote {args.out}  strokes={n}  alignment {rep}")
    if args.debug:
        dbg = np.zeros((H, W, 3), np.uint8)
        dbg[..., 0] = bands * 50
        dbg[..., 1] = S.sky * 255
        dbg[..., 2] = S.clutter * 255
        cv2.imwrite(os.path.join(args.out, 'debug_masks.jpg'), dbg)


if __name__ == '__main__':
    main()
