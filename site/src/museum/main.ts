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
import { b2t, loadTexture, Lines, PAPER, Pictures, quad, SHADERS, Station, stationPose, type MuseumDef, type Pose } from './engine';
import { Dust } from './dust';

declare global { interface Window { __museum?: Record<string, unknown>; __museumDebug?: Record<string, unknown> } }
const Q = new URLSearchParams(location.search);
const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const BASE = new URL('./museum/', location.href).href;
const FILM = new URL('./film3/', location.href).href;
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
// the half-size renders only where the screen itself is small in device pixels (phones), or on request
const small = Q.get('tier') === 'low' || (Q.get('tier') !== 'high' && Math.max(screen.width, screen.height) * (devicePixelRatio || 1) < 1400);
/** a phone or small tablet: full-resolution rooms, but fewer held at once (mobile browsers end tabs at far lower memory) */
const phone = small || (Q.get('tier') !== 'high' && matchMedia('(pointer: coarse)').matches && Math.min(screen.width, screen.height) < 900);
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

interface Reserved { name: string; location: string; type?: string }
interface ArtItem { id: string; src: string; thumb: string; aspect: number; title: string; artist: string; date: string; medium: string; credit: string; url?: string; placeholder?: boolean }
interface HouseItem { id: string; src: string; aspect: number; title: string; type: string; note: string; placeholder?: boolean }
/** exhibits.json: what hangs where. Slots are the frames rendered into the museum; any of them can take another work. */
interface Exhibits {
  architecture: { slot: string; project?: string; reserved?: Reserved }[];
  art: { source: string; slots: { slot: string; item: string }[] };
  concepts: { source: string; slots: { slot: string; item: string }[] };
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
const PR = Math.min(Number(Q.get('pr')) || devicePixelRatio || 1, phone ? 1.5 : 2);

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
  uniforms: { uRect: { value: new THREE.Vector4() }, t: { value: null }, uA: { value: 0 }, uPaperBg: { value: 0 }, uFlipY: { value: 0 } },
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
let exhibits: Exhibits;
const stations = new Map<string, Station>();
let pictures: Pictures;
let lines: Lines | undefined;
const LRU = phone ? 3 : 5;                 // stations kept in memory (textures and meshes): about 62 MB of GPU memory each
const pinned = new Set<string>();           // the stations of the walk under way: never released

/** a station, loaded on first use; the least recently used ones beyond LRU are released (never one in view) */
function station(name: string) {
  let s = stations.get(name);
  if (!s) {
    s = new Station(name, def, BASE, small);
    stations.set(name, s);
    loadWalls(def.stations[name].room);
    s.ready.catch((e) => console.warn('station', name, e));
  }
  s.used = performance.now();
  if (stations.size > LRU) {
    // desktops keep every neighbour ready; phones keep only where the visitor is, the walk under way and the most recent
    const keep = new Set([at, ...pinned, ...(move ? [move.a, move.b] : []), ...(phone ? [] : neighbours(at))]);
    const old = [...stations.values()].filter((x) => !keep.has(x.name)).sort((a, b) => a.used - b.used);
    while (stations.size > LRU && old.length) { const o = old.shift()!; o.dispose(); stations.delete(o.name); }
  }
  return s;
}
/** the works on a room's walls: loaded once, when the visitor first heads for the room; on the GPU only */
const wallsLoaded = new Map<string, Promise<void>>();
function loadWalls(room: string): Promise<void> {
  if (!def) return Promise.resolve();
  let p = wallsLoaded.get(room);
  if (p) return p;
  const jobs: Promise<unknown>[] = [];
  const token = {};
  wallTokens.set(room, token);
  const hang = (slot: string, t: THREE.Texture | undefined, paper: [number, number, number]) => {
    if (!t) return;
    if (wallTokens.get(room) !== token) { t.dispose(); return; }    // released while it loaded
    pictures.set(slot, t, paper);
    try { renderer.initTexture(t); } catch { /* uploaded at first sight instead */ }
  };
  for (const [slot, it] of itemAt) {
    const fd = def.frames.find((f) => f.id === slot);
    if (!fd || fd.room !== room) continue;
    // each work loads on its own: one that fails leaves its frame empty and nothing else
    if (it.kind === 'project') jobs.push(wallStudy(it.p).then((s) => { if (s) hang(slot, s.sketch, s.paper); else labelEls.get(slot)?.classList.add('pending'); }));
    else if (it.kind === 'reserved') hang(slot, titleCard(it.r.name, it.r.location, fd.w / fd.h), [0.949, 0.941, 0.925]);
    else if (it.kind === 'art') jobs.push(loadTexture(BASE + it.a.thumb, true, true).then((t) => hang(slot, t, [1, 1, 1])).catch(() => undefined));
    else jobs.push(loadTexture(BASE + it.h.src.replace(/\.jpg$/, '_s.jpg'), true, true).catch(() => loadTexture(BASE + it.h.src, true, true)).then((t) => hang(slot, t, [1, 1, 1])).catch(() => undefined));
  }
  p = Promise.all(jobs).then(() => undefined);
  wallsLoaded.set(room, p);
  return p;
}
const wallTokens = new Map<string, object>();
/** the pictures of a gallery the visitor has left for another are freed from the GPU. They load again, and are
 *  uploaded before the camera arrives, if the visitor returns. */
function releaseWalls(room: string) {
  if (!wallsLoaded.has(room)) return;
  wallsLoaded.delete(room); wallTokens.delete(room);
  for (const [slot, it] of itemAt) {
    const fd = def.frames.find((f) => f.id === slot);
    if (!fd || fd.room !== room || project?.id === slot) continue;
    const tex = pictures.items.get(slot)?.mat.uniforms.map.value as THREE.Texture | null;
    pictures.clear(slot);
    tex?.dispose();
    if (it.kind === 'project') wallStudies.delete(it.p.id);
  }
}
/** ready to be seen: loaded, built and uploaded to the GPU. No move starts before its destination is ready. */
async function ensure(name: string) {
  const s = station(name);
  await Promise.all([s.ready, loadWalls(def.stations[name].room)]);
  await s.upload(renderer);
  return s;
}

type Room = 'pavilion' | 'architecture' | 'art' | 'vision';
const roomOf = (st: string) => def.stations[st].room as Room;
let at = 'hero';                            // the station the visitor stands at
const GRAPH = new Map<string, string[]>();
function buildGraph() {
  const link = (a: string, b: string) => { GRAPH.set(a, [...(GRAPH.get(a) ?? []), b]); GRAPH.set(b, [...(GRAPH.get(b) ?? []), a]); };
  // every crossing passes through the atrium's centre (hc); the arrival point (hero) is a place to return to, not a hub
  const hub = def.stations.hc ? 'hc' : 'hero';
  if (hub !== 'hero') link('hero', hub);
  for (const [room, seq] of Object.entries(def.rooms)) {
    if (room === 'pavilion') continue;
    link(hub, seq[0]);
    for (let i = 0; i < seq.length - 1; i++) link(seq[i], seq[i + 1]);
  }
  if (def.stations.c0 && def.stations.c2) link('c0', 'c2');
}
const neighbours = (st: string) => GRAPH.get(st) ?? [];
function pathTo(from: string, to: string) {
  const prev = new Map<string, string>([[from, '']]);
  const q = [from];
  while (q.length) {
    const s = q.shift()!;
    if (s === to) break;
    for (const n of neighbours(s)) if (!prev.has(n)) { prev.set(n, s); q.push(n); }
  }
  const out: string[] = [];
  for (let s = to; s && s !== from; s = prev.get(s)!) out.unshift(s);
  return out;
}

/** a pose from Blender coordinates */
const P = (loc: number[], target: number[], vfov: number, roll = 0): Pose & { roll?: number } => ({ pos: b2t(loc), target: b2t(target), vfov, roll });

// the view: where the visitor looks from the station (yaw about the vertical, pitch), eased toward its target
const view = { yaw: 0, pitch: 0, vfov: 56 }, viewT = { ...view };
const dirOf = (yaw: number, pitch: number) => new THREE.Vector3(Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), -Math.cos(yaw) * Math.cos(pitch));
const anglesOf = (d: THREE.Vector3) => { const n = d.clone().normalize(); return { yaw: Math.atan2(n.x, -n.z), pitch: Math.asin(THREE.MathUtils.clamp(n.y, -1, 1)) }; };
const wrap = (a: number) => Math.atan2(Math.sin(a), Math.cos(a));
const PITCH = THREE.MathUtils.degToRad(38);
function lookAtStation(st: string, target?: THREE.Vector3, vfov?: number) {
  const s = def.stations[st];
  const a = anglesOf((target ?? b2t(s.look)).clone().sub(b2t(s.loc)));
  viewT.yaw = view.yaw + wrap(a.yaw - view.yaw); viewT.pitch = a.pitch; viewT.vfov = vfov ?? s.vfov;
}

// camera state
let pose: Pose & { roll?: number };
const weights = new Map<string, number>();       // station name -> weight
/** A walk is one continuous path through the stations on the way (no stop at any of them): position by arc length,
 *  advanced with a real velocity that accelerates, cruises and brakes; the two stations either side of the camera
 *  are blended by where it is between them. A new destination given during a walk re-plans it from where the camera is. */
