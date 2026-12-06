import {
  DataTexture,
  LinearMipmapLinearFilter,
  LinearFilter,
  NoColorSpace,
  RepeatWrapping,
  RGBAFormat,
  SRGBColorSpace,
  UnsignedByteType,
  type Texture,
} from 'three';
import { mulberry32, clamp, smoothstep } from '../core/math';

/**
 * Procedural, tileable PBR texture synthesis.
 * Every map is authored in real-world metres so joints, tie holes, mullions and boards
 * sit at true architectural dimensions. Replace with scanned photographic sets in Phase 2
 * (see ASSET_REGISTER.md) without touching geometry — UVs are already in metres.
 */

// ---------------------------------------------------------------- noise field
const FIELD = 256;

class NoiseField {
  readonly data = new Float32Array(FIELD * FIELD);
  constructor(seed: number, basePeriod = 4, octaves = 5) {
    const rnd = mulberry32(seed);
    let amp = 1;
    let norm = 0;
    for (let o = 0; o < octaves; o++) {
      const period = basePeriod << o;
      const grads = new Float32Array(period * period * 2);
      for (let i = 0; i < period * period; i++) {
        const a = rnd() * Math.PI * 2;
        grads[i * 2] = Math.cos(a);
        grads[i * 2 + 1] = Math.sin(a);
      }
      const cell = FIELD / period;
      for (let y = 0; y < FIELD; y++) {
        const fy = y / cell;
        const iy = Math.floor(fy);
        const ty = fy - iy;
        const v = ty * ty * ty * (ty * (ty * 6 - 15) + 10);
        const y0 = iy % period;
        const y1 = (iy + 1) % period;
        for (let x = 0; x < FIELD; x++) {
          const fx = x / cell;
          const ix = Math.floor(fx);
          const tx = fx - ix;
          const u = tx * tx * tx * (tx * (tx * 6 - 15) + 10);
          const x0 = ix % period;
          const x1 = (ix + 1) % period;
          const g = (gx: number, gy: number, dx: number, dy: number) => {
            const k = (gy * period + gx) * 2;
            return grads[k] * dx + grads[k + 1] * dy;
          };
          const n00 = g(x0, y0, tx, ty);
          const n10 = g(x1, y0, tx - 1, ty);
          const n01 = g(x0, y1, tx, ty - 1);
          const n11 = g(x1, y1, tx - 1, ty - 1);
          const nx0 = n00 + (n10 - n00) * u;
          const nx1 = n01 + (n11 - n01) * u;
          this.data[y * FIELD + x] += (nx0 + (nx1 - nx0) * v) * amp;
        }
      }
      norm += amp;
      amp *= 0.5;
    }
    for (let i = 0; i < this.data.length; i++) this.data[i] = (this.data[i] / norm) * 1.9;
  }
  /** Sample at tile coords (s,t) multiplied by integer frequency f. Returns ≈ [-1,1]. */
  at(s: number, t: number, f = 1, ox = 0, oy = 0): number {
    let x = (s * f + ox) * FIELD;
    let y = (t * f + oy) * FIELD;
    x = ((x % FIELD) + FIELD) % FIELD;
    y = ((y % FIELD) + FIELD) % FIELD;
    const x0 = x | 0;
    const y0 = y | 0;
    const fx = x - x0;
    const fy = y - y0;
    const x1 = (x0 + 1) % FIELD;
    const y1 = (y0 + 1) % FIELD;
    const d = this.data;
    const a = d[y0 * FIELD + x0];
    const b = d[y0 * FIELD + x1];
    const c = d[y1 * FIELD + x0];
    const e = d[y1 * FIELD + x1];
    return a + (b - a) * fx + (c - a + (a - b - c + e) * fx) * fy;
  }
}

let fieldA: NoiseField;
let fieldB: NoiseField;
function fields() {
  if (!fieldA) {
    fieldA = new NoiseField(1931, 4, 6);
    fieldB = new NoiseField(7703, 2, 6);
  }
  return { A: fieldA, B: fieldB };
}

/** Integer hash → [0,1) */
export function hash2(x: number, y: number, s = 0): number {
  let h = (x * 374761393 + y * 668265263 + s * 2147483647) | 0;
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  h ^= h >>> 16;
  return (h >>> 0) / 4294967296;
}

