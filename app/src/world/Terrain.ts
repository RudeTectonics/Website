import {
  BufferAttribute,
  BufferGeometry,
  Color,
  Group,
  Mesh,
  MeshStandardMaterial,
  Vector3,
  type Texture,
} from 'three';
import { heightAt } from './heightfield';
import { pbrSet, type PbrSet } from './textures';

/**
 * TERRAIN — the ground of the whole world, streamed by distance.
 *
 *  - A detailed area (8 × 10 km) in 500 m tiles. Every tile starts coarse (50 m grid); tiles near the camera
 *    are rebuilt at 20 m and 7.8 m, a few per frame, so loading never stalls. Tiles carry 30 m skirts so
 *    the seams between levels never open.
 *  - A far ring (48 km square, 240 m grid) with a hole where the tiles are: the mountains and the horizon.
 *  - One material: photographic CC0 ground textures blended in the shader by slope, altitude and a
 *    macro noise (dry grass, chaparral, rock, gravel), sampled at two scales so no repeat is visible, and
 *    triplanar on steep rock.
 */

const AREA = { x0: -3500, x1: 4500, z0: -7000, z1: 3000 };
const TILE = 500;
const LEVELS = [10, 25, 64]; // segments per tile
const RANGES = [Infinity, 3200, 1100]; // a tile uses level i within RANGES[i] (horizontal distance to its edge)
const FAR = { half: 24000, step: 240 };

interface Tile {
  cx: number;
  cz: number;
  level: number;
  want: number;
  mesh: Mesh;
}

function gridGeometry(x0: number, z0: number, size: number, seg: number, skirt: number): BufferGeometry {
  const n = seg + 1;
  const step = size / seg;
  // heights with a one-vertex border for central-difference normals
  const hb = new Float32Array((n + 2) * (n + 2));
  for (let j = -1; j <= n; j++) for (let i = -1; i <= n; i++) hb[(j + 1) * (n + 2) + (i + 1)] = heightAt(x0 + i * step, z0 + j * step);
  const H = (i: number, j: number) => hb[(j + 1) * (n + 2) + (i + 1)];
  const ringCount = skirt > 0 ? 4 * seg : 0;
  const pos = new Float32Array((n * n + ringCount) * 3);
  const nor = new Float32Array((n * n + ringCount) * 3);
  const idx: number[] = [];
  const v = new Vector3();
  for (let j = 0; j < n; j++)
    for (let i = 0; i < n; i++) {
      const k = j * n + i;
      pos[k * 3] = x0 + i * step;
      pos[k * 3 + 1] = H(i, j);
      pos[k * 3 + 2] = z0 + j * step;
      v.set(H(i - 1, j) - H(i + 1, j), 2 * step, H(i, j - 1) - H(i, j + 1)).normalize();
      nor[k * 3] = v.x;
      nor[k * 3 + 1] = v.y;
      nor[k * 3 + 2] = v.z;
    }
  for (let j = 0; j < seg; j++)
    for (let i = 0; i < seg; i++) {
      const a = j * n + i;
      const b = a + 1;
      const c = a + n;
      const d = c + 1;
      // alternate the diagonal so slopes do not show a directional grain
      if ((i + j) & 1) idx.push(a, c, b, b, c, d);
      else idx.push(a, c, d, a, d, b);
    }
  if (skirt > 0) {
    // perimeter (counter-clockwise): bottom row, right column, top row, left column
    const perim: number[] = [];
    for (let i = 0; i < seg; i++) perim.push(i);
    for (let j = 0; j < seg; j++) perim.push(j * n + seg);
    for (let i = seg; i > 0; i--) perim.push(seg * n + i);
    for (let j = seg; j > 0; j--) perim.push(j * n);
    const base = n * n;
    perim.forEach((p, q) => {
      const k = base + q;
      pos[k * 3] = pos[p * 3];
      pos[k * 3 + 1] = pos[p * 3 + 1] - skirt;
      pos[k * 3 + 2] = pos[p * 3 + 2];
      nor[k * 3] = nor[p * 3];
      nor[k * 3 + 1] = nor[p * 3 + 1];
      nor[k * 3 + 2] = nor[p * 3 + 2];
    });
    for (let q = 0; q < perim.length; q++) {
      const a = perim[q];
      const b = perim[(q + 1) % perim.length];
      const a2 = base + q;
      const b2 = base + ((q + 1) % perim.length);
      idx.push(a, a2, b, b, a2, b2, a, b, a2, b, b2, a2); // both windings: skirts are seen from either side
    }
  }
  const g = new BufferGeometry();
  g.setAttribute('position', new BufferAttribute(pos, 3));
  g.setAttribute('normal', new BufferAttribute(nor, 3));
  g.setIndex(idx);
  g.computeBoundingSphere();
  g.computeBoundingBox();
  return g;
}

