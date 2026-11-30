"""Locked October1-10 comparison, reusing the verified source and money engines."""
import argparse
import csv
import io
import json
import math
import re
import runpy
import zipfile
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "local/author-portfolio-20261011"
OUT = WORK / "october143"
LOCK = ROOT / "docs/research/143-october-cross-check-lock.json"
REUSE = {
    "data": ("scripts/prepare-author-september-data.py", "410600af8de37a15ccbc46b01da5e4b9a6b7716d6f6f56d486c12eac73b22c08"),
    "source": ("scripts/prepare-author-september-sources.py", "83d575e141b8484f39835ef0b540b2f8ec2b1ed241caf176d36d798c01521109"),
    "money": ("scripts/measure-author-september.py", "878c744c8da17409984bb8cfe51cfea453361d52780d49a5c4340996e1c8dab5"),
}


def sha(path):
    import hashlib
    with Path(path).open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write(path, value):
    with Path(path).open("x", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, allow_nan=False)


def load():
    assert sha(LOCK) == LOCK.with_suffix(".sha256").read_text().strip()
    lock = read(LOCK)
    for key in ("candidate_lock", "september_definition"):
        assert sha(ROOT / lock[key]["path"]) == lock[key]["sha256"]
    candidate = read(ROOT / lock["candidate_lock"]["path"])
    old = read(ROOT / lock["september_definition"]["path"])
    membership = ROOT / old["membership"]["path"]
    assert sha(membership) == old["membership"]["sha256"]
    catalogue = read(WORK / "code-isolation.json")
    assert sha(ROOT / "mql5/Include/BotVang/AuthorPortfolio/Catalogue.mqh") == catalogue["catalogue_sha256"]
    assert len(candidate["members"]) == 4
    for member in candidate["members"]:
        assert member == next(d for d in catalogue["catalogue"] if d["id"] == member["id"])
    reuse = {}
    for name, (path, digest) in REUSE.items():
        assert sha(ROOT / path) == digest
        reuse[name] = runpy.run_path(str(ROOT / path), run_name="unchanged_research_functions")
    return lock, candidate, old, read(membership)["members"], catalogue["catalogue"], reuse


def october_quote(row, symbol, previous, stop):
    assert len(row) == 5 and row[0] == "exness" and row[1] == symbol
    at = datetime.fromisoformat(row[2].replace("Z", "+00:00"))
    assert at.utcoffset() == timedelta(0) and at.microsecond % 1000 == 0
    assert at.year == 2026 and at.month == 10, "Wrong archive month"
    delta = at - datetime(1970, 1, 1, tzinfo=timezone.utc)
    ms = delta.days*86400000 + delta.seconds*1000 + delta.microseconds//1000
    assert ms >= previous, "Nonmonotonic source timestamps"
    if ms >= stop:
        return ms, None
    bid, ask = Decimal(row[3]), Decimal(row[4])
    assert bid.is_finite() and ask.is_finite() and bid > 0 and ask >= bid
    b, a = float(bid), float(ask)
    assert math.isfinite(b) and math.isfinite(a) and Decimal(str(b)) == bid and Decimal(str(a)) == ask
    return ms, (ms, b, a)


