"""
Terrain for the compact coastal city (python3 + numpy + scipy + contourpy + PIL).

    python3 terrain.py OUT_DIR [--res 4.5] [--seed 7]

Steps
 1. Base landforms in plan coordinates: sea floor, beach, city plain, the headland with sea cliffs and layered
    strata, the mountain front with spurs and canyons, the far ranges.
 2. Hydraulic erosion (vectorised water droplets) on the mountains and the headland: gullies, ridges, fans.
 3. The city plain is flattened where the master plan puts the plaza, museum and downtown.
 4. Hillside roads follow the terrain contours; the ground is graded along them (cut and fill), with retaining
    walls where the cut is deep; house pads are graded on either side of the roads.

Writes height.npy (float32, rows = a, cols = s), roads.json, pads.json, water_depth.png (16-bit, depth / 60 m),
terrain_meta.json.
"""
from __future__ import annotations

import json
import math
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plan as P  # noqa: E402


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


class Noise:
    """Band-limited value noise by octaves: random lattices upsampled with cubic splines (fast on large grids)."""

    def __init__(self, shape, seed):
        self.shape = shape
        self.rng = np.random.default_rng(seed)

    def octave(self, cell_px, aniso=(1.0, 1.0)):
        h, w = self.shape
        gh = max(int(h / (cell_px * aniso[0])) + 4, 4)
        gw = max(int(w / (cell_px * aniso[1])) + 4, 4)
        g = self.rng.random((gh, gw)).astype(np.float32)
        z = ndimage.zoom(g, (h / (gh - 3), w / (gw - 3)), order=3, mode="reflect")
        return np.clip(z[:h, :w], 0, 1)

    def fbm(self, cell_px, octaves=6, gain=0.5, aniso=(1.0, 1.0)):
        out = np.zeros(self.shape, np.float32)
        amp, tot, c = 1.0, 0.0, cell_px
        for _ in range(octaves):
            out += amp * self.octave(max(c, 1.5), aniso)
            tot += amp
            amp *= gain
            c /= 2.0
        return out / tot

    def ridged(self, cell_px, octaves=6, gain=0.55, aniso=(1.0, 1.0)):
        out = np.zeros(self.shape, np.float32)
        amp, tot, c, prev = 1.0, 0.0, cell_px, 1.0
        for _ in range(octaves):
            n = 1.0 - np.abs(self.octave(max(c, 1.5), aniso) * 2 - 1)
            n = n * n * prev
            out += amp * n
            prev = np.clip(n * 1.6, 0, 1)
            tot += amp
            amp *= gain
            c /= 2.0
        return out / tot


