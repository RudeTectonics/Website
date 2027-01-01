/**
 * The Architecture hall's models (3 January 2027, the owner: "more fine detail, smaller scale elements, interior lighting
 * coming from the inside like an actual building ... they need to reflect whatever project it is on the wall").
 *
 * Five models, each on the table in front of its own project's image (exhibits.json, museum4.py TABLES): Mercedes-Benz
 * Stadium, Longgang International Arts Center, Zhumadian International Convention and Exhibition Center, Guangzhou
 * Convention Center, and the Javits Center expansion on its plinth before the end wall. They are interpretive models of
 * the buildings' forms, read from the owner's images of the projects (not survey models), made as a model maker would:
 * white massing on a base board with the streets scored into it, clear acrylic for the glass with its mullion grid
 * drawn fine, the small things that give scale (roof ribs, fins, space frames, trees), and warm light inside, floor by
 * floor, seen through the glass (stronger in The Dark).
 *
 * Drawn by the site, not baked: four draw calls per model (white, glass, light, lines), built once from these recipes.
 * Coordinates: each recipe works in the real building's metres (u east, v north, w up) about its own centre; the
 * model's scale and the table's top (Blender coordinates) place it. three.js = (x, z, -y).
 */
import * as THREE from 'three';
import { sceneFS, HDRU } from './post';

type P3 = [number, number, number];
type RGB = [number, number, number];
const WHITE: RGB = [0.93, 0.925, 0.905], BOARD: RGB = [0.86, 0.85, 0.83], SOFT: RGB = [0.8, 0.8, 0.78];
const LINE: RGB = [0.36, 0.36, 0.35], LINE_L: RGB = [0.62, 0.62, 0.6], GLOW: RGB = [1.0, 0.78, 0.5], GLOW_C: RGB = [0.92, 0.95, 1.0];

export interface ModelDef {
  id: string; project: string; title: string; place: string; scale: number;
  /** the table's top at its centre (Blender) and the half extents of what stands on it (Blender axes) */
  c: P3; half: P3;
}
export const MODEL_DEFS: ModelDef[] = [
  { id: 'model-mbs', project: 'mbs', title: 'Mercedes-Benz Stadium', place: 'Atlanta', scale: 350, c: [0, 33.0, 0.90], half: [0.56, 1.6, 0.25] },
  { id: 'model-longgang', project: 'longgang', title: 'Longgang International Arts Center', place: 'Shenzhen', scale: 300, c: [0, 45.1, 0.90], half: [0.56, 1.6, 0.16] },
  { id: 'model-zmd', project: 'zmd', title: 'Zhumadian International Convention and Exhibition Center', place: 'Zhumadian', scale: 450, c: [0, 55.5, 0.90], half: [0.56, 1.6, 0.14] },
  { id: 'model-gz', project: 'gz', title: 'Guangzhou Convention Center', place: 'Guangzhou', scale: 450, c: [0, 67.6, 0.90], half: [0.56, 1.6, 0.14] },
  { id: 'model-javits', project: 'javits', title: 'Javits Center Expansion', place: 'New York', scale: 200, c: [0, 74.5, 0.86], half: [0.78, 1.3, 0.24] },
];

