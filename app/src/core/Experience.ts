import { Euler, Quaternion, Raycaster, Scene, Vector2, Vector3 } from 'three';
import { Pipeline } from './Pipeline';
import { clamp, damp, piecewise } from './math';
import { DEBUG } from '../config/experience';
import { DUSK_JOURNEY } from '../config/environment';
import { AdaptiveResolution, profileFor, type QualityProfile, type QualityTier } from '../config/quality';
import { MaterialLibrary } from '../materials/library';
import { TimeOfDay } from '../lighting/TimeOfDay';
import { formatSolarTime } from '../lighting/solar';
import { City, type Landmark } from '../city/City';
import { CHAPTERS, chapterAt, sAtZ, type ChapterId, type RouteId } from '../city/masterplan';
import { CameraRig } from '../camera/CameraRig';
import { Input } from '../camera/Input';
import { Intro, GRAND_VIEW } from '../camera/Intro';
import { Film } from '../ui/Film';
import { ParticleField } from '../fx/ParticleField';
import { captureEdges } from '../fx/EdgeCapture';
import { installReveal, MaterializeController, REVEAL, updateRevealCamera } from '../fx/Materialize';
import { AudioEngine } from '../audio/AudioEngine';
import { Shell, type LabelView } from '../ui/Shell';
import { projectById } from '../content/projects';
import { chapterDestination, destinationById, districtAt, DISTRICT_NAV } from '../content/destinations';

type State = 'loading' | 'entry' | 'opening' | 'explore';

const SETTINGS_KEY = 'parallax.settings';
/** the walk begins at the head of the boulevard, at the foot of the Meridian stair */
const HANDOFF_Z = -62;
/** permanent dusk by district (solar elevation, degrees); the boulevard follows DUSK_JOURNEY */
const DUSK_DOWNTOWN = 3.4;
const DUSK_HILLS = 3.8;

/** The orchestrator: state machine, frame loop, and the wiring between city, camera, light, sound and interface. */
export class Experience {
  readonly scene = new Scene();
  readonly rig: CameraRig;
  readonly pipeline: Pipeline;
  readonly tod: TimeOfDay;
  readonly lib = new MaterialLibrary();
  readonly city: City;
  readonly audio = new AudioEngine();
  readonly shell: Shell;
  private input: Input;
  private opening!: Intro;
  private film: Film;
  private filmDuration = 0;
  readonly particles: ParticleField;
  readonly materialize = new MaterializeController();
  private adaptive: AdaptiveResolution;
  private state: State = 'loading';
  private last = performance.now();
  private time = 0;
  private soundOn = false;
  private reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
  private stash: { route: RouteId; s: number } | null = null;
  private fadeOverride: { from: number; to: number; t: number; dur: number; then?: () => void } | null = null;
  private fade = 0;
  private revealed = false;
  private elevation = DUSK_JOURNEY[0][1];
  private currentViewpoint: { kind: string } | null = null;
  private raycaster = new Raycaster();
  private ndc = new Vector2();
  private v = new Vector3();
  private focusV = new Vector3();
  private warmFrames = 0;
  private fpsEl: HTMLElement | null = null;
  private fpsAcc = { t: 0, n: 0 };
  private qualityPref: QualityTier | 'auto';

