"""
Phase 2 materials (bpy). Physically based; procedural detail is driven by metre-based UVs (u along the facade,
v = height) so mullions, floor lines and panel joints keep their true size on every building.
"""
from __future__ import annotations

import os
import sys

import bpy

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "master"))
import master_scene as ms  # noqa: E402

N, L = ms.N, ms.L


def _new(name):
    m = bpy.data.materials.new(name)
    nt = ms.nodes(m)
    out = N(nt, "ShaderNodeOutputMaterial")
    return m, nt, out


def math_node(nt, op, a=None, b=None, clamp=False):
    n = N(nt, "ShaderNodeMath", operation=op, use_clamp=clamp)
    for i, v in enumerate((a, b)):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        else:
            L(nt, v, n.inputs[i])
    return n.outputs[0]


def line_mask(nt, coord, period, width, soft=0.15):
    """1 on thin lines every `period` metres (width in metres), 0 elsewhere."""
    f = math_node(nt, "DIVIDE", coord, period)
    fr = math_node(nt, "FRACT", f)
    # distance to nearest line in metres
    d1 = math_node(nt, "MULTIPLY", fr, period)
    d2 = math_node(nt, "MULTIPLY", math_node(nt, "SUBTRACT", 1.0, fr), period)
    d = math_node(nt, "MINIMUM", d1, d2)
    sm = N(nt, "ShaderNodeMapRange", interpolation_type="SMOOTHSTEP")
    sm.inputs["From Min"].default_value = width / 2 * (1 + soft)
    sm.inputs["From Max"].default_value = width / 2 * (1 - soft)
    L(nt, d, sm.inputs["Value"])
    return sm.outputs[0]


def uv_split(nt):
    uv = N(nt, "ShaderNodeUVMap")
    uv.uv_map = "UVMap"
    sep = N(nt, "ShaderNodeSeparateXYZ")
    L(nt, uv.outputs[0], sep.inputs[0])
    return sep.outputs[0], sep.outputs[1]


