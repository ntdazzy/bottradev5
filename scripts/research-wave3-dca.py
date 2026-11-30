"""DCA study (lock 64). Modes: m1, ticks. Reads frozen data; writes only --out, never overwrites.

V0 path, selection and the round-62 money model are reused read-only from wave3_shortstop and
research-wave3-shortstop.py. Before any DCA number is written, V0_NO_DCA must reproduce the
round-62 V0 money (5%/10%) and every DCA basket must exit exactly like V0; otherwise it stops.
"""
import argparse
import copy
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
import wave3_dca as X

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("shortstop_driver", ROOT / "scripts/research-wave3-shortstop.py")
R62 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(R62)
D = R62.D
LOCK = ROOT / "docs/research/64-wave3-dca-lock.json"
LOCK_SHA = "9cbfbb2c249f8add70dd1a53f322d7393d514fede2ee670523677561c3d5c67b"
OUT = ROOT / "local/wave3-dca-20261005"
R62_DIR = ROOT / "local/wave3-shortstop-20261005"
FROZEN_SOURCES = {  # hashes recorded in round-62 tick provenance (sources of the verified V0 path)
    "scripts/wave3_shortstop.py": "eabfd2db48cf1826f46d9eca2cd45e2905831c72eba7c4ec817c3e6ef99dcd45",
    "scripts/research-wave3-shortstop.py": "b92ea62bbf41b940fde31100c2c6413c673a05f7afc68666fceaacefd95c570a",
    "scripts/wave3_clean_engine.py": "a0e37bb5b56e2f9196ac1ea7c8311912a7a31608f84102b44000bbb69c80542a",
    "scripts/wave3_clean_signals.py": "fe42a0420aceedce2bf61acae003d460b531aaf44bf26a954cf36008fd9da06f",
    "scripts/research-wave3-clean.py": "ad5ada41249a1157b0288583c57d45678a12ee178a0bf461ab36acc2754ef4b4",
}
R62_OUTPUTS = {
    "m1_money.json": "c016fa5d8e9595ef81d7ecc366569b7604ae49ca5cd4564699a37fc07f95a50c",
    "tick_money.json": "5417d148b5893a34c44ef5604d8125c4b5ac12bfad4dcdbc649ffc9854941f68",
    "m1_trades.csv": "052efaeab234a0a6dac21e656e587c4e2ebf685bd7666d575830d77e0c9c12b3",
    "tick_trades.csv": "30a444bf794b6c5fb353e205ae60f0946b66b5ba53c8bd0727d21660bb380dbb",
}
OWN_SOURCES = ("scripts/wave3_dca.py", "scripts/research-wave3-dca.py", "scripts/test-wave3-dca.py")
RISKS = (.05, .10)
M1_STRESSES = (W.BASE, W.ABS010)
TICK_STRESSES = (W.BASE, W.COMBINED, W.ABS010)
M1_PERIODS = {  # entry time [start, end) UTC; each period is a fresh 5,000 USC account
    "M1_2025-01_2026-09": ("2025.01.01 00:00:00", "2026.09.30 00:00:00", "2025-01", "2026-09"),
    "M1_2023_2024": ("2023.01.01 00:00:00", "2025.01.01 00:00:00", "2023-01", "2024-12"),
    "M1_2023_2026_full": ("2023.01.01 00:00:00", "2026.09.30 00:00:00", "2023-01", "2026-09"),
}
TICK_PERIODS = {"TICK_2026": ("2026.01.01 00:00:00", "2027.01.01 00:00:00", "2026-01", "2026-09")}
MONEY_KEYS = ("final_usc", "peak_usc", "min_usc", "max_dd_usc", "max_dd_pct", "taken", "skipped", "unresolved",
              "wins", "losses")


def verify(tick_dir=None):
    if D.sha(LOCK) != LOCK_SHA:
        raise RuntimeError("DCA lock changed")
    inputs = R62.verify(tick_dir)  # lock 62 hash, frozen M1 inputs, tick manifest
    for p, h in FROZEN_SOURCES.items():
        if D.sha(ROOT / p) != h:
            raise RuntimeError(f"Verified source changed: {p}")
    for name, h in R62_OUTPUTS.items():
        if D.sha(R62_DIR / name) != h:
            raise RuntimeError(f"Round-62 evidence changed: {name}")
    return inputs


