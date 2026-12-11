"""
Concepts exhibition: twelve placeholder residences (Blender Cycles, bpy as a Python module).

    python houses.py --out DIR [--only N[,N...]] [--res W H] [--samples S] [--preview]
                     [--assets DIR] [--texres 1k|2k|4k] [--hdrires 2k|4k] [--blend]

    preview :  python houses.py --out /tmp/h --preview            (960x600, 32 samples, 1k textures, 2k skies)
    final   :  python houses.py --out /tmp/h --res 2400 1500 --samples 256   (2k textures, 4k skies, GPU if found)
    offline :  python houses.py --out /tmp/h --res 2400 1500 --prefetch --assets BUNDLE   (collect every asset the
               final needs into BUNDLE, no render; then render elsewhere with --assets BUNDLE)

Each house is an original design modelled here (no photographs, no generative imagery). Everything else is CC0
from Poly Haven (plants, rocks, furniture, scanned textures, sky HDRIs), downloaded on first use into --assets
(default $HOUSES_ASSETS or ~/.cache/houses_assets; folders listed in HOUSES_ASSET_DIRS are searched first).

Photographic conventions shared by the set: a level camera (two-point perspective, verticals straight, framing by
lens shift), 35-50 mm on a 36 mm sensor, eye height or a low stand, soft daylight from a Poly Haven pure-sky HDRI
rotated so the sun rakes the main facade, warm interior lights on so the glazing has depth, AgX tone mapping.

House N is written to OUT/house_NN.jpg (and house_NN.json with camera and timing).
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import os
import shutil
import sys
import time
import urllib.request

import bpy
import numpy as np
from mathutils import Vector

# ================================================================================================ arguments

def parse_args(argv=None):
    if argv is None:
        argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    p.add_argument("--out", required=True)
    p.add_argument("--only", default="all", help="house numbers, e.g. 3 or 1,4,7 (default all)")
    p.add_argument("--res", nargs=2, type=int, default=None)
    p.add_argument("--samples", type=int, default=None)
    p.add_argument("--preview", action="store_true", help="960x600, 32 samples, light textures and vegetation")
    p.add_argument("--assets", default=os.environ.get("HOUSES_ASSETS", os.path.expanduser("~/.cache/houses_assets")))
    p.add_argument("--texres", default=None)
    p.add_argument("--hdrires", default=None)
    p.add_argument("--cpu", action="store_true", help="never use a GPU")
    p.add_argument("--blend", action="store_true", help="also save the .blend next to the image")
    p.add_argument("--noveg", action="store_true", help="skip vegetation (fast layout checks)")
    p.add_argument("--prefetch", action="store_true",
                   help="download/collect every asset the selected houses need into --assets (self-contained) and exit")
    p.add_argument("--manifest", default=None, help="write the exhibition manifest (concepts.json) here and exit")
    a = p.parse_args(argv)
    if a.res is None:
        a.res = [960, 600] if a.preview else [2400, 1500]
    if a.samples is None:
        a.samples = 32 if a.preview else 256
    if a.texres is None:
        a.texres = "1k" if a.preview or a.res[0] <= 1280 else "2k"
    if a.hdrires is None:
        a.hdrires = "2k" if a.preview or a.res[0] <= 1280 else "4k"
    return a


ARGS = None

# ================================================================================================ assets (Poly Haven)

PH_API = "https://api.polyhaven.com/files/"


def _download(url, dst):
    if os.path.exists(dst) and os.path.getsize(dst) > 0:
        return dst
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = dst + ".part"
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "houses-render/1.0"})
            with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
                shutil.copyfileobj(r, f, 1 << 20)
            os.replace(tmp, dst)
            return dst
        except Exception as e:  # noqa: BLE001
            print(f"[assets] retry {attempt + 1} {url}: {e}")
            time.sleep(2 + 3 * attempt)
    raise RuntimeError(f"download failed: {url}")


def _ph_files(aid):
    path = os.path.join(ARGS.assets, "_api", aid + ".json")
    if not os.path.exists(path):
        _download(PH_API + aid, path)
    with open(path) as f:
        return json.load(f)


def _search_dirs():
    dirs = [ARGS.assets, os.path.join(ARGS.assets, "models")]
    dirs += [d for d in os.environ.get("HOUSES_ASSET_DIRS", "").split(os.pathsep) if d]
    return dirs


def ph_model(aid, res="1k"):
    for d in _search_dirs():
        g = sorted(glob.glob(os.path.join(d, aid, "*", f"{aid}_*.gltf")))
        if g:
            own = os.path.join(ARGS.assets, "models", aid)
            if ARGS.prefetch and not os.path.abspath(g[0]).startswith(os.path.abspath(own)):
                res_dir = os.path.dirname(g[0])
                dst = os.path.join(own, os.path.basename(res_dir))
                shutil.copytree(res_dir, dst, dirs_exist_ok=True)
                return os.path.join(dst, os.path.basename(g[0]))
            return g[0]
    info = _ph_files(aid)["gltf"]
    res = res if res in info else sorted(info)[0]
    ent = info[res]["gltf"]
    root = os.path.join(ARGS.assets, "models", aid, res)
    main = _download(ent["url"], os.path.join(root, os.path.basename(ent["url"])))
    for rel, sub in ent.get("include", {}).items():
        _download(sub["url"], os.path.join(root, rel))
    return main


def ph_texture(aid, res=None):
    """{'diff','nor','rough'(or None),'arm'(or None),'disp'} local paths for a Poly Haven texture."""
    res = res or ARGS.texres
    root = os.path.join(ARGS.assets, "tex", aid, res)
    marker = os.path.join(root, "maps.json")
    if os.path.exists(marker):
        with open(marker) as f:
            return json.load(f)
    files = _ph_files(aid)
    out = {}
    for key, name in (("Diffuse", "diff"), ("nor_gl", "nor"), ("Rough", "rough"), ("arm", "arm")):
        if key not in files:
            continue
        r = res if res in files[key] else sorted(files[key], key=lambda s: int(s[:-1]))[0]
        ent = files[key][r].get("jpg") or files[key][r].get("png") or next(iter(files[key][r].values()))
        out[name] = _download(ent["url"], os.path.join(root, os.path.basename(ent["url"])))
    os.makedirs(root, exist_ok=True)
    with open(marker, "w") as f:
        json.dump(out, f)
    return out


def ph_hdri(aid, res=None):
    res = res or ARGS.hdrires
    for d in _search_dirs():
        g = glob.glob(os.path.join(d, "hdri", f"{aid}_{res}.hdr"))
        if g:
            own = os.path.join(ARGS.assets, "hdri", f"{aid}_{res}.hdr")
            if ARGS.prefetch and not os.path.exists(own):
                os.makedirs(os.path.dirname(own), exist_ok=True)
                shutil.copy2(g[0], own)
                return own
            return g[0]
    files = _ph_files(aid)["hdri"]
    res = res if res in files else "2k"
    ent = files[res]["hdr"]
    return _download(ent["url"], os.path.join(ARGS.assets, "hdri", f"{aid}_{res}.hdr"))


# ================================================================================================ node helpers

def N(nt, kind, **kw):
    n = nt.nodes.new(kind)
    for k, v in kw.items():
        setattr(n, k, v)
    return n


def L(nt, a, b):
    nt.links.new(a, b)


def _set(sock, v):
    if isinstance(v, (int, float)):
        sock.default_value = v
    elif isinstance(v, tuple):
        sock.default_value = (*v[:3], 1.0) if len(sock.default_value) == 4 and len(v) == 3 else v
    elif v is not None:
        sock.node.id_data.links.new(v, sock)


def math_(nt, op, a=None, b=None, c=None, clamp=False):
    n = N(nt, "ShaderNodeMath", operation=op, use_clamp=clamp)
    for i, v in enumerate((a, b, c)):
        if v is not None:
            _set(n.inputs[i], v)
    return n.outputs[0]


def mix(nt, f, a, b, blend="MIX"):
    n = N(nt, "ShaderNodeMix", data_type="RGBA", blend_type=blend)
    _set(n.inputs["Factor"], f)
    _set(n.inputs[6], a)
    _set(n.inputs[7], b)
    return n.outputs[2]


def scale_col(nt, col, f):
    v = N(nt, "ShaderNodeVectorMath", operation="SCALE")
    L(nt, col, v.inputs[0])
    _set(v.inputs["Scale"], f)
    return v.outputs[0]


def maprange(nt, x, a, b, c=0.0, d=1.0, smooth=True):
    n = N(nt, "ShaderNodeMapRange", interpolation_type="SMOOTHSTEP" if smooth else "LINEAR")
    _set(n.inputs["Value"], x)
    n.inputs["From Min"].default_value = a
    n.inputs["From Max"].default_value = b
    n.inputs["To Min"].default_value = c
    n.inputs["To Max"].default_value = d
    return n.outputs[0]


def noise(nt, vec, scale, detail=4.0, rough=0.55):
    n = N(nt, "ShaderNodeTexNoise")
    if vec is not None:
        L(nt, vec, n.inputs["Vector"])
    n.inputs["Scale"].default_value = scale
    n.inputs["Detail"].default_value = detail
    n.inputs["Roughness"].default_value = rough
    return n.outputs["Fac"]


def new_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = N(nt, "ShaderNodeOutputMaterial")
    return m, nt, out


_img_cache = {}


def image(path, non_color=False):
    key = (path, non_color)
    if key not in _img_cache:
        im = bpy.data.images.load(path, check_existing=True)
        if non_color:
            im.colorspace_settings.name = "Non-Color"
        _img_cache[key] = im
    return _img_cache[key]


# ================================================================================================ materials

class Mats(dict):
    """Material library, created lazily by name: M['concrete_board'] etc."""

    def __missing__(self, key):
        fn = getattr(self, "m_" + key, None)
        if fn is None:
            raise KeyError(key)
        m = fn()
        self[key] = m
        return m

    # ---------------------------------------------------------------- generic builders
    @staticmethod
    def coords(nt, scale, mode="UV", rot=0.0):
        if mode == "UV":
            uv = N(nt, "ShaderNodeUVMap")
            uv.uv_map = "UVMap"
            src = uv.outputs[0]
        else:
            tc = N(nt, "ShaderNodeTexCoord")
            src = tc.outputs["Object" if mode == "OBJECT" else "Generated"]
        mp = N(nt, "ShaderNodeMapping")
        sx, sy = (scale, scale) if np.isscalar(scale) else scale
        mp.inputs["Scale"].default_value = (1 / sx, 1 / sy, 1 / sx)
        mp.inputs["Rotation"].default_value = (0, 0, rot)
        L(nt, src, mp.inputs["Vector"])
        return mp.outputs[0]

    @staticmethod
    def teximg(nt, path, vec, non_color=False, box=False):
        t = N(nt, "ShaderNodeTexImage")
        t.image = image(path, non_color)
        t.interpolation = "Linear"
        if box:
            t.projection = "BOX"
            t.projection_blend = 0.25
        L(nt, vec, t.inputs["Vector"])
        return t

    def pbr(self, name, tid, scale=2.0, tint=(1, 1, 1), rough_mul=1.0, rough_add=0.0, normal=1.0, vary=0.0,
            mode="UV", rot=0.0, coat=0.0, spec=0.5, macro=0.0, extra=None, sss=0.0, box=False):
        """Scanned PBR texture. `vary`: per-face tone from the 'rnd' attribute (panels, boards, stones);
        `macro`: large-scale tone noise to break up tiling."""
        m, nt, out = new_mat(name)
        b = N(nt, "ShaderNodeBsdfPrincipled")
        L(nt, b.outputs[0], out.inputs[0])
        maps = ph_texture(tid)
        vec = self.coords(nt, scale, mode, rot)
        col = self.teximg(nt, maps["diff"], vec, box=box).outputs[0]
        col = mix(nt, 1.0, col, tuple(tint), "MULTIPLY")
        if vary:
            a = N(nt, "ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name="rnd")
            col = scale_col(nt, col, math_(nt, "MULTIPLY_ADD", a.outputs["Fac"], 2 * vary, 1 - vary))
        if macro:
            tc = N(nt, "ShaderNodeTexCoord")
            nz = noise(nt, tc.outputs["Object"], 0.08, 3.0)
            col = scale_col(nt, col, maprange(nt, nz, 0.3, 0.7, 1 - macro, 1 + macro * 0.6))
        if extra:
            col = extra(nt, col, b, vec)
        L(nt, col, b.inputs["Base Color"])
        if maps.get("rough"):
            r = self.teximg(nt, maps["rough"], vec, True, box).outputs[0]
        elif maps.get("arm"):
            sp = N(nt, "ShaderNodeSeparateColor")
            L(nt, self.teximg(nt, maps["arm"], vec, True, box).outputs[0], sp.inputs[0])
            r = sp.outputs[1]
        else:
            r = None
        if r is not None:
            L(nt, math_(nt, "MULTIPLY_ADD", r, rough_mul, rough_add, clamp=True), b.inputs["Roughness"])
        else:
            b.inputs["Roughness"].default_value = min(1.0, 0.6 * rough_mul + rough_add)
        if normal > 0 and maps.get("nor"):
            nm = N(nt, "ShaderNodeNormalMap")
            nm.inputs["Strength"].default_value = normal
            L(nt, self.teximg(nt, maps["nor"], vec, True, box).outputs[0], nm.inputs["Color"])
            L(nt, nm.outputs[0], b.inputs["Normal"])
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Specular IOR Level"].default_value = spec
        if sss:
            b.inputs["Subsurface Weight"].default_value = sss
        return m

    @staticmethod
    def flat(name, color, rough=0.5, metallic=0.0, coat=0.0, emit=None, strength=0.0, spec=0.5, transl=0.0):
        m, nt, out = new_mat(name)
        b = N(nt, "ShaderNodeBsdfPrincipled")
        b.inputs["Base Color"].default_value = (*color, 1)
        b.inputs["Roughness"].default_value = rough
        b.inputs["Metallic"].default_value = metallic
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Specular IOR Level"].default_value = spec
        if emit:
            b.inputs["Emission Color"].default_value = (*emit, 1)
            b.inputs["Emission Strength"].default_value = strength
        sh = b.outputs[0]
        if transl:
            t = N(nt, "ShaderNodeBsdfTranslucent")
            t.inputs["Color"].default_value = (*color, 1)
            mx = N(nt, "ShaderNodeMixShader")
            mx.inputs["Fac"].default_value = transl
            L(nt, sh, mx.inputs[1])
            L(nt, t.outputs[0], mx.inputs[2])
            sh = mx.outputs[0]
        L(nt, sh, out.inputs[0])
        return m

    @staticmethod
    def emissive(name, color, strength):
        m, nt, out = new_mat(name)
        e = N(nt, "ShaderNodeEmission")
        e.inputs["Color"].default_value = (*color, 1)
        e.inputs["Strength"].default_value = strength
        L(nt, e.outputs[0], out.inputs[0])
        return m

    @staticmethod
    def glass_mat(name, tint=(0.86, 0.92, 0.9), f0=0.05, flat=0.004, panel=(1.6, 3.0), mirror=(1, 1, 1)):
        """Thin architectural glazing: Fresnel mix of a tinted transparent pass and a mirror reflection (a single
        surface, no refraction offset, transparent to shadows); each pane tilts very slightly so reflections
        break at the joints as real glazing does."""
        m, nt, out = new_mat(name)
        geo = N(nt, "ShaderNodeNewGeometry")
        tc = N(nt, "ShaderNodeTexCoord")
        dv = N(nt, "ShaderNodeVectorMath", operation="DIVIDE")
        L(nt, tc.outputs["Object"], dv.inputs[0])
        dv.inputs[1].default_value = (panel[0], panel[0], panel[1])
        fl = N(nt, "ShaderNodeVectorMath", operation="FLOOR")
        L(nt, dv.outputs[0], fl.inputs[0])
        wn = N(nt, "ShaderNodeTexWhiteNoise", noise_dimensions="3D")
        L(nt, fl.outputs[0], wn.inputs["Vector"])
        ce = N(nt, "ShaderNodeVectorMath", operation="SUBTRACT")
        L(nt, wn.outputs["Color"], ce.inputs[0])
        ce.inputs[1].default_value = (0.5, 0.5, 0.5)
        sc = N(nt, "ShaderNodeVectorMath", operation="SCALE")
        L(nt, ce.outputs[0], sc.inputs[0])
        sc.inputs["Scale"].default_value = 2 * flat
        ad = N(nt, "ShaderNodeVectorMath", operation="ADD")
        L(nt, geo.outputs["Normal"], ad.inputs[0])
        L(nt, sc.outputs[0], ad.inputs[1])
        nr = N(nt, "ShaderNodeVectorMath", operation="NORMALIZE")
        L(nt, ad.outputs[0], nr.inputs[0])
        lw = N(nt, "ShaderNodeLayerWeight")
        lw.inputs["Blend"].default_value = 0.5
        L(nt, nr.outputs[0], lw.inputs["Normal"])
        f5 = math_(nt, "POWER", lw.outputs["Facing"], 5.0)
        fr = math_(nt, "MULTIPLY_ADD", f5, 1 - f0, f0, clamp=True)
        tr = N(nt, "ShaderNodeBsdfTransparent")
        tr.inputs["Color"].default_value = (*tint, 1)
        gl = N(nt, "ShaderNodeBsdfGlossy")
        gl.inputs["Roughness"].default_value = 0.0
        gl.inputs["Color"].default_value = (*mirror, 1)
        L(nt, nr.outputs[0], gl.inputs["Normal"])
        mx = N(nt, "ShaderNodeMixShader")
        L(nt, fr, mx.inputs["Fac"])
        L(nt, tr.outputs[0], mx.inputs[1])
        L(nt, gl.outputs[0], mx.inputs[2])
        L(nt, mx.outputs[0], out.inputs[0])
        return m

    # ---------------------------------------------------------------- the palette
    def m_concrete_board(self):          # board-formed in-situ concrete
        return self.pbr("concrete_board", "wood_textured_concrete", (2.4, 1.6), tint=(1.14, 1.12, 1.08), normal=0.8,
                        vary=0.04, macro=0.08, rough_add=0.05)

    def m_concrete(self):                # smooth architectural concrete (fair-faced)
        return self.pbr("concrete", "concrete_wall_008", 2.6, tint=(1.0, 0.99, 0.97), normal=0.6, vary=0.03,
                        macro=0.06)

    def m_concrete_light(self):
        return self.pbr("concrete_light", "concrete_wall_008", 2.6, tint=(1.22, 1.2, 1.15), normal=0.5, vary=0.03,
                        macro=0.05)

    def m_plaster(self):                 # white render
        return self.pbr("plaster", "white_plaster_02", 2.0, tint=(1.25, 1.24, 1.21), normal=0.35, macro=0.03,
                        rough_add=0.1)

    def m_white_shell(self):             # white fair-faced concrete / mineral render for the shell
        return self.pbr("white_shell", "white_plaster_02", 3.0, tint=(1.32, 1.3, 1.26), normal=0.25, macro=0.03,
                        rough_add=0.1)

    def m_plaster_warm(self):
        return self.pbr("plaster_warm", "white_plaster_02", 2.0, tint=(0.98, 0.93, 0.86), normal=0.35, macro=0.04,
                        rough_add=0.1)

    def m_stone_wall(self):              # dry-laid stone retaining walls
        return self.pbr("stone_wall", "rustic_stone_wall_02", 2.4, tint=(1.05, 1.02, 0.96), normal=1.0, macro=0.06)

    def m_limestone(self):               # ashlar cladding
        return self.pbr("limestone", "large_grey_tiles", 2.6, tint=(1.18, 1.12, 1.02), normal=0.5, macro=0.04,
                        rough_add=0.1)

    def m_cedar(self):                   # vertical cedar boards
        return self.pbr("cedar", "japanese_cedar_planks", 2.0, tint=(0.84, 0.74, 0.66), normal=0.7, vary=0.06)

    def m_timber_black(self):            # charred / black-stained boards
        return self.pbr("timber_black", "black_painted_planks", 2.0, tint=(0.9, 0.9, 0.9), normal=0.8)

    def m_timber_grey(self):             # silvered larch
        return self.pbr("timber_grey", "wood_planks_grey", 2.0, tint=(1.25, 1.22, 1.18), normal=0.8, vary=0.05)

    def m_soffit(self):                  # timber soffits and ceilings
        return self.pbr("soffit", "wood_floor", 2.0, tint=(1.05, 0.9, 0.75), normal=0.3, rough_add=0.15)

    def m_deck(self):
        return self.pbr("deck", "wooden_planks", 2.5, tint=(1.0, 0.95, 0.9), normal=0.8)

    def m_oak_floor(self):
        return self.pbr("oak_floor", "wood_floor", 2.2, tint=(1.0, 0.92, 0.82), normal=0.3, coat=0.1)

    def m_paving(self):                  # large-format stone paving
        return self.pbr("paving", "large_grey_tiles", 3.0, tint=(1.08, 1.04, 0.98), normal=0.6, rough_add=0.1)

    def m_travertine(self):
        return self.pbr("travertine", "large_grey_tiles", 3.2, tint=(1.22, 1.13, 0.98), normal=0.4, rough_add=0.1)

    def m_rammed(self):                  # rammed earth
        return self.pbr("rammed_earth", "concrete_layers_02", 3.2, tint=(1.25, 0.98, 0.74), normal=0.9, macro=0.08)

    def m_brick(self):
        return self.pbr("brick", "factory_brick", 2.0, tint=(1.2, 1.12, 1.0), normal=0.9, macro=0.04)

    def m_asphalt(self):
        return self.pbr("asphalt", "asphalt_02", 4.0, tint=(0.8, 0.8, 0.8), normal=0.7, macro=0.06)

    def m_gravel(self):
        return self.pbr("gravel", "gravel_floor", 2.0, tint=(1.05, 1.02, 0.98), normal=1.0, macro=0.08)

    def m_sand(self):
        return self.pbr("sand", "coast_sand_01", 4.0, tint=(1.08, 1.02, 0.94), normal=0.8, macro=0.12)

    def m_rock(self):
        return self.pbr("rock", "rock_face", 6.0, tint=(1.0, 0.97, 0.92), normal=1.0, macro=0.1, mode="OBJECT",
                        box=True)

    def m_steel_dark(self):              # powder-coated frames, anthracite
        return self.flat("steel_dark", (0.035, 0.036, 0.038), rough=0.38, metallic=0.4)

    def m_steel_white(self):
        return self.flat("steel_white", (0.78, 0.78, 0.76), rough=0.35, coat=0.2)

    def m_bronze(self):
        return self.flat("bronze", (0.32, 0.22, 0.14), rough=0.35, metallic=1.0)

    def m_zinc(self):
        return self.flat("zinc", (0.42, 0.43, 0.44), rough=0.45, metallic=0.9)

    def m_glass(self):
        return self.glass_mat("glass")

    def m_glass_balustrade(self):
        return self.glass_mat("glass_balustrade", tint=(0.8, 0.9, 0.88), f0=0.05, flat=0.001, panel=(1.2, 1.2))

    def m_glass_dark(self):
        return self.glass_mat("glass_dark", tint=(0.55, 0.6, 0.6), f0=0.07, flat=0.004)

    # interiors
    def m_int_wall(self):
        return self.flat("int_wall", (0.72, 0.69, 0.64), rough=0.8)

    def m_int_ceiling(self):
        return self.flat("int_ceiling", (0.8, 0.79, 0.76), rough=0.9)

    def m_int_walnut(self):
        return self.pbr("int_walnut", "wood_table", 1.5, tint=(0.75, 0.6, 0.48), normal=0.2, coat=0.3)

    def m_int_stone(self):
        return self.flat("int_stone", (0.62, 0.6, 0.56), rough=0.25, coat=0.2)

    def m_int_dark(self):
        return self.flat("int_dark", (0.05, 0.05, 0.05), rough=0.5)

    def m_int_rug(self):
        return self.flat("int_rug", (0.42, 0.38, 0.33), rough=1.0)

    def m_fabric_light(self):
        return self.flat("fabric_light", (0.68, 0.64, 0.58), rough=0.95)

    def m_fabric_dark(self):
        return self.flat("fabric_dark", (0.16, 0.15, 0.14), rough=0.95)

    def m_downlight(self):
        return self.emissive("downlight", (1.0, 0.78, 0.55), 40.0)

    def m_linelight(self):
        return self.emissive("linelight", (1.0, 0.8, 0.6), 12.0)

    def m_lampshade(self):
        return self.flat("lampshade", (0.9, 0.85, 0.75), rough=0.9, emit=(1.0, 0.75, 0.5), strength=6.0, transl=0.5)

    def m_sheer(self):                   # sheer curtain
        m, nt, out = new_mat("sheer")
        t = N(nt, "ShaderNodeBsdfTranslucent")
        t.inputs["Color"].default_value = (0.85, 0.82, 0.76, 1)
        d = N(nt, "ShaderNodeBsdfDiffuse")
        d.inputs["Color"].default_value = (0.86, 0.84, 0.8, 1)
        tr = N(nt, "ShaderNodeBsdfTransparent")
        m1 = N(nt, "ShaderNodeMixShader")
        m1.inputs["Fac"].default_value = 0.5
        L(nt, d.outputs[0], m1.inputs[1])
        L(nt, t.outputs[0], m1.inputs[2])
        m2 = N(nt, "ShaderNodeMixShader")
        m2.inputs["Fac"].default_value = 0.45
        L(nt, m1.outputs[0], m2.inputs[1])
        L(nt, tr.outputs[0], m2.inputs[2])
        L(nt, m2.outputs[0], out.inputs[0])
        return m

    def m_art(self):                     # abstract canvases (procedural colour fields)
        m, nt, out = new_mat("art")
        b = N(nt, "ShaderNodeBsdfPrincipled")
        b.inputs["Roughness"].default_value = 0.8
        tc = N(nt, "ShaderNodeTexCoord")
        nz = noise(nt, tc.outputs["Object"], 0.9, 2.0, 0.4)
        ramp = N(nt, "ShaderNodeValToRGB")
        cr = ramp.color_ramp
        cr.elements[0].color = (0.55, 0.22, 0.1, 1)
        cr.elements[1].color = (0.75, 0.68, 0.55, 1)
        e = cr.elements.new(0.6)
        e.color = (0.08, 0.1, 0.14, 1)
        L(nt, nz, ramp.inputs[0])
        L(nt, ramp.outputs[0], b.inputs["Base Color"])
        L(nt, b.outputs[0], out.inputs[0])
        return m

    # water
    def m_pool(self):
        """Pool water: refractive surface with a faint ripple; shadow rays pass (no caustics), so the basin is lit."""
        return self._water("pool", (0.55, 0.85, 0.85), rough=0.0, ripple=0.004, absorb=(0.6, 0.9, 0.88), density=0.25)

    def m_sea(self):
        return self._water("sea", (0.06, 0.16, 0.18), rough=0.02, ripple=0.06, opaque=True, scale=0.25)

    def m_lake(self):
        return self._water("lake", (0.02, 0.035, 0.035), rough=0.0, ripple=0.004, opaque=True, scale=0.5)

    def _water(self, name, col, rough=0.0, ripple=0.004, absorb=None, density=0.2, opaque=False, scale=1.0):
        m, nt, out = new_mat(name)
        tc = N(nt, "ShaderNodeTexCoord")
        mp = N(nt, "ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (scale, scale * 2.5, scale)
        L(nt, tc.outputs["Object"], mp.inputs["Vector"])
        nz = noise(nt, mp.outputs[0], 3.0, 6.0, 0.6)
        bp = N(nt, "ShaderNodeBump")
        bp.inputs["Strength"].default_value = 0.3
        bp.inputs["Distance"].default_value = ripple
        L(nt, nz, bp.inputs["Height"])
        if opaque:
            fr = N(nt, "ShaderNodeFresnel")
            fr.inputs["IOR"].default_value = 1.33
            L(nt, bp.outputs[0], fr.inputs["Normal"])
            gl = N(nt, "ShaderNodeBsdfGlossy")
            gl.inputs["Roughness"].default_value = rough
            L(nt, bp.outputs[0], gl.inputs["Normal"])
            df = N(nt, "ShaderNodeBsdfDiffuse")
            df.inputs["Color"].default_value = (*col, 1)
            mx = N(nt, "ShaderNodeMixShader")
            L(nt, fr.outputs[0], mx.inputs["Fac"])
            L(nt, df.outputs[0], mx.inputs[1])
            L(nt, gl.outputs[0], mx.inputs[2])
            L(nt, mx.outputs[0], out.inputs[0])
            return m
        g = N(nt, "ShaderNodeBsdfPrincipled")
        g.inputs["Base Color"].default_value = (*col, 1)
        g.inputs["Transmission Weight"].default_value = 1.0
        g.inputs["IOR"].default_value = 1.33
        g.inputs["Roughness"].default_value = rough
        L(nt, bp.outputs[0], g.inputs["Normal"])
        lp = N(nt, "ShaderNodeLightPath")
        tr = N(nt, "ShaderNodeBsdfTransparent")
        tr.inputs["Color"].default_value = (*col, 1)
        mx = N(nt, "ShaderNodeMixShader")
        L(nt, lp.outputs["Is Shadow Ray"], mx.inputs["Fac"])
        L(nt, g.outputs[0], mx.inputs[1])
        L(nt, tr.outputs[0], mx.inputs[2])
        L(nt, mx.outputs[0], out.inputs["Surface"])
        if absorb:
            va = N(nt, "ShaderNodeVolumeAbsorption")
            va.inputs["Color"].default_value = (*absorb, 1)
            va.inputs["Density"].default_value = density
            L(nt, va.outputs[0], out.inputs["Volume"])
        return m

    def m_pool_tile(self):
        return self.flat("pool_tile", (0.55, 0.62, 0.6), rough=0.3)

    # ground
    def ground(self, name, layers, mask_scale=0.15, mask_lo=0.45, mask_hi=0.6, haze=None):
        """Terrain: two scanned textures mixed by a noise mask (object space, metres), optional aerial haze."""
        m, nt, out = new_mat(name)
        b = N(nt, "ShaderNodeBsdfPrincipled")
        L(nt, b.outputs[0], out.inputs[0])
        cols, rs, ns = [], [], []
        for tid, sc, tint in layers:
            maps = ph_texture(tid)
            vec = self.coords(nt, sc, "UV")
            c = mix(nt, 1.0, self.teximg(nt, maps["diff"], vec).outputs[0], tuple(tint), "MULTIPLY")
            cols.append(c)
            if maps.get("rough"):
                rs.append(self.teximg(nt, maps["rough"], vec, True).outputs[0])
            else:
                rs.append(None)
            ns.append(self.teximg(nt, maps["nor"], vec, True).outputs[0] if maps.get("nor") else None)
        tc = N(nt, "ShaderNodeTexCoord")
        nz = noise(nt, tc.outputs["Object"], mask_scale, 5.0, 0.6)
        f = maprange(nt, nz, mask_lo, mask_hi)
        col = cols[0] if len(cols) == 1 else mix(nt, f, cols[0], cols[1])
        macro = noise(nt, tc.outputs["Object"], 0.02, 3.0)
        col = scale_col(nt, col, maprange(nt, macro, 0.3, 0.7, 0.85, 1.12))
        if haze is not None:     # aerial perspective by distance from the camera
            cd = N(nt, "ShaderNodeCameraData")
            hf = maprange(nt, cd.outputs["View Distance"], haze[1], haze[2], 0.0, haze[3], smooth=False)
            col = mix(nt, hf, col, tuple(haze[0]))
        L(nt, col, b.inputs["Base Color"])
        if rs[0] is not None:
            r = rs[0] if len(rs) == 1 or rs[1] is None else mix(nt, f, rs[0], rs[1])
            L(nt, r, b.inputs["Roughness"])
        if ns[0] is not None:
            nm = N(nt, "ShaderNodeNormalMap")
            nm.inputs["Strength"].default_value = 1.0
            L(nt, ns[0] if len(ns) == 1 or ns[1] is None else mix(nt, f, ns[0], ns[1]), nm.inputs["Color"])
            L(nt, nm.outputs[0], b.inputs["Normal"])
        b.inputs["Specular IOR Level"].default_value = 0.3
        return m

    def grass_blade(self, name="grass_blade", base=(0.09, 0.16, 0.035), tip=(0.32, 0.36, 0.12), dry=0.15):
        m, nt, out = new_mat(name)
        b = N(nt, "ShaderNodeBsdfPrincipled")
        oi = N(nt, "ShaderNodeObjectInfo")
        tc = N(nt, "ShaderNodeTexCoord")
        sp = N(nt, "ShaderNodeSeparateXYZ")
        L(nt, tc.outputs["Object"], sp.inputs[0])
        h = maprange(nt, sp.outputs[2], 0.0, 0.5, 0.0, 1.0)
        col = mix(nt, h, base, tip)
        col = mix(nt, maprange(nt, oi.outputs["Random"], 1 - dry, 1.0), col, (0.42, 0.36, 0.18))
        col = scale_col(nt, col, maprange(nt, oi.outputs["Random"], 0.0, 1.0, 0.75, 1.15, smooth=False))
        L(nt, col, b.inputs["Base Color"])
        b.inputs["Roughness"].default_value = 0.45
        b.inputs["Subsurface Weight"].default_value = 0.0
        t = N(nt, "ShaderNodeBsdfTranslucent")
        L(nt, col, t.inputs["Color"])
        mx = N(nt, "ShaderNodeMixShader")
        mx.inputs["Fac"].default_value = 0.3
        L(nt, b.outputs[0], mx.inputs[1])
        L(nt, t.outputs[0], mx.inputs[2])
        L(nt, mx.outputs[0], out.inputs[0])
        return m


M = None

# ================================================================================================ mesh builder

BOX_F = [[0, 3, 2, 1], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]]


def _area(o):
    x, y = o[:, 0], o[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


class MB:
    """Accumulates many solids into one mesh object: per-face material, per-face random value ('rnd') and
    box-projected UVs in metres (so a texture's scale is its tile size in metres)."""

    def __init__(self, name, bevel=0.0):
        self.name, self.bevel = name, bevel
        self.V, self.F, self.Mi, self.R, self.S = [], [], [], [], []
        self.n = 0
        self.mats = []
        self.rng = np.random.default_rng(abs(hash(name)) % (2 ** 31))

    def _m(self, m):
        if isinstance(m, str):
            m = M[m]
        if m not in self.mats:
            self.mats.append(m)
        return self.mats.index(m)

    def add(self, verts, faces, mat, rnd=None, smooth=False):
        verts = np.asarray(verts, np.float64).reshape(-1, 3)
        k = self._m(mat)
        r = float(self.rng.random()) if rnd is None else float(rnd)
        for f in faces:
            self.F.append([i + self.n for i in f])
            self.Mi.append(k)
            self.R.append(r)
            self.S.append(smooth)
        self.V.append(verts)
        self.n += len(verts)

    def box(self, x0, x1, y0, y1, z0, z1, mat, rnd=None):
        x0, x1 = min(x0, x1), max(x0, x1)
        y0, y1 = min(y0, y1), max(y0, y1)
        z0, z1 = min(z0, z1), max(z0, z1)
        v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
        self.add(v, BOX_F, mat, rnd)

    def obox(self, c, size, ang, mat, rnd=None):
        """Box centred at c (x, y, z) with size (w, d, h), rotated by ang about z."""
        w, d, h = size
        x = np.array([-1, 1, 1, -1, -1, 1, 1, -1]) * w / 2
        y = np.array([-1, -1, 1, 1, -1, -1, 1, 1]) * d / 2
        z = np.array([-1, -1, -1, -1, 1, 1, 1, 1]) * h / 2
        ca, sa = math.cos(ang), math.sin(ang)
        v = np.stack([c[0] + ca * x - sa * y, c[1] + sa * x + ca * y, c[2] + z], -1)
        self.add(v, BOX_F, mat, rnd)

    def bar(self, p0, p1, w, h, mat, rnd=None):
        """Horizontal bar from p0 to p1 (x, y, z centreline), width w, height h."""
        p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
        d = p1 - p0
        Lg = float(np.hypot(d[0], d[1]))
        if Lg < 1e-6 and abs(d[2]) > 0:          # vertical post
            self.box(p0[0] - w / 2, p0[0] + w / 2, p0[1] - h / 2, p0[1] + h / 2, min(p0[2], p1[2]), max(p0[2], p1[2]), mat, rnd)
            return
        ang = math.atan2(d[1], d[0])
        c = (p0 + p1) / 2
        self.obox(c, (Lg, w, h), ang, mat, rnd)

    def prism(self, outline, z0, z1, mat, side_mat=None, smooth=False, cap_top=True, cap_bot=True, rnd=None):
        o = np.asarray(outline, float)
        if _area(o) < 0:
            o = o[::-1]
        n = len(o)
        v = np.concatenate([np.c_[o, np.full(n, z0)], np.c_[o, np.full(n, z1)]])
        r = float(self.rng.random()) if rnd is None else rnd
        self.add(v, [[i, (i + 1) % n, n + (i + 1) % n, n + i] for i in range(n)], side_mat or mat, r, smooth)
        if cap_top:
            self.fill(np.c_[o, np.full(n, z1)], mat, True, r)
        if cap_bot:
            self.fill(np.c_[o, np.full(n, z0)], mat, False, r)

    def fill(self, ring, mat, up=True, rnd=None):
        r = np.asarray(ring, float)
        c = r.mean(0)
        n = len(r)
        v = np.vstack([r, c])
        self.add(v, [[i, (i + 1) % n, n] if up else [(i + 1) % n, i, n] for i in range(n)], mat, rnd)

    def quad(self, p, mat, rnd=None, double=False):
        self.add(p, [[0, 1, 2, 3]] + ([[3, 2, 1, 0]] if double else []), mat, rnd)

    def grid(self, X, Y, Z, mat, smooth=True, rnd=None):
        ny, nx = Z.shape
        v = np.stack([X, Y, Z], -1).reshape(-1, 3)
        idx = np.arange(nx * ny).reshape(ny, nx)
        f = np.stack([idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]], -1).reshape(-1, 4)
        self.add(v, f.tolist(), mat, rnd, smooth)

    def loft(self, rings, mat, closed=True, smooth=True, rnd=None):
        R = np.asarray(rings, float)
        k, n = R.shape[:2]
        m = n if closed else n - 1
        f = [[j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i] for j in range(k - 1) for i in range(m)]
        self.add(R.reshape(-1, 3), f, mat, rnd, smooth)

    def build(self, coll=None, uv_scale=1.0):
        if not self.V:
            return None
        V = np.concatenate(self.V).astype(np.float32)
        me = bpy.data.meshes.new(self.name)
        me.vertices.add(len(V))
        me.vertices.foreach_set("co", V.ravel())
        sizes = np.array([len(f) for f in self.F], np.int32)
        flat = np.concatenate([np.asarray(f, np.int32) for f in self.F])
        starts = np.concatenate([[0], np.cumsum(sizes)[:-1]]).astype(np.int32)
        me.loops.add(len(flat))
        me.loops.foreach_set("vertex_index", flat)
        me.polygons.add(len(self.F))
        me.polygons.foreach_set("loop_start", starts)
        me.polygons.foreach_set("material_index", np.asarray(self.Mi, np.int32))
        me.polygons.foreach_set("use_smooth", np.asarray(self.S, bool))
        at = me.attributes.new("rnd", "FLOAT", "FACE")
        at.data.foreach_set("value", np.asarray(self.R, np.float32))
        uv = me.uv_layers.new(name="UVMap")
        fv = V[flat]
        fi = np.repeat(np.arange(len(sizes)), sizes)
        p0, p1, p2 = V[flat[starts]], V[flat[starts + 1]], V[flat[starts + 2]]
        nrm = np.abs(np.cross(p1 - p0, p2 - p0))
        ax = np.argmax(nrm, 1)[fi]
        U = np.where(ax == 0, fv[:, 1], fv[:, 0])
        Vv = np.where(ax == 2, fv[:, 1], fv[:, 2])
        uv.data.foreach_set("uv", (np.stack([U, Vv], -1) * uv_scale).astype(np.float32).ravel())
        me.validate(clean_customdata=False)
        me.update()
        for m in self.mats:
            me.materials.append(m)
        ob = bpy.data.objects.new(self.name, me)
        (coll or bpy.context.scene.collection).objects.link(ob)
        if self.bevel > 0:
            bv = ob.modifiers.new("bevel", "BEVEL")
            bv.width = self.bevel
            bv.segments = 2
            bv.limit_method = "ANGLE"
            bv.angle_limit = math.radians(50)
            bv.harden_normals = False
        return ob


