/**
 * Handoff lab: the last frame of the opening film becomes the interactive camera with no jump.
 *
 * - The camera is the master-scene entrance camera (tools/master/entrance_camera.json): same position, heading,
 *   horizontal FOV and lens shift (an off-axis projection), so the live three.js view is geometrically the Cycles view.
 * - Until the visitor moves, the Cycles frame itself is shown (projected from the entrance camera). As the camera
 *   moves, the frame stays projected onto the surfaces it saw (a depth test against the per-pixel entrance distance)
 *   and its weight relaxes to the live real-time scene.
 * - Everything is preloaded before the film plays; control is given only at the handoff.
 *
 * Query parameters (for tests): ?test=handoff (skip the film, show the handoff frame), ?test=live (live scene only),
 * ?reduced (behave as prefers-reduced-motion).
 */
import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { HDRLoader } from 'three/examples/jsm/loaders/HDRLoader.js';
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js';
import H from './assets/handoff.json';

const URLS = {
  glb: new URL('./assets/master_plaza.glb', import.meta.url).href,
  photo: new URL('./assets/final_frame.jpg', import.meta.url).href,
  dist: new URL('./assets/entrance_distance.f16', import.meta.url).href,
  hdr: new URL('./assets/sky_1k.hdr', import.meta.url).href,
  film: new URL('./assets/poc.mp4', import.meta.url).href,
  grade: new URL('./assets/grade.json', import.meta.url).href,
};
const VEG_DIR = './models/vegetation/'; // the production app's optimised vegetation (app/public, served as publicDir)

const q = new URLSearchParams(location.search);
const TEST = q.get('test'); // 'handoff' | 'live' | null
const REDUCED = q.has('reduced') || matchMedia('(prefers-reduced-motion: reduce)').matches;
const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const canvas = $<HTMLCanvasElement>('gl');
const film = $<HTMLVideoElement>('film');
const still = $<HTMLImageElement>('still');
const loaderEl = $<HTMLDivElement>('loader');
const bar = loaderEl.querySelector('i') as HTMLElement;
const statusEl = $<HTMLParagraphElement>('status');
const skipBtn = $<HTMLButtonElement>('skip');
const playBtn = $<HTMLButtonElement>('play');
const hint = $<HTMLDivElement>('hint');
const DEG = Math.PI / 180;

declare global {
  interface Window { __handoff?: { state: string; error?: string; photoWeight?: number } }
}
window.__handoff = { state: 'loading' };

/* ------------------------------------------------------------------ camera with the master lens (shift, cover) */

class MasterCamera extends THREE.PerspectiveCamera {
  hfov!: number;
  shiftY!: number;
  frameAspect!: number;
  viewAspect!: number;
  constructor(c: typeof H.camera, viewAspect: number) {
    super(c.vfov_deg, c.aspect, c.near, c.far);
    this.hfov = c.hfov_deg * DEG;
    this.shiftY = c.shiftY;
    this.frameAspect = c.aspect;
    this.viewAspect = viewAspect;
    this.rotation.order = 'YXZ';
    this.updateProjectionMatrix();
  }
  /** Off-axis frustum of the master lens (Blender: sensor fit horizontal, shift in sensor widths), cropped to the
   *  window like CSS object-fit: cover, so the canvas, the film and the still share one framing. */
  updateProjectionMatrix() {
    if (this.hfov === undefined) return super.updateProjectionMatrix();
    const n = this.near;
    const hw = n * Math.tan(this.hfov / 2);
    const hh = hw / this.frameAspect;
    const oy = this.shiftY * 2 * hw;
    let l = -hw, r = hw, b = -hh + oy, t = hh + oy;
    const a = this.viewAspect;
    if (a > this.frameAspect) { const cy = (b + t) / 2, h2 = hw / a; b = cy - h2; t = cy + h2; }
    else { const w2 = hh * a; l = -w2; r = w2; }
    this.projectionMatrix.makePerspective(l, r, t, b, n, this.far);
    this.projectionMatrixInverse.copy(this.projectionMatrix).invert();
  }
}

/* ------------------------------------------------------------------ materials */

