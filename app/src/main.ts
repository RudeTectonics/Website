import '@fontsource/jost/300.css';
import '@fontsource/jost/400.css';
import '@fontsource/cormorant-garamond/300-italic.css';
import '@fontsource/cormorant-garamond/400-italic.css';
import './ui/styles.css';
import { Experience } from './core/Experience';
import { detectTier, type QualityTier } from './config/quality';
import { DEBUG } from './config/experience';
import { Shell } from './ui/Shell';

/**
 * PARALLAX — boot.
 * Capability check → fonts → the city (or the accessible text edition when 3D is unavailable).
 */
async function boot(): Promise<void> {
  const canvas = document.getElementById('scene') as HTMLCanvasElement;
  const probe = document.createElement('canvas').getContext('webgl2');
  if (!probe) return fallback('This device or browser cannot display the three-dimensional city. Here is its text edition.');

  let pref: QualityTier | 'auto' = 'auto';
  try {
    pref = (localStorage.getItem('parallax.quality') as QualityTier | 'auto' | null) ?? 'auto';
  } catch {
    /* storage unavailable */
  }
  const tier: QualityTier = DEBUG.quality ?? (pref !== 'auto' ? pref : detectTier(probe));
  probe.getExtension('WEBGL_lose_context')?.loseContext();

  // signage and the sundial are engraved with the typeface: load it first (never block for long)
  await Promise.race([
    Promise.all([document.fonts.load('300 46px Jost'), document.fonts.load('400 20px Jost'), document.fonts.load('italic 300 20px "Cormorant Garamond"')]),
    new Promise((r) => setTimeout(r, 2500)),
  ]);

  try {
    const xp = new Experience(canvas, tier, pref);
    (window as unknown as { parallax: Experience }).parallax = xp;
    await xp.init();
  } catch (err) {
    console.error('[PARALLAX]', err);
    fallback('The city could not be built on this device. Here is its text edition.');
  }
}

function fallback(message: string): void {
  document.getElementById('scene')?.remove();
  const ui = document.getElementById('ui')!;
  ui.replaceChildren();
  const noop = () => {};
  const shell = new Shell({
    enter: noop, skip: noop, openProject: noop, approach: noop, travelToChapter: noop, travelToProgress: noop,
    takeLane: noop, returnToBoulevard: noop, leaveFocus: noop, toggleSound: noop, setLevel: noop, setCaptions: noop,
    setReducedMotion: noop, setQuality: noop, replayIntro: noop, overlayChanged: noop,
    getSettings: () => ({ levels: {}, captions: true, reduced: false, quality: 'auto' }),
  });
  shell.removeEntry();
  shell.openText(true);
  shell.notice(message, 0);
}

boot();
