import { BufferAttribute, Group, Matrix3, Matrix4, Mesh, type BufferGeometry, type Material, type Object3D } from 'three';
import { GLTFLoader, type GLTF } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js';
import { worldUV } from '../materials/uv';
import type { RoleMaterials } from './materials';

/**
 * GLB assets from the Blender pipeline (tools/blender, Meshopt-compressed by gltf-transform).
 *
 * Conventions (ARCHITECTURAL_MODELING_STANDARD §4, pxkit.py): metres; principal façade on local +Z; origin
 * at the footprint centre at ground level; materials named PX_<role>; baked AO in COLOR_0.
 * On load every PX_ material is replaced by the city's role material, UVs are recomputed in object metres
 * (the projection the shaders use), and the baked AO is moved to a single float attribute.
 */
const loader = new GLTFLoader();
loader.setMeshoptDecoder(MeshoptDecoder);
const cache = new Map<string, Promise<GLTF>>();

export function loadGLTF(url: string): Promise<GLTF> {
  let p = cache.get(url);
  if (!p) {
    p = loader.loadAsync(url).then((g) => {
      dequantize(g);
      return g;
    });
    cache.set(url, p);
  }
  return p;
}

/**
 * Meshopt quantisation stores positions as normalised integers in a unit box and puts the metres scale and
 * offset on the node. Everything here that works in object space (box-projected UVs, the facade and macro
 * shader layers, wind) needs metres, so bake each mesh node's local transform into float positions and
 * normals once, at load, and give the node an identity transform. Shared geometries are converted once.
 */
function dequantize(gltf: GLTF): void {
  const done = new Set<BufferGeometry>();
  const m4 = new Matrix4();
  const n3 = new Matrix3();
  gltf.scene.traverse((o) => {
    const m = o as Mesh;
    if (!m.isMesh) return;
    const g = m.geometry;
    m.updateMatrix();
    if (done.has(g)) {
      // another node shares this (already converted) geometry: keep its placement relative to the first
      const dq = g.userData.pxDequant as Matrix4 | undefined;
      if (dq) {
        m.matrix.multiply(dq.clone().invert());
        m.matrix.decompose(m.position, m.quaternion, m.scale);
      }
      return;
    }
    done.add(g);
    for (const name of ['position', 'normal']) {
      const a = g.getAttribute(name) as BufferAttribute | undefined;
      if (!a || (a.array instanceof Float32Array && !a.normalized)) continue;
      const f = new Float32Array(a.count * a.itemSize);
      for (let i = 0; i < a.count; i++) for (let k = 0; k < a.itemSize; k++) f[i * a.itemSize + k] = a.getComponent(i, k);
      g.setAttribute(name, new BufferAttribute(f, a.itemSize));
    }
    if (!m.matrix.equals(m4.identity())) {
      g.userData.pxDequant = m.matrix.clone();
      // positions by the full matrix; normals by its normal matrix (non-uniform quantisation scales)
      const pos = g.getAttribute('position');
      pos.applyMatrix4(m.matrix);
      const nor = g.getAttribute('normal');
      if (nor) {
        n3.getNormalMatrix(m.matrix);
        nor.applyNormalMatrix(n3);
        for (let i = 0; i < nor.count; i++) {
          const x = nor.getX(i), y = nor.getY(i), z = nor.getZ(i);
          const l = Math.hypot(x, y, z) || 1;
          nor.setXYZ(i, x / l, y / l, z / l);
        }
      }
      g.computeBoundingBox();
      g.computeBoundingSphere();
      m.position.set(0, 0, 0);
      m.quaternion.identity();
      m.scale.set(1, 1, 1);
      m.updateMatrix();
    }
  });
  gltf.scene.updateMatrixWorld(true);
}

/** role of a glTF material: PX_concrete_cast(.001) → concrete_cast */
export function roleOf(m: Material | null | undefined): string | null {
  const n = m?.name ?? '';
  const r = /^PX_([a-z_]+?)(?:\.\d+)?$/.exec(n);
  return r ? r[1] : null;
}

function prepareGeometry(g: BufferGeometry, keepUV: boolean): boolean {
  if (g.userData.pxPrepared) return !!g.getAttribute('pxao');
  const col = g.getAttribute('color');
  let ao = false;
  if (col) {
    const a = new Float32Array(col.count);
    for (let i = 0; i < col.count; i++) a[i] = col.getX(i);
    g.setAttribute('pxao', new BufferAttribute(a, 1));
    g.deleteAttribute('color');
    ao = true;
  }
  if (!keepUV && g.getAttribute('normal')) worldUV(g);
  g.userData.pxPrepared = true;
  return ao;
}

/**
 * Instantiate a loaded asset with city materials. Shared geometry; materials resolved per role.
 * `keepUV` keeps the asset's own UVs (vegetation atlases).
 */
export function instantiate(gltf: GLTF, roles: RoleMaterials, opts: { cast?: boolean; receive?: boolean; keepUV?: boolean } = {}): Group {
  const root = gltf.scene.clone(true);
  const out = new Group();
  out.add(root);
  root.traverse((o: Object3D) => {
    const m = o as Mesh;
    if (!m.isMesh) return;
    const ao = prepareGeometry(m.geometry, !!opts.keepUV);
    const mats = Array.isArray(m.material) ? m.material : [m.material];
    const resolved = mats.map((mm) => {
      const role = roleOf(mm);
      if (!role) return mm;
      const base = roles.get(role);
      return ao ? roles.withAO(base) : base;
    });
    m.material = Array.isArray(m.material) ? resolved : resolved[0];
    m.castShadow = opts.cast ?? true;
    m.receiveShadow = opts.receive ?? true;
    m.userData.role = roleOf(mats[0]);
  });
  return out;
}

/** Bounding height of an asset (for labels and flight clearance). */
export function topOf(obj: Object3D): number {
  let top = 0;
  obj.updateMatrixWorld(true);
  obj.traverse((o) => {
    const m = o as Mesh;
    if (!m.isMesh) return;
    m.geometry.computeBoundingBox();
    const bb = m.geometry.boundingBox!.clone().applyMatrix4(m.matrixWorld);
    top = Math.max(top, bb.max.y);
  });
  return top;
}