def curtain_wall(name, glass=(0.05, 0.07, 0.085), mullion=(0.55, 0.56, 0.57), spandrel=(0.06, 0.065, 0.07),
                 module=1.5, floor=4.0, spandrel_frac=0.22, lit=0.14, warmth=(1.0, 0.78, 0.55), refl=0.9,
                 rough=0.025, metal_mullion=True, fin_depth=0.0):
    """Reflective glazing over a fake interior (lit or dark rooms by bay and floor), mullions and spandrels."""
    m, nt, out = _new(name)
    u, v = uv_split(nt)
    mull = line_mask(nt, u, module, 0.07)
    tran = line_mask(nt, v, floor, 0.09)
    spd_v = math_node(nt, "FRACT", math_node(nt, "DIVIDE", v, floor))
    spd = N(nt, "ShaderNodeMapRange", interpolation_type="STEPPED")
    spd.inputs["From Min"].default_value = 0.0
    spd.inputs["From Max"].default_value = 1.0
    sp = math_node(nt, "LESS_THAN", spd_v, spandrel_frac)
    frame_mask = math_node(nt, "MAXIMUM", mull, tran)
    # room cells: per floor and per 3 bays, randomised by object
    cell = N(nt, "ShaderNodeCombineXYZ")
    L(nt, math_node(nt, "FLOOR", math_node(nt, "DIVIDE", u, module * 3)), cell.inputs[0])
    L(nt, math_node(nt, "FLOOR", math_node(nt, "DIVIDE", v, floor)), cell.inputs[1])
    oi = N(nt, "ShaderNodeObjectInfo")
    L(nt, math_node(nt, "MULTIPLY", oi.outputs["Random"], 97.0), cell.inputs[2])
    wn = N(nt, "ShaderNodeTexWhiteNoise", noise_dimensions="3D")
    L(nt, cell.outputs[0], wn.inputs["Vector"])
    on = math_node(nt, "LESS_THAN", wn.outputs["Value"], lit)
    # interior: lit rooms warm with a gradient toward the ceiling; dark rooms deep grey
    vf = math_node(nt, "FRACT", math_node(nt, "DIVIDE", v, floor))
    ceil = math_node(nt, "POWER", vf, 2.5)
    inten = math_node(nt, "MULTIPLY", math_node(nt, "ADD", 0.25, math_node(nt, "MULTIPLY", ceil, 1.4)),
                      math_node(nt, "ADD", 0.5, wn.outputs["Value"]))
    em = N(nt, "ShaderNodeEmission")
    em.inputs["Color"].default_value = (*warmth, 1)
    L(nt, math_node(nt, "MULTIPLY", math_node(nt, "MULTIPLY", on, inten), 1.5), em.inputs["Strength"])
    dark = N(nt, "ShaderNodeBsdfDiffuse")
    dark.inputs["Color"].default_value = (*[c * 0.5 for c in glass], 1)
    interior = N(nt, "ShaderNodeAddShader")
    L(nt, dark.outputs[0], interior.inputs[0]); L(nt, em.outputs[0], interior.inputs[1])
    # reflective coated glass: Fresnel-weighted mirror over the interior
    gl = N(nt, "ShaderNodeBsdfGlossy")
    # coated architectural glass: a neutral mirror, faintly tinted, ~30 % reflective head-on, total at grazing
    mx = max(glass)
    tint = [0.82 * (0.8 + 0.2 * c / mx) for c in glass]
    gl.inputs["Color"].default_value = (*tint, 1)
    gl.inputs["Roughness"].default_value = rough
    lw = N(nt, "ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.5
    f0 = 0.18 + 0.14 * refl
    fac = math_node(nt, "ADD", f0, math_node(nt, "MULTIPLY", lw.outputs["Fresnel"], 1.0 - f0), clamp=True)
    glass_mix = N(nt, "ShaderNodeMixShader")
    L(nt, fac, glass_mix.inputs[0]); L(nt, interior.outputs[0], glass_mix.inputs[1]); L(nt, gl.outputs[0], glass_mix.inputs[2])
    # spandrel and frame
    spb = ms.N(nt, "ShaderNodeBsdfPrincipled")
    spb.inputs["Base Color"].default_value = (*spandrel, 1)
    spb.inputs["Roughness"].default_value = 0.12
    fr = ms.N(nt, "ShaderNodeBsdfPrincipled")
    fr.inputs["Base Color"].default_value = (*mullion, 1)
    fr.inputs["Metallic"].default_value = 1.0 if metal_mullion else 0.0
    fr.inputs["Roughness"].default_value = 0.32
    mix1 = N(nt, "ShaderNodeMixShader")
    L(nt, sp, mix1.inputs[0]); L(nt, glass_mix.outputs[0], mix1.inputs[1]); L(nt, spb.outputs[0], mix1.inputs[2])
    mix2 = N(nt, "ShaderNodeMixShader")
    L(nt, frame_mask, mix2.inputs[0]); L(nt, mix1.outputs[0], mix2.inputs[1]); L(nt, fr.outputs[0], mix2.inputs[2])
    # relief: mullions stand proud of the glass
    bump = N(nt, "ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.6
    bump.inputs["Distance"].default_value = 0.05
    L(nt, frame_mask, bump.inputs["Height"])
    for s in (spb, fr):
        L(nt, bump.outputs[0], s.inputs["Normal"])
    L(nt, bump.outputs[0], gl.inputs["Normal"])
    L(nt, mix2.outputs[0], out.inputs[0])
    return m


def shell(name, color=(0.80, 0.79, 0.76), rough=0.3, coat=0.25, joint_u=3.0, joint_v=1.5, metallic=0.0):
    """White GFRC / composite cladding of the sculptural shells and ribbons, with fine panel joints."""
    m, nt, out = _new(name)
    bs = N(nt, "ShaderNodeBsdfPrincipled")
    bs.inputs["Base Color"].default_value = (*color, 1)
    bs.inputs["Roughness"].default_value = rough
    bs.inputs["Metallic"].default_value = metallic
    bs.inputs["Coat Weight"].default_value = coat
    bs.inputs["Coat Roughness"].default_value = 0.2
    u, v = uv_split(nt)
    j = math_node(nt, "MAXIMUM", line_mask(nt, u, joint_u, 0.012), line_mask(nt, v, joint_v, 0.012))
    bump = N(nt, "ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.35
    bump.inputs["Distance"].default_value = 0.01
    bump.invert = True
    L(nt, j, bump.inputs["Height"])
    L(nt, bump.outputs[0], bs.inputs["Normal"])
    # very subtle large-scale tone so long shells do not look like plastic
    geo = N(nt, "ShaderNodeNewGeometry")
    nz = N(nt, "ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 0.04
    L(nt, geo.outputs["Position"], nz.inputs["Vector"])
    mr = N(nt, "ShaderNodeMapRange")
    mr.inputs["To Min"].default_value = 0.94
    mr.inputs["To Max"].default_value = 1.03
    L(nt, nz.outputs["Fac"], mr.inputs["Value"])
    mul = N(nt, "ShaderNodeVectorMath", operation="SCALE")
    mul.inputs[0].default_value = color
    L(nt, mr.outputs[0], mul.inputs["Scale"])
    L(nt, mul.outputs[0], bs.inputs["Base Color"])
    L(nt, bs.outputs[0], out.inputs[0])
    return m


def principled(name, color, metallic=0.0, rough=0.5, coat=0.0, emission=None, strength=0.0, alpha=1.0):
    m, nt, out = _new(name)
    bs = N(nt, "ShaderNodeBsdfPrincipled")
    bs.inputs["Base Color"].default_value = (*color, 1)
    bs.inputs["Metallic"].default_value = metallic
    bs.inputs["Roughness"].default_value = rough
    bs.inputs["Coat Weight"].default_value = coat
    if emission:
        bs.inputs["Emission Color"].default_value = (*emission, 1)
        bs.inputs["Emission Strength"].default_value = strength
    bs.inputs["Alpha"].default_value = alpha
    L(nt, bs.outputs[0], out.inputs[0])
    return m


def clear_glass(name="clear_glass", tint=(0.92, 0.96, 0.95), rough=0.0):
    """Real transmissive glass for the museum atrium and residences (sun and interiors seen through it)."""
    m, nt, out = _new(name)
    gb = N(nt, "ShaderNodeBsdfPrincipled")
    gb.inputs["Base Color"].default_value = (*tint, 1)
    gb.inputs["Transmission Weight"].default_value = 1.0
    gb.inputs["Roughness"].default_value = rough
    gb.inputs["IOR"].default_value = 1.45
    # thin-sheet glass: light paths use a transparent shadow so interiors are not black
    lp = N(nt, "ShaderNodeLightPath")
    tr = N(nt, "ShaderNodeBsdfTransparent")
    tr.inputs["Color"].default_value = (*tint, 1)
    mix = N(nt, "ShaderNodeMixShader")
    L(nt, lp.outputs["Is Shadow Ray"], mix.inputs[0])
    L(nt, gb.outputs[0], mix.inputs[1]); L(nt, tr.outputs[0], mix.inputs[2])
    L(nt, mix.outputs[0], out.inputs[0])
    return m


def emitter(name, color, strength):
    m, nt, out = _new(name)
    e = N(nt, "ShaderNodeEmission")
    e.inputs["Color"].default_value = (*color, 1)
    e.inputs["Strength"].default_value = strength
    L(nt, e.outputs[0], out.inputs[0])
    return m


def image_mat(name, path, rough=0.6, emission=0.0):
    """A painting or print: image on a matte canvas, optionally self-lit (gallery lighting stand-in)."""
    m, nt, out = _new(name)
    bs = N(nt, "ShaderNodeBsdfPrincipled")
    t = N(nt, "ShaderNodeTexImage")
    t.image = ms.img(path)
    L(nt, t.outputs["Color"], bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = rough
    if emission:
        L(nt, t.outputs["Color"], bs.inputs["Emission Color"])
        bs.inputs["Emission Strength"].default_value = emission
    L(nt, bs.outputs[0], out.inputs[0])
    return m


def terrain(A, name="terrain", sea=-6.0, cover=None):
    """Slope/height/noise blended rock, dry chaparral ground, grass and sand (box-projected image textures).

    Inputs: geometry normal (slope), world z (height above the sea), and the vertex attribute 'strata'
    is not needed: geological layering comes from the rock textures stretched along z on steep faces."""
    m, nt, out = _new(name)
    bs = N(nt, "ShaderNodeBsdfPrincipled")
    L(nt, bs.outputs[0], out.inputs[0])
    geo = N(nt, "ShaderNodeNewGeometry")

    def tex_set(tid, scale, z_stretch=1.0):
        mp = N(nt, "ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (1 / scale, 1 / scale, 1 / (scale * z_stretch))
        L(nt, geo.outputs["Position"], mp.inputs["Vector"])
        res = {}
        for key in ("diff", "rough", "nor"):
            p = os.path.join(A, "tex", tid, key + ".jpg")
            if not os.path.exists(p):
                continue
            t = N(nt, "ShaderNodeTexImage", projection="BOX", projection_blend=0.3)
            t.image = ms.img(p, non_color=(key != "diff"))
            L(nt, mp.outputs[0], t.inputs[0])
            res[key] = t.outputs["Color"]
        return res

    rock = tex_set("cliff_side", 14.0, 0.45)       # layered strata: stretched across, compressed in height
    rock2 = tex_set("aerial_rocks_02", 40.0)
    ground = tex_set("dry_ground_rocks", 9.0)
    grass = tex_set("dry_ground_rocks", 37.0)            # the same ground at a second scale breaks the tiling
    sand = tex_set("coast_sand_01", 6.0)
    # masks
    sepn = N(nt, "ShaderNodeSeparateXYZ")
    L(nt, geo.outputs["Normal"], sepn.inputs[0])
    seppos = N(nt, "ShaderNodeSeparateXYZ")
    L(nt, geo.outputs["Position"], seppos.inputs[0])
    nz = N(nt, "ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 0.012
    nz.inputs["Detail"].default_value = 8
    nz.inputs["Roughness"].default_value = 0.6
    L(nt, geo.outputs["Position"], nz.inputs["Vector"])
    nfac = math_node(nt, "MULTIPLY", math_node(nt, "SUBTRACT", nz.outputs["Fac"], 0.5), 0.35)
    steep = N(nt, "ShaderNodeMapRange", interpolation_type="SMOOTHSTEP")
    steep.inputs["From Min"].default_value = 0.86
    steep.inputs["From Max"].default_value = 0.70
    L(nt, math_node(nt, "ADD", sepn.outputs["Z"], nfac), steep.inputs["Value"])
    beach = N(nt, "ShaderNodeMapRange", interpolation_type="SMOOTHSTEP")
    beach.inputs["From Min"].default_value = sea + 4.0
    beach.inputs["From Max"].default_value = sea + 1.2
    L(nt, math_node(nt, "ADD", seppos.outputs["Z"], math_node(nt, "MULTIPLY", nfac, 6)), beach.inputs["Value"])
    greenish = N(nt, "ShaderNodeMapRange", interpolation_type="SMOOTHSTEP")
    greenish.inputs["From Min"].default_value = 0.25
    greenish.inputs["From Max"].default_value = 0.55
    nz2 = N(nt, "ShaderNodeTexNoise")
    nz2.inputs["Scale"].default_value = 0.004
    nz2.inputs["Detail"].default_value = 4
    L(nt, geo.outputs["Position"], nz2.inputs["Vector"])
    L(nt, nz2.outputs["Fac"], greenish.inputs["Value"])

    def mixc(f, a, b):
        mx = N(nt, "ShaderNodeMix", data_type="RGBA")
        L(nt, f, mx.inputs[0]); L(nt, a, mx.inputs[6]); L(nt, b, mx.inputs[7])
        return mx.outputs[2]

    def mixf(f, a, b):
        mx = N(nt, "ShaderNodeMix", data_type="FLOAT")
        L(nt, f, mx.inputs[0]); L(nt, a, mx.inputs[2]); L(nt, b, mx.inputs[3])
        return mx.outputs[0]

    flat_c = mixc(greenish.outputs[0], ground["diff"], grass["diff"])
    # chaparral: an olive-green tint where the macro noise says vegetation (the scattered plants do the rest)
    chap = N(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
    chap.inputs[7].default_value = (0.42, 0.47, 0.32, 1)
    L(nt, math_node(nt, "MULTIPLY", greenish.outputs[0], 0.8), chap.inputs[0])
    L(nt, flat_c, chap.inputs[6])
    flat_c = chap.outputs[2]
    rock_c = mixc(nz2.outputs["Fac"], rock["diff"], rock2["diff"])
    c = mixc(steep.outputs[0], flat_c, rock_c)
    c = mixc(beach.outputs[0], c, sand["diff"])
    if cover:
        # vegetation cover map (plan space): dense chaparral reads as dark olive from a distance
        path, ext, org = cover
        from geom import D as Dv, R as Rv  # noqa
        a_ = math_node(nt, "ADD", math_node(nt, "MULTIPLY", seppos.outputs["X"], float(Dv[0])),
                       math_node(nt, "MULTIPLY", seppos.outputs["Y"], float(Dv[1])))
        s_ = math_node(nt, "ADD", math_node(nt, "MULTIPLY", seppos.outputs["X"], float(Rv[0])),
                       math_node(nt, "MULTIPLY", seppos.outputs["Y"], float(Rv[1])))
        uvc = N(nt, "ShaderNodeCombineXYZ")
        L(nt, math_node(nt, "DIVIDE", math_node(nt, "SUBTRACT", s_, org[1]), ext[1]), uvc.inputs[0])
        L(nt, math_node(nt, "DIVIDE", math_node(nt, "SUBTRACT", a_, org[0]), ext[0]), uvc.inputs[1])
        ct = N(nt, "ShaderNodeTexImage", extension="EXTEND")
        ct.image = ms.img(path, non_color=True)
        L(nt, uvc.outputs[0], ct.inputs[0])
        cmix = N(nt, "ShaderNodeMix", data_type="RGBA")
        cf = math_node(nt, "MULTIPLY", ct.outputs["Color"], 1.5)
        cf = math_node(nt, "MINIMUM", cf, 0.95)
        L(nt, cf, cmix.inputs[0])
        L(nt, c, cmix.inputs[6])
        cmix.inputs[7].default_value = (0.07, 0.08, 0.045, 1)
        c = cmix.outputs[2]
    # warm Southern California palette: a light grade toward sun-bleached ochre
    hsv = N(nt, "ShaderNodeHueSaturation")
    hsv.inputs["Saturation"].default_value = 0.8
    hsv.inputs["Value"].default_value = 0.72
    L(nt, c, hsv.inputs["Color"])
    L(nt, hsv.outputs[0], bs.inputs["Base Color"])
    r_flat = mixf(greenish.outputs[0], ground["rough"], grass["rough"])
    r = mixf(steep.outputs[0], r_flat, rock["rough"])
    L(nt, r, bs.inputs["Roughness"])
    nm_flat = mixc(greenish.outputs[0], ground["nor"], grass["nor"])
    nm = mixc(steep.outputs[0], nm_flat, rock["nor"])
    nmap = N(nt, "ShaderNodeNormalMap")
    nmap.inputs["Strength"].default_value = 1.2
    L(nt, nm, nmap.inputs["Color"])
    L(nt, nmap.outputs[0], bs.inputs["Normal"])
    return m


def ocean(depth_image_path, extent, origin, name="ocean"):
    """Deep water: Fresnel reflections, layered wind waves (bump), colour from depth (turquoise shallows to deep
    navy) and a foam line at the shore. depth_image_path: 16-bit PNG of water depth over the plan rectangle."""
    m, nt, out = _new(name)
    geo = N(nt, "ShaderNodeNewGeometry")
    # waves: three directional wave textures + fine noise, all in world space
    hsum = None
    # each wave train runs in its own direction: trains that share one direction tilt the normals into two lobes and
    # split the sun's glitter path into two parallel columns
    for sc, amp, ang in ((0.018, 1.0, 0.35), (0.05, 0.5, 1.45), (0.13, 0.25, 2.55), (0.31, 0.14, 4.1)):
        mp = N(nt, "ShaderNodeMapping")
        mp.inputs["Rotation"].default_value = (0.0, 0.0, ang)
        L(nt, geo.outputs["Position"], mp.inputs["Vector"])
        wv = N(nt, "ShaderNodeTexWave", wave_type="BANDS", bands_direction="X", wave_profile="SIN")
        wv.inputs["Scale"].default_value = sc
        wv.inputs["Distortion"].default_value = 6.0
        wv.inputs["Detail"].default_value = 3
        wv.inputs["Detail Scale"].default_value = 1.5
        L(nt, mp.outputs[0], wv.inputs["Vector"])
        h = math_node(nt, "MULTIPLY", wv.outputs["Fac"], amp)
        hsum = h if hsum is None else math_node(nt, "ADD", hsum, h)
    nz = N(nt, "ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 0.45
    nz.inputs["Detail"].default_value = 8
    L(nt, geo.outputs["Position"], nz.inputs["Vector"])
    hsum = math_node(nt, "ADD", hsum, math_node(nt, "MULTIPLY", nz.outputs["Fac"], 0.5))
    bump = N(nt, "ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.22
    bump.inputs["Distance"].default_value = 0.15
    L(nt, hsum, bump.inputs["Height"])
    # depth lookup in plan space: texture coordinates from world xy (the plane is in world space)
    from geom import D as Dv, R as Rv  # noqa
    sep = N(nt, "ShaderNodeSeparateXYZ")
    L(nt, geo.outputs["Position"], sep.inputs[0])
    a = math_node(nt, "ADD", math_node(nt, "MULTIPLY", sep.outputs["X"], float(Dv[0])),
                  math_node(nt, "MULTIPLY", sep.outputs["Y"], float(Dv[1])))
    s = math_node(nt, "ADD", math_node(nt, "MULTIPLY", sep.outputs["X"], float(Rv[0])),
                  math_node(nt, "MULTIPLY", sep.outputs["Y"], float(Rv[1])))
    uvn = N(nt, "ShaderNodeCombineXYZ")
    L(nt, math_node(nt, "DIVIDE", math_node(nt, "SUBTRACT", s, origin[1]), extent[1]), uvn.inputs[0])
    L(nt, math_node(nt, "DIVIDE", math_node(nt, "SUBTRACT", a, origin[0]), extent[0]), uvn.inputs[1])
    dt = N(nt, "ShaderNodeTexImage", extension="EXTEND")
    dt.image = ms.img(depth_image_path, non_color=True)
    L(nt, uvn.outputs[0], dt.inputs[0])
    depth = math_node(nt, "MULTIPLY", dt.outputs["Color"], 60.0)        # PNG stores depth / 60 m
    shallow = N(nt, "ShaderNodeMapRange", interpolation_type="SMOOTHSTEP")
    shallow.inputs["From Min"].default_value = 9.0
    shallow.inputs["From Max"].default_value = 0.5
    L(nt, depth, shallow.inputs["Value"])
    col = N(nt, "ShaderNodeMix", data_type="RGBA")
    col.inputs[6].default_value = (0.006, 0.018, 0.026, 1)
    col.inputs[7].default_value = (0.05, 0.16, 0.15, 1)
    L(nt, shallow.outputs[0], col.inputs[0])
    water = N(nt, "ShaderNodeBsdfPrincipled")
    water.inputs["Roughness"].default_value = 0.035
    water.inputs["IOR"].default_value = 1.333
    water.inputs["Specular IOR Level"].default_value = 0.5
    L(nt, col.outputs[2], water.inputs["Base Color"])
    L(nt, bump.outputs[0], water.inputs["Normal"])
    # foam at the shoreline, broken by noise
    foam_n = N(nt, "ShaderNodeTexNoise")
    foam_n.inputs["Scale"].default_value = 0.25
    foam_n.inputs["Detail"].default_value = 8
    L(nt, geo.outputs["Position"], foam_n.inputs["Vector"])
    fm = N(nt, "ShaderNodeMapRange", interpolation_type="SMOOTHSTEP")
    fm.inputs["From Min"].default_value = 0.9
    fm.inputs["From Max"].default_value = 0.15
    L(nt, math_node(nt, "SUBTRACT", depth, math_node(nt, "MULTIPLY", foam_n.outputs["Fac"], 0.8)), fm.inputs["Value"])
    foam = N(nt, "ShaderNodeBsdfPrincipled")
    foam.inputs["Base Color"].default_value = (0.75, 0.77, 0.76, 1)
    foam.inputs["Roughness"].default_value = 0.6
    mix = N(nt, "ShaderNodeMixShader")
    L(nt, math_node(nt, "MULTIPLY", fm.outputs[0], 0.8), mix.inputs[0])
    L(nt, water.outputs[0], mix.inputs[1]); L(nt, foam.outputs[0], mix.inputs[2])
    L(nt, mix.outputs[0], out.inputs[0])
    return m


def textured(A, name, tid, scale=4.0, tint=(1, 1, 1), rough_mul=1.0, bump=0.6, coat=0.0):
    """An image-textured PBR surface, box-projected in world space at true scale (`scale` metres per tile)."""
    m, nt, out = _new(name)
    bs = N(nt, "ShaderNodeBsdfPrincipled")
    L(nt, bs.outputs[0], out.inputs[0])
    geo = N(nt, "ShaderNodeNewGeometry")
    mp = N(nt, "ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1 / scale,) * 3
    L(nt, geo.outputs["Position"], mp.inputs["Vector"])
    texs = {}
    for key in ("diff", "rough", "nor"):
        p = os.path.join(A, "tex", tid, key + ".jpg")
        if os.path.exists(p):
            t = N(nt, "ShaderNodeTexImage", projection="BOX", projection_blend=0.25)
            t.image = ms.img(p, non_color=(key != "diff"))
            L(nt, mp.outputs[0], t.inputs[0])
            texs[key] = t
    if "diff" in texs:
        mix = N(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
        mix.inputs[0].default_value = 1.0
        L(nt, texs["diff"].outputs["Color"], mix.inputs[6])
        mix.inputs[7].default_value = (*tint, 1)
        L(nt, mix.outputs[2], bs.inputs["Base Color"])
    if "rough" in texs:
        L(nt, math_node(nt, "MULTIPLY", texs["rough"].outputs["Color"], rough_mul), bs.inputs["Roughness"])
    if "nor" in texs:
        nm = N(nt, "ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = bump
        L(nt, texs["nor"].outputs["Color"], nm.inputs["Color"])
        L(nt, nm.outputs[0], bs.inputs["Normal"])
    bs.inputs["Coat Weight"].default_value = coat
    return m


def masonry_facade(name, wall=(0.62, 0.58, 0.52), module=3.0, floor=3.8, win_w=0.55, win_h=0.62, lit=0.16,
                   warmth=(1.0, 0.78, 0.55), rough=0.55):
    """Punched-window facade (stone, precast or render): windows are a fraction of each bay and floor."""
    m, nt, out = _new(name)
    u, v = uv_split(nt)
    fu = math_node(nt, "FRACT", math_node(nt, "DIVIDE", u, module))
    fv = math_node(nt, "FRACT", math_node(nt, "DIVIDE", v, floor))
    inu = math_node(nt, "MULTIPLY", math_node(nt, "GREATER_THAN", fu, (1 - win_w) / 2),
                    math_node(nt, "LESS_THAN", fu, (1 + win_w) / 2))
    inv = math_node(nt, "MULTIPLY", math_node(nt, "GREATER_THAN", fv, 0.18),
                    math_node(nt, "LESS_THAN", fv, 0.18 + win_h))
    win = math_node(nt, "MULTIPLY", inu, inv)
    cell = N(nt, "ShaderNodeCombineXYZ")
    L(nt, math_node(nt, "FLOOR", math_node(nt, "DIVIDE", u, module)), cell.inputs[0])
    L(nt, math_node(nt, "FLOOR", math_node(nt, "DIVIDE", v, floor)), cell.inputs[1])
    oi = N(nt, "ShaderNodeObjectInfo")
    L(nt, math_node(nt, "MULTIPLY", oi.outputs["Random"], 53.0), cell.inputs[2])
    wn = N(nt, "ShaderNodeTexWhiteNoise", noise_dimensions="3D")
    L(nt, cell.outputs[0], wn.inputs["Vector"])
    on = math_node(nt, "LESS_THAN", wn.outputs["Value"], lit)
    em = N(nt, "ShaderNodeEmission")
    em.inputs["Color"].default_value = (*warmth, 1)
    L(nt, math_node(nt, "MULTIPLY", on, math_node(nt, "ADD", 0.6, math_node(nt, "MULTIPLY", wn.outputs["Value"], 2.2))),
      em.inputs["Strength"])
    gl = N(nt, "ShaderNodeBsdfGlossy")
    gl.inputs["Color"].default_value = (0.55, 0.58, 0.6, 1)
    gl.inputs["Roughness"].default_value = 0.03
    lw = N(nt, "ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.3
    gm = N(nt, "ShaderNodeMixShader")
    L(nt, math_node(nt, "ADD", 0.3, math_node(nt, "MULTIPLY", lw.outputs["Fresnel"], 0.6), clamp=True), gm.inputs[0])
    L(nt, em.outputs[0], gm.inputs[1]); L(nt, gl.outputs[0], gm.inputs[2])
    wl = N(nt, "ShaderNodeBsdfPrincipled")
    geo = N(nt, "ShaderNodeNewGeometry")
    nz = N(nt, "ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 0.35
    nz.inputs["Detail"].default_value = 6
    L(nt, geo.outputs["Position"], nz.inputs["Vector"])
    mr = N(nt, "ShaderNodeMapRange")
    mr.inputs["To Min"].default_value = 0.9
    mr.inputs["To Max"].default_value = 1.06
    L(nt, nz.outputs["Fac"], mr.inputs["Value"])
    sc = N(nt, "ShaderNodeVectorMath", operation="SCALE")
    sc.inputs[0].default_value = wall
    L(nt, mr.outputs[0], sc.inputs["Scale"])
    L(nt, sc.outputs[0], wl.inputs["Base Color"])
    wl.inputs["Roughness"].default_value = rough
    bump = N(nt, "ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.8
    bump.inputs["Distance"].default_value = 0.12
    bump.invert = True
    L(nt, win, bump.inputs["Height"])
    L(nt, bump.outputs[0], wl.inputs["Normal"])
    mx = N(nt, "ShaderNodeMixShader")
    L(nt, win, mx.inputs[0]); L(nt, wl.outputs[0], mx.inputs[1]); L(nt, gm.outputs[0], mx.inputs[2])
    L(nt, mx.outputs[0], out.inputs[0])
    return m