# ================================================================================================ building kit

def rect(x0, x1, y0, y1):
    return np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], float)


def superellipse(cx, cy, a, b, e=4.0, n=96):
    t = np.linspace(0, 2 * math.pi, n, endpoint=False)
    c, s = np.cos(t), np.sin(t)
    return np.stack([cx + a * np.sign(c) * np.abs(c) ** (2 / e), cy + b * np.sign(s) * np.abs(s) ** (2 / e)], -1)


def offset(o, d):
    o = np.asarray(o, float)
    if _area(o) < 0:
        o = o[::-1]
    p, q = np.roll(o, 1, 0), np.roll(o, -1, 0)
    e1, e2 = o - p, q - o
    n1 = np.stack([e1[:, 1], -e1[:, 0]], -1)
    n2 = np.stack([e2[:, 1], -e2[:, 0]], -1)
    n1 /= np.maximum(np.linalg.norm(n1, axis=1, keepdims=True), 1e-9)
    n2 /= np.maximum(np.linalg.norm(n2, axis=1, keepdims=True), 1e-9)
    b = n1 + n2
    b /= np.maximum(np.linalg.norm(b, axis=1, keepdims=True), 1e-9)
    cosh = np.clip(np.sum(b * n1, 1), 0.35, 1.0)
    return o + b * (d / cosh)[:, None]


