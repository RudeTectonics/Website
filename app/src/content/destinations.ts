import { COURT, MUSEUM_FRONT_Z, sAtZ, type ChapterId, type RouteId } from '../city/masterplan';

/**
 * DESTINATION REGISTRY (Phase 1.2) — every place the interface can take the visitor.
 *
 * A destination arrives either ON A ROUTE (the visitor can walk on from there) or AT A COMPOSED VIEW (a fixed
 * viewpoint, free looking). The flight there is planned by camera/Flight.ts from wherever the visitor is,
 * clears terrain and buildings, decelerates into the arrival and can be interrupted. With reduced motion,
 * every journey is a cut through darkness.
 */
export interface Destination {
  id: string;
  /** shown in the navigation bar / index */
  label: string;
  district: ChapterId;
  /** arrival on a route: walk on from here */
  route?: { id: RouteId; s: number };
  /** or a composed view (world) */
  view?: { pos: [number, number, number]; target: [number, number, number] };
  /** what the arrival looks at, for the heading and the screen reader */
  description: string;
  /** asset groups this place needs (all are resident after load in Phase 1.2; listed for streaming later) */
  assets: string[];
  /** project to open on arrival */
  project?: string;
}

export const DESTINATIONS: Destination[] = [
  {
    id: 'projects',
    label: 'Projects',
    district: 'projects',
    route: { id: 'boulevard', s: sAtZ(-96) },
    description: 'The Projects Boulevard: reflecting canals and gardens, the Javits Center ahead on the left.',
    assets: ['boulevard', 'javits', 'vegetation'],
  },
  {
    id: 'downtown',
    label: 'Downtown',
    district: 'downtown',
    route: { id: 'downtown', s: 0 },
    description: 'Downtown at street level: the central avenue among the towers.',
    assets: ['downtown'],
  },
  {
    id: 'residential',
    label: 'Residential',
    district: 'residential',
    // arrival over the roof terraces of the second house, the city and downtown beyond (chosen by measuring which
    // route positions frame a house within the route's own gaze; PHASE_1_2_TEST_REPORT §3)
    route: { id: 'residential', s: 470 },
    description: 'Hillside Drive, among the houses on the eastern hills, the city below to the west.',
    assets: ['hillside', 'terrain'],
  },
  {
    id: 'museum',
    label: 'Museum',
    district: 'museum',
    route: { id: 'boulevard', s: sAtZ(-1000) },
    description: 'The Museum across its still water, at the end of the boulevard.',
    assets: ['museum'],
  },
  // ------------------------------------------------------------ places within the districts
  {
    id: 'court',
    label: 'Meridian Court',
    district: 'arrival',
    route: { id: 'boulevard', s: 40 },
    description: 'The Meridian Court: the water channel on True North between the concrete wings.',
    assets: ['court'],
  },
  {
    id: 'panorama',
    label: 'Hillside panorama',
    district: 'residential',
    view: { pos: [905, 168, -650], target: [-200, 40, -900] },
    description: 'From the top of Hillside Drive: the boulevard, the museum and the downtown skyline to the west.',
    assets: ['hillside', 'terrain', 'downtown'],
  },
];

/** the four districts of the navigation bar, in order */
export const DISTRICT_NAV = ['projects', 'downtown', 'residential', 'museum'] as const;

export const destinationById = (id: string) => DESTINATIONS.find((d) => d.id === id);

/** which navigation entry is "here", from the route and position */
export function districtAt(route: RouteId, s: number): (typeof DISTRICT_NAV)[number] | null {
  if (route === 'downtown') return 'downtown';
  if (route === 'residential') return s > 140 ? 'residential' : 'projects';
  if (s >= sAtZ(MUSEUM_FRONT_Z + 200)) return 'museum';
  if (s >= sAtZ(COURT.stairFoot)) return 'projects';
  return null;
}

/** the chapter a destination belongs to, for the index */
export const chapterDestination: Partial<Record<ChapterId, string>> = {
  arrival: 'court',
  projects: 'projects',
  museum: 'museum',
  downtown: 'downtown',
  residential: 'residential',
};

