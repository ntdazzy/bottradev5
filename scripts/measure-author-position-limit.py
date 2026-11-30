"""Two locked, offline position-limit trials on the existing verified trade streams."""
import argparse
import csv
import json
import re
import runpy
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "docs/research/139-position-limit-lock.json"


def select(trades, families, mode, cutoff=None):
    assert mode in ("ONE_PER_SOURCE", "ONE_PER_ASSET")
    events = []
    for i, t in enumerate(trades):
        at, end = t["entry_index"], t["exit_index"]
        assert t["known"] <= t["entry_ms"] and (end is None or end >= at)
        group = families[t["method"]] if mode == "ONE_PER_SOURCE" else "asset"
        events.append((at, 1, t["method"], i, group))
        if end is not None:
            events.append((end, 2 if end == at else 0, t["method"], i, group))
    active, decisions = {}, []
    for at, stage, method, i, group in sorted(events):
        if cutoff is not None and at > cutoff:
            break
        if stage != 1:
            if active.get(group) == i:
                del active[group]
            continue
        blocker = active.get(group)
        decisions.append({"trade_index": i, "entry_index": at, "method": method, "group": group,
                          "kept": blocker is None, "blocked_by": blocker})
        if blocker is None:
            active[group] = i
    return decisions


def verify_selection(trades, families, mode, decisions):
    kept = []
    for d in decisions:
        i = d["trade_index"]
        t = trades[i]
        blockers = [j for j in kept
                    if (mode == "ONE_PER_ASSET" or families[trades[j]["method"]] == families[t["method"]])
                    and (trades[j]["entry_index"] == t["entry_index"]
                         or trades[j]["exit_index"] is None or trades[j]["exit_index"] > t["entry_index"])]
        assert len(blockers) <= 1
        assert d["blocked_by"] == (blockers[0] if blockers else None) and d["kept"] == (not blockers)
        if not blockers:
            kept.append(i)
    cuts = sorted({t["entry_index"] for t in trades})
    for cut in cuts:
        prefix = []
        for t in trades:
            if t["entry_index"] > cut:
                break
            row = dict(t)
            if row["exit_index"] is not None and row["exit_index"] > cut:
                for key in ("exit_index", "exit_ms", "exit_price", "reason"):
                    row[key] = None
            prefix.append(row)
        assert select(prefix, families, mode) == [d for d in decisions if d["entry_index"] <= cut]
    return len(cuts)


def improves_both_periods(rows):
    return (len(rows) == 2 and all(r["profit_change_usd"] >= -1e-7
            and r["drawdown_change_usd"] <= 1e-7 and r["funding_passed"] for r in rows)
            and any(r["profit_change_usd"] > 1e-7 or r["drawdown_change_usd"] < -1e-7 for r in rows))


