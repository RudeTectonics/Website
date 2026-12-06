import { CatmullRomCurve3, Vector3 } from 'three';
import { monotoneCubic } from '../core/math';
import type { RouteDef } from './masterplan';

export interface RouteSample {
  x: number;
  /** ground level (no eye height) */
  y: number;
  z: number;
}

/**
 * The one geometric definition of a walkable route, shared by the camera (camera/Route.ts), the terrain grading
 * and the road surface (world/heightfield.ts, world/Hillside.ts), so the walker and the ground always coincide.
 *
 *  - Plan (x, z): a centripetal Catmull-Rom curve through the control points. With `def.corner` set, each interior
 *    control point is replaced by two points that far either side of it, so a right-angle street corner is
 *    rounded inside the street instead of bulging 30 m out into the blocks.
 *  - Height: a monotone cubic over horizontal distance through the control heights. It never overshoots: a spline
 *    through 3D points carried the grand stair's descent past its foot and put the eye 2 m under the paving.
 *
 * Returns samples about `spacing` metres apart in plan, from the first control point to the last.
 */
export function sampleRoute(def: Pick<RouteDef, 'points' | 'corner'>, spacing = 0.5): RouteSample[] {
  let ctrl = def.points.map(([x, z, y]) => [x, z, y ?? 0] as [number, number, number]);
  if (def.corner && ctrl.length > 2) {
    const out: Array<[number, number, number]> = [ctrl[0]];
    for (let i = 1; i < ctrl.length - 1; i++) {
      const [a, p, b] = [ctrl[i - 1], ctrl[i], ctrl[i + 1]];
      const la = Math.hypot(a[0] - p[0], a[1] - p[1]);
      const lb = Math.hypot(b[0] - p[0], b[1] - p[1]);
      const r = Math.min(def.corner, la * 0.3, lb * 0.3);
      const at = (q: [number, number, number], l: number): [number, number, number] => [
        p[0] + ((q[0] - p[0]) / l) * r,
        p[1] + ((q[1] - p[1]) / l) * r,
        p[2] + ((q[2] - p[2]) / l) * r,
      ];
      out.push(at(a, la), at(b, lb));
    }
    out.push(ctrl[ctrl.length - 1]);
    ctrl = out;
  }
  const segs = Math.max(1, ctrl.length - 1);
  const plan = new CatmullRomCurve3(ctrl.map(([x, z]) => new Vector3(x, 0, z)), false, 'centripetal');
  // a whole number of samples per segment, so every control point is a sample (three.js gives each segment an
  // equal share of t) and its height key sits exactly on it
  const per = Math.max(4, Math.ceil(plan.getLength() / spacing / segs));
  const pts = plan.getPoints(per * segs);
  const flat = [0];
  for (let i = 1; i < pts.length; i++) flat.push(flat[i - 1] + pts[i].distanceTo(pts[i - 1]));
  // keys strictly increasing even if two control points share a plan position
  const height = monotoneCubic(ctrl.map(([, , y], k) => [flat[k * per] + k * 1e-6, y] as [number, number]));
  return pts.map((p, i) => ({ x: p.x, y: height(flat[i]), z: p.z }));
}
