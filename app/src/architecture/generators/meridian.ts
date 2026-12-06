import {
  AdditiveBlending,
  BufferAttribute,
  BufferGeometry,
  CanvasTexture,
  Color,
  CircleGeometry,
  DoubleSide,
  ExtrudeGeometry,
  Group,
  Mesh,
  MeshBasicMaterial,
  MeshStandardMaterial,
  PlaneGeometry,
  ShaderMaterial,
  Shape,
  SRGBColorSpace,
  Vector3,
} from 'three';
import { Builder } from '../kit';
import { hourLineAngle } from '../../lighting/solar';
import { SITE } from '../../config/experience';
import { DEG } from '../../core/math';
import type { MaterialLibrary } from '../../materials/library';

/**
 * THE MERIDIAN WALL — datum of the city (DESIGN_BIBLE II.1).
 * 54 m × 14 m × 1.6 m board-formed concrete, exactly north–south, pierced by an
 * east–west slit through which the equinox sun rises.
 */
export const WALL = {
  x: -16, // centre line
  thickness: 1.6,
  height: 14,
  zSouth: 16,
  zNorth: -38,
  slitZ: -8,
  slitWidth: 0.18,
};

export const SUNDIAL = { x: 9, z: -24, radius: 7.2, gnomonLength: 5.4 };

export interface MeridianResult {
  group: Group;
  blade: LightBlade;
}

export function buildMeridian(lib: MaterialLibrary): MeridianResult {
  const b = new Builder(lib);
  const { x, thickness: t, height: h, zSouth, zNorth, slitZ, slitWidth } = WALL;
  const x0 = x - t / 2;
  const x1 = x + t / 2;
  // two leaves separated by the slit; a 50 mm shadow-gap reveal at the base so the wall floats
  b.span('concreteBoard', x0, 0.06, zSouth, x1, h, slitZ + slitWidth / 2);
  b.span('concreteBoard', x0, 0.06, slitZ - slitWidth / 2, x1, h, zNorth);
  b.span('basalt', x0 + 0.04, 0, zSouth - 0.04, x1 - 0.04, 0.06, slitZ + slitWidth / 2);
  b.span('basalt', x0 + 0.04, 0, slitZ - slitWidth / 2, x1 - 0.04, 0.06, zNorth + 0.04);

  // contemplation benches: monolithic travertine facing the lit east face
  b.span('travertine', -6.6, 0, 6, -5.4, 0.45, -14);
  b.span('travertine', -6.6, 0, -18, -5.4, 0.45, -30);

  // sundial bed: basalt drum with a bronze rim
  const sd = SUNDIAL;
  b.cylinder('basalt', sd.radius, 0.32, { x: sd.x, z: sd.z }, 96);
  b.cylinder('bronze', sd.radius + 0.06, 0.3, { x: sd.x, z: sd.z }, 96);
  // gnomon: a bronze blade whose upper edge (the style) rises toward the celestial pole at φ
  const phi = SITE.latitudeDeg * DEG;
  const L = sd.gnomonLength;
  const tri = new Shape();
  tri.moveTo(0, 0);
  tri.lineTo(L, 0);
  tri.lineTo(L, L * Math.tan(phi));
  tri.closePath();
  const g = new ExtrudeGeometry(tri, { depth: 0.12, bevelEnabled: false });
  g.translate(0, 0, -0.06);
  g.rotateY(Math.PI / 2); // shape +x → world −z (north)
  b.add('bronze', g, { x: sd.x, y: 0.32, z: sd.z });

  const group = b.build('meridian');
  group.add(dialFace());
  const blade = new LightBlade();
  group.add(blade.mesh);
  return { group, blade };
}