def glazing(fr, gl, p0, p1, z0, z1, panel=1.5, mull=(0.05, 0.12), frame="steel_dark", glass="glass", transom=None,
            sill=0.06, head=0.06, slide=False):
    """A full-height glass wall from p0 to p1 (plan points) between z0 and z1: perimeter frame, mullions every
    ~`panel` m, optional transom height, one pane per bay (bays alternate slightly in plane when `slide`)."""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    d = p1 - p0
    Lg = float(np.linalg.norm(d))
    t = d / Lg
    nrm = np.array([-t[1], t[0]])
    nb = max(1, int(round(Lg / panel)))
    w, dep = mull
    for i in range(nb + 1):
        c = p0 + t * (Lg * i / nb)
        fr.obox((c[0], c[1], (z0 + z1) / 2), (w, dep, z1 - z0), math.atan2(t[1], t[0]), frame)
    for zz, hh in ((z0 + sill / 2, sill), (z1 - head / 2, head)):
        c = (p0 + p1) / 2
        fr.obox((c[0], c[1], zz), (Lg, dep * 1.1, hh), math.atan2(t[1], t[0]), frame)
    if transom:
        c = (p0 + p1) / 2
        fr.obox((c[0], c[1], z0 + transom), (Lg, dep * 0.8, w), math.atan2(t[1], t[0]), frame)
    for i in range(nb):
        a = p0 + t * (Lg * i / nb + w / 2)
        b = p0 + t * (Lg * (i + 1) / nb - w / 2)
        off = nrm * (0.03 if (slide and i % 2) else 0.0)
        a, b = a + off, b + off
        gl.quad([(a[0], a[1], z0 + sill), (b[0], b[1], z0 + sill), (b[0], b[1], z1 - head), (a[0], a[1], z1 - head)],
                glass)


def glazing_curve(fr, gl, pts, z0, z1, every=2, mull=(0.05, 0.12), frame="steel_dark", glass="glass", closed=True):
    """Glass on a polyline (curved walls): one pane per segment, a mullion every `every` vertices."""
    pts = np.asarray(pts, float)
    n = len(pts)
    m = n if closed else n - 1
    for i in range(m):
        a, b = pts[i], pts[(i + 1) % n]
        gl.quad([(a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1), (a[0], a[1], z1)], glass)
        if i % every == 0:
            t = b - a
            fr.obox((a[0], a[1], (z0 + z1) / 2), (mull[0], mull[1], z1 - z0), math.atan2(t[1], t[0]), frame)
    for zz, hh in ((z0, 0.06), (z1 - 0.06, 0.06)):
        inner = offset(pts, -0.06)
        outer = offset(pts, 0.06)
        if closed:
            fr.loft([np.c_[outer, np.full(n, zz)], np.c_[outer, np.full(n, zz + hh)],
                     np.c_[inner, np.full(n, zz + hh)], np.c_[inner, np.full(n, zz)], np.c_[outer, np.full(n, zz)]],
                    frame, closed=True, smooth=False)


def balustrade(fr, gl, p0, p1, z, h=1.0, frame="steel_dark"):
    """Frameless glass balustrade with a slim top channel."""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    gl.quad([(p0[0], p0[1], z), (p1[0], p1[1], z), (p1[0], p1[1], z + h), (p0[0], p0[1], z + h)], "glass_balustrade")
    fr.bar((p0[0], p0[1], z + h), (p1[0], p1[1], z + h), 0.05, 0.04, frame)
    fr.bar((p0[0], p0[1], z + 0.04), (p1[0], p1[1], z + 0.04), 0.06, 0.08, frame)


def curtain(mb, p0, p1, z0, z1, folds=0.11, amp=0.05, mat="sheer"):
    """A sheer curtain gathered between two plan points (sine folds)."""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    d = p1 - p0
    Lg = float(np.linalg.norm(d))
    t = d / max(Lg, 1e-6)
    nrm = np.array([-t[1], t[0]])
    k = max(4, int(Lg / folds * 2))
    s = np.linspace(0, Lg, k + 1)
    off = amp * np.sin(s / folds * math.pi)
    xy = p0[None] + s[:, None] * t[None] + off[:, None] * nrm[None]
    rings = [np.c_[xy, np.full(len(xy), z)] for z in (z0, z1)]
    mb.loft(rings, mat, closed=False, smooth=True)


def slab_around(mb, outer, hole, z0, z1, mat):
    """A rectangular slab (x0, x1, y0, y1) with a rectangular hole (for a pool or a tree pit)."""
    X0, X1, Y0, Y1 = outer
    h0, h1, k0, k1 = hole
    for (a0, a1, b0, b1) in [(X0, X1, Y0, k0), (X0, X1, k1, Y1), (X0, h0, k0, k1), (h1, X1, k0, k1)]:
        if a1 > a0 and b1 > b0:
            mb.box(a0, a1, b0, b1, z0, z1, mat)


def pool(mb, x0, x1, y0, y1, ztop, depth=1.4, coping=0.4, coping_mat="travertine", water_drop=0.08, wm=None):
    """A pool basin set into a deck at ztop: coping band, tiled basin and the water body."""
    c = coping
    mb.box(x0 - c, x1 + c, y0 - c, y0, ztop - 0.12, ztop, coping_mat)
    mb.box(x0 - c, x1 + c, y1, y1 + c, ztop - 0.12, ztop, coping_mat)
    mb.box(x0 - c, x0, y0, y1, ztop - 0.12, ztop, coping_mat)
    mb.box(x1, x1 + c, y0, y1, ztop - 0.12, ztop, coping_mat)
    t = 0.2
    mb.box(x0 - t, x1 + t, y0 - t, y1 + t, ztop - depth - t, ztop - depth, "pool_tile")
    for (a, b, cc, dd) in ((x0 - t, x0, y0, y1), (x1, x1 + t, y0, y1), (x0 - t, x1 + t, y0 - t, y0), (x0 - t, x1 + t, y1, y1 + t)):
        mb.box(a, b, cc, dd, ztop - depth, ztop - 0.12, "pool_tile")
    w = wm or MB(mb.name + "_water")
    w.box(x0 + 0.002, x1 - 0.002, y0 + 0.002, y1 - 0.002, ztop - depth + 0.01, ztop - water_drop, "pool")
    return w


# ================================================================================================ interiors

class Frame2:
    """A plan frame for furnishing a room: u along the glass, v into the room, origin at the glass line."""

    def __init__(self, origin, ang):
        self.o = np.asarray(origin, float)
        self.ang = ang
        self.c, self.s = math.cos(ang), math.sin(ang)

    def p(self, u, v):
        return (self.o[0] + self.c * u - self.s * v, self.o[1] + self.s * u + self.c * v)


def furnish(B, f: Frame2, width, depth, z, h, kind="living", rng=None, lights=True, back="int_wall", art=True,
            ceiling=True, floor="oak_floor"):
    """Furnish a room behind a glass wall. f: frame at one end of the glass (u along it, v inward). Places a floor
    finish, ceiling with downlights, back wall, real furniture models (Poly Haven) and a warm area light."""
    rng = rng or np.random.default_rng(1)
    it = B.mb("interior")
    q = lambda u, v: f.p(u, v)

    def slab(u0, u1, v0, v1, z0, z1, mat):
        pts = [q(u0, v0), q(u1, v0), q(u1, v1), q(u0, v1)]
        it.prism(np.array(pts), z0, z1, mat)
    slab(0.05, width - 0.05, 0.05, depth, z, z + 0.02, floor)
    if ceiling:
        slab(0.0, width, 0.0, depth, z + h - 0.02, z + h, "int_ceiling")
        # recessed downlights on a grid
        for u in np.arange(1.2, width - 0.6, 2.4):
            for v in np.arange(1.4, depth - 0.4, 2.6):
                cu, cv = q(u, v)
                it.box(cu - 0.06, cu + 0.06, cv - 0.06, cv + 0.06, z + h - 0.025, z + h - 0.02, "downlight")
    if back:
        slab(0.0, width, depth, depth + 0.2, z, z + h, back)
        if art and width > 5:
            u = width * rng.uniform(0.3, 0.6)
            slab(u, u + rng.uniform(1.2, 2.0), depth - 0.04, depth, z + 1.0, z + 1.0 + rng.uniform(1.0, 1.5), "art")
    ang = f.ang
    deg = lambda a: ang + math.radians(a)
    if kind == "living":
        u0 = width * rng.uniform(0.25, 0.35)
        B.place("rug", q(u0 + 1.5, 2.6), z + 0.02, ang)
        B.place("sofa", q(u0 + 1.5, 3.6), z + 0.02, deg(0))
        B.place("coffee", q(u0 + 1.5, 2.3), z + 0.02, deg(0))
        B.place("lounge", q(u0 - 0.6, 1.6), z + 0.02, deg(-60))
        if width > 8:
            B.place("dining", q(u0 + 5.6, 2.8), z + 0.02, deg(90))
            for k in (-1, 1):
                for j in (-0.7, 0.7):
                    B.place("chair", q(u0 + 5.6 + j, 2.8 + k * 0.62), z + 0.02, deg(90 + 90 * k))
            B.place("pendant", q(u0 + 5.6, 2.8), z + h - 0.02, deg(0), hang=True)
        B.place("plant", q(width - 0.8, depth - 0.8), z + 0.02, deg(rng.uniform(0, 360)))
        B.place("floorlamp", q(u0 - 0.4, 3.9), z + 0.02, deg(0))
        if width > 12:
            B.place("credenza", q(width - 4.0, depth - 0.3), z + 0.02, deg(180))
    elif kind == "bedroom":
        B.place("bed", q(width / 2, depth - 1.2), z + 0.02, deg(180))
        B.place("plant", q(0.7, 1.0), z + 0.02, deg(30))
    elif kind == "kitchen":
        uu = width / 2
        slab(uu - 2.0, uu + 2.0, 2.6, 3.6, z, z + 0.92, "int_walnut")
        slab(uu - 2.05, uu + 2.05, 2.55, 3.65, z + 0.92, z + 0.96, "int_stone")
        slab(0.4, width - 0.4, depth - 0.65, depth, z, z + 0.92, "int_walnut")
        slab(0.4, width - 0.4, depth - 0.67, depth, z + 0.92, z + 0.96, "int_stone")
        slab(0.4, width - 0.4, depth - 0.4, depth, z + 1.5, z + 2.3, "int_walnut")
        B.place("dining", q(uu, 1.3), z + 0.02, deg(0))
        for j in (-0.9, 0, 0.9):
            for k in (-1, 1):
                B.place("chair", q(uu + j, 1.3 + k * 0.6), z + 0.02, deg(90 + 90 * k + 90))
        B.place("pendant", q(uu - 0.8, 1.3), z + h - 0.02, deg(0), hang=True)
        B.place("pendant", q(uu + 0.8, 1.3), z + h - 0.02, deg(0), hang=True)
    elif kind == "study":
        slab(0.3, width - 0.3, depth - 0.45, depth, z, z + h - 0.1, "int_walnut")
        B.place("lounge", q(width * 0.4, 1.8), z + 0.02, deg(20))
        B.place("floorlamp", q(width * 0.4 + 0.8, 2.2), z + 0.02, deg(0))
    if lights:
        cu, cv = q(width / 2, depth / 2)
        lt = bpy.data.lights.new(B.name + "_room", "AREA")
        lt.shape = "RECTANGLE"
        lt.size, lt.size_y = max(1.0, width * 0.6), max(1.0, depth * 0.6)
        lt.energy = 18.0 * width * depth * B.int_power
        lt.color = (1.0, 0.72, 0.48)
        try:
            lt.cycles.is_caustics_light = False
        except AttributeError:
            pass
        ob = bpy.data.objects.new(B.name + "_room", lt)
        ob.visible_glossy = False          # no light panels mirrored in glass and water
        ob.visible_camera = False
        ob.location = (cu, cv, z + h - 0.06)
        ob.rotation_euler = (0, 0, ang)
        B.coll.objects.link(ob)


# ================================================================================================ assets in the scene

# Poly Haven ids for interior furniture and plants, with a yaw (deg) that turns each model's front to local +y
# (a seat faces -v ... see furnish: models are placed in the room frame with yaw = frame angle + offset).
FURNITURE = {
    "sofa": ("sofa_03", 180), "lounge": ("mid_century_lounge_chair", 180), "coffee": ("modern_coffee_table_01", 0),
    "dining": ("dining_table", 0), "chair": ("dining_chair_02", 0), "pendant": ("modern_ceiling_lamp_01", 0),
    "plant": ("potted_plant_01", 0), "floorlamp": None, "rug": None, "credenza": ("modern_wooden_cabinet", 180),
    "bed": None, "outdoor_set": ("outdoor_table_chair_set_01", 0), "armchair": ("modern_arm_chair_01", 180),
    "plant2": ("potted_plant_02", 0), "side": ("side_table_01", 0), "planter": ("planter_box_01", 0),
}


VARIANT_FILES = {"island_tree_01", "island_tree_02", "island_tree_03", "jacaranda_tree", "tree_small_02", "shrub_01",
                 "shrub_02", "shrub_03", "shrub_04", "fern_02", "searsia_lucida", "searsia_burchellii", "fir_tree_01",
                 "pine_tree_01", "grass_medium_01", "grass_medium_02", "quiver_tree_01", "quiver_tree_02",
                 "othonna_cerarioides", "crystalline_iceplant", "wild_rooibos_bush", "rock_moss_set_01",
                 "rock_moss_set_02", "boulder_01", "namaqualand_boulder_02", "namaqualand_boulder_04",
                 "namaqualand_boulder_05", "pine_sapling_small", "fir_sapling", "flower_gazania", "dandelion_01",
                 "grass_bermuda_01", "moss_01", "coast_rocks_01", "didelta_spinosa", "leipoldtia_schultzei",
                 "cheiridopsis_succulent", "dry_branches_medium_01", "tree_stump_01", "nettle_plant", "periwinkle_plant",
                 "calathea_orbifolia_01", "flower_ursinia", "flower_heliophila", "celandine_01", "weed_plant_02"}


