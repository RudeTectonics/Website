# v3: a physical model of a bowed string (digital waveguide + hyperbolic bow friction, stick-slip) and a violin-family
# body made of many decaying modes. Used for the extended techniques the sample set does not contain (sul ponticello
# tremolo, glissando clusters, overpressure scratch, col legno, flautando harmonics) and as a layer under the samples.
#
# Model (after McIntyre, Schumacher & Woodhouse 1983 and J. O. Smith's waveguide formulation):
#   the string is two velocity-wave delay loops either side of the bow: bow->bridge->bow (beta*P samples) and
#   bow->nut/finger->bow ((1-beta)*P samples), each closed by an inverting, slightly lossy low-pass reflection.
#   At the bow, the incoming velocities give the string velocity v_h; the bow (velocity vb, normal force fb) either
#   sticks (|vb - v_h| small enough for static friction) or slips with a hyperbolic friction curve
#   mu = mu_d + (mu_s - mu_d) * v0 / (v0 + |dv|); the slip equation is solved exactly (a quadratic). The friction force
#   is injected into both loops. Rosin/bow-hair noise perturbs the force and the bow velocity.
# Everything runs at 4x the output rate (192 kHz) so that very short bow-to-bridge loops (ponticello) are resolved.
import numpy as np, scipy.signal as ss
from numba import njit

SR = 48000
OS = 4
SRI = SR * OS


@njit(cache=True)
def _bowed(P, beta, vb, fb, noise, mus, mud, v0, gb, gn, cb, cn):
    """P: loop period in samples (array, time-varying), beta: bow position from the bridge (array, 0..1),
    vb: bow velocity (array, signed), fb: normalised bow force (array, >=0), noise: (n,2) unit noise.
    gb/gn: reflection gains, cb/cn: one-pole low-pass coefficients of the bridge / nut reflections.
    Returns the velocity wave arriving at the bridge (n,) and the friction force at the bow (n,)."""
    n = len(P)
    M = 8192
    lb = np.zeros(M)        # bow -> bridge -> bow loop (round trip)
    ln = np.zeros(M)        # bow -> nut -> bow loop
    wb = 0; wn = 0
    sb = 0.0; sn = 0.0      # reflection filter states
    outb = np.zeros(n); force = np.zeros(n)
    stick = True
    for i in range(n):
        db = beta[i] * P[i]; dn = (1.0 - beta[i]) * P[i]
        if db < 2.0: db = 2.0
        # Lagrange-3 fractional read
        vals = np.zeros(2)
        for k in range(2):
            d = db if k == 0 else dn
            buf = lb if k == 0 else ln
            w = wb if k == 0 else wn
            di = int(d); fr = d - di
            # points at delays di-1, di, di+1, di+2
            x0 = buf[(w - di + 1) % M]; x1 = buf[(w - di) % M]; x2 = buf[(w - di - 1) % M]; x3 = buf[(w - di - 2) % M]
            # Lagrange interpolation at position fr (between x1 and x2), nodes at -1,0,1,2
            c0 = -fr * (fr - 1.0) * (fr - 2.0) / 6.0
            c1 = (fr + 1.0) * (fr - 1.0) * (fr - 2.0) / 2.0
            c2 = -(fr + 1.0) * fr * (fr - 2.0) / 2.0
            c3 = (fr + 1.0) * fr * (fr - 1.0) / 6.0
            vals[k] = c0 * x0 + c1 * x1 + c2 * x2 + c3 * x3
        arr_b = vals[0]; arr_n = vals[1]          # waves that have travelled to the end and back (not yet reflected)
        # reflections: inverting, lossy low-pass
        sb = (1.0 - cb) * arr_b + cb * sb
        sn = (1.0 - cn) * arr_n + cn * sn
        in_b = -gb * sb                            # wave arriving at the bow from the bridge side
        in_n = -gn * sn                            # ... from the nut side
        outb[i] = arr_b
        vh = in_b + in_n
        f = fb[i] * (1.0 + 0.25 * noise[i, 0])     # bow-hair / rosin irregularity
        if f < 0.0: f = 0.0
        v = vb[i] * (1.0 + 0.02 * noise[i, 1])
        dvh = v - vh
        A = abs(dvh)
        # stick test (normalised impedance: force/(2Z) units)
        if A <= mus * f:
            F = dvh                                # stick: the string moves with the bow
            stick = True
        else:
            # slip: u^2 + u (v0 - C) + v0 (f (mus - mud) - C) = 0, C = A - f mud
            C = A - f * mud
            bq = v0 - C
            cq = v0 * (f * (mus - mud) - C)
            disc = bq * bq - 4.0 * cq
            if disc < 0.0:
                F = dvh
                stick = True
            else:
                u = (-bq + np.sqrt(disc)) / 2.0
                if u < 0.0: u = 0.0
                s = 1.0 if dvh > 0 else -1.0
                F = s * (A - u)
                stick = False
        force[i] = F
        lb[wb] = in_n + F; ln[wn] = in_b + F
        wb = (wb + 1) % M; wn = (wn + 1) % M
    return outb, force


