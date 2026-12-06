import { Group, PlaneGeometry } from 'three';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import { Builder } from '../architecture/kit';
import type { MaterialLibrary } from '../materials/library';
import { COURT, RESERVED_SITES, parcel, type Parcel } from '../city/masterplan';
import { mulberry32 } from '../core/math';
import { MUSEUM } from '../architecture/generators/museum';

/**
 * DISTRICT A — THE PROJECTS BOULEVARD (Phase 1.2).
 *
 * A boulevard of open sky: no building within 78 m of the axis, the professional projects set back behind
 * gardens and water. In section, from the axis outward:
 *   0–10 m   promenade (exposed-aggregate concrete), benches facing the water
 *   12–22 m  reflecting canals with granite copings, broken by three cross plazas
 *   24–30 m  tree rows (jacaranda) in gravel
 *   30–38 m  walks
 *   38–78 m  gardens: lawns, planting, sculpture, groves; the forecourts of the projects
 * Cross plazas: the Javits forecourt (z −224…−290) and two plazas held for future projects.
 *
 * This module builds the ground plan and returns the positions of everything placed on it (trees, plants,
 * lights, benches, water), so vegetation, lights and water are made by their own systems.
 */

export interface Planting {
  kind: 'tree' | 'shrub' | 'grass' | 'rock' | 'olive';
  x: number;
  z: number;
  y: number;
  s: number;
  rot: number;
}

export const BLVD = {
  z0: -58,
  z1: -884,
  prom: 10,
  canal: [12, 22] as const,
  trees: 27,
  walk: [30, 38] as const,
  edge: 78,
  plazas: [
    [-224, -292],
    [-526, -594],
    [-726, -794],
  ] as Array<[number, number]>,
};

/** canal water rectangles [x0, z0, x1, z1] (world), both sides */
export function canalRects(): Array<[number, number, number, number]> {
  const out: Array<[number, number, number, number]> = [];
  let z = BLVD.z0 - 30;
  const stops = [...BLVD.plazas, [BLVD.z1 + 24, BLVD.z1]] as Array<[number, number]>;
  for (const [pa, pb] of stops) {
    if (z - pa > 20) for (const s of [-1, 1]) out.push([s < 0 ? -BLVD.canal[1] : BLVD.canal[0], z, s < 0 ? -BLVD.canal[0] : BLVD.canal[1], pa]);
    z = pb;
  }
  return out;
}

export class Boulevard {
  readonly group = new Group();
  readonly plantings: Planting[] = [];
  readonly lights: Array<[number, number, number?]> = [];
  readonly water: Array<[number, number, number, number]> = [];

  constructor(private lib: MaterialLibrary) {
    this.group.name = 'boulevard';
  }

