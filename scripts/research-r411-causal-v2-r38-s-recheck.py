"""R411 r38 synthesis (S): recompute the numbers quoted in doc 38 draft from joined.csv.

Research only. Reads local/r411-causal-v2-r38/joined.csv. No orders, no MT5, no git.
Writes local/r411-causal-v2-r38/S_recheck.txt.

Stats per cell: n, mean R (post_result_R, benchmark), win% (R>0), max DD (R, trades in T order),
95% CI = bootstrap resampling DAYS (numpy seed 38, 2000 reps, new rng per cell).
Decision columns (no post_ prefix) are known at T; post_ columns are labels only.
"""
import csv
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "local", "r411-causal-v2-r38")
SEED, REPS = 38, 2000
YEARS = ["2023", "2024", "2025", "2026"]


def load():
    with open(os.path.join(D, "joined.csv"), newline="", encoding="utf-8") as f:
        rd = csv.DictReader(f, delimiter=";")
        rows = list(rd)
    return rows


def fnum(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return float("nan")


def maxdd(v):
    if len(v) == 0:
        return 0.0
    cum = np.concatenate([[0.0], np.cumsum(v)])
    return float(np.max(np.maximum.accumulate(cum) - cum))


def boot(v, days):
    if len(v) < 2:
        return float("nan"), float("nan")
    u, inv = np.unique(days, return_inverse=True)
    S = np.bincount(inv, weights=v)
    C = np.bincount(inv).astype(float)
    rng = np.random.default_rng(SEED)
    idx = rng.integers(0, len(u), size=(REPS, len(u)))
    m = S[idx].sum(1) / C[idx].sum(1)
    return float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))


def cell(rs):
    rs = sorted(rs, key=lambda r: (r["T"], r["setup_id"]))
    v = np.array([fnum(r["post_result_R"]) for r in rs])
    if len(v) == 0:
        return "n0"
    days = np.array([r["T"][:10] for r in rs])
    lo, hi = boot(v, days)
    return (f"{v.mean():+.3f} [{lo:+.2f}; {hi:+.2f}] n{len(v)} t{(v > 0).mean() * 100:.1f}% "
            f"dd{maxdd(v):.1f} sum{v.sum():+.1f}")


def report(out, title, pops, cond):
    out.append(f"## {title}")
    for pname, prow in pops.items():
        sel = [r for r in prow if cond(r)]
        cells = [cell([r for r in sel if r["year"] == y]) for y in YEARS]
        disc = cell([r for r in sel if r["year"] in ("2023", "2024")])
        tot = cell(sel)
        out.append(f"{pname}: " + " | ".join(f"{y}: {c}" for y, c in zip(YEARS, cells))
                   + f" | DISC: {disc} | ALL: {tot}")
    out.append("")


def main():
    rows = load()
    out = [f"rows {len(rows)}"]
    core = [r for r in rows if r["core_cb"] == "1"]
    graded = [r for r in rows if r["grade_cb"] == "1"]
    allx = [r for r in rows if r["fresh_after_T"] == "0"]
    all3 = [r for r in allx if r["approach"] == "1"]
    pops = {"CORE": core, "GRADED": graded, "ALL": rows, "ALLX": allx, "ALL3": all3}
    out.append({k: len(v) for k, v in pops.items()}.__repr__())
    out.append("")

    report(out, "baseline", pops, lambda r: True)
    report(out, "side BUY", pops, lambda r: r["side"] == "BUY")
    report(out, "side SELL", pops, lambda r: r["side"] == "SELL")
    for c in ("post_through", "post_m15_close_through", "post_h1_close_through", "post_hit_zone_far"):
        for v in ("0", "1"):
            report(out, f"{c}={v}", pops, lambda r, c=c, v=v: r[c] == v)
    for v in ("-1", "0", "1"):
        report(out, f"d1_trend_al={v}", pops, lambda r, v=v: r["d1_trend_al"] in (v, v + ".0"))
    report(out, "CORE-style BUY & d1_trend_al=0", pops,
           lambda r: r["side"] == "BUY" and r["d1_trend_al"] in ("0", "0.0"))
    for v in ("0", "1"):
        report(out, f"b2_engulf={v}", pops, lambda r, v=v: r["b2_engulf"] in (v, v + ".0"))
    report(out, "fresh_after_T=1", pops, lambda r: r["fresh_after_T"] == "1")
    report(out, "approach=0", pops, lambda r: r["approach"] == "0")
    report(out, "hour 7-11", pops, lambda r: 7 <= int(float(r["hour"])) <= 11)
    report(out, "hour 21-23", pops, lambda r: int(float(r["hour"])) >= 21)
    # pre-declared A5 I1 cell: vol not high (atr5_rel <= 1.531, ALL discovery top-tercile cut) & D1 counter
    report(out, "atr5_rel<=1.531 & d1_trend_al=-1", pops,
           lambda r: fnum(r["atr5_rel"]) <= 1.531 and r["d1_trend_al"] in ("-1", "-1.0"))
    # A1 F10 node
    report(out, "h4_411_fresh_same>4 & min_breakA_to_T>311", pops,
           lambda r: fnum(r["h4_411_fresh_same"]) > 4 and fnum(r["min_breakA_to_T"]) > 311)
    report(out, "h4_411_fresh_same>4 & min_breakA_to_T<=311", pops,
           lambda r: fnum(r["h4_411_fresh_same"]) > 4 and fnum(r["min_breakA_to_T"]) <= 311)

    # path classes
    out.append("## post_path classes (n / sum R / share of gross loss R)")
    for pname in ("CORE", "ALL"):
        prow = pops[pname]
        for y in YEARS + ["ALL"]:
            sel = [r for r in prow if y == "ALL" or r["year"] == y]
            loss = -sum(min(fnum(r["post_result_R"]), 0.0) for r in sel)
            parts = []
            for k in ("WIN", "STOP_FAST", "STOP_REACT", "STOP_SLOW", "TIMEOUT"):
                s = [r for r in sel if r["post_path"] == k]
                sr = sum(fnum(r["post_result_R"]) for r in s)
                sl = -sum(min(fnum(r["post_result_R"]), 0.0) for r in s)
                parts.append(f"{k} n{len(s)} sum{sr:+.0f} loss{100 * sl / loss:.1f}%")
            out.append(f"{pname} {y}: " + "; ".join(parts))
    out.append("")

    # tradable losing-share by side
    for pname in ("CORE", "ALL"):
        prow = pops[pname]
        tot = sum(fnum(r["post_result_R"]) for r in prow)
        s = sum(fnum(r["post_result_R"]) for r in prow if r["side"] == "SELL")
        out.append(f"{pname} total R {tot:+.1f}; SELL total R {s:+.1f}; BUY total R {tot - s:+.1f}")
    out.append("")
    vals = sorted(set(r["d1_trend_al"] for r in rows))
    out.append(f"d1_trend_al distinct values: {vals}")
    vals = sorted(set(r["b2_engulf"] for r in rows))
    out.append(f"b2_engulf distinct values: {vals}")

    txt = "\n".join(out)
    with open(os.path.join(D, "S_recheck.txt"), "w", encoding="utf-8") as f:
        f.write(txt + "\n")
    sys.stdout.write(txt + "\n")


if __name__ == "__main__":
    main()