const TRIPLANAR_VS = /* glsl */ `
varying vec3 vWPos; varying vec3 vWNrm;
`;
const TRIPLANAR_FS = /* glsl */ `
varying vec3 vWPos; varying vec3 vWNrm;
uniform float uTile;
vec4 tri(sampler2D t) {
  vec3 bw = pow(abs(normalize(vWNrm)), vec3(4.0)); bw /= dot(bw, vec3(1.0));
  return texture2D(t, vWPos.zy / uTile) * bw.x + texture2D(t, vWPos.xz / uTile) * bw.y + texture2D(t, vWPos.xy / uTile) * bw.z;
}
`;

/** The Blender materials are box-projected in world space; do the same here instead of using the mesh UVs. */
function boxProject(m: THREE.MeshStandardMaterial, tile: number) {
  m.normalMap = null;
  for (const t of [m.map, m.roughnessMap]) if (t) { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = 8; }
  m.onBeforeCompile = (s) => {
    s.uniforms.uTile = { value: tile };
    s.vertexShader = TRIPLANAR_VS + s.vertexShader.replace('#include <worldpos_vertex>', `#include <worldpos_vertex>
      vWPos = (modelMatrix * vec4(transformed, 1.0)).xyz; vWNrm = mat3(modelMatrix) * objectNormal;`);
    s.fragmentShader = TRIPLANAR_FS + s.fragmentShader
      .replace('#include <map_fragment>', m.map ? 'diffuseColor *= tri(map);' : '')
      .replace('#include <roughnessmap_fragment>', m.roughnessMap
        ? 'float roughnessFactor = roughness * tri(roughnessMap).g;' : 'float roughnessFactor = roughness;');
  };
  m.customProgramCacheKey = () => `box${tile}${!!m.map}${!!m.roughnessMap}`;
  m.needsUpdate = true;
}

/** The distant city: dark facades with a sparse random pattern of lit windows (as the Blender city material). */
function cityWindows(m: THREE.MeshStandardMaterial) {
  m.onBeforeCompile = (s) => {
    s.vertexShader = TRIPLANAR_VS + s.vertexShader.replace('#include <worldpos_vertex>', `#include <worldpos_vertex>
      vWPos = (modelMatrix * vec4(transformed, 1.0)).xyz; vWNrm = mat3(modelMatrix) * objectNormal;`);
    s.fragmentShader = 'varying vec3 vWPos; varying vec3 vWNrm;\n' + s.fragmentShader.replace('#include <emissivemap_fragment>', `
      vec3 cell = floor(vec3(vWPos.x / 3.0, vWPos.y / 3.4, vWPos.z / 3.0));
      float hsh = fract(sin(dot(cell, vec3(12.9898, 78.233, 37.719))) * 43758.5453);
      float vertical = 1.0 - abs(normalize(vWNrm).y);
      totalEmissiveRadiance *= step(0.86, hsh) * step(0.5, vertical);`);
  };
  m.customProgramCacheKey = () => 'city';
  m.needsUpdate = true;
}

const TILE: Record<string, number> = { concrete_wall: 2.3, concrete_precast: 3.0, paving: 2.0, basalt: 2.3 };

/* ------------------------------------------------------------------ the composite: live scene + projected Cycles frame */

