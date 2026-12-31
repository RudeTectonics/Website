/**
 * SYNAPTIC CONVERGENCE (31 December 2026): the suspended sculpture in the dark chamber at the end of the Art wing.
 * "An inquiry into the space between human imagination and machine intelligence."
 *
 * An original, procedural composition, generated here from fixed seeds (the same piece for every visitor):
 *   - a fractured core: the faces of a noise-shaped ellipsoid, a little over half of them kept, each shrunk about its
 *     centre and pushed out by its own amount, so the shell reads as fragments of one form; translucent, lit at its
 *     edges in deep teal and aquamarine;
 *   - filaments: several hundred fine strands traced through a slow swirling flow field that draws them through the
 *     core and splays them out again, each carrying a faint signal along its length; a few in copper and amber;
 *   - architectural fragments: incomplete wireframe volumes and stacked floor plates in ivory, at several scales and
 *     turns, intersecting the form (order against the organic);
 *   - translucent layers: thin planes of tinted glass crossing it at different angles, ruled with fine lines;
 *   - copper arcs, an ember-warm nucleus within the core, luminous nodes where strands converge, and fine particles
 *     drifting in the air around it.
 * Everything is drawn as light (additive, no bloom pass): colours are kept low so that only where strands gather does
 * the light build. All movement is in the shaders and slow: the core breathes and turns, fragments drift out and back
 * over a minute, signals travel, particles drift. The Dark raises its own light a little.
 * Coordinates: three.js; the caller gives the centre.
 */
import * as THREE from 'three';
import { sceneFS, HDRU } from './post';

// (1 January 2027) the installation's title and curatorial text, as the owner wrote them
export const SYNAPTIC = {
  title: 'The Architecture of Air',
  subtitle: 'Conceptual Art Installation',
  text: 'The installation occupies the threshold between presence and absence, suggesting that form is not necessarily defined by the matter it contains, but by the relationships between its fragments. Suspended in apparent defiance of gravity, each element exists independently while contributing to a geometry that can only be understood collectively. Light becomes a material without permanence, continuously reconstructing the composition through movement and perception. What appears to be a physical object is, perhaps, a temporary arrangement of the invisible forces through which the mind gives order to the world.',
};

function rng(seed: number) { let s = seed >>> 0; return () => { s = (s * 1664525 + 1013904223) >>> 0; return s / 4294967296; }; }

const PAL = {
  teal: new THREE.Color(0.05, 0.30, 0.31), aqua: new THREE.Color(0.30, 0.82, 0.73), cyan: new THREE.Color(0.52, 0.93, 0.98),
  copper: new THREE.Color(0.72, 0.43, 0.24), amber: new THREE.Color(0.80, 0.40, 0.13), ivory: new THREE.Color(0.94, 0.91, 0.84),
  // (1 January 2027) hints of orange and purple, set by the form itself: the warm family gathers low in the sculpture,
  // where the strands converge on its lowest node; the violet family high, about its two upper nodes; the teal between
  burnt: new THREE.Color(0.70, 0.29, 0.09), mamber: new THREE.Color(0.80, 0.55, 0.24),
  violet: new THREE.Color(0.58, 0.44, 0.88), purple: new THREE.Color(0.36, 0.14, 0.58),
};

const COMMON = /* glsl */`
uniform float uTime, uGain, uBreath;
float h1(float n){ return fract(sin(n) * 43758.5453); }
vec3 drift(vec3 p, float s){
  return vec3(sin(uTime * 0.21 + p.y * 1.3 + s * 6.0), sin(uTime * 0.17 + p.z * 1.1 + s * 4.0), sin(uTime * 0.19 + p.x * 1.2 + s * 5.0));
}`;

