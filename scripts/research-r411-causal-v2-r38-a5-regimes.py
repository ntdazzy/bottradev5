#!/usr/bin/env python
"""R411 doc 38 / A5 — regimes and classic dimensions on the causal M15 candidates.

Research only. No orders, no MT5, no git. Reads (read-only):
  local/r411-causal-v2-r38/joined.csv              (verified r38 joined table)
  Common/Files/BotVang/bars_XAUUSDm_M1_*.csv       (M1 Bid, via route.load_m1)
  Common/Files/R411/candles_XAUUSDm_D1.csv         (last row dropped, via route.load_htf)
  Common/Files/R411/causal_v2_tick_v2_all_d0_s0.csv + local/r411-causal-v2-route/run1/tick_input_all_map.csv
Writes only under local/r411-causal-v2-r38/:
  A5_cells.csv, A5-regimes-tables.md, A5_run_log.txt, A5_numbers.json

Causality: every grouping column is known at T (no post_ column is used to group or filter).
post_ columns appear only as outcomes / labels. Gross (spread-free) R is a counterfactual outcome
re-simulated with the route's own outcome function and spread set to 0.

The plan (bands, cuts, interactions, selection rule) is declared in PLAN below and was fixed
before any outcome table was computed.
"""
from __future__ import annotations

import csv
import importlib.util
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "local" / "r411-causal-v2-r38"
JOINED = OUT / "joined.csv"
TICK_MAP = ROOT / "local" / "r411-causal-v2-route" / "run1" / "tick_input_all_map.csv"

spec = importlib.util.spec_from_file_location("r411route", ROOT / "scripts" / "research-r411-causal-v2-route.py")
route = importlib.util.module_from_spec(spec)
sys.modules["r411route"] = route
spec.loader.exec_module(route)
COMMON = route.COMMON
TICK_RES = COMMON / "R411" / "causal_v2_tick_v2_all_d0_s0.csv"

YEARS = (2023, 2024, 2025, 2026)
SEED, REPS = 38, 2000
MIN_DISC = 30            # min discovery n for a band to be eligible as discovery best/worst

PLAN = {
    "populations": "CORE core_cb=1; GRADED grade_cb=1; ALL = all 4,897 M15 candidates",
    "tercile_cuts": "33.3/66.7 percentiles on DISCOVERY (2023+2024) rows of ALL; NaN excluded; "
                    "h1_atr_pct and d1_range_sofar_rel also exclude warmup_short=1 rows",
    "hour_blocks": "0 | 1 | 2-6 | 7-11 | 12-14 (US news) | 15-16 | 17-20 | 21 | 22 | 23 (server UTC+0)",
    "reopen": "minutes since first M1 bar after an M1 gap >= 30 min (daily break / weekend): 0-14 | 15-59 | >=60",
    "trend": "d1_trend_al, h4_trend_al (pivot(3) labels from feat_htf) and d1_ret20_al = sign(close[last closed D1] "
             "- close[20 D1 broker bars earlier]) x side",
    "burst": "route gate flag burst<0.90; and burst terciles (DISCOVERY ALL)",
    "road_r": "[0,1) | [1,2) route gate | [2,3) | [3,5) | [5,99) | none (99)",
    "spread": "spread_prev_R (decision, last closed minute): <0.05 | 0.05-0.10 | 0.10-0.20 | >=0.20",
    "gross": "re-simulate benchmark with spread=0 (route outcome); cost = net - gross",
    "stop": "zone_far_atr <0.5 | 0.5-1.0 | 1.0-1.5 | 1.5-2.5 | >=2.5 (>1 => 1-ATR stop inside B candle); "
            "zone_bodyfar_atr <=0.5 | 0.5-1.0 | >1.0; one counterfactual: stop at B-candle far wick, 2R, 240 min",
    "interactions": {
        "I1": "high vol (atr5_rel top tercile) x counter-trend (d1_trend_al=-1)",
        "I2": "side x D1 ret20 direction (SELL in rising D1 vs SELL in falling D1, BUY likewise)",
        "I3": "hours 21-23 and 0: gross vs net (is the late-hour weakness cost only?)",
        "I4": "US news hours 12-14 x high vol (atr5_rel top tercile)",
    },
    "selection": f"per partition x population: band with highest / lowest DISCOVERY mean (n_disc >= {MIN_DISC}); "
                 "effect = band mean - rest mean; survives if effect sign in 2025 and in 2026 equals DISCOVERY sign",
    "artifacts": "robustness set ALL_CLEAN = ALL minus fresh_after_T=1 minus rows whose T-minute M1 open is already "
                 "beyond B (gap entry)",
    "bootstrap": f"resample server days with replacement, numpy default_rng({SEED}) per cell, {REPS} reps, 2.5/97.5 pct",
    "win": "result_R > 0",
    "dd": "max drawdown of cumulative R, trades sorted by T (overlapping trades in GRADED/ALL: not an equity curve)",
}


def log(msg, fh=[]):
    line = time.strftime("%H:%M:%S ") + msg
    print(line, flush=True)
    fh.append(line)
    return fh


