"""
PARALLAX — downtown skyscraper set (12 towers × near/far LOD).

Run with the Blender `bpy` module:
    GLTF_TRANSFORM=.../gltf-transform python tools/blender/towers.py [--only T01,T05] [--lod near,far]
    python tools/blender/towers.py --preview OUTDIR      # Cycles review renders (not shipped)

Writes app/public/models/downtown/<id>_<lod>.glb and manifest.json.
Every tower: origin at the centre of its footprint at ground level, entrance façade facing -Y, double-height
(or taller) glass_clear lobby with a lit interior, entrance canopy, soffit light line. Curtain walls are
plain glass_interior planes with developed metre UVs (u along the façade, v = height; floors every 4 m),
so the app's interior-mapping shader supplies rooms, slabs and mullions; only what reads in silhouette or
at street level is modelled.
"""
from __future__ import annotations

import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402,F401
import pxkit as px  # noqa: E402
from pxarch import (  # noqa: E402
    Builder, at_param, bbox, chamfer_rect, circle, edge_samples, lobby, notched_rect, offset, process_lod, rect,
    rounded_rect, smoothstep, superellipse, vertex_normals, xform,
)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "app", "public", "models", "downtown")
PI = math.pi


def rot_pts(pts, a):
    return xform(pts, rot=a)


# ============================================================================= T01 — Faceted Spire, 420 m


def t01(B: Builder, near: bool):
    ZB = 372.0

    def prm(z):
        t = min(max((z - 12) / (ZB - 12), 0.0), 1.0)
        return 29.0 - 12.5 * t, 3.0 + 2.0 * t, 1.2 + 2.6 * t  # half width, corner notch, façade fold

    def ring(w, n, b):
        side = [(-w + n, -w), (0.0, -w - b), (w - n, -w), (w - n, -w + n)]
        pts = []
        for k in range(4):
            pts += rot_pts(side, k * PI / 2)
        return pts

    def R(z):
        return ring(*prm(z))

    def Rc(z):  # crown: facets close in towards the spire
        t = (z - 376) / 22.0
        return ring(16.5 - 8.5 * t ** 1.15, 5.0 - 2.4 * t, 3.8 - 2.4 * t)

    rec = 1.6
    L = [(12, R(12)), (132, R(132)), (132, offset(R(132), -rec)), (140, offset(R(140), -rec)), (140, R(140)),
         (264, R(264)), (264, offset(R(264), -rec)), (272, offset(R(272), -rec)), (272, R(272)),
         (372, R(372)), (372, offset(R(372), -1.2)), (374.4, offset(R(374.4), -1.2)), (374.4, R(376)),
         (376, Rc(376)), (388, Rc(388)), (398, Rc(398))]
    kinds = ["glass", "ledge", "recess", "soffit", "glass", "ledge", "recess", "soffit", "glass", "ledge", "halo", "soffit",
             "crownbase", "crown", "crown"]

    def role(j, i):
        k = kinds[j]
        facet = (i % 4) < 2
        if k == "glass":
            return "glass_interior" if facet else "glass_dark"
        if k in ("ledge", "soffit"):
            return "metal_dark"
        if k == "recess":
            return "glass_dark"
        if k == "halo":
            return "light_warm"
        if k == "crownbase":
            return "metal_silver_panel"
        return "glass_dark" if facet else "light_warm"  # crown: dark faceted glass, lit re-entrant corners

    B.stack(L, role, top="metal_dark")
    # fold blades: one continuous silver blade on each façade crease, 12 → 372 m (the crease is a straight line)
    for k in range(4):
        a = k * PI / 2
        (x0, y0), = rot_pts([(0.0, -prm(12)[0] - prm(12)[2])], a)
        (x1, y1), = rot_pts([(0.0, -prm(ZB)[0] - prm(ZB)[2])], a)
        nx, ny = math.sin(a), -math.cos(a)
        B.beam((x0 + nx * 0.45, y0 + ny * 0.45, 12.0), (x1 + nx * 0.45, y1 + ny * 0.45, ZB), 0.6, 1.3, (nx, ny, 0),
               "metal_silver_panel", flat=not near)
        # crown continuation of the blade
        (cx0, cy0), = rot_pts([(0.0, -16.5 - 3.8)], a)
        (cx1, cy1), = rot_pts([(0.0, -8.0 - 1.4)], a)
        B.beam((cx0 + nx * 0.3, cy0 + ny * 0.3, 376.0), (cx1 + nx * 0.3, cy1 + ny * 0.3, 398.0), 0.5, 0.9, (nx, ny, 0),
               "metal_silver_panel", flat=not near)
    # spire on a collar
    B.prism(rot_pts(rect(9, 9), PI / 4), 398, 400.5, "metal_dark", top="metal_dark")
    sp = [(400.5, 4.6), (410, 2.6), (418.6, 0.55)]
    B.stack([(z, rot_pts(rect(s, s), PI / 4)) for z, s in sp], "metal_silver_panel", developed_uv=False)
    B.prism(rot_pts(rect(0.55, 0.55), PI / 4), 418.6, 420.0, "light_warm", top="light_warm")
    lobby(B, R(12), near, h=12.0, recess=3.5, canopy_w=16, canopy_d=6, canopy_z=6.5, core=0.34)
    return dict(name="Faceted Spire", height_m=420, roofProfile="faceted crown with lit re-entrant corners and spire",
                notes="Obelisk taper 60→37 m, each façade folded on a silver crease blade; notched corners in dark glass; "
                      "two recessed outrigger reveals; 2.4 m warm halo band under a dark faceted crown; 22 m spire. "
                      "Triple-height (12 m) lobby.")


# ============================================================================= T02 / T03 — Twin Lanterns


