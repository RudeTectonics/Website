/**
 * THE CUBE — reserved framework for the future personalised installation (DESIGN_BIBLE §12).
 *
 * Phase 1 defines the architectural specification and the technical contract only.
 * It deliberately implements NO data collection and NO AI calls.
 *
 * Architecture (imperial dimensions as specified; metres for the engine):
 *   - exposed concrete cube, 40 ft × 40 ft × 40 ft (12.192 m), reveals across walls and ceiling
 *   - reflective water pool; a narrow pedestrian path
 *   - four underwater lights along each side of the pool (16)
 *   - an organic sculptural wooden chair; a focused overhead spotlight
 *   - ethereal jellyfish within the water
 *   - continuous ribbon of projected imagery across left, rear and right walls
 *   - an approximately three-minute emotional and philosophical experience
 *
 * Its exterior volume is already present in the city: the cube rising from the museum roof.
 */
export const CUBE_SPEC = {
  sizeM: 12.192,
  revealSpacingM: 1.524, // 5 ft — provisional, to be confirmed with the owner
  pool: { lightsPerSide: 4 },
  path: { widthM: 0.9 }, // provisional
  projection: { walls: ['left', 'rear', 'right'] as const, heightM: 3.0 }, // provisional
  durationS: 180,
} as const;

/** What a personalised session may consume — only with explicit, informed consent. */
export interface ConsentedInput {
  consentGiven: true;
  consentTimestamp: string;
  /** visitor-chosen inputs only; nothing inferred, nothing tracked */
  answers?: Record<string, string>;
  /** delete everything once the experience ends unless the visitor opts in to keep it */
  retain: false | { untilIso: string };
}

/** The installation contract: the scene module returns a timeline of media, generated server-side. */
export interface CubeExperience {
  /** a server-side function (never the client) produces this from ConsentedInput */
  ribbon: Array<{ start: number; end: number; src: string; wall: 'left' | 'rear' | 'right' | 'all' }>;
  audio?: { src: string };
  captions?: Array<{ start: number; end: number; text: string }>;
}

/** Placeholder for Phase 3/5: mounts the interior scene. */
export async function mountCube(): Promise<never> {
  throw new Error('The Cube installation is reserved for a later phase.');
}
