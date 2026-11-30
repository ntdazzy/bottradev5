"""Short structural stop study (lock 62). Modes: m1, ticks. Reads frozen data; writes only --out."""
import argparse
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
spec = importlib.util.spec_from_file_location("clean_driver", ROOT / "scripts/research-wave3-clean.py")
D = importlib.util.module_from_spec(spec)
spec.loader.exec_module(D)
LOCK = ROOT / "docs/research/62-wave3-short-stop-lock.json"
LOCK_SHA = "9a722e34d01a63ea0db7dd7c585a6792fac730321f48f2dfff00d8bb5e847a95"
OUT = ROOT / "local/wave3-shortstop-20261005"
PHASE43 = ROOT / "local/wave3-clean-20261002-final"
PHASE57 = ROOT / "local/wave3-h50-57/history-comparison/paired-trades.csv"
REFERENCE = {"m1": (685, 86.4405), "ticks": (140, 29.6293)}
TOLERANCE_R = .001
RISKS = (.05, .10)
M1_STRESSES = (W.BASE, W.ABS010)
TICK_STRESSES = (W.BASE, W.COMBINED, W.ABS010)
SOURCES = ("scripts/wave3_shortstop.py", "scripts/research-wave3-shortstop.py", "scripts/test-wave3-shortstop.py",
           "scripts/wave3_clean_engine.py", "scripts/wave3_clean_signals.py", "scripts/research-wave3-clean.py")


def verify(tick_dir=None):
    if D.sha(LOCK) != LOCK_SHA:
        raise RuntimeError("Short-stop lock changed")
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    inputs = {}
    for name, expected in lock["frozen_inputs"]["m1_bars"].items():
        inputs[str(S.BASE / name)] = D.sha(S.BASE / name)
        if inputs[str(S.BASE / name)] != expected:
            raise RuntimeError(f"Frozen M1 input changed: {name}")
    if tick_dir is not None:
        manifest = D.sha(tick_dir / "tick_manifest.csv")
        if manifest != lock["frozen_inputs"]["tick_manifest_sha256"]:
            raise RuntimeError("Tick manifest changed")
        inputs[str(tick_dir / "tick_manifest.csv")] = manifest
    return inputs


def load():
    bars, times, m5, sig, pivots, _ = D.load_source()
    cand = [s for s in sig if s["family_B"] and S.m4(s)]
    return bars, times, cand, pivots, W.M1Context.build(bars)


def provenance(inputs, started, extra):
    return {"lock": str(LOCK.relative_to(ROOT)), "lock_sha256": LOCK_SHA, "inputs": inputs,
            "sources": {p: D.sha(ROOT / p) for p in SOURCES},
            "references": {str(p.relative_to(ROOT)): D.sha(p) for p in
                           (PHASE43 / "m1_results.csv", PHASE43 / "m1_conservative.csv",
                            PHASE43 / "tick_results.csv", PHASE57)},
            "python": sys.version, "numpy": np.__version__, "platform": platform.platform(),
            "argv": sys.argv, "started_utc": started,
            "finished_utc": datetime.now(timezone.utc).isoformat(), **extra}


# ---------------------------------------------------------------- rows

def base_row(s, dec, model, stress):
    return {"signal_id": s["signal_id"], "side": s["side"], "year": s["year"],
            "month": S.ft(dec.entry_epoch)[:7] if dec.trade else s["entry_time"][:7],
            "variant": dec.variant, "model": model, "stress": stress.name, "decision": dec.decision,
            "signal_known_ms": S.pt(s["known_time"]) * 1000, "decision_ms": dec.decision_ms,
            "entry_epoch": dec.entry_epoch, "decision_entry": dec.entry if dec.trade else "",
            "initial_stop": dec.stop if dec.stop == dec.stop else "", "v1_stop": W.v1_stop(s),
            "decision_risk": W.direction(s) * (dec.entry - dec.stop) if dec.trade else "",
            "v0_risk": float(s["risk_price"]), "atr14_m5": float(s["atr14"]),
            "stop_source": dec.stop_source, "stop_pivot_time": S.ft(dec.stop_pivot_time) if dec.stop_pivot_time else "",
            "stop_pivot_known": S.ft(dec.stop_pivot_known) if dec.stop_pivot_known else ""}


