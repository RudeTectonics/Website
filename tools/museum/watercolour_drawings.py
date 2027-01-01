#!/usr/bin/env python3
"""Ink-and-watercolour exhibition drawings of the architecture studies (the Architecture Gallery's walls and panels).

The second exhibition language for the ten studies, after enhance_drawings.py's graphite-and-wash version: an
architect's ink sketch with transparent watercolour, in the manner of a travel sketchbook (fine dark pen line,
confident and slightly loose, precise where it matters; ochre, violet and warm-grey washes that bleed and run
downward; most of the paper left white). Everything is drawn over the study's own registered photograph, so the
geometry is the project's, never invented or moved: every ink line lies on an edge of the photograph (or on a stroke
of the original study, itself registered to it), every wash on one of its regions.

  1. ink       lines found in the photograph and ranked into an architect's weight hierarchy:
               - straight edges: LSD segments on an edge-preserving smoothing, merged into whole lines (collinear
                 pieces joined across small gaps, the two edges of a thin mullion merged into one centreline),
                 kept only where the photograph supports them along their length
               - curves: Canny chains of the smoothed photograph at two scales, cut at junctions and corners and
                 smoothed, plus the sky silhouette
               - the original study's heavy strokes (sketch.py's profile and primary lines) vote for the lines they
                 lie on, so the composition of the approved studies survives
               Each line is scored (length, contrast, support, contact with the sky, the original study's vote, the
               drawing's focus) and accepted greedily with overlap suppression into length budgets:
                 profile   silhouettes and the main form edges           ~4.0 px at 3072 (ink, continuous)
                 primary   structure: columns, slabs, mullion grid lines ~2.6 px
                 secondary detail                                         ~1.7 px
                 hairline  textures, distant context, repetitions         ~1.1 px, diluted ink, broken
               Long straight lines get an architect's overshoot at their ends; dense parallel families (louvres,
               curtain-wall repetition) are demoted and thinned. Rendered as anti-aliased variable-width pen strokes
               (slight pressure variation, a little wobble on long lines, tiny skips on the finest lines).
  2. hatching  light, sparse ink hatching only in the deepest shadows (the darkest few per cent of the photograph's
               value structure, simplified into clean shapes), one set, a cross set in the very darkest.
  3. washes    transparent glazes in a muted palette (ochre, limestone, warm grey, soft violet, olive, blue-grey),
               one pigment per region of the photograph (light local colour first, then violet / warm-grey shadow
               glazes by value), painted rather than tinted: wandering edges, some dried hard with pigment pooled at
               the rim, some soft (wet-in-wet), pigment settling at the bottom of each wash and running downward in
               drips, granulation in the paper's tooth, highlights reserved as white paper. The sky stays paper.
  4. sheet     the drawing vignettes out before the sheet edge (an organic field around the subject: lines thin and
               lift off, washes stop raggedly, the foreground dissolves into runs), so the white paper frames it.

Outputs per study (into site/public/museum/private/sketches/<study>/, inputs read from private_backup/sketches_orig/):
  sketch.jpg       the composite drawing, same size as the original (quality 92)
  sketch_wall.jpg  the same at 1536 px on the long side (the gallery wall)
  layers.png       r = ink line coverage, g = tone (hatching + the washes' value) for the viewer's drawing-to-photograph
                   reveal (engine.ts VIEW_FS)
  photo.jpg        never touched
The paper corner that main.ts's paperOf() samples (24 px at (4, 4)) stays clean paper. The project's technical
drawings (private/plates/*) and photographs are not touched: these are complementary exhibition drawings.

    python3 tools/museum/watercolour_drawings.py [STUDY ...] [--dst DIR] [--debug DIR] [--list]

    python3 tools/museum/watercolour_drawings.py --photo SRC [SRC ...] [--out DST | --suffix _wc] [--interior]

Photo-only mode draws any photograph with no study behind it (ink only from its own edges, same palette, hierarchy,
paper and runs; a recipe chosen from the picture: dusk / night scenes get a slate sky stroke behind the silhouette).
It writes SRC_wc.jpg next to SRC at the source's size (worked at 2400 px), plus SRC_wc_t.jpg at the size of SRC_t.jpg
when that thumbnail exists (the panel's thumbnail strip loads <src>_t.jpg). --interior: no sky.

--dst writes somewhere else (to compare versions without touching the site). Deterministic (seeded per study);
about 20-35 s per study on 4 CPU cores.
The previous graphite-and-wash outputs are kept in private_backup/sketches_v2_backup/ (enhance_drawings.py remakes
them from the same originals).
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
import sketch as SK  # noqa: E402  (paper tooth)
import enhance_drawings as ED  # noqa: E402  (photograph analysis: sky, regions; noise, warps, simplification)

ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SRC = os.path.join(ROOT, 'private_backup/sketches_orig')     # outside site/public: never built or published
DST = os.path.join(ROOT, 'site/public/museum/private/sketches')

smoothstep = SK.smoothstep
blur = ED.blur
value_noise = ED.value_noise
T0 = time.time()


def log(*a):
    print(f"[{time.time() - T0:6.1f}s]", *a, flush=True)


# ----------------------------------------------------------------------------- palette
PAPER_RGB = np.array([249, 248, 244], np.float32)    # bright natural white cold-press
INK_RGB = np.array([22, 20, 24], np.float32)         # near-black pen ink, faintly warm
PIG = {   # colour of each pigment at full strength over white (RGB 0..1); glazes multiply
    'ochre':     (0.89, 0.72, 0.42),   # muted yellow ochre
    'goldochre': (0.92, 0.67, 0.35),   # a warmer ochre for lit interiors
    'limestone': (0.87, 0.82, 0.71),
    'warmgrey':  (0.69, 0.65, 0.62),
    'violet':    (0.63, 0.54, 0.71),   # soft violet (the reference's shadow colour)
    'mauve':     (0.76, 0.60, 0.68),   # rose-violet
    'olive':     (0.63, 0.66, 0.46),   # desaturated olive
    'sage':      (0.74, 0.78, 0.64),
    'bluegrey':  (0.61, 0.68, 0.78),
    'slate':     (0.52, 0.55, 0.64),   # deep blue-grey (Payne's grey, dilute)
    'sienna':    (0.80, 0.57, 0.46),   # muted burnt sienna (tiled roofs, the copper ribbon)
}

# ----------------------------------------------------------------------------- the studies
# title / why       the treatment, in words (printed by --list)
# lines   budgets   (profile, primary, secondary, hairline) in image diagonals
#         fg        weight multiplier (top, bottom of the sheet): lines heavier toward the viewer
# field   centre    (x, y) of the drawing on the sheet; radii (rx, ry); dissolve (y0, y1): the foreground dissolves
#                   into white paper between these heights; margin: white margin (share of the short side)
# hatch   share     the darkest share of the (non-sky) drawing hatched; angle (deg); cross: share cross-hatched
# washes  (region, pigment, strength, options) glazes in painting order (see paint(); regions: region() / ED.region():
#         lit, shadow (t), cool, warm, glow, veg, veg_dark, ground, all, yellow, hue (h range), halo (width), sky)
# sky     options for the photograph's sky (enhance_drawings.find_sky), then grown to the roofline (refine_sky)
STUDIES = {
    'amador_facade': dict(
        title='Dusk curtain wall',
        why='A tall glazed facade at dusk: the mullion grid in fine ink, blue-grey glazes running down the glass, a '
            'warm ochre glow in the lobby, the figures a few lines dissolving into the paper.',
        lines=dict(budgets=(1.4, 7.0, 9.0, 9.0), fg=(0.9, 1.1)),
        field=dict(centre=(0.5, 0.48), radii=(0.62, 0.56), dissolve=(0.82, 0.97), margin=0.05),
        hatch=dict(share=0.05, angle=62, cross=0.015),
        washes=[
            ('cool', 'bluegrey', 0.6, dict(tone=(0.4, 1.0), reserve_q=0.7)),
            ('lit', 'ochre', 0.3, dict(lo=0.5, box=(0, 0.55, 1, 1), reserve_q=0.8)),
            ('glow', 'goldochre', 0.55, dict(minsat=0.22, box=(0, 0.55, 1, 1), wet=0.7, simp=8)),
            ('shadow', 'violet', 0.42, dict(t=0.55)),
            ('shadow', 'slate', 0.28, dict(t=0.78, simp=8)),
        ]),
    'bhhs_campus': dict(
        title='Campus landscape',
        why='An aerial view of a school among playing fields and gardens: olive and sage washes carry the landscape, '
            'muted sienna the tiled roofs, the city beyond left as fine line fading into white paper.',
        sky=dict(off=True),          # an aerial view: no sky, the distant city fades instead
        lines=dict(budgets=(1.2, 6.0, 9.0, 10.0), fg=(0.85, 1.1)),
        field=dict(centre=(0.55, 0.58), radii=(0.6, 0.62), dissolve=(0.86, 0.98), margin=0.045),
        hatch=dict(share=0.04, angle=45, cross=0.01),
        washes=[
            ('veg', 'olive', 0.45, dict(simp=6, fade=(0.2, 0.4), tone=(0.5, 1.0))),
            ('veg_dark', 'olive', 0.35, dict(simp=5, fade=(0.25, 0.42))),
            ('warm', 'sienna', 0.5, dict(minsat=0.32, simp=4, fade=(0.28, 0.42), min_area=0.0004)),
            ('lit', 'ochre', 0.22, dict(lo=0.55, reserve_q=0.6, fade=(0.3, 0.5))),
            ('shadow', 'violet', 0.35, dict(t=0.6, simp=6, fade=(0.28, 0.45))),
        ]),
    'gz_canopy': dict(
        title='Sky and canopy',
        why='A long, low canopy under a big summer sky: the sweep of the roof in one confident line, the deep soffit '
            'in a violet shadow glaze, the warm timber interior glowing ochre through the glass, the sky left as paper.',
        lines=dict(budgets=(1.2, 5.0, 7.0, 7.0), fg=(0.9, 1.1)),
        field=dict(centre=(0.45, 0.5), radii=(0.62, 0.62), dissolve=(0.84, 0.97), margin=0.04),
        hatch=dict(share=0.04, angle=60, cross=0.01),
        washes=[
            ('lit', 'limestone', 0.25, dict(lo=0.6, reserve_q=0.7)),
            ('shadow', 'violet', 0.5, dict(t=0.3, box=(0, 0, 1, 0.52), simp=12)),
            ('glow', 'goldochre', 0.6, dict(minsat=0.2, simp=6, wet=0.6, tone=(0.5, 1.0), box=(0.03, 0.4, 0.8, 0.74))),
            ('cool', 'bluegrey', 0.3, dict(simp=8)),
            ('shadow', 'warmgrey', 0.3, dict(t=0.65, simp=8)),
            ('veg', 'olive', 0.4, dict(simp=5)),
        ]),
    'javits_11th': dict(
        title='Glass cube under construction',
        why='A steel-and-glass volume rising on site: the frame in ink, the floors and the glass roof in fine line, '
            'warm-grey and violet glazes for the depth of the structure, one blue-grey accent in the glass roof.',
        sky=dict(blue=False, box=(0, 0, 0.84, 1)),    # the overcast sky, not the grey neighbour on the right
        lines=dict(budgets=(1.5, 6.0, 8.0, 8.0), fg=(0.9, 1.1)),
        field=dict(centre=(0.5, 0.45), radii=(0.6, 0.6), dissolve=(0.84, 0.97), margin=0.045),
        hatch=dict(share=0.05, angle=65, cross=0.015),
        washes=[
            ('cool', 'bluegrey', 0.55, dict(box=(0.2, 0.03, 0.9, 0.4), minsat=0.08, simp=10)),
            ('lit', 'ochre', 0.2, dict(lo=0.55, reserve_q=0.7)),
            ('shadow', 'warmgrey', 0.4, dict(t=0.45)),
            ('shadow', 'violet', 0.35, dict(t=0.68, simp=8)),
            ('warm', 'sienna', 0.45, dict(minsat=0.35, simp=4, min_area=0.0003)),
        ]),
    'javits_atrium': dict(
        title='Interior light',
        why='Inside the new atrium, daylight pouring through the glass wall and roof: the paper left for the light, '
            'limestone on the floor, blue-grey glazes for shade and glass, the crane boom touched in sienna.',
        lines=dict(budgets=(1.4, 4.5, 5.0, 4.0), fg=(0.9, 1.1)),
        field=dict(centre=(0.5, 0.5), radii=(0.62, 0.6), dissolve=(0.86, 0.98), margin=0.045),
        hatch=dict(share=0.04, angle=50, cross=0.01),
        washes=[
            ('lit', 'limestone', 0.42, dict(lo=0.5, reserve_q=0.6, fade=(0.3, 0.55))),
            ('cool', 'bluegrey', 0.55, dict(box=(0.55, 0, 1, 1), reserve_q=0.7)),
            ('shadow', 'violet', 0.45, dict(t=0.5, min_area=0.002)),
            ('warm', 'sienna', 0.75, dict(minsat=0.38, simp=4, min_area=0.0003)),
        ]),
    'javits_ballroom': dict(
        title='Framed view',
        why='Looking out through the deep steel trusses to the city: the trusses in firm ink with the only real '
            'hatching, the city beyond in hairlines and pale blue-grey, the brick and fireproofed steel in sienna.',
        lines=dict(budgets=(1.6, 6.0, 8.0, 8.0), fg=(1.1, 1.0)),
        field=dict(centre=(0.5, 0.42), radii=(0.64, 0.6), dissolve=(0.8, 0.96), margin=0.045),
        hatch=dict(share=0.07, angle=55, cross=0.025),
        washes=[
            ('warm', 'sienna', 0.42, dict(minsat=0.32, simp=10, min_area=0.002, box=(0, 0, 1, 0.78))),
            ('lit', 'ochre', 0.2, dict(lo=0.55, reserve_q=0.7)),
            ('shadow', 'warmgrey', 0.4, dict(t=0.55)),
            ('shadow', 'violet', 0.35, dict(t=0.75, simp=8)),
        ]),
    'javits_corner': dict(
        title='Cool glass',
        why='A clear glass corner volume against the sky: the mullion grid ruled in fine ink, the two faces in '
            'blue-grey and violet glazes that run down the glass, reflections left as paper, the sky white.',
        lines=dict(budgets=(1.4, 6.0, 8.0, 8.0), fg=(0.9, 1.1)),
        field=dict(centre=(0.5, 0.5), radii=(0.62, 0.55), dissolve=(0.83, 0.97), margin=0.05),
        hatch=dict(share=0.04, angle=75, cross=0.01),
        washes=[
            ('cool', 'bluegrey', 0.5, dict(reserve_q=0.72, box=(0, 0, 1, 0.84))),
            ('shadow', 'violet', 0.38, dict(t=0.55)),
            ('lit', 'ochre', 0.25, dict(lo=0.55, box=(0, 0.8, 1, 1))),
        ]),
    'longgang_entrance': dict(
        title='Copper ribbon',
        why='A sculpted bronze ribbon sweeping over the entrance at dusk: the ribbon in sienna and ochre glazes, the '
            'lit glazing in gold ochre, violet in the shade beneath, the sky white above the one sweeping profile.',
        lines=dict(budgets=(1.3, 5.5, 8.0, 8.0), fg=(0.9, 1.1)),
        field=dict(centre=(0.45, 0.48), radii=(0.62, 0.62), dissolve=(0.82, 0.97), margin=0.04),
        hatch=dict(share=0.04, angle=40, cross=0.01),
        washes=[
            ('warm', 'sienna', 0.45, dict(minsat=0.28, simp=10, min_area=0.003, box=(0, 0, 1, 0.65))),
            ('lit', 'ochre', 0.3, dict(lo=0.5, reserve_q=0.75)),
            ('glow', 'goldochre', 0.45, dict(minsat=0.26, simp=8, wet=0.7)),
            ('shadow', 'violet', 0.4, dict(t=0.55)),
        ]),
    'mbs_skyline': dict(
        title='Steel and cranes',
        why='A stadium roof in construction, a forest of steel, cranes and raked tiers: ink line weight carries the '
            'structure, sparse hatching in the deepest steel, warm-grey and violet glazes for depth, the yellow cranes '
            'in ochre and the red one in sienna.',
        lines=dict(budgets=(1.6, 6.0, 6.0, 4.0), fg=(0.9, 1.1)),
        field=dict(centre=(0.52, 0.45), radii=(0.62, 0.62), dissolve=(0.82, 0.97), margin=0.04),
        hatch=dict(share=0.06, angle=60, cross=0.02),
        washes=[
            ('hue', 'ochre', 0.65, dict(h=(28, 64), minsat=0.42, simp=4, min_area=0.0002, tone=(0.7, 1.0))),
            ('hue', 'sienna', 0.55, dict(h=(340, 15), minsat=0.4, simp=4, min_area=0.0002)),
            ('lit', 'limestone', 0.18, dict(lo=0.55, reserve_q=0.7)),
            ('shadow', 'warmgrey', 0.42, dict(t=0.63, simp=14, min_area=0.003)),
            ('shadow', 'violet', 0.35, dict(t=0.78, simp=8)),
        ]),
    'zmd_entrance': dict(
        title='Canopy at dusk',
        why='A louvred canopy sweeping over a glazed hall: the canopy left as white paper under its fine louvre lines, '
            'the lit hall glowing gold ochre beneath, violet shade under the soffit, a touch of violet sky behind the '
            'sweep.',
        lines=dict(budgets=(1.3, 5.5, 8.0, 9.0), fg=(0.9, 1.1)),
        field=dict(centre=(0.47, 0.5), radii=(0.62, 0.62), dissolve=(0.82, 0.97), margin=0.04),
        hatch=dict(share=0.04, angle=65, cross=0.01),
        washes=[
            ('halo', 'violet', 0.25, dict(width=0.04, box=(0.35, 0, 1, 1))),
            ('glow', 'goldochre', 0.42, dict(minsat=0.3, simp=8, wet=0.7, tone=(0.5, 1.0))),
            ('shadow', 'violet', 0.45, dict(t=0.55, box=(0, 0, 1, 0.8))),
        ]),
}
for _k, _v in STUDIES.items():        # the photograph analysis keeps the options tuned for each study
    _v.setdefault('sky', ED.STUDIES[_k].get('sky', {}))
    _v.setdefault('focus', ED.STUDIES[_k]['focus'])

# pen widths (px at 3072) and ink density per class
PEN = {'profile': (4.0, 1.0), 'primary': (2.6, 0.97), 'secondary': (1.7, 0.9), 'hairline': (1.1, 0.62)}
CLASSES = ('profile', 'primary', 'secondary', 'hairline')


class Study:
    pass


# ----------------------------------------------------------------------------- loading and analysis
def load(name):
    sd = os.path.join(SRC, name)
    sk0 = Image.open(os.path.join(sd, 'sketch.jpg'))
    W, H = sk0.size
    lay = np.asarray(Image.open(os.path.join(sd, 'layers.png')).convert('RGB'))
    assert lay.shape[:2] == (H, W), (lay.shape, sk0.size)
    st = Study()
    st.name = name
    st.H, st.W, st.u = H, W, max(H, W) / 3072.0
    st.diag = math.hypot(W, H)
    st.La0 = lay[..., 0].astype(np.float32) / 255
    st.Ta0 = lay[..., 1].astype(np.float32) / 255
    ph = Image.open(os.path.join(sd, 'photo.jpg')).convert('RGB')
    st.photo = np.asarray(ph.resize((W, H), Image.LANCZOS)).astype(np.float32)
    return st


def refine_sky(st, reach=45):
    """Grow the sky mask (ED.find_sky stops short of the roofline where the sky is hazy near it) out to the
    photograph's real silhouette: a watershed between the sky and pixels well inside the building."""
    if not st.sky.any():
        return
    u = st.u
    sky = st.sky.astype(np.uint8)
    dist = cv2.distanceTransform(1 - sky, cv2.DIST_L2, 5)
    markers = np.zeros((st.H, st.W), np.int32)
    markers[cv2.erode(sky, np.ones((3, 3), np.uint8), iterations=max(1, int(3 * u))) > 0] = 1
    markers[(sky == 0) & (dist > reach * u)] = 2
    ph8 = np.clip(st.photo, 0, 255).astype(np.uint8)
    img = cv2.bilateralFilter(ph8, 7, 30, 5)
    cv2.watershed(img, markers)
    new = markers == 1
    # watershed marks the image's 1-px border as a boundary (-1): the frame is not a silhouette, restore it
    new[0, :], new[-1, :] = new[1, :], new[-2, :]
    new[:, 0], new[:, -1] = new[:, 1], new[:, -2]
    new = cv2.morphologyEx(new.astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8)).astype(bool)
    grown = (new & ~st.sky).mean()
    st.sky = new
    st.skyf = blur(new.astype(np.float32), 1.5 * u)
    for k in ('veg', 'cool', 'yellow'):
        setattr(st, k, getattr(st, k) * (1 - st.skyf))
    st.warm_raw = st.warm_raw & ~new
    log(f"sky refined: {new.mean():.1%} of the sheet (+{grown:.1%})")


