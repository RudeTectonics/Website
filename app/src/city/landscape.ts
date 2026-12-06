import {
  BufferAttribute,
  BufferGeometry,
  CanvasTexture,
  Color,
  CylinderGeometry,
  DoubleSide,
  InstancedMesh,
  Matrix4,
  MeshStandardMaterial,
  PlaneGeometry,
  Quaternion,
  SRGBColorSpace,
  Vector3,
  type Material,
  type Scene,
} from 'three';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import { mulberry32 } from '../core/math';
import type { TreeKind } from '../architecture/registry';

/**
 * Designed landscape (Phase 1.1, DESIGN_BIBLE §9).
 *
 * Trees are grown, not stamped: each species is a recursive branching structure (tapered limbs that
 * divide and bend toward light) dressed with alpha-cut leaf cards at the branch tips. Three variants
 * per species are instanced, rotated and scaled, so a row of trees reads as individuals of one
 * species. Card normals are bent outward from the crown centre, so crowns shade as soft volumes
 * without losing their ragged silhouettes.
 *
 * Species follow the reference palette: plane trees for the boulevard (canopy), Italian cypress,
 * umbrella pine, olive and Japanese maple. Below them: ornamental grass clumps and low shrubs,
 * placed by the city in designed beds — never scattered at random.
 */

export interface TreeSpot {
  x: number;
  y: number;
  z: number;
  s: number;
  kind: TreeKind;
}

export interface PlantSpot {
  x: number;
  y: number;
  z: number;
  s: number;
  kind: 'grass' | 'shrub';
}

const windUniform = { value: 0 };

// ------------------------------------------------------------------ leaf textures (canvas, procedural)

type LeafStyle = 'broad' | 'scale' | 'needle' | 'olive' | 'maple' | 'grass';

