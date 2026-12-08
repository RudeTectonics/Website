/**
 * Camera: glides between stations along a smooth curve, looks around by drag, walks with W A S D (or the touch stick)
 * within the precinct. Walking collides with walls and glass, follows floors and steps up to 0.45 m, and never enters
 * water; the outer bounds keep the visitor where the far-field panorama holds.
 * Every motion is eased; nothing snaps unless the visitor prefers reduced motion.
 */
import * as THREE from 'three';
import type { Station } from './world';

const ease = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);

export class Rig {
  pos = new THREE.Vector3();
  /** the station's own view direction (yaw, pitch); drag adds an offset that relaxes back after a while */
  baseYaw = 0; basePitch = 0;
  yaw = 0; pitch = 0;
  vfov = 40;
  private flight?: { curve: THREE.CatmullRomCurve3; t: number; dur: number; y0: number; p0: number; y1: number; p1: number;
    f0: number; f1: number; done?: () => void; look?: (u: number) => THREE.Vector3 };
  private keys = new Set<string>();
  private drag?: { x: number; y: number; yaw: number; pitch: number };
  bounds = new THREE.Box3(new THREE.Vector3(-1e9, -1e9, -1e9), new THREE.Vector3(1e9, 1e9, 1e9));
  enabled = false;
  /** solid meshes; set by the page once the scene is built */
  colliders: THREE.Object3D[] = [];
  /** hits to disregard (geometry that is drawn cut away, such as the old ground inside the gateway) */
  ignore?: (h: THREE.Intersection) => boolean;
  /** touch stick: x = strafe, y = forward, each -1..1 */
  stick = { x: 0, y: 0 };
  private ray = new THREE.Raycaster();
  static EYE = 1.65; static RADIUS = 0.4; static STEP = 0.45;
  reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;

  constructor(private cam: THREE.PerspectiveCamera, el: HTMLElement) {
    el.addEventListener('pointerdown', (e) => {
      if (!this.enabled) return;
      el.setPointerCapture(e.pointerId);
      this.drag = { x: e.clientX, y: e.clientY, yaw: this.yaw, pitch: this.pitch };
    });
    el.addEventListener('pointermove', (e) => {
      if (!this.drag) return;
      const k = (this.vfov * Math.PI) / 180 / el.clientHeight;
      this.yaw = this.drag.yaw + (e.clientX - this.drag.x) * k * 1.1;
      this.pitch = THREE.MathUtils.clamp(this.drag.pitch + (e.clientY - this.drag.y) * k * 1.1, -1.2, 1.2);
    });
    const end = () => { this.drag = undefined; };
    el.addEventListener('pointerup', end);
    el.addEventListener('pointercancel', end);
    window.addEventListener('keydown', (e) => {
      if ((e.target as HTMLElement)?.closest?.('input, textarea, #panel, #text')) return;
      this.keys.add(e.key.toLowerCase());
    });
    window.addEventListener('keyup', (e) => this.keys.delete(e.key.toLowerCase()));
    window.addEventListener('blur', () => this.keys.clear());
  }

  static yawPitch(from: THREE.Vector3, to: THREE.Vector3) {
    const d = to.clone().sub(from).normalize();
    return { yaw: Math.atan2(-d.x, -d.z), pitch: Math.asin(THREE.MathUtils.clamp(d.y, -1, 1)) };
  }

  /** Jump to a station without motion. */
  place(s: Station) {
    const p = new THREE.Vector3().fromArray(s.position), t = new THREE.Vector3().fromArray(s.target);
    const yp = Rig.yawPitch(p, t);
    this.pos.copy(p);
    this.baseYaw = this.yaw = yp.yaw; this.basePitch = this.pitch = yp.pitch;
    this.vfov = s.vfov_deg;
    this.flight = undefined;
  }

  /** Glide along `via` (optional intermediate points) to the station. */
  flyTo(s: Station, opts: { dur?: number; via?: THREE.Vector3[]; done?: () => void; look?: (u: number) => THREE.Vector3 } = {}) {
    if (this.reduced) { this.place(s); opts.done?.(); return; }
    const p1 = new THREE.Vector3().fromArray(s.position), t1 = new THREE.Vector3().fromArray(s.target);
    const yp = Rig.yawPitch(p1, t1);
    const dist = this.pos.distanceTo(p1);
    const pts = [this.pos.clone(), ...(opts.via ?? []), p1];
    if (pts.length === 2) {
      // lift a little in the middle of long moves, so the camera does not skim the paving
      const mid = this.pos.clone().lerp(p1, 0.5);
      mid.y += Math.min(6, dist * 0.06);
      pts.splice(1, 0, mid);
    }
    let y0 = this.yaw;
    let y1 = yp.yaw;
    while (y1 - y0 > Math.PI) y1 -= 2 * Math.PI;
    while (y1 - y0 < -Math.PI) y1 += 2 * Math.PI;
    this.flight = { curve: new THREE.CatmullRomCurve3(pts, false, 'centripetal'), t: 0,
      dur: opts.dur ?? THREE.MathUtils.clamp(2.2 + dist / 30, 2.6, 7.5), y0, p0: this.pitch, y1, p1: yp.pitch,
      f0: this.vfov, f1: s.vfov_deg, done: opts.done, look: opts.look };
    this.baseYaw = yp.yaw; this.basePitch = yp.pitch;
  }

