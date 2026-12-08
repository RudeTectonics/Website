/**
 * The Gateway: the arrival canopy of the opening film's last shot, rebuilt so that the film's final frame and the
 * live world coincide (documentation/parallax_film/HANDOFF.md).
 *
 * Geometry comes from the measured perspective of that frame (camera 1.6 m above the paving, level, 46 degree vertical
 * field): a concrete canopy whose underside is 4.0 m up, a splayed limestone wall on the left, a pier on the right, an
 * opening 8.5 m wide about 14.5 m ahead, large paving slabs, a reflecting pool to the right, lawn and a bollard to the
 * left, grass strips with in-ground uplights along the wall bases, and a warm cove light where the soffit meets the
 * walls. Through the opening: the existing garden and, beyond it, the lit glass gallery.
 *
 * Everything is built in the camera's own frame (X right, Y up, D forward; metres) and placed in the master plan at
 * the gateway camera (plan a, s). Light is analytic (no shadow maps, no extra lights): the env map gives sky light,
 * darkened under the canopy, and a shader term adds the uplights' grazing washes, the cove glow and the bollard.
 */
import * as THREE from 'three';

export const GATEWAY = {
  /** the film camera in plan coordinates; ground and eye heights in metres */
  a: 141, s: -238.5, ground: 0.1, eye: 1.6,
  vfov: 46.1,
};

type V2 = [number, number];

