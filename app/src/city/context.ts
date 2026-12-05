import {
  BoxGeometry,
  Group,
  BufferAttribute,
  BufferGeometry,
  Color,
  InstancedMesh,
  Matrix4,
  Mesh,
  MeshStandardMaterial,
  Vector3,
  type Scene,
} from 'three';
import { Builder } from '../architecture/kit';
import { hash2 } from '../materials/textures';
import { mulberry32, smoothstep } from '../core/math';
import type { MaterialLibrary, MaterialKey } from '../materials/library';

/**
 * Urban context: the quiet fabric behind the boulevard (designed by envelope, not chance),
 * the distant metropolis, and the mountains to the north.
 */

/** Height envelope of the fabric (m) — the skyline rises around the Skyline chapter. */
function envelope(x: number, z: number): number {
  const ax = Math.abs(x);
  const sky = smoothstep(-40, -120, z) * smoothstep(-420, -300, z);
  const civic = smoothstep(-300, -360, z) * smoothstep(-760, -680, z);
  const south = smoothstep(80, -40, z);
  const falloff = smoothstep(520, 160, ax);
  return (sky * 130 + civic * 34 + south * 26 + 14) * (0.45 + 0.55 * falloff);
}

export function buildFabric(lib: MaterialLibrary, isFree: (x: number, z: number, w: number, d: number) => boolean): Group {
  const b = new Builder(lib);
  const pitch = 72;
  const facades: MaterialKey[] = ['glassCurtain', 'facadePunched', 'glassBronze', 'facadeGrid', 'facadeResidential'];
  for (const side of [-1, 1]) {
    for (let ix = 0; ix < 6; ix++) {
      for (let iz = 0; iz < 12; iz++) {
        const x = side * (102 + ix * pitch);
        const z = 40 - iz * pitch;
        const w = 48 - (hash2(ix, iz, side + 3) > 0.5 ? 12 : 0);
        const d = 48;
        if (!isFree(x, z, w, d)) continue;
        const h0 = envelope(x, z);
        if (h0 < 12) continue;
        const h = Math.max(12, Math.round((h0 * (0.6 + hash2(ix, iz, side) * 0.7)) / 3.6) * 3.6);
        const f = facades[Math.floor(hash2(ix, iz, side + 9) * facades.length)];
        const tall = h > 60;
        const fac: MaterialKey = tall ? (f === 'facadeResidential' ? 'glassCurtain' : f) : f;
        b.box('glassClear', w - 2, 5.4, d - 2, { x, z });
        b.box(fac, w, h - 5.4, d, { x, y: 5.4, z });
        if (tall && hash2(ix, iz, 5) > 0.4) b.box(fac, w - 12, h * 0.25, d - 12, { x, y: h, z });
        b.box('concreteSmooth', w + 0.4, 1.2, d + 0.4, { x, y: h, z });
      }
    }
  }
  return b.build('fabric');
}

