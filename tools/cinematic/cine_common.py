"""
PARALLAX opening film — shared constants and small helpers (no bpy import at module level).

Every script in tools/cinematic imports this module. It defines

- where intermediates live (PX_CINE_TMP, default /tmp/parallax_cine — never inside the repository),
- the film timeline (24 fps, 384 frames, shots A, B1, B2, B3, C, H),
- the paper sheet frames used by the drawing shots (millimetres on the sheet),
- camera C (the tower view shared by the perspective sketch and every stage of sequence C),
- image helpers (sRGB conversion, gaussian blur in numpy, 16-bit PNG IO).
"""
from __future__ import annotations

import json
import math
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
TMP = os.environ.get("PX_CINE_TMP", "/tmp/parallax_cine")
HDRI = os.environ.get("PX_HDRI", os.path.join(TMP, "hdri", "industrial_sunset_8k.hdr"))
GLB_DIR = os.path.join(TMP, "glb")  # decoded (meshopt-free) copies of the tower GLBs, see decode_glb.mjs
TEX_DIR = os.path.join(TMP, "tex")  # downloaded CC0 textures (fetch_textures.py)
OUT_MEDIA = os.path.join(REPO, "app", "public", "media", "intro")
SHOTS_DIR = os.path.join(REPO, "documentation", "screenshots", "phase-1-3")

FPS = 24
DURATION = 16.0
NFRAMES = 384
W, H = 1920, 1080

# Shot table: id, first frame, frame count, description. Frames are absolute film frames.
SHOTS = [
    ("A", 0, 96, "The First Line: darkness; a warm desk lamp reveals a macro graphite point drawing the first grid lines on tracing paper"),
    ("B1", 96, 48, "Overhead: the floor plan of the tower drawn on tracing paper (core walls), accelerated"),
    ("B2", 144, 48, "Extreme close-up: wall lines crossing at a core corner with architectural overshoots"),
    ("B3", 192, 48, "Oblique: the perspective sketch of the twisting tower, generated from the model, receives its last floor lines"),
    ("C", 240, 120, "Drawings become reality: sketch, clean linework, clay massing, material study, dusk render, all aligned to camera C"),
    ("H", 360, 24, "Handoff: the image defocuses and darkens to a uniform warm-graphite field (#0e0d0c)"),
]
SHOT = {s[0]: dict(id=s[0], f0=s[1], n=s[2], desc=s[3]) for s in SHOTS}
HANDOFF_SRGB = (14, 13, 12)  # #0e0d0c

# Lamp: one warm key from the upper-left of the sheet for every paper shot (sheet frame: x right, y away, z up, mm)
LAMP_DIR_AZ = math.radians(125.0)  # direction from the paper towards the lamp, measured from +x
LAMP_ELEV = math.radians(17.0)


def p(*parts: str) -> str:
    path = os.path.join(TMP, *parts)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return path


def save_json(path: str, obj) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(obj, f, indent=1)


def load_json(path: str):
    with open(path) as f:
        return json.load(f)


# ----------------------------------------------------------------------------- camera C (tower view)
# Blender world frame for the tower scene: metres, Z up, T08 at the origin, its entrance façade facing -Y.
# Camera C stands across the water, south-south-west of the tower, level (two-point perspective) with a
# vertical lens shift, as an architect would set up a perspective.
CAM_C = dict(
    location=(-80.0, -415.0, 20.0),
    target_xy=(-8.0, 0.0),  # aim point on the ground plan (yaw only; pitch is 0)
    lens=33.0,
    sensor=36.0,
    shift_x=-0.09,
    shift_y=0.17,
)
OVERSCAN = 1.2  # stage stills are rendered 1.2x wider than the film frame so sequence C can push in/out
STAGE_W, STAGE_H = int(W * OVERSCAN), int(H * OVERSCAN)  # 2304 x 1296

# Sketch sheet: camera C's overscan frame maps onto this rectangle of tracing paper (mm, origin bottom-left)
SKETCH_MM = (192.0, 108.0)


# ----------------------------------------------------------------------------- image helpers


def srgb_to_lin(c):
    c = np.asarray(c, dtype=np.float32)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def lin_to_srgb(c):
    c = np.clip(np.asarray(c, dtype=np.float32), 0, None)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)


def gauss_kernel(sigma: float):
    r = max(1, int(math.ceil(sigma * 3)))
    x = np.arange(-r, r + 1, dtype=np.float32)
    k = np.exp(-0.5 * (x / max(sigma, 1e-6)) ** 2)
    return k / k.sum()


