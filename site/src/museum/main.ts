/**
 * PARALLAX: the museum (MASTER PROMPT "From Imagination to Reality").
 *
 * Threshold (sound or silence) -> the opening film (tools/film/opening_v2.py), which ends on one long pencil line ->
 * the line leaves the paper and draws the pavilion in space -> the pavilion materialises out of graphite into concrete,
 * stone and light -> stillness. From the pavilion: forward the ARCHITECTURE wing, left ART, right VISION. In the
 * Architecture wing each project hangs as a graphite study made from its photograph; opening it (stages A-G) carries the
 * drawing into the photograph and the project's text, and back to the same place on the wall.
 *
 * Routes (shareable; plain names so they also survive hosts that pass only #name): #pavilion  #architecture
 *   #architecture-ID (at a frame)  #art  #concepts (Concepts & Houses; #vision also read)  #works-ID (a project, open)  #about  #services  #contact  #text.
 *   The older #/architecture, #/works/ID forms are still read.
 * Query: ?intro=0 (no film or line)  ?hud=0 (no interface)  ?tier=low|high  ?pr=N (pixel ratio)  ?t=SECONDS (freeze the
 *        line sequence at a time, for screenshots)
 */
import '@fontsource/cormorant-garamond/300.css';
import '@fontsource/cormorant-garamond/300-italic.css';
import '@fontsource/cormorant-garamond/400.css';
import '@fontsource/jost/100.css';
import '@fontsource/jost/200.css';
import '@fontsource/jost/300.css';
import '@fontsource/jost/400.css';
import './museum.css';
import * as THREE from 'three';
import { b2t, loadTexture, Lines, PAPER, Pictures, Plate, poseOf as importPose, quad, SHADERS, type MuseumDef, type Pose } from './engine';

declare global { interface Window { __museum?: Record<string, unknown>; __museumDebug?: Record<string, unknown> } }
const Q = new URLSearchParams(location.search);
const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const BASE = new URL('./museum/', location.href).href;
const FILM = new URL('./film2/', location.href).href;
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
// the half-size renders only where the screen itself is small in device pixels (phones), or on request
const small = Q.get('tier') === 'low' || (Q.get('tier') !== 'high' && Math.max(screen.width, screen.height) * (devicePixelRatio || 1) < 1400);
const HUD = Q.get('hud') !== '0';
window.__museum = { state: 'loading' };

// ------------------------------------------------------------------------------------------------ content

interface More { src: string; caption: string; kind: 'photo' | 'drawing' }
interface Project {
  id: string; wing: string; frame: string; name: string; short: string; location: string; type: string; status: string;
  facts: [string, string][]; concept: string; description: string; role: string[]; credits: string;
  sketch: string; photo: string; photo_caption: string; more: More[]; study?: boolean;
}
interface WingItem { id: string; title: string; note: string; image?: string }
interface Content {
  person: string; featured: string; projects: Project[];
  about: { title: string; body: string[] }; services: { title: string; groups: [string, string[]][] };
  contact: { title: string; body: string }; art: WingItem[]; vision: WingItem[];
}

const esc = (s: string) => s.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]!));

// ------------------------------------------------------------------------------------------------ renderer

const canvas = $<HTMLCanvasElement>('gl');
let renderer: THREE.WebGLRenderer;
try {
  renderer = new THREE.WebGLRenderer({ canvas, antialias: false, alpha: true, premultipliedAlpha: false, powerPreference: 'high-performance' });
} catch {
  renderer = undefined as unknown as THREE.WebGLRenderer;
}
const PR = Math.min(Number(Q.get('pr')) || devicePixelRatio || 1, small ? 1.5 : 2);

const camera = new THREE.PerspectiveCamera(50, 16 / 9, 0.05, 300);
const rts: THREE.WebGLRenderTarget[] = [];
let compRT: THREE.WebGLRenderTarget;
const plateScenes = [new THREE.Scene(), new THREE.Scene(), new THREE.Scene()];
const picScene = new THREE.Scene();
const lineScene = new THREE.Scene();
const ortho = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);

const comp = quad(SHADERS.COMP_FS, {
  t0: { value: null }, t1: { value: null }, t2: { value: null }, w: { value: new THREE.Vector3(1, 0, 0) },
  uReveal: { value: 1 }, uWash: { value: 1 }, uColour: { value: 1 }, uTime: { value: 0 }, uPaper: { value: new THREE.Vector3(PAPER.r, PAPER.g, PAPER.b) },
  uRes: { value: new THREE.Vector2(1, 1) },
});
comp.material.blending = THREE.NoBlending;
const compScene = new THREE.Scene(); compScene.add(comp);
const blit = quad(/* glsl */`uniform sampler2D t; uniform float uDim; uniform vec3 uShade; varying vec2 vUv;
  void main(){ vec4 c = texture2D(t, vUv); gl_FragColor = vec4(mix(c.rgb, uShade, uDim), max(c.a, uDim)); }`,
{ t: { value: null }, uDim: { value: 0 }, uShade: { value: new THREE.Vector3(0.105, 0.1, 0.094) } });
blit.material.blending = THREE.NoBlending;
const blitScene = new THREE.Scene(); blitScene.add(blit);

// the viewer: one picture, from its frame on the wall to the whole screen (stages B-G)
const viewerMat = new THREE.ShaderMaterial({
  vertexShader: /* glsl */`uniform vec4 uRect; varying vec2 vUv;
    void main(){ vUv = uv; vec2 p = mix(uRect.xy, uRect.zw, uv); gl_Position = vec4(p, 0.0, 1.0); }`,
  fragmentShader: SHADERS.VIEW_FS,
  uniforms: {
    uRect: { value: new THREE.Vector4(-1, -1, 1, 1) }, tScene: { value: null }, tSketch: { value: null }, tPhoto: { value: null },
    tLines: { value: null }, tTone: { value: null }, uP: { value: 0 }, uHasPhoto: { value: 1 }, uShade: { value: 0 }, uOnPaper: { value: 0 },
    uR0: { value: new THREE.Vector4(0, 0, 1, 1) }, uPaper: { value: new THREE.Vector3(0.95, 0.94, 0.91) }, uRes: { value: new THREE.Vector2(1, 1) },
    uImg: { value: new THREE.Vector2(1, 1) }, uA: { value: 1 },
  },
  depthTest: false, depthWrite: false, transparent: true,
});
const viewerMesh = new THREE.Mesh(new THREE.PlaneGeometry(1, 1).translate(0.5, 0.5, 0), viewerMat);
viewerMesh.frustumCulled = false;
const viewerScene = new THREE.Scene(); viewerScene.add(viewerMesh);
// a plain photograph or drawing, for the further images (stage F)
const flatMat = new THREE.ShaderMaterial({
  vertexShader: viewerMat.vertexShader,
  // drawings from the portfolio are stored as line coverage in alpha: shown as graphite on paper
  fragmentShader: /* glsl */`uniform sampler2D t; uniform float uA; uniform float uPaperBg; varying vec2 vUv;
    void main(){ vec4 s = texture2D(t, vUv);
      vec3 c = uPaperBg > 0.5 ? mix(vec3(0.95, 0.94, 0.91), vec3(0.16, 0.15, 0.14), s.a) : s.rgb;
      gl_FragColor = vec4(c, uA); }`,
  uniforms: { uRect: { value: new THREE.Vector4() }, t: { value: null }, uA: { value: 0 }, uPaperBg: { value: 0 } },
  depthTest: false, depthWrite: false, transparent: true,
});
const flatMesh = new THREE.Mesh(viewerMesh.geometry, flatMat);
flatMesh.frustumCulled = false;
const flatScene = new THREE.Scene(); flatScene.add(flatMesh);

