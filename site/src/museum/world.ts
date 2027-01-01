/**
 * The museum as real geometry (23 December 2026): the rooms exported from the Blender scene (tools/museum/bake4.py)
 * with their light and materials baked in Cycles, so a visitor can walk anywhere, stop in front of any work and look
 * at it from any angle, with nothing stretched or swapped as they move.
 *
 * Every surface shows its baked radiance (log-encoded in 8-bit textures), tone-mapped here with AgX as Blender does,
 * at an exposure that follows the room the visitor is in. The polished floors and the pools add a planar reflection,
 * the glass a faint sky sheen, the vegetation its own real-time light with a little wind. A collision grid (clearance
 * to the nearest wall, floor height, room) keeps the visitor on the floors and finds paths around obstacles.
 * Coordinates: Blender (x, y, z) = three.js (x, z, -y).
 */
import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js';
import type { FrameDef, StationDef } from './engine';
import { track, releaseAfterUpload } from './gpu';
import { SCENE_GLSL, HDRU, PROBE_U, PROBE_GLSL } from './post';

export interface WorldDef {
  version: number;
  encode: { r0: number; rmax: number };
  groups: { name: string; meshes: string[]; res: number; lightmap: string; lightmap_small: string; room: number; lightmap_x?: string; lightmap_x_small?: string }[];
  frames: FrameDef[];
  lines: (number | string)[][];
  sun_dir: number[];
  spawn: StationDef;
  stations: Record<string, StationDef>;
  room_ids: Record<string, number>;
  room_boxes: Record<string, number[]>;
  line_cams: Record<string, { loc: number[]; target: number[]; vfov: number }>;
  sky: { strength: number; horizon: number[]; mid: number[]; zenith: number[] };
  signs: Record<string, number[]>;
  luminous: { colour: number[]; strength: number };
  veg: { file: string; instances: { a: string; m: number[] }[] };
  grid: { file: string; cell: number; x0: number; y0: number; w: number; h: number };
  grid_up?: { file: string; hmax: number };
}

// AgX (Blender's default view transform), with its "Medium High Contrast" look approximated by a gentle contrast
// curve about mid grey. Input: linear scene radiance times exposure; output: display values.
const AGX = SCENE_GLSL;      // AgX, and tone(): linear radiance into the HDR target, or AgX where there is none (post.ts)

/** uniforms shared by every world material */
export const U = {
  uExposure: { value: 1.0 },
  uMirror: { value: 0.0 },        // 1 while drawing the reflection: linear output, nothing below the floor
  uTime: { value: 0.0 },
  uRefl: { value: null as THREE.Texture | null },
  uRes: { value: new THREE.Vector2(1, 1) },
  uHasRefl: { value: 0.0 },
  uCam: { value: new THREE.Vector3() },
  // fine surface detail laid over the baked light in world space (25 December 2026): concrete for the floors, a softer
  // grain for walls and ceilings (grey maps around 0.5, made from the scene's own CC0 textures)
  tDetF: { value: null as THREE.Texture | null },
  tDetW: { value: null as THREE.Texture | null },
  uDet: { value: 0.0 },
  // The Dark (31 December 2026; was Exhibition Mode): 0 daylight .. 1 the museum at night under its own lights. Every lit surface
  // blends its daylight bake (kept at uDayK) with its exhibition bake; sky, glass, water and the plants follow
  uMix: { value: 0.0 },
  uDayK: { value: 0.05 },
  uHDR: HDRU.uHDR,
};
/** the room's reflection probe (probes.ts), for the materials that reflect: the floors and the glass */
const PU = PROBE_U;

/** (3 January 2027) groups whose light maps stay at full size wherever the visitor is: the board-formed walls (small,
 *  seen from the whole garden) */
const ALWAYS_FULL = new Set(['bfwall']);

const VS = /* glsl */`
varying vec2 vUv; varying vec3 vW; varying vec3 vN;
void main(){ vUv = uv; vec4 w = modelMatrix * vec4(position, 1.0); vW = w.xyz; vN = normalize(mat3(modelMatrix) * normal); gl_Position = projectionMatrix * viewMatrix * w; }`;

