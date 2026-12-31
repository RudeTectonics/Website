/**
 * The museum's renderer: rendered rooms as depth meshes ("plates"), graphite lines in space, and the framed drawings.
 *
 * A plate is one Cycles render (tools/museum/museum.py) and the view-space depth of each of its pixels, rebuilt as a
 * mesh in the world from the render camera: seen from that camera it is the render, pixel for pixel; from nearby it
 * moves with true parallax. Several plates are drawn into their own targets and blended by weight, so a walk from
 * one room to the next is one continuous camera move. Coordinates: Blender (x, y, z) = three.js (x, z, -y).
 */
import * as THREE from 'three';
import { track, releaseAfterUpload } from './gpu';

export const b2t = (v: number[]) => new THREE.Vector3(v[0], v[2], -v[1]);
export type Pose = { pos: THREE.Vector3; target: THREE.Vector3; vfov: number };
export const PAPER = new THREE.Color(0xf1eee8);

export interface CamDef { loc: number[]; target: number[]; vfov: number; aspect: number }
export interface FrameDef { id: string; room: string; picture: number[][]; outer: number[][]; w: number; h: number; centre: number[]; normal: number[]; station: string }
export interface StationDef { loc: number[]; look: number[]; vfov: number; room: string; faces: Record<string, { forward: number[]; up: number[]; image?: string; image_small?: string; depth?: string; w?: number; h?: number }> }
export interface MuseumDef {
  version: number; stations: Record<string, StationDef>; frames: FrameDef[]; lines: (number | string)[][]; depth_range: number;
  face_fov: number; grid: [number, number]; rooms: Record<string, string[]>; routes: Record<string, { loc: number[]; target: number[]; vfov: number }[]>;
  signs: Record<string, number[]>; line_cams: Record<string, { loc: number[]; target: number[]; vfov: number }>;
}

export const poseOf = (c: CamDef): Pose => ({ pos: b2t(c.loc), target: b2t(c.target), vfov: c.vfov });
export const stationPose = (s: StationDef): Pose => ({ pos: b2t(s.loc), target: b2t(s.look), vfov: s.vfov });
export const lerpPose = (a: Pose, b: Pose, t: number): Pose => ({
  pos: a.pos.clone().lerp(b.pos, t), target: a.target.clone().lerp(b.target, t), vfov: a.vfov + (b.vfov - a.vfov) * t,
});

