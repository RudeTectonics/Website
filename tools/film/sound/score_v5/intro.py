# PARALLAX score v5: score_intro (0-36 s), composed to the opening film, the pen drawing and the arrival.
#
# Key: D (the museum's home: D major with its Lydian colour, G#), approached from its relative minor.
# Form:
#   film (0-16.375)   the bass descends in thirds, one step per shot (B G E C A F#, then G for the light-grid room),
#                     while the top line holds one luminous F# (the city's light, the architect's thought) and then
#                     rises step by step (G A B): the outer voices open apart like perspective lines. The piano
#                     articulates each cut with a soft low note and the new harmony; from the hand's first stroke a
#                     piano figure (the drawing) runs through the drafting shots, denser shot by shot. At 15.5 the
#                     harmony clears to a single held A: the luminous line.
#   drawing (15.2-28) the line's A continues; the piano draws one spacious phrase over D - Bm - G - Em (descending
#                     thirds again), its notes spaced wider and wider as the pen slows (ritardando x4).
#   bloom (26.4-32.2) restrained strings open: G/D - E/D (the Lydian II, the "full colour") - and the G# of the
#                     violins rises to A as the visitor arrives: Dmaj9 at 32.175, the museum's home harmony.
#   tail (32.2-36)    Dmaj9 in the museum's own voicing and room, decaying into the museum stems.
import os, sys, json
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib5 import *

OUT = os.environ.get('V5_OUT', '/tmp/claude-0/s/794546843775/scratchpad/snd/wav')
os.makedirs(OUT, exist_ok=True)

CUT = [84 / 24, 164 / 24, 218 / 24, 265 / 24, 306 / 24, 354 / 24, 372 / 24]   # 3.5 6.833 9.083 11.042 12.75 14.75 15.5
FILM_END = 393 / 24
ARRIVE = 32.175
TOTAL = 36.0
N = int(TOTAL * SR)
NR = N + int(8 * SR)               # render margin

rng = np.random.default_rng(20261223)
P = Piano(seed=11)
pn_near = np.zeros((NR, 2)); pn_far = np.zeros((NR, 2))
SEC = {k: np.zeros((NR, 2)) for k in SECTIONS}
glass = np.zeros((NR, 2)); tones = np.zeros((NR, 2)); air = np.zeros((NR, 2))
LOG = []


def pno(t, note, vel, far=0.0, t_off=None, damp=None, bright=1.0, log=None):
    """a piano note at absolute time t; far 0..1 sends it into the distance (the bokeh of the first shot)"""
    y = P.note_stereo(m(note), vel, t_off=None if t_off is None else t_off - t, damp=damp, bright=bright)
    if far > 0: place(pn_far, y * far, t)
    if far < 1: place(pn_near, y * (1 - far), t)
    if log: LOG.append((round(t, 4), note, log))


# ================================================================== harmony (strings)
# (time, boundary kind, pitches). 'cut': the harmony changes on the picture cut (a narrow cross-fade centred on it);
# 'soft': a wide, breathing change; 'arrive': the arrival (the new chord blooms in just before, lands on the beat).
H = [
    (0.0, 'start', ['B1', 'F#2', 'B2', 'D3', 'C#4', 'F#4']),                    # Bm(add9)   the city
    (CUT[0], 'cut', ['G1', 'D2', 'B2', 'D3', 'A3', 'F#4', 'F#5']),             # Gmaj9      the architect
    (CUT[1], 'cut', ['E1', 'E2', 'B2', 'D3', 'G3', 'F#4', 'F#5']),             # Em9        the hand
    (CUT[2], 'cut', ['C2', 'G2', 'E3', 'B3', 'D4', 'F#4', 'F#5']),             # Cmaj9#11   the ruler
    (CUT[3], 'cut', ['A1', 'E2', 'B2', 'D3', 'G3', 'E4', 'G5']),               # A11        luminous lines
    (CUT[4], 'cut', ['F#1', 'C#2', 'A2', 'E3', 'B3', 'C#4', 'E4', 'A5']),      # F#m11      lines rise
    (CUT[5], 'cut', ['G1', 'D2', 'B2', 'F#3', 'A3', 'C#4', 'F#4', 'A4', 'B5']),  # Gmaj9#11 the light grid
    (CUT[6], 'cut', ['A4', 'A5']),                                             # the line
    (16.40, 'soft', ['D2', 'A2', 'E3', 'F#3', 'A4']),                          # Dadd9      the pen
    (19.07, 'soft', ['B1', 'F#2', 'D3', 'A3', 'C#4']),                         # Bm9
    (21.57, 'soft', ['G1', 'D2', 'B2', 'F#3', 'A3']),                          # Gmaj9
    (24.00, 'soft', ['E2', 'B2', 'D3', 'G3', 'F#4']),                          # Em9
    (26.40, 'soft', ['D2', 'D3', 'G3', 'B3', 'F#4', 'A4', 'F#5']),             # G/D        graphite, washes
    (29.40, 'soft', ['D2', 'D3', 'E3', 'G#3', 'B3', 'E4', 'G#5']),             # E/D        full colour
    (ARRIVE, 'arrive', ['D2', 'A2', 'E3', 'F#3', 'C#4', 'A4', 'A5']),          # Dmaj9      the atrium
]
END_T = TOTAL + 2.0


