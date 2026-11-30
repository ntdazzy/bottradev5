#!/usr/bin/env python3
"""R411 vòng 41: vùng Engulf khung lớn (ISL + HSL) D1/H4/H1 và cờ NEW cho 411 M15. KHÔNG đọc kết quả lệnh.

Đặc tả viết trước: local/r411-causal-v2-r41/spec_engulf.md (phần giữa LOCK-BEGIN và LOCK-END).
Đây là giả thuyết nghiên cứu của chủ bot, không phải luật PDF nguyên văn.
- Mỗi khung D1, H4, H1 tự tìm vùng trên nến đã đóng của nó (bỏ dòng cuối = nến đang chạy).
- Nến đánh dấu m (SELL): l[m-3] <= l[m-2] <= l[m-1]; l[m] < l[m-1]; h[m] >= l[m-1];
  xác nhận c[m+1] < l[m] và h[m+1] >= l[m]; HSL: >= 2 nến k trong [m-180, m-2] có đầu râu trong vùng,
  thân thò ra phía bên kia. BUY soi gương.
- Vùng = [l[m], h[m]]; biết lúc ct[m+1]; chết khi nến j >= m+2 đóng qua mép xa; hết Fresh khi nến j >= m+2 chạm mép gần.
- NEW: dòng BASE có vùng cùng vai, đã biết, còn sống tại ready_at, chứa B (không đệm).
Chỉ đọc nến H1/H4/D1, 6 cột nhận dạng của setups.csv, 9 cột được phép của candidates.csv,
2 cột (setup_id, nested_htf) của cờ vòng 40.
Chạy: python -B scripts/research-r411-causal-v2-r41-engulf-zones.py
Ghi: local/r411-causal-v2-r41/engulf_zones.csv, engulf_flags.csv, tests.txt, counts.txt
"""
from __future__ import annotations

import calendar
import csv
import hashlib
import importlib.util
import inspect
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("r411det", ROOT / "scripts/research-r411-causal-v2-detectors.py")
D = importlib.util.module_from_spec(_spec)
sys.modules["r411det"] = D
_spec.loader.exec_module(D)

OUT = ROOT / "local/r411-causal-v2-r41"
SPEC = OUT / "spec_engulf.md"
CANDS = ROOT / "local/r411-causal-v2-route/run2/candidates.csv"
SETUPS = D.COMMON / "R411/m1_parity_v4/setups.csv"
R40 = ROOT / "local/r411-causal-v2-r40/nested_htf_flags_v2.csv"
DRAFT_HASH = "14572b62c3d6a4bed2a0b6b767a31545cf69a5d8ecb25537884151404bedf985"   # spec_hash.txt

ZONE_TFS = ("D1", "H4", "H1")                    # luật (1)
TF_RANK = {"D1": 3, "H4": 2, "H1": 1}
HSL_WIN, HSL_NEED = 180, 2                       # luật (5c), (5b)
CAND_COLS = ("setup_id", "tf", "side", "A", "B", "T", "year", "ready_at", "fresh_after_T")   # 9 cột được phép
SETUP_COLS = ("setup_id", "tf", "side", "A", "B", "ready_at")
R40_COLS = ("setup_id", "nested_htf")
EXPECT_BASE = {("2023", "BUY"): 543, ("2023", "SELL"): 534, ("2024", "BUY"): 569, ("2024", "SELL"): 559,
               ("2025", "BUY"): 565, ("2025", "SELL"): 556, ("2026", "BUY"): 437, ("2026", "SELL"): 405}
YEARS = ("2023", "2024", "2025", "2026")
NONE = 2 ** 62
# bộ vùng: (tf, side, m, t_m, isl, lo, hi, etype, hsl, hsl_up, hsl_dn, known, dead, touched, sunday, win_full)
TF_, SIDE, M, TM, ISL, LO, HI, ETYPE, HSL, HUP, HDN, KNOWN, DEAD, TOUCHED, SUN, WFULL = range(16)
ZONE_FIELDS = ("tf", "side", "m", "t_m", "isl", "lo", "hi", "etype", "hsl", "hsl_up", "hsl_dn",
               "known", "dead", "touched", "sunday", "win_full")
DESC_FIELDS = ("zone_flag", "n_zones", "zone_tfs", "top_tf", "zone_ids", "zone_keys", "engulf_types",
               "hsl_counts", "fresh_at_ready", "n_fresh", "sunday_zone")


def ts(x: str) -> int:
    return D.parse_time(x)


def year_of(t: int) -> str:
    return str(time.gmtime(int(t)).tm_year)


def jan1(y: int) -> int:
    return calendar.timegm((y, 1, 1, 0, 0, 0))


# ---------------------------------------------------------------- dữ liệu
def load_tf(tf: str):
    head, rows = D._read_csv(D.COMMON / "R411" / f"candles_XAUUSDm_{tf}.csv")
    s = D._series_from_rows(tf, D.PERIOD[tf], head, rows[:-1])        # dòng cuối là nến đang chạy
    assert np.all(np.diff(s.t) > 0) and np.all(s.ct[:-1] <= s.t[1:]), tf
    return s


def read_cols(path: Path, cols: tuple, enc: str = "utf-8-sig") -> list[dict]:
    """Chỉ lấy đúng các cột trong danh sách trắng; cột khác không được giữ lại."""
    with open(path, encoding=enc, newline="") as f:
        rd = csv.reader(f, delimiter=";")
        head = next(rd)
        ix = [head.index(k) for k in cols]
        out = [dict(zip(cols, (r[i] for i in ix))) for r in rd if r]
    assert all(tuple(r) == cols for r in out)
    return out


def load_candidates():
    assert set(CAND_COLS) <= {"setup_id", "tf", "side", "A", "B", "T", "year", "ready_at", "fresh_after_T", "core_cb"}
    rows = [r for r in read_cols(CANDS, CAND_COLS) if r["tf"] == "M15"]
    for r in rows:
        assert set(r) == set(CAND_COLS)                                  # danh sách trắng (giao thức a)
        r["rt"], r["tt"], r["Bf"] = ts(r["ready_at"]), ts(r["T"]), float(r["B"])
        assert r["fresh_after_T"] in ("0", "1") and r["side"] in ("BUY", "SELL")
    return rows


def build_base(cands):
    """BASE (luật 12): tf M15, fresh_after_T = 0, bỏ trùng (T, side, B) giữ setup_id nhỏ nhất (so chuỗi)."""
    best = {}
    for c in cands:
        if c["fresh_after_T"] != "0":
            continue
        key = (c["tt"], c["side"], c["B"])
        if key not in best or c["setup_id"] < best[key]["setup_id"]:
            best[key] = c
    return {c["setup_id"] for c in best.values()}