let W = 1, H = 1;
function resize() {
  W = innerWidth; H = innerHeight;
  renderer.setPixelRatio(PR);
  renderer.setSize(W, H, false);
  canvas.style.width = W + 'px'; canvas.style.height = H + 'px';
  const w = Math.round(W * PR), h = Math.round(H * PR);
  for (const rt of [...rts, compRT]) rt?.setSize(w, h);
  comp.material.uniforms.uRes.value.set(w, h);
  viewerMat.uniforms.uRes.value.set(w, h);
  lines?.mat.uniforms.uRes.value.set(w, h);
}

// ------------------------------------------------------------------------------------------------ the museum

let def: MuseumDef;
let content: Content;
const plates = new Map<string, Plate>();
let pictures: Pictures;
let lines: Lines | undefined;

function plate(name: string) {
  let p = plates.get(name);
  if (!p) {
    p = new Plate(name, def, BASE, small);
    plates.set(name, p);
  }
  return p;
}

type Place = 'pavilion' | 'architecture' | 'art' | 'vision' | `close:${string}`;
const CAM_OF = (p: Place) => (p === 'pavilion' ? 'hero' : p === 'architecture' ? 'arch' : p.startsWith('close:') ? 'close_' + p.slice(6) : p);
/** the plate a place is seen in: its own render, or its room's while that is not there */
const PLATE_OF = (p: Place) => (def.plates[CAM_OF(p)] ? CAM_OF(p) : p.startsWith('close:') ? 'arch' : CAM_OF(p));
const poseOf = (p: Place): Pose => importPose(def.cameras[CAM_OF(p)]);
const ARCH_ORDER: string[] = [];          // frame ids along the wall, left to right

/** a pose from Blender coordinates */
const P = (loc: number[], target: number[], vfov: number, roll = 0): Pose & { roll?: number } => ({ pos: b2t(loc), target: b2t(target), vfov, roll });

// camera state
let pose: Pose & { roll?: number };
let place: Place = 'pavilion';
const weights = new Map<string, number>();       // plate name -> weight
interface Move { path: (Pose & { roll?: number })[]; dur: number; t: number; a: string; b: string; m0: number; m1: number; resolve: () => void }
let move: Move | undefined;
const ease = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
const smooth = (a: number, b: number, x: number) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };

function catmull(pts: THREE.Vector3[], u: number) {
  const n = pts.length - 1;
  const s = Math.min(n - 1e-6, Math.max(0, u * n));
  const i = Math.floor(s), t = s - i;
  const p0 = pts[Math.max(0, i - 1)], p1 = pts[i], p2 = pts[i + 1], p3 = pts[Math.min(n, i + 2)];
  const t2 = t * t, t3 = t2 * t;
  return new THREE.Vector3(
    0.5 * (2 * p1.x + (-p0.x + p2.x) * t + (2 * p0.x - 5 * p1.x + 4 * p2.x - p3.x) * t2 + (-p0.x + 3 * p1.x - 3 * p2.x + p3.x) * t3),
    0.5 * (2 * p1.y + (-p0.y + p2.y) * t + (2 * p0.y - 5 * p1.y + 4 * p2.y - p3.y) * t2 + (-p0.y + 3 * p1.y - 3 * p2.y + p3.y) * t3),
    0.5 * (2 * p1.z + (-p0.z + p2.z) * t + (2 * p0.z - 5 * p1.z + 4 * p2.z - p3.z) * t2 + (-p0.z + 3 * p1.z - 3 * p2.z + p3.z) * t3));
}
function along(path: (Pose & { roll?: number })[], u: number): Pose & { roll?: number } {
  const n = path.length - 1;
  const s = Math.min(n, u * n), i = Math.min(n - 1, Math.floor(s)), t = s - i;
  return {
    pos: catmull(path.map((p) => p.pos), u), target: catmull(path.map((p) => p.target), u),
    vfov: path[i].vfov + (path[i + 1].vfov - path[i].vfov) * t,
    roll: (path[i].roll ?? 0) + ((path[i + 1].roll ?? 0) - (path[i].roll ?? 0)) * t,
  };
}

/** walk the camera along a path, blending plate a into plate b between m0 and m1 of the way */
function go(path: (Pose & { roll?: number })[], dur: number, a: string, b: string, m0 = 0.35, m1 = 0.8) {
  return new Promise<void>((resolve) => {
    move?.resolve();
    if (reduced) { dur = Math.min(dur, 0.7); path = [path[0], path[path.length - 1]]; m0 = 0; m1 = 1; }
    move = { path: [pose, ...path], dur, t: 0, a, b, m0, m1, resolve };
  });
}

// the routes between places (Blender coordinates; see tools/museum/museum.py)
function route(from: Place, to: Place): (Pose & { roll?: number })[] {
  // the waypoints come with the renders (museum.json, written by tools/museum/museum3.py)
  const key = `${from}>${to}`;
  const r = (def as MuseumDef & { routes?: Record<string, { loc: number[]; target: number[]; vfov: number }[]> }).routes?.[key];
  if (r) return [...r.map((w) => P(w.loc, w.target, w.vfov)), poseOf(to)];
  return [poseOf(to)];
}
const MOVE_DUR = (from: Place, to: Place) => (from.startsWith('close:') && to.startsWith('close:') ? 1.7 : from === 'architecture' && to.startsWith('close:') ? 2.1 : to.startsWith('close:') || from.startsWith('close:') ? 2.1 : 4.2);   // the rooms are large now: unhurried walks

let busy = false;
async function travel(to: Place) {
  if (to === place || busy) return;
  // between two wings, through the pavilion
  const wing = (p: Place) => (p.startsWith('close:') ? 'architecture' : p);
  if (place.startsWith('close:') && !to.startsWith('close:') && to !== 'architecture') { await travel('architecture'); }
  if (wing(place) !== 'pavilion' && wing(to) !== 'pavilion' && wing(place) !== wing(to)) { await travel('pavilion'); }
  if (to.startsWith('close:') && place !== 'architecture' && !place.startsWith('close:')) { await travel('architecture'); }
  if (to === place) return;
  busy = true;
  const from = place;
  const pa = PLATE_OF(from), pb = PLATE_OF(to);
  if (!def.plates[pb]) { busy = false; return; }          // that room has not been rendered
  await plate(pb).ready.catch(() => undefined);
  setPlace(to, true);
  const lateral = from.startsWith('close:') && to.startsWith('close:');
  await go(route(from, to), MOVE_DUR(from, to), pa, pb, lateral ? 0.3 : 0.45, lateral ? 0.7 : 0.9);
  busy = false;
  setPlace(to, false);
  prefetch();
}

function prefetch() {
  const next: string[] = (place === 'pavilion' ? ['arch', 'art', 'vision'] : place === 'architecture' ? ARCH_ORDER.map((f) => 'close_' + f) : []).filter((n) => def.plates[n]);
  next.forEach((n, i) => setTimeout(() => plate(n).ready.catch(() => undefined), 300 * i));
}

// ------------------------------------------------------------------------------------------------ interface

const compass = $('compass'), here = compass.querySelector('.c-here') as HTMLElement;
const NAMES: Record<string, string> = { pavilion: 'Atrium', architecture: 'Architecture', art: 'Art · the courtyard', vision: 'Concepts & Houses' };
function setPlace(p: Place, moving: boolean) {
  place = p;
  const wing = p.startsWith('close:') ? 'architecture' : p;
  compass.dataset.at = wing;
  compass.classList.toggle('moving', moving);
  let label = NAMES[wing];
  if (p.startsWith('close:')) {
    const id = p.slice(6), i = ARCH_ORDER.indexOf(id);
    label = `Architecture · ${i + 1} / ${ARCH_ORDER.length}`;
  }
  here.textContent = label;
  for (const b of compass.querySelectorAll<HTMLButtonElement>('button')) b.setAttribute('aria-current', String(b.dataset.go === wing));
  if (!moving) {
    const h = p === 'pavilion' ? '#pavilion' : p.startsWith('close:') ? `#architecture-${p.slice(6)}` : p === 'vision' ? '#concepts' : `#${p}`;
    if (location.hash !== h && !project) history.replaceState(null, '', h);
    hint();
  }
  document.body.dataset.place = wing;
}

