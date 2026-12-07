"""
Stand-in people for scale and life (bpy). Procedural figures with human proportions (1.55-1.90 m), clothing in a
muted palette, standing, walking (stride and arm swing) or seated. They are stand-ins, meant to be read at 25 m or
more; they are not scanned people and are not presented as such. Real scanned or filmed people would need
licensed assets (see the Phase 3 pipeline evaluation).
"""
from __future__ import annotations

import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "city2"))
import arch as A  # noqa: E402
import mats3  # noqa: E402

CLOTH = [(0.05, 0.05, 0.06), (0.12, 0.13, 0.16), (0.55, 0.52, 0.46), (0.75, 0.73, 0.68), (0.2, 0.25, 0.32),
         (0.35, 0.12, 0.1), (0.42, 0.36, 0.25), (0.08, 0.15, 0.12), (0.62, 0.6, 0.62), (0.9, 0.88, 0.84)]
SKIN = [(0.62, 0.43, 0.33), (0.45, 0.3, 0.21), (0.27, 0.17, 0.12), (0.72, 0.55, 0.45), (0.55, 0.38, 0.27)]
HAIR = [(0.03, 0.025, 0.02), (0.12, 0.08, 0.05), (0.3, 0.22, 0.14), (0.5, 0.48, 0.46)]


def _mats():
    m = {}
    for i, c in enumerate(CLOTH):
        m[f"c{i}"] = mats3.principled(f"cloth_{i}", c, rough=0.8)
    for i, c in enumerate(SKIN):
        m[f"s{i}"] = mats3.principled(f"skin_{i}", c, rough=0.55)
    for i, c in enumerate(HAIR):
        m[f"h{i}"] = mats3.principled(f"hair_{i}", c, rough=0.6)
    return m


def _ell(cx, cy, z, rx, ry, n=10):
    t = np.linspace(0, 2 * np.pi, n, endpoint=False)
    return np.c_[cx + rx * np.cos(t), cy + ry * np.sin(t), np.full(n, z)]


def figure(mb, Mt, rng, x, y, z, heading, pose="stand", phase=0.0):
    """One figure at (x, y, z) in the builder's frame, facing `heading` (radians, 0 = +y)."""
    h = rng.uniform(1.58, 1.88)
    k = h / 1.72
    skin = Mt[f"s{rng.integers(len(SKIN))}"]
    hair = Mt[f"h{rng.integers(len(HAIR))}"]
    top = Mt[f"c{rng.integers(len(CLOTH))}"]
    bottom = Mt[f"c{rng.choice([0, 1, 2, 4, 6, 7])}"]
    skirt = rng.random() < 0.22
    coat = rng.random() < 0.3
    c, s = math.cos(heading), math.sin(heading)

    def P(px, py, pz):          # local (x right, y forward, z up) -> builder frame
        return np.array([x + (px * c + py * s), y + (-px * s + py * c), z + pz * k])

    def tube(pts, r, mat):
        mb.tube(np.array(pts), np.asarray(r) * k, mat, sides=7)

    sw = math.sin(phase) if pose == "walk" else 0.0
    seated = pose == "sit"
    hip_z = 0.47 if seated else 0.92
    for side in (-1, 1):
        if seated:
            pts = [P(side * 0.09, 0, hip_z), P(side * 0.1, 0.42, hip_z), P(side * 0.1, 0.45, 0.06)]
        else:
            st = side * 0.18 * sw
            pts = [P(side * 0.09, 0, hip_z), P(side * 0.095, st * 0.55 + 0.02, 0.5), P(side * 0.095, st, 0.07)]
        tube(pts, [0.078, 0.058, 0.045], bottom if not skirt else skin)
        foot = pts[-1]
        mb.seg_box(foot - [0, 0, 0.03 * k], foot + P(0, 0.2, 0) - P(0, 0, 0) - [0, 0, 0.03 * k], 0.085 * k, 0.07 * k, Mt["c0"])
    # torso (with a coat it reaches lower), skirt cone
    rings = [_ell(0, 0, hip_z - 0.04, 0.17, 0.11), _ell(0, 0, hip_z + 0.12, 0.15, 0.1), _ell(0, 0, hip_z + 0.38, 0.19, 0.115),
             _ell(0, 0, hip_z + 0.5, 0.2, 0.1), _ell(0, 0, hip_z + 0.54, 0.08, 0.07)]
    if coat and not seated:
        rings = [_ell(0, 0, 0.58, 0.2, 0.14)] + rings[1:]
    rr = [np.array([P(p[0], p[1], p[2]) for p in r]) for r in rings]
    mb.loft(rr, top, cap_top=True, cap_bot=True, smooth=True)
    if skirt and not seated:
        mb.loft([np.array([P(p[0], p[1], p[2]) for p in _ell(0, 0, hip_z + 0.1, 0.16, 0.11)]),
                 np.array([P(p[0], p[1], p[2]) for p in _ell(0, 0, 0.5, 0.24, 0.18)])], bottom, cap_bot=True)
    # arms
    for side in (-1, 1):
        a_sw = -side * 0.0 + (-0.22 * sw * side if pose == "walk" else 0.0)
        sh = P(side * 0.2, 0, hip_z + 0.48)
        el = P(side * 0.23, a_sw * 0.6, hip_z + 0.2)
        wr = P(side * 0.23, a_sw + (0.25 if seated else 0.02), hip_z - 0.05 + (0.15 if seated else 0))
        tube([sh, el, wr], [0.05, 0.04, 0.032], top)
        tube([wr, wr + (wr - el) * 0.25], [0.03, 0.025], skin)
    # neck and head, hair
    tube([P(0, 0, hip_z + 0.52), P(0, 0.01, hip_z + 0.6)], [0.045, 0.045], skin)
    hc = P(0, 0.015, hip_z + 0.7)
    ring = [hc + np.array([0, 0, dz * k]) + 0 for dz in (-0.1, -0.05, 0.0, 0.05, 0.1)]
    prof = [0.03, 0.085, 0.1, 0.085, 0.035]
    rings = []
    for cz, rp in zip(ring, prof):
        t = np.linspace(0, 2 * np.pi, 10, endpoint=False)
        rings.append(np.c_[cz[0] + rp * k * np.cos(t), cz[1] + rp * k * 1.1 * np.sin(t), np.full(10, cz[2])])
    mb.loft(rings, skin, cap_top=True, cap_bot=True)
    hz = hc + np.array([0, 0, 0.045 * k])
    hr = [np.c_[hz[0] + 0.105 * k * np.cos(t), hz[1] - 0.01 + 0.115 * k * np.sin(t), np.full(10, hz[2])],
          np.c_[hz[0] + 0.07 * k * np.cos(t), hz[1] - 0.01 + 0.08 * k * np.sin(t), np.full(10, hz[2] + 0.07 * k)]]
    mb.loft(hr, hair, cap_top=True)
    return h


def crowd(name, coll, spots, seed=3):
    """spots: list of (x, y, z, heading, pose) in the builder frame."""
    Mt = _mats()
    rng = np.random.default_rng(seed)
    mb = A.MB(name)
    for (x, y, z, hd, pose) in spots:
        figure(mb, Mt, rng, x, y, z, hd, pose, phase=rng.uniform(0, 2 * np.pi))
    return mb.build(coll, smooth_all=True)
