import { impulse, lfo, loop, noiseBuffer, NOTE } from './synth';
import { NARRATION, type Cue } from '../content/narration';
import { clamp } from '../core/math';

/**
 * Sound as architecture (DESIGN_BIBLE §13).
 * Buses: ambience (wind, water, city), music (drone, bells), narration (owner-supplied).
 * Everything starts only after the visitor chooses sound (browser autoplay rules).
 */
export interface Levels {
  master: number;
  ambience: number;
  music: number;
  narration: number;
}

export interface Zone {
  wind: number;
  city: number;
  water: number;
  /** 0..1 — the score gathers toward the museum */
  culmination: number;
}

// a slow modal progression (D dorian colour), voiced low and open
const CHORDS = [
  [38, 45, 52, 57, 64],
  [34, 41, 50, 57, 62],
  [36, 43, 52, 55, 64],
  [31, 43, 50, 57, 62],
];
const BELLS = [74, 76, 79, 81, 83, 86, 88];

export class AudioEngine {
  ctx: AudioContext | null = null;
  levels: Levels = { master: 0.85, ambience: 0.8, music: 0.6, narration: 1 };
  muted = false;
  captionsOn = true;
  onCaption: (text: string) => void = () => {};

  private master!: GainNode;
  private buses!: Record<'ambience' | 'music' | 'narration', GainNode>;
  private duck!: GainNode;
  private reverb!: ConvolverNode;
  private wind!: GainNode;
  private windFilter!: BiquadFilterNode;
  private city!: GainNode;
  private water!: GainNode;
  private pad!: GainNode;
  private voices: Array<[OscillatorNode, OscillatorNode]> = [];
  private chord = 0;
  private nextChord = 0;
  private nextBell = 0;
  private reveal: GainNode | null = null;
  private narr: HTMLAudioElement | null = null;
  private narrCues: Cue[] = [];
  private lastCaption = '';

  get running(): boolean {
    return !!this.ctx && this.ctx.state === 'running';
  }

  /** Must be called from a user gesture. */
  async start(): Promise<void> {
    if (this.ctx) {
      await this.ctx.resume();
      return;
    }
    const AC = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    if (!AC) return;
    const ctx = (this.ctx = new AC({ latencyHint: 'playback' }));
    this.master = ctx.createGain();
    this.master.gain.value = 0;
    const comp = ctx.createDynamicsCompressor();
    comp.threshold.value = -18;
    comp.ratio.value = 2.5;
    this.master.connect(comp).connect(ctx.destination);
    this.duck = ctx.createGain();
    this.duck.connect(this.master);
    this.buses = { ambience: ctx.createGain(), music: ctx.createGain(), narration: ctx.createGain() };
    this.buses.ambience.connect(this.duck);
    this.buses.music.connect(this.duck);
    this.buses.narration.connect(this.master);
    this.reverb = ctx.createConvolver();
    this.reverb.buffer = impulse(ctx, 6, 3.2);
    const wet = ctx.createGain();
    wet.gain.value = 0.55;
    this.reverb.connect(wet).connect(this.buses.music);

    const white = noiseBuffer(ctx, 6, 'white');
    this.whiteBuf = white;
    const pink = noiseBuffer(ctx, 8, 'pink');
    const brown = noiseBuffer(ctx, 8, 'brown');

    // wind: band-passed noise breathing slowly
    this.windFilter = ctx.createBiquadFilter();
    this.windFilter.type = 'bandpass';
    this.windFilter.frequency.value = 520;
    this.windFilter.Q.value = 0.6;
    this.wind = ctx.createGain();
    this.wind.gain.value = 0;
    const windSwell = ctx.createGain();
    windSwell.gain.value = 0.6;
    lfo(ctx, 0.07, 0.35, windSwell.gain);
    lfo(ctx, 0.05, 260, this.windFilter.frequency);
    loop(ctx, pink).connect(this.windFilter).connect(windSwell).connect(this.wind).connect(this.buses.ambience);

    // distant city: a low, warm, almost subliminal hum
    const cityLp = ctx.createBiquadFilter();
    cityLp.type = 'lowpass';
    cityLp.frequency.value = 190;
    this.city = ctx.createGain();
    this.city.gain.value = 0;
    loop(ctx, brown).connect(cityLp).connect(this.city).connect(this.buses.ambience);

    // water: high, broken shimmer
    const wHp = ctx.createBiquadFilter();
    wHp.type = 'bandpass';
    wHp.frequency.value = 2600;
    wHp.Q.value = 0.9;
    const wMod = ctx.createGain();
    wMod.gain.value = 0.5;
    lfo(ctx, 0.9, 0.25, wMod.gain);
    lfo(ctx, 2.3, 0.15, wMod.gain, 'triangle');
    this.water = ctx.createGain();
    this.water.gain.value = 0;
    loop(ctx, white).connect(wHp).connect(wMod).connect(this.water).connect(this.buses.ambience);

    // the drone: five open voices, each two slightly detuned oscillators, through a dark filter
    const padLp = ctx.createBiquadFilter();
    padLp.type = 'lowpass';
    padLp.frequency.value = 700;
    padLp.Q.value = 0.3;
    lfo(ctx, 0.031, 220, padLp.frequency);
    this.pad = ctx.createGain();
    this.pad.gain.value = 0;
    padLp.connect(this.pad);
    this.pad.connect(this.buses.music);
    this.pad.connect(this.reverb);
    CHORDS[0].forEach((m, i) => {
      const a = ctx.createOscillator();
      const b = ctx.createOscillator();
      a.type = 'sine';
      b.type = i < 2 ? 'triangle' : 'sine';
      a.frequency.value = NOTE(m);
      b.frequency.value = NOTE(m);
      b.detune.value = 4 + i * 1.5;
      const g = ctx.createGain();
      g.gain.value = [0.22, 0.13, 0.08, 0.06, 0.04][i];
      a.connect(g);
      b.connect(g);
      g.connect(padLp);
      a.start();
      b.start();
      this.voices.push([a, b]);
    });
    this.nextChord = ctx.currentTime + 18;
    this.nextBell = ctx.currentTime + 9;
    this.applyLevels(0.01);
    this.master.gain.setTargetAtTime(this.muted ? 0 : this.levels.master, ctx.currentTime, 2.5);
    document.addEventListener('visibilitychange', () => {
      if (!this.ctx) return;
      if (document.hidden) this.ctx.suspend();
      else if (!this.muted) this.ctx.resume();
    });
  }