function hint() {
  const el = $('hint');
  if (!HUD) return;
  const touch = matchMedia('(pointer: coarse)').matches;
  const msg: Record<string, string> = {
    pavilion: touch ? 'Swipe up to walk forward · sideways for Art, or Concepts & Houses' : 'Scroll to walk forward · ← → for Art, or Concepts & Houses',
    architecture: touch ? 'Tap a drawing · swipe up to approach' : 'Select a drawing · scroll to approach the wall',
    close: touch ? 'Swipe sideways along the wall · tap to open' : '← → along the wall · select to open',
    art: 'The sculpture courtyard · the sculptures shown are placeholders until the owner\'s works are installed', vision: '',
  };
  el.textContent = msg[place.startsWith('close:') ? 'close' : place] ?? '';
  el.hidden = !el.textContent;
}

// signage and wall labels follow the camera
const signEls = [...document.querySelectorAll<HTMLElement>('[data-sign]')];
let SIGN_AT: Record<string, number[]> = { architecture: [0, 17, 12.1], art: [-14, 3, 11], vision: [14, 3, 11] };   // replaced from museum.json
const labelsEl = $('labels');
const labelEls = new Map<string, HTMLElement>();
function placeOverlays() {
  const show = HUD && place === 'pavilion' && !move && !project && phase === 'museum';
  for (const el of signEls) {
    const v = b2t(SIGN_AT[el.dataset.sign!]).project(camera);
    el.style.transform = `translate(${(v.x * 0.5 + 0.5) * W}px, ${(0.5 - v.y * 0.5) * H}px) translate(-50%, -100%)`;
    el.classList.toggle('on', show && v.z < 1 && Math.abs(v.x) < 1.05);
  }
  const inWing = place.startsWith('close:') ? 'architecture' : place;
  for (const [id, el] of labelEls) {
    const it = pictures.items.get(id)!;
    const wing = id.startsWith('art') ? 'art' : id.startsWith('vision') ? 'vision' : 'architecture';
    const c = it.def.outer;
    const anchor = b2t([c[1][0], c[1][1], c[1][2]]);      // beside the frame, at its bottom right
    const v = anchor.project(camera);
    const near = place === `close:${id}` || (hoverId === id && !move);
    el.style.transform = `translate(${(v.x * 0.5 + 0.5) * W + 14}px, ${(0.5 - v.y * 0.5) * H}px) translate(0, -100%)`;
    el.classList.toggle('on', HUD && !project && !move && wing === inWing && near && phase === 'museum');
  }
}

// ------------------------------------------------------------------------------------------------ input

let hoverId: string | undefined;
const ray = new THREE.Raycaster();
function frameAt(x: number, y: number) {
  const wing = place.startsWith('close:') ? 'architecture' : place;
  if (wing === 'pavilion') return undefined;
  ray.setFromCamera(new THREE.Vector2((x / W) * 2 - 1, 1 - (y / H) * 2), camera);
  const meshes = [...pictures.items.entries()].filter(([id]) => (wing === 'architecture' ? ARCH_ORDER.includes(id) : id.startsWith(wing))).map(([, it]) => it.mesh);
  const hit = ray.intersectObjects(meshes)[0];
  return hit ? [...pictures.items.entries()].find(([, it]) => it.mesh === hit.object)?.[0] : undefined;
}

function act(dir: 'forward' | 'back' | 'left' | 'right') {
  if (phase !== 'museum' || busy || sheetOpen) return;
  if (project) { if (dir === 'back') closeProject(); else if (dir === 'left' || dir === 'right') stepImage(dir === 'left' ? -1 : 1); return; }
  const featured = content.featured;
  if (place === 'pavilion') ({ forward: () => travel('architecture'), left: () => travel('art'), right: () => travel('vision'), back: () => undefined })[dir]();
  else if (place === 'architecture') {
    const mid = Math.floor(ARCH_ORDER.length / 2);
    ({ forward: () => travel(`close:${featured}`), back: () => travel('pavilion'),
      left: () => travel(`close:${ARCH_ORDER[mid - 1]}`), right: () => travel(`close:${ARCH_ORDER[mid + 1]}`) })[dir]();
  } else if (place.startsWith('close:')) {
    const id = place.slice(6), i = ARCH_ORDER.indexOf(id);
    if (dir === 'back') travel('architecture');
    else if (dir === 'forward') openProject(id);
    else {
      const j = i + (dir === 'left' ? -1 : 1);
      if (j >= 0 && j < ARCH_ORDER.length) travel(`close:${ARCH_ORDER[j]}`);
    }
  } else if (place === 'art') { if (dir === 'back' || dir === 'right') travel('pavilion'); }
  else if (place === 'vision') { if (dir === 'back' || dir === 'left') travel('pavilion'); }
}

let wheelAcc = { x: 0, y: 0 }, wheelT = 0;
addEventListener('wheel', (e) => {
  if (sheetOpen || phase !== 'museum') return;
  if (project && (e.target as HTMLElement).closest('#info')) return;      // let the text scroll
  e.preventDefault();
  const now = performance.now();
  if (now - wheelT > 400) wheelAcc = { x: 0, y: 0 };
  wheelT = now;
  wheelAcc.x += e.deltaX; wheelAcc.y += e.deltaY;
  if (busy) return;
  if (Math.abs(wheelAcc.y) > 70 && Math.abs(wheelAcc.y) > Math.abs(wheelAcc.x)) { act(wheelAcc.y > 0 ? 'forward' : 'back'); wheelAcc = { x: 0, y: 0 }; }
  else if (Math.abs(wheelAcc.x) > 70) { act(wheelAcc.x > 0 ? 'right' : 'left'); wheelAcc = { x: 0, y: 0 }; }
}, { passive: false });

let touch0: { x: number; y: number; t: number } | undefined;
addEventListener('touchstart', (e) => { const t = e.touches[0]; touch0 = { x: t.clientX, y: t.clientY, t: performance.now() }; }, { passive: true });
addEventListener('touchend', (e) => {
  if (!touch0 || phase !== 'museum' || sheetOpen) return;
  if (project && (e.target as HTMLElement).closest('#info')) { touch0 = undefined; return; }
  const t = e.changedTouches[0], dx = t.clientX - touch0.x, dy = t.clientY - touch0.y;
  touch0 = undefined;
  if (Math.max(Math.abs(dx), Math.abs(dy)) < 40) return;
  if (Math.abs(dy) > Math.abs(dx)) act(dy < 0 ? 'forward' : 'back'); else act(dx < 0 ? 'right' : 'left');
}, { passive: true });

addEventListener('keydown', (e) => {
  if ((e.target as HTMLElement).closest('input,textarea')) return;
  if (e.key === 'Escape') { if (sheetOpen) closeSheet(); else act('back'); return; }
  if (sheetOpen) return;
  const k: Record<string, 'forward' | 'back' | 'left' | 'right'> = { ArrowUp: 'forward', w: 'forward', ArrowDown: 'back', s: 'back', ArrowLeft: 'left', a: 'left', ArrowRight: 'right', d: 'right' };
  if (k[e.key] && !(e.target as HTMLElement).closest('#info')) { e.preventDefault(); act(k[e.key]); }
  if (e.key === 'Enter' && place.startsWith('close:') && !project && document.activeElement === document.body) openProject(place.slice(6));
});

const pointer = new THREE.Vector2(), pointerEase = new THREE.Vector2();
addEventListener('pointermove', (e) => {
  pointer.set((e.clientX / W) * 2 - 1, (e.clientY / H) * 2 - 1);
  if (phase !== 'museum' || project || move || e.pointerType === 'touch') return;
  const id = frameAt(e.clientX, e.clientY);
  if (id !== hoverId) {
    if (hoverId) pictures.items.get(hoverId)!.target = 0;
    hoverId = id;
    if (id) pictures.items.get(id)!.target = 1;              // stage A: the drawing lifts in the light
    canvas.style.cursor = id ? 'pointer' : '';
  }
});
canvas.addEventListener('click', (e) => {
  if (phase !== 'museum' || project || busy) return;
  const id = frameAt(e.clientX, e.clientY);
  if (id && ARCH_ORDER.includes(id)) openProject(id);
  else if (id) travel(id.startsWith('art') ? 'art' : 'vision');
});

