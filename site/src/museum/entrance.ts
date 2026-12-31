/**
 * The entrance (1 January 2027, the owner's brief): two things built into the atrium's architecture.
 *
 * - The biography, on a plaque of polished deep black granite on the atrium's east wall, on the right as one walks
 *   toward the Architecture Gallery. It stands 38 mm (1.5 in) off the wall on concealed fixings; a continuous soft light
 *   behind it washes the wall around its edges, so it floats on a fine line of light. The lettering is inlaid in white,
 *   set in two columns of a comfortable measure. The stone has a faint mineral grain and a controlled sheen: enough to
 *   read as polished, never enough to glare over the text. Selecting it opens the text in a larger reading view.
 * - An inscription above the entrance to each gallery, in dark bronze letters standing a few millimetres off the wall
 *   (their fine shadow beneath them), as letters fixed to the wall rather than words in the interface.
 *
 * Both are drawn once into textures (fonts loaded first) and kept for a lost-context restore (gpu.ts).
 */
import * as THREE from 'three';
import { track, releaseAfterUpload } from './gpu';
import { sceneFS, SCENE_GLSL, HDRU, PROBE_U, PROBE_GLSL } from './post';

const b2t = (v: number[]) => new THREE.Vector3(v[0], v[2], -v[1]);

export interface Biography { title: string; body: string[] }
export interface Inscription { text: string; at: number[]; normal: number[]; width: number; cap?: number }

const SERIF = '"Cormorant Garamond", "Iowan Old Style", Georgia, serif';

/** lines of at most `max` px, words kept whole */
function wrap(g: CanvasRenderingContext2D, text: string, max: number, spacing = 0) {
  const words = text.split(/\s+/), out: string[] = [];
  let line = '';
  const w = (s: string) => g.measureText(s).width + spacing * s.length;
  for (const word of words) {
    const t = line ? line + ' ' + word : word;
    if (w(t) > max && line) { out.push(line); line = word; } else line = t;
  }
  if (line) out.push(line);
  return out;
}
/** text drawn letter by letter with tracking (canvas letterSpacing is not everywhere yet) */
function spaced(g: CanvasRenderingContext2D, s: string, x: number, y: number, sp: number) {
  for (const ch of s) { g.fillText(ch, x, y); x += g.measureText(ch).width + sp; }
}
const spacedWidth = (g: CanvasRenderingContext2D, s: string, sp: number) => g.measureText(s).width + sp * s.length;

export class Entrance {
  group = new THREE.Group();
  plaque!: THREE.Mesh;
  private plaqueMat!: THREE.ShaderMaterial;
  private haloMat!: THREE.ShaderMaterial;
  private inscMats: THREE.ShaderMaterial[] = [];

  constructor(bio: Biography, plaqueAt: { centre: number[]; normal: number[]; w: number; h: number }, inscriptions: Inscription[]) {
    this.buildPlaque(bio, plaqueAt);
    for (const ins of inscriptions) this.group.add(this.buildInscription(ins));
  }

