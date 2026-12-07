"""
Phase 3 arrival plaza: an intimate, eye-level court in place of the Phase 2 open plaza.

Plan (a along the axis, s to the right; metres):
- an entry terrace (a -30..8) where the visitor stands;
- a narrow rill on the axis (a 8..150) opening into a brim-full mirror basin (a 150..203) that reflects the museum;
- travertine walks either side of the rill, under two groves of mature trees on decomposed granite;
- terraces stepping up 0.45 m at a time toward the four project sites, with travertine seating steps;
- the meridian wall (board-formed concrete, true north) with a solar slit, and a horizontal sundial set for the
  site's latitude, in the strip of sunlight that the museum's atrium lets through at sunset;
- the 40 ft concrete cube (reserved installation) on the left terrace;
- the four project sites as plain massing PLACEHOLDERS (not designs): they only reserve volume and frame the view.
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

LAT = 34.05
NORTH = np.array([0.5, 0.866025])           # true north in plan (a, s)

LAYOUT = dict(
    entry=(-30.0, 8.0),
    rill=dict(a=(8.0, 150.0), hw=5.0),
    basin=dict(a=(150.0, 203.0), hw=28.0),
    walk_hw=16.0,
    grove=dict(s=(16.0, 34.0), a=(22.0, 140.0), rows=(21.0, 29.0), step=9.0),
    terr1=(34.0, 56.0), terr2=(56.0, 70.0),
    wall=dict(a=44.0, s=24.0, length=50.0, height=7.5, thick=1.0, slit_at=18.0, slit_w=0.35),
    sundial=dict(a=24.0, s=13.0, r=2.4),
    cube=dict(a=126.0, s=-44.0, size=12.19),
    sites=[dict(id="P1", a=(60.0, 120.0), s=(-112.0, -62.0), h=24.0),
           dict(id="P2", a=(-24.0, 40.0), s=(-104.0, -60.0), h=14.0),
           dict(id="P3", a=(94.0, 170.0), s=(66.0, 122.0), h=30.0),
           dict(id="P4", a=(0.0, 62.0), s=(74.0, 118.0), h=16.0)],
)


def rect(a0, a1, s0, s1):
    """Plan rectangle as an outline in the local frame (x = s, y = a)."""
    return np.array([[s0, a0], [s1, a0], [s1, a1], [s0, a1]], float)


def lat_hour(el_deg, decl=23.44, lat=LAT):
    """Local apparent time (hours) of the evening sun at elevation el on the solstice."""
    phi, d, e = map(math.radians, (lat, decl, el_deg))
    cosH = (math.sin(e) - math.sin(phi) * math.sin(d)) / (math.cos(phi) * math.cos(d))
    return 12 + math.degrees(math.acos(max(-1, min(1, cosH)))) / 15


def build(ctx, M):
    coll = G.collection("plaza3")
    rng = np.random.default_rng(7)
    Lo = LAYOUT
    pv = A.MB("plaza_paving")
    gr = A.MB("plaza_granite")
    dg = A.MB("plaza_grove_ground")
    wt = A.MB("plaza_water")
    st = A.MB("plaza_steps")
    hw, ws = Lo["rill"]["hw"], Lo["walk_hw"]
    r0, r1 = Lo["rill"]["a"]
    b0, b1 = Lo["basin"]["a"]
    bh = Lo["basin"]["hw"]
    t1, t2 = Lo["terr1"], Lo["terr2"]
    z = 0.0
    # paving: entry terrace, the two walks, the basin surround and the museum forecourt
    # planting beds in the foreground: right of the sundial (s 17.5..33) and at the entry's left (s -33..-9)
    for (a0, a1, s0, s1) in [(-30, r0, -9.0, 17.5), (-30, 2.0, 17.5, t1[0]), (-30, -6.0, -t1[0], -9.0), (2.0, r0, 33.0, t1[0]), (r0, b0 - 10, -ws, -hw - 0.3), (r0, b0 - 10, hw + 0.3, ws),
                             (b0 - 10, b0, -t1[0], -hw - 0.3), (b0 - 10, b0, hw + 0.3, t1[0]),
                             (b0, b1, -t1[0], -bh - 0.4), (b0, b1, bh + 0.4, t1[0]), (b1, 212, -60, 60)]:
        pv.prism(rect(a0, a1, s0, s1), -0.3, z, M["limestone_tiles"], rnd=rng.random())
    # the museum precinct: limestone paving around the museum
    pv.prism(rect(212.0, 338.0, -118.0, 118.0), -0.3, -0.01, M["limestone_tiles"])
    # rill and basin: granite coping, dark granite floor, water surface just below the brim
    for (a0, a1, h, zw) in [(r0, b0, hw, -0.03), (b0, b1, bh, -0.02)]:  # above the Phase 2 city ground (z -0.05)
        gr.prism(rect(a0, a1, -h - 0.3, -h), -0.3, 0.04, M["granite"])
        gr.prism(rect(a0, a1, h, h + 0.3), -0.3, 0.04, M["granite"])
        gr.prism(rect(a0, a1, -h, h), -0.5, -0.45, M["granite"])
        wt.prism(rect(a0, a1, -h, h), zw - 0.01, zw, M["water"], cap_bot=False)
    gr.prism(rect(r0 - 0.3, r0, -hw - 0.3, hw + 0.3), -0.3, 0.04, M["granite"])
    gr.prism(rect(b1, b1 + 0.4, -bh - 0.4, bh + 0.4), -0.3, 0.04, M["granite"])
    gr.prism(rect(b0 - 0.3, b0, -bh - 0.4, -hw - 0.3), -0.3, 0.04, M["granite"])
    gr.prism(rect(b0 - 0.3, b0, hw + 0.3, bh + 0.4), -0.3, 0.04, M["granite"])
    # groves (decomposed granite), terraces with seating steps
    g = Lo["grove"]
    dg.prism(rect(2.0, r0, 17.5, 33.0), -0.3, -0.02, M["soil"])
    dg.prism(rect(-6.0, r0, -33.0, -9.0), -0.3, -0.02, M["soil"])
    for sg in (-1, 1):
        s0, s1 = sorted((sg * g["s"][0], sg * g["s"][1]))
        dg.prism(rect(g["a"][0], b0 - 10, s0, s1), -0.3, -0.02, M["dg"], rnd=0.5)
        # entry-side edge between entry terrace and grove
        dg.prism(rect(r0, g["a"][0], s0, s1), -0.3, -0.02, M["dg"], rnd=0.5)
        for k, (ta, tb) in enumerate((t1, t2)):
            zt = 0.45 * (k + 1)
            s0, s1 = sorted((sg * ta, sg * tb))
            a_end = 203.0 if k == 0 else 150.0
            pv.prism(rect(-30, a_end, s0, s1), -0.3, zt, M["travertine_pave"], rnd=rng.random())
            # seating step: travertine block with a timber top along the terrace edge
            e = ta * sg
            st.prism(rect(-30, a_end, e - 0.02 * sg - (0.5 if sg > 0 else 0), e - 0.02 * sg + (0.5 if sg < 0 else 0)),
                     zt - 0.45, zt + 0.0, M["travertine"])
    # meridian wall: board-formed concrete along true north, with a slit (a blade of light at sunset)
    w = Lo["wall"]
    p0 = np.array([w["s"], w["a"]])
    nd = np.array([NORTH[1], NORTH[0]])             # local (x = s, y = a)
    perp = np.array([nd[1], -nd[0]])
    wl = A.MB("meridian_wall")
    for (u0, u1) in [(0.0, w["slit_at"] - w["slit_w"] / 2), (w["slit_at"] + w["slit_w"] / 2, w["length"])]:
        c = p0 + nd * (u0 + u1) / 2
        wl.box((c[0], c[1], w["height"] / 2 - 0.3), (w["thick"], u1 - u0, w["height"] + 0.3), M["concrete_board"],
               rot=math.atan2(nd[1], nd[0]) - math.pi / 2)
    # bronze cap and a bronze plaque line on the meridian
    c = p0 + nd * w["length"] / 2
    wl.box((c[0], c[1], w["height"] + 0.02), (w["thick"] + 0.06, w["length"], 0.04), M["bronze"],
           rot=math.atan2(nd[1], nd[0]) - math.pi / 2)
    meridian_ground = p0 + perp * (w["thick"] / 2 + 0.6)
    gr.box((*(meridian_ground + nd * w["length"] / 2), 0.005), (0.06, w["length"], 0.02), M["bronze"],
           rot=math.atan2(nd[1], nd[0]) - math.pi / 2)
    # sundial: horizontal dial, travertine disc, bronze hour lines, gnomon (style) at the latitude pointing north
    sd = Lo["sundial"]
    sdc = np.array([sd["s"], sd["a"]])
    gr.prism(sdc + A.superellipse(2 * sd["r"] + 0.8, 2 * sd["r"] + 0.8, 2.0, 96), -0.3, 0.06, M["granite"])
    pv.prism(sdc + A.superellipse(2 * sd["r"], 2 * sd["r"], 2.0, 96), 0.0, 0.08, M["travertine"])
    phi = math.radians(LAT)
    hours = []
    for hh in range(4, 21):
        H = math.radians(15 * (hh - 12))
        th = math.atan2(math.sin(phi) * math.sin(H), math.cos(H))          # from north toward east
        east = np.array([-nd[1], nd[0]]) * -1                              # local east (north rotated -90)
        east = np.array([nd[1], -nd[0]])
        d = nd * math.cos(th) + east * math.sin(th)
        hours.append((hh, d))
        L0, L1 = 0.35, sd["r"] - (0.15 if hh % 3 else 0.02)
        q0, q1 = sdc + d * L0, sdc + d * L1
        gr.seg_box((*q0, 0.085), (*q1, 0.085), 0.035 if hh % 3 else 0.06, 0.012, M["bronze_light"])
    # the style: a bronze triangular plate in the meridian plane, its edge at angle phi
    gl = sd["r"] * 0.78
    tip = np.r_[sdc + nd * gl, 0.08]
    root = np.r_[sdc, 0.08]
    top = np.r_[sdc + nd * gl, 0.08 + gl * math.tan(phi)]
    for side in (-0.012, 0.012):
        off = np.r_[perp * side, 0]
    gnom = A.MB("sundial_gnomon")
    t = 0.025
    pts = [root, tip, top]
    v = np.array([p + np.r_[perp * s, 0] for s in (-t, t) for p in pts])
    gnom.add(v, [[0, 1, 2], [5, 4, 3], [0, 3, 4, 1], [1, 4, 5, 2], [2, 5, 3, 0]], M["bronze"])
    # the 40 ft cube (reserved installation), on the left terrace
    cb = Lo["cube"]
    cube = A.MB("concrete_cube_40ft")
    cube.box((cb["s"], cb["a"], 0.45 + cb["size"] / 2), (cb["size"],) * 3, M["concrete_smooth"])
    # project sites: plain massing placeholders (white study-model material)
    ph = A.MB("project_sites_PLACEHOLDER")
    for site in Lo["sites"]:
        (a0, a1), (s0, s1) = site["a"], site["s"]
        ph.prism(rect(a0, a1, s0, s1), -0.5, site["h"], M["placeholder"])
    # sculptural benches: long monolithic travertine benches under the groves, softly rounded
    bn = A.MB("benches")
    prof = np.array([[-0.32, 0.0], [0.32, 0.0], [0.30, 0.40], [0.22, 0.46], [-0.22, 0.46], [-0.30, 0.40]])
    for sg in (-1, 1):
        for a0 in (34.0, 62.0, 90.0, 118.0):
            if sg > 0 and a0 < 70:
                continue
            pts = np.array([[sg * (ws + 1.5 + 0.6 * math.sin(t * math.pi)), a0 + 18 * t, 0.0] for t in np.linspace(0, 1, 13)])
            bn.sweep(pts, prof, M["travertine"], smooth=True)
    # landscape lights: tree uplights and a linear light under the coping (soft, warm)
    lt = A.MB("landscape_lights")
    for sg in (-1, 1):
        for row in g["rows"]:
            for a in np.arange(g["a"][0] + 6, b0 - 12, g["step"]):
                if sg > 0 and a < 76:
                    continue
                lt.prism(np.array([sg * row, a]) + A.superellipse(0.16, 0.16, 2.0, 12), -0.01, 0.012, M["lamp_warm"])
    for sg in (-1, 1):
        lt.box((sg * (hw + 0.32), (r0 + b0) / 2, 0.02), (0.02, b0 - r0, 0.015), M["lamp_soft"])
    obs = [o.build(coll) for o in (pv, gr, dg, wt, st, wl, gnom, cube, ph, bn, lt)]
    # people (stand-ins): walkers on the walks, a few at the basin and the museum forecourt, some seated
    import people3
    prng = np.random.default_rng(19)
    spots = []
    for _ in range(9):
        side = prng.choice([-1, 1])
        a = prng.uniform(48, 145)
        spots.append((side * prng.uniform(7.0, 14.5), a, 0.0, 0.0 if prng.random() < 0.6 else math.pi, "walk"))
    for _ in range(10):
        side = prng.choice([-1, 1])
        spots.append((side * prng.uniform(29.5, 33.5), prng.uniform(152, 200), 0.0, prng.uniform(0, 6.28),
                      "walk" if prng.random() < 0.6 else "stand"))
    for _ in range(9):
        spots.append((prng.uniform(-40, 40), prng.uniform(204, 211), 0.0, prng.uniform(0, 6.28),
                      "walk" if prng.random() < 0.5 else "stand"))
    for a0 in (62.0, 90.0, 118.0):
        for _ in range(2):
            t = prng.uniform(0.1, 0.9)
            spots.append((-(ws + 1.5 + 0.6 * math.sin(t * math.pi)), a0 + 18 * t, 0.0, math.pi / 2, "sit"))
    for _ in range(5):
        side = prng.choice([-1, 1])
        spots.append((side * prng.uniform(38, 54), prng.uniform(60, 190), 0.45, prng.uniform(0, 6.28), "stand"))
    obs.append(people3.crowd("plaza_people_STANDIN", coll, spots))
    root_e = A.place(obs, "plaza3_grp", coll, 0.0, 0.0, 0.0, 0.0)
    # trees: positions (plan) for the grove instancer
    trees = []
    for sg in (-1, 1):
        for row in g["rows"]:
            for a in np.arange(g["a"][0] + 2, b0 - 12, g["step"]):
                if sg > 0 and a < 72:
                    continue
                trees.append((a + rng.uniform(-0.8, 0.8), sg * row + rng.uniform(-0.6, 0.6)))
    ctx.setdefault("info", {})["plaza3"] = dict(trees=len(trees), sundial=list(map(float, sdc)), wall_start=list(map(float, p0)),
                                                 lat_hours={str(e): round(lat_hour(e), 3) for e in (0.8, 1.0, 5.9, 6.1)})
    return root_e, trees


def grove_trees(ctx, trees, protos, coll):
    """Instance mature trees on the grove points (Poly Haven models, CC0), with size and rotation variation."""
    import vegetation as V
    rng = np.random.default_rng(11)
    pts = []
    for a, s in trees:
        pts.append(G.P2W(a, s, -0.02))
    pts = np.array(pts)
    k = len(pts)
    rot = rng.uniform(0, 2 * math.pi, k)
    scl = rng.uniform(0.95, 1.2, k)
    return V.gn_instancer("grove_trees", protos, pts, rot, scl, coll)


def ground_planting(ctx, coll):
    """Grasses and low shrubs: under the groves, in the beds along the terraces and in the foreground bed beside the
    sundial (Poly Haven CC0 plants, instanced)."""
    import vegetation as V
    rng = np.random.default_rng(23)
    Lo = LAYOUT
    g = Lo["grove"]
    sets = {"proto_grass_medium_02": [], "proto_shrub_04": [], "proto_crystalline_iceplant": []}
    # grove floor: sparse grass tufts
    for sg in (-1, 1):
        for _ in range(900):
            a = rng.uniform(g["a"][0], 138)
            s = sg * rng.uniform(g["s"][0] + 0.8, g["s"][1] - 0.5)
            if sg > 0 and a < 70:
                continue
            if abs(abs(s) - 17.8) < 1.0:                  # keep the benches clear
                continue
            sets["proto_grass_medium_02"].append((a, s, -0.02))
    # terrace-edge beds: shrubs in a strip on the upper terrace
    for sg in (-1, 1):
        for a in np.arange(-20, 196, 1.6):
            for k in range(2):
                sets["proto_shrub_04"].append((a + rng.uniform(-0.6, 0.6), sg * (Lo["terr1"][1] + 1.0 + k * 1.3 + rng.uniform(-0.3, 0.3)), 0.9))
    # foreground bed beside the sundial (right) and at the entry (left): grasses and iceplant
    for _ in range(500):
        a, s = rng.uniform(2, 20), rng.uniform(17.5, 33.0)
        sets["proto_grass_medium_02" if rng.random() < 0.7 else "proto_crystalline_iceplant"].append((a, s, 0.0))
    for _ in range(500):
        a, s = rng.uniform(-6, 20), rng.uniform(-33.0, -9.0)
        if s > -12 and a > 10:
            continue
        sets["proto_grass_medium_02" if rng.random() < 0.75 else "proto_crystalline_iceplant"].append((a, s, 0.0))
    target = {"proto_grass_medium_02": 0.75, "proto_shrub_04": 1.1, "proto_crystalline_iceplant": 0.25}
    out = {}
    for name, pts in sets.items():
        proto = bpy.data.objects.get(name)
        if proto is None or not pts:
            continue
        co = np.empty(len(proto.data.vertices) * 3, np.float32)
        proto.data.vertices.foreach_get("co", co)
        hgt = max(float(co[2::3].max() - co[2::3].min()), 0.05)
        P = np.array([G.P2W(a, s, z) for a, s, z in pts])
        V.gn_instancer("plaza_" + name, proto, P, rng.uniform(0, 6.28, len(P)),
                       target[name] / hgt * rng.uniform(0.7, 1.3, len(P)), coll)
        out[name] = len(P)
    return out