for (const b of compass.querySelectorAll<HTMLButtonElement>('button')) b.onclick = () => {
  if (project) { closeProject().then(() => travel(b.dataset.go as Place)); return; }
  travel(b.dataset.go as Place);
};
for (const s of signEls) { s.onclick = () => travel(s.dataset.sign as Place); }

// ------------------------------------------------------------------------------------------------ projects (stages A-G)

interface Study { sketch: THREE.Texture; lines: THREE.Texture; tone: THREE.Texture; photo: THREE.Texture; paper: [number, number, number]; aspect: number }
const studies = new Map<string, Promise<Study | undefined>>();
function study(p: Project) {
  let s = studies.get(p.id);
  if (!s) {
    s = (async () => {
      try {
        const [sketch, layers, photo] = await Promise.all(['sketch.jpg', 'layers.png', 'photo.jpg'].map((f) => loadTexture(BASE + p.sketch + f)));
        const ln = layers, tone = layers;          // red: line coverage, green: tone (tools/museum/pack_study.py)
        const img = sketch.image as unknown as ImageBitmap;
        // the paper's colour, from the drawing's corner, so the paper reads as the wall's own light
        const c = document.createElement('canvas'); c.width = 24; c.height = 24;
        const g = c.getContext('2d')!; g.drawImage(img, 4, 4, 24, 24, 0, 0, 24, 24);
        const d = g.getImageData(0, 0, 24, 24).data;
        let r = 0, gg = 0, b = 0;
        for (let i = 0; i < d.length; i += 4) { r += d[i]; gg += d[i + 1]; b += d[i + 2]; }
        const n = d.length / 4 * 255;
        return { sketch, lines: ln, tone, photo, paper: [r / n, gg / n, b / n] as [number, number, number], aspect: img.width / img.height };
      } catch { return undefined; }
    })();
    studies.set(p.id, s);
  }
  return s;
}

let project: { p: Project; s?: Study; from: Place; r0: { x: number; y: number; w: number; h: number }; img: number; flat?: THREE.Texture } | undefined;
let viewer = { on: false, rect: { x: 0, y: 0, w: 0, h: 0 }, flat: 0 };
const info = $('info'), infoBody = $('info-body');
const tw = (dur: number, f: (t: number) => void) => new Promise<void>((res) => {
  if (reduced) dur = Math.min(dur, 0.35);
  const t0 = performance.now();
  const step = () => {
    const t = Math.min(1, (performance.now() - t0) / 1000 / dur);
    f(ease(t));
    if (t < 1) requestAnimationFrame(step); else res();
  };
  step();
});
const lerpRect = (a: typeof viewer.rect, b: typeof viewer.rect, t: number) => ({ x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t, w: a.w + (b.w - a.w) * t, h: a.h + (b.h - a.h) * t });
function fit(aspect: number, panel: boolean) {
  const mobile = W < 760;
  const pw = panel && !info.classList.contains('folded') ? (mobile ? 0 : Math.min(560, W * 0.34)) : 0;
  const ph = panel && !info.classList.contains('folded') && mobile ? H * 0.46 : 0;
  const m = mobile ? 14 : 40, top = mobile ? 58 : 70;
  const aw = W - pw - 2 * m, ah = H - ph - top - m;
  let w = aw, h = aw / aspect;
  if (h > ah) { h = ah; w = ah * aspect; }
  return { x: m + (aw - w) / 2, y: top + (ah - h) / 2, w, h };
}
function sfx(name: 'open' | 'close') { audio.play(name); }

async function openProject(id: string) {
  const p = content.projects.find((q) => q.frame === id || q.id === id);
  if (!p || project || busy) return;
  busy = true;
  const from = place;
  const s = await study(p);
  if (place !== `close:${p.frame}`) { busy = false; await travel(`close:${p.frame}`); busy = true; }
  if (hoverId) { pictures.items.get(hoverId)!.target = 0; hoverId = undefined; }
  sfx('open');
  history.pushState({ project: p.id }, '', `#works-${p.id}`);
  const r0 = pictures.rect(p.frame, camera, W, H);
  project = { p, s, from, r0, img: 0 };
  document.body.classList.add('in-project');
  // stage B: the frame comes forward and opens to the screen
  const u = viewerMat.uniforms;
  if (s) { u.tSketch.value = s.sketch; u.tLines.value = s.lines; u.tTone.value = s.tone; u.tPhoto.value = s.photo; u.uPaper.value.set(...s.paper); u.uHasPhoto.value = 1; u.uImg.value.set(s.aspect, 1); }
  u.tScene.value = compRT.texture;
  u.uR0.value.set(r0.x / W, 1 - (r0.y + r0.h) / H, r0.w / W, r0.h / H);
  u.uP.value = 0; u.uOnPaper.value = 0;
  viewer = { on: true, rect: { ...r0 }, flat: 0 };
  pictures.items.get(p.frame)!.mat.uniforms.uFade.value = 0;
  const aspect = s ? s.aspect : r0.w / r0.h;
  const r1 = fit(aspect, false);
  await tw(1.25, (t) => { viewer.rect = lerpRect(r0, r1, t); u.uOnPaper.value = t; blit.material.uniforms.uDim.value = t * 0.94; });
  // stage C: lines, shadows, textures, colour
  if (s) await tw(reduced ? 0.4 : 3.6, (t) => { u.uP.value = t; });
  // stage D is the photograph alone; stage E brings its text in beside it
  fillInfo(p);
  info.hidden = false;
  requestAnimationFrame(() => info.classList.add('on'));
  const r2 = fit(aspect, true);
  await tw(0.8, (t) => { viewer.rect = lerpRect(r1, r2, t); });
  busy = false;
  $('info-close').focus({ preventScroll: true });
}

function fillInfo(p: Project) {
  const i = ARCH_ORDER.indexOf(p.frame);
  const facts = p.facts.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join('');
  const thumbs = [{ src: p.photo, caption: p.photo_caption, kind: 'photo' as const }, ...p.more]
    .map((m, k) => `<button class="i-thumb${k === 0 ? ' on' : ''}" data-img="${k}" aria-label="${esc(m.caption)}"><img src="${BASE + m.src}" alt="" loading="lazy" /></button>`).join('');
  infoBody.innerHTML = `
    <p class="i-kicker">Architecture · ${i + 1} / ${ARCH_ORDER.length}</p>
    <h2 id="info-title">${esc(p.name)}</h2>
    <p class="i-meta">${esc(p.location)}<br />${esc(p.type)}${p.status ? ' · ' + esc(p.status) : ''}</p>
    ${facts ? `<dl class="i-facts">${facts}</dl>` : ''}
    <h3>Concept</h3><p>${esc(p.concept)}</p>${p.description ? `<p>${esc(p.description)}</p>` : ''}
    <h3>Role</h3><ul class="i-role">${p.role.map((r) => `<li>${esc(r)}</li>`).join('')}</ul>
    ${p.credits ? `<p class="i-credits">${esc(p.credits)}</p>` : ''}
    <h3>Images and drawings</h3><div class="i-thumbs">${thumbs}</div>
    <p class="i-cap" id="i-cap">${esc(p.photo_caption)}</p>
    <p class="i-src">Facts: the owner's portfolio and project list. Photographs: the owner's portfolio.</p>`;
  for (const b of infoBody.querySelectorAll<HTMLButtonElement>('[data-img]')) b.onclick = () => showImage(Number(b.dataset.img));
}

