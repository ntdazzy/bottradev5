import { frameAt, timeline, reasonLabel, MINUTE } from './engine.mjs';

const $ = id => document.getElementById(id);
const price = value => value === null || value === undefined ? '—' : Number(value).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const money = value => value === null || value === undefined ? '—' : `${value > 0 ? '+' : ''}${Number(value).toFixed(2)} USD`;
const dateFormatter = new Intl.DateTimeFormat('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh', day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
const clockFormatter = new Intl.DateTimeFormat('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh', hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23' });
const dayFormatter = new Intl.DateTimeFormat('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh', day: '2-digit', month: '2-digit', year: 'numeric' });
const monthDayFormatter = new Intl.DateTimeFormat('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh', day: '2-digit', month: '2-digit' });
const date = ms => dateFormatter.format(ms);
const clock = ms => `${clockFormatter.format(ms)}.${String(Math.trunc(ms) % 1000).padStart(3, '0')}`;
const axisDate = seconds => date(seconds * 1000).replace(', ', ' ');
let history, market, tradeData, data, cursor = 0, minutes = 60, speed = 1, playing = false, lastWall = 0, lastDraw = 0;
let fullChart = true, rangeFrom = null, rangeTo = null, shownMarkers = [];
let filter = 'all', selected = null, loadVersion = 0, renderedMs = -Infinity, renderedMinutes = null, renderedCandles = [], priceLines = [];
let activeLevels = [], chart, candles, markers;
let levelKey = '';
let levelSeries = [], segmentKey = '';

function icons() { window.lucide.createIcons(); }
function tint(element, value) {
  element.classList.toggle('positive', value > 0); element.classList.toggle('negative', value < 0);
}
function text(id, value) { $(id).textContent = value; }
function node(tag, value, className) {
  const result = document.createElement(tag);
  if (value !== undefined) result.textContent = value;
  if (className) result.className = className;
  return result;
}
async function get(url, signal) {
  const response = await fetch(url, { signal });
  if (!response.ok) throw new Error(`Không đọc được hồ sơ (mã ${response.status}).`);
  return response.json();
}
function notice(value) { text('notice', value); $('notice').hidden = !value; }
function busy(message) {
  $('chart-loading').hidden = false; text('chart-loading', message);
  document.querySelectorAll('.playback button, #cursor, .range-toolbar button, #date-from, #date-to, #all-markers').forEach(element => element.disabled = true);
}
function inputDate(ms) {
  const parts = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Ho_Chi_Minh', year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(ms);
  const fields = Object.fromEntries(parts.map(p => [p.type, p.value]));
  return `${fields.year}-${fields.month}-${fields.day}`;
}
function setView() {
  if (!tradeData || !market) return;
  data = fullChart ? { ...market, trade: tradeData.trade,
    fromMs: Math.max(market.fromMs, rangeFrom ?? market.fromMs), throughMs: Math.min(market.throughMs, rangeTo ?? market.throughMs) } : tradeData;
  renderedMs = -Infinity; renderedCandles = [];
  $('cursor').min = String(data.fromMs); $('cursor').max = String(data.throughMs);
  text('from-time', date(data.fromMs)); text('to-time', date(data.throughMs));
  for (const id of ['date-from', 'date-to', 'apply-range']) $(id).disabled = !fullChart;
  $('view-modes').querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String((b.dataset.view === 'full') === fullChart)));
  text('coverage', `Đang xem ${date(data.fromMs)} – ${date(data.throughMs)} · lịch sử có từ ${date(market.fromMs)} · giá từng cập nhật từ ${date(market.quoteFromMs)}${history.chart?.historyRestriction ? ' · tháng 7/2026 vẫn khóa' : ''}`);
}
function focusTail() {
  const length = renderedCandles.length;
  if (length) chart.timeScale().setVisibleLogicalRange({ from: Math.max(-1, length - 120), to: length + 7 });
}
function pause() {
  playing = false;
  $('play').replaceChildren();
  $('play').appendChild(document.createElement('i'));
  $('play').firstChild.setAttribute('data-lucide', 'play');
  $('play').title = 'Phát'; $('play').setAttribute('aria-label', 'Phát'); icons();
}

