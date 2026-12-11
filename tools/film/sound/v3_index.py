# Builds the VSCO 2 CE sample index used by v3_lib.Library: per file the sounding pitch, a YIN check against the name
# (mislabelled files are rejected), the tuning in cents, the onset and the loudness. Run once (about 3 minutes).
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from v3_lib import build_index
OUT = os.environ.get('V3_SOUND_OUT', '/tmp/claude-0/s/794546843775/scratchpad/v3/sound')
os.makedirs(os.path.join(OUT, 'work'), exist_ok=True)
idx = build_index(os.path.join(OUT, 'work', 'vsco_index.json'))
for k, rows in idx.items():
    bad = [r['file'].split('/')[-1] for r in rows if not r['ok']]
    print(f'{k:12s} {len(rows):3d} files, {len(bad)} rejected', ' '.join(bad[:8]))
