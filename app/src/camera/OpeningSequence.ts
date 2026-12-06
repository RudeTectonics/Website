import { CatmullRomCurve3, Matrix4, PerspectiveCamera, Quaternion, Vector3 } from 'three';
import { clamp, monotoneCubic, smoothstep } from '../core/math';
import { COURT } from '../city/masterplan';

/**
 * THE OPENING (Phase 1.2) — five sequences on one continuous camera move.
 *
 *  I    Abstraction      0–9 s   Darkness. Water rising in a bronze-rimmed basin; a line of light at the
 *                                foot of a concrete wall. Scale and place are not yet legible.
 *  II   Suspense         9–19 s  The eye lifts and moves north along the passage: 14 m of concrete either
 *                                side, a slot of sky above, light at the end.
 *  III  Threshold        19–29 s Release into the Meridian Court. The water line runs ahead on True North
 *                                between the wings; the bronze gnomon on its dial, a quiet signature.
 *  IV   Revelation       29–43 s At the open edge the eye rises 26 m over the cascades: the boulevard and its
 *                                water, the Javits Center, downtown on the horizon, the hills to the right,
 *                                mountains beyond. A held view.
 *  V    Handoff          43–52 s The eye descends the axis to the head of the boulevard; the name appears
 *                                and withdraws; the walk begins exactly where the camera stops.
 *
 * Engineering: one centripetal Catmull-Rom spline for position, traversed by arc length; the distance
 * travelled over time is a monotone cubic through authored keys (continuous velocity, no overshoot, at rest
 * at both ends); orientation looks at a second smooth spline of targets (no Euler interpolation, no flips).
 * Frame-rate independent: everything is a function of elapsed time.
 */

export interface OpeningState {
  fade: number;
  ambient: number;
  exposure: number;
  letterbox: number;
  title: number;
  done: boolean;
}

const Y = COURT.y;
const EYE = 1.68;

/** position control points (world) */
const PATH = [
  [0.32, Y + 0.42, 96.3],
  [0.26, Y + 0.6, 93.2],
  [0.0, Y + 1.2, 88.5],
  [0.0, Y + EYE, 80.5],
  [0.0, Y + EYE, 72.0],
  [-1.2, Y + EYE, 48.0],
  [-2.2, Y + 1.9, 18.0],
  [-1.4, Y + 5.0, -6.0],
  [-0.4, Y + 18.0, -24.0],
  [0.0, Y + 26.0, -38.0],
  [0.0, Y + 22.0, -46.0],
  [0.0, 9.0, -54.0],
  [0.0, EYE, -62.0],
].map(([x, y, z]) => new Vector3(x, y, z));

/** [time (s), fraction of the path's length] — monotone; the profile is the pacing */
const DIST: Array<[number, number]> = [
  [0, 0],
  [9, 0.045],
  [19, 0.13],
  [29, 0.43],
  [37, 0.66],
  [43, 0.72],
  [52, 1.0],
];

/** [time, look target] */
const LOOK: Array<[number, [number, number, number]]> = [
  [0, [0.0, Y + 0.12, 94.6]],
  [6, [0.0, Y + 0.3, 89.0]],
  [11, [0.0, Y + 3.0, 66.0]],
  [17, [0.0, Y + 6.5, 40.0]],
  [23, [-3.0, Y + 6.0, -20.0]],
  [29, [-8.0, Y + 8.0, -160.0]],
  [35, [-70.0, 22.0, -620.0]],
  [41, [-130.0, 16.0, -900.0]],
  [46, [-40.0, 10.0, -700.0]],
  [52, [0.0, 0.0, 0.0]], // replaced by the walking gaze at the handoff
];

export const DURATION = DIST[DIST.length - 1][0];

const monotone = (keys: Array<[number, number]>) => monotoneCubic(keys);

export class OpeningSequence {
  time = 0;
  private path = new CatmullRomCurve3(PATH, false, 'centripetal');
  private look: CatmullRomCurve3;
  private dist = monotone(DIST);
  private m = new Matrix4();
  private up = new Vector3(0, 1, 0);
  private p = new Vector3();
  private t = new Vector3();
  private q = new Quaternion();
  /** the walking pose the opening hands over to */
  readonly handoff: { pos: Vector3; quat: Quaternion };
  /** still compositions for reduced motion: [start time, path fraction, look time] */
  private stills: Array<[number, number, number]> = [
    [0, 0.0, 0],
    [9, 0.12, 13],
    [19, 0.42, 26],
    [29, 0.7, 40],
    [43, 1.0, 52],
  ];

