/**
 * City 2 real-time comparison (lab page, not part of the production site).
 *
 * Loads the hero vicinity exported from the Cycles scene (tools/city2/export_web.py) and draws it with three.js
 * from the same camera (position, direction, horizontal FOV and lens shift), the same Poly Haven HDRI rotated so its
 * sun lies on the same direction, a directional sun, AgX tone mapping and exponential fog for the aerial perspective.
 *
 * It shows the scene as it is: no Cycles frame is laid over it. The materials are the plain PBR reductions written by
 * the exporter (no baked textures yet), there is no vegetation and no screen-space effects. The comparison is meant
 * to measure that gap honestly (see documentation/city2/BLENDER_VS_THREEJS.md).
 *
 * Query: ?hud=0 hides the overlay (for screenshots). Orbit with the mouse is deliberately not added: the hero camera
 * is fixed for the comparison; navigation belongs to a later stage.
 */
import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { HDRLoader } from 'three/examples/jsm/loaders/HDRLoader.js';
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js';
import INFO from './assets/city2_hero.json';

const URLS = {
  glb: new URL('./assets/city2_hero.glb', import.meta.url).href,
  hdr: new URL('./assets/sky_1k.hdr', import.meta.url).href,
};
const q = new URLSearchParams(location.search);
const hud = document.getElementById('hud') as HTMLDivElement;
if (q.get('hud') === '0') hud.classList.add('hidden');
const canvas = document.getElementById('gl') as HTMLCanvasElement;
const W = 1280, H = 720;                     // the Cycles frame size; the canvas is drawn at this size

declare global {
  interface Window { __city2?: Record<string, unknown> }
}
window.__city2 = { state: 'loading' };
const t0 = performance.now();

const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(1);
renderer.setSize(W, H, false);
renderer.toneMapping = THREE.AgXToneMapping;
renderer.toneMappingExposure = Number(q.get("exposure") ?? 0.4);   // matched to the Cycles frame's mean luminance
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;

const scene = new THREE.Scene();

/* ---------------------------------------------------------------- camera: the Cycles hero lens, with its shift */
const hfov = (INFO.hfov_deg * Math.PI) / 180;
const vfov = 2 * Math.atan(Math.tan(hfov / 2) * (H / W));
// Blender lens shift is in sensor widths (sensor fit horizontal): the frame moves up by shift_y * W pixels. three.js
// renders that as a window of a taller virtual frame (setViewOffset).
const dy = Math.round(Math.abs(INFO.shift_y) * W);
const fullH = H + 2 * dy;
const vfovFull = 2 * Math.atan(Math.tan(vfov / 2) * (fullH / H));
const camera = new THREE.PerspectiveCamera((vfovFull * 180) / Math.PI, W / fullH, 0.3, 60000);
camera.setViewOffset(W, fullH, 0, INFO.shift_y >= 0 ? 0 : 2 * dy, W, H);
camera.position.fromArray(INFO.position);
camera.up.fromArray(INFO.up);
camera.lookAt(new THREE.Vector3().fromArray(INFO.position).add(new THREE.Vector3().fromArray(INFO.forward)));

/* ---------------------------------------------------------------- sun */
const sunDir = new THREE.Vector3().fromArray(INFO.sun_dir).normalize();
const sun = new THREE.DirectionalLight(new THREE.Color().fromArray(INFO.sun_color), INFO.sun_energy * 3.0);
sun.position.copy(sunDir).multiplyScalar(3000);
sun.target.position.set(0, 0, 0);
sun.castShadow = true;
sun.shadow.mapSize.set(4096, 4096);
const sc = sun.shadow.camera as THREE.OrthographicCamera;
sc.left = -700; sc.right = 700; sc.top = 700; sc.bottom = -700; sc.near = 10; sc.far = 7000;
sun.shadow.bias = -0.0004;
sun.shadow.normalBias = 0.4;
scene.add(sun, sun.target);

/* ---------------------------------------------------------------- water and fog */
const water = new THREE.Mesh(
  new THREE.PlaneGeometry(60000, 60000),
  new THREE.MeshPhysicalMaterial({ color: 0x050a0d, roughness: 0.06, metalness: 0.0, ior: 1.33 }),
);
water.rotation.x = -Math.PI / 2;
water.position.y = -3.0;
water.receiveShadow = true;
scene.add(water);

/** Sun direction in an equirectangular HDR (luminance-weighted centroid of the pixels within 10 % of the peak),
 *  in three.js's own equirect convention (u = atan(z, x) / 2pi + 0.5, v = asin(y) / pi + 0.5, row 0 = top). */