def section_of(p):
    return 'cb' if p < 40 else 'vc' if p < 52 else 'vla' if p < 64 else 'vln2' if p < 74 else 'vln1'


def edges(kind, t):
    """(start of fade-in, level reached), (hold until, silent at) for a boundary of this kind at t"""
    if kind == 'start': return (t, t + 1.8), (t, t + 0.45)
    if kind == 'cut': return (t - 0.30, t), (t, t + 0.42)          # the new harmony crests exactly on the cut
    if kind == 'arrive': return (t - 0.9, t + 0.05), (t, t + 1.0)
    return (t - 0.9, t + 0.7), (t + 0.1, t + 1.5)


runs = []
for i, (t, kind, ps) in enumerate(H):
    for p in map(m, ps):
        if i > 0 and p in map(m, H[i - 1][2]): continue          # sustained from the previous chord
        j = i
        while j + 1 < len(H) and p in map(m, H[j + 1][2]): j += 1
        t_end, k_end = (H[j + 1][0], H[j + 1][1]) if j + 1 < len(H) else (END_T, 'soft')
        runs.append((p, t, kind, t_end, k_end))
for p, t0, k0, t1, k1 in runs:
    (a0, a1), _ = edges(k0, t0)
    _, (r0, r1) = edges(k1, t1)
    if k1 == 'soft' and t1 >= END_T: r0, r1 = END_T, END_T + 0.5
    sec = section_of(p)
    # the line's A: the violins' harmonic, very soft and still, enters on the cut
    if t0 == CUT[6]:
        a0, a1 = CUT[6] - 0.05, CUT[6] + 0.35
    n = int((r1 - a0) * SR)
    pts = [(0, 0), (a1 - a0, 1.0), (r0 - a0, 1.0), (r1 - a0, 0.0)]
    vs = 0.55 if t0 == CUT[6] else 1.0
    y = ensemble_note(p, n, pts, rng, sec, vib_scale=vs)
    # bow changes / life in a long note: the ensemble breathes a little (not together)
    place(SEC[sec], y, a0)

# the strings' dynamic: the film rises shot by shot (a breath before each cut), the line drops to a whisper, the
# drawing is quiet, the bloom opens and settles on the arrival
dyn = [(0, 0.0), (0.4, 0.13), (1.5, 0.24), (2.6, 0.34), (3.45, 0.48),
       (3.9, 0.42), (6.2, 0.46), (6.78, 0.56),
       (7.2, 0.50), (8.9, 0.60),
       (9.4, 0.58), (10.95, 0.70),
       (11.3, 0.70), (12.65, 0.76),
       (12.9, 0.68), (14.6, 0.80), (15.2, 0.80), (15.45, 0.55),
       (15.62, 0.30), (16.6, 0.22), (19.0, 0.26), (24.0, 0.28), (26.4, 0.30),
       (28.0, 0.58), (30.2, 0.95), (31.3, 1.05), (32.1, 0.78), (33.5, 0.60), (36.0, 0.50), (38.0, 0.45)]
DYN = env(dyn, NR)
# brightness follows the dynamic (softer bowing loses upper partials)
BRIGHT = np.clip((DYN - 0.25) / 0.7, 0, 1)

# ================================================================== piano
# ---- shot 1, the city out of focus: points of light, far away and blurred, coming into focus
pno(0.030, 'B1', 0.17, far=0.55, t_off=CUT[0] + 0.06)
pno(0.050, 'F#5', 0.27, far=0.85, log='first light')
pno(0.92, 'C#6', 0.20, far=0.80)
pno(1.74, 'D6', 0.19, far=0.62)
pno(2.52, 'A5', 0.21, far=0.40)
pno(3.06, 'F#6', 0.15, far=0.25)
# ---- cuts: a soft low note under each new harmony (the pedal changes on the cut)
BASS = [(CUT[0], ['G1', 'G2'], 0.22), (CUT[1], ['E1', 'E2'], 0.24), (CUT[2], ['C2', 'C3'], 0.25), (CUT[3], ['A1', 'A2'], 0.26),
        (CUT[4], ['F#1', 'F#2'], 0.28)]
