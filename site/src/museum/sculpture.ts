/**
 * "The Architecture of Air": a suspended installation in the Concepts room (23 December 2026). Some 2,400 small
 * crystalline elements, each hanging free (no cables are shown), together describe one continuous flowing volume above
 * the room: several layered sheets of a slow parametric wave, denser along its spine, thinning and lifting at its
 * edges, so its outline changes as the visitor walks around and under it. Translucent pearl, champagne and pale gold,
 * with a restrained inner light that travels along the form. One instanced mesh, one draw call.
 * Coordinates: Blender (x, y, z) = three.js (x, z, -y).
 */
import * as THREE from 'three';
import { AGX, U } from './world';

export const AIR = {
  centre: [33.0, 1.6, 4.7] as [number, number, number],         // Blender coordinates
  half: [11.5, 7.2, 1.45] as [number, number, number],
};

function rng(seed: number) { let s = seed >>> 0; return () => { s = (s * 1664525 + 1013904223) >>> 0; return s / 4294967296; }; }

/** the form: a wave over the room's plan, its height and thickness varying, its outline lobed */
function surface(x: number, y: number) {
  const z = AIR.centre[2] + 0.6 * Math.sin(0.26 * x + 0.6 * Math.sin(0.19 * y + 0.4)) + 0.38 * Math.cos(0.33 * y + 0.12 * x) + 0.2 * Math.sin(0.61 * x - 0.47 * y);
  return z;
}
function inside(u: number, v: number) {          // u, v in -1..1 across the footprint: a lobed, tapering outline
  const r = Math.pow(Math.abs(u), 2.4) + Math.pow(Math.abs(v) / (0.72 + 0.28 * Math.cos(u * 2.6)), 2.2);
  return r < 1 - 0.14 * Math.sin(u * 7.0 + 1.3) * (1 - Math.abs(u));
}

export class Sculpture {
  mesh: THREE.InstancedMesh;
  proxy: THREE.Mesh;                              // the invisible volume used to choose it
  constructor() {
    const R = rng(23);
    // one element: an elongated bipyramid (a crystalline drop), 9 cm across, 19 cm tall
    const g = new THREE.OctahedronGeometry(0.06, 0);
    g.scale(0.85, 1.6, 0.85);
    g.computeVertexNormals();
    const mats: THREE.Matrix4[] = [], tints: number[] = [], phases: number[] = [];
    const [cx, cy] = AIR.centre, [hx, hy] = AIR.half;
    const q = new THREE.Quaternion(), e = new THREE.Euler(), s = new THREE.Vector3(), p = new THREE.Vector3();
    const LAYERS = 4;
    for (let L = 0; L < LAYERS; L++) {
      const off = (L - (LAYERS - 1) / 2) * 0.42;
      const step = 0.42 + L * 0.03;
      for (let gx = -hx; gx <= hx; gx += step) {
        for (let gy = -hy; gy <= hy; gy += step) {
          const x = cx + gx + (R() - 0.5) * step * 0.9, y = cy + gy + (R() - 0.5) * step * 0.9;
          const u = (x - cx) / hx, v = (y - cy) / hy;
          if (!inside(u, v)) continue;
          // denser along the spine, sparser and lifting at the edges
          const edge = Math.min(1, Math.pow(Math.abs(u), 2.4) + Math.pow(Math.abs(v), 2.2));
          if (R() < edge * 0.55) continue;
          const z = surface(x, y) + off * (1 - 0.5 * edge) + edge * edge * 0.9 + (R() - 0.5) * 0.12;
          p.set(x, z, -y);
          const k = 0.75 + R() * 0.6;
          s.set(k, k * (0.85 + R() * 0.4), k);
          e.set((R() - 0.5) * 0.35, R() * Math.PI, (R() - 0.5) * 0.35);
          q.setFromEuler(e);
          mats.push(new THREE.Matrix4().compose(p.clone(), q.clone(), s.clone()));
          tints.push(R());
          phases.push(u * 3.0 + v * 1.4);
        }
      }
    }
    const n = mats.length;
    this.mesh = new THREE.InstancedMesh(g, this.material(), n);
    mats.forEach((m, i) => this.mesh.setMatrixAt(i, m));
    g.setAttribute('aTint', new THREE.InstancedBufferAttribute(new Float32Array(tints), 1));
    g.setAttribute('aPhase', new THREE.InstancedBufferAttribute(new Float32Array(phases), 1));
    this.mesh.instanceMatrix.needsUpdate = true;
    this.mesh.computeBoundingSphere();
    this.mesh.frustumCulled = false;
    this.mesh.renderOrder = 4;
    const box = new THREE.BoxGeometry(hx * 2, AIR.half[2] * 2 + 1.0, hy * 2);
    this.proxy = new THREE.Mesh(box, new THREE.MeshBasicMaterial({ visible: false }));
    this.proxy.position.set(cx, AIR.centre[2] + 0.4, -cy);
    this.proxy.updateMatrixWorld();
  }