function initChart() {
  const L = window.LightweightCharts;
  chart = L.createChart($('chart'), { autoSize: true,
    layout: { background: { type: L.ColorType.Solid, color: '#ffffff' }, textColor: '#6b7785', fontFamily: 'Segoe UI, Arial, sans-serif', fontSize: 11 },
    grid: { vertLines: { color: '#f0f2f5' }, horzLines: { color: '#edf0f4' } },
    rightPriceScale: { borderColor: '#e1e6ed', scaleMargins: { top: 0.15, bottom: 0.17 } },
    timeScale: { borderColor: '#e1e6ed', timeVisible: true, secondsVisible: false, rightOffset: 7,
      tickMarkFormatter: (time, type) => type <= 2 ? monthDayFormatter.format(time * 1000) : clockFormatter.format(time * 1000).slice(0, 5) },
    localization: { priceFormatter: price, timeFormatter: axisDate },
    crosshair: { mode: L.CrosshairMode.Normal, vertLine: { color: '#a3acb8', labelBackgroundColor: '#56677b' }, horzLine: { color: '#a3acb8', labelBackgroundColor: '#56677b' } },
  });
  candles = chart.addSeries(L.CandlestickSeries, { upColor: '#168970', downColor: '#ce5c62', borderVisible: false,
    wickUpColor: '#168970', wickDownColor: '#ce5c62', priceLineVisible: false, lastValueVisible: false,
    priceFormat: { type: 'price', precision: 2, minMove: 0.01 },
    autoscaleInfoProvider: original => {
      const info = original();
      if (info && activeLevels.length) {
        info.priceRange.minValue = Math.min(info.priceRange.minValue, ...activeLevels);
        info.priceRange.maxValue = Math.max(info.priceRange.maxValue, ...activeLevels);
      }
      return info;
    } });
  markers = L.createSeriesMarkers(candles, []);
  for (const color of ['#2865c2', '#bf444b', '#137c63']) levelSeries.push(chart.addSeries(L.LineSeries, {
    color, lineWidth: 1, lineStyle: L.LineStyle.Dashed, priceLineVisible: false, lastValueVisible: false,
    crosshairMarkerVisible: false, autoscaleInfoProvider: () => null,
  }));
  chart.subscribeCrosshairMove(param => {
    const candle = param.seriesData.get(candles);
    if (candle?.open !== undefined) showOHLC(candle, 'Nến tại con trỏ');
    else if (renderedCandles.length) showOHLC(renderedCandles.findLast(b => b.open !== undefined));
  });
  chart.subscribeClick(param => {
    const marker = shownMarkers.find(m => m.id === param.hoveredObjectId);
    if (marker) selectTrade(marker.tradeId, marker.ms);
  });
}

