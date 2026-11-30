"""Compare archived demo signals with unchanged independent source calculators."""
import argparse
import csv
import hashlib
import json
import math
import os
import re
import runpy
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "local/author-portfolio-20261011"
COMMON = Path(os.environ["APPDATA"]) / "MetaQuotes/Terminal/Common/Files/ResearchSignals/portfolio126"
SNAPSHOT = WORK / "portfolio135_btc_stop_v1/old-events-snapshot.csv"
REFERENCES = {
    4: "local/luxalgo-research-20261010/retest-break-v1/verify-signals.py",
    5: "local/luxalgo-research-20261009/reversal123-stop-v1/verify-signals-v2.py",
    7: "local/luxalgo-research-20261009/exit-transfer-batch-v3/verify-signals-v2.py",
    10: "local/luxalgo-research-20261009/exit-transfer-batch-v4/verify-signals.py",
    11: "local/luxalgo-research-20261010/channel-continuation-v1/verify-signals-v6.py",
    12: "local/luxalgo-research-20261010/classic-bar-setups-v1/verify-signals-v3.py",
}
CORE = ROOT / "local/luxalgo-research-20261009/exit-transfer-v1/measure.py"


def sha(path):
    with Path(path).open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def rows(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write(path, value):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with Path(path).open("x", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, allow_nan=False)


def number(value):
    return math.nan if value is None or value == "" else float(value)


def same(a, b):
    a, b = number(a), number(b)
    return (math.isnan(a) and math.isnan(b)) or (math.isfinite(a) and math.isfinite(b) and abs(a-b) <= 1e-8)


def prepare(run):
    assert sha(SNAPSHOT) == "3c33845d22ba9cbc1e78c06fb959cdd47977c3d2ae101243581b503b6ab71f37"
    catalogue = read(WORK / "code-isolation.json")
    assert sha(ROOT / "mql5/Include/BotVang/AuthorPortfolio/Catalogue.mqh") == catalogue["catalogue_sha256"]
    definitions = [d for d in catalogue["catalogue"] if d["mode"] == 1]
    events = rows(SNAPSHOT)
    warmed = [e for e in events if e["event"] == "SOURCE_WARMED"]
    assert len(definitions) == len(warmed) == 8
    until = max(int(e["quote_ms"]) for e in events)
    seeds = []
    for d in definitions:
        event = next(e for e in warmed if e["provider"] == d["name"])
        first, warm = int(event["known_ms"]), int(event["quote_ms"])
        assert 1785542400000 <= first < warm <= until
        seeds.append({"provider": d["id"], "seed_ms": first, "warm_ms": warm, "until_ms": until})
    target = COMMON / "source-inputs" / run / "seeds.csv"
    target.parent.mkdir(parents=True, exist_ok=False)
    with target.open("x", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(seeds[0])); writer.writeheader(); writer.writerows(seeds)
    sources = read(WORK / "review-current-v4-ui.json")["sources"]
    for path, digest in sources.items():
        assert sha(path) == digest, path
    paths = [ROOT / p for p in REFERENCES.values()] + [CORE, Path(__file__),
             ROOT / "mql5/Scripts/BotVang/AuthorPortfolioSourceAudit.mq5", ROOT / "scripts/run-author-demo-terminal.ps1"]
    sources.update({str(p): sha(p) for p in paths})
    write(WORK / "source-inputs" / f"{run}.json", {"run": run, "seed_path": str(target), "seed_sha256": sha(target),
          "snapshot": str(SNAPSHOT), "snapshot_sha256": sha(SNAPSHOT), "definitions": definitions, "seeds": seeds,
          "sources": sources, "authority": "READ_ONLY_NO_ORDERS", "price_tolerance": 1e-8,
          "limits": "Broker candles retrieved now, not an archived byte-identical candle tape; compare all logged signal times/sequences and1500warmup bars. Independent calculators previously checked against source, not a new native TradingView run. No PnL or strategy changes."})
    print(json.dumps({"status": "PREPARED_READ_ONLY", "frames": 8, "july_requested": False}))


def expected(source, bars, tick, modules, core):
    module = modules[source]
    if source in (4, 11):
        raw = module["reference"](bars)[0]
    elif source == 12:
        raw = [r for r, _ in module["reference"](bars, tick)]
    else:
        values = module["reference"](bars) if source == 5 else module["rubber_band" if source == 7 else "three_bar"](bars)
        raw = [{k: v[i] for k, v in values.items()} for i in range(len(bars))]
    atr = core["atr14"](bars)
    result = []
    for i, (bar, r) in enumerate(zip(bars, raw)):
        buy, sell = (r["gimmeeBullSetup"], r["gimmeeBearSetup"]) if source == 12 else (r["buy"], r["sell"])
        row = {"closeTime": bar["closeTime"], "seq": i, "buy": int(buy), "sell": int(sell),
               "atr14": float(atr[i]), "entry": bar["close"] if buy or sell else math.nan,
               "stop": math.nan, "target": math.nan, "false_break": 0, "warning_owner": -1}
        if source == 5 and (buy or sell):
            row["stop"] = r["author_stop"]
        if source == 11:
            row["false_break"] = r["false_break"]
            if r["false_break"]:
                row["warning_owner"] = r["break_bar"]
            if buy or sell:
                row["target"] = r["move_target_y1"]
        if source == 12 and (buy or sell):
            name = "gimmeeBull" if buy else "gimmeeBear"
            row["entry"], row["stop"] = r[name+"Entry"], r[name+"Stop"]
        result.append(row)
    return result


def compare_logged(events, definition, expected_rows, warm):
    """Check every logged source event, including intentionally rejected entries."""
    actual = [e for e in events if e["event"] == "SOURCE_SIGNAL" and e["provider"] == definition["name"]]
    wanted = {(r["closeTime"], side): r for r in expected_rows if r["closeTime"] > warm
              for side, field in ((1, "buy"), (-1, "sell")) if r[field]}
    seen, failures = set(), []
    for e in actual:
        identity = (int(e["known_ms"]), int(e["side"]))
        r = wanted.get(identity)
        if identity in seen or r is None:
            failures.append({"provider": definition["id"], "signal": list(identity), "field": "extra_or_duplicate_signal"})
            continue
        seen.add(identity)
        for field, key in (("seq", "seq"), ("source_entry", "entry"), ("atr", "atr14")):
            if not same(e[field], r[key]):
                failures.append({"provider": definition["id"], "signal": list(identity), "field": field})
        if int(e["quote_ms"]) < identity[0]:
            failures.append({"provider": definition["id"], "signal": list(identity), "field": "before_known"})
        if definition["stop_mode"] == 0 and not same(e["stop"], r["stop"]):
            failures.append({"provider": definition["id"], "signal": list(identity), "field": "author_stop"})
        if definition["target_mode"] == 2 and not same(e["target"], r["target"]):
            failures.append({"provider": definition["id"], "signal": list(identity), "field": "author_target"})
    for identity in wanted.keys() - seen:
        failures.append({"provider": definition["id"], "signal": list(identity), "field": "missing_signal"})
    return len(actual), failures


def verify(run):
    prepared = read(WORK / "source-inputs" / f"{run}.json")
    assert sha(prepared["seed_path"]) == prepared["seed_sha256"]
    assert sha(SNAPSHOT) == prepared["snapshot_sha256"]
    for path, digest in prepared["sources"].items():
        assert sha(path) == digest, path
    launch = read(WORK / run / "launch.json")
    assert launch["mode"] == "SourceAudit" and launch["asset"] == "Btc" and launch["confirmed_last4"] == 6616
    assert "Enabled=0" in launch["configuration"] and "AllowLiveTrading=0" in launch["configuration"]
    folder = COMMON / "source-audits" / run
    meta = {r["key"]: r["value"] for r in rows(folder / "meta.csv")}
    assert meta["complete"] == "true" and meta["symbol"] == "BTCUSD" and meta["last4"] == "6616"
    assert meta["authority"] == "READ_ONLY_SOURCE_CALCULATION_NO_ORDERS"
    qualification = read(WORK / "qualification-btc-ui-v1.json")
    assert meta["account_key"] == qualification["account_key"]
    tick = float(meta["tick_size"])
    modules = {k: runpy.run_path(str(ROOT / p), run_name="unchanged_independent_source") for k, p in REFERENCES.items()}
    core = runpy.run_path(str(CORE), run_name="unchanged_atr_reference")
    grouped = defaultdict(list)
    for row in rows(folder / "samples.csv"):
        grouped[int(row["provider"])].append(row)
    assert len(grouped) == int(meta["frames"]) == 8
    events, checks, failures = rows(SNAPSHOT), [], []
    for d, seed in zip(prepared["definitions"], prepared["seeds"]):
        actual = grouped[d["id"]]
        bars = [{k: int(r[k]) if k in ("openTime", "closeTime") else float(r[k])
                 for k in ("openTime", "closeTime", "open", "high", "low", "close", "volume")} for r in actual]
        assert bars[0]["openTime"] == seed["seed_ms"] and all(b["closeTime"] <= seed["until_ms"] for b in bars)
        assert sum(b["closeTime"] <= seed["warm_ms"] for b in bars) == 1500
        assert all(b["closeTime"] - b["openTime"] == d["minutes"] * 60000 for b in bars)
        reference = expected(d["source"], bars, tick, modules, core)
        mismatches = []
        for i, (r, want) in enumerate(zip(actual, reference)):
            for field, value in want.items():
                if not same(r[field], value):
                    mismatches.append({"provider": d["id"], "seq": i, "field": field})
        cuts = sorted({1500, len(bars)//2, max(1, len(bars)-5)})
        for cut in cuts:
            partial = expected(d["source"], bars[:cut], tick, modules, core)
            assert all(same(r[k], reference[i][k]) for i, r in enumerate(partial) for k in r), (d["id"], "future_prefix")
        count, log_errors = compare_logged(events, d, reference, seed["warm_ms"])
        failures.extend(mismatches + log_errors)
        record = {"provider": d["id"], "method": d["name"], "bars": len(bars), "logged_signals": count,
                  "mismatched_fields": len(mismatches), "journal_errors": len(log_errors), "prefix_cuts": cuts}
        checks.append(record); print(json.dumps(record), flush=True)
    assert sum(c["bars"] for c in checks) == int(meta["samples"])
    report = {"status": "LIVE_DAY_SOURCE_AND_JOURNAL_MATCH" if not failures else "MISMATCH_NO_DEPLOYMENT",
              "checks": checks, "failures": failures, "tolerance": 1e-8, "limits": prepared["limits"],
              "input_hashes": {str(p): sha(p) for p in (SNAPSHOT, folder / "samples.csv", folder / "meta.csv", WORK / run / "launch.json")},
              "source_hashes": prepared["sources"], "strategy_rules_changed": False, "profit_improvement_claimed": False}
    write(WORK / run / "source-verification.json", report)
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("prepare", "verify"))
    parser.add_argument("--run", required=True)
    args = parser.parse_args()
    assert re.fullmatch(r"portfolio140_[a-z0-9_]+", args.run)
    (prepare if args.mode == "prepare" else verify)(args.run)
