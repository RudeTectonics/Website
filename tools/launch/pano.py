"""
Far field for the launch site: one equirectangular Cycles panorama of everything outside the precinct, plus the
distance of every pixel, so the browser can rebuild it as a displaced sphere (correct parallax for static distant
geometry; only disocclusions are wrong).

    python pano.py PAV_BLEND OUT_DIR [--at a,s,z] [--res 4096] [--spp 20] [--haze-km 0.8] [--exposure 0]

Writes OUT_DIR/far_<res>.jpg (linear radiance with haze, encoded v = x/(1+x), x = k * radiance, sRGB; the page decodes
it and tone-maps it with the near field), far_2048.jpg (mobile), far_preview.png (AgX, for documents), far_depth.bin (Uint16, 512 x 256, distance in 0.25 m steps, 65535 = sky) and
far.json (centre, direction mapping, exposure).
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

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "city2"))
sys.path.insert(0, os.path.join(HERE, "..", "master"))
import geom as G  # noqa: E402
import render2 as R  # noqa: E402

DW, DH = 512, 256


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("blend")
    ap.add_argument("out")
    ap.add_argument("--at", default="330,-238,4.0")
    ap.add_argument("--res", type=int, default=4096)
    ap.add_argument("--spp", type=int, default=20)
    ap.add_argument("--haze-km", type=float, default=2.0)
    ap.add_argument("--haze-h", type=float, default=420.0)
    ap.add_argument("--exposure", type=float, default=0.0)
    ap.add_argument("--develop-only", action="store_true")
    ap.add_argument("--hide", default="launch,garden", help="collections drawn as real geometry in the browser")
    ap.add_argument("--device", default="CPU")
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=a.blend)
    sc = bpy.context.scene
    for cname in a.hide.split(","):
        c = bpy.data.collections.get(cname)
        if c is not None:
            c.hide_render = True
    for ob in bpy.data.objects:                  # the garden's lamps and plants, wherever they are linked
        if ob.name.startswith(("garden_", "L_garden")) and not ob.name.startswith("garden_palm"):
            ob.hide_render = True
    at = [float(x) for x in a.at.split(",")]
    eye = G.P2W(*at).tolist()
    cd = bpy.data.cameras.new("cam_pano")
    cd.type = "PANO"
    cd.panorama_type = "EQUIRECTANGULAR"
    cd.clip_start, cd.clip_end = 0.1, 90000.0
    cam = bpy.data.objects.new("cam_pano", cd)
    sc.collection.objects.link(cam)
    cam.location = eye
    cam.rotation_euler = (math.pi / 2, 0.0, 0.0)
    sc.camera = cam
    W, H = a.res, a.res // 2
    R.settings((W, H), a.spp, a.device)
    beauty, pos = os.path.join(a.out, "far.exr"), os.path.join(a.out, "far_pos.exr")
    t0 = time.time()
    if not a.develop_only:
        sc.render.filepath = beauty
        bpy.ops.render.render(write_still=True)
        print(f"[pano] beauty {W}x{H} {a.spp}spp {time.time() - t0:.0f}s", flush=True)
        R.settings((W // 4, H // 4), 4, a.device)
        R.data_pass(pos)
        print(f"[pano] position pass {time.time() - t0:.0f}s", flush=True)

    B = R.read_exr(beauty)
    rgb = np.stack([B["R"], B["G"], B["B"]], -1)
    Q = R.read_exr(pos)
    alpha = Q["A"]
    Pw = np.stack([Q["R"], Q["G"], Q["B"]], -1) / np.maximum(alpha, 1e-4)[..., None]
    sky_q = alpha < 0.5
    e = np.array(eye, np.float32)
    v = Pw - e
    d = np.linalg.norm(v, axis=-1)
    # direction mapping from the geometry pixels: azimuth linear in u, elevation linear in v (top row first)
    hq, wq = alpha.shape
    uu, vv = np.meshgrid((np.arange(wq) + 0.5) / wq, (np.arange(hq) + 0.5) / hq)
    g = ~sky_q & (d > 20)
    az = np.degrees(np.arctan2(v[..., 1], v[..., 0]))
    el = np.degrees(np.arcsin(np.clip(v[..., 2] / np.maximum(d, 1e-6), -1, 1)))
    ku = np.polyfit(vv[g], el[g], 1)
    # azimuth wraps: unwrap relative to the u = 0.5 column
    ref = np.median(az[g & (np.abs(uu - 0.5) < 0.02)])
    daz = (az - ref + 180) % 360 - 180
    kaz = np.polyfit(uu[g] - 0.5, daz[g], 1)
    # the camera is level and faces world +y: snap the fit to the exact equirectangular mapping it measured
    if abs(ku[0] + 180) < 3 and abs(ku[1] - 90) < 2 and abs(kaz[0] + 360) < 6 and abs(ref + kaz[1] - 90) < 2:
        ku, kaz, ref = np.array([-180.0, 90.0]), np.array([-360.0, 0.0]), 90.0
    res_el = float(np.abs(np.polyval(ku, vv[g]) - el[g]).max())
    print(f"[pano] mapping: el = {ku[0]:.2f} v + {ku[1]:.2f} (max err {res_el:.2f} deg); "
          f"az = {kaz[0]:.2f} (u-0.5) + {ref + kaz[1]:.2f}")

    # haze on the full-resolution beauty, from the upsampled distance
    from scipy import ndimage
    zoom = (H / hq, W / wq)
    dfull = ndimage.zoom(np.where(sky_q, 0, d), zoom, order=0)
    skyfull = ndimage.zoom(sky_q.astype(np.uint8), zoom, order=0).astype(bool)
    zfull = ndimage.zoom(np.where(sky_q, e[2], Pw[..., 2]), zoom, order=0)
    azfull = ndimage.zoom(az, zoom, order=0)
    z0, z1 = e[2] + 3.0, zfull + 3.0
    e0, e1 = np.exp(-z0 / a.haze_h), np.exp(-np.clip(z1, -50, 5000) / a.haze_h)
    dz = z1 - z0
    mean_e = np.where(np.abs(dz) > 1e-2, a.haze_h * (e0 - e1) / np.where(np.abs(dz) > 1e-2, dz, 1), e0)
    f = 1 - np.exp(-dfull * mean_e / (a.haze_km * 1000.0))
    f[skyfull] = 0
    T = R.horizon_table()
    for n in sc.world.node_tree.nodes:             # the sky's own tint (blue hour) applies to its haze too
        if n.type == "MIX" and getattr(n, "blend_type", "") == "MULTIPLY":
            T = T * np.array(n.inputs[7].default_value[:3], np.float32)
    # world azimuth (compass, as render2): atan2(x, y)
    vx, vy = np.cos(np.radians(azfull)), np.sin(np.radians(azfull))
    comp = (np.degrees(np.arctan2(vx, vy)) % 360).astype(int) % 360
    rgb = rgb * (1 - f[..., None]) + T[comp] * f[..., None]
    print("[pano] haze mean %.3f" % float(f[~skyfull].mean()))

    # 1) the page's copy: linear radiance, Reinhard-encoded into 8 bits (v = x / (1 + x), x = k * radiance, then the
    #    sRGB transfer), so the far field is tone-mapped in the browser with the near field, by the same operator
    lum = rgb.mean(-1)
    k = float(1.0 / max(2.0 * np.median(lum), 1e-5))
    x = np.maximum(rgb, 0) * k
    v = x / (1.0 + x)
    srgb = np.where(v <= 0.0031308, v * 12.92, 1.055 * np.power(v, 1 / 2.4) - 0.055)
    from PIL import Image
    P = Image.fromarray((np.clip(srgb, 0, 1) * 255 + 0.5).astype(np.uint8))
    P.save(os.path.join(a.out, f"far_{W}.jpg"), quality=90, optimize=True, progressive=True)
    P.resize((2048, 1024), Image.LANCZOS).save(os.path.join(a.out, "far_2048.jpg"), quality=88, optimize=True,
                                               progressive=True)
    # 2) a developed preview (AgX base) for the documentation
    im = bpy.data.images.new("far_dev", W, H, alpha=True, float_buffer=True)
    px = np.ones((H, W, 4), np.float32)
    px[..., :3] = rgb[::-1]
    im.pixels.foreach_set(px.ravel())
    sc.view_settings.view_transform = "AgX"
    try:
        sc.view_settings.look = "None"
    except TypeError:
        pass
    sc.view_settings.exposure = a.exposure
    sc.render.image_settings.media_type = "IMAGE"
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_depth = "8"
    im.save_render(os.path.join(a.out, "far_preview.png"), scene=sc)
    # distance grid for the displaced sphere: the nearest distance in each cell keeps silhouettes on the foreground
    dd = np.where(sky_q, np.inf, d)
    cell = ndimage.minimum_filter(dd, size=(max(1, hq // DH), max(1, wq // DW)))
    gy = ((np.arange(DH) + 0.5) * hq / DH).astype(int)
    gx = ((np.arange(DW) + 0.5) * wq / DW).astype(int)
    grid = cell[np.ix_(gy, gx)]
    q = np.where(np.isfinite(grid), np.clip(grid / 0.25, 1, 65534), 65535).astype("<u2")
    q.tofile(os.path.join(a.out, "far_depth.bin"))
    json.dump(dict(center_world=eye, center_plan=at, res=[W, H], depth_grid=[DW, DH], depth_step=0.25,
                   el_from_v=list(map(float, ku)), az_from_u=[float(kaz[0]), float(ref + kaz[1])],
                   az_convention="degrees, atan2(world y, world x)", haze_km=a.haze_km, encoding="reinhard_srgb", k=k, seconds=round(time.time() - t0)),
              open(os.path.join(a.out, "far.json"), "w"), indent=1)
    print("[pano] done", round(time.time() - t0), "s")


if __name__ == "__main__":
    main()