def twin(B: Builder, near: bool, H: float, side: float, lan: float, flip: float):
    seg = 4 if near else 2
    base = rounded_rect(side, side, 5.5, seg)
    step_z = round(H * 0.58 / 4) * 4
    upper = offset(base, -1.4)
    reveal = offset(base, -2.6)
    zt = H - lan - 4  # transfer band under the lantern
    # shaft
    B.stack([(8, base), (step_z, base)], "glass_interior", smooth=True)
    B.annulus(base, reveal, step_z, "metal_alu")
    B.prism(reveal, step_z, step_z + 4, "glass_dark")
    B.annulus(upper, reveal, step_z + 4, "metal_alu", up=False)
    B.annulus(offset(upper, -0.2), offset(upper, -0.5), step_z + 3.98, "light_warm", up=False)
    B.stack([(step_z + 4, upper), (zt, upper)], "glass_interior", smooth=True)
    # fins on the flat faces
    if near:
        for r_, z0, z1 in ((base, 8, step_z), (upper, step_z + 4, zt)):
            for (x, y, tx, ty, nx, ny, _) in edge_samples(r_, 3.0, margin=0.0, min_len=8.0):
                B.obox(x + nx * 0.35, y + ny * 0.35, z0, z1, nx, ny, 0.7, 0.24, "metal_alu", top=True, bottom=True)
    # transfer band
    B.prism(offset(upper, 0.4), zt, zt + 4, "metal_alu", bottom=None)
    B.annulus(offset(upper, 0.4), upper, zt, "metal_alu", up=False)
    # lantern
    lr = offset(upper, -0.3)
    z0, z1 = zt + 4, H - 1.8
    B.poly([(x, y, z0) for x, y in offset(upper, 0.4)], "travertine")
    B.prism(lr, z0, z1, "glass_clear")
    if near:
        for (x, y, tx, ty, nx, ny, _) in edge_samples(lr, 4.5, ends=True):
            B.obox(x + nx * 0.1, y + ny * 0.1, z0, z1, nx, ny, 0.45, 0.22, "metal_alu", top=False)
        for zz in (z0 + (z1 - z0) / 3, z0 + 2 * (z1 - z0) / 3):
            B.band(lr, zz - 0.2, zz + 0.2, 0.35, "metal_alu")
    # roof with halo under the overhang
    B.prism(offset(upper, 0.8), z1, H, "metal_alu", top="metal_alu")
    B.annulus(offset(upper, 0.8), lr, z1, "metal_alu", up=False)
    B.annulus(offset(upper, 0.6), offset(upper, 0.3), z1 - 0.02, "light_warm", up=False)
    B.poly([(x, y, z1 - 0.01) for x, y in reversed(lr)], "metal_alu")  # lantern ceiling
    B.annulus(offset(lr, -1.2), offset(lr, -1.6), z1 - 0.06, "light_warm", up=False)  # cove glow inside
    # garden: planters, trees, uplights
    bed = offset(lr, -2.2)
    B.prism(bed, z0, z0 + 0.9, "travertine")
    B.poly([(x, y, z0 + 0.9) for x, y in bed], "planting_soil")
    s = side / 32.0
    trees = [(-7, -6, 13, 4.6), (6, -8, 11, 4.0), (8, 5, 14, 5.0), (-6, 8, 10, 3.8), (0, 0, 16, 5.4)]
    if not near:
        trees = trees[2:]
    for (tx, ty, th, cr) in trees:
        tx, ty = tx * s * flip, ty * s
        th = min(th, (z1 - z0) - 6)
        if near:
            B.column(tx, ty, z0 + 0.9, z0 + th - cr * 0.5, 0.3, 0.18, "metal_dark", seg=6)
            B.box(tx, ty, z0 + 0.91, 1.0, 1.0, 0.04, "light_warm", top=True, bottom=False)
        B.blob(tx, ty, z0 + th, cr, cr * 0.8, "lawn", subdiv=1 if near else 0)
        if near:
            B.blob(tx + 2.2, ty - 1.6, z0 + th - 2.6, cr * 0.6, cr * 0.5, "lawn", subdiv=1)
    lobby(B, base, near, recess=2.6, canopy_w=10, canopy_d=4.5)


def t02(B, near):
    twin(B, near, 260.0, 32.0, 34.0, 1.0)
    return dict(name="Lantern Twin North", height_m=260, roofProfile="glass lantern with sky garden",
                notes="Soft-cornered 32 m shaft with aluminium fins, recessed reveal at 60% height, aluminium transfer band "
                      "and a 34 m glass_clear lantern holding a garden (lawn crowns, planting_soil beds, warm cove light, "
                      "halo under the roof overhang). Twin of T03.")


def t03(B, near):
    twin(B, near, 230.0, 30.0, 30.0, -1.0)
    return dict(name="Lantern Twin South", height_m=230, roofProfile="glass lantern with sky garden",
                notes="Shorter, slimmer twin of T02 (30 m shaft, 30 m lantern, garden mirrored).")


# ============================================================================= T04 — Shifted Stack, 300 m