function renderList() {
  const list = $('trade-list'); list.replaceChildren();
  const query = $('search').value.toLocaleLowerCase('vi');
  const trades = (history?.trades || []).filter(t => t.symbol === $('asset').value &&
    (filter === 'all' || (filter === 'loss' && t.net < 0) || (filter === 'win' && t.net > 0) || (filter === 'open' && t.closedMs === null)) &&
    `${t.label} ${t.method} ${t.id}`.toLocaleLowerCase('vi').includes(query)).sort((a, b) => b.openedMs - a.openedMs);
  if (!trades.length) list.appendChild(node('p', $('asset').value === 'XAUUSD' ? 'Chưa có hồ sơ vàng.' : 'Không có lệnh phù hợp.', 'empty'));
  for (const t of trades) {
    const button = node('button', undefined, 'trade-row');
    button.setAttribute('aria-current', String(t.id === selected)); button.dataset.id = t.id;
    button.setAttribute('aria-label', `Lệnh ${t.index}: ${t.label}, ${t.side === 1 ? 'mua' : 'bán'}, ${date(t.openedMs)}`);
    const top = node('div', undefined, 'row-top');
    top.appendChild(node('span', `${t.side === 1 ? 'MUA' : 'BÁN'} · ${t.minutes} phút`, `side${t.side === -1 ? ' sell' : ''}`));
    top.appendChild(node('span', t.closedMs === null ? 'Còn mở lúc lưu' : money(t.net).replace(' USD', ''), `row-pnl ${t.net > 0 ? 'positive' : t.net < 0 ? 'negative' : 'muted'}`));
    button.append(top, node('span', t.label, 'row-title'));
    const bottom = node('div', undefined, 'row-bottom'); bottom.append(node('span', date(t.openedMs).replace('/2026', '')), node('span', `${t.volume.toFixed(2)} lot · #${t.index}`));
    button.appendChild(bottom); button.onclick = () => selectTrade(t.id); list.appendChild(button);
  }
  const current = list.querySelector('[aria-current="true"]');
  if (current) {
    if (matchMedia('(max-width: 760px)').matches) list.scrollLeft = Math.max(0, current.offsetLeft - 12);
    else list.scrollTop = Math.max(0, current.offsetTop - 180);
  }
}

let pendingLoad;
async function selectTrade(id, atMs = null) {
  pause(); selected = id; renderList();
  const version = ++loadVersion;
  pendingLoad?.abort(); pendingLoad = new AbortController();
  data = null; tradeData = null; busy('Đang tải đường giá…');
  $('review-content').hidden = false; $('blank').hidden = true;
  try {
    const loaded = await get(`/api/trade/${encodeURIComponent(id)}`, pendingLoad.signal);
    if (version !== loadVersion) return;
    tradeData = loaded; setView();
    const t = data.trade;
    text('method', t.label);
    text('side', t.side === 1 ? 'MUA' : 'BÁN'); $('side').classList.toggle('sell', t.side === -1);
    text('identity', `Lệnh #${t.index} · ${t.id} · ${t.volume.toFixed(2)} lot · nguồn ${t.minutes} phút · ${date(t.openedMs)}`);
    $('method').title = t.method;
    text('entry-price', price(t.entry)); text('stop-price', t.stop === null ? 'Không có mốc giá' : price(t.stop)); text('target-price', price(t.target));
    text('to-exit', t.closedMs === null ? 'Lúc lưu' : 'Ra');
    // Lucide icons have no financial meaning; the exact broker times come from deals.
    $('to-exit').prepend(document.createElement('i')); $('to-exit').firstChild.setAttribute('data-lucide', 'log-out'); icons();
    notice(''); $('chart-loading').hidden = true;
    document.querySelectorAll('.playback button, #cursor, .range-toolbar button, #all-markers').forEach(element => element.disabled = false);
    seek(atMs ?? (fullChart ? data.throughMs : t.closedMs ?? data.throughMs), true);
    if (atMs !== null) focusTail();
    location.hash = `trade=${id}`;
  } catch (error) {
    if (error.name === 'AbortError' || version !== loadVersion) return;
    text('chart-loading', 'Không tải được lệnh. Bấm đọc lại hồ sơ ở góc trên.'); notice(error.message);
  }
}

function showOHLC(candle, label) {
  for (const [id, key] of [['o', 'open'], ['h', 'high'], ['l', 'low'], ['c', 'close']]) text(id, price(candle?.[key]));
  if (label) text('candle-state', label);
}

