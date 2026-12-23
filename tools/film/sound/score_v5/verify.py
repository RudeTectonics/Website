# PARALLAX score v5: verification. For every delivered file (decoded from the .ogg and .mp3 as a browser would):
# duration, loudness (pyloudnorm and an own BS.1770 meter), true peak; spectrogram/waveform/loudness images; for the
# loops, the seam (each file concatenated 3x: sample jump, level step, spectral jump and click energy at the joins,
# each compared with the distribution of the same measure everywhere else in the file); for score_intro, the accents
# on the picture cuts (onset detection), and the hand-over to the museum stems.
import os, sys, json, glob
import numpy as np, scipy.signal as ss
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib5 import *
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt

SITE = os.environ.get('V5_SITE', '/home/user/Website/site/public/museum/sound')
PNG = os.environ.get('V5_PNG', '/tmp/claude-0/s/794546843775/scratchpad/snd/png')
os.makedirs(PNG, exist_ok=True)
CUT = [84 / 24, 164 / 24, 218 / 24, 265 / 24, 306 / 24, 354 / 24, 372 / 24]
LOOPS = ['museum_pad', 'museum_keys', 'museum_glass', 'garden_air']


def mom(y, w=0.4, h=0.05):
    k = kweight(y); b = int(w * SR); hh = int(h * SR)
    idx = range(0, max(1, len(y) - b), hh)
    return np.array([i for i in idx]) / SR + w, np.array([-0.691 + 10 * np.log10(np.sum(np.mean(k[i:i + b] ** 2, 0)) + 1e-12) for i in idx])


def plot(x, name, marks=(), title=''):
    fig, ax = plt.subplots(3, 1, figsize=(16, 10), sharex=True, gridspec_kw=dict(height_ratios=[3, 1.4, 1.2]))
    f, tt, S = ss.spectrogram(x.mean(1), SR, nperseg=4096, noverlap=3072)
    ax[0].pcolormesh(tt, f, 10 * np.log10(S + 1e-15), vmin=-135, vmax=-50, shading='auto', cmap='magma')
    ax[0].set_yscale('symlog', linthresh=250); ax[0].set_ylim(30, 20000); ax[0].set_ylabel('Hz'); ax[0].set_title(title or name)
    t, l = mom(x); ax[1].plot(t, l, lw=0.7, color='0.4', label='momentary (0.4 s)')
    t3, l3 = mom(x, 3.0, 0.25); ax[1].plot(t3, l3, lw=1.4, color='k', label='short-term (3 s)')
    ax[1].set_ylim(-60, -6); ax[1].grid(alpha=0.3); ax[1].legend(loc='lower right', fontsize=8); ax[1].set_ylabel('LUFS')
    tx = np.arange(len(x)) / SR
    ax[2].plot(tx, x[:, 0], lw=0.3); ax[2].plot(tx, x[:, 1], lw=0.3, alpha=0.6); ax[2].set_ylim(-1, 1); ax[2].set_xlabel('s')
    for mk in marks:
        for a in ax: a.axvline(mk, color='c', lw=0.7, alpha=0.8)
    plt.tight_layout(); plt.savefig(os.path.join(PNG, name + '.png'), dpi=60); plt.close(fig)


