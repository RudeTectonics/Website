import {
  AdditiveBlending,
  BufferAttribute,
  BufferGeometry,
  CanvasTexture,
  Color,
  DoubleSide,
  LinearFilter,
  Matrix4,
  Mesh,
  PlaneGeometry,
  Points,
  ShaderMaterial,
  SRGBColorSpace,
  Vector3,
  type PerspectiveCamera,
} from 'three';
import { mulberry32 } from '../core/math';

/**
 * PARTICLE TRANSFORMATION SYSTEM (Phase 1.3, DESIGN_BIBLE §13)
 *
 * One fixed set of particles, each with two deterministic homes: a point on the outline of the typography
 * (sampled from the rendered letters) and a point on a visible edge of the city (sampled from the city's own
 * geometry, fx/EdgeCapture.ts). Every state is a pure function of a few uniforms, so the transformation is
 * repeatable, scrubbable and frame-rate independent; all motion is computed on the GPU in the vertex shader
 * (no per-frame CPU work, no buffer uploads).
 *
 *   1 organised typography   uDis = 0               particles sit on the letters (the type itself is a plane)
 *   2 fragmentation          uDis 0 → 0.4           letters break up left to right, word by word
 *   3 atmospheric dispersion uDis 0.4 → 1           fragments drift outward on a smooth flow field
 *   4 abstract movement      uDis = 1, uForm ≈ 0.2  the visitor is surrounded by slow graphite dust
 *   5 edge formation         uForm 0.2 → 0.85       each particle travels to its edge point, with a swirl that
 *                                                   dies away as it arrives (smootherstep, no overshoot)
 *   6 reconstruction         uForm → 1              the dust draws the city's lines
 *   7 materialisation        uReveal (wavefront)    particles give way to surfaces as the city becomes real
 *
 * Look: fine graphite dust, 1–2.5 px soft points, warm grey, additive at low intensity. No confetti, no colour.
 */

const VERT = /* glsl */ `
attribute vec3 aText;
attribute vec3 aTarget;
attribute vec4 aSeed; // x: fragmentation order (0..1, left to right), y,z: random, w: formation order
uniform float uTime, uDis, uForm, uSize, uPr, uRevR, uRevW;
uniform vec3 uRevC, uFwd;
varying float vA;
varying float vWarm;

vec3 flow(vec3 p, float t){
  vec3 q = p * 0.045;
  return vec3(
    sin(q.y * 1.7 + t * 0.31 + sin(q.z * 1.3 + t * 0.17)),
    sin(q.z * 1.5 + t * 0.27 + sin(q.x * 1.1 - t * 0.13)) * 0.6,
    sin(q.x * 1.6 + t * 0.29 + sin(q.y * 1.2 + t * 0.21)));
}
float ease(float x){ x = clamp(x, 0.0, 1.0); return x * x * x * (x * (x * 6.0 - 15.0) + 10.0); }

void main(){
  vec3 r = aSeed.yzz * vec3(1.0, 1.0, 0.0) + vec3(0.0, 0.0, fract(aSeed.y * 7.13 + aSeed.z * 3.7));
  vec3 dirOut = normalize(r - 0.5 + 1e-4);
  // 2–3: fragmentation then dispersion, staggered across the letters
  float a = ease((uDis * 1.45 - aSeed.x * 0.45) / 1.0);
  // the dust drifts outward and away, into the space of the city, rather than at the visitor
  vec3 side = dirOut - uFwd * dot(dirOut, uFwd);
  vec3 disp = flow(aText + dirOut * 9.0, uTime) * 6.0 * a
            + side * (a * a) * (8.0 + 16.0 * r.z)
            + uFwd * (a * a) * (14.0 + 60.0 * r.x * r.z)
            + vec3(0.0, 1.0, 0.0) * a * 2.0;
  vec3 p1 = aText + disp;
  // 5–6: formation; the swirl vanishes at both ends (b(1-b)) so departure and arrival are calm
  float b = ease((uForm * 1.35 - aSeed.w * 0.35));
  vec3 swirl = flow(mix(p1, aTarget, 0.5) * 0.25, uTime * 0.6) * b * (1.0 - b) * 4.0 * (10.0 + 0.04 * distance(p1, aTarget));
  vec3 p = mix(p1, aTarget, b) + swirl;
  vec4 mv = modelViewMatrix * vec4(p, 1.0);
  gl_Position = projectionMatrix * mv;
  float dist = -mv.z;
  // constant-ish screen size: fine dust near and far, a touch larger in flight
  gl_PointSize = clamp(uSize * uPr * (1.0 + 0.6 * a * (1.0 - b)) * (0.85 + 0.3 * r.z), 1.0, 3.2 * uPr);
  // 7: materialisation — revealed surfaces take over from the dust
  float rev = smoothstep(uRevR - uRevW * 0.15, uRevR - uRevW * 0.85, distance(aTarget, uRevC));
  vA = (0.55 + 0.45 * r.x) * mix(1.0, 0.55, a * (1.0 - b)) * (1.0 - (1.0 - rev) * b) * smoothstep(2.0, 14.0, dist);
  vWarm = b;
}
`;

