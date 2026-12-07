/**
 * Phase 3 real-time hero scene (lab page, not part of the production site).
 *
 * The entrance plaza, the museum (concept A) and the signature towers, exported from the same Blender scene as the
 * Cycles renders by tools/p3/export3.py, drawn with three.js:
 *
 * - PBR materials rebuilt from the exported recipes: ambientCG scanned maps (colour, normal, roughness; CC0) at the
 *   same tile size as in Cycles (UVs are in metres), tints, roughness offsets, clear coat;
 * - glass as physical transmission with the Cycles material's normal-incidence reflectance, so the lit interiors of
 *   the towers (slabs, ceilings, cores) are seen through it; ceiling emitters switched on per bay in the shader;
 * - the pool as a planar mirror (Reflector) with Fresnel and a slight ripple;
 * - trees and plants instanced (one InstancedMesh per prototype part), not merged;
 * - the same sky photograph as Cycles, pre-rotated, with the sun (background) and without it (image-based light),
 *   and a directional sun carrying the photographed sun's irradiance and colour, with a shadow map;
 * - bloom only above a high threshold (the sun, lamps), AgX tone mapping, exponential fog.
 *
 * What it does not have, and should not be mistaken for: path-traced bounce light, soft area shadows, the aerial
 * perspective of the Cycles develop step, the Phase 2 hillside shrubs and grasses (~1 M instances), cars.
 * No Cycles frame is laid over it.
 *
 * Query: ?view=H1|H2|H3|atrium|ramp|aerial  ?tour=1 (a short guided camera path)  ?hud=0  ?bench=N (measure N frames)
 *        ?loop=0 (draw one frame and stop: screenshots on software WebGL)  ?w=&h= (fixed canvas size)  ?pr= (pixel ratio)  ?shadows=0  ?bloom=0  ?exposure=
 * Keys: drag to look, W A S D / arrows to walk, Q E down/up, Shift to run, 1–6 viewpoints, T tour.
 */
import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { HDRLoader } from 'three/examples/jsm/loaders/HDRLoader.js';
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import { Reflector } from 'three/examples/jsm/objects/Reflector.js';
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/examples/jsm/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/examples/jsm/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/examples/jsm/postprocessing/OutputPass.js';
import { ShaderPass } from 'three/examples/jsm/postprocessing/ShaderPass.js';

type Recipe = {
  kind: 'std' | 'glass' | 'ceiling' | 'water';
  color?: number[]; tint?: number[]; roughness?: number; metalness?: number; coat?: number;
  tex?: string; scale?: number; normal?: number; rough_mul?: number; rough_add?: number;
  emissive?: number[]; emissive_strength?: number; f0?: number; frit?: boolean; warm?: boolean; windows?: boolean;
};
type Cam = { position: number[]; target: number[]; lens_mm: number; hfov_deg: number; plan: string };
type SceneInfo = {
  sky: { background: string; environment: string; sun_dir: number[]; sun_irradiance: number; sun_color: number[] };
  instances: { name: string; proto: string; count: number; of: number; offset: number }[];
  protos: Record<string, { file: string; triangles: number }>;
  textures: Record<string, Record<string, string>>;
  cameras: Record<string, Cam>;
  triangles: number;
};

const q = new URLSearchParams(location.search);
const asset = (p: string) => new URL('./' + p, location.href).href;
const hud = document.getElementById('hud') as HTMLDivElement;
const nav = document.getElementById('views') as HTMLElement;
if (q.get('hud') === '0') { hud.classList.add('hidden'); nav.classList.add('hidden'); }
const canvas = document.getElementById('gl') as HTMLCanvasElement;

declare global { interface Window { __p3?: Record<string, unknown> } }
window.__p3 = { state: 'loading' };
const t0 = performance.now();

const fixedW = Number(q.get('w') ?? 0), fixedH = Number(q.get('h') ?? 0);
const renderer = new THREE.WebGLRenderer({ canvas, antialias: false, powerPreference: 'high-performance' });
renderer.setPixelRatio(Number(q.get('pr') ?? Math.min(window.devicePixelRatio, 1.5)));
renderer.toneMapping = THREE.AgXToneMapping;
renderer.toneMappingExposure = Number(q.get('exposure') ?? 0.62);   // matched to the Cycles hero frame's mean brightness
const SHADOWS = q.get('shadows') !== '0';
renderer.shadowMap.enabled = SHADOWS;
renderer.shadowMap.type = THREE.PCFShadowMap;

