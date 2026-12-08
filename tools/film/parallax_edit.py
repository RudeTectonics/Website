"""
PARALLAX opening film: the edit, grade and assembly, from the three source films (never modified).

    python3 parallax_edit.py --src DIR --work DIR [--edl-only] [--only S12,S13] [--preview]

Sources (in --src): video_1.mov (the 10 s film, 10-bit 4:4:4 master), seedance_15s_opening.mp4,
seedance_15s_continuation.mp4.

Writes in --work: edl.json (the timeline, shot by shot), master/PARALLAX_opening_master.mov (ProRes 422 HQ, 10-bit,
with titles), web/intro_clean.mov (ProRes, no titles: the website overlays its own typography), and contact sheets.

The look: black and white until the watercolour, where colour is born; then golden dusk. One grain, one vignette,
one tone curve across all three sources so they read as one film.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field, asdict

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

FPS = 24
W, H = 1920, 1080
SRC = {"V": "video_1.mov", "O": "seedance_15s_opening.mp4", "C": "seedance_15s_continuation.mp4"}
FONT_SANS = "/home/user/Website/node_modules/@fontsource/jost/files/jost-latin-300-normal.woff"
QUOTE = "Architecture is not meant to grab our attention but to seduce our emotions."


@dataclass
class Shot:
    id: str
    act: str
    src: str                 # V, O, C, or GEN (generated here)
    f0: int = 0              # first source frame
    f1: int = 0              # end source frame (exclusive)
    speed: float = 1.0       # 0.5 = half speed (motion-interpolated)
    look: str = "mono"       # mono | emerge | colour
    purpose: str = ""
    crop: tuple | None = None    # (x, y, w, h) in source pixels, scaled back to 1920 x 1080
    fx: list = field(default_factory=list)
    frames: int = 0          # output frames (computed)
    t0: float = 0.0          # timeline position (computed)


# frame numbers are the measured cut points (frame differences) of each source; a few frames are trimmed at each cut
EDL = [
    Shot("S00", "I", "GEN", look="mono", purpose="Darkness. Sound arrives first.", fx=["black:36"]),
    Shot("S01", "I", "O", 0, 89, 1 / 1.5, "mono", "The architect alone at his table in a concrete hall, the island city "
         "beyond the glass. Slowed to 2/3 for weight; fades up from black.", fx=["fadein:30"]),
    Shot("S02", "II", "O", 90, 129, 1, "mono", "His desk: notebook, coffee, set squares. The tools before the idea."),
    Shot("S03", "II", "V", 63, 94, 1, "mono", "Hands and bracelets over the notebook (video 1, reframed to the hands so "
         "the architect stays one person).", crop=(40, 300, 1280, 720)),
    Shot("S04", "II", "O", 132, 155, 1, "mono", "Over the shoulder: the first line on a blank page."),
    Shot("S05", "II", "V", 111, 133, 1, "mono", "Macro: perspective construction lines (video 1)."),
    Shot("S06", "II", "O", 158, 181, 1, "mono", "Macro: graphite shading, the grain of the paper."),
    Shot("S07", "II", "O", 188, 207, 1, "mono", "The hand against the window light, sweeping a curve."),
    Shot("S08", "II", "O", 213, 241, 1, "mono", "The sail-like towers grow under the pencil."),
    Shot("S09", "II", "O", 246, 256, 0.5, "mono", "His eyes; the city reflected in his glasses. Slowed: the one held beat "
         "of the montage."),
    Shot("S10", "II", "O", 257, 265, 1, "mono", "Pencil insert: the last stroke."),
    Shot("S11", "III", "O", 266, 336, 1, "mono", "The finished notebook page ignites: graphite becomes light, the paper "
         "falls away into darkness."),
    Shot("S12", "III", "C", 26, 58, 1, "mono", "The luminous spire in darkness; construction lines fly past."),
    Shot("S13", "III", "C", 59, 71, 1, "mono", "Through the lines."),
    Shot("S14", "III", "V", 223, 240, 1, "mono", "The whole luminous skyline (video 1's transformation, its last beat)."),
    Shot("S15", "III", "C", 72, 80, 1, "mono", "Through the lines: perspective grid."),
    Shot("S16", "III", "C", 81, 92, 1, "mono", "Through the lines: the grid tilts."),
    Shot("S17", "III", "C", 93, 103, 1, "mono", "Through the lines: lines become a vault."),
    Shot("S18", "III", "C", 104, 118, 1, "mono", "Luminous towers rise."),
    Shot("S19", "III", "GEN", look="mono", purpose="Original: a flight around the Meridian, the tower the visitor will "
         "see from the garden, drawn from the website's own sketch strokes (launch/sketch3d.json). It brightens to white.",
         fx=["meridian:52"]),
    Shot("S20", "III", "C", 119, 185, 1 / 1.25, "emerge", "The white becomes paper: the spire drawn in graphite, and the "
         "first watercolour wash. Colour is born here (saturation rises from zero).", fx=["fromwhite:6"]),
    Shot("S21", "IV", "C", 187, 256, 1 / 1.5, "colour", "PARALLAX: ocean left, mountains right, the sail supertall. The "
         "watercolour wash dissolves into the real city.", fx=["watercolour:44", "xfade:8"]),
    Shot("S22", "IV", "C", 258, 272, 1, "colour", "Tower fins and a ribbed facade in the low sun."),
    Shot("S23", "IV", "C", 274, 287, 1 / 1.5, "colour", "Hillside houses with pools, terraces in the cliff."),
    Shot("S24", "IV", "C", 289, 307, 1 / 1.5, "colour", "Palms against the sun on the ocean."),
    Shot("S25", "V", "C", 309, 361, 0.5, "colour", "Arrival: the concrete canopy, the reflecting water, the garden beyond. "
         "Slowed to half speed; its last frame is where the visitor's own view begins."),
]

TITLES = [  # (text, font, size, tracking, start s, end s, y fraction) -- the master only; the website sets its own
    ("PARALLAX", "sans", 46, 0.42, None, None, 0.5),
]


def timeline():
    t = 0
    for s in EDL:
        if s.src == "GEN":
            s.frames = int(s.fx[0].split(":")[1])
        else:
            s.frames = int(round((s.f1 - s.f0) / s.speed))
        s.t0 = round(t / FPS, 4)
        t += s.frames
    return t


# ------------------------------------------------------------------ reading
def read_frames(path, n=None, vf=None):
    cmd = ["ffmpeg", "-v", "error", "-i", path]
    if vf:
        cmd += ["-vf", vf]
    if n:
        cmd += ["-frames:v", str(n)]
    out = subprocess.run(cmd + ["-f", "rawvideo", "-pix_fmt", "rgb48le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(out, np.uint16).reshape(-1, H, W, 3)


def write_ffv1(path, frames_u16):
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb48le", "-s", f"{W}x{H}",
                          "-r", str(FPS), "-i", "-", "-c:v", "ffv1", "-level", "3", "-pix_fmt", "gbrp16le", path],
                         stdin=subprocess.PIPE)
    for f in frames_u16:
        p.stdin.write(np.ascontiguousarray(f).astype("<u2").tobytes())
    p.stdin.close(); p.wait()


def stream(path, vf=None, n=None):
    """Yield frames of a file as float32 RGB, one at a time (no whole shot in memory)."""
    cmd = ["ffmpeg", "-v", "error", "-i", path] + (["-vf", vf] if vf else []) + (["-frames:v", str(n)] if n else [])
    p = subprocess.Popen(cmd + ["-f", "rawvideo", "-pix_fmt", "rgb48le", "-"], stdout=subprocess.PIPE)
    size = W * H * 3 * 2
    while True:
        b = p.stdout.read(size)
        if len(b) < size:
            break
        yield np.frombuffer(b, np.uint16).reshape(H, W, 3).astype(np.float32) / 65535.0
    p.stdout.close(); p.wait()


def shot_source(s: Shot, srcdir: str, cache: str):
    """(path, vf) to stream a shot's frames from, after preparing its slow-motion intermediate if needed."""
    path = os.path.join(srcdir, SRC[s.src])
    vf = f"trim=start_frame={s.f0}:end_frame={s.f1},setpts=PTS-STARTPTS"
    if s.speed != 1:
        # motion-interpolated slow motion, cached losslessly (it is the slow step)
        os.makedirs(cache, exist_ok=True)
        cf = os.path.join(cache, f"{s.src}_{s.f0}_{s.f1}_{s.speed:.3f}.mkv")
        if not os.path.exists(cf):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", path, "-vf", vf + f",setpts={1 / s.speed:.6f}*PTS,"
                            f"minterpolate=fps={FPS}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1", "-an",
                            "-c:v", "ffv1", "-level", "3", "-pix_fmt", "gbrp16le" if s.src == "V" else "gbrp", cf], check=True)
        path, vf = cf, "null"
    if s.crop:
        x, y, w, h = s.crop
        vf += f",crop={w}:{h}:{x}:{y},scale={W}:{H}:flags=lanczos"
    return path, vf


