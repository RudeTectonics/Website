/**
 * The journey: PARALLAX beyond the arrival, as a walk through images rather than a modelled city.
 *
 * Each scene is one full-screen WebGL pass over a photograph (or a render, or a frame of the film) and its depth map
 * (tools/journey/depth.py). Moving forward dollies the camera into the image: near things move more than far ones
 * (depth-weighted reprojection), and the pointer sways the view a little. A building first appears as luminous
 * construction lines, drawn from its own edges and depth, and resolves into the photograph as the visitor arrives;
 * the next scene blooms in through a watercolour wash with a pigment rim, the language of the opening film.
 *
 * Works are plates on a dark exhibition wall: the portfolio's image with watercolour-bled edges, the project's own
 * drawings constructing themselves, regulating lines, notes in the architect's hand (facts from the record only),
 * and signage typography. The museum leads into the walkable gallery of the live world.
 *
 * Content: public/journey/journey.json (tools/journey/build_journey.py). Images load as the visitor approaches them.
 */
import * as THREE from 'three';

type Note = [string, number, number] | string;
export type JScene = {
  id: string; chapter: string; kind: 'full' | 'plate' | 'gallery' | 'index';
  image?: string; depth?: string; drawing?: string; images?: string[];
  kicker?: string; title: string; text?: string; meta?: string[]; notes?: Note[]; role?: string;
  responsibilities?: string[]; credits?: string[]; source?: string; number?: string; mood?: string;
  index?: { id: string; name: string; location: string; visit: boolean }[];
  lines?: string; action?: string; light?: string; project?: string;
};

const BASE = new URL('./journey/', location.href).href;
const REST = 0.42;              // where a scene is "arrived": the photograph resolved, the words in place
const T = 0.24;                 // the last part of each scene is the transition into the next

