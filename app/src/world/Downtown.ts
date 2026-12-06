import { BufferAttribute, Group, LOD, Mesh, PlaneGeometry, Vector3 } from 'three';
import { Builder } from '../architecture/kit';
import type { QualityProfile } from '../config/quality';
import type { MaterialKey, MaterialLibrary } from '../materials/library';
import { hash2 } from '../materials/textures';
import { DOWNTOWN } from '../city/masterplan';
import { instantiate, loadGLTF } from './assets';
import type { RoleMaterials } from './materials';
import { registerObstacle } from './heightfield';
import type { Planting } from './Boulevard';

/**
 * DISTRICT B — DOWNTOWN (Phase 1.2).
 *
 * Twelve tower designs (tools/blender/towers.py) composed into one skyline: the 420 m faceted spire a little
 * west of centre, heights falling away from it, a few designs used twice but turned so no two read alike.
 * Every block is filled out with podiums and mid-rise buildings, so the towers rise from a city rather than
 * from a plain. Seen from the boulevard it is a distant silhouette in atmospheric perspective; it is also
 * walkable along its central avenue (route 'downtown').
 */

interface TowerSpec {
  id: string;
  name: string;
  height_m: number;
  footprint_m: [number, number];
  files: { near: string; far: string };
}

const BASE = './models/downtown/';

/** [block column (avenue gap), block row (street gap), tower id, rotation (quarter turns), offset x] */
const PLAN: Array<[number, number, string, number, number]> = [
  [0, 0, 'T12', 0, -30], [1, 0, 'T03', 1, 30], [2, 0, 'T09', 2, 20], [3, 0, 'T07', 0, -20], [4, 0, 'T08', 3, 10],
  [0, 1, 'T09', 1, 30], [1, 1, 'T11', 0, -40], [2, 1, 'T04', 0, -30], [3, 1, 'T06', 1, 30],
  [0, 2, 'T08', 0, -20], [1, 2, 'T01', 0, 10], [2, 2, 'T05', 2, -10], [3, 2, 'T06', 3, -30], [4, 2, 'T12', 2, -10],
  [0, 3, 'T07', 1, -30], [1, 3, 'T02', 0, 30], [2, 3, 'T10', 0, 20], [3, 3, 'T10', 2, 40],
  [0, 4, 'T09', 3, 40], [1, 4, 'T06', 2, -20], [2, 4, 'T09', 0, 50],
];

export class Downtown {
  readonly group = new Group();
  readonly plantings: Planting[] = [];
  readonly lights: Array<[number, number, number?]> = [];
  private lods: LOD[] = [];

  constructor(private roles: RoleMaterials, private lib: MaterialLibrary, private q: QualityProfile) {
    this.group.name = 'downtown';
  }