class Build:
    """Per-house state: collection, mesh builders, prototypes, helpers for placement and scattering."""

    def __init__(self, name, seed=1):
        self.name = name
        self.coll = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(self.coll)
        self.protos = bpy.data.collections.new(name + "_protos")
        bpy.context.scene.collection.children.link(self.protos)
        self.protos.hide_render = True
        self.protos.hide_viewport = True
        self._mb = {}
        self._proto = {}
        self.rng = np.random.default_rng(seed)
        self.int_power = 1.0
        self.scatters = []

    def mb(self, key, bevel=None):
        if key not in self._mb:
            bv = bevel if bevel is not None else (0.006 if key in ("structure", "walls", "stone", "frames") else 0.0)
            self._mb[key] = MB(f"{self.name}_{key}", bv)
        return self._mb[key]

    def finish(self):
        for k, mb in self._mb.items():
            mb.build(self.coll)

    # ---------------------------------------------------------------- prototypes
    def _import(self, aid):
        path = ph_model(aid)
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=path)
        new = [o for o in bpy.data.objects if o not in before]
        return new, [o for o in new if o.type == "MESH"]

    @staticmethod
    def _bake(o, keep_translation):
        me = o.data.copy()
        mw = o.matrix_world.copy()
        if not keep_translation:
            mw.translation = (0, 0, 0)
        me.transform(mw)
        return me

    def _finish_proto(self, name, me, center):
        co = np.empty(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        lo, hi = co.min(0), co.max(0)
        if center:
            co -= np.array([(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]], np.float32)
            me.vertices.foreach_set("co", co.ravel())
        elif lo[2] > 0.02 or lo[2] < -0.5:
            co[:, 2] -= lo[2]
            me.vertices.foreach_set("co", co.ravel())
        me.update()
        for p in me.polygons:
            p.use_smooth = True
        ob = bpy.data.objects.new(name, me)
        self.protos.objects.link(ob)
        ob["size"] = [float(x) for x in (hi - lo)]
        return ob

    def protos_of(self, aid):
        """Plant files: one prototype per mesh object (Poly Haven packs variants a, b, c... side by side); each keeps
        its own pivot (the stem/trunk), so variants can be scattered."""
        key = ("var", aid)
        if key in self._proto:
            return self._proto[key]
        new, meshes = self._import(aid)
        lod0 = [o for o in meshes if "LOD" not in o.name or "LOD0" in o.name]
        out = []
        for o in lod0:
            me = self._bake(o, False)
            me.name = "proto_" + o.name
            out.append(self._finish_proto("proto_" + o.name, me, center=False))
        for o in new:
            bpy.data.objects.remove(o, do_unlink=True)
        self._proto[key] = out
        print(f"[proto] {aid}: {len(out)} variants, heights {[round(p['size'][2], 2) for p in out]}")
        return out

    def proto(self, aid):
        """Furniture: all parts joined into one prototype, origin at the bottom centre."""
        if aid in self._proto:
            return self._proto[aid]
        new, meshes = self._import(aid)
        import bmesh
        joined = bpy.data.meshes.new("proto_" + aid)
        bm = bmesh.new()
        mats = []
        for o in meshes:
            me = self._bake(o, True)
            off = len(mats)
            for s in o.material_slots:
                mats.append(s.material)
            tmp = bmesh.new()
            tmp.from_mesh(me)
            for f in tmp.faces:
                f.material_index += off
            tmp.to_mesh(me)
            tmp.free()
            bm.from_mesh(me)
            bpy.data.meshes.remove(me)
        bm.to_mesh(joined)
        bm.free()
        for m in mats:
            joined.materials.append(m)
        for o in new:
            bpy.data.objects.remove(o, do_unlink=True)
        ob = self._finish_proto("proto_" + aid, joined, center=True)
        self._proto[aid] = ob
        print(f"[proto] {aid}: size {np.round(ob['size'], 2).tolist()}, {len(joined.polygons)} faces")
        return ob

    def instance(self, aid, xy, z, yaw=0.0, scale=1.0, height=None, variant=0):
        """One object sharing a prototype's mesh (Cycles instances it). Plants: pass variant (index)."""
        if variant is None or aid in VARIANT_FILES:
            vs = self.protos_of(aid)
            p = vs[(variant or 0) % len(vs)]
        else:
            p = self.proto(aid)
        if height is not None:
            scale = height / max(p["size"][2], 1e-3)
        ob = bpy.data.objects.new(aid, p.data)
        ob.location = (xy[0], xy[1], z)
        ob.rotation_euler = (0, 0, yaw)
        ob.scale = (scale, scale, scale)
        self.coll.objects.link(ob)
        return ob

    def place(self, key, xy, z, yaw, hang=False):
        """Furniture by role (see FURNITURE); simple modelled stand-ins where no model is listed."""
        ent = FURNITURE.get(key)
        if ent is None:
            it = self.mb("interior")
            x, y = xy
            if key == "rug":
                it.obox((x, y, z + 0.005), (3.2, 2.2, 0.01), yaw, "int_rug")
            elif key == "floorlamp":
                it.box(x - 0.012, x + 0.012, y - 0.012, y + 0.012, z, z + 1.45, "steel_dark")
                it.prism(superellipse(x, y, 0.22, 0.22, 2.0, 16), z + 1.35, z + 1.7, "lampshade")
            elif key == "bed":
                it.obox((x, y, z + 0.25), (1.9, 2.1, 0.5), yaw, "fabric_light")
                c, s = math.cos(yaw), math.sin(yaw)
                it.obox((x - s * 1.08, y + c * 1.08, z + 0.6), (2.1, 0.08, 1.2), yaw, "int_walnut")
            return None
        aid, off = ent
        try:
            ob = self.instance(aid, xy, z, yaw + math.radians(off))
        except Exception as e:  # noqa: BLE001
            print("[place] failed", key, e)
            return None
        if hang:
            ob.location.z = z - self.proto(aid)["size"][2]
        return ob

    # ---------------------------------------------------------------- scattering (Geometry Nodes instancing)
    def scatter(self, name, protos, pts, yaw=None, scale=None, pick=None, tilt=0.0):
        pts = np.asarray(pts, np.float32).reshape(-1, 3)
        n = len(pts)
        if n == 0:
            return None
        rng = self.rng
        yaw = rng.uniform(0, 2 * math.pi, n) if yaw is None else np.broadcast_to(np.asarray(yaw, np.float32), (n,))
        scale = np.ones(n) if scale is None else np.broadcast_to(np.asarray(scale, np.float32), (n,))
        pick = rng.integers(0, len(protos), n) if pick is None else np.asarray(pick)
        me = bpy.data.meshes.new(name)
        me.vertices.add(n)
        me.vertices.foreach_set("co", pts.ravel())
        rot = np.zeros((n, 3), np.float32)
        rot[:, 2] = yaw
        if tilt:
            rot[:, 0] = rng.normal(0, tilt, n)
            rot[:, 1] = rng.normal(0, tilt, n)
        for nm, data, typ in (("rot", rot, "FLOAT_VECTOR"), ("scl", np.asarray(scale, np.float32), "FLOAT"),
                              ("pid", np.asarray(pick, np.int32), "INT")):
            a = me.attributes.new(nm, typ, "POINT")
            a.data.foreach_set("vector" if typ == "FLOAT_VECTOR" else "value", np.asarray(data).ravel())
        ob = bpy.data.objects.new(name, me)
        self.coll.objects.link(ob)
        pc = bpy.data.collections.new(name + "_set")
        self.protos.children.link(pc)
        for p in protos:
            pc.objects.link(p)
        ng = bpy.data.node_groups.new(name + "_gn", "GeometryNodeTree")
        ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        nd = ng.nodes
        gi, go = nd.new("NodeGroupInput"), nd.new("NodeGroupOutput")
        ci = nd.new("GeometryNodeCollectionInfo")
        ci.inputs["Collection"].default_value = pc
        ci.inputs["Separate Children"].default_value = True
        ci.inputs["Reset Children"].default_value = True
        ci.transform_space = "ORIGINAL"
        inst = nd.new("GeometryNodeInstanceOnPoints")
        inst.inputs["Pick Instance"].default_value = True

        def attr(nm, dt):
            a = nd.new("GeometryNodeInputNamedAttribute")
            a.data_type = dt
            a.inputs["Name"].default_value = nm
            return a.outputs["Attribute"]
        ng.links.new(gi.outputs[0], inst.inputs["Points"])
        ng.links.new(ci.outputs[0], inst.inputs["Instance"])
        ng.links.new(attr("pid", "INT"), inst.inputs["Instance Index"])
        if hasattr(bpy.types, "FunctionNodeEulerToRotation"):
            e2r = nd.new("FunctionNodeEulerToRotation")
            ng.links.new(attr("rot", "FLOAT_VECTOR"), e2r.inputs[0])
            ng.links.new(e2r.outputs[0], inst.inputs["Rotation"])
        else:
            ng.links.new(attr("rot", "FLOAT_VECTOR"), inst.inputs["Rotation"])
        ng.links.new(attr("scl", "FLOAT"), inst.inputs["Scale"])
        ng.links.new(inst.outputs[0], go.inputs[0])
        md = ob.modifiers.new("scatter", "NODES")
        md.node_group = ng
        return ob

    def blade_clumps(self, kind="lawn", n_var=4):
        """Procedural grass clumps (thin curved blades); kind sets height and density."""
        key = "clumps_" + kind
        if key in self._proto:
            return self._proto[key]
        H = {"lawn": (0.04, 0.09, 44), "meadow": (0.25, 0.6, 26), "dune": (0.4, 0.9, 18), "roof": (0.15, 0.4, 30),
             "dry": (0.15, 0.4, 20)}[kind]
        rng = np.random.default_rng(7)
        mat = M.grass_blade("grass_" + kind, *(((0.25, 0.24, 0.1), (0.62, 0.55, 0.3), 0.5) if kind in ("dune", "dry")
                                             else ((0.05, 0.11, 0.02), (0.2, 0.33, 0.07), 0.08 if kind == "lawn" else 0.3)))
        out = []
        for k in range(n_var):
            V, F = [], []
            for b in range(H[2]):
                h = rng.uniform(H[0], H[1])
                r0 = rng.uniform(0, 0.07 if kind == "lawn" else 0.1)
                a0 = rng.uniform(0, 2 * math.pi)
                bx, by = r0 * math.cos(a0), r0 * math.sin(a0)
                lean = rng.uniform(0.1, 0.5) * h
                la = rng.uniform(0, 2 * math.pi)
                w = rng.uniform(0.003, 0.006) * (1.6 if kind != "lawn" else 1.0)
                face = la + math.pi / 2
                segs = 4
                base = len(V)
                for s in range(segs + 1):
                    t = s / segs
                    cx = bx + math.cos(la) * lean * t * t
                    cy = by + math.sin(la) * lean * t * t
                    cz = h * t * (1 - 0.15 * t)
                    ww = w * (1 - t) + 0.0004
                    V.append((cx - math.cos(face) * ww, cy - math.sin(face) * ww, cz))
                    V.append((cx + math.cos(face) * ww, cy + math.sin(face) * ww, cz))
                for s in range(segs):
                    i = base + 2 * s
                    F.append((i, i + 1, i + 3, i + 2))
            me = bpy.data.meshes.new(f"{key}_{k}")
            me.from_pydata(V, [], F)
            me.materials.append(mat)
            for p in me.polygons:
                p.use_smooth = True
            ob = bpy.data.objects.new(f"{key}_{k}", me)
            self.protos.objects.link(ob)
            out.append(ob)
        self._proto[key] = out
        return out

    def grass(self, name, kind, region_fn, zfn, area, density, cam=None, maxdist=60.0):
        """Scatter grass clumps over the box `area`=(x0,x1,y0,y1) where region_fn(x,y) is True, on z = zfn(x,y);
        density in clumps/m2, thinned with distance from the camera (if cam given)."""
        if ARGS.noveg:
            return
        x0, x1, y0, y1 = area
        A = (x1 - x0) * (y1 - y0)
        n = int(A * density * (0.5 if ARGS.preview else 1.0))
        rng = self.rng
        x = rng.uniform(x0, x1, n)
        y = rng.uniform(y0, y1, n)
        keep = region_fn(x, y)
        if cam is not None:
            d = np.hypot(x - cam[0], y - cam[1])
            keep &= rng.random(n) < np.clip((maxdist / np.maximum(d, 1.0)) ** 1.2, 0, 1)
            keep &= d < maxdist * 2.5
        x, y = x[keep], y[keep]
        if len(x) == 0:
            return
        z = zfn(x, y)
        protos = self.blade_clumps(kind)
        self.scatter(name, protos, np.c_[x, y, z], scale=rng.uniform(0.7, 1.3, len(x)), tilt=0.08)

    def plants(self, name, aid_list, pts, height=None, scale=(0.8, 1.2), sink=0.0):
        """Scatter Poly Haven plant models at pts (x, y, z); heights normalised if `height` (m) is given."""
        if ARGS.noveg:
            return
        pts = np.asarray(pts, float).reshape(-1, 3)
        if not len(pts):
            return
        protos = [p for a in aid_list for p in self.protos_of(a)]
        n = len(pts)
        s = self.rng.uniform(scale[0], scale[1], n)
        pick = self.rng.integers(0, len(protos), n)
        if height is not None:
            base = np.array([height / max(p["size"][2], 1e-3) for p in protos])
            s = s * base[pick]
        pts = pts.copy()
        pts[:, 2] -= sink
        return self.scatter(name, protos, pts, scale=s, pick=pick)


# ================================================================================================ terrain, sky, camera

def heightfield(B, name, fn, x0, x1, y0, y1, step, mat, key=None):
    nx = max(2, int(round((x1 - x0) / step)) + 1)
    ny = max(2, int(round((y1 - y0) / step)) + 1)
    X, Y = np.meshgrid(np.linspace(x0, x1, nx), np.linspace(y0, y1, ny))
    Z = fn(X, Y)
    mb = B.mb(key or name, bevel=0.0)
    mb.grid(X, Y, Z, mat)
    return mb


def fbm(x, y, scale=50.0, octaves=4, seed=0):
    """Smooth value noise (numpy) for terrain shaping, in [-1, 1]."""
    rng = np.random.default_rng(seed)
    out = np.zeros_like(np.asarray(x, float))
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        f = (2 ** o) / scale
        ph = rng.uniform(0, 100, 4)
        out += amp * (np.sin(x * f * 1.7 + ph[0]) * np.cos(y * f * 1.3 + ph[1]) +
                      np.sin((x * 0.6 + y * 0.8) * f * 1.1 + ph[2]) * 0.6 + np.cos((x * -0.7 + y * 0.7) * f * 0.9 + ph[3]) * 0.4) / 2.0
        tot += amp
        amp *= 0.5
    return out / tot


_sun_cache = {}


def hdri_sun(path):
    """Direction (unit vector, Blender equirect convention) of the brightest region of an HDRI."""
    if path in _sun_cache:
        return _sun_cache[path]
    im = bpy.data.images.load(path, check_existing=True)
    W, H = im.size
    px = np.empty(W * H * 4, np.float32)
    im.pixels.foreach_get(px)
    px = px.reshape(H, W, 4)
    lum = px[..., 0] * 0.2126 + px[..., 1] * 0.7152 + px[..., 2] * 0.0722
    j, i = np.unravel_index(np.argmax(lum), lum.shape)
    u, v = (i + 0.5) / W, (j + 0.5) / H
    phi = (u - 0.5) * 2 * math.pi
    el = (v - 0.5) * math.pi
    d = np.array([math.cos(phi) * math.cos(el), -math.sin(phi) * math.cos(el), math.sin(el)])
    _sun_cache[path] = (d, float(lum.max()))
    return _sun_cache[path]


def sky(hdri, sun_azimuth, strength=1.0, tint=(1, 1, 1), sun_boost=1.0):
    """World from a pure-sky HDRI, turned so its sun stands at compass azimuth `sun_azimuth` (deg, 0 = +y, 90 = +x).
    Returns the sun elevation (deg)."""
    path = ph_hdri(hdri)
    d, peak = hdri_sun(path)
    th_img = math.atan2(d[1], d[0])
    az = math.radians(sun_azimuth)
    th_world = math.atan2(math.cos(az), math.sin(az))       # compass -> math angle
    rot = th_img - th_world
    w = bpy.data.worlds.new("sky_" + hdri)
    w.use_nodes = True
    nt = w.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = N(nt, "ShaderNodeOutputWorld")
    tc = N(nt, "ShaderNodeTexCoord")
    mp = N(nt, "ShaderNodeMapping")
    mp.inputs["Rotation"].default_value = (0, 0, rot)
    L(nt, tc.outputs["Generated"], mp.inputs["Vector"])
    env = N(nt, "ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(path, check_existing=True)
    env.interpolation = "Linear"
    L(nt, mp.outputs[0], env.inputs["Vector"])
    col = mix(nt, 1.0, env.outputs[0], tuple(tint), "MULTIPLY")
    bg = N(nt, "ShaderNodeBackground")
    L(nt, col, bg.inputs["Color"])
    bg.inputs["Strength"].default_value = strength
    L(nt, bg.outputs[0], out.inputs[0])
    bpy.context.scene.world = w
    el = math.degrees(math.asin(d[2]))
    print(f"[sky] {hdri}: sun elevation {el:.1f} deg, peak {peak:.0f}, azimuth set to {sun_azimuth}")
    return el


def camera(loc, look_xy, focal=40.0, shift=(0.0, 0.0), name="cam"):
    """Level camera (two-point perspective): horizontal axis toward look_xy; frame with lens shift."""
    cd = bpy.data.cameras.new(name)
    cd.lens = focal
    cd.sensor_width = 36.0
    cd.sensor_fit = "HORIZONTAL"
    cd.shift_x, cd.shift_y = shift
    cd.clip_start = 0.1
    cd.clip_end = 20000.0
    ob = bpy.data.objects.new(name, cd)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    yaw = math.atan2(look_xy[1] - loc[1], look_xy[0] - loc[0])
    ob.rotation_euler = (math.pi / 2, 0.0, yaw - math.pi / 2)
    bpy.context.scene.camera = ob
    return ob


# ================================================================================================ render setup

def setup_render(exposure=0.0, look="AgX - Medium High Contrast"):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    cy = sc.cycles
    cy.device = "CPU"
    if not ARGS.cpu:
        try:
            prefs = bpy.context.preferences.addons["cycles"].preferences
            for kind in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
                try:
                    prefs.compute_device_type = kind
                except TypeError:
                    continue
                prefs.get_devices()
                devs = [d for d in prefs.devices if d.type == kind]
                if devs:
                    for d in prefs.devices:
                        d.use = d.type == kind
                    cy.device = "GPU"
                    print(f"[render] GPU: {kind} {[d.name for d in devs]}")
                    break
        except Exception as e:  # noqa: BLE001
            print("[render] no GPU:", e)
    cy.samples = ARGS.samples
    cy.use_adaptive_sampling = True
    cy.adaptive_threshold = 0.02 if ARGS.preview else 0.01
    cy.use_denoising = True
    cy.denoiser = "OPENIMAGEDENOISE"
    try:
        cy.denoising_input_passes = "RGB_ALBEDO_NORMAL"
        cy.denoising_prefilter = "ACCURATE"
    except Exception:  # noqa: BLE001
        pass
    cy.max_bounces = 12
    cy.diffuse_bounces = 4
    cy.glossy_bounces = 4
    cy.transmission_bounces = 8
    cy.transparent_max_bounces = 48
    cy.volume_bounces = 0
    cy.sample_clamp_indirect = 8.0
    cy.sample_clamp_direct = 0.0
    cy.caustics_reflective = False
    cy.caustics_refractive = False
    cy.blur_glossy = 1.0
    try:
        cy.use_light_tree = True
    except AttributeError:
        pass
    sc.render.resolution_x, sc.render.resolution_y = ARGS.res
    sc.render.resolution_percentage = 100
    sc.render.film_transparent = False
    sc.render.filter_size = 1.2
    vs = sc.view_settings
    vs.view_transform = "AgX"
    try:
        vs.look = look
    except TypeError:
        vs.look = "None"
    vs.exposure = exposure
    sc.render.image_settings.file_format = "JPEG"
    sc.render.image_settings.quality = 94


# ================================================================================================ houses

HOUSES = {}


def house(n, title, kind):
    def deco(fn):
        HOUSES[n] = dict(fn=fn, title=title, type=kind)
        return fn
    return deco


def flat_lawn_site(B, size=400.0, mat=None, hole=None):
    """A flat ground plane for level sites, optionally with a rectangular hole (pool basins below grade)."""
    g = B.mb("ground", bevel=0.0)
    if hole is None:
        g.box(-size, size, -size, size, -0.3, 0.0, mat or "lawn_ground")
    else:
        slab_around(g, (-size, size, -size, size), hole, -0.3, 0.0, mat or "lawn_ground")
    return g



def lawn_mat(name="lawn_ground"):
    return M.ground(name, [("leafy_grass", 2.5, (0.42, 0.72, 0.28))], mask_scale=0.1)


def meadow_mat(name="meadow_ground", dry=False):
    if dry:
        return M.ground(name, [("dry_ground_01", 3.0, (1.0, 0.95, 0.85)), ("sparse_grass", 3.0, (0.95, 0.9, 0.7))], 0.12, 0.4, 0.65)
    return M.ground(name, [("sparse_grass", 3.0, (0.8, 0.85, 0.65)), ("leafy_grass", 2.5, (0.7, 0.8, 0.5))], 0.12, 0.4, 0.6)


def far_hills(B, cx, cy, r0, r1, height, mat, seed=3, a0=0.0, a1=2 * math.pi, base=0.0, na=160, nr=24):
    """A ring of hills far from the site (polar grid) to close the horizon."""
    A, R = np.meshgrid(np.linspace(a0, a1, na), np.linspace(r0, r1, nr))
    X, Y = cx + R * np.cos(A), cy + R * np.sin(A)
    t = np.clip((R - r0) / (0.35 * (r1 - r0)), 0, 1)
    Z = base + height * t * t * (0.55 + 0.45 * fbm(X, Y, (r1 - r0) * 0.6, 4, seed))
    B.mb("far_hills", bevel=0.0).grid(X, Y, Z, mat)


def treeline(B, kinds, pts, hrange=(9, 15)):
    """Specimen/background trees at pts (x, y, z) with random heights and variants."""
    if ARGS.noveg:
        return
    for i, p in enumerate(pts):
        k = kinds[i % len(kinds)]
        B.instance(k, (p[0], p[1]), p[2], yaw=B.rng.uniform(0, 6.28), height=B.rng.uniform(*hrange), variant=i)


def ring_points(rng, cx, cy, r0, r1, n, a0=0.0, a1=2 * math.pi):
    a = rng.uniform(a0, a1, n)
    r = np.sqrt(rng.uniform(r0 ** 2, r1 ** 2, n))
    return np.c_[cx + r * np.cos(a), cy + r * np.sin(a)]


def scatter_pts(rng, area, n, keep=None, zfn=None, min_d=0.0):
    x0, x1, y0, y1 = area
    x, y = rng.uniform(x0, x1, n), rng.uniform(y0, y1, n)
    if keep is not None:
        k = keep(x, y)
        x, y = x[k], y[k]
    z = zfn(x, y) if zfn else np.zeros_like(x)
    return np.c_[x, y, z]


def rounded_band(mb, outline, z0, z1, mat, n=8):
    """A slab edge with a fully rounded section (stadium profile) around a closed plan outline."""
    h = (z1 - z0) / 2
    zc = (z0 + z1) / 2
    rings = []
    for k in range(n + 1):
        th = -math.pi / 2 + math.pi * k / n
        o = offset(outline, h * math.cos(th))
        rings.append(np.c_[o, np.full(len(o), zc + h * math.sin(th))])
    mb.loft(rings, mat, closed=True, smooth=True)
    mb.fill(rings[-1], mat, True)
    mb.fill(rings[0], mat, False)

# ---------------------------------------------------------------------------------------------- 1 concrete
@house(1, "Casa Lineal", "Minimalist concrete residence")
def h01(B):
    M["lawn_ground"] = lawn_mat()
    S, W, F, G, I = B.mb("structure"), B.mb("walls"), B.mb("frames"), B.mb("glass"), B.mb("interior")
    # ground floor bar: 34 x 11 m, 3.6 m clear; first floor box 16 x 9 m cantilevering 5 m to the east
    L0, D0, H0 = 34.0, 11.0, 3.9
    x0, x1, y0, y1 = -L0 / 2, L0 / 2, -D0 / 2, D0 / 2
    S.box(x0 - 0.3, x1 + 0.3, y0 - 3.0, y1 + 0.3, H0 - 0.45, H0, "concrete_board")       # roof slab, 3 m overhang to the garden
    S.box(x0, x1, y0 - 3.0, y1, -0.35, 0.05, "concrete")                                 # podium slab
    # solid board-formed walls: north (street) side and the two ends
    W.box(x0, x1, y1 - 0.35, y1, 0.05, H0 - 0.45, "concrete_board")
    W.box(x0, x0 + 0.35, y0 + 1.5, y1, 0.05, H0 - 0.45, "concrete_board")
    W.box(x1 - 0.35, x1, y0 + 4.0, y1, 0.05, H0 - 0.45, "concrete_board")
    # a freestanding blade wall extending the west end into the garden
    W.box(x0 - 7.0, x0 + 0.35, y0 - 3.0, y0 - 2.65, -0.3, 2.6, "concrete_board")
    # garden facade: recessed full-height glass 1.0 m behind the column line
    gy = y0 + 1.0
    glazing(F, G, (x0 + 0.35, gy), (x1 - 8.0, gy), 0.05, H0 - 0.45, panel=2.6, slide=True)
    glazing(F, G, (x1 - 8.0, gy), (x1 - 8.0, y0 + 4.0), 0.05, H0 - 0.45, panel=1.5)
    # the east end: a covered terrace under the slab
    S.box(x1 - 8.0, x1 - 7.65, y0 + 4.0, y1 - 0.35, 0.05, H0 - 0.45, "concrete_board")
    # interiors behind the glass
    furnish(B, Frame2((x0 + 0.35, gy), 0.0), 11.0, D0 - 1.4, 0.05, H0 - 0.5, "living", B.rng)
    furnish(B, Frame2((x0 + 11.6, gy), 0.0), 6.5, D0 - 1.4, 0.05, H0 - 0.5, "kitchen", B.rng, back="int_walnut")
    furnish(B, Frame2((x0 + 18.3, gy), 0.0), 7.4, D0 - 1.4, 0.05, H0 - 0.5, "study", B.rng)
    for u in (0.4, 10.4):
        curtain(I, (x0 + 0.35 + u, gy + 0.15), (x0 + 1.1 + u, gy + 0.15), 0.08, H0 - 0.55)
    # upper box: 18 x 8.5 m, 3.3 m storey, cantilevers 6 m past the east end; a deep picture-window frame
    ux0, ux1, uy0, uy1, uz = 3.0, 23.0, -2.0, 6.5, H0
    S.box(ux0, ux1, uy0, uy1, uz, uz + 0.4, "concrete")
    S.box(ux0, ux1, uy0, uy1, uz + 3.3, uz + 3.75, "concrete")
    W.box(ux0, ux1, uy1 - 0.3, uy1, uz + 0.4, uz + 3.3, "concrete_board")
    W.box(ux0, ux0 + 0.3, uy0, uy1, uz + 0.4, uz + 3.3, "concrete_board")
    W.box(ux1 - 0.3, ux1, uy0, uy1, uz + 0.4, uz + 3.3, "concrete_board")
    # south face: concrete with one long 12 m window set in a projecting frame
    wx0, wx1 = ux0 + 5.0, ux1 - 1.2
    W.box(ux0, wx0, uy0, uy0 + 0.3, uz + 0.4, uz + 3.3, "concrete_board")
    W.box(wx1, ux1, uy0, uy0 + 0.3, uz + 0.4, uz + 3.3, "concrete_board")
    W.box(wx0, wx1, uy0, uy0 + 0.3, uz + 0.4, uz + 0.9, "concrete_board")
    W.box(wx0 - 0.25, wx1 + 0.25, uy0 - 0.7, uy0, uz + 0.65, uz + 0.9, "concrete")          # frame sill
    W.box(wx0 - 0.25, wx1 + 0.25, uy0 - 0.7, uy0, uz + 3.05, uz + 3.3, "concrete")          # frame head
    W.box(wx0 - 0.25, wx0, uy0 - 0.7, uy0, uz + 0.65, uz + 3.3, "concrete")
    W.box(wx1, wx1 + 0.25, uy0 - 0.7, uy0, uz + 0.65, uz + 3.3, "concrete")
    glazing(F, G, (wx0, uy0 + 0.1), (wx1, uy0 + 0.1), uz + 0.9, uz + 3.05, panel=3.0)
    furnish(B, Frame2((wx0, uy0 + 0.2), 0.0), wx1 - wx0, 7.5, uz + 0.4, 2.9, "bedroom", B.rng, art=False)
    curtain(I, (wx0 + 0.2, uy0 + 0.35), (wx0 + 2.2, uy0 + 0.35), uz + 0.95, uz + 3.0)
    # landscape: reflecting pool along the garden, gravel band, lawn, a stepping-stone path
    hole = (x0 + 2.0, x1 - 9.0, y0 - 7.5, y0 - 4.2)
    slab_around(S, (x0 - 0.5, x1 + 0.5, y0 - 8.6, y0 - 3.0), hole, -0.3, 0.05, "concrete")
    B.mb("pool", bevel=0.0).box(*hole, -0.45, -0.35, "int_dark")
    B.mb("water", bevel=0.0).box(*hole, -0.35, 0.03, "pool")
    gr = B.mb("gravel", bevel=0.0)
    gr.box(x0 - 3.0, x1 + 6.0, y0 - 10.5, y0 - 8.6, -0.3, 0.02, "gravel")
    for k in range(9):
        S.box(x1 - 6.5 + (k % 2) * 0.4, x1 - 5.0 + (k % 2) * 0.4, y0 - 11.0 - k * 1.3, y0 - 10.2 - k * 1.3, -0.3, 0.03, "concrete")
    flat_lawn_site(B, hole=(x0 - 0.5, x1 + 0.5, y0 - 8.6, y0 - 3.0))
    cam = (-17.0, -37.0, 1.6)
    B.grass("lawn", "lawn", lambda x, y: (y < y0 - 10.5) | (x > x1 + 6), lambda x, y: np.zeros_like(x),
            (-60, 60, -75, y0 - 10.5), 220.0, cam=cam, maxdist=24)
    # trees: one specimen tree by the pool, a screen of trees behind the house
    if not ARGS.noveg:
        B.instance("island_tree_01", (x1 + 2.5, y0 - 6.0), 0.0, yaw=1.2, height=7.5)
        for i, (tx, ty, th) in enumerate([(-30, 16, 11), (-20, 19, 13), (-8, 21, 12), (6, 20, 14), (18, 18, 12),
                                           (30, 15, 11), (40, 8, 10), (-38, 6, 9)]):
            B.instance("jacaranda_tree" if i % 3 == 0 else "island_tree_02", (tx, ty), 0.0, yaw=i * 1.7, height=th)
        pts = [(x, y0 - 9.6 + B.rng.uniform(-0.3, 0.3), 0) for x in np.arange(x0 - 2.5, x1 + 5.5, 0.9)]
        B.plants("borders", ["shrub_04", "shrub_03"], pts, height=0.5)
        pts = [(x0 - 7 + B.rng.uniform(0, 6.5), y0 - 2.2 + B.rng.uniform(-0.3, 1.5), 0) for _ in range(10)]
        B.plants("ferns", ["fern_02"], pts, height=0.6)
    B.finish()
    sky("kloofendal_48d_partly_cloudy_puresky", 215.0, 1.0)
    camera(cam, (3.0, 0.0), focal=35.0, shift=(0.0, 0.1))
    return dict(exposure=0.0)



# ---------------------------------------------------------------------------------------------- 2 hillside
def cut_terrain(natural, cuts):
    """Terrain with excavated pads: inside each (x0, x1, y0, y1, zcap) the ground is lowered to zcap."""
    def fn(x, y):
        z = natural(x, y)
        for x0, x1, y0, y1, zc in cuts:
            inside = (x > x0) & (x < x1) & (y > y0) & (y < y1)
            z = np.where(inside, np.minimum(z, zc), z)
        return z
    return fn


@house(2, "Terrace House on the Slope", "Modern hillside house")
def h02(B):
    def natural(x, y):
        z = np.where(y > -15, 0.3 * (y + 2), -3.9 + 0.12 * (y + 15))
        return z + 0.9 * fbm(x, y, 45, 3, 2) + 2.5 * (np.clip(np.abs(x) - 25, 0, None) / 40) ** 2
    cuts = [(-12.8, 4.3, -15.3, -8.7, -1.8), (-19.2, 17.2, -22.6, -15.4, -2.2), (-17.2, 15.2, -15.6, -6, -0.3), (-15.2, 13.2, -6.2, 6.2, -0.3), (-9.2, 13.2, -6.2, 12.2, 3.1),
            (-3.2, 9.2, 0, 18.2, 6.45)]
    zf = cut_terrain(natural, cuts)
    M["hill_ground"] = M.ground("hill_ground", [("sparse_grass", 3.0, (1.05, 0.98, 0.68)), ("dry_ground_01", 3.0, (1.0, 0.94, 0.8))], 0.1, 0.62, 0.78)
    heightfield(B, "terrain", zf, -90, 90, -70, 110, 0.6, "hill_ground")
    S, W, F, G, St = B.mb("structure"), B.mb("walls"), B.mb("frames"), B.mb("glass"), B.mb("stone")
    levels = [  # x0, x1, y_front_glass, y_back, floor z, roof overhang front
        (-15.0, 13.0, -5.5, 6.0, 0.0, -8.0),
        (-9.0, 13.0, 1.5, 12.0, 3.4, -1.0),
        (-3.0, 9.0, 9.5, 18.0, 6.8, 7.0),
    ]
    for k, (x0, x1, yg, yb, z, yo) in enumerate(levels):
        S.box(x0 - 0.4, x1 + 0.4, yo, yb, z + 3.0, z + 3.4, "plaster")                     # roof slab
        B.mb("soffit").box(x0 - 0.38, x1 + 0.38, yo + 0.02, yg, z + 2.98, z + 3.0, "soffit")
        S.box(x0, x1, yg - 0.6, yb, z - 0.3, z + 0.02, "concrete")                          # floor slab
        side = "stone_wall" if k == 0 else "plaster"
        W.box(x0, x0 + 0.45, yg - 0.6, yb, z - 0.3, z + 3.0, side)
        W.box(x1 - 0.45, x1, yg - 0.6, yb, z - 0.3, z + 3.0, "stone_wall" if k < 2 else "plaster")
        W.box(x0, x1, yb - 0.4, yb, z - 0.3, z + 3.0, "plaster")
        glazing(F, G, (x0 + 0.45, yg), (x1 - 0.45, yg), z + 0.02, z + 3.0, panel=2.4, slide=True)
        w = x1 - x0 - 0.9
        kinds = [["living", "kitchen"], ["living", "bedroom"], ["bedroom"]][k]
        n = len(kinds)
        for j, kd in enumerate(kinds):
            furnish(B, Frame2((x0 + 0.45 + w * j / n, yg), 0.0), w / n, yb - yg - 0.5, z + 0.02, 2.95, kd, B.rng,
                    ceiling=False)
        curtain(B.mb("interior"), (x0 + 0.6, yg + 0.2), (x0 + 2.0, yg + 0.2), z + 0.05, z + 2.95)
        # glass balustrade on the roof of the level below
        if k > 0:
            px0, px1, _, _, _, pyo = levels[k - 1]
            balustrade(F, G, (max(px0, x0 - 6) + 0.3, pyo + 0.25), (px1 + 0.1, pyo + 0.25), z, 1.05)
            B.mb("deck").box(px0 - 0.3, px1 + 0.3, pyo + 0.05, yg - 0.6, z - 0.02, z + 0.02, "deck")
    # stone flank walls following the excavation and the podium
    St.box(-17.0, -16.5, -15.4, -6.0, -6.0, 0.4, "stone_wall")
    St.box(14.6, 15.1, -15.4, -6.0, -6.0, 0.4, "stone_wall")
    St.box(-17.0, 15.1, -15.6, -15.1, -2.4, 0.4, "stone_wall")
    St.box(-19.0, 17.0, -22.6, -22.1, -7.5, -1.8, "stone_wall")
    St.box(-19.0, -18.5, -22.6, -15.4, -7.5, -1.8, "stone_wall")
    St.box(16.5, 17.0, -22.6, -15.4, -7.5, -1.8, "stone_wall")
    B.mb("garden", bevel=0.0).box(-18.5, 16.5, -22.1, -15.6, -2.6, -2.15, "hill_ground")
    St.box(-15.5, -15.0, -6.0, 6.0, -6.0, 3.45, "stone_wall")
    St.box(-9.5, -9.0, 6.0, 12.0, 2.0, 6.85, "stone_wall")
    St.box(-3.5, -3.0, 12.0, 18.0, 4.0, 10.2, "stone_wall")
    St.box(13.0, 13.5, 6.0, 18.0, 2.0, 6.85, "stone_wall")
    St.box(9.0, 9.5, 12.0, 18.2, 4.0, 10.2, "stone_wall")
    St.box(-3.0, 9.0, 12.0, 18.0, 4.0, 6.5, "stone_wall")
    # podium: paving, an infinity pool on the edge, coping
    pv = B.mb("paving", bevel=0.0)
    pv.box(-16.5, -12.5, -15.1, -6.0, -0.4, 0.02, "travertine")
    pv.box(-12.5, 4.0, -9.0, -6.0, -0.4, 0.02, "travertine")
    pv.box(4.0, 14.6, -15.1, -6.0, -0.4, 0.0, "gravel")
    pv.box(4.0, 4.3, -15.1, -9.0, -0.4, 0.12, "concrete")
    wt = pool(B.mb("pooltile", bevel=0.0), -12.5, 4.0, -15.0, -9.0, 0.02, 1.4, 0.0, "travertine", water_drop=0.02,
              wm=B.mb("water", bevel=0.0))
    del wt
    B.place("outdoor_set", (-14.5, -10.5), 0.02, 0.3)
    for i in range(3):
        B.place("lounge", (-11.0 + i * 1.3, -7.6), 0.02, math.pi)
    if not ARGS.noveg:
        pts = scatter_pts(B.rng, (4.5, 14.3, -14.8, -6.3), 70, None)
        B.plants("terrace_beds", ["shrub_02", "wild_rooibos_bush", "searsia_lucida"], pts, height=0.9, scale=(0.6, 1.3))
        treeline(B, ["island_tree_01"], [(9.5, -11.0, 0.0)], (5.5, 6.0))
        treeline(B, ["island_tree_01", "island_tree_02"], [(-12.0, -19.0, -2.15), (2.0, -18.5, -2.15), (12.0, -19.5, -2.15)], (5, 6.5))
        pts = scatter_pts(B.rng, (-18.3, 16.3, -21.9, -15.8), 120, None)
        pts[:, 2] = -2.15
        B.plants("garden_beds", ["shrub_02", "wild_rooibos_bush", "searsia_lucida"], pts, height=0.9, scale=(0.5, 1.3))
    # vegetation on the slope (off the house), trees framing, a grove behind
    house_box = lambda x, y: ~((x > -19.5) & (x < 17.5) & (y > -23) & (y < 19))
    if not ARGS.noveg:
        rng = B.rng
        pts = scatter_pts(rng, (-80, 80, -60, 100), 900, lambda x, y: house_box(x, y) & (np.hypot(x + 26, y + 44) > 6), zf)
        B.plants("shrubs", ["shrub_02", "searsia_lucida", "wild_rooibos_bush"], pts, height=1.4, scale=(0.5, 1.3))
        pts = scatter_pts(rng, (-70, 70, -40, 100), 70, lambda x, y: house_box(x, y) & ((np.abs(x) > 20) | (y > 22)), zf)
        treeline(B, ["island_tree_01", "island_tree_02", "island_tree_03"], pts, (5, 9))
        treeline(B, ["island_tree_02"], [(-20.0, -18.0, zf(np.array(-20.0), np.array(-18.0)) - 0.2),
                                        (19.0, -12.0, zf(np.array(19.0), np.array(-12.0)) - 0.2)], (6, 7.5))
    cam = (-21.0, -36.0, 3.2)
    B.grass("dry", "dry", house_box, zf, (-80, 70, -70, 90), 26.0, cam=cam, maxdist=45)
    M["far_ground"] = M.ground("far_ground", [("aerial_grass_rock", 30.0, (0.9, 0.9, 0.85))], haze=((0.62, 0.7, 0.8), 300, 2500, 0.65))
    far_hills(B, 0, 0, 110, 1800, 220, "far_ground", seed=5, base=-8)
    B.finish()
    sky("autumn_field_puresky", 225.0, 1.0)
    camera(cam, (1.0, 2.0), focal=35.0, shift=(0.0, 0.03))
    return dict(exposure=0.0)


# ---------------------------------------------------------------------------------------------- 3 glass pavilion
@house(3, "Meadow Pavilion", "Glass pavilion residence")
def h03(B):
    M["lawn_ground"] = lawn_mat()
    M["meadow_ground"] = meadow_mat()
    S, F, G, I = B.mb("structure"), B.mb("frames"), B.mb("glass"), B.mb("interior")
    fz, cz = 1.25, 4.55                      # floor finish, ceiling
    S.box(-13, 13, -6, 6, 0.85, fz, "steel_white")                        # floor plate with white steel fascia
    S.box(-13, 13, -6, 6, cz, cz + 0.5, "steel_white")                    # roof plate
    for x in (-12.0, -4.0, 4.0, 12.0):
        for y in (-6.13, 6.13):
            S.box(x - 0.1, x + 0.1, y - 0.12, y + 0.12, 0.0, cz + 0.5, "steel_white")
    gx, gy = 11.6, 4.6
    glazing(F, G, (-gx, -gy), (gx, -gy), fz, cz, panel=3.0, frame="steel_white", mull=(0.04, 0.1))
    glazing(F, G, (-gx, gy), (gx, gy), fz, cz, panel=3.0, frame="steel_white", mull=(0.04, 0.1))
    glazing(F, G, (-gx, -gy), (-gx, gy), fz, cz, panel=3.0, frame="steel_white", mull=(0.04, 0.1))
    glazing(F, G, (gx, -gy), (gx, gy), fz, cz, panel=3.0, frame="steel_white", mull=(0.04, 0.1))
    I.box(-13, 13, -6, 6, fz - 0.02, fz, "travertine")
    I.box(-12.95, 12.95, -5.95, 5.95, cz - 0.02, cz, "int_ceiling")
    # walnut core (kitchen, bath) free of the ceiling, a fireplace block
    I.box(-3.2, 3.2, -1.5, 1.8, fz, fz + 2.6, "int_walnut")
    I.box(-3.0, 3.0, -1.7, -1.5, fz, fz + 0.92, "int_stone")
    I.box(7.0, 9.0, 2.0, 3.8, fz, fz + 1.0, "concrete")
    for u in np.arange(-10.5, 11.0, 3.0):
        for v in (-3.2, 3.2):
            I.box(u - 0.07, u + 0.07, v - 0.07, v + 0.07, cz - 0.03, cz - 0.02, "downlight")
    furnish(B, Frame2((-gx, -gy), 0.0), 8.0, 3.6, fz, cz - fz, "living", B.rng, back=None, ceiling=False)
    furnish(B, Frame2((3.6, -gy), 0.0), 8.0, 3.4, fz, cz - fz, "bedroom", B.rng, back=None, ceiling=False, lights=False)
    B.place("dining", (-7.5, 2.8), fz, 0.0)
    for j in (-0.7, 0.7):
        for k in (-1, 1):
            B.place("chair", (-7.5 + j, 2.8 + 0.62 * k), fz, math.pi / 2 + math.pi / 2 * k + math.pi / 2)
    curtain(I, (gx - 3.5, -gy + 0.2), (gx - 0.1, -gy + 0.2), fz + 0.03, cz - 0.05)
    curtain(I, (gx - 0.2, -gy + 0.2), (gx - 0.2, 1.0), fz + 0.03, cz - 0.05)
    curtain(I, (-gx + 0.2, -gy + 0.2), (-gx + 1.0, -gy + 0.2), fz + 0.03, cz - 0.05)
    # entry terrace (travertine) and steps
    T = B.mb("terrace")
    T.box(-22, -12.9, -9.5, -2.5, 0.0, 0.62, "travertine")
    T.box(-22, -12.9, -10.3, -9.5, 0.0, 0.31, "travertine")
    T.box(-13.0, -12.0, -5.0, -2.6, 0.0, 0.94, "travertine")
    B.place("outdoor_set", (-18.0, -6.0), 0.62, 0.2)
    flat_lawn_site(B, mat="meadow_ground")
    lawn = B.mb("lawn", bevel=0.0)
    lawn.box(-26, 16, -14, 10, -0.3, 0.01, "lawn_ground")
    cam = (-25.0, -31.0, 1.45)
    near = lambda x, y: (x > -26) & (x < 16) & (y > -14) & (y < 10)
    B.grass("lawn", "lawn", lambda x, y: near(x, y) & ~((x > -22.2) & (x < -12.8) & (y > -10.4) & (y < -2.4)),
            lambda x, y: np.full_like(x, 0.01), (-26, 16, -14, 10), 110.0, cam=cam, maxdist=20)
    B.grass("meadow", "meadow", lambda x, y: ~near(x, y), lambda x, y: np.zeros_like(x), (-70, 60, -60, 50), 12.0,
            cam=cam, maxdist=30)
    if not ARGS.noveg:
        treeline(B, ["jacaranda_tree"], [(-6.0, 17.0, 0), (14.0, 21.0, 0)], (13, 16))
        rng = B.rng
        pts = np.c_[ring_points(rng, 0, 30, 0, 30, 40), np.zeros(40)]
        pts = pts[(pts[:, 1] > 14)]
        treeline(B, ["island_tree_01", "island_tree_02", "island_tree_03"], pts, (8, 14))
        treeline(B, ["island_tree_01"], [(22.0, -10.0, 0.0)], (7, 8))
        pts = scatter_pts(rng, (-30, 20, -16, 12), 60, lambda x, y: ~near(x, y) | (y > 8.5), None)
        B.plants("shrubs", ["shrub_02", "fern_02"], pts, height=0.9)
    B.finish()
    sky("kloofendal_48d_partly_cloudy_puresky", 220.0, 1.0)
    camera(cam, (-1.5, 0.0), focal=40.0, shift=(0.0, 0.1))
    return dict(exposure=0.1)


# ---------------------------------------------------------------------------------------------- 4 coastal
@house(4, "Dune House", "Coastal house")
def h04(B):
    def zf(x, y):
        s = np.clip((x - 4.0) / 30.0, 0, 1)
        s = s * s * (3 - 2 * s)
        dunes = 0.9 * fbm(x, y, 18, 3, 9) * (1 - s) + 0.25 * fbm(x, y, 6, 2, 4)
        return 4.0 - 5.2 * s + dunes * np.clip(1 - np.abs(np.clip(x, -16, 12) - x) * 0, 0, 1) - 0.02 * np.clip(x - 30, 0, None)
    def zsite(x, y):
        z = zf(x, y)
        pad = (x > -16) & (x < 15) & (y > -8.5) & (y < 10)
        return np.where(pad, np.minimum(z, 3.7), z)
    M["sand_ground"] = M.ground("sand_ground", [("coast_sand_01", 4.0, (1.08, 1.02, 0.94)), ("coast_sand_02", 4.0, (1.05, 1.0, 0.92))], 0.08)
    heightfield(B, "terrain", zsite, -120, 130, -150, 150, 0.7, "sand_ground")
    sea = B.mb("sea", bevel=0.0)
    sea.box(20, 6000, -6000, 6000, -2.0, 0.0, "sea")
    S, W, F, G, T = B.mb("structure"), B.mb("walls"), B.mb("frames"), B.mb("glass"), B.mb("timber")
    z0, z1 = 4.0, 7.4
    # lower level: white rendered plinth with a glazed corner to the sea
    S.box(-14, 6, -6, 8, z0 - 0.5, z0, "concrete")
    S.box(-14.4, 6.4, -6.4, 8.4, z1 - 0.4, z1, "plaster")
    W.box(-14, -13.6, -6, 8, z0, z1 - 0.4, "plaster")
    W.box(-14, -4.0, -6, -5.6, z0, z1 - 0.4, "plaster")
    W.box(-14, 6, 7.6, 8, z0, z1 - 0.4, "plaster")
    glazing(F, G, (-4.0, -5.8), (5.8, -5.8), z0, z1 - 0.4, panel=2.4, slide=True)
    glazing(F, G, (5.8, -5.8), (5.8, 7.6), z0, z1 - 0.4, panel=2.4, slide=True)
    furnish(B, Frame2((-4.0, -5.8), 0.0), 9.8, 8.0, z0, z1 - z0 - 0.4, "living", B.rng)
    # deck toward the sea on posts, glass balustrade, steps down to the boardwalk
    D = B.mb("deck", bevel=0.0)
    D.box(6, 15, -8, 8, z0 - 0.25, z0, "deck")
    for x in (8.0, 11.0, 14.5):
        for y in (-7.5, -2.5, 2.5, 7.5):
            S.box(x - 0.12, x + 0.12, y - 0.12, y + 0.12, -2.0, z0 - 0.25, "timber_grey")
    balustrade(F, G, (15.0, -8.0), (15.0, 8.0), z0, 1.05)
    balustrade(F, G, (6.0, -8.0), (13.0, -8.0), z0, 1.05)
    for k in range(10):
        D.box(13.0 + k * 0.0, 15.0, -8.0 - 0.3 * (k + 1) - 0.0, -8.0 - 0.3 * k, z0 - 0.25 - 0.3 * (k + 1), z0 - 0.3 * (k + 1), "deck")
    bw = lambda x: float(zf(np.array(x), np.array(-11.0)))
    for k in range(14):
        x = 15.0 + k * 1.2
        D.box(x, x + 1.2, -12.0, -10.5, bw(x) + 0.25, bw(x) + 0.32, "deck")
    # upper level: silvered-timber box cantilevering over the deck, timber fins over the sea-facing glass
    ux0, ux1, uy0, uy1 = -11.0, 11.0, -4.0, 6.0
    S.box(ux0, ux1, uy0, uy1, z1, z1 + 0.3, "concrete")
    S.box(ux0 - 0.3, ux1 + 0.3, uy0 - 0.3, uy1 + 0.3, z1 + 3.0, z1 + 3.35, "timber_grey")
    T.box(ux0, ux0 + 0.3, uy0, uy1, z1, z1 + 3.0, "timber_grey")
    T.box(ux0, ux1, uy1 - 0.3, uy1, z1, z1 + 3.0, "timber_grey")
    T.box(ux0, ux0 + 8.0, uy0, uy0 + 0.3, z1, z1 + 3.0, "timber_grey")
    glazing(F, G, (ux0 + 8.0, uy0 + 0.6), (ux1 - 0.3, uy0 + 0.6), z1 + 0.3, z1 + 3.0, panel=2.0)
    glazing(F, G, (ux1 - 0.6, uy0 + 0.6), (ux1 - 0.6, uy1 - 0.3), z1 + 0.3, z1 + 3.0, panel=2.0)
    for x in np.arange(ux0 + 8.2, ux1, 0.32):
        T.box(x, x + 0.06, uy0 - 0.02, uy0 + 0.16, z1 + 0.3, z1 + 3.0, "timber_grey")
    for y in np.arange(uy0 + 0.2, uy1, 0.32):
        T.box(ux1 - 0.16, ux1 + 0.02, y, y + 0.06, z1 + 0.3, z1 + 3.0, "timber_grey")
    furnish(B, Frame2((ux0 + 8.0, uy0 + 0.6), 0.0), 13.0, 9.0, z1 + 0.3, 2.7, "bedroom", B.rng)
    rng = B.rng
    pad = lambda x, y: ~((x > -16) & (x < 16) & (y > -13) & (y < 10))
    cam = (36.0, -29.0, float(zf(np.array(36.0), np.array(-29.0))) + 1.6)
    land = lambda x, y: pad(x, y) & (x < 19 + 5 * fbm(x, y, 20, 2, 1))
    B.grass("dune", "dune", land, zf, (-60, 30, -80, 40), 24.0, cam=cam, maxdist=35)
    if not ARGS.noveg:
        pts = scatter_pts(rng, (-60, 24, -70, 50), 2600, land, zf)
        B.plants("dune_grass", ["grass_medium_02"], pts, height=0.75, scale=(0.6, 1.3))
        pts = scatter_pts(rng, (-40, 16, -40, 40), 220, land, zf)
        B.plants("iceplant", ["crystalline_iceplant", "shrub_04"], pts, height=0.25, scale=(0.8, 1.6))
        pts = scatter_pts(rng, (-60, 10, -60, 60), 40, land, zf)
        B.plants("bushes", ["searsia_lucida", "shrub_02"], pts, height=1.5)
        pts = scatter_pts(rng, (24, 31, -45, 30), 10, lambda x, y: pad(x, y), zf)
        B.plants("rocks", ["boulder_01", "namaqualand_boulder_02"], pts, height=0.7, scale=(0.5, 1.4), sink=0.3)
    B.finish()
    sky("sunflowers_puresky", 235.0, 1.0)
    camera(cam, (0.0, 3.0), focal=35.0, shift=(0.0, 0.1))
    return dict(exposure=-0.1)


# ---------------------------------------------------------------------------------------------- 5 sculptural
def _rot_outline(o, ang, c=(0.0, 0.0)):
    ca, sa = math.cos(ang), math.sin(ang)
    p = np.asarray(o) - c
    return np.c_[p[:, 0] * ca - p[:, 1] * sa, p[:, 0] * sa + p[:, 1] * ca] + c


@house(5, "Casa Onda", "Sculptural residence")
def h05(B):
    """A single white concrete shell, 0.3 m thick, that rises and dips over a glass enclosure and finally bends
    down to the ground as its own east support."""
    M["lawn_ground"] = lawn_mat()
    S, W, F, G, I = B.mb("structure"), B.mb("walls"), B.mb("frames"), B.mb("glass"), B.mb("interior")
    sh = B.mb("shell", bevel=0.0)
    # profile of the shell (x, z): a wave, then a cubic bend into the ground
    xs = np.linspace(-15.0, 11.0, 80)
    zw = 4.65 + 1.15 * np.cos(2 * math.pi * (xs + 8.0) / 24.0)
    t = np.linspace(0, 1, 30)[1:]
    P0, P1, P2, P3 = np.array([11.0, zw[-1]]), np.array([13.6, zw[-1] + 0.75]), np.array([16.6, 3.2]), np.array([16.6, -0.2])
    bez = ((1 - t) ** 3)[:, None] * P0 + (3 * (1 - t) ** 2 * t)[:, None] * P1 + (3 * (1 - t) * t ** 2)[:, None] * P2 + (t ** 3)[:, None] * P3
    prof = np.r_[np.c_[xs, zw], bez]
    tang = np.gradient(prof, axis=0)
    tang /= np.linalg.norm(tang, axis=1, keepdims=True)
    nrm = np.c_[-tang[:, 1], tang[:, 0]]               # points up/out of the shell
    thick = 0.32
    nu, nv = len(prof), 25
    v = np.linspace(-1, 1, nv)
    s_along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(prof, axis=0), axis=1))]
    s_n = s_along / s_along[-1]
    half = 7.2 - 0.9 * s_n ** 6 - 1.2 * np.clip((0.06 - s_n) / 0.06, 0, 1) ** 2   # narrower toward the ends
    def surf(off):
        X = (prof[:, 0] + nrm[:, 0] * off)[:, None] + 0 * v[None]
        Z = (prof[:, 1] + nrm[:, 1] * off)[:, None] - 0.45 * (v[None] ** 4) * (1 - s_n[:, None] ** 3)
        Y = half[:, None] * v[None] * (1 + 0.02 * off)
        return X, Y, Z
    Xt, Yt, Zt = surf(0.0)
    Xb, Yb, Zb = surf(-thick)
    sh.grid(Xt.T, Yt.T, Zt.T, "white_shell")                               # top
    sh.grid(Xb.T[::-1], Yb.T[::-1], Zb.T[::-1], "white_shell")             # underside (flipped)
    for j in (0, nv - 1):                                                  # long edges
        top = np.c_[Xt[:, j], Yt[:, j], Zt[:, j]]
        bot = np.c_[Xb[:, j], Yb[:, j], Zb[:, j]]
        sh.loft([top, bot] if j == 0 else [bot, top], "white_shell", closed=False, smooth=True)
    for i in (0,):                                                         # west edge
        top = np.c_[Xt[i], Yt[i], Zt[i]]
        bot = np.c_[Xb[i], Yb[i], Zb[i]]
        sh.loft([bot, top], "white_shell", closed=False, smooth=True)
    # underside height at (x, y) for the glazing (wave part)
    def zbot(x, y):
        zz = np.interp(x, Xb[:, nv // 2], Zb[:, nv // 2])
        hh = np.interp(x, prof[:, 0], half)
        return zz - 0.45 * (np.clip(np.abs(y) / hh, 0, 1) ** 4)
    # floor plate and glazed enclosure following the shell
    S.prism(superellipse(-1.0, 0.0, 13.5, 6.6, 3.0, 96), -0.3, 0.3, "travertine")
    enc = superellipse(-0.8, 0.0, 10.6, 5.0, 4.5, 72)
    n = len(enc)
    for i in range(n):
        a, b = enc[i], enc[(i + 1) % n]
        za, zb = float(zbot(a[0], a[1])) - 0.02, float(zbot(b[0], b[1])) - 0.02
        G.quad([(a[0], a[1], 0.3), (b[0], b[1], 0.3), (b[0], b[1], zb), (a[0], a[1], za)], "glass")
        if i % 3 == 0:
            tt = b - a
            F.obox((a[0], a[1], (0.3 + za) / 2), (0.05, 0.12, za - 0.3), math.atan2(tt[1], tt[0]), "steel_white")
        tt = b - a
        F.obox(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, 0.33), (float(np.hypot(*tt)) + 0.02, 0.12, 0.06), math.atan2(tt[1], tt[0]), "steel_white")
    I.prism(offset(enc, -0.05), 0.3, 0.32, "oak_floor")
    # cores (walnut) rising to the shell, two slim columns under the west cantilever
    I.prism(superellipse(2.5, 1.6, 2.2, 1.5, 3.0, 32), 0.32, 3.1, "int_walnut")
    I.prism(superellipse(7.0, 1.0, 1.5, 1.8, 3.0, 32), 0.32, 3.0, "int_walnut")
    for (cx, cy) in [(-12.6, 4.6), (-12.6, -4.6)]:
        S.prism(superellipse(cx, cy, 0.11, 0.11, 2.0, 20), 0.3, float(zbot(cx, cy)) + 0.05, "steel_white", smooth=True)
    for (cx, cy) in [(-7, -2.4), (-3.5, -2.4), (0, -2.8), (-7, 2.4), (-3.5, 2.4), (5, -2.4)]:
        z = float(zbot(cx, cy))
        I.box(cx - 0.07, cx + 0.07, cy - 0.07, cy + 0.07, z - 0.01, z, "downlight")
    furnish(B, Frame2((-10.0, -4.4), 0.0), 8.5, 4.0, 0.32, 3.0, "living", B.rng, back=None, ceiling=False)
    furnish(B, Frame2((-1.0, -4.6), 0.0), 7.0, 3.6, 0.32, 2.6, "kitchen", B.rng, back=None, ceiling=False, lights=False)
    curtain(I, (6.0, -4.5), (9.6, -2.8), 0.33, 3.0)
    # terrace and a long pool that mirrors the shell
    T = B.mb("terrace", bevel=0.0)
    slab_around(T, (-16.0, 14.0, -12.5, -6.4), (-12.0, 9.0, -11.6, -8.4), -0.3, 0.04, "travertine")
    pool(B.mb("pooltile", bevel=0.0), -12.0, 9.0, -11.6, -8.4, 0.04, 1.3, 0.0, "travertine", water_drop=0.04,
         wm=B.mb("water", bevel=0.0))
    B.place("lounge", (11.0, -9.6), 0.04, math.radians(200))
    B.place("lounge", (12.4, -9.4), 0.04, math.radians(170))
    flat_lawn_site(B, mat="lawn_ground", hole=(-16.0, 14.0, -12.5, -6.4))
    cam = (-13.0, -33.0, 2.0)
    keep = lambda x, y: ~(((x > -16.2) & (x < 14.2) & (y > -12.7) & (y < -6.2)) | ((((x + 1) / 13.6) ** 2 + (y / 6.8) ** 2) < 1.0)
                          | ((x > 14) & (x < 18) & (np.abs(y) < 7)))
    B.grass("lawn", "lawn", keep, lambda x, y: np.zeros_like(x), (-50, 50, -60, 20), 150.0, cam=cam, maxdist=22)
    if not ARGS.noveg:
        rng = B.rng
        pts = np.c_[ring_points(rng, 0, 10, 26, 60, 70, math.radians(10), math.radians(170)), np.zeros(70)]
        treeline(B, ["island_tree_01", "island_tree_02", "island_tree_03", "jacaranda_tree"], pts, (8, 15))
        treeline(B, ["island_tree_01"], [(-22.0, -9.0, 0.0), (23.0, -4.0, 0.0)], (6.5, 8))
        pts = scatter_pts(rng, (-25, 30, 7, 16), 80, None)
        B.plants("beds", ["shrub_02", "fern_02", "shrub_03"], pts, height=0.8, scale=(0.6, 1.4))
    B.finish()
    sky("kloofendal_43d_clear_puresky", 215.0, 1.0)
    camera(cam, (1.5, 0.0), focal=38.0, shift=(0.0, 0.07))
    return dict(exposure=0.0)


# ---------------------------------------------------------------------------------------------- 6 courtyard
@house(6, "Court of the Jacaranda", "Courtyard house")
def h06(B):
    M["lawn_ground"] = lawn_mat()
    S, W, F, G, I, R = B.mb("structure"), B.mb("walls"), B.mb("frames"), B.mb("glass"), B.mb("interior"), B.mb("roof")
    o, c, e = 15.0, 8.0, 6.3          # outer half-size, court half-size (glass line), eave line
    zf, zr = 0.15, 3.75               # floor, ceiling
    # outer limestone walls and the floor
    for (x0, x1, y0, y1) in [(-o, o, -o, -o + 0.45), (-o, o, o - 0.45, o), (-o, -o + 0.45, -o, o), (o - 0.45, o, -o, o)]:
        W.box(x0, x1, y0, y1, 0.0, zr + 0.55, "limestone")
    for (x0, x1, y0, y1) in [(-o, o, -o, -c), (-o, o, c, o), (-o, -c, -c, c), (c, o, -c, c)]:
        S.box(x0, x1, y0, y1, -0.3, zf, "concrete")
    # roof: a ring slab with deep eaves into the court, timber soffit, slim zinc fascia
    for (x0, x1, y0, y1) in [(-o, o, -o, -e), (-o, o, e, o), (-o, -e, -e, e), (e, o, -e, e)]:
        R.box(x0, x1, y0, y1, zr, zr + 0.45, "plaster")
        B.mb("soffit").box(x0 + 0.01, x1 - 0.01, y0 + 0.01, y1 - 0.01, zr - 0.02, zr, "soffit")
    for (x0, x1, y0, y1) in [(-e - 0.05, e + 0.05, -e - 0.05, -e + 0.05), (-e - 0.05, e + 0.05, e - 0.05, e + 0.05),
                             (-e - 0.05, -e + 0.05, -e, e), (e - 0.05, e + 0.05, -e, e)]:
        R.box(x0, x1, y0, y1, zr - 0.05, zr + 0.5, "zinc")
    for t in np.arange(-e, e + 0.01, 2.1):
        for (x, y) in [(t, -e - 0.3), (t, e + 0.3), (-e - 0.3, t), (e + 0.3, t)]:
            S.box(x - 0.06, x + 0.06, y - 0.06, y + 0.06, zf, zr, "steel_dark")
    # glazed court walls (sliding)
    for (a, b) in [((-c, -c), (c, -c)), ((c, -c), (c, c)), ((c, c), (-c, c)), ((-c, c), (-c, -c))]:
        glazing(F, G, a, b, zf, zr, panel=2.6, slide=True)
    # rooms behind the glass
    furnish(B, Frame2((-c, c), 0.0), 2 * c, o - c - 0.5, zf, zr - zf, "living", B.rng, ceiling=False)
    furnish(B, Frame2((c, c), -math.pi / 2), 2 * c, o - c - 0.5, zf, zr - zf, "kitchen", B.rng, ceiling=False, back="int_walnut")
    furnish(B, Frame2((-c, -c), math.pi / 2), 2 * c, o - c - 0.5, zf, zr - zf, "bedroom", B.rng, ceiling=False)
    curtain(I, (c + 0.2, -c + 0.3), (c + 0.2, -c + 2.3), zf + 0.02, zr - 0.05)
    curtain(I, (-c + 0.3, c + 0.2), (-c + 1.8, c + 0.2), zf + 0.02, zr - 0.05)
    # court: travertine paving, a long still pool, a gravel bed with the tree, a low bench
    P = B.mb("paving", bevel=0.0)
    px0, px1, py0, py1 = -3.4, 1.6, -4.4, -0.6
    for (a0, a1, b0, b1) in [(-c - 2, c + 2, -c - 2, py0), (-c - 2, c + 2, py1, c + 2), (-c - 2, px0, py0, py1), (px1, c + 2, py0, py1)]:
        P.box(a0, a1, b0, b1, -0.2, zf - 0.02, "travertine")
    P.box(px0, px1, py0, py1, -0.5, -0.4, "int_dark")
    wt = B.mb("water", bevel=0.0)
    wt.box(px0, px1, py0, py1, -0.4, zf - 0.05, "pool")
    gr = B.mb("gravel", bevel=0.0)
    gr.box(0.8, 5.8, 0.8, 5.8, -0.2, zf - 0.005, "gravel")
    S.box(-5.0, -1.5, 3.2, 3.65, zf, zf + 0.45, "concrete")
    if not ARGS.noveg:
        B.instance("jacaranda_tree", (3.6, 3.6), zf, yaw=2.4, height=7.5)
        pts = scatter_pts(B.rng, (0.9, 5.7, 0.9, 5.7), 30, None, None)
        pts[:, 2] = zf
        B.plants("ferns", ["fern_02", "shrub_03"], pts, height=0.5)
        pts = np.array([(-3.4 + 0.5 * i, -0.45, zf) for i in range(11)])
        B.plants("pool_edge", ["shrub_04"], pts, height=0.25)
        rng = B.rng
        pts = np.c_[ring_points(rng, 0, 0, 22, 45, 40), np.zeros(40)]
        treeline(B, ["island_tree_01", "island_tree_02", "island_tree_03"], pts, (9, 14))
    flat_lawn_site(B, mat="lawn_ground", hole=(-c - 2, c + 2, -c - 2, c + 2))
    B.mb("court_base", bevel=0.0).box(-c - 2, c + 2, -c - 2, c + 2, -0.9, -0.6, "concrete")
    B.finish()
    sky("autumn_field_puresky", 210.0, 1.0)
    camera((-5.7, -5.9, 1.5), (4.0, 2.2), focal=35.0, shift=(0.0, 0.05))
    return dict(exposure=0.15)



# ---------------------------------------------------------------------------------------------- 7 cantilever
@house(7, "Long Span House", "Cantilevered residence")
def h07(B):
    M["lawn_ground"] = lawn_mat()
    zf = lambda x, y: 0.05 * y + 0.25 * fbm(x, y, 30, 2, 7) * np.clip((np.abs(x) + np.abs(y)) / 30 - 0.5, 0, 1)
    def site(x, y):
        z = zf(x, y)
        pad = (x > -13) & (x < 23) & (y > -11) & (y < 7)
        z = np.where(pad, np.minimum(z, -0.05), z)
        basin = (x > 9.0) & (x < 21.5) & (y > -9.5) & (y < -1.0)
        return np.where(basin, -1.8, z)
    heightfield(B, "terrain", site, -150, 150, -120, 200, 0.8, "lawn_ground")
    S, W, F, G, T = B.mb("structure"), B.mb("walls"), B.mb("frames"), B.mb("glass"), B.mb("timber")
    # ground pavilion 16 x 10 m, fully glazed; a concrete core and a blade wall carry the box above
    S.box(-8.4, 8.4, -5.4, 5.4, -0.4, 0.05, "concrete")
    S.box(-8.6, 8.6, -5.6, 5.6, 3.35, 3.7, "concrete")
    glazing(F, G, (-8.0, -5.0), (8.0, -5.0), 0.05, 3.35, panel=2.0, slide=True)
    glazing(F, G, (8.0, -5.0), (8.0, 5.0), 0.05, 3.35, panel=2.0)
    glazing(F, G, (-8.0, -5.0), (-8.0, 5.0), 0.05, 3.35, panel=2.0)
    W.box(-3.0, 1.0, 0.0, 3.6, 0.05, 3.35, "concrete_board")             # core
    W.box(4.4, 5.0, -4.2, 4.2, 0.05, 3.35, "concrete_board")             # blade wall under the box's support line
    furnish(B, Frame2((-8.0, -5.0), 0.0), 7.0, 4.8, 0.05, 3.3, "living", B.rng, back=None)
    furnish(B, Frame2((-1.0, -5.0), 0.0), 5.4, 4.6, 0.05, 3.3, "kitchen", B.rng, back=None, ceiling=False)
    # the box: 26 x 8 x 3.6 m, storey-deep walls acting as trusses, cantilevering 12 m east of the blade wall
    bx0, bx1, by0, by1, bz0, bz1 = -9.0, 17.0, -4.0, 4.0, 3.7, 7.4
    S.box(bx0, bx1, by0, by1, bz0, bz0 + 0.35, "timber_black")
    S.box(bx0, bx1, by0, by1, bz1 - 0.35, bz1, "timber_black")
    T.box(bx0, bx0 + 0.35, by0, by1, bz0, bz1, "timber_black")
    T.box(bx0, bx1, by1 - 0.35, by1, bz0, bz1, "timber_black")
    # south face: a 15 m ribbon window in a deep reveal; the cantilever end fully glazed
    rx0, rx1, rz0, rz1 = -1.0, 14.6, bz0 + 0.95, bz1 - 0.55
    T.box(bx0, rx0, by0, by0 + 0.35, bz0, bz1, "timber_black")
    T.box(rx1, bx1, by0, by0 + 0.35, bz0, bz1, "timber_black")
    T.box(rx0, rx1, by0, by0 + 0.35, bz0, rz0, "timber_black")
    T.box(rx0, rx1, by0, by0 + 0.35, rz1, bz1, "timber_black")
    glazing(F, G, (rx0, by0 + 0.3), (rx1, by0 + 0.3), rz0, rz1, panel=2.6)
    T.box(bx1 - 0.6, bx1, by0, by0 + 0.6, bz0, bz1, "timber_black")
    T.box(bx1 - 0.6, bx1, by1 - 0.6, by1, bz0, bz1, "timber_black")
    glazing(F, G, (bx1 - 0.55, by0 + 0.6), (bx1 - 0.55, by1 - 0.6), bz0 + 0.35, bz1 - 0.35, panel=2.3)
    B.mb("soffit").box(5.0, bx1, by0 + 0.01, by1 - 0.01, bz0 - 0.02, bz0, "soffit")
    I = B.mb("interior")
    I.box(bx0 + 0.4, bx1 - 0.6, by0 + 0.4, by1 - 0.4, bz0 + 0.35, bz0 + 0.37, "oak_floor")
    I.box(bx0 + 0.4, bx1 - 0.6, by0 + 0.4, by1 - 0.4, bz1 - 0.37, bz1 - 0.35, "int_ceiling")
    furnish(B, Frame2((rx0, by0 + 0.4), 0.0), rx1 - rx0, 7.0, bz0 + 0.37, 2.95, "living", B.rng, back="int_walnut",
            ceiling=False)
    curtain(I, (rx0 + 0.3, by0 + 0.6), (rx0 + 2.4, by0 + 0.6), rz0 + 0.02, rz1 - 0.02)
    # terrace, pool beneath the cantilever, steps
    P = B.mb("paving", bevel=0.0)
    P.box(-12.5, 9.5, -10.5, -5.4, -0.4, 0.04, "travertine")
    slab_around(P, (9.5, 22.5, -10.5, 6.5), (9.5, 21.0, -9.0, -1.5), -0.4, 0.04, "travertine")
    P.box(8.4, 9.5, -5.4, 6.5, -0.4, 0.04, "travertine")
    pool(B.mb("pooltile", bevel=0.0), 9.5, 21.0, -9.0, -1.5, 0.04, 1.4, 0.0, "travertine", water_drop=0.06,
         wm=B.mb("water", bevel=0.0))
    B.place("lounge", (-6.0, -8.0), 0.04, math.radians(200))
    B.place("lounge", (-4.4, -8.3), 0.04, math.radians(170))
    B.place("planter", (-10.5, -9.5), 0.04, 0.0)
    cam = (27.0, -26.0, 1.65)
    keep = lambda x, y: ~((x > -13) & (x < 23) & (y > -11) & (y < 7))
    B.grass("lawn", "lawn", keep, zf, (-40, 60, -60, 30), 220.0, cam=cam, maxdist=24)
    if not ARGS.noveg:
        rng = B.rng
        pts = np.c_[ring_points(rng, 5, 10, 22, 70, 60, math.radians(20), math.radians(175)), np.zeros(60)]
        pts[:, 2] = zf(pts[:, 0], pts[:, 1])
        treeline(B, ["island_tree_01", "island_tree_02", "island_tree_03", "jacaranda_tree"], pts, (8, 15))
        treeline(B, ["island_tree_02"], [(-18.0, -6.0, zf(np.array(-18.0), np.array(-6.0)))], (6, 7))
        pts = np.array([(x, -11.2, 0.0) for x in np.arange(-12, 22, 0.7)])
        B.plants("hedge", ["shrub_02"], pts, height=0.7, scale=(0.8, 1.0))
    B.finish()
    sky("kloofendal_48d_partly_cloudy_puresky", 200.0, 1.0)
    camera(cam, (3.0, 1.0), focal=35.0, shift=(0.0, 0.12))
    return dict(exposure=0.0)


# ---------------------------------------------------------------------------------------------- 8 earth-sheltered
@house(8, "Hill House", "House integrated into the landscape (earth-sheltered, green roof)")
def h08(B):
    R, C = 32.0, (0.0, 32.0)
    HW = 15.0                       # half-width of the facade arc
    ROOF = 4.35

    def fy(x):
        return C[1] - np.sqrt(np.maximum(R * R - x * x, 0))

    def surface(x, y):
        """The visible ground: court and meadow in front, the planted roof and the hill behind."""
        r = np.hypot(x - C[0], y - C[1])
        t = R - r                                   # > 0 behind the facade
        front = 0.045 * np.minimum(y, 0) + 0.02 * np.maximum(y, 0)
        cw = np.clip((t + 11.0) / 2.5, 0, 1) * np.clip((HW + 2.5 - np.abs(x)) / 2.5, 0, 1) * (t < 0.5)
        front = front + (np.maximum(front, -0.02) - front) * cw
        roof = ROOF + 0.12 + 0.13 * np.maximum(t, 0) + 0.6 * fbm(x, y, 25, 3, 8) * np.clip(t / 12, 0, 1)
        w = np.where(t >= 0, 1.0, np.where(np.abs(x) > HW + 0.2, np.clip(1 + t / 10.0, 0, 1), 0.0))
        w = w * w * (3 - 2 * w)
        z = front + (roof - front) * w
        z += 0.4 * fbm(x, y, 18, 2, 3) * np.clip((np.abs(x) - 20) / 10, 0, 1)
        return z

    def zf(x, y):
        """Terrain mesh: as the surface, but dug out under the house (the roof meadow is its own mesh)."""
        t = R - np.hypot(x - C[0], y - C[1])
        inside = (np.abs(x) < HW + 0.25) & (t > -0.3) & (t < 10.0)
        return np.where(inside, -0.5, surface(x, y))
    M["meadow_ground"] = meadow_mat()
    heightfield(B, "terrain", zf, -110, 110, -90, 150, 0.4, "meadow_ground")
    # the planted roof: soil from just behind the fascia back to where the hill takes over
    xr = np.linspace(-HW - 0.35, HW + 0.35, 120)
    sr = np.linspace(0.0, 1.0, 40)
    Xr = np.repeat(xr[None], len(sr), 0)
    Yr = fy(np.minimum(np.abs(Xr), HW))[None, :][0] + 0.1 + sr[:, None] * 10.8
    Zr = surface(Xr, Yr) + 0.02
    B.mb("roof_meadow", bevel=0.0).grid(Xr, Yr, Zr, "meadow_ground")
    S, W, F, G, I = B.mb("structure"), B.mb("walls"), B.mb("frames"), B.mb("glass"), B.mb("interior")
    angs = np.linspace(-math.asin(HW / R), math.asin(HW / R), 41)
    ring = lambda rr: np.c_[C[0] + rr * np.sin(angs), C[1] - rr * np.cos(angs)]
    # roof: a curved concrete slab with a deep overhang and a crisp fascia; the soil sits behind the fascia
    a_out, a_in = ring(R + 1.5), ring(R - 1.0)
    for i in range(len(angs) - 1):
        quad = np.array([a_out[i], a_out[i + 1], a_in[i + 1], a_in[i]])
        S.prism(quad, 3.65, ROOF + 0.05, "concrete")
    B.mb("soffit").loft([np.c_[a_out, np.full(len(angs), 3.64)], np.c_[ring(R - 0.2), np.full(len(angs), 3.64)]],
                        "soffit", closed=False, smooth=False)
    # glazing between concrete fins
    g = ring(R - 0.2)
    for i in range(len(angs) - 1):
        a, b = g[i], g[i + 1]
        G.quad([(a[0], a[1], 0.1), (b[0], b[1], 0.1), (b[0], b[1], 3.64), (a[0], a[1], 3.64)], "glass")
    for i in range(0, len(angs), 4):
        t = g[min(i + 1, len(g) - 1)] - g[max(i - 1, 0)]
        n = np.array([t[1], -t[0]]) / np.hypot(*t)
        c = g[i] - n * 0.2
        W.obox((c[0], c[1], 1.87), (0.3, 0.9, 3.55), math.atan2(t[1], t[0]), "concrete")
    for zz in (0.1, 3.58):
        for i in range(len(angs) - 1):
            a, b = g[i], g[i + 1]
            t = b - a
            F.obox(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, zz + 0.03), (float(np.hypot(*t)) + 0.01, 0.12, 0.06),
                   math.atan2(t[1], t[0]), "steel_dark")
    for i in range(0, len(angs) - 1, 2):
        a = g[i]
        t = g[i + 1] - g[i]
        F.obox((a[0], a[1], 1.87), (0.05, 0.1, 3.5), math.atan2(t[1], t[0]), "steel_dark")
    # floor, interior back wall (concrete), rooms along the arc
    S.prism(np.r_[ring(R + 0.0), ring(R - 9.0)[::-1]], -0.3, 0.1, "concrete")
    I.loft([np.c_[ring(R - 9.0), np.full(len(angs), 0.1)], np.c_[ring(R - 9.0), np.full(len(angs), 3.64)]],
           "int_walnut", closed=False, smooth=False)
    I.prism(np.r_[ring(R - 0.25), ring(R - 9.0)[::-1]], 3.6, 3.64, "int_ceiling")
    for k, (a0, kind) in enumerate([(-0.42, "bedroom"), (-0.18, "living"), (0.07, "kitchen"), (0.27, "living")]):
        p0 = (C[0] + (R - 0.35) * math.sin(a0), C[1] - (R - 0.35) * math.cos(a0))
        furnish(B, Frame2(p0, a0), 7.0, 6.5, 0.1, 3.5, kind, B.rng, back=None, ceiling=False, lights=True)
    for a0 in np.linspace(-0.4, 0.4, 7):
        p = (C[0] + (R - 4.5) * math.sin(a0), C[1] - (R - 4.5) * math.cos(a0))
        I.box(p[0] - 0.07, p[0] + 0.07, p[1] - 0.07, p[1] + 0.07, 3.59, 3.6, "downlight")
    # wing walls: battered concrete retaining walls holding the berms at both ends of the facade
    for sgn in (-1, 1):
        x = sgn * (HW + 0.35)
        y1 = float(fy(np.array(HW))) + 0.5
        y0 = y1 - 10.0
        v = [(x - 0.2, y0, -0.4), (x + 0.2, y0, -0.4), (x + 0.2, y1, -0.4), (x - 0.2, y1, -0.4),
             (x - 0.2, y0, 0.25), (x + 0.2, y0, 0.25), (x + 0.2, y1, ROOF + 0.1), (x - 0.2, y1, ROOF + 0.1)]
        W.add(v, BOX_F, "concrete_board")
    # court: gravel with stepping slabs, a low concrete bench, a light well rising from the roof meadow
    P = B.mb("paving", bevel=0.0)
    court = np.r_[ring(R + 9.0), ring(R + 1.6)[::-1]]
    P.prism(court, -0.3, 0.0, "gravel")
    for k in range(8):
        a0 = -0.05 + 0.0 * k
        r0 = R + 2.0 + k * 1.0
        p = (C[0] + r0 * math.sin(a0), C[1] - r0 * math.cos(a0))
        P.obox((p[0], p[1], 0.02), (1.6, 0.6, 0.08), a0, "concrete")
    S.prism(superellipse(7.0, 16.0, 1.3, 1.3, 2.0, 32), ROOF - 0.5, ROOF + 1.7, "concrete", smooth=True)
    G.fill(np.c_[superellipse(7.0, 16.0, 1.15, 1.15, 2.0, 32), np.full(32, ROOF + 1.68)], "glass_dark")
    cam = (10.0, -31.0, float(zf(np.array(10.0), np.array(-31.0))) + 3.2)
    rr = lambda x, y: np.hypot(x - C[0], y - C[1])
    keep = lambda x, y: ~((np.abs(x) < HW + 0.6) & (rr(x, y) < R + 9.2) & (rr(x, y) > R - 0.6))
    B.grass("meadow", "meadow", keep, surface, (-60, 60, -50, 60), 40.0, cam=cam, maxdist=40)
    if not ARGS.noveg:
        rng = B.rng
        pts = scatter_pts(rng, (-45, 45, -40, 50), 1400, keep, surface)
        B.plants("flowers", ["flower_ursinia", "dandelion_01", "flower_gazania"], pts, height=0.3, scale=(0.6, 1.4))
        pts = scatter_pts(rng, (-60, 60, -30, 70), 110, lambda x, y: keep(x, y) & ((np.abs(x) > 20) | (y > 14)), surface)
        B.plants("bushes", ["shrub_02", "searsia_lucida"], pts, height=1.2, scale=(0.5, 1.4))
        pts = scatter_pts(rng, (-80, 80, 20, 110), 26, lambda x, y: np.abs(x) > 18, surface)
        treeline(B, ["island_tree_01", "island_tree_02", "island_tree_03"], pts, (7, 13))
    M["far_ground"] = M.ground("far_ground", [("aerial_grass_rock", 30.0, (0.85, 0.9, 0.8))], haze=((0.62, 0.7, 0.8), 300, 2500, 0.6))
    far_hills(B, 0, 0, 115, 2000, 160, "far_ground", seed=11, base=-3)
    B.finish()
    sky("sunflowers_puresky", 205.0, 1.0)
    camera(cam, (0.0, 4.0), focal=35.0, shift=(0.0, 0.06))
    return dict(exposure=0.0)


