"""THE MERIDIAN COURT — PARALLAX's arrival (DESIGN_BIBLE Part IV, Phase 1.2).

A travertine court between two cast-concrete wings on a plateau 8 m above the city, entered through a
narrow passage of concrete 14 m high under a slot of sky. A channel of water on the True North meridian
rises at a spring in the passage, crosses the court and, at the open northern edge, divides into two
stepped cascades that flank a central stair descending on the axis to the boulevard.

Design references are principles, not copies: the calm of cast concrete and travertine, a water line on an
axis, compression before release. No element reproduces a specific building.

Frame: three.js (pxframe), court level y = 0 (placed at world y = 8 by the app), x east, −z north.
Run:  python tools/blender/meridian_court.py  (with bpy available; see tools/blender/README.md)
Out:  app/public/models/site/meridian_court.glb
"""
from __future__ import annotations

import math
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import bpy  # noqa: E402
import bmesh  # noqa: E402

import pxkit as K  # noqa: E402
from pxframe import b, box_into, cyl, panel_wall, quad, stairs, tb  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "app", "public", "models", "site")

DROP = 8.0  # plateau above the boulevard
WING_IN, WING_OUT, WING_S, WING_N, WING_H = 21.0, 36.0, 74.0, -8.0, 11.0
EDGE = -24.0  # north edge of the court (retaining wall face)
STAIR_HALF = 7.0
CASC_IN, CASC_OUT = 8.5, 16.0
RUNNEL_Z = -12.0
PASS_HALF, PASS_S, PASS_H = 1.8, 98.0, 14.0


def side_prism(name: str, x0: float, x1: float, outline_zy: list[tuple[float, float]], role: str) -> bpy.types.Object:
    """Extrude a polygon given in the (z, y) plane along x from x0 to x1 (sloped cheek walls)."""
    bm = bmesh.new()
    a = [bm.verts.new(b(x0, y, z)) for z, y in outline_zy]
    c = [bm.verts.new(b(x1, y, z)) for z, y in outline_zy]
    n = len(outline_zy)
    bm.faces.new(a[::-1])
    bm.faces.new(c)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((a[i], a[j], c[j], c[i]))
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    return K.mesh_object(name, bm, role)


