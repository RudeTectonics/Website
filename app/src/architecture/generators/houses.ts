import { Builder } from '../kit';
import type { GenContext, GenResult } from '../registry';

/** Garden wall along the lane frontage, with an entry gap. Shared by all houses. */
function frontage(b: Builder, ctx: GenContext, mat: 'concreteBoard' | 'travertine' | 'whitePanel' | 'wood', gapX = 0) {
  const W = ctx.footprint.width;
  const D = ctx.footprint.depth;
  const z = D / 2 - 0.2;
  b.box(mat, W / 2 + gapX - 2, 1.8, 0.3, { x: -W / 4 + gapX / 2 - 1, z });
  b.box(mat, W / 2 - gapX - 2, 1.8, 0.3, { x: W / 4 + gapX / 2 + 1, z });
  b.box('gravel', W - 0.6, 0.04, D - 0.6);
}

/** Horizontal house — Wright-informed: a stone hearth anchors long cantilevered planes. */
export function houseCantilever(ctx: GenContext): GenResult {
  const b = new Builder(ctx.lib);
  frontage(b, ctx, 'travertine', 6);
  const trees: NonNullable<GenResult['trees']> = [[-12, 0, -10, 0.6, 'canopy']];
  // hearth: a vertical stone mass
  b.box('travertine', 3.6, 9.6, 4.8, { x: -3, z: -4 });
  // ground floor glass band
  b.box('glassClear', 20, 3.0, 9, { x: 1, y: 0.3, z: -3 });
  b.box('travertine', 24, 0.3, 13, { x: 1, z: -3 });
  // first roof plane cantilevers 6 m toward the lane
  b.box('whitePanel', 30, 0.45, 15, { x: 2, y: 3.3, z: -1.5 });
  b.box('wood', 29.6, 0.03, 14.6, { x: 2, y: 3.27, z: -1.5 });
  // upper volume, crossing at right angles
  b.box('glassClear', 9, 2.7, 14, { x: 6, y: 3.75, z: -4 });
  b.box('whitePanel', 13, 0.4, 21, { x: 6, y: 6.45, z: -3 });
  b.box('wood', 12.6, 0.03, 20.6, { x: 6, y: 6.42, z: -3 });
  b.box('lightWarm', 18, 0.04, 0.08, { x: 2, y: 3.26, z: 5.4 });
  return { group: b.build('house-cantilever'), height: 9.6, trees };
}

/** Courtyard house — Ando-informed: a blank concrete wall to the lane, light gathered within. */
export function houseCourtyard(ctx: GenContext): GenResult {
  const b = new Builder(ctx.lib);
  frontage(b, ctx, 'concreteBoard', 0);
  const W = 25.2;
  const D = 18;
  const H = 7.2;
  const z0 = 1;
  // two concrete boxes either side of an open court
  b.box('concreteBoard', W, H, 5.4, { z: z0 + D / 2 - 2.7 });
  b.box('concreteBoard', W, H, 5.4, { z: z0 - D / 2 + 2.7 });
  b.box('concreteBoard', 0.3, H, D, { x: -W / 2 + 0.15, z: z0 });
  // a narrow entry slit through the lane wall
  b.box('basalt', 0.9, 0.02, 3, { x: W / 2 - 3.6, z: z0 + D / 2 + 1 });
  // glazed court wall and a single tree
  b.box('glassClear', 0.12, H - 0.6, D - 11, { x: W / 2 - 0.2, y: 0.3, z: z0 });
  b.box('glassClear', W - 1, 3, 0.12, { y: 0.3, z: z0 + D / 2 - 5.5 });
  b.box('basalt', W - 0.6, 0.05, D - 10.8, { z: z0 });
  b.box('lightWarm', W - 2, 0.04, 0.06, { y: H - 0.3, z: z0 + D / 2 - 5.45 });
  return { group: b.build('house-courtyard'), height: H, trees: [[2, 0.05, z0, 0.5, 'canopy']] };
}

/** Timber house — Zumthor-informed: a long low volume of vertical boards on a concrete base. */
export function houseTimber(ctx: GenContext): GenResult {
  const b = new Builder(ctx.lib);
  frontage(b, ctx, 'wood', -4);
  b.box('concreteSmooth', 28, 0.9, 10.8, { z: -3 });
  b.box('wood', 27, 5.4, 9.6, { y: 0.9, z: -3 });
  // deep window boxes projecting from the timber skin
  for (const x of [-9, -1, 7]) {
    b.box('bronze', 3.6, 2.6, 0.9, { x, y: 2.1, z: -3 + 4.8 + 0.4 });
    b.box('glassClear', 3.2, 2.2, 0.1, { x, y: 2.3, z: -3 + 4.8 + 0.86 });
  }
  b.box('bronze', 28, 0.3, 10.4, { y: 6.3, z: -3 });
  b.box('concreteSmooth', 2.4, 8.4, 2.4, { x: 11, z: -6 });
  return { group: b.build('house-timber'), height: 8.4, trees: [[-12, 0, 6, 0.55, 'canopy'], [12, 0, 7, 0.5, 'cypress']] };
}

/** White house — Meier-informed: crisp white volumes, a grid of glass, a curved wall and a ramp. */
export function houseWhite(ctx: GenContext): GenResult {
  const b = new Builder(ctx.lib);
  frontage(b, ctx, 'whitePanel', 3);
  b.box('facadeGrid', 18, 7.2, 10, { x: -3, y: 0.3, z: -4 });
  b.box('whitePanel', 18.6, 0.5, 10.6, { x: -3, y: 7.5, z: -4 });
  b.box('glassClear', 8, 6.6, 8, { x: 8, y: 0.3, z: -4 });
  b.box('whitePanel', 0.4, 7.2, 8, { x: 12.2, y: 0.3, z: -4 });
  b.cylinder('whitePanel', 3, 8.4, { x: -13, z: -1 }, 48);
  // ramp rising along the front, white parapet
  b.box('whitePanel', 14, 0.3, 1.8, { x: -2, y: 1.6, z: 2.4 });
  b.box('whitePanel', 14, 1.0, 0.2, { x: -2, y: 1.9, z: 3.2 });
  b.row('whitePanel', 3, 6, 0.3, 1.6, 0.3, { x: -2, z: 2.4 });
  b.box('travertine', 30, 0.3, 16, { z: -3 });
  return { group: b.build('house-white'), height: 8.4, trees: [[11, 0.3, 5, 0.45, 'cypress']] };
}