@njit(cache=True)
def _struck(P, exc, g, c):
    """a lightly damped single-loop string excited by an external velocity signal (col legno, harmonics' halo)"""
    n = len(P); M = 8192; buf = np.zeros(M); w = 0; s = 0.0; out = np.zeros(n)
    for i in range(n):
        d = P[i]; di = int(d); fr = d - di
        a = buf[(w - di) % M]; b = buf[(w - di - 1) % M]
        x = a + fr * (b - a)
        s = (1.0 - c) * x + c * s
        y = -g * s + exc[i]
        buf[w] = y; out[i] = x; w = (w + 1) % M
    return out


def ctrl(points, n_out, t0=0.0):
    """piecewise-linear control at the internal rate from [(t, v), ...] (seconds relative to note start)"""
    t = t0 + np.arange(n_out) / SRI
    ts = np.array([p[0] for p in points]); vs = np.array([p[1] for p in points], float)
    return np.interp(t, ts, vs)


def smooth_rand(n, rate, rng):
    k = max(4, int(n * rate / SRI) + 4)
    from scipy.interpolate import CubicSpline
    return CubicSpline(np.linspace(0, n - 1, k), rng.standard_normal(k))(np.arange(n))


def bowed_string(f0, dur, rng, vb=None, fb=None, beta=None, vib_rate=5.8, vib_depth=0.0, vib_delay=0.25,
                 pitch_curve=None, mus=0.8, mud=0.3, v0=0.1, gb=0.985, gn=0.995, cb=0.25, cn=0.05, noise_amt=1.0):
    """Render one bowed note at the output rate. f0 in Hz; vb, fb, beta: arrays at the INTERNAL rate or scalars;
    pitch_curve: optional multiplier array at the internal rate (glissandi). Returns bridge velocity wave (mono, SR)."""
    n = int(dur * SRI)
    t = np.arange(n) / SRI
    def arr(v, default):
        if v is None: v = default
        return np.full(n, float(v)) if np.ndim(v) == 0 else np.asarray(v, float)[:n]
    vb = arr(vb, 0.2); fb = arr(fb, 0.5); beta = arr(beta, 0.12)
    # vibrato: rate and depth wander a little, depth fades in after the onset like a player's
    rate = vib_rate * (1 + 0.06 * smooth_rand(n, 1.5, rng))
    ph = 2 * np.pi * np.cumsum(rate) / SRI + rng.uniform(0, 2 * np.pi)
    dep = vib_depth * np.clip((t - vib_delay) / 0.35, 0, 1) * (1 + 0.15 * smooth_rand(n, 1.0, rng))
    pitch = (2 ** (dep * np.sin(ph) / 12)) * (1 + 0.0007 * smooth_rand(n, 3.0, rng))
    if pitch_curve is not None: pitch = pitch * np.asarray(pitch_curve)[:n]
    # the reflection filters delay the loop by roughly c/(1-c) samples each: compensate so the pitch is right
    P = SRI / (f0 * pitch) - (cb / (1 - cb) + cn / (1 - cn)) - 1.0
    nz = rng.standard_normal((n, 2))
    nz[:, 0] = ss.lfilter([1.0], [1, -0.6], nz[:, 0]) * 0.8 * noise_amt
    nz[:, 1] = ss.lfilter([0.002], [1, -0.998], nz[:, 1]) * 8 * noise_amt
    outb, F = _bowed(P, beta, vb, fb, nz, mus, mud, v0, gb, gn, cb, cn)
    y = ss.resample_poly(outb, 1, OS)
    return y


def struck_string(f0, dur, rng, exc_len=0.0006, g=0.993, c=0.35):
    n = int(dur * SRI)
    exc = np.zeros(n); m = int(exc_len * SRI)
    exc[:m] = np.hanning(m) * (1 + 0.3 * rng.standard_normal(m))
    P = np.full(n, SRI / f0 - c / (1 - c) - 0.5)
    return ss.resample_poly(_struck(P, exc, g, c), 1, OS)


# ------------------------------------------------------------------ bodies
BODY_PRESETS = {
    # (A0 air mode, main corpus modes, bridge-hill centre, overall top roll-off) per instrument family
    'violin': dict(a0=275, b1=(470, 545), cbr=405, hill=2400, top=5200, lo=180),
    'viola': dict(a0=230, b1=(380, 440), cbr=330, hill=1900, top=4200, lo=130),
    'cello': dict(a0=100, b1=(185, 220), cbr=150, hill=1100, top=3200, lo=60),
    'bass': dict(a0=60, b1=(105, 130), cbr=90, hill=700, top=2200, lo=35),
}


