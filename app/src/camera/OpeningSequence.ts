import { CatmullRomCurve3, Vector3, type PerspectiveCamera } from 'three';
import { OPENING } from '../config/experience';
import { clamp, easeInOutSine, smoothstep } from '../core/math';

/**
 * THE OPENING (DESIGN_BIBLE §4).
 *
 *   0 s   darkness; sound arrives
 *   4 s   a blade of light: the equinox sun rises through the slit in the Meridian Wall
 *  14 s   the camera walks the dark west face of the wall; dawn gathers
 *  28 s   rounding the north end, the lit east face, the sundial, and the city beyond
 *  38 s   PARALLAX
 *
 * Every timing is a parameter, so the supplied narration can set the pace later.
 */
interface Key {
  t: number;
  pos: [number, number, number];
  look: [number, number, number];
}

const KEYS: Key[] = [
  { t: 0, pos: [-28.5, 1.55, -2.8], look: [-16.8, 2.2, -8] },
  { t: 7, pos: [-27.2, 1.6, -4.0], look: [-16.8, 3.0, -8] },
  { t: 14, pos: [-24.6, 1.66, -9.5], look: [-16.8, 4.6, -14] },
  { t: 21, pos: [-22.4, 1.72, -21], look: [-16.4, 5.6, -30] },
  { t: 27, pos: [-19.8, 1.78, -36.5], look: [-12, 4.6, -44] },
  { t: 32, pos: [-12.5, 1.8, -46.5], look: [-1, 3.6, -38] },
  { t: 37.5, pos: [-4.5, 1.74, -45.5], look: [8, 2.2, -27] },
  { t: 44, pos: [0, 1.68, -40], look: [0, 3.4, -160] },
];

export interface OpeningState {
  /** grade fade: 0 black → 1 image */
  fade: number;
  /** multiplies exposure (dark-adapted eye) */
  exposure: number;
  /** multiplies ambient sky light — the west face begins in near darkness */
  ambient: number;
  /** solar elevation (degrees) */
  elevation: number;
  letterbox: number;
  /** 0..1 title visibility */
  title: number;
  done: boolean;
}

export class OpeningSequence {
  private pos: CatmullRomCurve3;
  private look: CatmullRomCurve3;
  private t = 0;
  readonly duration: number;
  private vp = new Vector3();
  private vl = new Vector3();

  constructor() {
    this.pos = new CatmullRomCurve3(KEYS.map((k) => new Vector3(...k.pos)), false, 'centripetal');
    this.look = new CatmullRomCurve3(KEYS.map((k) => new Vector3(...k.look)), false, 'centripetal');
    this.duration = Math.max(OPENING.duration, KEYS[KEYS.length - 1].t);
  }

  get time(): number {
    return this.t;
  }

  /** time → curve parameter through the keyed timeline, eased at both ends */
  private param(t: number): number {
    const T = KEYS[KEYS.length - 1].t;
    const g = easeInOutSine(clamp(t / T, 0, 1)) * T;
    let i = 1;
    while (i < KEYS.length - 1 && KEYS[i].t < g) i++;
    const a = KEYS[i - 1];
    const b = KEYS[i];
    const u = clamp((g - a.t) / (b.t - a.t), 0, 1);
    return (i - 1 + u) / (KEYS.length - 1);
  }

  update(dt: number, camera: PerspectiveCamera): OpeningState {
    this.t = Math.min(this.duration + 6, this.t + dt);
    const t = this.t;
    const p = this.param(t);
    this.pos.getPoint(p, this.vp);
    this.look.getPoint(p, this.vl);
    camera.position.copy(this.vp);
    camera.lookAt(this.vl);
    return this.state(t);
  }

  state(t: number): OpeningState {
    return {
      fade: smoothstep(2.5, 9, t),
      exposure: 0.22 + 0.78 * smoothstep(9, 30, t),
      ambient: 0.06 + 0.94 * smoothstep(10, 30, t),
      elevation: 6.5 - 1.0 * smoothstep(0, this.duration, t),
      letterbox: 1 - smoothstep(36, 44, t),
      title: smoothstep(36, 39, t) * (1 - smoothstep(45.5, 48.5, t)),
      done: t >= this.duration + 4.6,
    };
  }

  skipToEnd(): void {
    this.t = this.duration + 4.6;
  }
}