renderer.info.autoReset = false;          // count every pass of a frame (shadow, reflection, transmission, main, post)
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(40, 16 / 9, 0.25, 40000);
let hfovDeg = 65;

function size() {
  const w = fixedW || window.innerWidth, h = fixedH || window.innerHeight;
  renderer.setSize(w, h, false);
  canvas.style.width = fixedW ? `${w}px` : '100vw';
  canvas.style.height = fixedH ? `${h}px` : '100vh';
  camera.aspect = w / h;
  camera.fov = (2 * Math.atan(Math.tan((hfovDeg * Math.PI) / 360) / camera.aspect) * 180) / Math.PI;
  camera.updateProjectionMatrix();
  composer?.setSize(w, h);
}

/* ---------------------------------------------------------------- materials */
const texLoader = new THREE.TextureLoader();
const texCache = new Map<string, THREE.Texture>();
function tex(file: string, srgb: boolean, scale: number): THREE.Texture {
  const key = file;
  let base = texCache.get(key);
  if (!base) {
    base = texLoader.load(asset('tex/' + file));
    base.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
    base.wrapS = base.wrapT = THREE.RepeatWrapping;
    base.anisotropy = 8;
    texCache.set(key, base);
  }
  const t = base.clone();                     // shares the image; own repeat
  t.repeat.set(1 / scale, 1 / scale);
  t.needsUpdate = true;
  return t;
}

/** World position varying for the procedural shaders (ceiling bays, curtain-wall windows). */
function withWorldPos(shader: THREE.WebGLProgramParametersWithUniforms) {
  shader.vertexShader = shader.vertexShader
    .replace('#include <common>', '#include <common>\nvarying vec3 vWPos;')
    .replace('#include <worldpos_vertex>', '#include <worldpos_vertex>\nvWPos = (modelMatrix * vec4(transformed, 1.0)).xyz;');
  shader.fragmentShader = shader.fragmentShader.replace('#include <common>',
    '#include <common>\nvarying vec3 vWPos;\nfloat h21(vec2 p){ p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }');
}