  build(): void {
    const b = new Builder(this.lib);
    const rnd = mulberry32(1202);
    const T = 0.06; // finish thickness above the ground (y = 0)
    const { z0, z1, prom, canal, edge, plazas } = BLVD;
    const plant = (kind: Planting['kind'], x: number, z: number, s = 1, y = 0) => this.plantings.push({ kind, x, z, y, s, rot: rnd() * Math.PI * 2 });
    const inPlaza = (z: number, pad = 0) => plazas.some(([a, c]) => z <= a + pad && z >= c - pad);

    // ---------------------------------------------------------------- ground surfaces
    // base field of the whole boulevard: crushed-stone garden ground, then finishes over it
    b.span('gravel', -edge - 40, -0.4, z0 + 4, edge + 40, 0.02, z1 - 10);
    // promenade
    b.span('paving', -prom, 0, z0 + 4, prom, T, z1);
    // canals: granite copings and dark basins; the water surface is a separate reflective object
    this.water.push(...canalRects());
    for (const [x0, za, x1, zb] of this.water) {
      b.span('basalt', x0 - 0.5, 0, za, x0, 0.32, zb);
      b.span('basalt', x1, 0, za, x1 + 0.5, 0.32, zb);
      b.span('basalt', x0 - 0.5, 0, za + 0.5, x1 + 0.5, 0.32, za);
      b.span('basalt', x0 - 0.5, 0, zb, x1 + 0.5, 0.32, zb - 0.5);
    }
    // plazas: full-width travertine fields
    for (const [a, c] of plazas) b.span('travertine', -edge, 0, a, edge, T, c);
    // walks and the paving between promenade and canal
    for (const s of [-1, 1]) {
      const [w0, w1] = BLVD.walk;
      b.span('paving', s * w0, 0, z0 + 4, s * w1, T, z1);
      b.span('paving', s * prom, 0, z0 + 4, s * (canal[0] - 0.5), T, z1);
      b.span('paving', s * (canal[1] + 0.5), 0, z0 + 4, s * 24, T, z1);
    }
    // gardens: lawn panels between the walks and the frontage, interrupted by plazas
    let zz = z0 - 6;
    for (const [a, c] of [...plazas, [z1, z1]] as Array<[number, number]>) {
      if (zz - a > 16)
        for (const s of [-1, 1]) {
          const xa = s * (BLVD.walk[1] + 2);
          const xb = s * (edge - 4);
          b.span('grass', Math.min(xa, xb), 0, zz - 3, Math.max(xa, xb), 0.1, a + 3);
        }
      zz = c;
    }
    // the head of the boulevard at the foot of the Meridian stair
    b.span('travertine', -edge, 0, COURT.stairFoot + 4, edge, T, z0 + 4);
    // museum forecourt and causeway (the museum keeps its Phase 1 plan)
    b.span('travertine', -110, 0, z1, 110, T, -906);
    b.span('travertine', -110, 0, -906, -96.6, T, -1094);
    b.span('travertine', 96.6, 0, -906, 110, T, -1094);
    b.span('travertine', -110, 0, -1086.6, 110, T, MUSEUM.front);
    b.span('basalt', -96.6, 0, -905.4, 96.6, 0.2, -906);
    b.span('basalt', -96.6, 0, -1086, 96.6, 0.2, -1086.6);
    b.span('basalt', -96.6, 0, -906, -96, 0.2, -1086);
    b.span('basalt', 96, 0, -906, 96.6, 0.2, -1086);
    b.span('basalt', -2.1, 0, -906, 2.1, 0.16, -1086);
    this.water.push([-96, -906, -2.1, -1086], [2.1, -906, 96, -1086]);
    // the junction to Hillside Drive
    b.span('paving', edge - 4, 0, -462, 230, T, -478);

    // ---------------------------------------------------------------- reserved sites and the Javits forecourt
    for (const p of RESERVED_SITES) this.reservedSite(b, p, plant, rnd);
    this.javitsForecourt(b, plant);

    // ---------------------------------------------------------------- benches facing the water
    for (let z = z0 - 40; z > z1 + 20; z -= 34) {
      if (inPlaza(z, 8)) continue;
      for (const s of [-1, 1]) b.span('travertine', s * 8.6, 0, z + 1.6, s * 9.4, 0.46, z - 1.6);
    }

    // ---------------------------------------------------------------- sculpture in the gardens (abstract, original)
    const stele = (x: number, z: number, h: number, rot: number) => b.box('bronze', 0.5, h, 2.2, { x, y: 0.1, z, rotY: rot });
    const block = (x: number, z: number, w: number, h: number, rot: number) => b.box('concreteSmooth', w, h, w, { x, y: 0.1, z, rotY: rot });
    stele(-52, -150, 6.5, 0.2);
    stele(-49, -156, 4.2, 0.35);
    block(56, -180, 3.2, 3.2, 0.5);
    block(61, -186, 1.8, 1.8, 0.1);
    stele(52, -420, 7.4, -0.3);
    block(-58, -660, 4.2, 2.2, 0.7);
    stele(-60, -836, 5.6, 0.1);
    b.cylinder('basalt', 1.6, 0.5, { x: 54, y: 0.1, z: -838 }, 32);

    // ---------------------------------------------------------------- trees, plantings, lights
    for (let z = z0 - 10; z > z1 + 6; z -= 12) {
      if (inPlaza(z, 4)) continue;
      for (const s of [-1, 1]) plant('tree', s * BLVD.trees + (rnd() - 0.5) * 0.6, z + (rnd() - 0.5) * 1.2, 0.92 + rnd() * 0.16);
    }
    // gardens: groves near the frontage, drifts of grasses and shrubs, a few boulders; never on axis views
    zz = z0 - 6;
    for (const [a, c] of [...plazas, [z1, z1]] as Array<[number, number]>) {
      const len = zz - a;
      if (len > 30)
        for (const s of [-1, 1]) {
          // grove: loose clusters near the frontage
          for (let k = 0; k < len / 18; k++) {
            const cz = zz - 10 - rnd() * (len - 20);
            const cx = s * (58 + rnd() * 16);
            const n = 2 + Math.floor(rnd() * 3);
            for (let q = 0; q < n; q++) plant('tree', cx + (rnd() - 0.5) * 9, cz + (rnd() - 0.5) * 9, 0.8 + rnd() * 0.5);
          }
          // drifts of grasses along the walk, shrubs behind
          for (let z = zz - 4; z > a + 4; z -= 1.7) {
            if (rnd() < 0.82) plant('grass', s * (40.5 + rnd() * 3.5), z + (rnd() - 0.5) * 1.2, 0.8 + rnd() * 0.5);
            if (rnd() < 0.35) plant('shrub', s * (45 + rnd() * 6), z + (rnd() - 0.5) * 1.6, 0.8 + rnd() * 0.4);
          }
          for (let k = 0; k < len / 60; k++) plant('rock', s * (46 + rnd() * 20), zz - rnd() * len, 0.6 + rnd() * 0.9);
        }
      zz = c;
    }
    // lamp posts along the promenade edges and the walks
    for (let z = z0 - 14; z > z1; z -= 26) {
      this.lights.push([-prom + 0.6, z, Math.PI / 2], [prom - 0.6, z, -Math.PI / 2]);
      if (!inPlaza(z)) this.lights.push([-BLVD.walk[1] + 0.4, z - 13, Math.PI / 2], [BLVD.walk[1] - 0.4, z - 13, -Math.PI / 2]);
    }
    for (let x = -100; x <= 100; x += 25) this.lights.push([x, -899, Math.PI]);
    for (let x = edge + 6; x < 226; x += 24) this.lights.push([x, -460, Math.PI]);

    this.group.add(this.offset(b.build('boulevard-ground', { cast: false, receive: true })));
  }