  setLevels(l: Partial<Levels>): void {
    Object.assign(this.levels, l);
    this.applyLevels(0.3);
  }

  private applyLevels(tc: number): void {
    if (!this.ctx) return;
    const t = this.ctx.currentTime;
    this.buses.ambience.gain.setTargetAtTime(this.levels.ambience, t, tc);
    this.buses.music.gain.setTargetAtTime(this.levels.music, t, tc);
    this.buses.narration.gain.setTargetAtTime(this.levels.narration, t, tc);
    this.master.gain.setTargetAtTime(this.muted ? 0 : this.levels.master, t, tc);
  }

  setMuted(m: boolean): void {
    this.muted = m;
    if (this.narr) this.narr.muted = m;
    this.applyLevels(0.4);
  }

  /** Smooth crossfade between sound environments. */
  setZone(z: Zone): void {
    if (!this.ctx) return;
    const t = this.ctx.currentTime;
    this.wind.gain.setTargetAtTime(z.wind * 0.55, t, 2.5);
    this.city.gain.setTargetAtTime(z.city * 0.5, t, 3);
    this.water.gain.setTargetAtTime(z.water * 0.09, t, 2);
    this.pad.gain.setTargetAtTime(0.32 + z.culmination * 0.3, t, 4);
  }

  private whiteBuf: AudioBuffer | null = null;
  private dustGain: GainNode | null = null;

  /**
   * (Phase 1.3) The graphite dust of the opening: a fine, airy hiss in the reverb that follows the particles
   * (0..1). No whoosh, no impact.
   */
  dust(level: number): void {
    if (!this.ctx || !this.whiteBuf) return;
    const ctx = this.ctx;
    if (!this.dustGain) {
      const src = ctx.createBufferSource();
      src.buffer = this.whiteBuf;
      src.loop = true;
      const hp = ctx.createBiquadFilter();
      hp.type = 'highpass';
      hp.frequency.value = 3200;
      const shelf = ctx.createBiquadFilter();
      shelf.type = 'highshelf';
      shelf.frequency.value = 9000;
      shelf.gain.value = -9;
      const g = ctx.createGain();
      g.gain.value = 0;
      src.connect(hp).connect(shelf).connect(g);
      g.connect(this.reverb);
      g.connect(this.buses.ambience);
      src.start();
      this.dustGain = g;
    }
    this.dustGain.gain.setTargetAtTime(Math.max(0, Math.min(1, level)) * 0.03, ctx.currentTime, 0.35);
  }

