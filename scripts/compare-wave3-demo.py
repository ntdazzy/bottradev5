"""Join simulation and MT5 execution by frozen signal ID; never fill missing results."""
import argparse
import csv
import json
from pathlib import Path


def read(path):
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    if any(None in r or any(v is None for v in r.values()) or r.get("END") != "END" for r in rows):
        raise ValueError("Malformed CSV: " + str(path))
    return rows


def index(rows, key):
    result = {}
    for row in rows:
        if row[key] in result:
            raise ValueError("Duplicate ID: " + row[key])
        result[row[key]] = row
    return result


def run(root, out):
    signals = index(read(root / "simulation/signals.csv"), "signal_id")
    sim = index(read(root / "simulation/baskets.csv"), "signal_id")
    actual = index(read(root / "broker/actual_baskets.csv"), "signal_id")
    events = read(root / "broker/execution.csv")
    index(events, "event_id")
    real_entry = {r["signal_id"]: r for r in events if r["event"] == "REAL_ENTRY"}
    real_exit = {r["signal_id"]: r for r in events if r["event"] == "REAL_EXIT"}
    sim_exit = {r["signal_id"]: r for r in events if r["event"] == "SIM_EXIT"}
    entry_intents = {r["signal_id"]: r for r in events if r["event"] == "INTENT" and r["action"] == "ENTRY"}
    rejects = {r["signal_id"]: r["detail"] for r in events if r["event"] in ["SIGNAL_REJECTED", "ORDER_REJECT", "RECONCILIATION_REQUIRED"]}
    rows = []
    ids = sorted({r["signal_id"] for r in signals.values() if r["selected"] == "1"} | set(actual))
    for ident in ids:
        s, p, a = signals.get(ident, {}), sim.get(ident, {}), actual.get(ident, {})
        side = s.get("side", a.get("side", ""))
        d = 1 if side == "BUY" else -1
        re, rx, sx, intent = real_entry.get(ident, {}), real_exit.get(ident, {}), sim_exit.get(ident, {}), entry_intents.get(ident, {})
        row = dict(signal_id=ident, side=side, sim_entry=s.get("entry", ""), actual_entry=a.get("entry", real_entry.get(ident, {}).get("actual_price", "")),
                   sim_final_exit=sx.get("actual_price", ""), actual_final_exit=a.get("exit_price", rx.get("actual_price", "")),
                   sim_exit_ms=p.get("exit_ms", ""), actual_exit_ms=a.get("exit_ms", ""),
                   sim_R=p.get("R", ""), actual_price_R=a.get("price_R", ""), actual_net_R=a.get("net_R", ""),
                   entry_difference="", entry_difference_R="", final_exit_difference="", final_exit_difference_R="", weighted_exit_difference="",
                   entry_spread=intent.get("spread", ""), exit_spread=rx.get("spread", ""),
                   entry_slippage=re.get("slippage_price", ""), exit_slippage=rx.get("slippage_price", ""),
                   entry_slippage_R=re.get("slippage_R", ""), exit_slippage_R=rx.get("slippage_R", ""),
                   fill_delay_ms="", request_to_fill_ms="", exit_delay_ms="", R_difference="", status=a.get("status", "NO_COMPLETED_ACTUAL"), reason=rejects.get(ident, ""))
        if row["sim_entry"] and row["actual_entry"]:
            row["entry_difference"] = d * (float(row["actual_entry"]) - float(row["sim_entry"]))
            if float(s.get("risk", 0)) > 0:
                row["entry_difference_R"] = row["entry_difference"] / float(s["risk"])
        if a and s:
            row["fill_delay_ms"] = int(a["fill_ms"]) - int(s["entry_ms"])
        if a and intent:
            row["request_to_fill_ms"] = int(a["fill_ms"]) - int(intent["market_ms"])
        if row["sim_final_exit"] and row["actual_final_exit"]:
            row["final_exit_difference"] = -d * (float(row["actual_final_exit"]) - float(row["sim_final_exit"]))
            if float(s.get("risk", 0)) > 0:
                row["final_exit_difference_R"] = row["final_exit_difference"] / float(s["risk"])
        if row["sim_exit_ms"] and row["actual_exit_ms"]:
            row["exit_delay_ms"] = int(row["actual_exit_ms"]) - int(row["sim_exit_ms"])
        if row["sim_R"] and row["actual_price_R"]:
            row["R_difference"] = float(row["actual_price_R"]) - float(row["sim_R"])
            row["weighted_exit_difference"] = -d * ((float(a["entry"]) + d * float(a["price_R"]) * float(a["risk_price"])) -
                                                       (float(s["entry"]) + d * float(p["R"]) * float(s["risk"])))
        rows.append(row)
    out.mkdir(parents=True, exist_ok=True)
    if rows:
        with (out / "sim-vs-actual.csv").open("w", encoding="utf8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]), delimiter=";")
            writer.writeheader()
            writer.writerows(rows)
    state = json.loads((root / "broker/execution_state.json").read_text(encoding="utf-8-sig"))
    differences = [float(r["R_difference"]) for r in rows if r["R_difference"] != ""]
    by_side = {}
    for side in ["BUY", "SELL"]:
        trades = sorted((a for a in actual.values() if a["side"] == side), key=lambda a: int(a["exit_ms"]))
        values = [float(a["net_R"]) for a in trades if a["net_R"]]
        equity = peak = dd = 0
        for value in values:
            equity += value
            peak = max(peak, equity)
            dd = max(dd, peak - equity)
        by_side[side] = dict(N=len(values), total_R=sum(values), mean_R=sum(values) / len(values) if values else None, drawdown_R=dd)
    result = dict(signals_selected=len(ids), actual_entries=len(real_entry), actual_completed=len(actual),
                  actual_active=bool(state["active"]), reconciliation_blocked=bool(state["blocked"]),
                  pairs_with_R=len(differences), by_side=by_side,
                  request_count=sum(r["event"] == "REQUEST_SENT" for r in events),
                  errors=[r["detail"] for r in events if r["event"] in ["CRITICAL", "RECONCILIATION_REQUIRED"]],
                  mean_price_R_difference=sum(differences) / len(differences) if differences else None)
    (out / "summary.json").write_text(json.dumps(result, indent=2), encoding="utf8")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    run(args.root, args.out)