// ---------------------------------------------------------------- synthesis
export interface Sample {
  r: number;
  g: number;
  b: number; // albedo, linear-ish 0..1 (written as sRGB)
  rough: number;
  metal: number;
  h: number; // height, metres-ish relative
  er?: number;
  eg?: number;
  eb?: number; // emissive
}

export interface TextureSet {
  map: Texture;
  orm: Texture; // G = roughness, B = metalness
  normalMap: Texture;
  emissiveMap?: Texture;
  tile: [number, number]; // metres covered by one repeat
}

export interface SynthSpec {
  /** metres covered by the tile (w, h) */
  tile: [number, number];
  normalStrength: number;
  emissive?: boolean;
  /** (s,t) tile coords in [0,1), (x,y) metres within tile; out is reused */
  shade: (s: number, t: number, x: number, y: number, out: Sample) => void;
}

function tex(data: Uint8Array, size: number, srgb: boolean, anisotropy: number): DataTexture {
  const t = new DataTexture(data, size, size, RGBAFormat, UnsignedByteType);
  t.wrapS = t.wrapT = RepeatWrapping;
  t.magFilter = LinearFilter;
  t.minFilter = LinearMipmapLinearFilter;
  t.generateMipmaps = true;
  t.anisotropy = anisotropy;
  t.colorSpace = srgb ? SRGBColorSpace : NoColorSpace;
  t.flipY = false;
  t.needsUpdate = true;
  return t;
}

const toSRGB = (c: number) => {
  c = clamp(c, 0, 1);
  return c <= 0.0031308 ? c * 12.92 : 1.055 * Math.pow(c, 1 / 2.4) - 0.055;
};

export function synthesize(spec: SynthSpec, size: number, anisotropy: number): TextureSet {
  const n = size * size;
  const albedo = new Uint8Array(n * 4);
  const orm = new Uint8Array(n * 4);
  const height = new Float32Array(n);
  const emis = spec.emissive ? new Uint8Array(n * 4) : null;
  const s: Sample = { r: 0, g: 0, b: 0, rough: 0, metal: 0, h: 0 };
  const [tw, th] = spec.tile;
  // gamma LUT for speed
  const lut = new Uint8Array(4097);
  for (let i = 0; i <= 4096; i++) lut[i] = Math.round(toSRGB(i / 4096) * 255);
  const enc = (v: number) => lut[v <= 0 ? 0 : v >= 1 ? 4096 : (v * 4096) | 0];

  for (let py = 0; py < size; py++) {
    const t = (py + 0.5) / size;
    for (let px = 0; px < size; px++) {
      const u = (px + 0.5) / size;
      s.er = s.eg = s.eb = 0;
      spec.shade(u, t, u * tw, t * th, s);
      const i = py * size + px;
      const k = i * 4;
      albedo[k] = enc(s.r);
      albedo[k + 1] = enc(s.g);
      albedo[k + 2] = enc(s.b);
      albedo[k + 3] = 255;
      orm[k] = 255;
      orm[k + 1] = clamp(s.rough, 0.02, 1) * 255;
      orm[k + 2] = clamp(s.metal, 0, 1) * 255;
      orm[k + 3] = 255;
      height[i] = s.h;
      if (emis) {
        emis[k] = enc(s.er!);
        emis[k + 1] = enc(s.eg!);
        emis[k + 2] = enc(s.eb!);
        emis[k + 3] = 255;
      }
    }
  }

  // tileable Sobel → tangent-space normal (height in metres, texel in metres)
  const nrm = new Uint8Array(n * 4);
  const dx = tw / size;
  const dy = th / size;
  const str = spec.normalStrength;
  for (let y = 0; y < size; y++) {
    const ym = ((y - 1 + size) % size) * size;
    const y0 = y * size;
    const yp = ((y + 1) % size) * size;
    for (let x = 0; x < size; x++) {
      const xm = (x - 1 + size) % size;
      const xp = (x + 1) % size;
      const hx = (height[y0 + xp] - height[y0 + xm]) / (2 * dx);
      const hy = (height[yp + x] - height[ym + x]) / (2 * dy);
      let nx = -hx * str;
      let ny = -hy * str;
      let nz = 1;
      const l = Math.hypot(nx, ny, nz);
      nx /= l;
      ny /= l;
      nz /= l;
      const k = (y0 + x) * 4;
      nrm[k] = (nx * 0.5 + 0.5) * 255;
      nrm[k + 1] = (ny * 0.5 + 0.5) * 255;
      nrm[k + 2] = (nz * 0.5 + 0.5) * 255;
      nrm[k + 3] = 255;
    }
  }

  const set: TextureSet = {
    map: tex(albedo, size, true, anisotropy),
    orm: tex(orm, size, false, anisotropy),
    normalMap: tex(nrm, size, false, anisotropy),
    tile: spec.tile,
  };
  if (emis) set.emissiveMap = tex(emis, size, true, anisotropy);
  for (const t of [set.map, set.orm, set.normalMap, set.emissiveMap]) t?.repeat.set(1 / spec.tile[0], 1 / spec.tile[1]);
  return set;
}