  get flying() { return !!this.flight; }

  /** first hit along a ray against the colliders, or undefined */
  private hit(from: THREE.Vector3, dir: THREE.Vector3, far: number) {
    this.ray.set(from, dir);
    this.ray.far = far;
    const hits = this.ray.intersectObjects(this.colliders, false);
    return this.ignore ? hits.find((h) => !this.ignore!(h)) : hits[0];
  }

  /** the walkable floor under a point (eye position), or undefined for water or no floor */
  private floorAt(p: THREE.Vector3) {
    const h = this.hit(new THREE.Vector3(p.x, p.y - Rig.EYE + Rig.STEP + 0.05, p.z), new THREE.Vector3(0, -1, 0), 6);
    if (!h || h.object.userData.water) return undefined;
    return h.point.y;
  }

  /** Walk by `step` (horizontal): slide along walls and glass, keep the eye 1.65 m above the floor. */
  move(step: THREE.Vector3) {
    if (!this.colliders.length) { this.pos.add(step); this.bounds.clampPoint(this.pos, this.pos); return; }
    const feet = this.pos.y - Rig.EYE;
    for (let pass = 0; pass < 2 && step.lengthSq() > 1e-8; pass++) {
      const len = step.length(), dir = step.clone().divideScalar(len);
      let block: THREE.Intersection | undefined;
      for (const hgt of [Rig.STEP + 0.1, 1.0, Rig.EYE]) {
        const h = this.hit(new THREE.Vector3(this.pos.x, feet + hgt, this.pos.z), dir, len + Rig.RADIUS);
        if (h && (!block || h.distance < block.distance)) block = h;
      }
      if (!block) break;
      // slide: keep only the part of the step along the wall
      const n = block.face ? block.face.normal.clone().transformDirection(block.object.matrixWorld) : dir.clone().negate();
      n.y = 0;
      if (n.lengthSq() < 1e-6) { step.set(0, 0, 0); break; }
      n.normalize();
      if (n.dot(dir) > 0) n.negate();
      const allowed = Math.max(0, block.distance - Rig.RADIUS);
      const along = step.clone().addScaledVector(n, -step.dot(n));
      step.copy(dir.multiplyScalar(allowed)).add(along.multiplyScalar(1 - allowed / len));
    }
    const next = this.pos.clone().add(step);
    this.bounds.clampPoint(next, next);
    const fl = this.floorAt(next);
    if (fl === undefined || fl - feet > Rig.STEP) return;          // water, no floor, or too high a step
    next.y = THREE.MathUtils.lerp(this.pos.y, fl + Rig.EYE, 0.35); // ease over steps and kerbs
    this.pos.copy(next);
  }

  update(dt: number) {
    const f = this.flight;
    if (f) {
      f.t = Math.min(1, f.t + dt / f.dur);
      const u = ease(f.t);
      this.pos.copy(f.curve.getPoint(u));
      if (f.look) {
        const yp = Rig.yawPitch(this.pos, f.look(u));
        this.yaw = yp.yaw; this.pitch = yp.pitch;
      } else {
        this.yaw = THREE.MathUtils.lerp(f.y0, f.y1, u);
        this.pitch = THREE.MathUtils.lerp(f.p0, f.p1, u);
      }
      this.vfov = THREE.MathUtils.lerp(f.f0, f.f1, u);
      if (f.t >= 1) { this.flight = undefined; f.done?.(); }
    } else if (this.enabled) {
      // walk
      const fwd = new THREE.Vector3(-Math.sin(this.yaw), 0, -Math.cos(this.yaw));
      const right = new THREE.Vector3(-fwd.z, 0, fwd.x);
      const v = new THREE.Vector3();
      if (this.keys.has('w') || this.keys.has('arrowup')) v.add(fwd);
      if (this.keys.has('s') || this.keys.has('arrowdown')) v.sub(fwd);
      if (this.keys.has('d')) v.add(right);
      if (this.keys.has('a')) v.sub(right);
      v.addScaledVector(fwd, this.stick.y).addScaledVector(right, this.stick.x);
      if (v.lengthSq() > 1e-4) {
        const speed = this.keys.has('shift') ? 9 : 3.6;
        const step = v.clampLength(0, 1).multiplyScalar(speed * dt);
        this.move(step);
      }
    }
    this.cam.position.copy(this.pos);
    this.cam.rotation.set(this.pitch, this.yaw, 0, 'YXZ');
    // the stations are composed at 16:9; on narrower screens keep their horizontal field (up to 85 degrees vertical)
    const tanH = Math.tan(THREE.MathUtils.degToRad(this.vfov) / 2) * (16 / 9);
    const fov = this.cam.aspect < 16 / 9
      ? Math.min(85, THREE.MathUtils.radToDeg(2 * Math.atan(tanH / this.cam.aspect)) * 0.82 + this.vfov * 0.18) : this.vfov;
    if (Math.abs(this.cam.fov - fov) > 1e-3) { this.cam.fov = fov; this.cam.updateProjectionMatrix(); }
  }
}
