/**
 * Walking through the museum (23 December 2026): the visitor is a body 0.32 m in radius with eyes at 1.62 m, on the
 * floors of the collision grid. They can walk anywhere (keys, scroll, swipe), click a place on the floor to walk
 * there around whatever is in the way, or choose a work to be brought in front of it, facing it at eye level. Speed
 * builds and settles smoothly; the gaze turns ahead of the body and never faster than a person turns their head.
 * three.js coordinates throughout (y up).
 */
import * as THREE from 'three';
import type { Grid } from './world';

export const EYE = 1.65;
export const RADIUS = 0.32;
const wrap = (a: number) => Math.atan2(Math.sin(a), Math.cos(a));
export const dirOf = (yaw: number, pitch: number) => new THREE.Vector3(Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), -Math.cos(yaw) * Math.cos(pitch));
export const anglesOf = (d: THREE.Vector3) => { const n = d.clone().normalize(); return { yaw: Math.atan2(n.x, -n.z), pitch: Math.asin(THREE.MathUtils.clamp(n.y, -1, 1)) }; };

export interface Facing { yaw: number; pitch: number; vfov?: number }

export class Walker {
  pos = new THREE.Vector3();                 // the eyes
  view = { yaw: 0, pitch: 0, vfov: 56 };
  viewT = { yaw: 0, pitch: 0, vfov: 56 };
  dragging = false;
  // direct movement: forward/back and sideways in -1..1, turning in -1..1 (from keys)
  input = { f: 0, s: 0, t: 0, run: false };
  private vel = new THREE.Vector2();
  private path: THREE.Vector2[] | null = null;
  private seg = 0;
  private speed = 0;
  private stall = 0;
  private cruise = 1.4;
  private face?: Facing;
  private onArrive?: () => void;
  private eyeY = EYE;
  moving = false;
  baseVfov = 56;
  /** the level the body stands on (1 January 2027): 0 the ground, 1 the mezzanine, its stair, the bridge and balcony */
  lv = 0;
  private foot() { return this.grid.floorAt(this.pos.x, this.pos.z, this.lv); }
  /** may the body stand at (x, z) coming from where it is: the level it would be on there, or -1 */
  private stepTo(x: number, z: number, r = RADIUS - 0.04) {
    const L = this.grid.step(x, z, this.lv, this.foot(), r);
    if (L >= 0) return L;
    // easing out of a tight spot: allowed on the same level if it gives more room than here
    return this.grid.clearance(x, z, this.lv) > 0 && this.grid.clearance(x, z, this.lv) >= this.grid.clearance(this.pos.x, this.pos.z, this.lv) && !Number.isNaN(this.grid.h(x, z, this.lv)) ? this.lv : -1;
  }

  constructor(private grid: Grid) {}

  place(x: number, z: number, f: Facing, lv = 0) {
    this.stop();
    this.lv = lv < this.grid.levels ? lv : 0;
    this.pos.set(x, this.grid.floorAt(x, z, this.lv) + EYE, z);
    this.eyeY = this.pos.y;
    this.view.yaw = this.viewT.yaw = f.yaw; this.view.pitch = this.viewT.pitch = f.pitch;
    if (f.vfov) this.view.vfov = this.viewT.vfov = f.vfov;
  }

  stop() { this.path = null; this.speed = 0; this.face = undefined; this.onArrive = undefined; }

  /** moved along a route (the scroll tour): the body is set on the route, the gaze eased toward f; never into a wall */
  tracking = false;
  track(x: number, z: number, f?: Facing, lv?: number) {
    this.path = null; this.face = undefined; this.onArrive = undefined;
    this.tracking = true;
    // on the route, the route's own level (above the gallery's floor the mezzanine and the floor below share x and z);
    // a point where that level has no room is skipped
    let L = -1;
    if (lv !== undefined && lv < this.grid.levels && !Number.isNaN(this.grid.h(x, z, lv)) && this.grid.clearance(x, z, lv) >= RADIUS - 0.12) L = lv;
    else if (lv === undefined) L = this.stepTo(x, z, RADIUS - 0.05);
    if (L >= 0) { this.pos.x = x; this.pos.z = z; this.lv = L; }
    if (f && !this.dragging) { this.viewT.yaw = this.view.yaw + wrap(f.yaw - this.view.yaw); this.viewT.pitch = f.pitch; if (f.vfov) this.viewT.vfov = f.vfov; }
  }

  get walking() { return !!this.path; }

