"""
Phase 3 sky: a photographed sky with an unclipped sun, coordinated with one physically matched sun lamp.

The sky photograph (an ambientCG EveningSky EXR, or a Poly Haven HDR) is rotated so that its sun sits where the sun
really is at the site (summer solstice, latitude 34.05 N) at the photograph's own sun elevation. Its sun is then
split off:

- the sun's pixels (radiance above the local sky) are integrated into an irradiance, which becomes the sun lamp's
  strength and colour, so the light on the city is the light of that photograph's sun;
- camera rays see the original photograph, so the visible sun is the photographed sun with its real halo and
  cloud edges (no added disc, no glowing sphere);
- all other rays (diffuse, glossy, transmission) see the photograph with the sun pixels replaced by the sky around
  them; reflections of the sun therefore come from the lamp alone, at the same direction, so the water and glass
  show one sun, not two.

The world keeps one Environment Texture (the sun-less one first), one Mapping and one Background node so that
`render2.horizon_table` (aerial perspective colour) still works.
"""
from __future__ import annotations

import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "city2"))
sys.path.insert(0, os.path.join(HERE, "..", "master"))
import master_scene as ms  # noqa: E402
import plan as P  # noqa: E402

N, L = ms.N, ms.L


def _pixels(im):
    W, H = im.size
    px = np.empty(W * H * 4, np.float32)
    im.pixels.foreach_get(px)
    return px.reshape(H, W, 4)                 # rows bottom-up (Blender), v = 0 at the nadir


def _dirs(W, H):
    """World-local direction of each pixel centre for Blender's equirectangular mapping."""
    u = (np.arange(W) + 0.5) / W
    v = (np.arange(H) + 0.5) / H
    phi = (u - 0.5) * 2 * math.pi              # Blender: u = 0.5 - atan2(y, x) / 2pi
    el = (v - 0.5) * math.pi
    ce = np.cos(el)[:, None]
    x = np.cos(phi)[None, :] * ce
    y = -np.sin(phi)[None, :] * ce
    z = np.broadcast_to(np.sin(el)[:, None], (H, W))
    return np.stack([x, np.broadcast_to(y, (H, W)), z], -1), el


def analyse(path):
    """Find the photographed sun: centroid, integrated irradiance (rgb), and a copy with the sun removed."""
    im = bpy.data.images.load(path, check_existing=True)
    px = _pixels(im)
    H, W = px.shape[:2]
    rgb = px[..., :3].astype(np.float64)
    lum = rgb @ np.array([0.2126, 0.7152, 0.0722])
    dirs, el = _dirs(W, H)
    pk = np.unravel_index(np.argmax(lum), lum.shape)
    d0 = dirs[pk]
    cosang = dirs @ d0
    ring = (cosang < math.cos(math.radians(2.5))) & (cosang > math.cos(math.radians(6.0)))
    bg = float(np.percentile(lum[ring], 90))
    near = cosang > math.cos(math.radians(4.0))
    sun = near & (lum > max(6.0 * bg, 0.02 * float(lum.max())))
    w = lum * sun
    c = (dirs * w[..., None]).reshape(-1, 3).sum(0)
    c = c / np.linalg.norm(c)
    dOmega = (2 * math.pi / W) * (math.pi / H) * np.cos(el)[:, None]
    # local sky under the sun: the median of the ring, per channel
    sky_rgb = np.median(rgb[ring], axis=0)
    excess = np.clip(rgb - sky_rgb[None, None, :], 0, None) * sun[..., None]
    E = (excess * dOmega[..., None]).reshape(-1, 3).sum(0)
    radius = math.degrees(math.acos(min(1.0, float((dirs[sun] @ c).min())))) if sun.any() else 0.0
    nosun = rgb.copy()
    nosun[sun] = sky_rgb
    # soften the seam: blend a 1 px ring outside the mask toward the local sky too
    clipped = float(lum.max()) < 200.0
    return dict(image=im, W=W, H=H, dir=c, peak=float(lum.max()), sky_rgb=sky_rgb, E_rgb=E, sun_px=int(sun.sum()),
                radius_deg=radius, nosun=nosun.astype(np.float32), clipped=clipped)


def _float_image(name, rgb):
    H, W = rgb.shape[:2]
    im = bpy.data.images.new(name, W, H, alpha=False, float_buffer=True)
    px = np.ones((H, W, 4), np.float32)
    px[..., :3] = rgb
    im.pixels.foreach_set(px.ravel())
    im.pack()
    return im