def t04(B: Builder, near: bool):
    blocks = [(8, 72, 52, 40, 0, 0), (84, 140, 46, 38, 5, 3), (152, 208, 44, 36, -5, -2), (220, 268, 40, 34, 4, -3)]
    crown = (280, 300, 28, 26, -2, 3)
    rings = []
    for i, (z0, z1, w, d, dx, dy) in enumerate(blocks):
        r = chamfer_rect(w, d, 2.0, dx, dy)
        rings.append(r)
        B.stack([(z0, r), (z1, r)], "glass_interior")
        B.band(r, z1 - 1.2, z1, 0.4, "metal_alu", bottom=True, top=False)
        B.poly([(x, y, z1) for x, y in offset(r, 0.4)], "travertine")  # terrace deck
        B.band(r, z0, z0 + 1.0, 0.4, "metal_alu", top=False, bottom=False)
        if i > 0:
            B.annulus(offset(r, 0.4), r, z0, "metal_alu", up=False)
            B.poly([(x, y, z0) for x, y in reversed(r)], "metal_alu")
            B.annulus(offset(r, -1.8), offset(r, -2.2), z0 - 0.02, "light_warm", up=False)
    gardens = [(blocks[i][1], blocks[i + 1][0], rings[i], rings[i + 1]) for i in range(3)]
    cr = chamfer_rect(crown[2], crown[3], 1.5, crown[4], crown[5])
    gardens.append((blocks[3][1], crown[0], rings[3], cr))
    for (za, zb, lo, up) in gardens:
        ax0, ay0, ax1, ay1 = bbox(lo)
        bx0, by0, bx1, by1 = bbox(up)
        ox0, oy0, ox1, oy1 = max(ax0, bx0), max(ay0, by0), min(ax1, bx1), min(ay1, by1)
        cx, cy = (ox0 + ox1) / 2, (oy0 + oy1) / 2
        B.prism(rounded_rect(14, 12, 2.0, 2 if near else 1, cx, cy), za, zb, "concrete_cast")
        for sx in (-1, 1):
            for sy in (-1, 1):
                B.column(cx + sx * ((ox1 - ox0) / 2 - 4), cy + sy * ((oy1 - oy0) / 2 - 4), za, zb, 0.85, 0.85, "concrete_cast",
                         seg=12 if near else 6)
        if near:
            B.prism(offset(lo, -0.25), za, za + 1.2, "glass_clear")
            inner = offset(lo, -3.2)
            for k in range(len(inner)):
                (x0, y0), (x1, y1) = inner[k], inner[(k + 1) % len(inner)]
                L = math.dist((x0, y0), (x1, y1))
                if L < 6:
                    continue
                ax, ay = (x1 - x0) / L, (y1 - y0) / L
                mx, my = (x0 + x1) / 2, (y0 + y1) / 2
                B.obox(mx, my, za, za + 0.9, ax, ay, L - 3, 2.4, "travertine", top=False)
                bx, by = -ay, ax
                B.poly([(mx + ax * a * (L - 3.4) / 2 + bx * b * 1.0, my + ay * a * (L - 3.4) / 2 + by * b * 1.0, za + 0.85)
                        for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))], "planting_soil")
            for (x, y, tx, ty, nx, ny, _) in edge_samples(inner, 7.5, margin=2.0, min_len=6):
                h = 5.5 + 2.5 * math.sin(x * 1.7 + y * 0.9)
                B.column(x, y, za + 0.9, za + h - 1.5, 0.25, 0.16, "metal_dark", seg=5)
                B.blob(x, y, za + h, 3.0, 2.4, "lawn", subdiv=1)
        else:
            for (x, y, tx, ty, nx, ny, _) in edge_samples(offset(lo, -3.2), 16.0, min_len=12):
                B.blob(x, y, za + 6, 3.4, 2.8, "lawn", subdiv=0)
    # crown: finely louvred screen around a dark core
    z0, z1 = crown[0], crown[1]
    B.prism(cr, z0, z1 - 1.6, "glass_dark")
    B.prism(offset(cr, 0.9), z1 - 1.6, z1, "metal_alu", top="metal_alu", bottom=None)
    B.annulus(offset(cr, 0.9), cr, z1 - 1.6, "metal_alu", up=False)
    B.annulus(offset(cr, 0.7), offset(cr, 0.45), z1 - 1.62, "light_warm", up=False)
    for (x, y, tx, ty, nx, ny, _) in edge_samples(cr, 1.4 if near else 3.2, min_len=4):
        B.obox(x + nx * 0.35, y + ny * 0.35, z0, z1 - 1.6, nx, ny, 0.7, 0.18, "metal_silver_panel", top=False)
    lobby(B, rings[0], near, recess=3.0, canopy_w=14, canopy_d=5.5)
    return dict(name="Shifted Stack", height_m=300, roofProfile="louvred crown box over a sky garden",
                notes="Four chamfered glass blocks shifted alternately in x/y, separated by 12 m sky gardens (concrete core, "
                      "columns, planters, tree crowns, glass balustrade); block soffits carry a warm light line; "
                      "aluminium edge frames; finely louvred silver crown.")


# ============================================================================= T05 — Bronze Rib Ellipse, 240 m


def t05(B: Builder, near: bool):
    N = 56 if near else 28
    TOP = 214.0
    base = superellipse(24.0, 16.5, 2.6, N)

    def s(z):
        return 1.0 - 0.16 * smoothstep(90.0, TOP, z)

    zs = [8.0] + ([float(z) for z in range(96, 214, 10)] if near else [120.0, 170.0]) + [TOP]
    B.stack([(z, xform(base, s(z))) for z in zs], "glass_interior", top="metal_dark", smooth=True)
    # roof halo washing the rib screen
    rt = xform(base, s(TOP))
    B.annulus(offset(rt, -0.6), offset(rt, -1.1), TOP + 0.02, "light_warm")
    B.prism(xform(base, s(TOP) * 0.55), TOP, TOP + 5, "metal_dark", top="metal_dark")
    # ribs: run to the ground as a colonnade, rise above the roof in a soft arch
    rz = [0.0] + zs
    ymax = max(abs(base[i][1] + base[(i + 1) % N][1]) / 2 for i in range(N))
    for i in range(N):
        i2 = (i + 1) % N
        x0, y0 = (base[i][0] + base[i2][0]) / 2, (base[i][1] + base[i2][1]) / 2
        f = abs(y0) / ymax
        ztop = 216.0 + 24.0 * f ** 2
        levels = rz + [ztop]
        if y0 < 0 and abs(x0) < 6.8:
            levels = levels[1:]  # ribs over the entrance spring from the soffit
        rings = []
        for z in levels:
            r = xform(base, s(min(max(z, 8.0), TOP)))
            (ax_, ay_), (bx_, by_) = r[i], r[i2]
            L = math.hypot(bx_ - ax_, by_ - ay_)
            tx, ty = (bx_ - ax_) / L, (by_ - ay_) / L  # ribs sit mid-panel, clear of the glass vertices
            nx, ny = ty, -tx
            px_, py_ = (ax_ + bx_) / 2, (ay_ + by_) / 2
            dep = 1.5 - 0.6 * min(z, TOP) / TOP
            sec = [(-0.25, -0.2), (-0.25, dep), (0.25, dep), (0.25, -0.2)]
            pts = [(px_ + tx * a + nx * b, py_ + ty * a + ny * b, z) for a, b in sec]
            rings.append(pts)
        # make each section CCW seen from above
        ring2 = [(p[0], p[1]) for p in rings[0]]
        if sum(ring2[k][0] * ring2[(k + 1) % 4][1] - ring2[(k + 1) % 4][0] * ring2[k][1] for k in range(4)) < 0:
            rings = [list(reversed(r)) for r in rings]
        B.loft(rings, "metal_bronze", cap_top="metal_bronze", developed_uv=False)
    lobby(B, base, near, recess=3.2, canopy_w=11, canopy_d=5)
    return dict(name="Bronze Rib Ellipse", height_m=240, roofProfile="arched crest of bronze ribs",
                notes="Superelliptic plan 48×33 m, softly tapering in the upper half; bronze ribs every ~2.3 m (near) "
                      "descend to the street as a colonnade and rise above the roof in an arch peaking mid-façade; "
                      "warm halo on the roof washes the rib screen.")


# ============================================================================= T06 — Diagrid, 210 m


