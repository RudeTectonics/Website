import {
  BufferAttribute,
  Color,
  CylinderGeometry,
  InstancedBufferAttribute,
  InstancedMesh,
  LatheGeometry,
  Matrix4,
  MeshDepthMaterial,
  MeshStandardMaterial,
  Quaternion,
  RGBADepthPacking,
  SphereGeometry,
  Vector2,
  Vector3,
  type BufferGeometry,
  type Scene,
  type WebGLProgramParametersWithUniforms,
} from 'three';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import { mulberry32 } from '../core/math';

/**
 * Inhabitants (Phase 1.1, DESIGN_BIBLE §9).
 *
 * No licensed scanned-people library could be obtained in this phase (see ASSET_REGISTER.md), so
 * the figures are procedural — but anatomically proportioned (a 7.5-head canon), clothed, and
 * articulated: hips, knees, shoulders and elbows are animated in the vertex shader, so walkers
 * have a real gait (heel strike, knee flex, counter-swinging arms) and seated figures fold at hip
 * and knee. Three wardrobes (trousers and jacket, dress or skirt, long coat), varied skin tones,
 * hair and clothing colours. Activities: walking, standing in conversation, pausing, sitting.
 * They have no faces and represent no one.
 */
export interface Walk {
  a: [number, number];
  b: [number, number];
  /** height of the walking surface */
  y?: number;
}

export interface Station {
  x: number;
  z: number;
  y?: number;
  /** facing (radians, 0 = +Z) */
  heading: number;
  pose: 'stand' | 'sit';
}

// joints (metres, for a 1.75 m figure)
const J = { hip: 0.93, knee: 0.5, shoulder: 1.43, elbow: 1.13, hipX: 0.095, shoulderX: 0.19 };
// part ids drive the skinning in the vertex shader
const P = { body: 0, thighL: 1, shinL: 2, thighR: 3, shinR: 4, upperL: 5, foreL: 6, upperR: 7, foreR: 8 };
// zones choose the colour
const Z = { skin: 0, top: 1, bottom: 2, shoe: 3, hair: 4 };

function tag(g: BufferGeometry, part: number, zone: number): BufferGeometry {
  const ng = g.index ? g.toNonIndexed() : g;
  const n = ng.getAttribute('position').count;
  ng.setAttribute('part', new BufferAttribute(new Float32Array(n).fill(part), 1));
  ng.setAttribute('zone', new BufferAttribute(new Float32Array(n).fill(zone), 1));
  ng.deleteAttribute('uv');
  return ng;
}

/** tapered limb between two heights */
function limb(r0: number, r1: number, y0: number, y1: number, x: number, segs = 8): BufferGeometry {
  const g = new CylinderGeometry(r1, r0, y1 - y0, segs, 2);
  g.translate(x, (y0 + y1) / 2, 0);
  return g;
}

function lathe(profile: Array<[number, number]>, depth: number, segs = 14): BufferGeometry {
  const g = new LatheGeometry(profile.map(([r, y]) => new Vector2(r, y)), segs);
  g.scale(1, 1, depth);
  return g;
}

type Wardrobe = 'suit' | 'dress' | 'coat';

