"""
Phase 3 material library (Cycles; bpy).

Physically based materials from CC0 scanned textures (ambientCG, 2K JPG: colour, roughness, normal) and procedural
detail at true size: board-formed concrete (board marks, tie holes), travertine cladding with joints, granite
coping, paving, brushed and polished metals, bronze, timber, rock, water, and a family of thin-glass glazings
that differ in tint, reflectance and panel flatness.

Textures are looked up in TEX (a folder with one sub-folder per ambientCG asset id); they are inputs, never
committed. UVs are in metres (arch.MB box projection), so `scale` is the size of one texture tile in metres.
"""
from __future__ import annotations

import glob
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "city2"))
sys.path.insert(0, os.path.join(HERE, "..", "master"))
import master_scene as ms  # noqa: E402

N, L = ms.N, ms.L
TEX = os.environ.get("P3_TEX", "/tmp/p3_tex")
_cache = {}


def _new(name):
    m = bpy.data.materials.new(name)
    nt = ms.nodes(m)
    out = N(nt, "ShaderNodeOutputMaterial")
    return m, nt, out


def mnode(nt, op, a=None, b=None, c=None, clamp=False):
    n = N(nt, "ShaderNodeMath", operation=op, use_clamp=clamp)
    for i, v in enumerate((a, b, c)):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        else:
            L(nt, v, n.inputs[i])
    return n.outputs[0]


def mixrgb(nt, f, a, b, blend="MIX"):
    n = N(nt, "ShaderNodeMix", data_type="RGBA", blend_type=blend)
    for sock, v in ((n.inputs["Factor"], f), (n.inputs[6], a), (n.inputs[7], b)):
        if isinstance(v, (int, float)):
            sock.default_value = v
        elif isinstance(v, tuple):
            sock.default_value = (*v[:3], 1.0) if len(v) >= 3 else v
        else:
            L(nt, v, sock)
    return n.outputs[2]


def _find(tid, kind):
    for root in (os.path.join(TEX, "..", "mat2k"), TEX, os.path.join(TEX, "..", "mat")):
        g = glob.glob(os.path.join(root, tid, f"*_{kind}.jpg"))
        if g:
            return g[0]
    return None