function build(r: Recipe, name: string, info: SceneInfo): THREE.Material {
  if (r.kind === 'glass') {
    const f0 = r.f0 ?? 0.05;
    const t = r.tint ?? [0.85, 0.9, 0.9];
    const m = new THREE.MeshPhysicalMaterial({
      name, color: new THREE.Color(t[0], t[1], t[2]), metalness: 0, roughness: 0.03,
      transmission: THREE.MathUtils.clamp(1.05 - 1.6 * f0, 0.35, 0.95), thickness: 0, ior: 1.5,
      specularIntensity: 1, specularColor: new THREE.Color(1, 1, 1).multiplyScalar(f0 / 0.04),
      envMapIntensity: 1, side: THREE.DoubleSide,
    });
    return m;
  }
  if (r.kind === 'ceiling') {
    const m = new THREE.MeshStandardMaterial({ name, color: 0x2a2826, roughness: 0.8 });
    const warm = r.warm ? new THREE.Color(1.0, 0.7, 0.45) : new THREE.Color(1.0, 0.82, 0.6);
    m.emissive = warm;
    m.emissiveIntensity = r.warm ? 2.0 : 3.0;
    m.onBeforeCompile = (s) => {
      withWorldPos(s);
      s.fragmentShader = s.fragmentShader.replace('#include <emissivemap_fragment>',
        `#include <emissivemap_fragment>
         { vec2 bay = floor(vWPos.xz / 7.5); float fl = floor(vWPos.y / 3.9);
           float on = step(h21(bay + fl * 17.0), ${r.warm ? '0.45' : '0.55'});
           float cool = step(0.7, h21(bay * 3.1 + fl));
           totalEmissiveRadiance *= on * mix(vec3(1.0), vec3(0.85, 0.95, 1.15), cool); }`);
    };
    return m;
  }
  const P = (r.coat ?? 0) > 0 ? THREE.MeshPhysicalMaterial : THREE.MeshStandardMaterial;
  const c = r.tex ? (r.tint ?? [1, 1, 1]) : (r.color ?? [0.6, 0.6, 0.6]);
  // Two-sided like Cycles: some generated meshes (SDF shells, extruded profiles) are wound inward, and culling their
  // back faces made the museum wings see-through.
  const m = new P({ name, color: new THREE.Color(c[0], c[1], c[2]), roughness: r.roughness ?? 0.6, metalness: r.metalness ?? 0,
    side: THREE.DoubleSide });
  if (m instanceof THREE.MeshPhysicalMaterial) { m.clearcoat = r.coat ?? 0; m.clearcoatRoughness = 0.15; }
  const maps = r.tex ? info.textures[r.tex] : undefined;
  const sc = r.scale ?? 2;
  if (maps?.Color) m.map = tex(maps.Color, true, sc);
  if (maps?.NormalGL && (r.normal ?? 1) > 0) {
    m.normalMap = tex(maps.NormalGL, false, sc);
    m.normalScale.set(r.normal ?? 1, r.normal ?? 1);
  }
  if (maps?.Roughness) {
    m.roughnessMap = tex(maps.Roughness, false, sc);
    m.roughness = 1;
    const mul = r.rough_mul ?? 1, add = r.rough_add ?? 0;
    m.onBeforeCompile = (s) => {
      s.fragmentShader = s.fragmentShader.replace('#include <roughnessmap_fragment>',
        `float roughnessFactor = roughness;
         #ifdef USE_ROUGHNESSMAP
           vec4 texelRoughness = texture2D( roughnessMap, vRoughnessMapUv );
           roughnessFactor = clamp(texelRoughness.g * ${mul.toFixed(3)} + ${add.toFixed(3)}, 0.04, 1.0);
         #endif`);
    };
  }
  if (r.emissive && (r.emissive_strength ?? 0) > 0) {
    m.emissive = new THREE.Color(r.emissive[0], r.emissive[1], r.emissive[2]);
    m.emissiveIntensity = r.emissive_strength ?? 1;
  }
  if (r.windows) {
    // Phase 2 curtain walls: reflective glazing with lit rooms behind some windows, per floor and bay
    m.roughness = 0.12; m.metalness = 0.6;
    m.emissive = new THREE.Color(1.0, 0.78, 0.52);
    m.emissiveIntensity = 1.6;
    m.onBeforeCompile = (s) => {
      withWorldPos(s);
      s.fragmentShader = s.fragmentShader.replace('#include <emissivemap_fragment>',
        `#include <emissivemap_fragment>
         { float fl = floor(vWPos.y / 3.8); vec2 cell = vec2(floor((vWPos.x + vWPos.z) / 1.6), fl);
           vec2 f = vec2(fract((vWPos.x + vWPos.z) / 1.6), fract(vWPos.y / 3.8));
           float glass = step(0.06, f.x) * step(f.y, 0.78) * step(0.12, f.y);
           float on = step(h21(floor(cell / vec2(4.0, 1.0)) + 0.37), 0.35);
           totalEmissiveRadiance *= glass * on; }`);
    };
  }
  return m;
}