def skipped_row(s, dec, model, stress, status=None):
    r = base_row(s, dec, model, stress)
    r.update(entry_ms="", exit_ms="", release_ms="", deadline_ms="", entry="", stop_distance="",
             status=status or dec.decision, R_H50="", R_whole2R="", exit_ms_whole2R="", status_whole2R="",
             hit2=0, hit2_ms=-1, mfe="", mae="", trail_updates=0, selected=0)
    return r


def check_whole(pos, whole):
    """Fraction changes payout only: same path until +2R, whole position then closes at +2R."""
    if pos.hit2_ms >= 0:
        ok = whole.status == "TARGET_2R" and whole.hit2_ms == pos.hit2_ms and whole.exit_ms == pos.hit2_ms
        ok = ok and whole.r == 1.0 * (2 - whole.exit_slip_r)
    else:
        ok = (whole.status, whole.r, whole.exit_ms, whole.hit2_ms) == (pos.status, pos.r, pos.exit_ms, -1)
    if not ok:
        raise AssertionError(("H50/whole path mismatch", pos.snapshot(), whole.snapshot()))


def trade_row(s, dec, model, stress, pos, whole, times, data_end_ms, missing=False):
    sig = {"signal_id": s["signal_id"], "side": s["side"], "year": s["year"],
           "entry_time": S.ft(dec.entry_epoch), "entry_epoch": dec.entry_epoch}
    r = base_row(s, dec, model, stress)
    a = E.result(sig, pos, times, model, data_end_ms)
    b = E.result(sig, whole, times, model, data_end_ms)
    if missing:
        a["status"], a["R"], b["R"] = "MISSING_TICK", "", ""
        a["release_ms"] = E.result(sig, None, times, model, data_end_ms)["release_ms"]
    r.update(entry_ms=a["entry_ms"], exit_ms=a["exit_ms"], release_ms=a["release_ms"], deadline_ms=a["deadline_ms"],
             entry=a["entry"], stop_distance=pos.risk if pos else "", status=a["status"],
             R_H50=a["R"], R_whole2R=b["R"] if a["R"] != "" else "", exit_ms_whole2R=b["exit_ms"],
             status_whole2R=b["status"], hit2=a["hit2"], hit2_ms=pos.hit2_ms if pos else -1,
             mfe=a["mfe"], mae=a["mae"], trail_updates=a["trail_updates"], selected=0)
    return r


# ---------------------------------------------------------------- summaries

def stats(rows):
    out = D.stats([{"R": r["R_H50"], "status": r["status"]} for r in rows])
    v = np.array([float(r["R_H50"]) for r in rows if r["R_H50"] != ""])
    w = [float(r["R_whole2R"]) for r in rows if r["R_whole2R"] != ""]
    eq = peak = dd = 0.
    for x in w:
        eq += x
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
    stops = np.array([float(r["stop_distance"]) for r in rows if r["stop_distance"] != ""])
    q = (lambda p: float(np.percentile(stops, p))) if len(stops) else (lambda p: None)
    out.update(ambiguous=sum(r["status"] == "AMBIGUOUS" for r in rows),
               missing_tick=sum(r["status"] == "MISSING_TICK" for r in rows),
               wins=int((v > 0).sum()), losses=int((v < 0).sum()),
               win_rate=float((v > 0).mean()) if len(v) else None,
               hit2=sum(int(r["hit2"]) for r in rows if r["R_H50"] != ""),
               sum_R_whole2R=sum(w), mean_R_whole2R=sum(w) / len(w) if w else None, DD_R_whole2R=dd,
               stop_distance={"n": len(stops), "mean": float(stops.mean()) if len(stops) else None,
                              "p10": q(10), "p25": q(25), "median": q(50), "p75": q(75), "p90": q(90),
                              "min": float(stops.min()) if len(stops) else None,
                              "max": float(stops.max()) if len(stops) else None},
               decisions=dict(Counter(r["decision"] for r in rows)))
    return out


