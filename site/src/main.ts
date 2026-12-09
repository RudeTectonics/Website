/**
 * Launch site: a precinct of glass volumes at twilight, walked in the browser, holding the portfolio.
 *
 * Opening: a threshold on black (sound or silence) while everything loads; the film (tools/film/parallax_edit.py); and the
 * handoff from its last frame into the live Gateway (handoff.ts), where the visitor's own walk begins.
 *
 * Query: ?tier=high|low  ?intro=0 (skip the opening)  ?station=ID  ?bench=N (measure N frames into window.__launch)
 *        ?perf (performance panel; also the Performance link)  ?film=0 (the older camera-glide opening)
 *        ?journey=ID|N (open the journey at a scene)  ?hud=0 (no interface: screenshots)  ?exposure=  ?pr= (pixel ratio)  ?brand=  ?loop=0 (one frame, then stop)
 */
import './style.css';
import * as THREE from 'three';
import { BRAND, STATIONS, QUERY as q, detectTier } from './config';
import { World } from './world';
import { Rig } from './rig';
import { Panels, renderText } from './ui';
import { PerfPanel } from './perf';
import { loadArt, hangArt, type ArtConfig } from './art';
import { SketchLayer } from './sketch';
import { Handoff } from './handoff';
import { GATEWAY } from './gateway';
import { Journey } from './journey';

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

/** The film's timeline (seconds; tools/film/parallax_edit.py writes it to edl.json): the name over the city, the quote. */
const FILM = { titleIn: 30.69, titleOut: 32.97, quoteIn: 36.27 };
const FILM_BASE = new URL('./film/', location.href).href;

type Film = { v: HTMLVideoElement; ended: Promise<void>; skipped: boolean; done: boolean;
  play: (sound: boolean) => void; skip: () => void; setSound: (on: boolean) => void };

/** The opening film, loading from the start (the threshold gives it time); `ended` resolves when it ends or is skipped. */
function prepareFilm(small: boolean): Film {
  const wrap = $('film'), v = $('filmv') as HTMLVideoElement, title = $('film-title'), quote = $('film-quote');
  const h264 = v.canPlayType('video/mp4; codecs="avc1.640028, mp4a.40.2"') !== '';
  const vp9 = v.canPlayType('video/webm; codecs="vp9, opus"') !== '';
  // phones: the 720p H.264 film (a third of the size); otherwise 1080p, VP9 where the browser has it. If a file fails,
  // the next one is tried before the film is given up.
  const order = (small && h264 ? ['intro_720.mp4'] : []).concat(vp9 ? ['intro_1080.webm'] : [], h264 ? ['intro_1080.mp4', 'intro_720.mp4'] : []);
  const sources = [...new Set(order.length ? order : ['intro_1080.mp4'])];
  v.src = FILM_BASE + sources.shift();
  v.load();
  quote.textContent = BRAND.quote;
  let resolve!: () => void;
  const f: Film = {
    v, skipped: false, done: false,
    ended: new Promise<void>((r) => { resolve = r; }),
    play(sound) {
      wrap.hidden = false;
      f.setSound(sound);
      v.play().catch(() => { f.setSound(false); v.play().catch(() => finish()); });
      // never hold the visitor: if the film cannot start, go on
      setTimeout(() => { if (v.currentTime === 0) finish(); }, 9000);
    },
    skip() { f.skipped = true; finish(); },
    setSound(on) {
      v.muted = !on;
      const b = $('film-sound');
      b.setAttribute('aria-pressed', String(on));
      b.textContent = on ? 'Sound on' : 'Sound off';
    },
  };
  const finish = () => { if (f.done) return; f.done = true; resolve(); };
  v.addEventListener('ended', finish);
  v.addEventListener('error', () => {
    if (!sources.length) { finish(); return; }
    const playing = !$('film').hidden;
    v.src = FILM_BASE + sources.shift();
    v.load();
    if (playing) v.play().catch(() => finish());
  });
  v.addEventListener('timeupdate', () => {
    const t = v.currentTime;
    title.classList.toggle('on', t > FILM.titleIn && t < FILM.titleOut);
    quote.classList.toggle('on', t > FILM.quoteIn);
  });
  $('film-sound').onclick = () => f.setSound(v.muted);
  return f;
}