/* ---------------------------------------------------------------- water */
const WaterShader = {
  name: 'PoolWater',
  uniforms: { color: { value: null }, tDiffuse: { value: null }, textureMatrix: { value: null }, time: { value: 0 } },
  vertexShader: /* glsl */`
    uniform mat4 textureMatrix; varying vec4 vUv; varying vec3 vW;
    #include <common>
    #include <logdepthbuf_pars_vertex>
    void main() {
      vUv = textureMatrix * vec4(position, 1.0);
      vW = (modelMatrix * vec4(position, 1.0)).xyz;
      gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      #include <logdepthbuf_vertex>
    }`,
  fragmentShader: /* glsl */`
    uniform vec3 color; uniform sampler2D tDiffuse; uniform float time; varying vec4 vUv; varying vec3 vW;
    #include <logdepthbuf_pars_fragment>
    void main() {
      #include <logdepthbuf_fragment>
      vec3 V = normalize(cameraPosition - vW);
      float c = clamp(V.y, 0.0, 1.0);
      float F = 0.02 + 0.98 * pow(1.0 - c, 5.0);
      vec2 rip = vec2(sin(vW.x * 1.7 + vW.z * 0.4 + time * 0.9), sin(vW.z * 2.3 - vW.x * 0.6 + time * 1.1)) * 0.0018;
      vec4 uv = vUv; uv.xy += rip * uv.w;
      vec3 refl = texture2DProj(tDiffuse, uv).rgb;
      gl_FragColor = vec4(mix(color, refl, F), 1.0);
      #ifdef WDBG
      gl_FragColor = vec4(1.0, 0.0, 0.0, 1.0);
      #endif
      #include <tonemapping_fragment>
      #include <colorspace_fragment>
    }`,
};
const reflectors: Reflector[] = [];

/* ---------------------------------------------------------------- loading */
// Indoors the sky is mostly hidden, but the environment map lights every surface as if under open sky. Until light
// probes or a light-map bake replace it, the environment light is cut to 30 % while the camera is inside the museum.
const museumBox = new THREE.Box3();
function renderFrame() {
  const inside = !museumBox.isEmpty() && museumBox.containsPoint(camera.position);
  scene.environmentIntensity = inside ? 0.3 : 1.0;
  renderer.info.reset(); composer!.render();
}
let composer: EffectComposer | undefined;

