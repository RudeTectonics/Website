import {
  Color,
  DoubleSide,
  MeshPhysicalMaterial,
  MeshStandardMaterial,
  type Material,
  type Texture,
  Vector2,
} from 'three';
import type { MaterialLibrary, MaterialKey } from '../materials/library';
import { macroVariation, type MacroOptions } from '../materials/surface';
import { pbrSet, type PbrSet } from './textures';

/**
 * ROLE MATERIALS — what a Blender asset's `PX_<role>` material becomes in the city (tools/blender/pxkit.py).
 *
 * Opaque surfaces use the photographic CC0 sets (app/public/textures) at their real-world tile size, with the
 * world-space macro variation of materials/surface.ts so large surfaces never show a repeat. Glazing, light
 * fittings and signs come from the shared MaterialLibrary (interior-mapped rooms, night bindings).
 * The procedural library materials of the same family are upgraded to the photographic sets too, so the
 * site architecture (museum, benches, signage plinths) matches the new assets.
 */

const SETS = ['concrete_cast', 'concrete_paving', 'travertine', 'granite_dark', 'stone_natural', 'plaster_white', 'timber', 'metal_brushed', 'asphalt', 'lawn', 'terrain_forest', 'terrain_gravel', 'water_normal'] as const;

function scaled(t: Texture, tile: number, tileY = tile): Texture {
  const c = t.clone();
  c.repeat.set(1 / tile, 1 / tileY);
  c.needsUpdate = true;
  return c;
}

export class RoleMaterials {
  private roles = new Map<string, Material>();
  private aoCache = new Map<string, Material>();
  private sets = new Map<string, PbrSet>();

  constructor(private lib: MaterialLibrary) {}

  async build(): Promise<void> {
    const loaded = await Promise.all(SETS.map((r) => pbrSet(r)));
    loaded.forEach((s, i) => s && this.sets.set(SETS[i], s));

    const photo = (name: string, set: string, params: Partial<MeshStandardMaterial> = {}, macro?: MacroOptions, fallback?: MaterialKey): Material => {
      const s = this.sets.get(set);
      if (!s) return fallback ? this.lib.get(fallback) : new MeshStandardMaterial({ color: params.color ?? 0x888888, roughness: 0.8 });
      const m = new MeshStandardMaterial({
        map: scaled(s.map, s.tile),
        normalMap: scaled(s.normalMap, s.tile),
        roughnessMap: scaled(s.orm, s.tile),
        metalnessMap: scaled(s.orm, s.tile),
        roughness: 1,
        metalness: 1,
      });
      Object.assign(m, params);
      m.name = name;
      if (macro) macroVariation(m, macro);
      return m;
    };
    const R = this.roles;
    // Salk-like cast concrete: warm grey, calm; formwork joints and tie holes are geometry
    // the warm tint keeps the shaded faces from reading icy-blue under the evening sky's blue irradiance
    R.set('concrete_cast', photo('concrete_cast', 'concrete_cast', { color: new Color(1.04, 0.97, 0.87), envMapIntensity: 0.8, normalScale: new Vector2(0.45, 0.45) }, { tone: 0.045, rough: 0.07, panel: [2.44, 1.22], panelTone: 0.022, streaks: 0.035, foot: 0.06, mapContrast: 0.35, mapMean: [0.686, 0.662, 0.615] }, 'concreteSmooth'));
    R.set('concrete_paving', photo('concrete_paving', 'concrete_paving', {}, { tone: 0.06, rough: 0.08, panel: [1.5, 1.5], panelTone: 0.04, joint: 0.01 }, 'paving'));
    R.set('travertine', photo('travertine', 'travertine', {}, { tone: 0.05, rough: 0.05, panel: [1.2, 0.6], panelTone: 0.04, joint: 0.006, running: true }, 'travertine'));
    R.set('granite_dark', photo('granite_dark', 'granite_dark', { envMapIntensity: 1.1 }, { tone: 0.05, rough: 0.08 }, 'basalt'));
    R.set('stone_natural', photo('stone_natural', 'stone_natural', {}, { tone: 0.08, rough: 0.05 }, 'basalt'));
    R.set('plaster_white', photo('plaster_white', 'plaster_white', {}, { tone: 0.03, rough: 0.05, streaks: 0.025 }, 'whitePanel'));
    R.set('timber', photo('timber', 'timber', {}, { tone: 0.06, rough: 0.05 }, 'wood'));
    R.set('asphalt', photo('asphalt', 'asphalt', {}, { tone: 0.08, rough: 0.06 }));
    R.set('lawn', photo('lawn', 'lawn', { envMapIntensity: 0.6 }, { tone: 0.14, rough: 0.04 }, 'grass'));
    R.set('planting_soil', photo('planting_soil', 'terrain_forest', { color: new Color(0.55, 0.5, 0.42) }, { tone: 0.12, rough: 0.04 }, 'soil'));
    // metals: the brushed set, tinted (metalness from colour: these are true metals)
    const metal = (name: string, c: [number, number, number], rough: number, env = 1.1): Material => {
      const s = this.sets.get('metal_brushed');
      const m = new MeshStandardMaterial({ color: new Color(...c), roughness: rough, metalness: 1, envMapIntensity: env });
      if (s) {
        m.roughnessMap = scaled(s.orm, s.tile);
        m.normalMap = scaled(s.normalMap, s.tile);
        m.map = scaled(s.map, s.tile);
      }
      m.name = name;
      macroVariation(m, { tone: 0.03, rough: 0.12 });
      return m;
    };
    R.set('metal_alu', metal('metal_alu', [0.72, 0.73, 0.74], 0.9));
    R.set('metal_silver_panel', metal('metal_silver_panel', [0.66, 0.67, 0.68], 0.75));
    R.set('metal_dark', metal('metal_dark', [0.13, 0.135, 0.14], 1.0));
    R.set('metal_bronze', metal('metal_bronze', [0.44, 0.3, 0.19], 0.95));
    // glazing and light: shared, night-bound materials
    R.set('glass_interior', this.lib.get('glassCurtain'));
    R.set('glass_clear', this.lib.get('glassTransparent'));
    R.set('glass_dark', this.lib.get('glassClear'));
    R.set('light_warm', this.lib.get('lightWarm'));
    R.set('light_cool', this.lib.get('lightCool'));
    // still water in pools and channels of the assets (the large basins use the reflective Water object)
    const wn = this.sets.get('water_normal');
    const water = new MeshPhysicalMaterial({
      color: new Color(0.012, 0.02, 0.024),
      roughness: 0.04,
      metalness: 0,
      ior: 1.33,
      envMapIntensity: 1.5,
      normalMap: wn ? scaled(wn.normalMap, 3) : null,
      emissive: new Color(1.0, 0.72, 0.46),
      emissiveIntensity: 0,
    });
    water.name = 'water';
    water.side = DoubleSide;
    R.set('water', water);
    const vegetation = new MeshStandardMaterial({ color: new Color(0.06, 0.08, 0.045), roughness: 0.85, side: DoubleSide });
    vegetation.name = 'planting';
    R.set('planting', vegetation);

    this.upgradeLibrary();
  }

