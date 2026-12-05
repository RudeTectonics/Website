import {
  ACESFilmicToneMapping,
  HalfFloatType,
  PCFShadowMap,
  SRGBColorSpace,
  Vector2,
  WebGLRenderer,
  WebGLRenderTarget,
  type PerspectiveCamera,
  type Scene,
} from 'three';
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/examples/jsm/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/examples/jsm/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/examples/jsm/postprocessing/OutputPass.js';
import { ShaderPass } from 'three/examples/jsm/postprocessing/ShaderPass.js';
import type { QualityProfile } from '../config/quality';

/**
 * Render pipeline: MSAA HDR scene → restrained bloom → ACES tone mapping → film grade
 * (vignette, grain, fade). The grade is where darkness lives during the opening.
 */
const GradeShader = {
  uniforms: {
    tDiffuse: { value: null },
    fade: { value: 0 }, // 0 = black, 1 = image
    vignette: { value: 0.32 },
    grain: { value: 0.035 },
    time: { value: 0 },
    letterbox: { value: 0 }, // 0..1 cinematic bars during the opening
    aspect: { value: 1.6 },
  },
  vertexShader: `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0); }`,
  fragmentShader: `
    uniform sampler2D tDiffuse; uniform float fade, vignette, grain, time, letterbox, aspect; varying vec2 vUv;
    float h(vec2 p){ p = fract(p*vec2(443.897,441.423)); p += dot(p, p.yx+19.19); return fract((p.x+p.y)*p.x); }
    void main(){
      vec3 c = texture2D(tDiffuse, vUv).rgb;
      vec2 q = vUv - 0.5; q.x *= mix(1.0, aspect, 0.5);
      float v = smoothstep(0.95, 0.2, length(q));
      c *= mix(1.0, v, vignette);
      float n = h(vUv*1000.0 + fract(time*7.31)*91.0) - 0.5;
      c += n * grain * (0.35 + 0.65*(1.0 - dot(c, vec3(0.333))));
      c *= fade;
      float bar = letterbox * 0.1;
      if (vUv.y < bar || vUv.y > 1.0 - bar) c = vec3(0.0);
      gl_FragColor = vec4(c, 1.0);
    }`,
};

export class Pipeline {
  readonly renderer: WebGLRenderer;
  readonly composer: EffectComposer;
  readonly bloom: UnrealBloomPass;
  readonly grade: ShaderPass;
  private renderPass: RenderPass;
  private base: number;
  private scale = 1;

  constructor(canvas: HTMLCanvasElement, private q: QualityProfile, scene: Scene, camera: PerspectiveCamera) {
    this.renderer = new WebGLRenderer({ canvas, antialias: false, powerPreference: 'high-performance', stencil: false });
    const r = this.renderer;
    r.outputColorSpace = SRGBColorSpace;
    r.toneMapping = ACESFilmicToneMapping;
    r.toneMappingExposure = 0.6;
    r.shadowMap.enabled = true;
    r.shadowMap.type = PCFShadowMap;
    r.shadowMap.autoUpdate = false;
    this.base = q.pixelRatio;
    r.setPixelRatio(this.base);
    r.setSize(innerWidth, innerHeight, false);

    const rt = new WebGLRenderTarget(1, 1, { type: HalfFloatType, samples: q.msaa });
    this.composer = new EffectComposer(r, rt);
    this.composer.setPixelRatio(this.base);
    this.composer.setSize(innerWidth, innerHeight);
    this.renderPass = new RenderPass(scene, camera);
    this.composer.addPass(this.renderPass);
    // Sanitise the HDR buffer before bloom: specular glints on glass can reach thousands and
    // NaN/negative values from any shader would smear across the whole bloom mip chain.
    this.composer.addPass(
      new ShaderPass({
        name: 'SanitiseShader',
        uniforms: { tDiffuse: { value: null } },
        vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
        fragmentShader: `uniform sampler2D tDiffuse; varying vec2 vUv;
          void main(){ vec4 c = texture2D(tDiffuse, vUv);
            vec3 v = c.rgb;
            if (any(isnan(v)) || any(isinf(v))) v = vec3(0.0);
            gl_FragColor = vec4(clamp(v, 0.0, 12.0), 1.0); }`,
      }),
    );
    this.bloom = new UnrealBloomPass(new Vector2(innerWidth / 2, innerHeight / 2), 0.25, 0.38, 0.92);
    this.bloom.enabled = q.bloom;
    this.composer.addPass(this.bloom);
    this.composer.addPass(new OutputPass());
    this.grade = new ShaderPass(GradeShader);
    this.composer.addPass(this.grade);
  }

  setCamera(camera: PerspectiveCamera): void {
    this.renderPass.camera = camera;
  }

  resize(): void {
    const pr = this.base * this.scale;
    this.renderer.setPixelRatio(pr);
    this.renderer.setSize(innerWidth, innerHeight, false);
    this.composer.setPixelRatio(pr);
    this.composer.setSize(innerWidth, innerHeight);
    this.bloom.resolution.set(innerWidth / 2, innerHeight / 2);
    this.grade.uniforms.aspect.value = innerWidth / innerHeight;
  }

  setResolutionScale(s: number): void {
    this.scale = s;
    this.resize();
  }

  setGrain(on: boolean): void {
    this.grade.uniforms.grain.value = on ? 0.035 : 0;
  }

  render(dt: number): void {
    this.grade.uniforms.time.value += dt;
    this.renderer.shadowMap.needsUpdate = true;
    this.composer.render(dt);
  }

  get quality(): QualityProfile {
    return this.q;
  }
}
