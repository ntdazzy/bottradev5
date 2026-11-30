"""Rebuild post-start signal fields using frozen Python formulas and captured quotes."""
import argparse
import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
from wave3_forward_logs import DEFAULT_ROOT, ROOT, COMMON, read_dataset
import wave3_clean_signals as S


def load_module(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(folder, out, allow_test=False):
    data = read_dataset(folder, allow_test)
    if any(x["level"] == "ERROR" for x in data["issues"]):
        raise ValueError("Fix forward log integrity errors before parity")
    meta = data["metadata"]
    actual = [r for r in data["tables"]["signals"] if r["canonical"] == "1" and int(r["known_time"]) * 1000 > meta["forward_start_ms"]]
    out.mkdir(parents=True, exist_ok=True)
    if not actual:
        result = dict(status="WAITING_FIRST_SIGNAL", checked=0, mismatched=0)
        (out / "summary.json").write_text(json.dumps(result, indent=2), encoding="utf8")
        return result
    completed_minute = int(data["state"]["last_raw_ms"]) // 60000 * 60000
    if all(int(r["entry_ms"]) >= completed_minute for r in actual):
        result = dict(status="WAITING_NEXT_CLOSED_M1", checked=0, waiting_next_closed_M1=len(actual))
        (out / "summary.json").write_text(json.dumps(result, indent=2), encoding="utf8")
        return result
    prepare = load_module("forward_reference_export", "prepare-wave3-observer.py")
    compare = load_module("forward_reference_compare", "compare-wave3-mql5-python.py")
    prepare.check_reference()
    seed = COMMON / meta["seed_path"]
    assert prepare.D.sha(seed) == meta["seed_sha256"], "Seed changed"
    arrays = [np.fromfile(seed, dtype=prepare.BAR_DTYPE)]
    new_bars = folder / "bars_m1.bin"
    if new_bars.exists() and new_bars.stat().st_size:
        arrays.append(np.fromfile(new_bars, dtype=prepare.BAR_DTYPE))
    source = np.concatenate(arrays)
    assert np.all(np.diff(source["t"]) > 0), "M1 timestamps not increasing"
    state = data["state"]
    cutoff = int(state["last_raw_ms"])
    source = source[(source["t"] + 60) * 1000 <= cutoff]
    bars = [(int(b["t"]), float(b["o"]), float(b["h"]), float(b["l"]), float(b["c"]), float(b["spread"])) for b in source]
    times = [b[0] for b in bars]
    m5 = [b for b in S.resample(bars, 300) if (b[0] + 300) * 1000 <= cutoff]
    signals, _ = S.build_signals(bars, m5)
    expected = prepare.signal_rows(bars, times, m5, signals, source["volume"], set())
    raw = np.memmap(folder / "quotes.bin", dtype=prepare.D.DTYPE, mode="r")
    raw = raw[:int(state["processed_quotes"])]
    limit = (source["t"][-1] + 60) * 1000
    eligible = {r["signal_id"]: r for r in actual if int(r["entry_ms"]) < limit}
    expected = [r for r in expected if int(r["known_time"]) * 1000 > meta["forward_start_ms"] and int(r["entry_ms"]) < limit]
    excluded_fields = {"selected", "reason", "decision_ms"}
    for row in expected:
        j = int(np.searchsorted(raw["t"], int(row["known_time"]) * 1000))
        assert j < len(raw), "Missing quote after confirmation"
        q = raw[j]
        direction = 1 if row["side"] == "BUY" else -1
        entry = float(q["ask"] if direction > 0 else q["bid"])
        row.update(entry_ms=int(q["t"]), entry=entry, risk=direction * (entry - row["sl"]),
                   bid=float(q["bid"]), ask=float(q["ask"]), spread=float(q["ask"] - q["bid"]))
        for key in excluded_fields:
            row.pop(key, None)
    evidence = out / ("check-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    evidence.mkdir()
    prepare.D.write(evidence / "python_signals.csv", expected)
    reference = compare.read(evidence / "python_signals.csv")
    result = compare.compare(reference, list(eligible.values()), ["signal_id"])
    differences = result.pop("field_differences")
    prepare.D.write(evidence / "differences.csv", differences)
    result["status"] = "PASS" if result["mismatched"] == 0 and not result["missing_mql5"] and not result["missing_python"] and not result["duplicates"] else "FAIL"
    result["waiting_next_closed_M1"] = len(actual) - len(eligible)
    if not eligible and not expected:
        result["status"] = "WAITING_NEXT_CLOSED_M1"
    result["evidence"] = str(evidence)
    result["scope"] = "Signal fields only; selection/outcome not used to build features. Quote time independently selected from captured raw quotes."
    (out / "summary.json").write_text(json.dumps(result, indent=2), encoding="utf8")
    (evidence / "summary.json").write_text(json.dumps(result, indent=2), encoding="utf8")
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--out", type=Path, default=ROOT / "local/wave3-forward-51/parity-latest")
    parser.add_argument("--allow-test", action="store_true")
    args = parser.parse_args()
    result = run(args.root, args.out, args.allow_test)
    print(json.dumps(result, indent=2))
    if result["status"] == "FAIL":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
