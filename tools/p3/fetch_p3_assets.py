"""
Download the Phase 3 CC0 inputs from ambientCG (textures and sky photographs). Nothing fetched here is committed,
except the downsized texture copies the real-time export writes into lab/p3/assets/tex (CC0, credited in
ASSET_REGISTER.md).

    python3 fetch_p3_assets.py OUT_DIR

Writes OUT_DIR/mat2k/<ID>/<ID>_2K-JPG_*.jpg and OUT_DIR/skies/x4/<ID>_4K_HDR.exr. The download links are taken from
ambientCG's own API (api/v2/full_json), so the file names are whatever ambientCG publishes for each asset.
Licence: every ambientCG asset is CC0 1.0 (https://docs.ambientcg.com/license/).
"""
from __future__ import annotations

import io
import json
import os
import sys
import urllib.request
import zipfile

TEXTURES = ["Asphalt031", "Concrete031", "Concrete034", "Granite005A", "Metal009", "Metal049A", "PavingStones128",
            "Plaster001", "Rock051", "Rock058", "Tiles139", "Travertine001", "Travertine009", "Wood066",
            "WoodFloor051", "Grass004", "Gravel022", "Ground037"]
SKIES = ["EveningSkyHDRI032B", "EveningSkyHDRI037B", "EveningSkyHDRI040B"]
API = "https://ambientcg.com/api/v2/full_json?id={id}&include=downloadData"
UA = {"User-Agent": "asset-fetch/1.0"}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
        return r.read()


def links(asset_id):
    d = json.loads(get(API.format(id=asset_id)))
    out = {}
    for a in d.get("foundAssets", []):
        for folder in a.get("downloadFolders", {}).values():
            for cat in folder.get("downloadFiletypeCategories", {}).values():
                for dl in cat.get("downloads", []):
                    out[dl["attribute"]] = dl["downloadLink"]
    return out


def main():
    out = sys.argv[1]
    for t in TEXTURES:
        dst = os.path.join(out, "mat2k", t)
        if os.path.isdir(dst) and os.listdir(dst):
            continue
        link = links(t)["2K-JPG"]
        z = zipfile.ZipFile(io.BytesIO(get(link)))
        os.makedirs(dst, exist_ok=True)
        for n in z.namelist():
            if n.endswith(".jpg"):
                open(os.path.join(dst, os.path.basename(n)), "wb").write(z.read(n))
        print("texture", t)
    for s in SKIES:
        dst = os.path.join(out, "skies", "x4", f"{s}_4K_HDR.exr")
        if os.path.exists(dst):
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        lk = links(s)
        key = "4K" if "4K" in lk else next(k for k in lk if k.startswith("4K"))
        data = get(lk[key])
        if data[:2] == b"PK":
            z = zipfile.ZipFile(io.BytesIO(data))
            data = z.read(next(n for n in z.namelist() if n.endswith(".exr")))
        open(dst, "wb").write(data)
        print("sky", s, key)


if __name__ == "__main__":
    main()
