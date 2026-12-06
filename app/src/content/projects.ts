import type { GeneratorName } from '../architecture/registry';
import type { ChapterId, RouteId } from '../city/masterplan';
import PORTFOLIO from './portfolio.json';

/**
 * PROJECT DATA — the content of the city.
 *
 * Phase 1.2: the conceptual placeholder studies are retired. The city shows its own site architecture
 * and the architect's professional projects once each is modelled from sources. Never invent clients,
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

export const PROJECTS: Project[] = [
  // ------------------------------------------------------------ site architecture
  {
    id: 'meridian-court',
    status: 'site',
    source: 'prototype',
    chapter: 'arrival',
    route: 'boulevard',
    sign: [-6, 20],
    info: {
      name: 'The Meridian Court',
      typology: 'Arrival court',
      concept:
        'A travertine court between two concrete wings, raised above the city. A narrow channel of water runs along the True North meridian, marked in bronze, and spills over the open northern edge where the city is first seen.',
      media: [],
    },
  },
  // ------------------------------------------------------------ A · projects boulevard
  // Phase 1.2: the placeholder studies of Phase 1 and 1.1 are retired. The boulevard holds only the
  // professional projects that have been modelled from sources; every other site is held open (RESERVED_SITES).
  {
    id: 'javits',
    status: 'professional',
    source: 'owner',
    chapter: 'projects',
    route: 'boulevard',
    parcel: 'PRJ-W1',
    model: 'models/javits/javits.glb',
    portfolioId: 'javits',
    reserve: [-330, -400, -70, -220],
    loading: 'eager',
    interior: false,
    disclosure:
      'Approximate reconstruction for visualisation, placed in the fictional city of PARALLAX. It is not an as-built model: the massing, structure and 11th Avenue façade were estimated from the architect’s portfolio photographs and section and from public descriptions. The original 1986 building is not represented. Interiors are not modelled.',
    viewpoints: [
      { id: 'exterior', name: 'Entrance', kind: 'exterior', pos: [-46, 1.68, 150], target: [-60, 16, 100], completeness: 'complete', note: 'The glass entrance pavilion and its canopy, from across the plaza.' },
      { id: 'approach', name: 'Canopy', kind: 'exterior', pos: [-62, 1.68, 98], target: [-58, 9, 70], completeness: 'complete', note: 'Under the entrance canopy, at the vestibule doors.' },
      { id: 'rooftop', name: 'Rooftop', kind: 'rooftop', pos: [10, 50, 40], target: [-30, 50, -10], completeness: 'partial', note: 'Schematic layout of the pavilion, terrace and farm.' },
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
  // ------------------------------------------------------------ D · museum
  {
    id: 'museum',
    status: 'site',
    source: 'prototype',
    chapter: 'museum',
    route: 'boulevard',
    interior: true,
    sign: [-6, -900],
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