interface Move {
  curve: THREE.CatmullRomCurve3; L: number; marks: { s: number; st: string }[]; s: number; v: number; vmax: number; acc: number;
  heading: 'travel' | 'keep'; final?: { yaw: number; pitch: number; vfov: number }; aim: THREE.Vector3; to: string; a: string; b: string; resolve: () => void;
  asked: Set<string>;
}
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

let busy = false;
type WalkOpts = { heading?: 'travel' | 'keep'; final?: { target: THREE.Vector3; vfov?: number } };
let replanning = false;
/** the station route as control points (station positions and the route waypoints between them) with the arc-length
 *  position of each station on it */
function routeCurve(start: THREE.Vector3, route: string[], startStation?: string) {
  const pts: THREE.Vector3[] = [start.clone()];
  const st: { i: number; name: string }[] = [];
  if (startStation) st.push({ i: 0, name: startStation });
  for (let k = 0; k < route.length; k++) {
    const prev = k === 0 ? startStation : route[k - 1];
    const wps = prev ? def.routes[`${prev}>${route[k]}`] ?? [] : [];
    for (const w of wps) pts.push(b2t(w.loc));
    pts.push(b2t(def.stations[route[k]].loc));
    st.push({ i: pts.length - 1, name: route[k] });
  }
  for (let i = pts.length - 1; i > 0; i--) if (pts[i].distanceTo(pts[i - 1]) < 0.05) { pts.splice(i, 1); for (const m of st) if (m.i >= i) m.i--; }
  if (pts.length < 2) pts.push(pts[0].clone().add(new THREE.Vector3(0, 0, -0.01)));
  const curve = new THREE.CatmullRomCurve3(pts, false, 'centripetal', 0.5);
  // the arc length at each control point, from the curve's own length table
  const L = curve.getLength(), n = pts.length - 1;
  const lengths = curve.getLengths(n * 40);
  const marks = st.map((m) => ({ s: Math.min(L, lengths[Math.min(lengths.length - 1, m.i * 40)]), st: m.name }));
  return { curve, L, marks };
}
function finalOf(to: string, opts: WalkOpts, heading: 'travel' | 'keep') {
  const s = def.stations[to];
  if (opts.final) return { ...anglesOf(opts.final.target.clone().sub(b2t(s.loc))), vfov: opts.final.vfov ?? s.vfov };
  if (heading === 'travel') return { ...anglesOf(b2t(s.look).sub(b2t(s.loc))), vfov: s.vfov };
  return undefined;
}
/** the point a walk keeps its gaze on while it lies ahead: the frame asked for, or the destination's own view */
const aimOf = (to: string, opts: WalkOpts) => opts.final?.target.clone() ?? b2t(def.stations[to].look);
const speedFor = (L: number, many: boolean) => reduced ? 30 : many ? THREE.MathUtils.clamp(L / 6, 3.5, 10) : THREE.MathUtils.clamp(L / 3.2, 2.5, 4.2);
/** Walk to a station, through the stations between, without stopping. Every station on the way is loaded, uploaded
 *  and its walls hung before the camera sets off. During a walk, a new destination re-plans the rest of it. */
async function walk(to: string, opts: WalkOpts = {}) {
  if (!def.stations[to]) return;
  if (move) { replan(to, opts); return; }
  if (busy) { pendingWalk = { to, opts }; return; }          // still preparing a walk: the newest request follows it
  if (to === at) return;
  busy = true;
  const stops = pathTo(at, to);
  const route = [at, ...stops];
  // the first stretch is made ready before setting off; the stations beyond load as the walk goes (a window of three),
  // so a long walk never holds the whole route in memory at once
  const first = route.slice(0, 3);
  first.forEach((r) => pinned.add(r));
  const ok = await Promise.all(first.map((s) => ensure(s).then(() => true, () => false)));
  if (ok.includes(false)) { first.forEach((r) => pinned.delete(r)); busy = false; pendingWalk = undefined; return; }
  const { curve, L, marks } = routeCurve(b2t(def.stations[at].loc), stops, at);
  const many = stops.length > 1;
  const heading = opts.heading ?? (many || roomOf(to) !== roomOf(at) ? 'travel' : 'keep');
  const vmax = speedFor(L, many);
  setPlace(to, true);
  await new Promise<void>((resolve) => {
    move = { curve, L, marks, s: 0, v: 0, vmax, acc: reduced ? 60 : Math.max(2.2, vmax * 0.42), heading, final: finalOf(to, opts, heading), aim: aimOf(to, opts), to, a: at, b: marks[1]?.st ?? to, resolve, asked: new Set(first) };
  });
  at = lastArrived ?? to;
  pinned.clear();
  busy = false;
  // the pictures of the gallery the visitor stands in are kept (and all of them in the atrium, which sees into each)
  if (roomOf(at) !== 'pavilion') for (const r of [...wallsLoaded.keys()]) if (r !== roomOf(at) && r !== 'pavilion') releaseWalls(r);
  setPlace(at, false);
  prefetch();
  if (pendingWalk) { const p = pendingWalk; pendingWalk = undefined; walk(p.to, p.opts); return; }
  if (queuedAct) { const q = queuedAct; queuedAct = undefined; act(q); }
}
let pendingWalk: { to: string; opts: WalkOpts } | undefined;
let lastArrived: string | undefined;
/** a new destination during a walk: from the next station ahead (the camera keeps its speed and never turns back
 *  mid-segment), along the shortest route to the new destination; its stations are made ready first */
async function replan(to: string, opts: WalkOpts) {
  const m = move;
  if (!m || replanning || m.to === to) return;
  replanning = true;
  const next = m.marks.find((k) => k.s > m.s + 0.5) ?? m.marks[m.marks.length - 1];
  const stops = next.st === to ? [] : pathTo(next.st, to);
  stops.slice(0, 1).forEach((r) => pinned.add(r));
  await Promise.all(stops.slice(0, 1).map((s) => ensure(s).catch(() => undefined)));
  replanning = false;
  if (move !== m) { walk(to, opts); return; }               // the walk ended meanwhile: start afresh
  const idx = m.marks.indexOf(next);
  const kept = m.marks.slice(0, idx + 1).map((k) => k.st);    // the stations already on the path, up to the next one
  const { curve, L, marks } = routeCurve(b2t(def.stations[kept[0]].loc), [...kept.slice(1), ...stops], kept[0]);
  m.curve = curve; m.L = L; m.marks = marks; m.to = to;
  const heading = opts.heading ?? 'travel';
  m.heading = heading; m.final = finalOf(to, opts, heading); m.aim = aimOf(to, opts);
  m.vmax = Math.max(m.vmax, speedFor(L, true));
  setPlace(to, true);
}

/** the next stations the visitor can reach, loaded in the background (one at a time, after a pause) */
let prefetchT = 0;
function prefetch() {
  clearTimeout(prefetchT);
  // on a phone, only the next station along the room (or the Architecture hall from the atrium) is fetched ahead
  const seq = def.rooms[roomOf(at)] ?? [];
  const ahead = at === 'hero' ? 'a0' : seq[seq.indexOf(at) + 1];
  const next = (phone ? [ahead].filter(Boolean) : neighbours(at)).filter((n) => !stations.has(n));
  const step = () => { const n = next.shift(); if (!n) return; ensure(n).catch(() => undefined).then(() => { prefetchT = window.setTimeout(step, 250); }); };
  prefetchT = window.setTimeout(step, 400);
}

