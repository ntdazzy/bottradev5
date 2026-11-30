"""Read demo execution evidence; TEST datasets never count toward forward milestones."""
import csv
import json
import math
import hashlib
import time
from pathlib import Path
from datetime import datetime, timezone

ERROR_EVENTS = {"CRITICAL", "RECONCILIATION_REQUIRED", "ACCOUNT_NOT_DEMO"}


def read_csv(path, key):
    if not path.exists():
        raise ValueError("MISSING_FILE: " + str(path))
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    seen = set()
    for r in rows:
        if None in r or any(v is None for v in r.values()) or r.get("END") != "END":
            raise ValueError("MALFORMED_CSV: " + str(path))
        if r[key] in seen:
            raise ValueError("DUPLICATE_ID: " + r[key])
        seen.add(r[key])
    return rows


def load(root, allow_test=False):
    root = Path(root)
    meta = json.loads((root / "demo_metadata.json").read_text(encoding="utf-8-sig"))
    if meta.get("complete") is not True:
        raise ValueError("INCOMPLETE_METADATA")
    test = meta["dataset_kind"] != "FORWARD_DEMO"
    if test and not allow_test:
        raise ValueError("TEST_DATA_REFUSED")
    events = read_csv(root / "broker/execution.csv", "event_id")
    baskets = read_csv(root / "broker/actual_baskets.csv", "signal_id")
    sim = read_csv(root / "simulation/baskets.csv", "signal_id")
    if any(r["dataset_kind"] != meta["dataset_kind"] or r["version"] != meta["version"] for r in events + baskets):
        raise ValueError("MIXED_DATASET")
    raw_state=(root / "broker/execution_state.json").read_text(encoding="utf-8-sig")
    state=json.loads(raw_state)
    prefix,separator,_=raw_state.partition(',"payload_sha256":')
    if not separator or hashlib.sha256(prefix.encode("utf8")).hexdigest()!=state.get("payload_sha256"):
        raise ValueError("STATE_CHECKSUM_FAILED")
    if state.get("account_key")!=meta["account_key"]:
        raise ValueError("STATE_ACCOUNT_MISMATCH")
    h = json.loads((root / "demo_health.json").read_text(encoding="utf-8-sig"))
    return dict(root=root, meta=meta, events=events, baskets=baskets, sim=sim, state=state, heartbeat=h, test=test)


def health(d, now=None):
    now = int(time.time() * 1000) if now is None else now
    h, m = d["heartbeat"], d["meta"]
    issues = []
    def check(ok, code):
        if not ok:
            issues.append(code)
    check(h.get("complete") is True, "INCOMPLETE_HEALTH")
    check(h["version"] == m["version"] and h["account_key"] == m["account_key"], "IDENTITY_MISMATCH")
    check(0 <= now - h["utc_ms"] <= 30000 and h["alive"] == 1, "HEARTBEAT_STALE")
    check(h["account_demo"] == 1, "ACCOUNT_NOT_DEMO")
    check(h["connected"] == 1, "NO_CONNECTION")
    check(h["runtime_healthy"] == h["state_healthy"] == h["log_healthy"] == 1, "DATA_OR_WRITE_ERROR")
    check(h.get("data_status", "READY") == "READY", "HISTORY_OR_RUNTIME_NOT_READY")
    check(h["synchronized"] == 1 and 0 <= now - h["last_reconcile_ms"] <= 30000, "RECONCILIATION_STALE")
    check(h["blocked"] == 0, "RECONCILIATION_REQUIRED")
    check(h["xau_positions"] <= 1 and h["xau_orders"] == 0, "EXTRA_POSITION_OR_ORDER")
    if m["mode"] == "DEMO_AUTO":
        check(h["demo_auto_enabled"] == 1 and m["enabled_utc_ms"] > 0, "DEMO_AUTO_NOT_ENABLED")
    if h["active"]:
        check(h["broker_exists"] == 1 and h["position_id"] == h["broker_id"], "POSITION_MISMATCH")
        check(h["broker_sl"] > 0 and abs(h["broker_sl"] - h["state_sl"]) < 1e-8, "STOP_MISMATCH")
        if h["partial_done"]:
            check(abs(h["broker_volume"] - h["runner_volume"]) < 1e-8, "PARTIAL_VOLUME_MISMATCH")
        state = d["state"]
        if not h.get("pending", state.get("pending", 0)):
            if not h["partial_done"] and h.get("hit2_ms", state.get("hit2_ms", -1)) >= 0:
                check(h.get("partial_attempts", state.get("partial_attempts", 0)) < 3, "PARTIAL_RETRY_LIMIT")
            if h["partial_done"] and h.get("stop_attempts", state.get("stop_attempts", 0)) >= 3:
                desired = h.get("desired_sl", state.get("desired_sl", h["broker_sl"]))
                side = state.get("side", 0)
                check(side * (desired - h["broker_sl"]) <= 1e-8, "STOP_RETRY_LIMIT")
        if h.get("management_issue"):
            issues.append(h["management_issue"])
    else:
        check(h["broker_exists"] == 0 and h["xau_positions"] == 0, "UNTRACKED_POSITION")
    if h["market_open"]:
        check(0 <= now - h["quote_ms"] <= 120000, "STALE_QUOTE")
    recent_errors = [e for e in d["events"] if e["event"] in ERROR_EVENTS and now-int(e["utc_ms"]) <= 30000]
    if recent_errors:
        issues.append("RECENT_TRADE_ERROR")
    return dict(status="OK" if not issues else "ERROR", issues=sorted(set(issues)),
                account_demo=bool(h["account_demo"]), demo_auto_enabled=bool(h["demo_auto_enabled"]),
                active=bool(h["active"]), market_open=bool(h["market_open"]), last_reconcile_ms=h["last_reconcile_ms"])