function leafTexture(style: LeafStyle, seed: number): CanvasTexture {
  const S = 256;
  const cv = document.createElement('canvas');
  cv.width = cv.height = S;
  const g = cv.getContext('2d')!;
  const rnd = mulberry32(seed);
  g.clearRect(0, 0, S, S);
  const base: Record<LeafStyle, [number, number, number]> = {
    broad: [74, 98, 44],
    scale: [44, 64, 36],
    needle: [58, 78, 46],
    olive: [112, 124, 94],
    maple: [118, 74, 44],
    grass: [128, 122, 78],
  };
  const [br, bg, bb] = base[style];
  const col = (v: number) => {
    const k = 0.72 + rnd() * 0.5 + v;
    return `rgb(${Math.min(255, br * k) | 0},${Math.min(255, bg * k) | 0},${Math.min(255, bb * k * (0.9 + rnd() * 0.2)) | 0})`;
  };
  const leaf = (x: number, y: number, len: number, wid: number, ang: number, shade: number) => {
    g.save();
    g.translate(x, y);
    g.rotate(ang);
    g.fillStyle = col(shade);
    g.beginPath();
    g.moveTo(0, 0);
    g.quadraticCurveTo(wid, len * 0.45, 0, len);
    g.quadraticCurveTo(-wid, len * 0.45, 0, 0);
    g.fill();
    g.strokeStyle = 'rgba(20,26,12,0.35)';
    g.lineWidth = 0.8;
    g.beginPath();
    g.moveTo(0, len * 0.05);
    g.lineTo(0, len * 0.9);
    g.stroke();
    g.restore();
  };
  if (style === 'broad' || style === 'olive' || style === 'maple') {
    // a twig carrying a cluster of leaves, densest at the centre
    const n = style === 'olive' ? 70 : 46;
    g.strokeStyle = 'rgba(40,32,24,0.9)';
    g.lineWidth = 2.5;
    g.beginPath();
    g.moveTo(S / 2, S);
    g.lineTo(S / 2, S * 0.2);
    g.stroke();
    for (let i = 0; i < n; i++) {
      const r = Math.sqrt(rnd()) * S * 0.42;
      const a = rnd() * Math.PI * 2;
      const x = S / 2 + Math.cos(a) * r;
      const y = S / 2 + Math.sin(a) * r * 0.95;
      const len = style === 'olive' ? 26 + rnd() * 14 : 34 + rnd() * 22;
      const wid = style === 'olive' ? 4 + rnd() * 2 : style === 'maple' ? 16 + rnd() * 6 : 13 + rnd() * 7;
      leaf(x, y, len, wid, a + Math.PI / 2 + (rnd() - 0.5) * 1.2, (r / S) * -0.4 + (rnd() - 0.5) * 0.2);
    }
  } else if (style === 'scale') {
    // cypress: dense overlapping sprays
    for (let i = 0; i < 380; i++) {
      const r = Math.sqrt(rnd()) * S * 0.46;
      const a = rnd() * Math.PI * 2;
      leaf(S / 2 + Math.cos(a) * r, S / 2 + Math.sin(a) * r, 14 + rnd() * 10, 4 + rnd() * 3, rnd() * Math.PI * 2, (rnd() - 0.6) * 0.3);
    }
  } else if (style === 'needle') {
    // pine: radiating needle tufts
    for (let t = 0; t < 14; t++) {
      const cx = S / 2 + (rnd() - 0.5) * S * 0.55;
      const cy = S / 2 + (rnd() - 0.5) * S * 0.55;
      for (let i = 0; i < 40; i++) {
        const a = rnd() * Math.PI * 2;
        const len = 22 + rnd() * 26;
        g.strokeStyle = col((rnd() - 0.5) * 0.3);
        g.lineWidth = 1.4;
        g.beginPath();
        g.moveTo(cx, cy);
        g.lineTo(cx + Math.cos(a) * len, cy + Math.sin(a) * len);
        g.stroke();
      }
    }
  } else {
    // grass: blades rising from the base
    for (let i = 0; i < 90; i++) {
      const x0 = S / 2 + (rnd() - 0.5) * S * 0.3;
      const lean = (rnd() - 0.5) * S * 0.7;
      const h = S * (0.55 + rnd() * 0.42);
      g.strokeStyle = col((rnd() - 0.5) * 0.4);
      g.lineWidth = 1.2 + rnd() * 1.4;
      g.beginPath();
      g.moveTo(x0, S);
      g.quadraticCurveTo(x0 + lean * 0.3, S - h * 0.6, x0 + lean, S - h);
      g.stroke();
    }
  }
  const tex = new CanvasTexture(cv);
  tex.colorSpace = SRGBColorSpace;
  tex.anisotropy = 4;
  return tex;
}

// ------------------------------------------------------------------ materials

const NOISE = /* glsl */ `
  float lh3(vec3 p){ p = fract(p * 0.3183099 + 0.1); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }`;

/** wind: sway proportional to height above the trunk base, phase by instance position */
function windy(mat: MeshStandardMaterial, amount: number, flutter: number): void {
  mat.onBeforeCompile = (sh) => {
    sh.uniforms.windTime = windUniform;
    sh.vertexShader = sh.vertexShader
      .replace('#include <common>', `#include <common>\nuniform float windTime;\n${NOISE}`)
      .replace(
        '#include <begin_vertex>',
        `#include <begin_vertex>
        #ifdef USE_INSTANCING
          vec3 ip = vec3(instanceMatrix[3][0], instanceMatrix[3][1], instanceMatrix[3][2]);
        #else
          vec3 ip = vec3(0.0);
        #endif
        float hgt = max(position.y - 1.5, 0.0);
        float ph = ip.x * 0.13 + ip.z * 0.11;
        float gust = sin(windTime * 0.7 + ph) * 0.6 + sin(windTime * 1.9 + ph * 2.3) * 0.25;
        transformed.x += gust * hgt * ${amount.toFixed(4)};
        transformed.z += cos(windTime * 0.9 + ph) * hgt * ${(amount * 0.5).toFixed(4)};
        float fl = lh3(floor(position * 3.0));
        transformed += normal * sin(windTime * 3.1 + fl * 6.28 + ph) * ${flutter.toFixed(4)} * min(hgt, 1.0);`,
      );
  };
  mat.customProgramCacheKey = () => `wind-${amount}-${flutter}`;
}

