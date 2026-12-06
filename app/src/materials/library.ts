import {
  Color,
  DoubleSide,
  MeshBasicMaterial,
  MeshPhysicalMaterial,
  MeshStandardMaterial,
  type Material,
} from 'three';
import * as T from './textures';
import { interiorDepth, macroVariation } from './surface';
import type { QualityProfile } from '../config/quality';

/**
 * The PARALLAX material palette (DESIGN_BIBLE II.4). Every surface in the city draws
 * from this library — new buildings must not introduce new materials or colours.
 */
export type MaterialKey =
  | 'concreteBoard'
  | 'concreteSmooth'
  | 'travertine'
  | 'basalt'
  | 'paving'
  | 'wood'
  | 'bronze'
  | 'whitePanel'
  | 'grass'
  | 'gravel'
  | 'glassCurtain'
  | 'glassBronze'
  | 'facadeGrid'
  | 'facadePunched'
  | 'facadeResidential'
  | 'glassClear'
  | 'lightWarm'
  | 'lightCool'
  | 'interiorGlow'
  | 'signFace'
  | 'aluminum'
  | 'steelDark'
  | 'steelWhite'
  | 'mullion'
  | 'glassTransparent'
  | 'facadeJavits'
  | 'pavingWet'
  | 'soil'
  | 'hedge';

interface NightBinding {
  mat: MeshStandardMaterial | MeshBasicMaterial;
  day: number;
  night: number;
  basic?: Color;
}

export class MaterialLibrary {
  private mats = new Map<MaterialKey, Material>();
  private night: NightBinding[] = [];
  readonly sets = new Map<string, T.TextureSet>();

  async build(q: QualityProfile, onProgress: (f: number) => void): Promise<void> {
    const size = q.textureSize;
    const an = q.anisotropy;
    const specs: [string, () => T.SynthSpec, number?][] = [
      ['concreteBoard', T.concreteBoardSpec],
      ['concreteSmooth', T.concreteSmoothSpec],
      ['travertine', T.travertineSpec],
      ['basalt', T.basaltSpec, 512],
      ['paving', T.pavingSpec],
      ['wood', T.woodSpec, 512],
      ['bronze', T.bronzeSpec, 512],
      ['whitePanel', T.whitePanelSpec, 512],
      ['grass', T.grassSpec, 512],
      ['gravel', T.gravelSpec, 512],
      ['facadeCurtain', () => T.facadeSpec('curtain', 3)],
      ['facadeBronze', () => T.facadeSpec('bronze', 5)],
      ['facadeGrid', () => T.facadeSpec('grid', 7), 512],
      ['facadePunched', () => T.facadeSpec('punched', 9), 512],
      ['facadeResidential', () => T.facadeSpec('residential', 11), 512],
      ['facadeJavits', () => T.facadeSpec('javits', 13)],
      ['water', T.waterNormalsSpec, 512],
    ];
    for (let i = 0; i < specs.length; i++) {
      const [name, spec, cap] = specs[i];
      this.sets.set(name, T.synthesize(spec(), Math.min(size, cap ?? size), an));
      onProgress((i + 1) / specs.length);
      await new Promise((r) => setTimeout(r, 0));
    }
    this.compose();
  }

  private std(key: MaterialKey, set: string, params: Partial<MeshStandardMaterial> = {}): MeshStandardMaterial {
    const s = this.sets.get(set)!;
    const m = new MeshStandardMaterial({
      map: s.map,
      roughnessMap: s.orm,
      metalnessMap: s.orm,
      normalMap: s.normalMap,
      roughness: 1,
      metalness: 1,
    });
    Object.assign(m, params);
    m.name = key;
    this.mats.set(key, m);
    return m;
  }

  private glass(key: MaterialKey, set: string, params: Partial<MeshPhysicalMaterial> = {}): MeshPhysicalMaterial {
    const s = this.sets.get(set)!;
    const m = new MeshPhysicalMaterial({
      map: s.map,
      roughnessMap: s.orm,
      metalnessMap: s.orm,
      normalMap: s.normalMap,
      emissiveMap: s.emissiveMap ?? null,
      emissive: new Color(1, 1, 1),
      roughness: 1,
      metalness: 1,
      ior: 1.75,
      specularIntensity: 1,
      envMapIntensity: 1.0,
    });
    Object.assign(m, params);
    m.name = key;
    this.mats.set(key, m);
    return m;
  }

