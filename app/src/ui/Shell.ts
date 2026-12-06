import { SITE } from '../config/experience';
import { CHAPTERS, ROUTES, type ChapterId, type RouteId } from '../city/masterplan';
import { portfolioById, VISIBLE_PROJECTS, type Project } from '../content/projects';
import { NARRATION } from '../content/narration';
import type { QualityTier } from '../config/quality';

/**
 * The nearly invisible interface (DESIGN_BIBLE §14). Built with the DOM so every control is
 * a real, focusable, labelled element; all content is set with textContent.
 */
type Attrs = Record<string, string | boolean | number | undefined>;
function el<K extends keyof HTMLElementTagNameMap>(tag: K, attrs: Attrs = {}, ...kids: Array<Node | string | null>): HTMLElementTagNameMap[K] {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === undefined || v === false) continue;
    if (k === 'class') e.className = String(v);
    else if (k === 'text') e.textContent = String(v);
    else e.setAttribute(k, v === true ? '' : String(v));
  }
  for (const k of kids) if (k != null) e.append(k);
  return e;
}
const btn = (label: string, attrs: Attrs = {}, rule = false) => el('button', { type: 'button', class: 'btn caps', ...attrs }, rule ? el('span', { class: 'rule', 'aria-hidden': 'true' }) : null, el('span', { text: label }));

export interface ShellHooks {
  enter: (sound: boolean) => void;
  skip: () => void;
  openProject: (id: string) => void;
  approach: (id: string) => void;
  visit: (id: string, viewpoint: string) => void;
  travelToChapter: (id: ChapterId) => void;
  travelToProgress: (p: number) => void;
  takeLane: () => void;
  returnToBoulevard: () => void;
  leaveFocus: () => void;
  toggleSound: () => void;
  setLevel: (bus: 'master' | 'ambience' | 'music' | 'narration', v: number) => void;
  setCaptions: (on: boolean) => void;
  setReducedMotion: (on: boolean) => void;
  setQuality: (q: QualityTier | 'auto') => void;
  replayIntro: () => void;
  overlayChanged: (open: boolean) => void;
  getSettings: () => { levels: Record<string, number>; captions: boolean; reduced: boolean; quality: string };
}

export interface LabelView {
  id: string;
  name: string;
  type: string;
  x: number;
  y: number;
  on: boolean;
  route?: boolean;
  /** distance from the eye, metres — nearer labels win when two would overlap */
  d?: number;
}

export class Shell {
  readonly root = document.getElementById('ui')!;
  private entry!: HTMLElement;
  private loadBar!: HTMLElement;
  private choices!: HTMLElement;
  private title!: HTMLElement;
  private skipBtn!: HTMLElement;
  private hud!: HTMLElement;
  private chapterEl!: HTMLElement;
  private timeEl!: HTMLElement;
  private journey!: HTMLElement;
  private marker!: HTMLElement;
  private trail!: HTMLElement;
  private actions!: HTMLElement;
  private hint!: HTMLElement;
  private soundBtn!: HTMLButtonElement;
  private labelsLayer!: HTMLElement;
  private labels = new Map<string, HTMLButtonElement>();
  private panel!: HTMLElement;
  private panelProject: string | null = null;
  private overlay: HTMLElement | null = null;
  private lastFocus: HTMLElement | null = null;
  private captions!: HTMLElement;
  private announcer!: HTMLElement;
  private lastAction = '';
  private hintTimer = 0;

  constructor(private hooks: ShellHooks) {
    this.buildEntry();
    this.buildTitle();
    this.buildHud();
    this.buildPanel();
    this.captions = el('div', { id: 'captions', 'aria-live': 'polite', class: 'fade is-hidden' });
    this.announcer = el('div', { class: 'sr-only', 'aria-live': 'polite' });
    this.root.append(this.captions, this.announcer);
    document.querySelectorAll('[data-open-text]').forEach((a) =>
      a.addEventListener('click', (e) => {
        e.preventDefault();
        this.openText();
      }),
    );
  }