/** The garden's sound after the film: a seamless loop that continues the film's last seconds (Web Audio, gapless). */
class GardenSound {
  ctx?: AudioContext;
  private buf?: Promise<AudioBuffer | undefined>;
  private src?: AudioBufferSourceNode;
  private gain?: GainNode;
  /** call from a click: browsers start audio only from a gesture */
  init() {
    if (this.ctx) { this.ctx.resume(); return; }
    try { this.ctx = new AudioContext(); } catch { return; }
    const get = async (f: string) => this.ctx!.decodeAudioData(await (await fetch(FILM_BASE + f)).arrayBuffer());
    this.buf = get('garden_loop.ogg').catch(() => get('garden_loop.mp3')).catch(() => undefined);
  }
  async start(fade = 0.05) {
    if (!this.ctx || this.src) return;
    const b = await this.buf;
    if (!b || this.src) return;
    this.ctx.resume();
    this.gain = this.ctx.createGain();
    this.gain.gain.setValueAtTime(0, this.ctx.currentTime);
    this.gain.gain.linearRampToValueAtTime(1, this.ctx.currentTime + fade);
    this.src = this.ctx.createBufferSource();
    this.src.buffer = b; this.src.loop = true;
    this.src.connect(this.gain).connect(this.ctx.destination);
    this.src.start();
  }
  stop(fade = 0.8) {
    if (!this.ctx || !this.src || !this.gain) return;
    const t = this.ctx.currentTime;
    this.gain.gain.cancelScheduledValues(t);
    this.gain.gain.setValueAtTime(this.gain.gain.value, t);
    this.gain.gain.linearRampToValueAtTime(0, t + fade);
    this.src.stop(t + fade + 0.05);
    this.src = undefined;
  }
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

