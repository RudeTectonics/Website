import {
  AdditiveBlending,
  BackSide,
  BufferAttribute,
  BufferGeometry,
  Color,
  DirectionalLight,
  FogExp2,
  HemisphereLight,
  Mesh,
  PMREMGenerator,
  Points,
  Scene,
  ShaderMaterial,
  SphereGeometry,
  Vector3,
  type PerspectiveCamera,
  type WebGLRenderer,
  type WebGLRenderTarget,
} from 'three';
import { Sky } from 'three/examples/jsm/objects/Sky.js';
import { SolarModel } from './solar';
import { clamp, DEG, lerp, mulberry32, smoothstep } from '../core/math';

/**
 * Light as architecture (DESIGN_BIBLE §8, II.5).
 * One astronomically placed sun, a physical sky, an environment regenerated as the sun
 * moves, and a night that is not darkness but the city's own light.
 */

interface Grade {
  elev: number; // degrees
  fog: number;
  sky: number;
  ground: number;
  hemi: number;
  sun: number;
  sunI: number;
  exposure: number;
  density: number;
}

// authored atmosphere by solar elevation (degrees) — interpolated
const GRADES: Grade[] = [
  { elev: -14, fog: 0x07090f, sky: 0x2a3858, ground: 0x1d1713, hemi: 2.4, sun: 0x9fb4dd, sunI: 0, exposure: 1.7, density: 0.00038 },
  { elev: -6, fog: 0x1c2232, sky: 0x2f3a5a, ground: 0x18130f, hemi: 1.6, sun: 0xffb27a, sunI: 0, exposure: 1.3, density: 0.00042 },
  { elev: -1, fog: 0x7a6d6a, sky: 0x6f7fa3, ground: 0x2d2520, hemi: 0.5, sun: 0xff8c4a, sunI: 0, exposure: 0.8, density: 0.00048 },
  { elev: 3, fog: 0xb79a84, sky: 0x9fb0cc, ground: 0x4b3c32, hemi: 0.6, sun: 0xff9d5c, sunI: 1.6, exposure: 0.72, density: 0.00042 },
  { elev: 10, fog: 0xc7b8a8, sky: 0xadc0dc, ground: 0x5b4c40, hemi: 0.78, sun: 0xffc896, sunI: 3.0, exposure: 0.66, density: 0.00032 },
  { elev: 25, fog: 0xbfc8d2, sky: 0xb5c9e3, ground: 0x625548, hemi: 0.9, sun: 0xfff0dc, sunI: 3.5, exposure: 0.54, density: 0.00026 },
  { elev: 60, fog: 0xc3cdd8, sky: 0xbcd0ea, ground: 0x675a4c, hemi: 0.95, sun: 0xfff8f0, sunI: 3.6, exposure: 0.48, density: 0.00022 },
];

const ca = new Color();
const cb = new Color();
function gradeAt(elevDeg: number, out: { fog: Color; sky: Color; ground: Color; sun: Color } & Record<'hemi' | 'sunI' | 'exposure' | 'density', number>) {
  let i = 1;
  while (i < GRADES.length - 1 && GRADES[i].elev < elevDeg) i++;
  const a = GRADES[i - 1];
  const b = GRADES[i];
  const t = clamp((elevDeg - a.elev) / (b.elev - a.elev), 0, 1);
  const mix = (x: number, y: number, target: Color) => target.copy(ca.setHex(x)).lerp(cb.setHex(y), t);
  mix(a.fog, b.fog, out.fog);
  mix(a.sky, b.sky, out.sky);
  mix(a.ground, b.ground, out.ground);
  mix(a.sun, b.sun, out.sun);
  out.hemi = lerp(a.hemi, b.hemi, t);
  out.sunI = lerp(a.sunI, b.sunI, t);
  out.exposure = lerp(a.exposure, b.exposure, t);
  out.density = lerp(a.density, b.density, t);
}

export class TimeOfDay {
  readonly solar = new SolarModel();
  readonly sun = new DirectionalLight(0xffffff, 3);
  readonly hemi = new HemisphereLight(0xbcd0ea, 0x675a4c, 0.9);
  readonly sky = new Sky();
  readonly fog = new FogExp2(0xbfc8d2, 0.00026);
  readonly sunDir = new Vector3(0, 1, 0);
  /** 0 = full day, 1 = full night */
  night = 0;
  hour = 7;
  elevationDeg = 0;
  exposure = 0.6;
  /** multiplier used by the opening (darkness → light) */
  exposureScale = 1;
  ambientScale = 1;

