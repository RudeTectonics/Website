# PARALLAX score v5: garden_air, a 72 s seamless loop of the garden: wind moving through leaves (gusting, filtered
# noise with leaf-rustle granularity), a very distant, sparse bird or two, and the faint trickle of the two reflecting
# pools. Rendered on the circle (events wrap, all filtering circular, a courtyard reverb by circular convolution).
import os, sys, json
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib5 import *

OUT = os.environ.get('V5_OUT', '/tmp/claude-0/s/794546843775/scratchpad/snd/wav')
LSEC = 72.0
L = int(LSEC * SR)
TARGET = -24.0


def circ_conv1(x, k):
    h = np.zeros(len(x)); h[:len(k)] = k
    return np.fft.irfft(np.fft.rfft(x) * np.fft.rfft(h), len(x))


def wind(rng, gust):
    """broadband wind: noise in five bands; the gusts raise the level and, more, the brightness"""
    bands = [(110, 320, 0.5), (280, 700, 0.7), (650, 1500, 1.0), (1400, 3200, 1.4), (3000, 7000, 1.9)]
    out = np.zeros((L, 2))
    base = rng.standard_normal((L, 2))
    base[:, 1] = 0.6 * base[:, 1] + 0.4 * base[:, 0]          # partly correlated sides: a wide, not split, field
    for lo, hi, ex in bands:
        b = circ_filter(base, lambda f: bwg(f, lo=lo, hi=hi, order=2))
        b /= b.std()
        out += b * (gust ** ex)[:, None] * (lo / 300.0) ** -0.5
    sway = periodic_rand(L, 6, rng)                              # the gusts move across the garden
    out[:, 0] *= 1 + 0.25 * sway; out[:, 1] *= 1 - 0.25 * sway
    return out


def leaves(rng, gust, rate0=40.0, rate1=900.0, ex=2.0, lo=1500, hi=9000):
    """leaf rustle: countless tiny contacts, their density rising steeply with the wind"""
    out = np.zeros((L, 2))
    k = np.exp(-np.arange(int(0.012 * SR)) / (0.0022 * SR))
    for c in range(2):
        rate = rate0 + rate1 * gust ** ex
        imp = (rng.random(L) < rate / SR) * np.minimum(rng.lognormal(0, 0.5, L), 2.5)
        e = circ_conv1(imp, k)
        nz = rng.standard_normal(L) * e
        out[:, c] = circ_filter(nz, lambda f: bwg(f, lo=lo, hi=hi, order=2) * (1 + 0.6 * np.exp(-((np.log2(f / 4500)) ** 2) / 0.6)))
    return out / out.std()


def flutter(rng, gust, n_events=26):
    """a nearby cluster of leaves shaking in a gust: a short burst of quick, papery ticks"""
    out = np.zeros((L, 2))
    cdf = np.cumsum(gust ** 3); cdf /= cdf[-1]
    for _ in range(n_events):
        t0 = np.searchsorted(cdf, rng.random()) / SR
        d = rng.uniform(0.3, 1.3); n = int(d * SR)
        rate = rng.uniform(25, 60)
        imp = (rng.random(n) < rate / SR) * rng.lognormal(0, 0.5, n) * np.sin(np.pi * np.arange(n) / n) ** 1.5
        e = np.convolve(imp, np.exp(-np.arange(int(0.008 * SR)) / (0.0015 * SR)))[:n]
        y = bp(rng.standard_normal(n) * e, 2200, 10000, 2)
        place_wrap(out, mpan(y, rng.uniform(-0.8, 0.8)), t0)
    return out


def bird_whistle(rng):
    """a distant, soft whistled phrase of two to four notes (slurs and a held note, a slight vibrato)"""
    notes = []
    choices = [2349, 2637, 2960, 3136, 3520, 3951]             # near D7 E7 F#7 G7 A7 B7: the garden agrees quietly
    t = 0.0; n_notes = int(rng.integers(2, 5))
    for k in range(n_notes):
        f0 = choices[int(rng.integers(len(choices)))] * rng.uniform(0.985, 1.015)
        kind = rng.choice(['up', 'down', 'flat'])
        d = rng.uniform(0.10, 0.24) if kind != 'flat' else rng.uniform(0.18, 0.32)
        notes.append((t, d, f0, kind)); t += d + rng.uniform(0.06, 0.16)
    n = int((t + 0.2) * SR); y = np.zeros(n)
    for t0, d, f0, kind in notes:
        m_ = int(d * SR); tl = np.arange(m_) / SR; u = tl / d
        if kind == 'up': f = f0 * (0.88 + 0.12 * u ** 0.7)
        elif kind == 'down': f = f0 * (1.1 - 0.1 * u ** 1.4)
        else: f = f0 * (1 + 0.006 * np.sin(2 * np.pi * 24 * tl))
        ph = 2 * np.pi * np.cumsum(f) / SR
        e = np.sin(np.pi * np.minimum(u / 0.18, 1) / 2) ** 2 * np.cos(np.pi / 2 * np.clip((u - 0.75) / 0.25, 0, 1)) ** 2
        s = (np.sin(ph) + 0.12 * np.sin(2 * ph + 0.4)) * e
        i = int(t0 * SR); y[i:i + m_] += s
    return y