  // ------------------------------------------------------------------------------------------------ the plaque
  private buildPlaque(bio: Biography, at: { centre: number[]; normal: number[]; w: number; h: number }) {
    const PXM = 1700;                                            // texels per metre of stone
    const CW = Math.round(at.w * PXM), CH = Math.round(at.h * PXM);
    const draw = async () => {
      const c = document.createElement('canvas'); c.width = CW; c.height = CH;
      const g = c.getContext('2d')!;
      g.fillStyle = '#000'; g.fillRect(0, 0, CW, CH);
      g.fillStyle = '#fff';
      g.textBaseline = 'alphabetic';
      const M = 0.15 * PXM, GAP = 0.11 * PXM, colW = (CW - 2 * M - GAP) / 2;
      // the heading, as the owner's text begins: letterspaced capitals
      g.font = `500 ${Math.round(0.03 * PXM)}px ${SERIF}`;
      const sp = 0.012 * PXM;
      spaced(g, bio.title.toUpperCase(), M, M + 0.03 * PXM, sp);
      g.fillRect(M, M + 0.058 * PXM, 0.06 * PXM, Math.max(2, 0.0012 * PXM));
      // the text: two columns, a measure of about 70 characters, paragraphs set apart by a half line
      const fs = Math.round(0.026 * PXM), lh = fs * 1.5;
      g.font = `400 ${fs}px ${SERIF}`;
      const lines: { t: string; gap: boolean }[] = [];
      for (const para of bio.body) { const ls = wrap(g, para, colW); ls.forEach((t, i) => lines.push({ t, gap: i === 0 && lines.length > 0 })); }
      const top = M + 0.1 * PXM;
      const total = lines.reduce((s, l) => s + lh + (l.gap ? lh * 0.5 : 0), 0);
      // break the columns near the middle, at a paragraph's start where one is close
      let acc = 0, split = lines.length;
      for (let i = 0; i < lines.length; i++) {
        acc += lh + (lines[i].gap ? lh * 0.5 : 0);
        if (acc >= total / 2) { split = i + 1; for (let j = i + 1; j < Math.min(lines.length, i + 4); j++) if (lines[j].gap) { split = j; break; } break; }
      }
      let x = M, y = top;
      lines.forEach((l, i) => {
        if (i === split) { x = M + colW + GAP; y = top; }
        else if (l.gap) y += lh * 0.5;
        y += lh;
        g.fillText(l.t, x, y - lh * 0.3);
      });
      // keep only the letters, as one channel: 1 byte a texel on the GPU
      const px = g.getImageData(0, 0, CW, CH).data, a = new Uint8Array(CW * CH);
      for (let i = 0; i < CW * CH; i++) a[i] = px[i * 4];
      return a;
    };
    const tex = new THREE.DataTexture(new Uint8Array(1), 1, 1, THREE.RedFormat);
    tex.colorSpace = THREE.NoColorSpace; tex.generateMipmaps = true; tex.minFilter = THREE.LinearMipmapLinearFilter; tex.magFilter = THREE.LinearFilter;
    tex.anisotropy = 8; tex.flipY = true; tex.unpackAlignment = 1;
    const apply = (a: Uint8Array) => { tex.image = { data: a, width: CW, height: CH } as unknown as ImageData; tex.needsUpdate = true; return tex.image; };
    track(tex, (() => draw().then(apply)) as unknown as () => Promise<HTMLCanvasElement>);
    // after upload the letters live on the GPU only (the registry can draw them again after a lost context)
    tex.onUpdate = () => { tex.image = { data: new Uint8Array(1), width: 1, height: 1 } as unknown as ImageData; };
    document.fonts.ready.then(draw).then(apply);

    const n = b2t(at.normal).sub(b2t([0, 0, 0])).normalize();
    const D = 0.03, OFF = 0.038;                                  // 30 mm of stone, 38 mm off the wall
    this.plaqueMat = new THREE.ShaderMaterial({
      vertexShader: /* glsl */`
varying vec2 vUv; varying vec3 vW; varying vec3 vN;
void main(){ vUv = uv; vec4 w = modelMatrix * vec4(position, 1.0); vW = w.xyz; vN = normalize(mat3(modelMatrix) * normal); gl_Position = projectionMatrix * viewMatrix * w; }`,
      fragmentShader: SCENE_GLSL + PROBE_GLSL + /* glsl */`
uniform sampler2D map; uniform float uMix; uniform vec2 uSize; uniform float uFront;
varying vec2 vUv; varying vec3 vW; varying vec3 vN;
float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float vnoise(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y); }
void main(){
  vec2 m = vUv * uSize;                                   // metres across the stone
  // deep black granite: a faint cloud, fine grain, sparse pale mineral flecks
  float cloud = vnoise(m * 3.0) * 0.6 + vnoise(m * 9.0) * 0.4;
  float grain = vnoise(m * 260.0);
  float fleck = smoothstep(0.93, 0.985, hash(floor(m * 900.0))) * (0.5 + 0.5 * vnoise(m * 40.0));
  vec3 stone = vec3(0.014, 0.0145, 0.016) * (0.8 + 0.4 * cloud) + vec3(0.006) * grain + vec3(0.07, 0.07, 0.075) * fleck;
  // the polish: a soft, controlled reflection of the bright room (stronger at grazing angles, never a mirror)
  vec3 V = normalize(cameraPosition - vW), N = normalize(vN);
  float F = 0.04 + 0.5 * pow(1.0 - max(dot(V, N), 0.0), 5.0);
  vec3 R = reflect(-V, N);
  vec3 env = mix(vec3(0.42, 0.41, 0.39), vec3(0.78, 0.77, 0.74), smoothstep(-0.3, 0.6, R.y)) * mix(1.0, 0.22, uMix);
  vec3 col = stone + env * F * 0.32;
  float t = 0.0;
  vec3 ink = vec3(0.9, 0.885, 0.85) * mix(0.92, 0.8, uMix);         // the white inlay, lit by the room or the plaque's own light
  if (uFront > 0.5) { t = texture2D(map, vUv).r; col = mix(col, ink, t); }
  if (uHDR > 0.5) {
    // (2 January 2027) in the HDR image: the stone and its inlay as drawn, and on the polish the room itself (its
    // probe), softly, as a dark mirror does; the letters, being matte, take none of it
    vec3 base = mix(stone, ink, t);
    float pw = probeIn(vW);
    vec3 refl = pw > 0.0 ? probeShown(vW, R, 2.6) * 0.22 : agxInverse(env * 0.32);
    col = agxInverse(base) + refl * F * (1.0 - t);
  }
  gl_FragColor = vec4(col, 1.0);
}`,
      uniforms: { map: { value: tex }, uMix: { value: 0 }, uSize: { value: new THREE.Vector2(at.w, at.h) }, uFront: { value: 1 }, ...HDRU, ...PROBE_U },
    });
    const side = this.plaqueMat.clone();
    side.uniforms.uFront.value = 0;
    side.uniforms.uHDR = HDRU.uHDR;          // clone() copied the uniforms: share the live ones
    for (const [k, v] of Object.entries(PROBE_U)) side.uniforms[k] = v;
    side.uniforms.map.value = tex;
    const box = new THREE.BoxGeometry(at.w, at.h, D);
    this.plaque = new THREE.Mesh(box, [side, side, side, side, this.plaqueMat, side]);
    const c = b2t(at.centre);
    this.plaque.position.copy(c).addScaledVector(n, OFF + D / 2);
    this.plaque.lookAt(this.plaque.position.clone().add(n));
    this.plaque.name = 'biography-plaque';
    this.group.add(this.plaque);
    // the light behind it: a soft wash on the wall around the stone, brightest at the edge, gone within ~12 cm
    const PAD = 0.22;
    this.haloMat = new THREE.ShaderMaterial({
      vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
      fragmentShader: SCENE_GLSL + /* glsl */`
uniform vec2 uIn; uniform vec2 uOut; uniform float uMix; varying vec2 vUv;
void main(){
  vec2 p = (vUv - 0.5) * uOut;                              // metres from the plaque's centre
  vec2 q = max(abs(p) - uIn * 0.5, 0.0);
  float d = length(q);
  float inside = step(d, 0.0);
  float glow = (1.0 - inside) * exp(-d / 0.045) + inside * 0.9;
  // (2 January 2027) as light in the HDR image: a soft rim even in daylight, a glow that blooms at night
  vec3 c = vec3(1.0, 0.95, 0.86) * glow * (uHDR > 0.5 ? mix(1.1, 3.4, uMix) : mix(0.16, 0.55, uMix));
  gl_FragColor = vec4(c, 1.0);
}`,
      uniforms: { uIn: { value: new THREE.Vector2(at.w - 0.04, at.h - 0.04) }, uOut: { value: new THREE.Vector2(at.w + PAD * 2, at.h + PAD * 2) }, uMix: { value: 0 }, ...HDRU },
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    });
    const halo = new THREE.Mesh(new THREE.PlaneGeometry(at.w + PAD * 2, at.h + PAD * 2), this.haloMat);
    halo.position.copy(c).addScaledVector(n, 0.004);
    halo.lookAt(halo.position.clone().add(n));
    halo.renderOrder = 3;
    this.group.add(halo);
  }

