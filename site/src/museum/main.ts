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
 * Query: ?intro=0 (no film or line)  ?hud=0 (no interface)  ?tier=low|high  ?gfx=high|medium|low  ?pr=N (pixel ratio)  ?t=SECONDS (freeze the
 *        line sequence at a time, for screenshots)
 */
import { Destinations } from './dest';
import { Swarm } from './swarm';
import { Models } from './models';
import '@fontsource/cormorant-garamond/300.css';
import '@fontsource/cormorant-garamond/300-italic.css';
import '@fontsource/cormorant-garamond/400.css';
import '@fontsource/jost/100.css';
import '@fontsource/jost/200.css';
import '@fontsource/jost/300.css';
import '@fontsource/jost/400.css';
import './museum.css';
import * as THREE from 'three';
import { b2t, loadTexture, Lines, PAPER, Pictures, quad, SHADERS, stationPose, type MuseumDef, type Pose } from './engine';
import { World, U as WU, type WorldDef } from './world';
import { Walker, RADIUS, anglesOf, dirOf } from './nav';
import { Tour, type TourStop } from './tour';
import { Synaptic, SYNAPTIC } from './synaptic';
import { Entrance } from './entrance';
import { Plaques, type PlaqueText } from './plaques';
import { Dust } from './dust';
import { Beams, type BeamDef } from './beams';
import { track, releaseAfterUpload, restoreAll } from './gpu';
import { Post, HDRU, FU } from './post';
import { Probes } from './probes';

declare global { interface Window { __museum?: Record<string, unknown>; __museumDebug?: Record<string, unknown> } }
const Q = new URLSearchParams(location.search);
const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const BASE = new URL('./museum/', location.href).href;
const FILM = new URL('./film5/', location.href).href;
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
// the half-size renders only where the screen itself is small in device pixels (phones), or on request
const small = Q.get('tier') === 'low' || (Q.get('tier') !== 'high' && Math.max(screen.width, screen.height) * (devicePixelRatio || 1) < 1400);
/** a phone or small tablet: full-resolution rooms, but fewer held at once (mobile browsers end tabs at far lower memory) */
const phone = small || (Q.get('tier') !== 'high' && matchMedia('(pointer: coarse)').matches && Math.min(screen.width, screen.height) < 900);
const HUD = Q.get('hud') !== '0';
window.__museum = { state: 'loading' };

// ------------------------------------------------------------------------------------------------ content

interface More { src: string; caption: string; kind: 'photo' | 'drawing'; aspect?: number; /** (2 January 2027) the watercolour after it, for the wall */ wc?: string }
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

interface Photo { src: string; author: string; licence: string; licence_url: string; file_page: string; date?: string; shows?: string; adapted?: string; wc?: string }
/** a listed project: its name and place, with the owner's own images where they have been supplied (images), or else an
 *  openly licensed photograph of the completed building (photo), or neither (a card that says its image is to come) */
interface Reserved { name: string; location: string; type?: string; photo?: Photo; images?: More[] }
interface ArtItem { id: string; src: string; thumb: string; aspect: number; title: string; artist: string; date: string; medium: string; credit: string; url?: string; placeholder?: boolean; dimensions?: string; description?: string }
interface HouseItem { id: string; src: string; aspect: number; title: string; type: string; note: string; placeholder?: boolean; location?: string; area?: string; phase?: string; status?: string; description?: string }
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
// graphics profiles (2 January 2027): high (desktop: HDR image, bloom, 4x multisampling, depth of field), medium
// (phones and small screens: HDR image and a lighter bloom, no multisampling), low (the previous path: each material
// tone-maps itself into an 8-bit image). ?gfx= overrides; HDR needs half-float render targets (else low)
const canHDR = !!renderer && !!(renderer.extensions.get('EXT_color_buffer_float') || renderer.extensions.get('EXT_color_buffer_half_float'));
const GFX = ((): 'high' | 'medium' | 'low' => {
  const q = Q.get('gfx');
  const want = q === 'high' || q === 'medium' || q === 'low' ? q : phone || small ? 'medium' : 'high';
  return want !== 'low' && !canHDR ? 'low' : want;
})();
const PR_MAX = Math.min(Number(Q.get('pr')) || devicePixelRatio || 1, phone ? 1.5 : 1.6);   // 1.6: sharp with 4x MSAA, and a third fewer pixels than 2 on dense screens
// adaptive resolution (31 December 2026): a device that cannot hold a steady frame rate draws fewer pixels until it can
// (never below 0.75 of a CSS pixel, or 1.0 on desktop), and regains them when it has room; a fixed ?pr= is left alone
let PR = PR_MAX;
const PR_MIN = Q.get('pr') ? PR_MAX : Math.min(PR_MAX, phone ? 0.85 : 1.0);
const perf = { acc: 0, n: 0, slow: 0, fast: 0 };
function adaptResolution(dt: number) {
  if (phase !== 'museum' || document.hidden) return;
  perf.acc += dt; perf.n++;
  if (perf.acc < 1) return;
  const fps = perf.n / perf.acc; perf.acc = 0; perf.n = 0;
  if (fps < 30) { perf.slow++; perf.fast = 0; } else if (fps > 55) { perf.fast++; perf.slow = 0; } else { perf.slow = perf.fast = 0; }
  const next = perf.slow >= 4 ? Math.max(PR_MIN, PR * 0.85) : perf.fast >= 6 ? Math.min(PR_MAX, PR * 1.1) : PR;
  if (Math.abs(next - PR) > 0.01) { PR = next; perf.slow = perf.fast = 0; resize(); }
}

const camera = new THREE.PerspectiveCamera(50, 16 / 9, 0.12, 400);      // the body keeps the eye 0.32 m from any wall
const rts: THREE.WebGLRenderTarget[] = [];
let compRT: THREE.WebGLRenderTarget;
let post: Post | undefined;
let probes: Probes | undefined;
// the finish of each light (2 January 2027): bloom only from what is far brighter than a lit wall (in The Light, the
// sun's patches and the lines of light; in The Dark, the light fittings, the sculpture, the uplit trees), a grade apart
const FINISH = {
  light: { bloom: 0.05, threshold: 5.0, knee: 2.0, vignette: 0.1 },
  dark: { bloom: 0.11, threshold: 2.6, knee: 1.2, vignette: 0.2 },
  // the installation's chamber is dark in either light: there the sculpture's own light is the brightest thing
  chamber: { bloom: 0.16, threshold: 0.7, knee: 0.45, vignette: 0.22 },
};
let chamberK = 0;
let finishK = 0;          // 0 .. 1 as the finished image comes in (it starts once the room has fully appeared)
// depth of field (high profile): only while a work is brought into focus and the visitor stands before it, what lies
// well behind the work softens a little, as a lens focused on the wall would; it eases in and out over ~half a second
let dofK = 0, dofFocus = 4;
function dofAmount(dt: number) {
  let goal = 0;
  if (GFX === 'high' && focusId && !viewer.on && !walker.walking && !walker.moving) {
    const f = pictures.items.get(focusId)?.def;
    if (f) { dofFocus = camera.position.distanceTo(b2t(f.centre)); goal = 1; }
  }
  dofK += (goal - dofK) * (1 - Math.exp(-dt * 3));
  return dofK < 0.003 ? 0 : dofK * 0.75;
}
const picScene = new THREE.Scene();
const lineScene = new THREE.Scene();
const ortho = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);

const comp = quad(SHADERS.COMP_FS, {
  t0: { value: null }, t1: { value: null }, t2: { value: null }, w: { value: new THREE.Vector3(1, 0, 0) },
  uReveal: { value: 1 }, uWash: { value: 1 }, uColour: { value: 1 }, uTime: { value: 0 }, uDark: { value: 0 }, uPaper: { value: new THREE.Vector3(PAPER.r, PAPER.g, PAPER.b) },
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
  post?.setSize(w, h);
  comp.material.uniforms.uRes.value.set(w, h);
  viewerMat.uniforms.uRes.value.set(w, h);
  lines?.mat.uniforms.uRes.value.set(w, h);
}

// ------------------------------------------------------------------------------------------------ the museum

let def: MuseumDef;
let world!: World;
let walker!: Walker;
let busy = false;                           // a work is opening or closing
let sculpture: Synaptic | undefined;
let dests: Destinations | undefined;            // (3 January 2027) the floor's destination circles
let plaques: Plaques | undefined;
let entrance: Entrance | undefined;
const BIO_ID = 'biography-plaque';
// (1 January 2027) the Javits Center model on its plinth in the Architecture Gallery: chosen through its volume, it brings
// the visitor to it; chosen again, it opens the Javits project (its plinth at Blender (0, 29), 0.86 m high)
// (3 January 2027) the hall's five models (models.ts), each before its own project's image
const models = new Models((p) => b2t(p));
const isModel = (id?: string) => !!id && id.startsWith('model-');
const AIR_ID = 'installation-synaptic';
// the sculpture's centre (Blender coordinates): the middle of the dark chamber, 3.3 m up (tools/museum/museum4.py DC, SC_Z)
const SC = { x: -75.0, y: 2.5, z: 5.0 };                  // (1 January 2027) it rises with the 11 m chamber
const SC_HALF = [3.0, 3.0, 4.6];                          // its extent (2 January 2027: the column, the vault, the dome)
let content: Content;
let exhibits: Exhibits;
let pictures: Pictures;
let lines: Lines | undefined;
let beams: Beams | undefined;               // the shafts of sun, seen in the air (30 December 2026)

/** the works on a room's walls: loaded once, when the visitor first comes near the room; on the GPU only */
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
    // a listed project: an openly licensed photograph of the completed building where one exists, otherwise a card
    // that says plainly that its image is still to come
    // (2 January 2027, the owner: every image in the hall a watercolour) the wall hangs the watercolour made after the
    // photograph where there is one, and the photograph only if the watercolour cannot load; opened, the project still
    // shows its photographs
    else if (it.kind === 'reserved' && it.r.images?.length) {
      const im = wallImage(it.r, fd.w / fd.h), card = (src: string) => photoCard(src, undefined, fd.w / fd.h, true, fd.h > 4 ? 1400 : 1024);
      jobs.push((im.wc ? card(im.wc).catch(() => card(im.src)) : card(im.src)).then((t) => hang(slot, t, [0.949, 0.941, 0.925])).catch(() => hang(slot, titleCard(it.r.name, it.r.location, fd.w / fd.h), [0.949, 0.941, 0.925])));
    } else if (it.kind === 'reserved' && it.r.photo) {
      const ph = it.r.photo, card = (src: string, credit: string) => photoCard(src, credit, fd.w / fd.h);
      const credit = `Photograph: ${ph.author}, ${ph.licence}, Wikimedia Commons`;
      jobs.push((ph.wc ? card(ph.wc, `Watercolour after a photograph by ${ph.author}, ${ph.licence}, Wikimedia Commons`).catch(() => card(ph.src, credit)) : card(ph.src, credit))
        .then((t) => hang(slot, t, [0.949, 0.941, 0.925])).catch(() => hang(slot, titleCard(it.r.name, it.r.location, fd.w / fd.h), [0.949, 0.941, 0.925])));
    }
    else if (it.kind === 'reserved') hang(slot, titleCard(it.r.name, it.r.location, fd.w / fd.h), [0.949, 0.941, 0.925]);
    else if (it.kind === 'art') jobs.push(loadTexture(BASE + it.a.thumb, true, true).then((t) => hang(slot, t, [1, 1, 1])).catch(() => undefined));
    else jobs.push(loadTexture(BASE + it.h.src.replace(/\.jpg$/, '_s.jpg'), true, true).catch(() => loadTexture(BASE + it.h.src, true, true)).then((t) => hang(slot, t, [1, 1, 1])).catch(() => undefined));
  }
  p = Promise.all(jobs).then(() => undefined);
  wallsLoaded.set(room, p);
  return p;
}
const wallTokens = new Map<string, object>();
/** the pictures of a gallery the visitor has left far behind are freed from the GPU; they load again on return */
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

// rooms: the grid knows six (pavilion, architecture, gallery, drum, court, vision); the interface speaks of five places
type Room = 'pavilion' | 'architecture' | 'art' | 'vision' | 'installation';
// (31 December 2026) the drum is now the installation chamber; the courtyard is seen from the gallery, so it counts as Art
const placeOf = (r: string): Room => (r === 'gallery' || r === 'court' ? 'art' : r === 'drum' ? 'installation' : (r || 'pavilion') as Room);
let here0: Room = 'pavilion';            // the place the visitor is in
const EXPOSURE: Record<string, number> = { pavilion: 0.72, architecture: 0.8, gallery: 0.45, court: 0.35, drum: 0.6, vision: 0.62, exterior: 0.4 };
// The Dark: the eye adapts to the night museum (the works under their spots, the architecture receding)
const EXPOSURE_X: Record<string, number> = { pavilion: -0.65, architecture: -0.25, gallery: 0.15, court: 0.5, drum: 0.9, vision: -0.25, exterior: 0.5 };
let lightMode = 0, lightMix = 0, lightReady = true, xHeld = false;
let exposureEV = 0.8;

/** a pose from Blender coordinates */
const P = (loc: number[], target: number[], vfov: number, roll = 0): Pose & { roll?: number } => ({ pos: b2t(loc), target: b2t(target), vfov, roll });
const wrap = (a: number) => Math.atan2(Math.sin(a), Math.cos(a));
const PITCH = THREE.MathUtils.degToRad(38);

// camera state
let pose: Pose & { roll?: number };
const ease = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
const smooth = (a: number, b: number, x: number) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };
/** Catmull-Rom through camera positions */
function catmull(pts: THREE.Vector3[], u: number) {
  const n = pts.length - 1, x = Math.min(n - 1e-6, Math.max(0, u * n)), i = Math.floor(x), t = x - i;
  const p0 = pts[Math.max(0, i - 1)], p1 = pts[i], p2 = pts[i + 1], p3 = pts[Math.min(n, i + 2)];
  const t2 = t * t, t3 = t2 * t;
  return new THREE.Vector3(
    0.5 * (2 * p1.x + (-p0.x + p2.x) * t + (2 * p0.x - 5 * p1.x + 4 * p2.x - p3.x) * t2 + (-p0.x + 3 * p1.x - 3 * p2.x + p3.x) * t3),
    0.5 * (2 * p1.y + (-p0.y + p2.y) * t + (2 * p0.y - 5 * p1.y + 4 * p2.y - p3.y) * t2 + (-p0.y + 3 * p1.y - 3 * p2.y + p3.y) * t3),
    0.5 * (2 * p1.z + (-p0.z + p2.z) * t + (2 * p0.z - 5 * p1.z + 4 * p2.z - p3.z) * t2 + (-p0.z + 3 * p1.z - 3 * p2.z + p3.z) * t3));
}
function along(path: (Pose & { roll?: number })[], u: number): Pose & { roll?: number } {
  const pos = catmull(path.map((p) => p.pos), u), target = catmull(path.map((p) => p.target), u);
  const n = path.length - 1, x = Math.min(n, Math.max(0, u * n)), i = Math.min(n - 1, Math.floor(x)), t = x - i;
  return { pos, target, vfov: path[i].vfov + (path[i + 1].vfov - path[i].vfov) * t, roll: (path[i].roll ?? 0) + ((path[i + 1].roll ?? 0) - (path[i].roll ?? 0)) * t };
}