function lmMaterial(lm: THREE.Texture, enc: WorldDef['encode'], floor: number, black: THREE.Texture) {
  return new THREE.ShaderMaterial({
    vertexShader: VS,
    fragmentShader: AGX + PROBE_GLSL + /* glsl */`
uniform sampler2D lm, lmx; uniform float uLogMax, uR0, uFloor, uMix, uDayK; uniform float uExposure, uMirror, uHasRefl; uniform sampler2D uRefl;
uniform vec2 uRes; uniform vec3 uCam; uniform sampler2D tDetF, tDetW; uniform float uDet; uniform float uBoard;
varying vec2 vUv; varying vec3 vW; varying vec3 vN;
float bhash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
// (3 January 2027) board-formed concrete at its real scale, over the baked light: boards 150 mm high laid level in
// staggered 2.4 m lengths, each with its own tone and the grain of the timber it was cast against, hairline joints
// between the boards, and the tie holes of the formwork on a 600 x 450 mm grid. The fine marks fade by pixel size so
// they never shimmer
float boardForm(vec3 w, vec3 n){
  float u = abs(n.x) > abs(n.z) ? w.z : w.x;           // along the wall
  float h = w.y / 0.15;                                 // in boards
  float bi = floor(h), bf = fract(h);
  float seg = floor((u + mod(bi, 3.0) * 0.8) / 2.4);
  float tone = bhash(vec2(bi, seg)) - 0.5;
  float grain = texture2D(tDetW, vec2(u * 0.55 + bi * 0.37, w.y * 7.0)).r - 0.5;
  float fw = fwidth(h) * 0.15 + 1e-5;                  // a pixel, in metres across the boards
  float jd = min(bf, 1.0 - bf) * 0.15;
  float joint = (1.0 - smoothstep(0.0012, 0.0012 + fw, jd)) * clamp(0.004 / fw, 0.0, 1.0);
  float su = fract((u + 0.3) / 0.6) - 0.5, sv = fract((w.y - 0.2) / 0.45) - 0.5;
  float td = length(vec2(su * 0.6, sv * 0.45));
  float fu = fwidth(td) + 1e-5;
  float hole = (1.0 - smoothstep(0.011, 0.011 + fu * 1.5, td)) * clamp(0.02 / (fu * 8.0), 0.0, 1.0);
  float ring = (1.0 - smoothstep(0.0, fu * 1.5, abs(td - 0.019))) * 0.5 * clamp(0.02 / (fu * 8.0), 0.0, 1.0);
  return 1.0 + tone * 0.13 + grain * 0.10 - joint * 0.28 - hole * 0.5 - ring * 0.12;
}
// (1 January 2027) the light maps are sampled with a cubic B-spline (four bilinear reads): bilinear sampling showed the
// texels as soft blocks up close ("pixelated walls"). The screen-space dither that used to be added here is gone: it
// stayed fixed on the screen while the walls moved beneath it, so the grain swam as the visitor walked; the bake already
// dithers the maps when it encodes them
vec4 cubicW(float v){ vec4 n = vec4(1.0, 2.0, 3.0, 4.0) - v; vec4 s = n * n * n; float x = s.x, y = s.y - 4.0 * s.x, z = s.z - 4.0 * s.y + 6.0 * s.x;
  return vec4(x, y, z, 6.0 - x - y - z) * (1.0 / 6.0); }
// the four reads take the gradients of the light-map coordinates themselves (textureGrad): computed coordinates jump at
// texel borders, and with their own derivatives the GPU would pick a far mip level there and draw thin seams
vec3 bicubic(sampler2D t, vec2 uv, vec2 gx, vec2 gy){
  vec2 ts = vec2(textureSize(t, 0)), its = 1.0 / ts;
  uv = uv * ts - 0.5;
  vec2 f = fract(uv); uv -= f;
  vec4 xc = cubicW(f.x), yc = cubicW(f.y);
  vec4 c = uv.xxyy + vec2(-0.5, 1.5).xyxy;
  vec4 sm = vec4(xc.xz + xc.yw, yc.xz + yc.yw);
  vec4 o = (c + vec4(xc.yw, yc.yw) / sm) * its.xxyy;
  vec3 s0 = textureGrad(t, o.xz, gx, gy).rgb, s1 = textureGrad(t, o.yz, gx, gy).rgb, s2 = textureGrad(t, o.xw, gx, gy).rgb, s3 = textureGrad(t, o.yw, gx, gy).rgb;
  float sx = sm.x / (sm.x + sm.y), sy = sm.z / (sm.z + sm.w);
  return mix(mix(s3, s2, sx), mix(s1, s0, sx), sy);
}
void main(){
  vec2 gx = dFdx(vUv), gy = dFdy(vUv);                    // before any discard: derivatives need the whole quad
  if (uMirror > 0.5 && vW.y < -0.02) discard;
  vec3 v = bicubic(lm, vUv, gx, gy);
  vec3 r = uR0 * (exp2(max(v, 0.0) * uLogMax) - 1.0);
  if (uMix > 0.0) {
    vec3 x = bicubic(lmx, vUv, gx, gy);
    r = r * mix(1.0, uDayK, uMix) + uR0 * (exp2(max(x, 0.0) * uLogMax) - 1.0) * uMix;
  }
  float dist = length(uCam - vW);
  float near = uDet * (1.0 - smoothstep(16.0, 46.0, dist));      // detail fades out before it could shimmer
  if (uFloor > 0.0) {
    // white polished concrete, matte-satin: its aggregate and trowel grain at two scales (no visible repeat), a
    // broad cloud of tone, and at grazing angles only the faintest sheen of the room's light (no mirror)
    // (26 December 2026) white, with a very light gloss that shows the light falling on it but reflects nothing:
    // the floor's own grain kept faint, and a soft lift of its baked light toward the eye at low angles
    // (1 January 2027) matte-to-satin: the grazing lift is almost gone (it read as a sheen), and the concrete carries a
    // fine grain and a broad, soft variation of tone at its real scale (no visible repeat)
    float f1 = texture2D(tDetF, vW.xz / 1.7).r, f2 = texture2D(tDetF, vW.xz / 7.9 + 0.37).r, f3 = texture2D(tDetF, vW.xz / 31.0 + 0.71).r;
    float dF = (f1 - 0.5) * 0.4 + (f2 - 0.5) * 0.6;
    r *= (1.0 + dF * 0.06 * near) * (1.0 + (f3 - 0.5) * 0.05);
    vec3 V = normalize(uCam - vW);
    float F = pow(1.0 - clamp(V.y, 0.0, 1.0), 5.0);
    r *= 1.0 + F * 0.06;
    // (2 January 2027) the room's reflection, exceptionally low: a matte-to-satin concrete gives back about 1% of
    // the room straight down and a few per cent toward grazing, very soft (the trowelled surface is not a plane), so
    // it answers the light of the windows and fittings without ever reading as gloss
    float pw = probeIn(vW);
    if (pw > 0.0) {
      vec3 N = normalize(vec3((f1 - 0.5) * 0.05, 1.0, (f2 - 0.5) * 0.05));
      float Fr = (0.01 + 0.07 * pow(1.0 - clamp(dot(N, V), 0.0, 1.0), 5.0)) * pw;
      r = r * (1.0 - Fr) + probeLight(vW, reflect(-V, N), 4.2) * Fr;
    }
  } else if (uBoard > 0.0) {
    vec3 n = normalize(vN);
    r *= mix(1.0, boardForm(vW, n), 1.0 - abs(n.y));
  } else if (near > 0.0 && false) {
    // walls and ceilings: a soft grain, projected along the surface's own axis
    vec3 n = abs(normalize(vN));
    vec3 wb = pow(n, vec3(4.0)); wb /= max(1e-4, wb.x + wb.y + wb.z);
    float g = texture2D(tDetW, vW.zy / 2.3).r * wb.x + texture2D(tDetW, vW.xz / 2.3).r * wb.y + texture2D(tDetW, vW.xy / 2.3).r * wb.z;
    r *= 1.0 + (g - 0.5) * 0.12 * near;
  }
  gl_FragColor = uMirror > 0.5 ? vec4(r * uExposure, 1.0) : vec4(tone(r * uExposure), 1.0);
}`,
    uniforms: { lm: { value: lm }, lmx: { value: black }, uLogMax: { value: Math.log2(1 + enc.rmax / enc.r0) }, uR0: { value: enc.r0 }, uFloor: { value: floor }, uBoard: { value: 0 }, ...U, ...PU },
    side: THREE.DoubleSide,
  });
}

/** moss, mounds and rocks: their light baked into the vertices, log-encoded like the light maps */
function vertexLitMaterial(enc: WorldDef['encode']) {
  return new THREE.ShaderMaterial({
    vertexShader: /* glsl */`
varying vec3 vCol; varying vec3 vW;
void main(){
#if defined(USE_COLOR_ALPHA)
  vCol = color.rgb;
#elif defined(USE_COLOR)
  vCol = color;
#else
  vCol = vec3(0.3);
#endif
  vec4 w = modelMatrix * vec4(position, 1.0); vW = w.xyz; gl_Position = projectionMatrix * viewMatrix * w; }`,
    fragmentShader: AGX + /* glsl */`
uniform float uLogMax, uR0, uExposure, uMirror, uMix, uDayK; varying vec3 vCol; varying vec3 vW;
void main(){
  if (uMirror > 0.5 && vW.y < -0.02) discard;
  vec3 r = uR0 * (exp2(vCol * uLogMax) - 1.0) * mix(1.0, uDayK * 1.6, uMix);
  gl_FragColor = uMirror > 0.5 ? vec4(r * uExposure, 1.0) : vec4(tone(r * uExposure), 1.0);
}`,
    uniforms: { uLogMax: { value: Math.log2(1 + enc.rmax / enc.r0) }, uR0: { value: enc.r0 }, ...U },
    vertexColors: true, side: THREE.DoubleSide,
  });
}

function skyMaterial(def: WorldDef) {
  const s = def.sky, sun = new THREE.Vector3(def.sun_dir[0], def.sun_dir[2], -def.sun_dir[1]).normalize().negate();
  return new THREE.ShaderMaterial({
    vertexShader: VS,
    fragmentShader: AGX + /* glsl */`
uniform vec3 cH, cM, cZ, sunDir; uniform float uStrength, uExposure, uMirror, uMix; uniform vec3 uCam;
varying vec2 vUv; varying vec3 vW;
void main(){
  vec3 d = normalize(vW - uCam);
  float t = 0.5 + 0.5 * d.y;
  // a pale haze at the horizon, the blue gathering within a few degrees above it (seen through the glazing and over
  // the garden wall, the sky reads as sky rather than as a white void); displayed a little below its baking strength
  vec3 c = t < 0.555 ? mix(cH, cM, smoothstep(0.5, 0.555, t)) : mix(cM, cZ, smoothstep(0.555, 0.86, t));
  vec3 r = c * uStrength * 0.72 + vec3(1.0, 0.95, 0.87) * (pow(max(dot(d, sunDir), 0.0), 900.0) * 60.0 + pow(max(dot(d, sunDir), 0.0), 18.0) * 0.35);
  // The Dark (2 January 2027, the owner's reference): a late evening sky, not night: a rich, natural orange glow along
  // the horizon, strongest to the west-north-west beyond the garden, rising through salmon and a dusky violet to deep
  // blue overhead, with faint streaks of stratus lit from below. It holds in the pond and the glazing.
  float el = d.y;
  vec2 hz = normalize(d.xz + vec2(1e-4));
  float west = 0.45 + 0.55 * pow(max(0.0, dot(hz, normalize(vec2(-0.8, -0.6)))), 1.5);
  // the orange stands well up the sky (seen over the green wall and through the canopy's openings), then salmon, a
  // dusky violet, and the deep blue only high overhead
  vec3 dusk = mix(vec3(0.95, 0.40, 0.12) * (0.55 + 0.8 * west), vec3(0.85, 0.36, 0.15) * (0.55 + 0.6 * west), smoothstep(0.0, 0.16, el));
  dusk = mix(dusk, vec3(0.58, 0.24, 0.20) * (0.7 + 0.4 * west), smoothstep(0.12, 0.3, el));
  dusk = mix(dusk, vec3(0.20, 0.10, 0.20), smoothstep(0.26, 0.48, el));
  dusk = mix(dusk, vec3(0.028, 0.035, 0.085), smoothstep(0.42, 0.75, el));
  dusk = mix(dusk, vec3(0.010, 0.013, 0.035), smoothstep(0.7, 0.98, el));
  if (el > 0.0 && el < 0.42) {
    vec2 q = vec2(atan(hz.y, hz.x) * 5.0, el * 34.0);
    float n = 0.0, a = 0.5;
    for (int i = 0; i < 4; i++) { vec2 f = fract(q), ii = floor(q); f = f * f * (3.0 - 2.0 * f);
      float h00 = fract(sin(dot(ii, vec2(127.1, 311.7))) * 43758.5), h10 = fract(sin(dot(ii + vec2(1, 0), vec2(127.1, 311.7))) * 43758.5);
      float h01 = fract(sin(dot(ii + vec2(0, 1), vec2(127.1, 311.7))) * 43758.5), h11 = fract(sin(dot(ii + vec2(1, 1), vec2(127.1, 311.7))) * 43758.5);
      n += a * mix(mix(h00, h10, f.x), mix(h01, h11, f.x), f.y); q = q * vec2(2.1, 1.7) + 3.1; a *= 0.5; }
    float cl = smoothstep(0.55, 0.8, n) * smoothstep(0.03, 0.08, el) * (1.0 - smoothstep(0.24, 0.42, el));
    dusk = mix(dusk, vec3(1.0, 0.46, 0.2) * (0.35 + 0.65 * west) * 0.75, cl * 0.6);
  }
  dusk *= 1.15;
  r = mix(r, el < -0.02 ? vec3(0.02, 0.016, 0.014) : dusk, uMix);
  gl_FragColor = uMirror > 0.5 ? vec4(r * uExposure, 1.0) : vec4(tone(r * uExposure), 1.0);
}`,
    uniforms: {
      cH: { value: new THREE.Vector3(...s.horizon) }, cM: { value: new THREE.Vector3(...s.mid) }, cZ: { value: new THREE.Vector3(...s.zenith) },
      sunDir: { value: sun }, uStrength: { value: s.strength }, ...U,
    },
    side: THREE.DoubleSide, depthWrite: false,     // double: the mirrored pass flips every winding
  });
}

