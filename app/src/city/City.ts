import {
  Color,
  Group,
  Mesh,
  MeshStandardMaterial,
  PlaneGeometry,
  SpotLight,
  Vector3,
  type Object3D,
  type Scene,
  type ShaderMaterial,
} from 'three';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import { Water } from 'three/examples/jsm/objects/Water.js';
import { Builder } from '../architecture/kit';
import { GENERATORS, type GenResult } from '../architecture/registry';
import { buildMeridian, buildThreshold, WALL, type LightBlade } from '../architecture/generators/meridian';
import { buildMuseum, MUSEUM } from '../architecture/generators/museum';
import { EYE_HEIGHT } from '../config/experience';
import type { QualityProfile } from '../config/quality';
import type { MaterialLibrary } from '../materials/library';
import { VISIBLE_PROJECTS, type Project } from '../content/projects';
import { parcel as parcelById, routeDistance, ROUTES, type RouteId } from './masterplan';
import { Landscape, type TreeSpot } from './landscape';
import { People, type Walk } from './people';
import { StreetLights } from './streetlights';
import { Signage } from './signage';
import { buildFabric, buildMetropolis, buildMountains } from './context';

export interface Landmark {
  project: Project;
  route: RouteId;
  /** distance along route nearest the sign */
  s: number;
  anchor: Vector3;
  focus: Vector3;
  view: { pos: Vector3; target: Vector3 };
  height: number;
}

const WATER_Y = 0.03;

export class City {
  readonly group = new Group();
  readonly landmarks = new Map<string, Landmark>();
  readonly pickables: Object3D[] = [];
  blade!: LightBlade;
  private water!: Mesh;
  private landscape!: Landscape;
  private people!: People;
  private lights!: StreetLights;
  private signage!: Signage;
  private metropolis!: MeshStandardMaterial;
  private spots: SpotLight[] = [];
  private trees: TreeSpot[] = [];
  private pendingModels: Array<{ project: Project; group: Group; at: Vector3 }> = [];

  constructor(private scene: Scene, private lib: MaterialLibrary, private q: QualityProfile) {
    this.group.name = 'city';
    scene.add(this.group);
  }

  /** Build the core city. Heavy steps yield so the loading indicator can breathe. */
  async build(onProgress: (f: number) => void): Promise<void> {
    const steps: Array<() => void> = [
      () => this.buildGround(),
      () => this.buildWater(),
      () => this.buildSite(),
      () => this.buildProjects(),
      () => this.buildFabric(),
      () => this.buildLandscape(),
      () => this.buildLights(),
      () => this.buildPeople(),
      () => {
        this.metropolis = buildMetropolis(this.scene);
        buildMountains(this.scene);
      },
    ];
    for (let i = 0; i < steps.length; i++) {
      steps[i]();
      onProgress((i + 1) / steps.length);
      await new Promise((r) => setTimeout(r, 0));
    }
  }