  constructor(canvas: HTMLCanvasElement, tier: QualityTier, qualityPref: QualityTier | 'auto') {
    const q: QualityProfile = profileFor(tier);
    this.qualityPref = qualityPref;
    this.rig = new CameraRig(innerWidth / innerHeight);
    this.pipeline = new Pipeline(canvas, q, this.scene, this.rig.camera);
    this.tod = new TimeOfDay(this.scene, this.pipeline.renderer, q.shadowMap);
    this.city = new City(this.scene, this.lib, q);
    this.adaptive = new AdaptiveResolution((s) => this.pipeline.setResolutionScale(s));
    const lowFilm = q.tier === 'low' || Math.min(screen.width, screen.height) < 800;
    this.film = new Film(lowFilm ? ['media/intro/intro_720.mp4', 'media/intro/intro_1080.webm'] : ['media/intro/intro_1080.webm', 'media/intro/intro_1080.mp4']);
    this.particles = new ParticleField(q.tier === 'high' ? 140000 : q.tier === 'medium' ? 90000 : 42000);
    this.scene.add(this.particles.points, this.particles.type);
    this.loadSettings();
    this.rig.reducedMotion = this.reduced;
    this.pipeline.setGrain(!this.reduced);

    this.shell = new Shell({
      enter: (sound) => this.enter(sound),
      skip: () => this.skipOpening(),
      openProject: (id) => this.openProject(id),
      approach: (id) => this.approach(id),
      visit: (id, vp) => this.visit(id, vp),
      travelToChapter: (id) => this.travelToChapter(id),
      goTo: (id) => this.goTo(id),
      leaveFocus: () => this.leaveFocus(),
      toggleSound: () => this.toggleSound(),
      setLevel: (bus, v) => {
        this.audio.setLevels({ [bus]: v });
        this.saveSettings();
      },
      setCaptions: (on) => {
        this.audio.captionsOn = on;
        if (!on) this.shell.caption('');
        this.saveSettings();
      },
      setReducedMotion: (on) => {
        this.reduced = on;
        this.rig.reducedMotion = on;
        this.pipeline.setGrain(!on);
        this.saveSettings();
      },
      setQuality: (qp) => {
        try {
          localStorage.setItem('parallax.quality', qp);
          sessionStorage.setItem('parallax.resume', '1');
        } catch {
          /* storage unavailable */
        }
        location.reload();
      },
      replayIntro: () => this.replayIntro(),
      overlayChanged: () => {},
      getSettings: () => this.settingsState(),
    });
    this.audio.onCaption = (t) => this.shell.caption(t);

    this.input = new Input(canvas, this.rig, {
      enabled: () => this.state === 'explore' && !this.shell.overlayOpen,
      onPick: (x, y) => this.pick(x, y),
      onKey: (e) => this.onKey(e),
      onActivity: () => this.shell.activity(),
    });

    addEventListener('resize', () => this.resize());
    canvas.addEventListener('webglcontextlost', (e) => {
      e.preventDefault();
      this.shell.notice('The graphics context was interrupted. Restoring the city…', 0);
    });
    canvas.addEventListener('webglcontextrestored', () => location.reload());
    if (DEBUG.stats) {
      this.fpsEl = document.createElement('div');
      this.fpsEl.id = 'fps';
      document.body.append(this.fpsEl);
    }
  }

  // ------------------------------------------------------------------ boot
  async init(): Promise<void> {
    const P = (a: number, b: number) => (f: number) => this.shell.setLoading(a + (b - a) * f);
    await this.lib.build(this.pipeline.quality, P(0, 0.3));
    await this.city.build(P(0.3, 0.86));
    this.rig.clearance = this.city.clearance;
    // Phase 1.3: the sketch-to-reality layer goes into every material before anything compiles
    installReveal(this.city.group);
    installReveal(this.scene);
    const jav = this.city.landmarks.get('javits')?.frame;
    if (jav) this.materialize.register('javits', jav, this.scene, { far: 185, near: 38, latch: true, rate: 0.28 });
    this.resize();
    await Promise.all([this.tod.loadHdri(), this.tod.loadSky(this.pipeline.quality.tier)]);
    // terrain detail where the visitor starts
    this.city.prepare(new Vector3(0, 0, 0));
    this.city.prepare(new Vector3(0, 0, -300));
    this.filmDuration = await this.film.ready(DEBUG.skip || DEBUG.at !== null ? 1 : 9000);
    this.opening = this.newOpening();
    this.tod.setElevation(DUSK_JOURNEY[0][1]);
    this.tod.followShadow(new Vector3(0, 8, 40), 60);
    // compile every shader now, then warm the GPU at each district (uploads, shadow maps, LOD swaps),
    // so no arrival hitches on first visit
    this.pipeline.grade.uniforms.fade.value = 0;
    const cam = this.rig.camera;
    const warm: Array<[number, number, number, number, number, number]> = [
      [0, 9.7, 80, 0, 9, 40],
      [0, 34, -38, -130, 16, -900],
      [-650, 2, -2330, -650, 120, -2700],
      [420, 40, -500, -200, 30, -800],
      [0, 2, -1000, 0, 15, -1090],
    ];
    for (const [x, y, z, tx, ty, tz] of warm) {
      cam.position.set(x, y, z);
      cam.lookAt(tx, ty, tz);
      cam.updateMatrixWorld();
      this.city.update(0.016, 0, this.cityEnv(cam.position));
      this.tod.update(0, cam);
      await this.pipeline.renderer.compileAsync(this.scene, cam);
      this.pipeline.render(0.016);
      this.shell.setLoading(0.86 + 0.13 * ((warm.indexOf([x, y, z, tx, ty, tz]) + 1) / warm.length));
      await new Promise((r) => setTimeout(r, 0));
    }
    // the particles' two homes: the letters, and the city's lines as seen from the wide view
    cam.position.copy(GRAND_VIEW.pos);
    cam.lookAt(GRAND_VIEW.target);
    cam.fov = GRAND_VIEW.fov;
    cam.updateProjectionMatrix();
    cam.updateMatrixWorld();
    this.city.update(0.016, 0, this.cityEnv(cam.position));
    const edges = captureEdges(this.pipeline.renderer, this.city.group, cam, this.particles.count, { hide: [...this.city.water, this.particles.points, this.particles.type] });
    this.particles.setTargets(edges, cam.position);
    const tp = this.opening.typePlacement(cam);
    await this.particles.setType({ title: 'PARALLAX', line: 'Architecture is not meant to grab our attention but to seduce our emotions.' }, tp.place, tp.width);
    this.particles.setPixelRatio(this.pipeline.renderer.getPixelRatio(), cam);
    this.applyOpening(this.opening.update(0, cam, this.rig.fovFor(cam.aspect)));
    this.tod.update(0, cam);
    this.shell.setLoading(1);
    this.state = 'entry';
    this.loop();
    let resume = false;
    try {
      resume = sessionStorage.getItem('parallax.resume') === '1';
      sessionStorage.removeItem('parallax.resume');
    } catch {
      /* storage unavailable */
    }
    if (DEBUG.autoplay || resume) this.enter(false);
    else this.shell.ready();
  }

