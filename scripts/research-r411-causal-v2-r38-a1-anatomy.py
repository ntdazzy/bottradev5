#!/usr/bin/env python3
"""R411 r38 A1 - anatomy of losers vs winners on the causal M15 candidate table (research only).

Doc 38 task A1. Offline research, never sends orders, never changes the route or the detector.
Input : local/r411-causal-v2-r38/joined.csv (4,897 M15 candidates, verified causal feature table)
        + M1 Bid bars (BotVang) only for a few entry-minute labels (all post_, never used as filters)
        + one new causal feature prev_close_dist_atr (close of the last CLOSED M1 bar vs B).
Output: local/r411-causal-v2-r38/A1-anatomy.md, A1_leaves.csv, A1_smd.csv, A1_results.json

Rules
  - Decision features = columns without the post_ prefix (known at T). post_ columns are labels only.
  - Split: DISCOVERY 2023+2024, VALIDATION 2025, HOLDOUT 2026 (Jan-Sep). Splits and leaves are chosen on
    DISCOVERY only, then reported unchanged in 2025 and 2026.
  - Every result table: per year n, mean R, win rate, max drawdown (R, trades in T order),
    95% CI = bootstrap resampling DAYS (numpy default_rng(38), 2000 reps).
  - No threshold tuning: split points are the DISCOVERY terciles of each feature (or the midpoints of
    a feature with <= 3 distinct values).

Usage: python -B scripts/research-r411-causal-v2-r38-a1-anatomy.py
"""
from __future__ import annotations

import csv
import importlib.util
import json
import os
import sys
import time as _time
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "local" / "r411-causal-v2-r38"
JOINED = OUT / "joined.csv"
COMMON = Path(os.environ.get("APPDATA", "")) / "MetaQuotes" / "Terminal" / "Common" / "Files"
YEARS = (2023, 2024, 2025, 2026)
DISC = (2023, 2024)
SEED = 38
NBOOT = 2000
MIN_LEAF = 100
N_NULL = 200
TOPK_REPL = 50
CLASSES = ("WIN", "STOP_FAST", "STOP_REACT", "STOP_SLOW", "TIMEOUT")
T0 = _time.time()

# ---------------------------------------------------------------- feature lists (decision, known at T)
# Raw price-level columns (A, B, close5_prev, open5_i, road_level, road_dist, atr_prev, ext_since_Abreak,
# sp_prev, fill_proxy, atr_h1, and the burst inputs r6 / r24 = mean M5 range in PRICE units) are left out:
# gold doubled 2023->2026, so DISCOVERY terciles of a price-unit column only split the years
# (first run: r6 > 2.18 held 279 rows in 2023 and 920 in 2026). Duplicates left out: bars_ready_to_T (= min_ready_to_T // 15),
# zone_far_atr (= b_range_atr), entry_how (= b2_closed == 0), *_trend (= *_trend_al with side),
# raw *_flipnet10 (side-free; *_flipnet10_al kept). Route bookkeeping left out: year, warmup_short,
# chk_replay_ok, fail_pre_*, first_fail_reason, dedup_*, risk_scale, rg_* (only defined on sub-sets).
FEATS_NUM = [
    # route gates / zone flags (SPEC 44)
    "struct", "struct_fresh", "rare_fresh", "higher", "n_zones", "pt_struct_fresh", "pt_rare_fresh", "pt_higher",
    "grade_cb", "grade_pt", "approach", "burst", "road_r", "core_cb", "core_pt",
    # B1 setup geometry / approach / regime / time
    "ab_atr", "bp1_atr", "p2b_atr", "min_ready_to_T", "min_breakA_to_T", "pre_touch", "p2_exceeded",
    "b_range_atr", "b_body_ratio", "zone_bodyfar_atr", "b1_closed", "b1_body_atr15", "b1_engulf",
    "b1_body_break", "b1_momo", "b2_closed", "b2_body_atr15", "b2_engulf", "b2_body_break", "b2_momo",
    "b12_same_bar", "pull_atr", "ext_beyondA_atr", "pull_min", "pull_speed", "last3_m5_range_atr",
    "n_m5_toward6", "m1_last5_move_atr", "last_m5_momo", "atr5_rel", "h1_atr_pct", "d1_range_sofar_rel",
    "spread_prev_R", "hour", "dow", "min_since_day_open", "b_touch_count", "b_touch_episodes",
    "b_touch_prebreak", "b_touch_after_A",
    # B2 zones at B / true Fresh / GAP line / HTF storyline / HTF 411 / path obstacles / hidden GAP
    "ss_n", "ss_struct", "ss_classic", "ss_gap", "ss_doji", "ss_m30", "ss_h1", "ss_h4", "ss_d1", "ss_fresh_n",
    "op_n", "op_struct", "op_classic", "op_gap", "op_doji", "op_m30", "op_h1", "op_h4", "op_d1", "op_fresh_n",
    "ss_flips_min", "ss_flips_max", "ss_since_flip_min_m", "ss_never_touched_any", "ss_never_touched_struct",
    "ss_never_touched_rare", "ss_touch_epoch_min", "ss_touch_total_min", "ss_touch_no_min", "ss_le3_any",
    "ss_le3_struct", "ss_le3_rare", "ss_touch_no_ep_min", "ss_le3_ep_any", "ss_lastflip_body", "ss_lastflip_mom",
    "ss_flip_body_n", "ss_flip_mom_n", "gap_fresh_band", "gap_fresh_line", "rare_fresh_line", "higher_line",
    "grade_cb_line",
    "h1_last_dir_al", "h1_last_body_atr", "h1_mom_al", "h1_mom_age", "h1_trend_al", "h1_flipnet10_al",
    "h1_lastflip_al", "h1_lastflip_age_h",
    "h4_last_dir_al", "h4_last_body_atr", "h4_mom_al", "h4_mom_age", "h4_trend_al", "h4_flipnet10_al",
    "h4_lastflip_al", "h4_lastflip_age_h",
    "d1_last_dir_al", "d1_last_body_atr", "d1_mom_al", "d1_mom_age", "d1_trend_al", "d1_flipnet10_al",
    "d1_lastflip_al", "d1_lastflip_age_h",
    "h1_411_last_al", "h1_411_last_age_h", "h4_411_last_al", "h4_411_last_age_h", "h1_411_fresh_same",
    "h1_411_fresh_opp", "h4_411_fresh_same", "h4_411_fresh_opp", "htf411_same_near", "htf411_same_near_dist",
    "htf411_opp_near", "htf411_opp_near_dist",
    "path_opp_n", "path_opp_m30", "path_opp_h1", "path_opp_h4", "path_opp_d1", "path_opp_fresh", "path_opp_gap",
    "path_opp_near_R", "path_m15_n", "path_m15_near_R", "hidden_gap_n", "hidden_gap_same", "hidden_gap_opp",
    # new in A1 (causal: last CLOSED M1 bar before T)
    "prev_close_dist_atr",
]
FEATS_CAT = ["side", "session", "road_tf", "h1_411_last_state", "h4_411_last_state", "path_opp_near_tf"]
OWNER_ITEMS = [
    ("Chất lượng vùng", ["n_zones", "ss_struct", "ss_classic", "ss_gap", "ss_doji", "b_body_ratio"]),
    ("Fresh / Used / Flip", ["struct_fresh", "rare_fresh", "ss_never_touched_any", "ss_never_touched_struct",
                             "ss_le3_any", "ss_touch_no_min", "ss_flips_min", "ss_lastflip_body", "gap_fresh_line",
                             "rare_fresh_line"]),
    ("Cốt truyện HTF", ["higher", "h1_lastflip_al", "h4_lastflip_al", "d1_lastflip_al", "h4_mom_al", "d1_mom_al",
                        "h4_trend_al", "d1_trend_al", "htf411_same_near", "h1_411_last_age_h"]),
    ("Hướng tiếp cận", ["n_m5_toward6", "last_m5_momo", "m1_last5_move_atr", "prev_close_dist_atr", "pull_speed"]),
    ("Khoảng tới cản", ["road_r", "path_opp_near_R", "path_m15_near_R", "path_opp_fresh"]),
    ("Burst", ["burst", "last3_m5_range_atr"]),
    ("Vị trí điểm vào / nhịp hồi", ["ab_atr", "pull_atr", "ext_beyondA_atr", "pull_min", "min_breakA_to_T",
                                    "min_ready_to_T", "pre_touch", "b_touch_count"]),
    ("Dừng lỗ cấu trúc so với ATR", ["b_range_atr", "zone_bodyfar_atr"]),
    ("Engulf / phá bằng thân", ["b1_engulf", "b2_engulf", "b1_body_break", "b2_body_break", "b2_momo"]),
    ("GAP ẩn", ["hidden_gap_same", "hidden_gap_opp"]),
    ("Thời gian trong ngày", ["hour", "min_since_day_open", "session=ASIA", "session=LONDON", "session=NY",
                              "session=LATE"]),
    ("BUY / SELL", ["side=BUY"]),
    ("Chế độ biến động / chi phí", ["atr5_rel", "h1_atr_pct", "d1_range_sofar_rel", "spread_prev_R"]),
]
PROFILE_FEATS = ["prev_close_dist_atr", "m1_last5_move_atr", "pull_speed", "last3_m5_range_atr", "atr5_rel",
                 "h1_atr_pct", "d1_range_sofar_rel", "spread_prev_R", "pull_atr", "ext_beyondA_atr", "pull_min",
                 "min_ready_to_T", "ab_atr", "b_range_atr", "n_m5_toward6", "b2_engulf", "pre_touch", "higher",
                 "grade_cb", "ss_h4", "ss_fresh_n", "hidden_gap_same", "path_opp_fresh", "h1_lastflip_al"]

# PDF concept of each feature family (for the hypothesis list; SPEC section 27 page map)
CONCEPT = {
    "approach": "411 tr.16 (kiểu hồi về mức)", "m1_last5_move_atr": "411 tr.16; Rare tr.9, 13 (vào xác nhận)",
    "n_m5_toward6": "411 tr.16", "last_m5_momo": "Rare tr.10 (nến động lực)", "pull_speed": "411 tr.16",
    "prev_close_dist_atr": "411 tr.16 (ACCURATE/DEEP)", "last3_m5_range_atr": "—", "atr5_rel": "—",
    "b_range_atr": "411 tr.11-12 (vùng = cả nến ISL)", "zone_bodyfar_atr": "411 tr.11-12",
    "b_body_ratio": "411 tr.11-12", "spread_prev_R": "chi phí (không có trong PDF)", "hour": "—",
}


