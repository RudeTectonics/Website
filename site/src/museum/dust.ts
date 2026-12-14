/**
 * The title that turns to dust: the word is set in its own typeface on a hidden canvas, every inked pixel becomes one
 * point (about one device pixel, so at rest it is the type itself, exactly), and the points are released by a soft
 * front that crosses the word, drifting on a slow, curling air and fading as they go. No fragments, no glow: the
 * smallest marks, moving smoothly. All motion is computed in the vertex shader from time; the CPU only sets uniforms.
 */
const VS = `#version 300 es
in vec2 aPos; in float aA; in vec2 aR;
uniform vec2 uRes; uniform vec2 uCentre; uniform float uEmerge, uDissolve, uDpr, uSpread;
out float vA; out float vAge;
float h(float x){ return fract(sin(x * 91.3458) * 47453.5453); }
void main(){
  // emerging: each mark settles into place from a slight scatter, the letters drawing in from a wider spacing
  float e = smoothstep(aR.x * 0.45, aR.x * 0.45 + 0.55, uEmerge);
  vec2 p = aPos;
  p.x = uCentre.x + (p.x - uCentre.x) * (1.0 + uSpread * (1.0 - smoothstep(0.0, 1.0, uEmerge)));
  p += (vec2(h(aR.y * 13.1), h(aR.y * 7.7)) - 0.5) * 10.0 * uDpr * (1.0 - e);
  // dissolving: an uneven front drifts across the word; each grain has its own moment, its own life and its own path,
  // loosens a little before it lets go, then rises and drifts on a slow curling air, fading at its own pace
  float xn = (aPos.x - uCentre.x) / uRes.x + 0.5;
  float r1 = h(aR.y * 5.1), r2 = h(aR.y * 9.7), r3 = h(aR.x * 3.9 + aR.y);
  float front = xn * 0.4 + aR.x * 0.4 - 0.06;        // the first grains let go at once, the last near the end
  float life = 0.2 + 0.3 * r1;
  float age = clamp((uDissolve - front) / life, 0.0, 1.0);
  float pre = clamp((uDissolve - front + 0.06) / 0.06, 0.0, 1.0) * (1.0 - step(0.0001, age));   // the loosening
  float a2 = age * age;
  float s = aR.y * 6.2831;
  vec2 drift = vec2(0.35 + 0.5 * sin(s), -0.25 - 0.55 * r2) * a2 * (70.0 + 90.0 * r3)
             + vec2(sin(s * 3.0 + age * (3.0 + 3.0 * r1)), cos(s * 2.0 + age * (2.5 + 2.0 * r2))) * age * (4.0 + 7.0 * r3)
             + vec2(sin(s * 11.0), cos(s * 13.0)) * pre * 0.6;
  p += drift * uDpr;
  float fadeStart = 0.08 + 0.5 * r2;
  float shimmer = 0.88 + 0.12 * sin(age * (9.0 + 8.0 * r3) + s);
  vA = aA * e * (1.0 - smoothstep(fadeStart, 1.0, age)) * mix(1.0, shimmer, step(0.0001, age));
  vAge = age;
  gl_Position = vec4(p / uRes * 2.0 - 1.0, 0.0, 1.0);
  gl_Position.y = -gl_Position.y;
  gl_PointSize = uDpr * mix(1.0, 1.2 + 0.25 * h(aR.x * 7.3), age);
}`;
const FS = `#version 300 es
precision mediump float;
in float vA; in float vAge; uniform vec3 uInk; out vec4 o;
void main(){
  // at rest a mark is a square pixel (the type stays crisp); released, it is a soft round grain
  float d = length(gl_PointCoord - 0.5);
  float round = 1.0 - smoothstep(0.32, 0.5, d);
  float a = vA * mix(1.0, round, step(0.001, vAge));
  if (a < 0.004) discard;
  o = vec4(uInk * a, a);
}`;

export class Dust {
  private gl: WebGL2RenderingContext | null;
  private prog?: WebGLProgram;
  private n = 0;
  private u: Record<string, WebGLUniformLocation | null> = {};
  private vao?: WebGLVertexArrayObject | null;
  private dpr = 1;
  private centre = [0, 0];
  emerge = 0;
  dissolve = 0;
  spread = 0.08;
  constructor(private canvas: HTMLCanvasElement, private text: HTMLElement) {
    this.gl = canvas.getContext('webgl2', { premultipliedAlpha: true, alpha: true, antialias: false });
  }
  get ok() { return !!this.gl; }

