# v3 sound pass: the opening score (16.5 s, cut-synchronised, intense string writing) and the line (9.2 s: the solo
# violin's held note carried over the cut, dissolving into harmonics and then into the museum's room tone).
# Rendered as ONE 25.7 s timeline and split at 16.500 s, so the join is sample-continuous.
#
# Sources: VSCO 2 Community Edition string and percussion recordings (CC0 1.0, Versilian Studios), played by
# v3_lib.Library; the bowed-string physical model in v3_bow.py (ponticello tremolo layers, glissando cluster, scratch,
# col legno, harmonics); synthesised sub thumps; and, for the last seconds of the line, the project's own museum loop
# (so the loop can start at the line's last sample). All composition is original.
#
# Environment: VSCO_DIR (VSCO 2 CE checkout), V3_SOUND_OUT (output folder), MUSEUM_LOOP (the loop WAV the site's
# museum_loop.ogg/.mp3 were encoded from), LOOP_GAIN_SITE (gain the site applies to the loop, main.ts: 1.6).
import os, sys, json
import numpy as np, scipy.signal as ss
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from v3_lib import *
import v3_bow as bow

OUT = os.environ.get('V3_SOUND_OUT', '/tmp/claude-0/s/794546843775/scratchpad/v3/sound')
WORK = os.path.join(OUT, 'work'); os.makedirs(WORK, exist_ok=True)
LOOP = os.environ.get('MUSEUM_LOOP', '/tmp/claude-0/s/794546843775/scratchpad/v2/sound/museum_loop_48k.wav')
LOOP_GAIN_SITE = float(os.environ.get('LOOP_GAIN_SITE', '1.6'))

CUTS = [0.600, 4.300, 7.300, 10.300, 13.500]
T1, T2 = 16.5, 9.2
N1, N2 = int(T1 * SR), int(round(T2 * SR)); N = N1 + N2
NT = N + 3 * SR                                    # render margin (reverb tails beyond the end are discarded)
TARGET_LUFS = -17.0                                # opening, integrated
CEIL = -1.3                                        # dBTP ceiling of the limiter (delivery requirement: <= -1)

rng = np.random.default_rng(20261211)
L = Library(os.path.join(WORK, 'vsco_index.json'), seed=11)
BUS = ['vln1', 'vln2', 'vla', 'vc', 'cb', 'solo', 'mdl', 'perc', 'fx', 'air']
B = {k: np.zeros((NT, 2)) for k in BUS}
ACCENTS = []                                       # (cut time, description) for the notes


# ------------------------------------------------------------------ helpers
def tasto(y, f=1700.0):
    """sul tasto: bowing over the fingerboard - fewer upper partials, a softer, veiled tone"""
    return peq(lp(y, f, 2), 300, 1.5, 0.7)


def pont(y, f0, amt=1.0):
    """sul ponticello: bowing at the bridge - the fundamental recedes, the upper partials and noise come forward"""
    z = shelf(hp(y, f0 * 1.35, 2), 3200, 7.0, 'high')
    z = peq(z, 5200, 4.0, 1.2)
    return y * (1 - amt) + z * amt * 1.25


HUM = np.random.default_rng(99)


def sn(inst, art, note, t, dur, vel, bus=None, rel=0.3, attack=None, gain=1.0, fx=None, envp=None, hum=None, **kw):
    """sample note -> bus. envp: keyframes [(t_rel, gain)] applied over the note (crescendo, sfp...).
    Short notes are humanised: an ensemble never plays exactly on the grid (timing sd 5 ms, level sd 0.6 dB)."""
    midi = m(note) if isinstance(note, str) else note
    if hum is None: hum = art in ('spic', 'pizz')
    if hum:
        t = t + float(np.clip(HUM.normal(0, 0.005), -0.012, 0.012)); gain = gain * dB(HUM.normal(0, 0.6))
    y = L.note(inst, art, midi, dur, vel, rel, attack, **kw) * gain
    if envp is not None: y = y * env(envp, len(y), -PRE / SR)[:, None]
    if fx is not None: y = fx(y)
    place(B[bus or inst], y, t)
    return y


def accent_place(bus, y, t, frac=0.3, rise=False, lead=0.006):
    """place an accent layer so that its attack lands exactly at t. Percussion: where it first reaches frac of its
    peak. Bowed/plucked string recordings take 40-70 ms to speak; for an aggressive sforzando the sample is entered
    `lead` seconds before its steepest rise (a 2 ms fade-in), so the bite of the bow lands on the cut."""
    if y.ndim == 1: y = np.stack([y, y], -1)
    mono = np.abs(y).max(1)
    w = mono[:int(0.2 * SR)]
    if rise:
        e = np.convolve(w, np.ones(48) / 48, 'same')
        s0 = max(0, int(np.argmax(np.diff(e))) - int(lead * SR))
        y = y[s0:].copy(); k = int(0.002 * SR); y[:k] *= np.linspace(0, 1, k)[:, None] ** 2
        i = 0
    else:
        i = int(np.argmax(w >= frac * w.max()))
    place(B[bus], y, t - i / SR, onset=False)