  // ------------------------------------------------------------------ entry
  private buildEntry(): void {
    this.loadBar = el('i');
    this.choices = el(
      'div',
      { class: 'choices fade is-hidden' },
      btn('Enter with sound', { 'data-sound': '1' }, true),
      btn('Enter in silence', { 'data-sound': '0' }, true),
    );
    this.entry = el(
      'section',
      { id: 'entry', 'aria-label': 'Welcome' },
      el(
        'div',
        { class: 'stack' },
        el('h1', { class: 'wordmark', text: SITE.name }),
        el('p', { class: 'quote', text: `“${SITE.philosophy}”` }),
        el('div', { class: 'load', role: 'progressbar', 'aria-label': 'Preparing the city', 'aria-valuemin': 0, 'aria-valuemax': 100 }, this.loadBar),
        this.choices,
        el('p', { class: 'meta fade is-hidden', 'data-meta': '1', text: 'Headphones recommended · Scroll to walk · Drag to look' }),
      ),
      el('p', { class: 'foot caps', text: `${SITE.domain} · prototype` }),
    );
    this.choices.querySelectorAll('button').forEach((b) =>
      b.addEventListener('click', () => {
        this.hooks.enter(b.dataset.sound === '1');
      }),
    );
    this.root.append(this.entry);
  }

  setLoading(f: number): void {
    this.loadBar.style.transform = `scaleX(${f.toFixed(3)})`;
    this.loadBar.parentElement!.setAttribute('aria-valuenow', String(Math.round(f * 100)));
  }

  ready(): void {
    this.setLoading(1);
    setTimeout(() => {
      this.loadBar.parentElement!.classList.add('fade', 'is-hidden');
      this.choices.classList.remove('is-hidden');
      this.entry.querySelector('[data-meta]')!.classList.remove('is-hidden');
      (this.choices.querySelector('button') as HTMLButtonElement).focus({ preventScroll: true });
    }, 350);
  }

  hideEntry(): void {
    this.entry.classList.add('fade', 'is-hidden');
    setTimeout(() => this.entry.remove(), 1400);
  }

  // ------------------------------------------------------------------ opening
  private buildTitle(): void {
    this.title = el('div', { id: 'title', 'aria-hidden': 'true' }, el('p', { class: 'wordmark', text: SITE.name }), el('p', { class: 'quote', text: SITE.philosophy }));
    this.title.style.opacity = '0';
    this.skipBtn = btn('Skip introduction', { id: 'skip', class: 'btn caps fade is-hidden' }, true);
    this.skipBtn.addEventListener('click', () => this.hooks.skip());
    this.root.append(this.title, this.skipBtn);
  }

  opening(titleOpacity: number, showSkip: boolean): void {
    this.title.style.opacity = titleOpacity.toFixed(3);
    this.skipBtn.classList.toggle('is-hidden', !showSkip);
  }

