"""
Storyboard refinements on the production world (run on the GPU pod, before the look pass):

- "Filament": an ultra-slender 720 m supertall behind downtown (slenderness about 1:24), white vertical fins over
  pale silver glass, rising into a cloud deck so that its top fades into the clouds (storyboard panels 01, 08);
- a volumetric cloud deck over the city (430-560 m), soft and broken (noise density), lit by the sky;
- the arrival garden: warm uplights washing the board-formed wall, tall palms rising behind it, denser planting
  along its foot (panel 07).

    python refine.py IN.blend OUT.blend --tex P3/mat2k
"""
from __future__ import annotations

import argparse
import math
import os
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "p3"))
sys.path.insert(0, os.path.join(HERE, "..", "city2"))
import arch as A  # noqa: E402
import geom as G  # noqa: E402
from towers_p import floors_list, materials, tri_round, rot  # noqa: E402

FILAMENT = (1292.0, 300.0)


def clear_site(a, s, r=48.0):
    gone = 0
    for ob in list(bpy.data.objects):
        if ob.type not in ("MESH", "EMPTY") or not ob.users_collection:
            continue
        if ob.users_collection[0].name not in ("downtown",):
            continue
        p = ob.matrix_world.translation
        pa, ps = G.W2P(p.x, p.y)[:2]
        if math.hypot(pa - a, ps - s) < r:
            bpy.data.objects.remove(ob, do_unlink=True)
            gone += 1
    return gone


def t_filament(M, coll, rng, H=720.0):
    name = "PRD_filament"
    Hg = H - 40.0

    def outline(z):
        t = z / Hg
        return rot(tri_round(16.0 * (1 - 0.62 * t ** 1.2) + 2.0, 0.22, 72), 0.35 * t)

    fl = floors_list(14.0, Hg, 4.4)
    out = A.facade(name, coll, outline, [14.0] + fl, M, rng, glass=M["glass_silver"], frame=M["white_metal"],
                   band=0.0, fin_depth=0.8, fin_w=0.18, fin_every=4, lit=0.45, fin_mat=M["white_metal"])
    mb = A.MB(name + "_crown")
    mb.tube(np.array([[0, 0, Hg - 2.0], [0, 0, H]]), [outline(Hg)[0, 0] * 0.8, 0.15], M["white_metal"], sides=24)
    mb.prism(A.offset(outline(14.0), -2.0), 0.18, 14.0, M["limestone"])
    mb.prism(A.rrect(60.0, 60.0, 8.0, 4), 0.0, 0.18, M["paving"])
    return out + [mb.build(coll)], H


def cloud_deck(coll, z0=430.0, z1=560.0):
    """A broken cloud layer over the city: a box volume with noise-driven density."""
    a0, a1, s0, s1 = 250.0, 2600.0, -700.0, 1000.0
    corners = [G.P2W(a, s, 0) for a, s in ((a0, s0), (a1, s0), (a1, s1), (a0, s1))]
    V = [(c[0], c[1], z) for z in (z0, z1) for c in corners]
    F = [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
    me = bpy.data.meshes.new("cloud_deck")
    me.from_pydata(V, [], F)
    ob = bpy.data.objects.new("cloud_deck", me)
    coll.objects.link(ob)
    m = bpy.data.materials.new("cloud_deck")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.0028, 0.0028, 0.008)
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Detail"].default_value = 6.0
    nz.inputs["Roughness"].default_value = 0.6
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs[0], nz.inputs["Vector"])
    # density: noise thresholded, thinning toward the top and bottom of the deck
    cr = nt.nodes.new("ShaderNodeMapRange")
    cr.inputs["From Min"].default_value = 0.5
    cr.inputs["From Max"].default_value = 0.72
    cr.inputs["To Min"].default_value = 0.0
    cr.inputs["To Max"].default_value = 0.0045
    nt.links.new(nz.outputs["Fac"], cr.inputs["Value"])
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    prof = nt.nodes.new("ShaderNodeMath")
    prof.operation = "SINE"
    k = nt.nodes.new("ShaderNodeMath")
    k.operation = "MULTIPLY"
    k.inputs[1].default_value = math.pi
    nt.links.new(sep.outputs["Z"], k.inputs[0])
    nt.links.new(k.outputs[0], prof.inputs[0])
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    nt.links.new(cr.outputs[0], mul.inputs[0])
    nt.links.new(prof.outputs[0], mul.inputs[1])
    nt.links.new(mul.outputs[0], vol.inputs["Density"])
    vol.inputs["Color"].default_value = (0.82, 0.8, 0.82, 1)
    vol.inputs["Anisotropy"].default_value = 0.45
    nt.links.new(vol.outputs[0], nt.nodes["Material Output"].inputs["Volume"])
    me.materials.append(m)
    ob.visible_shadow = False
    return ob