# ---------------------------------------------------------------- load
def load_joined():
    with open(JOINED, encoding="utf-8", newline="") as f:
        rd = csv.reader(f, delimiter=";")
        head = next(rd)
        rows = list(rd)
    cols = {k: [r[i] for r in rows] for i, k in enumerate(head)}
    return head, cols, len(rows)


def fnum(vals):
    return np.array([float(v) if v != "" else np.nan for v in vals], dtype=np.float64)


def main():
    t0 = time.time()
    head, C, N = load_joined()
    log(f"joined rows={N} cols={len(head)}")
    side = np.where(np.array(C["side"]) == "BUY", 1, -1)
    year = np.array(C["year"], dtype=int)
    T = np.array([route.pt(s) for s in C["T"]], dtype=np.int64)
    day = T // 86400
    B = fnum(C["B"])
    atr = fnum(C["atr_prev"])
    R = fnum(C["post_result_R"])
    core = np.array(C["core_cb"]) == "1"
    graded = np.array(C["grade_cb"]) == "1"
    allm = np.ones(N, bool)
    F = {k: fnum(C[k]) for k in ("atr5_rel", "h1_atr_pct", "d1_range_sofar_rel", "warmup_short", "hour", "dow",
                                  "burst", "road_r", "spread_prev_R", "zone_far_atr", "zone_bodyfar_atr",
                                  "d1_trend_al", "h4_trend_al", "fresh_after_T", "approach", "post_spread_R",
                                  "post_pen30_atr", "post_hit_zone_far", "post_mae_R", "post_mfe_R")}
    session = np.array(C["session"])
    ppath = np.array(C["post_path"])
    assert core.sum() == 1067 and graded.sum() == 2063 and np.all(graded[core])

    # ---------------- M1: verify outcome replica, gross outcome, reopen, T-minute open
    m1 = route.load_m1(COMMON)
    log(f"M1 loaded n={m1.n} ({time.time() - t0:.0f}s)")
    mi = np.searchsorted(m1.t, T)
    assert np.all(m1.t[mi] == T), "T not an M1 bar"

    class Obj:
        pass

    net_o, gro_o, wick_o = Obj(), Obj(), Obj()
    net_o.m1 = m1
    m1g = route.Bars("M1", m1.t, m1.o, m1.h, m1.l, m1.c, sp=np.zeros_like(m1.sp))
    gro_o.m1 = m1g
    Rre = np.empty(N)
    Rg = np.empty(N)
    Rw = np.full(N, np.nan)
    farw = F["zone_far_atr"] * atr
    for k in range(N):
        Rre[k] = route.Route.outcome(net_o, int(mi[k]), int(side[k]), float(B[k]), float(atr[k]))["result_R"]
        Rg[k] = route.Route.outcome(gro_o, int(mi[k]), int(side[k]), float(B[k]), float(atr[k]))["result_R"]
        # counterfactual: stop at far wick of B candle (BUY: fill - low_B = far + spread; SELL: high_B - B = far)
        rk = farw[k] + (float(m1.sp[mi[k]]) if side[k] > 0 else 0.0)
        if np.isfinite(rk) and rk > 0:
            Rw[k] = route.Route.outcome(net_o, int(mi[k]), int(side[k]), float(B[k]), float(rk))["result_R"]
    rep_err = float(np.nanmax(np.abs(Rre - R)))
    log(f"outcome replica max |diff| vs post_result_R = {rep_err:.2e}")
    assert rep_err < 2e-6, "route outcome replica does not reproduce post_result_R"
    gap = np.r_[True, np.diff(m1.t) >= 1800]
    last_gap_idx = np.maximum.accumulate(np.where(gap, np.arange(m1.n), 0))
    reopen_min = (T - m1.t[last_gap_idx[mi]]) / 60.0          # uses bar times <= T only
    openT = m1.o[mi]                                           # first tick of minute T (known at T)
    open_beyond = np.where(side > 0, openT < B, openT > B)
    del m1, m1g, net_o, gro_o
    log(f"gross + wick-stop outcomes done ({time.time() - t0:.0f}s)")

    # ---------------- D1 ret20 trend (closed broker D1 bars, last row dropped by load_htf)
    d1 = route.load_htf(COMMON, "D1")
    e = np.searchsorted(d1.ct, T, side="right")
    ret20 = np.full(N, np.nan)
    ok = e >= 21
    ret20[ok] = d1.c[e[ok] - 1] / d1.c[e[ok] - 21] - 1.0
    assert np.all(d1.ct[e[ok] - 1] <= T[ok])
    d1_ret_dir = np.where(np.isnan(ret20), np.nan, np.where(ret20 > 0, 1.0, -1.0))
    d1_ret_al = d1_ret_dir * side

    # ---------------- tick 2026 (graded candidates only)
    tick = np.full(N, np.nan)
    sid_ix = {s: i for i, s in enumerate(C["setup_id"])}
    with open(TICK_MAP, encoding="utf-8") as f:
        mp = {r["id"]: r for r in csv.DictReader(f, delimiter=";")}
    n_tick_rows = n_tick_ok = n_tick_T_bad = 0
    with open(TICK_RES, encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter=";"):
            n_tick_rows += 1
            m = mp[r["id"]]
            k = sid_ix.get(m["setup_id"])
            if k is None:
                continue
            if route.pt(m["T"]) != T[k]:
                n_tick_T_bad += 1
                continue
            if r["status"] != "missing":
                tick[k] = float(r["tick_r"])
                n_tick_ok += 1
    log(f"tick rows={n_tick_rows} joined_ok={n_tick_ok} T_mismatch={n_tick_T_bad}")

    # ---------------- cuts on DISCOVERY of ALL
    disc = (year == 2023) | (year == 2024)
    warm = F["warmup_short"] == 1
    cuts = {}
    for k in ("atr5_rel", "h1_atr_pct", "d1_range_sofar_rel", "burst"):
        sel = disc & np.isfinite(F[k])
        if k in ("h1_atr_pct", "d1_range_sofar_rel"):
            sel &= ~warm
        cuts[k] = [float(x) for x in np.percentile(F[k][sel], [100 / 3, 200 / 3])]
    log("cuts " + json.dumps(cuts))

    def terc(k, excl_warm=False):
        v = F[k]
        lo, hi = cuts[k]
        base = np.isfinite(v) & (~warm if excl_warm else True)
        return [(f"thấp <{lo:.3f}", base & (v < lo)), (f"vừa {lo:.3f}–{hi:.3f}", base & (v >= lo) & (v < hi)),
                (f"cao ≥{hi:.3f}", base & (v >= hi))]

    hr = F["hour"]
    hblocks = [("0h", hr == 0), ("1h", hr == 1), ("2–6h", (hr >= 2) & (hr <= 6)), ("7–11h", (hr >= 7) & (hr <= 11)),
               ("12–14h (tin Mỹ)", (hr >= 12) & (hr <= 14)), ("15–16h", (hr >= 15) & (hr <= 16)),
               ("17–20h", (hr >= 17) & (hr <= 20)), ("21h", hr == 21), ("22h", hr == 22), ("23h", hr == 23)]
    dnames = {0: "Thứ Hai", 1: "Thứ Ba", 2: "Thứ Tư", 3: "Thứ Năm", 4: "Thứ Sáu", 6: "Chủ nhật"}
    dows = [(dnames[d], F["dow"] == d) for d in (0, 1, 2, 3, 4, 6)]
    sess = [(s, session == s) for s in ("ASIA", "LONDON", "NY", "LATE")]
    reop = [("0–14 phút", reopen_min < 15), ("15–59 phút", (reopen_min >= 15) & (reopen_min < 60)),
            ("≥60 phút", reopen_min >= 60)]
    buy, sell = side > 0, side < 0

    def side_al(al):
        out = []
        for sn, sm in (("BUY", buy), ("SELL", sell)):
            for lab, v in (("thuận", 1), ("trung tính", 0), ("ngược", -1)):
                out.append((f"{sn} {lab}", sm & (al == v)))
        return out

    def side_ret():
        return [("BUY · D1 20 nến lên (thuận)", buy & (d1_ret_dir == 1)),
                ("BUY · D1 20 nến xuống (ngược)", buy & (d1_ret_dir == -1)),
                ("SELL · D1 20 nến xuống (thuận)", sell & (d1_ret_dir == -1)),
                ("SELL · D1 20 nến lên (ngược)", sell & (d1_ret_dir == 1))]

    bv = F["burst"]
    rr = F["road_r"]
    sp = F["spread_prev_R"]
    zf = F["zone_far_atr"]
    zb = F["zone_bodyfar_atr"]
    a5hi = F["atr5_rel"] >= cuts["atr5_rel"][1]
    news = (hr >= 12) & (hr <= 14)
    d1c = F["d1_trend_al"] == -1
    partitions = [
        # key, group, title, bands
        ("vol_atr5", "a", "atr5_rel (ATR5 / trung vị 5 ngày)", terc("atr5_rel")),
        ("vol_h1pct", "a", "h1_atr_pct (phân vị ATR H1 trong 60 ngày; bỏ warmup)", terc("h1_atr_pct", True)),
        ("vol_d1sofar", "a", "d1_range_sofar_rel (biên độ ngày tới T / ATR D1; bỏ warmup)",
         terc("d1_range_sofar_rel", True)),
        ("session", "b", "Phiên (giờ máy chủ)", sess),
        ("hour", "b", "Khối giờ", hblocks),
        ("dow", "b", "Thứ trong tuần", dows),
        ("reopen", "b", "Phút từ lúc mở lại sau khoảng nghỉ ≥ 30 phút", reop),
        ("side", "c", "Chiều lệnh", [("BUY", buy), ("SELL", sell)]),
        ("side_d1", "c", "Chiều × xu hướng D1 (pivot, d1_trend_al)", side_al(F["d1_trend_al"])),
        ("side_h4", "c", "Chiều × xu hướng H4 (pivot, h4_trend_al)", side_al(F["h4_trend_al"])),
        ("side_ret", "c", "I2: chiều × hướng D1 20 nến (giá đóng)", side_ret()),
        ("al_d1", "c", "Thuận/ngược xu hướng D1 pivot (gộp hai chiều)", [("thuận", F["d1_trend_al"] == 1),
                                                                         ("trung tính", F["d1_trend_al"] == 0),
                                                                         ("ngược", F["d1_trend_al"] == -1)]),
        ("al_h4", "c", "Thuận/ngược xu hướng H4 pivot (gộp hai chiều)", [("thuận", F["h4_trend_al"] == 1),
                                                                         ("trung tính", F["h4_trend_al"] == 0),
                                                                         ("ngược", F["h4_trend_al"] == -1)]),
        ("al_ret", "c", "Thuận/ngược hướng D1 20 nến (gộp hai chiều)", [("thuận", d1_ret_al == 1),
                                                                        ("ngược", d1_ret_al == -1)]),
        ("burst_gate", "d", "Burst so với cổng 0,90", [("burst <0,90 (cổng loại)", bv < 0.90),
                                                      ("burst ≥0,90", bv >= 0.90)]),
        ("burst_terc", "d", "Burst (r6/r24) theo tam phân vị", terc("burst")),
        ("road", "d", "Khoảng tới cản road_r (R)", [("<1R", rr < 1), ("1–2R (cổng loại)", (rr >= 1) & (rr < 2)),
                                                   ("2–3R", (rr >= 2) & (rr < 3)), ("3–5R", (rr >= 3) & (rr < 5)),
                                                   ("5–99R", (rr >= 5) & (rr < 98.9)), ("không có cản", rr >= 98.9)]),
        ("spread", "e", "Spread phút đã đóng cuối (spread_prev_R)", [("<0,05", sp < 0.05),
                                                                     ("0,05–0,10", (sp >= 0.05) & (sp < 0.10)),
                                                                     ("0,10–0,20", (sp >= 0.10) & (sp < 0.20)),
                                                                     ("≥0,20", sp >= 0.20)]),
        ("zfar", "f", "zone_far_atr (B tới râu xa nến B / ATR5)", [("<0,5", zf < 0.5), ("0,5–1,0", (zf >= 0.5) & (zf < 1)),
                                                                   ("1,0–1,5", (zf >= 1) & (zf < 1.5)),
                                                                   ("1,5–2,5", (zf >= 1.5) & (zf < 2.5)),
                                                                   ("≥2,5", zf >= 2.5)]),
        ("zfar_in", "f", "Dừng lỗ 1 ATR nằm trong nến B?", [("zone_far ≤1 (dừng lỗ ngoài nến B)", zf <= 1),
                                                            ("zone_far >1 (dừng lỗ trong nến B)", zf > 1)]),
        ("zbody", "f", "zone_bodyfar_atr (B tới mép thân xa / ATR5)", [("≤0,5", zb <= 0.5),
                                                                       ("0,5–1,0", (zb > 0.5) & (zb <= 1)),
                                                                       (">1,0", zb > 1)]),
        ("I1", "i", "I1: vol cao × ngược xu hướng D1", [("vol cao & D1 ngược", a5hi & d1c),
                                                        ("vol cao & D1 không ngược", a5hi & ~d1c & np.isfinite(F["d1_trend_al"])),
                                                        ("vol không cao & D1 ngược", ~a5hi & d1c),
                                                        ("vol không cao & D1 không ngược", ~a5hi & ~d1c & np.isfinite(F["d1_trend_al"]))]),
        ("I4", "i", "I4: giờ tin Mỹ 12–14h × vol cao", [("12–14h & vol cao", news & a5hi), ("12–14h & vol không cao", news & ~a5hi),
                                                        ("ngoài 12–14h & vol cao", ~news & a5hi),
                                                        ("ngoài 12–14h & vol không cao", ~news & ~a5hi)]),
    ]
    PB = {key: bands for key, grp, title, bands in partitions}
    clean = allm & (F["fresh_after_T"] != 1) & ~open_beyond
    pops = [("CORE", core), ("GRADED", graded), ("ALL", allm)]
    periods = [("2023", year == 2023), ("2024", year == 2024), ("2025", year == 2025), ("2026", year == 2026),
               ("D", disc), ("all", allm)]

    # ---------------- stats
    def cell(mask, val):
        idx = np.flatnonzero(mask & np.isfinite(val))
        n = len(idx)
        if n == 0:
            return {"n": 0}
        r = val[idx]
        o = np.argsort(T[idx], kind="stable")
        cum = np.cumsum(r[o])
        peak = np.maximum.accumulate(np.maximum(cum, 0.0))
        dd = float((peak - cum).max())
        ud, inv = np.unique(day[idx], return_inverse=True)
        sums = np.bincount(inv, weights=r)
        cnt = np.bincount(inv).astype(float)
        if len(ud) >= 2:
            rng = np.random.default_rng(SEED)
            b = rng.integers(0, len(ud), size=(REPS, len(ud)))
            bm = sums[b].sum(1) / cnt[b].sum(1)
            lo, hi = (float(x) for x in np.percentile(bm, [2.5, 97.5]))
        else:
            lo = hi = float("nan")
        return {"n": n, "mean": float(r.mean()), "win": float((r > 0).mean()), "dd": dd, "lo": lo, "hi": hi,
                "sum": float(r.sum())}

    cells = []           # flat rows for CSV
    n_groups = 0

    def run_partition(key, grp, title, bands, val, pops_, tag):
        nonlocal n_groups
        res = {}
        for pn, pm in pops_:
            res[pn] = {}
            for lab, bm in bands:
                n_groups += 1
                res[pn][lab] = {}
                for per, perm in periods:
                    c = cell(pm & bm & perm, val)
                    res[pn][lab][per] = c
                    cells.append({"tag": tag, "part": key, "pop": pn, "band": lab, "period": per, **c})
                # effect vs rest per period
                for per, perm in periods:
                    rest = pm & ~bm & perm & np.isfinite(val)
                    inb = pm & bm & perm & np.isfinite(val)
                    if inb.sum() and rest.sum():
                        res[pn][lab][per]["eff"] = float(val[inb].mean() - val[rest].mean())
        return res

    results = {}
    for key, grp, title, bands in partitions:
        results[key] = run_partition(key, grp, title, bands, R, pops, "net")
    log(f"net partitions done, groups={n_groups} ({time.time() - t0:.0f}s)")

    # gross tables (e) + I3
    gross_parts = [("g_total", "Toàn bộ", [("toàn bộ", allm)]),
                   ("g_side", "Chiều lệnh", [("BUY", buy), ("SELL", sell)]),
                   ("g_hour", "Khối giờ (I3)", hblocks),
                   ("g_spread", "Spread phút trước", PB["spread"])]
    gross = {}
    for key, title, bands in gross_parts:
        gross[key] = {"net": run_partition(key, "e", title, bands, R, pops, "net_dup") if key != "g_total" else None,
                      "gross": run_partition(key, "e", title, bands, Rg, pops, "gross")}
    gross["g_total"]["net"] = run_partition("g_total", "e", "Toàn bộ", [("toàn bộ", allm)], R, pops, "net_dup")
    # POST-HOC mechanism checks (added after seeing the net tables; not used for selection)
    posthoc_parts = [("ph_atr5", "Gross theo atr5_rel (kiểm cơ chế, thêm sau khi xem)", PB["vol_atr5"]),
                     ("ph_side_ret", "Gross theo chiều × D1 20 nến (kiểm cơ chế, thêm sau khi xem)", PB["side_ret"]),
                     ("ph_session", "Gross theo phiên (kiểm cơ chế, thêm sau khi xem)", PB["session"])]
    for key, title, bands in posthoc_parts:
        gross[key] = {"net": run_partition(key, "e", title, bands, R, pops, "net_dup"),
                      "gross": run_partition(key, "e", title, bands, Rg, pops, "gross_posthoc")}
    gross_parts = gross_parts + posthoc_parts
    # wick-stop counterfactual by zone_far band
    wick = run_partition("zfar_wick", "f", "Dừng lỗ ở râu xa nến B", PB["zfar"], Rw, pops, "wickstop")
    # clean robustness for selected partitions
    clean_res = {}
    for key, grp, title, bands in partitions:
        clean_res[key] = run_partition(key, grp, title, bands, R, [("ALL_CLEAN", clean)], "clean")
    log(f"gross/wick/clean done, groups={n_groups} ({time.time() - t0:.0f}s)")

    # tick 2026 (GRADED / CORE rows with tick result)
    tick_res = {}
    for key, grp, title, bands in partitions:
        tick_res[key] = {}
        for pn, pm in (("CORE", core), ("GRADED", graded)):
            tick_res[key][pn] = {}
            for lab, bm in bands:
                msk = pm & bm & (year == 2026) & np.isfinite(tick)
                n = int(msk.sum())
                if n:
                    tick_res[key][pn][lab] = {"n": n, "tick": float(tick[msk].mean()), "candle": float(R[msk].mean()),
                                              "rest_tick": float(tick[pm & ~bm & (year == 2026) & np.isfinite(tick)].mean())
                                              if (pm & ~bm & (year == 2026) & np.isfinite(tick)).sum() else float("nan")}
                else:
                    tick_res[key][pn][lab] = {"n": 0}

    # ---------------- discovery selection -> validation / holdout
    sel_rows = []
    for key, grp, title, bands in partitions:
        for pn, _ in pops:
            cand = [(lab, results[key][pn][lab]) for lab, _ in bands
                    if results[key][pn][lab]["D"].get("n", 0) >= MIN_DISC and "eff" in results[key][pn][lab]["D"]]
            if len(cand) < 2:
                continue
            best = max(cand, key=lambda x: x[1]["D"]["mean"])
            worst = min(cand, key=lambda x: x[1]["D"]["mean"])
            for which, (lab, rs) in (("tốt nhất", best), ("tệ nhất", worst)):
                eD = rs["D"]["eff"]
                eV = rs["2025"].get("eff", float("nan"))
                eH = rs["2026"].get("eff", float("nan"))
                surv = (np.sign(eV) == np.sign(eD)) and (np.sign(eH) == np.sign(eD))
                sign4 = [np.sign(rs[y].get("eff", float("nan"))) for y in ("2023", "2024", "2025", "2026")]
                same4 = all(s == sign4[0] and s != 0 for s in sign4)
                tk = tick_res[key].get(pn, {}).get(lab, {}) if pn in ("CORE", "GRADED") else {}
                sel_rows.append({"part": key, "pop": pn, "which": which, "band": lab, "effD": eD, "effV": eV,
                                 "effH": eH, "survive": bool(surv), "same4": bool(same4),
                                 "mD": rs["D"]["mean"], "mV": rs["2025"].get("mean", float("nan")),
                                 "mH": rs["2026"].get("mean", float("nan")), "nD": rs["D"]["n"],
                                 "nV": rs["2025"].get("n", 0), "nH": rs["2026"].get("n", 0),
                                 "tick": tk.get("tick", float("nan")), "tick_rest": tk.get("rest_tick", float("nan")),
                                 "tick_n": tk.get("n", 0)})
    # unique comparisons: in a 2-band partition best and worst are the same comparison
    seen = set()
    n_sel_unique = n_surv_unique = 0
    for r in sel_rows:
        nb = len(PB[r["part"]])
        k = (r["part"], r["pop"]) if nb == 2 else (r["part"], r["pop"], r["band"])
        if k in seen:
            continue
        seen.add(k)
        n_sel_unique += 1
        n_surv_unique += int(r["survive"])
    n_sel = len(sel_rows)
    n_surv = sum(r["survive"] for r in sel_rows)
    log(f"selections={n_sel} survive={n_surv}")

    # sign consistency of band-vs-rest effect across 4 years (all bands)
    cons = []
    for key, grp, title, bands in partitions:
        for pn, _ in pops:
            for lab, _ in bands:
                rs = results[key][pn][lab]
                ef = [rs[y].get("eff", float("nan")) for y in ("2023", "2024", "2025", "2026")]
                ns = [rs[y].get("n", 0) for y in ("2023", "2024", "2025", "2026")]
                if min(ns) >= 20 and all(np.isfinite(ef)):
                    s = np.sign(ef)
                    if np.all(s == s[0]):
                        cons.append({"part": key, "pop": pn, "band": lab, "eff": ef, "n": ns,
                                     "means": [rs[y]["mean"] for y in ("2023", "2024", "2025", "2026")]})
    n_cons_elig = sum(1 for key, _, _, bands in partitions for pn, _ in pops for lab, _ in bands
                      if min(results[key][pn][lab][y].get("n", 0) for y in ("2023", "2024", "2025", "2026")) >= 20)

    # (f) diagnostics: label shares by zone_far band
    fdiag = {}
    for pn, pm in pops:
        fdiag[pn] = {}
        for lab, bm in PB["zfar"]:
            for per, perm in periods:
                msk = pm & bm & perm
                n = int(msk.sum())
                if not n:
                    continue
                slm = msk & (R <= -0.999)
                inside_held = slm & (F["post_pen30_atr"] < zf)
                fdiag[pn].setdefault(lab, {})[per] = {
                    "n": n, "stop_fast": float((ppath[msk] == "STOP_FAST").mean()),
                    "stop_react": float((ppath[msk] == "STOP_REACT").mean()),
                    "sl_share": float(slm.sum() / n),
                    "sl_far_held": float(inside_held.sum() / max(slm.sum(), 1)),
                    "hit_far": float(np.nanmean(F["post_hit_zone_far"][msk])),
                    "spread_cost": float(np.nanmean(F["post_spread_R"][msk])),
                    "loss_sum": float(R[msk & (R < 0)].sum()),
                }
        # share of all loss R by band (all years)
    loss_share = {}
    for pn, pm in pops:
        tot = R[pm & (R < 0)].sum()
        loss_share[pn] = {lab: float(R[pm & bm & (R < 0)].sum() / tot) for lab, bm in PB["zfar"]}
        loss_share[pn]["_n_share"] = {lab: float((pm & bm).sum() / pm.sum()) for lab, bm in PB["zfar"]}

    # artifacts by hour block
    art = {}
    for lab, bm in hblocks:
        art[lab] = {"n_all": int(bm.sum()), "fresh_after_T": int((bm & (F["fresh_after_T"] == 1)).sum()),
                    "open_beyond": int((bm & open_beyond).sum()),
                    "sp_prev_med": float(np.nanmedian(sp[bm])) if bm.sum() else float("nan"),
                    "post_sp_med": float(np.nanmedian(F["post_spread_R"][bm])) if bm.sum() else float("nan"),
                    "reopen15": int((bm & (reopen_min < 15)).sum()),
                    "post_sp_mean": float(np.nanmean(F["post_spread_R"][bm])) if bm.sum() else float("nan"),
                    "cost_mean": float(np.mean(Rg[bm] - R[bm])) if bm.sum() else float("nan"),
                    "post_sp_p90": float(np.nanpercentile(F["post_spread_R"][bm], 90)) if bm.sum() else float("nan")}
    # labels by side (post_ only as outcome description)
    side_lab = {}
    pth = fnum(C["post_through"])
    for pn, pm in pops:
        side_lab[pn] = {}
        for sn, sm in (("BUY", buy), ("SELL", sell)):
            for per, perm in periods:
                msk = pm & sm & perm
                if msk.sum():
                    side_lab[pn][f"{sn}_{per}"] = {
                        "n": int(msk.sum()), "through": float(np.nanmean(pth[msk])),
                        "stop_fast": float((ppath[msk] == "STOP_FAST").mean()),
                        "R_through0": float(R[msk & (pth == 0)].mean()) if (msk & (pth == 0)).sum() else float("nan"),
                        "R_through1": float(R[msk & (pth == 1)].mean()) if (msk & (pth == 1)).sum() else float("nan"),
                        "gross": float(Rg[msk].mean()), "pen30": float(np.nanmedian(F["post_pen30_atr"][msk]))}
    # reopen-gap share per hour already in art; atr5 tercile cost
    vol_cost = {}
    for lab, bm in PB["vol_atr5"]:
        for pn, pm in pops:
            msk = pm & bm
            vol_cost[f"{pn}|{lab}"] = {"post_sp_mean": float(np.nanmean(F["post_spread_R"][msk])),
                                      "cost_mean": float(np.mean(Rg[msk] - R[msk]))}
    art_tot = {"open_beyond": int(open_beyond.sum()), "fresh_after_T": int((F["fresh_after_T"] == 1).sum()),
               "clean_n": int(clean.sum()), "open_beyond_core": int((open_beyond & core).sum()),
               "open_beyond_graded": int((open_beyond & graded).sum())}

    # BUY - SELL difference within alignment (c)
    bs = {}
    for lab_al, al_src in (("d1", F["d1_trend_al"]), ("h4", F["h4_trend_al"]), ("ret20", d1_ret_al)):
        bs[lab_al] = {}
        for pn, pm in pops:
            bs[lab_al][pn] = {}
            for v, vn in ((1, "thuận"), (0, "trung tính"), (-1, "ngược")):
                row = {}
                for per, perm in periods:
                    mb = pm & buy & (al_src == v) & perm
                    ms = pm & sell & (al_src == v) & perm
                    if mb.sum() >= 1 and ms.sum() >= 1:
                        row[per] = (float(R[mb].mean()), int(mb.sum()), float(R[ms].mean()), int(ms.sum()))
                bs[lab_al][pn][vn] = row
    # how often is each side aligned with D1 ret20, per year
    align_share = {}
    for pn, pm in pops:
        align_share[pn] = {}
        for per, perm in periods[:4]:
            for sn, sm in (("BUY", buy), ("SELL", sell)):
                msk = pm & sm & perm & np.isfinite(d1_ret_al)
                align_share[pn][f"{per}_{sn}"] = (float((d1_ret_al[msk] == 1).mean()) if msk.sum() else float("nan"),
                                                  int(msk.sum()))

    # tick totals per population
    tick_tot = {pn: {"n": int((pm & (year == 2026) & np.isfinite(tick)).sum()),
                     "tick": float(np.nanmean(np.where(pm & (year == 2026), tick, np.nan))),
                     "candle": float(R[pm & (year == 2026) & np.isfinite(tick)].mean())}
                for pn, pm in (("CORE", core), ("GRADED", graded))}

    # ---------------- write outputs
    with open(OUT / "A5_cells.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["tag", "part", "pop", "band", "period", "n", "mean", "win", "dd", "lo", "hi", "eff_vs_rest"])
        for c in cells:
            w.writerow([c["tag"], c["part"], c["pop"], c["band"], c["period"], c.get("n", 0),
                        *(f"{c[k]:.4f}" if k in c and np.isfinite(c[k]) else "" for k in ("mean", "win", "dd", "lo", "hi")),
                        ""])
    numbers = {"plan": PLAN, "cuts": cuts, "replica_err": rep_err, "n_groups": n_groups, "n_sel": n_sel,
               "n_sel_unique": n_sel_unique, "n_surv_unique": n_surv_unique, "side_lab": side_lab,
               "vol_cost": vol_cost, "n_partitions": len(partitions),
               "n_surv": n_surv, "n_cons_elig": n_cons_elig, "n_cons": len(cons), "selections": sel_rows,
               "consistent": cons, "art": art, "art_tot": art_tot, "tick_tot": tick_tot, "loss_share": loss_share,
               "align_share": align_share, "tick_rows": [n_tick_rows, n_tick_ok, n_tick_T_bad],
               "warmup_rows": int(warm.sum()), "d1_trend_nan": int(np.isnan(F["d1_trend_al"]).sum()),
               "ret20_nan": int(np.isnan(d1_ret_al).sum())}
    with open(OUT / "A5_numbers.json", "w", encoding="utf-8") as f:
        json.dump({"numbers": numbers, "results": results, "gross": gross, "wick": wick, "clean": clean_res,
                   "tick": tick_res, "fdiag": fdiag, "bs": bs}, f, ensure_ascii=False, indent=1, default=float)
    write_tables(partitions, results, gross, gross_parts, wick, clean_res, tick_res, fdiag, numbers)
    log(f"done ({time.time() - t0:.0f}s)")
    (OUT / "A5_run_log.txt").write_text("\n".join(log("end")), encoding="utf-8")


# ---------------------------------------------------------------- markdown appendix
def vn(x, d=3, sign=True):
    if x is None or not np.isfinite(x):
        return "–"
    s = f"{x:+.{d}f}" if sign else f"{x:.{d}f}"
    return s.replace("-", "−").replace(".", ",")


def full_cell(c):
    if not c or c.get("n", 0) == 0:
        return "–"
    return (f"{vn(c['mean'])} ({c['n']})<br>{c['win'] * 100:.0f}% · DD {vn(c['dd'], 1, False)}"
            f"<br>[{vn(c['lo'], 2)}; {vn(c['hi'], 2)}]")


def table(title, res, bands, pops_order, extra=None):
    out = [f"**{title}**", "",
           "| Nhóm | Dải | 2023 | 2024 | 2025 | 2026 | Cả kỳ | Hiệu ứng so phần còn lại 23/24/25/26 |",
           "|---|---|---|---|---|---|---|---|"]
    for pn in pops_order:
        if pn not in res:
            continue
        for lab in bands:
            rs = res[pn][lab]
            effs = " / ".join(vn(rs[y].get("eff"), 2) for y in ("2023", "2024", "2025", "2026"))
            out.append(f"| {pn} | {lab} | " + " | ".join(full_cell(rs[y]) for y in ("2023", "2024", "2025", "2026", "all"))
                       + f" | {effs} |")
    out.append("")
    return out


def write_tables(partitions, results, gross, gross_parts, wick, clean_res, tick_res, fdiag, numbers):
    L = ["# A5 — phụ lục: bảng đầy đủ theo năm", "",
         "Mỗi ô: R trung bình (số lệnh) · tỷ lệ thắng · sụt vốn lớn nhất (R, xếp theo T) · khoảng tin cậy 95% "
         "(bootstrap theo ngày, seed 38, 2.000 lần).",
         "Cột cuối: R trung bình của dải trừ R trung bình phần còn lại của cùng nhóm, từng năm.",
         "GRADED và ALL có lệnh chồng thời gian, nên sụt vốn chỉ để so, không phải đường vốn thật.",
         f"Ngưỡng tam phân vị (khám phá 2023–2024, nhóm ALL): {json.dumps(numbers['cuts'])}", ""]
    grp_title = {"a": "(a) Biến động", "b": "(b) Thời gian", "c": "(c) Chiều lệnh và xu hướng HTF",
                 "d": "(d) Burst và cản", "e": "(e) Spread", "f": "(f) Dừng lỗ so với nến B", "i": "Tương tác khai báo trước"}
    last = None
    for key, grp, title, bands in partitions:
        if grp != last:
            L += [f"## {grp_title[grp]}", ""]
            last = grp
        L += table(title, results[key], [b for b, _ in bands], ("CORE", "GRADED", "ALL"))
        L += table(title + " — ALL_CLEAN (bỏ phá A cùng phút và phút mở đã vượt B)", clean_res[key],
                   [b for b, _ in bands], ("ALL_CLEAN",))
        tk = tick_res[key]
        L += [f"*Tick thật 2026 — {title}* (tick R / nến R trên cùng lệnh, n)", "",
              "| Nhóm | Dải | n | Tick R | Nến R | Tick R phần còn lại |", "|---|---|---|---|---|---|"]
        for pn in ("CORE", "GRADED"):
            for lab, _ in bands:
                c = tk[pn][lab]
                if c.get("n"):
                    L.append(f"| {pn} | {lab} | {c['n']} | {vn(c['tick'])} | {vn(c['candle'])} | {vn(c['rest_tick'])} |")
        L.append("")
    L += ["## (e) Kết quả không spread (gross) so với có spread (net)", ""]
    for key, title, bands in gross_parts:
        L += table(f"{title} — NET", gross[key]["net"], [b for b, _ in bands], ("CORE", "GRADED", "ALL"))
        L += table(f"{title} — GROSS (spread = 0)", gross[key]["gross"], [b for b, _ in bands], ("CORE", "GRADED", "ALL"))
    L += ["## (f) Phản thực: dừng lỗ đặt ở râu xa nến B, chốt lời 2R, 240 phút", ""]
    L += table("Dừng lỗ râu xa theo dải zone_far_atr", wick, [b for b, _ in dict((k, b) for k, _, _, b in partitions)["zfar"]],
               ("CORE", "GRADED", "ALL"))
    L += ["## (f) Nhãn sau T theo dải zone_far_atr", "",
          "| Nhóm | Dải | Kỳ | n | % dừng lỗ | % STOP_FAST | % STOP_REACT | % lệnh dừng lỗ mà râu xa còn giữ 30 phút | % chạm râu xa trước khi thoát | spread phút T (R) |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for pn in ("CORE", "GRADED", "ALL"):
        for lab, d in fdiag[pn].items():
            for per in ("2023", "2024", "2025", "2026", "all"):
                c = d.get(per)
                if c:
                    L.append(f"| {pn} | {lab} | {per} | {c['n']} | {c['sl_share'] * 100:.0f}% | {c['stop_fast'] * 100:.0f}% | "
                             f"{c['stop_react'] * 100:.0f}% | {c['sl_far_held'] * 100:.0f}% | {c['hit_far'] * 100:.0f}% | "
                             f"{vn(c['spread_cost'], 3, False)} |")
    L.append("")
    (OUT / "A5-regimes-tables.md").write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    main()
