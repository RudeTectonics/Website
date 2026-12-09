# v2 sound pass: 10.625 s opening + 7.5 s line continuation (rendered as ONE timeline and split, so the join is
# sample-continuous), a 48 s exactly-periodic museum gallery loop, and two tiny UI sounds.
# Inputs (read-only): the v2 EDL, the picture (for pencil sync, via frame differences), and the source films' audio
# (decoded to 48 kHz once). Paths come from environment variables; defaults are the working layout of this project.
import json, os, subprocess, sys
import numpy as np, scipy.signal as ss
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dsp import SR, tvec, env, pan, sos_bp, sos_lp, sos_hp, filt, colored, smooth_noise, reverb_ir, convolve, fade, place, \
    paulstretch, hpss, lufs_integrated, true_peak_db, load
from v2_lib import *

EDIT = os.environ.get('V2_EDIT', '/tmp/claude-0/s/794546843775/scratchpad/v2/edit')
OUT = os.environ.get('V2_SOUND_OUT', '/tmp/claude-0/s/794546843775/scratchpad/v2/sound')
VID = os.environ.get('V2_SOURCE_VIDEOS', '/home/user/rudetectonics_refs/videos')
WORK = os.path.join(OUT, 'work'); os.makedirs(WORK, exist_ok=True)
EDL = json.load(open(os.path.join(EDIT, 'edl_v2.json')))
S = {s['id']: s for s in EDL['shots']}

N_OPEN = int(round(EDL['seconds'] * SR)); assert N_OPEN == 510000
N_LINE = int(7.5 * SR)
N = N_OPEN + N_LINE                       # one continuous timeline, split at N_OPEN
T_OPEN = N_OPEN / SR
N_LOOP = 48 * SR
OPEN_LUFS, LOOP_LUFS = -20.0, -34.0
t = tvec(N)
A = lambda pts: env(pts, N)
tau = lambda x: T_OPEN + x               # line-file time -> timeline time
rng = np.random.default_rng(20261209)

# ------------------------------------------------------------------ source audio (decoded once, read-only use)
def decoded(name, src):
    p = os.path.join(WORK, name + '.wav')
    if not os.path.exists(p):
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', os.path.join(VID, src), '-vn', '-ac', '2', '-ar', str(SR),
                        '-c:a', 'pcm_f32le', p], check=True)
    import scipy.io.wavfile as wf
    return wf.read(p)[1].astype(float)

hp_cache = os.path.join(WORK, 'hpss_op.npz')
if not os.path.exists(hp_cache):
    h, r = hpss(decoded('op', 'seedance_15s_opening.mp4'))
    np.savez(hp_cache, h=h.astype(np.float32), r=r.astype(np.float32))
OPH = np.load(hp_cache); op_h, op_r = OPH['h'].astype(float), OPH['r'].astype(float)

# ------------------------------------------------------------------ picture motion -> stroke timing
pic = os.path.join(WORK, 'pic.gray')
if not os.path.exists(pic):
    with open(pic, 'wb') as fh:
        subprocess.run(['ffmpeg', '-v', 'error', '-i', os.path.join(EDIT, 'opening_clean.mov'), '-vf', 'scale=160:90,format=gray',
                        '-f', 'rawvideo', '-'], stdout=fh, check=True)
F = np.fromfile(pic, np.uint8).reshape(-1, 90, 160).astype(float)
assert len(F) == EDL['frames']
motion = np.abs(np.diff(F, axis=0)).mean((1, 2))         # motion[j]: between frame j and j+1

def peaks(sid, distance=2):
    s = S[sid]; a = int(round(s['t0'] * 24)); b = int(round((s['t0'] + s['dur']) * 24)) - 1
    d = motion[a:b]
    pk, _ = ss.find_peaks(d, distance=distance, prominence=0.10 * (d.max() - d.min()) + 1e-6)
    return [(a + j + 1) / 24.0 for j in pk]                # time of the frame where the movement lands

def shot_end(sid): return S[sid]['t0'] + S[sid]['dur']

# ------------------------------------------------------------------ PENCIL (close Foley), synced to picture
ev = []
# A03 hand: writing - short light strokes on the motion peaks, with small in-between flicks
for i, tp in enumerate(peaks('A03')):
    ev.append(dict(t=tp - 0.05, dur=0.10, v=0.85, p=0.40))
    if rng.random() < 0.6: ev.append(dict(t=tp + 0.07, dur=0.05, v=0.45, p=0.28))