/** a model's pieces, gathered in three.js space */
class Kit {
  s: number[] = []; sn: number[] = []; sc: number[] = [];
  g: number[] = []; gn: number[] = [];
  e: number[] = []; ec: number[] = [];
  l: number[] = []; lc: number[] = [];
  constructor(private o: THREE.Vector3, private k: number) {}
  /** real metres about the building's centre (u east, v north, w up) -> three.js */
  T(p: P3): P3 { return [this.o.x + p[0] * this.k, this.o.y + p[2] * this.k, this.o.z - p[1] * this.k]; }
  private tri3(buf: 's' | 'g' | 'e', a: P3, b: P3, c: P3, col: RGB) {
    const A = this.T(a), B = this.T(b), C = this.T(c);
    if (buf === 'e') { this.e.push(...A, ...B, ...C); for (let i = 0; i < 3; i++) this.ec.push(...col); return; }
    const ux = B[0] - A[0], uy = B[1] - A[1], uz = B[2] - A[2], vx = C[0] - A[0], vy = C[1] - A[1], vz = C[2] - A[2];
    let nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx;
    const L = Math.hypot(nx, ny, nz) || 1; nx /= L; ny /= L; nz /= L;
    if (buf === 's') { this.s.push(...A, ...B, ...C); for (let i = 0; i < 3; i++) { this.sn.push(nx, ny, nz); this.sc.push(...col); } }
    else { this.g.push(...A, ...B, ...C); for (let i = 0; i < 3; i++) this.gn.push(nx, ny, nz); }
  }
  tri(buf: 's' | 'g' | 'e', a: P3, b: P3, c: P3, col: RGB = WHITE) { this.tri3(buf, a, b, c, col); }
  quad(buf: 's' | 'g' | 'e', a: P3, b: P3, c: P3, d: P3, col: RGB = WHITE) { this.tri3(buf, a, b, c, col); this.tri3(buf, a, c, d, col); }
  box(u0: number, u1: number, v0: number, v1: number, w0: number, w1: number, buf: 's' | 'g' | 'e' = 's', col: RGB = WHITE, top = true) {
    const p = (u: number, v: number, w: number): P3 => [u, v, w];
    if (top) this.quad(buf, p(u0, v0, w1), p(u1, v0, w1), p(u1, v1, w1), p(u0, v1, w1), col);
    this.quad(buf, p(u0, v0, w0), p(u1, v0, w0), p(u1, v0, w1), p(u0, v0, w1), col);
    this.quad(buf, p(u1, v1, w0), p(u0, v1, w0), p(u0, v1, w1), p(u1, v1, w1), col);
    this.quad(buf, p(u1, v0, w0), p(u1, v1, w0), p(u1, v1, w1), p(u1, v0, w1), col);
    this.quad(buf, p(u0, v1, w0), p(u0, v0, w0), p(u0, v0, w1), p(u0, v1, w1), col);
  }
  line(a: P3, b: P3, col: RGB = LINE) { this.l.push(...this.T(a), ...this.T(b)); this.lc.push(...col, ...col); }
  poly(pts: P3[], col: RGB = LINE, closed = false) {
    for (let i = 0; i + 1 < pts.length; i++) this.line(pts[i], pts[i + 1], col);
    if (closed && pts.length > 2) this.line(pts[pts.length - 1], pts[0], col);
  }
  /** a glass box: clear panes, its mullions and transoms drawn fine, floors lit from inside */
  glassBox(u0: number, u1: number, v0: number, v1: number, w0: number, w1: number, bay: number, floor: number, lit = 1.0) {
    this.box(u0, u1, v0, v1, w0, w1, 'g');
    const rows = Math.max(1, Math.round((w1 - w0) / floor));
    for (const [a, b, fixed, along] of [[u0, u1, v0, 'u'], [u0, u1, v1, 'u'], [v0, v1, u0, 'v'], [v0, v1, u1, 'v']] as const) {
      const n = Math.max(1, Math.round((b - a) / bay));
      for (let i = 0; i <= n; i++) {
        const t = a + ((b - a) * i) / n;
        this.line(along === 'u' ? [t, fixed, w0] : [fixed, t, w0], along === 'u' ? [t, fixed, w1] : [fixed, t, w1], LINE_L);
      }
      for (let j = 1; j < rows; j++) {
        const w = w0 + ((w1 - w0) * j) / rows;
        this.line(along === 'u' ? [a, fixed, w] : [fixed, a, w], along === 'u' ? [b, fixed, w] : [fixed, b, w], LINE_L);
      }
    }
    // the floors inside, lit, a little in from the glass
    const inset = Math.min(2.5, (u1 - u0) * 0.08, (v1 - v0) * 0.08);
    for (let j = 0; j < rows; j++) {
      const w = w0 + ((w1 - w0) * j) / rows + 0.4;
      const k = lit * (j === 0 ? 1.0 : 0.8);
      this.quad('e', [u0 + inset, v0 + inset, w], [u1 - inset, v0 + inset, w], [u1 - inset, v1 - inset, w], [u0 + inset, v1 - inset, w], [GLOW[0] * k, GLOW[1] * k, GLOW[2] * k]);
    }
  }
  /** a smooth roof or landform: w = f(u, v) over a rectangle, with an underside `th` below, and ribs drawn along u or v */
  surface(u0: number, u1: number, v0: number, v1: number, nu: number, nv: number, f: (u: number, v: number) => number, th: number,
    ribs?: { along: 'u' | 'v'; every: number; col?: RGB }) {
    const P = (i: number, j: number, d = 0): P3 => { const u = u0 + ((u1 - u0) * i) / nu, v = v0 + ((v1 - v0) * j) / nv; return [u, v, f(u, v) - d]; };
    for (let i = 0; i < nu; i++) for (let j = 0; j < nv; j++) {
      this.quad('s', P(i, j), P(i + 1, j), P(i + 1, j + 1), P(i, j + 1));
      this.quad('s', P(i, j + 1, th), P(i + 1, j + 1, th), P(i + 1, j, th), P(i, j, th), SOFT);
    }
    for (let i = 0; i < nu; i++) { this.quad('s', P(i, 0, th), P(i + 1, 0, th), P(i + 1, 0), P(i, 0)); this.quad('s', P(i + 1, nv, th), P(i, nv, th), P(i, nv), P(i + 1, nv)); }
    for (let j = 0; j < nv; j++) { this.quad('s', P(nu, j, th), P(nu, j + 1, th), P(nu, j + 1), P(nu, j)); this.quad('s', P(0, j + 1, th), P(0, j, th), P(0, j), P(0, j + 1)); }
    if (ribs) {
      const col = ribs.col ?? LINE_L;
      if (ribs.along === 'u') {
        for (let v = v0; v <= v1 + 1e-6; v += ribs.every) { const pts: P3[] = []; for (let i = 0; i <= nu; i++) { const u = u0 + ((u1 - u0) * i) / nu; pts.push([u, v, f(u, v) - th - 0.15]); } this.poly(pts, col); }
      } else {
        for (let u = u0; u <= u1 + 1e-6; u += ribs.every) { const pts: P3[] = []; for (let j = 0; j <= nv; j++) { const v = v0 + ((v1 - v0) * j) / nv; pts.push([u, v, f(u, v) - th - 0.15]); } this.poly(pts, col); }
      }
    }
  }
  /** a small tree: a faceted crown on a fine trunk */
  tree(u: number, v: number, h: number) {
    const r = h * 0.32, c: P3 = [u, v, h * 0.68];
    this.line([u, v, 0], [u, v, h * 0.45], LINE_L);
    const pts: P3[] = [];
    for (let i = 0; i < 6; i++) { const a = (i / 6) * Math.PI * 2; pts.push([u + Math.cos(a) * r, v + Math.sin(a) * r, c[2]]); }
    const top: P3 = [u, v, c[2] + r * 0.9], bot: P3 = [u, v, c[2] - r * 0.8];
    for (let i = 0; i < 6; i++) { const a = pts[i], b = pts[(i + 1) % 6]; this.tri('s', a, b, top, SOFT); this.tri('s', b, a, bot, SOFT); }
  }
  /** the base board with its streets scored in */
  board(hu: number, hv: number, th: number) { this.box(-hu, hu, -hv, hv, -th, 0, 's', BOARD); }
  build(into: THREE.Group, mats: Mats) {
    const add = (pos: number[], attrs: Record<string, [number[], number]>, mat: THREE.Material, kind: 'mesh' | 'lines', order: number) => {
      if (!pos.length) return;
      const g = new THREE.BufferGeometry();
      g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
      for (const [n, [a, sz]] of Object.entries(attrs)) g.setAttribute(n, new THREE.Float32BufferAttribute(a, sz));
      g.computeBoundingSphere();
      const o = kind === 'mesh' ? new THREE.Mesh(g, mat) : new THREE.LineSegments(g, mat);
      o.renderOrder = order;
      into.add(o);
    };
    add(this.s, { normal: [this.sn, 3], color: [this.sc, 3] }, mats.solid, 'mesh', 0);
    add(this.e, { color: [this.ec, 3] }, mats.glow, 'mesh', 1);
    add(this.l, { color: [this.lc, 3] }, mats.lines, 'lines', 2);
    add(this.g, { normal: [this.gn, 3] }, mats.glass, 'mesh', 3);
  }
}

