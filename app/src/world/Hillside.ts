import {
  AdditiveBlending,
  BufferAttribute,
  BufferGeometry,
  Color,
  Group,
  LOD,
  Mesh,
  Points,
  ShaderMaterial,
  Vector3,
  type Material,
} from 'three';
import type { QualityProfile } from '../config/quality';
import { HOUSE_SLOTS } from '../city/masterplan';
import { mulberry32 } from '../core/math';
import { instantiate, loadGLTF } from './assets';
import type { RoleMaterials } from './materials';
import { heightAt, naturalHeight, roadNear, roadSamples, setHouseGrounds, type HouseGround } from './heightfield';

/**
 * DISTRICT C — THE HILLSIDE (Phase 1.2).
 *
 * Hillside Drive climbs the eastern hills from the boulevard. The houses (tools/blender/residences.py) stand
 * just below the road on its downhill side, each entered at road level from above and opening west to the
 * city; the terrain takes the slope and terraces each was designed for. Higher up, more houses (their
 * distant versions) and a field of window lights make the hills inhabited at dusk.
 */

interface HouseSpec {
  id: string;
  name: string;
  roadLevel_m: number;
  uphillExtent_m: number;
  downhillExtent_m: number;
  bounds: { min: number[]; max: number[] };
  terrainCuts?: Array<{ x0: number; x1: number; z0: number; z1: number; y: number }>;
  files: { near: string; far: string };
}

export interface HousePlacement {
  slot: string;
  asset: string;
  name: string;
  pos: Vector3;
  rotY: number;
  /** a view from the road down over the roof toward the city, and one beside the house */
  entry: Vector3;
}

const BASE = './models/residential/';

export class Hillside {
  readonly group = new Group();
  readonly houses: HousePlacement[] = [];
  private specs = new Map<string, HouseSpec>();
  private lods: LOD[] = [];
  private lightsMat: ShaderMaterial | null = null;

  constructor(private roles: RoleMaterials, private q: QualityProfile) {
    this.group.name = 'hillside';
  }

  /**
   * Site the houses and give their ground to the terrain. Must run before the terrain is built.
   */
  async plan(): Promise<void> {
    try {
      const list = (await (await fetch(`${BASE}manifest.json`)).json()) as HouseSpec[];
      for (const h of list) this.specs.set(h.id, h);
    } catch {
      console.warn('[PARALLAX] residential manifest unavailable');
      return;
    }
    const road = roadSamples();
    const cum = [0];
    for (let i = 1; i < road.length; i++) cum.push(cum[i - 1] + Math.hypot(road[i].x - road[i - 1].x, road[i].z - road[i - 1].z));
    const at = (s: number) => {
      let i = cum.findIndex((c) => c >= s);
      if (i < 1) i = 1;
      return i;
    };
    const grounds: HouseGround[] = [];
    for (const slot of HOUSE_SLOTS) {
      const spec = this.specs.get(slot.asset) ?? [...this.specs.values()][this.houses.length % Math.max(1, this.specs.size)];
      if (!spec) continue;
      // try the slot, then nearby positions, until the footprint clears every part of the road
      for (const ds of [0, 30, -30, 60, -60, 90]) {
        const i = at(slot.s + ds);
        const a = road[i - 1];
        const c = road[Math.min(road.length - 1, i + 1)];
        const tx = c.x - a.x;
        const tz = c.z - a.z;
        const tl = Math.hypot(tx, tz) || 1;
        let nx = -tz / tl;
        let nz = tx / tl;
        const p = road[i];
        if (naturalHeight(p.x + nx * 30, p.z + nz * 30) > naturalHeight(p.x - nx * 30, p.z - nz * 30)) {
          nx = -nx;
          nz = -nz;
        }
        const back = spec.uphillExtent_m + 4.5;
        const pos = new Vector3(p.x + nx * back, p.y - spec.roadLevel_m, p.z + nz * back);
        const rotY = Math.atan2(nx, nz);
        if (!this.clearOfRoad(pos, rotY, spec, i)) continue;
        grounds.push({
          id: slot.id,
          x: pos.x,
          z: pos.z,
          y: pos.y,
          rotY,
          bounds: { minX: spec.bounds.min[0], maxX: spec.bounds.max[0], minZ: spec.bounds.min[2], maxZ: spec.bounds.max[2] },
          cuts: spec.terrainCuts ?? [],
        });
        this.houses.push({ slot: slot.id, asset: spec.id, name: spec.name, pos, rotY, entry: new Vector3(p.x, p.y, p.z) });
        break;
      }
    }
    setHouseGrounds(grounds);
  }