  /** The tone of the first light through the slit. */
  revealTone(): void {
    if (!this.ctx || this.reveal) return;
    const ctx = this.ctx;
    const g = ctx.createGain();
    g.gain.value = 0;
    for (const [m, d] of [
      [88, 0],
      [88, 7],
      [95, -5],
    ] as const) {
      const o = ctx.createOscillator();
      o.frequency.value = NOTE(m);
      o.detune.value = d;
      const og = ctx.createGain();
      og.gain.value = m > 90 ? 0.25 : 0.5;
      o.connect(og).connect(g);
      o.start();
      o.stop(ctx.currentTime + 30);
    }
    g.connect(this.reverb);
    const pg = ctx.createGain();
    pg.gain.value = 0.25;
    g.connect(pg).connect(this.buses.music);
    const t = ctx.currentTime;
    g.gain.setValueAtTime(0, t);
    g.gain.linearRampToValueAtTime(0.05, t + 5);
    g.gain.setTargetAtTime(0, t + 9, 5);
    this.reveal = g;
  }

  private bell(): void {
    const ctx = this.ctx!;
    const m = BELLS[Math.floor(Math.random() * BELLS.length)];
    const t = ctx.currentTime;
    const g = ctx.createGain();
    g.gain.setValueAtTime(0, t);
    g.gain.linearRampToValueAtTime(0.045, t + 0.02);
    g.gain.exponentialRampToValueAtTime(0.0001, t + 6);
    for (const [ratio, amp] of [
      [1, 1],
      [2.76, 0.28],
      [5.4, 0.08],
    ]) {
      const o = ctx.createOscillator();
      o.frequency.value = NOTE(m) * ratio;
      const og = ctx.createGain();
      og.gain.value = amp;
      o.connect(og).connect(g);
      o.start(t);
      o.stop(t + 6.2);
    }
    const pan = ctx.createStereoPanner();
    pan.pan.value = Math.random() * 1.2 - 0.6;
    g.connect(pan);
    pan.connect(this.reverb);
    const dry = ctx.createGain();
    dry.gain.value = 0.35;
    pan.connect(dry).connect(this.buses.music);
  }

  /** Called every frame: evolve the score, follow narration captions. */
  update(): void {
    const ctx = this.ctx;
    if (ctx && ctx.state === 'running') {
      const t = ctx.currentTime;
      if (t > this.nextChord) {
        this.chord = (this.chord + 1) % CHORDS.length;
        CHORDS[this.chord].forEach((m, i) => {
          for (const o of this.voices[i]) o.frequency.setTargetAtTime(NOTE(m), t, 3.5);
        });
        this.nextChord = t + 16 + Math.random() * 6;
      }
      if (t > this.nextBell) {
        this.bell();
        this.nextBell = t + 7 + Math.random() * 9;
      }
    }
    if (this.narr && !this.narr.paused) {
      const ct = this.narr.currentTime;
      const cue = this.narrCues.find((c) => ct >= c.start && ct < c.end);
      const text = this.captionsOn && cue ? cue.text : '';
      if (text !== this.lastCaption) {
        this.lastCaption = text;
        this.onCaption(text);
      }
    }
  }

  /** Play an owner-supplied narration track, if one exists. Returns false when none is available. */
  playNarration(id: string): boolean {
    const track = NARRATION[id];
    if (!track || !this.ctx) return false;
    const el = new Audio(track.src);
    el.crossOrigin = 'anonymous';
    el.muted = this.muted;
    const src = this.ctx.createMediaElementSource(el);
    src.connect(this.buses.narration);
    this.narr = el;
    this.narrCues = track.cues;
    const t = this.ctx.currentTime;
    this.duck.gain.setTargetAtTime(0.5, t, 1);
    el.addEventListener('ended', () => {
      this.duck.gain.setTargetAtTime(1, this.ctx!.currentTime, 2);
      this.onCaption('');
    });
    el.play().catch(() => this.onCaption(''));
    return true;
  }

  stopNarration(): void {
    if (!this.narr) return;
    this.narr.pause();
    this.narr = null;
    this.onCaption('');
    if (this.ctx) this.duck.gain.setTargetAtTime(1, this.ctx.currentTime, 1.5);
  }

  static zoneFor(chapter: string, night: number): Zone {
    const z: Record<string, Zone> = {
      meridian: { wind: 0.8, city: 0.12, water: 0, culmination: 0 },
      threshold: { wind: 1, city: 0.2, water: 0, culmination: 0 },
      skyline: { wind: 0.45, city: 0.55, water: 0.8, culmination: 0.1 },
      arcade: { wind: 0.25, city: 0.65, water: 0.1, culmination: 0.15 },
      residential: { wind: 0.45, city: 0.25, water: 0, culmination: 0.1 },
      forum: { wind: 0.35, city: 0.45, water: 0, culmination: 0.3 },
      garden: { wind: 0.75, city: 0.2, water: 0, culmination: 0.5 },
      museum: { wind: 0.4, city: 0.12, water: 0.9, culmination: 1 },
    };
    const r = { ...(z[chapter] ?? z.meridian) };
    r.city *= clamp(1 - night * 0.5, 0, 1);
    return r;
  }
}
