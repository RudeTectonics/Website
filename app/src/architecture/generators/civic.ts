import { CatmullRomCurve3, ExtrudeGeometry, Shape, TubeGeometry, Vector2, Vector3 } from 'three';
import { Builder } from '../kit';
import type { GenContext, GenResult } from '../registry';

/** Mixed use: a colonnaded podium of shops beneath a residential bar with timber soffits. */
export function arcadeBlock(ctx: GenContext): GenResult {
  const b = new Builder(ctx.lib);
  const W = ctx.footprint.width; // frontage
  const D = ctx.footprint.depth;
  const H = Math.min(ctx.parcel.maxHeight, Number(ctx.params.height ?? 40));
  const front = D / 2;
  const trees: NonNullable<GenResult['trees']> = [];
  // shopfront line set back 6 m behind a travertine colonnade (6 m bays, 8.4 m high)
  b.box('glassClear', W - 1, 8.4, D - 7, { z: -3.5 });
  const bays = Math.floor(W / 6);
  b.row('travertine', bays + 1, 6, 0.9, 8.4, 0.9, { z: front - 0.45 });
  b.box('travertine', W, 1.2, 6.6, { y: 8.4, z: front - 3.3 }); // arcade beam / soffit
  b.box('wood', W - 0.6, 0.06, 6.0, { y: 8.34, z: front - 3.3 }); // timber soffit
  b.box('lightWarm', W - 2, 0.05, 0.12, { y: 8.3, z: front - 5.4 }); // linear light along the arcade
  // residential bar above, stepping back at the top
  const barD = D - 10;
  b.box('facadeResidential', W - 2, H - 9.6 - 7.2, barD, { y: 9.6, z: -2 });
  b.box('facadeResidential', W - 14, 7.2, barD - 6, { y: H - 7.2, z: -5 });
  // balcony slabs with timber undersides on the front face
  for (let y = 9.6 + 3.6; y < H - 7.2; y += 3.6) {
    b.box('whitePanel', W - 2.4, 0.22, 1.8, { y, z: -2 + barD / 2 + 0.9 });
    b.box('wood', W - 2.6, 0.02, 1.7, { y: y - 0.02, z: -2 + barD / 2 + 0.9 });
  }
  b.box('whitePanel', W - 2, 0.8, barD, { y: H - 7.2, z: -2 });
  // roof garden on the setback terrace
  b.box('grass', W - 4, 0.3, 5, { y: H - 6.4, z: -2 + barD / 2 - 3 });
  for (let i = 0; i < 4; i++) trees.push([-W / 2 + 6 + i * ((W - 12) / 3), H - 6.1, -2 + barD / 2 - 3, 0.45, 'canopy']);
  return { group: b.build('arcade-block'), height: H, trees };
}

/** Terraced mixed use: floors step back as they rise; every terrace is planted. */
export function terraceBlock(ctx: GenContext): GenResult {
  const b = new Builder(ctx.lib);
  const W = ctx.footprint.width;
  const D = ctx.footprint.depth;
  const H = Math.min(ctx.parcel.maxHeight, Number(ctx.params.height ?? 44));
  const trees: NonNullable<GenResult['trees']> = [];
  b.box('glassClear', W - 2, 7.2, D - 8, { z: -2 });
  b.box('concreteSmooth', W, 1.2, D - 4, { y: 7.2, z: -2 });
  let y = 8.4;
  let depth = D - 6;
  let z = -3;
  let step = 0;
  while (y < H - 1) {
    const h = 7.2;
    b.box('facadeGrid', W - 4, h, depth, { y, z });
    b.box('concreteSmooth', W - 3.4, 0.9, depth + 0.6, { y: y + h, z });
    // planted terrace edge on the front
    b.box('grass', W - 4.4, 0.5, 2.4, { y: y + h + 0.9, z: z + depth / 2 - 1.5 });
    if (step % 2 === 0) for (let i = 0; i < 3; i++) trees.push([-W / 2 + 8 + i * ((W - 16) / 2), y + h + 1.4, z + depth / 2 - 1.5, 0.38, 'canopy']);
    y += h + 0.9;
    depth -= 6;
    z -= 3;
    step++;
    if (depth < 12) break;
  }
  return { group: b.build('terrace-block'), height: y, trees };
}