/** flip: rows bottom-up, as WebGL textures expect (three.js cannot flip an ImageBitmap itself) */
async function bitmap(url: string, flip = false) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${url}: ${r.status}`);
  return createImageBitmap(await r.blob(), { colorSpaceConversion: 'none', premultiplyAlpha: 'none', imageOrientation: flip ? 'flipY' : 'from-image' });
}

/** release: once the texture is on the GPU, free the decoded copy in main memory (the size stays in userData) */
export async function loadTexture(url: string, mips = true, release = false) {
  const bm = await bitmap(url, true);
  const t = new THREE.Texture(bm as unknown as HTMLImageElement);
  t.userData.w = bm.width; t.userData.h = bm.height;
  track(t, () => bitmap(url, true));          // remade from its file if the GPU context is lost (gpu.ts)
  if (release) releaseAfterUpload(t);
  t.colorSpace = THREE.NoColorSpace;      // everything stays in display (sRGB) values, written to the canvas as is
  t.generateMipmaps = mips;
  t.minFilter = mips ? THREE.LinearMipmapLinearFilter : THREE.LinearFilter;
  t.magFilter = THREE.LinearFilter;
  t.anisotropy = 4;
  t.flipY = false;
  t.needsUpdate = true;
  return t;
}

// ------------------------------------------------------------------------------------------------ plates

const PLATE_VS = /* glsl */`
attribute float conf;
varying vec3 vUvw; varying float vConf;
// the texture is laid on in screen space (uv * w, divided back per pixel): seen from the render camera, a triangle that
// bridges a depth step still shows the render exactly, instead of a perspective-correct smear across the step
void main(){ vConf = conf; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); vUvw = vec3(uv * gl_Position.w, gl_Position.w); }`;
const PLATE_FS = /* glsl */`
uniform sampler2D map; varying vec3 vUvw; varying float vConf;
void main(){ gl_FragColor = vec4(texture2D(map, vUvw.xy / vUvw.z).rgb, 0.5 + 0.5 * vConf); }`;   // alpha >= 0.5: covered; above: confidence

/** One face of a station: a 92-degree square render and its view-space depth, rebuilt as a mesh in the world. */
function buildFace(depth: ImageBitmap, pos: THREE.Vector3, f: THREE.Vector3, u: THREE.Vector3, vfov: number, W: number, H: number,
  grid: number, R: number, tex: THREE.Texture) {
  const G = grid;
  const cv = document.createElement('canvas');
  cv.width = G + 1; cv.height = G + 1;
  const g = cv.getContext('2d', { willReadFrequently: true })!;
  g.drawImage(depth, 0, 0);
  const px = g.getImageData(0, 0, G + 1, G + 1).data;
  const r = f.clone().cross(u).normalize();
  const ty = Math.tan(THREE.MathUtils.degToRad(vfov) / 2), tx = ty * (W / H);
  const N = (G + 1) * (G + 1);
  const P = new Float32Array(N * 3), UV = new Float32Array(N * 2), Z = new Float32Array(N);
  const p = new THREE.Vector3();
  for (let j = 0; j <= G; j++) for (let i = 0; i <= G; i++) {
    const k = j * (G + 1) + i;
    const d16 = px[k * 4] * 256 + px[k * 4 + 1];
    const z = d16 > 0 ? (d16 / 65535) * R : R * 1.6;          // the sky: far away
    // grid points span the whole face (edge to edge), so neighbouring faces meet; the faces overlap by 2 degrees
    const nx = (i / G) * 2 - 1, ny = 1 - (j / G) * 2;
    p.copy(pos).addScaledVector(f, z).addScaledVector(r, nx * tx * z).addScaledVector(u, ny * ty * z);
    P.set([p.x, p.y, p.z], k * 3);
    UV.set([i / G, 1 - j / G], k * 2);
    Z[k] = z;
  }
  const T = G * G * 2;
  const pos3 = new Float32Array(T * 9), uv = new Float32Array(T * 6), conf = new Float32Array(T * 3);
  let t = 0;
  const tri = (a: number, b: number, d: number) => {
    const za = Z[a], zb = Z[b], zd = Z[d];
    const lo = Math.min(za, zb, zd), hi = Math.max(za, zb, zd);
    const ok = hi - lo < 0.035 * lo + 0.04 ? 1 : 0;
    for (const [n, v] of [a, b, d].entries()) {
      pos3.set(P.subarray(v * 3, v * 3 + 3), (t * 3 + n) * 3);
      uv.set(UV.subarray(v * 2, v * 2 + 2), (t * 3 + n) * 2);
      conf[t * 3 + n] = ok;
    }
    t++;
  };
  for (let j = 0; j < G; j++) for (let i = 0; i < G; i++) {
    const a = j * (G + 1) + i, b = a + 1, c2 = a + G + 1, d = c2 + 1;
    tri(a, c2, b); tri(b, c2, d);
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(pos3, 3));
  geo.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
  geo.setAttribute('conf', new THREE.BufferAttribute(conf, 1));
  const mat = new THREE.ShaderMaterial({ vertexShader: PLATE_VS, fragmentShader: PLATE_FS, uniforms: { map: { value: tex } }, side: THREE.DoubleSide });
  const m = new THREE.Mesh(geo, mat);
  m.frustumCulled = false;
  return m;
}

/** A viewing station: the room rendered in all directions from one place (six faces of a cube, with depth). Seen from
 *  the station it is the render, pixel for pixel, whichever way the visitor looks; from nearby it moves with parallax. */
export class Station {
  group = new THREE.Group();
  pose: Pose;
  textures: THREE.Texture[] = [];
  ready: Promise<Station>;
  uploaded = false;
  used = 0;
  constructor(public name: string, readonly def: MuseumDef, base: string, small: boolean) {
    const s = def.stations[name];
    this.pose = stationPose(s);
    const pos = b2t(s.loc);
    this.ready = (async () => {
      const faces = Object.entries(s.faces).filter(([, f]) => f.image && f.depth);
      if (!faces.length) throw new Error(`station ${name} has no faces`);
      await Promise.all(faces.map(async ([, f]) => {
        const [tex, depth] = await Promise.all([loadTexture(base + (small ? f.image_small! : f.image!), true, true), bitmap(base + f.depth!)]);
        const fw = b2t(f.forward).sub(b2t([0, 0, 0])).normalize(), up = b2t(f.up).sub(b2t([0, 0, 0])).normalize();
        this.group.add(buildFace(depth, pos, fw, up, def.face_fov, f.w ?? 1, f.h ?? 1, def.grid[0], def.depth_range, tex));
        this.textures.push(tex);
        depth.close?.();
      }));
      return this;
    })();
  }
  /** upload the textures to the GPU before the station is first seen (no hitch, no blank frame) */
  async upload(renderer: THREE.WebGLRenderer) {
    if (this.uploaded) return;
    for (const t of this.textures) {
      renderer.initTexture(t);
      await new Promise((r) => requestAnimationFrame(r));      // one texture per frame
    }
    this.uploaded = true;
  }
  dispose() {
    for (const t of this.textures) { (t.image as ImageBitmap)?.close?.(); t.dispose(); }
    this.group.traverse((o) => { const m = o as THREE.Mesh; if (m.geometry) { m.geometry.dispose(); (m.material as THREE.Material).dispose(); } });
    this.textures = [];
  }
}

// ------------------------------------------------------------------------------------------------ framed drawings

const PIC_VS = /* glsl */`
varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`;
const PIC_FS = /* glsl */`
uniform sampler2D map; uniform float uLift, uHas, uFade; uniform vec3 uPaper; uniform vec4 uFit; varying vec2 vUv;
uniform float uPost; uniform sampler2D tDepth; uniform vec2 uRes, uNF;
float viewZ(float d){ float z = d * 2.0 - 1.0; return 2.0 * uNF.x * uNF.y / (uNF.y + uNF.x - z * (uNF.y - uNF.x)); }
void main(){
  // (2 January 2027) drawn after the image is finished (tone mapping, grade): the scene's depth decides what stands in
  // front, as the depth buffer did when the works were drawn into the scene itself
  if (uPost > 0.5 && viewZ(texture2D(tDepth, gl_FragCoord.xy / uRes).r) < viewZ(gl_FragCoord.z) - 0.025) discard;
  // the image is set within the paper at its own proportions (uFit: scale, offset); the paper shows around it. Its edge
  // is resolved to the pixel (a coverage ramp one pixel wide), so it stays clean at a slant without multisampling
  vec2 q = (vUv - uFit.zw) / uFit.xy;
  vec2 e = min(q, 1.0 - q) / max(fwidth(q), vec2(1e-6));
  float inside = clamp(min(e.x, e.y) + 0.5, 0.0, 1.0);
  vec3 s = uHas > 0.5 ? mix(vec3(1.0), texture2D(map, clamp(q, 0.0, 1.0)).rgb / uPaper, inside) : vec3(1.0);
  s = min(vec3(1.0), s * (1.0 + 0.07 * uLift));
  s = mix(vec3(1.0), s, uFade);
  gl_FragColor = vec4(s, 1.0);
}`;

/** The drawings in their frames, multiplied into the rendered paper so the gallery light falls on them. */
export class Pictures {
  group = new THREE.Group();
  /** shared by every work: drawn into the finished image (1) or into the scene (0), with the scene's depth to test against */
  readonly post = { uPost: { value: 0 }, tDepth: { value: null as THREE.Texture | null }, uRes: { value: new THREE.Vector2(1, 1) }, uNF: { value: new THREE.Vector2(0.12, 400) } };
  items = new Map<string, { mesh: THREE.Mesh; mat: THREE.ShaderMaterial; def: FrameDef; lift: number; target: number }>();
  constructor(frames: FrameDef[], viewerFor: (id: string) => number[]) {
    for (const f of frames) {
      // lifted 5 cm off the paper toward the room: the depth rebuilt from the render is exact only to a few mm, and a
      // picture flush with its paper would lose the depth test where the frame is seen at a slant
      const lift = b2t(f.normal ?? [0, 0, 0]).sub(b2t([0, 0, 0])).normalize().multiplyScalar(0.05);
      const q = f.picture.map((v) => b2t(v).add(lift));
      // a frame seen from behind its own winding would show its drawing mirrored: flip u for those
      const n = q[1].clone().sub(q[0]).cross(q[3].clone().sub(q[0]));
      const flip = n.dot(b2t(viewerFor(f.id)).sub(q[0])) < 0;
      const geo = new THREE.BufferGeometry();
      geo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(q.flatMap((v) => [v.x, v.y, v.z])), 3));
      geo.setAttribute('uv', new THREE.BufferAttribute(new Float32Array(flip ? [1, 0, 0, 0, 0, 1, 1, 1] : [0, 0, 1, 0, 1, 1, 0, 1]), 2));
      geo.setIndex([0, 1, 2, 0, 2, 3]);
      const mat = new THREE.ShaderMaterial({
        vertexShader: PIC_VS, fragmentShader: PIC_FS, side: THREE.DoubleSide, transparent: true, depthWrite: false,
        uniforms: { map: { value: null }, uLift: { value: 0 }, uHas: { value: 0 }, uFade: { value: 1 }, uPaper: { value: new THREE.Vector3(0.95, 0.94, 0.91) }, uFit: { value: new THREE.Vector4(1, 1, 0, 0) }, ...this.post },
        blending: THREE.CustomBlending, blendEquation: THREE.AddEquation,
        blendSrc: THREE.DstColorFactor, blendDst: THREE.ZeroFactor, blendSrcAlpha: THREE.ZeroFactor, blendDstAlpha: THREE.OneFactor,
        polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -8,
      });
      const mesh = new THREE.Mesh(geo, mat);
      mesh.frustumCulled = false;
      mesh.renderOrder = 2;
      this.group.add(mesh);
      this.items.set(f.id, { mesh, mat, def: f, lift: 0, target: 0 });
    }
  }
  /** lay an image into a frame; inset (0..1) leaves a margin of paper; the image keeps its own proportions */
  set(id: string, tex: THREE.Texture, paper?: [number, number, number], inset = 0) {
    const it = this.items.get(id);
    if (!it) return;
    it.mat.uniforms.map.value = tex;
    it.mat.uniforms.uHas.value = 1;
    if (paper) it.mat.uniforms.uPaper.value.set(...paper);
    const im = tex.image as { width: number; height: number };
    const a = (tex.userData.w ?? im.width) / (tex.userData.h ?? im.height), fa = it.def.w / it.def.h;
    let sx = 1 - inset, sy = 1 - inset;
    if (a > fa) sy *= fa / a; else sx *= a / fa;
    it.mat.uniforms.uFit.value.set(sx, sy, (1 - sx) / 2, (1 - sy) / 2);
  }
  clear(id: string) { const it = this.items.get(id); if (it) { it.mat.uniforms.uHas.value = 0; it.mat.uniforms.map.value = null; } }
  /** into the finished image (with the scene's depth texture, in render pixels) or back into the scene */
  setPost(on: boolean, depth: THREE.Texture | null, w: number, h: number, near: number, far: number) {
    const was = this.post.uPost.value > 0.5;
    this.post.uPost.value = on ? 1 : 0;
    this.post.tDepth.value = on ? depth : null;
    this.post.uRes.value.set(w, h);
    this.post.uNF.value.set(near, far);
    // the offset only helps the hardware depth test; in the finished image it would only skew the shader's own test
    if (was !== on) for (const it of this.items.values()) it.mat.polygonOffset = !on;      // render state only: no recompile
  }
  tick(dt: number) {
    for (const it of this.items.values()) {
      it.lift += (it.target - it.lift) * Math.min(1, dt * 8);
      it.mat.uniforms.uLift.value = it.lift;
    }
  }
  /** the picture rectangle on screen (CSS pixels) */
  rect(id: string, cam: THREE.Camera, w: number, h: number) {
    const it = this.items.get(id)!;
    const pts = it.def.picture.map((p) => b2t(p).project(cam));
    const xs = pts.map((p) => (p.x * 0.5 + 0.5) * w), ys = pts.map((p) => (0.5 - p.y * 0.5) * h);
    const vis = pts.every((p) => p.z < 1 && p.z > -1);
    return { x: Math.min(...xs), y: Math.min(...ys), w: Math.max(...xs) - Math.min(...xs), h: Math.max(...ys) - Math.min(...ys), vis };
  }
}

// ------------------------------------------------------------------------------------------------ graphite lines in space

const LINE_VS = /* glsl */`
attribute vec3 aA; attribute vec3 aB; attribute vec4 aP;   // aP: side, end (0|1), t0, t1
attribute float aW; attribute float aI;
uniform float uProg, uWidth, uNear, uGlow; uniform vec2 uRes;
varying float vSide; varying float vAlong; varying float vLen; varying float vW; varying float vI; varying float vQ; varying float vCov;
void main(){
  // (2 January 2027) each line is drawn quickly from rest and slows into its end: a sure, fast hand
  float k = clamp((uProg - aP.z) / max(1e-4, aP.w - aP.z), 0.0, 1.0);
  k = 1.0 - pow(1.0 - k, 2.2);
  vec3 B = mix(aA, aB, k);
  vec4 a = modelViewMatrix * vec4(aA, 1.0), b = modelViewMatrix * vec4(B, 1.0);
  // clip the segment to the near plane in view space
  float n = -uNear;
  if (a.z > n && b.z > n) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
  if (a.z > n) a = mix(a, b, (a.z - n) / (a.z - b.z));
  if (b.z > n) b = mix(b, a, (b.z - n) / (b.z - a.z));
  vec4 ca = projectionMatrix * a, cb = projectionMatrix * b;
  vec2 sa = ca.xy / ca.w * uRes * 0.5, sb = cb.xy / cb.w * uRes * 0.5;
  vec2 dir = sb - sa;
  float len = length(dir);
  vec2 un = len > 0.001 ? dir / len : vec2(1.0, 0.0);
  vec2 side = vec2(-un.y, un.x);
  // a draughtsman's overshoot: a line runs on past its corner as it finishes, then settles to a slight crossing
  float done = uProg - aP.w;
  float over = k > 0.999 ? (2.0 + 4.0 * aW * abs(aI)) + 14.0 * aW * (1.0 - smoothstep(0.0, 0.7, done)) * step(-0.5, aP.z) : 0.0;
  bool atEnd = aP.y > 0.5;
  vec4 cc = atEnd ? cb : ca;
  vec2 sp = atEnd ? sb + un * over : sa - un * over;
  // while the line still carries the film's light it is drawn wider, a crisp core inside a soft halo
  // (2 January 2027) a hairline under a pixel would miss pixel centres and break into dots: its ribbon is kept at least
  // ~1.2 px wide and its ink thinned by the same ratio, so it reads as fine as it is, and continuous
  float hw = uWidth * aW * (1.0 + 4.0 * uGlow);
  float hwg = max(hw, 0.6);
  vCov = hw / hwg;
  sp += side * (aP.x * hwg);
  gl_Position = vec4(sp / (uRes * 0.5) * cc.w, cc.z, cc.w);
  // the ribbon's across and along coordinates are screen-space quantities: carried as value * w with w alongside, so
  // the fragment can undo the perspective-correct interpolation (a line from beside the eye to the far end of the hall
  // spans a depth ratio of hundreds, and would otherwise read as all edge, and vanish)
  vQ = cc.w;
  // construction lines (a negative intensity): drawn out across the space, then gone again within a second
  float transient = aI < 0.0 ? 1.0 - smoothstep(0.15, 0.9, done) : 1.0;
  vSide = aP.x * cc.w; vAlong = (atEnd ? len + over : -over) * cc.w; vLen = len; vW = aW * (k > 0.0 ? 1.0 : 0.0) * step(0.001, transient); vI = abs(aI) * transient;
}`;
const LINE_FS = /* glsl */`
uniform float uAlpha; uniform vec3 uInk; uniform float uGlow;
varying float vSide; varying float vAlong; varying float vLen; varying float vW; varying float vI; varying float vQ; varying float vCov;
void main(){
  if (vW <= 0.0) discard;
  float side = vSide / vQ, along = vAlong / vQ;
  // a technical pen: an even, crisp line of ink (anti-aliased over a pixel), a touch denser where the nib set down
  // the core: a crisp line one ribbon-width wide; while glowing, the ribbon is 1 + 4 glow wider and the core keeps
  // its own width inside a soft halo (the film's luminous lines), then the halo goes and the core alone remains
  float cw = 1.0 / (1.0 + 4.0 * uGlow);
  float d = abs(side);
  float edge = 1.0 - smoothstep(cw * 0.5, cw, d);
  float pool = 1.0 + 0.25 * (1.0 - smoothstep(0.0, 3.0, abs(along)));
  float glow = uGlow * exp(-d * 4.0) * 0.55;
  gl_FragColor = vec4(uInk, clamp(edge * pool * vI * uAlpha * vCov + glow, 0.0, 1.0));
}`;

export class Lines {
  mesh: THREE.Mesh;
  mat: THREE.ShaderMaterial;
  constructor(segs: { a: THREE.Vector3; b: THREE.Vector3; t0: number; t1: number; w: number; i?: number }[]) {
    const n = segs.length * 4;
    const A = new Float32Array(n * 3), B = new Float32Array(n * 3), P = new Float32Array(n * 4), W = new Float32Array(n), I = new Float32Array(n);
    const idx: number[] = [];
    segs.forEach((s, i) => {
      for (let v = 0; v < 4; v++) {
        const k = i * 4 + v;
        A.set([s.a.x, s.a.y, s.a.z], k * 3); B.set([s.b.x, s.b.y, s.b.z], k * 3);
        P.set([v % 2 ? 1 : -1, v < 2 ? 0 : 1, s.t0, s.t1], k * 4); W[k] = s.w; I[k] = s.i ?? 1;
      }
      const o = i * 4; idx.push(o, o + 1, o + 2, o + 1, o + 3, o + 2);
    });
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(n * 3), 3));
    g.setAttribute('aA', new THREE.BufferAttribute(A, 3)); g.setAttribute('aB', new THREE.BufferAttribute(B, 3));
    g.setAttribute('aP', new THREE.BufferAttribute(P, 4)); g.setAttribute('aW', new THREE.BufferAttribute(W, 1)); g.setAttribute('aI', new THREE.BufferAttribute(I, 1));
    g.setIndex(idx);
    this.mat = new THREE.ShaderMaterial({
      vertexShader: LINE_VS, fragmentShader: LINE_FS, transparent: true, depthTest: false, depthWrite: false,
      side: THREE.DoubleSide,        // a ribbon's winding flips with the line's screen direction
      uniforms: { uProg: { value: 0 }, uWidth: { value: 1 }, uNear: { value: 0.13 }, uRes: { value: new THREE.Vector2(1, 1) },
        uAlpha: { value: 1 }, uInk: { value: new THREE.Color(0x2b2825) }, uGlow: { value: 0 } },
    });
    this.mesh = new THREE.Mesh(g, this.mat);
    this.mesh.frustumCulled = false;
  }
}

// ------------------------------------------------------------------------------------------------ composite

const FS_QUAD_VS = /* glsl */`varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }`;

/** Weighted blend of up to three plates, then the room materialising out of graphite on paper. */
const COMP_FS = /* glsl */`
uniform sampler2D t0, t1, t2; uniform vec3 w; uniform float uReveal, uWash, uColour, uTime, uDark; uniform vec3 uPaper; uniform vec2 uRes;
varying vec2 vUv;
float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float noise(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y); }
float fbm(vec2 p){ float s = 0.0, a = 0.5; for (int i = 0; i < 5; i++){ s += a * noise(p); p *= 2.03; a *= 0.5; } return s; }
float lum(vec3 c){ return dot(c, vec3(0.299, 0.587, 0.114)); }
vec4 plates(vec2 uv){
  vec4 a = texture2D(t0, uv), b = texture2D(t1, uv), c = texture2D(t2, uv);
  vec3 al = vec3(a.a, b.a, c.a);
  vec3 has = step(vec3(0.25), al);
  vec3 wa = w * has * max(vec3(0.03), (al - 0.5) * 2.0);
  float s = wa.x + wa.y + wa.z;
  float cover = smoothstep(0.2, 0.3, max(max(a.a * step(1e-4, w.x), b.a * step(1e-4, w.y)), c.a * step(1e-4, w.z)));
  vec3 col = (a.rgb * wa.x + b.rgb * wa.y + c.rgb * wa.z) / max(1e-5, s);
  return vec4(col, cover);
}
void main(){
  vec4 p = plates(vUv);
  if (uReveal >= 0.999 && uColour >= 0.999) { gl_FragColor = vec4(p.rgb, p.a); return; }
  if (uDark > 0.5) {
    // after the film: the drawn space is dark, as the film's last frames are; daylight then enters it. Each surface
    // appears when the light reaching it does: the brightest first (the sunlit floor, the skylights, the glass), the
    // shadows last, along an uneven front, while the whole exposure comes up
    vec2 aspd = vec2(uRes.x / uRes.y, 1.0);
    float ld = lum(p.rgb);
    float fd = fbm(vUv * aspd * 5.0 + 1.7);
    float nd = clamp(1.0 - ld * 1.1 + (fd - 0.5) * 0.1 + length((vUv - vec2(0.5, 0.48)) * aspd) * 0.12, 0.0, 1.0);
    float rd = smoothstep(nd - 0.28, nd + 0.28, uReveal * 1.6 - 0.3);
    gl_FragColor = vec4(p.rgb * rd * (0.5 + 0.5 * uReveal), 1.0);
    return;
  }
  // graphite rendition: tone from luminance, edges from the luminance gradient, diagonal hatching in the shadows
  vec2 px = 1.0 / uRes;
  float l = lum(p.rgb);
  float gx = lum(plates(vUv + vec2(px.x, 0.0)).rgb) - lum(plates(vUv - vec2(px.x, 0.0)).rgb);
  float gy = lum(plates(vUv + vec2(0.0, px.y)).rgb) - lum(plates(vUv - vec2(0.0, px.y)).rgb);
  float edge = smoothstep(0.03, 0.16, length(vec2(gx, gy)));
  vec2 sp = vUv * uRes;
  float hatch = smoothstep(0.45, 0.55, fract((sp.x + sp.y) / 5.0 + noise(sp * 0.05) * 0.4));
  float tone = clamp(1.0 - l * 1.25, 0.0, 1.0);
  float g = 1.0 - (edge * 0.75 + tone * 0.45 * hatch + tone * 0.12);
  vec3 graphite = uPaper * (0.18 + 0.82 * g);
  // watercolour, restrained: the room's own colours, softened, settled into three or four transparent washes over the
  // pencil, with granulation in the paper's tooth and darker edges where a wash dried
  vec3 wc = graphite;
  if (uWash > 0.001) {
    vec3 acc = p.rgb * 2.0, acc2 = vec3(0.0);
    for (int i = 0; i < 8; i++) {
      float a = float(i) * 0.7853982;
      vec2 o = vec2(cos(a), sin(a)) * px;
      acc += plates(vUv + o * 12.0).rgb;
      acc2 += plates(vUv + o * 26.0).rgb;
    }
    acc /= 10.0; acc2 /= 8.0;
    float lw = lum(acc);
    float band = (floor(lw * 4.0) + 0.5) / 4.0;
    vec3 hue = acc / max(lw, 1e-3);
    vec3 pig = clamp(hue * mix(lw, band, 0.5), 0.0, 1.0);
    pig = clamp(mix(vec3(lum(pig)), pig, 1.18), 0.0, 1.0);
    float gran = 0.82 + 0.36 * noise(sp * 0.45) * noise(sp * 0.13 + 7.0);
    pig = mix(pig, vec3(lum(pig)), 0.3);              // restrained: the hue only hinted
    pig = max(mix(pig, vec3(1.0), 0.45), vec3(0.62));  // transparent washes: the paper stays the light, nothing muddy
    float k = 0.4 * gran;
    vec3 washc = uPaper * (1.0 - k * (1.0 - pig));
    float dried = smoothstep(0.02, 0.09, abs(lw - lum(acc2)));
    washc *= 1.0 - 0.07 * dried;
    wc = washc * (1.0 - edge * 0.62);                 // the pencil shows through the washes
  }
  // each stage arrives as an uneven front, never a cross-fade
  // the shading spreads out from the vanishing point, the washes bleed down from the skylights, the photograph follows
  vec2 asp = vec2(uRes.x / uRes.y, 1.0);
  float fine = fbm(vUv * asp * 7.0);
  float n = clamp(length((vUv - vec2(0.5, 0.52)) * asp) * 0.95 + (fine - 0.5) * 0.22, 0.0, 1.0);
  float n2 = clamp((1.0 - vUv.y) * 0.85 + (fbm(vUv * asp * 3.2 + 3.7) - 0.5) * 0.3, 0.0, 1.0);
  float rv = smoothstep(n - 0.08, n + 0.08, uReveal * 1.25 - 0.08);
  float wv = smoothstep(n2 - 0.12, n2 + 0.12, uWash * 1.3 - 0.12);
  float cv = smoothstep(n - 0.12, n + 0.12, uColour * 1.3 - 0.1);
  vec3 col = mix(graphite, wc, wv);
  col = mix(col, p.rgb, cv);
  gl_FragColor = vec4(mix(uPaper, col, rv * p.a), max(rv * p.a, 0.0));
}`;

const VIEW_FS = /* glsl */`
uniform sampler2D tScene, tSketch, tPhoto, tLines, tTone; uniform float uP, uHasPhoto, uShade, uOnPaper, uA;
uniform vec4 uR0;  // where the picture was on screen at the start (uv rect of tScene: x, y, w, h)
uniform vec3 uPaper; uniform vec2 uRes, uImg;
varying vec2 vUv;
float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float noise(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y); }
float fbm(vec2 p){ float s = 0.0, a = 0.5; for (int i = 0; i < 4; i++){ s += a * noise(p); p *= 2.07; a *= 0.5; } return s; }
float lum(vec3 c){ return dot(c, vec3(0.299, 0.587, 0.114)); }
float stage(float p, float a, float b, float n){ return smoothstep(a, b, p + (n - 0.5) * 0.12); }
void main(){
  vec3 sk = texture2D(tSketch, vUv).rgb / uPaper;                        // 1 on paper
  vec3 lit = texture2D(tScene, uR0.xy + vUv * uR0.zw).rgb;                // the gallery light on the paper
  vec3 base = mix(lit, uPaper, uOnPaper);
  if (uHasPhoto < 0.5) { gl_FragColor = vec4(base * min(sk, vec3(1.0)), uA); return; }
  float n = fbm(vUv * vec2(uImg.x / uImg.y, 1.0) * 4.0);
  float s1 = stage(uP, 0.00, 0.28, n);   // lines: construction lines fade, the true edges firm up
  float s2 = stage(uP, 0.22, 0.52, n);   // shadows: the photograph's tonal masses as a graphite wash
  float s3 = stage(uP, 0.48, 0.78, n);   // textures: the photograph's full detail in grey
  float s4 = stage(uP, 0.72, 1.00, n);   // colour
  vec4 LT = texture2D(tLines, vUv);                       // packed layers: r = lines, g = tone
  float La = LT.r, Ta = LT.g;
  vec3 ink = vec3(0.243, 0.243, 0.263);
  vec3 ph = texture2D(tPhoto, vUv).rgb;
  vec3 phBlur = textureLod(tPhoto, vUv, 4.5).rgb;
  float lineA = La * mix(0.85, 1.0, s1) * (1.0 - s4 * 0.95);
  float toneA = Ta * (1.0 - s2 * 0.85);
  float wash = mix(1.0, clamp(lum(phBlur) * 1.12, 0.0, 1.0), s2);
  float detail = mix(wash, lum(ph), s3);
  vec3 grey = vec3(detail);
  vec3 paperTone = mix(uPaper, vec3(1.0), s3);
  vec3 g = paperTone * mix(vec3(1.0), grey, max(s2, s3));
  g *= 1.0 - toneA * 0.75;
  g = mix(g, ink, lineA * 0.9);
  vec3 col = mix(g, ph, s4);
  vec3 sketchOnly = sk;      // the full composite drawing, before anything changes
  vec3 outc = mix(base * min(sketchOnly, vec3(1.0)), col, smoothstep(0.0, 0.06, uP));
  gl_FragColor = vec4(outc, uA);
}`;

export function quad(frag: string, uniforms: Record<string, THREE.IUniform>) {
  const m = new THREE.ShaderMaterial({ vertexShader: FS_QUAD_VS, fragmentShader: frag, uniforms, depthTest: false, depthWrite: false, transparent: true });
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), m);
  mesh.frustumCulled = false;
  return mesh;
}

export const SHADERS = { COMP_FS, VIEW_FS, FS_QUAD_VS };