for k, (t, notes, v) in enumerate(BASS):
    nxt = CUT[k + 1]
    for j, nt in enumerate(notes):
        pno(t, nt, v * (1 if j == 0 else 0.8), t_off=nxt + 0.05, log=f'cut {k + 1}: low {nt}' if j == 0 else None)
# ---- shot 2, the architect at the window: the motif (a rising fifth, falling steps)
for t, nt, v in [(CUT[0], 'B4', 0.29), (4.30, 'F#5', 0.28), (5.06, 'E5', 0.25), (5.95, 'D5', 0.23)]:
    pno(t, nt, v, t_off=CUT[1] + 0.05)
# ---- shots 3-6: the drawing figure, shot by shot denser and higher
FIG = [
    (CUT[1], CUT[2], ['G3', 'D4', 'F#4', 'B4', 'G3', 'D4', 'F#4', 'D5'], (0.17, 0.24)),
    (CUT[2], CUT[3], ['G3', 'D4', 'E4', 'B4', 'G3', 'D4', 'F#4', 'B4'], (0.22, 0.29)),
    (CUT[3], CUT[4], ['A3', 'E4', 'G4', 'B4', 'A3', 'E4', 'B4', 'D5'], (0.27, 0.34)),
    (CUT[4], CUT[5], ['C#4', 'E4', 'A4', 'E4', 'A4', 'B4', 'A4', 'C#5', 'E5', 'B4', 'E5', 'A5'], (0.26, 0.34)),
]
# each shot's figure starts on the cut with its strongest note and relaxes toward the next cut (a wave whose crest is
# the cut); from shot to shot the whole figure is louder, higher and denser
for t0, t1, notes, (v0, v1) in FIG:
    step = (t1 - t0) / len(notes)
    for k, nt in enumerate(notes):
        u = k / (len(notes) - 1)
        acc = 1.25 if k == 0 else 1.06 if k % 4 == 0 else 1.0
        if k == len(notes) - 1: acc = 0.8
        t = t0 + k * step + (0 if k == 0 else rng.normal(0, 0.004))      # a player, not a sequencer
        pno(t, nt, (v1 + (v0 - v1) * u) * acc, t_off=t1 + 0.04, log='figure' if k == 0 else None)
# ---- shot 7, the light grid: one wide, luminous chord, rolled upward from the cut
# (the grid appears at once: a hand's natural spread of a few milliseconds, the weight in the bass)
for k, (nt, v) in enumerate([('G1', 0.33), ('D2', 0.26), ('B2', 0.24), ('F#3', 0.23), ('A3', 0.23), ('C#4', 0.23),
                              ('F#4', 0.23), ('A4', 0.23), ('B5', 0.22)]):
    pno(CUT[5] + k * 0.002, nt, v, t_off=CUT[6] + 0.06, damp=0.22, log='light grid chord' if k == 0 else None)
# ---- shot 8, the line: one clear note
pno(CUT[6], 'A5', 0.33, log='the line: A5')
pno(CUT[6] + 0.004, 'A4', 0.17)
# ---- the pen: one phrase, the notes spaced wider and wider as the drawing slows (IOI 0.42 s x 1.12^k)
ts = 16.40 + np.concatenate([[0], np.cumsum(0.42 * 1.12 ** np.arange(13))])
MEL = ['A4', 'E5', 'D5', 'F#5', 'A5', 'F#5', 'C#5', 'D5', 'B4', 'D5', 'F#5', 'E5', 'B4', 'A4']
VEL = [0.27, 0.25, 0.24, 0.26, 0.28, 0.25, 0.23, 0.23, 0.24, 0.22, 0.24, 0.22, 0.21, 0.20]
for t, nt, v in zip(ts, MEL, VEL):
    pno(t + rng.normal(0, 0.006), nt, v)
LOG.append((16.40, 'A4', 'the pen: phrase starts (14 notes, ritardando to %.2f s)' % ts[-1]))
for t, notes in [(16.40, [('D2', 0.17), ('A2', 0.13)]), (ts[5], [('B1', 0.17), ('F#2', 0.12)]), (ts[8], [('G1', 0.17), ('D2', 0.12)]),
                 (24.00, [('E2', 0.15), ('B2', 0.11)]), (26.40, [('D2', 0.15)])]:
    for nt, v in notes: pno(t, nt, v)
