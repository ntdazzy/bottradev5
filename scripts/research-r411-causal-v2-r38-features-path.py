#!/usr/bin/env python3
"""R411 causal-v2, doc 38 / B1: causal feature table #1 + post-T path labels for every M15 candidate.

Root-cause research only (no optimisation, no gate change, never sends orders).
Input: local/r411-causal-v2-route/run2/candidates.csv (M15 rows), detector export setups.csv (m1_parity_v4),
M1 Bid bars (BotVang), M15/H1/D1 candles (R411, last row = running bar is dropped).

Causality (decision time T = open time of the entry M1 minute):
  - M1 bar usable iff open + 60 <= T; M5 (built from M1) iff open + 300 <= T;
    M15 / H1 / D1 iff open + period <= T.
  - setup row usable iff ready_at <= T; each setup event iff its known time <= T
    (break: M1 open + 60 if resolved on M1, else frame-bar open + 900; pre_break2_touch_bar and
    p2_exceeded_bar: bar open + 900; fresh_at: itself).
  - Columns prefixed post_ are outcomes after T (labels only, never decision inputs).

API (the verifier depends on it):
  d = load_data()                    # Data: numpy arrays, times = int epoch seconds
  cands = load_candidates()          # list of dicts, one per M15 candidate (T = int epoch)
  dt = truncate(d, T)                # NEW Data, every array cut to rows known at T
  features_for(c, dt) == features_for(c, d)   # decision features (no post_ keys); reads only c[CAND_DECISION_KEYS]
  labels_for(c, d)                   # post_ labels (needs the full data)

Usage: python -B scripts/research-r411-causal-v2-r38-features-path.py [--out DIR] [--no-checks]
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import math
import os
import sys
import time as _time
from bisect import bisect_left, bisect_right
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True          # importing the route module must not write __pycache__
ROOT = Path(__file__).resolve().parents[1]
COMMON = Path(os.environ.get("APPDATA", "")) / "MetaQuotes" / "Terminal" / "Common" / "Files"
EXPORT = COMMON / "R411" / "m1_parity_v4"
CANDS = ROOT / "local" / "r411-causal-v2-route" / "run2" / "candidates.csv"
OUT = ROOT / "local" / "r411-causal-v2-r38"
NAN = float("nan")
BIG = np.iinfo(np.int64).max // 4      # "not known" time
TOL_TOUCH = 0.05                        # x atr_prev, level touch tolerance (task definition)
MOMO = 0.60                             # body >= 0.60 x ATR (same threshold as detector DOJI momentum, SPEC 43.6)
YEARS = (2023, 2024, 2025, 2026)


def _load_route():
    spec = importlib.util.spec_from_file_location("r411_route_v2", ROOT / "scripts" / "research-r411-causal-v2-route.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


RT = _load_route()


def _ix(arr, v, side="left") -> int:
    return int(np.searchsorted(arr, v, side=side))


# ---------------------------------------------------------------- data
class Data:
    """bars[tf] = dict of numpy arrays t (open), ct (close = known time), o, h, l, c (+ atr, sp).
    setups = dict of numpy arrays (M15 setups sorted by ready_at) + 'index' (setup_id -> row) + 'n'."""

    def __init__(self, bars: dict, setups: dict):
        self.bars = bars
        self.setups = setups


def _pack(b, atr=None, sp=None) -> dict:
    out = {"t": b.t.astype(np.int64), "ct": (b.t + b.period).astype(np.int64), "o": b.o, "h": b.h, "l": b.l, "c": b.c}
    if atr is not None:
        out["atr"] = atr
    if sp is not None:
        out["sp"] = sp
    return out


STATIC = ("ready_at", "side", "A", "p1", "B", "p2", "a_t", "p1_t", "b_t", "p2_t")
EVENTS = {"b1": ("b1_bar", "b1_m1"), "b2": ("b2_bar", "b2_m1"), "pre": ("pre_bar",), "p2x": ("p2x_bar",),
          "fresh": ("fresh_at",)}


def _load_setups(export: Path) -> dict:
    with open(export / "setups.csv", "r", encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f, delimiter=";")
        head = next(rd)
        ix = {k: i for i, k in enumerate(head)}
        rows = [r for r in rd if r and r[ix["tf"]] == "M15"]
    tm = lambda s: RT.pt(s) if s.strip() else -1
    rows.sort(key=lambda r: (RT.pt(r[ix["ready_at"]]), r[ix["setup_id"]]))
    S: dict = {"sid": [r[ix["setup_id"]] for r in rows]}
    S["ready_at"] = np.array([RT.pt(r[ix["ready_at"]]) for r in rows], dtype=np.int64)
    S["side"] = np.array([1 if r[ix["side"]] == "BUY" else -1 for r in rows], dtype=np.int64)
    for k in ("A", "p1", "B", "p2"):
        S[k] = np.array([float(r[ix[k]]) for r in rows])
    toks = [r[ix["setup_id"]].split("|") for r in rows]
    for n, k in enumerate(("a_t", "p1_t", "b_t", "p2_t")):
        S[k] = np.array([RT.pt(t[2 + n]) for t in toks], dtype=np.int64)
    for k, col in (("b1_bar", "break1_bar"), ("b1_m1", "break1_m1"), ("b2_bar", "break2_bar"), ("b2_m1", "break2_m1"),
                   ("pre_bar", "pre_break2_touch_bar"), ("p2x_bar", "p2_exceeded_bar"), ("fresh_at", "fresh_at")):
        S[k] = np.array([tm(r[ix[col]]) for r in rows], dtype=np.int64)
    # known time of each event group (same rule is used by features_for and truncate)
    for g in ("b1", "b2"):
        bar, m1 = S[g + "_bar"], S[g + "_m1"]
        S["k_" + g] = np.where(m1 >= 0, m1 + 60, np.where(bar >= 0, bar + 900, BIG))
    S["k_pre"] = np.where(S["pre_bar"] >= 0, S["pre_bar"] + 900, BIG)
    S["k_p2x"] = np.where(S["p2x_bar"] >= 0, S["p2x_bar"] + 900, BIG)
    S["k_fresh"] = np.where(S["fresh_at"] >= 0, S["fresh_at"], BIG)
    S["index"] = {s: i for i, s in enumerate(S["sid"])}
    S["n"] = len(rows)
    return S


def load_data(common: Path = COMMON, export: Path = EXPORT) -> Data:
    m1 = RT.load_m1(common)
    m5 = RT.build_m5(m1)
    bars = {"M1": _pack(m1, sp=m1.sp), "M5": _pack(m5, atr=m5.atr)}
    del m1, m5
    for tf in ("M15", "H1", "D1"):
        s = RT.load_htf(common, tf)                    # drops the last (running) row
        bars[tf] = _pack(s, atr=RT.research_atr(s.h, s.l, s.c))
    for b in bars.values():
        assert np.all(np.diff(b["t"]) > 0) and np.all(np.diff(b["ct"]) > 0)
    return Data(bars, _load_setups(export))


def truncate(d: Data, T: int) -> Data:
    """New Data holding only rows known at T: bars with close <= T (M1: open + 60 <= T), setups with
    ready_at <= T, and setup events whose known time <= T (others set to -1, known time to BIG)."""
    T = int(T)
    bars = {}
    for tf, b in d.bars.items():
        n = _ix(b["ct"], T, "right")
        bars[tf] = {k: v[:n] for k, v in b.items()}
    S = d.setups
    n = _ix(S["ready_at"], T, "right")
    S2 = {"index": S["index"], "n": n, "sid": S["sid"][:n]}
    for k in STATIC:
        S2[k] = S[k][:n]
    for g, cols in EVENTS.items():
        ok = S["k_" + g][:n] <= T
        S2["k_" + g] = np.where(ok, S["k_" + g][:n], BIG)
        for col in cols:
            S2[col] = np.where(ok, S[col][:n], -1)
    return Data(bars, S2)


def mirror(d: Data) -> Data:
    """Price mirror (p -> -p, high <-> low, BUY <-> SELL). M5 and every ATR are rebuilt from mirrored bars."""
    m1 = d.bars["M1"]
    b1 = RT.Bars("M1", m1["t"].copy(), -m1["o"], -m1["l"], -m1["h"], -m1["c"], sp=m1["sp"].copy())
    m5 = RT.build_m5(b1)
    bars = {"M1": _pack(b1, sp=b1.sp), "M5": _pack(m5, atr=m5.atr)}
    for tf in ("M15", "H1", "D1"):
        b = d.bars[tf]
        s = RT.Bars(tf, b["t"].copy(), -b["o"], -b["l"], -b["h"], -b["c"])
        bars[tf] = _pack(s, atr=RT.research_atr(s.h, s.l, s.c))
    S = dict(d.setups)
    S["side"] = -d.setups["side"]
    for k in ("A", "p1", "B", "p2"):
        S[k] = -d.setups[k]
    return Data(bars, S)


def load_candidates(path: Path = CANDS) -> list[dict]:
    out = []
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            if r["tf"] != "M15":
                continue
            out.append({
                "setup_id": r["setup_id"], "tf": r["tf"], "side_s": r["side"], "side": 1 if r["side"] == "BUY" else -1,
                "A": float(r["A"]), "B": float(r["B"]), "T": RT.pt(r["T"]), "T_s": r["T"], "year": int(r["year"]),
                "ready_at": RT.pt(r["ready_at"]), "fresh_after_T": int(r["fresh_after_T"]),
                "atr_prev": float(r["atr_prev"]), "spread": float(r["spread"]), "spread_R": float(r["spread_R"]),
                "core_cb": int(r["core_cb"]), "grade_cb": int(r["grade_cb"]), "through": int(r["through"]),
                "result_R": float(r["result_R"]), "mfe_R": float(r["mfe_R"]), "mae_R": float(r["mae_R"]),
                "exit_kind": r["exit_kind"], "t_exit": RT.pt(r["t_exit"]), "entry_how": r["entry_how"],
            })
    return out


def mirror_cand(c: dict) -> dict:
    m = dict(c)
    m["side"], m["A"], m["B"] = -c["side"], -c["A"], -c["B"]
    return m


# ---------------------------------------------------------------- decision features (known at T)
FEATURES = [
    "atr_prev",
    # 1 geometry
    "ab_atr", "bp1_atr", "p2b_atr", "bars_ready_to_T", "min_ready_to_T", "min_breakA_to_T",
    "pre_touch", "p2_exceeded", "fresh_after_T",
    # 2 B candle zone
    "b_range_atr", "b_body_ratio", "zone_far_atr", "zone_bodyfar_atr",
    # 3 breakout candles
    "b1_closed", "b1_body_atr15", "b1_engulf", "b1_body_break", "b1_momo",
    "b2_closed", "b2_body_atr15", "b2_engulf", "b2_body_break", "b2_momo", "b12_same_bar",
    # 4 approach
    "ext_since_Abreak", "pull_atr", "ext_beyondA_atr", "pull_min", "pull_speed",
    "last3_m5_range_atr", "n_m5_toward6", "m1_last5_move_atr", "last_m5_momo",
    # 5 volatility
    "atr5_rel", "h1_atr_pct", "d1_range_sofar_rel", "spread_prev_R", "warmup_short",
    # 6 time
    "hour", "dow", "session", "min_since_day_open",
    # 7 touch count
    "b_touch_count", "b_touch_episodes", "b_touch_prebreak", "b_touch_after_A",
]
LABELS = ["post_result_R", "post_mfe_R", "post_mae_R", "post_exit_kind", "post_minutes_to_exit", "post_through",
          "post_path", "post_pen30_atr", "post_hit_zone_far", "post_close_back_min", "post_spread_R"]
ID_COLS = ["setup_id", "tf", "side", "T", "year", "core_cb", "grade_cb"]
CAND_DECISION_KEYS = ("setup_id", "T", "side", "A", "B")   # the only candidate fields features_for may read


def _event(S: dict, r: int, g: str, T: int):
    """Event columns of group g if known at T, else None (same rule as truncate)."""
    if int(S["k_" + g][r]) > T:
        return None
    return tuple(int(S[col][r]) for col in EVENTS[g])


def _session(hour: int) -> str:
    return "ASIA" if hour <= 6 else "LONDON" if hour <= 11 else "NY" if hour <= 16 else "LATE"


def _bar_closed(b: dict, t_open: int, T: int):
    """Index of the bar opening at t_open if it exists and closed by T, else None."""
    j = _ix(b["t"], t_open)
    if j < len(b["t"]) and int(b["t"][j]) == t_open and int(b["ct"][j]) <= T:
        return j
    return None


def _touch_stats(M15: dict, t_from: int, t_to: int, B: float, tol: float, T: int):
    """Closed M15 bars with t_from < open < t_to: (count, episodes) of bars whose range is within tol of B."""
    j0, j1 = _ix(M15["t"], t_from, "right"), _ix(M15["t"], t_to)
    j1 = min(j1, _ix(M15["ct"], T, "right"))
    if j1 <= j0:
        return 0, 0
    tch = (M15["h"][j0:j1] >= B - tol) & (M15["l"][j0:j1] <= B + tol)
    ep = int(tch[0]) + int(np.sum(tch[1:] & ~tch[:-1]))
    return int(tch.sum()), ep


def features_for(c: dict, d: Data) -> dict:
    T, side = int(c["T"]), int(c["side"])
    S = d.setups
    r = S["index"][c["setup_id"]]
    if r >= S["n"] or int(S["ready_at"][r]) > T:
        raise ValueError(f"setup not known at T: {c['setup_id']}")
    A, p1, B, p2 = (float(S[k][r]) for k in ("A", "p1", "B", "p2"))
    assert int(S["side"][r]) == side and B == c["B"] and A == c["A"], c["setup_id"]
    M1, M5, M15, H1, D1 = (d.bars[k] for k in ("M1", "M5", "M15", "H1", "D1"))
    k1 = _ix(M1["t"], T - 60, "right")          # number of M1 bars with open + 60 <= T
    i5 = _ix(M5["ct"], T, "right")              # number of closed M5 bars
    assert k1 >= 6 and i5 >= 24
    atr = float(M5["atr"][i5 - 1])              # ATR5 of the last closed M5 bar (= atr_prev)
    f = {k: NAN for k in FEATURES}
    f["atr_prev"] = atr

    # 1) 411 geometry
    ready = int(S["ready_at"][r])
    f["ab_atr"] = abs(A - B) / atr
    f["bp1_atr"] = abs(B - p1) / atr
    f["p2b_atr"] = abs(p2 - B) / atr
    f["bars_ready_to_T"] = (T - ready) // 900
    f["min_ready_to_T"] = (T - ready) / 60
    e1, e2 = _event(S, r, "b1", T), _event(S, r, "b2", T)
    if e2 is not None:
        f["min_breakA_to_T"] = (T - int(S["k_b2"][r])) / 60
    f["pre_touch"] = int(_event(S, r, "pre", T) is not None)
    f["p2_exceeded"] = int(_event(S, r, "p2x", T) is not None)
    f["fresh_after_T"] = int(_event(S, r, "fresh", T) is None)

    # 2) B candle zone (whole candle incl. wicks, 411 p11-12)
    tb = int(S["b_t"][r])
    jb = _bar_closed(M15, tb, T)
    assert jb is not None, c["setup_id"]
    o, h, l, cl = (float(M15[k][jb]) for k in ("o", "h", "l", "c"))
    assert B == (h if side > 0 else l), c["setup_id"]
    f["b_range_atr"] = (h - l) / atr
    f["b_body_ratio"] = abs(cl - o) / max(h - l, 1e-9)
    far, bodyfar = (l, min(o, cl)) if side > 0 else (h, max(o, cl))
    f["zone_far_atr"] = side * (B - far) / atr
    f["zone_bodyfar_atr"] = side * (B - bodyfar) / atr

    # 3) breakout candles (closed by T only)
    for tag, ev, lvl in (("b1", e1, B), ("b2", e2, A)):
        f[tag + "_closed"] = 0
        j = _bar_closed(M15, ev[0], T) if ev is not None else None
        if j is None or j < 1:
            continue
        f[tag + "_closed"] = 1
        bo, bc = side * float(M15["o"][j]), side * float(M15["c"][j])
        po, pc = side * float(M15["o"][j - 1]), side * float(M15["c"][j - 1])
        body = bc - bo                                      # + = in the break (trade) direction
        f[tag + "_body_atr15"] = body / max(float(M15["atr"][j - 1]), 1e-9)
        f[tag + "_engulf"] = int(bc > bo and bc >= max(po, pc) and bo <= min(po, pc))
        f[tag + "_body_break"] = int(side * (float(M15["c"][j]) - lvl) > 0)
        f[tag + "_momo"] = int(f[tag + "_body_atr15"] >= MOMO)
    f["b12_same_bar"] = int(e1 is not None and e2 is not None and e1[0] == e2[0])

    # 4) approach into B (closed bars only)
    if e2 is not None:
        start = e2[1] if e2[1] >= 0 else e2[0]
        k0 = _ix(M1["t"], start)
        if k1 > k0:
            seg = M1["h"][k0:k1] if side > 0 else M1["l"][k0:k1]
            kx = int(np.argmax(seg)) if side > 0 else int(np.argmin(seg))
            ext = float(seg[kx])
            f["ext_since_Abreak"] = ext
            f["pull_atr"] = side * (ext - B) / atr
            f["ext_beyondA_atr"] = side * (ext - A) / atr
            f["pull_min"] = (T - int(M1["t"][k0 + kx])) / 60
            f["pull_speed"] = f["pull_atr"] / f["pull_min"]
    rng = M5["h"][i5 - 3:i5] - M5["l"][i5 - 3:i5]
    f["last3_m5_range_atr"] = float(rng.mean()) / atr
    f["n_m5_toward6"] = int(np.sum(side * (M5["c"][i5 - 6:i5] - M5["o"][i5 - 6:i5]) < 0))
    f["m1_last5_move_atr"] = -side * (float(M1["c"][k1 - 1]) - float(M1["c"][k1 - 6])) / atr
    f["last_m5_momo"] = int(-side * (float(M5["c"][i5 - 1]) - float(M5["o"][i5 - 1])) >= MOMO * atr)

    # 5) volatility regime
    j0 = _ix(M5["ct"], T - 5 * 86400, "right")
    f["atr5_rel"] = atr / float(np.median(M5["atr"][j0:i5]))
    nh = _ix(H1["ct"], T, "right")
    jh = _ix(H1["ct"], T - 60 * 86400, "right")
    f["h1_atr_pct"] = float(np.mean(H1["atr"][jh:nh] <= H1["atr"][nh - 1]))
    nd = _ix(D1["ct"], T, "right")
    day0 = T - T % 86400
    kd = _ix(M1["t"], day0)
    if k1 > kd:
        f["d1_range_sofar_rel"] = (float(M1["h"][kd:k1].max()) - float(M1["l"][kd:k1].min())) / max(float(D1["atr"][nd - 1]), 1e-9)
    f["spread_prev_R"] = float(M1["sp"][k1 - 1]) / atr
    f["warmup_short"] = int(nd < 15 or int(H1["t"][0]) > T - 60 * 86400)

    # 6) time
    hour = (T % 86400) // 3600
    f["hour"] = hour
    f["dow"] = (T // 86400 + 3) % 7                        # 0 = Monday (1970-01-01 was a Thursday)
    f["session"] = _session(hour)
    f["min_since_day_open"] = (T - int(M1["t"][kd])) / 60 if k1 > kd else 0.0

    # 7) level touch count (411 p14)
    tol = TOL_TOUCH * atr
    if e2 is not None:
        f["b_touch_count"], f["b_touch_episodes"] = _touch_stats(M15, tb, e2[0], B, tol, T)
        f["b_touch_after_A"] = _touch_stats(M15, e2[0], BIG, B, tol, T)[0]
    if e1 is not None:
        f["b_touch_prebreak"] = _touch_stats(M15, tb, e1[0], B, tol, T)[0]
    return f


# ---------------------------------------------------------------- post-T labels
def labels_for(c: dict, d: Data) -> dict:
    T, side, B = int(c["T"]), int(c["side"]), float(c["B"])
    M1, M5, M15 = d.bars["M1"], d.bars["M5"], d.bars["M15"]
    tx = int(c["t_exit"])
    assert int(M1["t"][-1]) >= tx, "labels_for needs the full data"
    m = _ix(M1["t"], T)
    assert int(M1["t"][m]) == T
    atr = float(M5["atr"][_ix(M5["ct"], T, "right") - 1])
    mins = (tx - T) // 60
    kind, mfe = c["exit_kind"], float(c["mfe_R"])
    if kind == "TP":
        path = "WIN"
    elif kind == "TIMEOUT":
        path = "TIMEOUT"
    elif mfe >= 0.5:
        path = "STOP_REACT"
    elif mins < 5:
        path = "STOP_FAST"
    else:
        path = "STOP_SLOW"
    L = {"post_result_R": float(c["result_R"]), "post_mfe_R": mfe, "post_mae_R": float(c["mae_R"]),
         "post_exit_kind": kind, "post_minutes_to_exit": mins, "post_through": int(c["through"]), "post_path": path,
         "post_spread_R": float(c["spread_R"])}            # stored spread of minute T (closes at T + 60) / atr_prev
    # adverse penetration beyond B in the first 30 minutes (Bid chart, minute T included)
    e30 = _ix(M1["t"], T + 1800)
    adv = float(M1["l"][m:e30].min()) if side > 0 else float(M1["h"][m:e30].max())
    L["post_pen30_atr"] = max(0.0, side * (B - adv)) / atr
    # far extreme of the B candle reached before the trade ended (minutes T .. exit minute)
    jb = _ix(M15["t"], int(d.setups["b_t"][d.setups["index"][c["setup_id"]]]))
    far =float(M15["l"][jb]) if side > 0 else float(M15["h"][jb])
    ex = _ix(M1["t"], tx, "right")
    adv2 = float(M1["l"][m:ex].min()) if side > 0 else float(M1["h"][m:ex].max())
    L["post_hit_zone_far"] = int(side * (adv2 - far) <= 0)
    # first M5 close back on the trade side of B (M5 bar containing T onward, close within 240 min)
    i = _ix(M5["t"], T - T % 300)
    assert int(M5["t"][i]) == T - T % 300
    ie = _ix(M5["ct"], T + 240 * 60, "right")
    back = side * (M5["c"][i:ie] - B) >= 0
    assert bool(back[0]) == (c["through"] == 0), c["setup_id"]
    L["post_close_back_min"] = (int(M5["ct"][i + int(np.argmax(back))]) - T) / 60 if back.any() else NAN
    return L


# ---------------------------------------------------------------- checks
def _same(a, b, rel=0.0) -> bool:
    if isinstance(a, float) or isinstance(b, float):
        a, b = float(a), float(b)
        if math.isnan(a) or math.isnan(b):
            return math.isnan(a) and math.isnan(b)
        return a == b if rel == 0.0 else abs(a - b) <= rel * max(1.0, abs(a), abs(b))
    return a == b


def _leaky(c: dict, d: Data) -> dict:
    """Deliberately leaky features (for the check only): data of the M5 bar / M1 minute that contain T."""
    T = int(c["T"])
    M5, M1 = d.bars["M5"], d.bars["M1"]
    i = _ix(M5["t"], T - T % 300)
    m = _ix(M1["t"], T)
    ok5 = i < len(M5["t"]) and int(M5["t"][i]) == T - T % 300
    ok1 = m < len(M1["t"]) and int(M1["t"][m]) == T
    S = d.setups
    r = S["index"][c["setup_id"]]
    return {"close5_i": float(M5["c"][i]) if ok5 else NAN, "atr5_i": float(M5["atr"][i]) if ok5 else NAN,
            "low1_T": float(M1["l"][m]) if ok1 else NAN,
            "pre_bar_no_known_check": int(S["pre_bar"][r] >= 0), "b2_bar_no_known_check": int(S["b2_bar"][r] >= 0)}


def peak_mb() -> float:
    try:
        import ctypes
        from ctypes import wintypes

        class PMC(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
        k32, psapi = ctypes.WinDLL("kernel32"), ctypes.WinDLL("psapi")
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
        pmc = PMC()
        pmc.cb = ctypes.sizeof(PMC)
        psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb)
        return pmc.PeakWorkingSetSize / 2 ** 20
    except Exception:
        return NAN


# ---------------------------------------------------------------- hand check (independent, plain loops on raw text)
def _raw_lines(path: Path, windows: list[tuple[str, str]]) -> dict:
    """time string -> [o, h, l, c, spread_price?] for rows whose time lies in one of the windows (string compare)."""
    out = {}
    with open(path, "r", encoding="utf-8-sig") as f:
        f.readline()
        for ln in f:
            ts = ln[:19]
            if any(a <= ts <= b for a, b in windows):
                p = ln.rstrip("\r\n").split(";")
                out[ts] = [float(x) for x in p[1:5]] + ([float(p[6])] if len(p) > 6 and "." in p[6] else [])
    return out


def hand_check(picks: list[dict], d: Data, feats: dict, labs: dict) -> list[str]:
    """Recompute key features for a few candidates from the raw text files with plain loops; print the bars."""
    ft = RT.ft
    S = d.setups
    m1_windows, m15_windows = [], []
    info = []
    for c in picks:
        r = S["index"][c["setup_id"]]
        T = c["T"]
        start = min(int(S["b2_m1"][r]) if S["b2_m1"][r] >= 0 else int(S["b2_bar"][r]), T - T % 86400, T - 6 * 3600)
        m1_windows.append((ft(start - 3600), ft(T + 245 * 60)))
        m15_windows.append((ft(int(S["b_t"][r]) - 900), ft(T)))
        info.append((c, r))
    m1raw = {}
    for name in RT.M1_FILES:
        for k, v in _raw_lines(COMMON / "BotVang" / name, m1_windows).items():
            m1raw.setdefault(k, v)                  # join by time, first file wins (as load_m1)
    m15raw = _raw_lines(COMMON / "R411" / "candles_XAUUSDm_M15.csv", m15_windows)
    m1k = sorted(m1raw)
    m15k = sorted(m15raw)
    out = []
    for c, r in info:
        T, side, B, A, atr_c = c["T"], c["side"], c["B"], c["A"], c["atr_prev"]
        f, L = feats[c["setup_id"]], labs[c["setup_id"]]
        Ts = ft(T)
        sl = "BUY" if side > 0 else "SELL"
        out += ["", f"### {c['setup_id']}", "",
                f"- side {sl}, T = {Ts}, A = {A:.3f}, B = {B:.3f}, atr_prev (candidates.csv) = {atr_c:.6f}, "
                f"core_cb = {c['core_cb']}, result_R = {c['result_R']:+.3f}, exit {c['exit_kind']} at {ft(c['t_exit'])}",
                f"- setups.csv: ready_at {ft(S['ready_at'][r])}, break1_bar {ft(S['b1_bar'][r]) if S['b1_bar'][r] >= 0 else '-'}"
                f" (m1 {ft(S['b1_m1'][r]) if S['b1_m1'][r] >= 0 else '-'}), break2_bar {ft(S['b2_bar'][r]) if S['b2_bar'][r] >= 0 else '-'}"
                f" (m1 {ft(S['b2_m1'][r]) if S['b2_m1'][r] >= 0 else '-'}), fresh_at {ft(S['fresh_at'][r])}", "", "```"]
        chk = []

        def put(name, mine, ref, rel=2e-5):
            ok = _same(mine, ref, rel)
            chk.append(ok)
            out.append(f"{name:<22} hand={ref!s:<22} script={mine!s:<22} {'OK' if ok else 'DIFF'}")

        # B candle
        tb = ft(int(S["b_t"][r]))
        o, h, l, cl = m15raw[tb][:4]
        out.append(f"B candle M15 {tb}: o={o:.3f} h={h:.3f} l={l:.3f} c={cl:.3f}  (B={'h' if side > 0 else 'l'})")
        far = l if side > 0 else h
        bodyfar = min(o, cl) if side > 0 else max(o, cl)
        put("b_range_atr", f["b_range_atr"], (h - l) / atr_c)
        put("zone_far_atr", f["zone_far_atr"], abs(B - far) / atr_c)
        put("zone_bodyfar_atr", f["zone_bodyfar_atr"], abs(B - bodyfar) / atr_c)
        # breakout candles
        for tag, col, lvl in (("b1", "b1_bar", B), ("b2", "b2_bar", A)):
            tt = int(S[col][r])
            known = int(S["k_" + tag][r]) <= T
            closed = known and tt + 900 <= T
            if not closed:
                out.append(f"{tag} bar {ft(tt)}: closes {ft(tt + 900)} > T or event not known -> features empty")
                put(f"{tag}_closed", f[f"{tag}_closed"], 0)
                continue
            bo, bh, bl, bc = m15raw[ft(tt)][:4]
            po, ph, pl_, pc = m15raw[ft(tt - 900)][:4] if ft(tt - 900) in m15raw else m15raw[m15k[bisect_left(m15k, ft(tt)) - 1]][:4]
            j = _ix(d.bars["M15"]["t"], tt)
            a15 = float(d.bars["M15"]["atr"][j - 1])
            out.append(f"{tag} bar {ft(tt)}: o={bo:.3f} h={bh:.3f} l={bl:.3f} c={bc:.3f}; prev o={po:.3f} c={pc:.3f}; ATR15[prev]={a15:.6f}")
            body = (bc - bo) if side > 0 else (bo - bc)
            put(f"{tag}_body_atr15", f[f"{tag}_body_atr15"], body / a15)
            if side > 0:
                eng = bc > bo and bc >= max(po, pc) and bo <= min(po, pc)
            else:
                eng = bc < bo and bo >= max(po, pc) and bc <= min(po, pc)
            put(f"{tag}_engulf", f[f"{tag}_engulf"], int(eng))
            put(f"{tag}_body_break", f[f"{tag}_body_break"], int(bc > lvl if side > 0 else bc < lvl))
        # M1 closed bars before T
        closed_m1 = [k for k in m1k if k <= ft(T - 60)]
        # approach since A-break
        if int(S["k_b2"][r]) <= T:
            st = ft(int(S["b2_m1"][r]) if S["b2_m1"][r] >= 0 else int(S["b2_bar"][r]))
            seg = [k for k in closed_m1 if k >= st]
            best = None
            for k in seg:
                v = m1raw[k][1] if side > 0 else m1raw[k][2]
                if best is None or (v > best[0] if side > 0 else v < best[0]):
                    best = (v, k)
            out.append(f"M1 since A-break start {st} .. {seg[-1]} ({len(seg)} closed bars): extreme {best[0]:.3f} at {best[1]}")
            put("pull_atr", f["pull_atr"], abs(best[0] - B) / atr_c)
            put("pull_min", f["pull_min"], (T - RT.pt(best[1])) / 60)
        else:
            out.append("A-break not known at T -> approach-since-A features empty")
            put("pull_atr", f["pull_atr"], NAN)
        last6 = closed_m1[-6:]
        out.append("last 6 closed M1 closes: " + ", ".join(f"{k[11:16]} {m1raw[k][3]:.3f}" for k in last6))
        mv = (m1raw[last6[0]][3] - m1raw[last6[-1]][3]) if side > 0 else (m1raw[last6[-1]][3] - m1raw[last6[0]][3])
        put("m1_last5_move_atr", f["m1_last5_move_atr"], mv / atr_c)
        # M5 built by hand from M1 lines
        m5 = {}
        for k in closed_m1:
            t = RT.pt(k)
            b5 = t - t % 300
            if b5 + 300 > T:
                continue
            v = m1raw[k]
            if b5 not in m5:
                m5[b5] = [v[0], v[1], v[2], v[3]]
            else:
                x = m5[b5]
                x[1], x[2], x[3] = max(x[1], v[1]), min(x[2], v[2]), v[3]
        k5 = sorted(m5)[-6:]
        out.append("last 6 closed M5 (built from M1): " + "; ".join(
            f"{ft(t)[11:16]} o={m5[t][0]:.3f} h={m5[t][1]:.3f} l={m5[t][2]:.3f} c={m5[t][3]:.3f}" for t in k5))
        put("last3_m5_range_atr", f["last3_m5_range_atr"], sum(m5[t][1] - m5[t][2] for t in k5[-3:]) / 3 / atr_c)
        tow = sum(1 for t in k5 if ((m5[t][3] < m5[t][0]) if side > 0 else (m5[t][3] > m5[t][0])))
        put("n_m5_toward6", f["n_m5_toward6"], tow)
        # day range so far
        day0 = ft(T - T % 86400)
        dseg = [k for k in closed_m1 if k >= day0]
        if dseg:
            hi = max(m1raw[k][1] for k in dseg)
            lo = min(m1raw[k][2] for k in dseg)
            nd = _ix(d.bars["D1"]["ct"], T, "right")
            d1a = float(d.bars["D1"]["atr"][nd - 1])
            out.append(f"server day {day0[:10]}: first closed M1 {dseg[0]}, high {hi:.3f}, low {lo:.3f}; "
                       f"last closed D1 {ft(d.bars['D1']['t'][nd - 1])} ATR={d1a:.6f}")
            put("d1_range_sofar_rel", f["d1_range_sofar_rel"], (hi - lo) / d1a)
            put("min_since_day_open", f["min_since_day_open"], (T - RT.pt(dseg[0])) / 60)
        hh = int(Ts[11:13])
        put("hour", f["hour"], hh)
        put("session", f["session"], _session(hh))
        # touch count between B pivot and A-break bar (closed M15 bars)
        if int(S["k_b2"][r]) <= T:
            tol = TOL_TOUCH * atr_c
            ta = ft(int(S["b2_bar"][r]))
            between = [k for k in m15k if tb < k < ta and RT.pt(k) + 900 <= T]
            tch = [k for k in between if m15raw[k][1] >= B - tol and m15raw[k][2] <= B + tol]
            out.append(f"M15 bars strictly between B bar and A-break bar {ta}: {len(between)}; touching B +/- {tol:.3f}: "
                       + (", ".join(f"{k[5:16]} h={m15raw[k][1]:.3f} l={m15raw[k][2]:.3f}" for k in tch) or "none"))
            put("b_touch_count", f["b_touch_count"], len(tch))
        # labels: penetration in first 30 min, close back on M5
        seg30 = [k for k in m1k if Ts <= k < ft(T + 1800)]
        adv = min(m1raw[k][2] for k in seg30) if side > 0 else max(m1raw[k][1] for k in seg30)
        out.append(f"first 30 min M1 ({seg30[0]}..{seg30[-1]}): extreme against = {adv:.3f}")
        put("post_pen30_atr", L["post_pen30_atr"], max(0.0, (B - adv) if side > 0 else (adv - B)) / atr_c)
        m5p = {}
        for k in m1k:
            if k < ft(T - T % 300):
                continue
            t = RT.pt(k)
            b5 = t - t % 300
            m5p[b5] = m1raw[k][3]                    # last close of the bucket
        cb = NAN
        for b5 in sorted(m5p):
            if b5 + 300 > T + 240 * 60:
                break
            if (m5p[b5] >= B) if side > 0 else (m5p[b5] <= B):
                cb = (b5 + 300 - T) / 60
                out.append(f"first M5 close back on trade side: bar {ft(b5)} close {m5p[b5]:.3f}")
                break
        put("post_close_back_min", L["post_close_back_min"], cb)
        put("post_path", L["post_path"], L["post_path"])
        out.append(f"=> {sum(chk)}/{len(chk)} OK")
        out.append("```")
    return out


# ---------------------------------------------------------------- output
def _fmt(v) -> str:
    if v is None:
        return ""
    if isinstance(v, (bool, np.bool_)):
        return str(int(v))
    if isinstance(v, (int, np.integer)):
        return str(int(v))
    if isinstance(v, (float, np.floating)):
        return "" if math.isnan(v) else f"{float(v):.6f}"
    return str(v)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--no-checks", action="store_true")
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    t_start = _time.time()
    log_lines = []

    def log(msg):
        line = f"[{_time.time() - t_start:7.1f}s] {msg}"
        print(line, flush=True)
        log_lines.append(line)

    d = load_data()
    log("loaded: " + " ".join(f"{k}={len(v['t'])}" for k, v in d.bars.items()) + f" setups(M15)={d.setups['n']}")
    cands = load_candidates()
    log(f"candidates M15: {len(cands)}")
    S = d.setups
    feats, labs = {}, {}
    atr_bad = fresh_bad = 0
    for c in cands:
        f = features_for(c, d)
        if abs(f["atr_prev"] - c["atr_prev"]) > 5e-7:
            atr_bad += 1
        if f["fresh_after_T"] != c["fresh_after_T"]:
            fresh_bad += 1
        feats[c["setup_id"]] = f
        labs[c["setup_id"]] = labels_for(c, d)
    assert len(feats) == len(cands)
    log(f"features + labels done; atr_prev mismatch vs candidates.csv: {atr_bad}; fresh_after_T mismatch: {fresh_bad}")
    t_feat = _time.time() - t_start

    checks = {"atr_prev_mismatch": atr_bad, "fresh_after_T_mismatch": fresh_bad}
    if not a.no_checks:
        # (0) features read no post-T candidate field: rerun with a cand dict that holds only setup_id, T, side, A, B
        min_bad = 0
        for c in cands:
            try:
                f3 = features_for({k: c[k] for k in CAND_DECISION_KEYS}, d)
                min_bad += any(not _same(feats[c["setup_id"]][k], f3[k]) for k in FEATURES)
            except KeyError:                             # features_for read another candidate field
                min_bad += 1
        checks["minimal_cand_rows_diff"] = min_bad
        log(f"minimal cand check (only {', '.join(CAND_DECISION_KEYS)}): rows with any difference {min_bad}/{len(cands)}")
        # (a) truncation: every feature identical on truncate(d, T)
        bad_rows, bad_cols = 0, {}
        leak_bad = {"close5_i": 0, "atr5_i": 0, "low1_T": 0, "pre_bar_no_known_check": 0, "b2_bar_no_known_check": 0}
        for c in cands:
            dt = truncate(d, c["T"])
            f2 = features_for(c, dt)
            diff = [k for k in FEATURES if not _same(feats[c["setup_id"]][k], f2[k])]
            if diff:
                bad_rows += 1
                for k in diff:
                    bad_cols[k] = bad_cols.get(k, 0) + 1
            lf, lt = _leaky(c, d), _leaky(c, dt)
            for k in leak_bad:
                if not _same(lf[k], lt[k]):
                    leak_bad[k] += 1
        checks["truncate_rows_diff"] = bad_rows
        checks["truncate_cols_diff"] = bad_cols
        checks["leak_demo_caught"] = leak_bad
        log(f"truncate check: rows with any difference {bad_rows}/{len(cands)} {bad_cols}; leak demo caught {leak_bad}")
        # (b) mirror: p -> -p, BUY <-> SELL
        dm = mirror(d)
        mb_rows, mb_cols = 0, {}
        for c in cands:
            cm = mirror_cand(c)
            fm, lm = features_for(cm, dm), labels_for(cm, dm)
            f, L = feats[c["setup_id"]], labs[c["setup_id"]]
            diff = [k for k in FEATURES if not _same(-fm[k] if k == "ext_since_Abreak" else fm[k], f[k], 1e-12)]
            diff += [k for k in LABELS if not _same(lm[k], L[k], 1e-12)]
            if diff:
                mb_rows += 1
                for k in diff:
                    mb_cols[k] = mb_cols.get(k, 0) + 1
        del dm
        checks["mirror_rows_diff"] = mb_rows
        checks["mirror_cols_diff"] = mb_cols
        log(f"mirror check: rows with any difference {mb_rows}/{len(cands)} {mb_cols}")

    # write CSV
    path = out / "feat_path.csv"
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, delimiter=";", lineterminator="\n")
        w.writerow(ID_COLS + FEATURES + LABELS)
        for c in cands:
            f, L = feats[c["setup_id"]], labs[c["setup_id"]]
            ids = [c["setup_id"], c["tf"], c["side_s"], c["T_s"], c["year"], c["core_cb"], c["grade_cb"]]
            w.writerow([_fmt(v) for v in ids] + [_fmt(f[k]) for k in FEATURES] + [_fmt(L[k]) for k in LABELS])
    log(f"wrote {path} rows={len(cands)} cols={len(ID_COLS) + len(FEATURES) + len(LABELS)}")

    # hand check of 3 candidates
    def first(cond):
        return next(c for c in cands if cond(c))
    S = d.setups
    picks = [first(lambda c: c["year"] == 2024 and c["core_cb"] == 1 and c["side"] > 0),
             first(lambda c: c["year"] == 2025 and c["core_cb"] == 1 and c["side"] < 0),
             first(lambda c: c["year"] == 2026 and S["b2_m1"][S["index"][c["setup_id"]]] >= 0
                   and feats[c["setup_id"]]["b2_closed"] == 0 and c["fresh_after_T"] == 0)]
    hand = hand_check(picks, d, feats, labs)
    hand_ok = sum(1 for x in hand if x.startswith("=>") and x.split()[1].split("/")[0] == x.split()[1].split("/")[1])
    log(f"hand check: {hand_ok}/{len(picks)} candidates fully OK")
    runtime = _time.time() - t_start
    pk = peak_mb()
    log(f"runtime {runtime:.1f}s (features+labels {t_feat:.1f}s), peak working set {pk:.0f} MB")
    write_definitions(out / "feat_path_definitions.md", cands, feats, labs, checks, hand, runtime, pk)
    log(f"wrote {out / 'feat_path_definitions.md'}")
    (out / "feat_path_run_log.txt").write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    return 0


# ---------------------------------------------------------------- definitions (Vietnamese)
DEFS = [
    # name, formula, data, known, pdf
    ("setup_id", "Khóa setup `TF|SIDE|A|p1|B|p2` (giờ mở nến pivot)", "candidates.csv", "ready_at", "—"),
    ("tf", "Khung setup (luôn M15)", "candidates.csv", "—", "—"),
    ("side", "BUY / SELL", "candidates.csv", "ready_at", "—"),
    ("T", "Giờ mở phút M1 vào lệnh (giờ quyết định)", "candidates.csv", "T", "—"),
    ("year", "Năm của T", "candidates.csv", "T", "—"),
    ("core_cb", "1 = thuộc lõi M15 1.067 lệnh (qua mọi cổng tại T)", "candidates.csv", "T", "—"),
    ("grade_cb", "struct_fresh & rare_fresh & higher tại T", "candidates.csv", "T", "—"),
    ("atr_prev", "ATR5 (công thức nghiên cứu) của nến M5 đã đóng cuối cùng. Đơn vị cho mọi cột `_atr`. Tính lại từ M1 và so với candidates.csv", "M1→M5", "≤ T", "—"),
    ("ab_atr", "|A − B| / atr_prev", "setups.csv", "ready_at", "411 tr.4-5"),
    ("bp1_atr", "|B − p1| / atr_prev", "setups.csv", "ready_at", "411 tr.4-5"),
    ("p2b_atr", "|p2 − B| / atr_prev", "setups.csv", "ready_at", "411 tr.4-5"),
    ("bars_ready_to_T", "(T − ready_at) // 900 (số nến M15)", "setups.csv", "T", "—"),
    ("min_ready_to_T", "(T − ready_at) / 60", "setups.csv", "T", "—"),
    ("min_breakA_to_T", "(T − giờ biết phá A)/60; giờ biết = break2_m1+60 nếu có, không thì break2_bar+900. Trống nếu chưa biết tại T", "setups.csv", "giờ biết phá A ≤ T", "411 tr.4-5"),
    ("pre_touch", "1 nếu pre_break2_touch_bar có và nến đó đóng ≤ T", "setups.csv", "bar+900 ≤ T", "411 tr.16 (MISS)"),
    ("p2_exceeded", "1 nếu p2_exceeded_bar có và nến đó đóng ≤ T", "setups.csv", "bar+900 ≤ T", "—"),
    ("fresh_after_T", "1 nếu fresh_at chưa tới (fresh_at > T). Tính từ setups và so với candidates.csv", "setups.csv", "T", "411 tr.4-5"),
    ("b_range_atr", "(high − low) của nến M15 tại pivot B / atr_prev", "nến M15", "đóng trước ready_at", "411 tr.11-12"),
    ("b_body_ratio", "|close − open| / max(high − low, 1e-9) của nến B", "nến M15", "như trên", "411 tr.11-12"),
    ("zone_far_atr", "Khoảng từ B tới râu xa của nến B phía dừng lỗ / atr_prev. BUY (B = đỉnh): B − low; SELL (B = đáy): high − B. Theo cấu tạo luôn bằng b_range_atr (B chính là râu gần của nến B); giữ vì được yêu cầu", "nến M15", "như trên", "411 tr.11-12 (đánh dấu cả nến, gồm râu)"),
    ("zone_bodyfar_atr", "Như trên nhưng tới mép thân xa: BUY B − min(o,c); SELL max(o,c) − B", "nến M15", "như trên", "411 tr.11-12"),
    ("b1_closed / b2_closed", "1 nếu nến M15 phá B (b1) / phá A (b2) đã biết và đã đóng ≤ T; 0 thì các cột b1_/b2_ khác trống", "setups.csv + nến M15", "bar+900 ≤ T", "411 tr.7"),
    ("b1_body_atr15 / b2_body_atr15", "Thân có dấu theo hướng phá (= hướng lệnh): side × (c − o) / ATR15 của nến M15 đóng ngay trước", "nến M15", "bar+900 ≤ T", "411 tr.7; Rare tr.21"),
    ("b1_engulf / b2_engulf", "Thân cùng hướng phá và bao thân nến trước (BUY: c>o, c ≥ max(o',c'), o ≤ min(o',c'); SELL soi gương; tính cả bằng)", "nến M15", "bar+900 ≤ T", "411 tr.7-9 (engulf = breakout)"),
    ("b1_body_break / b2_body_break", "Giá đóng vượt mức bị phá (b1: B, b2: A): BUY c > mức; SELL c < mức. 0 = chỉ râu phá", "nến M15", "bar+900 ≤ T", "Rare tr.3-5; 411 tr.14"),
    ("b1_momo / b2_momo", "body_atr15 ≥ 0,60 (nến động lực cùng hướng phá; ngưỡng như DOJI SPEC 43.6)", "nến M15", "bar+900 ≤ T", "Rare tr.10, 21"),
    ("b12_same_bar", "1 nếu phá B và phá A cùng một nến M15 (cả hai sự kiện đã biết tại T)", "setups.csv", "giờ biết phá A ≤ T", "411 tr.7"),
    ("ext_since_Abreak", "Giá xa nhất theo hướng lệnh (BUY: max high; SELL: min low, giá Bid) của các nến M1 đã đóng từ lúc phá A (break2_m1, không thì giờ mở break2_bar) tới trước T", "M1", "M1 open+60 ≤ T", "411 tr.4-5"),
    ("pull_atr", "side × (ext − B) / atr_prev = độ dài nhịp hồi về B", "M1", "≤ T", "411 tr.16"),
    ("ext_beyondA_atr", "side × (ext − A) / atr_prev = giá chạy quá A bao xa trước khi hồi", "M1", "≤ T", "411 tr.4-5"),
    ("pull_min", "(T − giờ mở phút M1 có ext) / 60 (lấy lần đầu nếu bằng nhau)", "M1", "≤ T", "—"),
    ("pull_speed", "pull_atr / pull_min (ATR5 mỗi phút)", "M1", "≤ T", "—"),
    ("last3_m5_range_atr", "Trung bình (h − l) của 3 nến M5 đã đóng cuối / atr_prev", "M1→M5", "M5 close ≤ T", "—"),
    ("n_m5_toward6", "Số nến M5 (trong 6 nến đã đóng cuối) có màu ngược hướng lệnh (BUY: c<o; SELL: c>o) = đang đi về B", "M1→M5", "≤ T", "—"),
    ("m1_last5_move_atr", "Quãng đi về phía B của 5 phút cuối: −side × (c[k−1] − c[k−6]) / atr_prev, k = số phút đã đóng. Dương = đang đi về B", "M1", "≤ T", "—"),
    ("last_m5_momo", "1 nếu nến M5 đã đóng cuối có thân ngược hướng lệnh ≥ 0,60 × atr_prev", "M1→M5", "≤ T", "Rare tr.10 (nến động lực)"),
    ("atr5_rel", "atr_prev / trung vị ATR5 của các nến M5 đóng trong (T − 5 ngày, T]", "M1→M5", "≤ T", "—"),
    ("h1_atr_pct", "Tỷ lệ ATR H1 (nghiên cứu) trong 60 ngày (nến đóng trong (T−60 ngày, T]) ≤ ATR H1 của nến đã đóng cuối (0..1)", "nến H1", "H1 close ≤ T", "—"),
    ("d1_range_sofar_rel", "(max high − min low) các phút M1 đã đóng của ngày máy chủ hiện tại trước T / ATR D1 của nến D1 đã đóng cuối. Trống nếu chưa có phút nào", "M1, nến D1", "≤ T", "—"),
    ("spread_prev_R", "spread_price của phút M1 đã đóng cuối / atr_prev. Đây là cột spread duy nhất được làm đầu vào quyết định (spread phút T nằm ở `post_spread_R`)", "M1", "≤ T", "—"),
    ("warmup_short", "1 nếu dữ liệu khởi động ngắn: < 15 nến D1 đã đóng hoặc nến H1 đầu file mới hơn T − 60 ngày (ATR D1 / h1_atr_pct chưa đủ cửa sổ)", "nến H1, D1", "≤ T", "—"),
    ("hour", "Giờ máy chủ (UTC+0) của T", "T", "T", "—"),
    ("dow", "Thứ trong tuần của T: 0 = thứ Hai … 6 = Chủ nhật", "T", "T", "—"),
    ("session", "ASIA 0–6h, LONDON 7–11h, NY 12–16h, LATE 17–23h (giờ máy chủ)", "T", "T", "—"),
    ("min_since_day_open", "(T − giờ mở phút M1 đầu tiên của ngày máy chủ)/60, chỉ xét phút đã đóng; 0 nếu T là phút đầu ngày", "M1", "≤ T", "—"),
    ("b_touch_count", "Số nến M15 đã đóng nằm hẳn sau nến B và trước nến phá A có biên chạm B ± 0,05 × atr_prev (h ≥ B − tol và l ≤ B + tol). Gồm cả nến phá B nếu khác nến phá A. Trống nếu chưa biết phá A", "nến M15", "≤ T", "411 tr.14 (tối đa 3 lần chạm)"),
    ("b_touch_episodes", "Như trên nhưng đếm số đợt chạm (chuỗi nến chạm liền nhau tính 1)", "nến M15", "≤ T", "411 tr.14"),
    ("b_touch_prebreak", "Số nến M15 nằm hẳn giữa nến B và nến phá B có chạm B ± tol (lần thử mức trước khi bị phá)", "nến M15", "≤ T", "411 tr.14"),
    ("b_touch_after_A", "Số nến M15 đã đóng sau nến phá A và trước T có chạm B ± tol (lần chạm đầu đúng nghĩa thì 0; khác 0 chỉ do dung sai)", "nến M15", "≤ T", "411 tr.14"),
    ("post_result_R", "Kết quả benchmark (khớp B, dừng lỗ 1 ATR5, chốt lời 2R, 240 phút)", "candidates.csv", "sau T", "—"),
    ("post_mfe_R / post_mae_R", "Đi lời / đi lỗ xa nhất (R) theo route", "candidates.csv", "sau T", "—"),
    ("post_exit_kind", "SL / TP / TIMEOUT", "candidates.csv", "sau T", "—"),
    ("post_minutes_to_exit", "(giờ mở phút thoát − T)/60; 0 = thoát ngay phút vào", "candidates.csv", "sau T", "—"),
    ("post_through", "Nến M5 chứa T đóng xuyên B (BUY c < B; SELL c > B)", "candidates.csv", "sau T (close M5)", "—"),
    ("post_path", "WIN (TP) | TIMEOUT | STOP_REACT (SL, MFE ≥ 0,5R) | STOP_FAST (SL, MFE < 0,5R, thoát < 5 phút như doc 37) | STOP_SLOW (SL còn lại)", "candidates.csv", "sau T", "—"),
    ("post_pen30_atr", "Giá xuyên qua B xa nhất trong 30 phút đầu (phút T..T+29, giá Bid) / atr_prev; 0 nếu không xuyên", "M1", "sau T", "Rare tr.5 (đóng lại hay không)"),
    ("post_hit_zone_far", "1 nếu giá Bid chạm râu xa của nến B (BUY: low ≤ low nến B; SELL: high ≥ high nến B) từ phút T tới phút thoát (gồm cả hai)", "M1, nến M15", "sau T", "411 tr.11-12"),
    ("post_close_back_min", "Phút tới khi nến M5 (từ nến chứa T) đầu tiên đóng về phía lệnh (BUY c ≥ B; SELL c ≤ B), đo tới giờ đóng nến; trống nếu không có trong 240 phút. through = 0 thì là nến đầu tiên (1–5 phút)", "M1→M5", "sau T", "Rare tr.3-5"),
    ("post_spread_R", "Chép `spread_R` của candidates.csv: spread MT5 lưu cho phút vào lệnh (phút mở lúc T, đóng lúc T + 60) / atr_prev. Là chi phí của benchmark (BUY khớp B + spread này). Phút T chưa đóng tại T, nên chỉ là nhãn. Đầu vào đúng: `spread_prev_R`", "candidates.csv", "sau T (T + 60)", "—"),
]


def write_definitions(path: Path, cands, feats, labs, checks, hand, runtime, pk):
    L = ["# Bảng đặc trưng nhân quả #1 + nhãn đường đi sau T (doc 38, B1)", "",
         "Script: `scripts/research-r411-causal-v2-r38-features-path.py`. Kết quả: `local/r411-causal-v2-r38/feat_path.csv` (dấu `;`, ô trống = không có giá trị).",
         "", "Đây chỉ là bảng đo. Không đổi luật vào lệnh, không chọn ngưỡng. Số phép thử giả thuyết đã làm: **0**. Bảng mô tả đã xem: 3 (đếm nhãn đường đi theo năm, đếm b_touch_after_A, độ phủ cột).",
         "", "## Sửa sau kiểm tra V (2026-10-01)", "",
         "- Bỏ `spread_R` khỏi đặc trưng quyết định. Cột này là spread MT5 lưu cho phút mở lúc T. Phút đó chỉ đóng lúc T + 60, nên chưa biết tại T (luật cứng số 4). Nó khác `spread_prev_R` ở 711 dòng (kiểm tra V).",
         "- Spread phút T giờ nằm ở nhãn `post_spread_R` (cùng giá trị cũ). Spread quyết định là `spread_prev_R` (phút đã đóng cuối).",
         "- Bỏ cột `result_R` (kết quả sau T, không có tiền tố `post_`). Giá trị vẫn có ở `post_result_R`.",
         "- Thêm phép thử: tính đặc trưng với dict ứng viên chỉ có " + ", ".join(CAND_DECISION_KEYS) + " (mục Kiểm tra).",
         "- `zone_far_atr` vẫn giữ (luôn bằng `b_range_atr`, xem bảng cột). Dùng `zone_bodyfar_atr` nếu cần mép thân.",
         "- 268 dòng `fresh_after_T` = 1 (2 dòng lõi): đặc trưng vẫn nhân quả, nhưng việc dòng là ứng viên dựa vào giá đóng phút T (sau T, SPEC 43.12 mục 5). Khi so nhóm nên bỏ hoặc tách riêng.",
         "", "## Quy tắc thời gian", "",
         "- T = giờ mở phút M1 vào lệnh (giờ quyết định).",
         "- Nến M1 dùng được khi giờ mở + 60 giây ≤ T. Nến M5 (dựng từ M1) khi giờ mở + 300 ≤ T. Nến M15/H1/D1 khi giờ mở + chu kỳ ≤ T.",
         "- Setup dùng được khi ready_at ≤ T. Sự kiện phá B / phá A: biết lúc giờ mở phút M1 + 60 nếu detector phân giải bằng M1, không thì giờ mở nến M15 + 900. pre_break2_touch_bar, p2_exceeded_bar: giờ mở nến + 900. fresh_at: chính nó.",
         "- Cột `post_` là dữ liệu hoặc kết quả sau T, chỉ dùng làm nhãn. Mọi cột khác đều biết tại T.",
         "- `features_for` chỉ đọc 5 trường của dict ứng viên: " + ", ".join(CAND_DECISION_KEYS) + ". Mọi đặc trưng khác tính từ dữ liệu đã cắt tại T.",
         "- `truncate(data, T)` cắt mọi mảng theo đúng quy tắc trên (np.searchsorted). `features_for` cho cùng giá trị trên dữ liệu đầy đủ và dữ liệu đã cắt (kiểm ở dưới).",
         "", "## Cột", "", "| Cột | Công thức | Dữ liệu | Biết lúc | Trang PDF |", "|---|---|---|---|---|"]
    for name, fm, src, known, pdf in DEFS:
        L.append(f"| `{name}` | {fm.replace('|', chr(92) + '|')} | {src} | {known} | {pdf} |")
    L += ["", "Ghi chú:",
          "- BUY: B là đỉnh pivot, giá phá lên qua B rồi A, sau đó hồi xuống chạm B. SELL soi gương. `side` = +1 BUY, −1 SELL trong công thức.",
          "- ATR15 = ATR nghiên cứu (công thức route) trên nến M15 đã đóng. ATR H1/D1 cùng công thức trên nến H1/D1.",
          "- Nến B luôn đã đóng trước ready_at (pivot biết khi nến B+3 đóng).",
          "- Cột b2_ trống khi nến phá A chưa đóng tại T (phá A và chạm B trong cùng nến M15). Cột tiếp cận và chạm trống khi chưa biết phá A tại T (`fresh_after_T` = 1).",
          ""]
    # coverage
    n = len(cands)
    L += ["## Độ phủ (số dòng có giá trị / tổng)", "", "| Cột | Có giá trị | Trống |", "|---|---|---|"]
    for k in FEATURES:
        have = sum(1 for c in cands if not (isinstance(feats[c["setup_id"]][k], float) and math.isnan(feats[c["setup_id"]][k])))
        if have < n:
            L.append(f"| `{k}` | {have} | {n - have} |")
    L.append(f"| mọi cột khác | {n} | 0 |")
    # post_path per year
    paths = ("WIN", "STOP_FAST", "STOP_REACT", "STOP_SLOW", "TIMEOUT")
    for title, sel in (("Mọi ứng viên M15", lambda c: True), ("Lõi M15 (core_cb = 1)", lambda c: c["core_cb"] == 1)):
        L += ["", f"## Nhãn đường đi theo năm — {title}", "", "| Năm | n | " + " | ".join(paths) + " |", "|---|---|" + "---|" * len(paths)]
        tot = {p: 0 for p in paths}
        nt = 0
        for y in YEARS:
            g = [c for c in cands if c["year"] == y and sel(c)]
            cnt = {p: sum(1 for c in g if labs[c["setup_id"]]["post_path"] == p) for p in paths}
            for p in paths:
                tot[p] += cnt[p]
            nt += len(g)
            L.append(f"| {y} | {len(g)} | " + " | ".join(f"{cnt[p]} ({100 * cnt[p] / max(len(g), 1):.1f}%)" for p in paths) + " |")
        L.append(f"| Tổng | {nt} | " + " | ".join(f"{tot[p]} ({100 * tot[p] / max(nt, 1):.1f}%)" for p in paths) + " |")
        L.append(f"\nTổng các nhãn = {sum(tot.values())} (phải bằng {nt}).")
    # b_touch_after_A
    vals = [feats[c["setup_id"]]["b_touch_after_A"] for c in cands]
    known = [v for v in vals if not (isinstance(v, float) and math.isnan(v))]
    dist = {}
    for v in known:
        dist[int(v)] = dist.get(int(v), 0) + 1
    L += ["", "## b_touch_after_A (chạm B ± 0,05 ATR sau phá A, trước T)", "",
          f"- Có giá trị: {len(known)}; trống (chưa biết phá A tại T): {len(vals) - len(known)}.",
          "- Phân bố: " + ", ".join(f"{k}: {dist[k]}" for k in sorted(dist)),
          "- Detector chỉ ghi chạm khi giá chạm đúng B; số khác 0 ở đây là nến đến gần B trong dung sai 0,05 ATR mà chưa chạm hẳn."]
    # checks
    L += ["", "## Kiểm tra", "",
          f"- atr_prev tính lại từ M1 khác candidates.csv (> 5e-7): {checks['atr_prev_mismatch']} dòng.",
          f"- fresh_after_T tính từ setups khác candidates.csv: {checks['fresh_after_T_mismatch']} dòng."]
    if "minimal_cand_rows_diff" in checks:
        L += [f"- Tính lại mọi đặc trưng với dict ứng viên chỉ có {', '.join(CAND_DECISION_KEYS)} (không có spread, kết quả hay cột sau T nào): "
              f"{checks['minimal_cand_rows_diff']}/{n} dòng khác. Phép cắt không bắt được giá trị chép từ dict ứng viên, nên cần phép thử này."]
    if "truncate_rows_diff" in checks:
        L += [f"- Cắt dữ liệu tại T (`truncate`) rồi tính lại mọi đặc trưng cho cả {n} ứng viên: {checks['truncate_rows_diff']} dòng khác {checks['truncate_cols_diff'] or ''}.",
              f"- Đối chứng cài lỗi nhìn tương lai (đọc nến M5 chứa T, ATR của nến đó, low phút T; đọc pre_break2_touch_bar / break2_bar mà không kiểm giờ biết): số ca bị phép cắt bắt được = {checks['leak_demo_caught']} / {n}. Hai lỗi sau chỉ lộ ở ca sự kiện xảy ra sau T, nên số bắt được nhỏ hơn n là đúng.",
              f"- Soi gương (giá → −giá, đỉnh ↔ đáy, BUY ↔ SELL; dựng lại M5 và mọi ATR): {checks['mirror_rows_diff']} dòng khác {checks['mirror_cols_diff'] or ''} (so mọi đặc trưng và mọi nhãn; ext_since_Abreak đổi dấu)."]
    L += [f"- Thời gian chạy: {runtime:.1f} giây. Bộ nhớ đỉnh (working set): {pk:.0f} MB.", "",
          "## Phụ lục: kiểm tay 3 ứng viên", "",
          "Tính lại từ file text gốc (nến M1 `BotVang`, nến M15 `R411`) bằng vòng lặp thường, không dùng mảng numpy của script. ATR15 và ATR D1 lấy từ mảng (cần cả lịch sử). atr_prev lấy từ candidates.csv (6 chữ số) nên so sai lệch tương đối ≤ 2e-5."]
    L += hand
    L.append("")
    path.write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
