"""
Soundtrack of the opening film, synthesised from the same stroke timeline that draws the lines (numpy).

    python sound.py            -> $PX_CINE_TMP/audio/intro.wav (48 kHz, 16-bit, stereo, 16.000 s)

Layers
- graphite on tracing paper: band-limited noise (two bands, 1.2-3 kHz and 3-9 kHz) with a fast granular
  amplitude modulation (paper tooth), gated by pen contact. Level follows speed^0.6 x pressure, brightness
  follows speed; a soft touch-down tick when the point lands; silence while the pencil is lifted.
  Close-up shots (A, B2) are closer and brighter than B1 / B3.
- paper: a short, soft sheet movement at the cuts (4, 6, 8 s) and as the tracing sheets pass at 10 s.
- atmosphere: from 9.6 s a very low, restrained tone (a root and fifth around 55/82 Hz with filtered room
  noise) that opens slowly through sequence C and fades to digital silence at 16.0 s.
No impacts, whooshes, music or voice.
"""
from __future__ import annotations

import os
import sys
import wave

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cine_common as cc  # noqa: E402

SR = 48000
N = int(cc.DURATION * SR)
rng = np.random.default_rng(16)


def band_noise(n, lo, hi, seed):
    r = np.random.default_rng(seed)
    x = r.normal(0, 1, n)
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, 1 / SR)
    w = np.clip((f - lo * 0.8) / (lo * 0.2), 0, 1) * np.clip((hi * 1.25 - f) / (hi * 0.25), 0, 1)
    y = np.fft.irfft(X * w, n)
    return y / (np.std(y) + 1e-9)


def lowpass_env(x, hz):
    """One-pole smoothing (attack/release symmetric) for control signals."""
    a = np.exp(-2 * np.pi * hz / SR)
    y = np.empty_like(x)
    acc = 0.0
    for i in range(0, len(x), 64):  # block-wise for speed (control-rate)
        seg = x[i:i + 64]
        for j in range(len(seg)):
            acc = a * acc + (1 - a) * seg[j]
        y[i:i + 64] = acc
    return y


def stroke_events():
    """(film time array, speed mm/s, pressure) sample streams for every pencil-contact stroke on screen."""
    ev = []
    shots = {"A": ("plan", ["A"]), "B1": ("plan", ["B1"]), "B2": ("plan", ["B2"]), "B3": ("sketch", ["B3"])}
    for sh, (drawing, phases) in shots.items():
        s0 = cc.SHOT[sh]["f0"] / cc.FPS
        s1 = s0 + cc.SHOT[sh]["n"] / cc.FPS
        for s in cc.load_json(cc.p("strokes", f"{drawing}.json")):
            if s["phase"] not in phases:
                continue
            t = np.asarray(s["t"]) + s0
            x, y, p = np.asarray(s["x"]), np.asarray(s["y"]), np.asarray(s["p"])
            sp = np.hypot(np.gradient(x), np.gradient(y)) / np.maximum(np.gradient(t), 1e-4)
            keep = (t >= s0) & (t < s1)
            if keep.sum() < 2:
                continue
            ev.append(dict(shot=sh, t=t[keep], v=sp[keep], p=p[keep], x=x[keep]))
    return ev


def graphite_layer():
    ev = stroke_events()
    env = np.zeros(N)
    bright = np.zeros(N)
    pan = np.zeros(N)
    ticks = np.zeros(N)
    closeness = {"A": 1.0, "B1": 0.62, "B2": 1.05, "B3": 0.55}
    for e in ev:
        i0 = int(e["t"][0] * SR)
        i1 = int(e["t"][-1] * SR)
        ts = np.arange(i0, i1) / SR
        v = np.interp(ts, e["t"], e["v"])
        p = np.interp(ts, e["t"], e["p"])
        lvl = closeness[e["shot"]] * np.clip(v / 60.0, 0, 3) ** 0.6 * np.clip(p, 0, 1.2) ** 1.2
        env[i0:i1] = np.maximum(env[i0:i1], lvl)
        bright[i0:i1] = np.clip(0.25 + v / 160.0, 0, 1) * (0.7 + 0.3 * closeness[e["shot"]])
        pan[i0:i1] = np.clip((np.interp(ts, e["t"], e["x"]) - np.mean(e["x"])) / 60.0, -0.25, 0.25)
        # touch-down tick: a few ms of brighter noise
        ticks[i0:i0 + int(0.006 * SR)] += 0.6 * closeness[e["shot"]] * np.hanning(int(0.006 * SR))
    env = lowpass_env(env, 60.0)
    bright = lowpass_env(bright, 20.0)
    lo = band_noise(N, 1200, 3000, 1)
    hi = band_noise(N, 3000, 9000, 2)
    hi2 = band_noise(N, 3000, 9000, 3)
    # paper tooth: granular modulation (rectified band noise 80-400 Hz)
    gm = np.abs(band_noise(N, 80, 400, 4))
    gm = 0.45 + 0.55 * gm / (np.percentile(gm, 95) + 1e-9)
    sig_l = (lo * (1 - bright) * 0.8 + hi * bright) * gm
    sig_r = (lo * (1 - bright) * 0.8 + (0.7 * hi + 0.3 * hi2) * bright) * gm
    tk = band_noise(N, 2000, 12000, 5) * ticks
    L = (sig_l * env + tk) * (1 - pan)
    R = (sig_r * env + tk) * (1 + pan)
    return np.stack([L, R], 1) * 0.30


