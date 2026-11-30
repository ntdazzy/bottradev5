#!/usr/bin/env python3
"""R411 vòng 39: đánh dấu mức B "chợ đêm" (NM-B) cho ứng viên M15. Định nghĩa đã khóa ở doc 39 mục 3.

NM-B: B là lần thử thứ 3 trở lên của một mức đỉnh/đáy M15.
  Trong 180 nến M15 trước nến pivot B có >= 2 pivot CŨ cùng phía với B (fractal n=3; SELL: đáy, BUY: đỉnh)
  có giá nằm trong B ± tol, tol = 0,18 x ATR15 (SPEC 43.2) của nến pivot B.
  Đi lùi từ B: một pivot cũ chỉ được tính nếu giữa nó và thành viên đã tính gần nhất (ban đầu là B),
  giá đã rời mức >= 0,6 x ATR15 (SELL: đỉnh cao nhất - B; BUY: B - đáy thấp nhất).
  0,18 / 180 / 0,6 / cần 3 (gồm B) là tham số cụm của SPEC 43.5, 43.10.

Chỉ đọc nến M15, setups.csv và các cột nhận dạng của candidates.csv; KHÔNG đọc cột kết quả lệnh.
Kiểm causal: tính lại mọi ứng viên trên dữ liệu M15 cắt tại T, và cắt tại nến xác nhận pivot B (B+3),
phải ra cùng kết quả (cắt tại B+3 bắt được cả việc lỡ đọc nến sau B).
Chạy: python -B scripts/research-r411-causal-v2-r39-nmb-level.py  -> local/r411-causal-v2-r39/nmb_flags.csv
"""
from __future__ import annotations

import csv
import importlib.util
import sys
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("r411det", ROOT / "scripts/research-r411-causal-v2-detectors.py")
D = importlib.util.module_from_spec(_spec)
sys.modules["r411det"] = D
_spec.loader.exec_module(D)

CANDS = ROOT / "local/r411-causal-v2-route/run2/candidates.csv"
SETUPS = D.COMMON / "R411/m1_parity_v4/setups.csv"
OUT = ROOT / "local/r411-causal-v2-r39/nmb_flags.csv"
TOL_ATR, LOOKBACK, DEP_ATR, NEED_OLDER = D.CL_TOL, D.CL_GAP, D.CL_DEP, 2    # 0,18; 180; 0,6; 2 pivot cũ + B = 3
ID_COLS = ("setup_id", "tf", "side", "B", "T", "year", "fresh_after_T", "core_cb")   # không lấy cột kết quả


class M15:
    """Nến M15 đã đóng, ATR (SPEC 43.2) và cờ pivot fractal n=3 (trái >=, phải > như oracle)."""
    def __init__(self, s):
        self.s = s
        self.atr = np.array(D.compute_atr(s.h, s.l, s.c))
        h, l, n = s.h, s.l, len(s.h)
        isH = np.zeros(n, bool)
        isL = np.zeros(n, bool)
        if n >= 7:
            c = slice(3, n - 3)
            okH = np.ones(n - 6, bool)
            okL = np.ones(n - 6, bool)
            for k in (1, 2, 3):
                okH &= (h[c] >= h[3 - k:n - 3 - k]) & (h[c] > h[3 + k:n - 3 + k])
                okL &= (l[c] <= l[3 - k:n - 3 - k]) & (l[c] < l[3 + k:n - 3 + k])
            isH[c], isL[c] = okH, okL
        self.isH, self.isL = isH, isL


def load_m15() -> M15:
    head, rows = D._read_csv(D.COMMON / "R411/candles_XAUUSDm_M15.csv")
    return M15(D._series_from_rows("M15", 900, head, rows[:-1]))      # dòng cuối là nến đang chạy


def cut(full: M15, T: int) -> M15:
    """Chỉ giữ nến đóng <= T, rồi tính lại ATR và pivot từ đầu trên phần đã cắt."""
    s = full.s
    k = int(np.searchsorted(s.ct, T, side="right"))
    return M15(D.Series("M15", 900, s.t[:k], s.o[:k], s.h[:k], s.l[:k], s.c[:k]))