/** A vertical prism from a polygon in (X, D), between heights y0 and y1, with metric UVs (u along each side, v up). */
function prism(poly: V2[], y0: number, y1: number): THREE.BufferGeometry {
  const pos: number[] = [], nrm: number[] = [], uv: number[] = [];
  const P = (x: number, y: number, d: number) => [x, y, -d];
  const quad = (a: number[], b: number[], c: number[], d: number[], n: number[], uvs: number[][]) => {
    for (const [p, t] of [[a, uvs[0]], [b, uvs[1]], [c, uvs[2]], [a, uvs[0]], [c, uvs[2]], [d, uvs[3]]] as [number[], number[]][]) {
      pos.push(...p); nrm.push(...n); uv.push(...t);
    }
  };
  // orientation: counter-clockwise seen from above in (X, -D) means outward normals below
  let area = 0;
  for (let i = 0; i < poly.length; i++) { const [x0, d0] = poly[i], [x1, d1] = poly[(i + 1) % poly.length]; area += x0 * -d1 - x1 * -d0; }
  const pts = area > 0 ? poly : [...poly].reverse();
  let run = 0;
  for (let i = 0; i < pts.length; i++) {
    const [x0, d0] = pts[i], [x1, d1] = pts[(i + 1) % pts.length];
    const len = Math.hypot(x1 - x0, d1 - d0);
    // outward normal of edge (in three.js x, z = -d)
    const ex = x1 - x0, ez = -(d1 - d0);
    const n = [ez / len, 0, -ex / len];
    quad(P(x0, y0, d0), P(x1, y0, d1), P(x1, y1, d1), P(x0, y1, d0), n,
      [[run, y0], [run + len, y0], [run + len, y1], [run, y1]]);
    run += len;
  }
  // caps (fan; the polygons are convex)
  for (const [y, n] of [[y1, [0, 1, 0]], [y0, [0, -1, 0]]] as [number, number[]][]) {
    for (let i = 1; i + 1 < pts.length; i++) {
      // seen from above (the +y normal), counter-clockwise is clockwise in (X, -D): reverse for the top cap
      const tri = n[1] > 0 ? [pts[0], pts[i + 1], pts[i]] : [pts[0], pts[i], pts[i + 1]];
      for (const [x, d] of tri) { pos.push(...P(x, y, d)); nrm.push(...n); uv.push(x, d); }
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute('normal', new THREE.Float32BufferAttribute(nrm, 3));
  g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  return g;
}

const box = (x0: number, x1: number, d0: number, d1: number, y0: number, y1: number) =>
  prism([[x0, d0], [x1, d0], [x1, d1], [x0, d1]], y0, y1);

export type GatewayTex = (name: string, srgb: boolean, scale: number) => THREE.Texture;

export class Gateway {
  group = new THREE.Group();
  /** solid meshes for walking (the pool is marked as water) */
  colliders: THREE.Mesh[] = [];
  /** world transform of the gateway frame, and its inverse */
  frame = new THREE.Matrix4();
  inv = new THREE.Matrix4();
  private uni = {
    gwInv: { value: new THREE.Matrix4() },
    gwUp: { value: [] as THREE.Vector4[] },      // uplights: local x, y, d, strength
    gwCove: { value: [] as THREE.Vector4[] },    // cove segments: x0, d0, x1, d1 (at the soffit)
    gwGain: { value: 1.0 },
    gwSky: { value: 1.35 },
    gwDbg: { value: 0 },
  };

  constructor(plan: { a: number[]; s: number[] }, tex: GatewayTex, tier: 'high' | 'low') {
    const A = new THREE.Vector3().fromArray(plan.a), S = new THREE.Vector3().fromArray(plan.s);
    const o = A.clone().multiplyScalar(GATEWAY.a).addScaledVector(S, GATEWAY.s).setY(GATEWAY.ground);
    // local x -> plan s (right), y -> up, z -> -plan a (forward is -z, as for a camera)
    this.frame.makeBasis(S, new THREE.Vector3(0, 1, 0), A.clone().negate()).setPosition(o);
    this.inv.copy(this.frame).invert();
    this.uni.gwInv.value.copy(this.inv);
    this.group.matrixAutoUpdate = false;
    this.group.matrix.copy(this.frame);
    this.group.name = 'gateway';

    /* ---------------------------------------------------------------- lights (local) */
    const ups: THREE.Vector4[] = [];
    // wall faces that carry uplights: (start, end) in (X, D), with the normal toward the paving
    const faces: [V2, V2, V2][] = [[[-13.2, 4.4], [-3.55, 14.7], [0.7298, -0.6837]], [[11.0, 4.6], [5.2, 14.0], [-0.8510, -0.5251]],
      [[5.2, 14.0], [5.55, 15.3], [-0.9655, 0.2601]]];
    for (const [a, b, n] of faces) {
      const t: V2 = [-n[1], n[0]];                                // as in the shader: along the face
      const sa = a[0] * t[0] + a[1] * t[1], sb = b[0] * t[0] + b[1] * t[1];
      const [s0, s1] = sa < sb ? [sa, sb] : [sb, sa];
      for (let k = Math.ceil(s0 / 1.9 - 0.5); (k + 0.5) * 1.9 < s1; k++) {
        const sk = (k + 0.5) * 1.9, u = (sk - sa) / (sb - sa);
        if (u < 0.04 || u > 0.96) continue;
        ups.push(new THREE.Vector4(a[0] + (b[0] - a[0]) * u + n[0] * 0.15, 0.02, a[1] + (b[1] - a[1]) * u + n[1] * 0.15, 1));
      }
    }
    this.uni.gwUp.value = ups;
    this.uni.gwCove.value = [new THREE.Vector4(-13, 5.2, -3.55, 14.7), new THREE.Vector4(5.2, 14.0, 13, 4.8),
      new THREE.Vector4(-3.55, 14.85, 5.2, 14.85)];

    /* ---------------------------------------------------------------- materials */
    const mat = (o: { map?: string; scale?: number; color?: number[]; rough?: number; metal?: number; normal?: number;
      env?: number; name: string; occ?: boolean; roughMap?: boolean; wall?: boolean }) => {
      const m = new THREE.MeshStandardMaterial({ name: o.name, roughness: o.rough ?? 0.8, metalness: o.metal ?? 0,
        color: new THREE.Color(...((o.color ?? [1, 1, 1]) as [number, number, number])), envMapIntensity: o.env ?? 1 });
      if (o.map) {
        m.map = tex(`${o.map}_Color.jpg`, true, o.scale ?? 2);
        if (tier === 'high') { m.normalMap = tex(`${o.map}_NormalGL.jpg`, false, o.scale ?? 2); m.normalScale.set(o.normal ?? 0.6, o.normal ?? 0.6); }
        if (o.roughMap !== false) m.roughnessMap = tex(`${o.map}_Roughness.jpg`, false, o.scale ?? 2);
      }
      this.light(m, o.wall);
      return m;
    };
    const limestone = mat({ name: 'gw_limestone', map: 'Travertine009', scale: 1.5, color: [1.0, 0.94, 0.85], rough: 0.92, env: 1.0, roughMap: false, wall: true });
    const concrete = mat({ name: 'gw_concrete', map: 'Concrete034', scale: 4.0, color: [0.86, 0.82, 0.77], rough: 0.95, env: 1.0, roughMap: false });
    const paving = mat({ name: 'gw_paving', map: 'Concrete034', scale: 2.4, color: [0.88, 0.80, 0.70], rough: 0.8, env: 1.0, roughMap: false });
    const lawn = mat({ name: 'gw_lawn', map: 'Grass004', scale: 1.6, color: [0.55, 0.62, 0.42], rough: 1, env: 0.5 });
    const coping = mat({ name: 'gw_coping', map: 'Granite005A', scale: 1.5, color: [0.42, 0.40, 0.38], rough: 0.5, env: 0.8 });
    const bronze = mat({ name: 'gw_bronze', color: [0.16, 0.13, 0.11], rough: 0.45, metal: 0.8 });
    const water = new THREE.MeshStandardMaterial({ name: 'gw_water', color: new THREE.Color(0.010, 0.013, 0.015),
      metalness: 1.0, roughness: 0.04, envMapIntensity: 1.0 });

    const add = (g: THREE.BufferGeometry, m: THREE.Material, solid = true, name = '') => {
      const mesh = new THREE.Mesh(g, m);
      mesh.name = name || (m as THREE.Material).name;
      this.group.add(mesh);
      if (solid) this.colliders.push(mesh);
      return mesh;
    };

    /* ---------------------------------------------------------------- the ground */
    // forecourt under the canopy and the walk through the opening
    add(prism([[-12.5, 6.2], [12.5, 6.2], [12.5, 16.6], [-12.5, 16.6]], -0.4, 0.0), paving, true, 'gw_forecourt');
    // near: the path of large slabs, a little proud of the lawn and the pool's coping
    const slabs: [number, number, number, number][] = [[-3.45, 1.2, 0.0, 2.6], [-3.4, 1.25, 2.64, 4.43], [-3.3, 1.2, 4.47, 6.3],
      [-3.35, 1.25, 6.34, 8.1]];
    for (const [x0, x1, d0, d1] of slabs) add(box(x0, x1, d0, d1, -0.4, 0.06), paving, true, 'gw_slab');
    add(box(-3.6, 1.35, -6, 0.0, -0.4, 0.06), paving, true, 'gw_slab');
    add(box(-3.5, 1.3, -6, 8.15, -0.4, 0.03), paving, false, 'gw_slab_bed');
    // lawn to the left, with the bollard
    add(prism([[-16, -6], [-3.5, -6], [-3.5, 8.15], [-12.5, 6.2], [-16, 6.2]], -0.4, 0.02), lawn, true, 'gw_lawn');
    // the reflecting pool to the right: dark water inside a granite coping
    const pool = add(box(1.55, 13, -4, 7.85, -0.4, -0.05), water, true, 'gw_pool');
    pool.userData.water = true;
    add(box(1.25, 1.55, -6, 8.1, -0.4, 0.03), coping, true, 'gw_coping');
    add(box(1.25, 13, 7.85, 8.15, -0.4, 0.03), coping, true, 'gw_coping');
    add(box(1.55, 13, -6, -4, -0.4, 0.02), lawn, true, 'gw_lawn');
    // grass strips at the wall bases (the uplights sit in them)
    const strip = (w: V2[], inward: number) => {
      const [p, q] = w; const dx = q[0] - p[0], dd = q[1] - p[1], L = Math.hypot(dx, dd);
      const nx = (dd / L) * inward, nd = (-dx / L) * inward;
      add(prism([p, q, [q[0] + nx * 0.7, q[1] + nd * 0.7], [p[0] + nx * 0.7, p[1] + nd * 0.7]], 0.0, 0.025), lawn, false, 'gw_strip');
    };
    strip([[-13.2, 4.4], [-3.55, 14.7]], 1); strip([[11.0, 4.6], [5.2, 14.0]], -1);

    /* ---------------------------------------------------------------- walls, pier, canopy */
    // the left wall, splayed: its face runs from the lawn to the opening; 0.9 m thick
    add(prism([[-13.2, 4.4], [-3.55, 14.7], [-3.55, 15.6], [-14, 5.1]], 0.0, 4.0), limestone, true, 'gw_wall');
    // the pier to the right, splayed the other way, and its inner face along the opening
    // (its inner face is short and turned slightly away, so that from the film camera it reads as a lit sliver)
    add(prism([[11.0, 4.6], [5.2, 14.0], [5.55, 15.3], [13.5, 15.3], [13.5, 4.6]], 0.0, 4.0), limestone, true, 'gw_pier');
    // the canopy: one slab, 0.75 m deep, its underside at 4.0 m
    add(box(-16, 16, 7.4, 15.4, 4.0, 4.5), concrete, false, 'gw_canopy');
    // the cove lights where soffit meets the walls, and across the back edge
    const coveM = new THREE.MeshBasicMaterial({ name: 'gw_cove', color: new THREE.Color(1.0, 0.72, 0.42).multiplyScalar(5) });
    for (const c of this.uni.gwCove.value) {
      const p: V2 = [c.x, c.y], q: V2 = [c.z, c.w];
      const dx = q[0] - p[0], dd = q[1] - p[1], L = Math.hypot(dx, dd);
      const g = new THREE.BoxGeometry(L, 0.035, 0.05);
      const m = new THREE.Mesh(g, coveM);
      m.position.set((p[0] + q[0]) / 2, 3.965, -(p[1] + q[1]) / 2);
      m.rotation.y = Math.atan2(dd, dx);
      m.name = 'gw_cove';
      this.group.add(m);
    }
    // uplight fittings: small bright discs in the grass
    const fitM = new THREE.MeshBasicMaterial({ name: 'gw_fitting', color: new THREE.Color(1.0, 0.86, 0.66).multiplyScalar(6) });
    const fitG = new THREE.CircleGeometry(0.055, 12).rotateX(-Math.PI / 2);
    for (const u of ups) { const m = new THREE.Mesh(fitG, fitM); m.position.set(u.x, 0.03, -u.z); this.group.add(m); }
    // the bollard at the lawn's edge: blackened bronze with a lit slot
    add(box(-4.05, -3.85, 5.6, 5.8, 0.0, 0.95), bronze, true, 'gw_bollard');
    const slot = new THREE.Mesh(new THREE.PlaneGeometry(0.06, 0.5), new THREE.MeshBasicMaterial({
      color: new THREE.Color(1.0, 0.78, 0.5).multiplyScalar(4) }));
    slot.position.set(-3.84, 0.62, -5.7); slot.rotation.y = Math.PI / 2;
    this.group.add(slot);

    /* ---------------------------------------------------------------- the name, cut into the pier */
    const cv = document.createElement('canvas');
    cv.width = 1024; cv.height = 128;
    const cx = cv.getContext('2d')!;
    cx.font = '300 74px Jost, "Helvetica Neue", Arial, sans-serif';
    cx.textBaseline = 'middle';
    const word = 'PARALLAX', track = 30;
    let w = 0; for (const ch of word) w += cx.measureText(ch).width + track;
    let x = (cv.width - (w - track)) / 2;
    cx.fillStyle = '#fff';
    for (const ch of word) { cx.fillText(ch, x, 66); x += cx.measureText(ch).width + track; }
    const sign = new THREE.CanvasTexture(cv);
    sign.colorSpace = THREE.SRGBColorSpace;
    sign.anisotropy = 4;
    const signM = new THREE.MeshStandardMaterial({ name: 'gw_sign', color: new THREE.Color(0.22, 0.18, 0.14), alphaMap: sign,
      transparent: true, metalness: 0.7, roughness: 0.4, depthWrite: false });
    this.light(signM);
    const plate = new THREE.Mesh(new THREE.PlaneGeometry(2.4, 0.3), signM);
    // on the pier's splayed face, at 2.1 m, toward its outer end
    const pa: V2 = [11.0, 4.6], pb: V2 = [5.2, 14.0];
    const t = 0.72, px = pa[0] + (pb[0] - pa[0]) * t, pd = pa[1] + (pb[1] - pa[1]) * t;
    const ang = Math.atan2(pb[1] - pa[1], pb[0] - pa[0]);
    plate.position.set(px - Math.sin(ang) * 0.012, 2.15, -(pd + Math.cos(ang) * 0.012));
    plate.rotation.y = ang + Math.PI;
    plate.name = 'gw_sign';
    this.group.add(plate);

    this.group.updateMatrixWorld(true);
  }

  /**
   * Cut the existing near field away inside the gateway's footprint (the garden's gravel and mounds rise above the new
   * forecourt there). Wraps the material's own shader patch.
   */
  clip(m: THREE.Material) {
    const prev = m.onBeforeCompile.bind(m);
    const key = m.customProgramCacheKey.bind(m);
    const inv = this.uni.gwInv;
    m.onBeforeCompile = (s, r) => {
      prev(s, r);
      s.uniforms.gwInv = inv;
      s.vertexShader = s.vertexShader
        .replace('#include <common>', '#include <common>\nvarying vec3 gwCW;')
        .replace('#include <worldpos_vertex>', '#include <worldpos_vertex>\n gwCW = (modelMatrix * vec4(transformed, 1.0)).xyz;');
      s.fragmentShader = s.fragmentShader
        .replace('#include <common>', '#include <common>\nvarying vec3 gwCW; uniform mat4 gwInv;')
        .replace('#include <clipping_planes_fragment>', `#include <clipping_planes_fragment>
          { vec3 l = (gwInv * vec4(gwCW, 1.0)).xyz; if (abs(l.x) < 12.4 && -l.z > -5.9 && -l.z < 16.5 && l.y < 4.6) discard; }`);
    };
    m.customProgramCacheKey = () => key() + '|gwclip';
  }

  /** whether a world point lies in the footprint where the older ground is cut away (see clip) */
  inside(p: THREE.Vector3) {
    const l = p.clone().applyMatrix4(this.inv);
    return Math.abs(l.x) < 12.4 && -l.z > -5.9 && -l.z < 16.5 && l.y < 4.6;
  }

  /** the film camera as a station (three.js position and target) */
  station() {
    const eye = new THREE.Vector3(0, GATEWAY.eye, 0).applyMatrix4(this.frame);
    const tgt = new THREE.Vector3(0, GATEWAY.eye, -100).applyMatrix4(this.frame);
    return { position: eye.toArray(), target: tgt.toArray(), lens_mm: 24, vfov_deg: GATEWAY.vfov };
  }

  /** plants for the gateway, appended to the scene's instance list before the planting is built */
  plants(): { proto: string; p: number[]; ry: number; s: number }[] {
    const out: { proto: string; p: number[]; ry: number; s: number }[] = [];
    const put = (proto: string, x: number, d: number, s: number, ry = 0) => {
      const v = new THREE.Vector3(x, 0, -d).applyMatrix4(this.frame);
      out.push({ proto, p: [v.x, GATEWAY.ground, v.z], ry, s });
    };
    // grasses in the strips at the wall bases and at the lawn's edge
    for (let i = 0; i < 6; i++) put('phproto_grass_medium_02', -4.4 - (i % 2) * 0.8, 0.5 + i * 1.3, 0.9, i * 2.1);
    for (let i = 0; i < 4; i++) put('phproto_fern_02', -5.6 - i * 1.1, 2 + i * 1.4, 1.0, i);
    // a shrub or two by the pool, and trees beyond the walls and through the opening
    put('phproto_shrub_02', 2.4, -2.5, 1.1, 0.4);
    put('imp_tree_small_02', -2.2, 24.5, 1.05, 0.3);
    put('imp_tree_small_02', 3.6, 27.5, 0.95, 1.1);
    put('imp_jacaranda_tree', -9.5, 19.0, 1.0, 0.8);
    put('imp_tree_small_02', 9.0, 22.0, 1.1, 2.0);
    put('phproto_rock_moss_set_01', -1.2, 21.5, 0.9, 0.6);
    return out;
  }

  /** Analytic dusk light for a gateway material: sky light dimmed under the canopy, uplight washes, cove glow. */
  private light(m: THREE.MeshStandardMaterial, wall = false) {
    const uni = this.uni;
    m.onBeforeCompile = (s) => {
      Object.assign(s.uniforms, uni);
      if (wall) s.fragmentShader = '#define GW_WALL\n' + s.fragmentShader;
      s.vertexShader = s.vertexShader
        .replace('#include <common>', '#include <common>\nvarying vec3 gwW; varying vec3 gwN;')
        .replace('#include <worldpos_vertex>', '#include <worldpos_vertex>\n gwW = (modelMatrix * vec4(transformed, 1.0)).xyz; gwN = normalize(mat3(modelMatrix) * objectNormal);');
      s.fragmentShader = s.fragmentShader
        .replace('#include <common>', /* glsl */`#include <common>
          varying vec3 gwW; varying vec3 gwN;
          uniform mat4 gwInv; uniform vec4 gwCove[${uni.gwCove.value.length}]; uniform float gwGain; uniform float gwSky; uniform float gwDbg; float gwUpSum = 0.0;
          float gwSegDist(vec2 p, vec2 a, vec2 b) { vec2 ab = b - a; float t = clamp(dot(p - a, ab) / dot(ab, ab), 0.0, 1.0); return length(p - a - ab * t); }
          // local frame: x right, y up, d forward
          vec3 gwLocal(vec3 w) { vec3 l = (gwInv * vec4(w, 1.0)).xyz; return vec3(l.x, l.y, -l.z); }
          vec3 gwLocalN(vec3 n) { vec3 l = mat3(gwInv) * n; return vec3(l.x, l.y, -l.z); }
          float gwUnderCanopy(vec3 p) {
            float inX = smoothstep(16.5, 15.0, abs(p.x));
            float inD = smoothstep(6.6, 8.6, p.z) * smoothstep(16.6, 14.6, p.z);
            return inX * inD * step(p.y, 4.01);
          }
          vec3 gwWarm(vec3 p, vec3 n) {
            vec3 c = vec3(0.0);
            // uplights: fittings every 1.9 m along every wall face, 0.15 m out, beams straight up. The pattern comes from the
            // fragment's own position along its face, so every wall carries its scallops in register with its fittings.
            #ifdef GW_WALL
            if (abs(n.y) < 0.3 && p.y < 4.0) {
              vec2 t = normalize(vec2(-n.z, n.x));                    // along the face (horizontal)
              float s = dot(p.xz, t);
              float w = (fract(s / 1.9) - 0.5) * 1.9;                 // lateral offset from the nearest fitting
              float h = max(p.y - 0.02, 0.0);
              float ax = h / sqrt(h * h + 0.0225 + w * w);
              float beam = smoothstep(0.86, 0.99, ax);
              float dd = h * h + w * w + 0.0225;
              float up = 1.5 * beam / (0.10 + dd * 1.6);
              up += 0.45 * exp(-h * 2.6) * exp(-w * w * 4.0);       // the hot spot at the base
              gwUpSum += up;
              c += up;
            }
            #endif
            // the cove: a warm line of light where the soffit meets the walls, washing both
            for (int i = 0; i < ${uni.gwCove.value.length}; i++) {
              float d = gwSegDist(p.xz, gwCove[i].xy, gwCove[i].zw);
              float h = abs(p.y - 3.97);
              float r = length(vec2(d, h));
              c += vec3(0.0) + 1.0 * exp(-r * 1.9) + 0.07 * exp(-r * 0.4);
            }
            // the bollard
            vec3 bl = vec3(-3.84, 0.62, 5.7) - p;
            c += 0.35 / (0.2 + dot(bl, bl) * 3.0);
            // warm bounce: the lit walls and paving light each other a little (stronger under the canopy)
            c += (0.08 + 0.12 * gwUnderCanopy(p)) * (n.y < -0.5 ? 0.55 : 1.0);
            return c * vec3(1.0, 0.74, 0.46) * gwGain;
          }`)
        .replace('#include <lights_fragment_maps>', `#include <lights_fragment_maps>
          vec3 gwP = gwLocal(gwW);
          float gwOcc = mix(1.0, 0.38, gwUnderCanopy(gwP));
          iblIrradiance *= gwOcc * gwSky;
          radiance *= mix(1.0, gwOcc, 0.7);`)
        .replace('#include <emissivemap_fragment>', `#include <emissivemap_fragment>
          totalEmissiveRadiance += diffuseColor.rgb * gwWarm(gwLocal(gwW), normalize(gwLocalN(gwN)));`)
;
    };
    m.customProgramCacheKey = () => (wall ? 'gateway-wall' : 'gateway');
  }
}