# ---------------------------------------------------------------------------------------------- 9 forest
@house(9, "House among the Firs", "Timber-and-concrete forest house")
def h09(B):
    zf = lambda x, y: 0.09 * y + 0.7 * fbm(x, y, 22, 3, 5)
    def site(x, y):
        z = zf(x, y)
        pad = (x > -11) & (x < 9) & (y > -4.5) & (y < 5.5)
        return np.where(pad, np.minimum(z, -0.3), z)
    M["forest_ground"] = M.ground("forest_ground", [("forest_leaves_04", 3.0, (0.62, 0.55, 0.45)), ("forest_ground_04", 3.0, (0.75, 0.75, 0.62))], 0.1)
    heightfield(B, "terrain", site, -120, 120, -100, 140, 0.6, "forest_ground")
    S, W, F, G, T = B.mb("structure"), B.mb("walls"), B.mb("frames"), B.mb("glass"), B.mb("timber")
    # board-formed concrete base storey (partly sunk), timber volume above with a mono-pitch zinc roof
    W.box(-10.0, 8.0, -4.0, 5.0, -2.0, 1.0, "concrete_board")
    zf1, zc1 = 1.0, 4.3
    ux0, ux1, uy0, uy1 = -12.0, 11.0, -4.6, 5.6
    S.box(ux0, ux1, uy0, uy1, zf1, zf1 + 0.35, "concrete")
    def roofz(y):
        return 4.75 + (y - uy0) / (uy1 - uy0) * 1.6
    rx = [ux0 - 0.5, ux1 + 0.5]
    ry = [uy0 - 0.6, uy1 + 0.4]
    v = [(rx[0], ry[0], roofz(ry[0])), (rx[1], ry[0], roofz(ry[0])), (rx[1], ry[1], roofz(ry[1])), (rx[0], ry[1], roofz(ry[1]))]
    S.add(v + [(p[0], p[1], p[2] + 0.3) for p in v], BOX_F, "zinc")
    # cedar battens over a dark membrane on the solid faces; glazing on the south and the east end
    def batten_wall(p0, p1, z0, z1top, out):
        p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
        d = p1 - p0
        Lg = float(np.hypot(*d))
        t = d / Lg
        nrm = -np.asarray(out, float)              # inward
        W.obox(((p0[0] + p1[0]) / 2 + nrm[0] * 0.05, (p0[1] + p1[1]) / 2 + nrm[1] * 0.05, (z0 + z1top(0.5)) / 2),
               (Lg, 0.1, z1top(0.5) - z0), math.atan2(t[1], t[0]), "int_dark")
        for s in np.arange(0.04, Lg, 0.11):
            c = p0 + t * s - nrm * 0.03
            T.obox((c[0], c[1], (z0 + z1top(s / Lg)) / 2), (0.045, 0.06, z1top(s / Lg) - z0), math.atan2(t[1], t[0]), "cedar")
    batten_wall((ux0, uy0), (2.0, uy0), zf1, lambda f: roofz(uy0), (0, -1))
    batten_wall((ux0, uy1), (ux1, uy1), zf1, lambda f: roofz(uy1), (0, 1))
    batten_wall((ux0, uy0), (ux0, uy1), zf1, lambda f: roofz(uy0 + f * (uy1 - uy0)), (-1, 0))
    glazing(F, G, (2.0, uy0 + 0.1), (ux1 - 0.1, uy0 + 0.1), zf1 + 0.35, roofz(uy0) - 0.05, panel=1.8)
    glazing(F, G, (ux1 - 0.1, uy0 + 0.1), (ux1 - 0.1, uy1), zf1 + 0.35, roofz(uy0) - 0.05, panel=1.8)
    I = B.mb("interior")
    I.box(2.0, ux1 - 0.2, uy0 + 0.2, uy1 - 0.2, roofz(uy0) - 0.08, roofz(uy0) - 0.05, "soffit")
    furnish(B, Frame2((2.0, uy0 + 0.1), 0.0), 9.0, 9.5, zf1 + 0.35, roofz(uy0) - zf1 - 0.45, "living", B.rng,
            back="int_walnut", ceiling=False)
    curtain(I, (2.2, uy0 + 0.3), (3.6, uy0 + 0.3), zf1 + 0.37, roofz(uy0) - 0.1)
    # chimney, deck and stair
    W.box(-7.5, -5.9, uy1 - 0.2, uy1 + 1.2, -1.0, 8.0, "concrete_board")
    D = B.mb("deck", bevel=0.0)
    D.box(ux1, ux1 + 4.0, -4.0, 3.0, zf1 + 0.1, zf1 + 0.35, "deck")
    for x in (ux1 + 3.7,):
        for y in (-3.7, 2.7):
            S.box(x - 0.1, x + 0.1, y - 0.1, y + 0.1, -2.0, zf1 + 0.1, "steel_dark")
    for k in range(5):
        D.box(ux1 + 0.6, ux1 + 2.0, -4.0 - 0.3 * (k + 1), -4.0 - 0.3 * k, zf1 + 0.1 - 0.25 * (k + 1), zf1 + 0.35 - 0.25 * (k + 1), "deck")
    F.bar((ux1 + 4.0, -4.0, zf1 + 1.35), (ux1 + 4.0, 3.0, zf1 + 1.35), 0.04, 0.04, "steel_dark")
    for y in np.arange(-4.0, 3.01, 1.0):
        F.box(ux1 + 3.98, ux1 + 4.02, y - 0.015, y + 0.015, zf1 + 0.35, zf1 + 1.35, "steel_dark")
    G.quad([(ux1 + 4.0, -4.0, zf1 + 0.35), (ux1 + 4.0, 3.0, zf1 + 0.35), (ux1 + 4.0, 3.0, zf1 + 1.33),
            (ux1 + 4.0, -4.0, zf1 + 1.33)], "glass_balustrade")
    cam = (26.0, -23.0, float(zf(np.array(26.0), np.array(-23.0))) + 1.6)
    if not ARGS.noveg:
        rng = B.rng
        house_zone = lambda x, y: ~((x > -16) & (x < 18) & (y > -9) & (y < 10))
        view_gap = lambda x, y: ~((np.abs((y + 23) - (x - 26) * (23 / -26.0)) < 6) & (x > 0) & (x < 30))
        pts = scatter_pts(rng, (-90, 90, -60, 110), 260, lambda x, y: house_zone(x, y) & view_gap(x, y) & (np.hypot(x - 26, y + 23) > 7), zf)
        B.plants("firs", ["fir_tree_01"], pts, height=None, scale=(0.7, 1.1), sink=0.2)
        pts = scatter_pts(rng, (-50, 50, -40, 50), 40, lambda x, y: house_zone(x, y) & (np.hypot(x - 26, y + 23) > 5), zf)
        B.plants("saplings", ["fir_sapling", "pine_sapling_small"], pts, height=3.0, scale=(0.5, 1.4))
        pts = scatter_pts(rng, (-30, 45, -45, 30), 900, lambda x, y: house_zone(x, y), zf)
        B.plants("ferns", ["fern_02"], pts[:120], height=0.4, scale=(0.6, 1.2))
        B.plants("forest_grass", ["grass_medium_02", "shrub_03"], pts[120:], height=0.45, scale=(0.6, 1.3))
        near = scatter_pts(rng, (-40, 50, -50, 30), 30, lambda x, y: house_zone(x, y) & view_gap(x, y) & (np.hypot(x - 26, y + 23) > 6) & (np.hypot(x - 26, y + 23) < 26), zf)
        B.plants("firs_near", ["fir_tree_01"], near, scale=(0.6, 0.9), sink=0.2)
        pts = scatter_pts(rng, (-30, 45, -45, 30), 300, lambda x, y: house_zone(x, y), zf)
        B.plants("moss", ["moss_01", "shrub_03"], pts, height=0.25, scale=(0.6, 1.6))
        pts = scatter_pts(rng, (-30, 40, -40, 30), 30, lambda x, y: house_zone(x, y), zf)
        B.plants("rocks", ["rock_moss_set_01", "boulder_01"], pts, height=0.8, scale=(0.4, 1.4), sink=0.2)
    B.grass("forest_floor", "meadow", lambda x, y: ~((x > -14) & (x < 16) & (y > -7) & (y < 8)), zf, (-20, 50, -50, 20), 10.0,
            cam=cam, maxdist=25)
    B.finish()
    sky("kloofendal_38d_partly_cloudy_puresky", 150.0, 1.0)
    camera(cam, (0.0, 0.5), focal=35.0, shift=(0.0, 0.14))
    return dict(exposure=0.2)


