"""
A graphite study (tools/museum/sketch.py output) packed for the web:
  sketch.jpg   the full drawing on paper                                      <= --max px on its long side
  sketch_wall.jpg  the same at 1536 px, for the wall
  layers.png   red = line coverage, green = tone (hatching) coverage; the ink colour is a constant in the
               shader                                                          same size as sketch.jpg
  photo.jpg    the photograph the drawing is registered to                    <= --photo-max px

The drawing is vector strokes rendered at 2x the source, so it holds up at 3072 px; the photograph is a
2x upsample of a ~1600 px original, so it stays at 2048 px (no detail is lost, and the shader's blurred
photo wash, a fixed mip level, keeps its look). Both cover exactly the same frame, so they stay registered
in texture (uv) space whatever their pixel sizes.

    python3 pack_study.py STUDY_DIR OUT_DIR [--max 3072] [--photo-max 2048]
"""
import os
import sys

import numpy as np
from PIL import Image

src, dst = sys.argv[1], sys.argv[2]


def arg(name, default):
    return int(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else default


MAX = arg("--max", 3072)
PHOTO_MAX = arg("--photo-max", 2048)
os.makedirs(dst, exist_ok=True)


def fit(im, m):
    s = min(1.0, m / max(im.size))
    return im if s >= 1 else im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)


sk = fit(Image.open(os.path.join(src, "sketch.png")).convert("RGB"), MAX)
sk.save(os.path.join(dst, "sketch.jpg"), quality=90, optimize=True, progressive=True)
# the drawing as it hangs on the wall (the site loads the full study only when the project is opened)
ws = 1536 / max(sk.size)
sk.resize((round(sk.width * ws), round(sk.height * ws)), Image.LANCZOS).save(os.path.join(dst, "sketch_wall.jpg"), quality=90, optimize=True, progressive=True)
ps = min(1.0, PHOTO_MAX / max(sk.size))          # the drawing's frame, scaled: same aspect, same uv
ph = Image.open(os.path.join(src, "photo.jpg")).convert("RGB").resize(
    (round(sk.width * ps), round(sk.height * ps)), Image.LANCZOS)
ph.save(os.path.join(dst, "photo.jpg"), quality=88, optimize=True, progressive=True)
la = np.asarray(Image.open(os.path.join(src, "lines.png")).convert("RGBA").resize(sk.size, Image.LANCZOS))[..., 3]
ta = np.asarray(Image.open(os.path.join(src, "tone.png")).convert("RGBA").resize(sk.size, Image.LANCZOS))[..., 3]
rgb = np.stack([la, ta, np.zeros_like(la)], -1).astype(np.uint8)
Image.fromarray(rgb, "RGB").save(os.path.join(dst, "layers.png"), optimize=True)
print(os.path.basename(src.rstrip("/")), sk.size, ph.size,
      {f: os.path.getsize(os.path.join(dst, f)) // 1024 for f in sorted(os.listdir(dst))})