def load():
    bars, times, m5, sig, pivots, _ = D.load_source()
    cand = [s for s in sig if s["family_B"] and S.m4(s)]
    return bars, times, cand, pivots


def provenance(inputs, started, extra):
    return {"lock": str(LOCK.relative_to(ROOT)), "lock_sha256": LOCK_SHA, "inputs": inputs,
            "verified_sources": FROZEN_SOURCES, "own_sources": {p: D.sha(ROOT / p) for p in OWN_SOURCES},
            "round62_outputs": {str((R62_DIR / n).relative_to(ROOT)): h for n, h in R62_OUTPUTS.items()},
            "python": sys.version, "numpy": np.__version__, "platform": platform.platform(),
            "argv": sys.argv, "started_utc": started, "finished_utc": datetime.now(timezone.utc).isoformat(), **extra}


def refuse_overwrite(out, prefix):
    names = [f"{prefix}_{n}" for n in ("trades.csv", "summary.json", "money.json", "checks.json", "provenance.json")]
    if any((out / n).exists() for n in names):
        raise RuntimeError(f"{prefix} evidence exists in {out}; choose a new --out, never overwrite")
    out.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------- per-signal record

class Book:
    """V0 reference rows (round-62 format) and the DCA baskets for one model/stress group."""

    def __init__(self, key):
        self.key = key
        self.ref = {}        # signal_id -> round-62 trade row (V0, H50 + whole)
        self.dca = {}        # signal_id -> variant -> dict(pos, plan, fills, outcome)
        self.mismatch = []   # DCA basket path differs from V0

    def add(self, s, ref_row, pos_ref, variants):
        sid = s["signal_id"]
        self.ref[sid] = ref_row
        resolved = ref_row["R_H50"] != ""
        self.dca[sid] = {}
        for v, (pos, plan, fills) in variants.items():
            if pos_ref is None or pos is None:
                if (pos_ref is None) != (pos is None):
                    self.mismatch.append((sid, v, "open"))
                self.dca[sid][v] = {"pos": None, "plan": None, "fills": [], "outcome": None}
                continue
            if pos.v0_snapshot() != pos_ref.snapshot():
                self.mismatch.append((sid, v, pos.exit_ms, pos_ref.exit_ms, pos.status, pos_ref.status))
            o = X.outcome(pos, plan, fills) if resolved else None
            self.dca[sid][v] = {"pos": pos, "plan": plan, "fills": fills, "outcome": o}


def in_period(row, period):
    a, b = (S.pt(x) for x in period[:2])
    return a <= int(row["entry_epoch"]) < b


def select(book, period):
    trades = [r for r in book.ref.values() if in_period(r, period) and r["status"] != "INVALID_RISK_AT_FILL"]
    sm = {r["signal_id"]: {"entry_epoch": r["entry_epoch"]} for r in trades}
    selected, blocked = E.select_baskets(trades, sm)
    return sorted(selected, key=lambda r: (int(r["entry_ms"]), r["signal_id"])), blocked


def money_rows(book, selected, variant):
    return [{"entry_ms": r["entry_ms"], "side": r["side"], "year": r["year"],
             "outcome": book.dca[r["signal_id"]][variant]["outcome"]} for r in selected]


# ---------------------------------------------------------------- reproduction / acceptance