/** the places a visitor can ask for: where they arrive and which way they face */
function placePose(r: Room) {
  const s = def.stations;
  const at = (st: string, look?: number[]) => { const p = b2t(s[st].loc), t = b2t(look ?? s[st].look); return { x: p.x, z: p.z, face: anglesOf(t.clone().sub(p)) }; };
  if (r === 'architecture') return at('a0');
  if (r === 'art') return at('g0');
  if (r === 'vision') return at('c0');
  // SYNAPTIC CONVERGENCE: just inside the chamber, facing the sculpture
  if (r === 'installation') { const p = b2t([SC.x + 6.6, SC.y + 0.4, 1.6]), t = b2t([SC.x, SC.y, SC.z - 0.6]); return { x: p.x, z: p.z, face: anglesOf(t.clone().sub(p)) }; }
  return at('hero');
}
/** go to a place: a continuous walk from wherever the visitor stands, around everything in the way */
function travel(r: Room | string) {
  const room = (r === 'concepts' ? 'vision' : r) as Room;
  if (project) { closeProject().then(() => travel(room)); return; }
  leaveTour();
  focusId = undefined;
  const p = placePose(room);
  for (const rr of roomsFor(room)) loadWalls(rr);
  walker.baseVfov = 56;
  if (!walker.goTo(p.x, p.z, { face: { ...p.face, pitch: 0, vfov: 56 } })) walker.viewT.yaw = p.face.yaw;
}
/** The Light (0) or The Dark (1): the place, the view and any open work stay as they are; the light fades */
function setLightMode(m: number, instant = false) {
  const b = $('light');
  if (!world?.hasExhibition) { b.hidden = true; return; }
  lightMode = m;
  b.setAttribute('aria-pressed', String(m === 1));
  (b.querySelector('.l-word') as HTMLElement).textContent = m ? 'The Dark' : 'The Light'; b.title = m ? 'The Dark' : 'The Light';
  b.setAttribute('aria-label', m ? 'Lighting: The Dark. Switch to The Light' : 'Lighting: The Light. Switch to The Dark');
  document.body.dataset.light = m ? 'exhibition' : 'day';
  if (m) {
    xHeld = true;
    lightReady = false;
    b.setAttribute('aria-busy', 'true');
    world.exhibition(true).then(() => { if (lightMode === 1) { lightReady = true; if (instant) { lightMix = 1; world.setMix(1); } } b.removeAttribute('aria-busy'); });
  } else { world.exhibition(false); lightReady = true; b.removeAttribute('aria-busy'); }
  sculpture?.setMode?.(m);
}
// (1 January 2027) a gallery chosen on the wheel, or a work far away: the view fades, the visitor is placed at a composed
// view of it, and the view returns, in about a second, the sound continuous and the controls free at once. Walking
// there is still possible: scroll along the route, or click the floor
const fadeEl = document.createElement('div');
fadeEl.id = 'fade';
document.body.appendChild(fadeEl);
let jumping = false;
const sleep = (ms: number) => new Promise<void>((res) => setTimeout(res, ms));
const GROUP: Record<string, string> = { pavilion: 'pavilion', architecture: 'architecture', art: 'gallery', vision: 'vision', installation: 'drum' };
async function fadeJump(x: number, z: number, face: { yaw: number; pitch: number; vfov?: number }, lv = 0) {
  if (jumping) return;
  jumping = true;
  leaveTour();
  walker.stop();
  fadeEl.style.background = lightMix > 0.5 ? '#0b0b0c' : '#f1eee8';
  fadeEl.classList.add('on');
  world.focus(world.roomAt(x, z) || 'pavilion');             // the destination's full light map starts loading now
  await sleep(360);
  walker.place(x, z, { yaw: face.yaw, pitch: face.pitch, vfov: face.vfov ?? 56 }, lv);
  walker.baseVfov = 56;
  const r = world.roomAt(x, z);
  if (r) { exposureEV = targetEV = (EXPOSURE[r] ?? exposureEV) * (1 - lightMix) + (EXPOSURE_X[r] ?? exposureEV) * lightMix; setPlace(placeOf(r)); }
  await sleep(140);                                              // a few frames drawn in the new place before it shows
  fadeEl.classList.remove('on');
  jumping = false;
}
function jumpTo(r: Room | string) {
  const room = (r === 'concepts' ? 'vision' : r) as Room;
  const go = () => {
    focusId = undefined;
    const p = placePose(room);
    for (const rr of roomsFor(room)) loadWalls(rr);
    world.focus(GROUP[room] ?? 'pavilion');
    return fadeJump(p.x, p.z, { ...p.face, pitch: 0, vfov: 56 });
  };
  if (project) closeProject().then(go); else go();
}
const roomsFor = (r: Room) => (r === 'architecture' ? ['architecture'] : r === 'art' || r === 'installation' ? ['art'] : r === 'vision' ? ['vision'] : []);

// ------------------------------------------------------------------------------------------------ interface

const compass = $('compass'), here = compass.querySelector('.c-here') as HTMLElement;
const NAMES: Record<string, string> = { pavilion: 'Atrium', architecture: 'Architecture', art: 'Art', vision: 'Concepts', installation: 'The Architecture of Air' };
function setPlace(r: Room) {
  if (r === here0 && compass.dataset.at === r) return;
  here0 = r;
  compass.dataset.at = r;
  here.textContent = NAMES[r] ?? '';
  for (const b of compass.querySelectorAll<HTMLButtonElement>('button[data-go]')) b.setAttribute('aria-current', String(b.dataset.go === r));
  const h = r === 'pavilion' ? '#pavilion' : r === 'vision' ? '#concepts' : `#${r}`;
  if (location.hash !== h && !project && !sheetOpen && phase === 'museum') history.replaceState(null, '', h);
  document.body.dataset.place = r;
  audio.room(r);
  hint();
  // the pictures of the galleries near: this one and the atrium's neighbours; far ones are freed
  for (const rr of roomsFor(r)) loadWalls(rr);
  if (r === 'pavilion') { loadWalls('architecture'); loadWalls('art'); loadWalls('vision'); }
  else for (const rr of ['architecture', 'art', 'vision']) if (!roomsFor(r).includes(rr) && phone) releaseWalls(rr);
}

function hint() {
  const el = $('hint');
  if (!HUD) return;
  const touch = matchMedia('(pointer: coarse)').matches;
  el.textContent = touch ? 'Drag to look · tap the floor to walk there · tap a work to stand before it'
    : 'Drag to look · click the floor to walk there, or use the arrow keys · click a work to stand before it';
  el.hidden = false;
  clearTimeout(hintT);
  hintT = window.setTimeout(() => { el.hidden = true; }, 9000);
}
let hintT = 0;

