/**
 * Museum collection model (Phase 3 builds the interiors from this data).
 * The museum is expandable: galleries are appended, works are assigned to galleries,
 * installations get their own code-split scene module.
 */
export type WorkKind = 'painting' | 'sculpture' | 'digital' | 'conceptual' | 'architectural-experiment' | 'installation' | 'ai-experience';

export interface Work {
  id: string;
  title: string;
  kind: WorkKind;
  year?: string;
  medium?: string;
  dimensions?: string;
  media?: string; // path under app/public/media/
  statement?: string;
  status: 'approved' | 'draft';
}

export interface Gallery {
  id: string;
  name: string;
  /** spatial character for the interior generator */
  character: 'top-lit hall' | 'dark room' | 'long gallery' | 'court' | 'cube';
  works: Work[];
  /** code-split scene module for bespoke experiences */
  scene?: () => Promise<unknown>;
}

export const GALLERIES: Gallery[] = [
  { id: 'hall-of-light', name: 'Gallery I', character: 'top-lit hall', works: [] },
  { id: 'long-gallery', name: 'Gallery II', character: 'long gallery', works: [] },
  { id: 'dark-room', name: 'Gallery III', character: 'dark room', works: [] },
  {
    id: 'the-cube',
    name: 'The Cube',
    character: 'cube',
    works: [],
    scene: () => import('./installations/cube'),
  },
];
