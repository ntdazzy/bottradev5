#!/usr/bin/env python3
"""R411 causal-v2 A1: M15 gate funnel, SPEC-research controls (doc 13 section 19.1), dedup comparison.

Input: candidates.csv written by scripts/research-r411-causal-v2-route.py (run1) + the same M1 bars.
Research only, never sends orders, writes only under --out. Reuses the route's M1 loader, M5 builder and
outcome function (same 2R/1R benchmark, same M1 rules) by importing the route script read-only.

Controls (every control decision uses only data known at its own entry minute):
  DIRECTION_CONTROL: at the original entry minute m, opposite side, same level B, same risk ATR5[i-1];
      fill SELL at Bid=B, BUY at Ask=B+spread(m); outcome by the route's outcome() with side flipped.
  TIME_CONTROL/SHIFT (doc 13: same moment, fake level shifted by ATR, not the source level):
      armed at T; K draws per candidate: B' = B + s*u*ATR5[i-1], s = +-1 (p=0.5), u ~ U[1,3];
      entry = first M1 minute k > m with open < T+24h that touches B' from the valid side
      (BUY low<=B', SELL high>=B') AND passes the route's M5 approach rule for B';
      risk = ATR5 of the last closed M5 bar at k; same outcome rules.
  TIME_CONTROL/DAY (same level and side, other day): for d = 1..10 armed at T + d*86400 (same clock time),
      entry = first minute in [arm, arm+240 min) touching B from the valid side with the M5 approach rule;
      control value = mean over the days that filled; a seeded random pick among filled days is also reported.
Bootstrap: resample calendar days (server time) of the candidate's T with replacement, fixed seed.

Usage: python -B scripts/research-r411-causal-v2-a1-funnel-controls.py [--run DIR] [--out DIR]
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import sys
import time as _time
import types
from collections import Counter, deque
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RUN = ROOT / "local" / "r411-causal-v2-route" / "run1"
YEARS = (2023, 2024, 2025, 2026)
SEED_CTRL, SEED_BOOT, NBOOT = 411, 20261001, 2000
K_SHIFT, SHIFT_LO, SHIFT_HI, SHIFT_WIN = 10, 1.0, 3.0, 86400
DAY_WIN, DAYS = 240 * 60, tuple(range(1, 11))
DEDUP_S, RG_WINDOW, RG_MIN, BURST_MIN = 3600, 20, 10, 0.90


def load_route():
    p = ROOT / "scripts" / "research-r411-causal-v2-route.py"
    spec = importlib.util.spec_from_file_location("r411_causal_v2_route", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------- candidates
def load_cands(path: Path, R) -> list[dict]:
    out = []
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            if r["tf"] != "M15" or r["T"] == "" or r["atr_prev"] == "":
                continue
            c = {"sid": r["setup_id"], "side": 1 if r["side"] == "BUY" else -1, "B": float(r["B"]),
                 "T": R.pt(r["T"]), "year": int(r["year"]), "atr": float(r["atr_prev"]),
                 "R": float(r["result_R"]), "rR": r["result_R"], "exit": r["exit_kind"],
                 "grade": int(r["grade_cb"]), "sf": int(r["struct_fresh"]), "rf": int(r["rare_fresh"]),
                 "hi": int(r["higher"]), "approach": int(r["approach"]),
                 "burst": float(r["burst"]) if r["burst"] else None, "road_r": float(r["road_r"]),
                 "through": int(r["through"]), "through_known": R.pt(r["through_known"]),
                 "spec_kept": r["dedup_spec_kept"], "chain_kept": r["dedup_chain_kept"],
                 "core_cb": int(r["core_cb"]), "core_chain": int(r["core_chain"]),
                 "scale_file": float(r["risk_scale"]) if r["risk_scale"] else None,
                 "fail": r["first_fail_reason"], "spread_R": float(r["spread_R"])}
            c["day"] = c["T"] // 86400
            c["g_approach"] = c["approach"] == 1
            c["g_burst"] = c["burst"] is not None and c["burst"] >= BURST_MIN
            c["g_road"] = not (1.0 <= c["road_r"] < 2.0)
            c["g_grade"] = c["grade"] == 1
            out.append(c)
    out.sort(key=lambda c: (c["T"], c["sid"]))
    return out


PRE_GATES = ("g_grade", "g_approach", "g_burst", "g_road")


def dedup(rows, mode: str, use_rg: bool = True) -> dict:
    """rows in (T, sid) order, all reaching dedup. Returns {sid: scale} for kept rows."""
    kept, last_kept, last_any = {}, {1: None, -1: None}, None
    pending, window = deque(), deque(maxlen=RG_WINDOW)
    for c in rows:
        T, side = c["T"], c["side"]
        if mode == "spec":
            dup = last_kept[side] is not None and last_kept[side] > T - DEDUP_S
        else:
            dup = last_any is not None and last_any["side"] == side and T - last_any["T"] <= DEDUP_S
            last_any = c
        if dup:
            continue
        while pending and pending[0][0] <= T:
            window.append(pending.popleft()[1])
        n = len(window)
        if not use_rg or n < RG_MIN:
            s = 1.0
        else:
            rate = sum(window) / n
            s = 1.0 if rate < 0.50 else 0.85 if rate < 0.60 else 0.70
        kept[c["sid"]] = s
        last_kept[side] = T
        pending.append((c["through_known"], c["through"]))
    return kept


# ---------------------------------------------------------------- statistics
_BRNG = np.random.default_rng(SEED_BOOT)


def _boot_idx(D):
    return _BRNG.integers(0, D, size=(NBOOT, D))


def boot_mean(vals, days):
    vals, days = np.asarray(vals, float), np.asarray(days)
    if len(vals) == 0:
        return (np.nan, np.nan, np.nan)
    u, inv = np.unique(days, return_inverse=True)
    S, N = np.bincount(inv, weights=vals), np.bincount(inv).astype(float)
    ix = _boot_idx(len(u))
    m = S[ix].sum(1) / N[ix].sum(1)
    return (float(vals.mean()), float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5)))


def boot_diff(v1, d1, v0, d0):
    """mean(v1) - mean(v0), bootstrap by day over the union of days."""
    v1, v0 = np.asarray(v1, float), np.asarray(v0, float)
    if len(v1) == 0 or len(v0) == 0:
        return (np.nan, np.nan, np.nan)
    u, inv = np.unique(np.r_[d1, d0], return_inverse=True)
    i1, i0 = inv[:len(v1)], inv[len(v1):]
    D = len(u)
    S1, N1 = np.bincount(i1, v1, D), np.bincount(i1, minlength=D).astype(float)
    S0, N0 = np.bincount(i0, v0, D), np.bincount(i0, minlength=D).astype(float)
    ix = _boot_idx(D)
    with np.errstate(invalid="ignore", divide="ignore"):
        m = S1[ix].sum(1) / N1[ix].sum(1) - S0[ix].sum(1) / N0[ix].sum(1)
    m = m[np.isfinite(m)]
    return (float(v1.mean() - v0.mean()), float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5)))


def maxdd(vals):
    eq = peak = dd = 0.0
    for v in vals:
        eq += v
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
    return dd


def cell(vals, days, ci=True):
    if len(vals) == 0:
        return "n=0"
    a, lo, hi = boot_mean(vals, days)
    return f"{a:+.3f} [{lo:+.2f},{hi:+.2f}] n={len(vals)}" if ci else f"{a:+.3f} n={len(vals)}"


def dcell(t):
    a, lo, hi = t
    if not np.isfinite(a):
        return "-"
    star = "*" if (lo > 0 or hi < 0) else ""
    return f"{a:+.3f} [{lo:+.2f},{hi:+.2f}]{star}"


def by_year(rows, key="R"):
    out = {y: [c for c in rows if c["year"] == y] for y in YEARS}
    out["ALL"] = list(rows)
    return out


def row_cells(rows, key="R", ci=True):
    g = by_year(rows)
    return [cell([c[key] for c in g[y]], [c["day"] for c in g[y]], ci) for y in (*YEARS, "ALL")]


def diff_cells(pass_rows, fail_rows, key="R"):
    gp, gf = by_year(pass_rows), by_year(fail_rows)
    res = []
    for y in (*YEARS, "ALL"):
        res.append(boot_diff([c[key] for c in gp[y]], [c["day"] for c in gp[y]],
                             [c[key] for c in gf[y]], [c["day"] for c in gf[y]]))
    return res


def years_pos(diffs):
    return sum(1 for d in diffs[:4] if np.isfinite(d[0]) and d[0] > 0)


HDR = "| " + " | ".join(["set"] + [str(y) for y in YEARS] + ["ALL"]) + " |"
SEP = "|" + "---|" * 6


# ---------------------------------------------------------------- controls
class Ctrl:
    def __init__(self, R, log):
        t0 = _time.time()
        self.m1 = R.load_m1(R.COMMON)
        self.m5 = R.build_m5(self.m1)
        m1, m5 = self.m1, self.m5
        self.i5 = np.searchsorted(m5.t, m1.t - m1.t % 300)
        assert np.all(m5.t[self.i5] == m1.t - m1.t % 300)
        self.rng5 = m5.h - m5.l
        self.holder = types.SimpleNamespace(m1=m1)
        self._outcome = R.Route.outcome
        log(f"controls: M1={m1.n} M5={m5.n} ({_time.time() - t0:.1f}s)")

    def outcome(self, k, side, B, risk):
        return self._outcome(self.holder, k, side, B, risk)

    def burst(self, i):
        """route formula: mean range of M5 i-6..i-1 / mean range of M5 i-24..i-1 (closed bars only)."""
        if i - 1 < 300:
            return None
        rng = self.rng5[i - 24:i]
        return float(rng[-6:].mean()) / max(float(rng.mean()), 1e-9)

    def first_touch(self, a, e, side, levels):
        """first minute index in [a, e) touching each level from the valid side with the M5 approach rule."""
        m1, m5 = self.m1, self.m5
        if e <= a:
            return [None] * len(levels)
        i5 = self.i5[a:e]
        c5p, o5 = m5.c[i5 - 1], m5.o[i5]
        lo, hi = m1.l[a:e], m1.h[a:e]
        res = []
        for L in levels:
            if side > 0:
                msk = (lo <= L) & (c5p >= L) & (o5 >= L)
            else:
                msk = (hi >= L) & (c5p <= L) & (o5 <= L)
            res.append(a + int(np.argmax(msk)) if msk.any() else None)
        return res

    def walk_market(self, m, side, risk, T):
        """Market entry at the close of minute m (BUY Ask = close+spread(m), SELL Bid = close); walk minutes m+1..
        (open < T+240 min): loss before win, BUY on Bid h/l, SELL on h/l + spread; timeout at last close."""
        m1 = self.m1
        spm = float(m1.sp[m])
        fill = float(m1.c[m]) + (spm if side > 0 else 0.0)
        sl, tp = fill - side * risk, fill + side * 2 * risk
        a, e = m + 1, int(np.searchsorted(m1.t, T + 240 * 60, side="left"))
        if e <= a:
            return 0.0
        sp = m1.sp[a:e]
        hi = m1.h[a:e] + (sp if side < 0 else 0.0)
        lo = m1.l[a:e] + (sp if side < 0 else 0.0)
        loss, win = (lo <= sl, hi >= tp) if side > 0 else (hi >= sl, lo <= tp)
        ev = loss | win
        if ev.any():
            q = int(np.argmax(ev))
            return -1.0 if loss[q] else 2.0
        px = m1.c[e - 1] + (m1.sp[e - 1] if side < 0 else 0.0)
        return float(side * (px - fill) / risk)

    def trade(self, k, side, L):
        i = int(self.i5[k])
        risk = max(float(self.m5.atr[i - 1]), 1e-9)
        assert self.m5.ct[i - 1] <= self.m1.t[k]
        o = self.outcome(k, side, L, risk)
        return {"R": float(o["result_R"]), "exit": o["exit_kind"], "k": k, "burst": self.burst(i),
                "stop_m": int(o["exit_kind"] == "SL" and o["xk"] == k)}


def run_controls(cands, ctl: Ctrl, log):
    m1 = ctl.m1
    rng_shift = np.random.default_rng(SEED_CTRL)
    rng_day = np.random.default_rng(SEED_CTRL + 1)
    bad = 0
    t0 = _time.time()
    for c in cands:
        m = int(np.searchsorted(m1.t, c["T"]))
        assert m1.t[m] == c["T"]
        side, B, atr = c["side"], c["B"], c["atr"]
        o = ctl.outcome(m, side, B, atr)                                   # re-derive the original (sanity)
        if f"{o['result_R']:.6f}" != c["rR"] or o["exit_kind"] != c["exit"]:
            bad += 1
        c["orig_stop_m"] = int(o["exit_kind"] == "SL" and o["xk"] == m)
        # DIRECTION_CONTROL
        d = ctl.outcome(m, -side, B, atr)
        c["dir_R"], c["dir_exit"] = float(d["result_R"]), d["exit_kind"]
        c["dir_stop_m"] = int(d["exit_kind"] == "SL" and d["xk"] == m)
        c["mk_R"] = ctl.walk_market(m, side, atr, c["T"])                 # symmetric variant, same direction
        c["mk_opp_R"] = ctl.walk_market(m, -side, atr, c["T"])            # symmetric variant, opposite
        # TIME_CONTROL / SHIFT
        s = rng_shift.choice(np.array([-1.0, 1.0]), size=K_SHIFT)
        u = rng_shift.uniform(SHIFT_LO, SHIFT_HI, size=K_SHIFT)
        levels = B + s * u * atr
        e = int(np.searchsorted(m1.t, c["T"] + SHIFT_WIN, side="left"))
        ks = ctl.first_touch(m + 1, e, side, levels)
        sh = [(ctl.trade(k, side, L), sg) for k, L, sg in zip(ks, levels, s) if k is not None]
        c["sh_n"] = len(sh)
        c["sh_R"] = float(np.mean([t["R"] for t, _ in sh])) if sh else None
        c["sh_R1"] = sh[0][0]["R"] if sh else None
        c["sh_list"] = [(t["R"], sg, t["burst"], t["stop_m"]) for t, sg in sh]
        # TIME_CONTROL / DAY
        dres = {}
        for dd in DAYS:
            arm = c["T"] + dd * 86400
            a = int(np.searchsorted(m1.t, arm))
            b = int(np.searchsorted(m1.t, arm + DAY_WIN))
            k = ctl.first_touch(a, b, side, [B])[0]
            if k is not None:
                dres[dd] = ctl.trade(k, side, B)
        c["day_n"] = len(dres)
        c["day_R"] = float(np.mean([t["R"] for t in dres.values()])) if dres else None
        pick = None
        for dd in rng_day.permutation(np.array(DAYS)):
            if int(dd) in dres:
                pick = dres[int(dd)]
                break
        c["day_R1"] = pick["R"] if pick else None
    log(f"controls computed for {len(cands)} M15 candidates ({_time.time() - t0:.1f}s); "
        f"original outcome re-derivation mismatches: {bad}")
    return bad


# ---------------------------------------------------------------- report
def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default=str(DEFAULT_RUN))
    ap.add_argument("--out", default=str(DEFAULT_RUN))
    ap.add_argument("--no-controls", action="store_true")
    a = ap.parse_args(argv)
    run, out = Path(a.run), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    logs = []

    def log(s):
        print(s, flush=True)
        logs.append(s)

    t_start = _time.time()
    R = load_route()
    cands = load_cands(run / "candidates.csv", R)
    log(f"M15 candidates: {len(cands)}")
    ctl = Ctrl(R, log)
    # exact burst from M5 (the csv prints 6 decimals; one candidate sits at 0.9 - 1e-16)
    nb = 0
    for c in cands:
        mm = int(np.searchsorted(ctl.m1.t, c["T"]))
        i = int(ctl.i5[mm])
        c["gap"] = int((ctl.m1.o[mm] < c["B"]) if c["side"] > 0 else (ctl.m1.o[mm] > c["B"]))
        b = ctl.burst(i)
        assert (b is None) == (c["burst"] is None) and (b is None or abs(b - c["burst"]) < 5e-7), c["sid"]
        nb += int(b is not None and (b >= BURST_MIN) != (c["burst"] >= BURST_MIN))
        c["burst"] = b
        c["g_burst"] = b is not None and b >= BURST_MIN
    log(f"burst recomputed from M5 for {len(cands)} candidates; gate decisions changed vs 6-dp csv value: {nb}")
    ff = Counter()
    for c in cands:
        f = ("NOT_FRESH_STRUCTURE" if not c["sf"] else "NOT_FRESH_RARE_SNR" if not c["rf"] else
             "NO_HTF_CONFLUENCE" if not c["hi"] else "WRONG_APPROACH" if not c["g_approach"] else
             "BURST_LOW" if not c["g_burst"] else "ROADBLOCK_1_2R" if not c["g_road"] else None)
        exp = c["fail"] if c["fail"] not in ("", "DEDUP_60M") else None
        ff[f == exp] += 1
    log(f"first-fail reason reproduction (pre-dedup gates): {dict(ff)}")
    assert ff[False] == 0
    L: list[str] = []
    P = L.append

    # ---- stack reproduction
    pre = [c for c in cands if all(c[g] for g in PRE_GATES)]
    kept = dedup(pre, "spec")
    kept_ch = dedup(pre, "chain")
    for c in cands:
        c["core"] = int(c["sid"] in kept)
        c["scale"] = kept.get(c["sid"])
        c["Rs"] = c["R"] * c["scale"] if c["scale"] is not None else None
        c["core_ch"] = int(c["sid"] in kept_ch)
        c["Rs_ch"] = c["R"] * kept_ch[c["sid"]] if c["sid"] in kept_ch else None
    mism = sum(1 for c in cands if c["core"] != c["core_cb"] or c["core_ch"] != c["core_chain"]
               or (c["core"] and abs(c["scale"] - c["scale_file"]) > 1e-9))
    log(f"stack reproduction vs candidates.csv (core_cb, core_chain, risk_scale): {mism} mismatches")
    assert mism == 0
    core = [c for c in cands if c["core"]]

    P("# R411 causal-v2 A1 - gate funnel, controls, dedup (M15)")
    P("")
    P("Source: `local/r411-causal-v2-route/run1/candidates.csv` (route `scripts/research-r411-causal-v2-route.py`, CB main). "
      "Script: `scripts/research-r411-causal-v2-a1-funnel-controls.py`. R = 2R/1R research benchmark per candidate "
      "(fill at B, risk ATR5[i-1], timeout 240 min), unscaled unless marked scaled.")
    P(f"Cells: `avgR [95% CI] n`. CI = bootstrap by calendar day of T (server time), {NBOOT} resamples, seed {SEED_BOOT}. "
      "`*` = CI excludes 0. 2026 = Jan-Sep. doc 13 section 19: n<100 = LOW DATA, 100-299 = hint only.")
    P("")
    P(f"Reproduction check: my dedup + risk governor on the pre-dedup set gives the same core_cb / core_chain / risk_scale as the file ({mism} mismatches).")
    P("")

    # ---- (1a) cumulative funnel
    P("## 1. Gate funnel (M15, closed-bar flags)")
    P("")
    P("### 1a. Cumulative (SPEC order)")
    P("")
    P(HDR)
    P(SEP)
    stages = [("all USED candidates", cands)]
    cur = cands
    for g, name in zip(PRE_GATES, ("+ grade (struct_fresh & rare_fresh & higher)", "+ approach", "+ burst >= 0.90",
                                     "+ roadblock not in [1R,2R)")):
        cur = [c for c in cur if c[g]]
        stages.append((name, cur))
    stages.append(("+ dedup 60m (SPEC) = core", core))
    for name, rows in stages:
        P("| " + name + " | " + " | ".join(row_cells(rows)) + " |")
    P("| core, risk-scaled (R x scale) | " + " | ".join(row_cells(core, "Rs")) + " |")
    P("")
    P("### 1b. Pass vs rejected at each stage (cumulative; diff = avgR(pass) - avgR(rejected), bootstrap by day)")
    P("")
    P("| stage | " + " | ".join(str(y) for y in YEARS) + " | ALL | years diff>0 |")
    P("|---|---|---|---|---|---|---|")
    prev = cands
    stage_rej = {}
    for (name, rows) in stages[1:]:
        ids = {c["sid"] for c in rows}
        rej = [c for c in prev if c["sid"] not in ids]
        stage_rej[name] = rej
        dif = diff_cells(rows, rej)
        P(f"| {name} | " + " | ".join(dcell(d) for d in dif) + f" | {years_pos(dif)}/4 |")
        prev = rows
    P("")
    P("Rejected-at-stage sets (avgR n):")
    P("")
    P(HDR)
    P(SEP)
    for name, rej in stage_rej.items():
        P(f"| rejected by {name[2:]} | " + " | ".join(row_cells(rej, ci=False)) + " |")
    P("")

    # ---- (1c) gate alone
    P("### 1c. Each gate alone on all 4,897 candidates")
    P("")
    alone = [("grade", lambda c: c["g_grade"]), ("  struct_fresh", lambda c: c["sf"] == 1),
             ("  rare_fresh", lambda c: c["rf"] == 1), ("  higher", lambda c: c["hi"] == 1),
             ("approach", lambda c: c["g_approach"]), ("burst >= 0.90", lambda c: c["g_burst"]),
             ("roadblock not in [1,2)R", lambda c: c["g_road"])]
    ded_all = dedup(cands, "spec", use_rg=False)
    alone.append(("dedup 60m SPEC", lambda c: c["sid"] in ded_all))
    P("Pass set avgR:")
    P("")
    P(HDR)
    P(SEP)
    alone_sets = []
    for name, f in alone:
        ps = [c for c in cands if f(c)]
        fs = [c for c in cands if not f(c)]
        alone_sets.append((name, ps, fs))
        P(f"| {name} | " + " | ".join(row_cells(ps)) + " |")
    P("")
    P("Diff avgR(pass) - avgR(fail):")
    P("")
    P("| gate alone | " + " | ".join(str(y) for y in YEARS) + " | ALL | years diff>0 | fail n |")
    P("|---|---|---|---|---|---|---|---|")
    for name, ps, fs in alone_sets:
        dif = diff_cells(ps, fs)
        P(f"| {name} | " + " | ".join(dcell(d) for d in dif) + f" | {years_pos(dif)}/4 | {len(fs)} |")
    P("")

    ap_f = [c for c in cands if not c["g_approach"]]
    P("Benchmark check for the approach gate: the benchmark always fills at B. When the entry minute already OPENS beyond B "
      "(BUY open < B / SELL open > B) a resting limit would have filled at the better open, so the benchmark understates those rows.")
    P("")
    P("| subset | n | avgR | win% | through |")
    P("|---|---|---|---|---|")
    for nm, rows in (("approach pass", [c for c in cands if c["g_approach"]]),
                     ("approach fail, minute m opens beyond B", [c for c in ap_f if c["gap"]]),
                     ("approach fail, minute m opens on the valid side", [c for c in ap_f if not c["gap"]])):
        P(f"| {nm} | {len(rows)} | {np.mean([c['R'] for c in rows]):+.3f} | {100 * np.mean([c['R'] > 0 for c in rows]):.1f} | "
          f"{np.mean([c['through'] for c in rows]):.3f} |")
    P("")

    # ---- (1d) leave-one-out
    P("### 1d. Leave-one-out (full stack minus one gate, SPEC dedup re-run, unscaled R)")
    P("")
    P("`marginal rejects` = candidates passing every other pre-dedup gate but failing this one (before dedup); "
      "diff = avgR(full pre-dedup set) - avgR(marginal rejects).")
    P("")
    P("| dropped gate | stack-without n / avgR per year (2023, 2024, 2025, 2026, ALL) | marginal rejects n / avgR (ALL) | diff pass - marginal (per year ...; ALL) | years diff>0 |")
    P("|---|---|---|---|---|")
    loo_defs = [("grade", ("g_approach", "g_burst", "g_road"), None),
                ("struct_fresh", ("g_approach", "g_burst", "g_road"), ("rf", "hi")),
                ("rare_fresh", ("g_approach", "g_burst", "g_road"), ("sf", "hi")),
                ("higher", ("g_approach", "g_burst", "g_road"), ("sf", "rf")),
                ("approach", ("g_grade", "g_burst", "g_road"), None),
                ("burst", ("g_grade", "g_approach", "g_road"), None),
                ("roadblock", ("g_grade", "g_approach", "g_burst"), None)]
    fullpre = pre
    for name, gates, comps in loo_defs:
        def ok(c, gates=gates, comps=comps):
            if not all(c[g] for g in gates):
                return False
            if comps is not None:
                return all(c[k] == 1 for k in comps)
            return True
        base = [c for c in cands if ok(c)]
        kept_x = dedup(base, "spec", use_rg=False)
        stack = [c for c in base if c["sid"] in kept_x]
        ids_full = {c["sid"] for c in fullpre}
        marg = [c for c in base if c["sid"] not in ids_full]
        gy = by_year(stack)
        s1 = "; ".join(f"{len(gy[y])} / {np.mean([c['R'] for c in gy[y]]):+.3f}" for y in (*YEARS, "ALL"))
        dif = diff_cells(fullpre, marg)
        P(f"| {name} | {s1} | {len(marg)} / {np.mean([c['R'] for c in marg]) if marg else float('nan'):+.3f} | "
          + "; ".join(f"{d[0]:+.3f}" for d in dif[:4]) + f"; ALL {dcell(dif[4])} | {years_pos(dif)}/4 |")
    rej_d = [c for c in pre if c["sid"] not in kept]
    dif = diff_cells(core, rej_d)
    gy = by_year(pre)
    s1 = "; ".join(f"{len(gy[y])} / {np.mean([c['R'] for c in gy[y]]):+.3f}" for y in (*YEARS, "ALL"))
    P(f"| dedup | {s1} | {len(rej_d)} / {np.mean([c['R'] for c in rej_d]):+.3f} | "
      + "; ".join(f"{d[0]:+.3f}" for d in dif[:4]) + f"; ALL {dcell(dif[4])} | {years_pos(dif)}/4 |")
    P("")
    P("Full core for reference (n / avgR): " + "; ".join(
        f"{y}: {len(by_year(core)[y])} / {np.mean([c['R'] for c in by_year(core)[y]]):+.3f}" for y in (*YEARS, "ALL")))
    P("")

    hb = [c for c in cands if c["sf"] and c["rf"] and c["g_approach"] and c["g_burst"] and c["g_road"]]
    P("Diagnostic for `higher` (base = passes every other pre-dedup gate; rows are pre-dedup):")
    P("")
    P("| higher | side | n | avgR | win% | through | road_r < 1 share | mean spread_R |")
    P("|---|---|---|---|---|---|---|---|")
    for h in (1, 0):
        for sd, sn in ((1, "BUY"), (-1, "SELL"), (0, "both")):
            rows = [c for c in hb if c["hi"] == h and (sd == 0 or c["side"] == sd)]
            P(f"| {h} | {sn} | {len(rows)} | {np.mean([c['R'] for c in rows]):+.3f} | {100 * np.mean([c['R'] > 0 for c in rows]):.1f} | "
              f"{np.mean([c['through'] for c in rows]):.3f} | {np.mean([c['road_r'] < 1 for c in rows]):.2f} | "
              f"{np.mean([c['spread_R'] for c in rows]):.3f} |")
    P("")

    # ---- (1e) risk governor
    P("### 1e. Risk governor (sizing only) on the core")
    P("")
    P("| state (scale) | " + " | ".join(str(y) for y in YEARS) + " | ALL |")
    P("|---|---|---|---|---|---|")
    for s, nm in ((1.0, "NORMAL/warmup 1.00"), (0.85, "CAUTIOUS 0.85"), (0.70, "DEFENSIVE 0.70")):
        rows = [c for c in core if abs(c["scale"] - s) < 1e-9]
        P(f"| {nm} | " + " | ".join(row_cells(rows)) + " |")
    dd_line = []
    for y in (*YEARS, "ALL"):
        rows = by_year(core)[y]
        dd_line.append(f"{maxdd([c['R'] for c in rows]):.1f} / {maxdd([c['Rs'] for c in rows]):.1f}")
    P("| maxDD unscaled / scaled (R) | " + " | ".join(dd_line) + " |")
    dif = diff_cells([c for c in core if c["scale"] == 1.0], [c for c in core if c["scale"] < 1.0])
    P("| diff NORMAL - (CAUTIOUS+DEFENSIVE) | " + " | ".join(dcell(d) for d in dif) + " |")
    P("")

    # ---- (2) controls
    if not a.no_controls:
        bad = run_controls(cands, ctl, log)
        P("## 2. Controls (doc 13 section 19.1)")
        P("")
        P(f"Original outcome re-derived from M1 with the route's outcome(): {bad} mismatches of {len(cands)}.")
        P("")
        P("Method (fixed seeds; every control decision uses only data known at its own entry minute):")
        P("")
        P("- DIRECTION_CONTROL: same minute m, same level B, same risk ATR5[i-1], opposite side (SELL fills at Bid = B, "
          "BUY at Ask = B + spread(m)); same M1 rules (in minute m only the stop counts; loss before win; 240 min timeout).")
        P(f"- TIME_CONTROL/SHIFT (doc 13 wording): armed at T, fake level B' = B + s*u*ATR5[i-1], s = +-1 (p 0.5), "
          f"u ~ U[{SHIFT_LO},{SHIFT_HI}] (so B' never equals the source level), {K_SHIFT} draws per candidate, seed {SEED_CTRL}. "
          "Entry = first M1 minute after m (open < T+24h) touching B' from the valid side with the route's M5 approach rule for B'; "
          "risk = ATR5 of the last closed M5 at that minute; same outcome rules. Control value per candidate = mean over filled draws.")
        P(f"- TIME_CONTROL/DAY (same level and side, other day): for each d = 1..10, armed at T + d days (same clock time); "
          f"entry = first minute in [arm, arm + 240 min) touching B from the valid side with the M5 approach rule. "
          f"Value = mean over filled days; `pick` = one filled day chosen by a seeded random order (seed {SEED_CTRL + 1}).")
        P("- Paired diff = original R - control R on candidates whose control filled, bootstrap by day of original T.")
        P("")
        subsets = [("ALL M15", cands), ("approach pass (like-for-like with controls)", [c for c in cands if c["g_approach"]]),
                   ("grade pass", [c for c in cands if c["g_grade"]]),
                   ("pre-dedup (all gates)", pre), ("CORE", core)]
        P("### 2a. DIRECTION_CONTROL")
        P("")
        P("| set | measure | " + " | ".join(str(y) for y in YEARS) + " | ALL |")
        P("|---|---|---|---|---|---|---|")
        for nm, rows in subsets:
            P(f"| {nm} | original | " + " | ".join(row_cells(rows)) + " |")
            P(f"| {nm} | opposite side | " + " | ".join(row_cells(rows, "dir_R")) + " |")
            g = by_year(rows)
            dif = [boot_mean([c["R"] - c["dir_R"] for c in g[y]], [c["day"] for c in g[y]]) for y in (*YEARS, "ALL")]
            P(f"| {nm} | paired diff orig - opp | " + " | ".join(dcell(d) for d in dif) + " |")
        P("")
        P("Symmetric variant (removes the entry-minute asymmetry): both directions enter at market at the CLOSE of minute m "
          "(BUY Ask = close + spread(m), SELL Bid = close), same risk ATR5[i-1], TP 2R, walk from minute m+1, loss before win, 240 min timeout.")
        P("")
        P("| set | measure | " + " | ".join(str(y) for y in YEARS) + " | ALL |")
        P("|---|---|---|---|---|---|---|")
        for nm, rows in subsets:
            P(f"| {nm} | 411 direction, market at close m | " + " | ".join(row_cells(rows, "mk_R")) + " |")
            P(f"| {nm} | opposite, market at close m | " + " | ".join(row_cells(rows, "mk_opp_R")) + " |")
            g = by_year(rows)
            dif = [boot_mean([c["mk_R"] - c["mk_opp_R"] for c in g[y]], [c["day"] for c in g[y]]) for y in (*YEARS, "ALL")]
            P(f"| {nm} | paired diff 411 - opposite | " + " | ".join(dcell(d) for d in dif) + " |")
        P("")
        P("By side (ALL years):")
        P("")
        P("| set | side | n | original | opposite side | paired diff |")
        P("|---|---|---|---|---|---|")
        for nm, rows in (subsets[0], subsets[4]):
            for sd, sn in ((1, "BUY"), (-1, "SELL")):
                r = [c for c in rows if c["side"] == sd]
                P(f"| {nm} | {sn} (opp = {'SELL' if sd > 0 else 'BUY'}) | {len(r)} | {cell([c['R'] for c in r], [c['day'] for c in r])} | "
                  f"{cell([c['dir_R'] for c in r], [c['day'] for c in r])} | "
                  f"{dcell(boot_mean([c['R'] - c['dir_R'] for c in r], [c['day'] for c in r]))} |")
            for sd, sn in ((1, "BUY"), (-1, "SELL")):
                r = [c for c in rows if c["side"] == sd]
                P(f"| {nm} | {sn}, symmetric close-m variant | {len(r)} | {cell([c['mk_R'] for c in r], [c['day'] for c in r])} | "
                  f"{cell([c['mk_opp_R'] for c in r], [c['day'] for c in r])} | "
                  f"{dcell(boot_mean([c['mk_R'] - c['mk_opp_R'] for c in r], [c['day'] for c in r]))} |")
            db = np.mean([c["R"] - c["dir_R"] for c in rows if c["side"] > 0])
            ds = np.mean([c["R"] - c["dir_R"] for c in rows if c["side"] < 0])
            mb = np.mean([c["mk_R"] - c["mk_opp_R"] for c in rows if c["side"] > 0])
            ms = np.mean([c["mk_R"] - c["mk_opp_R"] for c in rows if c["side"] < 0])
            P(f"| {nm} | side-balanced (mean of BUY and SELL paired diffs; cancels a common drift) | - | - | - | "
              f"at B: {(db + ds) / 2:+.3f}; close-m: {(mb + ms) / 2:+.3f} |")
        P("")
        P("Minute-m stop check (in minute m only the stop counts): stopped in the entry minute - "
          f"ALL original {sum(c['orig_stop_m'] for c in cands)}, opposite {sum(c['dir_stop_m'] for c in cands)}; "
          f"CORE original {sum(c['orig_stop_m'] for c in core)}, opposite {sum(c['dir_stop_m'] for c in core)} "
          "(the opposite side's stop sits on the side the price came from, so part of its minute-m stops may be pre-touch prices; "
          "see the sensitivity line below).")
        for nm, rows in (subsets[0], subsets[4]):
            r = [c for c in rows if not c["dir_stop_m"] and not c["orig_stop_m"]]
            P(f"- {nm} excluding candidates stopped in minute m on either side: n={len(r)}, original "
              f"{np.mean([c['R'] for c in r]):+.3f}, opposite {np.mean([c['dir_R'] for c in r]):+.3f}, paired diff "
              f"{dcell(boot_mean([c['R'] - c['dir_R'] for c in r], [c['day'] for c in r]))}")
        P("")
        P("### 2b. TIME_CONTROL / SHIFT (same moment, random level +-1..3 ATR5)")
        P("")
        P("| set | measure | " + " | ".join(str(y) for y in YEARS) + " | ALL |")
        P("|---|---|---|---|---|---|---|")
        for nm, rows in subsets:
            r = [c for c in rows if c["sh_n"] > 0]
            fill = sum(c["sh_n"] for c in rows) / (K_SHIFT * max(len(rows), 1))
            P(f"| {nm} (draw fill {fill:.0%}, cand with >=1 fill {len(r)}/{len(rows)}) | original (paired rows) | " + " | ".join(row_cells(r)) + " |")
            P(f"| {nm} | control mean of draws | " + " | ".join(row_cells(r, "sh_R")) + " |")
            P(f"| {nm} | control single draw | " + " | ".join(row_cells(r, "sh_R1", ci=False)) + " |")
            g = by_year(r)
            dif = [boot_mean([c["R"] - c["sh_R"] for c in g[y]], [c["day"] for c in g[y]]) for y in (*YEARS, "ALL")]
            P(f"| {nm} | paired diff orig - ctrl | " + " | ".join(dcell(d) for d in dif) + " |")
        P("")
        # shift split by direction of shift and burst
        allsh = [(c, t) for c in cands for t in c["sh_list"]]
        coresh = [(c, t) for c in core for t in c["sh_list"]]
        P("Shift draws pooled (each draw one trade): ")
        P("")
        P("| set | draws | avgR all draws | B' on the through side (BUY B' < B, SELL B' > B) | B' on the approach side | draws with burst >= 0.90 at control entry |")
        P("|---|---|---|---|---|---|")
        for nm, lst in (("ALL M15", allsh), ("CORE", coresh)):
            tow = [t[0] for c, t in lst if t[1] * c["side"] < 0]
            ag = [t[0] for c, t in lst if t[1] * c["side"] > 0]
            bu = [t[0] for c, t in lst if t[2] is not None and t[2] >= BURST_MIN]
            P(f"| {nm} | {len(lst)} | {np.mean([t[0] for c, t in lst]):+.3f} | {np.mean(tow):+.3f} (n={len(tow)}) | "
              f"{np.mean(ag):+.3f} (n={len(ag)}) | {np.mean(bu):+.3f} (n={len(bu)}) |")
        P("")
        P("### 2c. TIME_CONTROL / DAY (same level and side, same clock time 1-10 days later)")
        P("")
        P("| set | measure | " + " | ".join(str(y) for y in YEARS) + " | ALL |")
        P("|---|---|---|---|---|---|---|")
        for nm, rows in subsets:
            r = [c for c in rows if c["day_n"] > 0]
            fill = sum(c["day_n"] for c in rows) / (len(DAYS) * max(len(rows), 1))
            P(f"| {nm} (day fill {fill:.0%}, cand with >=1 fill {len(r)}/{len(rows)}) | original (paired rows) | " + " | ".join(row_cells(r)) + " |")
            P(f"| {nm} | control mean of filled days | " + " | ".join(row_cells(r, "day_R")) + " |")
            P(f"| {nm} | control random pick | " + " | ".join(row_cells(r, "day_R1", ci=False)) + " |")
            g = by_year(r)
            dif = [boot_mean([c["R"] - c["day_R"] for c in g[y]], [c["day"] for c in g[y]]) for y in (*YEARS, "ALL")]
            P(f"| {nm} | paired diff orig - ctrl | " + " | ".join(dcell(d) for d in dif) + " |")
        P("")
        # write per-candidate control file
        with open(out / "a1_controls.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["setup_id", "year", "side", "core", "result_R", "dir_R", "mk_R", "mk_opp_R", "sh_fills", "sh_R_mean", "sh_R_first",
                        "day_fills", "day_R_mean", "day_R_pick"])
            for c in cands:
                w.writerow([c["sid"], c["year"], "BUY" if c["side"] > 0 else "SELL", c["core"], c["rR"], f"{c['dir_R']:.6f}", f"{c['mk_R']:.6f}", f"{c['mk_opp_R']:.6f}",
                            c["sh_n"], "" if c["sh_R"] is None else f"{c['sh_R']:.6f}",
                            "" if c["sh_R1"] is None else f"{c['sh_R1']:.6f}", c["day_n"],
                            "" if c["day_R"] is None else f"{c['day_R']:.6f}",
                            "" if c["day_R1"] is None else f"{c['day_R1']:.6f}"])

    # ---- (3) dedup comparison
    P("## 3. Old chained dedup vs SPEC dedup")
    P("")
    P("SPEC: skip if a KEPT same-side setup has T > now - 3600 s. Old chained: skip if the previous candidate that reached dedup "
      "(either side, kept or not) has the same side and now - T_prev <= 3600 s.")
    P("")
    core_ch = [c for c in cands if c["core_ch"]]
    P(HDR)
    P(SEP)
    P("| core SPEC | " + " | ".join(row_cells(core)) + " |")
    P("| core chained | " + " | ".join(row_cells(core_ch)) + " |")
    P("| core SPEC scaled | " + " | ".join(row_cells(core, "Rs")) + " |")
    P("| core chained scaled | " + " | ".join(row_cells(core_ch, "Rs_ch")) + " |")
    both = [c for c in cands if c["core"] and c["core_ch"]]
    only_s = [c for c in cands if c["core"] and not c["core_ch"]]
    only_c = [c for c in cands if c["core_ch"] and not c["core"]]
    P("| in both | " + " | ".join(row_cells(both, ci=False)) + " |")
    P("| SPEC only | " + " | ".join(row_cells(only_s, ci=False)) + " |")
    P("| chained only | " + " | ".join(row_cells(only_c, ci=False)) + " |")
    dd_s = [f"{maxdd([c['R'] for c in by_year(core)[y]]):.1f} / {maxdd([c['R'] for c in by_year(core_ch)[y]]):.1f}" for y in (*YEARS, "ALL")]
    P("| maxDD R SPEC / chained | " + " | ".join(dd_s) + " |")
    P("")
    # mechanism
    mech = Counter()
    last_any = None
    for c in pre:
        if c["core"] != c["core_ch"]:
            if c["core"]:
                if last_any is not None and last_any["side"] == c["side"] and c["T"] - last_any["T"] == DEDUP_S:
                    mech["SPEC keeps, chained drops: previous same-side candidate exactly 3600 s earlier (strict >)"] += 1
                else:
                    mech["SPEC keeps, chained drops: chained anchor is an earlier same-side candidate that was itself deduped (chain drift)"] += 1
            else:
                if last_any is not None and last_any["side"] != c["side"]:
                    mech["chained keeps, SPEC drops: an opposite-side candidate in between reset the chain"] += 1
                else:
                    mech["chained keeps, SPEC drops: other (divergent kept history)"] += 1
        last_any = c
    P("Mechanism of disagreements (pre-dedup set, " + str(len(pre)) + " candidates):")
    P("")
    for k, v in mech.most_common():
        P(f"- {k}: {v}")
    P("")
    ded_all_ch = dedup(cands, "chain", use_rg=False)
    P("Dedup alone on all 4,897 candidates:")
    P("")
    P(HDR)
    P(SEP)
    P("| SPEC kept | " + " | ".join(row_cells([c for c in cands if c['sid'] in ded_all])) + " |")
    P("| chained kept | " + " | ".join(row_cells([c for c in cands if c['sid'] in ded_all_ch])) + " |")
    P("| SPEC dropped | " + " | ".join(row_cells([c for c in cands if c['sid'] not in ded_all], ci=False)) + " |")
    P("| chained dropped | " + " | ".join(row_cells([c for c in cands if c['sid'] not in ded_all_ch], ci=False)) + " |")
    P("")
    P("## Run log")
    P("")
    P("```")
    for s in logs:
        P(s)
    P(f"total runtime {_time.time() - t_start:.1f}s")
    P("```")
    (out / "A1-funnel-controls.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    log(f"written {out / 'A1-funnel-controls.md'} ({_time.time() - t_start:.1f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
