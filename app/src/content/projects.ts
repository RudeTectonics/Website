import type { GeneratorName } from '../architecture/registry';
import type { ChapterId, RouteId } from '../city/masterplan';
import PORTFOLIO from './portfolio.json';

/**
 * PROJECT DATA — the content of the city.
 *
 * Every building in Phase 1 is a PLACEHOLDER conceptual study created for the prototype.
 * Replace entries with the owner's real projects in Phase 2. Never invent clients,
 * locations, dates, awards or credentials (DESIGN_BIBLE II.7).
 *
 * status:
 *   'site'        — PARALLAX's own architecture of the digital city (wall, threshold, museum)
 *   'placeholder' — stand-in study; the interface labels it as such
 *   'approved'    — owner-approved real project content
 *   'professional'— a real project from the architect's portfolio, shown as an approximate reconstruction;
 *                   its facts come from content/portfolio.json and await the architect's approval
 *   'approved'    — owner-approved real project content
 *   'draft'       — AI- or work-in-progress content; excluded from production builds
 */
export type ProjectStatus = 'site' | 'placeholder' | 'professional' | 'approved' | 'draft';

/** One record of the normalised portfolio registry (content/portfolio.json). */
export interface PortfolioRecord {
  id: string;
  name: string;
  location: string;
  typology: string;
  status: string;
  area?: string;
  value?: string;
  completion?: string;
  certifications?: string[];
  description?: string;
  responsibilities?: string[];
  teamCredits?: string[];
  sources?: string[];
  facts?: string[];
  modelingStatus?: string;
  publication?: string;
  verification?: string;
  discrepancies?: string[];
}

export const PORTFOLIO_RECORDS = PORTFOLIO as PortfolioRecord[];
export const portfolioById = (id: string) => PORTFOLIO_RECORDS.find((r) => r.id === id);

/** A named place to stand: in the building's local frame (metres, +Z = principal façade). */
export interface Viewpoint {
  id: string;
  name: string;
  kind: 'exterior' | 'interior' | 'rooftop';
  pos: readonly [number, number, number];
  target: readonly [number, number, number];
  /** honest state of the environment at this viewpoint */
  completeness: 'complete' | 'partial';
  note?: string;
}

export type MediaKind = 'rendering' | 'drawing' | 'diagram' | 'material' | 'photograph' | 'interior';

export interface MediaSlot {
  kind: MediaKind;
  /** path under app/public/media/ once supplied; absent = placeholder */
  src?: string;
  caption?: string;
}

export interface ProjectInfo {
  name: string;
  typology: string;
  location?: string;
  concept?: string;
  philosophy?: string;
  description?: string;
  media: MediaSlot[];
}

export interface Project {
  id: string;
  status: ProjectStatus;
  source: 'owner' | 'prototype' | 'ai';
  chapter: ChapterId;
  route: RouteId;
  /** parcel from the master plan; site elements have none */
  parcel?: string;
  generator?: GeneratorName;
  params?: Record<string, number | string>;
  /** placement for buildings without a parcel (site elements, structures over the street) */
  place?: { x: number; z: number; rotY?: number };
  /** where the sign stands when there is no parcel [x, z] */
  sign?: [number, number];
  /** optional GLB under app/public/models/ — replaces the generator once loaded */
  model?: string;
  /** interior experience available? (Phase 3+) */
  interior?: boolean;
  /** professional projects: the portfolio record that supplies the facts shown */
  portfolioId?: string;
  /** world-space rectangle [x0, z0, x1, z1] kept clear of the generic city fabric */
  reserve?: [number, number, number, number];
  /** named viewpoints (exterior approach, interiors, roof) */
  viewpoints?: Viewpoint[];
  /** shown with the project: how the representation relates to the real building */
  disclosure?: string;
  /** loading priority: 'eager' builds with the city; 'near' only when the visitor approaches (GLB) */
  loading?: 'eager' | 'near';
  info: ProjectInfo;
}

const placeholderMedia: MediaSlot[] = [
  { kind: 'rendering' },
  { kind: 'drawing' },
  { kind: 'diagram' },
  { kind: 'material' },
];

const ph = (name: string, typology: string, concept: string): ProjectInfo => ({
  name,
  typology,
  location: undefined,
  concept,
  philosophy: undefined,
  description: undefined,
  media: placeholderMedia,
});