/** Engraved dial face: true hour lines for latitude φ, Roman numerals, meridian line. */
function dialFace(): Mesh {
  const S = 2048;
  const c = document.createElement('canvas');
  c.width = c.height = S;
  const ctx = c.getContext('2d')!;
  ctx.fillStyle = '#000';
  ctx.fillRect(0, 0, S, S);
  const R = SUNDIAL.radius;
  const px = (m: number) => (m / R) * (S / 2);
  ctx.translate(S / 2, S / 2);
  ctx.strokeStyle = '#fff';
  ctx.fillStyle = '#fff';
  const roman = ['VI', 'VII', 'VIII', 'IX', 'X', 'XI', 'XII', 'I', 'II', 'III', 'IV', 'V', 'VI'];
  for (let hr = 6; hr <= 18; hr += 0.25) {
    const th = hourLineAngle(hr);
    const major = Math.abs(hr - Math.round(hr)) < 1e-6;
    const half = Math.abs(hr * 2 - Math.round(hr * 2)) < 1e-6;
    // canvas: +x = east, +y = south (canvas down); north = −y
    const dx = Math.sin(th);
    const dy = -Math.cos(th);
    const r0 = major ? 0.9 : half ? 5.4 : 6.0;
    const r1 = 6.45;
    ctx.lineWidth = major ? px(0.035) : px(0.016);
    ctx.beginPath();
    ctx.moveTo(dx * px(r0), dy * px(r0));
    ctx.lineTo(dx * px(r1), dy * px(r1));
    ctx.stroke();
    if (major) {
      ctx.save();
      ctx.translate(dx * px(6.82), dy * px(6.82));
      ctx.rotate(th);
      ctx.font = `300 ${px(0.36)}px Jost, Futura, sans-serif`;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(roman[Math.round(hr) - 6], 0, 0);
      ctx.restore();
    }
  }
  // equinox line and the meridian circle
  ctx.lineWidth = px(0.012);
  for (const r of [6.0, 6.45, 0.9]) {
    ctx.beginPath();
    ctx.arc(0, 0, px(r), Math.PI, 2 * Math.PI);
    ctx.stroke();
  }
  ctx.font = `300 ${px(0.24)}px Jost, Futura, sans-serif`;
  ctx.textAlign = 'center';
  ctx.fillText('N', 0, -px(7.0) + px(0.05));
  const tex = new CanvasTexture(c);
  tex.colorSpace = SRGBColorSpace;
  tex.anisotropy = 8;
  // the inlay mask drives colour (bronze vs basalt), metalness and roughness together
  const mat = new MeshStandardMaterial({ color: 0xffffff, roughness: 0.4, metalness: 0.4 });
  mat.onBeforeCompile = (sh) => {
    sh.uniforms.inlay = { value: tex };
    sh.fragmentShader = sh.fragmentShader
      .replace('#include <common>', '#include <common>\nuniform sampler2D inlay;')
      .replace(
        '#include <map_fragment>',
        `float ink = texture2D(inlay, vMapUv).r;
         diffuseColor.rgb = mix(vec3(0.045,0.044,0.043), vec3(0.42,0.3,0.17), ink);`,
      )
      .replace('#include <roughnessmap_fragment>', 'float roughnessFactor = mix(0.42, 0.3, texture2D(inlay, vMapUv).r);')
      .replace('#include <metalnessmap_fragment>', 'float metalnessFactor = mix(0.0, 0.95, texture2D(inlay, vMapUv).r);');
  };
  mat.map = tex; // enables vMapUv
  const disc = new Mesh(new CircleGeometry(SUNDIAL.radius, 128), mat);
  disc.rotation.x = -Math.PI / 2;
  disc.position.set(SUNDIAL.x, 0.322, SUNDIAL.z);
  disc.receiveShadow = true;
  disc.name = 'sundial-face';
  return disc;
}

/**
 * The blade of light: a faint shaft of sunlit haze through the slit, visible only while
 * the surroundings are dark and the sun is aligned with the slit (the equinox sunrise or sunset).
 */
export class LightBlade {
  readonly mesh: Mesh;
  private geo = new BufferGeometry();
  private mat: ShaderMaterial;
  private pos = new Float32Array(8 * 3);
  private stripeGeo = new BufferGeometry();
  private stripePos = new Float32Array(4 * 3);
  private stripeMat: ShaderMaterial;
  private glowMat: MeshBasicMaterial;
  private glow!: Mesh;

  constructor() {
    const idx = [0, 1, 2, 0, 2, 3, 4, 6, 5, 4, 7, 6, 0, 4, 5, 0, 5, 1, 3, 2, 6, 3, 6, 7];
    this.geo.setIndex(idx);
    this.geo.setAttribute('position', new BufferAttribute(this.pos, 3));
    const along = new Float32Array([0, 0, 0, 0, 1, 1, 1, 1]);
    this.geo.setAttribute('along', new BufferAttribute(along, 1));
    const additive = { transparent: true, depthWrite: false, blending: AdditiveBlending, side: DoubleSide } as const;
    // the shaft: sunlit dust in the air beyond the slit
    this.mat = new ShaderMaterial({
      uniforms: { strength: { value: 0 } },
      vertexShader: `attribute float along; varying float vA; varying vec3 vW;
        void main(){ vA = along; vec4 w = modelMatrix*vec4(position,1.0); vW = w.xyz; gl_Position = projectionMatrix*viewMatrix*w; }`,
      fragmentShader: `uniform float strength; varying float vA; varying vec3 vW;
        void main(){ float fade = pow(1.0 - vA, 1.6) * smoothstep(0.0, 0.03, vA + 0.01);
          float h = smoothstep(14.0, 6.0, vW.y) * (0.55 + 0.45 * smoothstep(4.0, 0.0, vW.y));
          gl_FragColor = vec4(vec3(1.0, 0.74, 0.48) * fade * h * strength, 1.0); }`,
      ...additive,
    });
    this.mesh = new Mesh(this.geo, this.mat);
    this.mesh.frustumCulled = false;
    this.mesh.renderOrder = 5;
    this.mesh.name = 'light-blade';

    // the stripe of sun the slit lays on the ground — narrower than a shadow-map texel, so drawn explicitly
    this.stripeGeo.setIndex([0, 1, 2, 0, 2, 3]);
    this.stripeGeo.setAttribute('position', new BufferAttribute(this.stripePos, 3));
    this.stripeGeo.setAttribute('along', new BufferAttribute(new Float32Array([0, 0, 1, 1]), 1));
    this.stripeGeo.setAttribute('side', new BufferAttribute(new Float32Array([0, 1, 1, 0]), 1));
    this.stripeMat = new ShaderMaterial({
      uniforms: { strength: { value: 0 } },
      vertexShader: `attribute float along; attribute float side; varying float vA; varying float vS;
        void main(){ vA = along; vS = side; gl_Position = projectionMatrix*viewMatrix*modelMatrix*vec4(position,1.0); }`,
      fragmentShader: `uniform float strength; varying float vA; varying float vS;
        void main(){ float edge = smoothstep(0.0, 0.35, vS) * smoothstep(1.0, 0.65, vS);
          float fade = pow(1.0 - vA, 0.8) * smoothstep(0.0, 0.01, vA);
          gl_FragColor = vec4(vec3(1.0, 0.7, 0.42) * edge * fade * strength, 1.0); }`,
      ...additive,
    });
    const stripe = new Mesh(this.stripeGeo, this.stripeMat);
    stripe.frustumCulled = false;
    stripe.renderOrder = 4;
    this.mesh.add(stripe);

    // the slit itself, burning with the sun seen through it
    const { x, thickness, height, slitZ, slitWidth } = WALL;
    this.glowMat = new MeshBasicMaterial({ color: new Color(1.0, 0.72, 0.45), ...additive });
    const glow = new Mesh(new PlaneGeometry(slitWidth * 0.9, height - 0.1), this.glowMat);
    glow.rotation.y = Math.PI / 2;
    glow.position.set(x - thickness / 2 + 0.02, 0.06 + (height - 0.1) / 2, slitZ);
    this.mesh.add(glow);
    this.glow = glow;
  }