def t06(B: Builder, near: bool):
    TOP = 196.0

    def S(z):
        return 44.0 - 10.0 * z / TOP

    seg = 3 if near else 1

    def ring(z, out=0.0):
        r = rounded_rect(S(z), S(z), 8.0 * S(z) / 44.0, seg)
        return offset(r, out) if out else r

    B.stack([(8, ring(8)), (TOP, ring(TOP))], "glass_interior", top="metal_dark", smooth=near)
    B.box(0, 2, TOP, 18, 16, 5.5, "metal_dark", bottom=False)
    B.annulus(offset(ring(TOP), -0.8), offset(ring(TOP), -1.4), TOP + 0.02, "light_warm")
    # diagrid
    NB, DZ, OUT = 16, 15.0, 1.7
    rows = [j * DZ for j in range(15)]  # 0 … 210
    r0 = ring(0.0)
    P = sum(math.dist(r0[k], r0[(k + 1) % len(r0)]) for k in range(len(r0)))
    front_len = math.dist(r0[-1], r0[0])
    tf = (P - front_len / 2) / P
    phase = tf - 0.5 / NB

    def node(i, j):
        z = rows[j]
        t = phase + (i + 0.5 * (j % 2)) / NB
        (x, y), _, (nx, ny) = at_param(ring(z, OUT), t)
        return (x, y, z), (nx, ny)

    for j in range(len(rows) - 1):
        for i in range(NB):
            (p, n0) = node(i, j)
            for di in (j % 2, j % 2 - 1):
                (q, n1) = node(i + di, j + 1)
                nrm = (n0[0] + n1[0], n0[1] + n1[1], 0.0)
                B.beam(p, q, 1.0, 1.0, nrm, "metal_dark", caps=False, flat=not near)
    for j, z in enumerate(rows):
        if j == 0:
            continue
        rr = ring(z, OUT)
        if near:
            B.band(offset(rr, -0.5), z - 0.45, z + 0.45, 1.0, "metal_dark")
            if z > TOP:
                B.prism(list(reversed(offset(rr, -0.5))), z - 0.45, z + 0.45, "metal_dark")
            for i in range(NB):
                (p, n0) = node(i, j)
                B.obox(p[0], p[1], z - 0.8, z + 0.8, n0[0], n0[1], 1.6, 1.6, "metal_dark", top=True, bottom=True)
        else:
            B.prism(offset(rr, 0.5), z - 0.5, z + 0.5, "metal_dark", top="metal_dark" if z == rows[-1] else None)
    lobby(B, ring(8), near, recess=3.0, canopy_w=5.6, canopy_d=4.5, canopy_z=4.6)
    return dict(name="Diagrid Lantern", height_m=210, roofProfile="open diagrid lattice crown",
                notes="Rounded-square plan tapering 44→34 m; dark steel diagrid 1.7 m proud of the glass (16 bays, 15 m "
                      "nodes) springs from the street (apex over the entrance) and continues 14 m above the roof as an "
                      "open lattice crown lit by a warm roof halo.")


# ============================================================================= T07 — Terraced Travertine, 180 m


def t07(B: Builder, near: bool):
    tiers = [(0, 64, 50, 40), (64, 112, 42, 34), (112, 144, 34, 28), (144, 164, 26, 22)]
    sp = 4.5 if near else 9.0
    for ti, (z0, z1, w, d) in enumerate(tiers):
        zg = max(z0, 8)
        core = rect(w - 2.0, d - 2.0)
        B.stack([(zg, core), (z1 - 2.4, core)], "glass_interior")
        # parapet / cornice and terrace
        B.prism(rect(w, d), z1 - 2.4, z1, "travertine", top="travertine", bottom=None)
        B.annulus(rect(w, d), core, z1 - 2.4, "travertine", up=False)
        B.annulus(rect(w + 0.4, d + 0.4), rect(w, d), z1 - 1.0, "travertine", up=True)
        B.prism(rect(w + 0.4, d + 0.4), z1 - 1.4, z1 - 1.0, "travertine", bottom=None)
        B.annulus(rect(w + 0.4, d + 0.4), rect(w, d), z1 - 1.4, "travertine", up=False)
        # piers (corner piers heavier)
        pr = rect(w - 1.0, d - 1.0)
        for k in range(4):
            (xa, ya), (xb, yb) = pr[k], pr[(k + 1) % 4]
            L = math.dist((xa, ya), (xb, yb))
            tx, ty = (xb - xa) / L, (yb - ya) / L
            nx, ny = ty, -tx
            nseg = max(1, round(L / sp))
            for m in range(nseg):
                x, y = xa + tx * L * m / nseg, ya + ty * L * m / nseg
                if m == 0:
                    B.obox(x, y, z0, z1 - 2.4, 1, 0, 2.2, 2.2, "travertine", top=False)
                else:
                    zp = 8.0 if (ti == 0 and k == 0 and abs(x) < 5.5) else z0
                    B.obox(x + nx * 0.1, y + ny * 0.1, zp, z1 - 2.4, nx, ny, 1.2, 1.0, "travertine", top=False, bottom=True)
        if ti + 1 < len(tiers):
            nw, nd = tiers[ti + 1][2], tiers[ti + 1][3]
            B.annulus(rect(nw + 1.0, nd + 1.0), rect(nw + 0.6, nd + 0.6), z1 + 0.02, "light_warm")
            # bronze lintel band under each cornice
            B.band(core, z1 - 3.4, z1 - 2.4, 0.3, "metal_bronze", top=False)
    # crown: lit frieze between travertine fins
    z0, z1 = 164.0, 180.0
    cc = rect(16, 14)
    B.annulus(rect(19.0, 17.0), rect(18.6, 16.6), z0 + 0.02, "light_warm")
    B.prism(cc, z0, z1 - 4.4, "glass_dark")
    B.prism(offset(cc, -0.6), z1 - 4.4, z1 - 1.6, "light_warm")
    B.prism(rect(18.4, 16.4), z1 - 1.6, z1, "travertine", top="travertine", bottom=None)
    B.annulus(rect(18.4, 16.4), offset(cc, -0.6), z1 - 1.6, "travertine", up=False)
    for (x, y, tx, ty, nx, ny, _) in edge_samples(cc, 2.0 if near else 4.0):
        B.obox(x + nx * 0.5, y + ny * 0.5, z0, z1 - 1.6, nx, ny, 1.6 if near else 1.4, 0.9, "travertine", top=False)
    B.box(0, -19.5, 6.8, 13.4, 1.0, 1.2, "travertine")  # lintel carrying the piers over the entrance
    lobby(B, rect(48, 38), near, recess=1.6, canopy_w=11, canopy_d=5.0, soffit="travertine")
    return dict(name="Terraced Travertine", height_m=180, roofProfile="stepped setbacks to a lit fin crown",
                notes="Four setback tiers (50×40 → 26×22 m) of continuous travertine piers over recessed glass, heavy "
                      "corner piers, double cornices with bronze lintels, warm light lines at each terrace; crown of "
                      "travertine fins over a glowing frieze. Piers reach the street as a colonnade.")