  constructor(private reduced = false, handoff?: { pos: Vector3; quat: Quaternion }) {
    const end = PATH[PATH.length - 1];
    this.handoff = handoff ?? { pos: end.clone(), quat: new Quaternion() };
    // the final look target continues the walking gaze, so the last frame of the opening is the first of the walk
    const fwd = new Vector3(0, 0, -1).applyQuaternion(this.handoff.quat).multiplyScalar(400);
    const last = LOOK[LOOK.length - 1];
    last[1] = [this.handoff.pos.x + fwd.x, this.handoff.pos.y + fwd.y, this.handoff.pos.z + fwd.z];
    this.look = new CatmullRomCurve3(LOOK.map(([, v]) => new Vector3(...v)), false, 'centripetal');
    this.lookParam = monotone(LOOK.map(([t], i) => [t, i / (LOOK.length - 1)] as [number, number]));
    // the path ends exactly at the walking position
    this.path.points[this.path.points.length - 1].copy(this.handoff.pos);
    // arc-length table at ≈ 4 cm: three.js's default (200 divisions, ≈ 1 m here) interpolates linearly between
    // samples, which shows as small jumps in speed at every division. A whole number of divisions per segment:
    // three.js gives every segment an equal share of t, so the parametric rate changes at each knot, and a
    // table interval straddling a knot misplaces the camera by millimetres (a one-frame jolt, measured 13 m/s²)
    const segs = PATH.length - 1;
    this.path.arcLengthDivisions = segs * Math.ceil(4000 / segs);
    this.path.updateArcLengths();
  }

  get done(): boolean {
    return this.time >= DURATION;
  }

  skipToEnd(): void {
    this.time = DURATION;
  }

  /** the look spline's parameter over time: monotone cubic through the key times (C1, at rest at both ends) */
  private lookParam: (t: number) => number;

  private poseAt(time: number, cam: PerspectiveCamera): void {
    const f = this.dist(time);
    this.path.getPointAt(clamp(f, 0, 1), this.p);
    this.look.getPoint(this.lookParam(time), this.t);
    if (time >= DURATION) {
      cam.position.copy(this.handoff.pos);
      cam.quaternion.copy(this.handoff.quat);
      return;
    }
    cam.position.copy(this.p);
    this.m.lookAt(this.p, this.t, this.up);
    this.q.setFromRotationMatrix(this.m);
    // the last two seconds settle exactly onto the walking orientation
    const w = smoothstep(DURATION - 2.5, DURATION, time);
    cam.quaternion.slerpQuaternions(this.q, this.handoff.quat, w);
  }

  update(dt: number, cam: PerspectiveCamera, fov: number): OpeningState {
    this.time = Math.min(DURATION, this.time + dt);
    const t = this.time;
    if (this.reduced) {
      // still compositions joined by fades through darkness; no camera motion
      let k = 0;
      while (k + 1 < this.stills.length && t >= this.stills[k + 1][0]) k++;
      const [t0, frac, lt] = this.stills[k];
      const t1 = k + 1 < this.stills.length ? this.stills[k + 1][0] : DURATION;
      this.path.getPointAt(frac, this.p);
      this.look.getPoint(this.lookParam(lt), this.t);
      if (k === this.stills.length - 1) {
        cam.position.copy(this.handoff.pos);
        cam.quaternion.copy(this.handoff.quat);
      } else {
        cam.position.copy(this.p);
        this.m.lookAt(this.p, this.t, this.up);
        cam.quaternion.setFromRotationMatrix(this.m);
      }
      cam.fov = fov;
      cam.updateProjectionMatrix();
      const edge = Math.min(smoothstep(t0, t0 + 1.2, t), k === this.stills.length - 1 ? 1 : 1 - smoothstep(t1 - 1.2, t1, t));
      return this.state(t, edge);
    }
    this.poseAt(t, cam);
    if (cam.fov !== fov) {
      cam.fov = fov;
      cam.updateProjectionMatrix();
    }
    return this.state(t, 1);
  }

  private state(t: number, cutFade: number): OpeningState {
    // I: out of darkness slowly; the passage stays dim; the court opens the exposure
    const fade = smoothstep(0.4, 5.5, t) * cutFade;
    const open = smoothstep(17, 27, t);
    return {
      fade,
      ambient: 0.35 + 0.65 * open,
      exposure: 0.8 + 0.2 * open,
      letterbox: 1 - smoothstep(44, 51, t),
      title: smoothstep(43.5, 46, t) * (1 - smoothstep(49.5, 51.5, t)),
      done: t >= DURATION,
    };
  }
}
