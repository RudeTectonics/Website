"""
Colour-noir grade for the production stills and plates (numpy + PIL, runs anywhere).

    python grade.py IN.png OUT.jpg [--look noir|dusk|interior] [--grain 0.012] [--strength 1.0]

A restrained, photographic grade, not a filter:
- a gentle filmic S-curve with lifted, readable blacks (deep but never crushed);
- split toning: cool cyan-blue shadows, warm amber highlights, neutral mid-tones;
- mid-saturation pulled back slightly, warm light sources kept (the interiors glow against the cool exterior);
- halation: only the brightest pixels (lamps, lit glass) bleed a little warm light into their surroundings;
- a soft optical vignette and fine luminance-dependent grain.
"""
from __future__ import annotations

import argparse

import numpy as np
from PIL import Image, ImageFilter

LOOKS = {
    # shadows tint, highlights tint, contrast, black lift, saturation, halation, vignette
    "noir": ((0.86, 0.97, 1.10), (1.07, 1.00, 0.90), 1.12, 0.020, 0.88, 0.22, 0.22),
    "dusk": ((0.90, 0.98, 1.08), (1.06, 1.00, 0.92), 1.08, 0.015, 0.94, 0.16, 0.18),
    "interior": ((0.88, 0.96, 1.08), (1.08, 1.00, 0.88), 1.14, 0.018, 0.9, 0.28, 0.26),
}


def srgb_to_lin(x):
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def lin_to_srgb(x):
    x = np.clip(x, 0, 1)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - 0.055)


def grade(img, look="noir", grain=0.012, strength=1.0, seed=3, exposure=0.0):
    sh, hi, con, lift, sat, hal, vig = LOOKS[look]
    x = img.astype(np.float32) / 255.0                      # display-referred (already AgX tone-mapped)
    if exposure:                                             # a gentle lift in (approximately) linear light
        x = lin_to_srgb(srgb_to_lin(x) * 2.0 ** exposure)
    H, W = x.shape[:2]
    lum = (x * [0.2126, 0.7152, 0.0722]).sum(-1, keepdims=True)
    # halation from the brightest areas only
    if hal > 0:
        bright = np.clip((lum - 0.78) / 0.22, 0, 1) * x
        b = Image.fromarray((bright * 255).astype(np.uint8))
        r = max(2, int(W / 320))
        blur = np.asarray(b.filter(ImageFilter.GaussianBlur(r * 3)), np.float32) / 255.0
        blur2 = np.asarray(b.filter(ImageFilter.GaussianBlur(r * 9)), np.float32) / 255.0
        glow = (0.6 * blur + 0.4 * blur2) * np.array([1.0, 0.82, 0.62])
        x = 1 - (1 - x) * (1 - hal * strength * glow)
    # split toning by luminance
    lum = (x * [0.2126, 0.7152, 0.0722]).sum(-1, keepdims=True)
    ws = np.clip(1 - lum / 0.45, 0, 1) ** 1.5
    wh = np.clip((lum - 0.55) / 0.45, 0, 1) ** 1.2
    tint = 1 + strength * (ws * (np.array(sh) - 1) + wh * (np.array(hi) - 1))
    x = x * tint
    # saturation: pull mid-saturation down, keep strongly warm (lit) pixels
    lum = (x * [0.2126, 0.7152, 0.0722]).sum(-1, keepdims=True)
    warm = np.clip((x[..., :1] - x[..., 2:3]) * 4, 0, 1)
    s = sat + (1 - sat) * warm
    x = lum + (x - lum) * (1 + strength * (s - 1))
    # filmic S-curve around mid grey with a lifted toe
    m = 0.42
    c = 1 + strength * (con - 1)
    x = np.clip(x, 0, 1)
    x = np.where(x < m, m * (x / m) ** c, 1 - (1 - m) * ((1 - x) / (1 - m)) ** c)
    x = lift * strength + x * (1 - lift * strength)
    # vignette (optical, elliptical, soft)
    yy, xx = np.mgrid[0:H, 0:W]
    d = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2) / np.sqrt(2)
    x = x * (1 - vig * strength * np.clip(d - 0.25, 0, 1) ** 1.6)[..., None]
    # grain: fine, luminance-dependent (strongest in the mid-tones)
    if grain > 0:
        rng = np.random.default_rng(seed)
        n = rng.normal(0, 1, (H, W, 1)).astype(np.float32)
        n = np.asarray(Image.fromarray(((n[..., 0] * 0.25 + 0.5) * 255).clip(0, 255).astype(np.uint8))
                       .filter(ImageFilter.GaussianBlur(0.6)), np.float32)[..., None] / 255.0 - 0.5
        lum = (x * [0.2126, 0.7152, 0.0722]).sum(-1, keepdims=True)
        x = x + grain * 4 * n * (0.35 + lum * (1 - lum) * 2.6)
    return (np.clip(x, 0, 1) * 255 + 0.5).astype(np.uint8)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("inp"); ap.add_argument("out")
    ap.add_argument("--look", default="noir", choices=list(LOOKS))
    ap.add_argument("--grain", type=float, default=0.012)
    ap.add_argument("--strength", type=float, default=1.0)
    ap.add_argument("--exposure", type=float, default=0.0)
    a = ap.parse_args()
    img = np.asarray(Image.open(a.inp).convert("RGB"))
    out = grade(img, a.look, a.grain, a.strength, exposure=a.exposure)
    Image.fromarray(out).save(a.out, quality=93)
    print("[grade]", a.out)


if __name__ == "__main__":
    main()