PERC = {}
def perc(rel, semis=0.0):
    """a VSCO percussion recording, onset-trimmed, optionally re-pitched by resampling"""
    key = (rel, semis)
    if key not in PERC:
        x = read_wav(os.path.join(VSCO, rel)); L.used.add(rel)
        x = x[max(0, onset_index(x, -40) - int(0.002 * SR)):]
        if semis:
            r = 2 ** (semis / 12); x = ss.resample(x, int(len(x) / r), axis=0)
        PERC[key] = x / (np.abs(x).max() + 1e-9)
    return PERC[key].copy()


TIMP_D3 = 'Percussion/Timpani/Timpani3_Hit_v4_rr1_Sum.wav'        # drum 3 is tuned near C#3/D3 (142.5 Hz): +0.5 st
TIMP_D3b = 'Percussion/Timpani/Timpani3_Hit_v4_rr2_Sum.wav'
TIMP_D3s = 'Percussion/Timpani/Timpani3_Hit_v3_rr1_Sum.wav'
TIMP_LO = 'Percussion/Timpani/Timpani1_Hit_v3_rr1_Sum.wav'         # drum 1 near F2 (89.8 Hz): -3.5 st -> D2
TIMP_ROLL = 'Percussion/Timpani/Rolls/Timpani3_Roll_v5_rr1_Sum.wav'
BD = lambda v, rr=1: f'Percussion/BDrumNewhit_v{v}_rr{rr}_Sum.wav'
GONG = 'Percussion/gongHit_mf.wav'
GONG_P = 'Percussion/gongHit_p.wav'

IR = {k: bow.body_ir(k, np.random.default_rng(i + 3)) for i, k in enumerate(['violin', 'viola', 'cello', 'bass'])}


def model_note(bus, y, t, p=0.0, gain=1.0):
    """physical-model layers go to their own bus (bus argument kept for the score's readability)"""
    place(B['mdl'], mpan(y * gain, p), t, onset=False)


def crt(points, dur):
    """dynamic control at the model's internal rate"""
    return bow.ctrl(points, int(dur * bow.SRI))


# ================================================================== THE SCORE
# key centre D (Phrygian colour: the Eb semitone above is the tension); tempo map follows the cuts.
# ------------------------------------------------------------------ 0.000-0.600 black: a held breath
# low drone fades in from nothing, sul tasto; then a ponticello tremolo swells from niente into the first cut
sn('cb', 'susnv', 'D1', 0.0, 4.35, 0.45, attack=0.5, rel=0.1, fx=lambda y: tasto(y, 700), envp=[(0, 0), (0.5, 1.0), (0.6, 1.0)])
sn('vc', 'sus', 'D2', 0.04, 4.3, 0.35, attack=0.5, rel=0.1, fx=lambda y: tasto(y, 900), envp=[(0, 0), (0.55, 0.9)])
for note in ['D6', 'Eb6']:
    sn('vln', 'trem', note, 0.10, 0.495, 0.75, bus='vln1', attack=0.05, rel=0.006,
       envp=[(0, 0.0), (0.2, 0.06), (0.38, 0.35), (0.5, 1.0)], fx=lambda y, n=note: pont(y, hz(m(n))), gain=0.8)
d = crt([(0, 0), (0.25, 0.1), (0.42, 0.5), (0.5, 1.0)], 0.505)
for f, p in [(hz(86), -0.5), (hz(87), -0.35)]:
    y = bow.pont_trem(f, 0.505, rng, d, ir=IR['violin'], rate=14)
    y[-int(0.005 * SR):] *= np.linspace(1, 0, int(0.005 * SR))
    model_note('vln1', y, 0.095, p, gain=0.2)


# ------------------------------------------------------------------ the accents on the cuts
def damped(x, ring, fade=0.35):
    """the timpanist (or bass drummer) muffles the head after `ring` seconds"""
    e = np.ones(len(x)); a = int(ring * SR); b = int(fade * SR)
    if a < len(x):
        k = min(b, len(x) - a); e[a:a + k] = np.cos(np.linspace(0, np.pi / 2, b))[:k] ** 2; e[a + k:] = 0
    return x * e[:, None]