# ---------------------------------------------------------------------------------------------- 10 desert
@house(10, "Wall House in the Desert", "Desert house (rammed earth)")
def h10(B):
    zf = lambda x, y: 0.35 * fbm(x, y, 25, 3, 13) + 0.002 * y
    M["desert_ground"] = M.ground("desert_ground", [("dry_ground_rocks", 3.0, (1.08, 0.95, 0.82)), ("red_sand", 4.0, (1.1, 1.0, 0.9))], 0.08, 0.4, 0.65)
    def site(x, y):
        z = zf(x, y)
        pad = (x > -18) & (x < 18) & (y > -16) & (y < 10)
        z = np.where(pad, np.minimum(z, -0.05), z)
        basin = (x > -12.5) & (x < 8.5) & (y > -13.1) & (y < -9.1)
        return np.where(basin, -1.8, z)
    heightfield(B, "terrain", site, -150, 150, -120, 220, 0.8, "desert_ground")
    S, W, F, G, I = B.mb("structure"), B.mb("walls"), B.mb("frames"), B.mb("glass"), B.mb("interior")
    S.box(-16.0, 16.0, -6.0, 8.0, -0.4, 0.1, "concrete")
    # parallel rammed-earth walls (0.6 m), some running out into the landscape as garden walls
    walls = [(-16.0, -12.0, 9.0, 3.9), (-7.5, -6.0, 8.0, 3.9), (0.5, -9.5, 8.0, 3.9), (8.5, -6.0, 8.0, 3.9),
             (16.0, -14.0, 9.0, 3.9)]
    for x, y0, y1, h in walls:
        W.box(x - 0.3, x + 0.3, y0, y1, -0.3, h, "rammed")
    W.box(-16.0, 16.0, 7.4, 8.0, -0.3, 3.9, "rammed")
    # thin roof plates with deep south overhangs and a dark steel fascia
    for (x0, x1, yo, h) in [(-16.3, -7.2, -6.0, 3.6), (-7.2, 0.8, -8.0, 4.4), (0.8, 8.8, -6.0, 3.6), (8.8, 16.3, -4.5, 3.6)]:
        S.box(x0, x1, yo, 8.0, h, h + 0.32, "plaster_warm")
        F.box(x0, x1, yo - 0.05, yo, h - 0.02, h + 0.34, "steel_dark")
        B.mb("soffit").box(x0 + 0.3, x1 - 0.3, yo + 0.05, 7.4, h - 0.02, h, "soffit")
        glazing(F, G, (x0 + 0.6, -4.5), (x1 - 0.6, -4.5), 0.1, h, panel=2.2, slide=True)
    furnish(B, Frame2((-6.7, -4.5), 0.0), 6.6, 11.5, 0.1, 4.25, "living", B.rng, back="int_walnut", ceiling=True)
    furnish(B, Frame2((1.1, -4.5), 0.0), 6.8, 11.5, 0.1, 3.45, "kitchen", B.rng, back=None, ceiling=True)
    furnish(B, Frame2((-15.4, -4.5), 0.0), 8.2, 11.5, 0.1, 3.45, "bedroom", B.rng, ceiling=True)
    furnish(B, Frame2((9.1, -4.5), 0.0), 6.6, 11.5, 0.1, 3.45, "study", B.rng, ceiling=True, lights=False)
    curtain(I, (-15.2, -4.3), (-13.0, -4.3), 0.12, 3.5)
    # pool court: stone deck and a long lap pool aligned with the walls
    P = B.mb("paving", bevel=0.0)
    slab_around(P, (-16.0, 16.0, -14.0, -6.0), (-12.0, 8.0, -12.6, -9.6), -0.4, 0.08, "travertine")
    pool(B.mb("pooltile", bevel=0.0), -12.0, 8.0, -12.6, -9.6, 0.08, 1.4, 0.0, "travertine", water_drop=0.06,
         wm=B.mb("water", bevel=0.0))
    B.place("lounge", (11.5, -10.8), 0.08, math.radians(210))
    B.place("lounge", (13.2, -10.4), 0.08, math.radians(175))
    cam = (-24.0, -27.0, 1.6)
    keep = lambda x, y: ~((x > -19) & (x < 19) & (y > -17) & (y < 11))
    B.grass("dry", "dry", keep, zf, (-60, 40, -70, 20), 3.0, cam=cam, maxdist=30)
    if not ARGS.noveg:
        rng = B.rng
        treeline(B, ["quiver_tree_01", "quiver_tree_02"], [(-20.0, -16.0, 0.0), (20.5, -12.0, 0.0), (-24.0, 6.0, 0.0),
                                                          (26.0, 4.0, 0.0), (6.0, 18.0, 0.0)], (3.5, 5.5))
        pts = scatter_pts(rng, (-80, 80, -60, 120), 220, lambda x, y: keep(x, y) & (np.hypot(x + 27, y + 33) > 5), zf)
        B.plants("shrubs", ["othonna_cerarioides", "searsia_lucida", "wild_rooibos_bush"], pts, height=1.0, scale=(0.5, 1.5))
        pts = scatter_pts(rng, (-80, 80, -60, 120), 70, lambda x, y: keep(x, y) & (np.hypot(x + 27, y + 33) > 6), zf)
        B.plants("boulders", ["namaqualand_boulder_02", "namaqualand_boulder_04", "namaqualand_boulder_05"], pts,
                 height=1.2, scale=(0.4, 1.8), sink=0.25)
        pts = scatter_pts(rng, (-40, 30, -50, 0), 260, keep, zf)
        B.plants("flowers", ["flower_gazania", "cheiridopsis_succulent"], pts, height=0.2, scale=(0.6, 1.5))
    M["far_rock"] = M.ground("far_rock", [("rocky_terrain_02", 40.0, (1.0, 0.82, 0.68))], haze=((0.8, 0.74, 0.7), 500, 3500, 0.7))
    far_hills(B, 0, 0, 700, 3500, 300, "far_rock", seed=21, base=-5)
    B.finish()
    sky("syferfontein_18d_clear_puresky", 160.0, 1.0)
    camera(cam, (2.0, 0.0), focal=35.0, shift=(0.0, 0.1))
    return dict(exposure=0.1)