def erode(H, mask, res, drops=180_000, steps=48, seed=3, inertia=0.25, capacity=6.0, deposit=0.25, erosion=0.35,
          evaporate=0.03, min_slope=0.006, radius=1):
    """Vectorised droplet erosion (after the classic particle method), restricted to `mask` (weights 0..1)."""
    rng = np.random.default_rng(seed)
    h, w = H.shape
    Hm = (H / res).astype(np.float64)                 # heights in pixel units keeps the droplet model scale-free
    batch = 30_000
    ys_all, xs_all = np.nonzero(mask > 0.3)
    for b0 in range(0, drops, batch):
        n = min(batch, drops - b0)
        pick = rng.integers(0, len(ys_all), n)
        y = ys_all[pick] + rng.random(n)
        x = xs_all[pick] + rng.random(n)
        dy = np.zeros(n); dx = np.zeros(n)
        vel = np.ones(n); water = np.ones(n); sed = np.zeros(n)
        alive = np.ones(n, bool)
        for _ in range(steps):
            yi = np.clip(y.astype(int), 0, h - 2); xi = np.clip(x.astype(int), 0, w - 2)
            fy = y - yi; fx = x - xi
            h00 = Hm[yi, xi]; h10 = Hm[yi + 1, xi]; h01 = Hm[yi, xi + 1]; h11 = Hm[yi + 1, xi + 1]
            gy = (h10 - h00) * (1 - fx) + (h11 - h01) * fx
            gx = (h01 - h00) * (1 - fy) + (h11 - h10) * fy
            hcur = h00 * (1 - fy) * (1 - fx) + h10 * fy * (1 - fx) + h01 * (1 - fy) * fx + h11 * fy * fx
            dy = dy * inertia - gy * (1 - inertia)
            dx = dx * inertia - gx * (1 - inertia)
            ln = np.hypot(dy, dx) + 1e-9
            dy /= ln; dx /= ln
            ny = y + dy; nx = x + dx
            out = (ny < 0) | (ny >= h - 1) | (nx < 0) | (nx >= w - 1) | ~np.isfinite(ny) | ~np.isfinite(nx)
            alive &= ~out
            ny = np.where(alive, ny, y); nx = np.where(alive, nx, x)
            nyi = np.clip(ny.astype(int), 0, h - 2); nxi = np.clip(nx.astype(int), 0, w - 2)
            nfy = ny - nyi; nfx = nx - nxi
            hn = (Hm[nyi, nxi] * (1 - nfy) * (1 - nfx) + Hm[nyi + 1, nxi] * nfy * (1 - nfx)
                  + Hm[nyi, nxi + 1] * (1 - nfy) * nfx + Hm[nyi + 1, nxi + 1] * nfy * nfx)
            dh = hn - hcur
            cap = np.maximum(-dh, min_slope) * vel * water * capacity
            dep_mask = alive & ((sed > cap) | (dh > 0))
            ero_mask = alive & ~dep_mask
            amt_dep = np.where(dh > 0, np.minimum(dh, sed), (sed - cap) * deposit)
            amt_dep = np.where(dep_mask, np.maximum(amt_dep, 0), 0)
            amt_ero = np.where(ero_mask, np.minimum((cap - sed) * erosion, np.maximum(-dh, 0)), 0)
            wgt = mask[yi, xi]
            amt_ero *= wgt
            amt_ero = np.minimum(amt_ero, 0.35); amt_dep = np.minimum(amt_dep, 0.35)
            amt_ero = np.where(np.isfinite(amt_ero), amt_ero, 0); amt_dep = np.where(np.isfinite(amt_dep), amt_dep, 0)
            sed += amt_ero - amt_dep
            delta = amt_dep - amt_ero
            for oy, ox, ww in ((0, 0, (1 - fy) * (1 - fx)), (1, 0, fy * (1 - fx)), (0, 1, (1 - fy) * fx), (1, 1, fy * fx)):
                np.add.at(Hm, (yi + oy, xi + ox), delta * ww)
            vel = np.minimum(np.sqrt(np.maximum(vel * vel - dh * 1.2, 0.01)), 4.0)
            water *= (1 - evaporate)
            y, x = ny, nx
            if not alive.any():
                break
    return (Hm * res).astype(np.float32)


