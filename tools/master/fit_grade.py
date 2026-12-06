"""
Fit the lab's grade: a luminance tone curve (histogram matching, applied as a ratio so hue is kept) followed by a
3x3 colour matrix (least squares), mapping the ungraded three.js entrance view onto the Cycles frame. Only sky,
architecture and ground pixels are used (vegetation and the distant city are different assets in the two renderers).

    python3 fit_grade.py LIVE_UNGRADED.png FINAL_FRAME.png DATA_INDEX.npy OUT_GRADE.json

A global curve and matrix are a grade, not a per-pixel copy: they cannot move geometry, shadows or texture.
"""
import json
import sys

import numpy as np
from PIL import Image

W = np.array([0.2126, 0.7152, 0.0722], np.float32)
live = np.asarray(Image.open(sys.argv[1]).convert("RGB"), np.float32) / 255
ref = np.asarray(Image.open(sys.argv[2]).convert("RGB"), np.float32) / 255
idx = np.rint(np.load(sys.argv[3])[..., 0]).astype(int)
mask = np.isin(idx, [0, 1, 6])
a, b = live[mask], ref[mask]
la, lb = a @ W, b @ W
q = np.linspace(0, 1, 512)
qa = np.maximum.accumulate(np.quantile(la, q) + np.arange(512) * 1e-7)
qb = np.quantile(lb, q)
xs = (np.arange(256) + 0.5) / 256
curve = np.interp(xs, qa, qb)
k = np.exp(-0.5 * (np.arange(-8, 9) / 4.0) ** 2)
curve = np.maximum.accumulate(np.convolve(np.pad(curve, 8, mode="edge"), k / k.sum(), mode="valid"))
a2 = a * (np.interp(la, xs, curve) / np.maximum(la, 1e-3))[:, None]
# b ~= a2 @ M, ridge-regularised towards the identity so the matrix stays a gentle colour balance
lam = 0.05 * len(a2)
M = np.linalg.solve(a2.T @ a2 + lam * np.eye(3), a2.T @ b + lam * np.eye(3))
json.dump({"curve": [round(float(v), 5) for v in curve], "matrix": [[round(float(v), 5) for v in r] for r in M.T]},
          open(sys.argv[4], "w"))
print("[fit_grade]", sys.argv[4], "pixels", int(mask.sum()), "matrix rows", np.round(M.T, 3).tolist())
