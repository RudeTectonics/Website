import { Builder } from '../kit';
import type { GenContext, GenResult } from '../registry';
import { MUSEUM_FRONT_Z } from '../../city/masterplan';

/**
 * THE MUSEUM — the culmination of the boulevard (DESIGN_BIBLE §11).
 *
 * A horizontal concrete monolith, 192 m long, floats above a glass base on the far side of
 * the reflecting pool. The boulevard axis continues straight through it as a 4.8 m cut of
 * light — the entrance. Behind the cut, a cube rises from the roof: the house of the
 * future 40 ft installation (DESIGN_BIBLE §12). At night the base glows, the cut is washed
 * with light, and everything is doubled in the water.
 *
 * Built in world coordinates (it owns its own precinct, not a parcel).
 */
export const MUSEUM = {
  front: MUSEUM_FRONT_Z - 4, // face of the mass
  depth: 80,
  halfWidth: 96,
  baseH: 7.2,
  massTop: 31.2,
  cut: 2.4, // half-width of the axial cut
  cube: { size: 18, z: -1136 },
};

export function buildMuseum(ctx: GenContext): GenResult {
  const b = new Builder(ctx.lib);
  const M = MUSEUM;
  const zf = M.front;
  const zb = zf - M.depth;
  const course = 6;

  // the floating mass: two wings either side of the cut, articulated by deep horizontal reveals
  for (const side of [-1, 1]) {
    const xi = side * M.cut;
    const xo = side * M.halfWidth;
    let y = M.baseH;
    while (y < M.massTop - 0.01) {
      const top = Math.min(M.massTop, y + course - 0.18);
      b.span('concreteBoard', xi, y, zf, xo, top, zb);
      if (top < M.massTop) b.span('concreteBoard', xi + side * 0.1, top, zf - 0.12, xo - side * 0.1, top + 0.18, zb + 0.12);
      y = top + 0.18;
    }
    // a single horizon window cut into each wing at the height of the far mountains
    b.span('glassClear', side * 30, 19.2, zf + 0.02, side * 78, 20.4, zf - 0.6);
    // recessed glass base, set back 7.2 m: the mass hovers
    b.span('glassClear', side * (M.cut + 4.8), 0, zf - 7.2, side * (M.halfWidth - 7.2), M.baseH, zb + 7.2);
    // massive piers within the glass base, read in silhouette
    for (let i = 1; i <= 5; i++) {
      const x = side * (M.cut + 4.8 + i * 14);
      b.span('concreteBoard', x - 1.2, 0, zf - 16, x + 1.2, M.baseH, zf - 30);
      b.span('concreteBoard', x - 1.2, 0, zb + 16, x + 1.2, M.baseH, zb + 30);
    }
    // interior light seen through the glass base at night
    b.span('interiorGlow', side * (M.cut + 5.2), M.baseH - 0.25, zf - 7.6, side * (M.halfWidth - 7.6), M.baseH - 0.15, zb + 7.6);
    // the cut continues to the ground: solid cheeks either side of the 4.8 m slot
    b.span('concreteBoard', side * M.cut, 0, zf, side * (M.cut + 4.8), M.baseH, zf - 22);
    // the cut's walls washed by light from linear grazers at their base
    b.span('lightWarm', side * (M.cut - 0.05), 0.05, zf, side * (M.cut - 0.25), 0.12, zf - 22);
  }

  // the cut: a basalt floor, a glass threshold deep inside, and the cube rising behind
  b.span('basalt', -M.cut, 0, zf + 0.2, M.cut, 0.06, zb + 30);
  b.span('glassClear', -M.cut, 0, zf - 22, M.cut, M.massTop - 6, zf - 22.15);
  b.span('interiorGlow', -M.cut + 0.2, 0.2, zf - 22.4, M.cut - 0.2, M.massTop - 6.2, zf - 22.5);
  b.span('concreteBoard', -M.cut - 0.1, M.massTop - 6, zf - 22, M.cut + 0.1, M.massTop, zb + 30); // lintel deep in the cut

  // roof slab
  b.span('concreteSmooth', -M.halfWidth, M.massTop, zf, M.halfWidth, M.massTop + 0.6, zb);

  // the cube lantern (house of the 40 ft installation): reveals at 3 m and a floating light seam
  const c = M.cube;
  const cz = c.z;
  const cy = M.massTop + 0.6;
  b.span('lightWarm', -c.size / 2 + 0.2, cy, cz + c.size / 2 - 0.2, c.size / 2 - 0.2, cy + 0.3, cz - c.size / 2 + 0.2);
  let y = cy + 0.3;
  const cubeTop = cy + c.size;
  while (y < cubeTop - 0.01) {
    const top = Math.min(cubeTop, y + 2.94);
    b.span('concreteBoard', -c.size / 2, y, cz + c.size / 2, c.size / 2, top, cz - c.size / 2);
    if (top < cubeTop) b.span('concreteBoard', -c.size / 2 + 0.06, top, cz + c.size / 2 - 0.06, c.size / 2 - 0.06, top + 0.06, cz - c.size / 2 + 0.06);
    y = top + 0.06;
  }

  // forecourt landing between the causeway and the cut
  b.span('basalt', -12, 0, zf + 6, 12, 0.05, zf + 0.2);
  return { group: b.build('museum'), height: cubeTop };
}
