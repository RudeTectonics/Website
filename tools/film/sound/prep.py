# Prepare source-derived material (cached). Sources are read-only; we only read the extracted 48k wavs.
import numpy as np, sys
from dsp import *
W = '/tmp/claude-0/s/794546843775/scratchpad/px/sound/work/'
op = load(W + 'op.wav'); v1 = load(W + 'v1.wav'); co = load(W + 'co.wav')
out = {}
for name, x in [('op', op), ('v1', v1), ('co', co)]:
    h, r = hpss(x)
    out[name + '_h'] = h.astype(np.float32); out[name + '_r'] = r.astype(np.float32)
np.savez(W + 'hpss.npz', **out)
# report residual (non-tonal) HF energy per 0.1 s for the pencil regions
for name in ['op', 'v1']:
    r = filt(sos_bp(1500, 12000), out[name + '_r'].astype(float)).mean(1)
    hop = 4800
    print(name, ' '.join(f'{20*np.log10(np.sqrt(np.mean(r[i:i+hop]**2))+1e-12):.0f}' for i in range(0, len(r) - hop + 1, hop)))
