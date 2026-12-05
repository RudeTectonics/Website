import { BufferAttribute, BufferGeometry } from 'three';
import { Builder } from '../kit';
import type { GenResult, GenContext } from '../registry';

type Pt = [number, number];

/** Rounded-square plan section (counter-clockwise), n points. */
function roundedSquare(w: number, d: number, r: number, n = 72): Pt[] {
  const pts: Pt[] = [];
  const per = n / 4;
  const corners: Pt[] = [
    [w / 2 - r, d / 2 - r],
    [-w / 2 + r, d / 2 - r],
    [-w / 2 + r, -d / 2 + r],
    [w / 2 - r, -d / 2 + r],
  ];
  for (let c = 0; c < 4; c++) {
    for (let i = 0; i < per; i++) {
      const a = (c * Math.PI) / 2 + (i / (per - 1)) * (Math.PI / 2);
      pts.push([corners[c][0] + Math.cos(a) * r, corners[c][1] + Math.sin(a) * r]);
    }
  }
  return pts;
}

/**
 * Loft a closed section through a list of rings. Each ring: transform fn applied to the base
 * section at height y. UV: u = perimeter metres, v = height metres.
 */
function loft(section: Pt[], rings: Array<{ y: number; rot: number; scale: number; offset?: number }>): BufferGeometry {
  const n = section.length;
  const pos: number[] = [];
  const uv: number[] = [];
  const idx: number[] = [];
  const ringPts = rings.map((r) => {
    const c = Math.cos(r.rot);
    const s = Math.sin(r.rot);
    return section.map(([x, z]) => {
      // offset along the outward direction (approx radial for convex sections)
      const len = Math.hypot(x, z) || 1;
      const o = r.offset ?? 0;
      const sx = (x + (x / len) * o) * r.scale;
      const sz = (z + (z / len) * o) * r.scale;
      return [sx * c - sz * s, sx * s + sz * c] as Pt;
    });
  });
  for (let k = 0; k < rings.length; k++) {
    const pts = ringPts[k];
    let acc = 0;
    for (let i = 0; i <= n; i++) {
      const p = pts[i % n];
      if (i > 0) {
        const q = pts[i - 1];
        acc += Math.hypot(p[0] - q[0], p[1] - q[1]);
      }
      pos.push(p[0], rings[k].y, p[1]);
      uv.push(acc, rings[k].y);
    }
  }
  const row = n + 1;
  for (let k = 0; k < rings.length - 1; k++)
    for (let i = 0; i < n; i++) {
      const a = k * row + i;
      const b = a + 1;
      const c = a + row;
      const d = c + 1;
      idx.push(a, c, b, b, c, d);
    }
  const g = new BufferGeometry();
  g.setAttribute('position', new BufferAttribute(new Float32Array(pos), 3));
  g.setAttribute('uv', new BufferAttribute(new Float32Array(uv), 2));
  g.setIndex(idx);
  g.computeVertexNormals();
  return g;
}

/** Horizontal cap (fan) for a transformed section at height y, facing up (or down). */
function cap(section: Pt[], y: number, rot: number, scale: number, up = true): BufferGeometry {
  const c = Math.cos(rot);
  const s = Math.sin(rot);
  const pos: number[] = [0, y, 0];
  for (const [x, z] of section) pos.push((x * c - z * s) * scale, y, (x * s + z * c) * scale);
  const idx: number[] = [];
  const n = section.length;
  for (let i = 0; i < n; i++) {
    const a = 1 + i;
    const b = 1 + ((i + 1) % n);
    if (up) idx.push(0, b, a);
    else idx.push(0, a, b);
  }
  const g = new BufferGeometry();
  g.setAttribute('position', new BufferAttribute(new Float32Array(pos), 3));
  g.setIndex(idx);
  g.computeVertexNormals();
  return g;
}

/**
 * Twisting tower — organic geometry. Floor plates rotate a fraction of a degree each level,
 * so the tower turns slowly against the sky; projecting slab edges draw the twist.
 */
