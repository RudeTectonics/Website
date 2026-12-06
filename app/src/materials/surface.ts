import type { MeshStandardMaterial, WebGLProgramParametersWithUniforms } from 'three';

/**
 * Shader-level refinements layered onto the procedural PBR textures (Phase 1.1, DESIGN_BIBLE III.3).
 *
 * - macroVariation: breaks texture repetition on large surfaces with world-space, low-frequency tone and
 *   roughness variation, per-formwork-panel tone shifts and faint vertical weathering — all in metres, so a
 *   54 m wall and a 2 m bench read as the same material at different scales.
 * - interiorDepth: glazing with depth. The lit interior layer is sampled with a parallax offset behind the
 *   glass plane (rooms read as volumes, not stickers), and every window cell gets its own lighting level and
 *   colour temperature (2700–3500 K), so no two façades share a lighting pattern.
 *
 * Both work in the object space the world-UV projection uses (materials/uv.ts), so they follow buildings
 * that are rotated into place.
 */

const NOISE = /* glsl */ `
float pxh(vec2 p){ p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float pxn(vec2 p){ vec2 i = floor(p); vec2 f = fract(p); f = f*f*(3.0-2.0*f);
  return mix(mix(pxh(i), pxh(i+vec2(1,0)), f.x), mix(pxh(i+vec2(0,1)), pxh(i+vec2(1,1)), f.x), f.y); }
float pxfbm(vec2 p){ return pxn(p)*0.55 + pxn(p*2.13+7.1)*0.28 + pxn(p*4.37+3.3)*0.17; }
`;

const VERT_DECL = /* glsl */ `
varying vec3 vPxObj;
varying vec3 vPxN;
varying vec3 vPxView;
varying vec3 vPxWorld;
`;

const VERT_BODY = /* glsl */ `
  vec4 pxW = modelMatrix * vec4(transformed, 1.0);
  #ifdef USE_INSTANCING
    pxW = modelMatrix * instanceMatrix * vec4(transformed, 1.0);
  #endif
  vPxWorld = pxW.xyz;
  vPxObj = transformed;
  vPxN = objectNormal;
  vPxView = transpose(mat3(modelMatrix)) * (cameraPosition - pxW.xyz);
`;

function inject(sh: WebGLProgramParametersWithUniforms) {
  if (sh.vertexShader.includes('vPxObj')) return;
  sh.vertexShader = sh.vertexShader
    .replace('#include <common>', `#include <common>\n${VERT_DECL}`)
    .replace('#include <project_vertex>', `#include <project_vertex>\n${VERT_BODY}`);
  sh.fragmentShader = sh.fragmentShader.replace('#include <common>', `#include <common>\n${VERT_DECL}\n${NOISE}`);
}

/** the planar coordinates (metres) the world-UV projection assigns to this fragment's face */
const FACE_UV = /* glsl */ `
  vec3 pxAn = abs(vPxN);
  vec2 pxUV; vec3 pxT; vec3 pxB;
  if (pxAn.y >= pxAn.x && pxAn.y >= pxAn.z) { pxUV = vec2(vPxObj.x, -vPxObj.z); pxT = vec3(1,0,0); pxB = vec3(0,0,-1); }
  else if (pxAn.x >= pxAn.z) { float sx = vPxN.x > 0.0 ? -1.0 : 1.0; pxUV = vec2(sx * vPxObj.z, vPxObj.y); pxT = vec3(0,0,sx); pxB = vec3(0,1,0); }
  else { float sz = vPxN.z > 0.0 ? 1.0 : -1.0; pxUV = vec2(sz * vPxObj.x, vPxObj.y); pxT = vec3(sz,0,0); pxB = vec3(0,1,0); }
`;

export interface MacroOptions {
  /** ± fraction of albedo varied at the building scale */
  tone?: number;
  /** ± fraction of roughness varied */
  rough?: number;
  /** formwork / slab module (m) for per-panel tone; omit for none */
  panel?: [number, number];
  panelTone?: number;
  /** faint vertical weathering streaks on walls */
  streaks?: number;
  /** darken the foot of walls (splash zone / contact) */
  foot?: number;
  /** (Phase 1.3) open joints between the panels, in metres; anti-aliased, fading out where they would alias */
  joint?: number;
  /** (Phase 1.3) panels laid in running bond (each row offset by half a panel) */
  running?: boolean;
  /** (Phase 1.3) contrast kept from the photographic albedo (1 = as photographed). Some CC0 scans carry stains
   *  far larger than their tile, which repeat as blotches on long walls; the fine grain survives at 0.3–0.5. */
  mapContrast?: number;
  /** mean colour of the photographic albedo (sRGB 0–1), the value the contrast is reduced toward */
  mapMean?: [number, number, number];
}

