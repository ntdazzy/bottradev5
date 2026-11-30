#!/usr/bin/env python3
"""R411 causal-v2 A5: causal DCA (SPEC 13/33) and H1 scalp->swing gate + M5 runner (SPEC 14/34/34.1).

Offline research only, never sends orders. Inputs: route output run1/candidates.csv (M15 core, M30, H1
candidates; produced by research-r411-causal-v2-route.py), detector setups.csv (H1 shapes), M1 bars.
Causal rule: every datum used for a decision at time t has known_at <= t.
  DCA at add minute m2 (open T2):
    - parent (M15 core leg) alive: its exit minute has not closed by T2 (t_exit >= T2) AND, conservative,
      neither its SL nor its TP could be hit inside minute m2 itself (order inside the minute unknown);
    - risk governor state at T2: last 20 kept core setups whose touch M5 bar closed by T2 (count<10 or
      rate<0.50 -> NORMAL);
    - better price: BUY fill2 < fill1, SELL fill2 > fill1 (fill = Ask for BUY, Bid for SELL at the touch minute);
    - add leg = first M30 candidate (grade_cb, standard approach) of the same side with T1 < T2 <= T1 + W.
  H1 gate: an H1 setup of the same side with T1 < known_at < t_2r (t_2r = open of the M1 minute where 2R
    was hit), risk governor NORMAL at known_at. known_at readings:
    a  = ready_at (shape known), pool = every H1 setup emitted in setups.csv that is still live at ready_at
         (not USED_BEFORE_KNOWN, not AMBIGUOUS with ambiguous_at <= ready_at, order_flag 0);
    aU = ready_at but pool = H1 candidates that were touched later (USED) -> selection uses the future; shown
         only to measure that leak;
    f  = fresh_at (A broken, pending at B), same live filter;
    t  = H1 graded candidate touch minute closed (T_h1 + 60);
    b  = H1 graded candidate entry trigger: first M5 close beyond the extreme of the touch M5 bar within
         bars i+1..i+3; known at that M5 close;  bA = same trigger, any H1 candidate (ungraded).
  Runner (25%): starts after the 2R minute at breakeven (fill); stop checked on every later M1 minute
    (BUY Bid low, SELL Ask high); at each M5 close j>k (k = M5 bar of the 2R minute): p=j-3, if p>k and
    pivot(p,3) confirmed -> pending gate = extreme of bars max(k,p-4)..p-1; if close5[j] beyond gate ->
    stop = pivot -/+ 0.25*ATR5[j], never loosened; horizon = M5 bars i..i+575; exit at the stop price
    (gap-aware variant: at the minute open if it opened beyond the stop) or at the horizon close.

Usage:
  python -B scripts/research-r411-causal-v2-a5-dca-h1.py [--run DIR] [--export DIR] [--common DIR] [--boot N]
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import math
import sys
import time as _time
from bisect import bisect_left, bisect_right
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("r411route_a5", ROOT / "scripts" / "research-r411-causal-v2-route.py")
RT = importlib.util.module_from_spec(_spec)
sys.modules["r411route_a5"] = RT
_spec.loader.exec_module(RT)

YEARS = (2023, 2024, 2025, 2026)
DCA_W = 0.25
RUN_FRAC = 0.25
RUN_N, RUN_PRE, RUN_BUF, RUN_H = 3, 4, 0.25, 576
RG_WINDOW, RG_MIN = 20, 10


# ---------------------------------------------------------------- inputs
def load_cands(path: Path) -> list[dict]:
    out = []
    with open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            if not r["T"] or not r["atr_prev"]:
                continue
            g = lambda k: RT.pt(r[k]) if r[k] else None
            out.append({
                "sid": r["setup_id"], "tf": r["tf"], "side": 1 if r["side"] == "BUY" else -1, "side_s": r["side"],
                "B": float(r["B"]), "ready_at": g("ready_at"), "fresh_at": g("fresh_at"), "T": g("T"),
                "year": int(r["year"]), "i5t": g("m5_i_time"), "grade_cb": r["grade_cb"] == "1",
                "grade_pt": r["grade_pt"] == "1", "approach": r["approach"] == "1", "core_cb": r["core_cb"] == "1",
                "core_pt": r["core_pt"] == "1", "risk_scale": float(r["risk_scale"]) if r["risk_scale"] else None,
                "through": int(r["through"]), "through_known": g("through_known"), "atr_csv": float(r["atr_prev"]),
                "fill_csv": float(r["fill"]), "result_R": float(r["result_R"]), "exit_kind": r["exit_kind"],
                "t_2r": g("t_2r"), "t_exit": g("t_exit"), "mfe_R": float(r["mfe_R"]),
            })
    out.sort(key=lambda c: (c["T"], c["sid"]))
    return out


def load_h1_shapes(export: Path) -> list[dict]:
    out = []
    with open(export / "setups.csv", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            if r["tf"] != "H1":
                continue
            out.append({"sid": r["setup_id"], "side": 1 if r["side"] == "BUY" else -1, "state": r["state"],
                        "ready_at": RT.pt(r["ready_at"]), "fresh_at": RT.pt(r["fresh_at"]) if r["fresh_at"] else None,
                        "amb_at": RT.pt(r["ambiguous_at"]) if r["ambiguous_at"] else None,
                        "flag": r["order_flag"]})
    return out


# ---------------------------------------------------------------- risk governor at any time t
class RG:
    """State at t from kept core setups whose through is known (touch M5 bar closed) by t."""

    def __init__(self, kept: list[dict]):
        self.tk = [c["through_known"] for c in kept]
        self.th = [c["through"] for c in kept]
        assert all(a <= b for a, b in zip(self.tk, self.tk[1:]))

    def state(self, t: int):
        e = bisect_right(self.tk, t)
        w = self.th[max(0, e - RG_WINDOW):e]
        n = len(w)
        if n < RG_MIN:
            return 1.0, n, None
        rate = sum(w) / n
        return (1.0 if rate < 0.50 else 0.85 if rate < 0.60 else 0.70), n, rate


# ---------------------------------------------------------------- stats helpers
def maxdd(vals) -> float:
    e = p = m = 0.0
    for v in vals:
        e += v
        p = max(p, e)
        m = max(m, p - e)
    return m


def boot_ci(vals, n_boot: int, rng) -> tuple:
    v = np.asarray(vals, float)
    if len(v) < 2:
        return (float("nan"), float("nan"))
    idx = rng.integers(0, len(v), size=(n_boot, len(v)))
    means = v[idx].mean(axis=1)
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def mde(vals) -> float:
    """Minimum detectable mean difference at 80% power, 5% two-sided: 2.8 * sd / sqrt(n)."""
    v = np.asarray(vals, float)
    return float(2.8 * v.std(ddof=1) / np.sqrt(len(v))) if len(v) > 1 else float("nan")


def f3(x) -> str:
    return "n/a" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:+.3f}"


# ---------------------------------------------------------------- engine
class A5:
    def __init__(self, common: Path, export: Path, run: Path, log):
        t0 = _time.time()
        self.log = log
        self.m1 = RT.load_m1(common)
        self.m5 = RT.build_m5(self.m1)
        self.m5s = np.searchsorted(self.m1.t, self.m5.t)          # first M1 index of each M5 bar
        self.cands = load_cands(run / "candidates.csv")
        self.h1_shapes = load_h1_shapes(export)
        log(f"load: M1={self.m1.n} M5={self.m5.n} cands={len(self.cands)} H1 shapes={len(self.h1_shapes)} "
            f"({_time.time() - t0:.1f}s)")
        self.checks = Counter()
        m1, m5 = self.m1, self.m5
        for c in self.cands:                                      # full-precision fill/risk, M1/M5 indices
            c["m"] = int(np.searchsorted(m1.t, c["T"]))
            assert m1.t[c["m"]] == c["T"]
            c["i"] = int(np.searchsorted(m5.t, c["i5t"]))
            assert m5.t[c["i"]] == c["i5t"] and m5.t[c["i"]] <= c["T"] < m5.t[c["i"]] + 300
            c["fill"] = c["B"] + float(m1.sp[c["m"]]) if c["side"] > 0 else c["B"]
            c["risk"] = float(m5.atr[c["i"] - 1])
            assert abs(c["fill"] - c["fill_csv"]) < 6e-4 and abs(c["risk"] - c["atr_csv"]) < 1e-5, c["sid"]
            c["sl"] = c["fill"] - c["side"] * c["risk"]
            c["tp"] = c["fill"] + c["side"] * 2 * c["risk"]
            self.checks["fill_risk_recomputed"] += 1
        self.core = [c for c in self.cands if c["tf"] == "M15" and c["core_cb"]]
        self.core_pt = [c for c in self.cands if c["tf"] == "M15" and c["core_pt"]]
        self.rg = RG(self.core)
        self.rg_pt = RG(self.core_pt)
        for c in self.core:                                       # RG at T must equal the route's risk_scale
            assert self.rg.state(c["T"])[0] == c["risk_scale"], c["sid"]
            self.checks["rg_reproduced_at_T"] += 1
        for c in self.core_pt:
            c["scale_pt"] = self.rg_pt.state(c["T"])[0]
        self._recheck_outcomes()

    def _recheck_outcomes(self):
        """Re-run the route's outcome walker on core + M30 + H1 rows used here; must equal candidates.csv."""
        shim = type("S", (), {})()
        shim.m1 = self.m1
        for c in self.cands:
            if not (c["core_cb"] or c["core_pt"] or c["tf"] in ("M30", "H1")):
                continue
            o = RT.Route.outcome(shim, c["m"], c["side"], c["B"], max(c["risk"], 1e-9))
            assert abs(o["result_R"] - c["result_R"]) < 2e-6 and o["exit_kind"] == c["exit_kind"], c["sid"]
            assert int(self.m1.t[o["xk"]]) == c["t_exit"], c["sid"]
            self.checks["outcome_rechecked"] += 1

    # ------------------------------------------------------------ DCA
    def parent_minute_hit(self, c: dict, m2: int):
        """Could the parent's SL / TP be hit inside minute m2 (Bid for BUY, Ask for SELL)?"""
        m1 = self.m1
        if c["side"] > 0:
            return bool(m1.l[m2] <= c["sl"]), bool(m1.h[m2] >= c["tp"])
        a = m1.sp[m2]
        return bool(m1.h[m2] + a >= c["sl"]), bool(m1.l[m2] + a <= c["tp"])

    def dca(self, core: list[dict], rg: RG, W: int, grade_key="grade_cb", rg_at="add", price="fill",
            add_minute_rule=True, scale_key="risk_scale", first_only=False):
        pool = {s: [c for c in self.cands if c["tf"] == "M30" and c[grade_key] and c["approach"] and c["side"] == s]
                for s in (1, -1)}
        ptimes = {s: [c["T"] for c in pool[s]] for s in pool}
        res, reasons, used_by = [], Counter(), Counter()
        for c in core:
            lst, tl = pool[c["side"]], ptimes[c["side"]]
            a, b = bisect_right(tl, c["T"]), bisect_right(tl, c["T"] + W * 60)
            add, why = None, []
            for s in (lst[a:b][:1] if first_only else lst[a:b]):
                assert c["T"] < s["T"] <= c["T"] + W * 60
                m2 = s["m"]
                if c["t_exit"] < s["T"]:                        # exit minute closed before the add minute
                    why.append("DCA_PARENT_NOT_ALIVE")
                    continue
                t_rg = s["T"] if rg_at == "add" else c["T"]
                if rg.state(t_rg)[0] != 1.0:
                    why.append("DCA_RISK_STATE_BLOCK")
                    continue
                p1, p2 = (c["fill"], s["fill"]) if price == "fill" else (c["B"], s["B"])
                better = p2 < p1 if c["side"] > 0 else p2 > p1
                if not better:
                    why.append("DCA_NO_BETTER_PRICE")
                    continue
                if add_minute_rule:
                    sl_hit, tp_hit = self.parent_minute_hit(c, m2)
                    if sl_hit or tp_hit:
                        why.append("DCA_PARENT_AMBIG_SL_IN_ADD_MINUTE" if sl_hit else "DCA_PARENT_AMBIG_TP_IN_ADD_MINUTE")
                        continue
                add = s
                break
            reasons.update(why)
            if add is not None:
                used_by[add["sid"]] += 1
            sc = c[scale_key]
            r_add = add["result_R"] if add else 0.0
            res.append({"c": c, "add": add, "why": why, "n_win": b - a,
                        "base": c["result_R"], "base_sc": sc * c["result_R"],
                        "basket": c["result_R"] + DCA_W * r_add, "basket_sc": sc * c["result_R"] + DCA_W * r_add})
        shared = sum(1 for v in used_by.values() if v > 1)
        return res, reasons, shared

    # ------------------------------------------------------------ H1 events (known_at per reading)
    def h1_events(self) -> dict:
        m5 = self.m5
        ev = {}
        live = [s for s in self.h1_shapes if s["flag"] == "0" and s["state"] != "USED_BEFORE_KNOWN"]
        ev["a"] = [(s["ready_at"], s["side"], s["sid"]) for s in live
                   if not (s["state"] == "AMBIGUOUS" and s["amb_at"] is not None and s["amb_at"] <= s["ready_at"])]
        ev["f"] = [(s["fresh_at"], s["side"], s["sid"]) for s in live if s["fresh_at"] is not None
                   and not (s["state"] == "AMBIGUOUS" and s["amb_at"] is not None and s["amb_at"] <= s["fresh_at"])]
        h1 = [c for c in self.cands if c["tf"] == "H1"]
        ev["aU"] = [(c["ready_at"], c["side"], c["sid"]) for c in h1]
        ev["t"] = [(c["T"] + 60, c["side"], c["sid"]) for c in h1 if c["grade_cb"]]
        trig = {}
        for c in h1:
            i, side = c["i"], c["side"]
            ref = m5.h[i] if side > 0 else m5.l[i]
            for j in range(i + 1, min(m5.n, i + 4)):
                if (m5.c[j] > ref) if side > 0 else (m5.c[j] < ref):
                    trig[c["sid"]] = int(m5.t[j]) + 300           # known at the close of trigger bar j
                    break
        self.h1_trig = trig
        ev["b"] = [(trig[c["sid"]], c["side"], c["sid"]) for c in h1 if c["grade_cb"] and c["sid"] in trig]
        ev["bA"] = [(trig[c["sid"]], c["side"], c["sid"]) for c in h1 if c["sid"] in trig]
        for k in ev:
            ev[k].sort()
        return ev

    def h1_gate(self, trades: list[dict], events: list, rg: RG, rg_mode: str, scale_key="risk_scale"):
        """Return {sid: (gated, first_known, n_events_in_window, n_ties_at_t2r)}."""
        by_side = {s: [e for e in events if e[1] == s] for s in (1, -1)}
        kt = {s: [e[0] for e in by_side[s]] for s in by_side}
        out = {}
        for c in trades:
            lst, tl = by_side[c["side"]], kt[c["side"]]
            a, b = bisect_right(tl, c["T"]), bisect_left(tl, c["t_2r"])
            ties = bisect_right(tl, c["t_2r"]) - b
            win = lst[a:b]
            for e in win:
                assert c["T"] < e[0] < c["t_2r"]
            if rg_mode == "none":
                ok = [e for e in win]
            elif rg_mode == "known":
                ok = [e for e in win if rg.state(e[0])[0] == 1.0]
            else:                                                   # "entry": old research reading
                ok = win if c[scale_key] == 1.0 else []
            out[c["sid"]] = (bool(ok), ok[0][0] if ok else None, len(win), ties, [e[2] for e in ok])
        return out

    # ------------------------------------------------------------ runner
    def pivot(self, p: int, side: int) -> bool:
        m5, n = self.m5, RUN_N
        if p - n < 0 or p + n >= m5.n:
            return False
        if side > 0:
            v = m5.l[p]
            return bool(np.all(v < m5.l[p - n:p]) and np.all(v <= m5.l[p + 1:p + n + 1]))
        v = m5.h[p]
        return bool(np.all(v > m5.h[p - n:p]) and np.all(v >= m5.h[p + 1:p + n + 1]))

    def runner(self, c: dict):
        m1, m5, s5 = self.m1, self.m5, self.m5s
        side, fill, risk, i = c["side"], c["fill"], c["risk"], c["i"]
        q2 = int(np.searchsorted(m1.t, c["t_2r"]))
        assert m1.t[q2] == c["t_2r"]
        k = int(np.searchsorted(m5.t, c["t_2r"] - c["t_2r"] % 300))
        end5 = min(m5.n, i + RUN_H)
        truncated = i + RUN_H > m5.n
        stop, pending, updates, peak = fill, None, 0, 2.0
        for j in range(k, end5):
            lo_m = q2 + 1 if j == k else int(s5[j])
            hi_m = int(s5[j + 1]) if j + 1 < m5.n else m1.n
            if hi_m > lo_m:
                sp = m1.sp[lo_m:hi_m]
                if side > 0:
                    hit = m1.l[lo_m:hi_m] <= stop
                    fav = (m1.h[lo_m:hi_m] - fill) / risk
                else:
                    hit = m1.h[lo_m:hi_m] + sp >= stop
                    fav = (fill - (m1.l[lo_m:hi_m] + sp)) / risk
                if hit.any():
                    q = lo_m + int(np.argmax(hit))
                    if q > lo_m:
                        peak = max(peak, float(fav[:q - lo_m].max()))
                    r_stop = side * (stop - fill) / risk
                    op = m1.o[q] + (m1.sp[q] if side < 0 else 0.0)
                    gap_px = min(stop, op) if side > 0 else max(stop, op)
                    return {"R": r_stop, "R_gap": side * (gap_px - fill) / risk, "peak": peak, "updates": updates,
                            "exit": int(m1.t[q]), "kind": "STOP", "trunc": False}
                peak = max(peak, float(fav.max()))
            if j > k:                                            # structure update at the close of M5 bar j
                p = j - RUN_N
                if p > k and self.pivot(p, side):
                    a0 = max(k, p - RUN_PRE)
                    gate = float(m5.h[a0:p].max()) if side > 0 else float(m5.l[a0:p].min())
                    pending = (p, gate)
                if pending is not None:
                    p0, gate = pending
                    if (m5.c[j] > gate) if side > 0 else (m5.c[j] < gate):
                        raw = m5.l[p0] - RUN_BUF * m5.atr[j] if side > 0 else m5.h[p0] + RUN_BUF * m5.atr[j]
                        new = max(stop, raw) if side > 0 else min(stop, raw)
                        if new != stop:
                            stop = float(new)
                            updates += 1
                        pending = None
        last = (int(s5[end5]) if end5 < m5.n else m1.n) - 1
        px = m1.c[last] + (m1.sp[last] if side < 0 else 0.0)
        r = side * (px - fill) / risk
        return {"R": r, "R_gap": r, "peak": peak, "updates": updates, "exit": int(m1.t[last]), "kind": "HORIZON",
                "trunc": truncated}

    def runner_ref(self, c: dict) -> float:
        """Second, minute-driven implementation (M5 closes detected from the M1 bucket change)."""
        m1, m5 = self.m1, self.m5
        side, fill, risk, i = c["side"], c["fill"], c["risk"], c["i"]
        q = int(np.searchsorted(m1.t, c["t_2r"]))
        k = int(np.searchsorted(m5.t, m1.t[q] - m1.t[q] % 300))
        last_bar = min(m5.n, i + RUN_H) - 1
        stop, pending = fill, None
        q += 1
        while q < m1.n:
            t = int(m1.t[q])
            j = int(np.searchsorted(m5.t, t - t % 300))
            if j > last_bar:
                break
            if (m1.l[q] <= stop) if side > 0 else (m1.h[q] + m1.sp[q] >= stop):
                return side * (stop - fill) / risk
            closes = q + 1 >= m1.n or (int(m1.t[q + 1]) - int(m1.t[q + 1]) % 300) != t - t % 300
            if closes and j > k:
                p = j - 3
                if p > k and p - 3 >= 0 and p + 3 < m5.n:
                    if side > 0:
                        isp = all(m5.l[p] < m5.l[z] for z in range(p - 3, p)) and all(m5.l[p] <= m5.l[z] for z in range(p + 1, p + 4))
                    else:
                        isp = all(m5.h[p] > m5.h[z] for z in range(p - 3, p)) and all(m5.h[p] >= m5.h[z] for z in range(p + 1, p + 4))
                    if isp:
                        zs = range(max(k, p - 4), p)
                        pending = (p, max(m5.h[z] for z in zs) if side > 0 else min(m5.l[z] for z in zs))
                if pending and ((m5.c[j] > pending[1]) if side > 0 else (m5.c[j] < pending[1])):
                    raw = m5.l[pending[0]] - 0.25 * m5.atr[j] if side > 0 else m5.h[pending[0]] + 0.25 * m5.atr[j]
                    stop = max(stop, raw) if side > 0 else min(stop, raw)
                    pending = None
            q += 1
        q -= 1
        px = m1.c[q] + (m1.sp[q] if side < 0 else 0.0)
        return side * (px - fill) / risk