# ============================================================================= T08 — Twisted Plates, 200 m


def t08(B: Builder, near: bool):
    GTOP = 188.0
    seg = 3 if near else 1
    base = rounded_rect(44, 26, 6.0, seg)

    def th(z):
        return math.radians(45.0) * min(max((z - 8) / (200 - 8), 0.0), 1.0)

    def R(z, out=0.0):
        return xform(offset(base, out) if out else base, rot=th(z))

    step = 4 if near else 8
    zs = [8] + list(range(10, int(GTOP) - 1, step)) + [GTOP]  # glass rings at mid-floor, clear of the plates
    B.stack([(z, R(z)) for z in zs], "glass_interior", top="travertine", smooth=near)
    pz = list(range(12, 197, step)) + [199.5]
    for z in pz:
        r = R(z)
        po = offset(r, 1.3)
        if z <= GTOP:
            if near:
                B.band(r, z - 0.25, z + 0.25, 1.3, "metal_alu")
            else:
                B.prism(po, z - 0.3, z + 0.3, "metal_alu")
                B.annulus(po, r, z - 0.3, "metal_alu", up=False)
        else:
            B.prism(po, z - 0.25, z + 0.25, "metal_alu", top="metal_alu", bottom="metal_alu")
            B.annulus(offset(r, 0.6), offset(r, 0.2), z - 0.27, "light_warm", up=False)
    # open crown: core and slender columns under the last plates
    B.prism(xform(rounded_rect(16, 10, 2.5, seg), rot=th(194)), GTOP, 199.25, "concrete_cast")
    for (x, y) in xform([(-17, -8), (17, -8), (17, 8), (-17, 8), (0, -10), (0, 10)], rot=th(194)):
        B.column(x, y, GTOP, 199.25, 0.45, 0.45, "metal_alu", seg=8 if near else 4, top=False)
    lobby(B, R(8), near, recess=3.0, canopy_w=12, canopy_d=5)
    return dict(name="Twisted Plates", height_m=200, roofProfile="open stack of rotated plates",
                notes="Elongated 44×26 m rounded floor plates rotate 45° over the height; every floor slab projects 1.3 m as "
                      "an aluminium plate (near; every second floor on far); the top three plates are open over a "
                      "concrete core with warm soffit lines.")


# ============================================================================= T09 — Fin Slab, 160 m


def t09(B: Builder, near: bool):
    GT = 132.0
    body = rect(54, 18)
    B.stack([(8, body), (GT, body)], "glass_interior", top="metal_dark")
    B.box(4, 0, GT, 30, 10, 6, "metal_dark", bottom=False)
    # granite gables with a deep glazed slot
    for sx, top in ((-1, 138.0), (1, 160.0)):
        xc = sx * 28.0
        for sy in (-1, 1):
            B.box(xc, sy * 6.2, 0, 2.0, 9.6, top, "granite_dark")
        B.box(xc - sx * 0.3, 0, 0.0, 1.4, 2.8, top - 3.0, "glass_dark", top=True, bottom=False)
        B.box(xc, 0, top - 3.0, 2.0, 2.8, 3.0, "granite_dark", bottom=True)
        B.box(xc + sx * 0.2, 0, top - 3.06, 0.6, 2.4, 0.04, "light_warm", top=False)
    # fin ledge with fin uplights
    for sy in (-1, 1):
        B.box(0, sy * 10.1, 7.4, 54.0, 2.2, 0.6, "metal_alu")
        B.box(0, sy * 10.9, 8.0, 52.0, 0.25, 0.04, "light_warm", bottom=False)
    sp = 2.4 if near else 4.8
    n = int(52 / sp)
    for sy in (-1, 1):
        for k in range(n + 1):
            x = -26.0 + 52.0 * k / n
            a = math.radians(24.0) * math.sin(PI * x / 54.0) * sy
            ax, ay = math.sin(a), -math.cos(a) * sy
            ztop = 135.0 + 24.0 * (x + 27.0) / 54.0
            B.obox(x + ax * 1.0, sy * 9.0 + ay * 1.0, 8.0, ztop, ax, ay, 2.0, 0.45, "metal_alu", top=True, bottom=near)
    lobby(B, body, near, recess=2.4, canopy_w=12, canopy_d=4.0, canopy_z=5.0)
    return dict(name="Fin Slab", height_m=160, roofProfile="monopitch fin screen between granite gables",
                notes="58×22 m slab; deep aluminium fins every 2.4 m (near) sweep ±24° across each long façade and rise "
                      "above the roof in a monopitch screen (136→159 m); blind granite gables with a glazed slot; fin "
                      "uplights on a ledge over the recessed lobby.")


# ============================================================================= T10 — Oblique Cylinder, 190 m


