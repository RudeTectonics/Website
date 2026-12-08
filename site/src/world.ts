/**
 * The precinct and its surroundings, as exported by tools/launch/bake.py and tools/launch/pano.py.
 *
 * Near field (the precinct, ~25 meshes): PBR materials rebuilt from the Cycles recipes, lit by Cycles light maps
 * (diffuse irradiance, uv1) instead of real-time lights; no shadow maps. The image-based diffuse term is removed from
 * light-mapped materials (the bake already holds the sky's light), so only specular reflections come from the
 * environment. Frosted glass is drawn unlit from its own bake. Clear glass is a cheap Fresnel reflector over the
 * real interiors behind it (no transmission pass). Lamps and light strips are unlit emitters.
 *
 * Far field: one Cycles panorama (linear radiance, Reinhard-encoded) on a sphere displaced by the per-pixel distance,
 * so distant terrain, sea and headland have correct parallax as the visitor moves; a plain sky sphere behind fills
 * the gaps where the displaced mesh is cut at depth edges. The same panorama, decoded, is the environment map.
 *
 * Water: the pool is a planar mirror rendered at reduced resolution.
 */
import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js';
import { Reflector } from 'three/examples/jsm/objects/Reflector.js';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import type { Tier } from './config';
import { Gateway } from './gateway';

export type Recipe = {
  kind: 'std' | 'glass' | 'ceiling' | 'water' | 'frosted';
  color?: number[]; tint?: number[]; roughness?: number; metalness?: number; coat?: number;
  tex?: string; scale?: number; normal?: number; rough_mul?: number; rough_add?: number;
  emissive?: number[]; emissive_strength?: number; f0?: number;
};
export type Station = { position: number[]; target: number[]; lens_mm: number; vfov_deg: number };
export type LaunchInfo = {
  objects: Record<string, { role: string; lm?: string; lm_scale?: number; lm_kind?: string; triangles?: number }>;
  stations: Record<string, Station>;
  volumes: Record<string, { kind: string; z: number[]; corners: number[][]; center: number[] }>;
  instances: { proto: string; p: number[]; ry: number; s: number }[];
  protos: Record<string, { file: string; triangles: number }>;
  textures: Record<string, Record<string, string>>;
  plan: { a: number[]; s: number[] };
  triangles: number;
};
export type FarInfo = {
  center_world: number[]; res: number[]; depth_grid: number[]; depth_step: number;
  el_from_v: number[]; az_from_u: number[]; k: number;
};

const BASE = new URL('./launch/', location.href).href;
const url = (p: string) => BASE + p;

export class World {
  scene = new THREE.Scene();
  info!: LaunchInfo;
  far!: FarInfo;
  envTex?: THREE.Texture;
  reflectors: Reflector[] = [];
  stats: { meshes: number; instances: number; triangles_exported: number; probes?: number } = { meshes: 0, instances: 0, triangles_exported: 0 };
  /** solid near-field meshes for walking collision (walls, glass, floors, furniture; water marks where not to step) */
  colliders: THREE.Mesh[] = [];
  private texLoader = new THREE.TextureLoader();
  private texCache = new Map<string, THREE.Texture>();
  private farUniforms = { tFar: { value: null as THREE.Texture | null }, k: { value: 1 } };
  /** 1 outdoors, small indoors: from a lit room at dusk the glass reflects the room, not the sky behind the viewer */
  private outside = { value: 1 };
  private rooms: THREE.Box3[] = [];
  private time = { value: 0 };
  /** the arrival canopy of the film's last shot (gateway.ts) */
  gateway?: Gateway;

  constructor(private renderer: THREE.WebGLRenderer, private tier: Tier, private onProgress: (f: number, label: string) => void) {}

  /* ------------------------------------------------------------------ loading, in order of what is seen first */
  async load(): Promise<void> {
    let done = 0;
    const total = 6;
    const step = (label: string) => this.onProgress(++done / total, label);
    const [info, recipes, far] = await Promise.all([
      fetch(url('scene.json')).then((r) => r.json() as Promise<LaunchInfo>),
      fetch(url('materials.json')).then((r) => r.json() as Promise<Record<string, Recipe>>),
      fetch(url('far/far.json')).then((r) => r.json() as Promise<FarInfo>),
    ]);
    this.info = info; this.far = far;
    // the gateway: its station and its plants join the scene's own before anything is built
    this.gateway = new Gateway(info.plan, (f, srgb, sc) => this.tex(f, srgb, sc), this.tier);
    info.stations.gateway = this.gateway.station();
    info.instances.push(...this.gateway.plants());
    step('Sky and horizon');
    await this.buildFar();
    step('Light');
    const gl = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
    const gltf = await gl.loadAsync(url('launch.glb'));
    step('Architecture');
    await this.buildNear(gltf.scene, recipes);
    this.scene.add(this.gateway.group);
    this.colliders.push(...this.gateway.colliders);
    step('Materials');
    await this.buildPlanting(gl);
    step('Landscape');
    if (this.tier === 'high' && far.res[0] > 2048) this.upgradeFar();   // the 4K panorama replaces the 2K one later
    step('Ready');
  }

