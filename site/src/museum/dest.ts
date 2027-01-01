/**
 * Destinations (3 January 2027, the owner: "instead of scrolling through the space have destination circles on the floor
 * in each room ... at half way points, 1/4 and 3/4 points of the room, in front of the black plaque and all the quotes
 * outside each door ... white clear circles on the ground you can click on, almost like the realtor websites ... evenly
 * distributed where you can navigate smoothly, even upstairs or the art room, and around the installation").
 *
 * Each destination is a soft white ring lying on the floor. Selecting one walks the visitor there (up the stair if it is
 * on the upper level); once there, a drag anywhere looks all round, and the works can be chosen as before. A click on
 * the floor goes to the destination nearest the point clicked. The rings fade with distance and hide the one the
 * visitor stands on; the one under the pointer brightens.
 *
 * Points are given in Blender coordinates (x east, y north) with their level (0 ground, 1 the mezzanine, bridge and
 * balcony); each is checked against the walk grid and moved to the nearest free spot (or dropped) when the museum loads.
 */
import * as THREE from 'three';
import { sceneFS, HDRU } from './post';
import type { Grid } from './world';

type Pt = [number, number, number?];        // x, y, level
const thirds = (a: number, b: number) => [a + (b - a) * 0.25, a + (b - a) * 0.5, a + (b - a) * 0.75];

/** the destinations, room by room */
function points(): Pt[] {
  const P: Pt[] = [];
  // the atrium (x +-14, y +-17): a three by three field at its quarters, and a place before the plaque and each
  // inscription (the plaque on the east wall; the inscriptions right of the north, west and east portals)
  for (const x of [-7, 0, 7]) for (const y of thirds(-17, 17)) P.push([x, y]);
  P.push([8.9, 11.2], [5, 13.6], [-10.6, 8], [10.6, -2], [0, -13.5]);
  // the Architecture hall (x +-8, y 18..82): down the axis between the tables, and along both side aisles at its quarters
  for (const y of [22, 37.6, 50.3, 63.2, 71.2, 78.6]) P.push([0, y]);
  for (const y of thirds(18, 82)) { P.push([-4.2, y]); P.push([4.2, y]); }
  // the Art gallery (x -15.5..-58, y -4..6.6): its quarters, the entrance and the west end under the mezzanine
  for (const x of thirds(-15.5, -50)) { P.push([x, 0.2]); P.push([x, 4.4]); }
  P.push([-18.5, 2.0], [-53.5, 1.0], [-56.5, 3.5]);
  // upstairs: the mezzanine, the bridge, the balcony in the chamber
  P.push([-52.0, 0.5, 1], [-55.5, 3.0, 1], [-62.5, 2.5, 1], [-70.3, 2.5, 1]);
  // the antechamber with its four drawings, then round the installation on the chamber's floor
  P.push([-62.0, 2.5]);
  for (let k = 0; k < 7; k++) { const a = (k / 7) * Math.PI * 2 + 0.45; P.push([-75 + Math.cos(a) * 5.4, 2.5 + Math.sin(a) * 5.4]); }
  // the garden: the terrace along the glass at its quarters, the walkway, the platform, the path by the east wall
  for (const x of thirds(-17, -56)) P.push([x, 7.5]);
  P.push([-30.75, 12.5], [-30.75, 18.5], [-30.4, 25.9], [-17.0, 15.5], [-17.0, 26.5]);
  // Concepts & Houses (x 14.5..53, y -11..17)
  for (const x of thirds(14.5, 53)) { P.push([x, -3.5]); P.push([x, 8.5]); }
  return P;
}

export interface Dest { x: number; z: number; y: number; lv: number }

export class Destinations {
  group = new THREE.Group();
  dests: Dest[] = [];
  private mesh: THREE.InstancedMesh;
  private aA: THREE.InstancedBufferAttribute;
  private aH: THREE.InstancedBufferAttribute;
  private hover = -1;
  private R = 0.46;                             // the ring's radius, m