export function towerTwist(ctx: GenContext): GenResult {
  const b = new Builder(ctx.lib);
  const W = Number(ctx.params.width ?? 30);
  const H = Math.min(ctx.parcel.maxHeight, Number(ctx.params.height ?? 210));
  const twist = Number(ctx.params.twist ?? 90) * (Math.PI / 180);
  const FH = 4.2;
  const floors = Math.floor(H / FH);
  const sec = roundedSquare(W, W, W * 0.28);
  const lobbyFloors = 3;
  const taper = (k: number) => 1 - 0.12 * Math.pow(k / floors, 1.6);
  const rot = (k: number) => twist * (k / floors);

  // lobby: recessed glass, the tower lands lightly
  b.add('glassClear', loft(sec, [
    { y: 0, rot: 0, scale: 0.72 },
    { y: lobbyFloors * FH, rot: rot(lobbyFloors) * 0, scale: 0.72 },
  ]), {}, 'keep');
  // curtain wall skin
  const rings = [];
  for (let k = lobbyFloors; k <= floors; k++) rings.push({ y: k * FH, rot: rot(k), scale: taper(k) });
  b.add('glassCurtain', loft(sec, rings), {}, 'keep');
  // slab edges every floor (projecting 0.35 m), every 6th floor a deeper band
  for (let k = lobbyFloors; k <= floors; k++) {
    const deep = k % 6 === 0;
    const t = deep ? 0.9 : 0.42;
    const o = deep ? 0.75 : 0.35;
    const y = k * FH - t;
    const band = loft(sec, [
      { y, rot: rot(k), scale: taper(k), offset: o },
      { y: y + t, rot: rot(k), scale: taper(k), offset: o },
    ]);
    b.add('whitePanel', band, {}, 'world');
    b.add('whitePanel', cap(sec.map(([x, z]) => {
      const l = Math.hypot(x, z);
      return [x + (x / l) * o, z + (z / l) * o] as Pt;
    }), y, rot(k), taper(k), false), {}, 'world');
  }
  // crown: open frame with a lantern
  const top = floors * FH;
  b.add('whitePanel', cap(sec, top, rot(floors), taper(floors), true), {}, 'world');
  const crown = loft(sec, [
    { y: top, rot: rot(floors), scale: taper(floors) * 0.98, offset: 0.2 },
    { y: top + 9, rot: rot(floors) + 0.04, scale: taper(floors) * 0.98, offset: 0.2 },
  ]);
  b.add('whitePanel', crown, {}, 'world');
  b.add('lightWarm', loft(sec, [
    { y: top + 0.6, rot: rot(floors), scale: taper(floors) * 0.9 },
    { y: top + 1.0, rot: rot(floors), scale: taper(floors) * 0.9 },
  ]), {}, 'keep');
  // plinth plaza
  b.box('travertine', ctx.footprint.width, 0.3, ctx.footprint.depth);
  return { group: b.build('tower-twist'), height: top + 9 };
}

/** Stacked tower — volumes stacked and shifted, each a neighbourhood in the sky with terraces. */
export function towerStacked(ctx: GenContext): GenResult {
  const b = new Builder(ctx.lib);
  const blocks = Number(ctx.params.blocks ?? 6);
  let y = 0;
  const trees: NonNullable<GenResult['trees']> = [];
  // podium
  b.box('glassClear', 26, 8.4, 20);
  b.box('whitePanel', 30, 0.9, 24, { y: 8.4 });
  y = 9.3;
  for (let i = 0; i < blocks; i++) {
    const h = 25.2 + (i % 2) * 8.4;
    const w = 30 - (i % 3) * 2;
    const d = 20 + ((i + 1) % 2) * 4;
    const ox = Math.sin(i * 1.7) * 3.6;
    const oz = Math.cos(i * 1.3) * 3.0;
    const r = (i % 2 ? 1 : -1) * 0.12 * (1 + (i % 3) * 0.4);
    b.box(i % 2 ? 'glassCurtain' : 'glassBronze', w, h, d, { x: ox, y, z: oz, rotY: r });
    // slab frame: thick white edges top and bottom of each volume
    b.box('whitePanel', w + 0.8, 0.9, d + 0.8, { x: ox, y: y + h, z: oz, rotY: r });
    // terrace trees on the exposed roof of the volume below
    trees.push([ox + Math.cos(r) * (w / 2 - 3), y + h + 0.9, oz + 2, 0.55, 'canopy']);
    y += h + 0.9;
  }
  b.box('whitePanel', 12, 6, 12, { y });
  return { group: b.build('tower-stacked'), height: y + 6, trees };
}