def summary(rows):
    trades = [r for r in rows if r["decision"] in W.TRADE_DECISIONS and r["status"] != "INVALID_RISK_AT_FILL"]
    sm = {r["signal_id"]: {"entry_epoch": r["entry_epoch"]} for r in trades}
    selected, blocked = E.select_baskets(trades, sm)
    chosen = {r["signal_id"] for r in selected}
    for r in rows:
        r["selected"] = int(r["signal_id"] in chosen)
    years = sorted({r["year"] for r in rows})
    out = {"decisions": dict(Counter(r["decision"] for r in rows)),
           "statuses_all_rows": dict(Counter(r["status"] for r in rows)),
           "raw_trades": stats(trades), "one_basket": stats(selected), "blocked": len(blocked),
           "years": {y: stats([r for r in selected if r["year"] == y]) for y in years}, "sides": {}}
    for side in ("BUY", "SELL"):
        a = [r for r in selected if r["side"] == side]
        out["sides"][side] = {"decisions": dict(Counter(r["decision"] for r in rows if r["side"] == side)),
                              "all": stats(a), "years": {y: stats([r for r in a if r["year"] == y]) for y in years}}
    return out, selected


def money(selected):
    ordered = sorted(selected, key=lambda r: (int(r["entry_ms"]), r["signal_id"]))
    return {f"risk_{int(x * 100)}pct": W.money_sim(ordered, x) for x in RISKS}


def table_line(key, rep):
    o = rep["one_basket"]
    b, s = rep["sides"]["BUY"]["all"], rep["sides"]["SELL"]["all"]
    return {"group": key, "N": o["n"], "resolved": o["resolved"], "ambiguous": o["ambiguous"],
            "missing_tick": o["missing_tick"], "total_R": o["sum_R"], "mean_R": o["mean_R"],
            "DD_R": o["closed_trade_DD_R"], "win_rate": o["win_rate"], "hit2": o["hit2"],
            "median_stop": o["stop_distance"]["median"], "total_R_whole2R": o["sum_R_whole2R"],
            "BUY": [b["n"], b["resolved"], b["sum_R"], b["mean_R"]], "SELL": [s["n"], s["resolved"], s["sum_R"], s["mean_R"]],
            "decisions_all_candidates": rep["decisions"], "selected_decisions": o["decisions"]}


def write_group_outputs(out, prefix, groups, inputs, started, extra):
    reports, monies, table, allrows = {}, {}, [], []
    for key, rows in groups.items():
        reports[key], selected = summary(rows)
        monies[key] = money(selected)
        table.append(table_line(key, reports[key]))
        allrows.extend(rows)
    D.write(out / f"{prefix}_trades.csv", allrows)
    D.save_json(out / f"{prefix}_summary.json", {"table": table, "groups": reports, **extra})
    D.save_json(out / f"{prefix}_money.json", monies)
    D.save_json(out / f"{prefix}_provenance.json", provenance(inputs, started, {}))
    for line in table:
        print(json.dumps({k: line[k] for k in ("group", "N", "resolved", "ambiguous", "missing_tick", "total_R",
                                                "mean_R", "DD_R", "win_rate", "hit2", "median_stop")}), flush=True)
    for key, m in monies.items():
        print(key, json.dumps({k: (v["final_usc"], v["max_dd_pct"], v["taken"], v["skipped"], v["whole_0p01"])
                               for k, v in m.items()}), flush=True)


def write_decisions(out, prefix, cand, decisions):
    rows = []
    for s in cand:
        for v in W.VARIANTS:
            dec = decisions[s["signal_id"]][v]
            rows.append({k: x for k, x in base_row(s, dec, "", W.BASE).items() if k not in ("model", "stress")})
    D.write(out / f"{prefix}_decisions.csv", rows)


