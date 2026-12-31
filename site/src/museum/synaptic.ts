/**
 * THE ARCHITECTURE OF AIR (2 January 2027; replaces Synaptic Convergence of 31 December 2026), the installation in the
 * dark chamber at the end of the Art wing. A dialogue between antiquity, geometry and the digital mind.
 *
 * One composition in three architectural voices, all drawn as fine light (additive, linear radiance in the HDR image,
 * so dense places bloom a little), generated here from fixed seeds (the same piece for every visitor):
 *
 *   1. A monumental Corinthian column in luminous blue wireframe, 8.6 m tall (about ten diameters): a fluted shaft
 *      of 24 flutes with entasis, an astragal, a bell with two tiers of eight acanthus leaves (lobed, veined, their
 *      tips curling out), sixteen volutes (eight corner helices, eight inner), a concave-sided abacus with fleurons.
 *      From its middle downward it deliberately returns to the information that defined it: the flutes break into
 *      measured segments that step outward and down, the plan's construction appears (circles of the shaft divided
 *      into 24, the radii of the flutes), points mark the vertices, and the base never arrives at the floor.
 *   2. A fragment of a Roman coffered barrel vault in warm ivory, amber and white, crossing the column where its
 *      dissolution begins, with a groin (a transverse vault) at the column: complete at one end, coming apart at the
 *      other (ribs unfinished, coffers lifted out of the surface along their normals, lines running on into space).
 *   3. The geometry of an oculus: an incomplete coffered dome (28 ribs, five rings of coffers, as the Pantheon's) in
 *      violet with restrained orange, cradling the capital. Its oculus is turned toward the balcony, so that from
 *      there (and only there) the opening is a true circle framing the capital; radial construction lines and
 *      golden-ratio circles extend beyond it.
 *
 * Connective geometry: white lines of varied length, curvature and brightness run between the three (volutes to the
 * dome's ribs, the vault's springings to the column's fragments, long verticals through the chamber), a few in
 * champagne. Anamorphosis: sixteen white arcs scattered in depth align into a single Roman arch only from the chamber's
 * entrance; from the balcony the oculus frames the capital; elsewhere both come apart. Embedded mathematics: small thin
 * numerals (coordinates of the geometry's own vertices, the column's ratios, the flutes' angles, the golden ratio,
 * levels in metres) set into the geometry, legible only from close by; a few slowly recompute.
 *
 * Movement is restrained: the fragments of the dissolution drift a few centimetres over a minute, a faint signal
 * travels along the connective lines, the numerals breathe. The visitor's own movement is what transforms it.
 * Draw calls: column lines, vault lines, dome lines, connective lines, points, numerals (six).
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
  private gain = 1;
  private gainT = 1;

  constructor(centre: THREE.Vector3, small = false) {
    this.group.position.copy(centre);
    const R = rng(20270102);
    const column = new Lines(), vault = new Lines(), dome = new Lines(), conn = new Lines();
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
      for (const [da, depth, k] of [[-0.5, 0, 0.55], [0.0, 0.085, 0.22]] as const) {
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

    // ============================================================================================ 2. the vault
    // a barrel vault of radius 1.9 m springing at y = -2.6, its crown through the column at -0.7, its axis turned 35°
    {
      const VR = 1.9, ys = -2.6, L = 6.6, NB = 11, rot = THREE.MathUtils.degToRad(35);
      const ax = V3(Math.cos(rot), 0, -Math.sin(rot)), cr = V3(Math.sin(rot), 0, Math.cos(rot));
      const at = (s: number, th: number, r = VR) => ax.clone().multiplyScalar(s).add(cr.clone().multiplyScalar(Math.cos(th) * r)).add(V3(0, ys + Math.sin(th) * r, 0));
      const s0 = -L * 0.42;
      // fragmentation grows toward the far (+) end
      const frag = (s: number) => smooth(-0.6, L * 0.58, s);
      for (let b = 0; b <= NB; b++) {
        const s = s0 + (b / NB) * L, f = frag(s);
        // the rib: complete near, unfinished far (its arc stops short, at an angle of its own)
        const th0 = f > 0.2 ? R() * f * 1.1 : 0, th1 = Math.PI - (f > 0.15 ? R() * f * 1.6 : 0);
        const pts: THREE.Vector3[] = [], inner: THREE.Vector3[] = [];
        for (let i = 0; i <= 40; i++) { const th = th0 + (th1 - th0) * (i / 40); pts.push(at(s, th)); inner.push(at(s, th, VR - 0.09)); }
        vault.poly(pts, b % 2 ? C.ivory : C.white, 0.45 * (1 - 0.4 * f));
        vault.poly(inner, C.amber, 0.25 * (1 - 0.5 * f));
        anchors.spring.push(at(s, th0), at(s, th1));
        if (b === 0 || b === NB) for (const th of [0, Math.PI]) labels.push({ t: `${f3(at(s, th).x)} ${f3(at(s, th).y + 5)}`, p: at(s, th).add(V3(0, 0.04, 0)), r: ax.clone(), u: V3(0, 1, 0), h: 0.035, c: C.champagne, live: 0 });
      }
      // longitudinal lines and coffers between the ribs: seven rows over the half circle, each a nest of three squares
      const NR = 7;
      for (let b = 0; b < NB; b++) {
        const sA = s0 + (b / NB) * L, sB = s0 + ((b + 1) / NB) * L, f = frag((sA + sB) / 2);
        for (let r = 0; r < NR; r++) {
          if (R() < f * 0.55) continue;                       // coffers missing toward the far end
          const tA = ((r + 0.08) / NR) * Math.PI, tB = ((r + 0.92) / NR) * Math.PI;
          const lift = f > 0.3 ? f * f * (0.2 + 0.7 * R()) : 0;     // lifted out of the surface along its normal
          const n = cr.clone().multiplyScalar(Math.cos((tA + tB) / 2)).add(V3(0, Math.sin((tA + tB) / 2), 0)).multiplyScalar(-lift);
          for (let k = 0; k < 3; k++) {
            const inset = k * 0.12, rr = VR + k * 0.045;
            const q = [at(sA + 0.08 + inset * 0.6, tA + inset * 0.2, rr), at(sB - 0.08 - inset * 0.6, tA + inset * 0.2, rr), at(sB - 0.08 - inset * 0.6, tB - inset * 0.2, rr), at(sA + 0.08 + inset * 0.6, tB - inset * 0.2, rr)].map((p) => p.add(n));
            const col = k === 2 ? C.amber : k === 1 ? C.ivory : C.white;
            const kk = (0.42 - k * 0.1) * (1 - 0.3 * f);
            for (let e = 0; e < 4; e++) vault.seg(q[e], q[(e + 1) % 4], col, kk, kk, n.clone().multiplyScalar(0.15), R());
          }
          if (lift > 0.25 && R() < 0.5) {                     // the lifted coffer's line of departure
            const c0 = at((sA + sB) / 2, (tA + tB) / 2);
            vault.seg(c0, c0.clone().add(n.clone().multiplyScalar(1.6)), C.amber, 0.25, 0.0);
            if (R() < 0.4) labels.push({ t: `${f3(lift)}`, p: c0.clone().add(n.clone().multiplyScalar(1.1)), r: ax.clone(), u: V3(0, 1, 0), h: 0.03, c: C.amber, live: 1 });
          }
        }
      }
      for (let r = 0; r <= NR; r++) {
        const th = (r / NR) * Math.PI, pts: THREE.Vector3[] = [];
        const len = L * (1 - (r % 3 === 0 ? 0.35 * R() : 0));
        for (let i = 0; i <= 44; i++) pts.push(at(s0 + (i / 44) * len, th));
        vault.poly(pts, C.ivory, 0.32);
      }
      // the groin at the column: a transverse vault of the same radius; its diagonals are half-ellipses
      for (const sg of [-1, 1]) {
        const pts: THREE.Vector3[] = [];
        for (let i = 0; i <= 48; i++) {
          const th = (i / 48) * Math.PI, xc = Math.cos(th) * VR;
          pts.push(ax.clone().multiplyScalar(sg * xc).add(cr.clone().multiplyScalar(xc)).add(V3(0, ys + Math.sin(th) * VR, 0)));
        }
        vault.poly(pts, C.champagne, 0.7);
      }
      for (const s of [-0.95, 0.95]) {                        // the transverse vault's own ribs, either side of the column
        const pts: THREE.Vector3[] = [];
        for (let i = 0; i <= 40; i++) { const th = (i / 40) * Math.PI; pts.push(cr.clone().multiplyScalar(s).add(ax.clone().multiplyScalar(Math.cos(th) * VR)).add(V3(0, ys + Math.sin(th) * VR, 0))); }
        vault.poly(pts, C.white, 0.4);
      }
      // lines running on from the unfinished end into the chamber
      for (let i = 0; i < 18; i++) {
        const th = R() * Math.PI, p = at(s0 + L, th), dir = ax.clone().add(V3((R() - 0.5) * 0.4, (R() - 0.4) * 0.3, (R() - 0.5) * 0.4)).normalize();
        vault.seg(p, p.clone().add(dir.multiplyScalar(0.8 + R() * 1.8)), C.ivory, 0.22, 0.0);
      }
      labels.push({ t: `R ${VR.toFixed(3)}  π/7`, p: at(s0 - 0.1, Math.PI / 2).add(V3(0, 0.08, 0)), r: cr.clone().negate(), u: V3(0, 1, 0), h: 0.04, c: C.champagne, live: 0 });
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

    // ============================================================================================ anamorphosis
    // from the chamber's entrance (6.6 m east, eye height): sixteen arcs at different depths make one Roman arch
    {
      const eye = V3(6.6, -3.35, -0.4), P0 = V3(0, -0.2, 0);
      const fw = P0.clone().sub(eye).normalize(), u = fw.clone().cross(V3(0, 1, 0)).normalize(), v = u.clone().cross(fw).normalize();
      const AR = 3.1, N = 16;
      for (let a = 0; a < N; a++) {
        const s = 0.5 + (((a * 7) % N) / N) * 1.15;           // each arc's depth along its rays, scattered
        const pts: THREE.Vector3[] = [];
        for (let j = 0; j <= 10; j++) {
          const th = Math.PI * ((a + (j / 10) * 0.86 + 0.07) / N);
          const q = P0.clone().add(u.clone().multiplyScalar(Math.cos(th) * AR)).add(v.clone().multiplyScalar(Math.sin(th) * AR));
          pts.push(eye.clone().add(q.sub(eye).multiplyScalar(s)));
        }
        conn.poly(pts, C.white, 0.95);
      }
      for (const sg of [-1, 1]) {                             // the arch's jambs, also in depth
        const s = sg < 0 ? 0.72 : 1.38;
        const q0 = P0.clone().add(u.clone().multiplyScalar(sg * AR)), q1 = q0.clone().add(v.clone().multiplyScalar(-2.6));
        conn.seg(eye.clone().add(q0.sub(eye).multiplyScalar(s)), eye.clone().add(q1.sub(eye).multiplyScalar(s)), C.white, 0.6, 0.15);
      }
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
    mk(column, 2.6); mk(vault, 2.2); mk(dome, 2.4); mk(conn, 2.0, 0.8, 13);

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
      const uniq = [...new Set('0123456789.,:-+=°/√φπθ×xyzrhDRØ^ ENTASI'.split(''))];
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

    // picking: the volume it occupies (the column, the vault's span, the dome)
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
  }
}