def garden_refine(coll, rng):
    """Uplights washing the garden wall; palms rising behind it; denser planting at its foot."""
    import garden as GD
    w = GD.WALL
    n = 0
    for a in np.arange(w["a0"] + 1.2, w["a1"], 2.6):
        ld = bpy.data.lights.new(f"wall_uplight_{n}", "SPOT")
        ld.energy = 60.0
        ld.color = (1.0, 0.7, 0.42)
        ld.spot_size = math.radians(38)
        ld.spot_blend = 0.8
        ld.shadow_soft_size = 0.05
        lo = bpy.data.objects.new(f"wall_uplight_{n}", ld)
        coll.objects.link(lo)
        p = G.P2W(a, w["s"] - 0.9, 0.12)
        lo.location = p
        tgt = G.P2W(a, w["s"] - 0.3, 3.2)
        from mathutils import Vector
        lo.rotation_euler = (Vector(tgt) - Vector(p)).to_track_quat("-Z", "Y").to_euler()
        n += 1
    protos = [o for o in bpy.data.objects if o.name.startswith("proto_palm_")]
    palms = 0
    for k, (a, s) in enumerate([(203.0, -213.0), (209.5, -210.5), (216.0, -214.0), (221.5, -209.0), (196.0, -208.0),
                                (229.0, -212.0)]):
        if not protos:
            break
        p = bpy.data.objects.new(f"garden_palm_{k}", protos[(k * 2 + 1) % len(protos)].data)
        coll.objects.link(p)
        p.location = G.P2W(a, s, 0.05)
        sc = float(rng.uniform(0.75, 1.0))
        p.scale = (sc, sc, sc)
        p.rotation_euler = (0, 0, float(rng.uniform(0, 6.28)))
        palms += 1
    shrubs = [o for o in bpy.data.objects if o.name.startswith(("phproto_shrub_01", "phproto_shrub_02", "phproto_fern_02"))]
    added = 0
    for i in range(26):
        if not shrubs:
            break
        src = shrubs[i % len(shrubs)]
        a, s = float(rng.uniform(w["a0"], w["a1"])), float(rng.uniform(w["s"] - 3.2, w["s"] - 0.8))
        o = bpy.data.objects.new(f"garden_wallbed_{i}", src.data)
        coll.objects.link(o)
        h = float(rng.uniform(0.6, 1.3))
        k = h / max(src.get("native_height", 1.0), 1e-3)
        o.scale = (k, k, k)
        o.location = G.P2W(a, s, float(GD.ground_h(a, s)))
        o.rotation_euler = (0, 0, float(rng.uniform(0, 6.28)))
        added += 1
    return dict(uplights=n, palms=palms, wall_bed=added)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("blend"); ap.add_argument("out")
    ap.add_argument("--tex", default="")
    ap.add_argument("--no-clouds", action="store_true")
    ap.add_argument("--garden-only", action="store_true", help="only the garden refinements (the real-time precinct)")
    a = ap.parse_args(argv)
    bpy.ops.wm.open_mainfile(filepath=a.blend)
    rng = np.random.default_rng(23)
    info = {}
    if not a.garden_only:
        M = materials(a.tex)
        coll = G.collection("towers_prod")
        gone = clear_site(*FILAMENT)
        obs, H = t_filament(M, coll, rng)
        A.place(obs, "PRD_filament_grp", coll, FILAMENT[0], FILAMENT[1], 0.15, 0.0)
        info.update(filament_cleared=gone, filament_height=H)
    if not a.no_clouds and not a.garden_only:
        cloud_deck(G.collection("atmosphere"))
        info["cloud_deck"] = True
    info.update(garden_refine(G.collection("garden"), rng))
    bpy.ops.wm.save_as_mainfile(filepath=a.out, compress=False)
    print("[refine]", info)


if __name__ == "__main__":
    main()