def reproduce(book, key62, money62):
    """V0_NO_DCA money (full period) vs round-62 money recomputed now and as stored on disk."""
    rows = [copy.copy(r) for r in book.ref.values()]
    _, selected62 = R62.summary(rows)
    recomputed = R62.money(selected62)
    sel, _ = select(book, M1_PERIODS["M1_2023_2026_full"] if key62.startswith("M1") else TICK_PERIODS["TICK_2026"])
    out = {"group": key62, "selected_N": len(sel), "selected_equal_round62_rule":
           [r["signal_id"] for r in sel] == [r["signal_id"] for r in sorted(selected62, key=lambda r: (int(r["entry_ms"]), r["signal_id"]))],
           "risks": {}}
    ok = out["selected_equal_round62_rule"]
    for risk in RISKS:
        k = f"risk_{int(risk * 100)}pct"
        mine = X.money_sim(money_rows(book, sel, "V0_NO_DCA"), risk)
        stored, again = money62[key62][k], recomputed[k]
        line = {"dca_V0": {m: mine[m] for m in MONEY_KEYS}, "round62_stored": {m: stored[m] for m in MONEY_KEYS},
                "round62_recomputed_equal_stored": all(again[m] == stored[m] for m in MONEY_KEYS),
                "max_abs_diff_usc": max(abs(mine[m] - stored[m]) for m in ("final_usc", "peak_usc", "min_usc", "max_dd_usc")),
                "max_dd_pct_diff": abs(mine["max_dd_pct"] - stored["max_dd_pct"]),
                "counts_equal": all(mine[m] == stored[m] for m in ("taken", "skipped", "unresolved", "wins", "losses"))
                and mine["even"] == stored["h50"] and mine["one_unit"] == stored["whole_0p01"],
                "sides_equal": all(abs(mine["sides"][x]["pnl_usc"] - stored["sides"][x]["pnl_usc"]) <= 1e-6 for x in ("BUY", "SELL")),
                "years_equal": all(abs(mine["years"][y]["pnl_usc"] - stored["years"][y]["pnl_usc"]) <= 1e-6 for y in stored["years"])}
        line["pass"] = bool(line["round62_recomputed_equal_stored"] and line["max_abs_diff_usc"] <= 1e-6
                            and line["max_dd_pct_diff"] <= 1e-9 and line["counts_equal"] and line["sides_equal"]
                            and line["years_equal"])
        ok = ok and line["pass"]
        out["risks"][k] = line
    out["pass"] = bool(ok)
    return out


def per_trade_vs_round62(book, csv_rows, model, stress):
    """V0 reference rows equal the round-62 V0_BASE rows (R, exit, status, release)."""
    old = {r["signal_id"]: r for r in csv_rows if r["variant"] == "V0_BASE" and r["model"] == model and r["stress"] == stress}
    bad = []
    for sid, r in book.ref.items():
        o = old.get(sid)
        if o is None:
            bad.append((sid, "missing"))
            continue
        for f in ("R_H50", "R_whole2R", "exit_ms", "release_ms", "entry_ms", "stop_distance"):
            a, b = r[f], o[f]
            if (a == "") != (b == "") or (a != "" and float(a) != float(b)):
                bad.append((sid, f, a, b))
        if r["status"] != o["status"]:
            bad.append((sid, "status", r["status"], o["status"]))
    return {"rows": len(book.ref), "round62_rows": len(old), "mismatches": len(bad), "examples": bad[:10],
            "pass": not bad and len(old) == len(book.ref)}


def exit_check(book):
    n = sum(len(v) for v in book.dca.values())
    return {"baskets_checked": n, "mismatches": len(book.mismatch), "examples": book.mismatch[:10],
            "pass": not book.mismatch}


# ---------------------------------------------------------------- reporting

def r_stats(vals):
    v = np.array(vals, dtype=float)
    eq = peak = dd = 0.
    for x in v:
        eq += x
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
    return {"n": int(len(v)), "sum_R": float(v.sum()) if len(v) else 0.0, "mean_R": float(v.mean()) if len(v) else None,
            "win_rate": float((v > 0).mean()) if len(v) else None, "wins": int((v > 0).sum()),
            "losses": int((v < 0).sum()), "DD_R": dd}


def trade_view(book, selected, variant):
    """Resolved selected trades with lot-free R of budget (min/max add resolution) and V0 R."""
    out = []
    for r in selected:
        d = book.dca[r["signal_id"]][variant]
        o = d["outcome"]
        if o is None:
            continue
        lo, hi = X.resolve(o, min), X.resolve(o, max)
        out.append({"sid": r["signal_id"], "side": r["side"], "year": r["year"], "v0_R": float(r["R_H50"]),
                    "R": X.r_budget(o, lo), "R_max": X.r_budget(o, hi), "fills": d["fills"], "plan": d["plan"],
                    "hit2": o.hit2, "status": r["status"]})
    return out


def r_report(view):
    years = sorted({t["year"] for t in view})
    out = {"all": r_stats([t["R"] for t in view]), "all_optimistic_add_order": r_stats([t["R_max"] for t in view]),
           "V0_same_trades": r_stats([t["v0_R"] for t in view]),
           "years": {y: r_stats([t["R"] for t in view if t["year"] == y]) for y in years}}
    for side in ("BUY", "SELL"):
        a = [t for t in view if t["side"] == side]
        out[side] = {"all": r_stats([t["R"] for t in a]), "V0_same_trades": r_stats([t["v0_R"] for t in a]),
                     "years": {y: r_stats([t["R"] for t in a if t["year"] == y]) for y in years}}
    return out


