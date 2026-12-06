"""
Develop a linear Cycles EXR into a display image with the scene's colour management (AgX), optionally adding
atmospheric depth from the mist pass first (in scene-linear light, before the view transform).

    python develop.py IN.exr OUT.png [--mist DATA.exr --haze 0.55 --haze-color r g b] [--exposure 0] [--grain 0]
"""
import sys, os, argparse
import bpy  # noqa
import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("inp"); ap.add_argument("out")
ap.add_argument("--mist"); ap.add_argument("--haze", type=float, default=0.0)
ap.add_argument("--haze-color", nargs=3, type=float, default=[0.55, 0.62, 0.75])
ap.add_argument("--exposure", type=float, default=0.0)
ap.add_argument("--look", default="AgX - Medium High Contrast")
ap.add_argument("--npy", help="also save the developed float image (0..1 display) as .npy")
ap.add_argument("--position", help="data_position.exr: atmospheric depth from true camera distance")
ap.add_argument("--index", help="data_index.exr: sky pixels (index 0) receive no haze")
ap.add_argument("--cam", nargs=3, type=float, default=[-3.0, 0.0, 1.65])
ap.add_argument("--haze-dist", type=float, default=1400.0, help="distance (m) at which haze reaches 63 %%")
a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:])


def load(path, layer_pass=None):
    im = bpy.data.images.load(path)
    w, h = im.size
    px = np.empty(w * h * 4, dtype=np.float32)
    im.pixels.foreach_get(px)
    return im, px.reshape(h, w, 4)


im, px = load(a.inp)
if a.mist and a.haze > 0:
    mist = np.load(a.mist) if a.mist.endswith(".npy") else load(a.mist)[1][..., 0]
    m = np.clip(mist, 0, 1)[..., None] * a.haze
    px[..., :3] = px[..., :3] * (1 - m) + np.array(a.haze_color, dtype=np.float32) * m
if a.position and a.haze > 0:
    _, pos = load(a.position)
    d = np.linalg.norm(pos[..., :3] - np.array(a.cam, dtype=np.float32), axis=-1)
    sky = np.zeros(d.shape, bool)
    if a.index:
        sky = load(a.index)[1][..., 0] < 0.5
    f = (1 - np.exp(-d / a.haze_dist)) * a.haze
    f[sky] = 0
    # haze colour: the sky itself just above the horizon, so the city dissolves into the real atmosphere
    rows = np.where(sky.any(axis=1))[0]
    band = px[max(rows.max() - 12, 0):rows.max() + 1][sky[max(rows.max() - 12, 0):rows.max() + 1]] if rows.size else None
    col = np.median(band[:, :3], axis=0) if band is not None and len(band) else np.array(a.haze_color, np.float32)
    px[..., :3] = px[..., :3] * (1 - f[..., None]) + col * f[..., None]
    print("[develop] haze colour", col)
im.pixels.foreach_set(px.ravel())
sc = bpy.context.scene
sc.view_settings.view_transform = "AgX"
try:
    sc.view_settings.look = a.look
except TypeError:
    pass
sc.view_settings.exposure = a.exposure
sc.render.image_settings.file_format = "PNG"
sc.render.image_settings.color_depth = "16"
im.save_render(a.out, scene=sc)
print("[develop]", a.out)
