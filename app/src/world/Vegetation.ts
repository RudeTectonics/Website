import {
  Color,
  DoubleSide,
  DynamicDrawUsage,
  Group,
  InstancedMesh,
  Matrix4,
  Mesh,
  MeshStandardMaterial,
  PlaneGeometry,
  Quaternion,
  ShaderMaterial,
  SRGBColorSpace,
  TextureLoader,
  UniformsLib,
  UniformsUtils,
  Vector3,
  type BufferGeometry,
  type Material,
  type Texture,
} from 'three';
import { loadGLTF } from './assets';

/**
 * VEGETATION — scanned CC0 plants (Poly Haven; app/public/models/vegetation, ASSET_REGISTER.md) instanced in
 * three detail levels:
 *   LOD0  the full model (≤ 15 k triangles), near the eye, casting shadows
 *   LOD1  a reduced model (≤ 3 k), middle distance
 *   impostor  a lit billboard from an 8-view atlas (albedo + object-space normals), to the horizon
 * Leaves move in the wind (vertex attribute `_wind`); trunks stay still; nothing slides.
 * Instances are re-sorted into the levels a few times a second, not every frame.
 */

export interface PlantInstance {
  species: string;
  x: number;
  y: number;
  z: number;
  scale: number;
  rot: number;
}

interface Manifest {
  assets: Array<{
    id: string;
    kind: string;
    height_m: number;
    crown_radius_m?: number;
    files: { lod0: string; lod1?: string | null; impostor_color?: string | null; impostor_normal?: string | null };
    impostor?: { frames: number; worldWidth: number; worldHeight: number; pivotY: number } | null;
  }>;
}

interface Part {
  geometry: BufferGeometry;
  material: Material;
  local: Matrix4;
  mesh: InstancedMesh;
}

interface Species {
  id: string;
  kind: string;
  height: number;
  lod: Part[][]; // [lod0 parts, lod1 parts]
  impostor: InstancedMesh | null;
  ranges: [number, number, number]; // max distance of lod0, lod1, impostor
  items: PlantInstance[];
  mats: Matrix4[];
}

const BASE = './models/vegetation/';

/** wind on leaf cards: a slow sway of the whole crown plus a faster flutter per card */
function addWind(m: MeshStandardMaterial, uniforms: { uTime: { value: number }; uWind: { value: number } }): void {
  m.onBeforeCompile = (sh) => {
    sh.uniforms.uTime = uniforms.uTime;
    sh.uniforms.uWind = uniforms.uWind;
    sh.vertexShader = sh.vertexShader
      .replace('#include <common>', '#include <common>\nattribute vec4 _wind;\nuniform float uTime;\nuniform float uWind;')
      .replace(
        '#include <begin_vertex>',
        `#include <begin_vertex>
        {
          vec3 pivot = vec3(0.0);
          #ifdef USE_INSTANCING
            pivot = instanceMatrix[3].xyz;
          #endif
          float ph = dot(pivot.xz, vec2(0.031, 0.047));
          float h = _wind.x * _wind.x;
          float sway = sin(uTime * 0.9 + ph) * 0.6 + sin(uTime * 1.7 + ph * 1.3) * 0.25;
          transformed.x += sway * h * 0.06 * uWind;
          transformed.z += cos(uTime * 0.7 + ph) * h * 0.04 * uWind;
          float fl = sin(uTime * 6.0 + _wind.z * 6.2831 + ph) * _wind.w * _wind.y;
          transformed += normal * fl * 0.035 * uWind;
        }`,
      );
  };
  m.customProgramCacheKey = () => 'px-wind';
}