async function main() {
  const info: SceneInfo = await (await fetch(asset('scene.json'))).json();
  const recipes: Record<string, Recipe> = await (await fetch(asset('materials.json'))).json();
  const hdr = new HDRLoader().setDataType(THREE.HalfFloatType);
  const gl = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
  const [bg, env, gltf, inst] = await Promise.all([
    hdr.loadAsync(asset(info.sky.background)), hdr.loadAsync(asset(info.sky.environment)),
    gl.loadAsync(asset('p3_hero.glb')), fetch(asset('instances.bin')).then((r) => r.arrayBuffer()),
  ]);
  bg.mapping = THREE.EquirectangularReflectionMapping;
  env.mapping = THREE.EquirectangularReflectionMapping;
  scene.background = bg;
  const pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromEquirectangular(env).texture;
  // fog: the sky colour just above the horizon, away from the sun
  scene.fog = new THREE.FogExp2(new THREE.Color(0.62, 0.6, 0.62), 1 / 9000);

  /* sun: the photographed sun's irradiance, colour and direction */
  const sd = new THREE.Vector3().fromArray(info.sky.sun_dir).normalize();
  const sun = new THREE.DirectionalLight(new THREE.Color().fromArray(info.sky.sun_color), info.sky.sun_irradiance);
  const focus = new THREE.Vector3().fromArray(info.cameras.H1.target);
  sun.target.position.copy(focus);
  sun.position.copy(focus).addScaledVector(sd, 2500);
  sun.castShadow = SHADOWS;
  sun.shadow.mapSize.set(4096, 4096);
  const sc = sun.shadow.camera as THREE.OrthographicCamera;
  sc.left = -520; sc.right = 520; sc.top = 460; sc.bottom = -60; sc.near = 100; sc.far = 6000;
  sun.shadow.bias = -0.0002;
  sun.shadow.normalBias = 0.25;
  scene.add(sun, sun.target);

  /* architecture */
  const built = new Map<string, THREE.Material>();
  const waterMeshes: THREE.Mesh[] = [];
  gltf.scene.updateMatrixWorld(true);
  gltf.scene.traverse((o) => {
    const m = o as THREE.Mesh;
    if (!m.isMesh) return;
    const mats = Array.isArray(m.material) ? m.material : [m.material];
    const out = mats.map((mm) => {
      const key = mm.name.replace(/^x3_/, '');
      const r = recipes[key] ?? { kind: 'std' as const };
      if (r.kind === 'water') return null;
      if (!built.has(key)) built.set(key, build(r, key, info));
      return built.get(key)!;
    });
    if (out.every((x) => x === null)) { waterMeshes.push(m); return; }
    m.material = Array.isArray(m.material) ? out.map((x) => x ?? new THREE.MeshBasicMaterial({ visible: false })) : out[0]!;
    m.castShadow = !/terrain|interior|lights|people/i.test(m.name);
    m.receiveShadow = true;
  });
  scene.add(gltf.scene);
  const shell = gltf.scene.getObjectByName('museumA_shell');
  if (shell) museumBox.setFromObject(shell).expandByScalar(-1.0);
  const hide = (q.get('hide') ?? '').split(',').filter(Boolean);
  if (hide.length) gltf.scene.traverse((o) => { if (hide.some((h) => o.name.startsWith(h))) o.visible = false; });
  // Pools: one planar mirror per water level (the mirror plane must sit at the water surface; at any other height the
  // mirror camera sees the underside of the paving). The sea and other large water bodies reflect the sky environment
  // instead, which costs no extra pass.
  const levels = new Map<number, THREE.BufferGeometry[]>();
  const seaMat = new THREE.MeshPhysicalMaterial({ color: new THREE.Color(0.01, 0.018, 0.022), roughness: 0.06,
    metalness: 0, ior: 1.33, envMapIntensity: 1.0 });
  for (const w of waterMeshes) {
    const b = new THREE.Box3().setFromObject(w);
    const sz = b.getSize(new THREE.Vector3());
    // only the plaza's pools get a live mirror (each mirror re-renders the scene); other water reflects the sky map
    if (!/^plaza/.test(w.name) || sz.y > 0.5 || Math.max(sz.x, sz.z) > 400) { w.material = seaMat; w.receiveShadow = true; continue; }
    w.visible = false;
    // positions are quantised int16 (meshopt): convert to float before moving them to world space, or they clamp to ±1
    const src = w.geometry.getAttribute('position');
    const pos = new Float32Array(src.count * 3);
    for (let i = 0; i < src.count; i++) { pos[3 * i] = src.getX(i); pos[3 * i + 1] = src.getY(i); pos[3 * i + 2] = src.getZ(i); }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    if (w.geometry.index) g.setIndex(w.geometry.index.clone());
    g.applyMatrix4(w.matrixWorld);
    const h = Math.round(b.max.y * 50) / 50;
    if (!levels.has(h)) levels.set(h, []);
    levels.get(h)!.push(g);
  }
  for (const [h, gs] of levels) {
    const g = mergeGeometries(gs)!;
    g.translate(0, -h, 0);
    g.rotateX(Math.PI / 2);
    const r = new Reflector(g, { textureWidth: 1024, textureHeight: 1024, color: new THREE.Color(0.012, 0.016, 0.018),
      shader: WaterShader, multisample: 4, clipBias: 0.002 });
    r.rotation.x = -Math.PI / 2;
    r.position.y = h;
    (r.material as THREE.ShaderMaterial).side = THREE.DoubleSide;   // exported faces may wind either way
    if (q.get('wdbg')) { (r.material as THREE.ShaderMaterial).defines = { WDBG: 1 }; }
    scene.add(r);
    reflectors.push(r);
  }
  console.info('[p3] pool mirrors at', [...levels.keys()].join(', '), 'm');

  /* planting: one InstancedMesh per prototype part */
  const protoScenes = new Map<string, THREE.Object3D>();
  await Promise.all(Object.entries(info.protos).map(async ([k, p]) => {
    const g2 = await gl.loadAsync(asset(p.file));
    g2.scene.updateMatrixWorld(true);
    protoScenes.set(k, g2.scene);
  }));
  const f32 = new Float32Array(inst);
  const M = new THREE.Matrix4(), R = new THREE.Matrix4(), S = new THREE.Matrix4(), T = new THREE.Matrix4();
  let instCount = 0;
  // Real-time level of detail: the jacaranda prototype could not be decimated below 68 k triangles (its leaves are
  // separate cards), so the 555 boulevard jacarandas are drawn with the 6 k island tree at the same height. The 40
  // grove trees in the foreground keep the jacaranda. Documented in BLENDER_VS_THREEJS.md.
  // Distant groups (hillside planting, boulevard) are never nearer than ~250 m in the six views: they use far versions
  // of the tree prototypes, simplified to ~1 k triangles (tools/p3/README.md, "Far tree versions").
  const SUBSTITUTE: Record<string, string> = {
    trees_j: 'proto_island_tree_02_far', trees_i: 'proto_island_tree_02_far', veg_island_tree_03: 'proto_island_tree_03_far',
  };
  await Promise.all([...new Set(Object.values(SUBSTITUTE))].map(async (k) => {
    try {
      const g2 = await gl.loadAsync(asset(`protos/${k}.glb`));
      g2.scene.updateMatrixWorld(true);
      protoScenes.set(k, g2.scene);
    } catch { console.warn('[p3] far version missing:', k); }
  }));
  const height = (o: THREE.Object3D) => { const b = new THREE.Box3().setFromObject(o); return b.max.y - b.min.y; };
  for (const grp of info.instances) {
    const sub = SUBSTITUTE[grp.name];
    const ps = protoScenes.get(sub ?? grp.proto);
    const k = sub && protoScenes.get(grp.proto) && ps ? height(protoScenes.get(grp.proto)!) / height(ps) : 1;
    if (!ps || grp.count === 0) continue;
    const parts: THREE.Mesh[] = [];
    ps.traverse((o) => { if ((o as THREE.Mesh).isMesh) parts.push(o as THREE.Mesh); });
    const tall = /tree|jacaranda/i.test(grp.proto);
    for (const part of parts) {
      const mat = (part.material as THREE.MeshStandardMaterial).clone();
      if (mat.map) { mat.alphaTest = 0.45; mat.transparent = false; mat.side = THREE.DoubleSide; }
      mat.envMapIntensity = 0.7;
      const im = new THREE.InstancedMesh(part.geometry, mat, grp.count);
      im.name = grp.name;
      const base = part.matrixWorld;
      for (let i = 0; i < grp.count; i++) {
        const o = grp.offset / 4 + i * 5;
        T.makeTranslation(f32[o], f32[o + 1], f32[o + 2]);
        R.makeRotationY(f32[o + 3]);
        S.makeScale(f32[o + 4] * k, f32[o + 4] * k, f32[o + 4] * k);
        M.copy(T).multiply(R).multiply(S).multiply(base);
        im.setMatrixAt(i, M);
      }
      im.castShadow = tall && SHADOWS && grp.name === 'grove_trees';   // distant trees: no shadow pass
      im.receiveShadow = true;
      im.computeBoundingSphere();
      scene.add(im);
    }
    instCount += grp.count;
  }

  // The mirror pass draws the plaza's own planting only; distant trees and hillside planting are too small in the
  // basin's reflection to matter and are most of the instanced triangles.
  const farPlanting = scene.children.filter((o) => (o as THREE.InstancedMesh).isInstancedMesh && !/^(grove|plaza)/.test(o.name));
  for (const r of reflectors) {
    const before = r.onBeforeRender.bind(r);
    r.onBeforeRender = (...a: Parameters<typeof r.onBeforeRender>) => {
      for (const o of farPlanting) o.visible = false;
      before(...a);
      for (const o of farPlanting) o.visible = true;
    };
  }

  /* post: bloom only above a high threshold, then AgX */
  composer = new EffectComposer(renderer, new THREE.WebGLRenderTarget(1, 1, { type: THREE.HalfFloatType, samples: 4 }));
  composer.addPass(new RenderPass(scene, camera));
  // The photographed sun is ~10^5 times brighter than the threshold: unclamped, its bloom veils the whole frame and
  // reads as a glowing sphere. Clamp first (anything above 24 is already white after AgX), so only a small glow is left.
  composer.addPass(new ShaderPass({
    uniforms: { tDiffuse: { value: null } },
    vertexShader: 'varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: 'uniform sampler2D tDiffuse; varying vec2 vUv; void main() { vec4 c = texture2D(tDiffuse, vUv); gl_FragColor = vec4(min(c.rgb, vec3(24.0)), c.a); }',
  }));
  if (q.get('bloom') !== '0') composer.addPass(new UnrealBloomPass(new THREE.Vector2(256, 256), 0.12, 0.3, 12.0));
  composer.addPass(new OutputPass());
  size();
  window.addEventListener('resize', size);

  setView(q.get('view') ?? 'H1', 0);
  const tLoad = performance.now() - t0;
  const views = Object.keys(info.cameras);
  views.forEach((k, i) => {
    const b = document.createElement('button');
    b.textContent = `${i + 1} ${k}`;
    b.onclick = () => setView(k, 2.5);
    b.dataset.view = k;
    nav.appendChild(b);
  });
  const tb = document.createElement('button');
  tb.textContent = 'T tour';
  tb.onclick = () => startTour();
  nav.appendChild(tb);
  bindControls(views);

  // first frames, then a measured run when asked
  renderFrame();
  const bench = Number(q.get('bench') ?? 0);
  const metrics: Record<string, unknown> = { state: 'ready', load_ms: Math.round(tLoad), instances: instCount,
    exported_triangles: info.triangles };
  if (bench > 0) {
    const ts: number[] = [];
    const px = new Uint8Array(4);
    const g = renderer.getContext();
    for (let i = 0; i < bench; i++) {
      const a = performance.now();
      renderFrame();
      g.readPixels(0, 0, 1, 1, g.RGBA, g.UNSIGNED_BYTE, px);
      ts.push(performance.now() - a);
      await new Promise((r) => requestAnimationFrame(r));
    }
    ts.sort((x, y) => x - y);
    metrics.frame_ms_median = Number(ts[Math.floor(ts.length / 2)].toFixed(1));
    metrics.frame_ms_p90 = Number(ts[Math.floor(ts.length * 0.9)].toFixed(1));
  }
  const g = renderer.getContext();
  const dbg = g.getExtension('WEBGL_debug_renderer_info');
  metrics.gpu = String(dbg ? g.getParameter(dbg.UNMASKED_RENDERER_WEBGL) : g.getParameter(g.RENDERER));
  metrics.draw_calls = renderer.info.render.calls;
  metrics.triangles = renderer.info.render.triangles;
  metrics.textures = renderer.info.memory.textures;
  metrics.geometries = renderer.info.memory.geometries;
  metrics.size = [renderer.domElement.width, renderer.domElement.height];
  window.__p3 = metrics;
  if (q.get('tour') === '1') startTour();
  if (q.get('loop') === '0') { renderFrame(); updateHud(); (window.__p3 as Record<string, unknown>).still = true; return; }
  loop();
}