# A04 graphite macro: dense shading, the tip never leaves the paper; hatching on the motion peaks (back-and-forth)
s = S['A04']; ev.append(dict(t=s['t0'] + 0.03, dur=s['dur'] - 0.01, v=0.0, p=0.85, att=0.03, rel=0.05))
for tp in peaks('A04'): ev.append(dict(t=tp - 0.075, dur=0.15, v=0.95, p=0.85, shape=1.2))
# A05 desk composition: no drawing on screen - silence of the pencil, the room breathes
# A06 low perspective: construction strokes
for tp in peaks('A06'): ev.append(dict(t=tp - 0.08, dur=0.16, v=1.0, p=0.58))
# A07 hand against window light: slower, lighter strokes
for tp in peaks('A07', distance=4): ev.append(dict(t=tp - 0.11, dur=0.22, v=0.62, p=0.38))
# A08 rapid strokes: shorter, faster, a slight crescendo, soft return flicks between
s = S['A08']; pk = peaks('A08')
if motion[int(round(shot_end('A08') * 24)) - 2] > np.median(motion[183:206]): pk.append(shot_end('A08') - 0.042)   # stroke running into the cut
for i, tp in enumerate(pk):
    g = 0.85 + 0.15 * i / max(1, len(pk) - 1)
    ev.append(dict(t=tp - 0.055, dur=0.11, v=1.15 * g, p=0.66 * g, att=0.005))
    if i + 1 < len(pk): ev.append(dict(t=(tp + pk[i + 1]) / 2 - 0.03, dur=0.06, v=0.55, p=0.30, att=0.005))
spd, prs = strokes_to_controls(N, ev)
close_scr, close_body = pencil(spd, prs, np.random.default_rng(1))

# A02 silhouette: far off, a few slow strokes heard across the hall
ev_far = [dict(t=x, dur=d, v=0.8, p=0.5) for x, d in [(1.92, 0.22), (2.21, 0.18), (2.46, 0.26), (2.78, 0.20)]]
fs, fp = strokes_to_controls(N, ev_far)
far_scr, far_body = pencil(fs, fp, np.random.default_rng(2))
far = filt(sos_lp(4500, 2), far_scr + far_body)

# THE LINE: one sustained horizontal line from 9.125 s (pre-lap under the finished page), slowed with the picture,
# over the cut into the line file; there it lifts off the paper as it accelerates into space.
L0 = 9.125
line_spd = A([(0, 0), (L0, 0), (L0 + 0.32, 0.55), (tau(0.45), 0.56), (tau(2.4), 0.82), (tau(7.5), 0.82)])
line_spd *= 1 + 0.035 * smooth_noise(N, 2.0, np.random.default_rng(3))
line_prs = A([(0, 0), (L0 - 0.03, 0), (L0 + 0.03, 0.72), (tau(0.35), 0.72), (tau(2.7), 0.0)])
line_scr, line_body = pencil(line_spd, line_prs, np.random.default_rng(4))
# "thinning": crossfade the full scratch to a high-passed, smoother version (starts 0.3 s into the line file)
thin = A([(0, 0), (tau(0.30), 0), (tau(1.9), 1)])
line_hp = filt(sos_hp(3800, 2), line_scr)
line_m = line_scr * (1 - thin) + line_hp * thin * 0.9 + line_body * (1 - thin)

# source graphite (the opening film's own pencil residual) under the macro shot, for organic grain
s = S['A04']
src = op_r[int((s['source_in'] - 0.02) * SR):int((s['source_out'] + 0.04) * SR)]
src = fade(filt(sos_lp(13000, 4), filt(sos_hp(1500, 2), src)), 0.02, 0.05)
a04 = (t >= s['t0']) & (t < shot_end('A04'))
src *= 0.35 * np.sqrt(np.mean(close_scr[a04] ** 2)) / (np.sqrt(np.mean(src ** 2)) + 1e-12)
foley_src = np.zeros((N, 2)); place(foley_src, src, s['t0'] - 0.02)

FPAN = A([(0, 0.15), (3.9, 0.15), (4.0, 0.05), (5.8, 0.05), (5.9, 0.12), (6.8, 0.12), (6.9, -0.05), (7.6, -0.05), (7.7, 0.1), (9.0, 0.1), (9.3, 0.0)])
close = pan(close_scr + close_body, FPAN) + pan(line_m, A([(0, 0), (L0, -0.04), (tau(0), 0.04), (tau(3), 0.0)])) + foley_src
rd = np.random.default_rng(5)
desk = convolve(close, desk_ir(rd)) * 0.22
FG = dB(A([(0, 0), (3.85, 0), (3.95, -6.0), (4.95, -6.0), (5.05, -2.5), (6.8, -2.5), (6.9, 0.5), (7.6, 0.5), (7.7, -3.0), (8.9, -3.0), (9.0, -6.0)]))[:, None]
close *= FG
desk = desk * FG
foley = close + desk + pan(far, -0.25) * 0.40

