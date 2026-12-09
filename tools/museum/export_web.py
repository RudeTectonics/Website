"""
Museum renders -> site/public/museum/ : each view as JPEG (full and half size) and its depth sampled on the mesh grid
(16-bit depth packed into the red and green bytes of an 8-bit PNG, exact in any browser), plus museum.json.

    python3 export_web.py RENDER_DIR SITE_PUBLIC_MUSEUM [--grid 256 144]
"""
import json
import os
import sys

import cv2
import numpy as np
from PIL import Image

src, dst = sys.argv[1], sys.argv[2]
GX, GY = (int(sys.argv[sys.argv.index("--grid") + 1]), int(sys.argv[sys.argv.index("--grid") + 2])) if "--grid" in sys.argv else (256, 144)
os.makedirs(dst, exist_ok=True)
meta = json.load(open(os.path.join(src, "museum.json")))
meta["grid"] = [GX, GY]
meta["plates"] = {}
for name in meta["cameras"]:
    b, d = os.path.join(src, name + ".png"), os.path.join(src, name + "_depth.png")
    if not (os.path.exists(b) and os.path.exists(d)):
        continue
    im = Image.open(b).convert("RGB")
    W, H = im.size
    im.save(os.path.join(dst, name + ".jpg"), quality=86, optimize=True, progressive=True)
    im.resize((W // 2, H // 2), Image.LANCZOS).save(os.path.join(dst, name + "_s.jpg"), quality=84, optimize=True, progressive=True)
    z = cv2.imread(d, cv2.IMREAD_UNCHANGED).astype(np.float64)   # PIL truncates 16-bit RGB PNGs
    if z.ndim == 3:
        z = z[..., 0]
    if z.max() <= 255:           # an 8-bit file would make a useless mesh: refuse it
        raise SystemExit(f"{d}: depth is not 16-bit")
    zh, zw = z.shape
    xs = np.round(np.arange(GX + 1) / GX * (zw - 1)).astype(int)
    ys = np.round(np.arange(GY + 1) / GY * (zh - 1)).astype(int)
    g = z[np.ix_(ys, xs)].astype(np.uint16)
    rg = np.zeros((GY + 1, GX + 1, 3), np.uint8)
    rg[..., 0], rg[..., 1] = g >> 8, g & 255
    Image.fromarray(rg, "RGB").save(os.path.join(dst, name + "_d.png"), optimize=True)
    meta["plates"][name] = {"image": name + ".jpg", "image_small": name + "_s.jpg", "depth": name + "_d.png", "w": W, "h": H}
    zm = g[g > 0] / 65535 * meta["depth_range"]
    print(name, W, H, "depth m: %.2f .. %.2f" % (zm.min(), zm.max()))
json.dump(meta, open(os.path.join(dst, "museum.json"), "w"), separators=(",", ":"))
print("plates:", list(meta["plates"]))
