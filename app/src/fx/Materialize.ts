import {
  Box3,
  BufferAttribute,
  BufferGeometry,
  EdgesGeometry,
  LineSegments,
  Matrix4,
  Mesh,
  NormalBlending,
  ShaderMaterial,
  Vector2,
  Vector3,
  Vector4,
  type Camera,
  type Material,
  type Object3D,
  type WebGLProgramParametersWithUniforms,
} from 'three';
import { clamp, mulberry32, smoothstep } from '../core/math';

/**
 * SKETCH-TO-REALITY ENGINE (Phase 1.3, DESIGN_BIBLE §12)
 *
 * Imagination → Sketch → Geometry → Material → Reality, on the city's own geometry: no second model, no mesh
 * swap. One shader layer is injected into every lit material of the city. Each fragment works out its own
 * progress p (0..1) from two sources, and takes the lower:
 *
 *  - the reveal wavefront, used by the opening: a sphere of radius R around a point; fragments inside are
 *    real, a band of width W at its edge is in transition, everything outside is not yet imagined;
 *  - materialisation volumes, one per transformable building: a box and a value M driven by the visitor's
 *    distance (MaterializeController). Inside the box, p rises from the ground up (with a little noise), so
 *    the building develops floor by floor rather than all at once.
 *
 * What p means on a surface (the four states of the brief):
 *    p ≈ 0      imagination  — no surface at all; only the graphite lines of SketchLines exist
 *    0 → 0.4    development  — the surface appears as a white architectural model, dithered in (no sorting)
 *                              with floor plates and a curtain-wall grid drawn into it
 *    0.5 → 0.9  materialisation — base colour, roughness and metal take over from the model
 *    0.85 → 1   reality      — interiors light up; the lines have faded to nothing
 *
 * Artistic state is separate from loading: a volume is registered only after its geometry is loaded and its
 * shaders are compiled (Experience.init), so nothing here hides an asset that is still arriving.
 */

export const MAX_VOLUMES = 8;

/** shared uniforms: every patched material holds references to these same objects */
export const REVEAL = {
  pxRev: { value: new Vector4(0, 0, 0, 1e6) },
  /** x: band width (m), y: on (0/1), z: time */
  pxRevP: { value: new Vector4(60, 0, 0, 0) },
  pxVolMin: { value: Array.from({ length: MAX_VOLUMES }, () => new Vector3()) },
  pxVolMax: { value: Array.from({ length: MAX_VOLUMES }, () => new Vector3()) },
  pxVolM: { value: new Array<number>(MAX_VOLUMES).fill(1) },
  pxVolN: { value: 0 },
  /** for materials without a world-position varying (custom shaders): reconstruct from depth */
  pxInvVP: { value: new Matrix4() },
  pxRes: { value: new Vector2(1, 1) },
};

const REVEAL_DECL = /* glsl */ `
uniform vec4 pxRev;
uniform vec4 pxRevP;
uniform vec3 pxVolMin[${MAX_VOLUMES}];
uniform vec3 pxVolMax[${MAX_VOLUMES}];
uniform float pxVolM[${MAX_VOLUMES}];
uniform int pxVolN;
float pxIgn(vec2 p){ return fract(52.9829189 * fract(dot(p, vec2(0.06711056, 0.00583715)))); }
float pxHash3(vec3 p){ p = fract(p * 0.3183099 + 0.1); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
float pxNoise3(vec3 x){
  vec3 i = floor(x); vec3 f = fract(x); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(mix(pxHash3(i), pxHash3(i + vec3(1,0,0)), f.x), mix(pxHash3(i + vec3(0,1,0)), pxHash3(i + vec3(1,1,0)), f.x), f.y),
             mix(mix(pxHash3(i + vec3(0,0,1)), pxHash3(i + vec3(1,0,1)), f.x), mix(pxHash3(i + vec3(0,1,1)), pxHash3(i + vec3(1,1,1)), f.x), f.y), f.z);
}
float pxProgress(vec3 w){
  float p = 1.0;
  float n = pxNoise3(w * 0.11) * 0.65 + pxNoise3(w * 0.37) * 0.35;
  if (pxRevP.y > 0.5) {
    float d = length(w - pxRev.xyz) + (n - 0.5) * pxRevP.x * 0.8;
    p = clamp((pxRev.w - d) / pxRevP.x, 0.0, 1.0);
  }
  for (int i = 0; i < ${MAX_VOLUMES}; i++) {
    if (i >= pxVolN) break;
    vec3 lo = pxVolMin[i]; vec3 hi = pxVolMax[i];
    if (all(greaterThan(w, lo)) && all(lessThan(w, hi))) {
      float h = clamp((w.y - lo.y) / max(hi.y - lo.y, 1.0), 0.0, 1.0);
      float k = h * 0.8 + n * 0.2;
      p = min(p, clamp(pxVolM[i] * 1.3 - 0.3 * k, 0.0, 1.0));
    }
  }
  return p;
}
`;

/** surface states from p, shared by every patched material */
const STATE_BEGIN = /* glsl */ `
  float pxP = pxProgress(vPxRW);
  if (pxP < 0.999) {
    float pxCov = smoothstep(0.02, 0.4, pxP);
    if (pxIgn(gl_FragCoord.xy) >= pxCov) discard;
  }
  float pxClay = 1.0 - smoothstep(0.5, 0.88, pxP);
`;

const CLAY = /* glsl */ `
  #ifndef PX_NO_CLAY
  if (pxClay > 0.001) {
    vec3 pxGN = normalize(cross(dFdx(vPxRW), dFdy(vPxRW)));
    float pxWallK = 1.0 - abs(pxGN.y);
    // the model's drawing: floor plates every 4.2 m, a 3 m curtain-wall module on the façades
    float pxFloor = 1.0 - smoothstep(0.0, 0.045, abs(fract(vPxRW.y / 4.2 + 0.5) - 0.5));
    float pxH = abs(pxGN.x) > abs(pxGN.z) ? vPxRW.z : vPxRW.x;
    float pxMul = 1.0 - smoothstep(0.0, 0.03, abs(fract(pxH / 3.0 + 0.5) - 0.5));
    vec3 pxModel = vec3(0.80, 0.785, 0.75) * (1.0 - pxWallK * max(pxFloor * 0.32, pxMul * 0.18));
    diffuseColor.rgb = mix(diffuseColor.rgb, pxModel, pxClay);
    diffuseColor.a = mix(diffuseColor.a, 1.0, pxClay);
    roughnessFactor = mix(roughnessFactor, 0.92, pxClay);
    #ifdef PX_HAS_METALNESS
    metalnessFactor = mix(metalnessFactor, 0.0, pxClay);
    #endif
  }
  #endif
`;

function patchStandard(sh: WebGLProgramParametersWithUniforms, noClay: boolean): void {
  if (sh.fragmentShader.includes('pxProgress')) return;
  Object.assign(sh.uniforms, REVEAL);
  sh.vertexShader = sh.vertexShader
    .replace('#include <common>', '#include <common>\nvarying vec3 vPxRW;')
    .replace(
      '#include <project_vertex>',
      `#include <project_vertex>
      vec4 pxRW4 = vec4(transformed, 1.0);
      #ifdef USE_INSTANCING
        pxRW4 = instanceMatrix * pxRW4;
      #endif
      vPxRW = (modelMatrix * pxRW4).xyz;`,
    );
  const hasMetal = sh.fragmentShader.includes('metalnessmap_fragment');
  // the white-model state needs a physically based surface; foliage cards (alpha-tested) only dither in
  const pbr = sh.fragmentShader.includes('roughnessmap_fragment');
  let fs = sh.fragmentShader
    .replace('#include <common>', `#include <common>\nvarying vec3 vPxRW;\n${hasMetal ? '#define PX_HAS_METALNESS' : ''}\n${noClay || !pbr ? '#define PX_NO_CLAY' : ''}\n${REVEAL_DECL}`)
    .replace('#include <clipping_planes_fragment>', `#include <clipping_planes_fragment>\n${STATE_BEGIN}`);
  if (pbr) {
    fs = fs
      .replace('#include <normal_fragment_begin>', `${CLAY}\n#include <normal_fragment_begin>`)
      .replace('#include <lights_fragment_begin>', 'totalEmissiveRadiance *= 1.0 - pxClay;\n#include <lights_fragment_begin>');
  }
  sh.fragmentShader = fs;
}

/**
 * For custom shaders (vegetation impostors, water, light pools): the fragment's world position is rebuilt from
 * its depth, so no vertex change is needed. Only the coverage (dithered appearance) applies.
 */
