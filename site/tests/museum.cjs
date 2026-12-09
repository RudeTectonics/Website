/**
 * The museum (site/index.html) in headless Chromium (software WebGL): the line sequence, the pavilion, the wings, the
 * Javits project stages A-G, the sheets, the text version and a phone layout. Screenshots go to OUT_DIR.
 *
 *   node site/tests/museum.cjs [BASE_URL] [OUT_DIR]
 */
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

const BASE = process.argv[2] || 'http://localhost:5190/';
const OUT = process.argv[3] || 'museum-test-out';
fs.mkdirSync(OUT, { recursive: true });
const ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'];
const results = [];
const check = (name, ok, detail) => { results.push({ name, ok: !!ok, detail }); };
const shot = (p, n) => p.screenshot({ path: path.join(OUT, n + '.png') });
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

async function ready(p, states = ['ready', 'fallback'], timeout = 180000) {
  await p.waitForFunction((s) => window.__museum && s.includes(window.__museum.state), states, { timeout, polling: 300 });
  return p.evaluate(() => window.__museum);
}
async function settled(p, place, timeout = 60000) {
  await p.waitForFunction((pl) => document.body.dataset.place === pl && !document.getElementById('compass').classList.contains('moving'), place, { timeout, polling: 200 });
  await wait(900);
}

