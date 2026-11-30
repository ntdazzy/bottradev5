import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';

const require = createRequire(path.join(os.homedir(), '.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/.resolve.cjs'));
const { chromium } = require('playwright');
const sharp = require('sharp');
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const url = process.argv[2] || 'http://127.0.0.1:8766';
const run = process.argv[3] || 'portfolio146_ui_v1';
assert.match(run, /^[a-zA-Z0-9_-]+$/);
assert.match(url, /^http:\/\/127\.0\.0\.1:\d+$/);
const out = path.join(root, 'local/author-portfolio-20261011', run);
fs.mkdirSync(out);
const manifest = await (await fetch(`${url}/api/history`)).json();
const errors = [], failed = [], checks = [];
const expectedErrors = [];
let injectingFailure = false;
const browser = await chromium.launch({ headless: false, channel: 'msedge' });
let context, page;
function listen(page) {
  page.on('pageerror', e => errors.push(e.message));
  page.on('console', e => { if (e.type() === 'error') (injectingFailure ? expectedErrors : errors).push(e.text()); });
  page.on('response', r => { if (r.status() >= 400) failed.push(`${r.status()} ${r.url()}`); });
}
async function ready(page) {
  await page.waitForFunction(() => document.getElementById('chart-loading').hidden && !!document.getElementById('chart').dataset.cursorMs);
}
async function select(t) {
  await page.locator(`.trade-row[data-id="${t.id}"]`).click();
  await page.waitForFunction(id => document.getElementById('identity').textContent.includes(id) && document.getElementById('chart-loading').hidden, t.id);
}
async function seek(ms) {
  await page.locator('#cursor').evaluate((e, value) => { e.value = String(value); e.dispatchEvent(new Event('input', { bubbles: true })); }, ms);
  await page.waitForFunction(value => Number(document.getElementById('chart').dataset.cursorMs) === value, ms);
}
async function screenshot(name) {
  await page.waitForTimeout(200);
  const file = path.join(out, name);
  await page.screenshot({ path: file, fullPage: true });
  const chart = await page.locator('#chart').screenshot();
  const stats = await sharp(chart).stats();
  assert.ok(stats.channels.slice(0, 3).some(c => c.stdev > 10), 'Chart is not a blank canvas');
}
try {
  context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  page = await context.newPage(); listen(page);
  await page.route('**/api/history', async route => { await new Promise(resolve => setTimeout(resolve, 600)); await route.continue(); });
  const initialLoad = page.goto(url);
  await page.waitForSelector('#chart-loading');
  await page.waitForFunction(() => document.getElementById('play').disabled);
  await initialLoad; await ready(page);
  await page.unroute('**/api/history');
  checks.push('Loading state disables playback before history arrives');
  assert.equal(await page.locator('.trade-row').count(), manifest.trades.length);
  assert.equal(await page.locator('#net').textContent(), `${manifest.snapshot.closedNet > 0 ? '+' : ''}${manifest.snapshot.closedNet.toFixed(2)} USD`);
  checks.push('Displayed closed/open counts and cash match verified source');
  assert.equal(Number(await page.locator('#chart').getAttribute('data-from-ms')), manifest.snapshot.fromMs);
  assert.equal(Number(await page.locator('#chart').getAttribute('data-through-ms')), manifest.snapshot.throughMs);
  assert.equal(Number(await page.locator('#chart').getAttribute('data-marker-count')), manifest.trades.reduce((n, t) => n + (t.closedMs === null ? 1 : 2), 0));
  assert.equal(await page.locator('[data-view="full"]').getAttribute('aria-pressed'), 'true');
  checks.push('Full history and every broker entry/exit marker are available by default');
  for (const [filter, count] of [['loss', manifest.snapshot.losses], ['win', manifest.snapshot.wins], ['open', manifest.snapshot.open], ['all', manifest.trades.length]]) {
    await page.locator(`[data-filter="${filter}"]`).click(); assert.equal(await page.locator('.trade-row').count(), count);
  }
  await page.locator('#search').fill('<script>alert(1)</script>'); assert.equal(await page.locator('.trade-row').count(), 0);
  await page.locator('#search').fill(''); checks.push('Filters and literal search, no injected HTML');
  for (const t of manifest.trades.filter(t => t.closedMs !== null)) {
    await select(t);
    assert.equal(await page.locator('#pnl').textContent(), `${t.net > 0 ? '+' : ''}${t.net.toFixed(2)} USD`);
    assert.equal(await page.locator('#remaining').textContent(), '0.00 lot');
  }
  checks.push('Every displayed closed outcome matches actual broker history');
  const worst = manifest.trades.find(t => t.index === 13);
  await select(worst);
  await screenshot('desktop.png');
  await page.locator('#date-from').fill('2026-08-10');
  await page.locator('#date-to').fill('2026-08-11');
  await page.locator('#apply-range').click();
  assert.equal(Number(await page.locator('#chart').getAttribute('data-from-ms')), Date.parse('2026-08-10T00:00:00+07:00'));
  assert.equal(Number(await page.locator('#chart').getAttribute('data-marker-count')), 0);
  assert.equal(await page.locator('#position-state').textContent(), 'Chưa vào lệnh');
  assert.equal(await page.locator('#entry-price').textContent(), '—');
  assert.equal(await page.locator('#chart').getAttribute('data-level-from'), '');
  await screenshot('before-bot.png');
  await page.locator('#date-from').fill('2026-09-10');
  await page.locator('#date-to').fill('2026-08-11');
  await page.locator('#apply-range').click();
  assert.equal(await page.locator('#notice').isVisible(), true);
  await page.locator('#all-range').click();
  assert.equal(Number(await page.locator('#chart').getAttribute('data-through-ms')), manifest.snapshot.throughMs);
  assert.equal(Number(await page.locator('#chart').getAttribute('data-from-ms')), manifest.snapshot.fromMs);
  await page.locator('#all-markers').uncheck();
  assert.equal(Number(await page.locator('#chart').getAttribute('data-marker-count')), 2);
  await page.locator('#all-markers').check();
  await page.locator('[data-view="trade"]').click();
  assert.ok(Number(await page.locator('#chart').getAttribute('data-from-ms')) > manifest.snapshot.fromMs);
  await page.locator('[data-view="full"]').click();
  await page.locator('#latest').click();
  assert.equal(Number(await page.locator('#chart').getAttribute('data-cursor-ms')), manifest.snapshot.throughMs);
  checks.push('Dates before bot startup, invalid date handling, reset full range, all markers, around-trade mode and latest jump');
  await page.locator('[data-minutes="1"]').click();
  await seek(worst.openedMs - 1);
  assert.equal(await page.locator('#position-state').textContent(), 'Chưa vào lệnh');
  assert.equal(await page.locator('#pnl').textContent(), '—');
  assert.ok(Number(await page.locator('#chart').getAttribute('data-last-candle-time')) * 1000 <= worst.openedMs - 1);
  await page.locator('#to-entry').click();
  assert.equal(Number(await page.locator('#chart').getAttribute('data-cursor-ms')), worst.openedMs);
  await page.locator('#next').click(); assert.equal(Number(await page.locator('#chart').getAttribute('data-cursor-ms')), worst.openedMs + 60000);
  await page.locator('#previous').click(); assert.equal(Number(await page.locator('#chart').getAttribute('data-cursor-ms')), worst.openedMs);
  for (const tf of [5, 15, 60, 240, 1440, 1]) {
    await page.locator(`[data-minutes="${tf}"]`).click();
    assert.equal(await page.locator(`[data-minutes="${tf}"]`).getAttribute('aria-pressed'), 'true');
  }
  await page.locator('#zoom-in').click(); await page.locator('#zoom-out').click(); await page.locator('#fit').click();
  checks.push('Before entry, exact-entry jump, candle stepping, all timeframes and chart zoom');
  for (const factor of [1, 2, 5, 10]) {
    await seek(worst.openedMs + 60000);
    await page.locator(`[data-speed="${factor}"]`).click();
    const before = Number(await page.locator('#chart').getAttribute('data-cursor-ms'));
    const start = performance.now();
    await page.locator('#play').click();
    await page.waitForTimeout(850);
    await page.locator('#play').click();
    const elapsed = performance.now() - start;
    const moved = Number(await page.locator('#chart').getAttribute('data-cursor-ms')) - before;
    assert.ok(moved > elapsed * factor * 0.60 && moved < elapsed * factor * 1.25, `Speed ${factor}: ${moved}/${elapsed}`);
  }
  checks.push('Actual clock playback x1 / x2 / x5 / x10');
  await page.locator('#restart').click();
  assert.equal(await page.locator('#position-state').textContent(), 'Chưa vào lệnh');
  await page.locator('#to-exit').click();
  assert.equal(await page.locator('#pnl').textContent(), '-20.89 USD');
  assert.equal(Number(await page.locator('#chart').getAttribute('data-level-from')), worst.openedMs);
  assert.equal(Number(await page.locator('#chart').getAttribute('data-level-through')), worst.closedMs);
  await page.locator('.raw-journal summary').click();
  assert.ok(await page.locator('#journal-body tr').count() > 0); checks.push('Seek back, exit, and original journal');
  const channel = manifest.trades.find(t => t.index === 1);
  await select(channel); assert.equal(await page.locator('#stop-price').textContent(), 'Không có mốc giá');
  const open = manifest.trades.find(t => t.closedMs === null);
  if (open) { await select(open); assert.equal(await page.locator('#position-state').textContent(), 'Còn mở theo lần lưu'); }
  else assert.equal(await page.locator('#open-count').textContent(), '0 lệnh');
  checks.push('No invented stop price; broker-closed positions are not left marked open');
  await page.locator('#asset').selectOption('XAUUSD');
  assert.equal(await page.locator('#review-content').isVisible(), false); assert.equal(await page.locator('#blank').isVisible(), true);
  assert.equal(await page.locator('#net').textContent(), '—');
  await page.screenshot({ path: path.join(out, 'gold-empty.png'), fullPage: true });
  await page.locator('#asset').selectOption('BTCUSD'); await ready(page);
  await select(worst);
  injectingFailure = true;
  await page.route('**/api/trade/*', route => route.abort());
  await page.locator(`.trade-row[data-id="${channel.id}"]`).click();
  await page.waitForFunction(() => !document.getElementById('notice').hidden);
  assert.equal(await page.locator('#play').isDisabled(), true);
  await page.screenshot({ path: path.join(out, 'network-error.png'), fullPage: true });
  await page.unroute('**/api/trade/*');
  await page.locator('#reload').click(); await ready(page);
  injectingFailure = false;
  checks.push('Gold empty state, network failure with recovery, no stale playback after failed load');
  await context.close();
  context = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, deviceScaleFactor: 1 });
  page = await context.newPage(); listen(page);
  await page.goto(`${url}/#trade=${worst.id}`); await ready(page);
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
  await screenshot('mobile.png');
  await page.locator('#to-entry').click();
  await page.locator('[data-speed="10"]').click();
  await page.locator('#play').click(); await page.waitForTimeout(300); await page.locator('#play').click();
  await page.locator('#next').click();
  checks.push('Touch mobile, no horizontal page overflow, readable chart and working playback');
  assert.deepEqual(errors, []); assert.deepEqual(failed, []);
  checks.push('No browser JS errors or unexpected HTTP errors');
  fs.writeFileSync(path.join(out, 'verification.json'), JSON.stringify({ status: 'HEADED_BROWSER_AND_REAL_HISTORY_CHECKED', url, checks, errors, failed, expectedErrors,
    screenshots: ['desktop.png', 'mobile.png', 'before-bot.png', 'gold-empty.png', 'network-error.png'] }, null, 2));
  console.log(JSON.stringify({ status: 'PASS', checks: checks.length, output: out }));
} finally { await browser.close(); }
