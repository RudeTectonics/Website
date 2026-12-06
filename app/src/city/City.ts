import {
  Color,
  Group,
  Mesh,
  MeshStandardMaterial,
  SpotLight,
  Vector3,
  type Object3D,
  type Scene,
  type ShaderMaterial,
} from 'three';
import { Water } from 'three/examples/jsm/objects/Water.js';
import { buildMuseum, MUSEUM } from '../architecture/generators/museum';
import { EYE_HEIGHT } from '../config/experience';
import type { QualityProfile } from '../config/quality';
import type { MaterialLibrary } from '../materials/library';
import { VISIBLE_PROJECTS, type Project } from '../content/projects';
import { COURT, parcel as parcelById, routeDistance, type RouteId } from './masterplan';
import { StreetLights } from './streetlights';
import { Signage } from './signage';
import { Terrain } from '../world/Terrain';
import { RoleMaterials } from '../world/materials';
import { instantiate, loadGLTF, topOf } from '../world/assets';
import { Boulevard, waterGeometry } from '../world/Boulevard';
import { Vegetation } from '../world/Vegetation';
import { Downtown } from '../world/Downtown';
import { Hillside } from '../world/Hillside';
import { buildFabric } from '../world/fabric';
import { scatterPlants } from '../world/planting';
import { clearanceAt, heightAt, registerObstacle } from '../world/heightfield';
import { setTextureAnisotropy } from '../world/textures';

export interface Landmark {
  project: Project;
  route: RouteId;
  /** distance along route nearest the sign */
  s: number;
  anchor: Vector3;
  focus: Vector3;
  /** named viewpoints in world space (from the project's data) */
  viewpoints?: Array<{ id: string; name: string; kind: string; pos: Vector3; target: Vector3; completeness: string; note?: string }>;
  /** local → world transform of the building */
  frame?: Object3D;
  view: { pos: Vector3; target: Vector3 };
  height: number;
}

const WATER_Y = 0.04;

export interface CityEnv {
  night: number;
  interiors: number;
  sunDir: Vector3;
  sunColor: Color;
  sunIntensity: number;
  sky: Color;
  ground: Color;
  camera: Vector3;
}

/**
 * THE CITY (Phase 1.2): a world of four districts on real ground (city/masterplan.ts, world/*).
 * Built in steps that yield to the loader; districts far from the eye stream their detail on approach.
 */
export class City {
  readonly group = new Group();
  readonly landmarks = new Map<string, Landmark>();
  readonly pickables: Object3D[] = [];
  readonly terrain = new Terrain();
  readonly vegetation: Vegetation;
  readonly roles: RoleMaterials;
  private boulevard!: Boulevard;
  private downtown!: Downtown;
  private hillside!: Hillside;
  readonly water: Mesh[] = [];
  private lights!: StreetLights;
  private signage!: Signage;
  private spots: SpotLight[] = [];

  constructor(private scene: Scene, private lib: MaterialLibrary, private q: QualityProfile) {
    this.group.name = 'city';
    scene.add(this.group);
    this.roles = new RoleMaterials(lib);
    this.vegetation = new Vegetation(q);
    setTextureAnisotropy(q.anisotropy);
  }

  /** the flight planner's obstacle field */
  clearance = (x: number, z: number): number => clearanceAt(x, z);

  async build(onProgress: (f: number) => void): Promise<void> {
    const steps: Array<[string, () => Promise<void> | void]> = [
      ['materials', () => this.roles.build()],
      ['sites', async () => {
        // the houses are sited first: the terrain takes the ground each was designed for
        this.hillside = new Hillside(this.roles, this.q);
        await this.hillside.plan();
      }],
      ['terrain', async () => {
        await this.terrain.build();
        this.group.add(this.terrain.group);
      }],
      ['court', () => this.buildCourt()],
      ['boulevard', () => this.buildBoulevard()],
      ['water', () => this.buildWater()],
      ['projects', () => this.buildProjects()],
      ['museum', () => this.buildMuseum()],
      ['fabric', () => {
        this.group.add(buildFabric(this.lib));
      }],
      ['downtown', async () => {
        this.downtown = new Downtown(this.roles, this.lib, this.q);
        await this.downtown.build();
        this.group.add(this.downtown.group);
      }],
      ['hillside', async () => {
        await this.hillside.build();
        this.group.add(this.hillside.group);
      }],
      ['vegetation', () => this.buildVegetation()],
      ['lights', () => this.buildLights()],
    ];
    for (let i = 0; i < steps.length; i++) {
      try {
        await steps[i][1]();
      } catch (e) {
        console.error(`[PARALLAX] city step "${steps[i][0]}" failed`, e);
      }
      onProgress((i + 1) / steps.length);
      await new Promise((r) => setTimeout(r, 0));
    }
  }