def bird_tsip(rng):
    """one to three brief, high contact calls"""
    k = int(rng.integers(1, 4)); y = np.zeros(int(1.2 * SR))
    for j in range(k):
        d = rng.uniform(0.03, 0.055); m_ = int(d * SR); tl = np.arange(m_) / SR; u = tl / d
        f = rng.uniform(6200, 7400) * (1.0 - 0.18 * u)
        s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.sin(np.pi * u) ** 2
        i = int(j * rng.uniform(0.18, 0.32) * SR); y[i:i + m_] += s
    return y


def water(rng, rate_mean=9.0):
    """a reflecting pool's faint trickle: small bubbles (Minnaert resonances with a rising pitch) and a soft flow"""
    out = np.zeros(L)
    ctl = np.clip(1 + 0.45 * periodic_rand(L, 30, rng, slope=0.6), 0.25, 2.0)
    t = 0.0
    while True:
        t += rng.exponential(1 / (rate_mean * ctl[int(t * SR) % L]))
        if t >= LSEC: break
        f0 = np.exp(rng.uniform(np.log(480), np.log(2400)))
        d = 0.043 * f0 + 0.0014 * f0 ** 1.5
        m_ = min(int(6 / d * SR), int(0.1 * SR)); tl = np.arange(m_) / SR
        f = f0 * (1 + 0.1 * d * tl)
        y = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-d * tl) * np.minimum(1, tl / 0.0008)
        place_wrap(out, y * (f0 / 1000) ** -0.8 * rng.lognormal(0, 0.5), t)
    flow = circ_filter(rng.standard_normal(L), lambda f: bwg(f, lo=300, hi=2600, order=2)) * ctl ** 0.5
    return out * 0.35 + flow / flow.std() * 0.05


if __name__ == '__main__':
    rng = np.random.default_rng(404)
    gust = np.clip(0.52 + 0.15 * periodic_rand(L, 12, rng, slope=1.0) + 0.05 * periodic_rand(L, 70, rng, slope=0.4), 0.25, 0.95)
    wd = wind(rng, gust)
    lv = leaves(rng, gust)
    lv_far = leaves(rng, np.roll(gust, int(1.3 * SR)), rate0=60, rate1=700, ex=2.0, lo=1200, hi=7000)   # the far trees
    fl = flutter(rng, gust)
    birds = np.zeros((L, 2)); log = []
    for t0, kind in [(6.5, 'whistle'), (21.0, 'tsip'), (33.5, 'whistle'), (49.0, 'whistle'), (58.5, 'tsip')]:
        t = t0 + rng.uniform(-1.5, 1.5)
        y = bird_whistle(rng) if kind == 'whistle' else bird_tsip(rng)
        y = lp(y, 7500, 2) * (0.9 if kind == 'whistle' else 0.35)
        place_wrap(birds, mpan(y, rng.uniform(-0.75, 0.75)), t); log.append((round(t, 2), kind))
    w1 = water(rng); w2 = water(rng, 6.0)
    pools = mpan(w1, -0.35) + mpan(w2, 0.45) * 0.6
    dry = wd * 0.014 + lv * 0.012 + lv_far * 0.007 + fl * 0.013 + birds * 0.022 + pools * 0.045
    ir = courtyard_ir(np.random.default_rng(9))
    wet = conv_circ(dry * 0.35 + birds * 0.04 + pools * 0.02, ir)
    x = dry + wet * 0.5
    x = circ_filter(x, lambda f: bwg(f, lo=40, order=2))
    g = dB(TARGET - lufs(x)); x *= g
    write_wav(os.path.join(OUT, 'garden_air.wav'), x)
    np.savez(os.path.join(OUT, 'garden_parts.npz'), birds=(birds * 0.022 * g).astype(np.float32), pools=(pools * 0.045 * g).astype(np.float32),
             leaves=((lv * 0.012 + lv_far * 0.007 + fl * 0.013) * g).astype(np.float32), wind=(wd * 0.014 * g).astype(np.float32))
    info = dict(lufs=lufs(x), lufs_own=lufs_own(x), true_peak=true_peak_db(x), seconds=len(x) / SR, birds=log)
    json.dump(info, open(os.path.join(OUT, 'garden.json'), 'w'), indent=1)
    print(info)