const IMPOSTOR_VERT = /* glsl */ `
  #include <common>
  #include <fog_pars_vertex>
  uniform float uFrames;
  uniform vec2 uSize; // world width, height
  uniform float uPivot;
  varying vec2 vUv;
  varying float vFrameA;
  varying float vFrameB;
  varying float vMix;
  varying float vYaw;
  void main() {
    vec3 pos = instanceMatrix[3].xyz;
    float sc = length(instanceMatrix[0].xyz);
    float yaw = atan(instanceMatrix[0].z, instanceMatrix[0].x) * -1.0;
    vYaw = yaw;
    vec3 toCam = cameraPosition - pos;
    vec3 dirW = normalize(vec3(toCam.x, 0.0, toCam.z));
    // camera azimuth in the tree's object frame → atlas frame (frame k seen from (sin a, 0, cos a), a = 45° k)
    float c = cos(-yaw), s = sin(-yaw);
    vec3 dirO = vec3(c * dirW.x + s * dirW.z, 0.0, -s * dirW.x + c * dirW.z);
    float a = atan(dirO.x, dirO.z);
    float f = mod(a / (6.2831853 / uFrames) + uFrames, uFrames);
    vFrameA = floor(f);
    vFrameB = mod(vFrameA + 1.0, uFrames);
    vMix = smoothstep(0.25, 0.75, fract(f));
    vec3 right = normalize(cross(vec3(0.0, 1.0, 0.0), dirW));
    vec2 q = position.xy; // unit quad, x ∈ [-0.5, 0.5], y ∈ [0, 1]
    vec3 world = pos + right * q.x * uSize.x * sc + vec3(0.0, (q.y - uPivot) * uSize.y * sc, 0.0);
    vUv = vec2(q.x + 0.5, q.y);
    vec4 mvPosition = viewMatrix * vec4(world, 1.0);
    gl_Position = projectionMatrix * mvPosition;
    #include <fog_vertex>
  }
`;

const IMPOSTOR_FRAG = /* glsl */ `
  #include <common>
  #include <fog_pars_fragment>
  uniform sampler2D uColor;
  uniform sampler2D uNormal;
  uniform float uFrames;
  uniform vec3 uSunDir;
  uniform vec3 uSunColor;
  uniform vec3 uSky;
  uniform vec3 uGround;
  varying vec2 vUv;
  varying float vFrameA;
  varying float vFrameB;
  varying float vMix;
  varying float vYaw;
  vec4 frame(sampler2D t, float k) { return texture2D(t, vec2((k + vUv.x) / uFrames, vUv.y)); }
  void main() {
    vec4 ca = frame(uColor, vFrameA);
    vec4 cb = frame(uColor, vFrameB);
    vec4 col = mix(ca, cb, vMix);
    if (col.a < 0.5) discard;
    vec3 n = normalize(mix(frame(uNormal, vFrameA).xyz, frame(uNormal, vFrameB).xyz, vMix) * 2.0 - 1.0);
    float c = cos(vYaw), s = sin(vYaw);
    n = vec3(c * n.x + s * n.z, n.y, -s * n.x + c * n.z);
    float sun = max(dot(n, uSunDir), 0.0);
    vec3 amb = mix(uGround, uSky, n.y * 0.5 + 0.5);
    vec3 lit = col.rgb * (amb + uSunColor * sun * 0.85);
    gl_FragColor = vec4(lit, 1.0);
    #include <tonemapping_fragment>
    #include <colorspace_fragment>
    #include <fog_fragment>
  }
`;

export class Vegetation {
  readonly group = new Group();
  private species = new Map<string, Species>();
  private wind = { uTime: { value: 0 }, uWind: { value: 1 } };
  private impostorMats: ShaderMaterial[] = [];
  private acc = 1;
  private last = new Vector3(1e9, 0, 0);
  private tmp = new Matrix4();
  ready = false;

  constructor(private quality: { tier: string; msaa: number }) {
    this.group.name = 'vegetation';
  }

