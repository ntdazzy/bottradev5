"""Read and validate one frozen forward cohort, including optional daily CSV files."""
import csv
from datetime import datetime, timezone
import io
import json
import math
import os
from pathlib import Path
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / "lab/wave3_forward_v2.json").read_text(encoding="utf8"))
COMMON = Path(os.environ["APPDATA"]) / "MetaQuotes/Terminal/Common/Files"
DEFAULT_ROOT = COMMON / CONFIG["folder"]
TABLES = {"signals": "signal_id", "baskets": "signal_id", "events": "event_id",
          "heartbeat": "record_id", "warnings": "record_id"}


def now_ms():
    return time.time_ns() // 1_000_000


def utc(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def number(value):
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError):
        return None


def integer(value, default=0):
    try:
        return int(value)
    except (ValueError, TypeError):
        return default


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def read_dataset(folder=DEFAULT_ROOT, allow_test=False):
    folder = Path(folder)
    metadata = read_json(folder / "metadata.json")
    if not allow_test and metadata.get("dataset_kind") != "FORWARD":
        raise ValueError("TEST/HISTORICAL dataset is not forward performance")
    if metadata.get("version") != CONFIG["version"] or not metadata.get("observe_only"):
        raise ValueError("Unknown version or observe-only is not true")
    start = integer(metadata.get("forward_start_ms"))
    if start <= 0:
        raise ValueError("Missing forward_start_ms")
    if not metadata.get("build_id") or not metadata.get("complete"):
        raise ValueError("Incomplete metadata")
    data = dict(folder=folder, metadata=metadata, issues=[], tables={}, state=None)
    try:
        data["state"] = read_json(folder / "state.json")
    except (OSError, ValueError) as exc:
        data["issues"].append(dict(level="ERROR", code="MISSING_OR_INVALID_STATE", detail=type(exc).__name__))
    for table, key in TABLES.items():
        rows, seen = [], set()
        paths = sorted(folder.rglob(table + "*.csv"))
        if not paths:
            data["issues"].append(dict(level="ERROR", code="MISSING_LOG", detail=table))
        for path in paths:
            previous_utc = 0
            try:
                text = path.read_text(encoding="utf-8-sig")
                if text and not text.endswith("\n"):
                    text = text.rsplit("\n", 1)[0] + "\n"
                    data["issues"].append(dict(level="WARNING", code="INCOMPLETE_TAIL", detail=str(path)))
                reader = csv.DictReader(io.StringIO(text), delimiter=";", strict=True)
                required = [key, "version", "build_id", "utc_epoch", "utc_text", "dataset_kind", "END"]
                if not reader.fieldnames or any(k not in reader.fieldnames for k in required):
                    raise ValueError("Missing required columns")
                for line, row in enumerate(reader, 2):
                    if None in row or any(v is None for v in row.values()) or row["END"] != "END":
                        raise ValueError(f"Malformed record at line {line}")
                    if row["version"] != metadata["version"] or row["build_id"] != metadata["build_id"] or row["dataset_kind"] != metadata["dataset_kind"]:
                        raise ValueError(f"Mixed build/dataset at line {line}")
                    ident = row[key]
                    if not ident or ident in seen:
                        data["issues"].append(dict(level="ERROR", code="DUPLICATE_ID", detail=table + ":" + ident))
                    seen.add(ident)
                    observed = integer(row["utc_epoch"])
                    if observed <= 0 or observed < previous_utc:
                        data["issues"].append(dict(level="ERROR", code="TIMESTAMP_REGRESSION", detail=f"{path.name}:{line}"))
                    previous_utc = observed
                    row["_file"] = str(path)
                    rows.append(row)
            except (OSError, ValueError, csv.Error) as exc:
                data["issues"].append(dict(level="ERROR", code="PARSE_ERROR", detail=f"{path.name}: {exc}"))
        # Preserve append order when several records share the same UTC second.
        data["tables"][table] = sorted(rows, key=lambda r: integer(r["utc_epoch"]))
    state = data["state"]
    if state:
        if state.get("version") != metadata["version"] or state.get("build_id") != metadata["build_id"]:
            data["issues"].append(dict(level="ERROR", code="STATE_BUILD_MISMATCH", detail="state.json"))
        if integer(state.get("start_ms")) != start:
            data["issues"].append(dict(level="ERROR", code="STATE_START_MISMATCH", detail="state.json"))
    quotes = folder / "quotes.bin"
    if not quotes.exists() or quotes.stat().st_size % 24:
        data["issues"].append(dict(level="ERROR", code="QUOTE_CACHE_INVALID", detail="quotes.bin"))
    elif state and integer(state.get("processed_quotes")) > quotes.stat().st_size // 24:
        data["issues"].append(dict(level="ERROR", code="QUOTE_CACHE_TRUNCATED", detail="state beyond raw quotes"))
    return data


