# Per-bus loudness table (K-weighted blocks) and peak per bus for the v3 timeline, for balancing.
import os, sys, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from v3_lib import SR, kweight
OUT = os.environ.get('V3_SOUND_OUT', '/tmp/claude-0/s/794546843775/scratchpad/v3/sound')
S = {k: v.astype(float) for k, v in np.load(os.path.join(OUT, 'work', 'stems_v3.npz')).items()}
names = list(S); tot = sum(S.values())
blk = float(sys.argv[1]) if len(sys.argv) > 1 else 0.5
print('peak dBFS (pre-master): ' + ' '.join(f'{k}:{20*np.log10(np.abs(S[k]).max()+1e-12):.1f}' for k in names))
print('  t    ' + ' '.join(f'{k[:6]:>6}' for k in names) + '  total')
for s in np.arange(0, len(tot) / SR - 1e-6, blk):
    row = []
    for x in [S[k] for k in names] + [tot]:
        seg = kweight(x[int(s * SR):int((s + blk) * SR)])
        row.append(-0.691 + 10 * np.log10(np.sum(np.mean(seg ** 2, 0)) + 1e-20))
    print(f'{s:5.2f} ' + ' '.join(f'{v:6.1f}' for v in row))
