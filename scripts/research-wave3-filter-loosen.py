"""Filter-loosen study (lock 63). F4..F0 = Family B with fewer M4 indicator gates.

Engine: the lock-62 V0 path (previous same-side M5 pivot stop, E3 entry, H50, 24h, one basket),
imported read-only from wave3_shortstop / research-wave3-shortstop / frozen clean modules.
Modes: m1, ticks, report. Writes only into --out and never overwrites a file.
"""
import argparse
import calendar
import heapq
import importlib.util
import json
import platform
import sys
import time
from bisect import bisect_left
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import wave3_clean_engine as E
import wave3_clean_signals as S
import wave3_shortstop as W

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("shortstop_driver", ROOT / "scripts/research-wave3-shortstop.py")
R62 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(R62)
D = R62.D  # research-wave3-clean.py, loaded by the lock-62 driver

LOCK = ROOT / "docs/research/63-wave3-filter-loosen-lock.json"
LOCK_SHA_FILE = ROOT / "docs/research/63-wave3-filter-loosen-lock.sha256"
LOCK_SHA = "d96d80c53f44e05678e6e3568c635acd41fa2604d45302e24c8fb672759ce544"
OUT = ROOT / "local/wave3-filter-loosen-20261005"
REF62 = ROOT / "local/wave3-shortstop-20261005"
# Hashes recorded in the lock-62 provenance; the engine must be byte-identical to what round 62 ran.
FROZEN_SOURCES = {
    "scripts/wave3_shortstop.py": "eabfd2db48cf1826f46d9eca2cd45e2905831c72eba7c4ec817c3e6ef99dcd45",
    "scripts/research-wave3-shortstop.py": "b92ea62bbf41b940fde31100c2c6413c673a05f7afc68666fceaacefd95c570a",
    "scripts/test-wave3-shortstop.py": "20fda685676957d592e664fa75b720eb4267127e553edd6987ce4d0f4be522d1",
    "scripts/wave3_clean_engine.py": "a0e37bb5b56e2f9196ac1ea7c8311912a7a31608f84102b44000bbb69c80542a",
    "scripts/wave3_clean_signals.py": "fe42a0420aceedce2bf61acae003d460b531aaf44bf26a954cf36008fd9da06f",
    "scripts/research-wave3-clean.py": "ad5ada41249a1157b0288583c57d45678a12ee178a0bf461ab36acc2754ef4b4",
}
OWN_SOURCES = ("scripts/research-wave3-filter-loosen.py", "scripts/test-wave3-filter-loosen.py")

VARIANTS = ("F4_M4", "F3_NO_WIDTH", "F2_RSI_EMA", "F1_RSI", "F0_NONE")
REQUIRED = {"F4_M4": ("rsi", "ema", "bb_pos", "bb_width"), "F3_NO_WIDTH": ("rsi", "ema", "bb_pos"),
            "F2_RSI_EMA": ("rsi", "ema"), "F1_RSI": ("rsi",), "F0_NONE": ()}
RSI_MIN, BB_POS_MIN, BB_WIDTH_MIN = 65.0, .80, 4.50
RAW_F0_REFERENCE = 14538
REFERENCE = R62.REFERENCE          # {"m1": (685, 86.4405), "ticks": (140, 29.6293)}
TOLERANCE_R = R62.TOLERANCE_R      # 1e-3
RISKS = R62.RISKS                  # (0.05, 0.10)
M1_GROUPS = (("M1_APPROX", W.BASE), ("M1_APPROX", W.ABS010), ("M1_CONSERVATIVE", W.BASE),
             ("M1_CONSERVATIVE", W.ABS010))
TICK_STRESSES = (W.BASE, W.COMBINED, W.ABS010)
M1_MONEY_GROUPS = ("M1_APPROX|base", "M1_APPROX|abs_slip010")
M1_MONEY_PERIOD = ("2025-01-01", "2026-09-29")
COMPARE_FIELDS = ("entry_ms", "exit_ms", "release_ms", "entry", "stop_distance", "status", "R_H50", "R_whole2R",
                  "exit_ms_whole2R", "status_whole2R", "hit2", "selected")


# ---------------------------------------------------------------- filters

