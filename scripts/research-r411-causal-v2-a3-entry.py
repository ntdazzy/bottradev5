#!/usr/bin/env python3
"""R411 causal-v2 A3-entry: entry analysis of M15 candidates (research only, never sends orders).

Reuses the causal-v2 route engine (scripts/research-r411-causal-v2-route.py, imported read-only) to rebuild the
candidates exactly as run1, cross-checks them against run1/candidates.csv, then tabulates the outcome benchmark
(fill at B, SL 1 ATR5[i-1], TP 2R, timeout 240 min) per year by:
  gates (approach, burst, roadblock distance and TF), side, session/hour/weekday, timing (ready->touch,
  break A->touch), touch number, geometry (|A-B|, p1-p2), the research-only setup columns pre_break2_touch_bar and
  p2_exceeded_bar, post-entry facts of the touch M5 bar (through, penetration: known only at the M5 close, reported
  as descriptors, never as filters), AMBIGUOUS setups (counts, kind of move, hypothetical outcomes that bound the
  exclusion bias) and M15 vs M30 vs H1 grades.

A small M1 state machine re-implements SPEC 43.8/43.12 (detector DrillSubs/ProcessBar logic at M1 level) to
(a) validate against setups.csv states, (b) find the break-A minute and prove touch number = 1, and (c) resolve the
AMBIGUOUS setups under two explicit hypotheses:
  S1 = the B touch inside the ambiguous minute happened BEFORE the A break (setup stays FRESH, entry = next touch)
  S2 = it happened AFTER the A break (entry at B inside the ambiguous minute).
Hypothetical entries go through the same route pipeline (zone flags, gates, outcome) and must satisfy
ready_at <= T and the 900-bar expiry.

Usage: python -B scripts/research-r411-causal-v2-a3-entry.py [--run DIR] [--out FILE]
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import math
import sys
import time as _time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RUN = ROOT / "local" / "r411-causal-v2-route" / "run1"
YEARS = (2023, 2024, 2025, 2026)
LOW_N = 100
WD = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def load_route():
    p = ROOT / "scripts" / "research-r411-causal-v2-route.py"
    spec = importlib.util.spec_from_file_location("r411_causal_v2_route", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


R = load_route()


# ---------------------------------------------------------------- M1 state machine (SPEC 43.8 / 43.12)
def _first(b: np.ndarray) -> int:
    if b.size == 0:
        return -1
    j = int(np.argmax(b))
    return j if b[j] else -1


class Machine:
    def __init__(self, m1, m15):
        self.m1, self.m15 = m1, m15

    def kidx(self, t: int) -> int:
        return int(np.searchsorted(self.m1.t, t, side="left"))

    def expiry_end(self, ready_at: int) -> int:
        """exclusive M1 index end: minutes whose frame bar <= ready bar + 900."""
        r = int(np.searchsorted(self.m15.t, ready_at - 900))
        assert self.m15.t[r] + 900 == ready_at
        e = r + 900
        if e >= self.m15.n:
            return self.m1.n
        return self.kidx(int(self.m15.t[e]) + 900)

    def start(self, side: int, B: float, p2_t: int):
        """detector start (RetroScan): returns (k, status) ; status 'P2_BAR' when ambiguous in the p2 bar."""
        m1, s = self.m1, self.m15
        p = int(np.searchsorted(s.t, p2_t))
        assert s.t[p] == p2_t
        breakable = (s.l[p] < B) if side < 0 else (s.h[p] > B)
        if not breakable:
            return self.kidx(p2_t + 900), None
        a, b = self.kidx(p2_t), self.kidx(p2_t + 900)
        hit = (m1.h[a:b] >= s.h[p]) if side < 0 else (m1.l[a:b] <= s.l[p])
        j = _first(hit)
        if j < 0:
            return None, "P2_BAR"
        k = a + j
        crossb = (m1.l[k] < B) if side < 0 else (m1.h[k] > B)
        if crossb:
            return k, "P2_BAR"
        return k + 1, None

    def run(self, side: int, A: float, B: float, k: int, state: str, E: int, hyp: bool = False) -> dict:
        m1 = self.m1
        lo, hi, op, cl = m1.l, m1.h, m1.o, m1.c
        if side < 0:
            cross = lambda a, lvl: lo[a:E] < lvl
            cross1 = lambda q, lvl: lo[q] < lvl
            tarr = lambda a: hi[a:E] >= B
            t1 = lambda q: hi[q] >= B
            open_ok = lambda q: op[q] >= A
            close_ok = lambda q: cl[q] >= B
        else:
            cross = lambda a, lvl: hi[a:E] > lvl
            cross1 = lambda q, lvl: hi[q] > lvl
            tarr = lambda a: lo[a:E] <= B
            t1 = lambda q: lo[q] <= B
            open_ok = lambda q: op[q] <= A
            close_ok = lambda q: cl[q] <= B
        res = {"k_b1": None, "k_b2": None, "k_touch": None, "k_amb": None, "status": None, "hyp_same_m1": 0}
        end_state = lambda st: "EXPIRED" if E < m1.n else "END_" + st

        def a_break(q):
            """A broken in minute q; returns next state or final."""
            res["k_b2"] = q
            if t1(q):
                if close_ok(q):
                    res["k_touch"], res["status"] = q, "USED"
                    return None
                res["k_amb"] = q
                if not hyp:
                    res["status"] = "TOUCH_SAME_M1"
                    return None
                res["hyp_same_m1"] += 1
            return q + 1

        if state == "SHAPE":
            j = _first(cross(k, B))
            if j < 0:
                res["status"] = end_state("SHAPE")
                return res
            q = k + j
            res["k_b1"] = q
            if cross1(q, A):
                if not open_ok(q):
                    res["k_amb"] = q
                    if not hyp:
                        res["status"] = "GAP_BOTH"
                        return res
                    res["k_b2"] = q
                    k, state = q + 1, "FRESH"          # hypothetical: accept, ignore a touch inside the gap minute
                else:
                    nk = a_break(q)
                    if nk is None:
                        return res
                    k, state = nk, "FRESH"
            else:
                k, state = q + 1, "BREAK1"
        if state == "BREAK1":
            j = _first(cross(k, A))
            if j < 0:
                res["status"] = end_state("BREAK1")
                return res
            nk = a_break(k + j)
            if nk is None:
                return res
            k, state = nk, "FRESH"
        if state == "FRESH":
            j = _first(tarr(k))
            if j < 0:
                res["status"] = end_state("FRESH")
                return res
            res["k_touch"], res["status"] = k + j, "USED"
        return res


# ---------------------------------------------------------------- stats / tables
def ys(rows, key="result_R"):
    v = np.array([c[key] for c in rows], dtype=float)
    n = len(v)
    if n == 0:
        return 0, float("nan"), float("nan"), float("nan")
    return n, float(v.mean()), float((v > 0).mean()), float(v.var(ddof=1)) if n > 1 else float("nan")


def cell(rows, key="result_R"):
    n, m, w, _ = ys(rows, key)
    if n == 0:
        return "0"
    s = f"{n} / {m:+.3f} / {100 * w:.0f}%"
    return s + "*" if n < LOW_N else s


def welch(a, b, key="result_R"):
    na, ma, _, va = ys(a, key)
    nb, mb, _, vb = ys(b, key)
    if na < 2 or nb < 2:
        return float("nan"), float("nan")
    d = ma - mb
    se = math.sqrt(va / na + vb / nb)
    return d, d / se if se > 0 else float("nan")


HL: list[str] = []
N_TESTED = [0]


def table(title, pop, rows, fn, order=None, note=None, highlight=True, key="result_R"):
    groups = defaultdict(list)
    for c in rows:
        groups[fn(c)].append(c)
    keys = list(order or []) + sorted([k for k in groups if k not in (order or [])], key=str)
    keys = [k for k in keys if groups.get(k)]
    L = [f"#### {title} | population: {pop}", ""]
    if note:
        L += [note, ""]
    L.append("| bucket | 2023 | 2024 | 2025 | 2026 | ALL | delta vs rest 23/24/25/26 | pooled delta (t) | flag |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for bi, b in enumerate(keys):
        g = groups[b]
        cells = [cell([c for c in g if c["year"] == y], key) for y in YEARS] + [cell(g, key)]
        deltas, miny = [], min(sum(1 for c in g if c["year"] == y) for y in YEARS)
        for y in YEARS:
            gy = [c for c in g if c["year"] == y]
            ry = [c for c in rows if c["year"] == y and fn(c) != b]
            deltas.append(ys(gy, key)[1] - ys(ry, key)[1] if gy and ry else float("nan"))
        rest = [c for c in rows if fn(c) != b]
        d, t = welch(g, rest, key)
        flag = ""
        if len(keys) > 1 and all(not math.isnan(x) for x in deltas):
            if all(x > 0 for x in deltas):
                flag = "+4/4"
            elif all(x < 0 for x in deltas):
                flag = "-4/4"
        strong = bool(flag) and not math.isnan(t) and abs(t) >= 2.0
        if strong:
            flag += " t>=2" + (" low-n" if miny < LOW_N else "")
        if highlight and len(keys) > 1 and not (len(keys) == 2 and bi == 1):
            N_TESTED[0] += 1
            if strong:
                HL.append(f"{title} [{pop}] bucket `{b}`: yearly delta vs rest "
                          f"{'/'.join(f'{x:+.2f}' for x in deltas)}, pooled {d:+.3f}R (t={t:.1f}), "
                          f"n per year {'/'.join(str(sum(1 for c in g if c['year'] == y)) for y in YEARS)}"
                          + (" LOW SAMPLE" if miny < LOW_N else ""))
        dstr = "/".join("n/a" if math.isnan(x) else f"{x:+.2f}" for x in deltas)
        L.append(f"| {b} | " + " | ".join(cells) + f" | {dstr} | "
                 + ("n/a" if math.isnan(d) else f"{d:+.3f} ({t:.1f})") + f" | {flag} |")
    L.append("")
    return L


def year_table(title, named_rows, key="result_R", note=None):
    L = [f"#### {title}", ""]
    if note:
        L += [note, ""]
    L.append("| set | 2023 | 2024 | 2025 | 2026 | ALL |")
    L.append("|---|---|---|---|---|---|")
    for name, rows in named_rows:
        L.append(f"| {name} | " + " | ".join(cell([c for c in rows if c["year"] == y], key) for y in YEARS)
                 + f" | {cell(rows, key)} |")
    L.append("")
    return L


def bucket(v, edges, labels):
    for e, lab in zip(edges, labels):
        if v < e:
            return lab
    return labels[-1]


# ---------------------------------------------------------------- main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run", type=Path, default=DEFAULT_RUN)
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args(argv)
    out_md = a.out or (a.run / "A3-entry.md")
    t0 = _time.time()
    logs = []

    def log(msg):
        print(msg, flush=True)
        logs.append(msg)

    route = R.Route(R.COMMON, R.DEFAULT_EXPORT, log)
    m1, m5 = route.m1, route.m5
    m15 = R.load_htf(R.COMMON, "M15")
    mach = Machine(m1, m15)
    real_setups = list(route.setups)

    # ---- full setups.csv
    with open(R.DEFAULT_EXPORT / "setups.csv", "r", encoding="utf-8-sig", newline="") as f:
        S = list(csv.DictReader(f, delimiter=";"))
    SX = {r["setup_id"]: r for r in S}
    ptt = lambda s: R.pt(s) if s else None

    # ---- machine validation on every M15 setup + hypothetical resolution of AMBIGUOUS
    val = Counter()
    val_bad = []
    mach_res = {}
    hyp = {"S1": [], "S2": []}
    amb_rows = []
    for r in S:
        if r["tf"] != "M15":
            continue
        side = 1 if r["side"] == "BUY" else -1
        A, B = float(r["A"]), float(r["B"])
        ready = R.pt(r["ready_at"])
        p2_t = R.pt(r["setup_id"].split("|")[5])
        E = mach.expiry_end(ready)
        k0, st0 = mach.start(side, B, p2_t)
        if st0 == "P2_BAR":
            res = {"status": "P2_BAR", "k_amb": k0, "k_touch": None, "k_b2": None}
        else:
            res = mach.run(side, A, B, k0, "SHAPE", E)
        status = res["status"]
        if status == "USED" and m1.t[res["k_touch"]] < ready:
            status = "USED_BEFORE_KNOWN"
        csv_state = r["state"] if r["state"] != "AMBIGUOUS" else r["ambiguous_reason"]
        exp_state = {"SHAPE": "END_SHAPE", "BREAK1": "END_BREAK1", "FRESH": "END_FRESH"}.get(csv_state, csv_state)
        ok = status == exp_state
        if ok and status == "USED":
            ok = r["touch_bar"] and m1.t[res["k_touch"]] - m1.t[res["k_touch"]] % 900 == R.pt(r["touch_bar"])
            if r["touch_m1"]:
                ok = ok and int(m1.t[res["k_touch"]]) == R.pt(r["touch_m1"])
        if ok and status == "TOUCH_SAME_M1":
            ok = int(m1.t[res["k_amb"]]) == R.pt(r["break2_m1"])
        val[(exp_state, bool(ok))] += 1
        if not ok and len(val_bad) < 10:
            val_bad.append(f"{r['setup_id']} csv={exp_state} machine={status}")
        mach_res[r["setup_id"]] = res
        # hypothetical resolution
        if r["state"] == "AMBIGUOUS":
            reason = r["ambiguous_reason"]
            info = {"sid": r["setup_id"], "reason": reason, "side": side, "A": A, "B": B, "ready": ready,
                    "year": int(r["ready_at"][:4]), "order_flag": r["order_flag"], "k_amb": res.get("k_amb"),
                    "S1": None, "S2": None}
            ka = res.get("k_amb")
            cand_k = {}
            if reason == "TOUCH_SAME_M1" and ka is not None:
                cand_k["S2"] = (ka, ka)
                h1 = mach.run(side, A, B, ka + 1, "FRESH", E)
                cand_k["S1"] = (h1["k_touch"], ka)
            elif reason == "GAP_BOTH":
                h = mach.run(side, A, B, k0, "SHAPE", E, hyp=True)
                cand_k["S1"] = cand_k["S2"] = (h["k_touch"], h["k_b2"])
            elif reason == "P2_BAR" and ka is not None:
                h = mach.run(side, A, B, ka, "SHAPE", E, hyp=True)
                cand_k["S1"] = cand_k["S2"] = (h["k_touch"], h["k_b2"])
            for sc, (kt, kb2) in cand_k.items():
                if kt is None:
                    info[sc] = "NO_TOUCH"
                    continue
                if m1.t[kt] < ready:
                    info[sc] = "USED_BEFORE_KNOWN"
                    continue
                if r["order_flag"] != "0":
                    info[sc] = "ORDER_FLAG"
                    continue
                info[sc] = "TRADE"
                tt = int(m1.t[kt])
                hyp[sc].append({"setup_id": r["setup_id"] + "#" + sc, "tf": "M15", "side_s": r["side"], "side": side,
                                "A": A, "B": B, "ready_at": ready,
                                "fresh_at": max(ready, int(m1.t[kb2]) + 60) if kb2 is not None else None,
                                "touch_bar": tt - tt % 900, "touch_m1": tt, "_reason": reason})
            amb_rows.append(info)
    log(f"machine validation: {dict(val)}")

    # ---- rebuild candidates (real + hypothetical) through the route pipeline
    route.setups = real_setups + hyp["S1"] + hyp["S2"]
    cands = route.build()
    real = [c for c in cands if "#" not in c["setup_id"]]
    H = {sc: [c for c in cands if c["setup_id"].endswith("#" + sc)] for sc in ("S1", "S2")}
    reason_of = {s["setup_id"]: s["_reason"] for s in hyp["S1"] + hyp["S2"]}
    for sc in H:
        for c in H[sc]:
            c["_reason"] = reason_of[c["setup_id"]]

    def seq(rows, passes=lambda c: c["fail_pre_cb"] == ""):
        rows = sorted([c for c in rows if c["ok"]], key=lambda c: (c["T"], c["setup_id"]))
        return R.sequence(rows, passes, "spec", True)

    kept_by_tf = {}
    for tf in R.CAND_TFS:
        kept_by_tf[tf], _ = seq([c for c in real if c["tf"] == tf])
    for c in real:
        c["core"] = int(c["tf"] == "M15" and c["setup_id"] in kept_by_tf["M15"])
        c["kept_tf"] = int(c["setup_id"] in kept_by_tf[c["tf"]])

    # ---- cross-check with run1/candidates.csv
    chk = Counter()
    with open(a.run / "candidates.csv", "r", encoding="utf-8-sig", newline="") as f:
        ref = {r["setup_id"]: r for r in csv.DictReader(f, delimiter=";")}
    for c in real:
        rr = ref.get(c["setup_id"])
        if rr is None:
            chk["missing"] += 1
            continue
        same = (R.ft(c["T"]) == rr["T"] and f"{c['result_R']:.6f}" == rr["result_R"]
                and str(c["grade_cb"]) == rr["grade_cb"] and str(c["core"]) == rr["core_cb"]
                and (c["fail_pre_cb"] or ("" if c["kept_tf"] or c["tf"] != "M15" else "DEDUP_60M")) ==
                (rr["first_fail_reason"] if c["tf"] == "M15" else rr["fail_pre_cb"]))
        chk["match" if same else "diff"] += 1
    chk["ref_rows"] = len(ref)
    log(f"cross-check vs run1 candidates.csv: {dict(chk)}")

    # ---- per-candidate features (all TFs; only data known at T unless marked post-T)
    for c in cands:
        if not c["ok"]:
            continue
        sid = c["setup_id"].split("#")[0]
        r = SX[sid]
        side, B, atr, i = c["side"], c["B"], c["atr_prev"], c["i"]
        p1, p2 = float(r["p1"]), float(r["p2"])
        c["ab_atr"] = abs(c["A"] - B) / atr
        c["p12_atr"] = ((p2 - p1) if side < 0 else (p1 - p2)) / atr
        c["pen_atr"] = ((B - m5.l[i]) if side > 0 else (m5.h[i] - B)) / atr          # post-T (M5 i close)
        c["min_ready"] = (c["T"] - c["ready_at"]) / 60
        t = _time.gmtime(c["T"])
        c["hour"], c["wd"] = t.tm_hour, WD[t.tm_wday]
        c["pre_b2"] = int(bool(r["pre_break2_touch_bar"]))
        c["p2x"] = int(bool(r["p2_exceeded_bar"]))
        c["sl_in_bar"] = int(c["exit_kind"] == "SL" and c["t_exit"] < m5.ct[i])
        mr = mach_res.get(sid)
        kb2 = None if (mr is None or "#" in c["setup_id"]) else mr.get("k_b2")
        c["min_breakA"] = None if kb2 is None else (c["T"] - (int(m1.t[kb2]) + 60)) / 60
        c["same_min"] = int(c["min_breakA"] is not None and c["min_breakA"] < 0)

    m15r = [c for c in real if c["tf"] == "M15" and c["ok"]]
    core = [c for c in m15r if c["core"]]
    grade = [c for c in m15r if c["grade_cb"]]
    log(f"M15 ok={len(m15r)} grade={len(grade)} core={len(core)}")

    # ---- causality of the research columns and touch number
    caus = Counter()
    for c in m15r:
        r = SX[c["setup_id"]]
        b2 = R.pt(r["break2_bar"])
        for col, key in (("pre_break2_touch_bar", "pre"), ("p2_exceeded_bar", "p2x")):
            if r[col]:
                tb = R.pt(r[col])
                caus[f"{key}_before_break2_bar"] += int(tb + 900 <= b2)
                caus[f"{key}_in_break2_bar"] += int(tb == b2)
                caus[f"{key}_after_break2_bar"] += int(tb > b2)
                caus[f"{key}_bar_close_after_T"] += int(tb + 900 > c["T"])
    tn = Counter()
    for c in m15r:
        mr = mach_res[c["setup_id"]]
        tn["machine_first_touch_after_breakA == T"] += int(mr["k_touch"] is not None and int(m1.t[mr["k_touch"]]) == c["T"])
        tn["break A minute == entry minute (fresh_at > T)"] += int(c["min_breakA"] is not None and c["min_breakA"] < 0)

    # ================================================================ report
    L = ["# R411 causal-v2 A3 - entry analysis of M15 candidates", "",
         "Research benchmark as run1: fill at B (BUY Ask = B + spread(m), SELL Bid = B), SL = 1 x ATR5[i-1], TP = 2R, "
         "timeout 240 min, M1 walk (loss before win). Each cell: `n / avgR / win%` (win = R > 0); `*` = n < 100 "
         "(low sample). `delta vs rest` = avgR(bucket) - avgR(all other buckets of the same population and year); "
         "flag `+4/4` / `-4/4` = same sign in all 4 years; `t>=2` = pooled Welch |t| >= 2 (candidates overlap in time, "
         "so t is optimistic). Server time = UTC+0 observed. Years = year of the entry minute T (2026 = Jan-Sep).", ""]
    L += ["## Data, commands, validation", "",
          f"- Command: `python -B scripts/research-r411-causal-v2-a3-entry.py` (runtime {{RUNTIME}}).",
          f"- Rebuild through the route engine (imported read-only) vs `run1/candidates.csv` (T, result_R, grade_cb, "
          f"core_cb, first-fail reason): {dict(chk)}.",
          f"- M1 state machine vs `setups.csv` state for every M15 setup (key = (csv state, match)): "
          f"{dict(sorted(val.items(), key=str))}." + (f" Mismatches: {val_bad}" if val_bad else ""),
          f"- Touch number: {dict(tn)} of {len(m15r)} M15 candidates. The entry is always the FIRST touch of B after "
          f"the A break (touch number 1 by construction); touches between the B break and the A break are the "
          f"research column `pre_break2_touch_bar`.",
          f"- Causality of research columns (M15 candidates): {dict(caus)}. Both are set only while A is not yet "
          f"broken, i.e. strictly before the break-A minute <= T, so they are usable at T.",
          f"- M15 population: all candidates {len(m15r)}, grade-pass (CB) {len(grade)}, CB core (SPEC dedup + RG) {len(core)}.",
          ""]
    L += ["## Key effects consistent in all 4 years (auto-extracted, |t| >= 2)", "", "{HIGHLIGHTS}", ""]

    # ---- 1. gates
    L += ["## 1. Gate variables (known at T)", ""]
    L += table("Approach", "ALL M15", m15r, lambda c: "standard" if c["approach"] else "not standard", ["standard", "not standard"])
    L += table("Approach", "grade-pass M15", grade, lambda c: "standard" if c["approach"] else "not standard", ["standard", "not standard"])
    blab = ["<0.7", "0.7-0.9", "0.9-1.1", "1.1-1.3", ">=1.3"]
    bfn = lambda c: "warmup" if c["burst"] is None else bucket(c["burst"], [0.7, 0.9, 1.1, 1.3], blab)
    L += table("Burst ratio", "ALL M15", m15r, bfn, blab)
    L += table("Burst ratio", "grade-pass M15", grade, bfn, blab)
    rlab = ["none", "<1R", "1-2R (gate)", "2-3R", ">=3R"]
    rfn = lambda c: "none" if c["road_r"] >= 99 else bucket(c["road_r"], [1, 2, 3], rlab[1:])
    L += table("Roadblock distance", "ALL M15", m15r, rfn, rlab)
    L += table("Roadblock distance", "grade-pass M15", grade, rfn, rlab)
    tfn = lambda c: c["road_tf"] or "none"
    L += table("Roadblock TF (nearest)", "ALL M15", m15r, tfn, ["none", "H1", "H4", "D1"])
    L += table("Roadblock TF (nearest)", "grade-pass M15", grade, tfn, ["none", "H1", "H4", "D1"])

    # ---- 2. side / time
    L += ["## 2. Side and time of day", ""]
    sfn = lambda c: c["side_s"]
    L += table("Side", "ALL M15", m15r, sfn, ["BUY", "SELL"])
    L += table("Side", "CB core", core, sfn, ["BUY", "SELL"])
    yl = []
    for y in YEARS:
        a_, b_ = int(np.searchsorted(m1.t, R.pt(f"{y}.01.01 00:00:00"))), int(np.searchsorted(m1.t, R.pt(f"{y + 1}.01.01 00:00:00")))
        yl.append(f"{y} {m1.o[a_]:.0f} -> {m1.c[b_ - 1]:.0f} ({100 * (m1.c[b_ - 1] / m1.o[a_] - 1):+.0f}%)")
    L += [f"Context, XAUUSDm Bid first open -> last close per year: {'; '.join(yl)}.", ""]
    ses_lab = ["00-06 Asia", "07-11 London", "12-15 NY open", "16-20 NY late", "21-23 rollover"]
    sesfn = lambda c: bucket(c["hour"], [7, 12, 16, 21], ses_lab)
    L += table("Session (server hour)", "ALL M15", m15r, sesfn, ses_lab)
    L += table("Session (server hour)", "CB core", core, sesfn, ses_lab)
    L += ["Mean spread_R (spread at the entry minute / ATR5[i-1]) by session, ALL M15:", "",
          "| session | " + " | ".join(str(y) for y in YEARS) + " |", "|---|" + "---|" * len(YEARS)]
    for s_ in ses_lab:
        L.append(f"| {s_} | " + " | ".join(f"{np.mean([c['spread_R'] for c in m15r if c['year'] == y and sesfn(c) == s_]):.3f}"
                                           for y in YEARS) + " |")
    L.append("")
    wdfn = lambda c: c["wd"]
    L += table("Weekday", "ALL M15", m15r, wdfn, list(WD))
    L += table("Weekday", "CB core", core, wdfn, list(WD))
    L += table("Hour of day (server)", "ALL M15", m15r, lambda c: f"{c['hour']:02d}", [f"{h:02d}" for h in range(24)],
               note="Reference only: every hour cell is low sample per year; judge sessions above instead.", highlight=False)

    # ---- 3. timing / touch
    L += ["## 3. Timing of the touch", ""]
    tr_lab = ["<1h", "1-4h", "4-24h", "1-3d", ">=3d"]
    trfn = lambda c: bucket(c["min_ready"], [60, 240, 1440, 4320], tr_lab)
    L += table("ready_at -> touch", "ALL M15", m15r, trfn, tr_lab)
    L += table("ready_at -> touch", "CB core", core, trfn, tr_lab)
    ba_lab = ["same minute", "1-15m", "15-60m", "1-4h", "4-24h", ">=24h"]
    bafn = lambda c: "n/a" if c["min_breakA"] is None else ("same minute" if c["min_breakA"] < 0 else
                                                             bucket(c["min_breakA"], [15, 60, 240, 1440], ba_lab[1:]))
    L += table("break-A minute close -> touch", "ALL M15", m15r, bafn, ba_lab)
    L += table("break-A minute close -> touch", "CB core", core, bafn, ba_lab)

    # ---- 4. geometry
    L += ["## 4. Geometry of the 411 (known at ready_at)", ""]
    ab_lab = ["<0.25", "0.25-0.5", "0.5-1", "1-2", "2-4", ">=4"]
    abfn = lambda c: bucket(c["ab_atr"], [0.25, 0.5, 1, 2, 4], ab_lab)
    L += table("|A-B| in ATR5[i-1] (= R)", "ALL M15", m15r, abfn, ab_lab)
    L += table("|A-B| in ATR5[i-1] (= R)", "CB core", core, abfn, ab_lab)
    p_lab = ["p2 inside p1 >=2", "p2 inside p1 0.5-2", "equal |d|<0.5", "p2 beyond p1 0.5-2", "p2 beyond p1 >=2"]
    pfn = lambda c: bucket(c["p12_atr"], [-2, -0.5, 0.5, 2], p_lab)
    note = ("d = (p2 - p1) for SELL, (p1 - p2) for BUY, in ATR5[i-1]; d > 0 = the second peak/trough is more extreme "
            "than the first (SELL: higher high, BUY: lower low).")
    L += table("p1-p2 difference", "ALL M15", m15r, pfn, p_lab, note=note)
    L += table("p1-p2 difference", "CB core", core, pfn, p_lab, note=note)

    # ---- 5. structure research columns
    L += ["## 5. Structural research columns (setups.csv 43.12.5, known before the A break)", ""]
    prefn = lambda c: "pre_break2_touch" if c["pre_b2"] else "no pre-touch"
    p2fn = lambda c: "p2_exceeded" if c["p2x"] else "p2 intact"
    combo = lambda c: {(0, 0): "neither", (1, 0): "pre-touch only", (0, 1): "p2 exceeded only", (1, 1): "both"}[(c["pre_b2"], c["p2x"])]
    for pop, rows in (("ALL M15", m15r), ("grade-pass M15", grade), ("CB core", core)):
        L += table("pre_break2_touch_bar (B touched after B break, before A break)", pop, rows, prefn,
                   ["no pre-touch", "pre_break2_touch"])
        L += table("p2_exceeded_bar (price beyond p2 before A break)", pop, rows, p2fn, ["p2 intact", "p2_exceeded"])
        L += table("combination", pop, rows, combo, ["neither", "pre-touch only", "p2 exceeded only", "both"])
    # share per year
    L.append("Share of M15 candidates with each flag per year (ALL / core):")
    L.append("")
    L.append("| year | ALL n | pre-touch % | p2 exceeded % | core n | core pre-touch % | core p2 exceeded % |")
    L.append("|---|---|---|---|---|---|---|")
    for y in YEARS:
        ra = [c for c in m15r if c["year"] == y]
        rc = [c for c in core if c["year"] == y]
        L.append(f"| {y} | {len(ra)} | {100 * np.mean([c['pre_b2'] for c in ra]):.1f} | {100 * np.mean([c['p2x'] for c in ra]):.1f} | "
                 f"{len(rc)} | {100 * np.mean([c['pre_b2'] for c in rc]):.1f} | {100 * np.mean([c['p2x'] for c in rc]):.1f} |")
    L.append("")
    # core rebuilt without p2-exceeded setups (dedup re-run) - information only, not a proposal
    for name, excl in (("p2_exceeded", lambda c: c["p2x"]), ("pre_break2_touch", lambda c: c["pre_b2"])):
        kept_x, _ = seq([c for c in m15r if not excl(c)])
        rows_x = [c for c in m15r if c["setup_id"] in kept_x]
        L += year_table(f"CB core re-sequenced without {name} setups (dedup + RG re-run; information only)",
                        [("CB core main", core), (f"core without {name}", rows_x)])
    # robustness: remove the mechanically adverse entries (break A + touch in the same minute, non-standard approach)
    clean = [c for c in m15r if not c["same_min"] and c["approach"]]
    L += ["### 5b. Robustness: ALL M15 without same-minute (break A + touch) entries and without non-standard approach", "",
          f"Removed {len(m15r) - len(clean)} of {len(m15r)} candidates: both groups enter at B while price is already "
          f"beyond B (same-minute USED setups are exactly the minutes that CLOSED beyond B, SPEC 43.12.1).", ""]
    L += table("pre_break2_touch_bar", "clean ALL M15", clean, prefn, ["no pre-touch", "pre_break2_touch"])
    L += table("|A-B| in ATR5[i-1]", "clean ALL M15", clean, abfn, ab_lab)
    L += table("combination", "clean ALL M15", clean, combo, ["neither", "pre-touch only", "p2 exceeded only", "both"])
    L += ["Profile of pre-touch vs no pre-touch (ALL M15; medians unless marked %):", "",
          "| group | n | abs(A-B)/ATR | break A -> touch (min) | same-minute % | non-standard approach % | burst | road_r | "
          "through % (post-T) | grade-pass % |", "|---|---|---|---|---|---|---|---|---|---|"]
    for name, g in (("no pre-touch", [c for c in m15r if not c["pre_b2"]]), ("pre_break2_touch", [c for c in m15r if c["pre_b2"]])):
        L.append(f"| {name} | {len(g)} | {np.median([c['ab_atr'] for c in g]):.2f} | "
                 f"{np.median([c['min_breakA'] for c in g]):.0f} | {100 * np.mean([c['same_min'] for c in g]):.1f} | "
                 f"{100 * np.mean([1 - c['approach'] for c in g]):.1f} | {np.median([c['burst'] for c in g]):.2f} | "
                 f"{np.median([min(c['road_r'], 99) for c in g]):.2f} | {100 * np.mean([c['through'] for c in g]):.1f} | "
                 f"{100 * np.mean([c['grade_cb'] for c in g]):.1f} |")
    L.append("")

    # ---- 6. post-T descriptors
    L += ["## 6. Touch M5 bar after entry (post-T: known only at the M5 close; descriptors, never filters)", ""]
    thfn = lambda c: "through (close beyond B)" if c["through"] else "held (close on entry side)"
    L += table("M5 through", "ALL M15", m15r, thfn, ["held (close on entry side)", "through (close beyond B)"], highlight=False)
    L += table("M5 through", "CB core", core, thfn, ["held (close on entry side)", "through (close beyond B)"], highlight=False)
    pen_lab = ["<0.25", "0.25-0.5", "0.5-0.75", "0.75-1", ">=1 (SL zone)"]
    penfn = lambda c: bucket(c["pen_atr"], [0.25, 0.5, 0.75, 1.0], pen_lab)
    note = ("Penetration = how far the touch M5 bar went beyond B against the trade (Bid), in ATR5[i-1]. "
            ">= 1 - spread_R means the SL was hit inside that M5 bar, so the bucket is partly mechanical.")
    L += table("Penetration depth of the touch M5 bar", "ALL M15", m15r, penfn, pen_lab, note=note, highlight=False)
    L += table("Penetration depth of the touch M5 bar", "CB core", core, penfn, pen_lab, highlight=False)
    L.append("Through rate and stop-in-touch-bar rate per year:")
    L.append("")
    L.append("| year | ALL through % | ALL SL inside touch M5 bar % of all | core through % | core SL inside touch M5 bar % | core SL % |")
    L.append("|---|---|---|---|---|---|")
    for y in YEARS:
        ra = [c for c in m15r if c["year"] == y]
        rc = [c for c in core if c["year"] == y]
        L.append(f"| {y} | {100 * np.mean([c['through'] for c in ra]):.1f} | {100 * np.mean([c['sl_in_bar'] for c in ra]):.1f} | "
                 f"{100 * np.mean([c['through'] for c in rc]):.1f} | {100 * np.mean([c['sl_in_bar'] for c in rc]):.1f} | "
                 f"{100 * np.mean([c['exit_kind'] == 'SL' for c in rc]):.1f} |")
    L.append("")

    # ---- 7. ambiguous
    L += ["## 7. AMBIGUOUS M15 setups (excluded from candidates)", ""]
    st_year = defaultdict(Counter)
    for r in S:
        if r["tf"] != "M15":
            continue
        y = int(r["ready_at"][:4])
        k = r["state"] if r["state"] != "AMBIGUOUS" else "AMB_" + r["ambiguous_reason"]
        if r["state"] == "USED" and r["order_flag"] != "0":
            k = "USED (order_flag=1, excluded)"
        st_year[y][k] += 1
    allk = sorted({k for y in st_year for k in st_year[y]})
    L.append("M15 setups by final state and year of ready_at:")
    L.append("")
    L.append("| state | " + " | ".join(str(y) for y in sorted(st_year)) + " | total |")
    L.append("|---|" + "---|" * (len(st_year) + 1))
    for k in allk:
        L.append(f"| {k} | " + " | ".join(str(st_year[y][k]) for y in sorted(st_year)) + f" | {sum(st_year[y][k] for y in st_year)} |")
    tot_used = sum(st_year[y]["USED"] for y in st_year)
    tot_amb = sum(v for y in st_year for k, v in st_year[y].items() if k.startswith("AMB_"))
    L.append("")
    L.append(f"AMBIGUOUS / (USED + AMBIGUOUS) = {tot_amb}/{tot_used + tot_amb} = {100 * tot_amb / (tot_used + tot_amb):.1f}%. "
             f"Other TFs: " + ", ".join(f"{tf} {sum(1 for r in S if r['tf'] == tf and r['state'] == 'AMBIGUOUS')} "
                                       f"({dict(Counter(r['ambiguous_reason'] for r in S if r['tf'] == tf and r['state'] == 'AMBIGUOUS'))})"
                                       for tf in ("M30", "H1")))
    L.append("")
    # kind of move
    L.append("Kind of market move (M15). ATR = ATR5 of the last closed M5 bar before the ambiguous minute; "
             "USED reference uses ATR5[i-1] at T.")
    L.append("")
    L.append("| group | n | median abs(A-B)/ATR | abs(A-B) < 0.25 ATR % | median minute range/ATR | minute range >= 1 ATR % | "
             "ambiguous minute before ready_at % | minute :00/:30 % | top hours (server) |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    groups = defaultdict(list)
    for info in amb_rows:
        ka = info["k_amb"]
        if ka is None:
            groups[info["reason"]].append(None)
            continue
        tt = int(m1.t[ka])
        i5 = int(np.searchsorted(m5.t, tt - tt % 300))
        atr = float(m5.atr[i5 - 1])
        rng = float(m1.h[ka] - m1.l[ka])
        g = {"ab": abs(info["A"] - info["B"]) / atr, "rng": rng / atr, "retro": int(tt < info["ready"]),
             "mm": int(_time.gmtime(tt).tm_min in (0, 30)), "hour": _time.gmtime(tt).tm_hour,
             "gap": abs(float(m1.o[ka]) - float(m1.c[ka - 1])) / atr, "gapsec": int(tt - m1.t[ka - 1])}
        info.update(g)
        groups[info["reason"]].append(info)
    groups["USED candidates (reference)"] = [{"ab": c["ab_atr"], "rng": float(m1.h[c["m"]] - m1.l[c["m"]]) / c["atr_prev"],
                                              "retro": 0, "mm": int(_time.gmtime(c["T"]).tm_min in (0, 30)),
                                              "hour": c["hour"]} for c in m15r]
    for name in ("TOUCH_SAME_M1", "GAP_BOTH", "P2_BAR", "USED candidates (reference)"):
        g = [x for x in groups.get(name, []) if x is not None]
        nn = len(groups.get(name, []))
        if not g:
            L.append(f"| {name} | {nn} | - | - | - | - | - | - | - |")
            continue
        ab = np.array([x["ab"] for x in g])
        rg = np.array([x["rng"] for x in g])
        top = ", ".join(f"{h:02d}h {v}" for h, v in Counter(x["hour"] for x in g).most_common(4))
        L.append(f"| {name} | {nn} | {np.median(ab):.2f} | {100 * np.mean(ab < 0.25):.1f} | {np.median(rg):.2f} | "
                 f"{100 * np.mean(rg >= 1):.1f} | {100 * np.mean([x['retro'] for x in g]):.1f} | "
                 f"{100 * np.mean([x['mm'] for x in g]):.1f} | {top} |")
    L.append("")
    ts = [x for x in groups.get("TOUCH_SAME_M1", []) if x is not None]
    if ts:
        ab = np.array([x["ab"] for x in ts])
        rg = np.array([x["rng"] for x in ts])
        cls = Counter("A~B (abs(A-B)<0.25 ATR)" if a_ < 0.25 else ("spike minute (range>=1 ATR)" if r_ >= 1 else "other")
                      for a_, r_ in zip(ab, rg))
        L.append(f"TOUCH_SAME_M1 classes: {dict(cls)}; mean abs(A-B)/minute range = {np.mean(ab / rg):.2f}.")
    gb = [x for x in groups.get("GAP_BOTH", []) if x is not None]
    if gb:
        L.append(f"GAP_BOTH: median open gap vs previous M1 close = {np.median([x['gap'] for x in gb]):.2f} ATR; "
                 f"previous M1 more than 60 s earlier (session/weekend gap) in {sum(x['gapsec'] > 60 for x in gb)}/{len(gb)}; "
                 f"weekday of gap minute: {dict(Counter(WD[_time.gmtime(int(m1.t[x['k_amb']])).tm_wday] for x in gb))}.")
    L.append("")
    # hypothetical outcomes
    L.append("Hypothetical resolution (S1: touch in the ambiguous minute came BEFORE the A break -> entry = next touch; "
             "S2: it came AFTER -> entry at B inside the ambiguous minute; GAP_BOTH/P2_BAR accepted as B-then-A, entry "
             "= next touch, same in S1/S2). Status of each AMBIGUOUS setup:")
    L.append("")
    L.append("| reason | scenario | " + " | ".join(sorted({str(info[sc]) for info in amb_rows for sc in ('S1', 'S2')})) + " |")
    stat_keys = sorted({str(info[sc]) for info in amb_rows for sc in ("S1", "S2")})
    L.append("|---|---|" + "---|" * len(stat_keys))
    for reason in ("TOUCH_SAME_M1", "GAP_BOTH", "P2_BAR"):
        for sc in ("S1", "S2"):
            cnt = Counter(str(info[sc]) for info in amb_rows if info["reason"] == reason)
            L.append(f"| {reason} | {sc} | " + " | ".join(str(cnt[k]) for k in stat_keys) + " |")
    L.append("")
    for sc in ("S1", "S2"):
        hr = [c for c in H[sc] if c["ok"]]
        hg = [c for c in hr if c["grade_cb"]]
        hgg = [c for c in hr if c["fail_pre_cb"] == ""]
        kept_h, _ = seq(m15r + hr)
        core_h = [c for c in m15r + hr if c["setup_id"] in kept_h]
        L += year_table(f"Ambiguous hypothetical {sc}: outcomes and effect on the core", [
            (f"{sc} tradeable ambiguous, no gates", hr),
            (f"{sc} TOUCH_SAME_M1 only, no gates", [c for c in hr if c["_reason"] == "TOUCH_SAME_M1"]),
            (f"{sc} grade-pass", hg),
            (f"{sc} grade + approach/burst/roadblock (pre-dedup)", hgg),
            ("ALL M15 used candidates, no gates (reference)", m15r),
            ("CB core main (reference)", core),
            (f"CB core re-sequenced with {sc} ambiguous added", core_h),
            (f"  of which ambiguous", [c for c in core_h if "#" in c["setup_id"]]),
        ])
    sm_used = [c for c in m15r if c["same_min"]]
    s2_ts = [c for c in H["S2"] if c["ok"] and c["_reason"] == "TOUCH_SAME_M1"]
    L += year_table("Same-minute split (break A and B touch in one M1 bar): the detector keeps the minutes that "
                    "closed beyond B and drops the others as AMBIGUOUS", [
                        ("USED same-minute (minute closed beyond B = against the trade)", sm_used),
                        ("  of which standard approach", [c for c in sm_used if c["approach"]]),
                        ("  of which CB core", [c for c in sm_used if c["core"]]),
                        ("AMBIGUOUS S2 (minute closed on the trade side)", s2_ts),
                        ("  of which standard approach", [c for c in s2_ts if c["approach"]]),
                        ("union (population a tick-level bot would face if every ambiguous touch came after the A break)",
                         sm_used + s2_ts),
                    ], note="Both halves are selected on the close of the entry minute, which is not known at T; "
                            "only the union is free of that selection. S1 is the other bound.")

    # ---- 8. TF comparison
    L += ["## 8. M15 vs M30 vs H1 setups and their grades", "",
          "TF-specific grade: M15 = struct_fresh & rare_fresh & higher (zones M30-D1); M30 = struct & rare_fresh & "
          "higher (zones M30-D1); H1 = struct_fresh & rare_fresh (zones H1-D1). Gates = approach, burst >= 0.9, "
          "roadblock not in 1-2R; kept = SPEC 60-min same-side dedup per TF (risk governor ignored for M30/H1).", ""]
    for tf in ("M15", "M30", "H1"):
        rows = [c for c in real if c["tf"] == tf and c["ok"]]
        m15f = lambda c: bool(c["struct_fresh"] and c["rare_fresh"] and c["higher"])
        L += year_table(f"{tf} setups", [
            ("all candidates", rows),
            ("grade fail", [c for c in rows if not c["grade_cb"]]),
            ("grade pass", [c for c in rows if c["grade_cb"]]),
            ("grade + gates (pre-dedup)", [c for c in rows if c["fail_pre_cb"] == ""]),
            ("kept after dedup", [c for c in rows if c["kept_tf"]]),
            ("M15-formula grade pass (like-for-like)", [c for c in rows if m15f(c)]),
            ("M15-formula grade fail", [c for c in rows if not m15f(c)]),
        ])
    for tf in ("M30", "H1"):
        rows = [c for c in real if c["tf"] == tf and c["ok"]]
        gfn = lambda c: "grade pass" if c["grade_cb"] else "grade fail"
        L += table(f"{tf} grade", f"ALL {tf}", rows, gfn, ["grade pass", "grade fail"])
    gfn = lambda c: "grade pass" if c["grade_cb"] else "grade fail"
    L += table("M15 grade", "ALL M15", m15r, gfn, ["grade pass", "grade fail"])

    L.append("")
    L.append(f"Buckets tested for the 4/4 rule: {N_TESTED[0]}. Under no effect, a bucket shows the same sign in all "
             f"4 years with probability 2/16 = 12.5%, so about {N_TESTED[0] / 8:.0f} such flags are expected by chance "
             f"before the |t| >= 2 filter.")
    txt = "\n".join(L)
    txt = txt.replace("{HIGHLIGHTS}", "\n".join(f"- {h}" for h in HL) if HL else "- none")
    txt = txt.replace("{RUNTIME}", f"{_time.time() - t0:.0f}s")
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text(txt + "\n", encoding="utf-8")
    log(f"written {out_md} ({_time.time() - t0:.1f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