  /** bring terrain detail up around a point before the camera arrives there */
  prepare(at: Vector3): void {
    this.terrain.prepare(at, 24);
  }

  // ---------------------------------------------------------------- arrival: the Meridian Court
  private async buildCourt(): Promise<void> {
    const gltf = await loadGLTF('./models/site/meridian_court.glb');
    const court = instantiate(gltf, this.roles);
    court.position.set(0, COURT.y, 0);
    court.name = 'meridian-court';
    this.tag(court, 'meridian-court');
    this.group.add(court);
    registerObstacle(-36, -8, 36, 98, COURT.y + 15);
    this.addLandmark('meridian-court', 'boulevard', new Vector3(0, COURT.y + 4, 20), { pos: new Vector3(-3.2, COURT.y + EYE_HEIGHT, 60), target: new Vector3(0, COURT.y + 4, -20) }, 14);
  }

  private buildBoulevard(): void {
    this.boulevard = new Boulevard(this.lib);
    this.boulevard.build();
    this.group.add(this.boulevard.group);
  }

  private buildWater(): void {
    const geo = waterGeometry(this.boulevard.water);
    let water: Mesh;
    if (this.q.waterReflections) {
      const normals = this.roles.photoSet('water_normal')?.normalMap ?? this.lib.sets.get('water')!.normalMap;
      const n = normals.clone();
      n.repeat.set(1, 1);
      n.needsUpdate = true;
      const w = new Water(geo, {
        textureWidth: this.q.waterResolution,
        textureHeight: this.q.waterResolution,
        waterNormals: n,
        sunDirection: new Vector3(0, 1, 0),
        sunColor: 0xffffff,
        waterColor: 0x05080a,
        distortionScale: 0.12,
        fog: true,
      });
      (w.material as ShaderMaterial).uniforms.size.value = 1.4;
      water = w;
    } else {
      water = new Mesh(geo, new MeshStandardMaterial({ color: new Color(0.02, 0.026, 0.03), roughness: 0.06, metalness: 0.1, envMapIntensity: 1.5, emissive: new Color(1.0, 0.72, 0.46), emissiveIntensity: 0 }));
    }
    water.rotation.x = -Math.PI / 2;
    water.position.y = WATER_Y;
    water.name = 'water';
    this.water.push(water);
    this.group.add(water);
  }

  // ---------------------------------------------------------------- projects
  private async buildProjects(): Promise<void> {
    this.signage = new Signage(this.lib.get('signFace') as MeshStandardMaterial);
    this.group.add(this.signage.group);
    for (const p of VISIBLE_PROJECTS) {
      if (p.model && p.parcel) await this.placeModel(p);
      this.placeSign(p);
    }
    for (const s of this.signage.signs) this.pickables.push(s.mesh);
  }

  private async placeModel(p: Project): Promise<void> {
    const par = parcelById(p.parcel!);
    const gltf = await loadGLTF(`./${p.model}`);
    const g = instantiate(gltf, this.roles);
    g.position.set(par.x, 0, par.z);
    g.rotation.y = par.rotY;
    g.updateMatrixWorld(true);
    g.name = p.id;
    this.tag(g, p.id);
    this.group.add(g);
    const top = topOf(g);
    registerObstacle(par.x - par.w / 2, par.z - par.d / 2, par.x + par.w / 2, par.z + par.d / 2, top);
    const focus = new Vector3(par.x + par.w / 2, Math.min(top * 0.45, 30), par.z);
    this.addLandmark(p.id, p.route, focus, { pos: new Vector3(par.x + par.w / 2 + 40, EYE_HEIGHT, par.z + 30), target: focus.clone() }, top);
    if (p.viewpoints?.length) {
      const lm = this.landmarks.get(p.id)!;
      lm.frame = g;
      lm.viewpoints = p.viewpoints.map((v) => ({
        ...v,
        pos: new Vector3(...v.pos).applyMatrix4(g.matrixWorld),
        target: new Vector3(...v.target).applyMatrix4(g.matrixWorld),
      }));
      const ext = lm.viewpoints.find((v) => v.kind === 'exterior');
      if (ext) lm.view = { pos: ext.pos.clone(), target: ext.target.clone() };
    }
  }

