import { DEBUG } from './experience';

export type QualityTier = 'low' | 'medium' | 'high';

export interface QualityProfile {
  tier: QualityTier;
  pixelRatio: number;
  shadowMap: number;
  msaa: number;
  waterReflections: boolean;
  waterResolution: number;
  bloom: boolean;
  treeDensity: number;
  /** leaf cards per tree, as a fraction of the species' full count (fewer, larger cards on slower devices) */
  leafDetail: number;
  /** radial detail of the figures */
  figureDetail: number;
  figures: number;
  textureSize: number;
  anisotropy: number;
}

export function detectTier(gl: WebGL2RenderingContext | null): QualityTier {
  if (DEBUG.quality) return DEBUG.quality;
  const mobile = /Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent) || (navigator.maxTouchPoints > 1 && innerWidth < 1100);
  const cores = navigator.hardwareConcurrency || 4;
  let renderer = '';
  if (gl) {
    const ext = gl.getExtension('WEBGL_debug_renderer_info');
    renderer = String(ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER)).toLowerCase();
  }
  if (/swiftshader|llvmpipe|software|basic render/.test(renderer)) return 'low';
  // phones: low. Since Phase 1.2, medium carries the same geometry as high (about 9 M triangles per frame on the
  // boulevard, PHASE_1_2_TEST_REPORT §4), which no phone should be given until medium is made lighter
  if (mobile) return 'low';
  if (/intel/.test(renderer) && !/arc/.test(renderer)) return 'medium';
  return cores >= 4 ? 'high' : 'medium';
}

export function profileFor(tier: QualityTier): QualityProfile {
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  switch (tier) {
    case 'low':
      return { tier, pixelRatio: Math.min(dpr, 1.25), shadowMap: 1024, msaa: 0, waterReflections: false, waterResolution: 256, bloom: true, treeDensity: 0.5, leafDetail: 0.5, figureDetail: 0.55, figures: 18, textureSize: 512, anisotropy: 2 };
    case 'medium':
      return { tier, pixelRatio: Math.min(dpr, 1.5), shadowMap: 2048, msaa: 4, waterReflections: true, waterResolution: 512, bloom: true, treeDensity: 0.8, leafDetail: 1, figureDetail: 1, figures: 34, textureSize: 1024, anisotropy: 4 };
    default:
      return { tier, pixelRatio: dpr, shadowMap: 4096, msaa: 4, waterReflections: true, waterResolution: 1024, bloom: true, treeDensity: 1, leafDetail: 1, figureDetail: 1, figures: 48, textureSize: 1024, anisotropy: 8 };
  }
}

/**
 * Adaptive resolution: watches frame time and scales the render resolution between
 * 60% and 100% of the tier's target so motion stays smooth on weaker hardware.
 */
export class AdaptiveResolution {
  scale = 1;
  private acc = 0;
  private frames = 0;
  private cooldown = 2;
  constructor(private onChange: (scale: number) => void) {}

  sample(dt: number): void {
    if (document.hidden || dt > 0.25) return;
    this.acc += dt;
    this.frames++;
    this.cooldown -= dt;
    if (this.acc < 1.5 || this.cooldown > 0) return;
    const avg = this.acc / this.frames;
    this.acc = 0;
    this.frames = 0;
    let next = this.scale;
    if (avg > 1 / 40) next = Math.max(0.6, this.scale - 0.1);
    else if (avg < 1 / 57 && this.scale < 1) next = Math.min(1, this.scale + 0.05);
    if (next !== this.scale) {
      this.scale = next;
      this.cooldown = 2.5;
      this.onChange(next);
    }
  }
}