# ---------------------------------------------------------------- detector numpy
def _first_hit(x, start, thr, strict):
    """j nhỏ nhất >= start có x[j] > thr (strict) hoặc x[j] >= thr; -1 nếu không có. Nhảy nhị phân trên bảng max."""
    n = len(x)
    pos = np.asarray(start, np.int64).copy()
    if len(pos) == 0 or n == 0:
        return np.full(len(pos), -1, np.int64)
    tables, size = [x], 1
    while size * 2 <= n:
        prev = tables[-1]
        tables.append(np.maximum(prev[:-size], prev[size:]))            # tables[k][i] = max x[i : i + 2^k]
        size *= 2
    for k in range(len(tables) - 1, -1, -1):
        sz = 1 << k
        ok = pos + sz <= n
        val = tables[k][np.where(ok, pos, 0)]
        skip = ok & ((val <= thr) if strict else (val < thr))
        pos = np.where(skip, pos + sz, pos)
    return np.where(pos < n, pos, -1)


def detect(s):
    """Tìm vùng Engulf của một khung bằng numpy. Trả (danh sách vùng, phễu đếm)."""
    tf, n = s.tf, s.n
    o, h, l, c, t, ct = s.o, s.h, s.l, s.c, s.t, s.ct
    bt, bb = np.maximum(o, c), np.minimum(o, c)
    sun_bar = ((t // 86400) + 3) % 7 == 6                                # 1970-01-01 là thứ Năm; 6 = Chủ nhật
    m = np.arange(3, max(3, n - 1))                                      # m >= 3 và m + 1 <= n - 1
    zones, funnel = [], {}
    for side in ("SELL", "BUY"):
        if side == "SELL":
            leg = (l[m - 3] <= l[m - 2]) & (l[m - 2] <= l[m - 1])        # N1
            brk = l[m] < l[m - 1]                                        # N2: phá ISL
            has = h[m] >= l[m - 1]                                       # N3: chứa ISL
            conf = (c[m + 1] < l[m]) & (h[m + 1] >= l[m])                # (4a) BASIC_ENGULF, loại GAP
            gap = (c[m + 1] < l[m]) & (h[m + 1] < l[m])                  # chỉ đếm
        else:
            leg = (h[m - 3] >= h[m - 2]) & (h[m - 2] >= h[m - 1])
            brk = h[m] > h[m - 1]
            has = l[m] <= h[m - 1]
            conf = (c[m + 1] > h[m]) & (l[m + 1] <= h[m])
            gap = (c[m + 1] > h[m]) & (l[m + 1] > h[m])
        base = leg & brk & has
        mm = m[base & conf]
        # (5) HSL: k trong [max(0, m-180), m-2]; đầu râu trong [l[m], h[m]], thân thò ra phía bên kia
        off = np.arange(2, HSL_WIN + 1)
        k = mm[:, None] - off[None, :]
        valid = (k >= 0) & (k < n)
        kk = np.where(valid, k, 0)
        zl, zh = l[mm][:, None], h[mm][:, None]
        up = valid & (zl <= h[kk]) & (h[kk] <= zh) & (bb[kk] < zl)
        dn = valid & (zl <= l[kk]) & (l[kk] <= zh) & (bt[kk] > zh)
        assert not (up & dn).any()
        n_up, n_dn = up.sum(1), dn.sum(1)
        keep = (n_up + n_dn) >= HSL_NEED
        mz, n_up, n_dn = mm[keep], n_up[keep], n_dn[keep]
        known = ct[mz + 1]                                               # (7)
        if side == "SELL":
            isl = l[mz - 1]
            perfect = bb[mz] >= l[mz - 1]
            dj = _first_hit(c, mz + 2, h[mz], True)                      # (8) c[j] > h[m]
            tj = _first_hit(h, mz + 2, l[mz], False)                     # (9) h[j] >= l[m]
        else:
            isl = h[mz - 1]
            perfect = bt[mz] <= h[mz - 1]
            dj = _first_hit(-c, mz + 2, -l[mz], True)                    # c[j] < l[m]
            tj = _first_hit(-l, mz + 2, -h[mz], False)                   # l[j] <= h[m]
        dead = np.where(dj >= 0, ct[np.maximum(dj, 0)], -1)
        touched = np.where(tj >= 0, ct[np.maximum(tj, 0)], -1)
        sun = sun_bar[mz[:, None] + np.arange(-3, 2)[None, :]].any(1) if len(mz) else np.zeros(0, bool)
        funnel[side] = {"n1_n3": int(base.sum()), "basic": int(len(mm)), "gap_excluded": int((base & gap).sum()),
                        "hsl_pass": int(len(mz)), "hsl_counts_all": (up.sum(1) + dn.sum(1)).tolist()}
        for i, mi in enumerate(mz.tolist()):
            zones.append((tf, side, mi, int(t[mi]), float(isl[i]), float(l[mi]), float(h[mi]),
                          "PERFECT" if perfect[i] else "DOMINANT", int(n_up[i] + n_dn[i]), int(n_up[i]), int(n_dn[i]),
                          int(known[i]), int(dead[i]), int(touched[i]), int(sun[i]), int(mi >= HSL_WIN)))
    zones.sort(key=lambda z: (z[TM], z[SIDE]))
    return zones, funnel


# ---------------------------------------------------------------- detector vòng lặp (độc lập)
def detect_loop(s):
    tf, n = s.tf, s.n
    o, h, l, c, t, ct = (x.tolist() for x in (s.o, s.h, s.l, s.c, s.t, s.ct))
    zones, n_basic = [], {"SELL": 0, "BUY": 0}
    for m in range(3, n - 1):
        for side in ("SELL", "BUY"):
            if side == "SELL":
                if not (l[m - 3] <= l[m - 2] <= l[m - 1] and l[m] < l[m - 1] and h[m] >= l[m - 1]):
                    continue
                if not (c[m + 1] < l[m] and h[m + 1] >= l[m]):
                    continue
                isl, perfect = l[m - 1], min(o[m], c[m]) >= l[m - 1]
            else:
                if not (h[m - 3] >= h[m - 2] >= h[m - 1] and h[m] > h[m - 1] and l[m] <= h[m - 1]):
                    continue
                if not (c[m + 1] > h[m] and l[m + 1] <= h[m]):
                    continue
                isl, perfect = h[m - 1], max(o[m], c[m]) <= h[m - 1]
            n_basic[side] += 1
            lo, hi = l[m], h[m]
            up = dn = 0
            for k in range(max(0, m - HSL_WIN), m - 1):                  # k <= m - 2
                if lo <= h[k] <= hi and min(o[k], c[k]) < lo:
                    up += 1
                elif lo <= l[k] <= hi and max(o[k], c[k]) > hi:
                    dn += 1
            if up + dn < HSL_NEED:
                continue
            dead = touched = -1
            for j in range(m + 2, n):
                if side == "SELL":
                    if touched < 0 and h[j] >= lo:
                        touched = ct[j]
                    if c[j] > hi:
                        dead = ct[j]
                        break
                else:
                    if touched < 0 and l[j] <= hi:
                        touched = ct[j]
                    if c[j] < lo:
                        dead = ct[j]
                        break
            sun = int(any(time.gmtime(t[k]).tm_wday == 6 for k in range(m - 3, m + 2)))
            zones.append((tf, side, m, t[m], isl, lo, hi, "PERFECT" if perfect else "DOMINANT", up + dn, up, dn,
                          ct[m + 1], dead, touched, sun, int(m >= HSL_WIN)))
    zones.sort(key=lambda z: (z[TM], z[SIDE]))
    return zones, n_basic


# ---------------------------------------------------------------- ánh xạ M15 (luật 10)
def role(side: str) -> str:
    return "RES" if side == "SELL" else "SUP"


def zone_id(z) -> str:
    return f"{z[TF_]}|{z[SIDE]}|{D.fmt_time(z[TM])}|v1"


def zone_key(z) -> str:
    return f"{z[TF_]}|{D.fmt_time(z[TM])}|{role(z[SIDE])}"


class ZoneSet:
    """Mảng numpy của các vùng một khung để tra nhanh."""

    def __init__(self, zones):
        self.z = zones
        self.sell = np.array([z[SIDE] == "SELL" for z in zones], bool)
        self.lo = np.array([z[LO] for z in zones], np.float64)
        self.hi = np.array([z[HI] for z in zones], np.float64)
        self.known = np.array([z[KNOWN] for z in zones], np.int64)
        self.dead = np.array([z[DEAD] if z[DEAD] >= 0 else NONE for z in zones], np.int64)


def describe(hits, t: int) -> tuple:
    if not hits:
        return (0, 0, "", "", "", "", "", "", 0, 0, 0)
    hits = sorted(hits, key=lambda z: (-TF_RANK[z[TF_]], z[TM]))
    tfs = sorted({z[TF_] for z in hits}, key=lambda x: -TF_RANK[x])
    fresh = [z for z in hits if z[TOUCHED] < 0 or z[TOUCHED] > t]       # (9) chỉ mô tả
    return (1, len(hits), ",".join(tfs), tfs[0], ",".join(zone_id(z) for z in hits),
            ",".join(zone_key(z) for z in hits), ",".join(z[ETYPE] for z in hits),
            ",".join(str(z[HSL]) for z in hits), int(bool(fresh)), len(fresh), int(any(z[SUN] for z in hits)))


def flag_np(sets, side: str, B: float, t: int) -> tuple:
    hits = []
    for zs in sets:
        if not zs.z:
            continue
        mask = (zs.sell == (side == "SELL")) & (zs.known <= t) & (zs.dead > t) & (zs.lo <= B) & (B <= zs.hi)
        hits.extend(zs.z[i] for i in np.flatnonzero(mask).tolist())
    return describe(hits, t)


def flag_loop(zones_all, side: str, B: float, t: int) -> tuple:
    hits = []
    for z in zones_all:
        if z[SIDE] != side or z[KNOWN] > t:
            continue
        if z[DEAD] >= 0 and z[DEAD] <= t:
            continue
        if z[LO] <= B <= z[HI]:
            hits.append(z)
    return describe(hits, t)


# ---------------------------------------------------------------- kiểm causal
def cut_flags(series, detector, cands, cut_key: str) -> dict:
    """Tính lại cờ (luôn xét tại ready_at) với nến khung vùng cắt tại cut_key ('rt' = ready_at, 'tt' = T)."""
    out, last = {}, {tf: (-1, None) for tf in ZONE_TFS}
    for c in sorted(cands, key=lambda r: (r[cut_key], r["setup_id"])):
        sets = []
        for tf in ZONE_TFS:
            s = series[tf]
            k = int(np.searchsorted(s.ct, c[cut_key], side="right"))
            if last[tf][0] != k:
                last[tf] = (k, ZoneSet(detector(D.cut_series(s, c[cut_key]))[0]))
            sets.append(last[tf][1])
        out[c["setup_id"]] = flag_np(sets, c["side"], c["Bf"], c["rt"])
    return out


def known_test(series, detector, sample) -> tuple[int, int]:
    """Cắt tại known_at: vùng phải có, y hệt (chưa chết, chưa chạm). Cắt tại known_at - 1 giây: vùng không được có."""
    bad_at = bad_before = 0
    for z in sample:
        s = series[z[TF_]]
        got = [y for y in detector(D.cut_series(s, z[KNOWN]))[0] if y[SIDE] == z[SIDE] and y[TM] == z[TM]]
        exp = z[:DEAD] + (-1, -1) + z[SUN:]
        if len(got) != 1 or got[0] != exp:
            bad_at += 1
        if any(y[SIDE] == z[SIDE] and y[TM] == z[TM] for y in detector(D.cut_series(s, z[KNOWN] - 1))[0]):
            bad_before += 1
    return bad_at, bad_before


def state_at(z, cut: int):
    """Vùng như khi chỉ có nến đóng <= cut: chết/chạm sau cut coi như chưa có."""
    d = z[DEAD] if 0 <= z[DEAD] <= cut else -1
    tch = z[TOUCHED] if 0 <= z[TOUCHED] <= cut else -1
    return z[:DEAD] + (d, tch) + z[SUN:]


def prefix_test(series, detector, full_zones, cuts) -> list[tuple]:
    res = []
    for cut in cuts:
        for tf in ZONE_TFS:
            got = detector(D.cut_series(series[tf], cut))[0]
            exp = [state_at(z, cut) for z in full_zones[tf] if z[KNOWN] <= cut]
            res.append((D.fmt_time(cut), tf, len(exp), len(got), int(got == exp)))
    return res


def restart_test(series, detector, full_zones, start: int, check_from: int) -> list[dict]:
    """Bỏ dữ liệu trước start, chạy lại; so vùng có known_at >= check_from (bỏ chỉ số m và cờ đủ cửa sổ)."""
    res = []
    strip = lambda z: z[:M] + z[TM:WFULL]
    for tf in ZONE_TFS:
        s = series[tf]
        i0 = int(np.searchsorted(s.t, start, side="left"))
        sub = D.Series(tf, s.period, s.t[i0:], s.o[i0:], s.h[i0:], s.l[i0:], s.c[i0:])
        got = {(z[SIDE], z[TM]): z for z in detector(sub)[0] if z[KNOWN] >= check_from}
        exp = {(z[SIDE], z[TM]): z for z in full_zones[tf] if z[KNOWN] >= check_from}
        diff = [k for k in set(got) | set(exp) if k not in got or k not in exp or strip(got[k]) != strip(exp[k])]
        # khác do cửa sổ HSL 180 nến bị cắt: nến m-180 của bản đầy đủ nằm trước start
        explained = [k for k in diff if k in exp and exp[k][M] - HSL_WIN < i0 or
                     k in got and k not in exp and got[k][M] - HSL_WIN < 0]
        full_win = [k for k in got if got[k][M] >= HSL_WIN]
        bad_full_win = [k for k in full_win if k not in exp or strip(got[k]) != strip(exp[k])]
        res.append({"tf": tf, "compared": len(set(got) | set(exp)), "diff": len(diff), "explained": len(explained),
                    "unexplained": len(diff) - len(explained), "full_window": len(full_win),
                    "full_window_diff": len(bad_full_win),
                    "last_diff_known": D.fmt_time(max(exp[k][KNOWN] if k in exp else got[k][KNOWN] for k in diff))
                    if diff else ""})
    return res


def swap_sides(x):
    if isinstance(x, str):
        return (x.replace("SELL", "@S").replace("BUY", "SELL").replace("@S", "BUY")
                 .replace("RES", "@R").replace("SUP", "RES").replace("@R", "SUP"))
    return x


def mirror_test(series, cands, full_zones, full_flags) -> tuple[int, int, int]:
    msets, bad_z, n_z = [], 0, 0
    for tf in ZONE_TFS:
        mz = detect(D.mirror_series(series[tf]))[0]
        exp = sorted([(z[TF_], "BUY" if z[SIDE] == "SELL" else "SELL", z[M], z[TM], -z[ISL], -z[HI], -z[LO], z[ETYPE],
                       z[HSL], z[HDN], z[HUP], z[KNOWN], z[DEAD], z[TOUCHED], z[SUN], z[WFULL]) for z in full_zones[tf]],
                     key=lambda z: (z[TM], z[SIDE]))
        n_z += len(exp)
        bad_z += sum(1 for a, b in zip(mz, exp) if a != b) + abs(len(mz) - len(exp))
        msets.append(ZoneSet(mz))
    bad_f = 0
    for c in cands:
        f = flag_np(msets, "BUY" if c["side"] == "SELL" else "SELL", -c["Bf"], c["rt"])
        if tuple(swap_sides(x) for x in f) != full_flags[c["setup_id"]]:
            bad_f += 1
    return n_z, bad_z, bad_f


# ---------------------------------------------------------------- lỗi cài cố ý (bản sao trong bộ nhớ, không lưu)
BUGS = {
    "A_running_bar_known_at_open_m+1": ("        known = ct[mz + 1]",
                                        "        known = t[mz + 1]"),
    "B_hsl_counts_bars_after_m+1": ("        off = np.arange(2, HSL_WIN + 1)",
                                    "        off = np.concatenate([np.arange(-12, -1), np.arange(2, HSL_WIN + 1)])"),
    "C_confirm_by_m+2": ("            conf = (c[m + 1] < l[m]) & (h[m + 1] >= l[m])                # (4a) BASIC_ENGULF, loại GAP",
                         "            conf = ((c[m + 1] < l[m]) & (h[m + 1] >= l[m])) | (c[np.minimum(m + 2, n - 1)] < l[m])"),
    "D_dead_at_open_of_killing_bar": ("        dead = np.where(dj >= 0, ct[np.maximum(dj, 0)], -1)",
                                      "        dead = np.where(dj >= 0, t[np.maximum(dj, 0)], -1)"),
}


def bugged_detector(name: str):
    src = inspect.getsource(detect)
    old, new = BUGS[name]
    assert src.count(old) == 1, name
    ns = dict(globals())
    exec(src.replace(old, new), ns)
    return ns["detect"]


# ---------------------------------------------------------------- kiểm luật trên nến giả (hình PDF)
def synth(bars, tf="H1"):
    a = np.array(bars, np.float64)
    t = jan1(2030) + 3600 * np.arange(len(bars), dtype=np.int64)
    return D.Series(tf, 3600, t, a[:, 0], a[:, 1], a[:, 2], a[:, 3])


def unit_tests() -> list[tuple[str, bool, str]]:
    F = (85, 88, 84, 86)                                                 # nến đệm, không chạm dải
    hslA, hslB = (95, 105, 94, 97), (96, 108, 93, 95)                    # râu trên trong [100,110], thân dưới 100
    leg = [(92, 99, 91, 98), (98, 99.5, 97, 99), (102, 112, 101, 111)]   # đáy 91 <= 97 <= 101; ISL = 101
    after = [(96, 99, 94, 97)] * 3
    cases = []

    def run(name, bars, expect):
        s = synth(bars)
        zn, zl = detect(s)[0], detect_loop(s)[0]
        sel = [(z[SIDE], z[M], z[ETYPE], z[HSL], z[ISL], z[LO], z[HI]) for z in zn]
        ok = zn == zl and sel == expect
        cases.append((name, ok, f"got {sel}"))
        return zn

    pre = [F] * 5 + [hslA, F, hslB, F, F]
    mi = len(pre) + 3
    run("tr.8 PERFECT", pre + leg + [(104, 110, 100, 109), (109, 111, 95, 96)] + after,
        [("SELL", mi, "PERFECT", 2, 101.0, 100.0, 110.0)])
    run("tr.8 DOMINANT", pre + leg + [(108, 110, 100, 100.5), (100.5, 104, 95, 96)] + after,
        [("SELL", mi, "DOMINANT", 2, 101.0, 100.0, 110.0)])
    run("tr.9 GAP bi loai", pre + leg + [(104, 110, 100, 109), (99, 99.5, 95, 96)] + after, [])
    run("tr.8 QM bi loai", pre + leg + [(104, 110, 100, 109), (109, 112, 104, 105), (105, 106, 94, 95)] + after, [])
    # tr.7 ca 2: X râu dưới dài; G không phá đáy X (NOT ISL); R phá đáy G -> R được đánh dấu
    pre2 = [F] * 5 + [(93, 100, 92, 95), F, (94, 105, 91, 92), F, (93, 95, 92, 94)]
    X, G, R = (103, 106, 96, 105), (104, 109, 98, 108), (108, 110, 97, 99)
    run("tr.7 ca 2 NOT ISL", pre2 + [X, G, R, (99, 100, 90, 91)] + after,
        [("SELL", len(pre2) + 2, "PERFECT", 2, 98.0, 97.0, 110.0)])
    # HSL: m-1 không được đếm (chỉ 1 nến cũ + m-1 thỏa điều kiện) -> không có vùng
    pre3 = [F] * 5 + [hslA, F, F, F, (90, 92, 89, 91)]
    leg3 = [(91, 93, 90, 92), (98, 99.5, 97, 99), (111, 113, 101, 112)]
    run("HSL bo m-1", pre3 + leg3 + [(104, 110, 100, 109), (109, 111, 95, 96)] + after, [])
    # HSL: nến m-2 trong nhịp được đếm (tr.12)
    leg4 = [(91, 93, 90, 92), (98, 104, 97, 99), (102, 112, 101, 111)]
    run("HSL dem m-2", pre3 + leg4 + [(104, 110, 100, 109), (109, 111, 95, 96)] + after,
        [("SELL", len(pre3) + 3, "PERFECT", 2, 101.0, 100.0, 110.0)])
    # cửa sổ 180: nến HSL ở m-180 được đếm, ở m-181 thì không
    for gap_, exp_n in ((180, 1), (181, 0)):
        body = [F] * 300
        m5 = 250
        body[m5 - gap_] = hslA
        body[m5 - 50] = hslB
        body[m5 - 3:m5 + 2] = leg + [(104, 110, 100, 109), (109, 111, 95, 96)]
        zz = run(f"cua so HSL k=m-{gap_}", body + after,
                 [("SELL", m5, "PERFECT", 2, 101.0, 100.0, 110.0)] * exp_n)
    # chết / chạm: m+2 không chạm, m+3 chạm, m+4 đóng đúng 110 (chưa chết), m+5 đóng 110.5 (chết)
    tail = [(96, 99, 94, 97), (97, 101, 95, 98), (98, 110.2, 97, 110), (110, 111, 109, 110.5), F]
    s = synth(pre + leg + [(104, 110, 100, 109), (109, 111, 95, 96)] + tail)
    zn, zl = detect(s)[0], detect_loop(s)[0]
    ok = zn == zl and len(zn) == 1 and zn[0][TOUCHED] == int(s.ct[mi + 3]) and zn[0][DEAD] == int(s.ct[mi + 5]) \
        and zn[0][KNOWN] == int(s.ct[mi + 1])
    cases.append(("cham m+3 / chet m+5 (dong = 110 chua chet)", ok, f"{[(z[KNOWN], z[TOUCHED], z[DEAD]) for z in zn]}"))
    # soi gương của ca PERFECT -> vùng BUY
    bars = pre + leg + [(104, 110, 100, 109), (109, 111, 95, 96)] + after
    mb = [(-o, -lw, -hg, -cl) for o, hg, lw, cl in bars]
    run("soi guong PERFECT -> BUY", mb, [("BUY", mi, "PERFECT", 2, -101.0, -110.0, -100.0)])
    return cases


# ---------------------------------------------------------------- ghi file
def write_zones(path: Path, zones_all):
    cols = ["zone_id", "zone_key", "tf", "side", "role", "m_index", "m_open", "m_close", "isl", "zone_low", "zone_high",
            "width", "engulf_type", "hsl_count", "hsl_upper_tip", "hsl_lower_tip", "hsl_window_full", "sunday_m3_m1",
            "known_at", "dead_at", "touched_at"]
    period = {tf: D.PERIOD[tf] for tf in ZONE_TFS}
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(cols)
        for z in zones_all:
            w.writerow([zone_id(z), zone_key(z), z[TF_], z[SIDE], role(z[SIDE]), z[M], D.fmt_time(z[TM]),
                        D.fmt_time(z[TM] + period[z[TF_]]), D.fp(z[ISL]), D.fp(z[LO]), D.fp(z[HI]), D.fp(z[HI] - z[LO]),
                        z[ETYPE], z[HSL], z[HUP], z[HDN], z[WFULL], z[SUN], D.fmt_time(z[KNOWN]),
                        D.fmt_time(z[DEAD]) if z[DEAD] >= 0 else "", D.fmt_time(z[TOUCHED]) if z[TOUCHED] >= 0 else ""])


def write_flags(path: Path, cands, flags, base_ids, r40):
    cols = ["setup_id", "side", "B", "T", "ready_at", "year", "fresh_after_T", "in_base", "new", *DESC_FIELDS,
            "r40_nested_htf"]
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(cols)
        for c in sorted(cands, key=lambda r: (r["tt"], r["setup_id"])):
            sid = c["setup_id"]
            f_ = flags[sid]
            inb = int(sid in base_ids)
            w.writerow([sid, c["side"], c["B"], c["T"], c["ready_at"], c["year"], c["fresh_after_T"], inb,
                        int(inb and f_[0] == 1), *f_, r40[sid]])


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def lock_hash() -> str:
    s = SPEC.read_text(encoding="utf-8")
    a = s.index("<!-- LOCK-BEGIN -->") + len("<!-- LOCK-BEGIN -->")
    return hashlib.sha256(s[a:s.index("<!-- LOCK-END -->")].encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- chính
def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    t0 = time.time()
    tests: list[tuple[str, bool, str]] = []
    log = lambda m: print(f"[{time.time() - t0:7.1f}s] {m}", flush=True)

    h = lock_hash()
    tests.append(("spec LOCK hash = ban nhap (spec_hash.txt)", h == DRAFT_HASH, h))

    series = {tf: load_tf(tf) for tf in ZONE_TFS}
    cands = load_candidates()
    base_ids = build_base(cands)
    split = Counter((c["year"], c["side"]) for c in cands if c["setup_id"] in base_ids)
    tests.append(("BASE = 4.168, dung chia nam x chieu", len(base_ids) == 4168 and dict(split) == EXPECT_BASE,
                  f"BASE {len(base_ids)}; {dict(sorted(split.items()))}"))
    setups = {r["setup_id"]: r for r in read_cols(SETUPS, SETUP_COLS) if r["tf"] == "M15"}
    bad_su = sum(1 for c in cands if c["setup_id"] not in setups or setups[c["setup_id"]]["ready_at"] != c["ready_at"]
                 or float(setups[c["setup_id"]]["B"]) != c["Bf"] or setups[c["setup_id"]]["side"] != c["side"])
    bad_rt = sum(1 for c in cands if c["rt"] > c["tt"])
    tests.append(("setups.csv khop ready_at/B/side; ready_at <= T", bad_su == 0 and bad_rt == 0,
                  f"lech setups {bad_su}/{len(cands)}; ready_at > T: {bad_rt}"))
    r40 = {r["setup_id"]: r["nested_htf"] for r in read_cols(R40, R40_COLS, enc="utf-8")}
    assert all(c["setup_id"] in r40 for c in cands)
    log(f"nen {', '.join(f'{tf} {series[tf].n}' for tf in ZONE_TFS)}; M15 {len(cands)}; BASE {len(base_ids)}")

    # 1) vùng: numpy và vòng lặp
    full, funnels = {}, {}
    for tf in ZONE_TFS:
        zn, fn = detect(series[tf])
        zl, nb = detect_loop(series[tf])
        full[tf], funnels[tf] = zn, fn
        tests.append((f"vung {tf}: vong lap = numpy", zn == zl and nb == {k: fn[k]["basic"] for k in nb},
                      f"{len(zn)} vung; ung vien truoc HSL numpy {[fn[k]['basic'] for k in nb]} / loop {list(nb.values())}"))
    zones_all = sorted([z for tf in ZONE_TFS for z in full[tf]], key=lambda z: (-TF_RANK[z[TF_]], z[TM], z[SIDE]))
    log(f"vung: {', '.join(f'{tf} {len(full[tf])}' for tf in ZONE_TFS)}")

    # 2) cờ: numpy và vòng lặp; xét tại ready_at
    sets = [ZoneSet(full[tf]) for tf in ZONE_TFS]
    flags = {c["setup_id"]: flag_np(sets, c["side"], c["Bf"], c["rt"]) for c in cands}
    bad = sum(1 for c in cands if flag_loop(zones_all, c["side"], c["Bf"], c["rt"]) != flags[c["setup_id"]])
    tests.append(("co: vong lap = numpy (moi ung vien M15)", bad == 0, f"khac {bad}/{len(cands)}"))
    log("co xong")

    # 3) cắt tại ready_at và tại T
    for key, name in (("rt", "ready_at"), ("tt", "T")):
        cf = cut_flags(series, detect, cands, key)
        bad = sum(1 for c in cands if cf[c["setup_id"]] != flags[c["setup_id"]])
        nb = sum(1 for c in cands if c["setup_id"] in base_ids and cf[c["setup_id"]] != flags[c["setup_id"]])
        tests.append((f"cat nen khung vung tai {name} -> co giong het", bad == 0,
                      f"khac {bad}/{len(cands)} ung vien (BASE {nb}/{len(base_ids)}); so sanh ca mo ta"))
        log(f"cat tai {name}: khac {bad}")

    # 4) known_at: mọi vùng (đề bài cần >= 300 mẫu)
    ba, bb = known_test(series, detect, zones_all)
    tests.append(("cat tai known_at: vung y het; tai known_at - 1s: khong co vung", ba == 0 and bb == 0,
                  f"moi {len(zones_all)} vung: sai tai known_at {ba}, con ton tai truoc known_at {bb}"))
    log("known_at xong")

    # 5) tiền tố tại 4 ngày
    cuts = [ts(x) for x in ("2023.07.01 00:00:00", "2024.03.15 00:00:00", "2025.01.10 00:00:00", "2026.05.20 00:00:00")]
    pr = prefix_test(series, detect, full, cuts)
    tests.append(("tien to 4 ngay: vung + trang thai tai diem cat giong ban day du", all(r[4] for r in pr),
                  "; ".join(f"{r[0][:10]} {r[1]} {r[2]}={r[3]}" + ("" if r[4] else " KHAC") for r in pr)))

    # 6) chạy lại từ 2024-01-01
    rs = restart_test(series, detect, full, ts("2024.01.01 00:00:00"), ts("2024.07.01 00:00:00"))
    ok = all(r["unexplained"] == 0 and r["full_window_diff"] == 0 for r in rs)
    tests.append(("chay lai tu 2024-01-01, so vung known_at >= 2024-07-01", ok,
                  "; ".join(f"{r['tf']}: so {r['compared']}, khac {r['diff']} (do cua so HSL {r['explained']}, "
                            f"khong giai thich {r['unexplained']}, khac cuoi {r['last_diff_known'] or '-'}); "
                            f"vung du cua so {r['full_window']} khac {r['full_window_diff']}" for r in rs)))

    # 7) soi gương
    nz, bz, bf = mirror_test(series, cands, full, flags)
    tests.append(("soi guong gia + doi BUY/SELL -> vung va co y het", bz == 0 and bf == 0,
                  f"vung {nz}: khac {bz}; co khac {bf}/{len(cands)}"))
    log("soi guong xong")

    # 8) luật trên nến giả theo hình PDF
    for name, ok, det in unit_tests():
        tests.append((f"nen gia: {name}", ok, det))

    # 9) lỗi cài cố ý: phép cắt phải bắt được
    rng = np.random.default_rng(41)
    bug_lines = []
    for bname in BUGS:
        bd = bugged_detector(bname)
        bfull = {tf: bd(series[tf])[0] for tf in ZONE_TFS}
        ball = [z for tf in ZONE_TFS for z in bfull[tf]]
        bsets = [ZoneSet(bfull[tf]) for tf in ZONE_TFS]
        bflags = {c["setup_id"]: flag_np(bsets, c["side"], c["Bf"], c["rt"]) for c in cands}
        cf = cut_flags(series, bd, cands, "rt")
        c_rt = sum(1 for c in cands if cf[c["setup_id"]] != bflags[c["setup_id"]])
        sample = [ball[i] for i in sorted(rng.choice(len(ball), size=min(300, len(ball)), replace=False).tolist())]
        ka, kb = known_test(series, bd, sample)
        pr_b = sum(1 for r in prefix_test(series, bd, bfull, cuts) if not r[4])
        caught = c_rt + ka + kb + pr_b > 0
        bug_lines.append(f"{bname}: cat ready_at bat {c_rt}/{len(cands)}; known_at bat {ka}/{len(sample)}, "
                         f"known_at-1s bat {kb}/{len(sample)}; tien to bat {pr_b}/{len(pr)}")
        tests.append((f"loi cai co y {bname} bi bat", caught, bug_lines[-1]))
        log(bug_lines[-1])

    # ---------------------------------------------------------------- ghi file
    OUT.mkdir(parents=True, exist_ok=True)
    zpath, fpath = OUT / "engulf_zones.csv", OUT / "engulf_flags.csv"
    write_zones(zpath, zones_all)
    write_flags(fpath, cands, flags, base_ids, r40)

    # ---------------------------------------------------------------- đếm (không kết quả lệnh)
    L = []
    P = L.append
    P("R411 vong 41 - dem vung Engulf ISL + HSL va co NEW. Chi dem, KHONG co ket qua lenh.")
    P(f"Chay luc {time.strftime('%Y-%m-%d %H:%M:%S')} (gio may). Dac ta: {SPEC.relative_to(ROOT)}; "
      f"ma bam phan LOCK {h} ({'khop' if h == DRAFT_HASH else 'KHONG khop'} ban nhap).")
    P(f"engulf_zones.csv sha256 {sha(zpath)}")
    P(f"engulf_flags.csv sha256 {sha(fpath)}")
    P("")
    P("== 1. Nen khung vung (da bo dong cuoi) ==")
    for tf in ZONE_TFS:
        s = series[tf]
        nsun = int((((s.t // 86400) + 3) % 7 == 6).sum())
        P(f"{tf}: {s.n} nen, {D.fmt_time(int(s.t[0]))} -> {D.fmt_time(int(s.t[-1]))}; nen Chu nhat {nsun}; "
          f"cua so HSL du 180 nen tu nen m = {D.fmt_time(int(s.t[HSL_WIN]))}")
    P("")
    P("== 2. Pheu tim vung (moi khung x chieu) ==")
    P("tf  side  N1-N3  BASIC(sau xac nhan)  GAP_bi_loai  qua_HSL  ty_le_HSL  phan_bo_HSL_cua_BASIC(0/1/2/3-5/6-10/>10)")
    for tf in ZONE_TFS:
        for sd in ("SELL", "BUY"):
            f_ = funnels[tf][sd]
            hc = np.array(f_["hsl_counts_all"], int)
            dist = [int((hc == 0).sum()), int((hc == 1).sum()), int((hc == 2).sum()), int(((hc >= 3) & (hc <= 5)).sum()),
                    int(((hc >= 6) & (hc <= 10)).sum()), int((hc > 10).sum())]
            rate = f_["hsl_pass"] / f_["basic"] if f_["basic"] else 0
            P(f"{tf}  {sd:4s}  {f_['n1_n3']:5d}  {f_['basic']:5d}  {f_['gap_excluded']:5d}  {f_['hsl_pass']:5d}  "
              f"{rate:6.1%}  {dist}")
    P("")
    P("== 3. Vung theo khung x vai x nam (nam cua known_at) ==")
    P("tf  vai  " + "  ".join(YEARS) + "  tong  PERFECT  DOMINANT  HSL=2  HSL>=3  chua_chet  co_CN  do_rong_trung_vi")
    for tf in ZONE_TFS:
        for sd in ("SELL", "BUY"):
            zs = [z for z in full[tf] if z[SIDE] == sd]
            yc = Counter(year_of(z[KNOWN]) for z in zs)
            w = np.median([z[HI] - z[LO] for z in zs]) if zs else 0
            P(f"{tf}  {role(sd)}  " + "  ".join(f"{yc.get(y, 0):4d}" for y in YEARS) +
              f"  {len(zs):4d}  {sum(z[ETYPE] == 'PERFECT' for z in zs):5d}  {sum(z[ETYPE] == 'DOMINANT' for z in zs):5d}"
              f"  {sum(z[HSL] == 2 for z in zs):4d}  {sum(z[HSL] >= 3 for z in zs):4d}  {sum(z[DEAD] < 0 for z in zs):5d}"
              f"  {sum(z[SUN] for z in zs):4d}  {w:.3f}")
    P("")
    P("== 4. Vung con song trong tung nam (co luc nao do con song) / con song luc 01-01 ==")
    for tf in ZONE_TFS:
        for sd in ("SELL", "BUY"):
            zs = [z for z in full[tf] if z[SIDE] == sd]
            parts = []
            for y in YEARS:
                y0, y1 = jan1(int(y)), jan1(int(y) + 1)
                any_ = sum(1 for z in zs if z[KNOWN] < y1 and (z[DEAD] < 0 or z[DEAD] > y0))
                at0 = sum(1 for z in zs if z[KNOWN] <= y0 and (z[DEAD] < 0 or z[DEAD] > y0))
                parts.append(f"{y} {any_}/{at0}")
            P(f"{tf} {role(sd)}: " + "; ".join(parts))
    P("")

    base = [c for c in cands if c["setup_id"] in base_ids]
    new = [c for c in base if flags[c["setup_id"]][0] == 1]
    P(f"== 5. BASE {len(base)}; NEW {len(new)} ({len(new) / len(base):.1%}); REST {len(base) - len(new)} ==")
    P("NEW theo nam x chieu:")
    for y in YEARS:
        nb_ = sum(1 for c in new if c["year"] == y and c["side"] == "BUY")
        ns_ = sum(1 for c in new if c["year"] == y and c["side"] == "SELL")
        bt_ = sum(1 for c in base if c["year"] == y)
        P(f"  {y}: NEW {nb_ + ns_} (BUY {nb_}, SELL {ns_}) / BASE {bt_}")
    P(f"  gop: BUY {sum(c['side'] == 'BUY' for c in new)}, SELL {sum(c['side'] == 'SELL' for c in new)}")
    P("NEW theo khung cao nhat x nam:")
    for tf in ZONE_TFS:
        P(f"  {tf}: " + ", ".join(f"{y} {sum(1 for c in new if c['year'] == y and flags[c['setup_id']][3] == tf)}"
                                  for y in YEARS) +
          f"; tong {sum(1 for c in new if flags[c['setup_id']][3] == tf)}")
    P("NEW theo nam x chieu x khung cao nhat (BUY/SELL):")
    for y in YEARS:
        P(f"  {y}: " + "; ".join(
            f"{tf} {sum(1 for c in new if c['year'] == y and c['side'] == 'BUY' and flags[c['setup_id']][3] == tf)}/"
            f"{sum(1 for c in new if c['year'] == y and c['side'] == 'SELL' and flags[c['setup_id']][3] == tf)}"
            for tf in ZONE_TFS))
    P("NEW theo khung cao nhat x chieu: " + "; ".join(
        f"{tf} BUY {sum(1 for c in new if c['side'] == 'BUY' and flags[c['setup_id']][3] == tf)} / SELL "
        f"{sum(1 for c in new if c['side'] == 'SELL' and flags[c['setup_id']][3] == tf)}" for tf in ZONE_TFS))
    P("NEW co vung o khung (mot dong co the nhieu khung): " + ", ".join(
        f"{tf} {sum(1 for c in new if tf in flags[c['setup_id']][2].split(','))}" for tf in ZONE_TFS))
    P("To hop khung: " + ", ".join(f"{k} {v}" for k, v in sorted(Counter(flags[c['setup_id']][2] for c in new).items())))
    ty = Counter()
    for c in new:
        s_ = set(flags[c["setup_id"]][6].split(","))
        ty["chi PERFECT" if s_ == {"PERFECT"} else "chi DOMINANT" if s_ == {"DOMINANT"} else "ca hai"] += 1
    P("Loai Engulf cua vung khop: " + ", ".join(f"{k} {v}" for k, v in sorted(ty.items())))
    mx = Counter("HSL max 2" if max(int(x) for x in flags[c["setup_id"]][7].split(",")) == 2 else "HSL max >=3"
                 for c in new)
    P("So HSL lon nhat cua vung khop: " + ", ".join(f"{k} {v}" for k, v in sorted(mx.items())))
    P("So vung khop moi dong NEW: " + ", ".join(f"{k} {v}" for k, v in sorted(Counter(
        min(flags[c['setup_id']][1], 5) for c in new).items())) + " (5 = 5 tro len)")
    P("fresh_at_ready (chi mo ta): " + ", ".join(f"{y} {sum(1 for c in new if c['year'] == y and flags[c['setup_id']][8])}"
                                                 f"/{sum(1 for c in new if c['year'] == y)}" for y in YEARS) +
      f"; gop {sum(flags[c['setup_id']][8] for c in new)}/{len(new)}")
    P(f"Vung khop co nen Chu nhat trong m-3..m+1: co it nhat 1 {sum(flags[c['setup_id']][10] for c in new)}/{len(new)}")
    P("")
    P("== 6. Trung voi NEW vong 40 (nested_htf = 1, trong BASE) ==")
    r40n = {c["setup_id"] for c in base if r40[c["setup_id"]] == "1"}
    newids = {c["setup_id"] for c in new}
    P(f"R40-NEW {len(r40n)}; R41-NEW {len(newids)}; ca hai {len(r40n & newids)}; chi R41 {len(newids - r40n)}; "
      f"chi R40 {len(r40n - newids)}")
    P("  theo nam (ca hai / R41): " + ", ".join(
        f"{y} {sum(1 for c in new if c['year'] == y and c['setup_id'] in r40n)}/{sum(1 for c in new if c['year'] == y)}"
        for y in YEARS))
    P("")
    P("== 7. Neu xet tai T thay cho ready_at (CHI DEM, khong do) ==")
    fT = {c["setup_id"]: flag_np(sets, c["side"], c["Bf"], c["tt"])[0] for c in base}
    gain = sum(1 for c in base if fT[c["setup_id"]] and not flags[c["setup_id"]][0])
    lose = sum(1 for c in base if not fT[c["setup_id"]] and flags[c["setup_id"]][0])
    late = sum(1 for c in base if any(z[SIDE] == c["side"] and c["rt"] < z[KNOWN] <= c["tt"] and z[LO] <= c["Bf"] <= z[HI]
                                      for z in zones_all))
    P(f"NEW neu xet tai T: {sum(fT.values())} (them {gain}, mat {lose} so voi ready_at). "
      f"Dong BASE co vung cung vai chua B duoc biet trong (ready_at, T]: {late}")
    P("")
    P("== 8. Vung co nen Chu nhat trong m-3..m+1 ==")
    P(", ".join(f"{tf} {sum(z[SUN] for z in full[tf])}/{len(full[tf])}" for tf in ZONE_TFS))
    sun3 = {}
    for tf in ZONE_TFS:
        s = series[tf]
        sb = (((s.t // 86400) + 3) % 7 == 6)
        sun3[tf] = {(z[SIDE], z[TM]) for z in full[tf] if sb[z[M] - 1:z[M] + 2].any()}
    P("Them (chi dem, rui ro muc 9.7): nen Chu nhat o m-1, m hoac m+1: " +
      ", ".join(f"{tf} {len(sun3[tf])}/{len(full[tf])}" for tf in ZONE_TFS) +
      ". D1 co 6 nen/tuan nen cua so m-3..m+1 (5 nen) gan nhu luon chua 1 nen Chu nhat.")
    zk = {zone_id(z): (z[SIDE], z[TM]) in sun3[z[TF_]] for z in zones_all}
    P(f"Dong NEW co it nhat 1 vung khop co nen Chu nhat o m-1..m+1: "
      f"{sum(1 for c in new if any(zk[i] for i in flags[c['setup_id']][4].split(',')))}/{len(new)}")
    P("")
    yc = Counter(c["year"] for c in new)
    ok_s = len(new) >= 150 and all(yc.get(y, 0) >= 30 for y in YEARS)
    P("== 9. Dieu kien du mau (muc 6.7) ==")
    P(f"NEW {len(new)} (can >= 150); theo nam {dict(sorted(yc.items()))} (moi nam can >= 30) -> "
      + ("SAMPLE_OK: duoc sang buoc khoa." if ok_s else "INSUFFICIENT_SAMPLE (= FAIL): dung truoc khi mo ket qua."))
    (OUT / "counts.txt").write_text("\n".join(L) + "\n", encoding="utf-8")

    n_pass = sum(1 for t_ in tests if t_[1])
    T_ = [f"R411 vong 41 - kiem causal va kiem luat cho {Path(__file__).name}",
          f"Chay luc {time.strftime('%Y-%m-%d %H:%M:%S')} (gio may); {time.time() - t0:.0f} giay.",
          f"Dat {n_pass}/{len(tests)}.", ""]
    T_ += [f"[{'PASS' if ok else 'FAIL'}] {name}: {det}" for name, ok, det in tests]
    T_ += ["", f"engulf_zones.csv sha256 {sha(zpath)}", f"engulf_flags.csv sha256 {sha(fpath)}"]
    (OUT / "tests.txt").write_text("\n".join(T_) + "\n", encoding="utf-8")
    print("\n".join(T_))
    print()
    print("\n".join(L))
    return 0 if n_pass == len(tests) else 1


if __name__ == "__main__":
    sys.exit(main())