// signage and the floating exhibition labels follow the camera
const signEls = [...document.querySelectorAll<HTMLElement>('[data-sign]')];
let SIGN_AT: Record<string, number[]> = {};
const labelsEl = $('labels');
const labelEls = new Map<string, HTMLElement>();
const v3 = new THREE.Vector3();
function placeOverlays() {
  const inAtrium = here0 === 'pavilion' && !project && phase === 'museum';
  for (const el of signEls) {
    const p = SIGN_AT[el.dataset.sign!];
    if (!p) continue;
    const v = v3.copy(b2t(p)).project(camera);
    el.style.transform = `translate(${(v.x * 0.5 + 0.5) * W}px, ${(0.5 - v.y * 0.5) * H}px) translate(-50%, -100%)`;
    el.classList.toggle('on', HUD && inAtrium && !walker.walking && v.z < 1 && Math.abs(v.x) < 1.05);
  }
  for (const [id, el] of labelEls) {
    const show = HUD && !project && phase === 'museum' && (hoverId === id || (focusId === id && (!hoverId || hoverId === id))) && !(walker.walking && focusId !== id);
    if (!show) { el.classList.remove('on'); continue; }
    // beside the frame, on whichever side has room; never over the work
    const corners = id === AIR_ID ? airCorners() : isModel(id) ? models.corners(id, (p) => b2t(p)) : pictures.items.get(id)!.def.outer.map((c) => b2t(c));
    const o = corners.map((c) => v3.copy(c).project(camera).clone());
    if (o.some((p) => p.z > 1)) { el.classList.remove('on'); continue; }
    const xs = o.map((p) => (p.x * 0.5 + 0.5) * W), ys = o.map((p) => (0.5 - p.y * 0.5) * H);
    const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
    const lw = el.offsetWidth || 260, lh = el.offsetHeight || 120;
    if (id === AIR_ID) {
      // the installation fills the view: its label hangs below the form, never over it
      const [cx, cy, cz] = [SC.x, SC.y, SC.z], [hx, hy, hz] = SC_HALF;
      const low = [[-0.5, -0.5], [0.5, -0.5], [0.5, 0.5], [-0.5, 0.5], [0, 0]].map(([a, b]) => v3.copy(b2t([cx + a * hx, cy + b * hy, cz - hz - 0.35])).project(camera))
        .filter((q) => q.z < 1 && Math.abs(q.x) < 1.2).map((q) => (0.5 - q.y * 0.5) * H);
      const yb = low.length ? Math.max(...low) : H * 0.55;
      const ya = THREE.MathUtils.clamp(yb + 16, 70, H - lh - 122);
      el.style.transform = `translate(${(W / 2 - lw / 2).toFixed(1)}px, ${ya.toFixed(1)}px)`;
      el.classList.add('on');
      el.classList.toggle('focused', focusId === id);
      continue;
    }
    const right = x1 + 22 + lw < W - 12, left = x0 - 22 - lw > 12;
    const x = right ? x1 + 22 : left ? x0 - 22 - lw : Math.min(W - lw - 12, Math.max(12, x1 - lw));
    const y = right || left ? THREE.MathUtils.clamp((y0 + y1) / 2 - lh / 2, 70, H - lh - 122) : Math.min(H - lh - 122, y1 + 18);
    el.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)`;
    el.classList.add('on');
    el.classList.toggle('focused', focusId === id);
  }
}

const airCorners = () => { const [cx, cy, cz] = [SC.x, SC.y, SC.z], [hx, hy, hz] = SC_HALF; const out: THREE.Vector3[] = [];
  for (const sx of [-1, 1]) for (const sy of [-1, 1]) for (const sz of [-1, 1]) out.push(b2t([cx + sx * hx * 0.6, cy + sy * hy * 0.6, cz + sz * hz])); return out; };

// ------------------------------------------------------------------------------------------------ input

let hoverId: string | undefined, focusId: string | undefined, focusReach = 8;
const ray = new THREE.Raycaster();
/** the work under the pointer, if it is the nearest thing there (not seen through a wall) */
function frameAt(x: number, y: number) {
  ray.setFromCamera(new THREE.Vector2((x / W) * 2 - 1, 1 - (y / H) * 2), camera);
  // (1 January 2027) the biography plaque at the entrance
  if (entrance) { const ph = ray.intersectObject(entrance.plaque, false)[0]; if (ph && ph.distance < 22) return BIO_ID; }
  { const mh = models.pick(ray); if (mh && mh.distance < 26 && here0 === 'architecture') return mh.id; }
  const hit = ray.intersectObjects([...pictures.items.values()].map((it) => it.mesh))[0];
  if (!hit || hit.distance > 32) {
    // the suspended installation: chosen through the volume it occupies
    const sh = sculpture && ray.intersectObject(sculpture.proxy)[0];
    if (sh && sh.distance < 48 && sightClear(camera.position, sh.point.clone().lerp(camera.position, 0.02))) return AIR_ID;
    return undefined;
  }
  // a wall between the eye and the frame: the walker's floor probe stops at walls; compare distances
  const id = [...pictures.items.entries()].find(([, it]) => it.mesh === hit.object)?.[0];
  if (!id) return undefined;
  const f = pictures.items.get(id)!.def;
  const toEye = b2t(f.centre).sub(camera.position);
  if (toEye.dot(b2t(f.normal).sub(b2t([0, 0, 0]))) > 0) return undefined;              // seen from behind
  if (!sightClear(camera.position, hit.point)) return undefined;
  return id;
}
/** nothing solid between two points, judged on the collision grid below 2.4 m */
function sightClear(a: THREE.Vector3, b: THREE.Vector3) {
  const d = b.clone().sub(a), L = d.length();
  for (let s = 0.3; s < L - 0.25; s += 0.12) {
    const p = a.clone().addScaledVector(d, s / L);
    // the grid knows where things stand, not how tall they are: between 1.15 and 2.4 m only walls and glass remain
    // (tables, benches and plinths stay below; a line of sight from the eye to a hung work is above them)
    if (p.y > 1.15 && p.y < 2.4 && world.grid.clearance(p.x, p.z) === 0 && world.grid.floor(p.x, p.z) === 0) return false;
    // (1 January 2027) the upper level's slab, stair and bridge deck: solid from their soffit to their floor
    const hu = world.grid.h(p.x, p.z, 1);
    if (!Number.isNaN(hu) && p.y > hu - 0.42 && p.y < hu + 0.02) return false;
  }
  return true;
}

const keys = new Set<string>();
function updateKeys() {
  const f = (keys.has('ArrowUp') || keys.has('w') ? 1 : 0) - (keys.has('ArrowDown') || keys.has('s') ? 1 : 0);
  const s = (keys.has('d') ? 1 : 0) - (keys.has('a') ? 1 : 0);
  const t = (keys.has('ArrowRight') ? 1 : 0) - (keys.has('ArrowLeft') ? 1 : 0);
  walker.input.f = f; walker.input.s = s; walker.input.t = t;
  walker.input.run = keys.has('Shift');
  if (f || s) { walker.stop(); focusId = undefined; }
}

let wheelT = 0;
// the scroll tour: the route, where the body is along it (tourS) and where the wheel has asked it to be (tourT)
let tour: Tour | undefined, touring = false, tourS = 0, tourT = 0;
let tourHold: number | undefined, tourHoldAcc = 0;          // the stop the body rests at, and the scroll since arriving
let tourJoin: THREE.Vector3 | undefined;
let tourJoinS = 0;                       // the route point being joined (held until the visitor is on it)
function leaveTour() { if (touring) { touring = false; walker.tracking = false; tourJoin = undefined; tourHold = undefined; } lookOff.yaw = lookOff.pitch = 0; }
// (1 January 2027) the visitor's own look while on the scroll route: added to the route's gaze, so dragging turns the view
// anywhere on screen at any time (the route used to take the gaze back every frame, so a drag did nothing after a scroll)
const lookOff = { yaw: 0, pitch: 0 };
addEventListener('wheel', (e) => {
  if (sheetOpen || phase !== 'museum') return;
  if (project && (e.target as Element | null)?.closest?.('#info')) return;      // let the text scroll
  e.preventDefault();
  if (project) return;
  // sideways (a trackpad's two-finger swipe): look around; vertical: (3 January 2027) no longer walks (the floor's
  // circles do that): it draws the view in or out, as a panorama viewer does
  if (Math.abs(e.deltaX) > Math.abs(e.deltaY)) { walker.viewT.yaw += e.deltaX * 0.0022; return; }
  const dy = e.deltaMode === 1 ? e.deltaY * 18 : e.deltaMode === 2 ? e.deltaY * 400 : e.deltaY;
  walker.viewT.vfov = THREE.MathUtils.clamp(walker.viewT.vfov * Math.exp(THREE.MathUtils.clamp(dy, -200, 200) * 0.0011), 34, 78);
}, { passive: false });
/** the museum's route, moved by a scroll (or, in the installation chamber on a touch screen, by a swipe) */
function routeScroll(dy: number) {
  const now = performance.now();
  if (!tour?.ready) { if (now - wheelT > 60) { wheelT = now; stepAlong(dy > 0 ? 1.6 : -1.6); } return; }
  if (!touring) {
    // join the route at its nearest point in plain sight; the first moments glide onto it
    const n = tour.nearest(walker.pos.x, walker.pos.z, walker.view.yaw, walker.lv);
    if (!n) { if (now - wheelT > 60) { wheelT = now; stepAlong(dy > 0 ? 1.6 : -1.6); } return; }
    touring = true; tourS = tourT = tourJoinS = n.s; tourJoin = walker.pos.clone();
    walker.stop();
  }
  wheelT = now;
  const step = THREE.MathUtils.clamp(dy, -260, 260);
  // held before a work: a little more scrolling (about one and a half notches) is needed to walk on, so a steady
  // scroll still stops at every work
  if (tourHold !== undefined) {
    tourHoldAcc += step;
    if (Math.abs(tourHoldAcc) < 100) return;
    tourHold = undefined;
  }
  tourT += step * 0.02;                                         // a wheel notch (100) is about 2 m of the route (was 1.25)
  // never run more than a few metres ahead of the body, and never past the next stop in the direction of travel
  tourT = THREE.MathUtils.clamp(tourT, tourS - 6, tourS + 6);
  const nx = tour.next(tourS, Math.sign(step));
  tourT = step > 0 ? Math.min(tourT, nx) : Math.max(tourT, nx);
}
/** (3 January 2027) walk to a destination circle, keeping the gaze free (the walk turns along the way, then the visitor
 *  looks where they like) */
function goDest(i: number) {
  const d = dests!.dests[i];
  focusId = undefined;
  walker.goTo(d.x, d.z, { lv: d.lv });
}
/** a few steps along the gaze (or back), stopping short of anything in the way */
function stepAlong(d: number) {
  focusId = undefined;
  const fw = new THREE.Vector3(Math.sin(walker.view.yaw), 0, -Math.cos(walker.view.yaw));
  let best: { x: number; z: number } | null = null;
  const base = walker.walking ? null : walker.pos;
  const from = base ?? walker.pos;
  let lv = walker.lv, y = world.grid.floorAt(from.x, from.z, lv);
  for (let k = 1; k <= 8; k++) {
    const p = from.clone().addScaledVector(fw, (d * k) / 8);
    const L = world.grid.step(p.x, p.z, lv, y, RADIUS + 0.02);
    if (L < 0) break;
    lv = L; y = world.grid.floorAt(p.x, p.z, lv);
    best = { x: p.x, z: p.z };
  }
  if (best) walker.goTo(best.x, best.z, { cruise: 2.4, lv, face: d < 0 ? { yaw: walker.view.yaw, pitch: walker.view.pitch } : undefined });
}

// drag to look around (mouse, pen, touch); a tap or click walks or chooses a work; a quick vertical swipe steps
let drag: { x: number; y: number; t: number; x0: number; y0: number; id: number; moved: boolean } | undefined;
canvas.addEventListener('pointerdown', (e) => {
  if (phase !== 'museum' || project || sheetOpen) return;
  // the gesture is timed by the events' own timestamps (when the finger moved), not by when the handler ran: on a busy
  // phone the handlers can run late, and a quick swipe would be taken for a slow drag (1 January 2027)
  drag = { x: e.clientX, y: e.clientY, x0: e.clientX, y0: e.clientY, t: e.timeStamp || performance.now(), id: e.pointerId, moved: false };
  canvas.setPointerCapture(e.pointerId);
});
canvas.addEventListener('pointermove', (e) => {
  if (!drag || e.pointerId !== drag.id) return;
  const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
  if (!drag.moved && Math.hypot(e.clientX - drag.x0, e.clientY - drag.y0) > 7) { drag.moved = true; canvas.classList.add('looking'); walker.dragging = true; }
  if (drag.moved) {
    const k = THREE.MathUtils.degToRad(walker.view.vfov) / H;          // the room follows the hand, one to one
    walker.viewT.yaw -= dx * k * 1.05;
    walker.viewT.pitch = THREE.MathUtils.clamp(walker.viewT.pitch + dy * k * 0.9, -PITCH, PITCH);
    if (touring) { lookOff.yaw -= dx * k * 1.05; lookOff.pitch = THREE.MathUtils.clamp(lookOff.pitch + dy * k * 0.9, -PITCH * 1.6, PITCH * 1.6); }
    // the hand's speed, smoothed, for the glide after release
    const now = performance.now(), ddt = Math.max(1, now - lookV.t) / 1000;
    lookV.yaw = lookV.yaw * 0.6 + (-dx * k * 1.05 / ddt) * 0.4; lookV.pitch = lookV.pitch * 0.6 + (dy * k * 0.9 / ddt) * 0.4; lookV.t = now;
  }
  drag.x = e.clientX; drag.y = e.clientY;
});
const endDrag = (e: PointerEvent) => {
  if (!drag || e.pointerId !== drag.id) return;
  const d = drag;
  drag = undefined;
  walker.dragging = false;
  canvas.classList.remove('looking');
  const dt = (e.timeStamp || performance.now()) - d.t, dx = e.clientX - d.x0, dy = e.clientY - d.y0;
  lastSwipe = { dt, dx, dy, type: e.pointerType };
  // (3 January 2027) a swipe only looks: moving is done with the circles on the floor
  void dx; void dy; void dt;
  if (!d.moved) select(e.clientX, e.clientY);
  // (31 December 2026) a look released in motion glides on and settles, as a turning head does, instead of stopping dead
  else if (performance.now() - lookV.t < 90) lookV.on = true;
};
const lookV = { yaw: 0, pitch: 0, t: 0, on: false };
let lastSwipe: { dt: number; dx: number; dy: number; type: string } | undefined;
function lookGlide(dt: number) {
  if (!lookV.on) return;
  if (drag || walker.walking) { lookV.on = false; return; }
  const k = Math.exp(-dt * 4.2);
  lookV.yaw = THREE.MathUtils.clamp(lookV.yaw, -3, 3) * k; lookV.pitch = THREE.MathUtils.clamp(lookV.pitch, -2, 2) * k;
  if (touring) { lookOff.yaw += lookV.yaw * dt; lookOff.pitch = THREE.MathUtils.clamp(lookOff.pitch + lookV.pitch * dt, -PITCH * 1.6, PITCH * 1.6); }
  else {
    walker.viewT.yaw += lookV.yaw * dt;
    walker.viewT.pitch = THREE.MathUtils.clamp(walker.viewT.pitch + lookV.pitch * dt, -PITCH, PITCH);
  }
  if (Math.abs(lookV.yaw) + Math.abs(lookV.pitch) < 0.01) lookV.on = false;
}
canvas.addEventListener('pointerup', endDrag);
canvas.addEventListener('pointercancel', (e) => { if (drag?.id === e.pointerId) { drag = undefined; walker.dragging = false; canvas.classList.remove('looking'); } });

addEventListener('keydown', (e) => {
  if ((e.target as Element | null)?.closest?.('input,textarea')) return;
  if (e.key === 'Escape') {
    if (readingOpen) closeReading();
    else if (sheetOpen) closeSheet(); else if (project) closeProject(); else if (focusId) { focusId = undefined; walker.viewT.pitch = 0; walker.viewT.vfov = walker.baseVfov; }
    return;
  }
  if (sheetOpen || phase !== 'museum') return;
  if (project) {
    if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') { e.preventDefault(); stepImage(e.key === 'ArrowLeft' ? -1 : 1); }
    return;
  }
  if ((e.target as Element | null)?.closest?.('#info')) return;
  const k = e.key.length === 1 ? e.key.toLowerCase() : e.key;
  if (['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'w', 'a', 's', 'd', 'Shift'].includes(k)) { e.preventDefault(); keys.add(k); updateKeys(); if (k !== 'Shift') leaveTour(); }
  if (e.key === 'Enter' && focusId && document.activeElement === document.body) openItem(focusId);
  if (k === 'l' && !e.metaKey && !e.ctrlKey) setLightMode(lightMode ? 0 : 1);
});
addEventListener('keyup', (e) => { const k = e.key.length === 1 ? e.key.toLowerCase() : e.key; if (keys.delete(k)) updateKeys(); });
addEventListener('blur', () => { keys.clear(); if (walker) updateKeys(); });

addEventListener('pointermove', (e) => {
  if (phase !== 'museum' || project || drag || e.pointerType === 'touch') return;
  // (3 January 2027) a destination circle under the pointer brightens
  if (dests) {
    ray.setFromCamera(new THREE.Vector2((e.clientX / W) * 2 - 1, 1 - (e.clientY / H) * 2), camera);
    const di = dests.pick(ray.ray);
    dests.setHover(di);
    if (di >= 0) { canvas.style.cursor = 'pointer'; return; }
  }
  const id = frameAt(e.clientX, e.clientY);
  if (id !== hoverId) {
    const was = hoverId && hoverId !== BIO_ID ? pictures.items.get(hoverId) : undefined;
    if (was && hoverId !== focusId) was.target = 0;
    hoverId = id;
    const now = id ? pictures.items.get(id) : undefined;
    if (now) now.target = 1;                                 // the work lifts a little in the light
  }
  canvas.style.cursor = id ? 'pointer' : 'crosshair';
});
/** a click or tap: on a work, stand before it (and on the work already before you, open it); elsewhere, walk there */
// the biography in a larger reading view (1 January 2027): the plaque's text, set as on the stone, at a size to read
let readingOpen = false;
const readingEl = document.createElement('div');
readingEl.id = 'reading';
readingEl.hidden = true;
readingEl.setAttribute('role', 'dialog');
readingEl.setAttribute('aria-modal', 'true');
readingEl.setAttribute('aria-labelledby', 'reading-title');
document.body.appendChild(readingEl);
function openReading(kind: 'bio' | 'air' = 'bio') {
  if (kind === 'air') {
    // (2 January 2027) the installation's curatorial text, in a quieter reading view of its own
    readingEl.innerHTML = `<div class="r-stone r-air"><button class="r-close" type="button" aria-label="Close">Close</button>
    <p class="r-kick">${esc(SYNAPTIC.subtitle)}</p><h2 id="reading-title">${esc(SYNAPTIC.title)}</h2><p>${esc(SYNAPTIC.text)}</p></div>`;
  } else {
    if (!content?.about) return;
    readingEl.innerHTML = `<div class="r-stone"><button class="r-close" type="button" aria-label="Close">Close</button>
    <h2 id="reading-title">${esc(content.about.title)}</h2>${content.about.body.map((b) => `<p>${esc(b)}</p>`).join('')}</div>`;
  }
  (readingEl.querySelector('.r-close') as HTMLButtonElement).onclick = closeReading;
  readingEl.onclick = (e) => { if (e.target === readingEl) closeReading(); };
  readingEl.hidden = false;
  readingOpen = true;
  requestAnimationFrame(() => readingEl.classList.add('on'));
  (readingEl.querySelector('.r-close') as HTMLButtonElement).focus({ preventScroll: true });
}
function closeReading() {
  readingEl.classList.remove('on');
  readingOpen = false;
  setTimeout(() => { if (!readingOpen) readingEl.hidden = true; }, 500);
}
function select(x: number, y: number) {
  if (phase !== 'museum' || project || readingOpen) return;
  leaveTour();
  // (3 January 2027) a destination circle: walk to it
  if (dests) {
    ray.setFromCamera(new THREE.Vector2((x / W) * 2 - 1, 1 - (y / H) * 2), camera);
    const di = dests.pick(ray.ray);
    if (di >= 0) { goDest(di); return; }
  }
  const id = frameAt(x, y);
  // the installation: chosen once, the visitor is brought to it (and moves around it); chosen again, its text opens
  if (id === AIR_ID) { if (focusId === AIR_ID) openReading('air'); else focusAir(); return; }
  if (id === BIO_ID) { openReading(); return; }
  if (isModel(id)) {
    const d = models.get(id!)!, pr = content.projects.find((q) => q.id === d.project);
    if (focusId === id && !walker.walking && pr) { openItem(pr.frame); return; }
    { const f = focusId ? pictures.items.get(focusId) : undefined; if (f) f.target = 0; }
    focusId = id;
    // the visitor is brought to the model's corner, a little off its axis, looking down across it
    const c = b2t(d.c), st = b2t([d.c[0] + d.half[0] + 1.25, d.c[1] - d.half[1] - 1.2, 0]);
    const a = anglesOf(c.clone().sub(new THREE.Vector3(st.x, 1.65, st.z)));
    walker.goTo(st.x, st.z, { lv: 0, face: { yaw: a.yaw, pitch: THREE.MathUtils.clamp(a.pitch, -0.45, 0.1), vfov: 56 } });
    return;
  }
  if (id) { if (id === focusId && !walker.walking) openItem(id); else focusFrame(id); return; }
  ray.setFromCamera(new THREE.Vector2((x / W) * 2 - 1, 1 - (y / H) * 2), camera);
  // (1 January 2027) the first solid surface along the ray bounds the search for a floor (a wall above head height, the
  // mezzanine's soffit seen from below); glass lets it through, to the garden beyond the gallery's glazing
  const hit = world.raycastSolid(ray.ray);
  const p = walker.pick(ray.ray, hit ? hit.distance + 0.3 : 70);
  // (3 January 2027) the floor clicked: go to the destination nearest that point
  if (p && dests) { const di = dests.nearest(p.x, p.z, p.lv); if (di >= 0) { goDest(di); return; } }
  if (p) {
    if (focusId) { const f = pictures.items.get(focusId); if (f) f.target = 0; focusId = undefined; }
    walker.baseVfov = 56;
    walker.viewT.vfov = 56;
    walker.goTo(p.x, p.z, { lv: p.lv });
    marker(p);
  }
}
/** a brief ring on the floor where a click sends the visitor */
const markEl = document.createElement('div');
markEl.className = 'walk-mark';
document.body.appendChild(markEl);
let markAt: THREE.Vector3 | undefined, markT = 0;
function marker(p: THREE.Vector3) { markAt = p.clone(); markT = performance.now(); }
function placeMarker() {
  if (!markAt) return;
  const age = (performance.now() - markT) / 1000;
  if (age > 1.2) { markEl.style.opacity = '0'; markAt = undefined; return; }
  const v = v3.copy(markAt).project(camera);
  markEl.style.transform = `translate(${(v.x * 0.5 + 0.5) * W}px, ${(0.5 - v.y * 0.5) * H}px) translate(-50%, -50%) scale(${1 + age * 0.6}, ${0.42 + age * 0.25})`;
  markEl.style.opacity = String(Math.max(0, 0.7 * (1 - age / 1.2)));
}

for (const b of compass.querySelectorAll<HTMLButtonElement>('button[data-go]')) b.onclick = () => jumpTo(b.dataset.go as Room);
$('light').onclick = () => setLightMode(lightMode ? 0 : 1);
for (const s of signEls) { s.onclick = () => travel(s.dataset.sign as Room); }

/** the installation: walk to the viewing circle on the side the visitor is on, facing it (scrolling then goes round) */
function focusAir() {
  { const f = focusId ? pictures.items.get(focusId) : undefined; if (f) f.target = 0; }
  focusId = AIR_ID;
  const c = b2t([SC.x, SC.y, SC.z]);
  if (walker.lv === 1 && world.roomAt(walker.pos.x, walker.pos.z) === 'drum') {
    // on the balcony: turn to it, where one stands
    const a = anglesOf(c.clone().sub(walker.pos));
    walker.viewT.yaw = walker.view.yaw + Math.atan2(Math.sin(a.yaw - walker.view.yaw), Math.cos(a.yaw - walker.view.yaw));
    walker.viewT.pitch = THREE.MathUtils.clamp(a.pitch, -0.6, 0.5);
    return;
  }
  const from = Math.atan2(walker.pos.z - c.z, walker.pos.x - c.x);
  const p = new THREE.Vector3(c.x + 4.9 * Math.cos(from), 1.65, c.z + 4.9 * Math.sin(from));
  const a = anglesOf(c.clone().sub(p));
  walker.goTo(p.x, p.z, { lv: 0, face: { yaw: a.yaw, pitch: THREE.MathUtils.clamp(a.pitch, -0.2, 0.6), vfov: 62 } });
}
/** bring a work into focus: walk to stand before it at eye level, far enough for the whole frame to fill the view */
function focusFrame(id: string): Promise<void> {
  const it = pictures.items.get(id);
  if (!it) return Promise.resolve();
  loadWalls(it.def.room);
  const o = it.def.outer;
  const fh = Math.abs(o[2][2] - o[1][2]), fw = b2t(o[0]).distanceTo(b2t(o[1]));
  const c = b2t(it.def.centre), n = b2t(it.def.normal).sub(b2t([0, 0, 0]));
  // on a portrait screen the work keeps to the upper part of the view, leaving room below it for its label
  const st = walker.standFor(c, n, fw, fh, W / H < 1 ? (W / H) * 0.72 : W / H);
  { const f = focusId && focusId !== id ? pictures.items.get(focusId) : undefined; if (f) f.target = 0; }
  focusId = id;
  focusReach = (st ? Math.hypot(st.x - c.x, st.z - c.z) : 4) + 4;     // its viewing distance, and a few steps more
  it.target = 1;
  if (!st) return Promise.resolve();
  if (W / H < 1) st.face.pitch -= 0.07;              // and sits a little high, the label beneath it
  // far away (another room, or more than about 28 m): the view fades to the work instead of a long walk
  const far = Math.hypot(st.x - walker.pos.x, st.z - walker.pos.z) > 28 || world.roomAt(st.x, st.z) !== world.roomAt(walker.pos.x, walker.pos.z);
  if (far) return fadeJump(st.x, st.z, { ...st.face, vfov: 56 }, st.lv);
  return new Promise<void>((res) => {
    const ok = walker.goTo(st.x, st.z, { lv: st.lv, face: { ...st.face, vfov: 56 }, onArrive: () => res() });
    if (!ok) { walker.viewT.yaw = walker.view.yaw + wrap(st.face.yaw - walker.view.yaw); walker.viewT.pitch = st.face.pitch; res(); }
  });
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
        releaseAfterUpload(sketch);                      // the wall's copy lives on the GPU only (remade if the context is lost)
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
// (31 December 2026) a close asked for while a work is still opening, or while it turns to its next image, used to be
// dropped: the work stayed open and the visitor's next choice was ignored. It is now kept and done the moment the
// transition ends
let pendingClose = false;
const closeProject = () => { if (busy && project) { pendingClose = true; return Promise.resolve(); } pendingClose = false; return closeProjectInner().catch(recoverFromWork); };
const afterBusy = () => { if (pendingClose) { pendingClose = false; closeProject(); } };

/** what hangs in a frame (exhibits.json): a project with its study, a reserved project, an artwork, a house */
type Item = { kind: 'project'; p: Project } | { kind: 'reserved'; r: Reserved } | { kind: 'art'; a: ArtItem; n: number } | { kind: 'house'; h: HouseItem; n: number };
const itemAt = new Map<string, Item>();
let artItems: ArtItem[] = [], houseItems: HouseItem[] = [];
const ARCH_SLOTS: string[] = [];             // slots holding a project, in walking order

/** a sheet of paper with a project's name set on it, for a frame whose drawing is still to come */
/** a photograph of a completed building, mounted on the frame's paper at its own proportions, centred, with its credit
 *  set small beneath it as a museum credits a lent photograph */
/** of a project's own images, the one that best fills a frame of this shape goes on the wall (and opens first): the
 *  first, unless another fits the frame clearly better */
function wallImage(r: Reserved, aspect: number) {
  const ims = r.images!, loss = (a = aspect) => 1 - Math.min(a / aspect, aspect / a);
  let k = 0;
  ims.forEach((m, i) => { if (loss(m.aspect) < loss(ims[k].aspect) - 0.15) k = i; });
  if (k) ims.unshift(...ims.splice(k, 1));
  return ims[0];
}
async function photoCard(src: string, credit: string | undefined, aspect: number, fill = false, long = 1024) {
  const draw = () => photoCanvas(src, credit, aspect, fill, long);
  const t = new THREE.CanvasTexture(await draw());
  t.colorSpace = THREE.NoColorSpace; t.flipY = true; t.generateMipmaps = true; t.minFilter = THREE.LinearMipmapLinearFilter; t.anisotropy = 4;
  track(t, draw);
  releaseAfterUpload(t);
  return t;
}
/** the card itself: 1024 px on its long side (31 December 2026, was 1600: a frame is never seen larger on the wall, and
 *  the full image loads when the work is opened), 1400 for the 7 m end frame */
async function photoCanvas(src: string, credit: string | undefined, aspect: number, fill: boolean, long: number) {
  const r = await fetch(BASE + src);
  if (!r.ok) throw new Error(src);
  const bm = await createImageBitmap(await r.blob());
  const w = aspect >= 1 ? long : Math.round(long * aspect), h = aspect >= 1 ? Math.round(long / aspect) : long;
  const c = document.createElement('canvas'); c.width = w; c.height = h;
  const g = c.getContext('2d')!;
  g.fillStyle = '#f2f0ec'; g.fillRect(0, 0, w, h);
  const mx = fill ? Math.min(w, h) * 0.055 : w * 0.07, capH = credit ? Math.min(w, h) * 0.07 : 0;
  const s = Math.min((w - 2 * mx) / bm.width, (h - 2 * mx - capH) / bm.height);
  const iw = bm.width * s, ih = bm.height * s, ix = (w - iw) / 2, iy = (h - capH - ih) / 2;
  if (fill) {
    // the owner's own photograph fills the paper inside a narrow margin, cropped about its centre as a print is
    const aw = w - 2 * mx, ah = h - 2 * mx, k = Math.max(aw / bm.width, ah / bm.height);
    const sw = aw / k, sh = ah / k;
    g.drawImage(bm, (bm.width - sw) / 2, (bm.height - sh) / 2, sw, sh, mx, mx, aw, ah);
  } else g.drawImage(bm, ix, iy, iw, ih);
  bm.close();
  g.fillStyle = '#7a766f'; g.textAlign = 'center';
  g.font = `300 ${Math.max(11, Math.min(w, h) * 0.017)}px Jost, sans-serif`;
  if (credit) g.fillText(credit, w / 2, iy + ih + capH * 0.62);
  return c;
}

function titleCard(name: string, location: string, aspect: number) {
  const t = new THREE.CanvasTexture(titleCanvas(name, location, aspect));
  t.colorSpace = THREE.NoColorSpace; t.flipY = true; t.generateMipmaps = true; t.minFilter = THREE.LinearMipmapLinearFilter; t.anisotropy = 4;
  track(t, async () => titleCanvas(name, location, aspect));
  releaseAfterUpload(t);
  return t;
}
function titleCanvas(name: string, location: string, aspect: number) {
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
  g.fillText(sp('Image pending'), w / 2, h - size * 0.9);
  return c;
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
  if (hoverId) { const hv = pictures.items.get(hoverId); if (hv) hv.target = 0; hoverId = undefined; }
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
    const src = item.kind === 'art' ? item.a.src : item.kind === 'house' ? item.h.src : item.kind === 'reserved' && item.r.images?.length ? item.r.images[0].src : undefined;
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
  afterBusy();
}

const facts = (pairs: [string, string][]) => pairs.length ? `<dl class="i-facts">${pairs.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join('')}</dl>` : '';
function fillInfo(item: Item) {
  if (item.kind === 'project') {
    const p = item.p;
    const i = ARCH_SLOTS.indexOf(p.frame);
    const thumbs = [{ src: p.photo, caption: p.photo_caption, kind: 'photo' as const }, ...p.more]
      .map((m, k) => `<button class="i-thumb${k === 0 ? ' on' : ''}" data-img="${k}" aria-label="${esc(m.caption)}"><img src="${BASE + (m.src.startsWith('private/projects/') ? m.src.replace(/\.jpg$/, '_t.jpg') : m.src)}" alt="" loading="lazy" /></button>`).join('');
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
      <p class="i-src">Facts: the owner's portfolio and project list. Images: the owner's portfolio and project files.</p>`;
    for (const b of infoBody.querySelectorAll<HTMLButtonElement>('[data-img]')) b.onclick = () => showImage(Number(b.dataset.img));
  } else if (item.kind === 'reserved' && item.r.images?.length) {
    const r = item.r, ims = r.images!;
    const thumbs = ims.map((m, k) => `<button class="i-thumb${k === 0 ? ' on' : ''}" data-img="${k}" aria-label="${esc(m.caption)}"><img src="${BASE + m.src.replace(/\.jpg$/, '_t.jpg')}" alt="" loading="lazy" /></button>`).join('');
    infoBody.innerHTML = `
      <p class="i-kicker">Architecture</p>
      <h2 id="info-title">${esc(r.name)}</h2>
      <p class="i-meta">${esc(r.location)}${r.type ? `<br />${esc(r.type)}` : ''}</p>
      <h3>Images</h3>${ims.length > 1 ? `<div class="i-thumbs">${thumbs}</div>` : ''}
      <p class="i-cap" id="i-cap">${esc(ims[0].caption)}</p>
      <p class="i-note">The architect's drawings and an account of their role on this project are still to be added.</p>
      <p class="i-src">Project name and location: the owner's project list. Images: the owner's project files.</p>`;
    for (const b of infoBody.querySelectorAll<HTMLButtonElement>('[data-img]')) b.onclick = () => showImage(Number(b.dataset.img));
  } else if (item.kind === 'reserved') {
    const r = item.r, ph = r.photo;
    infoBody.innerHTML = ph ? `
      <p class="i-kicker">Architecture · the completed building</p>
      <h2 id="info-title">${esc(r.name)}</h2>
      <p class="i-meta">${esc(r.location)}${r.type ? `<br />${esc(r.type)}` : ''}</p>
      <figure class="i-photo"><img src="${esc(BASE + ph.src)}" alt="${esc(ph.shows ?? r.name)}" loading="lazy" />
        <figcaption>${esc(ph.shows ?? '')}</figcaption></figure>
      <p class="i-note">A photograph of the completed building by ${esc(ph.author)}${ph.date ? `, ${esc(ph.date)}` : ''}, not the architect's own image${ph.adapted ? ` (${esc(ph.adapted)})` : ''}. The architect's drawings and an account of their role are being prepared.</p>
      <p class="i-credits">Photograph: ${esc(ph.author)} · <a href="${esc(ph.licence_url)}" target="_blank" rel="noopener">${esc(ph.licence)}</a> · <a href="${esc(ph.file_page)}" target="_blank" rel="noopener">Wikimedia Commons</a></p>
      <p class="i-src">Project name and location: the owner's project list.</p>` : `
      <p class="i-kicker">Architecture · image pending</p>
      <h2 id="info-title">${esc(r.name)}</h2>
      <p class="i-meta">${esc(r.location)}${r.type ? `<br />${esc(r.type)}` : ''}</p>
      <p>No image of this project is available yet: the architect's portfolio has none, and no openly licensed photograph that clearly shows it was found. Its drawings or photographs will hang here.</p>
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
      ${facts([['Medium', a.medium], ['Dimensions', a.dimensions ?? '']].filter(([, v]) => v) as [string, string][])}
      ${a.description ? `<p class="i-desc">${esc(a.description)}</p>` : ''}
      <p class="i-note">Original work by the architect.</p>`;
  } else {
    const h = item.h;
    infoBody.innerHTML = `
      <p class="i-kicker">Concepts · ${item.n} / ${houseItems.length}</p>
      <h2 id="info-title">${esc(h.title)}</h2>
      <p class="i-meta">${esc(h.location ?? '')}${h.area ? `<br />${esc(h.area)} · ${esc(h.type)}` : `<br />${esc(h.type)}`}</p>
      ${facts([['Phase', h.phase ?? ''], ['Status', h.status ?? '']].filter(([, v]) => v) as [string, string][])}
      ${h.description ? `<p class="i-desc">${esc(h.description)}</p>` : ''}
      <p class="i-note">A conceptual design study: the name, location and area are provisional; not a completed or commissioned residence.</p>`;
  }
}

