import { COURT, ROUTES } from '../city/masterplan';
import { sampleRoute } from '../city/routePath';

/**
 * THE GROUND — a deterministic height function for the whole world (metres, y up).
 *
 *  - The city basin (boulevard, museum, downtown) is level at y = 0.
 *  - The Meridian Court stands on a plateau at y = 8, ending in a retaining wall over the boulevard.
 *  - East of x ≈ 230 the ground rises into rolling hills (≈ 20 % mean grade), then a ridge (≈ 400 m);
 *    mountains close the east (x > 2.5 km) and the north (z < −5 km) at 0.6–1.5 km.
 *  - Low hills close the west and the south.
 *  - Hillside Drive is cut into the slope; each house site is levelled behind the house and kept clear in
 *    front, so cantilevers project over falling ground.
 *
 * The same function feeds the terrain mesh, the flight planner's clearance, and house placement.
 */

// ---------------------------------------------------------------- noise (value noise, quintic fade)
function hash(ix: number, iz: number, seed: number): number {
  let h = (ix * 374761393 + iz * 668265263 + seed * 2147483647) | 0;
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  h ^= h >>> 16;
  return (h >>> 0) / 4294967295;
}
function noise(x: number, z: number, seed: number): number {
  const ix = Math.floor(x);
  const iz = Math.floor(z);
  const fx = x - ix;
  const fz = z - iz;
  const ux = fx * fx * fx * (fx * (fx * 6 - 15) + 10);
  const uz = fz * fz * fz * (fz * (fz * 6 - 15) + 10);
  const a = hash(ix, iz, seed);
  const b = hash(ix + 1, iz, seed);
  const c = hash(ix, iz + 1, seed);
  const d = hash(ix + 1, iz + 1, seed);
  return (a + (b - a) * ux + (c - a) * uz + (a - b - c + d) * ux * uz) * 2 - 1;
}
function fbm(x: number, z: number, oct: number, seed: number): number {
  let s = 0;
  let amp = 0.5;
  let f = 1;
  for (let i = 0; i < oct; i++) {
    s += noise(x * f, z * f, seed + i * 17) * amp;
    f *= 2.03;
    amp *= 0.5;
  }
  return s;
}
function ridged(x: number, z: number, oct: number, seed: number): number {
  let s = 0;
  let amp = 0.5;
  let f = 1;
  let w = 1;
  for (let i = 0; i < oct; i++) {
    let n = 1 - Math.abs(noise(x * f, z * f, seed + i * 31));
    n *= n * w;
    w = Math.min(1, n * 2);
    s += n * amp;
    f *= 2.1;
    amp *= 0.5;
  }
  return s;
}

