import { Euler, PerspectiveCamera, Quaternion, Vector3 } from 'three';
import { Route } from './Route';
import { ROUTES, type RouteId } from '../city/masterplan';
import { MOVEMENT } from '../config/experience';
import { angleDelta, clamp, damp, easeInOutCubic, SmoothDamp } from '../core/math';

/**
 * The cinematic rig (DESIGN_BIBLE §6): a refined Street View, not a game.
 * Travel is a critically damped spring along routes; looking is free with inertia;
 * transitions are eased flights. Nothing snaps, nothing spins.
 */
export type RigMode = 'scripted' | 'route' | 'travel' | 'transit' | 'focus';

interface Pose {
  pos: Vector3;
  quat: Quaternion;
}

export class CameraRig {
  readonly camera: PerspectiveCamera;
  readonly routes: Record<RouteId, Route>;
  mode: RigMode = 'scripted';
  routeId: RouteId = 'boulevard';
  readonly s = new SmoothDamp(0);
  targetS = 0;
  reducedMotion = false;

  // free look (user) — radians, with inertia
  private yaw = 0;
  private pitch = 0;
  private yawVel = 0;
  private pitchVel = 0;
  private walk = 0;
  private run = false;
  private bobDist = 0;
  private time = 0;

  private travel: { from: number; to: number; t: number; dur: number; done?: () => void } | null = null;
  private transit: { from: Pose; to: Pose; t: number; dur: number; c1: Vector3; c2: Vector3; then: () => void } | null = null;
  private focusPose: { pos: Vector3; baseYaw: number; basePitch: number } | null = null;
  private e = new Euler(0, 0, 0, 'YXZ');
  private tmp = new Vector3();

  constructor(aspect: number) {
    this.camera = new PerspectiveCamera(this.fovFor(aspect), aspect, 0.2, 14000);
    this.camera.rotation.order = 'YXZ';
    this.routes = {
      boulevard: new Route(ROUTES.boulevard),
      residential: new Route(ROUTES.residential),
    };
  }

  fovFor(aspect: number): number {
    // portrait screens get a wider vertical field so buildings still read
    return aspect < 0.8 ? 68 : aspect < 1.2 ? 60 : 50;
  }

  resize(aspect: number): void {
    this.camera.aspect = aspect;
    this.camera.fov = this.fovFor(aspect);
    this.camera.updateProjectionMatrix();
  }

  get route(): Route {
    return this.routes[this.routeId];
  }

  get progress(): number {
    return this.s.value / this.route.length;
  }

  get speed(): number {
    return Math.abs(this.s.velocity);
  }

  // ------------------------------------------------------------ inputs
  /** wheel / swipe: metres along the current route */
  nudge(metres: number): void {
    if (this.mode === 'focus') return;
    if (this.mode === 'travel') {
      this.travel = null;
      this.mode = 'route';
      this.targetS = this.s.value;
    }
    if (this.mode !== 'route') return;
    this.targetS = clamp(this.targetS + metres, 0, this.route.length);
  }

  setWalk(axis: number, run: boolean): void {
    this.walk = axis;
    this.run = run;
  }

  look(dx: number, dy: number): void {
    const k = MOVEMENT.lookSensitivity;
    // release inertia, capped so coarse pointer events on slow devices cannot fling the view
    this.yawVel = clamp(-dx * k * 60, -2.2, 2.2);
    this.pitchVel = clamp(-dy * k * 60, -1.4, 1.4);
    this.yaw -= dx * k;
    this.pitch = clamp(this.pitch - dy * k, -MOVEMENT.maxPitch, MOVEMENT.maxPitch);
  }

  lookKeys(yawAxis: number, pitchAxis: number, dt: number): void {
    this.yaw += yawAxis * 1.1 * dt;
    this.pitch = clamp(this.pitch + pitchAxis * 0.8 * dt, -MOVEMENT.maxPitch, MOVEMENT.maxPitch);
  }

  releaseLook(): void {
    /* inertia continues from the last velocity */
  }

  // ------------------------------------------------------------ modes
  /** Place on a route immediately (after the opening, or a cut). */
  placeOnRoute(route: RouteId, s: number): void {
    this.routeId = route;
    this.s.reset(s);
    this.targetS = s;
    this.mode = 'route';
    this.travel = null;
    this.transit = null;
    this.focusPose = null;
    this.yaw = 0;
    this.pitch = 0;
  }