# Calibration (v3_calibrate.py): the model, rendered through body_ir at the pitches of the VSCO 2 CE recordings, was
# compared with those recordings' long-term spectra (solo violin arco f; viola, cello section sustains; solo double
# bass). The smoothed differences (dB at 1/3-octave centres 100 Hz * 2**(k/3), k = 0..21) are applied as a
# minimum-phase correction, so the model's average spectral envelope follows the real instruments'.
BODY_CORR = {
    'violin': [-0.2, -1.5, -5.9, -7.6, -7.2, -6.1, -6.1, -3.2, -1.5, 0.2, 1.7, 0.2, -1.0, -0.8, 0.6, 3.4, 7.4, 9.1, 8.0, 6.0, 6.9, 10.3],
    'viola': [-2.4, -3.3, -5.0, -6.7, -6.0, -3.3, -1.2, 0.4, 1.0, 0.5, -0.3, -1.0, -2.3, -1.6, 0.3, 1.5, 1.9, 2.2, 1.1, 0.3, 3.3, 7.6],
    'cello': [-2.0, -0.1, 0.0, -1.6, -0.2, 2.2, 2.2, 1.3, 2.8, 2.7, -0.1, -1.5, -0.0, 1.4, 1.5, 0.1, -2.3, -4.2, -5.0, -3.1, 0.4, 2.0],
    'bass': [5.5, 3.9, 3.1, 3.5, 3.2, 2.0, 1.8, 0.8, -2.4, -4.6, -1.7, 1.3, -0.8, -5.4, -6.5, -6.5, -6.5, -6.5, -6.5, -3.3, 1.1, 4.1],
}


