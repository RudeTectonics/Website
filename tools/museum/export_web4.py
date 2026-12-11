"""
Museum (fourth design) renders -> site/public/museum/: each station face as JPEG (full and half size) and its depth
sampled on the mesh grid (16-bit depth packed into the red and green bytes of an 8-bit PNG, exact in any browser),
plus museum.json with the faces filled in.

    python3 export_web4.py RENDER_DIR SITE_PUBLIC_MUSEUM [--grid 128] [--quality 86]

Faces are written as st/NAME_FACE.jpg, st/NAME_FACE_s.jpg, st/NAME_FACE_d.png.
"""
import json
import os
import sys

import cv2
import numpy as np
from PIL import Image

src, dst = sys.argv[1], sys.argv[2]
opt = lambda k, d: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d
G = int(opt("--grid", 128))
Q = int(opt("--quality", 86))
os.makedirs(os.path.join(dst, "st"), exist_ok=True)
meta = json.load(open(os.path.join(src, "museum.json")))
meta["grid"] = [G, G]
old = {}
if os.path.exists(os.path.join(dst, "museum.json")):        # keep faces exported earlier (a partial re-render)
    try:
        prev = json.load(open(os.path.join(dst, "museum.json")))
        old = prev.get("stations", {}) if prev.get("version") == 4 else {}
    except Exception:
        old = {}
n = 0
for name, s in meta["stations"].items():
    for fn, f in s["faces"].items():
        tag = f"{name}_{fn}"
        b, d = os.path.join(src, tag + ".png"), os.path.join(src, tag + "_depth.png")
        if not (os.path.exists(b) and os.path.exists(d)):
            keep = old.get(name, {}).get("faces", {}).get(fn, {})
            if keep.get("image"):
                f.update({k: keep[k] for k in ("image", "image_small", "depth", "w", "h")})
            continue
        im = Image.open(b).convert("RGB")
        W, H = im.size
        im.save(os.path.join(dst, "st", tag + ".jpg"), quality=Q, optimize=True, progressive=True)
        im.resize((W // 2, H // 2), Image.LANCZOS).save(os.path.join(dst, "st", tag + "_s.jpg"), quality=Q - 2, optimize=True, progressive=True)
        z = cv2.imread(d, cv2.IMREAD_UNCHANGED).astype(np.float64)    # PIL truncates 16-bit RGB PNGs
        if z.ndim == 3:
            z = z[..., 0]
        if z.max() <= 255:
            raise SystemExit(f"{d}: depth is not 16-bit")
        zh, zw = z.shape
        # grid points from edge to edge of the face (the site builds the mesh the same way): sample the nearest pixel,
        # taking the minimum of a 3x3 neighbourhood so thin near objects are not lost between grid points
        zf = z.copy()
        zf[zf == 0] = 65535 * 4                                    # sky: never the minimum
        zmin = cv2.erode(zf.astype(np.float32), np.ones((3, 3), np.uint8)).astype(np.float64)
        xs = np.clip(np.round(np.arange(G + 1) / G * zw - 0.5), 0, zw - 1).astype(int)
        ys = np.clip(np.round(np.arange(G + 1) / G * zh - 0.5), 0, zh - 1).astype(int)
        g = zmin[np.ix_(ys, xs)]
        g[g >= 65535 * 4] = 0
        g = np.clip(g, 0, 65535).astype(np.uint16)
        rg = np.zeros((G + 1, G + 1, 3), np.uint8)
        rg[..., 0], rg[..., 1] = g >> 8, g & 255
        Image.fromarray(rg, "RGB").save(os.path.join(dst, "st", tag + "_d.png"), optimize=True)
        f.update({"image": f"st/{tag}.jpg", "image_small": f"st/{tag}_s.jpg", "depth": f"st/{tag}_d.png", "w": W, "h": H})
        n += 1
json.dump(meta, open(os.path.join(dst, "museum.json"), "w"), separators=(",", ":"))
done = {k: sum(1 for f in s["faces"].values() if f.get("image")) for k, s in meta["stations"].items()}
print("faces exported:", n, done)