  // the threshold and the film: everything loads behind them (muted autoplay is not needed: the visitor chooses)
  const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const gateWanted = q.get('intro') !== '0' && !q.get('station') && q.get('hud') !== '0' && q.get('film') !== '0';
  const film = gateWanted && !reduced ? prepareFilm(tier === 'low' || Math.max(innerWidth, innerHeight) < 900) : null;
  const garden = new GardenSound();
  let soundOn = false;
  let worldFrac = 0;
  const entered = new Promise<boolean>((resolve) => {
    if (!gateWanted) { resolve(false); return; }
    $('loader').classList.add('done');
    const gate = $('gate');
    gate.hidden = false;
    const go = (sound: boolean) => {
      soundOn = sound;
      if (sound) garden.init();
      gate.classList.add('out');
      setTimeout(() => { gate.hidden = true; }, 1300);
      resolve(sound);
    };
    ($('gate-sound') as HTMLButtonElement).onclick = () => go(true);
    ($('gate-quiet') as HTMLButtonElement).onclick = () => go(false);
    // a quiet line of progress: the world and the first seconds of the film
    const gb = $('gate-bar');
    const tick = () => {
      if (gate.hidden) return;
      let fv = 1;
      if (film && film.v.duration) {
        const b = film.v.buffered;
        fv = b.length ? Math.min(1, b.end(b.length - 1) / Math.min(12, film.v.duration)) : 0;
      }
      gb.style.width = `${Math.round(Math.min(worldFrac, 1) * 50 + fv * 50)}%`;
      requestAnimationFrame(tick);
    };
    tick();
  });
  entered.then((sound) => {
    if (!film) return;
    // a breath of darkness, then the film
    setTimeout(() => {
      film.play(sound);
      const skip = $('skip') as HTMLButtonElement;
      skip.hidden = false;
      skip.onclick = () => { skip.hidden = true; film.skip(); };
    }, 900);
  });
  const bar = $('loadbar'), ltext = $('loadtext');
  let art: ArtConfig = { slots: [] };
  const world = new World(renderer, tier, (f, label) => { worldFrac = f; bar.style.width = `${Math.round(f * 100)}%`; ltext.textContent = label; });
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
  // walking bounds: the gateway, the garden, the precinct and its landscape (plan a 128–470, s −264 to −150), any height
  const P = (a: number, s: number) => new THREE.Vector3(a * info.plan.a[0] + s * info.plan.s[0], 0, a * info.plan.a[2] + s * info.plan.s[2]);
  rig.bounds.setFromPoints([P(128, -264), P(470, -264), P(128, -150), P(470, -150)]);
  rig.bounds.min.y = -10; rig.bounds.max.y = 100;
  rig.colliders = world.colliders;
  if (world.gateway) {
    const own = new Set<THREE.Object3D>(world.gateway.colliders);
    const gw = world.gateway;
    rig.ignore = (h) => !own.has(h.object) && gw.inside(h.point);
  }
  const sketch = new SketchLayer(matchMedia('(prefers-reduced-motion: reduce)').matches,
    new THREE.Vector2(innerWidth * pr, innerHeight * pr));
  sketch.buildMuseum(info);
  const fc = world.far.center_world;
  sketch.loadTower(new URL('./launch/sketch3d.json', location.href).href, new THREE.Vector3(fc[0], fc[2], -fc[1]));
  world.scene.add(sketch.group);
  addEventListener('resize', () => sketch.setResolution(innerWidth * pr, innerHeight * pr));
  // read-only hook for the automated tests: the eye position in plan coordinates (a, s, height)
  (window as unknown as { __launchDebug: unknown }).__launchDebug = {
    sketch: () => sketch.stats(),
    world,
    camera,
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
  const markSound = (on: boolean) => {
    sound.setAttribute('aria-pressed', String(on));
    sound.textContent = on ? 'Sound on' : 'Sound off';
  };
  sound.onclick = () => {
    const on = sound.getAttribute('aria-pressed') !== 'true';
    if (on) { garden.init(); garden.start(1.2); } else garden.stop();
    soundOn = on;
    markSound(on);
  };
  $('textmode').onclick = () => {
    renderText(textEl);
    $('back3d')?.addEventListener('click', () => { textEl.hidden = true; });
  };

  function showChrome() {
    if (!hud) return;
    markSound(soundOn);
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
    sketch.begin(performance.now());
  }
  const startStation = q.get('station');
  const gwSt = info.stations.gateway ?? arrival;
  const handoff = new Handoff(renderer, tier === 'high' ? 4 : 0);
  /** handoff state: time since the film ended, and whether the visitor has started to move */
  const ho = { t: -1, hurry: false, skipped: false };
  const filmTex = film ? new THREE.TextureLoader().loadAsync(FILM_BASE + 'handoff.jpg').catch(() => null) : Promise.resolve(null);
  const quoteEl = $('arrive-quote');
  quoteEl.textContent = BRAND.quote;
  function beginHandoff(tex: THREE.Texture | null, skipped: boolean) {
    rig.place(gwSt);
    here = 0;
    mark(0);
    if (soundOn) garden.start(skipped ? 1.2 : 0.03);
    const wrap = $('film');
    ($('skip') as HTMLButtonElement).hidden = true;
    if (!tex) {                                    // no frame to hand over: a plain dissolve into the live view
      wrap.classList.add('out');
      setTimeout(() => { wrap.hidden = true; (film?.v as HTMLVideoElement)?.pause(); }, 1000);
      endIntro();
      return;
    }
    const fc = new THREE.PerspectiveCamera(GATEWAY.vfov, 16 / 9, 0.15, 40000);
    fc.position.fromArray(gwSt.position);
    fc.lookAt(new THREE.Vector3().fromArray(gwSt.target));
    handoff.begin(tex, fc);
    ho.t = 0; ho.skipped = skipped;
    quoteEl.classList.add('on');
    $('film-quote').classList.remove('on');
    if (skipped) {
      // from wherever the film was: a dissolve to the arrival, which is already the live view underneath
      wrap.classList.add('out');
      setTimeout(() => { wrap.hidden = true; film?.v.pause(); }, 1000);
    } else {
      // the film's last frame and the first live frame are the same picture: drop the video once the canvas holds it
      wrap.classList.add('gone');
      requestAnimationFrame(() => requestAnimationFrame(() => { wrap.hidden = true; }));
    }
    const hurry = () => { ho.hurry = true; };
    addEventListener('keydown', hurry, { once: true });
    renderer.domElement.addEventListener('pointerdown', hurry, { once: true });
  }
  if (film) {
    rig.place(gwSt);
    here = 0;
    film.ended.then(async () => beginHandoff(await filmTex, film.skipped));
  } else if (gateWanted && reduced) {
    // reduced motion: no film; the threshold opens straight onto the gateway
    rig.place(gwSt);
    here = 0;
    entered.then((sound) => { if (sound) garden.start(1.5); endIntro(); });
  } else if (q.get('intro') === '0' || startStation || rig.reduced || !hud) {
    const id = startStation ?? 'gateway';
    rig.place(info.stations[id] ?? gwSt);
    here = Math.max(0, STATIONS.findIndex((s) => s.id === id));
    endIntro();
  } else {
    // ?film=0: the older camera glide over the water to the garden
    const look0 = plan(336, -236, 7), look1 = new THREE.Vector3().fromArray(arrival.target);
    rig.place({ position: plan(298, -350, 8).toArray(), target: look0.toArray(), lens_mm: 35, vfov_deg: 34 });
    here = 1;
    rig.flyTo(arrival, { dur: 22, via: [plan(276, -330, 6.5), plan(246, -300, 4.4), plan(222, -270, 2.8)],
      look: (u) => look0.clone().lerp(look1, THREE.MathUtils.smoothstep(u, 0.5, 1.0)), done: endIntro });
    skipBtn.hidden = false;
    skipBtn.onclick = () => { rig.place(arrival); endIntro(); };
    later(1500, () => titles.h1.classList.add('on'));
    later(7500, () => titles.h1.classList.remove('on'));
    later(11000, () => titles.quote.classList.add('on'));
    later(18500, () => titles.quote.classList.remove('on'));
  }

  /* ---------------------------------------------------------------- the journey (the city, the works, the museum) */
  const journey = new Journey({
    reduced: matchMedia('(prefers-reduced-motion: reduce)').matches,
    onSound: () => sound.click(),
    soundLabel: () => (sound.getAttribute('aria-pressed') === 'true' ? 'Sound on' : 'Sound off'),
    onExit: (to) => {
      journey.hide();
      const id = to === 'gallery' ? 'gallery' : 'gateway';
      rig.place(info.stations[id] ?? gwSt);
      here = Math.max(0, STATIONS.findIndex((s) => s.id === id));
      mark(here);
      $('chrome').hidden = !hud;
      $('stations').hidden = !hud;
    },
  });
  const journeyReady = journey.load().catch((e) => console.warn('[journey]', e));
  const openJourney = async (at: number | string = 0) => {
    await journeyReady;
    if (!journey.scenes.length) return;
    const i = typeof at === 'number' ? at : Math.max(0, journey.scenes.findIndex((s) => s.id === at));
    $('stations').hidden = true;
    $('chrome').hidden = true;
    journey.show(i);
  };
  document.querySelectorAll<HTMLButtonElement>('[data-journey]').forEach((b) => {
    b.onclick = () => openJourney(b.dataset.journey === 'city' ? 'city' : b.dataset.journey === 'works' ? 'works' : 'museum');
  });
  // at the arrival, scrolling forward walks on into the city (the film's camera keeps going)
  renderer.domElement.addEventListener('wheel', (e) => {
    if (!introDone || journey.open || e.deltaY <= 0 || panels.current) return;
    if (here === 0 || rig.pos.distanceTo(new THREE.Vector3().fromArray(gwSt.position)) < 25) openJourney(0);
  }, { passive: true });
  (window as unknown as { __journey: Journey }).__journey = journey;
  if (q.get('journey') !== null) openJourney(/^\d+$/.test(q.get('journey')!) ? Number(q.get('journey')) : q.get('journey')!);

  /* ---------------------------------------------------------------- loop */
  const timer = new THREE.Timer();
  let frames = 0, acc = 0, slow = 0;
  const renderFrame = () => { renderer.info.reset(); renderer.render(world.scene, camera); };
  function frame() {
    timer.update();
    const dt = Math.min(timer.getDelta(), 0.1);
    if (handoff.active) {
      // the camera carries on the film's slow dolly and comes to rest; the film's frame eases into the live view
      ho.t += dt * (ho.hurry ? 3 : 1);
      const v = 0.17 * (1 - THREE.MathUtils.smoothstep(ho.t, 0, 6));
      rig.pos.add(new THREE.Vector3(-Math.sin(rig.yaw), 0, -Math.cos(rig.yaw)).multiplyScalar(v * dt));
      handoff.weight = ho.skipped ? 1 - THREE.MathUtils.smoothstep(ho.t, 0.9, 3.6) : 1 - THREE.MathUtils.smoothstep(ho.t, 0.7, 5.2);
      if (ho.t > 2.8) quoteEl.classList.remove('on');
      if (ho.t > (ho.skipped ? 3.8 : 5.4)) { handoff.end(); endIntro(); rig.baseYaw = rig.yaw; }
    }
    rig.update(dt);
    world.update(timer.getElapsed(), camera.position);
    sketch.update(performance.now(), camera.position);
    if (journey.open) journey.frame(dt);
    else if (handoff.active) handoff.render(world.scene, camera);
    else if (!film || film.done || $('film').hidden) renderFrame();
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
  if (film) {
    const t = await filmTex;
    if (t) { handoff.begin(t, camera.clone()); handoff.render(world.scene, camera); handoff.active = false; }
  }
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