  private loadTex(file: string, srgb: boolean): Promise<THREE.Texture> {
    return new Promise((res, rej) => this.texLoader.load(url(file), (t) => {
      t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
      res(t);
    }, undefined, rej));
  }

  /* ------------------------------------------------------------------ far field */
  private dirGLSL() {
    const f = this.far;
    return /* glsl */`
      const float EL_A = ${f.el_from_v[0].toFixed(4)}, EL_B = ${f.el_from_v[1].toFixed(4)};
      const float AZ_A = ${f.az_from_u[0].toFixed(4)}, AZ_B = ${f.az_from_u[1].toFixed(4)};
      // panorama (u, v; v = 0 at the top) for a three.js direction (x east, y up, z south)
      vec2 panoUv(vec3 d) {
        d = normalize(d);
        float el = degrees(asin(clamp(d.y, -1.0, 1.0)));
        float az = degrees(atan(-d.z, d.x));
        float du = mod((az - AZ_B) / AZ_A + 0.5, 1.0);
        float dv = (el - EL_B) / EL_A;
        return vec2(du, 1.0 - dv);                       // texture v (flipY: 1 = top row)
      }
      uniform sampler2D tFar; uniform float k;
      vec3 decodeFar(vec2 uv) {
        vec3 v = min(texture2D(tFar, uv).rgb, vec3(0.996));
        return v / (1.0 - v) / k;
      }`;
  }

