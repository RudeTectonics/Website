# Verification for the v2 sound deliverables: lengths, loudness / true peak (ffmpeg ebur128), clicks at cuts,
# the opening -> line join, line -> loop handoff, the loop seam (looped twice), and spectrogram PNGs.
import json, os, re, subprocess, sys
import numpy as np, scipy.signal as ss, scipy.ndimage as nd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dsp import SR, lufs_integrated, true_peak_db, short_term
from v2_lib import read_audio
EDIT = os.environ.get('V2_EDIT', '/tmp/claude-0/s/794546843775/scratchpad/v2/edit')
OUT = os.environ.get('V2_SOUND_OUT', '/tmp/claude-0/s/794546843775/scratchpad/v2/sound')
EDL = json.load(open(os.path.join(EDIT, 'edl_v2.json')))
P = lambda f: os.path.join(OUT, f)


def probe(f):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'stream=codec_name,sample_rate,channels,bits_per_raw_sample,duration,duration_ts',
                        '-of', 'compact=p=0:nk=0', P(f)], capture_output=True, text=True)
    return r.stdout.strip()


def ebur(f):
    r = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', P(f), '-filter_complex', 'ebur128=peak=true', '-f', 'null', '-'],
                       capture_output=True, text=True).stderr
    s = r[r.rfind('Summary:'):]
    g = lambda k: float(re.search(k + r':\s+(-?[\d.]+|-inf)', s).group(1).replace('-inf', '-200'))
    return g('I'), g('LRA'), g('Peak')


print('== files')
for f in sorted(os.listdir(OUT)):
    if os.path.isfile(P(f)):
        x = read_audio(P(f))
        I, LRA, TP = ebur(f)
        print(f'{f:24s} {len(x):8d} samples = {len(x) / SR:7.4f} s | ebur128 I {I:6.1f} LUFS  LRA {LRA:4.1f} LU  TP {TP:6.1f} dBTP'
              f' | own: I {lufs_integrated(x) if len(x) > SR else float("nan"):6.1f}  TP {true_peak_db(x):6.1f} | {probe(f).splitlines()[0]}')

op = read_audio(P('opening_48k.wav')); ln = read_audio(P('line_48k.wav')); lp = read_audio(P('museum_loop_48k.wav'))
assert len(op) == 510000 and len(ln) == 360000, (len(op), len(ln))
for nm, x in [('opening', op), ('line', ln), ('loop', lp)]:
    print(f'{nm}: sample peak {20 * np.log10(np.abs(x).max()):.2f} dBFS, true peak {true_peak_db(x):.2f} dBTP, clipped samples {(np.abs(x) >= 0.9999).sum()}')


def click_ratio(x):
    d2 = np.abs(np.diff(x, 2, axis=0)).max(1)
    blk = SR // 1000; nb = len(d2) // blk
    m = d2[:nb * blk].reshape(nb, blk).max(1)
    return m / (nd.median_filter(m, 51) + 1e-12)


