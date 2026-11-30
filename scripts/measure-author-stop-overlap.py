"""One predeclared overlap diagnostic on frozen trades; never controls the EA."""
import argparse
import hashlib
import json
import math
import re
import runpy
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "local/author-portfolio-20261011"
LOCK = ROOT / "docs/research/138-overlap-study-lock.json"
HELPERS = ROOT / "local/luxalgo-research-20261010/classic-bar-setups-v1"


def sha(path):
    with Path(path).open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write_new(path, value):
    with Path(path).open("x", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, allow_nan=False)
        handle.write("\n")


def checked_record(record):
    path = ROOT / record["path"]
    assert sha(path) == record["sha256"], f"Changed evidence: {path}"
    return read(path)


def select_trades(trades, tick, cutoff=None):
    """Only entry fields reach the decision; closes arrive in quote order."""
    step = Decimal(str(tick))
    assert step.is_finite() and step > 0
    events = []
    for i, trade in enumerate(trades):
        at, end = trade["entry_index"], trade["exit_index"]
        assert trade["side"] in (-1, 1) and at >= 0
        assert trade["known"] <= trade["entry_ms"]
        assert end is None or end >= at
        stop = trade.get("stop")
        assert stop is None or (math.isfinite(stop) and stop >= 0)
        entry = {"side": trade["side"], "stop": stop}
        events.append((at, 1, trade["method"], i, entry))
        if end is not None:
            events.append((end, 2 if end == at else 0, trade["method"], i, None))
    active, decisions = {}, []
    for at, stage, method, i, entry in sorted(events):
        if cutoff is not None and at > cutoff:
            break
        if stage != 1:
            active.pop(i, None)
            continue
        blockers = []
        if entry["stop"]:
            for other_id, other in active.items():
                if other["stop"] and other["side"] == entry["side"]:
                    gap = abs(Decimal(str(entry["stop"])) - Decimal(str(other["stop"])))
                    if gap <= step:
                        blockers.append(other_id)
        decisions.append({"trade_index": i, "entry_index": at, "method": method,
                          **entry, "kept": not blockers, "blocked_by": blockers})
        if not blockers:
            active[i] = entry
    return decisions


def check_selection(trades, tick, decisions):
    # Independent set definition plus truncation of every unobserved exit.
    kept = []
    for decision in decisions:
        i = decision["trade_index"]
        t = trades[i]
        active = [j for j in kept if trades[j]["entry_index"] == t["entry_index"]
                  or trades[j]["exit_index"] is None or trades[j]["exit_index"] > t["entry_index"]]
        blockers = [j for j in active if t.get("stop") and trades[j].get("stop")
                    and trades[j]["side"] == t["side"]
                    and abs(Decimal(str(t["stop"])) - Decimal(str(trades[j]["stop"]))) <= Decimal(str(tick))]
        assert decision["blocked_by"] == blockers and decision["kept"] == (not blockers)
        if not blockers:
            kept.append(i)
    cuts = sorted({d["entry_index"] for d in decisions})
    for cut in cuts:
        prefix = []
        for t in trades:
            if t["entry_index"] > cut:
                break
            p = dict(t)
            if p["exit_index"] is not None and p["exit_index"] > cut:
                for key in ("exit_index", "exit_ms", "exit_price", "reason"):
                    p[key] = None
            prefix.append(p)
        expected = [d for d in decisions if d["entry_index"] <= cut]
        assert select_trades(prefix, tick) == expected
    return len(cuts)