def reference_check(mode, rows, h70, frozen, phase57_model, extra_models=()):
    """V0 must reproduce Phase 57 H50 totals; H70 paths must equal Phase 43 per trade."""
    sel = [r for r in rows if r["selected"] and r["R_H50"] != ""]
    total = sum(float(r["R_H50"]) for r in sel)
    n_ref, total_ref = REFERENCE[mode]
    mismatches = []
    for model, items in h70.items():
        for sid, (status, R) in items.items():
            f = frozen[(model, sid)]
            if f["status"] != status or (R is None) != (f["R"] == "") or (R is not None and abs(R - float(f["R"])) > 1e-12):
                mismatches.append((model, sid, status, R, f["status"], f["R"]))
    sel_frozen = {sid for (model, sid), f in frozen.items() if model == phase57_model and f.get("selected") == "1"}
    p57 = {r["signal_id"]: float(r["R_H50"]) for r in D.read(PHASE57) if r["model"] == phase57_model}
    per_trade = max((abs(float(r["R_H50"]) - p57[r["signal_id"]]) for r in sel if r["signal_id"] in p57), default=0.)
    result = {"mode": mode, "N": len(sel), "total_R_H50": total, "reference_N": n_ref, "reference_total_R": total_ref,
              "abs_diff_R": abs(total - total_ref), "tolerance_R": TOLERANCE_R,
              "selected_equal_phase43": {r["signal_id"] for r in rows if r["selected"]} == sel_frozen,
              "selected_equal_phase57": {r["signal_id"] for r in sel} == set(p57),
              "max_per_trade_diff_vs_phase57_R_H50": per_trade, "h70_rows_checked": sum(len(x) for x in h70.values()),
              "h70_mismatches": len(mismatches), "h70_mismatch_examples": mismatches[:10], **dict(extra_models)}
    result["pass"] = bool(result["N"] == n_ref and result["abs_diff_R"] <= TOLERANCE_R and not mismatches
                          and result["selected_equal_phase43"] and result["selected_equal_phase57"])
    return result


# ---------------------------------------------------------------- M1 mode

def run_m1(out):
    started = datetime.now(timezone.utc).isoformat()
    t0 = time.perf_counter()
    out.mkdir(parents=True, exist_ok=True)
    if any((out / n).exists() for n in ("m1_trades.csv", "m1_summary.json", "v0_check_m1.json")):
        raise RuntimeError("M1 evidence exists; choose a new --out, never overwrite")
    inputs = verify()
    bars, times, cand, pivots, ctx = load()
    kt = [p.known for p in pivots]
    data_end_ms = (times[-1] + 60) * 1000
    decisions = {s["signal_id"]: W.decide_all(s, ctx) for s in cand}
    print("M1 candidates", len(cand), "decisions", round(time.perf_counter() - t0), "s", flush=True)

    def simulate(s, dec, stress, conservative, fractions=(.5, 1.)):
        j = bisect_left(times, dec.entry_epoch)
        if times[j] != dec.entry_epoch:
            raise AssertionError(("entry bar", s["signal_id"], dec.variant))
        trail = E.local_pivots(pivots, kt, dec.entry_epoch, dec.entry_epoch + 5 * 86400)
        res = []
        for f in fractions:
            pos = W.open_position(W.direction(s), dec.entry_epoch * 1000, dec.entry, dec.stop, f, stress)
            res.append(W.simulate_m1(pos, bars, times, j, trail, conservative))
        return res

    groups = {}

    def add(s, dec, stress, conservative):
        model = "M1_CONSERVATIVE" if conservative else "M1_APPROX"
        key = f"{model}|{dec.variant}|{stress.name}"
        if not dec.trade:
            groups.setdefault(key, []).append(skipped_row(s, dec, model, stress))
            return
        pos, whole = simulate(s, dec, stress, conservative)
        check_whole(pos, whole)
        groups.setdefault(key, []).append(trade_row(s, dec, model, stress, pos, whole, times, data_end_ms))

    # Acceptance first: V0 base (main + conservative) and its H70 parity, before any V1-V3 path.
    frozen = {}
    for name, model in (("m1_results.csv", "M1_APPROX"), ("m1_conservative.csv", "M1_CONSERVATIVE")):
        for r in D.read(PHASE43 / name):
            frozen[(model, r["signal_id"])] = r
    h70 = {"M1_APPROX": {}, "M1_CONSERVATIVE": {}}
    for s in cand:
        dec = decisions[s["signal_id"]]["V0_BASE"]
        if int(s["m1_entry_idx"]) != bisect_left(times, dec.entry_epoch):
            raise AssertionError(("V0 entry index", s["signal_id"]))
        for conservative in (False, True):
            add(s, dec, W.BASE, conservative)
            p = simulate(s, dec, W.BASE, conservative, (.7,))[0]
            r = E.result(s, p, times, "x", data_end_ms)
            h70["M1_CONSERVATIVE" if conservative else "M1_APPROX"][s["signal_id"]] = (
                r["status"], None if r["R"] == "" else float(r["R"]))
    main_rep, _ = summary(groups["M1_APPROX|V0_BASE|base"])
    cons_rep, _ = summary(groups["M1_CONSERVATIVE|V0_BASE|base"])
    check = reference_check("m1", groups["M1_APPROX|V0_BASE|base"], h70, frozen, "M1_APPROX",
                            {"conservative_N": cons_rep["one_basket"]["resolved"],
                             "conservative_total_R_H50": cons_rep["one_basket"]["sum_R"],
                             "main_DD_R_H50": main_rep["one_basket"]["closed_trade_DD_R"]})
    D.save_json(out / "v0_check_m1.json", check)
    print("V0_CHECK_M1", json.dumps({k: check[k] for k in ("pass", "N", "total_R_H50", "abs_diff_R", "h70_mismatches")}), flush=True)
    if not check["pass"]:
        raise SystemExit("V0 does not reproduce Phase 57/43; stopped before V1-V3 results")

    for ix, s in enumerate(cand):
        for v in W.VARIANTS:
            dec = decisions[s["signal_id"]][v]
            for stress in M1_STRESSES:
                for conservative in (False, True):
                    if v == "V0_BASE" and stress is W.BASE:
                        continue
                    add(s, dec, stress, conservative)
        if (ix + 1) % 200 == 0:
            print("M1", ix + 1, "/", len(cand), round(time.perf_counter() - t0), "s", flush=True)
    write_decisions(out, "m1", cand, decisions)
    order = [f"{m}|{v}|{st.name}" for m in ("M1_APPROX", "M1_CONSERVATIVE") for v in W.VARIANTS for st in M1_STRESSES]
    write_group_outputs(out, "m1", {k: groups[k] for k in order}, inputs, started,
                        {"candidates": len(cand), "v0_check": check, "seconds": time.perf_counter() - t0})


