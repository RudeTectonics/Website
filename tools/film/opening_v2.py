"""
PARALLAX opening, second cut (10 December brief): ~10.5 s, ten shots, black and white, the architect never shown
face-on, ending on one horizontal pencil line, which the website then follows off the paper (site/src/museum/line.ts).

    python3 opening_v2.py --src DIR --work DIR

Reuses the grading, slow motion and streaming of parallax_edit.py. Writes WORK/opening_clean.mov (ProRes 422 HQ),
WORK/edl_v2.json and WORK/opening_last.png (the frame the line sequence continues from).
"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import parallax_edit as pe  # noqa: E402

Shot = pe.Shot
EDL = [
    Shot("A00", "open", "GEN", purpose="A breath of darkness.", fx=["black:10"]),
    Shot("A01", "studio", "V", 10, 39, 1, "mono", "The studio: frameless glazing, the table, the city in fog. A figure from behind.",
         fx=["fadein:10"]),
    Shot("A02", "silhouette", "O", 20, 51, 1, "mono", "The architect, a silhouette at the trestle table in the concrete hall."),
    Shot("A03", "hand", "V", 70, 94, 1, "mono", "The hand, the bracelets, the pencil (reframed below the face).",
         crop=(440, 340, 1280, 720)),
    Shot("A04", "graphite", "O", 160, 184, 1, "mono", "Macro: graphite on the grain of the paper."),
    Shot("A05", "composition", "O", 95, 117, 1, "mono", "The desk from an oblique: the notebook, the instruments, the first idea."),
    Shot("A06", "perspective", "V", 115, 139, 1, "mono", "Low across the paper: perspective construction lines."),
    Shot("A07", "light", "O", 190, 209, 1, "mono", "The hand against the window light."),
    Shot("A08", "process", "O", 214, 238, 1, "mono", "Confident strokes: the sail forms appear."),
    Shot("A09", "idea", "O", 266, 290, 1, "mono", "The completed page: perspective, notes, regulating lines."),
    Shot("A10", "line", "O", 257, 265, 1 / 3, "mono", "One last horizontal line. The camera stays with it (the website continues it)."),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--work", required=True)
    a = ap.parse_args()
    pe.EDL = EDL
    total = pe.timeline()
    os.makedirs(a.work, exist_ok=True)
    cache = os.path.join(a.work, "cache")
    shots = os.path.join(a.work, "shots")
    os.makedirs(shots, exist_ok=True)
    edl = {"fps": pe.FPS, "frames": total, "seconds": round(total / pe.FPS, 3),
           "shots": [dict(id=s.id, beat=s.act, source={"V": "video_1.mov", "O": "opening (15 s)", "GEN": "generated"}[s.src],
                          source_in=round(s.f0 / pe.FPS, 3) if s.src != "GEN" else None,
                          source_out=round(s.f1 / pe.FPS, 3) if s.src != "GEN" else None, speed=round(s.speed, 3),
                          t0=s.t0, dur=round(s.frames / pe.FPS, 3), purpose=s.purpose) for s in EDL]}
    json.dump(edl, open(os.path.join(a.work, "edl_v2.json"), "w"), indent=1)
    print(f"[edl] {len(EDL)} shots, {total} frames, {total / pe.FPS:.2f} s")
    from concurrent.futures import ProcessPoolExecutor
    from dataclasses import asdict
    jobs = [(asdict(s), a.src, cache, "", None, os.path.join(shots, s.id + ".mkv")) for s in EDL]
    with ProcessPoolExecutor(3) as ex:
        for sid in ex.map(pe.render_shot, jobs):
            print("[shot]", sid, flush=True)
    out = os.path.join(a.work, "opening_clean.mov")
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb48le", "-s", f"{pe.W}x{pe.H}",
                          "-r", str(pe.FPS), "-i", "-", "-c:v", "prores_ks", "-profile:v", "3", "-pix_fmt", "yuv422p10le",
                          "-vendor", "apl0", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", out],
                         stdin=subprocess.PIPE)
    idx = 0
    last = None
    for s in EDL:
        for f in pe.stream(os.path.join(shots, s.id + ".mkv")):
            x = pe.finish(f, idx)
            p.stdin.write((x * 65535).astype("<u2").tobytes())
            last = x
            idx += 1
    p.stdin.close(); p.wait()
    from PIL import Image
    Image.fromarray((last * 255).astype(np.uint8)).save(os.path.join(a.work, "opening_last.png"))
    print("[done]", idx, "frames")


if __name__ == "__main__":
    main()
