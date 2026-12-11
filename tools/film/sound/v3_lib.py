# v3 sound pass: a sample player for VSCO 2 Community Edition (CC0, Versilian Studios / Sam Gossner & Simon Dalzell),
# a hall reverb, a few synthesised percussion layers and mixing utilities. The bowed-string physical model is in v3_bow.py.
#
# VSCO 2 CE is read from $VSCO_DIR (a checkout of https://github.com/sgossner/VSCO-2-CE, commit 4403009, CC0 1.0).
# Its file names use differing octave conventions per folder; FOLDERS below records the offset (in semitones) between
# the name and the sounding pitch, measured with a YIN pitch tracker over every file (v3_index.py builds the per-file
# index, rejects mislabelled files and measures each file's tuning in cents and its onset).
import json, os, re, subprocess, tempfile
import numpy as np, scipy.signal as ss, scipy.io.wavfile as wf

SR = 48000
VSCO = os.environ.get('VSCO_DIR', '/home/user/sgossner/vsco-2-ce')

# instrument -> articulation -> (folder, name->pitch offset in semitones)
FOLDERS = {
    'vln': {'sus': ('Strings/Violin Section/susVib', 12), 'trem': ('Strings/Violin Section/Trem', 12),
            'spic': ('Strings/Violin Section/Spic', 12), 'pizz': ('Strings/Violin Section/Pizz', 12)},
    'vla': {'sus': ('Strings/Viola Section/susvib', 12), 'trem': ('Strings/Viola Section/trem', 12),
            'spic': ('Strings/Viola Section/spic', 12), 'pizz': ('Strings/Viola Section/pizz', 12)},
    'vc': {'sus': ('Strings/Cello Section/susvib', 12), 'trem': ('Strings/Cello Section/trem', 12),
           'spic': ('Strings/Cello Section/spic', 12), 'pizz': ('Strings/Cello Section/pizzT', 12)},
    'cb': {'sus': ('Strings/Solo Contrabass/SusVib', 12), 'susnv': ('Strings/Solo Contrabass/SusNV', 12),
           'trem': ('Strings/Solo Contrabass/Trem', 12), 'spic': ('Strings/Solo Contrabass/Spic', 12),
           'pizz': ('Strings/Solo Contrabass/Pizz', 12)},
    'solo': {'sus': ('Strings/Solo Violin/Arco Vib', 0), 'trem': ('Strings/Solo Violin/Trem', 12),
             'spic': ('Strings/Solo Violin/spic', 12), 'pizz': ('Strings/Solo Violin/Pizz', 0)},
}
PC = {'C': 0, 'C#': 1, 'D': 2, 'D#': 3, 'E': 4, 'F': 5, 'F#': 6, 'G': 7, 'G#': 8, 'A': 9, 'A#': 10, 'B': 11, 'Bb': 10, 'Eb': 3, 'Ab': 8, 'Db': 1, 'Gb': 6}


def m(name):
    """'D4' -> 62, 'Eb5' -> 75 (scientific pitch, C4 = middle C)"""
    g = re.fullmatch(r'([A-G](?:#|b)?)(-?\d)', name)
    return 12 * (int(g.group(2)) + 1) + PC[g.group(1)]


hz = lambda midi: 440.0 * 2 ** ((midi - 69) / 12)
dB = lambda v: 10 ** (v / 20)


# ------------------------------------------------------------------ io
def read_wav(path):
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        sr, x = wf.read(path)
    if x.dtype == np.int16: x = x / 32768.0
    elif x.dtype == np.int32: x = x / 2147483648.0
    else: x = x.astype(float)
    if x.ndim == 1: x = np.stack([x, x], -1)
    x = x[:, :2].astype(float)
    if sr != SR:
        from fractions import Fraction
        fr = Fraction(SR, sr)
        x = ss.resample_poly(x, fr.numerator, fr.denominator, axis=0)
    return x


def write24(path, x):
    fd, tmp = tempfile.mkstemp(suffix='.wav'); os.close(fd)
    wf.write(tmp, SR, np.asarray(x, np.float32))
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', tmp, '-c:a', 'pcm_s24le', path], check=True)
    os.remove(tmp)