  /** the walking pose at the head of the boulevard; the opening ends exactly on it */
  private handoffPose(): { pos: Vector3; quat: Quaternion } {
    const r = this.rig.routes.boulevard;
    const s = sAtZ(HANDOFF_Z);
    const g = r.gazeAt(s);
    const quat = new Quaternion().setFromEuler(new Euler(g.pitch, r.yawAt(s) + g.yaw, 0, 'YXZ'));
    return { pos: r.pointAt(s), quat };
  }

  private newOpening(): Intro {
    return new Intro(this.filmDuration, this.handoffPose(), this.rig.reducedMotion);
  }

  /** the opening's state onto the scene: sky darkness, the reveal wavefront, the dust and the type */
  private applyOpening(st: ReturnType<Intro['update']>): void {
    this.tod.setDark(st.dark);
    REVEAL.pxRevP.value.y = 1;
    REVEAL.pxRevP.value.x = st.revealW;
    REVEAL.pxRev.value.set(GRAND_VIEW.revealFrom.x, GRAND_VIEW.revealFrom.y, GRAND_VIEW.revealFrom.z, st.revealR);
    this.particles.set({ ...st.particles, time: this.opening.time, revR: st.revealR, revW: st.revealW, revC: GRAND_VIEW.revealFrom, fwd: this.v.copy(GRAND_VIEW.target).sub(GRAND_VIEW.pos) });
    this.particles.points.visible = st.particles.opacity > 0.001;
    this.particles.type.visible = st.particles.title + st.particles.line > 0.001;
    this.materialize.paused = true;
    this.materialize.gateByWavefront(GRAND_VIEW.revealFrom, st.revealR, st.revealW);
    const p = st.particles;
    this.audio.dust(p.opacity * (p.dis > 0 ? 1 - p.form * 0.6 : 0.15));
  }

  /** the city fully real, the opening's layers gone */
  private clearOpening(): void {
    this.tod.setDark(0);
    REVEAL.pxRevP.value.y = 0;
    this.particles.points.visible = false;
    this.particles.type.visible = false;
    this.materialize.paused = false;
    this.materialize.gateByWavefront(null);
    this.audio.dust(0);
    this.film.hide();
  }