  /** walk to a floor point around whatever is in the way; false if it cannot be reached */
  goTo(x: number, z: number, opts: { face?: Facing; onArrive?: () => void; cruise?: number; lv?: number } = {}) {
    const lv = opts.lv ?? this.lv;
    const goal = this.grid.nearestFree(x, z, RADIUS + 0.02, 2.5, lv);
    if (!goal) return false;
    const p = this.grid.path(this.pos.x, this.pos.z, goal.x, goal.z, RADIUS + 0.02, this.lv, lv);
    if (!p || p.length < 2) {
      if (Math.hypot(goal.x - this.pos.x, goal.z - this.pos.z) < 0.05 && opts.face) { this.face = opts.face; this.faceNow(opts.face); opts.onArrive?.(); return true; }
      return false;
    }
    let L = 0;
    for (let i = 1; i < p.length; i++) L += p[i].distanceTo(p[i - 1]);
    this.path = p;
    this.seg = 0;
    // a stroll for a few steps, an unhurried walk across a room, a brisk one across the museum
    this.cruise = opts.cruise ?? THREE.MathUtils.clamp(1.8 + L / 6, 2.4, 6.5);        // (1 January 2027) quicker: about 60 % faster
    this.face = opts.face;
    this.onArrive = opts.onArrive;
    return true;
  }

  private faceNow(f: Facing) {
    this.viewT.yaw = this.view.yaw + wrap(f.yaw - this.view.yaw);
    this.viewT.pitch = f.pitch;
    if (f.vfov) this.viewT.vfov = f.vfov;
  }

  private remaining() {
    if (!this.path) return 0;
    let L = Math.hypot(this.path[this.seg + 1].x - this.pos.x, this.path[this.seg + 1].y - this.pos.z);
    for (let i = this.seg + 2; i < this.path.length; i++) L += this.path[i].distanceTo(this.path[i - 1]);
    return L;
  }

  /** a point along the remaining path, d metres ahead of the body */
  private ahead(d: number) {
    const p = this.path!;
    let x = this.pos.x, z = this.pos.z, i = this.seg + 1;
    while (i < p.length) {
      const L = Math.hypot(p[i].x - x, p[i].y - z);
      // (31 December 2026) L may be 0 (the body stands exactly on a corner, or on the goal itself): 0/0 made the point NaN,
      // the speed NaN, and a walk that had reached its goal never ended (the work never opened: the "frozen" museum)
      if (L >= d) { const t = L > 1e-9 ? d / L : 0; return new THREE.Vector2(x + (p[i].x - x) * t, z + (p[i].y - z) * t); }
      d -= L; x = p[i].x; z = p[i].y; i++;
    }
    return p[p.length - 1].clone();
  }

