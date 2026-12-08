import numpy as np
from dsp import *
W = '/tmp/claude-0/s/794546843775/scratchpad/px/sound/work/'
L = np.load(W + 'layers.npz'); NF = 40 * SR
names = ['bed', 'foley', 'fx', 'amb', 'garden', 'wet_hall', 'wet_long', 'wet_can', 'wet_can_bed']
tot = sum(L[k].astype(float) for k in names)
print('raw integrated', lufs_integrated(tot[:NF]), 'tp', true_peak_db(tot[:NF]))
print('t    ' + ' '.join(f'{k[:7]:>7}' for k in names) + '   total')
for i, sec in enumerate(np.arange(0.5, 44, 1.0)):
    row = []
    for k in names + ['tot']:
        x = tot if k == 'tot' else L[k].astype(float)
        seg = x[int((sec - 0.5) * SR):int((sec + 0.5) * SR)]
        row.append(-0.691 + 10 * np.log10(np.sum(np.mean(kweight(seg) ** 2, 0)) + 1e-20))
    print(f'{sec:4.1f} ' + ' '.join(f'{v:7.1f}' for v in row))