  async load(): Promise<string[]> {
    let manifest: Manifest;
    try {
      manifest = (await (await fetch(`${BASE}manifest.json`)).json()) as Manifest;
    } catch {
      console.warn('[PARALLAX] vegetation manifest unavailable');
      return [];
    }
    const tl = new TextureLoader();
    const lowTier = this.quality.tier === 'low';
    await Promise.all(
      manifest.assets.map(async (a) => {
        try {
          const lod0 = await this.parts(a.files.lod0);
          const lod1 = a.files.lod1 ? await this.parts(a.files.lod1) : [];
          let impostor: InstancedMesh | null = null;
          if (a.impostor && a.files.impostor_color && a.files.impostor_normal) {
            const [ct, nt] = await Promise.all([tl.loadAsync(BASE + a.files.impostor_color), tl.loadAsync(BASE + a.files.impostor_normal)]);
            ct.colorSpace = SRGBColorSpace;
            const mat = this.impostorMaterial(ct, nt, a.impostor.frames, a.impostor.worldWidth, a.impostor.worldHeight, a.impostor.pivotY);
            const quad = new PlaneGeometry(1, 1);
            quad.translate(0, 0.5, 0);
            impostor = new InstancedMesh(quad, mat, 1);
            impostor.count = 0;
            impostor.frustumCulled = false;
            impostor.instanceMatrix.setUsage(DynamicDrawUsage);
            this.group.add(impostor);
          }
          const tree = a.kind === 'tree';
          const near = tree ? (lowTier ? 45 : 75) : a.kind === 'grass' ? (lowTier ? 28 : 45) : a.kind === 'rock' ? 400 : lowTier ? 70 : 120;
          const mid = tree ? (lowTier ? 180 : 300) : near;
          this.species.set(a.id, {
            id: a.id,
            kind: a.kind,
            height: a.height_m,
            lod: [lod0, lod1.length ? lod1 : lod0],
            impostor,
            ranges: [near, mid, impostor ? 6000 : mid],
            items: [],
            mats: [],
          });
        } catch (e) {
          console.warn(`[PARALLAX] vegetation ${a.id} unavailable`, e);
        }
      }),
    );
    this.ready = true;
    return [...this.species.keys()];
  }

  has(id: string): boolean {
    return this.species.has(id);
  }

  heightOf(id: string): number {
    return this.species.get(id)?.height ?? 1;
  }

  private async parts(file: string): Promise<Part[]> {
    const gltf = await loadGLTF(BASE + file);
    gltf.scene.updateMatrixWorld(true);
    const parts: Part[] = [];
    gltf.scene.traverse((o) => {
      const m = o as Mesh;
      if (!m.isMesh) return;
      const mat = (m.material as MeshStandardMaterial).clone();
      if (mat.alphaTest > 0 || mat.transparent || m.geometry.getAttribute('_wind')) {
        mat.alphaTest = 0.5;
        mat.transparent = false;
        mat.side = DoubleSide;
        mat.alphaToCoverage = this.quality.msaa > 0;
      }
      if (m.geometry.getAttribute('_wind')) addWind(mat, this.wind);
      const mesh = new InstancedMesh(m.geometry, mat, 1);
      mesh.count = 0;
      mesh.frustumCulled = false;
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      mesh.instanceMatrix.setUsage(DynamicDrawUsage);
      this.group.add(mesh);
      parts.push({ geometry: m.geometry, material: mat, local: m.matrixWorld.clone(), mesh });
    });
    return parts;
  }

  private impostorMaterial(ct: Texture, nt: Texture, frames: number, w: number, h: number, pivot: number): ShaderMaterial {
    const m = new ShaderMaterial({
      uniforms: UniformsUtils.merge([
        UniformsLib.fog,
        {
          uColor: { value: null },
          uNormal: { value: null },
          uFrames: { value: frames },
          uSize: { value: [w, h] },
          uPivot: { value: pivot },
          uSunDir: { value: new Vector3(0, 1, 0) },
          uSunColor: { value: new Color(1, 1, 1) },
          uSky: { value: new Color(0.3, 0.34, 0.42) },
          uGround: { value: new Color(0.1, 0.09, 0.08) },
        },
      ]),
      vertexShader: IMPOSTOR_VERT,
      fragmentShader: IMPOSTOR_FRAG,
      fog: true,
      side: DoubleSide,
    });
    m.uniforms.uColor.value = ct;
    m.uniforms.uNormal.value = nt;
    this.impostorMats.push(m);
    return m;
  }

  /** register plants; call `commit()` after all are added */
  add(list: PlantInstance[]): void {
    for (const p of list) {
      const sp = this.species.get(p.species);
      if (!sp) continue;
      sp.items.push(p);
    }
  }

