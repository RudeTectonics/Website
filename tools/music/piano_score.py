#!/usr/bin/env python3
"""PARALLAX - "The Line", the piano score of the museum (31 December 2026).

One piano-led composition for the whole visit: the opening film, the architectural drawing that follows it, and the
museum. It replaces the film's own soundtrack (a dark sound design of low chromatic drones, whooshes and clicks with no
stable key: see the analysis in score.json) and runs on one clock from the film's first frame to the museum's loop.

    piano_film   0 s ... 31.5 s, played from the film's t = 0 with the video muted.
                 B minor, 3/4, a 2.4 s bar (one beat = 0.8 s, 75 BPM): the film's own edit is cut on that grid
                 (cuts at 4.8, 7.2, 9.6, 12.0 s; the line grows from 14.4 and 16.8 s). The motif F#-B-C#-D, a line
                 drawn upward, is stated at the city, answered at the desk, rises with the pencil, sparkles with the
                 flash montage (10.7-11.7 s, piano glints synchronised with the flashes) and climbs, one step per
                 beat, over a G - A - Bb - A7 bass while the corridor is built (12.0-19.4 s), broadening (allargando)
                 into the last bar. The picture's last full frame (18.70 s) leaves an A7(b13) chord hanging over the
                 fade; the RELEASE lands at 19.40 s exactly: D major (the soprano's F rises to F#, the bass falls to a
                 deep D) as the museum's own lines sweep across the black. The motif returns transformed (A-D-E-F#,
                 now major) while the drawing forms; G/D as daylight enters the drawn room (22 s); the music settles
                 on D and the tempo eases from 0.8 to 1.0 s per beat. At 27.50 s (LOOP_START) the museum's loop
                 begins; the score's own sound after that is only the ring and reverb of its last chord, which the
                 loop's first bar re-pedals.
    piano_main   the museum's loop, 180 s (60 bars of 3/4 at about 60 BPM, rubato): the piano itself.
    piano_high   the same loop: an occasional upper-register echo of the main line (more distant).
    piano_air    the same loop: the piano's own resonance (soft chord tones through a long, slow-blooming space)
                 and a faint sine pad and air, on the same harmony. Phase-aligned with the two above.
    (garden_air  the existing garden loop, 72 s, non-harmonic (wind, leaves, water); kept as it is.)

The loop is in D major and its harmony is a slow circle in five sections (Arrival - Wandering - Quiet mystery, with a
borrowed Bb and C and a half-cadence of tension - Resolution, the theme in full - Dissolution), returning to the D on
which the film ended. Everything in the loop is rendered on the circle (events wrap, reverbs are circular
convolutions), so the seam is just the next sample. The score's tail flows into it: the score's air layer
cross-fades (equal power, 24.5-27.5 s) into the loop's own air signal, so that at LOOP_START the score's air is
exactly zero and the stem's continues sample-continuously; the piano's last notes are re-pedalled by the loop's first
bass note.

Sound sources
    Piano: Salamander Grand Piano V3 (Yamaha C5) by Alexander Holm, CC BY 3.0
           (https://creativecommons.org/licenses/by/3.0/), source archive.org/details/SalamanderGrandPianoV3,
           taken from the npm packages @audio-samples/piano-velocity{1,2,3,4,5,6,7,8,9,11,13}@1.0.5 (packaging by
           Jan Forst, MIT; the README of each package states the samples' licence). Changes: trimmed, re-panned,
           pitch-shifted by up to one semitone, mixed, reverberated, normalised.
    Everything else (reverbs, pad, air) is synthesised here.

Usage
    python3 tools/music/piano_score.py fetch     download + verify the samples into $PIANO_CACHE (sha512 from npm)
    python3 tools/music/piano_score.py render    render 24-bit WAV masters into $PIANO_OUT (scratch, never the repo)
    python3 tools/music/piano_score.py encode    .ogg (Vorbis) + .mp3 (LAME; gapless tag for the loops) into
                                                 site/public/museum/sound, and score.json
    python3 tools/music/piano_score.py verify    decode what was delivered: seams, hand-off, release, loudness, peaks
    python3 tools/music/piano_score.py all       all of the above
Deterministic: fixed seeds; the same samples give the same files.
"""
import base64
import hashlib
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

import numpy as np
import scipy.signal as ss
import soundfile as sf

SR = 48000
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
SITE = os.path.join(REPO, 'site', 'public', 'museum', 'sound')
SCRATCH = '/tmp/claude-0/s/794546843775/scratchpad/music'
CACHE = os.environ.get('PIANO_CACHE', os.path.join(SCRATCH, 'samples'))
OUT = os.environ.get('PIANO_OUT', os.path.join(SCRATCH, 'wav'))

# ------------------------------------------------------------------------------------------------ the clock
FILM_HANDOVER = 18.70             # film.json: the picture's last full frame
FILM_FADE_END = 19.77
T_RELEASE = 19.40                 # the release: the museum's lines sweep across the black
FILM_BEATS = [0.8] * 21 + [0.82, 0.86, 0.92] + [0.82, 0.85, 0.88] + [0.90] * 3 + [0.93, 0.95, 0.97]
LOOP_START = float(np.sum(FILM_BEATS))          # 27.50 s: bar 11 of the score = bar 0 of the loop
LOOP_START_N = int(round(LOOP_START * SR))      # 1 320 000
FILM_LEN = 31.5
LOOP_BARS = 60
LOOP_SEC = 180.0
LOOP_N = int(LOOP_SEC * SR)                      # 8 640 000
assert abs(LOOP_START - 27.5) < 1e-9 and abs(np.sum(FILM_BEATS[:24]) - T_RELEASE) < 1e-9

PACKAGES = {  # @audio-samples/piano-velocityN@1.0.5: npm dist.integrity
    1: 'vOVsX+44zvLG8hbWWXm/Nzb4wwc1E2oi7XRoPsDg3r5AtYawQPAx1jiK9zupke3IyBttMrOzrteCw47cCvqgcw==',
    2: 'gUvqo2FDBIZoCYzc3/oAoWAzJiGefEfXTrY0NfoHSDosEo7L6MIGvVfr9pXKGJ5wYwFZxaJvVHjKtkAKVYDrMg==',
    3: '/+kUSi6sLJj8QUWGJG4073sEb5oJZI91j0RUhjWYPxiaas3xAO0UtE/Rv8DiMUsNSm9CNgHmRCmAyhbG6zmK/A==',
    4: 'q7TqNxzGPpr+WsluagKkyU7DqpoXzU8YqOuV0N06g6FsiaC6swyQ9PSLUvbJwQ8wLn6dMKWfKfLPJLhJPjsdUQ==',
    5: '9mopzvI/Vh4N0ZZ3yItCn+943xa8a4dKxmEnurGNrOtolsrOj1mCUGgUELFjFn5y1+BviT6cpnw19SIjV2HuqQ==',
    6: 'HHbZdZUJcLG67v1cOS+Y5UrpvhEc/oi+//+Cg/w5rGxTakDVoKV9U0ZBRvH0YtwxH2S0mmxCPsYGiJFALxI5kg==',
    7: 'vKjgDqDZNdRsgkU67hg6YVZL6aXauVEMngJkLt/y2SOtEsHCV28diyjz0EsTpU2yEsADbtkrUuhsV3ZGbsxbLQ==',
    8: '/FNxSkeYe7TqzAb3/RynUvMoKqIA8/AQ8Riiy+v7h2PZufOZ7JU/e0SLGmjoYIIc/9Uy68Fi8jStf9V6s17YrA==',
    9: '8BsolA9rNMRyp5csqpDPdQd+u4VzB0L/Aq9fnhztR/sxIrRnHtxb6N8/AebqLhHx7saNHIzfGbdhWdrA4d6Dxw==',
    11: 'XGPS5yv7bzTUSlHFeWD6aFjwAHbF+DcdHUsc4Ztb9ulOIy9eqsvAXzLnIwiQQiBzLM4amXHGqdgr8imqOkenrQ==',
    13: 'osCvWunCx4wmL/Xb9SE1yxWgoqefs4wd77PhQSHH9Xz+5wDg5r3U+AopufCYqfC01x4w+IloyGhw5XA2Qvgh2g==',
}


def fetch():
    """download the sample packages from the npm registry, check their sha512 and the samples' licence statement"""
    for v, integ in PACKAGES.items():
        d = os.path.join(CACHE, f'v{v}')
        if os.path.isdir(os.path.join(d, 'package', 'audio')):
            continue
        os.makedirs(d, exist_ok=True)
        url = f'https://registry.npmjs.org/@audio-samples/piano-velocity{v}/-/piano-velocity{v}-1.0.5.tgz'
        data = urllib.request.urlopen(url, timeout=120).read()
        assert base64.b64encode(hashlib.sha512(data).digest()).decode() == integ, f'integrity mismatch for v{v}'
        tgz = os.path.join(d, 'pkg.tgz')
        open(tgz, 'wb').write(data)
        with tarfile.open(tgz) as t:
            t.extractall(d, filter='data')
        os.remove(tgz)
        readme = open(os.path.join(d, 'package', 'README.md')).read()
        assert 'CC BY 3.0' in readme and 'Alexander Holm' in readme, f'licence statement missing in v{v}'
        print('fetched', url)


# ------------------------------------------------------------------------------------------------ notes
PCN = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}
NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']


def midi(n):
    """'F#4' -> 66, 'Bb1' -> 34"""
    p = PCN[n[0]]
    i = 1
    while n[i] in '#b':
        p += 1 if n[i] == '#' else -1
        i += 1
    return p + 12 * (int(n[i:]) + 1)


def name(p):
    return f'{NAMES[p % 12]}{p // 12 - 1}'


def hz(p):
    return 440.0 * 2 ** ((p - 69) / 12)


class Tempo:
    """beat durations -> time of (bar, beat) in 3/4"""
    def __init__(self, beats, t0=0.0):
        self.edges = t0 + np.concatenate([[0.0], np.cumsum(beats)])

    def t(self, bar, beat=0.0):
        g = bar * 3 + beat
        i = int(np.floor(g))
        i = min(max(i, 0), len(self.edges) - 2)
        return float(self.edges[i] + (g - i) * (self.edges[i + 1] - self.edges[i]))

    def beat_len(self, bar, beat=0.0):
        i = min(int(bar * 3 + beat), len(self.edges) - 2)
        return float(self.edges[i + 1] - self.edges[i])


