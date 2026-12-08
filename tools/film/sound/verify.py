import json, numpy as np
from dsp import *
W = '/tmp/claude-0/s/794546843775/scratchpad/px/sound/work/'; OUT = '/tmp/claude-0/s/794546843775/scratchpad/px/sound/'
film = load(OUT + 'parallax_soundscape_48k.wav') if False else None
import scipy.io.wavfile as wf, subprocess
def read24(p):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', p, '-f', 'f32le', '-acodec', 'pcm_f32le', '-'], capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.float32).reshape(-1, 2).astype(float)
film = read24(OUT + 'parallax_soundscape_48k.wav'); loop = read24(OUT + 'garden_loop_48k.wav')
EDL = json.load(open('/tmp/claude-0/s/794546843775/scratchpad/px/edit/edl.json'))
print('samples film', len(film), 'loop', len(loop))
# RMS per 0.5 s and short-term loudness
hop = SR // 2
rms = [20 * np.log10(np.sqrt(np.mean(film[i:i + hop] ** 2)) + 1e-12) for i in range(0, len(film), hop)]
st = short_term(film, 0.5, 3.0)
print('RMS dBFS per 0.5 s:'); print(' '.join(f'{v:.0f}' for v in rms))
print('short-term LUFS per 0.5 s:'); print(' '.join(f'{v:.0f}' for v in st))
d = np.diff(rms); print('max RMS jump between adjacent 0.5 s blocks: %.1f dB at %.1f s' % (np.abs(d).max(), (np.argmax(np.abs(d)) + 1) * 0.5), ' min RMS %.1f dBFS' % min(rms))
# HF content above 16 kHz (sources stopped at 16 kHz)
for a, b, name in [(0, 1.5, 'dark'), (1.5, 7, 'I'), (7, 16, 'II'), (16, 28.8, 'III'), (28.8, 35.7, 'IV'), (35.7, 40, 'V')]:
    x = film[int(a * SR):int(b * SR)]
    f, P = ss.welch(x.mean(1), SR, nperseg=8192)
    e = lambda lo, hi: 10 * np.log10(P[(f >= lo) & (f < hi)].mean() + 1e-30)
    print(f'act {name:4s}: PSD 12-15k {e(12000, 15000):.1f} dB, 16.5-19k {e(16500, 19000):.1f} dB, 19-22k {e(19000, 22000):.1f} dB')
# clicks: second-difference outliers relative to a 50 ms rolling median
def clicks(x, label, times=()):
    hp = filt(sos_hp(6000, 4), x).max(1) if False else np.abs(np.diff(x, 2, axis=0)).max(1)
    blk = int(0.001 * SR); nb = len(hp) // blk
    m = hp[:nb * blk].reshape(nb, blk).max(1)
    import scipy.ndimage as nd
    med = nd.median_filter(m, 51) + 1e-9
    ratio = m / med
    idx = np.argsort(ratio)[::-1][:6]
    print(f'{label}: top 2nd-diff/local-median ratios:', ', '.join(f'{ratio[i]:.1f}x@{i / 1000:.3f}s' for i in idx))
    for tc in times:
        i = int(tc * 1000); w = ratio[max(0, i - 15):i + 15]
        if len(w): print(f'   cut {tc:7.3f}s: max ratio within +-15 ms {w.max():.1f}x')
    return ratio
cuts = [s['t0'] for s in EDL['shots']][1:]
r = clicks(film, 'film', cuts)
print('film: blocks with ratio > 8x:', int((r > 8).sum()))
# seam checks
def seam(a, b, label):
    j = np.concatenate([a[-SR:], b[:SR]])
    d2 = np.abs(np.diff(j, 2, axis=0)).max(1)
    ctx = d2[SR - 2000:SR + 2000]; at = d2[SR - 3:SR + 3].max()
    ra = np.sqrt(np.mean(a[-SR // 4:] ** 2)); rb = np.sqrt(np.mean(b[:SR // 4] ** 2))
    fa, Pa = ss.welch(a[-SR // 2:].mean(1), SR, nperseg=4096); fb, Pb = ss.welch(b[:SR // 2].mean(1), SR, nperseg=4096)
    sd = np.sqrt(np.mean((10 * np.log10(Pa[1:] + 1e-30) - 10 * np.log10(Pb[1:] + 1e-30)) ** 2))
    print(f'{label}: |step| {np.abs(a[-1] - b[0]).max():.2e} (median |diff| {np.median(np.abs(np.diff(j, axis=0))):.2e}); 2nd-diff at seam {at:.2e} vs 99th pct around {np.percentile(ctx, 99):.2e};'
          f' RMS 0.25 s before/after {20 * np.log10(ra):.2f}/{20 * np.log10(rb):.2f} dBFS; spectral distance {sd:.2f} dB')
seam(loop, loop, 'loop wrap (end->start)')
seam(film, loop, 'film end -> loop start')
cont = np.load(W + 'cont.npy').astype(float)
print('loop start equals continuous generation: max abs diff', np.abs(loop[:len(cont)] - cont).max())
r = clicks(np.concatenate([loop, loop]), 'loop x2')
# loop RMS per 0.5 s (looking for a dip/bump in the crossfade region 21-24 s)
lr = [20 * np.log10(np.sqrt(np.mean(np.concatenate([loop, loop])[i:i + hop] ** 2))) for i in range(0, 2 * len(loop), hop)]
print('loop x2 RMS per 0.5 s:', ' '.join(f'{v:.1f}' for v in lr))