def uvw(nt, scale, rot=0.0):
    """Texture coordinates: UVs (metres) divided by the tile size."""
    uv = N(nt, "ShaderNodeUVMap")
    uv.uv_map = "UVMap"
    mp = N(nt, "ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1 / scale, 1 / scale, 1 / scale)
    mp.inputs["Rotation"].default_value = (0, 0, rot)
    L(nt, uv.outputs[0], mp.inputs["Vector"])
    return mp.outputs[0]


def tex(nt, tid, kind, vec, non_color=False):
    p = _find(tid, kind)
    if p is None:
        return None
    t = N(nt, "ShaderNodeTexImage")
    t.image = ms.img(p, non_color=non_color)
    t.interpolation = "Cubic" if kind == "Color" else "Linear"
    L(nt, vec, t.inputs["Vector"])
    return t


def rnd_attr(nt):
    a = N(nt, "ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name="rnd")
    return a.outputs["Fac"]


def pbr(name, tid, scale=2.0, tint=(1, 1, 1), rough_mul=1.0, rough_add=0.0, normal=1.0, metallic=0.0, coat=0.0,
        vary=0.08, bump=None, rot=0.0, extra=None):
    """A scanned material. `vary` darkens/lightens each face group by its rnd value (panels, boards, stones)."""
    key = name
    if key in _cache:
        return _cache[key]
    m, nt, out = _new(name)
    b = N(nt, "ShaderNodeBsdfPrincipled")
    L(nt, b.outputs[0], out.inputs[0])
    vec = uvw(nt, scale, rot)
    c = tex(nt, tid, "Color", vec)
    col = c.outputs[0] if c else None
    if col is not None:
        col = mixrgb(nt, 1.0, col, tuple(tint), "MULTIPLY")
        if vary:
            r = rnd_attr(nt)
            f = mnode(nt, "MULTIPLY_ADD", r, 2 * vary, 1 - vary)
            col = mixrgb(nt, 1.0, col, None, "MULTIPLY") if False else _scale_col(nt, col, f)
        if extra:
            col = extra(nt, col, b)
        L(nt, col, b.inputs["Base Color"])
    else:
        b.inputs["Base Color"].default_value = (*tint, 1)
    r = tex(nt, tid, "Roughness", vec, True)
    if r:
        L(nt, mnode(nt, "MULTIPLY_ADD", r.outputs[0], rough_mul, rough_add, clamp=True), b.inputs["Roughness"])
    else:
        b.inputs["Roughness"].default_value = 0.5 * rough_mul + rough_add
    nm = tex(nt, tid, "NormalGL", vec, True)
    if nm and normal > 0:
        nn = N(nt, "ShaderNodeNormalMap")
        nn.inputs["Strength"].default_value = normal
        L(nt, nm.outputs[0], nn.inputs["Color"])
        if bump is not None:
            bump_n = bump(nt)
            L(nt, nn.outputs[0], bump_n.inputs["Normal"])
            L(nt, bump_n.outputs[0], b.inputs["Normal"])
        else:
            L(nt, nn.outputs[0], b.inputs["Normal"])
    mt = tex(nt, tid, "Metalness", vec, True)
    if mt and metallic:
        L(nt, mt.outputs[0], b.inputs["Metallic"])
    else:
        b.inputs["Metallic"].default_value = metallic
    b.inputs["Coat Weight"].default_value = coat
    _cache[key] = m
    return m


def _scale_col(nt, col, f):
    vm = N(nt, "ShaderNodeVectorMath", operation="SCALE")
    L(nt, col, vm.inputs[0])
    L(nt, f, vm.inputs["Scale"])
    return vm.outputs[0]


def principled(name, color, metallic=0.0, rough=0.5, coat=0.0, emission=None, strength=0.0, aniso=0.0, spec=0.5):
    if name in _cache:
        return _cache[name]
    m, nt, out = _new(name)
    b = N(nt, "ShaderNodeBsdfPrincipled")
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Metallic"].default_value = metallic
    b.inputs["Roughness"].default_value = rough
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Specular IOR Level"].default_value = spec
    if aniso:
        b.inputs["Anisotropic"].default_value = aniso
    if emission:
        b.inputs["Emission Color"].default_value = (*emission, 1)
        b.inputs["Emission Strength"].default_value = strength
    L(nt, b.outputs[0], out.inputs[0])
    _cache[name] = m
    return m


# ------------------------------------------------------------------------------------------------ procedural detail

def _lines(nt, coord, period, width, soft=0.3):
    f = mnode(nt, "DIVIDE", coord, period)
    fr = mnode(nt, "FRACT", f)
    d = mnode(nt, "MINIMUM", mnode(nt, "MULTIPLY", fr, period), mnode(nt, "MULTIPLY", mnode(nt, "SUBTRACT", 1.0, fr), period))
    sm = N(nt, "ShaderNodeMapRange", interpolation_type="SMOOTHSTEP")
    sm.inputs["From Min"].default_value = width / 2 * (1 + soft)
    sm.inputs["From Max"].default_value = width / 2 * (1 - soft)
    L(nt, d, sm.inputs["Value"])
    return sm.outputs[0]


def _uv_xy(nt):
    uv = N(nt, "ShaderNodeUVMap")
    uv.uv_map = "UVMap"
    sp = N(nt, "ShaderNodeSeparateXYZ")
    L(nt, uv.outputs[0], sp.inputs[0])
    return sp.outputs[0], sp.outputs[1]


def board_formed(name="concrete_board", tint=(1.0, 0.98, 0.95), board=0.14, tie=(0.6, 0.9)):
    """Board-formed concrete: Concrete034 scan + horizontal board marks (each board its own tone and grain
    direction), the small steps between boards, and tie holes on a grid."""
    def extra(nt, col, b):
        u, v = _uv_xy(nt)
        # per-board index and tone
        idx = mnode(nt, "FLOOR", mnode(nt, "DIVIDE", v, board))
        wn = N(nt, "ShaderNodeTexWhiteNoise", noise_dimensions="1D")
        L(nt, idx, wn.inputs["W"])
        tone = mnode(nt, "MULTIPLY_ADD", wn.outputs["Value"], 0.16, 0.92)
        col = _scale_col(nt, col, tone)
        # wood grain imprint: stretched noise along u, shifted per board
        cm = N(nt, "ShaderNodeCombineXYZ")
        L(nt, mnode(nt, "MULTIPLY", u, 0.6), cm.inputs[0])
        L(nt, mnode(nt, "ADD", mnode(nt, "MULTIPLY", v, 28.0), mnode(nt, "MULTIPLY", wn.outputs["Value"], 50.0)), cm.inputs[1])
        nz = N(nt, "ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = 3.0
        nz.inputs["Detail"].default_value = 6.0
        L(nt, cm.outputs[0], nz.inputs["Vector"])
        grain = mnode(nt, "MULTIPLY_ADD", nz.outputs["Fac"], 0.14, 0.93)
        col = _scale_col(nt, col, grain)
        seam = _lines(nt, v, board, 0.012)
        tiex = _lines(nt, u, tie[0], 0.035, 0.1)
        tiey = _lines(nt, v, tie[1], 0.035, 0.1)
        hole = mnode(nt, "MULTIPLY", tiex, tiey)
        dark = mnode(nt, "MAXIMUM", mnode(nt, "MULTIPLY", seam, 0.35), mnode(nt, "MULTIPLY", hole, 0.7))
        col = _scale_col(nt, col, mnode(nt, "SUBTRACT", 1.0, dark))
        h = mnode(nt, "ADD", mnode(nt, "MULTIPLY", grain, 0.6), mnode(nt, "MULTIPLY", mnode(nt, "ADD", seam, hole), -1.0))
        bp = N(nt, "ShaderNodeBump")
        bp.inputs["Strength"].default_value = 0.35
        bp.inputs["Distance"].default_value = 0.004
        L(nt, h, bp.inputs["Height"])
        nt["_bump"] = 1
        b["_bump_node"] = bp.name
        return col
    m = pbr(name, "Concrete034", scale=2.4, tint=tint, rough_mul=1.0, rough_add=0.05, normal=0.6, vary=0.03, extra=extra)
    # route the board bump after the normal map
    nt = m.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    bp = nt.nodes.get(bsdf.get("_bump_node", ""))
    nmap = next((n for n in nt.nodes if n.type == "NORMAL_MAP"), None)
    if bp and nmap:
        L(nt, nmap.outputs[0], bp.inputs["Normal"])
        L(nt, bp.outputs[0], bsdf.inputs["Normal"])
    return m


def clad(name, tid, joint_u=1.2, joint_v=0.6, scale=1.2, tint=(1, 1, 1), joint_col=0.55, rough_add=0.0, coat=0.0,
         normal=0.5):
    """Stone or metal cladding in panels: the scan per panel (rnd tone) with recessed joints."""
    def extra(nt, col, b):
        u, v = _uv_xy(nt)
        ju = _lines(nt, u, joint_u, 0.008)
        jv = _lines(nt, v, joint_v, 0.008)
        j = mnode(nt, "MAXIMUM", ju, jv)
        # per-panel tone: noise on the panel index
        cu = mnode(nt, "FLOOR", mnode(nt, "DIVIDE", u, joint_u))
        cv = mnode(nt, "FLOOR", mnode(nt, "DIVIDE", v, joint_v))
        cm = N(nt, "ShaderNodeCombineXYZ")
        L(nt, cu, cm.inputs[0])
        L(nt, cv, cm.inputs[1])
        wn = N(nt, "ShaderNodeTexWhiteNoise", noise_dimensions="3D")
        L(nt, cm.outputs[0], wn.inputs["Vector"])
        col = _scale_col(nt, col, mnode(nt, "MULTIPLY_ADD", wn.outputs["Value"], 0.12, 0.94))
        col = _scale_col(nt, col, mnode(nt, "MULTIPLY_ADD", j, joint_col - 1.0, 1.0))
        bp = N(nt, "ShaderNodeBump")
        bp.inputs["Strength"].default_value = 0.6
        bp.inputs["Distance"].default_value = 0.006
        bp.invert = True
        L(nt, j, bp.inputs["Height"])
        b["_bump_node"] = bp.name
        return col
    m = pbr(name, tid, scale=scale, tint=tint, rough_add=rough_add, coat=coat, normal=normal, vary=0.0, extra=extra)
    nt = m.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    bp = nt.nodes.get(bsdf.get("_bump_node", ""))
    nmap = next((n for n in nt.nodes if n.type == "NORMAL_MAP"), None)
    if bp:
        if nmap:
            L(nt, nmap.outputs[0], bp.inputs["Normal"])
        L(nt, bp.outputs[0], bsdf.inputs["Normal"])
    return m


def glass(name, tint=(0.9, 0.95, 0.94), f0=0.04, flat=0.006, panel=(1.5, 4.0), rough=0.0, frit=0.0, mirror_tint=None,
          body=0.0):
    """Thin architectural glass: transparent (tinted, so interiors read) + specular reflection by Fresnel with a
    coating's base reflectance f0; each panel tilts very slightly (flat = radians) so reflections break at the
    joints as real glazing does. `frit` adds a ceramic dot frit (fraction of coverage). `body` mixes in a little
    diffuse colour for heavily tinted or coated glass."""
    if name in _cache:
        return _cache[name]
    m, nt, out = _new(name)
    # per-panel normal perturbation
    geo = N(nt, "ShaderNodeNewGeometry")
    tc = N(nt, "ShaderNodeTexCoord")
    sc = N(nt, "ShaderNodeVectorMath", operation="DIVIDE")
    L(nt, tc.outputs["Object"], sc.inputs[0])
    sc.inputs[1].default_value = (panel[0], panel[0], panel[1])
    fl = N(nt, "ShaderNodeVectorMath", operation="FLOOR")
    L(nt, sc.outputs[0], fl.inputs[0])
    wn = N(nt, "ShaderNodeTexWhiteNoise", noise_dimensions="3D")
    L(nt, fl.outputs[0], wn.inputs["Vector"])
    cen = N(nt, "ShaderNodeVectorMath", operation="SUBTRACT")
    L(nt, wn.outputs["Color"], cen.inputs[0])
    cen.inputs[1].default_value = (0.5, 0.5, 0.5)
    sca = N(nt, "ShaderNodeVectorMath", operation="SCALE")
    L(nt, cen.outputs[0], sca.inputs[0])
    sca.inputs["Scale"].default_value = 2 * flat
    add = N(nt, "ShaderNodeVectorMath", operation="ADD")
    L(nt, geo.outputs["Normal"], add.inputs[0])
    L(nt, sca.outputs[0], add.inputs[1])
    nrm = N(nt, "ShaderNodeVectorMath", operation="NORMALIZE")
    L(nt, add.outputs[0], nrm.inputs[0])
    lw = N(nt, "ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.5
    L(nt, nrm.outputs[0], lw.inputs["Normal"])
    # Schlick: f = f0 + (1 - f0) * (1 - cos)^5 ; LayerWeight.Fresnel at blend 0.5 ~ dielectric 1.5; use Facing^5
    fac = lw.outputs["Facing"]
    f5 = mnode(nt, "POWER", fac, 5.0)
    fr = mnode(nt, "MULTIPLY_ADD", f5, 1 - f0, f0, clamp=True)
    tr = N(nt, "ShaderNodeBsdfTransparent")
    tr.inputs["Color"].default_value = (*tint, 1)
    gl = N(nt, "ShaderNodeBsdfGlossy")
    gl.inputs["Roughness"].default_value = rough
    gl.inputs["Color"].default_value = (*(mirror_tint or (1, 1, 1)), 1)
    L(nt, nrm.outputs[0], gl.inputs["Normal"])
    mx = N(nt, "ShaderNodeMixShader")
    L(nt, fr, mx.inputs["Fac"])
    L(nt, tr.outputs[0], mx.inputs[1])
    L(nt, gl.outputs[0], mx.inputs[2])
    shader = mx.outputs[0]
    if body > 0:
        df = N(nt, "ShaderNodeBsdfDiffuse")
        df.inputs["Color"].default_value = (*tint, 1)
        mb = N(nt, "ShaderNodeMixShader")
        mb.inputs["Fac"].default_value = body
        L(nt, shader, mb.inputs[1])
        L(nt, df.outputs[0], mb.inputs[2])
        shader = mb.outputs[0]
    if frit > 0:
        # dot frit: 3 mm dots on a 6 mm grid would alias; render it as a 40 mm dot pattern (visible at close range)
        u, v = _uv_xy(nt)
        du = mnode(nt, "SUBTRACT", mnode(nt, "FRACT", mnode(nt, "DIVIDE", u, 0.04)), 0.5)
        dv = mnode(nt, "SUBTRACT", mnode(nt, "FRACT", mnode(nt, "DIVIDE", v, 0.04)), 0.5)
        r = mnode(nt, "SQRT", mnode(nt, "ADD", mnode(nt, "MULTIPLY", du, du), mnode(nt, "MULTIPLY", dv, dv)))
        dot = mnode(nt, "LESS_THAN", r, (frit / 3.14159) ** 0.5)
        dw = N(nt, "ShaderNodeBsdfDiffuse")
        dw.inputs["Color"].default_value = (0.72, 0.72, 0.7, 1)
        mf = N(nt, "ShaderNodeMixShader")
        L(nt, dot, mf.inputs["Fac"])
        L(nt, shader, mf.inputs[1])
        L(nt, dw.outputs[0], mf.inputs[2])
        shader = mf.outputs[0]
    L(nt, shader, out.inputs["Surface"])
    m.blend_method = "BLEND" if hasattr(m, "blend_method") else None
    _cache[name] = m
    return m


def water(name="water_pool", depth_col=(0.010, 0.014, 0.016), ripple=0.0015, scale=0.6, strength=0.12, ior=1.33):
    """A still reflecting pool: a dark basin under a specular surface. Reflectance follows Fresnel for water (the
    pool is a near-mirror at grazing angles, dark when seen from above); faint wind ripples."""
    if name in _cache:
        return _cache[name]
    m, nt, out = _new(name)
    tc = N(nt, "ShaderNodeTexCoord")
    nz = N(nt, "ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = scale
    nz.inputs["Detail"].default_value = 8.0
    nz.inputs["Roughness"].default_value = 0.55
    mp = N(nt, "ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.0, 3.0, 1.0)
    L(nt, tc.outputs["Object"], mp.inputs["Vector"])
    L(nt, mp.outputs[0], nz.inputs["Vector"])
    bp = N(nt, "ShaderNodeBump")
    bp.inputs["Strength"].default_value = strength
    bp.inputs["Distance"].default_value = ripple
    L(nt, nz.outputs["Fac"], bp.inputs["Height"])
    fr = N(nt, "ShaderNodeFresnel")
    fr.inputs["IOR"].default_value = ior
    L(nt, bp.outputs[0], fr.inputs["Normal"])
    gl = N(nt, "ShaderNodeBsdfGlossy")
    gl.inputs["Roughness"].default_value = 0.0
    L(nt, bp.outputs[0], gl.inputs["Normal"])
    df = N(nt, "ShaderNodeBsdfDiffuse")
    df.inputs["Color"].default_value = (*depth_col, 1)
    mx = N(nt, "ShaderNodeMixShader")
    L(nt, fr.outputs[0], mx.inputs["Fac"])
    L(nt, df.outputs[0], mx.inputs[1])
    L(nt, gl.outputs[0], mx.inputs[2])
    L(nt, mx.outputs[0], out.inputs[0])
    _cache[name] = m
    return m


def interior_ceiling(name="int_ceiling", warm=(1.0, 0.78, 0.52), cool=(0.85, 0.92, 1.0), on=0.55, strength=3.0):
    """Office/residential ceilings seen through glazing: lit or dark per floor (rnd), warm or cool, with light
    panels in a grid."""
    if name in _cache:
        return _cache[name]
    m, nt, out = _new(name)
    r = rnd_attr(nt)
    lit = mnode(nt, "LESS_THAN", r, on)
    tone = mnode(nt, "FRACT", mnode(nt, "MULTIPLY", r, 7.31))
    col = mixrgb(nt, tone, warm, cool)
    u, v = _uv_xy(nt)
    pu = _lines(nt, u, 1.5, 0.6, 0.1)
    pv = _lines(nt, v, 3.0, 0.3, 0.1)
    panel = mnode(nt, "MULTIPLY", pu, pv)
    em = N(nt, "ShaderNodeEmission")
    L(nt, col, em.inputs["Color"])
    L(nt, mnode(nt, "MULTIPLY", mnode(nt, "MULTIPLY_ADD", panel, 0.85, 0.15), mnode(nt, "MULTIPLY", lit, strength)),
      em.inputs["Strength"])
    df = N(nt, "ShaderNodeBsdfDiffuse")
    df.inputs["Color"].default_value = (0.6, 0.6, 0.58, 1)
    ad = N(nt, "ShaderNodeAddShader")
    L(nt, df.outputs[0], ad.inputs[0])
    L(nt, em.outputs[0], ad.inputs[1])
    L(nt, ad.outputs[0], out.inputs[0])
    _cache[name] = m
    return m


def blind(name="int_blind"):
    if name in _cache:
        return _cache[name]
    m, nt, out = _new(name)
    r = rnd_attr(nt)
    col = mixrgb(nt, r, (0.55, 0.53, 0.5), (0.78, 0.76, 0.72))
    b = N(nt, "ShaderNodeBsdfDiffuse")
    L(nt, col, b.inputs["Color"])
    tr = N(nt, "ShaderNodeBsdfTranslucent")
    L(nt, col, tr.inputs["Color"])
    mx = N(nt, "ShaderNodeMixShader")
    mx.inputs["Fac"].default_value = 0.35
    L(nt, b.outputs[0], mx.inputs[1])
    L(nt, tr.outputs[0], mx.inputs[2])
    L(nt, mx.outputs[0], out.inputs[0])
    _cache[name] = m
    return m


def strata(name, tid, course=3.2, scale=2.2, tint=(1, 1, 1)):
    """Stone laid in geological courses: each course its own tone, a fine dark bed joint between courses."""
    def extra(nt, col, b):
        tc = N(nt, "ShaderNodeTexCoord")
        sp = N(nt, "ShaderNodeSeparateXYZ")
        L(nt, tc.outputs["Object"], sp.inputs[0])
        zc = mnode(nt, "FLOOR", mnode(nt, "DIVIDE", sp.outputs[2], course))
        wn = N(nt, "ShaderNodeTexWhiteNoise", noise_dimensions="1D")
        L(nt, zc, wn.inputs["W"])
        col = _scale_col(nt, col, mnode(nt, "MULTIPLY_ADD", wn.outputs["Value"], 0.22, 0.86))
        warm = mixrgb(nt, mnode(nt, "FRACT", mnode(nt, "MULTIPLY", wn.outputs["Value"], 5.3)), (1.0, 1.0, 1.0), (1.04, 0.97, 0.9))
        col = mixrgb(nt, 1.0, col, warm, "MULTIPLY")
        bed = _lines(nt, sp.outputs[2], course, 0.03, 0.2)
        col = _scale_col(nt, col, mnode(nt, "MULTIPLY_ADD", bed, -0.35, 1.0))
        return col
    return pbr(name, tid, scale=scale, tint=tint, normal=0.7, vary=0.0, extra=extra)


def library(tex_root):
    """All Phase 3 materials, by role."""
    global TEX
    TEX = tex_root
    M = {}
    M["concrete_board"] = board_formed()
    M["concrete_smooth"] = pbr("concrete_smooth", "Concrete034", 3.0, tint=(0.98, 0.97, 0.95), rough_add=0.05, normal=0.4)
    M["concrete_dark"] = pbr("concrete_dark", "Concrete031", 3.0, tint=(0.95, 0.95, 0.95), normal=0.5)
    M["travertine"] = clad("travertine_clad", "Travertine009", 1.8, 0.9, scale=1.8, tint=(1.0, 0.97, 0.92), normal=0.4,
                           rough_add=0.15)
    M["travertine_pave"] = clad("travertine_pave", "Travertine001", 1.2, 0.6, scale=1.2, tint=(1.05, 1.0, 0.93),
                                joint_col=0.6, normal=0.6, rough_add=0.55)
    M["limestone"] = clad("limestone_clad", "Plaster001", 1.5, 0.75, scale=2.5, tint=(0.93, 0.9, 0.84), normal=0.6)
    M["paving"] = pbr("paving_stone", "PavingStones128", 2.4, tint=(0.95, 0.93, 0.9), normal=0.8, vary=0.0)
    M["limestone_tiles"] = pbr("limestone_tiles", "Tiles139", 4.8, tint=(0.95, 0.92, 0.88), normal=0.9, vary=0.0, rough_add=0.25)
    M["granite"] = pbr("granite_dark", "Granite005A", 1.2, tint=(0.45, 0.45, 0.47), rough_mul=0.6, normal=0.4, coat=0.1)
    M["asphalt"] = pbr("asphalt", "Asphalt031", 4.0, tint=(0.55, 0.55, 0.56), normal=0.7, vary=0.0)
    M["rock"] = pbr("rock_strata", "Rock051", 6.0, tint=(0.85, 0.8, 0.74), normal=1.0, vary=0.08)
    M["rock_dark"] = pbr("rock_dark", "Rock058", 5.0, normal=1.0, vary=0.06)
    M["wood"] = pbr("wood_warm", "Wood066", 1.6, tint=(1.0, 0.92, 0.85), normal=0.5, coat=0.15, vary=0.1)
    M["wood_floor"] = pbr("wood_floor", "WoodFloor051", 2.0, tint=(0.82, 0.8, 0.78), normal=0.4, coat=0.15, vary=0.0, rough_add=0.15)
    M["alu_brushed"] = pbr("aluminium_brushed", "Metal009", 1.0, tint=(0.95, 0.95, 0.96), metallic=1.0, rough_mul=0.6,
                           normal=0.3, vary=0.04)
    M["stainless"] = pbr("stainless", "Metal049A", 1.0, metallic=1.0, rough_mul=0.4, normal=0.2, vary=0.02)
    M["bronze"] = principled("bronze_dark", (0.30, 0.19, 0.11), metallic=1.0, rough=0.38)
    M["bronze_light"] = principled("bronze_light", (0.62, 0.43, 0.26), metallic=1.0, rough=0.3)
    M["dark_metal"] = principled("dark_metal", (0.05, 0.05, 0.055), metallic=1.0, rough=0.42)
    M["white_metal"] = principled("white_metal", (0.82, 0.82, 0.8), metallic=0.0, rough=0.32, coat=0.3)
    M["champagne"] = principled("champagne_metal", (0.74, 0.65, 0.52), metallic=1.0, rough=0.28)
    M["placeholder"] = principled("placeholder_massing", (0.52, 0.52, 0.51), rough=0.85)
    M["soil"] = pbr("planting_soil", "Rock058", 2.0, tint=(0.35, 0.3, 0.25), normal=0.6, vary=0.0, rough_add=0.3)
    # glazing family
    M["glass_clear"] = glass("glass_low_iron", tint=(0.86, 0.93, 0.92), f0=0.05, flat=0.004)
    M["glass_blue"] = glass("glass_blue_grey", tint=(0.42, 0.52, 0.56), f0=0.14, flat=0.006, mirror_tint=(0.85, 0.9, 0.95))
    M["glass_silver"] = glass("glass_silver", tint=(0.32, 0.34, 0.35), f0=0.30, flat=0.008, mirror_tint=(0.95, 0.95, 0.96))
    M["glass_bronze"] = glass("glass_bronze", tint=(0.48, 0.38, 0.29), f0=0.12, flat=0.006, mirror_tint=(1.0, 0.9, 0.78))
    M["glass_green"] = glass("glass_green", tint=(0.55, 0.68, 0.63), f0=0.09, flat=0.005, mirror_tint=(0.88, 0.98, 0.94))
    M["glass_frit"] = glass("glass_frit", tint=(0.7, 0.76, 0.76), f0=0.08, flat=0.005, frit=0.35)
    M["glass_atrium"] = glass("glass_atrium", tint=(0.94, 0.97, 0.96), f0=0.04, flat=0.0015, panel=(3.0, 3.0))
    M["water"] = water()
    M["strata"] = strata("strata_travertine", "Travertine009", tint=(1.0, 0.96, 0.9))
    M["white_panel"] = clad("white_panel", "Plaster001", 3.0, 1.5, scale=3.0, tint=(1.04, 1.03, 1.0), joint_col=0.75, normal=0.3)
    M["white_shell"] = pbr("white_shell", "Concrete034", 4.0, tint=(1.12, 1.1, 1.06), normal=0.25, rough_add=0.05, vary=0.0)
    M["dg"] = pbr("decomposed_granite", "Asphalt031", 1.5, tint=(1.25, 1.12, 0.95), normal=0.8, vary=0.0, rough_add=0.2)
    M["int_floor"] = principled("int_floor", (0.33, 0.31, 0.28), rough=0.5)
    M["int_dark"] = principled("int_dark", (0.03, 0.03, 0.03), rough=0.6)
    M["int_core"] = principled("int_core", (0.42, 0.4, 0.37), rough=0.7)
    M["int_ceiling"] = interior_ceiling()
    M["int_ceiling_res"] = interior_ceiling("int_ceiling_res", warm=(1.0, 0.7, 0.45), cool=(1.0, 0.85, 0.65), on=0.45,
                                            strength=2.0)
    M["int_blind"] = blind()
    M["lamp_warm"] = principled("lamp_warm", (1, 1, 1), emission=(1.0, 0.72, 0.45), strength=8.0)
    M["lamp_soft"] = principled("lamp_soft", (1, 1, 1), emission=(1.0, 0.8, 0.6), strength=2.5)
    M["lum_ceiling"] = principled("luminous_ceiling", (0.9, 0.9, 0.88), emission=(1.0, 0.9, 0.78), strength=0.55)
    return M