# ------------------------------------------------------------------ STUDIO AMBIENCE (opening; leaves in the line file)
ra = np.random.default_rng(10)
room = filt(sos_lp(240, 2), colored(N, -6, ra, 2))
for fm in [43.0, 61.0, 92.0, 131.0]:
    b, a = ss.iirpeak(fm, 5, fs=SR); room += 1.2 * ss.lfilter(b, a, room, axis=0)
room /= np.sqrt(np.mean(room ** 2))
studio_out = A([(0, 1), (tau(0.4), 1), (tau(3.4), 0)])
room_amp = A([(0, 0), (0.05, 0.0), (0.38, 0.7), (0.6, 1.0)]) * studio_out
city = filt(sos_bp(110, 900, 2), colored(N, -3, ra, 2)) * (0.8 + 0.2 * smooth_noise(N, 0.3, ra))[:, None]
# perspective: the city through the glazing is fuller on the wide shots, recedes on the close-ups, returns with the window light
city_amp = A([(0, 0), (0.2, 0.25), (0.45, 1.0), (1.55, 1.0), (1.75, 0.8), (2.85, 0.8), (3.05, 0.45), (4.9, 0.45), (5.05, 0.6),
              (5.8, 0.6), (5.95, 0.42), (6.8, 0.42), (6.95, 0.62), (7.6, 0.62), (7.75, 0.42), (9.0, 0.45), (9.6, 0.38)]) * studio_out
hvac = filt(sos_bp(350, 6000, 1), colored(N, -3, ra, 2))
hvac_amp = A([(0, 0), (0.35, 1.0)]) * studio_out
breath = filt(sos_bp(380, 2600, 2), colored(N, -2, ra, 2)) * A([(0, 0), (0.03, 0.0), (0.33, 1.0), (0.48, 0.55), (0.9, 0.0)])[:, None]
amb = room * room_amp[:, None] * 0.50 + city * city_amp[:, None] * 0.31 + hvac * hvac_amp[:, None] * 0.042 + breath * 0.075
hall_send = city * city_amp[:, None] * 0.22 * 0.6 + foley * A([(0, 0.35), (2.9, 0.35), (3.0, 0.10), (9.0, 0.10), (tau(0), 0.16)])[:, None] \
    + pan(far, -0.25) * 0.40 * 1.8

# ------------------------------------------------------------------ RESTRAINED TONAL BED (Eb, as the opening film's own drone)
rb = np.random.default_rng(20)
Eb2, Bb2, Eb3, G3, Bb3 = NOTE(39), NOTE(46), NOTE(51), NOTE(55), NOTE(58)
bed_out = A([(0, 1), (tau(1.4), 1), (tau(4.6), 0)])
cut = A([(0, 240), (4.9, 300), (9.1, 420), (tau(1.5), 520)])
low_amp = A([(0, 0), (0.30, 0), (2.2, 0.55), (4.9, 0.62), (9.1, 0.70)]) * bed_out
bed = soft_saw(Eb2, N, low_amp, rb, cutoff=cut) + soft_saw(Bb2, N, low_amp * 0.6, rb, cutoff=cut, detunes=(-0.22, 0.05, 0.17))
mid_amp = A([(0, 0), (4.6, 0), (6.4, 0.10), (9.1, 0.16), (tau(0.8), 0.16)]) * bed_out
bed += sine_pair(G3, N, mid_amp, rb, 0.21) + sine_pair(Bb3, N, mid_amp * 0.7, rb, 0.17) + sine_pair(Eb3, N, mid_amp * 0.8, rb, 0.13)
# the opening film's harmonic drone, smeared (no rhythm, nothing restarts) - organic colour under the synthetic bed
x = paulstretch(op_h[:int(5.4 * SR)], 2.6, win=0.5, rng=np.random.default_rng(21))
x = filt(sos_lp(7000, 4), filt(sos_hp(70, 2), x)); x = fade(x, 1.8, 2.8) / (np.sqrt(np.mean(x ** 2)) + 1e-12)
smear = np.zeros((N, 2)); place(smear, x, 0.15)
bed = bed * 0.30 + smear * 0.060
hall_send += bed * 0.35

