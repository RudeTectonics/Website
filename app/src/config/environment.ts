/**
 * The single source of truth for PARALLAX's atmosphere (Phase 1.1, DESIGN_BIBLE §8).
 *
 * The city lives in one continuous dusk: the sun is low in the west at the Meridian Wall and has set
 * by the Museum. It never becomes full night — blue hour is the floor. Every light in the city
 * (sky, sun, image-based light, fog, interiors, street lights, bloom) is driven from the solar
 * elevation through the tables below, so the whole mood can be re-authored here without touching
 * the engine.
 */

/** Boulevard progress (0..1) → solar elevation in degrees. Equinox, Los Angeles: the sun sets due west. */
export const DUSK_JOURNEY: ReadonlyArray<readonly [number, number]> = [
  // Phase 1.2: a permanent dusk — the sun on the horizon at the court, just set along the boulevard, blue hour
  // at the museum. Downtown and the hills hold their own moments (core/Experience.ts).
  [0.0, 1.4],
  [0.3, 0.2],
  [0.6, -1.4],
  [1.0, -3.2],
]

/** Blue hour is the floor: no state of the experience goes darker than this. */
export const MIN_ELEVATION = -7.5;

/** Image-based lighting: a real sunset sky (CC0) rotated so its sun lies where the city's sun is. */
export const HDRI = {
  url: 'env/venice_sunset_1k.hdr',
  /** horizontal texture coordinate of the sun in the equirectangular image */
  sunU: 0.6,
  /** radiance clamp: the direct sun comes from the directional light, not the map */
  clamp: 16,
  credit: 'Venice Sunset by Greg Zaal, Poly Haven (CC0), via the three.js examples',
};

export interface Grade {
  /** solar elevation (degrees) */
  elev: number;
  /** atmosphere */
  fog: number;
  density: number;
  /** hemisphere bounce (sky / ground) */
  sky: number;
  ground: number;
  hemi: number;
  /** sun colour and intensity (0 once it has set) */
  sun: number;
  sunI: number;
  /** after sunset: the soft key light of the glowing western sky */
  afterglowI: number;
  exposure: number;
  /** image-based light intensity */
  env: number;
  /** blend of the authored dusk sky over the physical sky (0..1) */
  dome: number;
  /** interior and fixture lighting level (0..1) — interiors are already on at sunset */
  interiors: number;
  /** street lights, landscape lights, spots (0..1) */
  street: number;
  /** dusk sky palette */
  zenith: number;
  horizon: number;
  glow: number;
  skyGain: number;
  /** bloom */
  bloomStrength: number;
  bloomThreshold: number;
}

/** Authored grades, interpolated by solar elevation. Values above 12° exist only for ?hour debugging. */
export const GRADES: Grade[] = [
  { elev: -10, fog: 0x1e2538, density: 0.00034, sky: 0x2c3c66, ground: 0x15120f, hemi: 0.75, sun: 0x9fb4dd, sunI: 0, afterglowI: 0.12, exposure: 1.85, env: 0.48, dome: 1, interiors: 1, street: 1, zenith: 0x0d1a3c, horizon: 0x34426a, glow: 0x6a3c38, skyGain: 0.55, bloomStrength: 0.42, bloomThreshold: 1.3 },
  { elev: -7, fog: 0x262f4a, density: 0.00030, sky: 0x33436e, ground: 0x17130f, hemi: 0.72, sun: 0x9fb4dd, sunI: 0, afterglowI: 0.18, exposure: 1.75, env: 0.5, dome: 1, interiors: 1, street: 1, zenith: 0x0f2150, horizon: 0x3a4a76, glow: 0x9a5a3a, skyGain: 0.62, bloomStrength: 0.4, bloomThreshold: 1.4 },
  { elev: -3, fog: 0x3e4864, density: 0.0003, sky: 0x4a5d8e, ground: 0x201a17, hemi: 0.62, sun: 0xff8a50, sunI: 0, afterglowI: 0.3, exposure: 1.45, env: 0.55, dome: 0.98, interiors: 0.9, street: 0.95, zenith: 0x163470, horizon: 0x5f6f98, glow: 0xe08446, skyGain: 0.8, bloomStrength: 0.34, bloomThreshold: 1.7 },
  { elev: 0, fog: 0x56607c, density: 0.0003, sky: 0x5d72a4, ground: 0x2d2520, hemi: 0.55, sun: 0xff7a40, sunI: 0.35, afterglowI: 0.3, exposure: 1.2, env: 0.6, dome: 0.94, interiors: 0.72, street: 0.6, zenith: 0x1d4286, horizon: 0x8590b0, glow: 0xff9440, skyGain: 1.0, bloomStrength: 0.26, bloomThreshold: 2.4 },
  { elev: 3, fog: 0x77788a, density: 0.0003, sky: 0x8797bb, ground: 0x40332b, hemi: 0.68, sun: 0xff8a48, sunI: 1.5, afterglowI: 0, exposure: 1.2, env: 0.7, dome: 0.86, interiors: 0.42, street: 0.15, zenith: 0x2a5496, horizon: 0xa3a6bc, glow: 0xffa050, skyGain: 1.1, bloomStrength: 0.2, bloomThreshold: 3.2 },
  { elev: 6, fog: 0x9a9496, density: 0.00034, sky: 0x9aaccb, ground: 0x4b3c32, hemi: 0.7, sun: 0xffa060, sunI: 2.3, afterglowI: 0, exposure: 1.12, env: 0.72, dome: 0.7, interiors: 0.28, street: 0, zenith: 0x3a64a2, horizon: 0xbcb6be, glow: 0xffb070, skyGain: 1.2, bloomStrength: 0.18, bloomThreshold: 3.8 },
  { elev: 12, fog: 0xc9b49e, density: 0.0003, sky: 0xa9bcd8, ground: 0x5b4c40, hemi: 0.75, sun: 0xffc28a, sunI: 2.9, afterglowI: 0, exposure: 0.86, env: 0.6, dome: 0.2, interiors: 0.15, street: 0, zenith: 0x5a7fb5, horizon: 0xd8c0a8, glow: 0xffd0a0, skyGain: 1.3, bloomStrength: 0.16, bloomThreshold: 4.5 },
  { elev: 30, fog: 0xbfc8d2, density: 0.00026, sky: 0xb5c9e3, ground: 0x625548, hemi: 0.9, sun: 0xfff0dc, sunI: 3.5, afterglowI: 0, exposure: 0.54, env: 0.42, dome: 0, interiors: 0.05, street: 0, zenith: 0x6a8fc5, horizon: 0xc8d4e0, glow: 0xfff0e0, skyGain: 1.4, bloomStrength: 0.16, bloomThreshold: 5 },
  { elev: 60, fog: 0xc3cdd8, density: 0.00022, sky: 0xbcd0ea, ground: 0x675a4c, hemi: 0.95, sun: 0xfff8f0, sunI: 3.6, afterglowI: 0, exposure: 0.48, env: 0.42, dome: 0, interiors: 0.05, street: 0, zenith: 0x6a8fc5, horizon: 0xc8d4e0, glow: 0xfff0e0, skyGain: 1.4, bloomStrength: 0.16, bloomThreshold: 5 },
];

/** Atmospheric constants */
export const ATMOSPHERE = {
  /** slow drift of the high cloud field (sky units per second) */
  cloudDrift: 0.0035,
  cloudCover: 0.42,
  /** star field visibility at the floor of blue hour */
  stars: 0.28,
};