function leafMaterial(style: LeafStyle, seed: number, wind: number, flutter: number): MeshStandardMaterial {
  const m = new MeshStandardMaterial({
    map: leafTexture(style, seed),
    alphaTest: 0.42,
    side: DoubleSide,
    roughness: style === 'olive' ? 0.72 : 0.62,
    metalness: 0,
    vertexColors: true,
  });
  windy(m, wind, flutter);
  return m;
}

// ------------------------------------------------------------------ growth

interface Species {
  trunkH: number;
  trunkR: number;
  /** number of scaffold limbs from the trunk head */
  limbs: number;
  /** branching depth below the limbs */
  depth: number;
  children: number;
  /** opening angle of children from the parent (radians) */
  spread: number;
  /** limb length and the per-generation length ratio */
  limbLen: number;
  ratio: number;
  /** bend toward the vertical per generation (+ up, − down / out) */
  tropism: number;
  /** leaf cards per branch tip, their size and scatter radius */
  cards: number;
  cardSize: number;
  scatter: number;
  /** flatten the crown vertically (umbrella pine) */
  flatten?: number;
  /** several stems from the ground (maple, olive) */
  stems?: number;
  lean?: number;
  barkTint: [number, number, number];
  leafTint: [number, number, number];
}

const SPECIES: Record<Exclude<TreeKind, 'cypress'>, Species> = {
  // London plane: clear trunk, broad high crown — the boulevard tree
  canopy: { trunkH: 3.4, trunkR: 0.27, limbs: 4, depth: 3, children: 3, spread: 0.6, limbLen: 3.8, ratio: 0.68, tropism: 0.28, cards: 12, cardSize: 2.1, scatter: 1.35, barkTint: [0.24, 0.22, 0.19], leafTint: [0.95, 1.0, 0.9] },
  // stone pine: tall bare trunk, flat umbrella
  pine: { trunkH: 7.5, trunkR: 0.26, limbs: 5, depth: 3, children: 3, spread: 0.75, limbLen: 3.6, ratio: 0.7, tropism: -0.05, cards: 10, cardSize: 2.0, scatter: 1.1, flatten: 0.42, lean: 0.12, barkTint: [0.3, 0.22, 0.17], leafTint: [0.9, 1.0, 0.92] },
  // olive: low, multi-stem, silver-green
  olive: { trunkH: 1.4, trunkR: 0.16, limbs: 3, depth: 3, children: 3, spread: 0.7, limbLen: 1.9, ratio: 0.7, tropism: 0.15, cards: 9, cardSize: 1.25, scatter: 0.8, stems: 2, lean: 0.25, barkTint: [0.38, 0.36, 0.32], leafTint: [1.0, 1.0, 1.0] },
  // Japanese maple: layered, multi-stem, deep red-bronze at dusk
  maple: { trunkH: 1.1, trunkR: 0.11, limbs: 4, depth: 3, children: 3, spread: 0.85, limbLen: 1.8, ratio: 0.68, tropism: 0.05, cards: 9, cardSize: 1.25, scatter: 0.75, flatten: 0.7, stems: 3, lean: 0.3, barkTint: [0.22, 0.2, 0.19], leafTint: [1.0, 0.95, 0.9] },
};

const UP = new Vector3(0, 1, 0);

class Grower {
  wood: BufferGeometry[] = [];
  cards: Array<{ p: Vector3; n: Vector3; s: number; c: number }> = [];
  constructor(private sp: Species, private rnd: () => number) {}