  private envScene = new Scene();
  private envSky: Sky;
  private pmrem: PMREMGenerator;
  private envRT: WebGLRenderTarget | null = null;
  private lastEnvDir = new Vector3(0, -1, 0);
  private envTimer = 0;
  private stars: Points;
  private nightDome: Mesh;
  private g = { fog: new Color(), sky: new Color(), ground: new Color(), sun: new Color(), hemi: 0, sunI: 0, exposure: 0, density: 0 };
  private moonDir = new Vector3(0.45, 0.62, 0.64).normalize();

  constructor(private scene: Scene, private renderer: WebGLRenderer, shadowSize: number) {
    this.sky.scale.setScalar(20000);
    const u = this.sky.material.uniforms;
    u.turbidity.value = 3.2;
    u.rayleigh.value = 1.6;
    u.mieCoefficient.value = 0.004;
    u.mieDirectionalG.value = 0.84;
    u.cloudCoverage.value = 0.22;
    u.cloudDensity.value = 0.28;
    u.cloudScale.value = 0.00018;
    u.cloudElevation.value = 0.55;
    scene.add(this.sky);

    this.envSky = new Sky();
    this.envSky.material = this.sky.material;
    this.envSky.scale.setScalar(100);
    this.envScene.add(this.envSky);
    this.pmrem = new PMREMGenerator(renderer);

    this.nightDome = this.makeNightDome();
    scene.add(this.nightDome);
    this.stars = this.makeStars();
    scene.add(this.stars);

    scene.fog = this.fog;
    scene.add(this.hemi);
    this.sun.castShadow = true;
    this.sun.shadow.mapSize.set(shadowSize, shadowSize);
    this.sun.shadow.bias = -0.00025;
    this.sun.shadow.normalBias = 0.035;
    this.sun.shadow.camera.near = 1;
    this.sun.shadow.camera.far = 1600;
    scene.add(this.sun, this.sun.target);
  }

  private makeStars(): Points {
    const n = 2400;
    const rnd = mulberry32(42);
    const pos = new Float32Array(n * 3);
    const size = new Float32Array(n);
    for (let i = 0; i < n; i++) {
      const u = rnd();
      const v = rnd() * 0.92 + 0.08;
      const th = u * Math.PI * 2;
      const y = v;
      const r = Math.sqrt(1 - y * y);
      pos.set([Math.cos(th) * r * 9000, y * 9000, Math.sin(th) * r * 9000], i * 3);
      size[i] = Math.pow(rnd(), 6) * 2.4 + 0.6;
    }
    const g = new BufferGeometry();
    g.setAttribute('position', new BufferAttribute(pos, 3));
    g.setAttribute('size', new BufferAttribute(size, 1));
    const m = new ShaderMaterial({
      uniforms: { opacity: { value: 0 }, pr: { value: this.renderer.getPixelRatio() } },
      vertexShader: `attribute float size; uniform float pr; varying float vS;
        void main(){ vS = size; vec4 mv = modelViewMatrix*vec4(position,1.0); gl_Position = projectionMatrix*mv; gl_PointSize = size*pr; }`,
      fragmentShader: `uniform float opacity; varying float vS;
        void main(){ float d = length(gl_PointCoord-0.5); float a = smoothstep(0.5,0.0,d); gl_FragColor = vec4(vec3(0.9,0.93,1.0)*a*opacity*min(1.0,vS*0.6),1.0); }`,
      transparent: true,
      depthWrite: false,
      blending: AdditiveBlending,
      fog: false,
    });
    const p = new Points(g, m);
    p.frustumCulled = false;
    p.renderOrder = -9;
    return p;
  }

  private makeNightDome(): Mesh {
    const m = new ShaderMaterial({
      uniforms: { opacity: { value: 0 }, zenith: { value: new Color(0x02040a) }, horizon: { value: new Color(0x1a1d2a) }, glow: { value: new Color(0x3a2a22) } },
      vertexShader: `varying vec3 vDir; void main(){ vDir = normalize(position); vec4 p = projectionMatrix*modelViewMatrix*vec4(position,1.0); gl_Position = p.xyww; }`,
      fragmentShader: `uniform float opacity; uniform vec3 zenith, horizon, glow; varying vec3 vDir;
        void main(){ float h = max(vDir.y, 0.0); vec3 c = mix(horizon, zenith, pow(h, 0.45));
          c += glow * pow(1.0 - h, 10.0) * 0.8; // the city's glow on the horizon haze
          gl_FragColor = vec4(c, opacity); }`,
      side: BackSide,
      transparent: true,
      depthWrite: false,
      fog: false,
    });
    const mesh = new Mesh(new SphereGeometry(9500, 32, 16), m);
    mesh.renderOrder = -10;
    mesh.frustumCulled = false;
    return mesh;
  }

