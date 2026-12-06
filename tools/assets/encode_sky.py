"""
Encode an equirectangular HDRI as the site's visible sky (Phase 1.3).

Output: app/public/env/sky/sky_8k.jpg and sky_4k.jpg — elevations -10..+90 degrees, Reinhard-encoded
(x / (1 + x)) with a 1/2.2 gamma, 8-bit JPEG (quality 95). The dome shader (app/src/lighting/TimeOfDay.ts,
PHOTO_SKY) decodes it with the inverse and applies the grade in config/environment.ts (SKY).

Source used: Poly Haven "Industrial Sunset (Pure Sky)" 8k HDR, CC0
(https://polyhaven.com/a/industrial_sunset_puresky): Sergej Majboroda (photography), Jarod Guest (sky edits).
Download: https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/8k/industrial_sunset_puresky_8k.hdr

Run with Blender's Python (bpy reads Radiance HDR) plus Pillow:
    python encode_sky.py -- <input.hdr> <output dir> [gain=1.0]
"""
import os
import sys

import bpy  # noqa: F401  (image loading)
import numpy as np
from PIL import Image

args = sys.argv[sys.argv.index('--') + 1:]
src, outdir = args[0], args[1]
K = float(args[2]) if len(args) > 2 else 1.0
im = bpy.data.images.load(src)
w, h = im.size
px = np.empty(w * h * 4, dtype=np.float32)
im.pixels.foreach_get(px)
px = px.reshape(h, w, 4)[::-1, :, :3]  # top row first
band = px[0:int(round(100 / 180 * h))] * K  # +90 .. -10 degrees
enc = np.power(band / (1.0 + band), 1 / 2.2)
img = Image.fromarray((np.clip(enc, 0, 1) * 255 + 0.5).astype(np.uint8))
for W in (8192, 4096):
    H = int(W * 100 / 360 / 32) * 32
    img.resize((W, H), Image.LANCZOS).save(os.path.join(outdir, f'sky_{W // 1024}k.jpg'), quality=95, optimize=True, progressive=True)
print('done', w, h)
