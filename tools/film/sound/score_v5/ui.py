# PARALLAX score v5: ui_open_v5 / ui_close_v5. Two very soft, short resonant tones in the museum's key, for opening
# and closing a work: a glass-and-felt touch (a piano partial set struck very softly, a glass overtone above), rising
# a fourth to open (E5 -> A5), falling a fifth to close (A5 -> D5), in a short, close room. <= 0.6 s.
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib5 import *

OUT = os.environ.get('V5_OUT', '/tmp/claude-0/s/794546843775/scratchpad/snd/wav')


def touch(midi, vel, n, rng):
    """a soft resonant tone: the piano's partials with a felt-soft hammer, the glass's overtone, a quick decay"""
    y = piano_note(midi, vel, rng, dur=n / SR, bright=0.9)
    y = np.pad(y, (0, max(0, n - len(y))))[:n]
    t = np.arange(n) / SR
    g = np.sin(2 * np.pi * hz(midi) * 2.0 * t) * np.exp(-t / 0.18) * np.minimum(1, t / 0.004) * 0.08 * vel
    return (y + g) * np.exp(-t / 0.35)


def ui(kind, rng):
    d = 0.58; n = int(d * SR)
    x = np.zeros((n, 2))
    pair = [('E5', 0.0, -0.12, 0.20), ('A5', 0.055, 0.12, 0.23)] if kind == 'open' else [('A5', 0.0, 0.12, 0.21), ('D5', 0.06, -0.12, 0.20)]
    for nt, t0, p, v in pair:
        y = touch(m(nt), v, n, rng)
        place(x, mpan(y, p), t0)
    ir = gallery_ir(np.random.default_rng(17), length=0.9, rt={63: 0.6, 250: 0.6, 1000: 0.55, 4000: 0.45, 16000: 0.3},
                    predelay=0.012, er_ms=50, n_er=20)
    x = x + conv_lin(x, ir) * 0.28
    e = env([(0, 1), (d - 0.22, 1), (d, 0)], n)            # a clean ending within the 0.6 s
    x *= e[:, None]
    x[:int(0.002 * SR)] *= np.linspace(0, 1, int(0.002 * SR))[:, None]
    x *= dB(-20.0 - true_peak_db(x))                        # very soft: true peak -20 dBTP
    return x


if __name__ == '__main__':
    rng = np.random.default_rng(55)
    for kind in ('open', 'close'):
        x = ui(kind, rng)
        write_wav(os.path.join(OUT, f'ui_{kind}_v5.wav'), x)
        print(kind, len(x) / SR, 's, TP', round(true_peak_db(x), 2), 'dBTP, LUFS', round(lufs(np.tile(x, (4, 1))), 1))