def writable(folder):
    try:
        with tempfile.NamedTemporaryFile(prefix=".wave3-health-", dir=folder, delete=True) as f:
            f.write(b"probe\n")
            f.flush()
            os.fsync(f.fileno())
        return True
    except OSError:
        return False


def health(data, at_ms=None, probe=True):
    at_ms = now_ms() if at_ms is None else at_ms
    issues = list(data["issues"])
    rows = data["tables"]["heartbeat"]
    latest = rows[-1] if rows else None
    result = dict(checked_utc=utc(at_ms), heartbeat_fresh=False, last_tick_age_seconds=None,
                  last_m5_age_seconds=None, active_basket=False, log_writable=writable(data["folder"]) if probe else True,
                  connected=None, market_open=None, issues=issues)
    if not result["log_writable"]:
        issues.append(dict(level="ERROR", code="LOG_NOT_WRITABLE", detail=str(data["folder"])))
    if latest:
        age = (at_ms - integer(latest["utc_epoch"])) / 1000
        result["heartbeat_fresh"] = 0 <= age <= CONFIG["heartbeat_stale_seconds"]
        result["last_tick_age_seconds"] = (at_ms - integer(latest["last_tick_ms"])) / 1000 if integer(latest["last_tick_ms"]) else None
        result["last_m5_age_seconds"] = (at_ms - integer(latest["last_m5_close_ms"])) / 1000 if integer(latest["last_m5_close_ms"]) else None
        result["active_basket"] = latest["active_basket"] == "1"
        result["connected"] = latest["connected"] == "1"
        result["market_open"] = integer(latest["market_open"], -1)
        result["terminal_trade_allowed"] = latest.get("terminal_trade_allowed") == "1"
        if data["metadata"]["dataset_kind"] == "FORWARD" and latest.get("terminal_trade_allowed") != "0":
            issues.append(dict(level="ERROR", code="AUTOTRADING_ENABLED_OR_UNKNOWN", detail="observer has no order path; terminal button must be off"))
        if latest["alive"] != "1":
            issues.append(dict(level="ERROR", code="EA_STOPPED", detail="last heartbeat marks shutdown"))
        if latest["log_write_ok"] != "1" or latest["state_write_ok"] != "1":
            issues.append(dict(level="ERROR", code="EA_WRITE_FAILED", detail=latest["session_status"]))
        if latest["session_status"] not in ["OBSERVING", "WAITING_NEW_QUOTE", "WAITING_TICK_HISTORY", "WAITING_BAR_HISTORY", "WAITING_STATE_WRITE", "NO_PRICE"]:
            issues.append(dict(level="ERROR", code="OBSERVER_HALTED", detail=latest["session_status"]))
        if not result["connected"]:
            issues.append(dict(level="WARNING", code="DISCONNECTED", detail="terminal connection is down"))
        if result["market_open"] == 1:
            if result["last_tick_age_seconds"] is None or result["last_tick_age_seconds"] > CONFIG["tick_stale_seconds_when_open"]:
                issues.append(dict(level="WARNING", code="STALE_TICK", detail="broker session open"))
            if result["last_m5_age_seconds"] is None or result["last_m5_age_seconds"] > CONFIG["m5_stale_seconds_when_open"]:
                issues.append(dict(level="WARNING", code="STALE_M5", detail="broker session open"))
        elif result["market_open"] < 0:
            issues.append(dict(level="WARNING", code="SESSION_UNKNOWN", detail="do not infer a market closure"))
    if not result["heartbeat_fresh"]:
        issues.append(dict(level="ERROR", code="HEARTBEAT_STALE", detail="no fresh heartbeat"))
    warning_rows = data["tables"]["warnings"]
    result["data_gap_records"] = sum(r["event"] in ["MISSING_TICK", "PROCESS_GAP", "RESTART_GAP", "DISCONNECT", "DISCONNECTED_AT_START", "STALE_TICK", "STALE_M5"] for r in warning_rows)
    for row in warning_rows:
        if row["severity"] == "ERROR":
            issues.append(dict(level="ERROR", code=row["event"], detail=row["detail"]))
        elif at_ms - integer(row["utc_epoch"]) <= CONFIG["heartbeat_stale_seconds"]:
            resolved_connection = row["event"] in ["DISCONNECT", "DISCONNECTED_AT_START"] and result["connected"] is True
            resolved_tick = row["event"] == "STALE_TICK" and (result["market_open"] == 0 or
                result["last_tick_age_seconds"] is not None and result["last_tick_age_seconds"] <= CONFIG["tick_stale_seconds_when_open"])
            resolved_m5 = row["event"] == "STALE_M5" and (result["market_open"] == 0 or
                result["last_m5_age_seconds"] is not None and result["last_m5_age_seconds"] <= CONFIG["m5_stale_seconds_when_open"])
            if resolved_connection or resolved_tick or resolved_m5:
                continue
            issues.append(dict(level="WARNING", code=row["event"], detail=row["detail"]))
    result["status"] = "ERROR" if any(x["level"] == "ERROR" for x in issues) else "WARNING" if issues else "OK"
    result["duplicate_ids"] = sum(x["code"] == "DUPLICATE_ID" for x in issues)
    result["timestamp_regressions"] = sum(x["code"] in ["TIMESTAMP_REGRESSION", "CLOCK_REGRESSION"] for x in issues)
    result["missing_state"] = data["state"] is None
    result["parse_errors"] = sum(x["code"] == "PARSE_ERROR" for x in issues)
    return result


