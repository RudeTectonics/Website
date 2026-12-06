import { CatmullRomCurve3, Vector3, type PerspectiveCamera } from 'three';
import { clamp, easeInOutSine, smoothstep } from '../core/math';

/**
 * THE OPENING (Phase 1.1; supersedes the Phase 1 sunrise orbit).
 *
 *   A  0–6 s    Darkness. A single line of sunset light: the slit in the Meridian Wall, seen close,
 *               concrete grazed at the edge of vision.
 *   B  6–13 s   Discovery. The architecture is drawn outward from the slit as lines of light, then
 *               resolves into concrete, stone and bronze. The wall and the sundial appear whole.
 *   C  13–20.5 s Compression. Low past the gnomon and its long evening shadow, then into the
 *               Threshold: 34 m of concrete, 12 m apart, the sky reduced to a strip.
 *   D  20.5–27 s Release. Out of the Threshold the camera lifts: water, lit towers, trees, people,
 *               mountains in haze — the city at dusk.
 *   E  27–31 s  PARALLAX. The camera settles to eye level and hands over to the visitor.
 *
 * Deterministic and frame-rate independent (a function of elapsed time only). Camera position,
 * target and field of view follow centripetal Catmull-Rom splines with eased timing; the camera is
 * never rolled. Every time is a parameter, so supplied narration can set the pace later
 * (narration cues map onto these keys; none is written here).
 */
interface Key {
  t: number;
  pos: [number, number, number];
  look: [number, number, number];
  /** field of view as a multiple of the explore view's FOV */
  fov: number;
}

export const OPENING_KEYS: Key[] = [
  // A — the slit, close
  { t: 0, pos: [-13.3, 1.9, -6.6], look: [-16, 2.4, -8.0], fov: 0.42 },
  { t: 4, pos: [-12.9, 2.0, -6.1], look: [-16, 2.9, -8.1], fov: 0.46 },
  // B — pulling back as the lines are drawn
  { t: 8.5, pos: [-8.5, 2.5, -1.5], look: [-16, 4.2, -10], fov: 0.66 },
  { t: 12.5, pos: [1.5, 3.0, 4.5], look: [-10, 4.6, -16], fov: 0.82 },
  // C — the sundial, then the Threshold
  { t: 15.5, pos: [13.5, 1.25, -12.5], look: [8, 0.8, -30], fov: 0.84 },
  { t: 18, pos: [3, 1.5, -40], look: [0, 5, -84], fov: 0.74 },
  { t: 20.5, pos: [0, 1.6, -62], look: [0, 7.5, -120], fov: 0.64 },
  // D — release
  { t: 23.5, pos: [0, 2.6, -90], look: [0, 9, -220], fov: 0.82 },
  { t: 27, pos: [0, 6.2, -106], look: [0, 13, -320], fov: 1.06 },
  // E — settle and hand over
  { t: 30.5, pos: [0, 1.68, -112], look: [0, 3.6, -220], fov: 1.0 },
];

const END = OPENING_KEYS[OPENING_KEYS.length - 1].t;
/** the slit: origin of the drawing */
export const DRAW_ORIGIN = new Vector3(-16, 2.5, -8);

export interface OpeningState {
  /** grade fade: 0 black → 1 image */
  fade: number;
  /** multiplies exposure (dark-adapted eye) */
  exposure: number;
  /** multiplies ambient sky light */
  ambient: number;
  /** solar elevation (degrees) */
  elevation: number;
  letterbox: number;
  /** 0..1 title visibility */
  title: number;
  /** wireframe drawing: radius of the drawn front (m) and line intensity */
  drawFront: number;
  draw: number;
  /** strength of the light blade through the slit */
  blade: number;
  /** current state letter, for narration sync and tests */
  stage: 'A' | 'B' | 'C' | 'D' | 'E';
  done: boolean;
}

export class OpeningSequence {
  private pos: CatmullRomCurve3;
  private look: CatmullRomCurve3;
  private fov: CatmullRomCurve3;
  private t = 0;
  readonly duration = END + 1.0;
  readonly handoff = new Vector3(...OPENING_KEYS[OPENING_KEYS.length - 1].pos);
  private vp = new Vector3();
  private vl = new Vector3();
  private vf = new Vector3();

