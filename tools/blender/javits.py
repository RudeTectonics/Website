"""JACOB K. JAVITS CONVENTION CENTER EXPANSION — approximate reconstruction (Phase 1.2 correction).

Placed in the fictional city of PARALLAX; not an as-built model. Basis (ARCHITECTURAL_MODELING_STANDARD §6):
  - the architect's portfolio pp. 4–5 (photograph "View from 11th Ave", exterior skin component axonometrics,
    section) — private references, not in the repository;
  - public descriptions: the expansion occupies W 38th–40th St between 11th and 12th Ave; its public entrance
    is a glass-enclosed entrance and atrium on 11th Ave at the south end (W 38th St), where it meets the 1986
    building; five levels; ≈ 55 m overall; a 4-level truck building on the 12th Ave side; a rooftop pavilion,
    terrace and one-acre farm.

Phase 1.1 placed the glass volume at the north corner. That was wrong and is corrected here: the glass
entrance cube stands at the SOUTH end of the 11th Avenue frontage, with the silver metal-panel pier on its
north side and the panel-clad expansion running north from it. The 1986 building (to the south) is not
represented. Dimensions are estimates from photographs; see the standard for every assumption.

Local frame (three.js, pxframe): 11th Avenue façade on +Z (z = 120), x along the avenue with SOUTH = −x,
depth 240 m to 12th Avenue (z = −120). Origin at the footprint centre, ground level.
Out: app/public/models/javits/javits.glb
"""
from __future__ import annotations

import math
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import bpy  # noqa: E402
import bmesh  # noqa: E402

import pxkit as K  # noqa: E402
from pxframe import b, box_into, cyl, quad, tb  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "app", "public", "models", "javits")

FRONT = 120.0  # 11th Avenue façade plane
BACK = -120.0  # 12th Avenue
SOUTH, NORTH = -78.0, 78.0
# the glass entrance cube (estimated from the 11th Ave photograph: about as tall as it is wide)
CUBE_X0, CUBE_X1, CUBE_Z0, CUBE_H = -78.0, -36.0, 80.0, 46.0
GIRDER_Y = 24.0
# the silver metal-panel pier: taller than the cube, projecting beyond the glass
PIER_X0, PIER_X1, PIER_Z0, PIER_Z1, PIER_H = -36.0, -24.0, 90.0, 124.0, 50.0
MAIN_X0, MAIN_H, ROOF_FLAT_Z = -24.0, 42.0, 30.0
CANOPY_Y, CANOPY_D = 6.0, 12.0


def bands(name: str, x0: float, z0: float, x1: float, z1: float, y0: float, y1: float, h: float, gap: float, role: str) -> bpy.types.Object:
    """Metal-panel cladding as stacked bands with a shadow reveal between them (the reveals are geometry)."""
    bm = bmesh.new()
    box_into(bm, (x0 + 0.06, y0, z0 + 0.06), (x1 - 0.06, y1, z1 - 0.06))  # the reveal backing
    n = max(1, round((y1 - y0) / h))
    dh = (y1 - y0) / n
    for i in range(n):
        box_into(bm, (x0, y0 + i * dh + gap / 2, z0), (x1, y0 + (i + 1) * dh - gap / 2, z1))
    return K.mesh_object(name, bm, role)


def tri_fin(bm: bmesh.types.BMesh, along: str, u: float, w: float, y0: float, h: float, plane: float, t: float, lean: float) -> None:
    """One serrated crown tooth: a triangle in the façade plane, `t` thick, leaning outward by `lean`."""
    if along == "x":
        p = [(u, y0, plane), (u + w, y0, plane), (u + w * 0.15, y0 + h, plane + lean)]
        q = [(x, y, z - t) for x, y, z in p]
    else:  # along z, plane is x
        p = [(plane, y0, u), (plane, y0, u + w), (plane - lean, y0 + h, u + w * 0.15)]
        q = [(x + t, y, z) for x, y, z in p]
    a = [bm.verts.new(b(*v)) for v in p]
    c = [bm.verts.new(b(*v)) for v in q]
    bm.faces.new(a)
    bm.faces.new(c[::-1])
    for i in range(3):
        j = (i + 1) % 3
        bm.faces.new((a[i], c[i], c[j], a[j]))