  // ---------------------------------------------------------------- ground
  private buildGround(): void {
    const outer = new Mesh(new PlaneGeometry(16000, 16000), this.lib.get('grass'));
    outer.rotation.x = -Math.PI / 2;
    outer.position.y = -0.6;
    outer.receiveShadow = true;
    // metre UVs for the outer plane
    const uv = outer.geometry.getAttribute('uv');
    for (let i = 0; i < uv.count; i++) uv.setXY(i, (uv.getX(i) - 0.5) * 16000, (uv.getY(i) - 0.5) * 16000);
    this.group.add(outer);

    // Ground is built as solid layers so that no two materials ever compete for the same depth:
    // a paved urban base and a green base (0.6 m deep), then finishes laid over them with a
    // polygon offset. (Coplanar surfaces a few centimetres apart flicker on some GPUs.)
    const b = new Builder(this.lib);
    const T = 0.05;
    const pave = (x0: number, z0: number, x1: number, z1: number, mat: 'paving' | 'travertine' | 'gravel' | 'basalt' | 'grass' = 'paving', t = T) => b.span(mat, x0, -0.6, z0, x1, t, z1);
    b.span('paving', -560, -0.6, 120, 560, 0, -722);
    b.span('grass', -560, -0.6, -722, 560, 0, -1300);
    // Meridian plaza and the dark field west of the wall
    pave(-36, 21, 36, -46, 'travertine');
    pave(-120, 60, -36, -46, 'gravel', 0.03);
    // Threshold passage
    pave(-30, -46, 30, -95);
    // Skyline: promenade between two water channels
    pave(-4, -95, 4, -340);
    pave(-38, -95, -10, -340);
    pave(10, -95, 38, -340);
    pave(-10, -95, 10, -100);
    pave(-10, -330, 10, -340);
    for (const sx of [-1, 1]) {
      b.span('basalt', sx * 3.6, 0, -100, sx * 4.2, 0.22, -330);
      b.span('basalt', sx * 9.8, 0, -100, sx * 10.4, 0.22, -330);
      b.span('basalt', sx * 3.6, 0, -99.4, sx * 10.4, 0.22, -100);
      b.span('basalt', sx * 3.6, 0, -330, sx * 10.4, 0.22, -330.6);
    }
    // Arcade and Forum
    pave(-30, -340, 30, -722);
    // the Residential Lane
    pave(22, -423, 290, -437);
    pave(22, -437, 290, -480, 'gravel', 0.03);
    pave(22, -380, 290, -423, 'gravel', 0.03);
    // Garden: a gravel walk between lawns, travertine edges
    pave(-5.5, -722, 5.5, -892, 'gravel', 0.04);
    b.span('travertine', -5.9, 0, -722, -5.5, 0.12, -892);
    b.span('travertine', 5.5, 0, -722, 5.9, 0.12, -892);
    // Museum precinct: entry terrace, the pool coping, the causeway
    pave(-110, -892, 110, -906, 'travertine');
    pave(-110, -906, -96.6, -1094, 'travertine');
    pave(96.6, -906, 110, -1094, 'travertine');
    pave(-110, -1086.6, 110, MUSEUM.front, 'travertine');
    b.span('basalt', -96.6, 0, -905.4, 96.6, 0.2, -906);
    b.span('basalt', -96.6, 0, -1086, 96.6, 0.2, -1086.6);
    b.span('basalt', -96.6, 0, -906, -96, 0.2, -1086);
    b.span('basalt', 96, 0, -906, 96.6, 0.2, -1086);
    b.span('basalt', -2.1, 0, -906, 2.1, 0.16, -1086); // the causeway: 4.2 m across the water
    const g = b.build('ground', { cast: false, receive: true });
    for (const m of g.children as Mesh[]) {
      if (m.name.endsWith(':paving')) continue; // identical to the base: no offset needed
      const mat = (m.material as MeshStandardMaterial).clone();
      mat.polygonOffset = true;
      mat.polygonOffsetFactor = -1;
      mat.polygonOffsetUnits = -4;
      m.material = mat;
    }
    this.group.add(g);
  }

  private buildWater(): void {
    const rects: Array<[number, number, number, number]> = [
      [-10, -100, -4, -330],
      [4, -100, 10, -330],
      [-96, -906, -2.1, -1086],
      [2.1, -906, 96, -1086],
    ];
    const geos = rects.map(([x0, z0, x1, z1]) => {
      const p = new PlaneGeometry(Math.abs(x1 - x0), Math.abs(z1 - z0));
      // plane in XY; after the mesh's −90° X rotation, local y → world −z
      p.translate((x0 + x1) / 2, -(z0 + z1) / 2, 0);
      return p;
    });
    const geo = mergeGeometries(geos)!;
    if (this.q.waterReflections) {
      const normals = this.lib.sets.get('water')!.normalMap;
      normals.repeat.set(1, 1);
      const w = new Water(geo, {
        textureWidth: this.q.waterResolution,
        textureHeight: this.q.waterResolution,
        waterNormals: normals,
        sunDirection: new Vector3(0, 1, 0),
        sunColor: 0xffffff,
        waterColor: 0x06090b,
        distortionScale: 0.55,
        fog: true,
      });
      (w.material as ShaderMaterial).uniforms.size.value = 3.2;
      this.water = w;
    } else {
      this.water = new Mesh(geo, new MeshStandardMaterial({ color: new Color(0.02, 0.026, 0.03), roughness: 0.08, metalness: 0.1, envMapIntensity: 1.4, emissive: new Color(1.0, 0.72, 0.46), emissiveIntensity: 0 }));
    }
    const wm = this.water.material as MeshStandardMaterial;
    wm.polygonOffset = true;
    wm.polygonOffsetFactor = -1;
    wm.polygonOffsetUnits = -4;
    this.water.rotation.x = -Math.PI / 2;
    this.water.position.y = WATER_Y;
    this.water.receiveShadow = true;
    this.water.name = 'water';
    this.group.add(this.water);
  }