/** White grid tower — a Meier-informed slab: pure white, gridded, with a curved stair drum and brise-soleil. */
export function towerGrid(ctx: GenContext): GenResult {
  const b = new Builder(ctx.lib);
  const H = Math.min(ctx.parcel.maxHeight, Number(ctx.params.height ?? 160));
  const W = 34;
  const D = 16;
  // pilotis base
  for (let i = -2; i <= 2; i++) for (const zz of [-5, 5]) b.cylinder('whitePanel', 0.6, 10.8, { x: i * 7.2, z: zz }, 24);
  b.box('glassClear', W - 8, 10.8, D - 6, {});
  const y0 = 10.8;
  b.box('facadeGrid', W, H - y0, D, { y: y0 });
  // solid end walls
  b.box('whitePanel', 0.6, H - y0, D + 0.6, { x: -W / 2 - 0.3, y: y0 });
  b.box('whitePanel', 0.6, H - y0, D + 0.6, { x: W / 2 + 0.3, y: y0 });
  // brise-soleil grid in front of the principal facade, over the middle third
  const fz = D / 2 + 1.8;
  for (let yy = y0 + 18; yy < H - 20; yy += 3.6) b.box('whitePanel', W * 0.66, 0.18, 1.2, { y: yy, z: fz });
  b.row('whitePanel', 12, (W * 0.66) / 11, 0.18, H - y0 - 38, 1.2, { y: y0 + 18, z: fz });
  // curved stair drum
  b.cylinder('whitePanel', 4.2, H + 6, { x: W / 2 + 4, z: -1 }, 48);
  b.row('glassClear', 1, 1, 1.2, H - 8, 0.4, { x: W / 2 + 4, y: 4, z: 3.9 });
  // roof pergola
  b.box('whitePanel', W + 1, 0.4, D + 1, { y: H + 5.6 });
  b.row('whitePanel', 6, W / 5, 0.4, 5.6, 0.4, { y: H, z: D / 2 + 0.3 });
  b.row('whitePanel', 6, W / 5, 0.4, 5.6, 0.4, { y: H, z: -D / 2 - 0.3 });
  b.box('travertine', ctx.footprint.width, 0.3, ctx.footprint.depth);
  return { group: b.build('tower-grid'), height: H + 6 };
}

/** Bronze fin tower — dark, tapering in three setbacks; vertical fins give depth and shadow. */
export function towerFins(ctx: GenContext): GenResult {
  const b = new Builder(ctx.lib);
  const H = Math.min(ctx.parcel.maxHeight, Number(ctx.params.height ?? 230));
  const tiers = [
    { w: 30, h: H * 0.48 },
    { w: 25.2, h: H * 0.3 },
    { w: 19.2, h: H * 0.22 },
  ];
  let y = 0;
  b.box('glassClear', 22, 12.6, 22);
  b.box('bronze', 30.6, 0.6, 30.6, { y: 12.6 });
  y = 13.2;
  for (const t of tiers) {
    const h = t.h - (y === 13.2 ? 13.2 : 0);
    b.box('glassBronze', t.w, h, t.w, { y });
    const fins = Math.round(t.w / 1.2) - 1;
    for (const side of [-1, 1]) {
      const off = side * (t.w / 2 + 0.3);
      b.row('bronze', fins, 1.2, 0.08, h, 0.6, { z: off, y, axis: 'x' }); // north & south faces
      b.row('bronze', fins, 1.2, 0.6, h, 0.08, { x: off, y, axis: 'z' }); // east & west faces
    }
    b.box('bronze', t.w + 1.4, 1.2, t.w + 1.4, { y: y + h - 1.2 });
    y += h;
  }
  // lantern crown
  b.box('glassClear', 12, 8, 12, { y });
  b.box('lightWarm', 11.6, 0.3, 11.6, { y: y + 0.2 });
  b.box('bronze', 13.2, 1.2, 13.2, { y: y + 8 });
  b.cylinder('bronze', 0.35, 24, { y: y + 9.2 }, 12, 0.08);
  b.box('travertine', ctx.footprint.width, 0.3, ctx.footprint.depth);
  return { group: b.build('tower-fins'), height: y + 33 };
}

