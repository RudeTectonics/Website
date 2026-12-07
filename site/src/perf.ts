/**
 * On-screen performance test (open with ?perf or the "Performance" link, bottom right).
 *
 * Live: current fps and frame time (last 0.5 s), resolution and pixel ratio, quality tier, draw calls and triangles of
 * the last frame, load time, GPU. "Start test" makes a repeatable 28 s tour (the seven places, 4 s each, glides
 * included) and measures every frame: average, minimum (worst 1 s window) and 1 % low fps, median / 95th-percentile
 * frame time, and the share of frames slower than 33 ms. "Copy results" puts the summary on the clipboard.
 *
 * Frame times are the intervals between displayed frames (requestAnimationFrame), so they are capped by the display's
 * refresh rate (60 fps on most laptops) and include everything the browser does, not only rendering.
 */
export interface PerfHost {
  stats(): { drawCalls: number; triangles: number; width: number; height: number; pixelRatio: number };
  tier: string;
  loadMs: number;
  gpu: string;
  stations: number;
  go(i: number): void;
}

const fmt = (n: number, d = 0) => (Number.isFinite(n) ? n.toFixed(d) : '–');

export class PerfPanel {
  private el: HTMLElement;
  private live: HTMLElement;
  private out: HTMLElement;
  private startBtn: HTMLButtonElement;
  private copyBtn: HTMLButtonElement;
  private last = 0;
  private win: number[] = [];
  private winT = 0;
  private test?: { t0: number; dts: number[]; times: number[]; prMin: number; prMax: number; next: number; k: number };
  private summary = '';

  constructor(private host: PerfHost) {
    const el = document.createElement('section');
    el.id = 'perf';
    el.setAttribute('aria-label', 'Performance test');
    el.innerHTML = `<header><b>Performance</b><button class="x" aria-label="Close performance panel">×</button></header>
      <dl class="live"></dl>
      <div class="row"><button class="start">Start test (28 s)</button><button class="copy" disabled>Copy results</button></div>
      <pre class="out" aria-live="polite">Press “Start test”. Keep this tab visible and the laptop plugged in.</pre>`;
    document.body.appendChild(el);
    this.el = el;
    this.live = el.querySelector('.live')!;
    this.out = el.querySelector('.out')!;
    this.startBtn = el.querySelector('.start')!;
    this.copyBtn = el.querySelector('.copy')!;
    el.querySelector('.x')!.addEventListener('click', () => this.hide());
    this.startBtn.onclick = () => this.start();
    this.copyBtn.onclick = () => this.copy();
  }

  get visible() { return !this.el.hidden && this.el.isConnected && this.el.classList.contains('on'); }
  show() { this.el.classList.add('on'); this.el.hidden = false; }
  hide() { this.el.classList.remove('on'); this.el.hidden = true; }
  toggle() { if (this.visible) this.hide(); else this.show(); }

  /** call once per displayed frame */
  frame(now: number) {
    const dt = this.last ? now - this.last : 0;
    this.last = now;
    if (dt <= 0 || dt > 1000) return;
    this.win.push(dt);
    const t = this.test;
    if (t) {
      t.dts.push(dt); t.times.push(now);
      const pr = this.host.stats().pixelRatio;
      t.prMin = Math.min(t.prMin, pr); t.prMax = Math.max(t.prMax, pr);
      if (now >= t.next) {
        t.k++;
        if (t.k >= this.host.stations) this.finish(now);
        else { this.host.go(t.k); t.next += 4000; }
      }
      this.out.textContent = `Testing… place ${Math.min(t.k + 1, this.host.stations)} of ${this.host.stations}`;
    }
    if (now - this.winT > 500) {
      this.winT = now;
      if (this.visible) this.render();
      this.win = [];
    }
  }