  update(dt: number) {
    // the gaze: eased toward where the visitor wants to look; while walking a path, never faster than ~80 deg/s
    const k = 1 - Math.exp(-dt * (this.dragging ? 18 : 6));
    let dy = wrap(this.viewT.yaw - this.view.yaw) * k;
    if ((this.path || this.tracking) && !this.dragging) dy = THREE.MathUtils.clamp(dy, -2.6 * dt, 2.6 * dt);     // ~150 deg/s while moving
    this.view.yaw += dy;
    this.view.pitch += (this.viewT.pitch - this.view.pitch) * k;
    this.view.vfov += (this.viewT.vfov - this.view.vfov) * k;
    if (this.input.t) { this.viewT.yaw += this.input.t * 1.6 * dt; }

    let moved = false;
    if (this.path) {
      const rem = this.remaining();
      const acc = 3.2;
      // turn first if the way lies behind: speed builds only once the body faces it
      const tgt = this.ahead(Math.min(1.1, rem));
      const dir = new THREE.Vector2(tgt.x - this.pos.x, tgt.y - this.pos.z);
      const heading = Math.atan2(dir.x, -dir.y);
      const facing = Math.cos(wrap(heading - this.view.yaw));
      const vmax = Math.min(this.cruise * Math.max(0.15, THREE.MathUtils.smoothstep(facing, -0.2, 0.85)), Math.sqrt(2 * 2.0 * rem));
      // (31 December 2026) speed eases in and out (no jolt as a walk sets off), within the same limits
      const want = this.speed + (vmax - this.speed) * (1 - Math.exp(-dt * 3.0));
      this.speed += THREE.MathUtils.clamp(want - this.speed, -acc * 1.6 * dt, acc * dt);
      if (!Number.isFinite(this.speed)) this.speed = 0;               // never let a bad number stall a walk
      const step = Math.min(rem, Math.max(this.speed, 0.04) * dt);
      if (dir.lengthSq() > 1e-8) {
        dir.normalize();
        const can = (x: number, z: number) => this.stepTo(x, z) >= 0;
        let nx = this.pos.x + dir.x * step, nz = this.pos.z + dir.y * step;
        if (!can(nx, nz)) {
          // the look-ahead cut a corner: head for the path's next corner itself, and failing that slide along the edge
          const q = this.path[Math.min(this.seg + 1, this.path.length - 1)];
          const d2 = new THREE.Vector2(q.x - this.pos.x, q.y - this.pos.z);
          if (d2.lengthSq() > 1e-8) { d2.normalize(); nx = this.pos.x + d2.x * step; nz = this.pos.z + d2.y * step; }
          if (!can(nx, nz)) {
            if (can(this.pos.x + dir.x * step, this.pos.z)) { nx = this.pos.x + dir.x * step; nz = this.pos.z; }
            else if (can(this.pos.x, this.pos.z + dir.y * step)) { nx = this.pos.x; nz = this.pos.z + dir.y * step; }
            else { nx = this.pos.x; nz = this.pos.z; }
          }
        }
        if (nx !== this.pos.x || nz !== this.pos.z) { const L = this.stepTo(nx, nz); if (L >= 0) this.lv = L; this.pos.x = nx; this.pos.z = nz; moved = true; }
      }
      // advance along the path's corners as they are passed
      const p = this.path;
      while (this.seg < p.length - 2 && Math.hypot(p[this.seg + 1].x - this.pos.x, p[this.seg + 1].y - this.pos.z) < 0.45) this.seg++;
      // the gaze: ahead along the way, then turning to what the walk is for over the last metres
      const look = this.ahead(Math.min(3.0, rem));
      const ly = Math.atan2(look.x - this.pos.x, -(look.y - this.pos.z));
      const kf = this.face ? 1 - THREE.MathUtils.smoothstep(rem, 0.0, 3.2) : 0;
      if (!this.dragging) {
        const y0 = this.view.yaw + wrap(ly - this.view.yaw);
        const fy = this.face ? y0 + wrap(this.face.yaw - y0) : y0;
        if (rem > 0.3 || this.face) this.viewT.yaw = y0 + (fy - y0) * kf;
        this.viewT.pitch = this.face ? this.face.pitch * kf : this.viewT.pitch * (1 - k);
        if (this.face?.vfov) this.viewT.vfov = this.baseVfov + (this.face.vfov - this.baseVfov) * kf;
      }
      // arrived: within 2 cm and slow, or exactly there whatever the speed; and a walk that has made no progress for
      // two seconds (the way blocked at its very end) ends where it is, so nothing waiting on it waits for ever
      if (moved) this.stall = 0; else this.stall += dt;
      if ((rem < 0.02 && this.speed < 0.3) || rem < 1e-4 || this.stall > 2) {
        this.stall = 0;
        const done = this.onArrive;
        if (this.face) this.faceNow(this.face);
        this.path = null; this.speed = 0; this.face = undefined; this.onArrive = undefined;
        done?.();
      }
    } else if (this.input.f || this.input.s) {
      const v = this.input.run ? 5.0 : 2.8;
      const fw = new THREE.Vector2(Math.sin(this.view.yaw), -Math.cos(this.view.yaw));
      const rt = new THREE.Vector2(-fw.y, fw.x);
      const want = fw.multiplyScalar(this.input.f * v).add(rt.multiplyScalar(this.input.s * v * 0.8));
      this.vel.lerp(want, 1 - Math.exp(-dt * 5));
      moved = this.slide(this.vel.x * dt, this.vel.y * dt);
      if (!this.dragging && this.viewT.pitch !== 0 && this.input.f) this.viewT.pitch *= 1 - Math.min(1, dt * 1.5);
    } else if (this.vel.lengthSq() > 1e-4) {
      this.vel.multiplyScalar(Math.exp(-dt * 6));          // coming to rest, not stopping dead
      moved = this.slide(this.vel.x * dt, this.vel.y * dt);
    }
    // the floor under the feet (stepping stones, the garden's moss), followed softly
    const fy = this.foot() + EYE;
    this.eyeY += (fy - this.eyeY) * (1 - Math.exp(-dt * 8));
    this.pos.y = this.eyeY;
    this.moving = moved || !!this.path;
    return this.moving;
  }

