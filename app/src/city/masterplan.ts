/**
 * THE MASTER PLAN — the urban framework of PARALLAX (DESIGN_BIBLE II.2–II.3).
 *
 * World: metres, −Z = True North, +X = East. The boulevard runs due north on x = 0.
 * New neighbourhoods are added by declaring a route and parcels here; nothing else in
 * the scene code needs to change.
 */

export type ChapterId = 'meridian' | 'threshold' | 'skyline' | 'arcade' | 'forum' | 'garden' | 'museum' | 'residential';
export type RouteId = 'boulevard' | 'residential';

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
  /** polyline control points [x, z]; eye height is applied by the rig */
  points: Array<[number, number]>;
  gaze: GazeKey[];
  /** for side streets: the boulevard distance of the junction */
  junction?: { route: RouteId; s: number };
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

export const BOULEVARD_START_Z = -8;
export const MUSEUM_FRONT_Z = -1090;

export const ROUTES: Record<RouteId, RouteDef> = {
  boulevard: {
    id: 'boulevard',
    name: 'The Boulevard',
    points: [
      [0, BOULEVARD_START_Z],
      [0, -1070],
    ],
    gaze: [
      { s: 0, yaw: 0, pitch: 0.02 },
      { s: 36, yaw: 0, pitch: 0.04 },
      { s: 62, yaw: 0.05, pitch: 0.2 }, // the Threshold: the eye rises with the monoliths
      { s: 84, yaw: -0.04, pitch: 0.16 },
      { s: 104, yaw: 0, pitch: 0.06 }, // release
      { s: 150, yaw: 0.2, pitch: 0.16 },
      { s: 215, yaw: -0.22, pitch: 0.14 },
      { s: 290, yaw: 0.18, pitch: 0.12 },
      { s: 360, yaw: 0, pitch: 0.03 },
      { s: 420, yaw: -0.25, pitch: 0.02 }, // the Residential Lane opens to the east
      { s: 460, yaw: 0, pitch: 0.03 },
      { s: 548, yaw: 0, pitch: 0.24 }, // beneath the canopy
      { s: 590, yaw: 0.28, pitch: 0.06 },
      { s: 650, yaw: -0.2, pitch: 0.05 },
      { s: 720, yaw: 0, pitch: 0.02 },
      { s: 800, yaw: 0, pitch: 0.03 },
      { s: 900, yaw: 0, pitch: 0.05 },
      { s: 1000, yaw: 0, pitch: 0.12 },
      { s: 1062, yaw: 0, pitch: 0.3 },
    ],
  },
  residential: {
    id: 'residential',
    name: 'Residential Lane',
    points: [
      [22, -430],
      [286, -430],
    ],
    junction: { route: 'boulevard', s: 422 },
    gaze: [
      { s: 0, yaw: 0, pitch: 0.02 },
      { s: 56, yaw: 0.3, pitch: 0.03 },
      { s: 100, yaw: -0.3, pitch: 0.03 },
      { s: 150, yaw: 0.3, pitch: 0.03 },
      { s: 190, yaw: -0.3, pitch: 0.03 },
      { s: 250, yaw: 0, pitch: 0.01 },
    ],
  },
};

/** boulevard distance s ↔ world z */
export const zAt = (s: number): number => BOULEVARD_START_Z - s;
export const sAtZ = (z: number): number => BOULEVARD_START_Z - z;

export const CHAPTERS: Chapter[] = [
  { id: 'meridian', name: 'Meridian', intent: 'The datum. A wall aligned with True North measures the day.', route: 'boulevard', from: 0, to: 44 },
  { id: 'threshold', name: 'Threshold', intent: 'Compression. Two monoliths hold the sky to a single strip.', route: 'boulevard', from: 44, to: 92 },
  { id: 'skyline', name: 'Skyline', intent: 'Release. Water, light and the vertical city.', route: 'boulevard', from: 92, to: 332 },
  { id: 'arcade', name: 'Arcade', intent: 'Commerce and dwelling beneath measured colonnades.', route: 'boulevard', from: 332, to: 522 },
  { id: 'forum', name: 'Forum', intent: 'The civic room: institutions, sculpture, experiment.', route: 'boulevard', from: 522, to: 722 },
  { id: 'garden', name: 'Garden', intent: 'Compression in green. The light turns gold.', route: 'boulevard', from: 722, to: 882 },
  { id: 'museum', name: 'Museum', intent: 'Culmination. Night, water, and the house of art.', route: 'boulevard', from: 882, to: 1062 },
  { id: 'residential', name: 'Residential Lane', intent: 'Houses at human scale, gardens and walls.', route: 'residential', from: 0, to: 264 },
];