/** Sky-garden tower — concrete; every eleventh floor is carved out as a double-height garden. */
export function towerSkyGarden(ctx: GenContext): GenResult {
  const b = new Builder(ctx.lib);
  const H = Math.min(ctx.parcel.maxHeight, Number(ctx.params.height ?? 190));
  const W = 28.8;
  const FH = 3.6;
  const trees: NonNullable<GenResult['trees']> = [];
  let y = 0;
  b.box('glassClear', W - 6, 10.8, W - 6);
  for (const sx of [-1, 1]) for (const sz of [-1, 1]) b.box('concreteSmooth', 3, 10.8, 3, { x: sx * (W / 2 - 1.5), z: sz * (W / 2 - 1.5) });
  y = 10.8;
  let seg = 0;
  while (y < H - 20) {
    const h = FH * 11;
    b.box('facadePunched', W, Math.min(h, H - y), W, { y });
    y += Math.min(h, H - y);
    if (y >= H - 20) break;
    // garden void: corner columns, a recessed glass core, a slab, trees
    const gv = FH * 2;
    for (const sx of [-1, 1]) for (const sz of [-1, 1]) b.box('concreteSmooth', 2.4, gv, 2.4, { x: sx * (W / 2 - 1.2), y, z: sz * (W / 2 - 1.2) });
    b.box('glassClear', 12, gv, 12, { y });
    b.box('grass', W - 1.2, 0.4, W - 1.2, { y });
    for (let i = 0; i < 4; i++) {
      const a = (i / 4) * Math.PI * 2 + seg;
      trees.push([Math.cos(a) * 9, y + 0.4, Math.sin(a) * 9, 0.6, 'canopy']);
    }
    y += gv;
    b.box('concreteSmooth', W + 0.6, 0.9, W + 0.6, { y: y - 0.9 });
    seg++;
  }
  b.box('concreteSmooth', W + 1.2, 2.4, W + 1.2, { y });
  b.box('travertine', ctx.footprint.width, 0.3, ctx.footprint.depth);
  return { group: b.build('tower-skygarden'), height: y + 2.4, trees };
}

/** Background urban fabric — refined but quiet, so the project buildings lead. */
export function urbanBlock(ctx: GenContext): GenResult {
  const b = new Builder(ctx.lib);
  const w = ctx.footprint.width;
  const d = ctx.footprint.depth;
  const h = Number(ctx.params.height ?? 60);
  const facade = (ctx.params.facade as 'glassCurtain' | 'glassBronze' | 'facadePunched' | 'facadeGrid' | 'facadeResidential') ?? 'glassCurtain';
  const setback = Number(ctx.params.setback ?? 0);
  b.box('glassClear', w - 2, 6, d - 2);
  b.box(facade, w, h * (setback ? 0.7 : 1) - 6, d, { y: 6 });
  if (setback) b.box(facade, w - setback * 2, h * 0.3, d - setback * 2, { y: h * 0.7 });
  b.box(facade === 'facadeGrid' || facade === 'facadeResidential' ? 'whitePanel' : 'concreteSmooth', w - setback * 2 + 0.4, 1.2, d - setback * 2 + 0.4, { y: h });
  return { group: b.build('urban-block', { cast: true }), height: h + 1.2 };
}
