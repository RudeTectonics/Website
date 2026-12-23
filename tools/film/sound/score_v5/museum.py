# PARALLAX score v5: the museum's ambient, three phase-aligned stems of exactly 180 s, each a seamless loop on its own.
#
#   museum_pad    restrained strings (sul tasto) on a slowly turning harmony, the bass's warmth (basses + soft
#                 resonant tones), the gallery's air
#   museum_keys   sparse piano: unhurried, never-repeating phrases drawn from each harmony (one composed welcome
#                 phrase on arrival, the rest from a seeded phrase grammar), sustain pedal, the same room
#   museum_glass  high glass: bowed-glass tones, struck crystal, crystalline shimmer grains and a soft FM glass pad
#
# The harmony is a circle of nine regions (descending thirds, as in the opening's bass), all on the same circle in
# every stem so that any combination agrees: Dmaj9 (home, across the loop point) - Bm9 - Gmaj9(#11) - Em9 - A11 -
# F#m11 - Cmaj9(#11) - G6/9 - E/D (D Lydian, whose G# resolves to the home A across the loop point).
# Everything is rendered on the circle (events wrap, reverb is a circular convolution): the seam is not a cross-fade
# but simply the next sample.
import os, sys, json
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib5 import *

OUT = os.environ.get('V5_OUT', '/tmp/claude-0/s/794546843775/scratchpad/snd/wav')
os.makedirs(OUT, exist_ok=True)
LSEC = 180.0
L = int(LSEC * SR)
TARGET = -24.0