interface Mats { solid: THREE.ShaderMaterial; glass: THREE.ShaderMaterial; glow: THREE.ShaderMaterial; lines: THREE.ShaderMaterial }
function materials(): Mats {
  const VS = /* glsl */`attribute vec3 color; varying vec3 vC; varying vec3 vN; varying vec3 vW;
void main(){ vC = color; vN = normalize(mat3(modelMatrix) * normal); vec4 w = modelMatrix * vec4(position, 1.0); vW = w.xyz; gl_Position = projectionMatrix * viewMatrix * w; }`;
  const VSL = /* glsl */`attribute vec3 color; varying vec3 vC; varying vec3 vW;
void main(){ vC = color; vec4 w = modelMatrix * vec4(position, 1.0); vW = w.xyz; gl_Position = projectionMatrix * viewMatrix * w; }`;
  // the hall's light on white card: a soft key from the skylight above and to one side, the room's fill, a little
  // occlusion where the model meets its board; dimmer in The Dark, where the models are lit mostly from inside
  const solid = new THREE.ShaderMaterial({
    vertexShader: VS,
    fragmentShader: sceneFS(/* glsl */`uniform float uMix, uBase; varying vec3 vC; varying vec3 vN; varying vec3 vW;
void main(){ vec3 n = normalize(vN); if (!gl_FrontFacing) n = -n;
  float key = max(dot(n, normalize(vec3(0.35, 1.0, 0.5))), 0.0), sky = 0.55 + 0.45 * n.y;
  float ao = mix(0.78, 1.0, smoothstep(0.0, 0.03, vW.y - uBase));
  gl_FragColor = vec4(vC * (0.30 + 0.44 * key + 0.26 * sky) * ao * mix(1.0, 0.58, uMix), 1.0); }`),
    uniforms: { uMix: { value: 0 }, uBase: { value: 0.86 }, ...HDRU }, side: THREE.DoubleSide,
  });
  const glass = new THREE.ShaderMaterial({
    vertexShader: VS.replace('attribute vec3 color; ', '').replace('vC = color; ', ''),
    fragmentShader: sceneFS(/* glsl */`uniform float uMix; varying vec3 vN; varying vec3 vW;
void main(){ vec3 n = normalize(vN); vec3 V = normalize(cameraPosition - vW); float F = pow(1.0 - abs(dot(n, V)), 3.0);
  vec3 c = mix(vec3(0.62, 0.68, 0.70), vec3(0.92, 0.94, 0.95), F);
  // after dark the glass carries the light of the rooms behind it
  c = mix(c, vec3(1.0, 0.8, 0.55), uMix * 0.75);
  gl_FragColor = vec4(c, 0.16 + 0.5 * F + 0.3 * uMix); }`).replace('varying vec3 vC; ', ''),
    uniforms: { uMix: { value: 0 }, ...HDRU }, transparent: true, depthWrite: false, side: THREE.DoubleSide,
  });
  // the light inside: warm floors seen through the glass; by day a presence, at night the model glows
  const glow = new THREE.ShaderMaterial({
    vertexShader: VSL,
    fragmentShader: sceneFS(/* glsl */`uniform float uMix; varying vec3 vC; varying vec3 vW;
void main(){ gl_FragColor = vec4(vC * mix(0.55, 1.0, uMix), 1.0); }`, 2.6),
    uniforms: { uMix: { value: 0 }, ...HDRU }, side: THREE.DoubleSide,
  });
  const lines = new THREE.ShaderMaterial({
    vertexShader: VSL,
    fragmentShader: sceneFS(/* glsl */`uniform float uMix; varying vec3 vC; varying vec3 vW;
void main(){ gl_FragColor = vec4(vC * mix(1.0, 0.7, uMix), 1.0); }`),
    uniforms: { uMix: { value: 0 }, ...HDRU },
  });
  return { solid, glass, glow, lines };
}

