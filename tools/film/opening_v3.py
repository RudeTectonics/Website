"""
PARALLAX opening, third cut (11 December brief): 16.5 s, five shots, all from seedance_15s_opening.mp4, black and
white with a vintage Bolex 16 mm print look. The architect is only seen from behind (shot A) or as hands.

    python3 opening_v3.py --src seedance_15s_opening.mp4 --sky SKY_DIR --work WORK_DIR [--stage all|a|shots|master]

SKY_DIR is the output of skyline_v3.py (Blender: the new view through the studio window, beauty + depth).
Writes in WORK_DIR: opening_v3_master.mov (ProRes 422 HQ, silent), edl_v3.json, contact_v3.jpg,
skyline_before_after.jpg, opening_v3_last.png, and caches (shot luma as 16-bit FFV1, the shot-A plates and mattes).

The timeline (24 fps; the sound is scored to these cut times, so they are fixed). 0.6, 4.3, 7.3 and 10.3 s are not on
frame boundaries at 24 fps (14.4, 103.2, 175.2, 247.2 frames), so each cut sits on the nearest frame (<= 17 ms early):

    frames   0- 13  black, fading up into A
    frames  14-102  A  source 0-88 at 1x, the studio from behind, the view replaced by a new skyline
    frames 103-174  B  source 89-130 slowed to 72 frames (desk, notebook, coffee)
    frames 175-246  D  source 156-186 slowed to 72 frames (graphite macro)
    frames 247-323  F  source 212-244 slowed to 77 frames (the sail forms, rapid strokes)
    frames 324-395  H  source 257-265 slowed to 72 frames + a slow digital push and track along the final line;
                       the last frame is a clean frame of the long horizontal line (the website's line continues it)

Shot A, the window: the camera dollies in (the room scales by 1.25 over the shot while the distant view stays put), so
the window aperture is tracked per frame (sub-pixel fits of the window head, sill, mullions and the two slanted
external fins, smoothed over time), the foreground (table, papers, cup, man, chair, trestles) is tracked as one rigid
layer, and the man/table matte comes from all 89 frames at once: in foreground-stabilised coordinates a foreground
pixel stays constant while a view pixel matches a clean plate of the old view. Per frame, the matte's edge band is
re-estimated from luminance against the old plate (so his hair keeps its real rim) and the composite removes the old
view's share of mixed edge pixels (out = I + a_view * (new - old)), which is what keeps a halo from forming.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

import cv2
import numpy as np

FPS, W, H = 24, 1920, 1080
LUMA = np.array([0.2126, 0.7152, 0.0722], np.float32)

# (id, purpose, source first, source last (inclusive), output frames, method)
SHOTS = [
    ("BLACK", "A breath of darkness; fades up into the studio.", None, None, 14, "black"),
    ("A", "The studio: the architect from behind at his trestle table, a dense skyline beyond the glass (the view is "
          "replaced; the camera's slow dolly-in is the original).", 0, 88, 89, "1x"),
    ("B", "The desk: open notebook, coffee, instruments. The tools before the idea.", 89, 130, 72, "flow"),
    ("D", "Macro: the graphite tip on the grain of the paper.", 156, 186, 72, "flow"),
    ("F", "Rapid strokes: the sail forms appear under the hand.", 212, 244, 77, "flow"),
    ("H", "The final long horizontal line; the camera pushes in and tracks with it. Ends on the clean line the "
          "website continues.", 257, 265, 72, "flow+dissolve"),
]
TOTAL = sum(s[4] for s in SHOTS)          # 396
FADE_IN = 12                              # frames of fade-up at the start of A
H_DRAW, H_EXIT = 57, 6                    # shot H: output frames of drawing (flow) and of the hand's exit


# ------------------------------------------------------------------ io
def read_range(video, a, b):
    """Source frames a..b (inclusive), RGB uint8."""
    cmd = ["ffmpeg", "-v", "error", "-i", video, "-vf", f"select='between(n,{a},{b})'", "-vsync", "0",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    fr = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)
    assert len(fr) == b - a + 1, (len(fr), a, b)
    return fr                                   # uint8; luma() converts one frame at a time


def luma(rgb):
    if rgb.dtype == np.uint8:
        rgb = rgb.astype(np.float32) / 255
    return (rgb * LUMA).sum(-1).astype(np.float32)


def writer(path, gray=True):
    return subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray16le" if gray else "rgb48le",
                             "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "ffv1", "-level", "3",
                             "-pix_fmt", "gray16le" if gray else "gbrp16le", path], stdin=subprocess.PIPE)


def put(p, x):
    p.stdin.write((np.clip(x, 0, 1) * 65535 + 0.5).astype("<u2").tobytes())


def stream_gray(path):
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", path, "-f", "rawvideo", "-pix_fmt", "gray16le", "-"],
                         stdout=subprocess.PIPE)
    n = W * H * 2
    while True:
        b = p.stdout.read(n)
        if len(b) < n:
            break
        yield np.frombuffer(b, "<u2").reshape(H, W).astype(np.float32) / 65535
    p.stdout.close(); p.wait()


def ell(r):
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))


def peak(p):
    i = int(np.argmax(p))
    if 0 < i < len(p) - 1:
        a, b, c = p[i - 1], p[i], p[i + 1]
        d = a - 2 * b + c
        return i + (0.5 * (a - c) / d if d != 0 else 0.0), p[i]
    return float(i), p[i]


# ================================================================== shot A: tracking the window and the foreground
def track_shot_a(Y):
    """Per-frame measurements on the 89 luma frames (0..1): window head/sill/mullions/fins and two similarity
    transforms from frame 0 (the distant view, and the foreground table layer)."""
    N = len(Y)
    g8 = [(np.clip(y, 0, 1) * 255).astype(np.uint8) for y in Y]
    sift = cv2.SIFT_create(5000)
    k0, d0 = sift.detectAndCompute(g8[0], None)
    out = {k: [] for k in ("top", "left", "right", "view", "fg", "topL", "topR", "botL", "botR", "lfA", "lfB", "rfA", "rfB")}
    for k in range(N):
        b = cv2.GaussianBlur(Y[k] * 255, (0, 0), 1.0)
        gy = cv2.Sobel(b, cv2.CV_32F, 0, 1, ksize=3); gx = cv2.Sobel(b, cv2.CV_32F, 1, 0, ksize=3)
        s = 1 + 0.15 * k / 88                               # a first guess of the window-plane scale
        yt = int(667 + s * (226 - 667)); xl = int(970 + s * (286 - 970)); xr = int(970 + s * (1648 - 970))
        cols = np.r_[500:850, 1100:1400]
        out["top"].append(yt - 12 + peak(gy[yt - 12:yt + 13][:, cols].mean(1))[0])
        rows = np.r_[260:360]
        out["left"].append(xl - 12 + peak(gx[rows][:, xl - 12:xl + 13].mean(0))[0])
        out["right"].append(xr - 12 + peak(gx[rows][:, xr - 12:xr + 13].mean(0))[0])
        sx = (out["right"][k] - out["left"][k]) / (out["right"][0] - out["left"][0])
        X = lambda x0: out["left"][k] + sx * (x0 - out["left"][0])
        yt = int(round(out["top"][k]))
        for nm, c0, c1 in (("topL", 420, 700), ("topR", 1250, 1550)):
            out[nm].append(yt - 8 + peak(gy[yt - 8:yt + 9, int(X(c0)):int(X(c1))].mean(1))[0])
        for nm, c0, c1 in (("botL", 380, 560), ("botR", 1400, 1560)):     # water -> the brighter sill
            yb0 = int(785 + (k / 88) * 20) - 10
            out[nm].append(yb0 + peak(gy[yb0:yb0 + 24, int(X(c0)):int(X(c1))].mean(1))[0])
        # the left fin (dark, outside the glass) against the bright view
        ys, xs = [], []
        for y in range(470, int(out["botL"][-1]) - 15, 6):
            y0 = 667 + (y - 667) / sx
            lo = int(X(292 + 0.1235 * (y0 - 450))) - 10
            p, v = peak(gx[y, lo:lo + 21])
            if v > 20:
                ys.append(y); xs.append(lo + p)
        a = np.polyfit(ys, xs, 1); r = np.abs(np.polyval(a, ys) - xs); a = np.polyfit(np.array(ys)[r < 1.5], np.array(xs)[r < 1.5], 1)
        out["lfA"].append(a[0]); out["lfB"].append(a[1])
        # the right fin (lighter concrete) against the water
        ys, xs, prev = [], [], None
        for y in range(int(out["botR"][-1]) - 12, 520, -4):
            y0 = 667 + (y - 667) / sx
            xp = X(1650 - (1650 - 1596) * (y0 - 430) / (790 - 430)) if prev is None else prev
            lo = int(round(xp)) - 8
            p, v = peak(np.abs(gx[y, lo:lo + 17]))
            if v > 5:
                ys.append(y); xs.append(lo + p); prev = lo + p
        a = np.polyfit(ys, xs, 1); r = np.abs(np.polyval(a, ys) - xs); a = np.polyfit(np.array(ys)[r < 1.5], np.array(xs)[r < 1.5], 1)
        out["rfA"].append(a[0]); out["rfB"].append(a[1])
        if k == 0:
            out["view"].append([1, 0, 0, 0, 1, 0]); out["fg"].append([1, 0, 0, 0, 1, 0]); continue
        kk, dd = sift.detectAndCompute(g8[k], None)
        m = cv2.BFMatcher().knnMatch(d0, dd, k=2)
        gm = [x for x, z in m if x.distance < 0.7 * z.distance]
        pa = np.float32([k0[x.queryIdx].pt for x in gm]); pb = np.float32([kk[x.trainIdx].pt for x in gm])
        inv = (pa[:, 0] > 380) & (pa[:, 0] < 1560) & (pa[:, 1] > 260) & (pa[:, 1] < 700) & \
              ~((pa[:, 0] > 850) & (pa[:, 0] < 1100) & (pa[:, 1] > 560))
        M, _ = cv2.estimateAffinePartial2D(pa[inv], pb[inv], ransacReprojThreshold=1.5)
        out["view"].append(M.flatten().tolist())
        infg = (pa[:, 0] > 620) & (pa[:, 0] < 1300) & (pa[:, 1] > 700) & (pa[:, 1] < 1000)
        M, _ = cv2.estimateAffinePartial2D(pa[infg], pb[infg], ransacReprojThreshold=2)
        out["fg"].append(M.flatten().tolist())
    return {a: np.asarray(b, float).tolist() for a, b in out.items()}


# foreground region of interest, the table top and the cup, in frame-0 coordinates (measured on the source)
ROI0 = np.array([[620, 708], [860, 700], [872, 640], [915, 585], [1020, 582], [1065, 640], [1080, 700], [1300, 705],
                 [1300, 770], [1200, 770], [1200, 830], [1060, 830], [1060, 800], [870, 800], [870, 830], [720, 830],
                 [720, 770], [620, 770]], np.float64)
TABLE0 = np.array([[674, 718], [1240, 718], [1283, 744], [1283, 755.5], [638, 755.5], [638, 744]], np.float64)
HEAD0 = ((967, 632), (46, 48))
CUP0 = ((872, 714), (13, 8))


class Geometry:
    """Smoothed per-frame window aperture and layer transforms of shot A."""

    def __init__(self, t):
        self.N = N = len(t["top"])
        k = np.arange(N)
        sm = lambda v: np.polyval(np.polyfit(k, np.asarray(v, float), 3), k)
        self.L, self.R = sm(t["left"]), sm(t["right"])
        self.TL, self.TR, self.BL, self.BR = sm(t["topL"]), sm(t["topR"]), sm(t["botL"]), sm(t["botR"])
        self.sx = (self.R - self.L) / (self.R[0] - self.L[0]); self.ax = self.L - self.sx * self.L[0]
        Tm, Bm = (self.TL + self.TR) / 2, (self.BL + self.BR) / 2
        self.sy = (Bm - Tm) / (Bm[0] - Tm[0]); self.ay = Tm - self.sy * Tm[0]
        self.lfA, self.lfB = sm(t["lfA"]), sm(t["lfB"])
        # the right fin stands outside the glass and scales less than the window: fit that factor on frames 5..66
        self.a0, self.b0 = np.mean(t["rfA"][:4]), np.mean(t["rfB"][:4])
        best = None
        for f in np.linspace(0.6, 1.0, 81):
            e = [self.rf_x(kk, y, f) - (t["rfA"][kk] * y + t["rfB"][kk]) for kk in range(5, 67) for y in (560, 640, 720)]
            r = float(np.sqrt(np.mean(np.square(e))))
            if best is None or r < best[1]:
                best = (f, r)
        self.FR, self.FR_rms = best
        V, F = np.array(t["view"]), np.array(t["fg"])
        self.V = np.stack([sm(V[:, i]) for i in range(6)], 1); self.F = np.stack([sm(F[:, i]) for i in range(6)], 1)
        self.V[0] = self.F[0] = [1, 0, 0, 0, 1, 0]
        self.YY, self.XX = np.mgrid[0:H, 0:W].astype(np.float32)

    def rf_x(self, kk, y, f):
        s_x, s_y = 1 + (self.sx[kk] - 1) * f, 1 + (self.sy[kk] - 1) * f
        cx = -self.ax[kk] / (self.sx[kk] - 1 + 1e-9) if kk > 0 else 0
        cy = -self.ay[kk] / (self.sy[kk] - 1 + 1e-9) if kk > 0 else 0
        y0 = cy + (y - cy) / s_y
        return cx + s_x * ((self.a0 * y0 + self.b0) - cx)

    def aperture(self, kk):
        """(coverage 0..1 anti-aliased, signed distance in px, positive inside) of the window view in frame kk."""
        XX, YY = self.XX, self.YY
        x0, x1 = self.ax[kk] + self.sx[kk] * 560, self.ax[kk] + self.sx[kk] * 1400
        ytop = self.TL[kk] + (self.TR[kk] - self.TL[kk]) * (XX - x0) / (x1 - x0)
        ybot = self.BL[kk] + (self.BR[kk] - self.BL[kk]) * (XX - x0) / (x1 - x0)
        xl = np.maximum(self.L[kk], self.lfA[kk] * YY + self.lfB[kk])
        xr = np.minimum(self.R[kk] - (8.1 + 2.4 * kk / 88), self.rf_x(kk, YY, self.FR))   # inside the mullion
        d = np.minimum.reduce([YY - ytop, ybot - YY, XX - xl, xr - XX])
        return np.clip(d + 0.5, 0, 1).astype(np.float32), d

    def view_M(self, kk):
        return self.V[kk].reshape(2, 3)

    def fg_M(self, kk):
        return self.F[kk].reshape(2, 3)

    def roi(self, kk, grow=0):
        M = self.fg_M(kk); P = ROI0 @ M[:, :2].T + M[:, 2]
        m = np.zeros((H, W), np.uint8); cv2.fillPoly(m, [np.round(P * 8).astype(np.int32)], 1, shift=3)
        if grow:
            m = cv2.dilate(m, ell(grow))
        return m.astype(bool)


def objects0(y0):
    """Papers and cup (bright, on the table) and the head, frame-0 coordinates (uint8 masks)."""
    tob = np.zeros((H, W), np.uint8); tob[708:756, 650:1280] = y0[708:756, 650:1280] > 0.42
    head = np.zeros((H, W), np.uint8); cv2.ellipse(head, HEAD0[0], HEAD0[1], 0, 0, 360, 1, -1)
    return tob, head


def old_plate(Y, G):
    """Clean plate of the ORIGINAL view in frame-0 view coordinates (only used to separate the edges from it), and
    the number of frames each plate pixel was certainly view."""
    N = len(Y)
    tob, head = objects0(Y[0])
    tob = cv2.dilate(tob, ell(3))
    acc = np.zeros((N, H, W), np.float32); val = np.zeros((N, H, W), bool)
    for k in range(N):
        y = Y[k]; a, d = G.aperture(k); M = G.fg_M(k)
        tk = cv2.warpAffine(tob, M, (W, H), flags=cv2.INTER_NEAREST) > 0
        hk = cv2.warpAffine(head, M, (W, H), flags=cv2.INTER_NEAREST) > 0
        rough = (G.roi(k, 6) & (y < 0.20)) | tk | (hk & (y > 0.35))
        rough = cv2.dilate(rough.astype(np.uint8), ell(4)) > 0
        Mi = cv2.invertAffineTransform(G.view_M(k))
        acc[k] = cv2.warpAffine(y, Mi, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        val[k] = cv2.warpAffine(((d > 2.5) & ~rough).astype(np.uint8), Mi, (W, H), flags=cv2.INTER_NEAREST) > 0
    cnt = val.sum(0)
    B = np.zeros((H, W), np.float32)
    for r0 in range(0, H, 60):
        s = acc[:, r0:r0 + 60].copy(); s[~val[:, r0:r0 + 60]] = np.nan
        with np.errstate(all="ignore"):
            B[r0:r0 + 60] = np.nan_to_num(np.nanmedian(s, 0))
    del acc, val
    hole = cnt == 0
    apmax = cv2.dilate((G.aperture(N - 1)[1] > -3).astype(np.uint8), ell(4)) > 0
    B[hole & ~apmax] = 0; hole &= apmax
    Bi = cv2.inpaint((np.clip(B, 0, 1) * 255).astype(np.uint8), hole.astype(np.uint8), 5, cv2.INPAINT_TELEA).astype(np.float32) / 255
    return np.where(hole, Bi, B).astype(np.float32), cnt.astype(np.float32)


PX0, PY0, PX1, PY1 = 560, 540, 1360, 880       # the crop (frame-0 coordinates) the foreground matte is built in


def fg_prior(Y, G, oldB, cnt):
    """Static matte of the table/papers/cup/man/chair/trestles in frame-0 foreground coordinates, from the evidence of
    all frames: once the dolly is undone a foreground pixel is constant, a view pixel matches the old view's plate."""
    N = len(Y); w, h = PX1 - PX0, PY1 - PY0
    Ys = np.zeros((N, h, w), np.float32); Bs = np.zeros_like(Ys); Ws = np.zeros_like(Ys)
    for k in range(N):
        B = cv2.warpAffine(oldB, G.view_M(k), (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        C = cv2.warpAffine(cnt, G.view_M(k), (W, H), flags=cv2.INTER_NEAREST)
        a, d = G.aperture(k)
        Mi = cv2.invertAffineTransform(G.fg_M(k)); Mi[:, 2] -= [PX0, PY0]
        wp = lambda im, fl=cv2.INTER_LINEAR: cv2.warpAffine(im, Mi, (w, h), flags=fl, borderMode=cv2.BORDER_REPLICATE)
        Ys[k] = wp(Y[k]); Bs[k] = wp(B); Ws[k] = wp(((C >= 3) & (d > 2)).astype(np.float32), cv2.INTER_NEAREST)
    med = np.median(Ys, 0)
    Efg = np.abs(Ys - med).mean(0)
    wt = Ws.sum(0)
    Ebg = (np.abs(Ys - Bs) * Ws).sum(0) / np.maximum(wt, 1)
    roi = np.zeros((h, w), np.uint8); cv2.fillPoly(roi, [np.round(ROI0 - [PX0, PY0]).astype(np.int32)], 1)
    roi = cv2.dilate(roi, ell(10)) > 0
    s = cv2.GaussianBlur(Ebg - Efg, (0, 0), 0.8)
    tq = np.zeros((h, w), np.uint8); cv2.fillPoly(tq, [np.round((TABLE0 - [PX0, PY0]) * 8).astype(np.int32)], 1, shift=3)
    hd = np.zeros((h, w), np.uint8); cv2.ellipse(hd, (HEAD0[0][0] - PX0, HEAD0[0][1] - PY0), (50, 52), 0, 0, 360, 1, -1)
    ob = np.zeros((H, W), np.uint8); ob[704:756, 650:1280] = Y[0][704:756, 650:1280] > 0.42
    ob = cv2.dilate(ob, ell(3))[PY0:PY1, PX0:PX1]
    local = (hd > 0) | (ob > 0)              # where the plate is rarely seen (hair rim, papers), unknown means foreground
    fg = (((s > 0.012) & ((wt >= 3) | local)) | (local & (wt < 3)) | (med < 0.13) | (tq > 0)) & roi
    fg = cv2.morphologyEx(fg.astype(np.uint8), cv2.MORPH_OPEN, ell(1))
    n, lab, st, _ = cv2.connectedComponentsWithStats(fg, connectivity=8)
    keep = np.zeros(n, bool); keep[1:] = st[1:, cv2.CC_STAT_AREA] > 800
    fg = keep[lab]
    # holes: the view must connect to the view outside the region of interest above the sill, not through the floor
    bg = (~fg).astype(np.uint8); n, lab = cv2.connectedComponents(bg, connectivity=4)
    seeds = (~roi) & (np.arange(h)[:, None] < 240)
    ok = np.unique(lab[seeds & ~fg]); ok = ok[ok > 0]
    fg = fg | ((~np.isin(lab, ok)) & (bg > 0))
    fg = cv2.morphologyEx(fg.astype(np.uint8), cv2.MORPH_CLOSE, ell(1)) > 0
    cup = np.zeros((h, w), np.uint8); cv2.ellipse(cup, (CUP0[0][0] - PX0, CUP0[0][1] - PY0), CUP0[1], 0, 0, 360, 1, -1)
    fg |= cup > 0
    P = np.zeros((H, W), np.float32); P[PY0:PY1, PX0:PX1] = fg
    return P, med


def nblur(v, w, s):
    a = cv2.GaussianBlur(v * w, (0, 0), s); b = cv2.GaussianBlur(w, (0, 0), s)
    return a / np.maximum(b, 1e-5), b


def matte(k, y, G, oldB, cnt, prior):
    """Per-frame matte: the tracked prior, with its edge band re-estimated from luminance against the old view."""
    B = cv2.warpAffine(oldB, G.view_M(k), (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    C = cv2.warpAffine(cnt, G.view_M(k), (W, H), flags=cv2.INTER_NEAREST)
    a, d = G.aperture(k)
    prb = cv2.warpAffine(prior, G.fg_M(k), (W, H), flags=cv2.INTER_LINEAR) > 0.5
    core = cv2.erode(prb.astype(np.uint8), ell(3)) > 0
    outer = ~(cv2.dilate(prb.astype(np.uint8), ell(3)) > 0)
    band = ~core & ~outer
    Bs, wb = nblur(y, (outer & (d > 1)).astype(np.float32), 3.0)       # where the old plate is unreliable
    rel = np.clip((C - 2) / 4, 0, 1) * (d > 1)
    Be = np.where(wb > 0.01, B * rel + Bs * (1 - rel), B)
    F, wf = nblur(y, core.astype(np.float32), 2.5)
    F = np.where(wf > 0.01, F, y)
    den = F - Be
    al_lum = np.clip((y - Be) / np.where(np.abs(den) < 1e-3, 1e-3, den), 0, 1)
    wc = np.clip((np.abs(den) - 0.06) / 0.08, 0, 1)                    # trust luminance only where there is contrast
    pr_soft = cv2.GaussianBlur(prb.astype(np.float32), (0, 0), 0.7)
    al = np.where(band, wc * al_lum + (1 - wc) * pr_soft, prb.astype(np.float32))
    return dict(alpha=al.astype(np.float32), B=Be, aperture=a, d=d, band=band)


def composite(k, y, G, oldB, cnt, prior, newplate):
    m = matte(k, y, G, oldB, cnt, prior)
    N = cv2.warpAffine(newplate, G.view_M(k), (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    av = m["aperture"] * (1 - m["alpha"])
    lin = av * N + (1 - av) * y
    diff = y + av * (N - m["B"])                     # mixed edge pixels: swap the old view's share for the new one
    e = cv2.GaussianBlur(m["band"].astype(np.float32), (0, 0), 0.8) * np.clip(m["d"] - 1, 0, 1)
    return np.clip(lin * (1 - e) + diff * e, 0, 1).astype(np.float32), m


# ================================================================== the new view (atmosphere on the Blender render)
def s2l(x):
    return np.where(x <= 0.04045, x / 12.92, ((np.maximum(x, 0) + 0.055) / 1.055) ** 2.4)


def l2s(x):
    x = np.clip(x, 0, 1)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(x, 1 / 2.4) - 0.055)


def fbm(seed, w, h, octaves=5, base=4, persist=0.55):
    rng = np.random.default_rng(seed); acc = np.zeros((h, w), np.float32); amp, tot = 1.0, 0.0
    for o in range(octaves):
        gw = base * 2 ** o; gh = max(2, int(gw * h / w))
        acc += amp * cv2.resize(rng.random((gh + 1, gw + 1)).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
        tot += amp; amp *= persist
    acc /= tot
    return (acc - acc.min()) / (acc.max() - acc.min() + 1e-6)


PLATE = dict(haze_m=5500, far0=8000, far_m=3500, fog_s=1 / 1100, fog_h=22, expo=1.5, sky_k=0.78, air_k=0.93, glare=0.22,
             soft=0.6, water_haze=0.2, band_a=0.7, band_w=22, mist_a=0.55, mist_w=14, mist_up=6, fog_c=1.12)


def new_plate(skydir, P=PLATE):
    """Linear-light view from the render: aerial perspective from the depth pass, low morning fog by height, a mist
    bank along the waterfront, the sky, veiling glare from the sun beyond the upper left."""
    meta = json.load(open(os.path.join(skydir, "skyline.json")))
    b = cv2.imread(os.path.join(skydir, "beauty.png"), -1)[..., :3][..., ::-1].astype(np.float32) / 65535
    d = cv2.imread(os.path.join(skydir, "depth.png"), -1)[..., 2].astype(np.float32) / 65535 * meta["zmax"]
    L = (s2l(b) * LUMA).sum(-1) * P["expo"]
    fpx = meta["focal_mm"] / meta["sensor_mm"] * W; p = np.radians(meta["pitch_deg"])
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    x = (xx - W / 2 + 0.5) / fpx; y = -(yy - H / 2 + 0.5) / fpx
    zdir = (y * np.cos(p) - np.sin(p)) / np.sqrt(1 + x * x + y * y)
    sky = d <= 0
    d = np.where(sky, 1e6, d)
    z = meta["cam_z"] + d * zdir
    u, v = xx / W, yy / H
    hz = H / 2 - np.tan(p) * fpx
    e = (hz - yy) / H

    def skyf(e_, u_, v_):
        g = 0.95 - 0.55 * np.clip(e_, 0, 1) ** 0.8
        return g * (1 + 0.5 * np.exp(-(((u_ + 0.05) / 0.45) ** 2 + ((v_ + 0.1) / 0.5) ** 2))) * P["sky_k"]
    A = skyf(np.zeros_like(u), u, np.full_like(v, hz / H)) * P["air_k"]       # the airlight is the horizon sky
    T = np.exp(-d / P["haze_m"]) * np.exp(-np.maximum(d - P["far0"], 0) / P["far_m"])
    out = L * T + A * (1 - T)
    Hf = P["fog_h"]
    s = P["fog_s"] * (0.35 + 1.3 * fbm(7, W, H, 5, 3) * (0.7 + 0.6 * fbm(9, W, H, 4, 10)))
    zd = np.minimum(zdir, -1e-4)
    tau = s * Hf / (-zd) * (np.exp(-np.maximum(z, 0) / Hf) - np.exp(-meta["cam_z"] / Hf))
    Tf = np.exp(-np.where(sky, 0, tau))
    out = out * Tf + A * P["fog_c"] * (1 - Tf)
    g = skyf(e, u, v)
    cl = cv2.resize(fbm(21, W // 2, H * 2, 6, 3), (W, H), interpolation=cv2.INTER_AREA)
    cl = np.clip((cl - 0.5) * 2.5, 0, 1) * np.clip(e * 4, 0, 1)
    g = g * (1 - 0.10 * cl) + 0.10 * cl * (1 - v)
    out = np.where(sky, g, out)
    band = np.exp(-((yy - hz + 6) / P["band_w"]) ** 2) * (0.6 + 0.4 * fbm(31, W, H, 4, 6))
    out = out + (A * 1.05 - out) * band * np.clip((d - 6000) / 3000, 0, 1) * P["band_a"]
    srow = H / 2 + np.tan(np.arctan(meta["cam_z"] / meta["shore"]) - p) * fpx
    mist = np.exp(-((yy - srow + P["mist_up"]) / P["mist_w"]) ** 2) * (0.5 + 0.5 * fbm(41, W, H, 5, 5))
    out = out + (A * 1.08 - out) * mist * P["mist_a"]
    wm = np.clip((yy - srow - 3) / 6, 0, 1)
    wb = cv2.GaussianBlur(out.astype(np.float32), (0, 0), sigmaX=3, sigmaY=7)
    out = out * (1 - wm) + (wb + (A * 0.95 - wb) * P["water_haze"]) * wm
    r = np.sqrt(((u + 0.12) / 1.0) ** 2 + ((v + 0.3) / 0.75) ** 2)
    out = out + P["glare"] * np.exp(-r / 0.35)
    return cv2.GaussianBlur(out.astype(np.float32), (0, 0), P["soft"])


def match_levels(x, ref, mx, mref, qs=(0.5, 50, 99.5)):
    """Map x so its black point, median and white point (inside mx) equal ref's (inside mref)."""
    a = np.percentile(x[mx], qs); b = np.percentile(ref[mref], qs)
    a = np.maximum.accumulate(a + np.arange(len(a)) * 1e-5)
    m = np.interp(x, a, b)
    lo, hi = x < a[0], x > a[-1]
    m[lo] = b[0] + (x[lo] - a[0]) * (b[1] - b[0]) / (a[1] - a[0] + 1e-6)
    m[hi] = b[-1] + (x[hi] - a[-1]) * (b[-1] - b[-2]) / (a[-1] - a[-2] + 1e-6)
    return np.clip(m, 0, 1).astype(np.float32), dict(new=a.tolist(), ref=b.tolist(), q=list(qs))


# ================================================================== slow motion
FALLBACK_E = 0.07


def flow_pair(a8, b8):
    dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    dis.setFinestScale(0); dis.setPatchSize(12); dis.setPatchStride(4)
    dis.setGradientDescentIterations(25); dis.setVariationalRefinementIterations(5)
    return dis.calc(a8, b8, None), dis.calc(b8, a8, None)


def warp(img, flow):
    h, w = flow.shape[:2]
    gx, gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    return cv2.remap(img, gx + flow[..., 0], gy + flow[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def interp(a, b, t, f01, f10, c0, c1):
    """Frame at time t between a and b: both frames warped along linearly approximated intermediate flows, weighted
    by forward/backward consistency; where neither warp can be trusted (or they disagree) a plain dissolve."""
    ft0 = -(1 - t) * t * f01 + t * t * f10
    ft1 = (1 - t) * (1 - t) * f01 - t * (1 - t) * f10
    w0, w1 = warp(a, ft0), warp(b, ft1)
    v0, v1 = np.exp(-warp(c0, ft0) / 1.5), np.exp(-warp(c1, ft1) / 1.5)
    k0, k1 = (1 - t) * v0 + 1e-3, t * v1 + 1e-3
    R = (k0 * w0 + k1 * w1) / (k0 + k1)
    conf = np.maximum(v0, v1) * np.exp(-cv2.GaussianBlur(np.abs(w0 - w1), (0, 0), 2.0) / FALLBACK_E)
    conf = cv2.GaussianBlur(conf.astype(np.float32), (0, 0), 3.0)
    return conf * R + (1 - conf) * ((1 - t) * a + t * b)


def retime(frames, times, dissolve_from=None):
    """frames: luma frames; times: source positions (float, in frame units). Flow interpolation, or a dissolve from
    source position `dissolve_from` on (where motion blur defeats the flow)."""
    out, cache = [], {}
    n = len(frames)
    for s in times:
        i = min(int(np.floor(s)), n - 2); t = s - i
        if t < 1e-4:
            out.append(frames[i]); continue
        if t > 1 - 1e-4:
            out.append(frames[i + 1]); continue
        if dissolve_from is not None and i >= dissolve_from:
            out.append((1 - t) * frames[i] + t * frames[i + 1]); continue
        if i not in cache:
            cache.clear()
            a8, b8 = [(np.clip(f, 0, 1) * 255).astype(np.uint8) for f in (frames[i], frames[i + 1])]
            f01, f10 = flow_pair(a8, b8)
            c0 = np.linalg.norm(f01 + warp(f10, f01), axis=-1); c1 = np.linalg.norm(f10 + warp(f01, f10), axis=-1)
            cache[i] = (f01, f10, c0, c1)
        out.append(interp(frames[i], frames[i + 1], t, *cache[i]))
    return out


# ================================================================== shot H: the clean last frame and the camera move
def line_fit(y):
    xs = np.arange(100, 1300, 8); ys = []
    for x in xs:
        col = y[:, x - 3:x + 4].mean(1)
        r = np.convolve(col, np.ones(25) / 25, "same") - col
        r[:350] = 0; r[750:] = 0
        ys.append(np.argmax(r))
    a, b = np.polyfit(xs, ys, 1)
    return a, b


def clean_end(y, a, b, x_clean=(120, 800)):
    """The out-of-focus hand leaving the upper right of the last source frame, replaced by the backdrop continued
    row by row from the clean left part (everything there is far out of focus); the line itself is kept."""
    X = np.arange(W, dtype=np.float32)
    sel = np.arange(*x_clean)
    # the reference columns without the line: bridge its band vertically, so no row inherits its darkness
    ref = y.copy()
    for x in sel:
        r0, r1 = int(a * x + b - 34), int(a * x + b + 34)      # the stroke is several strands, ~40 px tall here
        ref[r0:r1, x] = np.linspace(np.median(y[r0 - 8:r0, x]), np.median(y[r1:r1 + 8, x]), r1 - r0)
    A = np.stack([np.ones_like(sel), sel / 1000.0], 1).astype(np.float32)
    co = np.linalg.lstsq(A, ref[:, sel].T, rcond=None)[0]
    co = np.stack([np.convolve(c, np.ones(21) / 21, "same") for c in co])
    med = np.median(ref[:, sel], axis=1); med = np.convolve(np.pad(med, 15, mode="edge"), np.ones(31) / 31, "valid")
    edge = co[0] + co[1] * (x_clean[1] / 1000.0)
    k = np.clip((X - x_clean[1]) / 400.0, 0, 1)[None, :]
    fill = np.clip(edge[:, None] * (1 - k) + med[:, None] * k, 0, 1).astype(np.float32)
    fill[:8] = fill[8]
    # the stroke's envelope (its strands fan out a little): top and bottom dark rows on the clean left, extended
    xs, tops, bots = [], [], []
    for x in range(100, 900, 10):
        c0 = int(a * x + b)
        col = y[c0 - 60:c0 + 60, x - 2:x + 3].mean(1)
        paper = np.median(np.r_[col[:15], col[-15:]])
        dark = np.nonzero(col < paper - 0.12)[0]
        if len(dark) > 2:
            xs.append(x); tops.append(c0 - 60 + dark[0]); bots.append(c0 - 60 + dark[-1])
    ta, tb = np.polyfit(xs, tops, 1); ba, bb = np.polyfit(xs, bots, 1)
    yy = np.arange(H, dtype=np.float32)[:, None]
    keep_line = (yy > (ta * X + tb)[None, :] - 6) & (yy < (ba * X + bb)[None, :] + 6)
    ly = ba * X + bb
    diff = cv2.GaussianBlur(np.abs(y - fill), (0, 0), 6)
    m = (diff > 0.035) & (X[None, :] > x_clean[1] - 60) & ~keep_line & (yy < ly[None, :] + 40)
    m = cv2.GaussianBlur(cv2.dilate(m.astype(np.uint8), ell(20)).astype(np.float32), (0, 0), 25)
    m = m * (1 - cv2.GaussianBlur(keep_line.astype(np.float32), (0, 0), 4))
    return (y * (1 - m) + fill * m).astype(np.float32)


def ease(u):
    u = np.clip(u, 0, 1)
    return u * u * (3 - 2 * u)


def camera_move(y, u, cy, scale1=1.07, track=55.0):
    """Digital push-in (1 -> scale1) and lateral track to the right (px of source) about the line's height."""
    s = 1 + (scale1 - 1) * ease(u); tx = track * ease(u)
    c = np.array([W / 2, cy])
    # output p -> source q = c + (p - c) / s + (tx, 0)
    M = np.array([[1 / s, 0, c[0] - c[0] / s + tx], [0, 1 / s, c[1] - c[1] / s]], np.float64)
    return cv2.warpAffine(y, M, (W, H), flags=cv2.INTER_LANCZOS4 | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REFLECT)


# ================================================================== the look: a Bolex 16 mm black-and-white print
def smooth_noise(n, seed, sigma):
    r = np.random.default_rng(seed).standard_normal(n + int(8 * sigma) + 8)
    k = np.exp(-0.5 * (np.arange(-int(4 * sigma) - 1, int(4 * sigma) + 2) / sigma) ** 2); k /= k.sum()
    v = np.convolve(r, k, "same")[int(4 * sigma) + 4:int(4 * sigma) + 4 + n]
    return v / (v.std() + 1e-9)


class Look:
    SLOPE, PIVOT = 1.05, -0.4          # contrast of the print in log2 exposure; pivot (stops from 18 % grey)

    def __init__(self, n, seed=16):
        self.n, self.seed = n, seed
        rng = np.random.default_rng(seed)
        self.dx = np.clip(smooth_noise(n, seed + 1, 2.5) * 0.55, -1.3, 1.3)       # gate weave, px
        self.dy = np.clip(smooth_noise(n, seed + 2, 2.5) * 0.65, -1.5, 1.5)
        self.rot = smooth_noise(n, seed + 3, 4.0) * 0.025                          # degrees
        self.flick = 1 + np.clip(smooth_noise(n, seed + 4, 1.2) * 0.009, -0.02, 0.02)   # exposure flicker
        self.dust = {f: [(rng.uniform(40, W - 40), rng.uniform(40, H - 40), rng.uniform(0.8, 2.6),
                          rng.choice([-1, -1, -1, 1]), rng.uniform(0.25, 0.7)) for _ in range(rng.poisson(0.55))]
                     for f in range(n)}
        self.hairs = {int(rng.integers(140, 200)): self._hair(rng), int(rng.integers(300, 330)): self._hair(rng)}
        s0 = int(rng.integers(190, 230)); self.scratch = (s0, s0 + int(rng.integers(10, 18)), rng.uniform(300, 1600))
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        d = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 * 0.85 + ((yy - H / 2) / (H / 2)) ** 2 * 0.75)
        self.vig = (1 - 0.22 * np.clip(d - 0.35, 0, None) ** 1.8).astype(np.float32)
        r = 46.0                                                  # the gate's rounded corners
        ex = np.maximum(np.maximum(r - xx, xx - (W - 1 - r)), 0); ey = np.maximum(np.maximum(r - yy, yy - (H - 1 - r)), 0)
        edge = np.minimum.reduce([xx, yy, W - 1 - xx, H - 1 - yy])
        dd = np.where((ex > 0) & (ey > 0), r - np.sqrt(ex ** 2 + ey ** 2), edge)
        self.gate = (0.62 + 0.38 * np.clip(dd / 16.0, 0, 1) ** 0.7).astype(np.float32)

    @staticmethod
    def _hair(rng):
        x0, y0 = rng.uniform(200, W - 200), rng.uniform(150, H - 150)
        L = rng.uniform(40, 110); ang = rng.uniform(0, np.pi) + rng.uniform(-0.03, 0.03) * np.arange(40)
        return np.stack([x0 + np.cumsum(np.cos(ang)) * L / 40, y0 + np.cumsum(np.sin(ang)) * L / 40], 1)

    def tone(self, x, expo=1.0):
        """Display luma -> print: a log-exposure S curve with a long toe (deep blacks) and a soft shoulder."""
        e = np.log2(np.maximum(s2l(x) * expo, 1e-5) / 0.18)
        k, c = self.SLOPE, self.PIVOT
        y = 1 / (1 + np.exp(-k * (e - c)))
        y0, y1 = 1 / (1 + np.exp(-k * (-7.0 - c))), 1 / (1 + np.exp(-k * (2.8 - c)))
        return 0.012 + 0.955 * np.clip((y - y0) / (y1 - y0), 0, 1)

    def grain(self, y, f):
        rng = np.random.default_rng(self.seed * 100003 + f)          # new grain every frame, reproducible
        n1 = cv2.GaussianBlur(rng.standard_normal((H, W)).astype(np.float32), (0, 0), 0.65)
        n2 = cv2.resize(rng.standard_normal((H // 2, W // 2)).astype(np.float32), (W, H), interpolation=cv2.INTER_CUBIC)
        n3 = cv2.resize(rng.standard_normal((H // 4, W // 4)).astype(np.float32), (W, H), interpolation=cv2.INTER_CUBIC)
        n = (n1 * 0.95 + n2 * 0.55 + n3 * 0.28) / 1.05
        return y + n * 0.034 * (0.22 + 1.9 * y * (1 - y)) * (1 - 0.35 * y)   # mostly in the mid-tones

    @staticmethod
    def halation(y):
        hi = np.clip((y - 0.78) / 0.22, 0, 1) ** 2
        return y + 0.07 * (cv2.GaussianBlur(hi, (0, 0), 9) * 0.6 + cv2.GaussianBlur(hi, (0, 0), 28) * 0.4) * (1 - y)

    def imperfections(self, y, f):
        for (x, yy, r, sgn, a) in self.dust.get(f, []):
            m = np.zeros((H, W), np.float32)
            cv2.ellipse(m, (int(x * 8), int(yy * 8)), (int(r * 8 * (0.6 + 0.8 * ((f * 7919) % 100) / 100)), int(r * 8)),
                        0, 0, 360, 1.0, -1, cv2.LINE_AA, 3)
            m = cv2.GaussianBlur(m, (0, 0), 0.6)
            y = y * (1 - m * a) if sgn < 0 else y + (1 - y) * m * a * 0.8
        if f in self.hairs:
            m = np.zeros((H, W), np.float32)
            cv2.polylines(m, [np.round(self.hairs[f] * 8).astype(np.int32)], False, 1.0, 1, cv2.LINE_AA, 3)
            y = y * (1 - 0.55 * cv2.GaussianBlur(m, (0, 0), 0.5))
        s0, s1, x0 = self.scratch
        if s0 <= f < s1:
            x = x0 + 3 * np.sin(f * 0.7) + (f - s0) * 0.4
            prof = np.exp(-0.5 * ((np.arange(W, dtype=np.float32) - x) / 0.7) ** 2) * 0.10
            y = y + (1 - y) * prof[None, :] * (0.6 + 0.4 * np.abs(np.sin(np.arange(H) / 37.0 + f))[:, None])
        return y

    def weave(self, img, f):
        M = cv2.getRotationMatrix2D((W / 2, H / 2), self.rot[f], 1.0); M[0, 2] += self.dx[f]; M[1, 2] += self.dy[f]
        return cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)

    def __call__(self, x, f, expo=1.0, clarity=0.10):
        x = x.astype(np.float32)
        b = cv2.GaussianBlur(x, (0, 0), 24)                       # gentle large-radius tonal separation
        x = np.clip(x + (x - b) * clarity * (0.3 + 0.7 * np.clip(x * 1.6, 0, 1)), 0, 1)
        y = self.halation(self.tone(x, expo * self.flick[f]))
        y = self.weave(y, f) * self.vig
        y = self.grain(np.clip(self.imperfections(y, f), 0, 1), f) * self.gate
        y = np.clip(y, 0, 1)
        return np.stack([y * (0.992 + 0.012 * y), y, y * (1.006 - 0.012 * y)], -1).astype(np.float32)


EXPO = {"BLACK": 1.0, "A": 1.0, "B": 1.3, "D": 1.15, "F": 1.25, "H": 1.2}   # print exposure per shot (paper ~0.85)


# ================================================================== stages
def stage_a(src, sky, work, out):
    """Shot A with the new view; writes shots/A.mkv (luma) and the before/after."""
    os.makedirs(os.path.join(work, "shots"), exist_ok=True)
    Y = [luma(f) for f in read_range(src, 0, 88)]
    tj = os.path.join(work, "a_track.json")
    if not os.path.exists(tj):
        json.dump(track_shot_a(Y), open(tj, "w"))
    G = Geometry(json.load(open(tj)))
    print(f"[A] tracked; right-fin depth factor {G.FR:.3f} (rms {G.FR_rms:.2f} px)", flush=True)
    if not os.path.exists(os.path.join(work, "a_oldB.npy")):
        oldB, cnt = old_plate(Y, G)
        np.save(os.path.join(work, "a_oldB.npy"), oldB); np.save(os.path.join(work, "a_count.npy"), cnt)
    oldB, cnt = np.load(os.path.join(work, "a_oldB.npy")), np.load(os.path.join(work, "a_count.npy"))
    if not os.path.exists(os.path.join(work, "a_prior.npy")):
        prior, _ = fg_prior(Y, G, oldB, cnt)
        np.save(os.path.join(work, "a_prior.npy"), prior)
    prior = np.load(os.path.join(work, "a_prior.npy"))
    print("[A] old plate and foreground matte ready", flush=True)
    lin = new_plate(sky)
    a0, d0 = G.aperture(0)
    plate, lv = match_levels(l2s(lin), oldB, d0 > 3, d0 > 3)
    np.save(os.path.join(work, "a_newplate.npy"), plate)
    json.dump(lv, open(os.path.join(work, "a_levels.json"), "w"))
    w = writer(os.path.join(work, "shots", "A.mkv"))
    checks = {}
    for k in range(len(Y)):
        o, m = composite(k, Y[k], G, oldB, cnt, prior, plate)
        put(w, o)
        if k in (0, 44, 88):
            checks[k] = (Y[k], o, m["alpha"])
    w.stdin.close(); w.wait()
    # before / after (frame 44) and edge crops at three frames
    from PIL import Image
    b4, af, _ = checks[44]
    ba = np.hstack([cv2.resize(b4, (960, 540), interpolation=cv2.INTER_AREA), cv2.resize(af, (960, 540), interpolation=cv2.INTER_AREA)])
    crops = []
    for k in (0, 44, 88):
        s, o, al = checks[k]
        crops.append(np.hstack([cv2.resize(z[540:820, 840:1120], (640, 640), interpolation=cv2.INTER_NEAREST) for z in (s, o)] +
                               [cv2.resize(al[540:820, 840:1120], (640, 640), interpolation=cv2.INTER_NEAREST)]))
    Image.fromarray((ba * 255).astype(np.uint8)).save(os.path.join(out, "skyline_before_after.jpg"), quality=92)
    Image.fromarray((np.vstack(crops) * 255).astype(np.uint8)).save(os.path.join(out, "skyline_edges.jpg"), quality=92)
    print("[A] done", flush=True)


def shot_times(sid, n_src, n_out):
    return [j * (n_src - 1) / (n_out - 1) for j in range(n_out)]


def stage_shots(src, work, only=None):
    os.makedirs(os.path.join(work, "shots"), exist_ok=True)
    for sid, _, a, b, n_out, method in SHOTS:
        if sid in ("BLACK", "A") or (only and sid not in only):
            continue
        path = os.path.join(work, "shots", sid + ".mkv")
        Y = [luma(f) for f in read_range(src, a, b)]
        n = len(Y)
        if sid == "H":
            # ~9.5x slow motion with flow while the pencil draws (257-263, output 0-57); the hand's motion-blurred
            # exit (263-265) is a quick dissolve (57-63) while the cleaned last frame takes over (59-65); the camera
            # keeps drifting along the clean line to the end
            times = [6 * j / H_DRAW if j <= H_DRAW else min(8.0, 6 + 2 * (j - H_DRAW) / H_EXIT) for j in range(n_out)]
            frames = retime(Y, times, dissolve_from=6)
            la, lb = line_fit(Y[-1])
            clean = clean_end(Y[-1], la, lb)
            cy = la * W / 2 + lb
            out = []
            for j, f in enumerate(frames):
                k = ease((j - H_DRAW - 2) / 6.0)
                f = f * (1 - k) + clean * k
                out.append(camera_move(f, j / (n_out - 1), cy))
            frames = out
        else:
            frames = retime(Y, shot_times(sid, n, n_out))
        w = writer(path)
        for f in frames:
            put(w, f)
        w.stdin.close(); w.wait()
        print(f"[{sid}] {n} -> {len(frames)} frames ({method})", flush=True)
        del frames, Y


def stage_master(work, out_dir):
    from PIL import Image
    look = Look(TOTAL)
    mov = os.path.join(out_dir, "opening_v3_master.mov")
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb48le", "-s", f"{W}x{H}",
                          "-r", str(FPS), "-i", "-", "-c:v", "prores_ks", "-profile:v", "3", "-pix_fmt", "yuv422p10le",
                          "-vendor", "apl0", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
                          mov], stdin=subprocess.PIPE)
    idx, sheet, last, edl, t0 = 0, [], None, [], 0
    for sid, purpose, a, b, n_out, method in SHOTS:
        frames = (np.zeros((H, W), np.float32) for _ in range(n_out)) if sid == "BLACK" else \
            stream_gray(os.path.join(work, "shots", sid + ".mkv"))
        k = 0
        for f in frames:
            if sid == "A" and k < FADE_IN:
                f = f * float(ease((k + 1) / (FADE_IN + 1)) ** 1.2)
            x = look(f, idx, EXPO[sid])
            p.stdin.write((x * 65535 + 0.5).astype("<u2").tobytes())
            if sid != "BLACK" and k == n_out // 2:
                sheet.append((sid, x))
            last = x; idx += 1; k += 1
        assert k == n_out, (sid, k, n_out)
        edl.append(dict(id=sid, purpose=purpose, method=method,
                        source=None if a is None else "seedance_15s_opening.mp4",
                        source_frames=None if a is None else [a, b],
                        source_seconds=None if a is None else [round(a / FPS, 4), round((b + 1) / FPS, 4)],
                        speed=None if a is None else round((b - a) / (n_out - 1), 4),
                        out_frames=[t0, t0 + n_out - 1], out_seconds=[round(t0 / FPS, 4), round((t0 + n_out) / FPS, 4)],
                        brief_seconds={"BLACK": [0.0, 0.6], "A": [0.6, 4.3], "B": [4.3, 7.3], "D": [7.3, 10.3],
                                       "F": [10.3, 13.5], "H": [13.5, 16.5]}[sid]))
        t0 += n_out
        print(f"[master] {sid} done ({idx}/{TOTAL})", flush=True)
    p.stdin.close(); p.wait()
    sheet.append(("last", last))
    Image.fromarray((last * 255).astype(np.uint8)).save(os.path.join(out_dir, "opening_v3_last.png"))
    tiles = [cv2.resize(x, (640, 360), interpolation=cv2.INTER_AREA) for _, x in sheet]
    while len(tiles) % 3:
        tiles.append(np.zeros_like(tiles[0]))
    rows = [np.hstack(tiles[i:i + 3]) for i in range(0, len(tiles), 3)]
    Image.fromarray((np.vstack(rows) * 255).astype(np.uint8)).save(os.path.join(out_dir, "contact_v3.jpg"), quality=90)
    json.dump({"fps": FPS, "frames": TOTAL, "seconds": TOTAL / FPS,
               "note": "Cuts sit on the frame nearest the brief's times (0.6/4.3/7.3/10.3 s are 14.4/103.2/175.2/247.2 "
                       "frames at 24 fps); out_seconds are exact. Source frames are 0-based and inclusive.",
               "shots": edl}, open(os.path.join(out_dir, "edl_v3.json"), "w"), indent=1)
    print("[done]", idx, "frames", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="/home/user/rudetectonics_refs/videos/seedance_15s_opening.mp4")
    ap.add_argument("--sky", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", default=None)
    ap.add_argument("--stage", default="all", choices=["all", "a", "shots", "master"])
    ap.add_argument("--only", default="", help="comma-separated shot ids for --stage shots (e.g. H)")
    a = ap.parse_args()
    os.makedirs(a.work, exist_ok=True)
    out = a.out or a.work
    os.makedirs(out, exist_ok=True)
    if a.stage in ("all", "a"):
        stage_a(a.src, a.sky, a.work, out)
    if a.stage in ("all", "shots"):
        stage_shots(a.src, a.work, [x for x in a.only.split(",") if x])
    if a.stage in ("all", "master"):
        stage_master(a.work, out)


if __name__ == "__main__":
    main()
