/**
 * THE MASTER PLAN — Phase 1.2 (supersedes the Phase 1 linear boulevard; DESIGN_BIBLE Part IV).
 *
 * World: metres, −Z = True North, +X = East, +Y up. The city basin is at y = 0.
 *
 *   ARRIVAL      The Meridian Court, a travertine court between two concrete wings on a plateau (y = 8),
 *                its water channel laid on True North. Its open north edge is the first view of the city.
 *   A PROJECTS   The architect's professional projects along a generous boulevard: reflecting canals,
 *                gardens, plazas, low buildings near the entrance so the sky stays open.
 *   D MUSEUM     The culmination of the boulevard, on its own water.
 *   B DOWNTOWN   The skyline, 2–3.5 km to the north-north-west, seen over the whole journey and explorable.
 *   C RESIDENTIAL Hillside houses on the rising ground to the east (to the right of the arrival view).
 *   Mountains close the northern and eastern horizons; low hills the west and south.
 *
 * Every placement is declared here; terrain, districts, navigation and the camera read from it.
 */

export type ChapterId = 'arrival' | 'projects' | 'museum' | 'downtown' | 'residential';
export type RouteId = 'boulevard' | 'residential' | 'downtown';

export interface Chapter {
  id: ChapterId;
  name: string;
  /** one-line spatial intention (design language, not project claims) */
  intent: string;
  route: RouteId;
  /** distance range along its route (m) */
  from: number;
  to: number;
}

export interface GazeKey {
  /** distance along route (m) */
  s: number;
  yaw: number; // radians, + = left (counter-clockwise from heading)
  pitch: number; // radians, + = up
}

export interface RouteDef {
  id: RouteId;
  name: string;
  /** polyline control points [x, z, ground y]; eye height is applied by the rig */
  points: Array<[number, number, number]>;
  gaze: GazeKey[];
  /** for side streets: the boulevard distance of the junction */
  junction?: { route: RouteId; s: number };
  /** round each interior corner within this many metres of it (city streets); omit for a free-flowing road */
  corner?: number;
}

export interface Parcel {
  id: string;
  route: RouteId;
  chapter: ChapterId;
  /** centre of the buildable footprint */
  x: number;
  z: number;
  /** maximum footprint (w along x, d along z before rotation) */
  w: number;
  d: number;
  maxHeight: number;
  /** rotation so the building's principal façade (+Z local) faces its street */
  rotY: number;
  /** where the project's sign stands, at the street edge */
  sign: [number, number];
}

const EAST_FACING = Math.PI / 2; // local +Z → world +X  (west-side buildings face east onto the boulevard)
const WEST_FACING = -Math.PI / 2; // local +Z → world −X (east-side buildings face west)

// ------------------------------------------------------------------ arrival
/** The Meridian Court plateau and its descent to the boulevard. */
export const COURT = {
  y: 8,
  /** plateau extent */
  x0: -52,
  x1: 52,
  zSouth: 104,
  zNorth: -24,
  /** the grand stair runs from the plateau edge down to the boulevard */
  stairFoot: -60,
  /** the flight itself (tools/blender/meridian_court.py): 53 risers × 0.42 m treads + 2 landings of 2.4 m, from
   *  the plateau edge at zNorth down to boulevard level; a paved landing continues to stairFoot */
  stairRun: 27.06,
  /** the two wings (inner faces) and their length */
  wingInner: 21,
  wingDepth: 15,
  wingSouth: 74,
  wingNorth: -8,
  wingHeight: 11,
  /** the entrance passage through the south building */
  passageZ0: 74,
  passageZ1: 98,
  passageWidth: 3.6,
  /** the water channel on the meridian */
  channelWidth: 0.36,
} as const;

export const BOULEVARD_START_Z = COURT.passageZ1 - 4;
export const MUSEUM_FRONT_Z = -1090;

/** half-width of the open boulevard corridor (building setback line) */
export const BOULEVARD_HALF = 78;

// ------------------------------------------------------------------ districts
export const DOWNTOWN = {
  /** extent of the tower district */
  x0: -1350,
  x1: 150,
  z0: -2250,
  z1: -3450,
  /** avenues (constant x) and streets (constant z) */
  avenues: [-1210, -930, -650, -370, -90],
  streets: [-2300, -2520, -2740, -2960, -3180, -3400],
  plaza: { x: -650, z: -2410 },
} as const;

export const HILLS = {
  /** terrain starts rising east of this x */
  footX: 210,
  ridgeX: 1250,
};

