"""Audit recorded fills and broker money without changing any trading process."""
import argparse
import base64
import csv
import hashlib
import io
import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "local/author-portfolio-20261011"
COMMON = Path.home() / "AppData/Roaming/MetaQuotes/Terminal/Common/Files/ResearchSignals/portfolio126"
EPS = Decimal("0.00000001")
VN = timezone(timedelta(hours=7))


def decimal(value):
    result = Decimal(str(value))
    if not result.is_finite():
        raise ValueError("Non-finite money or price")
    return result


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"), parse_float=Decimal)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def csv_rows(path):
    return list(csv.DictReader(io.StringIO(Path(path).read_text(encoding="utf-8-sig"))))


def clock(ms):
    return datetime.fromtimestamp(ms / 1000, VN).isoformat()


def round_price(value, tick, up):
    units = value / tick
    nearest = units.to_integral_value()
    if abs(units - nearest) < EPS:
        units = nearest
    return units.to_integral_value(rounding=ROUND_CEILING if up else ROUND_FLOOR) * tick


def summary(trades):
    return {"closed": len(trades), "wins": sum(t["net"] > 0 for t in trades),
            "losses": sum(t["net"] < 0 for t in trades),
            **{key: sum((t[key] for t in trades), Decimal(0)) for key in ("gross", "costs", "net")}}


