// Tải tick Exness từ kho công khai ticks.ex2archive.com theo tháng, đổi sang file nhị phân theo ngày
// vào data/exness/<mã>/tick/YYYY-MM-DD.bin (thư mục data/ không đưa lên Git). Cùng định dạng tick của tai-nen-dukascopy.mjs:
// 10 byte mỗi tick: Int32LE mili giây trong ngày (UTC), Int32LE bid×1000, Int16LE (ask−bid)×1000.
// Dùng: node scripts/tai-tick-exness.mjs [--ma XAUUSDm] [--tu YYYY-MM] [--den YYYY-MM] [--giu-nguon <thư mục mới>]
// Kho chỉ có mã thường (XAUUSD, XAUUSDm...), không có XAUUSD247m. Chênh giá trong kho có thể là số làm tròn, không phải chênh thật của tài khoản.
// Không tải từ 07/2026: phần 07–09/2026 là dữ liệu khóa (SPEC 24.6). Chạy lại sẽ bỏ qua tháng đã xong. Cần curl và unzip.
import fs from 'fs';
import path from 'path';
import readline from 'readline';
import { execFileSync } from 'child_process';
import { fileURLToPath } from 'url';
import { createHash } from 'crypto';

const LOCK = '2026-07';
const fail = msg => { console.error(`loi_tham_so: ${msg}`); process.exit(1); };
const args = process.argv.slice(2), opt = {};
for (let i = 0; i < args.length; i += 2) {
  const key = args[i]?.replace(/^--/, '');
  if (!['ma', 'tu', 'den', 'giu-nguon', 'nghien-cuu'].includes(key) || args[i + 1] === undefined) fail(`tham số không hợp lệ "${args[i]}"; chỉ nhận --ma, --tu, --den, --giu-nguon, --nghien-cuu kèm giá trị`);
  opt[key] = args[i + 1];
}
const sym = opt.ma || 'XAUUSDm', from = opt.tu || '2023-01', to = opt.den || '2026-06';
const isMonth = s => /^\d{4}-(0[1-9]|1[0-2])$/.test(s);
if (!/^[A-Za-z0-9]+$/.test(sym)) fail(`--ma "${sym}" không hợp lệ`);
if (!isMonth(from) || !isMonth(to) || from > to) fail('Dùng: node scripts/tai-tick-exness.mjs [--ma XAUUSDm] [--tu YYYY-MM] [--den YYYY-MM], tháng 01–12, --tu không sau --den');
const studies = {
  'portfolio-sep-20261012': { month: '2026-09', folder: 'september141', definition: '141-september-validation-lock.json', sha: 'f69099283a81cb790f43178a3c10418d105379046eb9276cd159b0bb50b53bad' },
  'portfolio-oct-20261012': { month: '2026-10', folder: 'october143', definition: '143-october-cross-check-lock.json', sha: 'e4566c73556f738979ead94995b825e2b4baa7501b57d8acae582aa126a9e9c5' },
};
const study = Object.hasOwn(studies, opt['nghien-cuu']) ? studies[opt['nghien-cuu']] : null;
if (opt['nghien-cuu'] && !study) fail('--nghien-cuu không thuộc phạm vi đã cho phép');
if (study && (from !== study.month || to !== study.month || !['XAUUSDm', 'BTCUSDm'].includes(sym))) fail('Sai mã hoặc tháng của nghiên cứu đã cho phép');
if (!study && to >= LOCK) fail(`--den ${to} chạm phần khóa từ ${LOCK} (SPEC 24.6)`);

const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const studyRoot = study ? path.join(repo, 'local', 'author-portfolio-20261011', study.folder) : null;
const base = study ? path.join(studyRoot, 'download', sym) : path.join(repo, 'data', 'exness', sym);
const root = path.join(base, 'tick'), tmp = path.join(base, '.tai');
const raw = opt['giu-nguon'] ? path.resolve(opt['giu-nguon']) : null;
if (study && (raw !== path.join(studyRoot, 'raw', sym) || fs.existsSync(base))) fail('Dữ liệu nghiên cứu phải vào kho riêng mới, đúng đường dẫn đã khóa');
if (study) {
  const definition = path.join(repo, 'docs', 'research', study.definition);
  const digest = createHash('sha256').update(fs.readFileSync(definition)).digest('hex');
  if (digest !== study.sha) fail('Khóa nghiên cứu đã thay đổi');
}
if (raw && fs.existsSync(raw)) fail('--giu-nguon phải là thư mục mới, không ghi đè nguồn đã lưu');
if (fs.existsSync(tmp) && (fs.lstatSync(tmp).isSymbolicLink() || fs.readdirSync(tmp).length)) fail('Thư mục tạm đã có dữ liệu hoặc là liên kết; không xóa/ghi đè');
fs.mkdirSync(root, { recursive: true }); fs.mkdirSync(tmp, { recursive: true });
if (raw) fs.mkdirSync(raw, { recursive: true });
const months = [];
for (let y = +from.slice(0, 4), m = +from.slice(5); `${y}-${String(m).padStart(2, '0')}` <= to; m === 12 ? (y++, m = 1) : m++) months.push([y, m]);

