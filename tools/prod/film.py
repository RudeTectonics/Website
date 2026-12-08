"""
Assemble the opening film: the café shots (Cycles frames from cafe.py), graded, then the graphite-to-light
transition (notebook.py), with an original synthesised soundtrack; encode for the web.

    python film.py --cafe DIR_WITH_cafe_####.png --transition DIR_WITH_tr_####.jpg --pen pen.json --out OUT_DIR

Writes OUT_DIR/intro.mp4 (H.264 + AAC), intro.webm (VP9 + Opus), intro_poster.jpg and intro.wav.

Sound (all synthesised here from noise and sines, so there is nothing to license; quiet by design):
- 0-6 s: the café: a low room tone, a faint distant murmur; the pencil on paper, its scratch following the real pen
  speed and pressure from pen.json (close in the macro shot, softer in the wider shots);
- 6-10 s: the room falls away; a warm, very soft swell as the lines light up; water and a little wind as the garden
  appears.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import subprocess
import sys
import wave

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from grade import grade  # noqa: E402

FPS = 24
SR = 48000
SHOTS = dict(S1=(0, 42), S2=(43, 73), S3=(74, 107), S4=(108, 143))


def page_frame(f):
    if f < 43:
        return 0
    return int(round(min(103, (f - 43) * 103 / 100)))


def onepole(x, fc):
    a = 1 - np.exp(-2 * np.pi * fc / SR)
    from scipy.signal import lfilter
    return lfilter([a], [1, -(1 - a)], x)


def band(x, lo, hi):
    from scipy.signal import butter, sosfilt
    sos = butter(4, [lo, hi], btype="band", fs=SR, output="sos")
    return sosfilt(sos, x)


def soundtrack(n_frames, pen, seed=5):
    rng = np.random.default_rng(seed)
    T = n_frames / FPS
    n = int(T * SR)
    t = np.arange(n) / SR
    out = np.zeros((n, 2))
    # café room tone and murmur (0-6.3 s, fading)
    room_env = np.clip((6.6 - t) / 0.8, 0, 1) * np.clip(t / 0.4, 0, 1)
    brown = onepole(rng.normal(0, 1, n), 180.0)
    brown /= np.abs(brown).max() + 1e-9
    murmur = band(rng.normal(0, 1, n), 250, 900) * (0.6 + 0.4 * np.sin(2 * np.pi * 0.37 * t + 1.0))
    murmur /= np.abs(murmur).max() + 1e-9
    room = (0.10 * brown + 0.018 * murmur) * room_env
    out += np.stack([room, room * 0.96], -1)
    # pencil: scratch envelope from the pen path per frame
    frames = pen["pen"] if isinstance(pen, dict) else pen
    env = np.zeros(n)
    for f in range(min(n_frames, 144)):
        if f < 43:
            v, down = 0.35 + 0.25 * np.sin(f / 3.0) ** 2, True          # S1: drawing, heard from behind
        else:
            k = page_frame(f)
            a, b = frames[max(0, k - 1)], frames[k]
            v = min(1.0, 18.0 * np.hypot(b["x"] - a["x"], b["y"] - a["y"])) * b.get("pressure", 0.6)
            down = b.get("down", True)
        if f >= 130:
            down = False                                                 # the hand lifts away
        gain = 0.35 if f < 43 else 1.0 if SHOTS["S3"][0] <= f <= SHOTS["S3"][1] else 0.6
        i0, i1 = int(f / FPS * SR), int((f + 1) / FPS * SR)
        env[i0:i1] = (v * gain) if down else 0.0
    env = onepole(env, 30.0)
    grain = band(rng.normal(0, 1, n), 1800, 7500)
    tooth = 1 + 0.6 * band(rng.normal(0, 1, n), 40, 160) / 3.0          # paper tooth: irregular strokes
    scratch = grain * tooth * env
    scratch /= np.abs(scratch).max() + 1e-9
    pan = 0.15
    out += 0.16 * np.stack([scratch * (1 - pan), scratch * (1 + pan)], -1)
    # transition: warm swell (6-10 s) and a high shimmer as the lines glow
    sw = np.clip((t - 5.8) / 1.6, 0, 1) * np.clip((10.2 - t) / 1.4, 0, 1)
    tone = (np.sin(2 * np.pi * 110 * t) * 0.6 + np.sin(2 * np.pi * 164.8 * t + 0.4) * 0.35 +
            np.sin(2 * np.pi * 220.5 * t + 1.1) * 0.18) * sw
    shimmer = band(rng.normal(0, 1, n), 5000, 11000) * np.clip((t - 6.3) / 1.2, 0, 1) * np.clip((9.2 - t) / 1.2, 0, 1)
    shimmer /= np.abs(shimmer).max() + 1e-9
    out += np.stack([0.045 * tone + 0.012 * shimmer, 0.045 * tone + 0.012 * shimmer], -1)
    # garden: water and a little wind (from 8.6 s)
    g = np.clip((t - 8.6) / 1.2, 0, 1)
    water = band(rng.normal(0, 1, n), 600, 3200) * (0.55 + 0.45 * np.abs(np.sin(2 * np.pi * 0.9 * t) * np.sin(2 * np.pi * 2.3 * t + 0.5)))
    water /= np.abs(water).max() + 1e-9
    wind = onepole(rng.normal(0, 1, n), 400.0)
    wind /= np.abs(wind).max() + 1e-9
    out += np.stack([0.05 * water * g + 0.05 * wind * g, 0.045 * water * g + 0.055 * wind * g], -1)
    # fades
    fade = np.clip(t / 0.25, 0, 1) * np.clip((T - t) / 0.6, 0, 1)
    out *= fade[:, None]
    out *= 0.55 / max(np.abs(out).max(), 1e-6)          # quiet by design: peaks at about -5 dBFS
    return out


def write_wav(path, x):
    pcm = (np.clip(x, -1, 1) * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cafe", required=True)
    ap.add_argument("--transition", required=True)
    ap.add_argument("--pen", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--width", type=int, default=1920)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    seq = os.path.join(a.out, "frames")
    os.makedirs(seq, exist_ok=True)
    cafe = sorted(glob.glob(os.path.join(a.cafe, "cafe_*.png")))
    trans = sorted(glob.glob(os.path.join(a.transition, "tr_*.jpg")))
    k = 0
    for i, f in enumerate(cafe):
        img = np.asarray(Image.open(f).convert("RGB").resize((a.width, a.width * 9 // 16), Image.LANCZOS))
        Image.fromarray(grade(img, "interior", 0.014, 1.0, seed=100 + i)).save(os.path.join(seq, f"f_{k:04d}.jpg"), quality=95)
        k += 1
    for f in trans:
        Image.open(f).convert("RGB").resize((a.width, a.width * 9 // 16), Image.LANCZOS).save(
            os.path.join(seq, f"f_{k:04d}.jpg"), quality=95)
        k += 1
    pen = json.load(open(a.pen))
    wav = os.path.join(a.out, "intro.wav")
    write_wav(wav, soundtrack(k, pen))
    Image.open(os.path.join(seq, f"f_{k - 1:04d}.jpg")).save(os.path.join(a.out, "intro_poster.jpg"), quality=88)
    src = ["-framerate", str(FPS), "-i", os.path.join(seq, "f_%04d.jpg"), "-i", wav]
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *src, "-c:v", "libx264", "-preset", "slow", "-crf", "21",
                    "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-c:a", "aac", "-b:a", "128k", "-shortest",
                    os.path.join(a.out, "intro.mp4")], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *src, "-c:v", "libvpx-vp9", "-crf", "32", "-b:v", "0",
                    "-row-mt", "1", "-deadline", "good", "-cpu-used", "2", "-pix_fmt", "yuv420p", "-c:a", "libopus",
                    "-b:a", "96k", "-shortest", os.path.join(a.out, "intro.webm")], check=True)
    for n in ("intro.mp4", "intro.webm"):
        print(n, os.path.getsize(os.path.join(a.out, n)) // 1024, "KB")
    print("[film]", k, "frames", round(k / FPS, 2), "s")


if __name__ == "__main__":
    main()