  private compose(): void {
    // concrete, stone and ground: calm textures + world-space variation so large surfaces never repeat
    macroVariation(this.std('concreteBoard', 'concreteBoard'), { tone: 0.05, rough: 0.08, panel: [1.8, 0.9], panelTone: 0.028, streaks: 0.05, foot: 0.08 });
    macroVariation(this.std('concreteSmooth', 'concreteSmooth'), { tone: 0.05, rough: 0.08, streaks: 0.04, foot: 0.06 });
    macroVariation(this.std('travertine', 'travertine'), { tone: 0.05, rough: 0.06, panel: [1.2, 0.6], panelTone: 0.04 });
    macroVariation(this.std('basalt', 'basalt', { envMapIntensity: 1.1 }), { tone: 0.06, rough: 0.1 });
    // (Phase 1.3) the boulevard: large-format travertine in running bond with open joints, as in the Salk court
    macroVariation(this.std('paving', 'paving'), { tone: 0.06, rough: 0.1, panel: [1.5, 0.75], panelTone: 0.06, joint: 0.008, running: true });
    this.std('wood', 'wood');
    this.std('bronze', 'bronze', { envMapIntensity: 1.2 });
    macroVariation(this.std('whitePanel', 'whitePanel'), { tone: 0.03, rough: 0.05, streaks: 0.03 });
    macroVariation(this.std('grass', 'grass', { envMapIntensity: 0.6 }), { tone: 0.16, rough: 0.05 });
    macroVariation(this.std('gravel', 'gravel'), { tone: 0.08, rough: 0.05 });
    // a few public spaces read as freshly rinsed stone: darker, with soft reflections in the low spots
    const wet = this.std('pavingWet', 'paving', { envMapIntensity: 1.3 });
    macroVariation(wet, { tone: 0.07, rough: 0.1, panel: [1.5, 0.75], panelTone: 0.06, joint: 0.008, running: true });
    const wetPrev = wet.onBeforeCompile;
    wet.onBeforeCompile = (sh, r) => {
      wetPrev.call(wet, sh, r);
      sh.fragmentShader = sh.fragmentShader
        .replace('#include <map_fragment>', '#include <map_fragment>\n float pxWet = smoothstep(0.45, 0.75, pxfbm(vPxWorld.xz * 0.11 + 4.0)); diffuseColor.rgb *= 1.0 - 0.35 * pxWet - 0.12;')
        .replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\n roughnessFactor = mix(roughnessFactor, 0.06, pxWet * 0.85);');
    };
    wet.customProgramCacheKey = () => 'paving-wet';
    // landscape bases
    macroVariation(this.std('soil', 'gravel', { color: new Color(0.42, 0.36, 0.3) }), { tone: 0.12, rough: 0.04 });
    const hedge = new MeshStandardMaterial({ color: new Color(0.045, 0.07, 0.035), roughness: 0.9 });
    hedge.name = 'hedge';
    this.mats.set('hedge', hedge);
    // architectural metals
    const metal = (key: MaterialKey, c: [number, number, number], rough: number, env = 1) => {
      const m = new MeshStandardMaterial({ color: new Color(...c), roughness: rough, metalness: 1, envMapIntensity: env });
      m.name = key;
      this.mats.set(key, m);
      return m;
    };
    macroVariation(metal('aluminum', [0.62, 0.63, 0.64], 0.34), { tone: 0.04, rough: 0.2 });
    metal('steelDark', [0.16, 0.165, 0.17], 0.42);
    const white = new MeshStandardMaterial({ color: new Color(0.78, 0.78, 0.76), roughness: 0.45, metalness: 0.1 });
    white.name = 'steelWhite';
    this.mats.set('steelWhite', white);
    metal('mullion', [0.2, 0.21, 0.22], 0.3);
    const tg = new MeshPhysicalMaterial({
      color: new Color(0.6, 0.66, 0.66),
      roughness: 0.04,
      metalness: 0,
      ior: 1.52,
      transparent: true,
      opacity: 0.22,
      envMapIntensity: 1.4,
      depthWrite: false,
      side: DoubleSide,
    });
    tg.name = 'glassTransparent';
    this.mats.set('glassTransparent', tg);

    // glazing: interiors with depth and per-room light (surface.ts → interiorDepth)
    const nightFacade = (m: MeshStandardMaterial, day = 0.05, night = 2.2) => this.night.push({ mat: m, day, night });
    const room = (m: MeshStandardMaterial, set: string, bay: number, floor: number, seed: number, depth = 4.5) => {
      interiorDepth(m, { bay, floor, tile: this.sets.get(set)!.tile, seed, depth });
      return m;
    };
    nightFacade(room(this.glass('glassCurtain', 'facadeCurtain'), 'facadeCurtain', 1.5, 4.2, 3), 0.06, 1.25);
    nightFacade(room(this.glass('glassBronze', 'facadeBronze', { envMapIntensity: 1.0 }), 'facadeBronze', 1.2, 4.2, 5), 0.05, 1.15);
    nightFacade(room(this.glass('facadeJavits', 'facadeJavits', { envMapIntensity: 1.15 }), 'facadeJavits', 1.5, 4.5, 13, 9), 0.06, 1.1);
    const withEm = (key: MaterialKey, set: string) => this.std(key, set, { emissiveMap: this.sets.get(set)!.emissiveMap!, emissive: new Color(1, 1, 1) });
    const grid = room(withEm('facadeGrid', 'facadeGrid'), 'facadeGrid', 3, 3.6, 7);
    macroVariation(grid, { tone: 0.03, rough: 0.05, streaks: 0.03 });
    nightFacade(grid, 0.04, 1.0);
    const punched = room(withEm('facadePunched', 'facadePunched'), 'facadePunched', 3, 3.6, 9);
    macroVariation(punched, { tone: 0.05, rough: 0.06, streaks: 0.05 });
    nightFacade(punched, 0.04, 1.05);
    const res = room(withEm('facadeResidential', 'facadeResidential'), 'facadeResidential', 3, 3.6, 11, 5);
    macroVariation(res, { tone: 0.03, rough: 0.05 });
    nightFacade(res, 0.04, 1.15);

    const clear = new MeshPhysicalMaterial({
      color: new Color(0.025, 0.03, 0.033),
      roughness: 0.03,
      metalness: 0,
      ior: 1.9,
      envMapIntensity: 1.2,
      emissive: new Color(1.0, 0.66, 0.38),
      emissiveIntensity: 0,
    });
    clear.name = 'glassClear';
    this.mats.set('glassClear', clear);
    this.night.push({ mat: clear, day: 0.02, night: 0.35 });

    const mkLight = (key: MaterialKey, c: Color, day: number, night: number) => {
      const m = new MeshBasicMaterial({ color: c.clone().multiplyScalar(day), toneMapped: true, side: DoubleSide });
      m.name = key;
      this.mats.set(key, m);
      this.night.push({ mat: m, day, night, basic: c });
    };
    mkLight('lightWarm', new Color(1.0, 0.78, 0.55), 0.35, 6);
    mkLight('lightCool', new Color(0.85, 0.9, 1.0), 0.4, 6);
    mkLight('interiorGlow', new Color(1.0, 0.66, 0.38), 0.1, 0.75);

    const sign = new MeshStandardMaterial({ color: 0x141412, roughness: 0.42, metalness: 0.85, side: DoubleSide });
    sign.name = 'signFace';
    this.mats.set('signFace', sign);
  }

  get(key: MaterialKey): Material {
    const m = this.mats.get(key);
    if (!m) throw new Error(`Material ${key} not built`);
    return m;
  }

  /** night ∈ [0,1] — interiors, fixtures and lanterns come alive */
  /** a variant of a library material that follows the same night binding (Phase 1.3: the quiet city fabric) */
  bindLike(variant: Material, source: Material): void {
    for (const b of [...this.night]) if (b.mat === source) this.night.push({ ...b, mat: variant as MeshStandardMaterial });
  }

  setNight(n: number): void {
    for (const b of this.night) {
      const v = b.day + (b.night - b.day) * n;
      if (b.basic) (b.mat as MeshBasicMaterial).color.copy(b.basic).multiplyScalar(v);
      else (b.mat as MeshStandardMaterial).emissiveIntensity = v;
    }
  }
}
