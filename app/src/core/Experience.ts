import { Raycaster, Scene, Vector2, Vector3 } from 'three';
import { Pipeline } from './Pipeline';
import { clamp, piecewise, smoothstep } from './math';
import { DEBUG } from '../config/experience';
import { DUSK_JOURNEY } from '../config/environment';
import { AdaptiveResolution, profileFor, type QualityProfile, type QualityTier } from '../config/quality';
import { MaterialLibrary } from '../materials/library';
import { TimeOfDay } from '../lighting/TimeOfDay';
import { formatSolarTime } from '../lighting/solar';
import { City, type Landmark } from '../city/City';
import { CHAPTERS, chapterAt, ROUTES, sAtZ, type ChapterId, type RouteId } from '../city/masterplan';
import { CameraRig } from '../camera/CameraRig';
import { Input } from '../camera/Input';
import { DRAW_ORIGIN, OpeningSequence } from '../camera/OpeningSequence';
import { Wireframe } from '../city/wireframe';
import { AudioEngine } from '../audio/AudioEngine';
import { Shell, type LabelView } from '../ui/Shell';
import { projectById } from '../content/projects';

type State = 'loading' | 'entry' | 'opening' | 'explore';

const LANE_JUNCTION_S = ROUTES.residential.junction!.s;
const LANE_ANCHOR = new Vector3(30, 3.2, -430);
const SETTINGS_KEY = 'parallax.settings';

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
  private opening = new OpeningSequence();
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
  private wire: Wireframe | null = null;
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
      travelToProgress: (p) => this.travel('boulevard', p * this.rig.routes.boulevard.length),
      takeLane: () => this.takeLane(),
      returnToBoulevard: () => this.travel('boulevard', LANE_JUNCTION_S),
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
    await this.lib.build(this.pipeline.quality, P(0, 0.55));
    await this.city.build(P(0.55, 0.92));
    this.resize();
    // the drawn city of the opening: edges of the architecture around the wall and the threshold
    this.wire = new Wireframe(this.city.group, new Vector3(0, 0, -45), 140);
    this.scene.add(this.wire.lines);
    // place the camera at the first frame of the opening and compile every shader now
    this.opening = new OpeningSequence(this.rig.reducedMotion);
    this.opening.update(0, this.rig.camera, this.baseFov());
    this.tod.setElevation(DUSK_JOURNEY[0][1]);
    await this.tod.loadHdri();
    this.tod.followShadow(new Vector3(-16, 0, -10), 40);
    this.tod.update(0, this.rig.camera);
    this.pipeline.grade.uniforms.fade.value = 0;
    await this.pipeline.renderer.compileAsync(this.scene, this.rig.camera);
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
    if (DEBUG.skip || DEBUG.at !== null) this.skipOpening();
  }

  // ------------------------------------------------------------------ opening
  private skipOpening(): void {
    if (this.state !== 'opening') return;
    this.audio.stopNarration();
    this.opening.skipToEnd();
    this.fadeTo(0, 0.01);
    this.endOpening();
    this.fadeTo(1, 1.4);
  }

  private endOpening(): void {
    this.state = 'explore';
    try {
      sessionStorage.setItem('parallax.seen', '1');
    } catch {
      /* storage unavailable */
    }
    this.wire?.set(DRAW_ORIGIN, 0, 0, 0);
    this.rig.resize(this.rig.camera.aspect);
    const startS = DEBUG.at !== null ? clamp(DEBUG.at, 0, 1) * this.rig.routes.boulevard.length : sAtZ(this.opening.handoff.z);
    this.rig.placeOnRoute('boulevard', startS);
    if (DEBUG.at === null) this.rig.adoptCurrentView();
    this.tod.ambientScale = 1;
    this.tod.exposureScale = 1;
    this.pipeline.grade.uniforms.letterbox.value = 0;
    this.shell.opening(0, false);
    if (!DEBUG.noHud) this.shell.showHud();
  }

  private replayIntro(): void {
    this.shell.closeProject();
    this.shell.hideHud();
    this.opening = new OpeningSequence(this.rig.reducedMotion);
    this.rig.mode = 'scripted';
    this.revealed = false;
    this.state = 'opening';
    if (this.soundOn) this.audio.playNarration('opening');
  }

  private baseFov(): number {
    return this.rig.fovFor(this.rig.camera.aspect);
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

  private travel(route: RouteId, s: number, done?: () => void): void {
    this.stash = null;
    if (this.reduced) {
      this.cut(() => {
        this.rig.placeOnRoute(route, s);
        done?.();
      });
      return;
    }
    this.rig.travelTo(route, s, done);
  }

  private travelToChapter(id: ChapterId): void {
    const c = CHAPTERS.find((x) => x.id === id)!;
    this.shell.closeProject();
    this.travel(c.route, c.route === 'residential' ? 0 : Math.max(0, c.from + 4));
  }

  private takeLane(): void {
    this.shell.closeProject();
    this.travel('residential', 0);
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
        this.shell.setSound(this.soundOn);
      });
      return;
    }
    this.soundOn = !this.soundOn;
    this.audio.setMuted(!this.soundOn);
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

  private frame(dt: number): void {
    const cam = this.rig.camera;
    let fade = 1;
    let bladeStrength = 0;
    let elevation: number;

    if (this.state === 'opening') {
      const st = this.opening.update(dt, cam, this.baseFov());
      fade = st.fade;
      elevation = st.elevation;
      this.tod.ambientScale = st.ambient;
      this.tod.exposureScale = st.exposure;
      this.pipeline.grade.uniforms.letterbox.value = st.letterbox;
      bladeStrength = st.blade;
      if (this.wire) {
        // lines of light: constant on screen while the eye adapts, so compensate the exposure
        const exp = Math.max(0.02, this.tod.exposure * st.exposure);
        this.wire.set(DRAW_ORIGIN, st.drawFront, (st.draw * 0.9) / exp, 1);
      }
      this.shell.opening(st.title, this.opening.time > 1.5 && !st.done);
      if (!this.revealed && this.opening.time > 6.5) {
        this.revealed = true;
        this.audio.revealTone();
      }
      if (st.done) this.endOpening();
    } else {
      this.input.update(dt);
      this.rig.update(dt);
      // the passage of time follows the walk: a position on the boulevard is an hour of the day
      const onLane = cam.position.x > 24 && cam.position.z < -380 && cam.position.z > -480;
      const s = onLane ? LANE_JUNCTION_S : clamp(sAtZ(cam.position.z), 0, this.rig.routes.boulevard.length);
      elevation = piecewise(DUSK_JOURNEY, s / this.rig.routes.boulevard.length);
      // at the wall, the low sun still threads the slit
      bladeStrength = 0.7 * smoothstep(3.5, 5, elevation) * (1 - smoothstep(60, 110, Math.abs(cam.position.z + 8)));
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
    else this.tod.setElevation(elevation);
    if (this.state === 'opening') this.tod.followShadow(this.v.set(-18, 0, -14), 42);
    else this.tod.followShadow(this.rig.focusPoint(this.focusV), 95);
    this.tod.update(dt, cam);
    this.lib.setNight(this.tod.interiors);
    this.pipeline.renderer.toneMappingExposure = this.tod.exposure * this.tod.exposureScale;
    this.pipeline.bloom.strength = this.tod.bloomStrength + bladeStrength * 0.25;
    this.pipeline.bloom.threshold = this.tod.bloomThreshold;
    this.city.blade.update(this.tod.sunDir, bladeStrength);
    this.city.update(dt, this.time, { night: this.tod.night, interiors: this.tod.interiors, sunDir: this.tod.sunDir, sunColor: this.tod.sun.color, sunIntensity: this.tod.sun.intensity, camera: cam.position });

    // sound follows the chapters
    const route = this.rig.routeId;
    const chapter = this.state === 'opening' ? CHAPTERS[0] : chapterAt(route, this.rig.s.value);
    this.audio.setZone(AudioEngine.zoneFor(chapter.id, this.tod.night));
    this.audio.update();

    if (this.state === 'explore') {
      const mode = this.rig.mode === 'focus' ? 'focus' : this.rig.mode === 'route' || this.rig.mode === 'travel' ? 'route' : 'other';
      this.shell.updateHud({
        chapter: chapter.name,
        time: formatSolarTime(this.tod.hour),
        progress: route === 'boulevard' ? this.rig.progress : LANE_JUNCTION_S / this.rig.routes.boulevard.length,
        route,
        mode,
        nearLane: route === 'boulevard' && Math.abs(this.rig.s.value - LANE_JUNCTION_S) < 40,
      });
      this.updateLabels();
    }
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
      push(pl.id, pl.info.name, pl.status === 'placeholder' ? `${pl.info.typology} · placeholder` : pl.status === 'professional' ? `${pl.info.typology} · reconstruction` : pl.info.typology, lm.anchor, lm.project.chapter === 'residential' ? 70 : 150);
    }
    if (this.rig.routeId === 'boulevard') push('__lane', 'Residential Lane', 'Side street', LANE_ANCHOR, 130, true);
    this.shell.updateLabels(list);
  }

  get landmarks(): Map<string, Landmark> {
    return this.city.landmarks;
  }
}
