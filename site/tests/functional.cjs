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

const BASE = process.argv[2] || 'http://localhost:5190/';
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
  for (const st of ['arrival', 'pool', 'gallery', 'court', 'upper', 'lantern', 'edge']) {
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
    check('seven stations', (await p.$$('#dots button')).length === 7);
    await p.click('#next');
    await p.waitForTimeout(500);
    check('next station marks dot 2', await p.$eval('#dots li:nth-child(2) button', (e) => e.getAttribute('aria-current')) === 'true');
    await p.click('button[data-open="work"]');
    check('work panel opens', await p.isVisible('#panel'));
    const n = (await p.$$('#panel ul.work li')).length;
    check('work panel lists 20 projects', n === 20, n);
    await p.click('#panel ul.work li:first-child button');
    const title = await p.textContent('#panel h3');
    check('project detail opens', /Javits/.test(title || ''), title);
    check('pending-approval note shown', await p.isVisible('#panel .note'));
    await p.screenshot({ path: path.join(OUT, 'panel_project.png') });
    await p.keyboard.press('Escape');
    check('escape closes panel', !(await p.isVisible('#panel')));
    await p.click('button[data-open="art"]');
    check('art panel says placeholder', /placeholder/i.test(await p.textContent('#panel') || ''));
    await p.click('#panel-close');
    await p.click('#textmode');
    check('text version opens', await p.isVisible('#text'));
    check('text version lists projects', (await p.$$('#text article')).length === 20);
    await p.click('#back3d');
    check('back to 3D', !(await p.isVisible('#text')));
    check('sound off by default', (await p.getAttribute('#sound', 'aria-pressed')) === 'false');
    await p.close();
  }

  // 3. opening sequence: titles and quote appear, skip works
  {
    const p = await b.newPage({ viewport: { width: 1280, height: 720 } });
    await p.goto(BASE + '?tier=low&pr=0.5', { timeout: 120000 });
    await ready(p);
    await p.waitForTimeout(2500);
    check('wordmark shown in the opening', await p.$eval('#titles h1', (e) => e.classList.contains('on')));
    await p.screenshot({ path: path.join(OUT, 'opening_title.png') });
    check('skip button shown', await p.isVisible('#skip'));
    await p.click('#skip');
    check('skip reveals the interface', await p.isVisible('#chrome'));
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

  check('no page errors', errors.length === 0, errors.slice(0, 10));
  await b.close();
  const failed = results.filter((r) => !r.ok);
  fs.writeFileSync(path.join(OUT, 'report.json'), JSON.stringify(results, null, 1));
  console.log(JSON.stringify({ passed: results.length - failed.length, failed: failed.length, failures: failed }, null, 1));
  process.exit(failed.length ? 1 : 0);
})();