def seam(a, b, label, w=0.2):
    """a's end followed by b's start: compare the join with the statistics of the material around it"""
    j = np.concatenate([a[-SR:], b[:SR]])
    d1 = np.abs(np.diff(j, axis=0)).max(1); d2 = np.abs(np.diff(j, 2, axis=0)).max(1)
    at1 = d1[SR - 2:SR + 1].max(); at2 = d2[SR - 3:SR + 1].max()
    ctx2 = np.concatenate([d2[SR - 4800:SR - 10], d2[SR + 10:SR + 4800]])
    n = int(w * SR)
    ra = 20 * np.log10(np.sqrt(np.mean(a[-n:] ** 2))); rb = 20 * np.log10(np.sqrt(np.mean(b[:n] ** 2)))
    fa, Pa = ss.welch(a[-n:].mean(1), SR, nperseg=2048); _, Pb = ss.welch(b[:n].mean(1), SR, nperseg=2048)
    sel = (fa > 40) & (fa < 16000)
    sd = np.sqrt(np.mean((10 * np.log10(Pa[sel] + 1e-30) - 10 * np.log10(Pb[sel] + 1e-30)) ** 2))
    r = click_ratio(j)[SR // 48 - 15:SR // 48 + 15] if False else click_ratio(j)[1000 - 15:1000 + 15]
    print(f'{label}: |step| {at1:.2e} (median |diff| {np.median(d1):.2e}, 99.9th pct {np.percentile(d1, 99.9):.2e}); '
          f'2nd-diff {at2:.2e} vs 99th pct around {np.percentile(ctx2, 99):.2e}; click ratio +-15 ms max {r.max():.1f}x; '
          f'RMS {w * 1000:.0f} ms before/after {ra:.2f}/{rb:.2f} dBFS; spectral distance {sd:.2f} dB')
    return sd


print('== joins')
seam(op, ln, 'opening end -> line start')
i = int(10.0 * SR); seam(op[:i], op[i:], '  (reference: inside the opening at 10.0 s)')
seam(ln, lp, 'line end -> loop start')
seam(lp, lp, 'loop wrap (end -> start)')
i = int(23.0 * SR); seam(lp[:i], lp[i:], '  (reference: inside the loop at 23.0 s)')
lp2 = np.concatenate([lp, lp])
hop = SR // 2
rms2 = [20 * np.log10(np.sqrt(np.mean(lp2[k:k + hop] ** 2))) for k in range(0, len(lp2), hop)]
print('loop x2 RMS per 0.5 s around the wrap (44-52 s):', ' '.join(f'{v:.1f}' for v in rms2[88:104]))
r2 = click_ratio(lp2); print(f'loop x2: max click ratio within +-20 ms of the wrap {r2[len(lp) // 48 - 20:len(lp) // 48 + 20].max():.1f}x; '
                             f'overall 99.9th pct {np.percentile(r2, 99.9):.1f}x')
# encoded loop seam: the Vorbis file decodes sample-exact; the MP3 carries encoder padding (use the ogg/wav for looping)
for f in ['museum_loop.ogg', 'museum_loop.mp3']:
    y = read_audio(P(f)); print(f'{f}: decodes to {len(y)} samples ({len(y) - len(lp):+d} vs wav)')
    if len(y) == len(lp): seam(y, y, f'  {f} wrap')

print('== opening: cuts, end')
r = click_ratio(op)
for s in EDL['shots'][1:]:
    k = int(s['t0'] * 1000); print(f"  cut {s['id']} {s['t0']:6.3f}s: max click ratio +-15 ms {r[k - 15:k + 15].max():.1f}x")
print(f'  click ratio 99.9th pct over the opening {np.percentile(r, 99.9):.1f}x, max {r.max():.1f}x at {np.argmax(r) / 1000:.3f} s')
e = [20 * np.log10(np.sqrt(np.mean(op[k:k + 4800] ** 2))) for k in range(len(op) - 15 * 4800, len(op), 4800)]
print('  RMS per 100 ms over the last 1.5 s:', ' '.join(f'{v:.1f}' for v in e))
print('short-term LUFS (3 s, every 0.5 s) opening:', ' '.join(f'{v:.0f}' for v in short_term(op)))
print('short-term LUFS (3 s, every 0.5 s) line:   ', ' '.join(f'{v:.0f}' for v in short_term(ln)))
print('short-term LUFS (3 s, every 2 s) loop:     ', ' '.join(f'{v:.0f}' for v in short_term(lp, 2.0)))
from dsp import kweight
mom = lambda x: np.array([-0.691 + 10 * np.log10(np.sum(np.mean(kweight(x[k:k + int(0.4 * SR)]) ** 2, 0)) + 1e-20) for k in range(0, len(x) - int(0.4 * SR), SR // 10)])
m = mom(lp); print(f'loop momentary (400 ms) LUFS: min {m.min():.1f}, median {np.median(m):.1f}, max {m.max():.1f} (events above bed)')

# spectrograms
os.makedirs(P('spectrograms'), exist_ok=True)
for f in ['opening_48k.wav', 'line_48k.wav', 'museum_loop_48k.wav']:
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', P(f), '-lavfi', 'showspectrumpic=s=1400x500:legend=1:scale=log:fscale=lin:color=intensity',
                    P('spectrograms/' + f.replace('_48k.wav', '.png'))], check=True)
print('spectrograms written')