function glassMaterial() {
  return new THREE.ShaderMaterial({
    vertexShader: VS,
    fragmentShader: AGX + PROBE_GLSL + /* glsl */`
uniform float uExposure, uMirror, uMix; uniform vec3 uCam; varying vec2 vUv; varying vec3 vW;
void main(){
  vec3 V = normalize(uCam - vW);
  vec3 N = normalize(cross(dFdx(vW), dFdy(vW)));
  if (dot(N, V) < 0.0) N = -N;
  float F = 0.04 + 0.96 * pow(1.0 - abs(dot(V, N)), 5.0);
  vec3 r = vec3(0.86, 0.9, 0.95) * 1.2 * mix(1.0, 0.06, uMix);
  // (2 January 2027) inside a room, the glass reflects that room (its probe): faintly by day, when the garden beyond
  // is as bright as the room; at night the lit gallery stands in its own dark windows
  float pw = probeIn(vW);
  float a = 0.035 + 0.55 * F;
  if (pw > 0.0 && uMirror < 0.5) { r = mix(r, probeLight(vW, reflect(-V, N), 0.5), pw); a = mix(a, mix(0.02, 0.08, uMix) + mix(0.16, 0.6, uMix) * F, pw); }
  vec3 c = uMirror > 0.5 ? r * uExposure : tone(r * uExposure);
  gl_FragColor = vec4(c, a);
}`,
    uniforms: { ...U, ...PU }, transparent: true, depthWrite: false, side: THREE.DoubleSide,
  });
}

function waterMaterial(sun: THREE.Vector3) {
  return new THREE.ShaderMaterial({
    vertexShader: VS,
    fragmentShader: AGX + /* glsl */`
uniform float uExposure, uMirror, uTime, uHasRefl, uMix; uniform sampler2D uRefl; uniform vec2 uRes; uniform vec3 uCam; uniform vec4 uBox;
uniform vec3 sunDir; uniform vec4 uGrid; uniform vec2 uGridN; uniform float uGridH;
varying vec2 vUv; varying vec3 vW;
// the slope of a*sin(k d.p + w t): one train of small waves
vec2 swell(vec2 p, vec2 d, float k, float w, float a){ return d * (a * k * cos(dot(p, d) * k + uTime * w)); }
void main(){
  vec3 V = normalize(uCam - vW);
  // (2 January 2027) a still reflecting pool: a few long, slow swells crossing at angles and a fine shiver from the
  // air, summed as slopes (no repeating texture); farther off the surface reads calmer, as it does
  vec2 p = vW.xz;
  // (2 January 2027, second pass) halved: the larger pond at grazing angles broke its reflections into zigzags
  vec2 g = swell(p, vec2(0.958, 0.287), 1.7, 0.8, 0.0027) + swell(p, vec2(-0.371, 0.928), 2.9, 1.2, 0.0016)
         + swell(p, vec2(0.659, -0.753), 5.3, 1.9, 0.0008) + swell(p, vec2(-0.981, -0.196), 9.7, 2.8, 0.00035)
         + swell(p, vec2(0.196, 0.981), 17.0, 4.1, 0.00018);
  g *= 1.0 - 0.6 * smoothstep(8.0, 40.0, length(uCam - vW));
  vec3 N = normalize(vec3(-g.x, 1.0, -g.y));
  float F = 0.02 + 0.98 * pow(1.0 - clamp(dot(N, V), 0.0, 1.0), 5.0);       // water: 2% straight down
  vec3 Rd = reflect(-V, N);
  vec3 sky = mix(vec3(0.62, 0.66, 0.68), vec3(0.3, 0.45, 0.72), smoothstep(0.0, 0.7, Rd.y));
  vec2 s = gl_FragCoord.xy / uRes;
  vec3 refl = uHasRefl > 0.5 ? textureLod(uRefl, s + N.xz * 0.4, 0.6).rgb : sky * 1.1;
  // the sun's glint (The Light): where a ripple turns the sun to the eye, a point of light (it blooms)
  refl += vec3(1.0, 0.95, 0.87) * pow(max(dot(Rd, sunDir), 0.0), 900.0) * 14.0 * (1.0 - uMix);      // (3 January 2027) softer on the calmer water
  // (2 January 2027, the owner: the water with a blue tint) a deep blue body, and the sky it holds a little bluer
  refl *= mix(vec3(0.86, 0.95, 1.06), vec3(0.62, 0.8, 1.05), uMix);
  vec3 r = mix(vec3(0.004, 0.018, 0.034), vec3(0.004, 0.024, 0.06), uMix) * (1.0 - F) + refl * max(F, 0.16) * mix(1.0, 0.2, uMix);
  // the lights in the water: a warm glow in the water around the foot of each planter of the grid (and a faint one
  // by day), brightest against the concrete, fading within a metre
  if (uGridN.x > 0.5) {
    vec2 q = vec2(vW.x, -vW.z);                                  // the grid is in the plan's (Blender) coordinates
    vec2 k = clamp(floor((q - uGrid.xy) / uGrid.zw + 0.5), vec2(0.0), uGridN - 1.0);
    vec2 c = uGrid.xy + k * uGrid.zw;
    vec2 dd = max(abs(q - c) - uGridH, 0.0);
    float d = length(dd);
    float glow = exp(-d / 0.28);
    r += vec3(1.0, 0.76, 0.46) * glow * mix(0.04, 0.85, uMix) + vec3(0.2, 0.5, 0.75) * exp(-d / 0.9) * mix(0.0, 0.05, uMix);
    // and a light set in the pond's floor at the middle of every cell of the grid: a soft pool of cool light seen
    // through the water (faint by day), the water around it bluer
    vec2 k2 = clamp(floor((q - uGrid.xy) / uGrid.zw), vec2(0.0), uGridN - 2.0);
    vec2 c2 = uGrid.xy + (k2 + 0.5) * uGrid.zw;
    float d2 = length(q - c2);
    r += vec3(0.42, 0.74, 1.0) * (exp(-d2 * d2 / 0.35) * mix(0.03, 0.55, uMix) + exp(-d2 / 1.6) * mix(0.004, 0.06, uMix));
  }
  // (1 January 2027) the pond's underwater light, in The Dark: a warm line under each long edge, glowing softly through
  // the dark water, and the faintest warmth across it
  if (uMix > 0.0 && uBox.y > uBox.x) {
    float dz = min(abs(vW.z - uBox.z), abs(vW.z - uBox.w));
    float inside = step(uBox.x, vW.x) * step(vW.x, uBox.y);
    r += vec3(1.0, 0.7, 0.4) * uMix * inside * (exp(-dz / 0.22) * 0.55 + 0.025);
  }
  gl_FragColor = uMirror > 0.5 ? vec4(r * uExposure, 1.0) : vec4(tone(r * uExposure), 1.0);
}`,
    uniforms: { ...U, uBox: { value: new THREE.Vector4(0, 0, 0, 0) }, sunDir: { value: sun },
      uGrid: { value: new THREE.Vector4(0, 0, 1, 1) }, uGridN: { value: new THREE.Vector2(0, 0) }, uGridH: { value: 1 } },
  });
}

