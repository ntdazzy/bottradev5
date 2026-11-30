import fs from 'node:fs';
import { performance } from 'node:perf_hooks';
import { frameAt } from '../dashboard/trade-review/engine.mjs';

const [input, output] = process.argv.slice(2);
if (!input || !output) throw new Error('Usage: benchmark-author-trade-review.mjs archive.json result.json');
if (fs.existsSync(output)) throw new Error('Evidence already exists');
const a = JSON.parse(fs.readFileSync(input, 'utf8'));
const d = { bars: a.bars, nativeHourly: a.nativeHourly || [], quotes: a.quotes, trade: a.trades.at(-1),
  fromMs: a.snapshot.fromMs, throughMs: a.snapshot.throughMs, contractSize: a.snapshot.contractSize };
const results = [];
for (const minutes of [1, 60]) {
  const samples = [];
  for (let i = 0; i < 31; i++) {
    const start = performance.now();
    const frame = frameAt(d, d.throughMs - i * 100, minutes);
    samples.push(performance.now() - start);
    if (!frame.candles.length) throw new Error('No chart candles');
  }
  const steady = samples.slice(1).sort((a, b) => a - b);
  results.push({ minutes, firstMs: samples[0], meanMs: steady.reduce((a, b) => a + b) / steady.length,
    p95Ms: steady[Math.floor(steady.length * 0.95)], maxMs: steady.at(-1) });
}
const result = { nativeMinutes: a.bars.length, quotes: a.quotes.length, results };
fs.writeFileSync(output, JSON.stringify(result, null, 2));
console.log(JSON.stringify(result));
