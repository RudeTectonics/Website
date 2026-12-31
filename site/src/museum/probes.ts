/**
 * Reflections (2 January 2027): one reflection probe, for the room the visitor stands in.
 *
 * A cube of 256 px a face is rendered from the middle of the room at eye height, into half floats (the room's linear
 * light, as the HDR image sees it), with a chain of mipmaps for blur. Surfaces inside the room's box read it with box
 * projection, so a reflection sits where the walls, windows and openings really are:
 *   - the floors take an extremely subtle, very soft reflection (matte-satin concrete: a few per cent, more toward
 *     grazing, never a mirror);
 *   - the polished black granite of the biography plaque, a crisper one;
 *   - the glazing, the room behind the visitor (at night the lit gallery in its windows).
 *
 * The cube is rendered one face per frame. Entering another room, the reflections fade out (a quarter second), the
 * new room is captured over six frames, and they fade back in. In the high profile the faces are then refreshed in
 * turn, so the light (The Light / The Dark), the exposure and the installation's movement stay current; in the medium
 * profile the room is recaptured only when the light changes. The room boxes come from the walking grid (each room's
 * extent) and a ray to the ceiling.
 */
import * as THREE from 'three';
import { PROBE_U, HDRU } from './post';
import type { World } from './world';
import { U as WU } from './world';

interface Box { min: THREE.Vector3; max: THREE.Vector3; pos: THREE.Vector3 }

export class Probes {
  readonly rt: THREE.WebGLCubeRenderTarget;
  private cam: THREE.CubeCamera;
  private boxes = new Map<string, Box>();
  private room = '';            // the room whose light is in the cube
  private want = '';            // the room the visitor is in
  private face = 0;             // the next face of a capture
  private k = 0;
  private captured = false;
  private capMix = -1;          // the light the cube was last captured in (medium profile)
  private tick = 0;
  constructor(private renderer: THREE.WebGLRenderer, private world: World, private refresh: boolean, size = 256) {
    this.rt = new THREE.WebGLCubeRenderTarget(size, { type: THREE.HalfFloatType, generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter, magFilter: THREE.LinearFilter, depthBuffer: true });
    this.cam = new THREE.CubeCamera(0.1, 320, this.rt);
    this.cam.coordinateSystem = renderer.coordinateSystem;
    this.cam.updateCoordinateSystem();
    this.measure();
  }

  /** each room's box: its extent in the walking grid, from its floor to its ceiling; the probe at its walkable middle */
  private measure() {
    const g = this.world.grid, d = g.d, data = g.data;
    const acc = new Map<number, { x0: number; x1: number; z0: number; z1: number; sx: number; sz: number; n: number }>();
    for (let j = 0; j < d.h; j += 2) for (let i = 0; i < d.w; i += 2) {
      const k = ((d.h - 1 - j) * d.w + i) * 4, room = data[k + 2];
      if (!room) continue;
      const x = d.x0 + (i + 0.5) * d.cell, z = -(d.y0 + (j + 0.5) * d.cell);
      let a = acc.get(room);
      if (!a) acc.set(room, a = { x0: x, x1: x, z0: z, z1: z, sx: 0, sz: 0, n: 0 });
      a.x0 = Math.min(a.x0, x); a.x1 = Math.max(a.x1, x); a.z0 = Math.min(a.z0, z); a.z1 = Math.max(a.z1, z);
      if (data[k] * 0.02 >= 0.6) { a.sx += x; a.sz += z; a.n++; }
    }
    const ray = new THREE.Ray();
    for (const [id, a] of acc) {
      const name = this.world.rooms.get(id);
      if (!name || !a.n) continue;
      let px = a.sx / a.n, pz = a.sz / a.n;
      // the middle of an L-shaped room can fall outside it: then the nearest roomy cell of the room itself
      if (g.room(px, pz) !== id || g.clearance(px, pz) < 0.6) {
        let best = Infinity;
        for (let j = 0; j < d.h; j += 3) for (let i = 0; i < d.w; i += 3) {
          const k = ((d.h - 1 - j) * d.w + i) * 4;
          if (data[k + 2] !== id || data[k] * 0.02 < 0.6) continue;
          const x = d.x0 + (i + 0.5) * d.cell, z = -(d.y0 + (j + 0.5) * d.cell), dd = (x - px) ** 2 + (z - pz) ** 2;
          if (dd < best) { best = dd; px = x; pz = z; }
        }
      }
      const fl = g.floorAt(px, pz, 0);
      ray.origin.set(px, fl + 1.6, pz); ray.direction.set(0, 1, 0);
      const up = this.world.raycastSolid(ray, 40);
      const top = up ? fl + 1.6 + up.distance : fl + 24;
      this.boxes.set(name, { min: new THREE.Vector3(a.x0 - 0.1, fl - 0.05, a.z0 - 0.1), max: new THREE.Vector3(a.x1 + 0.1, top, a.z1 + 0.1), pos: new THREE.Vector3(px, fl + 1.6, pz) });
    }
  }
  get rooms() { return [...this.boxes.keys()]; }

