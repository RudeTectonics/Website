import { BoxGeometry } from 'three';
import { Builder } from '../kit';
import type { GenContext, GenResult } from '../registry';

/**
 * JACOB K. JAVITS CONVENTION CENTER EXPANSION — approximate reconstruction (Phase 1.1 pilot).
 *
 * A visualisation for PARALLAX, not an as-built model. Sources and every approximation are recorded
 * in ARCHITECTURAL_MODELING_STANDARD.md §6 and in content/portfolio.json. Summary:
 *  - Footprint ≈ 156 m (11th Avenue frontage, local x) × 240 m (local z) — estimated from the block
 *    between W 38th and W 40th Streets and 11th and 12th Avenues (public sources). The real expansion
 *    adjoins the 1986 building; here it stands alone in a fictional city.
 *  - Heights estimated from the architect's portfolio photographs and longitudinal section
 *    (pp. 4–5): main block ≈ 40 m, glass corner volume ≈ 46 m, rooftop pavilion ≈ 6.5 m.
 *  - Elements modelled from the portfolio photographs: the glass corner volume on 11th Avenue in an
 *    exposed steel frame with a mid-height girder and a louvred crown; the silver metal-panel volume;
 *    the cantilevered entrance canopy; the full-height atrium with prefunction terraces, escalators
 *    and long-span roof trusses; truck access at grade on the north side.
 *  - From public sources: the rooftop glass pavilion (≈ 16,200 SF), the one-acre farm and the green
 *    roof terrace. Their layout here is schematic.
 *  - No Google Earth geometry or imagery was used.
 *
 * Local frame: +Z is the 11th Avenue (entrance) façade, +X is north (W 40th Street). Components are
 * built as separate groups so each can be replaced by a measured or supplied model later.
 */

const W = 156; // frontage along 11th Avenue
const D = 240; // depth
const XN = W / 2; // north face (40th St)
const XS = -W / 2;
const ZF = D / 2; // 11th Ave face
const ZB = -D / 2;
const H = 40; // main roof
const HA = 46; // atrium / corner volume
const ZI = 84; // inner wall of the atrium (face of the main block)
const AX0 = -18; // atrium south end
const CX0 = 34; // corner volume south edge
const LEVELS = [9, 18.5, 28.5]; // prefunction terraces

export function javitsExpansion(ctx: GenContext): GenResult {
  const parts = [shell(ctx), atrium(ctx), frame(ctx), roof(ctx), lighting(ctx)];
  const group = parts[0];
  for (const p of parts.slice(1)) group.add(p);
  group.name = 'javits';
  return {
    group,
    height: HA,
    trees: [
      // olive trees in planters on the roof terrace
      [-56, H + 0.6, 66, 0.7, 'olive'],
      [-40, H + 0.6, 72, 0.7, 'olive'],
      [44, H + 0.6, 66, 0.7, 'olive'],
      [60, H + 0.6, 50, 0.7, 'olive'],
    ],
  };
}

/** main block: metal-panel envelope, glazed meeting-room bands, truck access, south slab */
function shell(ctx: GenContext) {
  const b = new Builder(ctx.lib);
  // ground floor, set back under the upper envelope
  b.span('steelDark', XS + 2, 0, ZB + 2, XN - 2, 9, ZI - 2);
  // upper envelope (exhibition hall and meeting levels)
  b.span('aluminum', XS, 9, ZB, XN, H, ZI);
  // soffit over the recessed ground floor
  b.span('aluminum', XS, 8.4, ZB, XN, 9, ZI);
  // horizontal reveals in the panel system
  for (const y of [18.5, 28.5]) {
    b.span('steelDark', XS - 0.05, y - 0.25, ZB - 0.05, XN + 0.05, y + 0.25, ZI + 0.05);
  }
  // glazed bands: meeting rooms and ballroom on the long façades
  b.span('facadeJavits', XN - 0.2, 29.5, ZB + 10, XN + 0.35, 38, ZI - 6);
  b.span('facadeJavits', XS - 0.35, 29.5, ZB + 10, XS + 0.2, 38, ZI - 30);
  b.span('facadeJavits', XS - 0.35, 19.5, ZB + 40, XS + 0.2, 27.5, ZI - 30);
  // truck marshalling: openings at grade on W 40th Street
  for (let z = ZB + 20; z < ZI - 40; z += 9) b.span('basalt', XN - 2.3, 0, z, XN - 1.9, 5.2, z + 6.4);
  // ground-floor glazing along the 11th Ave return
  b.span('facadeJavits', XS + 1.6, 0, ZI - 60, XS + 2.1, 8.4, ZI - 2);
  // silver metal-panel volume south of the atrium (cores, service, stair)
  b.span('aluminum', -48, 0, ZI, AX0 - 0.4, 44, ZF - 2);
  // narrow vertical glass slots in the silver volume
  for (const x of [-40, -30]) b.span('facadeJavits', x - 0.9, 3, ZF - 2.05, x + 0.9, 41, ZF - 1.7);
  // prefunction glazing between the slab and the south corner
  b.span('aluminum', XS, 8.4, ZI, -48, H, ZF - 3.5);
  b.span('facadeJavits', XS + 0.5, 0, ZI, -48, 8.4, ZF - 4.5);
  b.span('facadeJavits', XS + 0.5, 27, ZI, -48, 35, ZF - 3.2);
  // base: stone plinth line where the building meets the pavement
  b.span('basalt', XS - 0.3, 0, ZB - 0.3, XN + 0.3, 0.45, ZB + 0.6);
  return b.build('javits-shell');
}

