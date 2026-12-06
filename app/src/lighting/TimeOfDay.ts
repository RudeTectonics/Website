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
  type DataTexture,
  type PerspectiveCamera,
  type WebGLRenderer,
  type WebGLRenderTarget,
} from 'three';
import { Sky } from 'three/examples/jsm/objects/Sky.js';
import { SolarModel } from './solar';
import { clamp, DEG, lerp, mulberry32, smoothstep } from '../core/math';
import { ATMOSPHERE, GRADES, HDRI, MIN_ELEVATION, type Grade } from '../config/environment';

/**
 * Light as architecture (DESIGN_BIBLE §8). Phase 1.1: one continuous dusk.
 *
 * Layers, all driven from the solar elevation through config/environment.ts:
 *  - the physical sky (three.js Sky) and, over it, an authored dusk sky with a slow high cloud field;
 *  - the sun as one shadow-casting light, which after sunset becomes the soft afterglow of the west;
 *  - image-based light from a real sunset sky (CC0 HDRI) blended toward the authored blue-hour sky;
 *  - fog, exposure, bloom and the city's own light (interiors, streets) as graded parameters.
 */

type GradeState = { [K in keyof Grade]: Grade[K] extends number ? number : never } & { fogC: Color; skyC: Color; groundC: Color; sunC: Color; zenithC: Color; horizonC: Color; glowC: Color };

const ca = new Color();
const cb = new Color();
function gradeAt(elev: number, o: GradeState): void {
  let i = 1;
  while (i < GRADES.length - 1 && GRADES[i].elev < elev) i++;
  const a = GRADES[i - 1];
  const b = GRADES[i];
  const t = clamp((elev - a.elev) / (b.elev - a.elev), 0, 1);
  const col = (x: number, y: number, target: Color) => target.copy(ca.setHex(x)).lerp(cb.setHex(y), t);
  col(a.fog, b.fog, o.fogC);
  col(a.sky, b.sky, o.skyC);
  col(a.ground, b.ground, o.groundC);
  col(a.sun, b.sun, o.sunC);
  col(a.zenith, b.zenith, o.zenithC);
  col(a.horizon, b.horizon, o.horizonC);
  col(a.glow, b.glow, o.glowC);
  for (const k of ['density', 'hemi', 'sunI', 'afterglowI', 'exposure', 'env', 'dome', 'interiors', 'street', 'skyGain', 'bloomStrength', 'bloomThreshold'] as const) o[k] = lerp(a[k], b[k], t);
}

/** GLSL: the authored dusk sky. Shared by the visible dome and the image-based light. */
const DUSK_SKY = /* glsl */ `
uniform vec3 zenith, horizon, glow, sunH;
uniform float skyGain, time, cloudCover;
float dh(vec2 p){ p = fract(p * vec2(233.34, 851.73)); p += dot(p, p + 23.45); return fract(p.x * p.y); }
float dn(vec2 p){ vec2 i = floor(p); vec2 f = fract(p); f = f*f*(3.0-2.0*f);
  return mix(mix(dh(i), dh(i+vec2(1,0)), f.x), mix(dh(i+vec2(0,1)), dh(i+vec2(1,1)), f.x), f.y); }
float dfbm(vec2 p){ float a = 0.5, s = 0.0; for (int i = 0; i < 5; i++){ s += a * dn(p); p = p * 2.03 + 11.7; a *= 0.5; } return s; }
vec3 duskSky(vec3 d){
  float y = d.y;
  float up = max(y, 0.0);
  vec3 c = mix(horizon, zenith, pow(up, 0.34));
  vec3 hd = normalize(vec3(d.x, 0.0, d.z) + 1e-5);
  float toward = max(dot(hd, sunH), 0.0);
  // the afterglow: a warm band on the western horizon, widest under the sun
  // (Phase 1.2) amber only toward the west; the rest of the horizon stays cool, the zenith deep blue
  c += glow * pow(toward, 1.8) * pow(1.0 - up, 9.0) * 1.05;
  c += glow * 0.05 * pow(toward, 0.6) * pow(1.0 - up, 3.0);
  // high, thin cloud: stretched, drifting slowly from the west, lit warm underneath toward the sun
  vec2 p = d.xz / max(y, 0.06) * 0.55 + vec2(time, time * 0.25);
  float n = dfbm(p * vec2(0.6, 1.9));
  float cl = smoothstep(1.0 - cloudCover, 1.0 - cloudCover + 0.32, n) * smoothstep(0.03, 0.16, y) * (1.0 - smoothstep(0.45, 0.85, y));
  vec3 cloudC = mix(zenith * 0.85 + horizon * 0.25, glow * 1.25 + horizon * 0.3, pow(toward, 1.6) * (1.0 - up));
  c = mix(c, cloudC, cl * 0.62);
  // below the horizon: the haze over the plain
  c = mix(c, horizon * 0.55, smoothstep(0.0, -0.08, y));
  return c * skyGain;
}
`;