  /** the procedural library materials of the same family take the photographic sets */
  private upgradeLibrary(): void {
    const swap = (key: MaterialKey, set: string, tileScale = 1) => {
      const s = this.sets.get(set);
      if (!s) return;
      const m = this.lib.get(key) as MeshStandardMaterial;
      const t = s.tile * tileScale;
      m.map = scaled(s.map, t);
      m.normalMap = scaled(s.normalMap, t);
      m.roughnessMap = scaled(s.orm, t);
      m.metalnessMap = scaled(s.orm, t);
      m.needsUpdate = true;
    };
    swap('concreteBoard', 'concrete_cast');
    swap('concreteSmooth', 'concrete_cast');
    swap('travertine', 'travertine');
    swap('basalt', 'granite_dark');
    // (Phase 1.3) the boulevard's paving is travertine (the asphalt-like exposed aggregate read as a road)
    swap('paving', 'travertine');
    swap('pavingWet', 'travertine');
    swap('wood', 'timber');
    swap('grass', 'lawn');
    swap('gravel', 'terrain_gravel');
  }

  /** material for a role; unknown roles fall back to cast concrete and are reported once */
  get(role: string): Material {
    const m = this.roles.get(role);
    if (m) return m;
    console.warn(`[PARALLAX] unknown material role "${role}" — using concrete_cast`);
    const f = this.roles.get('concrete_cast')!;
    this.roles.set(role, f);
    return f;
  }

  photoSet(name: string): PbrSet | undefined {
    return this.sets.get(name);
  }

  /**
   * The same material reading baked ambient occlusion from the vertex attribute `pxao` (Cycles bake,
   * tools/blender/pxkit.py). AO darkens only indirect light, as a real occluder does: sky light in corners,
   * under canopies and between fins; the sun and lamps are unaffected.
   */
  withAO(base: Material): Material {
    if (!(base as MeshStandardMaterial).isMeshStandardMaterial) return base;
    let m = this.aoCache.get(base.uuid);
    if (m) return m;
    const src = base as MeshStandardMaterial;
    // glazing, water and light fittings keep their shared (night-bound) instances
    if (src.emissiveMap || src.transparent || (src as MeshPhysicalMaterial).isMeshPhysicalMaterial) return base;
    const c = src.clone();
    c.name = `${src.name}+ao`;
    const prev = src.onBeforeCompile;
    const prevKey = src.customProgramCacheKey?.() ?? '';
    c.onBeforeCompile = (sh, r) => {
      prev?.call(c, sh, r);
      sh.vertexShader = sh.vertexShader
        .replace('#include <common>', '#include <common>\nattribute float pxao;\nvarying float vPxAO;')
        .replace('#include <begin_vertex>', '#include <begin_vertex>\nvPxAO = pxao;');
      sh.fragmentShader = sh.fragmentShader
        .replace('#include <common>', '#include <common>\nvarying float vPxAO;')
        .replace(
          '#include <lights_fragment_end>',
          `#include <lights_fragment_end>
          // the bake is per vertex on coarse meshes: at full strength it reads as triangular stains on large
          // walls, so only part of it is kept (contact shadow in corners, not blotches)
          float pxAo = mix(1.0, clamp(vPxAO, 0.0, 1.0), 0.4);
          reflectedLight.indirectDiffuse *= pxAo;
          reflectedLight.indirectSpecular *= mix(1.0, pxAo, 0.75);`,
        );
    };
    c.customProgramCacheKey = () => `${prevKey}|ao`;
    this.aoCache.set(base.uuid, c);
    return c;
  }
}