def blur(img, sigma: float):
    """Separable gaussian blur of an HxW or HxWxC float array (edge-clamped)."""
    if sigma <= 0.05:
        return img
    if sigma > 12:  # cheaper: downsample, blur, upsample
        f = int(sigma // 6)
        small = downsample(img, f)
        small = blur(small, sigma / f)
        return upsample_to(small, img.shape[0], img.shape[1])
    k = gauss_kernel(sigma)
    r = len(k) // 2
    out = img.astype(np.float32)
    for axis in (0, 1):
        pad = [(0, 0)] * out.ndim
        pad[axis] = (r, r)
        padded = np.pad(out, pad, mode="edge")
        acc = np.zeros_like(out)
        n = out.shape[axis]
        for i, w in enumerate(k):
            sl = [slice(None)] * out.ndim
            sl[axis] = slice(i, i + n)
            acc += w * padded[tuple(sl)]
        out = acc
    return out


def downsample(img, f: int):
    h, w = img.shape[:2]
    h2, w2 = h // f, w // f
    a = img[: h2 * f, : w2 * f]
    return a.reshape(h2, f, w2, f, *a.shape[2:]).mean(axis=(1, 3))


def upsample_to(img, h: int, w: int):
    """Bilinear resize (numpy) to h x w."""
    sh, sw = img.shape[:2]
    ys = (np.arange(h) + 0.5) * sh / h - 0.5
    xs = (np.arange(w) + 0.5) * sw / w - 0.5
    return sample_bilinear(img, xs[None, :].repeat(h, 0), ys[:, None].repeat(w, 1))


def sample_bilinear(img, x, y):
    """Sample img (HxW[xC]) at float pixel coordinates x, y (arrays of equal shape); edge clamped."""
    h, w = img.shape[:2]
    x = np.clip(x, 0, w - 1.001)
    y = np.clip(y, 0, h - 1.001)
    x0 = np.floor(x).astype(np.int32)
    y0 = np.floor(y).astype(np.int32)
    fx = (x - x0).astype(np.float32)
    fy = (y - y0).astype(np.float32)
    if img.ndim == 3:
        fx = fx[..., None]
        fy = fy[..., None]
    a = img[y0, x0]
    b = img[y0, x0 + 1]
    c = img[y0 + 1, x0]
    d = img[y0 + 1, x0 + 1]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def read_png(path: str):
    """Read an 8/16-bit PNG into float32 [0,1] RGB (display-referred)."""
    from PIL import Image

    im = Image.open(path)
    if im.mode in ("I;16", "I;16B", "I"):
        a = np.asarray(im, dtype=np.float32) / 65535.0
        return np.repeat(a[..., None], 3, axis=2)
    arr = np.asarray(im)
    if arr.dtype == np.uint16:
        return arr[..., :3].astype(np.float32) / 65535.0
    return np.asarray(im.convert("RGB"), dtype=np.float32) / 255.0


def write_png16(path: str, rgb) -> None:
    """Write float [0,1] RGB as 16-bit PNG (via Blender-free path: PIL cannot write 16-bit RGB, use raw zlib)."""
    import struct
    import zlib

    a = (np.clip(rgb, 0, 1) * 65535 + 0.5).astype(">u2")
    h, w = a.shape[:2]
    raw = b"".join(b"\x00" + a[y].tobytes() for y in range(h))

    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 16, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(raw, 3)) + chunk(b"IEND", b"")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)


def read_png16(path: str):
    """Read a 16-bit RGB PNG written by write_png16 (PIL handles 16-bit RGB poorly)."""
    import struct
    import zlib

    with open(path, "rb") as f:
        data = f.read()
    pos = 8
    idat = b""
    w = h = bd = ct = 0
    while pos < len(data):
        n = struct.unpack(">I", data[pos : pos + 4])[0]
        t = data[pos + 4 : pos + 8]
        d = data[pos + 8 : pos + 8 + n]
        if t == b"IHDR":
            w, h, bd, ct = struct.unpack(">IIBB", d[:10])
        elif t == b"IDAT":
            idat += d
        pos += 12 + n
    if bd != 16 or ct != 2:
        return read_png(path)
    raw = zlib.decompress(idat)
    stride = w * 6 + 1
    rows = np.frombuffer(raw, dtype=np.uint8).reshape(h, stride)
    if np.any(rows[:, 0] != 0):  # filtered rows: fall back to PIL
        return read_png(path)
    a = rows[:, 1:].copy().view(">u2").reshape(h, w, 3)
    return a.astype(np.float32) / 65535.0


def smoothstep(e0, e1, x):
    t = np.clip((np.asarray(x, dtype=np.float32) - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def ease(t):
    """Smooth 0..1 ease in/out (scalar)."""
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


def minjerk(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * t * (10 - 15 * t + 6 * t * t)