  // ------------------------------------------------------------------ HUD
  private buildHud(): void {
    this.soundBtn = btn('Sound', { 'aria-pressed': 'false' }) as HTMLButtonElement;
    this.soundBtn.addEventListener('click', () => this.hooks.toggleSound());
    const indexBtn = btn('Index', { 'aria-haspopup': 'dialog', 'aria-keyshortcuts': 'I' });
    indexBtn.addEventListener('click', () => this.openIndex());
    const settingsBtn = btn('Settings', { 'aria-haspopup': 'dialog' });
    settingsBtn.addEventListener('click', () => this.openSettings(this.hooks.getSettings()));
    this.chapterEl = el('span', { class: 'chapter caps' });
    this.timeEl = el('span', { class: 'time' });
    this.marker = el('span', { class: 'marker', 'aria-hidden': 'true' });
    this.trail = el('span', { class: 'trail', 'aria-hidden': 'true' });
    this.journey = el('div', { class: 'journey', role: 'slider', tabindex: 0, 'aria-label': 'Position along the boulevard', 'aria-valuemin': 0, 'aria-valuemax': 100, 'aria-valuenow': 0 }, this.trail, this.marker);
    const L = ROUTES.boulevard;
    void L;
    const total = CHAPTERS.filter((c) => c.route === 'boulevard').at(-1)!.to;
    for (const c of CHAPTERS.filter((c) => c.route === 'boulevard')) {
      const t = el('span', { class: 'tick' }, el('span', { text: c.name }));
      t.style.left = `${(c.from / total) * 100}%`;
      this.journey.append(t);
    }
    this.bindJourney(total);
    this.actions = el('div', { class: 'actions' });
    this.hint = el('p', { id: 'hint', class: 'caps fade is-hidden', text: 'Scroll or swipe to walk · Drag to look · Signs open projects' });
    this.hud = el(
      'div',
      { id: 'hud', class: 'fade is-hidden' },
      el('p', { class: 'mark wordmark', text: SITE.name }),
      el('nav', { 'aria-label': 'Interface' }, indexBtn, this.soundBtn, settingsBtn),
      el('div', { class: 'place' }, this.chapterEl, this.timeEl),
      this.actions,
      this.journey,
    );
    this.labelsLayer = el('div', { id: 'labels', class: 'fade is-hidden', role: 'group', 'aria-label': 'Places in view' });
    this.root.append(this.labelsLayer, this.hud, this.hint);
  }

  private bindJourney(total: number): void {
    const j = this.journey;
    const at = (clientX: number) => {
      const r = j.getBoundingClientRect();
      return Math.min(1, Math.max(0, (clientX - r.left) / r.width));
    };
    let dragging = false;
    j.addEventListener('pointerdown', (e) => {
      dragging = true;
      j.setPointerCapture(e.pointerId);
    });
    j.addEventListener('pointerup', (e) => {
      if (!dragging) return;
      dragging = false;
      this.hooks.travelToProgress(at(e.clientX));
    });
    j.addEventListener('keydown', (e) => {
      const cur = Number(j.getAttribute('aria-valuenow')) / 100;
      const step = 22 / total;
      let next: number | null = null;
      if (e.key === 'ArrowRight' || e.key === 'ArrowUp') next = cur + step * 3;
      if (e.key === 'ArrowLeft' || e.key === 'ArrowDown') next = cur - step * 3;
      if (e.key === 'Home') next = 0;
      if (e.key === 'End') next = 1;
      if (next !== null) {
        e.preventDefault();
        e.stopPropagation();
        this.hooks.travelToProgress(Math.min(1, Math.max(0, next)));
      }
    });
  }

  showHud(): void {
    this.hud.classList.remove('is-hidden');
    this.labelsLayer.classList.remove('is-hidden');
    this.hint.classList.remove('is-hidden');
    this.hintTimer = window.setTimeout(() => this.hint.classList.add('is-hidden'), 9000);
  }

  hideHud(): void {
    this.hud.classList.add('is-hidden');
    this.labelsLayer.classList.add('is-hidden');
    this.hint.classList.add('is-hidden');
  }

  activity(): void {
    if (this.hintTimer) {
      clearTimeout(this.hintTimer);
      this.hintTimer = window.setTimeout(() => this.hint.classList.add('is-hidden'), 2500);
    }
  }

  setSound(on: boolean): void {
    this.soundBtn.setAttribute('aria-pressed', String(on));
    this.soundBtn.querySelector('span:last-child')!.textContent = on ? 'Sound on' : 'Sound off';
  }

