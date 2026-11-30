"""Read CENT10 demo execution evidence (WAVE3-SETUP1-DEMO-5-CENT10); TEST datasets never count.

Copy of wave3_demo_monitor.py (H50, unchanged) with the CENT10 additions:
- a WHOLE position (one volume step, closed 100% at +2R) must keep
  broker_volume == initial_volume == one step, runner 0 and no partial;
- TARGET_RETRY_LIMIT (3 sent +2R closes failed) is reported, like the H50 limits;
- the broker quote time may be up to QUOTE_AHEAD_MS ahead of the PC clock
  (server/PC clock skew is not a stale quote);
- round 65e: the EA replaces demo_health.json / demo_metadata.json / execution_state.json with
  write-tmp + FileMove, and Windows refuses that replace while ANY handle is open on the target
  (measured with Wave3DemoCent10ReplaceProbe: error 5004 also for a ReadWrite|Delete-shared reader).
  So every file is copied in one short read and closed before it is parsed (sharing errors are
  retried), and while the EA runs (fresh heartbeat, alive=1) execution_state.json is not opened at
  all: the state view comes from the heartbeat, which the EA writes from the same state.
"""
import csv
import io
import json
import math
import hashlib
import time
from pathlib import Path
from datetime import datetime, timezone

VERSION = "WAVE3-SETUP1-DEMO-5-CENT10"
ERROR_EVENTS = {"CRITICAL", "RECONCILIATION_REQUIRED", "ACCOUNT_NOT_DEMO"}
MAX_RETRIES = 3
QUOTE_AHEAD_MS = 5000
QUOTE_STALE_MS = 120000
VOLUME_EPS = 1e-8
LIVE_MS = 30000
READ_TRIES = 10
READ_WAIT_S = 0.05
STATE_FIELDS = ("account_key", "active", "pending", "partial_done", "hit2_ms", "partial_attempts", "stop_attempts",
                "target_attempts", "desired_sl", "initial_volume", "runner_volume", "position_id", "blocked", "blocked_reason")


def read_bytes(path):
    """Copy a live file in one short read (open, read, close); parsing happens after it is closed.
    A sharing error (the EA is replacing the file right now) is retried READ_TRIES times."""
    for attempt in range(READ_TRIES):
        try:
            return Path(path).read_bytes()
        except (PermissionError, FileNotFoundError):
            if attempt == READ_TRIES - 1:
                raise
            time.sleep(READ_WAIT_S)


def read_json(path):
    return json.loads(read_bytes(path).decode("utf-8-sig"))


def ea_running(h, now):
    """The EA wrote this heartbeat less than LIVE_MS ago and has not stopped (OnDeinit writes alive=0)."""
    try:
        return h.get("alive") == 1 and 0 <= now - int(h["utc_ms"]) <= LIVE_MS
    except (KeyError, TypeError, ValueError):
        return False


def state_from_heartbeat(h):
    """State view of a running EA, taken from its heartbeat instead of opening execution_state.json."""
    view = {k: h[k] for k in STATE_FIELDS if k in h}
    view["whole"] = 1 if h.get("management") == "WHOLE" else 0
    return view


def read_csv(path, key):
    if not path.exists():
        raise ValueError("MISSING_FILE: " + str(path))
    rows = list(csv.DictReader(io.StringIO(read_bytes(path).decode("utf-8-sig"), newline=""), delimiter=";"))
    seen = set()
    for r in rows:
        if None in r or any(v is None for v in r.values()) or r.get("END") != "END":
            raise ValueError("MALFORMED_CSV: " + str(path))
        if r[key] in seen:
            raise ValueError("DUPLICATE_ID: " + r[key])
        seen.add(r[key])
    return rows