function levels(opened, closed, ms) {
  const t = data.trade;
  const visible = opened && (t.closedMs ?? ms) >= data.fromMs && t.openedMs <= data.throughMs;
  const key = `${t.id}:${visible}:${closed}`;
  if (key !== levelKey) {
    levelKey = key;
    for (const line of priceLines) candles.removePriceLine(line);
    priceLines = []; activeLevels = [];
    if (visible) for (const [value, color, title] of [[t.entry, '#2865c2', 'Vào'], [t.stop, '#bf444b', 'Dừng'], [t.target, '#137c63', 'Chốt'], [closed ? t.exit : null, '#8d4f69', 'Ra']]) {
      if (value === null) continue;
      activeLevels.push(value);
      priceLines.push(candles.createPriceLine({ price: value, color, lineVisible: false, axisLabelVisible: true, title }));
    }
  }
  const interval = minutes * MINUTE;
  const start = Math.floor(Math.max(t.openedMs, data.fromMs) / interval) * interval / 1000;
  const end = Math.floor(Math.min(ms, t.closedMs ?? ms, data.throughMs) / interval) * interval / 1000;
  const signature = `${key}:${minutes}:${start}:${end}`;
  if (signature !== segmentKey) {
    segmentKey = signature;
    for (const [i, value] of [t.entry, t.stop, t.target].entries()) levelSeries[i].setData(!visible || value === null || end < start ? [] : start === end ? [{ time: start, value }] : [{ time: start, value }, { time: end, value }]);
  }
  $('chart').dataset.levelFrom = visible ? String(Math.max(t.openedMs, data.fromMs)) : '';
  $('chart').dataset.levelThrough = visible ? String(Math.min(ms, t.closedMs ?? ms, data.throughMs)) : '';
}

function drawEvents(frame) {
  const list = $('event-list'); list.replaceChildren();
  if (!frame.events.length) list.appendChild(node('li', 'Chưa tới thời điểm có tín hiệu.', 'muted'));
  for (const e of frame.events) {
    const row = node('li'); const jump = node('button', clock(e.ms), 'event-jump');
    jump.title = `Đến ${date(e.ms)} ${clock(e.ms)}`; jump.onclick = () => { pause(); seek(e.ms); };
    const detail = node('div'); detail.append(node('p', `${e.title}${e.price !== undefined ? ` · ${price(e.price)}` : ''}`, 'event-title'), node('p', e.note, 'event-note'));
    row.append(jump, detail); list.appendChild(row);
  }
  text('events-count', `${frame.events.length} mốc đã tới`);
}

let journalTrade = null, journalCut = null;
function drawJournal(ms) {
  const t = data.trade;
  // A reused quote timestamp in the EA journal is not an execution timestamp.
  const logs = t.journal.filter(e => e.quoteMs <= ms &&
    (!(e.code === 'BROKER_FILLED' || e.code === 'BROKER_RECONCILED') || ms >= t.openedMs) &&
    (e.code !== 'BROKER_SETTLED' || (t.closedMs !== null && ms >= t.closedMs)));
  if (journalTrade === t.id && journalCut === logs.length) return;
  journalTrade = t.id; journalCut = logs.length;
  const body = $('journal-body'); body.replaceChildren();
  for (const e of logs) {
    const row = node('tr');
    for (const value of [clock(e.quoteMs), e.code, price(e.fill), price(e.stop), price(e.target), e.detail]) row.appendChild(node('td', value));
    body.appendChild(row);
  }
  text('log-count', `· ${logs.length} dòng đã tới`);
}