  private cityEnv(camera: Vector3) {
    return {
      night: this.tod.night,
      interiors: this.tod.interiors,
      sunDir: this.tod.sunDir,
      sunColor: this.tod.sun.color,
      sunIntensity: this.tod.sun.intensity,
      sky: this.tod.hemi.color,
      ground: this.tod.hemi.groundColor,
      camera,
    };
  }

  private enter(sound: boolean): void {
    if (this.state !== 'entry') return;
    if (sound) {
      this.audio.start().then(() => {
        this.soundOn = this.audio.running;
        this.shell.setSound(this.soundOn);
        if (this.soundOn) this.audio.playNarration('opening');
      });
    }
    this.shell.setSound(sound);
    this.shell.hideEntry();
    this.state = 'opening';
    this.opening = this.newOpening();
    if (this.opening.film > 0) void this.film.play(sound);
    if (DEBUG.skip || DEBUG.at !== null) this.skipOpening();
  }

  // ------------------------------------------------------------------ opening
  private skipOpening(): void {
    if (this.state !== 'opening') return;
    this.audio.stopNarration();
    this.opening.skipToEnd();
    this.clearOpening();
    this.fadeTo(0, 0.01);
    this.endOpening();
    this.fadeTo(1, 1.4);
  }

  private endOpening(): void {
    this.state = 'explore';
    this.clearOpening();
    try {
      sessionStorage.setItem('parallax.seen', '1');
    } catch {
      /* storage unavailable */
    }
    this.rig.resize(this.rig.camera.aspect);
    const startS = DEBUG.at !== null ? clamp(DEBUG.at, 0, 1) * this.rig.routes.boulevard.length : sAtZ(HANDOFF_Z);
    this.rig.placeOnRoute('boulevard', startS);
    this.tod.ambientScale = 1;
    this.tod.exposureScale = 1;
    this.pipeline.grade.uniforms.letterbox.value = 0;
    this.shell.opening(0, false);
    if (!DEBUG.noHud) this.shell.showHud();
  }

  private replayIntro(): void {
    this.shell.closeProject();
    this.shell.hideHud();
    this.opening = this.newOpening();
    this.rig.mode = 'scripted';
    this.revealed = false;
    this.state = 'opening';
    // replay: the transformable buildings return to their drawings
    this.materialize.reset();
    if (this.opening.film > 0) void this.film.play(this.soundOn);
    if (this.soundOn) this.audio.playNarration('opening');
  }

  // ------------------------------------------------------------------ navigation
  private fadeTo(to: number, dur: number, then?: () => void): void {
    this.fadeOverride = { from: this.fade, to, t: 0, dur, then };
  }

  /** with reduced motion every journey is a quiet cut through darkness */
  private cut(fn: () => void): void {
    this.fadeTo(0, 0.35, () => {
      fn();
      this.fadeTo(1, 0.6);
    });
  }

  /** glide along the current route, or fly to another route */
  private travel(route: RouteId, s: number, done?: () => void): void {
    this.stash = null;
    if (this.reduced) {
      this.cut(() => {
        this.rig.placeOnRoute(route, s);
        done?.();
      });
      return;
    }
    const sameRoute = route === this.rig.routeId && (this.rig.mode === 'route' || this.rig.mode === 'travel');
    if (sameRoute && Math.abs(s - this.rig.s.value) < 260) {
      this.rig.travelTo(route, s, done);
      return;
    }
    this.city.prepare(this.rig.routes[route].pointAt(s));
    this.rig.flyToRoute(route, s, done);
  }

  /** a registered destination: a district, a place, or a composed view */
  private goTo(id: string): void {
    const d = destinationById(id);
    if (!d) return;
    this.shell.closeProject();
    this.currentViewpoint = null;
    // a second request during a flight interrupts it: arrive at once through a short fade
    if (this.rig.inTransit) {
      this.fadeTo(0, 0.25, () => {
        this.rig.finishTransit();
        this.goTo(id);
        this.fadeTo(1, 0.5);
      });
      return;
    }
    const arrive = () => {
      this.shell.announce(d.description);
      if (d.project) this.openProject(d.project);
    };
    if (d.route) this.travel(d.route.id, d.route.s, arrive);
    else if (d.view) {
      const pos = new Vector3(...d.view.pos);
      const target = new Vector3(...d.view.target);
      this.city.prepare(pos);
      if (this.rig.mode !== 'focus') this.stash = { route: this.rig.routeId, s: this.rig.s.value };
      if (this.reduced) this.cut(() => this.rig.focus(pos, target, arrive, true));
      else this.rig.flyToPose(pos, target, arrive);
    }
  }

