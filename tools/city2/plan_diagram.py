"""
Master plan diagram (python3 + numpy + PIL): hillshaded terrain, coast, districts, roads, house pads, the arrival
axis and the sun's azimuth.

    python3 plan_diagram.py TERRAIN_DIR OUT.png [--extent a0,a1,s0,s1] [--buildings buildings.json]

Drawn with the arrival direction pointing up the page (a up, s to the right), as the visitor sees the city.
"""
from __future__ import annotations

import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plan as P  # noqa: E402

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def font(sz):
    try:
        return ImageFont.truetype(FONT, sz)
    except OSError:
        return ImageFont.load_default()


def main(tdir, out, extent=None, buildings=None, px_per_m=0.5):
    meta = json.load(open(os.path.join(tdir, "terrain_meta.json")))
    H = np.load(os.path.join(tdir, "height.npy"))
    g = meta["grid"]
    res = g["res"]
    a0, a1, s0, s1 = extent or (g["a0"], g["a1"], g["s0"], g["s1"])
    r0, r1 = int((a0 - g["a0"]) / res), int((a1 - g["a0"]) / res)
    c0, c1 = int((s0 - g["s0"]) / res), int((s1 - g["s0"]) / res)
    Hc = H[r0:r1, c0:c1]
    # hillshade, light from the north-west of the page
    gy, gx = np.gradient(Hc, res)
    nx, ny, nz = -gx, -gy, np.ones_like(Hc)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz)
    L = np.array([-0.5, 0.6, 0.62]); L /= np.linalg.norm(L)
    shade = np.clip((nx * L[1] * 0 + nx * L[0] + ny * L[1] + nz * L[2]) / ln, 0, 1)
    land = Hc > P.SEA
    hyp = np.clip(Hc / 900.0, 0, 1)
    base = np.stack([0.80 - 0.18 * hyp, 0.77 - 0.12 * hyp, 0.66 - 0.10 * hyp], -1)
    sea = np.stack([0.55, 0.70, 0.78], -1) * (1 - np.clip((P.SEA - Hc) / 60, 0, 1)[..., None] * 0.35)
    rgb = np.where(land[..., None], base * (0.45 + 0.65 * shade[..., None]), sea)
    # contours every 50 m
    cont = (np.abs(np.mod(Hc, 50.0) - 25) > 23.2) & land & (Hc > 5)
    rgb[cont] *= 0.86
    img = (np.clip(rgb, 0, 1) * 255).astype(np.uint8)[::-1, :]      # a up the page
    im = Image.fromarray(img)
    scale = px_per_m * res
    im = im.resize((int(im.width * scale), int(im.height * scale)), Image.BILINEAR)
    W, Hh = im.size
    d = ImageDraw.Draw(im, "RGBA")

    def xy(a, s):
        return ((s - s0) * px_per_m, (a1 - a) * px_per_m)

    # districts
    for name, (za0, za1), (zs0, zs1) in P.districts():
        x0, y1 = xy(za0, zs0); x1, y0 = xy(za1, zs1)
        d.rectangle([x0, y0, x1, y1], outline=(150, 40, 30, 200), width=2)
        d.text((x0 + 6, y0 + 4), name, fill=(120, 30, 20, 255), font=font(max(11, int(14 * px_per_m / 0.5))))
    # roads, walls, pads
    for rd in json.load(open(os.path.join(tdir, "roads.json"))):
        d.line([xy(a, s) for a, s in rd["pts"]], fill=(70, 66, 60, 255), width=max(2, int(8 * px_per_m)))
    for wl in json.load(open(os.path.join(tdir, "walls.json"))):
        d.line([xy(p[0], p[1]) for p in wl["pts"]], fill=(150, 120, 80, 255), width=max(1, int(2 * px_per_m)))
    for pd in json.load(open(os.path.join(tdir, "pads.json"))):
        x, y = xy(pd["a"], pd["s"])
        r = 9 * px_per_m
        d.rectangle([x - r, y - r, x + r, y + r], fill=(245, 245, 240, 230), outline=(60, 60, 60, 255))
    # buildings (footprints, if given)
    if buildings:
        for b in json.load(open(buildings)):
            pts = [xy(a, s) for a, s in b["footprint"]]
            col = (40, 70, 110, 220) if b.get("kind") == "tower" else (90, 90, 90, 200)
            if b.get("sculptural"):
                col = (180, 70, 30, 230)
            d.polygon(pts, fill=col)
    # the axis and the sun
    x0, y0 = xy(0, 0); x1, y1 = xy(min(a1, 3000), 0)
    d.line([x0, y0, x1, y1], fill=(220, 150, 20, 255), width=2)
    d.ellipse([x0 - 6, y0 - 6, x0 + 6, y0 + 6], fill=(220, 40, 20, 255))
    d.text((x0 + 10, y0 - 8), "entrance camera", fill=(160, 30, 20, 255), font=font(13))
    d.text((x1 + 8, max(y1, 20)), "sunset az 300° (21 June)", fill=(170, 110, 10, 255), font=font(13))
    # north arrow: true north is at -60 deg from the page's up (a) direction
    nxp, nyp = W - 80, 90
    ang = math.radians(-60)
    tip = (nxp + 50 * math.sin(ang) * -1 * -1, nyp - 50 * math.cos(ang))
    d.line([nxp, nyp, tip[0], tip[1]], fill=(20, 20, 20, 255), width=3)
    d.text((tip[0] - 6, tip[1] - 18), "N", fill=(20, 20, 20, 255), font=font(16))
    # scale bar
    L500 = 500 * px_per_m
    d.rectangle([30, Hh - 40, 30 + L500, Hh - 32], fill=(20, 20, 20, 255))
    d.text((30, Hh - 60), "500 m", fill=(20, 20, 20, 255), font=font(13))
    im.save(out, quality=92)
    print("[plan] wrote", out, im.size)


if __name__ == "__main__":
    args = sys.argv[1:]
    ext = tuple(float(v) for v in args[args.index("--extent") + 1].split(",")) if "--extent" in args else None
    b = args[args.index("--buildings") + 1] if "--buildings" in args else None
    ppm = float(args[args.index("--ppm") + 1]) if "--ppm" in args else 0.5
    main(args[0], args[1], ext, b, ppm)