  private capturing = false;
  private rf = 0;               // the next face to refresh
  /** once a frame, before the world is drawn: fade, capture a face, or refresh one */
  update(dt: number, room: string, lightMix: number, exposure: number, scenes: THREE.Scene[]) {
    this.want = room;
    if (this.room !== this.want) {
      this.k = Math.max(0, this.k - dt * 4);
      if (this.k <= 0) {
        this.room = this.want;
        const b = this.boxes.get(this.room);
        this.captured = this.capturing = false;
        if (b) {
          PROBE_U.uProbePos.value.copy(b.pos); PROBE_U.uBoxMin.value.copy(b.min); PROBE_U.uBoxMax.value.copy(b.max);
          this.cam.position.copy(b.pos); this.cam.updateMatrixWorld(true);
          this.face = 0; this.capturing = true;
        }
      }
    }
    if (this.capturing) {
      this.render(this.face++, exposure, scenes);
      if (this.face >= 6) { this.capturing = false; this.captured = true; this.capMix = lightMix; }
    } else if (this.captured && this.room === this.want) {
      this.k = Math.min(1, this.k + dt * 2);
      if (this.refresh) { if (++this.tick % 2 === 0) { this.render(this.rf, exposure, scenes); this.rf = (this.rf + 1) % 6; } }
      else if (Math.abs(lightMix - this.capMix) > 0.04) { this.face = 0; this.capturing = true; }
    }
    PROBE_U.uProbeK.value = this.k * this.k * (3 - 2 * this.k);
    PROBE_U.uProbeRel.value = exposure / PROBE_U.uProbeExp.value;
  }

  private render(face: number, exposure: number, scenes: THREE.Scene[]) {
    const r = this.renderer;
    // the cube cannot be read while it is drawn into, nor should the floors reflect the last capture into the next
    const k = PROBE_U.uProbeK.value, hdr = HDRU.uHDR.value, cam = WU.uCam.value.clone(), refl = WU.uHasRefl.value;
    PROBE_U.uProbe.value = null; PROBE_U.uProbeK.value = 0; HDRU.uHDR.value = 1; WU.uCam.value.copy(this.cam.position); WU.uHasRefl.value = 0;
    r.setRenderTarget(this.rt, face);
    r.setClearColor(0x000000, 1);
    r.clear();
    const c = this.cam.children[face] as THREE.Camera;
    for (const s of scenes) r.render(s, c);
    PROBE_U.uProbe.value = this.rt.texture;
    PROBE_U.uProbeK.value = k; HDRU.uHDR.value = hdr; WU.uCam.value.copy(cam); WU.uHasRefl.value = refl;
    PROBE_U.uProbeExp.value = exposure;
  }
  dispose() { this.rt.dispose(); }
}