# ---- the arrival: a soft, open Dmaj9, rolled
for k, (nt, v) in enumerate([('D2', 0.19), ('A3', 0.17), ('E4', 0.19), ('A4', 0.16), ('C#5', 0.15)]):
    pno(ARRIVE + k * 0.035, nt, v, log='arrival: Dmaj9' if k == 0 else None)

# ================================================================== resonant tones (the bass's warmth), glass, air
TB = [(0.0, 'B1'), (CUT[0], 'G1'), (CUT[1], 'E1'), (CUT[2], 'C2'), (CUT[3], 'A1'), (CUT[4], 'F#1'), (CUT[5], 'G1'),
      (CUT[6], None), (16.40, 'D2'), (19.07, 'B1'), (21.57, 'G1'), (24.0, 'E2'), (26.4, 'D2'), (END_T, None)]
for (t0, nt), (t1, _) in zip(TB[:-1], TB[1:]):
    if nt is None: continue
    a0 = max(0.0, t0 - 0.3); n = int((t1 + 0.6 - a0) * SR)
    pts = [(0, 0), (t0 + 0.15 - a0, 1), (t1 - a0, 1), (t1 + 0.6 - a0, 0)]
    if t0 >= 26.4: pts = [(0, 0), (1.0, 1), (t1 - a0, 1), (t1 + 0.6 - a0, 0)]
    place(tones, tone(hz(m(nt)), n, pts, rng, partials=((1, 1.0), (2, 0.25), (3, 0.05)), beat_hz=0.2), a0)
tones *= env([(0, 0), (1.0, 0.6), (14.7, 1.0), (15.5, 1.0), (15.7, 0.0), (16.3, 0.0), (17.5, 0.6), (30, 0.8), (36, 0.6), (38, 0.5)], NR)[:, None]

# glass: the first shot's light (a faint F#6), the shimmer of the luminous lines (shots 5-7), the line's pure A
# (15.5-20), and the watercolour of the materialising drawing (27.5-33)
n = int(4.0 * SR); place(glass, glass_tone(hz(m('F#6')), n, [(0, 0), (1.2, 0.25), (3.3, 0.5), (3.6, 0.15), (4.0, 0)], rng), 0.2)
SH = [(CUT[3] + 0.3, CUT[4] - 0.1, ['A6', 'E6', 'B6', 'D7', 'G6'], 6.0), (CUT[4] + 0.3, CUT[5] - 0.1, ['F#6', 'A6', 'C#7', 'E7', 'B6'], 12.0),
      (CUT[5] + 0.3, CUT[6] + 0.1, ['G6', 'B6', 'D7', 'F#7', 'A6', 'C#7'], 22.0),      # (the shimmer follows the chord)
      (27.6, ARRIVE + 0.6, ['E6', 'G#6', 'B6', 'F#7', 'E7'], 5.0)]
for t0, t1, notes, rate in SH:
    t = t0
    while True:
        t += rng.exponential(1 / rate)
        if t >= t1: break
        u = (t - t0) / (t1 - t0)
        g = grain(hz(m(notes[rng.integers(len(notes))])) * (2 if rng.random() < 0.15 else 1), rng.uniform(0.05, 0.16), rng)
        place(glass, mpan(g * rng.uniform(0.3, 1.0) * (0.4 + 0.6 * u) * 0.10, rng.uniform(-0.8, 0.8)), t)
n = int(5.6 * SR)
place(glass, glass_tone(hz(m('A5')), n, [(0, 0), (0.14, 1.0), (1.2, 0.85), (3.0, 0.5), (5.6, 0.0)], rng) * 0.5, CUT[6] - 0.02)
place(glass, glass_tone(hz(m('A6')), n, [(0, 0), (0.25, 0.6), (1.5, 0.4), (3.5, 0.15), (5.6, 0.0)], rng) * 0.22, CUT[6])
LOG.append((CUT[6], 'A5/A6', 'the line: glass tone, held then fading by 21 s'))
n = int(6.5 * SR)
place(glass, glass_tone(hz(m('G#6')), n, [(0, 0), (2.0, 0.3), (4.0, 0.4), (4.7, 0.0), (6.5, 0)], rng) * 0.3, 27.5)
place(glass, glass_tone(hz(m('A6')), int(6.0 * SR), [(0, 0), (0.8, 0.35), (3.5, 0.2), (6.0, 0)], rng) * 0.3, ARRIVE - 0.1)
for t, nt, v in [(31.0, 'E7', 0.35), (31.65, 'B6', 0.3), (ARRIVE + 0.02, 'A6', 0.3)]:
    place(glass, mpan(crystal(hz(m(nt)), v, rng).mean(1), rng.uniform(-0.5, 0.5)) * 0.5, t)

