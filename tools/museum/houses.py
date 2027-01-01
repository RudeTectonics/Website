"""
Concepts exhibition: twelve conceptual California residences (Blender Cycles, bpy as a Python module).

    python houses.py --out DIR [--only N[,N...]] [--res W H] [--samples S] [--preview] [--cpu] [--noveg]
                     [--assets DIR] [--texres 1k|2k|4k] [--hdrires 2k|4k] [--blend] [--png]
    python houses.py --manifest site/public/museum/concepts.json      (write the exhibition manifest and exit)

    preview :  python houses.py --out /tmp/h --preview            (960x600, 32 samples, 1k textures, 2k skies)
    final   :  python houses.py --out /tmp/h --res 2400 1500 --samples 96 --cpu --png
               (2k textures, 4k skies; OIDN denoising; GPU if found unless --cpu; ~9-20 min a house on 4 CPU cores,
               up to ~8 GB of memory (run one at a time); --png writes 16-bit masters, then make the site JPEGs from them)
    offline :  python houses.py --out /tmp/h --res 2400 1500 --prefetch --assets BUNDLE   (collect every asset the
               final needs into BUNDLE, no render; then render elsewhere with --assets BUNDLE)

Each house is an original design modelled here (no photographs, no generative imagery, no copy of an existing
building). Everything else is CC0 from Poly Haven (plants, rocks, furniture, scanned textures, sky HDRIs),
downloaded on first use into --assets (default $HOUSES_ASSETS or ~/.cache/houses_assets; folders listed in
HOUSES_ASSET_DIRS are searched first). bpy 5.x (pip install bpy) works; 4.x did too.

The set (v2, December 2026): site, climate and landscape now drive each design.
    1  Casa Horizonte, Palm Springs ........ desert: ledgestone walls pinwheel from a stone hearth, three white roof
                                            planes cantilever past the glass, a suite floats over a water court
    2  The Terraced Residence, Montecito ... hillside terraces on dry-laid stone (v1, kept)
    3  Casa de Luz, Bel Air ................ hillside: board-formed podium in the chaparral slope, a white bar with six
                                            north-light scoops, slate retaining walls (replaces v1's glass pavilion)
    4  The Tideline Residence, Malibu ...... coastal dune house (v1, kept)
    5  Casa del Viento, Pacific Palisades .. concrete shell, now on a coastal bluff with the ocean behind
    6  The Sycamore Court Residence ........ urban courtyard house (v1, kept)
    7  The Monolith Residence, Trousdale ... cantilevered box, now on a hillside pad over the basin (dry garden)
    8  The Solstice Residence, La Quinta ... desert: one roof plane over clerestories and sandstone walls, a court cut
                                            from the roof, a pool running west toward the sunset
    9  The Navarro Residence, Carmel ....... forest house (v1, kept)
    10 Casa del Silencio, Joshua Tree ...... desert: rammed-earth walls, two roof planes sliding past each other,
                                            a floating study, granite boulder outcrops and Joshua trees
    11 The Meridian Residence, Lake Arrowhead lake house (v1, kept)
    12 The Cadence Townhouses, Beverly Hills urban: terracotta baguette screen whose spacing follows the rooms,
                                            board-formed garden plinth, blade party walls; blue hour

Site kit (v2): value-noise / ridged-multifractal landforms and far mountain ranges (mountain_range) with aerial
perspective taken from the sky itself (add_sky_haze: distant land fades toward an emission equal to the HDRI's
measured horizon radiance), procedural native flora that Poly Haven lacks (Joshua tree, Mojave yucca, chaparral
yucca, agave, ocotillo, barrel cactus: Build.flora), rounded granite corestones stacked into outcrops
(Build.boulder_pile), thin-edged roof planes with recessed fascias and continuous soffits (roof_plane), floor
slabs hovering on recessed bases (plinth). Creosote, desert trees and chaparral shrubs are Poly Haven stand-ins
(Searsia, Othonna, island trees); they are named as such in the code. Avoid Poly Haven's pine_tree_01 here: its
geometry-nodes mesh alone needs more than 5 GB to import.

Photographic conventions shared by the set: a level camera (two-point perspective, verticals straight, framing by
lens shift), 30-45 mm on a 36 mm sensor, eye height (on a neighbouring spur for the Bel Air hillside), a Poly Haven
pure-sky HDRI rotated so the sun rakes the main facade (morning, afternoon, golden hour, sunset or blue hour,
chosen per site), warm interior lights on so the glazing has depth, AgX tone mapping.

House N is written to OUT/house_NN.jpg (or .png with --png) and house_NN.json with camera and timing.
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
    p.add_argument("--png", action="store_true", help="write 16-bit PNG masters instead of JPEG")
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

HAZE_NODES = []


def add_sky_haze(nt, shader, socket, d0, d1, hmax):
    """Aerial perspective: mix `shader` toward an emission of the sky's horizon radiance with camera distance.
    The emission colour is filled in by sky() from the HDRI itself (median radiance a few degrees above the
    horizon), so distant land dissolves into the actual sky of the scene."""
    cd = N(nt, "ShaderNodeCameraData")
    hf = maprange(nt, cd.outputs["View Distance"], d0, d1, 0.0, hmax, smooth=False)
    em = N(nt, "ShaderNodeEmission")
    em.inputs["Color"].default_value = (0.7, 0.75, 0.82, 1.0)
    HAZE_NODES.append(em)
    mx = N(nt, "ShaderNodeMixShader")
    L(nt, hf, mx.inputs["Fac"])
    L(nt, shader, mx.inputs[1])
    L(nt, em.outputs[0], mx.inputs[2])
    L(nt, mx.outputs[0], socket)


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

    # ---------------------------------------------------------------- desert, hillside and urban palette (v2)
    def m_ledgestone(self):              # horizontally coursed split-face desert ledgestone (dry-stacked look)
        return self.pbr("ledgestone", "rustic_stone_wall_02", 2.2, tint=(1.12, 1.02, 0.9), normal=1.0, macro=0.07)

    def m_granite_course(self):          # long, low granite courses: emphasises the horizontal
        return self.pbr("granite_course", "granite_wall", 3.2, tint=(1.12, 1.03, 0.9), normal=0.9, macro=0.06)

    def m_sandstone_rubble(self):        # warm random-rubble stone (Coachella walls)
        return self.pbr("sandstone_rubble", "rock_wall_10", 2.6, tint=(1.02, 0.93, 0.82), normal=1.0, macro=0.06)

    def m_slate_wall(self):              # stacked slate retaining walls (hillside terraces)
        return self.pbr("slate_wall", "castle_wall_slates", 2.4, tint=(1.0, 0.97, 0.92), normal=1.0, macro=0.06)

    def m_stucco_sand(self):             # integral-colour lime stucco, desert sand
        return self.pbr("stucco_sand", "white_plaster_02", 2.4, tint=(1.12, 1.0, 0.84), normal=0.35, macro=0.04,
                        rough_add=0.12)

    def m_white_roof(self):              # smooth white fascia / roof planes (painted steel and render)
        return self.pbr("white_roof", "white_plaster_02", 3.0, tint=(1.3, 1.29, 1.26), normal=0.15, macro=0.02,
                        rough_add=0.05)

    def m_dg(self):                      # stabilised decomposed granite (paths, courts)
        return self.pbr("dg", "gravelly_sand", 2.2, tint=(1.1, 1.02, 0.92), normal=0.9, macro=0.08)

    def m_concrete_warm(self):           # sand-blasted concrete with desert aggregate
        return self.pbr("concrete_warm", "concrete_wall_007", 2.8, tint=(1.1, 1.03, 0.93), normal=0.5, vary=0.03,
                        macro=0.06)

    def m_boulder(self):                 # weathered monzogranite (Joshua Tree corestones), box-projected
        return self.pbr("boulder", "rock_boulder_dry", 1.6, tint=(0.88, 0.74, 0.58), normal=1.0, macro=0.22,
                        mode="OBJECT", box=True, rough_add=0.1)

    def m_terracotta(self):              # extruded terracotta baguettes
        m, nt, out = new_mat("terracotta")
        b = N(nt, "ShaderNodeBsdfPrincipled")
        L(nt, b.outputs[0], out.inputs[0])
        a = N(nt, "ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name="rnd")
        tc = N(nt, "ShaderNodeTexCoord")
        nz = noise(nt, tc.outputs["Object"], 9.0, 6.0, 0.6)
        col = mix(nt, maprange(nt, nz, 0.35, 0.7), (0.47, 0.2, 0.11), (0.6, 0.3, 0.17))
        col = scale_col(nt, col, math_(nt, "MULTIPLY_ADD", a.outputs["Fac"], 0.22, 0.89))
        L(nt, col, b.inputs["Base Color"])
        L(nt, maprange(nt, nz, 0.3, 0.7, 0.62, 0.8), b.inputs["Roughness"])
        bp = N(nt, "ShaderNodeBump")
        bp.inputs["Strength"].default_value = 0.15
        bp.inputs["Distance"].default_value = 0.002
        L(nt, noise(nt, tc.outputs["Object"], 60.0, 4.0, 0.6), bp.inputs["Height"])
        L(nt, bp.outputs[0], b.inputs["Normal"])
        return m

    def m_bronze_dark(self):             # dark bronze anodised fascia and frames
        return self.flat("bronze_dark", (0.06, 0.045, 0.032), rough=0.32, metallic=0.85)

    # procedural native flora (see Build.flora)
    def _plant(self, name, c0, c1, rough=0.55, transl=0.15, sheen=0.0, scale=4.0, coat=0.0):
        m, nt, out = new_mat(name)
        b = N(nt, "ShaderNodeBsdfPrincipled")
        oi = N(nt, "ShaderNodeObjectInfo")
        tc = N(nt, "ShaderNodeTexCoord")
        nz = noise(nt, tc.outputs["Object"], scale, 3.0, 0.5)
        col = mix(nt, maprange(nt, nz, 0.3, 0.7), c0, c1)
        col = scale_col(nt, col, maprange(nt, oi.outputs["Random"], 0.0, 1.0, 0.82, 1.12, smooth=False))
        L(nt, col, b.inputs["Base Color"])
        b.inputs["Roughness"].default_value = rough
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Sheen Weight"].default_value = sheen
        sh = b.outputs[0]
        if transl:
            t = N(nt, "ShaderNodeBsdfTranslucent")
            L(nt, col, t.inputs["Color"])
            mx = N(nt, "ShaderNodeMixShader")
            mx.inputs["Fac"].default_value = transl
            L(nt, sh, mx.inputs[1])
            L(nt, t.outputs[0], mx.inputs[2])
            sh = mx.outputs[0]
        L(nt, sh, out.inputs[0])
        return m

    def m_jt_leaf(self):                 # Joshua tree / yucca leaves: stiff, yellow-green, waxy
        return self._plant("jt_leaf", (0.17, 0.22, 0.07), (0.33, 0.36, 0.13), rough=0.45, transl=0.2)

    def m_jt_dead(self):                 # the reflexed skirt of dead leaves
        return self._plant("jt_dead", (0.25, 0.2, 0.13), (0.48, 0.4, 0.27), rough=0.8, transl=0.05)

    def m_jt_bark(self):                 # corky, plated bark
        m, nt, out = new_mat("jt_bark")
        b = N(nt, "ShaderNodeBsdfPrincipled")
        tc = N(nt, "ShaderNodeTexCoord")
        vo = N(nt, "ShaderNodeTexVoronoi")
        vo.feature = "DISTANCE_TO_EDGE"
        vo.inputs["Scale"].default_value = 26.0
        sq = N(nt, "ShaderNodeMapping")
        sq.inputs["Scale"].default_value = (1.0, 1.0, 0.35)
        L(nt, tc.outputs["Object"], sq.inputs["Vector"])
        L(nt, sq.outputs[0], vo.inputs["Vector"])
        nz = noise(nt, tc.outputs["Object"], 6.0, 4.0, 0.6)
        crack = maprange(nt, vo.outputs["Distance"], 0.0, 0.08)
        col = mix(nt, crack, (0.018, 0.015, 0.012), (0.085, 0.072, 0.058))
        col = scale_col(nt, col, maprange(nt, nz, 0.3, 0.7, 0.75, 1.25))
        L(nt, col, b.inputs["Base Color"])
        b.inputs["Roughness"].default_value = 0.92
        bp = N(nt, "ShaderNodeBump")
        bp.inputs["Strength"].default_value = 0.6
        bp.inputs["Distance"].default_value = 0.02
        L(nt, crack, bp.inputs["Height"])
        L(nt, bp.outputs[0], b.inputs["Normal"])
        L(nt, b.outputs[0], out.inputs[0])
        return m

    def m_agave(self):                   # glaucous blue-grey agave leaves
        return self._plant("agave", (0.25, 0.33, 0.3), (0.42, 0.5, 0.44), rough=0.42, transl=0.12, sheen=0.3, coat=0.15)

    def m_agave_green(self):             # greener, darker agave / yucca rosettes
        return self._plant("agave_green", (0.12, 0.2, 0.09), (0.26, 0.33, 0.15), rough=0.45, transl=0.15)

    def m_ocotillo(self):                # grey-green canes
        return self._plant("ocotillo", (0.1, 0.1, 0.07), (0.2, 0.2, 0.13), rough=0.8, transl=0.0, scale=12.0)

    def m_ocotillo_flower(self):
        return self._plant("ocotillo_flower", (0.55, 0.06, 0.02), (0.85, 0.18, 0.05), rough=0.6, transl=0.3)

    def m_cactus(self):                  # barrel cactus: green body, the ribs read through the shading
        return self._plant("cactus", (0.1, 0.17, 0.06), (0.2, 0.26, 0.09), rough=0.5, transl=0.05, scale=20.0)

    def m_cactus_spine(self):            # dense red-gold spines on the ribs
        return self._plant("cactus_spine", (0.45, 0.2, 0.08), (0.7, 0.5, 0.25), rough=0.6, transl=0.1, scale=30.0)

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
    def ground(self, name, layers, mask_scale=0.15, mask_lo=0.45, mask_hi=0.6, haze=None, sky_haze=False):
        """Terrain: two scanned textures mixed by a noise mask (object space, metres), optional aerial haze.
        haze = (colour, d0, d1, max). With sky_haze the surface fades toward the measured horizon radiance of the
        scene's sky (an emission, set by sky()) instead of toward a lit colour: true aerial perspective."""
        m, nt, out = new_mat(name)
        b = N(nt, "ShaderNodeBsdfPrincipled")
        if sky_haze and haze is not None:
            add_sky_haze(nt, b.outputs[0], out.inputs[0], haze[1], haze[2], haze[3])
            haze = None
        else:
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

    def mountain(self, name, rock=(0.16, 0.13, 0.11), scree=(0.36, 0.3, 0.24), scrub=(0.17, 0.17, 0.12),
                 haze=(0.7, 0.75, 0.82), d0=1200.0, d1=30000.0, hmax=0.85):
        """Far ranges: dark rock on steep faces, pale scree and dry scrub on the benches (slope from the geometric
        normal), fine ridged detail in the bump, aerial perspective by distance."""
        m, nt, out = new_mat(name)
        b = N(nt, "ShaderNodeBsdfPrincipled")
        add_sky_haze(nt, b.outputs[0], out.inputs[0], d0, d1, hmax)
        geo = N(nt, "ShaderNodeNewGeometry")
        sp = N(nt, "ShaderNodeSeparateXYZ")
        L(nt, geo.outputs["Normal"], sp.inputs[0])
        tc = N(nt, "ShaderNodeTexCoord")
        n1 = noise(nt, tc.outputs["Object"], 0.004, 6.0, 0.65)
        n2 = noise(nt, tc.outputs["Object"], 0.03, 4.0, 0.6)
        flat = maprange(nt, math_(nt, "ADD", sp.outputs[2], math_(nt, "MULTIPLY", n2, 0.25)), 0.72, 0.92)
        col = mix(nt, flat, rock, scree)
        col = mix(nt, maprange(nt, n1, 0.45, 0.65), col, scrub)
        col = scale_col(nt, col, maprange(nt, n2, 0.3, 0.7, 0.75, 1.2))
        L(nt, col, b.inputs["Base Color"])
        b.inputs["Roughness"].default_value = 0.95
        b.inputs["Specular IOR Level"].default_value = 0.2
        bp = N(nt, "ShaderNodeBump")                       # two scales of relief: gullies and rock ribs
        bp.inputs["Strength"].default_value = 0.6
        bp.inputs["Distance"].default_value = 30.0
        L(nt, noise(nt, tc.outputs["Object"], 0.01, 8.0, 0.7), bp.inputs["Height"])
        bp2 = N(nt, "ShaderNodeBump")
        bp2.inputs["Strength"].default_value = 0.25
        bp2.inputs["Distance"].default_value = 4.0
        mp = N(nt, "ShaderNodeMapping")                    # rock ribs stretched down the fall line
        mp.inputs["Scale"].default_value = (1.0, 1.0, 0.3)
        L(nt, tc.outputs["Object"], mp.inputs["Vector"])
        rib = noise(nt, mp.outputs[0], 0.06, 7.0, 0.72)
        L(nt, rib, bp2.inputs["Height"])
        L(nt, bp.outputs[0], bp2.inputs["Normal"])
        L(nt, bp2.outputs[0], b.inputs["Normal"])
        col2 = scale_col(nt, col, maprange(nt, rib, 0.35, 0.65, 0.82, 1.08))            # desert varnish streaks
        L(nt, col2, b.inputs["Base Color"])
        return m

    def city(self, name, d0=400.0, d1=24000.0, hmax=0.92):
        """The basin seen from the hills: blocks of roofs and streets, street trees, all veiled by the haze."""
        m, nt, out = new_mat(name)
        b = N(nt, "ShaderNodeBsdfPrincipled")
        add_sky_haze(nt, b.outputs[0], out.inputs[0], d0, d1, hmax)
        tc = N(nt, "ShaderNodeTexCoord")
        vo = N(nt, "ShaderNodeTexVoronoi")
        vo.inputs["Scale"].default_value = 1 / 90.0
        L(nt, tc.outputs["Object"], vo.inputs["Vector"])
        sp = N(nt, "ShaderNodeSeparateColor")
        L(nt, vo.outputs["Color"], sp.inputs[0])
        col = mix(nt, sp.outputs[0], (0.16, 0.16, 0.15), (0.34, 0.31, 0.27))
        trees = maprange(nt, noise(nt, tc.outputs["Object"], 0.006, 4.0, 0.6), 0.5, 0.62)
        col = mix(nt, trees, col, (0.05, 0.07, 0.04))
        ve = N(nt, "ShaderNodeTexVoronoi")
        ve.feature = "DISTANCE_TO_EDGE"
        ve.inputs["Scale"].default_value = 1 / 90.0
        L(nt, tc.outputs["Object"], ve.inputs["Vector"])
        col = mix(nt, maprange(nt, ve.outputs["Distance"], 0.0, 0.08), (0.06, 0.06, 0.06), col)
        L(nt, col, b.inputs["Base Color"])
        b.inputs["Roughness"].default_value = 0.85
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