def load(root, allow_test=False, now=None):
    root = Path(root)
    now = int(time.time() * 1000) if now is None else now
    meta = read_json(root / "demo_metadata.json")
    if meta.get("complete") is not True:
        raise ValueError("INCOMPLETE_METADATA")
    if meta.get("version") != VERSION:
        raise ValueError("NOT_CENT10_DATASET: " + str(meta.get("version")))
    test = meta["dataset_kind"] != "FORWARD_DEMO"
    if test and not allow_test:
        raise ValueError("TEST_DATA_REFUSED")
    events = read_csv(root / "broker/execution.csv", "event_id")
    baskets = read_csv(root / "broker/actual_baskets.csv", "signal_id")
    sim = read_csv(root / "simulation/baskets.csv", "signal_id")
    if any(r["dataset_kind"] != meta["dataset_kind"] or r["version"] != meta["version"] for r in events + baskets):
        raise ValueError("MIXED_DATASET")
    h = read_json(root / "demo_health.json")
    if ea_running(h, now):
        state, source = state_from_heartbeat(h), "demo_health.json"
    else:
        raw_state = read_bytes(root / "broker/execution_state.json").decode("utf-8-sig")
        state, source = json.loads(raw_state), "broker/execution_state.json"
        prefix, separator, _ = raw_state.partition(',"payload_sha256":')
        if not separator or hashlib.sha256(prefix.encode("utf8")).hexdigest() != state.get("payload_sha256"):
            raise ValueError("STATE_CHECKSUM_FAILED")
    if state.get("account_key") != meta["account_key"]:
        raise ValueError("STATE_ACCOUNT_MISMATCH")
    return dict(root=root, meta=meta, events=events, baskets=baskets, sim=sim, state=state, heartbeat=h, test=test, state_source=source)


def same(a, b):
    return abs(float(a) - float(b)) < VOLUME_EPS


def whole_issues(h, state, step):
    """An active one-step WHOLE position: exact one step, never a runner, never a partial."""
    issues = []
    initial = h.get("initial_volume", state.get("initial_volume", 0))
    if not (step > 0 and same(h["broker_volume"], initial) and same(initial, step)):
        issues.append("WHOLE_VOLUME_MISMATCH")
    if not same(h.get("runner_volume", 0), 0):
        issues.append("WHOLE_RUNNER_PRESENT")
    if h.get("partial_done") or state.get("partial_done"):
        issues.append("WHOLE_PARTIAL_DONE")
    return issues


def health(d, now=None):
    now = int(time.time() * 1000) if now is None else now
    h, m = d["heartbeat"], d["meta"]
    state = d["state"]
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
    management = ""
    if h["active"]:
        check(h["broker_exists"] == 1 and h["position_id"] == h["broker_id"], "POSITION_MISMATCH")
        check(h["broker_sl"] > 0 and abs(h["broker_sl"] - h["state_sl"]) < 1e-8, "STOP_MISMATCH")
        whole_state = int(state.get("whole", 0)) == 1
        management = h.get("management") or ("WHOLE" if whole_state else "H50")
        check((management == "WHOLE") == whole_state, "MANAGEMENT_MISMATCH")
        pending = h.get("pending", state.get("pending", 0))
        hit2 = h.get("hit2_ms", state.get("hit2_ms", -1))
        if management == "WHOLE":
            issues.extend(whole_issues(h, state, float(m.get("min_total_volume", 0))))
            attempts = h.get("target_attempts", state.get("target_attempts", 0))
            if not pending and hit2 >= 0:
                check(attempts < MAX_RETRIES, "TARGET_RETRY_LIMIT")
        else:
            if h["partial_done"]:
                check(abs(h["broker_volume"] - h["runner_volume"]) < 1e-8, "PARTIAL_VOLUME_MISMATCH")
            if not pending:
                if not h["partial_done"] and hit2 >= 0:
                    check(h.get("partial_attempts", state.get("partial_attempts", 0)) < MAX_RETRIES, "PARTIAL_RETRY_LIMIT")
                if h["partial_done"] and h.get("stop_attempts", state.get("stop_attempts", 0)) >= MAX_RETRIES:
                    desired = h.get("desired_sl", state.get("desired_sl", h["broker_sl"]))
                    side = state.get("side", 0)
                    check(side * (desired - h["broker_sl"]) <= 1e-8, "STOP_RETRY_LIMIT")
        if h.get("management_issue"):
            issues.append(h["management_issue"])
    else:
        check(h["broker_exists"] == 0 and h["xau_positions"] == 0, "UNTRACKED_POSITION")
    if h["market_open"]:
        # Negative age = the server quote time is ahead of this PC clock; tolerate a small skew.
        check(-QUOTE_AHEAD_MS <= now - h["quote_ms"] <= QUOTE_STALE_MS, "STALE_QUOTE")
    recent_errors = [e for e in d["events"] if e["event"] in ERROR_EVENTS and now - int(e["utc_ms"]) <= 30000]
    if recent_errors:
        issues.append("RECENT_TRADE_ERROR")
    return dict(status="OK" if not issues else "ERROR", issues=sorted(set(issues)),
                account_demo=bool(h["account_demo"]), demo_auto_enabled=bool(h["demo_auto_enabled"]),
                active=bool(h["active"]), management=management,
                target_attempts=h.get("target_attempts", state.get("target_attempts", 0)) if management == "WHOLE" else None,
                market_open=bool(h["market_open"]), last_reconcile_ms=h["last_reconcile_ms"],
                state_source=d.get("state_source", "broker/execution_state.json"))