function draw(frame, fit = false) {
  const p = frame.position, t = data.trade;
  levels(p.status !== 'before', p.status === 'closed', frame.ms);
  if (frame.ms < renderedMs || renderedMinutes !== minutes || !renderedCandles.length) candles.setData(frame.candles);
  else {
    const lastTime = renderedCandles.at(-1).time;
    for (const candle of frame.candles) if (candle.time >= lastTime) candles.update(candle);
  }
  renderedCandles = frame.candles; renderedMs = frame.ms; renderedMinutes = minutes;
  const candleTimes = new Set(frame.candles.filter(c => c.open !== undefined).map(c => c.time));
  const events = $('all-markers').checked ? market.markers.filter(e => e.ms >= data.fromMs && e.ms <= frame.ms) : frame.events.filter(e => ['entry', 'exit'].includes(e.type)).map(e => ({ ...e, kind: e.type, tradeId: t.id, index: t.index, side: t.side }));
  shownMarkers = events.map((e, i) => ({
    id: `trade:${e.tradeId}:${e.ms}:${i}`, tradeId: e.tradeId, ms: e.ms,
    time: Math.floor(e.ms / (minutes * MINUTE)) * minutes * 60, position: 'atPriceMiddle', price: e.price,
    color: e.kind === 'entry' ? '#2865c2' : '#b45058', shape: e.kind === 'entry' ? (e.side === 1 ? 'arrowUp' : 'arrowDown') : 'circle',
    text: e.tradeId === t.id ? `#${e.index} ${e.kind === 'entry' ? 'Vào' : 'Ra'}` : '',
  })).filter(m => candleTimes.has(m.time)).sort((a, b) => a.time - b.time || a.ms - b.ms);
  markers.setMarkers(shownMarkers);
  if (fit) fitHistory();
  showOHLC(frame.candles.findLast(c => c.open !== undefined));
  text('candle-state', frame.partial ? 'Nến đang chạy' : 'Nến đã đóng');
  text('candle-source', minutes === 1 ? 'Nến một phút đã đóng: MT5. Nến đang chạy: giá đã nhận.' : minutes === 60 && data.nativeHourly?.length ? 'Nến giờ đã đóng: MT5. Phần mới ghép từ nến phút và giá đã nhận.' : `Nến ${minutes} phút ghép từ nến nguồn đã biết và giá đang nhận; không phải bản xuất trực tiếp khung này.`);
  text('clock', `${dayFormatter.format(frame.ms)} · ${clock(frame.ms)}`);
  $('cursor').value = String(Math.trunc(frame.ms));
  text('pnl', money(p.pnl)); tint($('pnl'), p.pnl);
  text('entry-price', p.status === 'before' ? '—' : price(t.entry));
  text('stop-price', p.status === 'before' ? '—' : t.stop === null ? 'Không có mốc giá' : price(t.stop));
  text('target-price', p.status === 'before' ? '—' : price(t.target));
  text('pnl-caption', p.status === 'closed' ? 'Đã đóng, sau phí từ sàn' : 'Tại thời điểm xem, gồm phí đã biết');
  text('position-state', p.status === 'before' ? 'Chưa vào lệnh' : p.status === 'closed' ? (frame.ms > t.closedMs + 1000 ? 'Đã đóng · giá sau lệnh' : 'Đã đóng') : t.closedMs === null && frame.ms === data.throughMs ? 'Còn mở theo lần lưu' : 'Đang giữ lệnh');
  text('quote-pair', p.quote ? `${price(p.quote[1])} / ${price(p.quote[2])}` : 'Chưa có giá');
  text('remaining', `${p.volume.toFixed(2)} lot`); text('realized', p.status === 'before' ? '—' : money(p.realized)); text('floating', p.status === 'closed' ? '0.00 USD' : money(p.floating));
  tint($('realized'), p.realized); tint($('floating'), p.floating);
  text('exit-reason', p.status === 'closed' ? reasonLabel(t.exitReason) : 'Chưa đóng');
  text('quote-info', p.quote ? `Giá nhận lúc ${clock(p.quote[0])}` : 'Chưa có báo giá');
  const gap = [];
  if (frame.missingMinutes) gap.push(`Nguồn không có nến cho ${frame.missingMinutes} phút trong khoảng đã xem.`);
  if (frame.noIntrabarQuotes) gap.push('Thời điểm này chỉ có nến đã đóng; chưa có đường giá bên trong nến.');
  if (p.staleMs > MINUTE) gap.push(`Chưa có giá mới trong ${Math.floor(p.staleMs / 1000)} giây; tiền đang chạy dùng giá cũ.`);
  $('gap-note').hidden = !gap.length; text('gap-note', gap.join(' '));
  drawEvents(frame); drawJournal(frame.ms);
  $('chart').dataset.cursorMs = String(Math.trunc(frame.ms));
  $('chart').dataset.lastCandleTime = String(frame.candles.at(-1)?.time || '');
  $('chart').dataset.markerCount = String(shownMarkers.length);
  $('chart').dataset.fromMs = String(data.fromMs); $('chart').dataset.throughMs = String(data.throughMs);
}

