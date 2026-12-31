/**
 * The scroll tour (25 December 2026): one curated circulation route through the museum, walked by scrolling.
 *
 * The route visits the works in the order a visitor would: the Architecture hall up its east wall, Javits at its end
 * and back down the west wall; the Art gallery's paintings westward, the moss garden under the oculus, a pause at the
 * glass facing the courtyard garden on the way back; the Concepts room round its walls and beneath the installation;
 * and back to the atrium. Each leg between two stops is a path on the collision grid that keeps to the middle of
 * doorways and clear of furniture (A* with a clearance cost), smoothed and resampled every 0.25 m, so scrolling moves
 * the body along a continuous line and never through anything. The stops are detents: the route slows into each and
 * the gaze turns to the work, so a visitor who scrolls steadily stops before every work in turn.
 */
import * as THREE from 'three';
import type { Grid } from './world';
import { RADIUS, anglesOf, type Facing } from './nav';

export interface TourStop { id: string; x: number; z: number; face: Facing; work?: string; lv?: number }

export class Tour {
  pts: THREE.Vector2[] = [];          // the route, every ~0.25 m
  lvs: number[] = [];                 // the level of each point (1 January 2027: the route climbs to the mezzanine)
  cum: number[] = [];                 // arc length at each point
  stops: (TourStop & { s: number })[] = [];
  ready = false;
  length = 0;

  constructor(private grid: Grid) {}

  /** builds the route leg by leg, yielding between legs so the page never stalls */
  async build(stops: TourStop[]) {
    const pts: THREE.Vector2[] = [];
    const out: (TourStop & { s: number })[] = [];
    let prev: TourStop | undefined;
    for (const st of stops) {
      const lv = st.lv ?? 0;
      if (this.grid.clearance(st.x, st.z, lv) < RADIUS) {
        const f = this.grid.nearestFree(st.x, st.z, RADIUS + 0.02, 2.0, lv);
        if (!f) continue;
        st.x = f.x; st.z = f.z;
      }
      if (!prev) { pts.push(new THREE.Vector2(st.x, st.z)); out.push({ ...st, s: 0 }); prev = st; continue; }
      const leg = this.grid.path(prev.x, prev.z, st.x, st.z, RADIUS + 0.06, prev.lv ?? 0, lv);
      if (!leg || leg.length < 2) continue;        // unreachable (should not happen): leave that stop out
      // the rounded corners must still be walkable, level to level (1 January 2027: at the stair's foot the rounding cut
      // the corner off the treads); where they are not, the leg keeps its exact path
      let sm = smooth(leg);
      {
        let L = prev.lv ?? 0;
        for (let i = 1; i < sm.length && L >= 0; i++) L = this.grid.trace(sm[i - 1].x, sm[i - 1].y, L, sm[i].x, sm[i].y, RADIUS * 0.8);
        if (L < 0) sm = leg;
      }
      for (let i = 1; i < sm.length; i++) pts.push(sm[i]);
      out.push({ ...st, s: -1 });
      prev = st;
      await new Promise((r) => setTimeout(r, 0));
    }
    // resample every 0.25 m, and give each stop its place along the route
    const res: THREE.Vector2[] = [pts[0].clone()], cum = [0];
    let acc = 0;
    for (let i = 1; i < pts.length; i++) {
      const a = pts[i - 1], b = pts[i], L = a.distanceTo(b);
      let t = 0.25 - acc;
      while (t <= L) { res.push(a.clone().lerp(b, t / L)); cum.push(cum[cum.length - 1] + 0.25); t += 0.25; }
      acc = L - (t - 0.25);
    }
    this.pts = res; this.cum = cum; this.length = cum[cum.length - 1];
    const lvs = [out[0]?.lv ?? 0];
    for (let i = 1; i < res.length; i++) {
      const L = this.grid.trace(res[i - 1].x, res[i - 1].y, lvs[i - 1], res[i].x, res[i].y, 0.05);
      lvs.push(L >= 0 ? L : this.grid.levelNear(res[i].x, res[i].y, this.grid.floorAt(res[i - 1].x, res[i - 1].y, lvs[i - 1])));
    }
    this.lvs = lvs;
    let from = 0;
    for (const st of out) {
      let best = from, bd = Infinity;
      for (let i = from; i < res.length; i++) { const d = Math.hypot(res[i].x - st.x, res[i].y - st.z); if (d < bd) { bd = d; best = i; } if (d > bd + 6 && bd < 0.6) break; }
      st.s = cum[best]; from = best;
    }
    this.stops = out;
    this.ready = res.length > 4;
  }

