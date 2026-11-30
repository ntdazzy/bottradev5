"""Data-integrity and small-sample protections for the forward tools."""
import csv
import json
from pathlib import Path
import struct
import tempfile
import unittest
import wave3_forward_logs as F

T = 1791000000000
META = dict(version=F.CONFIG["version"], build_id="test-build", dataset_kind="FORWARD",
            forward_start_ms=T, forward_start_utc=F.utc(T), observe_only=True, complete=True)


def record(key, ident, **extra):
    return dict(schema="test", symbol="XAUUSDm", **{key: ident}, utc_epoch=str(T + 1000),
                utc_text=F.utc(T + 1000), version=META["version"], build_id=META["build_id"],
                dataset_kind="FORWARD", data_status="LIVE", END="END", **extra)


def signal(ident, side="BUY", offset=1000, b2="0", v2="0", status="NORMAL"):
    return record("signal_id", ident, side=side, known_time=str((T + offset) // 1000),
                  entry_ms=str(T + offset), canonical="1", family_b="1", rsi_pass="1", ema_pass="1", bb_pass="1", width_pass="1",
                  selected="1", b2=b2, v2=v2, pullback_status=status, volume_status="PRESENT")


def basket(ident, side, value, offset, status="STOP", hit2=False):
    return record("signal_id", ident, side=side, entry_ms=str(T + offset), exit_ms=str(T + offset + 500),
                  R=str(value), realized="1.4" if hit2 else "0", hit1_ms=str(T + offset + 100) if value > 0 else "-1",
                  hit2_ms=str(T + offset + 200) if hit2 else "-1", status=status)


def heartbeat(alive="1", opened="0"):
    return record("record_id", "hb", alive=alive, last_tick_ms=str(T - 86400000),
                  last_m1_close_ms=str(T - 86400000), last_m5_close_ms=str(T - 86400000), active_basket="0",
                  log_write_ok="1", state_write_ok="1", connected="1", market_open=opened, session_status="WAITING_NEW_QUOTE", terminal_trade_allowed="0")


def fixture(folder, signals=None, baskets=None):
    (folder / "metadata.json").write_text(json.dumps(META))
    state = dict(version=META["version"], build_id=META["build_id"], start_ms=T, processed_quotes=1, basket=dict(active=False))
    (folder / "state.json").write_text(json.dumps(state))
    (folder / "quotes.bin").write_bytes(struct.pack("<qdd", T + 1000, 4400., 4400.2))
    tables = dict(signals=signals or [signal("a")], baskets=baskets or [],
                  events=[record("event_id", "start", event="STARTUP")], heartbeat=[heartbeat()], warnings=[])
    for table, rows in tables.items():
        fields = list(rows[0]) if rows else list(record(F.TABLES[table], "dummy"))
        with (folder / (table + ".csv")).open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields, delimiter=";")
            w.writeheader()
            w.writerows(rows)


class ForwardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        fixture(self.root)

    def tearDown(self):
        self.temp.cleanup()

    def test_market_closed_is_not_missing_tick(self):
        data = F.read_dataset(self.root)
        self.assertEqual(F.health(data, T + 2000, probe=False)["status"], "OK")

    def test_market_open_old_tick_warns(self):
        data = F.read_dataset(self.root)
        data["tables"]["heartbeat"][0]["market_open"] = "1"
        h = F.health(data, T + 2000, probe=False)
        self.assertEqual(h["status"], "WARNING")
        self.assertIn("STALE_TICK", [x["code"] for x in h["issues"]])

    def test_terminal_autotrading_must_actually_be_off(self):
        data = F.read_dataset(self.root)
        data["tables"]["heartbeat"][0]["terminal_trade_allowed"] = "1"
        self.assertIn("AUTOTRADING_ENABLED_OR_UNKNOWN", [x["code"] for x in F.health(data, T + 2000, probe=False)["issues"]])

    def test_no_heartbeat_is_error(self):
        data = F.read_dataset(self.root)
        data["tables"]["heartbeat"] = []
        self.assertEqual(F.health(data, T + 2000, probe=False)["status"], "ERROR")

    def test_reconnect_clears_current_warning_without_erasing_history(self):
        data = F.read_dataset(self.root)
        data["tables"]["warnings"] = [record("record_id", "disconnect", event="DISCONNECT", severity="WARNING", detail="lost connection")]
        result = F.health(data, T + 2000, probe=False)
        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["data_gap_records"], 1)

    def test_shutdown_with_fresh_heartbeat_is_error(self):
        data = F.read_dataset(self.root)
        data["tables"]["heartbeat"][0]["alive"] = "0"
        self.assertIn("EA_STOPPED", [x["code"] for x in F.health(data, T + 2000, probe=False)["issues"]])

    def test_duplicate_detected(self):
        path = self.root / "signals.csv"
        text = path.read_text()
        path.write_text(text + text.splitlines()[-1] + "\n")
        self.assertIn("DUPLICATE_ID", [x["code"] for x in F.read_dataset(self.root)["issues"]])

    def test_mixed_build_detected(self):
        path = self.root / "signals.csv"
        path.write_text(path.read_text().replace("test-build", "other-build"))
        self.assertIn("PARSE_ERROR", [x["code"] for x in F.read_dataset(self.root)["issues"]])

    def test_missing_state_detected(self):
        (self.root / "state.json").unlink()
        self.assertIn("MISSING_OR_INVALID_STATE", [x["code"] for x in F.read_dataset(self.root)["issues"]])

    def test_truncated_quote_detected(self):
        (self.root / "quotes.bin").write_bytes(b"broken")
        self.assertIn("QUOTE_CACHE_INVALID", [x["code"] for x in F.read_dataset(self.root)["issues"]])

    def test_clock_regression_detected(self):
        path = self.root / "signals.csv"
        row = path.read_text().splitlines()[-1].replace(";a;", ";b;").replace(str(T + 1000), str(T - 1000))
        with path.open("a") as f:
            f.write(row + "\n")
        self.assertIn("TIMESTAMP_REGRESSION", [x["code"] for x in F.read_dataset(self.root)["issues"]])

    def test_unfinished_last_line_is_reported(self):
        with (self.root / "signals.csv").open("a") as f:
            f.write("partially;written")
        self.assertIn("INCOMPLETE_TAIL", [x["code"] for x in F.read_dataset(self.root)["issues"]])

    def test_test_dataset_never_silently_counts(self):
        meta = dict(META, dataset_kind="TEST")
        (self.root / "metadata.json").write_text(json.dumps(meta))
        with self.assertRaises(ValueError):
            F.read_dataset(self.root)

    def test_test_metrics_cannot_reach_forward_checkpoints(self):
        data = F.read_dataset(self.root)
        data["metadata"]["dataset_kind"] = "TEST"
        data["tables"]["signals"] = [signal(str(i), offset=1000 + i * 1000) for i in range(100)]
        data["tables"]["baskets"] = [basket(str(i), "BUY", 1., 1000 + i * 1000) for i in range(100)]
        result = F.summarize(data, T + 1000000)
        self.assertEqual(result["conclusion"], "TEST_DATA_ONLY_NOT_FORWARD")
        self.assertFalse(any(result["checkpoints"].values()))

    def test_zero_sample_is_unknown_not_zero_expectancy(self):
        data = F.read_dataset(self.root)
        summary = F.summarize(data, T + 2000)
        self.assertIsNone(summary["performance"]["ALL"]["mean_R"])
        self.assertFalse(summary["checkpoints"]["25"])

    def test_performance_and_tags_are_separate(self):
        rows = [signal("a", b2="1"), signal("b", offset=2000, v2="1"), signal("c", side="SELL", offset=3000)]
        outcomes = [basket("a", "BUY", 2., 1000, "RUNNER_EXIT", True),
                    basket("b", "BUY", -1., 2000), basket("c", "SELL", .5, 3000, "TIMEOUT")]
        fixture(self.root, rows, outcomes)
        result = F.summarize(F.read_dataset(self.root), T + 10000)
        self.assertAlmostEqual(result["performance"]["ALL"]["mean_R"], .5)
        self.assertAlmostEqual(result["performance"]["ALL"]["DD"], 1.)
        self.assertEqual(result["performance"]["BUY"]["N"], 2)
        self.assertEqual(result["performance"]["SELL"]["N"], 1)
        self.assertAlmostEqual(result["performance"]["ALL"]["runner_contribution"], .6)
        self.assertAlmostEqual(result["performance"]["ALL"]["timeout_contribution"], .5)
        self.assertEqual(result["tags"]["B2"]["mean_R"], 2.)
        self.assertEqual(result["tags"]["V2"]["mean_R"], -1.)

    def test_historical_and_incomplete_excluded(self):
        rows = [signal("old", offset=-1000), signal("unknown", offset=1000)]
        outcomes = [basket("old", "BUY", 10., -1000), basket("unknown", "BUY", 5., 1000, "OUTCOME_INCOMPLETE")]
        fixture(self.root, rows, outcomes)
        result = F.summarize(F.read_dataset(self.root), T + 10000)
        self.assertEqual(result["historical_excluded"], 1)
        self.assertEqual(result["performance_baskets"], 0)

    def test_uncertain_outcome_excluded(self):
        fixture(self.root, [signal("a")], [basket("a", "BUY", 2., 1000)])
        data = F.read_dataset(self.root)
        data["tables"]["baskets"][0]["data_status"] = "DATA_UNCERTAIN"
        self.assertEqual(F.summarize(data, T + 10000)["performance_baskets"], 0)

    def test_25_and_50_do_not_trigger_strategy_evaluation(self):
        self.assertEqual(F.CONFIG["checkpoints"], [25, 50, 100])
        for count in [25, 50, 99, 100]:
            data = F.read_dataset(self.root)
            data["tables"]["signals"] = [signal(str(i), offset=1000 + i * 1000) for i in range(count)]
            data["tables"]["baskets"] = [basket(str(i), "BUY", 1., 1000 + i * 1000) for i in range(count)]
            result = F.summarize(data, T + 1000000)
            self.assertEqual(result["conclusion"].startswith("READY_FOR_REVIEW"), count == 100)


if __name__ == "__main__":
    unittest.main(verbosity=2)