export const REVEAL_FRAGMENT_DECL = /* glsl */ `
uniform mat4 pxInvVP;
uniform vec2 pxRes;
${REVEAL_DECL}
vec3 pxWorldFromFrag(){
  vec4 c = vec4(gl_FragCoord.xy / pxRes * 2.0 - 1.0, gl_FragCoord.z * 2.0 - 1.0, 1.0);
  vec4 w = pxInvVP * c;
  return w.xyz / w.w;
}
`;
export const REVEAL_FRAGMENT_COVERAGE = /* glsl */ `
  {
    float pxP = (pxRevP.y > 0.5 || pxVolN > 0) ? pxProgress(pxWorldFromFrag()) : 1.0;
    if (pxP < 0.999 && pxIgn(gl_FragCoord.xy) >= smoothstep(0.02, 0.4, pxP)) discard;
  }
`;

/** Patch a ShaderMaterial in place: declarations after the precision header, coverage at the top of main. */
export function patchShaderMaterial(m: ShaderMaterial): void {
  if (m.fragmentShader.includes('pxProgress') || m.userData.noReveal) return;
  Object.assign(m.uniforms, REVEAL);
  const fs = m.fragmentShader;
  const i = fs.indexOf('void main');
  const open = fs.indexOf('{', i);
  m.fragmentShader = fs.slice(0, i) + REVEAL_FRAGMENT_DECL + '\n' + fs.slice(i, open + 1) + REVEAL_FRAGMENT_COVERAGE + fs.slice(open + 1);
  m.needsUpdate = true;
}

const PATCHABLE = new Set(['MeshStandardMaterial', 'MeshPhysicalMaterial', 'MeshBasicMaterial', 'MeshLambertMaterial', 'MeshPhongMaterial', 'LineBasicMaterial', 'LineDashedMaterial', 'PointsMaterial']);

/** Inject the reveal layer into every lit material under `root`. Call before the first compile. */
export function installReveal(root: Object3D): number {
  const seen = new Set<Material>();
  root.traverse((o) => {
    const mats = (o as Mesh).material;
    if (!mats) return;
    for (const m of Array.isArray(mats) ? mats : [mats]) {
      if (seen.has(m) || m.userData.noReveal) continue;
      seen.add(m);
      if ((m as ShaderMaterial).isShaderMaterial) {
        patchShaderMaterial(m as ShaderMaterial);
        continue;
      }
      if (!PATCHABLE.has(m.type)) continue;
      const noClay = m.alphaTest > 0;
      const prev = m.onBeforeCompile;
      const prevKey = m.customProgramCacheKey.bind(m);
      m.onBeforeCompile = (sh, r) => {
        prev?.call(m, sh, r);
        patchStandard(sh, noClay);
      };
      m.customProgramCacheKey = () => `${prevKey()}|px-reveal${noClay ? '-nc' : ''}`;
      m.needsUpdate = true;
    }
  });
  return seen.size;
}

/** keep the depth-reconstruction uniforms in step with the camera and the render target */
export function updateRevealCamera(camera: Camera, width: number, height: number): void {
  REVEAL.pxInvVP.value.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse).invert();
  REVEAL.pxRes.value.set(width, height);
}

// ------------------------------------------------------------------------------------------------ sketch lines

const LINE_VERT = /* glsl */ `
attribute float aOrder;
attribute float aExt;
attribute float aArc;
uniform float uDraw;
uniform float uAlpha;
varying float vVis;
varying float vExt;
varying float vArc;
varying float vDepth;
void main(){
  vec4 mv = modelViewMatrix * vec4(position, 1.0);
  gl_Position = projectionMatrix * mv;
  // an edge is drawn when the pencil reaches it: lower and structural lines first
  vVis = smoothstep(aOrder, aOrder + 0.05, uDraw);
  vExt = aExt;
  vArc = aArc;
  vDepth = -mv.z;
}`;

const LINE_FRAG = /* glsl */ `
uniform float uAlpha;
uniform vec3 uColor;
varying float vVis;
varying float vExt;
varying float vArc;
varying float vDepth;
float lh(float x){ return fract(sin(x * 12.9898) * 43758.5453); }
float ln(float x){ float i = floor(x); float f = fract(x); return mix(lh(i), lh(i + 1.0), f * f * (3.0 - 2.0 * f)); }
void main(){
  // graphite: pressure varies along the stroke; construction overshoots fade past the corner
  float pressure = 0.62 + 0.38 * ln(vArc * 0.35) * (0.7 + 0.3 * ln(vArc * 2.7 + 9.0));
  float ext = 1.0 - smoothstep(0.0, 1.0, vExt);
  float far = 1.0 - smoothstep(700.0, 2000.0, vDepth) * 0.5;
  float a = uAlpha * vVis * pressure * mix(0.35, 1.0, ext) * far;
  if (a < 0.004) discard;
  gl_FragColor = vec4(uColor, a);
}`;