def read_audio(p):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', p, '-f', 'f32le', '-acodec', 'pcm_f32le', '-ar', str(SR), '-ac', '2', '-'],
                       capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.float32).reshape(-1, 2).astype(float)


# ------------------------------------------------------------------ sample index (built by v3_index.py)
def yin(x, fmin=30, fmax=2600, sr=SR // 2):
    W = 4096; taumax = int(sr / fmin); taumin = int(sr / fmax); res = []
    for st in range(0, max(1, len(x) - W - taumax), max(1, len(x) // 12)):
        seg = x[st:st + W + taumax]
        if len(seg) < W + taumax or np.sqrt(np.mean(seg ** 2)) < 0.05 * np.abs(x).max(): continue
        d = np.array([np.sum((seg[:W] - seg[t:t + W]) ** 2) for t in range(taumax)])
        cm = np.concatenate([[1], d[1:] * np.arange(1, taumax) / np.maximum(np.cumsum(d[1:]), 1e-12)])
        cand = np.where(cm[taumin:] < 0.2)[0]
        if len(cand) == 0: t = taumin + np.argmin(cm[taumin:])
        else:
            t = taumin + cand[0]
            while t + 1 < taumax and cm[t + 1] < cm[t]: t += 1
        res.append(sr / t)
    return float(np.median(res)) if res else float('nan')


def fine_tune(x, midi):
    """precise centre frequency of the fundamental (or 2nd harmonic for low notes) in cents relative to midi"""
    mono = x.mean(1)
    on = onset_index(x)
    seg = mono[on + int(0.25 * SR): on + int(2.25 * SR)]
    if len(seg) < SR // 4: seg = mono[on:on + SR]
    h = 1 if hz(midi) > 150 else (2 if hz(midi) > 70 else 3)
    f0 = hz(midi) * h
    nfft = 1 << 19
    S = np.abs(np.fft.rfft(seg * np.hanning(len(seg)), nfft)); f = np.fft.rfftfreq(nfft, 1 / SR)
    msk = (f > f0 * 2 ** (-0.7 / 12)) & (f < f0 * 2 ** (0.7 / 12))
    if not msk.any(): return 0.0
    # spectral centroid of the peak region (vibrato spreads it; the centroid is the perceived centre)
    w = S[msk] ** 2
    fc = np.sum(f[msk] * w) / np.sum(w)
    return float(1200 * np.log2(fc / f0))


def onset_index(x, thr_db=-36.0):
    e = np.abs(x).max(1)
    k = int(0.002 * SR)
    env = np.convolve(e, np.ones(k) / k, 'same')
    thr = env.max() * 10 ** (thr_db / 20)
    i = int(np.argmax(env > thr))
    return max(0, i - int(0.003 * SR))


def build_index(path):
    idx = {}
    for inst, arts in FOLDERS.items():
        for art, (folder, off) in arts.items():
            rows = []
            for fn in sorted(os.listdir(os.path.join(VSCO, folder))):
                if not fn.lower().endswith('.wav'): continue
                g = re.search(r'_([A-G]#?)(-?\d)', fn)
                if not g: continue
                midi = 12 * (int(g.group(2)) + 1) + PC[g.group(1)] + off
                x = read_wav(os.path.join(VSCO, folder, fn))
                mono = ss.decimate(x.mean(1), 2)
                est = yin(mono)
                em = 69 + 12 * np.log2(est / 440) if est == est else np.nan
                tol = 0.6 if hz(midi) < 900 else 1.2
                ok = bool(abs(em - midi) < tol) if em == em else False
                lay = re.search(r'_(v\d|p|f|mf|ff|pp)(?:_|\.)', fn)
                rr = re.search(r'_(?:rr|RR)(\d)', fn)
                rms = float(np.sqrt(np.mean(x[onset_index(x):onset_index(x) + SR] ** 2)))
                rows.append(dict(file=os.path.join(folder, fn), midi=midi, est=float(em) if em == em else None, ok=ok,
                                 layer=lay.group(1) if lay else 'v1', rr=int(rr.group(1)) if rr else 1, rms=rms,
                                 cents=fine_tune(x, midi) if ok else 0.0, onset=onset_index(x), n=len(x)))
            idx[f'{inst}.{art}'] = rows
    json.dump(idx, open(path, 'w'), indent=0)
    return idx


class Library:
    def __init__(self, index_path, seed=0):
        if not os.path.exists(index_path): build_index(index_path)
        self.idx = json.load(open(index_path))
        self.cache = {}
        self.rng = np.random.default_rng(seed)
        self.used = set()

    def load(self, rel):
        if rel not in self.cache: self.cache[rel] = read_wav(os.path.join(VSCO, rel))
        return self.cache[rel]

    def pick(self, inst, art, midi, vel, rr=None):
        rows = [r for r in self.idx[f'{inst}.{art}'] if r['ok']]
        d = min(abs(r['midi'] - midi) for r in rows)
        if d > 3: print(f'  warning: {inst}.{art} nearest sample to {midi} is {d} semitones away')
        near = [r for r in rows if abs(r['midi'] - midi) == d]
        # velocity layer: sort the layers present by loudness (relative to the folder's same-pitch rows)
        layers = sorted({r['layer'] for r in near}, key=lambda L: np.mean([r['rms'] for r in near if r['layer'] == L]))
        L = layers[min(int(vel * len(layers)), len(layers) - 1)]
        cand = [r for r in near if r['layer'] == L]
        r = cand[(rr if rr is not None else self.rng.integers(len(cand))) % len(cand)]
        return r

    def note(self, inst, art, midi, dur, vel=0.8, rel=0.3, attack=None, rr=None, skip=0.0, pitch_curve=None,
             layer_vel=None):
        """render one note (stereo). Its onset (the attack's first sample) is at index PRE.
        dur: seconds to hold before the release; rel: release time; attack: optional fade-in (removes the natural
        attack: niente entries / legato joins); skip: seconds into the sample to start (after the onset);
        pitch_curve: optional semitone offset array (per output sample) for glides."""
        r = self.pick(inst, art, midi, vel if layer_vel is None else layer_vel, rr)
        self.used.add(r['file'])
        x = self.load(r['file'])
        true_midi = r['midi'] + r['cents'] / 100.0
        ratio = 2 ** ((midi - true_midi) / 12)
        n_out = int(dur * SR) + int(rel * SR) + PRE
        start = max(0, r['onset'] + int(skip * SR) - int(PRE * ratio))
        if pitch_curve is None:
            n_in = int(n_out * ratio) + 64
            seg = x[start:start + n_in]
            if len(seg) < 64: return np.zeros((n_out, 2))
            y = ss.resample(seg, max(8, int(round(len(seg) / ratio))), axis=0)[:n_out]
        else:
            pc = np.asarray(pitch_curve, float)
            if len(pc) < n_out: pc = np.concatenate([pc, np.full(n_out - len(pc), pc[-1])])
            rat = ratio * 2 ** (pc[:n_out] / 12)
            pos = start + np.concatenate([[0], np.cumsum(rat[:-1])])
            y = cubic_read(x, pos)
        if len(y) < n_out: y = np.concatenate([y, np.zeros((n_out - len(y), 2))])
        e = np.ones(n_out)
        a = PRE + int(dur * SR); b = int(rel * SR)
        if b > 0: e[a:a + b] = np.cos(np.linspace(0, np.pi / 2, b)) ** 2
        e[a + b:] = 0
        if attack:
            k = int(attack * SR); e[PRE:PRE + k] *= np.sin(np.linspace(0, np.pi / 2, k)) ** 2; e[:PRE] = 0
        else:
            e[:PRE] *= np.linspace(0, 1, PRE) ** 2
        gain = vel_gain(vel) / (r['rms'] + 1e-6) * 0.1
        return y * (e * gain)[:, None]


PRE = int(0.004 * SR)       # pre-roll kept before each sample's detected onset


def vel_gain(v):
    """velocity 0..1 -> linear gain (about 36 dB range), on top of the layer's own loudness"""
    return dB(-36 * (1 - v) ** 1.4)


def cubic_read(x, pos):
    """4-point cubic (Catmull-Rom) read of x (n,2) at fractional positions"""
    i = np.floor(pos).astype(int); f = (pos - i)[:, None]
    n = len(x)
    def g(k): return x[np.clip(i + k, 0, n - 1)]
    p0, p1, p2, p3 = g(-1), g(0), g(1), g(2)
    y = p1 + 0.5 * f * (p2 - p0 + f * (2 * p0 - 5 * p1 + 4 * p2 - p3 + f * (3 * (p1 - p2) + p3 - p0)))
    y[pos >= n - 2] = 0
    return y


# ------------------------------------------------------------------ placement / panning / filters
def place(buf, x, t, onset=True):
    """add x into buf so that x's onset (index PRE when onset=True) lands at time t"""
    i = int(round(t * SR)) - (PRE if onset else 0)
    if i < 0: x = x[-i:]; i = 0
    k = min(len(x), len(buf) - i)
    if k > 0: buf[i:i + k] += x[:k]


def stpan(x, p, width=0.6):
    """pan a stereo source: shrink its width, then balance-pan (equal power) to p in [-1, 1]"""
    mid = x.mean(1); side = (x[:, 0] - x[:, 1]) * 0.5 * width
    l = mid + side; r = mid - side
    a = (p + 1) * np.pi / 4
    return np.stack([l * np.cos(a) * np.sqrt(2), r * np.sin(a) * np.sqrt(2)], -1)


def mpan(x, p):
    a = (np.asarray(p) + 1) * np.pi / 4
    return np.stack([x * np.cos(a), x * np.sin(a)], -1)


def lp(x, f, o=2): return ss.sosfilt(ss.butter(o, f, 'low', fs=SR, output='sos'), x, axis=0)
def hp(x, f, o=2): return ss.sosfilt(ss.butter(o, f, 'high', fs=SR, output='sos'), x, axis=0)
def bp(x, lo, hi, o=2): return ss.sosfilt(ss.butter(o, [lo, hi], 'band', fs=SR, output='sos'), x, axis=0)


def shelf(x, f, g_db, kind='high', q=0.7):
    """RBJ shelving biquad"""
    A = 10 ** (g_db / 40); w = 2 * np.pi * f / SR; al = np.sin(w) / (2 * q); c = np.cos(w)
    if kind == 'high':
        b = [A * ((A + 1) + (A - 1) * c + 2 * np.sqrt(A) * al), -2 * A * ((A - 1) + (A + 1) * c), A * ((A + 1) + (A - 1) * c - 2 * np.sqrt(A) * al)]
        a = [(A + 1) - (A - 1) * c + 2 * np.sqrt(A) * al, 2 * ((A - 1) - (A + 1) * c), (A + 1) - (A - 1) * c - 2 * np.sqrt(A) * al]
    else:
        b = [A * ((A + 1) - (A - 1) * c + 2 * np.sqrt(A) * al), 2 * A * ((A - 1) - (A + 1) * c), A * ((A + 1) - (A - 1) * c - 2 * np.sqrt(A) * al)]
        a = [(A + 1) + (A - 1) * c + 2 * np.sqrt(A) * al, -2 * ((A - 1) + (A + 1) * c), (A + 1) + (A - 1) * c - 2 * np.sqrt(A) * al]
    return ss.lfilter(np.array(b) / a[0], np.array(a) / a[0], x, axis=0)


def peq(x, f, g_db, q=1.0):
    A = 10 ** (g_db / 40); w = 2 * np.pi * f / SR; al = np.sin(w) / (2 * q); c = np.cos(w)
    b = [1 + al * A, -2 * c, 1 - al * A]; a = [1 + al / A, -2 * c, 1 - al / A]
    return ss.lfilter(np.array(b) / a[0], np.array(a) / a[0], x, axis=0)


def stft_morph(x, curves, times, nfft=2048, hop=512):
    """time-varying EQ: curves = list of gain functions g(f) (linear), times = their anchor times (s, relative to x);
    the gain at each frame is interpolated (in dB) between the anchors. x: (n,2)."""
    out = np.zeros_like(x)
    f = np.fft.rfftfreq(nfft, 1 / SR)
    G = np.array([20 * np.log10(np.maximum(c(np.maximum(f, 1.0)), 1e-6)) for c in curves])
    for ch in range(x.shape[1]):
        fr, tt, Z = ss.stft(x[:, ch], SR, nperseg=nfft, noverlap=nfft - hop, boundary='even')
        g = np.empty((len(f), len(tt)))
        for k in range(len(f)): g[k] = np.interp(tt, times, G[:, k])
        _, y = ss.istft(Z * 10 ** (g / 20), SR, nperseg=nfft, noverlap=nfft - hop, boundary=True)
        out[:, ch] = y[:len(x)] if len(y) >= len(x) else np.concatenate([y, np.zeros(len(x) - len(y))])
    return out


def bw(f, lo=None, hi=None, order=2):
    g = np.ones_like(f)
    if lo: g = g / np.sqrt(1 + (lo / f) ** (2 * order))
    if hi: g = g / np.sqrt(1 + (f / hi) ** (2 * order))
    return g


def tilt_dyn(x, amt):
    """dynamic timbre: amt (array or scalar 0..1, 1 = full brightness) cross-fades x with a darker copy of itself,
    as soft bowing loses upper partials"""
    dark = lp(x, 1400, 1)
    a = np.asarray(amt, float)
    if a.ndim: a = a[:, None]
    return x * a + dark * (1 - a) * 1.35


def env(points, n, t0=0.0):
    """smoothstep keyframe envelope, points [(t, v)], t in seconds relative to t0"""
    t = t0 + np.arange(n) / SR
    pts = sorted(points); ts = np.array([p[0] for p in pts]); vs = np.array([p[1] for p in pts], float)
    out = np.interp(t, ts, vs)
    # smoothstep within segments
    for i in range(len(ts) - 1):
        msk = (t >= ts[i]) & (t < ts[i + 1])
        if not msk.any() or ts[i + 1] == ts[i]: continue
        u = (t[msk] - ts[i]) / (ts[i + 1] - ts[i]); u = u * u * (3 - 2 * u)
        out[msk] = vs[i] + (vs[i + 1] - vs[i]) * u
    return out


# ------------------------------------------------------------------ hall reverb
def hall_ir(rng, length=3.6, rt=None, predelay=0.022, er_ms=90, width=0.9):
    """A concert-hall impulse response: sparse early reflections (growing denser), then a diffuse tail whose decay
    time depends on frequency (8 octave bands), decorrelated left/right. rt: dict centre-frequency -> RT60."""
    rt = rt or {63: 2.9, 125: 2.7, 250: 2.4, 500: 2.2, 1000: 2.0, 2000: 1.75, 4000: 1.35, 8000: 0.95, 16000: 0.6}
    n = int(length * SR); t = np.arange(n) / SR
    ir = np.zeros((n, 2))
    fcs = sorted(rt)
    for c in range(2):
        w = rng.standard_normal(n)
        W = np.fft.rfft(w); f = np.fft.rfftfreq(n, 1 / SR)
        tail = np.zeros(n)
        # split into octave bands in the frequency domain (raised-cosine crossovers), each with its own decay
        lf = np.log2(np.maximum(f, 1.0))
        for i, fc in enumerate(fcs):
            d = np.abs(lf - np.log2(fc))
            wgt = np.clip(1 - d, 0, 1); wgt = np.sin(wgt * np.pi / 2) ** 2
            if i == 0: wgt[f < fc] = 1
            if i == len(fcs) - 1: wgt[f > fc] = 1
            band = np.fft.irfft(W * wgt, n)
            tail += band * 10 ** (-3 * t / rt[fc])
        onset = np.clip((t - predelay - er_ms / 1000 * 0.4) / 0.05, 0, 1) ** 1.5
        tail *= onset
        ir[:, c] = tail
    # early reflections: ~40 taps, density rising with time, high-cut grows with path length
    for k in range(46):
        tt = predelay + (er_ms / 1000) * (k / 46) ** 0.7 + rng.uniform(-0.002, 0.002)
        i = int(tt * SR)
        g = 0.9 * (1 - k / 60) * rng.uniform(0.5, 1.0) * (1 if rng.random() > 0.3 else -1)
        tap = np.zeros(64); tap[0] = 1
        tap = lp(tap, 9000 - 70 * k, 1)
        ch = k % 2 if rng.random() > 0.25 else 1 - k % 2
        ir[i:i + 64, ch] += g * tap * 2.2
        ir[i + int(rng.uniform(0.0003, 0.0012) * SR):i + int(rng.uniform(0.0003, 0.0012) * SR) + 64, 1 - ch] += g * 0.45 * tap
    mid = ir.mean(1, keepdims=True); side = ir - mid
    ir = mid + side * width
    ir /= np.sqrt(np.sum(ir ** 2) / 2)
    return ir


def convolve(x, ir):
    n = len(x)
    return np.stack([ss.fftconvolve(x[:, c], ir[:, c])[:n] for c in range(2)], -1)


# ------------------------------------------------------------------ synthesised percussion layers
def sub_thump(dur, rng, f_hi=58.0, f_lo=36.0, decay=0.45, click=0.0):
    """a felt-beater-like low thump: a sine gliding down with an exponential decay (bass-drum fundamental reinforcement)"""
    n = int(dur * SR); t = np.arange(n) / SR
    f = f_lo + (f_hi - f_lo) * np.exp(-t / 0.09)
    ph = 2 * np.pi * np.cumsum(f) / SR
    y = np.sin(ph) * np.exp(-t / decay) * np.minimum(1, t / 0.004)
    if click:
        y += click * lp(rng.standard_normal(n), 900, 2) * np.exp(-t / 0.012)
    return y


def wood_click(rng, dur=0.08, f=2400.0, decay=0.006):
    """the stick of a bow striking the string (col legno battuto): a dry, short wooden knock"""
    n = int(dur * SR); t = np.arange(n) / SR
    y = bp(rng.standard_normal(n), f * 0.5, f * 2.2, 2) * np.exp(-t / decay)
    y += 0.6 * np.sin(2 * np.pi * f * 0.37 * t) * np.exp(-t / (decay * 2.5))
    return y * np.minimum(1, t / 0.0003)


# ------------------------------------------------------------------ dynamics / loudness / limiter
def kweight(x):
    b1 = [1.53512485958697, -2.69169618940638, 1.19839281085285]; a1 = [1, -1.69065929318241, 0.73248077421585]
    b2 = [1.0, -2.0, 1.0]; a2 = [1, -1.99004745483398, 0.99007225036621]
    return ss.lfilter(b2, a2, ss.lfilter(b1, a1, x, axis=0), axis=0)


def lufs(x):
    y = kweight(x); blk = int(0.4 * SR); hop = int(0.1 * SR)
    ms = np.array([np.sum(np.mean(y[i:i + blk] ** 2, 0)) for i in range(0, len(y) - blk + 1, hop)])
    l = -0.691 + 10 * np.log10(ms + 1e-20)
    g = ms[l > -70]; rel = -0.691 + 10 * np.log10(g.mean()) - 10
    return -0.691 + 10 * np.log10(ms[(l > -70) & (l > rel)].mean())


def short_term(x, win=3.0, step=0.5):
    y = kweight(x); b = int(win * SR); h = int(step * SR)
    return np.array([-0.691 + 10 * np.log10(np.sum(np.mean(y[max(0, i + h - b):i + h] ** 2, 0)) + 1e-20) for i in range(0, len(y), h)])


def momentary(x, step=0.1):
    return short_term(x, 0.4, step)


def true_peak_db(x):
    return 20 * np.log10(np.abs(ss.resample_poly(x, 4, 1, axis=0)).max() + 1e-20)


def limiter_gain(x, ceil_db, look=0.003, rel=0.12, hold=0.01):
    """look-ahead true-peak limiter gain (4x oversampled peak detection), smooth attack over the look-ahead"""
    import scipy.ndimage as nd
    up = np.abs(ss.resample_poly(x, 4, 1, axis=0)).max(1)
    up = up[:len(x) * 4].reshape(-1, 4).max(1)
    need = np.minimum(1, 10 ** (ceil_db / 20) / (up + 1e-12))
    k = int(look * SR)
    g = nd.minimum_filter1d(need, 2 * k + 1 + int(hold * SR), origin=-int(hold * SR) // 2)
    a = np.exp(-1 / (rel * SR)); out = np.empty_like(g); s = 1.0
    for i in range(len(g)):
        s = g[i] if g[i] < s else a * s + (1 - a) * g[i]; out[i] = s
    return nd.uniform_filter1d(out, k, mode='nearest')