def t10(B: Builder, near: bool):
    R0 = 20.0
    N = 40 if near else 20
    ring = circle(R0, N)
    nrm = vertex_normals(ring)
    ZC = 158.0

    def htop(x):
        return 175.0 - 15.0 * x / R0

    B.stack([(8, ring), (ZC, ring)], "glass_interior", smooth=True)
    seglen = math.dist(ring[0], ring[1])
    hs = [htop(x) for x, y in ring]
    for i in range(N):
        i2 = (i + 1) % N
        (xa, ya), (xb, yb) = ring[i], ring[i2]
        u0, u1 = i * seglen, (i + 1) * seglen
        B.face(B.verts([(xa, ya, ZC), (xb, yb, ZC), (xb, yb, hs[i2]), (xa, ya, hs[i])]), "glass_interior",
               uvs=[(u0, ZC), (u1, ZC), (u1, hs[i2]), (u0, hs[i])], smooth=True)
    top = [(x, y, h) for (x, y), h in zip(ring, hs)]
    B.poly(top, "glass_dark")
    # rim and halo ellipse
    for i in range(N):
        i2 = (i + 1) % N
        p, q = top[i], top[i2]
        nx, ny = (nrm[i][0] + nrm[i2][0]) / 2, (nrm[i][1] + nrm[i2][1]) / 2
        B.beam((p[0] + nx * 0.55, p[1] + ny * 0.55, p[2] - 0.2), (q[0] + nx * 0.55, q[1] + ny * 0.55, q[2] - 0.2),
               0.5, 0.9, (nx, ny, 0.0), "metal_silver_panel", caps=False, flat=not near)
    ho = [(x * (1 - 1.0 / R0), y * (1 - 1.0 / R0), htop(x * (1 - 1.0 / R0)) + 0.03) for x, y in ring]
    hi = [(x * (1 - 1.5 / R0), y * (1 - 1.5 / R0), htop(x * (1 - 1.5 / R0)) + 0.03) for x, y in ring]
    B.loft([ho, hi], "light_warm", developed_uv=False)
    # eccentric sunshade bands (deeper on the -Y side)
    dz = 4 if near else 8
    th = 0.35
    for zb in range(12, 188, dz):
        if zb + th > min(hs) - 1.0 and not any(h - 1.0 > zb + th for h in hs):
            continue
        ok = [zb + th < min(hs[i], hs[(i + 1) % N]) - 1.0 for i in range(N)]
        if not any(ok):
            continue
        dep = [0.9 + 0.9 * max(0.0, -y / R0) ** 1.5 for x, y in ring]
        ib = [(x, y, zb) for x, y in ring]
        ob = [(x + nrm[i][0] * dep[i], y + nrm[i][1] * dep[i], zb) for i, (x, y) in enumerate(ring)]
        ot = [(p[0], p[1], zb + th) for p in ob]
        it = [(p[0], p[1], zb + th) for p in ib]
        for i in range(N):
            if not ok[i]:
                continue
            i2 = (i + 1) % N
            nx, ny = nrm[i]
            B.face_out([ob[i], ob[i2], ot[i2], ot[i]], "metal_silver_panel", (nx, ny, 0))
            B.face_out([ib[i], ib[i2], ob[i2], ob[i]], "metal_silver_panel", (0, 0, -1))
            if near:
                B.face_out([it[i], it[i2], ot[i2], ot[i]], "metal_silver_panel", (0, 0, 1))
            for e, nb in ((i, i - 1), (i2, i2)):
                if not ok[nb % N]:
                    tx, ty = -nrm[e][1], nrm[e][0]
                    sgn = -1 if e == i else 1
                    B.face_out([ib[e], ob[e], ot[e], it[e]], "metal_silver_panel", (tx * sgn, ty * sgn, 0))
    lobby(B, ring, near, recess=3.0, canopy_w=12, canopy_d=5)
    return dict(name="Oblique Cylinder", height_m=190, roofProfile="oblique elliptical cut with lit rim",
                notes="40 m cylinder sliced by an inclined plane (160→190 m, rising to -X); silver sunshade bands every "
                      "floor (near; every second floor on far), eccentric — 1.8 m deep on the -Y side, 0.9 m behind; "
                      "dark glass roof ellipse with a silver rim and a warm halo line.")


# ============================================================================= T11 — Pencil Sail, 280 m


def t11(B: Builder, near: bool):
    W, NT = 22.0, 1.2
    Z0, ZT = 196.0, 280.0

    def bb(z):  # +X / +Y half-extent; the -X and -Y faces stay sheer
        if z <= Z0:
            return 11.0
        u = (z - Z0) / (ZT - Z0)
        return -6.0 + 17.0 * (1 - u * u)

    def R(z):
        b = bb(z)
        return notched_rect(b + 11.0, b + 11.0, NT, (b - 11.0) / 2, (b - 11.0) / 2)

    nk = 12 if near else 4
    zs = [8.0, Z0] + [Z0 + (ZT - 2 - Z0) * k / nk for k in range(1, nk + 1)]

    def role(j, i):
        return "glass_interior" if i in (0, 3, 6, 9) else "glass_dark"

    B.stack([(z, R(z)) for z in zs], role)
    rt = R(ZT - 2)
    B.prism(offset(rt, 0.4), ZT - 2, ZT, "metal_silver_panel", top="metal_silver_panel", bottom=None)
    B.annulus(offset(rt, 0.4), rt, ZT - 2, "metal_silver_panel", up=False)
    B.annulus(offset(rt, 0.3), offset(rt, 0.05), ZT - 2.02, "light_warm", up=False)
    # silver piers on the two sheer faces, each stopping where the sail passes it
    npier = 8 if near else 4
    for k in range(npier):
        s_ = -9.8 + 19.6 * (k + 0.5) / npier
        q = (s_ + 1.8 + 6.0) / 17.0
        zt = ZT - 2 if q <= 0 else (Z0 + (ZT - Z0) * math.sqrt(max(0.0, 1 - q)) if q < 1 else Z0)
        dep = 0.7 if near else 1.2
        B.obox(s_, -W / 2 - 0.45, 8.0, zt, 0, -1, 0.9, dep, "metal_silver_panel", top=True, bottom=near)
        B.obox(-W / 2 - 0.45, s_, 8.0, zt, -1, 0, 0.9, dep, "metal_silver_panel", top=True, bottom=near)
    # silver spine in the receding corner notch
    pts = [(bb(z) - NT * 0.55, bb(z) - NT * 0.55, z) for z in zs]
    for a, b in zip(pts, pts[1:]):
        B.beam(a, b, 0.9, 1.4, (1, 1, 0.0), "metal_silver_panel", caps=False, flat=not near)
    lobby(B, R(8), near, recess=2.0, canopy_w=8, canopy_d=4.0, canopy_z=4.8, core=0.3)
    return dict(name="Pencil Sail", height_m=280, roofProfile="parabolic sail to a thin silver cap",
                notes="22×22 m (1:12.7) shaft with notched dark-glass corners; the -X and -Y faces rise sheer with silver "
                      "piers while above 196 m the +X and +Y faces curve inward in a parabolic sail to a 5×5 m blade, "
                      "so the profile reads from every direction; piers step down with the sail; silver corner spine; "
                      "warm line under the cap.")


# ============================================================================= T12 — Concrete Frame, 170 m