  /** a site held for a future project: a level lawn on a low granite plinth, edged with bollard lights */
  private reservedSite(b: Builder, p: Parcel, plant: (k: Planting['kind'], x: number, z: number, s?: number) => void, rnd: () => number): void {
    const w = p.w;
    const d = p.d;
    const x0 = p.x - w / 2;
    const x1 = p.x + w / 2;
    const za = p.z + d / 2;
    const zb = p.z - d / 2;
    b.span('basalt', x0, 0, za, x1, 0.35, zb);
    b.span('grass', x0 + 1.2, 0.35, za - 1.2, x1 - 1.2, 0.42, zb + 1.2);
    // a few trees at the back edge, so the site reads as a garden room, not a vacancy
    const back = p.x > 0 ? x1 - 6 : x0 + 6;
    for (let z = za - 8; z > zb + 6; z -= 14) plant('tree', back + (rnd() - 0.5) * 3, z, 0.9 + rnd() * 0.3);
    for (const z of [za - 1, zb + 1]) for (const x of [x0 + 1, x1 - 1]) b.box('steelDark', 0.22, 0.9, 0.22, { x, y: 0.35, z });
  }

  /** the forecourt in front of the Javits entrance pavilion (the south end of its frontage) */
  private javitsForecourt(b: Builder, plant: (k: Planting['kind'], x: number, z: number, s?: number) => void): void {
    const p = parcel('PRJ-W1');
    const front = p.x + p.w / 2; // façade line (x = −78)
    b.span('travertine', front - 2, 0, -222, -24, 0.065, -294);
    // planted strip with trees along the rest of the frontage, leaving the entrance open
    for (let z = -300; z > p.z - p.d / 2 + 6; z -= 11) plant('tree', front + 8, z, 1.0);
    for (let z = -298; z > p.z - p.d / 2 + 4; z -= 1.8) plant('grass', front + 4 + (z % 3), z, 0.9);
  }

  /** builder output sits on y = 0; nothing to do but name it */
  private offset(g: Group): Group {
    g.position.y = 0;
    return g;
  }
}

/** One merged plane geometry per set of water rectangles (world coordinates, lying flat). */
export function waterGeometry(rects: Array<[number, number, number, number]>) {
  const geos = rects.map(([x0, z0, x1, z1]) => {
    const p = new PlaneGeometry(Math.abs(x1 - x0), Math.abs(z1 - z0));
    p.translate((x0 + x1) / 2, -(z0 + z1) / 2, 0);
    return p;
  });
  return mergeGeometries(geos)!;
}