  /** sunDir points toward the sun; strength 0..1 */
  update(sunDir: Vector3, strength: number): void {
    const { x, thickness, height, slitZ, slitWidth } = WALL;
    // works for the equinox sunrise (sun due east) and sunset (due west): the beam leaves by the far face
    const e = sunDir.x >= 0 ? 1 : -1;
    const align = Math.max(0, 1 - Math.abs(Math.atan2(sunDir.z, Math.abs(sunDir.x))) / (8 * DEG));
    const s = strength * align * (sunDir.y > -0.01 ? 1 : 0);
    this.mat.uniforms.strength.value = s * 0.42;
    this.stripeMat.uniforms.strength.value = s * 5.5;
    this.glowMat.color.setRGB(1.0, 0.72, 0.45).multiplyScalar(s * 6);
    this.mesh.visible = s > 0.002;
    if (!this.mesh.visible) return;
    const xw = x - (e * thickness) / 2;
    this.glow.position.x = xw - e * 0.02;
    const L = 70;
    const d = new Vector3(-sunDir.x, -sunDir.y, -sunDir.z).multiplyScalar(L);
    // the sun is half a degree wide: the beam opens by ~9 mm per metre
    const spread = slitWidth / 2 + L * 0.0045;
    const z0 = slitZ + slitWidth / 2;
    const z1 = slitZ - slitWidth / 2;
    const v = [
      [xw, 0.06, z0],
      [xw, height, z0],
      [xw, height, z1],
      [xw, 0.06, z1],
    ];
    for (let i = 0; i < 4; i++) {
      const zf = slitZ + (i === 0 || i === 1 ? spread : -spread);
      this.pos.set(v[i], i * 3);
      this.pos.set([v[i][0] + d.x, Math.max(0, v[i][1] + d.y), zf + d.z], (i + 4) * 3);
    }
    this.geo.attributes.position.needsUpdate = true;
    // ground stripe: where the beam's floor meets the paving, out to the length of the shaft
    const gy = 0.075;
    const run = Math.min(L, sunDir.y > 0.002 ? 1.68 / Math.tan(Math.asin(Math.min(1, sunDir.y))) + 40 : L);
    const g = new Vector3(-sunDir.x, 0, -sunDir.z).normalize().multiplyScalar(run);
    const sp = slitWidth / 2 + run * 0.0045;
    this.stripePos.set([xw, gy, z0, xw, gy, z1, xw + g.x, gy, slitZ - sp + g.z, xw + g.x, gy, slitZ + sp + g.z]);
    this.stripeGeo.attributes.position.needsUpdate = true;
  }
}

/** THE THRESHOLD — two 34 m monoliths, 12 m apart: the first compression. */
export function buildThreshold(lib: MaterialLibrary): Group {
  const b = new Builder(lib);
  const z0 = -54;
  const z1 = -94;
  const H = 34;
  const course = 4.5;
  for (const side of [-1, 1]) {
    const xi = side * 6; // inner face
    const xo = side * 30;
    let y = 0;
    while (y < H - 0.01) {
      const top = Math.min(H, y + course - 0.15);
      b.span('concreteBoard', xi, y, z0, xo, top, z1);
      if (top < H) b.span('concreteBoard', xi + side * 0.08, top, z0 - 0.08, xo - side * 0.08, top + 0.15, z1 + 0.08); // recessed reveal
      y = top + 0.15;
    }
  }
  // basalt threshold stone across the passage
  b.span('basalt', -6, 0, -72.6, 6, 0.02, -75.6);
  return b.build('threshold');
}