  /** move by (dx, dz), sliding along walls rather than stopping at them */
  private slide(dx: number, dz: number) {
    const x = this.pos.x, z = this.pos.z;
    let L = this.stepTo(x + dx, z + dz, RADIUS);
    if (L >= 0) { this.pos.x += dx; this.pos.z += dz; this.lv = L; return true; }
    L = this.stepTo(x + dx, z, RADIUS);
    if (L >= 0) { this.pos.x += dx; this.vel.y *= 0.3; this.lv = L; return true; }
    L = this.stepTo(x, z + dz, RADIUS);
    if (L >= 0) { this.pos.z += dz; this.vel.x *= 0.3; this.lv = L; return true; }
    this.vel.multiplyScalar(0.2);
    return false;
  }

  /** where a ray from the eye meets a floor (of either level) before it meets a wall (null if nowhere within reach); the
   *  point carries its level. A floor is met only from above: looking up at the mezzanine's soffit picks nothing there */
  pick(ray: THREE.Ray, maxD = 70): (THREE.Vector3 & { lv: number }) | null {
    const p = new THREE.Vector3();
    const mk = (x: number, y: number, z: number, lv: number) => Object.assign(new THREE.Vector3(x, y, z), { lv });
    let last: (THREE.Vector3 & { lv: number }) | null = null;
    const above = [true, false];
    for (let d = 0.3; d < maxD; d += 0.08) {
      ray.at(d, p);
      for (let L = this.grid.levels - 1; L >= 0; L--) {
        const hh = this.grid.h(p.x, p.z, L);
        if (Number.isNaN(hh)) { above[L] = L === 0; continue; }
        const floor = this.grid.floorAt(p.x, p.z, L);
        if (above[L] && p.y <= floor + 0.02) {
          const c = this.grid.clearance(p.x, p.z, L);
          return c > 0 ? mk(p.x, floor, p.z, L) : last;
        }
        above[L] = p.y > floor + 0.02;
        if (this.grid.clearance(p.x, p.z, L) > RADIUS && p.y > floor && p.y < floor + 2.4) last = mk(p.x, floor, p.z, L);
      }
      const c = this.grid.clearance(p.x, p.z);
      if (c === 0 && p.y < 2.4 && this.grid.floor(p.x, p.z) === 0 && !this.overFloor(p.x, p.z)) return last;   // a wall
    }
    return null;
  }
  private overFloor(x: number, z: number) { const k = this.grid.idx(x, z); return k >= 0 && this.grid.data[k + 1] > 0; }

  /** where to stand to see a work: in front of it, far enough for the whole frame to fill most of the view */
  standFor(centre: THREE.Vector3, normal: THREE.Vector3, w: number, h: number, aspect: number) {
    const vf = THREE.MathUtils.degToRad(this.baseVfov);
    const hf = 2 * Math.atan(Math.tan(vf / 2) * Math.min(aspect, 1.9));
    const d0 = THREE.MathUtils.clamp(Math.max((h / 0.68) / (2 * Math.tan(vf / 2)), (w / 0.72) / (2 * Math.tan(hf / 2))), 1.25, 11);
    const n = new THREE.Vector3(normal.x, 0, normal.z).normalize();
    const side = new THREE.Vector3(-n.z, 0, n.x);
    for (const dd of [0, 0.3, -0.25, 0.6, 1.0, 1.5, 2.2]) {
      for (const lat of [0, 0.4, -0.4, 0.9, -0.9]) {
        const d = d0 + dd;
        if (d < 1.0) continue;
        const p = centre.clone().addScaledVector(n, d).addScaledVector(side, lat);
        // the level from which the work is seen: a floor below it by eye height or so (the mezzanine's works from the
        // mezzanine, the portrait above it from the mezzanine too)
        for (let L = this.grid.levels - 1; L >= 0; L--) {
          const hh = this.grid.h(p.x, p.z, L);
          if (Number.isNaN(hh) || centre.y - hh < -0.2 || centre.y - hh > 4.2) continue;
          if (this.grid.clearance(p.x, p.z, L) < RADIUS + 0.05) continue;
          const eye = this.grid.floorAt(p.x, p.z, L) + EYE;
          const look = centre.clone().sub(new THREE.Vector3(p.x, eye, p.z));
          const a = anglesOf(look);
          return { x: p.x, z: p.z, lv: L, face: { yaw: a.yaw, pitch: THREE.MathUtils.clamp(a.pitch, -0.35, 0.42) } };
        }
      }
    }
    return null;
  }
}