  limb(a: Vector3, dir: Vector3, len: number, r0: number, r1: number, segs: number): Vector3 {
    const b = a.clone().addScaledVector(dir, len);
    const g = new CylinderGeometry(r1, r0, len, segs, 1, true);
    g.translate(0, len / 2, 0);
    g.applyQuaternion(new Quaternion().setFromUnitVectors(UP, dir));
    g.translate(a.x, a.y, a.z);
    this.wood.push(g);
    return b;
  }

  branch(a: Vector3, dir: Vector3, len: number, r: number, gen: number): void {
    const sp = this.sp;
    // two segments with a slight bend give a natural limb
    const mid = dir.clone().add(new Vector3((this.rnd() - 0.5) * 0.25, sp.tropism * 0.3, (this.rnd() - 0.5) * 0.25)).normalize();
    const p1 = this.limb(a, dir, len * 0.5, r, r * 0.82, gen < 1 ? 6 : 4);
    const end = this.limb(p1, mid, len * 0.5, r * 0.82, r * 0.62, gen < 1 ? 6 : 4);
    if (gen >= sp.depth) {
      for (let i = 0; i < sp.cards; i++) {
        const p = end.clone().add(new Vector3((this.rnd() - 0.5) * 2, (this.rnd() - 0.3) * 1.4, (this.rnd() - 0.5) * 2).multiplyScalar(sp.scatter));
        this.cards.push({ p, n: new Vector3(), s: sp.cardSize * (0.75 + this.rnd() * 0.5), c: this.rnd() });
      }
      return;
    }
    for (let i = 0; i < sp.children; i++) {
      const az = (i / sp.children) * Math.PI * 2 + this.rnd() * 1.2;
      const side = new Vector3(Math.cos(az), 0, Math.sin(az));
      const nd = mid.clone().multiplyScalar(Math.cos(sp.spread)).addScaledVector(side, Math.sin(sp.spread));
      nd.y += sp.tropism;
      nd.normalize();
      this.branch(end, nd, len * sp.ratio * (0.85 + this.rnd() * 0.3), r * 0.62, gen + 1);
    }
  }

  grow(): void {
    const sp = this.sp;
    const stems = sp.stems ?? 1;
    for (let s = 0; s < stems; s++) {
      const az = (s / stems) * Math.PI * 2 + this.rnd();
      const lean = (sp.lean ?? 0.04) * (stems > 1 ? 1 : this.rnd());
      const dir = new Vector3(Math.cos(az) * lean, 1, Math.sin(az) * lean).normalize();
      const base = new Vector3(Math.cos(az) * 0.12 * (stems - 1), 0, Math.sin(az) * 0.12 * (stems - 1));
      const r = sp.trunkR / Math.sqrt(stems);
      const head = this.limb(base.clone().setY(-0.2), dir, sp.trunkH + 0.2, r * 1.25, r, 8);
      for (let i = 0; i < sp.limbs; i++) {
        const a2 = (i / sp.limbs) * Math.PI * 2 + this.rnd() * 0.8;
        const out = new Vector3(Math.cos(a2), 0, Math.sin(a2));
        const ld = dir.clone().multiplyScalar(Math.cos(sp.spread * 0.9)).addScaledVector(out, Math.sin(sp.spread * 0.9)).normalize();
        const at = head.clone().addScaledVector(dir, -this.rnd() * sp.trunkH * 0.12);
        this.branch(at, ld, sp.limbLen * (0.85 + this.rnd() * 0.3), r * 0.7, 1);
      }
    }
  }

