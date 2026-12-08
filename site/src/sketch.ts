/**
 * The living sketch layer: the architect's hand-drawn lines, anchored in the world.
 *
 * - The Meridian tower's strokes (tools/prod/notebook.py → launch/sketch3d.json: the same strokes the architect
 *   draws in the opening, jittered and overshooting in 3D) hang over the real tower in the far field. They draw
 *   themselves in the order they were drawn on the page, then settle to a faint presence.
 * - Around the glass precinct, regulating lines: box edges that overshoot their corners, drawn twice, slightly off,
 *   like construction lines over a photograph (storyboard panels 06-08). Only near selected places.
 *
 * Lines are fat screen-space segments (LineSegments2): one draw call per group, a few thousand segments in all.
 * Opacity falls off with distance; reduced motion shows the finished drawing without animation.
 */
import * as THREE from 'three';
import { LineSegments2 } from 'three/examples/jsm/lines/LineSegments2.js';
import { LineSegmentsGeometry } from 'three/examples/jsm/lines/LineSegmentsGeometry.js';
import { LineMaterial } from 'three/examples/jsm/lines/LineMaterial.js';
import type { LaunchInfo } from './world';

type Stroke = { kind: string; weight?: number; order?: number; layer?: string; transition_only?: boolean; points: number[][] };

const INK = new THREE.Color(0xf4efe6);
const SKETCH_GAIN = Number(new URLSearchParams(location.search).get('sketchgain') ?? 1);

function rng(seed: number) {
  let s = seed >>> 0;
  return () => { s = (s * 1664525 + 1013904223) >>> 0; return s / 4294967296; };
}

/** Blender world (x, y, z up) to three.js (x, y up, z south). */
const b2t = (p: number[]) => new THREE.Vector3(p[0], p[2], -p[1]);

export class SketchLayer {
  group = new THREE.Group();
  private tower?: { mesh: LineSegments2; mat: LineMaterial; total: number; center: THREE.Vector3 };
  private museum?: { mesh: LineSegments2; mat: LineMaterial; total: number; center: THREE.Vector3 };
  private t0 = -1;
  private reveal = 0;

  constructor(private reduced: boolean, private res: THREE.Vector2) {
    this.group.name = 'sketch_layer';
    this.group.renderOrder = 5;
  }

  private build(segs: number[], widths: number[], opacity: number, width: number) {
    const geo = new LineSegmentsGeometry();
    geo.setPositions(segs);
    const mat = new LineMaterial({ color: INK, linewidth: width, transparent: true, opacity, depthWrite: false,
      worldUnits: false, alphaToCoverage: false });
    mat.resolution.copy(this.res);
    const mesh = new LineSegments2(geo, mat);
    mesh.frustumCulled = false;
    mesh.renderOrder = 5;
    void widths;
    return { mesh, mat, total: segs.length / 6 };
  }

  /** Tower strokes from sketch3d.json; `center` (three.js) is the far field's centre, to pull them just in front of it. */
  async loadTower(url: string, farCenter: THREE.Vector3) {
    let data: { strokes: Stroke[] } | Stroke[];
    try { data = await (await fetch(url)).json(); } catch { return; }
    const strokes = (Array.isArray(data) ? data : data.strokes)
      .filter((s) => !s.transition_only && (s.kind === 'fin' || s.kind === 'ring') && s.layer !== 'ghost' && (s.weight ?? 1) > 0.18)
      .sort((a, b) => (a.order ?? 0) - (b.order ?? 0));
    const segs: number[] = [];
    const c = new THREE.Vector3();
    let n = 0;
    for (const s of strokes) {
      const pts = s.points.map((p) => {
        const v = b2t(p);
        // 10 % toward the far-field centre (near the arrival eye): the projection barely changes, and the strokes sit
        // in front of the displaced panorama while staying far behind every near-field object
        return v.sub(farCenter).multiplyScalar(0.9).add(farCenter);
      });
      for (let i = 0; i + 1 < pts.length; i++) {
        segs.push(pts[i].x, pts[i].y, pts[i].z, pts[i + 1].x, pts[i + 1].y, pts[i + 1].z);
        c.add(pts[i]); n++;
      }
    }
    if (!segs.length) return;
    const t = this.build(segs, [], 0.0, 1.4);
    this.tower = { ...t, center: c.divideScalar(Math.max(n, 1)) };
    this.group.add(t.mesh);
  }