export const ROUTES: Record<RouteId, RouteDef> = {
  boulevard: {
    id: 'boulevard',
    name: 'The Boulevard',
    points: [
      // in the passage (3.6 m wide) beside the spring and the meridian water, then 3.2 m west of the channel
      [-0.9, BOULEVARD_START_Z, COURT.y],
      [-0.9, COURT.passageZ0 - 1, COURT.y],
      [-3.2, COURT.passageZ0 - 16, COURT.y],
      [-3.2, COURT.zNorth + 2, COURT.y],
      // down the grand stair on its true pitch: knots at the head, 3 m in from each end and the foot, so the
      // monotone height profile is a straight line along the flight and eases only on the first and last treads
      [-2.4, COURT.zNorth, COURT.y],
      [-2.1, COURT.zNorth - 3, COURT.y * (1 - 3 / COURT.stairRun)],
      [-0.3, COURT.zNorth - COURT.stairRun + 3, COURT.y * (3 / COURT.stairRun)],
      [0, COURT.zNorth - COURT.stairRun, 0],
      [0, COURT.stairFoot, 0],
      [0, -880, 0],
      [0, -1070, 0],
    ],
    gaze: [
      { s: 0, yaw: 0, pitch: 0.06 },
      { s: 24, yaw: 0.03, pitch: 0.03 },
      { s: 70, yaw: 0, pitch: 0.0 },
      { s: 118, yaw: 0, pitch: -0.08 }, // the plateau edge: the city below
      { s: 160, yaw: 0.0, pitch: 0.02 },
      { s: 260, yaw: 0.3, pitch: 0.06 }, // the Javits Center to the west
      { s: 330, yaw: 0.36, pitch: 0.1 },
      { s: 400, yaw: 0, pitch: 0.04 },
      { s: 520, yaw: -0.4, pitch: 0.06 }, // the hills open to the east
      { s: 600, yaw: 0, pitch: 0.04 },
      { s: 720, yaw: 0.15, pitch: 0.05 },
      { s: 880, yaw: 0, pitch: 0.04 },
      { s: 1050, yaw: 0, pitch: 0.12 },
      { s: 1170, yaw: 0, pitch: 0.28 },
    ],
  },
  residential: {
    id: 'residential',
    name: 'Hillside Drive',
    points: [
      [26, -470, 0],
      [170, -470, 0],
      [300, -446, 12],
      [420, -500, 36],
      [408, -590, 44],
      [520, -652, 56],
      [650, -604, 86],
      [770, -676, 106],
      [870, -612, 128],
      [950, -690, 160],
    ],
    junction: { route: 'boulevard', s: 0 }, // set below once the boulevard length is known
    gaze: [
      { s: 0, yaw: 0, pitch: 0.04 },
      { s: 150, yaw: 0.2, pitch: 0.06 },
      { s: 300, yaw: 0.6, pitch: -0.02 },
      { s: 420, yaw: 0.9, pitch: -0.05 }, // over the shoulder: the city below
      { s: 560, yaw: -0.5, pitch: 0.0 },
      { s: 720, yaw: 0.9, pitch: -0.06 },
      { s: 900, yaw: -0.4, pitch: 0.0 },
      { s: 1040, yaw: 1.2, pitch: -0.08 },
    ],
  },
  downtown: {
    id: 'downtown',
    name: 'Downtown',
    corner: 14, // streets are 24 m wide: turn within them
    points: [
      [-650, -2330, 0],
      [-650, -2740, 0],
      [-930, -2740, 0],
      [-930, -3180, 0],
    ],
    gaze: [
      { s: 0, yaw: 0, pitch: 0.32 },
      { s: 120, yaw: 0.25, pitch: 0.28 },
      { s: 300, yaw: -0.2, pitch: 0.24 },
      { s: 420, yaw: 0.3, pitch: 0.3 },
      { s: 600, yaw: 0, pitch: 0.26 },
      { s: 850, yaw: -0.3, pitch: 0.3 },
    ],
  },
};

// ------------------------------------------------------------------ route geometry helpers
function polyLength(pts: Array<[number, number, number]>): number {
  let acc = 0;
  for (let i = 1; i < pts.length; i++) acc += Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1], pts[i][2] - pts[i - 1][2]);
  return acc;
}

/** Distance along a route nearest to a world point (x, z). */
export function routeDistance(route: RouteId, x: number, z: number): number {
  const pts = ROUTES[route].points;
  let best = 0;
  let bestD = Infinity;
  let acc = 0;
  for (let i = 1; i < pts.length; i++) {
    const [ax, az, ay] = pts[i - 1];
    const [bx, bz, by] = pts[i];
    const dx = bx - ax;
    const dz = bz - az;
    const len2 = dx * dx + dz * dz;
    const len3 = Math.hypot(dx, dz, by - ay);
    const t = len2 > 0 ? Math.max(0, Math.min(1, ((x - ax) * dx + (z - az) * dz) / len2)) : 0;
    const d = Math.hypot(x - (ax + dx * t), z - (az + dz * t));
    if (d < bestD) {
      bestD = d;
      best = acc + t * len3;
    }
    acc += len3;
  }
  return best;
}

