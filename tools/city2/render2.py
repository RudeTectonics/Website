"""
Render a view of the saved city .blend with Cycles, then develop it: physically motivated aerial perspective
(height-dependent haze whose colour is the sky's own horizon at that azimuth), a restrained glow around the sun,
AgX tone mapping.

    python render2.py BLEND OUT_PREFIX --view hero [--res 1280 720] [--spp 64] [--device CPU]
                      [--haze-km 9] [--exposure 0] [--clay] [--no-data] [--hide coll1,coll2]

Writes OUT_PREFIX.exr (linear beauty), OUT_PREFIX_pos.exr (position data pass), OUT_PREFIX.png (developed).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "master"))


def settings(res, spp, device):
    from cycles_device import use_device
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    use_device(device)
    cy = sc.cycles
    cy.samples = spp
    cy.use_adaptive_sampling = True
    cy.adaptive_threshold = 0.025
    cy.use_denoising = True
    try:
        cy.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        pass
    cy.max_bounces = 8
    cy.diffuse_bounces = 3
    cy.glossy_bounces = 4
    cy.transmission_bounces = 8
    cy.transparent_max_bounces = 24
    cy.caustics_reflective = False
    cy.caustics_refractive = False
    cy.blur_glossy = 1.0
    cy.sample_clamp_indirect = 8.0
    sc.render.use_persistent_data = False         # two copies of a large scene do not fit in memory
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.resolution_percentage = 100
    sc.render.film_transparent = False
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.exposure = 0.0
    sc.render.image_settings.media_type = "IMAGE"
    sc.render.image_settings.file_format = "OPEN_EXR"
    sc.render.image_settings.color_depth = "32"


def read_exr(path):
    """All channels of an EXR as float32 arrays (top-down rows), keyed by their last name component."""
    import OpenEXR
    with OpenEXR.File(path, separate_channels=True) as f:
        return {k.split(".")[-1]: v.pixels.astype(np.float32) for k, v in f.channels().items()}


def clay():
    m = bpy.data.materials.new("clay")
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (0.62, 0.61, 0.59, 1)
    b.inputs["Roughness"].default_value = 0.7
    bpy.context.view_layer.material_override = m


def data_pass(path):
    sc = bpy.context.scene
    m = bpy.data.materials.new("data_position")
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    nt.links.new(geo.outputs["Position"], em.inputs["Color"])
    nt.links.new(em.outputs[0], out.inputs["Surface"])
    vl = bpy.context.view_layer
    keep_override = vl.material_override
    vl.material_override = m
    w = sc.world
    bgs = [n for n in w.node_tree.nodes if n.type == "BACKGROUND"]
    old = [b.inputs["Strength"].default_value for b in bgs]
    for b in bgs:
        b.inputs["Strength"].default_value = 0.0
    hidden = []
    for o in sc.objects:
        if (o.type == "LIGHT" or o.name.startswith(("veg_", "trees_"))) and not o.hide_render:
            o.hide_render = True
            hidden.append(o)
    cy = sc.cycles
    keep = (cy.samples, cy.use_denoising, cy.use_adaptive_sampling, cy.max_bounces, cy.pixel_filter_type, sc.render.film_transparent,
            sc.view_settings.view_transform)
    cy.samples, cy.use_denoising, cy.use_adaptive_sampling, cy.max_bounces = 4, False, False, 0
    cy.pixel_filter_type = "BOX"
    sc.render.film_transparent = True
    sc.view_settings.view_transform = "Standard"
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    cy.samples, cy.use_denoising, cy.use_adaptive_sampling, cy.max_bounces, cy.pixel_filter_type, sc.render.film_transparent, \
        sc.view_settings.view_transform = keep
    vl.material_override = keep_override
    for b, s in zip(bgs, old):
        b.inputs["Strength"].default_value = s
    for o in hidden:
        o.hide_render = False


def load_px(path):
    im = bpy.data.images.load(path, check_existing=False)
    w, h = im.size
    px = np.empty(w * h * 4, np.float32)
    im.pixels.foreach_get(px)
    return im, px.reshape(h, w, 4)


def horizon_table(strength_override=None):
    """Mean HDRI radiance (world strength applied) between 0.3 and 4 degrees elevation, per world azimuth (1 deg)."""
    w = bpy.context.scene.world
    env = next(n for n in w.node_tree.nodes if n.type == "TEX_ENVIRONMENT")
    mp = next(n for n in w.node_tree.nodes if n.type == "MAPPING")
    bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
    rot = mp.inputs["Rotation"].default_value[2]
    im = env.image
    W, H = im.size
    px = np.empty(W * H * 4, np.float32)
    im.pixels.foreach_get(px)
    px = px.reshape(H, W, 4)[..., :3]
    v0, v1 = int((0.5 + math.radians(0.3) / math.pi) * H), int((0.5 + math.radians(4.0) / math.pi) * H) + 1
    band = np.median(px[v0:v1], axis=0)                    # (W, 3) per u; the median rejects the sun disc
    lum = band.mean(-1, keepdims=True)
    cap = np.percentile(lum, 97)
    band = band * np.minimum(1.0, cap / np.maximum(lum, 1e-6))
    table = np.zeros((360, 3), np.float32)
    for az in range(360):
        a = math.radians(az)
        wd = np.array([math.sin(a), math.cos(a), 0.0])
        c, s = math.cos(rot), math.sin(rot)
        l = np.array([c * wd[0] - s * wd[1], s * wd[0] + c * wd[1]])
        phi = math.atan2(l[1], -l[0])
        u = (phi / (2 * math.pi) + 0.5) % 1.0
        i = int(u * W)
        lo, hi = max(i - 3 * W // 360, 0), min(i + 3 * W // 360 + 1, W)
        table[az] = band[lo:hi].mean(axis=0)
    lum = table.mean(-1)
    cap = 2.5 * float(np.median(lum))                      # forward scattering glows, but not with the sun's radiance
    table = table * np.minimum(1.0, cap / np.maximum(lum, 1e-6))[:, None]
    return table * (strength_override or bg.inputs["Strength"].default_value)


def develop(exr, pos_exr, out_png, cam_loc, haze_km=14.0, scale_h=420.0, exposure=0.0, glow=0.05, look="AgX - Medium High Contrast",
            sea=-3.0, sun_dir=None, haze=True):
    B = read_exr(exr)
    rgb = np.stack([B["R"], B["G"], B["B"]], -1)
    h, w, _ = rgb.shape
    c = np.array(cam_loc, np.float32)
    if pos_exr and os.path.exists(pos_exr):
        Q = read_exr(pos_exr)
        alpha = Q["A"]
        Pw = np.stack([Q["R"], Q["G"], Q["B"]], -1) / np.maximum(alpha, 1e-4)[..., None]
        sky = alpha < 0.5
    else:
        haze = False
        Pw = np.zeros_like(rgb)
        sky = np.ones(rgb.shape[:2], bool)
    v = Pw - c
    d = np.linalg.norm(v, axis=-1)
    if sun_dir is not None:                               # the sun disc object counts as sky (no haze)
        vd = v / np.maximum(d, 1e-6)[..., None]
        sky |= (vd @ np.asarray(sun_dir, np.float32)) > math.cos(math.radians(0.4))
    if haze:
        z0, z1 = (c[2] - sea), (Pw[..., 2] - sea)
        e0, e1 = np.exp(-z0 / scale_h), np.exp(-np.clip(z1, -50, 5000) / scale_h)
        dz = z1 - z0
        mean_e = np.where(np.abs(dz) > 1e-2, scale_h * (e0 - e1) / np.where(np.abs(dz) > 1e-2, dz, 1), e0)
        tau = d * mean_e / (haze_km * 1000.0)
        f = 1 - np.exp(-tau)
        f[sky] = 0
        T = horizon_table()
        az = (np.degrees(np.arctan2(v[..., 0], v[..., 1])) % 360).astype(int) % 360
        col = T[az]
        rgb = rgb * (1 - f[..., None]) + col * f[..., None]
        print("[develop] haze: mean f %.3f, max f %.3f" % (float(f[~sky].mean()) if (~sky).any() else 0, float(f.max())))
    if glow > 0:
        # a restrained glow: only the very brightest radiance (the sun and its reflections) bleeds a little
        from scipy import ndimage
        lum = rgb.mean(-1)
        hot = np.clip(lum - 6.0, 0, 60)[..., None] * rgb / np.maximum(lum, 1e-4)[..., None]
        bl = np.stack([ndimage.gaussian_filter(hot[..., k], w / 90) for k in range(3)], -1)
        bl2 = np.stack([ndimage.gaussian_filter(hot[..., k], w / 22) for k in range(3)], -1)
        rgb = rgb + glow * (bl + 0.5 * bl2)
    im = bpy.data.images.new("developed", w, h, alpha=True, float_buffer=True)
    px = np.ones((h, w, 4), np.float32)
    px[..., :3] = rgb[::-1]
    im.pixels.foreach_set(px.ravel())
    sc = bpy.context.scene
    sc.view_settings.view_transform = "AgX"
    try:
        sc.view_settings.look = look
    except TypeError:
        pass
    sc.view_settings.exposure = exposure
    sc.render.image_settings.media_type = "IMAGE"
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_depth = "16"
    im.save_render(out_png, scene=sc)
    print("[develop]", out_png)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("blend")
    ap.add_argument("out")
    ap.add_argument("--view", default="hero")
    ap.add_argument("--res", nargs=2, type=int, default=[1280, 720])
    ap.add_argument("--spp", type=int, default=64)
    ap.add_argument("--device", default="CPU")
    ap.add_argument("--haze-km", type=float, default=14.0)
    ap.add_argument("--haze-h", type=float, default=420.0)
    ap.add_argument("--exposure", type=float, default=0.0)
    ap.add_argument("--clay", action="store_true")
    ap.add_argument("--no-data", action="store_true")
    ap.add_argument("--hide", default="")
    ap.add_argument("--develop-only", action="store_true")
    ap.add_argument("--data-only", action="store_true", help="only the position pass (+ develop); run after a --no-data "
                    "beauty render in a separate process when the scene is too large for both in one")
    ap.add_argument("--cam", default="", help="ad-hoc camera in plan coordinates: 'a,s,z;a,s,z;lens' (eye; target; lens)")
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    a = ap.parse_args(argv)
    bpy.ops.wm.open_mainfile(filepath=a.blend)
    sc = bpy.context.scene
    if a.cam:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import geom as G
        from mathutils import Vector
        e3, t3, lens = a.cam.split(";")
        e = Vector(G.P2W(*[float(x) for x in e3.split(",")]).tolist())
        t = Vector(G.P2W(*[float(x) for x in t3.split(",")]).tolist())
        cd = bpy.data.cameras.new("cam_adhoc")
        cd.lens, cd.sensor_width, cd.clip_start, cd.clip_end = float(lens), 36.0, 0.1, 90000.0
        cam = bpy.data.objects.new("cam_adhoc", cd)
        sc.collection.objects.link(cam)
        cam.location = e
        cam.rotation_euler = (t - e).normalized().to_track_quat("-Z", "Y").to_euler()
    else:
        cam = sc.objects.get("cam_" + a.view) or sc.objects.get(a.view)
    sc.camera = cam
    for cname in filter(None, a.hide.split(",")):
        c = bpy.data.collections.get(cname)
        if c:
            c.hide_render = True
    settings(tuple(a.res), a.spp, a.device)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    beauty, pos = a.out + ".exr", a.out + "_pos.exr"
    t0 = time.time()
    if not a.develop_only:
        if a.clay:
            clay()
        t1 = time.time()
        if not a.data_only:
            sc.render.filepath = beauty
            bpy.ops.render.render(write_still=True)
            t1 = time.time()
            print(f"[render] {a.view} {a.res} {a.spp}spp {t1 - t0:.1f}s")
        if not a.no_data:
            if a.clay:
                bpy.context.view_layer.material_override = None
            data_pass(pos)
            print(f"[render] data {time.time() - t1:.1f}s")
    sun = sc.objects.get("sun")
    sun_dir = None
    if sun is not None:
        from mathutils import Vector as V3
        sun_dir = list(-(sun.matrix_world.to_3x3() @ V3((0, 0, -1))) * -1)
        sun_dir = list((sun.matrix_world.to_3x3() @ V3((0, 0, 1))).normalized())
    develop(beauty, None if a.no_data else pos, a.out + ".png", tuple(cam.matrix_world.translation), a.haze_km, a.haze_h, a.exposure,
            sun_dir=sun_dir, haze=not a.no_data)
    json.dump(dict(view=a.view, res=a.res, spp=a.spp, seconds=round(time.time() - t0, 1), device=a.device),
              open(a.out + ".json", "w"))


if __name__ == "__main__":
    main()