def t12(B: Builder, near: bool):
    GT = 158.0
    body = rect(36, 36)
    B.stack([(8, body), (GT, body)], "glass_interior", top="concrete_cast")
    # penthouse behind the oculus screen
    B.stack([(GT, rect(28, 28)), (168.4, rect(28, 28))], "glass_interior", top="concrete_cast")
    B.annulus(rect(35, 35), rect(33.6, 33.6), GT + 0.02, "light_warm")
    C = 21.0
    stations = [-21.0, -10.5, 0.0, 10.5, 21.0]
    cols = set()
    for v in stations:
        for (x, y) in ((v, -C), (v, C), (-C, v), (C, v)):
            cols.add((round(x, 2), round(y, 2)))

    def csz(z):
        return 2.8 - 1.2 * z / 170.0

    for (x, y) in sorted(cols):
        zz = [0.0, 85.0, 170.0] if near else [0.0, 170.0]
        B.stack([(z, rect(csz(z), csz(z), x, y)) for z in zz], "concrete_cast", top="concrete_cast", developed_uv=False)
    levels = [16.0 + 12.0 * k for k in range(13)] + [170.0]
    for z in levels:
        hb = 1.6 if z < 170 else 1.6
        L = 2 * C + csz(z)
        for (cx, cy, ax, ay) in ((0, -C, 1, 0), (0, C, 1, 0), (-C, 0, 0, 1), (C, 0, 0, 1)):
            B.obox(cx, cy, z - hb, z, ax, ay, L, 1.5, "concrete_cast", top=True, bottom=True)
        if near and z < 165:
            for (x, y) in cols:
                if abs(abs(x) - C) < 0.1 and abs(abs(y) - C) < 0.1:
                    continue
                if abs(abs(y) - C) < 0.1:
                    B.box(x, math.copysign(19.5, y), z - 1.0, 0.9, 3.0, 1.0, "concrete_cast")
                else:
                    B.box(math.copysign(19.5, x), y, z - 1.0, 3.0, 0.9, 1.0, "concrete_cast")
    # oculus panels in the crown (between the 160 and 170 beams)
    za, zb = 160.0, 168.4
    K = 24 if near else 8
    t = 0.6
    for k in range(4):
        a = k * PI / 2
        for m in range(4):
            xa, xb = stations[m], stations[m + 1]
            cx, hw = (xa + xb) / 2, (xb - xa) / 2 - csz(164) / 2
            zc, hh = (za + zb) / 2, (zb - za) / 2
            rad = min(hw, hh) * 0.78
            sq, ci = [], []
            for q in range(K):
                ang = 2 * PI * q / K
                c, s_ = math.cos(ang), math.sin(ang)
                f = 1.0 / max(abs(c) / hw, abs(s_) / hh)
                sq.append((cx + c * f, zc + s_ * f))
                ci.append((cx + c * rad, zc + s_ * rad))

            def P(u, z, d):  # façade-local (u along face, depth d outward) → world, face k
                x, y = u, -C + d
                return (x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a), z)

            out_n = (math.sin(a), -math.cos(a), 0.0)
            for q in range(K):
                q2 = (q + 1) % K
                for d, sgn in ((-t / 2, 1), (t / 2, -1)) if near else ((-t / 2, 1),):
                    pts = [P(sq[q][0], sq[q][1], -d), P(sq[q2][0], sq[q2][1], -d), P(ci[q2][0], ci[q2][1], -d), P(ci[q][0], ci[q][1], -d)]
                    B.face_out(pts, "concrete_cast", tuple(c * sgn for c in out_n))
                # oculus reveal (faces the axis of the opening)
                pts = [P(ci[q][0], ci[q][1], t / 2), P(ci[q2][0], ci[q2][1], t / 2), P(ci[q2][0], ci[q2][1], -t / 2), P(ci[q][0], ci[q][1], -t / 2)]
                mx, mz = (ci[q][0] + ci[q2][0]) / 2 - cx, (ci[q][1] + ci[q2][1]) / 2 - zc
                inward = P(-mx, -mz, 0)
                origin = P(0, 0, 0)
                B.face_out(pts, "concrete_cast", (inward[0] - origin[0], inward[1] - origin[1], inward[2] - origin[2]))
    lobby(B, body, near, recess=1.6, canopy_w=7.0, canopy_d=4.0, canopy_z=5.2, soffit="concrete_cast", entry_x=5.25)
    return dict(name="Concrete Frame", height_m=170, roofProfile="frame crown with circular oculi",
                notes="36 m glass box inside a free-standing cast-concrete exoskeleton (16 tapering columns 2.8→1.6 m, "
                      "ring beams every 3 floors, a 16 m giant order at the street); the crown is a screen of 16 "
                      "concrete panels pierced by oculi in front of a lit penthouse.")


TOWERS = {"T01": t01, "T02": t02, "T03": t03, "T04": t04, "T05": t05, "T06": t06, "T07": t07, "T08": t08, "T09": t09,
          "T10": t10, "T11": t11, "T12": t12}
BUDGET = {"T01": 60000}
FAR_BUDGET = 2500


def build(tid: str, lod: str):
    B = Builder()
    meta = TOWERS[tid](B, lod == "near")
    obj = B.finalize(f"{tid}_{lod}")
    return obj, meta


def body_footprint(obj):
    """Extent of the tower above the street (ignores canopy/plinth)."""
    xs, ys = [], []
    for v in obj.data.vertices:
        if v.co.z > 9.0:
            xs.append(v.co.x)
            ys.append(v.co.y)
    return [round(max(xs) - min(xs), 1), round(max(ys) - min(ys), 1)]


def full_bbox(obj):
    co = [v.co for v in obj.data.vertices]
    return [round(max(c.x for c in co) - min(c.x for c in co), 1), round(max(c.y for c in co) - min(c.y for c in co), 1),
            round(max(c.z for c in co), 2)]


def main(only=None, lods=("near", "far")):
    os.makedirs(OUT, exist_ok=True)
    mpath = os.path.join(OUT, "manifest.json")
    manifest = {}
    if os.path.exists(mpath):
        for e in json.load(open(mpath)):
            manifest[e["id"]] = e
    for tid in (only or TOWERS.keys()):
        entry = manifest.get(tid, {"id": tid, "tris": {}})
        for lod in lods:
            px.reset()
            obj, meta = build(tid, lod)
            base = sum(len(p.vertices) - 2 for p in obj.data.polygons)
            budget = BUDGET.get(tid, 35000) if lod == "near" else FAR_BUDGET
            if base > budget:
                print(f"!! {tid}_{lod}: {base} tris before refinement exceeds {budget}")
            fb, bb = body_footprint(obj), full_bbox(obj)
            st = process_lod(obj, os.path.join(OUT, f"{tid}_{lod}.glb"), lod == "near", budget)
            print(f"{tid}_{lod}: base {base} → {st['tris']} tris (AO edge {st['ao_edge']}), body {fb}, bbox {bb}", flush=True)
            entry.update({k: meta[k] for k in ("name", "height_m", "roofProfile", "notes")})
            entry["footprint_m"] = fb if lod == "near" else entry.get("footprint_m", fb)
            entry["tris"][lod] = st["tris"]
            if lod == "near":
                entry["bbox_m"] = bb
        manifest[tid] = entry
    out = [manifest[k] for k in sorted(manifest)]
    for e in out:
        e.setdefault("files", {"near": f"{e['id']}_near.glb", "far": f"{e['id']}_far.glb"})
    with open(mpath, "w") as f:
        json.dump(out, f, indent=2)
        f.write("\n")