# ------------------------------------------------------------------ LINE FILE: scratch -> airy resonant tone -> museum
rl = np.random.default_rng(30)
Eb5, F5, Bb5, Eb6, F6, G6, Bb6, D7, Eb7 = [NOTE(n) for n in (75, 77, 82, 87, 89, 91, 94, 98, 99)]
# 1) the line's own scratch, ringing in high-Q resonators tuned to Eb (the scratch becomes pitched air)
air_exc = filt(sos_bp(900, 9000, 2), colored(N, -1, rl, 2)) * A([(0, 0), (tau(0.5), 0), (tau(2.4), 1.0), (tau(4.4), 1.0), (tau(6.2), 0)])[:, None]
exc = np.stack([line_hp, line_hp], -1) * 6.0 + air_exc * 0.35
rfreq = [Eb5, Bb5, Eb6, F6, G6, Bb6, Eb7]
res = np.stack([resonator_bank(exc[:, 0], [f * 1.0016 for f in rfreq], 140, [1, .8, .8, .5, .6, .45, .3]),
                resonator_bank(exc[:, 1], [f * 0.9984 for f in rfreq], 140, [1, .8, .8, .5, .6, .45, .3])], -1)
res *= A([(0, 0), (tau(0.28), 0), (tau(1.6), 1.0), (tau(4.6), 1.0), (tau(6.4), 0.0)])[:, None]
# 2) gentle rising harmonic shimmer (staggered soft swells, not a melody)
shim = np.zeros((N, 2))
for i, (f, on) in enumerate([(Eb5, 1.0), (Bb5, 1.45), (Eb6, 1.9), (F6, 2.3), (G6, 2.7), (Bb6, 3.1), (D7, 3.5), (Eb7, 3.85)]):
    tr = [0.75 + 0.25 * np.sin(2 * np.pi * rl.uniform(0.15, 0.4) * t + rl.uniform(0, 6.3)) for _ in range(2)]
    e = A([(0, 0), (tau(on), 0), (tau(on + 1.1), 0.85 ** i), (tau(5.0), 0.85 ** i), (tau(6.45), 0)])
    shim += sine_pair(f, N, e, rl, 0.35 + 0.1 * i, pans=(rl.uniform(-0.9, -0.1), rl.uniform(0.1, 0.9)), trem=tr)
# 3) the lines constructing: soft glass glints (two near-unison partials, a faint 2.76x 'glass' overtone), irregular
glint = np.zeros((N, 2))
for k, tg in enumerate(np.sort(rl.uniform(0.9, 4.0, 9))):
    f = rl.choice([Bb5, Eb6, G6, Bb6, Eb7]); n = int(1.6 * SR); tl = tvec(n)
    y = (np.sin(2 * np.pi * f * tl) + np.sin(2 * np.pi * f * 1.0021 * tl) + 0.12 * np.sin(2 * np.pi * f * 2.76 * tl)) \
        * np.exp(-tl / 0.45) * np.minimum(1, tl / 0.012)
    place(glint, pan(y, rl.uniform(-0.8, 0.8)) * rl.uniform(0.5, 1.0), tau(tg))
# 4) materialisation: warm air and a warm low chord swell (no boom: soft attack, no sub)
warm_env = A([(0, 0), (tau(3.3), 0), (tau(4.75), 1.0), (tau(5.5), 0.55), (tau(6.5), 0.0)])
warm_air = filt(sos_hp(70, 2), filt(sos_lp(900, 2), colored(N, -3, rl, 2))) * warm_env[:, None]
warm_pad = (soft_saw(Eb2, N, warm_env, rl, cutoff=380) + soft_saw(Bb2, N, warm_env * 0.6, rl, cutoff=380)
            + soft_saw(Eb3, N, warm_env * 0.35, rl, cutoff=600) + sine_pair(G3, N, warm_env * 0.25, rl, 0.2))
GFX = 22.0
fx = (res * 0.025 + shim * 0.0085 + glint * 0.0028 + warm_air * 0.009 + warm_pad * 0.019) * GFX
big_send = ((res * 0.025 + shim * 0.0085) * A([(0, 0.4), (tau(3), 0.9)])[:, None] + glint * 0.0028 * 2.5 \
    + warm_air * 0.009 * 0.9 + warm_pad * 0.019 * 0.6) * GFX + pan(line_m, 0) * A([(0, 0), (tau(0.6), 0), (tau(2.5), 0.6)])[:, None]