function farGeometry(): BufferGeometry {
  const { half, step } = FAR;
  const n = Math.round((2 * half) / step) + 1;
  const pos = new Float32Array(n * n * 3);
  const nor = new Float32Array(n * n * 3);
  const hs = new Float32Array(n * n);
  for (let j = 0; j < n; j++)
    for (let i = 0; i < n; i++) {
      const x = -half + i * step;
      const z = -half + j * step;
      // beyond the authored landforms the far horizon gets a gentle range of its own
      let h = heightAt(x, z);
      const r = Math.hypot(x, z + 1500);
      if (r > 9000) h = h * (1 - Math.min(1, (r - 9000) / 6000)) + Math.min(1, (r - 9000) / 6000) * (300 + 500 * Math.abs(Math.sin(x * 0.00031 + Math.cos(z * 0.00027) * 2.1)));
      hs[j * n + i] = h;
      pos[(j * n + i) * 3] = x;
      pos[(j * n + i) * 3 + 1] = h;
      pos[(j * n + i) * 3 + 2] = z;
    }
  const v = new Vector3();
  for (let j = 0; j < n; j++)
    for (let i = 0; i < n; i++) {
      const H = (a: number, b: number) => hs[Math.min(n - 1, Math.max(0, b)) * n + Math.min(n - 1, Math.max(0, a))];
      v.set(H(i - 1, j) - H(i + 1, j), 2 * step, H(i, j - 1) - H(i, j + 1)).normalize();
      nor.set([v.x, v.y, v.z], (j * n + i) * 3);
    }
  const idx: number[] = [];
  for (let j = 0; j < n - 1; j++)
    for (let i = 0; i < n - 1; i++) {
      const x = -half + (i + 0.5) * step;
      const z = -half + (j + 0.5) * step;
      if (x > AREA.x0 && x < AREA.x1 && z > AREA.z0 && z < AREA.z1) continue; // the detailed tiles are here
      const a = j * n + i;
      idx.push(a, a + n, a + n + 1, a, a + n + 1, a + 1);
    }
  const g = new BufferGeometry();
  g.setAttribute('position', new BufferAttribute(pos, 3));
  g.setAttribute('normal', new BufferAttribute(nor, 3));
  g.setIndex(idx);
  g.computeBoundingSphere();
  return g;
}

