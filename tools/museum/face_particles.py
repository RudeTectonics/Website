"""The installation's face (2 January 2027): the owner's painting "Ink Rain, Facing" (work_20) as a cloud of particles.

    python3 tools/museum/face_particles.py [--n 30000] [--out site/public/museum/installation/face.bin]

The painted face (greys) is separated from its pink and blue ground by saturation; each particle is a pixel chosen with
a probability that follows the paint's light (skin glows, the dark of the eyes, brows and lips stays empty and reads as
the features). Depth is a low relief from the painting's value plus the curvature of a head, so the face turns in space
as the visitor moves. Each particle carries a dissolve weight: 0 on the face's coherent half, rising across the middle to
1 at the far edge of the other half, where the site lets the particles drift away into the installation.

Output: little-endian float32 records (x, y, z, brightness, dissolve, seed, kind), metres, the face about 3.4 m tall,
centred on its own middle, looking along +z. kind: 0 the face, 1 a drip running down from it, 2 a particle bled out
beyond its edge (3 January 2027: "the face needs to blend and drip and bleed into the whole composition, it should not
have a border"). The eyes' positions are printed (for the glowing blue eyes in synaptic.ts).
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
# the face: low saturation (the painted greys); no hard edge: beyond an inner ellipse the weight falls away gradually
# and unevenly (noise), and the coloured ground keeps a little weight, so the face thins into its surroundings
yy, xx = np.mgrid[0:H, 0:W]
cx, cy = 0.52 * W, 0.52 * H
ell = ((xx - cx) / (0.36 * W)) ** 2 + ((yy - cy) / (0.42 * H)) ** 2
rng = np.random.default_rng(20270103)
noise = np.asarray(Image.fromarray((rng.random((H // 8 + 1, W // 8 + 1)) * 255).astype(np.uint8)).resize((W, H), Image.BICUBIC)).astype(np.float32) / 255.0
fall = np.exp(-np.maximum(0.0, ell - 0.55 - 0.35 * noise) * 2.6)
grey = np.where(sat < 0.22, 1.0, 0.12)
p = fall * grey * np.clip(lum - 0.1, 0, 1) ** 1.35
p /= p.sum()
NF = int(a.n * 0.76)
idx = rng.choice(H * W, size=NF, replace=True, p=p.ravel())
py, px = np.divmod(idx, W)
jx, jy = rng.random(NF), rng.random(NF)
X = (px + jx - cx) / H * a.height
Y = (cy - (py + jy)) / H * a.height
relief = np.asarray(Image.fromarray((lum * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(5))).astype(np.float32) / 255.0
rx, ry = 0.36 * W / H * a.height, 0.42 * a.height
def depth(x, y, rel):
    curv = np.sqrt(np.clip(1 - (x / (rx * 1.15)) ** 2 - (y / (ry * 1.1)) ** 2, 0, 1))
    return 0.55 * curv + 0.12 * rel
Z = depth(X, Y, relief[py, px]) + rng.normal(0, 0.006, NF)
B = np.clip(lum[py, px] * 1.15, 0.05, 1.0)
D = np.clip((0.08 - X / (rx * 0.95)) / 1.0, 0, 1) ** 1.3
K = np.zeros(NF)
# drips: streams running down from the lower face and the jaw (as the ink runs in the painting), thinning as they fall
ND = int(a.n * 0.16)
low = (Y < -0.15) & (B > 0.25)
starts = rng.choice(np.nonzero(low)[0], size=max(1, ND // 60), replace=True)
dX, dY, dZ, dB, dD = [], [], [], [], []
for s0 in starts:
    L = rng.uniform(0.5, 2.8)
    n = 60
    t = np.sort(rng.exponential(0.35, n)) / 1.2
    t = np.clip(t, 0, 1)
    dX.append(X[s0] + rng.normal(0, 0.004, n) + 0.01 * np.sin(t * 9 + s0))
    dY.append(Y[s0] - t * L)
    dZ.append(Z[s0] - t * 0.05)
    dB.append(B[s0] * (1 - 0.7 * t))
    dD.append(t)
dX, dY, dZ, dB, dD = (np.concatenate(v) for v in (dX, dY, dZ, dB, dD))
# bleed: particles let out past the edge all round, a little further where the face is dissolving
NB = a.n - NF - len(dX)
ang = rng.uniform(0, 2 * np.pi, NB)
rr = 1.0 + rng.exponential(0.22, NB)
bX = np.cos(ang) * rx * rr * (1 + 0.35 * (np.cos(ang) < 0))
bY = np.sin(ang) * ry * rr
bZ = rng.normal(0.05, 0.08, NB)
bB = rng.uniform(0.06, 0.35, NB)
bD = np.clip(rr - 1.0, 0, 1)
X = np.concatenate([X, dX, bX]); Y = np.concatenate([Y, dY, bY]); Z = np.concatenate([Z, dZ, bZ])
B = np.concatenate([B, dB, bB]); D = np.concatenate([D, dD, bD])
K = np.concatenate([K, np.ones(len(dX)), np.full(NB, 2.0)])
S = rng.random(len(X))
rec = np.stack([X, Y, Z, B, D, S, K], 1).astype("<f4")
open(a.out, "wb").write(rec.tobytes())
print(f"{len(X)} particles ({NF} face, {len(dX)} in drips, {NB} bled), {len(rec.tobytes()) / 1024:.0f} KB -> {a.out}")
# the eyes: the darkest compact place near where the painting's eyes are
for name, (gx, gy) in (("eye_l", (0.375, 0.365)), ("eye_r", (0.66, 0.39))):
    x0, x1, y0, y1 = int((gx - 0.07) * W), int((gx + 0.07) * W), int((gy - 0.05) * H), int((gy + 0.05) * H)
    win = lum[y0:y1, x0:x1]
    thr = np.quantile(win, 0.04)
    ys, xs = np.nonzero(win <= thr)
    ex, ey = x0 + xs.mean(), y0 + ys.mean()
    Xe, Ye = (ex - cx) / H * a.height, (cy - ey) / H * a.height
    Ze = float(depth(np.array([Xe]), np.array([Ye]), np.array([relief[int(ey), int(ex)]]))[0])
    print(f"{name}: x {Xe:.3f} y {Ye:.3f} z {Ze + 0.03:.3f}")
if a.preview:
    C = np.zeros((900, 700), np.float32)
    u = np.clip(((X + 1.5) / 3.0 * 690).astype(int), 0, 699); v = np.clip(((2.0 - Y) / 5.2 * 890).astype(int), 0, 899)
    np.add.at(C, (v, u), B * (1 - 0.5 * D))
    Image.fromarray((np.clip(C * 0.9, 0, 1) * 255).astype(np.uint8)).save(a.preview)