def audit(events, deals, definitions, tick):
    require(tick > 0, "Invalid price tick")
    grouped = defaultdict(list)
    for row in events:
        if row.get("provider") != "SESSION" and row.get("token", "").startswith("P126:"):
            grouped[row["token"]].append(row)
    by_position = defaultdict(list)
    require(len({d["deal"] for d in deals}) == len(deals), "Duplicate broker deal")
    for deal in deals:
        by_position[str(deal["position"])].append(deal)
    trades = []
    for token, rows in grouped.items():
        closed = [r for r in rows if r["event"] == "BROKER_SETTLED" and r["status"] == "5"]
        if not closed:
            continue
        require(len(closed) == 1, "Duplicate settlement: " + token)
        signals = [r for r in rows if r["event"] == "SOURCE_SIGNAL"]
        requests = [r for r in rows if r["event"] == "REQUEST_INTENT" and r["action"] == "0"]
        fills = [r for r in rows if r["event"] == "BROKER_FILLED"]
        require(len(signals) == len(requests) == len(fills) == 1, "Signal/request/fill is not unique: " + token)
        signal, request, fill, settled = signals[0], requests[0], fills[0], closed[0]
        provider, side = int(token.split(":")[1]), int(signal["side"])
        definition = definitions[provider]
        require(definition["name"] == signal["provider"] and side in (-1, 1), "Definition or side mismatch")
        own = by_position[settled["position_id"]]
        require(own and all(d["symbol"] == signal["symbol"] for d in own), "Missing broker position or wrong symbol")
        require(all(d["entry"] in (0, 1, 3) for d in own), "Unsupported reversal deal")
        entries, exits = [d for d in own if d["entry"] == 0], [d for d in own if d["entry"] in (1, 3)]
        require(entries and exits, "Incomplete broker history: " + token)
        volume = sum(decimal(d["volume"]) for d in entries)
        require(abs(volume - sum(decimal(d["volume"]) for d in exits)) < EPS, "Position not fully closed")
        require(abs(volume - decimal(signal["volume"])) < EPS, "Actual volume differs from recorded request")
        entry = sum(decimal(d["price"]) * decimal(d["volume"]) for d in entries) / volume
        exit_price = sum(decimal(d["price"]) * decimal(d["volume"]) for d in exits) / volume
        known, sent = int(signal["known_ms"]), int(request["quote_ms"])
        opened, ended = min(d["time_ms"] for d in entries), max(d["time_ms"] for d in exits)
        require(known <= sent <= opened <= ended, "Trade preceded knowledge/request: " + token)
        require(abs(entry - decimal(fill["fill"])) < EPS, "Recorded fill differs from broker")
        if definition["source"] == 12:
            require(sent < int(request["expires_ms"]), "Pending signal sent after its window")
        atr = decimal(fill["atr"])
        stop = decimal(fill["stop"]) if fill["stop"] else None
        target = decimal(fill["target"])
        expected_stop = None if definition["stop_mode"] == 2 else (
            round_price(entry - side * decimal(definition["stop_ratio"]) * atr, tick, side == -1)
            if definition["stop_mode"] == 1 else decimal(signal["stop"]))
        require((stop is None and expected_stop is None) or
                (stop is not None and expected_stop is not None and abs(stop - expected_stop) < EPS), "Stop formula mismatch")
        if definition["target_mode"] == 0:
            expected_target = round_price(entry + side * decimal(definition["target_ratio"]) * atr, tick, side == 1)
        elif definition["target_mode"] == 1:
            expected_target = round_price(entry + side * abs(entry - stop) * decimal(definition["target_ratio"]), tick, side == 1)
        else:
            expected_target = decimal(signal["target"])
        require(abs(target - expected_target) < EPS, "Target formula mismatch")
        gross = sum(decimal(d["profit"]) for d in own)
        costs = sum(sum(decimal(d[k]) for k in ("commission", "swap", "fee")) for d in own)
        require(settled["detail"].startswith("net_including_broker_costs="), "Missing broker net")
        require(abs(gross + costs - decimal(settled["detail"].split("=", 1)[1])) < EPS, "Broker money differs from journal")
        require(side * (exit_price - entry) * gross >= 0, "Recorded side conflicts with broker gross")
        requested = decimal(request["ask"] if side == 1 else request["bid"])
        close_requests = [r for r in rows if r["event"] == "REQUEST_INTENT" and r["action"] == "2"]
        close_request_price = decimal(close_requests[-1]["bid"] if side == 1 else close_requests[-1]["ask"]) if close_requests else None
        trades.append({"token": token, "provider": provider, "method": definition["name"], "minutes": definition["minutes"],
                       "side": side, "position": settled["position_id"], "known_ms": known, "sent_ms": sent, "opened_ms": opened, "closed_ms": ended,
                       "entry_time_vn": clock(opened), "exit_time_vn": clock(ended), "volume": volume,
                       "entry": entry, "exit": exit_price, "stop": stop, "target": target,
                       "request_stop": decimal(request["stop"]) if request["stop"] else None,
                       "gross": gross, "costs": costs, "net": gross + costs,
                       "planned_reward_risk": side * (target - entry) / abs(entry - stop) if stop is not None else None,
                       "entry_adverse_slippage_price": side * (entry - requested),
                       "last_close_request_quote": close_request_price,
                       "last_close_request_ms": int(close_requests[-1]["quote_ms"]) if close_requests else None,
                       "entry_roundtrip_ms": opened - sent, "signal_to_request_ms": sent - known,
                       "recorded_exit_reason": settled["exit_reason"],
                       "recorded_signal_detail": signal["detail"]})
    trades.sort(key=lambda t: (t["sent_ms"], t["token"]))
    require(trades and len({t["token"] for t in trades}) == len(trades), "Missing or duplicated trades")
    pairs, overlaps = [], []
    kept, dropped = [], []
    # Diagnostic only: no parameter sweep and no claim that removed orders keep all other execution identical.
    for index, trade in enumerate(trades):
        active = [t for t in trades[:index] if t["opened_ms"] <= trade["sent_ms"] < t["closed_ms"]]
        for other in active:
            overlaps.append({"first": other["token"], "second": trade["token"], "same_side": other["side"] == trade["side"]})
            if other["side"] == trade["side"] and other["stop"] is not None and trade["request_stop"] is not None and abs(other["stop"] - trade["request_stop"]) <= tick + EPS:
                pairs.append({"first": other["token"], "second": trade["token"], "stop_distance": abs(other["stop"] - trade["request_stop"]),
                              "combined_net": other["net"] + trade["net"], "exit_gap_ms": abs(other["closed_ms"] - trade["closed_ms"])})
        similar = [t for t in kept if t["opened_ms"] <= trade["sent_ms"] < t["closed_ms"] and t["side"] == trade["side"]
                   and t["stop"] is not None and trade["request_stop"] is not None and abs(t["stop"] - trade["request_stop"]) <= tick + EPS]
        (dropped if similar else kept).append(trade)
    return {"checks": {"money_matched_positions": len(trades), "levels_matched_positions": len(trades),
                       "unique_entry_requests": len(trades), "knowledge_time_checked": len(trades)},
            "total": summary(trades), "by_side": {name: summary([t for t in trades if t["side"] == side]) for side, name in ((1, "buy"), (-1, "sell"))},
            "by_method": {name: summary([t for t in trades if t["method"] == name]) for name in sorted({t["method"] for t in trades})},
            "near_stop_overlaps": pairs, "all_overlaps": overlaps,
            "ledger_only_probe": {"rule": "Skip later same-side entry if an already-filled, not-yet-closed retained position has a stop within one broker tick; use request-time stop, not future fill/outcome.",
                                  "kept": summary(kept), "dropped": [t["token"] for t in dropped],
                                  "not_full_strategy_backtest": True, "not_applied_to_demo": True}, "trades": trades}