const COMPOSITE_FS = /* glsl */ `
uniform sampler2D tLive; uniform sampler2D tDepth; uniform sampler2D tPhoto; uniform sampler2D tDist; uniform sampler2D tGrade; uniform mat3 gradeM;
uniform mat4 projInv; uniform mat4 viewInv; uniform mat4 entranceVP;
uniform vec3 entrancePos; uniform vec3 camPos;
uniform float weight; uniform float poseLock; uniform vec3 hazeColor; uniform float hazeAmount; uniform float hazeDist;
varying vec2 vUv;
void main() {
  float z = texture2D(tDepth, vUv).x;
  vec4 v = projInv * vec4(vUv * 2.0 - 1.0, z * 2.0 - 1.0, 1.0);
  vec3 P = (viewInv * vec4(v.xyz / v.w, 1.0)).xyz;
  bool sky = z >= 0.999999;
  vec3 live = texture2D(tLive, vUv).rgb;
  // atmospheric haze from the true distance, as in the Cycles develop step (linear, before the view transform)
  if (!sky) { float f = (1.0 - exp(-distance(P, camPos) / hazeDist)) * hazeAmount; live = mix(live, hazeColor, f); }
  #ifdef TONE_MAPPING
  live = toneMapping(live);
  #endif
  vec3 outLive = clamp(linearToOutputTexel(vec4(live, 1.0)).rgb, 0.0, 1.0);
  // grade fitted once against the Cycles frame (tools/master/fit_grade.py): a luminance curve, applied as a ratio,
  // and a colour matrix; it stands in for the AgX "Medium High Contrast" look and the film's final grade
  float l = dot(outLive, vec3(0.2126, 0.7152, 0.0722));
  float l2 = texture2D(tGrade, vec2(l * (255.0 / 256.0) + 0.5 / 256.0, 0.5)).r;
  outLive = clamp(gradeM * (outLive * (l2 / max(l, 1e-3))), 0.0, 1.0);

  // where does this surface (or sky direction) sit in the entrance frame?
  vec4 c = sky ? entranceVP * vec4(normalize(P - camPos), 0.0) : entranceVP * vec4(P, 1.0);
  float a = 0.0;
  if (c.w > 0.0) {
    vec2 uv = c.xy / c.w * 0.5 + 0.5;
    if (all(greaterThanEqual(uv, vec2(0.0))) && all(lessThanEqual(uv, vec2(1.0)))) {
      float stored = texture2D(tDist, vec2(uv.x, 1.0 - uv.y)).r;   // rows stored top first
      float seen;
      if (sky) seen = stored == 0.0 ? 1.0 : 0.0;
      else { float d = distance(P, entrancePos); seen = (stored > 0.0 && abs(d - stored) < 0.03 * d + 0.25) ? 1.0 : 0.0; }
      // feather the frame's borders so newly revealed live view never meets the photograph at a hard seam
      vec2 e = smoothstep(vec2(0.0), vec2(0.1, 0.12), uv) * smoothstep(vec2(1.0), vec2(0.9, 0.88), uv);
      a = weight * mix(seen * e.x * e.y, 1.0, poseLock);
      vec3 photo = texture2D(tPhoto, uv).rgb;                       // already graded, display-referred
      gl_FragColor = vec4(mix(outLive, photo, a), 1.0);
      return;
    }
  }
  gl_FragColor = vec4(outLive, 1.0);
}`;

/* ------------------------------------------------------------------ loading */

async function fetchBin(url: string, onProgress: (f: number) => void): Promise<ArrayBuffer> {
  const r = await fetch(url);
  if (!r.ok || !r.body) throw new Error(`${url}: ${r.status}`);
  const total = Number(r.headers.get('content-length')) || 0;
  const reader = r.body.getReader();
  const chunks: Uint8Array[] = [];
  let got = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    chunks.push(value);
    got += value.length;
    if (total) onProgress(got / total);
  }
  const out = new Uint8Array(got);
  let o = 0;
  for (const c of chunks) { out.set(c, o); o += c.length; }
  onProgress(1);
  return out.buffer;
}

/** Rotate the equirect about the vertical axis by shifting columns, so that its sun lands on the master scene's sun
 *  azimuth (three.js equirect convention: u = atan(z, x) / 2pi + 0.5). Returns the shifted texture. */
function alignSky(tex: THREE.DataTexture, sunDir: THREE.Vector3) {
  const img = tex.image as { data: Float32Array; width: number; height: number };
  const { data, width: w, height: h } = img;
  let best = -1, bx = 0;
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const i = (y * w + x) * 4, l = data[i] + data[i + 1] + data[i + 2];
    if (l > best) { best = l; bx = x; }
  }
  const uSrc = (bx + 0.5) / w;
  const uDst = Math.atan2(sunDir.z, sunDir.x) / (2 * Math.PI) + 0.5;
  const shift = Math.round((uDst - uSrc) * w);
  const out = new Float32Array(data.length);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const xs = (((x - shift) % w) + w) % w;
    out.set(data.subarray((y * w + xs) * 4, (y * w + xs) * 4 + 4), (y * w + x) * 4);
  }
  img.data = out;
  tex.needsUpdate = true;
  return tex;
}

/* ------------------------------------------------------------------ main */

function fallback(reason: string) {
  console.warn('[handoff] fallback:', reason);
  window.__handoff = { state: 'fallback', error: reason };
  still.src = URLS.photo;
  still.hidden = false;
  film.hidden = true;
  skipBtn.hidden = true;
  loaderEl.style.opacity = '0';
  setTimeout(() => (loaderEl.hidden = true), 800);
}