function hdrSun(tex: THREE.DataTexture): THREE.Vector3 {
  const { data, width: w, height: h } = tex.image as { data: Float32Array; width: number; height: number };
  let peak = 0;
  for (let i = 0; i < w * h; i++) {
    const l = 0.2126 * data[i * 4] + 0.7152 * data[i * 4 + 1] + 0.0722 * data[i * 4 + 2];
    if (l > peak) peak = l;
  }
  const acc = new THREE.Vector3();
  for (let j = 0; j < h; j++) {
    for (let i = 0; i < w; i++) {
      const k = (j * w + i) * 4;
      const l = 0.2126 * data[k] + 0.7152 * data[k + 1] + 0.0722 * data[k + 2];
      if (l < 0.9 * peak) continue;
      const u = (i + 0.5) / w, v = 1 - (j + 0.5) / h;
      const a = (u - 0.5) * 2 * Math.PI, e = (v - 0.5) * Math.PI;
      acc.addScaledVector(new THREE.Vector3(Math.cos(e) * Math.cos(a), Math.sin(e), Math.cos(e) * Math.sin(a)), l);
    }
  }
  return acc.normalize();
}

async function main() {
  const hdrLoader = new HDRLoader().setDataType(THREE.FloatType);
  const gltfLoader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
  const [hdr, gltf] = await Promise.all([hdrLoader.loadAsync(URLS.hdr), gltfLoader.loadAsync(URLS.glb)]);
  hdr.mapping = THREE.EquirectangularReflectionMapping;
  // rotate the sky about the vertical so the photographed sun lies on the sun lamp's azimuth (as in Cycles)
  const s0 = hdrSun(hdr);
  const aHdr = Math.atan2(s0.z, s0.x);
  const aSun = Math.atan2(sunDir.z, sunDir.x);
  const flip = q.get('rotsign') === '-1' ? -1 : 1;     // kept for verification of the rotation convention
  const rotY = flip * (aHdr - aSun);
  scene.background = hdr;
  scene.environment = hdr;
  scene.backgroundRotation.set(0, rotY, 0);
  scene.environmentRotation.set(0, rotY, 0);
  scene.backgroundIntensity = 0.75;
  scene.environmentIntensity = 0.75;
  // fog colour: the sky just above the horizon toward the camera's heading
  scene.fog = new THREE.FogExp2(new THREE.Color(0.55, 0.5, 0.5), 1 / 14000);

  gltf.scene.traverse((o) => {
    const m = o as THREE.Mesh;
    if (!m.isMesh) return;
    m.castShadow = true;
    m.receiveShadow = true;
  });
  scene.add(gltf.scene);
  const tLoad = performance.now() - t0;

  // warm-up frame, then a measured run
  renderer.render(scene, camera);
  const N = Number(q.get('frames') ?? 30);
  const ts: number[] = [];
  const px = new Uint8Array(4);
  let k = 0;
  await new Promise<void>((resolve) => {
    const tick = () => {
      const a = performance.now();
      renderer.render(scene, camera);
      const gl2 = renderer.getContext();
      gl2.readPixels(0, 0, 1, 1, gl2.RGBA, gl2.UNSIGNED_BYTE, px);   // forces the frame to complete
      ts.push(performance.now() - a);
      if (++k < N) requestAnimationFrame(tick); else resolve();
    };
    requestAnimationFrame(tick);
  });
  ts.sort((x, y) => x - y);
  const med = ts[Math.floor(ts.length / 2)];
  const info = renderer.info;
  const gl = renderer.getContext();
  const dbg = gl.getExtension('WEBGL_debug_renderer_info');
  const gpu = dbg ? gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
  const metrics = {
    state: 'ready', load_ms: Math.round(tLoad), frame_ms_median: Number(med.toFixed(1)),
    fps_equivalent: Number((1000 / med).toFixed(1)), draw_calls: info.render.calls, triangles: info.render.triangles,
    geometries: info.memory.geometries, textures: info.memory.textures, gpu: String(gpu), sky_rotation_rad: rotY,
  };
  window.__city2 = metrics;
  hud.textContent = `${metrics.triangles.toLocaleString()} triangles · ${metrics.draw_calls} draw calls · ` +
    `${metrics.frame_ms_median} ms/frame · ${metrics.gpu}`;
}

main().catch((e) => {
  window.__city2 = { state: 'error', error: String(e) };
  hud.textContent = 'error: ' + String(e);
  console.error(e);
});