function fitHistory() {
  if (renderedCandles.length) chart.timeScale().setVisibleLogicalRange({ from: -1, to: renderedCandles.length + 7 });
}

function seek(ms, fit = false) {
  if (!data) return;
  const frame = frameAt(data, ms, minutes); cursor = frame.ms; draw(frame, fit);
}

function summary() {
  const s = history.snapshot;
  const gold = $('asset').value === 'XAUUSD';
  text('total', gold ? '—' : `${s.closed} lệnh`); text('net', gold ? '—' : money(s.closedNet)); tint($('net'), gold ? 0 : s.closedNet);
  text('outcomes', gold ? '—' : `${s.wins} / ${s.losses}`); text('open-count', gold ? '—' : `${s.open} lệnh`); text('snapshot', gold ? 'Chưa có hồ sơ' : date(s.throughMs));
  text('account-note', gold ? 'Chưa có hồ sơ vàng' : `Demo •••• ${s.accountLast4} · dữ liệu đã lưu`);
  text('source-note', gold ? 'Chưa có dữ liệu vàng trong bản lưu này.' : `${s.quoteCount.toLocaleString('vi-VN')} giá mua/bán · hồ sơ ${s.sourceSha256.slice(0, 12)}`);
}

async function loadHistory() {
  pause(); notice(''); pendingLoad?.abort(); ++loadVersion; data = null; busy('Đang đọc hồ sơ…');
  try {
    history = await get('/api/history');
    market = await get('/api/chart');
    for (const id of ['date-from', 'date-to']) { $(id).min = inputDate(market.fromMs); $(id).max = inputDate(market.throughMs); }
    if (rangeFrom === null) $('date-from').value = inputDate(market.fromMs);
    if (rangeTo === null) $('date-to').value = inputDate(market.throughMs);
    summary();
    if ($('asset').value === 'XAUUSD') { changeAsset(); return; }
    const linked = location.hash.match(/^#trade=(\d{1,20})$/)?.[1];
    const found = history.trades.find(t => t.id === (linked || selected));
    const initial = found || history.trades.filter(t => t.closedMs !== null).at(-1) || history.trades[0];
    renderList();
    if (initial) await selectTrade(initial.id);
    else { text('chart-loading', 'Chưa có lệnh trong hồ sơ.'); }
  } catch (error) { notice(error.message); text('chart-loading', 'Không đọc được lịch sử. Bấm đọc lại hồ sơ.'); }
}

function changeAsset() {
  pause(); pendingLoad?.abort(); ++loadVersion; data = null;
  const gold = $('asset').value === 'XAUUSD';
  if (history) summary();
  $('review-content').hidden = gold; $('blank').hidden = !gold; renderList();
  if (!gold && history?.trades.length) selectTrade(history.trades.find(t => t.id === selected)?.id || history.trades[0].id);
}

try {
  if (matchMedia('(max-width: 760px)').matches) minutes = 240;
  $('timeframes').querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(Number(b.dataset.minutes) === minutes)));
  initChart(); icons();
  $('reload').onclick = loadHistory;
  $('search').oninput = renderList;
  $('asset').onchange = changeAsset;
  $('view-modes').onclick = e => {
    const button = e.target.closest('button[data-view]'); if (!button || !tradeData) return;
    pause(); fullChart = button.dataset.view === 'full'; setView(); seek(fullChart ? data.throughMs : data.trade.closedMs ?? data.throughMs, true);
  };
  $('all-range').onclick = () => {
    if (!tradeData) return;
    pause(); fullChart = true; rangeFrom = rangeTo = null;
    $('date-from').value = inputDate(market.fromMs); $('date-to').value = inputDate(market.throughMs);
    setView(); seek(data.throughMs, true); notice('');
  };
  $('apply-range').onclick = () => {
    const from = Date.parse(`${$('date-from').value}T00:00:00+07:00`), to = Date.parse(`${$('date-to').value}T23:59:59.999+07:00`);
    if (!Number.isFinite(from) || !Number.isFinite(to) || to < from) { notice('Ngày kết thúc phải bằng hoặc sau ngày bắt đầu.'); return; }
    if (from > market.throughMs || to < market.fromMs) { notice('Không có dữ liệu trong khoảng ngày đã chọn.'); return; }
    pause(); fullChart = true; rangeFrom = from; rangeTo = to; setView(); seek(data.throughMs, true); notice('');
  };
  $('latest').onclick = () => {
    if (!tradeData) return;
    pause(); fullChart = true; rangeTo = null; $('date-to').value = inputDate(market.throughMs);
    setView(); seek(data.throughMs); focusTail();
  };
  $('all-markers').onchange = () => seek(cursor);
  $('filters').onclick = e => {
    const button = e.target.closest('button[data-filter]'); if (!button) return;
    filter = button.dataset.filter;
    $('filters').querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b === button))); renderList();
  };
  $('timeframes').onclick = e => {
    const button = e.target.closest('button[data-minutes]'); if (!button) return;
    minutes = Number(button.dataset.minutes);
    $('timeframes').querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b === button))); seek(cursor, true);
  };
  $('speeds').onclick = e => {
    const button = e.target.closest('button[data-speed]'); if (!button) return;
    speed = Number(button.dataset.speed); lastWall = performance.now();
    $('speeds').querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b === button)));
  };
  $('cursor').oninput = e => { pause(); seek(Number(e.target.value)); };
  $('restart').onclick = () => { pause(); seek(data.fromMs, true); };
  $('previous').onclick = () => { pause(); seek(cursor - minutes * MINUTE); };
  $('next').onclick = () => { pause(); seek(cursor + minutes * MINUTE); };
  $('to-entry').onclick = () => { pause(); seek(data.trade.openedMs); focusTail(); };
  $('to-exit').onclick = () => { pause(); seek(data.trade.closedMs ?? data.throughMs); focusTail(); };
  $('fit').onclick = fitHistory;
  const zoom = factor => {
    const range = chart.timeScale().getVisibleLogicalRange(); if (!range) return;
    const middle = (range.from + range.to) / 2, width = Math.max(5, (range.to - range.from) * factor);
    chart.timeScale().setVisibleLogicalRange({ from: middle - width / 2, to: middle + width / 2 });
  };
  $('zoom-in').onclick = () => zoom(0.75); $('zoom-out').onclick = () => zoom(1.3);
  $('play').onclick = () => {
    if (!data) return;
    if (playing) { pause(); return; }
    const end = fullChart ? data.throughMs : data.trade.closedMs ?? data.throughMs;
    if (cursor >= end) { seek(Math.max(data.fromMs, Math.min(data.throughMs, data.trade.openedMs - MINUTE))); focusTail(); }
    playing = true; lastWall = performance.now(); lastDraw = 0;
    $('play').replaceChildren(); const icon = document.createElement('i'); icon.setAttribute('data-lucide', 'pause'); $('play').append(icon);
    $('play').title = 'Tạm dừng'; $('play').setAttribute('aria-label', 'Tạm dừng'); icons();
  };
  function animate(wall) {
    if (playing && data) {
      const end = fullChart ? data.throughMs : data.trade.closedMs ?? data.throughMs;
      cursor = Math.min(end, cursor + (wall - lastWall) * speed); lastWall = wall;
      if (wall - lastDraw >= 100 || cursor >= end) { seek(cursor); lastDraw = wall; }
      if (cursor >= end) pause();
    }
    requestAnimationFrame(animate);
  }
  // A hidden tab pauses rather than jumping across unrendered history on return.
  document.addEventListener('visibilitychange', () => { if (document.hidden) pause(); });
  requestAnimationFrame(animate); loadHistory();
} catch (error) { notice(`Không mở được biểu đồ: ${error.message}`); text('chart-loading', 'Biểu đồ chưa sẵn sàng.'); }