  /** Adopt the current camera orientation as free-look offsets (handoff from a scripted shot). */
  adoptCurrentView(): void {
    const g = this.route.gazeAt(this.s.value);
    this.e.setFromQuaternion(this.camera.quaternion, 'YXZ');
    this.yaw = angleDelta(this.route.yawAt(this.s.value) + g.yaw, this.e.y);
    this.pitch = this.e.x - g.pitch;
  }

  /** Glide along the route to s (index jumps, chapter scrubbing). */
  travelTo(route: RouteId, s: number, done?: () => void): void {
    if (route !== this.routeId || this.mode === 'focus' || this.mode === 'transit') {
      const r = this.routes[route];
      const pos = r.pointAt(s);
      const q = this.quatFor(r.yawAt(s) + r.gazeAt(s).yaw, r.gazeAt(s).pitch);
      this.flyTo({ pos, quat: q }, () => {
        this.placeOnRoute(route, s);
        done?.();
      });
      return;
    }
    const dist = Math.abs(s - this.s.value);
    this.mode = 'travel';
    this.travel = { from: this.s.value, to: s, t: 0, dur: clamp(Math.sqrt(dist) * 0.34, 1.6, 9), done };
  }

  /** Approach a project: an eased flight to a viewpoint, then free looking around it. */
  focus(pos: Vector3, target: Vector3, done?: () => void, instant = false): void {
    const dir = this.tmp.copy(target).sub(pos);
    const baseYaw = Math.atan2(-dir.x, -dir.z);
    const basePitch = Math.atan2(dir.y, Math.hypot(dir.x, dir.z));
    if (instant) {
      this.camera.position.copy(pos);
      this.camera.quaternion.copy(this.quatFor(baseYaw, basePitch));
    }
    this.flyTo({ pos: pos.clone(), quat: this.quatFor(baseYaw, basePitch) }, () => {
      this.mode = 'focus';
      this.focusPose = { pos: pos.clone(), baseYaw, basePitch };
      this.yaw = 0;
      this.pitch = 0;
      done?.();
    });
  }

  /** Return from a focus or a side street to the route position we left. */
  returnTo(route: RouteId, s: number, done?: () => void): void {
    const r = this.routes[route];
    this.flyTo({ pos: r.pointAt(s), quat: this.quatFor(r.yawAt(s) + r.gazeAt(s).yaw, r.gazeAt(s).pitch) }, () => {
      this.placeOnRoute(route, s);
      done?.();
    });
  }

  private flyTo(to: Pose, then: () => void): void {
    const from: Pose = { pos: this.camera.position.clone(), quat: this.camera.quaternion.clone() };
    const d = from.pos.distanceTo(to.pos);
    const fwdA = new Vector3(0, 0, -1).applyQuaternion(from.quat).setY(0).normalize();
    const fwdB = new Vector3(0, 0, -1).applyQuaternion(to.quat).setY(0).normalize();
    const c1 = from.pos.clone().addScaledVector(fwdA, d * 0.3);
    const c2 = to.pos.clone().addScaledVector(fwdB, -d * 0.3);
    // a gentle rise for long flights reveals the plan of the city
    const lift = clamp(d * 0.08, 0, 40);
    c1.y += lift;
    c2.y += lift;
    this.mode = 'transit';
    this.transit = { from, to, t: 0, dur: this.reducedMotion ? 0.001 : clamp(1.6 + d / 55, 2.2, 7), c1, c2, then };
  }

  private quatFor(yaw: number, pitch: number): Quaternion {
    return new Quaternion().setFromEuler(new Euler(pitch, yaw, 0, 'YXZ'));
  }

