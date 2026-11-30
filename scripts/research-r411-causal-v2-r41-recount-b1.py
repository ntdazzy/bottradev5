#!/usr/bin/env python3
"""R411 vòng 41 — đếm lại NEW/REST sau sửa B1 (vùng phải chưa chết tại T). CHỈ ĐẾM, KHÔNG đọc kết quả lệnh.

Đặc tả: local/r411-causal-v2-r41/spec_engulf.md, luật (10) bản nháp 2:
  NEW <=> có vùng cùng vai, known_at <= ready_at, (không có dead_at hoặc dead_at > T), zone_low <= B <= zone_high.
Chỉ đọc hai file đếm do script vùng ghi ra (không có cột kết quả lệnh):
  local/r411-causal-v2-r41/engulf_zones.csv, engulf_flags.csv.
Đây là phép đếm độc lập để ghi số vào đặc tả. Script vùng chính vẫn phải được sửa và chạy lại đủ phép kiểm trước khi khóa.
Chạy: python -B scripts/research-r411-causal-v2-r41-recount-b1.py
Ghi: local/r411-causal-v2-r41/counts_b1.txt
"""
from __future__ import annotations

import calendar
import csv
import sys
import time
from collections import Counter
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "local/r411-causal-v2-r41"
ZONES = OUT / "engulf_zones.csv"
FLAGS = OUT / "engulf_flags.csv"
YEARS = ("2023", "2024", "2025", "2026")
SIDES = ("BUY", "SELL")
TFS = ("D1", "H4", "H1")
RANK = {"D1": 3, "H4": 2, "H1": 1}
FLAG_COLS = ("setup_id", "side", "B", "T", "ready_at", "year", "fresh_after_T", "in_base", "new", "zone_ids",
             "top_tf", "r40_nested_htf")
ZONE_COLS = ("zone_id", "tf", "side", "zone_low", "zone_high", "known_at", "dead_at", "touched_at")


def ts(x: str) -> int:
    return calendar.timegm(time.strptime(x, "%Y.%m.%d %H:%M:%S"))