export function macroVariation(mat: MeshStandardMaterial, o: MacroOptions = {}): void {
  const tone = (o.tone ?? 0.06).toFixed(3);
  const rough = (o.rough ?? 0.08).toFixed(3);
  const pt = (o.panelTone ?? 0.035).toFixed(3);
  const panel = o.panel ? `vec2(${o.panel[0].toFixed(3)}, ${o.panel[1].toFixed(3)})` : '';
  const streaks = (o.streaks ?? 0).toFixed(3);
  const foot = (o.foot ?? 0).toFixed(3);
  const joint = (o.joint ?? 0).toFixed(4);
  const running = o.running ? 1 : 0;
  const mc = (o.mapContrast ?? 1).toFixed(2);
  const lin = (c: number) => (c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4));
  const mm = (o.mapMean ?? [0.5, 0.5, 0.5]).map(lin);
  // diffuseColor already carries the material colour, so the mean does too
  const meanVec = `vec3(${(mm[0] * mat.color.r).toFixed(4)}, ${(mm[1] * mat.color.g).toFixed(4)}, ${(mm[2] * mat.color.b).toFixed(4)})`;
  const prev = mat.onBeforeCompile;
  mat.onBeforeCompile = (sh, r) => {
    prev?.call(mat, sh, r);
    inject(sh);
    sh.fragmentShader = sh.fragmentShader
      .replace(
        '#include <map_fragment>',
        `#include <map_fragment>
        #ifdef USE_MAP
          diffuseColor.rgb = mix(${meanVec}, diffuseColor.rgb, ${mc});
        #endif
        ${FACE_UV}
        float pxM = pxfbm(vPxWorld.xz * 0.035 + vPxWorld.y * 0.021) - 0.5;
        float pxM2 = pxn(pxUV * 0.45 + 17.0) - 0.5;
        diffuseColor.rgb *= 1.0 + pxM * 2.0 * ${tone} + pxM2 * ${tone};
        ${panel ? `vec2 pxPU = pxUV; ${running ? `pxPU.x += floor(pxPU.y / ${panel}.y) * 0.5 * ${panel}.x;` : ''}
        vec2 pxCell = floor(pxPU / ${panel}); diffuseColor.rgb *= 1.0 + (pxh(pxCell + 3.7) - 0.5) * 2.0 * ${pt};
        ${o.joint ? `vec2 pxF = abs(fract(pxPU / ${panel} + 0.5) - 0.5) * ${panel};
        vec2 pxFw = max(fwidth(pxPU), vec2(1e-4));
        vec2 pxJ = (1.0 - smoothstep(vec2(${joint} * 0.5), vec2(${joint} * 0.5) + pxFw, pxF)) * clamp(${joint} * 2.5 / pxFw, 0.0, 1.0);
        float pxJoint = max(pxJ.x, pxJ.y);
        diffuseColor.rgb *= 1.0 - 0.42 * pxJoint;` : 'float pxJoint = 0.0;'}` : 'float pxJoint = 0.0;'}
        float pxWall = 1.0 - pxAn.y;
        diffuseColor.rgb *= 1.0 - pxWall * ${streaks} * smoothstep(0.55, 0.95, pxn(vec2(pxUV.x * 1.7, pxUV.y * 0.06))) * (0.4 + 0.6 * pxn(pxUV * vec2(0.3, 0.9)));
        diffuseColor.rgb *= 1.0 - pxWall * ${foot} * (1.0 - smoothstep(0.0, 0.9, vPxWorld.y));`,
      )
      .replace(
        '#include <roughnessmap_fragment>',
        `#include <roughnessmap_fragment>
        roughnessFactor = clamp(roughnessFactor * (1.0 + pxM * 2.0 * ${rough}), 0.04, 1.0);
        roughnessFactor = mix(roughnessFactor, 1.0, pxJoint);`,
      );
  };
  mat.customProgramCacheKey = () => `macro-${tone}-${rough}-${panel}-${pt}-${streaks}-${foot}-${joint}-${running}-${mc}-${meanVec}`;
  mat.needsUpdate = true;
}

