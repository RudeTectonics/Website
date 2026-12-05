import {
  Color,
  DoubleSide,
  MeshBasicMaterial,
  MeshPhysicalMaterial,
  MeshStandardMaterial,
  type Material,
} from 'three';
import * as T from './textures';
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
  | 'signFace';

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
    this.std('concreteBoard', 'concreteBoard');
    this.std('concreteSmooth', 'concreteSmooth');
    this.std('travertine', 'travertine');
    this.std('basalt', 'basalt', { envMapIntensity: 1.1 });
    this.std('paving', 'paving');
    this.std('wood', 'wood');
    this.std('bronze', 'bronze', { envMapIntensity: 1.2 });
    this.std('whitePanel', 'whitePanel');
    this.std('grass', 'grass', { envMapIntensity: 0.6 });
    this.std('gravel', 'gravel');

    const nightFacade = (m: MeshStandardMaterial, day = 0.05, night = 2.2) => this.night.push({ mat: m, day, night });
    nightFacade(this.glass('glassCurtain', 'facadeCurtain'));
    nightFacade(this.glass('glassBronze', 'facadeBronze', { envMapIntensity: 1.0 }), 0.04, 2.0);
    const grid = this.std('facadeGrid', 'facadeGrid', { emissiveMap: this.sets.get('facadeGrid')!.emissiveMap!, emissive: new Color(1, 1, 1) });
    nightFacade(grid, 0.03, 1.8);
    const punched = this.std('facadePunched', 'facadePunched', { emissiveMap: this.sets.get('facadePunched')!.emissiveMap!, emissive: new Color(1, 1, 1) });
    nightFacade(punched, 0.03, 1.9);
    const res = this.std('facadeResidential', 'facadeResidential', { emissiveMap: this.sets.get('facadeResidential')!.emissiveMap!, emissive: new Color(1, 1, 1) });
    nightFacade(res, 0.03, 2.0);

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
      const m = new MeshBasicMaterial({ color: c.clone().multiplyScalar(day), toneMapped: true });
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
  setNight(n: number): void {
    for (const b of this.night) {
      const v = b.day + (b.night - b.day) * n;
      if (b.basic) (b.mat as MeshBasicMaterial).color.copy(b.basic).multiplyScalar(v);
      else (b.mat as MeshStandardMaterial).emissiveIntensity = v;
    }
  }
}
