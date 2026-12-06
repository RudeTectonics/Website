import { Vector3 } from 'three';
import { EYE_HEIGHT } from '../config/experience';
import { smoothstep } from '../core/math';
import { sampleRoute } from '../city/routePath';
import type { RouteDef } from '../city/masterplan';

/**
 * A walkable path through the city. The authored control points [x, z, ground y] become a curve through
 * city/routePath.ts (rounded corners in plan, monotone heights that never dip below a landing), then resampled
 * at 1 m spacing into an arc-length table: s (metres walked) maps linearly to position, so constant input gives
 * constant speed.
 * Heading is smoothed over a few metres so the view never turns abruptly.
 */
export class Route {
  readonly length: number;
  private pts: Vector3[] = [];
  private cum: number[] = [];
  private static readonly STEP = 1;

  constructor(readonly def: RouteDef) {
    // the shared definition (plan spline, monotone heights, eased corners): the ground is graded to the same curve
    const raw = sampleRoute(def, 0.5).map((p) => new Vector3(p.x, p.y + EYE_HEIGHT, p.z));
    const rawCum = [0];
    for (let i = 1; i < raw.length; i++) rawCum.push(rawCum[i - 1] + raw[i].distanceTo(raw[i - 1]));
    const total = rawCum[rawCum.length - 1];
    let j = 0;
    for (let s = 0; s <= total + 1e-6; s += Route.STEP) {
      while (j < raw.length - 2 && rawCum[j + 1] < s) j++;
      const t = (s - rawCum[j]) / Math.max(1e-6, rawCum[j + 1] - rawCum[j]);
      this.pts.push(raw[j].clone().lerp(raw[j + 1], Math.min(1, t)));
      this.cum.push(s);
    }
    if (this.cum[this.cum.length - 1] < total) {
      this.pts.push(raw[raw.length - 1].clone());
      this.cum.push(total);
    }
    this.length = total;
  }

  private idx(s: number): { i: number; t: number } {
    s = Math.max(0, Math.min(this.length, s));
    const i = Math.min(this.pts.length - 2, Math.floor(s / Route.STEP));
    const span = this.cum[i + 1] - this.cum[i];
    return { i, t: span > 0 ? (s - this.cum[i]) / span : 0 };
  }

  pointAt(s: number, out = new Vector3()): Vector3 {
    const { i, t } = this.idx(s);
    return out.copy(this.pts[i]).lerp(this.pts[i + 1], t);
  }

  /** ground height under the walker */
  groundAt(s: number): number {
    return this.pointAt(s).y - EYE_HEIGHT;
  }

  /** heading as camera yaw (0 = looking north / −Z), averaged over ±6 m so corners turn the view gently */
  yawAt(s: number): number {
    const a = this.pointAt(s - 6);
    const b = this.pointAt(s + 6);
    return Math.atan2(-(b.x - a.x), -(b.z - a.z));
  }

  /** slope pitch along the route (radians, + = climbing) */
  slopeAt(s: number): number {
    const a = this.pointAt(s - 8);
    const b = this.pointAt(s + 8);
    return Math.atan2(b.y - a.y, Math.hypot(b.x - a.x, b.z - a.z));
  }

  gazeAt(s: number): { yaw: number; pitch: number } {
    const k = this.def.gaze;
    if (s <= k[0].s) return { yaw: k[0].yaw, pitch: k[0].pitch };
    for (let i = 1; i < k.length; i++) {
      if (s <= k[i].s) {
        const t = smoothstep(k[i - 1].s, k[i].s, s);
        return { yaw: k[i - 1].yaw + (k[i].yaw - k[i - 1].yaw) * t, pitch: k[i - 1].pitch + (k[i].pitch - k[i - 1].pitch) * t };
      }
    }
    const l = k[k.length - 1];
    return { yaw: l.yaw, pitch: l.pitch };
  }
}