  // ------------------------------------------------------------ frame
  update(dt: number): void {
    this.time += dt;
    // look inertia
    if (Math.abs(this.yawVel) > 1e-4 || Math.abs(this.pitchVel) > 1e-4) {
      this.yawVel = damp(this.yawVel, 0, 6, dt);
      this.pitchVel = damp(this.pitchVel, 0, 6, dt);
      this.yaw += this.yawVel * dt * 0.25;
      this.pitch = clamp(this.pitch + this.pitchVel * dt * 0.25, -MOVEMENT.maxPitch, MOVEMENT.maxPitch);
    }

    switch (this.mode) {
      case 'scripted':
        return;
      case 'transit':
        this.updateTransit(dt);
        return;
      case 'focus':
        this.updateFocus();
        return;
      case 'travel':
        this.updateTravel(dt);
        break;
      case 'route':
        if (this.walk !== 0) this.targetS = clamp(this.targetS + this.walk * MOVEMENT.walkSpeed * (this.run ? MOVEMENT.runMultiplier : 1) * dt, 0, this.route.length);
        this.s.update(this.targetS, MOVEMENT.smoothTime, dt, MOVEMENT.maxSpeed);
        break;
    }
    this.poseOnRoute(dt);
  }

  private updateTravel(dt: number): void {
    const tr = this.travel!;
    tr.t = Math.min(1, tr.t + dt / tr.dur);
    const v = tr.from + (tr.to - tr.from) * easeInOutCubic(tr.t);
    this.s.velocity = (v - this.s.value) / Math.max(dt, 1e-4);
    this.s.value = v;
    this.targetS = v;
    if (tr.t >= 1) {
      this.travel = null;
      this.mode = 'route';
      this.s.velocity = 0;
      tr.done?.();
    }
  }

  private poseOnRoute(dt: number): void {
    const r = this.route;
    const s = this.s.value;
    const v = this.s.velocity;
    // recentre the gaze gently while walking, never while standing
    const rate = Math.abs(v) * 0.05;
    if (rate > 0.02 && Math.abs(this.yawVel) < 0.05) {
      this.yaw = damp(this.yaw, 0, rate, dt);
      this.pitch = damp(this.pitch, 0, rate * 0.8, dt);
    }
    r.pointAt(s, this.camera.position);
    this.bobDist += Math.abs(v) * dt;
    if (!this.reducedMotion) {
      const walking = clamp(Math.abs(v) / 3, 0, 1);
      this.camera.position.y += Math.sin(this.bobDist * Math.PI * 1.25) * 0.012 * walking;
    }
    const g = r.gazeAt(s);
    // walking backwards still faces forward: the boulevard is read toward the museum
    const breath = this.reducedMotion ? 0 : Math.sin(this.time * 0.31) * 0.004;
    this.e.set(g.pitch + this.pitch + breath * 0.6, r.yawAt(s) + g.yaw + this.yaw + breath, 0, 'YXZ');
    this.camera.quaternion.setFromEuler(this.e);
  }

  private updateFocus(): void {
    const f = this.focusPose!;
    this.camera.position.copy(f.pos);
    const breath = this.reducedMotion ? 0 : Math.sin(this.time * 0.31) * 0.004;
    this.e.set(clamp(f.basePitch + this.pitch, -1.3, 1.3), f.baseYaw + this.yaw + breath, 0, 'YXZ');
    this.camera.quaternion.setFromEuler(this.e);
  }

  private updateTransit(dt: number): void {
    const tr = this.transit!;
    tr.t = Math.min(1, tr.t + dt / tr.dur);
    const u = easeInOutCubic(tr.t);
    const a = tr.from.pos;
    const b = tr.to.pos;
    const iu = 1 - u;
    this.camera.position.set(0, 0, 0)
      .addScaledVector(a, iu * iu * iu)
      .addScaledVector(tr.c1, 3 * iu * iu * u)
      .addScaledVector(tr.c2, 3 * iu * u * u)
      .addScaledVector(b, u * u * u);
    this.camera.quaternion.slerpQuaternions(tr.from.quat, tr.to.quat, easeInOutCubic(Math.min(1, tr.t * 1.1)));
    if (tr.t >= 1) {
      this.transit = null;
      tr.then();
    }
  }

  /** World position currently "in focus" — drives the shadow frustum. */
  focusPoint(out: Vector3): Vector3 {
    const fwd = this.tmp.set(0, 0, -1).applyQuaternion(this.camera.quaternion).setY(0).normalize();
    return out.copy(this.camera.position).addScaledVector(fwd, 55).setY(0);
  }
}