def demo_sums(lock, membership, sha):
    path = ROOT / lock["demo_ledger"]["path"]
    assert sha(path) == lock["demo_ledger"]["sha256"]
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = sorted(csv.DictReader(handle), key=lambda r: (int(r["opened_ms"]), r["method"]))
    assert len(rows) == 12 and all(Decimal(r["volume"]) == Decimal(".01") for r in rows)
    trades = [{"entry_index": int(r["opened_ms"]), "exit_index": int(r["closed_ms"]),
               "entry_ms": int(r["opened_ms"]), "known": int(r["known_ms"]), "method": r["method"]} for r in rows]
    families = {f"{m['source']}_M{m['minutes']}_{m['target']}": m["source"]
                for m in membership["members"] if m["symbol"] == "BTCUSDm"}
    def money(indices):
        values = [Decimal(rows[i]["net"]) for i in indices]
        return {"trades": len(values), "wins": sum(v > 0 for v in values), "losses": sum(v < 0 for v in values),
                "net_usd": float(sum(values)), "wins_usd": float(sum(v for v in values if v > 0)),
                "losses_usd": float(sum(v for v in values if v < 0))}
    result = {"baseline": money(range(len(rows))), "post_hoc_ledger_only": True, "variants": {}}
    for mode in lock["variants"]:
        decisions = select(trades, families, mode)
        count = verify_selection(trades, families, mode, decisions)
        result["variants"][mode] = {"kept": money(d["trade_index"] for d in decisions if d["kept"]),
                                   "rejected": money(d["trade_index"] for d in decisions if not d["kept"]),
                                   "prefix_checks": count, "decisions": decisions}
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True)
    args = parser.parse_args()
    assert re.fullmatch(r"portfolio139_[a-z0-9_]+", args.run)
    import hashlib
    def sha(path):
        with Path(path).open("rb") as handle:
            return hashlib.file_digest(handle, "sha256").hexdigest()
    assert sha(LOCK) == LOCK.with_suffix(".sha256").read_text().strip()
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    assert sha(ROOT / lock["shared_helpers"]["path"]) == lock["shared_helpers"]["sha256"]
    helper = runpy.run_path(str(ROOT / lock["shared_helpers"]["path"]), run_name="frozen_study_helpers")
    read, write = helper["read"], helper["write_new"]
    input_lock = helper["checked_record"](lock["input_lock"])
    gate = helper["checked_record"](input_lock["baseline_verification"])
    assert gate["status"] == "FROZEN_FULL_MEMBERSHIP_SHARED_CASH_INDEPENDENTLY_CHECKED"
    membership = helper["checked_record"](input_lock["membership"])
    markets = helper["checked_record"](input_lock["data_receipt"])["datasets"]
    for path, digest in input_lock["helpers_sha256"].items():
        assert sha(ROOT / path) == digest
    cash = runpy.run_path(str(helper["HELPERS"] / "measure-gimmee.py"), run_name="unchanged_cash")
    audit = runpy.run_path(str(helper["HELPERS"] / "verify-money-gimmee.py"), run_name="independent_cash")
    core, np = cash["CORE"], helper["np"]
    output = helper["WORK"] / args.run
    output.mkdir(exist_ok=False)
    before = {"started_utc": datetime.now(timezone.utc).isoformat(), "lock_sha256": sha(LOCK),
              "script_sha256": sha(__file__), "tests_sha256": sha(ROOT / "scripts/test-author-position-limit.py")}
    write(output / "before-results.json", before)
    results = []
    for symbol in input_lock["symbols"]:
        market = next(m for m in markets if m["symbol"] == symbol)
        assert sha(market["quote_path"]) == market["quotes_sha256"]
        values = np.load(market["quote_path"], mmap_mode="r", allow_pickle=False)
        quotes = core["Quotes"](values)
        members = [m for m in membership["members"] if m["symbol"] == symbol]
        families = {f"{m['source']}:m{m['minutes']}:{m['target']}": m["source"] for m in members}
        for phase, period in input_lock["periods"].items():
            start, stop = map(core["ms"], period)
            baseline_path = helper["WORK"] / "shared-results-v1" / f"{symbol}_{phase}.json"
            old = next(r for r in gate["results"] if r["symbol"] == symbol and r["phase"] == phase)
            assert sha(baseline_path) == old["file_sha256"]
            baseline = read(baseline_path)
            source_records = [s for m in members for s in m["source_records"] if s["phase"] == phase]
            assert baseline["inputs"] == source_records
            for source in source_records:
                assert sha(source["path"]) == source["sha256"]
            trades, original = baseline["trades"], baseline["money"][0]
            assert trades == sorted(trades, key=lambda t: (t["entry_index"], t["method"]))
            assert all(start <= t["entry_ms"] < stop for t in trades)
            audit["check_cash"](values, baseline, start, stop, market["spec"])
            end = int(np.searchsorted(values["ms"], stop, side="left")) - 1
            def stats(rows):
                return helper["outcome"](rows, .01 * market["spec"]["contract_size"],
                                         float(values["bid"][end]), float(values["ask"][end]))
            variants = {}
            for mode in lock["variants"]:
                decisions = select(trades, families, mode)
                count = verify_selection(trades, families, mode, decisions)
                kept = [trades[d["trade_index"]] for d in decisions if d["kept"]]
                rejected = [trades[d["trade_index"]] for d in decisions if not d["kept"]]
                money = cash["ledger"](quotes, kept, start, stop, market["spec"], [.01])
                audit["check_cash"](values, {"trades": kept, "money": money}, start, stop, market["spec"])
                delta = money[0]["equity_change_usd"] - original["equity_change_usd"]
                assert abs(delta + stats(rejected)["total_usd"]) < 1e-7
                by_side = {str(side): stats([t for t in kept if t["side"] == side]) for side in (1, -1)}
                by_family = {family: stats([t for t in kept if families[t["method"]] == family])
                             for family in sorted(set(families.values()))}
                detail = {"money": money[0], "kept": stats(kept), "rejected": stats(rejected),
                          "by_side": by_side, "by_family": by_family, "decisions": decisions,
                          "profit_change_usd": delta, "drawdown_change_usd": money[0]["max_drawdown_usd"] - original["max_drawdown_usd"],
                          "funding_passed": money[0]["fixed_leverage_funding_bound_passed"], "prefix_checks": count}
                variants[mode] = detail
                summary = {"symbol": symbol, "phase": phase, "mode": mode,
                           **{k: detail[k] for k in ("profit_change_usd", "drawdown_change_usd", "funding_passed", "prefix_checks", "kept", "rejected")},
                           "money": {k: v for k, v in money[0].items() if k != "daily"}}
                results.append(summary)
                print(json.dumps(summary), flush=True)
            write(output / f"{symbol}_{phase}.json", {"symbol": symbol, "phase": phase, "period": period,
                  "baseline_sha256": sha(baseline_path), "baseline_money": original, "baseline": stats(trades), "variants": variants})
    write(output / "demo-ledger-only.json", demo_sums(lock, membership, sha))
    candidates = [{"symbol": symbol, "mode": mode,
                   "historical_candidate_not_deployment": improves_both_periods([r for r in results if r["symbol"] == symbol and r["mode"] == mode])}
                  for symbol in input_lock["symbols"] for mode in lock["variants"]]
    assert sha(__file__) == before["script_sha256"] and sha(LOCK) == before["lock_sha256"]
    write(output / "verification.json", {**before, "completed_utc": datetime.now(timezone.utc).isoformat(),
          "status": "TWO_LOCKED_POSITION_LIMITS_AND_CASH_CHECKED", "results": results, "candidates": candidates,
          "outputs_sha256": {p.name: sha(p) for p in output.glob("*.json")},
          "unseen_validation": False, "full_ea_rerun": False, "live_changes": False})


if __name__ == "__main__":
    main()