(async () => {
  const b = await chromium.launch({ args: ARGS });
  const errors = [];
  const page = async (vp, url, label) => {
    const p = await b.newPage({ viewport: vp });
    p.on('pageerror', (e) => errors.push(`${label}: ${e.message}`));
    p.on('console', (m) => { if (m.type() === 'error' && !/favicon/.test(m.text())) errors.push(`${label}: ${m.text()}`); });
    await p.goto(BASE + url, { timeout: 120000 });
    return p;
  };

  // 1. the threshold
  {
    const p = await page({ width: 1280, height: 720 }, '?pr=1', 'gate');
    const m = await ready(p, ['gate', 'ready', 'fallback']);
    check('threshold shows with sound choice', m.state === 'gate' && await p.isVisible('#gate-sound'), m);
    await shot(p, '01_gate');
    await p.close();
  }

  // 2. the line sequence, frozen at moments
  for (const t of [0.6, 1.6, 2.8, 4.2, 5.4, 6.4, 7.6]) {
    const p = await page({ width: 1280, height: 720 }, `?pr=1&t=${t}`, `line ${t}`);
    await ready(p);
    await wait(t < 1.3 ? 2500 : 1200);
    await shot(p, `02_line_${String(t).replace('.', '_')}`);
    await p.close();
  }

  // 3. pavilion, wings, the Javits project
  {
    const p = await page({ width: 1280, height: 720 }, '?intro=0&pr=1', 'museum');
    const m = await ready(p);
    check('museum ready', m.state === 'ready', m);
    await settled(p, 'pavilion');
    await wait(1600);
    await shot(p, '03_pavilion');
    check('three signs over the portals', (await p.$$('.sign.on')).length === 3);
    check('compass visible', await p.isVisible('#compass'));
    check('top bar has works, about, services, contact', (await p.$$('#top [data-sheet]')).length === 4);

    const rendered = await p.evaluate(async () => Object.keys((await (await fetch('museum/museum.json')).json()).plates));
    if (rendered.includes('art') && rendered.includes('vision')) {
      await p.keyboard.press('ArrowLeft');
      await settled(p, 'art');
      await shot(p, '04_art');
      await p.keyboard.press('ArrowRight');
      await settled(p, 'pavilion');
      await p.keyboard.press('ArrowRight');
      await settled(p, 'vision');
      await shot(p, '05_vision');
      await p.click('#compass .c-s');
      await settled(p, 'pavilion');
    } else results.push({ name: 'art and vision wings (not rendered yet: skipped)', ok: true });

    // forward: the Architecture wing; the whole wall first
    await p.mouse.wheel(0, 240);
    await settled(p, 'architecture');
    await shot(p, '06_architecture_wall');
    check('hash follows the place', (await p.evaluate(() => location.hash)) === '#architecture');

    // stage A: hover on the Javits frame
    const r = await p.evaluate(() => {
      const fr = window.__museumDebug.rect('javits');
      return fr;
    });
    await p.mouse.move(r.x + r.w / 2, r.y + r.h / 2);
    await wait(800);
    await shot(p, '07_stageA_hover');
    check('hover label on the Javits frame', await p.evaluate(() => [...document.querySelectorAll('.label.on')].some((e) => /Javits/.test(e.textContent))));

    // stages B-E
    await p.mouse.click(r.x + r.w / 2, r.y + r.h / 2);
    await settled(p, 'architecture').catch(() => undefined);
    await p.waitForFunction(() => document.body.classList.contains('in-project'), null, { timeout: 60000 });
    await wait(900); await shot(p, '08_stageB_open');
    await p.waitForFunction(() => document.getElementById('info').classList.contains('on'), null, { timeout: 30000 });
    await wait(1200);
    await shot(p, '11_stageE_panel');
    // stage C, held at moments: lines, shadows, textures, colour
    await p.click('#info-fold'); await wait(1200);
    for (const v of [0, 0.18, 0.4, 0.62, 0.84, 1]) {
      await p.evaluate((x) => window.__museumDebug.freezeP(x), v); await wait(700);
      await shot(p, `10_stageC_${String(v).replace('.', '_')}`);
    }
    await p.evaluate(() => window.__museumDebug.freezeP(undefined));
    await p.click('#info-fold'); await wait(1000);
    check('project URL is shareable', (await p.evaluate(() => location.hash)) === '#works-javits');
    check('panel names the role', await p.evaluate(() => /Construction Administration/.test(document.getElementById('info').textContent)));
    check('panel credits the architects', await p.evaluate(() => /TVS Design/.test(document.getElementById('info').textContent)));
    // stage F: a further image, and a drawing
    await p.click('[data-img="1"]'); await wait(1400); await shot(p, '12_stageF_image');
    await p.click('[data-img="4"]'); await wait(1400); await shot(p, '13_stageF_drawing');
    await p.click('#info-fold'); await wait(1000); await shot(p, '14_panel_folded');
    await p.click('#info-fold'); await wait(800);
    await p.click('[data-img="0"]'); await wait(1200);
    // stage G
    await p.click('#info-close');
    await p.waitForFunction(() => !document.body.classList.contains('in-project'), null, { timeout: 30000 });
    await settled(p, 'architecture');
    await shot(p, '15_stageG_back');
    check('returns to the wall it came from', (await p.evaluate(() => document.body.dataset.place)) === 'architecture');

    // along the wall
    await p.keyboard.press('ArrowUp');
    await p.waitForFunction(() => /architecture-javits/.test(location.hash), null, { timeout: 30000 });
    await wait(1500); await shot(p, '16_close_javits');
    await p.keyboard.press('ArrowRight');
    await wait(2600); await shot(p, '17_close_next');

    // sheets
    for (const s of ['works', 'about', 'services', 'contact']) {
      await p.click(`[data-sheet="${s}"]`); await wait(900);
      await shot(p, `18_sheet_${s}`);
      check(`sheet ${s} opens`, await p.isVisible('#sheet'));
      await p.click('#sheet-close'); await wait(600);
    }
    await p.close();
  }

  // 4. a shared project link opens the project directly
  {
    const p = await page({ width: 1440, height: 900 }, '?pr=1#works-javits', 'deep');
    await ready(p);
    await p.waitForFunction(() => document.getElementById('info').classList.contains('on'), null, { timeout: 90000 });
    await wait(1200);
    await shot(p, '19_deeplink_javits');
    check('deep link opens Javits', true);
    await p.close();
  }

  // 5. phone
  {
    const p = await page({ width: 390, height: 844 }, '?intro=0&pr=1', 'phone');
    await ready(p);
    await settled(p, 'pavilion'); await wait(1200);
    await shot(p, '20_phone_pavilion');
    await p.evaluate(() => { location.hash = '#works-javits'; });
    await p.waitForFunction(() => document.getElementById('info').classList.contains('on'), null, { timeout: 90000 });
    await wait(1200);
    await shot(p, '21_phone_project');
    await p.close();
  }

  // 5b. the older address form still opens a project
  {
    const p = await page({ width: 1280, height: 720 }, '?pr=1#/works/javits', 'old-link');
    await ready(p);
    await p.waitForFunction(() => document.getElementById('info').classList.contains('on'), null, { timeout: 90000 });
    check('older #/works/ID link still opens the project', true);
    await p.close();
  }

  // 6. text version
  {
    const p = await page({ width: 1280, height: 720 }, '?intro=0&pr=1#text', 'text');
    await ready(p); await wait(800);
    check('text version lists Javits', await p.evaluate(() => /Javits/.test(document.getElementById('text').textContent)));
    await shot(p, '22_text');
    await p.close();
  }

  check('no page errors', errors.length === 0, errors.slice(0, 12));
  await b.close();
  const failed = results.filter((r) => !r.ok);
  console.log(JSON.stringify({ passed: results.length - failed.length, failed: failed.length, failures: failed }, null, 1));
  process.exit(failed.length ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });
