"""
PARALLAX - master architectural scene (arrival plaza, v1).

ONE authoritative scene from which every stage of the opening is derived: the sketchbook drawing, the immersive
graphite perspective, the Cycles reveal and the Three.js first-person start. The entrance camera is read from
tools/master/entrance_camera.json and is never redefined anywhere else.

Run with Blender's Python (bpy module or `blender -b -P`):

    python master_scene.py --assets DIR --out DIR --mode beauty --res 1280 720 --samples 128
    modes: beauty | clay_lit | clay_ambient | data | lines | glb | derived | blend

Blender frame: X east, Y north (True North), Z up, metres. glTF / three.js: (X, Z, -Y).
Assets (all CC0, downloaded to a cache OUTSIDE the repository, see tools/master/README.md):
  ASSETS/hdri/industrial_sunset_02_puresky_4k.hdr     Poly Haven
  ASSETS/tex/<id>/{diff,nor,rough}.jpg                 Poly Haven: concrete_slab_wall, concrete_tiles_02, granite_tile
  ASSETS/ph/<id>/2k/<id>_2k.gltf                       Poly Haven plants: jacaranda_tree, island_tree_02, shrub_02, shrub_04, fern_02
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import sys

import bpy  # noqa: E402  (bpy must be imported before bmesh/mathutils)
import bmesh
from mathutils import Euler, Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
CAM = json.load(open(os.path.join(HERE, "entrance_camera.json")))

# Object classes, written to the object-index pass and used by the drawing generator.
IDX_ARCH, IDX_VEG, IDX_CITY, IDX_WATER, IDX_GLASS, IDX_GROUND = 1, 2, 3, 4, 5, 6

# ---------------------------------------------------------------------------------------------- layout (metres)
WALL = dict(x0=6.0, x1=7.0, y0=18.0, y1=78.0, h=12.0)          # the monumental wall, on the meridian
POOL = dict(x0=1.4, x1=5.4, y0=20.0, y1=76.0, depth=0.38)       # reflecting pool at the wall's west foot
PLAZA = dict(x0=-36.0, x1=30.0, y0=-16.0, y1=118.0)
SUNDIAL = dict(x=-7.5, y=36.0, r=2.4)
LATITUDE = 34.05                                                # site latitude: gnomon inclination
SUN_AZIMUTH = 292.0                                             # compass degrees: west-north-west, late sun
SUN_LAMP_ELEVATION = 6.5                                        # the lamp sits a little above the HDRI's sun (2.2 deg) so light reaches the plaza
TREE_ROW_X = -21.0
PAVING = 1.5                                                    # precast paving slabs, metres, on the meridian grid


# ---------------------------------------------------------------------------------------------- helpers
def reset() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def nodes(mat):
    mat.use_nodes = True
    nt = mat.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    return nt


def N(nt, kind, **kw):
    n = nt.nodes.new(kind)
    for k, v in kw.items():
        setattr(n, k, v)
    return n


def L(nt, a, b):
    nt.links.new(a, b)


def img(path, non_color=False):
    im = bpy.data.images.load(path, check_existing=True)
    if non_color:
        im.colorspace_settings.name = "Non-Color"
    return im


def mesh_obj(name, bm, mat, idx=IDX_ARCH, coll=None):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    (coll or bpy.context.scene.collection).objects.link(ob)
    if mat:
        me.materials.append(mat)
    ob.pass_index = idx
    return ob


def box_bm(bm, lo, hi):
    (x0, y0, z0), (x1, y1, z1) = lo, hi
    v = [bm.verts.new(p) for p in ((x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
                                  (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1))]
    for f in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
        bm.faces.new([v[i] for i in f])


def box(name, lo, hi, mat, idx=IDX_ARCH, bevel=0.0, coll=None):
    bm = bmesh.new()
    box_bm(bm, lo, hi)
    ob = mesh_obj(name, bm, mat, idx, coll)
    if bevel > 0:
        m = ob.modifiers.new("bevel", "BEVEL")
        m.width = bevel
        m.segments = 2
        m.limit_method = "ANGLE"
        m.harden_normals = True
    return ob


# ---------------------------------------------------------------------------------------------- materials
class Mats:
    def __init__(self, A: str):
        self.A = A
        self.cache = {}

    def tex(self, tid, key):
        p = os.path.join(self.A, "tex", tid, key + ".jpg")
        return img(p, non_color=(key != "diff"))

    def pbr_tex(self, name, tid, scale, tint=(1, 1, 1), rough_mul=1.0, macro=0.12, bump_extra=None, normal_strength=1.0):
        """Image-based PBR in world space with box projection, macro tone variation and an optional height term."""
        m = bpy.data.materials.new(name)
        nt = nodes(m)
        out = N(nt, "ShaderNodeOutputMaterial")
        bs = N(nt, "ShaderNodeBsdfPrincipled")
        L(nt, bs.outputs[0], out.inputs[0])
        geo = N(nt, "ShaderNodeNewGeometry")
        mp = N(nt, "ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (1 / scale, 1 / scale, 1 / scale)
        L(nt, geo.outputs["Position"], mp.inputs["Vector"])
        def T(key):
            t = N(nt, "ShaderNodeTexImage", projection="BOX", projection_blend=0.25)
            t.image = self.tex(tid, key)
            L(nt, mp.outputs[0], t.inputs[0])
            return t
        d, r, n = T("diff"), T("rough"), T("nor")
        # macro variation: large soft clouds so no two areas of the surface read identically
        nz = N(nt, "ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = 0.08
        nz.inputs["Detail"].default_value = 6
        L(nt, geo.outputs["Position"], nz.inputs["Vector"])
        mr = N(nt, "ShaderNodeMapRange")
        mr.inputs["To Min"].default_value = 1 - macro
        mr.inputs["To Max"].default_value = 1 + macro * 0.6
        L(nt, nz.outputs["Fac"], mr.inputs["Value"])
        mul = N(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
        mul.inputs[0].default_value = 1.0
        L(nt, d.outputs["Color"], mul.inputs[6])
        cmb = N(nt, "ShaderNodeCombineColor")
        L(nt, mr.outputs[0], cmb.inputs[0]); L(nt, mr.outputs[0], cmb.inputs[1]); L(nt, mr.outputs[0], cmb.inputs[2])
        L(nt, cmb.outputs[0], mul.inputs[7])
        tn = N(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
        tn.inputs[0].default_value = 1.0
        tn.inputs[7].default_value = (*tint, 1)
        L(nt, mul.outputs[2], tn.inputs[6])
        color_out = tn.outputs[2]
        rm = N(nt, "ShaderNodeMath", operation="MULTIPLY")
        rm.inputs[1].default_value = rough_mul
        L(nt, r.outputs["Color"], rm.inputs[0])
        L(nt, rm.outputs[0], bs.inputs["Roughness"])
        nm = N(nt, "ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = normal_strength
        L(nt, n.outputs["Color"], nm.inputs["Color"])
        normal_out = nm.outputs[0]
        if bump_extra:
            color_out, normal_out = bump_extra(nt, geo, color_out, normal_out)
        L(nt, color_out, bs.inputs["Base Color"])
        L(nt, normal_out, bs.inputs["Normal"])
        m["px_role"] = name
        return m

    def wall_details(self, nt, geo, color, normal):
        """Formwork: 1.8 x 0.9 m panels, recessed joints, six tie holes per panel, per-panel tone, vertical bleed."""
        sep = N(nt, "ShaderNodeSeparateXYZ")
        L(nt, geo.outputs["Position"], sep.inputs[0])
        def M(op, a, b=None, c=None):
            n = N(nt, "ShaderNodeMath", operation=op)
            for i, v in enumerate((a, b, c)):
                if v is None:
                    continue
                if isinstance(v, (int, float)):
                    n.inputs[i].default_value = v
                else:
                    L(nt, v, n.inputs[i])
            return n.outputs[0]
        y, z = sep.outputs[1], sep.outputs[2]
        # tie holes on a 0.6 x 0.45 grid (six per panel)
        a = M("SUBTRACT", M("MODULO", y, 0.6), 0.3)
        b = M("SUBTRACT", M("MODULO", z, 0.45), 0.225)
        dist = M("SQRT", M("ADD", M("MULTIPLY", a, a), M("MULTIPLY", b, b)))
        hole = N(nt, "ShaderNodeMapRange", interpolation_type="SMOOTHSTEP")
        hole.inputs["From Min"].default_value = 0.013
        hole.inputs["From Max"].default_value = 0.021
        hole.inputs["To Min"].default_value = 1.0
        hole.inputs["To Max"].default_value = 0.0
        L(nt, dist, hole.inputs["Value"])
        # panel joints
        gy = M("MODULO", y, 1.8)
        jy = M("MINIMUM", gy, M("SUBTRACT", 1.8, gy))
        gz = M("MODULO", z, 0.9)
        jz = M("MINIMUM", gz, M("SUBTRACT", 0.9, gz))
        jd = M("MINIMUM", jy, jz)
        joint = N(nt, "ShaderNodeMapRange", interpolation_type="SMOOTHSTEP")
        joint.inputs["From Min"].default_value = 0.002
        joint.inputs["From Max"].default_value = 0.007
        joint.inputs["To Min"].default_value = 1.0
        joint.inputs["To Max"].default_value = 0.0
        L(nt, jd, joint.inputs["Value"])
        # per-panel tone: white noise of the panel index
        cxyz = N(nt, "ShaderNodeCombineXYZ")
        L(nt, M("FLOOR", M("DIVIDE", y, 1.8)), cxyz.inputs[0])
        L(nt, M("FLOOR", M("DIVIDE", z, 0.9)), cxyz.inputs[1])
        wn = N(nt, "ShaderNodeTexWhiteNoise", noise_dimensions="3D")
        L(nt, cxyz.outputs[0], wn.inputs["Vector"])
        tone = N(nt, "ShaderNodeMapRange")
        tone.inputs["To Min"].default_value = 0.93
        tone.inputs["To Max"].default_value = 1.06
        L(nt, wn.outputs["Value"], tone.inputs["Value"])
        # vertical bleed streaks from the top and below tie holes
        sc = N(nt, "ShaderNodeMapping")
        sc.inputs["Scale"].default_value = (1.0, 7.0, 0.22)
        L(nt, geo.outputs["Position"], sc.inputs["Vector"])
        st = N(nt, "ShaderNodeTexNoise")
        st.inputs["Scale"].default_value = 1.2
        st.inputs["Detail"].default_value = 4
        L(nt, sc.outputs[0], st.inputs["Vector"])
        sm = N(nt, "ShaderNodeMapRange")
        sm.inputs["From Min"].default_value = 0.45
        sm.inputs["From Max"].default_value = 0.7
        sm.inputs["To Min"].default_value = 1.0
        sm.inputs["To Max"].default_value = 0.88
        L(nt, st.outputs["Fac"], sm.inputs["Value"])
        f = M("MULTIPLY", tone.outputs[0], sm.outputs[0])
        f = M("MULTIPLY", f, M("SUBTRACT", 1.0, M("MULTIPLY", hole.outputs[0], 0.72)))
        f = M("MULTIPLY", f, M("SUBTRACT", 1.0, M("MULTIPLY", joint.outputs[0], 0.35)))
        cm = N(nt, "ShaderNodeCombineColor")
        L(nt, f, cm.inputs[0]); L(nt, f, cm.inputs[1]); L(nt, f, cm.inputs[2])
        mx = N(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
        mx.inputs[0].default_value = 1.0
        L(nt, color, mx.inputs[6]); L(nt, cm.outputs[0], mx.inputs[7])
        bump = N(nt, "ShaderNodeBump")
        bump.inputs["Distance"].default_value = 0.012
        bump.inputs["Strength"].default_value = 1.0
        h = M("ADD", M("MULTIPLY", hole.outputs[0], -1.0), M("MULTIPLY", joint.outputs[0], -0.6))
        L(nt, h, bump.inputs["Height"])
        L(nt, normal, bump.inputs["Normal"])
        return mx.outputs[2], bump.outputs[0]

    def paving_details(self, nt, geo, color, normal):
        """Precast slabs PAVING m square, laid on the meridian grid (joints on X and Y multiples of PAVING)."""
        sep = N(nt, "ShaderNodeSeparateXYZ")
        L(nt, geo.outputs["Position"], sep.inputs[0])
        def M(op, a, b=None):
            n = N(nt, "ShaderNodeMath", operation=op)
            for i, v in enumerate((a, b)):
                if v is None:
                    continue
                if isinstance(v, (int, float)):
                    n.inputs[i].default_value = v
                else:
                    L(nt, v, n.inputs[i])
            return n.outputs[0]
        x, y = sep.outputs[0], sep.outputs[1]
        gx = M("MODULO", M("ADD", x, 1000.0), PAVING)
        gy = M("MODULO", M("ADD", y, 1000.0), PAVING)
        jd = M("MINIMUM", M("MINIMUM", gx, M("SUBTRACT", PAVING, gx)), M("MINIMUM", gy, M("SUBTRACT", PAVING, gy)))
        joint = N(nt, "ShaderNodeMapRange", interpolation_type="SMOOTHSTEP")
        joint.inputs["From Min"].default_value = 0.002
        joint.inputs["From Max"].default_value = 0.006
        joint.inputs["To Min"].default_value = 1.0
        joint.inputs["To Max"].default_value = 0.0
        L(nt, jd, joint.inputs["Value"])
        cxyz = N(nt, "ShaderNodeCombineXYZ")
        L(nt, M("FLOOR", M("DIVIDE", x, PAVING)), cxyz.inputs[0])
        L(nt, M("FLOOR", M("DIVIDE", y, PAVING)), cxyz.inputs[1])
        wn = N(nt, "ShaderNodeTexWhiteNoise", noise_dimensions="3D")
        L(nt, cxyz.outputs[0], wn.inputs["Vector"])
        tone = N(nt, "ShaderNodeMapRange")
        tone.inputs["To Min"].default_value = 0.94
        tone.inputs["To Max"].default_value = 1.05
        L(nt, wn.outputs["Value"], tone.inputs["Value"])
        f = M("MULTIPLY", tone.outputs[0], M("SUBTRACT", 1.0, M("MULTIPLY", joint.outputs[0], 0.45)))
        cm = N(nt, "ShaderNodeCombineColor")
        L(nt, f, cm.inputs[0]); L(nt, f, cm.inputs[1]); L(nt, f, cm.inputs[2])
        mx = N(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
        mx.inputs[0].default_value = 1.0
        L(nt, color, mx.inputs[6]); L(nt, cm.outputs[0], mx.inputs[7])
        bump = N(nt, "ShaderNodeBump")
        bump.inputs["Distance"].default_value = 0.006
        L(nt, M("MULTIPLY", joint.outputs[0], -1.0), bump.inputs["Height"])
        L(nt, normal, bump.inputs["Normal"])
        return mx.outputs[2], bump.outputs[0]

    def build(self):
        c = self.cache
        c["wall"] = self.pbr_tex("concrete_wall", "concrete_slab_wall", 2.3, tint=(1.03, 0.99, 0.93), macro=0.10, bump_extra=self.wall_details, normal_strength=0.8)
        c["precast"] = self.pbr_tex("concrete_precast", "concrete_slab_wall", 3.0, tint=(1.08, 1.05, 1.0), macro=0.06, rough_mul=0.95, normal_strength=0.5)
        c["paving"] = self.pbr_tex("paving", "smooth_concrete_floor", 2.0, tint=(1.0, 0.98, 0.95), macro=0.08, normal_strength=0.7, bump_extra=self.paving_details)
        c["basalt"] = self.pbr_tex("basalt", "granite_tile", 2.3, tint=(0.55, 0.55, 0.56), rough_mul=0.55, macro=0.05)
        c["water"] = self.water()
        c["bronze"] = self.principled("bronze", (0.42, 0.28, 0.17), metallic=1.0, rough=0.38)
        c["glass"] = self.arch_glass()
        c["spandrel"] = self.principled("spandrel", (0.025, 0.028, 0.032), rough=0.07)
        c["mullion"] = self.principled("mullion", (0.16, 0.15, 0.14), metallic=1.0, rough=0.32)
        c["ceiling"] = self.principled("ceiling", (0.75, 0.74, 0.72), rough=0.9)
        c["floor_int"] = self.principled("floor_int", (0.22, 0.21, 0.2), rough=0.5)
        c["core"] = self.principled("core", (0.08, 0.08, 0.08), rough=0.7)
        c["light_warm"] = self.emitter("light_warm", (1.0, 0.74, 0.5), 9.0)
        c["bollard_light"] = self.emitter("bollard_light", (1.0, 0.7, 0.45), 30.0)
        c["city"] = self.city_facade()
        c["ground_far"] = self.principled("ground_far", (0.06, 0.065, 0.06), rough=0.9)
        c["soil"] = self.principled("soil", (0.05, 0.04, 0.03), rough=1.0)
        return c

    def principled(self, name, color, metallic=0.0, rough=0.5):
        m = bpy.data.materials.new(name)
        nt = nodes(m)
        out = N(nt, "ShaderNodeOutputMaterial")
        bs = N(nt, "ShaderNodeBsdfPrincipled")
        bs.inputs["Base Color"].default_value = (*color, 1)
        bs.inputs["Metallic"].default_value = metallic
        bs.inputs["Roughness"].default_value = rough
        L(nt, bs.outputs[0], out.inputs[0])
        m["px_role"] = name
        return m

    def emitter(self, name, color, strength):
        m = bpy.data.materials.new(name)
        nt = nodes(m)
        out = N(nt, "ShaderNodeOutputMaterial")
        em = N(nt, "ShaderNodeEmission")
        em.inputs["Color"].default_value = (*color, 1)
        em.inputs["Strength"].default_value = strength
        L(nt, em.outputs[0], out.inputs[0])
        m["px_role"] = name
        return m

    def arch_glass(self):
        """Flat architectural glazing: Fresnel reflection, straight-through tinted transmission (no refraction shift)."""
        m = bpy.data.materials.new("glass")
        nt = nodes(m)
        out = N(nt, "ShaderNodeOutputMaterial")
        fr = N(nt, "ShaderNodeFresnel")
        fr.inputs["IOR"].default_value = 1.52
        tr = N(nt, "ShaderNodeBsdfTransparent")
        tr.inputs["Color"].default_value = (0.70, 0.78, 0.78, 1)
        gl = N(nt, "ShaderNodeBsdfGlossy")
        gl.inputs["Roughness"].default_value = 0.015
        gl.inputs["Color"].default_value = (1, 1, 1, 1)
        mix = N(nt, "ShaderNodeMixShader")
        # boost reflection a little: architectural glass with a low-e coating
        mr = N(nt, "ShaderNodeMapRange")
        mr.inputs["To Min"].default_value = 0.12
        mr.inputs["To Max"].default_value = 1.0
        L(nt, fr.outputs[0], mr.inputs["Value"])
        L(nt, mr.outputs[0], mix.inputs[0])
        L(nt, tr.outputs[0], mix.inputs[1])
        L(nt, gl.outputs[0], mix.inputs[2])
        L(nt, mix.outputs[0], out.inputs[0])
        m["px_role"] = "glass"
        return m

    def water(self):
        m = bpy.data.materials.new("water")
        nt = nodes(m)
        out = N(nt, "ShaderNodeOutputMaterial")
        bs = N(nt, "ShaderNodeBsdfPrincipled")
        bs.inputs["Base Color"].default_value = (0.02, 0.03, 0.03, 1)
        bs.inputs["Roughness"].default_value = 0.0
        bs.inputs["IOR"].default_value = 1.333
        bs.inputs["Transmission Weight"].default_value = 1.0
        geo = N(nt, "ShaderNodeNewGeometry")
        nz = N(nt, "ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = 1.6
        nz.inputs["Detail"].default_value = 3
        L(nt, geo.outputs["Position"], nz.inputs["Vector"])
        bp = N(nt, "ShaderNodeBump")
        bp.inputs["Strength"].default_value = 0.06
        bp.inputs["Distance"].default_value = 0.02
        L(nt, nz.outputs["Fac"], bp.inputs["Height"])
        L(nt, bp.outputs[0], bs.inputs["Normal"])
        L(nt, bs.outputs[0], out.inputs[0])
        m["px_role"] = "water"
        return m

    def city_facade(self):
        """Distant city: dark glass with a window grid, a random share of windows lit warm."""
        m = bpy.data.materials.new("city")
        nt = nodes(m)
        out = N(nt, "ShaderNodeOutputMaterial")
        bs = N(nt, "ShaderNodeBsdfPrincipled")
        bs.inputs["Base Color"].default_value = (0.05, 0.055, 0.06, 1)
        bs.inputs["Roughness"].default_value = 0.25
        geo = N(nt, "ShaderNodeNewGeometry")
        sep = N(nt, "ShaderNodeSeparateXYZ")
        L(nt, geo.outputs["Position"], sep.inputs[0])
        add = N(nt, "ShaderNodeMath", operation="ADD")
        L(nt, sep.outputs[0], add.inputs[0]); L(nt, sep.outputs[1], add.inputs[1])
        cmb = N(nt, "ShaderNodeCombineXYZ")
        L(nt, add.outputs[0], cmb.inputs[0]); L(nt, sep.outputs[2], cmb.inputs[1])
        br = N(nt, "ShaderNodeTexBrick", offset=0.0)
        br.inputs["Scale"].default_value = 1.0
        br.inputs["Mortar Size"].default_value = 0.35
        br.inputs["Brick Width"].default_value = 3.0
        br.inputs["Row Height"].default_value = 3.6
        br.inputs["Color1"].default_value = (0, 0, 0, 1)
        br.inputs["Color2"].default_value = (1, 1, 1, 1)
        L(nt, cmb.outputs[0], br.inputs["Vector"])
        sepc = N(nt, "ShaderNodeSeparateColor")
        L(nt, br.outputs["Color"], sepc.inputs[0])
        lit = N(nt, "ShaderNodeMath", operation="GREATER_THAN")
        lit.inputs[1].default_value = 0.86
        L(nt, sepc.outputs[0], lit.inputs[0])
        win = N(nt, "ShaderNodeMath", operation="SUBTRACT")
        win.inputs[0].default_value = 1.0
        L(nt, br.outputs["Fac"], win.inputs[1])
        on = N(nt, "ShaderNodeMath", operation="MULTIPLY")
        L(nt, lit.outputs[0], on.inputs[0]); L(nt, win.outputs[0], on.inputs[1])
        st = N(nt, "ShaderNodeMath", operation="MULTIPLY")
        st.inputs[1].default_value = 2.2
        L(nt, on.outputs[0], st.inputs[0])
        bs.inputs["Emission Color"].default_value = (1.0, 0.72, 0.45, 1)
        L(nt, st.outputs[0], bs.inputs["Emission Strength"])
        L(nt, bs.outputs[0], out.inputs[0])
        m["px_role"] = "city"
        return m


# ---------------------------------------------------------------------------------------------- architecture
def build_architecture(M):
    W, P = WALL, POOL
    # plaza slab (top at z=0) with a cut for the pool
    bm = bmesh.new()
    x0, x1, y0, y1 = PLAZA["x0"], PLAZA["x1"], PLAZA["y0"], PLAZA["y1"]
    cx0, cx1, cy0, cy1 = P["x0"] - 0.35, P["x1"] + 0.35, P["y0"] - 0.35, P["y1"] + 0.35
    for lo, hi in (((x0, y0, -1.0), (cx0, y1, 0.0)), ((cx1, y0, -1.0), (x1, y1, 0.0)),
                   ((cx0, y0, -1.0), (cx1, cy0, 0.0)), ((cx0, cy1, -1.0), (cx1, y1, 0.0))):
        box_bm(bm, lo, hi)
    mesh_obj("plaza", bm, M["paving"], IDX_GROUND)
    # pool: basalt coping (flush), basalt basin, water surface 6 cm below the plaza
    for nm, lo, hi in (("coping_w", (cx0, cy0, -0.25), (P["x0"], cy1, 0.0)), ("coping_e", (P["x1"], cy0, -0.25), (cx1, cy1, 0.0)),
                       ("coping_s", (P["x0"], cy0, -0.25), (P["x1"], P["y0"], 0.0)), ("coping_n", (P["x0"], P["y1"], -0.25), (P["x1"], cy1, 0.0))):
        box(nm, lo, hi, M["basalt"], bevel=0.006)
    box("pool_basin", (P["x0"], P["y0"], -P["depth"] - 0.1), (P["x1"], P["y1"], -P["depth"]), M["basalt"])
    for nm, lo, hi in (("basin_w", (P["x0"] - 0.05, P["y0"], -P["depth"]), (P["x0"], P["y1"], -0.25)),
                       ("basin_e", (P["x1"], P["y0"], -P["depth"]), (P["x1"] + 0.05, P["y1"], -0.25))):
        box(nm, lo, hi, M["basalt"])
    wtr = box("water", (P["x0"], P["y0"], -P["depth"]), (P["x1"], P["y1"], -0.06), M["water"], IDX_WATER)
    # the wall: on the meridian, chamfered arrises, a 40 mm shadow-gap plinth
    box("wall", (W["x0"], W["y0"], 0.04), (W["x1"], W["y1"], W["h"]), M["wall"], bevel=0.018)
    box("wall_gap", (W["x0"] + 0.04, W["y0"] + 0.04, 0.0), (W["x1"] - 0.04, W["y1"] - 0.04, 0.04), M["core"])
    # ground east of the wall continues at plaza level (paving already covers to x1)
    # sundial: basalt bed, bronze gnomon inclined at the site latitude, bronze hour lines
    sd = SUNDIAL
    bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=sd["r"], depth=0.12, location=(sd["x"], sd["y"], 0.06))
    bed = bpy.context.object
    bed.name = "sundial_bed"
    bed.data.materials.append(M["basalt"])
    bed.pass_index = IDX_ARCH
    bv = bed.modifiers.new("bevel", "BEVEL"); bv.width = 0.01; bv.segments = 2; bv.limit_method = "ANGLE"
    L_g = 2.6
    hgt = L_g * math.tan(math.radians(LATITUDE))
    bm = bmesh.new()
    t = 0.035
    ys = sd["y"] - L_g / 2
    pts = [(ys, 0.12), (ys + L_g, 0.12), (ys + L_g, 0.12 + hgt)]
    vs = [bm.verts.new((sd["x"] - t / 2, y, z)) for y, z in pts] + [bm.verts.new((sd["x"] + t / 2, y, z)) for y, z in pts]
    bm.faces.new((vs[0], vs[1], vs[2])); bm.faces.new((vs[5], vs[4], vs[3]))
    for a, b in ((0, 1), (1, 2), (2, 0)):
        bm.faces.new((vs[a], vs[a + 3], vs[b + 3], vs[b]))
    g = mesh_obj("gnomon", bm, M["bronze"])
    bm = bmesh.new()
    phi = math.radians(LATITUDE)
    for h in range(-6, 7):
        th = math.atan(math.sin(phi) * math.tan(math.radians(15 * h)))
        if abs(h) == 6:
            th = math.copysign(math.pi / 2, h)
        ang = math.pi / 2 - th  # measured from +X; noon line points north (+Y)
        for i in range(2):
            pass
        r0, r1 = 0.55, sd["r"] - 0.12
        dx, dy = math.cos(ang), math.sin(ang)
        nx, ny = -dy * 0.008, dx * 0.008
        c0 = (sd["x"] + dx * r0, sd["y"] + dy * r0)
        c1 = (sd["x"] + dx * r1, sd["y"] + dy * r1)
        v = [bm.verts.new((c0[0] - nx, c0[1] - ny, 0.1205)), bm.verts.new((c1[0] - nx, c1[1] - ny, 0.1205)),
             bm.verts.new((c1[0] + nx, c1[1] + ny, 0.1205)), bm.verts.new((c0[0] + nx, c0[1] + ny, 0.1205))]
        bm.faces.new(v)
    mesh_obj("hour_lines", bm, M["bronze"])
    # precast benches along the pool, bollard lights along the coping
    for i, y in enumerate(range(26, 76, 12)):
        box(f"bench_{i}", (P["x0"] - 2.1, y, 0.0), (P["x0"] - 1.45, y + 3.2, 0.45), M["precast"], bevel=0.012)
    for i, y in enumerate(range(22, 78, 8)):
        box(f"bollard_{i}", (P["x0"] - 0.65, y, 0.0), (P["x0"] - 0.5, y + 0.15, 0.95), M["bronze"], bevel=0.004)
        box(f"bollard_lamp_{i}", (P["x0"] - 0.505, y + 0.02, 0.72), (P["x0"] - 0.498, y + 0.13, 0.86), M["bollard_light"])
    # parapet at the plateau edge: precast coping, the city 8 m below
    box("parapet", (PLAZA["x0"], PLAZA["y1"] - 0.5, 0.0), (PLAZA["x1"], PLAZA["y1"], 1.05), M["precast"], bevel=0.012)
    box("plateau_face", (PLAZA["x0"], PLAZA["y1"] - 0.5, -8.0), (PLAZA["x1"], PLAZA["y1"], 0.0), M["precast"])
    # tree planters (flush grates) along the west edge, soil discs
    for i, y in enumerate(range(10, 90, 11)):
        box(f"planter_{i}", (TREE_ROW_X - 1.4, y - 1.4, -0.02), (TREE_ROW_X + 1.4, y + 1.4, 0.38), M["precast"], bevel=0.012)
        box(f"soil_{i}", (TREE_ROW_X - 1.25, y - 1.25, 0.0), (TREE_ROW_X + 1.25, y + 1.25, 0.32), M["soil"], IDX_GROUND)
    return wtr


def curtain_wall_building(name, M, x0, y0, x1, y1, height, floor=4.0, module=1.5, lobby=6.0, seed=1):
    """A unitised curtain-wall building: mullions (60 x 200 mm), spandrel bands at every slab, vision glass,
    slab edges, lit ceilings with recessed light lines, a dark core. Every face is real geometry."""
    rnd = random.Random(seed)
    objs = []
    glass = bmesh.new(); mull = bmesh.new(); span = bmesh.new(); slab = bmesh.new(); ceil = bmesh.new(); lights = bmesh.new()
    inset = 0.25
    levels = [0.0, lobby] + [lobby + floor * (i + 1) for i in range(int((height - lobby) / floor))]
    top = levels[-1]
    faces = (("S", (x0, y0), (x1, y0), (0, -1)), ("E", (x1, y0), (x1, y1), (1, 0)), ("N", (x1, y1), (x0, y1), (0, 1)), ("W", (x0, y1), (x0, y0), (-1, 0)))
    for tag, a, b, nrm in faces:
        ax, ay = a; bx, by = b
        length = math.hypot(bx - ax, by - ay)
        ux, uy = (bx - ax) / length, (by - ay) / length
        nx, ny = nrm
        # glass plane, flush with the mullion inner line
        gx0, gy0 = ax + nx * -0.02, ay + ny * -0.02
        vs = [glass.verts.new((gx0, gy0, 0.0)), glass.verts.new((gx0 + ux * length, gy0 + uy * length, 0.0)),
              glass.verts.new((gx0 + ux * length, gy0 + uy * length, top)), glass.verts.new((gx0, gy0, top))]
        glass.faces.new(vs)
        n_mod = max(1, round(length / module))
        for i in range(n_mod + 1):
            s = i * length / n_mod
            cx, cy = ax + ux * s, ay + uy * s
            w, d = 0.03, 0.2
            lo = (min(cx - ux * w, cx + ux * w + nx * d), min(cy - uy * w, cy + uy * w + ny * d), 0.0)
            hi = (max(cx - ux * w, cx + ux * w + nx * d), max(cy - uy * w, cy + uy * w + ny * d), top)
            box_bm(mull, lo, hi)
        for lv in levels[1:]:
            # spandrel band (0.9 m) at each slab, a slim transom
            lo = (min(ax, bx) + (nx * 0.005 if nx < 0 else 0), min(ay, by) + (ny * 0.005 if ny < 0 else 0), lv - 0.45)
            hi = (max(ax, bx) + (nx * 0.005 if nx > 0 else 0), max(ay, by) + (ny * 0.005 if ny > 0 else 0), lv + 0.45)
            box_bm(span, lo, hi)
            lo = (min(ax, bx) + min(0, nx * 0.12), min(ay, by) + min(0, ny * 0.12), lv + 0.43)
            hi = (max(ax, bx) + max(0, nx * 0.12), max(ay, by) + max(0, ny * 0.12), lv + 0.48)
            box_bm(mull, lo, hi)
    # slabs and ceilings inside (seen through the glass), recessed light lines, random dark offices
    for k, lv in enumerate(levels[:-1]):
        nxt = levels[k + 1]
        box_bm(slab, (x0 + inset, y0 + inset, lv), (x1 - inset, y1 - inset, lv + 0.3))
        box_bm(ceil, (x0 + inset, y0 + inset, nxt - 0.52), (x1 - inset, y1 - inset, nxt - 0.5))
        lit = rnd.random() < 0.72
        if lit:
            ly = y0 + 2.0
            while ly < y1 - 2.0:
                box_bm(lights, (x0 + 1.0, ly, nxt - 0.535), (x1 - 1.0, ly + 0.08, nxt - 0.52))
                ly += 2.4
    objs.append(mesh_obj(name + "_glass", glass, M["glass"], IDX_GLASS))
    objs.append(mesh_obj(name + "_mullions", mull, M["mullion"], IDX_ARCH))
    objs.append(mesh_obj(name + "_spandrels", span, M["spandrel"], IDX_ARCH))
    objs.append(mesh_obj(name + "_slabs", slab, M["floor_int"], IDX_ARCH))
    objs.append(mesh_obj(name + "_ceilings", ceil, M["ceiling"], IDX_ARCH))
    objs.append(mesh_obj(name + "_lights", lights, M["light_warm"], IDX_ARCH))
    cw, cd = (x1 - x0) * 0.32, (y1 - y0) * 0.32
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    objs.append(box(name + "_core", (mx - cw / 2, my - cd / 2, 0), (mx + cw / 2, my + cd / 2, top + 3.0), M["core"]))
    objs.append(box(name + "_roof", (x0 + inset, y0 + inset, top), (x1 - inset, y1 - inset, top + 0.6), M["precast"]))
    return objs


def build_glass_buildings(M):
    curtain_wall_building("G1", M, 14.0, 92.0, 40.0, 118.0, 54.0, seed=3)
    curtain_wall_building("G2", M, -46.0, 100.0, -22.0, 122.0, 30.0, seed=7)
    # the terminating pavilion: low glass box under a deep cantilevered concrete roof
    curtain_wall_building("G3", M, -14.0, 104.0, 1.0, 113.0, 6.0, lobby=6.0, seed=11)
    box("G3_canopy", (-17.0, 101.0, 6.0), (4.0, 115.0, 6.9), M["precast"], bevel=0.015)


def build_city(M):
    """The distant city on the plain 8 m below: blocks to 1.6 km, a downtown skyline 2.2-3.4 km to the north-west."""
    rnd = random.Random(2026)
    bm = bmesh.new()
    for i in range(420):
        r = rnd.uniform(700, 1900)
        a = math.radians(rnd.uniform(-75, 70))
        x, y = r * math.sin(a), r * math.cos(a) + 120
        w, d, h = rnd.uniform(18, 44), rnd.uniform(18, 44), rnd.uniform(8, 34)
        box_bm(bm, (x - w / 2, y - d / 2, -8.0), (x + w / 2, y + d / 2, -8.0 + h))
    for i in range(34):
        r = rnd.uniform(2200, 3400)
        a = math.radians(rnd.uniform(-52, -8))
        x, y = r * math.sin(a), r * math.cos(a)
        w = rnd.uniform(34, 62)
        h = rnd.choice([rnd.uniform(110, 220), rnd.uniform(180, 320), rnd.uniform(260, 420)])
        box_bm(bm, (x - w / 2, y - w / 2, -8.0), (x + w / 2, y + w / 2, -8.0 + h))
        if rnd.random() < 0.5:  # setback crown
            box_bm(bm, (x - w * 0.32, y - w * 0.32, -8.0 + h), (x + w * 0.32, y + w * 0.32, -8.0 + h * 1.08))
    mesh_obj("city", bm, M["city"], IDX_CITY)
    bm = bmesh.new()
    box_bm(bm, (-6000, PLAZA["y1"], -8.6), (6000, 7000, -8.0))
    box_bm(bm, (-6000, -6000, -8.6), (PLAZA["x0"], PLAZA["y1"], -8.0))
    box_bm(bm, (PLAZA["x1"], -6000, -8.6), (6000, PLAZA["y1"], -8.0))
    mesh_obj("ground_far", bm, M["ground_far"], IDX_GROUND)
    # aviation lights on the tallest crowns are omitted at this distance; windows carry the light


# ---------------------------------------------------------------------------------------------- vegetation
def import_plant(A, pid):
    path = os.path.join(A, "ph", pid, "2k", f"{pid}_2k.gltf")
    before = {o.name for o in bpy.data.objects}
    bpy.ops.import_scene.gltf(filepath=path)
    new = [n for n in (o.name for o in bpy.data.objects) if n not in before]
    for o in bpy.context.selected_objects:
        o.select_set(False)
    meshes = [bpy.data.objects[n] for n in new if bpy.data.objects[n].type == "MESH"]
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    keep = ob.name
    # unparent (glTF nodes may be parented to empties), keeping the world transform, then bake it
    mw = ob.matrix_world.copy()
    ob.parent = None
    ob.matrix_world = mw
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    for n in new:
        if n != keep and n in bpy.data.objects:
            bpy.data.objects.remove(bpy.data.objects[n])
    ob.name = pid
    ob.pass_index = IDX_VEG
    ob.hide_render = True
    ob.hide_viewport = True
    return ob


def place(proto, loc, rot, scale, name):
    o = proto.copy()
    o.name = name
    o.hide_render = False
    o.hide_viewport = False
    o.location = loc
    o.rotation_euler = (0, 0, rot)
    o.scale = (scale, scale, scale)
    o.pass_index = IDX_VEG
    bpy.context.scene.collection.objects.link(o)
    return o


def build_vegetation(A):
    rnd = random.Random(42)
    inst = []
    jac = import_plant(A, "jacaranda_tree")
    isl = import_plant(A, "island_tree_02")
    sh2 = import_plant(A, "shrub_02")
    sh4 = import_plant(A, "shrub_04")
    fern = import_plant(A, "fern_02")
    for i, y in enumerate(range(10, 90, 11)):
        p = jac if i % 3 != 2 else isl
        s = rnd.uniform(0.62, 0.78)
        r = rnd.uniform(0, math.tau)
        place(p, (TREE_ROW_X, y, 0.32), r, s, f"tree_{i}")
        inst.append(dict(id=p.name, pos=[TREE_ROW_X, y, 0.32], rotZ=r, scale=s))
        for k in range(5):
            q = rnd.choice([fern, sh2, sh4])
            dx, dy = rnd.uniform(-1.0, 1.0), rnd.uniform(-1.0, 1.0)
            ss = rnd.uniform(0.6, 1.0)
            rr = rnd.uniform(0, math.tau)
            place(q, (TREE_ROW_X + dx, y + dy, 0.32), rr, ss, f"under_{i}_{k}")
            inst.append(dict(id=q.name, pos=[TREE_ROW_X + dx, y + dy, 0.32], rotZ=rr, scale=ss))
    # a grove beyond the sundial and at the pavilion
    for i, (x, y) in enumerate(((-28, 96), (-31, 84), (-9, 99), (9, 97), (-29, 108))):
        s = rnd.uniform(0.7, 0.9); r = rnd.uniform(0, math.tau)
        place(isl, (x, y, 0.0), r, s, f"grove_{i}")
        inst.append(dict(id=isl.name, pos=[x, y, 0.0], rotZ=r, scale=s))
    return inst


# ---------------------------------------------------------------------------------------------- world, camera, render
def hdri_sun_direction(image):
    w, h = image.size
    import numpy as np
    px = np.empty(w * h * 4, dtype=np.float32)
    image.pixels.foreach_get(px)
    px = px.reshape(h, w, 4)
    lum = px[..., 0] * 0.2126 + px[..., 1] * 0.7152 + px[..., 2] * 0.0722
    j, i = np.unravel_index(np.argmax(lum), lum.shape)
    u, v = (i + 0.5) / w, (j + 0.5) / h
    phi = (u - 0.5) * 2 * math.pi
    theta = (v - 0.5) * math.pi
    d = Vector((-math.cos(phi) * math.cos(theta), math.sin(phi) * math.cos(theta), math.sin(theta)))
    return d


def build_world(A, ambient_white=False):
    w = bpy.data.worlds.new("world")
    bpy.context.scene.world = w
    nt = nodes(w)
    out = N(nt, "ShaderNodeOutputWorld")
    bg = N(nt, "ShaderNodeBackground")
    L(nt, bg.outputs[0], out.inputs[0])
    if ambient_white:
        bg.inputs["Color"].default_value = (0.8, 0.8, 0.8, 1)
        bg.inputs["Strength"].default_value = 1.0
        return None
    im = img(os.path.join(A, "hdri", "industrial_sunset_02_puresky_4k.hdr"))
    d = hdri_sun_direction(im)
    az_h = math.degrees(math.atan2(d.x, d.y)) % 360
    el = math.degrees(math.asin(d.z))
    # rotate the lookup so the HDRI sun sits at SUN_AZIMUTH (compass)
    rot = math.radians(SUN_AZIMUTH - az_h)
    env = N(nt, "ShaderNodeTexEnvironment")
    env.image = im
    tc = N(nt, "ShaderNodeTexCoord")
    mp = N(nt, "ShaderNodeMapping")
    mp.inputs["Rotation"].default_value = (0, 0, rot)
    L(nt, tc.outputs["Generated"], mp.inputs["Vector"])
    L(nt, mp.outputs[0], env.inputs["Vector"])
    L(nt, env.outputs[0], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 0.55
    # verify: the rotated sun direction
    R = Matrix.Rotation(-rot, 3, "Z")
    dw = R @ d
    # a physical sun lamp exactly on the HDRI's sun: crisp, warm, low raking light and long shadows
    sl = bpy.data.lights.new("sun", "SUN")
    sl.energy = 3.2
    sl.angle = math.radians(0.55)
    sl.color = (1.0, 0.62, 0.36)
    so = bpy.data.objects.new("sun", sl)
    bpy.context.scene.collection.objects.link(so)
    az = math.radians(SUN_AZIMUTH); el = math.radians(SUN_LAMP_ELEVATION)
    ds = Vector((math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el)))
    so.rotation_euler = (-ds).to_track_quat("-Z", "Y").to_euler()
    return dict(hdri_sun_azimuth=az_h, sun_elevation=el, world_rotation_deg=math.degrees(rot),
                sun_dir_world=list(dw), sun_azimuth_world=math.degrees(math.atan2(dw.x, dw.y)) % 360)


def camera_object():
    c = CAM
    cam = bpy.data.cameras.new("entrance")
    cam.lens = c["focalLength_mm"]
    cam.sensor_width = c["sensorWidth_mm"]
    cam.sensor_fit = c["sensorFit"]
    cam.shift_y = c["shiftY"]
    cam.clip_start, cam.clip_end = c["clip"]
    ob = bpy.data.objects.new("entrance_camera", cam)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = c["position_blender"]
    ob.rotation_euler = Euler((math.radians(90 + c["pitch_deg"]), math.radians(c["roll_deg"]), math.radians(-c["heading_deg"])), "XYZ")
    bpy.context.scene.camera = ob
    return ob


def derived(cam_ob, res):
    """FOVs and vanishing points of the principal directions, in pixels (origin top-left)."""
    W, H = res
    cam = cam_ob.data
    hfov = 2 * math.atan(cam.sensor_width / 2 / cam.lens)
    vfov = 2 * math.atan(math.tan(hfov / 2) * H / W)
    Minv = cam_ob.matrix_world.inverted()
    def project_dir(d):
        dc = Minv.to_3x3() @ Vector(d)
        if dc.z >= -1e-9:
            return None
        x = (dc.x / -dc.z) / math.tan(hfov / 2)          # -1..1 across the width
        y = (dc.y / -dc.z) / math.tan(hfov / 2) * W / H  # -1..1 across the height, before shift
        y -= 2 * cam.shift_y * W / H
        return [(x + 1) / 2 * W, (1 - y) / 2 * H]
    out = dict(resolution=[W, H], hfov_deg=math.degrees(hfov), vfov_deg=math.degrees(vfov),
               vp_north=project_dir((0, 1, 0)), vp_south=project_dir((0, -1, 0)),
               vp_east=project_dir((1, 0, 0)), vp_west=project_dir((-1, 0, 0)),
               horizon_row=project_dir((math.sin(math.radians(CAM["heading_deg"])), math.cos(math.radians(CAM["heading_deg"])), 0))[1],
               three=dict(position=[CAM["position_blender"][0], CAM["position_blender"][2], -CAM["position_blender"][1]],
                          fov_vertical_deg=math.degrees(vfov), aspect=W / H, rotationY_deg=-CAM["heading_deg"],
                          projection_elements9=2 * cam.shift_y * W / H))
    return out


def render_settings(res, samples, mode):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    cy = sc.cycles
    cy.device = "CPU"
    cy.samples = samples
    cy.use_adaptive_sampling = True
    cy.adaptive_threshold = 0.02
    cy.use_denoising = mode in ("beauty", "clay_lit", "clay_ambient")
    try:
        cy.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        pass
    cy.max_bounces = 8
    cy.diffuse_bounces = 3
    cy.glossy_bounces = 4
    cy.transmission_bounces = 8
    cy.transparent_max_bounces = 32
    cy.caustics_reflective = False
    cy.caustics_refractive = False
    cy.blur_glossy = 1.0
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.resolution_percentage = 100
    sc.render.film_transparent = False
    sc.view_settings.view_transform = "AgX"
    try:
        sc.view_settings.look = "AgX - Medium High Contrast"
    except TypeError:
        pass
    sc.view_settings.exposure = 0.0
    if mode == "data":
        cy.samples = 1
        cy.use_adaptive_sampling = False
        cy.pixel_filter_type = "BOX"
        cy.max_bounces = 0
        cy.transparent_max_bounces = 64
    sc.render.image_settings.file_format = "OPEN_EXR"
    sc.render.image_settings.color_depth = "32"


def clay_materials(lit: bool):
    """Swap every material for a clay study material; plants keep their cut-out alpha."""
    for m in list(bpy.data.materials):
        if not m.use_nodes:
            continue
        nt = m.node_tree
        alpha_src = None
        for n in nt.nodes:
            if n.type == "BSDF_PRINCIPLED" and n.inputs["Alpha"].is_linked:
                alpha_src = n.inputs["Alpha"].links[0].from_socket
        out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
        if out is None:
            continue
        role = m.get("px_role", "")
        clay = N(nt, "ShaderNodeBsdfDiffuse")
        v = 0.72
        if role in ("glass",):
            v = 0.55
        if role in ("water",):
            v = 0.35
        if role in ("city", "ground_far"):
            v = 0.6
        clay.inputs["Color"].default_value = (v, v * 0.985, v * 0.96, 1)
        shader = clay.outputs[0]
        if alpha_src is not None:
            tr = N(nt, "ShaderNodeBsdfTransparent")
            mx = N(nt, "ShaderNodeMixShader")
            L(nt, alpha_src, mx.inputs[0]); L(nt, tr.outputs[0], mx.inputs[1]); L(nt, clay.outputs[0], mx.inputs[2])
            shader = mx.outputs[0]
        L(nt, shader, out.inputs["Surface"])


def data_materials():
    """Swap every material for an emission of a data channel (exact at 1 sample, no bounces); plants keep alpha.
    Returns a function that selects the channel: 'position' (world XYZ), 'normal' (world), 'index' (class id)."""
    sockets = []
    for m in list(bpy.data.materials):
        if not m.use_nodes:
            continue
        nt = m.node_tree
        alpha_src = None
        for n in nt.nodes:
            if n.type == "BSDF_PRINCIPLED" and n.inputs["Alpha"].is_linked:
                alpha_src = n.inputs["Alpha"].links[0].from_socket
        out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
        if out is None:
            continue
        geo = N(nt, "ShaderNodeNewGeometry")
        oi = N(nt, "ShaderNodeObjectInfo")
        idx = N(nt, "ShaderNodeCombineXYZ")
        L(nt, oi.outputs["Object Index"], idx.inputs[0])
        em = N(nt, "ShaderNodeEmission")
        em.inputs["Strength"].default_value = 1.0
        shader = em.outputs[0]
        if alpha_src is not None:
            tr = N(nt, "ShaderNodeBsdfTransparent")
            mx = N(nt, "ShaderNodeMixShader")
            L(nt, alpha_src, mx.inputs[0]); L(nt, tr.outputs[0], mx.inputs[1]); L(nt, em.outputs[0], mx.inputs[2])
            shader = mx.outputs[0]
        L(nt, shader, out.inputs["Surface"])
        sockets.append((nt, em, geo, idx))
    w = bpy.context.scene.world
    for n in w.node_tree.nodes:
        if n.type == "BACKGROUND":
            n.inputs["Strength"].default_value = 0.0
    for o in bpy.context.scene.objects:
        if o.type == "LIGHT":
            o.hide_render = True
    def select(ch):
        for nt, em, geo, idx in sockets:
            src = {"position": geo.outputs["Position"], "normal": geo.outputs["Normal"], "index": idx.outputs[0]}[ch]
            L(nt, src, em.inputs["Color"])
    return select


def export_lines(path, cam_ob):
    """Feature edges of every visible architectural object, in world space, for the drawing generator.
    Creases (dihedral > 25 deg) and open boundaries; vegetation is drawn from its silhouette instead."""
    dg = bpy.context.evaluated_depsgraph_get()
    out = []
    for ob in bpy.context.scene.objects:
        if ob.type != "MESH" or ob.hide_render or ob.pass_index == IDX_VEG:
            continue
        if ob.name.endswith("_lights") or ob.name.startswith("bollard_lamp"):
            continue
        # the ORIGINAL mesh (no bevel modifier): the drawing shows the designed edge, not the 18 mm chamfer facets
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        bm.transform(ob.matrix_world)
        bm.normal_update()
        segs = []
        for e in bm.edges:
            if len(e.link_faces) == 2:
                a = e.link_faces[0].normal.angle(e.link_faces[1].normal, 0.0)
                if a < math.radians(25):
                    continue
            elif len(e.link_faces) != 1:
                continue
            p, q = e.verts[0].co, e.verts[1].co
            if (p - q).length < 0.03:
                continue
            segs.append([round(p.x, 4), round(p.y, 4), round(p.z, 4), round(q.x, 4), round(q.y, 4), round(q.z, 4)])
        bm.free()
        if segs:
            out.append(dict(name=ob.name, cls=ob.pass_index, segs=segs))
    json.dump(dict(objects=out), open(path, "w"))
    return sum(len(o["segs"]) for o in out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--assets", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--mode", default="beauty")
    ap.add_argument("--res", nargs=2, type=int, default=[1280, 720])
    ap.add_argument("--samples", type=int, default=128)
    ap.add_argument("--no-veg", action="store_true")
    ap.add_argument("--device", default="CPU", help="CPU, OPTIX, CUDA, HIP, METAL, ONEAPI")
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    reset()
    M = Mats(a.assets).build()
    build_architecture(M)
    build_glass_buildings(M)
    build_city(M)
    inst = [] if a.no_veg else build_vegetation(a.assets)
    sun = build_world(a.assets, ambient_white=(a.mode == "clay_ambient"))
    cam = camera_object()
    bpy.context.view_layer.update()
    d = derived(cam, tuple(a.res))
    if sun:
        d["sun"] = sun
    json.dump(d, open(os.path.join(a.out, "entrance_camera.derived.json"), "w"), indent=1)
    if a.mode == "derived":
        print(json.dumps(d, indent=1)); return
    if a.mode == "lines":
        n = export_lines(os.path.join(a.out, "lines.json"), cam)
        json.dump(inst, open(os.path.join(a.out, "vegetation_instances.json"), "w"), indent=0)
        print("[lines]", n); return
    if a.mode == "blend":
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(a.out, "master_plaza.blend")); return
    if a.mode == "glb":
        for o in bpy.context.scene.objects:
            o.select_set(o.type == "MESH" and o.pass_index != IDX_VEG and not o.hide_render)
        bpy.ops.export_scene.gltf(filepath=os.path.join(a.out, "master_plaza.glb"), use_selection=True, export_apply=True,
                                  export_yup=True, export_image_format="JPEG", export_jpeg_quality=85)
        json.dump(inst, open(os.path.join(a.out, "vegetation_instances.json"), "w"), indent=0)
        return
    if a.mode in ("clay_lit", "clay_ambient"):
        clay_materials(lit=(a.mode == "clay_lit"))
    render_settings(tuple(a.res), a.samples, a.mode)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from cycles_device import use_device
    use_device(a.device)
    sc = bpy.context.scene
    if a.mode == "data":
        sel = data_materials()
        sc.view_settings.view_transform = "Standard"
        for ch in ("position", "normal", "index"):
            sel(ch)
            sc.render.filepath = os.path.join(a.out, f"data_{ch}.exr")
            bpy.ops.render.render(write_still=True)
            print("[data]", ch)
        return
    sc.render.filepath = os.path.join(a.out, f"{a.mode}.exr")
    import time
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    print(f"[{a.mode}] {a.res} {a.samples}spp {time.time() - t0:.1f}s -> {sc.render.filepath}")


if __name__ == "__main__":
    main()