# ------------------------------------------------------------------ reverbs
rr = np.random.default_rng(99)
wet_hall = convolve(hall_send, reverb_ir(1.9, 2.4, rr, predelay=0.03)) * 0.30
wet_big = convolve(big_send, reverb_ir(3.8, 4.2, rr, predelay=0.06, hi_rt=2.6)) * 0.55

layers = dict(foley=foley, amb=amb, bed=bed, fx=fx, wet_hall=wet_hall, wet_big=wet_big)
mix = filt(sos_hp(20, 2), sum(layers.values()))
# everything except the museum ambience has gone by the end of the line file (the reverb tail settles 6.4-7.45 s)
mix *= A([(0, 1), (tau(6.4), 1), (tau(7.45), 0)])[:, None]

# ------------------------------------------------------------------ MUSEUM LOOP (48 s, exactly periodic by construction)
rm = np.random.default_rng(40)
n = N_LOOP
def ccol(slope, lo, hi, order=2): return circ_shape(colored(n, slope, rm, 2), lambda f: bw_mag(f, lo, hi, order))
mroom = ccol(-6, 30, 170)
modes = lambda f: 1 + sum(1.5 * np.exp(-0.5 * ((f - fm) / (fm / 14)) ** 2) for fm in (37.0, 52.0, 74.0, 104.0))
mroom = circ_shape(mroom, modes); mroom /= np.sqrt(np.mean(mroom ** 2))
sky = ccol(-3, 240, 3200)
sky *= (0.78 + 0.22 * periodic_smooth(n, 7, rm))[:, None]
hiair = ccol(-1, 5500, 15000, 1)
city_far = ccol(-4, 40, 400) * (0.85 + 0.15 * periodic_lfo(n, 3, 1.1))[:, None]
loop_dry = mroom * 0.0070 + sky * 0.010 + hiair * 0.0009 + city_far * 0.0045
ev_dry = np.zeros((n, 2)); ev_send = np.zeros((n, 2)); mv_dry = np.zeros((n, 2)); mv_send = np.zeros((n, 2))
# far footsteps: two people crossing the gallery at different times; mostly heard through the room
for start, steps, itv, p0, p1, g, hard in [(5.2, 13, 0.58, -0.75, 0.25, 1.0, 1.0), (25.8, 11, 0.62, 0.65, -0.15, 0.7, 0.8)]:
    ws = walker(steps, rm, itv, hard)
    for k, (dt, st) in enumerate(ws):
        u = k / (steps - 1); gg = g * np.sin(np.pi * (0.1 + 0.8 * u)) ** 1.5
        st = filt(sos_lp(2600, 2), st) * gg
        p = p0 + (p1 - p0) * u
        place_wrap(ev_dry, pan(st, p) * 0.10, start + dt)
        place_wrap(ev_send, pan(st, p), start + dt)
# a very faint murmur: two people talking softly far away, twice
for start, dur, f0s in [(16.5, 5.5, (112, 196)), (34.0, 3.2, (205,))]:
    for j, f0 in enumerate(f0s):
        v = filt(sos_lp(1500, 2), filt(sos_hp(160, 2), murmur_voice(dur, rm, f0)))
        v = fade(v, 0.4, 0.6) * (0.55 if j else 0.45)
        place_wrap(mv_send, pan(v, 0.35 - 0.6 * j), start + 0.7 * j)
        place_wrap(mv_dry, pan(v, 0.35 - 0.6 * j) * 0.04, start + 0.7 * j)