  build(leafTint: [number, number, number]): { wood: BufferGeometry; leaves: BufferGeometry } {
    const sp = this.sp;
    // crown centre for the soft normals
    const c = new Vector3();
    for (const k of this.cards) c.add(k.p);
    c.divideScalar(Math.max(1, this.cards.length));
    if (sp.flatten) {
      for (const k of this.cards) k.p.y = c.y + (k.p.y - c.y) * sp.flatten;
    }
    const quads: BufferGeometry[] = [];
    const q = new Quaternion();
    const col = new Color();
    for (const k of this.cards) {
      const g = new PlaneGeometry(k.s, k.s);
      // cards face mostly outward and upward, with random roll
      const out = k.p.clone().sub(c);
      out.y = out.y * 0.6 + 0.35 * out.length();
      out.normalize();
      const rand = new Vector3(this.rnd() - 0.5, this.rnd() - 0.5, this.rnd() - 0.5);
      const face = out.clone().multiplyScalar(0.55).add(rand).normalize();
      q.setFromUnitVectors(new Vector3(0, 0, 1), face);
      g.applyQuaternion(q);
      g.translate(k.p.x, k.p.y, k.p.z);
      // soft volumetric normals: outward from the crown centre, blended with the card
      const nor = g.getAttribute('normal');
      const pos = g.getAttribute('position');
      const colors = new Float32Array(pos.count * 3);
      const depth = Math.min(1, k.p.distanceTo(c) / 4);
      const shade = 0.68 + depth * 0.32 + (k.c - 0.5) * 0.16; // inner leaves are darker (self-shadowing)
      col.setRGB(leafTint[0] * shade, leafTint[1] * shade, leafTint[2] * shade);
      for (let i = 0; i < pos.count; i++) {
        const v = new Vector3(pos.getX(i), pos.getY(i), pos.getZ(i)).sub(c);
        v.y = v.y * 1.2 + 0.4;
        v.normalize().multiplyScalar(0.8).add(face.clone().multiplyScalar(0.2)).normalize();
        nor.setXYZ(i, v.x, v.y, v.z);
        colors.set([col.r, col.g, col.b], i * 3);
      }
      g.setAttribute('color', new BufferAttribute(colors, 3));
      quads.push(g);
    }
    const wood = mergeGeometries(this.wood.map((g) => g.toNonIndexed()))!;
    const leaves = mergeGeometries(quads.map((g) => g.toNonIndexed()))!;
    return { wood, leaves };
  }
}

function growSpecies(kind: Exclude<TreeKind, 'cypress'>, seed: number, detail = 1): { wood: BufferGeometry; leaves: BufferGeometry } {
  const full = SPECIES[kind];
  // fewer cards, each larger, so the crown keeps its coverage and silhouette
  const cards = Math.max(3, Math.round(full.cards * detail));
  const sp: Species = { ...full, cards, cardSize: full.cardSize * Math.min(1.45, Math.sqrt(full.cards / cards)) };
  const g = new Grower(sp, mulberry32(seed));
  g.grow();
  return g.build(sp.leafTint);
}

/** Italian cypress: a dense spindle of foliage sprays around a short trunk */
function growCypress(seed: number): { wood: BufferGeometry; leaves: BufferGeometry } {
  const rnd = mulberry32(seed);
  const H = 10.5 + rnd() * 1.5;
  const R = 1.05 + rnd() * 0.15;
  const quads: BufferGeometry[] = [];
  const q = new Quaternion();
  const n = 210;
  for (let i = 0; i < n; i++) {
    const t = Math.pow(rnd(), 0.85);
    const y = 0.7 + t * (H - 0.7);
    const prof = Math.sin(Math.min(1, (y / H) * 1.25) * Math.PI * 0.62) * (1 - Math.pow(y / H, 3) * 0.75);
    const a = rnd() * Math.PI * 2;
    const rr = R * prof * (0.55 + rnd() * 0.45);
    const p = new Vector3(Math.cos(a) * rr, y, Math.sin(a) * rr);
    const s = (0.75 + rnd() * 0.45) * (0.6 + prof * 0.6);
    const g = new PlaneGeometry(s, s * 1.35);
    const out = new Vector3(Math.cos(a), 0.15, Math.sin(a));
    const face = out.add(new Vector3(rnd() - 0.5, rnd() - 0.5, rnd() - 0.5).multiplyScalar(0.8)).normalize();
    q.setFromUnitVectors(new Vector3(0, 0, 1), face);
    g.applyQuaternion(q);
    g.translate(p.x, p.y, p.z);
    const nor = g.getAttribute('normal');
    const pos = g.getAttribute('position');
    const colors = new Float32Array(pos.count * 3);
    const shade = 0.62 + (rr / R) * 0.38 + (rnd() - 0.5) * 0.12;
    for (let k = 0; k < pos.count; k++) {
      const v = new Vector3(pos.getX(k), 0.2, pos.getZ(k)).normalize();
      nor.setXYZ(k, v.x, v.y, v.z);
      colors.set([shade, shade, shade * 0.96], k * 3);
    }
    g.setAttribute('color', new BufferAttribute(colors, 3));
    quads.push(g.toNonIndexed());
  }
  const trunk = new CylinderGeometry(0.08, 0.16, 2.4, 6, 1, true);
  trunk.translate(0, 1.0, 0);
  return { wood: trunk.toNonIndexed(), leaves: mergeGeometries(quads)! };
}

