/**
 * Launch site: a precinct of glass volumes at twilight, walked in the browser, holding the portfolio.
 *
 * Query: ?tier=high|low  ?intro=0 (skip the opening)  ?station=ID  ?bench=N (measure N frames into window.__launch)
 *        ?perf (performance panel; also the Performance link)
 *        ?hud=0 (no interface: screenshots)  ?exposure=  ?pr= (pixel ratio)  ?brand=  ?loop=0 (one frame, then stop)
 */
import './style.css';
import * as THREE from 'three';
import { BRAND, STATIONS, QUERY as q, detectTier } from './config';
import { World } from './world';
import { Rig } from './rig';
import { Panels, renderText } from './ui';
import { PerfPanel } from './perf';
import { loadArt, hangArt, type ArtConfig } from './art';
import { AudioEngine } from '../../app/src/audio/AudioEngine';

declare global { interface Window { __launch?: Record<string, unknown> } }
window.__launch = { state: 'loading' };
const t0 = performance.now();

document.querySelectorAll('[data-brand]').forEach((e) => { e.textContent = BRAND.wordmark; });
document.title = `${BRAND.wordmark} — architecture`;
const $ = (id: string) => document.getElementById(id)!;
const textEl = $('text');

function fallback(reason: string) {
  $('loader').classList.add('done');
  renderText(textEl, reason);
  window.__launch = { state: 'fallback', reason };
}

function webglOK() {
  try {
    const c = document.createElement('canvas');
    return !!c.getContext('webgl2');
  } catch { return false; }
}

