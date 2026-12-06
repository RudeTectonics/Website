import { LinearSRGBColorSpace, RepeatWrapping, SRGBColorSpace, TextureLoader, type Texture } from 'three';

/**
 * Photographic PBR texture sets (CC0: Poly Haven, ambientCG; see ASSET_REGISTER.md and
 * app/public/textures/manifest.json). Layout: textures/<role>/{color,normal,orm}.jpg, normal maps in
 * OpenGL convention, ORM = R ambient occlusion, G roughness, B metalness. Missing sets resolve to null,
 * and the caller keeps its procedural material.
 */
export interface PbrSet {
  role: string;
  map: Texture;
  normalMap: Texture;
  orm: Texture;
  /** real-world size of one texture tile (m) */
  tile: number;
}

interface ManifestEntry {
  tileSize_m?: number;
  tile?: number;
  files?: Record<string, string>;
}

let manifest: Promise<Record<string, ManifestEntry>> | null = null;
const cache = new Map<string, Promise<PbrSet | null>>();
const loader = new TextureLoader();
let anisotropy = 4;

export function setTextureAnisotropy(a: number): void {
  anisotropy = a;
}

function readManifest(): Promise<Record<string, ManifestEntry>> {
  manifest ??= fetch('./textures/manifest.json')
    .then((r) => (r.ok ? (r.json() as Promise<Record<string, ManifestEntry>>) : {}))
    .catch(() => ({}));
  return manifest;
}

function tex(url: string, srgb: boolean): Promise<Texture> {
  return loader.loadAsync(url).then((t) => {
    t.wrapS = t.wrapT = RepeatWrapping;
    t.colorSpace = srgb ? SRGBColorSpace : LinearSRGBColorSpace;
    t.anisotropy = anisotropy;
    return t;
  });
}

export function pbrSet(role: string): Promise<PbrSet | null> {
  let p = cache.get(role);
  if (!p) {
    p = readManifest().then(async (m) => {
      const e = m[role];
      if (!e) return null;
      const f = e.files ?? {};
      const base = `./textures/${role}/`;
      const name = (k: string, d: string) => (f[k] ? (f[k].includes('/') ? `./textures/${f[k].replace(/^\.?\/?(textures\/)?/, '')}` : base + f[k]) : base + d);
      try {
        // a normal-only set (water) reuses its normal map for the other slots; callers use only what they need
        const normalOnly = role === 'water_normal';
        const normalMap = await tex(name('normal', 'normal.jpg'), false);
        const [map, orm] = normalOnly ? [normalMap, normalMap] : await Promise.all([tex(name('color', 'color.jpg'), true), tex(name('orm', 'orm.jpg'), false)]);
        return { role, map, normalMap, orm, tile: e.tileSize_m ?? e.tile ?? 2 };
      } catch {
        console.warn(`[PARALLAX] texture set ${role} unavailable — procedural fallback`);
        return null;
      }
    });
    cache.set(role, p);
  }
  return p;
}