/** detail 1 = full; lower values reduce the radial segments (the silhouette at walking distance barely changes) */
function figure(w: Wardrobe, detail = 1): BufferGeometry {
  const parts: BufferGeometry[] = [];
  const n = (full: number, min: number) => Math.max(min, Math.round(full * detail));
  const ls = n(8, 5);
  const broad = w === 'dress' ? 0.9 : 1;
  // torso: hips → waist → chest → shoulders (lathe, flattened front to back)
  const torso = lathe(
    [
      [0.0, 0.86],
      [0.15 * (w === 'dress' ? 1.05 : 1), 0.88],
      [0.16 * (w === 'dress' ? 1.06 : 1), 0.98],
      [0.135 * broad, 1.1],
      [0.155 * broad, 1.24],
      [0.17 * broad, 1.36],
      [0.15 * broad, 1.44],
      [0.07, 1.49],
      [0.0, 1.5],
    ],
    0.68,
    n(14, 8),
  );
  parts.push(tag(torso, P.body, Z.top));
  // neck and head (head ≈ 0.233 m tall, 7.5 heads)
  parts.push(tag(limb(0.052, 0.047, 1.47, 1.56, 0, ls), P.body, Z.skin));
  const head = new SphereGeometry(0.1, n(16, 10), n(12, 7));
  head.scale(0.88, 1.16, 1.0);
  head.translate(0, 1.64, 0.008);
  parts.push(tag(head, P.body, Z.skin));
  const hair = new SphereGeometry(0.106, n(14, 9), n(10, 6), 0, Math.PI * 2, 0, Math.PI * (w === 'dress' ? 0.72 : 0.5));
  hair.scale(0.9, 1.1, 1.02);
  hair.translate(0, 1.655, -0.006);
  parts.push(tag(hair, P.body, Z.hair));
  if (w === 'dress') {
    const long = new CylinderGeometry(0.085, 0.1, 0.26, n(12, 7), 1, true, Math.PI * 0.5, Math.PI);
    long.translate(0, 1.5, -0.03);
    parts.push(tag(long, P.body, Z.hair));
  }
  // legs: thigh pivots at the hip, shin at the knee
  for (const [side, thigh, shin] of [
    [-1, P.thighL, P.shinL],
    [1, P.thighR, P.shinR],
  ] as const) {
    const x = side * J.hipX;
    const legZone = w === 'dress' ? Z.skin : Z.bottom;
    parts.push(tag(limb(0.088, 0.064, J.knee, J.hip + 0.02, x, ls), thigh, w === 'dress' ? Z.bottom : Z.bottom));
    parts.push(tag(limb(0.062, 0.042, 0.09, J.knee + 0.02, x, ls), shin, legZone));
    const shoe = new SphereGeometry(0.06, n(10, 6), n(6, 4));
    shoe.scale(0.82, 0.62, 2.05);
    shoe.translate(x, 0.045, 0.045);
    parts.push(tag(shoe, shin, Z.shoe));
  }
  // skirt / coat hem hangs from the hips (rides with the body)
  if (w === 'dress') {
    const skirt = lathe([[0.16, 0.9], [0.19, 0.72], [0.23, 0.52], [0.0, 0.52]], 0.8, n(14, 8));
    parts.push(tag(skirt, P.body, Z.bottom));
  } else if (w === 'coat') {
    const coat = lathe([[0.165, 0.9], [0.19, 0.7], [0.21, 0.45], [0.0, 0.45]], 0.74, n(14, 8));
    parts.push(tag(coat, P.body, Z.top));
  }
  // arms: upper arm at the shoulder, forearm and hand at the elbow
  for (const [side, upper, fore] of [
    [-1, P.upperL, P.foreL],
    [1, P.upperR, P.foreR],
  ] as const) {
    const x = side * J.shoulderX * broad;
    parts.push(tag(limb(0.047, 0.056, J.elbow, J.shoulder + 0.02, x, ls), upper, Z.top));
    parts.push(tag(limb(0.036, 0.044, 0.86, J.elbow + 0.02, x, ls), fore, w === 'dress' ? Z.skin : Z.top));
    const hand = new SphereGeometry(0.042, n(8, 5), n(6, 4));
    hand.scale(0.7, 1.35, 0.95);
    hand.translate(x, 0.8, 0);
    parts.push(tag(hand, fore, Z.skin));
  }
  return mergeGeometries(parts)!;
}

/** Vertex skinning. gait: x phase, y speed (0 = still), z pose (0 walk/stand, 1 sit), w idle seed. */
const SKIN_DECL = /* glsl */ `
uniform float gTime;
attribute float part;
attribute float zone;
attribute vec4 gait;
varying float vZone;
varying vec3 vTop; varying vec3 vBot; varying vec3 vSkin; varying vec3 vHair;
attribute vec3 cTop; attribute vec3 cBot; attribute vec3 cSkin; attribute vec3 cHair;
vec3 rotX(vec3 p, float py, float pz, float a){ float y = p.y - py; float z = p.z - pz; return vec3(p.x, py + y * cos(a) - z * sin(a), pz + y * sin(a) + z * cos(a)); }
`;
const SKIN_BODY = /* glsl */ `
  float walking = step(0.01, gait.y);
  float sitting = step(0.5, gait.z);
  float ph = gTime * 5.4 * gait.y + gait.x;
  bool isLeft = part == 1.0 || part == 2.0 || part == 5.0 || part == 6.0;
  float legPh = isLeft ? ph : ph + 3.14159;
  // legs
  if (part >= 1.0 && part <= 4.0) {
    bool shin = part == 2.0 || part == 4.0;
    float thighA = -0.4 * sin(legPh) * walking;
    float kneeA = (0.62 * max(0.0, sin(legPh - 1.4)) + 0.06) * walking;
    thighA = mix(thighA, -1.5, sitting);
    kneeA = mix(kneeA, 1.45, sitting);
    if (shin) transformed = rotX(transformed, ${J.knee.toFixed(3)}, 0.0, kneeA);
    transformed = rotX(transformed, ${J.hip.toFixed(3)}, 0.0, thighA);
  }
  // arms: counter-swing when walking, relaxed at rest, hands on the thighs when seated
  if (part >= 5.0) {
    bool fore = part == 6.0 || part == 8.0;
    float armPh = isLeft ? ph + 3.14159 : ph;
    float idle = sin(gTime * 0.7 + gait.w * 6.0) * 0.03;
    float shA = 0.32 * sin(armPh) * walking + idle * (1.0 - walking);
    float elA = -(0.22 + 0.18 * max(0.0, sin(armPh))) * walking - 0.12 * (1.0 - walking);
    shA = mix(shA, -0.35, sitting);
    elA = mix(elA, -0.9, sitting);
    if (fore) transformed = rotX(transformed, ${J.elbow.toFixed(3)}, 0.0, elA);
    transformed = rotX(transformed, ${J.shoulder.toFixed(3)}, 0.0, shA);
  }
  // the body bobs with the stride, and settles onto a seat
  transformed.y += abs(cos(ph)) * 0.028 * walking;
  if (part == 0.0) transformed.x += sin(gTime * 0.5 + gait.w * 9.0) * 0.008 * (1.0 - walking) * (transformed.y - 0.9);
  transformed.y -= sitting * ${(J.hip - 0.47).toFixed(3)};
  transformed.z -= sitting * 0.05;
`;