/**
 * The graphite drawing of a building: its feature edges (the same geometry as the surfaces), each extended a
 * little past its corners like an architect's construction line, drawn in order from the ground up.
 */
export class SketchLines {
  readonly lines: LineSegments;
  readonly material: ShaderMaterial;

  constructor(root: Object3D, opts: { threshold?: number; maxSegments?: number; seed?: number } = {}) {
    root.updateMatrixWorld(true);
    const box = new Box3().setFromObject(root);
    const rnd = mulberry32(opts.seed ?? 7);
    const pos: number[] = [];
    const order: number[] = [];
    const ext: number[] = [];
    const arc: number[] = [];
    const a = new Vector3();
    const b = new Vector3();
    const dir = new Vector3();
    const segs: Array<[Vector3, Vector3]> = [];
    root.traverse((o) => {
      const mesh = o as Mesh;
      if (!mesh.isMesh || !mesh.geometry?.attributes.position) return;
      const eg = new EdgesGeometry(mesh.geometry, opts.threshold ?? 28);
      const p = eg.attributes.position;
      for (let i = 0; i < p.count; i += 2) {
        a.fromBufferAttribute(p, i).applyMatrix4(mesh.matrixWorld);
        b.fromBufferAttribute(p, i + 1).applyMatrix4(mesh.matrixWorld);
        if (a.distanceToSquared(b) < 0.25) continue; // sub-0.5 m detail is not drawn
        segs.push([a.clone(), b.clone()]);
      }
      eg.dispose();
    });
    // the longest lines first if there are too many (they carry the drawing)
    const max = opts.maxSegments ?? 40000;
    if (segs.length > max) segs.sort((s, t) => t[0].distanceToSquared(t[1]) - s[0].distanceToSquared(s[1])).length = max;
    const h = Math.max(box.max.y - box.min.y, 1);
    for (const [p0, p1] of segs) {
      const len = p0.distanceTo(p1);
      dir.subVectors(p1, p0).divideScalar(len);
      const o = clamp(((p0.y + p1.y) * 0.5 - box.min.y) / h, 0, 1) * 0.85 + rnd() * 0.15;
      const over = Math.min(2.2, len * 0.1) * (0.5 + rnd());
      const s0 = p0.clone().addScaledVector(dir, -over);
      const s1 = p1.clone().addScaledVector(dir, over);
      const base = rnd() * 100;
      // overshoot, line, overshoot
      const push = (q: Vector3, e: number, t: number) => {
        pos.push(q.x, q.y, q.z);
        order.push(o);
        ext.push(e);
        arc.push(base + t);
      };
      push(s0, 1, 0);
      push(p0, 0, over);
      push(p0, 0, over);
      push(p1, 0, over + len);
      push(p1, 0, over + len);
      push(s1, 1, over * 2 + len);
    }
    const g = new BufferGeometry();
    g.setAttribute('position', new BufferAttribute(new Float32Array(pos), 3));
    g.setAttribute('aOrder', new BufferAttribute(new Float32Array(order), 1));
    g.setAttribute('aExt', new BufferAttribute(new Float32Array(ext), 1));
    g.setAttribute('aArc', new BufferAttribute(new Float32Array(arc), 1));
    this.material = new ShaderMaterial({
      uniforms: { uDraw: { value: 0 }, uAlpha: { value: 0 }, uColor: { value: new Vector3(0.13, 0.125, 0.12) } },
      vertexShader: LINE_VERT,
      fragmentShader: LINE_FRAG,
      transparent: true,
      depthWrite: false,
      blending: NormalBlending,
    });
    this.material.userData.noReveal = true;
    this.lines = new LineSegments(g, this.material);
    this.lines.name = 'sketch-lines';
    this.lines.frustumCulled = false;
    this.lines.renderOrder = 2;
  }

  get segmentCount(): number {
    return this.lines.geometry.attributes.position.count / 6;
  }

  dispose(): void {
    this.lines.geometry.dispose();
    this.material.dispose();
  }
}

// ------------------------------------------------------------------------------------------------ controller

export interface MaterializeOptions {
  /** beyond this distance (m, from the visitor to the building's box) the building is a drawing */
  far: number;
  /** at this distance and closer it is fully real */
  near: number;
  /** keep the completed state for the visit (no repeated transformations); reset() clears it */
  latch?: boolean;
  /** extra distance before a non-latched building starts to return to the drawing (hysteresis, m) */
  hysteresis?: number;
  /** fastest change of M per second, so a fly-in still shows the whole transformation */
  rate?: number;
  /** the drawing state shown from far away (0 = lines only) */
  floor?: number;
}

