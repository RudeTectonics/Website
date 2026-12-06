#!/usr/bin/env python3
"""Fetch, pack and publish the PARALLAX physically based texture library.

All sources are CC0 (Poly Haven, ambientCG). Raw downloads are cached OUTSIDE the
repository (default: $PARALLAX_TEX_CACHE or ~/.cache/parallax-textures); only the
processed maps are written to app/public/textures/<role>/:

  color.jpg   sRGB albedo (JPEG q85)
  normal.jpg  tangent-space normal, OpenGL convention (+Y up; Poly Haven nor_gl / ambientCG NormalGL)
  orm.jpg     linear; R = ambient occlusion (255 if the set has none), G = roughness, B = metalness
  height.jpg  optional grayscale displacement (terrain_rock, stone_natural), 1K

plus app/public/textures/manifest.json describing provenance and physical tile size.

Every map is resampled with wrap-around padding so the source's seamless tiling survives
resizing, and each output is checked with an edge-vs-interior seam metric (printed).

Usage:  python3 tools/assets/fetch_textures.py [--cache DIR] [--out DIR] [--only role,role]
Requires: Python 3.9+, Pillow, numpy.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import sys
import urllib.request
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image

REPO = Path(__file__).resolve().parents[2]
UA = {"User-Agent": "parallax-texture-fetch/1.0"}
NQ = 80  # JPEG quality for linear data maps (normal, orm, height); albedo uses 85

# ----------------------------------------------------------------------------- roles
# res: output edge length for color (normal/orm use nres/ores when given — used to keep the
# library inside the 14 MB budget; the eye reads albedo detail before normal/roughness detail,
# and terrain ORM is low-frequency so 512 px is enough there).
# grade: albedo adjustment applied after download (documented in the manifest notes).
# rough: (lo, hi) — roughness remapped (1st..99th percentile) into this range where the source value is
#        physically implausible for the intended finish. nstrength: normal-map XY scale.
ROLES: list[dict] = [
    dict(role="concrete_cast", source="ambientcg", id="Concrete006", res=2048, nres=1024, ores=1024,
         tile_m=1.5, estimated=True, grade="concrete_warm", rough=(0.7, 0.9), nstrength=0.45,
         notes="Smooth fine-grained cast-in-place concrete with fine bug-holes, no panel grid or tie holes. "
               "Albedo re-balanced to a warm grey with a slight beige undertone (Salk Institute reference); "
               "joints and tie holes are modelled as geometry. Normal strength x0.45 (source normal is photo-derived "
               "and too bumpy for smooth formwork concrete); roughness remapped 0.70-0.90 (source 0.41-0.57). "
               "Tile size estimated from pore scale."),
    dict(role="concrete_paving", source="polyhaven", id="gravel_embedded_concrete", res=2048, nres=1024, ores=1024,
         notes="Light exposed-aggregate concrete, jointless (slab joints come from geometry/shader)."),
    dict(role="travertine", source="ambientcg", id="Travertine009", res=2048, nres=1024, ores=1024, rough=(0.35, 0.55),
         notes="Light cream vein-cut (honed) travertine, horizontal bedding. Source roughness is polished (~0.04); "
               "remapped to honed 0.35-0.55. Rotate UVs 90 degrees for vertical veining."),
    dict(role="granite_dark", source="ambientcg", id="Granite005A", res=1024,
         tile_m=1.0, estimated=True, grade="granite_dark", rough=(0.38, 0.62),
         notes="Fine-grained granite darkened and desaturated into a honed dark granite / basalt "
               "(Nero Impala-like, mean albedo ~0.05 linear). Roughness remapped to a honed 0.38-0.62. "
               "No photographic honed dark granite exists on Poly Haven/ambientCG; derived from Granite005A."),
    dict(role="stone_natural", source="polyhaven", id="rustic_stone_wall_02", res=2048, nres=1024, ores=1024,
         height=True,
         notes="Stacked split-face ledgestone (warm tan/grey quartzite-limestone) for hillside houses and retaining walls."),
    dict(role="timber", source="polyhaven", id="japanese_cedar_planks", res=2048, nres=1024, ores=1024,
         grade="timber_oiled",
         notes="Vertical cedar boards. Saturation reduced ~45%, darkened ~8% and shifted slightly toward teak brown "
               "(source photo reads as orange varnish). Boards run along V."),
    dict(role="plaster_white", source="ambientcg", id="Plaster002", res=1024, rough=(0.75, 0.95),
         tile_m=1.5, estimated=True,
         notes="Fine white trowelled render/plaster. Roughness remapped to matte 0.75-0.95."),
    dict(role="metal_brushed", source="ambientcg", id="Metal009", res=1024,
         tile_m=1.0, estimated=True, grade="metal_neutral", metal_const=255, rough=(0.26, 0.42),
         notes="Brushed steel/aluminium, brushing along U. Albedo made neutral and lifted to metal F0 "
               "(mean ~sRGB 205, i.e. between stainless steel and aluminium); metalness 1; roughness remapped 0.26-0.42. "
               "Use anisotropy (MeshPhysicalMaterial) along U for best results."),
    dict(role="asphalt", source="polyhaven", id="clean_asphalt", res=1024, rough=(0.78, 0.94),
         notes="Clean, even, dark road asphalt. Roughness remapped 0.78-0.94 (dry asphalt)."),
    dict(role="terrain_grass", source="polyhaven", id="grass_ground", res=2048, nres=1024, ores=512,
         notes="Dry golden-green grass over soil; reads as Southern-California hillside grassland at distance. "
               "Use with macro variation / large-scale noise to hide repetition."),
    dict(role="terrain_rock", source="polyhaven", id="marble_cliff_02", res=2048, nres=1024, ores=1024,
         height=True, grade="rock_tone",
         notes="Fractured warm tan cliff face for steep terrain slopes. Saturation reduced ~15%. "
               "Best applied triplanar with macro tint variation (repeats are visible on 2x2 tiling)."),
    dict(role="terrain_forest", source="polyhaven", id="forest_leaves_04", res=1024, ores=512,
         notes="Dry leaf litter, twigs and dirt: chaparral / oak-woodland floor."),
    dict(role="terrain_gravel", source="polyhaven", id="gravel_floor", res=1024, ores=512, rough=(0.78, 0.96),
         notes="Fine tan gravel reading as decomposed-granite paths. Roughness remapped 0.78-0.96."),
    dict(role="lawn", source="ambientcg", id="Grass004", res=1024, ores=512, rough=(0.68, 0.92),
         notes="Maintained dense lawn (photoscanned). Roughness remapped 0.68-0.92 (source ~0.26 is too glossy)."),
    dict(role="water_normal", source="procedural", id="fft_ripples_v1", res=1024,
         tile_m=2.0, estimated=False,
         notes="No suitable CC0 water normal on Poly Haven/ambientCG; generated here with an FFT "
               "ripple spectrum (periodic by construction, seed 7). Normal map only, OpenGL convention. "
               "Scroll two copies at different scales/directions for animated ripples. "
               "tileSize_m is the intended design scale, not a measured value."),
]

# ----------------------------------------------------------------------------- io helpers

def http_get(url: str) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=300) as r:
        return r.read()


def cached(cache: Path, name: str, url: str) -> bytes:
    p = cache / name
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        print(f"  download {url}")
        data = http_get(url)
        tmp = p.with_suffix(p.suffix + ".part")
        tmp.write_bytes(data)
        tmp.replace(p)
    return p.read_bytes()


def to_arr(data: bytes, mode: str) -> np.ndarray:
    im = Image.open(io.BytesIO(data))
    if mode == "L":
        if im.mode in ("I;16", "I;16B", "I"):
            a = np.asarray(im, dtype=np.float32)
            return a / (65535.0 if a.max() > 255 else 255.0)
        return np.asarray(im.convert("L"), dtype=np.float32) / 255.0
    return np.asarray(im.convert("RGB"), dtype=np.float32) / 255.0


def wrap_resize(a: np.ndarray, size: int) -> np.ndarray:
    """Resize a tileable float image with wrap-around padding so edges stay seamless."""
    h, w = a.shape[:2]
    if h == size and w == size:
        return a
    pad = max(8, h // 16)
    padded = np.pad(a, ((pad, pad), (pad, pad)) + (((0, 0),) if a.ndim == 3 else ()), mode="wrap")
    scale = size / h
    ph, pw = padded.shape[:2]
    nh, nw = round(ph * scale), round(pw * scale)
    if a.ndim == 3:
        chans = [np.asarray(Image.fromarray(padded[..., c].astype(np.float32), "F").resize((nw, nh), Image.LANCZOS))
                 for c in range(a.shape[2])]
        out = np.stack(chans, -1)
    else:
        out = np.asarray(Image.fromarray(padded.astype(np.float32), "F").resize((nw, nh), Image.LANCZOS))
    off = round(pad * scale)
    return np.clip(out[off:off + size, off:off + size], 0, 1)


def seam_ratio(a: np.ndarray) -> float:
    """Edge discontinuity / typical neighbour difference (≈1 for a seamless tile)."""
    g = a.mean(-1) if a.ndim == 3 else a
    edge = (np.abs(g[:, 0] - g[:, -1]).mean() + np.abs(g[0, :] - g[-1, :]).mean()) / 2
    inner = (np.abs(np.diff(g, axis=1)).mean() + np.abs(np.diff(g, axis=0)).mean()) / 2
    return float(edge / max(inner, 1e-6))


def save_jpg(a: np.ndarray, path: Path, q: int = 85) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    u8 = (np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)
    Image.fromarray(u8, "L" if u8.ndim == 2 else "RGB").save(path, quality=q, optimize=True, progressive=True)


def renorm_normal(n: np.ndarray) -> np.ndarray:
    v = n * 2 - 1
    v /= np.linalg.norm(v, axis=-1, keepdims=True) + 1e-8
    return v * 0.5 + 0.5

# ----------------------------------------------------------------------------- sources

def fetch_polyhaven(cache: Path, aid: str, res: int, want_height: bool) -> tuple[dict, dict]:
    files = json.loads(cached(cache, f"polyhaven/{aid}/files.json", f"https://api.polyhaven.com/files/{aid}"))
    info = json.loads(cached(cache, f"polyhaven/{aid}/info.json", f"https://api.polyhaven.com/info/{aid}"))
    rk = "2k" if res > 1024 else "1k"

    def get(key, mode):
        if key not in files:
            return None
        fmt = files[key][rk]
        url = (fmt.get("jpg") or fmt.get("png"))["url"]
        return to_arr(cached(cache, f"polyhaven/{aid}/{url.rsplit('/', 1)[1]}", url), mode)

    maps = {"color": get("Diffuse", "RGB"), "normal": get("nor_gl", "RGB")}
    arm = get("arm", "RGB")
    if arm is not None:
        maps["ao"], maps["rough"], maps["metal"] = arm[..., 0], arm[..., 1], arm[..., 2]
    else:
        maps["ao"], maps["rough"] = get("AO", "L"), get("Rough", "L")
    if want_height:
        maps["height"] = get("Displacement", "L")
    meta = {
        "url": f"https://polyhaven.com/a/{aid}",
        "authors": sorted(info.get("authors", {}).keys()),
        "tile_m": round(info["dimensions"][0] / 1000.0, 3) if info.get("dimensions") else None,
    }
    return maps, meta


def acg_asset(cache: Path, aid: str) -> dict:
    url = ("https://ambientcg.com/api/v2/full_json?type=Material&id=" + aid +
           "&include=downloadData,dimensionsData,imageData")
    d = json.loads(cached(cache, f"ambientcg/{aid}/info.json", url))
    for a in d.get("foundAssets", []):
        if a["assetId"] == aid:
            return a
    return {}


def fetch_ambientcg(cache: Path, aid: str, res: int, want_height: bool) -> tuple[dict, dict]:
    rk = "2K" if res > 1024 else "1K"
    z = zipfile.ZipFile(io.BytesIO(cached(cache, f"ambientcg/{aid}/{aid}_{rk}-JPG.zip",
                                          f"https://ambientcg.com/get?file={aid}_{rk}-JPG.zip")))

    def get(suffix, mode):
        for n in z.namelist():
            if n.endswith(f"_{suffix}.jpg") or n.endswith(f"_{suffix}.png"):
                return to_arr(z.read(n), mode)
        return None

    maps = {"color": get("Color", "RGB"), "normal": get("NormalGL", "RGB"),
            "rough": get("Roughness", "L"), "ao": get("AmbientOcclusion", "L"), "metal": get("Metalness", "L")}
    if want_height:
        maps["height"] = get("Displacement", "L")
    a = acg_asset(cache, aid)
    dx = a.get("dimensionX") or 0
    meta = {"url": f"https://ambientcg.com/view?id={aid}", "authors": ["ambientCG (Lennart Demes)"],
            "tile_m": round(dx / 100.0, 3) if dx else None}
    return maps, meta


def procedural_water(n: int = 1024, seed: int = 7) -> dict:
    rng = np.random.default_rng(seed)
    k = np.fft.fftfreq(n) * n                     # integer wavenumbers -> exactly periodic
    kx, ky = np.meshgrid(k, k)
    kk = np.hypot(kx, ky)
    kk[0, 0] = 1
    # small capillary/wind ripples: band between ~6 and ~180 cycles per tile, mild directionality
    amp = kk ** -2.1 * np.exp(-(kk / 180.0) ** 2) * (1 - np.exp(-(kk / 6.0) ** 2))
    theta = np.arctan2(ky, kx)
    amp *= 0.65 + 0.35 * np.cos(theta - 0.6) ** 2
    amp[0, 0] = 0
    spec = amp * (rng.normal(size=(n, n)) + 1j * rng.normal(size=(n, n)))
    dhdx = np.real(np.fft.ifft2(1j * kx * spec))
    dhdy = np.real(np.fft.ifft2(1j * ky * spec))   # +row direction (image down)
    s = 0.2 / (np.sqrt(np.mean(dhdx ** 2 + dhdy ** 2)) + 1e-12)  # rms slope 0.2: calm pool / pond ripples
    # OpenGL: +Y (green) points toward image top, i.e. v increases upward = -row
    nx, ny, nz = -dhdx * s, dhdy * s, np.ones_like(dhdx)
    v = np.stack([nx, ny, nz], -1)
    v /= np.linalg.norm(v, axis=-1, keepdims=True)
    return {"normal": v * 0.5 + 0.5}

# ----------------------------------------------------------------------------- grading

def rgb_to_lum(a):
    return a[..., 0] * 0.2126 + a[..., 1] * 0.7152 + a[..., 2] * 0.0722


def grade(name: str | None, c: np.ndarray) -> np.ndarray:
    if not name:
        return c
    if name == "concrete_warm":
        # desaturate source, then re-tint to a warm grey; target mean sRGB ~ (170, 164, 153)
        l = rgb_to_lum(c)[..., None]
        g = 0.15 * c + 0.85 * l
        target = np.array([170, 164, 153]) / 255.0
        return g / g.reshape(-1, 3).mean(0) * target
    if name == "granite_dark":
        l = rgb_to_lum(c)[..., None]
        g = 0.75 * l + 0.25 * c
        g = (g ** 1.9) * 0.5
        return g * np.array([0.97, 1.0, 1.04])
    if name == "timber_oiled":
        l = rgb_to_lum(c)[..., None]
        g = l + (c - l) * 0.55
        return g * np.array([0.93, 0.90, 0.92])
    if name == "rock_tone":
        l = rgb_to_lum(c)[..., None]
        return l + (c - l) * 0.85
    if name == "metal_neutral":
        l = rgb_to_lum(c)
        l = (l - l.mean()) * 0.6 + 205 / 255.0
        return np.repeat(l[..., None], 3, -1)
    raise ValueError(name)

# ----------------------------------------------------------------------------- main

def build(spec: dict, cache: Path, out: Path) -> dict:
    role, src, aid, res = spec["role"], spec["source"], spec["id"], spec["res"]
    print(f"[{role}] {src}:{aid}")
    if src == "polyhaven":
        maps, meta = fetch_polyhaven(cache, aid, res, spec.get("height", False))
    elif src == "ambientcg":
        maps, meta = fetch_ambientcg(cache, aid, res, spec.get("height", False))
    else:
        maps, meta = procedural_water(res), {"url": None, "authors": ["PARALLAX (procedural)"], "tile_m": None}

    d = out / role
    d.mkdir(parents=True, exist_ok=True)
    for f in d.glob("*.jpg"):
        f.unlink()
    written = []
    seams = {}

    if maps.get("color") is not None:
        c = wrap_resize(np.clip(grade(spec.get("grade"), maps["color"]), 0, 1), res)
        save_jpg(c, d / "color.jpg", 85)
        seams["color"] = seam_ratio(c)
        written.append("color")
    if maps.get("normal") is not None:
        n = wrap_resize(maps["normal"], spec.get("nres", res))
        if spec.get("nstrength"):
            v = n * 2 - 1
            v[..., :2] *= spec["nstrength"]
            n = v * 0.5 + 0.5
        n = renorm_normal(n)
        save_jpg(n, d / "normal.jpg", NQ)
        seams["normal"] = seam_ratio(n)
        written.append("normal")
    if maps.get("rough") is not None:
        ores = spec.get("ores", res)
        r = wrap_resize(maps["rough"], ores)
        if "rough" in spec:
            lo, hi = spec["rough"]
            p1, p99 = np.percentile(r, 1), np.percentile(r, 99)
            r = np.clip(lo + (r - p1) / max(p99 - p1, 1e-6) * (hi - lo), 0, 1)
        ao = wrap_resize(maps["ao"], ores) if maps.get("ao") is not None else np.ones_like(r)
        if spec.get("metal_const") is not None:
            m = np.full_like(r, spec["metal_const"] / 255.0)
        elif maps.get("metal") is not None:
            m = wrap_resize(maps["metal"], ores)
        else:
            m = np.zeros_like(r)
        orm = np.stack([ao, r, m], -1)
        save_jpg(orm, d / "orm.jpg", NQ)
        seams["orm"] = seam_ratio(orm)
        written.append("orm")
    if spec.get("height") and maps.get("height") is not None:
        h = wrap_resize(maps["height"], 1024)
        h = (h - h.min()) / max(h.max() - h.min(), 1e-6)
        save_jpg(h, d / "height.jpg", NQ)
        seams["height"] = seam_ratio(h)
        written.append("height")

    print("   seam ratios:", {k: round(v, 2) for k, v in seams.items()})
    if spec.get("tile_m"):
        tile, estimated = spec["tile_m"], spec.get("estimated", False)
    else:
        tile, estimated = meta["tile_m"], meta["tile_m"] is None
    entry = {
        "source": src,
        "id": aid,
        "url": meta["url"],
        "authors": meta["authors"],
        "license": "CC0-1.0",
        "tileSize_m": tile,
        "maps": written,
        "resolution": {k: Image.open(d / f"{k}.jpg").size[0] for k in written},
        "notes": spec["notes"],
    }
    if estimated:
        entry["estimated"] = True
    if src == "procedural":
        entry["license"] = "CC0-1.0"
        entry["generator"] = "tools/assets/fetch_textures.py:procedural_water"
    if spec.get("grade"):
        entry["albedoGrade"] = spec["grade"]
    return entry


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cache", type=Path,
                    default=Path(os.environ.get("PARALLAX_TEX_CACHE", Path.home() / ".cache" / "parallax-textures")))
    ap.add_argument("--out", type=Path, default=REPO / "app" / "public" / "textures")
    ap.add_argument("--only", default="", help="comma-separated roles to rebuild (manifest entries for others are kept)")
    args = ap.parse_args()
    if REPO in args.cache.resolve().parents or args.cache.resolve() == REPO:
        print("refusing to cache raw downloads inside the repository", file=sys.stderr)
        return 2
    only = {r for r in args.only.split(",") if r}
    mpath = args.out / "manifest.json"
    manifest = json.loads(mpath.read_text()) if (only and mpath.exists()) else {}
    for spec in ROLES:
        if only and spec["role"] not in only:
            continue
        manifest[spec["role"]] = build(spec, args.cache, args.out)
    ordered = {s["role"]: manifest[s["role"]] for s in ROLES if s["role"] in manifest}
    mpath.write_text(json.dumps(ordered, indent=2) + "\n")
    total = sum(f.stat().st_size for f in args.out.rglob("*") if f.is_file())
    print(f"total {args.out}: {total / 1e6:.2f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