function skin(sh: WebGLProgramParametersWithUniforms, timeU: { value: number }, colour: boolean): void {
  sh.uniforms.gTime = timeU;
  sh.vertexShader = sh.vertexShader
    .replace('#include <common>', `#include <common>\n${SKIN_DECL}`)
    .replace('#include <begin_vertex>', `#include <begin_vertex>\n${SKIN_BODY}\nvZone = zone; vTop = cTop; vBot = cBot; vSkin = cSkin; vHair = cHair;`);
  if (colour) {
    sh.fragmentShader = sh.fragmentShader
      .replace('#include <common>', '#include <common>\nvarying float vZone; varying vec3 vTop; varying vec3 vBot; varying vec3 vSkin; varying vec3 vHair;')
      .replace(
        '#include <color_fragment>',
        `#include <color_fragment>
        vec3 zc = vZone < 0.5 ? vSkin : vZone < 1.5 ? vTop : vZone < 2.5 ? vBot : vZone < 3.5 ? vec3(0.03) : vHair;
        diffuseColor.rgb = zc;`,
      )
      .replace(
        '#include <roughnessmap_fragment>',
        `#include <roughnessmap_fragment>
        roughnessFactor = vZone < 0.5 ? 0.55 : vZone > 2.5 && vZone < 3.5 ? 0.35 : 0.85;`,
      );
  }
}

interface Walker {
  walk: Walk;
  t: number;
  dir: 1 | -1;
  speed: number;
  len: number;
  lane: number;
}

interface Body {
  mesh: InstancedMesh;
  walkers: Array<{ i: number; w: Walker }>;
  scale: number[];
}

const SKIN_TONES = [0xf1d3bd, 0xe0b496, 0xc68e68, 0xa86f4c, 0x7d4e33, 0x5a3624, 0xd7a982];
const HAIR = [0x1a1512, 0x2b1d14, 0x3e2a1c, 0x6b4a2e, 0x9a7b55, 0x8a8580, 0x141414];
const TOPS = [0x1c1c1f, 0x2b2c30, 0x3d3a36, 0xd9d4ca, 0x5b5448, 0x22293a, 0x8b8275, 0xe9e6df, 0x4a3b2e, 0x6e6a62, 0x2f3b33, 0x7a4b3a];
const BOTTOMS = [0x1a1a1c, 0x24262b, 0x3b3833, 0x5e5850, 0x1f2633, 0xbfb6a6, 0x2a2622];

export class People {
  private bodies: Body[] = [];
  private m = new Matrix4();
  private q = new Quaternion();
  private p = new Vector3();
  private s = new Vector3(1, 1, 1);
  private up = new Vector3(0, 1, 0);
  private timeU = { value: 0 };