/** ornamental grass clump: crossed blade cards */
function grassClump(): BufferGeometry {
  const parts: BufferGeometry[] = [];
  for (let i = 0; i < 4; i++) {
    const g = new PlaneGeometry(0.9, 0.85);
    g.translate(0, 0.42, 0);
    g.rotateY((i / 4) * Math.PI + 0.2);
    const nor = g.getAttribute('normal');
    const pos = g.getAttribute('position');
    const colors = new Float32Array(pos.count * 3);
    for (let k = 0; k < pos.count; k++) {
      nor.setXYZ(k, 0, 1, 0);
      const h = pos.getY(k) / 0.85;
      colors.set([0.55 + h * 0.5, 0.55 + h * 0.5, 0.5 + h * 0.4], k * 3);
    }
    g.setAttribute('color', new BufferAttribute(colors, 3));
    parts.push(g.toNonIndexed());
  }
  return mergeGeometries(parts)!;
}

/** low shrub: a dome of leaf cards */
function shrub(seed: number): BufferGeometry {
  const rnd = mulberry32(seed);
  const parts: BufferGeometry[] = [];
  const q = new Quaternion();
  for (let i = 0; i < 26; i++) {
    const a = rnd() * Math.PI * 2;
    const e = Math.acos(rnd() * 0.9);
    const r = 0.55 * (0.5 + rnd() * 0.5);
    const p = new Vector3(Math.cos(a) * Math.sin(e) * r, 0.25 + Math.cos(e) * r * 0.75, Math.sin(a) * Math.sin(e) * r);
    const g = new PlaneGeometry(0.6, 0.6);
    const face = p.clone().setY(p.y - 0.15).normalize().add(new Vector3(rnd() - 0.5, rnd() - 0.5, rnd() - 0.5)).normalize();
    q.setFromUnitVectors(new Vector3(0, 0, 1), face);
    g.applyQuaternion(q);
    g.translate(p.x, p.y, p.z);
    const nor = g.getAttribute('normal');
    const pos = g.getAttribute('position');
    const colors = new Float32Array(pos.count * 3);
    const sh = 0.7 + rnd() * 0.3;
    for (let k = 0; k < pos.count; k++) {
      const v = new Vector3(pos.getX(k), pos.getY(k) - 0.1, pos.getZ(k)).normalize();
      nor.setXYZ(k, v.x, v.y, v.z);
      colors.set([sh, sh, sh], k * 3);
    }
    g.setAttribute('color', new BufferAttribute(colors, 3));
    parts.push(g.toNonIndexed());
  }
  return mergeGeometries(parts)!;
}

// ------------------------------------------------------------------ landscape

export class Landscape {
  private meshes: InstancedMesh[] = [];

