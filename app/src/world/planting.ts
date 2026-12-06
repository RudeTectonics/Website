import type { Planting } from './Boulevard';
import type { PlantInstance } from './Vegetation';
import { heightAt, houseGrounds, naturalHeight, roadNear } from './heightfield';
import { mulberry32 } from '../core/math';

/**
 * PLANTING DESIGN — turns the plan's planting intentions (Boulevard.plantings) and the natural landscape
 * (plateau groves, hillside scrub) into instances of the scanned species that are actually available.
 * A species is scaled only within ±35 % of its scanned size, so no plant is stretched into a different one.
 */

const PREFER: Record<Planting['kind'], string[]> = {
  tree: ['jacaranda_tree', 'island_tree_01', 'island_tree_02', 'island_tree_03', 'tree_small_02'],
  olive: ['island_tree_02', 'island_tree_01', 'tree_small_02', 'searsia_lucida'],
  shrub: ['shrub_02', 'searsia_lucida', 'shrub_03', 'shrub_01', 'shrub_04', 'fern_02'],
  grass: ['grass_medium_01', 'grass_medium_02', 'shrub_04', 'fern_02'],
  rock: ['namaqualand_boulder_04', 'boulder_01', 'namaqualand_boulder_02', 'rock_moss_set_01'],
};

export function scatterPlants(plan: Planting[], available: string[]): PlantInstance[] {
  const have = new Set(available);
  const pick = (kind: Planting['kind'], r: number): string | null => {
    const list = PREFER[kind].filter((s) => have.has(s));
    if (!list.length) return null;
    // the first two preferences dominate; others add variety
    const i = r < 0.7 ? 0 : Math.min(list.length - 1, 1 + Math.floor((r - 0.7) / 0.3 * (list.length - 1)));
    return list[i];
  };
  const rnd = mulberry32(77);
  const out: PlantInstance[] = [];
  // the hills keep their own palette: pines and firs in the ravines, small evergreens on the slopes
  const HILL_TREES = ['pine_tree_01', 'island_tree_01', 'fir_tree_01', 'tree_small_02'].filter((s) => have.has(s));
  const put = (kind: Planting['kind'], x: number, z: number, s: number, rot: number, y?: number, species?: string) => {
    const sp = species ?? pick(kind, rnd());
    if (!sp) return;
    const scale = Math.max(0.65, Math.min(1.35, s * (0.9 + rnd() * 0.2)));
    out.push({ species: sp, x, z, y: y ?? heightAt(x, z), scale, rot });
  };

  for (const p of plan) put(p.kind, p.x, p.z, p.s, p.rot, p.y > 0 ? p.y : undefined);

  // the plateau around the Meridian Court: groves either side, an open lawn on the axis to the south
  for (let x = 58; x <= 146; x += 8.5)
    for (let z = -12; z <= 220; z += 8.5)
      for (const s of [-1, 1]) {
        if (rnd() < 0.35) continue;
        const xx = s * x + (rnd() - 0.5) * 4;
        const zz = z + (rnd() - 0.5) * 4;
        put('olive', xx, zz, 0.9 + rnd() * 0.3, rnd() * 6.28);
        if (rnd() < 0.5) put('grass', xx + (rnd() - 0.5) * 5, zz + (rnd() - 0.5) * 5, 1, rnd() * 6.28);
      }

  // the hills: scrub and scattered trees, denser in ravines, clear of the road and the house sites
  const houses = houseGrounds();
  const near = (x: number, z: number) => houses.some((h) => Math.hypot(h.x - x, h.z - z) < 36);
  for (let x = 250; x <= 1700; x += 13)
    for (let z = 250; z >= -1650; z -= 13) {
      const xx = x + (rnd() - 0.5) * 10;
      const zz = z + (rnd() - 0.5) * 10;
      const h = naturalHeight(xx, zz);
      if (h < 4) continue;
      // ravines: lower than the neighbourhood average → wetter → more trees
      const avg = (naturalHeight(xx + 40, zz) + naturalHeight(xx - 40, zz) + naturalHeight(xx, zz + 40) + naturalHeight(xx, zz - 40)) / 4;
      const wet = Math.max(0, Math.min(1, (avg - h) / 6 + 0.35));
      const r = roadNear(xx, zz);
      if (r && r.d < 9) continue;
      if (near(xx, zz)) continue;
      const roll = rnd();
      if (roll < 0.06 + wet * 0.22) {
        const sp = HILL_TREES.length ? HILL_TREES[Math.min(HILL_TREES.length - 1, Math.floor(rnd() * rnd() * HILL_TREES.length * (wet > 0.5 ? 1 : 1.6)))] : undefined;
        put('tree', xx, zz, 0.75 + rnd() * 0.45, rnd() * 6.28, undefined, sp);
      }
      else if (roll < 0.3 + wet * 0.2 && (!r || r.d < 160)) put('shrub', xx, zz, 0.9 + rnd() * 0.4, rnd() * 6.28);
      else if (roll > 0.985) put('rock', xx, zz, 0.8 + rnd(), rnd() * 6.28, undefined, roll > 0.996 && have.has('mountainside') ? 'mountainside' : undefined);
    }
  return out;
}
