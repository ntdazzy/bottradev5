"""Check completed MT5 protection events, including actual partial reductions."""
import argparse
from collections import Counter
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "local/author-portfolio-20261011"
H = runpy.run_path(str(ROOT/"scripts/check-author-demo-source.py"), run_name="native_evidence")
read, write, sha, csv_rows = H["read"], H["write"], H["sha"], H["rows"]


def check(rows, definitions, tick):
    fills, signals, armed, confirmed, partial_requests, partial_done, settled = {}, {}, {}, set(), Counter(), set(), {}
    entry_requests = Counter()
    dec = Decimal
    grid = lambda price, up: (price/tick).to_integral_value(rounding=ROUND_CEILING if up else ROUND_FLOOR)*tick
    for row in rows:
        event, token = row["event"], row["token"]
        if event in ("SOURCE_SIGNAL", "REQUEST_INTENT", "BROKER_FILLED", "BREAKEVEN_ARMED", "PARTIAL_SKIPPED"):
            assert int(row["quote_ms"]) >= int(row["known_ms"]), row
        if event == "SOURCE_SIGNAL":
            assert token not in signals
            signals[token] = row
            assert dec(row["volume"]) == dec("0.03")
        if event == "REQUEST_INTENT" and row["action"] == "0":
            entry_requests[token] += 1
            assert row["fill"] == "" and token in signals
        if event == "BROKER_FILLED":
            assert token not in fills and token in signals
            fills[token] = row
            d = definitions[row["provider"]]
            side, fill, atr = int(row["side"]), dec(row["fill"]), dec(row["atr"])
            stop = (grid(fill-side*dec(str(d["stop_ratio"]))*atr, side == -1) if d["stop_mode"] == 1 else
                    dec(signals[token]["stop"]) if signals[token]["stop"] else None)
            target = (grid(fill+side*dec(str(d["target_ratio"]))*atr, side == 1) if d["target_mode"] == 0 else
                      grid(fill+side*abs(fill-stop)*dec(str(d["target_ratio"])), side == 1) if d["target_mode"] == 1 else
                      dec(signals[token]["target"]))
            assert (row["stop"] == "") if stop is None else abs(dec(row["stop"])-stop) < dec("0.000000001")
            assert abs(dec(row["target"])-target) < dec("0.000000001")
            assert dec(row["volume"]) == dec("0.03") and int(row["position_id"]) > 0
        if event == "BREAKEVEN_ARMED":
            assert token in fills and token not in armed
            original = fills[token]
            side, fill = int(row["side"]), dec(original["fill"])
            risk = side*(fill-dec(original["stop"]))
            price = dec(row["bid"] if side == 1 else row["ask"])
            assert risk > 0 and side*(price-fill) >= risk-dec("0.000000001")
            assert abs(dec(row["stop"])-grid(fill, side == 1)) < dec("0.000000001")
            assert dec(row["target"]) == dec(original["target"])
            assert dec(row["fill"]) == fill
            armed[token] = row
        if event == "BROKER_RECONCILED" and token in armed:
            assert dec(row["target"]) == dec(fills[token]["target"])
            assert int(row["side"])*(dec(row["stop"])-dec(armed[token]["stop"])) >= 0
            confirmed.add(token)
        if event == "REQUEST_INTENT" and row["action"] == "3":
            assert token in armed and token in confirmed and token not in partial_done
            partial_requests[token] += 1
            fill = fills[token]
            side = int(row["side"])
            price = dec(row["bid"] if side == 1 else row["ask"])
            risk = side*(dec(fill["fill"])-dec(fill["stop"]))
            assert side*(price-dec(fill["fill"])) >= risk-dec("0.000000001")
            assert dec(row["volume"]) == dec("0.03")
        if event == "BROKER_RECONCILED" and "PARTIAL_CLOSE_CONFIRMED" in row["detail"]:
            assert token in partial_requests and token not in partial_done
            assert dec(row["volume"]) == dec("0.02") and row["position_id"] == fills[token]["position_id"]
            partial_done.add(token)
        if event == "BROKER_SETTLED" and row["status"] == "5":
            assert token in fills and token not in settled
            settled[token] = row
    assert fills and settled and armed and partial_done
    assert all(n == 1 for n in entry_requests.values())
    assert all(n == 1 for n in partial_requests.values())
    assert len({r["position_id"] for r in fills.values()}) == len(fills)
    return {"signals": len(signals), "fills": len(fills), "settled_before_test_end": len(settled),
            "breakeven_armed": len(armed), "partial_requests": sum(partial_requests.values()),
            "confirmed_003_to_002_partial_closes": len(partial_done)}


def main(run, full_run):
    folder = WORK/run
    launch = read(folder/"launch.json")
    assert launch["authority"] == "MT5_TESTER_NOT_DEMO" and launch["protection144"]
    assert "InpLot=0.03" in launch["settings"] and "InpPartialPercent=50" in launch["settings"]
    report = ROOT/"local/wave3-demo-55/terminal/reports"/(run+".htm")
    if not report.exists():
        report = report.with_suffix(".html")
    assert report.exists(), "Need completed tester report"
    for path, digest in launch["source_sha256"].items():
        assert sha(path) == digest
    path = Path(launch["output"])/"XAUUSDm/events.csv"
    rows = csv_rows(path)
    definitions = {d["name"]: d for d in read(WORK/"code-isolation.json")["catalogue"]}
    result = check(rows, definitions, Decimal("0.001"))
    health_path = path.with_name("health.txt")
    health = dict(line.split("=",1) for line in health_path.read_text().splitlines())
    assert health["failed"] == health["blocked"] == "0", health
    assert health["profit_management"] == "14401" and float(health["lot"]) == .03
    prefix = None
    if full_run:
        full = read(WORK/full_run/"launch.json")
        long_rows = csv_rows(Path(full["output"])/"XAUUSDm/events.csv")
        current = [r for r in rows if r["provider"] != "SESSION"]
        longer = [r for r in long_rows if r["provider"] != "SESSION"]
        assert current and len(current) < len(longer) and longer[:len(current)] == current
        prefix = {"full_run": full_run, "matching_rows": len(current)}
    write(folder/"verification.json", {"status": "NATIVE_PROFIT_ACTIONS_CHECKED_NOT_DEMO_DEPLOYED", **result,
          "health": health, "launch_sha256": sha(folder/"launch.json"), "journal_sha256": sha(path),
          "report_sha256": sha(report), "sources_sha256": launch["source_sha256"], "prefix": prefix,
          "profitability_claimed": False, "forced_test_end_closes_not_counted": True})
    print(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run")
    parser.add_argument("--full-run")
    args = parser.parse_args()
    main(args.run, args.full_run)