// stage F: the further images and drawings
async function showImage(k: number) {
  if (!project || busy) return;
  const p = project.p;
  const all = [{ src: p.photo, caption: p.photo_caption, kind: 'photo' as const }, ...p.more];
  k = (k + all.length) % all.length;
  if (k === project.img) return;
  busy = true;
  for (const b of infoBody.querySelectorAll<HTMLElement>('[data-img]')) b.classList.toggle('on', Number(b.dataset.img) === k);
  $('i-cap').textContent = all[k].caption;
  await tw(0.3, (t) => { viewer.flat = project!.img === 0 ? 0 : 1 - t; viewerMat.uniforms.uShade.value = 0; if (project!.img === 0) viewerAlpha = 1 - t; });
  project.img = k;
  if (k === 0) {
    viewer.rect = fit(project.s ? project.s.aspect : 1, true);
    await tw(0.4, (t) => { viewerAlpha = t; });
  } else {
    const tex = await loadTexture(BASE + all[k].src).catch(() => undefined);
    if (tex) {
      const im = tex.image as unknown as ImageBitmap;
      flatMat.uniforms.t.value = tex;
      flatMat.uniforms.uPaperBg.value = all[k].kind === 'drawing' ? 1 : 0;
      project.flat?.dispose();
      project.flat = tex;
      viewer.rect = fit(im.width / im.height, true);
      await tw(0.4, (t) => { viewer.flat = t; });
    }
  }
  busy = false;
}
const stepImage = (d: number) => project && showImage(project.img + d);
let viewerAlpha = 1;

// stage G: back to the exact place on the wall
async function closeProject() {
  if (!project || busy) return;
  busy = true;
  sfx('close');
  const { p, s, r0, from } = project;
  info.classList.remove('on');
  setTimeout(() => { info.hidden = true; }, 500);
  if (project.img !== 0) {
    await tw(0.3, (t) => { viewer.flat = 1 - t; });
    project.img = 0; viewerAlpha = 1;
  }
  const r = { ...viewer.rect };
  const u = viewerMat.uniforms;
  if (s) await tw(reduced ? 0.3 : 1.5, (t) => { u.uP.value = 1 - t; });
  await tw(1.1, (t) => { viewer.rect = lerpRect(r, r0, t); u.uOnPaper.value = 1 - t; blit.material.uniforms.uDim.value = (1 - t) * 0.94; });
  pictures.items.get(p.frame)!.mat.uniforms.uFade.value = 1;
  viewer.on = false;
  project = undefined;
  document.body.classList.remove('in-project');
  busy = false;
  if (isWork(location.hash)) history.replaceState(null, '', `#architecture-${p.frame}`);
  if (from !== place) await travel(from);
}
$('info-close').onclick = () => closeProject();
$('info-fold').onclick = () => {
  const folded = info.classList.toggle('folded');
  $('info-fold').setAttribute('aria-expanded', String(!folded));
  $('info-fold').textContent = folded ? 'Show text' : 'Hide text';
  if (project) {
    const from = { ...viewer.rect };
    const a = project.img === 0 ? (project.s ? project.s.aspect : 1) : (flatMat.uniforms.t.value.image.width / flatMat.uniforms.t.value.image.height);
    const to = fit(a, true);
    tw(0.6, (t) => { viewer.rect = lerpRect(from, to, t); });
  }
};

// ------------------------------------------------------------------------------------------------ sheets: works, about, services, contact

let sheetOpen = false;
const sheet = $('sheet'), sheetBody = $('sheet-body');
function openSheet(kind: string) {
  const c = content;
  let html = '';
  if (kind === 'works') {
    html = `<h2 id="sheet-title">Selected Works</h2><ol class="s-works">${c.projects.map((p) => `
      <li><button data-work="${p.id}"><span class="w-n">${esc(p.name)}</span><span class="w-m">${esc(p.location)} · ${esc(p.type)}</span>
      <span class="w-r">${esc(p.role[0] ?? '')}</span></button></li>`).join('')}</ol>`;
  } else if (kind === 'about') {
    html = `<h2 id="sheet-title">${esc(c.about.title)}</h2>${c.about.body.map((b) => `<p>${esc(b)}</p>`).join('')}`;
  } else if (kind === 'services') {
    html = `<h2 id="sheet-title">${esc(c.services.title)}</h2>${c.services.groups.map(([g, items]) => `<h3>${esc(g)}</h3><ul>${items.map((i) => `<li>${esc(i)}</li>`).join('')}</ul>`).join('')}`;
  } else if (kind === 'contact') {
    html = `<h2 id="sheet-title">${esc(c.contact.title)}</h2><p>${esc(c.contact.body)}</p>`;
  }
  sheetBody.innerHTML = html;
  for (const b of sheetBody.querySelectorAll<HTMLButtonElement>('[data-work]')) b.onclick = () => {
    closeSheet();
    const p = c.projects.find((q) => q.id === b.dataset.work)!;
    (project ? closeProject() : Promise.resolve()).then(() => openProject(p.frame));
  };
  sheet.hidden = false;
  sheetOpen = true;
  requestAnimationFrame(() => sheet.classList.add('on'));
  history.replaceState(null, '', `#${kind}`);
  $('sheet-close').focus({ preventScroll: true });
}
function closeSheet() {
  sheet.classList.remove('on');
  sheetOpen = false;
  setTimeout(() => { if (!sheetOpen) sheet.hidden = true; }, 450);
  if (!project) setPlace(place, false);
}
$('sheet-close').onclick = closeSheet;
for (const b of document.querySelectorAll<HTMLButtonElement>('[data-sheet]')) b.onclick = () => openSheet(b.dataset.sheet!);