  async build(): Promise<void> {
    this.buildGround();
    let specs: TowerSpec[] = [];
    try {
      specs = (await (await fetch(`${BASE}manifest.json`)).json()) as TowerSpec[];
    } catch {
      console.warn('[PARALLAX] downtown manifest unavailable');
    }
    const byId = new Map(specs.map((s) => [s.id, s]));
    const av = DOWNTOWN.avenues;
    const st = DOWNTOWN.streets;
    const near = this.q.tier === 'low' ? 650 : 1100;
    const fill = new Builder(this.lib);
    const facades: MaterialKey[] = ['glassCurtain', 'facadeGrid', 'glassBronze', 'facadePunched', 'facadeGrid'];
    // blocks: between consecutive avenues and streets
    for (let cx = 0; cx < av.length; cx++)
      for (let rz = 0; rz < st.length - 1; rz++) {
        const x0 = av[cx] + 18;
        const x1 = (cx + 1 < av.length ? av[cx + 1] : av[cx] + 280) - 18;
        const z0 = st[rz] - 18;
        const z1 = st[rz + 1] + 18;
        const bx = (x0 + x1) / 2;
        const bz = (z0 + z1) / 2;
        const entry = PLAN.find((p) => p[0] === cx && p[1] === rz);
        let tower: { x: number; w: number; d: number } | null = null;
        if (entry && byId.has(entry[2])) {
          const spec = byId.get(entry[2])!;
          const x = bx + entry[4];
          const rot = (entry[3] * Math.PI) / 2;
          try {
            const [n, f] = await Promise.all([loadGLTF(BASE + spec.files.near), loadGLTF(BASE + spec.files.far)]);
            const lod = new LOD();
            lod.addLevel(instantiate(n, this.roles), 0);
            lod.addLevel(instantiate(f, this.roles, { cast: false }), near);
            lod.position.set(x, 0, bz);
            lod.rotation.y = rot;
            lod.name = `tower-${spec.id}-${cx}${rz}`;
            this.group.add(lod);
            this.lods.push(lod);
            const [w, d] = entry[3] % 2 ? [spec.footprint_m[1], spec.footprint_m[0]] : spec.footprint_m;
            tower = { x, w, d };
            registerObstacle(x - w / 2, bz - d / 2, x + w / 2, bz + d / 2, spec.height_m);
          } catch (e) {
            console.warn(`[PARALLAX] tower ${spec.id} unavailable`, e);
          }
        }
        // podiums and mid-rise buildings around the tower
        const corners: Array<[number, number]> = [
          [x0 + 34, z0 - 30],
          [x1 - 34, z0 - 30],
          [x0 + 34, z1 + 30],
          [x1 - 34, z1 + 30],
          [bx, z0 - 30],
          [bx, z1 + 30],
        ];
        let top = 0;
        corners.forEach(([fx, fz], k) => {
          const w = 44 + hash2(cx * 5 + k, rz, 3) * 22;
          const d = 40 + hash2(cx, rz * 5 + k, 5) * 16;
          if (tower && Math.abs(fx - tower.x) < (w + tower.w) / 2 + 6 && Math.abs(fz - bz) < (d + tower.d) / 2 + 6) return;
          if (hash2(cx + k, rz - k, 9) < 0.2) return; // a plaza or a pocket park instead
          const centre = 1 - Math.min(1, Math.hypot(bx - -780, bz - -2850) / 900);
          // podiums and mid-rise only (18–56 m): the twelve tower designs carry the skyline and stay legible from the street
          const h = Math.round((18 + hash2(cx * 3 + k, rz * 7, 13) * (18 + 20 * centre)) / 3.8) * 3.8;
          const fac = facades[Math.floor(hash2(cx + 3 * k, rz, 21) * facades.length)];
          fill.box('glassClear', w - 2, 6, d - 2, { x: fx, z: fz });
          fill.box(fac, w, h - 6, d, { x: fx, y: 6, z: fz });
          fill.box(hash2(cx, rz + k, 29) < 0.5 ? 'gravel' : 'basalt', w + 0.4, 1.2, d + 0.4, { x: fx, y: h, z: fz });
          if (h > 44) fill.box(fac, w - 12, 7.6, d - 12, { x: fx, y: h + 1.2, z: fz });
          top = Math.max(top, h + 12);
        });
        if (top) registerObstacle(x0, z1, x1, z0, top);
      }
    const g = fill.build('downtown-fill', { cast: true, receive: true });
    this.group.add(g);
    // the central avenue (x = −650) and the cross street: lights and street trees for walking
    for (let z = st[0] - 10; z > st[st.length - 1]; z -= 30) {
      this.lights.push([-650 - 14, z, Math.PI / 2], [-650 + 14, z, -Math.PI / 2]);
      for (const s of [-1, 1]) this.plantings.push({ kind: 'tree', x: -650 + s * 17, z: z - 15, y: 0, s: 1, rot: hash2(z, s, 1) * 6.28 });
    }
    for (let x = -650; x > -930; x -= 30) for (const s of [-1, 1]) this.plantings.push({ kind: 'tree', x: x - 15, z: -2740 + s * 17, y: 0, s: 1, rot: hash2(x, s, 2) * 6.28 });
  }

  /** paved ground of the district: asphalt streets and stone sidewalks are one surface at this scale */
  private buildGround(): void {
    const w = DOWNTOWN.x1 - DOWNTOWN.x0 + 200;
    const d = DOWNTOWN.z0 - DOWNTOWN.z1 + 200;
    const g = new PlaneGeometry(w, d, 1, 1);
    g.rotateX(-Math.PI / 2);
    g.translate((DOWNTOWN.x0 + DOWNTOWN.x1) / 2, 0.05, (DOWNTOWN.z0 + DOWNTOWN.z1) / 2);
    const p = g.getAttribute('position');
    const uv = new Float32Array(p.count * 2);
    for (let i = 0; i < p.count; i++) {
      uv[i * 2] = p.getX(i);
      uv[i * 2 + 1] = -p.getZ(i);
    }
    g.setAttribute('uv', new BufferAttribute(uv, 2));
    const m = new Mesh(g, this.roles.get('concrete_paving'));
    m.receiveShadow = true;
    m.name = 'downtown-ground';
    this.group.add(m);
    // avenues and streets in asphalt over it
    const b = new Builder(this.lib);
    for (const x of DOWNTOWN.avenues) b.span('basalt', x - 12, 0.05, DOWNTOWN.z0 + 100, x + 12, 0.1, DOWNTOWN.z1 - 100);
    for (const z of DOWNTOWN.streets) b.span('basalt', DOWNTOWN.x0 - 100, 0.05, z + 12, DOWNTOWN.x1 + 100, 0.12, z - 12);
    this.group.add(b.build('downtown-streets', { cast: false, receive: true }));
  }

  update(_cam: Vector3, _night: number): void {
    /* LODs update themselves in the renderer */
  }
}