  private async buildFar() {
    const f = this.far;
    const tex = await this.loadTex('far/far_2048.jpg', true);
    tex.wrapS = THREE.RepeatWrapping;
    tex.minFilter = THREE.LinearFilter;            // no mips: the seam column would blend across the wrap
    tex.generateMipmaps = false;
    this.farUniforms.tFar.value = tex;
    this.farUniforms.k.value = f.k;
    const depth = new Uint16Array(await (await fetch(url('far/far_depth.bin'))).arrayBuffer());
    const [DW, DH] = f.depth_grid;
    const c = new THREE.Vector3(f.center_world[0], f.center_world[2], -f.center_world[1]);
    const SKY = 18000;
    const dirOf = (u: number, v: number) => {
      const el = THREE.MathUtils.degToRad(f.el_from_v[0] * v + f.el_from_v[1]);
      const az = THREE.MathUtils.degToRad(f.az_from_u[0] * (u - 0.5) + f.az_from_u[1]);
      return new THREE.Vector3(Math.cos(el) * Math.cos(az), Math.sin(el), -Math.cos(el) * Math.sin(az));
    };
    const build = (useDepth: boolean, W: number, H: number) => {
      const pos = new Float32Array((W + 1) * (H + 1) * 3);
      const uv = new Float32Array((W + 1) * (H + 1) * 2);
      const dist = new Float32Array((W + 1) * (H + 1));
      for (let j = 0; j <= H; j++) for (let i = 0; i <= W; i++) {
        const u = i / W, v = j / H, n = j * (W + 1) + i;
        let d = SKY;
        if (useDepth) {
          const gi = Math.min(DW - 1, Math.floor(u * DW)), gj = Math.min(DH - 1, Math.floor(v * DH));
          const q = depth[gj * DW + gi];
          d = q === 65535 ? SKY : Math.max(q * f.depth_step, 30);
        }
        const dir = dirOf(u, v);
        const p = c.clone().addScaledVector(dir, d);
        // the panorama's own ground sits a little below the near field's landscape so the two never fight
        if (useDepth && dir.y < 0 && d < 2500) p.y -= 0.35;
        pos.set([p.x, p.y, p.z], 3 * n);
        uv.set([u, 1 - v], 2 * n);
        dist[n] = d;
      }
      // Silhouettes against the sky: sky vertices next to land take the land's distance, and the quads that would still
      // stretch from there to the sky are cut below. The outline then comes from the texture, and off-centre views show
      // a thin band of sky colour at the ridge's depth instead of long spikes; the sky sphere fills the rest.
      if (useDepth) {
        const d0 = dist.slice();
        for (let j = 0; j <= H; j++) for (let i = 0; i <= W; i++) {
          const n = j * (W + 1) + i;
          if (d0[n] < SKY) continue;
          let near = 0;
          for (let dj = -1; dj <= 1; dj++) for (let di = -1; di <= 1; di++) {
            const jj = j + dj, ii = i + di;
            if (jj < 0 || jj > H || ii < 0 || ii > W) continue;
            const m = d0[jj * (W + 1) + ii];
            if (m < SKY) near = Math.max(near, m);
          }
          if (!near) continue;
          dist[n] = near;
          const p = c.clone().addScaledVector(dirOf(i / W, j / H), near);
          pos.set([p.x, p.y, p.z], 3 * n);
        }
      }
      // the near field's own ground (plinth, meadow, gravel: plan a 150–560, s −262 to −40) replaces the panorama's
      const pl = this.info.plan, det = pl.a[0] * pl.s[2] - pl.s[0] * pl.a[2];
      const covered = new Uint8Array((W + 1) * (H + 1));
      if (useDepth) for (let n = 0; n < covered.length; n++) {
        const x = pos[3 * n], y = pos[3 * n + 1], z = pos[3 * n + 2];
        const a = (x * pl.s[2] - pl.s[0] * z) / det, s = (pl.a[0] * z - x * pl.a[2]) / det;
        covered[n] = y < 1 && a > 152 && a < 558 && s > -260 && s < -42 ? 1 : 0;
      }
      const idx: number[] = [];
      for (let j = 0; j < H; j++) for (let i = 0; i < W; i++) {
        const a = j * (W + 1) + i, b = a + 1, cc = a + W + 1, dd = cc + 1;
        if (useDepth) {
          if (covered[a] && covered[b] && covered[cc] && covered[dd]) continue;
          const ds = [dist[a], dist[b], dist[cc], dist[dd]];
          const lo = Math.min(...ds), hi = Math.max(...ds);
          // a depth edge (between two surfaces, or from land to sky): leave a hole; the sky sphere shows through
          if (hi / lo > 1.35) continue;
        }
        idx.push(a, cc, b, b, cc, dd);
      }
      const g = new THREE.BufferGeometry();
      g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
      g.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
      g.setIndex(idx);
      g.computeBoundingSphere();
      return g;
    };
    const gwInv = { value: this.gateway ? this.gateway.inv.clone() : new THREE.Matrix4().makeTranslation(1e7, 0, 0) };
    const mat = (depthWrite: boolean) => new THREE.ShaderMaterial({
      uniforms: { ...this.farUniforms, gwInv },
      vertexShader: /* glsl */`
        varying vec2 vUv; varying vec3 vWp;
        #include <common>
        #include <logdepthbuf_pars_vertex>
        void main() { vUv = uv; vWp = (modelMatrix * vec4(position, 1.0)).xyz; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
          #include <logdepthbuf_vertex>
        }`,
      fragmentShader: /* glsl */`
        uniform sampler2D tFar; uniform float k; uniform mat4 gwInv; varying vec2 vUv; varying vec3 vWp;
        #include <common>
        #include <logdepthbuf_pars_fragment>
        void main() {
          #include <logdepthbuf_fragment>
          // the gateway's ground replaces the panorama's own (gateway.ts)
          { vec3 l = (gwInv * vec4(vWp, 1.0)).xyz; if (abs(l.x) < 16.0 && -l.z > -8.0 && -l.z < 30.0 && l.y < 3.0) discard; }
          vec3 v = min(texture2D(tFar, vUv).rgb, vec3(0.996));
          gl_FragColor = vec4(v / (1.0 - v) / k, 1.0);
          #include <tonemapping_fragment>
          #include <colorspace_fragment>
        }`,
      depthWrite, side: THREE.DoubleSide,
    });
    const sky = new THREE.Mesh(build(false, 96, 48), mat(false));
    sky.renderOrder = -2; sky.frustumCulled = false; sky.name = 'far_sky';
    const land = new THREE.Mesh(build(true, this.tier === 'high' ? DW : DW / 2, this.tier === 'high' ? DH : DH / 2), mat(true));
    land.renderOrder = -1; land.frustumCulled = false; land.name = 'far_land';
    this.scene.add(sky, land);

    // environment: decode the panorama into a linear equirectangular target in three.js's convention, then PMREM
    const W = 1024, H = 512;
    const rt = new THREE.WebGLRenderTarget(W, H, { type: THREE.HalfFloatType, generateMipmaps: false });
    const q = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({
      uniforms: this.farUniforms,
      vertexShader: 'varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }',
      fragmentShader: this.dirGLSL() + /* glsl */`
        varying vec2 vUv;
        void main() {
          // three.js equirect: u = atan(z, x) / 2pi + 0.5, v = asin(y) / pi + 0.5
          float phi = (vUv.x - 0.5) * 6.28318530718, th = (vUv.y - 0.5) * 3.14159265359;
          vec3 d = vec3(cos(th) * cos(phi), sin(th), cos(th) * sin(phi));
          gl_FragColor = vec4(decodeFar(panoUv(d)), 1.0);
        }`,
      depthTest: false, depthWrite: false,
    }));
    const oc = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
    const qs = new THREE.Scene(); qs.add(q);
    const prevTM = this.renderer.toneMapping;
    this.renderer.setRenderTarget(rt);
    this.renderer.render(qs, oc);
    this.renderer.setRenderTarget(null);
    this.renderer.toneMapping = prevTM;
    rt.texture.mapping = THREE.EquirectangularReflectionMapping;
    const pmrem = new THREE.PMREMGenerator(this.renderer);
    this.envTex = pmrem.fromEquirectangular(rt.texture).texture;
    this.scene.environment = this.envTex;
    this.scene.environmentIntensity = 1.0;
    this.envEquirect = rt.texture;
    pmrem.dispose();
  }
  envEquirect?: THREE.Texture;

  private upgradeFar() {
    this.loadTex('far/far_4096.jpg', true).then((t) => {
      t.wrapS = THREE.RepeatWrapping; t.minFilter = THREE.LinearFilter; t.generateMipmaps = false;
      t.anisotropy = 4;
      const old = this.farUniforms.tFar.value;
      this.farUniforms.tFar.value = t;
      old?.dispose();
    }).catch(() => { /* the 2K panorama stays */ });
  }

  /* ------------------------------------------------------------------ near field */
  private tex(file: string, srgb: boolean, scale: number): THREE.Texture {
    let base = this.texCache.get(file);
    if (!base) {
      base = this.texLoader.load(url('tex/' + file));
      base.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
      base.wrapS = base.wrapT = THREE.RepeatWrapping;
      base.anisotropy = this.tier === 'high' ? 8 : 2;
      this.texCache.set(file, base);
    }
    const t = base.clone();
    t.repeat.set(1 / scale, 1 / scale);
    t.needsUpdate = true;
    return t;
  }

  private std(r: Recipe, name: string, lm?: THREE.Texture, lmScale = 1, role = ''): THREE.Material {
    const c = r.tex ? (r.tint ?? [1, 1, 1]) : (r.color ?? [0.6, 0.6, 0.6]);
    const m = new THREE.MeshStandardMaterial({ name, color: new THREE.Color(c[0], c[1], c[2]), roughness: r.roughness ?? 0.6,
      metalness: r.metalness ?? 0, side: THREE.DoubleSide });
    const maps = r.tex ? this.info.textures[r.tex] : undefined;
    const sc = r.scale ?? 2;
    if (maps?.Color) m.map = this.tex(maps.Color, true, sc);
    if (maps?.NormalGL && (r.normal ?? 1) > 0 && this.tier === 'high') {
      m.normalMap = this.tex(maps.NormalGL, false, sc);
      m.normalScale.set(r.normal ?? 1, r.normal ?? 1);
    }
    let roughPatch = '';
    if (maps?.Roughness) {
      m.roughnessMap = this.tex(maps.Roughness, false, sc);
      m.roughness = 1;
      const mul = r.rough_mul ?? 1, add = r.rough_add ?? 0;
      roughPatch = `float roughnessFactor = roughness;
         #ifdef USE_ROUGHNESSMAP
           vec4 texelRoughness = texture2D( roughnessMap, vRoughnessMapUv );
           roughnessFactor = clamp(texelRoughness.g * ${mul.toFixed(3)} + ${add.toFixed(3)}, 0.04, 1.0);
         #endif`;
    }
    if (r.emissive && (r.emissive_strength ?? 0) > 0) {
      m.emissive = new THREE.Color(r.emissive[0], r.emissive[1], r.emissive[2]);
      m.emissiveIntensity = r.emissive_strength ?? 1;
    }
    if (lm) {
      m.lightMap = lm;
      // three.js: indirect diffuse = lightMap * intensity * albedo / pi; Cycles: albedo * (diffuse direct + indirect).
      // The map is Reinhard-encoded (v = x / (1 + x), x = value / scale): decoded in the patched chunk below.
      m.lightMapIntensity = Math.PI * lmScale;
      m.envMapIntensity = role === 'interior' ? 0.25 : 0.8;
    }
    m.onBeforeCompile = (s) => {
      if (roughPatch) s.fragmentShader = s.fragmentShader.replace('#include <roughnessmap_fragment>', roughPatch);
      // the bake already holds the sky's diffuse light: keep only the environment's specular reflection
      if (lm) s.fragmentShader = s.fragmentShader.replace('#include <lights_fragment_maps>',
        THREE.ShaderChunk.lights_fragment_maps
          .replace('iblIrradiance += getIBLIrradiance( geometryNormal );', '')
          .replace('vec3 lightMapIrradiance = lightMapTexel.rgb * lightMapIntensity;',
            'vec3 lmv = min( lightMapTexel.rgb, vec3( 0.996 ) ); vec3 lightMapIrradiance = lmv / ( 1.0 - lmv ) * lightMapIntensity;'));
    };
    m.customProgramCacheKey = () => `${roughPatch.length}|${lm ? 1 : 0}`;
    return m;
  }

  private glass(r: Recipe, name: string): THREE.Material {
    const f0 = r.f0 ?? 0.05;
    const t = r.tint ?? [0.86, 0.93, 0.92];
    return new THREE.ShaderMaterial({
      name,
      uniforms: { ...this.farUniforms, f0: { value: f0 }, tint: { value: new THREE.Color(t[0], t[1], t[2]) }, outside: this.outside },
      vertexShader: /* glsl */`
        varying vec3 vW; varying vec3 vN;
        #include <common>
        #include <logdepthbuf_pars_vertex>
        void main() { vec4 w = modelMatrix * vec4(position, 1.0); vW = w.xyz; vN = normalize(mat3(modelMatrix) * normal);
          gl_Position = projectionMatrix * viewMatrix * w;
          #include <logdepthbuf_vertex>
        }`,
      fragmentShader: this.dirGLSL() + /* glsl */`
        uniform float f0; uniform vec3 tint; uniform float outside; varying vec3 vW; varying vec3 vN;
        #include <common>
        #include <logdepthbuf_pars_fragment>
        void main() {
          #include <logdepthbuf_fragment>
          vec3 V = normalize(cameraPosition - vW);
          vec3 N = normalize(vN); if (dot(N, V) < 0.0) N = -N;
          float c = clamp(dot(N, V), 0.0, 1.0);
          float F = f0 + (1.0 - f0) * pow(1.0 - c, 5.0);
          vec3 R = reflect(-V, N);
          vec3 refl = decodeFar(panoUv(R)) * outside + vec3(0.9, 0.7, 0.5) * 0.35 * (1.0 - outside);
          // premultiplied: reflection on top; what is behind is dimmed by reflectance and a faint tint
          float a = clamp(F + 0.06, 0.0, 1.0);
          gl_FragColor = vec4(refl * F, a);
          #include <tonemapping_fragment>
          #include <colorspace_fragment>
        }`,
      transparent: true, depthWrite: false, side: THREE.DoubleSide,
      blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor,
      premultipliedAlpha: true,
    });
  }

  /**
   * Frosted glass lit from within. Cycles bakes the transmitted light of a rough dielectric poorly (the bake sees
   * mostly the sky), so the pane is drawn from what the Cycles stills show: warm diffused light, brightest at the
   * height of each floor's lamps, a little cooler toward the panel edges.
   */
  private frosted(name: string): THREE.Material {
    return new THREE.ShaderMaterial({
      name,
      uniforms: { warm: { value: new THREE.Color(1.0, 0.72, 0.46) }, level: { value: 1.5 } },
      vertexShader: /* glsl */`
        varying vec3 vW;
        #include <common>
        #include <logdepthbuf_pars_vertex>
        void main() { vec4 w = modelMatrix * vec4(position, 1.0); vW = w.xyz; gl_Position = projectionMatrix * viewMatrix * w;
          #include <logdepthbuf_vertex>
        }`,
      fragmentShader: /* glsl */`
        uniform vec3 warm; uniform float level; varying vec3 vW;
        #include <common>
        #include <logdepthbuf_pars_fragment>
        void main() {
          #include <logdepthbuf_fragment>
          float f = fract((vW.y - 0.6) / 4.0);                       // floors every 4 m
          float hot = exp(-pow((f - 0.62) / 0.24, 2.0));             // lamps a little above mid-floor
          float h = 0.55 + 0.45 * hot;
          vec3 c = mix(warm * vec3(0.92, 0.95, 1.05), warm, hot) * level * h;
          gl_FragColor = vec4(c, 1.0);
          #include <tonemapping_fragment>
          #include <colorspace_fragment>
        }`,
      side: THREE.DoubleSide,
    });
  }

  private async buildNear(root: THREE.Object3D, recipes: Record<string, Recipe>) {
    const lmCache = new Map<string, Promise<THREE.Texture | undefined>>();
    const lmTex = (file: string) => {
      if (!lmCache.has(file)) lmCache.set(file, this.loadTex(file, true).then((t) => {
        t.channel = 1; t.flipY = false; t.anisotropy = 4;
        return t as THREE.Texture | undefined;
      }).catch(() => { console.warn('[launch] light map missing:', file); return undefined; }));
      return lmCache.get(file)!;
    };
    root.updateMatrixWorld(true);
    const meshes: THREE.Mesh[] = [];
    root.traverse((o) => { if ((o as THREE.Mesh).isMesh) meshes.push(o as THREE.Mesh); });
    const objOf = (m: THREE.Object3D) => {
      let o: THREE.Object3D | null = m;
      while (o && !this.info.objects[o.name]) o = o.parent;
      return o ? o.name : '';
    };
    const water: THREE.Mesh[] = [];
    await Promise.all(meshes.map(async (m) => {
      const name = objOf(m);
      m.userData.obj = name;
      const rec = this.info.objects[name] ?? { role: 'std' };
      const mats = Array.isArray(m.material) ? m.material : [m.material];
      const lm = rec.lm ? await lmTex(rec.lm) : undefined;
      const out = mats.map((mm) => {
        const key = mm.name.replace(/^x3_/, '');
        const r = recipes[key] ?? { kind: 'std' as const };
        if (r.kind === 'water' || rec.role === 'water') return null;
        if (rec.role === 'glass_frosted' || r.kind === 'frosted') return this.frosted(key);
        if (rec.role === 'emitter' || (r.emissive && (r.emissive_strength ?? 0) > 2)) {
          const e = r.emissive ?? [1, 0.8, 0.6];
          return new THREE.MeshBasicMaterial({ name: key, color: new THREE.Color(e[0], e[1], e[2]).multiplyScalar(r.emissive_strength ?? 4) });
        }
        if (r.kind === 'glass') return this.glass(r, key);
        const sm = this.std(r, key, lm, rec.lm_scale ?? 1, rec.role);
        this.gateway?.clip(sm);
        return sm;
      });
      if (out.every((x) => x === null)) { m.userData.water = true; water.push(m); return; }
      m.material = Array.isArray(m.material) ? out.map((x) => x ?? new THREE.MeshBasicMaterial({ visible: false })) : out[0]!;
      if (rec.role.startsWith('glass')) m.renderOrder = rec.role === 'glass_clear' ? 2 : 0;
    }));
    this.scene.add(root);
    this.colliders = meshes.filter((m) => !/_lum$|^L_ext_lum/.test(objOf(m)));
    this.stats.meshes = meshes.length;
    this.stats.triangles_exported = this.info.triangles;

    // the pool: one planar mirror at the water surface, at half (high) or quarter (low) resolution
    // The precinct is rotated in the world, so the mirror is sized and turned along the plan axes (a, s), not the
    // world box, which would spill over the paving.
    const A = new THREE.Vector3().fromArray(this.info.plan.a), Sv = new THREE.Vector3().fromArray(this.info.plan.s);
    for (const w of water) {
      if (/^L_garden_water/.test(w.userData.obj ?? '')) {
        // the garden pond: a dark, still mirror of the environment (the city panorama), not a second planar mirror
        w.visible = true;
        w.material = new THREE.MeshStandardMaterial({ name: 'garden_pond', color: new THREE.Color(0.012, 0.016, 0.018),
          metalness: 1.0, roughness: 0.05, envMapIntensity: 0.9 });
        this.gateway?.clip(w.material as THREE.Material);
        continue;
      }
      w.updateMatrixWorld(true);
      const pos = w.geometry.getAttribute('position');
      const v = new THREE.Vector3();
      let a0 = Infinity, a1 = -Infinity, s0 = Infinity, s1 = -Infinity, top = -Infinity;
      for (let i = 0; i < pos.count; i++) {
        v.fromBufferAttribute(pos, i).applyMatrix4(w.matrixWorld);
        const a = v.dot(A), s = v.dot(Sv);
        a0 = Math.min(a0, a); a1 = Math.max(a1, a); s0 = Math.min(s0, s); s1 = Math.max(s1, s); top = Math.max(top, v.y);
      }
      w.visible = false;
      const geo = new THREE.PlaneGeometry(a1 - a0, s1 - s0);
      const res = this.tier === 'high' ? 1024 : 384;
      const r = new Reflector(geo, { textureWidth: res, textureHeight: Math.round(res * 0.56), clipBias: 0.003,
        color: new THREE.Color(0.02, 0.026, 0.03), multisample: this.tier === 'high' ? 4 : 0, shader: waterShader(this.time) });
      // local x → plan a, local y → −plan s, local z (the mirror normal) → up: a proper rotation
      const basis = new THREE.Matrix4().makeBasis(A, Sv.clone().negate(), new THREE.Vector3(0, 1, 0));
      r.quaternion.setFromRotationMatrix(basis);
      const c = A.clone().multiplyScalar((a0 + a1) / 2).add(Sv.clone().multiplyScalar((s0 + s1) / 2));
      r.position.set(c.x, top, c.z);
      this.scene.add(r);
      this.reflectors.push(r);
    }
  }

  /* ------------------------------------------------------------------ planting (instanced) */
  private async buildPlanting(gl: GLTFLoader) {
    const byProto = new Map<string, LaunchInfo['instances']>();
    for (const i of this.info.instances) {
      if (this.tier === 'low' && /grass|fern|shrub|stone_01/.test(i.proto)) continue;   // phones: trees and rocks only
      if (!byProto.has(i.proto)) byProto.set(i.proto, []);
      byProto.get(i.proto)!.push(i);
    }
    const M = new THREE.Matrix4(), T = new THREE.Matrix4(), R = new THREE.Matrix4(), S = new THREE.Matrix4();
    await Promise.all([...byProto].map(async ([proto, list]) => {
      const p = this.info.protos[proto] as { file: string; kind?: string; width?: number; height?: number; base?: number };
      if (!p) return;
      if (p.kind === 'impostor') {
        // a Cycles-rendered tree on two crossed quads (tools/prod/impostors.py): full silhouette, 4 triangles
        const tex = await new THREE.TextureLoader().loadAsync(url(p.file));
        tex.colorSpace = THREE.SRGBColorSpace;
        tex.anisotropy = 4;
        const w = p.width ?? 4, h = p.height ?? 6;
        const q1 = new THREE.PlaneGeometry(w, h).translate(0, h / 2 + (p.base ?? 0), 0);
        const q2 = q1.clone().rotateY(Math.PI / 2);
        const geo = mergeGeometries([q1, q2])!;
        const mat = new THREE.MeshBasicMaterial({ map: tex, alphaTest: 0.5, side: THREE.DoubleSide, color: 0xb8b8b8 });
        const im = new THREE.InstancedMesh(geo, mat, list.length);
        im.name = 'plant_' + proto;
        list.forEach((it, k) => {
          T.makeTranslation(it.p[0], it.p[1], it.p[2]);
          R.makeRotationY(it.ry);
          S.makeScale(it.s, it.s, it.s);
          im.setMatrixAt(k, M.copy(T).multiply(R).multiply(S));
        });
        im.computeBoundingSphere();
        this.scene.add(im);
        this.stats.instances += list.length;
        return;
      }
      const g = await gl.loadAsync(url(p.file));
      g.scene.updateMatrixWorld(true);
      g.scene.traverse((o) => {
        const part = o as THREE.Mesh;
        if (!part.isMesh) return;
        const mat = (part.material as THREE.MeshStandardMaterial).clone();
        if (mat.map) { mat.alphaTest = 0.45; mat.transparent = false; mat.side = THREE.DoubleSide; }
        mat.envMapIntensity = 0.55;
        mat.color.multiplyScalar(0.8);
        const im = new THREE.InstancedMesh(part.geometry, mat, list.length);
        im.name = 'plant_' + proto;
        list.forEach((it, k) => {
          T.makeTranslation(it.p[0], it.p[1], it.p[2]);
          R.makeRotationY(it.ry);
          S.makeScale(it.s, it.s, it.s);
          M.copy(T).multiply(R).multiply(S).multiply(part.matrixWorld);
          im.setMatrixAt(k, M);
        });
        im.computeBoundingSphere();
        this.scene.add(im);
      });
      this.stats.instances += list.length;
    }));
    // the mirror does not need the grass
    const grass = this.scene.children.filter((o) => /grass|fern|shrub|stone|rock|boulder|sketch_layer/.test(o.name));
    for (const r of this.reflectors) {
      const before = r.onBeforeRender.bind(r);
      r.onBeforeRender = (...a: Parameters<typeof r.onBeforeRender>) => {
        const skip = this.scene.getObjectByName('sketch_layer');
        if (skip && !grass.includes(skip)) grass.push(skip);
        for (const o of grass) o.visible = false;
        before(...a);
        for (const o of grass) o.visible = true;
      };
    }
  }

  /**
   * Interior reflection probes: one cube capture from the middle of each clear-glass room (gallery, upper room, link),
   * filtered for roughness, used for the specular reflections of that room's own surfaces. The polished floors then
   * reflect the ceiling, the light strips and the walls, as in the Cycles stills, instead of the outdoor panorama.
   * Rendered once at load (6 faces + filtering per room).
   */
  bakeProbes() {
    const pmrem = new THREE.PMREMGenerator(this.renderer);
    const size = this.tier === 'high' ? 256 : 128;
    for (const room of ['gallery', 'upper', 'link']) {
      const v = this.info.volumes[room];
      if (!v) continue;
      const b = new THREE.Box3();
      for (const c of v.corners) { b.expandByPoint(new THREE.Vector3(c[0], v.z[0], c[2])); b.expandByPoint(new THREE.Vector3(c[0], v.z[1], c[2])); }
      const centre = b.getCenter(new THREE.Vector3());
      centre.y = v.z[0] + 0.3 + 1.7;
      const rt = new THREE.WebGLCubeRenderTarget(size, { type: THREE.HalfFloatType });
      const cam = new THREE.CubeCamera(0.1, 20000, rt);
      cam.position.copy(centre);
      this.scene.add(cam);
      const save = this.outside.value;
      this.outside.value = 0.12;              // the glass seen from inside
      cam.update(this.renderer, this.scene);
      this.outside.value = save;
      this.scene.remove(cam);
      const env = pmrem.fromCubemap(rt.texture).texture;
      rt.dispose();
      this.scene.traverse((o) => {
        const m = o as THREE.Mesh;
        if (!m.isMesh || m.userData.obj !== `L_${room}_int`) return;
        const mats = (Array.isArray(m.material) ? m.material : [m.material]).map((mm) => {
          if (!(mm instanceof THREE.MeshStandardMaterial)) return mm;
          // floors with a lacquer coat in Cycles (the timber floors) get a clear coat here, so the light strips and
          // the ceiling show in them; other interior surfaces keep the standard model
          const coat = /wood_floor/.test(mm.name) && this.tier === 'high';
          let c: THREE.MeshStandardMaterial = mm.clone();
          if (coat) { c = new THREE.MeshPhysicalMaterial(); THREE.MeshStandardMaterial.prototype.copy.call(c, mm); }
          if (c instanceof THREE.MeshPhysicalMaterial) { c.clearcoat = 0.55; c.clearcoatRoughness = 0.07; }
          c.onBeforeCompile = mm.onBeforeCompile;
          c.customProgramCacheKey = mm.customProgramCacheKey;
          c.envMap = env;
          c.envMapIntensity = 1.0;
          return c;
        });
        m.material = Array.isArray(m.material) ? mats : mats[0];
      });
      this.stats.probes = (this.stats.probes ?? 0) + 1;
    }
    pmrem.dispose();
  }

  update(t: number, eye?: THREE.Vector3) {
    this.time.value = t;
    if (eye) {
      if (!this.rooms.length) {
        for (const v of Object.values(this.info.volumes)) {
          const b = new THREE.Box3();
          for (const c of v.corners) { b.expandByPoint(new THREE.Vector3(c[0], v.z[0], c[2])); b.expandByPoint(new THREE.Vector3(c[0], v.z[1], c[2])); }
          this.rooms.push(b);
        }
      }
      const inside = this.rooms.some((b) => b.containsPoint(eye));
      this.outside.value += ((inside ? 0.12 : 1) - this.outside.value) * 0.15;
    }
  }
}

function waterShader(time: { value: number }) {
  return {
    name: 'PoolWater',
    uniforms: { color: { value: null }, tDiffuse: { value: null }, textureMatrix: { value: null }, time },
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
        vec2 rip = vec2(sin(vW.x * 1.3 + vW.z * 0.4 + time * 0.7), sin(vW.z * 1.9 - vW.x * 0.5 + time * 0.9)) * 0.0012;
        vec4 uv = vUv; uv.xy += rip * uv.w;
        vec3 refl = texture2DProj(tDiffuse, uv).rgb;
        gl_FragColor = vec4(mix(color, refl, max(F, 0.55)), 1.0);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  };
}