/** Cultural hall: a monumental concrete room on a plinth; a long eye-level window; north-light roof monitors. */
export function culturalHall(ctx: GenContext): GenResult {
  const b = new Builder(ctx.lib);
  const W = Math.min(ctx.footprint.width, 90);
  const D = Math.min(ctx.footprint.depth, 60);
  const H = 24;
  const P = 1.8; // plinth
  b.box('travertine', W + 12, P, D + 10);
  // grand stair across the front
  for (let i = 0; i < 6; i++) b.box('travertine', 42, P - i * 0.3, 0.45, { z: D / 2 + 5 + 0.45 * (6 - i) - 0.2 });
  // the room
  b.box('concreteBoard', W, H - 3.6, D, { y: P + 3.6 });
  // a long eye-level slot window wrapping the base
  b.box('glassClear', W - 0.6, 3.6, D - 0.6, { y: P });
  b.row('concreteBoard', 8, W / 7, 1.2, 3.6, 1.2, { y: P, z: D / 2 - 0.6 });
  // monumental cantilevered canopy over the entrance
  b.box('concreteSmooth', 30, 0.9, 16, { y: P + 9, z: D / 2 + 8 });
  b.box('lightWarm', 26, 0.04, 12, { y: P + 8.96, z: D / 2 + 8 });
  // north-light monitors on the roof (they face −Z local)
  for (let i = 0; i < 6; i++) {
    const zz = -D / 2 + 6 + i * ((D - 12) / 5);
    b.box('concreteSmooth', W - 12, 3.6, 3, { y: P + H, z: zz });
    b.box('glassClear', W - 12.4, 3.0, 0.3, { y: P + H + 0.3, z: zz - 1.6 });
  }
  return { group: b.build('cultural-hall'), height: P + H + 3.6 };
}

/** Drum pavilion: a concrete drum carved by tall openings; an oculus at the centre of the roof. */
export function drumPavilion(ctx: GenContext): GenResult {
  const b = new Builder(ctx.lib);
  const R = Number(ctx.params.radius ?? 17);
  const H = 21;
  const segs = 72;
  const openEvery = 9;
  const t = 1.2;
  const segW = ((2 * Math.PI * R) / segs) * 1.02;
  b.cylinder('travertine', R + 6, 0.6, {}, 96);
  for (let i = 0; i < segs; i++) {
    const a = (i / segs) * Math.PI * 2;
    const x = Math.cos(a) * R;
    const z = Math.sin(a) * R;
    const rot = -a + Math.PI / 2;
    const opening = i % openEvery === 0 || i % openEvery === 1;
    if (opening) {
      b.box('concreteBoard', segW, H - 14.4, t, { x, y: 14.4, z, rotY: rot });
      b.box('glassClear', segW, 14.4 - 0.6, 0.1, { x: Math.cos(a) * (R - 0.8), y: 0.6, z: Math.sin(a) * (R - 0.8), rotY: rot });
    } else b.box('concreteBoard', segW, H - 0.6, t, { x, y: 0.6, z, rotY: rot });
  }
  // roof disc with oculus ring
  b.add('concreteSmooth', ringGeometry(R + 0.6, 3.6, 1.2), { y: H });
  b.cylinder('lightWarm', 3.4, 0.1, { y: H - 0.1 }, 48);
  return { group: b.build('drum-pavilion'), height: H + 1.2 };
}

/** Flat annulus extruded (roof with oculus). */
function ringGeometry(rOuter: number, rInner: number, h: number) {
  const segs = 96;
  const shape: Array<[number, number]> = [];
  const hole: Array<[number, number]> = [];
  for (let i = 0; i < segs; i++) {
    const a = (i / segs) * Math.PI * 2;
    shape.push([Math.cos(a) * rOuter, Math.sin(a) * rOuter]);
    hole.push([Math.cos(-a) * rInner, Math.sin(-a) * rInner]);
  }
  return extrudePlan(shape, h, [hole]);
}

function extrudePlan(plan: Array<[number, number]>, h: number, holes: Array<Array<[number, number]>> = []) {
  const s = new Shape(plan.map(([x, z]) => new Vector2(x, -z)));
  for (const hl of holes) s.holes.push(new Shape(hl.map(([x, z]) => new Vector2(x, -z))));
  const g = new ExtrudeGeometry(s, { depth: h, bevelEnabled: false, curveSegments: 4 });
  g.rotateX(-Math.PI / 2);
  return g;
}

/** Ribbed canopy over the boulevard — organic white ribs leaning in alternation like a spine. */
export function canopy(ctx: GenContext): GenResult {
  const b = new Builder(ctx.lib);
  const span = Number(ctx.params.span ?? 44);
  const ribs = Number(ctx.params.ribs ?? 13);
  const rise = 17;
  const pitch = 6;
  for (let i = 0; i < ribs; i++) {
    const z = (i - (ribs - 1) / 2) * pitch;
    const lean = Math.sin(i * 0.9) * 0.22;
    const pts: Vector3[] = [];
    for (let k = 0; k <= 24; k++) {
      const u = k / 24;
      const x = (u - 0.5) * span;
      const y = rise * (1 - Math.pow(2 * u - 1, 2)) * (1 - 0.15 * Math.pow(2 * u - 1, 4));
      pts.push(new Vector3(x, y, z + y * Math.sin(lean) * 0.4));
    }
    const curve = new CatmullRomCurve3(pts);
    const g = new TubeGeometry(curve, 64, 0.32 + 0.12 * Math.abs(Math.cos(i * 0.9)), 10, false);
    b.add('whitePanel', g, {}, 'keep');
  }
  // spine
  const spine = new TubeGeometry(
    new CatmullRomCurve3([new Vector3(0, rise * 0.995, (-(ribs - 1) / 2) * pitch - 3), new Vector3(0, rise * 0.995, ((ribs - 1) / 2) * pitch + 3)]),
    8,
    0.5,
    12,
    false,
  );
  b.add('whitePanel', spine, {}, 'keep');
  // foot plinths
  for (let i = 0; i < ribs; i++) {
    const z = (i - (ribs - 1) / 2) * pitch;
    b.box('travertine', 1.2, 0.5, 1.2, { x: -span / 2, z });
    b.box('travertine', 1.2, 0.5, 1.2, { x: span / 2, z });
  }
  return { group: b.build('canopy'), height: rise };
}

