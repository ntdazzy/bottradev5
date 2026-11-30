"""Join verified positions with a longer native chart and a fresh read-only price audit."""
import argparse
import copy
import csv
import hashlib
import importlib.util
import io
import json
import math
import runpy
from bisect import bisect_left, bisect_right
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "local/author-portfolio-20261011"
spec = importlib.util.spec_from_file_location("review_server", ROOT / "scripts/serve-author-trade-review.py")
server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(server)
H = server.data


def require(value, message):
    if not value:
        raise ValueError(message)


def native_bars(path, seconds, first, through):
    result = [[int(r["opened_ms"]), int(r["known_ms"]), *[float(r[k]) for k in ("open", "high", "low", "close", "tick_volume")]] for r in H.rows(path)]
    previous = -1
    for b in result:
        require(first <= b[0] < b[1] <= through and b[1] == b[0] + seconds * 1000 and b[0] > previous, "Invalid native candle time/order")
        require(0 < b[4] <= min(b[2], b[5]) <= max(b[2], b[5]) <= b[3], "Invalid native candle prices")
        previous = b[0]
    return result


def money(d, key):
    return Decimal(d[key])


def refreshed_trade(trade, deals, positions, through, contract, fresh_from):
    t = copy.deepcopy(trade)
    native = [d for d in deals if d["position"] == t["id"]]
    by_id = {d["deal"]: d for d in native}
    require(len(by_id) == len(native), "Repeated broker deal")
    for previous in t["deals"]:
        if previous["id"] not in by_id:
            require(previous["ms"] < fresh_from, "Missing broker execution inside fresh audit window")
            saved = {"deal": previous["id"], "position": t["id"], "time_ms": str(previous["ms"]), "entry": str(previous["kind"]),
                     "type": previous["side"], "reason": previous["reason"],
                     **{key: str(previous[key]) for key in ("volume", "price", "profit", "commission", "swap", "fee", "sl", "tp")}}
            native.append(saved)
            by_id[previous["id"]] = saved
        now = by_id[previous["id"]]
        require(int(now["time_ms"]) == previous["ms"] and int(now["entry"]) == previous["kind"], "Broker execution time/type changed")
        for key in ("volume", "price", "profit", "commission", "swap", "fee", "sl", "tp"):
            require(abs(float(now[key]) - previous[key]) < 1e-7, f"Previously verified {key} changed")
    entries = [d for d in native if d["entry"] == "0"]
    exits = [d for d in native if d["entry"] in ("1", "3")]
    require(len(entries) == 1 and len(entries) + len(exits) == len(native), "Unsupported broker position history")
    require(entries[0]["type"] == ("DEAL_TYPE_BUY" if t["side"] == 1 else "DEAL_TYPE_SELL"), "Opening direction mismatch")
    require(int(entries[0]["time_ms"]) == t["openedMs"] and abs(float(entries[0]["price"]) - t["entry"]) < 1e-7, "Opening fill changed")
    volume = sum(money(d, "volume") for d in entries)
    remaining = volume - sum(money(d, "volume") for d in exits)
    require(remaining >= 0, "Closing volume exceeds opening volume")
    gross = sum(money(d, "profit") for d in native)
    costs = sum(sum(money(d, k) for k in ("commission", "swap", "fee")) for d in native)
    if remaining == 0:
        require(exits and t["id"] not in positions, "Closed position conflicts with broker positions")
        exit_price = sum(money(d, "price") * money(d, "volume") for d in exits) / volume
        calculated = Decimal(t["side"]) * (exit_price - money(entries[0], "price")) * volume * Decimal(str(contract))
        require(abs(calculated - gross) <= Decimal("0.011"), "Broker closed cash disagrees with fill/contract")
        reasons = {d["reason"] for d in exits}
        require(len(reasons) == 1, "Mixed exit reasons need separate verification")
        reason = reasons.pop()
        for d in exits:
            require(d["type"] == ("DEAL_TYPE_SELL" if t["side"] == 1 else "DEAL_TYPE_BUY"), "Closing direction mismatch")
            if reason in ("DEAL_REASON_SL", "DEAL_REASON_TP"):
                require(t["stop"] is not None and abs(float(d["sl"]) - t["stop"]) < 1e-7 and abs(float(d["tp"]) - t["target"]) < 1e-7, "Server levels changed")
        t.update(closedMs=max(int(d["time_ms"]) for d in exits), exit=float(exit_price), net=float(gross + costs), gross=float(gross), costs=float(costs), exitReason=reason, snapshotFloating=None)
    else:
        require(t["id"] in positions, "Missing remaining broker position")
        p = positions[t["id"]]
        require(abs(float(p["volume"]) - float(remaining)) < 1e-8 and abs(float(p["fill"]) - t["entry"]) < 1e-7, "Remaining broker position disagrees")
        require(t["closedMs"] is None, "Previously closed position is now reported open")
        t["snapshotFloating"] = float(p["profit"]) + float(p["swap"])
    t["throughMs"] = through
    t["deals"] = [{"id": d["deal"], "ms": int(d["time_ms"]), "kind": int(d["entry"]), "side": d["type"], "reason": d["reason"],
                   **{k: float(d[k]) for k in ("volume", "price", "profit", "commission", "swap", "fee", "sl", "tp")}} for d in sorted(native, key=lambda d: (int(d["time_ms"]), int(d["deal"])))]
    return t