# ------------------------------------------------------------------------------------------------ the piano
class Piano:
    """Salamander Grand Piano V3 sampler: 11 velocity layers, a sample every minor third (A, C, D#, F#), pitch-shifted
    by at most one semitone (soxr), onset-trimmed, re-panned to a consistent player's-perspective image (the original
    AB pair puts neighbouring samples far left and far right), with a damper model (sustain pedal: a note rings until
    the first pedal change after its key is released; no dampers from G6 up)."""
    LAYERS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 13]
    # mean RMS (dBFS, first 0.3 s, 7 notes) of each layer, measured on the samples
    CURVE = {1: -36.2, 2: -32.4, 3: -29.1, 4: -26.7, 5: -25.6, 6: -24.3, 7: -23.3, 8: -22.4, 9: -21.7, 11: -19.7, 13: -17.5}
    NO_DAMPER = 91
    MAXLEN = 14.0

    def __init__(self):
        self.raw = {}
        ks = sorted(self.CURVE)
        self._lp = np.array(ks, float)
        self._db = np.array([self.CURVE[k] for k in ks])

    def sample(self, layer, root):
        k = (layer, root)
        if k not in self.raw:
            f = os.path.join(CACHE, f'v{layer}', 'package', 'audio', f'{name(root)}v{layer}.ogg')
            x, sr = sf.read(f, dtype='float32', always_2d=True)
            assert sr == SR
            m = np.abs(x).max(1)
            on = int(np.argmax(m > 0.02 * m.max()))
            x = x[max(0, on - int(0.002 * SR)):]
            x[:48] *= np.linspace(0, 1, 48, dtype=np.float32)[:, None]
            x = x[:int(self.MAXLEN * SR)].copy()
            # re-pan: low notes a little left, high a little right, the original stereo kept within each channel
            seg = x[:SR]
            rl, rr = np.sqrt((seg[:, 0] ** 2).mean()), np.sqrt((seg[:, 1] ** 2).mean())
            pan = float(np.clip((root - 62) / 36.0, -1, 1)) * 0.32
            gl, gr = np.cos(np.pi / 4 * (1 + pan)), np.sin(np.pi / 4 * (1 + pan))
            k0 = np.sqrt(rl ** 2 + rr ** 2)
            x[:, 0] *= gl * k0 / rl
            x[:, 1] *= gr * k0 / rr
            self.raw[k] = x
        return self.raw[k]

    def layer_gain(self, v):
        lp = float(np.clip(v * 16 + 0.5, 1, 13))
        layer = min(self.LAYERS, key=lambda L: abs(L - lp))
        g_db = np.interp(lp, self._lp, self._db) - self.CURVE[layer] + 2.5 * np.log2(max(v, 0.03) / 0.35)
        return layer, 10 ** (g_db / 20)

    def note(self, p, v, t_damp):
        """one note: stereo float32, from its onset; t_damp = seconds from the onset to the damper (inf: none)"""
        layer, g = self.layer_gain(v)
        root = int(np.clip(21 + 3 * round((p - 21) / 3), 21, 108))
        x = self.sample(layer, root)
        sh = p - root
        if sh:
            import soxr
            r = 2 ** (sh / 12)
            x = soxr.resample(x, SR * r, SR, quality='VHQ').astype(np.float32)
        tau = float(np.interp(p, [21, 48, 72, 96], [0.34, 0.2, 0.11, 0.07]))
        n = len(x)
        if p < self.NO_DAMPER and np.isfinite(t_damp):
            nd = int(max(t_damp, 0.03) * SR)
            n = min(n, nd + int(7 * tau * SR))
            y = x[:n] * g
            if n > nd:
                y[nd:] *= np.exp(-np.arange(n - nd) / (tau * SR))[:, None].astype(np.float32)
        else:
            y = x[:n] * g
        f = min(n, int(0.25 * SR))
        y[-f:] *= np.linspace(1, 0, f, dtype=np.float32)[:, None] ** 2
        return y


def damp_time(t_on, t_off, changes, ups=()):
    """when the damper falls on a note: at the key's release if the pedal is up then, else at the first pedal change
    after the release (a change = the pedal lifted for a moment)"""
    for a, b in ups:
        if a <= t_off < b:
            return t_off - t_on
    later = [c for c in changes if c >= t_off]
    return (min(later) - t_on) if later else np.inf


def place(buf, y, t, wrap=False):
    i = int(round(t * SR))
    if wrap:
        n = len(buf)
        i %= n
        while len(y):
            k = min(len(y), n - i)
            buf[i:i + k] += y[:k]
            y = y[k:]
            i = 0
    else:
        if i < 0:
            y = y[-i:]
            i = 0
        k = min(len(y), len(buf) - i)
        if k > 0:
            buf[i:i + k] += y[:k]


def render_notes(piano, notes, n, changes, ups=(), wrap=False):
    """notes: [(t_on, midi, vel, t_off)] -> stereo buffer"""
    buf = np.zeros((n, 2), np.float32)
    for t, p, v, toff in notes:
        y = piano.note(p, v, damp_time(t, toff, changes, ups))
        place(buf, y, t, wrap)
    return buf


# ------------------------------------------------------------------------------------------------ space
def bands_shape(nz, rts, t, rng):
    """noise shaped per octave band with its own decay (frequency-dependent RT60)"""
    n = len(t)
    F = np.fft.rfftfreq(n, 1 / SR)
    X = np.fft.rfft(nz)
    out = np.zeros(n)
    cs = sorted(rts)
    lc = np.log2(np.array(cs, float))
    for c in cs:
        w = np.exp(-0.5 * ((np.log2(np.maximum(F, 1)) - np.log2(c)) / 0.6) ** 2)
        wsum = sum(np.exp(-0.5 * ((np.log2(np.maximum(F, 1)) - l) / 0.6) ** 2) for l in lc)
        b = np.fft.irfft(X * w / (wsum + 1e-9), n)
        out += b * np.exp(-6.91 * t / rts[c])
    return out


def hall_ir(seed, length=4.5, predelay=0.018, rts=None, swell=0.0, early=True):
    """a synthetic hall: early reflections and a decorrelated stereo tail whose decay depends on frequency.
    swell > 0: the whole response rises over `swell` seconds (no attack: used for the air's resonance cloud)"""
    rng = np.random.default_rng(seed)
    rts = rts or {63: 2.7, 125: 2.6, 250: 2.4, 500: 2.2, 1000: 2.0, 2000: 1.75, 4000: 1.4, 8000: 1.0, 16000: 0.6}
    n = int(length * SR)
    t = np.arange(n) / SR
    ir = np.zeros((n, 2))
    for c in range(2):
        tail = bands_shape(rng.standard_normal(n), rts, t, rng)
        ramp = np.clip((t - predelay) / 0.07, 0, 1) ** 1.5
        tail *= ramp
        if early:
            for k in range(14):
                d = predelay + rng.uniform(0.002, 0.075)
                g = 0.6 * np.exp(-(d - predelay) / 0.05) * rng.choice([-1, 1])
                ir[int(d * SR), c] += g * 3.0
        ir[:, c] += tail / (np.sqrt((tail ** 2).sum()) + 1e-12) * 2.2
    if swell > 0:
        env = np.where(t < swell, np.sin(np.pi / 2 * t / swell) ** 2, 1.0)
        ir *= env[:, None]
    # soften the very top
    ir = eq_fft(ir, lambda f: 1 / np.sqrt(1 + (f / 11000) ** 4))
    ir /= np.sqrt((ir ** 2).sum(0, keepdims=True))
    return ir


def eq_fft(x, H):
    """zero-phase filtering in the frequency domain (circular over the buffer: loop-safe)"""
    n = len(x)
    F = np.fft.rfftfreq(n, 1 / SR)
    h = H(F)
    if x.ndim == 1:
        return np.fft.irfft(np.fft.rfft(x) * h, n)
    return np.stack([np.fft.irfft(np.fft.rfft(x[:, c]) * h, n) for c in range(x.shape[1])], -1)


def conv(x, ir, circular):
    if circular:
        n = len(x)
        out = np.empty((n, 2))
        for c in range(2):
            h = np.zeros(n)
            h[:len(ir)] = ir[:, c]
            out[:, c] = np.fft.irfft(np.fft.rfft(x[:, c]) * np.fft.rfft(h), n)
        return out
    return np.stack([ss.fftconvolve(x[:, c], ir[:, c])[:len(x)] for c in range(2)], -1)


def width(x, w):
    m = (x[:, 0] + x[:, 1]) / 2
    s = (x[:, 0] - x[:, 1]) / 2 * w
    return np.stack([m + s, m - s], -1)


def tone_eq(f, hp=30.0, shelf_db=-1.5, shelf_f=7000.0, low_db=0.8):
    hp_ = (f / hp) ** 4 / (1 + (f / hp) ** 4)
    hs = 10 ** (shelf_db / 20 * (1 / (1 + (shelf_f / np.maximum(f, 1)) ** 2)))
    lw = 10 ** (low_db / 20 * np.exp(-0.5 * (np.log2(np.maximum(f, 1) / 160) / 1.0) ** 2))
    return hp_ * hs * lw


def space(dry, ir, wet_db, circular, w=1.0, shelf_db=-1.5):
    wet = conv(dry.astype(float), ir, circular) * 10 ** (wet_db / 20)
    y = dry + wet
    y = eq_fft(y, lambda f: tone_eq(f, shelf_db=shelf_db))
    return width(y, w)