function emissiveMaterial(col: number[], strength: number) {
  return new THREE.ShaderMaterial({
    vertexShader: VS,
    fragmentShader: AGX + /* glsl */`
uniform vec3 uCol; uniform float uExposure, uMirror; varying vec2 vUv; varying vec3 vW;
void main(){ vec3 r = uCol; gl_FragColor = uMirror > 0.5 ? vec4(r * uExposure, 1.0) : vec4(tone(r * uExposure), 1.0); }`,
    uniforms: { uCol: { value: new THREE.Vector3(col[0] * strength, col[1] * strength, col[2] * strength) }, ...U },
    side: THREE.DoubleSide,
  });
}

/** standard (lit) materials of the plants: their output goes through the same exposure and AgX, and they sway.
 *  31 December 2026 (pre-launch): leaves let the sun through (a soft glow where a leaf stands against the light), every
 *  plant differs a little in tone (no two clumps alike), foliage darkens toward the ground (the contact shade a scan
 *  carries in its own lighting), and far planting takes on a trace of the air between */
function patchPlant(m: THREE.MeshStandardMaterial, uplight = false) {
  m.onBeforeCompile = (sh) => {
    sh.uniforms.uExposure = U.uExposure; sh.uniforms.uMirror = U.uMirror; sh.uniforms.uTime = U.uTime; sh.uniforms.uCam = U.uCam;
    sh.uniforms.uMix = U.uMix; sh.uniforms.uHDR = U.uHDR;
    sh.uniforms.uUp = { value: uplight ? 1 : 0 };
    sh.vertexShader = 'uniform float uTime;\nvarying vec3 vPW; varying float vTint; varying vec3 vBase;\n' + sh.vertexShader.replace('#include <begin_vertex>', /* glsl */`
#include <begin_vertex>
{
  vec4 wp = modelMatrix * vec4(transformed, 1.0);
#ifdef USE_INSTANCING
  wp = modelMatrix * instanceMatrix * vec4(transformed, 1.0);
  vec3 o = (modelMatrix * instanceMatrix * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
  vTint = fract(sin(dot(o.xz, vec2(12.9898, 78.233))) * 43758.5453);
  vBase = o;
#else
  vTint = 0.5;
  vBase = (modelMatrix * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
#endif
  float h = max(0.0, transformed.y);
  float k = 0.012 * h * h / (1.0 + 0.08 * h * h);
  // wind: a slow sway, and a quicker flutter at the tips, gusting
  float g = 0.75 + 0.25 * sin(uTime * 0.23 + wp.x * 0.05);
  transformed.x += g * (k * sin(uTime * 1.1 + wp.x * 0.35 + wp.z * 0.21) + 0.004 * h * sin(uTime * 3.7 + wp.y * 2.1 + wp.x));
  transformed.z += g * (k * 0.7 * cos(uTime * 0.9 + wp.x * 0.27) + 0.003 * h * cos(uTime * 3.1 + wp.y * 1.7));
  vPW = wp.xyz;
}`);
    sh.fragmentShader = 'uniform float uExposure, uMirror, uMix, uUp; uniform vec3 uCam; varying vec3 vPW; varying float vTint; varying vec3 vBase;\n' + AGX + '\n' + sh.fragmentShader
      .replace('#include <color_fragment>', /* glsl */`#include <color_fragment>
  diffuseColor.rgb *= mix(vec3(0.86, 0.9, 0.84), vec3(1.1, 1.06, 0.95), vTint);`)
      // (1 January 2027) leaves are alpha-tested cards: in the texture's smaller mipmaps their alpha averages away and
      // distant foliage thinned to bare branches. Alpha is raised with the mip level, so a crown keeps its density
      .replace('#include <alphatest_fragment>', /* glsl */`
#ifdef USE_MAP
  {
    vec2 ts = vec2(textureSize(map, 0));
    vec2 ddx = dFdx(vMapUv * ts), ddy = dFdy(vMapUv * ts);
    float lod = max(0.0, 0.5 * log2(max(dot(ddx, ddx), dot(ddy, ddy))));
    diffuseColor.a *= 1.0 + lod * 0.32;
  }
#endif
#include <alphatest_fragment>`)
      .replace('#include <opaque_fragment>', /* glsl */`
#if NUM_DIR_LIGHTS > 0
  {
    vec3 Vv = normalize(vViewPosition);
    float back = pow(clamp(-dot(Vv, directionalLights[0].direction), 0.0, 1.0), 3.0);   // the light behind the leaf
    outgoingLight += diffuseColor.rgb * mix(vec3(0.9, 1.0, 0.55), vec3(0.86, 0.9, 0.8), uUp) * directionalLights[0].color * back * 0.22;
  }
#endif
  outgoingLight *= mix(0.62, 1.0, smoothstep(0.0, 0.9, vPW.y));
  // (1 January 2027) The Dark: the discreet uplights at each olive's foot: a warm wash up the trunk and the crown's
  // underside, falling off with height and with distance from the trunk
  if (uUp > 0.5 && uMix > 0.0) {
    float hh = max(0.0, vPW.y - vBase.y), rr = length(vPW.xz - vBase.xz);
    // (2 January 2027) stronger and wider: the trunks and the crowns' undersides glow, as in the owner's reference
    float up = uMix * exp(-hh * 0.2) * exp(-rr * rr * 0.075);
    outgoingLight += diffuseColor.rgb * vec3(1.0, 0.72, 0.42) * up * 6.0;
  }
  {
    float d = length(vPW - uCam);
    vec3 air = mix(vec3(0.70, 0.74, 0.80), vec3(0.012, 0.016, 0.028), uMix);
    outgoingLight = mix(outgoingLight, air, (1.0 - exp(-max(0.0, d - 25.0) * 0.006)) * 0.45);
  }
#include <opaque_fragment>`)
      .replace('#include <tonemapping_fragment>',
        'gl_FragColor.rgb = uMirror > 0.5 ? gl_FragColor.rgb * uExposure : tone(gl_FragColor.rgb * uExposure);');
  };
  m.needsUpdate = true;
}

// ------------------------------------------------------------------------------------------------ the collision grid

