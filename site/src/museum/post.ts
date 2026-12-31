/**
 * The image (2 January 2027, the owner's "photorealistic rendering upgrade").
 *
 * Before, every material tone-mapped itself (AgX at the end of its own shader) into an 8-bit target: there was no HDR
 * image to take bloom from, and grading had to live in each shader. Now, in the museum, the world's materials write
 * linear, exposed radiance into a half-float target, and this module finishes the frame:
 *
 *   - a selective bloom from the brightest radiance only (lines of light, the sculpture, uplights, the sun on a
 *     floor), a mip chain of six levels with soft-knee thresholding and Karis averaging (no fireflies);
 *   - AgX tone mapping (the same function the materials used, so nothing shifts at the switch), then an art-directed
 *     grade for each light: The Light (neutral, a breath of warmth in the highlights) and The Dark (cooler shadows,
 *     warm highlights, a little more contrast, a deeper vignette);
 *   - a fine dither against banding in the 8-bit output.
 *
 * Surfaces that were authored in display values (the plaques and their lettering, the granite biography plaque, the
 * inscriptions, the light of the installation) pass their colour through toScene(), the exact inverse of the tone
 * mapping, so they finish as the colours they were drawn in. The artworks are drawn after this pass (engine.ts,
 * Pictures, `uPost`), multiplied into the finished paper behind them with a depth test of their own, so their colours
 * are exactly as photographed, as before.
 *
 * Where half-float render targets are unavailable the museum keeps the previous path (tone mapping in each material)
 * and this pass only copies.
 */
import * as THREE from 'three';

export const AGX_FN = /* glsl */`
vec3 agxContrast(vec3 x){ vec3 x2 = x * x; vec3 x4 = x2 * x2;
  return 15.5 * x4 * x2 - 40.14 * x4 * x + 31.96 * x4 - 6.868 * x2 * x + 0.4298 * x2 + 0.1191 * x - 0.00232; }
vec3 agxDisplay(vec3 v){
  const mat3 m = mat3(0.842479062253094, 0.0423282422610123, 0.0423756549057051, 0.0784335999999992, 0.878468636469772,
    0.0784336, 0.0792237451477643, 0.0791661274605434, 0.879142973793104);
  const mat3 mi = mat3(1.19687900512017, -0.0528968517574562, -0.0529716355144438, -0.0980208811401368, 1.15190312990417,
    -0.0980434501171241, -0.0990297440797205, -0.0989611768448433, 1.15107367264116);
  const float lo = -12.47393, hi = 4.026069;
  v = m * max(v, vec3(1e-10));
  v = clamp(log2(v), lo, hi);
  v = (v - lo) / (hi - lo);
  v = agxContrast(v);
  v = mi * v;
  // the look: a little more contrast around mid grey (Blender's "Medium High Contrast")
  v = clamp(v, 0.0, 1.0);
  v = mix(v, v * v * (3.0 - 2.0 * v), 0.22);
  return v;
}`;

/** set while the museum renders into the HDR target: 1 = materials write linear radiance */
export const HDRU = { uHDR: { value: 0 } };

/** every scene material: tone() ends a material that computes light; toScene() starts from a display colour */
export const SCENE_GLSL = AGX_FN + /* glsl */`
uniform float uHDR;
vec3 tone(vec3 v){ return uHDR > 0.5 ? v : agxDisplay(v); }
vec3 agxInverse(vec3 d){
  const mat3 miInv = mat3(0.842479062, 0.042328242, 0.042375655, 0.0784336, 0.878468636, 0.0784336, 0.079223745, 0.079166127, 0.879142974);
  const mat3 mInv = mat3(1.196879005, -0.052896852, -0.052971636, -0.098020881, 1.15190313, -0.09804345, -0.099029744, -0.098961177, 1.151073673);
  d = clamp(d, 0.0, 0.999);
  vec3 x = d;
  for (int i = 0; i < 4; i++) { vec3 f = x + 0.22 * (x * x * (3.0 - 2.0 * x) - x) - d; x = clamp(x - f / (0.78 + 1.32 * x * (1.0 - x)), 0.0, 1.0); }
  vec3 p = clamp(miInv * x, -0.00232, 0.9985);
  vec3 n = clamp(0.18 + p * 0.64, 0.0, 1.0);
  for (int i = 0; i < 8; i++) {
    vec3 n2 = n * n, n4 = n2 * n2;
    vec3 df = 93.0 * n4 * n - 200.7 * n4 + 127.84 * n2 * n - 20.604 * n2 + 0.8596 * n + 0.1191;
    n = clamp(n - (agxContrast(n) - p) / max(df, vec3(1e-3)), 0.0, 1.0);
  }
  return max(mInv * exp2(n * 16.499999 - 12.47393), 0.0);
}
vec3 toScene(vec3 d){ return uHDR > 0.5 ? agxInverse(d) : d; }`;