def gradients(st):
    """Edge evidence of the photograph: smoothed luminance and its gradient, a colour (Lab) gradient."""
    u = st.u
    ph8 = np.clip(st.photo, 0, 255).astype(np.uint8)
    lab = cv2.cvtColor(ph8, cv2.COLOR_RGB2LAB).astype(np.float32) / 255
    st.lab = lab
    Lf = lab[..., 0]
    st.Lsm = cv2.ximgproc.guidedFilter(Lf, Lf, max(2, int(round(2.5 * u))), 0.0012)
    # local contrast normalised (CLAHE), so a face in shade keeps its structure: used to find lines, not to rank form
    l8 = np.clip(st.Lsm * 255, 0, 255).astype(np.uint8)
    st.Ln = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8)).apply(l8).astype(np.float32) / 255
    gs = blur(0.5 * st.Lsm + 0.5 * st.Ln, 0.9 * u)
    st.gx = cv2.Sobel(gs, cv2.CV_32F, 1, 0, ksize=3) / 8
    st.gy = cv2.Sobel(gs, cv2.CV_32F, 0, 1, ksize=3) / 8
    gm = np.sqrt(st.gx ** 2 + st.gy ** 2)
    ca = blur(lab[..., 1], 1.2 * u)
    cb = blur(lab[..., 2], 1.2 * u)
    cg = np.sqrt((cv2.Sobel(ca, cv2.CV_32F, 1, 0, ksize=3) / 8) ** 2 + (cv2.Sobel(ca, cv2.CV_32F, 0, 1, ksize=3) / 8) ** 2
                 + (cv2.Sobel(cb, cv2.CV_32F, 1, 0, ksize=3) / 8) ** 2 + (cv2.Sobel(cb, cv2.CV_32F, 0, 1, ksize=3) / 8) ** 2)
    ns = ~st.sky
    ref = float(np.percentile(gm[ns] if ns.any() else gm, 98.5)) + 1e-6
    st.gref = ref
    st.gm = gm
    st.edge = np.clip((gm + 1.4 * cg) / ref, 0, 2).astype(np.float32)     # 1 ~ a strong edge
    # texture: the density of fine edges (louvres, cladding, foliage, crowds read as a texture, not as lines)
    g8 = np.clip(st.Lsm * 255, 0, 255).astype(np.uint8)
    can = cv2.Canny(g8, 0.25 * ref * 255 * 8 / 8, 0.5 * ref * 255, L2gradient=True) > 0
    can &= ~st.sky
    st.tex = blur(can.astype(np.float32), 14 * u)
    # oriented texture (louvres, fins, ribbed cladding): dense fine edges that all run one way
    sg = 12 * u
    Jxx, Jyy, Jxy = blur(st.gx * st.gx, sg), blur(st.gy * st.gy, sg), blur(st.gx * st.gy, sg)
    coh = np.sqrt((Jxx - Jyy) ** 2 + 4 * Jxy ** 2) / (Jxx + Jyy + 1e-7)
    st.otex = (coh * st.tex / max(float(np.median(st.tex[ns])), 1e-4)).astype(np.float32)