# ============================================================================= preview (review only)


def _preview_materials():
    """Cycles-only stand-in for the app's interior-mapped glazing, driven by the same UV0 metres."""
    m = px.mat("glass_interior")
    nt = m.node_tree
    nt.nodes.clear()
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    uvn = nt.nodes.new("ShaderNodeUVMap")
    uvn.uv_map = "UVMap"
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(uvn.outputs["UV"], sep.inputs[0])

    def math_(op, a, b=None, v=None):
        n = nt.nodes.new("ShaderNodeMath")
        n.operation = op
        for idx, x in enumerate((a, b)):
            if x is None:
                continue
            if isinstance(x, (int, float)):
                n.inputs[idx].default_value = x
            else:
                nt.links.new(x, n.inputs[idx])
        return n.outputs[0]

    u, v = sep.outputs[0], sep.outputs[1]
    room = math_("FLOOR", math_("DIVIDE", u, 4.5))
    flr = math_("FLOOR", math_("DIVIDE", v, 4.0))
    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(room, comb.inputs[0])
    nt.links.new(flr, comb.inputs[1])
    wn = nt.nodes.new("ShaderNodeTexWhiteNoise")
    wn.noise_dimensions = "3D"
    nt.links.new(comb.outputs[0], wn.inputs["Vector"])
    r = wn.outputs["Value"]
    lit = math_("GREATER_THAN", r, 0.62)
    mull = math_("LESS_THAN", math_("FRACT", math_("DIVIDE", u, 1.5)), 0.05)
    slab = math_("LESS_THAN", math_("FRACT", math_("DIVIDE", v, 4.0)), 0.16)
    frame = math_("MAXIMUM", mull, slab)
    strength = math_("MULTIPLY", math_("MULTIPLY", lit, math_("SUBTRACT", 1.0, frame)), math_("ADD", 0.03, math_("MULTIPLY", r, 0.3)))
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (1.0, 0.7, 0.42, 1)
    nt.links.new(strength, em.inputs["Strength"])
    bs = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bs.inputs["Base Color"].default_value = (0.02, 0.025, 0.03, 1)
    bs.inputs["Roughness"].default_value = 0.06
    add = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(bs.outputs[0], add.inputs[0])
    nt.links.new(em.outputs[0], add.inputs[1])
    nt.links.new(add.outputs[0], o.inputs["Surface"])
    lw = px.mat("light_warm").node_tree.nodes.get("Principled BSDF")
    lw.inputs["Emission Strength"].default_value = 6.0


def preview(outdir: str, which=("skyline", "street")):
    order = ["T09", "T07", "T05", "T02", "T03", "T01", "T04", "T11", "T06", "T08", "T10", "T12"]
    hdri = os.path.join(ROOT, "app", "public", "env", "venice_sunset_1k.hdr")
    os.makedirs(outdir, exist_ok=True)
    px.reset()
    pos = {}
    for k, tid in enumerate(order):
        obj, _ = build(tid, "near")
        x = (k - (len(order) - 1) / 2) * 92.0
        y = 40.0 * ((k * 7) % 3 - 1)
        obj.location = (x, y, 0)
        pos[tid] = (x, y)
    ground = px.box("ground", (8000, 8000, 1), (0, 0, -1), "asphalt")
    _preview_materials()
    scn = bpy.context.scene
    scn.cycles.max_bounces = 4
    if "skyline" in which:
        px.preview(os.path.join(outdir, "skyline.png"), (0, -1500, 70), (0, 0, 215), hdri, lens=40, res=(1700, 640), samples=28)
    if "street" in which:
        for tid, front, d in (("T01", 30.2, 24.0), ("T05", 16.5, 22.0), ("T12", 22.4, 20.0), ("T07", 20.0, 20.0)):
            x, y = pos[tid]
            px.preview(os.path.join(outdir, f"street_{tid}.png"), (x - 7, y - front - d, 1.7), (x + 1, y - front + 2, 6.5), hdri,
                       lens=22, res=(1100, 720), samples=24)
    if "detail" in which:
        for tid in order:
            px.reset()
            obj, meta = build(tid, "near")
            px.box("ground", (8000, 8000, 1), (0, 0, -1), "asphalt")
            _preview_materials()
            H = meta["height_m"]
            px.preview(os.path.join(outdir, f"detail_{tid}.png"), (190, -330, H * 0.72), (0, 0, H - 55), hdri, lens=55,
                       res=(520, 640), samples=20)
            px.preview(os.path.join(outdir, f"detailw_{tid}.png"), (-260, 250, H * 0.6), (0, 0, H * 0.5), hdri, lens=24,
                       res=(520, 640), samples=16)
    if "far" in which:
        px.reset()
        for k, tid in enumerate(order):
            obj, _ = build(tid, "far")
            obj.location = ((k - (len(order) - 1) / 2) * 92.0, 40.0 * ((k * 7) % 3 - 1), 0)
        px.box("ground", (8000, 8000, 1), (0, 0, -1), "asphalt")
        _preview_materials()
        px.preview(os.path.join(outdir, "skyline_far.png"), (0, -1500, 70), (0, 0, 215), hdri, lens=40, res=(1700, 640), samples=20)


if __name__ == "__main__":
    args = sys.argv[1:]
    if "--" in args:
        args = args[args.index("--") + 1:]
    if args and args[0] == "--preview":
        preview(args[1], tuple(args[2].split(",")) if len(args) > 2 else ("skyline", "street"))
    else:
        only = None
        lods = ("near", "far")
        if "--only" in args:
            only = args[args.index("--only") + 1].split(",")
        if "--lod" in args:
            lods = tuple(args[args.index("--lod") + 1].split(","))
        main(only, lods)
