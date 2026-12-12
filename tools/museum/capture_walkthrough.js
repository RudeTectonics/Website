// Frame-exact walkthrough capture: the page's clock is faked and advanced 1/FPS s per frame, so the motion is smooth
// whatever the speed of this (software) renderer. The film itself is spliced in afterwards from the file.
const { chromium } = require('playwright');
const fs = require('fs');
const S = '/tmp/claude-0/s/794546843775/scratchpad/vid/';
const FPS = 25, DT = 1000 / FPS;
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--autoplay-policy=no-user-gesture-required'] });
  const p = await b.newPage({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1 });
  p.on('pageerror', (e) => console.log('pageerror', e.message));
  // the test browser has no H.264: give it a VP9 copy of the film, only so its last frame can be shown under the lines
  await p.route('**/film3/parallax_film.mp4', (r) => r.fulfill({ path: S + 'film_test.webm', contentType: 'video/webm' }));
  await p.clock.install({ time: 0 });
  await p.clock.pauseAt(1000);                       // nothing moves until a frame is taken
  await p.goto('http://localhost:5190/', { waitUntil: 'load' });
  let seg = '', n = 0;
  const segment = (name) => { seg = name; n = 0; fs.mkdirSync(S + 'f_' + name, { recursive: true }); };
  const shot = async () => { await p.screenshot({ path: `${S}f_${seg}/${String(n++).padStart(5, '0')}.jpg`, type: 'jpeg', quality: 90 }); };
  const capture = async (sec) => { const k = Math.round(sec * FPS); for (let i = 0; i < k; i++) { await p.clock.runFor(DT); await shot(); } };
  // advance time without recording until a condition holds (loading); real time passes too, for network and decoding
  const until = async (fn, arg, max = 600) => { for (let i = 0; i < max; i++) { if (await p.evaluate(fn, arg)) return true; await p.clock.runFor(DT); await p.waitForTimeout(60); } console.log('timeout', fn.toString()); return false; };
  const dbg = (f, ...a) => p.evaluate(([f, a]) => { window.__museumDebug[f](...a); }, [f, a]);
  const at = () => p.evaluate(() => window.__museumDebug.at());

  // 1. the threshold, not recorded this time
  await p.waitForFunction(() => window.__museum && window.__museum.state === 'gate', null, { timeout: 60000 });
  await p.evaluate(() => document.fonts.ready);
  await p.waitForTimeout(3000);
  for (let i = 0; i < 14 * FPS; i++) await p.clock.runFor(DT);
  // 2. enter; once the film really plays, hold it on its last frame and end it, as the real film does
  await p.click('#gate-enter');
  await p.waitForFunction(() => { const v = document.getElementById('filmv'); return !v.paused && v.currentTime > 0.2; }, null, { timeout: 30000 });
  await p.evaluate(async () => {
    const v = document.getElementById('filmv');
    v.pause();
    // the film's own last frame (the test copy cannot seek reliably): exactly what the ended film shows
    v.poster = 'film3/last.jpg'; v.removeAttribute('src'); v.load();
  });
  await p.waitForTimeout(2000);                         // the gate's fade (real-time CSS) is over
  await p.evaluate(() => { const v = document.getElementById('filmv'); v.onended && v.onended(new Event('ended')); });
  await until(() => document.getElementById('film').style.opacity !== '', null, 300);
  segment('line2');
  await capture(10.4);
  console.log('line done', await at());
  // 3. the museum
  segment('museum');
  await capture(2.0);
  await p.keyboard.press('ArrowUp');                                       // to the Architecture hall
  await until(() => !!document.querySelector('#compass.moving'), null, 300);
  await capture(6.5);
  await until(() => window.__museumDebug.at() === 'a0' && !document.querySelector('#compass.moving'));
  await capture(0.8);
  // look to the left wall, by hand
  await p.mouse.move(640, 380); await p.mouse.down();
  for (let i = 0; i < 30; i++) { await p.mouse.move(640 + i * 12, 380); await p.clock.runFor(DT); await shot(); }
  await p.mouse.up();
  await capture(1.6);
  await p.mouse.move(1000, 380); await p.mouse.down();
  for (let i = 0; i < 30; i++) { await p.mouse.move(1000 - i * 12, 380); await p.clock.runFor(DT); await shot(); }
  await p.mouse.up();
  await capture(1.0);
  await p.keyboard.press('ArrowUp');                                       // on along the hall
  await until(() => !!document.querySelector('#compass.moving'), null, 300);
  await capture(4.6);
  await capture(0.8);
  // Javits: walk to it, come close, the drawing becomes the photograph, its text
  await dbg('openItem', 'arch_end');
  await capture(26);
  await dbg('closeProject');
  await capture(4.2);
  // the garden gallery
  await dbg('travel', 'art');
  await until(() => !!document.querySelector('#compass.moving'), null, 400);
  await capture(16);
  await until(() => window.__museumDebug.at() === 'g0' && !document.querySelector('#compass.moving'));
  await capture(1.5);
  await p.keyboard.press('ArrowUp');
  await until(() => !!document.querySelector('#compass.moving'), null, 300);
  await capture(4.4);
  await dbg('openItem', 'art_s3');
  await capture(7);
  await dbg('closeProject');
  await capture(2.6);
  // Concepts
  await dbg('travel', 'vision');
  await until(() => !!document.querySelector('#compass.moving'), null, 400);
  await capture(16);
  await until(() => window.__museumDebug.at() === 'c0' && !document.querySelector('#compass.moving'));
  await p.mouse.move(640, 380); await p.mouse.down();
  for (let i = 0; i < 40; i++) { await p.mouse.move(640 - i * 10, 380); await p.clock.runFor(DT); await shot(); }
  await p.mouse.up();
  await capture(3.0);
  console.log('museum done', await at());
  await b.close();
})().catch((e) => { console.error('FAIL', e); process.exit(1); });
