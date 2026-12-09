# Shared DSP for the v2 sound pass (opening / line / museum loop / UI).
# Builds on dsp.py (envelopes, filters, noise, reverb IRs, loudness). Everything here is synthesis at 48 kHz.
import os, subprocess, tempfile
import numpy as np, scipy.signal as ss
from dsp import SR, tvec, env, pan, sos_bp, sos_lp, sos_hp, filt, colored, smooth_noise, reverb_ir, convolve, fade, place

NOTE = lambda n: 440.0 * 2 ** ((n - 69) / 12)
dB = lambda v: 10 ** (v / 20)


# ------------------------------------------------------------------ graphite on paper (physically-informed)
def strokes_to_controls(n, events, t_off=0.0):
    """events: list of dict(t, dur, v, p, att=0.008, rel=0.02, shape=0.8). Returns speed, pressure arrays.
    speed is a bell over the stroke (accelerate / decelerate), pressure holds while the tip is on the paper."""
    t = t_off + tvec(n)
    speed = np.zeros(n); press = np.zeros(n)
    for e in events:
        t0, d = e['t'], e['dur']
        att, rel = e.get('att', 0.008), e.get('rel', 0.02)
        m = (t >= t0) & (t < t0 + d)
        u = (t[m] - t0) / d
        speed[m] += e['v'] * np.sin(np.pi * u) ** e.get('shape', 0.8)
        pa = np.clip(np.minimum((t - (t0 - att)) / att, (t0 + d + rel - t) / rel), 0, 1)
        press = np.maximum(press, e['p'] * pa * pa * (3 - 2 * pa))
    return speed, press


def pencil(speed, press, rng, k=0.72, tick_rate=110.0, tooth_depth=0.55, body=0.30, tick_gain=0.9):
    """Graphite dragged over paper tooth. The tip position is the integral of speed; the paper surface is a fixed
    random profile read at that position, so faster strokes sound brighter and slower ones darker, as in life.
    Returns (scratch, body) mono arrays: the bright scratch (>1 kHz) and the paper/table body (160-700 Hz)."""
    n = len(speed)
    r = np.clip(k * speed, 0, 0.98)
    pos = np.cumsum(r) + 4
    m = int(pos[-1]) + 16
    G = rng.standard_normal(m)
    tex = np.interp(pos, np.arange(m), G)
    T = ss.sosfilt(ss.butter(2, 0.025, output='sos'), rng.standard_normal(m))
    T /= T.std() + 1e-12
    tooth = np.clip(1.0 + tooth_depth * np.interp(pos, np.arange(m), T), 0.05, 2.5)
    # graphite crumbs / tooth catches: sparse micro-clicks, more of them with speed and pressure
    rate = tick_rate * np.clip(speed, 0, None) * press
    imp = (rng.random(n) < rate / SR) * np.minimum(rng.lognormal(0, 0.6, n), 2.5) * rng.choice([-1, 1], n)
    kl = int(0.003 * SR); kk = rng.standard_normal(kl) * np.exp(-np.arange(kl) / (0.00045 * SR))
    ticks = filt(sos_hp(2500, 2), ss.fftconvolve(imp, kk)[:n])
    a = press * np.clip(speed, 0, None) ** 0.6
    a = filt(sos_lp(250, 1), a)
    y = (tex * tooth + tick_gain * ticks) * a
    scratch = filt(sos_lp(18500, 4), filt(sos_lp(15500, 1), filt(sos_hp(1000, 2), y)))   # 18.5k: removes interpolation images
    # presence bump around 4 kHz (the sources' pencil Foley is flat 3-13 kHz; plain noise reads a little dull)
    b, a_ = ss.iirpeak(4200, 0.9, fs=SR); scratch = scratch + 0.35 * ss.lfilter(b, a_, scratch)
    bod = filt(sos_bp(160, 700, 2), y) * body
    return scratch, bod


def desk_ir(rng):
    """tiny early-reflection space of a desk top: gives the close Foley a little width without distance"""
    return reverb_ir(0.28, 0.35, rng, predelay=0.003, width=1.0)