def outcome(trades, factor, last_bid, last_ask):
    amounts, opened = [], 0.0
    for t in trades:
        if t["exit_index"] is None:
            quote = last_bid if t["side"] == 1 else last_ask
            opened += t["side"] * (quote - t["entry_price"]) * factor
        else:
            amounts.append(t["side"] * (t["exit_price"] - t["entry_price"]) * factor)
    wins = sum(v > 0 for v in amounts)
    return {"closed": len(amounts), "open": len(trades) - len(amounts), "wins": wins,
            "losses": sum(v < 0 for v in amounts), "flat": sum(v == 0 for v in amounts),
            "win_rate_percent": 100 * wins / len(amounts) if amounts else None,
            "winning_pnl_usd": sum(v for v in amounts if v > 0),
            "losing_pnl_usd": sum(v for v in amounts if v < 0),
            "realized_usd": sum(amounts), "open_usd": opened,
            "total_usd": sum(amounts) + opened,
            "average_closed_trade_usd": sum(amounts) / len(amounts) if amounts else None}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True)
    args = parser.parse_args()
    assert re.fullmatch(r"portfolio138_[a-z0-9_]+", args.run), "Use a new portfolio138 run"
    assert sha(LOCK) == LOCK.with_suffix(".sha256").read_text().strip()
    lock = read(LOCK)
    assert lock["threshold_ticks"] == 1 and lock["lot"] == .01
    baseline_gate = checked_record(lock["baseline_verification"])
    assert baseline_gate["status"] == "FROZEN_FULL_MEMBERSHIP_SHARED_CASH_INDEPENDENTLY_CHECKED"
    membership = checked_record(lock["membership"])
    markets = checked_record(lock["data_receipt"])["datasets"]
    for path, digest in lock["helpers_sha256"].items():
        assert sha(ROOT / path) == digest, f"Changed helper: {path}"
    cash = runpy.run_path(str(HELPERS / "measure-gimmee.py"), run_name="frozen_cash_only")
    audit = runpy.run_path(str(HELPERS / "verify-money-gimmee.py"), run_name="independent_cash_only")
    core = cash["CORE"]
    output = WORK / args.run
    output.mkdir(exist_ok=False)
    before = {"started_utc": datetime.now(timezone.utc).isoformat(), "lock_sha256": sha(LOCK),
              "script_sha256": sha(__file__), "tests_sha256": sha(ROOT / "scripts/test-author-stop-overlap.py")}
    write_new(output / "before-results.json", before)
    results = []
    for symbol in lock["symbols"]:
        market = next(m for m in markets if m["symbol"] == symbol)
        assert sha(market["quote_path"]) == market["quotes_sha256"]
        values = np.load(market["quote_path"], mmap_mode="r", allow_pickle=False)
        quotes = core["Quotes"](values)
        factor = lock["lot"] * market["spec"]["contract_size"]
        for phase, period in lock["periods"].items():
            start, stop = map(core["ms"], period)
            assert start >= core["ms"]("2026-05-15T00:00:00+07:00")
            assert stop <= core["ms"]("2026-07-01T00:00:00+07:00")
            file = WORK / "shared-results-v1" / f"{symbol}_{phase}.json"
            prior = next(r for r in baseline_gate["results"] if r["symbol"] == symbol and r["phase"] == phase)
            assert sha(file) == prior["file_sha256"]
            baseline = read(file)
            # Check frozen membership inputs too; never replace selected methods.
            source_records = [s for m in membership["members"] if m["symbol"] == symbol
                              for s in m["source_records"] if s["phase"] == phase]
            assert baseline["inputs"] == source_records
            for source in source_records:
                assert sha(source["path"]) == source["sha256"]
            trades = baseline["trades"]
            assert trades == sorted(trades, key=lambda t: (t["entry_index"], t["method"]))
            assert all(start <= t["entry_ms"] < stop for t in trades)
            decisions = select_trades(trades, market["spec"]["tick_size"])
            prefix_checks = check_selection(trades, market["spec"]["tick_size"], decisions)
            audit["check_cash"](values, baseline, start, stop, market["spec"])
            kept = [trades[d["trade_index"]] for d in decisions if d["kept"]]
            rejected = [trades[d["trade_index"]] for d in decisions if not d["kept"]]
            money = cash["ledger"](quotes, kept, start, stop, market["spec"], [lock["lot"]])
            audit["check_cash"](values, {"trades": kept, "money": money}, start, stop, market["spec"])
            end = int(np.searchsorted(values["ms"], stop, side="left")) - 1
            def stats(rows):
                return outcome(rows, factor, float(values["bid"][end]), float(values["ask"][end]))
            delta = money[0]["equity_change_usd"] - baseline["money"][0]["equity_change_usd"]
            removed = stats(rejected)
            assert abs(delta + removed["total_usd"]) < 1e-7
            groups = {}
            for field in ("method", "side"):
                groups[field] = {}
                for value in sorted({t[field] for t in trades}):
                    groups[field][str(value)] = {name: stats([t for t in rows if t[field] == value])
                                                for name, rows in (("baseline", trades), ("kept", kept), ("rejected", rejected))}
            detail = {"symbol": symbol, "phase": phase, "period": period, "spec": market["spec"],
                      "baseline_file_sha256": sha(file), "prefix_checks": prefix_checks,
                      "baseline_money": baseline["money"][0], "filtered_money": money[0],
                      "baseline": stats(trades), "kept": stats(kept), "rejected": removed,
                      "profit_change_usd": delta, "groups": groups, "decisions": decisions}
            path = output / f"{symbol}_{phase}.json"
            write_new(path, detail)
            summary = {"symbol": symbol, "phase": phase, "file_sha256": sha(path),
                       "baseline": detail["baseline"], "kept": detail["kept"], "rejected": removed,
                       "profit_change_usd": delta, "prefix_checks": prefix_checks,
                       "baseline_drawdown_usd": baseline["money"][0]["max_drawdown_usd"],
                       "filtered_drawdown_usd": money[0]["max_drawdown_usd"]}
            results.append(summary)
            print(json.dumps(summary), flush=True)
    assert sha(__file__) == before["script_sha256"] and sha(LOCK) == before["lock_sha256"]
    write_new(output / "verification.json", {**before, "status": "FROZEN_STREAM_FILTER_AND_CASH_CHECKED",
              "completed_utc": datetime.now(timezone.utc).isoformat(), "results": results,
              "original_entry_exit_prices_unchanged": True, "live_or_source_changes": False,
              "unseen_validation": False, "full_ea_rerun": False, "extra_fees_zero": True})


if __name__ == "__main__":
    main()