ir_gal = reverb_ir(3.3, 4.0, np.random.default_rng(41), predelay=0.045, hi_rt=2.0)
G_STEPS, G_MURMUR = 0.12, 0.06
steps_l = (ev_dry + circ_conv(ev_send, ir_gal) * 0.55) * G_STEPS
murmur_l = (mv_dry + circ_conv(mv_send, ir_gal) * 0.55) * G_MURMUR
loop_ev = steps_l + murmur_l
loop = circ_shape(loop_dry + loop_ev, lambda f: bw_mag(f, 20, None, 2))
G_loop = 10 ** ((LOOP_LUFS - lufs_integrated(np.concatenate([loop, loop]))) / 20)
loop *= G_loop
def _mom(x):
    from dsp import kweight
    w = int(0.4 * SR); return np.array([-0.691 + 10 * np.log10(np.sum(np.mean(kweight(x[k:k + w]) ** 2, 0)) + 1e-20) for k in range(0, len(x) - w, SR // 10)])
for _nm, _x in [('steps', steps_l), ('murmur', murmur_l)]:
    _m = _mom(_x * G_loop); print(f'loop {_nm} momentary LUFS max {_m.max():.1f} (95th pct {np.percentile(_m, 95):.1f})')
print(f'loop bed momentary median {np.median(_mom(loop_dry * G_loop)):.1f}')

# ------------------------------------------------------------------ master the opening+line timeline
G = 10 ** ((OPEN_LUFS - lufs_integrated(mix[:N_OPEN])) / 20)
for _ in range(4):
    lg = limiter_gain(mix * G, -1.5)
    G *= 10 ** ((OPEN_LUFS - lufs_integrated((mix * G * lg[:, None])[:N_OPEN])) / 20)
lg = limiter_gain(mix * G, -1.5)
master = mix * G * lg[:, None]
# the museum room fades in under the line's resolution; its last 7.5 s ARE the loop's last 7.5 s (same gain),
# so starting the loop when the line file ends continues it without a seam
mus = np.zeros((N, 2)); mus[N_OPEN:] = loop[N_LOOP - N_LINE:]
master += mus * A([(0, 0), (tau(2.6), 0), (tau(5.2), 1.0)])[:, None]
opening, line = master[:N_OPEN], master[N_OPEN:]
print(f'master gain {20 * np.log10(G):+.2f} dB, limiter max GR {20 * np.log10(lg.min()):.2f} dB '
      f'(active {np.sum(lg < 0.999) / SR * 1000:.0f} ms); loop gain {20 * np.log10(G_loop):+.2f} dB')

write24(os.path.join(OUT, 'opening_48k.wav'), opening)
write24(os.path.join(OUT, 'line_48k.wav'), line); encode(os.path.join(OUT, 'line_48k.wav'), os.path.join(OUT, 'line'))
write24(os.path.join(OUT, 'museum_loop_48k.wav'), loop); encode(os.path.join(OUT, 'museum_loop_48k.wav'), os.path.join(OUT, 'museum_loop'))
np.savez(os.path.join(WORK, 'stems_v2.npz'), **{k: (v * G).astype(np.float32) for k, v in layers.items()})

# ------------------------------------------------------------------ UI: soft paper / air, very quiet
ru = np.random.default_rng(50)
def ui(kind):
    d = 0.62 if kind == 'open' else 0.52; m = int(d * SR); tl = tvec(m)
    if kind == 'open':     # a sheet slid out: light paper drag, air lifting
        sp, pr = strokes_to_controls(m, [dict(t=0.03, dur=0.42, v=0.55, p=0.22, att=0.02, rel=0.06, shape=1.4)])
        lo, hi = env([(0, 0), (0.08, 1), (0.5, 0)], m), env([(0, 0), (0.2, 0.3), (0.45, 1), (0.6, 0)], m)
    else:                  # the sheet laid back down: air falling, a soft settle
        sp, pr = strokes_to_controls(m, [dict(t=0.02, dur=0.30, v=0.45, p=0.18, att=0.02, rel=0.05, shape=1.4)])
        lo, hi = env([(0, 0), (0.15, 0.4), (0.34, 1), (0.5, 0)], m), env([(0, 0), (0.06, 1), (0.3, 0.2), (0.4, 0)], m)
    scr, bod = pencil(sp, pr, ru, k=0.5, tick_rate=40)
    nz = colored(m, -2, ru, 1)
    air = filt(sos_bp(450, 1400, 2), nz) * lo + filt(sos_bp(1800, 6000, 2), nz) * hi
    y = pan(scr * 0.6 + bod * 0.8, 0.05) + pan(air * 0.5, np.linspace(-0.2, 0.2, m) * (1 if kind == 'open' else -1))
    if kind == 'close':
        thud = filt(sos_lp(420, 2), ru.standard_normal(m)) * env([(0, 0), (0.33, 0), (0.345, 1), (0.42, 0)], m)
        y += pan(thud * 0.35, 0)
    y = fade(y, 0.004, 0.08)
    y *= 10 ** ((-24.0 - 20 * np.log10(np.abs(ss.resample_poly(y, 4, 1, axis=0)).max())) / 20)   # true peak -24 dBTP
    return y
for kind in ('open', 'close'):
    p = os.path.join(WORK, f'ui_{kind}_48k.wav'); write24(p, ui(kind)); encode(p, os.path.join(OUT, f'ui_{kind}'))
print('done')