/** The ground material: four photographic sets blended by slope, altitude and macro noise. */
function terrainMaterial(sets: Array<PbrSet | null>): MeshStandardMaterial {
  const [grass, rock, forest, gravel] = sets;
  const mat = new MeshStandardMaterial({ color: 0xffffff, roughness: 0.95, metalness: 0 });
  mat.name = 'terrain';
  const fallback = new Color(0.3, 0.27, 0.2);
  const ok = grass && rock && forest && gravel;
  const uniforms: Record<string, { value: Texture | number | Color | null }> = {
    tGrass: { value: grass?.map ?? null },
    tRock: { value: rock?.map ?? null },
    tForest: { value: forest?.map ?? null },
    tGravel: { value: gravel?.map ?? null },
    nGrass: { value: grass?.normalMap ?? null },
    nRock: { value: rock?.normalMap ?? null },
    kGrass: { value: 1 / (grass?.tile ?? 2.5) },
    kRock: { value: 1 / (rock?.tile ?? 6.8) },
    kForest: { value: 1 / (forest?.tile ?? 1.5) },
    kGravel: { value: 1 / (gravel?.tile ?? 2.25) },
    cFallback: { value: fallback },
  };
  mat.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, uniforms);
    sh.vertexShader = sh.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vTw;\nvarying vec3 vTn;')
      .replace('#include <worldpos_vertex>', '#include <worldpos_vertex>\nvTw = (modelMatrix * vec4(transformed, 1.0)).xyz;\nvTn = normalize(mat3(modelMatrix) * objectNormal);');
    sh.fragmentShader = sh.fragmentShader
      .replace(
        '#include <common>',
        `#include <common>
        varying vec3 vTw;
        varying vec3 vTn;
        uniform sampler2D tGrass, tRock, tForest, tGravel, nGrass, nRock;
        uniform float kGrass, kRock, kForest, kGravel;
        uniform vec3 cFallback;
        float tH(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
        float tN(vec2 p){ vec2 i = floor(p); vec2 f = fract(p); f = f*f*(3.0-2.0*f);
          return mix(mix(tH(i), tH(i+vec2(1,0)), f.x), mix(tH(i+vec2(0,1)), tH(i+vec2(1,1)), f.x), f.y); }
        float tF(vec2 p){ return tN(p)*0.5 + tN(p*2.07)*0.25 + tN(p*4.13)*0.125 + tN(p*8.3)*0.0625; }
        // two scales of the same texture, rotated, mixed by noise: hides the tile
        vec3 tTwo(sampler2D t, vec2 uv, float m){
          vec3 a = texture2D(t, uv).rgb;
          vec2 r = mat2(0.8, -0.6, 0.6, 0.8) * uv * 0.31 + 0.37;
          vec3 b = texture2D(t, r).rgb;
          return mix(a, b, m);
        }
        vec4 tW; // weights: grass, chaparral, rock, gravel`,
      )
      .replace(
        '#include <map_fragment>',
        `{
          vec3 n = normalize(vTn);
          float slope = 1.0 - n.y;
          float macro = tF(vTw.xz / 180.0);
          float m2 = tF(vTw.xz / 23.0 + 7.1);
          float alt = vTw.y;
          // chaparral: dark scrub in ravines and on north-facing slopes of the hills; grass on spurs
          // (Phase 1.2) the hills mostly clothed in chaparral, pale grass only on the spurs and the flat
          float scrub = smoothstep(0.26, 0.5, macro + n.z * 0.25 + slope * 0.7) * smoothstep(4.0, 30.0, alt);
          float rock = smoothstep(0.42, 0.62, slope + (m2 - 0.5) * 0.25) + smoothstep(700.0, 1100.0, alt + macro * 200.0) * 0.6;
          float grav = smoothstep(0.7, 0.85, m2) * (1.0 - smoothstep(30.0, 80.0, alt)) * 0.6;
          rock = clamp(rock, 0.0, 1.0);
          tW = vec4(1.0, scrub, rock, grav);
          tW.x *= (1.0 - scrub) * (1.0 - rock) * (1.0 - grav);
          tW.y *= (1.0 - rock);
          tW.w *= (1.0 - rock);
          tW /= max(1e-3, dot(tW, vec4(1.0)));
          float dist = length(vTw - cameraPosition);
          float far = smoothstep(600.0, 2600.0, dist);
          vec3 col;
          ${ok ? `
          vec3 g = tTwo(tGrass, vTw.xz * kGrass, m2);
          // the CC0 set is leaf litter: its detail, coloured as dusty sage-and-olive chaparral
          vec3 c = tTwo(tForest, vTw.xz * kForest, m2);
          c = vec3(dot(c, vec3(0.3, 0.55, 0.15))) * vec3(0.52, 0.66, 0.40) * 1.25;
          vec3 w = abs(n); w = pow(w, vec3(4.0)); w /= dot(w, vec3(1.0));
          vec3 r = texture2D(tRock, vTw.zy * kRock).rgb * w.x + texture2D(tRock, vTw.xz * kRock).rgb * w.y + texture2D(tRock, vTw.xy * kRock).rgb * w.z;
          vec3 v = tTwo(tGravel, vTw.xz * kGravel, m2);
          col = g * tW.x + c * tW.y + r * tW.z + v * tW.w;
          // far away: the average colour of each layer, so distant hills read as masses, not texture
          vec3 colFar = vec3(0.27, 0.25, 0.17) * tW.x + vec3(0.085, 0.115, 0.07) * tW.y + vec3(0.34, 0.29, 0.24) * tW.z + vec3(0.42, 0.36, 0.28) * tW.w;
          col = mix(col, colFar, far);
          ` : `col = cFallback;`}
          // macro variation: sun-dried and greener patches
          col *= mix(0.82, 1.12, macro) * mix(vec3(1.0), vec3(1.06, 1.0, 0.86), smoothstep(0.55, 0.8, m2) * (1.0 - tW.z));
          diffuseColor.rgb *= col;
        }`,
      )
      .replace(
        '#include <normal_fragment_maps>',
        `#include <normal_fragment_maps>
        ${ok ? `{
          vec3 nW = normalize(vTn);
          vec3 T = normalize(vec3(1.0, 0.0, 0.0) - nW * nW.x);
          vec3 B = cross(nW, T);
          vec2 uvg = vTw.xz * kGrass;
          vec3 ng = texture2D(nGrass, uvg).xyz * 2.0 - 1.0;
          vec3 nr = texture2D(nRock, vTw.xz * kRock).xyz * 2.0 - 1.0;
          vec3 nt = normalize(mix(ng, nr, tW.z) * vec3(1.0, 1.0, 1.6));
          float fade = 1.0 - smoothstep(150.0, 700.0, length(vTw - cameraPosition));
          vec3 nP = normalize(mix(nW, T * nt.x - B * nt.y + nW * nt.z, fade));
          normal = normalize((viewMatrix * vec4(nP, 0.0)).xyz);
        }` : ''}`,
      )
      .replace(
        '#include <roughnessmap_fragment>',
        `#include <roughnessmap_fragment>
        roughnessFactor = mix(0.92, 0.8, tW.z);`,
      );
  };
  mat.customProgramCacheKey = () => `terrain-${ok ? 1 : 0}`;
  return mat;
}