// ============================================================================================ the recipes
const ring8 = (r: number, w: number, rot = 0): P3[] => Array.from({ length: 8 }, (_, i) => { const a = rot + (i / 8) * Math.PI * 2 + Math.PI / 8; return [Math.cos(a) * r, Math.sin(a) * r, w]; });

/** Mercedes-Benz Stadium (1:350): the faceted skin, the eight translucent petals turning about the oculus, the halo
 *  board within, the bowl in three tiers, the "window to the city" to the east; a street grid and blocks around */
function mbs(K: Kit) {
  K.board(190 * 0.97, 560 * 0.97, 4);
  for (let v = -520; v <= 520; v += 130) K.line([-184, v, 0.2], [184, v, 0.2], LINE_L);
  for (const u of [-175, 175]) K.line([u, -540, 0.2], [u, 540, 0.2], LINE_L);
  // the bowl: field, three tiers of seats (their rows drawn), the concourse
  const vc = 60;                                  // the stadium's centre, north of the board's middle
  const at = (p: P3): P3 => [p[0], p[1] + vc, p[2]];
  K.quad('e', at([-55, -32, 0.6]), at([55, -32, 0.6]), at([55, 32, 0.6]), at([-55, 32, 0.6]), [0.55, 0.62, 0.5]);
  const tiers = [[64, 96, 2, 18], [100, 124, 22, 40], [128, 144, 44, 60]];
  for (const [r0, r1, w0, w1] of tiers) {
    const A = ring8(r0, w0), B = ring8(r1, w1);
    for (let i = 0; i < 8; i++) K.quad('s', at(A[i]), at(A[(i + 1) % 8]), at(B[(i + 1) % 8]), at(B[i]), SOFT);
    for (let k = 1; k < 6; k++) { const t = k / 6; K.poly(ring8(r0 + (r1 - r0) * t, w0 + (w1 - w0) * t).map(at), LINE_L, true); }
  }
  // the skin: eight facets leaning out, each broken into triangles like the real panels; to the east the window to the city
  const G0 = ring8(150, 0), G1 = ring8(158, 62), G2 = ring8(148, 74);
  for (let i = 0; i < 8; i++) {
    const a0 = G0[i], b0 = G0[(i + 1) % 8], a1 = G1[i], b1 = G1[(i + 1) % 8], a2 = G2[i], b2 = G2[(i + 1) % 8];
    const mid0: P3 = [(a0[0] + b0[0]) / 2, (a0[1] + b0[1]) / 2, 0], mid1: P3 = [(a1[0] + b1[0]) / 2, (a1[1] + b1[1]) / 2, 62];
    const east = i === 7 || i === 0 ? i : -1;
    if (east === 0) {
      // the window: a great triangle of glass in the east facet, the concourse lit behind it
      K.tri('g', at(a0), at(b0), at(mid1));
      K.tri('e', at([a0[0] * 0.93, a0[1] * 0.93, 2]), at([b0[0] * 0.93, b0[1] * 0.93, 2]), at([mid1[0] * 0.93, mid1[1] * 0.93, 58]), [GLOW[0] * 0.8, GLOW[1] * 0.8, GLOW[2] * 0.8]);
      for (let k = 1; k < 10; k++) { const t = k / 10; K.line(at([a0[0] + (b0[0] - a0[0]) * t, a0[1] + (b0[1] - a0[1]) * t, 0]), at([mid1[0], mid1[1], 62 * (1 - Math.abs(t - 0.5) * 2) ]), LINE_L); }
      K.tri('s', at(a0), at(mid1), at(a1)); K.tri('s', at(b0), at(b1), at(mid1));
    } else {
      K.tri('s', at(a0), at(b0), at(mid1)); K.tri('s', at(a0), at(mid1), at(a1)); K.tri('s', at(b0), at(b1), at(mid1));
      K.poly([at(a0), at(mid1), at(b0)], LINE); K.line(at(mid0), at(mid1), LINE_L);
    }
    K.quad('s', at(a1), at(b1), at(b2), at(a2));
    K.line(at(a1), at(b1), LINE);
  }
  // the roof: eight petals of translucent ETFE, each a triangle from the rim turned toward the oculus (a camera's iris)
  for (let i = 0; i < 8; i++) {
    const a = G2[i], b = G2[(i + 1) % 8], ang = ((i + 0.5) / 8) * Math.PI * 2 + Math.PI / 8 + 0.5;
    const c: P3 = [Math.cos(ang) * 46, Math.sin(ang) * 46, 82];
    K.tri('g', at(a), at(b), at(c));
    K.poly([at(a), at(b), at(c)], LINE, true);
    for (let k = 1; k < 4; k++) { const t = k / 4; K.line(at([a[0] + (c[0] - a[0]) * t, a[1] + (c[1] - a[1]) * t, a[2] + (c[2] - a[2]) * t]), at([b[0] + (c[0] - b[0]) * t, b[1] + (c[1] - b[1]) * t, b[2] + (c[2] - b[2]) * t]), LINE_L); }
  }
  // the halo board: a ring of light hung within the roof
  const H0 = Array.from({ length: 48 }, (_, i) => { const a = (i / 48) * Math.PI * 2; return [Math.cos(a) * 62, Math.sin(a) * 62] as [number, number]; });
  for (let i = 0; i < 48; i++) { const [x0, y0] = H0[i], [x1, y1] = H0[(i + 1) % 48]; K.quad('e', at([x0, y0, 52]), at([x1, y1, 52]), at([x1, y1, 60]), at([x0, y0, 60]), GLOW_C); }
  // the city around: blocks with their floors scored, trees along the streets
  const blocks: [number, number, number, number, number][] = [[-150, -60, -520, -420, 40], [-40, 60, -520, -430, 90], [80, 160, -510, -400, 24], [-160, -70, -360, -250, 16], [90, 170, -350, -260, 60], [-150, -90, 330, 430, 30], [60, 160, 350, 500, 48], [-60, 30, 420, 520, 20]];
  for (const [u0, u1, v0, v1, h] of blocks) {
    K.box(u0, u1, v0, v1, 0, h, 's', SOFT);
    for (let w = 4; w < h; w += 4) {
      K.poly([[u0, v0, w], [u1, v0, w], [u1, v1, w], [u0, v1, w]], LINE_L, true);
      // the floors lit behind their windows, a band at each, a few dark
      if ((w / 4 + u0) % 3 !== 0) {
        const k = 0.55 + 0.35 * (((w * 7 + v0) % 5) / 5), col: RGB = [GLOW[0] * k, GLOW[1] * k, GLOW[2] * k];
        K.quad('e', [u0 - 0.3, v0 + 3, w + 0.8], [u0 - 0.3, v1 - 3, w + 0.8], [u0 - 0.3, v1 - 3, w + 2.6], [u0 - 0.3, v0 + 3, w + 2.6], col);
        K.quad('e', [u1 + 0.3, v1 - 3, w + 0.8], [u1 + 0.3, v0 + 3, w + 0.8], [u1 + 0.3, v0 + 3, w + 2.6], [u1 + 0.3, v1 - 3, w + 2.6], col);
      }
    }
  }
  for (let k = 0; k < 18; k++) { K.tree(-178 + (k % 2) * 356, -480 + Math.floor(k / 2) * 110, 12); }
  for (let k = 0; k < 14; k++) { const a = (k / 14) * Math.PI * 2; K.tree(Math.cos(a) * 172, vc + Math.sin(a) * 172, 10); }
}

