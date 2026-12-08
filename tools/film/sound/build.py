# PARALLAX soundscape builder. Everything synthesised at 48 kHz; source material only as Foley/texture.
import json, numpy as np
from dsp import *
W = '/tmp/claude-0/s/794546843775/scratchpad/px/sound/work/'
EDL = json.load(open('/tmp/claude-0/s/794546843775/scratchpad/px/edit/edl.json'))
shots = {s['id']: s for s in EDL['shots']}
FILM = 40.0; LOOP = 24.0; XF = 3.0
TT = 72.0                      # generate past the film so the garden can continue into the loop
N = int(TT * SR); NF = int(FILM * SR)
t = tvec(N)
rng = np.random.default_rng(20261208)
H = np.load(W + 'hpss.npz'); SRC = {k: H[k].astype(float) for k in H.files}
raw = {'op': load(W + 'op.wav'), 'v1': load(W + 'v1.wav'), 'co': load(W + 'co.wav')}
SRCNAME = {'opening (15 s)': 'op', 'video_1.mov': 'v1', 'continuation (15 s)': 'co'}
STEADY = 36.5                  # from here on every garden/bed control is constant (or 24 s periodic)

def q24(f): return round(f * 24) / 24.0          # frequencies on a 1/24 Hz grid -> bed is exactly 24 s periodic
def lfo(k, ph=0.0): return np.sin(2 * np.pi * (k / 24.0) * t + ph)   # 24 s periodic LFOs

stems = {k: np.zeros((N, 2)) for k in ['bed', 'foley', 'fx', 'amb', 'garden']}
sends_hall = np.zeros((N, 2)); sends_canopy = np.zeros((N, 2)); sends_long = np.zeros((N, 2))

# ---------------------------------------------------------------- BED (additive, tuned to the opening drone: Eb major / C minor colour)
NOTE = lambda n: 440.0 * 2 ** ((n - 69) / 12)
Eb1, Eb2, Bb2, Eb3, G3, Bb3, C4, D4, Eb4, F4, G4, Bb4, C5, D5, F5, G5, Bb5, D6, F6, G6, Bb6, D7, Eb7 = [NOTE(n) for n in
    [27, 39, 46, 51, 55, 58, 60, 62, 63, 65, 67, 70, 72, 74, 77, 79, 82, 86, 89, 91, 94, 98, 99]]
CUT = env([(0, 170), (6, 260), (12, 420), (15.9, 650), (19, 900), (23.2, 1300), (25.2, 2300), (25.6, 800), (28.4, 950),
           (30.5, 1900), (34.5, 1500), (STEADY, 430)], N)

def saw_voice(f, amp, detunes=(-2, 0, 3), pans=(-0.55, 0.05, 0.6), nh=28, cutoff=CUT, res=1.0):
    out = np.zeros((N, 2)); dec = 480
    cut_d = cutoff[::dec]
    for d, p in zip(detunes, pans):
        fd = q24(f) + d / 24.0
        mono = np.zeros(N)
        for k in range(1, nh + 1):
            fk = k * fd
            if fk > 16000: break
            g = (1.0 / k) / np.sqrt(1 + (fk / cut_d) ** 4)
            if g.max() < 1e-4: continue
            g = np.interp(np.arange(N), np.arange(0, N, dec)[:len(g)], g)
            mono += g * np.sin(2 * np.pi * fk * t + rng.uniform(0, 2 * np.pi))
        out += pan(mono, p)
    return out * amp[:, None] / len(detunes)