  private travelToChapter(id: ChapterId): void {
    const dest = chapterDestination[id];
    if (dest) this.goTo(dest);
  }

  private openProject(id: string): void {
    const lm = this.city.landmarks.get(id);
    const p = projectById(id);
    if (!p) return;
    if (!lm) {
      this.shell.openProject(p, false);
      return;
    }
    const here = this.rig.mode === 'focus' ? null : { route: this.rig.routeId, s: this.rig.s.value };
    const far = !here || here.route !== lm.route || Math.abs(here.s - lm.s) > 170;
    if (far && this.rig.mode !== 'focus') {
      this.travel(lm.route, Math.max(0, Math.min(this.rig.routes[lm.route].length, lm.s - 26)), () => this.shell.openProject(p, true));
    } else this.shell.openProject(p, true);
  }

  private approach(id: string): void {
    const lm = this.city.landmarks.get(id);
    if (!lm) return;
    if (this.rig.mode !== 'focus') this.stash = { route: this.rig.routeId, s: this.rig.s.value };
    this.city.prepare(lm.view.pos);
    const go = () => this.rig.focus(lm.view.pos, lm.view.target);
    if (this.reduced) this.cut(() => {
      go();
    });
    else go();
  }

  /** Go to one of a project's named viewpoints. Interiors and roofs are reached by a cut through
   * darkness (a flight would pass through walls); exterior views by the usual eased flight. */
  private visit(id: string, viewpoint: string): void {
    const lm = this.city.landmarks.get(id);
    const vp = lm?.viewpoints?.find((v) => v.id === viewpoint);
    if (!lm || !vp) return;
    if (this.rig.mode !== 'focus') this.stash = { route: this.rig.routeId, s: this.rig.s.value };
    const inside = vp.kind !== 'exterior' || this.currentViewpoint?.kind === 'interior' || this.currentViewpoint?.kind === 'rooftop';
    this.currentViewpoint = vp;
    const arrive = () => {
      if (vp.completeness === 'partial' && vp.note) this.shell.notice(vp.note, 7000);
    };
    if (inside || this.reduced) this.cut(() => this.rig.focus(vp.pos, vp.target, arrive, true));
    else this.rig.focus(vp.pos, vp.target, arrive);
  }

  private leaveFocus(): void {
    this.currentViewpoint = null;
    const st = this.stash ?? { route: this.rig.routeId, s: this.rig.s.value };
    this.stash = null;
    this.shell.closeProject();
    if (this.reduced) this.cut(() => this.rig.placeOnRoute(st.route, st.s));
    else this.rig.returnTo(st.route, st.s);
  }

  private toggleSound(): void {
    if (!this.audio.ctx) {
      this.audio.start().then(() => {
        this.soundOn = this.audio.running;
        this.audio.setMuted(false);
        this.film.setMuted(!this.soundOn);
        this.shell.setSound(this.soundOn);
      });
      return;
    }
    this.soundOn = !this.soundOn;
    this.audio.setMuted(!this.soundOn);
    this.film.setMuted(!this.soundOn);
    if (this.soundOn) this.audio.ctx.resume();
    this.shell.setSound(this.soundOn);
    this.saveSettings();
  }

  private pick(x: number, y: number): void {
    this.ndc.set((x / innerWidth) * 2 - 1, -(y / innerHeight) * 2 + 1);
    this.raycaster.setFromCamera(this.ndc, this.rig.camera);
    this.raycaster.far = 900;
    const hit = this.raycaster.intersectObjects(this.city.pickables, false)[0];
    const id = hit?.object.userData.projectId as string | undefined;
    if (id) this.openProject(id);
  }