/** the atrium: transparent envelope, mullions, terraces, escalators, roof trusses */
function atrium(ctx: GenContext) {
  const b = new Builder(ctx.lib);
  const g = 0.05; // glass thickness
  // floor
  b.span('travertine', AX0, 0, ZI, XN, 0.08, ZF);
  // transparent envelope: 11th Ave face, 40th St face, roof
  b.span('glassTransparent', AX0, 0.08, ZF - g, XN, HA, ZF);
  b.span('glassTransparent', XN - g, 0.08, ZI, XN, HA, ZF);
  b.span('glassTransparent', AX0, HA - g, ZI, XN, HA, ZF);
  // curtain wall: vertical mullion fins (3 m) and transoms (4.5 m)
  for (let x = AX0 + 3; x < XN; x += 3) b.span('mullion', x - 0.07, 0.08, ZF - 0.5, x + 0.07, HA, ZF - g);
  for (let z = ZI + 3; z < ZF; z += 3) b.span('mullion', XN - 0.5, 0.08, z - 0.07, XN - g, HA, z + 0.07);
  for (let y = 4.5; y < HA; y += 4.5) {
    b.span('mullion', AX0, y - 0.05, ZF - 0.22, XN, y + 0.05, ZF - g);
    b.span('mullion', XN - 0.22, y - 0.05, ZI, XN - g, y + 0.05, ZF);
  }
  // inner wall of the atrium: glazed prefunction rooms and meeting levels behind
  b.span('facadeJavits', AX0, 0.08, ZI - 0.3, XN - 0.5, HA - 2, ZI + 0.05);
  // prefunction terraces stepping out into the void, with glass balustrades and lit soffits
  LEVELS.forEach((y, i) => {
    const depth = 12 - i * 2;
    const x1 = XN - 14 - i * 6;
    b.span('concreteSmooth', AX0, y - 0.6, ZI, x1, y, ZI + depth);
    b.span('whitePanel', AX0, y - 0.6, ZI + depth - 0.05, x1, y, ZI + depth + 0.05);
    b.span('glassTransparent', AX0, y, ZI + depth - 0.02, x1, y + 1.1, ZI + depth + 0.02);
    b.span('steelWhite', AX0, y + 1.1, ZI + depth - 0.04, x1, y + 1.16, ZI + depth + 0.04);
    b.span('lightWarm', AX0 + 1, y - 0.66, ZI + depth - 0.9, x1 - 1, y - 0.6, ZI + depth - 0.6);
  });
  // escalators: a pair rises from the floor to the first terrace across the void; single flights
  // climb along the terrace edges to the levels above
  {
    const rise = LEVELS[0];
    const run = rise / Math.tan((30 * Math.PI) / 180);
    const len = Math.hypot(rise, run);
    const ang = Math.atan2(rise, run);
    for (const x of [40, 41.6]) {
      const truss = new BoxGeometry(1.2, 1.1, len);
      truss.rotateX(ang);
      b.add('steelWhite', truss, { x, y: rise / 2 - 0.2, z: ZI + 12 + run / 2 });
      const rail = new BoxGeometry(0.04, 0.9, len);
      rail.rotateX(ang);
      b.add('glassTransparent', rail, { x: x + 0.62, y: rise / 2 + 0.75, z: ZI + 12 + run / 2 });
    }
  }
  for (let i = 0; i < LEVELS.length - 1; i++) {
    const y0 = LEVELS[i];
    const rise = LEVELS[i + 1] - y0;
    const run = rise / Math.tan((30 * Math.PI) / 180);
    const len = Math.hypot(rise, run);
    const ang = Math.atan2(rise, run);
    const xTop = XN - 14 - (i + 1) * 6 - 2;
    const z = ZI + (12 - (i + 1) * 2) + 1.0;
    const truss = new BoxGeometry(len, 1.1, 1.2);
    truss.rotateZ(ang);
    b.add('steelWhite', truss, { x: xTop - run / 2, y: y0 + rise / 2 - 0.2, z });
    const rail = new BoxGeometry(len, 0.9, 0.04);
    rail.rotateZ(ang);
    b.add('glassTransparent', rail, { x: xTop - run / 2, y: y0 + rise / 2 + 0.75, z: z + 0.62 });
  }
  // long-span roof trusses across the atrium (Warren trusses, 6 m on centre)
  for (let x = AX0 + 3; x < XN; x += 6) {
    const yb = HA - 3.6;
    b.span('steelWhite', x - 0.25, yb, ZI, x + 0.25, yb + 0.45, ZF); // bottom chord
    b.span('steelWhite', x - 0.25, HA - 0.6, ZI, x + 0.25, HA - 0.15, ZF); // top chord
    const n = 8;
    const p = (ZF - ZI) / n;
    for (let k = 0; k < n; k++) {
      const len = Math.hypot(p, 2.55);
      const diag = new BoxGeometry(0.22, len, 0.22);
      diag.rotateX((k % 2 ? 1 : -1) * Math.atan2(p, 2.55));
      b.add('steelWhite', diag, { x, y: yb + 0.45 + 1.275, z: ZI + p * (k + 0.5) });
    }
  }
  // skylight louvres over the corner volume
  for (let z = ZI + 1.5; z < ZF; z += 1.5) b.span('aluminum', CX0, HA + 0.1, z - 0.08, XN, HA + 1.1, z + 0.08);
  // information and registration desks at grade
  b.span('whitePanel', 40, 0.08, ZI + 4, 60, 1.1, ZI + 5.4);
  b.span('whitePanel', 0, 0.08, ZI + 3, 14, 1.1, ZI + 4.2);
  return b.build('javits-atrium', { cast: true, receive: true });
}

