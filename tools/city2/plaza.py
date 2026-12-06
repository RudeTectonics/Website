"""
The arrival plaza (bpy): paving on the meridian grid, the axial reflecting pool, the meridian wall (true north,
sunlit west face toward the visitor), the sundial (gnomon inclined at the site latitude, hour lines for local
apparent solar time), the 40 ft concrete cube, the ceremonial terrace before the museum, benches and bollards,
and the four reserved project sites.

The project sites hold plain study volumes in a matte placeholder material until the architect's own models are
supplied: they are not designs and are labelled as placeholders in the documentation.
"""
from __future__ import annotations

import math

import bpy
import numpy as np

import geom as G
import mats2 as M2
import plan as P
from towers import Acc, offset_outline

import master_scene as ms

LATITUDE = 34.05


def plan_rect(a0, a1, s0, s1):
    """A plan rectangle as a world-space outline (CCW seen from above)."""
    W = G.P2W(np.array([a0, a0, a1, a1]), np.array([s0, s1, s1, s0]))[:, :2]
    x, y = W[:, 0], W[:, 1]
    if (x * np.roll(y, -1) - np.roll(x, -1) * y).sum() < 0:
        W = W[::-1]
    return W


def world_obj(name, acc, mat, coll, idx=2):
    ob = acc.build(name, mat, coll)
    if ob is not None:
        ob.pass_index = idx
    return ob


