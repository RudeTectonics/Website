import {
  AdditiveBlending,
  BufferAttribute,
  BufferGeometry,
  EdgesGeometry,
  LineSegments,
  Mesh,
  ShaderMaterial,
  Sphere,
  Vector3,
  type Object3D,
} from 'three';

/**
 * The drawn city (Phase 1.1 opening, states A–B): the architecture's edges, extracted from the real
 * geometry, drawn outward from a point like a pen tracing the plan, before the physical city
 * resolves behind them. Inspired by the architect's own website concept (wireframe massing that
 * becomes an inhabited place); no third-party imagery is used.
 */
export class Wireframe {
  readonly lines: LineSegments;
  readonly uniforms = {
    origin: { value: new Vector3() },
    front: { value: 0 },
    gain: { value: 0 },
    fade: { value: 1 },
  };

  constructor(root: Object3D, centre: Vector3, radius: number, maxObjectRadius = 220) {
    const chunks: Float32Array[] = [];
    const s = new Sphere();
    const v = new Vector3();
    root.updateMatrixWorld(true);
    root.traverse((o) => {
      const m = o as Mesh;
      if (!m.isMesh || !m.geometry || (m as unknown as { isInstancedMesh?: boolean }).isInstancedMesh) return;
      if (!m.geometry.boundingSphere) m.geometry.computeBoundingSphere();
      s.copy(m.geometry.boundingSphere!).applyMatrix4(m.matrixWorld);
      if (s.radius > maxObjectRadius || s.center.distanceTo(centre) - s.radius > radius) return;
      const e = new EdgesGeometry(m.geometry, 28);
      const p = e.getAttribute('position');
      const out = new Float32Array(p.count * 3);
      for (let i = 0; i < p.count; i++) {
        v.fromBufferAttribute(p, i).applyMatrix4(m.matrixWorld);
        out.set([v.x, v.y, v.z], i * 3);
      }
      chunks.push(out);
      e.dispose();
    });
    const total = chunks.reduce((n, c) => n + c.length, 0);
    const all = new Float32Array(total);
    let o = 0;
    for (const c of chunks) {
      all.set(c, o);
      o += c.length;
    }
    const g = new BufferGeometry();
    g.setAttribute('position', new BufferAttribute(all, 3));
    const mat = new ShaderMaterial({
      uniforms: this.uniforms,
      vertexShader: /* glsl */ `
        varying vec3 vW;
        void main(){ vW = position; gl_Position = projectionMatrix * viewMatrix * vec4(position, 1.0); }`,
      fragmentShader: /* glsl */ `
        uniform vec3 origin; uniform float front, gain, fade; varying vec3 vW;
        void main(){
          float d = distance(vW, origin);
          float drawn = 1.0 - smoothstep(front - 6.0, front, d);
          float edge = exp(-abs(d - front) * 0.35) * step(d, front + 2.0);
          float a = (drawn * 0.55 + edge * 1.6) * gain * fade;
          if (a < 0.002) discard;
          gl_FragColor = vec4(vec3(1.0, 0.93, 0.82) * a, 1.0);
        }`,
      blending: AdditiveBlending,
      transparent: true,
      depthWrite: false,
      fog: false,
      toneMapped: false,
    });
    this.lines = new LineSegments(g, mat);
    this.lines.frustumCulled = false;
    this.lines.renderOrder = 5;
    this.lines.visible = false;
  }

  set(origin: Vector3, front: number, gain: number, fade: number): void {
    this.uniforms.origin.value.copy(origin);
    this.uniforms.front.value = front;
    this.uniforms.gain.value = gain;
    this.uniforms.fade.value = fade;
    this.lines.visible = gain * fade > 0.001;
  }
}
