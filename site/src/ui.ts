/**
 * Portfolio panels and the text version. All project facts come from app/src/content/portfolio.json; nothing here
 * adds to them. Records not yet approved for publication say so.
 */
import PORTFOLIO from '../../app/src/content/portfolio.json';
import { BRAND } from './config';

type Rec = {
  id: string; name: string; location: string; typology: string; status: string; area?: string; value?: string;
  completion?: string; certifications?: string[]; description?: string; responsibilities?: string[];
  teamCredits?: string[]; facts?: string[]; publication?: string; verification?: string;
};
const RECORDS = PORTFOLIO as Rec[];

const esc = (s: string) => s.replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]!));
const STATUS: Record<string, string> = {
  completed: 'Completed', competition: 'Competition entry', 'not-stated': 'Status not stated in the source documents',
};
const VERIFY: Record<string, string> = {
  'source-documents-only': 'Facts from the portfolio documents only; not independently verified.',
  'partially-verified-public-sources': 'Partly verified against public sources.',
};
const pendingNote = (r: Rec) => (r.publication !== 'approved'
  ? `<p class="note">Awaiting the architect's approval for publication. ${esc(VERIFY[r.verification ?? ''] ?? '')}</p>` : '');

function detail(r: Rec): string {
  const row = (k: string, v?: string) => (v ? `<dt>${k}</dt><dd>${esc(v)}</dd>` : '');
  const list = (h: string, xs?: string[]) => (xs && xs.length
    ? `<section><h4>${h}</h4><ul>${xs.map((x) => `<li>${esc(x)}</li>`).join('')}</ul></section>` : '');
  return `
    <h3 id="panel-title">${esc(r.name)}</h3>
    <p class="kicker">${esc(r.typology)}</p>
    ${pendingNote(r)}
    <dl>${row('Location', r.location)}${row('Status', STATUS[r.status] ?? r.status)}${row('Area', r.area)}
      ${row('Completion', r.completion)}${row('Value', r.value)}${row('Certification', r.certifications?.join('; '))}</dl>
    ${r.description ? `<p>${esc(r.description)}</p>` : ''}
    ${list('Responsibilities', r.responsibilities)}
    ${list('Team', r.teamCredits)}`;
}

export class Panels {
  private panel = document.getElementById('panel')!;
  private body = document.getElementById('panel-body')!;
  onClose: () => void = () => {};
  current: string | null = null;

  constructor() {
    document.getElementById('panel-close')!.addEventListener('click', () => this.close());
    window.addEventListener('keydown', (e) => { if (e.key === 'Escape' && this.current) this.close(); });
    this.body.addEventListener('click', (e) => {
      const b = (e.target as HTMLElement).closest('button[data-rec], button[data-back]') as HTMLButtonElement | null;
      if (!b) return;
      if (b.dataset.back) this.open('work');
      else this.showRecord(b.dataset.rec!);
    });
  }

  open(section: 'work' | 'art' | 'about') {
    this.current = section;
    this.panel.hidden = false;
    if (section === 'work') {
      this.body.innerHTML = `
        <h2 id="panel-title">Selected Work</h2>
        <p class="kicker">${RECORDS.length} projects · the portfolio of ${esc(BRAND.person)}</p>
        <p class="note">Every project below is shown from the architect's own portfolio documents, with the roles held
          and the full design teams credited. None is yet approved for publication.</p>
        <ul class="work">${RECORDS.map((r, i) => `
          <li><button data-rec="${esc(r.id)}"><span class="n">${String(i + 1).padStart(2, '0')}</span>
            <span><span class="t">${esc(r.name)}</span><span class="m">${esc(r.location)} · ${esc(STATUS[r.status] ?? r.status)}</span></span>
          </button></li>`).join('')}</ul>`;
    } else if (section === 'art') {
      this.body.innerHTML = `
        <h2 id="panel-title">Art &amp; Objects</h2>
        <p class="kicker">Placeholder</p>
        <p class="note">This room is ready for the architect's own artworks and objects. None has been supplied yet, so
          nothing is shown: the frames below are labelled placeholders, not works.</p>
        <div class="grid">${Array.from({ length: 6 }, (_, i) => `<div class="ph">Placeholder ${i + 1}<br />awaiting artwork</div>`).join('')}</div>`;
    } else {
      const types = [...new Set(RECORDS.map((r) => r.typology.split(/[(–-]/)[0].trim().toLowerCase()))].slice(0, 6);
      this.body.innerHTML = `
        <h2 id="panel-title">About</h2>
        <p class="kicker">${esc(BRAND.person)}</p>
        <blockquote>${esc(BRAND.quote)}</blockquote>
        <p>The portfolio holds ${RECORDS.length} projects from the architect's project list and portfolio, among them
          ${esc(types.join(', '))}. Each project lists the responsibilities held and credits the full design team.</p>
        <p class="note">About text awaiting the architect's approval. Biography, contact details and credentials will
          appear here only as supplied by the architect.</p>
        <p class="note">The precinct you are walking through is a design for this site: glass volumes, concrete, water
          and planting, rendered in Blender (Cycles) and drawn in your browser. It is not a built project.</p>`;
    }
    this.panel.scrollTop = 0;
    (this.panel.querySelector('h2, h3') as HTMLElement | null)?.focus?.();
  }

  showRecord(id: string) {
    const r = RECORDS.find((x) => x.id === id);
    if (!r) return;
    this.body.innerHTML = `<button class="back" data-back="1">‹ Selected Work</button>${detail(r)}`;
    this.panel.scrollTop = 0;
  }

  close() {
    this.panel.hidden = true;
    this.current = null;
    this.onClose();
  }
}

/** The text version: every project and section as plain HTML; also the fallback when 3D cannot run. */
export function renderText(el: HTMLElement, reason?: string) {
  el.innerHTML = `
    ${reason ? '' : '<button class="back3d" id="back3d">Back to 3D ›</button>'}
    <h1 class="wordmark big">${esc(BRAND.wordmark)}</h1>
    <p><em>${esc(BRAND.quote)}</em></p>
    ${reason ? `<p class="meta">${esc(reason)}</p>` : ''}
    <h2>Selected Work</h2>
    <p class="meta">From the architect's portfolio documents. Not yet approved for publication.</p>
    ${RECORDS.map((r) => `<article>${detail(r).replace('id="panel-title"', '')}</article>`).join('')}
    <h2>Art &amp; Objects</h2>
    <p class="meta">Placeholder: no artworks supplied yet.</p>
    <h2>About</h2>
    <p class="meta">Awaiting the architect's approval.</p>`;
  el.hidden = false;
}
