import {
  AdditiveBlending,
  BoxGeometry,
  Color,
  CylinderGeometry,
  InstancedMesh,
  Matrix4,
  PlaneGeometry,
  ShaderMaterial,
  Vector3,
  type Material,
  type Scene,
} from 'three';

/**
 * Street lighting: slender blackened-steel masts with linear luminaires, and soft pools
 * of light on the paving after dusk (faked with additive decals — no per-pixel lights).
 */
export class StreetLights {
  private pools: ShaderMaterial;

  constructor(scene: Scene, spots: Array<[number, number, number?]>, poleMat: Material, headMat: Material) {
    const n = spots.length;
    const pole = new CylinderGeometry(0.045, 0.07, 6.2, 8);
    pole.translate(0, 3.1, 0);
    const arm = new BoxGeometry(0.08, 0.08, 1.2);
    arm.translate(0, 6.1, 0.5);
    const head = new BoxGeometry(0.14, 0.05, 1.0);
    head.translate(0, 6.03, 0.7);
    const poles = new InstancedMesh(pole, poleMat, n);
    const arms = new InstancedMesh(arm, poleMat, n);
    const heads = new InstancedMesh(head, headMat, n);
    const decal = new PlaneGeometry(9, 9);
    decal.rotateX(-Math.PI / 2);
    this.pools = new ShaderMaterial({
      uniforms: { intensity: { value: 0 }, color: { value: new Color(1.0, 0.78, 0.56) } },
      vertexShader: `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix*modelViewMatrix*instanceMatrix*vec4(position,1.0); }`,
      fragmentShader: `uniform float intensity; uniform vec3 color; varying vec2 vUv;
        void main(){ float d = length(vUv-0.5)*2.0; float a = pow(max(0.0, 1.0-d), 2.2); gl_FragColor = vec4(color*a*intensity, 1.0); }`,
      transparent: true,
      depthWrite: false,
      blending: AdditiveBlending,
      polygonOffset: true,
      polygonOffsetFactor: -4,
    });
    const pools = new InstancedMesh(decal, this.pools, n);
    const m = new Matrix4();
    spots.forEach(([x, z, rot = 0], i) => {
      m.makeRotationY(rot).setPosition(x, 0, z);
      poles.setMatrixAt(i, m);
      arms.setMatrixAt(i, m);
      heads.setMatrixAt(i, m);
      const o = new Vector3(0, 0, 0.7).applyAxisAngle(new Vector3(0, 1, 0), rot);
      pools.setMatrixAt(i, new Matrix4().makeTranslation(x + o.x, 0.04, z + o.z));
    });
    poles.castShadow = arms.castShadow = true;
    for (const im of [poles, arms, heads, pools]) {
      im.computeBoundingSphere();
      scene.add(im);
    }
    pools.renderOrder = 2;
  }

  setNight(n: number): void {
    this.pools.uniforms.intensity.value = n * 0.55;
  }
}