const sstep = (a: number, b: number, x: number): number => {
  const t = Math.max(0, Math.min(1, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
};
const softplus = (u: number, k: number): number => (u > 20 * k ? u : k * Math.log1p(Math.exp(u / k)));

// ---------------------------------------------------------------- natural landform
/** the landform before any road or site is cut into it */
export function naturalHeight(x: number, z: number): number {
  let h = 0;
  // eastern hills: rising from the boulevard's edge
  const east = sstep(170, 260, x);
  if (east > 0) {
    const roll = sstep(240, 520, x);
    // a mean grade of ≈ 20 % up to x ≈ 1.5 km, then the ridge levels off at ≈ 430 m
    h += east * 0.205 * (softplus(x - 235, 22) - softplus(x - 1500, 120));
    h += 0.42 * (softplus(x - 1080, 70) - softplus(x - 1500, 100)); // the ridge
    // rolling spurs and ravines running down toward the city (mostly along x)
    h += roll * (fbm(x / 340, z / 210, 4, 11) * 34 + fbm(x / 95, z / 80, 3, 23) * 6);
    h += roll * sstep(600, 1400, x) * ridged(x / 520, z / 420, 4, 5) * 80;
  }
  // eastern mountains
  const em = sstep(2100, 3400, x);
  // (Phase 1.2) a broad massif with ridging on top: rugged, not a row of spikes
  if (em > 0) h += em * (360 + fbm(x / 2600, z / 2200, 3, 43) * 520 + ridged(x / 1500, z / 1100, 4, 41) * 560);
  // northern mountains (behind downtown and the museum)
  const nm = sstep(-4300, -5900, z);
  if (nm > 0) h += nm * (280 + fbm(x / 3000, z / 2400, 3, 11) * 560 + ridged(x / 1700, z / 1300, 4, 7) * 620) * (0.65 + 0.35 * sstep(-3000, 2000, x));
  // western and southern hills
  const west = sstep(1700, 3600, -x);
  if (west > 0) h += west * (60 + fbm(x / 900, z / 900, 4, 3) * 110 + ridged(x / 700, z / 700, 3, 9) * 120);
  const south = sstep(1000, 2800, z);
  if (south > 0) h += south * (50 + fbm(x / 800, z / 800, 4, 13) * 90 + ridged(x / 650, z / 650, 3, 19) * 110);
  return h;
}

// ---------------------------------------------------------------- the plateau of the Meridian Court
const PLATEAU = { x: 150, south: 230, wall: COURT.zNorth };
function plateau(x: number, z: number): number {
  const dx = Math.max(0, Math.abs(x) - PLATEAU.x);
  const dz = Math.max(0, z - PLATEAU.south);
  const d = Math.hypot(dx, dz);
  const body = COURT.y * (1 - sstep(0, 80, d));
  if (z >= PLATEAU.wall) return body;
  // north of the retaining wall: the boulevard is at 0; beyond the wall's ends the embankment slopes away
  return body * (1 - sstep(0, 45, PLATEAU.wall - z)) * sstep(PLATEAU.x, PLATEAU.x + 30, Math.abs(x));
}

// ---------------------------------------------------------------- the road (Hillside Drive)
interface RoadSample {
  x: number;
  z: number;
  y: number;
}
const ROAD: RoadSample[] = [];
const GRID = 60;
const roadCells = new Map<number, number[]>();
const key = (cx: number, cz: number) => cx * 100003 + cz;
/** sample the residential route exactly as the camera's Route does (city/routePath.ts), every 2 m */
function initRoad(): void {
  for (const r of sampleRoute(ROUTES.residential, 2)) ROAD.push(r);
  ROAD.forEach((r, i) => {
    const cx = Math.floor(r.x / GRID);
    const cz = Math.floor(r.z / GRID);
    for (let a = -1; a <= 1; a++)
      for (let b = -1; b <= 1; b++) {
        const k = key(cx + a, cz + b);
        let l = roadCells.get(k);
        if (!l) roadCells.set(k, (l = []));
        l.push(i);
      }
  });
}
initRoad();

/** nearest point of the road: horizontal distance and road level there */
export function roadNear(x: number, z: number): { d: number; y: number } | null {
  const l = roadCells.get(key(Math.floor(x / GRID), Math.floor(z / GRID)));
  if (!l) return null;
  let best = Infinity;
  let y = 0;
  for (const i of l) {
    const a = ROAD[i];
    const b = ROAD[Math.min(ROAD.length - 1, i + 1)];
    const dx = b.x - a.x;
    const dz = b.z - a.z;
    const L = dx * dx + dz * dz;
    const t = L > 0 ? Math.max(0, Math.min(1, ((x - a.x) * dx + (z - a.z) * dz) / L)) : 0;
    const d = Math.hypot(x - a.x - dx * t, z - a.z - dz * t);
    if (d < best) {
      best = d;
      y = a.y + (b.y - a.y) * t;
    }
  }
  return { d: best, y };
}

/** the road polyline (for the road surface mesh) */
export const roadSamples = (): ReadonlyArray<RoadSample> => ROAD;

// ---------------------------------------------------------------- house sites
/**
 * A house's designed ground, in its own frame (+Z downhill): the asset is authored on a 30° slope through
 * its origin, with level terraces (cuts) where it meets the ground. Registered by world/Hillside.ts before the
 * terrain is built; the terrain takes this shape under and around each house and blends back to the hill.
 */
export interface HouseGround {
  id: string;
  x: number;
  z: number;
  /** living level (world y) */
  y: number;
  rotY: number;
  bounds: { minX: number; maxX: number; minZ: number; maxZ: number };
  cuts: Array<{ x0: number; x1: number; z0: number; z1: number; y: number }>;
}
const HOUSES: HouseGround[] = [];
const TAN30 = Math.tan(Math.PI / 6);
export function setHouseGrounds(list: HouseGround[]): void {
  HOUSES.length = 0;
  HOUSES.push(...list);
}
export const houseGrounds = (): ReadonlyArray<HouseGround> => HOUSES;

function houseShape(h0: number, x: number, z: number): number {
  let h = h0;
  for (const c of HOUSES) {
    const dx = x - c.x;
    const dz = z - c.z;
    if (Math.abs(dx) > 90 || Math.abs(dz) > 90) continue;
    const cs = Math.cos(c.rotY);
    const sn = Math.sin(c.rotY);
    const lx = dx * cs - dz * sn;
    const lz = dx * sn + dz * cs;
    const b = c.bounds;
    const ox = Math.max(b.minX - 2 - lx, 0, lx - b.maxX - 2);
    const oz = Math.max(b.minZ - 2 - lz, 0, lz - b.maxZ - 2);
    const d = Math.hypot(ox, oz);
    if (d > 26) continue;
    let yl = -lz * TAN30;
    for (const k of c.cuts) if (lx >= k.x0 && lx <= k.x1 && lz >= k.z0 && lz <= k.z1) yl = k.y;
    const w = 1 - sstep(0, 26, d);
    h += (c.y + yl - h) * w;
  }
  return h;
}

// ---------------------------------------------------------------- the finished ground
export function heightAt(x: number, z: number): number {
  let h = naturalHeight(x, z) + plateau(x, z);
  if (x > 0 && x < 1300 && z < -150 && z > -1000) {
    h = houseShape(h, x, z);
    // the road: a level bench 4 m each side of the centre line, graded into the slope over 26 m
    const r = roadNear(x, z);
    if (r) {
      const w = 1 - sstep(4.5, 30, r.d);
      h += (r.y - 0.08 - h) * w;
    }
  }
  return h;
}

/** Highest obstacle (ground or building) for the flight planner. Buildings register their footprints. */
const OBSTACLES: Array<{ x0: number; z0: number; x1: number; z1: number; top: number }> = [];
export function registerObstacle(x0: number, z0: number, x1: number, z1: number, top: number): void {
  OBSTACLES.push({ x0: Math.min(x0, x1), z0: Math.min(z0, z1), x1: Math.max(x0, x1), z1: Math.max(z0, z1), top });
}
export function clearanceAt(x: number, z: number): number {
  let h = heightAt(x, z);
  for (const o of OBSTACLES) if (x >= o.x0 - 30 && x <= o.x1 + 30 && z >= o.z0 - 30 && z <= o.z1 + 30) h = Math.max(h, o.top);
  return h;
}