  private onKey(e: KeyboardEvent): boolean {
    if (e.key === 'Escape') {
      if (this.rig.inTransit) {
        this.fadeTo(0, 0.25, () => {
          this.rig.finishTransit();
          this.fadeTo(1, 0.5);
        });
        return true;
      }
      if (this.shell.overlayOpen) this.shell.closeOverlay();
      else if (this.shell.panelOpen) this.shell.closeProject();
      else if (this.rig.mode === 'focus') this.leaveFocus();
      else return false;
      return true;
    }
    const tag = (e.target as HTMLElement)?.tagName;
    if (tag === 'INPUT' || tag === 'SELECT') return false;
    if (this.state === 'opening' && (e.code === 'Space' || e.code === 'Enter')) {
      e.preventDefault();
      this.skipOpening();
      return true;
    }
    if (this.state !== 'explore' || e.metaKey || e.ctrlKey || e.altKey) return false;
    if (e.code === 'KeyI') {
      this.shell.overlayOpen ? this.shell.closeOverlay() : this.shell.openIndex();
      return true;
    }
    if (e.code === 'KeyM') {
      this.toggleSound();
      return true;
    }
    // 1–4: the districts
    const n = ['Digit1', 'Digit2', 'Digit3', 'Digit4'].indexOf(e.code);
    if (n >= 0) {
      this.goTo(DISTRICT_NAV[n]);
      return true;
    }
    return false;
  }

  // ------------------------------------------------------------------ settings
  private loadSettings(): void {
    try {
      const s = JSON.parse(localStorage.getItem(SETTINGS_KEY) ?? 'null');
      if (s) {
        Object.assign(this.audio.levels, s.levels ?? {});
        this.audio.captionsOn = s.captions ?? true;
        if (typeof s.reduced === 'boolean') this.reduced = s.reduced;
      }
    } catch {
      /* first visit or storage unavailable */
    }
  }

  private saveSettings(): void {
    try {
      localStorage.setItem(SETTINGS_KEY, JSON.stringify({ levels: this.audio.levels, captions: this.audio.captionsOn, reduced: this.reduced }));
    } catch {
      /* storage unavailable */
    }
  }

  settingsState() {
    return { levels: { ...this.audio.levels }, captions: this.audio.captionsOn, reduced: this.reduced, quality: this.qualityPref };
  }

  // ------------------------------------------------------------------ frame
  private resize(): void {
    this.rig.resize(innerWidth / innerHeight);
    this.pipeline.resize();
  }

  private loop = (): void => {
    requestAnimationFrame(this.loop);
    const now = performance.now();
    const raw = (now - this.last) / 1000;
    this.last = now;
    const dt = Math.min(raw, 1 / 15);
    if (this.state === 'entry') {
      // warm the GPU behind the entry screen (uploads, shadow maps), then rest
      if (this.warmFrames++ < 4) this.pipeline.render(dt);
      return;
    }
    if (this.state === 'loading') return;
    this.time += dt;
    if (this.qualityPref === 'auto') this.adaptive.sample(raw);
    this.frame(dt);
    if (this.fpsEl) {
      this.fpsAcc.t += raw;
      this.fpsAcc.n++;
      if (this.fpsAcc.t > 0.5) {
        this.fpsEl.textContent = `${Math.round(this.fpsAcc.n / this.fpsAcc.t)} fps · ${this.pipeline.quality.tier} · ${(this.adaptive.scale * 100).toFixed(0)}% · ${this.pipeline.renderer.info.render.calls} calls`;
        this.fpsAcc = { t: 0, n: 0 };
      }
    }
  };

  /** permanent dusk: a position on the boulevard is a moment of dusk; the other districts hold their own */
  private duskFor(route: RouteId, pos: Vector3): number {
    const boulevard = piecewise(DUSK_JOURNEY, clamp(sAtZ(Math.min(pos.z, 0)) / this.rig.routes.boulevard.length, 0, 1));
    if (route === 'downtown' || pos.z < -1900) return DUSK_DOWNTOWN;
    if (route === 'residential' || pos.x > 240) return DUSK_HILLS;
    return boulevard;
  }

