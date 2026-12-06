import { type Group, type Material, type Mesh, type MeshStandardMaterial } from 'three';
import { Builder } from '../architecture/kit';
import type { MaterialKey, MaterialLibrary } from '../materials/library';
import { hash2 } from '../materials/textures';
import { DOWNTOWN } from '../city/masterplan';

/**
 * THE MIDDLE GROUND — the ordinary city between the districts (Phase 1.2).
 *
 * Quiet low-rise blocks (12–24 m within a kilometre of the boulevard, rising toward downtown) on an 84 m
 * street grid, so the foreground architecture stands in open space, the middle distance has the grain of a
 * real city, and the towers rise beyond it. Façades are the library's interior-mapped materials: after dusk
 * the fabric is a field of lit rooms, not a pattern.
 * Kept clear: the boulevard corridor and its project parcels, the museum, the Meridian Court plateau,
 * downtown itself and the eastern hills.
 */

const PITCH = 84;

function clearOf(x: number, z: number, r: number): boolean {
  const hit = (x0: number, z0: number, x1: number, z1: number) => x + r > x0 && x - r < x1 && z + r > z0 && z - r < z1;
  if (hit(-340, -1340, 230, 330)) return false; // boulevard, parcels, court, museum
  if (hit(DOWNTOWN.x0 - 60, DOWNTOWN.z1 - 60, DOWNTOWN.x1 + 60, DOWNTOWN.z0 + 60)) return false;
  if (x > 200) return false; // the hills
  return true;
}

function envelope(x: number, z: number): number {
  const toDowntown = Math.hypot(x - -650, Math.max(0, z - DOWNTOWN.z0));
  const near = Math.max(0, 1 - toDowntown / 1100);
  const south = z > 400 ? 0.8 : 1;
  return (13 + 11 * Math.max(0, 1 - Math.hypot(x, z + 500) / 1600) + near * 26) * south;
}

export function buildFabric(lib: MaterialLibrary): Group {
  const b = new Builder(lib);
  const low: MaterialKey[] = ['facadePunched', 'facadeResidential', 'facadePunched', 'facadeGrid', 'facadeResidential'];
  const high: MaterialKey[] = ['glassCurtain', 'glassBronze', 'facadeGrid', 'facadePunched'];
  for (let ix = -18; ix <= 3; ix++)
    for (let iz = -27; iz <= 11; iz++) {
      const bx = ix * PITCH + PITCH / 2;
      const bz = iz * PITCH;
      if (!clearOf(bx, bz, PITCH / 2)) continue;
      const h0 = envelope(bx, bz);
      // each block: one to three buildings, some leaving a courtyard or a small park
      const split = hash2(ix, iz, 3);
      const parts: Array<[number, number, number, number]> =
        split < 0.25
          ? [[0, 0, 64, 64]]
          : split < 0.6
            ? [
                [-16, 0, 30, 64],
                [17, 0, 28, 64],
              ]
            : split < 0.85
              ? [
                  [0, -17, 64, 28],
                  [-17, 15, 28, 32],
                  [17, 15, 28, 30],
                ]
              : [[-18, -18, 26, 26]];
      parts.forEach(([ox, oz, w, d], k) => {
        const r = hash2(ix * 7 + k, iz * 3 - k, 11);
        const h = Math.max(9.6, Math.round((h0 * (0.6 + r * 0.8)) / 3.4) * 3.4);
        const tall = h > 34;
        const pal = tall ? high : low;
        const fac = pal[Math.floor(hash2(ix, iz + k, 17) * pal.length)];
        const x = bx + ox;
        const z = bz + oz;
        // glazed ground floor, façade above, roof parapet; taller blocks set back at the top
        b.box('glassClear', w - 1.6, 4.6, d - 1.6, { x, z });
        b.box(fac, w, h - 4.6, d, { x, y: 4.6, z });
        // roofs: gravel or dark membrane inside a thin concrete parapet (seen from the hills, the city is
        // a dark grain of roofs and lit windows, not a field of white slabs), with rooftop plant
        const roof: MaterialKey = hash2(ix + k, iz, 29) < 0.3 ? 'gravel' : 'basalt';
        b.box(roof, w - 0.6, 0.6, d - 0.6, { x, y: h, z });
        // (Phase 1.3) dark parapets and plant: from the hills and the opening's wide view the white copings
        // drew every block as a bright outline
        b.box('basalt', w + 0.3, 1.0, 0.5, { x, y: h, z: z - d / 2 });
        b.box('basalt', w + 0.3, 1.0, 0.5, { x, y: h, z: z + d / 2 });
        b.box('basalt', 0.5, 1.0, d + 0.3, { x: x - w / 2, y: h, z });
        b.box('basalt', 0.5, 1.0, d + 0.3, { x: x + w / 2, y: h, z });
        const plant = 1 + Math.floor(hash2(ix, iz - k, 31) * 3);
        for (let u = 0; u < plant; u++) {
          const px = x + (hash2(ix + u, iz + k, 37) - 0.5) * (w - 12);
          const pz = z + (hash2(ix - u, iz + k, 41) - 0.5) * (d - 12);
          b.box('steelDark', 3 + hash2(u, ix, 43) * 5, 2 + hash2(u, iz, 47) * 2.2, 3 + hash2(iz, u, 53) * 4, { x: px, y: h + 0.6, z: pz });
        }
        if (tall && r > 0.5) {
          b.box(fac, w - 10, 7, d - 10, { x, y: h + 0.6, z });
          b.box('basalt', w - 9.7, 0.8, d - 9.7, { x, y: h + 7.6, z });
        }
      });
    }
  const g = b.build('fabric', { cast: false, receive: true });
  for (const m of g.children) m.frustumCulled = false;
  // (Phase 1.3) the ordinary city is quieter than the architecture: the same materials, a third darker and a
  // little warmer, so the middle ground reads as a grain of buildings and lit rooms rather than pale boxes
  const quiet = new Map<Material, Material>();
  for (const o of g.children) {
    const mesh = o as Mesh;
    const src = mesh.material as MeshStandardMaterial;
    if (!src?.isMeshStandardMaterial || src.transparent) continue;
    let m = quiet.get(src);
    if (!m) {
      const c = src.clone();
      c.onBeforeCompile = src.onBeforeCompile;
      const key = src.customProgramCacheKey();
      c.customProgramCacheKey = () => key;
      c.color.multiplyScalar(0.62);
      c.color.r *= 1.04;
      c.color.b *= 0.94;
      lib.bindLike(c, src);
      c.name = `${src.name}+quiet`;
      quiet.set(src, c);
      m = c;
    }
    mesh.material = m;
  }
  return g;
}