def add_stats(view):
    def block(ts):
        n = len(ts)
        res = {"n": n, "planned_adds": dict(Counter(len(t["plan"].adds) for t in ts)),
               "dropped_adds": sum(len(t["plan"].dropped) for t in ts)}
        for i in (0, 1):
            st = Counter(t["fills"][i].status for t in ts if len(t["fills"]) > i)
            res[f"add{i + 1}"] = {"planned": sum(st.values()), "filled": st.get("FILLED", 0),
                                  "filled_pct_of_trades": 100 * st.get("FILLED", 0) / n if n else None,
                                  "ambiguous": st.get("AMBIGUOUS", 0), "late": st.get("LATE", 0),
                                  "gap_fills": sum(1 for t in ts if len(t["fills"]) > i and t["fills"][i].status == "FILLED"
                                                   and t["fills"][i].gap)}
        res["any_add_filled_pct"] = 100 * sum(any(f.status == "FILLED" for f in t["fills"]) for t in ts) / n if n else None
        return res

    out = {}
    for side in ("ALL", "BUY", "SELL"):
        ts = [t for t in view if side == "ALL" or t["side"] == side]
        win = [t for t in ts if t["R"] > 0]
        lose = [t for t in ts if t["R"] < 0]
        full = [t for t in lose if all(f.status == "FILLED" for f in t["fills"]) and t["fills"] and t["status"] in ("STOP", "GAP_STOP")]
        out[side] = {"all": block(ts), "winners": block(win), "losers": block(lose),
                     "losers_vs_V0": {"n": len(lose), "sum_R_dca": sum(t["R"] for t in lose),
                                      "sum_R_V0_same_trades": sum(t["v0_R"] for t in lose),
                                      "mean_R_dca": float(np.mean([t["R"] for t in lose])) if lose else None,
                                      "mean_R_V0_same_trades": float(np.mean([t["v0_R"] for t in lose])) if lose else None,
                                      "stopped_with_all_adds_filled": len(full)},
                     "V0_win_to_DCA_loss": sum(1 for t in ts if t["v0_R"] > 0 and t["R"] < 0),
                     "V0_loss_to_DCA_win": sum(1 for t in ts if t["v0_R"] < 0 and t["R"] > 0)}
    return out


def fmt(x):
    return "" if x is None or (isinstance(x, float) and x != x) else x


def csv_rows(book, period_sel):
    rows = []
    for sid, ref in book.ref.items():
        for v in X.VARIANTS:
            d = book.dca[sid][v]
            pos, plan, fills, o = d["pos"], d["plan"], d["fills"], d["outcome"]
            row = {"signal_id": sid, "side": ref["side"], "year": ref["year"], "month": ref["month"],
                   "group": book.key, "variant": v, "status": ref["status"], "entry_ms": ref["entry_ms"],
                   "exit_ms": ref["exit_ms"], "release_ms": ref["release_ms"], "hit2_ms": ref["hit2_ms"],
                   "E1": fmt(pos.entry if pos else None), "SL": fmt(pos.initial_stop if pos else None),
                   "R1": fmt(pos.risk if pos else None), "target": fmt(pos.target if pos else None),
                   "exit_price": fmt(pos.exit_price if pos else None), "V0_R_H50": ref["R_H50"],
                   "planned_sum": fmt(plan.planned_sum if plan else None),
                   "n_adds_planned": len(plan.adds) if plan else 0,
                   "dropped_levels": "|".join(f"{x:.5f}" for x in plan.dropped) if plan else ""}
            for i in (0, 1):
                f = fills[i] if len(fills) > i else None
                row.update({f"add{i + 1}_level": fmt(f.level if f else None), f"add{i + 1}_status": f.status if f else "",
                            f"add{i + 1}_fill_ms": fmt(f.fill_ms if f and f.fill_ms >= 0 else None),
                            f"add{i + 1}_price": fmt(f.price if f and f.status in ("FILLED", "AMBIGUOUS") else None),
                            f"add{i + 1}_gap": int(f.gap) if f else ""})
            row["R_budget"] = fmt(X.r_budget(o, X.resolve(o, min)) if o else None)
            row["R_budget_optimistic"] = fmt(X.r_budget(o, X.resolve(o, max)) if o else None)
            for p, ids in period_sel.items():
                row[f"sel_{p}"] = int(sid in ids)
            rows.append(row)
    return rows