  /** true if no road sample (other than the access stretch) falls inside the house's footprint + 6 m */
  private clearOfRoad(pos: Vector3, rotY: number, spec: HouseSpec, access: number): boolean {
    const cs = Math.cos(rotY);
    const sn = Math.sin(rotY);
    const road = roadSamples();
    for (let k = 0; k < road.length; k++) {
      if (Math.abs(k - access) < 12) continue;
      const dx = road[k].x - pos.x;
      const dz = road[k].z - pos.z;
      const lx = dx * cs - dz * sn;
      const lz = dx * sn + dz * cs;
      if (lx > spec.bounds.min[0] - 8 && lx < spec.bounds.max[0] + 8 && lz > spec.bounds.min[2] - 8 && lz < spec.bounds.max[2] + 8) return false;
    }
    return true;
  }

  async build(): Promise<void> {
    this.buildRoad();
    for (const h of this.houses) {
      const spec = this.specs.get(h.asset)!;
      try {
        const [near, far] = await Promise.all([loadGLTF(BASE + spec.files.near), loadGLTF(BASE + spec.files.far)]);
        const lod = new LOD();
        lod.addLevel(instantiate(near, this.roles), 0);
        const f = instantiate(far, this.roles, { cast: false });
        lod.addLevel(f, this.q.tier === 'low' ? 260 : 420);
        lod.position.copy(h.pos);
        lod.rotation.y = h.rotY;
        lod.name = h.slot;
        lod.userData.projectId = h.slot;
        this.group.add(lod);
        this.lods.push(lod);
      } catch (e) {
        console.warn(`[PARALLAX] house ${h.asset} unavailable`, e);
      }
    }
    await this.buildDistantHouses();
    this.buildLights();
  }

  /** the road surface: an asphalt ribbon 7 m wide with stone kerbs, draped on the graded bench */
  private buildRoad(): void {
    const road = roadSamples();
    const pos: number[] = [];
    const idx: number[] = [];
    const half = 3.6;
    for (let i = 0; i < road.length; i++) {
      const a = road[Math.max(0, i - 1)];
      const c = road[Math.min(road.length - 1, i + 1)];
      const tx = c.x - a.x;
      const tz = c.z - a.z;
      const tl = Math.hypot(tx, tz) || 1;
      const nx = -tz / tl;
      const nz = tx / tl;
      const p = road[i];
      const y = p.y + 0.06;
      // outer skirt, edge, edge, outer skirt (the skirts tuck under the graded verge)
      pos.push(p.x + nx * (half + 1.2), y - 0.7, p.z + nz * (half + 1.2));
      pos.push(p.x + nx * half, y, p.z + nz * half);
      pos.push(p.x - nx * half, y, p.z - nz * half);
      pos.push(p.x - nx * (half + 1.2), y - 0.7, p.z - nz * (half + 1.2));
      if (i > 0) {
        const o = (i - 1) * 4;
        const n = i * 4;
        for (let k = 0; k < 3; k++) idx.push(o + k, n + k, o + k + 1, o + k + 1, n + k, n + k + 1);
      }
    }
    const g = new BufferGeometry();
    g.setAttribute('position', new BufferAttribute(new Float32Array(pos), 3));
    g.setIndex(idx);
    g.computeVertexNormals();
    // world-metre UVs (along, across)
    const uv = new Float32Array((pos.length / 3) * 2);
    let along = 0;
    for (let i = 0; i < road.length; i++) {
      if (i > 0) along += Math.hypot(road[i].x - road[i - 1].x, road[i].z - road[i - 1].z);
      for (let k = 0; k < 4; k++) {
        uv[(i * 4 + k) * 2] = [-4.8, -3.6, 3.6, 4.8][k];
        uv[(i * 4 + k) * 2 + 1] = along;
      }
    }
    g.setAttribute('uv', new BufferAttribute(uv, 2));
    const m = new Mesh(g, this.roles.get('asphalt'));
    m.receiveShadow = true;
    m.name = 'hillside-drive';
    const mat = m.material as Material;
    mat.polygonOffset = true;
    mat.polygonOffsetFactor = -2;
    mat.polygonOffsetUnits = -2;
    this.group.add(m);
  }

