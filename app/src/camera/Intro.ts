import { CatmullRomCurve3, Matrix4, Quaternion, Vector3, type PerspectiveCamera } from 'three';
import { clamp, smoothstep } from '../core/math';

/**
 * THE OPENING (Phase 1.3) — "from imagination to reality". Replaces the Phase 1.2 concrete-wall sequence.
 *
 *   A–C  film       0–16 s   Offline-rendered (Blender Cycles) drawing film: the first line, the plan, the
 *                            tower sketch, the sketch becoming a rendered tower (tools/cinematic). It ends on a
 *                            uniform dark graphite field, which the real-time scene continues exactly.
 *   D    identity   +0–5 s   P A R A L L A X and the statement, set in the dark, in front of the camera.
 *   E    particles  +5–10.5  The letters fragment left to right into graphite dust, which disperses around the
 *                            visitor and then travels to the city's own edges (fx/EdgeCapture) — the dust
 *                            draws the city.
 *   F    revelation +10–20.5 The drawing becomes real: a wavefront spreads from the boulevard to the horizon
 *                            (surfaces appear as white model, then materials, then light); the sky rises out of
 *                            the dark; the camera, held on a wide composed view, descends to eye level at the
 *                            head of the boulevard, where the walk begins.
 *
 * Every value is a function of the elapsed time t, so the sequence is frame-rate independent and can be
 * seeked for verification. Without the film (missing file, reduced data, error) it starts at D.
 */

export interface IntroState {
  /** fade to black of the final image (1 = visible) */
  fade: number;
  /** the film is on screen; the 3D scene need not be drawn */
  film: boolean;
  /** darkness of the sky (1 = the film's handoff colour) */
  dark: number;
  /** reveal wavefront: radius and band width (m); radius < 0 means nothing is real yet */
  revealR: number;
  revealW: number;
  particles: { dis: number; form: number; opacity: number; title: number; line: number };
  done: boolean;
}

/** composed views (world): the wide view of the city, and its focus on the ground */
export const GRAND_VIEW = {
  pos: new Vector3(38, 46, 52),
  target: new Vector3(-190, 52, -1200),
  /** a longer lens than the walk (55–66°): the skyline gains presence; it opens to the walking field in the descent */
  fov: 44,
  /** the wavefront starts here, on the boulevard ahead */
  revealFrom: new Vector3(-10, 0, -160),
};

const ease = (x: number) => {
  x = clamp(x, 0, 1);
  return x * x * x * (x * (x * 6 - 15) + 10);
};

export class Intro {
  time = 0;
  readonly film: number;
  readonly duration: number;
  private curve: CatmullRomCurve3;
  private qA = new Quaternion();
  private qB: Quaternion;
  private m = new Matrix4();
  private up = new Vector3(0, 1, 0);
  private push = new Vector3();

  /**
   * @param filmDuration seconds of the film, 0 without it
   * @param handoff the walking pose the opening ends on
   */
  constructor(filmDuration: number, private handoff: { pos: Vector3; quat: Quaternion }, readonly reduced = false) {
    this.film = reduced ? 0 : filmDuration;
    this.duration = this.film + (reduced ? 6 : 20.5);
    this.m.lookAt(GRAND_VIEW.pos, GRAND_VIEW.target, this.up);
    this.qA.setFromRotationMatrix(this.m);
    this.qB = handoff.quat.clone();
    // the descent: from the wide view, forward and down along the boulevard axis to eye level
    const a = GRAND_VIEW.pos.clone();
    const b = handoff.pos.clone();
    this.curve = new CatmullRomCurve3(
      [a, new Vector3(a.x * 0.55, a.y * 0.62, (a.z + b.z) * 0.35), new Vector3(b.x + 1.5, b.y + 9, b.z + 24), b],
      false,
      'centripetal',
    );
    this.curve.arcLengthDivisions = 3 * 600;
    this.curve.updateArcLengths();
  }