def build(out, res=4.5, seed=7):
    os.makedirs(out, exist_ok=True)
    g = dict(P.GRID, res=res)
    a = np.arange(g["a0"], g["a1"] + 1e-6, res, dtype=np.float32)
    s = np.arange(g["s0"], g["s1"] + 1e-6, res, dtype=np.float32)
    Agr, Sgr = np.meshgrid(a, s, indexing="ij")
    shape = Agr.shape
    print("[terrain] grid", shape, "res", res)
    nz = Noise(shape, seed)
    px = 1.0 / res
    warp_a = (nz.fbm(900 * px, 4) - 0.5) * 220
    warp_s = (nz.fbm(900 * px, 4) - 0.5) * 220
    Aw, Sw = Agr + warp_a, Sgr + warp_s
    coast = np.array([P.coast_s(v) for v in a], np.float32)[:, None] + (nz.fbm(260 * px, 5) - 0.5) * 34
    hd, ht = P.headland_dist(Agr, Sgr)
    hd = hd + (nz.fbm(180 * px, 5) - 0.5) * 90 + (nz.fbm(60 * px, 4) - 0.5) * 22     # ragged headland coast
    dist_main = Sgr - coast
    dist = np.maximum(dist_main, hd)                      # > 0 on land
    on_head = hd > dist_main

    # ---- the mountains: a front rising from s ~ 400, with spurs toward the city and canyons between them
    spur = np.sin(Agr / 230.0 + 3.0 * nz.fbm(1400 * px, 3)) * (0.6 + 0.4 * nz.fbm(700 * px, 3))
    Sm = Sw + 120.0 * spur
    # Santa Monica Mountains / Hollywood Hills proportions: foothills 150-250 m within ~1 km of the city edge,
    # main ridges 500-750 m some 3 km back, higher ranges far behind
    front = smoothstep(340, 3400, Sm)
    big = nz.fbm(2400 * px, 5)
    rid = nz.ridged(700 * px, 7, aniso=(0.55, 1.6))      # ridges elongated across the front (toward the sea)
    rid2 = nz.ridged(260 * px, 6)
    far = smoothstep(3000, 5000, Agr) * smoothstep(-400, 1500, Sm)
    Hm = front ** 1.15 * (430 + 300 * big) + smoothstep(340, 1400, Sm) * (150 * rid + 55 * rid2) + far * (300 + 260 * big)
    foot = smoothstep(300, 520, Sm) * (1 - smoothstep(340, 1400, Sm)) * (14 + 24 * nz.fbm(300 * px, 5))
    Hm = Hm + foot

    # ---- the headland: a long plateau rising toward its tip, with layered sea cliffs all round
    plateau = P.HEADLAND["plateau"] * (0.55 + 0.45 * ht) * (0.85 + 0.3 * nz.fbm(500 * px, 5)) \
        + 30 * nz.ridged(220 * px, 5) + 22 * (nz.fbm(90 * px, 4) - 0.5)
    Hh = plateau * smoothstep(-240, 25, hd)

    # where the mountains reach the sea: a coastal bluff of at most ~35 m, the slopes rising behind it (Malibu)
    Hm = np.minimum(Hm, 35.0 + 0.55 * np.maximum(dist_main, 0) + 10 * nz.fbm(120 * px, 4))
    H = np.where(on_head, Hh, Hm)
    # ---- sea cliffs where high ground meets the water; elsewhere a revetment or a beach
    cliffness = np.clip((H - 8) / 40, 0, 1)
    edge = smoothstep(0, 20 + 30 * (1 - cliffness), dist)
    layer = 7.5                                           # strata: terrace the cliff band into beds
    terr = np.floor(H / layer) * layer + layer * smoothstep(0.55, 1.0, (H / layer) % 1.0)
    in_cliff = (cliffness > 0.2) & (dist < 110)
    Hland = np.where(in_cliff, 0.5 * H + 0.5 * terr, H)
    beach = (smoothstep(-500, -350, Agr) * (1 - smoothstep(700, 800, Agr))
             + smoothstep(1650, 1800, Agr) * (1 - smoothstep(2150, 2300, Agr))) * (~on_head)
    low_shore = np.where(beach > 0.5, P.SEA + 0.6 + (0 - P.SEA - 0.6) * smoothstep(0, 80, dist),
                         P.SEA + 1.5 + (0 - P.SEA - 1.5) * smoothstep(0, 9, dist))
    Hland = np.where(cliffness > 0.05, P.SEA + (Hland - P.SEA) * edge, np.minimum(Hland, 0) + np.maximum(Hland, 0) * edge)
    Hland = np.where(cliffness > 0.05, Hland, np.minimum(Hland, low_shore) * (H < 1) + Hland * (H >= 1))
    floor = P.SEA - np.minimum(48.0, 2.0 + np.maximum(-dist, 0) * 0.09) + (nz.fbm(200 * px, 4) - 0.5) * 3
    H = np.where(dist > 0, Hland, floor).astype(np.float32)

    # ---- erosion on the mountains and the headland
    emask = np.clip((H - 12) / 60, 0, 1) * (dist > 30)
    emask = ndimage.gaussian_filter(emask.astype(np.float32), 3)
    t_before = H.copy()
    H = erode(H, emask, res, drops=220_000, steps=56, seed=seed + 1)
    H = np.where(emask > 0.02, H, t_before)
    print("[terrain] erosion: mean |dz|", float(np.abs(H - t_before)[emask > 0.3].mean()))

    # ---- the city plain: flat where the plan puts the city (smooth transition into the foothills)
    city = (smoothstep(-760, -640, Agr) * (1 - smoothstep(1450, 1600, Agr)) * (1 - smoothstep(390, 470, Sgr))
            * (dist > 12) * (~on_head))
    city = ndimage.gaussian_filter(city.astype(np.float32), 4)
    H = H * (1 - city) + np.minimum(H, 0.0) * city

    # ---- hillside roads along contours, graded, and house pads
    roads, pads, walls = grade_roads(H, a, s, res, nz)
    H = roads.pop("_H")

    # vegetation cover (0..1): patchy chaparral on the hills, none on the city plain, roads, pads, beach or cliffs
    gy, gx = np.gradient(H, res)
    slope = np.degrees(np.arctan(np.hypot(gx, gy)))
    patch = nz.fbm(240 * px, 5)
    cover = np.clip(0.62 + 1.3 * (patch - 0.45), 0, 1) * smoothstep(1.5, 6.0, H) * (1 - smoothstep(36, 46, slope))
    keep = np.zeros(H.shape, bool)
    for rd in roads["list"]:
        q = np.array(rd["pts"])
        r_ = ((q[:, 0] - a[0]) / res).astype(int); c_ = ((q[:, 1] - s[0]) / res).astype(int)
        for dr in range(-1, 2):
            for dc in range(-1, 2):
                keep[np.clip(r_ + dr, 0, H.shape[0] - 1), np.clip(c_ + dc, 0, H.shape[1] - 1)] = True
    for pd in pads:
        r_, c_ = int((pd["a"] - a[0]) / res), int((pd["s"] - s[0]) / res)
        k = int(14 / res)
        keep[max(r_ - k, 0):r_ + k + 1, max(c_ - k, 0):c_ + k + 1] = True
    cover[keep] = 0
    cover = ndimage.gaussian_filter(cover, 0.8)
    Image.fromarray((np.flipud(np.clip(cover, 0, 1)) * 255).astype(np.uint8)).save(os.path.join(out, "cover.png"))
    np.save(os.path.join(out, "height.npy"), H.astype(np.float32))
    json.dump(roads["list"], open(os.path.join(out, "roads.json"), "w"))
    json.dump(pads, open(os.path.join(out, "pads.json"), "w"))
    json.dump(walls, open(os.path.join(out, "walls.json"), "w"))
    depth = np.clip((P.SEA - H) / 60.0, 0, 1)
    Image.fromarray((np.flipud(depth) * 65535).astype(np.uint16)).save(os.path.join(out, "water_depth.png"))
    meta = dict(grid=g, shape=list(H.shape), sea=P.SEA, zmin=float(H.min()), zmax=float(H.max()),
                roads=len(roads["list"]), pads=len(pads))
    json.dump(meta, open(os.path.join(out, "terrain_meta.json"), "w"), indent=1)
    print("[terrain]", meta)