  /** phase: 0 = sunrise, 1 = sunset, >1 after sunset */
  setPhase(phase: number): void {
    this.setHour(this.solar.hourForPhase(phase));
  }

  setHour(hour: number): void {
    this.hour = hour;
    const s = this.solar.sunAt(hour, this.sunDir);
    this.elevationDeg = s.altitude / DEG;
    const e = this.elevationDeg;
    gradeAt(e, this.g);
    this.night = smoothstep(2, -7, e);

    const u = this.sky.material.uniforms;
    u.sunPosition.value.copy(this.sunDir);
    u.rayleigh.value = lerp(2.4, 1.15, smoothstep(0, 30, e));
    u.turbidity.value = lerp(4.2, 2.2, smoothstep(0, 25, e));
    u.showSunDisc.value = e > -1.5 ? 1 : 0;
    this.sky.visible = e > -12;

    const dome = this.nightDome.material as ShaderMaterial;
    dome.uniforms.opacity.value = smoothstep(-1, -8, e);
    (this.stars.material as ShaderMaterial).uniforms.opacity.value = smoothstep(-5, -12, e);

    // the sun, and after dusk the moon, share one shadow-casting light
    const sunUp = e > -1.2;
    const dir = sunUp ? this.sunDir : this.moonDir;
    this.sun.userData.dir = dir;
    if (sunUp) {
      this.sun.color.copy(this.g.sun);
      this.sun.intensity = this.g.sunI * smoothstep(-1.2, 3, e);
    } else {
      this.sun.color.set(0x9fb4dd);
      this.sun.intensity = 2.6 * smoothstep(-2, -9, e);
    }
    this.hemi.color.copy(this.g.sky);
    this.hemi.groundColor.copy(this.g.ground);
    // the sky's image-based light carries most of the ambient; the hemisphere is only a soft bounce
    this.hemi.intensity = this.g.hemi * 0.35 * this.ambientScale;
    this.fog.color.copy(this.g.fog);
    this.fog.density = this.g.density;
    this.exposure = this.g.exposure;
  }

  /** Keep the shadow frustum centred where the eye is looking, snapped to texels. */
  followShadow(focus: Vector3, extent: number): void {
    const dir: Vector3 = this.sun.userData.dir ?? this.sunDir;
    const cam = this.sun.shadow.camera;
    cam.left = -extent;
    cam.right = extent;
    cam.top = extent;
    cam.bottom = -extent;
    cam.updateProjectionMatrix();
    const texel = (extent * 2) / this.sun.shadow.mapSize.x;
    // snap focus in light space to avoid shimmer
    const up = Math.abs(dir.y) > 0.99 ? new Vector3(0, 0, 1) : new Vector3(0, 1, 0);
    const right = new Vector3().crossVectors(up, dir).normalize();
    const up2 = new Vector3().crossVectors(dir, right).normalize();
    const fx = Math.round(focus.dot(right) / texel) * texel;
    const fy = Math.round(focus.dot(up2) / texel) * texel;
    const fz = focus.dot(dir);
    const snapped = right.multiplyScalar(fx).add(up2.multiplyScalar(fy)).add(dir.clone().multiplyScalar(fz));
    this.sun.target.position.copy(snapped);
    this.sun.position.copy(snapped).addScaledVector(dir, 700);
    this.sun.target.updateMatrixWorld();
  }

  /** Regenerate image-based lighting when the sky has meaningfully changed. */
  update(dt: number, camera: PerspectiveCamera): void {
    this.envTimer -= dt;
    const moved = this.lastEnvDir.angleTo(this.sunDir) > 0.6 * DEG;
    if ((moved && this.envTimer <= 0) || !this.envRT) {
      this.envTimer = 0.35;
      this.lastEnvDir.copy(this.sunDir);
      const prevSkyVis = this.sky.visible;
      this.envSky.visible = true;
      const rt = this.pmrem.fromScene(this.envScene, 0, 0.1, 1000);
      this.sky.visible = prevSkyVis;
      this.envRT?.dispose();
      this.envRT = rt;
      this.scene.environment = rt.texture;
    }
    this.scene.environmentIntensity = lerp(0.42, 0.3, this.night) * this.ambientScale;
    this.sky.material.uniforms.time.value += dt;
    this.stars.position.copy(camera.position);
    this.nightDome.position.copy(camera.position);
  }

  dispose(): void {
    this.envRT?.dispose();
    this.pmrem.dispose();
  }
}
