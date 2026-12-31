/**
 * Recovery from a lost WebGL context, in place (31 December 2026, pre-launch).
 *
 * When a GPU driver resets, or the browser reclaims graphics memory, every texture on the GPU is gone. The museum used
 * to reload the page at that moment, which put the visitor back at the opening film: the "crash that returns to the
 * main page". Now every texture the museum makes is registered here with the way to make its image again (fetch and
 * decode the same file, or draw the same card), because decoded images are released once they are on the GPU to save
 * memory. When the context comes back, three.js rebuilds its own state and buffers; this refills every live texture
 * before the next frame is drawn, and the visitor stays exactly where they were.
 */
import * as THREE from 'three';

type Source = ImageBitmap | HTMLCanvasElement;
const live = new Map<THREE.Texture, () => Promise<Source>>();

/** register a texture with the way to remake its image; forgotten when the texture is disposed */
export function track(t: THREE.Texture, remake: () => Promise<Source>) {
  live.set(t, remake);
  t.addEventListener('dispose', () => live.delete(t));
}

/** after upload, let go of the decoded copy (the GPU holds the texture); the registry can always make it again */
export function releaseAfterUpload(t: THREE.Texture) {
  t.onUpdate = () => {
    const im = t.image as Source | undefined;
    if (!im) return;
    if ('close' in im && typeof im.close === 'function') im.close();
    else if (im instanceof HTMLCanvasElement) { im.width = 1; im.height = 1; }
  };
}

export const liveTextures = () => live.size;

/** refill every live texture after a restored context: resolves when all are ready (a failure leaves that one blank) */
export async function restoreAll() {
  const jobs = [...live].map(async ([t, remake]) => {
    try {
      const img = await remake();
      if (!live.has(t)) { if ('close' in img && typeof img.close === 'function') img.close(); return; }
      t.image = img as unknown as HTMLImageElement;
      t.needsUpdate = true;
    } catch (e) { console.warn('[museum] a texture could not be restored', e); }
  });
  await Promise.all(jobs);
}
