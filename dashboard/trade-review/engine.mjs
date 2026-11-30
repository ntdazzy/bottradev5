export const MINUTE = 60000;

export function upperBound(items, ms, key = row => row[0]) {
  let left = 0, right = items.length;
  while (left < right) {
    const middle = (left + right) >>> 1;
    if (key(items[middle]) <= ms) left = middle + 1;
    else right = middle;
  }
  return left;
}

export function positionAt(data, ms) {
  const t = data.trade;
  const index = upperBound(data.quotes, ms) - 1;
  const quote = index >= 0 ? data.quotes[index] : null;
  const deals = t.deals.filter(d => d.ms <= ms);
  let volume = 0, realized = 0;
  for (const d of deals) {
    volume += d.kind === 0 ? d.volume : -d.volume;
    realized += d.profit + d.commission + d.swap + d.fee;
  }
  volume = Math.max(0, Math.round(volume * 1e8) / 1e8);
  const opened = ms >= t.openedMs;
  const closed = t.closedMs !== null && ms >= t.closedMs;
  const usable = quote && quote[0] >= t.openedMs;
  const floating = opened && !closed && usable ? t.side * ((t.side === 1 ? quote[1] : quote[2]) - t.entry) * volume * data.contractSize : null;
  return { quote, volume, realized, floating, pnl: !opened ? null : closed ? realized : floating === null ? null : realized + floating,
    status: !opened ? 'before' : closed ? 'closed' : 'open', staleMs: quote ? ms - quote[0] : null };
}

function aggregate(rows, interval) {
  const result = [];
  for (const b of rows) {
    const time = Math.floor(b[0] / interval) * interval / 1000;
    const previous = result.at(-1);
    if (previous?.time === time) {
      previous.high = Math.max(previous.high, b[3]); previous.low = Math.min(previous.low, b[4]); previous.close = b[5];
    } else result.push({ time, open: b[2], high: b[3], low: b[4], close: b[5] });
  }
  return result;
}

function hourRows(bars, nativeHourly) {
  const hours = new Map(aggregate(bars, 60 * MINUTE).map(c => [c.time * 1000, [c.time * 1000, c.time * 1000 + 60 * MINUTE, c.open, c.high, c.low, c.close]]));
  for (const row of nativeHourly || []) hours.set(row[0], row);
  return [...hours.values()].sort((a, b) => a[0] - b[0]);
}

const seriesCache = new WeakMap();
function closedSeries(data, minutes) {
  let entry = seriesCache.get(data.bars);
  if (!entry || entry.nativeHourly !== data.nativeHourly) {
    entry = { nativeHourly: data.nativeHourly, series: new Map() }; seriesCache.set(data.bars, entry);
  }
  if (entry.series.has(minutes)) return entry.series.get(minutes);
  const interval = minutes * MINUTE;
  const source = minutes >= 60 && data.nativeHourly?.length ? hourRows(data.bars, data.nativeHourly) : data.bars;
  const values = aggregate(source, interval), rows = [];
  for (const row of values) {
    const previous = rows.at(-1);
    if (previous) for (let time = previous.time + interval / 1000; time < row.time; time += interval / 1000) rows.push({ time });
    rows.push(row);
  }
  const result = { rows, known: rows.map(r => r.time * 1000 + interval) };
  entry.series.set(minutes, result); return result;
}

