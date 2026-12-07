"""
Phase 3 signature towers: six landmark towers, each its own structural and formal idea, with a designed base,
entrance, podium, floor proportions, structure, curtain wall with depth (glass skin, mullions, slab edges and a
lit interior behind), materials and crown. They replace six Phase 2 sculptural towers on the same blocks; all
other Phase 2 towers and supporting buildings stay as they were.

  ribbon      "Ribbon"        white aluminium ribbons (balcony edges) that undulate floor by floor over clear glass;
                              the lowest ribbons peel out into the entrance canopy, the top ones open into a sky crown
  spire       "Organic Spire" a swelling, tapering round tower inside a bronze helical diagrid that splays into arches
                              at the base and gathers into a needle
  crystal     "Crystal"       a faceted prism of silver and blue-grey glass facets on a dark granite plinth, cut by an
                              inclined crown facet
  interwoven  "Interwoven"    two slender towers that wind around each other, tied by three sky bridges
  garden      "Vertical Garden" staggered deep terraces with planters, trees and timber soffits over green glass
  cantilever  "Cantilever"    three stacked volumes shifted over the street, with exposed steel trusses at the shifts

Local frame: x = plan s, y = plan a (the plaza is toward -y), z up; placed at the block centre.
"""
from __future__ import annotations

import math
import os
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "city2"))
import arch as A  # noqa: E402
import geom as G  # noqa: E402

S_COLS = [(-231.0, -169.0), (-151.0, -87.0), (87.0, 156.0), (174.0, 246.0), (264.0, 336.0), (354.0, 426.0)]


def block(row, col):
    a0 = 430.0 + 115.0 * row + 9.0
    a1 = 430.0 + 115.0 * (row + 1) - 9.0
    s0, s1 = S_COLS[col]
    return (a0 + a1) / 2, (s0 + s1) / 2, a1 - a0, s1 - s0


SITES = dict(ribbon=(3, 1), interwoven=(3, 2), spire=(6, 2), crystal=(1, 3), garden=(2, 4), cantilever=(4, 0))


def floors_list(z0, z1, h):
    n = max(1, int(round((z1 - z0) / h)))
    return list(np.linspace(z0, z1, n + 1))


def plinth(mb, M, w, d, h=1.2, mat="granite"):
    """The ground plane of the block: a granite-paved forecourt and a low plinth."""
    mb.prism(A.rrect(w, d, 2.0, 4), 0.0, 0.18, M["paving"])


def entrance(mb, M, x, y, w, depth=6.0, h=7.5, canopy=None, door_mat="stainless", face=-1):
    """A revolving-door entrance: glazed portal, two revolving drums, a canopy."""
    yy = y + face * 0.0
    mb.box((x, yy, h / 2), (w, 0.3, h), M["glass_clear"])
    for dx in (-w * 0.22, w * 0.22):
        ring = A.superellipse(3.2, 3.2, 2.0, 24) + [x + dx, yy + face * 1.2]
        mb.prism(ring, 0.18, 3.0, M["glass_clear"], cap_bot=False)
        mb.prism(A.superellipse(3.4, 3.4, 2.0, 24) + [x + dx, yy + face * 1.2], 3.0, 3.3, M[door_mat])
    if canopy:
        mb.box((x, yy + face * depth / 2, h + 0.25), (w + 4.0, depth, 0.5), M[canopy])
        mb.box((x, yy + face * depth / 2, h - 0.02), (w + 3.6, depth - 0.4, 0.02), M["lamp_soft"])


# ------------------------------------------------------------------------------------------------ 1 ribbon