  commit(): void {
    const q = new Quaternion();
    const up = new Vector3(0, 1, 0);
    for (const sp of this.species.values()) {
      sp.mats = sp.items.map((p) => new Matrix4().compose(new Vector3(p.x, p.y, p.z), q.setFromAxisAngle(up, p.rot), new Vector3(p.scale, p.scale, p.scale)));
      const n = sp.items.length;
      for (const lod of sp.lod)
        for (const part of lod)
          if (part.mesh.instanceMatrix.count < n) {
            const im = new InstancedMesh(part.geometry, part.material, Math.max(1, n));
            im.count = 0;
            im.frustumCulled = false;
            im.castShadow = part.mesh.castShadow;
            im.receiveShadow = true;
            im.instanceMatrix.setUsage(DynamicDrawUsage);
            this.group.remove(part.mesh);
            part.mesh.dispose();
            part.mesh = im;
            this.group.add(im);
          }
      if (sp.impostor && sp.impostor.instanceMatrix.count < n) {
        const im = new InstancedMesh(sp.impostor.geometry, sp.impostor.material, Math.max(1, n));
        im.count = 0;
        im.frustumCulled = false;
        this.group.remove(sp.impostor);
        sp.impostor = im;
        this.group.add(im);
      }
    }
    this.acc = 1;
    this.last.set(1e9, 0, 0);
  }

  /** lighting for the impostors (the 3D levels are lit by the scene) */
  setLight(sunDir: Vector3, sunColor: Color, sunIntensity: number, sky: Color, ground: Color): void {
    for (const m of this.impostorMats) {
      m.uniforms.uSunDir.value.copy(sunDir);
      m.uniforms.uSunColor.value.copy(sunColor).multiplyScalar(Math.min(1.2, sunIntensity / 3));
      m.uniforms.uSky.value.copy(sky);
      m.uniforms.uGround.value.copy(ground);
    }
  }

  update(dt: number, time: number, cam: Vector3): void {
    this.wind.uTime.value = time;
    this.acc += dt;
    const moved = cam.distanceToSquared(this.last);
    if (this.acc < 0.2 && moved < 9) return;
    if (moved < 0.04 && this.acc < 1.5) return;
    this.acc = 0;
    this.last.copy(cam);
    for (const sp of this.species.values()) {
      const [r0, r1, r2] = sp.ranges;
      const c = [0, 0, 0];
      const single = sp.lod[1] === sp.lod[0];
      const r0s = r0 * r0;
      const r1s = r1 * r1;
      const r2s = r2 * r2;
      for (let i = 0; i < sp.items.length; i++) {
        const p = sp.items[i];
        const dx = p.x - cam.x;
        const dz = p.z - cam.z;
        const dy = p.y - cam.y;
        const d2 = dx * dx + dz * dz + dy * dy * 0.25;
        let level = d2 < r0s ? 0 : d2 < r1s ? 1 : d2 < r2s ? 2 : 3;
        if (level === 1 && single) level = 0;
        if (level === 3) continue;
        if (level === 2 && !sp.impostor) continue;
        if (level < 2) {
          const parts = sp.lod[level];
          for (const part of parts) part.mesh.setMatrixAt(c[level], this.tmp.multiplyMatrices(sp.mats[i], part.local));
        } else sp.impostor!.setMatrixAt(c[2], sp.mats[i]);
        c[level]++;
      }
      for (const part of sp.lod[0]) {
        part.mesh.count = c[0];
        part.mesh.instanceMatrix.needsUpdate = true;
      }
      if (sp.lod[1] !== sp.lod[0])
        for (const part of sp.lod[1]) {
          part.mesh.count = c[1];
          part.mesh.castShadow = false;
          part.mesh.instanceMatrix.needsUpdate = true;
        }
      if (sp.impostor) {
        sp.impostor.count = c[2];
        sp.impostor.instanceMatrix.needsUpdate = true;
      }
    }
  }

  get instanceCount(): number {
    let n = 0;
    for (const sp of this.species.values()) n += sp.items.length;
    return n;
  }
}
