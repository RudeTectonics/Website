/**
 * The swarm (3 January 2027, the owner: "the transition from the video to the website needs more, thinner, finer lines
 * that develop faster all over the screen ... wireframe lines everywhere going crazy in all directions, very very thin
 * lines, and then it comes into focus fast ... 100x thinner ... 500x more, going in all directions, creating the space
 * very fast").
 *
 * Hundreds of thousands of hairlines, generated on the GPU from nothing but their index (no geometry is stored): at
 * the film's hand-over each line is flung out somewhere in the space around the visitor at its own angle and length,
 * turning and travelling, over half of them as construction lines drawn long past the corners (after the owner's
 * hand-drawn inspiration sheet); within about a second and a half every one of them folds onto one of the museum's own
 * edges (the drawing's segments, held in a small texture) and fades as the drawing takes over. Each line is a single
 * pixel drawn almost transparent (a tenth or less of a line's light): alone it is finer than any line can be drawn,
 * together they build the space.
 */
import * as THREE from 'three';

export class Swarm {
  mesh: THREE.LineSegments;
  private mat: THREE.ShaderMaterial;
  constructor(segs: { a: THREE.Vector3; b: THREE.Vector3 }[], count: number) {
    // the museum's edges: two texels a segment (its ends), in a float texture 1024 wide
    const M = Math.max(1, segs.length), Wt = 1024, Ht = Math.ceil((M * 2) / Wt);
    const data = new Float32Array(Wt * Ht * 4);
    segs.forEach((s, i) => { data.set([s.a.x, s.a.y, s.a.z, 1], i * 8); data.set([s.b.x, s.b.y, s.b.z, 1], i * 8 + 4); });
    const tex = new THREE.DataTexture(data, Wt, Ht, THREE.RGBAFormat, THREE.FloatType);
    tex.minFilter = tex.magFilter = THREE.NearestFilter; tex.needsUpdate = true;
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(new Float32Array(count * 2 * 3), 3));   // unused: the index is gl_VertexID
    this.mat = new THREE.ShaderMaterial({
      glslVersion: THREE.GLSL3,
      vertexShader: /* glsl */`
uniform sampler2D uSeg; uniform float uM, uTime, uCount; uniform vec3 uEye;
out float vA;
float h(float n){ return fract(sin(n * 127.1 + 311.7) * 43758.5453); }
vec3 edge(float i, float e){ float t = i * 2.0 + e; return texelFetch(uSeg, ivec2(int(mod(t, 1024.0)), int(floor(t / 1024.0))), 0).xyz; }
void main(){
  float id = float(gl_VertexID / 2), end = float(gl_VertexID % 2);
  float a1 = h(id), a2 = h(id + 17.3), a3 = h(id + 41.9), a4 = h(id + 73.1), a5 = h(id + 91.7), a6 = h(id + 13.7);
  // where it is flung: all round the eye, near and far, at any angle, a long line or a short one
  vec3 dir = normalize(vec3(a1 - 0.5, (a2 - 0.5) * 0.8, a3 - 0.5));
  vec3 c = uEye + vec3((a4 - 0.5) * 80.0, (a5 - 0.2) * 24.0, (a6 - 0.5) * 80.0) * pow(h(id + 7.7), 0.7);
  float L = 2.0 + 38.0 * pow(h(id + 3.3), 2.0);
  // it turns and travels while it is loose
  float sp = (h(id + 5.1) - 0.5) * 3.0;
  float an = sp * uTime, cs = cos(an), sn = sin(an);
  dir = vec3(dir.x * cs - dir.z * sn, dir.y, dir.x * sn + dir.z * cs);
  c += vec3(h(id + 9.9) - 0.5, (h(id + 2.2) - 0.5) * 0.5, h(id + 4.4) - 0.5) * 18.0 * uTime;
  vec3 loose = c + dir * L * (end - 0.5);
  // and folds onto one of the museum's edges, quickly, each at its own moment
  float si = floor(h(id + 29.0) * uM);
  vec3 home = edge(si, end);
  // (3 January 2027, the owner's hand-drawn inspiration) over half of them are construction lines: the edge itself,
  // drawn long past both its corners and a little off its place, which slides and shortens onto the true line, as a
  // draughtsman's line settles; the rest come in loose from anywhere
  float cons = step(h(id + 99.0), 0.55);
  if (cons > 0.5) {
    vec3 A = edge(si, 0.0), B = edge(si, 1.0), m = (A + B) * 0.5, d = normalize(B - A + vec3(1e-4));
    vec3 side = normalize(cross(d, abs(d.y) > 0.9 ? vec3(1.0, 0.0, 0.0) : vec3(0.0, 1.0, 0.0)));
    float ext = length(B - A) * (2.0 + 5.0 * h(id + 37.0)) + 6.0 + 20.0 * h(id + 43.0);
    loose = m + d * ext * (end - 0.5) + side * (h(id + 53.0) - 0.5) * 3.0 + vec3(0.0, (h(id + 59.0) - 0.5) * 1.5, 0.0);
  }
  float d0 = 0.2 + 0.45 * h(id + 11.0);
  float k = smoothstep(d0, d0 + 0.55, uTime);
  k = k * k * (3.0 - 2.0 * k);
  vec3 p = mix(loose, home, k);
  // each line gives up its light as it lands (a hundred land on every edge: they must not pile into a glare)
  vA = smoothstep(0.0, 0.1, uTime) * (1.0 - smoothstep(1.3, 2.2, uTime)) * (0.35 + 0.65 * h(id + 61.0)) * (1.0 - 0.9 * k) * mix(1.0, 0.45, cons);   // aligned lines overlap: each lighter
  gl_Position = projectionMatrix * viewMatrix * vec4(p, 1.0);
}`,
      fragmentShader: /* glsl */`
uniform vec3 uInk; uniform float uAlpha; in float vA; out vec4 outColor;
void main(){ outColor = vec4(uInk, vA * uAlpha); }`,
      uniforms: { uSeg: { value: tex }, uM: { value: M }, uTime: { value: 0 }, uCount: { value: count }, uEye: { value: new THREE.Vector3() },
        uInk: { value: new THREE.Color(0xf6f3ec) }, uAlpha: { value: 0.045 } },
      transparent: true, depthWrite: false, depthTest: false, blending: THREE.AdditiveBlending,
    });
    this.mesh = new THREE.LineSegments(g, this.mat);
    this.mesh.frustumCulled = false;
    this.mesh.renderOrder = 5;
  }
  /** t: seconds after the film's hand-over; the eye: where the visitor stands */
  frame(t: number, eye: THREE.Vector3) {
    this.mat.uniforms.uTime.value = t;
    this.mat.uniforms.uEye.value.copy(eye);
    this.mesh.visible = t >= 0 && t < 2.6;
  }
  dispose() { this.mesh.geometry.dispose(); (this.mat.uniforms.uSeg.value as THREE.Texture).dispose(); this.mat.dispose(); }
}
