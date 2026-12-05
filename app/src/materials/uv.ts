import { BufferAttribute, type BufferGeometry } from 'three';

/**
 * Box-project UVs in metres from object-space positions and normals, so texture joints,
 * formwork panels and window bays stay at true scale on every face, whatever the size.
 * Must be called after the geometry is positioned in building space.
 */
export function worldUV(geo: BufferGeometry, ox = 0, oy = 0): BufferGeometry {
  const pos = geo.getAttribute('position');
  const nor = geo.getAttribute('normal');
  const uv = new Float32Array(pos.count * 2);
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i);
    const y = pos.getY(i);
    const z = pos.getZ(i);
    const nx = Math.abs(nor.getX(i));
    const ny = Math.abs(nor.getY(i));
    const nz = Math.abs(nor.getZ(i));
    let u: number;
    let v: number;
    if (ny >= nx && ny >= nz) {
      u = x;
      v = -z;
    } else if (nx >= nz) {
      u = nor.getX(i) > 0 ? -z : z;
      v = y;
    } else {
      u = nor.getZ(i) > 0 ? x : -x;
      v = y;
    }
    uv[i * 2] = u + ox;
    uv[i * 2 + 1] = v + oy;
  }
  geo.setAttribute('uv', new BufferAttribute(uv, 2));
  return geo;
}
