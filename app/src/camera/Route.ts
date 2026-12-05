import { Vector3 } from 'three';
import { EYE_HEIGHT } from '../config/experience';
import { smoothstep } from '../core/math';
import type { RouteDef } from '../city/masterplan';

/** A walkable path through the city: arc-length parameterised polyline with authored gaze. */
export class Route {
  readonly length: number;
  private seg: Array<{ a: Vector3; dir: Vector3; len: number; start: number }> = [];

  constructor(readonly def: RouteDef) {
    let acc = 0;
    for (let i = 1; i < def.points.length; i++) {
      const a = new Vector3(def.points[i - 1][0], EYE_HEIGHT, def.points[i - 1][1]);
      const b = new Vector3(def.points[i][0], EYE_HEIGHT, def.points[i][1]);
      const len = a.distanceTo(b);
      this.seg.push({ a, dir: b.clone().sub(a).normalize(), len, start: acc });
      acc += len;
    }
    this.length = acc;
  }

  private find(s: number) {
    s = Math.max(0, Math.min(this.length, s));
    for (const g of this.seg) if (s <= g.start + g.len) return { g, u: s - g.start };
    const g = this.seg[this.seg.length - 1];
    return { g, u: g.len };
  }

  pointAt(s: number, out = new Vector3()): Vector3 {
    const { g, u } = this.find(s);
    return out.copy(g.a).addScaledVector(g.dir, u);
  }

  /** heading as camera yaw (0 = looking north / −Z) */
  yawAt(s: number): number {
    const { g } = this.find(s);
    return Math.atan2(-g.dir.x, -g.dir.z);
  }

  gazeAt(s: number): { yaw: number; pitch: number } {
    const k = this.def.gaze;
    if (s <= k[0].s) return { yaw: k[0].yaw, pitch: k[0].pitch };
    for (let i = 1; i < k.length; i++) {
      if (s <= k[i].s) {
        const t = smoothstep(k[i - 1].s, k[i].s, s);
        return { yaw: k[i - 1].yaw + (k[i].yaw - k[i - 1].yaw) * t, pitch: k[i - 1].pitch + (k[i].pitch - k[i - 1].pitch) * t };
      }
    }
    const l = k[k.length - 1];
    return { yaw: l.yaw, pitch: l.pitch };
  }
}