/** boulevard distance s ↔ world z (the boulevard runs due north) */
export const sAtZ = (z: number): number => routeDistance('boulevard', 0, z);

const JUNCTION_S = sAtZ(-470);
ROUTES.residential.junction = { route: 'boulevard', s: JUNCTION_S };
export const BOULEVARD_LENGTH = polyLength(ROUTES.boulevard.points);
export const S_STAIR_FOOT = sAtZ(COURT.stairFoot);

export const CHAPTERS: Chapter[] = [
  { id: 'arrival', name: 'Meridian Court', intent: 'The datum. A court laid on True North, closed to the city until its open edge.', route: 'boulevard', from: 0, to: S_STAIR_FOOT },
  { id: 'projects', name: 'Projects', intent: 'Built work along an open boulevard of water and gardens.', route: 'boulevard', from: S_STAIR_FOOT, to: sAtZ(-860) },
  { id: 'museum', name: 'Museum', intent: 'Culmination. Water, stillness and the house of art.', route: 'boulevard', from: sAtZ(-860), to: BOULEVARD_LENGTH + 1 },
  { id: 'residential', name: 'Residential', intent: 'Houses that hold the hillside and look back at the city.', route: 'residential', from: 0, to: 2000 },
  { id: 'downtown', name: 'Downtown', intent: 'The vertical city: towers at the scale of the mountains.', route: 'downtown', from: 0, to: 2000 },
];

export function chapterAt(route: RouteId, s: number): Chapter {
  const list = CHAPTERS.filter((c) => c.route === route);
  return list.find((c) => s >= c.from && s < c.to) ?? (s < list[0].from ? list[0] : list[list.length - 1]);
}

// ------------------------------------------------------------------ parcels
const westParcel = (id: string, z: number, w: number, d: number, maxHeight: number, front: number): Parcel => ({
  id,
  route: 'boulevard',
  chapter: 'projects',
  x: -(front + w / 2),
  z,
  w,
  d,
  maxHeight,
  rotY: EAST_FACING,
  sign: [-(front - 6), z + d / 2 - 4],
});
const eastParcel = (id: string, z: number, w: number, d: number, maxHeight: number, front: number): Parcel => ({
  id,
  route: 'boulevard',
  chapter: 'projects',
  x: front + w / 2,
  z,
  w,
  d,
  maxHeight,
  rotY: WEST_FACING,
  sign: [front - 6, z + d / 2 - 4],
});

/**
 * Parcels are reserved slots of the plan. The Javits Center expansion occupies PRJ-W1 (its 11th Avenue
 * façade, 156 m, faces the boulevard). The other sites are held for the architect's remaining
 * professional projects and stay as landscaped, marked sites until each is modelled from sources.
 */
export const PARCELS: Parcel[] = [
  westParcel('PRJ-W1', -310, 240, 156, 58, BOULEVARD_HALF),
  eastParcel('PRJ-E1', -300, 120, 110, 40, BOULEVARD_HALF),
  westParcel('PRJ-W2', -560, 120, 120, 40, BOULEVARD_HALF),
  eastParcel('PRJ-E2', -590, 120, 110, 40, BOULEVARD_HALF),
  westParcel('PRJ-W3', -760, 110, 100, 40, BOULEVARD_HALF),
  eastParcel('PRJ-E3', -760, 110, 100, 40, BOULEVARD_HALF),
];

/** Sites held for future professional projects (all parcels except the Javits Center's). */
export const RESERVED_SITES = PARCELS.filter((p) => p.id !== 'PRJ-W1');

export const parcel = (id: string): Parcel => {
  const p = PARCELS.find((q) => q.id === id);
  if (!p) throw new Error(`Unknown parcel ${id}`);
  return p;
};

// ------------------------------------------------------------------ hillside house slots
/**
 * Where houses stand along Hillside Drive: distance along the road (m) and the design placed there.
 * Each house is sited just below the road on its downhill side, its entry at road level
 * (world/Hillside.ts); the terrain takes the shape the house was designed for.
 */
export const HOUSE_SLOTS: Array<{ id: string; asset: string; s: number }> = [
  { id: 'house-1', asset: 'H1', s: 250 },
  { id: 'house-2', asset: 'H3', s: 370 },
  { id: 'house-3', asset: 'H2', s: 500 },
  { id: 'house-4', asset: 'H5', s: 640 },
  { id: 'house-5', asset: 'H4', s: 780 },
  { id: 'house-6', asset: 'H6', s: 930 },
];
