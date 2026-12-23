# PARALLAX score v5: review renders (scratchpad only, not delivered).
#   preview_film.mp4      the opening film with score_intro (the film's last frame held to 36 s)
#   preview_visit.mp4     the first 80 s of a visit as the site plays it: score_intro, faded out over its last 3.8 s,
#                         and from 32.175 s the atrium's stems (museum_pad + museum_keys, 2 s fade-in), the film's last
#                         frame held after 16.375 s; plus preview_visit.wav and a plot of the hand-over
#   preview_rooms.wav     the same stems in every room combination, 30 s each (atrium, art, concepts, garden)
import os, sys, subprocess
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib5 import *

SITE = '/home/user/Website/site/public'
PRE = os.environ.get('V5_PREVIEW', '/tmp/claude-0/s/794546843775/scratchpad/snd/preview')
os.makedirs(PRE, exist_ok=True)
FILM = os.path.join(SITE, 'film4/parallax_film.mp4')
S = lambda n: read_audio(os.path.join(SITE, 'museum/sound', n + '.ogg'))


def video(audio_wav, out, dur):
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', FILM, '-i', audio_wav, '-filter_complex',
                    f'[0:v]tpad=stop_mode=clone:stop_duration={dur - 16.375 + 0.5},scale=1280:-2,format=yuv420p[v]',
                    '-map', '[v]', '-map', '1:a', '-c:v', 'libx264', '-crf', '23', '-preset', 'veryfast', '-c:a', 'aac', '-b:a', '256k',
                    '-t', str(dur), out], check=True)


if __name__ == '__main__':
    intro = S('score_intro'); pad = S('museum_pad'); keys = S('museum_keys'); glass = S('museum_glass'); garden = S('garden_air')
    write_wav(os.path.join(PRE, 'score_intro.wav'), intro)
    video(os.path.join(PRE, 'score_intro.wav'), os.path.join(PRE, 'preview_film.mp4'), 36.0)
    # the visit: the site's hand-over
    T = 80.0; N = int(T * SR); x = np.zeros((N, 2))
    fade = env([(0, 1), (32.2, 1), (36.0, 0)], len(intro))
    place(x, intro * fade[:, None], 0.0)
    k0 = int(32.175 * SR); amb = np.tile(pad + keys, (2, 1))[:N - k0]
    amb *= env([(0, 0), (2.0, 1)], len(amb))[:, None]
    x[k0:] += amb
    write_wav(os.path.join(PRE, 'preview_visit.wav'), x)
    video(os.path.join(PRE, 'preview_visit.wav'), os.path.join(PRE, 'preview_visit.mp4'), T)
    # rooms (the site's mixes as described in the brief; gains are only indicative)
    rooms = [('atrium', pad + keys), ('art', pad + keys * 0.5), ('concepts', pad + glass + keys * 0.35), ('garden', pad * 0.4 + garden[:len(pad)] if len(garden) >= len(pad) else pad[:len(garden)] * 0.4 + garden)]
    seg = []
    for nm, y in rooms:
        a = int(40 * SR); z = y[a:a + 30 * SR].copy() if len(y) > a + 30 * SR else y[:30 * SR].copy()
        z *= env([(0, 0), (1.5, 1), (28.5, 1), (30, 0)], len(z))[:, None]
        seg.append(z); print(nm, 'short-term LUFS (integrated over the 30 s):', round(lufs(z), 1))
    write_wav(os.path.join(PRE, 'preview_rooms.wav'), np.concatenate(seg))
    print('previews in', PRE)