  updateHud(s: { chapter: string; time: string; progress: number; route: RouteId; mode: 'route' | 'focus' | 'other'; nearLane: boolean }): void {
    if (this.chapterEl.textContent !== s.chapter) {
      this.chapterEl.textContent = s.chapter;
      this.announcer.textContent = s.chapter;
    }
    this.timeEl.textContent = `${s.time} · solar time`;
    if (s.route === 'boulevard') {
      const pct = `${(s.progress * 100).toFixed(2)}%`;
      this.marker.style.left = pct;
      this.trail.style.width = pct;
      this.journey.setAttribute('aria-valuenow', String(Math.round(s.progress * 100)));
    }
    const action = s.mode === 'focus' ? 'focus' : s.route === 'residential' ? 'lane' : s.nearLane ? 'junction' : '';
    if (action !== this.lastAction) {
      this.lastAction = action;
      this.actions.replaceChildren();
      if (action === 'focus') this.actions.append(this.act('Return to the walk', () => this.hooks.leaveFocus()));
      if (action === 'lane') this.actions.append(this.act('Return to the Boulevard', () => this.hooks.returnToBoulevard()));
      if (action === 'junction') this.actions.append(this.act('Residential Lane', () => this.hooks.takeLane()));
    }
  }

  private act(label: string, fn: () => void): HTMLElement {
    const b = btn(label, {}, true);
    b.addEventListener('click', fn);
    return b;
  }

  // ------------------------------------------------------------------ labels
  updateLabels(list: LabelView[]): void {
    const seen = new Set<string>();
    // declutter: nearest first; a label that would overlap one already shown waits its turn
    const compact = innerWidth < 720;
    const placed: [number, number, number, number][] = [];
    for (const l of [...list].sort((a, b) => (a.d ?? 0) - (b.d ?? 0))) {
      if (!l.on) continue;
      const chars = compact ? l.name.length : Math.max(l.name.length, l.type.length * 0.85);
      const r: [number, number, number, number] = [l.x - 12, l.y - 22, l.x + 24 + chars * 10.5, l.y + 22];
      if (placed.some((p) => r[0] < p[2] && r[2] > p[0] && r[1] < p[3] && r[3] > p[1])) l.on = false;
      else placed.push(r);
    }
    for (const l of list) {
      seen.add(l.id);
      let b = this.labels.get(l.id);
      if (!b) {
        b = el(
          'button',
          { type: 'button', class: `label${l.route ? ' route' : ''}`, 'aria-label': `${l.name}, ${l.type}` },
          el('span', { class: 'dot', 'aria-hidden': 'true' }),
          el('span', { class: 'txt' }, el('span', { class: 'n', text: l.name }), el('span', { class: 't', text: l.type })),
        ) as HTMLButtonElement;
        const id = l.id;
        b.addEventListener('click', () => (id === '__lane' ? this.hooks.takeLane() : this.hooks.openProject(id)));
        this.labelsLayer.append(b);
        this.labels.set(l.id, b);
      }
      b.style.transform = `translate(${l.x.toFixed(1)}px, ${l.y.toFixed(1)}px) translate(-12px, -50%)`;
      b.classList.toggle('is-on', l.on);
      b.tabIndex = l.on ? 0 : -1;
      b.setAttribute('aria-hidden', String(!l.on));
    }
    for (const [id, b] of this.labels) if (!seen.has(id)) {
      b.classList.remove('is-on');
      b.tabIndex = -1;
      b.setAttribute('aria-hidden', 'true');
    }
  }

  // ------------------------------------------------------------------ project panel
  private buildPanel(): void {
    this.panel = el('aside', { id: 'panel', class: 'is-hidden', role: 'dialog', 'aria-modal': 'false', 'aria-labelledby': 'panel-title' });
    this.root.append(this.panel);
  }

  get panelOpen(): string | null {
    return this.panelProject;
  }