  private frame(dt: number): void {
    const cam = this.rig.camera;
    let fade = 1;
    let skipRender = false;

    if (this.state === 'opening') {
      // the film's own clock leads while it plays, so a slow decode never desynchronises the handoff
      if (this.opening.inFilm && this.film.playing) this.opening.time = Math.max(this.opening.time, this.film.time) - dt;
      const st = this.opening.update(dt, cam, this.rig.fovFor(cam.aspect));
      fade = st.fade;
      this.elevation = DUSK_JOURNEY[0][1];
      this.tod.ambientScale = 1;
      this.tod.exposureScale = 1;
      this.pipeline.grade.uniforms.letterbox.value = 0;
      this.applyOpening(st);
      if (!st.film) this.film.hide();
      this.shell.opening(0, this.opening.time > 1.0 && !st.done);
      if (!this.revealed && this.opening.time > this.opening.film + 10) {
        this.revealed = true;
        this.audio.revealTone();
      }
      if (st.done) this.endOpening();
      else if (st.film) skipRender = true;
    } else {
      this.input.update(dt);
      this.rig.update(dt);
      // dusk eases between districts over a few seconds, never jumps
      this.elevation = damp(this.elevation, this.duskFor(this.rig.routeId, cam.position), 0.8, dt);
      this.materialize.update(dt, cam.position);
    }

    if (this.fadeOverride) {
      const f = this.fadeOverride;
      f.t = Math.min(1, f.t + dt / Math.max(0.001, f.dur));
      this.fade = f.from + (f.to - f.from) * f.t;
      if (f.t >= 1) {
        this.fadeOverride = null;
        f.then?.();
      }
    } else this.fade = fade;
    this.pipeline.grade.uniforms.fade.value = Math.min(this.fade, fade);

    // light and time
    if (DEBUG.hour !== null && this.state === 'explore') this.tod.setHour(DEBUG.hour);
    else if (DEBUG.elev !== null && this.state === 'explore') this.tod.setElevation(DEBUG.elev);
    else this.tod.setElevation(this.elevation);
    this.tod.followShadow(this.rig.focusPoint(this.focusV), 110);
    this.tod.update(dt, cam);
    this.lib.setNight(this.tod.interiors);
    this.pipeline.renderer.toneMappingExposure = this.tod.exposure * this.tod.exposureScale;
    this.pipeline.bloom.strength = this.tod.bloomStrength;
    this.pipeline.bloom.threshold = this.tod.bloomThreshold;
    this.city.update(dt, this.time, this.cityEnv(cam.position));

    // sound follows the districts
    const route = this.rig.routeId;
    const chapter = this.state === 'opening' ? CHAPTERS[0] : chapterAt(route, this.rig.s.value);
    this.audio.setZone(AudioEngine.zoneFor(chapter.id, this.tod.night));
    this.audio.update();

    if (this.state === 'explore') {
      const mode = this.rig.mode === 'focus' ? 'focus' : this.rig.mode === 'route' || this.rig.mode === 'travel' ? 'route' : 'other';
      this.shell.updateHud({
        chapter: chapter.name,
        time: formatSolarTime(this.tod.hour),
        district: this.rig.inTransit ? null : districtAt(route, this.rig.s.value),
        mode,
      });
      this.updateLabels();
    }
    // while the film is on screen the city is not drawn: the decoder has the machine to itself
    if (skipRender) return;
    const pr = this.pipeline.renderer.getPixelRatio();
    updateRevealCamera(cam, Math.floor(innerWidth * pr), Math.floor(innerHeight * pr));
    this.pipeline.render(dt);
  }

  private updateLabels(): void {
    const cam = this.rig.camera;
    const list: LabelView[] = [];
    const moving = this.rig.mode === 'transit' || this.rig.mode === 'travel';
    const push = (id: string, name: string, type: string, anchor: Vector3, maxD: number, route = false) => {
      const d = anchor.distanceTo(cam.position);
      this.v.copy(anchor).project(cam);
      const inFront = this.v.z < 1 && this.v.z > -1;
      const x = (this.v.x * 0.5 + 0.5) * innerWidth;
      const y = (-this.v.y * 0.5 + 0.5) * innerHeight;
      const onScreen = inFront && x > 20 && x < innerWidth - 140 && y > 60 && y < innerHeight - 90;
      list.push({ id, name, type, x, y, d, on: !moving && onScreen && d < maxD && d > 3, route });
    };
    for (const lm of this.city.landmarks.values()) {
      const pl = lm.project;
      push(pl.id, pl.info.name, pl.status === 'professional' ? `${pl.info.typology} · approximate reconstruction` : pl.info.typology, lm.anchor, 240);
    }
    this.shell.updateLabels(list);
  }

  get landmarks(): Map<string, Landmark> {
    return this.city.landmarks;
  }
}
