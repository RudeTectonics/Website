/**
 * Camera: glides between stations along a smooth curve, looks around by drag, walks with W A S D within the precinct.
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
      if (v.lengthSq() > 0) {
        const speed = this.keys.has('shift') ? 9 : 3.6;
        this.pos.addScaledVector(v.normalize(), speed * dt);
        this.bounds.clampPoint(this.pos, this.pos);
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