def shot_frames(s: Shot, srcdir: str, cache: str, sketch_path: str):
    if s.src == "GEN":
        data = meridian_data(sketch_path)
        for i in range(s.frames):
            yield meridian_frame(i, s.frames, data)
        return
    path, vf = shot_source(s, srcdir, cache)
    last = None
    k = 0
    for f in stream(path, vf, s.frames):
        last = f; k += 1
        yield f
    while k < s.frames:                    # interpolation can come up a frame short: hold the last
        yield last; k += 1


# ------------------------------------------------------------------ look
def srgb_to_lin(x):
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def lin_to_srgb(x):
    x = np.clip(x, 0, 1)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(x, 1 / 2.4) - 0.055)


LUMA = np.array([0.2126, 0.7152, 0.0722], np.float32)
MONO_MIX = np.array([0.30, 0.59, 0.11], np.float32)        # a panchromatic film response for the colour sources


def tone(x, lo, hi, gamma=1.0):
    """Map [lo, hi] to [0.02, 0.96] with a soft S-curve: one black level and one white level for every shot."""
    y = np.clip((x - lo) / max(hi - lo, 1e-3), 0, 1) ** gamma
    y = y * y * (3 - 2 * y) * 0.35 + y * 0.65                # gentle S
    return 0.02 + 0.94 * y


