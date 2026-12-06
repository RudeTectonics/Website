import {
  DoubleSide,
  FloatType,
  NearestFilter,
  PerspectiveCamera,
  RGBAFormat,
  Scene,
  ShaderMaterial,
  WebGLRenderTarget,
  type Object3D,
  type WebGLRenderer,
} from 'three';
import { mulberry32 } from '../core/math';

/**
 * The city's lines as seen from one viewpoint (Phase 1.3). The city is rendered once into a float target that
 * stores each pixel's world position; silhouettes (depth discontinuities) and creases (normal changes, the
 * normals rebuilt from neighbouring positions) are then found on the CPU, and a deterministic sample of those
 * edge pixels becomes the particles' city homes. The particles therefore draw exactly the architecture,
 * terrain ridges and skyline the visitor is about to see, from the camera they will see it from.
 */

const VERT = /* glsl */ `
varying vec3 vW;
void main(){
  vec4 p = vec4(position, 1.0);
  #ifdef USE_INSTANCING
    p = instanceMatrix * p;
  #endif
  vec4 w = modelMatrix * p;
  vW = w.xyz;
  gl_Position = projectionMatrix * viewMatrix * w;
}`;
const FRAG = /* glsl */ `varying vec3 vW; void main(){ gl_FragColor = vec4(vW, 1.0); }`;

export interface EdgeCaptureOptions {
  width?: number;
  height?: number;
  /** relative depth jump that counts as a silhouette */
  silhouette?: number;
  /** angle between neighbouring normals that counts as a crease (degrees) */
  crease?: number;
  /** objects hidden during the capture (vegetation, lines, particles) */
  hide?: Object3D[];
}

export function captureEdges(renderer: WebGLRenderer, root: Object3D, camera: PerspectiveCamera, count: number, o: EdgeCaptureOptions = {}): Float32Array {
  const W = o.width ?? 640;
  const H = o.height ?? Math.round(W / camera.aspect);
  const rt = new WebGLRenderTarget(W, H, { type: FloatType, format: RGBAFormat, minFilter: NearestFilter, magFilter: NearestFilter, depthBuffer: true });
  const mat = new ShaderMaterial({ vertexShader: VERT, fragmentShader: FRAG, side: DoubleSide });
  const scene = new Scene();
  const parent = root.parent;
  const hidden = (o.hide ?? []).filter((h) => h.visible);
  hidden.forEach((h) => (h.visible = false));
  scene.add(root);
  scene.overrideMaterial = mat;
  const prevTarget = renderer.getRenderTarget();
  const prevClear = renderer.getClearAlpha();
  renderer.setRenderTarget(rt);
  renderer.setClearColor(0x000000, 0);
  renderer.clear();
  renderer.render(scene, camera);
  const buf = new Float32Array(W * H * 4);
  renderer.readRenderTargetPixels(rt, 0, 0, W, H, buf);
  renderer.setRenderTarget(prevTarget);
  renderer.setClearAlpha(prevClear);
  parent?.add(root);
  hidden.forEach((h) => (h.visible = true));
  rt.dispose();
  mat.dispose();

  const silhouette = o.silhouette ?? 0.035;
  const creaseCos = Math.cos(((o.crease ?? 34) * Math.PI) / 180);
  const cx = camera.position.x;
  const cy = camera.position.y;
  const cz = camera.position.z;
  const dist = new Float32Array(W * H);
  for (let i = 0; i < W * H; i++) dist[i] = buf[i * 4 + 3] > 0.5 ? Math.hypot(buf[i * 4] - cx, buf[i * 4 + 1] - cy, buf[i * 4 + 2] - cz) : 0;
  // normals from neighbouring positions
  const nrm = new Float32Array(W * H * 3);
  for (let y = 0; y < H - 1; y++)
    for (let x = 0; x < W - 1; x++) {
      const i = y * W + x;
      if (!dist[i] || !dist[i + 1] || !dist[i + W]) continue;
      const ax = buf[(i + 1) * 4] - buf[i * 4], ay = buf[(i + 1) * 4 + 1] - buf[i * 4 + 1], az = buf[(i + 1) * 4 + 2] - buf[i * 4 + 2];
      const bx = buf[(i + W) * 4] - buf[i * 4], by = buf[(i + W) * 4 + 1] - buf[i * 4 + 1], bz = buf[(i + W) * 4 + 2] - buf[i * 4 + 2];
      let nx = ay * bz - az * by, ny = az * bx - ax * bz, nz = ax * by - ay * bx;
      const l = Math.hypot(nx, ny, nz) || 1;
      nx /= l; ny /= l; nz /= l;
      nrm.set([nx, ny, nz], i * 3);
    }
  const edges: number[] = [];
  const isEdge = (i: number, j: number): number => {
    const a = dist[i];
    const b = dist[j];
    if (!a && !b) return -1;
    if (!a || !b) return a ? i : j; // against the sky: the skyline and the ridges
    if (Math.abs(a - b) / Math.min(a, b) > silhouette) return a < b ? i : j;
    const dot = nrm[i * 3] * nrm[j * 3] + nrm[i * 3 + 1] * nrm[j * 3 + 1] + nrm[i * 3 + 2] * nrm[j * 3 + 2];
    // creases between two near-horizontal surfaces (ground, terrain facets) are not lines of the drawing
    if (dot < creaseCos && !(Math.abs(nrm[i * 3 + 1]) > 0.75 && Math.abs(nrm[j * 3 + 1]) > 0.75)) return i;
    return -1;
  };
  const mark = new Uint8Array(W * H);
  for (let y = 1; y < H - 2; y++)
    for (let x = 1; x < W - 2; x++) {
      const i = y * W + x;
      for (const j of [i + 1, i + W]) {
        const e = isEdge(i, j);
        if (e >= 0 && !mark[e]) {
          mark[e] = 1;
          edges.push(e);
        }
      }
    }
  // deterministic sample, with sub-pixel interpolation toward a neighbour on the same surface
  const out = new Float32Array(count * 3);
  if (!edges.length) return out;
  const rnd = mulberry32(2026);
  for (let k = 0; k < count; k++) {
    const i = edges[Math.floor(rnd() * edges.length)];
    const j = mark[i + 1] && dist[i + 1] ? i + 1 : mark[i + W] && dist[i + W] ? i + W : i;
    const t = rnd();
    for (let c = 0; c < 3; c++) out[k * 3 + c] = buf[i * 4 + c] * (1 - t) + buf[j * 4 + c] * t;
  }
  return out;
}