  constructor(grid: Grid, b2t: (p: [number, number, number]) => THREE.Vector3, small: boolean) {
    for (const [bx, by, lv0] of points()) {
      const lv = lv0 ?? 0;
      const t = b2t([bx, by, 0]);
      const f = grid.nearestFree(t.x, t.z, 0.42, 1.6, lv);
      if (!f) continue;
      const y = grid.floorAt(f.x, f.z, lv);
      if (lv === 1 && y < 2) continue;          // not on the upper level after all
      if (this.dests.some((d) => d.lv === lv && Math.hypot(d.x - f.x, d.z - f.z) < 1.6)) continue;
      this.dests.push({ x: f.x, z: f.z, y, lv });
    }
    const geo = new THREE.PlaneGeometry(1, 1);
    geo.rotateX(-Math.PI / 2);
    const n = this.dests.length;
    this.aA = new THREE.InstancedBufferAttribute(new Float32Array(n), 1);
    this.aH = new THREE.InstancedBufferAttribute(new Float32Array(n), 1);
    geo.setAttribute('aA', this.aA);
    geo.setAttribute('aH', this.aH);
    const mat = new THREE.ShaderMaterial({
      vertexShader: /* glsl */`attribute float aA; attribute float aH; varying vec2 vP; varying float vA; varying float vH;
void main(){ vP = position.xz * 2.0; vA = aA; vH = aH; float s = 1.0 + 0.14 * aH;
  gl_Position = projectionMatrix * viewMatrix * instanceMatrix * vec4(position * s, 1.0); }`,
      fragmentShader: sceneFS(/* glsl */`varying vec2 vP; varying float vA; varying float vH;
void main(){
  float r = length(vP), w = fwidth(r);
  float ring = smoothstep(0.88 - w, 0.88, r) * (1.0 - smoothstep(0.925, 0.925 + w, r));
  float halo = exp(-pow((r - 0.9) / 0.08, 2.0)) * 0.18;
  // (3 January 2027, the owner's interior inspiration) within the ring, a faint pool of light, as a lamp above would leave
  float fill = (1.0 - smoothstep(0.86 - w, 0.88, r)) * (mix(0.03, 0.18, vH) + 0.08 * exp(-r * r * 3.0));
  float a = (ring * mix(0.72, 1.0, vH) + halo + fill) * vA;
  if (a < 0.004) discard;
  gl_FragColor = vec4(vec3(0.97), a); }`),
      uniforms: { ...HDRU }, transparent: true, depthWrite: false,
      polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2,
    });
    this.mesh = new THREE.InstancedMesh(geo, mat, n);
    const m = new THREE.Matrix4();
    this.dests.forEach((d, i) => { m.makeScale(this.R * 2, 1, this.R * 2).setPosition(d.x, d.y + 0.012, d.z); this.mesh.setMatrixAt(i, m); });
    this.mesh.instanceMatrix.needsUpdate = true;
    this.mesh.frustumCulled = false;
    this.mesh.renderOrder = 4;
    this.group.add(this.mesh);
    void small;
  }

  /** the rings fade in within reach and out with distance; the one the visitor stands on goes */
  update(cam: THREE.Vector3, at: THREE.Vector3, lv: number, dt: number) {
    const a = this.aA.array as Float32Array, h = this.aH.array as Float32Array;
    const k = 1 - Math.exp(-dt * 8);
    this.dests.forEach((d, i) => {
      const dist = Math.hypot(d.x - cam.x, d.z - cam.z);
      const here = Math.hypot(d.x - at.x, d.z - at.z) < 0.9 && d.lv === lv;
      const otherLevel = d.lv !== lv ? 0.55 : 1;
      const want = here ? 0 : otherLevel * (1 - THREE.MathUtils.smoothstep(dist, 16, 30)) * (0.35 + 0.65 * THREE.MathUtils.smoothstep(dist, 1.2, 3.4));
      a[i] += (want - a[i]) * k;
      h[i] += ((i === this.hover ? 1 : 0) - h[i]) * (1 - Math.exp(-dt * 14));
    });
    this.aA.needsUpdate = true; this.aH.needsUpdate = true;
  }

  /** the ring under a ray (nearest first, only one the visitor can see) */
  pick(ray: THREE.Ray, maxD = 34): number {
    let best = -1, bd = maxD;
    const p = new THREE.Vector3();
    const a = this.aA.array as Float32Array;
    this.dests.forEach((d, i) => {
      if (a[i] < 0.08 || Math.abs(ray.direction.y) < 1e-4) return;
      const t = (d.y - ray.origin.y) / ray.direction.y;
      if (t <= 0 || t > bd) return;
      p.copy(ray.direction).multiplyScalar(t).add(ray.origin);
      if (Math.hypot(p.x - d.x, p.z - d.z) < this.R * 1.25) { best = i; bd = t; }
    });
    return best;
  }
  setHover(i: number) { this.hover = i; }
  /** the destination nearest a point on the floor (on its level), within reach */
  nearest(x: number, z: number, lv: number, maxD = 12): number {
    let best = -1, bd = maxD;
    this.dests.forEach((d, i) => { if (d.lv !== lv) return; const dd = Math.hypot(d.x - x, d.z - z); if (dd < bd) { bd = dd; best = i; } });
    return best;
  }
  set visible(v: boolean) { this.group.visible = v; }
}