export function candlesAt(data, ms, minutes = 1) {
  const interval = minutes * MINUTE;
  const cached = closedSeries(data, minutes);
  const firstBucket = Math.floor(data.fromMs / interval) * interval;
  const start = upperBound(cached.rows, firstBucket - 1, c => c.time * 1000);
  const end = upperBound(cached.known, ms, t => t);
  const output = cached.rows.slice(start, end);
  const bucket = Math.floor(ms / interval) * interval;
  // A missing candle is visible from elapsed time, never from a later candle's existence.
  const lastClosed = output.at(-1)?.time * 1000;
  for (let time = lastClosed === undefined ? firstBucket : lastClosed + interval; time + interval <= ms; time += interval)
    output.push({ time: time / 1000 });
  const a = upperBound(data.bars, bucket - 1);
  const b = upperBound(data.bars, ms, r => r[1]);
  let partialSource = data.bars.slice(a, b);
  if (minutes >= 60 && data.nativeHourly?.length) {
    const ha = upperBound(data.nativeHourly, bucket - 1);
    const hb = upperBound(data.nativeHourly, ms, r => r[1]);
    partialSource = hourRows(partialSource, data.nativeHourly.slice(ha, hb));
  }
  let current = aggregate(partialSource, interval)[0];
  const currentMinute = Math.floor(ms / MINUTE) * MINUTE;
  const quoteStart = upperBound(data.quotes, currentMinute - 1), quoteEnd = upperBound(data.quotes, ms);
  if (quoteStart < quoteEnd) {
    let high = -Infinity, low = Infinity;
    for (let i = quoteStart; i < quoteEnd; i++) { high = Math.max(high, data.quotes[i][1]); low = Math.min(low, data.quotes[i][1]); }
    if (current) { current.high = Math.max(current.high, high); current.low = Math.min(current.low, low); current.close = data.quotes[quoteEnd - 1][1]; }
    else current = { time: bucket / 1000, open: data.quotes[quoteStart][1], high, low, close: data.quotes[quoteEnd - 1][1] };
  }
  if (current && current.time * 1000 >= firstBucket) output.push(current);
  const firstFullMinute = Math.ceil(data.fromMs / MINUTE) * MINUTE;
  const firstNative = upperBound(data.bars, firstFullMinute - 1);
  const expected = Math.max(0, Math.floor((ms - firstFullMinute) / MINUTE));
  const missingMinutes = Math.max(0, expected - Math.max(0, b - firstNative));
  return { candles: output, missingMinutes, partial: !!current, noIntrabarQuotes: ms % MINUTE !== 0 && quoteStart === quoteEnd };
}

export function timeline(data) {
  const t = data.trade;
  const events = [{ ms: t.knownMs, type: 'signal', title: 'Có tín hiệu', note: `${t.label} · ${t.minutes} phút` }];
  for (const e of t.journal) {
    if (e.code === 'REQUEST_INTENT' && e.action === 0 && e.requestMs > 0) {
      events.push({ ms: e.requestMs, type: 'request', title: 'Gửi yêu cầu vào lệnh', note: 'Nhật ký của bot' });
    }
  }
  for (const d of t.deals) events.push({ ms: d.ms, type: d.kind === 0 ? 'entry' : 'exit', price: d.price,
    title: d.kind === 0 ? `Khớp ${t.side === 1 ? 'mua' : 'bán'}` : 'Đóng lệnh',
    note: d.kind === 0 ? `${d.volume.toFixed(2)} lot · xác nhận từ sàn` : reasonLabel(d.reason), deal: d });
  return events.sort((a, b) => a.ms - b.ms);
}

export function reasonLabel(reason) {
  return ({ DEAL_REASON_SL: 'Chạm dừng lỗ', DEAL_REASON_TP: 'Chạm chốt lời',
    DEAL_REASON_EXPERT: 'Bot yêu cầu đóng', SOURCE_WARNING: 'Nguồn tín hiệu báo thoát',
    STOP: 'Dừng lỗ', TARGET: 'Chốt lời', NONE: 'Không có' })[reason] || reason || 'Chưa có';
}

export function frameAt(data, ms, minutes = 1) {
  const cursor = Math.max(data.fromMs, Math.min(ms, data.throughMs));
  return { ms: cursor, ...candlesAt(data, cursor, minutes), position: positionAt(data, cursor),
    events: timeline(data).filter(e => e.ms <= cursor) };
}
