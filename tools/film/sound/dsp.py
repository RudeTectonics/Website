import numpy as np, scipy.signal as ss, scipy.io.wavfile as wf, scipy.ndimage as nd
SR = 48000

def load(path):
    sr, x = wf.read(path); assert sr == SR
    return x.astype(np.float64)

def tvec(n): return np.arange(n) / SR

def env(points, n, t0=0.0):
    """Keyframe envelope with smoothstep interpolation. points: [(t, v), ...]."""
    t = t0 + tvec(n)
    pts = sorted(points); ts = np.array([p[0] for p in pts]); vs = np.array([p[1] for p in pts], float)
    out = np.empty(n)
    out[t <= ts[0]] = vs[0]; out[t >= ts[-1]] = vs[-1]
    for i in range(len(ts) - 1):
        m = (t >= ts[i]) & (t < ts[i + 1])
        if not m.any(): continue
        u = (t[m] - ts[i]) / (ts[i + 1] - ts[i]); u = u * u * (3 - 2 * u)
        out[m] = vs[i] + (vs[i + 1] - vs[i]) * u
    return out

def pan(mono, p):
    """equal power pan, p in [-1, 1] (scalar or array) -> (n,2)"""
    a = (np.asarray(p) + 1) * np.pi / 4
    return np.stack([mono * np.cos(a), mono * np.sin(a)], -1)

def sos_bp(lo, hi, order=2): return ss.butter(order, [lo, hi], 'band', fs=SR, output='sos')
def sos_lp(f, order=2): return ss.butter(order, f, 'low', fs=SR, output='sos')
def sos_hp(f, order=2): return ss.butter(order, f, 'high', fs=SR, output='sos')
def filt(sos, x): return ss.sosfilt(sos, x, axis=0)
def filtz(sos, x): return ss.sosfiltfilt(sos, x, axis=0)

def colored(n, slope_db_oct, rng, ch=1):
    """noise with given spectral slope (0 white, -3 pink, -6 brown), shaped in freq domain, unit rms"""
    out = []
    for _ in range(ch):
        X = np.fft.rfft(rng.standard_normal(n))
        f = np.fft.rfftfreq(n, 1 / SR); f[0] = f[1]
        X *= (f / 1000.0) ** (slope_db_oct / 6.0206)
        y = np.fft.irfft(X, n); out.append(y / np.sqrt(np.mean(y ** 2)))
    return np.stack(out, -1) if ch > 1 else out[0]

def smooth_noise(n, rate_hz, rng):
    """slowly varying random control in [-1,1]-ish (unit std), bandwidth ~rate_hz"""
    k = max(4, int(n * rate_hz / SR) + 4)
    pts = rng.standard_normal(k)
    xs = np.linspace(0, n - 1, k)
    from scipy.interpolate import CubicSpline
    return CubicSpline(xs, pts)(np.arange(n))

def reverb_ir(rt60, length, rng, predelay=0.02, lo_rt=None, hi_rt=None, er=True, width=1.0):
    n = int(length * SR); t = tvec(n)
    lo_rt = lo_rt or rt60 * 1.15; hi_rt = hi_rt or rt60 * 0.55
    ir = np.zeros((n, 2))
    for c in range(2):
        w = rng.standard_normal(n)
        lo = filt(sos_lp(500), w); mid = filt(sos_bp(500, 4000), w); hi = filt(sos_hp(4000), w)
        y = lo * 10 ** (-3 * t / lo_rt) + mid * 10 ** (-3 * t / rt60) + hi * 10 ** (-3 * t / hi_rt)
        fade_in = np.clip(t / 0.03, 0, 1)
        y *= fade_in
        ir[:, c] = y
    # decorrelation / width
    m = ir.mean(1, keepdims=True); s = ir - m
    ir = m + s * width
    d = int(predelay * SR); ir = np.concatenate([np.zeros((d, 2)), ir])[:n]
    if er:
        for k in range(8):
            tt = predelay * 0.3 + rng.uniform(0.004, predelay + 0.05)
            i = int(tt * SR)
            if i < n: ir[i, k % 2] += rng.uniform(0.3, 0.8) * (1 if rng.random() > .5 else -1) * 6
    ir /= np.sqrt(np.sum(ir ** 2) / 2)
    return ir

