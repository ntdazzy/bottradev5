"""Measure the frozen26 September selection with unchanged quote/money helpers."""
import argparse
import csv
import json
import math
import re
import runpy
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
H = runpy.run_path(str(ROOT / "scripts/check-author-demo-source.py"), run_name="evidence_helpers")
sha, read, write = H["sha"], H["read"], H["write"]
WORK = ROOT / "local/author-portfolio-20261011"
STUDY = WORK / "september141"
HELPERS = {
    "core": "local/luxalgo-research-20261009/exit-transfer-v1/measure.py",
    "cash": "local/luxalgo-research-20261010/classic-bar-setups-v1/measure-gimmee.py",
    "cash_check": "local/luxalgo-research-20261010/classic-bar-setups-v1/verify-money-gimmee.py",
    "reversal": "local/luxalgo-research-20261009/reversal123-stop-v1/measure.py",
    "channel": "local/luxalgo-research-20261010/channel-continuation-v1/measure.py",
    "channel_check": "local/luxalgo-research-20261010/channel-continuation-v1/verify-money-v4.py",
    "eighty": "local/luxalgo-research-20261010/eighty-percent-v1/measure-money.py",
    "eighty_check": "local/luxalgo-research-20261010/eighty-percent-v1/verify-money.py",
}


def numeric_rows(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        return [{k: float(v) if v else math.nan for k, v in row.items()} for row in csv.DictReader(handle)]


def plans(modules, definition, q, raw, normalized, start, stop, spec):
    source = definition["source"]
    rows = [{**r, "known": int(n["known"]), "seq": int(n["seq"]), "atr14": n["atr14"]}
            for r, n in zip(raw, normalized, strict=True)]
    if source == 5:
        return modules["reversal"]["make_trades"](q, rows, start, stop, definition["target_ratio"], spec)
    if source == 11:
        return modules["channel"]["make_trades"](q, rows, start, stop, {"target": "move", "sl_atr": None}, spec)
    if source == 12:
        return modules["cash"]["plans"](q, rows, start, stop, spec, definition["target_ratio"])
    if source == 13:
        return modules["eighty"]["make_trades"](q, rows, start, stop)
    assert definition["stop_mode"] == 1 and definition["target_mode"] == 0
    assert all(n["buy"] + n["sell"] <= 1 for n in normalized), "Ambiguous source, do not silently discard one side"
    return modules["core"]["make_trades"](q, normalized, start, stop,
           {"sl_atr": definition["stop_ratio"], "tp_atr": definition["target_ratio"]}, spec)


def check_plans(modules, definition, q, values, raw, normalized, start, stop, spec, trades, rejected):
    source = definition["source"]
    rows = [{**r, "known": int(n["known"]), "seq": int(n["seq"]), "atr14": n["atr14"]}
            for r, n in zip(raw, normalized, strict=True)]
    if source == 11:
        rebuilt = modules["channel_check"]["rebuild_trades"](q, rows, start, stop, {"target": "move", "sl_atr": None}, spec)
    elif source == 12:
        rebuilt = modules["cash_check"]["rebuild"](values, rows, [n["atr14"] for n in normalized],
                                                  start, stop, spec["tick_size"], definition["target_ratio"])
    elif source == 13:
        rebuilt = modules["eighty_check"]["rebuild"](values, rows, start, stop)
    else:
        modules["core"]["verify_hits"](q, trades, int(np.searchsorted(values["ms"], stop, side="left")))
        return
    for actual, expected in zip((trades, rejected), rebuilt, strict=True):
        assert len(actual) == len(expected)
        for a, b in zip(actual, expected, strict=True):
            modules["channel_check"]["assert_records"](a, b)


def visible_trades(trades):
    keys = ("known", "side", "entry_index", "entry_ms", "entry_price", "stop", "target",
            "exit_index", "exit_ms", "exit_price", "reason")
    return [{k: t[k] for k in keys} for t in trades]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-run", required=True)
    parser.add_argument("--run", required=True)
    args = parser.parse_args()
    assert re.fullmatch(r"portfolio141_[a-z0-9_]+", args.run) and re.fullmatch(r"portfolio141_[a-z0-9_]+", args.source_run)
    lock_path = ROOT / "docs/research/141-september-validation-lock.json"
    assert sha(lock_path) == lock_path.with_suffix(".sha256").read_text().strip()
    lock = read(lock_path)
    membership_path = ROOT / lock["membership"]["path"]
    assert sha(membership_path) == lock["membership"]["sha256"]
    members = read(membership_path)["members"]
    catalogue = read(WORK / "code-isolation.json")["catalogue"]
    source_dir = WORK / args.source_run
    prepared, source_gate = read(source_dir / "prepared.json"), read(source_dir / "verification.json")
    assert source_gate["status"] == "ALL_PORTFOLIO_INTEGRATION_CHECKS_MATCH"
    assert source_gate["prepared_sha256"] == sha(source_dir / "prepared.json") and len(prepared["cases"]) == 26
    for path, digest in {**prepared["sources"], **prepared["upstream_checks"]}.items():
        assert sha(path) == digest, path
    data_path = STUDY / "data/receipt.json"
    receipt = read(data_path)
    assert receipt["lock_sha256"] == sha(lock_path) and receipt["status"] == "SEPTEMBER_RAW_QUOTES_AND_CANDLES_CHECKED"
    modules = {name: runpy.run_path(str(ROOT / path), run_name="unchanged_money_helper") for name, path in HELPERS.items()}
    helper_paths = [ROOT / p for p in HELPERS.values()] + [
        ROOT / "local/luxalgo-research-20261009/exit-transfer-v1/verify-money.py",
        ROOT / "local/luxalgo-research-20261010/classic-bar-setups-v1/verify-signals-v3.py",
        ROOT / "scripts/measure-author-stop-overlap.py", Path(__file__)]
    hashes = {str(p): sha(p) for p in helper_paths}
    report_helpers = runpy.run_path(str(ROOT / "scripts/measure-author-stop-overlap.py"), run_name="unchanged_outcome_counts")
    output = STUDY / args.run
    output.mkdir(exist_ok=False)
    write(output / "before-money.json", {"lock_sha256": sha(lock_path), "source_gate_sha256": sha(source_dir / "verification.json"),
                                       "data_receipt_sha256": sha(data_path), "helper_hashes": hashes})
    core = modules["core"]
    start, stop = core["ms"](lock["evaluation_from_local"]), core["ms"](lock["evaluation_to_exclusive_local"])
    cut = core["ms"]("2026-09-23T00:00:00+07:00")
    results, portfolios = [], []
    for symbol in lock["symbols"]:
        market = next(m for m in receipt["datasets"] if m["symbol"] == symbol)
        assert sha(market["quote_path"]) == market["quotes_sha256"]
        values = np.load(market["quote_path"], mmap_mode="r", allow_pickle=False)
        q = core["Quotes"](values)
        prefix_values = values[:int(np.searchsorted(values["ms"], cut, side="left"))]
        prefix_q = core["Quotes"](prefix_values)
        all_trades = []
        end = int(np.searchsorted(values["ms"], stop, side="left"))-1
        factor = .01 * market["spec"]["contract_size"]
        def stats(ts):
            return report_helpers["outcome"](ts, factor, float(values["bid"][end]), float(values["ask"][end]))
        for d, member, case in zip(catalogue, members, prepared["cases"], strict=True):
            if member["symbol"] != symbol:
                continue
            assert case["provider"] == d["id"] and case["name"] == d["name"]
            for key in ("reference", "expected"):
                assert sha(case[key]) == case[key+"_sha256"]
            checked = next(c for c in source_gate["sources"] if c["provider"] == d["id"])
            assert sha(case["output"]) == checked["output_sha256"]
            raw, normalized = numeric_rows(case["reference"]), numeric_rows(case["expected"])
            trades, rejected = plans(modules, d, q, raw, normalized, start, stop, market["spec"])
            check_plans(modules, d, q, values, raw, normalized, start, stop, market["spec"], trades, rejected)
            full_prefix, _ = plans(modules, d, q, raw, normalized, start, cut, market["spec"])
            n = sum(r["known"] < cut for r in normalized)
            short_prefix, _ = plans(modules, d, prefix_q, raw[:n], normalized[:n], start, cut, market["spec"])
            assert visible_trades(full_prefix) == visible_trades(short_prefix), (d["id"], "future_money_prefix")
            money = modules["cash"]["ledger"](q, trades, start, stop, market["spec"], [.01])
            modules["cash_check"]["check_cash"](values, {"trades": trades, "money": money}, start, stop, market["spec"])
            detail = {"provider": d["id"], "symbol": symbol, "name": d["name"], "definition": d, "trades": trades,
                      "rejected_or_unfilled": rejected, "money": money[0], "counts": stats(trades),
                      "by_side": {str(side): stats([t for t in trades if t["side"] == side]) for side in (1, -1)},
                      "future_prefix_passed": True, "independent_prices_and_cash_passed": True,
                      "source_reference_sha256": sha(case["reference"])}
            path = output / f"provider_{d['id']}.json"
            write(path, detail)
            record = {k: detail[k] for k in ("provider", "symbol", "name", "counts", "by_side")}
            record.update(file_sha256=sha(path), money={k: v for k, v in money[0].items() if k != "daily"},
                          rejected_or_unfilled=len(rejected))
            results.append(record)
            all_trades.extend({**t, "method": d["name"], "provider": d["id"]} for t in trades)
            print(json.dumps({"provider": d["id"], "name": d["name"], "symbol": symbol,
                  "closed": detail["counts"]["closed"], "open": detail["counts"]["open"],
                  "total_usd": money[0]["equity_change_usd"], "funding": money[0]["fixed_leverage_funding_bound_passed"]}), flush=True)
        all_trades.sort(key=lambda t: (t["entry_index"], t["method"]))
        money = modules["cash"]["ledger"](q, all_trades, start, stop, market["spec"], [.01])
        modules["cash_check"]["check_cash"](values, {"trades": all_trades, "money": money}, start, stop, market["spec"])
        assert abs(money[0]["equity_change_usd"] - sum(r["money"]["equity_change_usd"] for r in results if r["symbol"] == symbol)) < 1e-7
        detail = {"symbol": symbol, "money": money[0], "counts": stats(all_trades), "trades": all_trades,
                  "by_side": {str(side): stats([t for t in all_trades if t["side"] == side]) for side in (1, -1)}}
        path = output / f"{symbol}_combined.json"
        write(path, detail)
        portfolios.append({**{k: v for k, v in detail.items() if k != "trades"}, "file_sha256": sha(path)})
        print(json.dumps({"combined": symbol, "total_usd": money[0]["equity_change_usd"],
                  "max_drawdown_usd": money[0]["max_drawdown_usd"], "funding": money[0]["fixed_leverage_funding_bound_passed"]}), flush=True)
    for path, digest in hashes.items():
        assert sha(path) == digest
    assert len(results) == 26 and len(portfolios) == 2
    write(output / "verification.json", {"status": "FROZEN26_SEPTEMBER_MODEL_INDEPENDENTLY_CHECKED",
          "results": results, "portfolios": portfolios, "before_money_sha256": sha(output / "before-money.json"),
          "lock_sha256": sha(lock_path), "evaluation_days": 16, "full_month": False, "live_changes": False,
          "new_filters": False, "broker_execution_claimed": False, "source_native_checks": 26, "price_prefix_checks": 26,
          "helper_hashes": hashes, "additional_fees_zero": True})


if __name__ == "__main__":
    main()