export interface InteriorOptions {
  /** façade module (m): window bay width and floor height */
  bay: number;
  floor: number;
  /** apparent room depth behind the glass (m) */
  depth?: number;
  /** façade texture tile (m); kept for callers, the room is traced in metres */
  tile: [number, number];
  seed?: number;
}

/**
 * Lit interiors seen through glazing. Uses the emissive map as the interior layer; requires
 * `emissiveMap` on the material.
 */
export function interiorDepth(mat: MeshStandardMaterial, o: InteriorOptions): void {
  const bay = o.bay.toFixed(3);
  const floor = o.floor.toFixed(3);
  const depth = (o.depth ?? 4.5).toFixed(3);
  const seed = (o.seed ?? 1).toFixed(1);
  const prev = mat.onBeforeCompile;
  mat.onBeforeCompile = (sh, r) => {
    prev?.call(mat, sh, r);
    inject(sh);
    sh.fragmentShader = sh.fragmentShader.replace(
      '#include <emissivemap_fragment>',
      `#ifdef USE_EMISSIVEMAP
      {
        ${FACE_UV}
        // interior mapping: trace the view ray into a box room behind each window
        vec3 pxV = normalize(vPxView);
        vec3 pxNn = normalize(vPxN);
        vec3 pxRd = -pxV;
        float rdT = dot(pxRd, pxT);
        float rdB = dot(pxRd, pxB);
        float rdN = min(dot(pxRd, pxNn), -0.04);
        vec2 pxRoom = vec2(${bay} * 3.0, ${floor});
        vec2 pxCell = floor(pxUV / pxRoom);
        vec2 pxLoc = pxUV - pxCell * pxRoom; // position within the room's window wall (m)
        float tBack = ${depth} / -rdN;
        float tSide = rdT > 0.0 ? (pxRoom.x - pxLoc.x) / rdT : -pxLoc.x / min(rdT, -1e-4);
        float tVert = rdB > 0.0 ? (pxRoom.y - 0.35 - pxLoc.y) / rdB : (0.05 - pxLoc.y) / min(rdB, -1e-4);
        float pxT0 = min(tBack, min(tSide, tVert));
        vec3 pxHit = vec3(pxLoc + vec2(rdT, rdB) * pxT0, -rdN * pxT0); // x along façade, y up, z depth
        float pxShade;
        if (pxT0 == tVert && rdB > 0.0) {
          // ceiling: linear fittings every 2.4 m of depth
          pxShade = 0.55 + 1.6 * smoothstep(0.82, 0.97, 1.0 - abs(fract(pxHit.z / 2.4) - 0.5) * 2.0);
        } else if (pxT0 == tVert) {
          // floor: pools of light under the fittings, darker toward the window
          pxShade = 0.22 + 0.25 * smoothstep(0.0, ${depth}, pxHit.z);
        } else if (pxT0 == tBack) {
          // back wall: lit from above, furniture line below
          pxShade = mix(0.3, 0.62, smoothstep(0.6, 2.2, pxHit.y));
        } else {
          pxShade = 0.32 + 0.1 * smoothstep(0.0, ${depth}, pxHit.z);
        }
        pxShade *= exp(-pxHit.z * 0.05);
        // tenancy zones: lights are switched by floor plate and groups of rooms, not room by room
        vec2 pxZone = vec2(floor(pxCell.x / 4.0), pxCell.y);
        float pxH = pxh(pxZone + ${seed}) * 0.85 + pxh(pxCell + ${seed}) * 0.15;
        float pxH2 = pxh(pxZone * 1.37 + ${seed} + 11.0) * 0.7 + pxh(pxCell * 1.91 + ${seed}) * 0.3;
        // the glass frame stays where it is: light only where the pane itself is open
        vec3 pxNear = texture2D(emissiveMap, vEmissiveMapUv).rgb;
        float pxPane = smoothstep(0.0, 0.03, max(pxNear.r, max(pxNear.g, pxNear.b)));
        // occupancy: about 60 % of rooms lit at dusk, each with its own level and colour temperature (≈2700–3500 K)
        float pxLevel = pxH < 0.38 ? 0.05 : mix(0.4, 1.1, pxH2);
        vec3 pxTint = mix(vec3(1.0, 0.70, 0.44), vec3(1.0, 0.86, 0.68), pxh(pxZone + ${seed} + 5.0));
        totalEmissiveRadiance *= pxPane * pxShade * pxTint * pxLevel * 1.1;
      }
      #endif`,
    );
  };
  mat.customProgramCacheKey = () => `interior-${bay}-${floor}-${depth}-${seed}`;
  mat.needsUpdate = true;
}