def convolve(x, ir):
    """x (n,2) or (n,), ir (m,2) -> (n,2), truncated to n"""
    if x.ndim == 1: x = np.stack([x, x], -1)
    n = len(x)
    return np.stack([ss.fftconvolve(x[:, c], ir[:, c])[:n] for c in range(2)], -1)

def fade(x, fin, fout):
    x = x.copy(); n = len(x)
    a = int(fin * SR); b = int(fout * SR)
    if a: x[:a] *= (np.sin(np.linspace(0, np.pi / 2, a)) ** 2)[:, None] if x.ndim == 2 else np.sin(np.linspace(0, np.pi / 2, a)) ** 2
    if b: x[n - b:] *= (np.cos(np.linspace(0, np.pi / 2, b)) ** 2)[:, None] if x.ndim == 2 else np.cos(np.linspace(0, np.pi / 2, b)) ** 2
    return x

def place(buf, x, t):
    i = int(round(t * SR))
    if i < 0: x = x[-i:]; i = 0
    m = min(len(x), len(buf) - i)
    if m > 0: buf[i:i + m] += x[:m]

def paulstretch(x, stretch, win=0.4, rng=None):
    rng = rng or np.random.default_rng(0)
    if x.ndim == 1: x = x[:, None]
    N = int(win * SR) // 2 * 2; half = N // 2
    w = (1 - np.linspace(-1, 1, N) ** 2) ** 1.25
    nout = int(len(x) * stretch) + N
    out = np.zeros((nout, x.shape[1])); pos = 0.0; op = 0
    xp = np.concatenate([x, np.zeros((N, x.shape[1]))])
    while op + N <= nout and int(pos) + N <= len(xp):
        seg = xp[int(pos):int(pos) + N] * w[:, None]
        X = np.abs(np.fft.rfft(seg, axis=0))
        ph = np.exp(2j * np.pi * rng.random(X.shape))
        y = np.fft.irfft(X * ph, N, axis=0) * w[:, None]
        out[op:op + N] += y
        op += half; pos += half / stretch
    return out[:op] if op else out

def hpss(x, kh=31, kp=31, nfft=2048, hop=512):
    """returns harmonic, residual(percussive+noise) for mono/stereo"""
    if x.ndim == 1: x = x[:, None]
    H = []; P = []
    for c in range(x.shape[1]):
        f, t, Z = ss.stft(x[:, c], SR, nperseg=nfft, noverlap=nfft - hop)
        M = np.abs(Z)
        Mh = nd.median_filter(M, size=(1, kh)); Mp = nd.median_filter(M, size=(kp, 1))
        mh = Mh ** 2 / (Mh ** 2 + Mp ** 2 + 1e-20)
        _, h = ss.istft(Z * mh, SR, nperseg=nfft, noverlap=nfft - hop)
        _, p = ss.istft(Z * (1 - mh), SR, nperseg=nfft, noverlap=nfft - hop)
        H.append(h[:len(x)]); P.append(p[:len(x)])
    return np.stack(H, -1), np.stack(P, -1)

# ---------- measurement ----------
def kweight(x):
    b1 = [1.53512485958697, -2.69169618940638, 1.19839281085285]; a1 = [1, -1.69065929318241, 0.73248077421585]
    b2 = [1.0, -2.0, 1.0]; a2 = [1, -1.99004745483398, 0.99007225036621]
    return ss.lfilter(b2, a2, ss.lfilter(b1, a1, x, axis=0), axis=0)

def lufs_integrated(x):
    y = kweight(x); blk = int(0.4 * SR); hop = int(0.1 * SR)
    ms = np.array([np.sum(np.mean(y[i:i + blk] ** 2, 0)) for i in range(0, len(y) - blk + 1, hop)])
    l = -0.691 + 10 * np.log10(ms + 1e-20)
    g = ms[l > -70]; rel = -0.691 + 10 * np.log10(g.mean()) - 10
    g2 = ms[(l > -70) & (l > rel)]
    return -0.691 + 10 * np.log10(g2.mean())

def short_term(x, step=0.5, win=3.0):
    y = kweight(x); blk = int(win * SR); hop = int(step * SR); out = []
    for i in range(0, len(y), hop):
        seg = y[max(0, i - blk // 2):i + blk // 2]
        out.append(-0.691 + 10 * np.log10(np.sum(np.mean(seg ** 2, 0)) + 1e-20))
    return np.array(out)

def true_peak_db(x):
    up = ss.resample_poly(x, 4, 1, axis=0)
    return 20 * np.log10(np.abs(up).max() + 1e-20)