def hit(t, size, low=True, gong=None, legno=False, bartok=False, scr=True, chord=('D5', 'Eb5'), vla=('A3', 'Bb3'), sfp=True, ring=1.3):
    """a sforzando accent: timpani + bass drum + sub, strings spiccato/sforzando-piano, overpressure scratch,
    optional col legno and Bartok (snap) pizzicato. size 0..1"""
    s = size
    # timpani on D3 (and the low drum on D2 for the big ones)
    accent_place('perc', damped(stpan(perc(TIMP_D3 if s > 0.6 else TIMP_D3s, 0.5), -0.05, 0.5), ring) * 0.9 * (0.55 + 0.45 * s), t)
    if low: accent_place('perc', damped(stpan(perc(TIMP_LO, -3.5), -0.15, 0.5), ring) * 0.7 * s, t)
    accent_place('perc', damped(stpan(perc(BD(min(7, 3 + int(4 * s)), 1 + int(t * 10) % 2)), -0.2, 0.6), ring + 0.3) * (0.4 + 0.5 * s), t)
    accent_place('perc', mpan(sub_thump(1.6, rng, 62, 36, 0.35 + 0.25 * s, click=0.4), 0.0) * 0.55 * s, t)
    if gong: accent_place('perc', stpan(perc(gong), -0.3, 0.8) * 0.22 * s, t)
    # strings: spiccato on the beat in every section, plus sforzando-piano sustains
    for inst, notes, bus, v in [('cb', ['D1', 'D2'], 'cb', 1.0), ('vc', ['D2', 'D3'], 'vc', 1.0), ('vla', list(vla), 'vla', 0.95),
                                ('vln', list(chord), 'vln2', 0.95)]:
        for k, nt in enumerate(notes):
            y = L.note(inst, 'spic', m(nt), 0.25, v * (0.75 + 0.25 * s), rel=0.35)
            accent_place(bus, y * (0.5 + 0.2 * s), t, rise=True)
            if sfp:
                y = L.note(inst, 'susnv' if inst == 'cb' else 'sus', m(nt), 1.2, 0.95, rel=0.5)
                y = y * env([(0, 1.0), (0.12, 0.45), (0.45, 0.16), (1.2, 0.1)], len(y), -PRE / SR)[:, None]
                accent_place(bus, y * (0.35 + 0.25 * s), t, rise=True, lead=0.012)
    if scr:
        for f, ir, p, g in [(hz(38), IR['cello'], -0.15, 0.5), (hz(50), IR['cello'], 0.25, 0.35), (hz(62), IR['viola'], -0.3, 0.25)]:
            y = bow.scratch(f, 0.32, rng, ir=ir, force=2.5 + 1.5 * s)
            accent_place('fx', mpan(y / (np.abs(y).max() + 1e-9) * g * s, p), t)
    if legno:
        for nt, p in [('D5', -0.5), ('Eb5', -0.25), ('A4', 0.15), ('D4', 0.25)]:
            y = bow.col_legno(hz(m(nt)), rng, ir=IR['violin' if m(nt) > 66 else 'viola'])
            accent_place('fx', mpan(y / (np.abs(y).max() + 1e-9) * 0.30, p), t)
    if bartok:
        for inst, nt, bus in [('vc', 'D2', 'vc'), ('cb', 'D1', 'cb'), ('vc', 'D3', 'vc')]:
            y = L.note(inst, 'pizz', m(nt), 0.8, 1.0, rel=0.4)
            accent_place(bus, y * 0.33, t, rise=True)
            # the snap: the string slapping the fingerboard (a short, bright crack with a low knock)
            c = wood_click(rng, 0.05, 1800, 0.0035) + 0.5 * sub_thump(0.05, rng, 160, 120, 0.01)
            accent_place('fx', mpan(c / np.abs(c).max() * 0.35, 0.35), t)


hit(CUTS[0], 1.0, gong=GONG, scr=True, legno=False, bartok=False, chord=('D5', 'Eb5'), vla=('A3', 'Bb3'), ring=3.0)
ACCENTS.append((CUTS[0], 'timpani D3+D2, bass drum, sub, gong; tutti spiccato + sfp (D/Eb/A/Bb); scratch'))

# ------------------------------------------------------------------ 0.600-4.300 wide: the architect at the window (mystery)
# drone continues; a heartbeat in the low strings (da-DUM) on a 0.4625 s pulse whose 8th beat is the next cut
beat = 3.7 / 8
for k in (2, 4, 6):
    tb = CUTS[0] + k * beat
    for inst, nt in [('vc', 'D2'), ('cb', 'D1')]:
        sn(inst, 'spic', nt, tb - 0.15, 0.12, 0.55, rel=0.25, gain=0.45)
        sn(inst, 'spic', nt, tb, 0.2, 0.8, rel=0.35, gain=0.65)
    accent_place('perc', stpan(perc(TIMP_LO, -3.5), -0.15, 0.5) * 0.28, tb)