/** a fragment shader authored in display values, made to write scene radiance in the HDR target: its main() runs,
 *  then its colour passes through toScene() (the exact inverse of the tone mapping, so it finishes unchanged).
 *  With `emit`, for light that is added (additive blending): many such fragments sum, so each is decoded as light
 *  (display^2.2 x emit) rather than inverted one by one; overlaps then build toward white through the tone curve, and
 *  the brightest bloom, as light does */
export function sceneFS(fs: string, emit?: number) {
  const out = emit === undefined ? 'toScene(gl_FragColor.rgb)'
    : `(uHDR > 0.5 ? pow(max(gl_FragColor.rgb, 0.0), vec3(2.2)) * ${emit.toFixed(3)} : gl_FragColor.rgb)`;
  return SCENE_GLSL + '\n' + fs.replace(/void\s+main\s*\(\s*\)/, 'void displayMain()') +
    `\nvoid main(){ displayMain(); gl_FragColor.rgb = ${out}; }`;
}

/** the reflection probe of the room the visitor is in (probes.ts): a cube of the room's light as captured, the room's
 *  box for parallax correction, and the exposure it was captured at */
export const PROBE_U = {
  uProbe: { value: null as THREE.Texture | null },
  uProbeK: { value: 0 },                          // 0 .. 1: fades out while the next room is captured
  uProbeExp: { value: 1 },                        // the exposure the cube was captured at
  uProbeRel: { value: 1 },                        // the exposure now over that one
  uProbePos: { value: new THREE.Vector3() },
  uBoxMin: { value: new THREE.Vector3(1e5, 1e5, 1e5) },
  uBoxMax: { value: new THREE.Vector3(-1e5, -1e5, -1e5) },
};
export const PROBE_GLSL = /* glsl */`
uniform samplerCube uProbe; uniform float uProbeK, uProbeExp, uProbeRel; uniform vec3 uProbePos, uBoxMin, uBoxMax;
// how much of the probe a surface at p may take: all of it inside the room's box (with a margin), none outside
float probeIn(vec3 p){ vec3 a = step(uBoxMin - 0.3, p) * step(p, uBoxMax + 0.3); return a.x * a.y * a.z * uProbeK; }
// the room's light seen from p along R: the ray is carried to the room's box and the cube read toward that point
// (box projection), so a reflection lands where the wall really is rather than at infinity; blurred by lod
vec3 probeRaw(vec3 p, vec3 R, float lod){
  vec3 t1 = (uBoxMax - p) / R, t2 = (uBoxMin - p) / R;
  vec3 tf = max(t1, t2);
  float t = max(0.0, min(min(tf.x, tf.y), tf.z));
  return textureLod(uProbe, p + R * t - uProbePos, lod).rgb;
}
vec3 probeLight(vec3 p, vec3 R, float lod){ return probeRaw(p, R, lod) / uProbeExp; }      // unexposed, as the bake
vec3 probeShown(vec3 p, vec3 R, float lod){ return probeRaw(p, R, lod) * uProbeRel; }      // exposed, as on screen`;

/** uniforms of the finish shared by the final pass and the artworks drawn after it */
export const FU = {
  uGradeMix: { value: 0 },        // 0 The Light .. 1 The Dark
  uFinish: { value: 0 },          // the grade and bloom come in over a second when the museum begins
  uVignette: { value: 0.12 },
  uRes: { value: new THREE.Vector2(1, 1) },
};