def data():
    lock, candidate, old, members, catalogue, reuse = load()
    d = reuse["data"]
    core = runpy.run_path(str(reuse["source"]["HELP"]["CORE"]), run_name="time_helpers")
    stop = core["ms"](lock["collection_to_exclusive_utc"])
    prior_path = WORK / "september141/data/receipt.json"
    assert sha(prior_path) == "dc99f9fca6efd1db02712eeb8994c36ac6488916230d7b0590f1ff1798f8bfa0"
    prior = read(prior_path)
    folder = OUT / "data"; folder.mkdir(parents=True, exist_ok=False)
    write(folder / "before-data.json", {"lock_sha256": sha(LOCK), "script_sha256": sha(__file__),
                                       "september_receipt_sha256": sha(prior_path)})
    datasets = []
    for symbol in lock["symbols"]:
        market = next(r for r in prior["datasets"] if r["symbol"] == symbol)
        assert sha(market["quote_path"]) == market["quotes_sha256"]
        seed = np.load(market["quote_path"], mmap_mode="r", allow_pickle=False)
        archive = OUT / "raw" / symbol / f"Exness_{symbol}_2026_10.zip"
        archive_hash = sha(archive); name = f"Exness_{symbol}_2026_10.csv"
        blocks, buffer, daily = [], [], {}
        previous, metadata_only = -1, 0
        with zipfile.ZipFile(archive) as zipped:
            assert zipped.namelist() == [name]
            info = zipped.getinfo(name)
            with zipped.open(name) as binary:
                reader = csv.reader(io.TextIOWrapper(binary, encoding="utf-8-sig", newline=""))
                assert next(reader) == ["Exness", "Symbol", "Timestamp", "Bid", "Ask"]
                for row in reader:
                    at, quote = october_quote(row, symbol, previous, stop)
                    previous = at
                    if quote is None:
                        metadata_only += 1
                        continue
                    daily[row[2][:10]] = daily.get(row[2][:10], 0) + 1
                    buffer.append(quote)
                    if len(buffer) == 100000:
                        blocks.append(np.array(buffer, dtype=d["DTYPE"])); buffer = []
                if buffer:
                    blocks.append(np.array(buffer, dtype=d["DTYPE"]))
        assert blocks and metadata_only > 0, "Archive does not prove coverage through cutoff"
        october = np.concatenate(blocks)
        del blocks, buffer
        assert int(seed["ms"][-1]) < int(october["ms"][0]) and np.all(october["ms"] < stop)
        quotes = np.concatenate((seed, october))
        assert np.all(quotes["ms"][1:] >= quotes["ms"][:-1]) and sha(archive) == archive_hash
        quote_path = folder / f"{symbol}_quotes.npy"
        np.save(quote_path, quotes, allow_pickle=False)
        assert np.array_equal(np.load(quote_path, mmap_mode="r", allow_pickle=False), quotes)
        quote_hash = sha(quote_path)
        for minutes in (1, 5, 15, 60):
            bars = d["candles"](quotes, minutes)
            path = folder / f"{symbol}_m{minutes}.json"
            write(path, bars)
            datasets.append({"symbol": symbol, "minutes": minutes, "path": str(path), "sha256": sha(path),
                             "bars": len(bars), "quote_path": str(quote_path), "quotes_sha256": quote_hash,
                             "quotes": len(quotes), "new_october_quotes": len(october), "daily_october_quotes": daily,
                             "source_zip": str(archive), "source_zip_sha256": archive_hash, "crc32": f"{info.CRC:08x}",
                             "full_container_crc_read": True, "later_rows_timestamps_only": metadata_only,
                             "price_cutoff_exclusive_ms": stop, "spec": market["spec"], "source_rows_skipped_inside_period": 0})
        print(json.dumps({"symbol": symbol, "october_quotes": len(october), "total_with_seed": len(quotes),
                          "later_prices_used": False}), flush=True)
        del quotes, october, seed
    write(folder / "receipt.json", {"status": "OCTOBER_CUTOFF_QUOTES_AND_CANDLES_CHECKED", "datasets": datasets,
          "lock_sha256": sha(LOCK), "script_sha256": sha(__file__), "september_receipt_sha256": sha(prior_path)})