export class TimeOfDay {
  readonly solar = new SolarModel();
  readonly sun = new DirectionalLight(0xffffff, 3);
  readonly hemi = new HemisphereLight(0xbcd0ea, 0x675a4c, 0.9);
  readonly sky = new Sky();
  readonly fog = new FogExp2(0xbfc8d2, 0.00026);
  readonly sunDir = new Vector3(0, 1, 0);
  /** street-light level (0..1); kept as `night` for the audio zones and older callers */
  night = 0;
  /** interior lighting level (0..1) */
  interiors = 0;
  hour = 17.5;
  elevationDeg = 5;
  exposure = 0.7;
  bloomStrength = 0.2;
  bloomThreshold = 3;
  /** multipliers used by the opening (darkness → light) */
  exposureScale = 1;
  ambientScale = 1;

  private envScene = new Scene();
  private envSphere: Mesh;
  private pmrem: PMREMGenerator;
  private envRT: WebGLRenderTarget | null = null;
  private lastEnvElev = 999;
  private envTimer = 0;
  private stars: Points;
  private dome: Mesh;
  private g = {
    fogC: new Color(), skyC: new Color(), groundC: new Color(), sunC: new Color(), zenithC: new Color(), horizonC: new Color(), glowC: new Color(),
  } as GradeState;
  private afterglowDir = new Vector3();
  private hdri: DataTexture | null = null;

