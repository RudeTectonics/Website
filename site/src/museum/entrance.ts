/**
 * The entrance (1 January 2027, the owner's brief): two things built into the atrium's architecture.
 *
 * - The biography, on a plaque of polished deep black granite on the atrium's east wall, on the right as one walks
 *   toward the Architecture Gallery. It stands 38 mm (1.5 in) off the wall on concealed fixings; a continuous soft light
 *   behind it washes the wall around its edges, so it floats on a fine line of light. The lettering is inlaid in white,
 *   set in two columns of a comfortable measure. The stone has a faint mineral grain and a controlled sheen: enough to
 *   read as polished, never enough to glare over the text. Selecting it opens the text in a larger reading view.
 * - An inscription beside the entrance to each gallery, on the wall to its right (2 January 2027; they were above the
 *   portals), as museum wall text: the gallery's name over a hairline, the sentence in light serif capitals and
 *   lower case, graphite letters applied to the wall rather than words in the interface.
 * - (2 January 2027) The plaque is now monumental and upright, 2.5 x 4.0 m, its text in the site's light faces in two columns.
 *
 * Both are drawn once into textures (fonts loaded first) and kept for a lost-context restore (gpu.ts).
 */
import * as THREE from 'three';
import { track, releaseAfterUpload } from './gpu';
import { sceneFS, SCENE_GLSL, HDRU, PROBE_U, PROBE_GLSL } from './post';

const b2t = (v: number[]) => new THREE.Vector3(v[0], v[2], -v[1]);