# ---------------------------------------------------------------- tick mode

def run_ticks(out, tick_dir):
    started = datetime.now(timezone.utc).isoformat()
    t0 = time.perf_counter()
    out.mkdir(parents=True, exist_ok=True)
    if any((out / n).exists() for n in ("tick_trades.csv", "tick_summary.json", "v0_check_ticks.json")):
        raise RuntimeError("Tick evidence exists; choose a new --out, never overwrite")
    inputs = verify(tick_dir)
    bars, times, cand, pivots, ctx = load()
    cand = [s for s in cand if s["year"] == "2026"]
    kt = [p.known for p in pivots]
    cutoff = (times[-1] + 60) * 1000 - 1
    decisions = {s["signal_id"]: W.decide_all(s, ctx) for s in cand}
    cache, poison = {}, Counter()

    def window(entry_epoch):
        begin = entry_epoch * 1000
        end = min(begin + 5 * W.DAY_MS, cutoff)
        if (begin, end) not in cache:
            cache.clear()
            q, missing_days = D.tick_window(tick_dir, begin, end)
            if len(q) and (np.any(np.diff(q["t"]) < 0) or np.any(q["bid"] <= 0) or np.any(q["ask"] < q["bid"])):
                raise RuntimeError(("Invalid tick ordering/quote", entry_epoch))
            cache[(begin, end)] = (q, missing_days, np.unique(q["t"] // 60000), end)
        return cache[(begin, end)]

    def simulate(s, dec, stress, fraction):
        q, missing_days, present, end = window(dec.entry_epoch)
        trail = E.local_pivots(pivots, kt, dec.entry_epoch, end // 1000)
        p, reason = W.simulate_ticks(W.direction(s), dec.entry_epoch * 1000, dec.stop, q, trail, fraction, stress)
        end_check = p.exit_ms if p and p.status != "ACTIVE" else min(end, p.deadline if p else end)
        missing_minutes = E.missing_tick_minutes(times, present, dec.entry_epoch, end_check)
        exit_day = datetime.fromtimestamp(end_check / 1000, timezone.utc).strftime("%Y%m%d")
        bad_day = any(S.ft(dec.entry_epoch)[:10].replace(".", "") <= d <= exit_day for d in missing_days)
        return p, reason, bool(len(missing_minutes) or bad_day or p is None), len(missing_minutes), len(q)

    groups = {}

    def add(s, dec, stress):
        model = "REAL_TICK_" + stress.name
        key = f"{model}|{dec.variant}|{stress.name}"
        if not dec.trade:
            groups.setdefault(key, []).append(skipped_row(s, dec, model, stress))
            return
        pos, reason, missing, missing_minutes, count = simulate(s, dec, stress, .5)
        if reason == "NONPOSITIVE_RISK":
            r = skipped_row(s, dec, model, stress, "INVALID_RISK_AT_FILL")
        else:
            whole = simulate(s, dec, stress, 1.)[0]
            if pos is not None:
                check_whole(pos, whole)
            r = trade_row(s, dec, model, stress, pos, whole, times, cutoff, missing)
            if pos is not None and stress is W.BASE:
                # Causality: quotes after the fill cannot change fill time, fill price or stop.
                q = window(dec.entry_epoch)[0]
                k = int(np.searchsorted(q["t"], dec.entry_epoch * 1000, side="left"))
                bad = q.copy()
                bad["bid"][k + 1:] *= 0.7
                bad["ask"][k + 1:] *= 1.3
                p2, _, _ = W.tick_open(W.direction(s), dec.entry_epoch * 1000, dec.stop, bad, .5, stress)
                if (p2.entry_ms, p2.entry, p2.initial_stop) != (pos.entry_ms, pos.entry, pos.initial_stop):
                    raise AssertionError(("tick poison", s["signal_id"], dec.variant))
                poison[dec.variant] += 1
        r.update(missing_minutes=missing_minutes, tick_count=count,
                 fill_delay_ms=(pos.entry_ms - dec.entry_epoch * 1000) if pos else "")
        groups.setdefault(key, []).append(r)

    frozen = {(r["model"], r["signal_id"]): r for r in D.read(PHASE43 / "tick_results.csv")
              if r["model"] in ("REAL_TICK_base", "REAL_TICK_combined")}
    h70 = {"REAL_TICK_base": {}, "REAL_TICK_combined": {}}
    for s in cand:
        dec = decisions[s["signal_id"]]["V0_BASE"]
        for stress in (W.BASE, W.COMBINED):
            add(s, dec, stress)
            p, _, missing, _, _ = simulate(s, dec, stress, .7)
            r = E.result(s, p, times, "x", cutoff)
            h70["REAL_TICK_" + stress.name][s["signal_id"]] = (
                "MISSING_TICK" if missing else r["status"], None if missing or r["R"] == "" else float(r["R"]))
    base_rep, _ = summary(groups["REAL_TICK_base|V0_BASE|base"])  # sets one-basket selection flags
    comb_rep, _ = summary(groups["REAL_TICK_combined|V0_BASE|combined"])
    check = reference_check("ticks", groups["REAL_TICK_base|V0_BASE|base"], h70, frozen, "REAL_TICK_base",
                            {"combined_N": comb_rep["one_basket"]["resolved"],
                             "combined_total_R_H50": comb_rep["one_basket"]["sum_R"],
                             "base_DD_R_H50": base_rep["one_basket"]["closed_trade_DD_R"]})
    D.save_json(out / "v0_check_ticks.json", check)
    print("V0_CHECK_TICKS", json.dumps({k: check[k] for k in ("pass", "N", "total_R_H50", "abs_diff_R",
                                                              "h70_mismatches")}), flush=True)
    if not check["pass"]:
        raise SystemExit("V0 does not reproduce Phase 57/43 on ticks; stopped before V1-V3 results")

    for ix, s in enumerate(cand):
        for v in W.VARIANTS:
            for stress in TICK_STRESSES:
                if v == "V0_BASE" and stress is not W.ABS010:
                    continue
                add(s, decisions[s["signal_id"]][v], stress)
        if (ix + 1) % 25 == 0:
            print("TICK", ix + 1, "/", len(cand), round(time.perf_counter() - t0), "s", flush=True)
    write_decisions(out, "tick", cand, decisions)
    order = [f"REAL_TICK_{st.name}|{v}|{st.name}" for v in W.VARIANTS for st in TICK_STRESSES]
    binaries = {p.name: D.sha(p) for p in sorted(tick_dir.glob("*.bin")) if p.stem.isdigit()}
    write_group_outputs(out, "tick", {k: groups[k] for k in order}, {**inputs, "tick_binaries": binaries}, started,
                        {"candidates": len(cand), "v0_check": check, "tick_poison_checked": dict(poison),
                         "seconds": time.perf_counter() - t0})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["m1", "ticks"])
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--tick-dir", type=Path, default=D.COMMON)
    args = parser.parse_args()
    if args.mode == "m1":
        run_m1(args.out)
    else:
        run_ticks(args.out, args.tick_dir)


if __name__ == "__main__":
    main()