async function boot() {
  if (!webglOK()) { fallback('3D is not available in this browser, so the portfolio is shown as text.'); return; }
  const tier = detectTier();
  const canvas = $('gl') as HTMLCanvasElement;
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: tier === 'high', powerPreference: 'high-performance' });
  const maxPR = Number(q.get('pr') ?? (tier === 'high' ? Math.min(devicePixelRatio, 1.5) : Math.min(devicePixelRatio, 1.25)));
  let pr = maxPR;
  renderer.setPixelRatio(pr);
  renderer.toneMapping = THREE.AgXToneMapping;
  renderer.toneMappingExposure = Number(q.get('exposure') ?? 1.0);
  renderer.info.autoReset = false;
  const camera = new THREE.PerspectiveCamera(40, innerWidth / innerHeight, 0.15, 40000);
  const resize = () => {
    renderer.setSize(innerWidth, innerHeight, false);
    camera.aspect = innerWidth / innerHeight;
    camera.updateProjectionMatrix();
  };
  resize();
  addEventListener('resize', resize);

  const bar = $('loadbar'), ltext = $('loadtext');
  let art: ArtConfig = { slots: [] };
  const world = new World(renderer, tier, (f, label) => { bar.style.width = `${Math.round(f * 100)}%`; ltext.textContent = label; });
  try {
    await world.load();
    world.bakeProbes();
    art = await loadArt();
    world.scene.add(hangArt(art, world.info.plan));
  } catch (e) {
    console.error(e);
    fallback('The 3D precinct could not be loaded, so the portfolio is shown as text.');
    return;
  }
  const info = world.info;
  const rig = new Rig(camera, canvas);
  // walking bounds: the precinct and its landscape (plan a 200–470, s −264 to −150), any height
  const P = (a: number, s: number) => new THREE.Vector3(a * info.plan.a[0] + s * info.plan.s[0], 0, a * info.plan.a[2] + s * info.plan.s[2]);
  rig.bounds.setFromPoints([P(200, -264), P(470, -264), P(200, -150), P(470, -150)]);
  rig.bounds.min.y = -10; rig.bounds.max.y = 100;
  rig.colliders = world.colliders;
  // read-only hook for the automated tests: the eye position in plan coordinates (a, s, height)
  (window as unknown as { __launchDebug: unknown }).__launchDebug = {
    plan: () => { const A = info.plan.a, S = info.plan.s, p = rig.pos;
      return [p.x * A[0] + p.z * A[2], p.x * S[0] + p.z * S[2], p.y]; },
  };

  // touch screens: a walking stick (bottom left); drag on the scene still looks around
  const stickEl = $('stick');
  if (matchMedia('(pointer: coarse)').matches) {
    const knob = stickEl.firstElementChild as HTMLElement;
    let sid = -1;
    const setStick = (e: PointerEvent) => {
      const r = stickEl.getBoundingClientRect();
      let x = (e.clientX - r.left - r.width / 2) / (r.width / 2), y = (e.clientY - r.top - r.height / 2) / (r.height / 2);
      const m = Math.hypot(x, y);
      if (m > 1) { x /= m; y /= m; }
      knob.style.transform = `translate(${x * 29}px, ${y * 29}px)`;
      rig.stick.x = Math.abs(x) < 0.15 ? 0 : x;
      rig.stick.y = Math.abs(y) < 0.15 ? 0 : -y;
    };
    const release = () => { sid = -1; rig.stick.x = rig.stick.y = 0; knob.style.transform = ''; stickEl.classList.remove('active'); };
    stickEl.addEventListener('pointerdown', (e) => { e.stopPropagation(); sid = e.pointerId; stickEl.setPointerCapture(sid); stickEl.classList.add('active'); setStick(e); });
    stickEl.addEventListener('pointermove', (e) => { if (e.pointerId === sid) setStick(e); });
    stickEl.addEventListener('pointerup', release);
    stickEl.addEventListener('pointercancel', release);
    $('hint').textContent = 'Drag to look · use the circle to walk · ‹ › to move between places';
  }

  const panels = new Panels(art);
  const audio = new AudioEngine();
  const hud = q.get('hud') !== '0';

  /* ---------------------------------------------------------------- stations */
  const dots = $('dots');
  let here = 0;
  STATIONS.forEach((s, i) => {
    const li = document.createElement('li');
    const b = document.createElement('button');
    b.setAttribute('aria-label', s.name);
    b.title = s.name;
    b.onclick = () => go(i);
    li.appendChild(b);
    dots.appendChild(li);
  });
  const caption = $('caption');
  function mark(i: number) {
    dots.querySelectorAll('button').forEach((b, k) => b.setAttribute('aria-current', String(k === i)));
    const s = STATIONS[i];
    caption.innerHTML = `<b>${s.name}</b>${s.caption}`;
    if (s.section) {
      const o = document.createElement('button');
      o.textContent = ' — open';
      o.style.cssText = 'font: inherit; color: var(--warm); margin-left: 6px;';
      o.onclick = () => panels.open(s.section!);
      caption.appendChild(o);
    }
  }
  function go(i: number) {
    here = (i + STATIONS.length) % STATIONS.length;
    const st = info.stations[STATIONS[here].id];
    if (!st) return;
    mark(here);
    rig.flyTo(st);
  }
  $('prev').onclick = () => go(here - 1);
  $('next').onclick = () => go(here + 1);
  $('home').onclick = () => go(0);
  addEventListener('keydown', (e) => {
    if (!rig.enabled || panels.current || !textEl.hidden) return;
    if (/^[1-9]$/.test(e.key) && Number(e.key) <= STATIONS.length) go(Number(e.key) - 1);
    if (e.key === 'ArrowRight' || e.key === 'PageDown') go(here + 1);
    if (e.key === 'ArrowLeft' || e.key === 'PageUp') go(here - 1);
  });
  document.querySelectorAll<HTMLButtonElement>('[data-open]').forEach((b) => {
    b.onclick = () => panels.open(b.dataset.open as 'work' | 'art' | 'about');
  });
  const sound = $('sound');
  sound.onclick = async () => {
    const on = sound.getAttribute('aria-pressed') !== 'true';
    if (on) { await audio.start(); audio.setMuted(false); audio.setZone({ wind: 0.35, city: 0, water: 0.7, culmination: 0.2 }); }
    else audio.setMuted(true);
    sound.setAttribute('aria-pressed', String(on));
    sound.textContent = on ? 'Sound on' : 'Sound off';
  };
  $('textmode').onclick = () => {
    renderText(textEl);
    $('back3d')?.addEventListener('click', () => { textEl.hidden = true; });
  };

  function showChrome() {
    if (!hud) return;
    $('chrome').hidden = false;
    $('stations').hidden = false;
    if (matchMedia('(pointer: coarse)').matches) $('stick').hidden = false;
    $('hint').hidden = false;
    setTimeout(() => { $('hint').hidden = true; }, 12000);
    mark(here);
    rig.enabled = true;
  }

  /* ---------------------------------------------------------------- opening */
  const arrival = info.stations.arrival;
  const plan = (a: number, s: number, z: number) => { const v = P(a, s); v.y = z; return v; };
  const titles = { h1: document.querySelector('#titles h1') as HTMLElement, quote: $('quote') };
  titles.quote.textContent = BRAND.quote;
  const skipBtn = $('skip') as HTMLButtonElement;
  const timers: number[] = [];
  const later = (ms: number, f: () => void) => timers.push(window.setTimeout(f, ms));
  let introDone = false;
  function endIntro() {
    if (introDone) return;
    introDone = true;
    timers.forEach(clearTimeout);
    titles.h1.classList.remove('on');
    titles.quote.classList.remove('on');
    skipBtn.hidden = true;
    showChrome();
  }
  const startStation = q.get('station');
  if (q.get('intro') === '0' || startStation || rig.reduced || !hud) {
    rig.place(info.stations[startStation ?? 'arrival'] ?? arrival);
    here = Math.max(0, STATIONS.findIndex((s) => s.id === (startStation ?? 'arrival')));
    endIntro();
  } else {
    // a slow glide in, low over the water, to the forecourt. The far field is a displaced panorama taken at eye
    // level in the middle of the precinct: it holds within ~200 m and ~15 m height of it, so the flight stays there.
    const look0 = plan(336, -236, 7), look1 = new THREE.Vector3().fromArray(arrival.target);
    rig.place({ position: plan(298, -350, 8).toArray(), target: look0.toArray(), lens_mm: 35, vfov_deg: 34 });
    rig.flyTo(arrival, { dur: 22, via: [plan(276, -330, 6.5), plan(246, -300, 4.4), plan(222, -270, 2.8)],
      look: (u) => look0.clone().lerp(look1, THREE.MathUtils.smoothstep(u, 0.5, 1.0)), done: endIntro });
    skipBtn.hidden = false;
    skipBtn.onclick = () => { rig.place(arrival); endIntro(); };
    later(1500, () => titles.h1.classList.add('on'));
    later(7500, () => titles.h1.classList.remove('on'));
    later(11000, () => titles.quote.classList.add('on'));
    later(18500, () => titles.quote.classList.remove('on'));
  }

  /* ---------------------------------------------------------------- loop */
  const timer = new THREE.Timer();
  let frames = 0, acc = 0, slow = 0;
  const renderFrame = () => { renderer.info.reset(); renderer.render(world.scene, camera); };
  function frame() {
    timer.update();
    const dt = Math.min(timer.getDelta(), 0.1);
    rig.update(dt);
    world.update(timer.getElapsed(), camera.position);
    audio.update();
    renderFrame();
    perf?.frame(performance.now());
    // adaptive resolution: hold at least ~30 fps by lowering the pixel ratio (never raising it above the start)
    frames++; acc += dt;
    if (acc > 2) {
      const ms = (acc / frames) * 1000;
      if (ms > 36 && pr > 0.7) { pr = Math.max(0.7, pr - 0.15); renderer.setPixelRatio(pr); resize(); slow++; }
      else if (ms < 20 && pr < maxPR) { pr = Math.min(maxPR, pr + 0.1); renderer.setPixelRatio(pr); resize(); }
      (window.__launch as Record<string, unknown>).fps = Math.round(1000 / ms);
      (window.__launch as Record<string, unknown>).pixel_ratio = pr;
      frames = 0; acc = 0;
    }
    requestAnimationFrame(frame);
  }
  rig.update(0);
  for (let i = 0; i < 30; i++) world.update(0, camera.position);
  renderFrame();
  $('loader').classList.add('done');

  const metrics: Record<string, unknown> = { state: 'ready', tier, load_ms: Math.round(performance.now() - t0),
    meshes: world.stats.meshes, art_slots: art.slots.length, probes: world.stats.probes ?? 0, plant_instances: world.stats.instances, exported_triangles: world.stats.triangles_exported };
  const g = renderer.getContext();
  const dbg = g.getExtension('WEBGL_debug_renderer_info');
  metrics.gpu = String(dbg ? g.getParameter(dbg.UNMASKED_RENDERER_WEBGL) : g.getParameter(g.RENDERER));
  const bench = Number(q.get('bench') ?? 0);
  if (bench > 0) {
    const ts: number[] = [];
    const px = new Uint8Array(4);
    for (let i = 0; i < bench; i++) {
      const a = performance.now();
      renderFrame();
      g.readPixels(0, 0, 1, 1, g.RGBA, g.UNSIGNED_BYTE, px);    // wait for the GPU
      ts.push(performance.now() - a);
      await new Promise((r) => requestAnimationFrame(r));
    }
    ts.sort((x, y) => x - y);
    metrics.frame_ms_median = Number(ts[Math.floor(ts.length / 2)].toFixed(1));
    metrics.frame_ms_p90 = Number(ts[Math.floor(ts.length * 0.9)].toFixed(1));
  }
  metrics.draw_calls = renderer.info.render.calls;
  metrics.triangles = renderer.info.render.triangles;
  metrics.textures = renderer.info.memory.textures;
  metrics.geometries = renderer.info.memory.geometries;
  metrics.size = [renderer.domElement.width, renderer.domElement.height];
  window.__launch = metrics;
  // performance panel: ?perf, or the Performance link (bottom right)
  const perf = new PerfPanel({
    stats: () => ({ drawCalls: renderer.info.render.calls, triangles: renderer.info.render.triangles,
      width: renderer.domElement.width, height: renderer.domElement.height, pixelRatio: pr }),
    tier, loadMs: metrics.load_ms as number, gpu: metrics.gpu as string, stations: STATIONS.length,
    go: (i) => { if (!introDone) { rig.place(arrival); endIntro(); } go(i); },
  });
  if (q.has('perf')) perf.show(); else perf.hide();
  const perfLink = $('perflink');
  if (hud) perfLink.hidden = false;
  perfLink.onclick = () => perf.toggle();
  if (q.get('loop') === '0') return;
  requestAnimationFrame(frame);
}

boot();