  /** the level of the route at s (1 January 2027): the walker follows the route's level, not its own */
  lvAt(s: number) {
    const L = this.length, u = ((s % L) + L) % L, i = Math.min(this.pts.length - 1, Math.round(u / 0.25));
    return this.lvs[i] ?? 0;
  }

  at(s: number) {
    const L = this.length, u = ((s % L) + L) % L, i = Math.min(this.pts.length - 2, Math.floor(u / 0.25)), t = (u - i * 0.25) / 0.25;
    return this.pts[i].clone().lerp(this.pts[i + 1], t);
  }

  /** the route's direction at s, looking a few metres ahead (or behind, walking back) */
  heading(s: number, back: boolean) {
    const a = this.at(s), b = this.at(s + (back ? -3 : 3));
    return Math.atan2(b.x - a.x, -(b.y - a.y));
  }

  /** the point of the route nearest a place, in plain sight of it; where the route passes by more than once (out and
   *  back), the passage running the way the visitor is looking is preferred, so the first scroll walks on, not back */
  nearest(x: number, z: number, yaw?: number, lv = 0) {
    let best = -1, bd = Infinity;
    const fx = yaw === undefined ? 0 : Math.sin(yaw), fz = yaw === undefined ? 0 : -Math.cos(yaw);
    for (let i = 0; i < this.pts.length; i += 2) {
      const p = this.pts[i], d = Math.hypot(p.x - x, p.y - z);
      let score = d;
      if (yaw !== undefined) {
        const q = this.pts[Math.min(this.pts.length - 1, i + 8)], tx = q.x - p.x, tz = q.y - p.y, L = Math.hypot(tx, tz) || 1;
        score += (1 - (tx * fx + tz * fz) / L) * 3.0;      // up to 6 m of penalty for a passage heading the other way
      }
      if ((this.lvs[i] ?? 0) !== lv) continue;               // a passage on the other level (above or below) is not near
      if (score < bd && (d < 1 || this.grid.clear(x, z, p.x, p.y, RADIUS * 0.9, lv))) { bd = score; best = i; }
    }
    return best < 0 ? null : { s: this.cum[best], d: Math.hypot(this.pts[best].x - x, this.pts[best].y - z) };
  }

  /** the stop nearest along the route to s (within reach), if any */
  stopNear(s: number, reach: number) {
    let best: (TourStop & { s: number }) | undefined, bd = reach;
    for (const st of this.stops) {
      let d = Math.abs(st.s - s); d = Math.min(d, this.length - d);
      if (d < bd) { bd = d; best = st; }
    }
    return best ? { stop: best, d: bd } : undefined;
  }
  next(s: number, dir: number) {
    const ss = this.stops.map((st) => st.s).sort((a, b) => a - b);
    if (dir > 0) return ss.find((v) => v > s + 0.3) ?? ss[0] + this.length;
    for (let i = ss.length - 1; i >= 0; i--) if (ss[i] < s - 0.3) return ss[i];
    return ss[ss.length - 1] - this.length;
  }
}

/** corners rounded (Chaikin, twice), so the walk turns in curves rather than at points */
function smooth(p: THREE.Vector2[]) {
  let q = p;
  for (let k = 0; k < 2; k++) {
    const r = [q[0]];
    for (let i = 0; i < q.length - 1; i++) {
      const a = q[i], b = q[i + 1];
      if (a.distanceTo(b) < 0.6) { r.push(b); continue; }
      r.push(a.clone().lerp(b, 0.25), a.clone().lerp(b, 0.75));
    }
    r.push(q[q.length - 1]);
    q = r;
  }
  return q;
}

export const faceOf = (from: THREE.Vector3, to: THREE.Vector3, vfov = 56): Facing => ({ ...anglesOf(to.clone().sub(from)), vfov });