def t_ribbon(M, coll, rng, H=340.0, w=46.0, d=34.0):
    name = "SIG_ribbon"
    fl = floors_list(12.0, H - 26.0, 3.6)
    core = A.resample(A.rrect(w, d, 10.0, 10), count=120)
    out = [A.facade(name, coll, lambda z: core, [0.18] + fl, M, rng, glass=M["glass_clear"], frame=M["alu_brushed"],
                    spandrel=None, band=0.0, fin_depth=0.12, fin_w=0.06, lit=0.6)]
    mb = A.MB(name + "_ribbons")
    nrm = A.normals2(core)
    th = np.arctan2(core[:, 1], core[:, 0])
    for k, z in enumerate(fl):
        # balcony depth varies around the plan and drifts floor by floor: liquid, never repeating
        ph = z / 19.0
        dd = 0.6 + 1.9 * (0.5 + 0.5 * np.sin(3 * th + ph) * np.cos(2 * th - 0.7 * ph + 1.1))
        if k < 4:                                          # the lowest ribbons stretch out over the entrance
            front = np.clip(-np.sin(th), 0, 1) ** 2
            dd = dd + front * (9.0 - 2.0 * k)
        edge = core + nrm * dd[:, None]
        ring_o = edge
        r0 = np.c_[core, np.full(len(core), z - 0.35)]
        r1 = np.c_[ring_o, np.full(len(core), z - 0.35)]
        r2 = np.c_[ring_o, np.full(len(core), z + 0.1)]
        r3 = np.c_[core, np.full(len(core), z + 0.1)]
        mb.loft([r0, r1, r2, r3], M["white_metal"], smooth=True)
        # glass balustrade on the ribbon's edge
        if k >= 4:
            mb.loft([r2, np.c_[ring_o, np.full(len(core), z + 1.1)]], M["glass_clear"], smooth=False)
    # sky crown: ribbons continue above the glass as an open frame around a garden
    for k, z in enumerate(np.arange(H - 26.0 + 3.6, H, 3.6)):
        ph = z / 19.0
        dd = 0.6 + 1.9 * (0.5 + 0.5 * np.sin(3 * th + ph) * np.cos(2 * th - 0.7 * ph + 1.1)) - 1.2 * k / 7
        ring_o = core + nrm * dd[:, None]
        inner = core - nrm * (0.8 + 0.5 * k)
        mb.loft([np.c_[inner, np.full(len(core), z - 0.3)], np.c_[ring_o, np.full(len(core), z - 0.3)],
                 np.c_[ring_o, np.full(len(core), z + 0.1)], np.c_[inner, np.full(len(core), z + 0.1)]], M["white_metal"])
    mb.prism(A.offset(core, -1.0), H - 26.0, H - 25.4, M["concrete_smooth"])
    # base: a 12 m glass lobby, the core in limestone, the entrance under the peeled ribbons
    mb.prism(A.offset(core, -6.0), 0.18, 12.0, M["limestone"])
    plinth(mb, M, 64.0, 90.0)
    entrance(mb, M, 0.0, -d / 2 - 0.2, 14.0, canopy=None)
    out.append([mb.build(coll)])
    return [o for g in out for o in g], H


# ------------------------------------------------------------------------------------------------ 2 spire

def t_spire(M, coll, rng, H=400.0, r0=25.0):
    name = "SIG_spire"
    Hg = H - 70.0                                          # glass top; the needle rises above

    def rad(z):
        t = z / Hg
        return r0 * (1.0 + 0.16 * math.sin(math.pi * min(t, 1) * 1.15)) * max(1 - t, 0) ** 0.42 + 2.0

    n = 96
    ang = np.linspace(0, 2 * np.pi, n, endpoint=False)
    circle = np.stack([np.cos(ang), np.sin(ang)], -1)
    fl = floors_list(18.0, Hg - 6.0, 4.2)
    out = A.facade(name, coll, lambda z: circle * rad(z), [18.0] + fl, M, rng, glass=M["glass_bronze"],
                   frame=M["bronze"], spandrel=M["dark_metal"], band=0.7, fin_depth=0.1, fin_w=0.05, fin_every=2)
    mb = A.MB(name + "_diagrid")
    # helical diagrid: 18 ribs each way, standing 1.6 m off the glass; at the base they splay out into arches
    nr = 18
    zs = np.linspace(0, Hg + 50.0, 160)
    for sgn in (-1, 1):
        for k in range(nr):
            pts = []
            for z in zs:
                a0 = 2 * np.pi * k / nr + sgn * (z / Hg) * 2.2 * np.pi
                if z < 18.0:
                    rr = rad(18.0) + 1.6 + 14.0 * ((18.0 - z) / 18.0) ** 1.6
                elif z <= Hg:
                    rr = rad(z) + 1.6
                else:
                    rr = max(0.4, (rad(Hg) + 1.6) * (1 - (z - Hg) / 50.0))
                pts.append([rr * math.cos(a0), rr * math.sin(a0), z])
            mb.tube(np.array(pts), np.linspace(0.75, 0.35, len(pts)), M["bronze"], sides=6)
    # needle and crown lantern
    mb.tube(np.array([[0, 0, Hg + 30.0], [0, 0, H]]), [1.2, 0.15], M["stainless"], sides=12)
    mb.prism(circle * (rad(Hg - 6.0) - 0.4), Hg - 6.0, Hg + 4.0, M["lamp_soft"], cap_bot=False)
    # base: a ring lobby under the arches, travertine floor, a reflecting ring of water
    mb.prism(circle * (rad(18.0) - 0.5), 0.18, 18.0, M["glass_clear"], cap_top=False, cap_bot=False)
    mb.prism(circle * (rad(18.0) * 0.45), 0.18, 18.0, M["travertine"])
    mb.prism(circle * (rad(18.0) + 20.0), 0.0, 0.18, M["travertine_pave"])
    ring_w = A.MB(name + "_pool")
    o1, o2 = circle * (rad(18.0) + 18.0), circle * (rad(18.0) + 15.5)
    ring_w.loft([np.c_[o2, np.full(n, 0.12)], np.c_[o1, np.full(n, 0.12)]], M["water"], smooth=False)
    return out + [mb.build(coll), ring_w.build(coll)], H