  // ---------------------------------------------------------------- site architecture
  private buildSite(): void {
    const m = buildMeridian(this.lib);
    this.blade = m.blade;
    this.tag(m.group, 'meridian-wall');
    this.group.add(m.group);
    const th = buildThreshold(this.lib);
    this.tag(th, 'threshold');
    this.group.add(th);
    const mu = buildMuseum({ lib: this.lib, parcel: parcelById('SKY-W1'), footprint: { width: 0, depth: 0 }, params: {} });
    this.tag(mu.group, 'museum');
    this.group.add(mu.group);

    // the museum washed from the water's edge at night
    for (const sx of [-1, 1]) {
      // grazing washes from the foot of the façade: light rakes up the board-formed concrete
      const sp = new SpotLight(0xffd6a8, 0, 90, 1.05, 1, 1.4);
      sp.position.set(sx * 48, 0.3, MUSEUM.front + 3.2);
      sp.target.position.set(sx * 48, 30, MUSEUM.front - 1);
      sp.castShadow = false;
      this.group.add(sp, sp.target);
      this.spots.push(sp);
    }

    const eye = EYE_HEIGHT;
    this.addLandmark('meridian-wall', 'boulevard', new Vector3(WALL.x, 7, -10), { pos: new Vector3(4, eye, -6), target: new Vector3(WALL.x, 6.5, -14) }, WALL.height);
    this.addLandmark('threshold', 'boulevard', new Vector3(0, 17, -74), { pos: new Vector3(0, eye, -40), target: new Vector3(0, 14, -74) }, 34);
    this.addLandmark('museum', 'boulevard', new Vector3(0, 16, MUSEUM.front), { pos: new Vector3(0, eye, -1052), target: new Vector3(0, 15, MUSEUM.front) }, MUSEUM.massTop);
  }

  private tag(obj: Object3D, id: string): void {
    obj.traverse((o) => {
      o.userData.projectId = id;
      if ((o as Mesh).isMesh) this.pickables.push(o);
    });
  }

  private addLandmark(id: string, route: RouteId, focus: Vector3, view: Landmark['view'], height: number): void {
    const project = VISIBLE_PROJECTS.find((p) => p.id === id);
    if (!project) return;
    const sign = project.sign ?? (project.parcel ? parcelById(project.parcel).sign : [focus.x, focus.z]);
    const s = routeDistance(route, sign[0], sign[1]);
    this.landmarks.set(id, { project, route, s, anchor: new Vector3(sign[0], 2.75, sign[1]), focus, view, height });
  }

  // ---------------------------------------------------------------- projects
  private buildProjects(): void {
    this.signage = new Signage(this.lib.get('signFace') as MeshStandardMaterial);
    this.group.add(this.signage.group);
    for (const p of VISIBLE_PROJECTS) {
      if (p.generator) this.buildProject(p);
      this.placeSign(p);
    }
    for (const s of this.signage.signs) this.pickables.push(s.mesh);
  }

  private buildProject(p: Project): void {
    const gen = GENERATORS[p.generator!];
    const parcel = p.parcel ? parcelById(p.parcel) : null;
    const rot = parcel ? parcel.rotY : (p.place?.rotY ?? 0);
    const footprint = parcel
      ? Math.abs(Math.sin(parcel.rotY)) > 0.5
        ? { width: parcel.d, depth: parcel.w }
        : { width: parcel.w, depth: parcel.d }
      : { width: 60, depth: 60 };
    const res: GenResult = gen({ lib: this.lib, parcel: parcel ?? parcelById('FOR-E1'), footprint, params: p.params ?? {} });
    const g = res.group;
    g.position.set(parcel?.x ?? p.place?.x ?? 0, 0, parcel?.z ?? p.place?.z ?? 0);
    g.rotation.y = rot;
    g.updateMatrixWorld(true);
    this.tag(g, p.id);
    this.group.add(g);
    for (const t of res.trees ?? []) {
      const v = new Vector3(t[0], t[1], t[2]).applyMatrix4(g.matrixWorld);
      this.trees.push({ x: v.x, y: v.y, z: v.z, s: t[3], kind: t[4] });
    }
    if (p.model) this.pendingModels.push({ project: p, group: g, at: g.position.clone() });

    // landmark: focus on the building, view from the street at eye height, looking up
    const focusY = Math.min(res.height * 0.42, 60);
    const focus = new Vector3(g.position.x, focusY, g.position.z);
    const route = p.route;
    const pts = ROUTES[route].points;
    const s = routeDistance(route, g.position.x, g.position.z);
    const axis = new Vector3(pts[1][0] - pts[0][0], 0, pts[1][1] - pts[0][1]).normalize();
    const onRoute = new Vector3(pts[0][0], 0, pts[0][1]).addScaledVector(axis, s);
    const toB = new Vector3(g.position.x - onRoute.x, 0, g.position.z - onRoute.z);
    const dist = toB.length();
    toB.normalize();
    const back = Math.min(Math.max(res.height * 0.75, 24), 120);
    // stand on the street, offset back along the route so the building is seen whole
    const pos = onRoute.clone().addScaledVector(toB, Math.max(0, dist - back) * 0.35).addScaledVector(axis, -Math.min(back * 0.55, 60));
    pos.y = EYE_HEIGHT;
    if (p.id === 'canopy') {
      pos.set(0, EYE_HEIGHT, -506);
      focus.set(0, 9, -556);
    }
    this.addLandmark(p.id, route, focus, { pos, target: focus.clone() }, res.height);
  }

