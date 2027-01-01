/**
 * THE ARCHITECTURE OF AIR (2 January 2027; replaces Synaptic Convergence of 31 December 2026), the installation in the
 * dark chamber at the end of the Art wing. A dialogue between antiquity, geometry and the digital mind.
 *
 * One composition in fine light (additive, linear radiance in the HDR image, so dense places bloom a little),
 * generated here from fixed seeds (the same piece for every visitor):
 *
 *   1. A monumental Corinthian column in luminous blue wireframe, 8.6 m tall (about ten diameters): a fluted shaft
 *      of 24 flutes with entasis, an astragal, a bell with two tiers of eight acanthus leaves (lobed, veined, their
 *      tips curling out), sixteen volutes (eight corner helices, eight inner), a concave-sided abacus with fleurons.
 *      From its middle downward it deliberately returns to the information that defined it: the flutes break into
 *      measured segments that step outward and down, the plan's construction appears (circles of the shaft divided
 *      into 24, the radii of the flutes), points mark the vertices, and the base never arrives at the floor.
 *      Tens of thousands of particles keep making it: above the dissolution they arrive out of the air and settle on
 *      its surface, below it they leave.
 *   2. The geometry of an oculus: an incomplete coffered dome (28 ribs, five rings of coffers, as the Pantheon's) in
 *      violet with restrained orange, cradling the capital. Its oculus is turned toward the balcony, so that from
 *      there (and only there) the opening is a true circle framing the capital.
 *   3. (2 January 2027, second pass) A woman's face, 3.4 m tall, in particles, beside the column and turned to the
 *      balcony: the face of the owner's painting Ink Rain, Facing. One half holds; the other disintegrates into the
 *      column and the strands round it.
 *
 * Around them: several hundred glowing strands winding about the column (aqua, cyan, a little copper, as the earlier
 * installation); white connective lines between the parts; the drawing come loose from its sheet (datum lines at
 * chosen levels with their elevation markers, broken level rings about the column, two section cuts across the floor
 * with their bubbles and arrows, a dimension up the column's height, the floor's grid with its bubbles) and perspective
 * lines rising from the floor's edge toward a point above the capital, fading out before the ceiling. Embedded
 * mathematics: small thin numerals set into the geometry, legible only from close by; a few slowly recompute. The
 * Roman vault and the white anamorphic arch were removed at the owner's request (2 January 2027).
 *
 * Draw calls: column, dome, connective lines, strands, drawing, points, column particles, face particles, numerals.
 * Coordinates: three.js metres; the caller gives the centre (the chamber floor is 5 m below it, the ceiling 6 m above).
 */
import * as THREE from 'three';
import { sceneFS, HDRU } from './post';

// the installation's title and curatorial text, as the owner wrote them (narrative of 2 January 2027)
export const SYNAPTIC = {
  title: 'The Architecture of Air',
  subtitle: 'Conceptual Art Installation',
  text: 'Civilizations leave behind fragments of their understanding of the world, yet the principles through which those fragments were conceived remain largely invisible. Here, classical architectural order begins to dissolve into the geometry, numbers, and relationships that precede its physical existence, questioning whether form is an object of matter or a temporary condition of thought. As the observer moves, recognizable structures surrender their certainty and reassemble into unfamiliar compositions, suggesting that perception itself participates in the construction of reality. What appears to be the disintegration of architecture may instead be its return to the abstract intelligence from which it emerged.',
};

function rng(seed: number) { let s = seed >>> 0; return () => { s = (s * 1664525 + 1013904223) >>> 0; return s / 4294967296; }; }
const V3 = (x: number, y: number, z: number) => new THREE.Vector3(x, y, z);
const smooth = (a: number, b: number, x: number) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };

// the palette (display values; decoded as light by sceneFS)
const C = {
  cobalt: [0.16, 0.34, 0.95], blue: [0.10, 0.22, 0.78], ice: [0.62, 0.78, 1.0],
  white: [0.92, 0.93, 0.95], champagne: [0.96, 0.86, 0.66],
  ivory: [0.95, 0.90, 0.80], amber: [0.92, 0.58, 0.24], burnt: [0.80, 0.33, 0.10],
  violet: [0.58, 0.42, 0.95], purple: [0.40, 0.18, 0.72],
  // (2 January 2027) the glow of the earlier installation, for the strands that wrap the column
  teal: [0.05, 0.30, 0.31], aqua: [0.30, 0.82, 0.73], cyan: [0.52, 0.93, 0.98], copper: [0.72, 0.43, 0.24],
};
type RGB = number[];

/** a growing set of line segments with per-vertex colour, brightness and a drift (for the dissolving pieces) */
class Lines {
  p: number[] = []; c: number[] = []; d: number[] = []; s: number[] = [];
  seg(a: THREE.Vector3, b: THREE.Vector3, col: RGB, ka = 1, kb = ka, drift?: THREE.Vector3, seed = 0) {
    this.p.push(a.x, a.y, a.z, b.x, b.y, b.z);
    this.c.push(col[0] * ka, col[1] * ka, col[2] * ka, col[0] * kb, col[1] * kb, col[2] * kb);
    const dv = drift ?? V3(0, 0, 0);
    this.d.push(dv.x, dv.y, dv.z, dv.x, dv.y, dv.z);
    this.s.push(seed, seed);
  }
  poly(pts: THREE.Vector3[], col: RGB, k = 1, closed = false) {
    for (let i = 0; i + 1 < pts.length; i++) this.seg(pts[i], pts[i + 1], col, k);
    if (closed && pts.length > 2) this.seg(pts[pts.length - 1], pts[0], col, k);
  }
  geometry() {
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(this.p, 3));
    g.setAttribute('color', new THREE.Float32BufferAttribute(this.c, 3));
    g.setAttribute('drift', new THREE.Float32BufferAttribute(this.d, 3));
    g.setAttribute('seed', new THREE.Float32BufferAttribute(this.s, 1));
    return g;
  }
}

const LINE_VS = /* glsl */`
uniform float uTime; attribute vec3 color; attribute vec3 drift; attribute float seed; varying vec3 vC; varying float vD; varying float vS;
void main(){
  // the dissolving pieces breathe along their own direction of departure, a few centimetres over a minute
  vec3 p = position + drift * (0.5 + 0.5 * sin(uTime * 0.11 + seed * 6.2831));
  vec4 mv = modelViewMatrix * vec4(p, 1.0);
  vC = color; vD = -mv.z; vS = seed;
  gl_Position = projectionMatrix * mv;
}`;
const LINE_FS = /* glsl */`
uniform float uGain, uTime, uSignal; varying vec3 vC; varying float vD; varying float vS;
void main(){
  // hairlines far off would crowd into a glare: the light of a line thins with distance beyond a few metres
  float k = clamp(7.5 / max(vD, 0.5), 0.35, 1.25);
  // a faint signal travelling the connective lines
  float sig = uSignal > 0.0 ? 1.0 + uSignal * smoothstep(0.92, 1.0, sin(uTime * 0.35 + vS * 40.0)) : 1.0;
  gl_FragColor = vec4(vC * k * sig * uGain, 1.0);
}`;

export class Synaptic {
  group = new THREE.Group();
  proxy: THREE.Mesh;
  private mats: THREE.ShaderMaterial[] = [];
  private pointMat?: THREE.ShaderMaterial;
  private dustMats: THREE.ShaderMaterial[] = [];
  private gain = 1;
  private gainT = 1;

