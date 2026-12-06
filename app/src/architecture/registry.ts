import type { Group } from 'three';
import type { MaterialLibrary } from '../materials/library';
import type { Parcel } from '../city/masterplan';
import * as towers from './generators/towers';
import * as civic from './generators/civic';
import * as houses from './generators/houses';
import { javitsExpansion } from './generators/javits';

/**
 * Generator registry. A generator turns a parcel + parameters into architecture, in the
 * building's local frame (principal façade toward +Z, origin at the footprint centre).
 * To add a typology: write a generator, register it here, reference it from project data.
 */
export interface GenContext {
  lib: MaterialLibrary;
  parcel: Parcel;
  /** local footprint: width = frontage (local x), depth = local z */
  footprint: { width: number; depth: number };
  params: Record<string, number | string>;
}

export type TreeKind = 'canopy' | 'cypress' | 'pine' | 'olive' | 'maple';

export interface GenResult {
  group: Group;
  height: number;
  /** tree positions in local space: x, y, z, scale, kind */
  trees?: Array<[number, number, number, number, TreeKind]>;
}

export type Generator = (ctx: GenContext) => GenResult;

export const GENERATORS = {
  towerTwist: towers.towerTwist,
  towerStacked: towers.towerStacked,
  towerGrid: towers.towerGrid,
  towerFins: towers.towerFins,
  towerSkyGarden: towers.towerSkyGarden,
  urbanBlock: towers.urbanBlock,
  arcadeBlock: civic.arcadeBlock,
  terraceBlock: civic.terraceBlock,
  culturalHall: civic.culturalHall,
  drumPavilion: civic.drumPavilion,
  canopy: civic.canopy,
  sculptureField: civic.sculptureField,
  perspectivePavilion: civic.perspectivePavilion,
  houseCantilever: houses.houseCantilever,
  houseCourtyard: houses.houseCourtyard,
  houseTimber: houses.houseTimber,
  houseWhite: houses.houseWhite,
  javitsExpansion,
} satisfies Record<string, Generator>;

export type GeneratorName = keyof typeof GENERATORS;