def grade_roads(H, a, s, res, nz):
    """Contour roads in the residential mountains; cut/fill grading; retaining walls; house pads."""
    import contourpy
    sm = ndimage.gaussian_filter(H, 6)
    ra0, ra1 = P.RESIDENTIAL["a"]
    rs0, rs1 = P.RESIDENTIAL["s"]
    gen = contourpy.contour_generator(z=sm, name="serial")
    levels = [24, 48, 76, 108, 144, 184, 228, 276]
    road_list, pads, walls = [], [], []
    Hg = H.copy()
    rng = np.random.default_rng(11)
    half = 4.0
    for lv in levels:
        for line in gen.lines(lv):
            ia, js = line[:, 0], line[:, 1]   # contourpy returns (x=col, y=row)
            pa = np.interp(js, np.arange(len(a)), a)
            ps = np.interp(ia, np.arange(len(s)), s)
            keep = (pa > ra0) & (pa < ra1) & (ps > rs0) & (ps < rs1)
            # split into runs inside the zone
            idx = np.nonzero(keep)[0]
            if len(idx) < 2:
                continue
            runs = np.split(idx, np.nonzero(np.diff(idx) > 1)[0] + 1)
            for r in runs:
                pts = np.stack([pa[r], ps[r]], 1)
                if len(pts) < 4:
                    continue
                seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
                L = seg.sum()
                if L < 380:
                    continue
                cum = np.concatenate([[0], np.cumsum(seg)])
                t = np.arange(0, L, 6.0)
                q = np.stack([np.interp(t, cum, pts[:, 0]), np.interp(t, cum, pts[:, 1])], 1)
                q = ndimage.gaussian_filter1d(q, 3, axis=0, mode="nearest")
                road_list.append(dict(level=lv, pts=q.round(2).tolist()))
    # grade: rasterise each road as a band and set the ground to the road level (cut and fill), with shoulders
    ai = lambda v: (v - a[0]) / res
    si = lambda v: (v - s[0]) / res
    target = np.full(H.shape, np.nan, np.float32)
    wgt = np.zeros(H.shape, np.float32)
    for rd in road_list:
        q = np.array(rd["pts"])
        for (qa, qs) in q:
            r0, c0 = int(round(ai(qa))), int(round(si(qs)))
            rad = int(math.ceil((half + 10) / res))
            r1, r2 = max(r0 - rad, 0), min(r0 + rad + 1, H.shape[0])
            c1, c2 = max(c0 - rad, 0), min(c0 + rad + 1, H.shape[1])
            rr, cc = np.meshgrid(np.arange(r1, r2), np.arange(c1, c2), indexing="ij")
            d = np.hypot((rr - ai(qa)) * res, (cc - si(qs)) * res)
            w = np.clip(1 - (d - half) / 10.0, 0, 1)
            better = w > wgt[r1:r2, c1:c2]
            wgt[r1:r2, c1:c2] = np.where(better, w, wgt[r1:r2, c1:c2])
            target[r1:r2, c1:c2] = np.where(better, rd["level"], target[r1:r2, c1:c2])
        # retaining walls on the uphill side where the cut is deep
        T = np.gradient(q, axis=0)
        T /= np.linalg.norm(T, axis=1, keepdims=True) + 1e-9
        Nn = np.stack([-T[:, 1], T[:, 0]], 1)
        seg_wall = []
        for (qa, qs), n in zip(q, Nn):
            hp = sample(H, ai(qa + n[0] * 9), si(qs + n[1] * 9))
            hm = sample(H, ai(qa - n[0] * 9), si(qs - n[1] * 9))
            up = n if hp > hm else -n
            cut = max(hp, hm) - rd["level"]
            if cut > 2.2:
                seg_wall.append([qa + up[0] * (half + 1.0), qs + up[1] * (half + 1.0), float(min(cut, 7.5))])
            elif len(seg_wall) > 3:
                walls.append(dict(level=rd["level"], pts=seg_wall)); seg_wall = []
            else:
                seg_wall = []
        if len(seg_wall) > 3:
            walls.append(dict(level=rd["level"], pts=seg_wall))
        # house pads every ~48-70 m, downhill and uphill sides
        dist_acc = rng.uniform(10, 40)
        for k in range(1, len(q) - 1):
            dist_acc += 6.0
            if dist_acc < rng.uniform(48, 72):
                continue
            dist_acc = 0.0
            qa, qs = q[k]
            n = Nn[k]
            hp = sample(H, ai(qa + n[0] * 20), si(qs + n[1] * 20))
            hm = sample(H, ai(qa - n[0] * 20), si(qs - n[1] * 20))
            down = -n if hp > hm else n
            side = 1 if rng.random() < 0.7 else -1                      # mostly on the view (downhill) side
            off = 22.0 if side > 0 else 21.0
            c = np.array([qa, qs]) + down * off * side
            z = rd["level"] - 3.5 if side > 0 else rd["level"] + 4.0
            face = down                                                 # the house faces downhill (the view)
            pads.append(dict(a=float(c[0]), s=float(c[1]), z=float(z), face=[float(face[0]), float(face[1])],
                             road=[float(qa), float(qs)], side=side))
    # apply road grading
    m = ~np.isnan(target)
    Hg[m] = Hg[m] * (1 - wgt[m]) + target[m] * wgt[m]
    # pads: flatten 30 x 24 m, oriented to the face direction, with soft edges
    for pd in pads:
        r0, c0 = ai(pd["a"]), si(pd["s"])
        rad = int(26 / res)
        r1, r2 = max(int(r0) - rad, 0), min(int(r0) + rad + 1, H.shape[0])
        c1, c2 = max(int(c0) - rad, 0), min(int(c0) + rad + 1, H.shape[1])
        rr, cc = np.meshgrid(np.arange(r1, r2), np.arange(c1, c2), indexing="ij")
        da, ds = (rr - r0) * res, (cc - c0) * res
        f = np.array(pd["face"])
        along = da * f[1] - ds * f[0]
        across = da * f[0] + ds * f[1]
        w = np.clip(1 - np.maximum(np.abs(along) - 15, 0) / 7, 0, 1) * np.clip(1 - np.maximum(np.abs(across) - 12, 0) / 7, 0, 1)
        Hg[r1:r2, c1:c2] = Hg[r1:r2, c1:c2] * (1 - w) + pd["z"] * w
    return dict(list=road_list, _H=Hg), pads, walls


def sample(H, r, c):
    r = float(np.clip(r, 0, H.shape[0] - 1.001)); c = float(np.clip(c, 0, H.shape[1] - 1.001))
    r0, c0 = int(r), int(c)
    fr, fc = r - r0, c - c0
    return float(H[r0, c0] * (1 - fr) * (1 - fc) + H[r0 + 1, c0] * fr * (1 - fc) + H[r0, c0 + 1] * (1 - fr) * fc
                 + H[r0 + 1, c0 + 1] * fr * fc)


if __name__ == "__main__":
    args = sys.argv[1:]
    res = float(args[args.index("--res") + 1]) if "--res" in args else 4.5
    seed = int(args[args.index("--seed") + 1]) if "--seed" in args else 7
    build(args[0], res, seed)