  private placeSign(p: Project): void {
    const at = p.sign ?? (p.parcel ? parcelById(p.parcel).sign : null);
    if (!at) return;
    const route = ROUTES[p.route];
    const [a, b] = route.points;
    const axis = [b[0] - a[0], b[1] - a[1]];
    const len = Math.hypot(axis[0], axis[1]);
    const ax = axis[0] / len;
    const az = axis[1] / len;
    // toward the route centre line + toward the approaching visitor
    const s = (at[0] - a[0]) * ax + (at[1] - a[1]) * az;
    const px = a[0] + ax * s;
    const pz = a[1] + az * s;
    let fx = px - at[0] - ax * 8;
    let fz = pz - at[1] - az * 8;
    const fl = Math.hypot(fx, fz) || 1;
    fx /= fl;
    fz /= fl;
    this.signage.add(p, at[0], at[1], [fx, fz]);
  }

  // ---------------------------------------------------------------- fabric, landscape, lights, people
  private buildFabric(): void {
    const isFree = (x: number, z: number, w: number, d: number) => {
      const x0 = x - w / 2;
      const x1 = x + w / 2;
      const z0 = z - d / 2;
      const z1 = z + d / 2;
      const hit = (ax0: number, az0: number, ax1: number, az1: number) => x0 < ax1 && x1 > ax0 && z0 < az1 && z1 > az0;
      if (hit(-80, -2000, 80, 400)) return false; // boulevard corridor and frontage parcels
      if (hit(20, -500, 320, -360)) return false; // the Residential Lane
      if (z1 > -40 && x0 < -30 && x1 > -200) return false; // the open field west of the wall
      if (z < -700) return false; // garden & museum stay open to the sky
      return true;
    };
    this.group.add(buildFabric(this.lib, isFree));
  }

  private buildLandscape(): void {
    const T = this.trees;
    const add = (x: number, z: number, s: number, kind: TreeSpot['kind'], y = 0) => T.push({ x, y, z, s, kind });
    for (let z = -104; z >= -326; z -= 12) for (const sx of [-1, 1]) add(sx * 13.5, z, 1, 'canopy');
    for (let z = -348; z >= -516; z -= 12) for (const sx of [-1, 1]) if (!(sx > 0 && z < -414 && z > -446)) add(sx * 16, z, 0.95, 'canopy');
    for (let z = -604; z >= -716; z -= 16) for (const sx of [-1, 1]) add(sx * 24, z, 1.05, 'canopy');
    for (let z = -728; z >= -886; z -= 6) for (const x of [7.5, 13.5, 19.5]) for (const sx of [-1, 1]) add(sx * x, z, 1.05 + (x === 7.5 ? 0.15 : 0), 'cypress');
    for (let z = -734; z >= -880; z -= 18) for (const sx of [-1, 1]) add(sx * 27, z, 1.1, 'canopy');
    for (let z = -912; z >= -1080; z -= 9) for (const sx of [-1, 1]) add(sx * 104, z, 1.2, 'cypress');
    for (let z = 14; z >= -40; z -= 13.5) add(32, z, 1.1, 'canopy');
    for (let x = 34; x <= 282; x += 16) {
      add(x, -421.5, 0.85, 'canopy');
      add(x + 8, -438.5, 0.85, 'canopy');
    }
    this.landscape = new Landscape(this.scene, T, this.q.treeDensity);
  }