/* ---------------------------------------------------------------- camera, controls, tour */
let info0: SceneInfo | undefined;
const yawPitch = { yaw: 0, pitch: 0 };
let fly: { from: THREE.Vector3; to: THREE.Vector3; qa: THREE.Quaternion; qb: THREE.Quaternion; fa: number; fb: number;
  t: number; dur: number } | null = null;
let tour: string[] = [];

function lookQuat(pos: THREE.Vector3, target: THREE.Vector3) {
  const m = new THREE.Matrix4().lookAt(pos, target, new THREE.Vector3(0, 1, 0));
  return new THREE.Quaternion().setFromRotationMatrix(m);
}
function syncYawPitch() {
  const e = new THREE.Euler().setFromQuaternion(camera.quaternion, 'YXZ');
  yawPitch.yaw = e.y; yawPitch.pitch = e.x;
}
function setView(k: string, dur: number) {
  const c = info0?.cameras[k];
  if (!c) return;
  const to = new THREE.Vector3().fromArray(c.position);
  const qb = lookQuat(to, new THREE.Vector3().fromArray(c.target));
  if (dur <= 0) {
    camera.position.copy(to); camera.quaternion.copy(qb); hfovDeg = c.hfov_deg; size(); syncYawPitch();
  } else {
    fly = { from: camera.position.clone(), to, qa: camera.quaternion.clone(), qb, fa: hfovDeg, fb: c.hfov_deg, t: 0, dur };
  }
  nav.querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', String((b as HTMLButtonElement).dataset.view === k)));
}
function startTour() {
  tour = ['H3', 'H1', 'H2', 'atrium', 'ramp', 'aerial'];
  setView(tour.shift()!, 0.01);
}