# ------------------------------------------------------------------------------------------------ harmony
# chord -> (bass, inner voices): the left hand's voicing and the air's pitch material
CH = {
    'Dmaj9': ('D2', ['A2', 'F#3', 'C#4', 'E4']), 'Dadd9': ('D2', ['A2', 'E3', 'F#3']),
    'Bmadd9': ('B1', ['F#2', 'D3', 'C#4']), 'Bm11': ('B1', ['F#2', 'A3', 'D4', 'E4']),
    'Bm9': ('B1', ['F#2', 'A3', 'C#4', 'D4']), 'Bm7': ('B1', ['F#2', 'A3', 'D4']),
    'Gmaj7#11': ('G1', ['D3', 'F#3', 'B3', 'C#4']), 'Gmaj9#11': ('G1', ['D3', 'F#3', 'A3', 'C#4']),
    'Gmaj9': ('G1', ['D3', 'F#3', 'A3', 'B3']), 'Gmaj7': ('G2', ['D3', 'F#3', 'B3']),
    'G/D': ('D2', ['G2', 'B2', 'D3', 'A3']),
    'Em9': ('E2', ['B2', 'G3', 'D4', 'F#4']), 'Em7': ('E2', ['B2', 'D3', 'G3']),
    'A9no3': ('A1', ['E2', 'B2', 'E3']), 'A11': ('A1', ['E2', 'G3', 'B3', 'D4']),
    'A13sus4': ('A1', ['G2', 'D3', 'F#3', 'B3']), 'A7': ('A1', ['E2', 'G2', 'C#3']),
    'A7sus4': ('A1', ['E2', 'G2', 'D3']), 'A7b9': ('A1', ['G2', 'C#3', 'A#3']), 'A7b13': ('A1', ['G2', 'C#3', 'F3']),
    'A/C#': ('C#2', ['A2', 'E3', 'A3']), 'D/A': ('A1', ['D3', 'F#3', 'A3']), 'D/F#': ('F#2', ['A2', 'D3', 'A3']),
    'F#m7': ('F#2', ['C#3', 'E3', 'A3']),
    'Bbmaj9#11': ('A#1', ['F2', 'D3', 'A3', 'C4', 'E4']), 'Bbmaj7#11': ('A#1', ['F2', 'D3', 'A3', 'E4']),
    'Bbmaj7': ('A#1', ['F2', 'A2', 'D3']), 'Gm6/Bb': ('A#1', ['G2', 'D3', 'E3']),
    'Cmaj9#11': ('C2', ['G2', 'E3', 'B3', 'D4', 'F#4']), 'Gm9': ('G1', ['D2', 'A#2', 'A3']),
    'G#m7b5': ('G#1', ['F#2', 'B2', 'D3']),
}


def air_voicing(ch):
    """the air's pitches: the bass an octave or two up and the inner voices, folded into A2..B4"""
    b, inner = CH[ch]
    ps = [midi(b)] + [midi(x) for x in inner]
    out = []
    for p in ps:
        while p < 45:
            p += 12
        while p > 71:
            p -= 12
        if p not in out:
            out.append(p)
    return sorted(out)


# ------------------------------------------------------------------------------------------------ the score (film)
FILM_CHORDS = [  # (bar, beat, chord) for the air
    (0, 0, 'Bmadd9'), (1, 0, 'Gmaj7#11'), (2, 0, 'Em9'), (3, 0, 'A9no3'), (4, 0, 'D/F#'), (5, 0, 'Gmaj9'),
    (6, 0, 'A11'), (7, 0, 'Bbmaj9#11'), (7, 2, 'A7b13'), (8, 0, 'Dmaj9'), (9, 0, 'G/D'), (10, 0, 'Dadd9'),
]
# (bar, beat, note, duration in beats, velocity); bar 8 beat 0 = 19.40 s, the release
FILM_NOTES = [
    # B0 0.0 s - the city at night: B minor, the motif's first two notes
    (0, 0.06, 'B1', 3, .25), (0, 0.08, 'F#2', 3, .21),
    (0, 1, 'F#4', 1, .24), (0, 2, 'B4', 1, .26),
    # B1 2.4 s - the architect at the window: G major 7 with a raised 11th (C#), resolving to D
    (1, 0, 'G1', 3, .22), (1, 0.02, 'D2', 3, .18),
    (1, 0, 'C#5', 2, .28), (1, 1, 'F#3', 1, .15), (1, 1.02, 'B3', 1, .14), (1, 2, 'D5', 1.5, .26),
    # B2 4.8 s - at the desk; the hand begins to draw (6.0 s): the left hand begins to move
    (2, 0, 'E2', 3, .24), (2, 0.02, 'B2', 3, .19),
    (2, 1, 'F#5', 1, .27), (2, 2, 'E5', 1, .23),
    (2, 1.5, 'G3', .5, .16), (2, 2, 'B3', .5, .17), (2, 2.5, 'D4', .5, .18),
    # B3 7.2 s - the desk, the pencils: A, the melody's D (a suspension) falling to C#
    (3, 0, 'A1', 3, .25), (3, 0.5, 'E3', .5, .18), (3, 1, 'A3', .5, .18), (3, 1.5, 'B3', .5, .19),
    (3, 2, 'E4', .5, .19), (3, 2.5, 'C#4', .5, .18),
    (3, 0, 'D5', 2, .26), (3, 2, 'C#5', 1, .24),
    # B4 9.6 s - the pencil on the paper: the motif, now major (A-D-E), over D/F#
    (4, 0, 'F#2', 3, .28), (4, 0.5, 'A2', .5, .2), (4, 1, 'D3', .5, .21), (4, 1.5, 'A3', .5, .22),
    (4, 2, 'D4', .5, .22), (4, 2.5, 'E4', .5, .22),
    (4, 0, 'A4', 1, .30), (4, 1, 'D5', 1, .32), (4, 2, 'E5', 1, .34),
    # B5 12.0 s - the luminous line: the motif completes on F# (G major 9); the long ascent begins
    (5, 0, 'G1', 3, .33), (5, 0.02, 'G2', 3, .29),
    (5, 0.5, 'D3', .5, .24), (5, 1, 'F#3', .5, .25), (5, 1.5, 'A3', .5, .26), (5, 2, 'B3', .5, .27), (5, 2.5, 'D4', .5, .28),
    (5, 0, 'F#5', 1.5, .38), (5, 0.01, 'D5', 1, .25), (5, 1.5, 'A5', 1.5, .36),
    # B6 14.4 s - the line rises, the corridor appears: A pedal (A11), the soprano B, C#
    (6, 0, 'A1', 3, .37), (6, 0.02, 'A2', 3, .32),
    (6, 0.5, 'E3', .5, .27), (6, 1, 'G3', .5, .28), (6, 1.5, 'B3', .5, .30), (6, 2, 'D4', .5, .31), (6, 2.5, 'E4', .5, .33),
    (6, 0, 'B5', 1.5, .40), (6, 0.01, 'E5', 1, .28), (6, 1.5, 'C#6', 1.5, .42), (6, 1.51, 'G5', 1, .30),
    # B7 16.8 s (broadening) - the corridor is built: B flat (major 9, #11), then A7 with a flat 13th, held over
    # the picture's last frame and released (pedal change) 50 ms after the release chord sounds
    (7, 0, 'A#1', 2, .44), (7, 0.02, 'F2', 2, .37),
    (7, 1 / 3, 'D3', .4, .30), (7, 2 / 3, 'F3', .4, .31), (7, 1, 'A3', .4, .33), (7, 4 / 3, 'C4', .4, .35), (7, 5 / 3, 'E4', .4, .37),
    (7, 0, 'D6', 1, .46), (7, 0.01, 'F5', 1, .32), (7, 1, 'E6', 1, .49), (7, 1.01, 'A5', 1, .34),
    (7, 2, 'A1', 0.9, .49), (7, 2.02, 'A2', 0.9, .43), (7, 2.04, 'G3', 0.9, .37),
    (7, 2, 'F6', 0.9, .52), (7, 2.03, 'C#5', 0.9, .40), (7, 2.05, 'G5', 0.9, .40),
    # R1 19.40 s - THE RELEASE: D major 9, a deep D, the soprano F -> F#; the motif in major blooms
    (8, 0, 'D1', 3, .50), (8, 0, 'D2', 3, .46), (8, 0.05, 'A2', 3, .42),
    (8, 0.08, 'F#3', 2.5, .38), (8, 0.10, 'C#4', 2.5, .34), (8, 0.12, 'E4', 2.5, .36),
    (8, 0, 'F#6', 6, .58), (8, 0.03, 'A5', 3, .44),
    (8, 1, 'A4', .5, .33), (8, 1.5, 'D5', .5, .34), (8, 2, 'E5', 1, .35),
    (8, 2, 'D3', .5, .22), (8, 2.5, 'A3', .5, .22),
    # R2 21.95 s - daylight enters the drawn room: G over D
    (9, 0, 'F#5', 2, .37),
    (9, 0, 'D2', 3, .32), (9, 0.5, 'G2', .5, .24), (9, 1, 'D3', .5, .24), (9, 1.5, 'G3', .5, .25),
    (9, 2, 'B3', .5, .25), (9, 2.5, 'D4', .5, .24),
    (9, 1, 'A5', 1, .32), (9, 1.5, 'E6', 1.5, .15), (9, 2, 'G5', 1, .27),
    # R3 24.65 s - settling on D (add 9), F#-E and an open C# that the loop's first D resolves (bar 11 = 27.50 s)
    (10, 0, 'D2', 3, .29), (10, 0.03, 'A2', 3, .24), (10, 1, 'E3', 1, .21), (10, 1.5, 'F#3', 1, .21),
    (10, 0, 'F#5', 1, .30), (10, 0.02, 'D5', 1, .22), (10, 1, 'E5', 1, .28), (10, 2, 'C#5', 2, .23),
]
# glints of the flash montage (absolute seconds: the flashes at 10.67, 10.97, 11.17, 11.37, 11.67 s)
FILM_GLINTS = [(10.68, 'A6', .15), (10.98, 'B6', .14), (11.18, 'F#6', .15), (11.38, 'D7', .13), (11.68, 'E6', .13)]
FILM_EXACT = {(8, 0)}             # the release's bass and soprano are not humanised


def film_events(rng):
    tm = Tempo(FILM_BEATS + [1.0] * 6)
    ev = []
    for bar, beat, nt, dur, vel in FILM_NOTES:
        t = tm.t(bar, beat)
        if (bar, beat) not in FILM_EXACT:
            t += float(np.clip(rng.normal(0, 0.004), -0.008, 0.008))
        toff = tm.t(bar, beat + dur) - 0.02
        ev.append((t, midi(nt), float(np.clip(vel + rng.normal(0, 0.008), 0.05, 0.9)), toff))
    for t, nt, vel in FILM_GLINTS:
        ev.append((t, midi(nt), vel, t + 0.5))
    changes = [tm.t(b) + 0.05 for b in range(1, 11)] + [tm.t(7, 2) + 0.05, LOOP_START + 0.10]
    return sorted(ev), sorted(changes), tm