export function chapterAt(route: RouteId, s: number): Chapter {
  const list = CHAPTERS.filter((c) => c.route === route);
  return list.find((c) => s >= c.from && s < c.to) ?? (s < list[0].from ? list[0] : list[list.length - 1]);
}

// ------------------------------------------------------------------ parcels
const westParcel = (id: string, chapter: ChapterId, z: number, w: number, d: number, maxHeight: number, front: number): Parcel => ({
  id,
  route: 'boulevard',
  chapter,
  x: -(front + w / 2),
  z,
  w,
  d,
  maxHeight,
  rotY: EAST_FACING,
  sign: [-(front - 5), z + d / 2 - 3],
});
const eastParcel = (id: string, chapter: ChapterId, z: number, w: number, d: number, maxHeight: number, front: number): Parcel => ({
  id,
  route: 'boulevard',
  chapter,
  x: front + w / 2,
  z,
  w,
  d,
  maxHeight,
  rotY: WEST_FACING,
  sign: [front - 5, z + d / 2 - 3],
});
const laneParcel = (id: string, x: number, north: boolean): Parcel => ({
  id,
  route: 'residential',
  chapter: 'residential',
  x,
  z: north ? -430 - 30 : -430 + 30,
  w: 36,
  d: 32,
  maxHeight: 12,
  rotY: north ? 0 : Math.PI, // north side faces south (+Z) onto the lane
  sign: [x - 14, north ? -430 - 9 : -430 + 9],
});

/** Parcels are reserved slots of the plan. Project data assigns buildings to them. */
export const PARCELS: Parcel[] = [
  // Skyline — towers (setback 38 m, 90–240 m band)
  westParcel('SKY-W1', 'skyline', -132, 36, 36, 240, 38),
  eastParcel('SKY-E1', 'skyline', -168, 36, 36, 240, 38),
  westParcel('SKY-W2', 'skyline', -222, 36, 36, 240, 38),
  eastParcel('SKY-E2', 'skyline', -258, 36, 36, 240, 38),
  westParcel('SKY-W3', 'skyline', -306, 36, 36, 240, 38),
  eastParcel('SKY-E3', 'skyline', -330, 30, 30, 240, 38),
  // Arcade — mixed use (setback 30 m, 18–48 m band); the lane opens east at z = −430
  westParcel('ARC-W1', 'arcade', -384, 42, 66, 48, 30),
  westParcel('ARC-W2', 'arcade', -474, 42, 90, 48, 30),
  eastParcel('ARC-E1', 'arcade', -378, 42, 72, 48, 30),
  eastParcel('ARC-E2', 'arcade', -492, 42, 84, 48, 30),
  // Forum — cultural (12–36 m band)
  // the Javits Center expansion: 240 m deep, 156 m along the boulevard (its 11th Avenue façade)
  westParcel('FOR-JAV', 'forum', -650, 240, 156, 50, 36),
  eastParcel('FOR-E1', 'forum', -590, 72, 72, 12, 30),
  eastParcel('FOR-E2', 'forum', -690, 48, 54, 36, 30),
  // Residential Lane — houses (4–12 m band)
  laneParcel('RES-N1', 78, true),
  laneParcel('RES-S1', 124, false),
  laneParcel('RES-N2', 176, true),
  laneParcel('RES-S2', 224, false),
];

export const parcel = (id: string): Parcel => {
  const p = PARCELS.find((q) => q.id === id);
  if (!p) throw new Error(`Unknown parcel ${id}`);
  return p;
};

/** Distance along a route nearest to a world point (routes are straight segments in Phase 1). */
export function routeDistance(route: RouteId, x: number, z: number): number {
  const pts = ROUTES[route].points;
  let best = 0;
  let bestD = Infinity;
  let acc = 0;
  for (let i = 1; i < pts.length; i++) {
    const [ax, az] = pts[i - 1];
    const [bx, bz] = pts[i];
    const dx = bx - ax;
    const dz = bz - az;
    const len = Math.hypot(dx, dz);
    const t = Math.max(0, Math.min(1, ((x - ax) * dx + (z - az) * dz) / (len * len)));
    const px = ax + dx * t;
    const pz = az + dz * t;
    const d = Math.hypot(x - px, z - pz);
    if (d < bestD) {
      bestD = d;
      best = acc + t * len;
    }
    acc += len;
  }
  return best;
}