/** Longgang International Arts Center (1:300): the ribbon roof looping over the glass halls, its oval eye to the
 *  plaza, the ribs under the ribbon, the road and the plaza */
function longgang(K: Kit) {
  K.board(175, 480, 4);
  K.line([-150, -478, 0.2], [-150, 478, 0.2], LINE_L); K.line([-130, -478, 0.2], [-130, 478, 0.2], LINE_L);
  for (let v = -470; v <= 470; v += 24) K.line([-120, v, 0.2], [170, v, 0.2], [0.78, 0.78, 0.76]);
  K.glassBox(-70, 70, -160, 30, 0, 24, 6, 6, 1.0);
  K.glassBox(-50, 60, 30, 160, 0, 18, 6, 6, 0.9);
  // the ribbon: a band following a rounded loop about the halls, rising and dipping, its top a roof, its face a fascia
  const loop = (s: number): [number, number] => {           // s 0..1 round a rounded rectangle 180 x 380
    const a = s * Math.PI * 2; const cx = Math.cos(a), cy = Math.sin(a);
    const sx = Math.sign(cx) * Math.pow(Math.abs(cx), 0.55), sy = Math.sign(cy) * Math.pow(Math.abs(cy), 0.55);
    return [sx * 96, sy * 196];
  };
  const hAt = (s: number) => 30 + 7 * Math.sin(s * Math.PI * 4 + 0.6) + 4 * Math.sin(s * Math.PI * 2);
  const N = 160, wid = 22, th = 5;
  for (let i = 0; i < N; i++) {
    const s0 = i / N, s1 = (i + 1) / N;
    const [x0, y0] = loop(s0), [x1, y1] = loop(s1);
    const h0 = hAt(s0), h1 = hAt(s1);
    const r0 = Math.hypot(x0, y0), r1 = Math.hypot(x1, y1);
    const in0: [number, number] = [x0 * (1 - wid / r0), y0 * (1 - wid / r0)], in1: [number, number] = [x1 * (1 - wid / r1), y1 * (1 - wid / r1)];
    K.quad('s', [x0, y0, h0], [x1, y1, h1], [in1[0], in1[1], h1], [in0[0], in0[1], h0]);
    K.quad('s', [in0[0], in0[1], h0 - th], [in1[0], in1[1], h1 - th], [x1, y1, h1 - th], [x0, y0, h0 - th], SOFT);
    K.quad('s', [x0, y0, h0 - th], [x1, y1, h1 - th], [x1, y1, h1], [x0, y0, h0]);
    K.quad('s', [in1[0], in1[1], h1 - th], [in0[0], in0[1], h0 - th], [in0[0], in0[1], h0], [in1[0], in1[1], h1], SOFT);
    if (i % 2 === 0) K.line([x0, y0, h0 - th - 0.2], [in0[0], in0[1], h0 - th - 0.2], LINE_L);      // the ribs beneath
    if (i % 8 === 0) { K.line([in0[0] * 1.03, in0[1] * 1.03, 0], [in0[0] * 1.03, in0[1] * 1.03, h0 - th], LINE); }   // slender columns
  }
  // the eye: an oval opening in the ribbon's front, a ring of the band turned on edge, glass within, light behind
  const ev = -205, ecx = 20;
  const E = (a: number, r: number): P3 => [ecx + Math.cos(a) * r * 1.5, ev, 20 + Math.sin(a) * r];
  for (let i = 0; i < 48; i++) {
    const a0 = (i / 48) * Math.PI * 2, a1 = ((i + 1) / 48) * Math.PI * 2;
    K.quad('s', E(a0, 14), E(a1, 14), E(a1, 18), E(a0, 18));
    const o0 = E(a0, 14), o1 = E(a1, 14), d = 10;
    K.quad('s', [o0[0], ev, o0[2]], [o1[0], ev, o1[2]], [o1[0], ev + d, o1[2]], [o0[0], ev + d, o0[2]], SOFT);
    K.tri('g', [ecx, ev + 4, 20], E(a0, 14), E(a1, 14));
  }
  K.quad('e', [ecx - 18, ev + 12, 8], [ecx + 18, ev + 12, 8], [ecx + 18, ev + 12, 32], [ecx - 18, ev + 12, 32], [GLOW[0] * 0.9, GLOW[1] * 0.9, GLOW[2] * 0.9]);
  // the plaza: trees in rows, a few benches
  for (let k = 0; k < 24; k++) K.tree(-100 + (k % 6) * 50, -430 + Math.floor(k / 6) * 45, 9);
  for (let k = 0; k < 10; k++) K.tree(140, -300 + k * 60, 11);
}