/** AgX, then the grade of the light the visitor is in (display-referred in, display-referred out) */
export const FINISH = AGX_FN + /* glsl */`
uniform float uGradeMix, uFinish, uVignette; uniform vec2 uRes;
vec3 gradeOf(vec3 c, float k){
  float l = dot(c, vec3(0.2126, 0.7152, 0.0722));
  // split toning: shadows a breath cool, highlights a breath warm, stronger at night
  vec3 sh = mix(vec3(0.992, 1.0, 1.012), vec3(0.94, 0.985, 1.07), k);
  vec3 hi = mix(vec3(1.012, 1.0, 0.982), vec3(1.045, 1.0, 0.94), k);
  c *= mix(sh, hi, smoothstep(0.12, 0.78, l));
  // contrast: an S through mid grey that leaves the shadows' detail alone (it acts only above ~0.1), then saturation
  c = mix(c, c * c * (3.0 - 2.0 * c), mix(0.08, 0.16, k) * smoothstep(0.08, 0.35, c));
  float l2 = dot(c, vec3(0.2126, 0.7152, 0.0722));
  c = mix(vec3(l2), c, mix(1.03, 0.96, k));
  return clamp(c, 0.0, 1.0);
}
vec3 finishHDR(vec3 hdr){ vec3 d = agxDisplay(hdr); return mix(d, gradeOf(d, uGradeMix), uFinish); }
float vignetteAt(vec2 fc){
  vec2 q = fc / uRes - 0.5; q.x *= uRes.x / uRes.y;
  return 1.0 - uVignette * uFinish * smoothstep(0.25, 0.95, length(q));
}`;

const QUAD_VS = /* glsl */`varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }`;

const PREFILTER_FS = /* glsl */`
uniform sampler2D t; uniform vec2 uTexel; uniform float uThreshold, uKnee; varying vec2 vUv;
vec3 tap(vec2 uv){
  vec4 c = texture2D(t, uv);
  vec3 v = c.rgb * (1.0 - step(0.5, c.a));                 // display-referred pixels never bloom
  float br = max(v.r, max(v.g, v.b));
  float soft = clamp(br - uThreshold + uKnee, 0.0, 2.0 * uKnee);
  soft = soft * soft / (4.0 * uKnee + 1e-5);
  float w = max(soft, br - uThreshold) / max(br, 1e-5);
  return v * w;
}
void main(){
  // four taps, each weighted by 1 / (1 + luma): a single blazing texel cannot flicker as it moves (Karis)
  vec3 a = tap(vUv + uTexel * vec2(-1.0, -1.0)), b = tap(vUv + uTexel * vec2(1.0, -1.0));
  vec3 c = tap(vUv + uTexel * vec2(-1.0, 1.0)), d = tap(vUv + uTexel * vec2(1.0, 1.0));
  float wa = 1.0 / (1.0 + dot(a, vec3(0.2126, 0.7152, 0.0722))), wb = 1.0 / (1.0 + dot(b, vec3(0.2126, 0.7152, 0.0722)));
  float wc = 1.0 / (1.0 + dot(c, vec3(0.2126, 0.7152, 0.0722))), wd = 1.0 / (1.0 + dot(d, vec3(0.2126, 0.7152, 0.0722)));
  gl_FragColor = vec4((a * wa + b * wb + c * wc + d * wd) / (wa + wb + wc + wd), 1.0);
}`;

const DOWN_FS = /* glsl */`
uniform sampler2D t; uniform vec2 uTexel; varying vec2 vUv;
void main(){
  vec3 s = texture2D(t, vUv).rgb * 4.0;
  s += texture2D(t, vUv + uTexel * vec2(-1.0, -1.0)).rgb + texture2D(t, vUv + uTexel * vec2(1.0, -1.0)).rgb;
  s += texture2D(t, vUv + uTexel * vec2(-1.0, 1.0)).rgb + texture2D(t, vUv + uTexel * vec2(1.0, 1.0)).rgb;
  gl_FragColor = vec4(s / 8.0, 1.0);
}`;