def metrics(rows):
    values = [float(r["net_R"]) for r in sorted(rows, key=lambda r: (int(r["exit_ms"]), r["signal_id"]))]
    peak = equity = dd = 0.0
    for v in values:
        equity += v
        peak = max(peak, equity)
        dd = max(dd, peak - equity)
    return dict(N=len(values), wins=sum(v > 0 for v in values), losses=sum(v < 0 for v in values),
                flat=sum(v == 0 for v in values), total_R=equity if values else None,
                mean_R=equity / len(values) if values else None, DD=dd if values else None)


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
        return sum(values) / len(values) if values else None
    costs = [e for e in events if e["event"] in {"REAL_ENTRY", "REAL_PARTIAL", "REAL_EXIT"}]
    # The simulation always books H50; a WHOLE trade closes 100% at +2R, so its R is not
    # comparable with the simulated H50 R and is left out of the sim/real delta.
    deltas = [float(r["net_R"]) - float(sim[r["signal_id"]]["R"]) for r in rows
              if r["signal_id"] in sim and sim[r["signal_id"]]["R"] and r.get("management", "H50") != "WHOLE"]
    daily = {}
    for r in rows:
        day = datetime.fromtimestamp(int(r["fill_ms"]) / 1000, timezone.utc).strftime("%Y-%m-%d")
        daily.setdefault(day, []).append(r)
    counts = {e: sum(r["event"] == e for r in events) for e in ["PARTIAL_CLOSE_FAIL", "STOP_MODIFY_FAIL", "CONNECTION_RESTORED", "NO_CONNECTION", "TARGET_CLOSE_REFUSED"]}
    counts["ORDER_REJECT"] = sum(r["event"] == "ORDER_REJECT" and r["event_id"].endswith("|RESPONSE") for r in events)
    skipped = [r for r in events if r["event"] == "SIGNAL_REJECTED" and r.get("detail", "").startswith("LOT_BELOW_ONE_STEP")]
    eligible = not d["test"] and m["mode"] == "DEMO_AUTO"
    return dict(version=m["version"], dataset_kind=m["dataset_kind"], mode=m["mode"], forward_start_ms=start,
                completed=len(rows), excluded=excluded, active=bool(d["state"]["active"]),
                completed_including_execution_issues=len(cash_rows),
                cash_net_money=sum(float(r["net_money"]) for r in cash_rows if r.get("net_money") and math.isfinite(float(r["net_money"]))),
                execution_issues=[dict(signal_id=r["signal_id"], side=r["side"], issue=r["execution_issue"], net_money=r.get("net_money"), net_R=r.get("net_R")) for r in execution_issues],
                all_execution_by_side={side: metrics([r for r in all_r_rows if side == "ALL" or r["side"] == side]) for side in ["ALL", "BUY", "SELL"]},
                cash_by_side={side: sum(float(r["net_money"]) for r in cash_rows if (side == "ALL" or r["side"] == side) and r.get("net_money") and math.isfinite(float(r["net_money"]))) for side in ["ALL", "BUY", "SELL"]},
                by_side={side: metrics([r for r in rows if side == "ALL" or r["side"] == side]) for side in ["ALL", "BUY", "SELL"]},
                management_by_side={side: {kind: sum(1 for r in cash_rows if (side == "ALL" or r["side"] == side) and r.get("management", "H50") == kind) for kind in ["H50", "WHOLE"]} for side in ["ALL", "BUY", "SELL"]},
                skipped_below_one_step=len(skipped),
                daily={day: {side: metrics([r for r in rs if side == "ALL" or r["side"] == side]) for side in ["ALL", "BUY", "SELL"]} for day, rs in sorted(daily.items())},
                mean_sim_real_delta=mean(deltas), sim_real_pairs=len(deltas),
                average_slippage_price=mean([float(e["slippage_price"]) for e in costs if e["slippage_price"]]),
                average_spread=mean([float(e["spread"]) for e in costs if e["spread"]]), errors=counts,
                checkpoints={str(n): eligible and len(rows) >= n for n in [25, 50, 100]},
                conclusion="TEST_DATA_ONLY" if d["test"] else "INSUFFICIENT_FORWARD_SAMPLE" if len(rows) < 100 else "REVIEW_ONLY_NO_AUTOMATIC_RETUNE")
