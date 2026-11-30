"""Prepare the locked26 September observations for the existing native checker."""
import argparse
import csv
import json
import math
import os
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HELP = runpy.run_path(str(ROOT / "scripts/check-author-demo-source.py"), run_name="verified_demo_source_helpers")
sha, read = HELP["sha"], HELP["read"]
WORK = ROOT / "local/author-portfolio-20261011"
STUDY = WORK / "september141"
COMMON = Path(os.environ["APPDATA"]) / "MetaQuotes/Terminal/Common/Files"
FIELDS = ["known", "seq", "buy", "sell", "atr14", "entry", "stop", "target", "false_break", "warning_owner"]
EXTRA = {
    2: "local/luxalgo-research-20261010/institutional-trap-v1/verify-signals-v2.py",
    3: "local/luxalgo-research-20261009/reclaimed-ob-v1/verify-signals-v2.py",
    6: "local/luxalgo-research-20261009/exit-transfer-batch-v2/verify-signals.py",
    8: "local/luxalgo-research-20261009/exit-transfer-batch-v2/verify-signals.py",
    9: "local/luxalgo-research-20261010/swings-modes-v1/verify-signals.py",
    13: "local/luxalgo-research-20261010/eighty-percent-v1/verify-source-full.py",
}


def write_csv(path, fields, rows):
    def clean(value):
        return "" if value is None or isinstance(value, float) and not math.isfinite(value) else value
    with Path(path).open("x", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows({k: clean(v) for k, v in r.items()} for r in rows)


def raw_reference(source, bars, minutes, tick, modules):
    module = modules.get(source)
    if source == 2:
        return module["reference"](bars)
    if source in (4, 11):
        return module["reference"](bars)[0]
    if source in (12, 13):
        args = (bars, tick) if source == 12 else (bars, minutes, tick)
        return [row for row, _ in module["reference"](*args)]
    if source == 1:
        # Original IMFVG expressions with width0 and both display sides enabled.
        return [{"buy": int(n >= 3 and bars[n-3]["low"] > bars[n-1]["high"] and bars[n-2]["close"] < bars[n-3]["low"] and b["close"] > bars[n-3]["low"]),
                 "sell": int(n >= 3 and bars[n-1]["low"] > bars[n-3]["high"] and bars[n-2]["close"] > bars[n-3]["high"] and b["close"] < bars[n-3]["high"])}
                for n, b in enumerate(bars)]
    if source in (6, 8):
        buy, sell, values = module["reference"]("supertrend" if source == 8 else "rsi-failure", bars)
        values = {**values, "buy": buy, "sell": sell}
    else:
        name = {7: "rubber_band", 10: "three_bar"}.get(source, "reference")
        values = module[name](bars)
        if source == 9:
            values = {**values, "buy": values["test_buy"], "sell": values["test_sell"]}
    return [{k: float(v[n]) for k, v in values.items()} for n in range(len(bars))]


def normalize(source, bars, raw, core):
    atr, owner, result = core["atr14"](bars), -1, []
    for n, (b, r) in enumerate(zip(bars, raw, strict=True)):
        buy = int(r["gimmeeBullSetup"] if source == 12 else r.get("buy", r.get("bull", 0)))
        sell = int(r["gimmeeBearSetup"] if source == 12 else r.get("sell", r.get("bear", 0)))
        row = dict.fromkeys(FIELDS)
        row.update(known=b["closeTime"], seq=n, buy=buy, sell=sell, atr14=float(atr[n]), false_break=0, warning_owner=-1)
        if buy or sell:
            row["entry"] = b["close"]
        if source == 5 and (buy or sell):
            row["stop"] = r["author_stop"]
        if source == 11:
            if r["false_break"]:
                row.update(false_break=1, warning_owner=int(r["break_bar"]))
            if buy or sell:
                row["target"] = r["move_target_y1"]
        if source == 12 and (buy or sell):
            prefix = "gimmeeBull" if buy else "gimmeeBear"
            row.update(entry=r[prefix+"Entry"], stop=r[prefix+"Stop"])
        if source == 13:
            if r["newSession"]:
                owner = -1
            if r["stopOut"]:
                row.update(false_break=1, warning_owner=owner)
            if buy or sell:
                row["target"], owner = (r["priorHigh"] if buy else r["priorLow"]), n
        result.append(row)
    return result


def main():
    parser = argparse.ArgumentParser(); parser.add_argument("--run", required=True); args = parser.parse_args()
    assert args.run.startswith("portfolio141_") and args.run.replace("_", "").isalnum()
    lock_path = ROOT / "docs/research/141-september-validation-lock.json"
    assert sha(lock_path) == lock_path.with_suffix(".sha256").read_text().strip()
    lock = read(lock_path)
    membership = ROOT / lock["membership"]["path"]
    assert sha(membership) == lock["membership"]["sha256"]
    catalogue = read(WORK / "code-isolation.json")
    assert sha(ROOT / "mql5/Include/BotVang/AuthorPortfolio/Catalogue.mqh") == catalogue["catalogue_sha256"]
    data_path = STUDY / "data/receipt.json"
    receipt = read(data_path)
    assert receipt["status"] == "SEPTEMBER_RAW_QUOTES_AND_CANDLES_CHECKED" and receipt["lock_sha256"] == sha(lock_path)
    old = read(WORK / "portfolio133_sources_v3/prepared.json")
    assert sha(old["levels"]) == old["levels_sha256"]
    record, native = WORK / args.run, COMMON / "ResearchSignals/portfolio126/checks" / args.run
    record.mkdir(exist_ok=False); native.mkdir(parents=True, exist_ok=False)
    sources = dict(read(WORK / "review-current-v4-ui.json")["sources"])
    for path, digest in sources.items():
        assert sha(path) == digest, path
    references = {**HELP["REFERENCES"], **EXTRA}
    trap_proof = read(ROOT / "docs/research/109-institutional-trap-verification-supplement.json")
    assert EXTRA[2] == trap_proof["signal_verifier"] and sha(ROOT / EXTRA[2]) == trap_proof["signal_verifier_sha256"]
    sources.update({str(ROOT / path): sha(ROOT / path) for path in set(references.values())})
    source_pine = ROOT / "docs/pine/luxalgo-library-20261007/all-sources/fvg-instantaneous-mitigation-signals.pine"
    assert sha(source_pine) == "a0a347174dde0bcdb237cd4f2785f08e7d58601b1d0e8b8d356e48a47553ca78"
    for path in (source_pine, HELP["CORE"], Path(__file__), ROOT / "scripts/check-author-demo-source.py"):
        sources[str(path)] = sha(path)
    modules = {k: runpy.run_path(str(ROOT / path), run_name="frozen_reference") for k, path in references.items()}
    core = runpy.run_path(str(HELP["CORE"]), run_name="unchanged_atr")
    HELP["write"](record / "before-source.json", {"sources": sources, "lock_sha256": sha(lock_path), "data_receipt_sha256": sha(data_path)})
    inputs, cases, manifest = {}, [], []
    relative = lambda p: str(Path(p).relative_to(COMMON)).replace("/", "\\")
    for d, member in zip(catalogue["catalogue"], read(membership)["members"], strict=True):
        key = (member["symbol"], member["minutes"])
        market = next(m for m in receipt["datasets"] if (m["symbol"], m["minutes"]) == key)
        assert sha(market["path"]) == market["sha256"]
        bars = read(market["path"]); tick = market["spec"]["tick_size"]
        if key not in inputs:
            path = native / f"{key[0]}_m{key[1]}_bars.csv"
            write_csv(path, list(bars[0]), bars); inputs[key] = path
        raw = raw_reference(d["source"], bars, d["minutes"], tick, modules)
        reference = record / f"raw_{d['id']}.csv"
        write_csv(reference, list(raw[0]), raw)
        expected = record / f"expected_{d['id']}.csv"
        expected_rows = normalize(d["source"], bars, raw, core)
        write_csv(expected, FIELDS, expected_rows)
        limit = max(80, len(bars)//3)
        short = normalize(d["source"], bars[:limit], raw_reference(d["source"], bars[:limit], d["minutes"], tick, modules), core)
        assert all(HELP["same"](v, expected_rows[n][k]) for n, r in enumerate(short) for k, v in r.items()), (d["id"], "independent_prefix")
        output, prefix, copied = (native / f"source_{d['id']}{suffix}.csv" for suffix in ("", "_prefix", "_copy"))
        for dest, cap, copy in ((output, 0, 0), (prefix, limit, 0), (copied, 0, 1)):
            manifest.append(dict(provider=d["id"], tick=tick, input=relative(inputs[key]), output=relative(dest), limit=cap, copied=copy))
        cases.append({"provider": d["id"], "name": d["name"], "symbol": key[0], "bars": len(bars), "input": str(inputs[key]),
                      "input_sha256": sha(inputs[key]), "reference": str(reference), "reference_sha256": sha(reference),
                      "expected": str(expected), "expected_sha256": sha(expected), "output": str(output), "prefix_output": str(prefix),
                      "copied_output": str(copied), "prefix_bars": limit})
        print(json.dumps({"provider": d["id"], "method": d["name"], "bars": len(bars), "independent_prefix": True}), flush=True)
    manifest_path = native / "manifest.csv"
    write_csv(manifest_path, list(manifest[0]), manifest)
    HELP["write"](record / "prepared.json", {"run": args.run, "runs": len(manifest), "native": str(native), "cases": cases, "sources": sources,
                  "upstream_checks": {str(data_path): sha(data_path), str(lock_path): sha(lock_path), str(membership): sha(membership)},
                  "manifest": str(manifest_path), "manifest_relative": relative(manifest_path), "manifest_sha256": sha(manifest_path),
                  "levels": old["levels"], "levels_relative": old["levels_relative"], "levels_sha256": old["levels_sha256"],
                  "level_cases": old["level_cases"], "september_authorized": True, "money_opened": False})


if __name__ == "__main__":
    main()