  openProject(p: Project, canApproach: boolean): void {
    if (p.status === 'professional' && p.portfolioId) {
      this.openProfessional(p, canApproach);
      return;
    }
    this.panelProject = p.id;
    const i = p.info;
    const placeholder = p.status === 'placeholder';
    const pending = (text: string) => el('dd', { class: 'pending', text });
    const row = (label: string, value: string | undefined, missing: string) => [el('dt', { text: label }), value ? el('dd', { text: value }) : pending(missing)];
    const close = btn('Close', { class: 'btn caps close', 'aria-label': 'Close project' });
    close.addEventListener('click', () => this.closeProject());
    const dl = el('dl');
    dl.append(
      ...row('Typology', i.typology, '—'),
      ...row('Location', i.location, placeholder ? 'To be supplied' : 'Digital city of PARALLAX'),
      ...row('Concept', i.concept, 'To be supplied'),
      ...row('Design philosophy', i.philosophy, 'To be supplied by the architect'),
      ...row('Description', i.description, placeholder ? 'To be supplied' : '—'),
    );
    const media = el('div', { class: 'media', role: 'list', 'aria-label': 'Media' });
    const labels: Record<string, string> = { rendering: 'Rendering', drawing: 'Drawing', diagram: 'Diagram', material: 'Material study', photograph: 'Photograph', interior: 'Interior' };
    for (const m of i.media) {
      const slot = el('div', { class: 'slot', role: 'listitem' });
      if (m.src) slot.append(el('img', { src: `./media/${m.src}`, alt: m.caption ?? labels[m.kind], loading: 'lazy' }));
      else slot.append(el('span', { text: `${labels[m.kind]}\nto be supplied` }));
      media.append(slot);
    }
    const acts = el('div', { class: 'acts' });
    if (canApproach) {
      const a = btn('Approach', {}, true);
      a.addEventListener('click', () => this.hooks.approach(p.id));
      acts.append(a);
    }
    acts.append(btn(p.interior ? 'Enter · forthcoming' : 'Interior · not yet', { disabled: true, 'aria-disabled': 'true' }, true));
    const parts: Array<Node | null> = [
      close,
      el('p', { class: 'eyebrow caps', text: CHAPTERS.find((c) => c.id === p.chapter)?.name ?? '' }),
      el('h2', { id: 'panel-title', text: i.name }),
      placeholder ? el('span', { class: 'tag', text: 'Placeholder study' }) : p.status === 'site' ? el('span', { class: 'tag', text: 'PARALLAX · the city' }) : null,
      dl,
      i.media.length ? media : null,
      acts,
      placeholder ? el('p', { class: 'note', text: 'This building is a temporary conceptual study created for the prototype. It will be replaced by an actual project; no client, site or accomplishment is implied.' }) : null,
    ];
    this.panel.replaceChildren(...(parts.filter(Boolean) as Node[]));
    this.panel.classList.remove('is-hidden');
    this.panel.scrollTop = 0;
    close.focus({ preventScroll: true });
  }