  private material() {
    return new THREE.ShaderMaterial({
      vertexShader: /* glsl */`
attribute float aTint; attribute float aPhase;
varying vec3 vN; varying vec3 vW; varying float vTint; varying float vPhase; varying vec3 vLocal;
void main(){
  vec4 w = modelMatrix * instanceMatrix * vec4(position, 1.0);
  vN = normalize(mat3(modelMatrix * instanceMatrix) * normal);
  vW = w.xyz; vTint = aTint; vPhase = aPhase; vLocal = position;
  gl_Position = projectionMatrix * viewMatrix * w;
}`,
      fragmentShader: AGX + /* glsl */`
uniform float uExposure, uMirror, uTime; uniform vec3 uCam;
varying vec3 vN; varying vec3 vW; varying float vTint; varying float vPhase; varying vec3 vLocal;
void main(){
  vec3 N = normalize(vN), V = normalize(uCam - vW);
  if (dot(N, V) < 0.0) N = -N;
  float F = 0.04 + 0.96 * pow(1.0 - clamp(dot(N, V), 0.0, 1.0), 5.0);
  // pearl, champagne, pale gold, a little silver: one material, tinted per element
  vec3 pearl = vec3(0.93, 0.90, 0.85), champagne = vec3(0.96, 0.82, 0.60), gold = vec3(0.93, 0.75, 0.43), silver = vec3(0.86, 0.87, 0.90);
  vec3 tint = vTint < 0.4 ? mix(pearl, champagne, vTint / 0.4) : vTint < 0.8 ? mix(champagne, gold, (vTint - 0.4) / 0.4) : mix(gold, silver, (vTint - 0.8) / 0.2);
  // the luminous ceiling above and the white room around, seen in the facets; a sparkle where a facet meets the eye
  vec3 L = normalize(vec3(0.15, 1.0, 0.25));
  vec3 H = normalize(L + V);
  float spec = pow(max(dot(N, H), 0.0), 90.0) * 6.0;
  float env = mix(0.55, 1.15, 0.5 + 0.5 * N.y);
  // the inner light: a slow swell travelling along the form, never bright
  float glow = 0.28 + 0.22 * (0.5 + 0.5 * sin(uTime * 0.35 - vPhase));
  // the installation carries its own light: it reads against the white room at the room's exposure
  vec3 r = 1.7 * (tint * tint * (env * 0.9 * (1.0 - F) + glow * 1.2) + vec3(1.0, 0.95, 0.86) * (F * 1.3 + spec));
  float a = clamp(0.38 + 0.5 * F + spec * 0.2, 0.0, 0.92);
  vec3 c = uMirror > 0.5 ? r * uExposure : agxDisplay(r * uExposure);
  gl_FragColor = vec4(c, a);
}`,
      uniforms: { ...U },
      transparent: true, depthWrite: false, side: THREE.DoubleSide,
    });
  }
}