const keys = new Set<string>();
function bindControls(views: string[]) {
  let drag: { x: number; y: number } | null = null;
  canvas.addEventListener('pointerdown', (e) => { drag = { x: e.clientX, y: e.clientY }; canvas.setPointerCapture(e.pointerId); fly = null; tour = []; });
  canvas.addEventListener('pointerup', () => { drag = null; });
  canvas.addEventListener('pointermove', (e) => {
    if (!drag) return;
    yawPitch.yaw -= (e.clientX - drag.x) * 0.0032;
    yawPitch.pitch = THREE.MathUtils.clamp(yawPitch.pitch - (e.clientY - drag.y) * 0.0032, -1.3, 1.3);
    drag = { x: e.clientX, y: e.clientY };
    camera.quaternion.setFromEuler(new THREE.Euler(yawPitch.pitch, yawPitch.yaw, 0, 'YXZ'));
  });
  window.addEventListener('keydown', (e) => {
    const n = Number(e.key);
    if (n >= 1 && n <= views.length) { setView(views[n - 1], 2.5); return; }
    if (e.key === 't' || e.key === 'T') { startTour(); return; }
    keys.add(e.key.toLowerCase()); if (e.shiftKey) keys.add('shift'); fly = null; tour = [];
  });
  window.addEventListener('keyup', (e) => { keys.delete(e.key.toLowerCase()); if (!e.shiftKey) keys.delete('shift'); });
}