  /** Regulating lines around the precinct's volumes (from scene.json), overshooting, two passes, a little off. */
  buildMuseum(info: LaunchInfo) {
    const r = rng(17);
    const segs: number[] = [];
    const c = new THREE.Vector3();
    let n = 0;
    const jitter = (v: THREE.Vector3, k: number) => v.clone().add(new THREE.Vector3((r() - 0.5) * k, (r() - 0.5) * k, (r() - 0.5) * k));
    for (const vol of Object.values(info.volumes)) {
      const [z0, z1] = vol.z;
      const base = vol.corners.map((p) => new THREE.Vector3(p[0], 0, p[2]));
      // corners come as (a0,s0), (a0,s1), (a1,s0), (a1,s1): order them around the rectangle
      const ring = [base[0], base[1], base[3], base[2]];
      const edges: [THREE.Vector3, THREE.Vector3][] = [];
      for (let i = 0; i < 4; i++) {
        const a = ring[i], b = ring[(i + 1) % 4];
        for (const z of [z0, z1]) edges.push([new THREE.Vector3(a.x, z, a.z), new THREE.Vector3(b.x, z, b.z)]);
        edges.push([new THREE.Vector3(a.x, z0, a.z), new THREE.Vector3(a.x, z1, a.z)]);
      }
      for (const [a, b] of edges) {
        const d = b.clone().sub(a);
        for (let pass = 0; pass < 2; pass++) {
          const over0 = 0.06 + r() * 0.18, over1 = 0.06 + r() * 0.22;
          const p0 = jitter(a.clone().addScaledVector(d, -over0), 0.12), p1 = jitter(b.clone().addScaledVector(d, over1), 0.12);
          segs.push(p0.x, p0.y, p0.z, p1.x, p1.y, p1.z);
          c.add(p0); n++;
        }
      }
    }
    // a few long regulating lines along the plinth and the water, running off toward the vanishing points
    const pa = new THREE.Vector3().fromArray(info.plan.a), ps = new THREE.Vector3().fromArray(info.plan.s);
    const P = (a: number, s: number, z: number) => pa.clone().multiplyScalar(a).addScaledVector(ps, s).setY(z);
    for (const [a0, s0, a1, s1, z] of [[180, -266, 470, -266, 0.62], [180, -170, 470, -170, 0.62], [226, -300, 226, -150, 0.62],
      [200, -250, 480, -228, 7.6], [150, -238, 520, -238, 0.05]] as number[][]) {
      const p0 = jitter(P(a0, s0, z), 0.2), p1 = jitter(P(a1, s1, z), 0.2);
      segs.push(p0.x, p0.y, p0.z, p1.x, p1.y, p1.z);
    }
    const t = this.build(segs, [], 0.0, 0.9);
    this.museum = { ...t, center: c.divideScalar(Math.max(n, 1)) };
    this.group.add(t.mesh);
  }

  stats() {
    return { tower: this.tower?.total ?? 0, museum: this.museum?.total ?? 0, t0: this.t0,
      towerOpacity: this.tower?.mat.opacity ?? 0, reveal: this.reveal };
  }

  /** Start the drawing (after the opening). */
  begin(now: number) { this.t0 = now; }

  setResolution(w: number, h: number) {
    this.res.set(w, h);
    for (const g of [this.tower, this.museum]) g?.mat.resolution.set(w, h);
  }

  update(now: number, cam: THREE.Vector3) {
    if (this.t0 < 0) { for (const g of [this.tower, this.museum]) if (g) g.mat.opacity = 0; return; }
    const t = (now - this.t0) / 1000;
    // drawing: 5 s for the tower, the museum lines start at 1.5 s; afterwards a faint, breathing presence
    this.reveal = this.reduced ? 1 : Math.min(1, t / 5);
    if (this.tower) {
      const g = this.tower;
      (g.mesh.geometry as LineSegmentsGeometry).instanceCount = Math.max(1, Math.floor(g.total * this.reveal));
      const settle = this.reduced ? 1 : THREE.MathUtils.smoothstep(t, 5, 9);
      const live = THREE.MathUtils.lerp(0.9, 0.48, settle) * (1 + 0.06 * Math.sin(t * 0.7));
      g.mat.opacity = live * SKETCH_GAIN;
    }
    if (this.museum) {
      const g = this.museum;
      const k = this.reduced ? 1 : THREE.MathUtils.clamp((t - 1.5) / 4, 0, 1);
      (g.mesh.geometry as LineSegmentsGeometry).instanceCount = Math.max(1, Math.floor(g.total * k));
      const d = cam.distanceTo(g.center);
      const near = 1 - THREE.MathUtils.smoothstep(d, 60, 260);      // only near the museum
      g.mat.opacity = 0.45 * near * (this.reduced ? 1 : THREE.MathUtils.lerp(1, 0.55, THREE.MathUtils.smoothstep(t, 6, 10)));
    }
  }
}