  private render() {
    const s = this.host.stats();
    const ms = this.win.length ? this.win.reduce((a, b) => a + b, 0) / this.win.length : NaN;
    const rows: [string, string][] = [
      ['fps', fmt(1000 / ms)],
      ['frame time', `${fmt(ms, 1)} ms`],
      ['resolution', `${s.width} × ${s.height} (pixel ratio ${fmt(s.pixelRatio, 2)})`],
      ['quality tier', this.host.tier],
      ['draw calls', String(s.drawCalls)],
      ['triangles', s.triangles.toLocaleString('en')],
      ['load time', `${fmt(this.host.loadMs / 1000, 2)} s`],
      ['GPU', this.host.gpu],
    ];
    this.live.innerHTML = rows.map(([k, v]) => `<dt>${k}</dt><dd>${v.replace(/</g, '&lt;')}</dd>`).join('');
  }

  start() {
    if (this.test) return;
    this.show();
    this.startBtn.disabled = true;
    this.copyBtn.disabled = true;
    this.host.go(0);
    const now = performance.now();
    this.test = { t0: now, dts: [], times: [], prMin: Infinity, prMax: 0, next: now + 4000, k: 0 };
  }

  private finish(now: number) {
    const t = this.test!;
    this.test = undefined;
    const dts = t.dts.slice().sort((a, b) => a - b);
    const n = dts.length;
    const dur = (now - t.t0) / 1000;
    const pct = (p: number) => dts[Math.min(n - 1, Math.floor(n * p))];
    // minimum fps: the slowest 1 s window
    let minFps = Infinity;
    for (let i = 0, j = 0; i < t.times.length; i++) {
      while (t.times[i] - t.times[j] > 1000) j++;
      if (t.times[i] - t.times[0] >= 1000) minFps = Math.min(minFps, (i - j) / ((t.times[i] - t.times[j]) / 1000));
    }
    const worst = dts.slice(Math.floor(n * 0.99));
    const low1 = 1000 / (worst.reduce((a, b) => a + b, 0) / Math.max(1, worst.length));
    const s = this.host.stats();
    const lines = [
      `RudeTectonics performance test, ${new Date().toISOString().slice(0, 19).replace('T', ' ')}`,
      `Tour: ${this.host.stations} places, 4 s each (${fmt(dur, 1)} s, ${n} frames)`,
      `Average fps: ${fmt(n / dur, 1)}`,
      `Minimum fps (slowest 1 s): ${fmt(minFps, 1)}`,
      `1% low fps: ${fmt(low1, 1)}`,
      `Frame time median / 95th pct: ${fmt(pct(0.5), 1)} / ${fmt(pct(0.95), 1)} ms`,
      `Frames slower than 33 ms: ${fmt((100 * dts.filter((d) => d > 33.4).length) / n, 1)} %`,
      `Resolution: ${s.width} × ${s.height}; pixel ratio ${fmt(t.prMin, 2)}–${fmt(t.prMax, 2)} (adapts to hold ~30 fps)`,
      `Quality tier: ${this.host.tier}`,
      `Draw calls / triangles (last frame): ${s.drawCalls} / ${s.triangles.toLocaleString('en')}`,
      `Load time: ${fmt(this.host.loadMs / 1000, 2)} s`,
      `GPU: ${this.host.gpu}`,
      `Browser: ${navigator.userAgent}`,
      `Screen: ${screen.width} × ${screen.height} at ${devicePixelRatio}x`,
    ];
    this.summary = lines.join('\n');
    this.out.textContent = this.summary;
    (window.__launch as Record<string, unknown>).perf_test = this.summary;
    this.startBtn.disabled = false;
    this.copyBtn.disabled = false;
  }

  async copy() {
    try {
      await navigator.clipboard.writeText(this.summary);
      this.copyBtn.textContent = 'Copied';
    } catch {
      // clipboard API unavailable (e.g. not a secure context): select the text for Ctrl+C
      const r = document.createRange();
      r.selectNodeContents(this.out);
      const sel = getSelection();
      sel?.removeAllRanges(); sel?.addRange(r);
      this.copyBtn.textContent = 'Selected: press Ctrl+C';
    }
    setTimeout(() => { this.copyBtn.textContent = 'Copy results'; }, 2500);
  }
}