const UP_FS = /* glsl */`
uniform sampler2D t, tAdd; uniform vec2 uTexel; varying vec2 vUv;
void main(){
  // a tent filter over the coarser level, added to this level
  vec3 s = texture2D(t, vUv + uTexel * vec2(-1.0, 0.0)).rgb * 2.0 + texture2D(t, vUv + uTexel * vec2(1.0, 0.0)).rgb * 2.0;
  s += texture2D(t, vUv + uTexel * vec2(0.0, -1.0)).rgb * 2.0 + texture2D(t, vUv + uTexel * vec2(0.0, 1.0)).rgb * 2.0;
  s += texture2D(t, vUv + uTexel * vec2(-1.0, -1.0)).rgb + texture2D(t, vUv + uTexel * vec2(1.0, -1.0)).rgb;
  s += texture2D(t, vUv + uTexel * vec2(-1.0, 1.0)).rgb + texture2D(t, vUv + uTexel * vec2(1.0, 1.0)).rgb;
  s += texture2D(t, vUv).rgb * 4.0;
  gl_FragColor = vec4(s / 16.0 + texture2D(tAdd, vUv).rgb, 1.0);
}`;

const FINAL_FS = FINISH + /* glsl */`
uniform sampler2D t, tBloom, tDof; uniform float uHDR, uBloom, uTime, uDof, uFocus; uniform sampler2D tDepth; uniform vec2 uNF;
varying vec2 vUv;
float hash(vec2 p){ return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
float viewZ(float d){ float z = d * 2.0 - 1.0; return 2.0 * uNF.x * uNF.y / (uNF.y + uNF.x - z * (uNF.y - uNF.x)); }
void main(){
  vec4 c = texture2D(t, vUv);
  if (uHDR < 0.5) { gl_FragColor = c; return; }               // the opening: as before (materials tone-map themselves)
  vec3 col = c.rgb;
  // depth of field, only while a work is in focus and the visitor stands still: what lies well behind it softens
  if (uDof > 0.001) {
    float z = viewZ(texture2D(tDepth, vUv).r);
    float coc = clamp((z - uFocus) / max(uFocus, 0.5) - 0.35, 0.0, 1.0) * uDof;
    col = mix(col, texture2D(tDof, vUv).rgb, coc);
  }
  vec3 b = texture2D(tBloom, vUv).rgb * uBloom * uFinish;
  vec3 o = finishHDR(col + b);
  o *= vignetteAt(gl_FragCoord.xy);
  o += (hash(gl_FragCoord.xy + fract(uTime) * 61.0) - 0.5) / 255.0;
  gl_FragColor = vec4(clamp(o, 0.0, 1.0), 1.0);
}`;

export interface PostSettings { bloom: number; threshold: number; knee: number }

export class Post {
  private down: THREE.WebGLRenderTarget[] = [];
  private up: THREE.WebGLRenderTarget[] = [];
  private dofRT: THREE.WebGLRenderTarget;
  private quad: THREE.Mesh;
  private scene = new THREE.Scene();
  private cam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
  private pre: THREE.ShaderMaterial;
  private dn: THREE.ShaderMaterial;
  private upm: THREE.ShaderMaterial;
  readonly final: THREE.ShaderMaterial;
  private w = 1; private h = 1;

