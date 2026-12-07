"""
Copy the launch scene's generated files into the site (site/public/launch/), smallest form first.

    python3 stage.py BAKE_OUT PANO_OUT [SITE_PUBLIC_LAUNCH]

BAKE_OUT is bake.py's output (launch.glb, scene.json, materials.json, lm/, tex/, protos/); PANO_OUT is pano.py's
(far.json, far_2048.jpg, far_4096.jpg, far_depth.bin). Light maps larger than 300 kB as PNG are stored as JPEG
(quality 92; they are smooth) and scene.json is rewritten to point at them. Interior, concrete and ground maps are
denoised first (see DENOISE). Prints the size of everything staged.
"""
from __future__ import annotations

import json
import os
import shutil
import sys

import numpy as np
from PIL import Image

# Edge-preserving denoise for the 64-sample bakes: a bilateral filter over covered texels only (black = unused
# atlas space and must not bleed in). Spatial sigma in texels; range sigma in encoded (Reinhard, 8-bit/255) units.
DENOISE = {"interior": (3.0, 0.06), "concrete": (2.0, 0.05), "ground": (1.5, 0.05)}


def denoise(img, sigma_s, sigma_r):
    a = np.asarray(img.convert("RGB"), dtype=np.float32) / 255.0
    mask = (a.max(axis=2) > 0.004).astype(np.float32)
    lum = a @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    r = int(round(2 * sigma_s))
    acc = np.zeros_like(a)
    wsum = np.zeros(a.shape[:2], np.float32)
    pad = lambda x: np.pad(x, [(r, r), (r, r)] + [(0, 0)] * (x.ndim - 2))
    ap, mp, lp = pad(a), pad(mask), pad(lum)
    h, w = mask.shape
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            ws = np.exp(-(dx * dx + dy * dy) / (2 * sigma_s ** 2))
            sl = (slice(r + dy, r + dy + h), slice(r + dx, r + dx + w))
            wt = ws * mp[sl] * np.exp(-((lp[sl] - lum) ** 2) / (2 * sigma_r ** 2))
            acc += ap[sl] * wt[..., None]
            wsum += wt
    out = np.where(mask[..., None] > 0, acc / np.maximum(wsum, 1e-6)[..., None], a)
    return Image.fromarray((np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8))


def main():
    bake, pano = sys.argv[1], sys.argv[2]
    dst = sys.argv[3] if len(sys.argv) > 3 else os.path.join(os.path.dirname(__file__), "..", "..", "site", "public", "launch")
    dst = os.path.abspath(dst)
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    os.makedirs(os.path.join(dst, "lm"))
    os.makedirs(os.path.join(dst, "far"))
    scene = json.load(open(os.path.join(bake, "scene.json")))
    for name, rec in scene["objects"].items():
        lm = rec.get("lm")
        if not lm:
            continue
        if rec.get("role") == "glass_frosted":      # drawn procedurally by the page (see site/src/world.ts)
            rec.pop("lm")
            continue
        src = os.path.join(bake, lm)
        if not os.path.exists(src):
            rec.pop("lm")
            print("no light map for", name)
            continue
        img = Image.open(src).convert("RGB")
        if rec.get("role") in DENOISE:
            img = denoise(img, *DENOISE[rec["role"]])
        tmp = os.path.join(dst, lm)
        img.save(tmp, optimize=True)
        if os.path.getsize(tmp) > 300 * 1024:
            os.remove(tmp)
            out = os.path.splitext(lm)[0] + ".jpg"
            img.save(os.path.join(dst, out), quality=92, optimize=True)
            rec["lm"] = out
    json.dump(scene, open(os.path.join(dst, "scene.json"), "w"), indent=1)
    for f in ("launch.glb", "materials.json"):
        shutil.copy(os.path.join(bake, f), dst)
    for d in ("tex", "protos"):
        shutil.copytree(os.path.join(bake, d), os.path.join(dst, d))
    for f in ("far.json", "far_2048.jpg", "far_4096.jpg", "far_depth.bin"):
        shutil.copy(os.path.join(pano, f), os.path.join(dst, "far", f))
    total = 0
    for root, _, files in os.walk(dst):
        sub = sum(os.path.getsize(os.path.join(root, f)) for f in files)
        total += sub
        print(f"{os.path.relpath(root, dst):8s} {len(files):3d} files {sub / 1e6:6.2f} MB")
    print(f"total {total / 1e6:.2f} MB -> {dst}")


if __name__ == "__main__":
    main()
