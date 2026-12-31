/**
 * Exhibition plaques (31 December 2026, pre-launch): a small matte plaque beside every work, at the height a museum
 * hangs them (centre 1.42 m), 20 cm to the right of the frame. Only what the museum's own records hold: the name, the
 * location, and where the record has it, the type and status (projects), medium and dimensions (artworks) or the
 * nature of the study (houses). Nothing is made up; a field the record lacks is left out.
 *
 * All plaques share one texture atlas (2048 x 2688 px, 70 cells of 384 x 192) and one mesh: one draw call. They are printed
 * in charcoal on a warm white, and keep a soft light of their own so they stay legible when The Dark dims the
 * rooms. The installation's plaque is larger, charcoal with ivory type, on the chamber's wall.
 * Coordinates: frames come in Blender coordinates; three.js = (x, z, -y).
 */
import * as THREE from 'three';
import { sceneFS, HDRU } from './post';
import type { FrameDef } from './engine';
import { track, releaseAfterUpload } from './gpu';

export interface PlaqueText { kicker: string; title: string; lines: string[] }

const W = 384, H = 192, COLS = 5, ROWS = 14, PW = 0.3, PH = 0.15;
const AW = 2048, AH = 2688;                 // (1 January 2027) 70 cells: 24 artworks now, with the projects and houses
const b2t = (v: number[]) => new THREE.Vector3(v[0], v[2], -v[1]);

function wrap(g: CanvasRenderingContext2D, text: string, max: number) {
  const out: string[] = []; let line = '';
  for (const w of text.split(/\s+/)) { const t = line ? line + ' ' + w : w; if (g.measureText(t).width > max && line) { out.push(line); line = w; } else line = t; }
  if (line) out.push(line);
  return out;
}

function drawCell(g: CanvasRenderingContext2D, x0: number, y0: number, p: PlaqueText) {
  g.save();
  g.translate(x0, y0);
  g.fillStyle = '#f3f1ec'; g.fillRect(0, 0, W, H);
  g.strokeStyle = 'rgba(60, 56, 50, 0.18)'; g.lineWidth = 2; g.strokeRect(1, 1, W - 2, H - 2);
  const L = 26;
  g.fillStyle = '#7a756d'; g.font = '400 12px Jost, sans-serif';
  g.fillText(p.kicker.toUpperCase().split('').join(String.fromCharCode(8202)), L, 34);
  g.fillStyle = '#26231f'; g.font = '400 27px "Cormorant Garamond", serif';
  const tl = wrap(g, p.title, W - 2 * L).slice(0, 2);
  tl.forEach((t, i) => g.fillText(t, L, 70 + i * 28));
  g.fillStyle = '#4a4640'; g.font = '300 15px Jost, sans-serif';
  let y = 70 + tl.length * 28 + 6;
  for (const l of p.lines) for (const t of wrap(g, l, W - 2 * L).slice(0, 2)) { if (y > H - 14) break; g.fillText(t, L, y); y += 20; }
  g.restore();
}