  /** the type plane, in front of the wide view: its centre and width (m), facing the camera */
  typePlacement(camera: PerspectiveCamera): { place: Matrix4; width: number } {
    const dist = 34;
    const fwd = GRAND_VIEW.target.clone().sub(GRAND_VIEW.pos).normalize();
    const centre = GRAND_VIEW.pos.clone().addScaledVector(fwd, dist);
    const hfov = 2 * Math.atan(Math.tan((GRAND_VIEW.fov * Math.PI) / 360) * camera.aspect);
    const width = 2 * dist * Math.tan(hfov / 2) * (camera.aspect < 1 ? 0.92 : 0.66);
    const place = new Matrix4().compose(centre, this.qA, new Vector3(1, 1, 1));
    return { place, width };
  }

  get inFilm(): boolean {
    return this.time < this.film;
  }

  skipToEnd(): void {
    this.time = this.duration;
  }

  update(dt: number, camera: PerspectiveCamera, walkFov = camera.fov): IntroState {
    this.time += dt;
    const r = this.time - this.film; // real-time sequences
    const done = this.time >= this.duration;
    if (this.reduced) return this.updateReduced(r, camera, done);

    // camera: held on the wide view with a slow push through the dust, then the descent
    // 7.5 s for the descent: a quintic over L metres in T seconds peaks at 5.77·L/T², so a longer T reads as a
    // crane move rather than a drop
    const desc = ease((r - 13.0) / 7.5);
    if (desc <= 0) {
      const fwd = GRAND_VIEW.target.clone().sub(GRAND_VIEW.pos).normalize();
      this.push.copy(GRAND_VIEW.pos).addScaledVector(fwd, 5 * smoothstep(-0.5, 13, r) - 5);
      camera.position.copy(this.push);
      camera.quaternion.copy(this.qA);
    } else {
      this.curve.getPointAt(desc, camera.position);
      camera.quaternion.slerpQuaternions(this.qA, this.qB, ease((desc - 0.1) / 0.9));
    }
    const fov = GRAND_VIEW.fov + (walkFov - GRAND_VIEW.fov) * ease((desc - 0.15) / 0.85);
    if (Math.abs(camera.fov - fov) > 1e-4) {
      camera.fov = fov;
      camera.updateProjectionMatrix();
    }
    camera.updateMatrixWorld();

    const title = smoothstep(0.4, 2.2, r) * (r < 9 ? 1 : 0);
    const line = smoothstep(2.0, 3.4, r) * (r < 9 ? 1 : 0);
    const dis = clamp((r - 5.0) / 2.8, 0, 1);
    const form = clamp((r - 7.0) / 4.2, 0, 1);
    const opacity = r < 5 ? 0.28 * title : 0.28 + 0.72 * smoothstep(5, 5.8, r);
    const revealT = clamp((r - 10.0) / 5.0, 0, 1);
    return {
      fade: done ? 1 : r < 0 ? 1 : 1,
      film: r < -0.25,
      dark: 1 - smoothstep(10.5, 15.0, r),
      revealR: r < 10 ? -1 : 4800 * Math.pow(revealT, 2.2) + 20 * revealT,
      revealW: 40 + 260 * revealT,
      particles: { dis, form, opacity: opacity * (1 - smoothstep(14.5, 17.5, r)), title, line },
      done,
    };
  }

  /** reduced motion: the type over the dark, then a quiet cut through darkness to the walk; no flight, no dust */
  private updateReduced(r: number, camera: PerspectiveCamera, done: boolean): IntroState {
    const cut = r >= 4.4;
    camera.position.copy(cut ? this.handoff.pos : GRAND_VIEW.pos);
    camera.quaternion.copy(cut ? this.handoff.quat : this.qA);
    camera.updateMatrixWorld();
    const title = smoothstep(0.2, 1.2, r) * (1 - smoothstep(3.4, 4.2, r));
    return {
      fade: cut ? smoothstep(4.4, 6, r) : 1 - smoothstep(3.6, 4.4, r),
      film: false,
      dark: cut ? 0 : 1,
      revealR: cut ? 1e6 : -1,
      revealW: 40,
      particles: { dis: 0, form: 0, opacity: 0, title, line: title },
      done,
    };
  }
}