function stepMove(dt: number) {
  if (!move) return;
  const m = move;
  // velocity: accelerate toward cruising speed, brake so as to stop exactly at the end
  // the window of stations: the two either side and the next one; those behind may be released
  let k0 = 0;
  while (k0 < m.marks.length - 2 && m.s > m.marks[k0 + 1].s) k0++;
  const want = m.marks.slice(k0, k0 + 3).map((x) => x.st);
  pinned.clear(); want.forEach((w) => pinned.add(w));
  for (const w of want) if (!m.asked.has(w)) { m.asked.add(w); ensure(w).catch(() => undefined); }
  // a stretch is entered only once the station at its far end is on the GPU: otherwise brake before it
  let end = m.L;
  for (let j = k0 + 1; j < m.marks.length; j++) if (!stations.get(m.marks[j].st)?.uploaded) { end = Math.max(m.s, m.marks[j - 1].s); break; }
  const remaining = Math.max(0, end - m.s);
  // setting off facing away, the camera turns toward the way it goes before it gathers speed
  const facing = m.heading === 'travel' && m.s < 3 ? smooth(-0.3, 0.8, Math.cos(wrap(viewT.yaw - view.yaw))) : 1;
  const vTarget = Math.min(m.vmax * Math.max(0.12, facing), Math.sqrt(2 * m.acc * remaining));
  m.v += THREE.MathUtils.clamp(vTarget - m.v, -m.acc * 1.6 * dt, m.acc * dt);
  m.s = Math.min(end, m.s + Math.max(m.v, remaining > 0.002 ? 0.05 : 0) * dt);
  const u = m.L > 0 ? m.s / m.L : 1;
  const pos = m.curve.getPointAt(Math.min(1, u));
  // the two stations either side of the camera, blended over the middle of the stretch between them
  let k = 0;
  while (k < m.marks.length - 2 && m.s > m.marks[k + 1].s) k++;
  const A = m.marks[k], B = m.marks[Math.min(k + 1, m.marks.length - 1)];
  const f = B.s > A.s ? (m.s - A.s) / (B.s - A.s) : 1;
  const w = smooth(0.25, 0.85, f);
  m.a = A.st; m.b = B.st;
  weights.clear(); weights.set(A.st, 1 - w); weights.set(B.st, (weights.get(B.st) ?? 0) + w);
  if (m.heading === 'travel') {
    // the way ahead, 6 m along the path (so the weave around a model table does not sway the gaze)...
    const tan = m.curve.getPointAt(Math.min(1, (m.s + 6) / m.L)).sub(pos).setY(0);
    if (tan.lengthSq() < 0.04) tan.copy(m.curve.getTangentAt(Math.min(0.999, u))).setY(0);
    // ...or, while it lies roughly ahead, the destination's view itself: a steady gaze down a gallery
    const toAim = m.aim.clone().sub(pos).setY(0);
    if (tan.lengthSq() > 1e-6 && toAim.lengthSq() > 1e-6) {
      const c = tan.clone().normalize().dot(toAim.clone().normalize());
      tan.normalize().lerp(toAim.normalize(), smooth(0.82, 0.97, c));
    }
    const toEnd = m.L - m.s;
    if (tan.lengthSq() > 1e-6 && toEnd > 0.5) { const a = anglesOf(tan); viewT.yaw = view.yaw + wrap(a.yaw - view.yaw); viewT.pitch = 0; }
    if (m.final) {
      const kf = 1 - smooth(0, 7, toEnd);                          // over the last 7 m, turn to the destination's view
      const a = tan.lengthSq() > 1e-6 ? anglesOf(tan) : { yaw: view.yaw, pitch: 0 };
      const y0 = view.yaw + wrap(a.yaw - view.yaw);
      viewT.yaw = y0 + wrap(m.final.yaw - y0) * kf; viewT.pitch = m.final.pitch * kf; viewT.vfov = view.vfov + (m.final.vfov - view.vfov) * kf;
    }
  } else if (m.final) {
    const kf = smooth(0.2, 1.0, u);
    viewT.yaw = view.yaw + wrap(m.final.yaw - view.yaw) * kf; viewT.pitch = view.pitch + (m.final.pitch - view.pitch) * kf; viewT.vfov = view.vfov + (m.final.vfov - view.vfov) * kf;
  }
  pose = { pos, target: pos.clone().add(dirOf(view.yaw, view.pitch)), vfov: view.vfov };
  if (m.s >= m.L - 1e-4 && m.v < 0.4 && !replanning) {
    move = undefined; lastArrived = m.to; at = m.to;
    weights.clear(); weights.set(m.to, 1);
    m.resolve();
  }
}

/** go to a room: its first station (or the given one) */
function travel(room: Room | string) {
  const st = room === 'pavilion' ? 'hero' : def.rooms[room]?.[0] ?? room;
  if (project) return closeProject().then(() => walk(st));
  return walk(st);
}

// ------------------------------------------------------------------------------------------------ interface

const compass = $('compass'), here = compass.querySelector('.c-here') as HTMLElement;
const NAMES: Record<string, string> = { pavilion: 'Atrium', architecture: 'Architecture', art: 'Art · the garden', vision: 'Concepts' };
function setPlace(st: string, moving: boolean) {
  const room = roomOf(st);
  compass.dataset.at = room;
  compass.classList.toggle('moving', moving);
  const seq = def.rooms[room] ?? [];
  here.textContent = room === 'pavilion' ? NAMES.pavilion : `${NAMES[room]}${seq.length > 1 ? ` · ${seq.indexOf(st) + 1} / ${seq.length}` : ''}`;
  for (const b of compass.querySelectorAll<HTMLButtonElement>('button')) b.setAttribute('aria-current', String(b.dataset.go === room));
  if (!moving) {
    const h = room === 'pavilion' ? '#pavilion' : room === 'vision' ? '#concepts' : `#${room}`;
    if (location.hash !== h && !project && !sheetOpen) history.replaceState(null, '', h);
    hint();
  }
  document.body.dataset.place = room;
}

function hint() {
  const el = $('hint');
  if (!HUD) return;
  const touch = matchMedia('(pointer: coarse)').matches;
  const room = roomOf(at);
  const msg: Record<string, string> = {
    pavilion: touch ? 'Swipe up to walk forward · drag to look around' : 'Scroll to walk forward · drag to look around · ← → for Art or Concepts',
    architecture: touch ? 'Drag to look along the walls · tap a drawing · swipe up to walk on' : 'Drag or ← → to look along the walls · select a drawing · scroll to walk on',
    art: touch ? 'Drag to look around · tap a work' : 'Drag or ← → to look around · select a work · scroll to walk on',
    vision: touch ? 'Drag to look around · tap a house' : 'Drag or ← → to look around · select a house · scroll to walk on',
  };
  el.textContent = msg[room] ?? '';
  el.hidden = !el.textContent;
}

// signage and wall labels follow the camera
const signEls = [...document.querySelectorAll<HTMLElement>('[data-sign]')];
let SIGN_AT: Record<string, number[]> = {};
const labelsEl = $('labels');
const labelEls = new Map<string, HTMLElement>();
const v3 = new THREE.Vector3();
function placeOverlays() {
  const show = HUD && at === 'hero' && !move && !project && phase === 'museum';
  for (const el of signEls) {
    const p = SIGN_AT[el.dataset.sign!];
    if (!p) continue;
    const v = v3.copy(b2t(p)).project(camera);
    el.style.transform = `translate(${(v.x * 0.5 + 0.5) * W}px, ${(0.5 - v.y * 0.5) * H}px) translate(-50%, -100%)`;
    el.classList.toggle('on', show && v.z < 1 && Math.abs(v.x) < 1.05);
  }
  const room = roomOf(at);
  for (const [id, el] of labelEls) {
    const it = pictures.items.get(id)!;
    const c = it.def.outer;
    const v = v3.copy(b2t(c[1])).project(camera);
    const near = (hoverId === id || focusId === id) && !move;
    el.style.transform = `translate(${(v.x * 0.5 + 0.5) * W + 14}px, ${(0.5 - v.y * 0.5) * H}px) translate(0, -100%)`;
    el.classList.toggle('on', HUD && !project && it.def.room === room && near && phase === 'museum' && v.z < 1);
  }
}

// ------------------------------------------------------------------------------------------------ input

let hoverId: string | undefined, focusId: string | undefined;
const ray = new THREE.Raycaster();
function frameAt(x: number, y: number) {
  const room = roomOf(at);
  if (room === 'pavilion') return undefined;
  ray.setFromCamera(new THREE.Vector2((x / W) * 2 - 1, 1 - (y / H) * 2), camera);
  const meshes = [...pictures.items.values()].filter((it) => it.def.room === room).map((it) => it.mesh);
  const hit = ray.intersectObjects(meshes)[0];
  if (!hit || hit.distance > 40) return undefined;
  return [...pictures.items.entries()].find(([, it]) => it.mesh === hit.object)?.[0];
}

/** turn to face a wall: left, right, or back to the station's own view */
function turn(dir: -1 | 1) {
  viewT.yaw = Math.round((viewT.yaw + dir * Math.PI / 2) / (Math.PI / 4)) * (Math.PI / 4);
  viewT.pitch = 0;
  viewT.vfov = def.stations[at].vfov;
}

let queuedAct: 'forward' | 'back' | 'left' | 'right' | undefined;
function act(d: 'forward' | 'back' | 'left' | 'right') {
  if (phase !== 'museum' || sheetOpen) return;
  if (busy) {
    if (project) return;
    // during a walk along a room, each further step extends the walk from where it is going, without stopping
    if (move && !replanning && (d === 'forward' || d === 'back')) {
      const room = roomOf(move.to), seq = def.rooms[room] ?? [], i = seq.indexOf(move.to);
      const nx = room !== 'pavilion' && i >= 0 ? seq[d === 'forward' ? i + 1 : i - 1] : undefined;
      if (nx) { walk(nx, d === 'back' ? { heading: 'keep' } : {}); return; }
    }
    queuedAct = d; return;                                  // otherwise the latest input waits for the walk under way
  }
  queuedAct = undefined;
  if (project) { if (d === 'back') closeProject(); else if (d === 'left' || d === 'right') stepImage(d === 'left' ? -1 : 1); return; }
  focusId = undefined;
  const room = roomOf(at);
  if (room === 'pavilion') {
    if (d === 'back' && at !== 'hero') { walk('hero'); return; }
    if (d === 'forward') travel('architecture');
    else if (d === 'left') travel('art');
    else if (d === 'right') travel('vision');
    return;
  }
  const seq = def.rooms[room];
  const i = seq.indexOf(at);
  if (d === 'left' || d === 'right') { turn(d === 'left' ? -1 : 1); return; }
  // forward and back: along the room's stations; back from the first returns to the atrium
  if (d === 'forward' && i < seq.length - 1) walk(seq[i + 1]);
  else if (d === 'back') walk(i > 0 ? seq[i - 1] : (def.stations.hc ? 'hc' : 'hero'), { heading: i > 0 ? 'keep' : 'travel' });
}

