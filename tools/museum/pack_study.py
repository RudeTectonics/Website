"""
A graphite study (tools/museum/sketch.py output) packed for the web, at most 2048 px on its long side:
  sketch.jpg   the full drawing on paper
  layers.png   red = line coverage, green = tone (hatching) coverage; the ink colour is a constant in the shader
  photo.jpg    the photograph the drawing is registered to

    python3 pack_study.py STUDY_DIR OUT_DIR [--max 2048]
"""
import os
import sys

import numpy as np
from PIL import Image

src, dst = sys.argv[1], sys.argv[2]
MAX = int(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else 2048
os.makedirs(dst, exist_ok=True)


def fit(im):
    s = min(1.0, MAX / max(im.size))
    return im if s >= 1 else im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)


sk = fit(Image.open(os.path.join(src, "sketch.png")).convert("RGB"))
sk.save(os.path.join(dst, "sketch.jpg"), quality=88, optimize=True, progressive=True)
ph = Image.open(os.path.join(src, "photo.jpg")).convert("RGB").resize(sk.size, Image.LANCZOS)
ph.save(os.path.join(dst, "photo.jpg"), quality=88, optimize=True, progressive=True)
la = np.asarray(fit(Image.open(os.path.join(src, "lines.png")).convert("RGBA")).resize(sk.size, Image.LANCZOS))[..., 3]
ta = np.asarray(fit(Image.open(os.path.join(src, "tone.png")).convert("RGBA")).resize(sk.size, Image.LANCZOS))[..., 3]
rgb = np.stack([la, ta, np.zeros_like(la)], -1).astype(np.uint8)
Image.fromarray(rgb, "RGB").save(os.path.join(dst, "layers.png"), optimize=True)
print(os.path.basename(src.rstrip("/")), sk.size, {f: os.path.getsize(os.path.join(dst, f)) // 1024 for f in os.listdir(dst)})