# a low cello line, legato: D3 - Eb3 - C#3 (resolving onto the D of the next accent)
for nt, t0, t1 in [('D3', CUTS[0] + 2 * beat, CUTS[0] + 4 * beat), ('Eb3', CUTS[0] + 4 * beat, CUTS[0] + 6 * beat), ('C#3', CUTS[0] + 6 * beat, CUTS[1])]:
    sn('vc', 'sus', nt, t0, t1 - t0 + 0.03, 0.6, attack=0.10, rel=0.12, gain=0.85, fx=lambda y: tasto(y, 2600),
       envp=[(0, 0.7), (0.4, 1.0), (t1 - t0, 0.85)])
# violas: ponticello tremolo on the semitone A4/Bb4, two swells, the second into the cut
for nt in ['A4', 'Bb4']:
    sn('vla', 'trem', nt, 1.0, CUTS[1] - 1.0 - 0.005, 0.6, attack=0.4, rel=0.006, gain=2.2,
       envp=[(0, 0.0), (0.4, 0.25), (1.6, 0.55), (2.4, 0.3), (3.0, 0.55), (3.295, 1.0)], fx=lambda y, n=nt: pont(y, hz(m(n)), 0.8))
# violins I: a glassy ponticello A5/Bb5 swelling from niente (model + samples)
for nt in ['A5', 'Bb5']:
    sn('vln', 'trem', nt, 2.3, CUTS[1] - 2.3 - 0.005, 0.55, bus='vln1', attack=0.6, rel=0.006, gain=1.8,
       envp=[(0, 0.0), (1.0, 0.3), (1.6, 0.5), (1.995, 1.0)], fx=lambda y, n=nt: pont(y, hz(m(n))))
d = crt([(0, 0), (1.0, 0.3), (1.6, 0.55), (2.0, 1.0)], 2.0)
for f, p in [(hz(81), -0.6), (hz(82), -0.4)]:
    y = bow.pont_trem(f, 2.0, rng, d, ir=IR['violin'], rate=12.5)
    y[-int(0.005 * SR):] *= np.linspace(1, 0, int(0.005 * SR))
    model_note('vln1', y, 2.3 - 0.005, p, gain=0.1)

# ------------------------------------------------------------------ 4.300 desk: col legno, Bartok, the ostinato starts
hit(CUTS[1], 0.7, low=False, legno=True, bartok=True, scr=False, chord=('D5', 'Eb5'), vla=('A4',), sfp=False)
ACCENTS.append((CUTS[1], 'timpani D3, bass drum, sub; col legno cluster; Bartok pizz (vc/cb); tutti spiccato'))
u = 3.0 / 16
T_BRK = CUTS[2] - 0.11                             # a breath (everyone lifts) just before the graphite macro
P2 = ['D4', 'D4', 'Eb4', 'D4', 'D4', 'Eb4', 'D4', 'F4']
ACC = {0, 3, 6}
for i in range(1, 16):
    t = CUTS[1] + i * u
    a = (i % 8) in ACC
    sn('vla', 'spic', P2[i % 8], t, 0.12, 0.92 if a else 0.6, rel=0.2, gain=1.0 if a else 0.7)
    if a:
        sn('vc', 'spic', 'D3', t, 0.15, 0.85, rel=0.25)
        if i % 8 == 0: sn('cb', 'spic', 'D2', t, 0.2, 0.9, rel=0.3)
# sustained tension above: violins II tremolo D5/Eb5 (half ponticello), crescendo to the next cut
for nt in ['D5', 'Eb5']:
    sn('vln', 'trem', nt, CUTS[1] + 0.05, T_BRK - CUTS[1] - 0.05, 0.7, bus='vln2', attack=0.25, rel=0.012, gain=1.8,
       envp=[(0, 0.15), (1.5, 0.35), (2.85, 1.0)], fx=lambda y, n=nt: pont(y, hz(m(n)), 0.45))
for nt in ['A5']:
    sn('vln', 'trem', nt, 5.8, T_BRK - 5.8, 0.7, bus='vln1', attack=0.4, rel=0.012, gain=1.6,
       envp=[(0, 0.0), (0.8, 0.4), (1.4, 1.0)], fx=lambda y, n=nt: pont(y, hz(m(n)), 0.7))
sn('cb', 'susnv', 'D1', CUTS[1], T_BRK - CUTS[1], 0.6, rel=0.012, envp=[(0, 0.5), (1.5, 0.6), (2.9, 0.9)])
sn('vc', 'trem', 'D2', CUTS[1] + 0.1, T_BRK - CUTS[1] - 0.1, 0.55, attack=0.3, rel=0.012, gain=0.6, envp=[(0, 0.3), (2.8, 1.0)])
accent_place('perc', stpan(perc(TIMP_LO, -3.5), -0.15, 0.5) * 0.35, CUTS[1] + 8 * u)