def main(base_run, chart_run, price_run, run, july_authorized=False):
    for name in (base_run, chart_run, price_run, run):
        require(Path(name).name == name, "Use simple run names")
    archive = server.load_archive(base_run)
    chart_launch, price_launch = H.read(WORK / chart_run / "launch.json"), H.read(WORK / price_run / "launch.json")
    require(chart_launch["mode"] == "ChartAudit" and price_launch["mode"] == "PriceAudit", "Wrong read-only source mode")
    for launch in (chart_launch, price_launch):
        require("Enabled=0\r\nAllowLiveTrading=0" in launch["configuration"] and launch["confirmed_last4"] == 6616, "Read-only account scope changed")
    chart_folder, price_folder = Path(chart_launch["output"]), Path(price_launch["output"])
    chart_meta = {r["key"]: r["value"] for r in H.rows(chart_folder / "meta.csv")}
    price_meta = {r["key"]: r["value"] for r in H.rows(price_folder / "meta.csv")}
    require(chart_meta["authority"] == "READ_ONLY_NATIVE_CHART_NO_ORDERS" and price_meta["authority"] == "READ_ONLY_NO_ORDERS", "Invalid authority")
    require(chart_meta["complete"] == price_meta["complete"] == "true", "Incomplete native export")
    require(chart_meta["account_key"] == price_meta["account_key"] and chart_meta["symbol"] == price_meta["symbol"] == "BTCUSD", "Different account or symbol")
    require(chart_meta["include_july_2026"] != "true" or july_authorized, "July chart display not authorized")
    through = int(price_meta["quotes_until_ms"])
    native_m1 = native_bars(chart_folder / "m1.csv", 60, int(chart_meta["from_ms"]), int(chart_meta["through_ms"]))
    native_h1 = native_bars(chart_folder / "h1.csv", 3600, int(chart_meta["from_ms"]), int(chart_meta["through_ms"]))
    require(len(native_m1) == int(chart_meta["m1_count"]) and len(native_h1) == int(chart_meta["h1_count"]), "Native candle count changed")
    if not july_authorized:
        require(all(not 1782864000000 <= b[0] < 1785542400000 for b in native_m1 + native_h1), "July data outside authorized scope")
    fresh = [[int(r["time_ms"]), float(r["bid"]), float(r["ask"]), int(r["flags"])] for r in H.rows(price_folder / "quotes.csv")]
    require(len(fresh) == int(price_meta["quote_count"]) and fresh and all(a[0] <= b[0] for a, b in zip(fresh, fresh[1:])), "Invalid fresh quotes")
    require(all(math.isfinite(q[1]) and math.isfinite(q[2]) and 0 < q[1] <= q[2] for q in fresh), "Invalid fresh Bid/Ask prices")
    old = archive["quotes"]
    a = bisect_left(archive["quoteTimes"], fresh[0][0])
    b = bisect_right([q[0] for q in fresh], old[-1][0])
    require(old[a:] == fresh[:b], "Previously captured quote sequence changed")
    archive["quotes"] = old[:a] + fresh
    all_bars = {b[0]: b for b in native_m1}
    for source in (archive["bars"], native_bars(price_folder / "bars.csv", 60, int(price_meta["from_ms"]), int(price_meta["until_ms"]))):
        for bar in source:
            if bar[0] in all_bars:
                require(all(abs(a - b) < 1e-6 for a, b in zip(all_bars[bar[0]], bar)), "Native candle conflicts with previously verified candle")
            all_bars[bar[0]] = bar
    archive["bars"] = sorted(all_bars.values())
    archive["nativeHourly"] = native_h1
    positions = {p["position"]: p for p in H.rows(price_folder / "positions.csv")}
    deals = H.rows(price_folder / "deals.csv")
    journal_path = price_folder.parent.parent / "accounts" / price_meta["account_key"] / "BTCUSD/events.csv"
    journal_bytes = journal_path.read_bytes()
    journal = list(csv.DictReader(io.StringIO(journal_bytes.decode("utf-8-sig"))))
    filled_ids = {e["position_id"] for e in journal if e["event"] == "BROKER_FILLED" and e["token"].startswith("P126:")}
    require(filled_ids == {t["id"] for t in archive["trades"]}, "A new strategy fill needs a fresh signal audit; no trade may be silently omitted")
    require(set(positions) <= {t["id"] for t in archive["trades"]}, "New bot position needs a new signal audit")
    archive["trades"] = [refreshed_trade(t, deals, positions, through, archive["snapshot"]["contractSize"], int(price_meta["from_ms"])) for t in archive["trades"]]
    out = WORK / run
    out.mkdir(exist_ok=False)
    (out / "events-snapshot.csv").write_bytes(journal_bytes)
    inputs = [WORK / base_run / "verification.json", WORK / base_run / "archive.json", WORK / chart_run / "launch.json",
              WORK / price_run / "launch.json", Path(__file__), ROOT / "mql5/Scripts/BotVang/AuthorPortfolioChartExport.mq5",
              out / "events-snapshot.csv",
              *[chart_folder / f for f in ("meta.csv", "m1.csv", "h1.csv")],
              *[price_folder / f for f in ("meta.csv", "bars.csv", "quotes.csv", "deals.csv", "positions.csv")]]
    hashes = {str(p): H.sha(p) for p in inputs}
    chart_digest = hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()
    snapshot = archive["snapshot"]
    snapshot.update(fromMs=archive["bars"][0][0], throughMs=through, barCount=len(archive["bars"]), quoteCount=len(archive["quotes"]),
                    sourceSha256=chart_digest, closed=sum(t["closedMs"] is not None for t in archive["trades"]), open=sum(t["closedMs"] is None for t in archive["trades"]),
                    wins=sum(t["net"] is not None and t["net"] > 0 for t in archive["trades"]), losses=sum(t["net"] is not None and t["net"] < 0 for t in archive["trades"]),
                    closedNet=round(sum(t["net"] or 0 for t in archive["trades"]), 8))
    archive["chart"] = {"fromMs": archive["bars"][0][0], "throughMs": through, "quoteFromMs": archive["quotes"][0][0],
                        "nativeHourlyCount": len(native_h1), "julyDisplayAuthorized": july_authorized,
                        "historyRestriction": None if july_authorized else "JULY_2026_REMAINS_LOCKED"}
    archive.pop("quoteTimes", None)
    archive["schema"] = 147
    (out / "archive.json").write_text(json.dumps(archive, ensure_ascii=False, allow_nan=False, separators=(",", ":")), encoding="utf-8")
    scan = runpy.run_path(str(ROOT / "scripts/check-no-order-path.py"))["scan"]([ROOT / "mql5/Scripts/BotVang/AuthorPortfolioChartExport.mq5"], ROOT)
    require(scan["passed"], "Chart exporter has an order/external dependency")
    evidence = {"status": "VERIFIED_HISTORY_PACKAGED_NO_NEW_TRADES", "archive_sha256": H.sha(out / "archive.json"), "inputs_sha256": hashes,
                "snapshot": snapshot, "chart": archive["chart"], "order_path_scan": scan, "no_strategy_or_account_change": True,
                "native_quote_overlap_checked": len(old) - a, "existing_trade_positions_checked": len(archive["trades"])}
    (out / "verification.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"run": run, "bytes": (out / "archive.json").stat().st_size, **snapshot, "chart": archive["chart"]}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-run", required=True)
    parser.add_argument("--chart-run", required=True)
    parser.add_argument("--price-run", required=True)
    parser.add_argument("--run", required=True)
    parser.add_argument("--july-display-authorized", action="store_true")
    args = parser.parse_args()
    main(args.base_run, args.chart_run, args.price_run, args.run, args.july_display_authorized)