export class Plaques {
  group = new THREE.Group();
  private mat: THREE.ShaderMaterial;
  constructor(frames: FrameDef[], texts: Map<string, PlaqueText>, installation?: { at: number[]; normal: number[]; title: string; subtitle: string; body: string[] }) {
    const list = frames.filter((f) => texts.has(f.id)).slice(0, COLS * ROWS);
    const draw = async () => {
      const c = document.createElement('canvas'); c.width = AW; c.height = AH;
      const g = c.getContext('2d')!;
      g.fillStyle = '#f3f1ec'; g.fillRect(0, 0, AW, AH);
      list.forEach((f, i) => drawCell(g, (i % COLS) * W, Math.floor(i / COLS) * H, texts.get(f.id)!));
      return c;
    };
    const tex = new THREE.CanvasTexture(document.createElement('canvas'));
    tex.colorSpace = THREE.NoColorSpace; tex.anisotropy = 8; tex.generateMipmaps = true; tex.minFilter = THREE.LinearMipmapLinearFilter;
    track(tex, draw);
    releaseAfterUpload(tex);
    // the fonts must be ready before the type is set
    document.fonts.ready.then(draw).then((c) => { tex.image = c; tex.needsUpdate = true; });
    const pos: number[] = [], uv: number[] = [], idx: number[] = [];
    const all = frames;
    list.forEach((f, i) => {
      const n = b2t(f.normal).sub(b2t([0, 0, 0])).normalize();
      const right = new THREE.Vector3(0, 1, 0).cross(n).normalize();             // the viewer's right, facing the wall
      const o = f.outer.map(b2t);
      const edge = Math.max(...o.map((p) => p.clone().sub(b2t(f.centre)).dot(right)));
      const c = b2t(f.centre).add(right.clone().multiplyScalar(edge + 0.2 + PW / 2)).add(n.clone().multiplyScalar(0.012));
      // (1 January 2027) at 1.42 m above the floor the work hangs over (the mezzanine's works and the portrait above it from
      // the mezzanine's floor, 4.8 m), and beside a work hung high or low (the stacked pair) at its own height
      const floor = f.centre[2] > 4.8 + 0.5 ? 4.8 : 0;
      c.y = floor + THREE.MathUtils.clamp(f.centre[2] - floor - 0.13, 0.9, 1.6);
      // (1 January 2027) a work hung in a close row (the triptych, the three portraits) has a neighbour where its plaque
      // would go: the plaque then sits centred beneath the work, as in a row of prints
      const hits = (q: THREE.Vector3) => all.some((g) => {
        if (g === f) return false;
        const gn = b2t(g.normal).sub(b2t([0, 0, 0])).normalize();
        if (gn.dot(n) < 0.99 || Math.abs(b2t(g.centre).sub(q).dot(n)) > 0.3) return false;
        const go = g.outer.map(b2t), gc = b2t(g.centre);
        const gx = go.map((p) => p.clone().sub(gc).dot(right)), gy = go.map((p) => p.y);
        const dx = q.clone().sub(gc).dot(right);
        return dx + PW / 2 > Math.min(...gx) - 0.04 && dx - PW / 2 < Math.max(...gx) + 0.04 && q.y + PH / 2 > Math.min(...gy) - 0.04 && q.y - PH / 2 < Math.max(...gy) + 0.04;
      });
      if (hits(c)) {
        const bottom = Math.min(...o.map((p) => p.y));
        c.copy(b2t(f.centre)).add(n.clone().multiplyScalar(0.012));
        c.y = bottom - 0.07 - PH / 2;
      }
      const u0 = (i % COLS) * W / AW, v0 = 1 - (Math.floor(i / COLS) + 1) * H / AH, u1 = u0 + W / AW, v1 = v0 + H / AH;
      const k = pos.length / 3;
      for (const [sx, sy, uu, vv] of [[-1, -1, u0, v0], [1, -1, u1, v0], [1, 1, u1, v1], [-1, 1, u0, v1]]) {
        const p = c.clone().add(right.clone().multiplyScalar(sx * PW / 2)).add(new THREE.Vector3(0, sy * PH / 2, 0));
        pos.push(p.x, p.y, p.z); uv.push(uu, vv);
      }
      idx.push(k, k + 1, k + 2, k, k + 2, k + 3);
    });
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
    geo.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
    geo.setIndex(idx);
    this.mat = new THREE.ShaderMaterial({
      vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
      fragmentShader: sceneFS(`uniform sampler2D map; uniform float uMix; varying vec2 vUv;
void main(){ vec3 c = texture2D(map, vUv).rgb; gl_FragColor = vec4(c * mix(0.93, 0.74, uMix), 1.0); }`),
      uniforms: { map: { value: tex }, uMix: { value: 0 }, ...HDRU },
      polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -4,
    });
    const mesh = new THREE.Mesh(geo, this.mat);
    mesh.frustumCulled = false;
    this.group.add(mesh);
    if (installation) this.group.add(this.installationPlaque(installation));
  }
  private instMat?: THREE.ShaderMaterial;
  private installationPlaque(p: { at: number[]; normal: number[]; title: string; subtitle: string; body: string[] }) {
    const CW = 1024, CH = 1280;
    const draw = async () => {
      const c = document.createElement('canvas'); c.width = CW; c.height = CH;
      const g = c.getContext('2d')!;
      g.fillStyle = '#17181a'; g.fillRect(0, 0, CW, CH);
      g.strokeStyle = 'rgba(236, 228, 212, 0.16)'; g.lineWidth = 3; g.strokeRect(2, 2, CW - 4, CH - 4);
      const L = 84;
      g.fillStyle = 'rgba(236, 228, 212, 0.55)'; g.font = '400 24px Jost, sans-serif';
      g.fillText('INSTALLATION', L, 120);
      g.fillStyle = '#efe8da'; g.font = '300 66px "Cormorant Garamond", serif';
      for (const [i, t] of wrap(g, p.title.toUpperCase(), CW - 2 * L).entries()) g.fillText(t, L, 210 + i * 70);
      g.fillStyle = 'rgba(140, 214, 202, 0.85)'; g.font = '300 30px Jost, sans-serif';
      g.fillText(p.subtitle, L, 330);
      g.fillStyle = 'rgba(236, 228, 212, 0.25)'; g.fillRect(L, 372, 120, 2);
      g.fillStyle = 'rgba(236, 228, 212, 0.86)'; g.font = 'italic 300 34px "Cormorant Garamond", serif';
      let y = 450;
      for (const para of p.body) { for (const t of wrap(g, para, CW - 2 * L)) { g.fillText(t, L, y); y += 46; } y += 26; }
      return c;
    };
    const tex = new THREE.CanvasTexture(document.createElement('canvas'));
    tex.colorSpace = THREE.NoColorSpace; tex.anisotropy = 8; tex.generateMipmaps = true; tex.minFilter = THREE.LinearMipmapLinearFilter;
    track(tex, draw);
    releaseAfterUpload(tex);
    document.fonts.ready.then(draw).then((c) => { tex.image = c; tex.needsUpdate = true; });
    const w = 0.56, h = 0.7;
    const n = b2t(p.normal).sub(b2t([0, 0, 0])).normalize();
    const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), this.instMat = new THREE.ShaderMaterial({
      vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
      fragmentShader: sceneFS(`uniform sampler2D map; uniform float uMix; varying vec2 vUv;
void main(){ gl_FragColor = vec4(texture2D(map, vUv).rgb * mix(0.82, 0.95, uMix), 1.0); }`),
      uniforms: { map: { value: tex }, uMix: { value: 0 }, ...HDRU },
    }));
    m.position.copy(b2t(p.at)).add(n.clone().multiplyScalar(0.02));
    m.lookAt(m.position.clone().add(n));
    return m;
  }
  setMix(m: number) { this.mat.uniforms.uMix.value = m; if (this.instMat) this.instMat.uniforms.uMix.value = m; }
}