# ------------------------------------------------------------------ additive voices (no oscillator aliasing, exact pitches)
def sine_pair(f, n, amp, rng, detune_hz=0.25, pans=(-0.4, 0.4), t0=0.0, trem=None):
    t = t0 + tvec(n); out = np.zeros((n, 2))
    for i, p in enumerate(pans):
        fd = f + (detune_hz if i % 2 else -detune_hz) * 0.5
        y = np.sin(2 * np.pi * fd * t + rng.uniform(0, 2 * np.pi))
        if trem is not None: y *= trem[i % len(trem)]
        out += pan(y, p)
    return out * (amp[:, None] if np.ndim(amp) else amp) / len(pans)


def soft_saw(f, n, amp, rng, cutoff=400.0, detunes=(-0.18, 0.0, 0.21), pans=(-0.5, 0.0, 0.5), t0=0.0, nh=24):
    """band-limited detuned saw stack, low-passed by summing only weighted partials (cutoff scalar or array)"""
    t = t0 + tvec(n); out = np.zeros((n, 2))
    cut = np.asarray(cutoff, float)
    for d, p in zip(detunes, pans):
        mono = np.zeros(n)
        for h in range(1, nh + 1):
            fh = h * (f + d)
            if fh > 12000: break
            g = (1.0 / h) / np.sqrt(1 + (fh / cut) ** 4)
            if np.max(g) < 2e-4: continue
            mono += g * np.sin(2 * np.pi * fh * t + rng.uniform(0, 2 * np.pi))
        out += pan(mono, p)
    return out * (amp[:, None] if np.ndim(amp) else amp) / len(detunes)


def resonator_bank(x, freqs, q=120.0, gains=None):
    """parallel high-Q band resonators: turns noise / scratch into an airy pitched tone"""
    out = np.zeros_like(x)
    for i, f in enumerate(freqs):
        b, a = ss.iirpeak(f, q, fs=SR)
        out += ss.lfilter(b, a, x, axis=0) * (1.0 if gains is None else gains[i])
    return out


# ------------------------------------------------------------------ circular (exactly periodic) tools for the loop
def circ_shape(x, gain_fn):
    """zero-phase filtering in the frequency domain over the whole buffer: keeps a loop exactly periodic"""
    X = np.fft.rfft(x, axis=0); f = np.fft.rfftfreq(len(x), 1 / SR)
    g = gain_fn(np.maximum(f, 1e-3))
    return np.fft.irfft(X * (g[:, None] if X.ndim == 2 else g), len(x), axis=0)


def bw_mag(f, lo=None, hi=None, order=2):
    g = np.ones_like(f)
    if lo: g *= 1 / np.sqrt(1 + (lo / f) ** (2 * order))
    if hi: g *= 1 / np.sqrt(1 + (f / hi) ** (2 * order))
    return g


def circ_conv(x, ir):
    """circular convolution (stereo x (n,2), ir (m,2), m < n): a reverb whose tail wraps round the loop"""
    n = len(x); out = np.zeros_like(x)
    for c in range(2):
        out[:, c] = np.fft.irfft(np.fft.rfft(x[:, c]) * np.fft.rfft(ir[:, c], n), n)
    return out


def place_wrap(buf, x, t):
    n = len(buf); i = int(round(t * SR)) % n
    idx = (i + np.arange(len(x))) % n
    np.add.at(buf, idx, x)


def periodic_lfo(n, cycles, phase=0.0):
    return np.sin(2 * np.pi * cycles * np.arange(n) / n + phase)


def periodic_smooth(n, n_harm, rng, slope=1.0):
    """smooth periodic random control (unit std), only whole cycles over the buffer"""
    y = np.zeros(n); ph = np.arange(n) / n
    for k in range(1, n_harm + 1):
        y += rng.standard_normal() * k ** -slope * np.sin(2 * np.pi * k * ph + rng.uniform(0, 2 * np.pi))
    return y / (y.std() + 1e-12)