let wheelAcc = 0, wheelT = 0;
addEventListener('wheel', (e) => {
  if (sheetOpen || phase !== 'museum') return;
  if (project && (e.target as Element | null)?.closest?.('#info')) return;      // let the text scroll
  e.preventDefault();
  if (project) return;
  // sideways (a trackpad's two-finger swipe): look around, continuously
  if (Math.abs(e.deltaX) > Math.abs(e.deltaY)) { viewT.yaw += e.deltaX * 0.0022; return; }
  const now = performance.now();
  if (now - wheelT > 400) wheelAcc = 0;
  wheelT = now;
  wheelAcc += e.deltaY;
  if (busy) return;
  if (Math.abs(wheelAcc) > 70) { act(wheelAcc > 0 ? 'forward' : 'back'); wheelAcc = 0; }
}, { passive: false });

// drag to look around (mouse, pen, touch); a quick vertical swipe walks; a tap selects
let drag: { x: number; y: number; t: number; x0: number; y0: number; id: number; moved: boolean } | undefined;
canvas.addEventListener('pointerdown', (e) => {
  if (phase !== 'museum' || project || sheetOpen) return;
  drag = { x: e.clientX, y: e.clientY, x0: e.clientX, y0: e.clientY, t: performance.now(), id: e.pointerId, moved: false };
  canvas.setPointerCapture(e.pointerId);
});
canvas.addEventListener('pointermove', (e) => {
  if (!drag || e.pointerId !== drag.id) return;
  const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
  if (!drag.moved && Math.hypot(e.clientX - drag.x0, e.clientY - drag.y0) > 6) { drag.moved = true; canvas.classList.add('looking'); }
  if (drag.moved) {
    const k = THREE.MathUtils.degToRad(view.vfov) / H;          // the room follows the hand, one to one
    const touchVertical = e.pointerType === 'touch' && Math.abs(e.clientY - drag.y0) > Math.abs(e.clientX - drag.x0) * 1.4;
    if (!touchVertical) { viewT.yaw -= dx * k * 1.05; viewT.pitch = THREE.MathUtils.clamp(viewT.pitch + dy * k * 0.9, -PITCH, PITCH); }
    focusId = undefined;
  }
  drag.x = e.clientX; drag.y = e.clientY;
});
const endDrag = (e: PointerEvent) => {
  if (!drag || e.pointerId !== drag.id) return;
  const d = drag;
  drag = undefined;
  canvas.classList.remove('looking');
  const dt = performance.now() - d.t, dx = e.clientX - d.x0, dy = e.clientY - d.y0;
  if (e.pointerType === 'touch' && dt < 450 && Math.abs(dy) > 60 && Math.abs(dy) > Math.abs(dx) * 1.4) { act(dy < 0 ? 'forward' : 'back'); return; }
  if (!d.moved) select(e.clientX, e.clientY);
};
canvas.addEventListener('pointerup', endDrag);
canvas.addEventListener('pointercancel', (e) => { if (drag?.id === e.pointerId) { drag = undefined; canvas.classList.remove('looking'); } });

addEventListener('keydown', (e) => {
  if ((e.target as Element | null)?.closest?.('input,textarea')) return;
  if (e.key === 'Escape') { if (sheetOpen) closeSheet(); else act('back'); return; }
  if (sheetOpen) return;
  const k: Record<string, 'forward' | 'back' | 'left' | 'right'> = { ArrowUp: 'forward', w: 'forward', ArrowDown: 'back', s: 'back', ArrowLeft: 'left', a: 'left', ArrowRight: 'right', d: 'right' };
  if (k[e.key] && !(e.target as Element | null)?.closest?.('#info')) { e.preventDefault(); act(k[e.key]); }
  if (e.key === 'Enter' && focusId && !project && document.activeElement === document.body) openItem(focusId);
});

addEventListener('pointermove', (e) => {
  if (phase !== 'museum' || project || move || drag || e.pointerType === 'touch') return;
  const id = frameAt(e.clientX, e.clientY);
  if (id !== hoverId) {
    if (hoverId) pictures.items.get(hoverId)!.target = 0;
    hoverId = id;
    if (id) pictures.items.get(id)!.target = 1;              // stage A: the drawing lifts in the light
    canvas.style.cursor = id ? 'pointer' : '';
  }
});
function select(x: number, y: number) {
  if (phase !== 'museum' || project || busy) return;
  const id = frameAt(x, y);
  if (id) openItem(id);
}

for (const b of compass.querySelectorAll<HTMLButtonElement>('button')) b.onclick = () => travel(b.dataset.go as Room);
for (const s of signEls) { s.onclick = () => travel(s.dataset.sign as Room); }

/** bring a frame into focus: walk to the station it is seen from, turn to it, and come close enough that it fills
 *  most of the view (stage A of opening it) */
async function focusFrame(id: string) {
  const it = pictures.items.get(id);
  if (!it) return;
  const st = it.def.station;
  const c = b2t(it.def.centre);
  if (st !== at) await walk(st, { heading: 'travel', final: { target: c } });
  if (busy) return;
  const s = def.stations[st];
  const dist = c.distanceTo(b2t(s.loc));
  const o = it.def.outer;
  const fh = Math.abs(o[2][2] - o[1][2]), fw = b2t(o[0]).distanceTo(b2t(o[1]));
  const aspect = W / H;
  const vf = THREE.MathUtils.radToDeg(2 * Math.atan(Math.max(fh / 0.74, fw / (0.74 * aspect)) / 2 / dist));
  lookAtStation(st, c, THREE.MathUtils.clamp(vf, 14, Math.max(s.vfov, 74)));     // tall works (Javits) may widen the view
  focusId = id;
  await new Promise((r) => setTimeout(r, reduced ? 100 : 850));
}

// ------------------------------------------------------------------------------------------------ the works: architecture (stages A-G), art, concepts

interface Study { sketch: THREE.Texture; lines: THREE.Texture; tone: THREE.Texture; photo: THREE.Texture; paper: [number, number, number]; aspect: number }
interface WallStudy { sketch: THREE.Texture; paper: [number, number, number]; aspect: number }
/** the paper's colour, from the drawing's corner, so the paper reads as the wall's own light */
function paperOf(img: ImageBitmap): [number, number, number] {
  const c = document.createElement('canvas'); c.width = 24; c.height = 24;
  const g = c.getContext('2d')!; g.drawImage(img, 4, 4, 24, 24, 0, 0, 24, 24);
  const d = g.getImageData(0, 0, 24, 24).data;
  let r = 0, gg = 0, b = 0;
  for (let i = 0; i < d.length; i += 4) { r += d[i]; gg += d[i + 1]; b += d[i + 2]; }
  const n = d.length / 4 * 255;
  return [r / n, gg / n, b / n];
}
/** the drawing as it hangs: sketch_wall.jpg (1536 px), enough for the wall at any distance the visitor stands */
const wallStudies = new Map<string, Promise<WallStudy | undefined>>();
function wallStudy(p: Project) {
  let s = wallStudies.get(p.id);
  if (!s) {
    s = (async () => {
      try {
        const sketch = await loadTexture(BASE + p.sketch + 'sketch_wall.jpg', true, false).catch(() => loadTexture(BASE + p.sketch + 'sketch.jpg'));
        const img = sketch.image as unknown as ImageBitmap;
        const paper = paperOf(img), aspect = img.width / img.height;
        sketch.onUpdate = () => { img.close(); };        // the wall's copy lives on the GPU only
        return { sketch, paper, aspect };
      } catch { return undefined; }
    })();
    wallStudies.set(p.id, s);
  }
  return s;
}
/** the full study for the sketch-to-photograph sequence (3072 px drawing, its layers, the photograph): loaded when the
 *  project opens, released when it closes */
async function study(p: Project): Promise<Study | undefined> {
  try {
    const [sketch, layers, photo] = await Promise.all(['sketch.jpg', 'layers.png', 'photo.jpg'].map((f) => loadTexture(BASE + p.sketch + f)));
    const img = sketch.image as unknown as ImageBitmap;
    return { sketch, lines: layers, tone: layers, photo, paper: paperOf(img), aspect: img.width / img.height };
  } catch { return undefined; }
}
const disposeStudy = (s?: Study) => { if (!s) return; for (const t of new Set([s.sketch, s.lines, s.photo])) { (t.image as ImageBitmap)?.close?.(); t.dispose(); } };

/** opening and closing a work never takes the museum down with it: an asset that fails to load or a GPU error leaves the
 *  visitor back in the gallery, with the error in the console */
function recoverFromWork(e: unknown) {
  console.error('[museum] a work could not be shown:', e);
  if (project) {
    pictures.items.get(project.id)?.mat && (pictures.items.get(project.id)!.mat.uniforms.uFade.value = 1);
    if (project.s) disposeStudy(project.s);
  }
  project = undefined; viewer.on = false; viewer.flat = 0; viewerAlpha = 1;
  info.classList.remove('on'); info.hidden = true;
  document.body.classList.remove('in-project');
  blit.material.uniforms.uDim.value = 0;
  busy = false;
}
const openItem = (id: string) => openItemInner(id).catch(recoverFromWork);
const closeProject = () => closeProjectInner().catch(recoverFromWork);

/** what hangs in a frame (exhibits.json): a project with its study, a reserved project, an artwork, a house */
type Item = { kind: 'project'; p: Project } | { kind: 'reserved'; r: Reserved } | { kind: 'art'; a: ArtItem; n: number } | { kind: 'house'; h: HouseItem; n: number };
const itemAt = new Map<string, Item>();
let artItems: ArtItem[] = [], houseItems: HouseItem[] = [];
const ARCH_SLOTS: string[] = [];             // slots holding a project, in walking order

