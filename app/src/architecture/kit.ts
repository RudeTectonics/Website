import {
  BoxGeometry,
  BufferGeometry,
  CylinderGeometry,
  ExtrudeGeometry,
  Group,
  Matrix4,
  Mesh,
  Shape,
  Vector2,
  type Material,
} from 'three';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import { worldUV } from '../materials/uv';
import type { MaterialKey, MaterialLibrary } from '../materials/library';

/**
 * The construction kit. Generators describe buildings as assemblies of architectural
 * elements; the builder merges them per material into a handful of draw calls.
 */
export interface Placement {
  x?: number;
  y?: number; // base elevation
  z?: number;
  rotY?: number;
}

const NO_SHADOW: ReadonlySet<MaterialKey> = new Set(['lightWarm', 'lightCool', 'interiorGlow']);

export class Builder {
  private parts = new Map<MaterialKey, BufferGeometry[]>();
  private m = new Matrix4();
  private r = new Matrix4();

  constructor(readonly lib: MaterialLibrary) {}

  private push(mat: MaterialKey, g: BufferGeometry): void {
    const clean = g.index ? g.toNonIndexed() : g;
    for (const name of Object.keys(clean.attributes)) if (!['position', 'normal', 'uv'].includes(name)) clean.deleteAttribute(name);
    let list = this.parts.get(mat);
    if (!list) this.parts.set(mat, (list = []));
    list.push(clean);
  }

  private place(g: BufferGeometry, p: Placement): BufferGeometry {
    this.m.makeTranslation(p.x ?? 0, p.y ?? 0, p.z ?? 0);
    if (p.rotY) this.m.multiply(this.r.makeRotationY(p.rotY));
    g.applyMatrix4(this.m);
    return g;
  }

  /** Box sitting on y (base), centred on x/z. */
  box(mat: MaterialKey, w: number, h: number, d: number, p: Placement = {}): this {
    const g = new BoxGeometry(w, h, d);
    g.translate(0, h / 2, 0);
    this.push(mat, worldUV(this.place(g, p)));
    return this;
  }

  /** Box by min/max corners (axis aligned, building space). */
  span(mat: MaterialKey, x0: number, y0: number, z0: number, x1: number, y1: number, z1: number): this {
    return this.box(mat, Math.abs(x1 - x0), Math.abs(y1 - y0), Math.abs(z1 - z0), {
      x: (x0 + x1) / 2,
      y: Math.min(y0, y1),
      z: (z0 + z1) / 2,
    });
  }

  cylinder(mat: MaterialKey, r: number, h: number, p: Placement = {}, seg = 40, rTop = r): this {
    const g = new CylinderGeometry(rTop, r, h, seg, 1);
    g.translate(0, h / 2, 0);
    this.push(mat, worldUV(this.place(g, p)));
    return this;
  }

  /** Extrude a plan polygon (x, z pairs, counter-clockwise seen from above) upward. */
  prism(mat: MaterialKey, plan: Array<[number, number]>, h: number, p: Placement = {}, holes: Array<Array<[number, number]>> = []): this {
    const shape = new Shape(plan.map(([x, z]) => new Vector2(x, -z)));
    for (const hole of holes) shape.holes.push(new Shape(hole.map(([x, z]) => new Vector2(x, -z))));
    const g = new ExtrudeGeometry(shape, { depth: h, bevelEnabled: false, curveSegments: 24 });
    g.rotateX(-Math.PI / 2); // extrude along +y
    this.push(mat, worldUV(this.place(g, p)));
    return this;
  }

  /** Add prepared geometry. uvs: 'world' to box-project, 'keep' to keep authored UVs. */
  add(mat: MaterialKey, g: BufferGeometry, p: Placement = {}, uvs: 'world' | 'keep' = 'world'): this {
    this.place(g, p);
    if (uvs === 'world') worldUV(g);
    this.push(mat, g);
    return this;
  }

  /** Rhythmic row of boxes (columns, fins, mullions). */
  row(mat: MaterialKey, count: number, pitch: number, w: number, h: number, d: number, p: Placement & { axis?: 'x' | 'z' } = {}): this {
    const axis = p.axis ?? 'x';
    const start = -((count - 1) * pitch) / 2;
    for (let i = 0; i < count; i++) {
      const o = start + i * pitch;
      const c = Math.cos(p.rotY ?? 0);
      const s = Math.sin(p.rotY ?? 0);
      const lx = axis === 'x' ? o : 0;
      const lz = axis === 'z' ? o : 0;
      this.box(mat, w, h, d, { x: (p.x ?? 0) + lx * c + lz * s, y: p.y, z: (p.z ?? 0) - lx * s + lz * c, rotY: p.rotY });
    }
    return this;
  }

  build(name: string, opts: { cast?: boolean; receive?: boolean } = {}): Group {
    const group = new Group();
    group.name = name;
    for (const [key, list] of this.parts) {
      const merged = list.length === 1 ? list[0] : mergeGeometries(list, false);
      if (!merged) continue;
      merged.computeBoundingSphere();
      merged.computeBoundingBox();
      const mesh = new Mesh(merged, this.lib.get(key) as Material);
      mesh.name = `${name}:${key}`;
      const glow = NO_SHADOW.has(key);
      mesh.castShadow = !glow && (opts.cast ?? true);
      mesh.receiveShadow = !glow && (opts.receive ?? true);
      group.add(mesh);
      list.forEach((g) => g !== merged && g.dispose());
    }
    this.parts.clear();
    return group;
  }
}
