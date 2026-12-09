"""
PARALLAX journey: plates and drawings from the owner's portfolio PDF (private: the output stays outside the repository).

    python3 portfolio_extract.py PAGES_DIR OUT_DIR

PAGES_DIR holds the portfolio pages rendered at 300 dpi (pdftoppm -r 300 -png PORTFOLIO.pdf PAGES_DIR/p). Page 1 (the
cover, with contact details) is never used. Coordinates below are in those 300 dpi pages (2550 x 3300).

Plates: photographs and renderings, gently sharpened (the PDF holds them at about 75 dpi).
Drawings: plans, sections, elevations and diagrams, turned into line masks (white lines on transparent) so that the site
can draw them in light or graphite.
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageFilter, ImageOps

# id, page, box (x0, y0, x1, y1), kind, caption (from the portfolio's own caption where it has one)
ITEMS = [
    # 01 Beverly Hills High School
    ("bhhs_campus", 3, (162, 234, 2388, 1122), "plate", "Campus master plan"),
    ("bhhs_elevation", 2, (1262, 40, 2520, 3260), "drawing", "Historic 1928 building, elevation"),
    ("bhhs_theater_plan", 3, (1320, 1800, 2380, 2990), "drawing", "Theater ground floor plan"),
    # 02 Javits
    ("javits_corner", 4, (1236, 170, 2452, 3220), "plate", "The expansion's glass corner"),
    ("javits_11th", 5, (168, 240, 900, 1250), "plate", "View from 11th Ave"),
    ("javits_ballroom", 5, (954, 240, 1596, 1250), "plate", "View from inside of ballroom"),
    ("javits_atrium", 5, (1638, 240, 2382, 1250), "plate", "View from inside of atrium"),
    ("javits_section", 5, (166, 2518, 2384, 3110), "drawing", "Longitudinal section at atrium lobby and prefunction"),
    ("javits_skin", 5, (176, 1850, 2380, 2412), "drawing", "Exterior skin components"),
    # 03 Mercedes-Benz Stadium
    ("mbs_skyline", 7, (166, 238, 2384, 1168), "plate", "Skyline view from upper balcony"),
    ("mbs_aerial", 7, (166, 1228, 1488, 2318), "plate", "Aerial view during construction"),
    ("mbs_suites", 7, (1534, 1228, 2390, 2318), "plate", "View from ground suites"),
    ("mbs_elevation", 7, (166, 2470, 2378, 3110), "drawing", "North elevation"),
    # 04 Zhumadian
    ("zmd_entrance", 9, (166, 238, 2390, 1398), "plate", "View from main entrance"),
    ("zmd_courtyard", 9, (1468, 1456, 2390, 2000), "plate", "View from interior courtyard"),
    ("zmd_hall", 9, (1468, 2040, 2390, 2582), "plate", "View facing exhibition hall"),
    ("zmd_plan", 9, (184, 1504, 1418, 2440), "drawing", "Ground floor plan"),
    ("zmd_elevation", 9, (166, 2680, 2366, 3110), "drawing", "North elevation"),
    # 05 Amador
    ("amador_aerial", 11, (166, 238, 2384, 1244), "plate", "Aerial rendering"),
    ("amador_facade", 10, (1236, 170, 2452, 3220), "plate", "The undulating glass facade"),
    ("amador_concourse", 11, (166, 1330, 986, 1780), "plate", "Interior view from concourse"),
    ("amador_massing", 11, (166, 1900, 2384, 2200), "drawing", "Building massing diagrams"),
    ("amador_plan", 11, (178, 2260, 2372, 2798), "drawing", "Ground floor plan"),
    ("amador_elevation", 11, (172, 2902, 2258, 3100), "drawing", "West elevation"),
    # 06 Longgang
    ("longgang_entrance", 13, (166, 2182, 2384, 3110), "plate", "View from main entrance"),
    ("longgang_forms", 12, (1236, 170, 2452, 3220), "plate", "The arts center's copper forms"),
    ("longgang_site", 13, (166, 238, 1478, 2050), "plate", "Overall site plan"),
    ("longgang_diagrams", 13, (1500, 238, 2390, 2100), "drawing", "Connectivity, programmatic, site and form diagrams"),
    # 07 Guangzhou
    ("gz_canopy", 15, (166, 238, 2390, 860), "plate", "The convention center"),
    ("gz_bridge", 15, (166, 2260, 2390, 3098), "plate", "View from bridge"),
    ("gz_masterplan", 15, (1372, 922, 2390, 2204), "plate", "Masterplan"),
    ("gz_phasing", 15, (166, 1010, 1294, 2130), "drawing", "Phasing diagrams"),
]


def trim(im: Image.Image):
    """Cut pale borders and caption strips: rows/columns at the edges that are mostly paper."""
    a = np.asarray(im.convert("L"), np.float32)
    pale = a > 232
    rows, cols = pale.mean(1), pale.mean(0)
    y0, y1, x0, x1 = 0, a.shape[0], 0, a.shape[1]
    while y0 < y1 - 10 and rows[y0] > 0.6: y0 += 1
    while y1 > y0 + 10 and rows[y1 - 1] > 0.6: y1 -= 1
    while x0 < x1 - 10 and cols[x0] > 0.6: x0 += 1
    while x1 > x0 + 10 and cols[x1 - 1] > 0.6: x1 -= 1
    # a caption strip: a band near the bottom that is mostly paper with a little text
    for y in range(y1 - 1, int(y0 + 0.8 * (y1 - y0)), -1):
        if rows[y] > 0.85:
            y1 = y
            break
    return im.crop((x0, y0, x1, y1))


def plate(im: Image.Image, long_side=1600):
    im = trim(im)
    w, h = im.size
    s = min(1.0, long_side / max(w, h))
    out = im.resize((max(1, int(w * s)), max(1, int(h * s))), Image.LANCZOS)
    out = out.filter(ImageFilter.UnsharpMask(radius=2.2, percent=70, threshold=2))
    return out


def drawing(im: Image.Image, long_side=2000):
    """Dark lines on light paper -> white lines, alpha = line strength (colour fills become faint tone)."""
    w, h = im.size
    s = min(1.0, long_side / max(w, h))
    g = ImageOps.grayscale(im.resize((int(w * s), int(h * s)), Image.LANCZOS))
    a = np.asarray(g, np.float32) / 255
    # background level per region (paper is near white); lines are what is darker than the local paper
    bg = np.asarray(Image.fromarray((a * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(9)).filter(
        ImageFilter.GaussianBlur(6)), np.float32) / 255
    ink = np.clip((bg - a) / np.maximum(bg, 0.2), 0, 1)
    ink = np.clip((ink - 0.06) / 0.5, 0, 1) ** 0.8
    rgba = np.zeros((*ink.shape, 4), np.uint8)
    rgba[..., :3] = 255
    rgba[..., 3] = (ink * 255).astype(np.uint8)
    return Image.fromarray(rgba, "RGBA")


def main():
    pages, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    man = {}
    for iid, pg, box, kind, cap in ITEMS:
        src = Image.open(os.path.join(pages, f"p-{pg:02d}.png")).convert("RGB").crop(box)
        if kind == "plate":
            im = plate(src)
            fn = f"{iid}.jpg"
            im.save(os.path.join(out, fn), quality=88)
        else:
            im = drawing(src)
            fn = f"{iid}.png"
            im.save(os.path.join(out, fn), optimize=True)
        man[iid] = {"file": fn, "kind": kind, "caption": cap, "size": list(im.size), "page": pg}
        print(iid, kind, im.size)
    json.dump(man, open(os.path.join(out, "portfolio_manifest.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