export interface Biography { title: string; body: string[] }
export interface Inscription { text: string; title?: string; at: number[]; normal: number[]; width: number; cap?: number }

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
    // (2 January 2027) monumental: about four times the stone of before (4.4 x 2.5 m). The text is set in the site's
    // own light faces: the heading in letterspaced Jost, the biography in Cormorant Garamond Light, three columns of
    // about fifty-five characters, generous margins, paragraphs separated by half a line
    const PXM = 880;                                             // texels per metre of stone (a 3.9k x 2.2k mask)
    const CW = Math.round(at.w * PXM), CH = Math.round(at.h * PXM);
    const draw = async () => {
      const c = document.createElement('canvas'); c.width = CW; c.height = CH;
      const g = c.getContext('2d')!;
      g.fillStyle = '#000'; g.fillRect(0, 0, CW, CH);
      g.fillStyle = '#fff';
      g.textBaseline = 'alphabetic';
      // (2 January 2027) portrait, at the owner's request: two columns on the upright stone, three on a wide one
      const NC = at.w > at.h ? 3 : 2, M = 0.3 * PXM, GAP = 0.18 * PXM, colW = (CW - 2 * M - GAP * (NC - 1)) / NC;
      const head = Math.round(0.03 * PXM);
      g.font = `300 ${head}px Jost, "Helvetica Neue", Arial, sans-serif`;
      const sp = 0.34 * head;
      spaced(g, bio.title.toUpperCase(), M, M + head, sp);
      g.fillRect(M, M + head * 2.1, 0.09 * PXM, Math.max(1, 0.0014 * PXM));
      const fs = Math.round((NC === 2 ? 0.052 : 0.047) * PXM), lh = fs * 1.5;
      g.font = `300 ${fs}px ${SERIF}`;
      const lines: { t: string; gap: boolean }[] = [];
      for (const para of bio.body) { const ls = wrap(g, para, colW); ls.forEach((t, i) => lines.push({ t, gap: i === 0 && lines.length > 0 })); }
      const hgt = (l: { gap: boolean }) => lh + (l.gap ? lh * 0.5 : 0);
      const total = lines.reduce((s2, l) => s2 + hgt(l), 0);
      // the columns' block centred in the stone below the heading
      const room = CH - M - (M + head * 3.6);
      const top = M + head * 3.6 + Math.max(0, (room - total / NC) * 0.5);
      // columns of even length, each break moved to a paragraph's start where one is within three lines
      const breaks: number[] = [];
      let acc = 0;
      for (let i = 0, k = 1; i < lines.length && k < NC; i++) {
        acc += hgt(lines[i]);
        if (acc >= (total * k) / NC) {
          let br = i + 1;
          for (let j = i + 1; j < Math.min(lines.length, i + 4); j++) if (lines[j].gap) { br = j; break; }
          breaks.push(br); k++;
        }
      }
      let col = 0, x = M, y = top;
      lines.forEach((l, i) => {
        if (breaks.includes(i)) { col++; x = M + col * (colW + GAP); y = top; }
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
  // (2 January 2027) the depth of an absolute black: faint feldspar crystals a few millimetres across, darker veils
  // within the cloud, and the quartz flecks catching the light only at some angles
  float xtal = smoothstep(0.62, 0.8, vnoise(m * 140.0 + 3.1)) * smoothstep(0.35, 0.7, vnoise(m * 11.0 + 7.0));
  float veil = smoothstep(0.45, 0.75, vnoise(m * 1.4 + 11.0));
  vec3 stone = vec3(0.013, 0.0135, 0.015) * (0.8 + 0.4 * cloud) * (1.0 - 0.25 * veil) + vec3(0.005) * grain
             + vec3(0.03, 0.03, 0.033) * xtal + vec3(0.07, 0.07, 0.075) * fleck;
  // the polish: a soft, controlled reflection of the bright room (stronger at grazing angles, never a mirror)
  vec3 V = normalize(cameraPosition - vW), N = normalize(vN);
  float F = 0.04 + 0.5 * pow(1.0 - max(dot(V, N), 0.0), 5.0);
  vec3 R = reflect(-V, N);
  vec3 env = mix(vec3(0.42, 0.41, 0.39), vec3(0.78, 0.77, 0.74), smoothstep(-0.3, 0.6, R.y)) * mix(1.0, 0.22, uMix);
  // the arris: a hair of polished edge along the stone's perimeter catching the room's light
  vec2 ed = min(vUv, 1.0 - vUv) * uSize;
  float arris = uFront > 0.5 ? (1.0 - smoothstep(0.0, 0.0035, min(ed.x, ed.y))) : 0.0;
  stone += vec3(0.16, 0.155, 0.15) * arris * mix(1.0, 0.45, uMix);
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
    // (2 January 2027) beside each entrance, on the wall to its right, as museum wall text: the gallery's name in
    // letterspaced Jost Light over a hairline, then the sentence in Cormorant Garamond Light, ranged left in short
    // lines; graphite letters applied to the wall, standing a millimetre or two proud (the faintest shadow beneath)
    const PXM = 640;
    const draw = async () => {
      const probe = document.createElement('canvas').getContext('2d')!;
      const cap = ins.cap ?? 0.05;
      const fs = Math.round((cap / 0.62) * PXM);
      const font = `300 ${fs}px ${SERIF}`;
      probe.font = font;
      const W = Math.round(ins.width * PXM);
      const lines = wrap(probe, ins.text, W - fs * 0.4);
      const hs = Math.round(fs * 0.5), hsp = hs * 0.34;
      const lh = fs * 1.36, top = ins.title ? hs * 3.4 : 0;
      const H = Math.ceil(top + lh * lines.length + fs * 0.5);
      const c = document.createElement('canvas'); c.width = W; c.height = H;
      const g = c.getContext('2d')!;
      g.textBaseline = 'alphabetic';
      const ink = 'rgb(52, 47, 42)';
      if (ins.title) {
        g.font = `300 ${hs}px Jost, "Helvetica Neue", Arial, sans-serif`;
        g.fillStyle = ink; spaced(g, ins.title.toUpperCase(), 0, hs, hsp);
        g.fillRect(0, hs * 1.9, Math.round(0.1 * PXM), Math.max(1, Math.round(0.0016 * PXM)));
      }
      g.font = font;
      lines.forEach((l, i) => {
        const y = top + lh * (i + 0.78);
        g.save(); g.filter = `blur(${Math.max(1, fs * 0.025)}px)`; g.fillStyle = 'rgba(40, 34, 28, 0.16)'; g.fillText(l, fs * 0.01, y + fs * 0.02); g.restore();
        g.fillStyle = ink; g.fillText(l, 0, y);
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
  // graphite letters on the plaster: at night, under the museum's own light, a touch lighter against the dimmer wall
  vec3 c = t.rgb * mix(1.0, 0.9, uMix) + vec3(0.03, 0.025, 0.02) * uMix * t.a;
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