def build() -> list[bpy.types.Object]:
    O: list[bpy.types.Object] = []
    add = O.append

    # ------------------------------------------------------------------ the glass entrance cube (south end)
    # lobby floor
    add(tb("atrium_floor", CUBE_X0, -0.3, CUBE_Z0, CUBE_X1, 0.0, FRONT, "granite_dark"))
    # steel frame: corner columns, the central front column, mid-height girder and top ring beam
    for x in (CUBE_X0, (CUBE_X0 + CUBE_X1) / 2, CUBE_X1):
        add(tb(f"col_front_{x:.0f}", x - 0.6, 0, FRONT - 1.2, x + 0.6, CUBE_H, FRONT, "metal_alu"))
    for z in (CUBE_Z0, (CUBE_Z0 + FRONT) / 2):
        add(tb(f"col_south_{z:.0f}", CUBE_X0, 0, z - 0.6, CUBE_X0 + 1.2, CUBE_H, z + 0.6, "metal_alu"))
    for y0, d in ((GIRDER_Y, 2.4), (CUBE_H - 2.2, 2.2)):
        add(tb(f"beam_front_{y0:.0f}", CUBE_X0, y0, FRONT - 1.4, CUBE_X1, y0 + d, FRONT + 0.2, "metal_alu"))
        add(tb(f"beam_south_{y0:.0f}", CUBE_X0 - 0.2, y0, CUBE_Z0, CUBE_X0 + 1.4, y0 + d, FRONT, "metal_alu"))
    # curtain wall: clear glass, slender vertical mullion fins every 1.5 m, few transoms
    add(quad("cw_front", [(CUBE_X0, 0, FRONT - 0.6), (CUBE_X1, 0, FRONT - 0.6), (CUBE_X1, CUBE_H - 2.2, FRONT - 0.6), (CUBE_X0, CUBE_H - 2.2, FRONT - 0.6)], "glass_clear"))
    add(quad("cw_south", [(CUBE_X0 + 0.6, 0, CUBE_Z0), (CUBE_X0 + 0.6, 0, FRONT), (CUBE_X0 + 0.6, CUBE_H - 2.2, FRONT), (CUBE_X0 + 0.6, CUBE_H - 2.2, CUBE_Z0)], "glass_clear"))
    bm = bmesh.new()
    x = CUBE_X0 + 1.5
    while x < CUBE_X1 - 0.5:
        box_into(bm, (x - 0.05, 0, FRONT - 0.95), (x + 0.05, CUBE_H - 2.2, FRONT - 0.6))
        x += 1.5
    z = CUBE_Z0 + 1.5
    while z < FRONT - 0.5:
        box_into(bm, (CUBE_X0 + 0.6, 0, z - 0.05), (CUBE_X0 + 0.95, CUBE_H - 2.2, z + 0.05))
        z += 1.5
    for y in (6.0, 12.5, 18.0, 31.0, 37.5):
        box_into(bm, (CUBE_X0, y, FRONT - 0.8), (CUBE_X1, y + 0.12, FRONT - 0.6))
        box_into(bm, (CUBE_X0 + 0.6, y, CUBE_Z0), (CUBE_X0 + 0.8, y + 0.12, FRONT))
    add(K.mesh_object("cw_mullions", bm, "metal_alu"))
    # glazed roof with glass louvres beneath its steel grid
    add(quad("roof_glass", [(CUBE_X0, CUBE_H, CUBE_Z0), (CUBE_X1, CUBE_H, CUBE_Z0), (CUBE_X1, CUBE_H, FRONT), (CUBE_X0, CUBE_H, FRONT)], "glass_clear"))
    bm = bmesh.new()
    z = CUBE_Z0 + 2.0
    while z < FRONT - 1.0:
        box_into(bm, (CUBE_X0 + 1.2, CUBE_H - 1.6, z - 0.6), (CUBE_X1, CUBE_H - 1.55, z + 0.6))
        z += 2.0
    add(K.mesh_object("roof_louvres", bm, "glass_dark"))
    bm = bmesh.new()
    for x in (CUBE_X0 + 10.5, CUBE_X0 + 21, CUBE_X0 + 31.5):
        box_into(bm, (x - 0.3, CUBE_H - 1.2, CUBE_Z0), (x + 0.3, CUBE_H, FRONT))
    for z in (CUBE_Z0 + 10, CUBE_Z0 + 20, CUBE_Z0 + 30):
        box_into(bm, (CUBE_X0, CUBE_H - 1.2, z - 0.3), (CUBE_X1, CUBE_H, z + 0.3))
    add(K.mesh_object("roof_grid", bm, "metal_alu"))
    # the serrated crown along the ring beam (front and south edges)
    bm = bmesh.new()
    u = CUBE_X0
    while u < CUBE_X1 - 2.0:
        tri_fin(bm, "x", u, 2.4, CUBE_H, 2.4, FRONT + 0.1, 0.12, 0.6)
        u += 2.6
    u = CUBE_Z0
    while u < FRONT - 2.0:
        tri_fin(bm, "z", u, 2.4, CUBE_H, 2.4, CUBE_X0 - 0.1, 0.12, 0.6)
        u += 2.6
    add(K.mesh_object("crown", bm, "metal_alu"))
    # inside: prefunction terraces stepping into the atrium from the back and the north, lit slab edges
    for k, y in enumerate((9.0, 18.0, 27.0, 36.0)):
        dz = 10.0 - k * 1.5
        add(tb(f"terrace_back_{k}", CUBE_X0 + 1.5, y - 0.6, CUBE_Z0, CUBE_X1, y, CUBE_Z0 + dz, "plaster_white"))
        add(tb(f"terrace_north_{k}", CUBE_X1 - 7.0 + k * 1.0, y - 0.6, CUBE_Z0 + dz, CUBE_X1, y, FRONT - 6.0, "plaster_white"))
        add(tb(f"terrace_rail_{k}", CUBE_X0 + 1.5, y, CUBE_Z0 + dz - 0.05, CUBE_X1 - 7.0 + k * 1.0, y + 1.1, CUBE_Z0 + dz, "glass_clear"))
        add(tb(f"terrace_light_{k}", CUBE_X0 + 1.5, y - 0.66, CUBE_Z0 + dz - 0.3, CUBE_X1 - 7.0 + k * 1.0, y - 0.6, CUBE_Z0 + dz - 0.2, "light_warm"))
    # the prefunction behind: lit rooms seen through the atrium
    add(quad("atrium_back", [(CUBE_X0, 0, CUBE_Z0 + 0.02), (CUBE_X1, 0, CUBE_Z0 + 0.02), (CUBE_X1, CUBE_H, CUBE_Z0 + 0.02), (CUBE_X0, CUBE_H, CUBE_Z0 + 0.02)], "glass_interior"))
    add(quad("atrium_north", [(CUBE_X1 - 0.02, 0, CUBE_Z0), (CUBE_X1 - 0.02, 0, FRONT), (CUBE_X1 - 0.02, CUBE_H, FRONT), (CUBE_X1 - 0.02, CUBE_H, CUBE_Z0)], "glass_interior"))
    # escalators rising to the first terrace (simplified)
    for x in (-66.0, -62.0):
        bm = bmesh.new()
        p = [(x, 0.0, 104.0), (x + 2.4, 0.0, 104.0), (x + 2.4, 9.0, CUBE_Z0 + 10.0), (x, 9.0, CUBE_Z0 + 10.0)]
        vs = [bm.verts.new(b(*v)) for v in p]
        bm.faces.new(vs)
        bmesh.ops.solidify(bm, geom=list(bm.faces), thickness=0.9)
        add(K.mesh_object(f"escalator_{x:.0f}", bm, "metal_alu"))
    # the entrance canopy: a deep cantilever with downlights over the vestibules
    add(tb("canopy", CUBE_X0 - 2.0, CANOPY_Y, FRONT, PIER_X1, CANOPY_Y + 1.4, FRONT + CANOPY_D, "metal_silver_panel"))
    bm = bmesh.new()
    for x in range(int(CUBE_X0), int(PIER_X1) - 1, 3):
        for z in (FRONT + 3.0, FRONT + 6.0, FRONT + 9.0):
            box_into(bm, (x + 0.8, CANOPY_Y - 0.02, z - 0.2), (x + 1.2, CANOPY_Y, z + 0.2))
    add(K.mesh_object("canopy_downlights", bm, "light_warm"))
    # three glass vestibules
    for cx in (-70.0, -57.0, -44.0):
        add(tb(f"vest_glass_{cx:.0f}", cx - 3.0, 0, FRONT, cx + 3.0, 3.4, FRONT + 3.2, "glass_clear"))
        bm = bmesh.new()
        box_into(bm, (cx - 3.0, 3.4, FRONT), (cx + 3.0, 3.6, FRONT + 3.2))
        for xx in (cx - 3.0, cx - 1.0, cx + 1.0, cx + 3.0):
            box_into(bm, (xx - 0.05, 0, FRONT + 3.15), (xx + 0.05, 3.4, FRONT + 3.25))
        box_into(bm, (cx - 3.0, 2.4, FRONT + 3.15), (cx + 3.0, 2.5, FRONT + 3.25))
        add(K.mesh_object(f"vest_frame_{cx:.0f}", bm, "metal_dark"))

    # ------------------------------------------------------------------ the silver pier (north of the cube)
    add(bands("pier", PIER_X0, PIER_Z0, PIER_X1, PIER_Z1, 0.0, PIER_H, 1.5, 0.05, "metal_silver_panel"))
    add(tb("pier_graze", PIER_X0, 0.0, PIER_Z1, PIER_X1, 0.05, PIER_Z1 + 0.08, "light_warm"))

    # ------------------------------------------------------------------ the expansion (metal-panel envelope)
    # flat roof over the front third (terrace, pavilion), a gently pitched roof over the halls behind
    add(tb("main_core", MAIN_X0 + 0.3, 0.0, BACK + 0.3, NORTH - 0.3, MAIN_H, FRONT - 2.3, "metal_dark"))
    ridge_z, ridge_y = -45.0, MAIN_H + 5.0
    bm = bmesh.new()
    prof = [(ROOF_FLAT_Z, MAIN_H), (ridge_z, ridge_y), (BACK, MAIN_H), (BACK, MAIN_H - 0.2), (ROOF_FLAT_Z, MAIN_H - 0.2)]
    a = [bm.verts.new(b(MAIN_X0, y, z)) for z, y in prof]
    c = [bm.verts.new(b(NORTH, y, z)) for z, y in prof]
    bm.faces.new(a)
    bm.faces.new(c[::-1])
    for i in range(len(prof)):
        j = (i + 1) % len(prof)
        bm.faces.new((a[i], c[i], c[j], a[j]))
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    add(K.mesh_object("roof_pitch", bm, "metal_silver_panel"))
    # 11th Avenue façade: dark glazed base, a band, then vertical silver panel strips with full-height glass slots
    zf = FRONT - 2.0
    add(tb("base_glass", MAIN_X0 + 0.5, 0.0, zf - 0.3, NORTH, 6.0, zf, "glass_dark"))
    add(tb("base_band", MAIN_X0, 6.0, zf - 0.3, NORTH, 7.4, zf + 0.25, "metal_dark"))
    strips = bmesh.new()
    slots = bmesh.new()
    x = MAIN_X0
    i = 0
    while x < NORTH - 0.1:
        w = 1.5
        if i % 9 == 4:
            box_into(slots, (x, 7.4, zf - 0.35), (x + w * 2, MAIN_H - 2.5, zf - 0.25))
            x += w * 2
        else:
            depth = 0.25 + 0.12 * ((i * 7) % 3)  # strips at three depths: the skin's vertical rhythm
            box_into(strips, (x + 0.03, 7.4, zf - 0.3), (x + w - 0.03, MAIN_H - 2.5, zf + depth - 0.25))
        x += w
        i += 1
    add(K.mesh_object("facade_strips", strips, "metal_silver_panel"))
    add(K.mesh_object("facade_slots", slots, "glass_interior"))
    # roof-edge fins over the façade
    bm = bmesh.new()
    x = MAIN_X0
    while x < NORTH:
        box_into(bm, (x, MAIN_H - 2.5, zf - 0.2), (x + 0.12, MAIN_H + 1.6, zf + 0.6))
        x += 0.9
    box_into(bm, (MAIN_X0, MAIN_H - 2.5, zf - 0.3), (NORTH, MAIN_H - 2.2, zf + 0.6))
    add(K.mesh_object("facade_fins", bm, "metal_alu"))
    # north and south flanks: silver panels with horizontal reveals (simplified)
    add(bands("flank_north", NORTH - 0.6, BACK, NORTH, zf, 0.0, MAIN_H, 1.5, 0.05, "metal_silver_panel"))
    add(bands("flank_south", MAIN_X0, BACK, MAIN_X0 + 0.6, CUBE_Z0, 0.0, MAIN_H, 1.5, 0.05, "metal_silver_panel"))
    add(bands("flank_south_cube", SOUTH, BACK, SOUTH + 0.6, CUBE_Z0, 0.0, 30.0, 1.5, 0.05, "metal_silver_panel"))
    add(tb("south_wing", SOUTH + 0.6, 0.0, BACK, MAIN_X0, 30.0, CUBE_Z0, "metal_dark"))
    add(tb("south_wing_roof", SOUTH, 30.0, BACK, MAIN_X0, 30.4, CUBE_Z0, "metal_silver_panel"))
    # 12th Avenue side: the truck building's louvred screen (seen only from afar)
    bm = bmesh.new()
    for y in range(1, 40, 2):
        box_into(bm, (SOUTH, y, BACK - 0.4), (NORTH, y + 0.4, BACK + 0.3))
    add(K.mesh_object("truck_louvres", bm, "metal_dark"))

    # ------------------------------------------------------------------ the roof: pavilion, terrace, farm (schematic)
    add(tb("roof_terrace", MAIN_X0, MAIN_H, ROOF_FLAT_Z, NORTH, MAIN_H + 0.3, FRONT - 2.3, "concrete_paving"))
    px0, px1, pz0, pz1 = 8.0, 58.0, 62.0, 92.0  # ≈ 1,500 m² glass pavilion
    add(tb("pavilion_glass", px0, MAIN_H + 0.3, pz0, px1, MAIN_H + 6.6, pz1, "glass_interior"))
    add(tb("pavilion_roof", px0 - 2.0, MAIN_H + 6.6, pz0 - 2.0, px1 + 2.0, MAIN_H + 7.3, pz1 + 2.0, "metal_alu"))
    add(tb("pavilion_soffit_light", px0 - 1.9, MAIN_H + 6.55, pz1 + 1.6, px1 + 1.9, MAIN_H + 6.6, pz1 + 1.9, "light_warm"))
    add(tb("roof_rail", MAIN_X0, MAIN_H + 0.3, FRONT - 2.6, NORTH, MAIN_H + 1.4, FRONT - 2.5, "glass_clear"))
    # farm rows and greenhouse on the flat roof
    bm = bmesh.new()
    lawn = bmesh.new()
    for k in range(14):
        zz = ROOF_FLAT_Z + 2.0 + k * 2.0
        box_into(bm, (-14.0, MAIN_H + 0.3, zz), (4.0, MAIN_H + 0.75, zz + 1.2))
    box_into(lawn, (64.0, MAIN_H + 0.3, ROOF_FLAT_Z + 1.0), (NORTH - 1.0, MAIN_H + 0.45, FRONT - 6.0))
    add(K.mesh_object("farm_beds", bm, "planting_soil"))
    add(K.mesh_object("green_roof", lawn, "lawn"))
    add(tb("greenhouse", -20.0, MAIN_H + 0.3, ROOF_FLAT_Z + 32.0, -2.0, MAIN_H + 4.5, ROOF_FLAT_Z + 46.0, "glass_clear"))
    return O


def main() -> None:
    K.reset()
    objs = build()
    print(f"[javits] {len(objs)} objects")
    K.bake_ao(objs, samples=40, distance=8.0, max_edge=3.0, domain="CORNER")
    K.clean_ao(objs)
    os.makedirs(OUT, exist_ok=True)
    merged = K.join(objs, "javits")
    raw = K.export_glb(os.path.join(OUT, "javits.raw.glb"), [merged])
    K.optimize_glb(raw, os.path.join(OUT, "javits.glb"))
    os.remove(raw)
    if os.environ.get("PX_PREVIEW"):
        hdri = os.path.join(ROOT, "app", "public", "env", "venice_sunset_1k.hdr")
        pv = os.environ["PX_PREVIEW"]
        # the 11th Avenue view of the entrance (as in the portfolio photograph), and the frontage
        K.preview(os.path.join(pv, "jav_entrance.png"), cam_loc=b(-40, 1.7, 175), target=b(-56, 22, 110), hdri=hdri, lens=24, samples=32)
        K.preview(os.path.join(pv, "jav_front.png"), cam_loc=b(60, 1.7, 230), target=b(-20, 18, 110), hdri=hdri, lens=24, samples=32)


if __name__ == "__main__":
    main()