def metrics(rows):
    values = [float(r["net_R"]) for r in sorted(rows, key=lambda r: (int(r["exit_ms"]), r["signal_id"]))]
    peak = equity = dd = 0.0
    for v in values:
        equity += v
        peak = max(peak, equity)
        dd = max(dd, peak-equity)
    return dict(N=len(values), wins=sum(v > 0 for v in values), losses=sum(v < 0 for v in values),
                flat=sum(v == 0 for v in values), total_R=equity if values else None,
                mean_R=equity/len(values) if values else None, DD=dd if values else None)


def summarize(d):
    m, events = d["meta"], d["events"]
    start = int(m["forward_start_ms"])
    entry = {r["signal_id"]: r for r in events if r["event"] == "REAL_ENTRY"}
    exits = {r["signal_id"]: r for r in events if r["event"] == "REAL_EXIT"}
    sim = {r["signal_id"]: r for r in d["sim"]}
    rows, excluded, execution_issues, cash_rows, all_r_rows = [], [], [], [], []
    for r in d["baskets"]:
        if int(r["fill_ms"]) < start or r["signal_id"] not in entry or r["signal_id"] not in exits:
            excluded.append(r["signal_id"]); continue
        cash_rows.append(r)
        if r.get("execution_issue"):
            execution_issues.append(r)
        try:
            valid = math.isfinite(float(r["net_R"]))
        except (ValueError, TypeError):
            valid = False
        if not valid:
            excluded.append(r["signal_id"]); continue
        all_r_rows.append(r)
        if r.get("execution_issue"):
            continue
        rows.append(r)
    def mean(values):
        return sum(values)/len(values) if values else None
    costs = [e for e in events if e["event"] in {"REAL_ENTRY", "REAL_PARTIAL", "REAL_EXIT"}]
    deltas = [float(r["net_R"])-float(sim[r["signal_id"]]["R"]) for r in rows if r["signal_id"] in sim and sim[r["signal_id"]]["R"]]
    daily = {}
    for r in rows:
        day = datetime.fromtimestamp(int(r["fill_ms"])/1000, timezone.utc).strftime("%Y-%m-%d")
        daily.setdefault(day, []).append(r)
    counts = {e: sum(r["event"] == e for r in events) for e in ["PARTIAL_CLOSE_FAIL", "STOP_MODIFY_FAIL", "CONNECTION_RESTORED", "NO_CONNECTION"]}
    counts["ORDER_REJECT"] = sum(r["event"] == "ORDER_REJECT" and r["event_id"].endswith("|RESPONSE") for r in events)
    eligible = not d["test"] and m["mode"] == "DEMO_AUTO"
    return dict(version=m["version"], dataset_kind=m["dataset_kind"], mode=m["mode"], forward_start_ms=start,
                completed=len(rows), excluded=excluded, active=bool(d["state"]["active"]),
                completed_including_execution_issues=len(cash_rows),
                cash_net_money=sum(float(r["net_money"]) for r in cash_rows if r.get("net_money") and math.isfinite(float(r["net_money"]))),
                execution_issues=[dict(signal_id=r["signal_id"],side=r["side"],issue=r["execution_issue"],net_money=r.get("net_money"),net_R=r.get("net_R")) for r in execution_issues],
                all_execution_by_side={side:metrics([r for r in all_r_rows if side=="ALL" or r["side"]==side]) for side in ["ALL","BUY","SELL"]},
                cash_by_side={side:sum(float(r["net_money"]) for r in cash_rows if (side=="ALL" or r["side"]==side) and r.get("net_money") and math.isfinite(float(r["net_money"]))) for side in ["ALL","BUY","SELL"]},
                by_side={side:metrics([r for r in rows if side=="ALL" or r["side"]==side]) for side in ["ALL","BUY","SELL"]},
                daily={day:{side:metrics([r for r in rs if side=="ALL" or r["side"]==side]) for side in ["ALL","BUY","SELL"]} for day,rs in sorted(daily.items())},
                mean_sim_real_delta=mean(deltas), sim_real_pairs=len(deltas),
                average_slippage_price=mean([float(e["slippage_price"]) for e in costs if e["slippage_price"]]),
                average_spread=mean([float(e["spread"]) for e in costs if e["spread"]]), errors=counts,
                checkpoints={str(n):eligible and len(rows)>=n for n in [25,50,100]},
                conclusion="TEST_DATA_ONLY" if d["test"] else "INSUFFICIENT_FORWARD_SAMPLE" if len(rows)<100 else "REVIEW_ONLY_NO_AUTOMATIC_RETUNE")
