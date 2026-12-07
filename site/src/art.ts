/**
 * Artwork slots, read at run time from art/art.json (so works can be added to a built site without rebuilding).
 * A slot shows its image only when it is approved and has one; otherwise a blank primed canvas. Nothing is invented:
 * empty slots are listed as placeholders.
 */
import * as THREE from 'three';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';

export interface ArtSlot {
  id: string; room: string; a: number; s: number; facing: '+s' | '-s' | '+a' | '-a'; z: number; w: number; h: number;
  status: string; image: string | null; title: string | null; artist: string | null; year: string | null;
  medium: string | null; credit: string | null;
}
export interface ArtConfig { slots: ArtSlot[]; reserved?: { id: string; kind: string; note: string }[] }

export const showsImage = (s: ArtSlot) => s.status === 'approved' && !!s.image;

export async function loadArt(base = './art/'): Promise<ArtConfig> {
  try {
    const r = await fetch(`${base}art.json`, { cache: 'no-cache' });
    if (!r.ok) throw new Error(String(r.status));
    return (await r.json()) as ArtConfig;
  } catch {
    return { slots: [] };
  }
}

/** Build the canvases. plan.a and plan.s are the precinct's plan axes in world space (y up). */
export function hangArt(cfg: ArtConfig, plan: { a: number[]; s: number[] }, base = './art/'): THREE.Group {
  const g = new THREE.Group();
  g.name = 'art';
  const A = new THREE.Vector3().fromArray(plan.a), S = new THREE.Vector3().fromArray(plan.s);
  const loader = new THREE.TextureLoader();
  // the precinct is light-mapped (no real-time lamps), so canvases are unlit, matched by eye to the lit gallery walls
  const blank = new THREE.MeshBasicMaterial({ color: 0xa8a092 });
  const frame = new THREE.MeshBasicMaterial({ color: 0x1a1612 });
  // blank canvases and all frames are merged into one mesh each, so the slots cost two draw calls (plus one per image)
  const blanks: THREE.BufferGeometry[] = [], frames: THREE.BufferGeometry[] = [];
  for (const s of cfg.slots) {
    const n = (s.facing[1] === 's' ? S : A).clone().multiplyScalar(s.facing[0] === '+' ? 1 : -1);
    const c = A.clone().multiplyScalar(s.a).addScaledVector(S, s.s).addScaledVector(n, 0.03);
    c.y = s.z;
    const up = new THREE.Vector3(0, 1, 0);
    const m = new THREE.Matrix4().makeBasis(up.clone().cross(n).normalize(), up, n).setPosition(c);   // the picture faces n
    frames.push(new THREE.BoxGeometry(s.w + 0.06, s.h + 0.06, 0.04).translate(0, 0, -0.021).applyMatrix4(m));
    const pic = new THREE.PlaneGeometry(s.w, s.h).applyMatrix4(m);
    if (showsImage(s)) {
      const tex = loader.load(base + s.image);
      tex.colorSpace = THREE.SRGBColorSpace;
      tex.anisotropy = 4;
      const mesh = new THREE.Mesh(pic, new THREE.MeshBasicMaterial({ map: tex, color: 0xd8d2c8 }));
      mesh.userData = { slot: s.id };
      g.add(mesh);
    } else blanks.push(pic);
  }
  if (blanks.length) g.add(new THREE.Mesh(mergeGeometries(blanks), blank));
  if (frames.length) g.add(new THREE.Mesh(mergeGeometries(frames.map((f) => f.toNonIndexed())), frame));
  return g;
}