def _flora_table():
    return {
        "joshua": (lambda mb, rng, s: joshua_tree(mb, rng, s), (3.8, 7.5), 7),
        "yucca": (lambda mb, rng, s: yucca(mb, rng, s), (1.2, 2.8), 5),
        "agave": (lambda mb, rng, s: agave(mb, rng, s, "agave"), (0.45, 0.95), 5),
        "agave_green": (lambda mb, rng, s: agave(mb, rng, s, "agave_green"), (0.35, 0.7), 4),
        "chaparral_yucca": (lambda mb, rng, s: agave(mb, rng, s, "agave", narrow=True), (0.5, 0.8), 3),
        "ocotillo": (lambda mb, rng, s: ocotillo(mb, rng, s), (2.6, 4.6), 4),
        "barrel": (lambda mb, rng, s: barrel_cactus(mb, rng, s), (0.35, 0.95), 5),
        "boulder": (lambda mb, rng, s: boulder(mb, rng, s), (2.0, 2.0), 7),
    }


class _LazyFlora(dict):
    def __missing__(self, k):
        self.update(_flora_table())
        return dict.__getitem__(self, k)


FLORA = _LazyFlora()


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
        # Collection Info (Separate Children) hands out its objects in natural name order, not insertion order:
        # remap the picks so that index k still means protos[k] (per-prototype scales depend on it).
        import re
        nat = lambda s: [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", s.lower())]
        order = sorted(range(len(protos)), key=lambda i: nat(protos[i].name))
        rank = np.empty(len(protos), np.int64)
        rank[order] = np.arange(len(protos))
        pick = rank[np.asarray(pick, np.int64)]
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
             "dry": (0.15, 0.4, 20), "coastal": (0.07, 0.22, 34)}[kind]
        rng = np.random.default_rng(7)
        mat = M.grass_blade("grass_" + kind, *(((0.25, 0.24, 0.1), (0.62, 0.55, 0.3), 0.5) if kind in ("dune", "dry", "coastal")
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

    # ---------------------------------------------------------------- procedural native flora and boulders (v2)
    def flora(self, kind):
        """Variants of a procedural plant (modelled at true size, origin at the root collar): see FLORA."""
        key = ("flora", kind)
        if key in self._proto:
            return self._proto[key]
        fn, (lo, hi), nv = FLORA[kind]
        rng = np.random.default_rng(sum(map(ord, kind)) * 7 + 3)
        out = []
        for k in range(nv):
            mb = MB(f"{self.name}_{kind}_{k}")
            fn(mb, rng, lo + (hi - lo) * (k + rng.uniform(0, 1)) / nv)
            ob = mb.build(self.protos)
            co = np.empty(len(ob.data.vertices) * 3, np.float32)
            ob.data.vertices.foreach_get("co", co)
            co = co.reshape(-1, 3)
            ob["size"] = [float(x) for x in (co.max(0) - co.min(0))]
            out.append(ob)
        self._proto[key] = out
        print(f"[flora] {kind}: {nv} variants, heights {[round(p['size'][2], 2) for p in out]}")
        return out

    def flora_scatter(self, name, kind, pts, scale=(0.85, 1.15), sink=0.0):
        if ARGS.noveg:
            return None
        pts = np.asarray(pts, float).reshape(-1, 3).copy()
        if not len(pts):
            return None
        pts[:, 2] -= sink
        protos = self.flora(kind)
        return self.scatter(name, protos, pts, scale=self.rng.uniform(scale[0], scale[1], len(pts)), tilt=0.03)

    def boulder_pile(self, name, cx, cy, radius, zfn, n=40, smin=1.5, smax=6.0, seed=0, squash=1.0):
        """A Joshua Tree style outcrop: rounded corestones, the largest placed first near the centre, each later
        one resting on whatever lies beneath it (so the heap builds up into a dome rather than floating)."""
        rng = np.random.default_rng(seed)
        protos = self.flora("boulder")
        base = np.array([p["size"][0] for p in protos])
        hgt = np.array([p["size"][2] for p in protos])
        s = np.sort(smin + (smax - smin) * rng.uniform(0, 1, n) ** 1.8)[::-1]
        placed, out, scl, pick = [], [], [], []
        for k in range(n):
            a = rng.uniform(0, 2 * math.pi)
            r = radius * math.sqrt(rng.uniform(0, 1)) * (0.7 + 0.3 * k / n)
            x, y = cx + r * math.cos(a), cy + r * math.sin(a) * squash
            j = int(rng.integers(0, len(protos)))
            sc = s[k] / base[j]
            rr, hh = 0.45 * s[k], hgt[j] * sc
            z = float(zfn(np.array(x), np.array(y)))
            for (px, py, pz, pr, ph) in placed:
                d = math.hypot(x - px, y - py)
                if d < 0.85 * pr + 0.3 * rr:
                    t = min(d / pr, 1.0)
                    z = max(z, pz + ph * math.sqrt(max(0.0, 1 - t * t)) - 0.5 * hh)
            placed.append((x, y, z, rr, hh))
            out.append((x, y, z))
            scl.append(sc)
            pick.append(j)
        return self.scatter(name, protos, np.array(out), scale=np.array(scl), pick=np.array(pick), tilt=0.12)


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


def hdri_horizon(path, el0=2.0, el1=10.0, q=35):
    """Median sky radiance (linear RGB) in a band just above the horizon, all azimuths (the sun excluded by the
    median)."""
    im = bpy.data.images.load(path, check_existing=True)
    W, H = im.size
    px = np.empty(W * H * 4, np.float32)
    im.pixels.foreach_get(px)
    px = px.reshape(H, W, 4)
    j0, j1 = int((0.5 + el0 / 180) * H), int((0.5 + el1 / 180) * H) + 1
    band = px[j0:j1, :, :3].reshape(-1, 3)
    return [float(np.percentile(band[:, k], q)) for k in range(3)]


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
    hz = np.asarray(hdri_horizon(path)) * np.asarray(tint) * strength
    for em in HAZE_NODES:
        try:
            em.inputs["Color"].default_value = (*hz, 1.0)
        except ReferenceError:
            pass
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


# ================================================================================================ site kit (v2)
# Value noise and ridged multifractal for landforms; far mountain ranges; procedural Mojave / Colorado Desert
# natives modelled here (Poly Haven has no Joshua tree, yucca, agave, ocotillo or barrel cactus); rounded granite
# corestones for the boulder piles of Joshua Tree.

_VN = {}


def vnoise(x, y, seed=0):
    """Smooth 2-D value noise in [0, 1] on a unit lattice."""
    if seed not in _VN:
        g = np.random.default_rng(1000 + seed).random((257, 257))
        g[256, :], g[:, 256] = g[0, :], g[:, 0]                      # periodic lattice: no seams at the wrap
        _VN[seed] = g
    G = _VN[seed]
    x, y = np.asarray(x, float), np.asarray(y, float)
    xi, yi = np.floor(x), np.floor(y)
    fx, fy = x - xi, y - yi
    u, v = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    xi, yi = xi.astype(np.int64) % 256, yi.astype(np.int64) % 256
    a, b = G[yi, xi], G[yi, xi + 1]
    c, d = G[yi + 1, xi], G[yi + 1, xi + 1]
    return (a + (b - a) * u) * (1 - v) + (c + (d - c) * u) * v


def vfbm(x, y, scale, octaves=5, seed=0, ridged=False, gain=0.5):
    """Fractal value noise in [0, 1]; ridged=True gives sharp crests and branching valleys (mountains)."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    tot, amp, nrm = np.zeros_like(x), 1.0, 0.0
    for o in range(octaves):
        a = 0.7 * o + 0.3 * seed
        ca, sa = math.cos(a), math.sin(a)
        f = (2.0 ** o) / scale
        n = vnoise((x * ca - y * sa) * f + 31.7 * o, (x * sa + y * ca) * f - 11.3 * o, seed + o)
        if ridged:
            n = (1.0 - np.abs(2 * n - 1)) ** 2
        tot += amp * n
        nrm += amp
        amp *= gain
    return tot / nrm


def mountain_range(B, mat, x0, x1, y0, y1, peak, ridge_y, width, seed=0, base=0.0, nx=900, ny=240, front=None,
                   key="mountains", east=False):
    """A far range on a strip: a ridged massif whose crest wanders around y = ridge_y, summits varying along x.
    `front` (y) is where the foothills meet the plain."""
    X, Y = np.meshgrid(np.linspace(x0, x1, nx), np.linspace(y0, y1, ny))
    crest = ridge_y + 0.35 * width * (vfbm(X, 0 * X, width * 3, 3, seed + 3) - 0.5) * 2
    env = np.exp(-((Y - crest) / width) ** 2)
    env = np.where(Y > crest, np.maximum(env, 0.55 + 0.45 * env), env)          # high country behind the crest
    if front is not None:
        env *= np.clip((Y - front) / (0.6 * width), 0, 1) ** 1.5
    te = np.clip(np.minimum(X - x0, x1 - X) / (0.12 * (x1 - x0)), 0, 1)       # taper the ends of the strip
    env *= te * te * (3 - 2 * te)
    summit = 0.55 + 0.45 * vfbm(X, Y * 0.2, width * 2.5, 3, seed + 7)
    wx = X + 0.25 * width * (vfbm(X, Y, width * 1.5, 3, seed + 11) - 0.5)          # domain warp: dendritic valleys
    wy = Y + 0.25 * width * (vfbm(X, Y, width * 1.5, 3, seed + 13) - 0.5)
    r = vfbm(wx, wy, width * 1.1, 8, seed, ridged=True, gain=0.52)
    Z = base + peak * summit * env * (0.18 + 0.82 * r ** 2.0)
    if east:                     # the strip runs north-south and lies east: x0..x1 are then along y, y0..y1 along x
        X, Y = Y.T.copy(), X.T.copy()
        Z = Z.T.copy()
    B.mb(key, bevel=0.0).grid(X, Y, Z, mat)


def far_plain(B, mat, size=30000.0, z=-0.6, hole=None):
    """The valley floor out to the mountains, just below the modelled near terrain."""
    g = B.mb("far_plain", bevel=0.0)
    if hole is None:
        g.box(-size, size, -size, size, z - 0.2, z, mat)
    else:
        slab_around(g, (-size, size, -size, size), hole, z - 0.2, z, mat)


def edge_fade(fn, x0, x1, y0, y1, margin, z_edge=-0.6):
    """Wrap a terrain function so it eases down to the far plain at the borders of its grid."""
    def g(x, y):
        z = fn(x, y)
        d = np.minimum.reduce([x - x0, x1 - x, y - y0, y1 - y])
        t = np.clip(d / margin, 0, 1)
        t = t * t * (3 - 2 * t)
        return z_edge + (z - z_edge) * t
    return g


def roof_plane(B, x0, x1, y0, y1, z, thick=0.45, fascia=0.2, recess=0.22, mat="white_roof", fascia_mat="bronze_dark",
               soffit="soffit", core=None):
    """A thin-edged flat roof: the structural slab (z .. z+thick-fascia) is held back `recess` from the edge so
    that only a slim fascia band reads at the perimeter, with a shadow line beneath it; a continuous soffit runs
    under the whole plane, inside and out. `core` (x0, x1, y0, y1) limits the deep slab (cantilevers taper)."""
    S, F = B.mb("structure"), B.mb("frames")
    zt = z + thick
    cx0, cx1, cy0, cy1 = core or (x0 + recess, x1 - recess, y0 + recess, y1 - recess)
    S.box(cx0, cx1, cy0, cy1, z, zt - fascia, mat)
    S.box(x0, x1, y0, y1, zt - fascia, zt - 0.02, mat)
    for (a0, a1, b0, b1) in ((x0, x1, y0, y0 + 0.03), (x0, x1, y1 - 0.03, y1), (x0, x0 + 0.03, y0, y1), (x1 - 0.03, x1, y0, y1)):
        F.box(a0, a1, b0, b1, zt - fascia - 0.005, zt + 0.02, fascia_mat)
    if soffit:
        so = B.mb("soffit")
        so.box(cx0 + 0.01, cx1 - 0.01, cy0 + 0.01, cy1 - 0.01, z - 0.015, z, soffit)
        so.box(x0 + 0.03, x1 - 0.03, y0 + 0.03, y1 - 0.03, zt - fascia - 0.015, zt - fascia, soffit)


def plinth(B, x0, x1, y0, y1, ztop, mat="concrete_warm", gap=0.3, depth=0.6, slab=0.25):
    """A floor slab that hovers over the ground on a recessed base (deep shadow gap)."""
    S = B.mb("structure")
    S.box(x0, x1, y0, y1, ztop - slab, ztop, mat)
    S.box(x0 + gap, x1 - gap, y0 + gap, y1 - gap, ztop - slab - depth, ztop - slab, "int_dark")


def thin_points(rng, pts, cam, near=20.0, power=1.3, maxd=1e9):
    """Thin scattered points with distance from the camera (keeps density where it is seen)."""
    pts = np.asarray(pts, float).reshape(-1, 3)
    d = np.hypot(pts[:, 0] - cam[0], pts[:, 1] - cam[1])
    keep = (rng.random(len(pts)) < np.clip((near / np.maximum(d, 1.0)) ** power, 0, 1)) & (d < maxd)
    return pts[keep]


def tube(mb, pts, radii, mat, n=7, cap=True, rnd=None):
    """A tube along a polyline (parallel-transport frames), radius per point."""
    P = np.asarray(pts, float)
    R = np.broadcast_to(np.asarray(radii, float), (len(P),))
    T = np.gradient(P, axis=0)
    T /= np.maximum(np.linalg.norm(T, axis=1, keepdims=True), 1e-9)
    a = np.array([1.0, 0.0, 0.0]) if abs(T[0][0]) < 0.9 else np.array([0.0, 1.0, 0.0])
    nn = np.cross(T[0], a)
    nn /= np.linalg.norm(nn)
    ang = np.linspace(0, 2 * math.pi, n, endpoint=False)
    rings = []
    for i in range(len(P)):
        nn = nn - T[i] * np.dot(nn, T[i])
        nn /= max(np.linalg.norm(nn), 1e-9)
        bn = np.cross(T[i], nn)
        rings.append(P[i] + R[i] * (np.cos(ang)[:, None] * nn + np.sin(ang)[:, None] * bn))
    mb.loft(rings, mat, closed=True, smooth=True, rnd=rnd)
    if cap:
        mb.fill(rings[-1], mat, True, rnd)


def leaf(mb, p0, d, length, width, mat, droop=0.0, segs=3, fold=0.0, shape="linear", rnd=None):
    """A single leaf blade from p0 along d: linear (yucca), lanceolate (agave, folded into a V)."""
    p0 = np.asarray(p0, float)
    d = np.asarray(d, float)
    d = d / max(np.linalg.norm(d), 1e-9)
    side = np.cross(d, (0.0, 0.0, 1.0))
    if np.linalg.norm(side) < 1e-3:
        side = np.array([1.0, 0.0, 0.0])
    side /= np.linalg.norm(side)
    nrm = np.cross(side, d)
    V, F = [], []
    k = 3 if fold else 2
    for s in range(segs + 1):
        t = s / segs
        c = p0 + d * length * t + np.array([0, 0, -droop * length * t * t])
        if shape == "lance":
            w = width * (1 - t) ** 0.8 * (0.55 + 0.45 * min(1.0, t / 0.3)) + 0.001
        else:
            w = width * (1 - t) ** 0.6 + 0.0008
        if fold:
            V += [c - side * w, c - nrm * fold * w, c + side * w]
        else:
            V += [c - side * w, c + side * w]
    for s in range(segs):
        i = s * k
        if fold:
            F += [[i, i + 1, i + 4, i + 3], [i + 1, i + 2, i + 5, i + 4]]
        else:
            F += [[i, i + 1, i + 3, i + 2]]
    mb.add(np.array(V), F, mat, rnd, smooth=True)


def _unit(v):
    v = np.asarray(v, float)
    return v / max(np.linalg.norm(v), 1e-9)


def _rosette_tip(mb, rng, p, d, n_live=210, n_dead=170, Llive=(0.24, 0.38), Ldead=(0.2, 0.32), w=0.012, skirt=0.9,
                 live="jt_leaf", dead="jt_dead"):
    """A Joshua-tree / yucca leaf head at p (branch direction d): a burst of stiff live leaves and, below it, the
    reflexed skirt of dead leaves hanging against the branch."""
    d = _unit(d)
    for _ in range(n_live):
        r = _unit(rng.normal(0, 1, 3))
        dd = _unit(r + d * 0.7 + np.array([0, 0, 0.25]))
        leaf(mb, p + dd * 0.02, dd, rng.uniform(*Llive), w * rng.uniform(0.8, 1.2), live, droop=0.05, segs=2)
    for _ in range(n_dead):
        s = rng.uniform(0.04, skirt)
        q = p - d * s
        r = _unit(rng.normal(0, 1, 3))
        r[2] = 0
        dd = _unit(_unit(r) * 0.55 + np.array([0, 0, -1.0]) + rng.normal(0, 0.15, 3))
        leaf(mb, q + _unit(r) * 0.03, dd, rng.uniform(*Ldead), w * 0.9, dead, droop=0.0, segs=2)


def joshua_tree(mb, rng, height):
    """Yucca brevifolia: a corky trunk that forks repeatedly at elbows, each branch ending in a leaf head."""
    trunk_h = height * rng.uniform(0.36, 0.52)
    r0 = 0.07 + 0.016 * height
    lean = rng.normal(0, 0.07, 2)
    tz = np.linspace(0, 1, 6)
    pts = np.c_[lean[0] * trunk_h * tz ** 1.5, lean[1] * trunk_h * tz ** 1.5, trunk_h * tz]
    tube(mb, pts, r0 * (1.3 - 0.3 * tz) * (1 + 0.25 * (tz < 0.1)), "jt_bark", n=9, cap=False)
    seg_len = (height - trunk_h) / 2.6

    def branch(p, d, r, depth):
        k = 1 if depth >= 2 and rng.random() < 0.5 else rng.choice([2, 2, 3])
        az0 = rng.uniform(0, 2 * math.pi)
        for j in range(k):
            az = az0 + 2 * math.pi * j / k + rng.normal(0, 0.35)
            tilt = math.radians(rng.uniform(28, 62)) if k > 1 else math.radians(rng.uniform(5, 25))
            out = np.array([math.cos(az), math.sin(az), 0.0])
            dc = _unit(d * math.cos(tilt) + out * math.sin(tilt))
            Lb = seg_len * rng.uniform(0.6, 1.15)
            de = _unit(dc + np.array([0, 0, rng.uniform(0.3, 0.9)]))
            t = np.linspace(0, 1, 5)[:, None]
            c1 = p + dc * Lb * 0.55
            e = c1 + de * Lb * 0.55
            q = (1 - t) ** 2 * p + 2 * (1 - t) * t * c1 + t * t * e
            tube(mb, q, np.linspace(r, r * 0.78, 5), "jt_bark", n=8, cap=False)
            if depth < 2 and (depth == 0 or rng.random() < 0.55) and e[2] < height - 0.5:
                branch(e, de, r * 0.78, depth + 1)
            else:
                _rosette_tip(mb, rng, e, de, skirt=min(1.3, Lb * 0.95))
    branch(pts[-1], _unit(pts[-1] - pts[-2]), r0 * 0.95, 0)


def yucca(mb, rng, height, stems=None):
    """Mojave yucca: one to three unbranched stems, long bayonet leaves at the top over a deep dead skirt."""
    stems = stems or rng.choice([1, 1, 2, 3])
    for s in range(stems):
        h = height * rng.uniform(0.6, 1.0)
        az = rng.uniform(0, 2 * math.pi)
        lean = 0.0 if stems == 1 else rng.uniform(0.08, 0.22)
        top = np.array([math.cos(az) * lean * h, math.sin(az) * lean * h, h - 0.35])
        pts = np.linspace((0.0, 0.0, 0.0), top, 5)
        tube(mb, pts, np.linspace(0.09, 0.07, 5), "jt_bark", n=8, cap=False)
        _rosette_tip(mb, rng, top, _unit(top + np.array([0, 0, 0.5])), n_live=120, n_dead=200, Llive=(0.45, 0.7),
                     Ldead=(0.35, 0.55), w=0.024, skirt=min(h * 0.75, 1.6))


def agave(mb, rng, size, mat="agave", narrow=False):
    """A rosette (golden-angle phyllotaxis): outer leaves spread low and droop, inner leaves rise; lanceolate,
    channelled leaves (or narrow linear ones for a chaparral yucca, narrow=True)."""
    n = int(rng.integers(26, 38)) if not narrow else int(rng.integers(110, 160))
    for i in range(n):
        f = i / n
        th = i * 2.39996 + rng.normal(0, 0.05)
        el = math.radians(8 + 72 * f ** 0.8 + rng.normal(0, 4)) if not narrow else math.radians(rng.uniform(-5, 85))
        L_ = size * (1.0 - 0.45 * f) * rng.uniform(0.85, 1.1) if not narrow else size * rng.uniform(0.7, 1.0)
        d = np.array([math.cos(th) * math.cos(el), math.sin(th) * math.cos(el), math.sin(el)])
        p = np.array([math.cos(th), math.sin(th), 0.0]) * 0.04 * size + np.array([0, 0, 0.03])
        if narrow:
            leaf(mb, p, d, L_, 0.012 * size / 0.7, mat, droop=0.05, segs=3)
        else:
            leaf(mb, p, d, L_, 0.11 * size, mat, droop=0.35 * (1 - f), segs=5, fold=0.5, shape="lance")


def ocotillo(mb, rng, height):
    """Fouquieria splendens: a fountain of slender unbranched canes, a few tipped with scarlet flower spikes."""
    n = int(rng.integers(12, 24))
    for i in range(n):
        az = rng.uniform(0, 2 * math.pi)
        el = math.radians(rng.uniform(62, 86))
        h = height * rng.uniform(0.6, 1.0)
        out = np.array([math.cos(az), math.sin(az), 0.0])
        t = np.linspace(0, 1, 8)[:, None]
        base = out * rng.uniform(0.02, 0.12)
        d0 = np.array([math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el)])
        pts = base + d0 * h * t + out * (0.12 * h * t ** 2) + rng.normal(0, 0.02, (8, 3)) * t
        tube(mb, pts, np.linspace(0.028, 0.009, 8), "ocotillo", n=5, cap=False)
        if rng.random() < 0.35:
            tip = pts[-1]
            tube(mb, [tip, tip + _unit(pts[-1] - pts[-2]) * 0.18], [0.02, 0.006], "ocotillo_flower", n=5)


def barrel_cactus(mb, rng, height):
    """Ferocactus cylindraceus: a ribbed barrel, the rib crests carrying the red-gold spines."""
    R = height * rng.uniform(0.32, 0.42)
    ribs = int(rng.integers(18, 26))
    nz, na = 14, ribs * 4
    t = np.linspace(0, 1, nz)
    prof = np.sqrt(np.clip(1 - (1 - np.clip(t / 0.08, 0, 1)) ** 2, 0.05, 1)) * (1 - 0.65 * np.clip((t - 0.7) / 0.3, 0, 1) ** 2)
    ang = np.linspace(0, 2 * math.pi, na, endpoint=False)
    rib = 1 + 0.09 * np.cos(ribs * ang)
    lean = rng.normal(0, 0.05, 2)
    rings = [np.c_[R * prof[j] * rib * np.cos(ang) + lean[0] * height * t[j],
                   R * prof[j] * rib * np.sin(ang) + lean[1] * height * t[j], np.full(na, height * t[j] - 0.04)]
             for j in range(nz)]
    mb.loft(rings, "cactus", closed=True, smooth=True)
    mb.fill(rings[-1], "cactus", True)
    for j in range(2, nz - 1, 2):            # spine clusters along each rib crest
        for k in range(0, na, 4):
            p = rings[j][k]
            o = _unit(np.r_[p[:2] - lean * height * t[j], 0.25])
            leaf(mb, p, o + rng.normal(0, 0.25, 3), 0.05, 0.006, "cactus_spine", segs=1)


def boulder(mb, rng, size, flat=0.7, e=2.7, rough=0.15):
    """A weathered granite corestone: a rounded superellipsoid with lumpy, jointed relief, flattened base."""
    nu, nv = 36, 20
    u = np.linspace(0, 2 * math.pi, nu, endpoint=False)
    v = np.linspace(-math.pi / 2 + 0.05, math.pi / 2 - 0.05, nv)
    U, Vv = np.meshgrid(u, v)
    cu, su, cv, sv = np.cos(U), np.sin(U), np.cos(Vv), np.sin(Vv)
    sgn = lambda a, p: np.sign(a) * np.abs(a) ** p
    ax = np.array([1.0, rng.uniform(0.7, 1.0), rng.uniform(0.55, 0.85) * flat / 0.7]) * size / 2
    X = ax[0] * sgn(cv, 2 / e) * sgn(cu, 2 / e)
    Y = ax[1] * sgn(cv, 2 / e) * sgn(su, 2 / e)
    Z = ax[2] * sgn(sv, 2 / e)
    P = np.stack([X, Y, Z], -1)
    dirs = rng.normal(0, 1, (6, 3))
    disp = np.zeros(X.shape)
    for k, dv in enumerate(dirs):
        f = (1.0 + k * 1.1) / size
        disp += np.sin(P @ dv * f + rng.uniform(0, 6)) / (1 + k)
    P = P * (1 + rough * disp)[..., None]
    P[..., 2] = np.where(P[..., 2] < 0, P[..., 2] * 0.5, P[..., 2])
    P[..., 2] -= P[..., 2].min() + 0.1 * ax[2]
    rings = [P[j] for j in range(nv)]
    mb.loft(rings, "boulder", closed=True, smooth=True)
    mb.fill(rings[-1], "boulder", True)
    mb.fill(rings[0], "boulder", False)

# ---------------------------------------------------------------------------------------------- 1 desert (Palm Springs)
@house(1, "Casa Horizonte", "Desert residence (ledgestone walls, cantilevered roof planes)")
def h01(B):
    """Palm Springs. Four ledgestone walls pinwheel out from a stone hearth and run on into the desert as garden
    walls; three thin white roof planes at different heights turn around the hearth, each cantilevering past the
    glass in its own direction. The main suite floats over a reflecting pool on recessed piers. The San Jacinto
    massif closes the view north."""
    B.int_power = 1.2
    desert_mats(haze=(0.7, 0.76, 0.84), rock_tint=(0.95, 0.84, 0.74))
    G0 = (-170, 170, -150, 200)
    nat = lambda x, y: 0.008 * y + 0.5 * (vfbm(x, y, 40, 4, 31) - 0.5) + 0.2 * (vfbm(x, y, 8, 3, 7) - 0.5)

    def site(x, y):
        z = nat(x, y)
        pad = (x > -50) & (x < 30) & (y > -30) & (y < 20)
        w = np.clip(np.minimum.reduce([x + 54, 34 - x, y + 34, 24 - y]) / 4.0, 0, 1)
        z = np.where(pad, 0.0, z * (1 - w))
        sunk = (x > -46) & (x < -24) & (y > -17) & (y < -2.5)                     # the sunken water court
        return np.where(sunk, -0.3, z)
    zf = edge_fade(site, *G0, 40.0)
    heightfield(B, "terrain", zf, *G0, 0.7, "desert_floor")
    far_plain(B, "valley_floor", hole=(G0[0] + 1, G0[1] - 1, G0[2] + 1, G0[3] - 1))
    mountain_range(B, "far_rock", -30000, 30000, 3000, 16000, 2600, 8200, 2400, seed=12, base=-0.6, front=3400)
    mountain_range(B, "far_rock", -60000, 60000, 18000, 40000, 2600, 30000, 6000, seed=2, base=-0.6, key="mountains2")

    S, W, F, G, I = B.mb("structure"), B.mb("walls"), B.mb("frames"), B.mb("glass"), B.mb("interior")
    z0 = 0.25
    # the hearth: a ledgestone mass rising through the roofs
    W.box(-2.2, 2.2, -1.6, 1.6, -0.3, 7.4, "ledgestone")
    S.box(-2.35, 2.35, -1.75, 1.75, 7.4, 7.52, "concrete_warm")
    # four walls pinwheeling from the hearth, 3.2 m where they carry roof, 1.0 m where they run into the desert
    for (x0, x1, y0, y1, zt) in [(2.2, 20.0, -0.3, 0.3, 3.2), (20.0, 36.0, -0.3, 0.3, 1.0),
                                 (-17.0, -2.2, 1.0, 1.6, 3.6), (-24.0, -17.0, 1.0, 1.6, 3.0), (-50.0, -24.0, 1.0, 1.6, 1.0),
                                 (1.0, 1.6, 1.6, 14.0, 3.2), (1.0, 1.6, 14.0, 30.0, 1.0),
                                 (-1.6, -1.0, -9.0, -1.6, 3.6), (-1.6, -1.0, -27.0, -9.0, 1.0)]:
        W.box(x0, x1, y0, y1, -0.3, zt, "ledgestone")
        W.box(x0 - 0.02, x1 + 0.02, y0 - 0.02, y1 + 0.02, zt, zt + 0.06, "concrete_warm")       # cast coping
    # living (south-west quadrant): the highest plane, cantilevering 8 m west and 6 m south
    plinth(B, -17.0, -1.6, -9.4, 1.0, z0, "travertine")
    glazing(F, G, (-17.0, -9.0), (-1.6, -9.0), z0, 3.6, panel=3.0, slide=True, frame="bronze_dark", mull=(0.04, 0.1))
    glazing(F, G, (-17.0, -9.0), (-17.0, 1.0), z0, 3.6, panel=3.3, frame="bronze_dark", mull=(0.04, 0.1))
    roof_plane(B, -25.0, 0.4, -15.0, 2.4, 3.6, 0.5, mat="white_roof", fascia_mat="white_roof", soffit="white_roof",
               core=(-24.0, 0.0, -14.0, 2.0))
    furnish(B, Frame2((-17.0, -8.9), 0.0), 15.4, 9.6, z0, 3.3, "living", B.rng, back=None, ceiling=False)
    # dining and kitchen (south-east): a lower plane slipping under the first, cantilevering south over the pool
    plinth(B, -1.0, 20.0, -7.4, -0.3, z0, "travertine")
    glazing(F, G, (-1.0, -7.0), (20.0, -7.0), z0, 3.2, panel=3.0, slide=True, frame="bronze_dark", mull=(0.04, 0.1))
    W.box(19.4, 20.0, -7.0, -0.3, -0.3, 3.2, "ledgestone")
    roof_plane(B, -1.2, 23.0, -12.5, 1.2, 3.2, 0.4, mat="white_roof", fascia_mat="white_roof", soffit="white_roof",
               core=(-1.0, 22.0, -11.5, 1.0))
    furnish(B, Frame2((-1.0, -6.9), 0.0), 9.0, 6.5, z0, 2.9, "kitchen", B.rng, back=None, ceiling=False)
    furnish(B, Frame2((8.2, -6.9), 0.0), 11.2, 6.5, z0, 2.9, "living", B.rng, back=None, ceiling=False)
    # bedrooms (north): the third plane, mostly hidden behind the walls
    plinth(B, -22.0, 18.0, 1.6, 12.0, z0, "travertine")
    W.box(-22.0, 18.0, 11.4, 12.0, -0.3, 3.2, "ledgestone")
    roof_plane(B, -24.0, 20.0, 0.3, 15.0, 3.2, 0.4, mat="white_roof", fascia_mat="white_roof", soffit="white_roof")
    # the floating suite: a white box over the sunken water court, glazed west and south in deep frames
    bx0, bx1, by0, by1, bz = -44.0, -27.0, -7.0, 3.0, 1.15
    S.box(-41.0, -39.6, -3.0, 0.6, -0.9, bz - 0.3, "ledgestone")                          # recessed stone piers
    S.box(-32.0, -30.6, -3.0, 0.6, -0.9, bz - 0.3, "ledgestone")
    S.box(bx0, bx1, by0, by1, bz - 0.3, bz, "white_roof")
    W.box(bx0, bx1, by1 - 0.35, by1, bz, bz + 3.0, "stucco_sand")
    W.box(bx1 - 0.35, bx1, by0, by1, bz, bz + 3.0, "stucco_sand")
    # south face: stucco with a long deep-framed horizontal window
    ox0, ox1 = bx0 + 1.2, bx1 - 2.4
    for (x0_, x1_, z0_, z1_) in [(bx0, ox0, bz, bz + 3.0), (ox1, bx1 - 0.35, bz, bz + 3.0), (ox0, ox1, bz, bz + 0.45),
                                 (ox0, ox1, bz + 2.65, bz + 3.0)]:
        W.box(x0_, x1_, by0, by0 + 0.35, z0_, z1_, "stucco_sand")
    for (x0_, x1_, z0_, z1_) in [(ox0 - 0.25, ox0, bz + 0.2, bz + 2.9), (ox1, ox1 + 0.25, bz + 0.2, bz + 2.9),
                                 (ox0 - 0.25, ox1 + 0.25, bz + 0.2, bz + 0.45), (ox0 - 0.25, ox1 + 0.25, bz + 2.65, bz + 2.9)]:
        S.box(x0_, x1_, by0 - 0.7, by0, z0_, z1_, "white_roof")
    glazing(F, G, (ox0, by0 + 0.12), (ox1, by0 + 0.12), bz + 0.45, bz + 2.65, panel=2.9, frame="bronze_dark", mull=(0.04, 0.1))
    # west face: solid stucco with one deep-framed picture window on the desert
    for (y0_, y1_, z0_, z1_) in [(by0 + 0.35, by0 + 1.6, bz, bz + 3.0), (by0 + 7.4, by1 - 0.35, bz, bz + 3.0),
                                 (by0 + 1.6, by0 + 7.4, bz, bz + 0.45), (by0 + 1.6, by0 + 7.4, bz + 2.65, bz + 3.0)]:
        W.box(bx0, bx0 + 0.35, y0_, y1_, z0_, z1_, "stucco_sand")
    for (y0_, y1_, z0_, z1_) in [(by0 + 1.35, by0 + 1.6, bz + 0.2, bz + 2.9), (by0 + 7.4, by0 + 7.65, bz + 0.2, bz + 2.9),
                                 (by0 + 1.35, by0 + 7.65, bz + 0.2, bz + 0.45), (by0 + 1.35, by0 + 7.65, bz + 2.65, bz + 2.9)]:
        S.box(bx0 - 0.7, bx0, y0_, y1_, z0_, z1_, "white_roof")
    glazing(F, G, (bx0 + 0.12, by0 + 1.6), (bx0 + 0.12, by0 + 7.4), bz + 0.45, bz + 2.65, panel=3.0, frame="bronze_dark",
            mull=(0.04, 0.1))
    roof_plane(B, bx0 - 2.6, bx1 + 0.6, by0 - 3.0, by1 + 0.6, bz + 3.0, 0.38, mat="white_roof", fascia_mat="white_roof",
               soffit="white_roof", core=(bx0, bx1, by0, by1))
    furnish(B, Frame2((bx0 + 0.2, by0 + 0.2), 0.0), bx1 - bx0 - 0.6, by1 - by0 - 0.6, bz, 2.95, "bedroom", B.rng,
            back=None, ceiling=False)
    # a glazed gallery joins the suite to the living room along the west wall
    plinth(B, -27.0, -17.0, -1.6, 1.0, z0 + 0.45, "travertine")
    glazing(F, G, (-27.0, -1.6), (-17.0, -1.6), z0 + 0.45, 3.0, panel=2.5, frame="bronze_dark", mull=(0.04, 0.1))
    roof_plane(B, -27.4, -16.6, -2.6, 1.6, 3.0, 0.3, mat="white_roof", fascia_mat="white_roof", soffit="white_roof")
    # the water court under the suite and a long pool on the terrace
    wc = B.mb("water", bevel=0.0)
    B.mb("pooltile", bevel=0.0).box(-45.0, -24.0, -16.0, -2.5, -1.1, -0.95, "int_dark")
    wc.box(-45.0, -24.0, -16.0, -2.5, -0.95, -0.1, "pool")
    for (a0, a1, b0, b1) in [(-45.4, -23.6, -16.4, -16.0), (-45.4, -45.0, -16.0, -2.5), (-24.0, -23.6, -16.0, -2.5)]:
        S.box(a0, a1, b0, b1, -1.1, -0.3, "concrete_warm")
    T = B.mb("terrace", bevel=0.0)
    slab_around(T, (-24.0, 24.0, -22.0, -9.4), (1.0, 22.0, -19.5, -15.6), z0 - 0.25, z0, "travertine")
    T.box(-23.7, 23.7, -21.7, -9.7, -0.6, z0 - 0.25, "int_dark")
    pool(B.mb("pooltile", bevel=0.0), 1.0, 22.0, -19.5, -15.6, z0, 1.4, 0.0, "travertine", water_drop=0.03,
         wm=B.mb("water", bevel=0.0))
    B.place("lounge", (6.0, -13.0), z0, math.radians(190))
    B.place("lounge", (7.5, -12.6), z0, math.radians(175))
    B.place("outdoor_set", (-20.0, -12.0), z0, 0.2)
    # interior light fittings in the soffits
    for (u0, u1, v0, v1, z) in [(-17.0, -1.6, -9.0, 1.0, 3.6), (-1.0, 19.4, -7.0, -0.3, 3.2)]:
        for u in np.arange(u0 + 1.4, u1 - 0.5, 2.6):
            for v in np.arange(v0 + 1.5, v1 - 0.4, 2.6):
                I.box(u - 0.05, u + 0.05, v - 0.05, v + 0.05, z - 0.02, z - 0.015, "downlight")
    cam = (-50.0, -64.0, 1.6)
    # planted desert garden: decomposed granite, agave drifts, barrel cactus, ocotillo, desert trees, boulders
    if not ARGS.noveg:
        rng = B.rng
        beds = lambda x, y: ((y < -22.6) & (y > -30) & (x > -23) & (x < 28)) | ((x < -46.2) & (x > -54) & (y > -20) & (y < 6))
        pts = scatter_pts(rng, (-54, 28, -30, 6), 900, beds, zf)
        B.flora_scatter("garden_agave", "agave", pts[:60], scale=(0.8, 1.4))
        B.flora_scatter("garden_barrel", "barrel", pts[60:95], scale=(0.6, 1.0))
        B.plants("garden_rocks", ["namaqualand_boulder_02", "namaqualand_boulder_04"], pts[95:115], height=0.7,
                 scale=(0.5, 1.6), sink=0.15)
        B.flora_scatter("ocotillo_specimen", "ocotillo", np.array([[-27.5, -24.5, 0.0], [25.0, -24.0, 0.0],
                                                                    [-50.0, -14.0, 0.0], [31.0, -6.0, 0.0]]))
        B.plants("palo_verde", ["searsia_burchellii"], np.array([[27.0, -13.0, 0.0], [-49.0, 7.0, 0.0], [-28.0, 9.0, 0.0]]),
                 height=5.0, scale=(0.9, 1.1))
        fg = scatter_pts(rng, (-62, -20, -64, -40), 60, lambda x, y: np.hypot(x + 50, y + 64) > 7, zf)
        B.plants("creosote_fg", ["searsia_lucida"], fg[:22], height=1.4, scale=(0.6, 1.3))
        B.plants("rocks_fg", ["namaqualand_boulder_04", "namaqualand_boulder_05"], fg[22:40], height=0.5,
                 scale=(0.4, 1.4), sink=0.12)
    house_zone = lambda x, y: ~((x > -56) & (x < 30) & (y > -31) & (y < 20))
    desert_planting(B, zf, cam, house_zone, G0, joshua=0, yucca=30, creosote=1600, grass=1.6, barrel=80,
                    ocotillo=70, agave=70, rocks=160)
    B.finish()
    sky("qwantani_morning_puresky", 118.0, 1.0)
    camera(cam, (-21.0, -3.0), focal=50.0, shift=(0.0, 0.035))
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


@house(2, "The Terraced Residence", "Hillside residence (stepped terraces, dry-laid stone)")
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


# ---------------------------------------------------------------------------------------------- 3 hillside (Bel Air)
def light_scoop(mb, xc, width, ys, zr, R, t=0.18, mat="plaster", n=14):
    """A north-light scoop on a flat roof: a quarter-round shell rising from the roof at y = ys and curving up and
    over to a vertical glazed mouth facing north at y = ys + R, end walls flat."""
    th = np.linspace(0, math.pi / 2, n)
    yo, zo = ys + R - R * np.cos(th), zr + R * np.sin(th)                       # outer arc
    yi, zi = ys + R - (R - t) * np.cos(th), zr + (R - t) * np.sin(th)           # inner arc
    x0, x1 = xc - width / 2, xc + width / 2
    out = [np.c_[np.full(n, x), yo, zo] for x in (x0, x1)]
    inn = [np.c_[np.full(n, x), yi, zi] for x in (x0 + t, x1 - t)]
    mb.loft([out[0], out[1]], mat, closed=False, smooth=True)
    mb.loft([inn[1], inn[0]], mat, closed=False, smooth=True)
    for xa, xb in ((x0, x0 + t), (x1 - t, x1)):                               # end walls: solid quarter discs, t thick
        for x, up in ((xa, False), (xb, True)):
            ring = np.r_[np.c_[np.full(n, x), yo, zo], [[x, ys + R, zr]]]
            k = len(ring)
            mb.add(np.r_[ring.mean(0, keepdims=True), ring], [[0, i + 1, (i + 1) % k + 1] if up else [0, (i + 1) % k + 1, i + 1]
                                                               for i in range(k)], mat)


@house(3, "Casa de Luz", "Hillside residence (north-light scoops, board-formed concrete)")
def h03(B):
    """Bel Air. A board-formed concrete podium is set into the chaparral slope and its walls continue along the
    contours as slate retaining walls. Above it a long white bar opens south to the canyon behind a deep balcony;
    six curved scoops on its roof face north and wash the rooms with even north light. A pool terrace extends
    the bar west over the hillside, its edge falling away to the canyon."""
    B.int_power = 1.0
    M["chaparral_ground"] = M.ground("chaparral_ground", [("dry_decay_leaves", 2.5, (0.6, 0.6, 0.55)),
                                                         ("forest_ground_04", 3.0, (0.78, 0.74, 0.62))], 0.07, 0.36, 0.56)
    M["canyon"] = M.mountain("canyon", (0.05, 0.048, 0.035), (0.11, 0.1, 0.075), (0.045, 0.055, 0.028), d0=400.0,
                             d1=16000.0, hmax=0.6)
    G0 = (-160, 140, -120, 170)

    def nat(x, y):
        z = 0.24 * np.minimum(y, 18) + 0.05 * np.maximum(y - 18, 0) + 1.6 * (vfbm(x, y, 30, 4, 51) - 0.5) \
            + 3.0 * (vfbm(x, y, 90, 2, 52) - 0.5)
        return z + 19.0 * np.exp(-(((x + 66) / 30) ** 2 + ((y + 46) / 20) ** 2))      # the neighbouring spur

    def site(x, y):
        z = nat(x, y)
        podium = (x > -36.5) & (x < 21) & (y > -6.5) & (y < 16.5)
        z = np.where(podium, np.minimum(z, -0.05), z)
        below = (x > -40) & (x < 25) & (y > -14) & (y <= -6.5)
        return np.where(below, np.minimum(z, -1.4 + 0.24 * (y + 6.5)), z)
    zf = site
    heightfield(B, "terrain", zf, *G0, 0.6, "chaparral_ground")
    mountain_range(B, "canyon", -9000, 9000, -9000, -1200, 420, -3200, 900, seed=55, base=-40.0, front=None,
                   key="ridge_s", nx=700, ny=200)
    mountain_range(B, "canyon", -8000, 8000, 900, 6000, 520, 2600, 900, seed=57, base=-10.0, front=600, key="ridge_n",
                   nx=700, ny=200)
    B.mb("canyon_floor", bevel=0.0).box(-9000, 9000, -9000, -1200, -60, -40, "canyon")

    S, W, F, G, I = B.mb("structure"), B.mb("walls"), B.mb("frames"), B.mb("glass"), B.mb("interior")
    # podium: board-formed concrete, recessed glazing, set into the slope
    W.box(-20.0, 18.0, 13.0, 13.6, -0.3, 3.3, "concrete_board")
    W.box(-20.0, -19.4, 0.0, 13.0, -0.3, 3.3, "concrete_board")
    W.box(17.4, 18.0, 0.0, 13.0, -0.3, 3.3, "concrete_board")
    for x in (-8.0, 5.0):
        W.box(x - 0.3, x + 0.3, 0.0, 13.0, -0.3, 3.3, "concrete_board")
    glazing(F, G, (-19.4, 1.4), (17.4, 1.4), 0.0, 3.3, panel=2.6, frame="steel_dark", slide=True)
    S.box(-20.4, 18.4, -0.6, 13.6, 3.3, 3.75, "concrete_board")                    # main floor slab, a 2 m balcony
    furnish(B, Frame2((-19.4, 1.5), 0.0), 11.0, 11.0, 0.02, 3.25, "living", B.rng, back=None, ceiling=True)
    furnish(B, Frame2((-7.7, 1.5), 0.0), 12.4, 11.0, 0.02, 3.25, "study", B.rng, back=None, ceiling=True, lights=False)
    furnish(B, Frame2((5.3, 1.5), 0.0), 12.0, 11.0, 0.02, 3.25, "bedroom", B.rng, back=None, ceiling=True)
    # the white bar
    zm, zc = 3.75, 7.0
    W.box(-20.4, 18.4, 13.0, 13.6, zm, zc, "plaster")
    W.box(-20.4, -19.8, 3.4, 13.0, zm, zc, "plaster")
    W.box(17.8, 18.4, 3.4, 13.0, zm, zc, "plaster")
    glazing(F, G, (-19.8, 3.4), (17.8, 3.4), zm, zc, panel=2.4, frame="steel_dark", slide=True, mull=(0.04, 0.1))
    balustrade(F, G, (-20.3, -0.5), (18.3, -0.5), zm, 1.05)
    S.box(-20.6, 18.6, -0.8, 13.8, zc, zc + 0.45, "plaster")                     # roof slab, 3.8 m over the balcony
    B.mb("soffit").box(-20.55, 18.55, -0.75, 3.4, zc - 0.02, zc, "soffit")
    I.box(-19.8, 17.8, 3.4, 13.0, zc - 0.03, zc - 0.01, "soffit")
    furnish(B, Frame2((-19.8, 3.5), 0.0), 15.0, 9.4, zm, zc - zm - 0.05, "living", B.rng, back="int_wall",
            ceiling=False)
    furnish(B, Frame2((-4.6, 3.5), 0.0), 9.0, 9.4, zm, zc - zm - 0.05, "kitchen", B.rng, back="int_walnut", ceiling=False)
    furnish(B, Frame2((4.6, 3.5), 0.0), 13.0, 9.4, zm, zc - zm - 0.05, "bedroom", B.rng, back="int_wall", ceiling=False)
    curtain(I, (15.0, 3.6), (17.6, 3.6), zm + 0.03, zc - 0.05)
    # six north-light scoops on the roof, glazed mouths facing the hill
    sc = B.mb("scoops", bevel=0.0)
    for k, xc in enumerate(np.arange(-15.5, 16.0, 6.2)):
        light_scoop(sc, xc, 3.8, 5.2, zc + 0.45, 2.5)
        glazing(F, G, (xc - 1.72, 7.7), (xc + 1.72, 7.7), zc + 0.45, zc + 0.45 + 2.32, panel=1.75, frame="steel_dark",
                mull=(0.04, 0.08), sill=0.04, head=0.04)
    # the pool terrace west of the bar on a slate-clad base; infinity edge to the canyon
    S.box(-36.0, -20.4, -2.0, 13.6, -0.3, zm - 0.3, "slate_wall")
    T = B.mb("terrace", bevel=0.0)
    slab_around(T, (-36.0, -20.4, -2.0, 13.6), (-34.6, -21.6, -1.4, 2.6), zm - 0.3, zm, "travertine")
    pool(B.mb("pooltile", bevel=0.0), -34.6, -21.6, -1.4, 2.6, zm, 1.3, 0.0, "travertine", water_drop=0.0,
         wm=B.mb("water", bevel=0.0))
    balustrade(F, G, (-36.0, 13.4), (-36.0, 4.0), zm, 1.05)
    B.place("lounge", (-30.0, 5.0), zm, math.radians(180))
    B.place("lounge", (-28.4, 5.0), zm, math.radians(185))
    B.place("outdoor_set", (-24.0, 9.0), zm, 0.0)
    # podium forecourt and slate retaining walls stepping down the slope along the contours
    P = B.mb("paving", bevel=0.0)
    P.box(-20.0, 18.0, -6.0, 0.0, -0.3, 0.02, "travertine")
    for (x0, x1, y0, y1, zb, zt) in [(-40.0, 25.0, -6.6, -6.0, -3.2, 0.2), (-40.0, -39.4, -6.0, 16.0, -3.2, 0.2),
                                     (-44.0, 30.0, -14.6, -14.0, -6.0, -2.9), (18.0, 30.0, 13.0, 13.6, -0.3, 3.3)]:
        W.box(x0, x1, y0, y1, zb, zt, "slate_wall")
    B.mb("bed", bevel=0.0).box(-44.0, 30.0, -14.0, -6.6, -3.5, -1.45, "chaparral_ground")
    cam = (-58.0, -40.0, float(nat(np.array(-58.0), np.array(-40.0))) + 1.65)
    if not ARGS.noveg:
        rng = B.rng
        bed = scatter_pts(rng, (-43.5, 29.5, -13.6, -7.0), 520, None, None)
        bed[:, 2] = -1.45
        B.plants("bed_shrubs", ["searsia_lucida", "shrub_02", "shrub_04"], bed[:200], height=1.0, scale=(0.6, 1.4))
        B.flora_scatter("bed_yucca", "chaparral_yucca", bed[200:250], scale=(0.8, 1.3))
        B.plants("bed_grass", ["grass_medium_02"], bed[250:], height=0.55, scale=(0.6, 1.3))
        B.plants("olive", ["island_tree_01"], np.array([[-37.5, -10.0, -1.45], [12.0, -10.5, -1.45]]), height=6.5,
                 scale=(0.9, 1.1))
    house_zone = lambda x, y: ~((x > -46) & (x < 31) & (y > -15) & (y < 17))
    view = lambda x, y: np.hypot(x - cam[0], y - cam[1]) > 5
    if not ARGS.noveg:
        rng = B.rng
        pts = thin_points(rng, scatter_pts(rng, G0, 36000, lambda x, y: house_zone(x, y) & view(x, y), zf), cam, 70, 1.0)
        B.plants("chaparral", ["searsia_lucida", "shrub_02", "searsia_burchellii"], pts, height=1.8, scale=(0.5, 1.5))
        pts = thin_points(rng, scatter_pts(rng, G0, 900, lambda x, y: house_zone(x, y) & view(x, y), zf), cam, 30)
        B.flora_scatter("yucca_wild", "chaparral_yucca", pts, scale=(0.7, 1.2))
        pts = scatter_pts(rng, G0, 110, lambda x, y: house_zone(x, y) & (np.hypot(x - cam[0], y - cam[1]) > 24), zf)
        treeline(B, ["island_tree_01", "island_tree_02", "island_tree_03"], pts, (6, 11))
        treeline(B, ["island_tree_02"], [(-48.0, -16.0, float(zf(np.array(-48.0), np.array(-16.0))))], (8, 9))
    B.grass("dry_grass", "dry", lambda x, y: house_zone(x, y) & view(x, y) & (vfbm(x, y, 10, 3, 61) > 0.45), zf,
            (-90, 40, -80, 30), 5.0, cam=cam, maxdist=30)
    B.finish()
    sky("rustig_koppie_puresky", 200.0, 1.0)
    camera(cam, (-8.0, 4.0), focal=35.0, shift=(0.0, -0.05))
    return dict(exposure=0.0)


# ---------------------------------------------------------------------------------------------- 4 coastal
@house(4, "The Tideline Residence", "Coastal residence (timber-finned volume over a glazed floor)")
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


@house(5, "Casa del Viento", "Sculptural coastal residence (concrete shell)")
def h05(B):
    """Pacific Palisades. A single white concrete shell, 0.3 m thick, rises and dips over a glass enclosure and
    finally bends down to the ground as its own east support; it stands on the grassland at the top of a coastal
    bluff, the ocean and a far headland behind it (v2: the generic lawn of v1 replaced by the bluff site)."""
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
    # the site: the top of a coastal bluff, grassland and sage scrub running to an irregular edge, the ocean below
    M["coast_ground"] = M.ground("coast_ground", [("sparse_grass", 3.0, (0.92, 0.88, 0.68)),
                                                 ("dry_ground_01", 3.0, (1.0, 0.94, 0.82))], 0.08, 0.45, 0.62)
    M["far_coast"] = M.mountain("far_coast", (0.05, 0.05, 0.04), (0.12, 0.11, 0.08), (0.05, 0.06, 0.03), d0=2000.0,
                                d1=42000.0, hmax=0.92)

    def site(x, y):
        z = 0.35 * (vfbm(x, y, 22, 3, 72) - 0.5) * np.clip((np.hypot(x + 1, y) - 18) / 10, 0, 1) + 0.004 * y
        e = 31.0 + 12.0 * (vfbm(x, 0 * x, 40, 3, 71) - 0.5)
        d = y - e
        z = np.where(d > 0, z - 0.8 - 37.0 * np.clip(d / 10, 0, 1) ** 0.6, z - 0.8 * np.clip((d + 7) / 7, 0, 1) ** 2)
        basin = (x > -12.2) & (x < 9.2) & (y > -11.8) & (y < -8.2)
        return np.where(basin, -1.6, z)
    heightfield(B, "terrain", site, -150, 150, -100, 70, 0.6, "coast_ground")
    B.mb("sea", bevel=0.0).box(-8000, 8000, 20, 8000, -37.0, -35.0, "sea")
    mountain_range(B, "far_coast", -45000, 7000, 18000, 46000, 750, 30000, 5200, seed=81, base=-35.0, key="headland")
    cam = (-13.0, -33.0, 2.0 + float(site(np.array(-13.0), np.array(-33.0))))
    keep = lambda x, y: ~(((x > -16.2) & (x < 14.2) & (y > -12.7) & (y < -6.2)) | ((((x + 1) / 13.6) ** 2 + (y / 6.8) ** 2) < 1.0)
                          | ((x > 14) & (x < 18) & (np.abs(y) < 7)))
    top = lambda x, y: keep(x, y) & (y < 29.0 + 12.0 * (vfbm(x, 0 * x, 40, 3, 71) - 0.5))
    garden = lambda x, y: (x > -26) & (x < 24) & (y > -23) & (y < 10)
    B.grass("coast_grass", "dry", lambda x, y: top(x, y) & ~garden(x, y) & (vfbm(x, y, 9, 3, 73) > 0.45), site,
            (-70, 70, -60, 45), 7.0, cam=cam, maxdist=30)
    B.grass("garden_grass", "coastal", lambda x, y: keep(x, y) & garden(x, y), site, (-26, 24, -23, 10), 60.0, cam=cam,
            maxdist=22)
    if not ARGS.noveg:
        rng = B.rng
        pts = thin_points(rng, scatter_pts(rng, (-120, 120, -80, 45), 6000, lambda x, y: top(x, y) & ~garden(x, y) &
                                           (np.hypot(x - cam[0], y - cam[1]) > 6), site), cam, 45, 1.1)
        B.plants("sage_scrub", ["searsia_lucida", "shrub_04", "shrub_02"], pts, height=0.75, scale=(0.5, 1.4))
        pts = thin_points(rng, scatter_pts(rng, (-120, 120, 10, 45), 5000, lambda x, y: top(x, y) & (y > 14), site), cam, 40)
        B.plants("iceplant", ["crystalline_iceplant"], pts, height=0.22, scale=(0.8, 1.8))
        pts = thin_points(rng, scatter_pts(rng, (-60, 60, -40, 40), 1600, top, site), cam, 30)
        B.plants("bunch_grass", ["grass_medium_02"], pts, height=0.7, scale=(0.6, 1.4))
        treeline(B, ["island_tree_01"], [(-26.0, -12.0, 0.0), (25.0, -4.0, 0.0)], (6.5, 8.5))
        treeline(B, ["island_tree_03"], [(30.0, 18.0, float(site(np.array(30.0), np.array(18.0)))),
                                       (38.0, 10.0, float(site(np.array(38.0), np.array(10.0)))),
                                       (-44.0, 16.0, float(site(np.array(-44.0), np.array(16.0))))], (8, 11))
        pts = scatter_pts(rng, (-26, 24, -23, 10), 420, lambda x, y: keep(x, y) & (vfbm(x, y, 6, 2, 74) > 0.55), site)
        B.plants("garden_groundcover", ["crystalline_iceplant", "shrub_04"], pts, height=0.16, scale=(0.5, 1.0))
    B.finish()
    sky("aristea_wreck_puresky", 215.0, 1.0)
    camera(cam, (1.5, 0.0), focal=38.0, shift=(0.0, 0.07))
    return dict(exposure=0.0)


# ---------------------------------------------------------------------------------------------- 6 courtyard
@house(6, "The Sycamore Court Residence", "Urban courtyard residence")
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
@house(7, "The Monolith Residence", "Cantilevered hillside residence (charred timber over glass)")
def h07(B):
    """Trousdale Estates. A charred-timber box cantilevers over a glass pavilion on a hillside pad; past the pad's
    edge the land falls away to the basin, with far ridges in the haze (v2: the lawn of v1 replaced by a dry garden
    of gravel, agave and olives, and the view)."""
    M["garden_dg"] = M.ground("garden_dg", [("gravelly_sand", 2.5, (1.0, 0.95, 0.86)), ("gravel_floor", 2.0, (0.95, 0.93, 0.9))],
                              0.12, 0.45, 0.6)
    M["hill_scrub"] = M.ground("hill_scrub", [("dry_decay_leaves", 3.0, (0.62, 0.58, 0.5)), ("forest_ground_04", 3.0, (0.7, 0.66, 0.56))],
                               0.08, 0.4, 0.6, haze=((0.7, 0.75, 0.8), 150, 1500, 0.6), sky_haze=True)
    M["city"] = M.city("city", d0=300.0, d1=30000.0, hmax=0.82)
    M["far_ridge"] = M.mountain("far_ridge", (0.05, 0.05, 0.04), (0.12, 0.11, 0.09), (0.05, 0.06, 0.035), d0=1500.0,
                                d1=45000.0, hmax=0.85)
    edge = lambda x, y: np.maximum(y - 15.0, -24.0 - x)
    zf = lambda x, y: 0.12 * (vfbm(x, y, 20, 3, 77) - 0.5)

    def site(x, y):
        z = zf(x, y)
        d = edge(x, y)
        z = np.where(d > 0, z - 160.0 * (1 - np.exp(-d / 55.0)) - 6.0 * (vfbm(x, y, 40, 4, 78) - 0.5) * np.clip(d / 20, 0, 1), z)
        pad = (x > -13) & (x < 23) & (y > -11) & (y < 7)
        z = np.where(pad, np.minimum(z, -0.05), z)
        basin = (x > 9.0) & (x < 21.5) & (y > -9.5) & (y < -1.0)
        return np.where(basin, -1.8, z)
    heightfield(B, "terrain", site, -260, 140, -120, 300, 0.8, "garden_dg")
    B.mb("basin", bevel=0.0).box(-40000, 40000, -40000, 40000, -162.0, -160.0, "city")
    M["canyon_hills"] = M.mountain("canyon_hills", (0.045, 0.045, 0.032), (0.1, 0.095, 0.07), (0.04, 0.05, 0.026),
                                   d0=300.0, d1=14000.0, hmax=0.7)
    mountain_range(B, "canyon_hills", -14000, 14000, 350, 7000, 300, 2600, 1100, seed=93, base=-165.0, front=500,
                   key="canyon_hills", nx=1400, ny=420)
    mountain_range(B, "far_ridge", -45000, 25000, 16000, 42000, 650, 26000, 4500, seed=91, base=-160.0, key="far_ridge")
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
    keep = lambda x, y: ~((x > -13) & (x < 23) & (y > -11) & (y < 7)) & (edge(x, y) < -1.0)
    if not ARGS.noveg:
        rng = B.rng
        # olives along the edge of the pad and in the garden; drought-tolerant beds of agave, low shrubs, grasses
        ol = [(-20.0, -4.0), (-21.0, 6.0), (-16.0, 12.5), (-6.0, 13.0), (5.0, 13.2), (27.0, 11.0), (-18.0, -16.0)]
        treeline(B, ["island_tree_01", "island_tree_02"], [(x, y, 0.0) for x, y in ol], (5.5, 7.5))
        beds = lambda x, y: keep(x, y) & (vfbm(x, y, 7, 2, 79) > 0.52) & (np.hypot(x - cam[0], y - cam[1]) > 5)
        pts = scatter_pts(rng, (-24, 40, -40, 15), 2600, beds, zf)
        B.plants("beds_low", ["shrub_04", "searsia_lucida"], pts[:900], height=0.6, scale=(0.6, 1.3))
        B.plants("beds_grass", ["grass_medium_02"], pts[900:1700], height=0.6, scale=(0.6, 1.3))
        B.flora_scatter("beds_agave", "agave", pts[1700:1820], scale=(0.8, 1.4))
        pts = np.array([(x, -11.2, 0.0) for x in np.arange(-12, 22, 0.7)])
        B.plants("hedge", ["shrub_02"], pts, height=0.7, scale=(0.8, 1.0))
        hs = thin_points(rng, scatter_pts(rng, (-260, 140, -120, 300), 14000, lambda x, y: edge(x, y) > 2.0, site), cam, 90, 0.9)
        B.plants("hill_scrub", ["searsia_lucida", "shrub_02", "searsia_burchellii"], hs, height=2.0, scale=(0.6, 1.5))
        tr = scatter_pts(rng, (-260, 140, -120, 300), 160, lambda x, y: edge(x, y) > 6.0, site)
        treeline(B, ["island_tree_01", "island_tree_02", "island_tree_03"], tr, (6, 11))
    B.finish()
    sky("kloofendal_48d_partly_cloudy_puresky", 200.0, 1.0)
    camera(cam, (3.0, 1.0), focal=35.0, shift=(0.0, 0.12))
    return dict(exposure=0.0)


# ---------------------------------------------------------------------------------------------- 8 desert (Coachella Valley)
@house(8, "The Solstice Residence", "Desert courtyard residence (stone walls under a single roof plane)")
def h08(B):
    """La Quinta, Coachella Valley. One great roof plane, 44 x 30 m, hovers on a clerestory band over long walls
    of warm rubble sandstone; a court is cut out of its middle. The walls slide out from under the roof into the
    desert as garden walls. A narrow pool runs due west from the living room toward the setting sun, the axis of
    the composition. The mountains rise close behind."""
    B.int_power = 2.2
    desert_mats(haze=(0.85, 0.72, 0.68), rock_tint=(1.05, 0.86, 0.72))
    G0 = (-190, 160, -170, 170)

    def nat(x, y):
        z = 0.014 * x + 0.6 * (vfbm(x, y, 35, 4, 41) - 0.5) + 0.25 * (vfbm(x, y, 7, 3, 3) - 0.5)
        return z

    def site(x, y):
        z = nat(x, y)
        pad = (x > -58) & (x < 32) & (y > -36) & (y < 30)
        w = np.clip(np.minimum.reduce([x + 64, 36 - x, y + 40, 34 - y]) / 6.0, 0, 1)
        return np.where(pad, 0.0, z * (1 - w))
    zf = edge_fade(site, *G0, 40.0)
    heightfield(B, "terrain", zf, *G0, 0.7, "desert_floor")
    far_plain(B, "valley_floor", hole=(G0[0] + 1, G0[1] - 1, G0[2] + 1, G0[3] - 1))
    mountain_range(B, "far_rock", -14000, 14000, 900, 9000, 1250, 3600, 1300, seed=21, base=-0.6, front=1100, east=True,
                   nx=2000, ny=600)
    mountain_range(B, "far_rock", -40000, 40000, 9000, 40000, 1700, 18000, 4000, seed=23, base=-0.6, key="mountains2")

    S, W, F, G, I = B.mb("structure"), B.mb("walls"), B.mb("frames"), B.mb("glass"), B.mb("interior")
    z0, zw, zr = 0.2, 2.75, 3.45          # floor, top of the stone walls, underside of the roof (clerestory between)
    plinth(B, -18.0, 18.0, -14.3, 14.3, z0, "concrete_warm", gap=0.25, depth=0.5, slab=0.2)
    # stone walls: those under the roof stop at 2.75 m and the roof floats over a glass band; the rest run out
    for (x0, x1, y0, y1, zt) in [(-34.0, -18.0, -15.0, -14.3, 1.1), (-18.0, 18.7, -15.0, -14.3, zw), (18.7, 34.0, -15.0, -14.3, 1.1),
                                 (-18.7, -18.0, -32.0, -15.0, 1.1), (-18.7, -18.0, -15.0, -7.0, zw),
                                 (-18.7, -18.0, 8.0, 15.0, zw), (-18.7, -18.0, 15.0, 28.0, 1.1),
                                 (18.0, 18.7, -15.0, 15.0, zw), (-18.7, 18.7, 14.3, 15.0, zw),
                                 (-6.7, -6.0, -14.3, -9.0, zw), (8.0, 8.7, -14.3, -9.0, zw)]:
        W.box(x0, x1, y0, y1, -0.3, zt, "sandstone_rubble")
        if zt < zw:
            W.box(x0 - 0.02, x1 + 0.02, y0 - 0.02, y1 + 0.02, zt, zt + 0.06, "concrete_warm")
    # clerestory glazing between the wall heads and the roof, all round
    for (p0, p1) in [((-18.35, -14.65), (18.35, -14.65)), ((18.35, -14.65), (18.35, 14.65)),
                     ((18.35, 14.65), (-18.35, 14.65)), ((-18.35, 14.65), (-18.35, 8.0)), ((-18.35, -7.0), (-18.35, -14.65))]:
        glazing(F, G, p0, p1, zw, zr, panel=2.4, frame="bronze_dark", mull=(0.04, 0.08), sill=0.04, head=0.04)
    # the west front: 15 m of sliding glass between the stone ends, the living room behind it
    glazing(F, G, (-18.2, -7.0), (-18.2, 8.0), z0, zr, panel=3.0, slide=True, frame="bronze_dark", mull=(0.04, 0.1))
    # court: glazed on four sides, a palo verde, a still basin, decomposed granite
    cx0, cx1, cy0, cy1 = -6.0, 8.0, -6.0, 6.0
    for (p0, p1) in [((cx0, cy0), (cx1, cy0)), ((cx1, cy0), (cx1, cy1)), ((cx1, cy1), (cx0, cy1)), ((cx0, cy1), (cx0, cy0))]:
        glazing(F, G, p0, p1, z0, zr, panel=2.8, slide=True, frame="bronze_dark", mull=(0.04, 0.1))
    Ct = B.mb("court", bevel=0.0)
    Ct.box(cx0, cx1, cy0, cy1, -0.2, z0 - 0.02, "dg")
    B.mb("pooltile", bevel=0.0).box(cx0 + 1.0, cx0 + 6.0, cy0 + 1.0, cy0 + 3.2, -0.5, -0.4, "int_dark")
    B.mb("water", bevel=0.0).box(cx0 + 1.0, cx0 + 6.0, cy0 + 1.0, cy0 + 3.2, -0.4, z0 - 0.05, "pool")
    # the roof: one plane with the court cut out; deep 6 m overhang west, 3 m south
    rx0, rx1, ry0, ry1, rt = -24.0, 21.0, -18.0, 17.5, 0.6
    core = lambda a0, a1, b0, b1: (max(a0, -18.4), min(a1, 18.4), max(b0, -14.7), min(b1, 14.7))
    for (a0, a1, b0, b1) in [(rx0, rx1, ry0, cy0 - 0.6), (rx0, rx1, cy1 + 0.6, ry1), (rx0, cx0 - 0.6, cy0 - 0.6, cy1 + 0.6),
                             (cx1 + 0.6, rx1, cy0 - 0.6, cy1 + 0.6)]:
        roof_plane(B, a0, a1, b0, b1, zr, rt, mat="stucco_sand", fascia_mat="bronze_dark", soffit="soffit",
                   fascia=0.32, core=core(a0, a1, b0, b1))
    for (a0, a1, b0, b1) in [(cx0 - 0.6, cx1 + 0.6, cy0 - 0.6, cy0 - 0.57), (cx0 - 0.6, cx1 + 0.6, cy1 + 0.57, cy1 + 0.6),
                             (cx0 - 0.6, cx0 - 0.57, cy0 - 0.6, cy1 + 0.6), (cx1 + 0.57, cx1 + 0.6, cy0 - 0.6, cy1 + 0.6)]:
        F.box(a0, a1, b0, b1, zr + rt - 0.32, zr + rt + 0.02, "bronze_dark")
    # interiors
    I.box(-18.0, 18.0, -14.3, 14.3, z0, z0 + 0.02, "travertine")
    furnish(B, Frame2((-18.0, 7.8), -math.pi / 2), 14.6, 11.5, z0 + 0.02, zr - z0 - 0.05, "living", B.rng, back=None,
            ceiling=False)
    furnish(B, Frame2((cx0, cy0 - 0.2), math.pi), 8.0, 8.0, z0 + 0.02, zr - z0 - 0.05, "kitchen", B.rng, back=None,
            ceiling=False, lights=True)
    for u in np.arange(-16.5, 17.0, 2.6):
        for v in np.arange(-12.8, 13.5, 2.6):
            if not (cx0 - 0.8 < u < cx1 + 0.8 and cy0 - 0.8 < v < cy1 + 0.8):
                I.box(u - 0.05, u + 0.05, v - 0.05, v + 0.05, zr - 0.02, zr - 0.015, "downlight")
    curtain(I, (-17.9, -6.8), (-17.9, -5.0), z0 + 0.03, zr - 0.05)
    # the west terrace and the solstice pool running out into the desert
    T = B.mb("terrace", bevel=0.0)
    slab_around(T, (-30.0, -18.0, -14.0, 14.0), (-30.0, -20.0, -1.6, 1.6), z0 - 0.25, z0, "concrete_warm")
    T.box(-29.7, -18.3, -13.7, 13.7, -0.6, z0 - 0.25, "int_dark")
    pool(B.mb("pooltile", bevel=0.0), -52.0, -20.0, -1.6, 1.6, z0, 1.2, 0.35, "concrete_warm", water_drop=0.02,
         wm=B.mb("water", bevel=0.0))
    B.place("lounge", (-24.0, 4.5), z0, math.radians(260))
    B.place("lounge", (-24.0, 6.2), z0, math.radians(275))
    B.place("outdoor_set", (-23.0, -9.0), z0, 0.3)
    cam = (-64.0, -3.4, 1.5)
    if not ARGS.noveg:
        rng = B.rng
        B.plants("court_tree", ["searsia_burchellii"], np.array([[3.8, 2.2, z0]]), height=5.5, scale=(1.0, 1.0))
        cp = scatter_pts(rng, (cx0 + 0.4, cx1 - 0.4, cy0 + 0.4, cy1 - 0.4), 30,
                         lambda x, y: ~((x < cx0 + 6.4) & (y < cy0 + 3.6)), None)
        cp[:, 2] = z0 - 0.02
        B.flora_scatter("court_agave", "agave", cp[:9])
        B.flora_scatter("court_barrel", "barrel", cp[9:16], scale=(0.6, 0.9))
        beds = lambda x, y: ((x > -34) & (x < -30.4) & (y > -14) & (y < 14) & (np.abs(y) > 2.4)) | \
                            ((y < -15.4) & (y > -20) & (x > -17.6) & (x < 30))
        pts = scatter_pts(rng, (-34, 30, -20, 14), 1500, beds, zf)
        B.flora_scatter("garden_agave", "agave", pts[:50], scale=(0.8, 1.3))
        B.flora_scatter("garden_barrel", "barrel", pts[50:80], scale=(0.6, 1.0))
        B.flora_scatter("garden_ocotillo", "ocotillo", np.array([[-32.5, -11.0, 0.0], [-32.0, 9.0, 0.0], [24.0, -18.5, 0.0],
                                                                  [-21.0, -26.0, 0.0]]))
        B.plants("palo_verde", ["searsia_burchellii"], np.array([[-36.0, -24.0, 0.0], [-38.0, 19.0, 0.0], [-58.0, 16.0, 0.0]]),
                 height=5.0, scale=(0.8, 1.1))
        fg = scatter_pts(rng, (-80, -36, -30, 16), 1100, lambda x, y: (np.abs(y) > 2.6) & (np.hypot(x - cam[0], y - cam[1]) > 4),
                         zf)
        B.plants("fg_stones", ["namaqualand_rocks_01", "namaqualand_stones_01"], fg[:420], height=0.13, scale=(0.5, 1.6),
                 sink=0.03)
        B.plants("fg_creosote", ["searsia_lucida"], fg[460:540], height=1.3, scale=(0.6, 1.3))
        B.plants("fg_low", ["othonna_cerarioides", "searsia_lucida"], fg[600:820], height=0.5, scale=(0.5, 1.3))
        far_fg = fg[540:575][np.hypot(fg[540:575, 0] - cam[0], fg[540:575, 1] - cam[1]) > 14]
        B.plants("fg_rocks", ["namaqualand_boulder_04", "namaqualand_boulder_05"], far_fg, height=0.4, scale=(0.4, 1.3),
                 sink=0.1)
        B.flora_scatter("fg_barrel", "barrel", fg[575:590][np.hypot(fg[575:590, 0] - cam[0], fg[575:590, 1] - cam[1]) > 16],
                        scale=(0.5, 0.8))
    house_zone = lambda x, y: ~((x > -34) & (x < 34) & (y > -36) & (y < 30))
    pool_axis = lambda x, y: ~((np.abs(y) < 3.2) & (x < -18) & (x > -54))
    desert_planting(B, zf, cam, lambda x, y: house_zone(x, y) & pool_axis(x, y), G0,
                    joshua=0, yucca=0, creosote=1800, grass=1.2, barrel=90, ocotillo=110, agave=60, rocks=260)
    B.finish()
    sky("qwantani_sunset_puresky", 252.0, 1.0)
    camera(cam, (-14.0, -0.6), focal=35.0, shift=(0.0, 0.05))
    return dict(exposure=0.3)


# ---------------------------------------------------------------------------------------------- 9 forest
@house(9, "The Navarro Residence", "Forest residence (timber and concrete)")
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
def desert_mats(prefix="", tint=(1.0, 1.0, 1.0), haze=(0.78, 0.74, 0.72), rock_tint=(1.0, 0.86, 0.72)):
    """Desert floor (coarse granitic sand and gravel), the valley floor beyond, and far rock ranges."""
    t = np.asarray(tint)
    M[prefix + "desert_floor"] = M.ground(prefix + "desert_floor", [("gravelly_sand", 3.0, tuple(t * (1.06, 0.98, 0.88))),
                                                                   ("sandy_gravel", 2.6, tuple(t * (0.98, 0.86, 0.7)))],
                                          0.05, 0.4, 0.66)
    M[prefix + "valley_floor"] = M.ground(prefix + "valley_floor", [("gravelly_sand", 30.0, tuple(t * (1.05, 0.96, 0.85)))],
                                          haze=(haze, 200, 7000, 0.8), sky_haze=True)
    rt = np.asarray(rock_tint)
    M[prefix + "far_rock"] = M.mountain(prefix + "far_rock", tuple(rt * (0.06, 0.05, 0.042)), tuple(rt * (0.17, 0.14, 0.11)),
                                        tuple(rt * (0.075, 0.075, 0.05)), haze=haze)


def desert_planting(B, zf, cam, keep, area=(-170, 170, -140, 220), joshua=0, yucca=0, creosote=600, grass=6.0,
                    barrel=0, ocotillo=0, agave=0, rocks=60, low=0, avoid_cam=6.0):
    """Native Mojave / Colorado Desert ground cover. Creosote is represented by Poly Haven's dry Namaqualand shrubs
    (wild rooibos, Searsia) as the nearest CC0 stand-ins; the succulents are the procedural models above."""
    if ARGS.noveg:
        return
    rng = B.rng
    k = lambda x, y: keep(x, y) & (np.hypot(x - cam[0], y - cam[1]) > avoid_cam)
    if creosote:
        pts = thin_points(rng, scatter_pts(rng, area, creosote, k, zf), cam, 45)
        B.plants("creosote", ["searsia_lucida"], pts, height=1.3, scale=(0.5, 1.4))
    if joshua:
        pts = thin_points(rng, scatter_pts(rng, area, joshua, k, zf), cam, 80, 1.0)
        B.flora_scatter("joshua_trees", "joshua", pts, scale=(0.7, 1.15), sink=0.05)
    if yucca:
        pts = thin_points(rng, scatter_pts(rng, area, yucca, k, zf), cam, 50)
        B.flora_scatter("yuccas", "yucca", pts, scale=(0.7, 1.2), sink=0.05)
    if barrel:
        pts = thin_points(rng, scatter_pts(rng, area, barrel, k, zf), cam, 25)
        B.flora_scatter("barrels", "barrel", pts, scale=(0.7, 1.3))
    if ocotillo:
        pts = thin_points(rng, scatter_pts(rng, area, ocotillo, k, zf), cam, 60, 1.0)
        B.flora_scatter("ocotillos", "ocotillo", pts, scale=(0.8, 1.2))
    if agave:
        pts = thin_points(rng, scatter_pts(rng, area, agave, k, zf), cam, 25)
        B.flora_scatter("agaves_wild", "agave_green", pts, scale=(0.7, 1.3))
    if low:                  # blackbrush / burrobush: low rounded grey-green shrubs (Poly Haven stand-ins)
        pts = thin_points(rng, scatter_pts(rng, area, low, k, zf), cam, 35)
        B.plants("low_shrubs", ["othonna_cerarioides", "searsia_lucida"], pts, height=0.55, scale=(0.5, 1.4))
    if rocks:                # kept out of the immediate foreground, where a single rock would dominate the frame
        pts = thin_points(rng, scatter_pts(rng, area, rocks, lambda x, y: k(x, y) & (np.hypot(x - cam[0], y - cam[1]) > 14),
                                           zf), cam, 40)
        B.plants("rocks", ["namaqualand_boulder_02", "namaqualand_boulder_04", "namaqualand_boulder_05"], pts,
                 height=0.6, scale=(0.4, 1.8), sink=0.15)
    B.grass("bunchgrass", "dry", lambda x, y: k(x, y) & (vfbm(x, y, 14, 3, 21) > 0.56), zf, area, grass, cam=cam,
            maxdist=35)


@house(10, "Casa del Silencio", "Desert residence (rammed earth, cantilevered roof planes)")
def h10(B):
    """Joshua Tree. Long rammed-earth walls run east-west with the contours and out into the desert; two thin
    roof planes at different heights slide past one another over them, the upper one cantilevering 8 m west over
    the terrace. A small study floats above the lower plane. Granite corestone outcrops close the view north."""
    B.int_power = 1.6
    desert_mats(haze=(0.8, 0.74, 0.7))
    G0 = (-170, 170, -140, 230)

    def nat(x, y):
        z = 0.012 * y + 0.7 * (vfbm(x, y, 45, 4, 13) - 0.5) + 0.25 * (vfbm(x, y, 9, 3, 5) - 0.5)
        z += 2.6 * np.exp(-(((x - 24) / 30) ** 2 + ((y - 46) / 24) ** 2))        # talus aprons of the outcrops
        z += 2.0 * np.exp(-(((x - 52) / 24) ** 2 + ((y - 14) / 20) ** 2))
        z += 1.6 * np.exp(-(((x + 46) / 22) ** 2 + ((y - 52) / 16) ** 2))
        return z

    def site(x, y):
        z = nat(x, y)
        pad = (x > -26) & (x < 30) & (y > -16) & (y < 10)
        w = np.clip(np.minimum.reduce([x + 30, 34 - x, y + 20, 14 - y]) / 4.0, 0, 1)
        return np.where(pad, 0.0, z * (1 - w) + 0.0 * w)
    zf = edge_fade(site, *G0, 40.0)
    heightfield(B, "terrain", zf, *G0, 0.8, "desert_floor")
    far_plain(B, "valley_floor", hole=(G0[0] + 1, G0[1] - 1, G0[2] + 1, G0[3] - 1))
    mountain_range(B, "far_rock", -26000, 26000, 5000, 14000, 1300, 8500, 2000, seed=4, base=-0.6, front=5500)
    mountain_range(B, "far_rock", -40000, 40000, 16000, 34000, 2600, 24000, 4500, seed=9, base=-0.6, key="mountains2")

    S, W, F, G, I = B.mb("structure"), B.mb("walls"), B.mb("frames"), B.mb("glass"), B.mb("interior")
    zf0, h1, h2 = 0.3, 3.3, 2.95                     # floor, living ceiling, wing ceiling
    # the floor hovers 0.3 m over the desert on a recessed base; the terrace is the same plane, stepping down once
    plinth(B, -15.4, 20.0, -4.9, 5.4, zf0)
    T = B.mb("terrace", bevel=0.0)
    slab_around(T, (-24.0, 6.0, -14.0, -4.9), (-22.0, 2.0, -12.8, -10.6), zf0 - 0.25, zf0, "concrete_warm")
    T.box(-24.0, 6.0, -14.6, -14.0, -0.3, zf0 - 0.15, "concrete_warm")            # the one step
    S.box(-23.7, 5.7, -13.7, -5.2, -0.6, zf0 - 0.25, "int_dark")
    pool(B.mb("pooltile", bevel=0.0), -22.0, 2.0, -12.8, -10.6, zf0, 1.3, 0.0, "concrete_warm", water_drop=0.03,
         wm=B.mb("water", bevel=0.0))
    # rammed-earth walls, 0.6 m, 3.3 m high where they carry roof, dropping to 1.1 m garden walls in the desert
    for (x0, x1, y0, y1, zt) in [(-40.0, -22.0, 5.4, 6.0, 1.1), (-22.0, 24.0, 5.4, 6.0, h1), (24.0, 38.0, 5.4, 6.0, 1.1),
                                 (-1.3, -0.7, -9.6, 5.4, h1),                         # cross wall, a fin past the glass
                                 (-15.6, -15.0, -1.0, 5.4, h1),                       # west wall (glass corner south of it)
                                 (19.4, 20.0, -3.6, 5.4, h2),                         # east end of the wing
                                 (-40.0, -24.0, -8.6, -8.0, 0.9)]:                    # a low wall reaching west
        W.box(x0, x1, y0, y1, -0.3, zt, "rammed")
    # the wing's south wall: solid earth with two deep horizontal apertures and one full-height opening
    wall_openings(W, 6.0, 19.4, -3.6, -3.0, -0.3, h2, [(7.0, 11.4, 1.05, 2.15), (13.2, 15.0, zf0, h2 - 0.25),
                                                       (16.0, 18.6, 1.05, 2.15)], "rammed")
    glazing(F, G, (7.0, -3.2), (11.4, -3.2), 1.05, 2.15, panel=2.2, frame="bronze_dark")
    glazing(F, G, (13.2, -3.2), (15.0, -3.2), zf0, h2 - 0.25, panel=1.8, frame="bronze_dark")
    glazing(F, G, (16.0, -3.2), (18.6, -3.2), 1.05, 2.15, panel=2.6, frame="bronze_dark")
    # living pavilion: frameless glass corner to the south-west, sliding panels to the terrace
    glazing(F, G, (-15.0, -4.5), (-1.3, -4.5), zf0, h1, panel=2.75, slide=True, frame="bronze_dark", mull=(0.04, 0.1))
    glazing(F, G, (-15.0, -4.5), (-15.0, -1.0), zf0, h1, panel=3.5, frame="bronze_dark", mull=(0.04, 0.1))
    glazing(F, G, (-0.7, -3.0), (6.0, -3.0), zf0, h2, panel=2.2, slide=True, frame="bronze_dark", mull=(0.04, 0.1))
    # two roof planes at different heights sliding past each other (timber soffits run inside and out)
    roof_plane(B, -23.0, 1.0, -10.4, 7.0, h1, 0.46, core=(-16.0, 0.6, -5.2, 6.6))
    roof_plane(B, -3.0, 26.0, -6.6, 7.6, h2, 0.36, core=(-2.6, 20.6, -3.8, 7.2))
    # the floating study: a rammed-earth box on a recessed base, glazed to the west, a ribbon window south
    sx0, sx1, sy0, sy1, sz = 4.0, 15.0, -0.6, 6.0, h2 + 0.36
    S.box(sx0 + 0.4, sx1 - 0.4, sy0 + 0.4, sy1 - 0.4, sz, sz + 0.2, "int_dark")
    S.box(sx0, sx1, sy0, sy1, sz + 0.2, sz + 0.45, "concrete_warm")
    W.box(sx0, sx1, sy1 - 0.45, sy1, sz + 0.45, sz + 3.1, "rammed")
    W.box(sx1 - 0.45, sx1, sy0, sy1, sz + 0.45, sz + 3.1, "rammed")
    wall_openings(W, sx0 + 0.45, sx1 - 0.45, sy0, sy0 + 0.45, sz + 0.45, sz + 3.1, [(sx0 + 1.6, sx1 - 1.2, sz + 1.25, sz + 2.35)], "rammed")
    glazing(F, G, (sx0 + 1.6, sy0 + 0.25), (sx1 - 1.2, sy0 + 0.25), sz + 1.25, sz + 2.35, panel=2.4, frame="bronze_dark")
    glazing(F, G, (sx0 + 0.1, sy0), (sx0 + 0.1, sy1 - 0.45), sz + 0.45, sz + 3.1, panel=2.2, frame="bronze_dark")
    roof_plane(B, sx0 - 1.4, sx1 + 0.4, sy0 - 0.6, sy1 + 0.3, sz + 3.1, 0.32, core=(sx0, sx1, sy0, sy1))
    I.box(sx0 + 0.3, sx1 - 0.5, sy0 + 0.5, sy1 - 0.5, sz + 0.45, sz + 0.47, "oak_floor")
    furnish(B, Frame2((sx0 + 0.1, sy1 - 0.5), -math.pi / 2), 6.0, 8.0, sz + 0.47, 2.6, "study", B.rng, back=None,
            ceiling=False)
    # interiors (rammed earth exposed inside; the timber soffit continues as the ceiling)
    for (u0, u1, v0, v1, z) in [(-15.0, -0.7, -4.5, 5.4, h1), (-0.7, 19.4, -3.0, 5.4, h2)]:
        for u in np.arange(u0 + 1.5, u1 - 0.5, 2.4):
            for v in np.arange(v0 + 1.6, v1 - 0.4, 2.5):
                I.box(u - 0.05, u + 0.05, v - 0.05, v + 0.05, z - 0.02, z - 0.015, "downlight")
    I.box(-15.0, 19.4, -4.5, 5.4, zf0, zf0 + 0.02, "concrete_light")
    furnish(B, Frame2((-15.0, -4.4), 0.0), 13.7, 9.8, zf0 + 0.02, h1 - zf0 - 0.05, "living", B.rng, back=None,
            ceiling=False)
    furnish(B, Frame2((-0.7, -2.9), 0.0), 6.7, 8.3, zf0 + 0.02, h2 - zf0 - 0.05, "kitchen", B.rng, back=None,
            ceiling=False)
    furnish(B, Frame2((6.0, -3.0), 0.0), 13.4, 8.3, zf0 + 0.02, h2 - zf0 - 0.05, "bedroom", B.rng, back=None,
            ceiling=False)
    curtain(I, (-14.8, -4.3), (-13.2, -4.3), zf0 + 0.03, h1 - 0.05)
    # terrace life: lounge chairs by the pool, an outdoor table under the cantilever
    B.place("lounge", (3.6, -9.4), zf0, math.radians(200))
    B.place("lounge", (4.9, -8.6), zf0, math.radians(185))
    B.place("outdoor_set", (-19.0, -7.0), zf0, 0.15)
    # garden beds against the terrace: agaves, barrel cactus, a yucca
    cam = (-31.0, -34.0, 1.65)
    if not ARGS.noveg:
        rng = B.rng
        bed = scatter_pts(rng, (-24.0, 6.0, -17.5, -14.8), 26, None, zf)
        B.flora_scatter("bed_agave", "agave", bed[:16])
        B.flora_scatter("bed_barrel", "barrel", bed[16:], scale=(0.6, 0.9))
        B.flora_scatter("yucca_wall", "yucca", np.array([[-25.2, -9.6, zf(np.array(-25.2), np.array(-9.6))],
                                                          [21.5, -4.6, 0.0], [-17.0, 7.6, 0.0]]), scale=(0.9, 1.1))
        jt = np.array([(-18.9, -27.0), (-26.5, -18.6), (40.0, -2.0), (-60.0, 10.0), (14.0, -24.0)])
        B.flora_scatter("joshua_near", "joshua", np.c_[jt, zf(jt[:, 0], jt[:, 1])], scale=(0.95, 1.15))
    # granite outcrops behind (the house's northern horizon) and scattered corestones
    B.boulder_pile("outcrop", 52, 14, 20, zf, n=90, smin=2.0, smax=9.0, seed=3, squash=0.8)
    B.boulder_pile("outcrop_n", 24, 46, 24, zf, n=90, smin=2.0, smax=10.0, seed=4, squash=0.7)
    B.boulder_pile("outcrop_w", -46, 54, 14, zf, n=34, smin=1.5, smax=6.5, seed=5, squash=0.8)
    B.boulder_pile("outcrop_far", 95, 120, 30, zf, n=40, smin=3.0, smax=11.0, seed=7, squash=0.6)
    house_zone = lambda x, y: ~((x > -28) & (x < 32) & (y > -19) & (y < 12))
    rocky = lambda x, y: (np.hypot((x - 24) / 26, (y - 46) / 19) > 1.0) & (np.hypot((x - 52) / 21, (y - 14) / 17) > 1.0) & (np.hypot((x + 46) / 15, (y - 54) / 12) > 1.0)
    desert_planting(B, zf, cam, lambda x, y: house_zone(x, y) & rocky(x, y), G0, joshua=420, yucca=160, creosote=1400,
                    grass=0.9, barrel=60, ocotillo=0, agave=40, rocks=160, low=5000)
    B.finish()
    sky("syferfontein_6d_clear_puresky", 250.0, 1.0)
    camera(cam, (1.0, -1.0), focal=37.0, shift=(0.0, 0.05))
    return dict(exposure=0.2)


# ---------------------------------------------------------------------------------------------- 11 lake
@house(11, "The Meridian Residence", "Lakeside residence")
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


# ---------------------------------------------------------------------------------------------- 12 urban (Beverly Hills)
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


def street_light(B, x, y, h=6.5, arm=1.2, face=1.0, energy=180.0):
    """A slim modelled street light: square pole, short arm toward the road, a flat luminaire with a warm
    (2700 K) downward spot."""
    S = B.mb("streetlights", bevel=0.0)
    S.box(x - 0.06, x + 0.06, y - 0.06, y + 0.06, 0.0, h, "steel_dark")
    S.box(x - 0.04, x + 0.04, y, y + face * arm, h - 0.1, h - 0.02, "steel_dark")
    yl = y + face * arm
    S.box(x - 0.16, x + 0.16, yl - 0.32, yl + 0.32, h - 0.16, h - 0.04, "steel_dark")
    S.box(x - 0.14, x + 0.14, yl - 0.3, yl + 0.3, h - 0.165, h - 0.155, "streetlamp")
    lt = bpy.data.lights.new("streetlight", "SPOT")
    lt.energy = energy
    lt.color = (1.0, 0.72, 0.45)
    lt.spot_size = math.radians(130)
    lt.spot_blend = 0.6
    lt.shadow_soft_size = 0.15
    ob = bpy.data.objects.new("streetlight", lt)
    ob.location = (x, yl, h - 0.2)
    B.coll.objects.link(ob)


@house(12, "The Cadence Townhouses", "Urban townhouses (terracotta screen, board-formed concrete)")
def h12(B):
    """Beverly Hills. Four townhouses behind one street front: a board-formed concrete plinth of garden walls and
    entry courts, and above it two stories veiled by a screen of terracotta baguettes whose spacing tightens over
    bedrooms and opens over living rooms, so each house's plan can be read in the rhythm of the street front.
    Blade walls mark the party lines; loggias and roof gardens step back behind the screen."""
    B.int_power = 2.4
    M["streetlamp"] = Mats.emissive("streetlamp", (1.0, 0.75, 0.5), 70.0)
    M["downlight"] = Mats.emissive("downlight", (1.0, 0.78, 0.55), 90.0)
    M["lampshade"] = Mats.flat("lampshade", (0.9, 0.85, 0.75), rough=0.9, emit=(1.0, 0.75, 0.5), strength=14.0, transl=0.5)
    S, W, F, G, I = B.mb("structure"), B.mb("walls"), B.mb("frames"), B.mb("glass"), B.mb("interior")
    Fn = B.mb("fins", bevel=0.0)
    P = B.mb("street", bevel=0.0)
    # street, kerb, parkway, sidewalk
    P.box(-90, 90, -40, -9.0, -0.3, -0.15, "asphalt")
    P.box(-90, 90, -9.0, -8.75, -0.3, 0.0, "concrete_light")
    P.box(-90, 90, -8.75, -6.6, -0.3, -0.05, "gravel")                       # parkway (DG and planting)
    P.box(-90, 90, -6.6, -3.4, -0.3, 0.0, "paving")
    P.box(-90, 90, -52, -40, -0.3, 0.0, "paving")
    P.box(-90, 90, -40.25, -40.0, -0.3, 0.02, "concrete_light")
    w, n_u = 7.2, 4
    X0 = -w * n_u / 2
    zg, z1, z2, zt = 0.45, 4.1, 7.5, 10.9           # ground floor, first, second, roof
    # the plinth: board-formed concrete garden walls with entry gaps, entry courts behind
    for k in range(n_u):
        x0 = X0 + k * w
        x1 = x0 + w
        mirror = k % 2 == 1
        ex = (x1 - 2.3, x1 - 0.9) if mirror else (x0 + 0.9, x0 + 2.3)               # entry gap
        for (a0, a1) in [(x0, ex[0]), (ex[1], x1)]:
            if a1 - a0 > 0.05:
                W.box(a0, a1, -3.4, -3.0, -0.3, 1.25, "concrete_board")
        W.box(ex[0], ex[1], -3.4, -0.2, -0.3, zg - 0.15, "concrete_light")            # entry path
        W.box(ex[0], ex[1], -1.4, -0.2, zg - 0.15, zg, "concrete_light")
        B.mb("soil", bevel=0.0).box(min(x0 + 0.25, ex[1]) if mirror else ex[1], (ex[0] if mirror else x1 - 0.25),
                                    -3.0, -0.4, -0.3, 0.55, "dg")
        # ground floor: recessed full-height glass and a timber entry door
        glazing(F, G, (x0 + 0.35, 0.0), (x1 - 0.35, 0.0), zg, z1 - 0.35, panel=1.8, frame="steel_dark", slide=True)
        dx = ex[0] + 0.1
        W.box(dx, dx + 1.2, -0.08, 0.0, zg, zg + 2.7, "int_walnut")
        # floors and the screen: fins 60 x 240 mm, 0.55 m proud of the glass, spacing following the rooms
        for zz in (z1, z2):
            S.box(x0, x1, -0.7, 14.0, zz - 0.35, zz, "concrete_light")
        S.box(x0, x1, -0.75, 14.0, zt, zt + 0.42, "concrete_light")
        glazing(F, G, (x0 + 0.35, 0.0), (x1 - 0.35, 0.0), z1, z2 - 0.35, panel=1.8, frame="steel_dark")
        glazing(F, G, (x0 + 0.35, 2.2), (x1 - 0.35, 2.2), z2, zt, panel=1.8, frame="steel_dark", slide=True)
        # loggia on the second floor: glass 2.2 m back, planters behind the screen
        S.box(x0 + 0.35, x1 - 0.35, 0.0, 2.2, z2 - 0.35, z2, "concrete_light")
        B.mb("planters", bevel=0.0).box(x0 + 0.4, x1 - 0.4, -0.45, 0.05, z2, z2 + 0.55, "concrete_board")
        # fin rhythm: tight over the bedroom side, open over the living side (mirrored house to house)
        u, fins = 0.0, []
        while u < w - 0.5:
            t = u / w
            t = 1 - t if mirror else t
            fins.append(u)
            u += 0.16 + 0.42 * (0.5 + 0.5 * math.tanh((t - 0.52) * 9.0))
        for f in fins:
            fx = x0 + 0.35 + f
            if fx > x1 - 0.4:
                break
            Fn.box(fx, fx + 0.06, -0.75, -0.51, z1 - 0.35, zt, "terracotta", rnd=float(B.rng.random()))
        S.box(x0, x1, -0.8, -0.45, zt, zt + 0.42, "concrete_light")             # screen head band
        S.box(x0, x1, -0.8, -0.45, z1 - 0.62, z1 - 0.35, "concrete_light")      # screen base band
        # blade walls on the party lines, full height, proud of the screen
        W.box(x0 - 0.15, x0 + 0.15, -1.3, 14.0, -0.3, zt + 0.9, "concrete_board")
        # interiors
        rng_k = np.random.default_rng(31 + k)
        furnish(B, Frame2((x0 + 0.4, 0.1), 0.0), w - 0.8, 8.5, zg, z1 - zg - 0.35, "kitchen" if k % 2 else "living", rng_k,
                back="int_wall", art=True, ceiling=True)
        furnish(B, Frame2((x0 + 0.4, 0.1), 0.0), w - 0.8, 8.5, z1, z2 - z1 - 0.35, "living" if k % 2 else "study", rng_k,
                back="int_wall", art=True, ceiling=True)
        furnish(B, Frame2((x0 + 0.4, 2.3), 0.0), w - 0.8, 7.0, z2, zt - z2, "bedroom", rng_k, back="int_wall",
                ceiling=True, lights=(k != 2))
        # roof garden: a pergola and an olive in a planter, set back from the street
        S.box(x0 + 0.6, x1 - 0.6, 6.0, 6.12, zt + 3.0, zt + 3.12, "steel_dark")
        for (px, py) in [(x0 + 0.7, 6.0), (x1 - 0.7, 6.0), (x0 + 0.7, 11.0), (x1 - 0.7, 11.0)]:
            S.box(px - 0.05, px + 0.05, py - 0.05, py + 0.05, zt + 0.42, zt + 3.1, "steel_dark")
        for j in range(9):
            yy = 6.0 + j * 0.62
            S.box(x0 + 0.6, x1 - 0.6, yy, yy + 0.05, zt + 3.0, zt + 3.16, "steel_dark")
        B.mb("planters", bevel=0.0).box(x0 + 0.6, x0 + 2.0, 3.0, 4.4, zt + 0.42, zt + 1.1, "concrete_board")
    W.box(X0 + n_u * w - 0.15, X0 + n_u * w + 0.15, -1.3, 14.0, -0.3, zt + 0.9, "concrete_board")
    S.box(X0, -X0, 13.4, 14.0, zg, zt + 0.42, "concrete_board")
    # neighbours: a 1950s stucco apartment block and a lower stucco building
    for (x0, x1, h, mat, gl) in [(-34.0, X0 - 0.15, 13.2, "plaster_warm", (1.4, 1.7)), (-X0 + 0.15, 32.0, 7.6, "plaster", (2.2, 1.6))]:
        holes = [(x, x + gl[0], z, z + gl[1]) for x in np.arange(x0 + 1.4, x1 - gl[0] - 0.6, gl[0] + 1.6)
                 for z in np.arange(1.2, h - 2.2, 3.2)]
        wall_openings(W, x0, x1, -0.45, 0.0, 0.0, h, holes, mat)
        for i, (ox0, ox1, oz0, oz1) in enumerate(holes):
            G.quad([(ox0, -0.2, oz0), (ox1, -0.2, oz0), (ox1, -0.2, oz1), (ox0, -0.2, oz1)], "glass_dark")
            I.box(ox0, ox1, -0.12, -0.08, oz0, oz1, "lampshade" if (i * 7) % 5 == 0 else "int_dark")
        S.box(x0, x1, 0.0, 14.0, 0.0, h, mat)
        S.box(x0 - 0.05, x1 + 0.05, -0.6, 14.0, h, h + 0.25, "concrete_light")
        W.box(x0, x1, -3.4, -3.15, -0.3, 0.6, "plaster")
    # street lights and trees on the parkway
    for x in (-24.0, 2.0, 28.0):
        street_light(B, x, -8.1, face=-1.0, energy=320.0)
    cam = (17.0, -27.5, 1.6)
    if not ARGS.noveg:
        rng = B.rng
        treeline(B, ["jacaranda_tree"], [(-40.0, -7.7, 0.0), (-19.5, -7.7, 0.0), (16.5, -7.7, 0.0)], (8.5, 10.0))
        pts = []
        for k in range(n_u):
            x0 = X0 + k * w
            for _ in range(26):
                pts.append((rng.uniform(x0 + 0.4, x0 + w - 0.4), rng.uniform(-2.9, -0.6), 0.55))
        pts = np.array(pts)
        B.plants("courts", ["fern_02", "shrub_02", "calathea_orbifolia_01"], pts, height=0.8, scale=(0.6, 1.3))
        B.plants("court_trees", ["island_tree_01"], np.array([[X0 + 5.6, -1.6, 0.55], [X0 + 2 * w - 5.6, -1.6, 0.55],
                                                             [X0 + 2 * w + 5.6, -1.6, 0.55], [X0 + 4 * w - 5.6, -1.6, 0.55]]),
                 height=4.2, scale=(0.9, 1.1))
        pk = np.array([(x, rng.uniform(-8.6, -6.8), -0.05) for x in np.arange(-60, 60, 0.45)])
        B.plants("parkway", ["shrub_04", "grass_medium_02"], pk, height=0.45, scale=(0.6, 1.4))
        lp = []
        for k in range(n_u):
            x0 = X0 + k * w
            lp += [(x, rng.uniform(-0.4, -0.05), z2 + 0.55) for x in np.arange(x0 + 0.6, x0 + w - 0.5, 0.5)]
        B.plants("loggia_planting", ["shrub_04", "fern_02"], np.array(lp), height=0.5, scale=(0.6, 1.3))
        B.plants("roof_olives", ["island_tree_01"], np.array([[X0 + k * w + 1.3, 3.7, zt + 1.1] for k in range(n_u)]),
                 height=2.6, scale=(0.9, 1.1))
    B.finish()
    sky("qwantani_dusk_2_puresky", 165.0, 1.0, tint=(0.8, 0.9, 1.2))
    camera(cam, (-2.5, 3.0), focal=32.0, shift=(0.0, 0.22))
    return dict(exposure=-0.6)


# ================================================================================================ main

def render_house(n, out_dir):
    global M, _img_cache
    spec = HOUSES[n]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _img_cache = {}
    HAZE_NODES.clear()
    M = Mats()
    B = Build(f"house_{n:02d}", seed=n)
    t0 = time.time()
    opts = spec["fn"](B) or {}
    if ARGS.prefetch:
        print(f"[prefetch] house {n:02d}: assets ready in {ARGS.assets} ({time.time() - t0:.0f}s)")
        return
    setup_render(opts.get("exposure", 0.0), opts.get("look", "AgX - Medium High Contrast"))
    t1 = time.time()
    path = os.path.join(out_dir, f"house_{n:02d}.{'png' if ARGS.png else 'jpg'}")
    if ARGS.png:
        st = bpy.context.scene.render.image_settings
        st.file_format = "PNG"
        st.color_depth = "16"
        st.compression = 15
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


# Exhibition metadata (concepts.json is written from this with --manifest). Names, locations and areas are
# provisional; every residence is a conceptual design study (not built, not commissioned).
META = {
    1: dict(location='Palm Springs, California', area_sf=6200, description=(
        'On the alluvial fan below the San Jacinto Mountains, four walls of split-face ledgestone '
        'pinwheel out from a central stone hearth and continue into the desert as low garden walls, '
        'binding the house to the ground. Three thin white roof planes at different heights turn around '
        'the hearth, each cantilevering as much as 26 feet beyond the glass to shade it from the high '
        'desert sun while framing the mountains. The principal suite, a solid volume of sand-colored '
        'stucco with deep-framed openings, floats on recessed stone piers above a shallow reflecting '
        'court, and native desert planting on decomposed granite takes the place of any lawn.'
    )),
    2: dict(location='Montecito, California', area_sf=6400, description=(
        'Three floor plates of concrete and glass step down the slope on walls of dry-laid stone, each '
        'level drawing back from the one below so that every room gains a terrace, a horizon and a share '
        'of the olive grove. A pool set into the lowest retaining wall completes the composition, and the'
        " house becomes a refinement of the hill's old agricultural terraces rather than an object placed"
        ' upon it.'
    )),
    3: dict(location='Bel Air, California', area_sf=7400, description=(
        'Set into a chaparral ridge above the canyon, a board-formed concrete podium holds the slope, its'
        ' walls continuing along the contours as retaining walls of stacked slate. Above it a long white '
        'volume opens south to the view behind a deep balcony and overhanging roof, while six curved '
        'scoops along its roof turn to the north and wash the rooms below with even, glare-free light. A '
        'pool terrace extends the main floor west over the hillside, and native shrubs, yucca and olive '
        'trees knit the terraces back into the landscape.'
    )),
    4: dict(location='Malibu, California', area_sf=4200, description=(
        'Set into the crest of a grass-covered dune, a volume screened in vertical timber fins '
        'cantilevers over a fully glazed living floor, filtering the coastal glare while framing wide '
        'views across the water. Open timber treads descend through the beach grass to the shoreline, '
        'turning the deck into a slow, ceremonial approach to the sea.'
    )),
    5: dict(location='Pacific Palisades, California', area_sf=3400, description=(
        'A single shell of pale concrete rises, dips and lifts again like fabric caught by the wind, '
        'sheltering a glazed salon at one end and curling down to the ground as its own support at the '
        'other. It stands on the grassland at the top of a coastal bluff, where frameless glass and fine '
        'columns keep the rooms open to sage scrub, iceplant and the Pacific beyond, and a long pool '
        'traces the curve and mirrors its movement.'
    )),
    6: dict(location='Beverly Grove, California', area_sf=4600, description=(
        'Organized around a single great tree, the house turns inward to a stone-paved courtyard and a '
        'reflecting pool, securing complete privacy from the surrounding neighborhood while every room '
        'opens to sky and canopy. Minimal steel frames, full-height glass, timber ceilings and walls of '
        'rough-cut stone let dappled light and the seasons move freely through the plan.'
    )),
    7: dict(location='Trousdale Estates, California', area_sf=5200, description=(
        'A dark volume clad in charred timber rests on a recessed glass pavilion, its weight carried on a '
        'bold cantilever so that the upper floor appears to hover at the edge of its hillside pad. '
        'Precisely framed openings carve views from the monolith toward the basin below, while the living '
        'spaces open fully to a stone terrace, a lap pool and a dry garden of gravel, agave and gnarled '
        'olive trees.'
    )),
    8: dict(location='La Quinta, California', area_sf=6900, description=(
        'At the foot of the mountains above La Quinta, a single roof plane nearly 150 feet long hovers on '
        'a band of clerestory glass over long walls of warm rubble sandstone, shading the house from the '
        'Coachella Valley sun while daylight enters all around its edge. A courtyard cut from the middle of '
        'the roof holds a desert tree, a still basin and succulents, and the stone walls slide out from '
        'under the roof to enclose gardens of agave, ocotillo and barrel cactus. A narrow pool runs west '
        'from the living room into the desert, holding the last light of the winter sun.'
    )),
    9: dict(location='Carmel Highlands, California', area_sf=2600, description=(
        'Raised on a concrete plinth among tall pines, a single-pitched roof lifts toward the view, its '
        'timber-clad solid end giving way to a corner of floor-to-ceiling glass and an elevated deck. The'
        ' house touches the slope lightly, letting the forest floor and its grasses run beneath the '
        'terrace and keeping the canopy present in every room.'
    )),
    10: dict(location='Joshua Tree, California', area_sf=4400, description=(
        'Long walls of rammed earth, drawn from the color and strata of the desert itself, run with the '
        'contours and out into the landscape, while two thin roof planes at different heights slide past '
        'one another above them, the upper one cantilevering 26 feet over the terrace. A small study '
        'floats above the lower roof on a recessed base, and a narrow pool runs the length of the main '
        'terrace, holding the sky within a landscape of Joshua trees, yucca and granite boulder outcrops.'
    )),
    11: dict(location='Lake Arrowhead, California', area_sf=3200, description=(
        'A single horizontal volume of glass beneath a dark, deep-eaved roof hovers on concrete piers at '
        "the water's edge, and the lake completes the composition with its reflection. Behind the "
        'transparent elevation a brick hearth wall anchors the open plan, and a timber dock extends the '
        'line of the house out over the water.'
    )),
    12: dict(location='Beverly Hills, California', area_sf=11800, description=(
        'Four townhouses share a single street front: a plinth of board-formed concrete garden walls and '
        'planted entry courts, and above it two stories veiled by a screen of vertical terracotta '
        'baguettes whose spacing tightens over bedrooms and opens over living rooms, so that each plan '
        'can be read in the rhythm of the street. Blade walls mark the party lines, loggias and roof '
        'gardens step back behind the screen, and at dusk the interiors glow through the terracotta, '
        'giving each residence its own identity within a calm, unified presence.'
    )),
}


NOTE = "Placeholder: an original render made for this site, to be replaced by the owner's work."


def write_manifest(path):
    """concepts.json for the museum: one entry per house, in the order of the twelve frames."""
    items = []
    for n, h in sorted(HOUSES.items()):
        m = META[n]
        items.append(dict(id=f"house_{n:02d}", title=h["title"], location=m["location"], area_sf=m["area_sf"],
                          area=f"{m['area_sf']:,} SF", type="Custom Residential", phase="Concept Design",
                          status="Conceptual design study", description=m["description"], note=NOTE,
                          src=f"concepts/house_{n:02d}.jpg", aspect=1.6, placeholder=True, provisional=True))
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