# air: the gallery's own breath, under everything (pink-ish, soft, slowly moving)
nz = rng.standard_normal((NR, 2))
nz = circ_filter(nz, lambda f: bwg(f, lo=90, hi=9000, order=2) / (f / 100.0) ** 0.6)
nz /= nz.std()
mv = 1 + 0.25 * smooth_rand(NR, 0.3, rng)
air += nz * (mv * env([(0, 0), (0.6, 0.7), (14.8, 1.0), (15.5, 0.8), (17, 0.6), (30, 0.8), (36, 0.8)], NR))[:, None] * 0.004

# ================================================================== mix
pf = P.finish(pn_far)
pn = P.finish(pn_near) + lp(pf, 5000, 1) * 1.0
SECW = {'cb': 0.5, 'vc': 0.75, 'vla': 0.95, 'vln2': 1.0, 'vln1': 1.1}     # the low strings support, never weigh
st_bright = sum(section_body(SEC[k], k, tasto=6500) * SECW[k] for k in SEC)
st_dark = sum(section_body(SEC[k], k, tasto=2800) * SECW[k] for k in SEC)
strings = (st_bright * BRIGHT[:, None] + st_dark * (1 - BRIGHT[:, None]) * 1.2) * DYN[:, None]
# the bow hair on the strings: a breath of noise that follows the ensemble's dynamic
strings += bp(rng.standard_normal((NR, 2)), 2500, 9000, 2) * (DYN ** 1.5 * 0.012)[:, None]
ir = gallery_ir(np.random.default_rng(7))
G = dict(piano=2.6, strings=0.20, glass=0.55, tones=0.05, air=1.0)
dry = dict(piano=pn * G['piano'], strings=strings * G['strings'], glass=glass * G['glass'], tones=tones * G['tones'], air=air)
far_wet = pf * 0.9          # the first shot's blurred lights: mostly room
send = dry['piano'] * 0.30 + dry['strings'] * 0.50 + dry['glass'] * 0.75 + dry['tones'] * 0.25 + dry['air'] * 0.2 + far_wet
wet = conv_lin(send, ir)
mix = dry['piano'] * 0.85 + dry['strings'] * 0.75 + dry['glass'] * 0.5 + dry['tones'] + dry['air'] * 0.6 + wet * 0.42
mix = hp(mix, 30, 2)
mix = peq(mix, 230, -2.0, 0.8)                 # clear the low mids (bass strings, piano bass and room build up)
mix = shelf(mix, 6000, 3.0, 'high')            # and open the top: air, the luminous edge
mix = mix[:N]
# the end: the site fades the score out over its last 3.8 s; a gentle fade of the last second keeps the file clean
mix *= env([(0, 1), (TOTAL - 1.0, 1), (TOTAL, 0)], N)[:, None]

TARGET = -20.0; CEIL = -3.3
g = dB(TARGET - lufs(mix))
for _ in range(4):
    lg = limiter_gain(mix * g, CEIL, rel=0.6)
    g *= dB(TARGET - lufs(mix * g * lg[:, None]))
lg = limiter_gain(mix * g, CEIL, rel=0.6)
master = mix * g * lg[:, None]
np.save(os.path.join(OUT, 'score_intro_stems.npy'), np.stack([dry['piano'][:N], dry['strings'][:N], dry['glass'][:N], wet[:N]]).astype(np.float32) * g)
write_wav(os.path.join(OUT, 'score_intro.wav'), master)
info = dict(lufs=lufs(master), lufs_own=lufs_own(master), true_peak=true_peak_db(master),
            limiter_max_gr_db=float(20 * np.log10(lg.min())), limiter_gr_over_0_5db_s=float(np.sum(lg < dB(-0.5)) / SR),
            master_gain_db=float(20 * np.log10(g)),
            limiter_regions_s=[round(float(a), 2) for a in np.flatnonzero(np.diff((lg < dB(-0.5)).astype(int)) != 0) / SR],
            events=sorted(LOG))
json.dump(info, open(os.path.join(OUT, 'score_intro.json'), 'w'), indent=1)
print(json.dumps({k: v for k, v in info.items() if k != 'events'}, indent=1))