// ---------------------------------------------------------------- helpers
/** distance (m) to nearest grid line with spacing p (offset o) */
const lineDist = (x: number, p: number, o = 0) => {
  const m = (((x - o) % p) + p) % p;
  return Math.min(m, p - m);
};
const grain = (x: number, y: number, seed: number) => hash2(x | 0, y | 0, seed) - 0.5;

/** joint profile: 1 inside joint, 0 outside; width in metres, soft AA */
const joint = (d: number, w: number, aa: number) => 1 - smoothstep(w * 0.5 - aa, w * 0.5 + aa, d);

// ---------------------------------------------------------------- specs
export function concreteBoardSpec(): SynthSpec {
  // Architectural cast-in-place concrete after the Salk Institute: smooth, warm grey with a beige
  // undertone, crisp V-joints between formwork panels, lead-plugged tie holes, restrained variation.
  // Panel-to-panel and building-scale variation is added in the shader (surface.ts → macroVariation),
  // so the texture itself stays calm and does not read as a repeating stamp.
  const { A, B } = fields();
  const PW = 1.8;
  const PH = 0.9;
  return {
    tile: [3.6, 2.7],
    normalStrength: 0.85,
    shade(s, t, x, y, o) {
      const col = Math.floor(x / PW);
      const row = Math.floor(y / PH);
      const lx = x - col * PW;
      const ly = y - row * PH;
      // very soft cloudiness: the "skin" of a well-vibrated pour
      const cloud = A.at(s, t, 3) * 0.5 + A.at(s, t, 9, 0.3, 0.7) * 0.3 + B.at(s, t, 27) * 0.2;
      const fine = B.at(s, t, 83, 0.1, 0.4) * 0.5 + grain(s * 4096, t * 4096, 3) * 0.5;
      // a faint horizontal pour line inside some panels
      const pour = (1 - smoothstep(0.0, 0.012, Math.abs(ly - PH * (0.35 + hash2(col, row, 5) * 0.3)))) * (hash2(col, row, 6) > 0.6 ? 1 : 0);
      // V-groove joints between panels (chamfered: a narrow dark line with a soft shoulder)
      const jd = Math.min(lineDist(lx, PW), lineDist(ly, PH));
      const j = joint(jd, 0.004, 0.004);
      const shoulder = 1 - smoothstep(0.004, 0.014, jd);
      // tie holes: 3 × 2 per panel, filled with lead plugs set slightly back
      let plug = 0;
      let lip = 0;
      for (let ix = 0; ix < 3; ix++)
        for (let iy = 0; iy < 2; iy++) {
          const d = Math.hypot(lx - (0.3 + ix * 0.6), ly - (0.225 + iy * 0.45));
          plug = Math.max(plug, 1 - smoothstep(0.012, 0.0145, d));
          lip = Math.max(lip, smoothstep(0.013, 0.016, d) * (1 - smoothstep(0.016, 0.024, d)));
        }
      const pore = smoothstep(0.9, 0.97, B.at(s, t, 61, 0.5, 0.5) * 0.5 + 0.5 + grain(s * 1100, t * 1100, 9) * 0.3);
      let base = 0.34 + cloud * 0.022 + fine * 0.008 - pour * 0.012;
      base *= 1 - j * 0.3 - shoulder * 0.04 - pore * 0.12;
      // lead plug: dull grey-blue, slightly metallic
      o.r = base * 1.035 * (1 - plug) + 0.16 * plug;
      o.g = base * 1.0 * (1 - plug) + 0.165 * plug;
      o.b = base * 0.94 * (1 - plug) + 0.175 * plug;
      o.rough = 0.62 + cloud * 0.05 + pore * 0.12 + j * 0.2 - lip * 0.08 + plug * -0.2;
      o.metal = plug * 0.55;
      o.h = -j * 0.004 - shoulder * 0.0012 - plug * 0.003 + lip * 0.0004 - pore * 0.0006 + fine * 0.00008;
    },
  };
}