def seam(x, name):
    """concatenate x three times and measure the two joins against the rest of the file"""
    L = len(x); y = np.concatenate([x, x, x]); mono = y.mean(1)
    res = {}
    # 1. sample-to-sample jump at the join vs the 99.9th percentile of |diff| over the file
    d = np.abs(np.diff(y, axis=0)).max(1)
    res['jump_at_join'] = float(max(d[L - 1], d[2 * L - 1]))
    res['diff_p999_file'] = float(np.percentile(d[:L], 99.9))
    # 2. level step: RMS of 50 ms before vs after each join (dB), vs the same measure at 2000 random points
    w = int(0.05 * SR)
    rms = lambda a, b: 10 * np.log10(np.mean(y[a:b] ** 2) + 1e-20)
    step = lambda j: abs(rms(j, j + w) - rms(j - w, j))
    rng = np.random.default_rng(0)
    ctrl = np.array([step(j) for j in rng.integers(L + w, 2 * L - w, 2000)])
    js = max(step(L), step(2 * L))
    res['level_step_db'] = round(float(js), 3); res['level_step_ctrl_p50_p95'] = [round(float(np.percentile(ctrl, 50)), 3), round(float(np.percentile(ctrl, 95)), 3)]
    res['level_step_percentile'] = round(float(np.mean(ctrl < js) * 100), 1)
    # 3. spectral jump: log-spectral distance between the 2048-sample frames either side of the join
    nf = 2048; win = np.hanning(nf); fb = np.fft.rfftfreq(nf, 1 / SR); band = (fb > 50) & (fb < 16000)
    def spec(j):
        a = 20 * np.log10(np.abs(np.fft.rfft(mono[j:j + nf] * win))[band] + 1e-12)
        return np.maximum(a, a.max() - 80)          # bins more than 80 dB below the frame's peak are inaudible here
    sd = lambda j: float(np.sqrt(np.mean((spec(j) - spec(j - nf)) ** 2)))
    ctrl = np.array([sd(j) for j in rng.integers(L + nf, 2 * L - nf, 1000)])
    jsd = max(sd(L), sd(2 * L))
    res['spectral_jump_db'] = round(jsd, 2); res['spectral_ctrl_p50_p95'] = [round(float(np.percentile(ctrl, 50)), 2), round(float(np.percentile(ctrl, 95)), 2)]
    res['spectral_percentile'] = round(float(np.mean(ctrl < jsd) * 100), 1)
    # 4. click energy: >8 kHz energy in a 2 ms window centred on the join vs the 2 ms windows around it (+-0.5 s)
    h = hp(mono, 8000, 4); k = int(0.002 * SR)
    def e(j): return float(10 * np.log10(np.mean(h[j - k // 2:j + k // 2] ** 2) + 1e-30))
    around = np.array([e(j) for j in range(L - SR // 2, L + SR // 2, k) if abs(j - L) > 4 * k])
    hj = max(e(L), e(2 * L))
    res['hf_at_join_dbfs'] = round(hj, 1); res['hf_around_median_p99_dbfs'] = [round(float(np.median(around)), 1), round(float(np.percentile(around, 99)), 1)]
    click_ok = hj <= max(np.percentile(around, 99), np.median(around) + 6.0) or hj < -80
    res['click_free'] = bool(click_ok)
    ok = (res['jump_at_join'] <= res['diff_p999_file'] * 1.2 and res['level_step_percentile'] < 99
          and res['spectral_percentile'] < 99 and click_ok)
    res['pass'] = bool(ok)
    # an image of the join (waveform +-20 ms, and the spectrogram +-3 s, across the second join)
    fig, ax = plt.subplots(1, 2, figsize=(14, 3.5))
    j = 2 * L; s = slice(j - int(0.02 * SR), j + int(0.02 * SR))
    ax[0].plot((np.arange(s.start, s.stop) - j) / SR * 1000, y[s]); ax[0].axvline(0, color='r', lw=0.6); ax[0].set_xlabel('ms from the loop point')
    seg = mono[j - 3 * SR:j + 3 * SR]
    f, tt, S = ss.spectrogram(seg, SR, nperseg=1024, noverlap=768)
    ax[1].pcolormesh(tt - 3, f, 10 * np.log10(S + 1e-15), vmin=-140, vmax=-50, shading='auto', cmap='magma'); ax[1].axvline(0, color='c', lw=0.6)
    ax[1].set_ylim(0, 16000); ax[1].set_title(name + ': loop point (3x concatenation)')
    plt.tight_layout(); plt.savefig(os.path.join(PNG, name + '_seam.png'), dpi=60); plt.close(fig)
    return res


def onsets(x, nfft=1024, hop=128):
    """onset strength: positive log flux of 40 log-spaced bands (60 Hz-12 kHz), 2.7 ms hop"""
    mono = x.mean(1)
    f, t, Z = ss.stft(mono, SR, nperseg=nfft, noverlap=nfft - hop, boundary=None, padded=False)
    edges = np.geomspace(60, 12000, 41)
    B = np.array([np.abs(Z[(f >= a) & (f < b)]).sum(0) for a, b in zip(edges[:-1], edges[1:])])
    M = np.log1p(1e3 * B / (B.max() + 1e-12))
    flux = np.maximum(0, np.diff(M, axis=1)).sum(0)
    return t[1:], flux


def calib_bias():
    """the onset detector's own delay, measured on synthetic piano notes placed at known times"""
    P = Piano(seed=1)
    x = np.zeros((6 * SR, 2)); known = [1.0, 2.2, 3.4, 4.6]
    for k0, nt in zip(known, ['G1', 'E2', 'A4', 'C3']): place(x, P.note_stereo(m(nt), 0.25), k0)
    x += np.random.default_rng(1).standard_normal(x.shape) * 1e-4
    t, fl = onsets(x)
    est = [t[np.argmax(np.where(np.abs(t - k0) < 0.05, fl, 0))] for k0 in known]
    return float(np.mean(np.array(est) - np.array(known)))


def accents(x):
    t, fl = onsets(x)
    bias = calib_bias()
    rows = []
    for c in CUT:
        win = np.abs(t - bias - c) < 0.25
        i = np.argmax(np.where(win, fl, 0))
        near = np.abs(t - bias - c) <= 0.04
        j = np.argmax(np.where(near, fl, 0))
        sur = fl[np.abs(t - c) < 1.0]
        rows.append(dict(cut=round(c, 4), strongest_onset_250ms=round(float(t[i] - bias), 4),
                         offset_ms=round(float((t[i] - bias - c) * 1000), 1),
                         onset_within_40ms=round(float(t[j] - bias), 4), its_strength_vs_strongest=round(float(fl[j] / fl[i]), 2),
                         prominence_vs_median_1s=round(float(fl[j] / (np.median(sur) + 1e-9)), 1)))
    return rows, bias


if __name__ == '__main__':
    report = {}
    files = ['score_intro'] + LOOPS + ['ui_open_v5', 'ui_close_v5']
    for name in files:
        r = {}
        for ext in ('ogg', 'mp3'):
            p = os.path.join(SITE, f'{name}.{ext}')
            if not os.path.exists(p): continue
            x = read_audio(p)
            r[ext] = dict(samples=len(x), seconds=round(len(x) / SR, 4), lufs=round(lufs(x), 2) if len(x) > SR else None,
                          lufs_own=round(lufs_own(x), 2) if len(x) > SR else None, true_peak_dbtp=round(true_peak_db(x), 2),
                          sample_peak_dbfs=round(float(20 * np.log10(np.abs(x).max() + 1e-12)), 2),
                          bytes=os.path.getsize(p))
            if name in LOOPS: r[ext]['seam'] = seam(x, f'{name}_{ext}')
            if ext == 'ogg':
                marks = CUT + [393 / 24, 32.175] if name == 'score_intro' else []
                plot(x, name, marks, title=f'{name}.ogg  ({len(x) / SR:.2f} s, {r[ext]["lufs"]} LUFS, TP {r[ext]["true_peak_dbtp"]} dBTP)')
                if name == 'score_intro':
                    rows, bias = accents(x)
                    r['accents'] = rows; r['onset_detector_bias_ms'] = round(bias * 1000, 2)
        report[name] = r
        print(name, json.dumps(r, indent=None)[:2000])
    json.dump(report, open(os.path.join(PNG, 'verify_report.json'), 'w'), indent=1)