/** Zhumadian (1:450): the long glass hall beneath one undulating ribbed roof that sweeps down to the ground at its end */
function zmd(K: Kit) {
  K.board(255, 700, 6);
  for (let v = -690; v <= 690; v += 35) K.line([-250, v, 0.3], [-150, v, 0.3], [0.78, 0.78, 0.76]);
  for (let u = -250; u <= -150; u += 20) K.line([u, -690, 0.3], [u, 690, 0.3], [0.78, 0.78, 0.76]);
  K.glassBox(-110, 110, -400, 380, 0, 34, 9, 11, 1.0);
  // the exhibition floor and its mezzanine seen through the glass; the halls' roof trusses within
  for (let v = -380; v <= 360; v += 40) K.line([-105, v, 30], [105, v, 30], LINE_L);
  const roof = (u: number, v: number) => {
    const t = (v + 460) / 920;
    const h = 42 + 10 * Math.sin(t * Math.PI * 1.6 + 0.3) - 34 * Math.pow(Math.max(0, 0.12 - t) / 0.12, 1.6);
    return Math.max(2, h + 7 * (1 - (u / 150) * (u / 150)));
  };
  K.surface(-150, 150, -460, 440, 16, 90, roof, 3, { along: 'u', every: 6 });
  // the columns under the roof's overhang
  for (let v = -380; v <= 380; v += 60) for (const u of [-140, 140]) K.line([u, v, 0], [u, v, roof(u, v) - 3], LINE);
  for (let k = 0; k < 30; k++) K.tree(-240 + (k % 3) * 35, -600 + Math.floor(k / 3) * 130, 10);
  for (let k = 0; k < 12; k++) K.tree(200, -560 + k * 100, 12);
}