const FRAG = /* glsl */ `
uniform float uOpacity;
uniform vec3 uDust, uLit;
varying float vA;
varying float vWarm;
void main(){
  float d = length(gl_PointCoord - 0.5);
  float s = smoothstep(0.5, 0.0, d);
  float a = s * s * vA * uOpacity;
  if (a < 0.003) discard;
  gl_FragColor = vec4(mix(uDust, uLit, vWarm) * a, 1.0);
}
`;

/** the type itself, drawn on a plane at the particles' text positions; dissolves with the same stagger */
const TYPE_VERT = /* glsl */ `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`;
const TYPE_FRAG = /* glsl */ `
uniform sampler2D map;
uniform float uTitle, uLine, uDis, uSplit;
varying vec2 vUv;
float th(vec2 p){ p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
void main(){
  vec4 t = texture2D(map, vUv);
  float isLine = step(vUv.y, uSplit);
  float show = mix(uTitle, uLine, isLine);
  // per-letter fragmentation, matching the particles' order (left to right, a little noise)
  float order = vUv.x * 0.8 + th(floor(vUv * vec2(180.0, 60.0))) * 0.2;
  float gone = smoothstep(order * 0.45, order * 0.45 + 0.18, uDis * 1.45 - 0.05);
  float a = t.a * show * (1.0 - gone);
  if (a < 0.003) discard;
  gl_FragColor = vec4(t.rgb, a);
}
`;

export interface TypeSpec {
  title: string;
  line: string;
}

export class ParticleField {
  readonly points: Points;
  readonly type: Mesh;
  readonly material: ShaderMaterial;
  readonly typeMaterial: ShaderMaterial;
  readonly count: number;
  private geometry = new BufferGeometry();
  private canvas = document.createElement('canvas');

