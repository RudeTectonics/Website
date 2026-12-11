# Verification of the v3 deliverables: durations (sample-exact), clipping, loudness / true peak (own BS.1770 code and
# ffmpeg ebur128), accent onsets at each picture cut, the opening -> line join, the line -> museum loop join, and
# spectrograms. Prints a report; writes spectrogram PNGs into $V3_SOUND_OUT/spectrograms.
import os, sys, json, subprocess, re
import numpy as np, scipy.signal as ss
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from v3_lib import SR, read_wav, read_audio, lufs, true_peak_db, short_term, kweight

OUT = os.environ.get('V3_SOUND_OUT', '/tmp/claude-0/s/794546843775/scratchpad/v3/sound')
LOOP = os.environ.get('MUSEUM_LOOP', '/tmp/claude-0/s/794546843775/scratchpad/v2/sound/museum_loop_48k.wav')
LOOP_GAIN_SITE = float(os.environ.get('LOOP_GAIN_SITE', '1.6'))
CUTS = [0.600, 4.300, 7.300, 10.300, 13.500]

op = read_wav(os.path.join(OUT, 'opening_score_48k.wav'))
ln = read_wav(os.path.join(OUT, 'line_48k.wav'))
loop = read_wav(LOOP) * LOOP_GAIN_SITE


def ffprobe_info(p):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'stream=sample_rate,channels,bits_per_raw_sample,codec_name,duration_ts,duration',
                        '-of', 'json', p], capture_output=True, text=True)
    return json.loads(r.stdout)['streams'][0]


