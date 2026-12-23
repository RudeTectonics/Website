#!/usr/bin/env python3
"""Enhance the ten architectural studies: line hierarchy, tone, hatching and watercolour, per drawing.

The graphite studies made by sketch.py (packed by pack_study.py) read too light and too even: one weight of
line, patchy hatching, no colour. This re-draws each study over its own registered photograph, keeping
every original stroke where it is, and writes the four web files again, pixel-aligned and the same size:

  1. lines   the original line layer is re-weighted into a hierarchy. It is split into oriented strokes
             (a directional opening every 15 degrees, so crossing lines are not one network); the longest,
             widest strokes, favoured where they meet the sky or a strong edge of the photograph and where
             the drawing is not a dense texture, become the profile weight within a length budget: closed
             into continuous strokes, widened (more toward the foreground), charcoal. The other wide strokes
             (primary) have the paper tooth's beads closed and are darkened; the rest (secondary) darkened
             less; faint construction lines stay hairlines. Fine tertiary linework is added from the
             photograph where the study left the form undescribed (straight edges by line detection, ruled
             with overshoots at the corners; curves from the edges of an edge-preserving smoothing), rendered
             with sketch.py's own graphite stroke model, densest at each drawing's focus.
  2. tone    the photograph's value structure (edge-preserving smoothing, lattices closed into masses,
             value bands with clean edges) rendered as hand-ruled hatching: strokes of varied length,
             tapered, per-line jittered ends, nested densities, a cross-hatch in the deeper bands, a soft
             graphite shading under it; angles, spacing and depth set per study.
  3. washes  transparent watercolour glazes placed from the photograph's regions (sky, glass, landscape,
             roofs, lit interiors, shadow, ground) but painted, not tinted: one pigment per wash, two glazes
             at most, edges warped and dried darker, pigment granulating in the paper's tooth, highlights
             left as paper, washes fading out before the sheet edge. Each study has its own palette.

Outputs per study (into site/public/museum/private/sketches/<study>/, read from private_backup/sketches_orig/<study>/):
  sketch.jpg        the composite drawing, same size as the original (quality 92)
  sketch_wall.jpg   the same at 1536 px on the long side (for the gallery wall)
  layers.png        r = line coverage, g = tone coverage (hatching + shading + the washes' value, so the
                    reveal in the viewer shader drains the colour to graphite instead of losing the depth)
  photo.jpg         left untouched
The paper corner that main.ts's paperOf() samples (24 px at (4, 4)) stays clean paper.

    python3 tools/museum/enhance_drawings.py [STUDY ...] [--debug DIR] [--list]

Run it after backing up the originals once (sketches/<study>/* -> private_backup/sketches_orig/<study>/); it never writes to
sketches_orig. The parameters of each study (its treatment) are in STUDIES below; --list prints them in words.
Deterministic: every random field is seeded from the study name.
"""
import argparse
import math
import os
import sys
import time
import zlib

import cv2
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sketch as SK  # noqa: E402  (paper, graphite stroke model and rasteriser of the original studies)

ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SRC = os.path.join(ROOT, 'private_backup/sketches_orig')     # outside site/public: never built or published
DST = os.path.join(ROOT, 'site/public/museum/private/sketches')

# ----------------------------------------------------------------------------- palette (RGB, 0..1)
# a pigment is its colour at full strength over white paper; washes multiply (glazes darken where they overlap)
PIG = {
    'ivory':      (0.97, 0.93, 0.84),
    'limestone':  (0.84, 0.80, 0.71),
    'graphite':   (0.60, 0.61, 0.64),   # a neutral grey wash (graphite / Payne's grey, very dilute)
    'charcoal':   (0.42, 0.42, 0.45),
    'terracotta': (0.80, 0.52, 0.40),
    'sienna':     (0.74, 0.50, 0.38),
    'olive':      (0.60, 0.62, 0.44),
    'sage':       (0.68, 0.75, 0.64),
    'ochre':      (0.92, 0.76, 0.47),
    'bluegrey':   (0.60, 0.67, 0.76),
    'dusk':       (0.46, 0.49, 0.62),   # indigo-grey
    'teal':       (0.56, 0.69, 0.71),   # glass, blue-green grey
}
INK = {   # line colours (RGB 0..255): charcoal for the primaries, graphite for the rest
    'neutral': ((30, 30, 34), (56, 56, 61)),
    'cool':    ((27, 31, 39), (52, 56, 64)),
    'warm':    ((38, 31, 28), (62, 56, 53)),
}