def build(path, strength=1.0, sun_mult=1.0, sun_el=None, warm=(1.0, 1.0, 1.0), lamp_angle=0.53, name="world_p3"):
    """Build the world and the sun lamp. Returns an info dict (sun direction, irradiance, rotation)."""
    A = analyse(path)
    d = A["dir"]
    az_h = math.degrees(math.atan2(d[0], d[1])) % 360
    el_h = math.degrees(math.asin(max(-1.0, min(1.0, d[2]))))
    el = el_h if sun_el is None else sun_el
    sun_az = P.solar_azimuth(max(el, 0.0))
    rot = math.radians(sun_az - az_h)
    a_, e_ = math.radians(sun_az), math.radians(el)
    dw = Vector((math.sin(a_) * math.cos(e_), math.cos(a_) * math.cos(e_), math.sin(e_)))
    # world -> image rotation: the photograph is turned about the vertical so its sun lies on the real solar azimuth.
    # When a target elevation is given (re-aiming the photograph, e.g. Qwantani's sky with Belfast's low sun), a
    # further tilt about the horizontal axis normal to the sun lowers it, so the horizon tilts by no more than the
    # elevation change, and only toward the sun.
    di = Vector(tuple(float(x) for x in d))
    # first a turn about the vertical (horizon stays level), then the smallest tilt for any elevation change
    from mathutils import Quaternion
    qz = Quaternion((0.0, 0.0, 1.0), math.atan2(di.y, di.x) - math.atan2(dw.y, dw.x))
    q = (qz @ dw).rotation_difference(di) @ qz
    euler = q.to_matrix().to_euler("XYZ")
    w = bpy.data.worlds.new(name)
    bpy.context.scene.world = w
    nt = ms.nodes(w)
    out = N(nt, "ShaderNodeOutputWorld")
    tc = N(nt, "ShaderNodeTexCoord")
    mp = N(nt, "ShaderNodeMapping")
    mp.inputs["Rotation"].default_value = tuple(euler)
    L(nt, tc.outputs["Generated"], mp.inputs["Vector"])
    env_ns = N(nt, "ShaderNodeTexEnvironment")          # first: the sun-less sky (used by horizon_table too)
    env_ns.image = _float_image(os.path.basename(path) + "_nosun", A["nosun"])
    env = N(nt, "ShaderNodeTexEnvironment")
    env.image = A["image"]
    for e in (env_ns, env):
        e.interpolation = "Linear"
        L(nt, mp.outputs[0], e.inputs["Vector"])
    lp = N(nt, "ShaderNodeLightPath")
    mix = N(nt, "ShaderNodeMix", data_type="RGBA")
    L(nt, lp.outputs["Is Camera Ray"], mix.inputs["Factor"])
    L(nt, env_ns.outputs["Color"], mix.inputs[6])
    L(nt, env.outputs["Color"], mix.inputs[7])
    tint = N(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
    tint.inputs["Factor"].default_value = 1.0
    L(nt, mix.outputs[2], tint.inputs[6])
    tint.inputs[7].default_value = (*warm, 1.0)
    bg = N(nt, "ShaderNodeBackground")
    L(nt, tint.outputs[2], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = strength
    L(nt, bg.outputs[0], out.inputs[0])
    # the lamp: the photograph's own sun irradiance (rgb), scaled by the world strength
    E = A["E_rgb"] * np.array(warm)
    Elum = float(E @ np.array([0.2126, 0.7152, 0.0722]))
    col = E / max(E.max(), 1e-9)
    sl = bpy.data.lights.new("sun", "SUN")
    sl.energy = Elum * strength * sun_mult if el > 0.0 else 0.0     # twilight: the sun is below the horizon
    sl.color = tuple(float(c) for c in col)
    sl.angle = math.radians(lamp_angle)
    so = bpy.data.objects.new("sun", sl)
    bpy.context.scene.collection.objects.link(so)
    ds = dw
    so.rotation_euler = (-ds).to_track_quat("-Z", "Y").to_euler()
    info = dict(hdri=os.path.basename(path), hdri_sun_azimuth=az_h, hdri_sun_elevation=el_h, sun_elevation=el, reaimed_deg=round(el - el_h, 3), mapping_euler_deg=[math.degrees(x) for x in euler],
                sun_azimuth=sun_az, world_rotation_deg=math.degrees(rot), sun_dir=list(ds), peak=A["peak"],
                sun_pixels=A["sun_px"], sun_radius_deg=A["radius_deg"], irradiance_rgb=[float(x) for x in A["E_rgb"]],
                lamp_energy=sl.energy, lamp_color=list(sl.color), sky_under_sun=[float(x) for x in A["sky_rgb"]],
                clipped=A["clipped"], strength=strength, warm=list(warm))
    print("[sky3]", {k: (round(v, 3) if isinstance(v, float) else v) for k, v in info.items()})
    return info


SKIES = {
    # name: (file relative to the sky folder, world strength, warm tint[, sun elevation to re-aim to])
    "ES032B": ("x4/EveningSkyHDRI032B_4K_HDR.exr", 1.0, (1.0, 1.0, 1.0)),
    "ES037B": ("x4/EveningSkyHDRI037B_4K_HDR.exr", 1.0, (1.0, 1.0, 1.0)),
    "ES040B": ("x4/EveningSkyHDRI040B_4K_HDR.exr", 1.0, (1.0, 1.0, 1.0)),
    "qwantani": ("../../city2/assets/src/qwantani_sunset_puresky_4k.hdr", 1.0, (1.0, 1.0, 1.0)),
    "qwantani_low": ("../../city2/assets/src/qwantani_sunset_puresky_4k.hdr", 1.0, (1.0, 1.0, 1.0), 2.1),
    "ES032B_low": ("x4/EveningSkyHDRI032B_4K_HDR.exr", 1.0, (1.0, 1.0, 1.0), 2.1),
    "qwantani_twilight": ("../../city2/assets/src/qwantani_sunset_puresky_4k.hdr", 1.0, (1.0, 1.0, 1.0), -2.5),
    "belfast": ("../../city2/assets/src/belfast_sunset_puresky_4k.hdr", 1.0, (1.0, 1.0, 1.0)),
}