/** Guangzhou (1:450): the great glass hall under a long wave of roof, rippling out at its end over the plaza */
function gz(K: Kit) {
  K.board(255, 700, 6);
  for (let v = -690; v <= 690; v += 40) K.line([150, v, 0.3], [250, v, 0.3], [0.78, 0.78, 0.76]);
  K.glassBox(-105, 105, -420, 260, 0, 30, 8, 10, 1.0);
  for (let v = -400; v <= 240; v += 32) K.line([-100, v, 26], [100, v, 26], LINE_L);
  const roof = (u: number, v: number) => {
    const main = 38 + 9 * Math.sin((v + 420) / 140);
    const rip = v > 250 ? 7 * Math.sin((v - 250) / 14) * Math.exp(-(v - 250) / 110) - (v - 250) * 0.1 : 0;
    return Math.max(3, main + rip + 6 * (1 - (u / 140) * (u / 140)));
  };
  K.surface(-140, 140, -450, 520, 14, 110, roof, 3, { along: 'v', every: 7 });
  for (let v = -420; v <= 480; v += 75) for (const u of [-130, 130]) K.line([u, v, 0], [u, v, roof(u, v) - 3], LINE);
  for (let k = 0; k < 24; k++) K.tree(-220 + (k % 4) * 30, -620 + Math.floor(k / 4) * 90, 10);
  for (let k = 0; k < 16; k++) K.tree(-60 + (k % 4) * 40, 560 + Math.floor(k / 4) * 35, 9);
}

/** Javits (1:200): the existing building as context; the expansion in detail: the hall with its fins, the upper level
 *  and its band of glass, the tall glass corner on 11th Avenue with its floors lit, the rooftop farm and the pavilion */