def sources(run):
    lock, candidate, old, members, catalogue, reuse = load()
    s = reuse["source"]; common = s["COMMON"]
    receipt_path = OUT / "data/receipt.json"; receipt = read(receipt_path)
    assert receipt["status"] == "OCTOBER_CUTOFF_QUOTES_AND_CANDLES_CHECKED" and receipt["lock_sha256"] == sha(LOCK)
    record, native = WORK/run, common/"ResearchSignals/portfolio126/checks"/run
    record.mkdir(exist_ok=False); native.mkdir(parents=True, exist_ok=False)
    prior = read(WORK / "portfolio141_sources_v4/prepared.json")
    for path, digest in prior["sources"].items():
        assert sha(path) == digest
    code = {**prior["sources"], str(Path(__file__)): sha(__file__)}
    refs = {**s["HELP"]["REFERENCES"], **s["EXTRA"]}
    modules = {k: runpy.run_path(str(ROOT/p), run_name="unchanged_source") for k,p in refs.items()}
    core = runpy.run_path(str(s["HELP"]["CORE"]), run_name="unchanged_atr")
    cut = core["ms"]("2026-10-06T00:00:00+07:00")
    write(record/"before-source.json", {"lock_sha256": sha(LOCK), "sources": code, "data_receipt_sha256": sha(receipt_path)})
    inputs, cases, manifest = {}, [], []
    relative = lambda p: str(Path(p).relative_to(common)).replace("/", "\\")
    for definition, member in zip(catalogue, members, strict=True):
        key = (member["symbol"], member["minutes"])
        market = next(m for m in receipt["datasets"] if (m["symbol"], m["minutes"]) == key)
        assert sha(market["path"]) == market["sha256"]
        bars = read(market["path"]); tick = market["spec"]["tick_size"]
        if key not in inputs:
            inputs[key] = native/f"{key[0]}_m{key[1]}_bars.csv"
            s["write_csv"](inputs[key], list(bars[0]), bars)
        raw = s["raw_reference"](definition["source"], bars, definition["minutes"], tick, modules)
        expected_rows = s["normalize"](definition["source"], bars, raw, core)
        reference, expected = record/f"raw_{definition['id']}.csv", record/f"expected_{definition['id']}.csv"
        s["write_csv"](reference, list(raw[0]), raw); s["write_csv"](expected, s["FIELDS"], expected_rows)
        limit = sum(b["closeTime"] < cut for b in bars)
        assert 0 < limit < len(bars)
        partial = s["normalize"](definition["source"], bars[:limit],
                    s["raw_reference"](definition["source"], bars[:limit], definition["minutes"], tick, modules), core)
        assert all(s["HELP"]["same"](value, expected_rows[i][field]) for i,r in enumerate(partial) for field,value in r.items())
        output, prefix, copied = (native/f"source_{definition['id']}{suffix}.csv" for suffix in ("", "_prefix", "_copy"))
        for dest, cap, clone in ((output,0,0), (prefix,limit,0), (copied,0,1)):
            manifest.append(dict(provider=definition["id"], tick=tick, input=relative(inputs[key]), output=relative(dest), limit=cap, copied=clone))
        cases.append(dict(provider=definition["id"], name=definition["name"], symbol=key[0], bars=len(bars),
                          input=str(inputs[key]), input_sha256=sha(inputs[key]), reference=str(reference), reference_sha256=sha(reference),
                          expected=str(expected), expected_sha256=sha(expected), output=str(output), prefix_output=str(prefix),
                          copied_output=str(copied), prefix_bars=limit))
        print(json.dumps({"provider": definition["id"], "bars": len(bars), "independent_prefix": True}), flush=True)
    path = native/"manifest.csv"; s["write_csv"](path, list(manifest[0]), manifest)
    write(record/"prepared.json", dict(run=run, runs=78, native=str(native), cases=cases, sources=code,
          upstream_checks={str(LOCK):sha(LOCK), str(receipt_path):sha(receipt_path)},
          manifest=str(path), manifest_relative=relative(path), manifest_sha256=sha(path),
          levels=prior["levels"], levels_relative=prior["levels_relative"], levels_sha256=prior["levels_sha256"],
          level_cases=prior["level_cases"], money_opened=False))


