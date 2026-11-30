#!/usr/bin/env python3
"""Tổng hợp kết quả tick thật 2026 của lõi M15 causal-v2 (R411CausalTickVerify.mq5).

Đọc các file kết quả trong Common\\Files\\R411\\causal_v2_tick_*.csv và bản đồ
local\\r411-causal-v2-route\\run1\\tick_input_map.csv (hệ số rủi ro, setup_id).
In: số lệnh kiểm được, thiếu tick, R trung bình (thô và nhân hệ số rủi ro), sụt vốn,
BUY/SELL, so với kết quả nến M1 (ohlc_r), và kiểm lệnh có kích hoạt đúng phút T.
Dùng file v2 (dừng lỗ ghi theo giá tick thực). File v1 ghi mọi lệnh dừng lỗ đúng -1R nên báo lỗ nhẹ hơn.
Chỉ đọc; không gửi lệnh. Chạy: python -B scripts/research-r411-causal-v2-tick-summary.py
"""
from __future__ import annotations

import csv
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMMON = Path.home() / "AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411"
MAP = ROOT / "local/r411-causal-v2-route/run1/tick_input_map.csv"
RUNS = [("gốc", "causal_v2_tick_v2_d0_s0.csv"), ("trễ 250ms", "causal_v2_tick_v2_d250_s0.csv"),
        ("trễ 500ms", "causal_v2_tick_v2_d500_s0.csv"), ("trượt 0,05R", "causal_v2_tick_v2_d0_s005.csv"),
        ("trễ 500ms + trượt 0,05R", "causal_v2_tick_v2_d500_s005.csv")]


def read(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def max_dd(values: list[float]) -> float:
    eq = peak = dd = 0.0
    for v in values:
        eq += v
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
    return dd


def summarize(label: str, rows: list[dict], scale: dict[str, float]) -> str:
    ok = [r for r in rows if r["status"] in ("target", "stop", "timeout")]
    miss = sum(r["status"] == "missing" for r in rows)
    notrig = sum(r["status"] == "no_trigger" for r in rows)
    ok.sort(key=lambda r: int(r["id"]))
    rs = [float(r["tick_r"]) for r in ok]
    sc = [float(r["tick_r"]) * scale.get(r["id"], 1.0) for r in ok]
    buy = [float(r["tick_r"]) for r in ok if r["dir"] == "1"]
    sell = [float(r["tick_r"]) for r in ok if r["dir"] == "-1"]
    ohlc = [float(r["ohlc_r"]) for r in ok]
    win = sum(r["status"] == "target" for r in ok)
    stops = [float(r["tick_r"]) for r in ok if r["status"] == "stop"]
    n = len(ok)
    avg = lambda v: sum(v) / len(v) if v else float("nan")
    return (f"{label:<26} n={n:<4} thiếu_tick={miss:<2} không_kích_hoạt={notrig:<2} R={avg(rs):+.3f} "
            f"R_phanh={avg(sc):+.3f} thắng={100 * win / max(n, 1):.1f}% DD={max_dd(rs):.1f}R DD_phanh={max_dd(sc):.1f}R "
            f"BUY={avg(buy):+.3f}({len(buy)}) SELL={avg(sell):+.3f}({len(sell)}) nến_M1={avg(ohlc):+.3f} "
            f"dừng_lỗ_TB={avg(stops):+.3f}({len(stops)})")


def trigger_check(rows: list[dict], tmap: dict[str, dict]) -> str:
    early = late = inside = 0
    for r in rows:
        if r["status"] not in ("target", "stop", "timeout") or r["id"] not in tmap:
            continue
        t_entry = datetime.strptime(tmap[r["id"]]["T"], "%Y.%m.%d %H:%M:%S")
        trig = datetime(1970, 1, 1) + timedelta(milliseconds=int(r["trigger_msc"]))
        if trig < t_entry:
            early += 1
        elif trig >= t_entry + timedelta(seconds=60):
            late += 1
        else:
            inside += 1
    return f"kích hoạt trong phút T: {inside}, sớm hơn: {early}, muộn hơn: {late}"


def paired(base: list[dict], other: list[dict]) -> str:
    ok = ("target", "stop", "timeout")
    a = {r["id"]: r for r in base if r["status"] in ok}
    b = {r["id"]: r for r in other if r["status"] in ok}
    ids = sorted(set(a) & set(b), key=int)
    if not ids:
        return "so cặp: không có id chung"
    diff = sum(a[i]["status"] != b[i]["status"] for i in ids)
    ra = sum(float(a[i]["tick_r"]) for i in ids) / len(ids)
    rb = sum(float(b[i]["tick_r"]) for i in ids) / len(ids)
    return f"so cặp trên {len(ids)} id chung: gốc={ra:+.3f} kịch_bản={rb:+.3f} số_lệnh_đổi_kết_quả={diff}"


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    tmap = {r["id"]: r for r in read(MAP)}
    scale = {k: float(v["risk_scale"]) for k, v in tmap.items()}
    print("Tick thật 2026 — lõi M15 causal-v2 (benchmark: dừng lỗ 1 ATR5[i-1], mục tiêu 2R, 240 phút)")
    base = None
    for label, name in RUNS:
        p = COMMON / name
        if not p.exists():
            print(f"{label:<26} THIẾU FILE {name}")
            continue
        rows = read(p)
        print(summarize(label, rows, scale))
        if label == "gốc":
            base = rows
            print("  " + trigger_check(rows, tmap))
            for r in rows:
                if r["status"] not in ("target", "stop", "timeout"):
                    print(f"  id {r['id']}: {r['status']} T={tmap.get(r['id'], {}).get('T', '?')} nến_M1={r['ohlc_r']}")
        elif base is not None:
            print("  " + paired(base, rows))
    allres = COMMON / "causal_v2_tick_v2_all_d0_s0.csv"
    amap_path = ROOT / "local/r411-causal-v2-route/run1/tick_input_all_map.csv"
    if allres.exists() and amap_path.exists():
        amap = {r["id"]: r for r in read(amap_path)}
        rows = read(allres)
        print("Mọi ứng viên: " + trigger_check(rows, amap)
              + f", không kiểm được: {sum(r['status'] not in ('target', 'stop', 'timeout') for r in rows)}")
        groups: dict[str, list[float]] = {}
        for r in rows:
            if r["status"] not in ("target", "stop", "timeout"):
                continue
            key = amap.get(r["id"], {}).get("first_fail_reason", "?") or "KEPT"
            groups.setdefault(key, []).append(float(r["tick_r"]))
        print("Mọi ứng viên M15 có grade, 2026, tick gốc, theo lý do bị loại (KEPT = lõi):")
        for k, v in sorted(groups.items(), key=lambda kv: -len(kv[1])):
            print(f"  {k:<18} n={len(v):<4} R={sum(v) / len(v):+.3f}")
        allv = [x for v in groups.values() for x in v]
        print(f"  {'TẤT CẢ':<18} n={len(allv):<4} R={sum(allv) / len(allv):+.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