let done = 0, missing = 0, failed = 0;
for (const [y, m] of months) {
  const mm = String(m).padStart(2, '0'), mark = path.join(root, `.xong_${y}-${mm}`);
  if (fs.existsSync(mark)) continue;
  const zip = path.join(tmp, `${y}-${mm}.zip`), csv = path.join(tmp, `Exness_${sym}_${y}_${mm}.csv`);
  try {
    const url = `https://ticks.ex2archive.com/ticks/${sym}/${y}/${mm}/Exness_${sym}_${y}_${mm}.zip`;
    let code;
    try { code = execFileSync('curl', ['-sS', '-m', '900', '--retry', '3', '-o', zip, '-w', '%{http_code}', url]).toString(); }
    catch (e) { console.error(`loi_tai: ${sym} ${y}-${mm}: ${e.message}`); failed++; continue; }
    if (code === '404') { console.log(`${sym} ${y}-${mm}: kho không có`); fs.writeFileSync(mark, ''); missing++; continue; }
    if (code !== '200') { console.error(`loi_tai: ${sym} ${y}-${mm}: HTTP ${code}`); failed++; continue; }
    if (raw) fs.copyFileSync(zip, path.join(raw, path.basename(csv, '.csv') + '.zip'), fs.constants.COPYFILE_EXCL);
    const entries = (study ? execFileSync('tar', ['-tf', zip]) : execFileSync('unzip', ['-Z', '-1', zip])).toString().split(/\r?\n/).filter(Boolean);
    if (entries.length !== 1 || entries[0] !== path.basename(csv)) throw new Error('ZIP không chỉ chứa đúng CSV dự kiến; từ chối giải nén');
    if (study) {
      // Authorized study keeps raw prices only, never the clipped spread format.
      fs.writeFileSync(mark, `authorized-${study.folder}-raw-archive-only`); done++;
      console.log(`${sym} ${y}-${mm}: giữ ZIP gốc trong kho nghiên cứu riêng, không tạo file giá 10 byte`);
      continue;
    }
    try { execFileSync('unzip', ['-o', '-q', zip, '-d', tmp]); }
    catch (e) { console.error(`loi_giai_nen: ${sym} ${y}-${mm}: ${e.message}`); failed++; continue; }
    // Dòng: "exness","XAUUSDm","2025-06-01 22:05:00.056Z",bid,ask
    const days = new Map(); let first = true, bad = 0;
    for await (const line of readline.createInterface({ input: fs.createReadStream(csv) })) {
      if (first) { first = false; continue; }
      const p = line.split(','), ts = p[2]?.replace(/"/g, ''), bid = +p[3], ask = +p[4], t = Date.parse(ts?.replace(' ', 'T'));
      if (!Number.isFinite(t) || !(bid > 0) || !(ask >= bid)) { bad++; continue; }
      const day = ts.slice(0, 10); let a = days.get(day); if (!a) days.set(day, a = []);
      a.push(t - Date.parse(day + 'T00:00:00Z'), Math.round(bid * 1000), Math.min(32767, Math.round((ask - bid) * 1000)));
    }
    for (const [day, a] of days) {
      const n = a.length / 3, buf = Buffer.alloc(n * 10);
      for (let i = 0; i < n; i++) { buf.writeInt32LE(a[3 * i], i * 10); buf.writeInt32LE(a[3 * i + 1], i * 10 + 4); buf.writeInt16LE(a[3 * i + 2], i * 10 + 8); }
      fs.writeFileSync(path.join(root, `${day}.bin`), buf);
    }
    fs.writeFileSync(mark, '');
    done++;
    console.log(`${sym} ${y}-${mm}: ${days.size} ngày${bad ? `, bỏ ${bad} dòng lỗi` : ''}`);
  } catch (e) { console.error(`loi_xu_ly: ${sym} ${y}-${mm}: ${e.message}`); failed++; }
  finally { fs.rmSync(csv, { force: true }); fs.rmSync(zip, { force: true }); }         // luôn dọn file tạm, kể cả khi lỗi
}
if (fs.readdirSync(tmp).length === 0) fs.rmdirSync(tmp);
else { console.error('loi_don_tam: còn tệp ngoài dự kiến; giữ nguyên để kiểm tra'); failed++; }
console.log(`xong ${sym}: ${done} tháng tải xong, ${missing} tháng kho không có, ${failed} tháng lỗi (chạy lại để tải tiếp)`);
if (failed) process.exit(2);