# ------------------------------------------------------------------------------------------------ the score (museum)
# the loop's harmony: one chord and one left-hand pattern per bar (60 bars)
LOOP_CHART = (
    # A - Arrival (0-11): D major, as the film left it
    [('Dmaj9', 'open'), ('Dmaj9', 'hold'), ('Bm11', 'open'), ('Bm11', 'hold'), ('Gmaj9#11', 'open'), ('Gmaj9#11', 'hold'),
     ('Em9', 'open'), ('A9no3', 'open'), ('F#m7', 'open'), ('Bm9', 'open'), ('Gmaj7', 'open'), ('A11', 'open')]
    # B - Wandering (12-23): the left hand begins to flow; a half-cadence on A7
    + [('Em9', 'flow'), ('Em9', 'flow2'), ('F#m7', 'flow'), ('Gmaj9#11', 'flow'), ('D/A', 'flow'), ('A/C#', 'flow'),
       ('Bm9', 'flow'), ('Bm9', 'hold'), ('Gmaj9', 'flow'), ('Em7', 'flow'), ('A13sus4', 'flow'), ('A7', 'open')]
    # C - Quiet mystery (24-35): the expected D turns to B flat; borrowed chords, low and sparse; tension on A7(b9)
    + [('Bbmaj7#11', 'low'), ('Bbmaj7#11', 'hold'), ('Gm6/Bb', 'low'), ('D/A', 'low'), ('Cmaj9#11', 'low'),
       ('Cmaj9#11', 'hold'), ('Bbmaj7', 'low'), ('Gm9', 'low'), ('G#m7b5', 'flow'), ('A7sus4', 'flow'),
       ('A7b9', 'flow'), ('A7', 'open')]
    # D - Resolution (36-47): D at last, the theme in full; a deceptive cadence to B minor
    + [('Dmaj9', 'flow'), ('Dmaj9', 'flow2'), ('A/C#', 'flow'), ('Bm7', 'flow'), ('Gmaj7', 'flow'), ('D/F#', 'flow'),
       ('Em9', 'flow'), ('A9no3', 'flow'), ('Bm9', 'flow'), ('Bm9', 'hold'), ('Gmaj9', 'open'), ('A11', 'open')]
    # E - Dissolution (48-59): fragments, more space, home to D; the last two bars are the air alone
    + [('Gmaj9#11', 'open'), ('Gmaj9#11', 'hold'), ('Em9', 'open'), ('Em9', 'hold'), ('Bm11', 'open'), ('Bm11', 'hold'),
       ('Gmaj7', 'open'), ('A9no3', 'open'), ('Dmaj9', 'open'), ('Dmaj9', 'hold'), ('Dmaj9', 'none'), ('Dmaj9', 'none')]
)
assert len(LOOP_CHART) == LOOP_BARS
LH_VEL = [.13, .15, .17, .18] + [.19] * 8 + [.21] * 12 + [.17] * 8 + [.22, .25, .29, .26] + [.24] * 10 + [.21, .2] + [.2, .19, .18, .17, .17, .16, .16, .15, .15, .14, .1, .1]

LOOP_MELODY = [
    # A
    (0, 1, 'A4', 1, .17), (0, 2, 'D5', 1, .19),
    (1, 0, 'E5', 2, .22), (1, 2, 'F#5', 2.5, .23),
    (2, 1.5, 'E5', .5, .19), (2, 2, 'D5', 1, .21),
    (3, 0, 'F#4', 3, .19),
    (4, 1, 'B4', 1, .22), (4, 2, 'C#5', 1.5, .24),
    (5, 0.5, 'D5', .5, .22), (5, 1, 'A5', 2, .27), (5, 1.01, 'E5', 2, .16),
    (6, 0, 'G5', 1, .24), (6, 1, 'F#5', 2, .22),
    (7, 0, 'E5', 1.5, .20), (7, 1.5, 'D5', .5, .19), (7, 2, 'C#5', 1, .20),
    (8, 0.5, 'A4', .5, .20), (8, 1, 'C#5', 1, .22), (8, 2, 'E5', 1, .24),
    (9, 0, 'D5', 2, .23), (9, 2, 'C#5', 1, .20),
    (10, 0, 'B4', 2, .21), (10, 2, 'F#5', 1, .25), (10, 2.01, 'D5', 1, .15),
    (11, 0, 'E5', 3, .22),
    # B
    (12, 0, 'B4', 1, .23), (12, 1, 'E5', 1, .25), (12, 2, 'F#5', 1, .26),
    (13, 0, 'G5', 2, .28), (13, 0.01, 'B4', 1, .17), (13, 2, 'F#5', 1, .23),
    (14, 0, 'E5', 1, .24), (14, 1, 'C#5', 1, .22), (14, 2, 'A4', 1, .20),
    (15, 0, 'B4', 1, .21), (15, 1, 'C#5', 2, .24),
    (16, 0, 'D5', 1.5, .25), (16, 1.5, 'E5', .5, .22), (16, 2, 'F#5', 1, .27),
    (17, 0, 'E5', 1, .25), (17, 1, 'A5', 2, .30),
    (18, 0, 'F#5', 1.5, .26), (18, 1.5, 'E5', .5, .22), (18, 2, 'D5', 1, .23),
    (19, 0, 'C#5', 3, .22),
    (20, 1, 'D5', 1, .22), (20, 2, 'A5', 1, .25),
    (21, 0, 'G5', 1.5, .24), (21, 1.5, 'F#5', .5, .20), (21, 2, 'E5', 1, .21),
    (22, 0, 'D5', 1, .22), (22, 1, 'E5', 1, .24), (22, 2, 'F#5', 1, .26),
    (23, 0, 'G5', 2, .27),
    # C
    (24, 0, 'F5', 2, .20), (24, 2, 'E5', 1, .18),
    (25, 1, 'D5', 2, .17),
    (26, 1, 'A#4', 1, .17), (26, 2, 'D5', 1, .18),
    (27, 0, 'F#5', 2, .22), (27, 2, 'A4', 1, .17),
    (28, 1, 'G4', 1, .17), (28, 2, 'B4', 1, .19),
    (29, 0, 'F#5', 2, .22), (29, 2, 'E5', 1, .18),
    (30, 0, 'D5', 1.5, .19), (30, 1.5, 'C5', .5, .16), (30, 2, 'A4', 1, .17),
    (31, 0, 'A#4', 2, .18), (31, 2, 'A4', 1, .17),
    (32, 0, 'B4', 1, .20), (32, 1, 'D5', 1, .22), (32, 2, 'F#5', 1, .25),
    (33, 0, 'G5', 1.5, .28), (33, 1.5, 'A5', .5, .27), (33, 2, 'B5', 1, .30),
    (34, 0, 'A#5', 2, .33), (34, 0.01, 'C#5', 2, .2), (34, 2, 'A5', 1, .28),
    (35, 0, 'G5', 1, .26), (35, 1, 'E5', 1, .24), (35, 2, 'C#5', 1, .22),
    # D
    (36, 0, 'D5', 1, .32), (36, 0.01, 'A4', 1, .2), (36, 1, 'E5', 1, .30), (36, 2, 'F#5', 1, .33),
    (37, 0, 'A5', 2, .36), (37, 0.01, 'D5', 2, .22), (37, 2, 'F#5', 1, .30),
    (38, 0, 'E5', 1, .30), (38, 1, 'A5', 1, .33), (38, 2, 'E5', 1, .28),
    (39, 0, 'D5', 2, .30), (39, 2, 'F#5', 1, .30),
    (40, 0, 'B5', 2, .38), (40, 0.01, 'D5', 2, .24), (40, 2, 'A5', 1, .32),
    (41, 0, 'F#5', 1.5, .32), (41, 1.5, 'E5', .5, .27), (41, 2, 'D5', 1, .28),
    (42, 0, 'G5', 1, .30), (42, 1, 'F#5', 1, .28), (42, 2, 'B4', 1, .25),
    (43, 0, 'E5', 1.5, .27), (43, 1.5, 'D5', .5, .24), (43, 2, 'C#5', 1, .25),
    (44, 0, 'D5', 2, .28), (44, 2, 'C#5', 1, .24),
    (45, 0, 'B4', 3, .22),
    (46, 0.5, 'A4', .5, .20), (46, 1, 'B4', 1, .22), (46, 2, 'F#5', 1, .26),
    (47, 0, 'E5', 3, .25),
    # E
    (48, 1, 'C#5', 2, .22),
    (49, 1, 'B4', 1, .20), (49, 2, 'A4', 1, .19),
    (50, 0, 'F#5', 2, .22), (50, 2, 'E5', 1, .19),
    (51, 1, 'B4', 2, .18),
    (52, 1, 'A4', 1, .18), (52, 2, 'D5', 1, .20),
    (53, 0, 'E5', 3, .20),
    (54, 0.5, 'D5', .5, .18), (54, 1, 'B4', 2, .18),
    (55, 1, 'A4', 1, .17), (55, 2, 'D5', 1, .18),
    (56, 0, 'E5', 2, .19), (56, 2, 'D5', 1, .17),
    (57, 1, 'F#4', 2, .14),
    (58, 0, 'D2', 3, .11), (58, 0.02, 'A2', 3, .09),
]
LOOP_HIGH = [  # echoes, one or two octaves up, softer and further away
    (3, 0.5, 'D6', 1, .13), (3, 1.5, 'C#6', 1.5, .12), (5, 2, 'E6', 1, .12), (7, 1, 'A6', 2, .12),
    (9, 1.5, 'F#6', 1.5, .12), (11, 1.5, 'B6', 1.5, .11), (13, 1, 'B6', 2, .11), (15, 2, 'F#6', 1, .13),
    (17, 2, 'E6', 1, .12), (19, 1, 'E6', 1, .13), (19, 2, 'F#6', 1, .12), (21, 1.5, 'B6', 1.5, .11),
    (24, 1, 'A6', 2, .12), (25, 2, 'D6', 1, .11), (27, 1, 'F#6', 2, .12), (28, 2, 'E6', 1, .11),
    (29, 1, 'F#6', 2, .12), (31, 1, 'D6', 1, .11), (35, 1.5, 'E6', 1.5, .12), (37, 1, 'A6', 2, .14),
    (38, 2, 'C#7', 1, .10), (40, 1, 'B6', 2, .14), (42, 2, 'F#6', 1, .12), (45, 1, 'F#6', 1, .12),
    (45, 2, 'D6', 1, .11), (47, 1.5, 'E6', 1.5, .12), (49, 1, 'F#6', 2, .11), (51, 0, 'B6', 1, .10),
    (51, 1, 'E6', 2, .11), (53, 1, 'A6', 2, .10), (55, 2, 'E6', 1, .10), (56, 1, 'A6', 2, .09), (58, 0.5, 'F#6', 2, .08),
]
FILM_LUFS = -17.0                  # the film score's integrated loudness
AIR_REL = -11.0                    # the air's loudness relative to the main piano's (LU)
HIGH_REL = -10.0                   # the high echoes' (sparse: gated integrated loudness)
LOOP_END_DAMP = (59, 1.5)           # the pedal is lifted: the piano is silent across the seam (only the air carries)