def build(ctx):
    A = ctx["A"]
    coll = G.collection("plaza")
    MM = ms.Mats(A).build()
    ctx["pmats"] = MM
    pa0, pa1 = P.PLAZA["a"]
    ps0, ps1 = P.PLAZA["s"]
    qa0, qa1 = P.POOL["a"]
    qs0, qs1 = P.POOL["s"]
    cop = 0.6
    # paving around the pool (four slabs), surface at z = 0
    pav = Acc()
    for (a0, a1, s0, s1) in ((pa0, pa1, ps0, qs0 - cop), (pa0, pa1, qs1 + cop, ps1), (pa0, qa0 - cop, qs0 - cop, qs1 + cop),
                             (qa1 + cop, pa1, qs0 - cop, qs1 + cop)):
        pav.prism(plan_rect(a0, a1, s0, s1), -0.4, 0.0)
    world_obj("plaza_paving", pav, MM["paving"], coll, 1)
    # coping and basin
    cp = Acc()
    for (a0, a1, s0, s1) in ((qa0 - cop, qa1 + cop, qs0 - cop, qs0), (qa0 - cop, qa1 + cop, qs1, qs1 + cop),
                             (qa0 - cop, qa0, qs0, qs1), (qa1, qa1 + cop, qs0, qs1)):
        cp.prism(plan_rect(a0, a1, s0, s1), -0.25, 0.0)
    cp.prism(plan_rect(qa0, qa1, qs0, qs1), -P.POOL["depth"] - 0.1, -P.POOL["depth"])
    world_obj("pool_coping", cp, MM["basalt"], coll)
    wt = Acc()
    wt.prism(plan_rect(qa0, qa1, qs0, qs1), -P.POOL["depth"], -0.06)
    world_obj("pool_water", wt, MM["water"], coll, 4)
    # the ceremonial terrace: a 0.9 m stone podium with steps across the museum front
    terr = Acc()
    for k in range(5):
        terr.prism(plan_rect(196.0 + k * 0.8, 330.0, -110.0 + k * 0.4, 110.0 - k * 0.4), -0.4, 0.18 * (k + 1))
    world_obj("museum_terrace", terr, MM["paving"], coll, 1)
    # ground plane of the city plain beyond the plaza (pavers near, then street surface)
    gr = Acc()
    aa = np.arange(-700.0, 441.0, 10.0)
    edge = np.array([max(P.coast_s(a) + 34.0, -300.0) for a in aa])        # the promenade edge follows the coast
    outline = np.vstack([np.stack([aa, edge], 1), [[440.0, 440.0], [-700.0, 440.0]]])
    gr.prism(G.P2W(outline[:, 0], outline[:, 1])[:, :2], -0.6, -0.05)
    world_obj("city_ground", gr, M2.textured(A, "street_pavers", "concrete_tiles_02", 3.0, tint=(0.82, 0.8, 0.76)), coll, 1)
    # the meridian wall: true north, 60 m, 12 m high, 1 m thick; its west face is sunlit toward the visitor
    W = P.WALL
    x0, y0 = G.P2W(W["a"], W["s"])[:2]
    wall = Acc()
    wall.prism(np.array([(x0, y0), (x0 + W["thickness"], y0), (x0 + W["thickness"], y0 + W["length"]), (x0, y0 + W["length"])]),
               0.04, W["height"])
    world_obj("meridian_wall", wall, MM["wall"], coll)
    gap = Acc()
    gap.prism(np.array([(x0 + 0.04, y0 + 0.04), (x0 + 0.96, y0 + 0.04), (x0 + 0.96, y0 + W["length"] - 0.04),
                        (x0 + 0.04, y0 + W["length"] - 0.04)]), 0.0, 0.04)
    world_obj("meridian_wall_gap", gap, MM["core"], coll)
    # the sundial: horizontal dial, gnomon in the meridian plane inclined at the latitude, pointing to the pole
    sx, sy = G.P2W(P.SUNDIAL["a"], P.SUNDIAL["s"])[:2]
    r = P.SUNDIAL["radius"]
    th = np.linspace(0, 2 * math.pi, 96, endpoint=False)
    bed = Acc()
    bed.prism(np.stack([sx + r * np.cos(th), sy + r * np.sin(th)], 1), 0.0, 0.12)
    world_obj("sundial_bed", bed, MM["basalt"], coll)
    Lg, t = 2.6, 0.035
    hgt = Lg * math.tan(math.radians(LATITUDE))
    ys = sy - Lg / 2
    gv = [(sx - t / 2, ys, 0.12), (sx - t / 2, ys + Lg, 0.12), (sx - t / 2, ys + Lg, 0.12 + hgt),
          (sx + t / 2, ys, 0.12), (sx + t / 2, ys + Lg, 0.12), (sx + t / 2, ys + Lg, 0.12 + hgt)]
    G.fast_mesh("gnomon", gv, [[0, 1, 2], [5, 4, 3], [0, 3, 4, 1], [1, 4, 5, 2], [2, 5, 3, 0]], MM["bronze"], coll)
    hl = Acc()
    phi = math.radians(LATITUDE)
    for h in range(-6, 7):
        thh = math.atan(math.sin(phi) * math.tan(math.radians(15 * h))) if abs(h) < 6 else math.copysign(math.pi / 2, h)
        ang = math.pi / 2 - thh
        dx, dy = math.cos(ang), math.sin(ang)
        nx, ny = -dy * 0.008, dx * 0.008
        c0 = (sx + dx * 0.55, sy + dy * 0.55)
        c1 = (sx + dx * (r - 0.12), sy + dy * (r - 0.12))
        hl.prism(np.array([(c0[0] - nx, c0[1] - ny), (c1[0] - nx, c1[1] - ny), (c1[0] + nx, c1[1] + ny), (c0[0] + nx, c0[1] + ny)]),
                 0.12, 0.1205)
    world_obj("hour_lines", hl, MM["bronze"], coll)
    # the 40 ft (12.19 m) concrete cube: a future installation, on the meridian grid at the plaza's south edge
    c = P.CUBE
    cx, cy = G.P2W(c["a"], c["s"])[:2]
    h2 = c["size"] / 2
    cube = Acc()
    cube.prism(np.array([(cx - h2, cy - h2), (cx + h2, cy - h2), (cx + h2, cy + h2), (cx - h2, cy + h2)]), 0.0, c["size"])
    world_obj("concrete_cube_40ft", cube, MM["wall"], coll)
    # benches and bollard lights along the pool
    bn, bl, lamp = Acc(), Acc(), Acc()
    for k, a in enumerate(np.arange(qa0 + 6, qa1 - 4, 12.0)):
        for sg in (-1, 1):
            s = sg * (qs1 + 2.6)
            bn.prism(plan_rect(a, a + 3.2, s - 0.33, s + 0.33), 0.0, 0.45)
    for a in np.arange(qa0 + 2, qa1, 8.0):
        for sg in (-1, 1):
            s = sg * (qs1 + 1.25)
            bl.prism(plan_rect(a, a + 0.15, s - 0.075, s + 0.075), 0.0, 0.95)
            lamp.prism(plan_rect(a + 0.02, a + 0.13, s - 0.08, s + 0.08), 0.72, 0.86)
    world_obj("benches", bn, MM["precast"], coll)
    world_obj("bollards", bl, MM["bronze"], coll)
    world_obj("bollard_lamps", lamp, MM["bollard_light"], coll)
    # tree pits (the trees are placed by the vegetation module)
    tp = Acc()
    for a in np.arange(P.TREE_ROWS["a"][0], P.TREE_ROWS["a"][1] + 1, P.TREE_ROWS["step"]):
        for s in P.TREE_ROWS["s"]:
            tp.prism(plan_rect(a - 1.2, a + 1.2, s - 1.2, s + 1.2), 0.0, 0.02)
    world_obj("tree_pits", tp, MM["soil"], coll, 1)
    # reserved sites for the architect's own projects: plain placeholder volumes (to be replaced by real models)
    ph = M2.principled("project_placeholder", (0.5, 0.5, 0.49), rough=0.8)
    heights = dict(P1=22.0, P2=34.0, P3=30.0, P4=20.0)
    for site in P.PROJECT_SITES:
        a0, a1 = site["a"]
        s0, s1 = site["s"]
        v = Acc()
        v.prism(plan_rect(a0, a1, s0, s1), 0.0, heights[site["id"]])
        ob = world_obj(f"project_site_{site['id']}_PLACEHOLDER", v, ph, coll)
    ctx["info"]["plaza"] = dict(wall_world_start=[float(x0), float(y0)], sundial_world=[float(sx), float(sy)],
                                cube_world=[float(cx), float(cy)], latitude=LATITUDE)
    print("[plaza] built")