  constructor(scene: Scene, spots: TreeSpot[], plants: PlantSpot[], density: number, leafDetail = 1) {
    const rnd = mulberry32(77);
    const keep = spots.filter(() => rnd() < density + 0.0001);
    const bark = (t: [number, number, number]) => new MeshStandardMaterial({ color: new Color(...t).multiplyScalar(0.42), roughness: 0.94 });
    const leafMats: Record<TreeKind, Material> = {
      canopy: leafMaterial('broad', 11, 0.009, 0.03),
      pine: leafMaterial('needle', 12, 0.006, 0.02),
      olive: leafMaterial('olive', 13, 0.012, 0.025),
      maple: leafMaterial('maple', 14, 0.012, 0.03),
      cypress: leafMaterial('scale', 15, 0.008, 0.012),
    };
    const variants = 3;
    const m = new Matrix4();
    const q = new Quaternion();
    const up = new Vector3(0, 1, 0);
    const col = new Color();
    for (const kind of Object.keys(leafMats) as TreeKind[]) {
      const list = keep.filter((s) => s.kind === kind);
      if (!list.length) continue;
      const woodMat = bark(kind === 'cypress' ? [0.3, 0.24, 0.2] : SPECIES[kind].barkTint);
      for (let v = 0; v < variants; v++) {
        const sub = list.filter((_, i) => i % variants === v);
        if (!sub.length) continue;
        const geo = kind === 'cypress' ? growCypress(100 + v * 17) : growSpecies(kind, 200 + v * 31 + kind.length * 7, leafDetail);
        const fol = new InstancedMesh(geo.leaves, leafMats[kind], sub.length);
        const tr = new InstancedMesh(geo.wood, woodMat, sub.length);
        sub.forEach((s, i) => {
          q.setFromAxisAngle(up, rnd() * Math.PI * 2);
          const sc = s.s * (0.88 + rnd() * 0.24);
          m.compose(new Vector3(s.x, s.y, s.z), q, new Vector3(sc, sc * (0.92 + rnd() * 0.16), sc));
          fol.setMatrixAt(i, m);
          tr.setMatrixAt(i, m);
          const k = 0.86 + rnd() * 0.28;
          fol.setColorAt(i, col.setRGB(k, k * (0.96 + rnd() * 0.08), k * (0.9 + rnd() * 0.1)));
        });
        for (const mesh of [fol, tr]) {
          mesh.castShadow = true;
          mesh.receiveShadow = true;
          mesh.computeBoundingSphere();
          scene.add(mesh);
          this.meshes.push(mesh);
        }
      }
    }

    // understorey
    const grassMat = leafMaterial('grass', 21, 0.06, 0.0);
    const shrubMat = leafMaterial('broad', 22, 0.01, 0.01);
    const groups: Array<[PlantSpot['kind'], BufferGeometry, Material]> = [
      ['grass', grassClump(), grassMat],
      ['shrub', shrub(5), shrubMat],
    ];
    for (const [kind, geo, mat] of groups) {
      const list = plants.filter((p) => p.kind === kind && rnd() < Math.max(0.35, density));
      if (!list.length) continue;
      const mesh = new InstancedMesh(geo, mat, list.length);
      list.forEach((p, i) => {
        q.setFromAxisAngle(up, rnd() * Math.PI * 2);
        const sc = p.s * (0.8 + rnd() * 0.4);
        m.compose(new Vector3(p.x, p.y, p.z), q, new Vector3(sc, sc * (0.85 + rnd() * 0.3), sc));
        mesh.setMatrixAt(i, m);
        const k = 0.85 + rnd() * 0.3;
        mesh.setColorAt(i, col.setRGB(k, k, k * 0.95));
      });
      mesh.castShadow = kind === 'shrub';
      mesh.receiveShadow = true;
      mesh.computeBoundingSphere();
      scene.add(mesh);
      this.meshes.push(mesh);
    }
  }

  update(time: number): void {
    windUniform.value = time;
  }
}