def drawing_field(st, P, rng):
    """Where the drawing is: 1 in the subject, falling to 0 in an organic, ragged shape before the sheet edge, the
    foreground dissolving into paper. Lines thin and lift off as it falls, washes stop raggedly."""
    H, W = st.H, st.W
    F = P['field']
    cx, cy = F['centre']
    rx, ry = F['radii']
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    nx = (xx / W - cx) / rx
    ny = (yy / H - cy) / ry
    r = (np.abs(nx) ** 3 + np.abs(ny) ** 3) ** (1 / 3)          # a rounded rectangle, not an oval
    s = min(H, W)
    n1 = value_noise(H, W, 0.16 * max(H, W), rng, 3) - 0.5
    n2 = value_noise(H, W, 0.05 * max(H, W), rng, 2) - 0.5
    f = 1 - smoothstep(0.62, 1.0, r + 0.22 * n1 + 0.07 * n2)
    d0, d1 = F['dissolve']
    f *= 1 - smoothstep(d0, d1, yy / H + 0.05 * n1 * 2 + 0.02 * n2)
    d = np.minimum(np.minimum(xx, W - 1 - xx), np.minimum(yy, H - 1 - yy))
    m = F['margin'] * s
    f *= smoothstep(0.35 * m, 1.1 * m, d + 0.35 * m * n2 * 2)
    cz = 30.0 * max(H, W) / 1536.0 + 8                            # paperOf() corner stays paper
    f *= smoothstep(cz, cz * 2.2, np.maximum(xx, yy))
    return np.clip(f, 0, 1).astype(np.float32)


# ----------------------------------------------------------------------------- line candidates
class Cand:
    __slots__ = ('pts', 'kind', 'L', 'c', 'sup', 'sky', 'orig', 'fld', 'dens', 'score', 'cls', 'straight', 'tex', 'fc', 'ow')


def sample_along(P, step):
    """Resample a polyline at ~step px. Returns points and unit normals."""
    P = np.asarray(P, np.float64)
    seg = np.hypot(*np.diff(P, axis=0).T)
    s = np.r_[0, np.cumsum(seg)]
    L = s[-1]
    M = max(2, int(L / step) + 1)
    ss = np.linspace(0, L, M)
    x = np.interp(ss, s, P[:, 0])
    y = np.interp(ss, s, P[:, 1])
    dx, dy = np.gradient(x), np.gradient(y)
    nn = np.hypot(dx, dy) + 1e-9
    return np.c_[x, y], np.c_[-dy / nn, dx / nn], L