  constructor(count: number) {
    this.count = count;
    const z = new Float32Array(count * 3);
    this.geometry.setAttribute('position', new BufferAttribute(new Float32Array(count * 3), 3));
    this.geometry.setAttribute('aText', new BufferAttribute(z, 3));
    this.geometry.setAttribute('aTarget', new BufferAttribute(new Float32Array(count * 3), 3));
    this.geometry.setAttribute('aSeed', new BufferAttribute(new Float32Array(count * 4), 4));
    this.material = new ShaderMaterial({
      uniforms: {
        uTime: { value: 0 },
        uDis: { value: 0 },
        uForm: { value: 0 },
        uSize: { value: 1.6 },
        uPr: { value: 1 },
        uOpacity: { value: 0 },
        uRevR: { value: -1 },
        uRevW: { value: 60 },
        uRevC: { value: new Vector3() },
        uFwd: { value: new Vector3(0, 0, -1) },
        uDust: { value: new Color(0.62, 0.58, 0.52) },
        uLit: { value: new Color(1.0, 0.82, 0.58) },
      },
      vertexShader: VERT,
      fragmentShader: FRAG,
      transparent: true,
      depthWrite: false,
      depthTest: true,
      blending: AdditiveBlending,
    });
    this.material.userData.noReveal = true;
    this.points = new Points(this.geometry, this.material);
    this.points.frustumCulled = false;
    this.points.renderOrder = 5;
    this.points.name = 'particle-field';

    this.canvas.width = 2048;
    this.canvas.height = 768;
    const tex = new CanvasTexture(this.canvas);
    tex.colorSpace = SRGBColorSpace;
    tex.minFilter = LinearFilter;
    tex.generateMipmaps = false;
    this.typeMaterial = new ShaderMaterial({
      uniforms: { map: { value: tex }, uTitle: { value: 0 }, uLine: { value: 0 }, uDis: { value: 0 }, uSplit: { value: 0.4 } },
      vertexShader: TYPE_VERT,
      fragmentShader: TYPE_FRAG,
      transparent: true,
      depthWrite: false,
      side: DoubleSide,
      toneMapped: false,
    });
    this.typeMaterial.userData.noReveal = true;
    this.type = new Mesh(new PlaneGeometry(1, 1), this.typeMaterial);
    this.type.renderOrder = 6;
    this.type.frustumCulled = false;
    this.type.name = 'intro-type';
  }

  /**
   * Draw the typography and sample the particles' text homes from it. `place` maps the plane's local frame
   * (x right, y up, metres, centred) to the world; `width` is the plane's width in metres.
   */
  async setType(spec: TypeSpec, place: Matrix4, width: number): Promise<void> {
    const c = this.canvas;
    const g = c.getContext('2d', { willReadFrequently: true })!;
    try {
      await Promise.all([document.fonts.load('300 160px Jost'), document.fonts.load('italic 300 60px "Cormorant Garamond"')]);
    } catch {
      /* fonts unavailable: the system fallback is used */
    }
    g.clearRect(0, 0, c.width, c.height);
    g.fillStyle = '#ece6dc';
    g.textAlign = 'center';
    g.textBaseline = 'middle';
    // the name: light, wide, monumental; letter-spacing set by hand (canvas letterSpacing is not universal)
    const title = spec.title.split('');
    g.font = '300 190px Jost, "Helvetica Neue", Arial, sans-serif';
    const track = 118;
    const widths = title.map((ch) => g.measureText(ch).width);
    const total = widths.reduce((s, w) => s + w, 0) + track * (title.length - 1);
    let x = (c.width - total) / 2;
    g.textAlign = 'left';
    title.forEach((ch, i) => {
      g.fillText(ch, x, c.height * 0.33);
      x += widths[i] + track;
    });
    // the statement: a quiet italic serif beneath
    g.textAlign = 'center';
    g.font = 'italic 300 58px "Cormorant Garamond", Georgia, serif';
    g.fillStyle = '#d9d2c6';
    g.fillText(spec.line, c.width / 2, c.height * 0.74);
    (this.typeMaterial.uniforms.map.value as CanvasTexture).needsUpdate = true;
    this.typeMaterial.uniforms.uSplit.value = 0.45; // uv.y below this is the statement (the canvas is flipped)

    const height = (width * c.height) / c.width;
    this.type.scale.set(width, height, 1);
    this.type.matrixAutoUpdate = false;
    this.type.matrix.copy(place).multiply(new Matrix4().makeScale(width, height, 1));
    this.type.matrixWorldNeedsUpdate = true;

    // sample the letters: pixels with ink, chosen deterministically
    const img = g.getImageData(0, 0, c.width, c.height).data;
    const ink: number[] = [];
    for (let py = 0; py < c.height; py += 1) for (let px = 0; px < c.width; px += 1) if (img[(py * c.width + px) * 4 + 3] > 120) ink.push(px, py);
    const rnd = mulberry32(1913);
    const aText = this.geometry.attributes.aText.array as Float32Array;
    const aSeed = this.geometry.attributes.aSeed.array as Float32Array;
    const v = new Vector3();
    const n = ink.length / 2;
    for (let i = 0; i < this.count; i++) {
      const k = Math.floor(rnd() * n) * 2;
      const u = (ink[k] + rnd()) / c.width;
      const w = (ink[k + 1] + rnd()) / c.height;
      v.set((u - 0.5) * width, (0.5 - w) * height, (rnd() - 0.5) * 0.08).applyMatrix4(place);
      aText.set([v.x, v.y, v.z], i * 3);
      aSeed[i * 4] = u * 0.8 + rnd() * 0.2;
      aSeed[i * 4 + 1] = rnd();
      aSeed[i * 4 + 2] = rnd();
    }
    this.geometry.attributes.aText.needsUpdate = true;
    this.geometry.attributes.aSeed.needsUpdate = true;
  }

