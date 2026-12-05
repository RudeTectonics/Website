import {
  BufferGeometry,
  Color,
  CylinderGeometry,
  IcosahedronGeometry,
  InstancedMesh,
  Matrix4,
  MeshStandardMaterial,
  Quaternion,
  Vector3,
  type Scene,
} from 'three';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import { mulberry32 } from '../core/math';
import type { TreeKind } from '../architecture/registry';

/**
 * Sculptural landscape: canopy trees (plane-tree character) and columnar cypress.
 * Foliage uses softened, cluster-radial normals so canopies read as volumes of leaves,
 * and sways in a vertex-shader wind proportional to height.
 */

export interface TreeSpot {
  x: number;
  y: number;
  z: number;
  s: number;
  kind: TreeKind;
}

const windUniform = { value: 0 };

const NOISE = /* glsl */ `
  float lh3(vec3 p){ p = fract(p * 0.3183099 + 0.1); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
  float lnoise(vec3 x){ vec3 i = floor(x); vec3 f = fract(x); f = f * f * (3.0 - 2.0 * f);
    return mix(mix(mix(lh3(i), lh3(i + vec3(1,0,0)), f.x), mix(lh3(i + vec3(0,1,0)), lh3(i + vec3(1,1,0)), f.x), f.y),
               mix(mix(lh3(i + vec3(0,0,1)), lh3(i + vec3(1,0,1)), f.x), mix(lh3(i + vec3(0,1,1)), lh3(i + vec3(1,1,1)), f.x), f.y), f.z); }`;

/**
 * Foliage shader: wind sway proportional to height, leaf-scale colour variation, perturbed
 * normals for sparkle, and a noise-driven breakup of the silhouette so crowns read as leaves.
 */
function foliage(mat: MeshStandardMaterial, amount: number, leafScale: number) {
  mat.onBeforeCompile = (sh) => {
    sh.uniforms.windTime = windUniform;
    sh.vertexShader = sh.vertexShader
      .replace('#include <common>', '#include <common>\nuniform float windTime;\nvarying vec3 vLeaf;')
      .replace(
        '#include <begin_vertex>',
        `#include <begin_vertex>
        #ifdef USE_INSTANCING
          vec3 ip = vec3(instanceMatrix[3][0], instanceMatrix[3][1], instanceMatrix[3][2]);
        #else
          vec3 ip = vec3(0.0);
        #endif
        vLeaf = position * ${leafScale.toFixed(2)} + ip * 0.173;
        float hgt = max(position.y - 2.0, 0.0);
        float ph = ip.x * 0.13 + ip.z * 0.11;
        float gust = sin(windTime * 0.7 + ph) * 0.6 + sin(windTime * 1.9 + ph * 2.3) * 0.25;
        transformed.x += gust * hgt * ${amount.toFixed(4)};
        transformed.z += cos(windTime * 0.9 + ph) * hgt * ${(amount * 0.5).toFixed(4)};`,
      );
    sh.fragmentShader = sh.fragmentShader
      .replace('#include <common>', `#include <common>\nvarying vec3 vLeaf;\n${NOISE}`)
      .replace(
        '#include <map_fragment>',
        `#include <map_fragment>
        float leaf = lnoise(vLeaf) * 0.62 + lnoise(vLeaf * 2.7 + 3.1) * 0.38;
        float rim = 1.0 - abs(dot(normalize(vNormal), normalize(vViewPosition)));
        if (leaf < 0.2 + rim * 0.26) discard;
        diffuseColor.rgb *= 0.5 + leaf * 0.95;`,
      )
      .replace('#include <normal_fragment_maps>', '#include <normal_fragment_maps>\nnormal = normalize(normal + (vec3(lnoise(vLeaf * 4.0), lnoise(vLeaf * 4.0 + 7.0), lnoise(vLeaf * 4.0 + 13.0)) - 0.5) * 0.9);');
  };
}

/** displaced icosphere with radial normals → soft leafy cluster */
function cluster(r: number, cx: number, cy: number, cz: number, sy: number, seed: number, detail = 2): BufferGeometry {
  const g = new IcosahedronGeometry(r, detail);
  const rnd = mulberry32(seed);
  const pos = g.getAttribute('position');
  const nor = g.getAttribute('normal');
  const offs = Array.from({ length: 5 }, () => [rnd() * 6, rnd() * 6, rnd() * 6]);
  for (let i = 0; i < pos.count; i++) {
    const v = new Vector3(pos.getX(i), pos.getY(i), pos.getZ(i));
    const n = v.clone().normalize();
    let d = 0;
    for (const [a, b, c] of offs) d += Math.sin(n.x * 3.1 + a) * Math.sin(n.y * 2.7 + b) * Math.sin(n.z * 3.3 + c);
    v.multiplyScalar(1 + d * 0.14); // a function of direction only, so shared vertices never crack
    v.y *= sy;
    pos.setXYZ(i, v.x + cx, v.y + cy, v.z + cz);
    const sn = new Vector3(n.x, n.y * 0.8 + 0.2, n.z).normalize();
    nor.setXYZ(i, sn.x, sn.y, sn.z);
  }
  g.deleteAttribute('uv');
  return g.index ? g.toNonIndexed() : g;
}

