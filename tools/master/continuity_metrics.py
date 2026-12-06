"""
Continuity metrics between two frames of the same camera (python3 + numpy + scipy + PIL).

    python3 continuity_metrics.py REF.png TEST.png [--index DATA_INDEX.npy] [--json OUT.json] [--label NAME]

Reports
  mad            mean absolute difference, 0-255 scale, whole frame (and per class with --index)
  edge_corr      correlation of Sobel edge magnitude (geometry and silhouettes; insensitive to global tone)
  shift_px       the integer image shift (search +-8 px) that maximises edge correlation: 0,0 means no jump
"""
import json
import sys

import numpy as np
from PIL import Image
from scipy import ndimage

CLASSES = {0: "sky", 1: "architecture", 2: "vegetation", 3: "city", 4: "water", 5: "glass", 6: "ground"}


def lum(p):
    a = np.asarray(Image.open(p).convert("RGB"), np.float32)
    return a, a @ np.array([0.2126, 0.7152, 0.0722], np.float32)


def edges(l):
    l = ndimage.gaussian_filter(l, 1.0)
    return np.hypot(ndimage.sobel(l, 0), ndimage.sobel(l, 1))


def corr(a, b):
    a = a - a.mean()
    b = b - b.mean()
    return float((a * b).sum() / np.sqrt((a * a).sum() * (b * b).sum() + 1e-9))


def main(argv):
    ref, test = argv[0], argv[1]
    opt = dict(zip(argv[2::2], argv[3::2]))
    A, la = lum(ref)
    B, lb = lum(test)
    assert A.shape == B.shape, (A.shape, B.shape)
    ea, eb = edges(la), edges(lb)
    m = 8
    best = (-2, 0, 0)
    for dy in range(-m, m + 1):
        for dx in range(-m, m + 1):
            c = corr(ea[m:-m, m:-m], np.roll(eb, (dy, dx), (0, 1))[m:-m, m:-m])
            if c > best[0]:
                best = (c, dy, dx)
    out = {
        "label": opt.get("--label", test),
        "mad": round(float(np.abs(A - B).mean()), 2),
        "edge_corr": round(corr(ea, eb), 4),
        "shift_px": [best[2], best[1]],
        "edge_corr_at_best_shift": round(best[0], 4),
    }
    if "--index" in opt:
        idx = np.rint(np.load(opt["--index"])[..., 0]).astype(int)
        out["mad_by_class"] = {CLASSES[k]: round(float(np.abs(A - B)[idx == k].mean()), 2) for k in CLASSES if (idx == k).any()}
        out["edge_corr_by_class"] = {}
        for k in CLASSES:
            sel = ndimage.binary_dilation(idx == k, iterations=2)
            if sel.sum() > 500:
                out["edge_corr_by_class"][CLASSES[k]] = round(corr(ea[sel], eb[sel]), 4)
    print(json.dumps(out))
    if "--json" in opt:
        json.dump(out, open(opt["--json"], "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1:])