# ------------------------------------------------------------------------------------------------ 3 crystal

def _hull_section(P, hull, z):
    pts = []
    for s in hull.simplices:
        for i in range(3):
            p, q = P[s[i]], P[s[(i + 1) % 3]]
            if (p[2] - z) * (q[2] - z) < 0:
                t = (z - p[2]) / (q[2] - p[2])
                pts.append(p[:2] + t * (q[:2] - p[:2]))
    if len(pts) < 3:
        return None
    pts = np.unique(np.round(np.array(pts), 4), axis=0)
    c = pts.mean(0)
    o = pts[np.argsort(np.arctan2(pts[:, 1] - c[1], pts[:, 0] - c[0]))]
    return o


def t_crystal(M, coll, rng, H=262.0):
    from scipy.spatial import ConvexHull
    name = "SIG_crystal"
    z0 = 9.0
    pts = []
    base = np.array([[-26, -18], [6, -24], [26, -10], [22, 16], [-4, 24], [-24, 10]], float)
    mid = A.rot2(base * 1.08, 0.38)
    upper = A.rot2(base * 0.82, 0.8)
    for o, z in ((base, z0), (mid, 0.42 * H), (upper, 0.78 * H)):
        pts += [[x, y, z] for x, y in o]
    # the crown: an inclined cut, highest at the back-left corner
    pts += [[-14.0, 14.0, H], [8.0, 10.0, H - 26.0], [-18.0, -6.0, H - 30.0], [4.0, -12.0, H - 52.0], [16.0, 0.0, H - 44.0]]
    P = np.array(pts)
    hull = ConvexHull(P)
    sk = A.MB(name + "_skin")
    fr = A.MB(name + "_frame")
    it = A.MB(name + "_interior")
    # facets: coplanar groups share a glass type (silver / blue-grey alternate)
    eqs = np.round(hull.equations, 3)
    groups = {}
    for i, e in enumerate(map(tuple, eqs)):
        groups.setdefault(e, []).append(i)
    for gi, (e, tris) in enumerate(groups.items()):
        mat = M["glass_silver"] if gi % 2 == 0 else M["glass_blue"]
        for ti in tris:
            s = hull.simplices[ti]
            v = P[s]
            nrm = np.cross(v[1] - v[0], v[2] - v[0])
            if np.dot(nrm, hull.equations[ti][:3]) < 0:
                v = v[::-1]
            sk.add(v, [[0, 1, 2]], mat, rnd=rng.random())
    # facet edges as deep mullions (only true edges between non-coplanar facets)
    from collections import defaultdict
    edge_f = defaultdict(list)
    for ti, s in enumerate(hull.simplices):
        for i in range(3):
            edge_f[tuple(sorted((s[i], s[(i + 1) % 3])))].append(tuple(eqs[ti]))
    for (i, j), fs in edge_f.items():
        if len(set(fs)) > 1:
            fr.seg_box(P[i], P[j], 0.5, 0.5, M["stainless"])
    # floor lines and interior from the hull's horizontal sections
    for z in np.arange(z0 + 4.2, H - 4.0, 4.2):
        o = _hull_section(P, hull, z)
        if o is None or len(o) < 3:
            continue
        o = A.resample(o, step=1.6)
        n = len(o)
        oo = A.offset(o, 0.06)
        fr.loft([np.c_[oo, np.full(n, z - 0.12)], np.c_[oo, np.full(n, z + 0.12)]], M["dark_metal"], smooth=False)
        ii = A.offset(o, -0.5)
        it.fill(np.c_[ii, np.full(n, z + 0.02)], M["int_floor"], True)
        it.fill(np.c_[ii, np.full(n, z - 0.6)], M["int_ceiling"], False, rnd=rng.random())
        it.loft([np.c_[ii, np.full(n, z - 0.6)], np.c_[ii, np.full(n, z)]], M["int_dark"], smooth=False)
        c = ii.mean(0)
        it.prism(c + (ii - c) * 0.3, z, z + 3.6, M["int_core"], cap_top=False, cap_bot=False)
    # base: a dark granite plinth that the crystal sits on, the lobby recessed under it, a cut entrance
    bm = A.MB(name + "_base")
    bm.prism(A.offset(base, -3.5), 0.18, z0, M["glass_clear"], cap_bot=False)
    bm.prism(A.offset(base, 1.5), z0 - 0.6, z0, M["dark_metal"])
    bm.prism(A.offset(base, -9.0), 0.18, z0, M["granite"])
    bm.prism(A.rrect(66.0, 90.0, 2.0, 4), 0.0, 0.18, M["granite"])
    entrance(bm, M, 2.0, -25.0, 12.0, canopy="stainless", h=7.0)
    return [sk.build(coll), fr.build(coll), it.build(coll), bm.build(coll)], H


