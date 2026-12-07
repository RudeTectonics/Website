"""
The launch precinct (bpy): interconnected glass volumes on the waterfront.

Clear and frosted glass boxes with warm interiors, minimal dark steel framing, board-formed concrete, a long
reflecting pool against the bay and restrained planting. Twilight: the sun is 2.5 degrees below the horizon, so
the exterior is lit by the cool sky and the warm afterglow along the sunset axis, and the interiors glow.

Built in the plan frame (local x = s, local y = a, metres; the arrival axis a points to azimuth 300 degrees) under
one parent rotated into the world, so box-projected textures are not sheared.

    python pavilion.py --tex TEXDIR --skies SKYDIR --out OUT.blend [--base far.blend] [--protos DIR]

--base adds the precinct to the far world (for stills); without it the precinct stands alone under the sky (for
baking and the real-time export). Writes OUT.json with the stations (cameras) in plan coordinates.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "p3"))
sys.path.insert(0, os.path.join(HERE, "..", "city2"))
import arch as A  # noqa: E402
import geom as G  # noqa: E402
import mats3  # noqa: E402
import sky3  # noqa: E402

Z0 = 0.6            # top of the precinct plinth
FLOOR = 0.9         # interior floor level
SITE = dict(a0=226.0, a1=452.0, s0=-266.0, s1=-170.0)

# the volumes: name -> (a0, a1, s0, s1, z0, z1, kind)
VOLUMES = {
    "court":    (258.0, 282.0, -214.0, -194.0, Z0, 6.6, "concrete"),
    "link":     (276.0, 296.0, -228.0, -214.0, Z0, 4.1, "clear"),
    "gallery":  (290.0, 330.0, -246.0, -228.0, Z0, 7.6, "clear"),
    "upper":    (312.0, 356.0, -258.0, -240.0, 7.6, 12.1, "clear"),
    "lantern":  (358.0, 368.0, -236.0, -226.0, Z0, 20.6, "frosted"),
    "pavilion": (380.0, 410.0, -250.0, -238.0, Z0, 4.6, "frosted"),
}

# stations: name -> (eye (a, s, z), target (a, s, z), lens mm)
STATIONS = {
    "arrival":  ((212.0, -246.0, 2.25), (345.0, -240.0, 7.5), 30),
    "pool":     ((286.0, -253.5, 2.25), (372.0, -236.0, 10.0), 26),
    "gallery":  ((293.5, -237.0, 2.55), (330.0, -238.5, 3.4), 22),
    "court":    ((261.0, -204.0, 2.55), (282.0, -204.0, 3.0), 22),
    "upper":    ((315.0, -250.0, 9.55), (360.0, -262.0, 8.6), 22),
    "lantern":  ((344.0, -216.0, 2.25), (365.0, -232.0, 13.0), 24),
    "edge":     ((428.0, -262.0, 2.25), (300.0, -238.0, 6.0), 28),
}


# landscape rectangles (a0, a1, s0, s1) around the plinth (a 226-452, s -266 to -170)
LAND = dict(
    meadow=[(150.0, 560.0, -170.0, -40.0), (150.0, 200.0, -262.0, -170.0), (452.0, 560.0, -262.0, -170.0)],
    gravel=[(200.0, 222.4, -262.0, -170.0)],
)


SEG = 24.0   # longest box side (m): long boxes are cut into segments so the light-map atlas packs densely


def local_box(mb, a0, a1, s0, s1, z0, z1, mat):
    """An axis box in the plan frame (local x = s, local y = a), cut into pieces of at most SEG along a and s
    (the texture UVs are box-projected in metres, so the cuts do not show in the materials)."""
    a0, a1 = min(a0, a1), max(a0, a1)
    s0, s1 = min(s0, s1), max(s0, s1)
    na, ns = max(1, math.ceil((a1 - a0) / SEG - 1e-6)), max(1, math.ceil((s1 - s0) / SEG - 1e-6))
    da, ds = (a1 - a0) / na, (s1 - s0) / ns
    for i in range(na):
        for j in range(ns):
            aa0, ss0 = a0 + i * da, s0 + j * ds
            mb.box((ss0 + ds / 2, aa0 + da / 2, (z0 + z1) / 2), (ds, da, abs(z1 - z0)), mat)


def frosted_glass():
    m, nt, out = mats3._new("glass_frosted")
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    b.inputs["Base Color"].default_value = (0.96, 0.96, 0.94, 1)
    b.inputs["Roughness"].default_value = 0.42
    b.inputs["IOR"].default_value = 1.45
    b.inputs["Transmission Weight"].default_value = 1.0
    nt.links.new(b.outputs[0], out.inputs[0])
    return m


def plaster(name, col, rough=0.8):
    return mats3.principled(name, col, rough=rough)


def emitter(name, col, strength):
    return mats3.principled(name, (1, 1, 1), emission=col, strength=strength)


def area_light(parent, name, a, s, z, size_a, size_s, energy, color=(1.0, 0.78, 0.55)):
    """A downward area light (rectangle) in the plan frame."""
    ld = bpy.data.lights.new(name, "AREA")
    ld.shape = "RECTANGLE"
    ld.size, ld.size_y = size_s, size_a
    ld.energy = energy
    ld.color = color
    ob = bpy.data.objects.new(name, ld)
    ob.location = (s, a, z)
    ob.parent = parent
    bpy.context.scene.collection.objects.link(ob)
    return ob


def build(M, coll, parent):
    """All precinct geometry. Returns {object name: role} for the baker."""
    roles = {}
    lum = emitter("launch_lum_strip", (1.0, 0.76, 0.5), 18.0)
    lum_soft = emitter("launch_lum_soft", (1.0, 0.8, 0.6), 4.0)
    ceil = plaster("launch_ceiling", (0.82, 0.8, 0.77), 0.9)
    wall_w = plaster("launch_wall_white", (0.86, 0.85, 0.82), 0.85)
    frosted = frosted_glass()
    clear = M["glass_clear"]
    steel = M["dark_metal"]

    def mk(name, role, fn):
        mb = A.MB(name)
        fn(mb)
        ob = mb.build(coll)
        if ob is not None:
            ob.parent = parent
            roles[ob.name] = role
        return ob

    # ---- ground: plinth, paving, deck, pool, steps
    def ground(mb):
        a0, a1, s0, s1 = SITE["a0"], SITE["a1"], SITE["s0"], SITE["s1"]
        # plinth body (sea wall on the water side), lowered under the pool
        local_box(mb, a0, a1, s0, s1, -3.6, -0.45, M["concrete_smooth"])
        local_box(mb, a0, a1, -266.0, -250.0, -0.45, Z0 - 0.14, M["concrete_smooth"])
        # paving (leaving the pool and the deck)
        for (pa0, pa1, ps0, ps1) in [(a0, a1, -232.0, s1), (a0, 244.0, -250.0, -232.0), (430.0, a1, -250.0, -232.0)]:
            local_box(mb, pa0, pa1, ps0, ps1, -0.45, Z0 - 0.06, M["concrete_smooth"])
            local_box(mb, pa0, pa1, ps0, ps1, Z0 - 0.06, Z0, M["limestone_tiles"])
        # steps up from the city ground on the arrival side
        for k in range(3):
            local_box(mb, a0 - 1.2 * (k + 1), a0 - 1.2 * k, s0 + 14, s1, -0.02, Z0 - 0.2 * (k + 1) + 0.02, M["limestone_tiles"])
    mk("L_ground", "ground", ground)

    # ---- landscape: a dark meadow around the plinth, a gravel forecourt on the arrival side
    meadow = mats3.pbr("launch_meadow", "Grass004", 3.0, tint=(0.42, 0.46, 0.36), rough_add=0.2, normal=0.8, vary=0.0)
    gravel = mats3.pbr("launch_gravel", "Gravel022", 2.0, tint=(0.62, 0.6, 0.57), rough_add=0.1, normal=0.9, vary=0.0)

    def land(mb):
        for (pa0, pa1, ps0, ps1) in LAND["meadow"]:
            local_box(mb, pa0, pa1, ps0, ps1, -0.4, 0.02, meadow)
        for (pa0, pa1, ps0, ps1) in LAND["gravel"]:
            local_box(mb, pa0, pa1, ps0, ps1, -0.4, 0.03, gravel)
    mk("L_land", "ground", land)

    def deck(mb):
        local_box(mb, SITE["a0"], SITE["a1"], -266.0, -250.0, Z0 - 0.14, Z0 - 0.02, M["wood"])
        local_box(mb, SITE["a0"], SITE["a1"], -266.6, -266.0, -3.6, Z0 - 0.02, M["concrete_smooth"])
    mk("L_deck", "ground", deck)

    def pool_edge(mb):
        # dark granite coping and the basin floor
        local_box(mb, 244.0, 430.0, -250.0, -232.0, -0.4, -0.3, M["granite"])
        for (pa0, pa1, ps0, ps1) in [(244.0, 430.0, -250.6, -250.0), (244.0, 430.0, -232.0, -231.4),
                                     (243.4, 244.0, -250.6, -231.4), (430.0, 430.6, -250.6, -231.4)]:
            local_box(mb, pa0, pa1, ps0, ps1, -0.4, Z0 + 0.02, M["granite"])
    mk("L_pool_edge", "ground", pool_edge)

    def pool_water(mb):
        local_box(mb, 244.0, 430.0, -250.0, -232.0, Z0 - 0.09, Z0 - 0.06, M["water"])
    mk("L_pool_water", "water", pool_water)

    # ---- concrete: walls, blade, entrance canopy, the court
    def concrete(mb):
        cb = M["concrete_board"]
        local_box(mb, 236.0, 446.0, -174.0, -173.4, Z0, 3.2, cb)                 # long north wall
        local_box(mb, 370.0, 370.8, -225.0, -210.0, Z0, 16.6, cb)                # blade beside the lantern
        local_box(mb, 228.0, 240.0, -224.0, -223.4, Z0, 4.2, cb)                 # entrance wall
        local_box(mb, 226.0, 242.0, -236.0, -222.0, 4.2, 4.6, M["concrete_smooth"])   # entrance canopy
        # the court: four walls with a tall slot facing the pool (south side, s0)
        a0, a1, s0, s1, z0, z1, _ = VOLUMES["court"]
        t = 0.5
        local_box(mb, a0, a1, s1 - t, s1, z0, z1, cb)
        local_box(mb, a0, a0 + t, s0, s1, z0, z1, cb)
        local_box(mb, a1 - t, a1, s0, s1, z0, z1, cb)
        slot0, slot1 = 268.0, 271.0
        local_box(mb, a0, slot0, s0, s0 + t, z0, z1, cb)
        local_box(mb, slot1, a1, s0, s0 + t, z0, z1, cb)
        local_box(mb, a0, a1, s0, s1, z1 - 0.4, z1, M["concrete_smooth"])       # roof slab
        # the upper box sits on a concrete core and a single blade wall
        local_box(mb, 350.0, 351.0, -248.0, -240.0, Z0, 7.6, cb)
    mk("L_concrete", "concrete", concrete)

    # ---- glass volumes: panes, frames, floors, ceilings, lights
    for name, (a0, a1, s0, s1, z0, z1, kind) in VOLUMES.items():
        if kind == "concrete":
            # the court interior: timber lining, floor, a warm ceiling and the slot glass
            def court_int(mb, a0=a0, a1=a1, s0=s0, s1=s1, z1=z1):
                local_box(mb, a0 + 0.5, a1 - 0.5, s0 + 0.5, s1 - 0.5, Z0, FLOOR, M["wood_floor"])
                local_box(mb, a0 + 0.5, a1 - 0.5, s1 - 0.7, s1 - 0.5, FLOOR, z1 - 0.4, M["wood"])
                local_box(mb, a0 + 0.5, a1 - 0.5, s0 + 0.5, s1 - 0.5, z1 - 0.55, z1 - 0.4, ceil)
            mk("L_court_int", "interior", court_int)
            mk("L_court_glass", "glass_clear", lambda mb: local_box(mb, 268.0, 271.0, s0 + 0.2, s0 + 0.24, z0, z1 - 0.4, clear))
            mk("L_court_lum", "emitter", lambda mb: local_box(mb, a0 + 2, a1 - 2, s1 - 3.0, s1 - 2.6, z1 - 0.58, z1 - 0.55, lum))
            area_light(parent, "AL_court", (a0 + a1) / 2, (s0 + s1) / 2, z1 - 0.7, a1 - a0 - 3, s1 - s0 - 3, 900)
            continue
        gm = clear if kind == "clear" else frosted
        role = "glass_clear" if kind == "clear" else "glass_frosted"

        def panes(mb, a0=a0, a1=a1, s0=s0, s1=s1, z0=z0, z1=z1):
            e = 0.02
            local_box(mb, a0, a1, s0, s0 + e, z0, z1, gm)
            local_box(mb, a0, a1, s1 - e, s1, z0, z1, gm)
            local_box(mb, a0, a0 + e, s0, s1, z0, z1, gm)
            local_box(mb, a1 - e, a1, s0, s1, z0, z1, gm)
            if kind == "frosted":
                local_box(mb, a0, a1, s0, s1, z1 - e, z1, gm)
        mk(f"L_{name}_glass", role, panes)

        def frame(mb, a0=a0, a1=a1, s0=s0, s1=s1, z0=z0, z1=z1, kind=kind):
            f = 0.14
            band = 0.45 if kind == "clear" else 0.12
            for (pa, ps) in [(a0, s0), (a0, s1), (a1, s0), (a1, s1)]:
                local_box(mb, pa - f / 2, pa + f / 2, ps - f / 2, ps + f / 2, z0, z1, steel)
            # roof fascia and base band
            for zz0, zz1 in [(z1 - band, z1 + 0.02), (z0, z0 + 0.12)]:
                local_box(mb, a0 - f / 2, a1 + f / 2, s0 - f / 2, s0 + f / 2, zz0, zz1, steel)
                local_box(mb, a0 - f / 2, a1 + f / 2, s1 - f / 2, s1 + f / 2, zz0, zz1, steel)
                local_box(mb, a0 - f / 2, a0 + f / 2, s0, s1, zz0, zz1, steel)
                local_box(mb, a1 - f / 2, a1 + f / 2, s0, s1, zz0, zz1, steel)
            # mullions: sparse on clear glass, floor lines on frosted
            if kind == "clear":
                step = 4.0
                for pa in np.arange(a0 + step, a1 - 0.5, step):
                    for ps in (s0, s1):
                        local_box(mb, pa - 0.03, pa + 0.03, ps - 0.05, ps + 0.05, z0, z1, steel)
                for ps in np.arange(s0 + step, s1 - 0.5, step):
                    for pa in (a0, a1):
                        local_box(mb, pa - 0.05, pa + 0.05, ps - 0.03, ps + 0.03, z0, z1, steel)
            else:
                for zz in np.arange(z0 + 4.0, z1 - 1.0, 4.0):
                    for ps in (s0, s1):
                        local_box(mb, a0, a1, ps - 0.04, ps + 0.04, zz - 0.04, zz + 0.04, steel)
                    for pa in (a0, a1):
                        local_box(mb, pa - 0.04, pa + 0.04, s0, s1, zz - 0.04, zz + 0.04, steel)
        mk(f"L_{name}_frame", "steel", frame)

        if kind == "clear":
            def interior(mb, a0=a0, a1=a1, s0=s0, s1=s1, z0=z0, z1=z1, name=name):
                fz = z0 + 0.3
                local_box(mb, a0 + 0.1, a1 - 0.1, s0 + 0.1, s1 - 0.1, z0, fz, M["wood_floor"])           # floor
                local_box(mb, a0 + 0.1, a1 - 0.1, s0 + 0.1, s1 - 0.1, z1 - 0.6, z1 - 0.45, ceil)        # ceiling
                if name == "gallery":
                    # free-standing white walls for the hang, and benches
                    for pa in (300.0, 312.0):
                        local_box(mb, pa, pa + 7.0, -238.6, -238.2, fz, fz + 4.2, wall_w)
                    local_box(mb, 322.0, 322.4, -244.0, -234.0, fz, fz + 4.2, wall_w)
                    for pa in (303.5, 315.5):
                        local_box(mb, pa - 1.2, pa + 1.2, -242.6, -242.0, fz, fz + 0.45, M["wood"])
                if name == "upper":
                    for pa, ps in [(322.0, -252.0), (338.0, -246.0)]:
                        local_box(mb, pa - 1.6, pa + 1.6, ps - 0.5, ps + 0.5, fz, fz + 0.42, M["travertine"])
                    local_box(mb, 344.0, 352.0, -242.0, -241.2, fz, fz + 0.9, M["wood"])
                if name == "link":
                    local_box(mb, a0 + 0.1, a1 - 0.1, s1 - 0.6, s1 - 0.2, fz, fz + 0.9, M["wood"])
            mk(f"L_{name}_int", "interior", interior)

            def lights(mb, a0=a0, a1=a1, s0=s0, s1=s1, z1=z1):
                n = max(1, int((s1 - s0) // 4))
                for k in range(n):
                    ps = s0 + (k + 0.5) * (s1 - s0) / n
                    local_box(mb, a0 + 1.5, a1 - 1.5, ps - 0.08, ps + 0.08, z1 - 0.63, z1 - 0.6, lum)
            mk(f"L_{name}_lum", "emitter", lights)
            area_light(parent, f"AL_{name}", (a0 + a1) / 2, (s0 + s1) / 2, z1 - 0.7, a1 - a0 - 2, s1 - s0 - 2,
                       38.0 * (a1 - a0) * (s1 - s0) / 10.0)
        else:
            # frosted: a glowing inner lining (diffuse light box) and lamps inside
            def lantern_core(mb, a0=a0, a1=a1, s0=s0, s1=s1, z0=z0, z1=z1):
                local_box(mb, a0 + 0.6, a1 - 0.6, s0 + 0.6, s1 - 0.6, z0, z0 + 0.3, M["wood_floor"])
            mk(f"L_{name}_int", "interior", lantern_core)
            h = z1 - z0
            for k in range(max(1, int(h // 5))):
                zz = z0 + (k + 0.6) * h / max(1, int(h // 5))
                pt = bpy.data.lights.new(f"PL_{name}_{k}", "POINT")
                pt.energy = 2600.0 * (a1 - a0) * (s1 - s0) / 100.0
                pt.color = (1.0, 0.74, 0.48)
                pt.shadow_soft_size = 1.5
                ob = bpy.data.objects.new(f"PL_{name}_{k}", pt)
                ob.location = ((s0 + s1) / 2, (a0 + a1) / 2, zz)
                ob.parent = parent
                bpy.context.scene.collection.objects.link(ob)

    # ---- exterior light: linear step lights in the north wall and the deck edge
    def ext_lum(mb):
        local_box(mb, 238.0, 444.0, -173.42, -173.38, Z0 + 0.25, Z0 + 0.3, lum_soft)
        local_box(mb, SITE["a0"] + 2, SITE["a1"] - 2, -250.02, -249.98, Z0 - 0.08, Z0 - 0.04, lum_soft)
    mk("L_ext_lum", "emitter", ext_lum)
    return roles


def _proto(name, protos_blend):
    ob = bpy.data.objects.get(name)
    if ob is None and protos_blend and os.path.exists(protos_blend):
        with bpy.data.libraries.load(protos_blend, link=False) as (src, dst):
            dst.objects = [n for n in src.objects if n == name]
        ob = bpy.data.objects.get(name)
    return ob


def plant(parent, coll, protos_blend):
    """Restrained planting: a few trees along the north wall and grass beds (CC0 Poly Haven prototypes)."""
    out = {}
    rng = np.random.default_rng(11)
    for name, spots, scale_rng, skip in [
        ("proto_island_tree_03", [(248.0, -184.0), (262.0, -180.5), (300.0, -184.5), (332.0, -181.0), (392.0, -183.0),
                                  (418.0, -179.5), (438.0, -185.0),
                                  # meadow: loose groups west and east of the plinth, a line beyond the north wall
                                  (168.0, -236.0), (176.0, -224.0), (161.0, -212.0), (184.0, -196.0), (170.0, -181.0),
                                  (466.0, -244.0), (478.0, -229.0), (470.0, -206.0), (492.0, -219.0), (488.0, -188.0),
                                  (236.0, -150.0), (274.0, -146.0), (318.0, -152.0), (362.0, -144.0), (404.0, -150.0),
                                  (446.0, -146.0)], (0.9, 1.25), 0.0),
        ("proto_grass_medium_02", [(a, s) for a in np.arange(240.0, 444.0, 2.2) for s in (-176.2, -177.6, -179.0)],
         (0.8, 1.2), 0.25),
    ]:
        src = _proto(name, protos_blend)
        if src is None:
            continue
        n = 0
        for (pa, ps) in spots:
            if rng.random() < skip:
                continue
            ob = bpy.data.objects.new(f"{name[6:]}_{n}", src.data)
            k = float(rng.uniform(*scale_rng))
            ob.scale = (k, k, k)
            ob.rotation_euler = (0, 0, float(rng.uniform(0, 2 * math.pi)))
            ob.location = (ps + float(rng.uniform(-0.4, 0.4)), pa + float(rng.uniform(-0.4, 0.4)), Z0)
            ob.parent = parent
            coll.objects.link(ob)
            n += 1
        out[name] = n
    return out


def clear_footprint(margin=6.0):
    """In the far world: remove the Phase 2 objects standing on the precinct (not the terrain, sea or city ground)."""
    removed = []
    for ob in list(bpy.data.objects):
        if ob.type not in ("MESH", "EMPTY", "CURVE") or ob.name.startswith(("L_", "terrain", "sea", "city_ground")):
            continue
        p = ob.matrix_world.translation
        a, s = G.W2P(p.x, p.y)
        if 150.0 - margin < a < 560.0 + margin and SITE["s0"] - 40 < s < -40.0 + margin:
            dims = ob.dimensions
            if max(dims) < 400:
                removed.append(ob.name)
    for n in removed:
        o = bpy.data.objects.get(n)
        if o is not None:
            bpy.data.objects.remove(o, do_unlink=True)
    return removed


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("--tex", required=True)
    ap.add_argument("--skies", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--base", default="")
    ap.add_argument("--protos", default="", help="a .blend holding proto_island_tree_03 and proto_grass_medium_02")
    ap.add_argument("--sky", default="qwantani_twilight")
    ap.add_argument("--sky-strength", type=float, default=0.1)
    ap.add_argument("--tint", type=float, nargs=3, default=[0.78, 0.88, 1.12], help="blue-hour tint of the far world's sky")
    ap.add_argument("--terrain-tint", type=float, nargs=3, default=[0.42, 0.46, 0.36])
    ap.add_argument("--drop", default="towers3,downtown,street_life,residences", help="far-world collections to leave out")
    a = ap.parse_args(argv)
    info = {}
    if a.base:
        bpy.ops.wm.open_mainfile(filepath=a.base)
        info["removed"] = clear_footprint()
        for ob in bpy.data.objects:          # the far world's own sun lamp (twilight: off)
            if ob.type == "LIGHT" and ob.data.type == "SUN":
                ob.data.energy = 0.0
        w = bpy.context.scene.world
        for n in w.node_tree.nodes:
            if n.type == "BACKGROUND":
                n.inputs["Strength"].default_value = a.sky_strength
            if n.type == "MIX" and getattr(n, "blend_type", "") == "MULTIPLY":
                n.inputs[7].default_value = (*a.tint, 1.0)
        m = bpy.data.materials.get("terrain")        # the sandy Phase 2 terrain, darkened toward dry grass
        if m is not None and m.use_nodes:
            nt = m.node_tree
            for b in [n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"]:
                inp = b.inputs["Base Color"]
                mul = nt.nodes.new("ShaderNodeMix")
                mul.data_type, mul.blend_type = "RGBA", "MULTIPLY"
                mul.inputs["Factor"].default_value = 1.0
                mul.inputs[7].default_value = (*a.terrain_tint, 1.0)
                if inp.is_linked:
                    nt.links.new(inp.links[0].from_socket, mul.inputs[6])
                else:
                    mul.inputs[6].default_value = inp.default_value
                nt.links.new(mul.outputs[2], inp)
        for cname in [c for c in a.drop.split(",") if c]:   # far-world collections left out of the launch scene
            c = bpy.data.collections.get(cname)
            if c is not None:
                for ob in list(c.all_objects):
                    bpy.data.objects.remove(ob, do_unlink=True)
                info.setdefault("dropped", []).append(cname)
        if "downtown" in a.drop and bpy.data.objects.get("city_ground") is not None:
            bpy.data.objects.remove(bpy.data.objects["city_ground"], do_unlink=True)
    else:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        f, strength, warm, *rest = sky3.SKIES[a.sky]
        info["sky"] = sky3.build(os.path.join(a.skies, f), a.sky_strength, warm=warm, sun_el=rest[0] if rest else None)
    M = mats3.library(a.tex)
    coll = G.collection("launch")
    parent = bpy.data.objects.new("launch_root", None)
    coll.objects.link(parent)
    parent.rotation_euler = (0, 0, G.plan_rot())
    info["roles"] = build(M, coll, parent)
    info["planting"] = plant(parent, coll, a.protos)
    info["stations"] = {k: dict(eye=v[0], target=v[1], lens=v[2]) for k, v in STATIONS.items()}
    info["volumes"] = VOLUMES
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    bpy.ops.wm.save_as_mainfile(filepath=a.out, compress=False)
    json.dump(info, open(os.path.splitext(a.out)[0] + ".json", "w"), indent=1, default=str)
    print("[pavilion] saved", a.out, len(info["roles"]), "objects")


if __name__ == "__main__":
    main()