function javits(K: Kit) {
  K.board(150, 250, 0.6);
  for (const v of [-205, -125, 45]) { K.line([-150, v - 4, 0.15], [150, v - 4, 0.15], LINE_L); K.line([-150, v + 4, 0.15], [150, v + 4, 0.15], LINE_L); }
  K.line([108, -250, 0.15], [108, 250, 0.15], LINE_L); K.line([126, -250, 0.15], [126, 250, 0.15], LINE_L);
  // the existing building: long and low, its grid of roof lights, the crystal entrance on the avenue
  K.box(-100, 100, -240, 40, 0, 22, 's', SOFT);
  for (let k = 0; k < 9; k++) K.box(-90, 70, -230 + k * 30, -222 + k * 30, 22, 23.5, 's', WHITE);
  K.glassBox(76, 104, -150, -96, 0, 34, 4, 4.5, 0.9);
  K.glassBox(84, 104, -96, -66, 0, 26, 4, 4.5, 0.8);
  for (let u = 76; u <= 104; u += 4) K.line([u, -150, 34.2], [u, -96, 34.2], LINE);        // the space frame's roof
  for (let v = -150; v <= -96; v += 4) K.line([76, v, 34.2], [104, v, 34.2], LINE);
  // the expansion: the hall, its fins every 3.4 m of height on its avenue and street faces
  K.box(-100, 96, 40, 228, 0, 30);
  for (let k = 0; k < 8; k++) {
    const zf = 3.0 + 3.4 * k;
    K.box(96, 97.5, 44, 190, zf, zf + 0.5);
    K.box(-96, 64, 228, 229.5, zf, zf + 0.5);
  }
  // the upper level: ballroom and meeting rooms, a band of glass lit from within
  K.box(-4, 88, 104, 222, 30, 42);
  K.glassBox(88, 95, 108, 218, 31, 41, 3, 5, 1.0);
  // the glass corner at 11th Avenue: floors lit behind a fine grid
  K.glassBox(64, 100, 188, 230, 0, 46, 3.6, 4.6, 1.0);
  // the roof: terrace, farm plots, the glass pavilion with its folded roof
  K.box(-96, -8, 108, 222, 30, 30.8);
  for (let i = 0; i < 6; i++) for (let j = 0; j < 3; j++) K.box(-90 + j * 26, -70 + j * 26, 150 + i * 11, 158 + i * 11, 30.8, 31.6, 's', [0.78, 0.82, 0.74]);
  K.glassBox(-84, -36, 116, 140, 30.8, 38, 3, 7.2, 0.9);
  for (let k = 0; k < 8; k++) {
    const u0 = -84 + k * 6, u1 = u0 + 6, up = k % 2 === 0;
    K.quad('s', [u0, 116, up ? 38 : 40], [u1, 116, up ? 40 : 38], [u1, 140, up ? 40 : 38], [u0, 140, up ? 38 : 40]);
    K.line([u1, 116, up ? 40 : 38], [u1, 140, up ? 40 : 38], LINE);
  }
  // trees along the avenue and the streets
  for (let k = 0; k < 16; k++) K.tree(117, -230 + k * 30, 7);
  for (let k = 0; k < 10; k++) K.tree(-140 + k * 30, 46, 6);
}

const RECIPES: Record<string, (K: Kit) => void> = { mbs, longgang, zmd, gz, javits };

export class Models {
  group = new THREE.Group();
  defs = MODEL_DEFS;
  private mats = materials();
  private proxies: THREE.Mesh[] = [];
  constructor(b2t: (p: P3) => THREE.Vector3) {
    for (const d of this.defs) {
      const o = b2t(d.c);
      const K = new Kit(o, 1 / d.scale);
      RECIPES[d.project](K);
      const g = new THREE.Group(); g.name = d.id;
      K.build(g, this.mats);
      this.group.add(g);
      const proxy = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshBasicMaterial({ visible: false }));
      const c = b2t([d.c[0], d.c[1], d.c[2] + d.half[2]]);
      proxy.position.copy(c); proxy.scale.set(d.half[0] * 2, d.half[2] * 2 + 0.1, d.half[1] * 2); proxy.updateMatrixWorld(true);
      proxy.userData.id = d.id;
      this.proxies.push(proxy);
    }
  }
  get(id: string) { return this.defs.find((d) => d.id === id); }
  /** the model under a ray, with its distance */
  pick(ray: THREE.Raycaster): { id: string; distance: number } | undefined {
    const h = ray.intersectObjects(this.proxies, false)[0];
    return h ? { id: h.object.userData.id as string, distance: h.distance } : undefined;
  }
  corners(id: string, b2t: (p: P3) => THREE.Vector3) {
    const d = this.get(id)!; const out: THREE.Vector3[] = [];
    for (const sx of [-1, 1]) for (const sy of [-1, 1]) for (const sz of [0, 1]) out.push(b2t([d.c[0] + sx * d.half[0], d.c[1] + sy * d.half[1], d.c[2] + sz * d.half[2] * 2]));
    return out;
  }
  setMix(m: number) { for (const mat of Object.values(this.mats)) mat.uniforms.uMix.value = m; }
  set visible(v: boolean) { this.group.visible = v; }
}
