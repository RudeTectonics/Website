"""
Pencil-to-city proof of concept (Shots 07-12), low resolution, CPU.

    python3 poc_film.py pages  SET_DIR          page_%04d.png (2048x1152) + tips.json for the sketchbook shot
    python3 poc_film.py film   SET_DIR SK_DIR   flat drawing + 7-stage reveal + quote -> frames, then poc.mp4

Timeline (24 fps), film seconds:
  A 0.00-4.17  Shot 07  sketchbook (Blender render of the real page); the pencil draws the continuous line
  B 4.17-10.0  Shot 08-09 inside the drawing: the city draws itself (strictly the same camera)
  C 10.0-19.0  Shot 10  graphite -> hatching -> clay -> materials -> light -> colour and atmosphere -> final
  Q 17.0-21.5  Shot 11  the quote, once
  D 21.5-23.0  Shot 12  hold on the final frame = the first frame of the interactive scene
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drawing  # noqa: E402

FPS = 24
A_FRAMES = 101                 # sketchbook shot
T_HERO0 = 0.5                  # film time at which the pencil starts the continuous line (drawing time 0)
W, H = 1280, 720
QUOTE = ("Architecture is not meant to grab our attention", "but to seduce our emotions.")


def smooth(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * x * (x * (x * 6 - 15) + 10)


def cmd_pages(set_dir):
    out = os.path.join(set_dir, "pages")
    os.makedirs(out, exist_ok=True)
    r = drawing.Renderer(set_dir, (2048, 1152))
    paper = np.asarray(Image.open(os.path.join(set_dir, "drawing", "paper.png")).resize((2048, 1152), Image.BICUBIC), np.float32) / 255.0
    tips = []
    for f in range(A_FRAMES):
        t = f / FPS - T_HERO0
        D, tip = r.darkness(t)
        img = r.compose(D, paper)
        Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).save(os.path.join(out, f"page_{f + 1:04d}.png"))
        tips.append(None if tip is None else [float(tip[0]), float(tip[1])])
    json.dump(tips, open(os.path.join(out, "tips.json"), "w"))
    print("[pages]", A_FRAMES, "last t", A_FRAMES / FPS - T_HERO0)


def load_rgb(p, size=(W, H)):
    return np.asarray(Image.open(p).convert("RGB").resize(size, Image.LANCZOS), np.float32) / 255.0


def desat(img, s):
    l = (img @ np.array([0.2126, 0.7152, 0.0722], np.float32))[..., None]
    return l + (img - l) * s


def cmd_film(set_dir, sk_dir):
    fr_dir = os.path.join(set_dir, "film")
    os.makedirs(fr_dir, exist_ok=True)
    n = 0

    def put(img):
        nonlocal n
        n += 1
        Image.fromarray((np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8)).save(os.path.join(fr_dir, f"f_{n:05d}.png"))

    # --- A: the sketchbook shot, as rendered
    sk = sorted(f for f in os.listdir(sk_dir) if f.startswith("sk_") and f.endswith(".png"))
    for f in sk:
        put(load_rgb(os.path.join(sk_dir, f)))
    last_sk = load_rgb(os.path.join(sk_dir, sk[-1]))

    # --- B: inside the drawing. The first flat frame IS the last sketchbook frame: the difference between the two
    #        renderings of the same page (lens softness, page light, line weight after the camera) is carried over and
    #        relaxes to zero over 1.5 s. Same geometry, no cut and no crossfade between different images.
    r = drawing.Renderer(set_dir, (W, H))
    t0 = A_FRAMES / FPS - T_HERO0
    D, _ = r.darkness(t0)
    flat0 = r.compose(D)
    residual = last_sk - flat0
    t_end_b = 9.6
    nb = int(round((t_end_b - t0) * FPS))
    for k in range(nb):
        t = t0 + k / FPS
        D, _ = r.darkness(t)
        img = r.compose(D)
        w = 1 - smooth(k / FPS / 1.5)
        put(img + residual * w)
    D_full, _ = r.darkness(9.7)
    notes = r.notes_layer(9.7)
    paper = r.paper

    # --- C: from graphite to reality, all from the SAME camera
    C_a = load_rgb(os.path.join(set_dir, "clay_ambient.png"))
    C_l = load_rgb(os.path.join(set_dir, "clay_lit.png"))
    B_nh = load_rgb(os.path.join(set_dir, "beauty_nohaze.png"))
    B = load_rgb(os.path.join(set_dir, "beauty.png"))
    pos = np.load(os.path.join(set_dir, "data_position.npy"))
    idx = np.rint(np.load(os.path.join(set_dir, "data_index.npy"))[..., 0]).astype(int)
    sky = idx == 0
    # the reveal travels north along the meridian, like the continuous line: near first, the horizon last
    Y = np.where(sky, 6000.0, np.maximum(pos[..., 1], 0.0))
    s_pix = np.log1p(Y / 8.0)
    s_max = math.log1p(4000 / 8.0)
    M = np.clip(C_a * np.clip(B_nh / np.maximum(C_l, 0.02), 0, 1.8), 0, 1)       # materials under neutral light
    S5 = desat(B_nh, 0.35)                                                       # sunlight and shadow, muted
    S6 = desat(B, 0.85)                                                          # colour, reflections, atmosphere
    S7 = np.clip((B - 0.5) * 1.04 + 0.5, 0, 1) * np.array([1.01, 1.0, 0.985], np.float32)   # final grade
    paper_drawn = r.compose(D_full)
    Dg = D_full

    def front(t, a, b, width=0.9):
        f = smooth((t - a) / (b - a)) * (s_max + width * 2) - width
        return smooth((f - s_pix) / width + 0.5)                  # 1 behind the front (revealed)

    nc = int(9.0 * FPS)
    nq0, nq1 = int(7.0 * FPS), int(11.5 * FPS)
    hold = int(1.5 * FPS)
    qimg = quote_layer(W, H)
    rng = np.random.default_rng(5)
    for k in range(nc + int(2.5 * FPS) + hold):
        t = k / FPS
        f3 = front(t, 0.0, 2.6)
        f4 = front(t, 1.4, 4.2)
        f5 = front(t, 2.8, 5.6)
        f6 = front(t, 4.2, 7.0)
        f7 = front(t, 5.8, 8.2)
        skyw = smooth((t - 4.0) / 3.2)
        img = paper_drawn.copy()
        img = img * (1 - f3[..., None]) + (C_a * (1 - 0.75 * Dg[..., None])) * f3[..., None]
        img = img * (1 - f4[..., None]) + (M * (1 - 0.55 * Dg[..., None])) * f4[..., None]
        img = img * (1 - f5[..., None]) + (S5 * (1 - 0.25 * Dg[..., None])) * f5[..., None]
        img = img * (1 - f6[..., None]) + S6 * f6[..., None]
        img = img * (1 - f7[..., None]) + S7 * f7[..., None]
        # the sky: paper -> the white of the study -> the real evening sky, on its own clock
        sk_img = paper * (1 - 0.9 * Dg[..., None]) * (1 - smooth(t / 2.5)) + C_a * smooth(t / 2.5)
        sk_img = sk_img * (1 - skyw) + (S7 if t > 7.0 else S6) * skyw
        img[sky] = sk_img[sky]
        # quote (once), restrained: fade and a 6 px rise
        if nq0 <= k:
            q = smooth((k - nq0) / (1.2 * FPS)) * (1 - smooth((k - (nq1 - FPS)) / (1.2 * FPS)))
            if q > 0:
                dy = int(round(6 * (1 - smooth((k - nq0) / (1.6 * FPS)))))
                a = np.roll(qimg[..., 3], dy, axis=0) * q
                img = img * (1 - a[..., None]) + qimg[..., :3] * a[..., None]
        # subtle film grain; it settles during the final hold so the last frame is exactly the clean frame the
        # interactive scene starts on
        g = 0.008 * smooth(k / FPS) * (1 - smooth((k - (nc + int(2.5 * FPS))) / (0.75 * FPS)))   # grain eases in and out
        if g > 0:
            img = img + rng.normal(0, g, img.shape[:2])[..., None].astype(np.float32)
        put(img)
    final = np.clip(S7, 0, 1)
    Image.fromarray((final * 255 + 0.5).astype(np.uint8)).save(os.path.join(set_dir, "final_frame.png"))
    print("[film] frames", n)
    mp4 = os.path.join(set_dir, "poc_pencil_to_city.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", os.path.join(fr_dir, "f_%05d.png"),
                    "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", mp4], check=True)
    print("[film]", mp4)


def quote_layer(W, H):
    fp = os.path.join(drawing.FONTS, "CormorantGaramond-Italic.ttf")
    img = Image.new("RGBA", (W * 2, H * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype(fp, 40 * 2)
    try:
        f.set_variation_by_name("Light Italic")
    except Exception:
        pass
    cx, y = 0.5 * W * 2, 0.80 * H * 2          # lower third, over the dark paving: legible without a box
    for i, line in enumerate(QUOTE):
        bb = d.textbbox((0, 0), line, font=f)
        d.text((cx - (bb[2] - bb[0]) / 2, y + i * 54 * 2), line, font=f, fill=(246, 240, 230, 255))
    img = img.resize((W, H), Image.LANCZOS)
    a = np.asarray(img, np.float32) / 255.0
    # a faint, wide shadow keeps the type legible over the bright horizon without a box
    sh = np.asarray(img.split()[3].filter(ImageFilter.GaussianBlur(10)), np.float32) / 255.0 * 0.35
    rgb = a[..., :3]
    alpha = a[..., 3]
    out = np.zeros((H, W, 4), np.float32)
    out[..., :3] = rgb * alpha[..., None] / np.maximum(alpha[..., None] + sh[..., None] * (1 - alpha[..., None]), 1e-4)
    out[..., 3] = alpha + sh * (1 - alpha)
    return out


if __name__ == "__main__":
    if sys.argv[1] == "pages":
        cmd_pages(sys.argv[2])
    elif sys.argv[1] == "film":
        cmd_film(sys.argv[2], sys.argv[3])
