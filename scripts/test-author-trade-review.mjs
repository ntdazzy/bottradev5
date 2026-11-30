import assert from 'node:assert/strict';
import fs from 'node:fs';
import { candlesAt, positionAt, frameAt, timeline, upperBound, MINUTE } from '../dashboard/trade-review/engine.mjs';

const fixture = {
  fromMs: 0, throughMs: 300000, contractSize: 1,
  quotes: [[0, 100, 102], [10000, 105, 107], [30000, 90, 92], [60000, 95, 97], [61000, 120, 122], [61000, 121, 123], [180000, 98, 100]],
  bars: [[0, 60000, 100, 109, 90, 95, 5], [60000, 120000, 95, 150, 95, 140, 5], [180000, 240000, 98, 100, 98, 99, 5]],
  trade: { label: 'Test', minutes: 1, side: 1, entry: 102, openedMs: 5000, closedMs: 90000, knownMs: 0,
    journal: [], deals: [{ ms: 5000, kind: 0, volume: 0.01, profit: 0, commission: -0.1, swap: 0, fee: 0, price: 102 },
      { ms: 90000, kind: 1, volume: 0.01, profit: 0.4, commission: 0, swap: 0, fee: 0, price: 142 }] },
};
let checks = 0;
function check(name, test) { test(); checks++; console.log(`PASS ${name}`); }
check('No future candle high/low or close', () => {
  assert.deepEqual(candlesAt(fixture, 10000).candles, [{ time: 0, open: 100, high: 105, low: 100, close: 105 }]);
  assert.equal(candlesAt(fixture, 61000).candles.at(-1).high, 121);
  assert.equal(candlesAt(fixture, 120000).candles[1].high, 150);
});
check('Larger candles use only known one-minute candles and current quotes', () => {
  assert.equal(candlesAt(fixture, 61000, 5).candles[0].high, 121);
  assert.equal(candlesAt(fixture, 61000, 5).candles[0].low, 90);
});
check('Missing minute stays blank', () => {
  const frame = candlesAt(fixture, 240000);
  assert.deepEqual(frame.candles.find(c => c.time === 120), { time: 120 });
  assert.equal(frame.missingMinutes, 1);
  assert.equal(candlesAt(fixture, 240000, 5).missingMinutes, 1);
});
check('Buy closes at Bid; no stale pre-fill quote assumed as post-fill', () => {
  assert.equal(positionAt(fixture, 4999).pnl, null);
  assert.equal(positionAt(fixture, 5000).pnl, null);
  assert.equal(positionAt(fixture, 10000).floating, 0.03);
  assert.equal(positionAt(fixture, 10000).pnl, -0.07);
});
check('Sell closes at Ask', () => {
  const sell = { ...fixture, trade: { ...fixture.trade, side: -1, entry: 100 } };
  assert.equal(positionAt(sell, 10000).floating, -0.07);
});
check('Broker cash and partial remaining volume', () => {
  assert.ok(Math.abs(positionAt(fixture, 90000).pnl - 0.3) < 1e-12);
  assert.equal(positionAt(fixture, 90000).volume, 0);
  const partial = structuredClone(fixture); partial.trade.closedMs = null;
  partial.trade.deals[0].volume = 0.03;
  assert.equal(positionAt(partial, 90000).volume, 0.02);
});
check('Same millisecond quotes preserved; no fabricated ordering between deals and quotes', () => {
  assert.equal(upperBound(fixture.quotes, 61000), 6);
  assert.equal(positionAt(fixture, 61000).quote[1], 121);
});
check('Execution markers never precede actual broker deal', () => {
  assert.equal(frameAt(fixture, 4999).events.filter(e => e.type === 'entry').length, 0);
  assert.equal(frameAt(fixture, 5000).events.filter(e => e.type === 'entry').length, 1);
  assert.equal(timeline(fixture).find(e => e.type === 'exit').ms, 90000);
});
check('A gap does not become visible only because a future candle exists', () => {
  for (const ms of [179999, 180000, 180001, 200000]) {
    const cut = { ...fixture, bars: fixture.bars.filter(b => b[1] <= ms), quotes: fixture.quotes.filter(q => q[0] <= ms) };
    assert.deepEqual(candlesAt(fixture, ms), candlesAt(cut, ms));
  }
});
check('Native hourly highs are not used before the hour closes', () => {
  const hourly = { ...fixture, throughMs: 7200000, nativeHourly: [[0, 3600000, 100, 10000, 1, 9000, 100]] };
  assert.equal(candlesAt(hourly, 61000, 60).candles[0].high, 121);
  assert.equal(candlesAt(hourly, 3600000, 60).candles[0].high, 10000);
});
if (process.argv[2]) {
  const archive = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
  let prefixes = 0;
  for (const t of archive.trades) {
    const end = Math.min(archive.snapshot.throughMs, (t.closedMs ?? archive.snapshot.throughMs) + 900000);
    const first = Math.max(archive.snapshot.fromMs, t.openedMs - 3600000);
    const data = { trade: t, quotes: archive.quotes.filter(q => q[0] >= first && q[0] <= end),
      bars: archive.bars.filter(b => b[0] >= Math.floor(first / MINUTE) * MINUTE && b[0] <= end),
      fromMs: first, throughMs: end, contractSize: archive.snapshot.contractSize };
    for (const ms of [t.openedMs - 1, t.openedMs, t.openedMs + 1, t.closedMs ?? end,
      ...Array.from({ length: 12 }, (_, i) => Math.trunc(first + (end - first) * i / 12))]) {
      for (const minutes of [1, 5, 15, 60]) {
        const cut = { ...data, quotes: data.quotes.filter(q => q[0] <= ms), bars: data.bars.filter(b => b[1] <= ms),
          trade: { ...t, deals: t.deals.filter(d => d.ms <= ms) } };
        assert.deepEqual(frameAt(data, ms, minutes), frameAt(cut, ms, minutes)); prefixes++;
      }
    }
    if (t.closedMs !== null) assert.ok(Math.abs(positionAt(data, t.closedMs).pnl - t.net) < 1e-7);
  }
  console.log(`PASS actual ${archive.trades.length} positions, ${prefixes} future-cut comparisons, all closed cash matches`);
  if (archive.nativeHourly?.length) {
    let fullCuts = 0;
    const all = { bars: archive.bars, nativeHourly: archive.nativeHourly, quotes: archive.quotes, trade: archive.trades.at(-1),
      fromMs: archive.snapshot.fromMs, throughMs: archive.snapshot.throughMs, contractSize: archive.snapshot.contractSize };
    for (const ms of Array.from({ length: 12 }, (_, i) => Math.trunc(all.fromMs + (all.throughMs - all.fromMs) * i / 12))) {
      const cut = { ...all, bars: all.bars.filter(b => b[1] <= ms), nativeHourly: all.nativeHourly.filter(b => b[1] <= ms), quotes: all.quotes.filter(q => q[0] <= ms) };
      for (const minutes of [1, 5, 15, 60, 240, 1440]) { assert.deepEqual(frameAt(all, ms, minutes), frameAt(cut, ms, minutes)); fullCuts++; }
    }
    console.log(`PASS ${fullCuts} full-history future cuts, including native hourly and daily views`);
  }
}
console.log(`${checks} focused checks passed`);