interface Entry {
  id: string;
  index: number;
  box: Box3;
  sketch: SketchLines;
  opts: Required<MaterializeOptions>;
  m: number;
  peak: number;
  forced: number | null;
}

/** Drives each registered building's M from the visitor's distance, with latching, hysteresis and a rate limit. */
export class MaterializeController {
  private entries: Entry[] = [];
  /** while the opening runs the buildings hold their drawing state (the wavefront owns the scene) */
  paused = false;
  /** 0..1 per building: the opening lets a drawing appear only once its wavefront has reached it */
  private gate = new Map<string, number>();

  register(id: string, root: Object3D, parent: Object3D, opts: MaterializeOptions): Entry | null {
    if (this.entries.length >= MAX_VOLUMES) return null;
    root.updateMatrixWorld(true);
    const box = new Box3().setFromObject(root).expandByScalar(0.6);
    const sketch = new SketchLines(root, { seed: this.entries.length * 17 + 3 });
    parent.add(sketch.lines);
    const e: Entry = {
      id,
      index: this.entries.length,
      box,
      sketch,
      opts: { latch: true, hysteresis: 30, rate: 0.3, floor: 0, ...opts },
      m: 0,
      peak: 0,
      forced: null,
    };
    this.entries.push(e);
    REVEAL.pxVolMin.value[e.index].copy(box.min);
    REVEAL.pxVolMax.value[e.index].copy(box.max);
    REVEAL.pxVolN.value = this.entries.length;
    this.apply(e);
    return e;
  }

  /** target M for a distance (m) */
  private targetFor(e: Entry, d: number): number {
    const { far, near, floor, latch, hysteresis } = e.opts;
    let t = floor + (1 - floor) * smoothstep(far, near, d);
    if (latch) t = Math.max(t, e.peak);
    // receding (unlatched): follow the curve shifted outward by the hysteresis distance, but never above the
    // current state, so a small step back holds the building where it is instead of flickering
    else if (t < e.m) t = Math.min(e.m, Math.max(t, floor + (1 - floor) * smoothstep(far + hysteresis, near + hysteresis, d)));
    return t;
  }

  /** the opening's wavefront (centre, radius, band) gates each drawing; pass null to open every gate */
  gateByWavefront(c: Vector3 | null, r = 0, w = 1): void {
    for (const e of this.entries) {
      const d = c ? e.box.distanceToPoint(c) : -1e9;
      this.gate.set(e.id, c ? smoothstep(d, d + w, r) : 1);
      this.apply(e);
    }
  }

  update(dt: number, eye: Vector3): void {
    for (const e of this.entries) {
      if (this.paused) continue;
      const d = e.box.distanceToPoint(eye);
      const target = e.forced ?? this.targetFor(e, d);
      const step = e.opts.rate * dt;
      e.m += clamp(target - e.m, -step, step);
      if (e.opts.latch) e.peak = Math.max(e.peak, e.m);
      this.apply(e);
    }
  }

  private apply(e: Entry): void {
    REVEAL.pxVolM.value[e.index] = e.m;
    const u = e.sketch.material.uniforms;
    // the pencil draws during the first third; the lines give way as the material arrives
    u.uDraw.value = 0.18 + 1.0 * smoothstep(0.0, 0.32, e.m);
    u.uAlpha.value = 0.85 * (1 - smoothstep(0.62, 0.97, e.m)) * (this.gate.get(e.id) ?? 1);
    e.sketch.lines.visible = u.uAlpha.value > 0.002;
  }

  /** hold a building at a state (null releases it), e.g. for verification shots */
  force(id: string, m: number | null): void {
    const e = this.entries.find((x) => x.id === id);
    if (!e) return;
    e.forced = m;
    if (m !== null) {
      e.m = m;
      this.apply(e);
    }
  }

  /** replay: every building returns to its drawing */
  reset(): void {
    for (const e of this.entries) {
      e.m = 0;
      e.peak = 0;
      this.apply(e);
    }
  }

  state(id: string): number | null {
    return this.entries.find((x) => x.id === id)?.m ?? null;
  }

  get list(): ReadonlyArray<{ id: string; m: number; segments: number }> {
    return this.entries.map((e) => ({ id: e.id, m: e.m, segments: e.sketch.segmentCount }));
  }
}
