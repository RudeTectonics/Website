/**
 * The handoff from the film to the live world (documentation/parallax_film/HANDOFF.md).
 *
 * The film's last frame was shot from a camera that the Gateway reproduces (gateway.ts). For a few seconds after the
 * film ends, the live scene is drawn into a render target with depth; a full-screen pass rebuilds each pixel's world
 * position from the depth, projects it into the film camera and samples the film's last frame there. At the film camera
 * the two images coincide; as the camera keeps drifting forward, the film's pixels stay attached to the geometry they
 * show (reprojection), and the blend eases over to the live render. Nothing cuts and nothing fades to black.
 */
import * as THREE from 'three';

export class Handoff {
  active = false;
  /** 1 = all film, 0 = all live */
  weight = 1;
  private rt: THREE.WebGLRenderTarget;
  private quad: THREE.Mesh;
  private qScene = new THREE.Scene();
  private qCam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
  private uni = {
    tScene: { value: null as THREE.Texture | null },
    tDepth: { value: null as THREE.Texture | null },
    tFilm: { value: null as THREE.Texture | null },
    invVP: { value: new THREE.Matrix4() },
    filmVP: { value: new THREE.Matrix4() },
    w: { value: 1 },
    toneMappingExposure: { value: 1 },
  };

  constructor(private renderer: THREE.WebGLRenderer, samples: number) {
    const s = renderer.getDrawingBufferSize(new THREE.Vector2());
    const depthTexture = new THREE.DepthTexture(s.x, s.y);
    depthTexture.type = THREE.FloatType;
    this.rt = new THREE.WebGLRenderTarget(s.x, s.y, { type: THREE.HalfFloatType, depthTexture, samples });
    this.uni.tScene.value = this.rt.texture;
    this.uni.tDepth.value = depthTexture;
    this.quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({
      uniforms: this.uni,
      vertexShader: 'varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }',
      fragmentShader: /* glsl */`
        #include <common>
        #include <tonemapping_pars_fragment>
        uniform sampler2D tScene, tDepth, tFilm; uniform mat4 invVP, filmVP; uniform float w;
        varying vec2 vUv;
        void main() {
          // the live image, tone-mapped and encoded exactly as the renderer does on screen
          vec3 live = texture2D(tScene, vUv).rgb;
          live = AgXToneMapping(live);
          live = sRGBTransferOETF(vec4(live, 1.0)).rgb;
          // where this pixel's surface was in the film's last frame
          float z = texture2D(tDepth, vUv).x;
          vec4 p = invVP * vec4(vUv * 2.0 - 1.0, z * 2.0 - 1.0, 1.0);
          p /= p.w;
          vec4 f = filmVP * vec4(p.xyz, 1.0);
          vec2 fuv = f.xy / f.w * 0.5 + 0.5;
          // full weight across the whole film frame; a soft edge only outside it (taller or wider screens)
          float inside = step(0.0, f.w)
            * smoothstep(-0.03, 0.0, fuv.x) * smoothstep(1.03, 1.0, fuv.x)
            * smoothstep(-0.22, 0.0, fuv.y) * smoothstep(1.22, 1.0, fuv.y);   // tall screens: a long, soft edge
          vec3 film = texture2D(tFilm, clamp(fuv, 0.0, 1.0)).rgb;
          gl_FragColor = vec4(mix(live, film, w * inside), 1.0);
        }`,
      depthTest: false, depthWrite: false, toneMapped: false,
    }));
    this.quad.frustumCulled = false;
    this.qScene.add(this.quad);
  }

  /** The film's last frame (an sRGB-encoded image, sampled as is) and the camera it was taken from. */
  begin(film: THREE.Texture, filmCam: THREE.PerspectiveCamera) {
    film.colorSpace = THREE.NoColorSpace;
    film.flipY = true;
    film.needsUpdate = true;
    this.uni.tFilm.value = film;
    filmCam.updateMatrixWorld(true);
    filmCam.updateProjectionMatrix();
    this.uni.filmVP.value.multiplyMatrices(filmCam.projectionMatrix, filmCam.matrixWorldInverse);
    this.active = true;
    this.weight = 1;
  }

  setSize() {
    const s = this.renderer.getDrawingBufferSize(new THREE.Vector2());
    this.rt.setSize(s.x, s.y);
  }

  render(scene: THREE.Scene, camera: THREE.PerspectiveCamera) {
    const r = this.renderer;
    const s = r.getDrawingBufferSize(new THREE.Vector2());
    if (s.x !== this.rt.width || s.y !== this.rt.height) this.rt.setSize(s.x, s.y);
    camera.updateMatrixWorld(true);
    this.uni.invVP.value.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse).invert();
    this.uni.w.value = this.weight;
    this.uni.toneMappingExposure.value = r.toneMappingExposure;
    r.setRenderTarget(this.rt);
    r.render(scene, camera);
    r.setRenderTarget(null);
    r.render(this.qScene, this.qCam);
  }

  end() {
    this.active = false;
    this.rt.dispose();
    this.uni.tFilm.value?.dispose();
  }
}