/** the exposed steel frame of the corner volume, the mid-height girder and the louvred crown; the canopy */
function frame(ctx: GenContext) {
  const b = new Builder(ctx.lib);
  const c = 1.1;
  // corner and intermediate columns, standing proud of the glass
  for (const x of [CX0, (CX0 + XN) / 2, XN]) b.span('steelWhite', x - c / 2, 0, ZF, x + c / 2, HA + 0.6, ZF + c);
  for (const z of [ZI + 2, (ZI + ZF) / 2]) b.span('steelWhite', XN, 0, z - c / 2, XN + c, HA + 0.6, z + c / 2);
  // mid-height girder wrapping the corner volume
  b.span('steelWhite', CX0 - 0.6, 21.6, ZF, XN + c, 23.4, ZF + c);
  b.span('steelWhite', XN, 21.6, ZI + 1.4, XN + c, 23.4, ZF + c);
  // ring beam
  b.span('steelWhite', AX0, HA - 1.2, ZF, XN + c, HA + 0.6, ZF + c);
  b.span('steelWhite', XN, HA - 1.2, ZI, XN + c, HA + 0.6, ZF + c);
  // crown: blades projecting past the ring beam over the corner volume
  for (let x = CX0 + 0.75; x < XN; x += 1.5) b.span('aluminum', x - 0.1, HA - 0.4, ZF - 2, x + 0.1, HA + 2.4, ZF + 3.6);
  for (let z = ZI + 0.75; z < ZF; z += 1.5) b.span('aluminum', XN - 2, HA - 0.4, z - 0.1, XN + 3.6, HA + 2.4, z + 0.1);
  // cantilevered entrance canopy on 11th Avenue
  b.span('steelWhite', 6, 7.4, ZF + c, XN - 4, 8.4, ZF + 13);
  b.span('aluminum', 6.2, 7.36, ZF + c, XN - 4.2, 7.4, ZF + 12.8);
  // entrance doors: dark vestibules in the glass line
  for (const x of [14, 26, 50, 62]) b.span('steelDark', x - 2.2, 0.08, ZF - 1.6, x + 2.2, 3.4, ZF - 0.05);
  return b.build('javits-frame');
}