// stage F: the further images and drawings of a project
async function showImage(k: number) {
  if (!project || busy) return;
  const it = project.item, hasStudy = it.kind === 'project';
  const all: More[] = it.kind === 'project' ? [{ src: it.p.photo, caption: it.p.photo_caption, kind: 'photo' }, ...it.p.more] : it.kind === 'reserved' && it.r.images ? it.r.images : [];
  if (all.length < 2) return;
  k = (k + all.length) % all.length;
  if (k === project.img) return;
  busy = true;
  for (const b of infoBody.querySelectorAll<HTMLElement>('[data-img]')) b.classList.toggle('on', Number(b.dataset.img) === k);
  $('i-cap').textContent = all[k].caption;
  await tw(0.3, (t) => { viewer.flat = hasStudy && project!.img === 0 ? 0 : 1 - t; viewerMat.uniforms.uShade.value = 0; if (hasStudy && project!.img === 0) viewerAlpha = 1 - t; });
  project.img = k;
  if (k === 0 && hasStudy) {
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
  afterBusy();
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
  project.flat?.dispose();          // the full-size image or the last of the further images
  project = undefined;
  document.body.classList.remove('in-project');
  busy = false;
  // the entry pushed when the work opened is taken off again (31 December 2026): left behind, it made the next Back (or a
  // trackpad's swipe) step to an older address and walk the visitor to another room, which looked like a reset
  if (isWork(location.hash)) { if ((history.state as { item?: string } | null)?.item) { ownHash = true; history.back(); } else history.replaceState(null, '', here0 === 'pavilion' ? '#pavilion' : `#${here0 === 'vision' ? 'concepts' : here0}`); }
  // the visitor stands before the work again, free to walk on
  walker.viewT.vfov = walker.baseVfov;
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
    html = `<h2 id="sheet-title">${esc(c.contact.title)}</h2><p>${esc(c.contact.body)}</p><p class="credits">Music: <i>The Line</i>, composed for this site. Piano samples: Salamander Grand Piano V3 by Alexander Holm, <a href="https://creativecommons.org/licenses/by/3.0/" target="_blank" rel="noopener">CC BY 3.0</a>.</p>`;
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
  if (!project && phase === 'museum') history.replaceState(null, '', here0 === 'pavilion' ? '#pavilion' : `#${here0 === 'vision' ? 'concepts' : here0}`);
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
    <h2>${esc(c.contact.title)}</h2><p>${esc(c.contact.body)}</p><p class="credits">Music: <i>The Line</i>, composed for this site. Piano samples: Salamander Grand Piano V3 by Alexander Holm, <a href="https://creativecommons.org/licenses/by/3.0/" target="_blank" rel="noopener">CC BY 3.0</a>.</p>`;
  t.hidden = false;
  document.body.classList.add('textmode');
}

// ------------------------------------------------------------------------------------------------ sound

class Audio {
  ctx?: AudioContext;
  on = false;
  private bufs = new Map<string, Promise<AudioBuffer | undefined>>();
  private master?: GainNode;
  private bus?: GainNode;
  private stems = new Map<string, { src: AudioBufferSourceNode; gain: GainNode }>();
  private intro?: { src: AudioBufferSourceNode; gain: GainNode };
  private scoreAt = -1;                           // the context's time at the score's (and the film's) zero
  private place = 'pavilion';
  // (2 January 2027) "The Line": one piano composition (museum/sound/score.json). The film's own track is replaced:
  // piano_film plays from the film's first frame, its release lands at 19.40 s as the drawing sweeps across the black,
  // and at 27.5 s the museum's three stems begin, phase-aligned, already at the place's mix, so the music never
  // restarts. Piano: Salamander Grand Piano V3 by Alexander Holm, CC BY 3.0.
  static LOOP_AT = 27.5;
  static STEMS = ['piano_main', 'piano_high', 'piano_air', 'garden_air'];
  static MIX: Record<string, Record<string, number>> = {
    pavilion: { piano_main: 1.0, piano_high: 1.0, piano_air: 1.0, garden_air: 0.0 },
    architecture: { piano_main: 1.0, piano_high: 0.35, piano_air: 0.9, garden_air: 0.0 },
    art: { piano_main: 0.8, piano_high: 0.6, piano_air: 0.9, garden_air: 0.22 },
    vision: { piano_main: 0.55, piano_high: 1.0, piano_air: 1.0, garden_air: 0.0 },
    installation: { piano_main: 0.0, piano_high: 0.85, piano_air: 1.1, garden_air: 0.0 },
    garden: { piano_main: 0.45, piano_high: 0.5, piano_air: 0.6, garden_air: 1.0 },
  };
  private ext = document.createElement('audio').canPlayType('audio/ogg; codecs="vorbis"') ? 'ogg' : 'mp3';
  /** the context exists (suspended until a gesture) so the score can be fetched and decoded while the threshold shows */
  preload() {
    if (!this.ctx) { try { this.ctx = new AudioContext(); } catch { return; } this.wire(); }
    for (const n of ['piano_film', ...Audio.STEMS, 'ui_open_v5', 'ui_close_v5']) this.buf(n);
  }
  private wire() {
    this.master = this.ctx!.createGain();
    this.master.gain.value = this.on ? 1 : 0;
    this.master.connect(this.ctx!.destination);
    this.bus = this.ctx!.createGain();
    this.bus.connect(this.master);
  }
  init() {
    if (!this.ctx) this.preload();
    this.ctx?.resume();
  }
  private buf(n: string) {
    let b = this.bufs.get(n);
    if (!b) {
      const get = async (f: string) => this.ctx!.decodeAudioData(await (await fetch(BASE + 'sound/' + f)).arrayBuffer());
      b = get(`${n}.${this.ext}`).catch(() => get(`${n}.${this.ext === 'ogg' ? 'mp3' : 'ogg'}`)).catch(() => undefined);
      this.bufs.set(n, b);
    }
    return b;
  }
  set(on: boolean) {
    this.on = on;
    if (on) this.init();
    if (this.master && this.ctx) this.master.gain.setTargetAtTime(on ? 1 : 0, this.ctx.currentTime, 0.25);
    for (const id of ['sound', 'filmsound']) {
      const b = $(id);
      b.setAttribute('aria-pressed', String(on));
      b.textContent = on ? 'Sound on' : 'Sound off';
    }
    // the film's own soundtrack is replaced by the score: the video stays muted
    $<HTMLVideoElement>('filmv').muted = true;
    if (on && phase === 'museum' && !this.stems.size && this.scoreAt < 0) this.startMuseum(0);
  }
  /** the film starts (at its first frame): the score starts with it, on the context's clock; the stems are scheduled */
  async startFilm(v: HTMLVideoElement) {
    this.init();
    if (!this.ctx || this.intro) return;
    const b = await this.buf('piano_film');
    if (!b || !this.ctx || this.intro || v.paused && v.currentTime > 0.5) return;
    const off = Math.min(Math.max(0, v.currentTime), b.duration - 0.05);
    const now = this.ctx.currentTime + 0.03;
    const gain = this.ctx.createGain(); gain.gain.value = 1;
    const src = this.ctx.createBufferSource(); src.buffer = b;
    src.connect(gain).connect(this.bus!);
    src.start(now, off);
    this.intro = { src, gain };
    this.scoreAt = now - off;
    this.startMuseum(this.scoreAt + Audio.LOOP_AT, true);
  }
  debug() { return { on: this.on, state: this.ctx?.state, score: +this.scoreTime().toFixed(2), intro: !!this.intro, stems: [...this.stems.keys()], place: this.place, ext: this.ext,
    gains: Object.fromEntries([...this.stems].map(([k, v]) => [k, +v.gain.gain.value.toFixed(2)])) }; }
  /** where the score is now (seconds from the film's zero), for keeping the picture on the music's clock */
  scoreTime() { return this.ctx && this.scoreAt >= 0 ? this.ctx.currentTime - this.scoreAt : -1; }
  /** the hand-over: the score simply continues (nothing restarts); without a score (it failed to load) the stems rise */
  handover() {
    if (!this.ctx || this.scoreAt >= 0 || this.stems.size) return;
    this.startMuseum(0);
  }
  /** the museum's stems: started together (phase-aligned) at a given context time, each looping, mixed by place.
   *  From the score: already at the place's mix, no fade; otherwise rising over 2.5 s */
  async startMuseum(at: number, fromScore = false) {
    if (!this.ctx || this.stems.size) return;
    const bufs = await Promise.all(Audio.STEMS.map((n) => this.buf(n)));
    if (this.stems.size || !this.ctx) return;
    const t = Math.max(at || 0, this.ctx.currentTime + 0.05);
    // a late start (the stems decoded after the score's loop point): join them at the loop's own position
    const late = fromScore ? Math.max(0, this.ctx.currentTime + 0.05 - at) : 0;
    const m = Audio.MIX[this.place] ?? Audio.MIX.pavilion;
    Audio.STEMS.forEach((n, i) => {
      const b = bufs[i];
      if (!b) return;
      const gain = this.ctx!.createGain();
      gain.gain.value = fromScore ? (m[n] ?? 0) : 0;
      const src = this.ctx!.createBufferSource(); src.buffer = b; src.loop = true;
      src.connect(gain).connect(this.bus ?? this.master!);
      src.start(t, late % b.duration);
      this.stems.set(n, { src, gain });
    });
    if (!fromScore) this.mix(t, 2.5);
  }
  private mix(when: number, tc: number) {
    const m = Audio.MIX[this.place] ?? Audio.MIX.pavilion;
    for (const [n, st] of this.stems) st.gain.gain.setTargetAtTime(m[n] ?? 0, when, tc);
  }
  room(r: string) {
    this.place = r;
    if (this.ctx && this.stems.size) this.mix(this.ctx.currentTime, 1.8);
  }
  startLoop(at: number) { return this.startMuseum(at); }
  /** the opening skipped: the score bows out over a few seconds and the museum's sound begins now */
  skipIntro() {
    if (!this.ctx) return;
    const now = this.ctx.currentTime;
    if (this.intro) { this.intro.gain.gain.cancelScheduledValues(now); this.intro.gain.gain.setTargetAtTime(0, now, 0.35); this.intro.src.stop(now + 3); this.intro = undefined; }
    // the score skipped before its loop point: its scheduled stems go, and begin again now from their start
    if (this.scoreAt >= 0 && now < this.scoreAt + Audio.LOOP_AT) {
      for (const st of this.stems.values()) { try { st.src.stop(); } catch { /* not started */ } }
      this.stems.clear();
    }
    this.scoreAt = -1;
    this.startMuseum(0);
  }
  async play(n: 'open' | 'close') {
    if (!this.ctx || !this.on) return;
    const b = (await this.buf(`ui_${n}_v5`)) ?? (await this.buf('ui_' + n));
    if (!b) return;
    const g = this.ctx.createGain(); g.gain.value = 0.7;
    const s = this.ctx.createBufferSource(); s.buffer = b; s.connect(g).connect(this.master!); s.start();
  }
}
const audio = new Audio();
let audioPlace = '';
$('sound').onclick = () => audio.set(!audio.on);

// ------------------------------------------------------------------------------------------------ the opening and the line

type Phase = 'gate' | 'film' | 'line' | 'museum';
let phase: Phase = 'gate';
let lineT = -1;                  // seconds into the line sequence
const LINE_DUR = 5.0;            // from the film's hand-over to the first free step in the atrium (3 January 2027: 6.4 before, 9.6, 12.4 before that)
let swarm: Swarm | undefined;     // (3 January 2027) the hairlines flung out at the hand-over (swarm.ts)
const frozenT = Q.has('t') ? Number(Q.get('t')) : undefined;

/** The opening film (film3/film.json) ends on one luminous line drawn up the paper toward the vanishing point. The
 *  museum's first line, the axis of its floor, starts exactly there: the camera sits just above the floor at the
 *  film's own height and pitch (from the paper's horizon), so the axis lies on the film's line, and the camera goes on
 *  forward along it, rising, while the rest of the museum is drawn around it. */
interface FilmCfg { sources: Record<string, string>; first_frame?: string; last_frame?: string; duration?: number; handover?: number; audio?: boolean; line: { bottom: number[]; top: number[]; horizon: number; vp?: number[]; axis_bottom?: number[] } }
let filmCfg: FilmCfg = { sources: { mp4: 'parallax_film.mp4' }, line: { bottom: [0.505, 1], top: [0.499, 0.45], horizon: 0.333 } };
let C0 = P([0, -16.75, 0.16], [0, 82, 0], 52, 0);          // replaced from museum.json (line_cams)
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
  const vp = L.vp ?? L.top, ab = L.axis_bottom ?? L.bottom;
  // where the film's vanishing point and floor axis fall on this screen (the film is shown cropped to cover it)
  const vxn = ((m.ox + m.dw * vp[0]) / W) * 2 - 1, vyn = 1 - ((m.oy + m.dh * vp[1]) / H) * 2;
  const axn = ((m.ox + m.dw * ab[0]) / W) * 2 - 1, ayn = 1 - ((m.oy + m.dh * ab[1]) / H) * 2;
  const V0 = 60, tanV = Math.tan(THREE.MathUtils.degToRad(V0) / 2), tanH = tanV * (W / H);
  // the axis of the atrium and the hall recedes to the film's vanishing point: a slight turn to the left and a look
  // down so the horizon sits where the film's floor ends; the eye stands a little right of the axis, so the floor
  // axis meets the bottom edge where the film's luminous axis does
  const yaw = Math.atan(vxn * tanH), down = Math.atan(vyn * tanV);
  const h = 1.25;
  const side = THREE.MathUtils.clamp(((axn - vxn) / Math.min(-0.2, ayn - vyn)) * (W / H) * h, -0.6, 0.6);
  const loc: [number, number, number] = [side, -16.2, h];
  const dir = [-Math.sin(yaw) * Math.cos(down), Math.cos(yaw) * Math.cos(down), -Math.sin(down)];
  C0 = P(loc, [loc[0] + 10 * dir[0], loc[1] + 10 * dir[1], loc[2] + 10 * dir[2]], V0, 0);
  if (lines) { lineScene.remove(lines.mesh); lines.mesh.geometry.dispose(); }
  const segs = lineSegments();
  lines = new Lines(segs);
  lines.mat.uniforms.uRes.value.set(W * PR, H * PR);
  lineScene.add(lines.mesh);
  if (swarm) { lineScene.remove(swarm.mesh); swarm.dispose(); }
  const many = GFX === 'low' || phone ? 90000 : 320000;
  swarm = new Swarm(segs.filter((q) => q.t0 >= -1 && (q.i ?? 1) > 0), many);
  lineScene.add(swarm.mesh);
}

/** the museum drawn in the brief's order: regulating line, structural grid, floor, walls, ceiling, openings, roof
 *  apertures, glazing, proportions (museum.json lines, orders 0 to 8), with faint construction rays to the vanishing point */
function lineSegments() {
  const segs: { a: THREE.Vector3; b: THREE.Vector3; t0: number; t1: number; w: number; i?: number }[] = [];
  // weights of a fine architectural line: the floor axis and the floor's edges strongest, then walls and openings,
  // the ceiling and roof apertures lighter, the grid, the glazing and the frames' proportions finest
  const W8: Record<string, number> = { first: 1.6, grid: 0.6, floor: 1.3, walls: 1.15, ceiling: 0.95, openings: 1.05, apertures: 0.85, glazing: 0.7, proportions: 0.7 };
  const I8: Record<string, number> = { grid: 0.6, glazing: 0.8, proportions: 0.85 };
  // the film ends on a floor grid, its axis, walls and ceiling lines: the museum's own are there from the first frame
  // (fading in under the film's fade); its openings, apertures, glazing and frames are then drawn out of them
  segs.push({ a: b2t([-60, 60, 1.65]), b: b2t([60, 60, 1.65]), t0: -1, t1: -0.5, w: 0.5, i: 0.3 });
  // the film's floor is ruled in a fine grid: the drawing's regulating grid on the atrium's and the hall's floors
  // (2.4 m), there from the first frame and the first lines to go as the light comes
  const RG = 2.4;
  for (let x = -14.4; x <= 14.41; x += RG) segs.push({ a: b2t([x, -18, 0]), b: b2t([x, 18, 0]), t0: -1, t1: -0.5, w: 0.5, i: 0.42 });
  for (let y = -16.8; y <= 16.81; y += RG) segs.push({ a: b2t([-14.4, y, 0]), b: b2t([14.4, y, 0]), t0: -1, t1: -0.5, w: 0.5, i: 0.42 });
  for (let x = -7.2; x <= 7.21; x += RG) segs.push({ a: b2t([x, 18, 0]), b: b2t([x, 82, 0]), t0: -1, t1: -0.5, w: 0.45, i: 0.36 });
  for (let y = 19.2; y <= 81.61; y += RG) segs.push({ a: b2t([-7.2, y, 0]), b: b2t([7.2, y, 0]), t0: -1, t1: -0.5, w: 0.45, i: 0.36 });
  // (31 December 2026) the drawing grows: only the film's own axis and floor grid are there at the hand-over; the floor's
  // edges run out from the axis, the walls rise, the ceiling closes over, then the openings, roof apertures, glazing and
  // the frames' proportions, each line drawn in well under a second at its own moment (nearest first, with a little
  // irregularity, as a hand works), overshooting its corner as it finishes and settling back (see LINE_VS)
  // (2 January 2027) faster, and from several places at once: the drawing spreads as connected wavefronts from the
  // film's own lines (the axis before the eye), the three portals and the far end of the hall; primary geometry
  // first, construction lines rushing out past the corners and vanishing, then the complete wireframe for a moment
  // (3 January 2027) faster still, to keep pace with the film: the whole drawing is down in about a second and a half
  const START: Record<string, [number, number]> = { floor: [0.0, 0.45], walls: [0.1, 0.75], ceiling: [0.3, 1.0], openings: [0.5, 1.15],
    apertures: [0.65, 1.3], glazing: [0.8, 1.45], proportions: [0.9, 1.6] };
  const eye = b2t([0, -16.2, 1.25]);
  const seeds = [eye, b2t([0, 17, 0]), b2t([-14, 3, 0]), b2t([14, 3, 0]), b2t([0, 82, 0]), b2t([-37, 1, 0]), b2t([33, 3, 0])];
  const reach = (p: THREE.Vector3) => { let best = Infinity, at = seeds[0]; for (const q of seeds) { const d = p.distanceTo(q); if (d < best) { best = d; at = q; } } return { d: best, at }; };
  const hash = (n: number) => { const x = Math.sin(n * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };
  let n = 0;
  for (const l of def.lines) {
    const [x0, ly0, z0, x1, ly1, z1, g] = l as [number, number, number, number, number, number, string, number];
    if (g === 'first') {
      segs.push({ a: b2t([x0, -19, 0]), b: b2t([x1, ly1, z1]), t0: -1, t1: -0.5, w: W8.first });
      continue;
    }
    if (g === 'grid') { segs.push({ a: b2t([x0, ly0, z0]), b: b2t([x1, ly1, z1]), t0: -1, t1: -0.5, w: W8.grid, i: I8.grid }); continue; }
    const [s0, s1] = START[g] ?? [3.0, 5.0];
    const a = b2t([x0, ly0, z0]), b = b2t([x1, ly1, z1]);
    // the moment within the group's span: how far the line lies from the nearest seed of the drawing, a little irregular
    const r = reach(a.clone().add(b).multiplyScalar(0.5));
    const d = THREE.MathUtils.clamp(r.d / 34, 0, 1);
    const t0 = s0 + (s1 - s0) * (0.72 * d + 0.28 * hash(++n));
    const len = Math.min(1, a.distanceTo(b) / 18);
    // a vertical rises from the floor; a horizontal runs out from its end nearer the wavefront's seed
    const flip = Math.abs(a.y - b.y) > 0.5 ? a.y > b.y : a.distanceTo(r.at) > b.distanceTo(r.at);
    const A0 = flip ? b : a, B0 = flip ? a : b;
    const t1 = t0 + 0.14 + 0.18 * len;
    segs.push({ a: A0, b: B0, t0, t1, w: W8[g] ?? 1, i: I8[g] ?? 1 });
    // construction lines: a fine ray runs on past the corner along the line, out across the space, and is gone
    if ((g === 'walls' || g === 'ceiling' || g === 'openings' || g === 'floor') && A0.distanceTo(B0) > 2 && hash(n + 0.5) < 0.42) {
      const dir = B0.clone().sub(A0).normalize();
      segs.push({ a: B0.clone(), b: B0.clone().add(dir.multiplyScalar(5 + 16 * hash(n + 0.7))), t0: t1 - 0.05, t1: t1 + 0.3, w: 0.38, i: -0.5 });
    }
    if ((g === 'floor' || g === 'ceiling') && Math.abs(x1 - x0) < 1e-3 && Math.abs(z1 - z0) < 1e-3 && Math.abs(ly1 - ly0) > 1) {
      const far = Math.max(ly0, ly1);
      segs.push({ a: b2t([x0, far, z0]), b: b2t([x0, far + 30, z0]), t0: t0 + 0.3, t1: t0 + 1.2, w: 0.45, i: 0.3 });
    }
  }
  return segs;
}

const LUMINOUS = new THREE.Color(0xf6f3ec);
/** the drawing's clock: segments carry their own moments in seconds after the hand-over */
const drawProg = (t: number) => t;
function lineFrame(t: number) {
  // the camera carries the film's forward glide on without a pause: moving from the first frame, it rises from the
  // film's low viewpoint to eye height and settles, turning gently, on the atrium's first view
  const s0 = THREE.MathUtils.clamp(t / 4.8, 0, 1);
  const u = 1 - Math.pow(1 - s0, 2.2);
  pose = along([C0, stationPose(def.stations.hero)], u);
  viewShift = 0;
  // the film fades itself out beneath (screen-blended, so its light adds to the drawing's and never darkens it)
  const fv = $('film');
  if (t > 1.6 && !fv.hidden) fv.hidden = true;
  if (lines) {
    lines.mat.uniforms.uProg.value = drawProg(t);
    // a little of the film's light at first, condensing at once to a fine drafting line (31 December 2026: finer)
    const px = H / 720;
    // (2 January 2027) the film's light condenses within the first second into an extremely fine, sharp line
    // (3 January 2027) finer still: the film's light is gone in half a second, the line a hair's breadth
    lines.mat.uniforms.uWidth.value = (0.5 * px - (0.5 * px - 0.22) * smooth(0.05, 0.6, t)) * PR;
    lines.mat.uniforms.uGlow.value = 0.15 * (1 - smooth(0.05, 0.5, t));
    lines.mat.uniforms.uAlpha.value = smooth(0.0, 0.3, t) * (1 - smooth(4.0, 4.9, t));
    (lines.mat.uniforms.uInk.value as THREE.Color).copy(LUMINOUS);
  }
  // geometry becomes architecture: daylight enters the drawn space, the brightest surfaces first, until the room is lit
  comp.material.uniforms.uDark.value = 1;
  swarm?.frame(t, camera.position);
  // the complete wireframe holds a moment, then materials, surfaces, shadows and light emerge with the music's release
  // (about 3.1 s after the hand-over), quicker than before
  comp.material.uniforms.uReveal.value = smooth(3.0, 4.4, t);
  comp.material.uniforms.uWash.value = 1;
  comp.material.uniforms.uColour.value = 1;
}

/** one frame of the scroll tour: the body eases along the route toward where the wheel asked it to be (quick to
 *  start, slowing into each stop), the gaze follows the route and turns to each work as it is reached */
function tourStep(dt: number) {
  const now = performance.now();
  const T = tour!;
  // the stops are detents: once the wheel has rested, the walk settles on the nearest stop within reach
  if (now - wheelT > 240 && tourHold === undefined) { const st = T.stopNear(tourT, 1.8); if (st) tourT += (st.stop.s - tourT) * (1 - Math.exp(-dt * 3.5)); }
  // arrived at a stop: rest there until the visitor scrolls on
  if (tourHold === undefined) { const st = T.stopNear(tourS, 0.12); if (st && Math.abs(tourT - st.stop.s) < 0.15) { tourHold = st.stop.s; tourHoldAcc = 0; } }
  const diff = tourT - tourS;
  const v = THREE.MathUtils.clamp(diff * 2.6, -5.5, 5.5);          // m/s, eased: no jolt at the start or the end (1 January 2027: quicker)
  let p: THREE.Vector2;
  if (tourJoin) {
    // gliding from where the visitor stood onto the route (1 January 2027): the route waits at the point being joined
    // until the visitor is on it, so the glide never chases a point that has climbed a stair out of reach
    tourS = tourJoinS;
    const q = T.at(tourJoinS), d = Math.hypot(q.x - walker.pos.x, q.y - walker.pos.z), k = d < 0.15 ? 1 : 1 - Math.exp(-dt * 7);
    p = new THREE.Vector2(walker.pos.x + (q.x - walker.pos.x) * k, walker.pos.z + (q.y - walker.pos.z) * k);
    if (k >= 1) tourJoin = undefined;
  } else {
    tourS += v * dt;
    p = T.at(tourS);
  }
  const back = diff < -0.05;
  const near = T.stopNear(tourS, 3.2);
  let yaw = T.heading(tourS, back), pitch = 0, vfov = walker.baseVfov;
  if (near) {
    const k = 1 - THREE.MathUtils.smoothstep(near.d, 0.4, 3.2);
    yaw = yaw + wrapA(near.stop.face.yaw - yaw) * k;
    pitch = (near.stop.face.pitch ?? 0) * k;
    vfov = walker.baseVfov + ((near.stop.face.vfov ?? walker.baseVfov) - walker.baseVfov) * k;
    // arrived before a work: it is in focus, as if chosen (its label shows; a click opens it)
    if (near.d < 0.4 && near.stop.work && focusId !== near.stop.work && Math.abs(diff) < 0.6) {
      const was = focusId ? pictures.items.get(focusId) : undefined; if (was) was.target = 0;
      focusId = near.stop.work;
      const it = pictures.items.get(focusId); if (it) it.target = 1;
      focusReach = 12;
    }
  }
  // the visitor's own look rides on the route's gaze; while the body moves it drifts slowly back to the route's
  if (Math.abs(v) > 0.4) { const kd = Math.exp(-dt * 0.3); lookOff.yaw *= kd; lookOff.pitch *= kd; }
  walker.track(p.x, p.y, { yaw: yaw + lookOff.yaw, pitch: THREE.MathUtils.clamp(pitch + lookOff.pitch, -PITCH, PITCH), vfov }, tourJoin ? undefined : T.lvAt(tourS));
}
const wrapA = (a: number) => Math.atan2(Math.sin(a), Math.cos(a));

/** the route's stops, in the order of a visit, each a place to stand before a work (or a view) and the way to face */
function tourStops(): TourStop[] {
  const out: TourStop[] = [];
  const fr = (id: string) => def.frames.find((f) => f.id === id);
  const atWork = (id: string) => {
    const f = fr(id); if (!f) return;
    const o = f.outer, fh = Math.abs(o[2][2] - o[1][2]), fw = b2t(o[0]).distanceTo(b2t(o[1]));
    const st = walker.standFor(b2t(f.centre), b2t(f.normal).sub(b2t([0, 0, 0])), fw, fh, W / H < 1 ? (W / H) * 0.72 : W / H);
    if (st) out.push({ id, x: st.x, z: st.z, lv: st.lv, face: { ...st.face, vfov: 56 }, work: id });
  };
  const view = (id: string, at: number[], look: number[], vfov = 56, lv = 0) => {
    const z0 = lv ? world.grid.floorAt(b2t([at[0], at[1], 0]).x, b2t([at[0], at[1], 0]).z, 1) : 0;
    const a = b2t([at[0], at[1], z0 + 1.65]), b = b2t(look);
    out.push({ id, x: a.x, z: a.z, lv, face: { ...anglesOf(b.clone().sub(a)), vfov } });
  };
  const ids = (pre: string) => def.frames.filter((f) => f.id.startsWith(pre));
  const by = (pre: string, key: (f: { centre: number[] }) => number) => ids(pre).sort((a, b) => key(a) - key(b)).map((f) => f.id);
  // the atrium, then the Architecture hall: up its east wall, Javits at the end, down the west wall
  view('atrium', [0, -12], [0, 17, 6.4]);
  view('biography', [8.8, 11.2], [14, 11.2, 2.3], 58);
  by('arch_e', (f) => f.centre[1]).forEach(atWork);
  atWork('arch_end');
  by('arch_w', (f) => -f.centre[1]).forEach(atWork);
  // back through the atrium, turning west to the Art gallery: its paintings westward, the moss garden, the glass
  view('atrium-w', [-4, 2.5], [-30, 2.5, 2.2]);
  atWork('art_x1');
  by('art_s', (f) => -f.centre[0]).forEach(atWork);
  // (1 January 2027) up the stair to the mezzanine: its two works, the portrait face to face, then over the bridge to
  // the balcony in the chamber, and back down to the antechamber
  view('stair', [-38.6, 2.6], [-50, 5.4, 4.4], 60);
  view('mezzanine', [-51.4, 1.0], [-20, 1.0, 3.0], 64, 1);
  by('art_m', (f) => -f.centre[0]).forEach(atWork);
  atWork('art_c');
  view('bridge', [-60.5, 2.5], [-75, 2.5, 5.0], 62, 1);
  view('balcony', [-70.2, 2.5], [-75, 2.5, 4.6], 64, 1);
  atWork('art_x2');
  by('art_u', (f) => -f.centre[0]).forEach(atWork);
  // the antechamber, westward (its two walls in turn), then into the chamber and once round the sculpture
  for (const id of ['art_d1', 'art_d4', 'art_d2', 'art_d3']) atWork(id);
  const ORB = 4.9;
  for (let k = 0; k <= 12; k++) {
    const a = (k / 12) * Math.PI * 2;                     // from the entrance side (east), round by the north
    const x = SC.x + ORB * Math.cos(a), y = SC.y + ORB * Math.sin(a);
    view(`orbit-${k}`, [x, y], [SC.x, SC.y, SC.z + 0.15], 58);
  }
  // out through the garden door, across the water to the olives, along the pond, and back in
  view('garden-door', [-30.75, 5.2], [-30.75, 14, 1.8], 62);
  // (2 January 2027) the garden is a pond: the slab from the door, the platform in the water, the terrace along the glass
  view('garden-slab', [-30.75, 9.6], [-30.75, 30, 2.2], 64);
  view('garden-platform', [-29.2, 25.9], [-55, 20, 1.6], 66);
  view('garden-terrace', [-46.5, 7.5], [-20, 12.0, 1.2], 66);
  view('garden-in', [-30.75, 5.0], [-30.75, -4, 1.8], 60);
  // through the atrium east to Concepts: round its walls, then beneath the installation
  view('atrium-e', [4, 2.5], [30, 2.5, 2.2]);
  by('con_s', (f) => f.centre[0]).forEach(atWork);
  by('con_e', (f) => f.centre[1]).forEach(atWork);
  by('con_n', (f) => -f.centre[0]).forEach(atWork);
  return out;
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
let targetEV = 0.8;
let freezeP: number | undefined;          // tests: hold the sketch-to-photograph transformation at one moment
function frame() {
  requestAnimationFrame(frame);
  const dt = Math.min(0.05, clock.getDelta());
  if (gpuLost) return;                        // nothing can be drawn until the context is back (and refilled)
  adaptResolution(dt);
  frames++;
  if (phase === 'gate' || phase === 'film') { renderer.setRenderTarget(null); renderer.setClearColor(0, 0); renderer.clear(); return; }
  if (phase === 'line') {
    lineT = frozenT ?? lineT + dt;
    // the pen finishes its last strokes while the atrium arrives: on a slow connection the drawing waits here, complete,
    // rather than revealing an empty room (on a normal one the room was ready long before)
    if (!heroReady && frozenT === undefined && lineT > 3.1) lineT = 3.1;     // held, as the complete wireframe, before the light comes
    lineFrame(lineT);
    targetEV = EXPOSURE.pavilion;
    if (lineT >= LINE_DUR && frozenT === undefined) arrive();
  } else {
    if (touring && tour) tourStep(dt);
    lookGlide(dt);
    walker.update(dt);
    pose = { pos: walker.pos.clone(), target: walker.pos.clone().add(dirOf(walker.view.yaw, walker.view.pitch)), vfov: walker.view.vfov };
    // the room underfoot: the place, its sound, and the eye adapting to its light
    const r = world.roomAt(walker.pos.x, walker.pos.z);
    if (r) { setPlace(placeOf(r)); targetEV = (EXPOSURE[r] ?? targetEV) * (1 - lightMix) + (EXPOSURE_X[r] ?? targetEV) * lightMix; world.focus(r); }
    // the music follows the place, with the garden its own (the court counts as Art for the compass)
    if (r) { const ar = r === 'court' ? 'garden' : placeOf(r); if (ar !== audioPlace) { audioPlace = ar; audio.room(ar); } }
    // (1 January 2027) the pond's reflections are drawn only while it can be seen: in the garden, or in the Art gallery
    // (whose glass wall looks onto it)
    world.reflect = r === 'court' || r === 'gallery';
    // a work stays in focus while the visitor stays with it; walking on (or turning away) lets it go, label and all
    if (focusId && !walker.walking) {
      let away = false;
      if (focusId === AIR_ID) away = r !== 'drum';
      else if (isModel(focusId)) { const c = b2t(models.get(focusId)!.c); away = Math.hypot(walker.pos.x - c.x, walker.pos.z - c.z) > 7; }
      else {
        const f = pictures.items.get(focusId)?.def;
        if (f) { const c = b2t(f.centre); away = Math.hypot(walker.pos.x - c.x, walker.pos.z - c.z) > focusReach || v3.copy(c).project(camera).z > 1; }
      }
      if (away) { const it = pictures.items.get(focusId); if (it) it.target = 0; focusId = undefined; }
    }
  }
  // the lighting: fades only once the room's exhibition light is on the GPU (no dark flash), about four seconds
  {
    const goal = lightMode === 1 && lightReady ? 1 : 0;
    const was = lightMix;
    lightMix += (goal - lightMix) * (1 - Math.exp(-dt * 0.8));
    if (Math.abs(goal - lightMix) < 0.002) lightMix = goal;
    if (lightMix !== was) { world.setMix(lightMix); plaques?.setMix(lightMix); entrance?.setMix(lightMix); models.setMix(lightMix); }
    if (xHeld && lightMode === 0 && lightMix === 0) { world.dropExhibition(); xHeld = false; }
  }
  exposureEV += (targetEV - exposureEV) * (1 - Math.exp(-dt * 1.1));
  WU.uExposure.value = Math.pow(2, exposureEV);
  applyCamera(pose);
  pictures.tick(dt);
  sculpture?.update(clock.elapsedTime, dt, Math.round(H * PR), phase === 'museum' && camera.position.x < -50);
  if (dests) { dests.visible = phase === 'museum' && !project; dests.update(camera.position, walker.pos, walker.lv, dt); }

  // the world, the works multiplied into its paper, then the room materialising (or not) through the composite.
  // (2 January 2027) Once the room has fully appeared, and where the profile allows, the world is drawn as linear
  // radiance into the half-float target and finished by post.ts (bloom, AgX, the grade of the light); the works are
  // then multiplied into the finished paper, so their colours stay exactly as photographed
  const w = Math.round(W * PR), h = Math.round(H * PR);
  const cu = comp.material.uniforms;
  const hdr = !!post?.hdr && phase === 'museum' && cu.uReveal.value >= 0.999 && cu.uColour.value >= 0.999;
  finishK = hdr ? Math.min(1, finishK + dt * 1.2) : 0;
  HDRU.uHDR.value = hdr ? 1 : 0;
  renderer.autoClear = false;
  world.update(camera, w, h, clock.elapsedTime);
  if (hdr && probes) {
    pictures.setPost(false, null, w, h, camera.near, camera.far);
    probes.update(dt, world.roomAt(walker.pos.x, walker.pos.z), lightMix, WU.uExposure.value, [world.scene, picScene]);
  }
  renderer.setRenderTarget(rts[0]);
  renderer.setClearColor(0x000000, 0);
  renderer.clear();
  renderer.render(world.scene, camera);
  if (hdr && post) {
    const room = world.roomAt(walker.pos.x, walker.pos.z);
    chamberK += ((room === 'drum' ? 1 : 0) - chamberK) * (1 - Math.exp(-dt * 2));
    const k = lightMix, C = FINISH.chamber;
    const ck = (a: number, b: number) => a + (b - a) * chamberK;
    const L = { bloom: ck(FINISH.light.bloom, C.bloom), threshold: ck(FINISH.light.threshold, C.threshold), knee: ck(FINISH.light.knee, C.knee), vignette: ck(FINISH.light.vignette, C.vignette) };
    const D = { bloom: ck(FINISH.dark.bloom, C.bloom), threshold: ck(FINISH.dark.threshold, C.threshold), knee: ck(FINISH.dark.knee, C.knee), vignette: ck(FINISH.dark.vignette, C.vignette) };
    const mixf = (a: number, b: number) => a + (b - a) * k;
    FU.uGradeMix.value = k; FU.uFinish.value = finishK * finishK * (3 - 2 * finishK); FU.uVignette.value = mixf(L.vignette, D.vignette);
    const bloom = post.bloom(rts[0].texture, { bloom: mixf(L.bloom, D.bloom), threshold: mixf(L.threshold, D.threshold), knee: mixf(L.knee, D.knee) });
    const dof = dofAmount(dt);
    post.finish(compRT, rts[0].texture, bloom, {
      hdr: true, bloom: mixf(L.bloom, D.bloom), time: clock.elapsedTime, near: camera.near, far: camera.far,
      dof, focus: dofFocus, depth: rts[0].depthTexture, dofTex: dof > 0.001 ? post.blurred(rts[0].texture) : null,
    });
    pictures.setPost(true, rts[0].depthTexture, w, h, camera.near, camera.far);
    renderer.setRenderTarget(compRT);
    renderer.render(picScene, camera);
  } else {
    pictures.setPost(false, null, w, h, camera.near, camera.far);
    if (phase === 'museum' || cu.uReveal.value > 0) renderer.render(picScene, camera);
    cu.t0.value = cu.t1.value = cu.t2.value = rts[0].texture;
    cu.w.value.set(1, 0, 0);
    renderer.setRenderTarget(compRT);
    renderer.setClearColor(0x000000, 0);
    renderer.clear();
    renderer.render(compScene, ortho);
  }
  // the shafts of sun as a veil of haze over the composed room, cut by its depth; they come in with the room
  const rv = comp.material.uniforms.uReveal.value as number;
  if (beams && beams.count && rts[0].depthTexture && (phase === 'museum' || rv > 0)) {
    beams.update(camera, rts[0].depthTexture, w, h, clock.elapsedTime, (phase === 'museum' ? 1 : rv * rv) * (1 - lightMix));
    renderer.render(beams.scene, camera);
  }
  if (phase === 'line' && lines) {
    lines.mat.uniforms.uRes.value.set(w, h);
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
  placeMarker();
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
  pose = stationPose(def.stations.hero);
  { const a = anglesOf(pose.target.clone().sub(pose.pos)); walker.place(pose.pos.x, pose.pos.z, { yaw: a.yaw, pitch: a.pitch, vfov: pose.vfov }); walker.baseVfov = pose.vfov; }
  $('film').hidden = true;
  $('skip').hidden = true;
  document.body.classList.add('arrived');
  if (HUD) { $('top').hidden = false; compass.hidden = false; $('textlink').hidden = false; }
  compass.dataset.at = ''; setPlace('pavilion');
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
  else if ((a === 'architecture' || a === 'art' || a === 'installation') && here0 === a && phase === 'museum' && walker?.pos) return;
  else if (a === 'architecture' || a === 'art') jumpTo(a);
  else if (a === 'concepts' || a === 'vision') jumpTo('vision');
  else if (a === 'pavilion') jumpTo('pavilion');
  else if (a === 'installation') jumpTo('installation');
  else if (a === 'works' && b) { const s = slotOf(b); if (s) openItem(s); }
  else if (a === 'about' || a === 'services' || a === 'contact') openSheet(a);
  else if (a === 'text') renderText();
}
let ownHash = false;                           // the next hash change is our own (closing a work), not a request
addEventListener('hashchange', () => {
  if (phase !== 'museum') return;
  if (ownHash) { ownHash = false; return; }
  const h = location.hash;
  if (parseHash(h)[0] === 'text') { renderText(); return; }
  if (document.body.classList.contains('textmode')) { $('text').hidden = true; document.body.classList.remove('textmode'); }
  if (project && !isWork(h)) { closeProject(); return; }
  route0();
});
addEventListener('popstate', () => { if (ownHash) return; if (project && !isWork(location.hash)) closeProject(); });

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
  f.hidden = false; f.style.opacity = '1'; f.style.mixBlendMode = ''; f.style.transform = ''; f.style.filter = '';
  // (2 January 2027) the film's own track (sound design) is replaced by the score, which starts with the film's
  // first frame and runs on into the museum without a break
  v.muted = true; v.volume = 1;
  v.addEventListener('playing', () => { audio.startFilm(v); }, { once: true });
  const snd = $('filmsound');
  snd.hidden = !HUD;
  snd.onclick = () => audio.set(!audio.on);
  audio.set(audio.on);
  const skip = $('skip');
  skip.hidden = !HUD;
  let ended = false;
  const end = (skipped: boolean) => {
    if (ended) return; ended = true;
    skip.hidden = true; snd.hidden = true;
    if (skipped) { v.pause(); f.hidden = true; audio.skipIntro(); arrive(); revealQuick(); return; }
    startLine();
  };
  skip.onclick = () => end(true);
  v.onended = () => end(false);
  // the hand-over: at the film's last frame at full strength (before its fade), measured per frame
  const at = filmCfg.handover ?? Math.max(0, (filmCfg.duration ?? 19.9) - 1.2);
  const tick = () => {
    if (ended) return;
    if (v.currentTime >= at) { end(false); return; }
    // the picture keeps to the music's clock: if they drift apart by more than a few frames, the film follows the score
    const st = audio.scoreTime();
    if (st >= 0 && !v.paused && Math.abs(st - v.currentTime) > 0.08 && st < at) v.currentTime = st;
    if ('requestVideoFrameCallback' in v) (v as HTMLVideoElement & { requestVideoFrameCallback: (cb: () => void) => number }).requestVideoFrameCallback(tick);
    else requestAnimationFrame(tick);
  };
  tick();
  v.currentTime = 0;
  v.play().catch(() => end(true));
  setTimeout(() => { if (v.currentTime === 0 && v.paused) end(true); }, 8000);
}

/** the film has ended on its line: the museum continues it (the atrium is loaded and on the GPU before this starts) */
let heroReady = false;           // the atrium's geometry and light are on the GPU
async function startLine() {
  // the museum's wireframe takes over at the film's last full frame: the film keeps playing its fade beneath it,
  // screen-blended, so its lines dim into the museum's and the picture never goes dark
  calibrateLine();
  phase = 'line';
  lineT = 0;
  $('film').style.mixBlendMode = 'screen';
  audio.handover();
  $('skip').hidden = !HUD;
  $('skip').onclick = () => { audio.skipIntro(); arrive(); revealQuick(); };
}

function revealQuick() {
  const u = comp.material.uniforms;
  u.uDark.value = 1; u.uReveal.value = 0; u.uColour.value = 1; u.uWash.value = 1;
  tw(1.8, (t) => { u.uReveal.value = t; });
}

// a lost WebGL context (a driver reset, or the browser reclaiming graphics memory) used to reload the page, which put the
// visitor back at the opening film: the "crash that returns to the main page" (31 December 2026). Now drawing pauses,
// and when the browser gives the context back every texture is refilled in place (gpu.ts): the visitor stays where they
// are, facing the same way, with the same work open. Only if the context never returns does the page reload, and then
// it resumes at the same place without the film.
let gpuLost = false, gpuTimer = 0;
const RESUME = 'museum-resume';
function saveResume() {
  try {
    if (!walker) return;
    sessionStorage.setItem(RESUME, JSON.stringify({ t: Date.now(), x: walker.pos.x, z: walker.pos.z, lv: walker.lv, yaw: walker.view.yaw, pitch: walker.view.pitch,
      mode: lightMode, hash: location.hash }));
  } catch { /* private mode: the reload starts at the atrium */ }
}
function takeResume(): { x: number; z: number; lv?: number; yaw: number; pitch: number; mode?: number; hash?: string } | undefined {
  try {
    const r = JSON.parse(sessionStorage.getItem(RESUME) ?? 'null');
    sessionStorage.removeItem(RESUME);
    return r && Date.now() - r.t < 120000 ? r : undefined;
  } catch { return undefined; }
}
canvas.addEventListener('webglcontextlost', (e) => {
  e.preventDefault();                                         // asks the browser to give the context back
  gpuLost = true;
  console.warn('[museum] WebGL context lost; waiting for the browser to restore it');
  document.body.classList.add('gpu-lost');
  clearTimeout(gpuTimer);
  gpuTimer = window.setTimeout(() => { saveResume(); location.reload(); }, 10000);
});
canvas.addEventListener('webglcontextrestored', () => {
  clearTimeout(gpuTimer);
  console.warn('[museum] WebGL context restored; refilling textures in place');
  restoreAll().finally(() => { gpuLost = false; document.body.classList.remove('gpu-lost'); });
});

async function boot() {
  if (!renderer || !renderer.getContext()) {
    content = await (await fetch(BASE + 'projects.json')).json();
    renderText('3D is not available in this browser, so the portfolio is shown as text.');
    window.__museum = { state: 'fallback' };
    return;
  }
  const opts = { type: THREE.UnsignedByteType, depthBuffer: true };
  // the world: linear radiance in half floats where the profile renders HDR (else display values in bytes, as before),
  // multisampled where it is cheap
  rts.push(new THREE.WebGLRenderTarget(1, 1, { ...opts, type: GFX === 'low' ? THREE.UnsignedByteType : THREE.HalfFloatType, samples: phone || GFX !== 'high' ? 0 : 4 }));
  rts[0].depthTexture = new THREE.DepthTexture(1, 1);   // read by the shafts of sun, so their haze stops at what is in front
  compRT = new THREE.WebGLRenderTarget(1, 1, { ...opts, depthBuffer: false });
  post = new Post(renderer, GFX !== 'low', GFX === 'high' ? 6 : 5);
  resize();
  addEventListener('resize', resize);

  [def, content, exhibits] = await Promise.all(['world/world.json', 'projects.json', 'exhibits.json'].map(async (f) => (await fetch(BASE + f)).json()));
  // no mirror pass (25 December 2026): the floors are matte-satin concrete now, and drawing the museum a second time
  // every frame, into a full-size half-float target, cost more GPU time and memory than anything else on screen
  world = new World(BASE + 'world/', def as unknown as WorldDef, renderer, { small: small || phone, reflections: false, vegetation: true });
  beams = new Beams((def as unknown as { beams?: BeamDef[] }).beams ?? [], phone ? 6 : 12);
  sculpture = new Synaptic(b2t([SC.x, SC.y, SC.z]), phone, BASE + 'installation/face.bin');
  world.scene.add(sculpture.group);
  world.scene.add(models.group);
  // the circles are placed once the walk grid has loaded (they are checked against it)
  world.ready.then(() => { dests = new Destinations(world.grid, (p) => b2t(p), phone); world.scene.add(dests.group); });
  // reflections: the room's probe, desktop only (high). On phones its six views from the room's middle drew the
  // neighbouring rooms' light maps onto the GPU (peak memory 313 -> 434 MB in the test): stability comes first there
  if (GFX === 'high' && !Q.has('noprobe')) world.ready.then(() => { probes = new Probes(renderer, world, true, 256); }).catch((e) => console.warn('[museum] probes', e));
  // nobody walks into the sculpture: a circle of 2.3 m around it is kept clear in the walking grid
  world.ready.then(() => { const c = b2t([SC.x, SC.y, 0]); world.grid.addObstacle(c.x, c.z, 2.3); });
  Promise.all(['floor', 'wall'].map((n) => loadTexture(BASE + `world/detail/${n}.jpg`, true, true))).then(([f, w]) => {
    for (const t of [f, w]) { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = 8; t.needsUpdate = true; }
    WU.tDetF.value = f; WU.tDetW.value = w; WU.uDet.value = 1;
  }).catch(() => undefined);
  walker = new Walker(world.grid);
  camera.layers.enable(2);
  // (26 December 2026) the suspended installation in Concepts was removed at the owner's request
  [artItems, houseItems] = await Promise.all([
    fetch(BASE + exhibits.art.source).then((r) => r.json()).then((j) => j.items as ArtItem[]).catch(() => []),
    fetch(BASE + exhibits.concepts.source).then((r) => r.json()).then((j) => (Array.isArray(j) ? j : j.items) as HouseItem[]).catch(() => []),
  ]);
  if (def.signs) SIGN_AT = def.signs;
  // (1 January 2027) the inscriptions now sit just above the portals: each gallery's name hangs above its inscription
  // (2 January 2027) the inscriptions moved beside the portals: each gallery's name hangs above its portal again
  SIGN_AT = { ...SIGN_AT, architecture: [0, 17.0, 11.3], art: [-14.0, 3.0, 6.8], vision: [14.0, 3.0, 8.8] };
  if (def.line_cams) {
    const c0 = def.line_cams.c0;
    C0 = P(c0.loc, c0.target, c0.vfov, 0);
  }
  pictures = new Pictures(def.frames, (id) => { const f = def.frames.find((q) => q.id === id)!; return [f.centre[0] + f.normal[0] * 3, f.centre[1] + f.normal[1] * 3, f.centre[2]]; });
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
    el.dataset.work = f.id;
    const it = itemAt.get(f.id);
    const more = '<span class="l-more">Select to open</span>';
    el.innerHTML = !it ? (f.id.startsWith('arch_') ? '<span class="l-kick">Architecture</span><b>Reserved</b>For a future project' : '') : it.kind === 'project' ? `<span class="l-kick">Architecture</span><b>${esc(it.p.short)}</b>${esc(it.p.location)}<br />${esc(it.p.type)}${more}`
      : it.kind === 'reserved' ? (it.r.images?.length ? `<span class="l-kick">Architecture</span><b>${esc(it.r.name)}</b>${esc(it.r.location)}${it.r.type ? `<br />${esc(it.r.type)}` : ''}${more}` : it.r.photo ? `<span class="l-kick">Architecture</span><b>${esc(it.r.name)}</b>${esc(it.r.location)}<span class="l-desc">Photograph of the completed building: ${esc(it.r.photo.author)}, ${esc(it.r.photo.licence)}, Wikimedia Commons</span>${more}`
        : `<span class="l-kick">Architecture</span><b>${esc(it.r.name)}</b>${esc(it.r.location)}<br />Image pending`)
        : it.kind === 'art' ? (it.a.placeholder ? `<b>${esc(it.a.title)}</b>${esc(it.a.artist)}, ${esc(it.a.date)}<br />Placeholder · The Met, CC0`
          : `<span class="l-kick">Art</span><b>${esc(it.a.title || 'Untitled')}</b>${[it.a.medium, it.a.dimensions ?? ""].filter(Boolean).map(esc).join(' · ')}${it.a.description ? `<span class="l-desc">${esc(it.a.description)}</span>` : ''}${more}`)
          : `<span class="l-kick">Concept Design</span><b>${esc(it.h.title)}</b>${esc(it.h.location ?? '')}${it.h.area ? `<br />${esc(it.h.area)} · ${esc(it.h.type)}` : ''}${it.h.description ? `<span class="l-desc">${esc(it.h.description)}</span>` : ''}<span class="l-more">Conceptual design study · select to open</span>`;
    labelsEl.appendChild(el);
    labelEls.set(f.id, el);
  }
  // a plaque beside every work, from the records only (plaques.ts)
  {
    const texts = new Map<string, PlaqueText>();
    const join = (...a: (string | undefined)[]) => a.filter(Boolean).join(' · ');
    for (const [slot, it] of itemAt) {
      if (it.kind === 'project') texts.set(slot, { kicker: 'Architecture', title: it.p.name, lines: [it.p.location, join(it.p.type, it.p.status)].filter(Boolean) });
      else if (it.kind === 'reserved') texts.set(slot, { kicker: 'Architecture', title: it.r.name, lines: [it.r.location, it.r.type ?? ''].filter(Boolean) });
      else if (it.kind === 'art') { if (!it.a.placeholder) texts.set(slot, { kicker: 'Art', title: it.a.title || 'Untitled', lines: [join(it.a.medium, it.a.dimensions)].filter(Boolean) }); }
      else texts.set(slot, { kicker: 'Concept design', title: it.h.title, lines: [it.h.location ?? '', it.h.status ?? 'Conceptual design study'].filter(Boolean) });
    }
    const a = (28 * Math.PI) / 180;                    // the chamber's wall, just right of the entrance as one walks in
    plaques = new Plaques(def.frames, texts, {
      at: [SC.x + 7.97 * Math.cos(a), SC.y + 7.97 * Math.sin(a), 1.5], normal: [-Math.cos(a), -Math.sin(a), 0],
      title: SYNAPTIC.title, subtitle: SYNAPTIC.subtitle,
      body: [SYNAPTIC.text],
    });
    world.scene.add(plaques.group);
    // (1 January 2027) the entrance: the biography plaque on the atrium's east wall, on the right on the way to the
    // Architecture Gallery; the inscriptions above the three galleries' entrances (atrium: walls at x = +-14, y = 17)
    // (2 January 2027) the plaque at four times its area; each inscription on the wall to the right of its portal
    // (as one faces it), its left edge 0.8 m from the opening, centred at eye level
    entrance = new Entrance(content.about, { centre: [14.0, 11.2, 2.45], normal: [-1, 0, 0], w: 2.5, h: 4.0 }, [
      { title: 'Architecture', text: '\u201CArchitecture gives physical form to the invisible relationships between human existence, space, and time.\u201D', at: [5.0, 17.0, 1.62], normal: [0, -1, 0], width: 2.4, cap: 0.05 },
      { title: 'Art', text: '\u201CArt is not an explanation of reality, but an invitation to perceive what reality alone cannot reveal.\u201D', at: [-14.0, 8.0, 1.62], normal: [1, 0, 0], width: 2.4, cap: 0.05 },
      { title: 'Concepts of the Mind', text: '\u201CEvery act of creation begins in the space between what is known and what the mind refuses to accept as impossible.\u201D', at: [14.0, -2.0, 1.62], normal: [-1, 0, 0], width: 2.4, cap: 0.05 },
    ]);
    entrance.setMix(lightMix);
    world.scene.add(entrance.group);
  }
  {
    const el = document.createElement('p');
    el.className = 'label label-wide';
    el.dataset.work = AIR_ID;
    const touch = matchMedia('(pointer: coarse)').matches;
    el.innerHTML = `<span class="l-kick">Installation</span><b>${esc(SYNAPTIC.title)}</b>${esc(SYNAPTIC.subtitle)}<span class="l-desc">${touch ? 'Tap a circle on the floor to move around it · tap again to read' : 'Select a circle on the floor to move around it · select again to read'}</span>`;
    labelsEl.appendChild(el);
    labelEls.set(AIR_ID, el);
    for (const d of models.defs) {
      const mel = document.createElement('p');
      mel.className = 'label';
      mel.dataset.work = d.id;
      mel.innerHTML = `<span class="l-kick">Model</span><b>${esc(d.title)}</b>${esc(d.place)} · model, about 1:${d.scale}<span class="l-desc">An interpretive model of the building, made from the project's images. ${touch ? 'Tap again' : 'Select again'} to open the project.</span>`;
      labelsEl.appendChild(mel);
      labelEls.set(d.id, mel);
    }
  }

  // the works on the walls load room by room, as the room's stations are fetched (see station())
  window.__museumDebug = { renderer: () => renderer, compRT: () => compRT, lineScene: () => lineScene, lines: () => lines, camera: () => camera, freezeP: (v?: number) => { freezeP = v; }, rect: (id: string) => pictures.rect(id, camera, W, H), travel, openItem, closeProject, focusFrame, at: () => here0, view: () => walker.view, walker: () => walker, world: () => world, select, stepAlong, routeScroll, goDest, dests: () => dests, pictures: () => pictures, THREE, state: () => ({ phase, hoverId, focusId, project: !!project }), tour: () => tour, beams: () => beams, snapEV: () => { const r = world.roomAt(walker.pos.x, walker.pos.z); if (r) exposureEV = (EXPOSURE[r] ?? exposureEV) * (1 - lightMix) + (EXPOSURE_X[r] ?? exposureEV) * lightMix; return exposureEV; }, light: () => ({ lightMode, lightMix, lightReady }), swipe: () => lastSwipe, snapLight: () => { if (lightReady) { lightMix = lightMode; world.setMix(lightMix); plaques?.setMix(lightMix); entrance?.setMix(lightMix); } return lightMix; }, reading: () => readingOpen, openReading: (k?: 'bio' | 'air') => openReading(k), audio: () => audio.debug(),
    gfx: () => ({ profile: GFX, canHDR, hdr: HDRU.uHDR.value, finish: finishK, dof: dofK, samples: rts[0].samples, type: rts[0].texture.type, probeRooms: probes?.rooms }),
    // luminance percentiles of the scene's linear radiance (HDR profiles): for tuning the bloom threshold
    hdrStats: () => {
      const rt = rts[0];
      if (rt.texture.type !== THREE.HalfFloatType) return null;
      const buf = new Uint16Array(rt.width * rt.height * 4);
      renderer.readRenderTargetPixels(rt, 0, 0, rt.width, rt.height, buf);
      const L: number[] = [];
      for (let i = 0; i < buf.length; i += 4 * 7) {
        const r = THREE.DataUtils.fromHalfFloat(buf[i]), g = THREE.DataUtils.fromHalfFloat(buf[i + 1]), b = THREE.DataUtils.fromHalfFloat(buf[i + 2]);
        L.push(0.2126 * r + 0.7152 * g + 0.0722 * b);
      }
      L.sort((a, b) => a - b);
      const q = (p: number) => +L[Math.min(L.length - 1, Math.floor(p * L.length))].toFixed(3);
      return { p50: q(0.5), p90: q(0.9), p99: q(0.99), p999: q(0.999), max: q(1) };
    } };
  const hero = { ready: world.roomReady('pavilion') };
  hero.ready.then(() => { heroReady = true; }, () => { heroReady = true; });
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
  const resume = takeResume();
  const intro = Q.get('intro') !== '0' && !resume && !(deep && deep !== 'text' && deep !== 'pavilion');
  // the threshold starts at once, over the film's first frame; the museum goes on loading behind it
  if (intro && frozenT === undefined) {
    $('film').hidden = false;
    window.__museum = { ...window.__museum, state: 'gate' };
    audio.preload();                         // the score is fetched and decoded while the threshold shows
    $<HTMLButtonElement>('gate-enter').onclick = () => { if (gateReady) { audio.on = true; playFilm(); } };
    $<HTMLButtonElement>('gate-skip').onclick = async () => { audio.set(true); $('gate').classList.add('gone'); $('film').hidden = true; await hero.ready.catch(() => undefined); arrive(); revealQuick(); };
    gateIntro();
  }
  await hero.ready;
  pose = stationPose(def.stations.hero);
  { const a = anglesOf(pose.target.clone().sub(pose.pos)); walker.place(pose.pos.x, pose.pos.z, { yaw: a.yaw, pitch: a.pitch, vfov: pose.vfov }); }
  calibrateLine();
  resize();
  requestAnimationFrame(frame);
  world.ready.then(() => loadWalls('architecture'));
  world.ready.then(() => { const t = new Tour(world.grid); return t.build(tourStops()).then(() => { tour = t; }); }).catch((e) => console.warn('[museum] tour', e));

  if (frozenT !== undefined) {               // a still of the line sequence
    $('gate').classList.add('gone');
    calibrateLine();
    phase = 'line'; lineT = frozenT;
    if (frozenT < 1.6) {                     // the film's fade beneath, screen-blended, at the same moment
      $('film').hidden = false; $('film').style.mixBlendMode = 'screen';
      const seek = () => { v.currentTime = Math.min((filmCfg.handover ?? 18.7) + frozenT, (filmCfg.duration ?? v.duration) - 0.04); };
      if (v.readyState >= 1) seek(); else v.addEventListener('loadedmetadata', seek, { once: true });
    }
    window.__museum = { ...window.__museum, state: 'ready' };
    return;
  }
  if (!intro) {
    $('gate').classList.add('gone'); arrive(); if (!reduced) revealQuick();
    if (resume) { walker.place(resume.x, resume.z, { yaw: resume.yaw, pitch: resume.pitch, vfov: walker.baseVfov }, resume.lv ?? 0); if (resume.mode) setLightMode(1, true); }
  }
}

boot().catch((e) => {
  console.error(e);
  fetch(BASE + 'projects.json').then((r) => r.json()).then((c) => { content = c; renderText('The museum could not be loaded, so the portfolio is shown as text.'); });
  window.__museum = { state: 'fallback', error: String(e) };
});
