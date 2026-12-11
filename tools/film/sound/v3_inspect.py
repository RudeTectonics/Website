# Listening-by-analysis of the string voices: renders short solo excerpts (VSCO recordings as played by v3_lib, and the
# v3_bow physical model) into $V3_SOUND_OUT/work/excerpts and prints harmonic-to-noise ratio, spectral centroid,
# the first 8 partials, and the envelope-modulation peak (tremolo stroke rate / vibrato AM) for each.
import os, sys
import numpy as np, scipy.signal as ss
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from v3_lib import *
import v3_bow as bow
OUT = os.environ.get('V3_SOUND_OUT', '/tmp/claude-0/s/794546843775/scratchpad/v3/sound')
EX = os.path.join(OUT, 'work', 'excerpts'); os.makedirs(EX, exist_ok=True)
L = Library(os.path.join(OUT, 'work', 'vsco_index.json'))
rng = np.random.default_rng(4); ir = bow.body_ir('violin', rng)


def metrics(x, f0, name):
    write24(os.path.join(EX, name.replace(' ', '_') + '.wav'), np.stack([x, x], -1) / (np.abs(x).max() + 1e-9) * 0.5)
    x = x[int(0.3 * SR):int(2.3 * SR)]
    f, P = ss.welch(x, SR, nperseg=16384)
    harm = np.zeros_like(f, bool)
    for h in range(1, 60): harm |= np.abs(f - h * f0) < f0 * 0.06
    hn = 10 * np.log10(P[harm & (f < 10000)].sum() / P[(~harm) & (f < 10000) & (f > 200)].sum())
    cent = np.sum(f * P) / np.sum(P)
    H = np.array([10 * np.log10(P[np.abs(f - h * f0) < f0 * 0.06].sum()) for h in range(1, 9)]); H -= H.max()
    e = np.abs(ss.hilbert(hp(x, 500))); e = ss.decimate(ss.decimate(e, 8), 6)
    E = np.abs(np.fft.rfft(e - e.mean())); fe = np.fft.rfftfreq(len(e), 48 / SR); mm = (fe > 3) & (fe < 30)
    print(f'{name:30s} HNR {hn:5.1f} dB  centroid {cent:5.0f} Hz  partials 1-8 (dB) {" ".join(f"{v:4.0f}" for v in H)}  '
          f'env-mod {fe[mm][np.argmax(E[mm])]:4.1f} Hz depth {e.std() / e.mean():.2f}')


f0 = hz(86)                                                    # D6, the held note of the line
n = int(2.5 * bow.SRI)
metrics(L.note('solo', 'trem', 86, 2.5, 0.8).mean(1), f0, 'VSCO solo trem D6')
metrics(L.note('vln', 'trem', 86, 2.5, 0.8).mean(1), f0, 'VSCO vln section trem D6')
metrics(L.note('solo', 'sus', 86, 2.5, 0.8).mean(1), f0, 'VSCO solo arco D6 f')
metrics(L.note('solo', 'sus', 86, 2.5, 0.2).mean(1), f0, 'VSCO solo arco D6 p')
for beta, force in [(0.028, 0.55), (0.032, 0.55), (0.05, 0.8), (0.11, 0.6)]:
    metrics(bow.pont_trem(f0, 2.5, rng, np.full(n, 0.8), ir=ir, rate=12, beta=beta, force=force), f0, f'model trem beta{beta} F{force}')
metrics(bow.body(bow.bowed_string(f0, 2.5, rng, vb=0.2, fb=0.5, beta=0.11, vib_depth=0.25), ir), f0, 'model arco beta0.11 vib')
metrics(bow.body(bow.bowed_string(hz(74), 2.5, rng, vb=0.2, fb=0.5, beta=0.11, vib_depth=0.25), ir), hz(74), 'model arco D5 vib')
metrics(L.note('solo', 'sus', 74, 2.5, 0.8).mean(1), hz(74), 'VSCO solo arco D5 f')