export function concreteSmoothSpec(): SynthSpec {
  const { A, B } = fields();
  return {
    tile: [6, 6],
    normalStrength: 0.8,
    shade(s, t, x, y, o) {
      const cloud = A.at(s, t, 1, 0.5) * 0.5 + A.at(s, t, 5, 0.2, 0.9) * 0.35 + B.at(s, t, 17) * 0.15;
      const fine = grain(s * 4096, t * 4096, 5) * 0.5 + B.at(s, t, 41) * 0.5;
      const jd = Math.min(lineDist(x, 3), lineDist(y, 1.5));
      const j = joint(jd, 0.014, 0.004);
      const panel = hash2(Math.floor(x / 3), Math.floor(y / 1.5), 21) - 0.5;
      const pore = smoothstep(0.86, 0.95, B.at(s, t, 37, 0.3) * 0.5 + 0.5 + grain(s * 1300, t * 1300, 4) * 0.3);
      let base = 0.5 + cloud * 0.03 + panel * 0.02 + fine * 0.012;
      base *= 1 - j * 0.45 - pore * 0.18;
      o.r = base * 1.01;
      o.g = base * 0.995;
      o.b = base * 0.965;
      o.rough = 0.66 + cloud * 0.05 + pore * 0.1;
      o.metal = 0;
      o.h = -j * 0.012 - pore * 0.001 + fine * 0.0002;
    },
  };
}

export function travertineSpec(): SynthSpec {
  const { A, B } = fields();
  return {
    tile: [2.4, 2.4],
    normalStrength: 0.9,
    shade(s, t, x, y, o) {
      const row = Math.floor(y / 0.6);
      const off = row % 2 ? 0.6 : 0;
      const col = Math.floor((x + off) / 1.2);
      const jd = Math.min(lineDist(x + off, 1.2), lineDist(y, 0.6));
      const j = joint(jd, 0.004, 0.002);
      const slab = hash2(col, row, 31);
      // banded veining along the bed
      const band = Math.sin((t * 18 + A.at(s, t, 3, slab) * 1.6 + slab * 7) * Math.PI) * 0.5 + 0.5;
      const vein = Math.pow(band, 6);
      const pit = smoothstep(0.8, 0.9, B.at(s * 0.25, t, 29, slab, 0.2) * 0.5 + 0.5 + grain(s * 2000, t * 600, 8) * 0.3);
      const cloud = A.at(s, t, 4, slab * 3) * 0.5;
      let base = 0.56 + cloud * 0.05 + (slab - 0.5) * 0.04 - vein * 0.05 + grain(s * 4096, t * 4096, 1) * 0.015;
      base *= 1 - j * 0.4 - pit * 0.32;
      o.r = base * 1.06;
      o.g = base * 0.985;
      o.b = base * 0.86;
      o.rough = 0.52 + pit * 0.3 + vein * 0.05;
      o.metal = 0;
      o.h = -j * 0.003 - pit * 0.0025 + cloud * 0.0002;
    },
  };
}

export function basaltSpec(): SynthSpec {
  const { A, B } = fields();
  return {
    tile: [2.4, 2.4],
    normalStrength: 0.6,
    shade(s, t, x, y, o) {
      const jd = Math.min(lineDist(x, 1.2), lineDist(y, 0.6));
      const j = joint(jd, 0.003, 0.0015);
      const slab = hash2(Math.floor(x / 1.2), Math.floor(y / 0.6), 41) - 0.5;
      const speck = grain(s * 3000, t * 3000, 2);
      const cloud = A.at(s, t, 6) * 0.5 + B.at(s, t, 19) * 0.5;
      const base = (0.055 + cloud * 0.012 + slab * 0.01 + speck * 0.012) * (1 - j * 0.4);
      o.r = base;
      o.g = base * 0.99;
      o.b = base * 0.98;
      o.rough = 0.34 + cloud * 0.08 + j * 0.3;
      o.metal = 0;
      o.h = -j * 0.002;
    },
  };
}

