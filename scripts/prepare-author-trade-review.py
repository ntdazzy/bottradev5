"""Package verified demo history for a read-only viewer. Never simulate new fills."""
import argparse
import csv
import hashlib
import json
import math
from bisect import bisect_left, bisect_right
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "local/author-portfolio-20261011"
STATUS = "ACTUAL_DEMO_PRICE_PATHS_AND_EXECUTION_CHECKED"
NAMES = {4: "Phá vùng, kiểm tra lại", 5: "Đảo chiều 1-2-3", 7: "Rubber Band",
         10: "Ba nến đảo chiều", 11: "Tiếp diễn kênh giá", 12: "Gimmee"}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def rows(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def number(value):
    if value is None or value == "":
        return None
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("Non-finite number in recorded history")
    return result


def checked_inputs(source):
    record = read(source)
    if record["status"] != STATUS:
        raise ValueError("History has not passed the price-path audit")
    paths = {}
    for name, digest in record["inputs_sha256"].items():
        path = Path(name)
        # Live journals can grow. The audited copy, not today's journal, is authoritative.
        if path.name == "events.csv":
            path = source.parent / "events-snapshot.csv"
        if sha(path) != digest:
            raise ValueError(f"Evidence changed: {path.name}")
        paths[path.name] = path
    return record, paths


def trade_record(t, definition, events, deals, through_ms, index):
    is_open = bool(t.get("still_open"))
    position = str(t["position"])
    journal = []
    for e in events:
        if e["token"] != t["token"]:
            continue
        journal.append({"code": e["event"], "quoteMs": int(e["quote_ms"]), "knownMs": int(e["known_ms"]),
                        "requestMs": int(e["request_ms"]), "action": int(e["action"]),
                        "fill": number(e["fill"]), "sourceEntry": number(e["source_entry"]),
                        "stop": number(e["stop"]), "target": number(e["target"]),
                        "volume": number(e["volume"]), "bid": number(e["bid"]), "ask": number(e["ask"]),
                        "reason": e["exit_reason"], "detail": e["detail"], "retcode": int(e["retcode"])})
    executions = []
    for d in deals:
        if d["position"] != position:
            continue
        executions.append({"id": d["deal"], "ms": int(d["time_ms"]), "kind": int(d["entry"]),
                           "side": d["type"], "reason": d["reason"],
                           **{k: number(d[k]) for k in ("volume", "price", "profit", "commission", "swap", "fee", "sl", "tp")}})
    executions.sort(key=lambda e: (e["ms"], int(e["id"])))
    incoming = [d for d in executions if d["kind"] == 0]
    outgoing = [d for d in executions if d["kind"] in (1, 3)]
    if len(incoming) != 1 or (not is_open and not outgoing):
        raise ValueError(f"Missing broker executions for position {position}")
    if abs(incoming[0]["price"] - float(t["entry"])) > 1e-7 or incoming[0]["ms"] != int(t["opened_ms"]):
        raise ValueError("Broker entry disagrees with audited history")
    if not is_open:
        total = sum(d["profit"] + d["commission"] + d["swap"] + d["fee"] for d in executions)
        if abs(total - float(t["net"])) > 1e-7 or outgoing[-1]["ms"] != int(t["closed_ms"]):
            raise ValueError("Broker outcome disagrees with audited history")
    return {"id": position, "index": index, "symbol": "BTCUSD", "provider": t["provider"],
            "method": t["method"], "label": NAMES[definition["source"]], "minutes": t["minutes"],
            "side": int(t["side"]), "volume": float(t["volume"]), "entry": float(t["entry"]),
            "stop": number(t["stop"]), "target": number(t["target"]),
            "knownMs": t.get("known_ms") or next(e["knownMs"] for e in journal if e["code"] == "SOURCE_SIGNAL"),
            "openedMs": int(t["opened_ms"]), "closedMs": None if is_open else int(t["closed_ms"]),
            "throughMs": through_ms, "exit": None if is_open else float(t["exit"]),
            "net": None if is_open else float(t["net"]), "gross": None if is_open else float(t["gross"]),
            "costs": None if is_open else float(t["costs"]),
            "snapshotFloating": float(t["net"]) if is_open else None,
            "exitReason": None if is_open else t["broker_exit_reason"],
            "journal": journal, "deals": executions}


def window(archive, position):
    trade = next((t for t in archive["trades"] if t["id"] == position), None)
    if trade is None:
        raise KeyError(position)
    first = max(archive["snapshot"]["fromMs"], trade["openedMs"] - 3600000)
    last = min(archive["snapshot"]["throughMs"], (trade["closedMs"] or trade["throughMs"]) + 900000)
    quotes = archive["quotes"]
    times = archive["quoteTimes"]
    a, b = bisect_left(times, first), bisect_right(times, last)
    bars = [bar for bar in archive["bars"] if bar[0] >= first // 60000 * 60000 and bar[0] <= last]
    return {"trade": trade, "fromMs": first, "throughMs": last, "quotes": quotes[a:b], "bars": bars,
            "contractSize": archive["snapshot"]["contractSize"], "tickSize": archive["snapshot"]["tickSize"]}


def main(diagnosis, run):
    if Path(run).name != run or Path(diagnosis).name != diagnosis:
        raise ValueError("Use simple run names")
    source = WORK / diagnosis / "verification.json"
    record, paths = checked_inputs(source)
    meta = {r["key"]: r["value"] for r in rows(paths["meta.csv"])}
    if meta["symbol"] != "BTCUSD" or meta["last4"] != "6616" or meta["chart_mode"] != "SYMBOL_CHART_MODE_BID":
        raise ValueError("Unsupported audited instrument/account/chart basis")
    quotes = [[int(r["time_ms"]), float(r["bid"]), float(r["ask"]), int(r["flags"])] for r in rows(paths["quotes.csv"])]
    if len(quotes) != int(meta["quote_count"]) or any(b[0] < a[0] for a, b in zip(quotes, quotes[1:])):
        raise ValueError("Quote count/order changed")
    if any(not math.isfinite(q[1]) or not math.isfinite(q[2]) or q[1] <= 0 or q[2] < q[1] for q in quotes):
        raise ValueError("Invalid broker quotes")
    bars = [[int(r["opened_ms"]), int(r["known_ms"]), *[float(r[k]) for k in ("open", "high", "low", "close", "tick_volume")]]
            for r in rows(paths["bars.csv"])]
    through = int(meta["quotes_until_ms"])
    definitions = {d["id"]: d for d in read(paths["code-isolation.json"])["catalogue"]}
    events, deals = rows(paths["events-snapshot.csv"]), rows(paths["deals.csv"])
    trades = [trade_record(t, definitions[t["provider"]], events, deals, through, i + 1)
              for i, t in enumerate(record["trades"] + record["open_positions"])]
    snapshot = {"symbol": meta["symbol"], "accountLast4": meta["last4"], "fromMs": int(meta["from_ms"]),
                "throughMs": through, "quoteCount": len(quotes), "barCount": len(bars),
                "contractSize": float(meta["contract_size"]), "tickSize": float(meta["tick_size"]),
                "closed": sum(t["closedMs"] is not None for t in trades),
                "open": sum(t["closedMs"] is None for t in trades),
                "wins": sum(t["net"] is not None and t["net"] > 0 for t in trades),
                "losses": sum(t["net"] is not None and t["net"] < 0 for t in trades),
                "closedNet": round(sum(t["net"] or 0 for t in trades), 8),
                "sourceSha256": sha(source), "authority": "READ_ONLY_ARCHIVED_DEMO"}
    out = WORK / run
    out.mkdir(exist_ok=False)
    archive_path = out / "archive.json"
    archive_path.write_text(json.dumps({"schema": 146, "snapshot": snapshot, "trades": trades, "quotes": quotes, "bars": bars},
                                       ensure_ascii=False, allow_nan=False, separators=(",", ":")), encoding="utf-8")
    evidence = {"status": "VERIFIED_HISTORY_PACKAGED_NO_NEW_TRADES", "archive_sha256": sha(archive_path),
                "source": str(source), "source_sha256": sha(source), "preparer_sha256": sha(__file__),
                "snapshot_sha256": sha(paths["events-snapshot.csv"]), "snapshot": snapshot,
                "no_strategy_or_account_change": True}
    (out / "verification.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"run": run, "bytes": archive_path.stat().st_size, **snapshot}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--diagnosis", required=True)
    parser.add_argument("--run", required=True)
    args = parser.parse_args()
    main(args.diagnosis, args.run)