def loop_tempo(rng):
    """about 60 BPM with breathing: phrases of four bars push a little in the middle and broaden at their end,
    sections broaden more; normalised to exactly 180 s"""
    f = []
    for b in range(LOOP_BARS):
        k = [1.0, 0.985, 0.99, 1.035][b % 4]
        if b in (11, 23, 35, 47, 57):
            k *= 1.06
        if b in (34, 40):
            k *= 1.03
        if b == 0:
            k *= 0.985          # the first bar flows on from the score's last (beats of 0.93-0.97 s)
        for j in range(3):
            kk = k * (1 + rng.normal(0, 0.008))
            if j == 2 and b in (11, 23, 35, 47):
                kk *= 1.08
            f.append(kk)
    f = np.array(f)
    return Tempo(f * LOOP_SEC / f.sum())


def lh_pattern(bar, ch, pat, v, rng):
    """the left hand of one bar: [(bar, beat, midi, dur_beats, vel)]"""
    b, inner = CH[ch]
    B = midi(b)
    I = [midi(x) for x in inner]
    out = []
    if pat == 'none':
        return out
    if pat == 'open':
        out += [(bar, -0.01, B, 3, v), (bar, 1, I[0], 2, v * .72), (bar, 1.02, I[1], 2, v * .68)]
    elif pat == 'hold':
        out += [(bar, 1.5, I[min(2, len(I) - 1)], 1.5, v * .62)]
    elif pat == 'low':
        out += [(bar, -0.01, B, 3, v), (bar, 0.0, B + 12, 3, v * .62), (bar, 2, I[1], 1, v * .6), (bar, 2.02, I[-1], 1, v * .56)]
    elif pat in ('flow', 'flow2'):
        seq = I[:4] if len(I) >= 4 else I + [I[1] + 12]
        if pat == 'flow2':
            seq = list(reversed(seq))
        out += [(bar, -0.01, B, 3, v * (1.0 if pat == 'flow' else 0.85))]
        for j, p in enumerate(seq):
            out.append((bar, 1 + 0.5 * j, p, 0.5, v * (0.74 + 0.05 * j if pat == 'flow' else 0.8 - 0.04 * j)))
    return out


def loop_events(rng):
    tm = loop_tempo(rng)
    main, high = [], []
    lh = []
    for bar, (ch, pat) in enumerate(LOOP_CHART):
        lh += lh_pattern(bar, ch, pat, LH_VEL[bar], rng)
    end_damp = tm.t(*LOOP_END_DAMP)

    def ev(bar, beat, p, dur, vel, sd, lag):
        t = tm.t(bar, max(beat, 0.0)) + lag + float(np.clip(rng.normal(0, sd), -2.5 * sd, 2.5 * sd))
        if beat < 0:
            t += beat * tm.beat_len(bar, 0)          # a bass note a hair before the beat
        if bar == 0:
            t = max(t, 0.01)                          # nothing in the first bar may wrap to the loop's end
        toff = min(tm.t(bar, beat + dur) - 0.02, end_damp)
        return (t, p, float(np.clip(vel + rng.normal(0, 0.01), 0.05, 0.9)), toff)

    for bar, beat, p, dur, vel in lh:
        main.append(ev(bar, beat, p, dur, vel, 0.006, 0.0))
    for bar, beat, nt, dur, vel in LOOP_MELODY:
        main.append(ev(bar, beat, midi(nt), dur, vel, 0.008, 0.008))
    for bar, beat, nt, dur, vel in LOOP_HIGH:
        high.append(ev(bar, beat, midi(nt), dur, vel, 0.01, 0.012))
    # pedal: a change at each new chord (and at each bar of a flowing left hand); lifted at the end
    changes = []
    for bar in range(LOOP_BARS):
        ch, pat = LOOP_CHART[bar]
        if bar == 0 or ch != LOOP_CHART[bar - 1][0] or pat in ('flow', 'flow2'):
            changes.append(tm.t(bar) + 0.06)
    ups = [(end_damp, LOOP_SEC + 1.0)]
    return sorted(main), sorted(high), sorted(changes), ups, tm


# ------------------------------------------------------------------------------------------------ the air
def periodic_noise(n, cutoff_hz, rng):
    """smooth random curve, exactly periodic over n samples, unit std"""
    X = np.fft.rfft(rng.standard_normal(n))
    F = np.fft.rfftfreq(n, 1 / SR)
    y = np.fft.irfft(X * np.exp(-(F / cutoff_hz) ** 2), n)
    return y / (y.std() + 1e-12)


def air_layer(piano, regions, n, circular, rng, level=None):
    """regions: [(t0, t1, chord)] (t1 may exceed the loop when circular). Returns (cloud, pad, air) stereo arrays.
    cloud: the chord tones played very softly on the piano, each re-touched on its own irregular clock, heard only
    through a long space that rises slowly (no attacks) - the piano's own resonance hovering in the room.
    pad: the same pitches as soft sines (fundamental + two partials, a slow beat between the channels).
    air: a faint high noise band, slowly moving."""
    cloud_dry = np.zeros((n, 2), np.float32)
    t = np.arange(n) / SR
    pad = np.zeros((n, 2))
    for k, (t0, t1, ch) in enumerate(regions):
        ps = air_voicing(ch)
        for i, p in enumerate(ps):
            # each chord tone is touched again on its own irregular clock, so the resonance never pulses with the bar
            ts, first = t0 + 0.22 * i + rng.uniform(0, 0.25), True
            times = []
            while ts < t1 - 0.6:
                times.append((ts, 0.19 if first else rng.uniform(0.12, 0.16)))
                ts += rng.uniform(2.3, 4.3)
                first = False
            if len(times) == 1 and t1 - t0 > 2.0:     # a one-bar chord: one more, softer touch inside the bar
                times.append((rng.uniform(t0 + 1.1, t1 - 0.5), rng.uniform(0.11, 0.14)))
            for ts, v in times:
                y = piano.note(p, v * (0.9 if p > 64 else 1.0), (t1 + 0.4) - ts)
                place(cloud_dry, y, ts, wrap=circular)
        # pad: raised-cosine in/out, overlapping the neighbours
        a, r = 1.6, 2.2
        s0, s1 = t0 - 0.4, t1 + r - 0.4
        m = int((s1 - s0) * SR)
        tt = np.arange(m) / SR
        env = np.minimum(1, np.minimum(tt / a, (s1 - s0 - tt) / r).clip(0, None))
        env = np.sin(np.pi / 2 * env) ** 2
        seg = np.zeros((m, 2))
        for p in ps:
            f = hz(p)
            ph = rng.uniform(0, 2 * np.pi, 3)
            amp = 1.0 / len(ps) * (0.8 if p > 64 else 1.0)
            for c, det in ((0, -1.2), (1, 1.2)):
                fd = f * 2 ** (det / 1200)
                w = 2 * np.pi * fd * (tt + s0)
                seg[:, c] += amp * (np.sin(w + ph[0]) + 0.22 * np.sin(2 * w + ph[1]) + 0.06 * np.sin(3 * w + ph[2]))
        seg *= env[:, None]
        place(pad, seg, s0, wrap=circular)
    ir = hall_ir(7, length=9.0, predelay=0.04, swell=1.4, early=False,
                 rts={63: 6.5, 125: 6.5, 250: 6.0, 500: 5.5, 1000: 5.0, 2000: 4.2, 4000: 3.2, 8000: 2.2, 16000: 1.2})
    cloud = conv(cloud_dry.astype(float), ir, circular)
    cloud = eq_fft(cloud, lambda f: (f / 90) ** 2 / (1 + (f / 90) ** 2) / np.sqrt(1 + (f / 4500) ** 4))
    # a slow leveller: the resonance blooms at each chord change and fades before the next; most of that swell is
    # evened out so the air is a steady presence that changes colour, not a pulse at the bar
    e2 = (cloud ** 2).mean(1)
    sm = lambda z, sec: eq_fft(z, lambda f: np.exp(-(f * sec) ** 2))
    env = np.sqrt(np.maximum(sm(e2, 1.2), 1e-14))
    gain = (np.median(env) / env) ** 0.75
    gain = sm(np.clip(gain, 0.4, 3.0), 0.6)
    cloud *= gain[:, None]
    pad = eq_fft(pad, lambda f: (f / 70) ** 2 / (1 + (f / 70) ** 2) / np.sqrt(1 + (f / 1800) ** 2))
    nz = np.stack([periodic_noise(n, 9000, rng), periodic_noise(n, 9000, rng)], -1)
    mv = 1 + 0.35 * periodic_noise(n, 0.08, rng)
    nz = eq_fft(nz, lambda f: np.exp(-0.5 * (np.log2(np.maximum(f, 1) / 4200) / 0.9) ** 2))
    air = nz / (nz.std() + 1e-12) * mv[:, None]
    return cloud, pad, air


def mix_air(cloud, pad, air):
    return width(cloud * 1.0 + pad * 0.063 + air * 0.0036, 1.15)