def sine_voice(f, amp, detune=1, pans=(-0.4, 0.4), twinkle=None):
    out = np.zeros((N, 2))
    for i, p in enumerate(pans):
        fd = q24(f) + [-(detune // 2), detune - detune // 2][i % 2] / 24.0
        y = np.sin(2 * np.pi * fd * t + rng.uniform(0, 2 * np.pi))
        if twinkle is not None: y *= twinkle[i]
        out += pan(y, p)
    return out * amp[:, None] / len(pans)

bed = np.zeros((N, 2))
A = lambda pts: env(pts, N)
dB = lambda v: 10 ** (v / 20)
GBED = dB(A([(0, -15), (7, -15.5), (9.5, -18), (12.5, -19.5), (14.5, -18.5), (16, -16.5), (25, -15.5), (28, -15), (STEADY, -14)]))[:, None]
GFOL = dB(15); GFX = dB(10); GAMB = dB(9); GGAR = dB(2.5)
# sub foundation
sub_amp = A([(0, 0), (1.6, 0.30), (7, 0.36), (15.9, 0.42), (25.0, 0.48), (25.6, 0.34), (28.6, 0.36), (30, 0.5), (34, 0.42), (STEADY, 0.24)])
bed += sine_voice(Eb1, sub_amp, detune=1) * 1.0
bed += sine_voice(Eb2, sub_amp * 0.8, detune=2)
# low saws Eb2 / Bb2 (filtered, beating)
low_amp = A([(0, 0), (0.4, 0), (2.5, 0.55), (7, 0.6), (15, 0.8), (24.8, 1.0), (25.6, 0.55), (28.6, 0.65), (31, 0.95), (35, 0.8), (STEADY, 0.42)])
bed += saw_voice(Eb2, low_amp) + saw_voice(Bb2, low_amp * 0.7, detunes=(-3, 1, 2))
# mid saws Eb3 / G3 / Bb3
mid_amp = A([(0, 0), (3, 0.0), (6, 0.22), (11, 0.35), (16, 0.5), (24.8, 0.8), (25.6, 0.35), (28.6, 0.45), (31, 0.7), (35, 0.55), (STEADY, 0.16)])
bed += saw_voice(Eb3, mid_amp * 0.8) + saw_voice(G3, mid_amp * 0.75, detunes=(-1, 2, 4)) + saw_voice(Bb3, mid_amp * 0.6, detunes=(-4, -1, 2))
# C4: the minor shadow of Act I/II (the opening drone carries C)
c_amp = A([(0, 0), (3, 0), (6, 0.10), (12, 0.16), (16.5, 0.08), (19, 0)])
bed += sine_voice(C4, c_amp, detune=2) + sine_voice(C4 * 2, c_amp * 0.3, detune=3)
# Act II tension: a high Bb creeping in, released into the ignition
ten_amp = A([(0, 0), (8.5, 0), (14.6, 0.09), (15.4, 0.06), (16.5, 0.10), (18.8, 0.04), (20, 0)])
bed += sine_voice(Bb4, ten_amp, detune=3) + sine_voice(F5, ten_amp * 0.5, detune=4)
# Act III rising harmonic content: D and F (maj7 / 9)
df_amp = A([(0, 0), (16.0, 0), (19.5, 0.10), (23.2, 0.16), (25.1, 0.22), (25.6, 0.08), (29, 0.14), (34.5, 0.12), (STEADY, 0.035)])
bed += sine_voice(D4, df_amp, detune=2) + sine_voice(F4, df_amp * A([(0, 1), (33, 1), (STEADY, 0)]), detune=3)
bed += sine_voice(D5, df_amp * 0.5, detune=3)
# Act IV opening: C5 / G4 / F5 / Eb4 widen the chord (Eb6/9) and stereo
open_amp = A([(0, 0), (28.4, 0), (31, 0.12), (34.6, 0.10), (STEADY, 0.0)])
for f, w in [(C5, 1.0), (G4, 0.9), (F5, 0.6), (Eb4, 0.8)]:
    bed += sine_voice(f, open_amp * w, detune=3, pans=(-0.8, 0.8))
# garden trace (Act V, steady): Bb3/G4 faint sines
trace_amp = A([(0, 0), (33.5, 0), (STEADY, 0.05)])
bed += sine_voice(G4, trace_amp, detune=1, pans=(-0.3, 0.5), twinkle=[0.75 + 0.25 * lfo(1), 0.75 + 0.25 * lfo(2, 1.0)])
bed += sine_voice(Bb3, trace_amp * 0.8, detune=2, pans=(0.4, -0.5))
bed *= GBED
stems['bed'] += bed
sends_hall += bed * A([(0, 0.35), (16, 0.35), (STEADY, 0.0)])[:, None]
sends_canopy_bed = bed * A([(0, 0.0), (33, 0.0), (STEADY, 0.35)])[:, None]

# shimmer: high partials twinkling (Act III), slow periodic twinkles
shim_amp = A([(0, 0), (14.6, 0), (16.2, 0.045), (18.8, 0.06), (23.2, 0.09), (25.2, 0.16), (26.0, 0.03), (28.8, 0.05), (33, 0.04), (35.8, 0.012), (STEADY, 0.0)])
shim = np.zeros((N, 2))
for i, f in enumerate([G5, Bb5, D6, F6, G6, Bb6, D7, Eb7]):
    tw = [np.clip(0.5 + 0.5 * lfo(3 + (i * 5 + j * 3) % 11, rng.uniform(0, 6.28)), 0, 1) ** 2 for j in range(2)]
    shim += sine_voice(f, shim_amp * (0.8 ** i), detune=2, pans=(rng.uniform(-1, 0), rng.uniform(0, 1)), twinkle=tw)
shim *= GBED
stems['bed'] += shim; sends_long += shim * 0.9

# ---------------------------------------------------------------- SOURCE TEXTURES (paulstretched, so nothing restarts)
def ps_place(src, a, b, stretch, t0, fin, fout, gain, hp=80, lp=9000, seed=1):
    x = src[int(a * SR):int(b * SR)]
    y = paulstretch(x, stretch, win=0.5, rng=np.random.default_rng(seed))
    y = filt(sos_lp(lp, 4), filt(sos_hp(hp, 2), y))
    y = fade(y, fin, fout) / (np.sqrt(np.mean(y ** 2)) + 1e-12)
    out = np.zeros((N, 2)); place(out, y * gain, t0); return out
# the opening film's own harmonic drone, smeared x2.6 -> sound arrives in darkness, carries Act I/II
tex1 = ps_place(SRC['op_h'], 0.0, 5.4, 2.6, 0.0, 2.2, 4.0, 0.030, seed=2)
# the opening's shimmer (11.5-15 s), smeared x3 -> Act III airy resonance
tex2 = ps_place(raw['op'], 11.5, 15.0, 3.0, 16.3, 1.5, 3.5, 0.022, hp=300, lp=11000, seed=3)
# continuation music bed 7.8-10.6 s (Eb), smeared x3.2 -> warm Act IV harmonic wash, no rhythm, no restart
tex3 = ps_place(SRC['co_h'], 7.8, 10.6, 3.2, 27.9, 2.5, 3.5, 0.020, hp=110, lp=8000, seed=4)
tex1 *= GBED; tex2 *= GBED; tex3 *= GBED
stems['bed'] += tex1 + tex2 + tex3
sends_hall += tex1 * 0.3; sends_long += tex2 * 0.5 + tex3 * 0.3

# ---------------------------------------------------------------- AMBIENCES
# Act I/II room tone of the concrete hall: deep, resonant
rt = colored(N, -6, rng, 2); rt = filt(sos_lp(220, 2), rt)
for fm in [41.0, 58.5, 87.0, 123.0]:
    b, a = ss.iirpeak(fm, 6, fs=SR); rt += 1.4 * ss.lfilter(b, a, rt, axis=0)
rt /= np.sqrt(np.mean(rt ** 2))
room_amp = A([(0, 0), (1.4, 0.11), (7, 0.12), (14.8, 0.10), (16.2, 0.04), (18.0, 0)]) * GAMB
stems['amb'] += rt * room_amp[:, None]
# distant city air through glass (Act I/II), with the swell when the city is reflected in his glasses (S09)
ca = filt(sos_bp(160, 1600, 2), colored(N, -3, rng, 2))
ca *= (0.75 + 0.25 * smooth_noise(N, 0.25, rng) * 0.6)[:, None]
s09 = shots['S09']['t0']; s10 = shots['S10']['t0']
city_amp = A([(0, 0), (0.6, 0.0), (2.2, 0.0045), (7, 0.005), (14.4, 0.0042), (s09 + 0.35, 0.010), (s10, 0.006), (16.4, 0.002), (17.5, 0)]) * 4 * GAMB
stems['amb'] += ca * city_amp[:, None]; sends_hall += ca * city_amp[:, None] * 0.6
# air: full-band 48k "air" so nothing sounds band-limited; moves in Act III
air = filt(sos_hp(7000, 2), colored(N, -2, rng, 2))
air_amp = A([(0, 0), (1.5, 0.0018), (7, 0.0022), (15.9, 0.0040), (19, 0.0090), (23.2, 0.0130), (25.3, 0.0200), (26.4, 0.0060),
             (28.8, 0.0050), (34, 0.0040), (STEADY, 0.0022)]) * GGAR
mov = A([(0, 0), (16, 0), (19, 0.7), (25.4, 0.7), (28.8, 0.2), (STEADY, 0)]) * np.sin(2 * np.pi * 0.23 * t)
stems['garden'] += np.stack([air[:, 0] * (1 - 0.6 * mov), air[:, 1] * (1 + 0.6 * mov)], -1) * air_amp[:, None]

# ocean (Act IV), receding to a faint distant wash in Act V
def ocean(seed):
    r = np.random.default_rng(seed)
    body = filt(sos_lp(1400, 2), colored(N, -4, r, 2))
    hiss = filt(sos_bp(1800, 16000, 2), colored(N, -1, r, 2))
    wave = np.clip(0.5 + 0.5 * np.sin(2 * np.pi * t / 7.3 + 0.4) + 0.25 * smooth_noise(N, 0.2, r), 0.05, 1.3) ** 1.5
    wave2 = np.roll(wave, int(0.6 * SR))
    return body * (0.45 + 0.55 * wave)[:, None] + 0.55 * hiss * (0.2 + 0.8 * wave2 ** 2)[:, None]
oc = ocean(7)
oc_amp = A([(0, 0), (27.9, 0), (29.7, 0.024), (33.5, 0.022), (35.2, 0.016), (STEADY, 0.0055)]) * GAMB
stems['amb'] += oc * oc_amp[:, None] * A([(0, 1), (35.5, 1), (STEADY, 1)])[:, None]
# wind (Act IV open air, a little in the garden)
def wind(seed, centers=(260, 480, 820, 1400, 2300)):
    r = np.random.default_rng(seed)
    base = colored(N, -3, r, 2); gust = smooth_noise(N, 0.15, r); pos = smooth_noise(N, 0.08, r)
    out = np.zeros((N, 2))
    for i, c in enumerate(centers):
        wgt = np.exp(-((i - (2 + 1.6 * pos)) ** 2) / 1.5)
        out += filt(sos_bp(c / 1.25, c * 1.25, 2), base) * wgt[:, None]
    g = np.clip(0.55 + 0.35 * gust, 0.15, 1.2)
    return out * g[:, None] / np.sqrt(np.mean(out ** 2))
wd = wind(11)
wd_amp = A([(0, 0), (28.2, 0), (29.8, 0.010), (34.5, 0.011), (STEADY, 0.0045)]) * GAMB
stems['amb'] += wd * wd_amp[:, None]
# tower fins whistle (S22)
fins = np.zeros((N, 2))
for fc_, g_ in [(1180, 1.0), (1770, 0.6), (2350, 0.3)]:
    fins += filt(ss.butter(2, [fc_ * 0.985, fc_ * 1.015], 'band', fs=SR, output='sos'), colored(N, 0, rng, 2)) * g_
s22 = shots['S22']['t0']
fins *= A([(0, 0), (s22 - 0.25, 0), (s22 + 0.35, 0.0045), (s22 + 0.8, 0.002), (s22 + 1.4, 0)])[:, None]
fins *= GAMB
stems['amb'] += fins; sends_hall += fins * 0.5

# ---------------------------------------------------------------- GARDEN (Act V and the loop): water trickle, leaves, little wind
def bubbles(seed, rate_ctl, base_rate=45.0):
    r = np.random.default_rng(seed); out = np.zeros((N, 2))
    tt = 0.0
    while tt < TT - 0.2:
        i = int(tt * SR); rate = base_rate * max(rate_ctl[i], 0.02)
        tt += r.exponential(1.0 / rate)
        f0 = np.exp(r.uniform(np.log(550), np.log(3600)))
        d = 0.043 * f0 + 0.0014 * f0 ** 1.5
        L = min(int(6 / d * SR), int(0.12 * SR)); tl = np.arange(L) / SR
        f = f0 * (1 + 0.12 * d * tl)
        y = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-d * tl) * np.minimum(1, tl / 0.0008)
        a = (f0 / 1000.0) ** -1.0 * np.exp(r.normal(0, 0.6)) * 0.35
        place(out, pan(y * a, r.uniform(-0.6, 0.6)), tt)
    return out
r_ = np.random.default_rng(21)
trickle_ctl = np.clip(0.8 + 0.5 * smooth_noise(N, 0.6, r_) + 0.3 * smooth_noise(N, 3.0, r_), 0.1, 2.0)
wt = bubbles(22, trickle_ctl)
stream = filt(sos_bp(350, 4500, 2), colored(N, -1, r_, 2)) * (0.5 + 0.5 * np.clip(trickle_ctl, 0, 1.5))[:, None] * 0.05
lap = filt(sos_lp(500, 2), colored(N, -3, r_, 2)) * (0.6 + 0.4 * np.sin(2 * np.pi * t / 4.1))[:, None] * 0.12
water = wt * 0.06 + stream * 0.5 + lap * 0.02
water_amp = A([(0, 0), (35.0, 0), (STEADY, 1.0)]) * GGAR
stems['garden'] += water * water_amp[:, None]; sends_canopy += water * water_amp[:, None] * 0.6

def leaves(seed, gust):
    r = np.random.default_rng(seed); out = np.zeros((N, 2))
    for c in range(2):
        rate = 60 + 500 * np.clip(gust, 0, 1.5) ** 2
        imp = (r.random(N) < rate / SR) * r.lognormal(0, 0.7, N)
        k = np.exp(-np.arange(int(0.012 * SR)) / (0.0035 * SR))
        e = ss.fftconvolve(imp, k)[:N]
        nz = r.standard_normal(N) * e
        out[:, c] = filt(sos_bp(1400, 14000, 2), nz) + 0.3 * filt(sos_hp(14000, 2), nz)
    return out / np.sqrt(np.mean(out ** 2))
r_ = np.random.default_rng(31)
gust = np.clip(0.45 + 0.35 * smooth_noise(N, 0.12, r_) + 0.15 * smooth_noise(N, 0.5, r_), 0.05, 1.4)
lv = leaves(32, gust)
s24 = shots['S24']['t0']; s25 = shots['S25']['t0']
lv_amp = A([(0, 0), (s24 - 0.3, 0), (s24 + 0.5, 0.010), (s25 + 0.2, 0.006), (STEADY, 0.0045)]) * GGAR
stems['garden'] += lv * lv_amp[:, None]; sends_canopy += lv * lv_amp[:, None] * 0.3
gw = wind(41, centers=(200, 350, 600, 950, 1500)) * gust[:, None] ** 0.7
gw_amp = A([(0, 0), (34.0, 0), (STEADY, 0.0035)]) * GGAR
stems['garden'] += gw * gw_amp[:, None]

# ---------------------------------------------------------------- FOLEY: pencil, synced to picture from the source films
def bwe(x):
    """bandwidth extension above the sources' 16 kHz limit: envelope of 9-15 kHz drives 15-21 kHz noise"""
    band = filt(sos_bp(9000, 15000, 2), x)
    e = filt(sos_lp(150, 1), np.abs(band))
    nz = filt(sos_hp(15200, 4), np.random.default_rng(5).standard_normal(x.shape))
    return x + e * nz * 0.9

def expander(x, thr_db=-62, ratio=2.0):
    e = filt(sos_lp(30, 1), np.abs(x).max(1)) + 1e-9
    lv = 20 * np.log10(e); g = np.where(lv < thr_db, (lv - thr_db) * (ratio - 1), 0)
    return x * (10 ** (g / 20))[:, None]

foley = np.zeros((N, 2))
pencil_shots = ['S03', 'S04', 'S05', 'S06', 'S07', 'S08', 'S10']
for sid in pencil_shots:
    s = shots[sid]; src = SRCNAME[s['source']]
    pre, post = 0.02, 0.06
    a = s['source_in'] - pre; b = s['source_out'] + post
    x = SRC[src + '_r'][int(a * SR):int(b * SR)]
    x = filt(sos_lp(15000, 4), filt(sos_hp(260, 2), x))
    x = fade(x, 0.015, 0.05)
    g = {'v1': 1.5, 'op': 1.0}[src]
    place(foley, x * g, s['t0'] - pre)
foley = bwe(expander(foley)) * GFOL
stems['foley'] += foley * 1.6; sends_hall += foley * 1.6 * 0.5

# ---------------------------------------------------------------- FX
fx = np.zeros((N, 2))
s11 = shots['S11']
# ignition: the opening film's own shimmer/flare at its synced source seconds (S11 11.083-14.0)
ig = raw['op'][int((s11['source_in'] - 0.02) * SR):int((s11['source_out'] + 0.4) * SR)]
ig = fade(filt(sos_lp(15000, 4), filt(sos_hp(180, 2), ig)), 0.02, 0.8)
ign = np.zeros((N, 2)); place(ign, bwe(ig) * 0.9, s11['t0'] - 0.02)
# synth flare: breath of air and crackle as graphite becomes light
fl = colored(N, -2, rng, 2)
flare_env = A([(0, 0), (s11['t0'] - 0.35, 0), (s11['t0'] + 0.25, 0.010), (s11['t0'] + 1.2, 0.004), (s11['t0'] + 2.6, 0)])
fl = filt(sos_bp(1500, 18000, 2), fl) * flare_env[:, None]
imp = (rng.random((N, 2)) < 140 / SR) * rng.lognormal(0, 0.8, (N, 2)) * A([(0, 0), (s11['t0'] - 0.05, 0), (s11['t0'] + 0.15, 1), (s11['t0'] + 1.8, 0.15), (s11['t0'] + 2.8, 0)])[:, None]
crack = filt(sos_bp(2500, 16000, 2), imp) * 0.05
# paper falling away into darkness: descending low air
fall = np.zeros((N, 2)); nz = colored(N, -3, rng, 2)
lo_band = filt(sos_bp(90, 400, 2), nz); hi_band = filt(sos_bp(400, 1600, 2), nz)
m = A([(0, 0), (16.6, 0), (17.2, 1), (18.9, 0)])
fall = (lo_band * (1 - m)[:, None] + hi_band * m[:, None]) * A([(0, 0), (16.5, 0), (17.3, 0.018), (18.4, 0.010), (19.6, 0)])[:, None]
fx += ign + fl + crack + fall
# through the lines (S12-S18): the continuation's own whoosh/impact transients (non-tonal part only, music removed), softened
for sid in ['S12', 'S13', 'S15', 'S16', 'S17', 'S18']:
    s = shots[sid]
    x = SRC['co_r'][int((s['source_in'] - 0.02) * SR):int((s['source_out'] + 0.05) * SR)]
    x = filt(sos_lp(11000, 2), filt(sos_hp(150, 2), x))
    e = filt(sos_lp(20, 1), np.abs(x).max(1)) + 1e-9           # soft compression: no trailer hits
    x = x * (np.minimum(1, (0.02 / e)) ** 0.6)[:, None]
    place(fx, bwe(fade(x, 0.015, 0.04)) * 0.35, s['t0'] - 0.02)
s14 = shots['S14']   # video 1's luminous skyline: its own soft shimmer
x = raw['v1'][int((s14['source_in'] - 0.02) * SR):int(min(s14['source_out'], 10.0) * SR)]
place(fx, bwe(fade(filt(sos_hp(500, 2), x), 0.03, 0.08)) * 1.2, s14['t0'] - 0.02)
# synthetic fly-by air whooshes on the Act III cuts (alternating direction), and very soft ones on Act IV cuts
def whoosh(tc, dur, gain, direction, lo=500, hi=7000):
    n = int(dur * SR); tl = np.arange(n) / n
    nz = colored(n, -2, rng, 1)
    e = np.sin(np.pi * tl) ** 2
    lowb = filt(sos_bp(lo, lo * 3, 2), nz); highb = filt(sos_bp(hi / 3, hi, 2), nz)
    y = lowb * (1 - tl) + highb * tl
    y = pan(y * e, direction * np.linspace(-0.8, 0.8, n))
    out = np.zeros((N, 2)); place(out, y * gain, tc - dur * 0.55); return out
cuts3 = [shots[k]['t0'] for k in ['S12', 'S13', 'S14', 'S15', 'S16', 'S17', 'S18', 'S19']]
for i, tc in enumerate(cuts3):
    fx += whoosh(tc, 0.7, 0.010 + 0.002 * i, 1 if i % 2 else -1)
for i, k in enumerate(['S22', 'S23', 'S24', 'S25']):
    fx += whoosh(shots[k]['t0'], 1.1, 0.0045, -1 if i % 2 else 1, lo=300, hi=4000)
# bloom to white (end of S19): reverse-swell of the shimmer chord, released at the cut to paper; tail rings on through reverb
s20 = shots['S20']['t0']
bl = np.zeros((N, 2))
for f in [Eb4, G4, Bb4, D5, G5, Bb5, D6, G6, Bb6]:
    bl += pan(np.sin(2 * np.pi * q24(f) * t + rng.uniform(0, 6.28)) * (1 + 0.3 * np.sin(2 * np.pi * 5.1 * t)), rng.uniform(-0.8, 0.8))
tp_ = s20 - 0.05
sw = np.where(t < tp_, np.exp((t - tp_) / 0.55), np.exp(-(t - tp_) / 0.28)) * (t > 23.4)
sw = filt(sos_lp(25, 1), sw)                      # soft edges; ~0.3 s release into the white
blnz = filt(sos_hp(3000, 2), colored(N, -1, rng, 2))
bloom = (bl * 0.014 + blnz * 0.016) * sw[:, None]
fx += bloom; sends_long += bloom * 2.2
# the white paper: a soft high sustained light that dissolves as colour is born
paper = (sine_voice(Bb5, np.ones(N), detune=3) + sine_voice(Eb6 := NOTE(87), np.ones(N), detune=4)) * A([(0, 0), (s20 - 0.1, 0), (s20 + 0.15, 0.03), (27.2, 0.014), (29.0, 0)])[:, None]
fx += paper; sends_long += paper * 0.5
# first watercolour wash: wet brush across paper
wash_nz = colored(N, -2, rng, 2)
wash = filt(sos_bp(500, 6000, 2), wash_nz) * (0.7 + 0.3 * smooth_noise(N, 8, rng))[:, None]
wash *= A([(0, 0), (26.0, 0), (26.9, 0.006), (27.8, 0.004), (28.9, 0)])[:, None]
fx += wash; sends_hall += wash * 0.5
# held beat (S09): a single soft glint of light in his glasses
gl = np.zeros(N); n0 = int((s09 + 0.12) * SR); tl = np.arange(int(3 * SR)) / SR
gl[n0:n0 + len(tl)] = (np.sin(2 * np.pi * G6 * tl) + 0.4 * np.sin(2 * np.pi * D7 * tl)) * np.exp(-tl / 0.7) * np.minimum(1, tl / 0.02)
fx += pan(gl, 0.25) * 0.010; sends_long += pan(gl, 0.25) * 0.02
# Act IV reveal: the one soft low swell
rv = shots['S21']['t0']
sw2 = A([(0, 0), (rv - 0.9, 0), (rv + 0.9, 1), (rv + 2.6, 0.45), (rv + 6.0, 0)])
swell = (sine_voice(Eb1, np.ones(N), detune=2) * 0.9 + sine_voice(Bb2 / 2, np.ones(N), detune=2) * 0.4 + filt(sos_lp(110, 2), colored(N, -4, rng, 2)) * 0.25) * sw2[:, None] * 0.11
fx += swell
fx *= GFX
stems['fx'] += fx; sends_hall += fx * 0.25

# ---------------------------------------------------------------- REVERBS
r_ir = np.random.default_rng(99)
IR_HALL = reverb_ir(3.2, 3.5, r_ir, predelay=0.035)
IR_LONG = reverb_ir(5.5, 3.5, r_ir, predelay=0.05, hi_rt=4.0)
IR_CAN = reverb_ir(1.3, 1.8, r_ir, predelay=0.012)
wet_hall = convolve(sends_hall, IR_HALL) * 0.50
wet_long = convolve(sends_long, IR_LONG) * 0.60
wet_can = convolve(sends_canopy, IR_CAN) * 0.35
wet_can_bed = convolve(sends_canopy_bed, IR_CAN) * 0.35

np.savez(W + 'layers.npz', **{k: v.astype(np.float32) for k, v in stems.items()},
         wet_hall=wet_hall.astype(np.float32), wet_long=wet_long.astype(np.float32), wet_can=wet_can.astype(np.float32), wet_can_bed=wet_can_bed.astype(np.float32))
print('layers written')
