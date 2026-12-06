"""
Encode the composed frames + soundtrack into the web deliverables, write the timeline and export the stills.

    python encode.py [--no-webm] [--stills-only]

Inputs : $PX_CINE_TMP/final/f_####.png (compose.py), $PX_CINE_TMP/audio/intro.wav (sound.py)
Outputs: app/public/media/intro/intro_1080.mp4   H.264 High, yuv420p, CRF 20, +faststart, AAC 160k  (<= 14 MB)
         app/public/media/intro/intro_720.mp4    1280x720, same settings                               (<= 6 MB)
         app/public/media/intro/intro_1080.webm  VP9 (CRF 31, 2-pass) + Opus 128k
         app/public/media/intro/intro_timeline.json
         documentation/screenshots/phase-1-3/film_*.jpg (1600 px wide, JPEG q85)

If a file comes out over its budget the CRF is raised by 1 and it is encoded again.
"""
from __future__ import annotations

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cine_common as cc  # noqa: E402

OUT = os.path.join(cc.REPO, "app", "public", "media", "intro")
FRAMES = os.path.join(cc.TMP, "final", "f_%04d.png")
WAV = os.path.join(cc.TMP, "audio", "intro.wav")
MB = 1024 * 1024

# still name -> film frame
STILLS = {
    "film_A_first_line": 84,
    "film_B_plan": 134,
    "film_B_intersection": 176,
    "film_B_tower_sketch": 226,
    "film_C_sketch_to_render": 282,
    "film_C_render": 350,
}


# The flat handoff tail (frames 378-383, #0e0d0c) is written as the exact BT.709 limited-range code that decodes
# closest to #0e0d0c (Y 28, Cb 127, Cr 128 -> RGB 14, 14, 12; 8-bit 4:2:0 cannot hit 14, 13, 12 exactly) instead
# of whatever the RGB->YUV conversion and dithering make of it. A keyframe at the start of the tail then keeps
# the last six frames bit-identical after decoding.
TAIL0 = cc.NFRAMES - 6
TAGS = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]


def yuv_chain(scale):
    sc = f"scale={scale}:flags=lanczos:" if scale else "scale="
    return (sc + "out_color_matrix=bt709:out_range=tv,format=yuv420p,"
            + f"lutyuv=y=28:u=127:v=128:enable='gte(n,{TAIL0})'")


def run(cmd):
    print(" ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)


def h264(path, scale, crf, budget):
    while True:
        vf = ["-vf", yuv_chain(scale), *TAGS, "-force_key_frames", f"expr:eq(n,{TAIL0})"]
        run(["ffmpeg", "-y", "-v", "error", "-framerate", str(cc.FPS), "-i", FRAMES, "-i", WAV, *vf,
             "-c:v", "libx264", "-profile:v", "high", "-preset", "slow", "-crf", str(crf), "-pix_fmt", "yuv420p",
             "-tune", "film", "-g", "48", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-shortest",
             "-movflags", "+faststart", path])
        size = os.path.getsize(path)
        print(f"{os.path.basename(path)}: crf {crf}, {size / MB:.2f} MB", flush=True)
        if size <= budget or crf >= 30:
            return crf, size
        crf += 1


def webm(path, crf=31):
    common = ["-framerate", str(cc.FPS), "-i", FRAMES]
    vp9 = ["-vf", yuv_chain(None), *TAGS, "-c:v", "libvpx-vp9", "-crf", str(crf), "-b:v", "0",
           "-pix_fmt", "yuv420p", "-row-mt", "1", "-threads", "3", "-g", "48"]
    log = os.path.join(cc.TMP, "vp9pass")
    run(["ffmpeg", "-y", "-v", "error", *common, *vp9, "-pass", "1", "-passlogfile", log, "-an", "-f", "null",
         os.devnull])
    run(["ffmpeg", "-y", "-v", "error", *common, "-i", WAV, *vp9, "-pass", "2", "-passlogfile", log,
         "-c:a", "libopus", "-b:a", "128k", "-shortest", path])
    print(f"{os.path.basename(path)}: {os.path.getsize(path) / MB:.2f} MB", flush=True)


def timeline():
    shots = [dict(id=s["id"], start=round(s["f0"] / cc.FPS, 4), end=round((s["f0"] + s["n"]) / cc.FPS, 4),
                  description=s["desc"]) for s in (cc.SHOT[k] for k in ("A", "B1", "B2", "B3", "C", "H"))]
    obj = dict(fps=cc.FPS, duration=cc.DURATION, shots=shots, handoffColor="#%02x%02x%02x" % cc.HANDOFF_SRGB)
    cc.save_json(os.path.join(OUT, "intro_timeline.json"), obj)


def stills():
    from PIL import Image

    os.makedirs(cc.SHOTS_DIR, exist_ok=True)
    for name, f in STILLS.items():
        im = Image.open(FRAMES % f).convert("RGB")
        im = im.resize((1600, round(1600 * im.size[1] / im.size[0])), Image.LANCZOS)
        im.save(os.path.join(cc.SHOTS_DIR, name + ".jpg"), quality=85, optimize=True)
        print("still", name, "<- frame", f)


def main():
    a = sys.argv[1:]
    os.makedirs(OUT, exist_ok=True)
    stills()
    timeline()
    if "--stills-only" in a:
        return
    h264(os.path.join(OUT, "intro_1080.mp4"), None, 20, 14 * MB)
    h264(os.path.join(OUT, "intro_720.mp4"), "1280:720", 21, 6 * MB)
    if "--no-webm" not in a:
        webm(os.path.join(OUT, "intro_1080.webm"))


if __name__ == "__main__":
    main()