  constructor(private renderer: THREE.WebGLRenderer, readonly hdr: boolean, levels = 6) {
    const half = { type: THREE.HalfFloatType, depthBuffer: false, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter } as const;
    if (hdr) {
      for (let i = 0; i < levels; i++) { this.down.push(new THREE.WebGLRenderTarget(1, 1, half)); this.up.push(new THREE.WebGLRenderTarget(1, 1, half)); }
    }
    this.dofRT = new THREE.WebGLRenderTarget(1, 1, hdr ? half : { depthBuffer: false });
    const mk = (fs: string, u: Record<string, THREE.IUniform>) => new THREE.ShaderMaterial({ vertexShader: QUAD_VS, fragmentShader: fs, uniforms: u, depthTest: false, depthWrite: false, blending: THREE.NoBlending });
    this.pre = mk(PREFILTER_FS, { t: { value: null }, uTexel: { value: new THREE.Vector2() }, uThreshold: { value: 1.5 }, uKnee: { value: 0.5 } });
    this.dn = mk(DOWN_FS, { t: { value: null }, uTexel: { value: new THREE.Vector2() } });
    this.upm = mk(UP_FS, { t: { value: null }, tAdd: { value: null }, uTexel: { value: new THREE.Vector2() } });
    this.final = mk(FINAL_FS, {
      t: { value: null }, tBloom: { value: null }, tDof: { value: null }, tDepth: { value: null }, uHDR: { value: 0 }, uBloom: { value: 0 },
      uTime: { value: 0 }, uDof: { value: 0 }, uFocus: { value: 4 }, uNF: { value: new THREE.Vector2(0.12, 400) }, ...FU,
    });
    this.quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), this.final);
    this.quad.frustumCulled = false;
    this.scene.add(this.quad);
  }

  setSize(w: number, h: number) {
    this.w = Math.max(1, w); this.h = Math.max(1, h);
    let lw = Math.max(1, this.w >> 1), lh = Math.max(1, this.h >> 1);
    this.dofRT.setSize(lw, lh);
    for (let i = 0; i < this.down.length; i++) {
      this.down[i].setSize(lw, lh); this.up[i].setSize(lw, lh);
      lw = Math.max(1, lw >> 1); lh = Math.max(1, lh >> 1);
    }
    FU.uRes.value.set(this.w, this.h);
  }

  private pass(m: THREE.ShaderMaterial, target: THREE.WebGLRenderTarget | null) {
    this.quad.material = m;
    this.renderer.setRenderTarget(target);
    this.renderer.render(this.scene, this.cam);
  }

  /** the bloom of an HDR image: returns the texture to add (half resolution) */
  bloom(src: THREE.Texture, s: PostSettings) {
    if (!this.hdr || !this.down.length || s.bloom <= 0) return null;
    const pu = this.pre.uniforms;
    pu.t.value = src; pu.uTexel.value.set(1 / this.w, 1 / this.h); pu.uThreshold.value = s.threshold; pu.uKnee.value = Math.max(0.05, s.knee);
    this.pass(this.pre, this.down[0]);
    for (let i = 1; i < this.down.length; i++) {
      const prev = this.down[i - 1];
      this.dn.uniforms.t.value = prev.texture; this.dn.uniforms.uTexel.value.set(1 / prev.width, 1 / prev.height);
      this.pass(this.dn, this.down[i]);
    }
    let from = this.down[this.down.length - 1];
    for (let i = this.down.length - 2; i >= 0; i--) {
      this.upm.uniforms.t.value = from.texture; this.upm.uniforms.tAdd.value = this.down[i].texture;
      this.upm.uniforms.uTexel.value.set(1 / from.width, 1 / from.height);
      this.pass(this.upm, this.up[i]);
      from = this.up[i];
    }
    return from.texture;
  }

  /** a soft half-resolution copy for the depth of field */
  blurred(src: THREE.Texture) {
    this.dn.uniforms.t.value = src; this.dn.uniforms.uTexel.value.set(1.5 / this.w, 1.5 / this.h);
    this.pass(this.dn, this.dofRT);
    return this.dofRT.texture;
  }

  /** the finished frame into an 8-bit target */
  finish(target: THREE.WebGLRenderTarget, src: THREE.Texture, bloomTex: THREE.Texture | null, o: { hdr: boolean; bloom: number; time: number; dof?: number; focus?: number; depth?: THREE.Texture | null; dofTex?: THREE.Texture | null; near: number; far: number }) {
    const u = this.final.uniforms;
    u.t.value = src; u.uHDR.value = o.hdr ? 1 : 0; u.tBloom.value = bloomTex ?? src; u.uBloom.value = bloomTex ? o.bloom : 0;
    u.uTime.value = o.time; u.uDof.value = o.dof ?? 0; u.uFocus.value = o.focus ?? 4; u.tDepth.value = o.depth ?? null; u.tDof.value = o.dofTex ?? src;
    u.uNF.value.set(o.near, o.far);
    this.pass(this.final, target);
  }
}