const VERT = 'varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }';
const FRAG = /* glsl */`
  uniform sampler2D tColor, tDepth; uniform vec2 uView, uTexel; uniform vec4 uRect; uniform float uImgAspect;
  uniform float uPush, uSketch, uIn, uPlate, uHasImage, uSeed, uTime, uReduced; uniform vec2 uMouse; uniform vec3 uWall;
  varying vec2 vUv;
  float h21(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
  float noise(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
    return mix(mix(h21(i), h21(i + vec2(1, 0)), f.x), mix(h21(i + vec2(0, 1)), h21(i + vec2(1, 1)), f.x), f.y); }
  float fbm(vec2 p) { float a = 0.5, s = 0.0; for (int i = 0; i < 5; i++) { s += a * noise(p); p *= 2.03; a *= 0.5; } return s; }
  float lum(vec3 c) { return dot(c, vec3(0.2126, 0.7152, 0.0722)); }
  void main() {
    vec2 s = vUv;
    // the wall behind plates (and the ground of index pages): dark, warm, a faint mottle
    vec3 wall = uWall * (0.92 + 0.12 * fbm(s * vec2(uView.x / uView.y, 1.0) * 3.0 + uSeed));
    float vig = 1.0 - 0.35 * pow(length((s - 0.5) * vec2(1.1, 1.0)), 2.2);
    vec3 col = wall * vig;
    float alpha = 1.0;
    vec2 r = (s - uRect.xy) / (uRect.zw - uRect.xy);
    float inside = step(0.0, r.x) * step(r.x, 1.0) * step(0.0, r.y) * step(r.y, 1.0);
    if (uHasImage > 0.5) {
      // cover the rectangle with the image, keeping its proportions
      float ra = (uRect.z - uRect.x) * uView.x / max(1.0, (uRect.w - uRect.y) * uView.y);
      vec2 iuv = r;
      if (ra > uImgAspect) iuv.y = (r.y - 0.5) * uImgAspect / ra + 0.5; else iuv.x = (r.x - 0.5) * ra / uImgAspect + 0.5;
      // the camera: dolly toward a focus with depth-weighted magnification (inverse mapping by fixed-point steps)
      vec2 f = vec2(0.5, 0.46);
      vec2 q = iuv;
      for (int i = 0; i < 5; i++) {
        float d = texture2D(tDepth, q).r;
        float m = 1.0 + uPush * (0.10 + 0.22 * d);
        q = f + (iuv - f) / m - uMouse * 0.010 * (d - 0.35);
      }
      q = clamp(q, 0.001, 0.999);
      vec3 photo = texture2D(tColor, q).rgb;
      // the drawing: edges of light and of depth as luminous lines on dark paper, with a little graphite hatching
      vec2 e = uTexel * 1.25;
      float l00 = lum(texture2D(tColor, q + vec2(-e.x, -e.y)).rgb), l10 = lum(texture2D(tColor, q + vec2(0.0, -e.y)).rgb),
            l20 = lum(texture2D(tColor, q + vec2(e.x, -e.y)).rgb), l01 = lum(texture2D(tColor, q + vec2(-e.x, 0.0)).rgb),
            l21 = lum(texture2D(tColor, q + vec2(e.x, 0.0)).rgb), l02 = lum(texture2D(tColor, q + vec2(-e.x, e.y)).rgb),
            l12 = lum(texture2D(tColor, q + vec2(0.0, e.y)).rgb), l22 = lum(texture2D(tColor, q + vec2(e.x, e.y)).rgb);
      float gx = (l20 + 2.0 * l21 + l22) - (l00 + 2.0 * l01 + l02), gy = (l02 + 2.0 * l12 + l22) - (l00 + 2.0 * l10 + l20);
      float dd = length(vec2(texture2D(tDepth, q + vec2(e.x * 2.0, 0.0)).r - texture2D(tDepth, q - vec2(e.x * 2.0, 0.0)).r,
                             texture2D(tDepth, q + vec2(0.0, e.y * 2.0)).r - texture2D(tDepth, q - vec2(0.0, e.y * 2.0)).r));
      float line = smoothstep(0.10, 0.42, length(vec2(gx, gy))) * 0.85 + smoothstep(0.03, 0.12, dd) * 0.6;
      float L = lum(photo);
      float hatch = step(0.62, fract((q.x * uView.x * 0.9 + q.y * uView.y * 0.9) * 0.18)) * smoothstep(0.55, 0.15, L) * 0.18;
      vec3 paper = uWall * 1.25 + vec3(0.02, 0.018, 0.015);
      vec3 sketch = paper + vec3(0.96, 0.92, 0.85) * clamp(line + hatch * 0.6, 0.0, 1.0) * 0.95
                  + photo * 0.06;
      vec3 img = mix(photo, sketch, uSketch);
      // plates: the print's edge bleeds like watercolour into the wall, with a darker rim of pigment
      float edge = 1.0;
      if (uPlate > 0.5) {
        vec2 px = r * (uRect.zw - uRect.xy) * uView;                 // pixels from the plate's corner
        vec2 sz = (uRect.zw - uRect.xy) * uView;
        float dist = min(min(px.x, sz.x - px.x), min(px.y, sz.y - px.y));
        float n = fbm(s * vec2(uView.x / uView.y, 1.0) * 9.0 + uSeed) * 34.0 - 10.0;
        edge = smoothstep(0.0, 26.0, dist - n);
        float rim = smoothstep(0.0, 10.0, dist - n) * (1.0 - smoothstep(10.0, 30.0, dist - n));
        img *= 1.0 - 0.18 * rim;
        img = mix(img, img * vec3(1.02, 0.97, 0.9), 0.3);
        edge *= inside;
      }
      col = mix(col, img, edge);
    }
    // arriving: the scene blooms in through a watercolour wash, softer and paler at its spreading edge
    if (uIn < 1.0) {
      float k = uIn * 1.35 - 0.2;
      float field = length((s - vec2(0.5, 0.48)) * vec2(uView.x / uView.y, 1.0)) * 0.9 + fbm(s * 3.2 + uSeed) * 0.55;
      float m = smoothstep(field - 0.06, field + 0.02, k);
      float rim = smoothstep(field - 0.10, field - 0.02, k) * (1.0 - smoothstep(field - 0.0, field + 0.05, k));
      col = mix(col, col * vec3(0.78, 0.8, 0.86), rim * 0.6);
      alpha = m;
    }
    // one grain for everything (the film's)
    float g = h21(s * uView + fract(uTime * 7.13) * 91.7) - 0.5;
    col += g * 0.035 * (1.0 - uReduced * 0.5);
    gl_FragColor = vec4(col, alpha);
  }`;