  /** houses higher on the hills: the distant versions only, on natural ground */
  private async buildDistantHouses(): Promise<void> {
    const specs = [...this.specs.values()];
    if (!specs.length) return;
    const rnd = mulberry32(5150);
    const fars = await Promise.all(specs.map((s) => loadGLTF(BASE + s.files.far).catch(() => null)));
    let placed = 0;
    for (let k = 0; k < 400 && placed < (this.q.tier === 'low' ? 24 : 48); k++) {
      const x = 520 + rnd() * 900;
      const z = 200 - rnd() * 1700;
      if (Math.hypot(x - 650, z + 620) < 360) continue; // the near hillside keeps its modelled houses
      const r = roadNear(x, z);
      if (r && r.d < 30) continue;
      const i = Math.floor(rnd() * specs.length);
      const gltf = fars[i];
      if (!gltf) continue;
      // face downhill (toward lower ground, roughly west)
      const gx = naturalHeight(x + 20, z) - naturalHeight(x - 20, z);
      const gz = naturalHeight(x, z + 20) - naturalHeight(x, z - 20);
      const rotY = Math.atan2(-gx, -gz);
      const o = instantiate(gltf, this.roles, { cast: false });
      o.position.set(x, heightAt(x, z) - 1.5, z);
      o.rotation.y = rotY;
      this.group.add(o);
      placed++;
    }
  }

  /** window lights across the hills: tiny warm points, brighter as night falls */
  private buildLights(): void {
    const rnd = mulberry32(31);
    const pts: number[] = [];
    const n = this.q.tier === 'low' ? 900 : 2200;
    for (let k = 0; k < n * 3 && pts.length / 3 < n; k++) {
      const x = 330 + rnd() * 1500;
      const z = 600 - rnd() * 2400;
      const h = heightAt(x, z);
      if (h < 12) continue;
      // clustered along contour "streets"
      if (Math.abs(Math.sin(h * 0.09 + x * 0.004)) > 0.35) continue;
      pts.push(x, h + 2 + rnd() * 5, z);
    }
    const g = new BufferGeometry();
    g.setAttribute('position', new BufferAttribute(new Float32Array(pts), 3));
    const m = new ShaderMaterial({
      uniforms: { uNight: { value: 0 }, uColor: { value: new Color(1.0, 0.74, 0.48) } },
      vertexShader: `uniform float uNight; varying float vA;
        void main(){ vec4 mv = modelViewMatrix * vec4(position, 1.0); gl_Position = projectionMatrix * mv;
          float d = -mv.z; vA = uNight * clamp(1.0 - d / 9000.0, 0.0, 1.0) * (0.5 + 0.5 * fract(sin(dot(position.xz, vec2(12.9, 78.2))) * 437.5));
          gl_PointSize = clamp(2200.0 / d, 1.2, 3.0); }`,
      fragmentShader: `uniform vec3 uColor; varying float vA;
        void main(){ vec2 c = gl_PointCoord - 0.5; float a = smoothstep(0.5, 0.1, length(c)) * vA; gl_FragColor = vec4(uColor * a * 1.6, 1.0); }`,
      transparent: true,
      depthWrite: false,
      blending: AdditiveBlending,
    });
    const p = new Points(g, m);
    p.name = 'hill-lights';
    p.frustumCulled = false;
    this.lightsMat = m;
    this.group.add(p);
  }

  update(_cam: Vector3, night: number): void {
    if (this.lightsMat) this.lightsMat.uniforms.uNight.value = night;
  }
}