  /** A real project from the portfolio: verified facts, the architect's contributions, credits, sources. */
  private openProfessional(p: Project, canApproach: boolean): void {
    const r = portfolioById(p.portfolioId!);
    if (!r) return;
    this.panelProject = p.id;
    const close = btn('Close', { class: 'btn caps close', 'aria-label': 'Close project' });
    close.addEventListener('click', () => this.closeProject());
    const dl = el('dl');
    const row = (label: string, value?: string) => (value ? [el('dt', { text: label }), el('dd', { text: value })] : []);
    const value = r.value?.replace(/\s*\(public sources\);.*$/, '');
    dl.append(
      ...row('Location', r.location),
      ...row('Typology', r.typology),
      ...row('Status', r.completion ? `Completed · ${r.completion.split(' (')[0]}` : r.status),
      ...row('Area', r.area),
      ...row('Construction value', value),
      ...row('Certification', r.certifications?.join('; ')),
      ...row('Description', r.description),
    );
    const list = (title: string, items?: string[]) =>
      items?.length ? [el('h3', { class: 'caps sub', text: title }), el('ul', { class: 'plain' }, ...items.map((t) => el('li', { text: t })))] : [];
    const visits = el('div', { class: 'acts visits', role: 'group', 'aria-label': 'Visit the reconstruction' });
    for (const v of p.viewpoints ?? []) {
      const b = btn(v.completeness === 'partial' ? `${v.name} · simplified` : v.name, {}, true);
      b.addEventListener('click', () => this.hooks.visit(p.id, v.id));
      visits.append(b);
    }
    if (!p.viewpoints?.length && canApproach) {
      const a = btn('Approach', {}, true);
      a.addEventListener('click', () => this.hooks.approach(p.id));
      visits.append(a);
    }
    const sources = (r.sources ?? []).map((src) =>
      /^https?:/.test(src) ? el('li', {}, el('a', { href: src, target: '_blank', rel: 'noopener noreferrer', text: src.replace(/^https?:\/\/(www\.)?/, '').split('/')[0] })) : el('li', { text: src }),
    );
    const media = el('div', { class: 'media', role: 'list', 'aria-label': 'Project media' });
    for (const m of p.info.media) media.append(el('div', { class: 'slot', role: 'listitem' }, el('span', { text: m.caption ?? 'To be supplied' })));
    const parts: Array<Node | null> = [
      close,
      el('p', { class: 'eyebrow caps', text: `${CHAPTERS.find((c) => c.id === p.chapter)?.name ?? ''} · Professional project` }),
      el('h2', { id: 'panel-title', text: r.name }),
      el('span', { class: 'tag', text: 'Approximate reconstruction' }),
      p.disclosure ? el('p', { class: 'note', text: p.disclosure }) : null,
      visits,
      dl,
      ...list('Contributions, as a member of the project team', r.responsibilities),
      ...list('Project team', r.teamCredits),
      media,
      el('p', { class: 'note', text: 'The views in the city are reconstructions. Photographs of the built project will appear here once approved; none is shown yet.' }),
      ...(sources.length ? [el('h3', { class: 'caps sub', text: 'Sources' }), el('ul', { class: 'plain sources' }, ...sources)] : []),
      r.verification ? el('p', { class: 'note', text: `Verification: ${r.verification.replace(/-/g, ' ')}. Discrepancies between documents are recorded in the project inventory.` }) : null,
    ];
    this.panel.replaceChildren(...(parts.filter(Boolean) as Node[]));
    this.panel.classList.remove('is-hidden');
    this.panel.scrollTop = 0;
    close.focus({ preventScroll: true });
  }

  /** text-edition equivalent of the professional project panel */
  private professionalText(p: Project): Node[] {
    const r = p.portfolioId ? portfolioById(p.portfolioId) : undefined;
    if (!r) return [];
    const out: Node[] = [el('p', { class: 'ph', text: 'Professional project · approximate reconstruction in the fictional city' })];
    for (const [k, v] of [
      ['Location', r.location],
      ['Area', r.area],
      ['Completed', r.completion?.split(' (')[0]],
      ['Construction value', r.value?.replace(/\s*\(public sources\);.*$/, '')],
    ] as const)
      if (v) out.push(el('p', { text: `${k}: ${v}` }));
    if (r.description) out.push(el('p', { text: r.description }));
    if (r.responsibilities?.length) out.push(el('p', { text: `Contributions, as a member of the project team: ${r.responsibilities.join('; ')}.` }));
    if (r.teamCredits?.length) out.push(el('p', { text: `Project team: ${r.teamCredits.join('; ')}.` }));
    if (p.disclosure) out.push(el('p', { class: 'ph', text: p.disclosure }));
    return out;
  }

  closeProject(): void {
    this.panelProject = null;
    this.panel.classList.add('is-hidden');
  }

  // ------------------------------------------------------------------ overlays
  get overlayOpen(): boolean {
    return !!this.overlay;
  }