# ----------------------------------------------------------------------------- the studies
# title / why    the treatment, in words (printed by --list)
# ink            line colour family (INK)
# focus          (x, y, rx, ry) as fractions of the sheet: where added detail and tone are densest
# sky            options for finding the sky in the photograph (off, box, top, blue, marks, smooth ...)
# lines   profile  length budget (image diagonals) of strokes promoted to the heaviest, silhouette weight
#         widen    how much the profile strokes are widened (0..1.5)
#         sec      darkening of the secondary strokes
#         detail   budget of fine ruled lines added from the photograph (image diagonals)
#         curves   budget of fine freehand contours added from the photograph
#         fg       (top, bottom) weight multipliers: lines heavier toward the viewer
# tone    bands    darkness thresholds of the four value bands; caps: the most area each band may cover
#         angles   of the three hatch sets (deg); step: spacing of the densest single set (px at 3072)
#         close    lattice closing (px at 3072); smudge: soft graphite under the hatching
#         keep     share of the original study's hatching kept under the new
# washes  (region, pigment, strength, options) glazes painted in this order (see wash())
STUDIES = {
    'amador_facade': dict(
        title='Dusk curtain wall',
        why='A tall glazed facade at dusk, blue sky in the glass, the lobby lit from within: cool blue-grey glass '
            'glazes graded down the facade, a soft ochre glow in the lobby, and a single terracotta figure as '
            'the accent that gives the scale.',
        ink='cool', focus=(0.5, 0.6, 0.6, 0.55),
        lines=dict(profile=1.6, widen=1.0, sec=1.0, detail=6.0, curves=4.0, fg=(0.9, 1.15)),
        tone=dict(bands=(0.42, 0.58, 0.72, 0.86), caps=(0.36, 0.22, 0.11, 0.05), angles=(72, 162, 27),
                  step=5.8, close=9, smudge=0.15, keep=0.15),
        washes=[
            ('sky', 'bluegrey', 0.55, dict(grad=(1.0, 0.45), clouds=0.55)),
            ('sky', 'terracotta', 0.14, dict(box=(0, 0, 0.7, 0.14), clouds=-1.0, soft=16)),
            ('cool', 'bluegrey', 0.58, dict(levels=0.6, reserve=0.84, simp=7)),
            ('glow', 'ochre', 0.6, dict(box=(0, 0.66, 1, 1))),
            ('warm', 'terracotta', 0.7, dict(box=(0.03, 0.81, 0.33, 0.95), minsat=0.35, simp=3, edge=0.15,
                                              min_area=0.0004)),
            ('shadow', 'dusk', 0.2, dict(t=0.7, box=(0, 0.72, 1, 1))),
        ]),
    'bhhs_campus': dict(
        title='Campus landscape',
        why='An aerial view of a school among playing fields and gardens, where the landscape carries the plan: '
            'sage and olive washes for lawns and trees, muted terracotta for the tiled roofs, the city beyond '
            'left in graphite and fading, for atmospheric depth.',
        ink='neutral', focus=(0.6, 0.62, 0.55, 0.6),
        lines=dict(profile=1.4, widen=0.9, sec=1.0, detail=6.0, curves=6.0, fg=(0.9, 1.15)),
        tone=dict(bands=(0.46, 0.62, 0.76, 0.88), caps=(0.32, 0.2, 0.1, 0.04), angles=(45, 135, 0),
                  step=5.6, close=7, smudge=0.12, keep=0.2),
        washes=[
            ('veg', 'sage', 0.6, dict(levels=0.5, fade=(0.2, 0.36), simp=5)),
            ('veg_dark', 'olive', 0.5, dict(fade=(0.25, 0.4), simp=4)),
            ('warm', 'terracotta', 0.6, dict(minsat=0.32, fade=(0.28, 0.4), edge=0.35, simp=3, levels=0.6)),
            ('ground', 'limestone', 0.3, dict(fade=(0.33, 0.5), simp=8)),
            ('shadow', 'bluegrey', 0.32, dict(t=0.62, fade=(0.3, 0.45))),
            ('all', 'bluegrey', 0.22, dict(box=(0, 0, 1, 0.45), grad=(1.0, 0.0), simp=14, gran=0.15)),
        ]),
    'gz_canopy': dict(
        title='Sky and canopy',
        why='A long, low canopy under a big summer sky: the drawing is about the sky and the shade beneath the '
            'roof. A wet-in-wet blue-grey sky with the clouds left as paper, the deep soffit in a limestone '
            'shadow glaze, and the warm timber interior glowing through the glass.',
        ink='neutral', focus=(0.42, 0.55, 0.45, 0.6),
        lines=dict(profile=1.2, widen=1.1, sec=1.0, detail=5.0, curves=3.5, fg=(0.9, 1.1)),
        tone=dict(bands=(0.44, 0.60, 0.74, 0.88), caps=(0.32, 0.2, 0.1, 0.04), angles=(60, 150, 15),
                  step=5.6, close=9, smudge=0.15, keep=0.15),
        washes=[
            ('sky', 'bluegrey', 0.62, dict(grad=(1.0, 0.3), clouds=0.95, soft=10)),
            ('shadow', 'limestone', 0.6, dict(t=0.5, simp=8)),
            ('glow', 'ochre', 0.55, dict(minsat=0.3)),
            ('veg', 'olive', 0.5, dict(simp=4)),
        ]),
    'javits_11th': dict(
        title='Glass cube under construction',
        why='A steel-and-glass volume rising on site under an overcast sky: a graphite construction study drawn '
            'in depth with hatching, a grey graphite wash for the sky, and a single sage-teal accent where the '
            'glass roof catches the light.',
        ink='neutral', focus=(0.5, 0.42, 0.6, 0.55),
        sky=dict(blue=False),
        lines=dict(profile=1.6, widen=1.2, sec=1.1, detail=5.5, curves=3.0, fg=(0.9, 1.15)),
        tone=dict(bands=(0.40, 0.56, 0.70, 0.84), caps=(0.38, 0.24, 0.12, 0.05), angles=(65, 155, 20),
                  step=5.6, close=7, smudge=0.2, keep=0.2),
        washes=[
            ('sky', 'graphite', 0.16, dict(grad=(1.0, 0.4), clouds=0.8, soft=20, gran=0.1)),
            ('cool', 'teal', 0.7, dict(box=(0.25, 0.05, 0.88, 0.36), minsat=0.1, simp=10, edge=0.3,
                                       min_area=0.004)),
            ('warm', 'terracotta', 0.45, dict(minsat=0.4, box=(0.3, 0.38, 1.0, 0.62), simp=3)),
        ]),
    'javits_atrium': dict(
        title='Interior light',
        why='Inside the new atrium, daylight pouring through the glass wall and roof, a crane boom crossing the '
            'void: a study of natural light. The floor in warm ivory, cool blue-grey glazes for shade and glass, '
            'the paper left for the light itself, and the boom in muted terracotta as the one accent.',
        ink='neutral', focus=(0.5, 0.55, 0.6, 0.55),
        sky=dict(off=True),
        lines=dict(profile=1.6, widen=1.2, sec=1.1, detail=6.0, curves=3.5, fg=(0.9, 1.15)),
        tone=dict(bands=(0.42, 0.58, 0.72, 0.86), caps=(0.3, 0.18, 0.09, 0.04), angles=(50, 140, 5),
                  step=5.6, close=7, smudge=0.12, keep=0.2),
        washes=[
            ('all', 'ivory', 0.7, dict(fade=(0.4, 0.6), simp=10)),
            ('cool', 'bluegrey', 0.5, dict(levels=0.5, reserve=0.9, simp=8, box=(0.55, 0, 1, 1))),
            ('shadow', 'bluegrey', 0.38, dict(t=0.6, simp=10, min_area=0.002)),
            ('warm', 'terracotta', 0.85, dict(minsat=0.38, simp=3, edge=0.35, min_area=0.0003)),
        ]),
    'javits_ballroom': dict(
        title='Framed view',
        why='Looking out through the deep steel trusses to the city: the foreground structure in charcoal with deep '
            'cross-hatching, the distance pale and atmospheric in blue-grey, the brick and the fireproofed steel '
            'touched in muted terracotta. Depth by contrast: a dark frame, a light view.',
        ink='warm', focus=(0.5, 0.35, 0.65, 0.55),
        sky=dict(top=False, box=(0, 0.12, 1, 0.62), marks=0.3, smooth=0.06, hole_area=0.004),
        lines=dict(profile=1.6, widen=1.3, sec=1.1, detail=5.5, curves=3.0, fg=(1.15, 1.0)),
        tone=dict(bands=(0.36, 0.52, 0.66, 0.80), caps=(0.44, 0.3, 0.18, 0.1), angles=(55, 145, 100),
                  step=5.4, close=11, smudge=0.25, keep=0.2),
        washes=[
            ('sky', 'bluegrey', 0.5, dict(grad=(0.8, 1.0), clouds=0.4, soft=6)),
            ('warm', 'terracotta', 0.42, dict(minsat=0.32, edge=0.25, simp=9, min_area=0.002, levels=0.6,
                                              box=(0, 0, 1, 0.78))),
            ('shadow', 'charcoal', 0.22, dict(t=0.72, simp=6)),
        ]),
    'javits_corner': dict(
        title='Cool glass',
        why='A clear glass corner volume against a blue sky: a cool study in teal and blue-grey glazes, the sky '
            'laid in as one graded wash, the reflections left as paper, the rest held in fine graphite.',
        ink='cool', focus=(0.5, 0.52, 0.6, 0.5),
        lines=dict(profile=1.4, widen=1.0, sec=1.0, detail=6.0, curves=3.0, fg=(0.9, 1.15)),
        tone=dict(bands=(0.46, 0.62, 0.76, 0.88), caps=(0.34, 0.2, 0.1, 0.04), angles=(75, 165, 30),
                  step=5.6, close=7, smudge=0.12, keep=0.15),
        washes=[
            ('sky', 'bluegrey', 0.58, dict(grad=(1.0, 0.35), clouds=0.4, soft=12)),
            ('cool', 'teal', 0.55, dict(levels=0.8, reserve=0.82, simp=6, box=(0, 0, 1, 0.82))),
            ('ground', 'limestone', 0.35, dict(box=(0, 0.86, 1, 1), simp=8)),
            ('warm', 'terracotta', 0.6, dict(minsat=0.45, box=(0, 0.86, 1, 1), simp=2, min_area=0.0002)),
        ]),
    'longgang_entrance': dict(
        title='Copper ribbon',
        why='A sculpted bronze ribbon sweeping over the entrance at dusk: the warm study. Terracotta and sienna on '
            'the ribbon, soft ochre in the lit glazing, a restrained blue-grey evening sky behind for contrast.',
        ink='warm', focus=(0.38, 0.5, 0.5, 0.6),
        lines=dict(profile=1.4, widen=1.1, sec=1.0, detail=5.5, curves=4.0, fg=(0.9, 1.15)),
        tone=dict(bands=(0.44, 0.60, 0.74, 0.87), caps=(0.32, 0.2, 0.1, 0.04), angles=(40, 130, 85),
                  step=5.6, close=9, smudge=0.15, keep=0.15),
        washes=[
            ('sky', 'bluegrey', 0.5, dict(grad=(1.0, 0.3), clouds=0.5, soft=12)),
            ('warm', 'terracotta', 0.45, dict(minsat=0.3, levels=0.7, simp=8, edge=0.3, box=(0, 0, 1, 0.62),
                                              min_area=0.003)),
            ('glow', 'ochre', 0.5, dict(minsat=0.28)),
            ('shadow', 'sienna', 0.16, dict(t=0.66, simp=9, box=(0, 0, 1, 0.7))),
            ('ground', 'graphite', 0.2, dict(box=(0, 0.78, 1, 1), simp=10, grad=(0.3, 1.0))),
        ]),
    'mbs_skyline': dict(
        title='Graphite structure',
        why='A stadium roof in construction, a forest of steel, cranes and raked tiers: graphite only, no colour, '
            'the structure carried by line weight and deep, layered cross-hatching, the heaviest steel rubbed in '
            'with graphite powder, against a white sky.',
        ink='neutral', focus=(0.55, 0.45, 0.6, 0.6),
        lines=dict(profile=2.2, widen=1.3, sec=1.3, detail=6.0, curves=1.5, fg=(0.9, 1.15)),
        tone=dict(bands=(0.38, 0.54, 0.68, 0.80), caps=(0.40, 0.27, 0.17, 0.10), angles=(60, 150, 105),
                  step=5.2, close=15, smudge=0.16, keep=0.15),
        # graphite only: no pigment, but the darkest steel consolidated with a rubbed graphite-powder wash
        washes=[
            ('shadow', 'graphite', 0.5, dict(t=0.66, simp=6, gran=0.5, edge=0.3)),
            ('shadow', 'charcoal', 0.35, dict(t=0.8, simp=5, gran=0.5, edge=0.3)),
        ]),
    'zmd_entrance': dict(
        title='Nocturne',
        why='A louvred canopy sweeping over a glazed hall at dusk: figure and ground reversed. The sky is laid in as '
            'a deep indigo-grey wash, so the canopy reads as untouched paper; the lit hall glows ochre beneath it.',
        ink='cool', focus=(0.45, 0.5, 0.55, 0.6),
        lines=dict(profile=1.4, widen=1.0, sec=1.0, detail=5.0, curves=3.0, fg=(0.9, 1.15)),
        tone=dict(bands=(0.46, 0.62, 0.76, 0.88), caps=(0.3, 0.18, 0.09, 0.04), angles=(65, 155, 20),
                  step=5.6, close=9, smudge=0.12, keep=0.15),
        washes=[
            ('sky', 'dusk', 0.8, dict(grad=(1.0, 0.6), clouds=0.15, soft=8, gap=3, gran=0.15)),
            ('sky', 'terracotta', 0.3, dict(box=(0.55, 0, 1, 1), grad=(0.0, 1.0), clouds=0.0, soft=20, gran=0.1)),
            ('glow', 'ochre', 0.45, dict(minsat=0.34, simp=8)),
            ('glow', 'ochre', 0.3, dict(minsat=0.18, box=(0.0, 0.45, 0.88, 0.84), simp=14)),
            ('shadow', 'dusk', 0.32, dict(t=0.62, simp=8, box=(0, 0.72, 1, 1))),
        ]),
}