export function pavingSpec(): SynthSpec {
  const { A, B } = fields();
  return {
    tile: [3.6, 3.6],
    normalStrength: 0.9,
    shade(s, t, x, y, o) {
      // large-format granite, stack bond 1.2 × 0.6, aligned to the 6 m module
      const jd = Math.min(lineDist(x, 1.2), lineDist(y, 0.6));
      const j = joint(jd, 0.006, 0.003);
      const slab = hash2(Math.floor(x / 1.2), Math.floor(y / 0.6), 51) - 0.5;
      const speck = grain(s * 3600, t * 3600, 6);
      const speck2 = smoothstep(0.75, 0.95, B.at(s, t, 64) * 0.5 + 0.5 + speck * 0.4);
      const cloud = A.at(s, t, 3) * 0.6 + A.at(s, t, 11, 0.4) * 0.4;
      let base = 0.235 + slab * 0.035 + cloud * 0.03 + speck * 0.04 - speck2 * 0.08;
      base *= 1 - j * 0.45;
      o.r = base * 1.02;
      o.g = base;
      o.b = base * 0.96;
      o.rough = 0.8 + cloud * 0.06 + j * 0.12;
      o.metal = 0;
      o.h = -j * 0.004 + speck * 0.0002;
    },
  };
}

export function woodSpec(): SynthSpec {
  const { A, B } = fields();
  return {
    tile: [1.2, 2.4],
    normalStrength: 0.8,
    shade(s, t, x, _y, o) {
      const W = 0.15;
      const board = Math.floor(x / W);
      const bv = hash2(board, 0, 61);
      const lx = x - board * W;
      const gap = joint(Math.min(lx, W - lx), 0.006, 0.002);
      const warp = A.at(s, t, 2, bv * 5) * 0.03;
      const g = Math.sin((lx + warp) * 260 + B.at(s * 0.2, t, 8, bv) * 3 + bv * 40);
      const grainLine = Math.pow(g * 0.5 + 0.5, 3);
      const fine = grain(s * 600, t * 4096, 12);
      let base = 0.2 + (bv - 0.5) * 0.06 - grainLine * 0.05 + fine * 0.01;
      base *= 1 - gap * 0.7;
      o.r = base * 1.35;
      o.g = base * 0.92;
      o.b = base * 0.6;
      o.rough = 0.58 + grainLine * 0.12;
      o.metal = 0;
      o.h = -gap * 0.004 - grainLine * 0.0003;
    },
  };
}

export function bronzeSpec(): SynthSpec {
  const { A, B } = fields();
  return {
    tile: [2, 2],
    normalStrength: 0.4,
    shade(s, t, _x, _y, o) {
      const brush = B.at(s * 0.05, t, 128) * 0.6 + grain(s * 64, t * 4096, 7) * 0.8;
      const patina = A.at(s, t, 3) * 0.5 + 0.5;
      const base = 0.12 + patina * 0.03 + brush * 0.012;
      o.r = base * 1.15;
      o.g = base * 0.92;
      o.b = base * 0.72;
      o.rough = 0.36 + brush * 0.06 + patina * 0.08;
      o.metal = 0.92;
      o.h = brush * 0.00008;
    },
  };
}

export function whitePanelSpec(): SynthSpec {
  const { A, B } = fields();
  return {
    tile: [3.6, 3.6],
    normalStrength: 1.0,
    shade(s, t, x, y, o) {
      const jd = Math.min(lineDist(x, 1.2), lineDist(y, 1.2));
      const j = joint(jd, 0.012, 0.003);
      const cloud = A.at(s, t, 2) * 0.5 + B.at(s, t, 9) * 0.2;
      const base = (0.8 + cloud * 0.012) * (1 - j * 0.55);
      o.r = base * 0.995;
      o.g = base * 0.99;
      o.b = base * 0.975;
      o.rough = 0.32 + cloud * 0.04 + j * 0.3;
      o.metal = 0;
      o.h = -j * 0.008;
    },
  };
}