/** Distant metropolis — instanced volumes with procedural night windows, softened by haze. */
export function buildMetropolis(scene: Scene): MeshStandardMaterial {
  const rnd = mulberry32(99);
  const geo = new BoxGeometry(1, 1, 1);
  geo.translate(0, 0.5, 0);
  const mat = new MeshStandardMaterial({ color: new Color(0.2, 0.21, 0.22), roughness: 0.6, metalness: 0.2, emissive: new Color(1.0, 0.76, 0.52), emissiveIntensity: 0 });
  mat.onBeforeCompile = (sh) => {
    sh.vertexShader = sh.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vWp;')
      .replace('#include <worldpos_vertex>', '#include <worldpos_vertex>\nvWp = (modelMatrix * instanceMatrix * vec4(transformed,1.0)).xyz;');
    sh.fragmentShader = sh.fragmentShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vWp;\nfloat hh(vec2 p){ return fract(sin(dot(p, vec2(127.1,311.7)))*43758.5453); }')
      .replace(
        '#include <emissivemap_fragment>',
        `vec2 cell = floor(vec2(vWp.x + vWp.z, vWp.y) / vec2(3.0, 3.6));
         vec2 f = fract(vec2(vWp.x + vWp.z, vWp.y) / vec2(3.0, 3.6));
         float win = step(0.18, f.x) * step(f.x, 0.82) * step(0.25, f.y) * step(f.y, 0.85);
         float on = step(0.55, hh(cell));
         totalEmissiveRadiance *= win * on * (0.6 + 0.8 * hh(cell + 7.0)) * step(4.0, vWp.y);`,
      );
  };
  const count = 900;
  const im = new InstancedMesh(geo, mat, count);
  const m = new Matrix4();
  let n = 0;
  for (let i = 0; i < count * 3 && n < count; i++) {
    const a = rnd() * Math.PI * 2;
    const r = 700 + Math.pow(rnd(), 0.7) * 2600;
    const x = Math.cos(a) * r;
    const z = -520 + Math.sin(a) * r;
    // keep the sky behind the museum open (north sector), keep the boulevard corridor clear
    const north = Math.sin(a) < -0.55 && Math.abs(Math.cos(a)) < 0.8;
    if (north && rnd() < 0.92) continue;
    if (Math.abs(x) < 520 && z > -1300 && z < 300) continue;
    const southBias = smoothstep(-200, 1600, z);
    const h = 18 + Math.pow(rnd(), 2.2) * (60 + 180 * southBias);
    const w = 22 + rnd() * 34;
    m.makeRotationY((Math.floor(rnd() * 4) * Math.PI) / 2 + (rnd() - 0.5) * 0.1).scale(new Vector3(w, h, w * (0.6 + rnd() * 0.8)));
    m.setPosition(x, 0, z);
    im.setMatrixAt(n++, m);
  }
  im.count = n;
  im.receiveShadow = false;
  im.castShadow = false;
  im.computeBoundingSphere();
  scene.add(im);
  return mat;
}

/** Mountains to the north and east, layered in aerial perspective. */
export function buildMountains(scene: Scene): void {
  const segs = 320;
  const rings = [5200, 6400, 8200];
  const pos: number[] = [];
  const idx: number[] = [];
  const rnd = mulberry32(5);
  const ph = Array.from({ length: 6 }, () => rnd() * 10);
  const ridge = (a: number, k: number) => {
    let h = 0;
    h += Math.sin(a * 3 + ph[0] + k) * 0.35 + Math.sin(a * 7 + ph[1]) * 0.22 + Math.sin(a * 17 + ph[2] + k * 2) * 0.12 + Math.sin(a * 41 + ph[3]) * 0.05;
    const northness = Math.max(0, -Math.sin(a)); // a: angle in the x/z plane; north = −z
    return Math.max(0, (0.35 + h * 0.5) * (260 + 1100 * Math.pow(northness, 1.4)));
  };
  rings.forEach((r, k) => {
    const base = pos.length / 3;
    for (let i = 0; i <= segs; i++) {
      const a = (i / segs) * Math.PI * 2;
      const x = Math.cos(a) * r;
      const z = -520 + Math.sin(a) * r;
      pos.push(x, -20, z, x, ridge(a, k) * (1 - k * 0.12) + 20, z);
    }
    for (let i = 0; i < segs; i++) {
      const a = base + i * 2;
      idx.push(a, a + 2, a + 1, a + 1, a + 2, a + 3);
    }
  });
  const g = new BufferGeometry();
  g.setAttribute('position', new BufferAttribute(new Float32Array(pos), 3));
  g.setIndex(idx);
  g.computeVertexNormals();
  const mat = new MeshStandardMaterial({ color: new Color(0.13, 0.13, 0.125), roughness: 1, side: 2 });
  const mesh = new Mesh(g, mat);
  mesh.frustumCulled = false;
  scene.add(mesh);
}