  constructor(scene: Scene, walks: Walk[], stations: Station[], count: number, detail = 1) {
    const rnd = mulberry32(2024);
    const mat = new MeshStandardMaterial({ color: 0xffffff, roughness: 0.82, metalness: 0 });
    mat.onBeforeCompile = (sh) => skin(sh, this.timeU, true);
    mat.customProgramCacheKey = () => 'people-v2';
    const depth = new MeshDepthMaterial({ depthPacking: RGBADepthPacking });
    depth.onBeforeCompile = (sh) => skin(sh, this.timeU, false);

    const wardrobes: Wardrobe[] = ['suit', 'dress', 'coat'];
    const nWalk = count;
    const nStation = stations.length;
    // assign every figure (walkers then stationed) a wardrobe
    const assign: Array<{ w: Wardrobe; walker?: Walker; station?: Station }> = [];
    for (let i = 0; i < nWalk; i++) {
      const walk = walks[Math.floor(rnd() * walks.length)];
      const len = Math.hypot(walk.b[0] - walk.a[0], walk.b[1] - walk.a[1]);
      assign.push({
        w: wardrobes[Math.floor(rnd() * 3)],
        walker: { walk, t: rnd(), dir: rnd() < 0.5 ? 1 : -1, speed: 1.1 + rnd() * 0.4, len, lane: (Math.floor(rnd() * 5) - 2) * 0.85 },
      });
    }
    for (let i = 0; i < nStation; i++) assign.push({ w: wardrobes[Math.floor(rnd() * 3)], station: stations[i] });

    const c = new Color();
    for (const w of wardrobes) {
      const list = assign.filter((a) => a.w === w);
      if (!list.length) continue;
      const geo = figure(w, detail);
      const n = list.length;
      const gait = new InstancedBufferAttribute(new Float32Array(n * 4), 4);
      const cols = { cTop: new Float32Array(n * 3), cBot: new Float32Array(n * 3), cSkin: new Float32Array(n * 3), cHair: new Float32Array(n * 3) };
      const pick = (arr: number[], target: Float32Array, i: number, k = 1) => {
        c.setHex(arr[Math.floor(rnd() * arr.length)]).multiplyScalar(k);
        target.set([c.r, c.g, c.b], i * 3);
      };
      const mesh = new InstancedMesh(geo, mat, n);
      mesh.customDepthMaterial = depth;
      const body: Body = { mesh, walkers: [], scale: [] };
      list.forEach((a, i) => {
        pick(TOPS, cols.cTop, i);
        pick(BOTTOMS, cols.cBot, i);
        pick(SKIN_TONES, cols.cSkin, i, 0.85);
        pick(HAIR, cols.cHair, i);
        const sc = (w === 'dress' ? 0.93 : 0.98) + rnd() * 0.1;
        body.scale.push(sc);
        if (a.walker) {
          gait.setXYZW(i, rnd() * 6.28, a.walker.speed / 1.3, 0, rnd());
          body.walkers.push({ i, w: a.walker });
        } else if (a.station) {
          const st = a.station;
          gait.setXYZW(i, 0, 0, st.pose === 'sit' ? 1 : 0, rnd());
          this.q.setFromAxisAngle(this.up, st.heading);
          this.p.set(st.x, (st.y ?? 0) + 0.02, st.z);
          this.s.setScalar(sc);
          mesh.setMatrixAt(i, this.m.compose(this.p, this.q, this.s));
        }
      });
      geo.setAttribute('gait', gait);
      for (const [k, v] of Object.entries(cols)) geo.setAttribute(k, new InstancedBufferAttribute(v, 3));
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      mesh.frustumCulled = false;
      scene.add(mesh);
      this.bodies.push(body);
    }
    this.update(0, 0);
  }

  update(dt: number, time: number): void {
    this.timeU.value = time;
    for (const body of this.bodies) {
      for (const { i, w } of body.walkers) {
        w.t += (w.dir * w.speed * dt) / w.len;
        if (w.t > 1 || w.t < 0) {
          w.dir = w.dir === 1 ? -1 : 1;
          w.t = Math.min(1, Math.max(0, w.t));
        }
        const { a, b } = w.walk;
        const x = a[0] + (b[0] - a[0]) * w.t;
        const z = a[1] + (b[1] - a[1]) * w.t;
        const nx = -(b[1] - a[1]) / w.len;
        const nz = (b[0] - a[0]) / w.len;
        const lane = w.lane;
        this.p.set(x + nx * lane, (w.walk.y ?? 0) + 0.02, z + nz * lane);
        const heading = Math.atan2((b[0] - a[0]) * w.dir, (b[1] - a[1]) * w.dir);
        this.q.setFromAxisAngle(this.up, heading);
        this.s.setScalar(body.scale[i]);
        body.mesh.setMatrixAt(i, this.m.compose(this.p, this.q, this.s));
      }
      body.mesh.instanceMatrix.needsUpdate = true;
    }
  }
}