# ---------------------------------------------------------------- report
def year_rows(items, key_y=lambda r: r["c"]["year"]):
    return {y: [r for r in items if key_y(r) == y] for y in YEARS}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run", type=Path, default=RT.DEFAULT_OUT)
    ap.add_argument("--export", type=Path, default=RT.DEFAULT_EXPORT)
    ap.add_argument("--common", type=Path, default=RT.COMMON)
    ap.add_argument("--boot", type=int, default=10000)
    ap.add_argument("--seed", type=int, default=411)
    a = ap.parse_args(argv)
    t_start = _time.time()
    out_md = a.run / "A5-dca-h1.md"
    logs: list[str] = []

    def log(msg):
        print(msg, flush=True)
        logs.append(msg)

    rng = np.random.default_rng(a.seed)
    E = A5(a.common, a.export, a.run, log)
    core = E.core
    L: list[str] = []
    L.append("# R411 causal-v2 A5 - causal DCA and H1 swing gate")
    L.append("")
    L.append(f"Generated by `python -B scripts/research-r411-causal-v2-a5-dca-h1.py` from `{a.run / 'candidates.csv'}` "
             f"+ `{a.export / 'setups.csv'}` + M1 bars. Research benchmark only (fill at B, SL 1 ATR5[i-1], TP 2R, "
             f"240-min timeout). All years: 2023-2026 (2026 = Jan..Sep).")
    L.append("")
    L.append("<!-- FINDINGS -->")
    L.append("")

    # ============================================================ DCA
    L.append("## 1. DCA (SPEC 13/33): M15 core + first valid M30 candidate, +0.25 risk")
    L.append("")
    L.append("Add rule: M30 candidate with grade_cb=1 and standard approach, same side, T1 < T2 <= T1+W; checks in order: "
             "parent alive (exit minute not closed by T2) -> risk governor NORMAL at T2 -> better fill -> parent SL/TP "
             "not possible inside the add minute. Add leg R = the M30 candidate's own benchmark (own ATR5 stop, 2R, 240 min).")
    L.append("")
    variants = [
        ("W=30 min", dict(W=30)),
        ("W=60 min (MAIN)", dict(W=60)),
        ("W=120 min", dict(W=120)),
        ("W=60, risk state at T1 (old reading)", dict(W=60, rg_at="entry")),
        ("W=60, no add-minute SL/TP rule", dict(W=60, add_minute_rule=False)),
        ("W=60, better price by B (not fill)", dict(W=60, price="B")),
        ("W=60, only the first M30 candidate in the window", dict(W=60, first_only=True)),
    ]
    dca_main = None
    L.append("### 1.1 Counts and effect per year (CB core, risk-scaled base; add leg weight 0.25, unscaled)")
    L.append("")
    L.append("| Variant | Year | core n | adds | add % | add-leg avg R | add-leg TP % | core avgR (scaled) | basket avgR | delta/trade | sum delta R | DD core -> basket |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    all_pairs_rows = []
    for name, kw in variants:
        res, reasons, shared = E.dca(core, E.rg, **kw)
        if name.startswith("W=60 min (MAIN)"):
            dca_main = (res, reasons, shared)
        for y in YEARS + ("ALL",):
            rr = [r for r in res if y == "ALL" or r["c"]["year"] == y]
            ad = [r for r in rr if r["add"]]
            ar = [r["add"]["result_R"] for r in ad]
            b0 = [r["base_sc"] for r in rr]
            b1 = [r["basket_sc"] for r in rr]
            L.append(f"| {name} | {y} | {len(rr)} | {len(ad)} | {100 * len(ad) / len(rr):.1f} | "
                     f"{f3(np.mean(ar)) if ar else 'n/a'} | {100 * np.mean([x['add']['exit_kind'] == 'TP' for x in ad]):.0f} | "
                     f"{np.mean(b0):+.3f} | {np.mean(b1):+.3f} | {np.mean(b1) - np.mean(b0):+.4f} | "
                     f"{DCA_W * sum(ar):+.2f} | {maxdd(b0):.1f} -> {maxdd(b1):.1f} |"
                     if ad else
                     f"| {name} | {y} | {len(rr)} | 0 | 0.0 | n/a | n/a | {np.mean(b0):+.3f} | {np.mean(b1):+.3f} | +0.0000 | +0.00 | {maxdd(b0):.1f} -> {maxdd(b1):.1f} |")
        L.append(f"| {name} | refusals | " + ", ".join(f"{k}={v}" for k, v in sorted(reasons.items())) +
                 f"; M30 candidates attached to 2 baskets: {shared} | | | | | | | | | |")
        for r in res:
            if r["add"]:
                all_pairs_rows.append((name, r))
    L.append("")
    # PT variant
    res_pt, reasons_pt, _ = E.dca(E.core_pt, E.rg_pt, 60, grade_key="grade_pt", scale_key="scale_pt")
    L.append("PT variant (core_pt, M30 grade_pt, risk governor rebuilt on core_pt), W=60: " + "; ".join(
        f"{y}: adds {sum(1 for r in res_pt if r['c']['year'] == y and r['add'])}/{sum(1 for r in res_pt if r['c']['year'] == y)}"
        f" add avg R {f3(np.mean([r['add']['result_R'] for r in res_pt if r['c']['year'] == y and r['add']]) if any(r['add'] for r in res_pt if r['c']['year'] == y) else None)}"
        for y in YEARS) + f"; refusals {dict(reasons_pt)}.")
    L.append("")

    res, reasons, shared = dca_main
    ad = [r for r in res if r["add"]]
    ar = [r["add"]["result_R"] for r in ad]
    L.append("### 1.2 Sample-size view, MAIN (W=60)")
    L.append("")
    if ar:
        lo, hi = boot_ci(ar, a.boot, rng)
        L.append(f"- add legs n={len(ar)}, mean {np.mean(ar):+.3f}R, sd {np.std(ar, ddof=1) if len(ar) > 1 else float('nan'):.3f}, "
                 f"bootstrap 95% CI of the mean [{lo:+.3f}, {hi:+.3f}], minimum detectable effect (80% power) {mde(ar):.2f}R.")
        d = [r["basket_sc"] - r["base_sc"] for r in res]
        L.append(f"- basket delta over all {len(res)} core trades: total {sum(d):+.2f}R = {np.mean(d):+.4f}R/trade.")
    # benchmarks for context
    m30_all = [c for c in E.cands if c["tf"] == "M30" and c["grade_cb"] and c["approach"]]
    L.append(f"- context: every M30 candidate with grade_cb + standard approach (no burst/roadblock/dedup), n={len(m30_all)}, "
             f"avg R {np.mean([c['result_R'] for c in m30_all]):+.3f}; per year " +
             ", ".join(f"{y} {np.mean([c['result_R'] for c in m30_all if c['year'] == y]):+.3f} (n={sum(c['year'] == y for c in m30_all)})" for y in YEARS) + ".")
    wins = [r for r in res if r["n_win"] > 0]
    L.append(f"- core trades with >=1 same-side graded M30 candidate in the 60-min window: {len(wins)}/{len(res)}; "
             f"first leg result when an add happened: avg {np.mean([r['c']['result_R'] for r in ad]):+.3f}R (n={len(ad)}); "
             f"same B as the M15 leg (|dB|<0.01): {sum(abs(r['add']['B'] - r['c']['B']) < 0.01 for r in ad)}." if ad else "")
    life = np.array([(c["t_exit"] - c["T"]) / 60 for c in core])
    L.append(f"- why the window hardly matters: core first-leg life (T1 -> exit minute) median {np.median(life):.0f} min "
             f"(SL exits median {np.median([(c['t_exit'] - c['T']) / 60 for c in core if c['exit_kind'] == 'SL']):.0f} min, "
             f"TP median {np.median([(c['t_exit'] - c['T']) / 60 for c in core if c['exit_kind'] == 'TP']):.0f} min); "
             f"closed within 30/60/120 min: {100 * np.mean(life <= 30):.0f}% / {100 * np.mean(life <= 60):.0f}% / {100 * np.mean(life <= 120):.0f}%.")
    pairs = []
    for c in core:
        for s in m30_all:
            if s["side"] == c["side"] and c["T"] < s["T"] <= c["T"] + 3600:
                beyond = (s["B"] <= c["sl"]) if c["side"] > 0 else (s["B"] + float(E.m1.sp[s["m"]]) >= c["sl"])
                pairs.append((c, s, c["side"] * (c["fill"] - s["fill"]) / c["risk"], c["t_exit"] >= s["T"],
                              E.parent_minute_hit(c, s["m"])[0], beyond))
    dead = [x for x in pairs if not x[3]]
    alive = [x for x in pairs if x[3]]
    amb = [x for x in alive if x[4]]
    L.append(f"- all (core, graded M30) same-side pairs within 60 min: {len(pairs)} on {len({x[0]['sid'] for x in pairs})} core trades. "
             f"Parent already closed at T2: {len(dead)} (parent exit SL {sum(x[0]['exit_kind'] == 'SL' for x in dead)}, "
             f"TP {sum(x[0]['exit_kind'] == 'TP' for x in dead)}); their M30 fill is a median {np.median([x[2] for x in dead]):.2f}R "
             f"better and {100 * np.mean([x[5] for x in dead]):.0f}% lie beyond the parent SL. Parent alive before the add minute: "
             f"{len(alive)} (median {np.median([x[2] for x in alive]):.2f}R better); of these {len(amb)} have the parent SL reachable "
             f"inside the add minute ({sum(x[5] for x in amb)} with B2 beyond SL1 = parent certainly stopped before the add).")
    agree = sum(1 for r in ad if (r["c"]["result_R"] > 0) == (r["add"]["result_R"] > 0))
    L.append(f"- MAIN adds: add-leg sign equals first-leg sign in {agree}/{len(ad)} baskets "
             f"(both +2R: {sum(1 for r in ad if r['c']['result_R'] > 0 and r['add']['result_R'] > 0)}, both -1R: "
             f"{sum(1 for r in ad if r['c']['result_R'] < 0 and r['add']['result_R'] < 0)}); median gap T2-T1 "
             f"{np.median([(r['add']['T'] - r['c']['T']) / 60 for r in ad]):.0f} min.")
    L.append("")
    L.append("### 1.3 Every MAIN add (W=60)")
    L.append("")
    L.append("| M15 T1 | side | fill1 | R1 | scale1 | M30 T2 | min after | fill2 | better by | R2 (add) | RG at T2 (n, rate) |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for r in ad:
        c, s = r["c"], r["add"]
        st = E.rg.state(s["T"])
        L.append(f"| {RT.ft(c['T'])} | {c['side_s']} | {c['fill']:.3f} | {c['result_R']:+.2f} | {c['risk_scale']:.2f} | "
                 f"{RT.ft(s['T'])} | {(s['T'] - c['T']) // 60} | {s['fill']:.3f} | {c['side'] * (c['fill'] - s['fill']) / c['risk']:.2f}R | "
                 f"{s['result_R']:+.2f} | {st[1]}, {'-' if st[2] is None else f'{st[2]:.2f}'} |")
    L.append("")

    # ============================================================ H1 gate
    ev = E.h1_events()
    tp = [c for c in core if c["exit_kind"] == "TP"]
    for c in tp:
        assert c["t_2r"] == c["t_exit"] and c["t_2r"] > c["T"]
    t_run = _time.time()
    run = {c["sid"]: E.runner(c) for c in tp}
    ref_bad = [c["sid"] for c in tp if abs(E.runner_ref(c) - run[c["sid"]]["R"]) > 1e-9]
    log(f"runner on {len(tp)} TP trades ({_time.time() - t_run:.1f}s); reference mismatches: {len(ref_bad)}")
    assert not ref_bad, ref_bad[:5]

    L.append("## 2. H1 scalp->swing gate (SPEC 14/34) + 25% M5 runner (SPEC 34.1)")
    L.append("")
    L.append(f"M15 CB core trades that reached 2R (TP within 240 min): {len(tp)} of {len(core)} "
             "(" + ", ".join(f"{y}: {sum(c['year'] == y for c in tp)}/{sum(c['year'] == y for c in core)}" for y in YEARS) + ").")
    L.append("Gate: H1 setup of the same side with T1 < known_at < t_2r (strict; t_2r = open of the 2R minute). "
             "Risk governor NORMAL at known_at (SPEC 34 `on_new_h1_setup`) unless stated.")
    L.append("")
    readings = [("a", "ready_at, all H1 shapes live at ready_at (setups.csv)"),
                ("aU", "ready_at, only H1 setups touched later (USED) - selection uses the future, leak check only"),
                ("f", "fresh_at (A broken), all live H1 setups"),
                ("t", "H1 graded candidate, touch minute closed (T_h1+60)"),
                ("b", "H1 graded candidate, M5 entry trigger close (old research hypothesis, causal)"),
                ("bA", "any H1 candidate (ungraded), M5 entry trigger close")]
    L.append(f"H1 event pools: " + ", ".join(f"{k}={len(ev[k])}" for k, _ in readings) +
             f" (H1 candidates={sum(c['tf'] == 'H1' for c in E.cands)}, graded={sum(c['tf'] == 'H1' and c['grade_cb'] for c in E.cands)}, "
             f"with trigger={len(E.h1_trig)}).")
    L.append("")
    L.append("### 2.1 Gated counts per year (TP trades only)")
    L.append("")
    L.append("| Reading | known_at | RG rule | 2023 | 2024 | 2025 | 2026 | ALL | ties known_at==t_2r |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    gates = {}
    for key, desc in readings:
        for mode in ("none", "known", "entry"):
            g = E.h1_gate(tp, ev[key], E.rg, mode)
            gates[(key, mode)] = g
            ties = sum(1 for c in tp if g[c["sid"]][3] > 0)
            L.append(f"| {key} | {desc} | {mode} | " + " | ".join(
                str(sum(1 for c in tp if c["year"] == y and g[c["sid"]][0])) for y in YEARS) +
                f" | {sum(1 for c in tp if g[c['sid']][0])} | {ties} |")
    L.append("")

    # runner effect
    L.append("### 2.2 What the 25% runner adds (RG NORMAL at known_at)")
    L.append("")
    L.append("System value of a gated trade = scale1 x (0.75 x 2 + 0.25 x runner R); others unchanged. "
             "Runner R: stop at breakeven after the 2R minute, trails confirmed M5 pivots, 576-bar horizon.")
    L.append("")
    L.append("| Reading | Year | gated n | runner avg R | runner median | min / max | delta sum R | core avgR (scaled) | with runner | DD core -> with |")
    L.append("|---|---|---|---|---|---|---|---|---|---|")
    sys_main = None
    for key, _ in readings:
        g = gates[(key, "known")]
        for y in YEARS + ("ALL",):
            cc = [c for c in core if y == "ALL" or c["year"] == y]
            base = [c["risk_scale"] * c["result_R"] for c in cc]
            withr, rs, dsum = [], [], 0.0
            for c in cc:
                v = c["risk_scale"] * c["result_R"]
                if c["exit_kind"] == "TP" and g[c["sid"]][0]:
                    rr = run[c["sid"]]["R"]
                    rs.append(rr)
                    nv = c["risk_scale"] * ((1 - RUN_FRAC) * 2.0 + RUN_FRAC * rr)
                    dsum += nv - v
                    v = nv
                withr.append(v)
            if key == "b" and y == "ALL":
                sys_main = withr
            L.append(f"| {key} | {y} | {len(rs)} | {f3(np.mean(rs)) if rs else 'n/a'} | {f3(float(np.median(rs))) if rs else 'n/a'} | "
                     f"{(f'{min(rs):.2f} / {max(rs):.2f}') if rs else 'n/a'} | {dsum:+.2f} | {np.mean(base):+.3f} | {np.mean(withr):+.3f} | "
                     f"{maxdd(base):.1f} -> {maxdd(withr):.1f} |")
    L.append("")

    # control: runner on all TP trades
    allr = [run[c["sid"]]["R"] for c in tp]
    allg = [run[c["sid"]]["R_gap"] for c in tp]
    L.append("### 2.3 Control: the same runner on every TP trade (does the H1 gate select better runners?)")
    L.append("")
    L.append("Permutation p = share of 100k random same-size subsets of the 278 TP runners with mean >= the gated mean "
             "(one-sided); binomial p = P(at least k of n runners > 2R | base rate of all TP trades). Not corrected "
             "for the 6 readings x 3 RG rules tried here.")
    L.append("")
    L.append("| Group | n | runner avg R | median | share > 2R | bootstrap 95% CI of mean | MDE (80%) | test vs all TP |")
    L.append("|---|---|---|---|---|---|---|---|")

    allv = np.array(allr)
    p0 = float(np.mean(allv > 2))

    def ctl(label, vals, test=False):
        if not vals:
            L.append(f"| {label} | 0 | n/a | n/a | n/a | n/a | n/a | |")
            return
        lo, hi = boot_ci(vals, a.boot, rng)
        extra = ""
        if test:
            n, kk = len(vals), int(np.sum(np.array(vals) > 2))
            sims = np.array([rng.choice(allv, n, replace=False).mean() for _ in range(100000)])
            pb = sum(math.comb(n, x) * p0 ** x * (1 - p0) ** (n - x) for x in range(kk, n + 1))
            extra = f"perm p {np.mean(sims >= np.mean(vals)):.3f}; binom p {pb:.4f}"
        L.append(f"| {label} | {len(vals)} | {np.mean(vals):+.3f} | {np.median(vals):+.3f} | {100 * np.mean(np.array(vals) > 2):.0f}% | "
                 f"[{lo:+.3f}, {hi:+.3f}] | {mde(vals):.2f} | {extra} |")

    ctl("all TP trades", allr)
    for y in YEARS:
        ctl(f"all TP trades {y}", [run[c["sid"]]["R"] for c in tp if c["year"] == y])
    for key in ("a", "f", "t", "b", "bA"):
        g = gates[(key, "known")]
        ctl(f"gated by {key}", [run[c["sid"]]["R"] for c in tp if g[c["sid"]][0]], test=True)
        ctl(f"not gated by {key}", [run[c["sid"]]["R"] for c in tp if not g[c["sid"]][0]])
    # co-location control: a same-side graded H1 candidate touched within 5 min of T1 (no trigger / timing condition)
    h1g = [c for c in E.cands if c["tf"] == "H1" and c["grade_cb"]]
    coloc = {c["sid"] for c in tp if any(h["side"] == c["side"] and abs(h["T"] - c["T"]) <= 300 for h in h1g)}
    ctl("co-located graded H1 touch (|T_h1-T1|<=5 min)", [run[c["sid"]]["R"] for c in tp if c["sid"] in coloc], test=True)
    ctl("co-located, not gated by b", [run[c["sid"]]["R"] for c in tp if c["sid"] in coloc
                                        and not gates[("b", "known")][c["sid"]][0]], test=True)
    coloc_all = [c for c in core if any(h["side"] == c["side"] and abs(h["T"] - c["T"]) <= 300 for h in h1g)]
    L.append("")
    L.append(f"Scalp benchmark of ALL core trades with a co-located graded H1 touch (descriptive, not a gate): n={len(coloc_all)}, "
             f"avg R {np.mean([c['result_R'] for c in coloc_all]):+.3f}, TP {100 * np.mean([c['exit_kind'] == 'TP' for c in coloc_all]):.0f}% "
             f"(all core: {np.mean([c['result_R'] for c in core]):+.3f}, TP {100 * np.mean([c['exit_kind'] == 'TP' for c in core]):.0f}%).")
    L.append("")
    L.append(f"Gap-aware exits (stop hit on a minute that opened beyond the stop fills at that open): all-TP runner avg "
             f"{np.mean(allg):+.3f}R vs {np.mean(allr):+.3f}R; trades affected {sum(1 for x, y in zip(allg, allr) if abs(x - y) > 1e-9)}. "
             f"Runner exits: STOP {sum(run[c['sid']]['kind'] == 'STOP' for c in tp)}, HORIZON {sum(run[c['sid']]['kind'] == 'HORIZON' for c in tp)} "
             f"(truncated by data end {sum(run[c['sid']]['trunc'] for c in tp)}); stop raised at least once: "
             f"{sum(run[c['sid']]['updates'] > 0 for c in tp)}/{len(tp)}; runners exiting exactly at breakeven (0R): "
             f"{sum(abs(run[c['sid']]['R']) < 1e-9 for c in tp)}.")
    L.append("")
    L.append("Break-even for a 25% runner: it adds value only when runner R > 2.0 (it gives up 0.25 x 2R of the scalp).")
    L.append("")

    # gated trade list for b (MAIN reading) and a
    for key in ("b", "a"):
        g = gates[(key, "known")]
        gl = [c for c in tp if g[c["sid"]][0]]
        L.append(f"### 2.4{'a' if key == 'b' else 'b'} Gated trades, reading {key} (RG NORMAL at known_at)")
        L.append("")
        L.append("| M15 T1 | side | t_2r | first H1 known_at | H1 in window | scale1 | runner R | peak R | stop raises | runner exit |")
        L.append("|---|---|---|---|---|---|---|---|---|---|")
        for c in gl:
            z = run[c["sid"]]
            L.append(f"| {RT.ft(c['T'])} | {c['side_s']} | {RT.ft(c['t_2r'])} | {RT.ft(g[c['sid']][1])} | {g[c['sid']][2]} | "
                     f"{c['risk_scale']:.2f} | {z['R']:+.2f} | {z['peak']:.2f} | {z['updates']} | {z['kind']} {RT.ft(z['exit'])} |")
        L.append("")

    # co-location of the gating H1 setup with the M15 entry
    h1c = {c["sid"]: c for c in E.cands if c["tf"] == "H1"}
    shp = {s["sid"]: s for s in E.h1_shapes}
    L.append("### 2.5 What the gating H1 setups are (co-location with the M15 entry)")
    L.append("")
    L.append("For each gated trade, the first qualifying H1 setup: H1 shape ready before T1? H1 touch minute - T1 "
             "('-' = not touched before the 2R minute); |B_h1 - B_M15| in M15 risk units.")
    L.append("")
    L.append("| Reading (RG at known) | gated | H1 shape ready before T1 | H1 touch within 5 min of T1 | median dB (R) | list (T1: touch-T1 min, dB R) |")
    L.append("|---|---|---|---|---|---|")
    for key in ("a", "f", "t", "b", "bA"):
        g = gates[(key, "known")]
        items = []
        for c in tp:
            if not g[c["sid"]][0]:
                continue
            sid = g[c["sid"]][4][0]
            h = h1c.get(sid)
            rdy = (h or shp[sid])["ready_at"]
            if h is not None and h["T"] < c["t_2r"]:
                items.append((c, rdy < c["T"], (h["T"] - c["T"]) / 60, abs(h["B"] - c["B"]) / c["risk"]))
            elif h is not None:                                     # touched only after the 2R minute
                items.append((c, rdy < c["T"], None, abs(h["B"] - c["B"]) / c["risk"]))
            else:
                items.append((c, rdy < c["T"], None, None))
        if not items:
            L.append(f"| {key} | 0 | | | | |")
            continue
        near = [x for x in items if x[2] is not None and abs(x[2]) <= 5]
        dbs = [x[3] for x in items if x[3] is not None]
        L.append(f"| {key} | {len(items)} | {sum(x[1] for x in items)} | {len(near)} | "
                 f"{(f'{np.median(dbs):.2f}') if dbs else 'n/a (not touched)'} | " +
                 ", ".join(f"{RT.ft(x[0]['T'])[:16]}: {'-' if x[2] is None else f'{x[2]:+.0f}'}, "
                           f"{'-' if x[3] is None else f'{x[3]:.2f}'}" for x in items) + " |")
    L.append("")

    # ============================================================ combined stack
    L.append("## 3. Combined stack per year (core scaled + DCA W=60 MAIN + H1 runner reading b, RG at known_at)")
    L.append("")
    L.append("| Year | n | core avgR (scaled) | + DCA | + DCA + H1 runner | DD core | DD stack | adds | runners |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    g = gates[("b", "known")]
    dmap = {r["c"]["sid"]: r for r in res}
    for y in YEARS + ("ALL",):
        cc = [c for c in core if y == "ALL" or c["year"] == y]
        base = [c["risk_scale"] * c["result_R"] for c in cc]
        dca_v = [dmap[c["sid"]]["basket_sc"] for c in cc]
        stack = []
        nrun = 0
        for c in cc:
            v = dmap[c["sid"]]["basket_sc"]
            if c["exit_kind"] == "TP" and g[c["sid"]][0]:
                v += c["risk_scale"] * RUN_FRAC * (run[c["sid"]]["R"] - 2.0)
                nrun += 1
            stack.append(v)
        L.append(f"| {y} | {len(cc)} | {np.mean(base):+.3f} | {np.mean(dca_v):+.3f} | {np.mean(stack):+.3f} | {maxdd(base):.1f} | "
                 f"{maxdd(stack):.1f} | {sum(1 for c in cc if dmap[c['sid']]['add'])} | {nrun} |")
    L.append("")
    L.append("## 4. Checks run")
    L.append("")
    L.append(f"- {dict(E.checks)}")
    L.append("- fill and ATR5[i-1] recomputed from M1/M5 at full precision and matched candidates.csv (fill < 6e-4, ATR < 1e-5).")
    L.append("- risk governor state recomputed at every core T equals candidates.csv risk_scale (all core trades).")
    L.append("- the route's outcome walker re-run on core/M30/H1 rows reproduces result_R, exit_kind, t_exit.")
    L.append(f"- runner: second minute-driven implementation matches on all {len(tp)} TP trades (|diff| <= 1e-9).")
    L.append("- every DCA add satisfies T1 < T2 <= T1+W; every gated H1 event satisfies T1 < known_at < t_2r (asserted).")
    L.append(f"- runtime {_time.time() - t_start:.1f}s")
    L.append("")
    # per-trade CSVs
    with open(a.run / "A5_dca_adds.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["variant", "m15_setup_id", "T1", "side", "fill1", "R1", "scale1", "m30_setup_id", "T2", "fill2", "R2"])
        for name, r in all_pairs_rows:
            c, s = r["c"], r["add"]
            w.writerow([name, c["sid"], RT.ft(c["T"]), c["side_s"], f"{c['fill']:.3f}", f"{c['result_R']:.6f}", c["risk_scale"],
                        s["sid"], RT.ft(s["T"]), f"{s['fill']:.3f}", f"{s['result_R']:.6f}"])
    with open(a.run / "A5_h1_gate.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";")
        keys = [k for k, _ in readings]
        w.writerow(["m15_setup_id", "T1", "side", "t_2r", "scale1", "runner_R", "runner_R_gap", "peak_R", "updates", "runner_exit"]
                   + [f"gate_{k}_{m}" for k in keys for m in ("none", "known", "entry")])
        for c in tp:
            z = run[c["sid"]]
            w.writerow([c["sid"], RT.ft(c["T"]), c["side_s"], RT.ft(c["t_2r"]), c["risk_scale"], f"{z['R']:.6f}", f"{z['R_gap']:.6f}",
                        f"{z['peak']:.4f}", z["updates"], RT.ft(z["exit"])]
                       + [int(gates[(k, m)][c["sid"]][0]) for k in keys for m in ("none", "known", "entry")])
    text = "\n".join(L) + "\n"
    if out_md.exists():
        old = out_md.read_text(encoding="utf-8")
        if "<!-- FINDINGS -->" in old and "<!-- /FINDINGS -->" in old:     # keep a hand-written findings block
            blk = old[old.index("<!-- FINDINGS -->"):old.index("<!-- /FINDINGS -->") + len("<!-- /FINDINGS -->")]
            text = text.replace("<!-- FINDINGS -->", blk, 1)
    out_md.write_text(text, encoding="utf-8")
    log(f"written {out_md} ({_time.time() - t_start:.1f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