const clock = new THREE.Timer();
let fpsAcc = 0, fpsN = 0, fpsShown = 0;
function loop() {
  requestAnimationFrame(loop);
  clock.update();
  const dt = Math.min(clock.getDelta(), 0.1);
  for (const r of reflectors) ((r.material as THREE.ShaderMaterial).uniforms.time.value += dt);
  if (fly) {
    fly.t += dt / fly.dur;
    const k = THREE.MathUtils.smootherstep(Math.min(fly.t, 1), 0, 1);
    camera.position.lerpVectors(fly.from, fly.to, k);
    camera.quaternion.slerpQuaternions(fly.qa, fly.qb, k);
    hfovDeg = fly.fa + (fly.fb - fly.fa) * k; size();
    if (fly.t >= 1) {
      fly = null; syncYawPitch();
      if (tour.length) { const nx = tour.shift()!; setTimeout(() => { if (!fly) setView(nx, 6); }, 1800); }
    }
  } else if (keys.size) {
    const v = (keys.has('shift') ? 16 : 4) * dt;
    const f = new THREE.Vector3(0, 0, -1).applyQuaternion(camera.quaternion); f.y = 0; f.normalize();
    const rgt = new THREE.Vector3().crossVectors(f, new THREE.Vector3(0, 1, 0));
    if (keys.has('w') || keys.has('arrowup')) camera.position.addScaledVector(f, v);
    if (keys.has('s') || keys.has('arrowdown')) camera.position.addScaledVector(f, -v);
    if (keys.has('d') || keys.has('arrowright')) camera.position.addScaledVector(rgt, v);
    if (keys.has('a') || keys.has('arrowleft')) camera.position.addScaledVector(rgt, -v);
    if (keys.has('e')) camera.position.y += v;
    if (keys.has('q')) camera.position.y = Math.max(0.5, camera.position.y - v);
  }
  renderFrame();
  fpsAcc += dt; fpsN++;
  if (fpsAcc > 0.5) { fpsShown = fpsN / fpsAcc; fpsAcc = 0; fpsN = 0; updateHud(); }
}
function updateHud() {
  const m = window.__p3 ?? {};
  hud.innerHTML = `${fpsShown.toFixed(0)} fps · ${renderer.info.render.calls} draw calls · ` +
    `${renderer.info.render.triangles.toLocaleString()} triangles · ${m.gpu ?? ''}<br>` +
    `<span class="note">Real-time three.js (no Cycles frame). Grey volumes: placeholder project sites P1–P4. ` +
    `People: procedural stand-ins. Artworks: placeholders.</span>`;
}

fetch(asset('scene.json')).then((r) => r.json()).then((j) => { info0 = j; return main(); }).catch((e) => {
  window.__p3 = { state: 'error', error: String(e) };
  hud.textContent = 'error: ' + String(e);
  console.error(e);
});