  constructor(private scene: Scene, private renderer: WebGLRenderer, shadowSize: number) {
    this.sky.scale.setScalar(20000);
    const u = this.sky.material.uniforms;
    u.turbidity.value = 3.2;
    u.rayleigh.value = 1.6;
    u.mieCoefficient.value = 0.004;
    u.mieDirectionalG.value = 0.84;
    u.cloudCoverage.value = 0.0;
    scene.add(this.sky);

    this.dome = this.makeDome();
    scene.add(this.dome);
    this.stars = this.makeStars();
    scene.add(this.stars);

    this.envSphere = this.makeEnvSphere();
    this.envScene.add(this.envSphere);
    this.pmrem = new PMREMGenerator(renderer);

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

  /** Load the sunset HDRI for image-based light. The city renders with the authored sky until it arrives. */
  async loadHdri(): Promise<void> {
    try {
      const { HDRLoader } = await import('three/examples/jsm/loaders/HDRLoader.js');
      const tex = await new HDRLoader().loadAsync(HDRI.url);
      this.hdri = tex;
      const m = this.envSphere.material as ShaderMaterial;
      m.uniforms.hdri.value = tex;
      m.uniforms.hasHdri.value = 1;
      this.lastEnvElev = 999;
    } catch (e) {
      console.warn('PARALLAX: environment map unavailable, using the authored sky only', e);
    }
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

  private duskUniforms() {
    return {
      zenith: { value: new Color() },
      horizon: { value: new Color() },
      glow: { value: new Color() },
      sunH: { value: new Vector3(-1, 0, 0) },
      skyGain: { value: 1 },
      time: { value: 0 },
      cloudCover: { value: ATMOSPHERE.cloudCover },
    };
  }

  private makeDome(): Mesh {
    const m = new ShaderMaterial({
      uniforms: { opacity: { value: 0 }, ...this.duskUniforms() },
      vertexShader: `varying vec3 vDir; void main(){ vDir = normalize(position); vec4 p = projectionMatrix*modelViewMatrix*vec4(position,1.0); gl_Position = p.xyww; }`,
      fragmentShader: `uniform float opacity; varying vec3 vDir; ${DUSK_SKY}
        void main(){ gl_FragColor = vec4(duskSky(normalize(vDir)), opacity); }`,
      side: BackSide,
      transparent: true,
      depthWrite: false,
      fog: false,
    });
    const mesh = new Mesh(new SphereGeometry(9500, 48, 24), m);
    mesh.renderOrder = -10;
    mesh.frustumCulled = false;
    return mesh;
  }

  /** The environment the PMREM sees: the HDRI (rotated to the city's sun) blended into the authored sky. */
  private makeEnvSphere(): Mesh {
    const m = new ShaderMaterial({
      uniforms: { hdri: { value: null }, hasHdri: { value: 0 }, hdriGain: { value: 1 }, hdriMix: { value: 1 }, rot: { value: 0 }, clampV: { value: HDRI.clamp }, ...this.duskUniforms() },
      vertexShader: `varying vec3 vDir; void main(){ vDir = normalize(position); gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0); }`,
      fragmentShader: `uniform sampler2D hdri; uniform float hasHdri, hdriGain, hdriMix, rot, clampV; varying vec3 vDir; ${DUSK_SKY}
        void main(){
          vec3 d = normalize(vDir);
          vec3 c = duskSky(d);
          if (hasHdri > 0.5) {
            float phi = atan(d.z, d.x) + rot;
            vec2 uv = vec2(fract(phi / 6.28318530718 + 0.5), asin(clamp(d.y, -1.0, 1.0)) / 3.14159265359 + 0.5);
            vec3 h = min(texture2D(hdri, uv).rgb, vec3(clampV)) * hdriGain;
            c = mix(c, h, hdriMix);
          }
          gl_FragColor = vec4(c, 1.0);
        }`,
      side: BackSide,
      depthWrite: false,
    });
    return new Mesh(new SphereGeometry(100, 64, 32), m);
  }

  /** phase: 0 = sunrise, 1 = sunset, >1 after sunset (kept for debugging and the text edition) */
  setPhase(phase: number): void {
    this.setHour(this.solar.hourForPhase(phase));
  }

  /** Place the sun by elevation (degrees) on the equinox afternoon. Never below blue hour. */
  setElevation(deg: number): void {
    this.setHour(this.solar.hourForElevation(Math.max(MIN_ELEVATION, deg)));
  }

  setHour(hour: number): void {
    this.hour = hour;
    const s = this.solar.sunAt(hour, this.sunDir);
    this.elevationDeg = Math.max(MIN_ELEVATION, s.altitude / DEG);
    const e = this.elevationDeg;
    const g = this.g;
    gradeAt(e, g);
    this.night = g.street;
    this.interiors = g.interiors;

    const u = this.sky.material.uniforms;
    u.sunPosition.value.copy(this.sunDir);
    u.rayleigh.value = lerp(2.6, 1.15, smoothstep(0, 30, e));
    u.turbidity.value = lerp(4.6, 2.2, smoothstep(0, 25, e));
    u.showSunDisc.value = e > -1.0 ? 1 : 0;
    this.sky.visible = g.dome < 0.995;

    const hz = new Vector3(this.sunDir.x, 0, this.sunDir.z).normalize();
    for (const mesh of [this.dome, this.envSphere]) {
      const du = (mesh.material as ShaderMaterial).uniforms;
      du.zenith.value.copy(g.zenithC);
      du.horizon.value.copy(g.horizonC);
      du.glow.value.copy(g.glowC);
      du.sunH.value.copy(hz);
      du.skyGain.value = g.skyGain;
    }
    (this.dome.material as ShaderMaterial).uniforms.opacity.value = g.dome;
    (this.stars.material as ShaderMaterial).uniforms.opacity.value = smoothstep(-3.5, -9, e) * ATMOSPHERE.stars * 2;
    const eu = (this.envSphere.material as ShaderMaterial).uniforms;
    // rotate the HDRI so its sun sits at the city's solar azimuth
    eu.rot.value = Math.PI * 2 * (HDRI.sunU - 0.5) - Math.atan2(hz.z, hz.x);
    // the photographed sunset carries the light while the sun is up; blue hour belongs to the authored sky
    eu.hdriMix.value = smoothstep(-5, 2, e) * 0.85;
    eu.hdriGain.value = lerp(0.55, 1, smoothstep(-2, 6, e));

    // the sun, and after it sets the afterglow of the western sky, share one shadow-casting light
    const sunUp = e > -0.6;
    if (sunUp) {
      this.sun.userData.dir = this.sunDir;
      this.sun.color.copy(g.sunC);
      this.sun.intensity = g.sunI * smoothstep(-0.6, 2.5, e);
    } else {
      this.afterglowDir.copy(hz).multiplyScalar(0.9).setY(0.42).normalize();
      this.sun.userData.dir = this.afterglowDir;
      this.sun.color.copy(g.glowC).lerp(g.zenithC, smoothstep(-2, -7, e)).lerp(ca.setRGB(1, 1, 1), 0.35);
      this.sun.intensity = g.afterglowI * smoothstep(-0.6, -2, e);
    }
    this.hemi.color.copy(g.skyC);
    this.hemi.groundColor.copy(g.groundC);
    // image-based light carries most of the ambient; the hemisphere is a soft bounce
    this.hemi.intensity = g.hemi * 0.35 * this.ambientScale;
    this.fog.color.copy(g.fogC);
    this.fog.density = g.density;
    this.exposure = g.exposure;
    this.bloomStrength = g.bloomStrength;
    this.bloomThreshold = g.bloomThreshold;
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
    // (Phase 1.2) bias in proportion to the texel: with the sun on the horizon a fixed bias leaves acne in
    // triangle-shaped patches across large walls
    this.sun.shadow.normalBias = texel * 1.6;
    this.sun.shadow.bias = -0.0004;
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

  /** Advance the sky and regenerate image-based light when it has meaningfully changed. */
  update(dt: number, camera: PerspectiveCamera): void {
    const t = (this.dome.material as ShaderMaterial).uniforms.time;
    t.value += dt * ATMOSPHERE.cloudDrift;
    (this.envSphere.material as ShaderMaterial).uniforms.time.value = t.value;
    this.envTimer -= dt;
    const changed = Math.abs(this.lastEnvElev - this.elevationDeg) > 0.35;
    if ((changed && this.envTimer <= 0) || !this.envRT) {
      this.envTimer = 0.4;
      this.lastEnvElev = this.elevationDeg;
      const rt = this.pmrem.fromScene(this.envScene, 0, 0.1, 1000);
      this.envRT?.dispose();
      this.envRT = rt;
      this.scene.environment = rt.texture;
    }
    this.scene.environmentIntensity = this.g.env * this.ambientScale;
    this.sky.material.uniforms.time.value += dt;
    this.stars.position.copy(camera.position);
    this.dome.position.copy(camera.position);
  }

  dispose(): void {
    this.envRT?.dispose();
    this.hdri?.dispose();
    this.pmrem.dispose();
  }
}