def execution_details(result, execution_deals, bars, meta):
    require(meta["complete"] == "true" and meta["authority"] == "READ_ONLY_NO_ORDERS", "Incomplete execution audit")
    require(meta["profit_currency"] == "USD" and meta["chart_mode"] == "SYMBOL_CHART_MODE_BID", "Unsupported money or chart basis")
    require(meta["calc_mode"] in ("SYMBOL_CALC_MODE_FOREX", "SYMBOL_CALC_MODE_CFD"), "Unsupported contract calculation")
    contract = decimal(meta["contract_size"])
    require(contract > 0, "Invalid contract size")
    by_position = defaultdict(list)
    require(len({d["deal"] for d in execution_deals}) == len(execution_deals), "Duplicated detailed deal")
    for deal in execution_deals:
        by_position[deal["position"]].append(deal)
    require(bars and all(int(b["known_ms"]) == int(b["opened_ms"]) + 60000 for b in bars), "Invalid M1 times")
    times = [int(b["opened_ms"]) for b in bars]
    require(times == sorted(set(times)), "Unsorted or repeated M1 bars")
    require(all(int(meta["from_ms"]) <= int(b["opened_ms"]) < int(b["known_ms"]) <= int(meta["until_ms"]) for b in bars), "Bars outside authorized audit range")
    require(all(decimal(b["low"]) <= min(decimal(b["open"]), decimal(b["close"])) <=
                max(decimal(b["open"]), decimal(b["close"])) <= decimal(b["high"]) for b in bars), "Invalid OHLC")
    server_stops = server_targets = expert_exits = stop_slip_count = 0
    stop_slip_cost = Decimal(0)
    for trade in result["trades"]:
        own = by_position[trade["position"]]
        require(own and all(d["symbol"] == meta["symbol"] for d in own), "Wrong detailed execution symbol")
        entries, exits = [d for d in own if d["entry"] == "0"], [d for d in own if d["entry"] in ("1", "3")]
        require(entries and exits and all(d["entry"] in ("0", "1", "3") for d in own), "Incomplete detailed execution")
        volume = sum(decimal(d["volume"]) for d in entries)
        require(abs(volume - trade["volume"]) < EPS and abs(volume - sum(decimal(d["volume"]) for d in exits)) < EPS, "Detailed volume differs")
        gross = sum(decimal(d["profit"]) for d in own)
        costs = sum(sum(decimal(d[k]) for k in ("commission", "swap", "fee")) for d in own)
        require(abs(gross - trade["gross"]) < EPS and abs(costs - trade["costs"]) < EPS, "Detailed money differs")
        require(abs(sum(decimal(d["price"]) * decimal(d["volume"]) for d in entries) / volume - trade["entry"]) < EPS, "Detailed opening price differs")
        require(abs(sum(decimal(d["price"]) * decimal(d["volume"]) for d in exits) / volume - trade["exit"]) < EPS, "Detailed closing price differs")
        require(min(int(d["time_ms"]) for d in entries) == trade["opened_ms"] and max(int(d["time_ms"]) for d in exits) == trade["closed_ms"], "Detailed time differs")
        require(all(d["type"] == ("DEAL_TYPE_BUY" if trade["side"] == 1 else "DEAL_TYPE_SELL") for d in entries), "Wrong broker opening direction")
        require(all(d["type"] == ("DEAL_TYPE_SELL" if trade["side"] == 1 else "DEAL_TYPE_BUY") for d in exits), "Wrong broker closing direction")
        reasons = sorted({d["reason"] for d in exits})
        require(len(reasons) == 1, "Mixed broker exit reasons need separate analysis")
        reason = reasons[0]
        trade["broker_exit_reason"] = reason
        trade["stop_adverse_slippage_usd"] = Decimal(0)
        trade["expert_close_adverse_price_vs_logged_quote"] = None
        for d in exits:
            if reason in ("DEAL_REASON_SL", "DEAL_REASON_TP"):
                require(trade["stop"] is not None and abs(decimal(d["sl"]) - trade["stop"]) < EPS and abs(decimal(d["tp"]) - trade["target"]) < EPS,
                        "Broker stop/target differ from reviewed levels")
            if reason == "DEAL_REASON_SL":
                adverse = -trade["side"] * (decimal(d["price"]) - decimal(d["sl"]))
                trade["stop_adverse_slippage_usd"] += max(Decimal(0), adverse) * decimal(d["volume"]) * contract
        server_stops += reason == "DEAL_REASON_SL"
        server_targets += reason == "DEAL_REASON_TP"
        expert_exits += reason == "DEAL_REASON_EXPERT"
        if reason == "DEAL_REASON_SL":
            require(trade["recorded_exit_reason"] == "STOP", "Journal does not match broker stop")
        elif reason == "DEAL_REASON_TP":
            require(trade["recorded_exit_reason"] == "TARGET", "Journal does not match broker target")
        elif reason == "DEAL_REASON_EXPERT":
            require(trade["last_close_request_ms"] is not None and trade["last_close_request_ms"] <= trade["closed_ms"], "No preceding expert close request")
            trade["expert_close_adverse_price_vs_logged_quote"] = trade["side"] * (trade["last_close_request_quote"] - trade["exit"])
        else:
            raise ValueError("Unexpected broker closing reason: " + reason)
        if trade["stop_adverse_slippage_usd"] > EPS:
            stop_slip_count += 1
            stop_slip_cost += trade["stop_adverse_slippage_usd"]
        calculated_gross = trade["side"] * (trade["exit"] - trade["entry"]) * volume * contract
        require(abs(calculated_gross - gross) <= Decimal("0.011"), "Price PnL disagrees with broker contract")
        inside = [b for b in bars if trade["opened_ms"] <= int(b["opened_ms"]) and int(b["known_ms"]) <= trade["closed_ms"]]
        expected_minutes = max(0, trade["closed_ms"] // 60000 - ((trade["opened_ms"] + 59999) // 60000))
        trade["whole_m1_bars"] = len(inside)
        trade["whole_m1_complete"] = len(inside) == expected_minutes
        trade["max_favorable_bid_only"] = None
        trade["max_favorable_bid_over_stop_distance"] = None
        if inside and trade["whole_m1_complete"]:
            high = max(decimal(b["high"]) for b in inside)
            low = min(decimal(b["low"]) for b in inside)
            favorable = max(Decimal(0), high - trade["entry"] if trade["side"] == 1 else trade["entry"] - low)
            trade["max_favorable_bid_only"] = favorable
            if trade["stop"] is not None:
                trade["max_favorable_bid_over_stop_distance"] = favorable / abs(trade["entry"] - trade["stop"])
        prior = [b for b in bars if trade["known_ms"] - 3600000 < int(b["known_ms"]) <= trade["known_ms"]]
        trade["preceding_hour_change"] = decimal(prior[-1]["close"]) - decimal(prior[0]["open"]) if len(prior) == 60 else None
    result["execution_checks"] = {"positions": len(result["trades"]), "server_stop_exits": server_stops,
                                  "server_target_exits": server_targets, "expert_exits": expert_exits,
                                  "adverse_stop_fills": stop_slip_count, "adverse_stop_fill_cost_usd": stop_slip_cost,
                                  "net_without_observed_stop_slippage_ledger_only": result["total"]["net"] + stop_slip_cost}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot-run", required=True)
    parser.add_argument("--probe-run", required=True)
    parser.add_argument("--output-run", required=True)
    parser.add_argument("--execution-run", required=True)
    args = parser.parse_args()
    require(all(name.replace("_", "").isalnum() for name in vars(args).values()), "Safe run names required")
    journal = WORK / args.snapshot_run / "old-events-snapshot.csv"
    before = read_json(journal.parent / "before-stop.json")
    require(digest(journal) == before["events_sha256"], "Snapshot changed")
    probe_path = COMMON / "probes" / (args.probe_run + ".csv")
    probe_rows = csv_rows(probe_path)
    probe = {r["key"]: r["value"] for r in probe_rows if r["key"] != "owned_deal_b64"}
    require(probe["demo"] == "true" and probe["connected"] == "1" and probe["currency"] == "USD", "Verified USD demo required")
    require(int(probe["account_last4"]) == before["last4"], "Wrong account")
    previous_probe = {r["key"]: r["value"] for r in csv_rows(before["probe_output"]) if r["key"] != "owned_deal_b64"}
    require(digest(before["probe_output"]) == before["probe_sha256"] and probe["account_key"] == previous_probe["account_key"], "Account binding or prior readback changed")
    catalogue_path = WORK / "code-isolation.json"
    catalogue = read_json(catalogue_path)
    require(digest(ROOT / "mql5/Include/BotVang/AuthorPortfolio/Catalogue.mqh") == catalogue["catalogue_sha256"], "Catalogue changed")
    deals = [json.loads(base64.b64decode(r["value"], validate=True), parse_float=Decimal) for r in probe_rows if r["key"] == "owned_deal_b64"]
    events = csv_rows(journal)
    symbols = {r["symbol"] for r in events}
    require(len(symbols) == 1, "Mixed symbols")
    symbol = next(iter(symbols))
    tick = decimal(probe[symbol + ".tick_size"])
    result = audit(events, deals, {d["id"]: d for d in catalogue["catalogue"]}, tick)
    execution = COMMON / "audits" / args.execution_run
    meta = {r["key"]: r["value"] for r in csv_rows(execution / "meta.csv")}
    require(meta["account_key"] == probe["account_key"] and meta["symbol"] == symbol, "Detailed audit belongs to another account or symbol")
    launch_path = WORK / args.execution_run / "launch.json"
    launch = read_json(launch_path)
    require(launch["mode"] == "Audit" and launch["confirmed_last4"] == before["last4"], "Wrong audit launch")
    require("Enabled=0\r\nAllowLiveTrading=0" in launch["configuration"], "Audit must not allow orders")
    build = WORK / "compile-terminal/MQL5/Scripts/BotVang/AuthorPortfolioExecutionAudit"
    binding = read_json(build.with_suffix(".build.json"))
    require(digest(build.with_suffix(".ex5")) == binding["binary_sha256"] == launch["binary_sha256"], "Audit binary not verified")
    for name, expected in {**binding["sources"], **binding["compiled_inputs"]}.items():
        require(digest(name) == expected, "Audit source changed: " + name)
    execution_details(result, csv_rows(execution / "deals.csv"), csv_rows(execution / "bars.csv"), meta)
    result["authority"] = "READ_ONLY_RECORDED_TRADE_DIAGNOSIS_NOT_STRATEGY_CHANGE"
    result["evidence"] = {str(p): digest(p) for p in (journal, journal.parent / "before-stop.json", probe_path, catalogue_path, Path(__file__))}
    result["evidence"].update({str(p): digest(p) for p in (execution / "deals.csv", execution / "bars.csv", execution / "meta.csv", launch_path, build.with_suffix(".build.json"))})
    result["limits"] = ["Only the closed positions in the supplied fixed snapshot; not all later demo trades.",
                        "M1 context uses only whole Bid candles inside the position lifetime; excludes entry/exit partial minutes. Short favorable movement is an upper bound because Ask is unavailable.",
                        "Original source signals have not been rerun on this exact live day's seed; execution-level checks do not prove source parity on all live inputs.",
                        "Removing a recorded order is only ledger arithmetic; no re-simulation of margin, quotes or alternate fills.",
                        "This short observed sample cannot establish a reliable edge or select a best strategy."]
    output = WORK / args.output_run
    require(not output.exists(), "Do not overwrite audit evidence")
    output.mkdir()
    (output / "audit.json").write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    with (output / "trades.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(result["trades"][0]))
        writer.writeheader(); writer.writerows(result["trades"])
    print(json.dumps({k: result[k] for k in ("checks", "execution_checks", "total", "by_side", "by_method", "near_stop_overlaps", "ledger_only_probe")}, default=str, ensure_ascii=False))


if __name__ == "__main__":
    main()
