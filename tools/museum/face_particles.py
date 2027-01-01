"""The installation's face (2 January 2027): the owner's painting "Ink Rain, Facing" (work_20) as a cloud of particles.

    python3 tools/museum/face_particles.py [--n 30000] [--out site/public/museum/installation/face.bin]

The painted face (greys) is separated from its pink and blue ground by saturation; each particle is a pixel chosen with
a probability that follows the paint's light (skin glows, the dark of the eyes, brows and lips stays empty and reads as
the features). Depth is a low relief from the painting's value plus the curvature of a head, so the face turns in space
as the visitor moves. Each particle carries a dissolve weight: 0 on the face's coherent half, rising across the middle to
1 at the far edge of the other half, where the site lets the particles drift away into the installation.

Output: little-endian float32 records (x, y, z, brightness, dissolve, seed), metres, the face about 3.4 m tall,
centred on its own middle, looking along +z.
"""
import argparse
import struct
import numpy as np
from PIL import Image, ImageFilter

ap = argparse.ArgumentParser()
ap.add_argument("--src", default="site/public/museum/art/owner/work_20.jpg")
ap.add_argument("--n", type=int, default=30000)
ap.add_argument("--out", default="site/public/museum/installation/face.bin")
ap.add_argument("--height", type=float, default=3.4)
ap.add_argument("--preview", default=None)
a = ap.parse_args()

im = Image.open(a.src).convert("RGB")
im.thumbnail((900, 1200))
rgb = np.asarray(im).astype(np.float32) / 255.0
H, W, _ = rgb.shape
mx, mn = rgb.max(2), rgb.min(2)
sat = (mx - mn) / np.maximum(mx, 1e-3)
lum = rgb @ np.array([0.299, 0.587, 0.114], np.float32)
# the face: low saturation (the painted greys), in the middle of the canvas, not the darkest hair mass at the edges
yy, xx = np.mgrid[0:H, 0:W]
cx, cy = 0.52 * W, 0.52 * H
ell = ((xx - cx) / (0.36 * W)) ** 2 + ((yy - cy) / (0.42 * H)) ** 2
mask = (sat < 0.22) & (ell < 1.0)
soft = np.asarray(Image.fromarray((mask * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(6))).astype(np.float32) / 255.0
# probability: the light of the paint, lifted a little so mid-greys still carry particles
p = soft * np.clip(lum - 0.12, 0, 1) ** 1.35
p /= p.sum()
rng = np.random.default_rng(20270102)
idx = rng.choice(H * W, size=a.n, replace=True, p=p.ravel())
py, px = np.divmod(idx, W)
jx, jy = rng.random(a.n), rng.random(a.n)
X = (px + jx - cx) / H * a.height                    # metres, the face's middle at 0
Y = (cy - (py + jy)) / H * a.height
# depth: a head's curvature and a low relief from the paint's value (blurred)
relief = np.asarray(Image.fromarray((lum * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(5))).astype(np.float32) / 255.0
rx, ry = 0.36 * W / H * a.height, 0.42 * a.height
curv = np.sqrt(np.clip(1 - (X / (rx * 1.15)) ** 2 - (Y / (ry * 1.1)) ** 2, 0, 1))
Z = 0.55 * curv + 0.12 * relief[py, px] + rng.normal(0, 0.006, a.n)
B = np.clip(lum[py, px] * 1.15, 0.05, 1.0)
# the dissolve: the face's right half (the viewer's left, x < 0) comes apart, from the middle outward
D = np.clip((0.08 - X / (rx * 0.95)) / 1.0, 0, 1) ** 1.3
S = rng.random(a.n)
rec = np.stack([X, Y, Z, B, D, S], 1).astype("<f4")
open(a.out, "wb").write(rec.tobytes())
print(f"{a.n} particles, {len(rec.tobytes()) / 1024:.0f} KB -> {a.out}; x {X.min():.2f}..{X.max():.2f} y {Y.min():.2f}..{Y.max():.2f}; dissolving {np.mean(D > 0.2):.0%}")
if a.preview:
    C = np.zeros((900, 700), np.float32)
    u = ((X - X.min()) / (X.max() - X.min()) * 690).astype(int); v = ((Y.max() - Y) / (Y.max() - Y.min()) * 890).astype(int)
    np.add.at(C, (v, u), B * (1 - 0.7 * D))
    Image.fromarray((np.clip(C * 0.9, 0, 1) * 255).astype(np.uint8)).save(a.preview)