def build() -> list[bpy.types.Object]:
    O: list[bpy.types.Object] = []
    add = O.append

    # ------------------------------------------------------------------ the court floor
    # travertine in two fields either side of the meridian channel; the north terrace spans the plateau
    rz = RUNNEL_Z + 0.25
    add(tb("court_w", -WING_IN, -0.4, rz, -0.25, 0.0, WING_S, "travertine"))
    add(tb("court_e", 0.25, -0.4, rz, WING_IN, 0.0, WING_S, "travertine"))
    for s in (-1, 1):
        xa, xb = sorted((s * (CASC_OUT + 0.4), s * 52.0))
        add(tb(f"terrace_edge_{s}", xa, -0.4, EDGE, xb, 0.0, rz, "travertine"))
        xa, xb = sorted((s * WING_IN, s * 52.0))
        add(tb(f"terrace_side_{s}", xa, -0.4, rz, xb, 0.0, WING_N, "travertine"))
        xa, xb = sorted((s * STAIR_HALF, s * (CASC_IN - 0.4)))
        add(tb(f"stair_flank_{s}", xa, -0.4, EDGE, xb, 0.0, RUNNEL_Z - 0.25, "travertine"))
    # meridian channel: granite trough 0.36 m wide, water 3 cm below the stone
    for side in (-1, 1):
        add(tb(f"chan_lip_{side}", side * 0.18, -0.3, RUNNEL_Z, side * 0.25, 0.0, PASS_S - 2.4, "granite_dark"))
    add(tb("chan_bed", -0.18, -0.36, RUNNEL_Z, 0.18, -0.16, PASS_S - 2.4, "granite_dark"))
    add(quad("chan_water", [(-0.18, -0.035, PASS_S - 2.4), (0.18, -0.035, PASS_S - 2.4), (0.18, -0.035, RUNNEL_Z), (-0.18, -0.035, RUNNEL_Z)], "water"))
    # the transverse runnel at the edge carries the water to the two cascades
    for z0, z1 in ((RUNNEL_Z - 0.25, RUNNEL_Z - 0.18), (RUNNEL_Z + 0.18, RUNNEL_Z + 0.25)):
        add(tb(f"runnel_lip_{z0:.2f}", -CASC_OUT - 0.4, -0.3, z0, CASC_OUT + 0.4, 0.0, z1, "granite_dark"))
    add(tb("runnel_bed", -CASC_OUT, -0.36, RUNNEL_Z - 0.18, CASC_OUT, -0.16, RUNNEL_Z + 0.18, "granite_dark"))
    add(quad("runnel_water", [(-CASC_OUT, -0.035, RUNNEL_Z + 0.18), (CASC_OUT, -0.035, RUNNEL_Z + 0.18), (CASC_OUT, -0.035, RUNNEL_Z - 0.18), (-CASC_OUT, -0.035, RUNNEL_Z - 0.18)], "water"))
    # bronze meridian marks: flush bars across the channel every 12 m
    bm = bmesh.new()
    z = 60.0
    while z > RUNNEL_Z + 4:
        box_into(bm, (-1.2, -0.02, z - 0.02), (-0.25, 0.003, z + 0.02))
        box_into(bm, (0.25, -0.02, z - 0.02), (1.2, 0.003, z + 0.02))
        z -= 12.0
    add(K.mesh_object("meridian_marks", bm, "metal_bronze"))

    # ------------------------------------------------------------------ the entrance passage (compression)
    for side in (-1, 1):
        x_in = side * PASS_HALF
        # solid mass either side of the passage
        add(tb(f"entry_mass_{side}", x_in + side * 0.3, 0, WING_S, side * WING_OUT, PASS_H, PASS_S, "concrete_cast"))
        O.extend(panel_wall(f"passage_wall_{side}", "z", x_in, WING_S, PASS_S, 0.0, PASS_H, -side, pw=2.4, ph=1.2))
        # roof over the passage, leaving a 0.4 m slot of sky on the axis
        add(tb(f"passage_roof_{side}", side * 0.2, PASS_H, WING_S, side * PASS_HALF, PASS_H + 0.6, PASS_S, "concrete_cast"))
    add(tb("passage_floor_w", -PASS_HALF, -0.4, WING_S, -0.25, 0.0, PASS_S, "granite_dark"))
    add(tb("passage_floor_e", 0.25, -0.4, WING_S, PASS_HALF, 0.0, PASS_S, "granite_dark"))
    # the spring: a square granite basin, bronze rim, where the meridian water rises
    add(tb("spring_basin", -0.6, -0.3, PASS_S - 3.6, 0.6, 0.12, PASS_S - 2.4, "granite_dark"))
    add(tb("spring_rim", -0.62, 0.12, PASS_S - 3.62, 0.62, 0.14, PASS_S - 2.38, "metal_bronze"))
    add(quad("spring_water", [(-0.5, 0.125, PASS_S - 2.5), (0.5, 0.125, PASS_S - 2.5), (0.5, 0.125, PASS_S - 3.5), (-0.5, 0.125, PASS_S - 3.5)], "water"))
    # a single grazing line of light at the foot of the west wall
    add(tb("passage_graze", -PASS_HALF + 0.01, 0.0, WING_S + 0.5, -PASS_HALF + 0.05, 0.035, PASS_S - 0.5, "light_warm"))
    # forecourt outside the passage
    add(tb("forecourt", -12, -0.4, PASS_S, 12, 0.0, PASS_S + 8, "travertine"))

    # ------------------------------------------------------------------ the wings
    for side in (-1, 1):
        s = side
        x_face = s * (WING_IN + 4.0)  # inner face of the body, behind the portico
        add(tb(f"wing_body_{s}", x_face, 0, WING_N + 0.3, s * WING_OUT, WING_H, WING_S, "concrete_cast"))
        add(tb(f"wing_parapet_{s}", s * (WING_IN + 0.3), WING_H, WING_N + 0.3, s * WING_OUT, WING_H + 0.9, WING_S, "concrete_cast"))
        # ground floor: glazed rooms behind the portico (lit at dusk), timber mullions
        add(tb(f"wing_glass_{s}", x_face - s * 0.05, 0.0, WING_N + 0.5, x_face, 4.2, WING_S - 0.5, "glass_interior"))
        bm = bmesh.new()
        z = WING_N + 1.0
        while z < WING_S - 0.5:
            box_into(bm, (x_face - s * 0.16, 0.0, z - 0.05), (x_face - s * 0.04, 4.2, z + 0.05))
            z += 1.5
        add(K.mesh_object(f"wing_mullions_{s}", bm, "timber"))
        # upper level: concrete study blocks project over the portico every 9 m; timber bays between them
        z = WING_N + 1.8
        k = 0
        while z + 5.4 <= WING_S - 1.0:
            O.extend(panel_wall(f"study_{s}_{k}", "z", s * WING_IN, z, z + 5.4, 4.4, WING_H, -s, pw=1.8, ph=1.1))
            add(tb(f"study_mass_{s}_{k}", s * (WING_IN + 0.3), 4.4, z, x_face, WING_H, z + 5.4, "concrete_cast"))
            # paired piers carry each block to the ground
            for zz in (z + 0.4, z + 5.0):
                add(tb(f"pier_{s}_{k}_{zz:.1f}", s * WING_IN, 0.0, zz - 0.4, s * (WING_IN + 0.8), 4.4, zz + 0.4, "concrete_cast"))
            # recessed timber bay with a tall window, between this block and the next
            zb0, zb1 = z + 5.4, z + 9.0
            if zb1 <= WING_S - 1.0:
                add(tb(f"bay_timber_{s}_{k}", x_face - s * 0.06, 4.4, zb0 + 0.1, x_face, WING_H - 0.2, zb1 - 0.1, "timber"))
                add(tb(f"bay_glass_{s}_{k}", x_face - s * 0.1, 5.0, zb0 + 0.9, x_face - s * 0.06, WING_H - 1.0, zb0 + 2.4, "glass_interior"))
                add(tb(f"bay_beam_{s}_{k}", s * WING_IN, 4.0, zb0, x_face, 4.4, zb1, "concrete_cast"))
            z += 9.0
            k += 1
        # portico soffit and its concealed cove light
        add(tb(f"portico_cove_{s}", s * (WING_IN + 2.0), 4.36, WING_N + 0.6, s * (WING_IN + 2.06), 4.4, WING_S - 0.6, "light_warm"))
        # end wall toward the city: plain board-formed concrete
        O.extend(panel_wall(f"wing_end_{s}", "x", WING_N, min(s * WING_IN, s * WING_OUT), max(s * WING_IN, s * WING_OUT), 0.0, WING_H + 0.9, -1, tie_holes=False))

    # ------------------------------------------------------------------ the edge: stair and cascades
    # retaining wall to either side of the stair-and-cascade opening, with a parapet
    for side in (-1, 1):
        xa, xb = sorted((side * (CASC_OUT + 0.4), side * 150.0))
        O.extend(panel_wall(f"retaining_{side}", "x", EDGE, xa, xb, -DROP, 0.0, -1, tie_holes=False))
        add(tb(f"retaining_fill_{side}", xa, -DROP, EDGE + 0.3, xb, -0.4, EDGE + 2.0, "concrete_cast"))
        add(tb(f"parapet_{side}", xa, 0.0, EDGE - 0.02, xb, 0.95, EDGE + 0.45, "concrete_cast"))
        add(tb(f"parapet_light_{side}", xa, 0.86, EDGE + 0.45, xb, 0.9, EDGE + 0.49, "light_warm"))
    stair, z_bot = stairs("stair", -STAIR_HALF, STAIR_HALF, EDGE, 0.0, -DROP, riser=0.152, tread=0.42, landing_every=18, landing=2.4)
    add(stair)
    # stair head paving
    add(tb("stair_head", -STAIR_HALF, -0.4, EDGE, STAIR_HALF, 0.0, RUNNEL_Z - 0.25, "travertine"))
    # cheek walls between stair and cascades, sloped with the flight, with a recessed step light
    run = EDGE - z_bot
    for side in (-1, 1):
        x0, x1 = sorted((side * STAIR_HALF, side * (STAIR_HALF + 0.6)))
        add(side_prism(f"cheek_{side}", x0, x1, [(EDGE, 0.9), (EDGE, -DROP - 0.3), (z_bot - 1.0, -DROP - 0.3), (z_bot - 1.0, -DROP + 0.9)], "concrete_cast"))
        xl = side * (STAIR_HALF - 0.005)
        add(quad(f"step_light_{side}", [(xl, 0.36, EDGE - 0.4), (xl, 0.4, EDGE - 0.4), (xl, -DROP + 0.4, z_bot - 0.6), (xl, -DROP + 0.36, z_bot - 0.6)], "light_warm"))
    # cascades: four basins stepping down 2 m each, water spilling over lit weirs
    nb = 4
    bl = run / nb
    for side in (-1, 1):
        xi, xo = side * CASC_IN, side * CASC_OUT
        xa, xb = sorted((xi, xo))
        # outer and inner granite walls following the steps
        for xw in (xa - 0.4, xb):
            add(side_prism(f"casc_wall_{side}_{xw:.1f}", xw, xw + 0.4, [(RUNNEL_Z - 0.25, 0.3), (EDGE, 0.3), (z_bot - 1.0, -DROP + 0.5), (z_bot - 1.0, -DROP - 0.3), (RUNNEL_Z - 0.25, -DROP - 0.3)], "granite_dark"))
        # the top basin is fed by the runnel at court level
        add(tb(f"casc_feed_{side}", xa, -0.6, EDGE, xb, -0.25, RUNNEL_Z - 0.25, "granite_dark"))
        add(quad(f"casc_feed_water_{side}", [(xa, -0.12, RUNNEL_Z - 0.25), (xb, -0.12, RUNNEL_Z - 0.25), (xb, -0.12, EDGE), (xa, -0.12, EDGE)], "water"))
        for k in range(nb):
            z0 = EDGE - k * bl
            z1 = z0 - bl
            y_top = -0.12 if k == 0 else -(k * 2.0) + 0.0
            y_w = -(k + 1) * 2.0 + 0.0  # water level of basin k
            y_floor = y_w - 0.45
            add(tb(f"casc_floor_{side}_{k}", xa, -DROP - 0.3, z0, xb, y_floor, z1, "granite_dark"))
            # weir lip at the downstream end, flush with the water: the water spills over it
            add(tb(f"casc_weir_{side}_{k}", xa, y_floor, z1 + 0.35, xb, y_w + 0.005, z1, "granite_dark"))
            add(quad(f"casc_water_{side}_{k}", [(xa, y_w, z0), (xb, y_w, z0), (xb, y_w, z1 + 0.35), (xa, y_w, z1 + 0.35)], "water"))
            # the falling sheet from the basin above, and the light behind it
            add(quad(f"casc_fall_{side}_{k}", [(xa, y_w, z0 - 0.06), (xb, y_w, z0 - 0.06), (xb, y_top, z0 - 0.02), (xa, y_top, z0 - 0.02)], "water"))
            add(tb(f"casc_light_{side}_{k}", xa + 0.1, y_w + 0.05, z0 + 0.02, xb - 0.1, y_w + 0.09, z0 + 0.06, "light_warm"))
    # the foot of the stair: a paved landing at boulevard level
    add(tb("stair_foot", -CASC_OUT - 0.4, -DROP - 0.4, z_bot, CASC_OUT + 0.4, -DROP, z_bot - 6.0, "travertine"))

    # ------------------------------------------------------------------ the gnomon (a quiet signature)
    # a bronze blade on the meridian line of a granite dial; its edge inclined at the latitude of Los Angeles
    gx, gz = 31.0, -16.0
    add(cyl("dial", gx, 0.0, gz, 2.6, 0.12, "granite_dark", seg=48))
    lat = math.radians(34.05)
    L = 2.8
    tri = [(gz + L / 2, 0.12), (gz - L / 2, 0.12), (gz + L / 2, 0.12 + L * math.tan(lat))]
    add(side_prism("gnomon", gx - 0.02, gx + 0.02, tri, "metal_bronze"))
    bm = bmesh.new()
    for h in range(12):
        a = math.radians(-75 + h * 13.6)
        r0, r1 = 2.0, 2.45
        cx, cz = gx + math.sin(a) * 2.2, gz - math.cos(a) * 2.2
        box_into(bm, (cx - 0.02, 0.12, cz - 0.2), (cx + 0.02, 0.125, cz + 0.2))
    add(K.mesh_object("dial_marks", bm, "metal_bronze"))
    return O