  constructor(centre: THREE.Vector3, small = false, faceUrl?: string) {
    this.group.position.copy(centre);
    const R = rng(20270102);
    const column = new Lines(), dome = new Lines(), conn = new Lines(), fil = new Lines(), bp = new Lines();
    const points: { p: THREE.Vector3; c: RGB; k: number; s: number }[] = [];
    const labels: { t: string; p: THREE.Vector3; r: THREE.Vector3; u: THREE.Vector3; h: number; c: RGB; live: number }[] = [];
    const anchors = { volute: [] as THREE.Vector3[], frag: [] as THREE.Vector3[], spring: [] as THREE.Vector3[], rib: [] as THREE.Vector3[] };
    const f3 = (v: number) => v.toFixed(3);

    // ============================================================================================ 1. the column
    const FLOOR = -5.0, D = 0.86, R0 = D / 2;
    const yBase = -4.95, yShaft0 = -4.5, yShaft1 = 2.55, yCap = 2.55, yAbacus = 3.55, yTop = 3.68;
    // dissolution: 0 above y = 1.1 (just under half the shaft's height), rising to 1 at the base
    const dis = (y: number) => smooth(1.1, -4.6, y);
    const radiusAt = (y: number) => {                          // entasis: full to a third of the shaft, then tapering to 5/6
      const t = (y - yShaft0) / (yShaft1 - yShaft0);
      return R0 * (t < 0.33 ? 1 : 1 - (1 / 6) * Math.pow((t - 0.33) / 0.67, 1.25));
    };
    const NF = 24;
    // a piece of the column: kept whole above, beyond the middle increasingly measured out, stepped and scattered
    const piece = (a: THREE.Vector3, b: THREE.Vector3, col: RGB, k: number) => {
      const ym = (a.y + b.y) / 2, dd = dis(ym);
      if (dd <= 0.001) { column.seg(a, b, col, k); return; }
      const keep = 1 - 0.9 * Math.pow(dd, 0.85);
      if (R() > keep) return;
      // the direction of departure: outward from the axis, turning slightly about it, settling downward
      const m = a.clone().add(b).multiplyScalar(0.5);
      const rad = V3(m.x, 0, m.z).normalize();
      const tan = V3(-rad.z, 0, rad.x);
      const mag = dd * dd * (0.35 + 1.4 * R());
      const off = rad.multiplyScalar(mag).add(tan.multiplyScalar(mag * 0.45 * (R() - 0.3))).add(V3(0, -mag * 0.35, 0));
      const len = a.distanceTo(b);
      const shrink = 1 - 0.55 * dd * R();
      // the piece turns as it leaves: from its place in the flute toward the horizontal of the plan's construction
      const turn = V3(R() - 0.5, (R() - 0.5) * 0.35, R() - 0.5).normalize();
      const mid = m.clone().add(off), dir = b.clone().sub(a).normalize().lerp(turn, Math.min(1, dd * 0.9)).normalize().multiplyScalar(len * shrink * 0.5);
      const fade = 1 - 0.45 * dd;
      column.seg(mid.clone().sub(dir), mid.clone().add(dir), col, k * fade, k * fade, off.clone().multiplyScalar(0.06), R());
      if (R() < 0.18 * dd) points.push({ p: mid.clone().add(dir), c: C.ice, k: 0.8, s: R() });
      if (R() < 0.05 * dd) anchors.frag.push(mid.clone());
    };
    // flutes: the fillets (arrises) and the flute bottoms, as fine vertical lines in segments of 12 cm
    for (let i = 0; i < NF; i++) {
      for (const [da, depth, k] of [[-0.5, 0, 0.7], [0.0, 0.085, 0.3]] as const) {
        const ang = ((i + 0.5 + da) / NF) * Math.PI * 2;
        let prev: THREE.Vector3 | null = null;
        for (let y = yShaft0; y <= yShaft1 + 1e-6; y += 0.12) {
          const r = radiusAt(y) * (1 - depth);
          const p = V3(Math.cos(ang) * r, y, Math.sin(ang) * r);
          if (prev) piece(prev, p, depth ? C.blue : C.cobalt, k);
          prev = p;
        }
      }
    }
    // horizontal sections through the fluted shaft: every 0.5 m (closer near the capital), scalloped by the flutes
    const section = (y: number, k: number) => {
      const r = radiusAt(y), pts: THREE.Vector3[] = [];
      for (let i = 0; i < NF; i++) for (let j = 0; j <= 6; j++) {
        const t = j / 6, ang = ((i + t) / NF) * Math.PI * 2;
        const rr = r * (1 - 0.085 * Math.sin(t * Math.PI) * (t > 0.08 && t < 0.92 ? 1 : 0));
        pts.push(V3(Math.cos(ang) * rr, y, Math.sin(ang) * rr));
      }
      for (let i = 0; i + 1 < pts.length; i++) piece(pts[i], pts[i + 1], C.cobalt, k);
      piece(pts[pts.length - 1], pts[0], C.cobalt, k);
    };
    for (let y = yShaft0 + 0.25; y < yShaft1 - 0.5; y += 0.5) section(y, 0.18);
    for (const y of [yShaft1 - 0.3, yShaft1 - 0.12, yShaft1]) section(y, 0.45);
    // the plan's construction where the column dissolves: circles of the shaft, divided into 24, stepping outward
    for (const [y, grow] of [[-1.3, 1.25], [-2.4, 1.7], [-3.4, 2.3], [-4.3, 3.0]] as const) {
      const r = radiusAt(Math.max(y, yShaft0)) * grow;
      const ring: THREE.Vector3[] = [];
      for (let i = 0; i <= 96; i++) { const a = (i / 96) * Math.PI * 2; ring.push(V3(Math.cos(a) * r, y, Math.sin(a) * r)); }
      for (let i = 0; i + 1 < ring.length; i++) if (R() < 0.82) column.seg(ring[i], ring[i + 1], C.ice, 0.32);
      for (let i = 0; i < NF; i++) {
        if (R() < 0.35) continue;
        const a = (i / NF) * Math.PI * 2;
        column.seg(V3(Math.cos(a) * r * 0.18, y, Math.sin(a) * r * 0.18), V3(Math.cos(a) * r * 1.06, y, Math.sin(a) * r * 1.06), C.blue, 0.22);
        points.push({ p: V3(Math.cos(a) * r, y, Math.sin(a) * r), c: C.ice, k: 0.7, s: R() });
      }
      labels.push({ t: `15.00° × ${NF}`, p: V3(r * 1.1, y + 0.03, 0), r: V3(0, 0, -1), u: V3(0, 1, 0), h: 0.045, c: C.ice, live: 0 });
      labels.push({ t: `r ${f3(r)}`, p: V3(-r * 0.7, y + 0.03, r * 0.72), r: V3(0.7, 0, 0.7).normalize(), u: V3(0, 1, 0), h: 0.04, c: C.ice, live: 1 });
    }
    // the Attic base, already mostly information: torus, scotia, torus, plinth, as meridians (dissolved)
    const baseProfile: [number, number][] = [[0.72, 0], [0.72, 0.12], [0.64, 0.14], [0.66, 0.2], [0.6, 0.27], [0.55, 0.3], [0.57, 0.36], [0.53, 0.42], [0.5, 0.45]];
    for (let m = 0; m < 32; m++) {
      const a = (m / 32) * Math.PI * 2, pts = baseProfile.map(([r, h]) => V3(Math.cos(a) * r * D * 0.85, yBase + h, Math.sin(a) * r * D * 0.85));
      for (let i = 0; i + 1 < pts.length; i++) piece(pts[i], pts[i + 1], C.cobalt, 0.5);
    }
    // the capital: astragal, bell (kalathos), two tiers of acanthus, volutes, abacus with fleurons
    const rTop = radiusAt(yShaft1);
    const bellR = (y: number) => rTop * (1 + 0.28 * Math.pow(Math.max(0, (y - yCap) / (yAbacus - yCap)), 1.6));
    for (let m = 0; m < 48; m++) {
      const a = (m / 48) * Math.PI * 2, pts: THREE.Vector3[] = [];
      for (let y = yCap; y <= yAbacus + 1e-6; y += 0.1) pts.push(V3(Math.cos(a) * bellR(y), y, Math.sin(a) * bellR(y)));
      column.poly(pts, C.blue, 0.28);
    }
    for (const y of [yCap + 0.02, yCap + 0.06]) {           // astragal
      const pts: THREE.Vector3[] = [];
      for (let i = 0; i < 72; i++) { const a = (i / 72) * Math.PI * 2; pts.push(V3(Math.cos(a) * rTop * 1.07, y, Math.sin(a) * rTop * 1.07)); }
      column.poly(pts, C.cobalt, 0.9, true);
    }
    // one acanthus leaf: a spine rising from the bell and curling out at its tip; lobed edges of five lobes a side; veins
    const leaf = (ang: number, y0: number, hgt: number, wid: number, k: number) => {
      const out = V3(Math.cos(ang), 0, Math.sin(ang)), side = V3(-out.z, 0, out.x);
      const spine = (t: number) => {
        const y = y0 + hgt * t;
        const bulge = 0.05 * Math.sin(Math.PI * Math.min(1, t * 1.1)) + (t > 0.72 ? 0.32 * Math.pow((t - 0.72) / 0.28, 2) * hgt : 0);
        const droop = t > 0.82 ? -0.22 * hgt * Math.pow((t - 0.82) / 0.18, 2) : 0;
        return out.clone().multiplyScalar(bellR(Math.min(y, yAbacus)) + bulge).add(V3(0, y + droop, 0));
      };
      const N = 26, sp: THREE.Vector3[] = [];
      for (let i = 0; i <= N; i++) sp.push(spine(i / N));
      column.poly(sp, C.ice, k * 1.1);
      for (const sgn of [-1, 1]) {
        const edge: THREE.Vector3[] = [];
        for (let i = 0; i <= N * 2; i++) {
          const t = i / (N * 2);
          const w = wid * Math.sin(Math.PI * Math.min(1, t * 1.05)) * (0.75 + 0.25 * Math.abs(Math.sin(t * Math.PI * 5.0)));   // five lobes
          edge.push(spine(t).add(side.clone().multiplyScalar(sgn * w)).add(out.clone().multiplyScalar(-0.03 * w)));
        }
        column.poly(edge, C.cobalt, k);
        for (let l = 1; l <= 5; l++) {                         // veins, from the spine to each lobe's point
          const t = (l - 0.5) / 5.2;
          column.seg(spine(t * 0.8), edge[Math.round(t * N * 2)], C.blue, k * 0.6);
        }
      }
    };
    for (let i = 0; i < 8; i++) leaf((i / 8) * Math.PI * 2 + Math.PI / 8, yCap + 0.08, 0.36, 0.13, 0.75);           // lower tier
    for (let i = 0; i < 8; i++) leaf((i / 8) * Math.PI * 2, yCap + 0.3, 0.52, 0.12, 0.7);                              // upper tier
    // volutes: from stalks (cauliculi) between the upper leaves, spirals rolling out under the abacus's corners
    const spiral = (c: THREE.Vector3, u: THREE.Vector3, v: THREE.Vector3, r0: number, turns: number, k: number, col: RGB) => {
      const pts: THREE.Vector3[] = [];
      for (let i = 0; i <= 64; i++) {
        const t = i / 64, a = t * turns * Math.PI * 2, r = r0 * Math.pow(0.32, t);
        pts.push(c.clone().add(u.clone().multiplyScalar(Math.cos(a) * r)).add(v.clone().multiplyScalar(-Math.sin(a) * r)));
      }
      column.poly(pts, col, k);
      return pts[0];
    };
    for (let i = 0; i < 4; i++) {
      const corner = (i / 4) * Math.PI * 2 + Math.PI / 4, cd = V3(Math.cos(corner), 0, Math.sin(corner));
      for (const sgn of [-1, 1]) {
        // corner helices: in the vertical plane through the corner, a pair meeting under it
        const side = V3(-cd.z, 0, cd.x).multiplyScalar(sgn * 0.09);
        const cc = cd.clone().multiplyScalar(bellR(yAbacus) * 1.18).add(side).add(V3(0, yAbacus - 0.14, 0));
        const st = spiral(cc, cd, V3(0, 1, 0), 0.13, 2.1, 0.95, C.ice);
        spiral(cc.clone().add(cd.clone().multiplyScalar(-0.012)), cd, V3(0, 1, 0), 0.115, 2.0, 0.5, C.cobalt);
        // its stalk down to the bell between the leaves
        const base = V3(Math.cos(corner + sgn * 0.35), 0, Math.sin(corner + sgn * 0.35)).multiplyScalar(bellR(yCap + 0.55)).add(V3(0, yCap + 0.55, 0));
        column.seg(base, st, C.cobalt, 0.6);
        anchors.volute.push(cc.clone());
        // inner helices: smaller, on the face between the corners
        const face = corner + sgn * (Math.PI / 4) * 0.55, fd = V3(Math.cos(face), 0, Math.sin(face));
        spiral(fd.clone().multiplyScalar(bellR(yAbacus) * 1.04).add(V3(0, yAbacus - 0.16, 0)), V3(-fd.z, 0, fd.x).multiplyScalar(sgn), V3(0, 1, 0), 0.07, 1.6, 0.6, C.cobalt);
      }
    }
    // the abacus: concave sides between chamfered corners, top and bottom edge, with a fleuron at the middle of each side
    const ab = (y: number) => {
      const pts: THREE.Vector3[] = [], half = bellR(yAbacus) * 1.42;
      for (let s = 0; s < 4; s++) for (let j = 0; j <= 16; j++) {
        const t = j / 16, an = (s / 4) * Math.PI * 2 + Math.PI / 4;
        const p0 = V3(Math.cos(an), 0, Math.sin(an)).multiplyScalar(half), p1 = V3(Math.cos(an + Math.PI / 2), 0, Math.sin(an + Math.PI / 2)).multiplyScalar(half);
        const p = p0.clone().lerp(p1, t);
        p.multiplyScalar(1 - 0.16 * Math.sin(Math.PI * t));
        pts.push(p.add(V3(0, y, 0)));
      }
      return pts;
    };
    const ab0 = ab(yAbacus), ab1 = ab(yTop);
    column.poly(ab0, C.ice, 0.9, true); column.poly(ab1, C.ice, 0.9, true);
    for (let i = 0; i < ab0.length; i += 17) column.seg(ab0[i], ab1[i], C.ice, 0.8);
    for (let s = 0; s < 4; s++) {
      const a = (s / 4) * Math.PI * 2 + Math.PI / 2, c = V3(Math.cos(a), 0, Math.sin(a)).multiplyScalar(bellR(yAbacus) * 1.2).add(V3(0, (yAbacus + yTop) / 2, 0));
      const u = V3(-Math.sin(a), 0, Math.cos(a)), v = V3(0, 1, 0);
      const fl: THREE.Vector3[] = [];
      for (let i = 0; i <= 48; i++) { const t = (i / 48) * Math.PI * 2, r = 0.05 * (0.6 + 0.4 * Math.abs(Math.cos(t * 3))); fl.push(c.clone().add(u.clone().multiplyScalar(Math.cos(t) * r)).add(v.clone().multiplyScalar(Math.sin(t) * r))); }
      column.poly(fl, C.ice, 0.8);
    }
    // the column's own numbers, along it
    const lv = (y: number) => (y + 5).toFixed(3);
    labels.push({ t: `D ${D.toFixed(3)}`, p: V3(R0 * 1.25, 0.6, 0.05), r: V3(0, 0, -1), u: V3(0, 1, 0), h: 0.04, c: C.ice, live: 0 });
    labels.push({ t: `H/D ${(8.63 / D).toFixed(2)}`, p: V3(-R0 * 1.3, 1.6, -0.2), r: V3(0, 0, 1), u: V3(0, 1, 0), h: 0.04, c: C.ice, live: 0 });
    labels.push({ t: `+${lv(yAbacus)}`, p: V3(bellR(yAbacus) * 1.5, yAbacus + 0.02, 0), r: V3(0, 0, -1), u: V3(0, 1, 0), h: 0.035, c: C.ice, live: 0 });
    labels.push({ t: `+${lv(yCap)}`, p: V3(rTop * 1.6, yCap + 0.02, 0.1), r: V3(0, 0, -1), u: V3(0, 1, 0), h: 0.035, c: C.ice, live: 0 });
    labels.push({ t: `1/6 ENTASIS`, p: V3(0.05, 1.0, R0 * 1.25), r: V3(1, 0, 0), u: V3(0, 1, 0), h: 0.032, c: C.ice, live: 0 });
    for (let i = 0; i < (small ? 10 : 22); i++) {             // coordinates of the scattered vertices, low in the column
      const y = -0.5 - R() * 4.2, a = R() * Math.PI * 2, r = radiusAt(Math.max(y, yShaft0)) * (1.1 + dis(y) * 1.6 * R());
      const p = V3(Math.cos(a) * r, y, Math.sin(a) * r), rr = V3(-Math.sin(a), 0, Math.cos(a));
      labels.push({ t: `${f3(p.x)} ${f3(p.y + 5)} ${f3(-p.z)}`, p, r: rr, u: V3(0, 1, 0), h: 0.03 + 0.02 * R(), c: R() < 0.2 ? C.white : C.ice, live: R() < 0.35 ? 1 : 0 });
    }

    // ============================================================================================ 3. the oculus
    {
      // the capital's centre, and the balcony's eye in these coordinates (4.8 m east of the axis, 1.45 m above the centre)
      const cap = V3(0, (yCap + yTop) / 2, 0), eye = V3(4.8, 1.45, 0);
      const n = eye.clone().sub(cap).normalize();             // the dome's apex looks at the balcony
      const DR = 1.75, OR = 0.56;
      const dc = cap.clone().add(n.clone().multiplyScalar(-0.15));   // the dome's centre, just behind the capital
      const u = V3(0, 1, 0).cross(n).normalize(), v = n.clone().cross(u).normalize();
      const sph = (phi: number, th: number, r = DR) => dc.clone().add(n.clone().multiplyScalar(Math.cos(phi) * r)).add(u.clone().multiplyScalar(Math.sin(phi) * Math.cos(th) * r)).add(v.clone().multiplyScalar(Math.sin(phi) * Math.sin(th) * r));
      const phiO = Math.asin(OR / DR), phiE = Math.PI / 2;
      // only part of the dome is built: a sector of about 230°, its rings thinning toward the open side
      const thA = THREE.MathUtils.degToRad(-115), thB = THREE.MathUtils.degToRad(115);
      const inSector = (th: number) => th >= thA && th <= thB;
      const NRIB = 28, RINGS = 5;
      for (let i = 0; i < NRIB; i++) {
        const th = -Math.PI + (i / NRIB) * Math.PI * 2;
        if (!inSector(th) && R() < 0.8) continue;
        const end = phiE - (inSector(th) ? R() * 0.35 : 0.6 + R() * 0.3);
        const pts: THREE.Vector3[] = [];
        for (let j = 0; j <= 24; j++) pts.push(sph(phiO + (end - phiO) * (j / 24), th));
        dome.poly(pts, i % 7 === 0 ? C.burnt : C.violet, 0.55);
        anchors.rib.push(pts[pts.length - 1]);
      }
      for (let k = 0; k <= RINGS; k++) {
        const phi = phiO + (phiE - phiO) * (k / RINGS) * 0.92;
        const pts: THREE.Vector3[] = [];
        for (let j = 0; j <= 80; j++) { const th = thA + (thB - thA) * (j / 80); pts.push(sph(phi, th)); }
        dome.poly(pts, C.purple, 0.45);
      }
      // the coffers: in each of five rings, a recessed square within each bay, some in restrained orange, some missing
      for (let k = 0; k < RINGS; k++) {
        const pA = phiO + (phiE - phiO) * ((k + 0.15) / RINGS) * 0.92, pB = phiO + (phiE - phiO) * ((k + 0.85) / RINGS) * 0.92;
        for (let i = 0; i < NRIB; i++) {
          const tA = -Math.PI + ((i + 0.18) / NRIB) * Math.PI * 2, tB = -Math.PI + ((i + 0.82) / NRIB) * Math.PI * 2;
          if (!inSector((tA + tB) / 2) || R() < 0.22 + k * 0.06) continue;
          const orange = R() < 0.09;
          for (let s = 0; s < 2; s++) {
            const ip = s * 0.18, it = s * 0.2, r = DR + s * 0.05;
            const q = [sph(pA + (pB - pA) * ip, tA + (tB - tA) * it, r), sph(pA + (pB - pA) * ip, tB - (tB - tA) * it, r), sph(pB - (pB - pA) * ip, tB - (tB - tA) * it, r), sph(pB - (pB - pA) * ip, tA + (tB - tA) * it, r)];
            for (let e = 0; e < 4; e++) dome.seg(q[e], q[(e + 1) % 4], orange ? C.amber : C.violet, s ? 0.28 : 0.38);
          }
        }
      }
      // the oculus: a double ring, true from the balcony, and its geometry: radial lines and golden-ratio circles
      for (const rr of [OR, OR * 1.06]) {
        const pts: THREE.Vector3[] = [];
        for (let j = 0; j <= 96; j++) { const th = (j / 96) * Math.PI * 2; pts.push(sph(phiO, th, Math.hypot(rr, Math.sqrt(DR * DR - OR * OR)))); }
        dome.poly(pts, C.violet, 0.95);
      }
      const oc = sph(0, 0);                                   // the oculus's centre (on the axis, at the apex)
      for (let g = 1; g <= 4; g++) {
        const rr = OR * Math.pow(1.618, g), pts: THREE.Vector3[] = [];
        const span = Math.PI * (0.5 + 0.35 * R());
        const st = R() * Math.PI * 2;
        for (let j = 0; j <= 64; j++) { const th = st + span * (j / 64); pts.push(oc.clone().add(u.clone().multiplyScalar(Math.cos(th) * rr)).add(v.clone().multiplyScalar(Math.sin(th) * rr))); }
        dome.poly(pts, g === 2 ? C.burnt : C.purple, 0.28);
        labels.push({ t: `φ^${g} ${(Math.pow(1.618034, g)).toFixed(4)}`, p: pts[64].clone(), r: u.clone(), u: v.clone(), h: 0.04, c: C.violet, live: 0 });
      }
      for (let i = 0; i < 28; i++) {
        if (R() < 0.4) continue;
        const th = (i / 28) * Math.PI * 2, dd = u.clone().multiplyScalar(Math.cos(th)).add(v.clone().multiplyScalar(Math.sin(th)));
        dome.seg(oc.clone().add(dd.clone().multiplyScalar(OR * 1.1)), oc.clone().add(dd.clone().multiplyScalar(OR * (2.4 + R() * 3.2))), C.violet, 0.3, 0.0);
      }
      labels.push({ t: `360° / 28 = 12.857°`, p: sph(phiO + 0.25, 0.4).add(n.clone().multiplyScalar(0.05)), r: u.clone(), u: v.clone(), h: 0.035, c: C.violet, live: 0 });
      labels.push({ t: `Ø ${(OR * 2).toFixed(3)}`, p: oc.clone().add(v.clone().multiplyScalar(OR * 1.3)), r: u.clone(), u: v.clone(), h: 0.04, c: C.violet, live: 0 });
    }

    // ============================================================================================ connective lines
    {
      const bez = (a: THREE.Vector3, b: THREE.Vector3, c1: THREE.Vector3, c2: THREE.Vector3, k0: number, k1: number, col: RGB, seed: number, n = 36) => {
        let prev = a;
        for (let i = 1; i <= n; i++) {
          const t = i / n, it = 1 - t;
          const p = a.clone().multiplyScalar(it * it * it).add(c1.clone().multiplyScalar(3 * it * it * t)).add(c2.clone().multiplyScalar(3 * it * t * t)).add(b.clone().multiplyScalar(t * t * t));
          const k = (k0 + (k1 - k0) * t) * (0.6 + 0.4 * Math.sin(t * Math.PI));
          conn.seg(prev, p, col, k, k, undefined, seed + t * 0.05);
          prev = p;
        }
      };
      const pick = <T,>(arr: T[]) => arr[Math.floor(R() * arr.length)];
      const curl = (p: THREE.Vector3, k: number) => p.clone().add(V3(-p.z, 0, p.x).normalize().multiplyScalar(k)).add(V3(0, (R() - 0.5) * k, 0));
      const nCurves = small ? 36 : 64;
      for (let i = 0; i < nCurves; i++) {
        const kind = R();
        let a: THREE.Vector3, b: THREE.Vector3;
        if (kind < 0.3 && anchors.volute.length && anchors.rib.length) { a = pick(anchors.volute); b = pick(anchors.rib); }
        else if (kind < 0.6 && anchors.spring.length && anchors.frag.length) { a = pick(anchors.spring); b = pick(anchors.frag); }
        else if (kind < 0.8 && anchors.rib.length && anchors.spring.length) { a = pick(anchors.rib); b = pick(anchors.spring); }
        else { const t = R() * Math.PI * 2, r = 2.4 + R() * 1.4; a = V3(Math.cos(t) * r, FLOOR + 0.8 + R() * 1.6, Math.sin(t) * r); b = pick(anchors.frag.length ? anchors.frag : anchors.volute); }
        const col = R() < 0.12 ? C.champagne : C.white;
        bez(a, b, curl(a.clone().lerp(b, 0.33), 1.2 + R() * 2.2), curl(a.clone().lerp(b, 0.66), -(0.8 + R() * 2.0)), 0.07 + R() * 0.2, 0.05 + R() * 0.15, col, R(), 30);
      }
      // long verticals through the chamber, floor toward ceiling, broken where they cross the composition
      for (let i = 0; i < (small ? 5 : 9); i++) {
        const t = R() * Math.PI * 2, r = 1.2 + R() * 3.0, x = Math.cos(t) * r, z = Math.sin(t) * r;
        let y = FLOOR + 0.2 + R() * 0.8;
        while (y < 5.4) { const l = 0.4 + R() * 2.2; if (R() < 0.7) conn.seg(V3(x, y, z), V3(x, Math.min(5.4, y + l), z), C.white, 0.06 + R() * 0.08); y += l + R() * 0.6; }
      }
    }

    // ============================================================================================ strands
    // (2 January 2027, the owner: more elements wrapping the column, more lines glowing, as the earlier piece) several
    // hundred fine strands traced through a slow flow that winds about the column's axis, holding to a band around it,
    // rising and falling; mostly aqua and cyan, some copper; each carries a faint signal along its length
    {
      const NS = small ? 60 : 120;
      for (let i = 0; i < NS; i++) {
        // each strand a loose helix: it wraps the column once or so while climbing (or falling) two to five metres
        let r = 0.5 + R() * 0.9, th = R() * Math.PI * 2, y = -4.4 + R() * 7.6;
        const band = 0.5 + R() * 0.6, spin = R() < 0.82 ? 1 : -1, rise = (R() < 0.6 ? 1 : -1) * (0.035 + R() * 0.05);
        const col = R() < 0.14 ? C.copper : R() < 0.5 ? C.aqua : R() < 0.85 ? C.cyan : C.ice;
        const k0 = 0.09 + R() * 0.22, seed = R();
        let prev = V3(Math.cos(th) * r, y, Math.sin(th) * r);
        const n = 50 + Math.floor(R() * 50);
        for (let k = 1; k <= n; k++) {
          th += spin * (0.045 + 0.025 / (r + 0.3));
          r += (band - r) * 0.05 + Math.sin(k * 0.29 + seed * 20.0) * 0.01;
          y += rise + Math.sin(k * 0.17 + seed * 9.0) * 0.008;
          if (y > 4.2 || y < -4.9) break;
          const p = V3(Math.cos(th) * r, y, Math.sin(th) * r);
          const fade = Math.pow(Math.sin(Math.PI * k / n), 0.7);
          fil.seg(prev, p, col, k0 * fade, k0 * fade, undefined, seed + k * 0.004);
          prev = p;
        }
      }
    }

    // ============================================================================================ the drawing in space
    // (2 January 2027, the owner: level lines glowing, elevation and section markers as on a blueprint, perspective lines
    // fading into the ceiling) the installation as a drawing that has come loose from its sheet
    {
      const lab = (t: string, p: THREE.Vector3, r: THREE.Vector3, h: number, c: RGB, live = 0) => labels.push({ t, p, r, u: V3(0, 1, 0), h, c, live });
      // datum lines: long level lines across the chamber at chosen heights, each with an elevation marker at its end
      const LEVELS = [-5.0 + 0.02, -3.2, -1.6, 0.0, 1.25, 2.55, 3.68, 5.2];
      LEVELS.forEach((y, i) => {
        const a = R() * Math.PI, L = 9 + R() * 5, d = V3(Math.cos(a), 0, Math.sin(a)), o = V3(-d.z, 0, d.x).multiplyScalar((R() - 0.5) * 1.6);
        const p0 = o.clone().add(d.clone().multiplyScalar(-L / 2)).setY(y), p1 = o.clone().add(d.clone().multiplyScalar(L / 2)).setY(y);
        const dash = i % 3 === 1;
        const N = dash ? 40 : 1;
        for (let k = 0; k < N; k++) {
          const t0 = k / N, t1 = dash ? t0 + 0.6 / N : 1;
          bp.seg(p0.clone().lerp(p1, t0), p0.clone().lerp(p1, t1), i % 2 ? C.cyan : C.white, 0.42, 0.42, undefined, R());
        }
        // the elevation marker: a small inverted triangle on the line, a short leader and the level
        const m = p1.clone().add(d.clone().multiplyScalar(-0.6));
        const tl = m.clone().add(d.clone().multiplyScalar(-0.09)).add(V3(0, 0.15, 0)), tr = m.clone().add(d.clone().multiplyScalar(0.09)).add(V3(0, 0.15, 0));
        bp.seg(tl, tr, C.white, 0.8); bp.seg(tr, m, C.white, 0.8); bp.seg(m, tl, C.white, 0.8);
        bp.seg(tl.clone().add(V3(0, 0.0, 0)), tl.clone().add(d.clone().multiplyScalar(-0.5)), C.white, 0.6);
        lab(`${y + 5 >= 0 ? '+' : ''}${(y + 5).toFixed(3)}`, tl.clone().add(d.clone().multiplyScalar(-0.5)).add(V3(0, 0.05, 0)), d.clone().negate(), 0.085, C.white);
        // level rings about the column at the same heights, broken
        if (y > -4.8 && y < 4.0) {
          const rr = 1.4 + R() * 1.3, s0 = R() * Math.PI * 2, span = Math.PI * (0.8 + R() * 0.9);
          const pts: THREE.Vector3[] = [];
          for (let j = 0; j <= 48; j++) { const t = s0 + span * j / 48; pts.push(V3(Math.cos(t) * rr, y, Math.sin(t) * rr)); }
          bp.poly(pts, C.aqua, 0.38);
        }
      });
      // section cuts: a dash-dot line across the floor and up, with its bubbles (a circle, a diameter, the letter above,
      // the sheet below) and the arrows that give the direction of view
      const sect = (letter: string, a: number, yy: number) => {
        const d = V3(Math.cos(a), 0, Math.sin(a)), n = V3(-d.z, 0, d.x);
        const p0 = d.clone().multiplyScalar(-6.2).setY(yy), p1 = d.clone().multiplyScalar(6.2).setY(yy);
        for (let k = 0; k < 30; k++) {
          const t0 = k / 30;
          bp.seg(p0.clone().lerp(p1, t0), p0.clone().lerp(p1, t0 + 0.022), C.white, 0.5);
          bp.seg(p0.clone().lerp(p1, t0 + 0.028), p0.clone().lerp(p1, t0 + 0.031), C.white, 0.5);
        }
        for (const [end, sg] of [[p0, -1], [p1, 1]] as const) {
          const c = end.clone().add(d.clone().multiplyScalar(sg * 0.42));
          const ring: THREE.Vector3[] = [];
          for (let j = 0; j <= 40; j++) { const t = (j / 40) * Math.PI * 2; ring.push(c.clone().add(d.clone().multiplyScalar(Math.cos(t) * 0.32)).add(V3(0, Math.sin(t) * 0.32, 0))); }
          bp.poly(ring, C.white, 0.85);
          bp.seg(c.clone().add(d.clone().multiplyScalar(-0.32)), c.clone().add(d.clone().multiplyScalar(0.32)), C.white, 0.7);
          const ar = c.clone().add(n.clone().multiplyScalar(0.45));
          bp.seg(c.clone().add(n.clone().multiplyScalar(0.32)), ar, C.white, 0.7);
          bp.seg(ar, ar.clone().add(n.clone().multiplyScalar(-0.12)).add(d.clone().multiplyScalar(0.07)), C.white, 0.7);
          bp.seg(ar, ar.clone().add(n.clone().multiplyScalar(-0.12)).add(d.clone().multiplyScalar(-0.07)), C.white, 0.7);
          lab(letter, c.clone().add(d.clone().multiplyScalar(-0.055)).add(V3(0, 0.06, 0)), d, 0.2, C.white);
          lab(sg < 0 ? '1' : '2', c.clone().add(d.clone().multiplyScalar(-0.03)).add(V3(0, -0.24, 0)), d, 0.13, C.white);
        }
        lab(`SECTION ${letter}-${letter}`, p1.clone().add(d.clone().multiplyScalar(-2.4)).add(V3(0, 0.08, 0)), d, 0.1, C.white);
      };
      sect('A', 0.35, -4.97);
      sect('B', 0.35 + Math.PI / 2, -4.97);
      // a dimension line up the column's height, with its ticks
      {
        const x = 1.3, z = -0.9, y0 = -5.0, y1 = 3.68;
        bp.seg(V3(x, y0, z), V3(x, y1, z), C.white, 0.55);
        for (const yy of [y0, -0.2, y1]) bp.seg(V3(x - 0.1, yy - 0.1, z), V3(x + 0.1, yy + 0.1, z), C.white, 0.8);
        lab('8.680', V3(x + 0.08, -0.9, z), V3(0, 0, -1), 0.09, C.white);
      }
      // the floor's grid, faint, with its bubbles at the ends of the lines
      for (let g = -3; g <= 3; g++) {
        const off = g * 2.4;
        bp.seg(V3(off, -4.99, -7.0), V3(off, -4.99, 7.0), C.teal, 0.5);
        bp.seg(V3(-7.0, -4.99, off), V3(7.0, -4.99, off), C.teal, 0.5);
        for (const [cc, t] of [[V3(off, -4.98, -7.35), String.fromCharCode(68 + g)], [V3(-7.35, -4.98, off), String(g + 4)]] as const) {
          const ring: THREE.Vector3[] = [];
          for (let j = 0; j <= 28; j++) { const a = (j / 28) * Math.PI * 2; ring.push(cc.clone().add(V3(Math.cos(a) * 0.28, 0, Math.sin(a) * 0.28))); }
          bp.poly(ring, C.cyan, 0.6);
          labels.push({ t, p: cc.clone().add(V3(-0.05, 0.005, 0.06)), r: V3(1, 0, 0), u: V3(0, 0, -1), h: 0.2, c: C.cyan, live: 0 });
        }
      }
      // perspective lines: from the floor's edge toward a point above the column, fading out before the ceiling
      const VP = V3(0, 11.0, 0), NPL = small ? 20 : 36;
      for (let i = 0; i < NPL; i++) {
        const a = (Math.floor(i / 2) / (NPL / 2)) * Math.PI * 2 + (i % 2) * 0.05 + R() * 0.06, rr = 6.9 + R() * 0.6;
        const p0 = V3(Math.cos(a) * rr, -4.98, Math.sin(a) * rr);
        const N = 16;
        for (let k = 0; k < N; k++) {
          const t0 = k / N * 0.68, t1 = (k + 1) / N * 0.68;
          const f0 = Math.pow(1 - k / N, 1.8), f1 = Math.pow(1 - (k + 1) / N, 1.8);
          bp.seg(p0.clone().lerp(VP, t0), p0.clone().lerp(VP, t1), i % 6 === 0 ? C.cyan : C.white, 0.16 * f0, 0.16 * f1);
        }
      }
    }

    // ============================================================================================ particles
    // (2 January 2027, the owner: particles creating the column) tens of thousands of fine points on the column's
    // surface, its flutes and its bell. Above the dissolution each one keeps arriving out of the air and settling into
    // place (the column is always being made); below it the flow reverses and they leave, outward and down, into the
    // chamber. Each point has its own slow cycle, so the arrival never stops and never pulses.
    const dust = (g: THREE.BufferGeometry, vs: string, order: number) => {
      const m = new THREE.ShaderMaterial({
        vertexShader: vs,
        fragmentShader: sceneFS(/* glsl */`uniform float uGain; varying vec3 vC; varying float vA;
void main(){ vec2 q = gl_PointCoord - 0.5; float d = dot(q, q); if (d > 0.25) discard; gl_FragColor = vec4(vC * vA * uGain * exp(-d * 10.0), 1.0); }`, 2.6),
        uniforms: { uPx: { value: 900 }, uTime: { value: 0 }, uGain: { value: 1 }, ...HDRU },
        transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
      });
      this.mats.push(m); this.dustMats.push(m);
      const o = new THREE.Points(g, m);
      o.renderOrder = order; o.frustumCulled = false;
      this.group.add(o);
    };
    {
      const N = small ? 12000 : 28000;
      const P = new Float32Array(N * 3), O = new Float32Array(N * 3), A = new Float32Array(N * 2), Cc = new Float32Array(N * 3);
      const rTop0 = radiusAt(yShaft1);
      const bell = (y: number) => rTop0 * (1 + 0.28 * Math.pow(Math.max(0, (y - yCap) / (yAbacus - yCap)), 1.6));
      for (let i = 0; i < N; i++) {
        const y = yShaft0 + Math.pow(R(), 0.92) * (yTop - yShaft0);
        const a = R() * Math.PI * 2;
        let r: number;
        if (y < yCap) r = radiusAt(y) * (1 - 0.0425 * (1 - Math.cos(a * NF)));       // the flutes' profile
        else r = bell(y) * (1 + (y < yAbacus ? 0.3 * Math.pow(R(), 2) : 0.42));       // the leaves' volume, the abacus
        const dd = dis(y);
        const rad = V3(Math.cos(a), 0, Math.sin(a)), tan = V3(-rad.z, 0, rad.x);
        const home = rad.clone().multiplyScalar(r).setY(y).add(rad.clone().multiplyScalar(dd * dd * (0.2 + 1.2 * R())));
        const out = rad.clone().multiplyScalar(0.6 + 2.6 * R()).add(tan.multiplyScalar((R() - 0.2) * 2.2)).add(V3(0, (R() - 0.5) * 1.6 - dd * 1.2, 0));
        P.set([home.x, home.y, home.z], i * 3); O.set([out.x, out.y, out.z], i * 3); A.set([R(), dd], i * 2);
        const c = R() < 0.7 ? C.ice : R() < 0.6 ? C.cyan : C.white, kk = 0.13 + 0.17 * R();
        Cc.set([c[0] * kk, c[1] * kk, c[2] * kk], i * 3);
      }
      const g = new THREE.BufferGeometry();
      g.setAttribute('position', new THREE.BufferAttribute(P, 3));
      g.setAttribute('off', new THREE.BufferAttribute(O, 3));
      g.setAttribute('sd', new THREE.BufferAttribute(A, 2));
      g.setAttribute('color', new THREE.BufferAttribute(Cc, 3));
      dust(g, /* glsl */`uniform float uPx, uTime; attribute vec3 off; attribute vec2 sd; attribute vec3 color; varying vec3 vC; varying float vA;
void main(){
  float ph = fract(uTime * 0.03 + sd.x * 7.0);
  float arrive = 1.0 - smoothstep(0.0, 0.35, ph); arrive *= arrive;        // out of the air, then at rest
  float leave = smoothstep(0.45, 1.0, ph);                                   // at rest, then away
  float k = mix(arrive, leave, smoothstep(0.05, 0.5, sd.y));
  vec3 p = position + off * k;
  vec4 mv = modelViewMatrix * vec4(p, 1.0);
  vC = color; vA = (1.0 - 0.75 * k) * (1.0 - 0.35 * sd.y);
  gl_PointSize = clamp(uPx * 0.011 / -mv.z, 1.0, 3.2); gl_Position = projectionMatrix * mv;
}`, 14);
    }
    // (2 January 2027, the owner: a half woman's face in particles, almost disintegrating into the whole) the face of the
    // owner's own painting Ink Rain, Facing (work_20), turned to particles by tools/museum/face_particles.py: 3.4 m
    // tall, beside the column and turned to the balcony. One half holds; the other comes apart, its particles drifting
    // across into the column and the strands round it, always leaving, never quite gone.
    if (faceUrl) {
      fetch(faceUrl).then((r) => (r.ok ? r.arrayBuffer() : Promise.reject(r.status))).then((buf) => {
        const f = new Float32Array(buf), n0 = Math.floor(f.length / 6), step = small ? 2 : 1, n = Math.floor(n0 / step);
        const P = new Float32Array(n * 3), A = new Float32Array(n * 3);
        for (let i = 0; i < n; i++) { const j = i * step * 6; P.set([f[j], f[j + 1], f[j + 2]], i * 3); A.set([f[j + 3], f[j + 4], f[j + 5]], i * 3); }
        const g = new THREE.BufferGeometry();
        g.setAttribute('position', new THREE.BufferAttribute(P, 3));
        g.setAttribute('bds', new THREE.BufferAttribute(A, 3));
        dust(g, /* glsl */`uniform float uPx, uTime; attribute vec3 bds; varying vec3 vC; varying float vA;
void main(){
  float D = bds.y, s = bds.z;
  // the coming apart: the further into the dissolving half, the further each particle has travelled, drifting toward
  // (and past) the column on a slow cycle of its own, rising a little, turning
  float ph = fract(uTime * 0.018 + s * 5.0);
  float go = D * D * (0.35 + 2.6 * ph);
  vec3 p = position + vec3(-go * 1.1, go * (0.25 + 0.5 * sin(s * 40.0)), (s - 0.5) * go * 1.4);
  p.y += sin(uTime * 0.2 + s * 60.0) * 0.012 * (1.0 + 6.0 * D);
  // placed: beside the column, looking along +x (to the balcony), its dissolving half toward the column
  vec3 w = vec3(p.z + 0.35, p.y + 0.45, -1.32 - p.x);
  vec4 mv = modelViewMatrix * vec4(w, 1.0);
  vC = mix(vec3(0.95, 0.93, 0.9), vec3(0.62, 0.86, 1.0), D) * (0.18 + 0.5 * bds.x);
  vA = (1.0 - 0.8 * D * ph) * (1.0 - smoothstep(0.92, 1.0, ph) * D);
  gl_PointSize = clamp(uPx * 0.012 / -mv.z, 1.0, 3.0); gl_Position = projectionMatrix * mv;
}`, 14);
      }).catch(() => { /* the face is an addition: without it the installation stands as it is */ });
    }

    // ============================================================================================ build
    const mk = (L: Lines, emit: number, signal = 0, order = 12) => {
      const m = new THREE.ShaderMaterial({
        vertexShader: LINE_VS, fragmentShader: sceneFS(LINE_FS, emit),
        uniforms: { uTime: { value: 0 }, uGain: { value: 1 }, uSignal: { value: signal }, ...HDRU },
        transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
      });
      this.mats.push(m);
      const o = new THREE.LineSegments(L.geometry(), m);
      o.renderOrder = order;
      o.frustumCulled = false;
      this.group.add(o);
    };
    mk(column, 2.7); mk(dome, 2.4); mk(conn, 2.0, 0.8, 13); mk(fil, 2.8, 0.9, 13); mk(bp, 2.2, 0, 12);

    // points: the vertices where the column becomes information
    {
      const g = new THREE.BufferGeometry(), P: number[] = [], Cc: number[] = [], S: number[] = [];
      for (const q of points) { P.push(q.p.x, q.p.y, q.p.z); Cc.push(q.c[0] * q.k, q.c[1] * q.k, q.c[2] * q.k); S.push(q.s); }
      g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3));
      g.setAttribute('color', new THREE.Float32BufferAttribute(Cc, 3));
      g.setAttribute('seed', new THREE.Float32BufferAttribute(S, 1));
      const m = new THREE.ShaderMaterial({
        vertexShader: /* glsl */`uniform float uPx, uTime; attribute vec3 color; attribute float seed; varying vec3 vC; varying float vA;
void main(){ vec4 mv = modelViewMatrix * vec4(position, 1.0); vC = color; vA = 0.55 + 0.45 * sin(uTime * 0.4 + seed * 31.0);
  gl_PointSize = clamp(uPx * 0.018 / -mv.z, 1.5, 6.0); gl_Position = projectionMatrix * mv; }`,
        fragmentShader: sceneFS(/* glsl */`uniform float uGain; varying vec3 vC; varying float vA;
void main(){ vec2 q = gl_PointCoord - 0.5; float d = dot(q, q); if (d > 0.25) discard; gl_FragColor = vec4(vC * vA * uGain * exp(-d * 14.0), 1.0); }`, 2.4),
        uniforms: { uPx: { value: 900 }, uTime: { value: 0 }, uGain: { value: 1 }, ...HDRU },
        transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
      });
      this.mats.push(m);
      this.pointMat = m;
      const o = new THREE.Points(g, m);
      o.renderOrder = 14; o.frustumCulled = false;
      this.group.add(o);
    }

    // numerals: one atlas of thin glyphs, one draw call of quads set into the geometry
    {
      const uniq = [...new Set('0123456789.,:-+=°/√φπθ×xyzrhDRØ^ ENTASIOBCFGL'.split(''))];
      const COLS = 8, ROWS = Math.ceil(uniq.length / COLS), CELL = 64;
      const cv = document.createElement('canvas'); cv.width = COLS * CELL; cv.height = ROWS * CELL;
      const tex = new THREE.CanvasTexture(cv);
      tex.colorSpace = THREE.NoColorSpace; tex.generateMipmaps = true; tex.minFilter = THREE.LinearMipmapLinearFilter; tex.anisotropy = 4;
      const paint = () => {
        const g = cv.getContext('2d')!;
        g.clearRect(0, 0, cv.width, cv.height);
        g.fillStyle = '#fff'; g.textAlign = 'center'; g.textBaseline = 'middle';
        g.font = '200 46px Jost, "Helvetica Neue", Arial, sans-serif';
        uniq.forEach((ch, i) => g.fillText(ch, (i % COLS + 0.5) * CELL, (Math.floor(i / COLS) + 0.54) * CELL));
        tex.needsUpdate = true;
      };
      paint();
      document.fonts.ready.then(paint);
      const P: number[] = [], UV: number[] = [], Cc: number[] = [], L: number[] = [], idx: number[] = [];
      let q = 0;
      for (const lab of labels) {
        const adv = lab.h * 0.6, seed = R();
        lab.t.split('').forEach((ch, i) => {
          const gi = uniq.indexOf(ch);
          if (ch === ' ' || gi < 0) return;
          const c0 = lab.p.clone().add(lab.r.clone().multiplyScalar(i * adv));
          const hw = lab.r.clone().multiplyScalar(lab.h * 0.5), hh = lab.u.clone().multiplyScalar(lab.h * 0.5);
          const corners = [c0.clone().sub(hw).sub(hh), c0.clone().add(hw).sub(hh), c0.clone().add(hw).add(hh), c0.clone().sub(hw).add(hh)];
          const u0 = (gi % COLS) / COLS, v0 = 1 - (Math.floor(gi / COLS) + 1) / ROWS, du = 1 / COLS, dv = 1 / ROWS;
          const uvs = [[u0, v0], [u0 + du, v0], [u0 + du, v0 + dv], [u0, v0 + dv]];
          corners.forEach((c, k) => { P.push(c.x, c.y, c.z); UV.push(uvs[k][0], uvs[k][1]); Cc.push(...lab.c); L.push(gi < 8 && lab.live ? 1 : 0, seed, gi); });
          idx.push(q, q + 1, q + 2, q, q + 2, q + 3);
          q += 4;
        });
      }
      const g = new THREE.BufferGeometry();
      g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3));
      g.setAttribute('uv', new THREE.Float32BufferAttribute(UV, 2));
      g.setAttribute('color', new THREE.Float32BufferAttribute(Cc, 3));
      g.setAttribute('live', new THREE.Float32BufferAttribute(L, 3));
      g.setIndex(idx);
      const m = new THREE.ShaderMaterial({
        vertexShader: /* glsl */`uniform float uTime; attribute vec3 color; attribute vec3 live; varying vec2 vUv; varying vec3 vC; varying float vA;
void main(){
  vec4 mv = modelViewMatrix * vec4(position, 1.0);
  vec2 st = uv;
  // a few figures recompute, slowly: their digits step through the atlas's first row (the digits 0-7)
  if (live.x > 0.5) { float d = mod(live.z + floor(uTime * 0.45 + live.y * 37.0), 8.0); st.x += (d - live.z) / ${COLS}.0; }
  vUv = st; vC = color;
  // legible only from close by, and breathing a little
  vA = smoothstep(7.5, 2.5, -mv.z) * (0.65 + 0.35 * sin(uTime * 0.3 + live.y * 19.0));
  gl_Position = projectionMatrix * mv;
}`,
        fragmentShader: sceneFS(/* glsl */`uniform sampler2D map; uniform float uGain; varying vec2 vUv; varying vec3 vC; varying float vA;
void main(){ float a = texture2D(map, vUv).r; if (a < 0.02) discard; gl_FragColor = vec4(vC * a * vA * 0.8 * uGain, 1.0); }`, 2.2),
        uniforms: { map: { value: tex }, uTime: { value: 0 }, uGain: { value: 1 }, ...HDRU },
        transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
      });
      this.mats.push(m);
      const o = new THREE.Mesh(g, m);
      o.renderOrder = 15; o.frustumCulled = false;
      this.group.add(o);
    }

    // picking: the volume it occupies (the column, the face, the dome)
    this.proxy = new THREE.Mesh(new THREE.SphereGeometry(1, 16, 12), new THREE.MeshBasicMaterial({ visible: false }));
    this.proxy.scale.set(3.2, 4.6, 3.2);
    this.proxy.position.copy(centre);
    this.proxy.updateMatrixWorld(true);
  }
  /** The Dark raises its light a little */
  setMode(m: number) { this.gainT = m ? 1.3 : 1; }
  update(time: number, dt: number, viewportH: number, visible: boolean) {
    this.group.visible = visible;
    if (!visible) return;
    this.gain += (this.gainT - this.gain) * (1 - Math.exp(-dt * 0.8));
    for (const m of this.mats) { m.uniforms.uTime.value = time; m.uniforms.uGain.value = this.gain; }
    if (this.pointMat) this.pointMat.uniforms.uPx.value = viewportH * 0.9;
    for (const m of this.dustMats) m.uniforms.uPx.value = viewportH * 0.9;
  }
}
