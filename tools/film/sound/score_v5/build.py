# PARALLAX score v5: render everything and deliver it to site/public/museum/sound/ (new names only).
#   python3 build.py            render (intro, museum stems, garden, UI) + encode + verify + previews
#   python3 build.py encode     only encode the rendered WAVs and verify
# Renders go to $V5_OUT (24-bit WAV masters, scratch); the site receives .ogg (Vorbis q5) and .mp3 (192 kbps).
import os, sys, subprocess
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from lib5 import encode

OUT = os.environ.get('V5_OUT', '/tmp/claude-0/s/794546843775/scratchpad/snd/wav')
SITE = '/home/user/Website/site/public/museum/sound'
NAMES = ['score_intro', 'museum_pad', 'museum_keys', 'museum_glass', 'garden_air', 'ui_open_v5', 'ui_close_v5']

if __name__ == '__main__':
    if 'encode' not in sys.argv:
        for s in ['intro.py', 'museum.py', 'garden.py', 'ui.py']:
            subprocess.run([sys.executable, os.path.join(HERE, s)], check=True)
    for n in NAMES:
        encode(os.path.join(OUT, n + '.wav'), os.path.join(SITE, n), loop=n.startswith(('museum_', 'garden_')))
    subprocess.run([sys.executable, os.path.join(HERE, 'verify.py')], check=True)
    subprocess.run([sys.executable, os.path.join(HERE, 'preview.py')], check=True)