# ------------------------------------------------------------------------------------------------ render
def render():
    os.makedirs(OUT, exist_ok=True)
    piano = Piano()
    rng = np.random.default_rng(20261231)
    ir_main = hall_ir(1)
    ir_far = hall_ir(2, predelay=0.032)

    # --- the loop (circular)
    main_ev, high_ev, changes, ups, tm = loop_events(rng)
    main_dry = render_notes(piano, [e for e in main_ev], LOOP_N, changes, ups, wrap=True)
    high_dry = render_notes(piano, high_ev, LOOP_N, changes, ups, wrap=True)
    main = space(main_dry, ir_main, -6.5, True, w=0.9, shelf_db=-1.5)
    high = space(high_dry, ir_far, -1.0, True, w=1.15, shelf_db=-3.0)
    regions = []
    for bar, (ch, _) in enumerate(LOOP_CHART):
        if regions and regions[-1][2] == ch:
            regions[-1][1] = tm.t(bar + 1)
        else:
            regions.append([tm.t(bar), tm.t(bar + 1), ch])
    if regions[0][2] == regions[-1][2]:          # the D around the seam is one region
        regions[-1][1] = regions[0][1] + LOOP_SEC
        regions = regions[1:]
    cloud, pad, air = air_layer(piano, [tuple(r) for r in regions], LOOP_N, True, rng)
    airmix = mix_air(cloud, pad, air)
    import pyloudnorm as pyln
    meter = pyln.Meter(SR)
    l_main = meter.integrated_loudness(main)
    a_trim = 10 ** ((l_main + AIR_REL - meter.integrated_loudness(airmix)) / 20)
    h_trim = 10 ** ((l_main + HIGH_REL - meter.integrated_loudness(high)) / 20)
    airmix *= a_trim
    high *= h_trim

    # --- the film score (linear)
    fev, fchanges, ftm = film_events(rng)
    fn = int(FILM_LEN * SR)
    fdry = render_notes(piano, fev, fn, fchanges)
    fpiano = space(fdry, ir_main, -6.5, False, w=0.9, shelf_db=-1.5)
    fregions = []
    for i, (bar, beat, ch) in enumerate(FILM_CHORDS):
        t0 = ftm.t(bar, beat)
        t1 = ftm.t(*FILM_CHORDS[i + 1][:2]) if i + 1 < len(FILM_CHORDS) else LOOP_START + 1.5
        fregions.append((t0, t1, ch))
    fc, fp, fa = air_layer(piano, fregions, fn, False, rng)
    fair = mix_air(fc, fp, fa) * a_trim
    # the air's dynamics through the film: soft at first, growing with the line, blooming after the release
    tt = np.arange(fn) / SR
    g = np.interp(tt, [0, 2.0, 9.6, 14.4, 18.4, T_RELEASE, 21.2, 23.5, 25.0, 40],
                  [0, 0.5, 0.58, 0.72, 0.9, 0.95, 1.3, 1.1, 1.0, 1.0])
    fair *= g[:, None]
    # hand-off: equal-power cross-fade from the score's air into the loop's own air (its last 3 s, which continue
    # sample-continuously into the stem's first sample at LOOP_START)
    X0 = LOOP_START - 3.0
    i0, i1 = int(round(X0 * SR)), LOOP_START_N
    w = np.clip((tt - X0) / (LOOP_START - X0), 0, 1)
    fade_out = np.cos(np.pi / 2 * w)
    fade_out[i1:] = 0.0
    fair *= fade_out[:, None]
    xseg = np.zeros_like(fair)
    seg = airmix[LOOP_N - (i1 - i0):]                          # the loop's air just before its own seam
    xseg[i0:i1] = seg * np.sin(np.pi / 2 * w[i0:i1])[:, None]
    own = fpiano + fair
    tail = np.ones(fn)
    tail[-int(1.0 * SR):] = np.linspace(1, 0, int(1.0 * SR)) ** 2   # the reverb's last whisper, faded

    # --- loudness: one gain G for the loop, so that its full mix (pavilion: main + high + air at 1) is -18 LUFS.
    # The film's own music (piano and its air) gets its own gain Gf, so that the film is FILM_LUFS integrated; the
    # loop's air that it cross-fades into stays at G, so the join is exact. Gf also brings the score's last bars to
    # the loop's first (checked in verify: short-term loudness either side of the hand-off)
    full = main + high + airmix
    G = 10 ** ((-18.0 - meter.integrated_loudness(full)) / 20)
    stems = {'piano_main': main * G, 'piano_high': high * G, 'piano_air': airmix * G}
    Gf = G
    for _ in range(4):
        film = (own * Gf + xseg * G) * tail[:, None]
        Gf *= 10 ** ((FILM_LUFS - meter.integrated_loudness(film)) / 20)
    film = (own * Gf + xseg * G) * tail[:, None]
    G_db, G_film_db = 20 * np.log10(G), 20 * np.log10(Gf)
    print(f'gain: loop {G_db:.2f} dB, film {G_film_db:.2f} dB')
    # peaks: true-peak limiting only above -1.8 dBTP (codecs add a few tenths of a dB)
    film = tp_limit(film, -1.8)
    full = sum(stems.values())
    if true_peak_db(full) > -1.8:
        gl = limiter_gain(full, -1.8, circular=True)
        stems = {k: v * gl[:, None] for k, v in stems.items()}
        print(f'loop limiter: max {20 * np.log10(gl.min()):.2f} dB, below -0.5 dB for {(gl < 10 ** (-0.5 / 20)).sum() / SR:.2f} s')
    for k, v in stems.items():
        sf.write(os.path.join(OUT, k + '.wav'), v, SR, subtype='PCM_24')
    sf.write(os.path.join(OUT, 'piano_film.wav'), film, SR, subtype='PCM_24')
    # parts, for checks and previews
    np.save(os.path.join(OUT, 'film_xfade_part.npy'), (xseg * G).astype(np.float32))
    meta = {'gain_db': G_db, 'film_gain_db': G_film_db, 'loop_tempo_edges': tm.edges.tolist(), 'film_tempo_edges': ftm.edges.tolist(),
            'n_main_notes': len(main_ev), 'n_high_notes': len(high_ev), 'n_film_notes': len(fev)}
    json.dump(meta, open(os.path.join(OUT, 'render_meta.json'), 'w'), indent=1)
    print('rendered', meta['n_main_notes'], meta['n_high_notes'], meta['n_film_notes'], 'notes')


def true_peak_db(x):
    return float(20 * np.log10(np.abs(ss.resample_poly(x, 4, 1, axis=0)).max() + 1e-20))


def limiter_gain(x, ceil_db, look=0.005, rel=0.35, circular=False):
    """look-ahead true-peak limiter gain (4x oversampled detection), smooth; circular: periodic"""
    import scipy.ndimage as nd
    up = np.abs(ss.resample_poly(x, 4, 1, axis=0)).max(1)
    up = up[:len(x) * 4].reshape(-1, 4).max(1)
    need = np.minimum(1, 10 ** (ceil_db / 20) / (up + 1e-12))
    k = int(look * SR)
    mode = 'wrap' if circular else 'nearest'
    g = nd.minimum_filter1d(need, 2 * k + 1, mode=mode)
    a = np.exp(-1 / (rel * SR))
    out = np.empty_like(g)
    s = 1.0
    for _ in range(2 if circular else 1):
        for i in range(len(g)):
            s = g[i] if g[i] < s else a * s + (1 - a) * g[i]
            out[i] = s
    return nd.uniform_filter1d(out, k, mode=mode)


def tp_limit(x, ceil_db):
    if true_peak_db(x) <= ceil_db:
        return x
    g = limiter_gain(x, ceil_db)
    print(f'film limiter: max {20 * np.log10(g.min()):.2f} dB at {np.argmin(g) / SR:.2f} s, below -0.5 dB for '
          f'{(g < 10 ** (-0.5 / 20)).sum() / SR:.2f} s')
    return x * g[:, None]


# ------------------------------------------------------------------------------------------------ encode
def _crc16_arc(data):
    c = 0
    for b in data:
        c ^= b
        for _ in range(8):
            c = (c >> 1) ^ 0xA001 if c & 1 else c >> 1
    return c


def encode_mp3(x, out, loop, mode='cbr160', pre=2304, post=2304):
    """MP3 (CBR or VBR). For a loop, the encoder is given the loop with its own context on both sides and the LAME tag's
    encoder-delay/padding fields are raised by the same amounts (CRC updated), so that a gapless decoder trims the
    file back to exactly one loop whose edge frames were coded inside continuous music (no tick at the seam)."""
    ext = np.concatenate([x[-pre:], x, x[:post]], axis=0) if loop else x
    fd, tmp = tempfile.mkstemp(suffix='.wav')
    os.close(fd)
    sf.write(tmp, ext, SR, subtype='PCM_24')
    rate = ['-b:a', mode[3:] + 'k'] if mode.startswith('cbr') else ['-q:a', mode[3:]]
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', tmp, '-c:a', 'libmp3lame'] + rate + [out], check=True)
    os.remove(tmp)
    if not loop:
        return
    d = bytearray(open(out, 'rb').read())
    i = d.find(b'Info') if mode.startswith('cbr') else d.find(b'Xing')
    fs = d.rfind(b'\xff\xfb', 0, i)
    t = fs + 156
    assert d[t:t + 4] in (b'Lavc', b'LAME') and _crc16_arc(d[fs:fs + 190]) == int.from_bytes(d[t + 34:t + 36], 'big'), 'unexpected LAME tag'
    v = int.from_bytes(d[t + 21:t + 24], 'big')
    delay, pad = (v >> 12) + pre, (v & 4095) + post
    assert delay < 4096 and pad < 4096
    d[t + 21:t + 24] = ((delay << 12) | pad).to_bytes(3, 'big')
    d[t + 34:t + 36] = _crc16_arc(d[fs:fs + 190]).to_bytes(2, 'big')
    open(out, 'wb').write(bytes(d))


def encode_ogg(x, out, loop, q=4):
    """Vorbis (VBR quality q). Ogg granule positions make the decoded length sample-exact; the loop's edges are checked
    after decoding by verify()"""
    fd, tmp = tempfile.mkstemp(suffix='.wav')
    os.close(fd)
    sf.write(tmp, x, SR, subtype='PCM_24')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', tmp, '-c:a', 'libvorbis', '-q:a', str(q), out], check=True)
    os.remove(tmp)


STEMS = ['piano_main', 'piano_high', 'piano_air']


# (Vorbis quality, MP3 mode): the piano itself at full quality; the sparse echoes and the band-limited air need fewer
# bits for the same transparency (VBR quality targets), which keeps the set small
ENC = {'piano_film': (4, 'cbr160'), 'piano_main': (4, 'vbr4'), 'piano_high': (1, 'vbr6'), 'piano_air': (1, 'cbr64')}


def encode():
    for nm in ['piano_film'] + STEMS:
        x, sr = sf.read(os.path.join(OUT, nm + '.wav'))
        assert sr == SR
        loop = nm != 'piano_film'
        q, mode = ENC[nm]
        encode_ogg(x, os.path.join(SITE, nm + '.ogg'), loop, q=q)
        encode_mp3(x, os.path.join(SITE, nm + '.mp3'), loop, mode=mode)
        print('encoded', nm, os.path.getsize(os.path.join(SITE, nm + '.ogg')), os.path.getsize(os.path.join(SITE, nm + '.mp3')))
    write_json()


MIX = {   # recommended stem gains per place (linear); garden_air is the existing 72 s garden loop
    'pavilion': {'piano_main': 1.0, 'piano_high': 1.0, 'piano_air': 1.0, 'garden_air': 0.0},
    'architecture': {'piano_main': 1.0, 'piano_high': 0.35, 'piano_air': 0.9, 'garden_air': 0.0},
    'art': {'piano_main': 0.8, 'piano_high': 0.6, 'piano_air': 0.9, 'garden_air': 0.22},
    'vision': {'piano_main': 0.55, 'piano_high': 1.0, 'piano_air': 1.0, 'garden_air': 0.0},
    'installation': {'piano_main': 0.0, 'piano_high': 0.85, 'piano_air': 1.1, 'garden_air': 0.0},
    'garden': {'piano_main': 0.45, 'piano_high': 0.5, 'piano_air': 0.6, 'garden_air': 1.0},
}