# ------------------------------------------------------------------ distant life for the gallery
def footstep(rng, hard=1.0):
    """one heel+toe step of a leather sole on polished concrete, dry"""
    n = int(0.25 * SR); tl = tvec(n); y = np.zeros(n)
    for dt, g, tau, lo, hi in [(0.0, 1.0, 0.006, 140, 2600), (rng.uniform(0.06, 0.09), 0.45, 0.004, 400, 4200)]:
        i = int(dt * SR); m = n - i; tt = tvec(m)
        nz = filt(sos_bp(lo, hi, 2), rng.standard_normal(m)) * np.exp(-tt / tau) * np.minimum(1, tt / 0.0006)
        click = filt(sos_bp(2500, 6000, 2), rng.standard_normal(m)) * np.exp(-tt / 0.0018) * 0.6 * hard
        thump = np.sin(2 * np.pi * rng.uniform(95, 130) * tt) * np.exp(-tt / 0.018) * 0.5
        y[i:] += g * (nz + click + thump)
    return y / (np.abs(y).max() + 1e-12)


def walker(n_steps, rng, interval=0.56, hard=1.0):
    """list of (time, step) for one person walking"""
    out = []; tt = 0.0
    for k in range(n_steps):
        out.append((tt, footstep(rng, hard) * rng.uniform(0.75, 1.0)))
        tt += interval * rng.uniform(0.96, 1.04)
    return out


VOWELS = [(730, 1090, 2440), (530, 1840, 2480), (390, 1990, 2550), (570, 840, 2410), (440, 1020, 2240), (660, 1720, 2410)]


def murmur_voice(dur, rng, f0=120.0):
    """an unintelligible distant voice: glottal pulse harmonics through random vowel formants at syllable rate.
    Used only far down in level and through a large reverb, so it reads as 'people somewhere', never words."""
    n = int(dur * SR); out = np.zeros(n); tt = 0.0
    while tt < dur - 0.3:
        sd = rng.uniform(0.11, 0.24); m = int(sd * SR); tl = tvec(m)
        f = f0 * (1 + 0.06 * rng.standard_normal()) * (1 - 0.08 * tl / sd)
        ph = 2 * np.pi * np.cumsum(f) / SR
        src = sum((h ** -1.2) * np.sin(h * ph) for h in range(1, 30))
        F = VOWELS[rng.integers(len(VOWELS))]
        y = np.zeros(m)
        for fi, (fc, bw) in enumerate(zip(F, (90, 110, 160))):
            b, a = ss.iirpeak(fc, fc / bw, fs=SR); y += ss.lfilter(b, a, src) * (1.0, 0.6, 0.25)[fi]
        e = np.sin(np.pi * tl / sd) ** 1.5
        i = int(tt * SR); out[i:i + m] += (y * e)[:n - i]
        tt += sd + (rng.uniform(0.15, 0.5) if rng.random() < 0.18 else rng.uniform(0.0, 0.04))
    return out / (np.abs(out).max() + 1e-12)


# ------------------------------------------------------------------ loudness helpers / limiter / io
def limiter_gain(x, ceil_db, look=0.004, rel=0.15):
    import scipy.ndimage as nd
    up = np.abs(ss.resample_poly(x, 4, 1, axis=0)).max(1)[:len(x) * 4].reshape(-1, 4).max(1)
    need = np.minimum(1, 10 ** (ceil_db / 20) / (up + 1e-12))
    k = int(look * SR)
    g = nd.minimum_filter1d(need, 2 * k + 1)
    a = np.exp(-1 / (rel * SR)); out = np.empty_like(g); s = 1.0
    for i in range(len(g)):
        s = g[i] if g[i] < s else a * s + (1 - a) * g[i]; out[i] = s
    return nd.uniform_filter1d(out, k, mode='nearest')


def write24(path, x):
    fd, tmp = tempfile.mkstemp(suffix='.wav'); os.close(fd)
    import scipy.io.wavfile as wf
    wf.write(tmp, SR, x.astype(np.float32))
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', tmp, '-c:a', 'pcm_s24le', path], check=True)
    os.remove(tmp)


def encode(wav, stem):
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', wav, '-c:a', 'libvorbis', '-q:a', '6', stem + '.ogg'], check=True)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', wav, '-c:a', 'libmp3lame', '-b:a', '192k', stem + '.mp3'], check=True)


def read_audio(p):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', p, '-f', 'f32le', '-acodec', 'pcm_f32le', '-ar', str(SR), '-'],
                       capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.float32).reshape(-1, 2).astype(float)