def read_cols(path: Path, cols: tuple) -> list[dict]:
    with open(path, encoding="utf-8", newline="") as f:
        rd = csv.reader(f, delimiter=";")
        head = next(rd)
        ix = [head.index(k) for k in cols]
        return [dict(zip(cols, (r[i] for i in ix))) for r in rd if r]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    zones = read_cols(ZONES, ZONE_COLS)
    for z in zones:
        z["lo"], z["hi"] = float(z["zone_low"]), float(z["zone_high"])
        z["kn"] = ts(z["known_at"])
        z["dd"] = ts(z["dead_at"]) if z["dead_at"] else None
        z["tc"] = ts(z["touched_at"]) if z["touched_at"] else None
    zid = {z["zone_id"]: z for z in zones}
    rows = [r for r in read_cols(FLAGS, FLAG_COLS) if r["in_base"] == "1"]
    for r in rows:
        r["Bf"], r["rt"], r["tt"] = float(r["B"]), ts(r["ready_at"]), ts(r["T"])
        assert r["rt"] <= r["tt"]

    def hits(r, dead_ref: str):
        t_dead = r[dead_ref]
        return [z for z in zones if z["side"] == r["side"] and z["kn"] <= r["rt"]
                and (z["dd"] is None or z["dd"] > t_dead) and z["lo"] <= r["Bf"] <= z["hi"]]

    L = []
    P = L.append
    P("R411 vong 41 - dem lai sau sua B1 (vung chua chet tai T). CHI DEM, KHONG co ket qua lenh.")
    P(f"Chay luc {time.strftime('%Y-%m-%d %H:%M:%S')} (gio may). Doc: {ZONES.name}, {FLAGS.name} (chi cot gio/gia/nhan dang).")
    P("")

    v1 = {r["setup_id"]: hits(r, "rt") for r in rows}
    v2 = {r["setup_id"]: hits(r, "tt") for r in rows}
    bad_v1 = sum(1 for r in rows if (len(v1[r["setup_id"]]) > 0) != (r["new"] == "1"))
    bad_ids = sum(1 for r in rows if r["new"] == "1" and
                  sorted(z["zone_id"] for z in v1[r["setup_id"]]) != sorted(r["zone_ids"].split(",")))
    P(f"Kiem: tinh lai NEW ban 1 (chet so voi ready_at) tu file vung = cot new: lech {bad_v1}/{len(rows)}; "
      f"lech danh sach vung {bad_ids}")
    assert bad_v1 == 0 and bad_ids == 0
    sub = sum(1 for r in rows if v2[r["setup_id"]] and not v1[r["setup_id"]])
    assert sub == 0, "ban 2 phai la tap con cua ban 1"

    new1 = [r for r in rows if v1[r["setup_id"]]]
    new2 = [r for r in rows if v2[r["setup_id"]]]
    rest2 = [r for r in rows if not v2[r["setup_id"]]]
    moved = [r for r in new1 if not v2[r["setup_id"]]]
    P(f"BASE {len(rows)}; NEW ban 1 {len(new1)}; NEW ban 2 {len(new2)} ({len(new2) / len(rows):.1%}); "
      f"REST ban 2 {len(rest2)}; chuyen NEW -> REST {len(moved)}; chuyen REST -> NEW 0 (ban 2 la tap con)")
    P("")

    def top_tf(zs):
        return max((z["tf"] for z in zs), key=lambda x: RANK[x])

    P("== 1. Dong chuyen NEW -> REST (moi vung khop ban 1 da chet truoc/tai T) ==")
    P("nam x chieu (BUY/SELL): " + "; ".join(
        f"{y} {sum(1 for r in moved if r['year'] == y and r['side'] == 'BUY')}/"
        f"{sum(1 for r in moved if r['year'] == y and r['side'] == 'SELL')}" for y in YEARS))
    P("khung cao nhat ban 1: " + ", ".join(f"{tf} {sum(1 for r in moved if r['top_tf'] == tf)}" for tf in TFS))
    P("nam x chieu x khung cao nhat ban 1 (BUY/SELL):")
    for y in YEARS:
        P(f"  {y}: " + "; ".join(
            f"{tf} {sum(1 for r in moved if r['year'] == y and r['side'] == 'BUY' and r['top_tf'] == tf)}/"
            f"{sum(1 for r in moved if r['year'] == y and r['side'] == 'SELL' and r['top_tf'] == tf)}" for tf in TFS))
    gap_h = sorted((min(z["dd"] for z in v1[r["setup_id"]]) - r["rt"]) / 3600 for r in moved)
    if gap_h:
        P(f"gio tu ready_at toi lan chet som nhat cua vung khop: trung vi {gap_h[len(gap_h) // 2]:.0f}, "
          f"lon nhat {gap_h[-1]:.0f}")
    changed_top = sum(1 for r in new2 if top_tf(v2[r["setup_id"]]) != r["top_tf"])
    lost_some = sum(1 for r in new2 if len(v2[r["setup_id"]]) < len(v1[r["setup_id"]]))
    P(f"Dong NEW ban 2 mat it nhat 1 vung (nhung con vung khac): {lost_some}; doi khung cao nhat: {changed_top}")
    P("")

    P("== 2. NEW / REST ban 2 theo nam x chieu (so dong va ty le trong tap) ==")
    P("o          NEW   ty_le   REST   ty_le   BASE")
    cells = {}
    for y in YEARS:
        for s in SIDES:
            nn = sum(1 for r in new2 if r["year"] == y and r["side"] == s)
            nr = sum(1 for r in rest2 if r["year"] == y and r["side"] == s)
            cells[(y, s)] = (nn, nr)
            P(f"{y} {s:4s}  {nn:5d}  {nn / len(new2):6.1%}  {nr:5d}  {nr / len(rest2):6.1%}  {nn + nr:5d}")
    P("theo nam: " + "; ".join(f"{y} NEW {sum(cells[(y, s)][0] for s in SIDES)} / REST {sum(cells[(y, s)][1] for s in SIDES)}"
                               for y in YEARS))
    P("theo chieu: " + "; ".join(f"{s} NEW {sum(cells[(y, s)][0] for y in YEARS)} / REST {sum(cells[(y, s)][1] for y in YEARS)}"
                                 for s in SIDES))
    P(f"o nho nhat: NEW {min(v[0] for v in cells.values())}; REST {min(v[1] for v in cells.values())}")
    P("")

    P("== 3. NEW ban 2 theo khung cao nhat (ban 2) ==")
    for tf in TFS:
        P(f"  {tf}: " + ", ".join(f"{y} {sum(1 for r in new2 if r['year'] == y and top_tf(v2[r['setup_id']]) == tf)}"
                                  for y in YEARS) +
          f"; BUY {sum(1 for r in new2 if r['side'] == 'BUY' and top_tf(v2[r['setup_id']]) == tf)}"
          f" / SELL {sum(1 for r in new2 if r['side'] == 'SELL' and top_tf(v2[r['setup_id']]) == tf)}"
          f"; tong {sum(1 for r in new2 if top_tf(v2[r['setup_id']]) == tf)}")
    P("")

    P("== 4. Mo ta khac (ban 2) ==")
    fr = Counter(r["year"] for r in new2 if any(z["tc"] is None or z["tc"] > r["rt"] for z in v2[r["setup_id"]]))
    P("fresh_at_ready (vung khop ban 2 con Fresh tai ready_at): " +
      ", ".join(f"{y} {fr.get(y, 0)}/{sum(1 for r in new2 if r['year'] == y)}" for y in YEARS) +
      f"; gop {sum(fr.values())}/{len(new2)}")
    r40 = {r["setup_id"] for r in rows if r["r40_nested_htf"] == "1"}
    ids2 = {r["setup_id"] for r in new2}
    P(f"Trung NEW vong 40: R40 {len(r40)}; R41 ban 2 {len(ids2)}; ca hai {len(r40 & ids2)}; chi R41 {len(ids2 - r40)}; "
      f"chi R40 {len(r40 - ids2)}")
    P("")

    # Lỗi cài (d) "chết xét bằng nến chưa đóng tại T" (dead_at = giờ mở nến phá): dòng nào phép cắt tại T bắt được?
    period = {"D1": 86400, "H4": 14400, "H1": 3600}
    open_kill = [r for r in rows if any(z["dd"] is not None and z["dd"] - period[z["tf"]] <= r["tt"] < z["dd"]
                                        for z in v2[r["setup_id"]])]
    flip = [r for r in open_kill if all(z["dd"] is not None and z["dd"] - period[z["tf"]] <= r["tt"]
                                        for z in v2[r["setup_id"]])]
    P("== 4b. Kiem truoc phep cai loi (d) (chi dem) ==")
    P(f"Dong BASE co vung khop ban 2 bi nen pha da mo nhung chua dong tai T: {len(open_kill)}; "
      f"trong do co se doi thanh REST neu loi (d) xay ra: {len(flip)} (phep cat tai T phai bat duoc > 0)")
    P("")

    yc = Counter(r["year"] for r in new2)
    sc = Counter(r["side"] for r in new2)
    ok = len(new2) >= 150 and all(yc.get(y, 0) >= 30 for y in YEARS)
    P("== 5. Dieu kien du mau (muc 6.7) ==")
    P(f"NEW ban 2 {len(new2)} (can >= 150); theo nam {dict(sorted(yc.items()))} (moi nam can >= 30); "
      f"theo chieu {dict(sorted(sc.items()))} -> " + ("SAMPLE_OK" if ok else "INSUFFICIENT_SAMPLE"))
    (OUT / "counts_b1.txt").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    sys.exit(main())
