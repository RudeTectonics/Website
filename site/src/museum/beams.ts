/**
 * Shafts of sun made visible (30 December 2026, after the owner's "Interior Museum Inspiration" images). The bake lays
 * the sun on the floors and walls; here the same light is seen falling through the air as a faint haze.
 *
 * Each shaft is the opening it comes through (a rectangle or a circle at the ceiling, from world.json's "beams",
 * written by tools/museum/museum4.py) carried down along that room's sun to the floor: an oblique prism. Its bounding
 * box is drawn after the room has been composed; for each pixel the eye ray is cut exactly against the prism (in the
 * prism's own sheared frame it is a right box or cylinder) and against the scene's depth, so the haze stops at the
 * rock, the tables and the walls. Along that chord the haze is gathered in a few dithered steps: softer at the edges,
 * fuller near the opening and thinner toward the floor, broken by the shadows of the fins where the opening has
 * fins, stirred by a slow drift of air. Added to the displayed image (after tone mapping), so it is always a veil of
 * light and never darkens anything. Coordinates: Blender (x, y, z) = three.js (x, z, -y).
 */
import * as THREE from 'three';

export interface BeamDef {
  room: string;
  kind: 'box' | 'cyl';
  c: number[];          // centre of the opening (x, y), Blender
  h: number[];          // half sizes (box) or radius (cyl, h[0]) in metres
  z0: number;           // height of the opening (the shaft runs from here down to the floor, z 0)
  d: number[];          // the direction the light travels (unit), Blender
  slat?: { axis: number; period: number; phase: number; width: number };
  s: number;
}

/** how visible each room's haze is (the bake's light differs from room to room; tuned by eye) */
const GAIN: Record<string, number> = { pavilion: 1.0, architecture: 0.8, drum: 1.15, vision: 0.85 };
const COLOUR = new THREE.Color(1.0, 0.88, 0.72);

const VS = /* glsl */`
varying vec3 vW;
void main(){ vec4 w = modelMatrix * vec4(position, 1.0); vW = w.xyz; gl_Position = projectionMatrix * viewMatrix * w; }`;

const FS = (steps: number) => /* glsl */`
uniform sampler2D tDepth; uniform mat4 uInvProj, uCamWorld; uniform vec3 uCamPos; uniform vec2 uRes;
uniform float uKind, uZ0, uS, uTime, uGain; uniform vec2 uC, uH, uK; uniform vec4 uSlat; uniform vec3 uCol;
varying vec3 vW;
vec3 bl(vec3 t){ return vec3(t.x, -t.z, t.y); }                    // three.js -> Blender
float hash(vec3 p){ p = fract(p * 0.3183099 + 0.1); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
float vnoise(vec3 x){
  vec3 i = floor(x), f = fract(x); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(mix(hash(i), hash(i + vec3(1,0,0)), f.x), mix(hash(i + vec3(0,1,0)), hash(i + vec3(1,1,0)), f.x), f.y),
             mix(mix(hash(i + vec3(0,0,1)), hash(i + vec3(1,0,1)), f.x), mix(hash(i + vec3(0,1,1)), hash(i + vec3(1,1,1)), f.x), f.y), f.z);
}
void slab(float o, float d, float lo, float hi, inout float t0, inout float t1){
  if (abs(d) < 1e-6) { if (o < lo || o > hi) t1 = -1.0; return; }
  float a = (lo - o) / d, b = (hi - o) / d;
  t0 = max(t0, min(a, b)); t1 = min(t1, max(a, b));
}
void main(){
  vec2 suv = gl_FragCoord.xy / uRes;
  float dz = texture2D(tDepth, suv).x;
  vec4 vp = uInvProj * vec4(suv * 2.0 - 1.0, dz * 2.0 - 1.0, 1.0);
  vec3 wp = (uCamWorld * vec4(vp.xyz / vp.w, 1.0)).xyz;
  vec3 o = bl(uCamPos);
  vec3 r = normalize(bl(vW) - o);
  float tScene = dz >= 0.99999 ? 1e5 : length(bl(wp) - o);
  // the prism in its sheared frame: q (metres across the opening), h (metres below it)
  vec2 q0 = o.xy - uK * (uZ0 - o.z) - uC, qd = r.xy + uK * r.z;
  float h0 = uZ0 - o.z, hd = -r.z;
  float t0 = 0.0, t1 = 1e5;
  slab(h0, hd, 0.0, uZ0, t0, t1);
  if (uKind < 0.5) { slab(q0.x, qd.x, -uH.x, uH.x, t0, t1); slab(q0.y, qd.y, -uH.y, uH.y, t0, t1); }
  else {
    float A = dot(qd, qd), B = dot(q0, qd), C = dot(q0, q0) - uH.x * uH.x;
    float disc = B * B - A * C;
    if (A < 1e-8) { if (C > 0.0) t1 = -1.0; }
    else if (disc <= 0.0) t1 = -1.0;
    else { float sq = sqrt(disc); t0 = max(t0, (-B - sq) / A); t1 = min(t1, (-B + sq) / A); }
  }
  t1 = min(t1, tScene);
  if (t1 <= t0) discard;
  float dt = (t1 - t0) / float(${steps});
  float j = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453);
  float acc = 0.0;
  for (int i = 0; i < ${steps}; i++) {
    float t = t0 + (float(i) + j) * dt;
    vec2 q = q0 + t * qd; float h = h0 + t * hd;
    float e = uKind < 0.5 ? min(uH.x - abs(q.x), uH.y - abs(q.y)) : uH.x - length(q);
    float w = smoothstep(0.0, 0.18 + 0.02 * h, e);                       // the edge, a little softer further down
    if (uSlat.y > 0.0) {                                                    // the shadows of the fins, blurring with depth
      float v = (uSlat.x < 0.5 ? q.x + uC.x : q.y + uC.y);
      float f = abs(fract((v - uSlat.z) / uSlat.y + 0.5) - 0.5) * uSlat.y;
      float bl_ = 0.02 + 0.013 * h;
      w *= mix(0.12, 1.0, smoothstep(uSlat.w * 0.5 - bl_, uSlat.w * 0.5 + bl_, f));
    }
    float hh = h / uZ0;
    float prof = mix(1.0, 0.5, hh) * smoothstep(0.0, 0.05, hh);
    vec3 p = vec3(q + uC, h);
    float n = vnoise(p * 0.55 + vec3(0.0, uTime * 0.04, uTime * 0.025)) * 0.6 + vnoise(p * 1.7 - vec3(uTime * 0.05, 0.0, 0.0)) * 0.4;
    acc += w * prof * (0.55 + 0.9 * n);
  }
  acc *= dt;
  float a = 1.0 - exp(-acc * 0.035 * uS);
  gl_FragColor = vec4(uCol * a * uGain, 1.0);
}`;