# ------------------------------------------------------------------------------------------------ 4 interwoven

def t_interwoven(M, coll, rng, H1=380.0, H2=318.0, R=17.0, w=24.0):
    name = "SIG_interwoven"
    out = []
    sq = A.resample(A.rrect(w, w, 4.0, 6), count=64)
    for k, (Hk, ph0, glass, fin) in enumerate(((H1, 0.0, "glass_silver", "champagne"), (H2, math.pi, "glass_blue", "stainless"))):
        def ofn(z, ph0=ph0):
            ph = ph0 + 1.05 * math.pi * z / H1
            c = np.array([R * math.cos(ph), R * math.sin(ph)])
            return A.rot2(sq, ph) + c
        fl = floors_list(32.0, Hk - 8.0, 4.0)
        out += A.facade(f"{name}_{k}", coll, ofn, [32.0] + fl, M, rng, glass=M[glass], frame=M[fin],
                        spandrel=M["dark_metal"], band=0.8, fin_depth=0.35, fin_w=0.08, fin_every=2)
        # crown: the taller ends in a lit lantern, the lower in an inclined cut (stepped fins)
        mb = A.MB(f"{name}_{k}_crown")
        top = ofn(Hk - 8.0)
        if k == 0:
            mb.prism(A.offset(top, -0.3), Hk - 8.0, Hk + 6.0, M["glass_frit"], cap_bot=False)
            mb.prism(A.offset(top, -1.2), Hk - 8.0, Hk + 5.0, M["lamp_soft"], cap_bot=False)
            mb.prism(A.offset(top, 0.4), Hk + 6.0, Hk + 7.0, M["champagne"])
        else:
            for i, p in enumerate(top[::2]):
                hh = 6.0 + 14.0 * (0.5 + 0.5 * math.cos(math.atan2(p[1] - top[:, 1].mean(), p[0] - top[:, 0].mean())))
                mb.box((p[0], p[1], Hk - 8.0 + hh / 2), (0.3, 0.3, hh), M["stainless"])
        out.append(mb.build(coll))
    # sky bridges: glass tubes between the towers at three levels
    br = A.MB(name + "_bridges")
    for zb in (118.0, 206.0, 284.0):
        ph = 1.05 * math.pi * zb / H1
        c0 = np.array([R * math.cos(ph), R * math.sin(ph)])
        c1 = -c0
        p0, p1 = np.r_[c0, zb], np.r_[c1, zb]
        br.seg_box(p0, p1, 9.0, 8.0, M["glass_clear"])
        br.seg_box(p0 - [0, 0, 4.2], p1 - [0, 0, 4.2], 9.4, 0.6, M["champagne"])
        br.seg_box(p0 + [0, 0, 4.2], p1 + [0, 0, 4.2], 9.4, 0.6, M["champagne"])
    # podium: a shared 32 m base, travertine fins and a double-height portal facing the plaza
    pd = A.MB(name + "_podium")
    po = A.resample(A.rrect(60.0, 70.0, 12.0, 8), count=96)
    out += A.facade(name + "_podium", coll, lambda z: po, [0.18, 6.5, 13.0, 19.5, 26.0, 32.0], M, rng,
                    glass=M["glass_clear"], frame=M["travertine"], spandrel=M["travertine"], band=1.2,
                    fin_depth=1.2, fin_w=0.6, fin_every=1)
    pd.prism(po, 31.9, 32.6, M["travertine"])
    pd.prism(A.rrect(66.0, 90.0, 2.0, 4), 0.0, 0.18, M["paving"])
    entrance(pd, M, 0.0, -35.4, 16.0, canopy="champagne", h=11.0)
    return out + [br.build(coll), pd.build(coll)], H1