def trading_days(folder, start):
    import numpy as np
    path = Path(folder) / "quotes.bin"
    if not path.exists() or path.stat().st_size == 0:
        return 0
    if path.stat().st_size % 24:
        return None
    quotes = np.memmap(path, dtype=[("t", "<i8"), ("bid", "<f8"), ("ask", "<f8")], mode="r")
    valid = (quotes["t"] >= start) & (quotes["bid"] > 0) & (quotes["ask"] >= quotes["bid"])
    return int(len(np.unique(quotes["t"][valid] // 86400000)))


def metrics(rows):
    values = [float(r["R"]) for r in sorted(rows, key=lambda r: (integer(r["exit_ms"]), r["signal_id"]))]
    equity = peak = dd = 0.0
    for value in values:
        equity += value
        peak = max(peak, equity)
        dd = max(dd, peak - equity)
    return dict(N=len(values), mean_R=equity / len(values) if values else None,
                total_R=equity if values else None, DD=dd if values else None,
                stop_count=sum(r["status"] in ["STOP", "GAP_STOP"] and integer(r["hit2_ms"], -1) < 0 for r in rows),
                hit1_count=sum(integer(r["hit1_ms"], -1) >= 0 for r in rows),
                hit2_count=sum(integer(r["hit2_ms"], -1) >= 0 for r in rows),
                runner_contribution=sum(float(r["R"]) - float(r["realized"]) for r in rows if integer(r["hit2_ms"], -1) >= 0),
                timeout_contribution=sum(float(r["R"]) - float(r["realized"]) for r in rows if r["status"].startswith("TIMEOUT")))


def summarize(data, at_ms=None):
    at_ms = now_ms() if at_ms is None else at_ms
    start = integer(data["metadata"]["forward_start_ms"])
    all_signals = data["tables"]["signals"]
    signals = [r for r in all_signals if integer(r["known_time"]) * 1000 > start and integer(r["entry_ms"]) >= start]
    by_id = {r["signal_id"]: r for r in signals}
    selected = {r["signal_id"] for r in signals if r["selected"] == "1"}
    closed = [r for r in data["tables"]["baskets"] if r["signal_id"] in selected and integer(r["entry_ms"]) >= start]
    error_times = [integer(r["utc_epoch"]) for r in data["tables"]["warnings"] if r["data_status"] == "DATA_UNCERTAIN"]
    valid = [r for r in closed if number(r["R"]) is not None and r["status"] not in ["AMBIGUOUS", "MISSING_TICK", "OUTCOME_INCOMPLETE"]
             and r["data_status"] != "DATA_UNCERTAIN"
             and not any(integer(r["entry_ms"]) <= t <= integer(r["exit_ms"]) for t in error_times)]
    # Any structural parse/identity error blocks conclusions, including the 100-trade checkpoint.
    if any(x["level"] == "ERROR" for x in data["issues"]):
        valid = []
    p = (data["state"] or {}).get("basket", {})
    result = dict(version=data["metadata"]["version"], build_id=data["metadata"]["build_id"],
                  dataset_kind=data["metadata"]["dataset_kind"], forward_start_utc=data["metadata"]["forward_start_utc"],
                  elapsed_days=max(0, at_ms - start) / 86400000, valid_trading_days=trading_days(data["folder"], start),
                  raw_signals=len(signals), m4_pass=sum(r["family_b"] == "1" and all(r[k] == "1" for k in ["rsi_pass", "ema_pass", "bb_pass", "width_pass"]) for r in signals),
                  selected_baskets=len(selected), completed_baskets=len(closed), performance_baskets=len(valid),
                  active_baskets=int(bool(p.get("active")) and p.get("signal_id") in selected),
                  historical_excluded=len(all_signals) - len(signals), uncertain_or_incomplete_excluded=len(closed) - len(valid),
                  recovered_signals=sum(r["data_status"] == "RECOVERED" for r in signals),
                  performance={side: metrics([r for r in valid if side == "ALL" or r["side"] == side]) for side in ["ALL", "BUY", "SELL"]},
                  tags={})
    buy = [r for r in valid if r["side"] == "BUY"]
    for name, tag, status, good in [("B2", "b2", "pullback_status", "NORMAL"), ("V2", "v2", "volume_status", "PRESENT")]:
        result["tags"][name] = metrics([r for r in buy if by_id[r["signal_id"]][status] == good and by_id[r["signal_id"]][tag] == "1"])
        result["tags"]["non-" + name] = metrics([r for r in buy if by_id[r["signal_id"]][status] == good and by_id[r["signal_id"]][tag] == "0"])
        result["tags"][name + "-INVALID/MISSING"] = metrics([r for r in buy if by_id[r["signal_id"]][status] != good])
    result["checkpoints"] = {str(n): len(valid) >= n for n in CONFIG["checkpoints"]}
    result["conclusion"] = "INSUFFICIENT_FORWARD_SAMPLE" if len(valid) < 100 else "READY_FOR_REVIEW_NOT_AUTOMATIC_STRATEGY_CHANGE"
    if result["dataset_kind"] != "FORWARD":
        result["checkpoints"] = {str(n): False for n in CONFIG["checkpoints"]}
        result["conclusion"] = "TEST_DATA_ONLY_NOT_FORWARD"
    return result