def mono(img, s: Shot):
    m = (img * (MONO_MIX if s.src == "V" else LUMA)).sum(-1)
    # each source's measured percentiles (p2 / p98) mapped to the same range, so the three films share one print
    lo, hi = {"O": (0.015, 0.93), "V": (0.03, 0.80), "C": (0.0, 0.97)}[s.src]
    if s.id == "S14":
        lo, hi = 0.02, 0.62
    m = tone(m, lo, hi)
    # a whisper of cool in the shadows, warm in the highlights: silver-gelatin, not digital grey
    out = np.stack([m * (0.985 + 0.03 * m), m, m * (1.02 - 0.035 * m)], -1)
    return out


def colour(img):
    # golden dusk: lift the shadows a touch, hold the highlights, slightly richer warm midtones
    x = img
    lum = (x * LUMA).sum(-1, keepdims=True)
    x = lum + (x - lum) * 1.04
    x = np.clip(x, 0, 1)
    x = 0.015 + x * 0.965
    return x


def grain(img, seed, amount=0.016):
    rng = np.random.default_rng(seed)
    n = rng.standard_normal((H // 2, W // 2)).astype(np.float32)
    n = np.asarray(Image.fromarray(n).resize((W, H), Image.BILINEAR), np.float32)
    lum = (img * LUMA).sum(-1, keepdims=True)
    return img + amount * n[..., None] * (0.25 + 2.2 * lum * (1 - lum))


_VIG = None


def vignette(img, k=0.20):
    global _VIG
    if _VIG is None:
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        d = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2) / np.sqrt(2)
        _VIG = (1 - k * np.clip(d - 0.3, 0, 1) ** 1.7)[..., None].astype(np.float32)
    return img * _VIG


# ------------------------------------------------------------------ noise fields (watercolour)
def fbm(seed, w=W, h=H, octaves=5, base=6):
    rng = np.random.default_rng(seed)
    acc = np.zeros((h, w), np.float32)
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        gw, gh = base * 2 ** o, max(2, int(base * 2 ** o * h / w))
        g = rng.random((gh, gw)).astype(np.float32)
        acc += amp * np.asarray(Image.fromarray(g).resize((w, h), Image.BICUBIC), np.float32)
        tot += amp
        amp *= 0.55
    acc /= tot
    return (acc - acc.min()) / (acc.max() - acc.min())


def watercolour(img, t, paper, field_, rim_noise):
    """Painted version of `img` revealed toward the photograph as t goes 0 -> 1.
    Pigment pools at the edge of each wash (the dark rim of a drying bloom); the paper shows through where the wash
    has not yet reached; granulation comes from the paper's tooth."""
    small = Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).resize((W // 4, H // 4), Image.LANCZOS)
    small = small.filter(ImageFilter.MedianFilter(5)).filter(ImageFilter.MedianFilter(5))
    paint = np.asarray(small.resize((W, H), Image.BICUBIC), np.float32) / 255
    paint = np.asarray(Image.fromarray((paint * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(2)), np.float32) / 255
    lum = (paint * LUMA).sum(-1, keepdims=True)
    paint = lum + (paint - lum) * 0.8                          # pigments are a little less saturated than light
    paint = paint * (0.86 + 0.14 * paper[..., None])           # granulation in the paper's tooth
    # transparent wash: multiply over paper white
    paper_rgb = np.array([0.95, 0.93, 0.88], np.float32) * (0.96 + 0.04 * paper[..., None])
    wash = paper_rgb * (0.12 + 0.88 * paint / np.maximum(paper_rgb, 1e-3))
    # how far the wash has spread (0..1 painted), and then how far the photograph has come through it
    spread = np.clip(t * 2.2, 0, 1)
    reveal = np.clip(t * 1.25 - 0.25, 0, 1)
    m_paint = np.clip((spread * 1.25 - field_) * 6, 0, 1)
    m_photo = np.clip((reveal * 1.3 - field_ - 0.15 * rim_noise) * 5, 0, 1)
    rim = np.clip(1 - np.abs(spread * 1.25 - field_) * 14, 0, 1) * (1 - m_photo)
    painted = paper_rgb * (1 - m_paint[..., None]) + wash * m_paint[..., None]
    painted *= (1 - 0.22 * rim[..., None])                      # the darker edge of the wash
    return painted * (1 - m_photo[..., None]) + img * m_photo[..., None]


def gblur(a, sigma):
    """Gaussian blur of a float image (2D) by three box passes per axis (Pillow cannot blur float images)."""
    r = max(1, int(round(sigma * 1.2)))
    for ax in (0, 1):
        for _ in range(3):
            c = np.cumsum(np.pad(a, [(r + 1, r) if k == ax else (0, 0) for k in range(a.ndim)], mode="edge"), axis=ax)
            hi = np.take(c, np.arange(2 * r + 1, c.shape[ax]), axis=ax)
            lo = np.take(c, np.arange(0, c.shape[ax] - 2 * r - 1), axis=ax)
            a = (hi - lo) / (2 * r + 1)
    return a.astype(np.float32)


# ------------------------------------------------------------------ generated: the Meridian in light
def meridian_data(sketch_path):
    d = json.load(open(sketch_path))
    S = [s for s in d["strokes"] if s["kind"] in ("fin", "ring", "hatch", "construction") and s.get("layer") != "ghost"]
    pts = [np.array(s["points"], np.float32) for s in S]
    wts = [float(s.get("weight", 0.5)) for s in S]
    return pts, wts


def meridian_frame(i, n, data):
    pts, wts = data
    c = np.array([-822.0, 245.0, 0.0], np.float32)
    SS = 2                                                     # supersampling
    if True:
        u = i / (n - 1)
        e = u * u * (3 - 2 * u)
        ang = np.radians(-50 + 80 * e)
        r = 330 - 200 * e
        eye = c + np.array([r * np.cos(ang), r * np.sin(ang), 40 + 300 * e], np.float32)
        look = c + np.array([0, 0, 200 + 170 * e], np.float32)
        f = look - eye; f /= np.linalg.norm(f)
        rt = np.cross(f, [0, 0, 1]); rt /= np.linalg.norm(rt)
        up = np.cross(rt, f)
        foc = (W * SS / 2) / np.tan(np.radians(56) / 2)
        im = Image.new("F", (W * SS, H * SS), 0.0)
        dr = ImageDraw.Draw(im)
        for P, wgt in zip(pts, wts):
            q = P - eye
            z = q @ f
            ok = z > 2
            x = W * SS / 2 + foc * (q @ rt) / np.maximum(z, 1e-3)
            y = H * SS / 2 - foc * (q @ up) / np.maximum(z, 1e-3)
            val = float(np.clip(0.25 + 0.9 * wgt, 0.2, 1.0))
            seg = []
            for k in range(len(P)):
                if ok[k] and abs(x[k]) < 8000 and abs(y[k]) < 8000:
                    seg.append((float(x[k]), float(y[k])))
                elif len(seg) > 1:
                    dr.line(seg, fill=val, width=SS); seg = []
                else:
                    seg = []
            if len(seg) > 1:
                dr.line(seg, fill=val, width=SS)
        a = np.asarray(im.resize((W, H), Image.BOX), np.float32)
        glow = gblur(a, 6)
        glow2 = gblur(a, 22)
        v = np.clip(a * 0.95 + glow * 1.6 + glow2 * 1.2, 0, None)
        white = np.clip((u - 0.80) / 0.20, 0, 1) ** 1.5         # the last frames bloom to white (the paper)
        v = v * (1 + 3 * white) + 2.6 * white
        v = 1 - np.exp(-v * 1.3)
        return np.repeat(v[..., None], 3, -1).astype(np.float32)


def meridian_frames(n, sketch_path):
    data = meridian_data(sketch_path)
    return np.stack([meridian_frame(i, n, data) for i in range(n)])


# ------------------------------------------------------------------ titles (master only)
def title_layer(text, size, tracking, alpha):
    font = ImageFont.truetype(FONT_SANS, size)
    im = Image.new("L", (W, H), 0)
    dr = ImageDraw.Draw(im)
    adv = [font.getlength(ch) + size * tracking for ch in text]
    x = (W - (sum(adv) - size * tracking)) / 2
    y = H * 0.5 - size * 0.62
    for ch, a in zip(text, adv):
        dr.text((x, y), ch, font=font, fill=255)
        x += a
    return np.asarray(im, np.float32)[..., None] / 255 * alpha


def quote_layer(alpha):
    font = ImageFont.truetype("/tmp/claude-0/s/794546843775/scratchpad/master/src/CormorantGaramond-Italic.ttf", 40)
    im = Image.new("L", (W, H), 0)
    dr = ImageDraw.Draw(im)
    tw = font.getlength(QUOTE)
    dr.text(((W - tw) / 2, H * 0.84), QUOTE, font=font, fill=255)
    return np.asarray(im.filter(ImageFilter.GaussianBlur(0.4)), np.float32)[..., None] / 255 * alpha


# ------------------------------------------------------------------ per shot
def render_shot(args):
    s_dict, srcdir, cache, sketch_path, prev_last, out_path = args
    s = Shot(**s_dict)
    w = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb48le", "-s", f"{W}x{H}",
                          "-r", str(FPS), "-i", "-", "-c:v", "ffv1", "-level", "3", "-pix_fmt", "gbrp16le", out_path],
                         stdin=subprocess.PIPE)
    put = lambda x: w.stdin.write((np.clip(x, 0, 1) * 65535 + 0.5).astype("<u2").tobytes())
    if s.src == "GEN" and s.fx[0].startswith("black"):
        z = np.zeros((H, W, 3), np.float32)
        for _ in range(s.frames):
            put(z)
        w.stdin.close(); w.wait()
        return s.id
    wc = "watercolour" in " ".join(s.fx)
    if wc:
        paper = fbm(11, octaves=6, base=40)
        # the wash spreads from the spire (upper centre) outward and down, with a ragged, wet edge
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        rad = np.sqrt(((xx - W * 0.47) / W) ** 2 + ((yy - H * 0.35) / H * 0.8) ** 2)
        field_ = np.clip(rad / 0.75 * 0.75 + fbm(5, octaves=5, base=5) * 0.35, 0, 1)
        rim_noise = fbm(7, octaves=4, base=12)
        del yy, xx, rad
    for i, x in enumerate(shot_frames(s, srcdir, cache, sketch_path)):
        if s.look == "mono" and s.src != "GEN":
            x = mono(x, s)
        elif s.look == "emerge":
            u = i / max(1, s.frames - 1)
            m = mono(x, s)
            k = np.clip((u - 0.05) / 0.75, 0, 1) ** 1.4         # colour arrives with the wash
            x = m * (1 - k) + colour(x) * k
        elif s.look == "colour":
            x = colour(x)
        for fx in s.fx:
            name, _, val = fx.partition(":")
            nfx = int(val or 0)
            if name == "fadein" and i < nfx:
                u = i / nfx
                x = x * (u * u * (3 - 2 * u))
            if name == "fromwhite" and i < nfx:
                u = i / nfx
                x = 1 - (1 - x) * (u * u * (3 - 2 * u))
            if name == "watercolour" and i < nfx:
                x = watercolour(x, i / nfx, paper, field_, rim_noise)
            if name == "xfade" and i < nfx and prev_last is not None:
                u = (i + 1) / (nfx + 1)
                x = prev_last * (1 - u) + x * u
        put(x)
    w.stdin.close(); w.wait()
    return s.id


def finish(x, idx):
    x = vignette(x)
    x = grain(x, 1000 + idx)
    return np.clip(x, 0, 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--sketch", default="/home/user/Website/site/public/launch/sketch3d.json")
    ap.add_argument("--edl-only", action="store_true")
    ap.add_argument("--only", default="")
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--assemble-only", action="store_true", help="reuse the rendered shots; only titles and encode")
    a = ap.parse_args()
    total = timeline()
    os.makedirs(a.work, exist_ok=True)
    edl = {"fps": FPS, "frames": total, "seconds": round(total / FPS, 3),
           "shots": [dict(id=s.id, act=s.act, source={"V": "video_1.mov", "O": "opening (15 s)", "C": "continuation (15 s)",
                                                       "GEN": "generated"}[s.src],
                          source_in=round(s.f0 / FPS, 3) if s.src != "GEN" else None,
                          source_out=round(s.f1 / FPS, 3) if s.src != "GEN" else None,
                          speed=round(s.speed, 3), t0=s.t0, dur=round(s.frames / FPS, 3), frames=s.frames, look=s.look,
                          purpose=s.purpose) for s in EDL]}
    json.dump(edl, open(os.path.join(a.work, "edl.json"), "w"), indent=1)
    print(f"[edl] {len(EDL)} shots, {total} frames, {total / FPS:.2f} s")
    if a.edl_only:
        return
    only = set(a.only.split(",")) if a.only else None
    cache = os.path.join(a.work, "cache")
    shot_dir = os.path.join(a.work, "shots")
    os.makedirs(shot_dir, exist_ok=True)
    # render shots (in parallel), each to a lossless 16-bit npy of finished frames
    todo = [s for s in EDL if (only is None or s.id in only)]
    prev = {}
    for k, s in enumerate(EDL):
        if "xfade" in " ".join(s.fx):
            prev[s.id] = EDL[k - 1].id

    def job(s):
        last = None
        if s.id in prev:
            pf = os.path.join(shot_dir, prev[s.id] + ".mkv")
            if os.path.exists(pf):
                last = read_frames(pf)[-1].astype(np.float32) / 65535
        return (asdict(s), a.src, cache, a.sketch, last, os.path.join(shot_dir, s.id + ".mkv"))

    # shots with a cross-fade from the previous shot wait for it
    if a.assemble_only:
        todo = []
    first = [s for s in todo if s.id not in prev]
    second = [s for s in todo if s.id in prev]
    for group in (first, second):
        with ProcessPoolExecutor(a.jobs) as ex:
            for sid in ex.map(render_shot, [job(s) for s in group]):
                print(f"[shot] {sid}", flush=True)
    if only:
        return
    # assemble: one pass, grain and vignette per output frame; two outputs (titled master, clean for the web)
    os.makedirs(os.path.join(a.work, "master"), exist_ok=True)
    os.makedirs(os.path.join(a.work, "web"), exist_ok=True)

    def enc(path):
        return subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb48le", "-s", f"{W}x{H}",
                                 "-r", str(FPS), "-i", "-", "-c:v", "prores_ks", "-profile:v", "3", "-pix_fmt",
                                 "yuv422p10le", "-vendor", "apl0", "-color_primaries", "bt709", "-color_trc", "bt709",
                                 "-colorspace", "bt709", path], stdin=subprocess.PIPE)
    pm = enc(os.path.join(a.work, "master", "PARALLAX_opening_master_video.mov"))
    pw = enc(os.path.join(a.work, "web", "intro_clean.mov"))
    s21 = next(s for s in EDL if s.id == "S21")
    s25 = next(s for s in EDL if s.id == "S25")
    title_in, title_out = s21.t0 + 1.9, s21.t0 + s21.frames / FPS - 0.15
    quote_in, quote_out = s25.t0 + 0.6, s25.t0 + s25.frames / FPS
    idx = 0
    sheet = []
    for s in EDL:
        for i, f in enumerate(stream(os.path.join(shot_dir, s.id + ".mkv"))):
            x = finish(f, idx)
            t = idx / FPS
            pw.stdin.write((x * 65535).astype("<u2").tobytes())
            # master: the name over the city, the quotation over the arrival
            ta = np.clip(min(t - title_in, title_out - t) / 1.0, 0, 1)
            qa = np.clip(min(t - quote_in, quote_out - t + 0.4) / 1.0, 0, 1)
            if ta > 0:
                x = x * (1 - title_layer("PARALLAX", 46, 0.42, ta * 0.92)) + title_layer("PARALLAX", 46, 0.42, ta * 0.92) * 0.97
            if qa > 0:
                ql = quote_layer(qa * 0.9)
                x = x * (1 - ql) + ql * 0.95
            pm.stdin.write((x * 65535).astype("<u2").tobytes())
            if i == s.frames // 2:
                sheet.append(Image.fromarray((x * 255).astype(np.uint8)).resize((384, 216)))
            idx += 1
        print(f"[assemble] {s.id} done ({idx}/{total})", flush=True)
    for p in (pm, pw):
        p.stdin.close(); p.wait()
    cols = 6
    rows = (len(sheet) + cols - 1) // cols
    sh = Image.new("RGB", (cols * 388, rows * 220), "white")
    for k, im in enumerate(sheet):
        sh.paste(im, ((k % cols) * 388, (k // cols) * 220))
    sh.save(os.path.join(a.work, "edit_sheet.jpg"), quality=88)
    print("[done]", total, "frames")


if __name__ == "__main__":
    main()