# ------------------------------------------------------------------------------------------------ 5 vertical garden

def t_garden(M, coll, rng, H=212.0, w=40.0, d=30.0):
    name = "SIG_garden"
    core = A.resample(A.rrect(w, d, 3.0, 4), count=88)
    fl = floors_list(10.0, H - 6.0, 3.5)
    out = A.facade(name, coll, lambda z: core, [0.18] + fl, M, rng, glass=M["glass_green"], frame=M["dark_metal"],
                   spandrel=M["concrete_smooth"], band=0.6, fin_depth=0.1, fin_w=0.06, fin_every=2,
                   lit=0.45)
    mb = A.MB(name + "_terraces")
    plants = []
    nrm = A.normals2(core)
    th = np.arctan2(core[:, 1], core[:, 0])
    for k, z in enumerate(fl[:-1]):
        # staggered terraces: deep on alternating sides, shifting around the tower every few floors
        phase = (k // 2) * 0.9
        depth = 1.0 + 3.2 * np.clip(np.cos(th * 2 - phase), 0, 1) ** 1.5
        edge = core + nrm * depth[:, None]
        n = len(core)
        mb.loft([np.c_[core, np.full(n, z - 0.4)], np.c_[edge, np.full(n, z - 0.4)], np.c_[edge, np.full(n, z + 0.05)],
                 np.c_[core, np.full(n, z + 0.05)]], M["concrete_smooth"], smooth=False)
        # timber soffit under the terrace
        mb.loft([np.c_[edge - nrm * 0.15, np.full(n, z - 0.42)], np.c_[core, np.full(n, z - 0.42)]], M["wood"], smooth=False)
        # planters along the deep parts of the edge
        for i in range(0, n, 2):
            if depth[i] > 2.4:
                p = edge[i] - nrm[i] * 0.7
                mb.box((p[0], p[1], z + 0.5), (1.2, 1.2, 0.9), M["concrete_board"], rot=math.atan2(nrm[i][1], nrm[i][0]))
                plants.append((p[0], p[1], z + 0.95, 0 if (i + k) % 5 else 1))
    # base: a stepped garden podium; crown: a roof garden with trees
    mb.prism(A.offset(core, 10.0), 0.0, 1.2, M["concrete_board"])
    mb.prism(A.offset(core, 6.0), 1.2, 2.4, M["concrete_board"])
    mb.prism(A.rrect(66.0, 90.0, 2.0, 4), 0.0, 0.18, M["paving"])
    entrance(mb, M, 0.0, -d / 2 - 0.2, 10.0, canopy="wood", h=6.5)
    roof = A.offset(core, -1.0)
    mb.prism(roof, H - 6.0, H - 4.8, M["concrete_board"])
    for p in roof[::5]:
        plants.append((p[0] * 0.8, p[1] * 0.8, H - 4.8, 1))
    return out + [mb.build(coll)], H, plants


# ------------------------------------------------------------------------------------------------ 6 cantilever

def t_cantilever(M, coll, rng, H=246.0):
    name = "SIG_cantilever"
    out = []
    vols = [(0.18, 120.0, (0.0, 0.0), (40.0, 34.0)), (128.0, 192.0, (0.0, -15.0), (40.0, 40.0)), (200.0, H, (4.0, 6.0), (34.0, 30.0))]
    st = A.MB(name + "_structure")
    for vi, (z0, z1, (cx, cy), (w, d)) in enumerate(vols):
        o = A.resample(A.rrect(w, d, 1.0, 2), step=1.5) + [cx, cy]
        fl = floors_list(z0 if vi else 14.0, z1, 4.0)
        if vi == 0:
            fl = [0.18] + fl
        out += A.facade(f"{name}_{vi}", coll, lambda z, o=o: o, fl, M, rng, glass=M["glass_blue"], frame=M["dark_metal"],
                        spandrel=M["dark_metal"], band=0.9, fin_depth=0.3, fin_w=0.08, fin_every=2)
        st.prism(A.offset(A.rrect(w, d, 1.0, 2) + [cx, cy], 0.3), z1, z1 + 1.0, M["dark_metal"])
    # transfer levels: the gaps between volumes hold exposed steel trusses (diagonals) and a sky garden
    for (za, zb, va, vb) in ((120.0, 128.0, vols[0], vols[1]), (192.0, 200.0, vols[1], vols[2])):
        (_, _, (cxa, cya), (wa, da)), (_, _, (cxb, cyb), (wb, db)) = va, vb
        st.prism(A.rrect(min(wa, wb) - 4, min(da, db) - 4, 1.0, 2) + [(cxa + cxb) / 2, (cya + cyb) / 2], za + 1.0, zb, M["glass_clear"])
        for sx in (-1, 1):
            x = (cxb if abs(cxb) > abs(cxa) else cxa) + sx * min(wa, wb) / 2
            ys = np.linspace(min(cya - da / 2, cyb - db / 2), max(cya + da / 2, cyb + db / 2), 7)
            for i in range(len(ys) - 1):
                st.seg_box((x, ys[i], za + 0.5), (x, ys[i + 1], zb + 0.5), 0.9, 0.9, M["dark_metal"])
                st.seg_box((x, ys[i + 1], za + 0.5), (x, ys[i], zb + 0.5), 0.9, 0.9, M["dark_metal"])
                st.seg_box((x, ys[i], za + 0.5), (x, ys[i], zb + 0.5), 0.9, 0.9, M["dark_metal"])
    # the cantilever's underside: a lit timber soffit; giant diagonal braces on the overhanging faces
    z0, z1, (cx, cy), (w, d) = vols[1]
    st.box((cx, cy - d / 2 + 7.5, z0 - 0.3), (w, 15.0, 0.4), M["wood"])
    for sx in (-1, 1):
        x = cx + sx * (w / 2 + 0.8)
        for zz in (z0, z0 + 32.0):
            st.seg_box((x, cy - d / 2, zz), (x, cy + d / 2, zz + 32.0), 1.4, 1.4, M["dark_metal"])
            st.seg_box((x, cy + d / 2, zz), (x, cy - d / 2, zz + 32.0), 1.4, 1.4, M["dark_metal"])
    # base: a 14 m glazed lobby pulled back behind dark columns; crown: plant screen with a lit top
    for x in np.linspace(-18, 18, 7):
        st.box((x, -17.6, 7.0), (0.9, 0.9, 14.0), M["dark_metal"])
    st.prism(A.rrect(66.0, 90.0, 2.0, 4), 0.0, 0.18, M["paving"])
    entrance(st, M, 0.0, -14.5, 12.0, canopy=None, h=10.0)
    st.prism(A.offset(A.rrect(34.0, 30.0, 1.0, 2) + [4.0, 6.0], -0.5), H + 1.0, H + 9.0, M["alu_brushed"], cap_bot=False)
    return out + [st.build(coll)], H


TYPES = dict(ribbon=t_ribbon, spire=t_spire, crystal=t_crystal, interwoven=t_interwoven, garden=t_garden,
             cantilever=t_cantilever)


def build(M, which=None, coll_name="towers3"):
    coll = G.collection(coll_name)
    rng = np.random.default_rng(31)
    info = {}
    garden_plants = None
    for key, (row, col) in SITES.items():
        if which and key not in which:
            continue
        res = TYPES[key](M, coll, rng)
        obs, H = res[0], res[1]
        if key == "garden":
            garden_plants = res[2]
        ca, cs, _, _ = block(row, col)
        e = A.place([o for o in obs if o is not None], f"SIG_{key}_grp", coll, ca, cs, 0.15, 0.0)
        info[key] = dict(a=ca, s=cs, height=H, block=[row, col])
        if key == "garden" and garden_plants:
            _garden_plants(garden_plants, e, coll)
    print("[towers3]", info)
    return info


def _garden_plants(plants, parent, coll):
    import vegetation as V
    rng = np.random.default_rng(5)
    for kind, proto_name, target in ((0, "proto_shrub_02", 1.6), (1, "proto_island_tree_03", 5.0)):
        proto = bpy.data.objects.get(proto_name)
        if proto is None:
            continue
        co = np.empty(len(proto.data.vertices) * 3, np.float32)
        proto.data.vertices.foreach_get("co", co)
        hgt = float(co[2::3].max() - co[2::3].min())
        pts = np.array([p[:3] for p in plants if p[3] == kind])
        if not len(pts):
            continue
        ob = V.gn_instancer(f"SIG_garden_plants_{kind}", proto, pts, rng.uniform(0, 6.28, len(pts)),
                            target / hgt * rng.uniform(0.8, 1.2, len(pts)), coll)
        ob.parent = parent