export function grassSpec(): SynthSpec {
  const { A, B } = fields();
  return {
    tile: [6, 6],
    normalStrength: 1.2,
    shade(s, t, _x, _y, o) {
      const blade = grain(s * 4096, t * 4096, 14) + grain(s * 2048, t * 2048, 15) * 0.6;
      const patch = A.at(s, t, 2) * 0.6 + B.at(s, t, 7) * 0.4;
      const dry = smoothstep(0.1, 0.7, A.at(s, t, 4, 0.5, 0.5));
      const base = 0.09 + patch * 0.025 + blade * 0.03;
      o.r = base * (0.62 + dry * 0.5);
      o.g = base * 1.05;
      o.b = base * (0.38 + dry * 0.12);
      o.rough = 0.9;
      o.metal = 0;
      o.h = blade * 0.004;
    },
  };
}

export function gravelSpec(): SynthSpec {
  const { A, B } = fields();
  return {
    tile: [3, 3],
    normalStrength: 0.55,
    shade(s, t, _x, _y, o) {
      // decomposed granite: low-contrast fines with a few larger stones; kept soft so it
      // reads as one surface at a distance rather than shimmering at grazing angles
      const c1 = B.at(s, t, 19) * 0.5 + 0.5;
      const c2 = B.at(s, t, 31, 0.33) * 0.5 + 0.5;
      const stone = smoothstep(0.62, 0.9, Math.max(c1, c2));
      const tone = A.at(s, t, 13, 0.71) * 0.6 + B.at(s, t, 7, 0.19) * 0.4;
      const cloud = A.at(s, t, 3);
      const base = 0.37 + tone * 0.035 + stone * 0.035 + cloud * 0.03;
      o.r = base * 1.04;
      o.g = base;
      o.b = base * 0.92;
      o.rough = 0.9;
      o.metal = 0;
      o.h = stone * 0.006;
    },
  };
}

// ---------------------------------------------------------------- facades
export type FacadeKind = 'curtain' | 'bronze' | 'grid' | 'punched' | 'residential' | 'javits';

interface WindowLight {
  lit: number;
  r: number;
  g: number;
  b: number;
  person: number;
  blind: number;
}

function windowLight(bay: number, floor: number, seed: number): WindowLight {
  const h = hash2(bay, floor, seed);
  const zone = hash2(Math.floor(bay / 3), floor, seed + 1); // neighbouring bays share tenancy
  // every pane carries an interior layer; level and colour temperature are assigned per room in the
  // shader (materials/surface.ts → interiorDepth), so the pattern never repeats with the texture tile
  const lit = 0.75 + h * 0.15 + zone * 0.1;
  return {
    lit,
    r: 1.0,
    g: 0.93,
    b: 0.86,
    person: hash2(bay, floor, seed + 3) < 0.16 ? hash2(bay, floor, seed + 4) : -1,
    blind: hash2(bay, floor, seed + 5),
  };
}

/** a standing figure silhouette within a window, in window-local metres (x from centre, y up) */
function personMask(x: number, y: number, pos: number): number {
  const px = (pos - 0.5) * 0.8;
  const dx = x - px;
  const head = 1 - smoothstep(0.1, 0.12, Math.hypot(dx, y - 1.62));
  const body = 1 - smoothstep(0.0, 0.02, Math.max(Math.abs(dx) - 0.19 + (y - 0.6) * 0.04, y - 1.45, -y + 0.0));
  return Math.max(head, body);
}

