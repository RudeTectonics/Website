/** Site-wide constants. Changing these changes the whole city coherently. */

export const SITE = {
  name: 'PARALLAX',
  domain: 'parallaxla.com',
  philosophy: 'Architecture is not meant to grab our attention but to seduce our emotions.',
  /** Los Angeles. The sun is computed for this latitude. */
  latitudeDeg: 34.05,
  /**
   * The city always lives on the vernal equinox (day 80): the day of equal light and darkness,
   * when the sun rises due east and passes straight through the Meridian Wall's slit.
   * null = use the visitor's own date instead.
   */
  dayOfYear: 80 as number | null,
};

/** The 6 m structural module and its series — every city dimension is drawn from these. */
export const MODULE = { m: 6, series: [0.6, 1.2, 3, 6, 12, 24] } as const;

export const EYE_HEIGHT = 1.68;

/**
 * Boulevard progress (0..1) → solar phase, where 0 = sunrise, 1 = sunset, >1 = after sunset.
 * Authored so golden hour lingers and night arrives as the museum comes into view.
 */
export const SOLAR_JOURNEY: ReadonlyArray<readonly [number, number]> = [
  [0.0, 0.07],
  [0.1, 0.13],
  [0.3, 0.38],
  [0.46, 0.55],
  [0.62, 0.74],
  [0.72, 0.9],
  [0.79, 0.985],
  [0.86, 1.06],
  [0.93, 1.14],
  [1.0, 1.2],
];

export const MOVEMENT = {
  /** metres of travel per wheel "notch" (deltaY 100) */
  wheelMetres: 9,
  /** walking speed when holding a key (m/s) */
  walkSpeed: 7,
  runMultiplier: 2.6,
  /** spring smoothing time for travel — larger = more inertia */
  smoothTime: 0.9,
  maxSpeed: 26,
  lookSensitivity: 0.0032,
  maxPitch: 1.15,
  /** how fast the gaze recentres while walking (per m/s) */
  recentre: 0.12,
};

/** Opening sequence timings in seconds (narration, when supplied, may extend these). */
export const OPENING = {
  duration: 44,
};

export const DEBUG = (() => {
  const q = new URLSearchParams(location.search);
  const num = (k: string): number | null => (q.has(k) && q.get(k) !== '' && !isNaN(Number(q.get(k))) ? Number(q.get(k)) : null);
  return {
    skip: q.has('skip'),
    at: num('at'),
    hour: num('hour'),
    elev: num('elev'),
    quality: q.get('quality') as 'low' | 'medium' | 'high' | null,
    noHud: q.has('nohud'),
    stats: q.has('stats'),
    autoplay: q.has('autoplay'),
  };
})();