/** a sheet of paper with a project's name set on it, for a frame whose drawing is still to come */
function titleCard(name: string, location: string, aspect: number) {
  const long = 1024, w = aspect >= 1 ? long : Math.round(long * aspect), h = aspect >= 1 ? Math.round(long / aspect) : long;
  const c = document.createElement('canvas'); c.width = w; c.height = h;
  const g = c.getContext('2d')!;
  g.fillStyle = '#f2f0ec'; g.fillRect(0, 0, w, h);
  g.fillStyle = '#3a3835';
  g.textAlign = 'center';
  const size = Math.min(w, h) * 0.055;
  g.font = `300 ${size}px "Cormorant Garamond", serif`;
  const words = name.split(' '), rows: string[] = [];
  let line = '';
  for (const wd of words) { const t = line ? line + ' ' + wd : wd; if (g.measureText(t).width > w * 0.78 && line) { rows.push(line); line = wd; } else line = t; }
  rows.push(line);
  const y0 = h / 2 - (rows.length - 1) * size * 0.62;
  rows.forEach((r, i) => g.fillText(r, w / 2, y0 + i * size * 1.24));
  g.font = `300 ${size * 0.42}px Jost, sans-serif`;
  g.fillStyle = '#6d6a65';
  const sp = (s: string) => s.toUpperCase().split('').join(' ');
  g.fillText(sp(location), w / 2, y0 + rows.length * size * 1.24 + size * 0.2);
  g.fillText(sp('Drawings to follow'), w / 2, h - size * 0.9);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.NoColorSpace; t.flipY = true; t.generateMipmaps = true; t.minFilter = THREE.LinearMipmapLinearFilter; t.anisotropy = 4;
  (t as unknown as { image: { width: number; height: number } }).image = c;
  return t;
}

let project: { id: string; item: Item; s?: Study; r0: { x: number; y: number; w: number; h: number }; img: number; flat?: THREE.Texture } | undefined;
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
  const pw = panel && !info.classList.contains('folded') ? (mobile ? 0 : Math.min(600, W * 0.36)) : 0;
  const ph = panel && !info.classList.contains('folded') && mobile ? H * 0.46 : 0;
  const m = mobile ? 10 : 28, top = mobile ? 54 : 64;
  const aw = W - pw - 2 * m, ah = H - ph - top - m;
  let w = aw, h = aw / aspect;
  if (h > ah) { h = ah; w = ah * aspect; }
  return { x: m + (aw - w) / 2, y: top + (ah - h) / 2, w, h };
}
function sfx(name: 'open' | 'close') { audio.play(name); }
/** the image's own rectangle on screen, within its frame's paper */
function imageRect(id: string) {
  const r = pictures.rect(id, camera, W, H);
  const f = pictures.items.get(id)!.mat.uniforms.uFit.value as THREE.Vector4;
  return { x: r.x + f.z * r.w, y: r.y + (1 - f.w - f.y) * r.h, w: r.w * f.x, h: r.h * f.y };
}

async function openItemInner(id: string) {
  const item = itemAt.get(id);
  if (!item || project || busy) return;
  await focusFrame(id);
  if (busy || project) return;
  busy = true;
  if (hoverId) { pictures.items.get(hoverId)!.target = 0; hoverId = undefined; }
  sfx('open');
  const key = item.kind === 'project' ? item.p.id : item.kind === 'art' ? item.a.id : item.kind === 'house' ? item.h.id : id;
  history.pushState({ item: key }, '', `#works-${key}`);
  document.body.classList.add('in-project');
  const r0 = imageRect(id);
  const s = item.kind === 'project' ? await study(item.p) : undefined;
  project = { id, item, s, r0, img: 0 };
  const u = viewerMat.uniforms;
  u.tScene.value = compRT.texture;
  u.uR0.value.set(r0.x / W, 1 - (r0.y + r0.h) / H, r0.w / W, r0.h / H);
  u.uP.value = 0; u.uOnPaper.value = 0;
  pictures.items.get(id)!.mat.uniforms.uFade.value = 0;
  if (s) {
    // stage B: the drawing comes forward and opens to the screen; C: lines, shadows, textures, colour
    u.tSketch.value = s.sketch; u.tLines.value = s.lines; u.tTone.value = s.tone; u.tPhoto.value = s.photo; u.uPaper.value.set(...s.paper); u.uHasPhoto.value = 1; u.uImg.value.set(s.aspect, 1);
    viewer = { on: true, rect: { ...r0 }, flat: 0 }; viewerAlpha = 1;
    const r1 = fit(s.aspect, false);
    await tw(1.25, (t) => { viewer.rect = lerpRect(r0, r1, t); u.uOnPaper.value = t; blit.material.uniforms.uDim.value = t * 0.94; });
    await tw(reduced ? 0.4 : 3.6, (t) => { u.uP.value = t; });
    fillInfo(item);
    info.hidden = false;
    requestAnimationFrame(() => info.classList.add('on'));
    const r2 = fit(s.aspect, true);
    await tw(0.8, (t) => { viewer.rect = lerpRect(r1, r2, t); });
  } else {
    // a work without a study: the image itself (or the title card) comes forward, then its text
    const it = pictures.items.get(id)!;
    let tex = it.mat.uniforms.map.value as THREE.Texture | null;
    const src = item.kind === 'art' ? item.a.src : item.kind === 'house' ? item.h.src : undefined;
    if (src) { const full = await loadTexture(BASE + src).catch(() => undefined); if (full) { tex = full; project.flat = full; } }
    const im = tex?.image as { width: number; height: number } | undefined;
    const aspect = im ? im.width / im.height : r0.w / r0.h;
    flatMat.uniforms.t.value = tex; flatMat.uniforms.uPaperBg.value = 0; flatMat.uniforms.uFlipY.value = tex instanceof THREE.CanvasTexture ? 1 : 0;
    viewer = { on: true, rect: { ...r0 }, flat: 1 }; viewerAlpha = 0;
    fillInfo(item);
    const r2 = fit(aspect, true);
    await tw(1.15, (t) => { viewer.rect = lerpRect(r0, r2, t); blit.material.uniforms.uDim.value = t * 0.94; });
    info.hidden = false;
    requestAnimationFrame(() => info.classList.add('on'));
  }
  busy = false;
  $('info-close').focus({ preventScroll: true });
}

const facts = (pairs: [string, string][]) => pairs.length ? `<dl class="i-facts">${pairs.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join('')}</dl>` : '';
function fillInfo(item: Item) {
  if (item.kind === 'project') {
    const p = item.p;
    const i = ARCH_SLOTS.indexOf(p.frame);
    const thumbs = [{ src: p.photo, caption: p.photo_caption, kind: 'photo' as const }, ...p.more]
      .map((m, k) => `<button class="i-thumb${k === 0 ? ' on' : ''}" data-img="${k}" aria-label="${esc(m.caption)}"><img src="${BASE + m.src}" alt="" loading="lazy" /></button>`).join('');
    infoBody.innerHTML = `
      <p class="i-kicker">Architecture · ${i + 1} / ${ARCH_SLOTS.length}</p>
      <h2 id="info-title">${esc(p.name)}</h2>
      <p class="i-meta">${esc(p.location)}<br />${esc(p.type)}${p.status && !p.type.toLowerCase().includes(p.status.toLowerCase()) ? ' · ' + esc(p.status) : ''}</p>
      ${facts(p.facts)}
      <h3>Concept</h3><p>${esc(p.concept)}</p>${p.description ? `<p>${esc(p.description)}</p>` : ''}
      <h3>Role</h3><ul class="i-role">${p.role.map((r) => `<li>${esc(r)}</li>`).join('')}</ul>
      ${p.credits ? `<p class="i-credits">${esc(p.credits)}</p>` : ''}
      <h3>Images and drawings</h3><div class="i-thumbs">${thumbs}</div>
      <p class="i-cap" id="i-cap">${esc(p.photo_caption)}</p>
      <p class="i-src">Facts: the owner's portfolio and project list. Photographs: the owner's portfolio.</p>`;
    for (const b of infoBody.querySelectorAll<HTMLButtonElement>('[data-img]')) b.onclick = () => showImage(Number(b.dataset.img));
  } else if (item.kind === 'reserved') {
    const r = item.r;
    infoBody.innerHTML = `
      <p class="i-kicker">Architecture · in preparation</p>
      <h2 id="info-title">${esc(r.name)}</h2>
      <p class="i-meta">${esc(r.location)}${r.type ? `<br />${esc(r.type)}` : ''}</p>
      <p>The drawings, photographs and description of this project are being prepared and will hang here.</p>
      <p class="i-src">Project name and location: the owner's project list.</p>`;
  } else if (item.kind === 'art') {
    const a = item.a;
    const meta = [a.artist, a.date].filter(Boolean).map(esc).join('<br />');
    infoBody.innerHTML = a.placeholder ? `
      <p class="i-kicker">Art · ${item.n} / ${artItems.length}</p>
      <h2 id="info-title">${esc(a.title)}</h2>
      <p class="i-meta">${meta}</p>
      ${facts([['Medium', a.medium]])}
      <p class="i-note">Shown in place of the owner's own work, which will replace it: a public-domain drawing from The Metropolitan Museum of Art's Open Access collection (CC0).</p>
      <p class="i-credits">${esc(a.credit)}${a.url ? ` · <a href="${esc(a.url)}" target="_blank" rel="noopener">The Met</a>` : ''}</p>` : `
      <p class="i-kicker">Art · ${item.n} / ${artItems.length}</p>
      <h2 id="info-title">${esc(a.title || 'Untitled')}</h2>
      ${meta ? `<p class="i-meta">${meta}</p>` : ''}
      ${a.medium ? facts([['Medium', a.medium]]) : ''}
      <p class="i-note">Original work.</p>`;
  } else {
    const h = item.h;
    infoBody.innerHTML = `
      <p class="i-kicker">Concepts · ${item.n} / ${houseItems.length}</p>
      <h2 id="info-title">${esc(h.title)}</h2>
      <p class="i-meta">${esc(h.type)}</p>
      <p class="i-note">${esc(h.note)}</p>`;
  }
}