# ---------------------------------------------------------------------------------------------- 11 lake
@house(11, "Lake House", "Lake house")
def h11(B):
    def zf(x, y):
        shore = 0.9 + 0.05 * y + 0.5 * fbm(x, y, 20, 3, 17)
        z = np.where(y > 0, shore, 0.9 + 0.22 * y + 0.3 * fbm(x, y, 8, 2, 4))
        return z
    def site(x, y):
        z = zf(x, y)
        pad = (x > -16) & (x < 16) & (y > 0.5) & (y < 11)
        return np.where(pad, np.minimum(z, 0.95), z)
    M["shore_ground"] = M.ground("shore_ground", [("forest_leaves_04", 3.0, (0.85, 0.82, 0.72)), ("sparse_grass", 3.0, (0.8, 0.85, 0.65))], 0.1)
    heightfield(B, "terrain", site, -150, 150, -14, 160, 0.6, "shore_ground")
    lake = B.mb("lake", bevel=0.0)
    lake.box(-6000, 6000, -6000, 2.0, -3.0, 0.0, "lake")
    S, W, F, G, T = B.mb("structure"), B.mb("walls"), B.mb("frames"), B.mb("glass"), B.mb("timber")
    fz, cz = 1.2, 4.4
    x0, x1, yg, yb = -15.0, 15.0, 1.6, 10.0
    S.box(x0, x1, -3.5, yb, fz - 0.35, fz, "concrete")                        # slab, projecting over the water
    for x in np.arange(x0 + 1.5, x1, 4.5):
        S.box(x - 0.25, x + 0.25, -3.2, -2.7, -2.0, fz - 0.35, "concrete")
    S.box(x0 - 0.5, x1 + 0.5, -2.2, yb + 0.5, cz, cz + 0.35, "timber_black")   # roof with a 3.8 m overhang
    B.mb("soffit").box(x0 - 0.48, x1 + 0.48, -2.18, yg, cz - 0.02, cz, "soffit")
    T.box(x0, x0 + 0.35, yg - 0.4, yb, fz, cz, "timber_black")
    T.box(x1 - 0.35, x1, yg - 0.4, yb, fz, cz, "timber_black")
    T.box(x0, x1, yb - 0.35, yb, fz, cz, "timber_black")
    glazing(F, G, (x0 + 0.35, yg), (x1 - 0.35, yg), fz, cz, panel=2.5, slide=True)
    furnish(B, Frame2((x0 + 0.35, yg), 0.0), 11.0, yb - yg - 0.4, fz, cz - fz, "living", B.rng, ceiling=False)
    furnish(B, Frame2((x0 + 11.35, yg), 0.0), 7.0, yb - yg - 0.4, fz, cz - fz, "kitchen", B.rng, ceiling=False, back="int_walnut")
    furnish(B, Frame2((x0 + 18.35, yg), 0.0), 11.3, yb - yg - 0.4, fz, cz - fz, "bedroom", B.rng, ceiling=False)
    I = B.mb("interior")
    I.box(x0 + 0.35, x1 - 0.35, yg, yb - 0.35, cz - 0.03, cz, "soffit")
    curtain(I, (x1 - 3.5, yg + 0.25), (x1 - 0.5, yg + 0.25), fz + 0.03, cz - 0.05)
    D = B.mb("deck", bevel=0.0)
    D.box(x0, x1, -3.5, yg - 0.4, fz - 0.02, fz + 0.02, "deck")
    # jetty
    D.box(9.0, 11.0, -22.0, -3.5, 0.45, 0.6, "deck")
    for y in np.arange(-21.5, -3.5, 2.5):
        for x in (9.15, 10.85):
            S.box(x - 0.1, x + 0.1, y - 0.1, y + 0.1, -1.5, 0.45, "timber_grey")
    for k in range(3):
        D.box(9.0, 11.0, -3.5 - 0.0, -3.0, 0.6 + 0.2 * k, 0.8 + 0.2 * k, "deck")
    B.place("outdoor_set", (-9.0, -1.5), fz, 0.0)
    B.place("lounge", (2.0, -2.2), fz, math.radians(190))
    cam = (-21.0, -38.0, 1.1)
    if not ARGS.noveg:
        rng = B.rng
        hz = lambda x, y: ~((x > -20) & (x < 20) & (y > -4) & (y < 15))
        pts = scatter_pts(rng, (-120, 120, 6, 140), 260, lambda x, y: hz(x, y), zf)
        B.plants("firs", ["fir_tree_01"], pts, scale=(0.7, 1.2), sink=0.2)
        pts = scatter_pts(rng, (-60, 60, 1, 40), 60, hz, zf)
        B.plants("birches", ["tree_small_02", "island_tree_02"], pts, height=6.0, scale=(0.7, 1.3))
        pts = scatter_pts(rng, (-60, 60, -1, 20), 300, hz, zf)
        B.plants("shore", ["fern_02", "shrub_02", "grass_medium_02"], pts, height=0.7, scale=(0.6, 1.4))
        pts = scatter_pts(rng, (-60, 60, -3, 2), 40, None, zf)
        B.plants("stones", ["boulder_01", "rock_moss_set_01"], pts, height=0.6, scale=(0.5, 1.6), sink=0.15)
    M["far_forest"] = M.ground("far_forest", [("forest_leaves_04", 40.0, (0.25, 0.32, 0.18))], haze=((0.55, 0.62, 0.7), 300, 3500, 0.75))
    far_hills(B, 0, 0, 160, 2600, 260, "far_forest", seed=31, a0=math.radians(10), a1=math.radians(170), base=-1)
    B.finish()
    sky("qwantani_late_afternoon_puresky", 245.0, 1.0)
    camera(cam, (-0.5, 2.0), focal=40.0, shift=(0.0, 0.08))
    return dict(exposure=0.15)


