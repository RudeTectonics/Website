# Per-layer loudness table for the v2 opening+line timeline (K-weighted, 0.5 s blocks), for balancing.
import os, sys, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dsp import SR, kweight
OUT = os.environ.get('V2_SOUND_OUT', '/tmp/claude-0/s/794546843775/scratchpad/v2/sound')
L = {k: v.astype(float) for k, v in np.load(os.path.join(OUT, 'work', 'stems_v2.npz')).items()}
names = list(L); tot = sum(L.values())
blk = float(sys.argv[1]) if len(sys.argv) > 1 else 0.5
print('  t   ' + ' '.join(f'{k[:8]:>8}' for k in names) + '    total')
for s in np.arange(0, len(tot) / SR - 1e-6, blk):
    row = []
    for x in [L[k] for k in names] + [tot]:
        seg = kweight(x[int(s * SR):int((s + blk) * SR)])
        row.append(-0.691 + 10 * np.log10(np.sum(np.mean(seg ** 2, 0)) + 1e-20))
    print(f'{s:5.2f} ' + ' '.join(f'{v:8.1f}' for v in row))
