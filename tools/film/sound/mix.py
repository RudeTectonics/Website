import numpy as np, subprocess, scipy.io.wavfile as wf, scipy.ndimage as nd
from dsp import *
W = '/tmp/claude-0/s/794546843775/scratchpad/px/sound/work/'
OUT = '/tmp/claude-0/s/794546843775/scratchpad/px/sound/'
L = {k: v.astype(float) for k, v in np.load(W + 'layers.npz').items()}
FILM, LOOP, XF = 40.0, 24.0, 3.0
NF, NL, NX = int(FILM * SR), int(LOOP * SR), int(XF * SR)
hp = sos_hp(22, 2)
P = filt(hp, L['bed'] + L['wet_can_bed'])                       # exactly 24 s periodic after the bed settles
R = filt(hp, sum(L[k] for k in ['foley', 'fx', 'amb', 'garden', 'wet_hall', 'wet_long', 'wet_can']))
tot = P + R

def limiter_gain(x, ceil_db, look=0.004, rel=0.15):
    up = np.abs(ss.resample_poly(x, 4, 1, axis=0)).max(1).reshape(-1, 4).max(1)
    need = np.minimum(1, 10 ** (ceil_db / 20) / (up + 1e-12))
    k = int(look * SR)
    g = nd.minimum_filter1d(need, 2 * k + 1)
    a = np.exp(-1 / (rel * SR)); out = np.empty_like(g); s = 1.0
    for i in range(len(g)):              # instant attack (already look-ahead), smooth release
        s = g[i] if g[i] < s else a * s + (1 - a) * g[i]; out[i] = s
    out = nd.uniform_filter1d(out, k, mode='nearest')     # smooth attack edge
    return out

# master gain to -20 LUFS integrated; gentle look-ahead peak limiting only where needed (never in the garden)
G = 10 ** ((-20.0 - lufs_integrated(tot[:NF])) / 20)
for it in range(4):
    film = tot[:NF] * G
    lg = limiter_gain(film, -1.3)
    film_l = film * lg[:, None]
    li = lufs_integrated(film_l)
    G *= 10 ** ((-20.0 - li) / 20)
film = tot[:NF] * G; lg = limiter_gain(film, -1.3); film = film * lg[:, None]
print('master gain dB', 20 * np.log10(G), 'limiter max GR dB', 20 * np.log10(lg.min()),
      'GR active (s):', np.round(np.unique((np.where(lg < 0.999)[0] / SR).round(1)), 1)[:40], 'GR after 36 s:', lg[int(36 * SR):].min())
assert lg[int(36 * SR):].min() > 0.9999

# loop: periodic bed as is; everything else crossfaded (equal power, uncorrelated noise) from loop end into film 37-40 s
i40 = NF
loopP = P[i40:i40 + NL] * G
Rl = R[i40:i40 + NL].copy()
u = np.linspace(0, 1, NX, endpoint=False)[:, None]
Rl[NL - NX:] = R[i40 + NL - NX:i40 + NL] * np.cos(u * np.pi / 2) + R[i40 - NX:i40] * np.sin(u * np.pi / 2)
loop = loopP + Rl * G
M = len(P) - i40 - NL; per_err = np.abs(P[i40:i40 + M] - P[i40 + NL:i40 + NL + M]).max() / np.abs(P[i40:i40 + M]).max()
print('bed periodicity error (rel)', per_err)

def write24(path, x):
    tmp = W + 'tmp_f32.wav'; wf.write(tmp, SR, x.astype(np.float32))
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', tmp, '-c:a', 'pcm_s24le', path], check=True)
write24(OUT + 'parallax_soundscape_48k.wav', film)
write24(OUT + 'garden_loop_48k.wav', loop)
# stems (pre-limiter, master gain applied; they sum to the film within the limiter's gain reduction)
import os; os.makedirs(OUT + 'stems', exist_ok=True)
groups = {'bed': ['bed', 'wet_can_bed'], 'foley_pencil': ['foley'], 'fx_ignition_lines_bloom_swell': ['fx'],
          'ambience_room_city_ocean_wind': ['amb'], 'garden_air_water_leaves': ['garden', 'wet_can'], 'reverb_hall_long': ['wet_hall', 'wet_long']}
for name, ks in groups.items():
    write24(OUT + f'stems/stem_{name}.wav', filt(hp, sum(L[k] for k in ks))[:NF] * G)
np.save(W + 'film.npy', film.astype(np.float32)); np.save(W + 'loop.npy', loop.astype(np.float32))
np.save(W + 'cont.npy', (tot[NF:NF + 2 * SR] * G).astype(np.float32))
print('film LUFS', lufs_integrated(film), 'TP', true_peak_db(film), 'loop LUFS', lufs_integrated(loop), 'TP', true_peak_db(loop))