  /** reduced motion: a few still compositions joined by fades instead of camera travel */
  constructor(private reduced = false) {
    this.pos = new CatmullRomCurve3(OPENING_KEYS.map((k) => new Vector3(...k.pos)), false, 'centripetal');
    this.look = new CatmullRomCurve3(OPENING_KEYS.map((k) => new Vector3(...k.look)), false, 'centripetal');
    this.fov = new CatmullRomCurve3(OPENING_KEYS.map((k, i) => new Vector3(k.fov, i, 0)), false, 'catmullrom', 0.5);
  }

  get time(): number {
    return this.t;
  }

  /** time → curve parameter through the keyed timeline; eased within each segment so it slows into every key */
  private param(t: number): number {
    const K = OPENING_KEYS;
    const g = clamp(t, 0, END);
    let i = 1;
    while (i < K.length - 1 && K[i].t < g) i++;
    const a = K[i - 1];
    const b = K[i];
    const u = clamp((g - a.t) / (b.t - a.t), 0, 1);
    // ease only at the first and last keys and the threshold; elsewhere keep the motion continuous
    const hold = i === 1 || i === K.length - 1 ? easeInOutSine(u) : u * 0.7 + easeInOutSine(u) * 0.3;
    return (i - 1 + hold) / (K.length - 1);
  }

  /** for reduced motion: hold four compositions, crossing between them through a dip */
  private stillTime(t: number): { t: number; dip: number } {
    const holds: Array<[number, number]> = [
      [0, 2.5],
      [8, 12.5],
      [16, 20.5],
      [24, 27],
      [29, END],
    ];
    let k = holds.length - 1;
    while (k > 0 && t < holds[k][0]) k--;
    const next = holds[k + 1]?.[0] ?? Infinity;
    const dip = smoothstep(next - 1.2, next - 0.2, t) + (1 - smoothstep(holds[k][0], holds[k][0] + 1.0, t)) * (k > 0 ? 1 : 0);
    return { t: holds[k][1], dip: clamp(dip, 0, 1) };
  }

  update(dt: number, camera: PerspectiveCamera, baseFov: number): OpeningState {
    this.t = Math.min(this.duration + 0.5, this.t + dt);
    let t = this.t;
    let dip = 0;
    if (this.reduced) {
      const s = this.stillTime(t);
      dip = s.dip;
      t = s.t;
    }
    const p = this.param(t);
    this.pos.getPoint(p, this.vp);
    this.look.getPoint(p, this.vl);
    this.fov.getPoint(p, this.vf);
    camera.position.copy(this.vp);
    camera.up.set(0, 1, 0);
    camera.lookAt(this.vl); // no roll: lookAt with world up
    const fov = baseFov * this.vf.x;
    if (Math.abs(camera.fov - fov) > 1e-3) {
      camera.fov = fov;
      camera.updateProjectionMatrix();
    }
    const st = this.state(this.t);
    st.fade *= 1 - dip;
    return st;
  }

  state(t: number): OpeningState {
    const stage = t < 6 ? 'A' : t < 13 ? 'B' : t < 20.5 ? 'C' : t < 27 ? 'D' : 'E';
    return {
      fade: smoothstep(0.6, 3.2, t),
      // the dark-adapted eye: almost nothing but the slit, then the physical city resolves behind the drawing
      exposure: 0.08 + 0.92 * smoothstep(9.5, 15, t),
      ambient: 0.04 + 0.96 * smoothstep(9, 15, t),
      elevation: 5.8,
      letterbox: 1 - smoothstep(26, 30, t),
      title: smoothstep(26.8, 28.6, t) * (1 - smoothstep(END - 0.2, END + 1.0, t)),
      drawFront: Math.pow(smoothstep(5.2, 13, t), 1.35) * 190,
      draw: smoothstep(5, 6.5, t) * (1 - smoothstep(12.5, 17, t)),
      blade: 1,
      stage,
      done: t >= this.duration,
    };
  }

  skipToEnd(): void {
    this.t = this.duration;
  }
}