def paper_layer():
    out = np.zeros((N, 2))
    events = [(4.0, 0.30, 0.8), (6.0, 0.26, 0.6), (8.0, 0.32, 0.7), (9.95, 0.9, 0.55)]
    base_l = band_noise(N, 250, 2500, 7)
    base_r = band_noise(N, 250, 2500, 8)
    for t0, dur, amp in events:
        i0 = int((t0 - 0.03) * SR)
        n = int(dur * SR)
        k = np.arange(n) / n
        e = (np.clip(k / 0.12, 0, 1) ** 1.5) * (1 - k) ** 2.2
        # slight crinkle: modulate with slow random grains
        cr = 0.7 + 0.3 * np.abs(band_noise(n, 15, 60, int(t0 * 10)))
        out[i0:i0 + n, 0] += base_l[i0:i0 + n] * e * cr * amp
        out[i0:i0 + n, 1] += base_r[i0:i0 + n] * e * cr * amp
    return out * 0.06


def atmosphere_layer():
    t = np.arange(N) / SR
    a_in = np.clip((t - 9.6) / 3.0, 0, 1) ** 1.8
    a_out = np.clip((16.0 - t) / 1.5, 0, 1) ** 1.6
    swell = a_in * a_out * (0.85 + 0.15 * np.sin(2 * np.pi * 0.11 * t))
    # opens slowly: the fifth and the octave join later
    fifth = np.clip((t - 11.0) / 3.0, 0, 1)
    octv = np.clip((t - 12.5) / 2.5, 0, 1) * 0.5
    ph = rng.uniform(0, 2 * np.pi, 6)
    tone = (np.sin(2 * np.pi * 55.0 * t + ph[0]) + 0.6 * np.sin(2 * np.pi * 55.15 * t + ph[1])
            + fifth * 0.55 * np.sin(2 * np.pi * 82.4 * t + ph[2]) + octv * 0.3 * np.sin(2 * np.pi * 110.1 * t + ph[3]))
    room = band_noise(N, 40, 220, 11) * 0.35
    L = (tone + room) * swell
    R = (tone * 0.97 + band_noise(N, 40, 220, 12) * 0.35) * swell
    return np.stack([L, R], 1) * 0.032


def room_tone():
    t = np.arange(N) / SR
    env = np.clip(t / 1.5, 0, 1) * np.clip((15.4 - t) / 1.0, 0, 1)
    n = band_noise(N, 60, 1200, 21) * env
    return np.stack([n, band_noise(N, 60, 1200, 22) * env], 1) * 0.0022


def main():
    mix = graphite_layer() + paper_layer() + atmosphere_layer() + room_tone()
    mix *= 0.70 / np.max(np.abs(mix))  # peak -3 dBFS
    # last samples exactly silent
    tail = int(0.08 * SR)
    mix[-tail:] = 0.0
    path = cc.p("audio", "intro.wav")
    pcm = (np.clip(mix, -1, 1) * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    rms = lambda a, b: 20 * np.log10(np.sqrt(np.mean(mix[int(a * SR):int(b * SR)] ** 2)) + 1e-9)  # noqa: E731
    print("wrote", path, "peak", round(float(np.max(np.abs(mix))), 3),
          "rms dB A/B/C/end:", [round(rms(a, b), 1) for a, b in ((0, 4), (4, 10), (10, 15), (15.5, 16))])


if __name__ == "__main__":
    main()