# (start, name, bass, inner voices, top line, chord tones (pc names), scale tones, glass pool)
REG = [
    (16, 'Bm9', 'B1', ['D3', 'F#3', 'A3', 'C#4'], 'F#4', 'B D F# A C#', 'E G', ['F#6', 'C#6', 'A6', 'D7', 'B6']),
    (36, 'Gmaj9#11', 'G1', ['D3', 'F#3', 'A3', 'B3'], 'C#5', 'G B D F# A C#', 'E', ['C#7', 'F#6', 'A6', 'B6', 'D7']),
    (58, 'Em9', 'E2', ['D3', 'F#3', 'G3', 'B3'], 'B4', 'E G B D F#', 'A C#', ['B6', 'F#6', 'D7', 'G6', 'E7']),
    (76, 'A11', 'A1', ['D3', 'E3', 'G3', 'B3'], 'E5', 'A B D E G', 'F# C#', ['E6', 'B6', 'D7', 'A6', 'G6']),
    (94, 'F#m11', 'F#2', ['C#3', 'E3', 'A3', 'B3'], 'C#5', 'F# A B C# E', 'D G#', ['C#7', 'A6', 'E7', 'B6', 'F#6']),
    (114, 'Cmaj9#11', 'C2', ['D3', 'E3', 'G3', 'B3'], 'D5', 'C E G B D F#', 'A', ['F#6', 'B6', 'E7', 'D7', 'G6']),
    (132, 'G6/9', 'G1', ['D3', 'E3', 'A3', 'B3'], 'B4', 'G A B D E', 'F#', ['A6', 'E7', 'B6', 'D7', 'G6']),
    (148, 'E/D', 'D2', ['E3', 'G#3', 'B3', 'E4'], 'G#4', 'D E G# B F#', 'A C#', ['G#6', 'E7', 'B6', 'F#6', 'D7']),
    (164, 'Dmaj9', 'D2', ['E3', 'F#3', 'A3', 'C#4'], 'A4', 'D F# A C# E', 'B G#', ['A6', 'E7', 'C#7', 'F#6', 'E6']),
]
NR = len(REG)
start = lambda i: REG[i % NR][0] + LSEC * (i // NR)          # region start on the unrolled circle
pcs = lambda names: {PC[x] for x in names.split()}


def wrap_runs(get):
    """for each pitch, its runs of consecutive regions (circular). get(i) -> set of midi pitches of region i.
    returns [(pitch, first_region, n_regions)]"""
    runs = []
    for i in range(NR):
        for p in get(i):
            if p in get((i - 1) % NR) and not all(p in get(j) for j in range(NR)): continue
            k = 1
            while k < NR and p in get((i + k) % NR): k += 1
            runs.append((p, i, k))
    return runs


def section_of(p):
    return 'cb' if p < 40 else 'vc' if p < 52 else 'vla' if p < 64 else 'vln2' if p < 74 else 'vln1'


def master_breath(rng, depth_db=1.2):
    """a slow swell at each region change (the new harmony blooms), periodic on the circle"""
    t = np.arange(L) / SR
    g = np.zeros(L)
    for i in range(NR):
        t0 = REG[i][0]
        d = (t - t0 - 6.0) % LSEC
        d = np.minimum(d, LSEC - d)
        g += np.exp(-(d / 7.0) ** 2)
    return dB(depth_db * (g - g.mean()) / (g.max() - g.mean() + 1e-9))


# ================================================================== PAD
def build_pad(rng):
    SEC = {k: np.zeros((L, 2)) for k in SECTIONS}
    tones_b = np.zeros((L, 2))
    inner = lambda i: {m(x) for x in REG[i][3]}
    for p, i, k in wrap_runs(inner):
        t0 = start(i) - 3.0; t1 = start(i + k) + 4.5
        n = int((t1 - t0) * SR)
        a = 6.0 if p > 45 else 7.0
        pts = [(0, 0), (a, 1), (t1 - t0 - 7.0, 1), (t1 - t0, 0)]
        # long notes breathe: slow, uneven swells (the players never change bow together)
        y = ensemble_note(p, n, pts, rng, section_of(p), vib_scale=0.75, att_jitter=1.2)
        y *= (1 + 0.12 * smooth_rand(n, 0.08, rng))[:, None]
        place_wrap(SEC[section_of(p)], y, t0)
    # the top line: one soft, singing note per region, entering late, swelling and leaving before the change
    for i in range(NR):
        p = m(REG[i][4]); t0 = start(i) + rng.uniform(2.5, 5.0); t1 = start(i + 1) + 1.5
        n = int((t1 - t0) * SR); d = t1 - t0
        pts = [(0, 0), (d * 0.35, 0.85), (d * 0.6, 1.0), (d * 0.85, 0.6), (d, 0)]
        y = ensemble_note(p, n, pts, rng, 'vln1', vib_scale=0.8, voices=6, att_jitter=1.0)
        place_wrap(SEC['vln1'], y * 0.55, t0)
    # the bass: basses sul tasto, and a soft resonant tone an octave up (warmth without weight)
    bass = lambda i: {m(REG[i][2])}
    for p, i, k in wrap_runs(bass):
        t0 = start(i) - 4.0; t1 = start(i + k) + 5.0
        n = int((t1 - t0) * SR)
        pts = [(0, 0), (7.0, 1), (t1 - t0 - 8.0, 1), (t1 - t0, 0)]
        y = ensemble_note(p, n, pts, rng, 'cb', vib_scale=0.5, voices=4, att_jitter=1.0)
        place_wrap(SEC['cb'], y, t0)
        place_wrap(tones_b, tone(hz(p), n, pts, rng, partials=((1, 1.0), (2, 0.45), (3, 0.12), (4, 0.05)), beat_hz=0.15), t0)
    SECW = {'cb': 0.32, 'vc': 0.75, 'vla': 0.95, 'vln2': 1.0, 'vln1': 1.0}
    strings = sum(circ_iir(lambda z, s=s: section_body(z, s, tasto=3900 if s != 'cb' else 1200), SEC[s]) * SECW[s] for s in SEC)
    strings += circ_filter(rng.standard_normal((L, 2)), lambda f: bwg(f, lo=2500, hi=8000)) * 0.012          # bow hair
    # soft resonant tones: two chord tones per region in the middle, like a distant harmonium (very low)
    res = np.zeros((L, 2))
    for i in range(NR):
        for nm in REG[i][3][2:]:
            p = m(nm) + 12; t0 = start(i) - 2.0; t1 = start(i + 1) + 4.0; n = int((t1 - t0) * SR)
            pts = [(0, 0), (6, 1), (t1 - t0 - 6, 1), (t1 - t0, 0)]
            place_wrap(res, tone(hz(p), n, pts, rng, partials=((1, 1.0), (2, 0.12)), beat_hz=0.25, width=1.0), t0)
    # the gallery's air: pink-ish, slowly moving, exactly periodic
    nz = circ_filter(rng.standard_normal((L, 2)), lambda f: bwg(f, lo=80, hi=9000, order=2) / (f / 100.0) ** 0.6)
    nz /= nz.std()
    mv = 1 + 0.3 * periodic_rand(L, 40, rng, slope=0.7)
    air = nz * mv[:, None] * 0.0065
    dry = strings * 0.21 + tones_b * 0.022 + res * 0.012 + air
    dry *= master_breath(rng)[:, None]
    dry = circ_iir(lambda z: shelf(peq(z, 200, -2.5, 0.7), 7000, 2.0, 'high'), dry)
    return dry, dict(strings=strings * 0.21, tones=tones_b * 0.022, res=res * 0.012, air=air)


# ================================================================== KEYS
def keys_score(rng):
    """the piano's note list: [(t, midi, vel)] on the circle"""
    notes = []
    # the welcome, on arrival (stem time 0 = 32.175 s of the visit): the motif of the opening, slower
    for t, nt, v in [(5.2, 'A4', 0.25), (6.35, 'E5', 0.24), (7.6, 'D5', 0.22), (9.4, 'C#5', 0.2), (11.6, 'A4', 0.18)]:
        notes.append((t, m(nt), v))
    notes.append((5.2, m('D3'), 0.14))
    KINDS = ['rise', 'fall', 'sigh', 'bell', 'turn', 'motif', 'rise2']
    last_kind = None; centre = 71.0
    used = set()
    for i in range(NR):
        name = REG[i][1]
        t0, t1 = start(i), start(i + 1)
        if name == 'Dmaj9': t0, t1 = 164.0, 176.0          # the welcome phrase covers 0-16 (the region's second half)
        chord = pcs(REG[i][5]); scale = chord | pcs(REG[i][6])
        t = t0 + rng.uniform(0.6, 3.0)
        tries = 0
        while True:
            kind = rng.choice([k for k in KINDS if k != last_kind] if tries < 3 else ['sigh', 'bell'])
            centre = float(np.clip(centre + rng.normal(0, 2.5), 64, 79))
            ph = phrase(kind, chord, scale, centre, rng)
            if ph is None: continue
            pitches, iois = ph
            dur = sum(iois)
            if t + dur > t1 - 1.6:
                tries += 1
                if tries > 6: break
                continue
            sig = tuple(np.diff([p for p in pitches]))
            if (sig, pitches[0] % 12) in used and len(pitches) > 1: continue
            used.add((sig, pitches[0] % 12))
            v0 = rng.uniform(0.20, 0.30)
            arc = np.sin(np.linspace(0.3, 2.6, len(pitches)))
            tt = t
            for k, (p, ioi) in enumerate(zip(pitches, iois + [0])):
                notes.append((tt, p, float(np.clip(v0 * (0.85 + 0.25 * arc[k]), 0.12, 0.34))))
                tt += ioi
            if kind == 'bell':
                notes.append((t + 0.012, pitches[0] - (7 if rng.random() < 0.5 else 12), v0 * 0.75))
            if rng.random() < 0.35:
                # the left hand: the region's root, low and soft, under the phrase's first note
                r = m(REG[i][2]) % 12
                notes.append((t + 0.006, 36 + r if 36 + r >= 38 else 48 + r, rng.uniform(0.10, 0.14)))
            last_kind = kind
            t = tt + [rng.uniform(2.0, 4.0), rng.uniform(4.5, 8.0), rng.uniform(9.0, 13.0)][int(rng.choice(3, p=[0.3, 0.5, 0.2]))]
            tries = 0
    return sorted(notes)


def phrase(kind, chord, scale, centre, rng):
    """a short phrase of the grammar: (pitches, inter-onset intervals)"""
    lo, hi = 60, 86
    ct = [p for p in range(lo, hi) if p % 12 in chord]
    sc = [p for p in range(lo, hi) if p % 12 in scale]
    near = lambda pool, c: min(pool, key=lambda p: abs(p - c) + rng.uniform(0, 2.5))
    base = rng.uniform(0.62, 1.05)
    def iois(n, slow_end=True):
        out = [base * rng.uniform(0.85, 1.2) for _ in range(n - 1)]
        if slow_end and n > 2: out[-1] *= 1.35
        return out
    if kind in ('rise', 'rise2'):
        n = int(rng.integers(3, 5)); p = near(ct, centre - 4)
        ps = [p]
        for _ in range(n - 1):
            up = [q for q in ct if q > ps[-1]]
            if not up: return None
            ps.append(up[min(len(up) - 1, int(rng.integers(0, 2)) if kind == 'rise2' else 0)])
        return ps, iois(n)
    if kind == 'fall':
        n = int(rng.integers(3, 5)); p = near(ct, centre + 4)
        ps = [p]
        for _ in range(n - 1):
            dn = [q for q in ct if q < ps[-1]]
            if not dn: return None
            ps.append(dn[-1 - int(rng.integers(0, 2))] if len(dn) > 1 else dn[-1])
        return ps, iois(n)
    if kind == 'sigh':
        # a scale tone leaning onto the chord tone a step below
        c = near(ct, centre)
        up = [q for q in sc if c < q <= c + 2]
        if not up: return None
        return [up[0], c], [base * rng.uniform(1.0, 1.4)]
    if kind == 'bell':
        return [near(ct, centre + 3)], []
    if kind == 'turn':
        c = near(ct, centre)
        a = [q for q in sc if q > c][:1]; b = [q for q in sc if q < c][-1:]
        if not a or not b: return None
        ps = [c, a[0], c, b[0], c] if rng.random() < 0.5 else [a[0], c, b[0], c]
        return ps, iois(len(ps))
    if kind == 'motif':
        # a rising fifth, falling steps (the opening's motif), on a chord tone whose fifth is in the harmony
        cand = [p for p in ct if (p + 7) % 12 in scale and p + 7 < hi]
        if not cand: return None
        p = min(cand, key=lambda q: abs(q - (centre - 3)) + rng.uniform(0, 3))
        s2 = [q for q in sc if q < p + 7][-1]
        ps = [p, p + 7, s2]
        if rng.random() < 0.6:
            s3 = [q for q in sc if q < s2][-1]; ps.append(s3)
        return ps, iois(len(ps))
    return None


def build_keys(rng):
    P = Piano(seed=23, air_db=7.0, bright=1.5)
    bus = np.zeros((L, 2))
    notes = keys_score(rng)
    for t, p, v in notes:
        place_wrap(bus, P.note_stereo(p, v), t)
    return P.finish(bus, circular=True), notes


# ================================================================== GLASS
quiet = lambda t: (t % LSEC) > LSEC - 1.0 or (t % LSEC) < 1.2       # keep the loop point itself clear of new events

def build_glass(rng):
    out = np.zeros((L, 2)); pad = np.zeros((L, 2))
    t_ax = np.arange(L) / SR
    for i in range(NR):
        t0, t1 = start(i), start(i + 1)
        pool = REG[i][7]
        # bowed glass: two or three long tones, staggered
        k = 0; t = t0 - 2.0
        while t < t1 - 3:
            p = m(pool[(k + i) % len(pool)]) - (12 if rng.random() < 0.3 else 0)
            d = rng.uniform(9, 15); n = int(d * SR)
            pts = [(0, 0), (d * rng.uniform(0.3, 0.45), 1.0), (d * 0.65, 0.8), (d, 0)]
            place_wrap(out, glass_tone(hz(p), n, pts, rng) * rng.uniform(0.6, 1.0) * 0.30, t)
            t += rng.uniform(4.0, 7.5); k += 1
        # struck crystal: sparse touches, sometimes two or three in a breath of air
        t = t0 + rng.uniform(0.5, 3.0)
        while t < t1:
            cl = 1 if rng.random() < 0.6 else int(rng.integers(2, 4))
            for c in range(cl):
                tc = t + c * rng.uniform(0.25, 0.9)
                if quiet(tc): continue
                p = m(pool[int(rng.integers(len(pool)))]) + (12 if rng.random() < 0.15 else 0)
                y = crystal(hz(p), rng.uniform(0.25, 0.55), rng)
                place_wrap(out, stwidth(y, 0.6) * mpan(np.ones(1), rng.uniform(-0.7, 0.7))[0] * 0.55, tc)
            t += rng.exponential(6.5) + 1.5
        # the FM glass pad: carrier on a chord tone, a slowly breathing index (soft electronic shimmer)
        for nm in pool[:2]:
            p = m(nm) - 12; p = p + 12 if hz(p) < 700 else p; a0 = t0 - 3.0; d = (t1 - t0) + 7.0; n = int(d * SR); tl = np.arange(n) / SR
            f = hz(p)
            idx = 0.35 + 0.3 * np.sin(2 * np.pi * tl / rng.uniform(9, 16) + rng.uniform(0, 6.28))
            e = env([(0, 0), (5, 1), (d - 6, 1), (d, 0)], n)
            y = np.stack([np.sin(2 * np.pi * f * tl + idx * np.sin(2 * np.pi * f * 2.001 * tl + ph) + ph) for ph in rng.uniform(0, 6.28, 2)], -1)
            place_wrap(pad, y * e[:, None] * 0.05, a0)
    # shimmer grains: a slowly varying density over the whole circle, pitches from the region sounding at the time
    dens = np.clip(2.5 + 2.0 * periodic_rand(L, 18, rng, slope=0.8), 0.6, 7.0)
    t = 0.0
    while t < LSEC:
        t += rng.exponential(1 / dens[int(t * SR) % L])
        if t >= LSEC: break
        if quiet(t): continue
        i = max(j for j in range(NR) if REG[j][0] <= t) if t >= REG[0][0] else NR - 1
        p = m(REG[i][7][int(rng.integers(5))]) + (12 if rng.random() < 0.2 else 0)
        if hz(p) > 9000: p -= 12
        g = grain(hz(p), rng.uniform(0.04, 0.16), rng) * rng.uniform(0.2, 1.0) * 0.06
        place_wrap(out, mpan(g, rng.uniform(-0.9, 0.9)), t)
    pad = circ_iir(lambda z: lp(z, 7000, 2), pad)
    return out + pad, pad


# ================================================================== render
if __name__ == '__main__':
    import time
    ir = gallery_ir(np.random.default_rng(7))
    res = {}
    t0 = time.time()
    pad, pad_parts = build_pad(np.random.default_rng(101)); print('pad', time.time() - t0)
    keys, notes = build_keys(np.random.default_rng(202)); print('keys', time.time() - t0, len(notes), 'notes')
    glass, _ = build_glass(np.random.default_rng(303)); print('glass', time.time() - t0)
    mixes = {
        'museum_pad': pad * 0.8 + conv_circ(pad * 0.55, ir) * 0.55,
        'museum_keys': keys * 0.7 + conv_circ(keys * 0.5, ir) * 0.6,
        'museum_glass': glass * 0.55 + conv_circ(glass * 0.8, ir) * 0.65,
    }
    info = {}
    for name, x in mixes.items():
        x = circ_filter(x, lambda f: bwg(f, lo=28, order=2))
        g = dB(TARGET - lufs(x))
        x = x * g
        tp = true_peak_db(x)
        write_wav(os.path.join(OUT, name + '.wav'), x)
        info[name] = dict(lufs=lufs(x), lufs_own=lufs_own(x), true_peak=tp, gain_db=float(20 * np.log10(g)), seconds=len(x) / SR)
        print(name, info[name])
    info['keys_notes'] = [(round(t, 3), int(p), round(v, 3)) for t, p, v in notes]
    json.dump(info, open(os.path.join(OUT, 'museum.json'), 'w'), indent=1)
