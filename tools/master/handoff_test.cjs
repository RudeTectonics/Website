/**
 * Handoff lab checks in headless Chromium (software WebGL). Start the lab first: `npm run lab -- --port 5180`.
 *
 *   node tools/master/handoff_test.cjs http://localhost:5180/ OUT_DIR
 *
 * Writes screenshots to OUT_DIR and prints JSON lines; the pixel metrics are computed afterwards by
 * continuity_metrics.py against final_frame.png.
 */
const { chromium } = require('playwright');
const path = require('path');

const [base, out] = process.argv.slice(2);
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'];

async function page(browser, opts = {}) {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1, ...opts });
  const p = await ctx.newPage();
  p.errors = [];
  p.on('pageerror', (e) => p.errors.push(e.message));
  p.on('console', (m) => { if (m.type() === 'error') p.errors.push(m.text()); });
  return p;
}
const waitState = (p, states, timeout = 240000) =>
  p.waitForFunction((s) => window.__handoff && s.includes(window.__handoff.state), states, { timeout });

(async () => {
  const b = await chromium.launch({ args: ARGS });
  const report = (o) => console.log(JSON.stringify(o));

  // 1. still frames: the handoff frame, the live scene alone, and three positions after walking and turning
  for (const [name, q] of [
    ['handoff', 'test=handoff'], ['live', 'test=live'],
    ['move_1.5m_4deg', 'test=handoff&pose=1.5,0,4'], ['move_4m_12deg', 'test=handoff&pose=4,1,12'],
    ['move_8m_30deg', 'test=handoff&pose=8,2,30'],
  ]) {
    const p = await page(b);
    const t0 = Date.now();
    await p.goto(`${base}?${q}`);
    await waitState(p, ['interactive', 'fallback']);
    await p.waitForTimeout(1200);
    await p.screenshot({ path: path.join(out, `${name}.png`) });
    const st = await p.evaluate(() => window.__handoff);
    report({ name, state: st.state, photoWeight: st.photoWeight, readyAfterSeconds: (Date.now() - t0) / 1000, errors: p.errors });
    await p.context().close();
  }

  // 2. the real flow: preload, film plays, no control before the handoff, skip works, control after it
  {
    const p = await page(b);
    await p.goto(base);
    await waitState(p, ['film', 'fallback']);
    const during = await p.evaluate(() => ({ state: window.__handoff.state, skipVisible: !document.getElementById('skip').hidden,
      loaderHidden: document.getElementById('loader').hidden || getComputedStyle(document.getElementById('loader')).opacity === '0' }));
    await p.waitForTimeout(2500);
    const t = await p.evaluate(() => document.getElementById('film').currentTime);
    await p.keyboard.press('Escape');
    await waitState(p, ['interactive'], 10000);
    await p.waitForTimeout(800);
    const after = await p.evaluate(() => ({ state: window.__handoff.state, filmHidden: document.getElementById('film').hidden }));
    report({ name: 'film_then_skip', during, filmTimeBeforeSkip: t, after, errors: p.errors });
    await p.context().close();
  }

  // 3. reduced motion: no film, straight to the interactive still
  {
    const p = await page(b, { reducedMotion: 'reduce' });
    await p.goto(base);
    await waitState(p, ['interactive', 'fallback']);
    const st = await p.evaluate(() => ({ state: window.__handoff.state, filmHidden: document.getElementById('film').hidden }));
    report({ name: 'reduced_motion', ...st, errors: p.errors });
    await p.context().close();
  }

  // 4. fallback: block the scene file; the still must appear
  {
    const p = await page(b);
    await p.route('**/master_plaza*.glb', (r) => r.abort());
    await p.goto(`${base}?test=handoff`);
    await waitState(p, ['fallback', 'interactive'], 60000);
    await p.waitForTimeout(1000);
    await p.screenshot({ path: path.join(out, 'fallback.png') });
    const st = await p.evaluate(() => ({ state: window.__handoff.state, stillShown: !document.getElementById('still').hidden }));
    report({ name: 'fallback_on_load_failure', ...st });
    await p.context().close();
  }

  // 5. other window shapes keep the same framing as the film (cover crop): portrait phone and ultra-wide
  for (const [name, vp] of [['portrait_390x844', { width: 390, height: 844 }], ['wide_1920x800', { width: 1920, height: 800 }]]) {
    const p = await page(b, { viewport: vp });
    await p.goto(`${base}?test=handoff`);
    await waitState(p, ['interactive', 'fallback']);
    await p.waitForTimeout(1000);
    await p.screenshot({ path: path.join(out, `${name}.png`) });
    report({ name, state: await p.evaluate(() => window.__handoff.state), errors: p.errors });
    await p.context().close();
  }
  await b.close();
})();