def report(books, periods, prefix, out, inputs, started, checks, extra):
    money, summary, monthly, allrows = {}, {"r_table": {}, "add_stats": {}, "selection": {}}, {}, []
    for key, book in books.items():
        period_sel = {}
        for pname, period in periods.items():
            sel, blocked = select(book, period)
            period_sel[pname] = {r["signal_id"] for r in sel}
            months = X.month_bounds(period[2], period[3])
            g = f"{pname}|{key}"
            summary["selection"][g] = {"selected": len(sel), "blocked": len(blocked),
                                       "unresolved_selected": sum(r["R_H50"] == "" for r in sel),
                                       "statuses": dict(Counter(r["status"] for r in sel))}
            money[g], summary["r_table"][g], summary["add_stats"][g] = {}, {}, {}
            for v in X.VARIANTS:
                rows = money_rows(book, sel, v)
                money[g][v] = {f"risk_{int(x * 100)}pct": X.money_sim(rows, x, months=months) for x in RISKS}
                if key.endswith("|base") and prefix == "m1":
                    money[g][v]["optimistic_add_order"] = {f"risk_{int(x * 100)}pct": {
                        k: val for k, val in X.money_sim(rows, x, chooser=max).items() if k in MONEY_KEYS}
                        for x in RISKS}
                view = trade_view(book, sel, v)
                summary["r_table"][g][v] = r_report(view)
                summary["add_stats"][g][v] = add_stats(view)
        allrows.extend(csv_rows(book, period_sel))
    D.write(out / f"{prefix}_trades.csv", allrows)
    D.save_json(out / f"{prefix}_money.json", money)
    D.save_json(out / f"{prefix}_summary.json", {**summary, "checks": checks, **extra})
    D.save_json(out / f"{prefix}_provenance.json", provenance(inputs, started, {}))
    for g, per in money.items():
        print(g, json.dumps({v: {k: [round(m["final_usc"], 2), round(m["max_dd_pct"], 2), round(m["min_usc"], 2),
                                     m["monthly"]["losing_months"], m["taken"], m["skipped"]]
                                 for k, m in per[v].items() if k.startswith("risk")} for v in per}), flush=True)


# ---------------------------------------------------------------- M1 mode

def run_m1(out):
    started = datetime.now(timezone.utc).isoformat()
    t0 = time.perf_counter()
    refuse_overwrite(out, "m1")
    inputs = verify()
    bars, times, cand, pivots = load()
    kt = [p.known for p in pivots]
    data_end_ms = (times[-1] + 60) * 1000
    model = "M1_APPROX"
    books = {f"{model}|{st.name}": Book(f"{model}|{st.name}") for st in M1_STRESSES}
    print("M1 candidates", len(cand), round(time.perf_counter() - t0), "s", flush=True)
    for ix, s in enumerate(cand):
        dec = W.decide_v0(s)
        d = W.direction(s)
        j = bisect_left(times, dec.entry_epoch)
        if times[j] != dec.entry_epoch or j != int(s["m1_entry_idx"]):
            raise AssertionError(("entry bar", s["signal_id"]))
        trail = E.local_pivots(pivots, kt, dec.entry_epoch, dec.entry_epoch + 5 * 86400)
        for st in M1_STRESSES:
            ref = W.simulate_m1(W.open_position(d, dec.entry_epoch * 1000, dec.entry, dec.stop, .5, st),
                                bars, times, j, trail)
            whole = W.simulate_m1(W.open_position(d, dec.entry_epoch * 1000, dec.entry, dec.stop, 1., st),
                                  bars, times, j, trail)
            R62.check_whole(ref, whole)
            row = R62.trade_row(s, dec, model, st, ref, whole, times, data_end_ms)
            variants = {}
            for v in X.VARIANTS:
                pos = X.open_basket(d, dec.entry_epoch * 1000, dec.entry, dec.stop, st)
                plan = X.plan_for(v, pos, s["last_pivot"])
                pos, fills = X.simulate_m1(pos, plan, bars, times, j, trail, stress=st)
                variants[v] = (pos, plan, fills)
            books[f"{model}|{st.name}"].add(s, row, ref, variants)
        if (ix + 1) % 200 == 0:
            print("M1", ix + 1, "/", len(cand), round(time.perf_counter() - t0), "s", flush=True)

    money62 = json.loads((R62_DIR / "m1_money.json").read_text(encoding="utf-8"))
    csv62 = D.read(R62_DIR / "m1_trades.csv")
    checks = {}
    for key, book in books.items():
        st = key.split("|")[1]
        checks[key] = {"v0_money_vs_round62": reproduce(book, f"M1_APPROX|V0_BASE|{st}", money62),
                       "v0_trades_vs_round62": per_trade_vs_round62(book, csv62, model, st),
                       "dca_exit_equals_v0": exit_check(book),
                       "ambiguous_baskets": sum(r["status"] == "AMBIGUOUS" for r in book.ref.values())}
    passed = all(c["v0_money_vs_round62"]["pass"] and c["v0_trades_vs_round62"]["pass"] and c["dca_exit_equals_v0"]["pass"]
                 for c in checks.values())
    D.save_json(out / "m1_checks.json", {"pass": passed, **checks})
    print("M1_CHECKS", json.dumps({k: [c["v0_money_vs_round62"]["pass"], c["v0_trades_vs_round62"]["pass"],
                                       c["dca_exit_equals_v0"]["pass"]] for k, c in checks.items()}), flush=True)
    if not passed:
        raise SystemExit("V0_NO_DCA does not reproduce round 62 or a DCA exit differs; stopped before DCA results")
    report(books, M1_PERIODS, "m1", out, inputs, started, checks,
           {"candidates": len(cand), "model": model, "seconds": time.perf_counter() - t0})


