#!/usr/bin/env python3
"""R411 r38 / A3: source concepts of the PDFs (Secret Of 411, Rare SnR) measured on the causal M15 candidates.

Root-cause research only. No rule change, no threshold search, no order code, no MT5.
Each test = ONE logic group split (known at T) of the candidates; outcome = benchmark post_result_R (label only).

Inputs (read only):
  local/r411-causal-v2-r38/joined.csv                 (4,897 M15 candidates x 220 columns, verified causal)
  MQL export m1_parity_v4 + candles (only for the extra zone features, via the r38 features-htf module)
  Common/Files/R411/causal_v2_tick_v2_all_d0_s0.csv   real-tick 2026 results of every graded M15 candidate
  local/r411-causal-v2-route/run1/tick_input_all_map.csv   (tick id -> setup_id)
Outputs (local/r411-causal-v2-r38/):
  A3_extra_features.csv   per-family Fresh state + HSL proxy (computed causally, truncate-checked)
  A3_cells.csv            every number of every table
  A3_tests.csv            one row per test x population (diffs, CIs, signs, verdict)
  A3-pdf-concepts.md      Vietnamese report (prose from A3_conclusions.md is appended when the file exists)

Pre-registered protocol (fixed before looking at any outcome of these splits):
  populations  ALL    = M15 candidates with fresh_after_T = 0 and approach = 1 (mechanical artefacts out)
               GRADED = ALL and grade_cb = 1;  CORE = core_cb = 1 and fresh_after_T = 0
  periods      2023, 2024, 2025, 2026 (Jan-Sep); DISCOVERY = 2023+2024, VALIDATION = 2025, HOLDOUT = 2026 + tick 2026
  cell         n, mean R, win rate (R > 0), max drawdown (R, trades in time order), 95% CI by bootstrap of DAYS
               (numpy default_rng(38), 2000 reps)
  diff         mean(good level) - mean(bad level); good/bad = the PDF prediction where the PDF gives one, else the
               level order stated in the test (direction 'none'); CI by joint bootstrap of days
  pass DISCOVERY  (ALL)  CI of the DISCOVERY diff excludes 0 AND 2023 and 2024 diffs have its sign
  hold            2025 diff has the same sign (VALIDATION) and 2026 diff has the same sign (HOLDOUT);
                  tick 2026 (GRADED) reported next to it
Run: python -B scripts/research-r411-causal-v2-r38-a3-pdf-concepts.py [--reuse-extra]
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import math
import random
import sys
import time as _time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "local" / "r411-causal-v2-r38"
JOINED = OUT / "joined.csv"
EXTRA = OUT / "A3_extra_features.csv"
TICK_MAP = ROOT / "local" / "r411-causal-v2-route" / "run1" / "tick_input_all_map.csv"
NREP = 2000
SEED = 38
YEARS = (2023, 2024, 2025, 2026)
PERIODS = (("2023", (2023,)), ("2024", (2024,)), ("2025", (2025,)), ("2026", (2026,)),
           ("D", (2023, 2024)), ("ALL", YEARS))
PNAME = {"2023": "2023", "2024": "2024", "2025": "2025", "2026": "2026", "D": "Khám phá 23–24", "ALL": "2023–26"}
FAM = ("struct", "classic", "gap", "doji")
NAN = float("nan")


# ---------------------------------------------------------------- extra causal features (zone level)
def load_htf_module():
    spec = importlib.util.spec_from_file_location("r38_htf", ROOT / "scripts" / "research-r411-causal-v2-r38-features-htf.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def extra_features(htf, d, c) -> dict:
    """Known at T: matched zones (price_match: known_at <= T, lineage), roles/epochs/Fresh from zone_events time <= T,
    flip-bar body from closed zone-TF bars (replay). Same conventions as feat_htf.csv."""
    T, B, side = c["T"], c["B"], c["side"]
    z = d.z
    fam = {g: [0, 0, 0] for g in range(4)}            # has same-role zone, never-touched fresh, flip-fresh
    h = {"hsl_same_n": 0, "hsl_opp_n": 0, "hsl_noflip_n": 0, "hsl_flipped_n": 0, "hsl_body_n": 0, "hsl_mom_n": 0}
    for zi in htf.route.Zones.price_match(z, "M15", T, B):
        zi = int(zi)
        role, epoch, fresh, nfl, last_flip, touched = htf.zstate(d, zi, T)
        g = int(z.fg[zi])
        if role == side:
            fam[g][0] = 1
            if fresh and epoch == 0:
                fam[g][1] = 1
            elif fresh:
                fam[g][2] = 1
        if bool(z.is_struct[zi]) and z.tf[zi] in ("H4", "D1"):
            if role == side:
                h["hsl_same_n"] += 1
                if last_flip is None:
                    h["hsl_noflip_n"] += 1
                else:
                    rp = htf.replay(d, zi, T, role, last_flip)
                    h["hsl_flipped_n"] += 1
                    h["hsl_body_n"] += int(rp["flip_body"])
                    h["hsl_mom_n"] += int(rp["flip_mom"])
            else:
                h["hsl_opp_n"] += 1
    out = {}
    for g in range(4):
        has, nev, ff = fam[g]
        out[f"fam_{FAM[g]}"] = "NONE" if not has else "NEVER" if nev else "FLIPFRESH" if ff else "USED"
    out.update(h)
    return out


EXTRA_COLS = [f"fam_{f}" for f in FAM] + ["hsl_same_n", "hsl_opp_n", "hsl_noflip_n", "hsl_flipped_n", "hsl_body_n",
                                         "hsl_mom_n"]


def build_extra(log) -> dict:
    htf = load_htf_module()
    t0 = _time.time()
    d = htf.load_data(log=log)
    rows = {}
    for i, c in enumerate(d.cands):
        rows[c["setup_id"]] = extra_features(htf, d, c)
    log(f"extra features: {len(rows)} candidates ({_time.time() - t0:.1f}s)")
    # truncate invariance: same features on data cut at T (300 random candidates, seed 38)
    rnd = random.Random(SEED)
    sample = rnd.sample(range(len(d.cands)), 300)
    bad = 0
    for i in sample:
        c = d.cands[i]
        if extra_features(htf, htf.truncate(d, c["T"]), c) != rows[c["setup_id"]]:
            bad += 1
    log(f"truncate(data, T) check: 300 candidates, {bad} with any different extra feature")
    if bad:
        raise SystemExit("extra features not causal")
    with open(EXTRA, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["setup_id"] + EXTRA_COLS)
        for c in d.cands:
            w.writerow([c["setup_id"]] + [rows[c["setup_id"]][k] for k in EXTRA_COLS])
    del d
    return rows


def read_extra() -> dict:
    with open(EXTRA, "r", encoding="utf-8", newline="") as f:
        return {r["setup_id"]: r for r in csv.DictReader(f, delimiter=";")}


# ---------------------------------------------------------------- data
def load_joined() -> list[dict]:
    with open(JOINED, "r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def load_tick(rows: list[dict], log) -> dict:
    """setup_id -> tick R (2026 real ticks, graded candidates). Cross-checks the candle result column."""
    res = {}
    with open(Path(__import__("os").environ["APPDATA"]) / "MetaQuotes/Terminal/Common/Files/R411/causal_v2_tick_v2_all_d0_s0.csv",
              "r", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            res[r["id"]] = r
    with open(TICK_MAP, "r", encoding="utf-8", newline="") as f:
        mp = list(csv.DictReader(f, delimiter=";"))
    post = {r["setup_id"]: float(r["post_result_R"]) for r in rows}
    out, mism, miss = {}, 0, 0
    for m in mp:
        r = res[m["id"]]
        if abs(float(r["ohlc_r"]) - post[m["setup_id"]]) > 1e-5:
            mism += 1
        if r["status"] in ("target", "stop", "timeout"):
            out[m["setup_id"]] = float(r["tick_r"])
        else:
            miss += 1
    log(f"tick 2026: {len(mp)} graded rows, {len(out)} with a tick result, {miss} missing; candle R mismatch {mism}")
    return out


# ---------------------------------------------------------------- statistics
def max_dd(r_sorted: np.ndarray) -> float:
    if len(r_sorted) == 0:
        return NAN
    cum = np.cumsum(r_sorted)
    peak = np.maximum.accumulate(np.concatenate([[0.0], cum]))[1:]
    return float(max(0.0, np.max(peak - cum)))


def _day_index(days):
    ud, inv = np.unique(days, return_inverse=True)
    return len(ud), inv


def boot_mean(r: np.ndarray, days: np.ndarray):
    if len(r) < 2:
        return NAN, NAN
    nd, inv = _day_index(days)
    s, n = np.bincount(inv, weights=r, minlength=nd), np.bincount(inv, minlength=nd).astype(float)
    idx = np.random.default_rng(SEED).integers(0, nd, (NREP, nd))
    m = s[idx].sum(1) / np.maximum(n[idx].sum(1), 1e-12)
    return float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))


def boot_diff(ra, da, rb, db):
    if len(ra) < 2 or len(rb) < 2:
        return NAN, NAN
    nd, inv = _day_index(np.concatenate([da, db]))
    ia, ib = inv[:len(ra)], inv[len(ra):]
    sa, na = np.bincount(ia, weights=ra, minlength=nd), np.bincount(ia, minlength=nd).astype(float)
    sb, nb = np.bincount(ib, weights=rb, minlength=nd), np.bincount(ib, minlength=nd).astype(float)
    idx = np.random.default_rng(SEED).integers(0, nd, (NREP, nd))
    ca, cb = na[idx].sum(1), nb[idx].sum(1)
    ok = (ca > 0) & (cb > 0)
    m = sa[idx].sum(1)[ok] / ca[ok] - sb[idx].sum(1)[ok] / cb[ok]
    return float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))


def cell(r: np.ndarray, t: np.ndarray, days: np.ndarray, thr: np.ndarray | None = None, sp: np.ndarray | None = None):
    n = len(r)
    if n == 0:
        return {"n": 0, "mean": NAN, "win": NAN, "dd": NAN, "lo": NAN, "hi": NAN, "through": NAN, "sp": NAN}
    o = np.argsort(t, kind="stable")
    lo, hi = boot_mean(r, days)
    out = {"n": n, "mean": float(r.mean()), "win": float(np.mean(r > 0)), "dd": max_dd(r[o]), "lo": lo, "hi": hi}
    out["through"] = float(np.nanmean(thr)) if thr is not None and np.any(~np.isnan(thr)) else NAN
    out["sp"] = float(np.mean(sp)) if sp is not None else NAN
    return out


# ---------------------------------------------------------------- tests (pre-registered)
def fnum(r, k):
    v = r.get(k, "")
    return float(v) if v not in ("", None) else NAN


def lab_al(k):
    def f(r):
        v = fnum(r, k)
        return "" if math.isnan(v) else "THUẬN" if v > 0 else "NGƯỢC" if v < 0 else "TRUNG TÍNH"
    return f


def lab_bin(k, yes="1", no="0"):
    def f(r):
        v = fnum(r, k)
        return "" if math.isnan(v) else (yes if v >= 1 else no)
    return f


def lab_pos(k, yes, no):
    def f(r):
        v = fnum(r, k)
        return "" if math.isnan(v) else (yes if v > 0 else no)
    return f


def lab_recency(r):
    v = fnum(r, "ss_since_flip_min_m")
    if math.isnan(v):
        return "CHƯA ĐỔI VAI"
    return "≤4h" if v <= 240 else "4–24h" if v <= 1440 else ">24h"


def lab_near(r):
    v = fnum(r, "path_opp_near_R")
    if math.isnan(v):
        return "KHÔNG CÓ"
    return "≤0,5R" if v <= 0.5 else ">0,5R"


def lab_fam(g):
    return lambda r: r[f"fam_{g}"] if r[f"fam_{g}"] != "NONE" else ""


def lab_gapline(r):
    b, l = int(r["gap_fresh_band"]), int(r["gap_fresh_line"])
    return "DẢI+ĐƯỜNG" if b else "CHỈ ĐƯỜNG" if l else "KHÔNG FRESH"


def lab_gradeline(r):
    if r["grade_cb_line"] != "1":
        return ""
    return "GRADE DẢI" if r["grade_cb"] == "1" else "CHỈ GRADE ĐƯỜNG"


def lab_hsl_same(r):
    return "CÓ HSL CÙNG VAI" if int(r["hsl_same_n"]) > 0 else "KHÔNG"


def lab_hsl_body(r):
    if int(r["hsl_same_n"]) == 0:
        return ""
    if int(r["hsl_body_n"]) > 0:
        return "PHÁ BẰNG THÂN"
    if int(r["hsl_flipped_n"]) > 0:
        return "CHỈ ĐÓNG QUA"
    return "CHƯA ĐỔI VAI"


def lab_hsl_opp(r):
    return "CÓ HSL NGƯỢC VAI" if int(r["hsl_opp_n"]) > 0 else "KHÔNG"


def lab_htfpath(r):
    return "CÓ H4/D1" if fnum(r, "path_opp_h4") + fnum(r, "path_opp_d1") > 0 else "KHÔNG"


T_ = []


def T(tid, concept, title, fn, good, bad, pred, pdf, how, extra_levels=()):
    T_.append({"id": tid, "concept": concept, "title": title, "fn": fn, "good": good, "bad": bad, "pred": pred,
               "pdf": pdf, "how": how, "levels": [good, bad] + list(extra_levels)})


# a) HTF -> LTF storyline
for tf, tfn in (("h1", "H1"), ("h4", "H4"), ("d1", "D1")):
    T(f"a_{tf}_flip", "a", f"Cốt truyện đổi vai {tfn} (10 FLIP cuối)", lab_al(f"{tf}_flipnet10_al"), "THUẬN", "NGƯỢC",
      "thuận tốt hơn", "Rare tr.7-11; 411 tr.14", f"{tf}_flipnet10_al", ("TRUNG TÍNH",))
    T(f"a_{tf}_trend", "a", f"Xu hướng pivot {tfn} (2 đỉnh + 2 đáy)", lab_al(f"{tf}_trend_al"), "THUẬN", "NGƯỢC",
      "thuận tốt hơn", "411 tr.14", f"{tf}_trend_al", ("TRUNG TÍNH",))
    T(f"a_{tf}_mom", "a", f"Nến động lực gần nhất {tfn}", lab_al(f"{tf}_mom_al"), "THUẬN", "NGƯỢC",
      "thuận tốt hơn", "Rare tr.7, tr.10", f"{tf}_mom_al")
    T(f"a_{tf}_lastflip", "a", f"FLIP cuối {tfn}", lab_al(f"{tf}_lastflip_al"), "THUẬN", "NGƯỢC",
      "thuận tốt hơn", "Rare tr.7", f"{tf}_lastflip_al")
# b) flip quality
T("b_flip_body", "b", "Vùng cùng vai đổi vai gần nhất: nến đổi vai có thân phủ cả vùng", lab_bin("ss_lastflip_body", "THÂN", "KHÔNG"),
  "THÂN", "KHÔNG", "thân tốt hơn", "Rare tr.5", "ss_lastflip_body")
T("b_flip_mom", "b", "Vùng cùng vai đổi vai gần nhất: nến đổi vai là nến động lực", lab_bin("ss_lastflip_mom", "ĐỘNG LỰC", "KHÔNG"),
  "ĐỘNG LỰC", "KHÔNG", "động lực tốt hơn", "Rare tr.7, tr.21", "ss_lastflip_mom")
T("b_recency", "b", "Thời gian từ lần đổi vai gần nhất (vùng cùng vai)", lab_recency, "≤4h", ">24h", "không có hướng",
  "Rare tr.4", "ss_since_flip_min_m", ("4–24h", "CHƯA ĐỔI VAI"))
# c) true Fresh
T("c_never_any", "c", "Có vùng cùng vai chưa từng bị chạm (Fresh thật)", lab_bin("ss_never_touched_any", "CÓ", "KHÔNG"),
  "CÓ", "KHÔNG", "Fresh thật tốt hơn", "411 tr.5; Rare tr.4", "ss_never_touched_any")
T("c_never_struct", "c", "Có vùng cấu trúc cùng vai chưa từng bị chạm", lab_bin("ss_never_touched_struct", "CÓ", "KHÔNG"),
  "CÓ", "KHÔNG", "Fresh thật tốt hơn", "411 tr.5", "ss_never_touched_struct")
T("c_le3_any", "c", "Có vùng cùng vai ở lần chạm ≤ 3 (đếm từ lúc biết vùng)", lab_bin("ss_le3_any", "≤3", ">3"),
  "≤3", ">3", "≤3 lần chạm tốt hơn", "411 tr.14", "ss_le3_any")
T("c_le3_struct", "c", "Có vùng cấu trúc cùng vai ở lần chạm ≤ 3", lab_bin("ss_le3_struct", "≤3", ">3"),
  "≤3", ">3", "≤3 lần chạm tốt hơn", "411 tr.14", "ss_le3_struct")
T("c_le3_ep", "c", "Có vùng cùng vai ở lần chạm ≤ 3 trong kỳ hiện tại (sau đổi vai)", lab_bin("ss_le3_ep_any", "≤3", ">3"),
  "≤3", ">3", "≤3 lần chạm tốt hơn", "411 tr.14; Rare tr.4", "ss_le3_ep_any")
for g in FAM:
    T(f"c_fam_{g}_never", "c", f"Họ {g.upper()}: chưa từng chạm so với đã dùng", lab_fam(g), "NEVER", "USED",
      "chưa chạm tốt hơn", "411 tr.5, tr.14", f"fam_{g} (A3_extra)", ("FLIPFRESH",))
    T(f"c_fam_{g}_flip", "c", f"Họ {g.upper()}: Fresh nhờ đổi vai so với đã dùng", lab_fam(g), "FLIPFRESH", "USED",
      "Fresh do đổi vai tốt hơn", "Rare tr.4", f"fam_{g} (A3_extra)", ("NEVER",))
# d) GAP band vs line
T("d_grade_line", "d", "Grade theo đường GAP: ca chỉ có grade nhờ luật đường", lab_gradeline, "CHỈ GRADE ĐƯỜNG", "GRADE DẢI",
  "không có hướng", "Rare tr.8-9; SPEC 43.12-9", "grade_cb_line vs grade_cb")
T("d_gap_lineonly", "d", "GAP cùng vai: Fresh theo đường nhưng đã chạm theo dải", lab_gapline, "CHỈ ĐƯỜNG", "KHÔNG FRESH",
  "không có hướng", "Rare tr.8-9", "gap_fresh_line / gap_fresh_band", ("DẢI+ĐƯỜNG",))
T("d_gap_band", "d", "GAP cùng vai: Fresh theo dải", lab_gapline, "DẢI+ĐƯỜNG", "KHÔNG FRESH",
  "Fresh tốt hơn", "Rare tr.8-9", "gap_fresh_band", ("CHỈ ĐƯỜNG",))
# e) internal GAP / roadblock in the 2R path
T("e_path_any", "e", "Vùng ngược vai trong đường 2R", lab_pos("path_opp_n", "CÓ", "KHÔNG"), "KHÔNG", "CÓ",
  "không cản tốt hơn", "Rare tr.14; 411 tr.15", "path_opp_n")
T("e_path_fresh", "e", "Vùng ngược vai còn Fresh trong đường 2R", lab_pos("path_opp_fresh", "CÓ", "KHÔNG"), "KHÔNG", "CÓ",
  "không cản tốt hơn", "Rare tr.14", "path_opp_fresh")
T("e_path_gap", "e", "GAP ngược vai (GAP nội bộ) trong đường 2R", lab_pos("path_opp_gap", "CÓ", "KHÔNG"), "KHÔNG", "CÓ",
  "không cản tốt hơn", "Rare tr.14, tr.21", "path_opp_gap")
T("e_path_h4d1", "e", "Vùng ngược vai H4/D1 trong đường 2R", lab_htfpath, "KHÔNG", "CÓ H4/D1",
  "không cản tốt hơn", "Rare tr.14", "path_opp_h4 + path_opp_d1")
T("e_path_m15", "e", "Pivot M15 chưa bị phá trong đường 2R", lab_pos("path_m15_n", "CÓ", "KHÔNG"), "KHÔNG", "CÓ",
  "không cản tốt hơn", "411 tr.15", "path_m15_n")
T("e_path_near", "e", "Khoảng tới vùng ngược vai gần nhất", lab_near, ">0,5R", "≤0,5R", "xa tốt hơn",
  "411 tr.15", "path_opp_near_R", ("KHÔNG CÓ",))
# f) HTF 411 refinement
T("f_same_near", "f", "Setup 411 H1/H4 cùng hướng đang FRESH gần B (≤ 1 ATR H1)", lab_bin("htf411_same_near", "CÓ", "KHÔNG"),
  "CÓ", "KHÔNG", "có tốt hơn", "Rare tr.11; 411 tr.14", "htf411_same_near")
T("f_opp_near", "f", "Setup 411 H1/H4 ngược hướng đang FRESH gần B", lab_bin("htf411_opp_near", "CÓ", "KHÔNG"),
  "KHÔNG", "CÓ", "không có tốt hơn", "411 tr.15", "htf411_opp_near")
T("f_h1_last", "f", "Setup 411 H1 mới nhất cùng hướng", lab_al("h1_411_last_al"), "THUẬN", "NGƯỢC", "thuận tốt hơn",
  "411 tr.14", "h1_411_last_al")
T("f_h4_last", "f", "Setup 411 H4 mới nhất cùng hướng", lab_al("h4_411_last_al"), "THUẬN", "NGƯỢC", "thuận tốt hơn",
  "411 tr.14", "h4_411_last_al")
# g) engulf / body breakout
for k, nm, pr, pdf in (("b1_engulf", "Nến phá B là nến nhấn chìm", "nhấn chìm tốt hơn", "411 tr.7-9"),
                       ("b1_body_break", "Nến phá B đóng qua B (phá bằng thân)", "thân tốt hơn", "Rare tr.3-5"),
                       ("b1_momo", "Nến phá B là nến động lực", "động lực tốt hơn", "Rare tr.10, tr.21"),
                       ("b2_engulf", "Nến phá A là nến nhấn chìm", "nhấn chìm tốt hơn", "411 tr.7-9"),
                       ("b2_body_break", "Nến phá A đóng qua A (phá bằng thân)", "thân tốt hơn", "Rare tr.3-5"),
                       ("b2_momo", "Nến phá A là nến động lực", "động lực tốt hơn", "Rare tr.10, tr.21")):
    T(f"g_{k}", "g", nm, lab_bin(k, "CÓ", "KHÔNG"), "CÓ", "KHÔNG", pr, pdf, k)
T("g_b12_same", "g", "Phá B và phá A trong cùng một nến M15", lab_bin("b12_same_bar", "CÙNG NẾN", "KHÁC NẾN"),
  "CÙNG NẾN", "KHÁC NẾN", "không có hướng", "411 tr.4 (phá 2 lần)", "b12_same_bar")
# h) p2 exceeded
T("h_p2", "h", "Giá vượt p2 trước khi phá A", lab_bin("p2_exceeded", "VƯỢT", "KHÔNG"), "KHÔNG", "VƯỢT",
  "không có hướng", "chủ bot: biến thể nghiên cứu", "p2_exceeded")
# i) ISL / HSL
T("i_hsl_same", "i", "B trùng mức cấu trúc H4/D1 cùng vai (HSL)", lab_hsl_same, "CÓ HSL CÙNG VAI", "KHÔNG",
  "có HSL tốt hơn", "411 tr.6-9", "hsl_same_n (A3_extra)")
T("i_hsl_body", "i", "HSL cùng vai: đổi vai bằng thân so với chỉ đóng qua", lab_hsl_body, "PHÁ BẰNG THÂN", "CHỈ ĐÓNG QUA",
  "thân tốt hơn", "Rare tr.5; 411 tr.14", "hsl_body_n / hsl_flipped_n (A3_extra)", ("CHƯA ĐỔI VAI",))
T("i_hsl_opp", "i", "B trùng mức cấu trúc H4/D1 còn ngược vai (khung lớn chưa đóng qua)", lab_hsl_opp, "KHÔNG",
  "CÓ HSL NGƯỢC VAI", "không có tốt hơn", "Rare tr.4", "hsl_opp_n (A3_extra)")
SS_N_MED = None          # median of ss_n on ALL, DISCOVERY years only (set in main before any outcome is read)


def lab_confl(r):
    return "NHIỀU VÙNG" if int(r["ss_n"]) >= SS_N_MED else "ÍT VÙNG"


T("i_confluence", "i", "Số vùng cùng vai trùng B (\"chợ đêm\"): ≥ trung vị 2023–24 so với dưới", lab_confl, "NHIỀU VÙNG",
  "ÍT VÙNG", "nhiều vùng tốt hơn", "411 tr.6 (chợ đêm)", "ss_n")


# ---------------------------------------------------------------- run
def fmt_n(x, nd=3, sign=True):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "—"
    s = f"{x:+.{nd}f}" if sign else f"{x:.{nd}f}"
    return s.replace("-", "−").replace(".", ",")


def fmt_cell(c):
    if c["n"] == 0:
        return "—"
    ci = f"[{fmt_n(c['lo'], 2)}; {fmt_n(c['hi'], 2)}]" if not math.isnan(c["lo"]) else "[—]"
    return (f"{fmt_n(c['mean'])} {ci}<br>n={c['n']} · thắng {c['win'] * 100:.0f}% · DD {fmt_n(c['dd'], 1, False)}")


def fmt_diff(dv, lo, hi):
    if math.isnan(dv):
        return "—"
    ci = f" [{fmt_n(lo, 2)}; {fmt_n(hi, 2)}]" if not math.isnan(lo) else ""
    return f"{fmt_n(dv)}{ci}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reuse-extra", action="store_true", help="read A3_extra_features.csv instead of recomputing")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    logs = []

    def log(m):
        print(m, flush=True)
        logs.append(m)

    t0 = _time.time()
    rows = load_joined()
    extra = read_extra() if (a.reuse_extra and EXTRA.exists()) else build_extra(log)
    for r in rows:
        e = extra[r["setup_id"]]
        for k in EXTRA_COLS:
            r[k] = e[k]
    # sanity: extra family 'has' flags agree with feat_htf counts; never flag agrees with ss_never_touched_any
    dis = sum(int((r[f"fam_{g}"] != "NONE") != (int(r[f"ss_{g}"]) > 0)) for r in rows for g in FAM)
    dnev = sum(int(any(r[f"fam_{g}"] == "NEVER" for g in FAM) != (r["ss_never_touched_any"] == "1")) for r in rows)
    log(f"cross-check vs feat_htf: family-has disagreements {dis}, never-touched disagreements {dnev}")
    tick = load_tick(rows, log)

    N = len(rows)
    year = np.array([int(r["year"]) for r in rows])
    R = np.array([float(r["post_result_R"]) for r in rows])
    Tt = np.array([r["T"] for r in rows])
    days = np.array([r["T"][:10] for r in rows])
    thr = np.array([fnum(r, "post_through") for r in rows])
    sp = np.array([float(r["spread_prev_R"]) for r in rows])
    side = np.array([r["side"] for r in rows])
    fat = np.array([r["fresh_after_T"] == "1" for r in rows])
    appr = np.array([r["approach"] == "1" for r in rows])
    grade = np.array([r["grade_cb"] == "1" for r in rows])
    core = np.array([r["core_cb"] == "1" for r in rows])
    tickR = np.array([tick.get(r["setup_id"], NAN) for r in rows])
    hast = ~np.isnan(tickR)
    pops = {"ALL": ~fat & appr, "GRADED": ~fat & appr & grade, "CORE": core & ~fat}
    for p, m in pops.items():
        log(f"population {p}: {int(m.sum())} rows; tick 2026 rows {int((m & hast).sum())}")
    global SS_N_MED
    ssn = np.array([int(r["ss_n"]) for r in rows])
    SS_N_MED = float(np.median(ssn[pops["ALL"] & np.isin(year, (2023, 2024))]))
    log(f"ss_n median (ALL, 2023-24, fixed before outcomes): {SS_N_MED:g}")
    pretouch = np.array([fnum(r, "pre_touch") for r in rows])

    cells_out, tests_out = [], []

    def stats(mask):
        out = {}
        for pk, yrs in PERIODS:
            mm = mask & np.isin(year, yrs)
            out[pk] = cell(R[mm], Tt[mm], days[mm], thr[mm], sp[mm])
        mm = mask & hast
        out["TICK"] = cell(tickR[mm], Tt[mm], days[mm])
        return out

    def diffs(mg, mb):
        out = {}
        for pk, yrs in PERIODS:
            a1, b1 = mg & np.isin(year, yrs), mb & np.isin(year, yrs)
            dv = R[a1].mean() - R[b1].mean() if a1.any() and b1.any() else NAN
            lo, hi = boot_diff(R[a1], days[a1], R[b1], days[b1]) if pk in ("D", "2025", "2026", "ALL") else (NAN, NAN)
            out[pk] = (float(dv), lo, hi)
        a1, b1 = mg & hast, mb & hast
        dv = tickR[a1].mean() - tickR[b1].mean() if a1.any() and b1.any() else NAN
        lo, hi = boot_diff(tickR[a1], days[a1], tickR[b1], days[b1])
        out["TICK"] = (float(dv), lo, hi)
        return out

    # baselines
    base = {}
    gline = np.array([r["grade_cb_line"] == "1" for r in rows])
    for p, m in list(pops.items()) + [("ALL_raw", np.ones(N, bool)), ("GRADED_raw", grade), ("CORE_raw", core),
                                      ("GRADED_line", pops["ALL"] & gline)]:
        base[p] = stats(m)
        for pk, c in base[p].items():
            cells_out.append({"test": "baseline", "pop": p, "level": "", "period": pk, **c})

    labels = {}
    for t in T_:
        lab = np.array([t["fn"](r) for r in rows], dtype=object)
        labels[t["id"]] = lab
        t["res"] = {}
        for p, pm in pops.items():
            res = {"levels": {}, "diff": None}
            for lv in t["levels"]:
                m = pm & (lab == lv)
                res["levels"][lv] = stats(m)
                for pk, c in res["levels"][lv].items():
                    cells_out.append({"test": t["id"], "pop": p, "level": lv, "period": pk, **c})
            mg, mb = pm & (lab == t["good"]), pm & (lab == t["bad"])
            res["diff"] = diffs(mg, mb)
            res["n_good"], res["n_bad"] = int(mg.sum()), int(mb.sum())
            # B-holds mechanism (label only): through-rate good - bad per period
            res["thr"] = {pk: (float(np.nanmean(thr[mg & np.isin(year, yrs)]) - np.nanmean(thr[mb & np.isin(year, yrs)]))
                               if (mg & np.isin(year, yrs)).any() and (mb & np.isin(year, yrs)).any() else NAN)
                          for pk, yrs in PERIODS}
            # stratified by pre_touch (known at T; doc 37 effect) for confounding
            res["pt"] = {}
            for ptv in (0, 1):
                ms = pretouch == ptv
                res["pt"][ptv] = {pk: ((R[mg & ms & np.isin(year, yrs)].mean() - R[mb & ms & np.isin(year, yrs)].mean())
                                       if (mg & ms & np.isin(year, yrs)).any() and (mb & ms & np.isin(year, yrs)).any()
                                       else NAN, int((mg & ms & np.isin(year, yrs)).sum()),
                                       int((mb & ms & np.isin(year, yrs)).sum())) for pk, yrs in PERIODS}
            # side split (point estimates) for direction confounding
            res["side"] = {}
            for sd in ("BUY", "SELL"):
                ms = side == sd
                res["side"][sd] = {pk: (R[mg & ms & np.isin(year, yrs)].mean() - R[mb & ms & np.isin(year, yrs)].mean()
                                        if (mg & ms & np.isin(year, yrs)).any() and (mb & ms & np.isin(year, yrs)).any()
                                        else NAN) for pk, yrs in PERIODS}
            t["res"][p] = res
        # verdict on ALL (pre-registered)
        dd = t["res"]["ALL"]["diff"]
        dv, lo, hi = dd["D"]
        s = np.sign(dv)
        passD = (not math.isnan(lo)) and (lo > 0 or hi < 0) and np.sign(dd["2023"][0]) == s and np.sign(dd["2024"][0]) == s
        hold25 = np.sign(dd["2025"][0]) == s
        hold26 = np.sign(dd["2026"][0]) == s
        tk = t["res"]["GRADED"]["diff"]["TICK"][0]
        holdtk = (not math.isnan(tk)) and np.sign(tk) == s
        t["passD"], t["hold25"], t["hold26"], t["holdtk"] = bool(passD), bool(hold25), bool(hold26), bool(holdtk)
        t["dir_ok"] = None if t["pred"] in ("không có hướng",) else bool(s > 0)
        for p in pops:
            d4 = [t["res"][p]["diff"][y][0] for y in ("2023", "2024", "2025", "2026")]
            t["res"][p]["sign4"] = (sum(1 for x in d4 if x > 0), sum(1 for x in d4 if x < 0))
        if passD and hold25 and hold26:
            v = "QUA khám phá; giữ dấu 2025 và 2026"
        elif passD:
            v = "QUA khám phá; KHÔNG giữ " + " và ".join(x for x, ok in (("2025", hold25), ("2026", hold26)) if not ok)
        else:
            v = "không qua khám phá"
        t["verdict"] = v
        for p in pops:
            res = t["res"][p]
            row = {"test": t["id"], "concept": t["concept"], "pop": p, "good": t["good"], "bad": t["bad"],
                   "pred": t["pred"], "n_good": res["n_good"], "n_bad": res["n_bad"],
                   "sign4_pos": res["sign4"][0], "sign4_neg": res["sign4"][1],
                   "passD": int(t["passD"]), "hold25": int(t["hold25"]), "hold26": int(t["hold26"]),
                   "hold_tick": int(t["holdtk"]), "verdict": v}
            for pk, (dv_, lo_, hi_) in res["diff"].items():
                row[f"d_{pk}"], row[f"lo_{pk}"], row[f"hi_{pk}"] = dv_, lo_, hi_
            for sd in ("BUY", "SELL"):
                for pk, v_ in res["side"][sd].items():
                    row[f"{sd}_d_{pk}"] = v_
            for pk, v_ in res["thr"].items():
                row[f"thr_d_{pk}"] = v_
            for ptv in (0, 1):
                for pk, (v_, na_, nb_) in res["pt"][ptv].items():
                    row[f"pt{ptv}_d_{pk}"], row[f"pt{ptv}_n_{pk}"] = v_, f"{na_}/{nb_}"
            tests_out.append(row)

    # ---------- write CSVs
    def wcsv(path, recs):
        keys = list(recs[0].keys())
        for r in recs:
            for k in r:
                if k not in keys:
                    keys.append(k)
        with open(path, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=keys, delimiter=";")
            w.writeheader()
            for r in recs:
                w.writerow({k: (f"{v:.6f}" if isinstance(v, float) and not math.isnan(v) else ("" if isinstance(v, float) else v))
                            for k, v in r.items()})
    wcsv(OUT / "A3_cells.csv", cells_out)
    wcsv(OUT / "A3_tests.csv", tests_out)

    # ---------- markdown
    md = []
    W = md.append
    W("# A3 — Khái niệm trong PDF mà lõi M15 đang đơn giản hóa (đo causal)")
    W("")
    W("Ngày 2026-10-01. Script: `scripts/research-r411-causal-v2-r38-a3-pdf-concepts.py`. "
      "Số liệu máy: `A3_cells.csv` (mọi ô), `A3_tests.csv` (mọi phép thử), `A3_extra_features.csv`.")
    W("")
    W("Đây là nghiên cứu nguyên nhân. Không đổi luật vào lệnh. Không tìm ngưỡng. Không có mã gửi lệnh. Không chạy MT5, không chạy git.")
    W("")
    concl = OUT / "A3_conclusions.md"
    if concl.exists():
        W(concl.read_text(encoding="utf-8").rstrip())
        W("")
    npass = sum(t["passD"] for t in T_)
    W(f"## Bảng tóm tắt — {len(T_)} phép thử trên ALL (luật chọn ghi ở Phụ lục A)")
    W("")
    W("Δ = R trung bình nhóm tốt − nhóm xấu (R/lệnh). KP = khám phá 2023–24. \"Dấu theo năm\" = số năm Δ dương / âm "
      "ở ALL · GRADED · CORE (0/0 = không áp dụng cho nhóm đó). Δ xuyên = chênh tỷ lệ nến M5 chạm đóng xuyên B "
      "(điểm %, nhãn sau T; âm = nhóm tốt ít bị xuyên hơn). Tick = Δ trên tick thật 2026 của GRADED.")
    W("")
    W("| Phép thử | Tốt − xấu (dự đoán PDF) | n tốt / xấu | Δ KP [CI] | Δ 2023 | Δ 2024 | Δ 2025 [CI] | Δ 2026 [CI] | Tick 2026 | Dấu theo năm | Δ xuyên | Kết luận |")
    W("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for t in T_:
        r = t["res"]["ALL"]
        dd = r["diff"]
        s4 = " · ".join(f"{t['res'][p]['sign4'][0]}/{t['res'][p]['sign4'][1]}" for p in ("ALL", "GRADED", "CORE"))
        thd = r["thr"]["ALL"]
        W(f"| `{t['id']}` | {t['good']} − {t['bad']} ({t['pred']}) | {r['n_good']} / {r['n_bad']} | {fmt_diff(*dd['D'])} | "
          f"{fmt_n(dd['2023'][0])} | {fmt_n(dd['2024'][0])} | {fmt_diff(*dd['2025'])} | {fmt_diff(*dd['2026'])} | "
          f"{fmt_n(t['res']['GRADED']['diff']['TICK'][0])} | {s4} | "
          f"{fmt_n(thd * 100, 1) if not math.isnan(thd) else '—'} | {t['verdict']} |")
    W("")
    exp5 = f"{len(T_) * 0.05:.1f}".replace(".", ",")
    W(f"Qua khám phá: {npass}/{len(T_)} phép thử. Nếu không có hiệu ứng thật, kỳ vọng do ngẫu nhiên khoảng "
      f"{exp5} phép thử qua mức 5% (chưa tính điều kiện cùng dấu 2023 và 2024).")
    W("")
    # every level cell: how many are positive in all 4 years (any population)
    ncell = npos = 0
    for t in T_:
        for p in pops:
            for lv in t["levels"]:
                st = t["res"][p]["levels"][lv]
                if all(st[y]["n"] > 0 for y in ("2023", "2024", "2025", "2026")):
                    ncell += 1
                    npos += int(all(st[y]["mean"] > 0 for y in ("2023", "2024", "2025", "2026")))
    W(f"Nhóm con dương cả 4 năm: {npos}/{ncell} nhóm (phép thử × ALL/GRADED/CORE × mức, đủ 4 năm).")
    W("")
    nser, same4 = 0, []
    for t in T_:
        for p in pops:
            d4 = [t["res"][p]["diff"][y][0] for y in ("2023", "2024", "2025", "2026")]
            if any(math.isnan(x) for x in d4):
                continue
            nser += 1
            if all(x > 0 for x in d4) or all(x < 0 for x in d4):
                same4.append(f"`{t['id']}` {p} ({'+' if d4[0] > 0 else '−'})")
    exp4 = f"{nser / 8:.1f}".replace(".", ",")
    W(f"Chuỗi Δ cùng dấu cả 4 năm: {len(same4)}/{nser} (phép thử × nhóm). Nếu chỉ là ngẫu nhiên, kỳ vọng khoảng "
      f"{exp4} (mỗi chuỗi 2 × 1/16). Ba nhóm lồng nhau nên không độc lập. Danh sách: " + ", ".join(same4) + ".")
    W("")
    # stratification of the discovery passes by pre_touch
    W("### Kiểm tra gây nhiễu cho các phép thử qua khám phá")
    W("")
    W("Δ chia theo `pre_touch` (giá đã chạm B trước khi phá A, biết tại T; doc 37 thấy nhóm này tốt hơn cả 4 năm) "
      "và theo chiều lệnh. Số trong ngoặc: n tốt/n xấu.")
    W("")
    W("| Phép thử | Nhóm | Lớp | 2023 | 2024 | 2025 | 2026 |")
    W("|---|---|---|---|---|---|---|")
    for t in T_:
        if not t["passD"]:
            continue
        for p in ("ALL", "GRADED", "CORE"):
            res = t["res"][p]
            for ptv in (0, 1):
                W(f"| `{t['id']}` | {p} | pre_touch={ptv} | " + " | ".join(
                    f"{fmt_n(res['pt'][ptv][y][0])} ({res['pt'][ptv][y][1]}/{res['pt'][ptv][y][2]})"
                    for y in ("2023", "2024", "2025", "2026")) + " |")
        for sd in ("BUY", "SELL"):
            W(f"| `{t['id']}` | ALL | {sd} | " + " | ".join(fmt_n(t["res"]["ALL"]["side"][sd][y])
                                                       for y in ("2023", "2024", "2025", "2026")) + " |")
    W("")
    # zone density (descriptive, no outcomes)
    W("### Độ dày vùng quanh B (mô tả, không có kết quả lệnh)")
    W("")
    W("| Năm (ALL) | n | Trung vị số vùng cùng vai trùng B | Có ≥1 vùng cùng vai Fresh | Có vùng lần chạm ≤3 | GAP cùng vai Fresh (dải) | "
      "Trung vị số vùng ngược vai trong 2R | Có vùng ngược vai trong 2R | Vùng ngược gần nhất ≤ 0,5R | Có HSL cùng vai | Có HSL ngược vai |")
    W("|---|---|---|---|---|---|---|---|---|---|---|")
    num = lambda k: np.array([fnum(r, k) for r in rows])
    ss_fr, le3, gfb, pon, pnr = num("ss_fresh_n"), num("ss_le3_any"), num("gap_fresh_band"), num("path_opp_n"), num("path_opp_near_R")
    hs, ho = num("hsl_same_n"), num("hsl_opp_n")
    for y in YEARS:
        m = pops["ALL"] & (year == y)
        W(f"| {y} | {int(m.sum())} | {np.median(ssn[m]):.0f} | {np.mean(ss_fr[m] > 0) * 100:.0f}% | {np.mean(le3[m] > 0) * 100:.0f}% | "
          f"{np.mean(gfb[m] > 0) * 100:.0f}% | {np.median(pon[m]):.0f} | {np.mean(pon[m] > 0) * 100:.0f}% | "
          f"{np.mean(np.nan_to_num(pnr[m], nan=99) <= 0.5) * 100:.0f}% | {np.mean(hs[m] > 0) * 100:.0f}% | {np.mean(ho[m] > 0) * 100:.0f}% |")
    W("")
    # yellow zone (411 p7: mark the whole ISL candle incl. wicks) vs the 1 ATR5 stop, CORE, labels only
    W("### Vùng màu vàng và dừng lỗ 1 ATR5 (mô tả, CORE, nhãn sau T)")
    W("")
    W("| Năm | n | Trung vị độ dài nến B / ATR5 | Lệnh thua chạm râu xa nến B trước khi thoát | Lệnh thắng chạm râu xa nến B |")
    W("|---|---|---|---|---|")
    brn, hzf = num("b_range_atr"), num("post_hit_zone_far")
    for y in YEARS:
        m = pops["CORE"] & (year == y)
        W(f"| {y} | {int(m.sum())} | {np.median(brn[m]):.2f}".replace(".", ",") +
          f" | {np.mean(hzf[m & (R < 0)]) * 100:.0f}% | {np.mean(hzf[m & (R > 0)]) * 100:.0f}% |")
    W("")
    W("## Phụ lục A — Cách đo (ghi trước khi xem kết quả)")
    W("")
    W("- Dữ liệu: `joined.csv` (4.897 ứng viên M15, đã kiểm causal). Kết quả là `post_result_R` của benchmark "
      "(khớp tại B, dừng lỗ 1 ATR5, chốt lời 2R, 240 phút). Cột `post_` chỉ làm nhãn.")
    W("- Bỏ ca cơ học: `fresh_after_T` = 1 (phá A và chạm B cùng phút T, ứng viên dựa vào giá đóng sau T) và "
      "`approach` = 0 (giá đã ở phía sai của B trước điểm vào; khớp tại B là giả định không thật).")
    W("- Ba nhóm: **ALL** = mọi ứng viên còn lại; **GRADED** = ALL có `grade_cb` = 1; **CORE** = lõi 1.067 lệnh trừ 2 ca `fresh_after_T`.")
    W("- Mỗi phép thử chỉ chia theo MỘT nhóm logic (một đặc trưng biết tại T). Không ghép nhiều bộ lọc mới.")
    W("- Δ = R trung bình nhóm \"tốt\" − nhóm \"xấu\". \"Tốt\" là phía PDF dự đoán tốt hơn. Nếu PDF không cho hướng thì ghi \"không có hướng\" và Δ theo thứ tự ghi trong bảng.")
    W("- Khoảng tin cậy 95%: bootstrap theo NGÀY (numpy seed 38, 2.000 lần). Δ cũng bootstrap theo ngày (lấy cùng ngày cho hai nhóm).")
    W("- Sụt vốn (DD): cộng dồn R theo thứ tự thời gian trong ô. Với ALL/GRADED các lệnh chồng giờ nhau, nên DD chỉ để so sánh, không phải đường vốn thật.")
    W("- Luật chọn (trên ALL): **qua khám phá** nếu khoảng tin cậy của Δ ở 2023–24 không chứa 0 VÀ Δ năm 2023 và 2024 cùng dấu. "
      "Sau đó xem **kiểm chứng** 2025 (cùng dấu?) và **giữ lại** 2026 nến + tick thật 2026 (GRADED).")
    W("- Tick 2026: chỉ có cho ứng viên có grade (file `causal_v2_tick_v2_all_d0_s0.csv`). Nhóm ALL không có cột tick.")
    W("")
    W("Kiểm tra dữ liệu của lượt chạy:")
    W("")
    for m in logs:
        W(f"- `{m}`")
    W("")
    W("## Phụ lục B — Mốc so sánh (không chia)")
    W("")
    W("Mỗi ô: R trung bình [khoảng tin cậy 95%], rồi số lệnh, tỷ lệ thắng, sụt vốn lớn nhất (R).")
    W("")
    W("| Nhóm | 2023 | 2024 | 2025 | 2026 | 2023–26 | Tick 2026 |")
    W("|---|---|---|---|---|---|---|")
    for p, nm in (("ALL_raw", "Mọi ứng viên M15 (4.897)"), ("ALL", "ALL (bỏ ca cơ học)"), ("GRADED_raw", "Có grade (2.063)"),
                  ("GRADED", "GRADED (bỏ ca cơ học)"), ("GRADED_line", "Grade theo đường GAP (ALL có `grade_cb_line` = 1)"),
                  ("CORE_raw", "Lõi (1.067)"), ("CORE", "CORE (bỏ 2 ca)")):
        b = base[p]
        W(f"| {nm} | " + " | ".join(fmt_cell(b[k]) for k in ("2023", "2024", "2025", "2026", "ALL", "TICK")) + " |")
    W("")
    W("## Phụ lục C — Bảng đầy đủ từng phép thử")
    W("")
    W("Mỗi ô: R trung bình [khoảng tin cậy 95%], rồi n, tỷ lệ thắng, sụt vốn (R). Dòng Δ: tốt − xấu "
      "[khoảng tin cậy cho Khám phá, 2025, 2026, cả kỳ, tick]. Cột \"xuyên B\" là tỷ lệ nến M5 chạm đóng xuyên B "
      "(nhãn sau T, chỉ để hiểu cơ chế). Cột \"spread\" là spread phút trước T / ATR5 (biết tại T), để xem nhóm có khác chi phí không.")
    W("")
    cur = None
    cname = {"a": "a) Cốt truyện HTF → LTF", "b": "b) Chất lượng đổi vai (Rare SnR)", "c": "c) Fresh thật theo loại vùng",
             "d": "d) GAP chạm theo đường hay theo dải", "e": "e) GAP nội bộ / cản trên đường đi",
             "f": "f) Setup 411 khung lớn", "g": "g) Nến phá: nhấn chìm / thân / động lực",
             "h": "h) Giá vượt p2 trước khi phá A", "i": "i) ISL / HSL"}
    for t in T_:
        if t["concept"] != cur:
            cur = t["concept"]
            W(f"### {cname[cur]}")
            W("")
        W(f"#### `{t['id']}` — {t['title']}")
        W("")
        W(f"PDF: {t['pdf']}. Cột: `{t['how']}`. Dự đoán: {t['pred']}. Kết quả theo luật chọn: **{t['verdict']}**.")
        W("")
        W("| Nhóm | Mức | 2023 | 2024 | 2025 | 2026 | 2023–26 | Tick 2026 | xuyên B | spread |")
        W("|---|---|---|---|---|---|---|---|---|---|")
        for p in ("ALL", "GRADED", "CORE"):
            res = t["res"][p]
            for lv in t["levels"]:
                st = res["levels"][lv]
                tk = fmt_cell(st["TICK"]) if p != "ALL" else "—"
                W(f"| {p} | {lv} | " + " | ".join(fmt_cell(st[k]) for k in ("2023", "2024", "2025", "2026", "ALL"))
                  + f" | {tk} | {fmt_n(st['ALL']['through'], 2, False)} | {fmt_n(st['ALL']['sp'], 3, False)} |")
            dd = res["diff"]
            W(f"| {p} | **Δ** | {fmt_diff(dd['2023'][0], NAN, NAN)} | {fmt_diff(dd['2024'][0], NAN, NAN)} | "
              f"{fmt_diff(*dd['2025'])} | {fmt_diff(*dd['2026'])} | {fmt_diff(*dd['ALL'])}<br>KP {fmt_diff(*dd['D'])} | "
              f"{fmt_diff(*dd['TICK']) if p != 'ALL' else '—'} | | |")
        W("")
    (OUT / "A3-pdf-concepts.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    # console summary
    print("\nSUMMARY (ALL): id | nG nB | dD [lo,hi] | d23 d24 d25 d26 | tickG | sign4 ALL/GR/CORE | verdict")
    for t in T_:
        r = t["res"]["ALL"]
        dd = r["diff"]
        print(f"{t['id']:<18} {r['n_good']:>5} {r['n_bad']:>5} | {dd['D'][0]:+.3f} [{dd['D'][1]:+.3f},{dd['D'][2]:+.3f}] | "
              f"{dd['2023'][0]:+.3f} {dd['2024'][0]:+.3f} {dd['2025'][0]:+.3f} {dd['2026'][0]:+.3f} | "
              f"{t['res']['GRADED']['diff']['TICK'][0]:+.3f} | {r['sign4']} {t['res']['GRADED']['sign4']} "
              f"{t['res']['CORE']['sign4']} | {t['verdict']}")
    print(f"tests: {len(T_)} x 3 populations = {3 * len(T_)} diffs; runtime {_time.time() - t0:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