  // ------------------------------------------------------------------------------------------------ inscriptions
  private buildInscription(ins: Inscription) {
    const PXM = 300;
    const draw = async () => {
      const probe = document.createElement('canvas').getContext('2d')!;
      const cap = ins.cap ?? 0.15;                                  // cap height, metres
      const fs = Math.round((cap / 0.64) * PXM);
      const font = `500 ${fs}px ${SERIF}`;
      probe.font = font;
      const sp = fs * 0.13;
      const text = ins.text.toUpperCase();
      // two balanced lines (three if the width demands), words whole
      let lines = [text];
      for (const n of [1, 2, 3]) {
        const words = text.split(' ');
        const target = spacedWidth(probe, text, sp) / n;
        const out: string[] = [];
        let line = '';
        for (const w of words) {
          const t = line ? line + ' ' + w : w;
          if (spacedWidth(probe, t, sp) > target * 1.08 && line && out.length < n - 1) { out.push(line); line = w; } else line = t;
        }
        out.push(line);
        lines = out;
        if (Math.max(...out.map((l) => spacedWidth(probe, l, sp))) <= ins.width * PXM) break;
      }
      const W = Math.ceil(Math.max(...lines.map((l) => spacedWidth(probe, l, sp))) + fs);
      const lh = fs * 1.55, H = Math.ceil(lh * lines.length + fs * 0.6);
      const c = document.createElement('canvas'); c.width = W; c.height = H;
      const g = c.getContext('2d')!;
      g.font = font; g.textBaseline = 'alphabetic';
      lines.forEach((l, i) => {
        const x = (W - spacedWidth(g, l, sp) + sp) / 2, y = fs * 0.3 + lh * (i + 0.72);
        // the letters stand 6 mm off the wall: a fine soft shadow just beneath them, then the bronze
        g.save(); g.filter = `blur(${Math.max(1, fs * 0.02)}px)`; g.fillStyle = 'rgba(40, 32, 24, 0.22)'; spaced(g, l, x + fs * 0.012, y + fs * 0.03, sp); g.restore();
        g.fillStyle = 'rgb(46, 39, 32)'; spaced(g, l, x, y, sp);
      });
      return c;
    };
    const tex = new THREE.CanvasTexture(document.createElement('canvas'));
    tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 8; tex.generateMipmaps = true; tex.minFilter = THREE.LinearMipmapLinearFilter;
    track(tex, draw);
    releaseAfterUpload(tex);
    const n = b2t(ins.normal).sub(b2t([0, 0, 0])).normalize();
    const mat = new THREE.ShaderMaterial({
      vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
      fragmentShader: sceneFS(/* glsl */`
uniform sampler2D map; uniform float uMix; varying vec2 vUv;
void main(){
  vec4 t = texture2D(map, vUv);
  // bronze catches a little of the room's light; at night the letters keep a faint warm edge against the dimmer wall
  vec3 c = t.rgb * mix(1.0, 0.55, uMix) + vec3(0.06, 0.045, 0.03) * uMix * t.a;
  gl_FragColor = vec4(c, t.a);
}`),
      uniforms: { map: { value: tex }, uMix: { value: 0 }, ...HDRU },
      transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2,
    });
    this.inscMats.push(mat);
    const m = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), mat);
    m.position.copy(b2t(ins.at)).addScaledVector(n, 0.006);
    m.lookAt(m.position.clone().add(n));
    m.renderOrder = 4;
    m.visible = false;
    document.fonts.ready.then(draw).then((c) => {
      tex.image = c; tex.needsUpdate = true;
      m.scale.set(c.width / PXM, c.height / PXM, 1);
      m.visible = true;
    });
    return m;
  }

  setMix(v: number) {
    this.plaqueMat.uniforms.uMix.value = v;
    for (const m of (this.plaque.material as THREE.ShaderMaterial[])) m.uniforms.uMix.value = v;
    this.haloMat.uniforms.uMix.value = v;
    for (const m of this.inscMats) m.uniforms.uMix.value = v;
  }
}