  /** the particles' city homes (world positions, any count: reused cyclically) and their formation order */
  setTargets(points: Float32Array, eye: Vector3): void {
    const m = points.length / 3;
    const aTarget = this.geometry.attributes.aTarget.array as Float32Array;
    const aSeed = this.geometry.attributes.aSeed.array as Float32Array;
    const rnd = mulberry32(77);
    let near = Infinity;
    let far = 0;
    const d = new Float32Array(this.count);
    for (let i = 0; i < this.count; i++) {
      const k = m ? (i % m) * 3 : 0;
      const j = rnd() * 0.25;
      aTarget[i * 3] = (points[k] ?? 0) + (rnd() - 0.5) * j;
      aTarget[i * 3 + 1] = (points[k + 1] ?? 0) + (rnd() - 0.5) * j;
      aTarget[i * 3 + 2] = (points[k + 2] ?? 0) + (rnd() - 0.5) * j;
      d[i] = Math.hypot(aTarget[i * 3] - eye.x, aTarget[i * 3 + 1] - eye.y, aTarget[i * 3 + 2] - eye.z);
      near = Math.min(near, d[i]);
      far = Math.max(far, d[i]);
    }
    // the nearest architecture is drawn first, the horizon last
    const span = Math.max(1, Math.log(far + 1) - Math.log(near + 1));
    for (let i = 0; i < this.count; i++) aSeed[i * 4 + 3] = Math.min(1, ((Math.log(d[i] + 1) - Math.log(near + 1)) / span) * 0.85 + rnd() * 0.15);
    this.geometry.attributes.aTarget.needsUpdate = true;
    this.geometry.attributes.aSeed.needsUpdate = true;
  }

  set(u: { time?: number; dis?: number; form?: number; opacity?: number; title?: number; line?: number; revR?: number; revW?: number; revC?: Vector3; fwd?: Vector3 }): void {
    const m = this.material.uniforms;
    if (u.time !== undefined) m.uTime.value = u.time;
    if (u.dis !== undefined) {
      m.uDis.value = u.dis;
      this.typeMaterial.uniforms.uDis.value = u.dis;
    }
    if (u.form !== undefined) m.uForm.value = u.form;
    if (u.opacity !== undefined) m.uOpacity.value = u.opacity;
    if (u.title !== undefined) this.typeMaterial.uniforms.uTitle.value = u.title;
    if (u.line !== undefined) this.typeMaterial.uniforms.uLine.value = u.line;
    if (u.revR !== undefined) m.uRevR.value = u.revR;
    if (u.revW !== undefined) m.uRevW.value = u.revW;
    if (u.revC) m.uRevC.value.copy(u.revC);
    if (u.fwd) m.uFwd.value.copy(u.fwd).normalize();
  }

  setPixelRatio(pr: number, camera: PerspectiveCamera): void {
    this.material.uniforms.uPr.value = pr * Math.min(1.6, Math.max(0.8, innerHeight / 900));
    void camera;
  }

  dispose(): void {
    this.geometry.dispose();
    this.material.dispose();
    this.typeMaterial.dispose();
    (this.typeMaterial.uniforms.map.value as CanvasTexture).dispose();
  }
}