def ebur(p):
    r = subprocess.run(['ffmpeg', '-nostats', '-i', p, '-filter_complex', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True)
    s = r.stderr[r.stderr.rfind('Summary:'):]
    I = float(re.search(r'I:\s+(-?[\d.]+) LUFS', s).group(1)); LRA = float(re.search(r'LRA:\s+(-?[\d.]+) LU', s).group(1))
    TP = float(re.search(r'Peak:\s+(-?[\d.]+) dBFS', s).group(1))
    return I, LRA, TP


print('== files')
for name in ['opening_score_48k.wav', 'line_48k.wav', 'line.mp3', 'line.ogg']:
    p = os.path.join(OUT, name)
    inf = ffprobe_info(p)
    x = read_audio(p)
    I, LRA, TP = ebur(p)
    print(f'{name:24s} {inf["codec_name"]:10s} {inf["sample_rate"]} Hz ch={inf["channels"]} bits={inf.get("bits_per_raw_sample", "-")} '
          f'decoded={len(x)} samples ({len(x) / SR:.4f} s)  ffmpeg: I={I:.1f} LUFS LRA={LRA:.1f} TP={TP:.1f} dBTP')
assert len(op) == 792000 and len(ln) == 441600
print(f'opening: {len(op)} samples = {len(op) / SR:.6f} s; line: {len(ln)} samples = {len(ln) / SR:.6f} s')
print(f'own meter: opening I={lufs(op):.2f} LUFS, TP={true_peak_db(op):.2f} dBTP, sample peak={20 * np.log10(np.abs(op).max()):.2f} dBFS; '
      f'line I={lufs(ln):.2f}, TP={true_peak_db(ln):.2f}')
print(f'clipped samples (|x| >= 0.999): opening {int(np.sum(np.abs(op) >= 0.999))}, line {int(np.sum(np.abs(ln) >= 0.999))}')

print('\n== short-term loudness (3 s window, LUFS) every 0.5 s over opening+line')
full = np.concatenate([op, ln])
st = short_term(full, 3.0, 0.5)
print(' '.join(f'{i * 0.5 + 0.5:4.1f}:{v:5.1f}' for i, v in enumerate(st)))
mom = short_term(full, 0.4, 0.1)
print('momentary (0.4 s) max over the opening: %.1f LUFS' % mom[:165].max())

print('\n== accents vs cuts (onset detector: positive log-spectral flux, nfft 512, hop 64 = 1.33 ms, 100 Hz-14 kHz;')
print('   its time bias is calibrated on synthetic noise-burst onsets and removed)')
def flux_curve(x, nfft=512, hop=64):
    f, t, Z = ss.stft(x, SR, nperseg=nfft, noverlap=nfft - hop, boundary=None, padded=False)
    M = np.log1p(1e4 * np.abs(Z[(f > 100) & (f < 14000)]))
    return t[1:], np.maximum(0, np.diff(M, axis=1)).sum(0)
# calibration: decaying noise bursts at known times
rc = np.random.default_rng(0); cal = np.zeros(4 * SR); known = [0.5, 1.3, 2.1, 3.0]
for k0 in known:
    i = int(k0 * SR); n = int(0.3 * SR); cal[i:i + n] += rc.standard_normal(n) * np.exp(-np.arange(n) / (0.05 * SR)) * 0.3
cal += rc.standard_normal(len(cal)) * 1e-3
tc, fc = flux_curve(cal)
bias = np.mean([tc[np.argmax(np.where(np.abs(tc - k0) < 0.05, fc, -1))] - k0 for k0 in known])
print(f'   detector bias {bias * 1000:+.2f} ms (removed)')
x = op.mean(1)
tf, flux = flux_curve(x); tf = tf - bias
med = ss.medfilt(flux, 301)
rows = []
for c in CUTS:
    w = (tf > c - 0.06) & (tf < c + 0.06)
    k = np.argmax(np.where(w, flux, -1))
    ctx = ((tf > c - 1.0) & (tf < c - 0.1)) | ((tf > c + 0.1) & (tf < c + 1.0))
    rows.append((c, tf[k], (tf[k] - c) * 1000, flux[k] / (med[k] + 1e-9), flux[k] / flux[ctx].max()))
print(' cut (s)  accent onset (s)  offset (ms)  flux/local median  flux/strongest other onset within +-1 s')
for r in rows: print(f' {r[0]:6.3f}   {r[1]:8.4f}        {r[2]:+6.1f}        {r[3]:6.1f}            {r[4]:5.2f}')
json.dump([dict(cut=r[0], onset=round(float(r[1]), 4), offset_ms=round(float(r[2]), 1), prominence=round(float(r[4]), 2)) for r in rows],
          open(os.path.join(OUT, 'work', 'sync.json'), 'w'), indent=1)

print('\n== opening -> line join (sample-continuous by construction)')
j = np.concatenate([op[-2400:], ln[:2400]])
d2 = np.abs(np.diff(j, 2, axis=0)).max(1)
print(f'last/first sample L,R: {op[-1].round(5)} / {ln[0].round(5)}; step {np.abs(ln[0] - op[-1]).max():.2e} '
      f'(median |step| nearby {np.median(np.abs(np.diff(j, axis=0))):.2e}, 99.9th pct {np.percentile(np.abs(np.diff(j, axis=0)), 99.9):.2e})')
print(f'2nd difference at the join {d2[2398:2400].max():.2e} vs 99th percentile around it {np.percentile(d2, 99):.2e}')
r0 = 20 * np.log10(np.sqrt(np.mean(op[-9600:] ** 2))); r1 = 20 * np.log10(np.sqrt(np.mean(ln[:9600] ** 2)))
print(f'RMS 200 ms before / after: {r0:.2f} / {r1:.2f} dBFS')

print('\n== line end -> museum loop start (loop at the site gain x%.2f)' % LOOP_GAIN_SITE)
j = np.concatenate([ln[-4800:], loop[:4800]])
dj = np.abs(np.diff(j, axis=0)).max(1); d2 = np.abs(np.diff(j, 2, axis=0)).max(1)
print(f'step at the join {dj[4799]:.2e} (median {np.median(dj):.2e}, 99th pct {np.percentile(dj, 99):.2e}); '
      f'2nd difference {d2[4798]:.2e} (99th pct {np.percentile(d2, 99):.2e})')
print(f'line tail equals loop tail: max |line[-1 s] - loop[-1 s]| = {np.abs(ln[-SR:] - loop[-SR:]).max():.2e}')
r0 = 20 * np.log10(np.sqrt(np.mean(ln[-24000:] ** 2))); r1 = 20 * np.log10(np.sqrt(np.mean(loop[:24000] ** 2)))
print(f'RMS 0.5 s before / after: {r0:.2f} / {r1:.2f} dBFS')
fA, PA = ss.welch(ln[-48000:].mean(1), SR, nperseg=4096); fB, PB = ss.welch(loop[:48000].mean(1), SR, nperseg=4096)
m = (fA > 30) & (fA < 12000)
print(f'spectral distance (mean |dB|, 30 Hz-12 kHz) {np.mean(np.abs(10 * np.log10(PA[m] / PB[m]))):.2f} dB')

# ------------------------------------------------------------------ spectrograms
try:
    import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    os.makedirs(os.path.join(OUT, 'spectrograms'), exist_ok=True)
    for name, y, t0 in [('opening', op, 0.0), ('line', ln, 16.5)]:
        fig, ax = plt.subplots(2, 1, figsize=(16, 7), gridspec_kw=dict(height_ratios=[3, 1]), sharex=True)
        f, tt, S = ss.spectrogram(y.mean(1), SR, nperseg=4096, noverlap=3584)
        ax[0].pcolormesh(tt + t0, f, 10 * np.log10(S + 1e-14), vmin=10 * np.log10(S.max()) - 90, shading='auto', cmap='magma')
        ax[0].set_yscale('symlog', linthresh=200); ax[0].set_ylim(30, 20000); ax[0].set_ylabel('Hz')
        if name == 'opening':
            for c in CUTS: ax[0].axvline(c, color='c', lw=0.8, alpha=0.7); ax[1].axvline(c, color='c', lw=0.8, alpha=0.7)
        mm = short_term(y, 0.4, 0.05)
        ax[1].plot(np.arange(len(mm)) * 0.05 + 0.05 + t0, mm); ax[1].set_ylim(-60, -5); ax[1].set_ylabel('LUFS (0.4 s)'); ax[1].grid(alpha=0.3)
        ax[1].set_xlabel('s (timeline)')
        plt.tight_layout(); plt.savefig(os.path.join(OUT, 'spectrograms', f'{name}.png'), dpi=60); plt.close()
    print('\nspectrograms written')
except ImportError:
    print('(matplotlib not available: no spectrograms)')