function canopyGeometry(): { foliage: BufferGeometry; trunk: BufferGeometry } {
  const rnd = mulberry32(31);
  const parts: BufferGeometry[] = [cluster(2.9, 0, 9.6, 0, 0.72, 1)];
  for (let i = 0; i < 13; i++) {
    const a = (i / 13) * Math.PI * 2 + rnd() * 0.4;
    const r = 2.2 + rnd() * 1.6;
    const y = 8.0 + rnd() * 3.2 - (r - 2.2) * 0.5;
    parts.push(cluster(1.3 + rnd() * 0.9, Math.cos(a) * r, y, Math.sin(a) * r, 0.78, 10 + i, 1));
  }
  const foliage = mergeGeometries(parts)!;
  const trunk = new CylinderGeometry(0.16, 0.3, 8, 8);
  trunk.translate(0, 4, 0);
  const limbs: BufferGeometry[] = [trunk.toNonIndexed()];
  for (let i = 0; i < 4; i++) {
    const l = new CylinderGeometry(0.06, 0.13, 3.4, 6);
    l.rotateZ(0.55 + rnd() * 0.3);
    l.rotateY((i / 4) * Math.PI * 2 + rnd());
    l.translate(0, 7.2 + rnd() * 0.8, 0);
    limbs.push(l.toNonIndexed());
  }
  limbs.forEach((g) => g.deleteAttribute('uv'));
  return { foliage, trunk: mergeGeometries(limbs)! };
}

function cypressGeometry(): { foliage: BufferGeometry; trunk: BufferGeometry } {
  const rnd = mulberry32(57);
  const parts: BufferGeometry[] = [cluster(1.15, 0, 5.2, 0, 3.6, 11, 2)];
  for (let i = 0; i < 9; i++) {
    const y = 1.8 + i * 0.95;
    const taper = 1 - i / 11;
    const a = rnd() * Math.PI * 2;
    parts.push(cluster((0.55 + rnd() * 0.25) * taper + 0.2, Math.cos(a) * 0.45 * taper, y, Math.sin(a) * 0.45 * taper, 1.7, 40 + i, 1));
  }
  const foliage = mergeGeometries(parts)!;
  const trunk = new CylinderGeometry(0.1, 0.16, 1.6, 6);
  trunk.translate(0, 0.8, 0);
  trunk.deleteAttribute('uv');
  return { foliage, trunk: trunk.toNonIndexed() };
}

export class Landscape {
  private meshes: InstancedMesh[] = [];

  constructor(scene: Scene, spots: TreeSpot[], density: number) {
    const rnd = mulberry32(77);
    const keep = spots.filter(() => rnd() < density + 0.0001);
    const foliageMat = new MeshStandardMaterial({ color: new Color(0.085, 0.1, 0.05), roughness: 0.82, metalness: 0 });
    const cypressMat = new MeshStandardMaterial({ color: new Color(0.05, 0.068, 0.04), roughness: 0.88, metalness: 0 });
    const barkMat = new MeshStandardMaterial({ color: new Color(0.1, 0.085, 0.07), roughness: 0.95 });
    foliage(foliageMat, 0.012, 1.25);
    foliage(cypressMat, 0.008, 2.2);
    const kinds: Record<TreeKind, { geo: ReturnType<typeof canopyGeometry>; mat: MeshStandardMaterial }> = {
      canopy: { geo: canopyGeometry(), mat: foliageMat },
      cypress: { geo: cypressGeometry(), mat: cypressMat },
    };
    const m = new Matrix4();
    const q = new Quaternion();
    const up = new Vector3(0, 1, 0);
    const col = new Color();
    for (const kind of Object.keys(kinds) as TreeKind[]) {
      const list = keep.filter((s) => s.kind === kind);
      if (!list.length) continue;
      const { geo, mat } = kinds[kind];
      const fol = new InstancedMesh(geo.foliage, mat, list.length);
      const tr = new InstancedMesh(geo.trunk, barkMat, list.length);
      list.forEach((s, i) => {
        q.setFromAxisAngle(up, rnd() * Math.PI * 2);
        const sc = s.s * (0.88 + rnd() * 0.24);
        m.compose(new Vector3(s.x, s.y, s.z), q, new Vector3(sc, sc * (0.92 + rnd() * 0.16), sc));
        fol.setMatrixAt(i, m);
        tr.setMatrixAt(i, m);
        const v = 0.85 + rnd() * 0.3;
        fol.setColorAt(i, col.setRGB(v, v * (0.96 + rnd() * 0.08), v * 0.92));
      });
      for (const mesh of [fol, tr]) {
        mesh.castShadow = true;
        mesh.receiveShadow = true;
        mesh.computeBoundingSphere();
        scene.add(mesh);
        this.meshes.push(mesh);
      }
    }
  }

  update(time: number): void {
    windUniform.value = time;
  }
}