export class Terrain {
  readonly group = new Group();
  private tiles: Tile[] = [];
  private material!: MeshStandardMaterial;
  private far!: Mesh;
  private acc = 0;

  async build(): Promise<void> {
    this.group.name = 'terrain';
    const sets = await Promise.all(['terrain_grass', 'terrain_rock', 'terrain_forest', 'terrain_gravel'].map((r) => pbrSet(r)));
    this.material = terrainMaterial(sets);
    for (let z = AREA.z0; z < AREA.z1; z += TILE)
      for (let x = AREA.x0; x < AREA.x1; x += TILE) {
        const mesh = new Mesh(gridGeometry(x, z, TILE, LEVELS[0], 30), this.material);
        mesh.receiveShadow = true;
        mesh.name = `terrain:${x},${z}`;
        mesh.matrixAutoUpdate = false;
        this.group.add(mesh);
        this.tiles.push({ cx: x, cz: z, level: 0, want: 0, mesh });
      }
    this.far = new Mesh(farGeometry(), this.material);
    this.far.name = 'terrain:far';
    this.far.matrixAutoUpdate = false;
    this.far.receiveShadow = false;
    this.group.add(this.far);
  }

  /** Bring every tile within range of a point to its final level now (before a flight lands, or at load). */
  prepare(at: Vector3, budgetTiles = 64): void {
    this.choose(at);
    let n = 0;
    for (const t of this.tiles) {
      if (t.want !== t.level && n < budgetTiles) {
        this.rebuild(t);
        n++;
      }
    }
  }

  private choose(cam: Vector3): void {
    for (const t of this.tiles) {
      const dx = Math.max(t.cx - cam.x, 0, cam.x - (t.cx + TILE));
      const dz = Math.max(t.cz - cam.z, 0, cam.z - (t.cz + TILE));
      const d = Math.hypot(dx, dz);
      let want = 0;
      for (let i = LEVELS.length - 1; i > 0; i--) {
        // hysteresis: keep a finer level 15 % beyond its range
        const r = RANGES[i] * (t.level >= i ? 1.15 : 1);
        if (d < r) {
          want = i;
          break;
        }
      }
      t.want = want;
    }
  }

  private rebuild(t: Tile): void {
    const old = t.mesh.geometry;
    t.mesh.geometry = gridGeometry(t.cx, t.cz, TILE, LEVELS[t.want], t.want === 2 ? 12 : 30);
    old.dispose();
    t.level = t.want;
  }

  /** stream: at most a couple of tile rebuilds per frame, nearest first */
  update(dt: number, cam: Vector3): void {
    this.acc += dt;
    if (this.acc < 0.25) return;
    this.acc = 0;
    this.choose(cam);
    const pending = this.tiles.filter((t) => t.want !== t.level);
    if (!pending.length) return;
    const dist = (t: Tile) => Math.hypot(t.cx + TILE / 2 - cam.x, t.cz + TILE / 2 - cam.z);
    pending.sort((a, b) => (b.want > b.level ? 1 : 0) - (a.want > a.level ? 1 : 0) || dist(a) - dist(b));
    for (const t of pending.slice(0, 2)) this.rebuild(t);
  }

  /** count of triangles currently held (diagnostics) */
  get triangles(): number {
    let n = 0;
    for (const t of this.tiles) n += (t.mesh.geometry.index?.count ?? 0) / 3;
    return n + (this.far.geometry.index?.count ?? 0) / 3;
  }
}