def main() -> None:
    K.reset()
    objs = build()
    print(f"[court] {len(objs)} objects")
    K.bake_ao(objs, samples=48, distance=5.0, max_edge=1.6, domain="CORNER")
    K.clean_ao(objs)
    os.makedirs(OUT, exist_ok=True)
    merged = K.join(objs, "meridian_court")  # one object, one primitive per material
    raw = K.export_glb(os.path.join(OUT, "meridian_court.raw.glb"), [merged])
    K.optimize_glb(raw, os.path.join(OUT, "meridian_court.glb"))
    os.remove(raw)
    if os.environ.get("PX_PREVIEW"):
        hdri = os.path.join(ROOT, "app", "public", "env", "venice_sunset_1k.hdr")
        pv = os.environ["PX_PREVIEW"]
        K.preview(os.path.join(pv, "court_a.png"), cam_loc=b(-3.2, 1.7, 40), target=b(0, 3, -40), hdri=hdri, lens=24)
        K.preview(os.path.join(pv, "court_b.png"), cam_loc=b(0, -6.3, -70), target=b(0, -2, -24), hdri=hdri, lens=24)
        K.preview(os.path.join(pv, "court_c.png"), cam_loc=b(0, 1.7, 92), target=b(0, 4, 60), hdri=hdri, lens=24)


if __name__ == "__main__":
    main()