def minphase_from_db(fc, db, nfft=8192):
    """minimum-phase FIR whose magnitude follows db at centre frequencies fc (log-interpolated)"""
    f = np.fft.rfftfreq(nfft, 1 / SR); f[0] = f[1]
    g = np.interp(np.log2(f), np.log2(fc), db)
    logmag = np.log(10 ** (g / 20))
    full = np.concatenate([logmag, logmag[-2:0:-1]])
    cep = np.fft.ifft(full).real
    w = np.zeros(nfft); w[0] = 1; w[1:nfft // 2] = 2; w[nfft // 2] = 1
    h = np.fft.ifft(np.exp(np.fft.fft(cep * w))).real
    return h[:nfft // 2] * np.hanning(nfft)[nfft // 2:]


def body_ir(kind, rng, length=0.12, calibrated=True):
    """A violin-family body as a sum of decaying modes: a few strong signature modes (A0 air, CBR, B1-/B1+), then a
    dense, statistically placed modal field whose average follows a smooth envelope with a 'bridge hill'. The jagged
    response this gives (peaks and notches a few semitones apart) is what makes vibrato shimmer in a real instrument."""
    p = BODY_PRESETS[kind]
    n = int(length * SR); t = np.arange(n) / SR
    ir = np.zeros(n)
    def mode(f, q, a):
        return a * np.exp(-np.pi * f / q * t) * np.sin(2 * np.pi * f * t + rng.uniform(0, 2 * np.pi))
    ir += mode(p['a0'], 18, 1.0) + mode(p['cbr'], 25, 0.5) + mode(p['b1'][0], 30, 1.3) + mode(p['b1'][1], 32, 1.2)
    # statistical modal field: density grows ~ linearly with frequency
    f = p['b1'][1] * 1.08
    while f < 14000:
        env = (1 / np.sqrt(1 + (f / p['top']) ** 4)) * (1 + 1.2 * np.exp(-0.5 * (np.log2(f / p['hill']) / 0.45) ** 2))
        env *= 1 / np.sqrt(1 + (p['lo'] * 3 / f) ** 2)
        a = env * rng.rayleigh(0.55) * 0.9
        q = rng.uniform(28, 55) * (1 + f / 4000)
        ir += mode(f, q, a)
        f *= 2 ** (rng.uniform(0.25, 1.0) * 120 / (f + 600) + 0.012)
    if calibrated:
        fc = [100 * 2 ** (k / 3) for k in range(22)]
        ir = ss.fftconvolve(ir, minphase_from_db(fc, BODY_CORR[kind]))[:n]
    ir /= np.sqrt(np.sum(ir ** 2))
    return ir


def body(x, ir):
    return ss.fftconvolve(x, ir)[:len(x)]


# ------------------------------------------------------------------ techniques built on the model
def tremolo_bow(n, rate, rng, smooth=0.006):
    """bow velocity sign for a measured/unmeasured tremolo: alternating strokes with irregular lengths, smoothed
    reversals, and slightly heavier down-bows"""
    t = 0.0; out = np.zeros(n); i = 0; s = 1.0
    while i < n:
        L = int(SRI / rate * rng.uniform(0.85, 1.15))          # one stroke per 1/rate s (rate = strokes per second)
        out[i:i + L] = s * (1.08 if s > 0 else 0.94)
        i += L; s = -s
    k = int(smooth * SRI)
    return np.convolve(out, np.hanning(k) / np.hanning(k).sum(), 'same')


def pont_trem(f0, dur, rng, dyn, rate=13.0, beta=0.032, ir=None, force=0.55, vib_depth=0.05, pitch_curve=None):
    """sul ponticello tremolo: short bow-bridge distance, light-to-moderate force, fast alternating strokes.
    dyn: dynamic envelope (array at the internal rate, 0..1)."""
    n = int(dur * SRI)
    d = np.asarray(dyn)[:n]
    sgn = tremolo_bow(n, rate, rng)
    vb = 0.05 + 0.22 * d
    vb = vb * sgn
    fb = force * (0.35 + 0.65 * d)
    bt = np.full(n, beta) * (1 + 0.08 * smooth_rand(n, 0.7, rng))
    y = bowed_string(f0, dur, rng, vb=vb, fb=fb, beta=bt, vib_depth=vib_depth, pitch_curve=pitch_curve, noise_amt=1.3)
    # each bow change briefly drops the amplitude (the string is re-captured): makes the strokes audible
    rev = np.abs(np.diff(np.sign(sgn), prepend=sgn[0])) > 0
    imp = np.convolve(rev.astype(float), np.hanning(int(0.022 * SRI)), 'same')
    stroke = np.clip(1 - 0.7 * imp / (imp.max() + 1e-9), 0.25, 1)
    y = y * ss.resample_poly(stroke, 1, OS)[:len(y)] * ss.resample_poly(np.asarray(d, float) ** 1.2, 1, OS)[:len(y)]
    if ir is not None: y = body(y, ir)
    return y


def scratch(f0, dur, rng, ir=None, beta=0.09, force=3.0, vel=0.45):
    """overpressure ('scratch tone'): bow force far above Schelleng's maximum - the Helmholtz motion breaks into a
    raucous, aperiodic crunch. Used, short, inside the sforzando accents."""
    n = int(dur * SRI)
    t = np.arange(n) / SRI
    vb = vel * np.minimum(1, t / 0.006) * np.exp(-t / (dur * 0.6))
    fb = force * np.exp(-t / (dur * 0.5)) + 0.4
    y = bowed_string(f0, dur, rng, vb=vb, fb=fb, beta=beta, noise_amt=2.0, mus=0.9, mud=0.25)
    if ir is not None: y = body(y, ir)
    return y


def col_legno(f0, rng, ir=None, dur=0.35):
    """col legno battuto: the wood of the bow strikes the string - a short pitched tick with a dry knock"""
    y = struck_string(f0, dur, rng, exc_len=0.00035, g=0.975, c=0.45)
    n = len(y); t = np.arange(n) / SR
    knock = ss.sosfilt(ss.butter(2, [900, 5000], 'band', fs=SR, output='sos'), rng.standard_normal(n)) * np.exp(-t / 0.004)
    y = y * np.exp(-t / 0.09) + 0.9 * knock * np.abs(y).max()
    if ir is not None: y = body(y, ir)
    return y


def flageolet(f, dur, rng, amp_env, vib=0.0):
    """a natural harmonic (flautando, very light bow): an almost pure partial with a faint octave, slow amplitude
    irregularity and breathy bow-hair noise centred on it. amp_env at the OUTPUT rate."""
    n = int(dur * SR); t = np.arange(n) / SR
    from scipy.interpolate import CubicSpline
    k = max(4, int(dur * 3) + 4)
    wob = CubicSpline(np.linspace(0, n - 1, k), rng.standard_normal(k))(np.arange(n))
    fr = f * (1 + 0.0006 * wob + vib * np.sin(2 * np.pi * 5.2 * t))
    ph = 2 * np.pi * np.cumsum(fr) / SR
    tone = np.sin(ph) + 0.06 * np.sin(2 * ph + 0.3) + 0.025 * np.sin(3 * ph + 1.1)
    k2 = max(4, int(dur * 7) + 4)
    am = 1 + 0.08 * CubicSpline(np.linspace(0, n - 1, k2), rng.standard_normal(k2))(np.arange(n))
    nz = rng.standard_normal(n)
    b, a = ss.iirpeak(f, 6, fs=SR)
    hiss = ss.lfilter(b, a, nz) * 0.10 + ss.sosfilt(ss.butter(2, [2500, 9000], 'band', fs=SR, output='sos'), nz) * 0.03
    return (tone * am + hiss) * np.asarray(amp_env)[:n]
