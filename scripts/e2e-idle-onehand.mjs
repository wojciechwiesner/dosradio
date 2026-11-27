// Browser proof for lean-back idle mode and the one-hand mobile layout.
// Usage: npx vite preview --port 4179 --strictPort &  then
//   PLAYWRIGHT_FROM=/path/to/dir/with/node_modules/playwright node scripts/e2e-idle-onehand.mjs
// Playwright is not a project dependency; it is resolved from PLAYWRIGHT_FROM (a package.json path) or the normal module path.
import { createRequire } from 'node:module';
import { mkdirSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';

const BASE = process.env.BASE_URL ?? 'http://localhost:4179';
const OUT = process.env.SHOTS_DIR ?? join(homedir(), 'Desktop/projects/files/ambiradio/design-audit/impl/idle-onehand');
const require = createRequire(process.env.PLAYWRIGHT_FROM ?? import.meta.url);
const { chromium } = require('playwright');
mkdirSync(OUT, { recursive: true });

let failures = 0;
const check = (name, ok, detail = '') => {
  if (!ok) failures += 1;
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? `  (${detail})` : ''}`);
};
const GL_ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--autoplay-policy=no-user-gesture-required'];
const url = '/?view=classic&ambidebug=1';

async function desktop(browser) {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  await page.goto(BASE + url);
  await page.waitForFunction(() => window.__ambiDebug && typeof window.__ambiDebug.forcePlaying === 'function');
  // No live backend in preview: the radio cannot reach "playing", so force the idle machine's playing input.
  await page.evaluate(() => { window.__ambiDebug.level = 0.55; window.__ambiDebug.kick = 0.7; window.__ambiDebug.forcePlaying(true); });
  await page.mouse.move(700, 400);
  await page.mouse.move(720, 420);
  await page.screenshot({ path: join(OUT, 'desktop-normal.png') });
  await page.waitForTimeout(14_500);
  const lean = await page.evaluate(() => ({
    on: document.body.classList.contains('lean-back'),
    topbar: getComputedStyle(document.querySelector('.topbar')).opacity,
    section: getComputedStyle(document.querySelector('#stations')).opacity,
    title: getComputedStyle(document.getElementById('nowStation')).opacity,
    boost: window.__ambiDebug.boost,
    cursor: getComputedStyle(document.body).cursor,
    kickVar: getComputedStyle(document.documentElement).getPropertyValue('--ambi-kick'),
    tint: getComputedStyle(document.documentElement).getPropertyValue('--ambi-tint'),
    glow: getComputedStyle(document.getElementById('play')).boxShadow,
  }));
  console.log(JSON.stringify(lean));
  check('desktop: body.lean-back after 14.5 s', lean.on);
  check('desktop: chrome opacity < 0.3', Number(lean.topbar) < 0.3 && Number(lean.section) < 0.3, `${lean.topbar} / ${lean.section}`);
  check('desktop: title stays readable (>= 0.8)', Number(lean.title) >= 0.8, lean.title);
  check('desktop: ambient boost > 0.9', lean.boost > 0.9, String(lean.boost));
  check('desktop: cursor hidden', lean.cursor === 'none', lean.cursor);
  check('desktop: --ambi-kick driven by audio', Number(lean.kickVar) > 0, lean.kickVar);
  check('desktop: transport has glow', lean.glow !== 'none' && lean.glow.length > 10);
  await page.screenshot({ path: join(OUT, 'desktop-lean-back.png') });
  await page.mouse.move(722, 421); // 2 px: jitter, must not exit
  await page.waitForTimeout(150);
  check('desktop: 2 px jitter does not exit', await page.evaluate(() => document.body.classList.contains('lean-back')));
  await ctx.close();
}

async function desktopExit(browser) {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  await page.goto(BASE + url);
  await page.waitForFunction(() => window.__ambiDebug && typeof window.__ambiDebug.forcePlaying === 'function');
  await page.evaluate(() => window.__ambiDebug.forcePlaying(true));
  await page.mouse.move(700, 400);
  await page.waitForFunction(() => document.body.classList.contains('lean-back'), null, { timeout: 16_000 });
  await page.evaluate(() => {
    window.__exit = null;
    new MutationObserver(() => { if (!document.body.classList.contains('lean-back') && window.__exit === null) window.__exit = performance.now(); })
      .observe(document.body, { attributes: true, attributeFilter: ['class'] });
    document.addEventListener('pointermove', () => { window.__moveAt ??= performance.now(); }, { once: true, capture: true });
  });
  await page.mouse.move(760, 460, { steps: 4 });
  await page.waitForFunction(() => window.__exit !== null, null, { timeout: 2000 });
  const ms = await page.evaluate(() => window.__exit - window.__moveAt);
  check('desktop: mouse move exits lean-back within 400 ms', ms < 400, `${ms.toFixed(0)} ms`);
  await page.waitForTimeout(1200);
  const op = await page.evaluate(() => getComputedStyle(document.querySelector('.topbar')).opacity);
  check('desktop: chrome restored after exit', Number(op) > 0.9, op);
  await ctx.close();
}

async function reduced(browser) {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, reducedMotion: 'reduce' });
  const page = await ctx.newPage();
  await page.goto(BASE + url);
  await page.waitForFunction(() => window.__ambiDebug && typeof window.__ambiDebug.forcePlaying === 'function');
  await page.evaluate(() => window.__ambiDebug.forcePlaying(true));
  await page.mouse.move(700, 400);
  await page.waitForFunction(() => document.body.classList.contains('lean-back'), null, { timeout: 16_000 });
  const r = await page.evaluate(() => ({
    boost: window.__ambiDebug.boost,
    trans: getComputedStyle(document.querySelector('.topbar')).transitionDuration,
    kick: getComputedStyle(document.documentElement).getPropertyValue('--ambi-kick'),
  }));
  check('reduced motion: instant subtle boost (0 < boost < 1)', r.boost > 0 && r.boost < 1, String(r.boost));
  check('reduced motion: no transitions', /^0s/.test(r.trans), r.trans);
  check('reduced motion: static glow', Number(r.kick) === 0.35, r.kick);
  await ctx.close();
}

async function swipe(page, x0, y0, x1, y1) {
  const cdp = await page.context().newCDPSession(page);
  const steps = 8;
  await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x: x0, y: y0 }] });
  for (let i = 1; i <= steps; i += 1) {
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ x: x0 + ((x1 - x0) * i) / steps, y: y0 + ((y1 - y0) * i) / steps }] });
    await page.waitForTimeout(12);
  }
  await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
  await cdp.detach();
  await page.waitForTimeout(500);
}

async function mobile(browser) {
  const ctx = await browser.newContext({
    viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true,
  });
  const page = await ctx.newPage();
  await page.goto(BASE + url);
  await page.waitForSelector('#osDock');
  await page.waitForTimeout(800);
  check('mobile: one-hand class active', await page.evaluate(() => document.body.classList.contains('onehand')));
  const dock = await page.evaluate(() => {
    const r = document.getElementById('osDock').getBoundingClientRect();
    const play = document.getElementById('osPlay').getBoundingClientRect();
    return { top: r.top, h: innerHeight, playW: play.width, playH: play.height };
  });
  check('mobile: dock in bottom 45%', dock.top >= dock.h * 0.55, `top ${dock.top.toFixed(0)} of ${dock.h}`);
  check('mobile: play >= 72 px', dock.playW >= 72 && dock.playH >= 72, `${dock.playW}x${dock.playH}`);
  await page.screenshot({ path: join(OUT, 'mobile-dock.png') });

  const before = await page.textContent('#nowStation');
  await swipe(page, 320, 150, 70, 156);
  const afterLeft = await page.textContent('#nowStation');
  check('mobile: swipe left changes #nowStation', afterLeft !== before, `${before} -> ${afterLeft}`);
  await swipe(page, 70, 150, 320, 156);
  const afterRight = await page.textContent('#nowStation');
  check('mobile: swipe right goes back', afterRight === before, afterRight);
  await page.screenshot({ path: join(OUT, 'mobile-after-swipe.png') });

  await page.tap('#osNext');
  check('mobile: dock next changes station', (await page.textContent('#nowStation')) !== before);

  await swipe(page, 195, 676, 195, 500);
  const open1 = await page.evaluate(() => ({ open: document.getElementById('osSheet').classList.contains('open'), f: document.getElementById('osSheet').style.getPropertyValue('--os-f') }));
  check('mobile: swipe up on dock opens sheet at 40%', open1.open && open1.f === '0.4', JSON.stringify(open1));
  await page.waitForTimeout(500);
  await page.screenshot({ path: join(OUT, 'mobile-sheet-40.png') });
  check('mobile: aria-modal + focus inside sheet', await page.evaluate(() => document.getElementById('osSheet').getAttribute('aria-modal') === 'true' && document.getElementById('osSheet').contains(document.activeElement)));

  await page.tap('.os-grip-btn');
  await page.waitForTimeout(500);
  check('mobile: grip tap snaps to 92%', (await page.evaluate(() => document.getElementById('osSheet').style.getPropertyValue('--os-f'))) === '0.92');
  await page.screenshot({ path: join(OUT, 'mobile-sheet-92.png') });

  await page.keyboard.press('Escape');
  await page.waitForTimeout(500);
  check('mobile: Escape closes sheet', !(await page.evaluate(() => document.getElementById('osSheet').classList.contains('open'))));

  await page.tap('#osList');
  await page.waitForTimeout(400);
  await swipe(page, 195, 560, 195, 760); // drag the header down
  await page.waitForTimeout(500);
  check('mobile: drag down closes sheet', !(await page.evaluate(() => document.getElementById('osSheet').classList.contains('open'))));

  await page.tap('#osList');
  await page.waitForTimeout(400);
  await page.tap('.os-chip:nth-child(2)');
  const pick = await page.evaluate(() => document.querySelector('.os-row:not(.os-row-group)')?.dataset.stationId);
  check('mobile: chip filters list', !!pick);
  await page.screenshot({ path: join(OUT, 'mobile-sheet-chip.png') });
  await ctx.close();
}

const browser = await chromium.launch({ channel: 'chrome', headless: true, args: GL_ARGS });
try {
  await desktop(browser);
  await desktopExit(browser);
  await reduced(browser);
  await mobile(browser);
} finally {
  await browser.close();
}
console.log(failures ? `\n${failures} check(s) FAILED` : '\nall checks passed');
console.log(`screenshots: ${OUT}`);
process.exit(failures ? 1 : 0);
