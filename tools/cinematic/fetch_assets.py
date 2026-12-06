"""
Fetch the third-party inputs of the film into $PX_CINE_TMP (nothing is written into the repository).

    python fetch_assets.py

- ambientCG Paper003 (CC0): cloudy formation of the tracing paper (colour map)
- ambientCG Paper001 (CC0): paper tooth (normal map)
- Poly Haven "Industrial Sunset (Pure Sky)" 8k HDR (CC0), unless PX_HDRI already points at a copy

The decoded tower GLBs come from the repository's own models (see decode_glb.mjs / README.md).
"""
from __future__ import annotations

import io
import os
import sys
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cine_common as cc  # noqa: E402

AMBIENTCG = [("Paper003", "2K-JPG", ["Color"]), ("Paper001", "2K-JPG", ["NormalGL", "Color"])]
HDRI_URL = "https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/8k/industrial_sunset_puresky_8k.hdr"


def get(url):
    with urllib.request.urlopen(url, timeout=120) as r:
        return r.read()


def main():
    os.makedirs(cc.TEX_DIR, exist_ok=True)
    for aid, res, maps in AMBIENTCG:
        want = [os.path.join(cc.TEX_DIR, f"{aid}_{m}.jpg") for m in maps]
        if all(os.path.exists(w) for w in want):
            continue
        z = zipfile.ZipFile(io.BytesIO(get(f"https://ambientcg.com/get?file={aid}_{res}.zip")))
        for m, w in zip(maps, want):
            name = f"{aid}_{res}_{m}.jpg"
            with open(w, "wb") as f:
                f.write(z.read(name))
        print("fetched", aid)
    if not os.path.exists(cc.HDRI):
        os.makedirs(os.path.dirname(cc.HDRI), exist_ok=True)
        with open(cc.HDRI, "wb") as f:
            f.write(get(HDRI_URL))
        print("fetched HDRI")


if __name__ == "__main__":
    main()
