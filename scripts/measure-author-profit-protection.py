"""Frozen, retrospective quote comparison of original exits and 1R protection."""
import argparse
import hashlib
import json
import math
import re
import runpy
from collections import Counter
from datetime import datetime
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "local/author-portfolio-20261011"
LOCK = ROOT / "docs/research/144-profit-protection-lock.json"
H = runpy.run_path(str(ROOT / "scripts/check-author-demo-source.py"), run_name="evidence_io")
read, write, sha = H["read"], H["write"], H["sha"]
CORE_PATH = ROOT / "local/luxalgo-research-20261009/exit-transfer-v1/measure.py"
CASH_PATH = ROOT / "local/luxalgo-research-20261010/classic-bar-setups-v1/measure-gimmee.py"
CHECK_PATH = ROOT / "local/luxalgo-research-20261010/classic-bar-setups-v1/verify-money-gimmee.py"
CORE = runpy.run_path(str(CORE_PATH), run_name="unchanged_quotes")
CASH = runpy.run_path(str(CASH_PATH), run_name="unchanged_cash")
CASH_CHECK = runpy.run_path(str(CHECK_PATH), run_name="independent_cash")
POLICIES = [("original", False, 0), ("breakeven", True, 0),
            ("partial30", True, 30), ("partial50", True, 50), ("partial70", True, 70)]


def partial_units(lot, percent):
    units = int(round(lot / .01))
    close = int((Decimal(str(lot)) * percent / 100 / Decimal("0.01")).to_integral_value(rounding=ROUND_FLOOR))
    return close if close >= 1 and units-close >= 1 else 0


def entry_stop(fill, side, tick):
    step = Decimal(str(tick))
    return float((Decimal(str(fill))/step).to_integral_value(rounding=ROUND_CEILING if side == 1 else ROUND_FLOOR)*step)


def clipped(t, end):
    t = dict(t)
    if t["exit_index"] is not None and t["exit_index"] >= end:
        t.update(exit_index=None, exit_ms=None, exit_price=None, reason="OPEN_AT_END")
    return t


def protected_trade(t, q, end, lot, use_be, percent, tick):
    """Accelerated crossings, bounded by this run's last quote and source exit."""
    t = clipped(t, end)
    n, side, fill = int(round(lot/.01)), t["side"], t["entry_price"]
    legs = [dict(t) for _ in range(n)]
    info = {"trigger_index": None, "partial_units": 0, "eligible": False, "partial_skipped": False,
            "initial_risk": None, "remaining_exit_index": t["exit_index"], "remaining_reason": t["reason"]}
    if not (use_be or percent) or t["stop"] is None or not math.isfinite(t["stop"]):
        return legs, info
    risk = side*(fill-t["stop"])
    if risk <= 0:
        return legs, info
    info.update(eligible=True, initial_risk=risk)
    limit = min(end, t["exit_index"]+1) if t["exit_index"] is not None else end
    at = q.first_hit(t["entry_index"], side, t["stop"], fill+side*risk, limit)
    if at is None or at == t["exit_index"]:
        return legs, info
    price = float(q.bid[at] if side == 1 else q.ask[at])
    if side*(price-fill) < risk-1e-10 or side*(price-t["target"]) >= 0:
        return legs, info
    info["trigger_index"] = at
    close = partial_units(lot, percent)
    info.update(partial_units=close, partial_skipped=bool(percent and not close))
    for leg in legs[:close]:
        leg.update(exit_index=at, exit_ms=int(q.time[at]), exit_price=price, reason="PARTIAL_1R")
    managed_stop = entry_stop(fill, side, tick) if use_be else t["stop"]
    finish = q.first_hit(at+1, side, managed_stop, t["target"], limit) if at+1 < limit else None
    if finish is not None:
        exit_price = float(q.bid[finish] if side == 1 else q.ask[finish])
        reason = "BREAKEVEN_STOP" if side*(exit_price-managed_stop) <= 0 else "TARGET"
        for leg in legs[close:]:
            leg.update(exit_index=finish, exit_ms=int(q.time[finish]), exit_price=exit_price, reason=reason)
        info.update(remaining_exit_index=finish, remaining_reason=reason)
    return legs, info


