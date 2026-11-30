"""Check completed native price events; never count forced end-of-test closes as strategy exits."""
import argparse
import csv
import hashlib
import json
from collections import Counter
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMMON = Path.home() / "AppData/Roaming/MetaQuotes/Terminal/Common/Files/ResearchSignals/demo123/tester"


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def events(run, symbol):
    path = COMMON / run / symbol / "events.csv"
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f)), path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run")
    parser.add_argument("--symbol", choices=("XAUUSDm", "BTCUSDm"), required=True)
    parser.add_argument("--prefix-run")
    parser.add_argument("--compare-full-run")
    parser.add_argument("--portfolio", action="store_true")
    args = parser.parse_args()
    assert not (args.prefix_run and args.compare_full_run)
    global COMMON
    if args.portfolio:
        COMMON = COMMON.parent.parent / "portfolio126/tester"
    folder = ROOT / ("local/author-portfolio-20261011" if args.portfolio else "local/author-demo-20261010") / args.run
    receipt = json.loads((folder / "launch.json").read_text(encoding="utf-8-sig"))
    assert receipt["authority"] == "MT5_TESTER_NOT_DEMO"
    assert not (folder / "verification.json").exists(), "Do not overwrite verification"
    report = ROOT / "local/wave3-demo-55/terminal/reports" / (args.run + ".html")
    if not report.exists():
        report = report.with_suffix(".htm")
    assert report.exists(), "Completed tester report required, not a live progress snapshot"
    rows, source = events(args.run, args.symbol)
    assert rows and rows[0]["event"] == "DEMO_STARTED"
    definitions = {}
    if args.portfolio:
        code = json.loads((ROOT / "local/author-portfolio-20261011/code-isolation.json").read_text())
        definitions = {d["name"]:d for d in code["catalogue"] if d["mode"]==(0 if args.symbol=="XAUUSDm" else 1)}
        assert digest(ROOT / "mql5/Include/BotVang/AuthorPortfolio/Catalogue.mqh") == code["catalogue_sha256"]
        for name, expected in receipt["source_sha256"].items(): assert digest(name) == expected, name
        data = ROOT / "local/luxalgo-research-20261009/exit-transfer-v1/data/receipt.json"
        assert digest(data) == "82db243867a2c6d763b5afe21f7f557a048c510dbf08e896ba8f9dc686259c6b"
        tick = Decimal(str(next(m for m in json.loads(data.read_text())["datasets"] if m["symbol"]==args.symbol)["spec"]["tick_size"]))
    def check_levels(row, original):
        d=definitions[row["provider"]]; side=int(row["side"]); fill=Decimal(row["fill"]); atr=Decimal(row["atr"])
        rounding=lambda price,up: (price/tick).to_integral_value(rounding=ROUND_CEILING if up else ROUND_FLOOR)*tick
        stop=rounding(fill-side*Decimal(str(d["stop_ratio"]))*atr,side==-1) if d["stop_mode"]==1 else Decimal(original["stop"]) if original["stop"] else None
        target=rounding(fill+side*Decimal(str(d["target_ratio"]))*atr,side==1) if d["target_mode"]==0 else Decimal(original["target"])
        if d["target_mode"]==1: target=rounding(fill+side*abs(fill-stop)*Decimal(str(d["target_ratio"])),side==1)
        assert (row["stop"]=="") if stop is None else abs(Decimal(row["stop"])-stop)<Decimal("0.000000001"), row
        assert abs(Decimal(row["target"])-target)<Decimal("0.000000001"), row
        assert (row["stop_trial"]=="true")== (d["stop_mode"]==1), row
        assert (row["target_trial"]=="true")== (d["target_mode"]!=2), row
    entry, fills, terminal, requests = {}, {}, {}, Counter()
    latched_exits = set()
    for row in rows:
        key = (row["provider"], row["known_ms"], row["side"]) if args.portfolio else (row["provider"], row["known_ms"])
        quote, known = int(row["quote_ms"]), int(row["known_ms"])
        if row["event"] in ("SOURCE_SIGNAL", "REQUEST_INTENT", "BROKER_FILLED", "OWNED_SOURCE_WARNING"):
            assert quote >= known, row
        if row["event"] == "SOURCE_SIGNAL":
            assert key not in entry, "Duplicate source signal"
            entry[key] = row
            if args.portfolio:
                d=definitions[row["provider"]]
                assert d["mode"]==(0 if args.symbol=="XAUUSDm" else 1), row
                assert int(row["token"].split(":")[1])==d["id"],row
                assert int(row["side"]) in (-1,1) and float(row["volume"])==.01
        if row["event"] == "REQUEST_INTENT" and row["detail"] == "action=0":
            requests[key] += 1
            assert row["fill"] == "", "Requested quote must not be labelled as broker fill"
            assert key in entry
            if args.portfolio and definitions[row["provider"]]["source"]==12:
                assert quote < int(row["expires_ms"]), "Entry after original working candle expired"
                side=int(row["side"]); price=Decimal(row["ask"] if side==1 else row["bid"])
                assert side*(price-Decimal(row["source_entry"]))>=0, row
        if row["event"] == "BROKER_FILLED":
            assert key not in fills and row["position_id"] != "0" and float(row["fill"]) > 0
            fills[key] = row
            assert quote >= int(entry[key]["quote_ms"])
            if args.portfolio:
                assert float(row["volume"])==.01
                check_levels(row,entry[key])
            elif row["provider"] == "CHANNEL_M1":
                assert row["stop"] == "" and row["stop_trial"] == "false" and row["target_trial"] == "false"
            elif row["provider"] == "GIMMEE_M5":
                assert row["stop_trial"] == "false" and row["target_trial"] == "true"
                assert row["stop"] == entry[key]["stop"]
            else:
                assert row["stop_trial"] == row["target_trial"] == "true"
        if args.portfolio and row["event"]=="OWNED_SOURCE_WARNING":
            d=definitions[row["provider"]]; assert d["source"] in (11,13) and key in entry
            values=dict(item.split("=",1) for item in row["detail"].split("; "))
            assert int(values["owner"])==int(row["seq"])==int(entry[key]["seq"])
            assert int(values["warning_known_ms"])<=quote
        if args.portfolio and row["event"]=="PRICE_EXIT_OBSERVED":
            assert key in fills
            side=int(row["side"]); price=Decimal(row["bid"] if side==1 else row["ask"])
            if row["exit_reason"]=="TARGET": assert side*(price-Decimal(row["target"]))>=0,row
            else: assert row["exit_reason"]=="STOP" and side*(price-Decimal(row["stop"]))<=0,row
            latched_exits.add(key+(row["exit_reason"],))
        if args.portfolio and row["event"]=="REQUEST_INTENT" and row["action"]=="2":
            assert key in fills and int(row["attempt"])>=1
            side=int(row["side"]); price=Decimal(row["bid"] if side==1 else row["ask"])
            exit_key=key+(row["exit_reason"],)
            if row["exit_reason"]=="TARGET": assert exit_key in latched_exits or side*(price-Decimal(row["target"]))>=0,row
            elif row["exit_reason"]=="STOP": assert exit_key in latched_exits or side*(price-Decimal(row["stop"]))<=0,row
            else: assert row["exit_reason"]=="SOURCE_WARNING",row
            latched_exits.add(exit_key)
        if row["event"] == "BROKER_SETTLED" and row["status"] == "5":
            assert key in fills and key not in terminal
            assert quote >= int(fills[key]["quote_ms"])
            terminal[key] = row
    assert all(n == 1 for n in requests.values()), "A signal must never resend an entry"
    assert fills and terminal, "At least one actual tester fill and close are required"
    assert len({r["position_id"] for r in fills.values()})==len(fills), "A broker position cannot belong to two source signals"
    health_path = COMMON / args.run / args.symbol / "health.txt"
    health = dict(line.split("=", 1) for line in health_path.read_text().splitlines())
    assert health["failed"] == health["blocked"] == "0", health
    prefix = None
    comparison = args.prefix_run or args.compare_full_run
    if comparison:
        old, _ = events(comparison, args.symbol)
        old = [r for r in old if r["provider"] != "SESSION"]
        current = [r for r in rows if r["provider"] != "SESSION"]
        if args.compare_full_run:
            assert len(current)<len(old), "Future-removal check requires a genuinely shorter run"
            assert current and old[:len(current)]==current,"Earlier price events changed when the future period was removed"
            matched=len(current)
        else:
            assert old and current[:len(old)] == old, "Price events changed on common prefix"
            matched=len(old)
        prefix = {"run": comparison, "matching_rows": matched, "exact": True, "current_is_shorter":bool(args.compare_full_run)}
    closed_net = sum(float(r["detail"].split("=", 1)[1]) for r in terminal.values())
    result = {"status": "COMPLETED_NATIVE_PRICE_EVENTS_CHECKED_NOT_DEMO_QUALIFIED", "run": args.run,
              "symbol": args.symbol, "events": len(rows), "source_signals": len(entry), "entry_requests": len(requests),
              "filled_positions": len(fills), "closed_by_source_or_existing_server_levels": len(terminal),
              "unsettled_at_last_price": len(fills)-len(terminal), "closed_net_before_test_end": closed_net,
              "health": health, "exact_prefix": prefix, "journal_sha256": digest(source), "report_sha256": digest(report),
              "launch_sha256": digest(folder / "launch.json"), "source_hashes_at_launch": receipt["source_sha256"],
              "actual_demo_execution_verified": False, "forced_test_end_closes_not_counted_as_strategy_closes": True,
              "not_a_complete_profit_or_independent_performance_validation": True}
    if args.portfolio:
        result["configured_sources"]=len([d for d in definitions.values() if d["mode"]==(0 if args.symbol=="XAUUSDm" else 1)])
        result["observed_signals_by_method"]=dict(Counter(r["provider"] for r in entry.values()))
        result["fill_derived_levels_independently_checked"]=len(fills)
        result["source_warning_ownership_checked"]=sum(r["event"]=="OWNED_SOURCE_WARNING" for r in rows)
    (folder / "verification.json").write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k not in ("source_hashes_at_launch", "health")}), flush=True)


if __name__ == "__main__":
    main()
