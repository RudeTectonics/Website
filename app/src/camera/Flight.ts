import { CatmullRomCurve3, Matrix4, Quaternion, Vector3 } from 'three';
import { clamp } from '../core/math';

/** Height of the tallest obstacle (terrain or building) at a world position, in metres. */
export type ClearanceFn = (x: number, z: number) => number;

export interface FlightPose {
  pos: Vector3;
  quat: Quaternion;
}

/** Quintic smootherstep: zero velocity and acceleration at both ends (no jolt on departure or arrival). */
const smoother = (t: number): number => {
  t = clamp(t, 0, 1);
  return t * t * t * (t * (t * 6 - 15) + 10);
};
const band = (a: number, b: number, t: number): number => smoother((t - a) / (b - a));

/**
 * A curated camera flight between two composed poses (DESIGN_BIBLE §6, Phase 1.2 navigation).
 *
 *  - Path: a centripetal Catmull-Rom spline from the departure, up to a cruise altitude that clears every
 *    terrain and building sample along it with a margin, and down onto the arrival along its own view
 *    direction, so the last seconds are a composed approach rather than a drop.
 *  - Timing: arc-length parameterised (getPointAt), driven by a quintic ease, so speed rises and falls
 *    continuously and is independent of frame rate.
 *  - Orientation: quaternion blend from the departure view to the path heading (gently pitched toward the
 *    ground when high), then to the arrival view. No Euler interpolation, no flips.
 */
export class Flight {
  readonly duration: number;
  private curve: CatmullRomCurve3;
  private t = 0;
  private m = new Matrix4();
  private qPath = new Quaternion();
  private qa = new Quaternion();
  private up = new Vector3(0, 1, 0);
  private ahead = new Vector3();
  private here = new Vector3();
  done = false;

  constructor(
    readonly from: FlightPose,
    readonly to: FlightPose,
    clearance: ClearanceFn,
    opts: { reducedMotion?: boolean; minDuration?: number } = {},
  ) {
    const a = from.pos;
    const b = to.pos;
    const flat = Math.hypot(b.x - a.x, b.z - a.z);
    const dirAB = new Vector3(b.x - a.x, 0, b.z - a.z).normalize();
    if (flat < 1e-3) dirAB.set(0, 0, -1);
    const fwdA = new Vector3(0, 0, -1).applyQuaternion(from.quat).setY(0).normalize();
    const fwdB = new Vector3(0, 0, -1).applyQuaternion(to.quat).setY(0).normalize();
    // depart along the current view only if it already points roughly toward the destination
    const depart = fwdA.dot(dirAB) > 0.2 ? fwdA.clone().lerp(dirAB, 0.5).normalize() : dirAB.clone();
    const arrive = fwdB.dot(dirAB) > -0.2 ? fwdB : dirAB;

    // cruise: proportional to distance, capped; long flights show the plan of the city
    let lift = clamp(flat * 0.11, 6, 240);
    const lead = clamp(flat * 0.18, 4, 180);
    const build = (): CatmullRomCurve3 => {
      const top = Math.max(a.y, b.y) + lift;
      const p1 = a.clone().addScaledVector(depart, lead * 0.6);
      p1.y = a.y + (top - a.y) * 0.45;
      const m1 = a.clone().lerp(b, 0.38);
      m1.y = top;
      const m2 = a.clone().lerp(b, 0.68);
      m2.y = top * 0.92 + b.y * 0.08;
      const p2 = b.clone().addScaledVector(arrive, -lead);
      p2.y = b.y + Math.min(lift * 0.3, 18 + flat * 0.02);
      // a short, nearly level final approach along the arrival view: without it the spline can undershoot the
      // eye-level arrival from above and graze the ground in the last metres (measured: 1.7 m below eye, 3 m out)
      const q2 = b.clone().addScaledVector(arrive, -clamp(lead * 0.3, 8, 40));
      q2.y = b.y + Math.max(1.2, (p2.y - b.y) * 0.16);
      const pts = flat < 60 ? [a, p1, p2, b] : [a, p1, m1, m2, p2, q2, b];
      const c = new CatmullRomCurve3(pts, false, 'centripetal');
      // a fine arc-length table (≈ 0.5 m): the default 200 divisions are metres apart on a long flight and
      // show as steps in speed. A whole number of divisions per segment, so every knot (where three.js's
      // uniform-in-t parameterisation changes rate) falls on a table sample and is never interpolated across
      const segs = pts.length - 1;
      c.arcLengthDivisions = segs * Math.ceil(clamp(flat * 2.5, 400, 8000) / segs);
      c.updateArcLengths();
      return c;
    };
    this.curve = build();
    // raise the cruise until every interior sample clears terrain and buildings
    for (let iter = 0; iter < 6; iter++) {
      let worst = 0;
      const v = new Vector3();
      for (let i = 1; i < 160; i++) {
        const u = i / 160;
        if (u < 0.06 || u > 0.94) continue; // departure and arrival are on open ground by construction
        this.curve.getPointAt(u, v);
        worst = Math.max(worst, clearance(v.x, v.z) + 14 - v.y);
      }
      if (worst <= 0) break;
      lift += worst + 10;
      this.curve = build();
    }

    const len = this.curve.getLength();
    // 3–6 s whatever the distance (the brief): short hops unhurried, the longest crossings still brief
    const base = flat < 200 ? 3 + flat / 200 : 3 + flat / 900;
    this.duration = opts.reducedMotion ? 0.001 : clamp(Math.max(opts.minDuration ?? 0, base, len / 520), 3, 6);
  }

  /** advance; returns true when finished */
  update(dt: number, outPos: Vector3, outQuat: Quaternion): boolean {
    this.t = Math.min(1, this.t + dt / this.duration);
    const u = smoother(this.t);
    this.curve.getPointAt(u, outPos);
    // path heading: look a little ahead along the curve, level-ish, gently down when high
    this.curve.getPointAt(Math.min(1, u + 0.06), this.ahead);
    this.here.copy(outPos);
    const dx = this.ahead.x - this.here.x;
    const dz = this.ahead.z - this.here.z;
    const h = Math.hypot(dx, dz);
    const height = outPos.y - Math.min(this.from.pos.y, this.to.pos.y);
    const pitch = clamp(Math.atan2(this.ahead.y - this.here.y, Math.max(h, 1e-3)) * 0.35 - clamp(height / 900, 0, 0.22), -0.35, 0.2);
    const yaw = h > 1e-3 ? Math.atan2(-dx, -dz) : 0;
    this.ahead.set(this.here.x - Math.sin(yaw) * Math.cos(pitch), this.here.y + Math.sin(pitch), this.here.z - Math.cos(yaw) * Math.cos(pitch));
    this.m.lookAt(this.here, this.ahead, this.up);
    this.qPath.setFromRotationMatrix(this.m);
    // blend: departure view → path heading → arrival view
    this.qa.slerpQuaternions(this.from.quat, this.qPath, band(0, 0.35, this.t));
    outQuat.slerpQuaternions(this.qa, this.to.quat, band(0.5, 0.97, this.t));
    if (this.t >= 1) {
      outPos.copy(this.to.pos);
      outQuat.copy(this.to.quat);
      this.done = true;
    }
    return this.done;
  }

  /** jump to the end (interrupt) */
  finish(outPos: Vector3, outQuat: Quaternion): void {
    this.t = 1;
    outPos.copy(this.to.pos);
    outQuat.copy(this.to.quat);
    this.done = true;
  }
}