  /** set the word on a hidden canvas exactly as the page sets it, and make one mark per inked pixel */
  layout() {
    const gl = this.gl;
    if (!gl) return;
    this.dpr = Math.min(2, devicePixelRatio || 1);
    const W = Math.round(innerWidth * this.dpr), H = Math.round(innerHeight * this.dpr);
    this.canvas.width = W; this.canvas.height = H;
    this.canvas.style.width = innerWidth + 'px'; this.canvas.style.height = innerHeight + 'px';
    const cs = getComputedStyle(this.text);
    const rect = this.text.getBoundingClientRect();
    const size = parseFloat(cs.fontSize) * this.dpr;
    const ls = parseFloat(cs.letterSpacing) * this.dpr || 0;
    const word = this.text.textContent!.replace(/\s+/g, '');
    const c = document.createElement('canvas');
    c.width = W; c.height = H;
    const g = c.getContext('2d')!;
    g.fillStyle = '#fff';
    g.font = `${cs.fontWeight} ${size}px ${cs.fontFamily}`;
    g.textBaseline = 'alphabetic';
    // letters one by one, so the spacing is the page's on every browser
    const widths = [...word].map((ch) => g.measureText(ch).width);
    const total = widths.reduce((a, b) => a + b, 0) + ls * (word.length - 1);
    const m = g.measureText(word);
    const asc = m.actualBoundingBoxAscent, desc = m.actualBoundingBoxDescent;
    const cx = (rect.left + rect.width / 2) * this.dpr, cy = (rect.top + rect.height / 2) * this.dpr;
    let x = cx - total / 2;
    const base = cy + (asc - desc) / 2;
    [...word].forEach((ch, i) => { g.fillText(ch, x, base); x += widths[i] + ls; });
    this.centre = [cx, cy];
    const x0 = Math.max(0, Math.floor(cx - total / 2 - 4)), x1 = Math.min(W, Math.ceil(cx + total / 2 + 4));
    const y0 = Math.max(0, Math.floor(base - asc - 4)), y1 = Math.min(H, Math.ceil(base + desc + 4));
    const img = g.getImageData(x0, y0, Math.max(1, x1 - x0), Math.max(1, y1 - y0));
    const d = img.data, iw = img.width;
    const pts: number[] = [];
    for (let j = 0; j < img.height; j++) for (let i = 0; i < iw; i++) {
      const a = d[(j * iw + i) * 4 + 3];
      if (a > 6) pts.push(x0 + i + 0.5, y0 + j + 0.5, a / 255, Math.random(), Math.random());
    }
    this.n = pts.length / 5;
    if (!this.prog) {
      const sh = (type: number, src: string) => { const s = gl.createShader(type)!; gl.shaderSource(s, src); gl.compileShader(s); if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) console.warn(gl.getShaderInfoLog(s)); return s; };
      const p = gl.createProgram()!;
      gl.attachShader(p, sh(gl.VERTEX_SHADER, VS)); gl.attachShader(p, sh(gl.FRAGMENT_SHADER, FS));
      gl.linkProgram(p);
      this.prog = p;
      for (const k of ['uRes', 'uCentre', 'uEmerge', 'uDissolve', 'uDpr', 'uSpread', 'uInk']) this.u[k] = gl.getUniformLocation(p, k);
    }
    const p = this.prog!;
    this.vao = gl.createVertexArray();
    gl.bindVertexArray(this.vao);
    const buf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(pts), gl.STATIC_DRAW);
    const at = (name: string, n: number, off: number) => { const l = gl.getAttribLocation(p, name); gl.enableVertexAttribArray(l); gl.vertexAttribPointer(l, n, gl.FLOAT, false, 20, off * 4); };
    at('aPos', 2, 0); at('aA', 1, 2); at('aR', 2, 3);
    gl.bindVertexArray(null);
  }

  draw() {
    const gl = this.gl;
    if (!gl || !this.prog) return;
    gl.viewport(0, 0, this.canvas.width, this.canvas.height);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    gl.useProgram(this.prog);
    gl.uniform2f(this.u.uRes, this.canvas.width, this.canvas.height);
    gl.uniform2f(this.u.uCentre, this.centre[0], this.centre[1]);
    gl.uniform1f(this.u.uEmerge, this.emerge);
    gl.uniform1f(this.u.uDissolve, this.dissolve);
    gl.uniform1f(this.u.uDpr, this.dpr);
    gl.uniform1f(this.u.uSpread, this.spread);
    gl.uniform3f(this.u.uInk, 0.95, 0.94, 0.92);
    gl.bindVertexArray(this.vao!);
    gl.drawArrays(gl.POINTS, 0, this.n);
    gl.bindVertexArray(null);
  }
  dispose() {
    this.gl?.getExtension('WEBGL_lose_context')?.loseContext();
  }
}