def load_inputs():
    with open(CANDS, encoding="utf-8-sig", newline="") as f:
        cands = [{k: r[k] for k in ID_COLS} for r in csv.DictReader(f, delimiter=";") if r["tf"] == "M15"]
    with open(SETUPS, encoding="utf-8-sig", newline="") as f:
        b1 = {r["setup_id"]: r["break1_bar"] for r in csv.DictReader(f, delimiter=";") if r["tf"] == "M15"}
    return cands, b1


def nmb_for(c: dict, m: M15) -> dict:
    """Đếm pivot cũ cùng phía ở mức B (đi lùi từ B, mỗi thành viên cách nhau một lần rời mức >= 0,6 ATR15)."""
    s = m.s
    side = 1 if c["side"] == "BUY" else -1
    B = float(c["B"])
    tb = D.parse_time(c["setup_id"].split("|")[4])           # giờ mở nến pivot B
    b = int(np.searchsorted(s.t, tb))
    assert b < len(s.t) and s.t[b] == tb, c["setup_id"]
    a = float(m.atr[b])
    tol, dep = TOL_ATR * a, DEP_ATR * a
    lo = max(0, b - LOOKBACK)
    piv, px = (m.isH, s.h) if side > 0 else (m.isL, s.l)
    n_old, last, first_used = 0, b, b
    for p in range(b - 4, lo - 1, -1):                       # pivot cùng phía gần nhất trước B có chỉ số <= b - 4
        if not piv[p] or abs(px[p] - B) > tol:
            continue
        away = (B - s.l[p + 1:last].min()) if side > 0 else (s.h[p + 1:last].max() - B)
        if away >= dep:
            n_old += 1
            last = p
            first_used = p
    # mọi nến đọc tới đều có chỉ số <= b + 3 (pivot B được xác nhận ở nến b + 3), tức đã đóng trước T
    return {"b_idx": b, "lo_idx": lo, "first_member_idx": first_used, "tol": tol, "dep": dep,
            "older_pivots": n_old, "nmb": int(n_old >= NEED_OLDER), "last_close_used": int(s.ct[min(b + 3, len(s.t) - 1)])}


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    cands, _ = load_inputs()
    full = load_m15()
    # cờ pivot vector hoá phải trùng hàm pivot của oracle
    hl, ll = full.s.h.tolist(), full.s.l.tolist()
    for p in range(len(hl)):
        assert full.isH[p] == D.pivot_high(hl, p, 3) and full.isL[p] == D.pivot_low(ll, p, 3), p
    rows, bad_causal, bad_trunc, bad_b3 = [], 0, 0, 0
    cache: dict = {}
    key = lambda x: (x["older_pivots"], x["nmb"], round(x["tol"], 9))
    for c in sorted(cands, key=lambda r: r["T"]):
        T = D.parse_time(c["T"])
        f = nmb_for(c, full)
        if f["last_close_used"] > T:
            bad_causal += 1
        k = int(np.searchsorted(full.s.ct, T, side="right"))
        if k not in cache:
            cache.clear()
            cache[k] = cut(full, T)
        if key(nmb_for(c, cache[k])) != key(f):                 # cắt tại T
            bad_trunc += 1
        b3 = min(f["b_idx"] + 3, len(full.s.t) - 1)              # cắt mạnh hơn: tại nến xác nhận pivot B
        if key(nmb_for(c, cut(full, int(full.s.ct[b3])))) != key(f):
            bad_b3 += 1
        rows.append({**{k2: c[k2] for k2 in ("setup_id", "side", "T", "year", "fresh_after_T", "core_cb")}, **f})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="") as fo:
        w = csv.DictWriter(fo, fieldnames=list(rows[0].keys()), delimiter=";")
        w.writeheader()
        w.writerows(rows)
    print(f"M15 candidates {len(rows)}; pivot check OK; causal violations {bad_causal}; "
          f"cut-at-T mismatches {bad_trunc}; cut-at-B+3 mismatches {bad_b3}")
    print(f"NM-B = 1: {sum(r['nmb'] for r in rows)}  ->  {OUT}")
    return 0 if (bad_causal == 0 and bad_trunc == 0 and bad_b3 == 0) else 1


if __name__ == "__main__":
    sys.exit(main())