const WALLS: Record<string, [number, number, number]> = {
  sunset: [0.075, 0.06, 0.05], dusk: [0.055, 0.052, 0.058], blue: [0.04, 0.047, 0.06], night: [0.045, 0.043, 0.042],
};

type Layer = { mat: THREE.ShaderMaterial; mesh: THREE.Mesh; ready: boolean; aspect: number; dispose: () => void };

const sm = (e0: number, e1: number, x: number) => { const t = Math.min(1, Math.max(0, (x - e0) / (e1 - e0))); return t * t * (3 - 2 * t); };
const el = (tag: string, cls = '', html = '') => { const e = document.createElement(tag); if (cls) e.className = cls; if (html) e.innerHTML = html; return e; };
const esc = (s: string) => s.replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]!));

export class Journey {
  root = document.getElementById('journey')!;
  open = false;
  scenes: JScene[] = [];
  pos = 0;
  private target = 0;
  private renderer: THREE.WebGLRenderer;
  private cam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
  private scene = new THREE.Scene();
  private layers = new Map<number, Layer>();
  private overlays = new Map<number, HTMLElement>();
  private loader = new THREE.TextureLoader();
  private mouse = new THREE.Vector2();
  private mouseT = new THREE.Vector2();
  private lastInput = 0;
  private time = 0;
  private stage: HTMLElement;
  private bar: HTMLElement;