  private buildLights(): void {
    const spots: Array<[number, number, number?]> = [];
    for (let z = -110; z >= -326; z -= 24) {
      spots.push([-11.4, z, Math.PI / 2]);
      spots.push([11.4, z, -Math.PI / 2]);
    }
    for (let z = -352; z >= -716; z -= 24) {
      if (z < -540 && z > -572) continue; // beneath the canopy
      spots.push([-12, z, Math.PI / 2]);
      spots.push([12, z, -Math.PI / 2]);
    }
    for (let z = -734; z >= -886; z -= 24) {
      spots.push([-4.6, z, Math.PI / 2]);
      spots.push([4.6, z, -Math.PI / 2]);
    }
    for (let x = -100; x <= 100; x += 25) spots.push([x, -899, Math.PI]);
    for (let x = 40; x <= 280; x += 24) spots.push([x, -424, Math.PI]);
    this.lights = new StreetLights(this.scene, spots, this.lib.get('bronze'), this.lib.get('lightWarm'));
  }

  private buildPeople(): void {
    const walks: Walk[] = [
      { a: [6, 12], b: [6, -40] },
      { a: [-8, -16], b: [22, -34] },
      { a: [2.2, -104], b: [2.2, -330] },
      { a: [-2.2, -330], b: [-2.2, -104] },
      { a: [22, -110], b: [22, -330] },
      { a: [-26, -110], b: [-26, -330] },
      { a: [-31.5, -352], b: [-31.5, -516] },
      { a: [31.5, -346], b: [31.5, -412] },
      { a: [6, -350], b: [6, -520] },
      { a: [-22, -600], b: [18, -650] },
      { a: [0, -600], b: [0, -716] },
      { a: [-12, -540], b: [12, -580] },
      { a: [1.5, -730], b: [1.5, -884] },
      { a: [-80, -899], b: [80, -899] },
      { a: [0, -910], b: [0, -1080] },
      { a: [40, -428], b: [280, -428] },
      { a: [-90, -902], b: [-90, -1080] },
    ];
    this.people = new People(this.scene, walks, this.q.figures);
  }

  // ---------------------------------------------------------------- frame update
  update(dt: number, time: number, env: { night: number; sunDir: Vector3; sunColor: Color; sunIntensity: number; camera: Vector3 }): void {
    this.landscape.update(time);
    this.people.update(dt, time);
    this.lights.setNight(env.night);
    this.signage.setNight(env.night);
    this.metropolis.emissiveIntensity = 0.02 + env.night * 2.2;
    for (const s of this.spots) s.intensity = env.night * 520;
    // without planar reflections, a faint warm sheen stands in for the lit city mirrored at night
    if (!this.q.waterReflections) (this.water.material as MeshStandardMaterial).emissiveIntensity = env.night * 0.035;
    if (this.water instanceof Water) {
      const u = (this.water.material as ShaderMaterial).uniforms;
      u.time.value += dt * 0.22;
      u.sunDirection.value.copy(env.sunDir);
      u.sunColor.value.copy(env.sunColor).multiplyScalar(Math.min(1, env.sunIntensity / 3));
    }
    if (this.pendingModels.length) this.loadNearbyModels(env.camera);
  }

  /** Lazy GLB replacement: when the visitor comes within range, the real model replaces the study. */
  private async loadNearbyModels(cam: Vector3): Promise<void> {
    const near = this.pendingModels.filter((m) => m.at.distanceTo(cam) < 650);
    if (!near.length) return;
    this.pendingModels = this.pendingModels.filter((m) => !near.includes(m));
    const { GLTFLoader } = await import('three/examples/jsm/loaders/GLTFLoader.js');
    const loader = new GLTFLoader();
    for (const m of near) {
      loader.load(
        `./models/${m.project.model}`,
        (gltf) => {
          const root = gltf.scene;
          root.traverse((o) => {
            if ((o as Mesh).isMesh) {
              o.castShadow = o.receiveShadow = true;
            }
          });
          root.position.copy(m.group.position);
          root.rotation.copy(m.group.rotation);
          this.tag(root, m.project.id);
          this.group.remove(m.group);
          this.group.add(root);
        },
        undefined,
        () => console.warn(`[PARALLAX] model ${m.project.model} unavailable — keeping the study`),
      );
    }
  }
}