/** roof: green roof, one-acre farm, terrace, glass pavilion */
function roof(ctx: GenContext) {
  const b = new Builder(ctx.lib);
  const y = H;
  // parapet and glass balustrade
  b.span('aluminum', XS, y, ZB, XN, y + 0.6, ZB + 0.4);
  b.span('aluminum', XS, y, ZB, XS + 0.4, y + 0.6, ZI);
  b.span('aluminum', XN - 0.4, y, ZB, XN, y + 0.6, ZI);
  b.span('glassTransparent', XS + 0.2, y + 0.6, ZB + 0.2, XN - 0.2, y + 1.7, ZB + 0.25);
  b.span('glassTransparent', XN - 0.25, y + 0.6, ZB + 0.2, XN - 0.2, y + 1.7, ZI);
  // farm: about one acre (≈ 4,050 m²) of crop rows
  const fx0 = XS + 6;
  const fx1 = XS + 70;
  const fz0 = ZB + 6;
  const fz1 = ZB + 69;
  b.span('soil', fx0, y, fz0, fx1, y + 0.35, fz1);
  for (let x = fx0 + 0.9; x < fx1 - 0.5; x += 1.8) b.span('hedge', x - 0.4, y + 0.35, fz0 + 1, x + 0.4, y + 0.75, fz1 - 1);
  // greenhouse sheds of the farm
  b.span('glassClear', fx0, y, fz1 + 2, fx0 + 20, y + 3.6, fz1 + 8);
  // green roof (sedum) over the rest of the hall
  b.span('grass', fx1 + 4, y, ZB + 6, XN - 6, y + 0.25, ZB + 110);
  b.span('grass', XS + 6, y, fz1 + 12, XS + 40, y + 0.25, ZB + 150);
  // terrace paving
  b.span('paving', XS + 1, y, ZB + 112, XN - 1, y + 0.12, ZI - 1);
  b.span('paving', XS + 42, y, fz1 + 8, XN - 1, y + 0.12, ZB + 112);
  // pavilion: glass room of about 1,500 m² beneath a floating roof plate
  const px0 = -36;
  const px1 = 28;
  const pz0 = 18;
  const pz1 = 42;
  const ph = 6.5;
  b.span('travertine', px0, y, pz0, px1, y + 0.2, pz1);
  b.span('glassTransparent', px0, y + 0.2, pz1 - 0.05, px1, y + ph, pz1);
  b.span('glassTransparent', px0, y + 0.2, pz0, px1, y + ph, pz0 + 0.05);
  b.span('glassTransparent', px0, y + 0.2, pz0, px0 + 0.05, y + ph, pz1);
  b.span('glassTransparent', px1 - 0.05, y + 0.2, pz0, px1, y + ph, pz1);
  for (let x = px0 + 4; x < px1; x += 8) for (const z of [pz0 + 0.3, pz1 - 0.3]) b.span('steelWhite', x - 0.12, y + 0.2, z - 0.12, x + 0.12, y + ph, z + 0.12);
  b.span('whitePanel', px0 - 3, y + ph, pz0 - 3, px1 + 3, y + ph + 0.7, pz1 + 3);
  for (let x = px0 + 2; x < px1 - 1; x += 4) b.span('lightWarm', x - 0.04, y + ph - 0.06, pz0 + 1, x + 0.04, y + ph, pz1 - 1);
  // planters with olive trees and benches on the terrace
  for (const [x, z] of [
    [-56, 66],
    [-40, 72],
    [44, 66],
    [60, 50],
  ])
    b.span('concreteSmooth', x - 1.6, y, z - 1.6, x + 1.6, y + 0.6, z + 1.6);
  for (const [x, z] of [
    [-48, 56],
    [52, 58],
    [-12, 60],
  ])
    b.span('wood', x - 2.4, y + 0.12, z - 0.3, x + 2.4, y + 0.55, z + 0.3);
  return b.build('javits-roof');
}

/** architectural lighting: canopy soffit, grazing lines at the steel frame, crown underside */
function lighting(ctx: GenContext) {
  const b = new Builder(ctx.lib);
  for (let x = 10; x < XN - 6; x += 4) b.span('lightWarm', x - 0.05, 7.3, ZF + 2.5, x + 0.05, 7.36, ZF + 11.5);
  b.span('lightWarm', CX0, 0.08, ZF + 1.2, XN + 1.2, 0.2, ZF + 1.4);
  b.span('lightWarm', XN + 1.2, 0.08, ZI, XN + 1.4, 0.2, ZF + 1.4);
  b.span('lightCool', CX0, HA - 1.3, ZF + 1.15, XN + 1.1, HA - 1.22, ZF + 1.25);
  b.span('lightCool', XN + 1.15, HA - 1.3, ZI, XN + 1.25, HA - 1.22, ZF + 1.1);
  return b.build('javits-lights', { cast: false, receive: false });
}