# ---------------------------------------------------------------- tick mode

def poison_ticks(s, dec, stress, q, trail, variant, clean, counter):
    """Mutate every quote after each decision point (E1 fill, each add fill, +2R, close) and
    every pivot known after it; everything decided up to that point must be unchanged."""
    pos, plan, fills, path, _ = clean
    if pos is None or path.kx < 0:
        return
    d = W.direction(s)
    events = [("E1", path.start)] + [(f"ADD{i + 1}", f.index) for i, f in enumerate(fills) if f.status == "FILLED"]
    events += [("TP2", path.k2)] if path.k2 >= 0 else []
    events += [("EXIT", path.kx)]
    cut = min(len(q), path.kx + 2000)
    for n, (name, e) in enumerate(events):
        f1 = (.7, 1.3)[n % 2]
        bad = q[:cut].copy()
        bad["bid"][e + 1:] *= f1
        bad["ask"][e + 1:] *= f1 * 1.001
        te = int(q["t"][e])
        piv = [p if p.known * 1000 <= te else E.Pivot(p.known, p.formed, p.side, p.level * f1, p.buffer * 3) for p in trail]
        p2, plan2, fills2, path2, _ = X.simulate_ticks(d, dec.entry_epoch * 1000, dec.stop, bad, piv, variant,
                                                       s["last_pivot"], stress)
        same = p2 is not None and plan2 == plan and path2.start == path.start
        for f, g in zip(fills, fills2):
            if f.status == "FILLED" and f.index <= e:
                same = same and (g.status, g.fill_ms, g.price, g.index) == (f.status, f.fill_ms, f.price, f.index)
            elif g.status == "FILLED":
                same = same and g.index > e
        if path.k2 >= 0 and path.k2 <= e:
            same = same and path2.k2 == path.k2 and p2.hit2_ms == pos.hit2_ms
        else:
            same = same and (path2.k2 < 0 or path2.k2 > e)
        if path.kx <= e:
            same = same and (path2.kx, p2.exit_ms, p2.status, p2.r, p2.exit_price) == (
                path.kx, pos.exit_ms, pos.status, pos.r, pos.exit_price)
        if not same:
            raise AssertionError(("tick poison", s["signal_id"], variant, name))
        counter[name] += 1