def money(run, source_run):
    lock, candidate, old, members, catalogue, reuse = load()
    m = reuse["money"]
    source_dir = WORK/source_run
    prepared, gate = read(source_dir/"prepared.json"), read(source_dir/"verification.json")
    assert gate["status"] == "ALL_PORTFOLIO_INTEGRATION_CHECKS_MATCH" and gate["prepared_sha256"] == sha(source_dir/"prepared.json")
    for path,digest in {**prepared["sources"], **prepared["upstream_checks"]}.items():
        assert sha(path) == digest
    receipt_path = OUT/"data/receipt.json"; receipt = read(receipt_path)
    modules = {name:runpy.run_path(str(ROOT/path), run_name="unchanged_money") for name,path in m["HELPERS"].items()}
    core = modules["core"]
    start, stop = core["ms"](lock["evaluation_from_local"]), core["ms"](lock["evaluation_to_exclusive_local"])
    cut = core["ms"]("2026-10-06T00:00:00+07:00")
    folder = OUT/run; folder.mkdir(exist_ok=False)
    helper_paths = [ROOT/path for path in m["HELPERS"].values()] + [ROOT/"scripts/measure-author-stop-overlap.py", Path(__file__)]
    hashes = {str(p):sha(p) for p in helper_paths}
    write(folder/"before-money.json", {"lock_sha256":sha(LOCK), "candidate_lock_sha256":lock["candidate_lock"]["sha256"],
          "data_receipt_sha256":sha(receipt_path), "source_gate_sha256":sha(source_dir/"verification.json"), "helper_hashes":hashes})
    counts = runpy.run_path(str(ROOT/"scripts/measure-author-stop-overlap.py"), run_name="unchanged_outcome")["outcome"]
    selected = {d["id"] for d in candidate["members"]}
    results, comparisons = [], []
    for symbol in lock["symbols"]:
        market = next(d for d in receipt["datasets"] if d["symbol"] == symbol)
        assert sha(market["quote_path"]) == market["quotes_sha256"]
        values = np.load(market["quote_path"], mmap_mode="r", allow_pickle=False)
        q = core["Quotes"](values); end = int(np.searchsorted(values["ms"],stop,"left"))-1
        prefix_q = core["Quotes"](values[:int(np.searchsorted(values["ms"],cut,"left"))])
        all_trades = []
        def statistics(ts):
            return counts(ts, .01*market["spec"]["contract_size"], float(values["bid"][end]), float(values["ask"][end]))
        for definition, member, case in zip(catalogue, members, prepared["cases"], strict=True):
            if member["symbol"] != symbol: continue
            assert definition["id"] == case["provider"]
            for key in ("reference", "expected"): assert sha(case[key]) == case[key+"_sha256"]
            verified = next(r for r in gate["sources"] if r["provider"] == definition["id"])
            assert sha(case["output"]) == verified["output_sha256"]
            raw, normalized = m["numeric_rows"](case["reference"]), m["numeric_rows"](case["expected"])
            trades, rejected = m["plans"](modules,definition,q,raw,normalized,start,stop,market["spec"])
            m["check_plans"](modules,definition,q,values,raw,normalized,start,stop,market["spec"],trades,rejected)
            full_prefix,_ = m["plans"](modules,definition,q,raw,normalized,start,cut,market["spec"])
            n = sum(r["known"] < cut for r in normalized)
            short_prefix,_ = m["plans"](modules,definition,prefix_q,raw[:n],normalized[:n],start,cut,market["spec"])
            assert m["visible_trades"](full_prefix) == m["visible_trades"](short_prefix)
            cash = modules["cash"]["ledger"](q,trades,start,stop,market["spec"],[.01])
            modules["cash_check"]["check_cash"](values,{"trades":trades,"money":cash},start,stop,market["spec"])
            detail = dict(provider=definition["id"], name=definition["name"], symbol=symbol, definition=definition,
                          selected=definition["id"] in selected, trades=trades, rejected_or_unfilled=rejected,
                          money=cash[0], counts=statistics(trades), future_prefix_passed=True,
                          by_side={str(side):statistics([t for t in trades if t["side"]==side]) for side in (1,-1)})
            path = folder/f"provider_{definition['id']}.json"; write(path,detail)
            results.append({k:detail[k] for k in ("provider","name","symbol","selected","counts","money","by_side")} | {"file_sha256":sha(path)})
            all_trades.extend({**t,"provider":definition["id"],"method":definition["name"]} for t in trades)
            print(json.dumps({"provider":definition["id"],"selected":detail["selected"],"closed":detail["counts"]["closed"],
                              "total_usd":cash[0]["equity_change_usd"]}),flush=True)
        groups = {}
        for label,ts in (("control26",all_trades),("candidate4",[t for t in all_trades if t["provider"] in selected])):
            ts.sort(key=lambda t:(t["entry_index"],t["method"]))
            cash = modules["cash"]["ledger"](q,ts,start,stop,market["spec"],[.01])
            modules["cash_check"]["check_cash"](values,{"trades":ts,"money":cash},start,stop,market["spec"])
            detail = dict(symbol=symbol,group=label,trades=ts,money=cash[0],counts=statistics(ts),
                          by_side={str(side):statistics([t for t in ts if t["side"]==side]) for side in (1,-1)})
            path = folder/f"{symbol}_{label}.json"; write(path,detail)
            groups[label] = {k:v for k,v in detail.items() if k!="trades"} | {"file_sha256":sha(path)}
        base,chosen = groups["control26"]["money"],groups["candidate4"]["money"]
        comparison = dict(symbol=symbol,groups=groups,profit_change_usd=chosen["equity_change_usd"]-base["equity_change_usd"],
                          drawdown_change_usd=chosen["max_drawdown_usd"]-base["max_drawdown_usd"])
        comparisons.append(comparison)
        print(json.dumps({"comparison":symbol,"control":base["equity_change_usd"],"candidate":chosen["equity_change_usd"],
                          "control_dd":base["max_drawdown_usd"],"candidate_dd":chosen["max_drawdown_usd"],
                          "candidate_funding":chosen["fixed_leverage_funding_bound_passed"]}),flush=True)
    for path,digest in hashes.items(): assert sha(path)==digest
    assert len(results)==26 and sum(r["selected"] for r in results)==4
    write(folder/"verification.json", {"status":"LOCKED4_VS26_OCTOBER_CHECKED","results":results,"comparisons":comparisons,
          "lock_sha256":sha(LOCK),"candidate_lock_sha256":lock["candidate_lock"]["sha256"],"helper_hashes":hashes,
          "before_money_sha256":sha(folder/"before-money.json"),"evaluation_days":10,"live_changes":False,
          "retrospective_not_forward":True,"additional_fees_zero":True})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode",choices=("data","sources","money"))
    parser.add_argument("--run")
    parser.add_argument("--source-run")
    args = parser.parse_args()
    if args.mode != "data": assert args.run and re.fullmatch(r"portfolio143_[a-z0-9_]+",args.run)
    if args.mode == "money": assert args.source_run and re.fullmatch(r"portfolio143_[a-z0-9_]+",args.source_run)
    if args.mode == "data": data()
    elif args.mode == "sources": sources(args.run)
    else: money(args.run,args.source_run)