def bilinear(img, x, y):
    x = np.asarray(x, np.float32).ravel()
    y = np.asarray(y, np.float32).ravel()
    n = len(x)
    w = 4096
    rows = max(1, -(-n // w))
    pad = rows * w - n
    if rows == 1:
        return cv2.remap(img, x.reshape(1, -1), y.reshape(1, -1), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)[0]
    X = np.r_[x, np.zeros(pad, np.float32)].reshape(rows, w)
    Y = np.r_[y, np.zeros(pad, np.float32)].reshape(rows, w)
    return cv2.remap(img, X, Y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).ravel()[:n]


def evidence(st, Q, N, half=2.0):
    """Edge evidence along sampled points: max over offsets within +-half px (times u) across the line of the
    photograph's edge strength (so a thin mullion, two edges, supports its centreline)."""
    u = st.u
    best = np.zeros(len(Q), np.float32)
    for o in np.linspace(-half * u, half * u, 5):
        v = bilinear(st.edge, Q[:, 0] + N[:, 0] * o, Q[:, 1] + N[:, 1] * o)
        best = np.maximum(best, v)
    return best


def lsd_lines(st):
    u = st.u
    g8 = np.clip(st.Ln * 255, 0, 255).astype(np.uint8)
    lsd = cv2.createLineSegmentDetector(cv2.LSD_REFINE_STD)
    segs = lsd.detect(g8)[0]
    segs = np.zeros((0, 4), np.float32) if segs is None else segs.reshape(-1, 4).astype(np.float64)
    # colour edges of equal value (a roof against a lawn) on the chroma image
    ch = np.sqrt((st.lab[..., 1] - 0.5) ** 2 + (st.lab[..., 2] - 0.5) ** 2)
    c8 = np.clip(ch / max(float(np.percentile(ch, 99.5)), 1e-3) * 255, 0, 255).astype(np.uint8)
    c8 = cv2.GaussianBlur(c8, (0, 0), 1.0 * u)
    s2 = lsd.detect(c8)[0]
    if s2 is not None:
        segs = np.vstack([segs, s2.reshape(-1, 4).astype(np.float64)])
    L = np.hypot(segs[:, 2] - segs[:, 0], segs[:, 3] - segs[:, 1])
    segs = segs[L >= 7 * u]
    segs = merge_collinear(segs, ang_tol=math.radians(1.6), d_tol=2.6 * u,
                           gap_fn=lambda a, b: min(40 * u, max(7 * u, 0.12 * max(a, b))))
    # a long member broken by an occluder (a figure, a reflection) is still one line: join long collinear pieces
    # across larger gaps when the gap itself is not contradicted (see support check in build_candidates)
    L = np.hypot(segs[:, 2] - segs[:, 0], segs[:, 3] - segs[:, 1])
    big, small = segs[L >= 50 * u], segs[L < 50 * u]
    big = merge_collinear(big, ang_tol=math.radians(0.9), d_tol=2.0 * u,
                          gap_fn=lambda a, b: min(110 * u, 0.45 * min(a, b)))
    return np.vstack([big, small]) if len(small) else big


def merge_collinear(segs, ang_tol, d_tol, gap_fn):
    """Join collinear pieces (and the two parallel edges of a thin member) into whole lines."""
    segs = [np.array(s, np.float64) for s in segs]
    for _pass in range(3):
        n = len(segs)
        if n == 0:
            break
        S = np.array(segs)
        d = S[:, 2:] - S[:, :2]
        L = np.hypot(d[:, 0], d[:, 1])
        th = np.mod(np.arctan2(d[:, 1], d[:, 0]), math.pi)
        nx, ny = -np.sin(th), np.cos(th)
        mid = (S[:, :2] + S[:, 2:]) / 2
        rho = mid[:, 0] * nx + mid[:, 1] * ny
        tb = np.floor(th / ang_tol).astype(int)
        nb = int(math.ceil(math.pi / ang_tol))
        rb = np.floor(rho / (4 * d_tol)).astype(int)
        bins = {}
        for i in range(n):
            bins.setdefault((tb[i] % nb, rb[i]), []).append(i)
        alive = np.ones(n, bool)
        order = np.argsort(-L)
        out = []
        for i in order:
            if not alive[i]:
                continue
            alive[i] = False
            a, b = S[i, :2].copy(), S[i, 2:].copy()
            members = [(a, b, L[i])]
            grown = True
            while grown:
                grown = False
                dv = b - a
                Li = math.hypot(*dv)
                if Li < 1e-6:
                    break
                dv /= Li
                nv = np.array([-dv[1], dv[0]])
                thi = math.atan2(dv[1], dv[0]) % math.pi
                rhoi = float(a @ nv)
                cand = []
                for dt in (-1, 0, 1):
                    for dr in (-1, 0, 1):
                        cand += bins.get(((int(thi / ang_tol) + dt) % nb, int(math.floor(rhoi / (4 * d_tol))) + dr), [])
                for j in cand:
                    if not alive[j]:
                        continue
                    dth = abs(th[j] - thi)
                    dth = min(dth, math.pi - dth)
                    if dth > ang_tol:
                        continue
                    pj, qj = S[j, :2], S[j, 2:]
                    if abs((pj - a) @ nv) > d_tol or abs((qj - a) @ nv) > d_tol:
                        continue
                    t0, t1 = sorted([(pj - a) @ dv, (qj - a) @ dv])
                    gap = max(t0 - Li, -t1, 0.0)
                    if gap > gap_fn(Li, L[j]):
                        continue
                    alive[j] = False
                    members.append((pj, qj, L[j]))
                    lo, hi = min(0.0, t0), max(Li, t1)
                    # refit: length-weighted mean offset, extreme projections
                    off = sum(w * (((p + q) / 2 - a) @ nv) for p, q, w in members) / sum(w for _, _, w in members)
                    a2 = a + dv * lo + nv * off
                    b2 = a + dv * hi + nv * off
                    a, b = a2, b2
                    grown = True
                    break
            out.append(np.r_[a, b])
        segs = out
    return np.array(segs) if segs else np.zeros((0, 4))


_N8 = ((-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1))   # circular order (dy, dx)


def trace_chains(edges, min_len):
    """Thin edge map -> simple pixel paths, each an ordered (x, y) array. Junctions (crossing number >= 3) are cut
    out, so every path is a single unbranched stroke; each is walked from an endpoint."""
    e = cv2.ximgproc.thinning(edges.astype(np.uint8) * 255) > 0
    p = np.pad(e, 1)
    nb = [p[1 + dy:p.shape[0] - 1 + dy, 1 + dx:p.shape[1] - 1 + dx] for dy, dx in _N8]
    cn = sum((~nb[i]) & nb[(i + 1) % 8] for i in range(8))
    junc = e & (cn >= 3)
    e2 = e & ~cv2.dilate(junc.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
    n, lab, stt, _ = cv2.connectedComponentsWithStats(e2.astype(np.uint8), connectivity=8)
    chains = []
    for i in range(1, n):
        if max(stt[i, cv2.CC_STAT_WIDTH], stt[i, cv2.CC_STAT_HEIGHT]) < min_len:
            continue
        x0, y0, w, h = stt[i, 0], stt[i, 1], stt[i, 2], stt[i, 3]
        sub = np.pad(lab[y0:y0 + h, x0:x0 + w] == i, 1)
        ys, xs = np.nonzero(sub)
        cnt = sum(sub[ys + dy, xs + dx] for dy, dx in _N8)
        ends = np.where(cnt == 1)[0]
        k0 = ends[0] if len(ends) else 0
        cy, cx = ys[k0], xs[k0]
        seen = np.zeros_like(sub)
        path = []
        while True:
            seen[cy, cx] = True
            path.append((cx, cy))
            nxt = None
            for dy, dx in ((-1, 0), (0, 1), (1, 0), (0, -1), (-1, 1), (1, 1), (1, -1), (-1, -1)):   # 4-nbrs first
                if sub[cy + dy, cx + dx] and not seen[cy + dy, cx + dx]:
                    nxt = (cy + dy, cx + dx)
                    break
            if nxt is None:
                break
            cy, cx = nxt
        if len(path) >= 2:
            chains.append(np.array(path, np.float64) - 1 + (x0, y0))
    return chains


def smooth_chain(c, u, sigma=2.5):
    if len(c) < 5:
        return c
    s = max(1.0, sigma * u)
    k = int(3 * s) | 1
    pad = np.pad(c, ((k, k), (0, 0)), mode='edge')
    g = cv2.getGaussianKernel(2 * k + 1, s)[:, 0]
    x = np.convolve(pad[:, 0], g, 'same')[k:-k]
    y = np.convolve(pad[:, 1], g, 'same')[k:-k]
    out = np.c_[x, y]
    out[0], out[-1] = c[0], c[-1]
    return out


def split_corners(c, u, max_turn=math.radians(38), win=6):
    """Cut a chain where it turns sharply (a corner is two lines, not a rounded curve)."""
    if len(c) < 2 * win + 2:
        return [c]
    w = max(3, int(win * u))
    if len(c) < 2 * w + 2:
        return [c]
    a = c[w:-w] - c[:-2 * w]
    b = c[2 * w:] - c[w:-w]
    ang = np.abs(np.arctan2(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0], (a * b).sum(1)))
    cut = np.where(ang > max_turn)[0] + w
    if not len(cut):
        return [c]
    pieces, last = [], 0
    for i in cut:
        if i - last > w:
            pieces.append(c[last:i + 1])
            last = i
    pieces.append(c[last:])
    return [p for p in pieces if len(p) >= 2]


def link_chains(chains, u, max_gap=9.0, max_ang=28.0):
    """Rejoin pieces of one line that trace_chains cut apart at junctions: endpoints close together whose tangents
    continue each other are linked (greedy, best pair first)."""
    chains = [np.asarray(c, np.float64) for c in chains if len(c) >= 2]
    if len(chains) < 2:
        return chains

    def tangent(c, end):
        k = min(len(c) - 1, max(2, int(8 * u)))
        return (c[-1] - c[-1 - k]) if end else (c[0] - c[k])           # outward direction

    changed = True
    while changed:
        changed = False
        ends = []
        for i, c in enumerate(chains):
            for e in (0, 1):
                p = c[-1] if e else c[0]
                t = tangent(c, e)
                n = math.hypot(*t)
                ends.append((i, e, p, t / n if n > 0 else t))
        g = max_gap * u
        cell = {}
        for k, (i, e, p, t) in enumerate(ends):
            cell.setdefault((int(p[0] // g), int(p[1] // g)), []).append(k)
        pairs = []
        ca = math.cos(math.radians(max_ang))
        for k, (i, e, p, t) in enumerate(ends):
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for k2 in cell.get((int(p[0] // g) + dx, int(p[1] // g) + dy), []):
                        if k2 <= k:
                            continue
                        i2, e2, p2, t2 = ends[k2]
                        if i2 == i:
                            continue
                        d = p2 - p
                        dist = math.hypot(*d)
                        if dist > g:
                            continue
                        if -(t @ t2) < ca:                                  # the two must continue each other
                            continue
                        if dist > 1.5 * u and (d / dist) @ t < ca * 0.9:   # ... across the gap too
                            continue
                        pairs.append((dist - 3 * u * (t @ -t2), k, k2))
        if not pairs:
            break
        pairs.sort()
        used = set()
        merged = {}
        for _, k, k2 in pairs:
            i, e, _, _ = ends[k]
            i2, e2, _, _ = ends[k2]
            if i in used or i2 in used:
                continue
            a = chains[i] if e == 1 else chains[i][::-1]
            b = chains[i2] if e2 == 0 else chains[i2][::-1]
            merged[i] = np.vstack([a, b])
            used.add(i)
            used.add(i2)
            changed = True
        chains = [merged[i] for i in merged] + [c for i, c in enumerate(chains) if i not in used]
    return chains


def classify_pieces(chains, u, smooth=2.0, max_turn=38.0, straight_dev=2.6, min_len=20):
    """Link, cut at corners, and tell straight pieces (returned as their fitted line) from curved ones."""
    out = []
    for c in link_chains(chains, u):
        for p in split_corners(smooth_chain(c, u, smooth), u, max_turn=math.radians(max_turn)):
            if len(p) < 4:
                continue
            L = float(np.hypot(*np.diff(p, axis=0).T).sum())
            if L < min_len * u:
                continue
            m = p.mean(0)
            _, _, vt = np.linalg.svd(p - m, full_matrices=False)
            d = vt[0]
            dev = np.abs((p - m) @ np.array([-d[1], d[0]]))
            if dev.max() < straight_dev * u * max(1.0, L / (400 * u)):
                t = (p - m) @ d
                out.append((np.array([m + d * t.min(), m + d * t.max()]), True))
            else:
                out.append((p, False))
    return out


def curve_chains(st):
    """Smooth contours of the photograph (canopies, ribbons, roofs, landscape), at two scales."""
    u = st.u
    out = []
    for sc, lo, hi, minl in ((1.0, 0.30, 0.62, 45), (2.0, 0.22, 0.5, 90)):
        s = max(1.0, sc * 1.4 * u)
        g = blur(0.5 * st.Lsm + 0.5 * st.Ln, s)
        f = 2 if sc > 1 else 1
        if f > 1:
            g = cv2.resize(g, (st.W // f, st.H // f), interpolation=cv2.INTER_AREA)
        g8 = np.clip(g * 255, 0, 255).astype(np.uint8)
        gx = cv2.Sobel(g8, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(g8, cv2.CV_32F, 0, 1, ksize=3)
        mag = np.sqrt(gx * gx + gy * gy)
        sky = cv2.resize(st.sky.astype(np.uint8), (g8.shape[1], g8.shape[0]), interpolation=cv2.INTER_NEAREST) > 0
        ref = float(np.percentile(mag[~sky] if (~sky).any() else mag, 97))
        ed = cv2.Canny(g8, lo * ref, hi * ref, L2gradient=True) > 0
        ed &= ~cv2.dilate(sky.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
        chains = [c * f + (f - 1) / 2.0 for c in trace_chains(ed, 12 * u / f)]
        for p, straight in classify_pieces(chains, u, min_len=minl):
            if True:
                if straight or len(p) < 6:
                    continue
                Q, _, L = sample_along(p, 6 * u)
                if len(Q) < 4:
                    continue
                d = np.diff(Q, axis=0)
                ang = np.unwrap(np.arctan2(d[:, 1], d[:, 0]))
                wig = np.abs(np.diff(ang)).sum() / max(L / (100 * u), 1e-3)      # turning per 100 px
                net = abs(ang[-1] - ang[0]) / max(L / (100 * u), 1e-3)
                if wig > 0.55 + 1.2 * net:          # a reflection, a scribble of foliage: not a drawn curve
                    continue
                out.append(p)
    return out


def sky_silhouette(st):
    """The building against the sky: the boundary of the sky mask, away from the frame."""
    u = st.u
    if not st.sky.any():
        return []
    m = cv2.morphologyEx(st.sky.astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    e = cv2.morphologyEx(m, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)) > 0
    b = int(6 * u) + 2
    e[:b, :] = e[-b:, :] = False
    e[:, :b] = e[:, -b:] = False
    out = []
    for c in link_chains(trace_chains(e, 20 * u), u, max_gap=12):
        for p in split_corners(smooth_chain(c, u, 2.0), u, max_turn=math.radians(50), win=10):
            if len(p) < 8:
                continue
            p = smooth_chain(smooth_chain(p, u, 9.0), u, 6.0)           # a confident sweep, not the mask's edge
            Q, _, L = sample_along(p, 6 * u)
            if L < 50 * u or len(Q) < 4:
                continue
            d = np.diff(Q, axis=0)
            ang = np.unwrap(np.arctan2(d[:, 1], d[:, 0]))
            wig = np.abs(np.diff(ang)).sum() / max(L / (100 * u), 1e-3)
            if wig > 0.9:                                                 # a crane, a comb of fins: not a profile
                continue
            out.append(p)
    return out


def orig_strokes(st):
    """Skeletons of the original study's wide strokes (sketch.py's profile / primary lines), as a soft vote map."""
    u = st.u
    m = (st.La0 > 0.3).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
    dt = cv2.distanceTransform(m, cv2.DIST_L2, 5)
    wide = (dt >= 1.6 * u)
    wide = cv2.dilate(wide.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))) & m
    return wide.astype(np.float32)


def orig_lines(st):
    """The original study's strokes as clean centrelines, each with the width it was drawn at (sketch.py's weight
    class: profile ~7, primary ~4.2, detail ~2.4, construction ~1.3 px at 3072). Straight strokes by LSD on the
    softened skeleton (a stroke's two close edges merge into its centreline); curved strokes as skeleton chains."""
    u = st.u
    m = (st.La0 > 0.22).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
    dt = cv2.distanceTransform(m, cv2.DIST_L2, 5)
    sk = cv2.ximgproc.thinning(m * 255) > 0
    pieces = classify_pieces(trace_chains(sk, 6 * u), u, smooth=3.5, straight_dev=3.2, min_len=14)
    segs = np.array([np.r_[p[0], p[-1]] for p, straight in pieces if straight]) if pieces else np.zeros((0, 4))
    if len(segs):
        segs = merge_collinear(segs, ang_tol=math.radians(2.0), d_tol=2.6 * u,
                               gap_fn=lambda a, b: min(26 * u, max(6 * u, 0.1 * max(a, b))))
        L = np.hypot(segs[:, 2] - segs[:, 0], segs[:, 3] - segs[:, 1])
        big, small = segs[L >= 50 * u], segs[L < 50 * u]
        big = merge_collinear(big, ang_tol=math.radians(1.0), d_tol=2.2 * u,
                              gap_fn=lambda a, b: min(60 * u, 0.3 * min(a, b)))
        segs = np.vstack([big, small]) if len(small) else big
    dtb = cv2.dilate(dt, np.ones((5, 5), np.uint8))                 # the stroke's half-width near its centreline
    out = []
    for x1, y1, x2, y2 in segs:
        P = np.array([[x1, y1], [x2, y2]])
        Q, N, Ln = sample_along(P, 2.0 * u)
        if Ln < 14 * u:
            continue
        w = 2 * float(np.median(bilinear(dtb, Q[:, 0], Q[:, 1]))) - 1
        out.append((P, True, w / u))
    for p, straight in pieces:
        if straight:
            continue
        w = 2 * float(np.median(bilinear(dtb, p[:, 0], p[:, 1]))) - 1
        out.append((p, False, w / u))
    return out


def snap(st, P, straight, reach=3.0):
    """Move a line of the original study onto the photograph's edge (within reach px): a straight line by the best
    offsets of its two ends, a curve point by point (offsets smoothed along it)."""
    u = st.u
    E = st.edge_s
    if straight:
        a, b = P[0], P[-1]
        d = b - a
        L = math.hypot(*d)
        n = np.array([-d[1], d[0]]) / max(L, 1e-6)
        t = np.linspace(0.03, 0.97, max(6, int(L / (3 * u))))
        offs = np.linspace(-reach * u, reach * u, 7)
        oa, ob = np.meshgrid(offs, offs, indexing='ij')
        oa, ob = oa.ravel(), ob.ravel()
        o = oa[:, None] * (1 - t)[None, :] + ob[:, None] * t[None, :]
        X = a[0] + d[0] * t[None, :] + n[0] * o
        Y = a[1] + d[1] * t[None, :] + n[1] * o
        v = bilinear(E, X.ravel(), Y.ravel()).reshape(X.shape).mean(1)
        k = int(np.argmax(v))
        k0 = len(offs) // 2 * len(offs) + len(offs) // 2
        if v[k] > 1.12 * v[k0]:
            return np.array([a + n * oa[k], b + n * ob[k]])
        return P
    Q, N, L = sample_along(P, 3.0 * u)
    offs = np.linspace(-reach * u, reach * u, 9)
    X = Q[:, 0][:, None] + N[:, 0][:, None] * offs[None, :]
    Y = Q[:, 1][:, None] + N[:, 1][:, None] * offs[None, :]
    v = bilinear(E, X.ravel(), Y.ravel()).reshape(X.shape)
    best = offs[np.argmax(v, 1)]
    best = np.where(v.max(1) > 1.1 * v[:, len(offs) // 2], best, 0.0)
    k = max(3, int(9 / 3)) | 1
    best = cv2.medianBlur(best.astype(np.float32).reshape(-1, 1), 5).ravel() if len(best) >= 5 else best
    best = np.convolve(np.pad(best, (k, k), mode='edge'), np.ones(2 * k + 1) / (2 * k + 1), 'same')[k:-k]
    return Q + N * best[:, None]


def build_candidates(st, fld):
    u = st.u
    cands = []
    skyband = cv2.dilate(cv2.morphologyEx(st.sky.astype(np.uint8), cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)),
                         cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (int(9 * u) | 1, int(9 * u) | 1))).astype(np.float32)
    origw = blur(orig_strokes(st), 2.0 * u)
    origw = np.clip(origw / max(float(origw.max()), 1e-3) * 2.5, 0, 1)
    origa = np.clip(blur(st.La0, 2.0 * u) * 2.2, 0, 1)
    insky = cv2.erode(st.sky.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(np.float32)
    Lform = blur(st.Lsm, 4.5 * u)

    def add(P, kind, straight, ow=0.0):
        Q, N, L = sample_along(P, 3.0 * u)
        if L < 10 * u:
            return
        ev = evidence(st, Q, N, 2.2 if straight else 1.6)
        c = Cand()
        c.pts, c.kind, c.L, c.straight = np.asarray(P, np.float64), kind, L, straight
        c.c = float(np.mean(ev))
        c.sup = float(np.mean(ev > 0.22))
        c.sky = float(np.mean(bilinear(skyband, Q[:, 0], Q[:, 1])))
        c.orig = float(0.6 * np.mean(bilinear(origw, Q[:, 0], Q[:, 1])) + 0.4 * np.mean(bilinear(origa, Q[:, 0], Q[:, 1])))
        c.fld = float(np.mean(bilinear(fld, Q[:, 0], Q[:, 1])))
        c.tex = float(np.mean(bilinear(st.otex, Q[:, 0], Q[:, 1])))
        # form contrast: the value step across the line at the scale of masses (a texture's lines have none)
        o = 11 * u
        d1 = bilinear(Lform, Q[:, 0] + N[:, 0] * o, Q[:, 1] + N[:, 1] * o)
        d2 = bilinear(Lform, Q[:, 0] - N[:, 0] * o, Q[:, 1] - N[:, 1] * o)
        c.fc = float(np.mean(np.abs(d1 - d2)))
        if np.mean(bilinear(insky, Q[:, 0], Q[:, 1])) > 0.5:
            return
        c.dens = 0.0
        c.ow = ow
        cands.append(c)

    st.edge_s = blur(st.edge, 0.8 * u)
    nO = 0
    for P, straight, w in orig_lines(st):
        add(snap(st, P, straight), 'orig', straight, w)
    nO = len(cands)
    segs = lsd_lines(st)
    for x1, y1, x2, y2 in segs:
        add(np.array([[x1, y1], [x2, y2]]), 'line', True)
    nl = len(cands)
    for P in curve_chains(st):
        add(P, 'curve', False)
    nc = len(cands) - nl
    for P in sky_silhouette(st):
        add(P, 'sky', False)
    log(f"candidates: {nO} from the original study, {nl - nO} lines, {nc} curves, {len(cands) - nl - nc} silhouette pieces")
    # texture: distinct parallel lines packed closely side by side (louvres, cladding, ribbed panels), not the
    # collinear pieces of one member nor the two faces of a mullion
    if cands:
        A = np.array([[c.pts[0, 0], c.pts[0, 1], c.pts[-1, 0], c.pts[-1, 1]] for c in cands])
        mid = (A[:, :2] + A[:, 2:]) / 2
        dv = A[:, 2:] - A[:, :2]
        Ls = np.maximum(np.hypot(dv[:, 0], dv[:, 1]), 1e-6)
        dv = dv / Ls[:, None]
        th = np.mod(np.arctan2(dv[:, 1], dv[:, 0]), math.pi)
        R = 34 * u
        cell = {}
        for i, (x, y) in enumerate(mid):
            cell.setdefault((int(x // (2 * R)), int(y // (2 * R))), []).append(i)
        for i, c in enumerate(cands):
            gx, gy = int(mid[i, 0] // (2 * R)), int(mid[i, 1] // (2 * R))
            js = []
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    js += cell.get((gx + dx, gy + dy), [])
            js = np.array([j for j in js if j != i], int)
            c.dens = 0.0
            if not len(js) or Ls[i] < 15 * u:
                continue
            dth = np.abs(th[js] - th[i])
            dth = np.minimum(dth, math.pi - dth)
            n = np.array([-dv[i, 1], dv[i, 0]])
            rel = mid[js] - mid[i]
            perp = np.abs(rel @ n)
            along = rel @ dv[i]
            over = (np.abs(along) < 0.5 * (Ls[i] + Ls[js]) - 0.3 * np.minimum(Ls[i], Ls[js]))
            ok = (dth < math.radians(8)) & (perp > 7 * u) & (perp < R) & over & (Ls[js] > 15 * u)
            if ok.any():
                # distinct neighbours: bin by perpendicular offset
                side = np.round((rel[ok] @ n) / (5 * u)).astype(int)
                c.dens = float(len(np.unique(side)))
    return cands


MIN_LEN = (60, 46, 38, 42)   # shortest line of each class (px at 3072): no scratchy fragments
OTEX = 1.3          # ... or a line lying in an oriented texture field (gradients(): st.otex)
TEX_DENS = 2.5      # a line with more distinct close parallel neighbours than this (and little form contrast) is texture


def _draw_occ(occ, p, width, val):
    """Mark a polyline in an occupancy map with its local direction (bins of 10 deg, 1..18; 0 = free)."""
    p = np.asarray(p, np.float64)
    for i in range(len(p) - 1):
        a, b = p[i], p[i + 1]
        ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 180
        v = int(ang // 10) + 1 if val is None else val
        cv2.line(occ, tuple(np.round(a * 4).astype(int)), tuple(np.round(b * 4).astype(int)), v,
                 max(1, int(round(width))), cv2.LINE_8, shift=2)


def _occupied(occ, Q, tol_bins=2):
    """Which samples of a polyline lie on an already drawn line of (nearly) the same direction."""
    xi = np.clip(np.round(Q[:, 0]).astype(int), 0, occ.shape[1] - 1)
    yi = np.clip(np.round(Q[:, 1]).astype(int), 0, occ.shape[0] - 1)
    o = occ[yi, xi].astype(int)
    d = np.gradient(Q, axis=0)
    ang = (np.degrees(np.arctan2(d[:, 1], d[:, 0])) % 180 // 10).astype(int) + 1
    diff = np.abs(o - ang)
    diff = np.minimum(diff, 18 - diff)
    return (o > 0) & (diff <= tol_bins)


def select_lines(st, P, cands, fld):
    """Rank and accept lines into the weight hierarchy, suppressing overlaps (parallel duplicates, the far edge of
    a thick member) but not crossings; textures are thinned to a hand's spacing and kept to hairlines."""
    u = st.u
    B = [b * st.diag for b in P['lines']['budgets']]
    for c in cands:
        c.tex = c.kind != 'sky' and ((c.dens > TEX_DENS and c.fc < 0.07) or (c.tex > OTEX and c.fc < 0.09))
        tex = c.tex
        boost = (1 + 2.5 * c.sky * (c.kind != 'line' or c.c > 0.4)) * (0.55 + 1.2 * c.orig)
        kind_w = {'line': 1.0, 'curve': 0.75, 'sky': 1.8, 'orig': 3.0 if c.ow >= 2.2 else 1.2}[c.kind]
        c.score = (min(c.c, 1.4) ** 1.2 * c.sup ** 0.7 * (c.L / u) ** 1.0 * boost * kind_w * (0.25 if tex else 1.0)
                   * (0.15 + c.fld) ** 1.3)
    cands = [c for c in cands if c.sup > 0.35 and c.c > 0.16 and c.fld > 0.04
             and not (c.kind == 'orig' and c.ow < 2.2 and (c.sup < 0.55 or c.c < 0.3))]   # construction: real edges only
    cands.sort(key=lambda c: -c.score)
    occ = np.zeros((st.H, st.W), np.uint8)
    occ_t = np.zeros((st.H, st.W), np.uint8)       # texture spacing
    used = [0.0] * 4
    tex_used, tex_budget = 0.0, 0.3 * B[3]
    out = []
    for c in cands:
        tex = c.tex
        # the best class this line can reach, limited by its own character; then the next class with budget left
        if tex:
            top = 3
        elif c.kind == 'orig':      # the original study's own weight, from the width it was drawn at
            top = 0 if c.ow >= 6.0 else 1 if c.ow >= 4.0 else 2 if c.ow >= 2.2 else 3
            if top == 0 and not (c.sky > 0.2 or c.fc > 0.06 or c.L > 220 * u):
                top = 1
        elif c.kind == 'sky' and c.L > 40 * u:
            top = 0
        elif c.L > 120 * u and c.c > 0.45 and c.fc > 0.10:
            top = 0
        elif c.L > 45 * u and c.c > 0.3 and c.fc > 0.035:
            top = 1
        elif c.c > 0.22:
            top = 2
        else:
            top = 3
        k = top
        while k < 4 and used[k] >= B[k]:
            k += 1
        if k >= 4 or (tex and tex_used >= tex_budget):
            continue
        if c.L < MIN_LEN[k] * u * (1.3 if tex else 1.0) * (0.8 if c.kind == 'orig' else 1.0) or \
                (c.kind == 'curve' and c.L < 50 * u):
            continue
        Q, N, L = sample_along(c.pts, 2.0 * u)
        taken = _occupied(occ, Q)
        if tex:
            taken |= _occupied(occ_t, Q, tol_bins=1)
        free = ~taken
        if free.mean() < 0.35:
            continue
        pieces = []
        # a line mostly free keeps its whole length (a fascia's two edges both drawn, not alternating dashes)
        if free.mean() < 0.75:
            idx = np.where(free)[0]
            for r in np.split(idx, np.where(np.diff(idx) > 1)[0] + 1):
                if len(r) * 2.0 * u >= 18 * u:
                    pieces.append(Q[r[0]:r[-1] + 1])
        else:
            pieces = [c.pts]
        for p in pieces:
            pl = float(np.hypot(*np.diff(p, axis=0).T).sum())
            if pl < 10 * u:
                continue
            nc = Cand()
            nc.pts, nc.kind, nc.L, nc.c, nc.cls, nc.straight = p, c.kind, pl, c.c, CLASSES[k], c.straight
            nc.dens, nc.fld, nc.sky, nc.orig, nc.sup, nc.score, nc.tex, nc.fc, nc.ow = (c.dens, c.fld, c.sky, c.orig, c.sup,
                                                                                       c.score, c.tex, c.fc, c.ow)
            out.append(nc)
            used[k] += pl
            if tex:
                tex_used += pl
                _draw_occ(occ_t, p, 40 * u, None)        # the next louvre drawn is at least ~20 px away
            _draw_occ(occ, p, PEN[CLASSES[k]][0] * u + 10 * u, None)
    log("lines: " + ", ".join(f"{CLASSES[k]} {used[k] / st.diag:.1f}/{B[k] / st.diag:.1f} diag" for k in range(4))
        + f" ({len(out)} strokes, texture {tex_used / st.diag:.1f} diag)")
    return out


# ----------------------------------------------------------------------------- pen
def pen_stroke(c, st, fld, rng, fg):
    """A line as a pen stroke: points, half-widths, densities."""
    u = st.u
    w0, p0 = PEN[c.cls]
    P = np.asarray(c.pts, np.float64)
    if c.straight and c.cls in ('profile', 'primary', 'secondary'):
        # an architect's overshoot past the corner
        d = P[-1] - P[0]
        L = math.hypot(*d)
        if L > 30 * u:
            d /= L
            k = {'profile': 1.0, 'primary': 0.8, 'secondary': 0.45}[c.cls]
            ov = min(0.04 * L, 10 * u) * k
            P = np.array([P[0] - d * ov * rng.uniform(0.3, 1.0), P[-1] + d * ov * rng.uniform(0.2, 1.0)])
    Q, N, L = sample_along(P, 5.0 * u)
    M = len(Q)
    s = np.linspace(0, L, M)
    # slight freehand wobble on long lines (more on curves), none on short ones
    amp = (0.35 if c.straight else 0.45) * u * min(1.0, L / (300 * u))
    wob = amp * SK.smooth_noise(M, rng, max(2, 160 * u / 5.0)) + 0.12 * amp * SK.smooth_noise(M, rng, max(2, 40 * u / 5.0))
    Q = Q + N * wob[:, None]
    # pressure: a firm start, a slight lift at the end, a little variation along the line
    env = (0.82 + 0.18 * smoothstep(0, 10 * u, s)) * (0.55 + 0.45 * smoothstep(0, 14 * u, L - s))
    var = 1 + 0.10 * SK.smooth_noise(M, rng, max(2, 80 * u / 5.0))
    y = Q[:, 1] / st.H
    fgm = fg[0] + (fg[1] - fg[0]) * y
    f = bilinear(fld, Q[:, 0], Q[:, 1])
    thr = {'profile': 0.10, 'primary': 0.18, 'secondary': 0.3, 'hairline': 0.42}[c.cls]
    j = rng.uniform(-0.06, 0.06)
    lift = smoothstep(thr - 0.12 + j, thr + 0.12 + j, f)          # lines thin and lift off as the field falls
    hw = 0.5 * w0 * u * env * var * fgm * (0.45 + 0.55 * lift)
    pr = p0 * np.clip(env * (0.95 + 0.05 * var), 0, 1) * lift
    if c.cls == 'hairline' and L > 80 * u:
        # the finest pen skips a little on the paper's tooth: tiny breaks
        sk = SK.smooth_noise(M, rng, max(2, 18 * u / 5.0))
        pr = pr * (1 - smoothstep(1.6, 2.0, sk) * 0.7)
    return Q, hw, pr


def render_pen(strokes, H, W):
    """Anti-aliased variable-width strokes; coverage per class, combined with max (one pen, no build-up)."""
    A = np.zeros((H, W), np.float32)
    for P, hw, pr in strokes:
        if len(P) < 2:
            continue
        for i in range(len(P) - 1):
            a, b = P[i], P[i + 1]
            if pr[i] < 0.02 and pr[i + 1] < 0.02:
                continue
            hm = max(hw[i], hw[i + 1]) + 1.5
            sx0 = max(0, int(math.floor(min(a[0], b[0]) - hm)))
            sx1 = min(W, int(math.ceil(max(a[0], b[0]) + hm)) + 1)
            sy0 = max(0, int(math.floor(min(a[1], b[1]) - hm)))
            sy1 = min(H, int(math.ceil(max(a[1], b[1]) + hm)) + 1)
            if sx1 <= sx0 or sy1 <= sy0:
                continue
            X = np.arange(sx0, sx1, dtype=np.float32)[None, :]
            Y = np.arange(sy0, sy1, dtype=np.float32)[:, None]
            dx, dy = b[0] - a[0], b[1] - a[1]
            l2 = dx * dx + dy * dy + 1e-9
            t = np.clip(((X - a[0]) * dx + (Y - a[1]) * dy) / l2, 0, 1)
            px = a[0] + t * dx - X
            py = a[1] + t * dy - Y
            d = np.sqrt(px * px + py * py)
            h = hw[i] + (hw[i + 1] - hw[i]) * t
            p = pr[i] + (pr[i + 1] - pr[i]) * t
            # a pen line narrower than a pixel is lighter, not thinner than a pixel
            he = np.maximum(h, 0.5)
            cov = np.clip(he + 0.5 - d, 0, 1) * p * np.minimum(1.0, h / 0.5)
            sub = A[sy0:sy1, sx0:sx1]
            np.maximum(sub, cov, out=sub)
    return A


def ink_layer(st, P, fld, rng):
    cands = build_candidates(st, fld)
    sel = select_lines(st, P, cands, fld)
    fg = P['lines']['fg']
    order = {k: i for i, k in enumerate(CLASSES)}
    sel.sort(key=lambda c: order[c.cls])
    strokes = [pen_stroke(c, st, fld, rng, fg) for c in sel]
    A = render_pen(strokes, st.H, st.W)
    return A, sel


# ----------------------------------------------------------------------------- hatching (deep shadow only)
def hatch_layer(st, P, fld, seed):
    """Light, sparse ink hatching in the deepest shadows only: the darkest share of the photograph's value
    structure, blocked into clean shapes; one set, a cross set in the very darkest."""
    u = st.u
    HP = P['hatch']
    ns = ~st.sky
    d = 1.0 - cv2.ximgproc.guidedFilter(st.L, blur(st.L, 1.5 * u), max(3, int(6 * u)), 0.004)
    c = max(3, int(7 * u) | 1)
    d = cv2.morphologyEx(d, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (c, c)))
    d[st.sky] = 0
    v = d[ns] if ns.any() else d.ravel()
    t1 = float(np.quantile(v, 1 - HP['share']))
    t2 = float(np.quantile(v, 1 - HP['cross']))
    t1 = max(t1, 0.45)
    t2 = max(t2, t1 + 0.06)
    b1 = ED.clean_band(st, d, t1, 2)
    b2 = ED.clean_band(st, d, t2, 3)
    fh = smoothstep(0.35, 0.7, fld)
    th = HP['angle']
    A = ED.hatch_set(st, b1 * fh, th, 7.0, 1.0, seed + 11, press=0.78, len_px=(40, 120), wob=0.12)
    A2 = ED.hatch_set(st, b2 * fh, th + 78, 6.0, 0.95, seed + 12, press=0.72, len_px=(30, 90), wob=0.12)
    A = 1 - (1 - A) * (1 - A2)
    log(f"hatching: {(b1 > 0.5)[ns].mean():.1%} of the drawing, cross {(b2 > 0.5)[ns].mean():.1%}")
    return np.clip(A * 0.9, 0, 1).astype(np.float32)


# ----------------------------------------------------------------------------- watercolour
WASH_GAIN = 1.25    # all glazes: delicate, but with enough value to model depth
GRAN = {'violet': 1.0, 'mauve': 0.9, 'bluegrey': 0.8, 'slate': 0.9, 'warmgrey': 0.7, 'sienna': 0.8, 'olive': 0.7,
        'sage': 0.6, 'ochre': 0.45, 'goldochre': 0.4, 'limestone': 0.5}   # ultramarines and earths granulate most


def region(st, name, opt):
    """The photograph's region a wash is painted in (0..1)."""
    if name == 'yellow':
        m = st.yellow.copy()
    elif name == 'hue':         # a material of one colour (yellow cranes, a red crane): hue range (deg, may wrap)
        h0, h1 = opt['h']
        hh = np.mod(st.hue - h0, 360)
        m = ((hh <= (h1 - h0) % 360) & (st.sat > opt.get('minsat', 0.4)) & (st.val > 0.25) & ~st.sky).astype(np.float32)
    elif name == 'shadow':      # shadow as masses: the darkness of the photograph at the scale of planes
        t = opt.get('t', 0.6)
        g = cv2.ximgproc.guidedFilter(st.Lsm.astype(np.float32), st.dn_raw.astype(np.float32), max(6, int(16 * st.u)), 0.02)
        m = smoothstep(t - 0.05, t + 0.05, g) * (1 - st.skyf)
    elif name == 'lit':         # lit surfaces of warm or neutral material (stone, metal, timber): the light glaze
        lo = opt.get('lo', 0.42)
        m = (1 - st.skyf) * smoothstep(lo, lo + 0.15, st.Lg) * (1 - st.cool) * (1 - st.veg)
    elif name == 'halo':        # the sky just behind the silhouette (a watercolourist's loose stroke of sky)
        w = opt.get('width', 0.08) * min(st.H, st.W)
        b = int(w) + 2                           # the frame is not a silhouette: sky continues beyond it
        sk = np.pad(st.sky.astype(np.uint8), b, mode='edge')
        dist = cv2.distanceTransform(sk, cv2.DIST_L2, 5)[b:-b, b:-b]
        m = st.sky * (1 - smoothstep(0.25 * w, w, dist))
    else:
        m = ED.region(st, name, opt)
        return m
    if 'box' in opt:
        m = m * ED.box_mask(st, opt['box'])
    return np.clip(m, 0, 1).astype(np.float32)


def streak_noise(H, W, cell, rng, octaves=3, stretch=4.0):
    """Value noise elongated vertically: the trace of a loaded brush pulled down the sheet."""
    h = max(8, int(H / stretch))
    n = value_noise(h, W, cell, rng, octaves)
    return cv2.resize(n, (W, H), interpolation=cv2.INTER_CUBIC)


def runs(D, st, rng, length, strength):
    """Pigment running down from the lower edges of a wash: per column a run length (most short, a few long
    drips), lighter than the wash, with a darker bead where each run stops."""
    H, W, u = st.H, st.W, st.u
    step = max(1, int(round(2 * u)))
    col = value_noise(1, W, 14 * u, rng, 2)[0]
    spikes = value_noise(1, W, 5 * u, rng, 1)[0]
    Lc = length * u * (0.25 + 1.4 * col ** 2.5 + 1.2 * smoothstep(0.82, 0.97, spikes))
    dec = np.exp(-step / np.maximum(Lc, 1.0)).astype(np.float32)[None, :]
    R = D.copy()
    cur = D.copy()
    n = int(min(H * 0.5, Lc.max() * 2.2) / step)
    for _ in range(n):
        cur[step:] = cur[:-step] * dec
        cur[:step] = 0
        np.maximum(R, cur, out=R)
    run = np.clip(R - D, 0, 1)
    run = cv2.GaussianBlur(run, (0, 0), sigmaX=1.2 * u, sigmaY=2.5 * u)
    below = np.vstack([run[step * 2:], np.zeros((step * 2, W), np.float32)])
    tip = np.clip(run - below, 0, 1) * smoothstep(0.02, 0.12, run)
    return D + strength * (0.75 * run + 1.2 * tip)


def planar(st, m, scale, min_area):
    """A region as a painter lays it in: simplified at a coarse scale (specks dropped, holes filled), then its edges
    drawn to the photograph's own edges where there are some (an edge-aware filter guided by the photograph), so a
    wash covers a plane, not the photograph's detail."""
    u = st.u
    s = ED.simplify(st, m, scale, min_area)
    g = cv2.ximgproc.guidedFilter(st.Lsm.astype(np.float32), s.astype(np.float32), max(4, int(12 * u)), 0.01)
    return np.clip(g, 0, 1).astype(np.float32)


def paint(st, name, pig, amt, opt, rng, fldw):
    """Density (0..1) of one transparent glaze, painted: wandering edges, some dried hard with pigment pooled at
    the rim (darker at the bottom, where pigment settles), some soft (wet-in-wet), modelled by the photograph's
    values (a second, darker glaze where it is darker), uneven pigment, short downward runs, granulation in the
    tooth, highlights reserved as paper, stopping raggedly inside the drawing field.

    options: box limit; simp, min_area simplification; warp, soft, wet edge wander / softness / share of soft edge;
    tone (lo, hi) density over the region's light..dark values; reserve luminance above which paper is left;
    edge pooled rim; run, runlen downward runs; gran granulation; fade (y0, y1) atmospheric fade-in."""
    H, W, u = st.H, st.W, st.u
    m = region(st, name, opt)
    if m.max() < 0.05:
        return None
    if name not in ('sky', 'halo'):
        m = planar(st, m, opt.get('simp', 10), opt.get('min_area', 0.0015))
        if m.max() < 0.05:
            return None
    wamp = opt.get('warp', 6) * u
    dx = (streak_noise(H, W, 40 * u, rng, 3) - 0.5) * 2 * wamp
    dy = (value_noise(H, W, 90 * u, rng, 3) - 0.5) * 2 * wamp * 1.6
    mw = ED.warp(blur(m, 1.5 * u), dx, dy)
    hard = smoothstep(0.42, 0.58, mw)
    soft = np.clip(blur(mw, opt.get('soft', 9) * u) * 1.2, 0, 1)
    wet = smoothstep(0.5, 0.8, value_noise(H, W, 140 * u, rng, 2)) * opt.get('wet', 0.5)
    if name == 'halo':
        wet = np.full_like(wet, 0.85)
    shape = hard * (1 - wet) + soft * wet
    # modelling: the photograph's values inside the region, simplified, set the glaze's depth
    lo, hi = opt.get('tone', (0.38, 1.0))
    if name not in ('halo', 'sky') and lo < hi:
        dk = 1 - blur(st.Lg, 5 * u)
        sel = (hard > 0.5)
        if sel.sum() > 200:
            q0, q1 = np.percentile(dk[sel], [8, 92])
            t = np.clip((dk - q0) / max(q1 - q0, 1e-3), 0, 1)
            # two glazes, not a gradient: a light one over the region, a second laid where the value is darker,
            # as simple planes
            t2 = planar(st, (t > 0.5).astype(np.float32) * (m > 0.5), max(6, opt.get('simp', 10) * 0.8), 0.001)
            t2 = smoothstep(0.4, 0.6, ED.warp(t2, dx * 0.8, dy * 0.8))
            t = 0.3 * ED.warp(blur(t, 4 * u), dx, dy) + 0.7 * t2
            D = shape * (lo + (hi - lo) * t)
        else:
            D = shape * hi
    else:
        D = shape.copy()
    D = D * (0.8 + 0.4 * streak_noise(H, W, 22 * u, rng, 3))            # uneven pigment, in brush strokes
    # pigment settles to the bottom of a wash and dries there as a darker edge; every hard edge darkens a little
    r = max(2, int(5 * u))
    below = np.vstack([hard[r:], np.zeros((r, W), np.float32)])
    bottom = blur(np.clip(hard - below, 0, 1), 1.2 * u)
    rim = np.clip(hard - blur(hard, 3.5 * u), 0, 1)
    e = opt.get('edge', 0.22)
    D = D + (1 - wet) * e * (1.3 * rim + 1.2 * bottom) * np.maximum(D, 0.4 * shape)
    if opt.get('run', 0.25) > 0 and name != 'halo':
        D = runs(D, st, rng, opt.get('runlen', 16), opt.get('run', 0.25))
    g = opt.get('gran', GRAN.get(pig, 0.6))
    floc = value_noise(H, W, 4 * u, rng, 1)
    D = D * (1 + g * (0.45 * (st.tooth_s - 0.5) + 0.3 * (floc - 0.5)))
    if 'reserve' in opt:                       # highlights left as paper
        rv = opt['reserve']
        D = D * (1 - smoothstep(rv - 0.05, rv + 0.03, blur(st.Lg, 2 * u)))
    if 'reserve_q' in opt:                     # ... or the lightest share of the region (reflections, lit edges)
        Lb = ED.warp(blur(st.Lg, 3 * u), dx * 0.5, dy * 0.5)
        sel = hard > 0.5
        if sel.sum() > 200:
            rv = float(np.quantile(Lb[sel], opt['reserve_q']))
            keep = ED.simplify(st, (Lb > rv).astype(np.float32) * (m > 0.5), 3, 0.0002)
            D = D * (1 - smoothstep(0.35, 0.65, ED.warp(keep, dx * 0.4, dy * 0.4)))
    if 'fade' in opt:                          # atmospheric depth: the distance paler
        f0, f1 = opt['fade']
        yy = np.linspace(0, 1, H, dtype=np.float32)[:, None]
        D = D * smoothstep(f0, f1, yy + (value_noise(H, W, 120 * u, rng, 2) - 0.5) * 0.08)
    D = D * fldw
    return np.clip(D * amt * WASH_GAIN, 0, 1).astype(np.float32)


def wash_field(st, fld, rng):
    """Where washes may go: the core of the drawing field, a ragged, dried edge (pigment pooled at the margin)."""
    u = st.u
    n = value_noise(st.H, st.W, 34 * u, rng, 3) - 0.5
    f = smoothstep(0.38, 0.58, fld + 0.22 * n)
    rim = np.clip(f - blur(f, 4 * u), 0, 1)
    return np.clip(f + 0.45 * rim, 0, 1.3).astype(np.float32)


def bottom_bleed(st, col, paper, fw, rng, length=70):
    """Where the painting dissolves at the bottom, its colour runs down into the white paper in drips (each column
    its own length, a darker bead at the tip), as the reference's washes do."""
    H, W, u = st.H, st.W, st.u
    a = -np.log(np.clip(col / paper, 1e-3, 1))                     # absorbance: the pigment load per channel
    yy = np.linspace(0, 1, H, dtype=np.float32)[:, None]
    rows = np.where(fw.max(1) > 0.5)[0]
    if not len(rows):
        return col
    ymid = (rows.min() + rows.max()) / 2 / H
    y0 = int(ymid * H)
    src = a[y0:] * smoothstep(ymid, ymid + 0.15, yy[y0:])[..., None]   # only the lower part of the painting runs
    step = max(1, int(round(2 * u)))
    colv = value_noise(1, W, 9 * u, rng, 2)[0]
    spikes = value_noise(1, W, 4 * u, rng, 1)[0]
    Lc = length * u * (0.15 + 1.1 * colv ** 3 + 1.6 * smoothstep(0.86, 0.98, spikes))
    dec = np.exp(-step / np.maximum(Lc, 1.0)).astype(np.float32)[None, :, None]
    R = src.copy()
    cur = src.copy()
    n = int(min(src.shape[0], Lc.max() * 2.2) / step)
    for _ in range(n):
        cur[step:] = cur[:-step] * dec
        cur[:step] = 0
        np.maximum(R, cur, out=R)
    run = np.zeros_like(a)
    run[y0:] = np.clip(R - a[y0:], 0, None)
    run = cv2.GaussianBlur(run, (0, 0), sigmaX=1.0 * u, sigmaY=2.0 * u)
    below = np.concatenate([run[step * 3:], np.zeros((step * 3, W, 3), np.float32)], 0)
    tip = np.clip(run - below, 0, None)
    out = a + 0.55 * run + 0.9 * tip
    return (paper * np.exp(-out)).astype(np.float32)


def watercolour(st, P, fld, rng, paper):
    fw = wash_field(st, fld, rng)
    col = paper.copy()
    for (rname, pig, amt, opt) in P['washes']:
        D = paint(st, rname, pig, amt, opt, rng, fw)
        if D is None:
            continue
        pc = np.asarray(PIG[pig], np.float32)
        col = col * (1 - D[..., None] * (1 - pc[None, None, :]))
        log(f"wash {rname:9s} {pig:9s} covers {(D > 0.08).mean():5.1%}")
    col = bottom_bleed(st, col, paper, fw, rng, P.get('bleed', 70))
    return col


# ----------------------------------------------------------------------------- driver
PAPER = None


def make_paper(H, W):
    """White cold-press: the tooth (granulation catches in it) and a very faint mottle."""
    _, tooth_tile = PAPER
    tooth = SK.tile(tooth_tile, H, W)
    rng = np.random.default_rng(3)
    mott = value_noise(H, W, 0.25 * max(H, W), rng, 3) - 0.5
    lum = 1.0 + 0.018 * (tooth - 0.5) + 0.010 * mott
    paper = PAPER_RGB[None, None, :] / 255.0 * lum[..., None]
    return paper.astype(np.float32), tooth


def draw(st, P, seed, rng, sky_fn=None):
    """The drawing of a loaded study or photograph: paper, analysis, ink, hatching, washes. Returns the RGB sheet
    (uint8), the reveal layers (r = ink, g = tone) and the selected lines."""
    H, W = st.H, st.W
    paper, st.tooth = make_paper(H, W)
    st.tooth_s = blur(st.tooth, 0.8 * st.u)          # pigment settles in the tooth's hollows, not in single fibres
    ED.analyse(st, P)
    if sky_fn is not None:
        sky_fn(st)
    refine_sky(st, P.get('sky_reach', 45))
    gradients(st)
    fld = drawing_field(st, P, rng)
    A, sel = ink_layer(st, P, fld, rng)
    Hh = hatch_layer(st, P, fld, seed)
    col = watercolour(st, P, fld, rng, paper)
    lum = lambda c: c[..., 0] * 0.299 + c[..., 1] * 0.587 + c[..., 2] * 0.114
    wash_dark = np.clip(1 - lum(col) / np.maximum(lum(paper), 1e-3), 0, 1)
    ink = INK_RGB / 255.0
    col = col * (1 - Hh[..., None]) + ink[None, None, :] * Hh[..., None]
    col = col * (1 - A[..., None]) + ink[None, None, :] * A[..., None]
    # paperOf() (main.ts) reads 24 px at (4, 4): keep that corner clean paper (the field is already 0 there)
    out = np.clip(col * 255 + 0.5, 0, 255).astype(np.uint8)
    # layers for the viewer's reveal (engine.ts VIEW_FS): r = ink line coverage, g = tone (hatching + the washes'
    # value), so as the reveal begins the colour drains to a monochrome drawing instead of the depth vanishing
    tone = 1 - (1 - Hh) * (1 - np.clip(wash_dark / 0.6, 0, 1) * 0.75)
    layers = np.stack([np.clip(A * 255 + 0.5, 0, 255), np.clip(tone * 255 + 0.5, 0, 255), np.zeros((H, W))],
                      -1).astype(np.uint8)
    return out, layers, sel


def debug_classes(st, sel, path):
    dbg = (st.photo * 0.35 + 255 * 0.65).astype(np.uint8).copy()
    colr = {'profile': (220, 0, 0), 'primary': (0, 60, 230), 'secondary': (0, 150, 0), 'hairline': (120, 120, 120)}
    for c in sel:
        cv2.polylines(dbg, [np.round(c.pts * 4).astype(np.int32)], False, (230, 140, 0) if c.tex else colr[c.cls],
                      max(1, int(2 * st.u)), cv2.LINE_AA, shift=2)
    s_ = 1500 / max(st.W, st.H)
    Image.fromarray(dbg).resize((int(st.W * s_), int(st.H * s_)), Image.LANCZOS).save(path, quality=88)


def process(name, dst, debug=None):
    P = STUDIES[name]
    seed = zlib.crc32(name.encode()) & 0xffff
    rng = np.random.default_rng(seed)
    t0 = time.time()
    st = load(name)
    H, W = st.H, st.W
    log(f"{name} {W}x{H} (u={st.u:.2f}): {P['title']}")
    out, layers, sel = draw(st, P, seed, rng)
    od = os.path.join(dst, name)
    os.makedirs(od, exist_ok=True)
    im = Image.fromarray(out, 'RGB')
    im.save(os.path.join(od, 'sketch.jpg'), quality=92, optimize=True, progressive=True)
    ws = 1536 / max(W, H)
    im.resize((round(W * ws), round(H * ws)), Image.LANCZOS).save(
        os.path.join(od, 'sketch_wall.jpg'), quality=92, optimize=True, progressive=True)
    Image.fromarray(layers, 'RGB').save(os.path.join(od, 'layers.png'), optimize=True)
    if debug:
        os.makedirs(debug, exist_ok=True)
        debug_classes(st, sel, os.path.join(debug, f'{name}_classes.jpg'))
    corner = out[4:28, 4:28].reshape(-1, 3).mean(0)
    log(f"wrote {name} in {time.time() - t0:.0f}s: corner {corner.round(1)}  sizes " + str(
        {f: os.path.getsize(os.path.join(od, f)) // 1024 for f in ('sketch.jpg', 'sketch_wall.jpg', 'layers.png')}))


# ----------------------------------------------------------------------------- photo-only mode
# Any photograph (a project image with no graphite study behind it) drawn in the same language: the ink comes only
# from the photograph's own edges (LSD lines, smooth contours, the sky silhouette; no original strokes to vote),
# the washes from its regions, with a recipe chosen from the picture itself (night / dusk scenes get a slate sky
# stroke behind the silhouette, interiors no sky). Worked at WORK px on the long side, written at the source's size.
WORK = 2400


def load_photo(path, work=WORK):
    im = Image.open(path).convert('RGB')
    w0, h0 = im.size
    s = work / max(w0, h0)
    W, H = round(w0 * s), round(h0 * s)
    st = Study()
    st.name = os.path.basename(path)
    st.H, st.W, st.u = H, W, max(H, W) / 3072.0
    st.diag = math.hypot(W, H)
    st.La0 = np.zeros((H, W), np.float32)       # no original study: nothing votes, nothing to snap
    st.Ta0 = np.zeros((H, W), np.float32)
    st.photo = np.asarray(im.resize((W, H), Image.LANCZOS)).astype(np.float32)
    return st, (w0, h0)


def photo_sky(st):
    """The sky of an arbitrary photograph, day or night: smooth, blue / neutral / glowing, connected to the top of
    the frame; clouds and lamps inside it filled. (find_sky assumes a light sky and the study's own marks.)"""
    u, H, W = st.u, st.H, st.W
    L, hue, sat = st.L, st.hue, st.sat
    m1 = blur(L, 3 * u)
    lstd = np.sqrt(np.maximum(blur(L * L, 3 * u) - m1 * m1, 0))
    blue = (hue > 175) & (hue < 295) & (sat > 0.08)
    neutral = (sat < 0.22) & (L > 0.5)
    glow = (L > 0.55) & (sat < 0.55) & ((hue < 60) | (hue > 300))     # a sunset band low in the sky
    green = (hue > 65) & (hue < 165) & (sat > 0.18)
    cand = (lstd < 0.035) & (blue | neutral | glow) & ~green & (L > 0.08)
    cand = cv2.morphologyEx(cand.astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    n, lab, stt, _ = cv2.connectedComponentsWithStats(cand, connectivity=4)
    top = set(np.unique(lab[:max(2, H // 60), :]).tolist()) - {0}
    keep = [i for i in top if stt[i, cv2.CC_STAT_AREA] > 0.004 * H * W]
    sky = np.isin(lab, keep)
    sky = cv2.morphologyEx(sky.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8)).astype(bool)
    inv = (~sky).astype(np.uint8)
    n2, lab2, st2, _ = cv2.connectedComponentsWithStats(inv, connectivity=4)
    for i in range(1, n2):                    # clouds, lamps, birds: islands inside the sky
        x, y, w, h, a = st2[i]
        if a < 0.03 * H * W and y > 0 and y + h < H - 1 and x > 0 and x + w < W - 1:
            sky[lab2 == i] = True
        elif a < 0.003 * H * W:
            sky[lab2 == i] = True
    band = max(3, int(0.06 * H))             # the frame's top rows (vignetting, a dark zenith) belong to the sky
    cols = sky[:band].any(0)
    if cols.any():
        first = np.argmax(sky[:band], axis=0)
        rows = np.arange(band)[:, None]
        sky[:band] |= (rows < first[None, :]) & cols[None, :]
    if sky.mean() < 0.01:
        sky[:] = False
    st.sky = sky
    st.skyf = blur(sky.astype(np.float32), 1.5 * u)
    for k in ('veg', 'cool', 'yellow'):
        setattr(st, k, getattr(st, k) * (1 - st.skyf))
    st.warm_raw = st.warm_raw & ~sky
    d = 1.0 - st.Lg                           # darkness, normalised over the drawn (non-sky) area
    v = d[~sky] if (~sky).any() else d.ravel()
    lo, hi = np.percentile(v, [4, 99.5])
    st.dn_raw = np.clip((d - lo) / max(hi - lo, 1e-6), 0, 1)
    log(f"photo sky: {sky.mean():.1%}")


def photo_recipe(st, interior=False):
    """The treatment of a photograph, from the picture: its light (day, dusk / night) and whether it has a sky
    (interior: none, so a white ceiling is drawn as a surface, not left as sky)."""
    ph8 = np.clip(st.photo, 0, 255).astype(np.uint8)
    L = cv2.cvtColor(ph8, cv2.COLOR_RGB2LAB)[..., 0].astype(np.float32) / 255
    # a quick sky probe: the smooth, bluish pixels of the top band; dark ones mean dusk or night
    hsv = cv2.cvtColor(ph8, cv2.COLOR_RGB2HSV_FULL).astype(np.float32)
    hue, sat = hsv[..., 0] * (360 / 256), hsv[..., 1] / 255
    m1 = blur(L, 3 * st.u)
    lstd = np.sqrt(np.maximum(blur(L * L, 3 * st.u) - m1 * m1, 0))
    b = max(4, st.H // 6)
    skyish = (hue[:b] > 175) & (hue[:b] < 295) & (sat[:b] > 0.1) & (lstd[:b] < 0.035)
    if skyish.mean() > 0.05:
        night = float(np.median(L[:b][skyish])) < 0.42
    else:
        night = float(np.median(L)) < 0.3
    night = night and not interior
    washes = []
    if night:     # the evening sky as a loose stroke behind the silhouette, the rest of the sky left as paper
        washes.append(('halo', 'slate', 0.32, dict(width=0.07)))
    washes += [
        ('lit', 'limestone', 0.28, dict(lo=0.5, reserve_q=0.7)),
        ('cool', 'bluegrey', 0.45, dict(tone=(0.4, 1.0), reserve_q=0.7)),
        ('veg', 'olive', 0.45, dict(simp=6)),
        ('veg_dark', 'olive', 0.3, dict(simp=5)),
        ('warm', 'sienna', 0.45, dict(minsat=0.38, simp=6, min_area=0.0006)),
        ('glow', 'goldochre', 0.5 if night else 0.42, dict(minsat=0.3, simp=8, wet=0.7)),
        ('shadow', 'violet', 0.26 if night else 0.4, dict(t=0.65 if night else 0.55)),
        ('shadow', 'warmgrey', 0.25, dict(t=0.8, simp=8)),
    ]
    return dict(
        title=st.name, why='photo-only drawing' + (' (dusk / night)' if night else ''),
        sky=dict(off=True),                    # photo_sky() finds it instead
        lines=dict(budgets=(1.3, 5.5, 7.5, 6.0), fg=(0.9, 1.1)),
        field=dict(centre=(0.5, 0.5), radii=(0.62, 0.6), dissolve=(0.84, 0.97), margin=0.045),
        hatch=dict(share=0.04, angle=50, cross=0.01),
        washes=washes, night=night, interior=interior)


def process_photo(src, dst, debug=None, work=WORK, interior=False):
    """Draw one photograph; write dst at the source's size (and dst's _t thumbnail when the source has one)."""
    t0 = time.time()
    seed = zlib.crc32(os.path.abspath(src).split('/museum/')[-1].encode()) & 0xffff
    rng = np.random.default_rng(seed)
    st, (w0, h0) = load_photo(src, work)
    P = photo_recipe(st, interior)
    log(f"{src} {w0}x{h0} -> work {st.W}x{st.H}: {P['why']}{' (interior)' if interior else ''}")
    out, _, sel = draw(st, P, seed, rng, sky_fn=None if interior else photo_sky)
    im = Image.fromarray(out, 'RGB').resize((w0, h0), Image.LANCZOS)
    os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
    im.save(dst, quality=92, optimize=True, progressive=True)
    stem, ext = os.path.splitext(src)
    th = stem + '_t' + ext
    if os.path.exists(th):                     # the panel's thumbnail strip loads <src>_t.jpg
        tw, tH = Image.open(th).size
        dstem, dext = os.path.splitext(dst)
        im.resize((tw, tH), Image.LANCZOS).save(dstem + '_t' + dext, quality=88, optimize=True)
    if debug:
        os.makedirs(debug, exist_ok=True)
        debug_classes(st, sel, os.path.join(debug, os.path.basename(os.path.splitext(dst)[0]) + '_classes.jpg'))
    log(f"wrote {dst} ({w0}x{h0}, {os.path.getsize(dst) // 1024} KB) in {time.time() - t0:.0f}s")


def main():
    global PAPER
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('studies', nargs='*', default=list(STUDIES))
    ap.add_argument('--dst', default=DST, help='output folder (default: the site\'s private sketches folder)')
    ap.add_argument('--debug', default=None, help='write line-class images to this folder')
    ap.add_argument('--list', action='store_true', help='print each study\'s treatment and exit')
    ap.add_argument('--photo', nargs='+', default=None, metavar='SRC',
                    help='photo-only mode: draw these photographs instead of the studies')
    ap.add_argument('--out', default=None, metavar='DST', help='photo-only: output path (one SRC only)')
    ap.add_argument('--suffix', default='_wc', help='photo-only: without --out, write SRC<suffix>.jpg next to SRC')
    ap.add_argument('--work', type=int, default=WORK, help='photo-only: working size, long side in px')
    ap.add_argument('--interior', action='store_true',
                    help='photo-only: an interior (no sky; light ceilings and walls are surfaces)')
    a = ap.parse_args()
    if a.photo:
        if a.out and len(a.photo) > 1:
            sys.exit('--out takes a single --photo')
        PAPER = SK.make_paper()
        for src in a.photo:
            stem, ext = os.path.splitext(src)
            process_photo(src, a.out or (stem + a.suffix + '.jpg'), a.debug, a.work, a.interior)
        return
    if a.list:
        for k, v in STUDIES.items():
            print(f"{k}: {v['title']}\n  {v['why']}\n")
        return
    if not os.path.isdir(SRC):
        sys.exit(f"no originals at {SRC}")
    for n in a.studies:
        if n not in STUDIES:
            sys.exit(f"unknown study {n}")
    PAPER = SK.make_paper()
    for n in a.studies:
        process(n, a.dst, a.debug)


if __name__ == '__main__':
    main()