const B2T = (x: number, y: number, z: number) => new THREE.Vector3(x, z, -y);

export class Beams {
  scene = new THREE.Scene();
  private mats: { m: THREE.ShaderMaterial; room: string }[] = [];
  private shared = {
    tDepth: { value: null as THREE.Texture | null },
    uInvProj: { value: new THREE.Matrix4() },
    uCamWorld: { value: new THREE.Matrix4() },
    uCamPos: { value: new THREE.Vector3() },
    uRes: { value: new THREE.Vector2(1, 1) },
    uTime: { value: 0 },
  };
  constructor(defs: BeamDef[], steps: number) {
    const fs = FS(steps);
    for (const b of defs) {
      const k = new THREE.Vector2(b.d[0] / -b.d[2], b.d[1] / -b.d[2]);
      // the prism's corners at the opening and at the floor, for its bounding box
      const r = b.kind === 'box' ? b.h : [b.h[0], b.h[0]];
      const box = new THREE.Box3();
      for (const [sx, sy] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) {
        const x = b.c[0] + sx * r[0], y = b.c[1] + sy * r[1];
        box.expandByPoint(B2T(x, y, b.z0));
        box.expandByPoint(B2T(x + k.x * b.z0, y + k.y * b.z0, 0));
      }
      const size = box.getSize(new THREE.Vector3()), centre = box.getCenter(new THREE.Vector3());
      const m = new THREE.ShaderMaterial({
        vertexShader: VS, fragmentShader: fs,
        uniforms: {
          ...this.shared,
          uKind: { value: b.kind === 'box' ? 0 : 1 }, uZ0: { value: b.z0 }, uS: { value: b.s }, uGain: { value: 0 },
          uC: { value: new THREE.Vector2(b.c[0], b.c[1]) }, uH: { value: new THREE.Vector2(r[0], r[1]) }, uK: { value: k },
          uSlat: { value: b.slat ? new THREE.Vector4(b.slat.axis, b.slat.period, b.slat.phase, b.slat.width) : new THREE.Vector4(0, 0, 0, 0) },
          uCol: { value: COLOUR.clone() },
        },
        side: THREE.BackSide, depthTest: false, depthWrite: false, transparent: true,
        blending: THREE.AdditiveBlending,
      });
      const mesh = new THREE.Mesh(new THREE.BoxGeometry(size.x + 0.02, size.y + 0.02, size.z + 0.02), m);
      mesh.position.copy(centre);
      mesh.frustumCulled = true;
      this.scene.add(mesh);
      this.mats.push({ m, room: b.room });
    }
  }
  get count() { return this.mats.length; }
  /** before drawing: the camera, the scene's depth, the time; `fade` 0..1 brings the haze in with the room */
  update(camera: THREE.PerspectiveCamera, depth: THREE.Texture, w: number, h: number, time: number, fade: number) {
    const s = this.shared;
    s.tDepth.value = depth;
    s.uInvProj.value.copy(camera.projectionMatrixInverse);
    s.uCamWorld.value.copy(camera.matrixWorld);
    s.uCamPos.value.setFromMatrixPosition(camera.matrixWorld);
    s.uRes.value.set(w, h);
    s.uTime.value = time;
    for (const { m, room } of this.mats) m.uniforms.uGain.value = (GAIN[room] ?? 1) * fade;
  }
}