  private openOverlay(label: string, ...content: Node[]): HTMLElement {
    this.closeOverlay();
    this.lastFocus = document.activeElement as HTMLElement;
    const close = btn('Close', { class: 'btn caps close' });
    close.addEventListener('click', () => this.closeOverlay());
    const o = el('div', { class: 'overlay', role: 'dialog', 'aria-modal': 'true', 'aria-label': label }, close, ...content);
    o.addEventListener('keydown', (e) => {
      if (e.key !== 'Tab') return;
      const f = Array.from(o.querySelectorAll<HTMLElement>('button:not([disabled]), a[href], input, select, [tabindex="0"]'));
      if (!f.length) return;
      const first = f[0];
      const last = f[f.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    });
    this.root.append(o);
    this.overlay = o;
    this.hooks.overlayChanged(true);
    close.focus({ preventScroll: true });
    return o;
  }

  closeOverlay(): void {
    if (!this.overlay) return;
    this.overlay.remove();
    this.overlay = null;
    this.hooks.overlayChanged(false);
    this.lastFocus?.focus?.({ preventScroll: true });
  }

  openIndex(): void {
    const grid = el('div', { class: 'index-grid' });
    for (const c of CHAPTERS) {
      const ul = el('ul');
      const chapterBtn = el('button', { type: 'button' }, el('span', { class: 'nm', text: `Walk to ${c.name}` }), el('span', { class: 'ty', text: '→' }));
      chapterBtn.addEventListener('click', () => {
        this.closeOverlay();
        this.hooks.travelToChapter(c.id);
      });
      ul.append(el('li', {}, chapterBtn));
      for (const p of VISIBLE_PROJECTS.filter((q) => q.chapter === c.id)) {
        const b = el('button', { type: 'button' }, el('span', { class: 'nm', text: p.info.name }), el('span', { class: 'ty', text: p.status === 'placeholder' ? `${p.info.typology} · placeholder` : p.status === 'professional' ? `${p.info.typology} · professional project` : p.info.typology }));
        b.addEventListener('click', () => {
          this.closeOverlay();
          this.hooks.openProject(p.id);
        });
        ul.append(el('li', {}, b));
      }
      grid.append(el('section', {}, el('h3', { text: c.name }), el('p', { text: c.intent }), ul));
    }
    const textBtn = btn('Text edition', {}, true);
    textBtn.addEventListener('click', () => this.openText());
    this.openOverlay('Index', el('h2', { text: 'Index' }), grid, el('div', { class: 'index-foot' }, textBtn));
  }

  openSettings(state?: { levels: Record<string, number>; captions: boolean; reduced: boolean; quality: string }): void {
    const s = state ?? this.settingsState;
    if (!s) return;
    this.settingsState = s;
    const slider = (key: 'master' | 'ambience' | 'music' | 'narration', label: string) => {
      const input = el('input', { type: 'range', min: 0, max: 100, value: Math.round(s.levels[key] * 100), id: `lvl-${key}` }) as HTMLInputElement;
      input.addEventListener('input', () => {
        s.levels[key] = Number(input.value) / 100;
        this.hooks.setLevel(key, s.levels[key]);
      });
      return el('label', { for: `lvl-${key}` }, el('span', { text: label }), input);
    };
    const toggle = (label: string, on: boolean, fn: (v: boolean) => void) => {
      const sw = el('button', { type: 'button', class: 'switch', role: 'switch', 'aria-checked': String(on), 'aria-label': label });
      sw.addEventListener('click', () => {
        const v = sw.getAttribute('aria-checked') !== 'true';
        sw.setAttribute('aria-checked', String(v));
        fn(v);
      });
      return el('div', { class: 'row' }, el('span', { text: label }), sw);
    };
    const q = el('select', { id: 'quality', 'aria-label': 'Rendering quality' }) as HTMLSelectElement;
    for (const [v, t] of [
      ['auto', 'Automatic'],
      ['high', 'High'],
      ['medium', 'Medium'],
      ['low', 'Low'],
    ]) q.append(el('option', { value: v, text: t, selected: s.quality === v }));
    q.addEventListener('change', () => {
      s.quality = q.value;
      this.hooks.setQuality(q.value as QualityTier | 'auto');
    });
    const replay = btn('Replay the introduction', {}, true);
    replay.addEventListener('click', () => {
      this.closeOverlay();
      this.hooks.replayIntro();
    });
    const narr = NARRATION.opening;
    const transcript = narr ? narr.cues.map((c) => c.text).join(' ') : 'The narration will be supplied by the architect. Its transcript will appear here.';
    this.openOverlay(
      'Settings',
      el('h2', { text: 'Settings' }),
      el(
        'div',
        { class: 'settings' },
        el('fieldset', {}, el('legend', { text: 'Sound' }), slider('master', 'Master'), slider('ambience', 'Environment'), slider('music', 'Atmosphere'), slider('narration', 'Narration')),
        el(
          'fieldset',
          {},
          el('legend', { text: 'Comfort' }),
          toggle('Captions', s.captions, (v) => {
            s.captions = v;
            this.hooks.setCaptions(v);
          }),
          toggle('Reduced motion', s.reduced, (v) => {
            s.reduced = v;
            this.hooks.setReducedMotion(v);
          }),
          el('label', { for: 'quality' }, el('span', { text: 'Quality' }), q),
        ),
        el('fieldset', {}, el('legend', { text: 'Transcript' }), el('p', { class: 'transcript', text: transcript })),
        el('div', {}, replay),
        el('p', { class: 'caps', style: 'color: var(--bone-3)', text: 'Keys: W/S or ↑/↓ walk · A/D or ←/→ look · R/F look up/down · Shift faster · I index · M sound · Esc close' }),
      ),
    );
  }
  private settingsState?: { levels: Record<string, number>; captions: boolean; reduced: boolean; quality: string };

  /** The accessible text edition — also the fallback when 3D is unavailable. */
  openText(standalone = false, note?: string): void {
    const wrap = el('div', { class: 'text-edition', id: 'text-edition' });
    wrap.append(el('h1', { class: 'wordmark', text: SITE.name }), el('p', { class: 'quote', text: `“${SITE.philosophy}”` }));
    if (note) wrap.append(el('p', { class: 'ph', role: 'status', text: note }));
    wrap.append(
      el('p', {
        text: 'PARALLAX is an architectural city to be walked at dusk: a boulevard aligned with True North, from a concrete wall that catches the last sun to a museum reached at blue hour across still water. This text edition lists every place in the city.',
      }),
    );
    for (const c of CHAPTERS) {
      wrap.append(el('h3', { text: c.name }), el('p', { class: 'quote', style: 'font-size:17px;margin:0 0 8px', text: c.intent }));
      for (const p of VISIBLE_PROJECTS.filter((q) => q.chapter === c.id)) {
        wrap.append(
          el(
            'article',
            {},
            el('h4', { text: p.info.name }),
            p.status === 'placeholder' ? el('p', { class: 'ph', text: 'Placeholder study — to be replaced by an actual project' }) : null,
            el('p', { text: p.info.typology }),
            p.info.concept ? el('p', { text: p.info.concept }) : null,
            ...this.professionalText(p),
          ),
        );
      }
    }
    if (standalone) {
      const o = el('div', { class: 'overlay', role: 'main' }, wrap);
      this.root.append(o);
      return;
    }
    this.openOverlay('Text edition', wrap);
  }

  // ------------------------------------------------------------------ misc
  caption(text: string): void {
    this.captions.textContent = text;
    this.captions.classList.toggle('is-hidden', !text);
  }

  notice(text: string, ms = 6000): void {
    const n = el('div', { id: 'notice', role: 'status', text });
    document.getElementById('notice')?.remove();
    this.root.append(n);
    if (ms) setTimeout(() => n.remove(), ms);
  }

  removeEntry(): void {
    this.entry?.remove();
  }
}