def run_ticks(out, tick_dir):
    started = datetime.now(timezone.utc).isoformat()
    t0 = time.perf_counter()
    refuse_overwrite(out, "tick")
    inputs = verify(tick_dir)
    bars, times, cand, pivots = load()
    cand = [s for s in cand if s["year"] == "2026"]
    kt = [p.known for p in pivots]
    cutoff = (times[-1] + 60) * 1000 - 1
    cache = {}
    poison = Counter()
    books = {f"REAL_TICK_{st.name}|{st.name}": Book(f"REAL_TICK_{st.name}|{st.name}") for st in TICK_STRESSES}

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

    for ix, s in enumerate(cand):
        dec = W.decide_v0(s)
        d = W.direction(s)
        q, missing_days, present, end = window(dec.entry_epoch)
        trail = E.local_pivots(pivots, kt, dec.entry_epoch, end // 1000)
        for st in TICK_STRESSES:
            model = "REAL_TICK_" + st.name
            ref, reason = W.simulate_ticks(d, dec.entry_epoch * 1000, dec.stop, q, trail, .5, st)
            if reason == "NONPOSITIVE_RISK":
                row = R62.skipped_row(s, dec, model, st, "INVALID_RISK_AT_FILL")
                books[f"{model}|{st.name}"].add(s, row, None, {v: (None, None, []) for v in X.VARIANTS})
                continue
            end_check = ref.exit_ms if ref and ref.status != "ACTIVE" else min(end, ref.deadline if ref else end)
            missing_minutes = E.missing_tick_minutes(times, present, dec.entry_epoch, end_check)
            exit_day = datetime.fromtimestamp(end_check / 1000, timezone.utc).strftime("%Y%m%d")
            bad_day = any(S.ft(dec.entry_epoch)[:10].replace(".", "") <= x <= exit_day for x in missing_days)
            missing = bool(len(missing_minutes) or bad_day or ref is None)
            whole = W.simulate_ticks(d, dec.entry_epoch * 1000, dec.stop, q, trail, 1., st)[0]
            if ref is not None:
                R62.check_whole(ref, whole)
            row = R62.trade_row(s, dec, model, st, ref, whole, times, cutoff, missing)
            row.update(missing_minutes=len(missing_minutes), tick_count=len(q),
                       fill_delay_ms=(ref.entry_ms - dec.entry_epoch * 1000) if ref else "")
            variants = {}
            for v in X.VARIANTS:
                clean = X.simulate_ticks(d, dec.entry_epoch * 1000, dec.stop, q, trail, v, s["last_pivot"], st)
                variants[v] = clean[:3]
                if st is W.BASE and v != "V0_NO_DCA":
                    poison_ticks(s, dec, st, q, trail, v, clean, poison)
            books[f"{model}|{st.name}"].add(s, row, ref, variants)
        if (ix + 1) % 25 == 0:
            print("TICK", ix + 1, "/", len(cand), round(time.perf_counter() - t0), "s", flush=True)

    money62 = json.loads((R62_DIR / "tick_money.json").read_text(encoding="utf-8"))
    csv62 = D.read(R62_DIR / "tick_trades.csv")
    checks = {}
    for key, book in books.items():
        model, st = key.split("|")
        checks[key] = {"v0_money_vs_round62": reproduce(book, f"{model}|V0_BASE|{st}", money62),
                       "v0_trades_vs_round62": per_trade_vs_round62(book, csv62, model, st),
                       "dca_exit_equals_v0": exit_check(book),
                       "missing_tick_rows": sum(r["status"] == "MISSING_TICK" for r in book.ref.values())}
    checks["tick_poison_checked"] = dict(poison)
    passed = all(c["v0_money_vs_round62"]["pass"] and c["v0_trades_vs_round62"]["pass"] and c["dca_exit_equals_v0"]["pass"]
                 for k, c in checks.items() if k != "tick_poison_checked")
    D.save_json(out / "tick_checks.json", {"pass": passed, **checks})
    print("TICK_CHECKS", json.dumps({k: [c["v0_money_vs_round62"]["pass"], c["v0_trades_vs_round62"]["pass"],
                                         c["dca_exit_equals_v0"]["pass"]] for k, c in checks.items()
                                     if k != "tick_poison_checked"}), "poison", dict(poison), flush=True)
    if not passed:
        raise SystemExit("V0_NO_DCA does not reproduce round 62 on ticks or a DCA exit differs; stopped")
    binaries = {p.name: D.sha(p) for p in sorted(tick_dir.glob("*.bin")) if p.stem.isdigit()}
    report(books, TICK_PERIODS, "tick", out, {**inputs, "tick_binaries": binaries}, started, checks,
           {"candidates": len(cand), "seconds": time.perf_counter() - t0})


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
