import {
  BufferAttribute,
  CapsuleGeometry,
  Color,
  InstancedBufferAttribute,
  InstancedMesh,
  Matrix4,
  MeshStandardMaterial,
  Quaternion,
  SphereGeometry,
  Vector3,
  type BufferGeometry,
  type Scene,
} from 'three';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import { mulberry32 } from '../core/math';

/**
 * Inhabitants at human scale (DESIGN_BIBLE §9): a few figures walking or pausing,
 * never a crowd. Gait is animated in the vertex shader; paths are simple promenades.
 */
export interface Walk {
  a: [number, number];
  b: [number, number];
}

const PART = { body: 0, legL: 1, legR: 2, armL: 3, armR: 4 };

function part(g: BufferGeometry, id: number): BufferGeometry {
  const n = g.getAttribute('position').count;
  g.setAttribute('part', new BufferAttribute(new Float32Array(n).fill(id), 1));
  g.deleteAttribute('uv');
  return g.index ? g.toNonIndexed() : g;
}

function figureGeometry(): BufferGeometry {
  const legL = new CapsuleGeometry(0.075, 0.74, 3, 8);
  legL.translate(-0.1, 0.45, 0);
  const legR = new CapsuleGeometry(0.075, 0.74, 3, 8);
  legR.translate(0.1, 0.45, 0);
  const torso = new CapsuleGeometry(0.17, 0.48, 4, 10);
  torso.scale(1, 1, 0.62);
  torso.translate(0, 1.18, 0);
  const head = new SphereGeometry(0.105, 12, 10);
  head.scale(0.9, 1.08, 0.95);
  head.translate(0, 1.62, 0);
  const armL = new CapsuleGeometry(0.05, 0.56, 3, 6);
  armL.translate(-0.24, 1.12, 0);
  const armR = new CapsuleGeometry(0.05, 0.56, 3, 6);
  armR.translate(0.24, 1.12, 0);
  return mergeGeometries([
    part(legL, PART.legL),
    part(legR, PART.legR),
    part(torso, PART.body),
    part(head, PART.body),
    part(armL, PART.armL),
    part(armR, PART.armR),
  ])!;
}

interface Walker {
  walk: Walk;
  t: number;
  dir: 1 | -1;
  speed: number;
  pause: number;
  len: number;
}

export class People {
  private mesh: InstancedMesh;
  private walkers: Walker[] = [];
  private gait: InstancedBufferAttribute;
  private m = new Matrix4();
  private q = new Quaternion();
  private p = new Vector3();
  private s = new Vector3(1, 1, 1);
  private up = new Vector3(0, 1, 0);
  private timeU = { value: 0 };

  constructor(scene: Scene, walks: Walk[], count: number) {
    const rnd = mulberry32(2024);
    const geo = figureGeometry();
    const mat = new MeshStandardMaterial({ color: 0xffffff, roughness: 0.82, metalness: 0 });
    const timeU = this.timeU;
    mat.onBeforeCompile = (sh) => {
      sh.uniforms.gTime = timeU;
      sh.vertexShader = sh.vertexShader
        .replace('#include <common>', '#include <common>\nuniform float gTime; attribute float part; attribute vec2 gait;')
        .replace(
          '#include <begin_vertex>',
          `#include <begin_vertex>
          float ph = gTime * 5.2 * gait.y + gait.x;
          float sw = sin(ph) * 0.42 * step(0.01, gait.y);
          float side = (part == 1.0 || part == 4.0) ? 1.0 : (part == 2.0 || part == 3.0) ? -1.0 : 0.0;
          float pivot = (part >= 3.0) ? 1.42 : 0.86;
          if (side != 0.0) {
            float a = sw * side * ((part >= 3.0) ? 0.7 : 1.0);
            float y = transformed.y - pivot; float z = transformed.z;
            transformed.y = pivot + y * cos(a) - z * sin(a);
            transformed.z = y * sin(a) + z * cos(a);
          }
          transformed.y += abs(cos(ph)) * 0.025 * step(0.01, gait.y);`,
        );
    };
    this.mesh = new InstancedMesh(geo, mat, count);
    this.gait = new InstancedBufferAttribute(new Float32Array(count * 2), 2);
    geo.setAttribute('gait', this.gait);
    const palette = [0x1c1c1f, 0x2b2c30, 0x3d3a36, 0xd9d4ca, 0x5b5448, 0x22293a, 0x8b8275, 0xe9e6df];
    const c = new Color();
    for (let i = 0; i < count; i++) {
      const walk = walks[Math.floor(rnd() * walks.length)];
      const len = Math.hypot(walk.b[0] - walk.a[0], walk.b[1] - walk.a[1]);
      const standing = rnd() < 0.18;
      this.walkers.push({ walk, t: rnd(), dir: rnd() < 0.5 ? 1 : -1, speed: standing ? 0 : 1.15 + rnd() * 0.35, pause: 0, len });
      this.gait.setXY(i, rnd() * 6.28, standing ? 0 : 1);
      this.mesh.setColorAt(i, c.setHex(palette[Math.floor(rnd() * palette.length)]));
    }
    this.mesh.castShadow = true;
    this.mesh.receiveShadow = true;
    this.mesh.frustumCulled = false;
    scene.add(this.mesh);
    this.update(0, 0);
  }

  update(dt: number, time: number): void {
    this.timeU.value = time;
    this.walkers.forEach((w, i) => {
      if (w.speed > 0) {
        w.t += (w.dir * w.speed * dt) / w.len;
        if (w.t > 1 || w.t < 0) {
          w.dir = w.dir === 1 ? -1 : 1;
          w.t = Math.min(1, Math.max(0, w.t));
        }
      }
      const { a, b } = w.walk;
      const x = a[0] + (b[0] - a[0]) * w.t;
      const z = a[1] + (b[1] - a[1]) * w.t;
      // lateral lane offset so figures do not share a line
      const nx = -(b[1] - a[1]) / w.len;
      const nz = (b[0] - a[0]) / w.len;
      const lane = ((i % 5) - 2) * 0.9;
      this.p.set(x + nx * lane, 0.02, z + nz * lane);
      const heading = Math.atan2((b[0] - a[0]) * w.dir, (b[1] - a[1]) * w.dir);
      this.q.setFromAxisAngle(this.up, heading);
      const sc = 0.94 + ((i * 37) % 13) / 100;
      this.s.set(sc, sc, sc);
      this.m.compose(this.p, this.q, this.s);
      this.mesh.setMatrixAt(i, this.m);
    });
    this.mesh.instanceMatrix.needsUpdate = true;
  }
}
