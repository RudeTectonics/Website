/**
 * Functional and performance checks of the launch site in headless Chromium (software WebGL, SwiftShader).
 *
 *   node site/tests/functional.cjs [BASE_URL] [OUT_DIR]
 *
 * BASE_URL defaults to http://localhost:5190/ (npm run site:dev or site:preview). Frame times measured here are
 * those of a CPU rasteriser and say nothing about a GPU; draw calls and triangles per frame are the same on any
 * device. Prints one JSON report; exits 1 if a check fails.
 */
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

const BASE = process.argv[2] || 'http://localhost:5192/city.html';   // ARCHIVE: the earlier city (npm run city:dev)
const OUT = process.argv[3] || 'site-test-out';
fs.mkdirSync(OUT, { recursive: true });
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'];
const results = [];
const check = (name, ok, detail) => { results.push({ name, ok: !!ok, detail }); };

async function ready(p, timeout = 240000) {
  await p.waitForFunction(() => window.__launch && ['ready', 'fallback'].includes(window.__launch.state), null, { timeout, polling: 500 });
  return p.evaluate(() => window.__launch);
}

(async () => {
  const b = await chromium.launch({ args: ARGS });
  const errors = [];

  // 1. desktop, high tier: load, benchmark, every station
  {
    const p = await b.newPage({ viewport: { width: 1280, height: 720 } });
    p.on('pageerror', (e) => errors.push(e.message));
    p.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
    await p.goto(BASE + '?tier=high&intro=0&hud=0&bench=8&pr=1', { timeout: 120000 });
    const m = await ready(p);
    check('desktop loads', m.state === 'ready', m);
    results.push({ name: 'metrics_desktop_high', ok: true, detail: m });
    await p.screenshot({ path: path.join(OUT, 'desktop_arrival.png') });
    await p.close();
  }
  for (const st of ['gateway', 'arrival', 'pool', 'gallery', 'court', 'upper', 'lantern', 'edge']) {
    const p = await b.newPage({ viewport: { width: 1280, height: 720 } });
    p.on('pageerror', (e) => errors.push(`${st}: ${e.message}`));
    await p.goto(BASE + `?tier=high&station=${st}&hud=0&loop=0&pr=1`, { timeout: 120000 });
    const m = await ready(p);
    await p.screenshot({ path: path.join(OUT, `station_${st}.png`) });
    results.push({ name: `station_${st}`, ok: m.state === 'ready', detail: { draw_calls: m.draw_calls, triangles: m.triangles } });
    await p.close();
  }

  // 2. interface: stations, panels, text version, keyboard
  {
    const p = await b.newPage({ viewport: { width: 1280, height: 720 } });
    p.on('pageerror', (e) => errors.push('ui: ' + e.message));
    await p.goto(BASE + '?tier=high&intro=0&pr=0.6', { timeout: 120000 });
    await ready(p);
    check('chrome visible', await p.isVisible('#chrome'));
    check('eight stations (gateway first)', (await p.$$('#dots button')).length === 8);
    await p.click('#next');
    await p.waitForTimeout(500);
    check('next station marks dot 2', await p.$eval('#dots li:nth-child(2) button', (e) => e.getAttribute('aria-current')) === 'true');
    // the journey: the works, a project, the atlas, and back to the arrival
    await p.click('button[data-journey="works"]');
    await p.waitForFunction(() => window.__journey && window.__journey.open, null, { timeout: 30000 });
    await p.waitForTimeout(1500);
    const idx = await p.evaluate(() => { const j = window.__journey; const s = j.scenes[Math.floor(j.pos)]; return { id: s.id, n: (s.index || []).length, visit: (s.index || []).filter((x) => x.visit).length }; });
    check('works index lists 20 projects, 7 to visit', idx.id === 'works' && idx.n === 20 && idx.visit === 7, idx);
    check('journey has its scenes', (await p.evaluate(() => window.__journey.scenes.length)) >= 20);
    await p.click('.j-worklist li.visit >> nth=0');
    await p.waitForTimeout(1500);
    const pj = await p.evaluate(() => { const j = window.__journey; return j.scenes[Math.floor(j.pos)]; });
    check('a work opens as a plate with its facts', pj.kind === 'plate' && /Javits/.test(pj.title) && (pj.meta || []).length >= 3, pj.title);
    check('the work keeps its team credits on the second page', (await p.evaluate(() => (window.__journey.scenes.find((s) => s.id === 'javits-2') || {}).credits || [])).length >= 3);
    await p.screenshot({ path: path.join(OUT, 'journey_plate.png') });
    await p.click('.j-nav button >> text=Atlas');
    check('atlas opens', await p.isVisible('.j-atlas'));
    await p.click('.j-atlas-close');
    await p.click('.j-nav button >> text=The arrival');
    await p.waitForTimeout(1200);
    check('the arrival returns to the live gateway', !(await p.evaluate(() => window.__journey.open)) && await p.isVisible('#chrome'));
    await p.click('#textmode');
    check('text version opens', await p.isVisible('#text'));
    check('text version lists projects', (await p.$$('#text article')).length === 20);
    await p.click('#back3d');
    check('back to 3D', !(await p.isVisible('#text')));
    check('sound off by default', (await p.getAttribute('#sound', 'aria-pressed')) === 'false');
    await p.close();
  }

  // 3. opening: the threshold (sound or silence), the film, Skip, and the handoff into the live gateway
  {
    const p = await b.newPage({ viewport: { width: 1280, height: 720 } });
    p.on('pageerror', (e) => errors.push('opening: ' + e.message));
    p.on('console', (m) => { if (m.type() === 'error') errors.push('opening: ' + m.text()); });
    await p.goto(BASE + '?tier=low&pr=0.5', { timeout: 120000 });
    await p.waitForTimeout(1500);
    check('threshold shown with the wordmark', await p.isVisible('#gate') && (await p.textContent('#gate h1')) === 'PARALLAX');
    check('threshold offers sound and silence', await p.isVisible('#gate-sound') && await p.isVisible('#gate-quiet'));
    await p.click('#gate-quiet');
    await p.waitForFunction(() => { const v = document.querySelector('#filmv'); return v && v.currentTime > 0.2; }, null, { timeout: 60000 }).catch(() => {});
    check('opening film shown', await p.isVisible('#film'));
    const st = await p.evaluate(() => { const v = document.querySelector('#filmv'); return { t: v.currentTime, muted: v.muted, src: v.currentSrc.split('/').pop(), dur: v.duration }; });
    check('opening film plays (silent by choice)', st.t > 0 && st.muted, st);
    check('film is the 40 s PARALLAX cut', Math.abs(st.dur - 40) < 0.2, st);
    await ready(p);
    check('skip button shown', await p.isVisible('#skip'));
    check('film sound control shown', await p.isVisible('#film-sound'));
    await p.click('#skip');
    await p.waitForFunction(() => !document.querySelector('#chrome').hidden, null, { timeout: 90000 }).catch(() => {});
    check('handoff opens the interface in the live gateway', await p.isVisible('#chrome') && !(await p.isVisible('#film')));
    const pl = await p.evaluate(() => window.__launchDebug.plan());
    check('visitor stands at the gateway (film camera)', Math.abs(pl[0] - 141) < 3 && Math.abs(pl[1] + 238.5) < 0.5, pl);
    await p.screenshot({ path: path.join(OUT, 'opening_handoff.png') });
    await p.close();
  }

  // 3b. without the film (?film=0): the camera-glide opening with the wordmark
  {
    const p = await b.newPage({ viewport: { width: 1280, height: 720 } });
    await p.goto(BASE + '?tier=low&pr=0.5&film=0', { timeout: 120000 });
    await ready(p);
    await p.waitForTimeout(2500);
    check('wordmark shown in the glide opening', await p.$eval('#titles h1', (e) => e.classList.contains('on')));
    await p.click('#skip');
    check('skip reveals the interface (glide)', await p.isVisible('#chrome'));
    await p.close();
  }

  // 3c. the living sketch layer is loaded and drawing at the arrival
  {
    const p = await b.newPage({ viewport: { width: 960, height: 540 } });
    await p.goto(BASE + '?tier=low&intro=0&pr=0.5', { timeout: 120000 });
    await ready(p);
    await p.waitForTimeout(6000);
    const sk = await p.evaluate(() => window.__launchDebug.sketch());
    check('sketch layer: tower strokes loaded and visible', sk.tower > 1000 && sk.towerOpacity > 0.2, sk);
    check('sketch layer: museum regulating lines', sk.museum > 50, sk);
    await p.close();
  }

  // 4. phone
  {
    const ctx = await b.newContext({ ...require('playwright').devices['iPhone 13'] });
    const p = await ctx.newPage();
    p.on('pageerror', (e) => errors.push('phone: ' + e.message));
    await p.goto(BASE + '?intro=0&bench=4', { timeout: 120000 });
    const m = await ready(p);
    check('phone loads on the low tier', m.state === 'ready' && m.tier === 'low', m);
    results.push({ name: 'metrics_phone_low', ok: true, detail: m });
    await p.screenshot({ path: path.join(OUT, 'phone_arrival.png') });
    await ctx.close();
  }

  // 5. no WebGL: text fallback
  {
    const b2 = await chromium.launch({ args: ['--disable-webgl', '--disable-webgl2', '--disable-gpu'] });
    const p = await b2.newPage();
    await p.goto(BASE, { timeout: 120000 });
    const m = await ready(p, 60000);
    check('fallback without WebGL', m.state === 'fallback' && await p.isVisible('#text'), m);
    await b2.close();
  }

  // 6. brand, quote once, art slots, performance panel
  {
    const p = await b.newPage({ viewport: { width: 1280, height: 720 } });
    p.on('pageerror', (e) => errors.push('extras: ' + e.message));
    await p.goto(BASE + '?tier=low&intro=0&pr=0.5&perf', { timeout: 120000 });
    await ready(p);
    check('brand is PARALLAX', (await p.textContent('#home')) === 'PARALLAX' && /PARALLAX/.test(await p.title()));
    check('no biography or About page in the navigation', !(await p.$('[data-open="about"]')));
    check('navigation leads into the journey', (await p.$$('[data-journey]')).length === 3);
    const quote = 'Architecture is not meant to grab our attention but to seduce our emotions.';
    const jtext = await p.evaluate(async () => JSON.stringify(await (await fetch('./journey/journey.json')).json()));
    check('quote not repeated in the journey', !jtext.includes(quote));
    check('art slots read from art/art.json', (await p.evaluate(() => window.__launch.art_slots)) === 6);
    check('performance panel shown with ?perf', await p.isVisible('#perf'));
    check('performance panel shows draw calls', /draw calls/.test(await p.textContent('#perf')));
    check('performance link present', await p.isVisible('#perflink'));
    await p.click('#perf .start');
    await p.waitForFunction(() => window.__launch.perf_test, null, { timeout: 120000, polling: 1000 });
    const sum = await p.evaluate(() => window.__launch.perf_test);
    check('performance test produces a summary', /Average fps: [\d.]+/.test(sum) && /Minimum fps/.test(sum), sum.split('\n').slice(2, 5));
    await p.close();
  }

  // 7. collision: walking from the Gallery station toward the free-standing wall at plan a = 322 stops in front of it
  {
    const p = await b.newPage({ viewport: { width: 640, height: 360 } });
    p.on('pageerror', (e) => errors.push('collision: ' + e.message));
    await p.goto(BASE + '?tier=low&station=gallery&pr=0.5', { timeout: 120000 });
    await ready(p);
    const start = await p.evaluate(() => window.__launchDebug.plan());
    await p.keyboard.down('Shift');
    await p.keyboard.down('w');
    await p.waitForFunction(() => { const v = window.__launchDebug.plan(); const w = window.__walk ??= []; w.push(v[0]);
      return w.length > 30 && Math.abs(w[w.length - 1] - w[w.length - 30]) < 0.01; }, null, { timeout: 120000, polling: 200 });
    await p.keyboard.up('w');
    await p.keyboard.up('Shift');
    const end = await p.evaluate(() => window.__launchDebug.plan());
    check('walking moves the visitor', end[0] - start[0] > 5, { start, end });
    check('walking stops at the wall (no walking through it)', end[0] < 322 && end[0] > 320, { start, end });
    check('eye stays 1.65 m above the gallery floor', Math.abs(end[2] - 2.55) < 0.1, end[2]);
    await p.close();
  }

  // 8. touch: the walking stick is shown on a phone
  {
    const ctx = await b.newContext({ ...require('playwright').devices['Pixel 7'] });
    const p = await ctx.newPage();
    p.on('pageerror', (e) => errors.push('touch: ' + e.message));
    await p.goto(BASE + '?intro=0', { timeout: 120000 });
    await ready(p);
    check('touch stick shown on a phone', await p.isVisible('#stick'));
    await ctx.close();
  }

  check('no page errors', errors.length === 0, errors.slice(0, 10));
  await b.close();
  const failed = results.filter((r) => !r.ok);
  fs.writeFileSync(path.join(OUT, 'report.json'), JSON.stringify(results, null, 1));
  console.log(JSON.stringify({ passed: results.length - failed.length, failed: failed.length, failures: failed }, null, 1));
  process.exit(failed.length ? 1 : 0);
})();
