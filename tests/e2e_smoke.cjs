// End-to-end smoke test: opens all 10 pages, runs the optimizer, a stress test and the VPP comparison, fails on any script error.
const { chromium } = require('playwright');
const BASE = process.env.BASE || 'http://localhost:8765';
(async () => {
  const b = await chromium.launch(); const pg = await b.newPage({ viewport: { width: 1280, height: 900 } });
  const errs = []; pg.on('console', m => { if (m.type() === 'error') errs.push(m.text()); }); pg.on('pageerror', e => errs.push('PAGEERR ' + e.message));
  if (process.env.D3_LOCAL) await pg.route(/cdn\.jsdelivr\.net.*d3/, r => r.fulfill({ path: process.env.D3_LOCAL, contentType: 'application/javascript' }));
  await pg.route(/fonts\.(googleapis|gstatic)/, r => r.abort());
  await pg.route(/api\.weather\.gov/, r => r.abort());
  await pg.goto(BASE + '/index.html#dashboard'); await pg.waitForTimeout(2500);
  await pg.screenshot({ path: (process.env.SHOTS || '/tmp') + '/dashboard.png', fullPage: false });
  for (const v of ['demand', 'scenarios', 'extreme', 'optimizer', 'vpp', 'investment', 'emissions', 'validation', 'sources']) {
    await pg.goto(BASE + '/index.html#' + v); await pg.waitForTimeout(800);
    if (v === 'optimizer') { await pg.click('#p-run'); await pg.waitForSelector('#p-res .kpis', { timeout: 20000 }); await pg.waitForTimeout(500); }
    if (v === 'extreme') { await pg.click('#x-run'); await pg.waitForSelector('#x-res .kpis', { timeout: 20000 }); await pg.waitForTimeout(500); }
    if (v === 'vpp') { await pg.click('#v-run'); await pg.waitForSelector('#v-res .kpis', { timeout: 30000 }); await pg.waitForTimeout(500); }
    if (v === 'scenarios') { await pg.click('#s-nwsgo'); await pg.waitForTimeout(800); }
    await pg.screenshot({ path: `${process.env.SHOTS || '/tmp'}/${v}.png`, fullPage: true });
  }
  // switch region from the menu and from the map, then solve in the new region
  await pg.goto(BASE + '/index.html#dashboard'); await pg.waitForTimeout(1500);
  await pg.selectOption('#region', 'NY'); await pg.waitForTimeout(1500);
  if ((await pg.textContent('#rg-desc')).indexOf('New York') < 0) errs.push('region menu did not switch to New York');
  await pg.click('#us-map path[data-r="CAL"]'); await pg.waitForTimeout(1500);
  if (await pg.inputValue('#region') !== 'CAL') errs.push('map click did not switch to California');
  await pg.screenshot({ path: (process.env.SHOTS || '/tmp') + '/dashboard-cal.png', fullPage: false });
  await pg.goto(BASE + '/index.html?region=MIDA#optimizer'); await pg.waitForTimeout(1500);
  await pg.click('#p-run'); await pg.waitForSelector('#p-res .kpis', { timeout: 30000 });
  if ((await pg.textContent('#p-res h3')).indexOf('Mid-Atlantic') < 0) errs.push('optimizer did not solve the Mid-Atlantic region');
  await pg.screenshot({ path: (process.env.SHOTS || '/tmp') + '/optimizer-mida.png', fullPage: true });
  const real = errs.filter(e => !/ERR_FAILED/.test(e));
  console.log('console errors:', JSON.stringify(real, null, 1));
  if (real.length) process.exitCode = 1;
  await b.close();
})();