def direct_trade(t, values, end, lot, use_be, percent, tick):
    """Independent array scan: no minute index, no producer crossing helper."""
    t = clipped(t, end)
    n, side, fill = int(round(lot/.01)), t["side"], t["entry_price"]
    legs = [dict(t) for _ in range(n)]
    if not (use_be or percent) or t["stop"] is None or not math.isfinite(t["stop"]):
        return legs
    risk = side*(fill-t["stop"])
    if risk <= 0:
        return legs
    prices = values["bid"] if side == 1 else values["ask"]
    limit = min(end, t["exit_index"]+1) if t["exit_index"] is not None else end
    segment = prices[t["entry_index"]:limit]
    # Every possible decision is visited in its original quote order.
    be_stop = entry_stop(fill, side, tick) if use_be else t["stop"]
    candidates = np.flatnonzero((side*(segment-t["stop"]) <= 0) | (side*(segment-t["target"]) >= 0) |
                               (side*(segment-fill) >= risk-1e-10) | (side*(segment-be_stop) <= 0))
    active, close = False, partial_units(lot, percent)
    for offset in candidates:
        at = t["entry_index"]+int(offset)
        price = float(prices[at])
        if at == t["exit_index"]:
            break
        if active:
            if side*(price-be_stop) <= 0 or side*(price-t["target"]) >= 0:
                reason = "BREAKEVEN_STOP" if side*(price-be_stop) <= 0 else "TARGET"
                for leg in legs[close:]:
                    leg.update(exit_index=at, exit_ms=int(values["ms"][at]), exit_price=price, reason=reason)
                break
        elif side*(price-t["stop"]) <= 0 or side*(price-t["target"]) >= 0:
            break
        elif side*(price-fill) >= risk-1e-10:
            active = True
            for leg in legs[:close]:
                leg.update(exit_index=at, exit_ms=int(values["ms"][at]), exit_price=price, reason="PARTIAL_1R")
    return legs


def visible(legs):
    return [(t["entry_index"], t["exit_index"], t["exit_price"], t["reason"]) for t in legs]


def pnl(legs, values, end, factor):
    return sum(t["side"]*((t["exit_price"] if t["exit_index"] is not None else
               float(values["bid" if t["side"] == 1 else "ask"][end-1]))-t["entry_price"])*factor for t in legs)


def direction_rows(trades, bars, values, end, factor):
    close = [b["close"] for b in bars]
    ema, known = [], np.array([b["closeTime"] for b in bars])
    for price in close:
        ema.append(price if not ema else (2/51)*price+(49/51)*ema[-1])
    result = []
    for t in trades:
        at = int(np.searchsorted(known, t["entry_ms"], side="right"))-1
        direction = 0
        if at >= 54:
            direction = 1 if close[at] > ema[at] > ema[at-5] else -1 if close[at] < ema[at] < ema[at-5] else 0
        result.append({"provider": t["provider"], "entry_ms": t["entry_ms"], "exit_ms": t["exit_ms"], "side": t["side"],
                       "direction": direction, "counter_direction": bool(direction and t["side"] != direction),
                       "closed": t["exit_index"] is not None, "pnl_usd": pnl([t], values, end, factor),
                       "h1_known_ms": None if at < 0 else int(known[at]),
                       "h1_close": None if at < 0 else close[at], "ema50": None if at < 0 else ema[at],
                       "ema50_five_bars_before": None if at < 5 else ema[at-5],
                       "initial_risk_usd": None if t["stop"] is None else t["side"]*(t["entry_price"]-t["stop"])*factor})
        assert at < 0 or known[at] <= t["entry_ms"]
    return result