async function main() {
  let renderer: THREE.WebGLRenderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas, antialias: false, powerPreference: 'high-performance' });
  } catch (e) {
    return fallback('WebGL unavailable');
  }
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.toneMapping = THREE.AgXToneMapping;
  renderer.toneMappingExposure = Math.pow(2, -0.475);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;

  const scene = new THREE.Scene();
  const cam = new MasterCamera(H.camera, innerWidth / innerHeight);
  const E = new THREE.Vector3(...(H.camera.position as [number, number, number]));
  cam.position.copy(E);
  cam.rotation.set(H.camera.pitch_deg * DEG, -H.camera.heading_deg * DEG, 0);
  const entrance = new MasterCamera(H.camera, H.camera.aspect);
  entrance.position.copy(E);
  entrance.rotation.copy(cam.rotation);
  entrance.updateMatrixWorld(true);
  const entranceVP = new THREE.Matrix4().multiplyMatrices(entrance.projectionMatrix, entrance.matrixWorldInverse);

  // ---- preload everything (progress is weighted by rough size)
  const prog: Record<string, number> = {};
  const weights: Record<string, number> = { glb: 0.8, hdr: 1.1, dist: 1.8, photo: 0.3, veg: 3.9, film: 4 };
  const report = (k: string, f: number) => {
    prog[k] = f;
    let s = 0, t = 0;
    for (const [kk, w] of Object.entries(weights)) { s += (prog[kk] ?? 0) * w; t += w; }
    bar.style.width = `${(100 * s) / t}%`;
  };
  const gltf = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
  const vegIds = [...new Set(H.vegetation.map((v) => v.id))];

  const filmReady = (TEST || REDUCED) ? Promise.resolve() : new Promise<void>((res) => {
    film.addEventListener('canplaythrough', () => { report('film', 1); res(); }, { once: true });
    film.addEventListener('error', () => res(), { once: true });
    film.src = URLS.film;
    film.load();
  });
  if (TEST || REDUCED) report('film', 1);

  let plaza: THREE.Group, hdr: THREE.DataTexture, photo: THREE.Texture, distBuf: ArrayBuffer;
  const loaded: { grade?: { curve: number[]; matrix: number[][] } } = {};
  const vegScenes: Record<string, THREE.Group> = {};
  try {
    [plaza, hdr, photo, distBuf] = await Promise.all([
      gltf.loadAsync(URLS.glb, (e) => e.total && report('glb', e.loaded / e.total)).then((g) => (report('glb', 1), g.scene)),
      new HDRLoader().setDataType(THREE.FloatType).loadAsync(URLS.hdr, (e) => e.total && report('hdr', e.loaded / e.total))
        .then((t) => (report('hdr', 1), t)),
      new THREE.TextureLoader().loadAsync(URLS.photo).then((t) => (report('photo', 1), t)),
      fetchBin(URLS.dist, (f) => report('dist', f)),
      fetch(URLS.grade).then((r) => r.json()).then((g) => (loaded.grade = g), () => null),
      Promise.all(vegIds.map((id, i) => gltf.loadAsync(`${VEG_DIR}${id}${id.includes('tree') ? '_lod0' : ''}.glb`)
        .then((g) => { vegScenes[id] = g.scene; report('veg', (i + 1) / vegIds.length); }))),
      filmReady,
    ]);
  } catch (e) {
    return fallback(`asset load failed: ${(e as Error).message}`);
  }
  statusEl.textContent = 'Ready';

  // ---- sky and light: the same HDRI, turned so its sun sits at the master azimuth, plus the sun lamp
  const sunDir = new THREE.Vector3(...(H.sun.direction as [number, number, number])).normalize();
  alignSky(hdr, sunDir);
  hdr.mapping = THREE.EquirectangularReflectionMapping;
  scene.background = hdr;
  scene.backgroundIntensity = H.sun.hdri_strength;
  const pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromEquirectangular(hdr).texture;
  scene.environmentIntensity = H.sun.hdri_strength;
  const el = H.sun.lamp_elevation_deg * DEG;
  const lampDir = new THREE.Vector3(sunDir.x, 0, sunDir.z).normalize().multiplyScalar(Math.cos(el)).setY(Math.sin(el));
  const sun = new THREE.DirectionalLight(new THREE.Color(...(H.sun.lamp_color as [number, number, number])), H.sun.lamp_energy);
  const focus = new THREE.Vector3(0, 0, -55);
  sun.position.copy(focus).addScaledVector(lampDir, 400);
  sun.target.position.copy(focus);
  sun.castShadow = true;
  sun.shadow.mapSize.set(4096, 4096);
  Object.assign(sun.shadow.camera, { left: -120, right: 120, top: 120, bottom: -120, near: 1, far: 900 });
  sun.shadow.bias = -0.0004;
  sun.shadow.normalBias = 0.04;
  scene.add(sun, sun.target);

  // haze colour: the sky just above the horizon in the view direction (as the develop step measures it)
  const hazeColor = (() => {
    const { data, width: w, height: h } = hdr.image as { data: Float32Array; width: number; height: number };
    const dir = new THREE.Vector3(0, 0, -1).applyEuler(cam.rotation);
    const u = Math.atan2(dir.z, dir.x) / (2 * Math.PI) + 0.5;
    const v = 0.5 + 1.5 / 180; // 1.5 degrees above the horizon (HDR rows run top to bottom)
    const x0 = Math.floor(u * w), y = Math.floor((1 - v) * h);
    const c = new THREE.Vector3();
    for (let dx = -12; dx <= 12; dx++) {
      const i = (y * w + ((((x0 + dx) % w) + w) % w)) * 4;
      c.x += data[i]; c.y += data[i + 1]; c.z += data[i + 2];
    }
    return c.multiplyScalar(H.sun.hdri_strength / 25);
  })();

  // ---- architecture
  plaza.traverse((o) => {
    const m = o as THREE.Mesh;
    if (!m.isMesh) return;
    const mat = m.material as THREE.MeshStandardMaterial;
    const far = mat.name === 'city' || mat.name === 'ground_far';
    m.castShadow = !far;
    m.receiveShadow = !far;
    if (TILE[mat.name]) boxProject(mat, TILE[mat.name]);
    if (mat.name === 'concrete_wall') mat.color.setRGB(1.03, 0.99, 0.93); // the Cycles tint
    if (mat.name === 'city') cityWindows(mat);
    if (mat.name === 'glass') Object.assign(mat, { roughness: 0.02, metalness: 0 });
    // the shallow pool reads as a dark mirror in Cycles; a transmission pass over a 0.38 m basin only brightens it here
    if (mat.name === 'water') m.material = new THREE.MeshStandardMaterial({ name: 'water', color: 0x020304, roughness: 0.035, metalness: 0 });
  });
  scene.add(plaza);

  // ---- vegetation: the production app's optimised plants, placed exactly as in the master scene
  for (const v of H.vegetation) {
    const proto = vegScenes[v.id];
    if (!proto) continue;
    const o = proto.clone(true);
    o.position.set(...(v.position as [number, number, number]));
    o.rotation.y = v.rotationY;
    o.scale.setScalar(v.scale);
    o.traverse((c) => {
      const m = c as THREE.Mesh;
      if (!m.isMesh) return;
      m.castShadow = m.receiveShadow = true;
      // the app's plant materials are tuned for its own lighting rig; under the master sun they read too bright
      const mat = m.material as THREE.MeshStandardMaterial;
      if (!mat.userData.masterGraded) { mat.color.multiplyScalar(0.5); mat.envMapIntensity = 0.6; mat.userData.masterGraded = true; }
    });
    scene.add(o);
  }

  // ---- the projected Cycles frame
  photo.colorSpace = THREE.NoColorSpace; // composited after the view transform, as display-referred values
  const gradeOn = q.get('grade') !== '0' && !!loaded.grade;
  const curve = new Float32Array(256 * 4);
  for (let i = 0; i < 256; i++) curve[i * 4] = gradeOn ? loaded.grade!.curve[i] : (i + 0.5) / 256;
  const grade = new THREE.DataTexture(curve, 256, 1, THREE.RGBAFormat, THREE.FloatType);
  Object.assign(grade, { minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter, needsUpdate: true });
  const gradeM = new THREE.Matrix3();
  if (gradeOn) gradeM.set(...(loaded.grade!.matrix.flat() as [number, number, number, number, number, number, number, number, number]));
  photo.minFilter = THREE.LinearFilter;
  photo.generateMipmaps = false;
  const [RW, RH] = H.resolution as [number, number];
  const distTex = new THREE.DataTexture(new Uint16Array(distBuf), RW, RH, THREE.RedFormat, THREE.HalfFloatType);
  distTex.needsUpdate = true;

  const size = new THREE.Vector2();
  const makeTarget = () => {
    renderer.getDrawingBufferSize(size);
    const dt = new THREE.DepthTexture(size.x, size.y);
    return new THREE.WebGLRenderTarget(size.x, size.y, { type: THREE.HalfFloatType, samples: 4, depthTexture: dt });
  };
  let rt = makeTarget();
  const comp = new THREE.ShaderMaterial({
    vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }',
    fragmentShader: COMPOSITE_FS,
    uniforms: {
      tLive: { value: rt.texture }, tDepth: { value: rt.depthTexture }, tPhoto: { value: photo }, tDist: { value: distTex }, tGrade: { value: grade }, gradeM: { value: gradeM },
      projInv: { value: cam.projectionMatrixInverse }, viewInv: { value: cam.matrixWorld },
      entranceVP: { value: entranceVP },
      entrancePos: { value: E }, camPos: { value: cam.position },
      weight: { value: TEST === 'live' ? 0 : 1 }, poseLock: { value: 1 },
      hazeColor: { value: hazeColor }, hazeAmount: { value: 0.55 }, hazeDist: { value: 1400 },
    },
    depthTest: false, depthWrite: false,
  });
  const quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), comp);
  quad.frustumCulled = false;
  const quadScene = new THREE.Scene();
  quadScene.add(quad);
  const quadCam = new THREE.Camera();

  const resize = () => {
    renderer.setSize(innerWidth, innerHeight, false);
    cam.viewAspect = innerWidth / innerHeight;
    cam.updateProjectionMatrix();
    rt.dispose();
    rt = makeTarget();
    comp.uniforms.tLive.value = rt.texture;
    comp.uniforms.tDepth.value = rt.depthTexture;
  };
  addEventListener('resize', resize);
  resize();

  // ---- navigation (enabled only after the handoff)
  let controls = false;
  const yawPitch = { yaw: cam.rotation.y, pitch: cam.rotation.x, ty: cam.rotation.y, tp: cam.rotation.x };
  const keys = new Set<string>();
  let drag: { x: number; y: number } | null = null;
  canvas.addEventListener('pointerdown', (e) => { if (controls) { drag = { x: e.clientX, y: e.clientY }; canvas.setPointerCapture(e.pointerId); } });
  canvas.addEventListener('pointermove', (e) => {
    if (!drag) return;
    yawPitch.ty += (e.clientX - drag.x) * 0.0022;
    yawPitch.tp = THREE.MathUtils.clamp(yawPitch.tp + (e.clientY - drag.y) * 0.0018, -0.6, 0.6);
    drag = { x: e.clientX, y: e.clientY };
  });
  canvas.addEventListener('pointerup', () => (drag = null));
  addEventListener('keydown', (e) => {
    if (!controls) return;
    keys.add(e.key.toLowerCase());
    if (e.key.startsWith('Arrow')) e.preventDefault();
  });
  addEventListener('keyup', (e) => keys.delete(e.key.toLowerCase()));
  addEventListener('blur', () => keys.clear());

  let photoW = TEST === 'live' ? 0 : 1;
  const clock = new THREE.Clock();
  const fwd = new THREE.Vector3(), right = new THREE.Vector3(), vel = new THREE.Vector3();
  const entranceFwd = new THREE.Vector3(0, 0, -1).applyEuler(entrance.rotation);
  const frame = () => {
    const dt = Math.min(clock.getDelta(), 0.05);
    if (controls) {
      const k = REDUCED ? 1 : 1 - Math.exp(-dt * 10);
      yawPitch.yaw += (yawPitch.ty - yawPitch.yaw) * k;
      yawPitch.pitch += (yawPitch.tp - yawPitch.pitch) * k;
      cam.rotation.set(yawPitch.pitch, yawPitch.yaw, 0);
      fwd.set(-Math.sin(yawPitch.yaw), 0, -Math.cos(yawPitch.yaw));
      right.set(-fwd.z, 0, fwd.x);
      const want = new THREE.Vector3();
      if (keys.has('w') || keys.has('arrowup')) want.add(fwd);
      if (keys.has('s') || keys.has('arrowdown')) want.sub(fwd);
      if (keys.has('d')) want.add(right);
      if (keys.has('a')) want.sub(right);
      if (keys.has('arrowleft')) yawPitch.ty += dt * 0.9;
      if (keys.has('arrowright')) yawPitch.ty -= dt * 0.9;
      if (want.lengthSq() > 0) want.normalize().multiplyScalar(2.2); // a walking pace, m/s
      vel.lerp(want, REDUCED ? 1 : 1 - Math.exp(-dt * 6));
      cam.position.addScaledVector(vel, dt);
      cam.position.y = E.y;
    }
    cam.updateMatrixWorld();
    // the Cycles frame relaxes as the view leaves the entrance pose (and never returns once gone)
    const look = new THREE.Vector3(0, 0, -1).applyEuler(cam.rotation);
    const disp = Math.max(cam.position.distanceTo(E) / 6, look.angleTo(entranceFwd) / (35 * DEG));
    if (TEST !== 'live') photoW = Math.min(photoW, 1 - THREE.MathUtils.smoothstep(disp, 0.12, 1));
    comp.uniforms.weight.value = photoW;
    comp.uniforms.poseLock.value = 1 - THREE.MathUtils.smoothstep(disp, 0.0, 0.08);
    window.__handoff!.photoWeight = photoW;

    renderer.setRenderTarget(rt);
    renderer.render(scene, cam);
    renderer.setRenderTarget(null);
    renderer.render(quadScene, quadCam);
  };

  // warm up: compile every program and render the handoff frame before anything is revealed. While the film plays
  // the camera cannot move, so the canvas is rendered once (and on resize), not every frame: the video gets the GPU.
  renderer.compile(scene, cam);
  frame();
  addEventListener('resize', () => { if (!controls) frame(); });

  const handoff = (fromSkip: boolean) => {
    if (controls) return;
    controls = true;
    clock.getDelta();
    renderer.setAnimationLoop(frame);
    skipBtn.hidden = true;
    playBtn.hidden = true;
    // At the natural end the last film frame is the frame now on the canvas: the film is removed with no transition.
    // A skip mid-film fades out instead, since that frame is not the handoff frame.
    if (fromSkip && !film.hidden && !REDUCED) {
      film.style.opacity = '0';
      setTimeout(() => { film.pause(); film.hidden = true; }, 650);
    } else {
      film.pause();
      film.hidden = true;
    }
    hint.style.opacity = '0.6';
    setTimeout(() => (hint.style.opacity = '0'), 6000);
    canvas.focus({ preventScroll: true });
    // test hook: ?pose=forward_m,right_m,yaw_deg places the camera relative to the entrance after the handoff
    const pose = q.get('pose')?.split(',').map(Number);
    if (pose && pose.length === 3 && pose.every(Number.isFinite)) {
      const f = new THREE.Vector3(0, 0, -1).applyEuler(entrance.rotation), r = new THREE.Vector3(-f.z, 0, f.x);
      cam.position.copy(E).addScaledVector(f, pose[0]).addScaledVector(r, pose[1]);
      yawPitch.yaw = yawPitch.ty = entrance.rotation.y - pose[2] * DEG;
      cam.rotation.set(yawPitch.pitch, yawPitch.yaw, 0);
    }
    window.__handoff = { ...window.__handoff, state: 'interactive' };
  };

  loaderEl.style.opacity = '0';
  setTimeout(() => (loaderEl.hidden = true), 800);

  if (TEST || REDUCED || !film.src) return handoff(false);

  film.hidden = false;
  skipBtn.hidden = false;
  skipBtn.onclick = () => handoff(true);
  addEventListener('keydown', (e) => { if (!controls && (e.key === 'Escape' || e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); handoff(true); } });
  film.addEventListener('ended', () => handoff(false), { once: true });
  window.__handoff = { state: 'film' };
  try {
    await film.play();
  } catch {
    // autoplay refused: offer an explicit start (the film is silent, so this is rare)
    playBtn.hidden = false;
    playBtn.onclick = () => { playBtn.hidden = true; film.play().catch(() => handoff(true)); };
  }
}

main().catch((e) => fallback(String(e)));