# ---------------------------------------------------------------------------------------------- 12 terrace
def wall_openings(mb, x0, x1, y0, y1, z0, z1, holes, mat):
    """A wall slab (x0..x1, y0..y1 thick, z0..z1) with rectangular openings [(ox0, ox1, oz0, oz1), ...]."""
    xs = sorted({x0, x1, *[h[0] for h in holes], *[h[1] for h in holes]})
    zs = sorted({z0, z1, *[h[2] for h in holes], *[h[3] for h in holes]})
    for i in range(len(xs) - 1):
        for j in range(len(zs) - 1):
            cx, cz = (xs[i] + xs[i + 1]) / 2, (zs[j] + zs[j + 1]) / 2
            if any(h[0] < cx < h[1] and h[2] < cz < h[3] for h in holes):
                continue
            mb.box(xs[i], xs[i + 1], y0, y1, zs[j], zs[j + 1], mat)


@house(12, "Four Brick Houses", "Terraced urban townhouses")
def h12(B):
    S, W, F, G, I = B.mb("structure"), B.mb("walls"), B.mb("frames"), B.mb("glass"), B.mb("interior")
    P = B.mb("street", bevel=0.0)
    P.box(-80, 80, -30, -9.0, -0.3, -0.15, "asphalt")
    P.box(-80, 80, -9.0, -3.4, -0.3, 0.0, "paving")
    P.box(-80, 80, -9.2, -9.0, -0.3, 0.0, "concrete")
    P.box(-80, 80, -40, -30, -0.3, 0.0, "paving")
    w, ff = 6.6, 3.2
    for k in range(4):
        x0 = -13.2 + k * w
        x1 = x0 + w
        st = 0.25 * (k % 2)                    # alternate houses step back a little
        y0 = -st
        z0 = 0.45
        top = z0 + 3 * ff + 0.6 + 0.3 * (k % 2)
        # brick facade: ground (door + window), first floor (one wide window), second floor (deep loggia)
        holes = [(x0 + 0.7, x0 + 1.9, z0, z0 + 2.5), (x0 + 2.6, x1 - 0.7, z0 + 0.4, z0 + 2.7),
                 (x0 + 0.9, x1 - 0.9, z0 + ff + 0.2, z0 + ff + 2.8), (x0 + 0.7, x1 - 0.7, z0 + 2 * ff, z0 + 2 * ff + 2.9)]
        wall_openings(W, x0, x1, y0 - 0.45, y0, 0.0, top, holes, "brick")
        W.box(x0 - 0.02, x0 + 0.22, y0 - 0.6, y0, 0.0, top, "brick")                 # party-wall pier
        W.box(x0 - 0.05, x1 + 0.05, y0 - 0.55, y0 + 0.1, top, top + 0.08, "concrete_light")
        for (ox0, ox1, oz0, oz1) in holes:
            W.box(ox0 - 0.05, ox1 + 0.05, y0 - 0.55, y0 - 0.45, oz0 - 0.08, oz0, "concrete_light")   # sill
        # windows recessed 0.3 behind the face
        gy = y0 - 0.12
        glazing(F, G, (x0 + 2.6, gy), (x1 - 0.7, gy), z0 + 0.4, z0 + 2.7, panel=1.6)
        glazing(F, G, (x0 + 0.9, gy), (x1 - 0.9, gy), z0 + ff + 0.2, z0 + ff + 2.8, panel=1.6, transom=2.1)
        W.box(x0 + 0.72, x0 + 1.88, gy - 0.05, gy, z0, z0 + 2.48, "int_walnut")                    # door
        # loggia: glass 1.6 m behind, balustrade at the face
        glazing(F, G, (x0 + 0.7, y0 + 1.6), (x1 - 0.7, y0 + 1.6), z0 + 2 * ff, z0 + 2 * ff + 2.9, panel=1.6, slide=True)
        W.box(x0 + 0.7, x1 - 0.7, y0 - 0.45, y0 + 1.6, z0 + 2 * ff - 0.05, z0 + 2 * ff, "concrete_light")
        balustrade(F, G, (x0 + 0.7, y0 - 0.25), (x1 - 0.7, y0 - 0.25), z0 + 2 * ff, 1.0)
        S.box(x0, x1, y0, y0 + 12.0, z0 - 0.3, z0, "concrete")
        S.box(x0, x1, y0, y0 + 12.0, z0 + ff - 0.3, z0 + ff, "concrete")
        S.box(x0, x1, y0 + 1.6, y0 + 12.0, z0 + 2 * ff - 0.3, z0 + 2 * ff, "concrete")
        S.box(x0, x1, y0, y0 + 12.0, z0 + 3 * ff - 0.3, z0 + 3 * ff, "concrete")
        S.box(x0, x1, y0 + 10.0, y0 + 12.0, 0.0, top, "brick")
        S.box(x0, x0 + 0.2, y0, y0 + 12.0, 0.0, top, "brick")
        for j, (kind, zz, hh, yy) in enumerate([("kitchen", z0, ff - 0.3, gy), ("living", z0 + ff, ff - 0.3, gy),
                                                 ("bedroom", z0 + 2 * ff, ff - 0.3, y0 + 1.6)]):
            furnish(B, Frame2((x0 + 0.25, yy + 0.05), 0.0), w - 0.5, 7.0, zz, hh, kind, np.random.default_rng(k * 7 + j),
                    back="int_wall", art=(j == 1), lights=(k + j) % 2 == 0)
        # front garden: low brick wall, planting, steps
        W.box(x0, x1, -3.4, -3.15, 0.0, 0.7, "brick")
        W.box(x0 + 0.6, x0 + 2.0, -3.4, y0 - 0.45, 0.0, 0.15, "concrete_light")
        W.box(x0 + 0.6, x0 + 2.0, -1.4, y0 - 0.45, 0.15, 0.3, "concrete_light")
        B.mb("soil", bevel=0.0).box(x0 + 2.1, x1 - 0.1, -3.15, y0 - 0.45, 0.0, 0.25, "gravel")
    # neighbours: plain rendered buildings either side
    for (x0, x1, h, mat) in [(-30.0, -13.2, 12.5, "plaster_warm"), (13.2, 30.0, 11.0, "plaster")]:
        holes = [(x, x + 1.4, z, z + 1.8) for x in np.arange(x0 + 1.2, x1 - 1.4, 2.6) for z in (1.0, 4.4, 7.8)]
        wall_openings(W, x0, x1, -0.45, 0.0, 0.0, h, holes, mat)
        for (ox0, ox1, oz0, oz1) in holes:
            G.quad([(ox0, -0.2, oz0), (ox1, -0.2, oz0), (ox1, -0.2, oz1), (ox0, -0.2, oz1)], "glass_dark")
            I.box(ox0, ox1, 0.2, 0.3, oz0, oz1, "int_wall")
        S.box(x0, x1, 0.0, 12.0, 0.0, h, mat)
    cam = (15.0, -27.0, 1.6)
    if not ARGS.noveg:
        rng = B.rng
        treeline(B, ["tree_small_02"], [(-19.0, -7.8, 0.0), (19.8, -7.8, 0.0), (-32.0, -7.8, 0.0)], (6.5, 7.5))
        pts = []
        for k in range(4):
            x0 = -13.2 + k * w
            for _ in range(10):
                pts.append((rng.uniform(x0 + 2.3, x0 + w - 0.3), rng.uniform(-3.0, -1.0), 0.25))
        B.plants("gardens", ["shrub_02", "fern_02", "shrub_03"], np.array(pts), height=0.7, scale=(0.6, 1.3))
        B.place("planter", (-11.0, -6.0), 0.0, 0.0)
    B.finish()
    sky("kloofendal_48d_partly_cloudy_puresky", 210.0, 1.0)
    camera(cam, (0.5, 0.0), focal=40.0, shift=(0.0, 0.14))
    return dict(exposure=0.1)


# ================================================================================================ main

def render_house(n, out_dir):
    global M, _img_cache
    spec = HOUSES[n]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _img_cache = {}
    M = Mats()
    B = Build(f"house_{n:02d}", seed=n)
    t0 = time.time()
    opts = spec["fn"](B) or {}
    if ARGS.prefetch:
        print(f"[prefetch] house {n:02d}: assets ready in {ARGS.assets} ({time.time() - t0:.0f}s)")
        return
    setup_render(opts.get("exposure", 0.0), opts.get("look", "AgX - Medium High Contrast"))
    t1 = time.time()
    path = os.path.join(out_dir, f"house_{n:02d}.jpg")
    bpy.context.scene.render.filepath = path
    if ARGS.blend:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out_dir, f"house_{n:02d}.blend"))
    bpy.ops.render.render(write_still=True)
    t2 = time.time()
    cam = bpy.context.scene.camera
    info = dict(id=f"house_{n:02d}", title=spec["title"], type=spec["type"], build_s=round(t1 - t0, 1),
                render_s=round(t2 - t1, 1), res=ARGS.res, samples=ARGS.samples,
                device=bpy.context.scene.cycles.device, camera=dict(location=list(cam.location), lens=cam.data.lens,
                                                                   shift=[cam.data.shift_x, cam.data.shift_y]))
    with open(os.path.join(out_dir, f"house_{n:02d}.json"), "w") as f:
        json.dump(info, f, indent=1)
    print(f"[house {n:02d}] {spec['title']}: build {t1 - t0:.1f}s render {t2 - t1:.1f}s -> {path}")


NOTE = "Placeholder: an original render made for this site, to be replaced by the owner's work."


def write_manifest(path):
    items = [dict(id=f"house_{n:02d}", title=h["title"], type=h["type"], note=NOTE, src=f"concepts/house_{n:02d}.jpg",
                  aspect=1.6, placeholder=True) for n, h in sorted(HOUSES.items())]
    with open(path, "w") as f:
        json.dump(items, f, indent=1, ensure_ascii=False)
        f.write("\n")
    print(f"[manifest] {len(items)} houses -> {path}")


def main():
    global ARGS
    if "--manifest" in sys.argv:
        ARGS = parse_args([a for a in sys.argv[1:] if a != "--"] + ["--out", "."])
        write_manifest(ARGS.manifest)
        return
    ARGS = parse_args()
    os.makedirs(ARGS.out, exist_ok=True)
    os.makedirs(ARGS.assets, exist_ok=True)
    todo = sorted(HOUSES) if ARGS.only == "all" else [int(s) for s in ARGS.only.split(",")]
    for n in todo:
        render_house(n, ARGS.out)


if __name__ == "__main__":
    main()
