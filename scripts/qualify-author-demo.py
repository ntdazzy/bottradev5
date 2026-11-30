"""Create activation evidence only from a confirmed, flat, mechanically tested demo."""
import argparse
import base64
import csv
import hashlib
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMMON = Path.home() / "AppData/Roaming/MetaQuotes/Terminal/Common/Files/ResearchSignals/demo123"


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def receipt_path(work, name):
    assert re.fullmatch(r"[A-Za-z0-9_-]{1,80}", name), "Safe qualification name required"
    return work / (name + ".json")


def continuation_balance(previous, identity, current_sources):
    assert previous["status"] == "DEMO_MECHANICS_VERIFIED"
    for key, value in identity.items():
        assert previous[key] == value, "Previous qualification identity changed"
    assert previous["lot"] == .01
    initial = float(previous["start_balance"])
    assert math.isfinite(initial) and initial > 0, "Invalid original session balance"
    immutable = [ROOT / "mql5/Include/BotVang/AuthorPortfolio" / name
                 for name in ("Contract.mqh", "Catalogue.mqh", "Sources.mqh")]
    for path in immutable:
        key = str(path)
        assert key in previous["sources"] and previous["sources"][key] == current_sources.get(key), "State contract or source routing changed"
    for key, value in previous["sources"].items():
        if Path(key).parent.name in ("AuthorObserver", "AuthorCandidates"):
            assert current_sources.get(key) == value, "Source equations changed; explicit migration required"
    return initial


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--asset", choices=("Gold", "Btc"), required=True)
    p.add_argument("--probe-run", required=True)
    p.add_argument("--smoke-run", required=True)
    p.add_argument("--confirmed-last4", type=int, required=True)
    p.add_argument("--symbol", required=True)
    p.add_argument("--start-balance", type=float, default=200)
    p.add_argument("--portfolio", action="store_true")
    p.add_argument("--review", default="review-current-v2")
    p.add_argument("--qualification-name")
    p.add_argument("--previous-qualification")
    args = p.parse_args()
    global COMMON
    if args.portfolio: COMMON = COMMON.parent / "portfolio126"
    work = ROOT / ("local/author-portfolio-20261011" if args.portfolio else "local/author-demo-20261010")
    for name in (args.probe_run, args.smoke_run):
        assert name.replace("_", "").isalnum(), "Safe run name required"
    destination = receipt_path(work, args.qualification_name or "qualification-"+args.asset.lower())
    assert not destination.exists(), "Do not overwrite qualification"
    path = COMMON / "probes" / (args.probe_run+".csv")
    with path.open(encoding="utf-8-sig", newline="") as f:
        probe_rows = list(csv.DictReader(f))
    probe = dict((r["key"], r["value"]) for r in probe_rows if r["key"] != "owned_deal_b64")
    actual_deals = [json.loads(base64.b64decode(r["value"], validate=True)) for r in probe_rows if r["key"] == "owned_deal_b64"]
    assert probe["connected"] == "1" and probe["demo"] == probe["hedging"] == "true"
    assert probe["currency"] == "USD" and int(probe["account_last4"]) == args.confirmed_last4
    assert abs(float(probe["balance"])-args.start_balance) <= .01
    assert probe["positions"] == probe["orders"] == "0"
    available_symbols = {r["value"] for r in probe_rows if r["key"] == "symbol"}
    assert args.symbol in available_symbols and float(probe[args.symbol+".bid"]) > 0
    assert len(probe["account_key"]) == 64
    smoke_path = COMMON / "smoke" / args.smoke_run / "result.csv"
    with smoke_path.open(encoding="utf-8-sig", newline="") as f:
        result = list(csv.DictReader(f))
    if args.portfolio:
        assert len(result)==3 and {int(r["provider"]) for r in result}==({3,9,19} if args.asset=="Gold" else {6,8,20})
        assert [int(r["side"]) for r in result]==[1,-1,1]
        for r in result:
            assert r["demo"]==r["filled"]==r["closed"]==r["protected"]=="true"
            assert int(r["last4"])==args.confirmed_last4 and r["symbol"]==args.symbol and float(r["lot"])==.01
            assert r["positions_remaining"]==r["orders_remaining"]=="0"
            assert r["authority"]=="MECHANICAL_DEMO_TEST_NOT_STRATEGY_PROFIT"
        s={**result[0],"net":str(sum(float(r["net"]) for r in result))}
    else:
        assert len(result) == 1
        s = result[0]
    assert s["demo"] == s["filled"] == s["closed"] == "true" and int(s["last4"]) == args.confirmed_last4
    assert s["symbol"] == args.symbol and float(s["lot"]) == .01
    assert s["positions_remaining"] == s["orders_remaining"] == "0"
    assert s["authority"] == "MECHANICAL_DEMO_TEST_NOT_STRATEGY_PROFIT"
    smoke_launch = work / args.smoke_run / "launch.json"
    launch = json.loads(smoke_launch.read_text(encoding="utf-8-sig"))
    assert launch["asset"] == args.asset and launch["confirmed_last4"] == args.confirmed_last4
    assert f"InpAccountKey={probe['account_key']}\r\n" in launch["settings"]
    journal_paths=[COMMON/"smoke"/args.smoke_run/f"case_{r['provider']}/events.csv" for r in result] if args.portfolio else [COMMON/"smoke"/args.smoke_run/"events.csv"]
    journal=[]
    for journal_path in journal_paths:
        with journal_path.open(encoding="utf-8-sig", newline="") as f: journal.extend(csv.DictReader(f))
    filled = [r for r in journal if r["event"] == "MECHANICAL_FILLED"]
    settled = [r for r in journal if r["event"] == "MECHANICAL_SETTLED"]
    assert len(filled)==len(settled)==(3 if args.portfolio else 1)
    assert {r["position_id"] for r in filled}=={r["position_id"] for r in settled}
    positions={r["position_id"] for r in filled}; assert len(positions)==len(filled)
    deals = [d for d in actual_deals if str(d["position"]) in positions]
    for position in positions:
        own=[d for d in deals if str(d["position"])==position]
        assert abs(sum(d["volume"] for d in own if d["entry"]==0)-.01)<1e-10
        assert abs(sum(d["volume"] for d in own if d["entry"]==1)-.01)<1e-10
        assert min(d["time_ms"] for d in own if d["entry"]==0)<=max(d["time_ms"] for d in own if d["entry"]==1)
    if args.portfolio:
        protected=[r for r in journal if r["event"]=="MECHANICAL_PROTECTION_VERIFIED"]
        assert {r["position_id"] for r in protected}==positions
    net = sum(d[k] for d in deals for k in ("profit", "commission", "swap", "fee"))
    assert abs(net-float(s["net"])) < 1e-7
    assert min(d["time_ms"] for d in deals if d["entry"] == 0) <= max(d["time_ms"] for d in deals if d["entry"] == 1)
    # Until the full review record exists, neither code tests nor one server deal opens activation.
    assert args.review.replace("-", "").replace("_", "").isalnum()
    review_path = work/(args.review+".json") if args.portfolio else work/"review-current-v2.json"
    review = json.loads(review_path.read_text())
    assert review["status"] == "CODE_REVIEW_AND_RELEVANT_CHECKS_COMPLETED"
    assert review["demo_activation_not_yet_claimed"]
    evidence = {str(p):digest(p) for p in [path,smoke_path,*journal_paths,smoke_launch,review_path]}
    for file, expected in review.get("evidence", {}).items(): assert digest(file)==expected; evidence[file]=expected
    for file, sha in review["sources"].items():
        assert digest(file) == sha, "Reviewed source changed"
    compiler=ROOT/("local/author-portfolio-20261011/compile-terminal/MQL5" if args.portfolio else "local/author-observer-20261010/compile-terminal/MQL5")
    binary=compiler/("Experts/BotVang/PortfolioMultiDemo.ex5" if args.portfolio else "Experts/BotVang/ResearchMultiDemo.ex5")
    assert digest(binary) == review["binary_sha256"]
    smoke_name="Scripts/BotVang/AuthorPortfolioBrokerProbe" if args.portfolio else "Scripts/BotVang/AuthorDemoBrokerProbe"
    smoke_binary=compiler/(smoke_name+".ex5")
    assert digest(smoke_binary) == review["binaries"][smoke_name] == launch["binary_sha256"]
    if args.portfolio:
        probe_launch=work/args.probe_run/"launch.json"; probe_record=json.loads(probe_launch.read_text(encoding="utf-8-sig"))
        assert probe_record["binary_sha256"]==review["binaries"]["Scripts/BotVang/AuthorPortfolioAccountProbe"]
        assert probe_record["mode"]=="Probe" and probe_record["asset"]==args.asset and probe_record["confirmed_last4"]==args.confirmed_last4
        evidence[str(probe_launch)]=digest(probe_launch)
    initial_balance = args.start_balance
    previous_path = None
    if args.previous_qualification:
        assert args.portfolio, "Continuation is only supported for the same portfolio state format"
        previous_path = receipt_path(work, args.previous_qualification)
        previous = json.loads(previous_path.read_text(encoding="utf-8-sig"))
        initial_balance = continuation_balance(previous, {"asset": args.asset, "last4": args.confirmed_last4,
            "account_key": probe["account_key"], "symbol": args.symbol}, review["sources"])
        assert (COMMON/"accounts"/probe["account_key"]/args.symbol/"state.bin").is_file(), "Previous session state required"
        for file, expected in previous["evidence"].items():
            assert digest(file)==expected, "Previous qualification evidence changed"
        evidence[str(previous_path)] = digest(previous_path)
    elif args.portfolio:
        assert not (COMMON/"accounts"/probe["account_key"]/args.symbol/"state.bin").exists(), "Existing session requires its previous qualification"
    result = {"status": "DEMO_MECHANICS_VERIFIED", "asset": args.asset, "last4": args.confirmed_last4,
              "account_key": probe["account_key"], "symbol": args.symbol, "start_balance": initial_balance,
              "current_balance_at_qualification": args.start_balance,
              "previous_qualification": str(previous_path) if previous_path else None,
              "lot": .01, "binary_sha256": digest(binary), "sources": review["sources"], "evidence": evidence,
              "not_profitable_or_complete_original_author_strategy_claim": True}
    destination.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
    print(json.dumps({"status": result["status"], "asset": args.asset, "last4": args.confirmed_last4, "not_profit_validation": True}), flush=True)


if __name__ == "__main__":
    main()