  private buildMuseum(): void {
    const mu = buildMuseum({ lib: this.lib, parcel: parcelById('PRJ-W1'), footprint: { width: 0, depth: 0 }, params: {} });
    this.tag(mu.group, 'museum');
    this.group.add(mu.group);
    registerObstacle(-100, MUSEUM.front - 60, 100, MUSEUM.front, MUSEUM.massTop);
    for (const sx of [-1, 1]) {
      const sp = new SpotLight(0xffd6a8, 0, 90, 1.05, 1, 1.4);
      sp.position.set(sx * 48, 0.3, MUSEUM.front + 3.2);
      sp.target.position.set(sx * 48, 30, MUSEUM.front - 1);
      this.group.add(sp, sp.target);
      this.spots.push(sp);
    }
    this.addLandmark('museum', 'boulevard', new Vector3(0, 16, MUSEUM.front), { pos: new Vector3(0, EYE_HEIGHT, -1052), target: new Vector3(0, 15, MUSEUM.front) }, MUSEUM.massTop);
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
    const y = heightAt(sign[0], sign[1]);
    this.landmarks.set(id, { project, route, s, anchor: new Vector3(sign[0], y + 2.75, sign[1]), focus, view, height });
  }

  private placeSign(p: Project): void {
    const at = p.sign ?? (p.parcel ? parcelById(p.parcel).sign : null);
    if (!at) return;
    // face the boulevard axis and the approaching visitor
    let fx = -at[0];
    let fz = 8;
    const fl = Math.hypot(fx, fz) || 1;
    fx /= fl;
    fz /= fl;
    this.signage.add(p, at[0], at[1], [fx, fz]);
    const g = this.signage.group.children[this.signage.group.children.length - 1];
    if (g) g.position.y = heightAt(at[0], at[1]);
  }

  // ---------------------------------------------------------------- vegetation, lights
  private async buildVegetation(): Promise<void> {
    const ids = await this.vegetation.load();
    if (!ids.length) return;
    this.vegetation.add(scatterPlants([...this.boulevard.plantings, ...(this.downtown?.plantings ?? [])], ids));
    this.vegetation.commit();
    this.group.add(this.vegetation.group);
  }

  private buildLights(): void {
    this.lights = new StreetLights(this.scene, [...this.boulevard.lights, ...(this.downtown?.lights ?? [])], this.lib.get('steelDark'), this.lib.get('lightWarm'));
  }

  // ---------------------------------------------------------------- frame update
  update(dt: number, time: number, env: CityEnv): void {
    this.terrain.update(dt, env.camera);
    this.vegetation.update(dt, time, env.camera);
    this.vegetation.setLight(env.sunDir, env.sunColor, env.sunIntensity, env.sky, env.ground);
    this.downtown?.update(env.camera, env.night);
    this.hillside?.update(env.camera, env.night);
    this.lights?.setNight(env.night);
    this.signage?.setNight(env.night);
    for (const s of this.spots) s.intensity = env.night * 950;
    const wm = (this.roles.get('water') as MeshStandardMaterial);
    wm.emissiveIntensity = env.night * 0.03;
    for (const w of this.water) {
      if (w instanceof Water) {
        const u = (w.material as ShaderMaterial).uniforms;
        u.time.value += dt * 0.2;
        u.sunDirection.value.copy(env.sunDir);
        u.sunColor.value.copy(env.sunColor).multiplyScalar(Math.min(1, env.sunIntensity / 3));
      } else (w.material as MeshStandardMaterial).emissiveIntensity = env.night * 0.035;
    }
  }
}