T0 = time.time()


def log(*a):
    print(f"[{time.time() - T0:6.1f}s]", *a, flush=True)


smoothstep = SK.smoothstep


# ----------------------------------------------------------------------------- noise
def value_noise(H, W, cell, rng, octaves=3):
    """Smooth fBm in [0,1] (bicubic value noise), feature size ~cell px."""
    acc = np.zeros((H, W), np.float32)
    amp, tot = 1.0, 0.0
    for _ in range(octaves):
        gh, gw = max(2, int(H / cell) + 3), max(2, int(W / cell) + 3)
        g = rng.standard_normal((gh, gw)).astype(np.float32)
        up = cv2.resize(g, (int(gw * cell), int(gh * cell)), interpolation=cv2.INTER_CUBIC)
        oy, ox = rng.integers(0, max(1, up.shape[0] - H)), rng.integers(0, max(1, up.shape[1] - W))
        acc += amp * up[oy:oy + H, ox:ox + W]
        tot += amp
        amp *= 0.5
        cell = max(2.0, cell / 2.1)
    acc /= tot
    return np.clip(0.5 + 0.5 * acc / (acc.std() * 2.2 + 1e-6), 0, 1)


def warp(img, dx, dy):
    H, W = img.shape[:2]
    gx, gy = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))
    return cv2.remap(img, gx + dx, gy + dy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def hash1(i, seed):
    return np.modf(np.sin(i * 12.9898 + seed * 78.233) * 43758.5453)[0] % 1.0


def blur(a, s):
    return cv2.GaussianBlur(a, (0, 0), max(0.3, float(s)))


# ----------------------------------------------------------------------------- analysis of the photograph
class Study:
    pass


def find_sky(st, sp, L, lstd, hue, sat, marks, ph8):
    """Sky: smooth, light, blue (or neutral, overcast), nearly undrawn in the original study, connected to the
    top of the frame (or, with top=False, large regions inside sp['box'])."""
    H, W, u = st.H, st.W, st.u
    if sp.get('off'):
        return np.zeros((H, W), bool)
    blue = (hue > 165) & (hue < 300) & (sat > sp.get('blue_sat', 0.07))
    if not sp.get('blue', True):
        blue = np.zeros_like(blue)
    neutral = (sat < sp.get('neutral_sat', 0.14 if not sp.get('blue', True) else 0.2)) & (L > sp.get('neutral_L', 0.62))
    green = (hue > 65) & (hue < 165) & (sat > 0.18)
    cand = (lstd < sp.get('smooth', 0.04)) & (blue | neutral) & (L > 0.32) & ~green & (marks < sp.get('marks', 0.08))
    if 'box' in sp:
        x0, y0, x1, y1 = sp['box']
        bx = np.zeros((H, W), bool)
        bx[int(y0 * H):int(y1 * H), int(x0 * W):int(x1 * W)] = True
        cand &= bx
    cand = cv2.morphologyEx(cand.astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    n, lab_cc, stats, _ = cv2.connectedComponentsWithStats(cand, connectivity=4)
    top = set(np.unique(lab_cc[:max(2, H // 50), :]).tolist()) - {0} if sp.get('top', True) else set()
    keep = [i for i in top if stats[i, cv2.CC_STAT_AREA] > 0.002 * H * W]
    for i in range(1, n):     # sky seen through openings: large, blue, light, undrawn
        if i in top or stats[i, cv2.CC_STAT_AREA] < sp.get('hole_area', 0.006) * H * W:
            continue
        sel = lab_cc == i
        if blue[sel].mean() > 0.5 and L[sel].mean() > 0.45 and marks[sel].mean() < sp.get('marks', 0.08) * 0.7:
            keep.append(i)
    sky = np.isin(lab_cc, keep)
    sky = cv2.morphologyEx(sky.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8)).astype(bool)
    inv = (~sky).astype(np.uint8)
    n2, lab2, st2, _ = cv2.connectedComponentsWithStats(inv, connectivity=4)
    for i in range(1, n2):    # small islands inside the sky (birds, lamp heads, cloud edges)
        if st2[i, cv2.CC_STAT_AREA] < 0.003 * H * W:
            sel = lab2 == i
            if marks[sel].mean() < 0.06:
                sky[sel] = True
    if sky.any():             # snap the boundary onto the photograph's silhouette
        k = np.ones((3, 3), np.uint8)
        sure = cv2.erode(sky.astype(np.uint8), k, iterations=max(2, int(4 * u)))
        maybe = cv2.dilate(sky.astype(np.uint8), k, iterations=max(4, int(12 * u)))
        markers = np.zeros((H, W), np.int32)
        markers[sure > 0] = 1
        markers[maybe == 0] = 2
        cv2.watershed(cv2.GaussianBlur(ph8, (0, 0), 1.0), markers)
        sky = markers == 1
        sky = cv2.morphologyEx(sky.astype(np.uint8), cv2.MORPH_OPEN, k).astype(bool)
    return sky


def analyse(st, P):
    """Regions of the registered photograph: sky, vegetation, glass, warm materials, lit interiors, value."""
    u = st.u
    ph8 = np.clip(st.photo, 0, 255).astype(np.uint8)
    lab = cv2.cvtColor(ph8, cv2.COLOR_RGB2LAB).astype(np.float32)
    L = lab[..., 0] / 255.0
    hsv = cv2.cvtColor(ph8, cv2.COLOR_RGB2HSV_FULL).astype(np.float32)
    hue, sat, val = hsv[..., 0] * (360 / 256), hsv[..., 1] / 255, hsv[..., 2] / 255
    st.L, st.hue, st.sat, st.val = L, hue, sat, val
    st.Lg = cv2.ximgproc.guidedFilter(L, L, max(2, int(8 * u)), 0.003)
    m1 = blur(L, 3 * u)
    lstd = np.sqrt(np.maximum(blur(L * L, 3 * u) - m1 * m1, 0))
    marks = blur(st.La0 + 0.6 * st.Ta0, 10 * u)
    sky = find_sky(st, P.get('sky', {}), L, lstd, hue, sat, marks, ph8)
    st.sky = sky
    st.skyf = blur(sky.astype(np.float32), 1.5 * u)
    ns = ~sky
    soft = lambda m, s=2.0: blur(cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)).astype(np.float32), s * u)
    st.veg = soft((hue > 65) & (hue < 165) & (sat > 0.18) & (val > 0.1) & ns, 2.5)
    st.cool = soft((hue > 160) & (hue < 265) & (sat > 0.08) & ns, 1.5)
    st.warm_raw = ((hue < 42) | (hue > 340)) & ns
    st.yellow = soft((hue >= 40) & (hue < 68) & (sat > 0.45) & (val > 0.4) & ns, 1.5)
    # edge strength of the photograph (silhouettes and strong value steps)
    gs = blur(L, 1.2 * u)
    gx = cv2.Sobel(gs, cv2.CV_32F, 1, 0, ksize=3) / 8
    gy = cv2.Sobel(gs, cv2.CV_32F, 0, 1, ksize=3) / 8
    gm = np.sqrt(gx * gx + gy * gy)
    st.gmn = np.clip(gm / (np.percentile(gm[ns] if ns.any() else gm, 98) + 1e-6), 0, 1.5)
    # value: darkness of the edge-preserved photograph, normalised over the drawn (non-sky) area
    d = 1.0 - st.Lg
    v = d[ns] if ns.any() else d.ravel()
    lo, hi = np.percentile(v, [4, 99.5])
    st.dn_raw = np.clip((d - lo) / max(hi - lo, 1e-6), 0, 1)
    log(f"analysis: sky {sky.mean():.1%} veg {(st.veg > 0.5).mean():.1%} cool {(st.cool > 0.5).mean():.1%}")


def focus_map(st, P):
    fx, fy, rx, ry = P['focus']
    yy, xx = np.mgrid[0:st.H, 0:st.W].astype(np.float32)
    r = np.sqrt(((xx / st.W - fx) / rx) ** 2 + ((yy / st.H - fy) / ry) ** 2)
    return (1 - smoothstep(0.55, 1.35, r)).astype(np.float32)


def sheet_mask(st, rng, inset, ragged):
    """Irregular margin: 1 inside, 0 at the paper's edge (a wash or a hatch stopping short of the sheet)."""
    H, W = st.H, st.W
    s = min(H, W)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.minimum(np.minimum(xx, W - 1 - xx), np.minimum(yy, H - 1 - yy))
    n = value_noise(H, W, 0.09 * s, rng, 3) - 0.5
    m = inset * s
    return smoothstep(0.25 * m, m, d + ragged * s * n).astype(np.float32)


# ----------------------------------------------------------------------------- line hierarchy (original strokes)
def line_hierarchy(st, P, rng):
    """Re-weight the original strokes. Returns alphas (profile, primary, secondary).

    profile    the longest, widest strokes, favoured where they meet the sky or a strong edge of the photograph,
               within a length budget: closed into continuous strokes and widened (the silhouette weight)
    primary    the other wide strokes sketch.py drew: closed (the tooth's beads filled) at their own width
    secondary  everything else, darkened; faint construction lines stay hairlines"""
    H, W, u = st.H, st.W, st.u
    LP = P['lines']
    diag = math.hypot(W, H)
    La = st.La0
    m = (La > 0.22).astype(np.uint8)
    dt = cv2.distanceTransform(m, cv2.DIST_L2, 5)
    wloc = cv2.dilate(2 * dt, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))) * m
    # close the beads along a stroke, then split the drawing into oriented strokes: a directional opening per
    # 15 degrees keeps what runs that way for at least Lse px, so crossing lines do not merge into one network
    mc = cv2.morphologyEx(m, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
    skyband = cv2.dilate((cv2.Canny(st.sky.astype(np.uint8) * 255, 50, 150) > 0).astype(np.uint8),
                         cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (int(15 * u) | 1, int(15 * u) | 1)))
    edge_img = np.clip(cv2.dilate(st.gmn, np.ones((5, 5), np.uint8)), 0, 1.2).astype(np.float64)
    dens = blur(La, 14 * u).astype(np.float64)       # stroke density: high in louvres and drawn textures
    yimg = np.broadcast_to(np.linspace(0, 1, H)[:, None], (H, W))
    fg0, fg1 = LP['fg']
    Lse = max(9, int(26 * u))
    NANG = 12

    def channel(k):
        th = k * math.pi / NANG
        ker = np.zeros((Lse, Lse), np.uint8)
        c = (Lse - 1) / 2
        dx, dy = math.cos(th) * c, math.sin(th) * c
        cv2.line(ker, (int(round(c - dx)), int(round(c - dy))), (int(round(c + dx)), int(round(c + dy))), 1, 1)
        o = cv2.morphologyEx(mc, cv2.MORPH_OPEN, ker)
        n, lab, stt, _ = cv2.connectedComponentsWithStats(o, connectivity=8)
        length = np.hypot(stt[:, cv2.CC_STAT_WIDTH], stt[:, cv2.CC_STAT_HEIGHT]).astype(np.float64)
        area = stt[:, cv2.CC_STAT_AREA].astype(np.float64)
        sel = o > 0
        lb = lab[sel]
        skyc = np.bincount(lb, weights=skyband[sel].astype(np.float64), minlength=n) / np.maximum(area, 1)
        edge = np.bincount(lb, weights=edge_img[sel], minlength=n) / np.maximum(area, 1)
        ym = np.bincount(lb, weights=yimg[sel], minlength=n) / np.maximum(area, 1)
        dn_c = np.bincount(lb, weights=dens[sel], minlength=n) / np.maximum(area, 1)
        width = area / np.maximum(length, 1)
        score = (length * np.clip(width / u, 0.5, 6) ** 1.3 * (1 + 4.0 * skyc) * (0.3 + edge)
                 * (1 + 0.5 * ((fg0 + (fg1 - fg0) * ym) - 1)) / (1 + 30 * np.maximum(dn_c - 0.12, 0) ** 1.5))
        ok = (length >= 90 * u) & (width >= 1.9 * u)
        ok[0] = False
        return lab, score, length, ok

    rows = []
    for k in range(NANG):
        _, score, length, ok = channel(k)
        rows += [(score[i], length[i]) for i in np.where(ok)[0]]
    rows.sort(key=lambda r: -r[0])
    budget, used, thr = LP['profile'] * diag, 0.0, np.inf
    for sc, ln in rows:
        if used > budget:
            break
        used += ln
        thr = sc
    prof = np.zeros((H, W), np.uint8)
    nprof = 0
    for k in range(NANG):
        lab, score, length, ok = channel(k)
        good = ok & (score >= thr)
        nprof += int(good.sum())
        prof |= good[lab].astype(np.uint8)
    prof = blur(cv2.dilate(prof, np.ones((3, 3), np.uint8)).astype(np.float32), 1.0 * u)
    n, lab, stt, _ = cv2.connectedComponentsWithStats(mc, connectivity=8)
    clen = np.hypot(stt[:, cv2.CC_STAT_WIDTH], stt[:, cv2.CC_STAT_HEIGHT]).astype(np.float32)
    prim = smoothstep(2.3 * u, 3.8 * u, wloc) * smoothstep(30, 90, (clen / u)[lab])
    prim = blur(cv2.dilate(prim.astype(np.float32), np.ones((3, 3), np.uint8)), 1.0 * u) * (1 - prof)
    yy = np.linspace(0, 1, H, dtype=np.float32)[:, None]
    fg = fg0 + (fg1 - fg0) * yy
    B = blur(La, 1.1 * u)
    # profile: continuous and wider (a lower threshold on the softened stroke widens it; more in front)
    wd = LP['widen']
    t = np.clip(0.30 - 0.13 * wd * fg, 0.08, 0.3)
    A_prof = smoothstep(t - 0.07, t + 0.07, B)
    A_prof = np.maximum(A_prof, np.clip(La * 1.6, 0, 1))
    # primary: beads closed at the stroke's own width, pressed to a solid core
    A_prim = np.maximum(np.clip(La * 1.3, 0, 1), 0.92 * smoothstep(0.22, 0.45, B))
    A_prof = A_prof * prof * (0.92 + 0.08 * st.tooth)    # a little of the paper's tooth on the charcoal
    A_prim = A_prim * prim * (0.9 + 0.1 * st.tooth) * (1 - 0.3 * smoothstep(0.18, 0.4, blur(La, 14 * u)))
    # secondaries darker; construction (faint, thin, isolated) stays light
    rest = np.clip(1 - prof - prim, 0, 1)
    faint = 1 - smoothstep(0.25, 0.5, blur(La, 2 * u) * 2.0)
    gain = 1.0 + 0.5 * LP['sec'] * fg
    A_s = np.clip(La * (gain - (gain - 1.1) * faint), 0, 1) ** 0.9
    A_s = np.maximum(A_s, 0.8 * smoothstep(0.3, 0.55, blur(La, 0.7 * u)) * (1 - faint))
    log(f"lines: {nprof} profile strokes ({used / diag:.2f} diag), primary px {(prim > 0.5).sum()}")
    return A_prof.astype(np.float32), A_prim.astype(np.float32), (A_s * rest).astype(np.float32)


# ----------------------------------------------------------------------------- added linework from the photograph
def photo_lines(st, P, rng, focus, sheet):
    """Fine secondary / tertiary lines from the photograph, as graphite strokes, where the original study
    left the form undescribed. Returns alpha."""
    H, W, u = st.H, st.W, st.u
    LP = P['lines']
    diag = math.hypot(W, H)
    g = cv2.ximgproc.guidedFilter(st.L, st.L, max(2, int(3 * u)), 0.0015)
    g8 = np.clip(g * 255, 0, 255).astype(np.uint8)
    g8 = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(g8)
    gs = cv2.GaussianBlur(g8.astype(np.float32) / 255, (0, 0), 1.2 * max(1, u))
    gx = cv2.Sobel(gs, cv2.CV_32F, 1, 0, ksize=3) / 8
    gy = cv2.Sobel(gs, cv2.CV_32F, 0, 1, ksize=3) / 8
    gm = np.sqrt(gx * gx + gy * gy)
    gref = float(np.percentile(gm[~st.sky], 99)) + 1e-6
    drawn = cv2.dilate((st.La0 > 0.2).astype(np.uint8), cv2.getStructuringElement(
        cv2.MORPH_ELLIPSE, (int(7 * u) | 1, int(7 * u) | 1))) > 0
    skyd = cv2.dilate(st.sky.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    fld = cv2.ximgproc.createFastLineDetector(length_threshold=max(10, int(16 * u)), distance_threshold=1.5,
                                              canny_th1=30, canny_th2=70, canny_aperture_size=3, do_merge=True)
    segs = fld.detect(g8)
    segs = np.zeros((0, 4), np.float32) if segs is None else segs.reshape(-1, 4)
    cand = []
    for x1, y1, x2, y2 in segs:
        L = math.hypot(x2 - x1, y2 - y1)
        if L < 12 * u:
            continue
        t = np.linspace(0.05, 0.95, max(5, int(L / (4 * u))))
        xs = np.clip(x1 + (x2 - x1) * t, 0, W - 1).astype(int)
        ys = np.clip(y1 + (y2 - y1) * t, 0, H - 1).astype(int)
        if skyd[ys, xs].mean() > 0.25 or drawn[ys, xs].mean() > 0.55:
            continue
        nx, ny = -(y2 - y1) / L, (x2 - x1) / L
        c = float(np.abs(gx[ys, xs] * nx + gy[ys, xs] * ny).mean()) / gref
        f = float(focus[ys, xs].mean()) * float(sheet[ys, xs].mean())
        cand.append((c * math.sqrt(L / u) * (0.25 + 0.75 * f), c, L, (x1, y1, x2, y2), f))
    cand.sort(key=lambda r: -r[0])
    budget, used = LP['detail'] * diag, 0.0
    strokes = []
    n_sec = 0
    for rank, (score, c, L, (x1, y1, x2, y2), f) in enumerate(cand):
        if used > budget or c < 0.12:
            break
        used += L
        sec = rank < 0.22 * len(cand) and L > 70 * u and c > 0.35
        a, b = np.array([x1, y1]), np.array([x2, y2])
        if sec:      # ruled, with an architect's overshoot at both ends
            dvec = (b - a) / L
            ov = min(0.06 * L, 9 * u) * rng.uniform(0.4, 1.0)
            a, b = a - dvec * ov, b + dvec * ov * rng.uniform(0.3, 1.0)
            n_sec += 1
        w = (1.55 if sec else 1.0) * u * (0.85 + 0.3 * min(1, c))
        p = (0.86 if sec else 0.62) * (0.55 + 0.45 * min(1.0, c * 1.3)) * (0.55 + 0.45 * f)
        s = SK.make_stroke(a, b, 'detail', w * 2, p, rng, wobble=0.12 * u, step=8 * u, attack=6 * u,
                           release=10 * u, p_noise=0.10)
        if s:
            strokes.append(s)
    # freehand contours: edges of an edge-preserving smoothing, vectorised, not already drawn
    lm = np.zeros((H, W), np.uint8)
    for s in strokes:
        cv2.polylines(lm, [np.round(s['pts']).astype(np.int32)], False, 1, max(3, int(5 * u)))
    gsm = cv2.ximgproc.guidedFilter(st.L, st.L, max(3, int(6 * u)), 0.004)
    e8 = np.clip(gsm * 255, 0, 255).astype(np.uint8)
    hi = float(np.percentile(gm, 93)) * 255 * 3
    ed = cv2.Canny(e8, max(8, hi * 0.35), max(20, hi * 0.8), L2gradient=True)
    ed[skyd | drawn | (lm > 0)] = 0
    ed = cv2.ximgproc.thinning(ed)
    cnts, _ = cv2.findContours(ed, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    cc = []
    for c in cnts:
        Lc = cv2.arcLength(c, False) / 2
        if Lc < 40 * u:
            continue
        pts = c[:, 0, :]
        f = float(focus[pts[:, 1], pts[:, 0]].mean() * sheet[pts[:, 1], pts[:, 0]].mean())
        e = float(gm[pts[:, 1], pts[:, 0]].mean()) / gref
        cc.append((e * math.sqrt(Lc) * (0.2 + 0.8 * f), e, Lc, pts, f))
    cc.sort(key=lambda r: -r[0])
    budget, used = LP['curves'] * diag, 0.0
    for score, e, Lc, pts, f in cc:
        if used > budget or e < 0.1:
            break
        used += Lc
        # an open chain: half of the closed trace
        half = pts[:max(2, len(pts) // 2 + 1)]
        ap = cv2.approxPolyDP(half.reshape(-1, 1, 2).astype(np.float32), 0.9 * u, False)[:, 0, :]
        if len(ap) < 2:
            continue
        p = 0.55 * (0.5 + 0.5 * min(1.0, e * 1.5)) * (0.5 + 0.5 * f)
        s = SK.make_polyline_stroke(ap, 'detail', 1.0 * u * 2 * 0.95, p, rng, wobble=0.25 * u,
                                    attack=6 * u, release=10 * u)
        if s:
            strokes.append(s)
    # rasterise with the original studies' graphite model (stroke half-widths are in px here)
    for s in strokes:
        s['hw'] = s['hw'] * 0.5
    A = SK.raster(strokes, H, W, st.tooth, solid=False)
    log(f"photo lines: {len(strokes)} strokes ({n_sec} ruled secondaries)")
    return A.astype(np.float32)


# ----------------------------------------------------------------------------- tone: hatching + shading
def tone_field(st, P, focus, sheet):
    """Darkness 0..1 for the hatching: the photograph's values at structure scale (lattices closed into masses,
    a little local contrast so forms separate), thinning toward the sheet's edges and away from the focus."""
    H, W, u = st.H, st.W, st.u
    TP = P['tone']
    h2, w2 = H // 2, W // 2
    L2 = cv2.resize(st.L, (w2, h2), interpolation=cv2.INTER_AREA)
    Lm = cv2.ximgproc.guidedFilter(L2, cv2.GaussianBlur(L2, (0, 0), 1.5), max(3, int(6 * u)), 0.004)
    d = 1.0 - Lm
    c = max(3, int(TP['close'] * u / 2) | 1)
    d = cv2.morphologyEx(d, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (c, c)))
    d = d + 0.5 * (d - cv2.GaussianBlur(d, (0, 0), 0.04 * math.hypot(w2, h2)))
    sky2 = cv2.resize(st.sky.astype(np.uint8), (w2, h2), interpolation=cv2.INTER_NEAREST) > 0
    v = d[~sky2] if (~sky2).any() else d.ravel()
    lo, hi = np.percentile(v, [5, 99.3])
    dn = np.clip((d - lo) / max(hi - lo, 1e-6), 0, 1)
    dn = cv2.medianBlur((dn * 255).astype(np.uint8), 5).astype(np.float32) / 255
    dn = cv2.resize(dn, (W, H), interpolation=cv2.INTER_CUBIC)
    dn[st.sky] = 0
    dn *= (1 - 0.35 * st.yellow)                      # safety colours are not shadow
    return np.clip(dn * (0.55 + 0.45 * focus) * (0.3 + 0.7 * sheet), 0, 1)


def hatch_set(st, mask, theta, step, width, seed, press=0.9, len_px=(50, 140), wob=0.18, shift=0.0):
    """One ruled set of hand hatching, alpha. mask: soft 0..1 field; each stroke ends where the mask, plus a
    per-stroke jitter, runs out, so the ends are ragged like a hand stopping at a shadow line. Strokes have
    random lengths and tapered ends; their spacing wanders a little, as a hand's does."""
    H, W, u = st.H, st.W, st.u
    th = math.radians(theta)
    c, s = math.cos(th), math.sin(th)
    step = step * u
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    rng = np.random.default_rng(seed)
    wn = (value_noise(H, W, 90 * u, rng, 2) - 0.5) * 2 * wob
    p = (xx * c + yy * s) / step + wn + shift
    a = -xx * s + yy * c
    i = np.floor(p + 0.5)
    h1, h2, h3, h4 = hash1(i, seed), hash1(i, seed + 17.0), hash1(i, seed + 41.0), hash1(i, seed + 73.0)
    dpx = np.abs(p - i - (h4 - 0.5) * 0.22) * step
    Ls = (len_px[0] + (len_px[1] - len_px[0]) * h1) * u
    t = np.mod((a + h2 * 977.0) / Ls, 1.0)
    taper = smoothstep(0.0, 0.10, t) * (1 - smoothstep(0.86, 0.97, t))
    on = smoothstep(0.5 + (h3 - 0.5) * 0.5 - 0.06, 0.5 + (h3 - 0.5) * 0.5 + 0.06, mask)
    hw = 0.5 * width * u * (0.55 + 0.45 * taper) * (0.85 + 0.3 * np.clip(mask, 0, 1))
    cov = np.clip(hw - dpx + 0.5, 0, 1) * (0.35 + 0.65 * taper) * press * on
    return cov.astype(np.float32)


def graphite_grain(st, v):
    """sketch.py's graphite response: coverage v catches the paper tooth."""
    tt = st.tooth
    return np.clip(v * np.clip(0.55 + 0.45 * v + 0.95 * (tt - 0.5) * (1.35 - v), 0, 1), 0, 1)


def clean_band(st, dn, t, level):
    """One value band as an architect blocks in a shadow: firm, simple shapes (no specks, no pinholes where
    the photograph has a highlight inside a dark mass), soft only over a pixel or two."""
    H, W, u = st.H, st.W, st.u
    h, w = H // 2, W // 2
    d2 = cv2.resize(dn, (w, h), interpolation=cv2.INTER_AREA)
    b = (d2 > t).astype(np.uint8)
    r = max(1, int(round(2.5 * u)))
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    b = cv2.morphologyEx(cv2.morphologyEx(b, cv2.MORPH_OPEN, k), cv2.MORPH_CLOSE, k)
    amin = 0.00025 * h * w * (1 + 0.5 * level)
    n, lab, stt, _ = cv2.connectedComponentsWithStats(b, connectivity=8)
    small = np.where(stt[:, cv2.CC_STAT_AREA] < amin)[0]
    if len(small) > 1:
        b[np.isin(lab, small[small > 0])] = 0
    n, lab, stt, _ = cv2.connectedComponentsWithStats(1 - b, connectivity=4)
    holes = np.where(stt[:, cv2.CC_STAT_AREA] < 3 * amin)[0]
    if len(holes) > 1:
        b[np.isin(lab, holes[holes > 0])] = 1
    out = cv2.resize(b.astype(np.float32), (W, H), interpolation=cv2.INTER_LINEAR)
    return blur(out, 1.2 * u)


def build_tone(st, P, dn, seed):
    TP = P['tone']
    valid = ~st.sky
    v = dn[valid] if valid.any() else dn.ravel()
    th = []
    for b, cap in zip(TP['bands'], TP['caps']):         # the photograph's values, but no band beyond its share
        th.append(max(b, float(np.quantile(v, 1 - cap))))
    for k in range(1, 4):
        th[k] = max(th[k], th[k - 1] + 0.05)
    t1, t2, t3, t4 = th
    a1, a2, a3 = TP['angles']
    step = TP['step']
    b1, b2, b3, b4 = [clean_band(st, dn, t, k) for k, t in enumerate(th)]
    hw = TP.get('hw', 1.35)
    # nested densities: band 1 every other line of the first set, band 2 all of them, band 3 the cross set,
    # band 4 a third set, closer
    A = hatch_set(st, b1, a1, step * 2, hw, seed + 1, press=0.80)
    A = 1 - (1 - A) * (1 - hatch_set(st, b2, a1, step * 2, hw, seed + 2, press=0.86, len_px=(40, 120), shift=0.5))
    A = 1 - (1 - A) * (1 - hatch_set(st, b3, a2, step * 1.35, hw, seed + 3, press=0.86, len_px=(35, 110)))
    A = 1 - (1 - A) * (1 - hatch_set(st, b4, a3, step * 1.2, hw * 1.1, seed + 4, press=0.92, len_px=(30, 90)))
    A = graphite_grain(st, A) * 0.92
    # soft graphite shading under the hatching, in the deeper bands only
    sm = blur(np.clip((dn - t2) / max(1 - t2, 1e-3), 0, 1), 3 * st.u) ** 0.8 * TP['smudge']
    S = graphite_grain(st, sm) * 0.9
    tone = 1 - (1 - A) * (1 - S)
    if TP.get('keep', 0) > 0:
        tone = 1 - (1 - tone) * (1 - st.Ta0 * TP['keep'])
    log("tone: thresholds " + " ".join(f"{t:.2f}" for t in th) + "  hatched " +
        " ".join(f"{(b > 0.5)[valid].mean():.0%}" for b in (b1, b2, b3, b4)))
    return tone.astype(np.float32)


# ----------------------------------------------------------------------------- watercolour
def box_mask(st, box, f=0.03):
    H, W = st.H, st.W
    x0, y0, x1, y1 = box
    yy = np.linspace(0, 1, H, dtype=np.float32)[:, None]
    xx = np.linspace(0, 1, W, dtype=np.float32)[None, :]
    gx = (smoothstep(x0 - f, x0 + f, xx) if x0 > 0 else 1) * ((1 - smoothstep(x1 - f, x1 + f, xx)) if x1 < 1 else 1)
    gy = (smoothstep(y0 - f, y0 + f, yy) if y0 > 0 else 1) * ((1 - smoothstep(y1 - f, y1 + f, yy)) if y1 < 1 else 1)
    return (np.ones((H, W), np.float32) * gx * gy).astype(np.float32)


def region(st, name, opt):
    if name == 'sky':
        m = st.skyf.copy()
    elif name == 'veg':
        m = st.veg.copy()
    elif name == 'veg_dark':
        m = st.veg * smoothstep(0.42, 0.62, st.dn_raw)
    elif name == 'cool':
        ms = opt.get('minsat', 0.08)
        m = st.cool * smoothstep(ms, ms + 0.08, st.sat)
    elif name == 'warm':
        ms = opt.get('minsat', 0.3)
        m = (st.warm_raw & (st.sat > ms) & (st.val > 0.18)).astype(np.float32)
    elif name == 'glow':       # lit interiors: warm, saturated, light
        ms = opt.get('minsat', 0.33)
        m = (((st.hue > 18) & (st.hue < 60)) & (st.sat > ms) & (st.val > 0.5) & ~st.sky).astype(np.float32)
    elif name == 'shadow':
        t = opt.get('t', 0.6)
        m = smoothstep(t - 0.05, t + 0.05, blur(st.dn_raw, 2 * st.u)) * (1 - st.skyf)
    elif name == 'ground':
        m = (1 - st.skyf) * (1 - smoothstep(0.25, 0.45, st.sat)) * (1 - st.veg)
    elif name == 'all':
        m = 1 - st.skyf
    else:
        raise ValueError(name)
    if 'box' in opt:
        m = m * box_mask(st, opt['box'])
    return np.clip(m, 0, 1).astype(np.float32)


def simplify(st, m, scale, min_area):
    """A region as a painter would lay it in: small specks dropped, gaps closed, holes filled, at a coarser
    scale than the photograph (scale: px at 3072; min_area: share of the sheet)."""
    H, W, u = st.H, st.W, st.u
    f = 4 if scale * u >= 6 else 2
    h, w = max(8, H // f), max(8, W // f)
    s = cv2.resize(m, (w, h), interpolation=cv2.INTER_AREA)
    b = (s > 0.5).astype(np.uint8)
    r = max(1, int(round(scale * u / f)))
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    b = cv2.morphologyEx(b, cv2.MORPH_CLOSE, k)
    b = cv2.morphologyEx(b, cv2.MORPH_OPEN, k)
    amin = min_area * h * w
    n, lab, stt, _ = cv2.connectedComponentsWithStats(b, connectivity=8)
    small = np.where(stt[:, cv2.CC_STAT_AREA] < amin)[0]
    small = small[small > 0]
    if len(small):
        b[np.isin(lab, small)] = 0
    n, lab, stt, _ = cv2.connectedComponentsWithStats(1 - b, connectivity=4)
    holes = np.where(stt[:, cv2.CC_STAT_AREA] < 1.5 * amin)[0]
    holes = holes[holes > 0]
    if len(holes):
        b[np.isin(lab, holes)] = 1
    out = cv2.resize(b.astype(np.float32), (W, H), interpolation=cv2.INTER_LINEAR)
    return blur(out, 0.5 * f)


def wash(st, name, amt, opt, rng, sheet, focus):
    """Density field (0..1) of one transparent glaze.

    options: box (x0,y0,x1,y1) limit; fade (y0,y1) the glaze grows in from y0 to y1 (atmospheric depth);
    simp, min_area simplification; soft, warp edge softness and wander (px at 3072); levels a second, darker
    glaze where the photograph is darker; reserve luminance above which the paper is left white; edge pigment
    pooled at the drying edge; gran granulation; sky only: grad (top, bottom) strength, clouds (left as paper;
    negative: pigment in the clouds), gap (a hair of paper between sky and building)."""
    H, W, u = st.H, st.W, st.u
    m = region(st, name, opt)
    if m.max() < 0.05:
        return None
    is_sky = name == 'sky'
    wet = name == 'glow'
    if not is_sky:
        m = simplify(st, m, opt.get('simp', 10 if wet else 6), opt.get('min_area', 0.0015 if wet else 0.0008))
        if m.max() < 0.05:
            return None
    sft = opt.get('soft', 14 if wet else 4) * u
    wamp = opt.get('warp', 7) * u
    dx = (value_noise(H, W, 60 * u, rng, 3) - 0.5) * 2 * wamp
    dy = (value_noise(H, W, 60 * u, rng, 3) - 0.5) * 2 * wamp
    mw = warp(blur(m, sft), dx, dy)
    Lb = warp(blur(st.Lg, 2.5 * u), dx * 0.6, dy * 0.6)
    if is_sky:
        gap = opt.get('gap', 2) * u
        inner = cv2.erode((mw > 0.5).astype(np.uint8), cv2.getStructuringElement(
            cv2.MORPH_ELLIPSE, (int(2 * gap) | 1, int(2 * gap) | 1)))
        shape = blur(inner.astype(np.float32), max(1.0, 0.5 * sft)) * smoothstep(0.3, 0.6, mw)
        yy = np.linspace(0, 1, H, dtype=np.float32)[:, None]
        rows = np.where(st.sky.any(1))[0]
        y0 = rows.min() / H if len(rows) else 0.0
        yb = (rows.max() + 1) / H if len(rows) else 1.0
        g0, g1 = opt.get('grad', (1.0, 0.4))
        tg = np.clip((yy - y0) / max(yb - y0, 1e-3), 0, 1)
        D = shape * (g0 + (g1 - g0) * tg)
        sv = Lb[st.sky] if st.sky.any() else Lb.ravel()
        c0, c1 = np.percentile(sv, [45, 92])
        cl = smoothstep(c0, c1, blur(Lb, 6 * u))
        D = D * np.clip(1 - opt.get('clouds', 0.5) * cl, 0, 2)
        D = blur(D, 2.5 * u)
    elif wet:
        shape = np.clip(mw * 1.3, 0, 1)
        D = shape.copy()
    else:
        shape = smoothstep(0.38, 0.62, mw)
        D = shape.copy()
    if not is_sky:
        lv = opt.get('levels', 0.0)
        if lv > 0:
            dd = 1 - blur(st.Lg, 2 * u)
            vals = dd[shape > 0.5]
            if vals.size > 100:
                q = np.percentile(vals, 55)
                sec = simplify(st, (dd > q).astype(np.float32) * (m > 0.5), max(3, opt.get('simp', 6) * 0.7), 0.0004)
                sec = smoothstep(0.4, 0.6, warp(blur(sec, 2 * u), dx * 0.8, dy * 0.8))
                D = D * (1 - lv + lv * (0.55 + 0.9 * sec))
        r = opt.get('reserve', None)
        if r is not None:                       # highlights left as paper
            D = D * (1 - smoothstep(r - 0.06, r + 0.02, Lb))
    e = opt.get('edge', 0.0 if wet else 0.22)
    if e > 0:                                   # pigment pools at the drying edge
        rim = np.clip(shape - blur(shape, 3.5 * u), 0, 1)
        D = D + e * 2.2 * rim * shape
    gr = opt.get('gran', 0.2 if is_sky else 0.35)
    floc = value_noise(H, W, 14 * u, rng, 2)
    D = D * (1 + gr * (st.tooth - 0.5) * 1.4 + 0.5 * gr * (floc - 0.5))
    D = D * (0.85 + 0.3 * value_noise(H, W, 150 * u, rng, 2))        # back-runs and blooms, slight
    if 'grad' in opt and not is_sky:
        g0, g1 = opt['grad']
        D = D * (g0 + (g1 - g0) * np.linspace(0, 1, H, dtype=np.float32)[:, None])
    if 'fade' in opt:
        f0, f1 = opt['fade']
        yy = np.linspace(0, 1, H, dtype=np.float32)[:, None]
        nz = (value_noise(H, W, 120 * u, rng, 2) - 0.5) * 0.08
        D = D * smoothstep(f0, f1, yy + nz)
    D = np.clip(D * amt, 0, 1) * sheet * (0.8 + 0.2 * focus)
    return D.astype(np.float32)


# ----------------------------------------------------------------------------- compositing
def over(col, ink, a):
    a = a[..., None]
    return col * (1 - a) + (np.asarray(ink, np.float32) / 255.0)[None, None, :] * a


def process(name, debug=None):
    P = STUDIES[name]
    seed = zlib.crc32(name.encode()) & 0xffff
    rng = np.random.default_rng(seed)
    sd = os.path.join(SRC, name)
    od = os.path.join(DST, name)
    sk0 = Image.open(os.path.join(sd, 'sketch.jpg'))
    W, H = sk0.size
    lay = np.asarray(Image.open(os.path.join(sd, 'layers.png')).convert('RGB'))
    assert lay.shape[:2] == (H, W), (lay.shape, sk0.size)
    st = Study()
    st.H, st.W, st.u = H, W, max(H, W) / 3072.0
    st.La0 = lay[..., 0].astype(np.float32) / 255
    st.Ta0 = lay[..., 1].astype(np.float32) / 255
    ph = Image.open(os.path.join(sd, 'photo.jpg')).convert('RGB')
    st.photo = np.asarray(ph.resize((W, H), Image.LANCZOS)).astype(np.float32)
    log(f"{name} {W}x{H} (u={st.u:.2f}): {P['title']}")
    paper_tile, tooth_tile = PAPER
    paper = SK.tile(paper_tile, H, W) / 255.0
    st.tooth = SK.tile(tooth_tile, H, W)

    analyse(st, P)
    focus = focus_map(st, P)
    sheet_w = sheet_mask(st, rng, 0.07, 0.05)     # washes stop short of the sheet edge, raggedly
    sheet_t = sheet_mask(st, rng, 0.035, 0.03)    # hatching and added lines, a little closer to it
    sheet_l = sheet_mask(st, rng, 0.012, 0.008)   # the original lines: only a hair of margin

    A_pf, A_pr, A_s = line_hierarchy(st, P, rng)
    A_ph = photo_lines(st, P, rng, focus, sheet_t)
    dn = tone_field(st, P, focus, sheet_t)
    T = build_tone(st, P, dn, seed)

    # paperOf() (main.ts) reads 24 px at (4, 4) of the wall copy and of the full study: keep that corner paper
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    cz = 30.0 * max(H, W) / 1536.0 + 6
    corner = smoothstep(cz, cz * 1.9, np.maximum(xx, yy)).astype(np.float32)

    col = paper.copy()
    for (rname, pig, amt, opt) in P['washes']:
        D = wash(st, rname, amt, opt, rng, sheet_w * corner, focus)
        if D is None:
            continue
        pc = np.asarray(PIG[pig], np.float32)
        col = col * (1 - D[..., None] * (1 - pc[None, None, :]))
    lum = lambda c: c[..., 0] * 0.299 + c[..., 1] * 0.587 + c[..., 2] * 0.114
    wash_dark = np.clip(1 - lum(col) / np.maximum(lum(paper), 1e-3), 0, 1)

    ink_p, ink_s = INK[P.get('ink', 'neutral')]
    T = T * sheet_t * corner
    A_ph = A_ph * corner
    A_s = A_s * sheet_l * corner
    A_pr = A_pr * sheet_l * corner
    A_pf = A_pf * sheet_l * corner
    ink_m = tuple(0.55 * a + 0.45 * b for a, b in zip(ink_p, ink_s))
    col = over(col, SK.GRAPHITE, T)
    col = over(col, ink_s, A_ph)
    col = over(col, ink_s, A_s)
    col = over(col, ink_m, A_pr)
    col = over(col, ink_p, A_pf)
    A_p = 1 - (1 - A_pf) * (1 - A_pr)
    out = np.clip(col * 255 + 0.5, 0, 255).astype(np.uint8)

    # layers for the viewer's reveal (engine.ts VIEW_FS): r = all line coverage, g = tone, which here includes
    # the washes' value, so when the reveal begins the colour drains to graphite instead of the depth vanishing
    lines = 1 - (1 - A_p) * (1 - A_s * 0.92) * (1 - A_ph * 0.85)
    tone = 1 - (1 - T) * (1 - np.clip(wash_dark / 0.75, 0, 1) * 0.7)
    layers = np.stack([np.clip(lines * 255 + 0.5, 0, 255), np.clip(tone * 255 + 0.5, 0, 255),
                       np.zeros((H, W))], -1).astype(np.uint8)

    os.makedirs(od, exist_ok=True)
    im = Image.fromarray(out, 'RGB')
    im.save(os.path.join(od, 'sketch.jpg'), quality=92, optimize=True, progressive=True)
    ws = 1536 / max(W, H)
    im.resize((round(W * ws), round(H * ws)), Image.LANCZOS).save(
        os.path.join(od, 'sketch_wall.jpg'), quality=92, optimize=True, progressive=True)
    Image.fromarray(layers, 'RGB').save(os.path.join(od, 'layers.png'), optimize=True)
    if debug:
        os.makedirs(debug, exist_ok=True)
        dbg = np.zeros((H, W, 3), np.uint8)
        dbg[..., 0] = (st.sky * 255).astype(np.uint8)
        dbg[..., 1] = (st.veg * 255).astype(np.uint8)
        dbg[..., 2] = (st.cool * 255).astype(np.uint8)
        Image.fromarray(dbg).save(os.path.join(debug, f'{name}_masks.jpg'), quality=85)
        Image.fromarray((np.stack([A_pf, A_pr, A_s], -1) * 255).astype(np.uint8)).save(
            os.path.join(debug, f'{name}_lines.png'))
    corner_rgb = out[4:28, 4:28].reshape(-1, 3).mean(0)
    log(f"wrote {name}: corner {corner_rgb.round(1)}  sizes " + str(
        {f: os.path.getsize(os.path.join(od, f)) // 1024 for f in ('sketch.jpg', 'sketch_wall.jpg', 'layers.png')}))


PAPER = None


def main():
    global PAPER
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('studies', nargs='*', default=list(STUDIES))
    ap.add_argument('--debug', default=None, help='write mask and line-class images to this folder')
    ap.add_argument('--list', action='store_true', help='print each study\'s treatment and exit')
    a = ap.parse_args()
    if a.list:
        for k, v in STUDIES.items():
            print(f"{k}: {v['title']}\n  {v['why']}\n")
        return
    if not os.path.isdir(SRC):
        sys.exit(f"no originals at {SRC}: back up sketches/ to sketches_orig/ first")
    for n in a.studies:
        if n not in STUDIES:
            sys.exit(f"unknown study {n}")
    PAPER = SK.make_paper()
    for n in a.studies:
        process(n, a.debug)


if __name__ == '__main__':
    main()
