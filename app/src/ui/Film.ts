/**
 * The opening film (Phase 1.3, tools/cinematic): a plain <video> over the canvas. Muted autoplay is allowed by
 * every browser; with sound on (chosen at the entry, a user gesture) the film plays its own graphite-and-paper
 * soundtrack. The film is optional: if it cannot load or play, the opening starts at the typography.
 */
export class Film {
  readonly el: HTMLVideoElement;
  private ok = false;
  duration = 0;

  constructor(srcs: string[]) {
    const v = document.createElement('video');
    v.id = 'film';
    v.playsInline = true;
    v.muted = true;
    v.preload = 'auto';
    v.setAttribute('aria-hidden', 'true');
    v.disablePictureInPicture = true;
    for (const src of srcs) {
      const s = document.createElement('source');
      s.src = src;
      s.type = src.endsWith('.webm') ? 'video/webm; codecs="vp9, opus"' : 'video/mp4';
      v.append(s);
    }
    this.el = v;
    document.body.append(v);
  }

  /** resolves with the film's duration once enough is buffered to play through, or 0 (after `timeout` ms) */
  ready(timeout = 8000): Promise<number> {
    return new Promise((resolve) => {
      const v = this.el;
      const done = (ok: boolean) => {
        clearTimeout(timer);
        v.removeEventListener('canplaythrough', yes);
        v.removeEventListener('error', no, true);
        this.ok = ok && Number.isFinite(v.duration) && v.duration > 1;
        this.duration = this.ok ? v.duration : 0;
        resolve(this.duration);
      };
      const yes = () => done(true);
      const no = () => done(false);
      const timer = setTimeout(() => done(v.readyState >= 3), timeout);
      if (v.readyState >= 4) return done(true);
      v.addEventListener('canplaythrough', yes, { once: true });
      v.addEventListener('error', no, true);
      v.load();
    });
  }

  get available(): boolean {
    return this.ok;
  }

  async play(sound: boolean): Promise<boolean> {
    if (!this.ok) return false;
    const v = this.el;
    v.currentTime = 0;
    v.muted = !sound;
    v.classList.add('on');
    try {
      await v.play();
      return true;
    } catch {
      // sound refused without a gesture: play silently rather than not at all
      v.muted = true;
      try {
        await v.play();
        return true;
      } catch {
        v.classList.remove('on');
        return false;
      }
    }
  }

  /** the film's own clock (the opening follows it, so a stalled decode never desynchronises the handoff) */
  get time(): number {
    return this.el.currentTime;
  }

  get playing(): boolean {
    return !this.el.paused && !this.el.ended;
  }

  setMuted(m: boolean): void {
    this.el.muted = m;
  }

  hide(): void {
    this.el.classList.remove('on');
    this.el.pause();
  }
}