export function facadeSpec(kind: FacadeKind, seed = 1): SynthSpec {
  const { A } = fields();
  const cfg = {
    curtain: { bay: 1.5, floor: 4.2, bays: 8, floors: 6, sill: 0.9, frame: 0.05, mull: [0.62, 0.63, 0.64], glass: [0.035, 0.045, 0.055] },
    bronze: { bay: 1.2, floor: 4.2, bays: 8, floors: 6, sill: 0.6, frame: 0.09, mull: [0.11, 0.085, 0.065], glass: [0.03, 0.03, 0.032] },
    grid: { bay: 3, floor: 3.6, bays: 4, floors: 4, sill: 0.75, frame: 0.42, mull: [0.8, 0.8, 0.79], glass: [0.03, 0.036, 0.04] },
    punched: { bay: 3, floor: 3.6, bays: 4, floors: 4, sill: 1.0, frame: 0.9, mull: [0.5, 0.49, 0.47], glass: [0.03, 0.033, 0.036] },
    residential: { bay: 3, floor: 3.6, bays: 4, floors: 4, sill: 0.35, frame: 0.12, mull: [0.82, 0.82, 0.8], glass: [0.04, 0.045, 0.05] },
    // unitized curtain wall after the Javits expansion: 1.5 m units, three lites per 4.5 m storey, teal-grey glass
    javits: { bay: 1.5, floor: 4.5, bays: 8, floors: 4, sill: 0.0, frame: 0.035, mull: [0.56, 0.58, 0.59], glass: [0.028, 0.05, 0.055] },
  }[kind];
  const tile: [number, number] = [cfg.bay * cfg.bays, cfg.floor * cfg.floors];
  return {
    tile,
    normalStrength: 1,
    emissive: true,
    shade(s, t, x, y, o) {
      const bay = Math.floor(x / cfg.bay);
      const floor = Math.floor(y / cfg.floor);
      const lx = x - bay * cfg.bay;
      // DataTextures are not flipped: t (and y) increase upward, matching world-space UVs.
      const fy = y - floor * cfg.floor; // height above the floor slab
      const W = windowLight(bay, floor, seed);
      const cloud = A.at(s, t, 2) * 0.5;

      let isGlass = 0;
      let frameOut = 0;
      let wx = 0;
      if (kind === 'curtain' || kind === 'bronze' || kind === 'javits') {
        const mullD = Math.min(lx, cfg.bay - lx);
        const mull = joint(mullD, cfg.frame, 0.008);
        const spandrel = fy < cfg.sill ? 1 : 0;
        const transom =
          kind === 'javits'
            ? Math.max(joint(Math.min(fy, cfg.floor - fy), 0.06, 0.006), joint(Math.abs(fy - 1.5), 0.03, 0.005), joint(Math.abs(fy - 3.0), 0.03, 0.005))
            : joint(Math.abs(fy - cfg.sill), 0.05, 0.006);
        isGlass = (1 - mull) * (1 - transom);
        frameOut = Math.max(mull, transom);
        wx = lx - cfg.bay / 2;
        if (spandrel && isGlass > 0) isGlass *= kind === 'curtain' ? 0.35 : 0.25; // fritted spandrel
        // per-pane slight tilt for broken reflections
        const tilt = (hash2(bay, floor, seed + 9) - 0.5) * 0.004;
        const g = cfg.glass;
        const blindDown = W.blind > 0.7 ? smoothstep(cfg.floor - 0.2 - (W.blind - 0.7) * 6, cfg.floor - 0.18 - (W.blind - 0.7) * 6, fy) : 0;
        const glassTone = spandrel ? 0.05 : 0;
        o.r = g[0] + glassTone + blindDown * 0.09;
        o.g = g[1] + glassTone + blindDown * 0.088;
        o.b = g[2] + glassTone + blindDown * 0.085;
        o.rough = 0.04 + Math.abs(tilt) * 4;
        o.metal = 0;
        o.h = (lx - cfg.bay / 2) * tilt + (fy - cfg.floor / 2) * tilt * 0.6;
        if (frameOut > 0) {
          const m = cfg.mull;
          o.r = o.r * (1 - frameOut) + m[0] * frameOut;
          o.g = o.g * (1 - frameOut) + m[1] * frameOut;
          o.b = o.b * (1 - frameOut) + m[2] * frameOut;
          o.rough = o.rough * (1 - frameOut) + (kind === 'bronze' ? 0.4 : 0.32) * frameOut;
          o.metal = frameOut * (kind === 'bronze' ? 0.85 : 0.7);
          o.h += frameOut * (kind === 'bronze' ? 0.08 : 0.03);
        }
        // night interiors
        if (!spandrel && isGlass > 0.5 && W.lit > 0) {
          const ceiling = 0.55 + 0.45 * smoothstep(0.6, cfg.floor - 0.3, fy);
          let e = W.lit * ceiling * (1 - blindDown * 0.6);
          if (W.person >= 0) e *= 1 - personMask(wx / (cfg.bay / 1.2), fy - 0.02, W.person) * 0.85;
          o.er = W.r * e;
          o.eg = W.g * e;
          o.eb = W.b * e;
        }
        return;
      }

      // solid facades with openings (grid, punched, residential)
      const wallTone = kind === 'grid' ? 0.8 : kind === 'punched' ? 0.46 : 0.8;
      const openW = kind === 'grid' ? cfg.bay - cfg.frame : kind === 'punched' ? 1.4 : cfg.bay - cfg.frame;
      const openH = kind === 'grid' ? cfg.floor - 0.9 : kind === 'punched' ? 2.3 : cfg.floor - 0.75;
      const ox = (cfg.bay - openW) / 2;
      const oy0 = kind === 'residential' ? 0.12 : cfg.sill;
      const inX = lx > ox && lx < ox + openW;
      const inY = fy > oy0 && fy < oy0 + openH;
      const edge = Math.min(lx - ox, ox + openW - lx, fy - oy0, oy0 + openH - fy);
      const open = inX && inY ? smoothstep(0, 0.012, edge) : 0;
      const reveal = inX && inY ? 1 - smoothstep(0.0, 0.12, edge) : 0; // shadowed reveal inside opening
      const panelJ = kind === 'grid' ? joint(Math.min(lineDist(x, 1.0), lineDist(y, 1.2)), 0.008, 0.002) : 0;
      const slab = kind === 'residential' ? joint(Math.abs(fy - 0.06), 0.24, 0.01) : 0;
      let base = wallTone + cloud * 0.02 - panelJ * 0.25 * wallTone;
      if (kind === 'punched') base = 0.42 + cloud * 0.05 + (hash2(bay, floor, 77) - 0.5) * 0.02;
      // mullion in opening
      const mullion = open > 0 ? joint(Math.abs(lx - cfg.bay / 2), 0.05, 0.005) : 0;
      const g = cfg.glass;
      const glassMix = open * (1 - mullion);
      const blindDown = W.blind > 0.75 ? smoothstep(oy0 + openH - 0.15 - (W.blind - 0.75) * 6, oy0 + openH - 0.13 - (W.blind - 0.75) * 6, fy) : 0;
      o.r = base * (1 - open) + (g[0] + blindDown * 0.1) * glassMix + 0.12 * mullion * open;
      o.g = base * (1 - open) * 0.995 + (g[1] + blindDown * 0.1) * glassMix + 0.12 * mullion * open;
      o.b = base * (1 - open) * (kind === 'punched' ? 0.95 : 0.985) + (g[2] + blindDown * 0.1) * glassMix + 0.12 * mullion * open;
      o.r -= reveal * 0.15 * (1 - open);
      if (slab > 0) {
        o.r = o.r * (1 - slab) + 0.84 * slab;
        o.g = o.g * (1 - slab) + 0.84 * slab;
        o.b = o.b * (1 - slab) + 0.82 * slab;
      }
      o.rough = open > 0.5 ? 0.05 : kind === 'grid' ? 0.34 : 0.72;
      o.metal = 0;
      o.h = -open * (kind === 'punched' ? 0.3 : 0.2) - panelJ * 0.006 + slab * 0.15 + mullion * 0.05;
      if (glassMix > 0.5 && W.lit > 0) {
        const ceiling = 0.5 + 0.5 * smoothstep(oy0, oy0 + openH, fy);
        let e = W.lit * ceiling * (1 - blindDown * 0.6) * (kind === 'residential' ? 0.9 : 0.8);
        if (W.person >= 0) e *= 1 - personMask((lx - cfg.bay / 2) / (openW / 1.2), fy - oy0 - 0.05, W.person) * 0.85;
        o.er = W.r * e;
        o.eg = W.g * e * 0.98;
        o.eb = W.b * e * 0.95;
      }
    },
  };
}

/** Normal map for water ripples (Water.js samples it at several scales). */
export function waterNormalsSpec(): SynthSpec {
  const { A, B } = fields();
  return {
    tile: [1, 1],
    normalStrength: 1,
    shade(s, t, _x, _y, o) {
      o.r = o.g = o.b = 0.5;
      o.rough = 0;
      o.metal = 0;
      o.h = A.at(s, t, 8) * 0.012 + B.at(s, t, 16, 0.3) * 0.008 + A.at(s, t, 32, 0.7) * 0.003;
    },
  };
}