# ------------------------------------------------------------------ 7.300 graphite macro: 16ths, rising violins
hit(CUTS[2], 0.85, gong=None, scr=True, bartok=True, chord=('D5', 'Eb5', 'A5'), vla=('A3', 'Bb3'))
ACCENTS.append((CUTS[2], 'timpani D3+D2, bass drum, sub; tutti spiccato + sfp cluster; scratch; Bartok pizz'))
u16 = 3.0 / 32
P3 = ['D5', 'Eb5', 'D5', 'F5', 'D5', 'Eb5', 'D5', 'E5']
for i in range(1, 32):
    t = CUTS[2] + i * u16
    a = (i % 8) in ACC
    cres = 0.55 + 0.45 * i / 31
    sn('vln', 'spic', P3[i % 8], t, 0.07, (0.9 if a else 0.55) * cres + 0.05, bus='vln2', rel=0.15, gain=1.25 if a else 0.8)
    sn('vla', 'spic', m(P3[i % 8]) - 12, t, 0.07, (0.85 if a else 0.5) * cres + 0.05, rel=0.15, gain=1.0 if a else 0.65)
    if i % 2 == 0 and ((i // 2) % 8) in ACC:
        sn('vc', 'spic', 'D3', t, 0.12, 0.9, rel=0.25)
        sn('cb', 'spic', 'D2', t, 0.15, 0.85, rel=0.3, gain=0.8)
# violins I: a rising line A5 - Bb5 - B5 - C6, legato, crescendo
for k, nt in enumerate(['A5', 'Bb5', 'B5', 'C6']):
    t0 = CUTS[2] + k * 0.75
    sn('vln', 'sus', nt, t0, 0.78, 0.6 + 0.12 * k, bus='vln1', attack=0.06 if k else 0.02, rel=0.08 if k < 3 else 0.006,
       gain=1.7, envp=[(0, 0.6 + 0.1 * k), (0.75, 0.7 + 0.12 * k)])
sn('cb', 'susnv', 'D1', CUTS[2], 3.0, 0.75, rel=0.05, envp=[(0, 0.6), (3.0, 1.0)])
sn('vc', 'trem', 'D2', CUTS[2], 2.995, 0.7, attack=0.05, rel=0.006, gain=0.6, envp=[(0, 0.4), (3.0, 1.0)])
roll = perc(TIMP_ROLL, 0.5)[:int(1.5 * SR)]
roll = roll * env([(0, 0.05), (1.45, 1.0), (1.5, 1.0)], len(roll))[:, None]
place(B['perc'], stpan(roll, -0.05, 0.5) * 0.55, CUTS[3] - 1.5, onset=False)

# ------------------------------------------------------------------ 10.300 hand, rapid strokes: the rising cluster crescendo
hit(CUTS[3], 1.0, gong=None, scr=True, legno=True, bartok=False, chord=('D5', 'Eb5', 'A5'), vla=('A3', 'Bb3'))
ACCENTS.append((CUTS[3], 'timpani D3+D2, bass drum, sub; tutti spiccato + sfp cluster; scratch; col legno'))
T_STOP = 13.18                                     # the crescendo slams into silence here
span = T_STOP - CUTS[3]
cres = lambda t: (t - CUTS[3]) / span              # 0..1 over the section
# accelerating ostinato (violas + celli): 16ths that tighten from 94 ms to 66 ms
t = CUTS[3]; i = 0
P4 = ['D4', 'Eb4', 'D4', 'F4', 'D4', 'Eb4', 'D4', 'E4']
while True:
    iv = 0.09375 - 0.028 * cres(t) ** 1.2
    t += iv; i += 1
    if t > T_STOP - 0.03: break
    a = (i % 8) in ACC; c = cres(t)
    sn('vla', 'spic', P4[i % 8], t, 0.06, min(1, (0.85 if a else 0.5) + 0.15 * c), rel=0.12, gain=(0.85 if a else 0.55) * (0.8 + 0.4 * c))
    if a: sn('vc', 'spic', 'D3', t, 0.08, min(1, 0.8 + 0.2 * c), rel=0.15, gain=0.8 + 0.4 * c)
    if a and i % 16 == 0: sn('cb', 'spic', 'D2', t, 0.1, 0.9, rel=0.2, gain=0.9)
cr_env = [(0, 0.12), (1.2, 0.3), (2.2, 0.62), (span - 0.02, 1.0), (span, 1.0)]
# violins II: tremolo cluster rising by chromatic steps D5/Eb5/E5 -> +7 semitones
steps = 7
for base in ['D5', 'Eb5', 'E5']:
    for k in range(steps + 1):
        t0 = CUTS[3] + 0.05 + k * (span - 0.05) / (steps + 1); t1 = CUTS[3] + 0.05 + (k + 1) * (span - 0.05) / (steps + 1)
        sn('vln', 'trem', m(base) + k, t0, t1 - t0 + (0.03 if k < steps else -0.012), 0.75 + 0.03 * k, bus='vln2',
           attack=0.035 if k else 0.15, rel=0.03 if k < steps else 0.012, gain=0.8,
           envp=[(0, 0.3 + 0.7 * (k / steps) ** 1.3), (t1 - t0, 0.3 + 0.7 * ((k + 1) / steps) ** 1.3)],
           fx=lambda y, n=m(base) + k: pont(y, hz(n), 0.35 + 0.4 * k / steps))
# violins I: continuous glissando A5/Bb5/B5 -> +7 (samples read with a rising pitch curve) + model glissandi
gl = lambda n: 7.0 * (np.arange(n) / n) ** 1.25
for base in ['A5', 'Bb5', 'B5']:
    n = int(span * SR) + PRE + int(0.012 * SR)
    sn('vln', 'trem', base, CUTS[3] + 0.02, span - 0.02 - 0.012, 0.85, bus='vln1', attack=0.2, rel=0.012, gain=1.6,
       pitch_curve=gl(n), envp=cr_env, fx=lambda y, n=m(base): pont(y, hz(n), 0.5))
d = crt([(0, 0.1), (1.5, 0.4), (span - 0.05, 1.0), (span, 1.0)], span)
for base, p in [('A5', -0.6), ('Bb5', -0.45), ('C6', -0.3)]:
    pc = 2 ** (7.0 * (np.arange(len(d)) / len(d)) ** 1.25 / 12)
    y = bow.pont_trem(hz(m(base)), span, rng, d, ir=IR['violin'], rate=15, pitch_curve=pc)
    y[-int(0.012 * SR):] *= np.linspace(1, 0, int(0.012 * SR))
    model_note('vln1', y, CUTS[3] + 0.0, p, gain=0.15)
# violas tremolo A4/Bb4 rising by steps; celli/basses tremolo with the Eb rub; timpani roll crescendo
for base in ['A4', 'Bb4']:
    for k in range(5):
        t0 = CUTS[3] + 0.6 + k * (span - 0.6) / 5; t1 = CUTS[3] + 0.6 + (k + 1) * (span - 0.6) / 5
        sn('vla', 'trem', m(base) + k, t0, t1 - t0 + (0.03 if k < 4 else -0.012), 0.8, attack=0.04 if k else 0.3,
           rel=0.03 if k < 4 else 0.012, gain=0.6, envp=[(0, 0.35 + 0.65 * k / 5), (t1 - t0, 0.35 + 0.65 * (k + 1) / 5)])
for inst, nt, g in [('vc', 'D3', 0.6), ('vc', 'Eb3', 0.45), ('cb', 'D2', 0.6), ('vc', 'D2', 0.55)]:
    sn(inst, 'trem', nt, CUTS[3] + 0.05, span - 0.05 - 0.012, 0.85, attack=0.2, rel=0.012, gain=g, envp=cr_env)
sn('cb', 'susnv', 'D1', CUTS[3], span - 0.012, 0.9, rel=0.012, envp=cr_env)
roll = perc(TIMP_ROLL, 0.5)
rl = int((span - 1.0) * SR)
roll = roll[int(0.3 * SR):int(0.3 * SR) + rl] * env([(0, 0.15), ((span - 1.0) * 0.6, 0.5), (span - 1.0 - 0.012, 1.0), (span - 1.0, 0.0)], rl)[:, None]
place(B['perc'], stpan(roll, -0.05, 0.5) * 0.75, T_STOP - (span - 1.0), onset=False)
# three hammer blows inside the last second (bass drum + low strings), the last one just before the stop
for tb, g in [(12.42, 0.6), (12.74, 0.75), (13.02, 0.9)]:
    accent_place('perc', stpan(perc(BD(6, 1 + int(tb * 7) % 2)), -0.05, 0.6) * 0.5 * g, tb)
    for inst, nt in [('vc', 'D2'), ('cb', 'D1'), ('vla', 'D3')]:
        accent_place(inst, L.note(inst, 'spic', m(nt), 0.12, 1.0, rel=0.1) * g, tb, rise=True)

# ------------------------------------------------------------------ 13.180-13.500 silence; 13.500 the line: one violin
hit(CUTS[4], 0.55, low=True, gong=GONG_P, scr=False, legno=False, bartok=True, chord=(), vla=(), sfp=False)
ACCENTS.append((CUTS[4], 'low timpani D2 + D3, bass drum, sub, soft gong; Bartok pizz (vc/cb); solo violin sfz entry'))
# the solo violin, exposed: a sforzando tremolo sul ponticello on D6, trembling, that slows into a held note and
# drifts sul tasto; it carries over the end of the film into the line file
T5 = CUTS[4]
solo_trem = L.note('solo', 'trem', m('D6'), 2.6, 0.85, rel=0.9)
solo_trem = solo_trem * env([(0, 1.0), (0.06, 0.75), (0.35, 0.38), (1.4, 0.34), (2.2, 0.3), (3.4, 0.0)], len(solo_trem), -PRE / SR)[:, None]
solo_trem = pont(solo_trem, hz(m('D6')), 0.9)
accent_place('solo', solo_trem * 0.85, T5, rise=True)
# the held note (arco, vibrato): enters under the tremolo, then the bow moves from the bridge to the fingerboard
HOLD = 9.0
solo_sus = L.note('solo', 'sus', m('D6'), HOLD, 0.25, rel=1.2, attack=0.9, layer_vel=0.2)
ns = len(solo_sus)
# 'trembling': small irregular bow-pressure fluctuation (7-9 Hz) that calms as the note settles
wob = np.interp(np.arange(ns), np.linspace(0, ns, 40), rng.standard_normal(40))
tr = 1 + 0.10 * np.sin(2 * np.pi * np.cumsum(7.6 + 1.0 * wob) / SR) * env([(0, 1), (2.5, 1), (5, 0.3)], ns)
solo_sus = solo_sus * tr[:, None]
fpo = lambda f: bw(f, lo=hz(m('D6')) * 1.3) * (1 + 1.6 * bw(f, lo=3000)) * 1.2
fta = lambda f: bw(f, hi=2400, order=2) * (1 + 0.5 * bw(f, hi=1600))
solo_sus = stft_morph(solo_sus, [fpo, fpo, fta, fta], [0, 0.9, 2.6, 30])
solo_sus = solo_sus * env([(0, 1.0), (2.0, 1.0), (3.0, 1.1), (5.0, 1.0), (6.5, 0.55), (8.0, 0.18), (9.5, 0.0)], ns, -PRE / SR)[:, None]
place(B['solo'], solo_sus * 1.25, T5 + 0.75)
# a ponticello model layer under the first seconds: the glassy, whistling edge near the bridge
d = crt([(0, 1.0), (0.3, 0.45), (1.5, 0.35), (2.4, 0.0)], 2.4)
y = bow.pont_trem(hz(m('D6')), 2.4, rng, d, ir=IR['violin'], rate=11, beta=0.028)
model_note('solo', y, T5, -0.05, gain=0.2)
# a cushion underneath that will recede in the line file: basses and celli sul tasto, violas on the open fifth
sn('cb', 'susnv', 'D1', T5 + 0.25, 7.0, 0.4, attack=1.2, rel=2.0, gain=2.5, fx=lambda y: tasto(y, 500), envp=[(0, 0.5), (2.5, 0.6), (4.5, 0.3), (7.0, 0.12)])
sn('vc', 'sus', 'D2', T5 + 0.4, 6.5, 0.3, attack=1.5, rel=2.0, gain=2.5, fx=lambda y: tasto(y, 700), envp=[(0, 0.4), (2.5, 0.45), (4.5, 0.2), (6.5, 0.08)])
sn('vla', 'sus', 'A3', T5 + 0.9, 5.8, 0.25, attack=1.8, rel=2.0, fx=lambda y: tasto(y, 1100), gain=1.5,
   envp=[(0, 0.4), (2.0, 0.45), (4.0, 0.2), (5.8, 0.05)])

# ------------------------------------------------------------------ the line file (16.5-25.7): harmonics, then the room
tl = lambda x: T1 + x
f_env = env([(0, 0), (tl(1.6), 0), (tl(3.2), 0.55), (tl(4.6), 0.45), (tl(6.4), 0.12), (tl(7.6), 0.0)], NT)
fl = bow.flageolet(hz(m('D7')), NT / SR, rng, f_env)
B['air'] += mpan(fl * 0.06, -0.05)
f_env2 = env([(0, 0), (tl(3.0), 0), (tl(4.2), 0.35), (tl(5.6), 0.15), (tl(6.8), 0.0)], NT)
fl2 = bow.flageolet(hz(m('A7')), NT / SR, rng, f_env2)
B['air'] += mpan(fl2 * 0.03, 0.15)

# ================================================================== MIX
PAN = {'vln1': (-0.5, 0.6), 'vln2': (-0.22, 0.6), 'vla': (0.05, 0.6), 'vc': (0.25, 0.6), 'cb': (0.35, 0.5)}
GAIN = {'vln1': 0.0, 'vln2': -1.0, 'vla': -1.0, 'vc': 0.0, 'cb': 0.5, 'solo': 5.0, 'mdl': 0.0, 'perc': -3.0, 'fx': -3.0, 'air': 0.0}
SEND = {'vln1': 0.40, 'vln2': 0.38, 'vla': 0.36, 'vc': 0.33, 'cb': 0.30, 'solo': 0.42, 'mdl': 0.45, 'perc': 0.34, 'fx': 0.30, 'air': 0.65}
dry = {}
for k in BUS:
    x = B[k]
    if k in PAN: x = stpan(x, *PAN[k])
    dry[k] = x * dB(GAIN[k])
# the silence: everyone stops (timpani and drums muffled) between the stop and the last cut
sil = env([(0, 1), (T_STOP, 1), (T_STOP + 0.05, 0), (CUTS[4] - 0.012, 0), (CUTS[4] - 0.008, 1)], NT)[:, None]
for k in BUS: dry[k] = dry[k] * sil
send = sum(dry[k] * SEND[k] for k in BUS)
hall = convolve(send, hall_ir(np.random.default_rng(7)))
# the strategic silence: the hall is drawn back quickly after the stop (as a cinematic cut-off), then reopens for the violin
gate = env([(0, 1), (T_STOP + 0.01, 1), (T_STOP + 0.12, 0.04), (CUTS[4] - 0.01, 0.04), (CUTS[4] + 0.02, 1)], NT)
hall *= gate[:, None]
mix = sum(dry.values()) + hall * dB(-1.5)
# by the end of the line file every musical tail has gone: only the room continues into the loop
mix *= env([(0, 1), (T1 + 6.2, 1), (T1 + 8.4, 0)], NT)[:, None]
# gentle bus EQ: keep the sub under control, a touch of air
mix = hp(mix, 28, 2)
mix = shelf(mix, 9000, 1.0, 'high')

np.savez_compressed(os.path.join(WORK, 'stems_v3.npz'), **{k: (dry[k][:N]).astype(np.float32) for k in BUS}, hall=hall[:N].astype(np.float32))

# ------------------------------------------------------------------ master: one static gain + a true-peak limiter
mix = mix[:N]
G = dB(TARGET_LUFS - lufs(mix[:N1]))
for _ in range(4):
    lg = limiter_gain(mix * G, CEIL)
    G *= dB(TARGET_LUFS - lufs((mix * G * lg[:, None])[:N1]))
lg = limiter_gain(mix * G, CEIL)
master = mix * G * lg[:, None]

# the room: the last seconds of the museum loop at the site's playback gain, so the loop continues seamlessly
loop = read_audio(LOOP) if not LOOP.endswith('.wav') else read_wav(LOOP)
K = int(8.0 * SR)
room = loop[-K:] * LOOP_GAIN_SITE
room_env = env([(0, 0), (1.0, 0.0), (4.8, 1.0), (8.0, 1.0)], K)
master[N - K:] += room * room_env[:, None]

opening, line = master[:N1], master[N1:]
assert len(opening) == 792000 and len(line) == 441600
write24(os.path.join(OUT, 'opening_score_48k.wav'), opening)
write24(os.path.join(OUT, 'line_48k.wav'), line)
import subprocess
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', os.path.join(OUT, 'line_48k.wav'), '-c:a', 'libmp3lame', '-b:a', '192k', os.path.join(OUT, 'line.mp3')], check=True)
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', os.path.join(OUT, 'line_48k.wav'), '-c:a', 'libvorbis', '-q:a', '6', os.path.join(OUT, 'line.ogg')], check=True)
gr = 20 * np.log10(lg)
print('limiter GR (dB) by region: ' + ' '.join(f'{a:.1f}-{b:.1f}:{gr[int(a * SR):int(b * SR)].min():.1f}' for a, b in
      [(0, 0.55), (0.55, 1.0), (1.0, 4.25), (4.25, 4.7), (4.7, 7.25), (7.25, 7.7), (7.7, 10.25), (10.25, 10.7), (10.7, 13.45), (13.45, 14), (14, 25.7)]))
info = dict(master_gain_db=20 * np.log10(G), limiter_max_gr_db=float(20 * np.log10(lg.min())),
            limiter_gr_over_1db_ms=float(np.sum(lg < dB(-1)) / SR * 1000),
            lufs_opening=lufs(opening), tp_opening=true_peak_db(opening), lufs_line=lufs(line), tp_line=true_peak_db(line),
            accents=ACCENTS, samples_used=sorted(L.used))
json.dump(info, open(os.path.join(WORK, 'build_info.json'), 'w'), indent=1)
print(json.dumps({k: v for k, v in info.items() if k != 'samples_used'}, indent=1))
print('samples used:', len(L.used))