def main(run):
    assert re.fullmatch(r"portfolio144_[a-z0-9_]+", run)
    assert sha(LOCK) == LOCK.with_suffix(".sha256").read_text().strip()
    out = WORK / run
    out.mkdir(exist_ok=False)
    inputs = [LOCK, CORE_PATH, CASH_PATH, CHECK_PATH, Path(__file__),
              ROOT/"docs/research/142-four-source-candidate-lock.json", WORK/"code-isolation.json"]
    for folder in ("september141", "october143"):
        inputs.append(WORK/folder/"data/receipt.json")
        inputs.append(WORK/folder/("portfolio141_money_v1" if folder == "september141" else "portfolio143_money_v1")/"verification.json")
    inputs.extend(sorted((ROOT/"mql5/Include/BotVang/AuthorPortfolio").glob("*.mqh")))
    inputs.extend([ROOT/"mql5/Experts/BotVang/PortfolioProtectedDemo.mq5", ROOT/"mql5/Experts/BotVang/PortfolioMultiDemo.mq5"])
    for label in ("portfolio137_btc_restart_check_v1", "portfolio134_gold_preflight_v1"):
        path = WORK/label/"launch.json"
        inputs.append(path)
        probe = Path(read(path)["output"])
        inputs.append(probe)
        rows = H["rows"](probe)
        fields = {r["key"]: r["value"] for r in rows}
        for symbol in ("BTCUSD", "XAUUSD"):
            assert float(fields[symbol+".min_lot"]) == float(fields[symbol+".step_lot"]) == .01
    hashes = {str(p): sha(p) for p in inputs}
    write(out/"before-money.json", {"lock_sha256": sha(LOCK), "files_sha256": hashes, "broker_minimum": .01,
                                   "broker_step": .01, "new_demo_deployment": False, "retrospective": True})
    catalogue = read(WORK/"code-isolation.json")["catalogue"]
    results, diagnostics, checks = [], [], 0
    for period, folder, money_run, dates in (
        ("september", "september141", "portfolio141_money_v1", ("2026-09-15", "2026-10-01", "2026-09-23")),
        ("october", "october143", "portfolio143_money_v1", ("2026-10-01", "2026-10-11", "2026-10-06"))):
        start, stop, cut = [CORE["ms"](d+"T00:00:00+07:00") for d in dates]
        receipt = read(WORK/folder/"data/receipt.json")
        gate = read(WORK/folder/money_run/"verification.json")
        for symbol in ("BTCUSDm", "XAUUSDm"):
            market = next(d for d in receipt["datasets"] if d["symbol"] == symbol and d["minutes"] == 60)
            assert sha(market["quote_path"]) == market["quotes_sha256"]
            assert sha(market["path"]) == market["sha256"]
            values = np.load(market["quote_path"], mmap_mode="r", allow_pickle=False)
            q = CORE["Quotes"](values)
            end, prefix_end = [int(np.searchsorted(values["ms"], at, side="left")) for at in (stop, cut)]
            small = CORE["Quotes"](values[:prefix_end])
            base = []
            for d in catalogue:
                if d["mode"] != (1 if symbol == "BTCUSDm" else 0):
                    continue
                path = WORK/folder/money_run/f"provider_{d['id']}.json"
                saved = next(r for r in gate["results"] if r["provider"] == d["id"])
                assert sha(path) == saved["file_sha256"]
                hashes[str(path)] = sha(path)
                detail = read(path)
                assert detail["definition"] == d
                base.extend({**t, "provider": d["id"], "method": d["name"]} for t in detail["trades"])
            base.sort(key=lambda t: (t["entry_index"], t["method"]))
            factor = .01*market["spec"]["contract_size"]
            diagnostic = direction_rows(base, read(market["path"]), values, end, factor)
            diagnostics.append({"period": period, "symbol": symbol, "definition": read(LOCK)["trend_diagnostic"], "trades": diagnostic})
            for group, trades in (("control26", base), ("candidate4", [t for t in base if t["provider"] in (6,8,17,18)])):
                for lot in (.01, .03):
                    baseline_results = None
                    for policy, be, percent in POLICIES:
                        units, positions = [], []
                        for t in trades:
                            legs, info = protected_trade(t, q, end, lot, be, percent, market["spec"]["tick_size"])
                            assert visible(legs) == visible(direct_trade(t, values, end, lot, be, percent, market["spec"]["tick_size"]))
                            if t["entry_index"] < prefix_end:
                                full, _ = protected_trade(t, q, prefix_end, lot, be, percent, market["spec"]["tick_size"])
                                short, _ = protected_trade(t, small, prefix_end, lot, be, percent, market["spec"]["tick_size"])
                                assert visible(full) == visible(short)
                                assert visible(short) == visible(direct_trade(t, values[:prefix_end], prefix_end, lot, be, percent, market["spec"]["tick_size"]))
                                checks += 1
                            total = pnl(legs, values, end, factor)
                            old = pnl([t], values, end, lot*market["spec"]["contract_size"])
                            closed = all(leg["exit_index"] is not None for leg in legs)
                            positions.append({**info, "provider": t["provider"], "side": t["side"], "entry_ms": t["entry_ms"],
                                              "original_exit_ms": t["exit_ms"], "closed": closed, "net_usd": total,
                                              "original_net_usd": old, "change_usd": total-old,
                                              "effective_partial_percent": info["partial_units"]*.01/lot*100})
                            units.extend(legs)
                        money = CASH["ledger"](q, units, start, stop, market["spec"], [.01])
                        CASH_CHECK["check_cash"](values, {"trades": units, "money": money}, start, stop, market["spec"])
                        assert abs(money[0]["equity_change_usd"]-sum(p["net_usd"] for p in positions)) < 1e-7
                        counts = Counter("win" if p["net_usd"] > 1e-8 else "loss" if p["net_usd"] < -1e-8 else "flat" for p in positions if p["closed"])
                        closed = sum(p["closed"] for p in positions)
                        record = {"period": period, "symbol": symbol, "group": group, "lot": lot, "policy": policy,
                                  "closed_positions": closed, "open_positions": len(positions)-closed,
                                  "wins": counts["win"], "losses": counts["loss"], "flat": counts["flat"],
                                  "win_rate_percent": 100*counts["win"]/closed if closed else None,
                                  "triggered": sum(p["trigger_index"] is not None for p in positions),
                                  "partial_closed": sum(p["partial_units"] > 0 for p in positions),
                                  "partial_skipped": sum(p["partial_skipped"] for p in positions),
                                  "saved_original_losers_usd": sum(p["change_usd"] for p in positions if p["original_exit_ms"] is not None and p["original_net_usd"] < 0 and p["change_usd"] > 0),
                                  "reduced_original_winners_usd": -sum(p["change_usd"] for p in positions if p["original_exit_ms"] is not None and p["original_net_usd"] > 0 and p["change_usd"] < 0),
                                  "money": money[0], "cash_count_unit_lot": .01,
                                  "cash_counts_are_unit_legs_not_positions": True, "positions": positions}
                        if policy == "original":
                            baseline_results = money[0]
                            old = CASH["ledger"](q, trades, start, stop, market["spec"], [lot])[0]
                            for key in ("equity_change_usd", "max_drawdown_usd", "max_drawdown_percent", "minimum_equity_usd", "realized_pnl_usd", "open_pnl_usd"):
                                assert abs(old[key]-money[0][key]) < 1e-7, key
                            if lot == .01:
                                path = WORK/folder/money_run/(f"{symbol}_combined.json" if period == "september" else f"{symbol}_control26.json")
                                if group == "control26":
                                    hashes[str(path)] = sha(path)
                                    original = read(path)["money"]
                                    for key in ("equity_change_usd", "max_drawdown_usd", "max_drawdown_percent", "minimum_equity_usd"):
                                        assert abs(original[key]-money[0][key]) < 1e-7
                        record.update(profit_change_usd=money[0]["equity_change_usd"]-baseline_results["equity_change_usd"],
                                      drawdown_change_usd=money[0]["max_drawdown_usd"]-baseline_results["max_drawdown_usd"])
                        path = out/f"{period}_{symbol}_{group}_{int(round(lot*100)):02d}_{policy}.json"
                        write(path, record)
                        results.append({k:v for k,v in record.items() if k != "positions"} | {"path": str(path), "sha256": sha(path)})
                        print(json.dumps({k:record[k] for k in ("period", "symbol", "group", "lot", "policy", "profit_change_usd", "drawdown_change_usd")}), flush=True)
    for path, digest in hashes.items():
        assert sha(path) == digest, path
    write(out/"loss-direction-diagnostic.json", {"definition": read(LOCK)["trend_diagnostic"], "results": diagnostics, "not_a_filter": True})
    write(out/"verification.json", {"status": "PROFIT_PROTECTION_RETROSPECTIVE_CHECKED", "results": results,
          "prefix_checks": checks, "all_prices_and_cash_independently_checked": True,
          "lock_sha256": sha(LOCK), "files_sha256": hashes, "before_money_sha256": sha(out/"before-money.json"),
          "diagnostic_sha256": sha(out/"loss-direction-diagnostic.json"), "new_demo_deployment": False,
          "broker_acknowledgement_latency_modeled": False, "additional_fees_zero": True,
          "note": "Idealized same-quote breakeven and partial; actual EA waits for server protection confirmation before partial."})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True)
    main(parser.parse_args().run)