function renderText(reason?: string) {
  const c = content;
  const t = $('text');
  t.innerHTML = `${reason ? `<p class="x-note">${esc(reason)}</p>` : ''}
    ${reason ? '' : '<p><a href="#pavilion" id="x-back">Return to the museum</a></p>'}
    <h1>PARALLAX — ${esc(c.person)}</h1>
    <h2>Selected Works</h2>
    ${c.projects.map((p) => `<article><h3>${esc(p.name)}</h3><p>${esc(p.location)} · ${esc(p.type)}${p.status ? ' · ' + esc(p.status) : ''}</p>
      ${p.facts.length ? `<ul>${p.facts.map(([k, v]) => `<li>${esc(k)}: ${esc(v)}</li>`).join('')}</ul>` : ''}
      <p>${esc(p.concept)} ${esc(p.description)}</p><h4>Role</h4><ul>${p.role.map((r) => `<li>${esc(r)}</li>`).join('')}</ul>
      ${p.credits ? `<p>${esc(p.credits)}</p>` : ''}</article>`).join('')}
    <h2>${esc(c.about.title)}</h2>${c.about.body.map((b) => `<p>${esc(b)}</p>`).join('')}
    <h2>${esc(c.services.title)}</h2>${c.services.groups.map(([g, i]) => `<h3>${esc(g)}</h3><ul>${i.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>`).join('')}
    <h2>${esc(c.contact.title)}</h2><p>${esc(c.contact.body)}</p>`;
  t.hidden = false;
  document.body.classList.add('textmode');
}

// ------------------------------------------------------------------------------------------------ sound

class Audio {
  ctx?: AudioContext;
  on = false;
  private bufs = new Map<string, Promise<AudioBuffer | undefined>>();
  private loop?: { src: AudioBufferSourceNode; gain: GainNode };
  private master?: GainNode;
  init() {
    if (this.ctx) { this.ctx.resume(); return; }
    try { this.ctx = new AudioContext(); } catch { return; }
    this.master = this.ctx.createGain();
    this.master.connect(this.ctx.destination);
    for (const n of ['line', 'museum_loop', 'ui_open', 'ui_close']) this.buf(n);
  }
  private buf(n: string) {
    let b = this.bufs.get(n);
    if (!b) {
      const get = async (f: string) => this.ctx!.decodeAudioData(await (await fetch(BASE + 'sound/' + f)).arrayBuffer());
      b = get(n + '.ogg').catch(() => get(n + '.mp3')).catch(() => undefined);
      this.bufs.set(n, b);
    }
    return b;
  }
  set(on: boolean) {
    this.on = on;
    if (on) this.init();
    if (this.master && this.ctx) this.master.gain.setTargetAtTime(on ? 1 : 0, this.ctx.currentTime, 0.15);
    const b = $('sound');
    b.setAttribute('aria-pressed', String(on));
    b.textContent = on ? 'Sound on' : 'Sound off';
    if (on && phase === 'museum') this.startLoop(0);
  }
  /** the line, then the room: scheduled back to back, as the sound files were made to join */
  async line() {
    if (!this.ctx || !this.on) return;
    const [l, m] = await Promise.all([this.buf('line'), this.buf('museum_loop')]);
    if (!l) return;
    const t = this.ctx.currentTime + 0.02;
    const s = this.ctx.createBufferSource(); s.buffer = l; s.connect(this.master!); s.start(t);
    if (m) this.startLoop(t + l.duration, m);
  }
  async startLoop(at: number, b?: AudioBuffer) {
    if (!this.ctx || this.loop) return;
    b = b ?? (await this.buf('museum_loop'));
    if (!b || this.loop) return;
    const gain = this.ctx.createGain(); gain.gain.value = 1.6;
    const src = this.ctx.createBufferSource(); src.buffer = b; src.loop = true;
    src.connect(gain).connect(this.master!);
    src.start(at || this.ctx.currentTime + 0.05);
    this.loop = { src, gain };
  }
  async play(n: 'open' | 'close') {
    if (!this.ctx || !this.on) return;
    const b = await this.buf('ui_' + n);
    if (!b) return;
    const s = this.ctx.createBufferSource(); s.buffer = b; s.connect(this.master!); s.start();
  }
}
const audio = new Audio();
$('sound').onclick = () => audio.set(!audio.on);

// ------------------------------------------------------------------------------------------------ the opening and the line

type Phase = 'gate' | 'film' | 'line' | 'museum';
let phase: Phase = 'gate';
let lineT = -1;                  // seconds into the line sequence
const LINE_DUR = 9.2;
const frozenT = Q.has('t') ? Number(Q.get('t')) : undefined;

/** The opening film and where its last graphite line lies (film2/film.json, measured by tools/film/measure_line.py).
 *  The first line in space (the base of the pavilion's north wall, seen from just above it) starts exactly on it: the
 *  camera is rolled to the film line's tilt and the view shifted onto its height, both easing away as the camera leaves. */
let filmCfg = { sources: { webm_1080: 'opening_1080.webm', mp4_1080: 'opening_1080.mp4', mp4_720: 'opening_720.mp4' }, line: { left: 0.483, right: 0.543 } };
let C0 = P([0, 14.4, 0.62], [0, 17, 0.02], 52, 0);          // replaced from museum.json (line_cams)
let lineShift0 = 0;                 // px, at the start of the line sequence
function filmLine() {
  const v = $<HTMLVideoElement>('filmv');
  const vw = v.videoWidth || 1920, vh = v.videoHeight || 1080;
  const sc = Math.max(W / vw, H / vh), dw = vw * sc, dh = vh * sc, ox = (W - dw) / 2, oy = (H - dh) / 2;   // object-fit: cover
  const { left, right } = filmCfg.line;
  return { rollDeg: THREE.MathUtils.radToDeg(Math.atan((right - left) * dh / dw)), yMid: oy + dh * (left + (right - left) * ((W / 2 - ox) / dw)) };
}
function calibrateLine() {
  const fl = filmLine();
  C0.roll = fl.rollDeg;
  camera.clearViewOffset();
  const saved = phase; phase = 'line';
  applyCamera(C0);
  phase = saved;
  const first = def?.lines.find((l) => l[6] === 'first') as number[] | undefined;
  const fy = first ? first[1] : 17;                      // the base of the hall's north wall
  const a = b2t([-1, fy, 0]).project(camera), b = b2t([1, fy, 0]).project(camera);
  const yProj = (0.5 - ((a.y + b.y) / 2) * 0.5) * H;
  lineShift0 = yProj - fl.yMid;
}
let C1 = P([3.2, 1.0, 3.4], [0, 17, 5.0], 54, 0);

function lineSegments() {
  const segs: { a: THREE.Vector3; b: THREE.Vector3; t0: number; t1: number; w: number; i?: number }[] = [];
  const W8: Record<string, number> = { first: 2.2, floor: 1.35, corners: 1.25, ceiling: 1.1, beams: 0.95, lantern: 0.95, portals: 1.15, skylights: 0.95, bench: 1.0, vaults: 0.85, wing: 0.8, frames: 0.7 };
  // construction: the horizon at eye height, drawn first and faint
  segs.push({ a: b2t([-60, 40, 1.6]), b: b2t([60, 40, 1.6]), t0: 0.0, t1: 0.16, w: 0.55, i: 0.38 });
  const byOrder = new Map<number, number>();
  for (const l of def.lines) {
    const [x0, y0, z0, x1, y1, z1, g, o] = l as [number, number, number, number, number, number, string, number];
    const k = byOrder.get(o) ?? 0; byOrder.set(o, k + 1);
    const start = o === 0 ? -1 : 0.02 + (o - 1) * 0.12 + Math.min(0.1, k * 0.011);
    const dur = o === 0 ? 0.5 : 0.22 + (o === 2 ? 0.08 : 0);
    segs.push({ a: b2t([x0, y0, z0]), b: b2t([x1, y1, z1]), t0: start, t1: start + dur, w: W8[g] ?? 1 });
    // construction rays: room edges that run into the depth are carried on, faintly, toward the vanishing point
    if ((g === 'floor' || g === 'ceiling' || g === 'corners') && Math.abs(x1 - x0) < 1e-3 && Math.abs(z1 - z0) < 1e-3 && Math.abs(y1 - y0) > 1) {
      const far = Math.max(y0, y1);
      segs.push({ a: b2t([x0, far, z0]), b: b2t([x0, far + 30, z0]), t0: start + dur * 0.6, t1: start + dur + 0.25, w: 0.5, i: 0.34 });
    }
  }
  return segs;
}

function lineFrame(t: number) {
  // camera: from the film's line, back and up into the pavilion
  const u = smooth(1.0, 6.2, t);
  pose = along([C0, C1, plate('hero').pose], ease(u));
  viewShift = lineShift0 * (1 - smooth(0.9, 3.4, t));
  if (lines) {
    lines.mat.uniforms.uProg.value = smooth(1.3, 5.6, t);
    lines.mat.uniforms.uWidth.value = (2.2 - 1.15 * smooth(0.6, 2.6, t)) * PR;
    lines.mat.uniforms.uAlpha.value = 1 - smooth(7.0, 8.3, t);
  }
  // the paper of the film disappears; the room materialises out of graphite, then takes its colour
  const fv = $('film');
  fv.style.opacity = String(1 - smooth(0.15, 1.15, t));
  if (t > 1.3) fv.hidden = true;
  // graphite shading, then restrained watercolour washes, then the photograph
  comp.material.uniforms.uReveal.value = smooth(4.8, 6.3, t);
  comp.material.uniforms.uWash.value = smooth(5.8, 7.2, t);
  comp.material.uniforms.uColour.value = smooth(6.9, 8.4, t);
  weights.clear(); weights.set('hero', 1);
}

// ------------------------------------------------------------------------------------------------ frame loop

const clock = new THREE.Clock();
function applyCamera(p: Pose & { roll?: number }) {
  const aspect = W / H;
  let vfov = p.vfov;
  const plateAspect = 16 / 9;
  if (aspect > plateAspect) vfov = THREE.MathUtils.radToDeg(2 * Math.atan(Math.tan(THREE.MathUtils.degToRad(vfov) / 2) * plateAspect / aspect));
  camera.fov = vfov; camera.aspect = aspect; camera.updateProjectionMatrix();
  // a small parallax with the pointer: the room is in depth
  const f = p.target.clone().sub(p.pos).normalize();
  const r = f.clone().cross(new THREE.Vector3(0, 1, 0)).normalize();
  const k = reduced ? 0 : phase === 'museum' ? 1 : 0;
  if (phase === 'museum' && !project && !move) pointerEase.lerp(pointer, 0.04);     // frozen while a picture is open
  const off = r.multiplyScalar(pointerEase.x * 0.16 * k).add(new THREE.Vector3(0, -pointerEase.y * 0.07 * k, 0));
  camera.position.copy(p.pos).add(off);
  camera.up.set(0, 1, 0);
  camera.lookAt(p.target.clone().add(off.multiplyScalar(0.5)));
  if (p.roll) camera.rotateZ(THREE.MathUtils.degToRad(p.roll));
  camera.updateMatrixWorld();
  if (phase === 'line' && Math.abs(viewShift) > 0.05) camera.setViewOffset(W, H, 0, viewShift, W, H);
  else if (camera.view?.enabled) camera.clearViewOffset();
}
let viewShift = 0;

let last = 0, frames = 0;
let freezeP: number | undefined;          // tests: hold the sketch-to-photograph transformation at one moment
function frame() {
  requestAnimationFrame(frame);
  const dt = Math.min(0.05, clock.getDelta());
  frames++;
  if (phase === 'gate' || phase === 'film') { renderer.setRenderTarget(null); renderer.setClearColor(0, 0); renderer.clear(); return; }
  if (phase === 'line') {
    lineT = frozenT ?? lineT + dt;
    lineFrame(lineT);
    if (lineT >= LINE_DUR && frozenT === undefined) arrive();
  } else if (move) {
    move.t += dt;
    const u = Math.min(1, move.t / move.dur);
    pose = along(move.path, ease(u));
    const s = smooth(move.m0, move.m1, ease(u));
    weights.clear();
    weights.set(move.a, 1 - s); weights.set(move.b, (weights.get(move.b) ?? 0) + s);
    if (u >= 1) { const m = move; move = undefined; weights.clear(); weights.set(m.b, 1); m.resolve(); }
  }
  applyCamera(pose);
  pictures.tick(dt);

  // plates into their targets
  const active = [...weights.entries()].filter(([n, w]) => w > 0.001 && plates.get(n)?.mesh).slice(0, 3);
  const wv = new THREE.Vector3();
  renderer.autoClear = false;
  active.forEach(([n, w], i) => {
    const pl = plates.get(n)!;
    const sc = plateScenes[i];
    sc.clear(); sc.add(pl.mesh!);
    renderer.setRenderTarget(rts[i]);
    renderer.setClearColor(0x000000, 0);
    renderer.clear();
    renderer.render(sc, camera);
    if (phase === 'museum' || comp.material.uniforms.uReveal.value > 0) renderer.render(picScene, camera);
    comp.material.uniforms[`t${i}`].value = rts[i].texture;
    wv.setComponent(i, w);
  });
  for (let i = active.length; i < 3; i++) comp.material.uniforms[`t${i}`].value = rts[i].texture;
  comp.material.uniforms.w.value.copy(wv);
  renderer.setRenderTarget(compRT);
  renderer.setClearColor(0x000000, 0);
  renderer.clear();
  if (active.length) renderer.render(compScene, ortho);
  if (phase === 'line' && lines) {
    lines.mat.uniforms.uRes.value.set(W * PR, H * PR);
    renderer.render(lineScene, camera);
  }
  renderer.setRenderTarget(null);
  renderer.setClearColor(0x000000, 0);
  renderer.clear();
  blit.material.uniforms.t.value = compRT.texture;
  renderer.render(blitScene, ortho);
  if (viewer.on) {
    if (freezeP !== undefined) viewerMat.uniforms.uP.value = freezeP;
    const r = viewer.rect;
    const nd = new THREE.Vector4((r.x / W) * 2 - 1, 1 - ((r.y + r.h) / H) * 2, ((r.x + r.w) / W) * 2 - 1, 1 - (r.y / H) * 2);
    viewerMat.uniforms.uRect.value.copy(nd);
    viewerMat.uniforms.uA.value = viewerAlpha;
    if (viewerAlpha > 0.001 && viewer.flat < 0.999) renderer.render(viewerScene, ortho);
    if (viewer.flat > 0.001) { flatMat.uniforms.uRect.value.copy(nd); flatMat.uniforms.uA.value = viewer.flat; renderer.render(flatScene, ortho); }
  }
  placeOverlays();
  if (performance.now() - last > 1000) { last = performance.now(); (window.__museum as Record<string, unknown>).fps = frames; frames = 0; }
}

// ------------------------------------------------------------------------------------------------ boot

function arrive() {
  const asked = location.hash;          // read before setPlace rewrites the address
  phase = 'museum';
  lineT = -1;
  comp.material.uniforms.uReveal.value = 1;
  comp.material.uniforms.uWash.value = 1;
  comp.material.uniforms.uColour.value = 1;
  pose = plate('hero').pose;
  $('film').hidden = true;
  $('skip').hidden = true;
  document.body.classList.add('arrived');
  if (HUD) { $('top').hidden = false; compass.hidden = false; $('textlink').hidden = false; }
  setPlace('pavilion', false);
  prefetch();
  if (audio.on) audio.startLoop(0);
  window.__museum = { ...window.__museum, state: 'ready' };
  route0(asked);
}

/** follow the address: a shared link opens its place or project */
/** '#works-javits', '#architecture-javits', '#/works/javits' -> ['works', 'javits'] */
function parseHash(hash: string): [string, string | undefined] {
  const h = hash.replace(/^#\/?/, '');
  if (h.includes('/')) { const [a, b] = h.split('/'); return [a, b]; }
  const m = /^(works|architecture)-(.+)$/.exec(h);
  return m ? [m[1], m[2]] : [h, undefined];
}
const isWork = (hash: string) => parseHash(hash)[0] === 'works';
function route0(hash = location.hash) {
  const [a, b] = parseHash(hash);
  if (a === 'architecture' && b) travel(`close:${b}` as Place);
  else if (a === 'architecture' || a === 'art') travel(a);
  else if (a === 'concepts' || a === 'vision') travel('vision');      // the right wing: Concepts & Houses
  else if (a === 'works' && b) { const p = content.projects.find((q) => q.id === b); if (p) openProject(p.frame); }
  else if (a === 'about' || a === 'services' || a === 'contact') openSheet(a);
  else if (a === 'text') renderText();
}
addEventListener('hashchange', () => {
  if (phase !== 'museum') return;
  const h = location.hash;
  if (parseHash(h)[0] === 'text') { renderText(); return; }
  if (document.body.classList.contains('textmode')) { $('text').hidden = true; document.body.classList.remove('textmode'); }
  if (project && !isWork(h)) { closeProject(); return; }
  route0();
});
addEventListener('popstate', () => { if (project && !isWork(location.hash)) closeProject(); });

/** The title loses its definition grain by grain (an SVG erosion and drift on the letters), then the quote appears once,
 *  alone on black, and the film begins. */
const QUOTE = 'Architecture is not meant to grab our attention but to seduce our emotions.';
async function opening(sound: boolean) {
  const v = $<HTMLVideoElement>('filmv');
  // unlock playback inside the click (Safari): play, pause, rewind
  v.muted = !sound;
  v.play().then(() => { v.pause(); v.currentTime = 0; }).catch(() => undefined);
  for (const id of ['gate-sound', 'gate-quiet', 'gate-skip']) ($(id) as HTMLButtonElement).disabled = true;
  const gate = $('gate');
  gate.classList.add('leaving');
  const thr = document.getElementById('dz-thr')!, disp = document.getElementById('dz-disp')!, blur = document.getElementById('dz-blur')!;
  const mark = gate.querySelector('.g-mark') as HTMLElement;
  const D = reduced ? 0.6 : 3.2;
  await tw(D, (t) => {
    const e = t * t;
    const thresh = -0.05 + e * 1.15;                     // the erosion front passes through the grain
    thr.setAttribute('values', `0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  9 0 0 0 ${(-9 * thresh + 1).toFixed(3)}`);
    disp.setAttribute('scale', String(4 + 46 * e));
    blur.setAttribute('stdDeviation', (2.2 * e).toFixed(2));
    mark.style.letterSpacing = `${0.62 + 0.1 * t}em`;
    mark.style.opacity = String(1 - smooth(0.55, 1.0, t));
  });
  const q = $('quote');
  q.textContent = QUOTE;
  if (!reduced) {
    await new Promise((r) => setTimeout(r, 350));
    q.classList.add('on');
    await new Promise((r) => setTimeout(r, 4300));
    q.classList.remove('on');
    await new Promise((r) => setTimeout(r, 1200));
  }
  q.textContent = '';
  playFilm(sound);
}

function playFilm(sound: boolean) {
  const f = $('film'), v = $<HTMLVideoElement>('filmv');
  phase = 'film';
  $('gate').classList.add('gone');
  f.hidden = false; f.style.opacity = '1';
  v.muted = !sound;
  const skip = $('skip');
  skip.hidden = !HUD;
  let ended = false;
  const end = (skipped: boolean) => {
    if (ended) return; ended = true;
    skip.hidden = true;
    if (skipped) { v.pause(); f.hidden = true; arrive(); revealQuick(); return; }
    startLine();
  };
  skip.onclick = () => end(true);
  v.onended = () => end(false);
  v.play().catch(() => { v.muted = true; v.play().catch(() => end(true)); });
  setTimeout(() => { if (v.currentTime === 0) end(true); }, 8000);
}

function startLine() {
  calibrateLine();
  phase = 'line';
  lineT = 0;
  audio.line();
  $('skip').hidden = !HUD;
  $('skip').onclick = () => { arrive(); revealQuick(); };
}

function revealQuick() {
  comp.material.uniforms.uReveal.value = 0; comp.material.uniforms.uColour.value = 0;
  tw(1.4, (t) => { comp.material.uniforms.uReveal.value = Math.min(1, t * 1.6); comp.material.uniforms.uColour.value = t; });
}

async function boot() {
  if (!renderer || !renderer.getContext()) {
    content = await (await fetch(BASE + 'projects.json')).json();
    renderText('3D is not available in this browser, so the portfolio is shown as text.');
    window.__museum = { state: 'fallback' };
    return;
  }
  const opts = { type: THREE.UnsignedByteType, depthBuffer: true };
  for (let i = 0; i < 3; i++) rts.push(new THREE.WebGLRenderTarget(1, 1, opts));
  compRT = new THREE.WebGLRenderTarget(1, 1, { ...opts, depthBuffer: false });
  resize();
  addEventListener('resize', resize);

  [def, content] = await Promise.all([(await fetch(BASE + 'museum.json')).json(), (await fetch(BASE + 'projects.json')).json()]);
  const extra = def as MuseumDef & { signs?: Record<string, number[]>; line_cams?: Record<string, { loc: number[]; target: number[]; vfov: number }> };
  if (extra.signs) SIGN_AT = extra.signs;
  if (extra.line_cams) {
    const c0 = extra.line_cams.c0, c1 = extra.line_cams.c1;
    C0 = P(c0.loc, c0.target, c0.vfov, 0);
    C1 = P(c1.loc, c1.target, c1.vfov, 0);
  }
  ARCH_ORDER.push(...def.frames.filter((f) => !f.id.startsWith('art') && !f.id.startsWith('vision')).map((f) => f.id)
    .sort((a, b) => def.frames.find((f) => f.id === a)!.centre[0] - def.frames.find((f) => f.id === b)!.centre[0]));
  const viewerFor = (id: string) => def.cameras[id.startsWith('art') ? 'art' : id.startsWith('vision') ? 'vision' : 'arch'].loc;
  pictures = new Pictures(def.frames, viewerFor);
  picScene.add(pictures.group);
  for (const f of def.frames) {
    const el = document.createElement('p');
    el.className = 'label';
    const p = content.projects.find((q) => q.frame === f.id);
    const w = [...content.art, ...content.vision].find((q) => q.id === f.id);
    el.innerHTML = p ? `<b>${esc(p.short)}</b>${esc(p.location)}<br />${esc(p.type)}` : w ? `<b>${esc(w.title)}</b>${esc(w.note)}` : '';
    labelsEl.appendChild(el);
    labelEls.set(f.id, el);
  }
  // the drawings on the wall (each loads on its own)
  for (const p of content.projects) study(p).then((s) => { if (s) pictures.set(p.frame, s.sketch, s.paper); else labelEls.get(p.frame)?.classList.add('pending'); });
  for (const w of content.vision) if (w.image) loadTexture(BASE + w.image).then((t) => pictures.set(w.id, t, [1, 1, 1])).catch(() => undefined);

  window.__museumDebug = { renderer: () => renderer, compRT: () => compRT, lineScene: () => lineScene, lines: () => lines, camera: () => camera, freezeP: (v?: number) => { freezeP = v; }, rect: (id: string) => pictures.rect(id, camera, W, H), travel, openProject, closeProject, place: () => place };
  const hero = plate('hero');
  const bar = $('gate-bar');
  let loaded = 0;
  const tick = () => { loaded++; bar.style.width = `${Math.min(100, loaded * 34)}%`; };
  hero.ready.then(tick);
  const v = $<HTMLVideoElement>('filmv');
  const h264 = v.canPlayType('video/mp4; codecs="avc1.640028, mp4a.40.2"') !== '';
  const vp9 = v.canPlayType('video/webm; codecs="vp9, opus"') !== '';
  filmCfg = await fetch(FILM + 'film.json').then((r) => r.json()).then((c) => ({ ...filmCfg, ...c, line: { ...filmCfg.line, ...c.line } })).catch(() => filmCfg);
  const fs = filmCfg.sources;
  v.src = FILM + (small && h264 ? fs.mp4_720 : vp9 ? fs.webm_1080 : fs.mp4_1080);
  v.addEventListener('loadedmetadata', () => calibrateLine());
  addEventListener('resize', () => { if (phase === 'line' || phase === 'film') calibrateLine(); });
  v.load();
  v.addEventListener('canplaythrough', tick, { once: true });
  setTimeout(tick, 2500);
  await hero.ready;
  pose = hero.pose;
  weights.set('hero', 1);
  lines = new Lines(lineSegments());
  lineScene.add(lines.mesh);
  resize();
  requestAnimationFrame(frame);

  const deep = parseHash(location.hash)[0];
  const intro = Q.get('intro') !== '0' && !(deep && deep !== 'text' && deep !== 'pavilion');
  if (frozenT !== undefined) {               // a still of the line sequence
    calibrateLine();
    phase = 'line'; lineT = frozenT;
    $('gate').classList.add('gone');
    if (frozenT < 1.3) { $('film').hidden = false; v.addEventListener('loadeddata', () => { v.currentTime = 10.6; }, { once: true }); }
    window.__museum = { ...window.__museum, state: 'ready' };
    return;
  }
  if (!intro) { $('gate').classList.add('gone'); arrive(); if (!reduced) revealQuick(); return; }
  for (const id of ['gate-sound', 'gate-quiet', 'gate-skip']) ($(id) as HTMLButtonElement).disabled = false;
  window.__museum = { ...window.__museum, state: 'gate' };
  $('gate-sound').onclick = () => { audio.set(true); opening(true); };
  $('gate-quiet').onclick = () => { opening(false); };
  $('gate-skip').onclick = () => { $('gate').classList.add('gone'); arrive(); revealQuick(); };
  $('gate-sound').focus({ preventScroll: true });
}

boot().catch((e) => {
  console.error(e);
  fetch(BASE + 'projects.json').then((r) => r.json()).then((c) => { content = c; renderText('The museum could not be loaded, so the portfolio is shown as text.'); });
  window.__museum = { state: 'fallback', error: String(e) };
});
