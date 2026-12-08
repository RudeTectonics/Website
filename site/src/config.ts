/**
 * Launch configuration. Everything here that a visitor reads is subject to the owner's launch approval.
 *
 * BRAND: PARALLAX (the owner's directive of 8 December 2026; it was RudeTectonics from 7 December); the final name is
 * confirmed at launch approval. Every visible use of the name (wordmark, page title, text version) reads BRAND.wordmark, so changing it
 * here changes the whole site. A preview can try another with ?brand=NAME (letters, digits, spaces, & and - only).
 */
const q = new URLSearchParams(location.search);
const brandParam = (q.get('brand') ?? '').replace(/[^A-Za-z0-9 &-]/g, '').slice(0, 32);

export const BRAND = {
  wordmark: brandParam || 'PARALLAX',
  /** the person whose work the portfolio shows (from the owner's own portfolio documents) */
  person: 'Gustavo Bustamante',
  domain: 'parallaxla.com',
  /** shown once, at the end of the opening flight */
  quote: 'Architecture is not meant to grab our attention but to seduce our emotions.',
};

/** Stations, in the order of the walk; `section` opens a portfolio panel when the visitor arrives there. */
export const STATIONS: { id: string; name: string; caption: string; section?: 'work' | 'art' | 'about' }[] = [
  { id: 'gateway', name: 'Arrival', caption: 'The gateway. Concrete, water and the garden beyond.' },
  { id: 'arrival', name: 'Garden', caption: 'The arrival garden. Water, stone and the city beyond.' },
  { id: 'pool', name: 'The Pool', caption: 'A reflecting pool the length of the precinct.' },
  { id: 'gallery', name: 'Gallery', caption: 'Selected Work.', section: 'work' },
  { id: 'court', name: 'Court', caption: 'A concrete room open to the sky. Art & Objects.', section: 'art' },
  { id: 'upper', name: 'Upper Room', caption: 'Above the water, facing the headland. About.', section: 'about' },
  { id: 'lantern', name: 'Lantern', caption: 'A frosted tower lit from within.' },
  { id: 'edge', name: "Water's Edge", caption: 'Looking back along the pool.' },
];

export type Tier = 'high' | 'low';
export function detectTier(): Tier {
  const t = q.get('tier');
  if (t === 'high' || t === 'low') return t;
  const coarse = matchMedia('(pointer: coarse)').matches;
  const small = Math.min(screen.width, screen.height) < 820;
  const mem = (navigator as Navigator & { deviceMemory?: number }).deviceMemory ?? 8;
  return coarse || small || mem < 4 ? 'low' : 'high';
}

export const QUERY = q;