/** Sculpture field — fifteen identical concrete boxes, each divided differently: repetition and variation. */
export function sculptureField(ctx: GenContext): GenResult {
  const b = new Builder(ctx.lib);
  const cols = 5;
  const rows = 3;
  const bw = 2.5;
  const bh = 2.5;
  const bl = 5;
  const t = 0.25;
  b.box('grass', ctx.footprint.width - 6, 0.05, ctx.footprint.depth - 6);
  for (let r = 0; r < rows; r++)
    for (let c = 0; c < cols; c++) {
      const x = (c - (cols - 1) / 2) * 11;
      const z = (r - (rows - 1) / 2) * 15;
      const v = (r * cols + c) % 5;
      // the open box: two side walls, a roof, a floor
      b.box('concreteSmooth', t, bh, bl, { x: x - bw / 2 + t / 2, z, y: 0.05 });
      b.box('concreteSmooth', t, bh, bl, { x: x + bw / 2 - t / 2, z, y: 0.05 });
      b.box('concreteSmooth', bw, t, bl, { x, y: bh - t + 0.05, z });
      b.box('concreteSmooth', bw, t, bl, { x, y: 0.05, z });
      if (v === 1) b.box('concreteSmooth', bw - 2 * t, bh - 2 * t, t, { x, y: t + 0.05, z }); // closed centre
      if (v === 2) b.box('concreteSmooth', bw - 2 * t, t, bl, { x, y: bh / 2, z }); // horizontal shelf
      if (v === 3) b.box('concreteSmooth', bw - 2 * t, bh - 2 * t, t, { x, y: t + 0.05, z: z - bl / 2 + t / 2 }); // closed end
      if (v === 4) b.box('concreteSmooth', t, bh - 2 * t, bl, { x, y: t + 0.05, z }); // vertical divider
    }
  return { group: b.build('sculpture-field'), height: bh };
}

/** Experimental pavilion — stairs on three planes of gravity inside an open frame. Perspective as material. */
export function perspectivePavilion(ctx: GenContext): GenResult {
  const b = new Builder(ctx.lib);
  const S = 24;
  b.box('travertine', S + 8, 0.4, S + 8);
  // the frame: twelve white edges of a cube
  const e = 0.7;
  for (const sx of [-1, 1])
    for (const sz of [-1, 1]) b.box('whitePanel', e, S, e, { x: (sx * S) / 2, y: 0.4, z: (sz * S) / 2 });
  for (const sy of [0.4, S + 0.4 - e]) {
    for (const sz of [-1, 1]) b.box('whitePanel', S, e, e, { y: sy, z: (sz * S) / 2 });
    for (const sx of [-1, 1]) b.box('whitePanel', e, e, S, { x: (sx * S) / 2, y: sy });
  }
  // plane 1: a floor slab at mid height with an ordinary stair rising to it
  b.box('concreteSmooth', S * 0.55, 0.5, S * 0.45, { x: -S * 0.2, y: 11.5, z: S * 0.2 });
  for (let i = 0; i < 22; i++) b.box('concreteSmooth', 2.2, 0.52, 0.53, { x: -S * 0.2, y: 0.4 + i * 0.52, z: -11 + i * 0.51 });
  // plane 2: a wall whose stair runs sideways — rise along +x, run along +y
  const wx = -S * 0.45;
  b.box('concreteSmooth', 0.5, S * 0.7, S * 0.5, { x: wx, y: 4, z: -S * 0.15 });
  for (let i = 0; i < 16; i++) {
    const w = 0.3 * (i + 1);
    b.box('concreteSmooth', w, 0.5, 2.2, { x: wx + 0.25 + w / 2, y: 6 + i * 0.5, z: -S * 0.15 - 3 });
  }
  // plane 3: a slab beneath the top of the frame, its stair hanging upside down
  const sb = S - 1.4;
  b.box('concreteSmooth', S * 0.5, 0.5, S * 0.4, { x: S * 0.18, y: sb, z: -S * 0.22 });
  for (let i = 0; i < 16; i++) {
    const h = 0.3 * (i + 1);
    b.box('concreteSmooth', 2.2, h, 0.52, { x: S * 0.18 - 3, y: sb - h, z: -S * 0.22 + 4.4 - i * 0.51 });
  }
  // an arch threshold
  b.box('whitePanel', 1.2, 6, 1.2, { x: -3, y: 0.4, z: S / 2 + 3 });
  b.box('whitePanel', 1.2, 6, 1.2, { x: 3, y: 0.4, z: S / 2 + 3 });
  b.box('whitePanel', 7.2, 1.2, 1.2, { y: 6.4, z: S / 2 + 3 });
  return { group: b.build('perspective-pavilion'), height: S + 0.4 };
}
