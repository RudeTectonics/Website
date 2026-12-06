#!/usr/bin/env python3
"""
Download CC0 Poly Haven models (glTF + .bin + textures) into a local cache OUTSIDE the repo.

    python3 tools/assets/fetch_polyhaven.py jacaranda_tree fern_02 --res 1k --cache /tmp/ph-cache

Layout:  <cache>/<id>/<res>/<id>_<res>.gltf (+ the .bin and textures/ exactly as Poly Haven lists them,
         plus the separate *_alpha_<res>.png cut-out maps, which the glTF does not reference)
         <cache>/<id>/info.json   (authors, dimensions, polycount from api.polyhaven.com/info)
Files whose size and md5 already match are skipped, so re-running is cheap. If the requested resolution is
not offered, the nearest lower one (then the nearest higher one) is used and the chosen one is printed.
Raw downloads must never be committed: processing is done by tools/blender/vegetation.py.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import urllib.request

API = "https://api.polyhaven.com"
UA = {"User-Agent": "parallax-asset-fetch/1.0"}
ORDER = ["1k", "2k", "4k", "8k", "16k"]


def get_json(url: str):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return json.load(r)


def md5(path: str) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url: str, dst: str, size: int | None, digest: str | None) -> None:
    if os.path.exists(dst) and (size is None or os.path.getsize(dst) == size) and (digest is None or md5(dst) == digest):
        return
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = dst + ".part"
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=600) as r, open(tmp, "wb") as f:
        shutil.copyfileobj(r, f, 1 << 22)
    if digest and md5(tmp) != digest:
        os.remove(tmp)
        raise RuntimeError(f"md5 mismatch for {url}")
    os.replace(tmp, dst)


def pick_res(available: list[str], want: str) -> str:
    if want in available:
        return want
    i = ORDER.index(want) if want in ORDER else 0
    lower = [r for r in ORDER[:i][::-1] if r in available]
    higher = [r for r in ORDER[i:] if r in available]
    return (lower or higher)[0]


def fetch(asset_id: str, res: str, cache: str, fmt: str = "gltf") -> str:
    """Download one asset; returns the path of the main .gltf file."""
    files = get_json(f"{API}/files/{asset_id}")
    info = get_json(f"{API}/info/{asset_id}")
    root = os.path.join(cache, asset_id)
    os.makedirs(root, exist_ok=True)
    with open(os.path.join(root, "info.json"), "w") as f:
        json.dump(info, f, indent=1)
    entry = files[fmt]
    r = pick_res(list(entry.keys()), res)
    main = entry[r][fmt]
    out = os.path.join(root, r)
    main_path = os.path.join(out, os.path.basename(main["url"]))
    download(main["url"], main_path, main.get("size"), main.get("md5"))
    for rel, inc in main.get("include", {}).items():
        download(inc["url"], os.path.join(out, rel), inc.get("size"), inc.get("md5"))
    # The glTF ships colour maps as JPEG (no alpha): leaf/twig/grass cut-outs live in separate *alpha* maps.
    for key, by_res in files.items():
        if "alpha" not in key.lower() or not isinstance(by_res, dict):
            continue
        rr = pick_res(list(by_res.keys()), r)
        png = by_res[rr].get("png")
        if png:
            download(png["url"], os.path.join(out, "textures", os.path.basename(png["url"])), png.get("size"), png.get("md5"))
    print(f"{asset_id}: {r} -> {main_path}")
    return main_path


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ids", nargs="+")
    ap.add_argument("--res", default="1k")
    ap.add_argument("--fmt", default="gltf", help="gltf (default), blend, fbx, usd")
    ap.add_argument("--cache", default=os.environ.get("PH_CACHE", os.path.expanduser("~/.cache/polyhaven")))
    a = ap.parse_args()
    if os.path.abspath(a.cache).startswith(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))):
        sys.exit("refusing to cache raw downloads inside the repository")
    for i in a.ids:
        fetch(i, a.res, a.cache, a.fmt)


if __name__ == "__main__":
    main()
