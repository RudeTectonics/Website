"""
Find the long graphite line in the last frame of the opening film and write where it lies to film.json, so the website's
live line continues exactly from it (site/src/museum/main.ts reads film.json).

    python3 measure_line.py FILM.mp4 [--json site/public/film2/film.json] [--frame last.png]

The line is the longest near-horizontal dark straight edge in the frame (probabilistic Hough on a contrast-normalised
image, then a least-squares fit along its whole length). The result is in fractions of the frame: y at the left and
right edges (0 = top), so it holds at any resolution.
"""
import json
import os
import subprocess
import sys
import tempfile

import cv2
import numpy as np

args = sys.argv[1:]
film = args[0]
out = args[args.index("--json") + 1] if "--json" in args else os.path.join(os.path.dirname(film), "film.json")
frame = args[args.index("--frame") + 1] if "--frame" in args else None
if frame is None:
    frame = os.path.join(tempfile.mkdtemp(), "last.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-sseof", "-0.08", "-i", film, "-frames:v", "1", frame], check=True)
g = cv2.imread(frame, cv2.IMREAD_GRAYSCALE)
H, W = g.shape
clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(g)
edges = cv2.Canny(cv2.GaussianBlur(clahe, (5, 5), 0), 30, 90)
segs = cv2.HoughLinesP(edges, 1, np.pi / 720, threshold=int(W * 0.12), minLineLength=int(W * 0.25), maxLineGap=int(W * 0.03))
if segs is None:
    sys.exit("no long line found in the last frame: give the line's position by hand in film.json")
best, score = None, 0
for x0, y0, x1, y1 in np.asarray(segs).reshape(-1, 4):
    ang = abs(np.degrees(np.arctan2(y1 - y0, x1 - x0)))
    ang = min(ang, 180 - ang)
    if ang > 12:
        continue
    if min(y0, y1) < 0.05 * H or max(y0, y1) > 0.95 * H:   # the film gate's darkened edge is not the drawn line
        continue
    L = np.hypot(x1 - x0, y1 - y0)
    if L > score:
        best, score = (x0, y0, x1, y1), L
if best is None:
    sys.exit("no near-horizontal line found: give the line's position by hand in film.json")
# refine: along the line, the darkest row within +-6 px at each column, then a robust straight fit
x0, y0, x1, y1 = best
k = (y1 - y0) / max(1, x1 - x0)
xs, ys = [], []
for x in range(0, W, 4):
    yc = y0 + k * (x - x0)
    lo, hi = int(max(0, yc - 40)), int(min(H, yc + 41))
    col = g[lo:hi, x].astype(float) if hi > lo else None
    if col is None or len(col) < 5:
        continue
    wgt = np.clip(np.percentile(col, 75) - col, 0, None) ** 2   # graphite darker than the paper around it
    if wgt.sum() < 1e-3:
        continue
    xs.append(x); ys.append(lo + float((wgt * np.arange(len(col))).sum() / wgt.sum()))   # the band's centre of darkness
xs, ys = np.array(xs), np.array(ys, float)
for _ in range(3):
    a, b = np.polyfit(xs, ys, 1)
    r = np.abs(ys - (a * xs + b))
    keep = r < max(2.0, np.percentile(r, 80))
    xs, ys = xs[keep], ys[keep]
a, b = np.polyfit(xs, ys, 1)
left, right = b / H, (a * (W - 1) + b) / H
cfg = json.load(open(out)) if os.path.exists(out) else {}
cfg["line"] = {"left": round(float(left), 4), "right": round(float(right), 4), "measured_from": os.path.basename(film), "frame": [W, H]}
json.dump(cfg, open(out, "w"), indent=1)
print(f"line: y = {left:.4f} at the left edge, {right:.4f} at the right edge ({len(xs)} samples) -> {out}")