def gates(s):
    """The four M4 indicator gates, all read at the M5 confirming bar (known at decision time)."""
    return {"rsi": float(s["rsi_dir"]) >= RSI_MIN, "ema": int(s["ema_aligned"]) == 1,
            "bb_pos": float(s["bb_pos_dir"]) >= BB_POS_MIN, "bb_width": float(s["bb_width_atr"]) >= BB_WIDTH_MIN}


def passes(s, variant):
    g = gates(s)
    return all(g[k] for k in REQUIRED[variant])


def candidates(sig, variant):
    return [s for s in sig if int(s["family_B"]) == 1 and passes(s, variant)]


# ---------------------------------------------------------------- calendar / frequency

def day_of(epoch_s):
    return datetime.fromtimestamp(int(epoch_s), timezone.utc).strftime("%Y-%m-%d")


def trading_days(times):
    """Mon-Fri calendar dates (server time) that have at least one M1 bar."""
    days = np.unique(np.asarray(times, dtype=np.int64) // 86400)
    return [datetime.fromtimestamp(int(d) * 86400, timezone.utc).strftime("%Y-%m-%d") for d in days
            if datetime.fromtimestamp(int(d) * 86400, timezone.utc).weekday() < 5]


def frequency(rows, days, first, last):
    """rows: one-basket trades (entered, resolved or not); days: sorted trading days."""
    span = [d for d in days if first <= d <= last]
    span_set = set(span)
    entries = [d for d in (day_of(r["entry_epoch"]) for r in rows) if first <= d <= last]
    per_day = Counter(entries)
    best = run = 0
    best_range, run_start = (None, None), None
    for d in span:
        if per_day[d]:
            run = 0
            continue
        if run == 0:
            run_start = d
        run += 1
        if run > best:
            best, best_range = run, (run_start, d)
    with_trade = sum(1 for d in span if per_day[d])
    return {"first_day": first, "last_day": last, "trading_days": len(span), "trades": len(entries),
            "trades_on_sat_sun_or_no_data_day": sum(c for d, c in per_day.items() if d not in span_set),
            "trades_per_trading_day": len(entries) / len(span) if span else None,
            "days_with_trade": with_trade, "pct_days_with_trade": 100 * with_trade / len(span) if span else None,
            "longest_no_trade_run_days": best, "longest_run_from": best_range[0], "longest_run_to": best_range[1],
            "max_trades_one_day": max(per_day.values(), default=0)}


def year_periods(years):
    return {y: (f"{y}-01-01", f"{y}-12-31") for y in years}


# ---------------------------------------------------------------- money with month-end balances

def month_keys(first, last):
    y, m = int(first[:4]), int(first[5:7])
    out = []
    while (y, m) <= (int(last[:4]), int(last[5:7])):
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def month_end_ms(key):
    y, m = int(key[:4]), int(key[5:7])
    y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return calendar.timegm((y, m, 1, 0, 0, 0)) * 1000


def money_path(trades, risk, months, start=5000.0):
    """Same rules and order as wave3_shortstop.money_sim; adds balance at each month end (by exit time).
    Cross-checked against money_sim on every call."""
    ref = W.money_sim(trades, risk, start)
    balance, pending, events = start, [], []

    def settle(until_ms):
        nonlocal balance
        while pending and pending[0][0] <= until_ms:
            exit_ms, _, pnl = heapq.heappop(pending)
            balance += pnl
            events.append((exit_ms, balance))

    for seq, r in enumerate(trades):
        settle(int(r["entry_ms"]))
        if r["R_H50"] == "":
            continue
        _, units, mode = W.lot_units(balance, risk, float(r["stop_distance"]))
        if mode == "SKIP":
            continue
        whole = mode == "WHOLE_2R"
        pnl = float(r["R_whole2R"] if whole else r["R_H50"]) * float(r["stop_distance"]) * units
        heapq.heappush(pending, (int(r["exit_ms_whole2R"] if whole else r["exit_ms"]), seq, pnl))
    settle(2 ** 62)
    if balance != ref["final_usc"]:
        raise AssertionError(("money path differs from money_sim", balance, ref["final_usc"]))
    ends = [e[0] for e in events]
    path, prev, losing = {}, start, 0
    for key in months:
        k = bisect_left(ends, month_end_ms(key))
        end = events[k - 1][1] if k else start
        path[key] = {"end_usc": end, "pnl_usc": end - prev}
        losing += end < prev
        prev = end
    late = [e for e in events if e[0] >= month_end_ms(months[-1])] if months else []
    return {**ref, "final_usd": ref["final_usc"] / 100, "min_usd": ref["min_usc"] / 100,
            "months": path, "months_total": len(months), "losing_months": losing,
            "exits_after_last_month": len(late)}


def money_block(selected, first, last):
    rows = [r for r in selected if first <= day_of(int(r["entry_ms"]) // 1000) <= last]
    rows.sort(key=lambda r: (int(r["entry_ms"]), r["signal_id"]))
    months = month_keys(first, last)
    return {"period": [first, last], "trades_in_period": len(rows),
            **{f"risk_{int(x * 100)}pct": money_path(rows, x, months) for x in RISKS}}


# ---------------------------------------------------------------- shared helpers

class Log:
    def __init__(self, path):
        self.f = open(path, "x", encoding="utf-8")

    def __call__(self, *parts):
        line = " ".join(str(p) for p in parts)
        print(line, flush=True)
        self.f.write(line + "\n")
        self.f.flush()


def verify(tick_dir=None):
    if D.sha(LOCK) != LOCK_SHA or LOCK_SHA_FILE.read_text(encoding="utf-8").split()[0].lower() != LOCK_SHA:
        raise RuntimeError("Lock 63 changed")
    for rel, expected in FROZEN_SOURCES.items():
        if D.sha(ROOT / rel) != expected:
            raise RuntimeError(f"Frozen source changed: {rel}")
    return R62.verify(tick_dir)  # lock 62 sha, frozen M1 inputs, tick manifest


def guard(out, names):
    out.mkdir(parents=True, exist_ok=True)
    existing = [n for n in names if (out / n).exists()]
    if existing:
        raise RuntimeError(f"Evidence exists in {out}: {existing}; never overwrite")


def provenance(inputs, started, extra):
    refs = [REF62 / n for n in ("m1_trades.csv", "tick_trades.csv", "v0_check_m1.json", "v0_check_ticks.json")]
    return {"lock": str(LOCK.relative_to(ROOT)), "lock_sha256": LOCK_SHA, "lock62_sha256": R62.LOCK_SHA,
            "inputs": inputs, "frozen_sources": {p: D.sha(ROOT / p) for p in FROZEN_SOURCES},
            "own_sources": {p: D.sha(ROOT / p) for p in OWN_SOURCES if (ROOT / p).exists()},
            "references_62": {str(p.relative_to(ROOT)): D.sha(p) for p in refs},
            "python": sys.version, "numpy": np.__version__, "platform": platform.platform(),
            "argv": sys.argv, "started_utc": started, "finished_utc": datetime.now(timezone.utc).isoformat(), **extra}


def load_family_b():
    bars, times, m5, sig, pivots, ambiguous = D.load_source()
    bad = [s["signal_id"] for s in sig if passes(s, "F4_M4") != S.m4(s)]
    if bad:
        raise AssertionError(("F4 predicate differs from frozen S.m4", bad[:5]))
    fam = [s for s in sig if int(s["family_B"]) == 1]
    if len(fam) != RAW_F0_REFERENCE:
        raise AssertionError(("raw Family B count", len(fam), RAW_F0_REFERENCE))
    flags = {s["signal_id"]: {v: passes(s, v) for v in VARIANTS} for s in fam}
    for s in fam:  # nesting F4 c F3 c F2 c F1 c F0
        f = [flags[s["signal_id"]][v] for v in VARIANTS]
        if any(a and not b for a, b in zip(f, f[1:])):
            raise AssertionError(("variants not nested", s["signal_id"]))
    return bars, times, sig, fam, flags, pivots, ambiguous


def same(a, b):
    if str(a) == str(b):
        return True
    try:
        return abs(float(a) - float(b)) <= 1e-12
    except ValueError:
        return False


def compare_with_62(rows, ref_rows, mode, key):
    """rows: my F4 rows after one-basket selection; ref_rows: 62 V0 rows of the same model/stress."""
    mine = {r["signal_id"]: r for r in rows}
    ref = {r["signal_id"]: r for r in ref_rows}
    diffs = []
    for sid in sorted(set(mine) | set(ref)):
        if sid not in mine or sid not in ref:
            diffs.append((sid, "missing_in_" + ("mine" if sid not in mine else "62")))
            continue
        for f in COMPARE_FIELDS:
            if not same(mine[sid][f], ref[sid][f]):
                diffs.append((sid, f, mine[sid][f], ref[sid][f]))
    sel = [r for r in rows if r["selected"] and r["R_H50"] != ""]
    sel_ref = [r for r in ref_rows if r["selected"] == "1" and r["R_H50"] != ""]
    total, total_ref = sum(float(r["R_H50"]) for r in sel), sum(float(r["R_H50"]) for r in sel_ref)
    return {"mode": mode, "group": key, "rows": len(rows), "rows_62": len(ref_rows), "N": len(sel),
            "N_62": len(sel_ref), "total_R_H50": total, "total_R_H50_62": total_ref,
            "abs_diff_vs_62_R": abs(total - total_ref), "field_mismatches": len(diffs), "examples": diffs[:10]}


def f4_check(mode, checks, base_key, log):
    n_ref, total_ref = REFERENCE[mode]
    base = checks[base_key]
    result = {"mode": mode, "reference_N": n_ref, "reference_total_R": total_ref, "tolerance_R": TOLERANCE_R,
              "base_N": base["N"], "base_total_R_H50": base["total_R_H50"],
              "abs_diff_vs_reference_R": abs(base["total_R_H50"] - total_ref), "groups": checks}
    result["pass"] = bool(base["N"] == n_ref and result["abs_diff_vs_reference_R"] <= TOLERANCE_R
                          and all(c["field_mismatches"] == 0 and c["abs_diff_vs_62_R"] <= TOLERANCE_R
                                  and c["N"] == c["N_62"] for c in checks.values()))
    log("F4_CHECK_" + mode.upper(), json.dumps({k: result[k] for k in ("pass", "base_N", "base_total_R_H50",
                                                                      "abs_diff_vs_reference_R")}),
        json.dumps({k: (c["N"], round(c["total_R_H50"], 6), c["field_mismatches"]) for k, c in checks.items()}))
    return result


def variant_reports(groups, fam_ids, flags, days, years, freq_extra=()):
    """groups: key -> {signal_id: row}. Returns per variant/group summaries, selections, frequency."""
    reports, selections = {}, {}
    for v in VARIANTS:
        reports[v], selections[v] = {}, {}
        for key, by_id in groups.items():
            rows = [dict(by_id[sid]) for sid in fam_ids if flags[sid][v] and sid in by_id]
            rep, selected = R62.summary(rows)
            months = sorted({r["month"] for r in selected})
            rep["months"] = {m: R62.stats([r for r in selected if r["month"] == m]) for m in months}
            for side in ("BUY", "SELL"):
                a = [r for r in selected if r["side"] == side]
                rep["sides"][side]["months"] = {m: R62.stats([r for r in a if r["month"] == m]) for m in months}
            periods = {**year_periods(years), **dict(freq_extra)}
            rep["frequency"] = {name: frequency(selected, days, a, b) for name, (a, b) in periods.items()}
            rep["candidates"] = len(rows)
            reports[v][key] = rep
            selections[v][key] = selected
    return reports, selections


def table_line(variant, key, rep):
    o, b, s = rep["one_basket"], rep["sides"]["BUY"]["all"], rep["sides"]["SELL"]["all"]
    return {"variant": variant, "group": key, "candidates": rep["candidates"], "N_selected": o["n"],
            "resolved": o["resolved"], "ambiguous": o["ambiguous"], "missing_tick": o["missing_tick"],
            "mean_R": o["mean_R"], "total_R": o["sum_R"], "DD_R": o["closed_trade_DD_R"], "win_rate": o["win_rate"],
            "BUY": [b["resolved"], b["sum_R"], b["mean_R"]], "SELL": [s["resolved"], s["sum_R"], s["mean_R"]],
            "years_total_R": {y: x["sum_R"] for y, x in rep["years"].items()},
            "years_resolved": {y: x["resolved"] for y, x in rep["years"].items()}}


def write_master(out, name, groups, flags, selections):
    rows = []
    for key, by_id in groups.items():
        for sid, r in by_id.items():
            row = {"group": key, **{k: x for k, x in r.items() if k != "selected"}}
            row.update({"pass_" + v: int(flags[sid][v]) for v in VARIANTS})
            rows.append(row)
    chosen = {(v, key): {r["signal_id"] for r in sel} for v, d in selections.items() for key, sel in d.items()}
    for row in rows:
        row.update({"sel_" + v: int(row["signal_id"] in chosen[(v, row["group"])]) for v in VARIANTS})
    D.write(out / name, rows)


# ---------------------------------------------------------------- M1 mode

def run_m1(out):
    started = datetime.now(timezone.utc).isoformat()
    t0 = time.perf_counter()
    guard(out, ("m1_run.log", "m1_trades.csv", "m1_summary.json", "m1_money.json", "f4_check_m1.json",
                "m1_provenance.json"))
    log = Log(out / "m1_run.log")
    inputs = verify()
    bars, times, sig, fam, flags, pivots, ambiguous = load_family_b()
    kt = [p.known for p in pivots]
    data_end_ms = (times[-1] + 60) * 1000
    counts = {v: sum(flags[s["signal_id"]][v] for s in fam) for v in VARIANTS}
    log("signals", len(sig), "family_B", len(fam), "candidates", json.dumps(counts),
        "load", round(time.perf_counter() - t0), "s")
    groups = {f"{m}|{st.name}": {} for m, st in M1_GROUPS}

    def simulate(s):
        dec = W.decide_v0(s)
        j = bisect_left(times, dec.entry_epoch)
        if times[j] != dec.entry_epoch or j != int(s["m1_entry_idx"]):
            raise AssertionError(("entry bar", s["signal_id"]))
        trail = E.local_pivots(pivots, kt, dec.entry_epoch, dec.entry_epoch + 5 * 86400)
        for model, stress in M1_GROUPS:
            res = []
            for fraction in (.5, 1.):
                pos = W.open_position(W.direction(s), dec.entry_epoch * 1000, dec.entry, dec.stop, fraction, stress)
                res.append(W.simulate_m1(pos, bars, times, j, trail, model == "M1_CONSERVATIVE"))
            R62.check_whole(*res)
            groups[f"{model}|{stress.name}"][s["signal_id"]] = R62.trade_row(s, dec, model, stress, *res, times,
                                                                              data_end_ms)

    # Acceptance first: F4 must equal the round-62 V0 rows before any F0-F3 outcome is computed.
    f4 = [s for s in fam if flags[s["signal_id"]]["F4_M4"]]
    for s in f4:
        simulate(s)
    ref = D.read(REF62 / "m1_trades.csv")
    checks = {}
    for key, by_id in groups.items():
        model, stress = key.split("|")
        rows = [dict(r) for r in by_id.values()]
        R62.summary(rows)
        checks[key] = compare_with_62(rows, [r for r in ref if r["model"] == model and r["variant"] == "V0_BASE"
                                             and r["stress"] == stress], "m1", key)
    check = f4_check("m1", checks, "M1_APPROX|base", log)
    D.save_json(out / "f4_check_m1.json", check)
    if not check["pass"]:
        raise SystemExit("F4 does not reproduce round 62 V0 on M1; stopped before F0-F3 results")

    rest = [s for s in fam if not flags[s["signal_id"]]["F4_M4"]]
    for ix, s in enumerate(rest):
        simulate(s)
        if (ix + 1) % 2000 == 0:
            log("M1", ix + 1, "/", len(rest), round(time.perf_counter() - t0), "s")
    fam_ids = [s["signal_id"] for s in fam]
    days = trading_days(times)
    years = sorted({s["year"] for s in fam})
    reports, selections = variant_reports(groups, fam_ids, flags, days, years,
                                          {"money_period_2025_2026": M1_MONEY_PERIOD,
                                           "all_2023_2026": (days[0], days[-1])})
    money = {v: {key: money_block(selections[v][key], *M1_MONEY_PERIOD) for key in M1_MONEY_GROUPS}
             for v in VARIANTS}
    table = [table_line(v, key, reports[v][key]) for v in VARIANTS for key in groups]
    write_master(out, "m1_trades.csv", groups, flags, selections)
    D.save_json(out / "m1_summary.json", {"table": table, "reports": reports, "candidates": counts,
                                          "family_B": len(fam), "signals": len(sig),
                                          "dual_pivots_skipped": ambiguous, "trading_days_all": len(days),
                                          "f4_check": check["pass"], "seconds": time.perf_counter() - t0})
    D.save_json(out / "m1_money.json", money)
    D.save_json(out / "m1_provenance.json", provenance(inputs, started, {"seconds": time.perf_counter() - t0}))
    for line in table:
        log(json.dumps({k: line[k] for k in ("variant", "group", "N_selected", "resolved", "ambiguous",
                                              "total_R", "mean_R", "DD_R", "win_rate")}))
    for v in VARIANTS:
        log(v, json.dumps({key: {r: (round(m[r]["final_usd"], 2), round(m[r]["max_dd_pct"], 2),
                                     m[r]["losing_months"], m[r]["taken"], m[r]["skipped"])
                                 for r in ("risk_5pct", "risk_10pct")} for key, m in money[v].items()}))
    log("done", round(time.perf_counter() - t0), "s")


# ---------------------------------------------------------------- tick mode

def tick_day_ok(tick_dir, day):
    name = day.replace("-", "")
    return (tick_dir / f"{name}.bin").exists() and (tick_dir / f"{name}.ok").exists()


def run_ticks(out, tick_dir):
    started = datetime.now(timezone.utc).isoformat()
    t0 = time.perf_counter()
    guard(out, ("tick_run.log", "tick_trades.csv", "tick_summary.json", "tick_money.json", "f4_check_ticks.json",
                "tick_provenance.json"))
    log = Log(out / "tick_run.log")
    inputs = verify(tick_dir)
    bars, times, sig, fam, flags, pivots, _ = load_family_b()
    fam = [s for s in fam if s["year"] == "2026"]
    kt = [p.known for p in pivots]
    cutoff = (times[-1] + 60) * 1000 - 1
    counts = {v: sum(flags[s["signal_id"]][v] for s in fam) for v in VARIANTS}
    log("2026 family_B", len(fam), "candidates", json.dumps(counts), "load", round(time.perf_counter() - t0), "s")
    cache, poison, coverage_rows = {}, Counter(), {}

    def window(entry_epoch):  # same as lock-62 run_ticks
        begin = entry_epoch * 1000
        end = min(begin + 5 * W.DAY_MS, cutoff)
        if (begin, end) not in cache:
            cache.clear()
            q, missing_days = D.tick_window(tick_dir, begin, end)
            if len(q) and (np.any(np.diff(q["t"]) < 0) or np.any(q["bid"] <= 0) or np.any(q["ask"] < q["bid"])):
                raise RuntimeError(("Invalid tick ordering/quote", entry_epoch))
            cache[(begin, end)] = (q, missing_days, np.unique(q["t"] // 60000), end)
        return cache[(begin, end)]

    def simulate(s, dec, stress, fraction):  # same as lock-62 run_ticks
        q, missing_days, present, end = window(dec.entry_epoch)
        trail = E.local_pivots(pivots, kt, dec.entry_epoch, end // 1000)
        p, reason = W.simulate_ticks(W.direction(s), dec.entry_epoch * 1000, dec.stop, q, trail, fraction, stress)
        end_check = p.exit_ms if p and p.status != "ACTIVE" else min(end, p.deadline if p else end)
        missing_minutes = E.missing_tick_minutes(times, present, dec.entry_epoch, end_check)
        exit_day = datetime.fromtimestamp(end_check / 1000, timezone.utc).strftime("%Y%m%d")
        bad_day = any(S.ft(dec.entry_epoch)[:10].replace(".", "") <= d <= exit_day for d in missing_days)
        return p, reason, bool(len(missing_minutes) or bad_day or p is None), len(missing_minutes), len(q)

    groups = {f"REAL_TICK_{st.name}|{st.name}": {} for st in TICK_STRESSES}

    def add(s):
        dec = W.decide_v0(s)
        q, missing_days, _, _ = window(dec.entry_epoch)
        coverage_rows[s["signal_id"]] = {"entry_day_exported": tick_day_ok(tick_dir, day_of(dec.entry_epoch)),
                                         "window_missing_days": len(missing_days)}
        for stress in TICK_STRESSES:
            model = "REAL_TICK_" + stress.name
            pos, reason, missing, missing_minutes, count = simulate(s, dec, stress, .5)
            if reason == "NONPOSITIVE_RISK":
                r = R62.skipped_row(s, dec, model, stress, "INVALID_RISK_AT_FILL")
            else:
                whole = simulate(s, dec, stress, 1.)[0]
                if pos is not None:
                    R62.check_whole(pos, whole)
                r = R62.trade_row(s, dec, model, stress, pos, whole, times, cutoff, missing)
                if pos is not None and stress is W.BASE:
                    # Causality: quotes after the fill cannot change fill time, fill price or stop.
                    k = int(np.searchsorted(q["t"], dec.entry_epoch * 1000, side="left"))
                    bad = q.copy()
                    bad["bid"][k + 1:] *= 0.7
                    bad["ask"][k + 1:] *= 1.3
                    p2, _, _ = W.tick_open(W.direction(s), dec.entry_epoch * 1000, dec.stop, bad, .5, stress)
                    if (p2.entry_ms, p2.entry, p2.initial_stop) != (pos.entry_ms, pos.entry, pos.initial_stop):
                        raise AssertionError(("tick poison", s["signal_id"]))
                    poison["checked"] += 1
            r.update(missing_minutes=missing_minutes, tick_count=count,
                     fill_delay_ms=(pos.entry_ms - dec.entry_epoch * 1000) if pos else "")
            groups[f"{model}|{stress.name}"][s["signal_id"]] = r

    f4 = [s for s in fam if flags[s["signal_id"]]["F4_M4"]]
    for s in f4:
        add(s)
    ref = D.read(REF62 / "tick_trades.csv")
    checks = {}
    for key, by_id in groups.items():
        model, stress = key.split("|")
        rows = [dict(r) for r in by_id.values()]
        R62.summary(rows)
        checks[key] = compare_with_62(rows, [r for r in ref if r["model"] == model and r["variant"] == "V0_BASE"
                                             and r["stress"] == stress], "ticks", key)
    check = f4_check("ticks", checks, "REAL_TICK_base|base", log)
    D.save_json(out / "f4_check_ticks.json", check)
    if not check["pass"]:
        raise SystemExit("F4 does not reproduce round 62 V0 on ticks; stopped before F0-F3 results")

    rest = [s for s in fam if not flags[s["signal_id"]]["F4_M4"]]
    for ix, s in enumerate(rest):
        add(s)
        if (ix + 1) % 100 == 0:
            log("TICK", ix + 1, "/", len(rest), round(time.perf_counter() - t0), "s")
    fam_ids = [s["signal_id"] for s in fam]
    days = trading_days(times)
    reports, selections = variant_reports(groups, fam_ids, flags, days, ["2026"])
    coverage = {}
    for v in VARIANTS:
        ids = [sid for sid in fam_ids if flags[sid][v]]
        entry_days = {day_of(int(groups["REAL_TICK_base|base"][sid]["entry_epoch"])) for sid in ids}
        coverage[v] = {"candidates_2026": len(ids), "candidate_entry_days": len(entry_days),
                       "entry_days_without_exported_ticks": sorted(d for d in entry_days if not tick_day_ok(tick_dir, d)),
                       "candidates_entry_day_not_exported": sum(not coverage_rows[sid]["entry_day_exported"] for sid in ids),
                       "candidates_window_touches_unexported_day": sum(coverage_rows[sid]["window_missing_days"] > 0
                                                                       for sid in ids),
                       "missing_tick_rows": {key: sum(g[sid]["status"] == "MISSING_TICK" for sid in ids)
                                             for key, g in groups.items()},
                       "invalid_risk_at_fill_rows": {key: sum(g[sid]["status"] == "INVALID_RISK_AT_FILL" for sid in ids)
                                                     for key, g in groups.items()},
                       "missing_tick_selected": {key: reports[v][key]["one_basket"]["missing_tick"] for key in groups}}
    money = {v: {key: money_block(selections[v][key], "2026-01-01", "2026-09-29") for key in groups}
             for v in VARIANTS}
    table = [table_line(v, key, reports[v][key]) for v in VARIANTS for key in groups]
    write_master(out, "tick_trades.csv", groups, flags, selections)
    D.save_json(out / "tick_summary.json", {"table": table, "reports": reports, "candidates": counts,
                                            "family_B_2026": len(fam), "tick_coverage": coverage,
                                            "tick_poison_checked": dict(poison), "f4_check": check["pass"],
                                            "seconds": time.perf_counter() - t0})
    D.save_json(out / "tick_money.json", money)
    binaries = {p.name: D.sha(p) for p in sorted(tick_dir.glob("*.bin")) if p.stem.isdigit()}
    D.save_json(out / "tick_provenance.json", provenance({**inputs, "tick_binaries": binaries}, started,
                                                         {"seconds": time.perf_counter() - t0}))
    for line in table:
        log(json.dumps({k: line[k] for k in ("variant", "group", "N_selected", "resolved", "missing_tick",
                                              "total_R", "mean_R", "DD_R", "win_rate")}))
    log("coverage", json.dumps({v: {k: c[k] for k in ("candidates_2026", "candidate_entry_days",
                                                      "candidates_window_touches_unexported_day",
                                                      "missing_tick_rows")} for v, c in coverage.items()}))
    for v in VARIANTS:
        log(v, json.dumps({key: {r: (round(m[r]["final_usd"], 2), round(m[r]["max_dd_pct"], 2),
                                     m[r]["losing_months"], m[r]["taken"], m[r]["skipped"])
                                 for r in ("risk_5pct", "risk_10pct")} for key, m in money[v].items()}))
    log("done", round(time.perf_counter() - t0), "s")


# ---------------------------------------------------------------- compact tables

def run_report(out):
    guard(out, ("report_tables.json",))
    m1s = json.loads((out / "m1_summary.json").read_text(encoding="utf-8"))
    tks = json.loads((out / "tick_summary.json").read_text(encoding="utf-8"))
    m1m = json.loads((out / "m1_money.json").read_text(encoding="utf-8"))
    tkm = json.loads((out / "tick_money.json").read_text(encoding="utf-8"))
    freq, rtab, money = {}, {}, {}
    for v in VARIANTS:
        fm = m1s["reports"][v]["M1_APPROX|base"]["frequency"]
        ft = tks["reports"][v]["REAL_TICK_base|base"]["frequency"]
        freq[v] = {"M1_" + y: fm[y] for y in ("2023", "2024", "2025", "2026")}
        freq[v]["M1_2025_2026"] = fm["money_period_2025_2026"]
        freq[v]["TICK_2026"] = ft["2026"]
        rtab[v] = {}
        for src in (m1s, tks):
            for key, rep in src["reports"][v].items():
                o = rep["one_basket"]
                rtab[v][key] = {"candidates": rep["candidates"], "N_selected": o["n"], "N_resolved": o["resolved"],
                                "ambiguous": o["ambiguous"], "missing_tick": o["missing_tick"], "mean_R": o["mean_R"],
                                "total_R": o["sum_R"], "DD_R": o["closed_trade_DD_R"], "win_rate": o["win_rate"],
                                "BUY_R": rep["sides"]["BUY"]["all"]["sum_R"],
                                "BUY_N": rep["sides"]["BUY"]["all"]["resolved"],
                                "SELL_R": rep["sides"]["SELL"]["all"]["sum_R"],
                                "SELL_N": rep["sides"]["SELL"]["all"]["resolved"],
                                "years_R": {y: x["sum_R"] for y, x in rep["years"].items()},
                                "years_N": {y: x["resolved"] for y, x in rep["years"].items()},
                                "months_R_2025_2026": {m: x["sum_R"] for m, x in rep["months"].items()
                                                       if m[:4] in ("2025", "2026")}}
        money[v] = {}
        for src, tag in ((m1m, "M1_2025-01..2026-09"), (tkm, "TICK_2026")):
            for key, block in src[v].items():
                for risk in ("risk_5pct", "risk_10pct"):
                    m = block[risk]
                    money[v][f"{tag}|{key}|{risk}"] = {
                        "trades_in_period": block["trades_in_period"], "taken": m["taken"], "skipped": m["skipped"],
                        "whole_0p01": m["whole_0p01"], "final_usd": m["final_usd"], "max_dd_pct": m["max_dd_pct"],
                        "min_usd": m["min_usd"], "losing_months": m["losing_months"],
                        "months_total": m["months_total"],
                        "month_end_usd": {k: x["end_usc"] / 100 for k, x in m["months"].items()}}
    D.save_json(out / "report_tables.json", {"frequency": freq, "r_table": rtab, "money": money})
    print(json.dumps({"frequency": freq}, indent=1))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["m1", "ticks", "report"])
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--tick-dir", type=Path, default=D.COMMON)
    args = parser.parse_args()
    if args.mode == "m1":
        run_m1(args.out)
    elif args.mode == "ticks":
        run_ticks(args.out, args.tick_dir)
    else:
        run_report(args.out)


if __name__ == "__main__":
    main()