  constructor(private opts: { reduced: boolean; onExit: (to: 'arrival' | 'gallery') => void; onSound: () => void;
    soundLabel: () => string }) {
    const canvas = el('canvas', 'j-gl') as HTMLCanvasElement;
    this.root.appendChild(canvas);
    this.stage = el('div', 'j-stage');
    this.root.appendChild(this.stage);
    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: false, alpha: false, powerPreference: 'high-performance' });
    this.renderer.setPixelRatio(Math.min(devicePixelRatio, 1.5));
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.setClearColor(0x0b0b0c, 1);
    this.renderer.autoClear = true;
    // chrome: the name (back to the arrival), the atlas, sound; a thin line of progress with the three chapters
    const top = el('header', 'j-top');
    const home = el('button', 'wordmark small j-home', 'PARALLAX') as HTMLButtonElement;
    home.onclick = () => this.opts.onExit('arrival');
    const nav = el('nav', 'j-nav');
    const atlas = el('button', '', 'Atlas') as HTMLButtonElement;
    atlas.onclick = () => this.toggleAtlas();
    const snd = el('button', 'j-sound', this.opts.soundLabel()) as HTMLButtonElement;
    snd.onclick = () => { this.opts.onSound(); snd.textContent = this.opts.soundLabel(); };
    const back = el('button', '', 'The arrival') as HTMLButtonElement;
    back.onclick = () => this.opts.onExit('arrival');
    nav.append(atlas, snd, back);
    top.append(home, nav);
    this.root.appendChild(top);
    this.bar = el('div', 'j-progress', '<span></span>');
    this.root.appendChild(this.bar);
    this.root.appendChild(el('p', 'j-hint', 'Scroll or swipe to walk on'));
    this.bindInput();
    addEventListener('resize', () => this.resize());
    this.resize();
  }

  async load() {
    // the architect's hand (Architects Daughter, SIL Open Font Licence; journey/fonts)
    try { const f = new FontFace('Architects Daughter', `url(${BASE}fonts/ArchitectsDaughter-Regular.ttf)`); document.fonts.add(await f.load()); } catch { /* a cursive fallback */ }
    const r = await fetch(BASE + 'journey.json');
    this.scenes = (await r.json()).scenes as JScene[];
    this.buildAtlas();
    const ticks = this.bar;
    this.scenes.forEach((s, i) => {
      if (i && s.chapter !== this.scenes[i - 1].chapter) {
        const t = el('i', '', s.chapter);
        t.style.left = `${(i / this.scenes.length) * 100}%`;
        ticks.appendChild(t);
      }
    });
  }

  /* ------------------------------------------------------------------ open, close, jump */
  show(at = 0) {
    this.open = true;
    this.root.hidden = false;
    requestAnimationFrame(() => this.root.classList.add('on'));
    this.pos = this.target = at + (at === 0 ? 0.08 : REST);
    this.lastInput = performance.now();
    this.resize();
  }

  hide() {
    this.root.classList.remove('on');
    this.open = false;
    setTimeout(() => { if (!this.open) this.root.hidden = true; }, 900);
  }

  jump(i: number) {
    this.root.classList.add('dip');
    setTimeout(() => {
      this.pos = this.target = i + REST;
      this.root.classList.remove('dip');
    }, 420);
    this.closeAtlas();
  }

  /* ------------------------------------------------------------------ input */
  private bindInput() {
    const N = () => this.scenes.length;
    const clamp = (v: number) => Math.min(N() - 0.02, Math.max(0, v));
    this.root.addEventListener('wheel', (e) => {
      if ((e.target as HTMLElement).closest('.j-scroll')) return;
      e.preventDefault();
      const d = e.deltaMode === 1 ? e.deltaY * 16 : e.deltaMode === 2 ? e.deltaY * innerHeight : e.deltaY;
      this.target = clamp(this.target + d * 0.0011);
      this.lastInput = performance.now();
    }, { passive: false });
    let ty = -1;
    this.root.addEventListener('touchstart', (e) => { ty = e.touches[0].clientY; this.lastInput = performance.now(); }, { passive: true });
    this.root.addEventListener('touchmove', (e) => {
      if (ty < 0 || (e.target as HTMLElement).closest('.j-scroll')) return;
      const y = e.touches[0].clientY;
      this.target = clamp(this.target + ((ty - y) / innerHeight) * 1.6);
      ty = y;
      this.lastInput = performance.now();
    }, { passive: true });
    this.root.addEventListener('touchend', () => { ty = -1; });
    addEventListener('keydown', (e) => {
      if (!this.open || (e.target as HTMLElement)?.closest?.('input, textarea')) return;
      const cur = Math.floor(this.target - REST + 0.5);
      if (['ArrowDown', 'PageDown', ' ', 'ArrowRight'].includes(e.key)) { this.target = clamp(cur + 1 + REST); e.preventDefault(); }
      if (['ArrowUp', 'PageUp', 'ArrowLeft'].includes(e.key)) { this.target = clamp(Math.max(0, cur - 1) + REST); e.preventDefault(); }
      if (e.key === 'Escape') this.closeAtlas();
      this.lastInput = performance.now();
    });
    this.root.addEventListener('pointermove', (e) => {
      this.mouseT.set((e.clientX / innerWidth) * 2 - 1, -((e.clientY / innerHeight) * 2 - 1));
    });
  }

  private resize() {
    this.renderer.setSize(innerWidth, innerHeight, false);
    this.overlays.forEach((o, i) => this.layoutOverlay(i, o));
  }

  /* ------------------------------------------------------------------ layers (WebGL) */
  private plateRect(sc: JScene, aspect: number): [number, number, number, number] {
    if (sc.kind === 'full' || !sc.image) return [0, 0, 1, 1];
    const W = innerWidth, H = innerHeight, portrait = H > W;
    if (portrait) {
      const w = W * 0.88, h = Math.min(H * 0.42, w / aspect);
      const x0 = (W - Math.min(w, h * aspect)) / 2;
      return [x0 / W, 1 - (H * 0.09 + h) / H, (x0 + Math.min(w, h * aspect)) / W, 1 - (H * 0.09) / H];
    }
    // landscape: the plate on the left; portrait prints are taller and narrower
    const maxW = W * 0.5, maxH = H * 0.66;
    let w = maxW, h = w / aspect;
    if (h > maxH) { h = maxH; w = h * aspect; }
    const x0 = W * 0.07, y0 = (H - h) / 2 - H * 0.02;
    return [x0 / W, 1 - (y0 + h) / H, (x0 + w) / W, 1 - y0 / H];
  }

  private layer(i: number): Layer | undefined {
    if (i < 0 || i >= this.scenes.length) return undefined;
    let L = this.layers.get(i);
    if (L) return L;
    const sc = this.scenes[i];
    const wall = WALLS[sc.light ?? 'night'] ?? WALLS.night;
    const uni = {
      tColor: { value: null as THREE.Texture | null }, tDepth: { value: null as THREE.Texture | null },
      uView: { value: new THREE.Vector2(innerWidth, innerHeight) }, uTexel: { value: new THREE.Vector2(1 / 1600, 1 / 900) },
      uRect: { value: new THREE.Vector4(0, 0, 1, 1) }, uImgAspect: { value: 16 / 9 },
      uPush: { value: 0 }, uSketch: { value: 0 }, uIn: { value: 1 }, uPlate: { value: sc.kind === 'plate' ? 1 : 0 },
      uHasImage: { value: 0 }, uSeed: { value: i * 7.31 }, uTime: { value: 0 }, uReduced: { value: this.opts.reduced ? 1 : 0 },
      uMouse: { value: new THREE.Vector2() }, uWall: { value: new THREE.Color(...wall) },
    };
    const mat = new THREE.ShaderMaterial({ uniforms: uni, vertexShader: VERT, fragmentShader: FRAG, transparent: true,
      depthTest: false, depthWrite: false });
    const mesh = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), mat);
    mesh.frustumCulled = false;
    L = { mat, mesh, ready: !sc.image, aspect: 16 / 9, dispose: () => {} };
    this.layers.set(i, L);
    if (sc.image) {
      const lay = L;
      const load = (u: string, srgb: boolean) => new Promise<THREE.Texture>((res, rej) => this.loader.load(BASE + u, (t) => {
        t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
        t.minFilter = THREE.LinearMipmapLinearFilter;
        t.anisotropy = 4;
        res(t);
      }, undefined, rej));
      Promise.all([load(sc.image, true), sc.depth ? load(sc.depth, false) : Promise.resolve(null)]).then(([c, d]) => {
        const img = c.image as HTMLImageElement;
        lay.aspect = img.width / img.height;
        uni.tColor.value = c;
        uni.tDepth.value = d ?? c;
        uni.uTexel.value.set(1 / img.width, 1 / img.height);
        uni.uImgAspect.value = lay.aspect;
        uni.uHasImage.value = 1;
        lay.ready = true;
        lay.dispose = () => { c.dispose(); d?.dispose(); };
        const o = this.overlays.get(i);
        if (o) this.layoutOverlay(i, o);
      }).catch(() => { lay.ready = true; /* a missing image (e.g. the private plates in a public build) leaves the wall */ });
    }
    return L;
  }

  private prune(i: number) {
    for (const [k, L] of this.layers) {
      if (k < i - 2 || k > i + 3) {
        L.dispose(); L.mat.dispose(); L.mesh.geometry.dispose(); this.layers.delete(k);
      }
    }
    for (const [k, o] of this.overlays) if (k < i - 1 || k > i + 2) { o.remove(); this.overlays.delete(k); }
  }

  /* ------------------------------------------------------------------ overlays (words, drawings, lines) */
  private overlay(i: number): HTMLElement | undefined {
    if (i < 0 || i >= this.scenes.length) return undefined;
    let o = this.overlays.get(i);
    if (o) return o;
    const sc = this.scenes[i];
    o = el('section', `j-scene j-k-${sc.kind} mood-${sc.mood ?? 'none'}`);
    o.setAttribute('aria-label', sc.title);
    if (sc.kind === 'gallery' && !sc.images?.length) o.classList.add('noprints');
    const words = el('div', 'j-words');
    if (sc.number) words.appendChild(el('div', 'j-number', esc(sc.number)));
    if (sc.kicker) words.appendChild(el('p', 'j-kicker', esc(sc.kicker)));
    words.appendChild(el(sc.kind === 'plate' ? 'h2' : 'h2', 'j-title', esc(sc.title)));
    if (sc.meta?.length) words.appendChild(el('ul', 'j-meta', sc.meta.map((m) => `<li>${esc(m)}</li>`).join('')));
    if (sc.role) words.appendChild(el('p', 'j-role', esc(sc.role)));
    if (sc.text) words.appendChild(el('p', 'j-text', esc(sc.text)));
    if (sc.kind === 'gallery') {
      if (sc.responsibilities?.length) {
        words.appendChild(el('p', 'j-sub', 'From the portfolio: responsibilities'));
        words.appendChild(el('ul', 'j-list', sc.responsibilities.map((m) => `<li>${esc(m)}</li>`).join('')));
      }
      if (sc.credits?.length) {
        words.appendChild(el('p', 'j-sub', 'Project team (public sources)'));
        words.appendChild(el('ul', 'j-list j-credits', sc.credits.map((m) => `<li>${esc(m)}</li>`).join('')));
      }
      if (sc.source) words.appendChild(el('p', 'j-source', esc(sc.source)));
    }
    if (sc.action === 'walk-gallery') {
      const b = el('button', 'j-cta', 'Walk into the gallery') as HTMLButtonElement;
      b.onclick = () => this.opts.onExit('gallery');
      const r = el('button', 'j-cta j-cta-quiet', 'Return to the arrival') as HTMLButtonElement;
      r.onclick = () => this.opts.onExit('arrival');
      words.append(b, r);
    }
    o.appendChild(words);
    // the index of works: twenty names, the seven that can be visited are doorways
    if (sc.kind === 'index' && sc.index) {
      const list = el('ol', 'j-worklist j-scroll');
      sc.index.forEach((p) => {
        const li = el('li', p.visit ? 'visit' : '');
        li.innerHTML = `<span class="n">${esc(p.name)}</span><span class="l">${esc(p.location)}</span>`;
        if (p.visit) {
          const k = this.scenes.findIndex((s) => s.id === p.id);
          li.tabIndex = 0;
          li.setAttribute('role', 'button');
          li.onclick = () => this.jump(k);
          li.onkeydown = (e) => { if (e.key === 'Enter') this.jump(k); };
        }
        list.appendChild(li);
      });
      o.appendChild(list);
    }
    // gallery: the project's other images as small prints with bled edges
    if (sc.kind === 'gallery' && sc.images?.length) {
      const row = el('div', 'j-prints');
      sc.images.forEach((u, k) => {
        const f = el('figure', 'j-print');
        const im = new Image();
        im.alt = '';
        im.decoding = 'async';
        im.loading = 'eager';
        im.src = BASE + u;
        im.onerror = () => f.remove();
        f.style.setProperty('--d', `${k * 0.12}s`);
        f.appendChild(im);
        row.appendChild(f);
      });
      o.appendChild(row);
    }
    // the drawing that constructs itself, and the regulating lines and notes around a plate
    if (sc.drawing) {
      const dr = el('div', 'j-drawing');
      const im = new Image();
      im.alt = '';
      im.src = BASE + sc.drawing;
      im.onerror = () => dr.remove();
      im.onload = () => o!.classList.toggle('tall-drawing', im.naturalWidth / im.naturalHeight < 1.4);
      dr.appendChild(im);
      o.appendChild(dr);
    }
    if (sc.kind === 'plate' || sc.lines) o.appendChild(document.createElementNS('http://www.w3.org/2000/svg', 'svg'));
    (sc.notes ?? []).forEach((n, k) => {
      const t = typeof n === 'string' ? n : n[0];
      const ne = el('p', 'j-note', esc(t));
      ne.dataset.k = String(k);
      if (typeof n !== 'string') { ne.dataset.x = String(n[1]); ne.dataset.y = String(n[2]); }
      o!.appendChild(ne);
    });
    this.stage.appendChild(o);
    this.overlays.set(i, o);
    this.layoutOverlay(i, o);
    return o;
  }

  /** Place a scene's drawing, notes and regulating lines around its plate (or across a full-frame image). */
  private layoutOverlay(i: number, o: HTMLElement) {
    const sc = this.scenes[i];
    const L = this.layers.get(i);
    const W = innerWidth, H = innerHeight;
    const [x0, y0, x1, y1] = this.plateRect(sc, L?.aspect ?? 16 / 9);
    const px = { l: x0 * W, r: x1 * W, t: (1 - y1) * H, b: (1 - y0) * H };
    o.style.setProperty('--pl', `${px.l}px`); o.style.setProperty('--pr', `${px.r}px`);
    o.style.setProperty('--pt', `${px.t}px`); o.style.setProperty('--pb', `${px.b}px`);
    o.classList.toggle('tall', (L?.aspect ?? 1.6) < 1.05 && W > H);
    const svg = o.querySelector('svg');
    if (svg) {
      svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
      svg.setAttribute('class', 'j-lines');
      const lines: string[] = [];
      const over = 0.06;
      const seg = (ax: number, ay: number, bx: number, by: number, k: number) => {
        const dx = bx - ax, dy = by - ay;
        const len = Math.hypot(dx, dy) * (1 + 2 * over);
        lines.push(`<path pathLength="1" style="--k:${k}" d="M${(ax - dx * over).toFixed(1)} ${(ay - dy * over).toFixed(1)} L${(bx + dx * over).toFixed(1)} ${(by + dy * over).toFixed(1)}" data-len="${len.toFixed(0)}"/>`);
      };
      if (sc.kind === 'plate') {
        const { l, r, t, b } = px, w = r - l, h = b - t, g = 0.618;
        seg(l, t, r, t, 0); seg(r, t, r, b, 1); seg(l, b, r, b, 2); seg(l, t, l, b, 3);       // the frame, overshooting
        seg(l + w * g, t, l + w * g, b, 4); seg(l, t + h * (1 - g), r, t + h * (1 - g), 5);   // golden sections
        seg(l, b, r, t, 6); seg(l, t, l + w * g, b, 7);                                       // diagonals
        seg(l - w * 0.05, t + h * 0.46, r + w * 0.5, t + h * 0.46, 8);                        // the horizon
      } else if (sc.lines === 'skyline') {
        // over a full frame: a horizon and a few verticals, like construction lines on a photograph
        seg(0.04 * W, 0.56 * H, 0.96 * W, 0.56 * H, 0);
        [0.33, 0.48, 0.62].forEach((x, k) => seg(x * W, 0.12 * H, x * W, 0.7 * H, k + 1));
        seg(0.2 * W, 0.7 * H, 0.8 * W, 0.18 * H, 4);
      }
      svg.innerHTML = lines.join('');
    }
    // notes: beside a plate (stacked on its open side), or at their place on a full frame
    o.querySelectorAll<HTMLElement>('.j-note').forEach((ne) => {
      const k = Number(ne.dataset.k);
      if (ne.dataset.x) { ne.style.left = `${Number(ne.dataset.x) * 100}%`; ne.style.top = `${Number(ne.dataset.y) * 100}%`; }
      else if (sc.kind === 'plate' && W > H && px.r - px.l > 520) { ne.style.left = `${px.l + (k % 2) * (px.r - px.l) * 0.55}px`; ne.style.top = `${px.b + 14 + Math.floor(k / 2) * 30}px`; }
      else if (sc.kind === 'plate' && W > H) { ne.style.left = `${px.r + 26}px`; ne.style.top = `${px.b - 34 - (2 - k) * 30}px`; }
      else { ne.style.left = `${px.l}px`; ne.style.top = `${px.b + 10 + k * 26}px`; }
    });
  }

  /* ------------------------------------------------------------------ the atlas */
  private atlasEl?: HTMLElement;
  private buildAtlas() {
    const a = el('div', 'j-atlas');
    a.hidden = true;
    const chapters: Record<string, string> = { '': 'The arrival', I: 'I · The city', II: 'II · Works', III: 'III · The museum' };
    // a drawn map: the coast to the west, the mountains to the east, the city between (an architect's plan, not a map)
    a.innerHTML = `<svg class="j-map" viewBox="0 0 400 300" aria-hidden="true">
      <path d="M40 20 C70 60 55 110 80 150 S70 230 110 280" />
      <path d="M300 30 l18 30 l14 -18 l20 40 l16 -12 l22 50" />
      <path d="M150 120 l0 -60 M162 120 l0 -78 M174 120 l0 -50 M186 120 l0 -66 M198 120 l0 -40" />
      <path d="M120 200 h60 v30 h-60 z M200 210 h40 v20 h-40 z" />
      <circle cx="140" cy="250" r="6" /></svg>`;
    const cols = el('div', 'j-atlas-cols');
    let cur: HTMLElement | undefined, curCh = '-';
    this.scenes.forEach((s, i) => {
      if (s.kind === 'gallery') return;
      if (s.chapter !== curCh) {
        curCh = s.chapter;
        cur = el('div', 'j-atlas-col');
        cur.appendChild(el('h3', '', esc(chapters[s.chapter] ?? s.chapter)));
        cols.appendChild(cur);
      }
      const b = el('button', '', esc(s.kind === 'plate' ? `${s.number} ${s.title}` : s.title)) as HTMLButtonElement;
      b.onclick = () => this.jump(i);
      cur!.appendChild(b);
    });
    const x = el('button', 'j-atlas-close', 'Close') as HTMLButtonElement;
    x.onclick = () => this.closeAtlas();
    a.append(cols, x);
    this.root.appendChild(a);
    this.atlasEl = a;
  }
  private toggleAtlas() { if (this.atlasEl) this.atlasEl.hidden = !this.atlasEl.hidden; }
  private closeAtlas() { if (this.atlasEl) this.atlasEl.hidden = true; }

  /* ------------------------------------------------------------------ the frame */
  frame(dt: number) {
    if (!this.open || !this.scenes.length) return;
    this.time += dt;
    const N = this.scenes.length;
    // left alone, the walk settles where the current scene is arrived (never stranded mid-transition)
    if (performance.now() - this.lastInput > 1400) {
      const rest = Math.min(N - 1, Math.max(0, Math.round(this.target - REST))) + REST;
      this.target += (rest - this.target) * (1 - Math.exp(-dt * 1.6));
    }
    const k = this.opts.reduced ? 1 : 1 - Math.exp(-dt * 3.2);
    this.pos += (this.target - this.pos) * k;
    this.mouse.lerp(this.mouseT, 1 - Math.exp(-dt * 2));
    const i = Math.min(N - 1, Math.floor(this.pos)), p = this.pos - i;
    (this.bar.firstElementChild as HTMLElement).style.width = `${(this.pos / N) * 100}%`;
    this.root.querySelector('.j-hint')?.classList.toggle('off', this.pos > 0.6);
    this.prune(i);
    // preload ahead
    for (let k2 = i - 1; k2 <= i + 2; k2++) { this.layer(k2); this.overlay(k2); }
    this.scene.clear();
    const cur = this.layer(i)!, nxt = this.layer(i + 1);
    const t = sm(1 - T, 1, p);
    const set = (L: Layer, j: number, push: number, sketch: number, reveal: number) => {
      const u = L.mat.uniforms;
      u.uPush.value = this.opts.reduced ? 0 : push;
      u.uSketch.value = sketch;
      u.uIn.value = reveal;
      u.uTime.value = this.time;
      u.uMouse.value.copy(this.opts.reduced ? new THREE.Vector2() : this.mouse);
      u.uView.value.set(innerWidth, innerHeight);
      const r = this.plateRect(this.scenes[j], L.aspect);
      u.uRect.value.set(...r);
      this.scene.add(L.mesh);
    };
    // the current scene: lines resolve into the photograph as the visitor arrives; then the camera keeps moving in
    const firstSketch = i === 0 ? 0 : 1 - sm(0.02, REST - 0.06, p);
    set(cur, i, p, firstSketch * 0.92, 1);
    if (nxt && t > 0) { nxt.mesh.renderOrder = 1; set(nxt, i + 1, 0, 0.92, t); }
    cur.mesh.renderOrder = 0;
    this.renderer.render(this.scene, this.cam);
    // words and drawings: in while arriving, out while leaving
    this.overlays.forEach((o, j) => {
      const sc = this.scenes[j];
      let v = 0, d = 0;
      if (j === i) { v = sm(0.12, REST, p) * (1 - sm(1 - T - 0.06, 1 - T * 0.4, p)); d = sm(0.05, REST + 0.1, p); }
      o.style.opacity = String(v);
      o.style.pointerEvents = v > 0.5 ? 'auto' : 'none';
      o.style.setProperty('--draw', String(d));
      o.style.setProperty('--leave', String(sm(1 - T - 0.1, 1, j === i ? p : 0)));
      o.classList.toggle('current', j === i && v > 0.5);
      void sc;
    });
  }
}