def write_json():
    meta = json.load(open(os.path.join(OUT, 'render_meta.json')))
    files = {}
    for nm in ['piano_film'] + STEMS:
        x, _ = sf.read(os.path.join(OUT, nm + '.wav'))
        files[nm] = {'ogg': nm + '.ogg', 'mp3': nm + '.mp3', 'samples': len(x), 'seconds': round(len(x) / SR, 6),
                     'bytes': {e: os.path.getsize(os.path.join(SITE, f'{nm}.{e}')) for e in ('ogg', 'mp3')}}
    J = {
        '_note': 'PARALLAX - "The Line": one piano-led composition for the opening film, the drawing and the museum '
                 '(generator: tools/music/piano_score.py). piano_film replaces the film\'s soundtrack and is played '
                 'from the film\'s t = 0 on the same clock; the museum\'s loop stems start at loop_start on that clock '
                 'and loop seamlessly (all three phase-aligned, the same length).',
        'sample_rate': SR,
        'files': files,
        'film': {
            'mute_video_audio': True,
            'why': 'The film\'s own track is sound design, not music: low chromatic drones (semitone clusters G/G#, '
                   'F#/G, C#/D, E/F), rising whooshes and impacts at the cuts, many clicks; no piano, no stable key or '
                   'pulse, integrated -27.9 LUFS. A piano score cannot continue it or sit under it without clashing, '
                   'so it replaces it; its rhythm is kept: the film is cut on a 2.4 s grid (4.8, 7.2, 9.6, 12.0, '
                   '14.4, 16.8 s) which is the score\'s bar, the flash montage (10.7-11.7 s) has its own glints, and '
                   'the release falls inside the picture\'s fade to black.',
            'start': 'start piano_film at the instant the video starts (video.currentTime = 0), video muted; keep them '
                     'locked (drift > 40 ms: follow the audio clock)',
            'handover': FILM_HANDOVER, 'fade_end': FILM_FADE_END,
            'T_release': T_RELEASE, 'T_release_sample': int(round(T_RELEASE * SR)),
            'tempo': 'bars of 3/4; 0.8 s beats to 16.8 s, broadening to the release (0.82, 0.86, 0.92), then '
                     'easing from 0.82 to 0.97 s per beat; the loop continues at about 1.0 s per beat',
            'bar_times': [round(t, 4) for t in meta['film_tempo_edges'][::3][:12]],
        },
        'loop': {
            'stems': STEMS, 'seconds': LOOP_SEC, 'samples': LOOP_N, 'bars': LOOP_BARS,
            'loop_start': LOOP_START, 'loop_start_sample': LOOP_START_N,
            'start_rule': 'start all three stems together (sample 0) at piano_film time loop_start '
                          f'(= sample {LOOP_START_N}), loop=true, with their gains ALREADY at the place\'s mix '
                          '(pavilion: 1, 1, 1): no fade-in. The score\'s own air cross-fades into piano_air between '
                          f'{LOOP_START - 3.0} s and {LOOP_START} s and is exactly zero from loop_start, so the join is '
                          'sample-continuous; piano_film plays on to its end (its last chord ringing into the loop\'s '
                          'first bar, re-pedalled there). Do not restart anything on arrival or between galleries.',
            'skip_rule': 'if the film is skipped: fade piano_film out (about 1 s) and start the stems from sample 0 '
                         'with a 2-3 s fade-in',
            'garden_air': 'existing garden_air.ogg/.mp3 (72 s loop, wind, leaves, water: no pitch), unchanged; start '
                          'it with the stems; 180 s is 2.5 of its loops, and it has no harmony, so alignment does '
                          'not matter',
            'mix_by_place': MIX,
            'mix_change': 'cross-fade the gains slowly (setTargetAtTime, time constant about 1.8 s, as Audio.room() '
                          'does now); leaving the installation (about -28 LUFS) for a loud place, 2.5 s is gentler',
            'at_44100_hz': f'if the AudioContext runs at 44.1 kHz the buffers are resampled on decode: the loop is then '
                           f'{int(LOOP_SEC * 44100)} frames and loop_start {int(LOOP_START * 44100)} frames (schedule '
                           f'in seconds and it is exact either way)',
            'form': 'D major, 60 bars: A Arrival (0-36 s), B Wandering (36-72 s), C Quiet mystery with a borrowed '
                    'Bb and C and a half-cadence of tension on A7(b9) (72-108 s), D Resolution: the theme in full '
                    '(108-144 s), E Dissolution and return to D (144-180 s); the last bars thin to a low D, one '
                    'high glint and the air (a breath before the seam)',
        },
        'loudness': {},
        'encoding': {k: {'ogg_vorbis_quality': v[0], 'mp3': v[1]} for k, v in ENC.items()},
        'encoding_note': 'MP3 loops carry a LAME tag whose encoder delay/padding trims them to exactly one loop (the '
                         'encoder saw the loop\'s own context at both edges); Ogg granule positions are sample-exact. '
                         'Every browser decodes MP3: to avoid a double download where Ogg is unsupported, choose the '
                         'format first (canPlayType(\'audio/ogg; codecs="vorbis"\')) rather than catching a failed '
                         'decode.',
        'bytes_total': {'ogg': sum(f['bytes']['ogg'] for f in files.values()),
                        'mp3': sum(f['bytes']['mp3'] for f in files.values())},
        'licence': {
            'composition_and_synthesis': 'original, made for this site (tools/music/piano_score.py); reverbs, pad and '
                                         'air are synthesised',
            'piano_samples': {
                'title': 'Salamander Grand Piano V3', 'author': 'Alexander Holm',
                'licence': 'CC BY 3.0', 'licence_url': 'https://creativecommons.org/licenses/by/3.0/',
                'source': 'https://archive.org/details/SalamanderGrandPianoV3',
                'obtained_from': 'npm @audio-samples/piano-velocity{1,2,3,4,5,6,7,8,9,11,13}@1.0.5 (packaging MIT, '
                                 'Jan Forst; sha512 verified)',
                'changes': 'trimmed, re-panned, pitch-shifted by up to a semitone, sequenced, mixed, reverberated, '
                           'normalised',
                'attribution_required': 'Piano: Salamander Grand Piano V3 by Alexander Holm, CC BY 3.0',
            },
            'garden_air': 'synthesised for this site earlier (tools/film/sound/score_v5/garden.py)',
        },
    }
    lp = os.path.join(OUT, 'loudness.json')
    if os.path.exists(lp):
        J['loudness'] = json.load(open(lp))
    json.dump(J, open(os.path.join(SITE, 'score.json'), 'w'), indent=1)
    print('wrote score.json')


# ------------------------------------------------------------------------------------------------ verify
def decode(path):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-f', 'f32le', '-acodec', 'pcm_f32le', '-ar', str(SR), '-ac', '2', '-'],
                       capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.float32).reshape(-1, 2).astype(float)