export const PROJECTS: Project[] = [
  // ------------------------------------------------------------ site architecture
  {
    id: 'meridian-wall',
    status: 'site',
    source: 'prototype',
    chapter: 'meridian',
    route: 'boulevard',
    sign: [-9, -33],
    info: {
      name: 'The Meridian Wall',
      typology: 'Monument · Sundial',
      concept:
        'A board-formed concrete wall, 54 metres long, aligned exactly with True North. A single slit, eighteen centimetres wide, lets the equinox sunrise pass through. At solar noon the wall casts almost no shadow to either side. Beside it, a bronze gnomon inclined at the latitude of Los Angeles (34.05°) marks the hours on a basalt dial.',
      media: [],
    },
  },
  {
    id: 'threshold',
    status: 'site',
    source: 'prototype',
    chapter: 'threshold',
    route: 'boulevard',
    sign: [-4.4, -50],
    info: {
      name: 'The Threshold',
      typology: 'Gateway',
      concept: 'Two monoliths, 34 metres tall and 12 metres apart. Compression before release: the sky is reduced to a single strip before the city opens.',
      media: [],
    },
  },
  // ------------------------------------------------------------ skyline
  { id: 'tower-twist', status: 'placeholder', source: 'prototype', chapter: 'skyline', route: 'boulevard', parcel: 'SKY-W1', generator: 'towerTwist', params: { height: 214, twist: 84, width: 30 }, info: ph('Tower Study I', 'Conceptual skyscraper', 'Floor plates turn a fraction of a degree at each level, so the tower revolves slowly against the sky. A study in organic geometry and continuous rotation.') },
  { id: 'tower-grid', status: 'placeholder', source: 'prototype', chapter: 'skyline', route: 'boulevard', parcel: 'SKY-E1', generator: 'towerGrid', params: { height: 150 }, info: ph('Tower Study II', 'Conceptual skyscraper', 'A white gridded slab on pilotis, with a curved stair drum and a brise-soleil veil. A study in order, whiteness and light.') },
  { id: 'tower-fins', status: 'placeholder', source: 'prototype', chapter: 'skyline', route: 'boulevard', parcel: 'SKY-W2', generator: 'towerFins', params: { height: 226 }, info: ph('Tower Study III', 'Conceptual skyscraper', 'Three setbacks of dark bronze and glass. Vertical fins turn the façade into depth and shadow as the sun moves. A lantern of light crowns it.') },
  { id: 'tower-stacked', status: 'placeholder', source: 'prototype', chapter: 'skyline', route: 'boulevard', parcel: 'SKY-E2', generator: 'towerStacked', params: { blocks: 6 }, info: ph('Tower Study IV', 'Conceptual mixed-use tower', 'Volumes stacked and shifted, each a small neighbourhood in the air, with terraces where the volumes overlap.') },
  { id: 'tower-garden', status: 'placeholder', source: 'prototype', chapter: 'skyline', route: 'boulevard', parcel: 'SKY-W3', generator: 'towerSkyGarden', params: { height: 182 }, info: ph('Tower Study V', 'Conceptual residential tower', 'A concrete tower in which every eleventh floor is carved away to make a double-height garden open to the wind.') },
  // ------------------------------------------------------------ arcade
  { id: 'arcade-west', status: 'placeholder', source: 'prototype', chapter: 'arcade', route: 'boulevard', parcel: 'ARC-W1', generator: 'arcadeBlock', params: { height: 40 }, info: ph('Arcade Study I', 'Mixed-use · retail and residential', 'Shops behind a travertine colonnade of six-metre bays. Housing above, with timber soffits and a roof garden.') },
  { id: 'terrace-east', status: 'placeholder', source: 'prototype', chapter: 'arcade', route: 'boulevard', parcel: 'ARC-E1', generator: 'terraceBlock', params: { height: 44 }, info: ph('Terrace Study', 'Mixed-use · commercial', 'Floors step back as they rise. Every terrace is planted, so the building becomes a hillside.') },
  { id: 'arcade-west-2', status: 'placeholder', source: 'prototype', chapter: 'arcade', route: 'boulevard', parcel: 'ARC-W2', generator: 'arcadeBlock', params: { height: 34 }, info: ph('Arcade Study II', 'Mixed-use · retail and residential', 'A second colonnaded block continues the rhythm of the arcade.') },
  { id: 'arcade-east-2', status: 'placeholder', source: 'prototype', chapter: 'arcade', route: 'boulevard', parcel: 'ARC-E2', generator: 'arcadeBlock', params: { height: 46 }, info: ph('Arcade Study III', 'Mixed-use · retail and residential', 'The colonnade turns the corner into the Residential Lane.') },
  // ------------------------------------------------------------ forum
  { id: 'canopy', status: 'placeholder', source: 'prototype', chapter: 'forum', route: 'boulevard', generator: 'canopy', params: { span: 44, ribs: 13 }, place: { x: 0, z: -556 }, sign: [-16, -514], info: ph('Canopy Study', 'Public plaza · structure', 'Thirteen white ribs span the boulevard, leaning in turn like vertebrae. The canopy marks the entrance to the civic forum.') },
  // Phase 1.1 pilot: the first professional project. It takes the Forum's west side, where the Hall
  // and Drum studies stood (both retired from the plan; see PROJECT_STATUS.md).
  {
    id: 'javits',
    status: 'professional',
    source: 'owner',
    chapter: 'forum',
    route: 'boulevard',
    parcel: 'FOR-JAV',
    generator: 'javitsExpansion',
    portfolioId: 'javits',
    reserve: [-280, -735, -32, -565],
    loading: 'eager',
    interior: true,
    disclosure:
      'Approximate reconstruction for visualisation, placed in the fictional city of PARALLAX. It is not an as-built model: massing, structure and façades were estimated from the architect’s portfolio photographs and section and from public descriptions. Interiors are simplified.',
    viewpoints: [
      { id: 'exterior', name: 'Exterior', kind: 'exterior', pos: [18, 1.68, 166], target: [62, 21, 120], completeness: 'complete', note: 'The glass corner volume and the entrance canopy, seen from the boulevard.' },
      { id: 'atrium', name: 'Atrium', kind: 'interior', pos: [70, 1.68, 114], target: [0, 17, 92], completeness: 'partial', note: 'Simplified interior: terraces, escalators and roof trusses; finishes and furniture are schematic.' },
      { id: 'rooftop', name: 'Rooftop', kind: 'rooftop', pos: [56, 41.68, 76], target: [-4, 43, 30], completeness: 'partial', note: 'Schematic layout of the pavilion, terrace, green roof and farm.' },
    ],
    info: {
      name: 'Jacob K. Javits Convention Center Expansion',
      typology: 'Convention and exhibition center',
      location: 'New York, NY (Hudson Yards, Manhattan)',
      media: [
        { kind: 'photograph', caption: 'Approved project photographs to be supplied' },
        { kind: 'drawing', caption: 'Approved drawings to be supplied' },
      ],
    },
  },
  { id: 'sculpture-field', status: 'placeholder', source: 'prototype', chapter: 'forum', route: 'boulevard', parcel: 'FOR-E1', generator: 'sculptureField', info: ph('Sculpture Field', 'Sculptural installation', 'Fifteen identical concrete boxes, each divided differently: repetition, variation and the space between.') },
  { id: 'perspective', status: 'placeholder', source: 'prototype', chapter: 'forum', route: 'boulevard', parcel: 'FOR-E2', generator: 'perspectivePavilion', info: ph('Perspective Pavilion', 'Experimental architecture', 'Stairs on three planes of gravity inside an open white frame, where the viewer’s perspective becomes the material.') },
  // ------------------------------------------------------------ residential lane
  { id: 'house-horizontal', status: 'placeholder', source: 'prototype', chapter: 'residential', route: 'residential', parcel: 'RES-N1', generator: 'houseCantilever', info: ph('House Study I', 'Single-family house', 'A stone hearth anchors long horizontal planes that cantilever toward the garden.') },
  { id: 'house-courtyard', status: 'placeholder', source: 'prototype', chapter: 'residential', route: 'residential', parcel: 'RES-S1', generator: 'houseCourtyard', info: ph('House Study II', 'Courtyard house', 'A blank concrete wall faces the lane, and light is gathered into a court within.') },
  { id: 'house-timber', status: 'placeholder', source: 'prototype', chapter: 'residential', route: 'residential', parcel: 'RES-N2', generator: 'houseTimber', info: ph('House Study III', 'Single-family house', 'A long, low volume of vertical timber on a concrete base, with deep bronze window boxes.') },
  { id: 'house-white', status: 'placeholder', source: 'prototype', chapter: 'residential', route: 'residential', parcel: 'RES-S2', generator: 'houseWhite', info: ph('House Study IV', 'Single-family house', 'Crisp white volumes, a grid of glass, a curved wall and a ramp along the garden front.') },
  // ------------------------------------------------------------ museum
  {
    id: 'museum',
    status: 'site',
    source: 'prototype',
    chapter: 'museum',
    route: 'boulevard',
    interior: true,
    sign: [-4, -902],
    info: {
      name: 'The Museum',
      typology: 'Art museum',
      concept:
        'A horizontal monolith 192 metres long, floating on a glass base beyond the reflecting pool. The boulevard continues straight through it as a narrow cut of light: the entrance. A cube rises behind the cut, the house of a future immersive installation.',
      description: 'Collections, galleries and the immersive installation open in later phases.',
      media: [],
    },
  },
];

/** Draft (AI or unapproved) content never reaches a production build. */
export const VISIBLE_PROJECTS = PROJECTS.filter((p) => p.status !== 'draft' || import.meta.env.DEV);

export const projectById = (id: string) => VISIBLE_PROJECTS.find((p) => p.id === id);