async function gridPixels(url: string) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${url}: ${r.status}`);
  const bm = await createImageBitmap(await r.blob(), { colorSpaceConversion: 'none', premultiplyAlpha: 'none' });
  const c = new OffscreenCanvas(bm.width, bm.height);
  const g = c.getContext('2d', { willReadFrequently: true })!;
  g.drawImage(bm, 0, 0);
  const d = g.getImageData(0, 0, bm.width, bm.height).data;
  bm.close();
  return d;
}

/**
 * The collision grid. Since 1 January 2027 it has two levels on one lattice: the ground (level 0) and the upper level
 * (level 1: the Art gallery's mezzanine, its stair, the bridge and the balcony in the installation chamber). Where the
 * two meet (the stair's foot) both have floor at the same height, and a body passes from one to the other by keeping
 * to the floor nearest its feet. Every query takes the level (0 by default).
 */
export class Grid {
  data!: Uint8ClampedArray;
  up?: Uint8ClampedArray;
  upMax = 7.6;
  constructor(readonly d: WorldDef['grid']) {}
  async load(url: string, upUrl?: string, upMax?: number) {
    const [a, b] = await Promise.all([gridPixels(url), upUrl ? gridPixels(upUrl).catch((e) => { console.warn('[grid] upper level', e); return undefined; }) : Promise.resolve(undefined)]);
    this.data = a;
    this.up = b;
    if (upMax) this.upMax = upMax;
  }
  get levels() { return this.up ? 2 : 1; }
  private L(lv: number) { return lv && this.up ? this.up : this.data; }
  /** floor height of a level at the cell, NaN where that level has no floor */
  h(x: number, z: number, lv = 0) {
    const k = this.idx(x, z);
    if (k < 0) return NaN;
    if (lv) { const u = this.up; return u && u[k + 1] ? ((u[k + 1] - 1) / 254) * this.upMax : NaN; }
    return this.data[k + 1] ? this.data[k + 1] / 255 - 0.3 : NaN;
  }
  /** the level a body with its feet at height y, on level lv, stands on at (x, z): its own if that has floor near its
   *  feet there with room for radius r, else the other one; -1 if neither (a wall, an edge, a drop) */
  step(x: number, z: number, lv: number, y: number, r: number) {
    for (const L of lv ? [1, 0] : [0, 1]) {
      if (L >= this.levels) continue;
      const hh = this.h(x, z, L);
      if (!Number.isNaN(hh) && Math.abs(hh - y) < 0.5 && this.clearance(x, z, L) >= r) return L;
    }
    return -1;
  }
  /** the level whose floor at (x, z) lies nearest height y (0 where neither has floor) */
  levelNear(x: number, z: number, y: number) {
    let best = 0, bd = Infinity;
    for (let L = 0; L < this.levels; L++) { const hh = this.h(x, z, L); if (!Number.isNaN(hh) && Math.abs(hh - y) < bd) { bd = Math.abs(hh - y); best = L; } }
    return best;
  }
  /** a straight walk from a (on level la) to b keeps r from every edge, climbing stairs from level to level as the floor
   *  under the feet leads: the level it ends on, or -1 if it cannot be walked */
  trace(ax: number, az: number, la: number, bx: number, bz: number, r: number) {
    const L = Math.hypot(bx - ax, bz - az), n = Math.max(2, Math.ceil(L / (this.d.cell * 0.7)));
    let lv = la, y = this.floorAt(ax, az, la);
    for (let k = 0; k <= n; k++) {
      const t = k / n, x = ax + (bx - ax) * t, z = az + (bz - az) * t;
      const nl = this.step(x, z, lv, y, r);
      if (nl < 0) return -1;
      lv = nl;
      const hh = this.h(x, z, lv);
      if (!Number.isNaN(hh)) y = hh;
    }
    return lv;
  }
  /** index of the cell under a three.js point (x, -z are Blender x, y) */
  idx(x: number, z: number) {
    const i = Math.floor((x - this.d.x0) / this.d.cell), j = Math.floor((-z - this.d.y0) / this.d.cell);
    if (i < 0 || j < 0 || i >= this.d.w || j >= this.d.h) return -1;
    return ((this.d.h - 1 - j) * this.d.w + i) * 4;
  }
  clearance(x: number, z: number, lv = 0) { const k = this.idx(x, z); return k < 0 ? 0 : this.L(lv)[k] * 0.02; }
  /** a round obstacle the bake does not know (the suspended sculpture): the clearance around it is cut to the distance to
   *  its edge, exactly as the distance transform would have made it */
  addObstacle(x: number, z: number, r: number) {
    const c = this.d.cell, reach = r + 5.2;
    for (let dz = -reach; dz <= reach; dz += c) for (let dx = -reach; dx <= reach; dx += c) {
      const k = this.idx(x + dx, z + dz);
      if (k < 0) continue;
      const d = Math.hypot(dx, dz) - r;
      const v = Math.max(0, Math.round(d / 0.02));
      if (v < this.data[k]) this.data[k] = v;
    }
  }
  floor(x: number, z: number) { const k = this.idx(x, z); return k < 0 || !this.data[k + 1] ? 0 : this.data[k + 1] / 255 - 0.3; }
  room(x: number, z: number, lv = 0) { const k = this.idx(x, z); return k < 0 ? 0 : this.L(lv)[k + 2]; }

  /** smooth floor height (bilinear over the cells that are floor) */
  floorAt(x: number, z: number, lv = 0): number {
    const c = this.d.cell;
    let s = 0, n = 0;
    for (const [dx, dz] of [[-0.5, -0.5], [0.5, -0.5], [-0.5, 0.5], [0.5, 0.5]]) {
      const hh = this.h(x + dx * c, z + dz * c, lv);
      if (!Number.isNaN(hh)) { s += hh; n++; }
    }
    if (n) return s / n;
    return lv ? this.floorAt(x, z, 0) : 0;
  }

  /** a straight walk from a to b keeps at least r from every wall */
  clear(ax: number, az: number, bx: number, bz: number, r: number, lv = 0) {
    if (this.levels > 1) return this.trace(ax, az, lv, bx, bz, r) >= 0;
    const L = Math.hypot(bx - ax, bz - az), n = Math.max(2, Math.ceil(L / (this.d.cell * 0.7)));
    for (let k = 0; k <= n; k++) { const t = k / n; if (this.clearance(ax + (bx - ax) * t, az + (bz - az) * t) < r) return false; }
    return true;
  }

  /** the nearest point to (x, z) with clearance >= r, searching outward (null if none within maxR) */
  nearestFree(x: number, z: number, r: number, maxR = 6, lv = 0) {
    if (this.clearance(x, z, lv) >= r) return { x, z };
    const c = this.d.cell;
    for (let rad = c; rad <= maxR; rad += c) {
      const n = Math.max(8, Math.round((2 * Math.PI * rad) / c));
      let best: { x: number; z: number } | null = null, bd = 1e9;
      for (let k = 0; k < n; k++) {
        const a = (k / n) * Math.PI * 2, px = x + Math.cos(a) * rad, pz = z + Math.sin(a) * rad;
        if (this.clearance(px, pz, lv) >= r) { const d = Math.hypot(px - x, pz - z); if (d < bd) { bd = d; best = { x: px, z: pz }; } }
      }
      if (best) return best;
    }
    return null;
  }

  /** A* on a 0.2 m lattice over the cells with clearance >= r (on both levels, a node per cell and level; a step may
   *  change level where the floors meet), then pulled taut by line of sight */
  private comp?: { r: number; lab: Int32Array };
  private lat() {
    const S = 2, c = this.d.cell * S, W = Math.ceil(this.d.w / S), H = Math.ceil(this.d.h / S), N = W * H;
    return { S, c, W, H, N };
  }
  private nodeXZ(n: number) { const { c, W, N } = this.lat(), m = n % N; return [this.d.x0 + (m % W) * c, -(this.d.y0 + Math.floor(m / W) * c)]; }
  /** heights and clearances of every node, both levels (NaN height: no floor) */
  private nodes?: { r: number; h: Float32Array; ok: Uint8Array };
  private nodeData(r: number) {
    if (this.nodes && Math.abs(this.nodes.r - r) < 1e-3) return this.nodes;
    const { N } = this.lat(), lv = this.levels;
    const h = new Float32Array(N * lv), ok = new Uint8Array(N * lv);
    for (let L = 0; L < lv; L++) for (let m = 0; m < N; m++) {
      const [x, z] = this.nodeXZ(m), hh = this.h(x, z, L);
      h[L * N + m] = hh;
      ok[L * N + m] = !Number.isNaN(hh) && this.clearance(x, z, L) >= r ? 1 : 0;
    }
    this.nodes = { r, h, ok };
    return this.nodes;
  }
  /** neighbours of node n (cell and level) a body can step to: the 8 cells around on the same level, or on the other
   *  level where its floor is within a step of this one */
  private around(n: number, r: number, out: number[]) {
    const { W, H, N } = this.lat(), { h, ok } = this.nodeData(r), lv = this.levels;
    out.length = 0;
    const m = n % N, L = (n - m) / N, x = m % W, y = (m - x) / W, h0 = h[n];
    for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
      const xx = x + dx, yy = y + dy;
      if (xx < 0 || yy < 0 || xx >= W || yy >= H) continue;
      const mm = yy * W + xx;
      for (let L2 = 0; L2 < lv; L2++) {
        if ((dx === 0 && dy === 0) && L2 === L) continue;
        const k = L2 * N + mm;
        if (ok[k] && Math.abs(h[k] - h0) < 0.4) out.push(k);
      }
    }
    return out;
  }
  /** connected walkable areas (for a body of radius r), labelled once */
  private components(r: number) {
    if (this.comp && Math.abs(this.comp.r - r) < 1e-3) return this.comp.lab;
    const { N } = this.lat(), T = N * this.levels, { ok } = this.nodeData(r);
    const lab = new Int32Array(T).fill(-1), stack = new Int32Array(T), nb: number[] = [];
    let next = 0;
    for (let n0 = 0; n0 < T; n0++) {
      if (!ok[n0] || lab[n0] >= 0) continue;
      let sp = 0; stack[sp++] = n0; lab[n0] = next;
      while (sp) {
        const n = stack[--sp];
        for (const k of this.around(n, r, nb)) if (lab[k] < 0) { lab[k] = next; stack[sp++] = k; }
      }
      next++;
    }
    this.comp = { r, lab };
    return lab;
  }
  private toNode(x: number, z: number, lv: number) {
    const { c, W, H, N } = this.lat();
    const i = Math.round((x - this.d.x0) / c), j = Math.round((-z - this.d.y0) / c);
    return i < 0 || j < 0 || i >= W || j >= H ? -1 : lv * N + j * W + i;
  }
  /** whether two points lie in the same walkable area (no glass, wall or garden bed between them, by any route) */
  connected(ax: number, az: number, bx: number, bz: number, r: number, la = 0, lb = 0) {
    const lab = this.components(r), a = this.toNode(ax, az, la), b = this.toNode(bx, bz, lb);
    return a >= 0 && b >= 0 && lab[a] >= 0 && lab[a] === lab[b];
  }

  path(ax: number, az: number, bx: number, bz: number, r: number, la = 0, lb = 0): THREE.Vector2[] | null {
    const { c, W, N } = this.lat();
    if (la >= this.levels) la = 0;
    if (lb >= this.levels) lb = 0;
    const { ok, h } = this.nodeData(r);
    let s = this.toNode(ax, az, la);
    const g = this.toNode(bx, bz, lb);
    if (s < 0 || g < 0) return null;
    if (!ok[g]) return null;
    if (!ok[s]) {                                  // standing a little too close to something: start from the nearest free node
      const f = this.nearestFree(ax, az, r, 1.5, la); if (!f) return null; s = this.toNode(f.x, f.z, la);
      if (s < 0 || !ok[s]) return null;
    }
    { const lab = this.components(r); if (lab[s] < 0 || lab[s] !== lab[g]) return null; }   // unreachable: say so at once
    const T = N * this.levels;
    const gs = new Float32Array(T).fill(Infinity), from = new Int32Array(T).fill(-1), closed = new Uint8Array(T);
    const heap: [number, number][] = [];
    const push = (n: number, f: number) => { heap.push([f, n]); let i = heap.length - 1; while (i > 0) { const p = (i - 1) >> 1; if (heap[p][0] <= heap[i][0]) break; [heap[p], heap[i]] = [heap[i], heap[p]]; i = p; } };
    const pop = () => { const top = heap[0], end = heap.pop()!; if (heap.length) { heap[0] = end; let i = 0; for (;;) { const l = 2 * i + 1, rr = l + 1; let m = i; if (l < heap.length && heap[l][0] < heap[m][0]) m = l; if (rr < heap.length && heap[rr][0] < heap[m][0]) m = rr; if (m === i) break; [heap[m], heap[i]] = [heap[i], heap[m]]; i = m; } } return top; };
    const gm = g % N, gx = gm % W, gy = Math.floor(gm / W);
    const hf = (n: number) => { const m = n % N, dx = Math.abs((m % W) - gx), dy = Math.abs(Math.floor(m / W) - gy); return (Math.max(dx, dy) + 0.4142 * Math.min(dx, dy)) * c + Math.abs(h[n] - h[g]) * 0.5; };
    gs[s] = 0; push(s, hf(s));
    const nb: number[] = [];
    let found = false, iter = 0;
    while (heap.length && iter++ < 400000) {
      const [, n] = pop();
      if (closed[n]) continue;
      closed[n] = 1;
      if (n === g) { found = true; break; }
      const nm = n % N, nxl = nm % W, nyl = (nm - nxl) / W;
      for (const m of this.around(n, r, nb)) {
        if (closed[m]) continue;
        const mm = m % N, mx = mm % W, my = (mm - mx) / W;
        const w = (mx !== nxl && my !== nyl) ? 1.4142 : (mx !== nxl || my !== nyl ? 1 : 0.05);
        // a walk keeps to the middle of a doorway and away from walls: steps with less than a metre of room cost more
        const [px, pz] = this.nodeXZ(m), cl = this.clearance(px, pz, m >= N ? 1 : 0);
        const ng = gs[n] + w * c * (1 + 2.5 * Math.max(0, (0.9 - cl) / 0.9));
        if (ng < gs[m]) { gs[m] = ng; from[m] = n; push(m, ng + hf(m)); }
      }
    }
    if (!found) return null;
    const raw: THREE.Vector2[] = [], rawL: number[] = [];
    for (let n = g; n >= 0; n = from[n]) { const [x, z] = this.nodeXZ(n); raw.push(new THREE.Vector2(x, z)); rawL.push(n >= N ? 1 : 0); if (n === s) break; }
    raw.reverse(); rawL.reverse();
    raw[0] = new THREE.Vector2(ax, az);
    raw[raw.length - 1] = new THREE.Vector2(bx, bz);
    // pull taut: from each kept point, jump to the farthest point still in plain sight (and walkable from level to level
    // the same way: a line from the mezzanine never "sees" the floor below it)
    const out = [raw[0]];
    let i = 0;
    while (i < raw.length - 1) {
      let j = raw.length - 1;
      // taut, but with room to spare (0.6 m where the way allows it), so the line does not graze door jambs and corners
      const sight = (a: number, b: number) => {
        const lvEnd = this.levels > 1 ? this.trace(raw[a].x, raw[a].y, rawL[a], raw[b].x, raw[b].y, Math.max(r * 0.98, 0.6)) : (this.clear(raw[a].x, raw[a].y, raw[b].x, raw[b].y, Math.max(r * 0.98, 0.6)) ? 0 : -1);
        return lvEnd >= 0 && lvEnd === rawL[b];
      };
      while (j > i + 1 && !sight(i, j)) j--;
      out.push(raw[j]);
      i = j;
    }
    return out;
  }
}

// ------------------------------------------------------------------------------------------------ the world

const B2T = new THREE.Matrix4().set(1, 0, 0, 0, 0, 0, 1, 0, 0, -1, 0, 0, 0, 0, 0, 1);   // Blender -> three.js
const T2B = B2T.clone().invert();

export class World {
  scene = new THREE.Scene();
  grid: Grid;
  sky: THREE.Mesh;
  ready: Promise<void>;
  loaded = 0;                                  // light maps on the GPU
  total = 1;
  private mirrorRT?: THREE.WebGLRenderTarget;
  /** (1 January 2027) the mirror pass, for the garden's pond only: on while the visitor can see the water */
  reflect = false;
  private mirrorCam = new THREE.PerspectiveCamera();
  private floors: THREE.Object3D[] = [];
  /** every wall, floor and ceiling (for a click's ray to know where it first meets something solid) */
  readonly solids: THREE.Mesh[] = [];
  private rc = new THREE.Raycaster();
  /** how far along a ray the first solid surface lies (glass and water let it through), and whether that is a floor */
  raycastSolid(ray: THREE.Ray, far = 120) {
    this.rc.ray.copy(ray);
    this.rc.near = 0.05; this.rc.far = far;
    this.rc.layers.enableAll();
    const hit = this.rc.intersectObjects(this.solids, false)[0];
    if (!hit) return undefined;
    const n = hit.face ? hit.face.normal.clone().transformDirection(hit.object.matrixWorld) : new THREE.Vector3();
    return { distance: hit.distance, point: hit.point, floor: n.y > 0.6 };
  }
  readonly rooms = new Map<number, string>();
  private roomJobs = new Map<string, Promise<void>>();
  // light maps by room (25 December 2026): every room has its half-size map; only the room the visitor is in holds its
  // full-size one, so the GPU never carries more than one 4096 map (85 MB with mips) at a time
  private small = new Map<string, THREE.Texture>();
  private full = new Map<string, THREE.Texture>();
  private mats = new Map<string, THREE.ShaderMaterial[]>();
  private focusName?: string;
  private focusJob = 0;
  // The Dark's light maps: loaded when the mode is chosen (the room the visitor is in first, at the larger size),
  // freed when daylight returns; never on the GPU otherwise
  private xSmall = new Map<string, THREE.Texture>();
  private xFull = new Map<string, THREE.Texture>();
  private xOn = false;
  private black!: THREE.Texture;
  private vSun?: THREE.DirectionalLight;
  private vHemi?: THREE.HemisphereLight;
  private treeLights: THREE.PointLight[] = [];
  /** the visitor is in this room: its full-size light map comes in, the full maps of other rooms go back to half size */
  focus(name: string) {
    if (this.opts.small || name === this.focusName) return;
    this.focusName = name;
    if (this.xOn) this.focusX(name);
    const job = ++this.focusJob;
    for (const [n, t] of [...this.full]) {
      if (n === name || ALWAYS_FULL.has(n)) continue;
      const sm = this.small.get(n);
      const swap = (st: THREE.Texture) => { for (const m of this.mats.get(n) ?? []) m.uniforms.lm.value = st; t.dispose(); this.full.delete(n); };
      if (sm) swap(sm);
      else {
        const g = this.def.groups.find((q) => q.name === n);
        if (g) this.texture(this.base + g.lightmap_small).then((st) => { this.small.set(n, st); if (this.full.get(n) === t && this.focusName !== n) swap(st); }).catch(() => undefined);
      }
    }
    if (this.full.has(name)) return;
    const g = this.def.groups.find((q) => q.name === name);
    if (!g || g.lightmap === g.lightmap_small) return;
    this.texture(this.base + g.lightmap).then((t) => {
      if (job !== this.focusJob || this.focusName !== name) { t.dispose(); return; }
      this.full.set(name, t);
      for (const m of this.mats.get(name) ?? []) m.uniforms.lm.value = t;
      try { this.renderer.initTexture(t); } catch { /* uploaded at first sight */ }
    }).catch(() => undefined);
  }
  private setX(name: string, t: THREE.Texture) { for (const m of this.mats.get(name) ?? []) m.uniforms.lmx.value = t; }
  private loadX(name: string, full: boolean) {
    const g = this.def.groups.find((q) => q.name === name);
    const url = g && (full ? g.lightmap_x : g.lightmap_x_small);
    if (!url) return Promise.resolve();
    return this.texture(this.base + url).then((t) => {
      if (!this.xOn || (full && this.focusName !== name && !ALWAYS_FULL.has(name))) { t.dispose(); return; }
      const into = full ? this.xFull : this.xSmall, prev = into.get(name);
      into.set(name, t);
      if (!full && this.xFull.has(name)) return;           // the larger one is already showing
      this.setX(name, t);
      prev?.dispose();
      try { this.renderer.initTexture(t); } catch { /* uploaded at first sight */ }
    }).catch((e) => console.warn('[world] exhibition light map', name, e));
  }
  private focusX(name: string) {
    for (const [n, t] of [...this.xFull]) {
      if (n === name || ALWAYS_FULL.has(n)) continue;
      this.xFull.delete(n);
      const sm = this.xSmall.get(n);
      if (sm) this.setX(n, sm); else { this.setX(n, this.black); this.loadX(n, false); }
      t.dispose();
    }
    if (!this.xFull.has(name)) this.loadX(name, true);
  }
  /** The Dark chosen (or left): resolves when the room the visitor is in has its exhibition light */
  exhibition(on: boolean): Promise<void> {
    this.xOn = on;
    if (!on) return Promise.resolve();
    const here = this.focusName && !this.opts.small ? this.loadX(this.focusName, true) : Promise.resolve();
    for (const g of this.def.groups) if (g.lightmap_x_small && !this.xSmall.has(g.name)) this.loadX(g.name, !this.opts.small && ALWAYS_FULL.has(g.name));
    return here;
  }
  get hasExhibition() { return this.def.groups.some((g) => !!g.lightmap_x); }
  /** daylight is back and the fade is over: the exhibition maps leave the GPU */
  dropExhibition() {
    if (this.xOn) return;
    for (const t of [...this.xFull.values(), ...this.xSmall.values()]) t.dispose();
    this.xFull.clear(); this.xSmall.clear();
    for (const name of this.mats.keys()) this.setX(name, this.black);
  }
  /** the fade between the two lights, 0 The Light .. 1 The Dark */
  setMix(m: number) {
    U.uMix.value = m;
    if (this.vSun) this.vSun.intensity = 7.0 * (1 - 0.97 * m);
    if (this.vHemi) this.vHemi.intensity = 3.2 * (1 - 0.94 * m);
    for (const l of this.treeLights) { l.intensity = 34 * m; l.visible = m > 0.002; }
  }
  /** resolves when a group's light map is on the GPU */
  roomReady(name: string) { return this.roomJobs.get(name) ?? this.ready; }

  constructor(private base: string, readonly def: WorldDef, private renderer: THREE.WebGLRenderer,
    private opts: { small: boolean; reflections: boolean; vegetation: boolean }) {
    this.grid = new Grid(def.grid);
    for (const [k, v] of Object.entries(def.room_ids)) this.rooms.set(v, k);
    // inside the camera's far plane (400 m), drawn first and without depth, so it is always behind everything
    this.sky = new THREE.Mesh(new THREE.SphereGeometry(240, 48, 24), skyMaterial(def));
    this.sky.renderOrder = -1000;
    (this.sky.material as THREE.ShaderMaterial).depthTest = false;
    this.sky.frustumCulled = false;
    this.sky.frustumCulled = false;
    this.sky.renderOrder = -10;
    this.scene.add(this.sky);
    this.ready = this.load();
  }

  private async texture(url: string) {
    const decode = async () => {
      const r = await fetch(url);
      if (!r.ok) throw new Error(`${url}: ${r.status}`);
      // glTF texture coordinates start at the image's top-left: the image is uploaded as it is (no flip)
      return createImageBitmap(await r.blob(), { colorSpaceConversion: 'none', premultiplyAlpha: 'none' });
    };
    const bm = await decode();
    const t = new THREE.Texture(bm as unknown as HTMLImageElement);
    track(t, decode);                         // remade from its file if the GPU context is lost (gpu.ts)
    t.colorSpace = THREE.NoColorSpace;
    t.flipY = false;
    t.generateMipmaps = true;
    t.minFilter = THREE.LinearMipmapLinearFilter;
    t.magFilter = THREE.LinearFilter;
    t.anisotropy = Math.min(8, this.renderer.capabilities.getMaxAnisotropy());
    releaseAfterUpload(t);
    t.needsUpdate = true;
    return t;
  }

  private async load() {
    const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
    const [glb] = await Promise.all([loader.loadAsync(this.base + 'museum.glb'), this.grid.load(this.base + this.def.grid.file, this.def.grid_up ? this.base + this.def.grid_up.file : undefined, this.def.grid_up?.hmax)]);
    // the model keeps its own hierarchy: the compressed meshes carry their de-quantising transforms on their nodes
    this.scene.add(glb.scene);
    glb.scene.updateMatrixWorld(true);
    const find = (name: string) => {
      const out: THREE.Mesh[] = [];
      glb.scene.traverse((o) => { if ((o as THREE.Mesh).isMesh && (o.name === name || o.name.startsWith(name + '_') || o.parent?.name === name)) out.push(o as THREE.Mesh); });
      return out;
    };
    const black = new THREE.DataTexture(new Uint8Array([0, 0, 0, 255]), 1, 1);
    black.needsUpdate = true;
    this.black = black;
    // the rooms first in the order a visitor meets them; each shows as soon as its light map is on the GPU
    const order = ['pavilion', 'architecture', 'gallery', 'court', 'bfwall', 'vision', 'drum', 'exterior'];
    const groups = [...this.def.groups].sort((a, b) => order.indexOf(a.name) - order.indexOf(b.name));
    this.total = groups.length;
    const jobs: Promise<void>[] = [];
    for (const g of groups) {
      const meshes = g.meshes.flatMap((n) => find(n).map((m) => ({ m, floor: n.startsWith('F_') })));
      for (const { m } of meshes) this.solids.push(m);
      const mats = meshes.map(({ m, floor }) => {
        const mat = lmMaterial(black, this.def.encode, floor ? (g.name === 'architecture' ? 0.55 : 1.0) : 0, black);
        if (g.name === 'bfwall') mat.uniforms.uBoard.value = 1;
        m.material = mat;
        m.frustumCulled = true;
        if (floor) { m.layers.set(2); this.floors.push(m); }
        m.visible = false;
        return mat;
      });
      this.mats.set(g.name, mats);
      // the first room is loaded at full size straight away (the visit begins there); the others at half size
      const first = !this.opts.small && (g.name === 'pavilion' || ALWAYS_FULL.has(g.name));
      if (first && g.name === 'pavilion') this.focusName = 'pavilion';
      const job = this.texture(this.base + (first ? g.lightmap : g.lightmap_small)).then((t) => {
        (first ? this.full : this.small).set(g.name, t);
        for (const mat of mats) mat.uniforms.lm.value = t;
        try { this.renderer.initTexture(t); } catch { /* uploaded at first sight */ }
        for (const { m } of meshes) m.visible = true;
        this.loaded++;
      }).catch((e) => { console.warn('[world] light map', g.name, e); for (const { m } of meshes) m.visible = true; this.loaded++; });
      this.roomJobs.set(g.name, job);
      jobs.push(job);
    }
    const vmat = vertexLitMaterial(this.def.encode);
    for (const o of (this.def as WorldDef & { organic?: { mesh: string }[] }).organic ?? []) for (const m of find(o.mesh)) m.material = vmat;
    for (const m of find('glass')) { m.material = glassMaterial(); m.renderOrder = 5; m.layers.set(2); }
    for (const m of find('water')) {
      const wm = waterMaterial(new THREE.Vector3(this.def.sun_dir[0], this.def.sun_dir[2], -this.def.sun_dir[1]).normalize().negate());
      m.material = wm; m.layers.set(2); this.floors.push(m);
      m.geometry.computeBoundingBox();
      const bb = m.geometry.boundingBox!.clone().applyMatrix4(m.matrixWorld);
      wm.uniforms.uBox.value.set(bb.min.x, bb.max.x, bb.min.z, bb.max.z);
      const pond = (this.def as WorldDef & { pond?: { grid_x: number[]; grid_y: number[]; half: number } }).pond;
      if (pond && pond.grid_x.length > 1 && pond.grid_y.length > 1) {
        const gx = pond.grid_x, gy = pond.grid_y;
        wm.uniforms.uGrid.value.set(gx[0], gy[0], gx[1] - gx[0], gy[1] - gy[0]);
        wm.uniforms.uGridN.value.set(gx.length, gy.length);
        wm.uniforms.uGridH.value = pond.half;
      }
    }
    for (const m of find('luminous')) m.material = emissiveMaterial(this.def.luminous.colour, this.def.luminous.strength);
    if (this.opts.vegetation) jobs.push(this.loadVegetation().catch((e) => console.warn('[world] vegetation', e)));
    await Promise.all(jobs);
  }

  private async loadVegetation() {
    const sun = new THREE.DirectionalLight(new THREE.Color(1.0, 0.95, 0.87), 7.0);
    sun.position.set(-this.def.sun_dir[0], -this.def.sun_dir[2], this.def.sun_dir[1]).multiplyScalar(100);
    const hemi = new THREE.HemisphereLight(new THREE.Color(0.74, 0.8, 0.92), new THREE.Color(0.32, 0.31, 0.26), 3.2);
    this.scene.add(sun, sun.target, hemi);
    this.vSun = sun; this.vHemi = hemi;
    // The Dark: a warm uplight at the foot of each courtyard tree (as baked on the ground around them)
    for (const it of this.def.veg.instances) {
      if (!/^island_tree/.test(it.a) || it.m[7] > 17.5 || it.m[7] < 7) continue;     // (olives: lit in their own shader)
      const l = new THREE.PointLight(new THREE.Color(1.0, 0.8, 0.58), 0, 11, 2);
      l.position.set(it.m[3] + 0.7, 1.2, -(it.m[7] - 0.9));
      l.visible = false;
      this.treeLights.push(l);
      this.scene.add(l);
    }
    const glb = await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).loadAsync(this.base + this.def.veg.file);
    glb.scene.updateMatrixWorld(true);
    const protos = new Map<string, THREE.Mesh[]>();
    glb.scene.traverse((o) => {
      if (!(o as THREE.Mesh).isMesh) return;
      let p: THREE.Object3D | null = o;
      while (p && !p.name.startsWith('V_')) p = p.parent;
      if (!p) return;
      const a = p.name.slice(2).replace(/\.\d+$/, '');
      const m = o as THREE.Mesh;
      const mats = Array.isArray(m.material) ? m.material : [m.material];
      for (const mm of mats) {
        const sm = mm as THREE.MeshStandardMaterial;
        sm.side = THREE.DoubleSide;
        if (sm.transparent || sm.alphaTest > 0 || sm.map?.format === THREE.RGBAFormat) { sm.transparent = false; sm.alphaTest = Math.max(sm.alphaTest, 0.45); }
        sm.envMapIntensity = 0;
        patchPlant(sm, /^olive_/.test(a));
      }
      protos.set(a, [...(protos.get(a) ?? []), m]);
    });
    const byA = new Map<string, THREE.Matrix4[]>();
    for (const it of this.def.veg.instances) {
      // phones: the landscape beyond the garden's wall (the heaviest trees) is left out; the garden keeps every plant
      if (this.opts.small && it.m[7] > 23.5) continue;
      const mb = new THREE.Matrix4().fromArray(it.m).transpose();          // rows were written row by row
      byA.set(it.a, [...(byA.get(it.a) ?? []), B2T.clone().multiply(mb).multiply(T2B)]);
    }
    for (const [a, ms] of byA) {
      for (const m of protos.get(a) ?? []) {
        const im = new THREE.InstancedMesh(m.geometry, m.material, ms.length);
        const local = m.matrixWorld.clone();
        ms.forEach((M, i) => im.setMatrixAt(i, M.clone().multiply(local)));
        im.instanceMatrix.needsUpdate = true;
        im.computeBoundingSphere();
        this.scene.add(im);
      }
    }
  }

  /** the reflection of everything above the floor, drawn from the camera mirrored in the floor plane */
  update(camera: THREE.PerspectiveCamera, w: number, h: number, time: number) {
    U.uTime.value = time;
    U.uCam.value.copy(camera.position);
    this.sky.position.copy(camera.position);
    U.uRes.value.set(w, h);
    if (!this.opts.reflections && !this.reflect) { U.uHasRefl.value = 0; return; }
    const div = this.opts.small ? 3 : 2;
    const rw = Math.max(2, Math.round(w / div)), rh = Math.max(2, Math.round(h / div));
    if (!this.mirrorRT || this.mirrorRT.width !== rw || this.mirrorRT.height !== rh) {
      this.mirrorRT?.dispose();
      this.mirrorRT = new THREE.WebGLRenderTarget(rw, rh, { type: THREE.HalfFloatType, generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter, depthBuffer: true });
    }
    const mc = this.mirrorCam;
    mc.copy(camera);
    const flip = new THREE.Matrix4().makeScale(1, -1, 1);
    mc.matrixWorld.copy(flip).multiply(camera.matrixWorld);
    mc.matrixWorldInverse.copy(mc.matrixWorld).invert();
    mc.matrixAutoUpdate = false;
    mc.layers.set(0);
    U.uMirror.value = 1;
    U.uHasRefl.value = 0;
    const prev = this.renderer.getRenderTarget();
    this.renderer.setRenderTarget(this.mirrorRT);
    this.renderer.setClearColor(0, 1);
    this.renderer.clear();
    this.sky.position.set(camera.position.x, -camera.position.y, camera.position.z);
    U.uCam.value.copy(this.sky.position);         // the mirrored eye
    this.renderer.render(this.scene, mc);
    this.sky.position.copy(camera.position);
    U.uCam.value.copy(camera.position);
    this.renderer.setRenderTarget(prev);
    U.uMirror.value = 0;
    // the mirrored image is upside down in screen space: flipped back in the floor shader by sampling it as is,
    // because the mirrored camera's projection already flips it
    U.uRefl.value = this.mirrorRT.texture;
    U.uHasRefl.value = 1;
  }

  /** the room a point lies in (by the grid), as its name */
  roomAt(x: number, z: number) { return this.rooms.get(this.grid.room(x, z)) ?? ''; }
}
