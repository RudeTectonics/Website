import { BoxGeometry, CanvasTexture, Color, Group, Mesh, MeshStandardMaterial, PlaneGeometry, SRGBColorSpace, Vector3 } from 'three';
import type { Project } from '../content/projects';

/**
 * Architectural signage — the primary navigation language (DESIGN_BIBLE §14, II.6).
 * Blackened steel monoliths, 2.4 × 0.9 × 0.12 m, engraved and faintly back-lit at night.
 */
export interface SignInfo {
  projectId: string;
  /** label anchor (top of the monolith) */
  anchor: Vector3;
  mesh: Mesh;
}

const H = 2.4;
const W = 0.9;

function engrave(p: Project): CanvasTexture {
  const c = document.createElement('canvas');
  c.width = 512;
  c.height = Math.round((512 * H) / W);
  const ctx = c.getContext('2d')!;
  ctx.fillStyle = '#000';
  ctx.fillRect(0, 0, c.width, c.height);
  ctx.fillStyle = '#fff';
  const track = (text: string, x: number, y: number, size: number, weight: number, spacing: number) => {
    ctx.font = `${weight} ${size}px Jost, Futura, "Helvetica Neue", sans-serif`;
    let cx = x;
    for (const ch of text) {
      ctx.fillText(ch, cx, y);
      cx += ctx.measureText(ch).width + spacing;
    }
  };
  // wrap name in tracked capitals
  const words = p.info.name.toUpperCase().split(' ');
  const lines: string[] = [];
  let cur = '';
  ctx.font = '300 46px Jost, sans-serif';
  for (const w of words) {
    const test = cur ? `${cur} ${w}` : w;
    if (ctx.measureText(test).width + test.length * 9 > 400 && cur) {
      lines.push(cur);
      cur = w;
    } else cur = test;
  }
  if (cur) lines.push(cur);
  ctx.globalAlpha = 0.55;
  ctx.fillRect(56, 120, 40, 2);
  ctx.globalAlpha = 1;
  lines.forEach((l, i) => track(l, 56, 200 + i * 62, 46, 300, 9));
  ctx.globalAlpha = 0.7;
  track(p.info.typology.toUpperCase(), 56, 200 + lines.length * 62 + 26, 20, 400, 5);
  if (p.status === 'placeholder') {
    ctx.globalAlpha = 0.5;
    track('PLACEHOLDER STUDY', 56, c.height - 110, 18, 400, 6);
  } else if (p.status === 'professional') {
    ctx.globalAlpha = 0.5;
    track('APPROXIMATE RECONSTRUCTION', 56, c.height - 110, 16, 400, 5);
  }
  ctx.globalAlpha = 0.45;
  track('PARALLAX', 56, c.height - 64, 18, 400, 8);
  const t = new CanvasTexture(c);
  t.colorSpace = SRGBColorSpace;
  t.anisotropy = 8;
  return t;
}

export class Signage {
  readonly group = new Group();
  readonly signs: SignInfo[] = [];
  private faces: MeshStandardMaterial[] = [];

  private body = new BoxGeometry(W, H, 0.12).translate(0, H / 2 + 0.03, 0);

  constructor(private steel: MeshStandardMaterial) {
    this.group.name = 'signage';
  }

  /** facing: unit vector (x,z) the engraved face looks toward */
  add(p: Project, x: number, z: number, facing: [number, number]): void {
    const g = new Group();
    g.position.set(x, 0, z);
    g.rotation.y = Math.atan2(facing[0], facing[1]);
    const mono = new Mesh(this.body, this.steel);
    mono.castShadow = true;
    mono.receiveShadow = true;
    const tex = engrave(p);
    const faceMat = new MeshStandardMaterial({
      color: new Color(0.06, 0.06, 0.058),
      roughness: 0.5,
      metalness: 0.6,
      emissive: new Color(0.93, 0.91, 0.86),
      emissiveMap: tex,
      emissiveIntensity: 0.35,
    });
    // engraved letters are bright honed steel: use the text as a roughness/colour mask
    faceMat.onBeforeCompile = (sh) => {
      sh.uniforms.ink = { value: tex };
      sh.fragmentShader = sh.fragmentShader
        .replace('#include <common>', '#include <common>\nuniform sampler2D ink;')
        .replace('#include <map_fragment>', 'float inkV = texture2D(ink, vEmissiveMapUv).r; diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.62,0.6,0.56), inkV);');
    };
    this.faces.push(faceMat);
    const face = new Mesh(new PlaneGeometry(W - 0.02, H - 0.02), faceMat);
    face.position.set(0, H / 2 + 0.03, 0.061);
    face.userData.projectId = p.id;
    mono.userData.projectId = p.id;
    g.add(mono, face);
    this.group.add(g);
    this.signs.push({ projectId: p.id, anchor: new Vector3(x, H + 0.35, z), mesh: face });
  }

  setNight(n: number): void {
    for (const f of this.faces) f.emissiveIntensity = 0.2 + n * 0.9;
  }
}