# ---------------------------------------------------------------- helpers
def load_route():
    spec = importlib.util.spec_from_file_location("r411_route_v2", ROOT / "scripts" / "research-r411-causal-v2-route.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def log(msg: str) -> None:
    print(f"[{_time.time() - T0:7.1f}s] {msg}", flush=True)


def load_joined():
    with open(JOINED, "r", encoding="utf-8", newline="") as f:
        rd = csv.reader(f, delimiter=";")
        head = next(rd)
        rows = list(rd)
    cols = list(zip(*rows))
    D = {}
    for k, col in zip(head, cols):
        try:
            D[k] = np.array([float(v) if v != "" else np.nan for v in col], dtype=np.float64)
        except ValueError:
            D[k] = np.array(col, dtype=object)
    return head, D


def fnum(v, nd=3, sign=True) -> str:
    """Vietnamese decimal comma, real minus sign."""
    if v is None or (isinstance(v, float) and not np.isfinite(v)):
        return "—"
    s = f"{v:+.{nd}f}" if sign else f"{v:.{nd}f}"
    return s.replace("-", "−").replace(".", ",")


def inum(v) -> str:
    return f"{int(v):,}".replace(",", ".")


def pct(v, nd=0) -> str:
    if v is None or not np.isfinite(v):
        return "—"
    return f"{abs(100 * v) if abs(v) < 1e-12 else 100 * v:.{nd}f}%".replace(".", ",").replace("-", "−")


class Stats:
    """Per-group metrics with day-bootstrap CI."""

    def __init__(self, R, Tep, year):
        self.R, self.Tep, self.year = R, Tep, year
        self.day = Tep // 86400

    def cell(self, mask) -> dict:
        idx = np.flatnonzero(mask)
        n = int(idx.size)
        if n == 0:
            return {"n": 0}
        r = self.R[idx]
        rr = r[np.argsort(self.Tep[idx], kind="stable")]
        eq = np.cumsum(rr)
        peak = np.maximum.accumulate(np.r_[0.0, eq])[1:]
        dd = float(max(0.0, (peak - eq).max()))
        u, inv = np.unique(self.day[idx], return_inverse=True)
        S = np.bincount(inv, weights=r)
        C = np.bincount(inv).astype(np.float64)
        rng = np.random.default_rng(SEED)
        b = rng.integers(0, u.size, size=(NBOOT, u.size))
        m = S[b].sum(1) / C[b].sum(1)
        lo, hi = np.percentile(m, [2.5, 97.5])
        return {"n": n, "mean": float(r.mean()), "sum": float(r.sum()), "win": float((r > 0).mean()), "dd": dd,
                "lo": float(lo), "hi": float(hi), "days": int(u.size)}

    def years(self, mask) -> dict:
        out = {y: self.cell(mask & (self.year == y)) for y in YEARS}
        out["disc"] = self.cell(mask & np.isin(self.year, DISC))
        out["all"] = self.cell(mask)
        return out


def ccell(c: dict) -> str:
    """Compact cell: mean [CI] n t(win) dd."""
    if not c or c.get("n", 0) == 0:
        return "n0"
    return (f"{fnum(c['mean'])} [{fnum(c['lo'], 2)}; {fnum(c['hi'], 2)}] n{c['n']} t{pct(c['win'])} "
            f"dd{fnum(c['dd'], 0, sign=False)}")


def long_table(title_col, groups, keys=YEARS + ("all",)) -> list[str]:
    """groups: list of (label, years-dict). One row per group x year."""
    L = [f"| {title_col} | Năm | n | R TB | Thắng | Sụt vốn (R) | KTC 95% (theo ngày) |", "|---|---|---|---|---|---|---|"]
    for label, yd in groups:
        for k in keys:
            c = yd[k]
            yl = {"all": "Tổng", "disc": "2023–24"}.get(k, str(k))
            if c.get("n", 0) == 0:
                L.append(f"| {label} | {yl} | 0 | — | — | — | — |")
                continue
            L.append(f"| {label} | {yl} | {c['n']} | {fnum(c['mean'])} | {pct(c['win'], 1)} | "
                     f"{fnum(c['dd'], 1, sign=False)} | [{fnum(c['lo'], 2)}; {fnum(c['hi'], 2)}] |")
    return L


def compact_table(first_col, groups, keys=YEARS) -> list[str]:
    hdr = "| " + first_col + " | " + " | ".join({"disc": "2023–24", "all": "Tổng"}.get(k, str(k)) for k in keys) + " |"
    L = [hdr, "|" + "---|" * (len(keys) + 1)]
    for label, yd in groups:
        L.append(f"| {label} | " + " | ".join(ccell(yd[k]) for k in keys) + " |")
    return L


# ---------------------------------------------------------------- data prep
def prepare():
    RT = load_route()
    head, D = load_joined()
    n = len(D["setup_id"])
    log(f"joined.csv: {n} rows x {len(head)} cols")
    D["Tep"] = np.array([RT.pt(s) for s in D["T"]], dtype=np.int64)
    D["year"] = D["year"].astype(int)
    sd = np.where(D["side"] == "BUY", 1.0, -1.0)
    D["sd"] = sd
    # M1 labels for the entry minute (post_) and one causal feature from the last CLOSED minute
    m1 = RT.load_m1(COMMON)
    log(f"M1 loaded: {m1.n} bars")
    k = np.searchsorted(m1.t, D["Tep"])
    ok = (k < m1.n) & (m1.t[np.minimum(k, m1.n - 1)] == D["Tep"])
    assert ok.all(), f"entry minute missing in M1 for {int((~ok).sum())} rows"
    B, atr = D["B"], D["atr_prev"]
    o, h, l, c = m1.o[k], m1.h[k], m1.l[k], m1.c[k]
    D["post_T_open_beyond_B"] = ((sd > 0) & (o < B) | (sd < 0) & (o > B)).astype(float)
    D["post_T_close_beyond_B"] = ((sd > 0) & (c < B) | (sd < 0) & (c > B)).astype(float)
    D["post_T_range_atr"] = (h - l) / atr
    D["post_T_pen_atr"] = np.maximum(0.0, np.where(sd > 0, B - l, h - B)) / atr     # penetration in minute T
    D["post_stop_entry_min"] = ((D["post_exit_kind"] == "SL") & (D["post_minutes_to_exit"] == 0)).astype(float)
    # last closed M1 before T: index k-1 (its open + 60 <= T by construction of sorted unique minutes)
    kp = k - 1
    assert np.all(m1.t[kp] + 60 <= D["Tep"])
    D["prev_close_dist_atr"] = sd * (m1.c[kp] - B) / atr          # >0: last closed minute still on the trade side
    D["prev_gap_min"] = (D["Tep"] - m1.t[kp]) / 60.0               # 1 = continuous data
    # check the touch really happens in minute T (Bid): BUY low <= B, SELL high >= B
    touch_ok = np.where(sd > 0, l <= B + 1e-9, h >= B - 1e-9)
    log(f"entry minute touches B (Bid): {int(touch_ok.sum())}/{n}")
    D["_touch_ok"] = touch_ok
    # post labels on [T, T + 240 min) (descriptive only, never a rule):
    #   post_reach2R_240  = the benchmark target (fill +/- 2 x atr_prev) is reached at some minute T+1.. (stop ignored)
    #   post_tp_before_far = target reached strictly before the Bid touches the FAR wick of the B candle
    #                        (B candle = M15 pivot bar of B; far wick = B - side x b_range_atr x atr_prev)
    fill = D["post_fill"]
    far = B - sd * D["b_range_atr"] * atr
    reach = np.zeros(n)
    tpb = np.zeros(n)
    e_all = np.searchsorted(m1.t, D["Tep"] + 240 * 60, side="left")
    for i in range(n):
        a, e, k0 = int(k[i]) + 1, int(e_all[i]), int(k[i])
        if sd[i] > 0:
            hit = m1.h[a:e] >= fill[i] + 2 * atr[i]
            fh = m1.l[k0:e] <= far[i]
        else:
            hit = (m1.l[a:e] + m1.sp[a:e]) <= fill[i] - 2 * atr[i]
            fh = m1.h[k0:e] >= far[i]
        if hit.any():
            reach[i] = 1.0
            iw = a + int(np.argmax(hit))
            jf = k0 + int(np.argmax(fh)) if fh.any() else 1 << 60
            tpb[i] = 1.0 if iw < jf else 0.0
    D["post_reach2R_240"] = reach
    D["post_tp_before_far"] = tpb
    D["post_stop_inside_zone"] = ((D["post_exit_kind"] == "SL") & (D["post_hit_zone_far"] == 0)).astype(float)
    win = D["post_path"] == "WIN"
    log(f"check: WIN rows with post_reach2R_240 = 1: {int(reach[win].sum())}/{int(win.sum())}")
    del m1
    return D


# ---------------------------------------------------------------- section 1: path classes
def section_paths(D, ST, pops):
    L = []
    res = {}
    path = D["post_path"]
    R = D["post_result_R"]
    for pname, pmask in pops:
        L.append(f"#### {pname}")
        L.append("")
        L.append("| Lớp | Năm | n | % số ca | Tổng R | % tổng R thua | % tổng R thắng | % post_through | % dừng ngay phút vào |")
        L.append("|---|---|---|---|---|---|---|---|---|")
        res[pname] = {}
        for y in YEARS + ("all",):
            ym = pmask if y == "all" else pmask & (D["year"] == y)
            ntot = ym.sum()
            gl = -R[ym & (R < 0)].sum()
            gw = R[ym & (R > 0)].sum()
            res[pname][y] = {}
            for cl in CLASSES:
                m = ym & (path == cl)
                nn = int(m.sum())
                sR = float(R[m].sum())
                lossR = float(-R[m & (R < 0)].sum())
                winR = float(R[m & (R > 0)].sum())
                thr = float(D["post_through"][m].mean()) if nn else np.nan
                sem = float(D["post_stop_entry_min"][m].mean()) if nn else np.nan
                res[pname][y][cl] = {"n": nn, "share_n": nn / ntot, "sumR": sR, "share_loss": lossR / gl if gl else 0,
                                     "share_win": winR / gw if gw else 0, "through": thr, "stop_entry_min": sem}
                yl = "Tổng" if y == "all" else str(y)
                L.append(f"| {cl} | {yl} | {nn} | {pct(nn / ntot, 1)} | {fnum(sR, 1)} | {pct(lossR / gl if gl else 0, 1)} | "
                         f"{pct(winR / gw if gw else 0, 1)} | {pct(thr)} | {pct(sem)} |")
        L.append("")
        L += long_table("Nhóm", [(pname, ST.years(pmask))])
        L.append("")
    return L, res


# ---------------------------------------------------------------- conditions & leaf search
def build_conditions(D, pop, disc):
    """Return list of splits; each split = (feature, point_label, mask_le) and its complement.
    Conditions list: (label, feature, mask) over ALL rows (not only pop); point chosen on pop & disc."""
    conds = []
    for f in FEATS_NUM:
        x = D[f]
        xd = x[pop & disc]
        xd = xd[np.isfinite(xd)]
        if xd.size < 2 * MIN_LEAF:
            continue
        u = np.unique(xd)
        if u.size < 2:
            continue
        pts = (u[:-1] + u[1:]) / 2 if u.size <= 3 else np.unique(np.quantile(xd, [1 / 3, 2 / 3]))
        has_nan = bool(np.isnan(x[pop]).any())
        for s in pts:
            le = np.isfinite(x) & (x <= s)
            sl = f"{s:.4g}".replace(".", ",").replace("-", "−")
            conds.append((f"{f} ≤ {sl}", f, le, len(conds) + 1))
            conds.append((f"{f} > {sl}" + (" hoặc trống" if has_nan else ""), f, ~le, len(conds) - 1))
    for f in FEATS_CAT:
        x = D[f]
        lv = sorted(set(x[pop & disc]) - {""})
        if len(lv) < 2:
            continue
        use = lv[:1] if len(lv) == 2 else lv
        for v in use:
            eq = x == v
            conds.append((f"{f} = {v}", f, eq, len(conds) + 1))
            conds.append((f"{f} ≠ {v}", f, ~eq, len(conds) - 1))
    return conds


def leaf_search(D, ST, pop, name, stationary=True, rng_seed=SEED):
    """Exhaustive depth<=2 leaves (conjunction of <= 2 conditions) on DISCOVERY; min leaf MIN_LEAF.
    stationary=True adds a covariate-shift rule that uses FEATURE VALUES ONLY (no outcome of 2025/2026):
    a leaf is kept only if its share of rows in 2025 and in 2026 is >= 1/3 of its DISCOVERY share
    (otherwise the leaf cannot be validated: it mostly marks a year, e.g. spread_prev_R > 0.168 = 2023)."""
    year = D["year"]
    disc = np.isin(year, DISC)
    conds = build_conditions(D, pop, disc)
    rows = np.flatnonzero(pop & disc)
    Rd = D["post_result_R"][rows]
    C = np.array([c[2][rows] for c in conds], dtype=np.float64)          # n_cond x n_disc
    N2 = C @ C.T
    S2 = (C * Rd) @ C.T
    nc = len(conds)
    iu = np.triu_indices(nc)                                              # includes diagonal (depth 1)
    n_all = N2[iu]
    s_all = S2[iu]
    elig = n_all >= MIN_LEAF
    # drop pairs on the same split point (c with its complement -> empty; c with itself = depth 1 dup)
    feat = np.array([c[1] for c in conds])
    ii, jj = iu
    same_pt = (ii != jj) & ((np.array([c[3] for c in conds])[ii] == jj))
    elig &= ~same_pt
    n_shift = 0
    cond_ok = np.ones(nc, bool)
    shift_feats = []
    if stationary:
        share_d = n_all / rows.size
        ok = np.ones(n_all.size, bool)
        for yy in (2025, 2026):
            ry = np.flatnonzero(pop & (year == yy))
            Cy = np.array([c[2][ry] for c in conds], dtype=np.float64)
            ok &= (Cy @ Cy.T)[iu] / ry.size >= share_d / 3
        n_shift = int((elig & ~ok).sum())
        elig &= ok
        diag = ii == jj
        cond_ok[ii[diag]] = ok[diag]
        shift_feats = sorted({conds[i][0] for i in range(nc) if not cond_ok[i] and N2[i, i] >= MIN_LEAF})
    n_d1 = int(((ii == jj) & elig).sum())
    n_d2 = int(((ii != jj) & elig).sum())
    n_eval = int((ii != jj).sum() - same_pt.sum()) + nc
    mean_all = np.where(elig, s_all / np.maximum(n_all, 1), np.nan)
    info = {"n_conditions": nc, "n_features_used": len(set(feat)), "n_leaves_evaluated": n_eval,
            "n_leaves_eligible_depth1": n_d1, "n_leaves_eligible_depth2": n_d2, "n_disc_rows": int(rows.size),
            "stationary": stationary, "n_dropped_shift": n_shift, "shift_conditions": shift_feats}
    log(f"[{name}] st={stationary} conditions={nc} eval={n_eval} eligible d1={n_d1} d2={n_d2} "
        f"disc rows={rows.size} dropped by shift={n_shift}")

    def mask_of(p):
        return pop & conds[ii[p]][2] & conds[jj[p]][2]

    def label_of(p):
        a, b = conds[ii[p]][0], conds[jj[p]][0]
        return a if ii[p] == jj[p] else f"{a} VÀ {b}"

    def pick(order, k=5, jac_max=0.7):
        """Top-k distinct leaves in this order; skip near duplicates (Jaccard on DISCOVERY > jac_max)."""
        out = []
        for p in order:
            if not elig[p]:
                continue
            md = mask_of(p) & disc
            dup = False
            for q, mq in out:
                inter = (md & mq).sum()
                if inter / max(1, (md | mq).sum()) > jac_max:
                    dup = True
                    break
            if dup:
                continue
            out.append((p, md))
            if len(out) >= k:
                break
        return [p for p, _ in out]

    s_e = np.where(elig, s_all, np.nan)
    m_e = mean_all
    rank = {
        "LOSE_TOTAL": np.argsort(np.where(elig, s_e, np.inf), kind="stable"),
        "LOSE_MEAN": np.argsort(np.where(elig, m_e, np.inf), kind="stable"),
        "WIN_TOTAL": np.argsort(np.where(elig, -s_e, np.inf), kind="stable"),
        "WIN_MEAN": np.argsort(np.where(elig, -m_e, np.inf), kind="stable"),
    }
    picks = {k: pick(v) for k, v in rank.items()}
    leaves = {}
    for k, ps in picks.items():
        leaves[k] = []
        for p in ps:
            m = mask_of(p)
            leaves[k].append({"label": label_of(p), "depth": 1 if ii[p] == jj[p] else 2,
                              "disc_n": int(n_all[p]), "disc_sum": float(s_all[p]), "disc_mean": float(mean_all[p]),
                              "stats": ST.years(m), "mask": m})
    # replication of the top-K (distinct masks, no Jaccard filter) per ranking vs population-year mean
    popm = {y: float(D["post_result_R"][pop & (year == y)].mean()) for y in YEARS}
    repl = {}
    for k, order in rank.items():
        seen = set()
        devs = []
        for p in order:
            if not elig[p]:
                continue
            key = (int(n_all[p]), round(float(s_all[p]), 6))
            if key in seen:
                continue
            seen.add(key)
            m = mask_of(p)
            dv = {}
            for y in YEARS:
                mm = m & (year == y)
                dv[y] = float(D["post_result_R"][mm].mean()) - popm[y] if mm.any() else np.nan
            dv["n25"] = int((m & (year == 2025)).sum())
            dv["n26"] = int((m & (year == 2026)).sum())
            devs.append(dv)
            if len(devs) >= TOPK_REPL:
                break
        good = (lambda v: v > 0) if k.startswith("WIN") else (lambda v: v < 0)
        repl[k] = {"k": len(devs),
                   "disc_dev_mean": float(np.nanmean([(d[2023] + d[2024]) / 2 for d in devs])),
                   "dev25_mean": float(np.nanmean([d[2025] for d in devs])),
                   "dev26_mean": float(np.nanmean([d[2026] for d in devs])),
                   "same_sign_2025": int(sum(good(d[2025]) for d in devs if np.isfinite(d[2025]))),
                   "same_sign_2026": int(sum(good(d[2026]) for d in devs if np.isfinite(d[2026]))),
                   "same_sign_both": int(sum(good(d[2025]) and good(d[2026]) for d in devs
                                             if np.isfinite(d[2025]) and np.isfinite(d[2026])))}
    # null: circular shift of R in T order inside DISCOVERY (keeps day clustering), best/worst eligible leaf
    order_t = np.argsort(D["Tep"][rows], kind="stable")
    rng = np.random.default_rng(rng_seed)
    nul = {"best_mean": [], "worst_mean": [], "best_sum": [], "worst_sum": []}
    nr = rows.size
    for _ in range(N_NULL):
        sh = int(rng.integers(200, nr - 200))
        Rs = np.empty(nr)
        Rs[order_t] = np.roll(Rd[order_t], sh)
        S2s = (C * Rs) @ C.T
        ss = S2s[iu]
        mm = np.where(elig, ss / np.maximum(n_all, 1), np.nan)
        nul["best_mean"].append(np.nanmax(mm))
        nul["worst_mean"].append(np.nanmin(mm))
        nul["best_sum"].append(np.nanmax(np.where(elig, ss, np.nan)))
        nul["worst_sum"].append(np.nanmin(np.where(elig, ss, np.nan)))
    obs = {"best_mean": float(np.nanmax(m_e)), "worst_mean": float(np.nanmin(m_e)),
           "best_sum": float(np.nanmax(s_e)), "worst_sum": float(np.nanmin(s_e))}
    null = {}
    for k2, v in nul.items():
        v = np.array(v)
        o = obs[k2]
        p = float(((v >= o).sum() + 1) / (v.size + 1)) if k2.startswith("best") else float(((v <= o).sum() + 1) / (v.size + 1))
        null[k2] = {"obs": o, "null_med": float(np.median(v)), "null_q05": float(np.quantile(v, 0.05)),
                    "null_q95": float(np.quantile(v, 0.95)), "p": p}
    info["pop_disc_mean"] = float(Rd.mean())
    log(f"[{name}] null done")
    return conds, leaves, repl, null, info, cond_ok


def cart(D, ST, pop, conds, cond_ok):
    """Greedy depth-2 regression tree on DISCOVERY; split = (condition, complement); min leaf MIN_LEAF.
    Only splits whose two sides both pass the covariate-shift rule (cond_ok) are used."""
    year = D["year"]
    disc = np.isin(year, DISC)
    R = D["post_result_R"]
    pairs = [(c, conds[c[3]]) for i, c in enumerate(conds) if c[3] > i and cond_ok[i] and cond_ok[c[3]]]

    def best(node):
        bestv, bestp = 0.0, None
        for a, b in pairs:
            ml, mr = node & a[2] & disc, node & b[2] & disc
            nl, nr = ml.sum(), mr.sum()
            if nl < MIN_LEAF or nr < MIN_LEAF:
                continue
            d = R[ml].mean() - R[mr].mean()
            v = nl * nr / (nl + nr) * d * d
            if v > bestv:
                bestv, bestp = v, (a, b)
        return bestp

    out = []
    root = best(pop)
    if root is None:
        return out
    for side in root:
        node = pop & side[2]
        sp = best(node)
        if sp is None:
            out.append((side[0], node))
        else:
            for s2 in sp:
                out.append((f"{side[0]} VÀ {s2[0]}", node & s2[2]))
    return [(lab, m, ST.years(m)) for lab, m in out]


# ---------------------------------------------------------------- section 3: SMD
def feature_matrix(D, pop):
    cols = []
    for f in FEATS_NUM:
        cols.append((f, D[f]))
    for f in FEATS_CAT:
        lv = sorted(set(D[f][pop]) - {""})
        if len(lv) == 2:
            lv = lv[:1]
        for v in lv:
            cols.append((f"{f}={v}", np.where(D[f] == "", np.nan, (D[f] == v).astype(float))))
    return cols


def smd(a, b):
    a = a[np.isfinite(a)]
    b = b[np.isfinite(b)]
    if a.size < 20 or b.size < 20:
        return np.nan
    sp = np.sqrt((a.var(ddof=1) + b.var(ddof=1)) / 2)
    if not np.isfinite(sp) or sp <= 0:
        return np.nan
    return float((a.mean() - b.mean()) / sp)


def smd_table(D, pop, ga, gb):
    path, year = D["post_path"], D["year"]
    rows = []
    for name, x in feature_matrix(D, pop):
        ys = [smd(x[pop & (year == y) & (path == ga)], x[pop & (year == y) & (path == gb)]) for y in YEARS]
        arr = np.array(ys)
        fin = np.isfinite(arr)
        npos, nneg = int((arr[fin] > 0).sum()), int((arr[fin] < 0).sum())
        cons = max(npos, nneg)
        mean = float(np.nanmean(arr)) if fin.any() else np.nan
        disc_same = bool(fin[0] and fin[1] and np.sign(arr[0]) == np.sign(arr[1]))
        later = int(sum(1 for k in (2, 3) if disc_same and fin[k] and np.sign(arr[k]) == np.sign(arr[0])))
        rows.append({"feature": name, "smd": ys, "cons": cons, "sign": 1 if npos >= nneg else -1, "mean": mean,
                     "disc_same": disc_same, "later_agree": later})
    rows.sort(key=lambda r: (-r["cons"], -abs(r["mean"]) if np.isfinite(r["mean"]) else 0))
    return rows


# ---------------------------------------------------------------- main
def main() -> int:
    D = prepare()
    n = len(D["setup_id"])
    year = D["year"]
    R = D["post_result_R"]
    ST = Stats(R, D["Tep"], year)
    ALL = np.ones(n, bool)
    CORE = D["core_cb"] == 1
    GRADED = D["grade_cb"] == 1
    FAT = D["fresh_after_T"] == 1
    ALLX = ~FAT
    COREX = CORE & ~FAT
    GRADEDX = GRADED & ~FAT
    pops = [("CORE (core_cb = 1)", CORE), ("GRADED (grade_cb = 1)", GRADED), ("ALL (mọi ứng viên M15)", ALL)]
    res = {"counts": {"ALL": int(ALL.sum()), "CORE": int(CORE.sum()), "GRADED": int(GRADED.sum()),
                      "fresh_after_T": int(FAT.sum()), "ALLX": int(ALLX.sum()), "COREX": int(COREX.sum())}}
    tests = {}

    # ---- sanity: population stats vs doc 37
    for nm, m in (("CORE", CORE), ("GRADED", GRADED), ("ALL", ALL)):
        yd = ST.years(m)
        log(f"{nm}: " + " ".join(f"{y}:{yd[y]['mean']:+.3f}({yd[y]['n']})" for y in YEARS) + f" all {yd['all']['mean']:+.3f}")
    res["touch_ok"] = int(D["_touch_ok"].sum())

    # ---- section 1
    L1, res1 = section_paths(D, ST, pops)
    res["paths"] = {k: {str(y): v for y, v in d.items()} for k, d in res1.items()}
    tests["paths_cells"] = 3 * 5 * 5
    # cross-tab path x post labels, ALLX and CORE, per year
    xl = ["post_through", "post_m15_close_through", "post_h1_close_through", "post_hit_zone_far",
          "post_T_close_beyond_B", "post_stop_entry_min", "post_T_open_beyond_B", "post_reach2R_240",
          "post_tp_before_far", "post_stop_inside_zone"]
    prof = {}
    for pname, pm in (("ALLX", ALLX), ("CORE", CORE)):
        prof[pname] = {}
        for cl in ("WIN", "STOP_REACT", "STOP_FAST", "STOP_SLOW"):
            prof[pname][cl] = {}
            for y in YEARS + ("all",):
                m = pm & (D["post_path"] == cl) & (True if y == "all" else (year == y))
                d = {"n": int(m.sum())}
                for c in xl:
                    d[c] = float(D[c][m].mean()) if m.any() else np.nan
                for c in ("post_pen30_atr", "post_T_range_atr", "post_T_pen_atr", "post_close_back_min",
                          "post_minutes_to_exit", "post_mfe_R", "post_mae_R"):
                    v = D[c][m]
                    v = v[np.isfinite(v)]
                    d[c + "_med"] = float(np.median(v)) if v.size else np.nan
                prof[pname][cl][str(y)] = d
    res["profiles"] = prof

    # ---- section 2: leaf search on ALLX (primary) and COREX (secondary)
    search = {}
    search_raw = {}
    for nm, pm in (("ALLX", ALLX), ("COREX", COREX)):
        conds, leaves, repl, null, info, cond_ok = leaf_search(D, ST, pm, nm, stationary=True)
        tree = cart(D, ST, pm, conds, cond_ok)
        search[nm] = {"leaves": leaves, "repl": repl, "null": null, "info": info, "tree": tree,
                      "pop": ST.years(pm)}
        tests[f"leaf_search_{nm}"] = info["n_leaves_evaluated"]
        tests[f"cart_{nm}_splits_scored"] = int(cond_ok.sum()) // 2 * 3
        # same search without the covariate-shift rule (the first run; summary only)
        _, leaves0, repl0, null0, info0, _ = leaf_search(D, ST, pm, nm + "-noshift", stationary=False)
        search_raw[nm] = {"leaves": leaves0, "repl": repl0, "null": null0, "info": info0}
        tests[f"leaf_search_{nm}_noshift"] = info0["n_leaves_evaluated"]
    # ---- descriptive post_ groups (NOT tradable)
    post_groups = [
        ("post_through = 0 (nến M5 chạm đóng giữ B)", D["post_through"] == 0),
        ("post_through = 1 (nến M5 chạm đóng xuyên B)", D["post_through"] == 1),
        ("post_m15_close_through = 0", D["post_m15_close_through"] == 0),
        ("post_m15_close_through = 1", D["post_m15_close_through"] == 1),
        ("post_h1_close_through = 0", D["post_h1_close_through"] == 0),
        ("post_h1_close_through = 1", D["post_h1_close_through"] == 1),
        ("post_through = 1 VÀ post_m15_close_through = 0 (xuyên rồi M15 đóng lại)",
         (D["post_through"] == 1) & (D["post_m15_close_through"] == 0)),
        ("post_hit_zone_far = 0 (không chạm râu xa nến B)", D["post_hit_zone_far"] == 0),
        ("post_hit_zone_far = 1", D["post_hit_zone_far"] == 1),
        ("post_ss_flip_4h = 1 (vùng cùng vai đổi vai trong 4 giờ)", D["post_ss_flip_4h"] == 1),
    ]
    desc = {}
    for nm, pm in (("ALLX", ALLX), ("CORE", CORE)):
        desc[nm] = [(lab, ST.years(pm & m)) for lab, m in post_groups]
    tests["descriptive_post_groups"] = len(post_groups) * 2

    # ---- artifacts / mechanics (per year)
    hr = D["hour"]
    sp_t2 = np.quantile(D["spread_prev_R"][ALLX & np.isin(year, DISC)], 2 / 3)
    art_groups = [
        ("fresh_after_T = 1 (phá A và chạm B cùng phút)", FAT),
        ("b2_closed = 0 (phá A trong chính nến M15 chạm; không gồm dòng trên)", (D["b2_closed"] == 0) & ~FAT),
        ("approach = 0 (route: nến M5 trước / giá mở đã ở phía sai B)", (D["approach"] == 0)),
        ("post_T_open_beyond_B = 1 (phút T mở đã qua B — nhãn)", D["post_T_open_beyond_B"] == 1),
        ("prev_close_dist_atr ≤ 0 (phút đã đóng cuối đã ở phía sai B)", D["prev_close_dist_atr"] <= 0),
        ("prev_gap_min > 1 (có khoảng trống dữ liệu trước T)", D["prev_gap_min"] > 1),
        ("giờ 21–23", (hr >= 21) & (hr <= 23)),
        ("giờ 0–1", hr <= 1),
        (f"spread_prev_R > {fnum(sp_t2, 3, sign=False)} (tercile trên, 2023–24)", D["spread_prev_R"] > sp_t2),
    ]
    arts = {}
    for nm, pm in (("ALL", ALL), ("CORE", CORE)):
        arts[nm] = [(lab, ST.years(pm & m)) for lab, m in art_groups]
    # stop-fast composition: share of each artifact flag among classes (ALLX)
    tests["artifact_groups"] = len(art_groups) * 2

    # ---- section 3: SMD
    smd_res = {}
    for nm, pm in (("ALLX", ALLX), ("COREX", COREX)):
        smd_res[nm] = {
            "WIN_vs_FAST": smd_table(D, pm, "WIN", "STOP_FAST"),
            "WIN_vs_REACT": smd_table(D, pm, "WIN", "STOP_REACT"),
            "REACT_vs_FAST": smd_table(D, pm, "STOP_REACT", "STOP_FAST"),
        }
        tests[f"smd_{nm}"] = 3 * len(smd_res[nm]["WIN_vs_FAST"]) * 4

    # ---- hypothesis-check groups (fixed DISCOVERY terciles of the top-SMD features, reported per year)
    res["tests"] = tests
    write_outputs(D, ST, res, L1, search, search_raw, desc, arts, smd_res, pops, ALLX, CORE, COREX)
    log("done")
    return 0


def tercile_groups(D, ST, pop, f):
    disc = np.isin(D["year"], DISC)
    x = D[f]
    xd = x[pop & disc]
    xd = xd[np.isfinite(xd)]
    u = np.unique(xd)
    if u.size <= 3:
        out = []
        for v in u:
            out.append((f"{f} = {fnum(v, 3, sign=False)}", ST.years(pop & (x == v))))
        return out, None
    t1, t2 = np.quantile(xd, [1 / 3, 2 / 3])
    if t1 == t2:                       # heavy ties: one cut point only
        g = [(f"{f} ≤ {fnum(t1, 3, sign=False)}", pop & (x <= t1)), (f"{f} > {fnum(t1, 3, sign=False)}", pop & (x > t1))]
        return [(lab, ST.years(m)) for lab, m in g], (t1, t2)
    g = [(f"{f} ≤ {fnum(t1, 3, sign=False)}", pop & (x <= t1)),
         (f"{fnum(t1, 3, sign=False)} < {f} ≤ {fnum(t2, 3, sign=False)}", pop & (x > t1) & (x <= t2)),
         (f"{f} > {fnum(t2, 3, sign=False)}", pop & (x > t2))]
    return [(lab, ST.years(m)) for lab, m in g], (t1, t2)


def write_outputs(D, ST, res, L1, search, search_raw, desc, arts, smd_res, pops, ALLX, CORE, COREX):
    year = D["year"]
    L = []
    A = L.append
    A("# A1 — Giải phẫu lệnh thua và lệnh thắng (doc 38, causal-v2)")
    A("")
    A("Script: `scripts/research-r411-causal-v2-r38-a1-anatomy.py`. Đầu vào: `local/r411-causal-v2-r38/joined.csv` "
      "(4.897 ứng viên M15, đã kiểm causal) và nến M1 Bid (chỉ để tạo vài nhãn `post_` của phút vào).")
    A("File máy: `A1_results.json`, `A1_leaves.csv`, `A1_smd.csv` (cùng thư mục).")
    A("")
    A("Đây là bảng đo nguyên nhân. Không đổi luật vào lệnh. Không chọn ngưỡng. Không có mã gửi lệnh. Không chạy git, MT5 hay MetaEditor.")
    A("")
    A("@@NARRATIVE_TOP@@")
    A("")
    A("## 0. Quy ước")
    A("")
    A("- R = `post_result_R` của benchmark route (khớp tại B, BUY + spread; dừng lỗ 1 × ATR5 nến M5 đã đóng; chốt lời 2R; 240 phút; trong phút vào chỉ xét dừng lỗ).")
    A("- Thắng = R > 0. Sụt vốn = sụt lớn nhất của tổng R cộng dồn theo thứ tự T (lệnh có thể chồng thời gian). "
      "KTC 95% = bootstrap lấy lại theo NGÀY (numpy seed 38, 2.000 lần).")
    A("- Ô gọn trong bảng: `R TB [KTC] n… t…% dd…` = R trung bình [khoảng tin cậy 95%], số ca, tỷ lệ thắng, sụt vốn lớn nhất (R).")
    A("- Lớp đường đi (`post_path`, nhãn sau T): WIN = chốt lời; STOP_FAST = dừng lỗ trong < 5 phút và lời tối đa < 0,5R "
      "(\"chạm B rồi xuyên luôn\"); STOP_REACT = dừng lỗ sau khi từng lời ≥ 0,5R (\"phản ứng rồi thất bại\"); "
      "STOP_SLOW = dừng lỗ sau ≥ 5 phút, lời tối đa < 0,5R; TIMEOUT = hết 240 phút.")
    A("- Cột không có `post_` = biết tại T, được dùng làm đặc trưng quyết định. Cột `post_` chỉ là nhãn.")
    A("- Đặc trưng mới của A1 (causal): `prev_close_dist_atr` = side × (giá đóng của phút M1 đã đóng cuối − B) / atr_prev. "
      "Dương = phút trước vẫn ở phía lệnh.")
    A("- Nhãn mới của A1 (sau T, từ nến M1 của chính phút T): `post_T_open_beyond_B` (phút T mở đã qua B), "
      "`post_T_close_beyond_B`, `post_T_range_atr`, `post_T_pen_atr` (độ xuyên B trong phút T), `post_stop_entry_min` (dừng lỗ ngay phút vào).")
    A(f"- Kiểm: phút T có chạm B (giá Bid) ở {res['touch_ok']}/{len(D['setup_id'])} dòng.")
    A("- Chia dữ liệu: KHÁM PHÁ = 2023 + 2024; KIỂM CHỨNG = 2025; GIỮ LẠI = 2026 (tháng 1–9). Tick 2026 không có ở mức ứng viên trong bảng này (chỉ có cho lõi và nhóm graded, doc 37).")
    c = res["counts"]
    A(f"- Quần thể: CORE {c['CORE']}, GRADED {res['counts'].get('GRADED')}, ALL {c['ALL']}. "
      f"Phần tìm nhóm (mục 2) và so đặc trưng (mục 3) bỏ {c['fresh_after_T']} dòng `fresh_after_T` = 1 "
      f"(setup chỉ thành FRESH khi phút T đóng): ALLX = {c['ALLX']}, COREX = {c['COREX']}.")
    A("")
    A("## 1. Lớp đường đi: lỗ nằm ở đâu")
    A("")
    A("@@NARRATIVE_S1@@")
    A("")
    L.extend(L1)
    A("### 1b. Đặc điểm sau T của từng lớp (nhãn — không giao dịch được)")
    A("")
    prof = res["profiles"]
    for pname in ("ALLX", "CORE"):
        A(f"#### {pname}")
        A("")
        A("| Lớp | Năm | n | % M5 đóng xuyên B | % M15 đóng xuyên B | % H1 đóng xuyên B | % chạm râu xa nến B | % phút T đóng qua B | % dừng ngay phút vào | % phút T mở đã qua B | trung vị xuyên 30 phút (ATR) | trung vị biên độ phút T (ATR) | trung vị lời tối đa (R) |")
        A("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        for cl in ("WIN", "STOP_REACT", "STOP_FAST", "STOP_SLOW"):
            for y in [str(y) for y in YEARS] + ["all"]:
                d = prof[pname][cl][y]
                A(f"| {cl} | {'Tổng' if y == 'all' else y} | {d['n']} | {pct(d['post_through'])} | {pct(d['post_m15_close_through'])} | "
                  f"{pct(d['post_h1_close_through'])} | {pct(d['post_hit_zone_far'])} | {pct(d['post_T_close_beyond_B'])} | "
                  f"{pct(d['post_stop_entry_min'])} | {pct(d['post_T_open_beyond_B'])} | {fnum(d['post_pen30_atr_med'], 2, sign=False)} | "
                  f"{fnum(d['post_T_range_atr_med'], 2, sign=False)} | {fnum(d['post_mfe_R_med'], 2)} |")
        A("")
    A("#### Dừng lỗ nằm trong vùng nến B? (nhãn sau T)")
    A("")
    A("- \"Trong vùng nến B\" = lệnh dính dừng lỗ khi giá Bid CHƯA chạm râu xa của nến B (nến pivot M15 của B). "
      "PDF 411 tr.11-12 đánh dấu cả nến ISL (gồm râu) là vùng vào lệnh; lõi hiện dùng đường B và dừng lỗ 1 ATR5.")
    A("- \"Chạm mục tiêu trong 240 phút\" = giá chạm mức chốt lời 2R của benchmark ở phút T+1 tới T+239, bỏ qua dừng lỗ. "
      "\"Mục tiêu trước râu xa\" = chạm mục tiêu trước khi giá chạm râu xa nến B (cùng phút tính là râu xa trước).")
    A("- Đây là mô tả, KHÔNG phải kết quả của luật dừng lỗ khác: dừng lỗ rộng hơn đổi cỡ R và đổi lệnh nào thắng.")
    A("")
    for pname in ("ALLX", "CORE"):
        A(f"##### {pname}")
        A("")
        A("| Lớp | Năm | n | % dừng lỗ trong vùng nến B | % chạm mục tiêu trong 240 phút | % mục tiêu trước râu xa nến B |")
        A("|---|---|---|---|---|---|")
        for cl in ("STOP_FAST", "STOP_REACT", "STOP_SLOW", "WIN"):
            for y in [str(y) for y in YEARS] + ["all"]:
                d = prof[pname][cl][y]
                A(f"| {cl} | {'Tổng' if y == 'all' else y} | {d['n']} | {pct(d['post_stop_inside_zone'])} | "
                  f"{pct(d['post_reach2R_240'])} | {pct(d['post_tp_before_far'])} |")
        A("")
    A("### 1c. Nhóm định nghĩa bằng nhãn sau T (MÔ TẢ — KHÔNG giao dịch được)")
    A("")
    A("Các nhóm này dùng thông tin sau T. Chỉ để hiểu cơ chế. Không phải bộ lọc.")
    A("")
    for nm in ("ALLX", "CORE"):
        A(f"#### {nm}")
        A("")
        L.extend(compact_table("Nhóm (nhãn sau T)", desc[nm]))
        A("")
    A("### 1d. Cơ học và chi phí (kiểm giả tạo do cách đo)")
    A("")
    A("@@NARRATIVE_ART@@")
    A("")
    for nm in ("ALL", "CORE"):
        A(f"#### {nm}")
        A("")
        L.extend(compact_table("Nhóm", arts[nm]))
        A("")
    A("#### Spread theo tercile TRONG từng năm (mô tả; điểm cắt lấy từ chính năm đó nên không phải luật tại T)")
    A("")
    A("spread_prev_R giảm mạnh theo năm (ATR tăng, spread giá gần như giữ nguyên), nên tercile 2023–24 chỉ tách năm. "
      "Bảng này so spread cao/thấp trong cùng một năm.")
    A("")
    for nm, pm in (("ALLX", ALLX), ("CORE", CORE)):
        grp = []
        sp = D["spread_prev_R"]
        lab = ["tercile thấp", "tercile giữa", "tercile cao"]
        masks = [np.zeros(len(sp), bool) for _ in range(3)]
        for y in YEARS:
            my = pm & (year == y)
            q1, q2 = np.quantile(sp[my], [1 / 3, 2 / 3])
            masks[0] |= my & (sp <= q1)
            masks[1] |= my & (sp > q1) & (sp <= q2)
            masks[2] |= my & (sp > q2)
        for j in range(3):
            grp.append((f"spread_prev_R {lab[j]} (trong năm)", ST.years(masks[j])))
        A(f"##### {nm}")
        A("")
        L.extend(compact_table("Nhóm", grp))
        A("")
    res["tests"]["spread_within_year"] = 6
    # ---- section 2
    A("## 2. Nhóm thua lớn nhất và nhóm thắng tốt nhất (chỉ dùng đặc trưng biết tại T)")
    A("")
    A("Cách làm (ghi trước khi chạy):")
    A("- Điểm cắt = tercile 1/3 và 2/3 của từng đặc trưng trên KHÁM PHÁ 2023–24 (đặc trưng ≤ 3 giá trị: điểm giữa các giá trị; đặc trưng chữ: một giá trị so với phần còn lại). Mỗi điểm cắt cho 2 điều kiện (≤ và phần bù, phần bù gồm cả ô trống).")
    A(f"- Lá = 1 điều kiện (độ sâu 1) hoặc 2 điều kiện cùng lúc (độ sâu 2). Lá phải có ≥ {MIN_LEAF} ứng viên trong KHÁM PHÁ.")
    A("- Xếp lá theo tổng R và theo R trung bình trên KHÁM PHÁ. Lấy 5 lá đầu mỗi cách xếp, bỏ lá trùng gần hết (Jaccard > 0,7 với lá đã lấy). "
      "Rồi báo NGUYÊN lá đó ở 2025 và 2026.")
    A("- Cây tham lam độ sâu 2 (tiêu chí giảm tổng bình phương sai số của R, lá ≥ 100) cũng chỉ học trên KHÁM PHÁ.")
    A(f"- Đối chứng ngẫu nhiên: dịch vòng R theo thứ tự thời gian trong KHÁM PHÁ ({N_NULL} lần, giữ cụm theo ngày), chạy lại toàn bộ tìm kiếm, ghi lá tốt nhất / tệ nhất. "
      "Nếu lá thật không vượt đối chứng thì lá đó chỉ là may do tìm nhiều.")
    A("")
    A("@@NARRATIVE_S2@@")
    A("")
    for nm in ("ALLX", "COREX"):
        S = search[nm]
        info = S["info"]
        A(f"### 2.{1 if nm == 'ALLX' else 2} Quần thể {nm}")
        A("")
        A(f"- Điều kiện: {info['n_conditions']} (từ {info['n_features_used']} đặc trưng). Lá đã tính: {inum(info['n_leaves_evaluated'])}"
          + f". Lá đủ cỡ: độ sâu 1 = {info['n_leaves_eligible_depth1']}, độ sâu 2 = {inum(info['n_leaves_eligible_depth2'])}.")
        A(f"- Số dòng KHÁM PHÁ: {info['n_disc_rows']}; R trung bình KHÁM PHÁ: {fnum(info['pop_disc_mean'])}.")
        A(f"- Luật lệch phân bố (chỉ dùng giá trị đặc trưng, không dùng kết quả 2025–26): bỏ {inum(info['n_dropped_shift'])}"
          + " lá có tỷ lệ dòng ở 2025 hoặc 2026 < 1/3 tỷ lệ ở 2023–24. Điều kiện đơn bị bỏ: "
          + (", ".join(f"`{s}`" for s in info["shift_conditions"]) if info["shift_conditions"] else "không có") + ".")
        R0 = search_raw[nm]
        A(f"- Bản KHÔNG có luật này (lần chạy đầu, chỉ tóm tắt): R TB lá tốt nhất {fnum(R0['null']['best_mean']['obs'])} "
          f"(p đối chứng {fnum(R0['null']['best_mean']['p'], 3, sign=False)}), lá tệ nhất {fnum(R0['null']['worst_mean']['obs'])} "
          f"(p {fnum(R0['null']['worst_mean']['p'], 3, sign=False)}). Lá thua nặng nhất: `{R0['leaves']['LOSE_MEAN'][0]['label']}`; "
          f"lá thắng tốt nhất: `{R0['leaves']['WIN_MEAN'][0]['label']}`. "
          f"Lặp lại 50 lá WIN_MEAN: cùng dấu 2025 {R0['repl']['WIN_MEAN']['same_sign_2025']}/50, 2026 {R0['repl']['WIN_MEAN']['same_sign_2026']}/50; "
          f"LOSE_MEAN: 2025 {R0['repl']['LOSE_MEAN']['same_sign_2025']}/50, 2026 {R0['repl']['LOSE_MEAN']['same_sign_2026']}/50.")
        A("")
        A("Cả quần thể:")
        A("")
        L.extend(compact_table("Quần thể", [(nm, S["pop"])], keys=YEARS + ("disc", "all")))
        A("")
        A("Đối chứng dịch vòng (lá đủ cỡ, KHÁM PHÁ):")
        A("")
        A("| Chỉ số | Thật | Đối chứng trung vị | Đối chứng 5%–95% | p (một phía) |")
        A("|---|---|---|---|---|")
        nmap = {"best_mean": "R TB cao nhất", "worst_mean": "R TB thấp nhất", "best_sum": "tổng R cao nhất", "worst_sum": "tổng R thấp nhất"}
        for k, v in S["null"].items():
            A(f"| {nmap[k]} | {fnum(v['obs'])} | {fnum(v['null_med'])} | {fnum(v['null_q05'])} … {fnum(v['null_q95'])} | {fnum(v['p'], 3, sign=False)} |")
        A("")
        A(f"Lặp lại của {TOPK_REPL} lá đầu mỗi cách xếp (độ lệch so với R trung bình của quần thể cùng năm):")
        A("")
        A("| Cách xếp | Lệch KHÁM PHÁ (TB) | Lệch 2025 (TB) | Lệch 2026 (TB) | Cùng dấu 2025 | Cùng dấu 2026 | Cùng dấu cả hai |")
        A("|---|---|---|---|---|---|---|")
        for k, v in S["repl"].items():
            A(f"| {k} | {fnum(v['disc_dev_mean'])} | {fnum(v['dev25_mean'])} | {fnum(v['dev26_mean'])} | "
              f"{v['same_sign_2025']}/{v['k']} | {v['same_sign_2026']}/{v['k']} | {v['same_sign_both']}/{v['k']} |")
        A("")
        titles = {"LOSE_TOTAL": "Nhóm thua lớn nhất theo tổng R", "LOSE_MEAN": "Nhóm thua nặng nhất theo R trung bình",
                  "WIN_TOTAL": "Nhóm thắng lớn nhất theo tổng R", "WIN_MEAN": "Nhóm thắng tốt nhất theo R trung bình"}
        for k in ("LOSE_TOTAL", "LOSE_MEAN", "WIN_TOTAL", "WIN_MEAN"):
            A(f"#### {titles[k]} (chọn trên KHÁM PHÁ 2023–24)")
            A("")
            grp = []
            for i, lf in enumerate(S["leaves"][k], 1):
                grp.append((f"{k[0]}{k.split('_')[1][0]}{i}: `{lf['label']}`", lf["stats"]))
            L.extend(compact_table("Lá", grp, keys=YEARS + ("disc",)))
            A("")
            if nm == "ALLX":
                grpc = [(f"{k[0]}{k.split('_')[1][0]}{i} trong CORE", ST.years(lf["mask"] & CORE))
                        for i, lf in enumerate(S["leaves"][k], 1)]
                A("Cùng lá, chỉ tính trong CORE:")
                A("")
                L.extend(compact_table("Lá", grpc))
                A("")
        A(f"#### Cây tham lam độ sâu 2 ({nm}, học trên 2023–24)")
        A("")
        L.extend(compact_table("Lá", [(f"`{lab}`", yd) for lab, m, yd in S["tree"]], keys=YEARS + ("disc",)))
        A("")
    # ---- section 3
    A("## 3. Khác biệt đặc trưng: WIN so với STOP_FAST và STOP_REACT")
    A("")
    A("SMD = (TB nhóm 1 − TB nhóm 2) / độ lệch chuẩn gộp, tính riêng từng năm. Cùng dấu = số năm có cùng dấu với đa số (x/4). "
      "Xếp theo cùng dấu, rồi theo |SMD trung bình 4 năm|. Đặc trưng chữ được tách thành cột 0/1. "
      "Cột \"KP→sau\": nếu 2023 và 2024 cùng dấu thì đếm 2025, 2026 có giữ dấu đó không.")
    A("")
    A("@@NARRATIVE_S3@@")
    A("")
    pair_t = {"WIN_vs_FAST": "WIN − STOP_FAST", "WIN_vs_REACT": "WIN − STOP_REACT", "REACT_vs_FAST": "STOP_REACT − STOP_FAST"}
    for pair in ("WIN_vs_FAST", "WIN_vs_REACT", "REACT_vs_FAST"):
        A(f"### {pair_t[pair]} (ALLX, 15 đặc trưng đầu)")
        A("")
        core_map = {r["feature"]: r for r in smd_res["COREX"][pair]}
        A("| # | Đặc trưng | SMD 2023 | 2024 | 2025 | 2026 | Cùng dấu | TB | KP→sau | CORE: cùng dấu với ALLX |")
        A("|---|---|---|---|---|---|---|---|---|---|")
        for i, r in enumerate(smd_res["ALLX"][pair][:15], 1):
            cr = core_map.get(r["feature"])
            if cr is not None:
                ca = np.array(cr["smd"])
                cs = int(sum(1 for v in ca if np.isfinite(v) and np.sign(v) == r["sign"]))
                cst = f"{cs}/4"
            else:
                cst = "—"
            A(f"| {i} | `{r['feature']}` | " + " | ".join(fnum(v, 2) for v in r["smd"]) +
              f" | {r['cons']}/4 | {fnum(r['mean'], 2)} | {'có ' + str(r['later_agree']) + '/2' if r['disc_same'] else 'KP khác dấu'} | {cst} |")
        A("")
    # ---- section 3b: terciles of the most consistent features (fixed DISCOVERY cut points), ALLX and CORE
    A("### 3b. Kết quả theo tercile (điểm cắt từ 2023–24) của các đặc trưng ổn định nhất")
    A("")
    A("@@NARRATIVE_S3B@@")
    A("")
    # rule (fixed before looking at tercile outcomes): per pair, the first 5 numeric features with 4/4 sign
    # consistency in the ALLX SMD ranking; union in pair order; 'approach' left out (binary route gate, = 1 in CORE).
    feats = []
    for pair in ("WIN_vs_FAST", "WIN_vs_REACT", "REACT_vs_FAST"):
        k = 0
        for r in smd_res["ALLX"][pair]:
            f = r["feature"]
            if r["cons"] == 4 and f in FEATS_NUM and f != "approach":
                k += 1
                if f not in feats:
                    feats.append(f)
                if k >= 5:
                    break
    res["tercile_feats"] = feats
    terc = {}
    for f in feats:
        for nm, pm in (("ALLX", ALLX), ("CORE", CORE)):
            g, _ = tercile_groups(D, ST, pm, f)
            terc[(f, nm)] = g
        A(f"#### `{f}`")
        A("")
        L.extend(compact_table("ALLX", terc[(f, "ALLX")]))
        A("")
        L.extend(compact_table("CORE", terc[(f, "CORE")]))
        A("")
    res["tests"]["tercile_tables"] = len(feats) * 2 * 3
    # ---- 3c: owner's checklist (features fixed by concept, all shown; same SMD numbers as above)
    A("### 3c. Danh sách mục của chủ bot: đặc trưng đại diện (đặt theo khái niệm, hiện tất cả, không chọn theo kết quả)")
    A("")
    A("Ô = SMD 2023 / 2024 / 2025 / 2026 (ALLX), rồi số năm cùng dấu. |SMD| < 0,1 là rất nhỏ.")
    A("")
    A("| Mục | Đặc trưng | WIN − STOP_FAST | WIN − STOP_REACT | STOP_REACT − STOP_FAST |")
    A("|---|---|---|---|---|")
    maps = {p: {r["feature"]: r for r in smd_res["ALLX"][p]} for p in ("WIN_vs_FAST", "WIN_vs_REACT", "REACT_vs_FAST")}
    n_owner = 0
    for item, fl in OWNER_ITEMS:
        for f in fl:
            cells = []
            for p in ("WIN_vs_FAST", "WIN_vs_REACT", "REACT_vs_FAST"):
                r = maps[p].get(f)
                if r is None:
                    cells.append("—")
                    continue
                cells.append(" / ".join(fnum(v, 2) for v in r["smd"]) + f" ({r['cons']}/4)")
            n_owner += 1
            A(f"| {item} | `{f}` | " + " | ".join(cells) + " |")
    A("")
    res["owner_features"] = n_owner
    # ---- section 4
    A("## 4. Trả lời: chạm B rồi xuyên luôn / phản ứng rồi thất bại / thắng khác nhau ở đâu")
    A("")
    A("@@NARRATIVE_S4@@")
    A("")
    A("### 4a. Trung vị đặc trưng tại T theo lớp (ALLX; cột 0/1 là tỷ lệ)")
    A("")
    A("Cột \"năm …\" đếm số năm (trên 4) mà trung vị (hoặc tỷ lệ) của lớp đầu lớn hơn lớp sau.")
    A("")
    A("| Đặc trưng | WIN | STOP_REACT | STOP_FAST | STOP_SLOW | năm FAST > WIN | năm FAST > REACT | năm REACT > WIN | năm SLOW < WIN |")
    A("|---|---|---|---|---|---|---|---|---|")
    path = D["post_path"]

    def agg(x, m):
        """median; mean (share) for features with <= 3 distinct values (0/1 or -1/0/1)."""
        v = x[m]
        v = v[np.isfinite(v)]
        if v.size == 0:
            return np.nan
        return float(v.mean()) if np.unique(x[np.isfinite(x)]).size <= 3 else float(np.median(v))

    prof_rows = {}
    for f in PROFILE_FEATS:
        x = D[f]
        vals = {cl: agg(x, ALLX & (path == cl)) for cl in ("WIN", "STOP_REACT", "STOP_FAST", "STOP_SLOW")}
        cnt = {}
        for a_, b_ in (("STOP_FAST", "WIN"), ("STOP_FAST", "STOP_REACT"), ("STOP_REACT", "WIN"), ("WIN", "STOP_SLOW")):
            cnt[(a_, b_)] = sum(1 for y in YEARS
                                if agg(x, ALLX & (path == a_) & (year == y)) > agg(x, ALLX & (path == b_) & (year == y)))
        prof_rows[f] = {"vals": vals, "cnt": {f"{a_}>{b_}": v for (a_, b_), v in cnt.items()}}
        A(f"| `{f}` | " + " | ".join(fnum(vals[c], 3, sign=False) for c in ("WIN", "STOP_REACT", "STOP_FAST", "STOP_SLOW"))
          + f" | {cnt[('STOP_FAST', 'WIN')]}/4 | {cnt[('STOP_FAST', 'STOP_REACT')]}/4 | {cnt[('STOP_REACT', 'WIN')]}/4 "
          f"| {cnt[('WIN', 'STOP_SLOW')]}/4 |")
    A("")
    res["profile_medians"] = prof_rows
    res["tests"]["profile_medians"] = len(PROFILE_FEATS) * 3 * 4
    A("## 5. Giả thuyết đáng kiểm (chưa kiểm, chỉ là đề xuất từ giải phẫu)")
    A("")
    A("@@NARRATIVE_S5@@")
    A("")
    A("## 6. Số phép đã xem")
    A("")
    t = res["tests"]
    tot = sum(t.values())
    for k, v in t.items():
        A(f"- {k}: {inum(v)}")
    A(f"- Tổng (đếm thô, nhiều phép trùng nhau): {inum(tot)}.")
    A("")
    A("@@NARRATIVE_TAIL@@")
    A("")
    text = "\n".join(L)
    # narrative blocks (written after reading the tables of this exact run; seeds are fixed)
    for key in ("TOP", "S1", "ART", "S2", "S3", "S3B", "S4", "S5", "TAIL"):
        text = text.replace(f"@@NARRATIVE_{key}@@", NARRATIVE.get(key, "(chưa viết)").strip("\n"))
    (OUT / "A1-anatomy.md").write_text(text + "\n", encoding="utf-8")
    log(f"wrote {OUT / 'A1-anatomy.md'}")

    # ---- machine outputs
    with open(OUT / "A1_leaves.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";")
        hdr = ["pop", "rank", "i", "label", "depth", "disc_n", "disc_mean"]
        for y in YEARS:
            hdr += [f"n_{y}", f"mean_{y}", f"win_{y}", f"dd_{y}", f"lo_{y}", f"hi_{y}"]
        w.writerow(hdr)
        for nm in ("ALLX", "COREX"):
            for k, lst in search[nm]["leaves"].items():
                for i, lf in enumerate(lst, 1):
                    row = [nm, k, i, lf["label"], lf["depth"], lf["disc_n"], f"{lf['disc_mean']:.4f}"]
                    for y in YEARS:
                        c = lf["stats"][y]
                        row += [c.get("n", 0)] + [f"{c[x]:.4f}" if c.get("n", 0) else "" for x in ("mean", "win", "dd", "lo", "hi")]
                    w.writerow(row)
            for lab, m, yd in search[nm]["tree"]:
                row = [nm, "CART", 0, lab, 2, yd["disc"]["n"], f"{yd['disc']['mean']:.4f}"]
                for y in YEARS:
                    c = yd[y]
                    row += [c.get("n", 0)] + [f"{c[x]:.4f}" if c.get("n", 0) else "" for x in ("mean", "win", "dd", "lo", "hi")]
                w.writerow(row)
    with open(OUT / "A1_smd.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["pop", "pair", "feature", "smd_2023", "smd_2024", "smd_2025", "smd_2026", "cons", "sign", "mean"])
        for nm, d in smd_res.items():
            for pair, rows in d.items():
                for r in rows:
                    w.writerow([nm, pair, r["feature"]] + [f"{v:.4f}" if np.isfinite(v) else "" for v in r["smd"]]
                               + [r["cons"], r["sign"], f"{r['mean']:.4f}" if np.isfinite(r["mean"]) else ""])

    def clean(o):
        if isinstance(o, dict):
            return {str(k): clean(v) for k, v in o.items() if k != "mask"}
        if isinstance(o, (list, tuple)):
            return [clean(v) for v in o if not isinstance(v, np.ndarray)]
        if isinstance(o, (np.floating, float)):
            return None if not np.isfinite(o) else float(o)
        if isinstance(o, np.integer):
            return int(o)
        if isinstance(o, np.ndarray):
            return None
        return o

    out = {"counts": res["counts"], "tests": res["tests"], "paths": res["paths"], "profiles": res["profiles"],
           "search": {nm: {"info": S["info"], "null": S["null"], "repl": S["repl"], "pop": S["pop"],
                           "leaves": {k: [{kk: vv for kk, vv in lf.items() if kk != "mask"} for lf in v]
                                      for k, v in S["leaves"].items()},
                           "tree": [{"label": lab, "stats": yd} for lab, m, yd in S["tree"]]}
                      for nm, S in search.items()},
           "search_noshift": {nm: {"info": S["info"], "null": S["null"], "repl": S["repl"],
                                   "leaves": {k: [{kk: vv for kk, vv in lf.items() if kk != "mask"} for lf in v]
                                              for k, v in S["leaves"].items()}}
                              for nm, S in search_raw.items()},
           "profile_medians": res.get("profile_medians"),
           "descriptive": {nm: [{"label": lab, "stats": yd} for lab, yd in g] for nm, g in desc.items()},
           "artifacts": {nm: [{"label": lab, "stats": yd} for lab, yd in g] for nm, g in arts.items()},
           "smd_top": {nm: {p: rows[:25] for p, rows in d.items()} for nm, d in smd_res.items()},
           "terciles": {f"{f}|{nm}": [{"label": lab, "stats": yd} for lab, yd in g] for (f, nm), g in terc.items()}}
    (OUT / "A1_results.json").write_text(json.dumps(clean(out), ensure_ascii=False, indent=1), encoding="utf-8")
    log("wrote A1_results.json, A1_leaves.csv, A1_smd.csv")


NARRATIVE = {
    "TOP": """
## Tóm tắt (đọc phần này trước)

- Câu hỏi: lõi M15 causal âm vì đâu? Lỗ nằm ở kiểu lệnh nào? Lệnh thắng khác lệnh thua ở điểm nào?
- **Lỗ chia cho hai kiểu thua, không phải một.** Lõi 1.067 lệnh: "chạm B rồi xuyên luôn" (STOP_FAST) gánh 42,5% tổng R thua; "phản ứng rồi thất bại" (STOP_REACT) 37,2%; "dừng lỗ chậm" (STOP_SLOW) 20,2%. Năm 2023 STOP_FAST nặng nhất (54%). Năm 2024–2026 STOP_REACT hơi lớn hơn STOP_FAST (40–43% so với 36–39%).
- **STOP_FAST là phá mức thật, không phải râu nhiễu.** 76% nến M15 chứa điểm vào đóng qua B. Giá xuyên B trung vị 2,3 ATR trong 30 phút. 29% dính dừng lỗ ngay phút vào.
- **STOP_REACT lời trước rồi mới thua.** Lời tối đa trung vị +1,0R. Nến M5 chạm chỉ đóng qua B ở 29% ca, nhưng nến H1 chứa điểm vào đóng qua B ở 52% ca (WIN 12%).
- **Không tìm được nhóm nào (chỉ dùng dữ liệu tại T) ổn định qua các năm.** Đã tính 136 nghìn lá (≤ 2 điều kiện) trên 2023–24. Lá tốt nhất và tệ nhất không hơn đối chứng ngẫu nhiên (p 0,31 và 0,27). 50 lá thắng tốt nhất chỉ giữ dấu ở cả 2025 và 2026 trong 13/50 lá (lõi: 18/50).
- **Khác biệt ổn định nhất (cả 4 năm):**
  1. STOP_FAST tới B bằng một cú giật: phút M1 đã đóng cuối còn cách B 0,49 ATR (WIN 0,39). 5 phút cuối đi về B 0,82 ATR (WIN 0,68).
  2. STOP_FAST xảy ra khi thị trường đang yên: ATR5 thấp so với 5 ngày, ATR H1 ở phân vị thấp, biên độ ngày còn nhỏ. Dừng lỗ 1 ATR5 vì vậy nhỏ so với cú giật. Spread chiếm phần lớn hơn của dừng lỗ.
  3. Lệnh thua có setup cũ hơn và nhịp hồi dài, sâu hơn (cả STOP_FAST lẫn STOP_REACT).
  4. B có nhiều vùng HTF chồng lên (higher, grade, GAP, DOJI, GAP ẩn) thì STOP_FAST nhiều hơn. Khớp doc 37: grade hại.
- **Nhưng lọc theo ngưỡng không cứu được.** Các đặc trưng trên đẩy STOP_FAST về một đầu và STOP_SLOW về đầu kia; WIN nằm giữa. Bảng tercile (mục 3b) đổi chiều theo năm.
- Gợi ý (chưa kiểm): vấn đề nằm ở **cách vào lệnh** (lệnh chờ tại B khớp cả khi giá lao qua) và **đơn vị rủi ro** (ATR5 của nến yên), hơn là thiếu một bộ lọc. 5 giả thuyết ở mục 5.
""",
    "S1": """
- Mọi lệnh thua đều là −1R. Nên "% tổng R thua" gần bằng tỷ lệ số lệnh thua của lớp đó.
- WIN mang 98–99% tổng R thắng. TIMEOUT không đáng kể.
- Cả ba lớp thua đều lớn ở mọi năm và mọi quần thể. Không có một lớp duy nhất gánh hết lỗ.
- `post_through` (nến M5 chạm đóng qua B) tách STOP_FAST / STOP_SLOW (≈ 80% / 65%) khỏi WIN / STOP_REACT (≈ 23% / 29%). Nó không bắt được STOP_REACT. Vì vậy nhóm `through = 0` của doc 37 vẫn chứa nhiều lệnh thua.
""",
    "ART": """
- `fresh_after_T` = 1 (268 ca): −0,63 / −0,49 / −0,34 / −0,43. Ca cơ học: setup chỉ thành FRESH khi phút T đóng. Chỉ 2 ca trong lõi. Đã bỏ ở mục 2–3.
- `approach` = 0 và "phút T mở đã qua B": −0,41 tới −0,66 mọi năm. Nhưng gần như không có trong lõi (lõi đã qua cổng tiếp cận). Không giải thích lỗ của lõi.
- Có khoảng trống dữ liệu ngay trước T (`prev_gap_min` > 1, mở phiên): 43 ca, gần như toàn thua. Chỉ 1 ca trong lõi.
- Giờ 21–23 (quanh giờ qua đêm của sàn): ALL âm cả 4 năm (−0,35 / −0,47 / −0,31 / −0,36), mẫu 23–89 ca mỗi năm. Trong lõi chỉ 5–14 ca mỗi năm, chưa rõ.
- Spread: tercile 2023–24 của `spread_prev_R` chỉ tách năm (2025–26 gần như không còn ca spread cao vì ATR tăng). Trong từng năm: tercile spread cao tệ nhất ở 2023 (−0,39) và 2024 (−0,23), không tệ ở 2025 (−0,09) và 2026 (−0,03). Spread là chi phí thật ở 2023–24, gần như hết tác dụng ở 2025–26.
""",
    "S2": """
**Kết quả chính: không có nhóm causal nào ổn định.**

- Lá tốt nhất và tệ nhất trên 2023–24 không hơn đối chứng dịch vòng. ALLX: p 0,31 (R TB cao nhất) và 0,27 (thấp nhất). Lõi: p 0,29 và 0,59.
- Chỉ "tổng R cao nhất" của ALLX ở biên (p 0,045). Lá đó là WT1 `min_breakA_to_T ≤ 311 VÀ h4_411_fresh_same > 4`: +0,08 / +0,15 → 2025 +0,05 → 2026 −0,13. Không giữ ở GIỮ LẠI 2026.
- 50 lá thắng tốt nhất (ALLX): giữ dấu ở 2025 29/50, ở 2026 24/50, cả hai 13/50 — như tung đồng xu. 50 lá thua nặng nhất: 20/50, 22/50, 10/50.
- Lõi: 50 lá thắng tốt nhất giữ dấu ở 2025 37/50, nhưng ở 2026 chỉ 22/50. Lá thua: 36/50 và 25/50.
- "Nhóm thua lớn nhất theo tổng R" gần như là cả quần thể (ví dụ LT1 có 2.146 / 2.443 ca KHÁM PHÁ). Tức là "mọi thứ đều âm", không phải một nhóm riêng.
- Ví dụ lá đẹp trên KHÁM PHÁ rồi hỏng: WM1 `h4_411_fresh_same > 4 VÀ path_opp_m30 > 18`: +0,40 / +0,28 → 2025 −0,01 → 2026 −0,21.
- Cây tham lam ALLX: trong nút `h4_411_fresh_same > 4`, nhánh `min_breakA_to_T > 311` (phá A đã hơn ~5 giờ mới chạm B) tệ hơn nhánh còn lại cả 4 năm: −0,39 / −0,24 / −0,23 / −0,24 so với +0,08 / +0,15 / +0,05 / −0,13. Đây là manh mối cho giả thuyết H3, chưa phải luật.
- Cây lõi: `h1_411_last_age_h ≤ 3,8` (vừa có setup H1 mới trong 3,8 giờ) −0,42 / −0,46 / −0,29 / −0,22: tệ hơn lõi ở 2023–25, bằng lõi ở 2026. Lá `h1_411_last_age_h > 3,8 VÀ d1_last_body_atr > 0,47`: +0,11 / +0,32 / +0,42 / −0,09 → qua KIỂM CHỨNG 2025, hỏng ở GIỮ LẠI 2026.
- Kết luận: đặc trưng tại T hiện có không tách được một nhóm có lợi thế. Thêm bộ lọc vào lõi hiện tại khó cứu được lõi.
""",
    "S3": """
- Cách đọc: "WIN − STOP_FAST" âm nghĩa là STOP_FAST có giá trị lớn hơn WIN.
- Ổn định 4/4 năm và lớn nhất (|SMD| 0,2–0,4): `prev_close_dist_atr`, `atr5_rel`, `spread_prev_R`, `pull_atr`, `ext_beyondA_atr`, `pull_min`, `h1_atr_pct`, `d1_range_sofar_rel`.
- Tách hai kiểu thua rõ nhất: `prev_close_dist_atr` (STOP_REACT − STOP_FAST −0,36 / −0,39 / −0,43 / −0,56; lõi cũng 4/4).
- WIN so với STOP_REACT: khác biệt nhỏ (|SMD| ≤ 0,27). Ổn định nhất: STOP_REACT có setup cũ hơn (`min_ready_to_T`), phá A lâu hơn (`min_breakA_to_T`), nhịp hồi dài hơn (`pull_min`, `pull_atr`). WIN hơi hay có nến phá A dạng engulf (`b2_engulf`).
- Gần như không khác (|SMD| < 0,1 hoặc đổi dấu theo năm): Fresh thật (`ss_never_touched_*`, `ss_le3_*`, `ss_touch_no_min`), khoảng tới cản (`road_r`), burst, phiên, BUY/SELL, hướng HTF (`*_lastflip_al`, `*_trend_al`).
- `path_opp_*` (số vùng ngược vai trên đường đi) lớn hơn ở WIN / STOP_REACT. Có thể chỉ vì đường đi rộng hơn khi ATR5 lớn (đường đi = 2 × ATR5), không phải vì cản.
""",
    "S3B": """
- Quy tắc chọn (đặt trước khi xem bảng): mỗi cặp so sánh lấy 5 đặc trưng số đầu tiên có cùng dấu 4/4 (bỏ `approach`). Điểm cắt = tercile 2023–24.
- Phần lớn không có bậc thang R ổn định:
  - `prev_close_dist_atr` (ALLX): tercile giữa tốt nhất ở 2024–26 (−0,03 / +0,02 / +0,03), nhưng tệ nhất ở 2023 (−0,27). Lõi không lặp lại.
  - `atr5_rel` thấp: tệ nhất 2023–24 (−0,32 / −0,18), không tệ ở 2025–26 (−0,06 / −0,03).
  - `pull_atr` cao: tệ nhất 2023 và 2025, không ở 2024 và 2026.
  - `min_ready_to_T` > 2.344 phút (ALLX): tệ nhất cả 4 năm (−0,35 / −0,17 / −0,14 / −0,12), nhưng chênh nhỏ ở 2025–26 và lõi không lặp lại ở 2024.
- Lý do: các đặc trưng này đẩy STOP_FAST về một đầu và STOP_SLOW về đầu kia (bảng 4a). Lọc một đầu chỉ đổi kiểu thua.
""",
    "S4": """
### Chạm B rồi xuyên luôn (STOP_FAST)

- Giá tới B bằng cú giật. Phút M1 đã đóng cuối còn cách B 0,49 ATR (WIN 0,39). 5 phút cuối đi 0,82 ATR về B (WIN 0,68). Phút vào có biên độ 1,0 ATR (WIN 0,69).
- Trước đó thị trường yên. ATR5 so với 5 ngày 1,12 (WIN 1,20). Phân vị ATR H1 0,34 (WIN 0,45). Biên độ ngày đã chạy 0,60 ATR D1 (WIN 0,66). Spread / dừng lỗ 0,095 (WIN 0,070).
- Setup "to" so với ATR5: |A − B| 2,34 ATR (WIN 2,06), nhịp hồi 5,9 ATR (WIN 4,6).
- B nằm trong nhiều vùng HTF hơn: `higher` 72% (WIN 64%), `grade_cb` 50% (WIN 41%), GAP ẩn cùng vai nhiều hơn.
- Sau T là phá thật: nến M15 đóng qua B 76%, H1 65%, xuyên 2,3 ATR trong 30 phút. 29% dính dừng lỗ ngay phút vào.
- Tóm lại: một xung lực tới B, trong khi dừng lỗ được tính trên nến yên. Mức B không chặn được xung lực.

### Phản ứng rồi thất bại (STOP_REACT)

- Lúc vào gần giống WIN: khoảng cách phút trước, tốc độ tới B, biến động, spread đều ngang WIN.
- Khác WIN ở "tuổi": setup chờ lâu hơn (trung vị 1.214 phút so với 898), nhịp hồi lâu hơn (66 so với 55 phút) và sâu hơn (4,9 so với 4,6 ATR). Khác biệt nhỏ.
- Sau T: lời trung vị +1,0R rồi quay lại. Nến H1 chứa điểm vào đóng qua B 52% (WIN 12%). Xuyên 1,1 ATR trong 30 phút.
- Tóm lại: B giữ lúc đầu nhưng thua trên khung H1. Đặc trưng tại T gần như không báo trước.

### Thắng (WIN)

- Nằm giữa mọi thang đo: không tới quá nhanh (như STOP_FAST), không quá chậm (như STOP_SLOW).
- Gần như không để nến đóng qua B: M5 23%, M15 15%, H1 12%. 94% chạm chốt lời trước khi chạm râu xa nến B.

### STOP_SLOW (để so)

- Ngược STOP_FAST: tới B chậm (0,33 ATR, 0,62 ATR / 5 phút), setup nhỏ, nhịp hồi ngắn. Giá đứng quanh B rồi trôi qua (M15 đóng qua B 79%).

**Hệ quả:** hai kiểu thua nằm ở hai đầu ngược nhau của cùng thang đo "năng lượng tới B". Một ngưỡng lọc không bắt được cả hai. Cần đổi luật vào lệnh, không phải thêm ngưỡng.
""",
    "S5": """
Mỗi giả thuyết chỉ đổi một nhóm luật. Phải đo causal, báo từng năm 2023–2026, tick 2026, số mẫu, sụt vốn. Không chọn theo tổng R.

**H1 — Lệnh chờ mù tại B bị xung lực xuyên qua; cần điểm vào xác nhận.** (Rare tr.9, tr.13: vào xác nhận bằng nến LTF từ chối; 411 tr.16: GOLD hồi "chính xác", không phải hồi sâu.)
- Bằng chứng: STOP_FAST tới B nhanh hơn (`prev_close_dist_atr` STOP_REACT − STOP_FAST −0,36 / −0,39 / −0,43 / −0,56; WIN − STOP_FAST −0,11 / −0,40 / −0,31 / −0,28; lõi 4/4). Nến M15 đóng qua B ở 76% STOP_FAST. Nhóm mô tả "nến M15 chứa điểm vào không đóng qua B" +0,33 / +0,42 / +0,44 / +0,49 (không giao dịch được, chỉ cho thấy lợi thế nằm sau lúc chạm).
- Kiểm: chỉ đổi điểm vào. Ví dụ vào khi nến M1 hoặc M5 đầu tiên sau lúc chạm đóng lại phía lệnh; giá khớp = giá mở nến kế tiếp; giữ dừng lỗ 1 ATR5. Đo lại từ đầu (giá khớp khác B).
- Độ mạnh: vừa (cơ chế rõ, chưa có số của luật).

**H2 — Đơn vị rủi ro sai chế độ biến động; dừng lỗ nằm trong nến B.** (411 tr.11-12: vùng = cả nến ISL gồm râu.)
- Bằng chứng: STOP_FAST có `atr5_rel`, `h1_atr_pct`, `d1_range_sofar_rel` thấp hơn WIN cả 4 năm (SMD +0,33 / +0,33 / +0,19 / +0,23 cho `atr5_rel`). 60% lệnh dừng lỗ dính khi giá chưa tới râu xa nến B. Nhưng chỉ 18% STOP_FAST và 14% STOP_REACT chạm chốt lời trước râu xa nến B. Nới dừng lỗ ra ngoài nến B cứu được ít, và làm R nhỏ đi.
- Kiểm: chỉ đổi dừng lỗ. (a) dừng lỗ ở râu xa nến B + spread; (b) dừng lỗ theo ATR khung lớn hơn (M15 hoặc H1). Tính lại R.
- Độ mạnh: yếu–vừa.

**H3 — Nhịp hồi quá lâu hoặc quá sâu: câu chuyện phá vỡ đã hết.** (411 tr.4-5: chu kỳ phá → hồi → vào; Rare tr.3-5, tr.7: chuyển quyền kiểm soát.)
- Bằng chứng: WIN − STOP_REACT `min_ready_to_T` −0,23 / −0,23 / −0,09 / −0,05; `min_breakA_to_T` −0,17 / −0,12 / −0,02 / −0,07; `pull_min`, `pull_atr` cùng hướng 4/4. Cây ALLX: phá A > 311 phút tệ hơn nhánh còn lại cả 4 năm. Tercile `min_ready_to_T` cao tệ nhất 4/4 ở ALLX. Hiệu ứng nhỏ và giảm ở 2025–26; lõi không lặp lại 2024.
- Kiểm: chỉ thêm giới hạn thời gian từ phá A tới chạm B, cố định một lần trước khi đo (không dò nhiều số).
- Độ mạnh: yếu–vừa.

**H4 — Chồng vùng HTF tại B là vùng tắc, không phải hỗ trợ; cốt truyện HTF đúng nghĩa chưa được cài.** (Rare tr.3-5 phá bằng thân, tr.7-11 cốt truyện, tr.14-20 GAP nội bộ; 411 tr.14 MTF.)
- Bằng chứng: `higher`, `grade_cb`, `n_zones`, `ss_gap`, `ss_doji`, `hidden_gap_same` lớn hơn ở STOP_FAST cả 4 năm. Doc 37: grade hại, Fresh gần như luôn là mức đã đổi vai nhiều lần. Hướng HTF (đổi vai cuối, nến động lực, xu hướng pivot) gần như không tách WIN. Riêng `ss_lastflip_body` (vùng đổi vai bằng THÂN nến, Rare tr.5) hơi bảo vệ khỏi STOP_FAST (+0,09 / +0,12 / +0,16 / +0,07 so với STOP_REACT; +0,00 / +0,10 / +0,13 / +0,10 so với WIN). Tín hiệu HTF khác duy nhất: thân nến D1 vừa đóng lớn (`d1_last_body_atr`, không xét hướng) đi với WIN (ALLX WIN − STOP_FAST +0,09 / +0,15 / +0,10 / +0,05; lõi WIN − STOP_REACT +0,12 / +0,04 / +0,40 / +0,38). Cây lõi cũng chọn nó (mục 2.2), nhưng lá tốt hỏng ở 2026.
- Kiểm: chỉ thay cổng `higher` (đếm vùng H4/D1) bằng một luật cốt truyện: có setup H4/D1 cùng hướng đã FRESH và B nằm trong vùng bị phá bằng thân. So với bỏ hẳn cổng `higher`.
- Độ mạnh: vừa cho phần "chồng vùng hại"; yếu cho phần "cốt truyện giúp".

**H5 — Chi phí và giờ qua đêm.** (Không có trong PDF.)
- Bằng chứng: `spread_prev_R` lớn hơn ở STOP_FAST cả 4 năm. Tercile spread cao trong năm tệ nhất ở 2023 (−0,39) và 2024 (−0,23), không ở 2025–26. Giờ 21–23 âm cả 4 năm (ALL, mẫu nhỏ).
- Kiểm: bỏ giờ 21–23 và ca spread > một tỷ lệ dừng lỗ cố định; đo trên tick 2026.
- Độ mạnh: vừa cho 2023–24; gần như không có ở 2025–26. Không cứu được lõi 2025–26.

**Không thấy bằng chứng:** khoảng tới cản (roadblock), burst, Fresh thật của từng loại vùng, GAP theo đường, BUY/SELL (trong so lớp), phiên giao dịch.
""",
    "TAIL": """
## 7. Giới hạn và cảnh báo

- Đã tính khoảng 0,5 triệu lá / nhóm. Nhiều lá đẹp là do may. Chỉ tin đối chứng và lặp lại, không tin từng lá.
- Luật lệch phân bố (mục 2) và việc bỏ `r6`, `r24` (đơn vị giá) được thêm SAU lần chạy đầu. Lần đầu, lá thua bị `spread_prev_R > 0,168` (gần như chỉ năm 2023) và `r6` chiếm. Luật chỉ dùng giá trị đặc trưng, không dùng kết quả 2025–26. Bản không có luật (dòng tóm tắt mục 2) cho cùng kết luận.
- SMD, bảng trung vị và bảng mục 1 dùng cả 4 năm (mô tả). Chúng không phải luật chọn trên KHÁM PHÁ. Cột "KP→sau" cho biết dấu của 2023–24 có giữ ở 2025–26 không.
- Tick 2026 không có ở mức từng ứng viên trong bảng này. Các nhóm trên chưa đo lại bằng tick.
- Lệnh chồng thời gian. Sụt vốn của một nhóm không phải đường vốn thật.
- Lớp STOP_FAST / STOP_REACT / STOP_SLOW và mọi cột `post_` dùng thông tin sau T. Chỉ để giải phẫu.
- `prev_close_dist_atr` là đặc trưng mới của A1, chưa qua kiểm V độc lập. Nó chỉ đọc phút M1 đã đóng ngay trước T (script kiểm `t + 60 ≤ T` cho mọi dòng).
- Không chạy git, MT5, MetaEditor. Không sửa file có sẵn. Không có mã gửi lệnh.
""",
}


if __name__ == "__main__":
    sys.exit(main())