// stage F: the further images and drawings of a project
async function showImage(k: number) {
  if (!project || busy || project.item.kind !== 'project') return;
  const p = project.item.p;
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
      flatMat.uniforms.uFlipY.value = 0;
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
async function closeProjectInner() {
  if (!project || busy) return;
  busy = true;
  sfx('close');
  const { id, s, r0 } = project;
  info.classList.remove('on');
  setTimeout(() => { info.hidden = true; }, 500);
  const r = { ...viewer.rect };
  const u = viewerMat.uniforms;
  if (s) {
    if (project.img !== 0) { await tw(0.3, (t) => { viewer.flat = 1 - t; }); project.img = 0; viewerAlpha = 1; }
    await tw(reduced ? 0.3 : 1.5, (t) => { u.uP.value = 1 - t; });
    await tw(1.1, (t) => { viewer.rect = lerpRect(r, r0, t); u.uOnPaper.value = 1 - t; blit.material.uniforms.uDim.value = (1 - t) * 0.94; });
  } else {
    await tw(1.0, (t) => { viewer.rect = lerpRect(r, r0, t); blit.material.uniforms.uDim.value = (1 - t) * 0.94; });
  }
  pictures.items.get(id)!.mat.uniforms.uFade.value = 1;
  viewer.on = false; viewer.flat = 0; viewerAlpha = 1;
  disposeStudy(project.s);
  for (const k of ['tSketch', 'tLines', 'tTone', 'tPhoto']) viewerMat.uniforms[k].value = null;
  if (project.flat && project.item.kind !== 'project') project.flat.dispose();
  project = undefined;
  document.body.classList.remove('in-project');
  busy = false;
  if (isWork(location.hash)) history.replaceState(null, '', `#${roomOf(at) === 'vision' ? 'concepts' : roomOf(at)}`);
  // step back from the wall: the view widens again, still facing the work
  viewT.vfov = def.stations[at].vfov; viewT.pitch *= 0.5;
}
$('info-close').onclick = () => closeProject();
$('info-fold').onclick = () => {
  const folded = info.classList.toggle('folded');
  $('info-fold').setAttribute('aria-expanded', String(!folded));
  $('info-fold').textContent = folded ? 'Show text' : 'Hide text';
  if (project) {
    const from = { ...viewer.rect };
    const t = flatMat.uniforms.t.value as THREE.Texture | null;
    const a = project.s && project.img === 0 ? project.s.aspect : t ? (t.image as { width: number }).width / (t.image as { height: number }).height : 1;
    const to = fit(a, true);
    tw(0.6, (k) => { viewer.rect = lerpRect(from, to, k); });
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
    (project ? closeProject() : Promise.resolve()).then(() => openItem(p.frame));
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
  if (!project) setPlace(at, false);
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
const LINE_DUR = 9.6;
const frozenT = Q.has('t') ? Number(Q.get('t')) : undefined;

/** The opening film (film3/film.json) ends on one luminous line drawn up the paper toward the vanishing point. The
 *  museum's first line, the axis of its floor, starts exactly there: the camera sits just above the floor at the
 *  film's own height and pitch (from the paper's horizon), so the axis lies on the film's line, and the camera goes on
 *  forward along it, rising, while the rest of the museum is drawn around it. */
interface FilmCfg { sources: Record<string, string>; first_frame?: string; last_frame?: string; duration?: number; line: { bottom: number[]; top: number[]; horizon: number } }
let filmCfg: FilmCfg = { sources: { mp4: 'parallax_film.mp4' }, line: { bottom: [0.505, 1], top: [0.499, 0.45], horizon: 0.333 } };
let C0 = P([0, -16.75, 0.16], [0, 82, 0], 52, 0);          // replaced from museum.json (line_cams)
let C1 = P([0, -14.6, 0.9], [0, 82, 2.6], 54, 0);
let firstReach = 1.5;                // metres of the axis already drawn when the film ends (to the film line's top)
function coverMap() {
  const v = $<HTMLVideoElement>('filmv');
  const vw = v.videoWidth || 1280, vh = v.videoHeight || 720;
  const sc = Math.max(W / vw, H / vh), dw = vw * sc, dh = vh * sc;
  return { ox: (W - dw) / 2, oy: (H - dh) / 2, dw, dh };
}
function calibrateLine() {
  if (!def) return;
  const m = coverMap();
  const L = filmCfg.line;
  const yh = m.oy + m.dh * L.horizon, yt = m.oy + m.dh * L.top[1];
  const tanHalf = Math.tan(THREE.MathUtils.degToRad(C0.vfov) / 2);
  // the horizon above the centre: the camera looks down by this much
  const down = Math.atan((0.5 - yh / H) * 2 * tanHalf);
  const c0 = def.line_cams?.c0?.loc ?? [0, -16.75, 0.16];
  C0 = P(c0, [c0[0], c0[1] + 10 * Math.cos(down), c0[2] - 10 * Math.sin(down)], C0.vfov, 0);
  // how far along the floor the film's line reaches: the angle below the horizon of its top end
  const below = Math.atan((yt - yh) / H * 2 * tanHalf);
  firstReach = THREE.MathUtils.clamp(c0[2] / Math.tan(Math.max(0.01, below)), 0.4, 12);
  if (lines) { lineScene.remove(lines.mesh); lines.mesh.geometry.dispose(); }
  lines = new Lines(lineSegments());
  lines.mat.uniforms.uRes.value.set(W * PR, H * PR);
  lineScene.add(lines.mesh);
}

/** the museum drawn in the brief's order: regulating line, structural grid, floor, walls, ceiling, openings, roof
 *  apertures, glazing, proportions (museum.json lines, orders 0 to 8), with faint construction rays to the vanishing point */
function lineSegments() {
  const segs: { a: THREE.Vector3; b: THREE.Vector3; t0: number; t1: number; w: number; i?: number }[] = [];
  const W8: Record<string, number> = { first: 2.4, grid: 0.6, floor: 1.35, walls: 1.25, ceiling: 1.05, openings: 1.15, apertures: 0.95, glazing: 0.8, proportions: 0.75 };
  const I8: Record<string, number> = { grid: 0.45, glazing: 0.7, proportions: 0.8 };
  const y0 = C0.pos.z * -1;                        // the camera's place along the axis (Blender y)
  // construction: the horizon at eye height, drawn first and faint
  segs.push({ a: b2t([-60, 60, 1.65]), b: b2t([60, 60, 1.65]), t0: 0.0, t1: 0.14, w: 0.5, i: 0.34 });
  const byOrder = new Map<number, number>();
  for (const l of def.lines) {
    const [x0, ly0, z0, x1, ly1, z1, g, o] = l as [number, number, number, number, number, number, string, number];
    if (g === 'first') {
      // the film's line, already there, then carried on to the end of the Architecture hall
      const mid = y0 + firstReach;
      segs.push({ a: b2t([x0, Math.max(ly0, y0 - 3), 0]), b: b2t([x0, mid, 0]), t0: -1, t1: -0.5, w: W8.first });
      segs.push({ a: b2t([x0, mid, 0]), b: b2t([x1, ly1, z1]), t0: 0.0, t1: 0.42, w: W8.first });
      continue;
    }
    const k = byOrder.get(o) ?? 0; byOrder.set(o, k + 1);
    const start = 0.05 + (o - 1) * 0.085 + Math.min(0.08, k * 0.006);
    const dur = 0.2 + (o === 3 ? 0.06 : 0);
    segs.push({ a: b2t([x0, ly0, z0]), b: b2t([x1, ly1, z1]), t0: start, t1: start + dur, w: W8[g] ?? 1, i: I8[g] ?? 1 });
    if ((g === 'floor' || g === 'ceiling') && Math.abs(x1 - x0) < 1e-3 && Math.abs(z1 - z0) < 1e-3 && Math.abs(ly1 - ly0) > 1) {
      const far = Math.max(ly0, ly1);
      segs.push({ a: b2t([x0, far, z0]), b: b2t([x0, far + 30, z0]), t0: start + dur * 0.6, t1: start + dur + 0.25, w: 0.5, i: 0.3 });
    }
  }
  return segs;
}

const LUMINOUS = new THREE.Color(0xfbfaf6), GRAPHITE = new THREE.Color(0x2b2825);
function lineFrame(t: number) {
  // the camera never stops: it leaves the film's last frame moving forward along the line, and rises to the atrium
  const u = smooth(0.0, 8.4, t);
  pose = along([C0, C1, stationPose(def.stations.hero)], u * u * (3 - 2 * u) * 0.35 + u * 0.65);
  viewShift = 0;
  // the film's frame stays, then gives way to the paper slowly and unevenly (a long dissolve under the lines)
  const paper = smooth(0.9, 4.2, t);
  const fv = $('film');
  fv.style.opacity = String(1 - paper);
  fv.style.filter = paper > 0.01 ? `blur(${(paper * 6).toFixed(2)}px) brightness(${(1 + paper * 0.6).toFixed(2)})` : '';
  // the film's own forward glide carries on after its last frame: a slow push in, centred on its line, as it dissolves
  const push = 1 + 0.07 * smooth(0.6, 4.4, t) + 0.012 * Math.min(1, t / 1.2);
  fv.style.transform = `scale(${push.toFixed(4)})`;
  fv.style.transformOrigin = `${(filmCfg.line.bottom[0] * 100).toFixed(1)}% ${(filmCfg.line.horizon * 100).toFixed(1)}%`;
  if (t > 4.4) fv.hidden = true;
  if (lines) {
    lines.mat.uniforms.uProg.value = smooth(0.15, 6.4, t);
    lines.mat.uniforms.uWidth.value = (2.4 - 1.2 * smooth(0.6, 3.0, t)) * PR;
    lines.mat.uniforms.uAlpha.value = 1 - smooth(7.8, 9.2, t);
    // luminous on the film's dark frame, graphite on the paper
    (lines.mat.uniforms.uInk.value as THREE.Color).copy(LUMINOUS).lerp(GRAPHITE, smooth(1.2, 3.8, t));
  }
  // graphite shading, then restrained watercolour washes, then the photograph
  comp.material.uniforms.uReveal.value = smooth(5.0, 6.6, t);
  comp.material.uniforms.uWash.value = smooth(6.2, 7.6, t);
  comp.material.uniforms.uColour.value = smooth(7.4, 9.0, t);
  weights.clear(); weights.set('hero', 1);
}

// ------------------------------------------------------------------------------------------------ frame loop

const clock = new THREE.Clock();
function applyCamera(p: Pose & { roll?: number }) {
  const aspect = W / H;
  let vfov = p.vfov;
  // wide screens: hold the horizontal field to about 100 degrees; tall ones: widen to keep the room's breadth
  const hmax = THREE.MathUtils.degToRad(100);
  const vmaxForH = THREE.MathUtils.radToDeg(2 * Math.atan(Math.tan(hmax / 2) / aspect));
  if (vfov > vmaxForH) vfov = vmaxForH;
  if (aspect < 0.8 && phase === 'museum') vfov = Math.min(84, vfov * (1 + (0.8 - aspect) * 0.6));
  camera.fov = vfov; camera.aspect = aspect; camera.updateProjectionMatrix();
  camera.position.copy(p.pos);
  camera.up.set(0, 1, 0);
  camera.lookAt(p.target);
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
  } else {
    // the view eases toward where the visitor wants to look (drag, keys, focus on a frame)
    const k = 1 - Math.exp(-dt * (drag ? 18 : 6));
    // walking, the head turns as a person's does: eased, and never faster than about 80 degrees a second
    let dyaw = (viewT.yaw - view.yaw) * k;
    if (move && !drag) dyaw = THREE.MathUtils.clamp(dyaw, -1.4 * dt, 1.4 * dt);
    view.yaw += dyaw; view.pitch += (viewT.pitch - view.pitch) * k; view.vfov += (viewT.vfov - view.vfov) * k;
    if (move) stepMove(dt);
    else {
      const p = b2t(def.stations[at].loc);
      pose = { pos: p, target: p.clone().add(dirOf(view.yaw, view.pitch)), vfov: view.vfov };
    }
  }
  applyCamera(pose);
  pictures.tick(dt);

  // plates into their targets
  const active = [...weights.entries()].filter(([n, w]) => w > 0.001 && stations.get(n)?.uploaded).slice(0, 2);
  const wv = new THREE.Vector3();
  renderer.autoClear = false;
  active.forEach(([n, w], i) => {
    const st = stations.get(n)!;
    st.used = performance.now();
    const sc = plateScenes[i];
    sc.clear(); sc.add(st.group);
    renderer.setRenderTarget(rts[i]);
    renderer.setClearColor(0x000000, 0);
    renderer.clear();
    renderer.render(sc, camera);
    if (phase === 'museum' || comp.material.uniforms.uReveal.value > 0) renderer.render(picScene, camera);
    comp.material.uniforms[`t${i}`].value = rts[i].texture;
    wv.setComponent(i, w);
  });
  for (let i = active.length; i < 3; i++) comp.material.uniforms[`t${i}`].value = rts[Math.min(i, 1)].texture;   // unused slots: weight 0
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
  at = 'hero';
  pose = stationPose(def.stations.hero);
  { const a = anglesOf(pose.target.clone().sub(pose.pos)); view.yaw = viewT.yaw = a.yaw; view.pitch = viewT.pitch = a.pitch; view.vfov = viewT.vfov = pose.vfov; }
  weights.clear(); weights.set('hero', 1);
  $('film').hidden = true;
  $('skip').hidden = true;
  document.body.classList.add('arrived');
  if (HUD) { $('top').hidden = false; compass.hidden = false; $('textlink').hidden = false; }
  setPlace('hero', false);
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
  const m = /^(works|architecture|art|concepts)-(.+)$/.exec(h);
  return m ? [m[1], m[2]] : [h, undefined];
}
const isWork = (hash: string) => parseHash(hash)[0] === 'works';
/** a frame from a project's, artwork's or house's id, or the slot's own */
function slotOf(id: string) {
  if (pictures.items.has(id)) return id;
  for (const [slot, it] of itemAt) {
    if ((it.kind === 'project' && it.p.id === id) || (it.kind === 'art' && it.a.id === id) || (it.kind === 'house' && it.h.id === id)) return slot;
  }
  return undefined;
}
function route0(hash = location.hash) {
  const [a, b] = parseHash(hash);
  if ((a === 'architecture' || a === 'art' || a === 'concepts') && b) { const s = slotOf(b); if (s) focusFrame(s); }
  else if (a === 'architecture' || a === 'art') travel(a);
  else if (a === 'concepts' || a === 'vision') travel('vision');
  else if (a === 'pavilion') travel('pavilion');
  else if (a === 'works' && b) { const s = slotOf(b); if (s) openItem(s); }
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

/** The threshold: the film's own first frame (the paused film behind the gate, so its first frame of playback is
 *  this frame), the title emerging, then turning to fine dust, then ENTER THE FILM. */
let dust: Dust | undefined;
let gateReady = false;
async function gateIntro() {
  const gate = $('gate');
  const mark = gate.querySelector('.g-mark') as HTMLElement;
  dust = new Dust($<HTMLCanvasElement>('dust'), mark);
  let live = true;
  if (dust.ok && !reduced) {
    await document.fonts.ready.catch(() => undefined);
    dust.layout();
    mark.classList.add('ghost');                    // the word stays in the page for readers; the dust draws it
    addEventListener('resize', () => { if (live) dust!.layout(); });
    const loop = () => { if (!live) return; dust!.draw(); requestAnimationFrame(loop); };
    loop();
    await tw(2.8, (t) => { dust!.emerge = t; });
    await new Promise((r) => setTimeout(r, 1500));
    // a deliberate dissolve, unhurried throughout: grains leave across the whole span, the last ones lingering
    await linear(reduced ? 1.5 : 9.5, (t) => { dust!.dissolve = t * 0.85 + t * t * 0.15; });
    live = false;
    dust.dispose();
    $('dust').remove();
  } else {
    mark.classList.add('still');
    await new Promise((r) => setTimeout(r, reduced ? 600 : 3200));
    mark.classList.add('faded');
  }
  gate.classList.add('enter');
  gateReady = true;
  const enter = $<HTMLButtonElement>('gate-enter');
  enter.disabled = false;
  enter.focus({ preventScroll: true, focusVisible: false } as FocusOptions);
}
const linear = (dur: number, f: (t: number) => void) => new Promise<void>((res) => {
  const t0 = performance.now();
  const step = () => { const t = Math.min(1, (performance.now() - t0) / 1000 / dur); f(t); if (t < 1) requestAnimationFrame(step); else res(); };
  step();
});

function playFilm() {
  const f = $('film'), v = $<HTMLVideoElement>('filmv');
  phase = 'film';
  $('gate').classList.add('gone');
  f.hidden = false; f.style.opacity = '1';
  // the film with its own soundtrack (the click allows sound); the control stays quiet in a corner
  v.muted = false;
  v.volume = 1;
  const snd = $('filmsound');
  snd.hidden = !HUD;
  const setSnd = () => { snd.setAttribute('aria-pressed', String(!v.muted)); snd.textContent = v.muted ? 'Sound off' : 'Sound on'; };
  snd.onclick = () => { v.muted = !v.muted; audio.on = !v.muted; setSnd(); };
  setSnd();
  const skip = $('skip');
  skip.hidden = !HUD;
  let ended = false;
  const end = (skipped: boolean) => {
    if (ended) return; ended = true;
    skip.hidden = true; snd.hidden = true;
    audio.on = !v.muted;
    if (skipped) { v.pause(); f.hidden = true; arrive(); revealQuick(); return; }
    startLine();
  };
  skip.onclick = () => end(true);
  v.onended = () => end(false);
  // the drawing begins over the film's last moments (its line already in place, the film still moving beneath it),
  // so there is no frame at which the film stops and the museum starts
  const OVERLAP = 1.2;
  const watch = setInterval(() => {
    if (ended) { clearInterval(watch); return; }
    if (v.duration && v.currentTime >= v.duration - OVERLAP) { clearInterval(watch); end(false); }
  }, 40);
  v.currentTime = 0;
  v.play().catch(() => { v.muted = true; setSnd(); v.play().catch(() => end(true)); });
  setTimeout(() => { if (v.currentTime === 0 && v.paused) end(true); }, 8000);
}

/** the film has ended on its line: the museum continues it (the atrium is loaded and on the GPU before this starts) */
async function startLine() {
  await ensure('hero').catch(() => undefined);
  calibrateLine();
  phase = 'line';
  lineT = 0;
  $('skip').hidden = !HUD;
  $('skip').onclick = () => { arrive(); revealQuick(); };
}

function revealQuick() {
  comp.material.uniforms.uReveal.value = 0; comp.material.uniforms.uColour.value = 0;
  tw(1.4, (t) => { comp.material.uniforms.uReveal.value = Math.min(1, t * 1.6); comp.material.uniforms.uColour.value = t; });
}

canvas.addEventListener('webglcontextlost', (e) => { e.preventDefault(); console.warn('[museum] WebGL context lost'); });
canvas.addEventListener('webglcontextrestored', () => {
  // the GPU copies are gone and the decoded images were released after upload: reload at the same place
  console.warn('[museum] WebGL context restored: reloading at', location.hash);
  location.reload();
});

async function boot() {
  if (!renderer || !renderer.getContext()) {
    content = await (await fetch(BASE + 'projects.json')).json();
    renderText('3D is not available in this browser, so the portfolio is shown as text.');
    window.__museum = { state: 'fallback' };
    return;
  }
  const opts = { type: THREE.UnsignedByteType, depthBuffer: true };
  for (let i = 0; i < 2; i++) rts.push(new THREE.WebGLRenderTarget(1, 1, opts));   // a walk blends two stations at most
  compRT = new THREE.WebGLRenderTarget(1, 1, { ...opts, depthBuffer: false });
  resize();
  addEventListener('resize', resize);

  [def, content, exhibits] = await Promise.all(['museum.json', 'projects.json', 'exhibits.json'].map(async (f) => (await fetch(BASE + f)).json()));
  [artItems, houseItems] = await Promise.all([
    fetch(BASE + exhibits.art.source).then((r) => r.json()).then((j) => j.items as ArtItem[]).catch(() => []),
    fetch(BASE + exhibits.concepts.source).then((r) => r.json()).then((j) => (Array.isArray(j) ? j : j.items) as HouseItem[]).catch(() => []),
  ]);
  if (def.signs) SIGN_AT = def.signs;
  if (def.line_cams) {
    const c0 = def.line_cams.c0, c1 = def.line_cams.c1;
    C0 = P(c0.loc, c0.target, c0.vfov, 0);
    C1 = P(c1.loc, c1.target, c1.vfov, 0);
  }
  buildGraph();
  pictures = new Pictures(def.frames, (id) => def.stations[def.frames.find((f) => f.id === id)!.station].loc);
  picScene.add(pictures.group);
  // what hangs where (exhibits.json)
  for (const e of exhibits.architecture) {
    const p = e.project ? content.projects.find((q) => q.id === e.project) : undefined;
    if (p) { p.frame = e.slot; itemAt.set(e.slot, { kind: 'project', p }); ARCH_SLOTS.push(e.slot); }
    else if (e.reserved) itemAt.set(e.slot, { kind: 'reserved', r: e.reserved });
  }
  exhibits.art.slots.forEach((e, i) => { const a = artItems.find((q) => q.id === e.item); if (a) itemAt.set(e.slot, { kind: 'art', a, n: i + 1 }); });
  exhibits.concepts.slots.forEach((e, i) => { const h = houseItems.find((q) => q.id === e.item); if (h) itemAt.set(e.slot, { kind: 'house', h, n: i + 1 }); });
  ARCH_SLOTS.sort((x, y) => (x === 'arch_end' ? 1 : y === 'arch_end' ? -1 : def.frames.find((f) => f.id === x)!.centre[1] - def.frames.find((f) => f.id === y)!.centre[1]));
  for (const f of def.frames) {
    const el = document.createElement('p');
    el.className = 'label';
    const it = itemAt.get(f.id);
    el.innerHTML = !it ? '' : it.kind === 'project' ? `<b>${esc(it.p.short)}</b>${esc(it.p.location)}<br />${esc(it.p.type)}`
      : it.kind === 'reserved' ? `<b>${esc(it.r.name)}</b>${esc(it.r.location)}<br />In preparation`
        : it.kind === 'art' ? (it.a.placeholder ? `<b>${esc(it.a.title)}</b>${esc(it.a.artist)}, ${esc(it.a.date)}<br />Placeholder · The Met, CC0`
          : `<b>${esc(it.a.title || 'Untitled')}</b>${[it.a.medium, it.a.date].filter(Boolean).map(esc).join(', ') || 'Original work'}`)
          : `<b>${esc(it.h.title)}</b>${esc(it.h.type)}<br />Placeholder concept`;
    labelsEl.appendChild(el);
    labelEls.set(f.id, el);
  }
  // the works on the walls load room by room, as the room's stations are fetched (see station())
  window.__museumDebug = { renderer: () => renderer, compRT: () => compRT, lineScene: () => lineScene, lines: () => lines, camera: () => camera, freezeP: (v?: number) => { freezeP = v; }, rect: (id: string) => pictures.rect(id, camera, W, H), travel, walk, openItem, closeProject, focusFrame, at: () => at, view: () => view, stations: () => [...stations.keys()] };
  const hero = { ready: ensure('hero') };
  const v = $<HTMLVideoElement>('filmv');
  filmCfg = await fetch(FILM + 'film.json').then((r) => r.json()).then((c) => ({ ...filmCfg, ...c, line: { ...filmCfg.line, ...c.line } })).catch(() => filmCfg);
  if (filmCfg.first_frame) v.poster = FILM + filmCfg.first_frame;
  v.src = FILM + (filmCfg.sources.mp4 ?? Object.values(filmCfg.sources)[0]);
  v.addEventListener('loadedmetadata', () => calibrateLine());
  addEventListener('resize', () => { if (phase === 'line' || phase === 'film') calibrateLine(); });
  v.load();
  const bar = $('gate-bar');
  let loaded = 0;
  const tick = () => { loaded++; bar.style.width = `${Math.min(100, loaded * 50)}%`; if (loaded >= 2) $('gate').classList.add('loaded'); };
  hero.ready.then(tick);
  v.addEventListener('canplaythrough', tick, { once: true });
  setTimeout(() => { if (loaded < 2) tick(); }, 6000);

  const deep = parseHash(location.hash)[0];
  const intro = Q.get('intro') !== '0' && !(deep && deep !== 'text' && deep !== 'pavilion');
  // the threshold starts at once, over the film's first frame; the museum goes on loading behind it
  if (intro && frozenT === undefined) {
    $('film').hidden = false;
    window.__museum = { ...window.__museum, state: 'gate' };
    $<HTMLButtonElement>('gate-enter').onclick = () => { if (gateReady) { audio.on = true; playFilm(); } };
    $<HTMLButtonElement>('gate-skip').onclick = async () => { $('gate').classList.add('gone'); $('film').hidden = true; await hero.ready.catch(() => undefined); arrive(); revealQuick(); };
    gateIntro();
  }
  await hero.ready;
  pose = stationPose(def.stations.hero);
  weights.set('hero', 1);
  calibrateLine();
  resize();
  requestAnimationFrame(frame);
  prefetchFirst();

  if (frozenT !== undefined) {               // a still of the line sequence
    $('gate').classList.add('gone');
    calibrateLine();
    phase = 'line'; lineT = frozenT;
    if (frozenT < 4.4) {
      $('film').hidden = false;
      const seek = () => { v.currentTime = Math.max(0, (filmCfg.duration ?? v.duration) - 0.04); };
      if (v.readyState >= 1) seek(); else v.addEventListener('loadedmetadata', seek, { once: true });
    }
    window.__museum = { ...window.__museum, state: 'ready' };
    return;
  }
  if (!intro) { $('gate').classList.add('gone'); arrive(); if (!reduced) revealQuick(); }
}

/** while the visitor is at the threshold and in the film, the first stations of each room load, one after another */
function prefetchFirst() {
  const list = (phone ? ['a0'] : ['a0', 'g0', 'c0']).filter((n) => def.stations[n]);
  const step = () => { const n = list.shift(); if (!n) return; ensure(n).catch(() => undefined).then(() => setTimeout(step, 300)); };
  setTimeout(step, 1500);
}

boot().catch((e) => {
  console.error(e);
  fetch(BASE + 'projects.json').then((r) => r.json()).then((c) => { content = c; renderText('The museum could not be loaded, so the portfolio is shown as text.'); });
  window.__museum = { state: 'fallback', error: String(e) };
});