/** a slow, divergence-light flow around the centre: a swirl about the vertical, a lift, a pull through the core */
function flow(p: THREE.Vector3, out: THREE.Vector3) {
  const r = Math.hypot(p.x, p.z) + 1e-4;
  const swirl = new THREE.Vector3(-p.z / r, 0, p.x / r).multiplyScalar(0.9 / (0.6 + r));
  const n = new THREE.Vector3(
    Math.sin(p.y * 1.7 + p.z * 0.9) + Math.sin(p.z * 2.3 + 1.1) * 0.5,
    Math.sin(p.z * 1.3 + p.x * 1.1 + 0.4) * 0.8,
    Math.sin(p.x * 1.9 + p.y * 0.7 + 2.0) + Math.sin(p.y * 2.1) * 0.5);
  const pull = p.clone().multiplyScalar(-0.35 / (0.4 + p.length()));
  out.copy(swirl).add(n.multiplyScalar(0.42)).add(pull).add(new THREE.Vector3(0, 0.12, 0));
  return out.normalize();
}

export class Synaptic {
  group = new THREE.Group();
  proxy: THREE.Mesh;
  private mats: THREE.ShaderMaterial[] = [];
  private gain = 1;
  private gainT = 1;
  constructor(centre: THREE.Vector3, small = false) {
    this.group.position.copy(centre);
    // (1 January 2027) monumental: half as tall again, a fifth broader, in the 11 m chamber; the lines stay hair-fine,
    // so it remains as open and permeable as before
    this.group.scale.set(1.22, 1.55, 1.22);
    const U = { uTime: { value: 0 }, uGain: { value: 1 }, uBreath: { value: 0 } };
    const mk = (vs: string, fs: string, extra: Record<string, THREE.IUniform> = {}, side: THREE.Side = THREE.DoubleSide) => {
      const m = new THREE.ShaderMaterial({ vertexShader: COMMON + vs, fragmentShader: sceneFS(COMMON + fs, 2.5), uniforms: { ...U, ...HDRU, ...extra },
        transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side });
      this.mats.push(m);
      return m;
    };
    const R = rng(20261231);

    // ------------------------------------------------------------------ the fractured core
    // (a shell of fragments: each a faint translucent plane with a fine outline, lit more strongly at its edges)
    const FRAG = /* glsl */`
vec3 fragPos(vec3 p0, vec3 cen, vec2 aux, out mat2 r){
  float o = aux.x * (1.0 + 0.35 * sin(uTime * 0.1 + aux.y * 6.283));
  vec3 p = p0 + normalize(cen) * o;
  p *= 1.0 + 0.018 * sin(uTime * 0.6 + aux.y * 2.0);
  float t = uTime * 0.012; r = mat2(cos(t), -sin(t), sin(t), cos(t)); p.xz = r * p.xz;
  return p;
}`;
    const NODES = [[0.15, 0.55, 0.2], [-0.45, 0.1, -0.25], [0.5, -0.3, -0.1], [-0.1, -0.75, 0.35], [0.05, 1.15, -0.3], [-0.6, 0.85, 0.4], [0.7, 0.45, 0.45]]
      .map(([x, y, z]) => new THREE.Vector3(x, y, z));
    {
      const ico = new THREE.IcosahedronGeometry(1, 3).toNonIndexed();
      const P = ico.getAttribute('position') as THREE.BufferAttribute;
      const pos: number[] = [], nrm: number[] = [], cen: number[] = [], aux: number[] = [];
      const lp: number[] = [], lc: number[] = [], la: number[] = [];
      const a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3(), m = new THREE.Vector3();
      const shape = (v: THREE.Vector3) => {
        const k = 1 + 0.22 * Math.sin(v.x * 3.1 + v.y * 1.7) + 0.16 * Math.sin(v.y * 4.3 - v.z * 2.2) + 0.1 * Math.sin(v.z * 5.7 + v.x * 3.3);
        return v.set(v.x * 1.0 * k, v.y * 1.32 * k, v.z * 0.9 * k);
      };
      for (let i = 0; i < P.count; i += 3) {
        a.fromBufferAttribute(P, i); b.fromBufferAttribute(P, i + 1); c.fromBufferAttribute(P, i + 2);
        m.copy(a).add(b).add(c).divideScalar(3);
        // a little over half kept, fewer on the flank facing the entrance (the form opens toward the visitor)
        const keep = 0.5 + 0.25 * Math.sin(m.x * 2.0 + m.y * 1.3) - 0.2 * Math.max(0, m.x);
        if (R() > keep) continue;
        shape(a); shape(b); shape(c);
        const mc = a.clone().add(b).add(c).divideScalar(3);
        const sh = 0.72 + 0.2 * R();
        const out = 0.04 + Math.pow(R(), 2.4) * 0.6;
        const n = b.clone().sub(a).cross(c.clone().sub(a)).normalize();
        const sd = R();
        const q = [a, b, c].map((v) => v.clone().sub(mc).multiplyScalar(sh).add(mc));
        for (const v of q) { pos.push(v.x, v.y, v.z); nrm.push(n.x, n.y, n.z); cen.push(mc.x, mc.y, mc.z); aux.push(out, sd); }
        for (let e = 0; e < 3; e++) {
          const u = q[e], w = q[(e + 1) % 3];
          lp.push(u.x, u.y, u.z, w.x, w.y, w.z);
          for (let j = 0; j < 2; j++) { lc.push(mc.x, mc.y, mc.z); la.push(out, sd); }
        }
      }
      const g = new THREE.BufferGeometry();
      g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
      g.setAttribute('normal', new THREE.Float32BufferAttribute(nrm, 3));
      g.setAttribute('aCen', new THREE.Float32BufferAttribute(cen, 3));
      g.setAttribute('aAux', new THREE.Float32BufferAttribute(aux, 2));
      const mat = mk(FRAG + /* glsl */`
attribute vec3 aCen; attribute vec2 aAux; varying vec3 vN; varying vec3 vV; varying float vS; varying float vR; varying float vY;
void main(){
  mat2 r; vec3 p = fragPos(position, aCen, aAux, r);
  vec3 n = normal; n.xz = r * n.xz;
  vec4 w = modelMatrix * vec4(p, 1.0);
  vN = normalize(mat3(modelMatrix) * n); vV = normalize(cameraPosition - w.xyz); vS = aAux.y; vR = length(p); vY = p.y;
  gl_Position = projectionMatrix * viewMatrix * w;
}`, /* glsl */`
varying vec3 vN; varying vec3 vV; varying float vS; varying float vR; varying float vY;
uniform vec3 cTeal, cAqua, cCyan, cBurnt, cViolet;
void main(){
  float f = 1.0 - abs(dot(vN, vV));
  float edge = pow(f, 2.0);
  vec3 col = mix(cTeal, cAqua, 0.25 + 0.75 * edge) + cCyan * pow(f, 6.0) * 0.5;
  // the lower fragments warm toward burnt orange, the upper toward violet; restrained, strongest at the edges
  float lo = smoothstep(-0.35, -1.25, vY), hi = smoothstep(0.45, 1.45, vY);
  col = mix(col, cBurnt * (0.6 + 0.8 * edge), lo * 0.5);
  col = mix(col, cViolet * (0.6 + 0.8 * edge), hi * 0.45);
  float pulse = 0.85 + 0.15 * sin(uTime * 0.7 + vS * 9.0 + vR * 3.0);
  gl_FragColor = vec4(col * (0.075 + 0.26 * edge) * pulse * uGain, 1.0);
}`, { cTeal: { value: PAL.teal }, cAqua: { value: PAL.aqua }, cCyan: { value: PAL.cyan }, cBurnt: { value: PAL.burnt }, cViolet: { value: PAL.violet } });
      const core = new THREE.Mesh(g, mat);
      core.renderOrder = 12;
      this.group.add(core);
      // the fragments' outlines: fine aquamarine edges, a few in ivory
      const lg = new THREE.BufferGeometry();
      lg.setAttribute('position', new THREE.Float32BufferAttribute(lp, 3));
      lg.setAttribute('aCen', new THREE.Float32BufferAttribute(lc, 3));
      lg.setAttribute('aAux', new THREE.Float32BufferAttribute(la, 2));
      const lmat = mk(FRAG + /* glsl */`
attribute vec3 aCen; attribute vec2 aAux; varying float vS; varying float vD;
void main(){ mat2 r; vec3 p = fragPos(position, aCen, aAux, r); vS = aAux.y; vec4 w = modelMatrix * vec4(p, 1.0); vD = distance(w.xyz, cameraPosition); gl_Position = projectionMatrix * viewMatrix * w; }`, /* glsl */`
varying float vS; varying float vD; uniform vec3 cAqua, cIvory;
void main(){ vec3 c = vS > 0.86 ? cIvory : cAqua; gl_FragColor = vec4(c * (0.2 + 0.1 * sin(uTime * 0.5 + vS * 30.0)) * clamp(6.0 / vD, 0.7, 1.3) * uGain, 1.0); }`,
      { cAqua: { value: PAL.aqua }, cIvory: { value: PAL.ivory } });
      const outl = new THREE.LineSegments(lg, lmat);
      outl.renderOrder = 12;
      this.group.add(outl);
    }

    // ------------------------------------------------------------------ filaments
    {
      const N = small ? 200 : 460;
      const pos: number[] = [], aT: number[] = [], aS: number[] = [], col: number[] = [];
      const p = new THREE.Vector3(), d = new THREE.Vector3(), w = new THREE.Vector3();
      for (let i = 0; i < N; i++) {
        // a strand enters from the air around the form, passes through two of its synaptic nodes, and leaves again:
        // many strands share nodes, so they gather into bundles where they converge and splay out between
        const u = R() * 2 - 1, th = R() * Math.PI * 2, rr = 1.7 + R() * 0.6;
        p.set(Math.sqrt(1 - u * u) * Math.cos(th) * rr, u * rr * 1.25, Math.sqrt(1 - u * u) * Math.sin(th) * rr);
        const n1 = Math.floor(R() * NODES.length);
        let n2 = Math.floor(R() * NODES.length); if (n2 === n1) n2 = (n2 + 1) % NODES.length;
        const u2 = R() * 2 - 1, th2 = R() * Math.PI * 2;
        const exit = new THREE.Vector3(Math.sqrt(1 - u2 * u2) * Math.cos(th2) * 2.5, u2 * 2.8, Math.sqrt(1 - u2 * u2) * Math.sin(th2) * 2.5);
        const targets = [NODES[n1], NODES[n2], exit];
        const low = n1 === 3 || n2 === 3, high = n1 === 4 || n2 === 4 || n1 === 5 || n2 === 5;
        const rr2 = R();
        const warm = (low && rr2 < 0.42) || rr2 < 0.04, violet = !warm && high && rr2 < 0.4, ivory = !warm && !violet && R() < 0.1;
        const c = warm ? (R() < 0.45 ? PAL.burnt : R() < 0.6 ? PAL.mamber : PAL.copper)
          : violet ? (R() < 0.55 ? PAL.violet : PAL.purple)
          : ivory ? PAL.ivory : PAL.teal.clone().lerp(R() < 0.5 ? PAL.aqua : PAL.cyan, 0.35 + 0.65 * R());
        const step = 0.045 + R() * 0.02, seed = R(), wob = 0.35 + R() * 0.4;
        let prev = p.clone(), ti = 0;
        const S2 = 160;
        for (let k = 1; k < S2; k++) {
          const tg = targets[ti];
          w.copy(tg).sub(p);
          if (ti < 2 && w.length() < 0.14) { ti++; continue; }
          flow(p, d);
          d.multiplyScalar(wob).add(w.normalize());
          p.addScaledVector(d.normalize(), step);
          if (ti === 2 && p.length() > 2.45) break;
          pos.push(prev.x, prev.y, prev.z, p.x, p.y, p.z);
          aT.push((k - 1) / S2, k / S2); aS.push(seed, seed);
          for (let j = 0; j < 2; j++) col.push(c.r, c.g, c.b);
          prev = p.clone();
        }
      }
      const g = new THREE.BufferGeometry();
      g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
      g.setAttribute('aT', new THREE.Float32BufferAttribute(aT, 1));
      g.setAttribute('aS', new THREE.Float32BufferAttribute(aS, 1));
      g.setAttribute('color', new THREE.Float32BufferAttribute(col, 3));
      const mat = mk(/* glsl */`
attribute float aT; attribute float aS; attribute vec3 color; varying float vT; varying float vS; varying vec3 vC; varying float vD;
void main(){
  vec3 p = position + drift(position, aS) * 0.025;
  vT = aT; vS = aS; vC = color;
  vec4 w = modelMatrix * vec4(p, 1.0); vD = distance(w.xyz, cameraPosition);
  gl_Position = projectionMatrix * viewMatrix * w;
}`, /* glsl */`
varying float vT; varying float vS; varying vec3 vC; varying float vD;
void main(){
  float ends = smoothstep(0.0, 0.06, vT) * (1.0 - smoothstep(0.55, 0.9, vT));
  float sig = fract(uTime * (0.05 + 0.05 * vS) + vS * 7.0);
  float pulse = exp(-pow((vT - sig) * 14.0, 2.0));
  float a = ends * (0.14 + 0.62 * pulse) * (0.7 + 0.3 * sin(uTime * 0.4 + vS * 20.0));
  gl_FragColor = vec4(vC * a * uGain * clamp(5.0 / vD, 0.6, 1.4), 1.0);
}`);
      const lines = new THREE.LineSegments(g, mat);
      lines.renderOrder = 13;
      this.group.add(lines);
    }

    // ------------------------------------------------------------------ architectural fragments (ivory wireframe)
    {
      const pos: number[] = [], aS: number[] = [];
      const seg = (a: THREE.Vector3, b: THREE.Vector3, s: number) => { pos.push(a.x, a.y, a.z, b.x, b.y, b.z); aS.push(s, s); };
      const boxes = [
        [0.0, 0.1, 0.0, 2.2, 3.2, 1.6, 0.26], [0.5, 0.9, -0.3, 1.1, 1.3, 1.1, -0.52], [-0.7, -0.6, 0.4, 1.5, 0.9, 1.2, 0.78],
        [0.2, -1.2, 0.1, 3.0, 0.5, 2.0, 0.0], [-0.3, 1.5, 0.2, 0.8, 1.8, 0.8, 1.05], [0.9, -0.2, 0.6, 0.6, 2.4, 0.6, -0.26],
        [-1.1, 0.4, -0.5, 0.9, 0.9, 2.4, 0.39], [0.0, 0.0, 0.0, 3.6, 4.4, 3.0, -0.13],
      ];
      for (const [cx, cy, cz, sx, sy, sz, rot] of boxes) {
        const s = R();
        const M = new THREE.Matrix4().makeRotationY(rot).setPosition(cx, cy, cz);
        const v = (x: number, y: number, z: number) => new THREE.Vector3(x * sx / 2, y * sy / 2, z * sz / 2).applyMatrix4(M);
        const E: [number[], number[]][] = [];
        for (const y of [-1, 1]) for (const [a, b] of [[[-1, -1], [1, -1]], [[1, -1], [1, 1]], [[1, 1], [-1, 1]], [[-1, 1], [-1, -1]]]) E.push([[a[0], y, a[1]], [b[0], y, b[1]]]);
        for (const [x, z] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) E.push([[x, -1, z], [x, 1, z]]);
        for (const [a, b] of E) if (R() > 0.32) seg(v(a[0], a[1], a[2]), v(b[0], b[1], b[2]), s);
        // floor plates with fine mullions within some volumes
        if (sy > 1.2 && R() < 0.75) {
          const n = Math.max(2, Math.round(sy / 0.42));
          for (let k = 1; k < n; k++) {
            const y = -1 + (2 * k) / n;
            if (R() < 0.45) continue;
            for (const [a, b] of [[[-1, -1], [1, -1]], [[1, -1], [1, 1]], [[1, 1], [-1, 1]], [[-1, 1], [-1, -1]]]) if (R() > 0.2) seg(v(a[0], y, a[1]), v(b[0], y, b[1]), s);
            const m = 3 + Math.floor(R() * 5);
            for (let j = 1; j < m; j++) if (R() < 0.6) { const x = -1 + (2 * j) / m; seg(v(x, y, -1), v(x, y - 2 / n * 0.9, -1), s); }
          }
        }
      }
      const g = new THREE.BufferGeometry();
      g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
      g.setAttribute('aS', new THREE.Float32BufferAttribute(aS, 1));
      const mat = mk(/* glsl */`
attribute float aS; varying float vS; varying float vY;
void main(){
  float t = uTime * 0.006 * (aS > 0.5 ? 1.0 : -0.7); mat2 r = mat2(cos(t), -sin(t), sin(t), cos(t));
  vec3 p = position; p.xz = r * p.xz;
  vS = aS; vY = p.y;
  gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);
}`, /* glsl */`
uniform vec3 cIvory, cCyan; varying float vS; varying float vY;
void main(){
  float a = 0.27 + 0.07 * sin(uTime * 0.25 + vS * 11.0 + vY * 2.0);
  gl_FragColor = vec4(mix(cIvory, cCyan, 0.25 * vS) * a * uGain, 1.0);
}`, { cIvory: { value: PAL.ivory }, cCyan: { value: PAL.cyan } });
      const lines = new THREE.LineSegments(g, mat);
      lines.renderOrder = 11;
      this.group.add(lines);
    }

    // ------------------------------------------------------------------ translucent layers
    {
      const planes = small ? 8 : 14;
      for (let i = 0; i < planes; i++) {
        const w = 0.7 + R() * 1.6, h = 0.5 + R() * 1.4;
        const g = new THREE.PlaneGeometry(w, h);
        const mat = mk(/* glsl */`
varying vec2 vUv; varying vec3 vN; varying vec3 vV;
void main(){ vUv = uv; vec4 w = modelMatrix * vec4(position, 1.0); vN = normalize(mat3(modelMatrix) * normal); vV = normalize(cameraPosition - w.xyz); gl_Position = projectionMatrix * viewMatrix * w; }`, /* glsl */`
varying vec2 vUv; varying vec3 vN; varying vec3 vV; uniform vec3 cA, cB; uniform float uSeed;
void main(){
  vec2 q = abs(vUv - 0.5) * 2.0;
  float edge = smoothstep(1.0, 0.9, max(q.x, q.y));
  float rule = smoothstep(0.82, 1.0, abs(fract(vUv.y * 26.0 + uSeed) - 0.5) * 2.0) * 0.6;
  float rim = smoothstep(0.94, 1.0, max(q.x, q.y));
  float f = 0.35 + 0.65 * (1.0 - abs(dot(vN, vV)));
  vec3 c = mix(cA, cB, vUv.y) * (0.06 + 0.07 * rule) * f + cB * rim * 0.16;
  gl_FragColor = vec4(c * edge * uGain, 1.0);
}`, { cA: { value: PAL.teal }, cB: { value: PAL.aqua }, uSeed: { value: R() } });
        const m = new THREE.Mesh(g, mat);
        m.position.set((R() - 0.5) * 2.2, (R() - 0.5) * 2.6, (R() - 0.5) * 1.8);
        if (m.position.y > 0.55) { mat.uniforms.cA.value = PAL.purple; mat.uniforms.cB.value = PAL.violet; }
        else if (m.position.y < -0.6) { mat.uniforms.cB.value = PAL.mamber; }
        m.rotation.set((R() - 0.5) * 1.2, R() * Math.PI, (R() - 0.5) * 0.8);
        m.renderOrder = 10;
        this.group.add(m);
      }
    }

    // ------------------------------------------------------------------ copper arcs
    {
      const pos: number[] = [];
      for (let i = 0; i < 6; i++) {
        const rx = 1.3 + R() * 1.3, ry = 0.9 + R() * 1.6, tilt = (R() - 0.5) * 1.6, rot = R() * Math.PI, a0 = R() * 6.28, span = 1.6 + R() * 2.6;
        const M = new THREE.Matrix4().makeRotationY(rot).multiply(new THREE.Matrix4().makeRotationX(tilt));
        let prev: THREE.Vector3 | undefined;
        for (let k = 0; k <= 90; k++) {
          const a = a0 + (span * k) / 90;
          const v = new THREE.Vector3(Math.cos(a) * rx, Math.sin(a * 2.0) * 0.12, Math.sin(a) * ry).applyMatrix4(M);
          if (prev) pos.push(prev.x, prev.y, prev.z, v.x, v.y, v.z);
          prev = v;
        }
      }
      const g = new THREE.BufferGeometry();
      g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
      const mat = mk(/* glsl */`
varying vec3 vP;
void main(){ float t = -uTime * 0.01; mat2 r = mat2(cos(t), -sin(t), sin(t), cos(t)); vec3 p = position; p.xz = r * p.xz; vP = p; gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0); }`, /* glsl */`
uniform vec3 cCopper, cAmber; varying vec3 vP;
void main(){ float k = 0.5 + 0.5 * sin(vP.y * 4.0 + uTime * 0.3); gl_FragColor = vec4(mix(cCopper, cAmber, k) * 0.3 * uGain, 1.0); }`,
      { cCopper: { value: PAL.copper }, cAmber: { value: PAL.amber } });
      const arcs = new THREE.LineSegments(g, mat);
      arcs.renderOrder = 13;
      this.group.add(arcs);
    }

    // ------------------------------------------------------------------ particles, nodes, the nucleus
    {
      const N = small ? 1100 : 2600;
      const pos: number[] = [], aS: number[] = [], aK: number[] = [], aF: number[] = [];
      for (let i = 0; i < N; i++) {
        const node = i < 70;
        const ni = i % NODES.length;
        aF.push(node ? (ni === 3 ? 1 : ni === 4 || ni === 5 ? 2 : 0) : 0);
        let x: number, y: number, z: number;
        if (node) {                                         // gathered about the synaptic nodes
          const nd = NODES[i % NODES.length], r = i < NODES.length ? 0 : 0.05 + R() * 0.25;
          const u = R() * 2 - 1, th = R() * Math.PI * 2;
          x = nd.x + Math.sqrt(1 - u * u) * Math.cos(th) * r; y = nd.y + u * r; z = nd.z + Math.sqrt(1 - u * u) * Math.sin(th) * r;
        } else {
          const r = 0.6 + Math.pow(R(), 0.7) * 2.8, u = R() * 2 - 1, th = R() * Math.PI * 2;
          x = Math.sqrt(1 - u * u) * Math.cos(th) * r; y = u * r * 1.2; z = Math.sqrt(1 - u * u) * Math.sin(th) * r;
        }
        pos.push(x, y, z);
        aS.push(R()); aK.push(node ? 1 : R() < 0.06 ? 2 : 0);
      }
      pos.push(0.0, 0.2, 0.0); aS.push(0.3); aK.push(4); aF.push(0);              // the inner glow
      pos.push(0.12, -0.15, 0.05); aS.push(0.5); aK.push(3); aF.push(0);         // the nucleus
      const g = new THREE.BufferGeometry();
      g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
      g.setAttribute('aS', new THREE.Float32BufferAttribute(aS, 1));
      g.setAttribute('aK', new THREE.Float32BufferAttribute(aK, 1));
      g.setAttribute('aF', new THREE.Float32BufferAttribute(aF, 1));
      const mat = mk(/* glsl */`
attribute float aS; attribute float aK; attribute float aF; varying float vK; varying float vS; varying float vA; varying float vF;
uniform float uPx;
void main(){
  vec3 p = position + (aK < 0.5 ? drift(position * 0.7, aS) * 0.12 : drift(position, aS) * 0.02);
  vec4 mv = modelViewMatrix * vec4(p, 1.0);
  float size = aK > 3.5 ? 4.2 : aK > 2.5 ? 1.0 : aK > 0.5 && aK < 1.5 ? 0.07 : 0.016 + 0.014 * aS;
  gl_PointSize = clamp(size * uPx / -mv.z, 1.0, aK > 3.5 ? 900.0 : aK > 2.5 ? 220.0 : 40.0);
  vK = aK; vS = aS; vF = aF;
  vA = aK > 0.5 && aK < 1.5 ? 0.5 + 0.5 * sin(uTime * (0.6 + aS) + aS * 30.0) : 0.6 + 0.4 * sin(uTime * 1.3 + aS * 50.0);
  if (aK > 3.5) vA = 0.9 + 0.1 * sin(uTime * 0.3);
  gl_Position = projectionMatrix * mv;
}`, /* glsl */`
varying float vK; varying float vS; varying float vA; varying float vF; uniform vec3 cCyan, cIvory, cAmber, cAqua, cBurnt, cViolet;
void main(){
  vec2 q = gl_PointCoord - 0.5; float r = length(q) * 2.0;
  if (r > 1.0) discard;
  float soft = exp(-r * r * (vK > 3.5 ? 3.0 : vK > 2.5 ? 5.0 : 3.5));
  vec3 c = vK > 3.5 ? cAqua * 0.5 : vK > 2.5 ? mix(cAmber, cIvory, 0.35) : vK > 1.5 ? cAmber : vK > 0.5 ? mix(cAqua, cCyan, vS) : mix(cCyan, cIvory, vS * 0.6);
  if (vF > 1.5) c = mix(cViolet, cIvory, vS * 0.3) * 1.15; else if (vF > 0.5) c = mix(cBurnt, cAmber, vS) * 1.2;
  float a = vK > 3.5 ? 0.14 : vK > 2.5 ? 0.55 : vK > 0.5 && vK < 1.5 ? 0.5 : 0.5;
  gl_FragColor = vec4(c * soft * a * vA * uGain, 1.0);
}`, { cCyan: { value: PAL.cyan }, cIvory: { value: PAL.ivory }, cAmber: { value: PAL.amber }, cAqua: { value: PAL.aqua }, cBurnt: { value: PAL.burnt }, cViolet: { value: PAL.violet }, uPx: { value: 900 } });
      const pts = new THREE.Points(g, mat);
      pts.renderOrder = 14;
      this.group.add(pts);
      this.pointMat = mat;
    }

    // picking: the volume it occupies
    this.proxy = new THREE.Mesh(new THREE.SphereGeometry(2.2, 16, 12), new THREE.MeshBasicMaterial({ visible: false }));
    this.proxy.scale.set(1.22, 1.55, 1.22);
    this.proxy.position.copy(centre);
    this.proxy.updateMatrixWorld(true);
    for (const o of this.group.children) o.frustumCulled = false;
  }
  private pointMat?: THREE.ShaderMaterial;
  /** The Dark raises its light a little */
  setMode(m: number) { this.gainT = m ? 1.35 : 1; }
  update(time: number, dt: number, viewportH: number, visible: boolean) {
    this.group.visible = visible;
    if (!visible) return;
    this.gain += (this.gainT - this.gain) * (1 - Math.exp(-dt * 0.8));
    for (const m of this.mats) { m.uniforms.uTime.value = time; m.uniforms.uGain.value = this.gain; }
    if (this.pointMat) this.pointMat.uniforms.uPx.value = viewportH * 0.9;
  }
}