def ebur128(x):
    """ffmpeg's EBU R128 meter (integrated LUFS, true peak dBTP) on a float array"""
    fd, tmp = tempfile.mkstemp(suffix='.wav')
    os.close(fd)
    sf.write(tmp, x, SR, subtype='FLOAT')
    r = subprocess.run(['ffmpeg', '-nostats', '-i', tmp, '-af', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True)
    os.remove(tmp)
    txt = r.stderr[r.stderr.rfind('Summary:'):]
    import re
    i = float(re.search(r'I:\s+(-?[\d.]+) LUFS', txt).group(1))
    tp = float(re.search(r'Peak:\s+(-?[\d.inf]+) dBFS', txt).group(1))
    lra = float(re.search(r'LRA:\s+(-?[\d.]+) LU', txt).group(1))
    return i, tp, lra


def short_term(x, win=3.0, hop=0.1):
    b1 = [1.53512485958697, -2.69169618940638, 1.19839281085285]
    a1 = [1, -1.69065929318241, 0.73248077421585]
    y = ss.lfilter([1.0, -2.0, 1.0], [1, -1.99004745483398, 0.99007225036621], ss.lfilter(b1, a1, x, axis=0), axis=0)
    b, h = int(win * SR), int(hop * SR)
    c = np.concatenate([[0], np.cumsum((y ** 2).sum(1))])
    idx = np.arange(b, len(y) + 1, h)
    return idx / SR, -0.691 + 10 * np.log10((c[idx] - c[idx - b]) / b + 1e-20)


def seam_report(x, name):
    """the loop's seam as the player hears it: the last samples followed by the first"""
    d = np.abs(np.diff(x, axis=0)).max(1)
    jump = float(np.abs(x[0] - x[-1]).max())
    p999 = float(np.quantile(d, 0.999))
    w = int(0.02 * SR)
    rms = lambda y: 20 * np.log10(np.sqrt((y ** 2).mean()) + 1e-12)
    before, after = rms(x[-w:]), rms(x[:w])
    # high-frequency energy right at the seam vs around it (a click is broadband)
    joined = np.concatenate([x[-SR // 2:], x[:SR // 2]])
    hp = ss.sosfilt(ss.butter(4, 6000, 'hp', fs=SR, output='sos'), joined.mean(1))
    e = lambda a, b: 20 * np.log10(np.sqrt((hp[a:b] ** 2).mean()) + 1e-12)
    m = SR // 2
    click = e(m - 240, m + 240) - e(m - 12000, m - 2400)
    if max(before, after) < -80:
        return {'silent_at_seam': True, 'rms_20ms_before_db': round(before, 1), 'rms_20ms_after_db': round(after, 1),
                'jump_at_seam': round(jump, 7)}
    return {'jump_at_seam': round(jump, 6), 'p99.9_sample_step': round(p999, 6), 'rms_20ms_before_db': round(before, 2),
            'rms_20ms_after_db': round(after, 2), 'hf_at_seam_vs_before_db': round(click, 2)}


def verify(plots=True):
    """decode the delivered files and check them; writes loudness.json (folded into score.json) and plots"""
    rep = {}
    film = decode(os.path.join(SITE, 'piano_film.ogg'))
    film_mp3 = decode(os.path.join(SITE, 'piano_film.mp3'))
    stems = {k: decode(os.path.join(SITE, k + '.ogg')) for k in STEMS}
    stems_mp3 = {k: decode(os.path.join(SITE, k + '.mp3')) for k in STEMS}
    wav = {k: sf.read(os.path.join(OUT, k + '.wav'))[0] for k in ['piano_film'] + STEMS}
    garden = decode(os.path.join(SITE, 'garden_air.ogg'))
    # lengths
    rep['lengths'] = {k: {'wav': len(wav[k]), 'ogg': len(film if k == 'piano_film' else stems[k]),
                          'mp3': len(film_mp3 if k == 'piano_film' else stems_mp3[k])} for k in wav}
    # seams (decoded as the browser will: ogg, and mp3 with its LAME gapless tag honoured by ffmpeg)
    rep['seams'] = {}
    for k in STEMS:
        for fmt, src in (('wav', wav[k]), ('ogg', stems[k]), ('mp3', stems_mp3[k])):
            if len(src) == LOOP_N:
                rep['seams'][f'{k}.{fmt}'] = seam_report(src, k)
            else:
                rep['seams'][f'{k}.{fmt}'] = f'length {len(src)} != {LOOP_N}'
    full = sum(stems.values())
    rep['seams']['mix.ogg'] = seam_report(full, 'mix')
    # the hand-off: the score, and the stems from LOOP_START, as one timeline
    n = LOOP_START_N + 60 * SR
    tl = np.zeros((n, 2))
    tl[:len(film)] += film[:n]
    tl[LOOP_START_N:] += np.tile(full, (2, 1))[:n - LOOP_START_N]
    # the air alone across the join: the score's air part (WAV render) + piano_air from its first sample
    xpart = np.load(os.path.join(OUT, 'film_xfade_part.npy')).astype(float)
    air_tl = np.concatenate([xpart[LOOP_START_N - SR:LOOP_START_N], wav['piano_air'][:SR]])
    ad = np.abs(np.diff(air_tl, axis=0)).max(1)
    rep['handoff'] = {
        'loop_start_s': LOOP_START, 'loop_start_sample': LOOP_START_N,
        'air_step_at_join': round(float(ad[SR - 1]), 7), 'air_p99.9_step_around': round(float(np.quantile(ad, 0.999)), 7),
        'air_score_part_after_loop_start_max': float(np.abs(xpart[LOOP_START_N:]).max()),
    }
    ts, st = short_term(tl, 3.0, 0.1)
    tm_, mo = short_term(tl, 0.4, 0.05)
    sel = lambda a, b, t, v: v[(t >= a) & (t < b)]
    rep['handoff']['short_term_lufs'] = {f'{t:.1f}': round(float(v), 1) for t, v in zip(ts, st) if 24 <= t <= 36 and abs(t * 2 - round(t * 2)) < 1e-6}
    rep['handoff']['momentary_max_step_db_25_35s'] = round(float(np.abs(np.diff(sel(25, 35, tm_, mo))).max()), 2)
    # the release: the onset nearest T_RELEASE (spectral flux of the score)
    y = film.mean(1)
    f, t, Z = ss.stft(y, SR, nperseg=1024, noverlap=1024 - 240)
    M = np.log1p(1000 * np.abs(Z))
    flux = np.maximum(0, np.diff(M, axis=1)).sum(0)
    tt = t[1:]
    win = (tt > T_RELEASE - 0.6) & (tt < T_RELEASE + 0.6)
    k = np.argmax(flux[win])
    t_on = float(tt[win][k])
    # refine on the waveform: first sample after (t_on - 30 ms) where the low band rises above 20% of its local peak
    # refine to 1 ms: the hammer's broadband attack (above 2 kHz) first rising 12 dB over the preceding 100 ms
    hp = ss.sosfiltfilt(ss.butter(4, 2000, 'hp', fs=SR, output='sos'), y)
    ms = int(0.001 * SR)
    a = int((t_on - 0.06) * SR)
    e = np.array([np.mean(hp[i:i + ms] ** 2) for i in range(a, a + 120 * ms, ms)])
    ref = np.mean(hp[a - int(0.1 * SR):a] ** 2)
    k1 = int(np.argmax(e > ref * 10 ** 1.2))
    t_wave = (a + k1 * ms) / SR
    rep['release'] = {'T_release': T_RELEASE, 'spectral_flux_peak_s': round(t_on, 4), 'flux_ratio_to_median_in_film': round(float(flux[win][k] / np.median(flux)), 1),
                      'attack_onset_1ms_s': round(t_wave, 4), 'note': 'piano samples begin 2 ms before their trimmed onset'}
    # loudness
    L = {}
    L['piano_film'] = dict(zip(('integrated_lufs', 'true_peak_dbtp', 'lra_lu'), ebur128(film)))
    L['piano_film.mp3'] = dict(zip(('integrated_lufs', 'true_peak_dbtp', 'lra_lu'), ebur128(film_mp3)))
    for k in STEMS:
        L[k] = dict(zip(('integrated_lufs', 'true_peak_dbtp', 'lra_lu'), ebur128(stems[k])))
    g_rep = np.tile(garden, (int(np.ceil(LOOP_N / len(garden))), 1))[:LOOP_N]
    L['garden_air'] = dict(zip(('integrated_lufs', 'true_peak_dbtp', 'lra_lu'), ebur128(garden)))
    L['by_place'] = {}
    for place_, m in MIX.items():
        mixp = sum(stems[k] * m[k] for k in STEMS) + g_rep * m['garden_air']
        L['by_place'][place_] = dict(zip(('integrated_lufs', 'true_peak_dbtp', 'lra_lu'), ebur128(mixp)))
    mixp3 = sum(stems_mp3[k] for k in STEMS if len(stems_mp3[k]) == LOOP_N)
    L['pavilion_mix.mp3'] = dict(zip(('integrated_lufs', 'true_peak_dbtp', 'lra_lu'), ebur128(mixp3)))
    L['score_then_loop_first_60s'] = dict(zip(('integrated_lufs', 'true_peak_dbtp', 'lra_lu'), ebur128(tl)))
    L['meter'] = 'ffmpeg ebur128 (BS.1770-4), true peak 4x; decoded .ogg unless .mp3 is named'
    rep['loudness'] = L
    rep['codec_error_db'] = {}
    for k in ['piano_film'] + STEMS:
        dec = film if k == 'piano_film' else stems[k]
        nn = min(len(dec), len(wav[k]))
        e = dec[:nn] - wav[k][:nn]
        rep['codec_error_db'][k] = round(float(10 * np.log10((e ** 2).mean() / ((wav[k][:nn] ** 2).mean() + 1e-20))), 1)
    json.dump(L, open(os.path.join(OUT, 'loudness.json'), 'w'), indent=1)
    json.dump(rep, open(os.path.join(SCRATCH, 'verify_report.json'), 'w'), indent=1)
    print(json.dumps(rep, indent=1))
    if plots:
        verify_plots(film, full, tl, stems)
    return rep


def verify_plots(film, full, tl, stems):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    os.makedirs(os.path.join(SCRATCH, 'plots'), exist_ok=True)
    marks = [(2.4, ''), (4.8, ''), (7.2, ''), (9.6, ''), (12.0, ''), (14.4, ''), (16.8, ''), (FILM_HANDOVER, 'handover'),
             (T_RELEASE, 'RELEASE'), (FILM_FADE_END, 'black'), (LOOP_START, 'loop')]
    fig, ax = plt.subplots(4, 1, figsize=(18, 14))
    t = np.arange(len(tl)) / SR
    ax[0].plot(t, tl[:, 0], lw=0.25, color='k')
    ax[0].plot(np.arange(len(film)) / SR, film[:, 0], lw=0.25, color='tab:blue', alpha=0.6)
    ax[0].set_xlim(0, 60)
    ax[0].set_title('score (blue) and score + loop from 27.5 s (black)')
    f, tt, Z = ss.stft(tl[:int(45 * SR)].mean(1), SR, nperseg=8192, noverlap=8192 - 1200)
    ax[1].imshow(20 * np.log10(np.abs(Z) + 1e-9), origin='lower', aspect='auto', extent=[0, tt[-1], 0, SR / 2], vmin=-120, vmax=-30, cmap='magma')
    ax[1].set_ylim(20, 4200)
    ax[1].set_title('spectrogram 0-45 s (0-4.2 kHz)')
    ts, st = short_term(tl, 3.0, 0.1)
    tm_, mo = short_term(tl, 0.4, 0.05)
    ax[2].plot(tm_, mo, lw=0.8, label='momentary (0.4 s)')
    ax[2].plot(ts, st, lw=1.5, label='short-term (3 s)')
    ax[2].set_xlim(0, 60)
    ax[2].set_ylim(-45, -5)
    ax[2].grid(alpha=0.3)
    ax[2].legend()
    ax[2].set_title('loudness of the visit (LUFS)')
    for a in ax[:3]:
        for x, lab in marks:
            a.axvline(x, color='r', alpha=0.35, lw=0.8)
            if lab:
                a.text(x, a.get_ylim()[1], lab, fontsize=7, color='r', va='top')
    ts2, st2 = short_term(np.tile(full, (2, 1)), 3.0, 0.5)
    ax[3].plot(ts2 - LOOP_SEC, st2, lw=1)
    ax[3].set_xlim(0, LOOP_SEC)
    ax[3].set_ylim(-40, -8)
    ax[3].grid(alpha=0.3)
    for x, lab in [(0, 'A'), (36, 'B'), (72, 'C'), (108, 'D'), (144, 'E')]:
        ax[3].axvline(x, color='g', alpha=0.4)
        ax[3].text(x + 1, -10, lab)
    ax[3].set_title('the loop (pavilion mix), short-term LUFS, continued across its seam')
    plt.tight_layout()
    plt.savefig(os.path.join(SCRATCH, 'plots', 'visit.png'), dpi=60)
    plt.close()
    # seams and the hand-off, zoomed
    fig, ax = plt.subplots(len(STEMS) + 1, 1, figsize=(16, 3 * (len(STEMS) + 1)))
    for i, k in enumerate(STEMS):
        x = stems[k]
        j = np.concatenate([x[-SR // 20:], x[:SR // 20]])
        ax[i].plot((np.arange(len(j)) - SR // 20) / SR * 1000, j[:, 0], lw=0.6)
        ax[i].axvline(0, color='r')
        ax[i].set_title(f'{k}.ogg: last 50 ms | first 50 ms (ms from the seam)')
    j = tl[LOOP_START_N - SR // 4:LOOP_START_N + SR // 4]
    ax[-1].plot((np.arange(len(j)) - SR // 4) / SR * 1000, j[:, 0], lw=0.4)
    ax[-1].axvline(0, color='r')
    ax[-1].set_title('hand-off: score + stems, 250 ms either side of loop_start')
    plt.tight_layout()
    plt.savefig(os.path.join(SCRATCH, 'plots', 'seams.png'), dpi=60)
    plt.close()
    print('plots in', os.path.join(SCRATCH, 'plots'))


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'all'
    if cmd in ('fetch', 'all'):
        fetch()
    if cmd in ('render', 'all'):
        render()
    if cmd in ('encode', 'all'):
        encode()
    if cmd in ('verify', 'all'):
        verify()
        write_json()          # with the measured loudness
