"""Tests for wave3_demo_monitor_cent10 (CENT10). The H50 cases are kept; WHOLE/target/quote cases are new.

Run: python -B -X utf8 scripts/test-wave3-demo-monitor-cent10.py
No process is started; the only files read outside a temp folder are finished tester
datasets in Common\\Files\\Wave3\\demo_tests (skipped when absent).
"""
import ctypes
import hashlib
import json
import os
import tempfile
import threading
import time
import unittest
from ctypes import wintypes
from pathlib import Path
from unittest import mock

import wave3_demo_monitor as h50_monitor
import wave3_demo_monitor_cent10 as cent10_monitor
from wave3_demo_monitor_cent10 import VERSION, health, load, metrics, summarize

TESTS = Path(os.environ.get("APPDATA", "")) / "MetaQuotes/Terminal/Common/Files/Wave3/demo_tests"


def fixture():
    h = dict(complete=True, version="v", account_key="unit", utc_ms=100000, alive=1, account_demo=1,
             connected=1, runtime_healthy=1, state_healthy=1, log_healthy=1, synchronized=1, last_reconcile_ms=100000,
             blocked=0, xau_positions=0, xau_orders=0, demo_auto_enabled=1, active=0, broker_exists=0, market_open=0, quote_ms=0)
    m = dict(version="v", dataset_kind="FORWARD_DEMO", account_key="unit", mode="DEMO_AUTO", enabled_utc_ms=1000,
             forward_start_ms=1000, min_total_volume=0.01)
    return dict(meta=m, heartbeat=h, events=[], baskets=[], sim=[], state={"active": 0}, test=False)


def whole(side=1):
    d = fixture()
    d["heartbeat"].update(active=1, broker_exists=1, xau_positions=1, position_id=7, broker_id=7, broker_sl=95, state_sl=95,
                          partial_done=0, broker_volume=.01, runner_volume=0, initial_volume=.01, management="WHOLE",
                          hit2_ms=-1, target_attempts=0, pending=0, management_issue="")
    d["state"].update(active=1, whole=1, side=side, hit2_ms=-1, target_attempts=0, partial_attempts=0, stop_attempts=0, desired_sl=95)
    return d


class H50PathTest(unittest.TestCase):
    """Same expectations as the H50 monitor tests: the split path is unchanged."""
    def test_closed_market_healthy(self):
        self.assertEqual(health(fixture(), 100001)["status"], "OK")
    def test_history_wait_not_reported_as_ready(self):
        d = fixture(); d["heartbeat"]["data_status"] = "WAITING_HISTORY"
        self.assertIn("HISTORY_OR_RUNTIME_NOT_READY", health(d, 100001)["issues"])
    def test_real_account(self):
        d = fixture(); d["heartbeat"]["account_demo"] = 0
        self.assertIn("ACCOUNT_NOT_DEMO", health(d, 100001)["issues"])
    def test_disabled_not_ok(self):
        d = fixture(); d["heartbeat"]["demo_auto_enabled"] = 0
        self.assertIn("DEMO_AUTO_NOT_ENABLED", health(d, 100001)["issues"])
    def test_stale_reconciliation(self):
        d = fixture(); d["heartbeat"]["last_reconcile_ms"] = 0
        self.assertIn("RECONCILIATION_STALE", health(d, 100001)["issues"])
    def test_unknown_position(self):
        d = fixture(); d["heartbeat"]["broker_exists"] = 1; d["heartbeat"]["xau_positions"] = 1
        self.assertIn("UNTRACKED_POSITION", health(d, 100001)["issues"])
    def test_stale_heartbeat(self):
        self.assertIn("HEARTBEAT_STALE", health(fixture(), 200000)["issues"])
    def test_runner_stop_and_volume(self):
        d = fixture(); h = d["heartbeat"]
        h.update(active=1, broker_exists=1, position_id=7, broker_id=7, broker_sl=0, state_sl=95, partial_done=1, broker_volume=.04, runner_volume=.03)
        issues = health(d, 100001)["issues"]
        self.assertIn("STOP_MISMATCH", issues); self.assertIn("PARTIAL_VOLUME_MISMATCH", issues)
    def opened(self):
        d = fixture()
        d["heartbeat"].update(active=1, broker_exists=1, xau_positions=1, position_id=7, broker_id=7,
                              broker_sl=95, state_sl=95, partial_done=0, broker_volume=.30, runner_volume=.15, pending=0)
        d["state"].update(active=1, side=1, hit2_ms=95000, partial_attempts=0, stop_attempts=0, desired_sl=95)
        return d
    def test_partial_retry_failure_survives_event_age(self):
        d = self.opened(); d["state"]["partial_attempts"] = 3
        d["events"] = [dict(event="PARTIAL_CLOSE_FAIL", utc_ms="1000")]
        self.assertIn("PARTIAL_RETRY_LIMIT", health(d, 100001)["issues"])
    def test_stop_retry_failure_buy_and_sell(self):
        for side, desired in [(1, 105), (-1, 85)]:
            d = self.opened(); d["heartbeat"].update(partial_done=1, broker_volume=.15)
            d["state"].update(side=side, desired_sl=desired, stop_attempts=3)
            self.assertIn("STOP_RETRY_LIMIT", health(d, 100001)["issues"])
    def test_successful_partial_clears_failure(self):
        d = self.opened(); d["state"]["partial_attempts"] = 3
        d["heartbeat"].update(partial_done=1, broker_volume=.15)
        self.assertEqual(health(d, 100001)["status"], "OK")
    def test_confirmed_stop_clears_failure(self):
        d = self.opened(); d["state"].update(desired_sl=105, stop_attempts=3)
        d["heartbeat"].update(partial_done=1, broker_volume=.15, broker_sl=105, state_sl=105)
        self.assertEqual(health(d, 100001)["status"], "OK")
    def test_h50_position_reports_management(self):
        r = health(self.opened(), 100001)
        self.assertEqual((r["status"], r["management"], r["target_attempts"]), ("OK", "H50", None))


class WholePathTest(unittest.TestCase):
    def test_whole_position_healthy_buy_and_sell(self):
        for side in (1, -1):
            r = health(whole(side), 100001)
            self.assertEqual((r["status"], r["management"], r["target_attempts"]), ("OK", "WHOLE", 0), side)
    def test_whole_broker_volume_must_equal_initial(self):
        d = whole(); d["heartbeat"]["broker_volume"] = .02
        self.assertIn("WHOLE_VOLUME_MISMATCH", health(d, 100001)["issues"])
    def test_whole_initial_volume_must_be_one_step(self):
        d = whole(); d["heartbeat"].update(broker_volume=.02, initial_volume=.02)
        self.assertIn("WHOLE_VOLUME_MISMATCH", health(d, 100001)["issues"])
    def test_whole_without_known_step_is_not_ok(self):
        d = whole(); del d["meta"]["min_total_volume"]
        self.assertIn("WHOLE_VOLUME_MISMATCH", health(d, 100001)["issues"])
    def test_whole_runner_flagged(self):
        d = whole(); d["heartbeat"]["runner_volume"] = .01
        self.assertIn("WHOLE_RUNNER_PRESENT", health(d, 100001)["issues"])
    def test_whole_partial_flagged(self):
        d = whole(); d["heartbeat"]["partial_done"] = 1
        self.assertIn("WHOLE_PARTIAL_DONE", health(d, 100001)["issues"])
    def test_management_mode_must_match_state(self):
        d = whole(); d["state"]["whole"] = 0
        self.assertIn("MANAGEMENT_MISMATCH", health(d, 100001)["issues"])
    def test_target_retry_limit_surfaced_buy_and_sell(self):
        for side in (1, -1):
            d = whole(side); d["heartbeat"].update(hit2_ms=95000, target_attempts=3)
            self.assertIn("TARGET_RETRY_LIMIT", health(d, 100001)["issues"], side)
    def test_target_retry_limit_from_ea_issue(self):
        d = whole(); d["heartbeat"]["management_issue"] = "TARGET_RETRY_LIMIT"
        self.assertIn("TARGET_RETRY_LIMIT", health(d, 100001)["issues"])
    def test_target_close_in_flight_is_not_a_limit(self):
        d = whole(); d["heartbeat"].update(hit2_ms=95000, target_attempts=3, pending=4)
        self.assertEqual(health(d, 100001)["status"], "OK")
    def test_target_retry_below_limit_is_ok(self):
        d = whole(); d["heartbeat"].update(hit2_ms=95000, target_attempts=2)
        self.assertEqual(health(d, 100001)["status"], "OK")
    def test_whole_never_raises_partial_limit(self):
        d = whole(); d["heartbeat"].update(hit2_ms=95000, partial_attempts=3)
        self.assertNotIn("PARTIAL_RETRY_LIMIT", health(d, 100001)["issues"])


class QuoteClockTest(unittest.TestCase):
    def quote(self, offset):
        d = fixture(); d["heartbeat"].update(market_open=1, quote_ms=100001 - offset)
        return health(d, 100001)["issues"]
    def test_quote_ahead_of_pc_clock_tolerated(self):
        for ahead in (1, 508, 3000, 5000):
            self.assertNotIn("STALE_QUOTE", self.quote(-ahead), ahead)
    def test_quote_far_ahead_is_flagged(self):
        self.assertIn("STALE_QUOTE", self.quote(-5001))
    def test_old_quote_is_flagged(self):
        self.assertNotIn("STALE_QUOTE", self.quote(120000))
        self.assertIn("STALE_QUOTE", self.quote(120001))
    def test_h50_monitor_had_the_false_positive(self):
        d = fixture(); d["heartbeat"].update(market_open=1, quote_ms=100509)
        self.assertIn("STALE_QUOTE", h50_monitor.health(d, 100001)["issues"])
        self.assertNotIn("STALE_QUOTE", health(d, 100001)["issues"])


class SummaryTest(unittest.TestCase):
    def test_no_sample_not_zero_expectancy(self):
        r = summarize(fixture())
        self.assertIsNone(r["by_side"]["BUY"]["mean_R"])
        self.assertIsNone(r["by_side"]["SELL"]["DD"])
    def test_test_data_never_meets_milestone(self):
        d = fixture(); d["test"] = True
        self.assertEqual(summarize(d)["conclusion"], "TEST_DATA_ONLY")
        self.assertFalse(any(summarize(d)["checkpoints"].values()))
    def test_drawdown_includes_first_loss(self):
        rows = [dict(signal_id=str(i), exit_ms=str(i), net_R=str(r)) for i, r in enumerate([-1, 2, -3, 1])]
        self.assertEqual(metrics(rows)["DD"], 3)
    def test_order_reject_count_not_doubled(self):
        d = fixture(); d["events"] = [dict(event="ORDER_REJECT", event_id="s|A1|RESPONSE"), dict(event="ORDER_REJECT", event_id="s|A1|FAIL")]
        self.assertEqual(summarize(d)["errors"]["ORDER_REJECT"], 1)
    def trade(self, signal, side, management, net_R, sim_R):
        return ([dict(event="REAL_ENTRY", signal_id=signal, slippage_price="", spread=""),
                 dict(event="REAL_EXIT", signal_id=signal, slippage_price="", spread="")],
                dict(signal_id=signal, side=side, fill_ms="2000", exit_ms="3000", net_R=net_R, net_money="10", management=management),
                dict(signal_id=signal, R=sim_R))
    def test_whole_and_h50_counted_per_side_whole_not_in_sim_delta(self):
        d = fixture()
        for args in [("w", "BUY", "WHOLE", "2.0", "1.4"), ("h", "SELL", "H50", "1.5", "1.4")]:
            ev, basket, sim = self.trade(*args)
            d["events"] += ev; d["baskets"].append(basket); d["sim"].append(sim)
        r = summarize(d)
        self.assertEqual(r["management_by_side"]["BUY"], {"H50": 0, "WHOLE": 1})
        self.assertEqual(r["management_by_side"]["SELL"], {"H50": 1, "WHOLE": 0})
        self.assertEqual(r["sim_real_pairs"], 1)
        self.assertAlmostEqual(r["mean_sim_real_delta"], .1)
        self.assertEqual(r["by_side"]["BUY"]["total_R"], 2.0)
    def test_skip_below_one_step_counted(self):
        d = fixture(); d["events"] = [dict(event="SIGNAL_REJECTED", detail="LOT_BELOW_ONE_STEP raw_units=0"),
                                      dict(event="SIGNAL_REJECTED", detail="ACTIVE_BASKET")]
        self.assertEqual(summarize(d)["skipped_below_one_step"], 1)
    def test_execution_failure_is_separate_but_cash_is_not_lost(self):
        d = fixture(); d["events"] = [dict(event="REAL_ENTRY", signal_id="bad", slippage_price="", spread=""), dict(event="REAL_EXIT", signal_id="bad", slippage_price="", spread="")]
        d["baskets"] = [dict(signal_id="bad", side="BUY", fill_ms="2000", exit_ms="3000", net_R="-0.4", net_money="-10", execution_issue="INVALID_FILLED_WHOLE")]
        r = summarize(d)
        self.assertEqual(r["completed"], 0)
        self.assertEqual(r["completed_including_execution_issues"], 1)
        self.assertEqual(r["cash_net_money"], -10)
        self.assertEqual(r["cash_by_side"]["BUY"], -10)


class LoadTest(unittest.TestCase):
    def test_h50_dataset_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "demo_metadata.json").write_text(json.dumps(dict(version="WAVE3-SETUP1-DEMO-4-H50", complete=True, dataset_kind="FORWARD_DEMO")), encoding="utf8")
            with self.assertRaisesRegex(ValueError, "NOT_CENT10_DATASET"):
                load(tmp)
    def test_finished_tester_datasets(self):
        """Real CENT10 tester output (finished runs): skip and odd-lot cases load and summarize."""
        skip, odd = TESTS / "cent65b2_skip", TESTS / "cent65b2_odd5"
        if not (skip / "demo_health.json").exists() or not (odd / "demo_health.json").exists():
            self.skipTest("finished CENT10 tester datasets not present")
        d = load(skip, allow_test=True)
        self.assertEqual(d["meta"]["version"], VERSION)
        self.assertEqual(summarize(d)["skipped_below_one_step"], 1)
        # The heartbeat second (TimeGMT) is earlier than the quote millisecond: negative age.
        now = d["heartbeat"]["utc_ms"]
        self.assertLess(now - d["heartbeat"]["quote_ms"], 0)
        self.assertNotIn("STALE_QUOTE", health(d, now)["issues"])
        self.assertIn("STALE_QUOTE", h50_monitor.health(d, now)["issues"])
        r = summarize(load(odd, allow_test=True))
        self.assertEqual(r["management_by_side"]["BUY"], {"H50": 1, "WHOLE": 0})


def dataset(root, alive, utc_ms, state_text):
    """Minimal CENT10 dataset on disk (header-only CSVs) for load()."""
    root = Path(root)
    (root / "broker").mkdir(parents=True); (root / "simulation").mkdir()
    meta = dict(version=VERSION, complete=True, dataset_kind="FORWARD_DEMO", account_key="k", mode="DEMO_AUTO",
                enabled_utc_ms=1, forward_start_ms=1, min_total_volume=0.01)
    (root / "demo_metadata.json").write_text(json.dumps(meta), encoding="utf8")
    hb = dict(complete=True, version=VERSION, account_key="k", utc_ms=utc_ms, alive=alive, active=1, pending=0, management="WHOLE",
              partial_done=0, hit2_ms=-1, target_attempts=3, initial_volume=.01, runner_volume=0, position_id=7)
    (root / "demo_health.json").write_text(json.dumps(hb), encoding="utf8")
    (root / "broker/execution.csv").write_text("event_id;event;utc_ms;dataset_kind;version;END\r\n", encoding="utf8")
    (root / "broker/actual_baskets.csv").write_text("signal_id;dataset_kind;version;END\r\n", encoding="utf8")
    (root / "simulation/baskets.csv").write_text("signal_id;R;END\r\n", encoding="utf8")
    (root / "broker/execution_state.json").write_text(state_text, encoding="utf8")
    return root


def valid_state(**fields):
    body = json.dumps(dict(version=VERSION, account_key="k", active=1, whole=1, **fields), separators=(",", ":"))[:-1]
    return body + ',"payload_sha256":"' + hashlib.sha256(body.encode("utf8")).hexdigest() + '","complete":true}'


class LiveFileReadTest(unittest.TestCase):
    """Round 65e: a reader must not keep an EA-replaced file open (the EA's FileMove would fail)."""
    def test_running_ea_state_comes_from_heartbeat_file_never_opened(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = dataset(Path(tmp) / "d", 1, 100000, "NOT JSON - must not be read while the EA runs")
            opened = []
            real = Path.read_bytes
            def spy(self):
                opened.append(self.name)
                return real(self)
            with mock.patch.object(Path, "read_bytes", spy):
                d = load(root, now=100500)
            self.assertNotIn("execution_state.json", opened)
            self.assertEqual(d["state_source"], "demo_health.json")
            self.assertEqual((d["state"]["whole"], d["state"]["target_attempts"]), (1, 3))
        f = fixture(); f["state_source"] = "demo_health.json"
        self.assertEqual(health(f, 100001)["state_source"], "demo_health.json")
        self.assertEqual(health(fixture(), 100001)["state_source"], "broker/execution_state.json")
    def test_stopped_ea_state_file_is_read_and_checked(self):
        for alive, utc in ((0, 100000), (1, 50000)):  # stopped (OnDeinit) or stale heartbeat
            with tempfile.TemporaryDirectory() as tmp:
                root = dataset(Path(tmp) / "d", alive, utc, "NOT JSON")
                with self.assertRaises(ValueError):
                    load(root, now=100500)
            with tempfile.TemporaryDirectory() as tmp:
                root = dataset(Path(tmp) / "d", alive, utc, valid_state(target_attempts=1))
                d = load(root, now=100500)
                self.assertEqual((d["state_source"], d["state"]["target_attempts"]), ("broker/execution_state.json", 1))
            with tempfile.TemporaryDirectory() as tmp:
                root = dataset(Path(tmp) / "d", alive, utc, valid_state(target_attempts=1).replace('"active":1', '"active":0'))
                with self.assertRaisesRegex(ValueError, "STATE_CHECKSUM_FAILED"):
                    load(root, now=100500)
    def test_sharing_error_is_retried_then_raised(self):
        calls = []
        real = Path.read_bytes
        def flaky(self):
            calls.append(1)
            if len(calls) < 3:
                raise PermissionError(13, "sharing violation")
            return real(self)
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "x.json"; f.write_text('{"a":1}', encoding="utf8")
            with mock.patch.object(Path, "read_bytes", flaky):
                self.assertEqual(cent10_monitor.read_json(f), {"a": 1})
            self.assertEqual(len(calls), 3)
            def never(self):
                raise PermissionError(13, "sharing violation")
            with mock.patch.object(Path, "read_bytes", never), mock.patch.object(cent10_monitor, "READ_WAIT_S", 0):
                with self.assertRaises(PermissionError):
                    cent10_monitor.read_json(f)
    @unittest.skipUnless(os.name == "nt", "Windows sharing modes")
    def test_exclusive_holder_released_after_150ms_is_waited_for(self):
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateFileW.restype = wintypes.HANDLE
        k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "x.json"; f.write_text('{"b":2}', encoding="utf8")
            h = k32.CreateFileW(str(f), 0x80000000, 0, None, 3, 0, None)  # share mode 0: every other open fails
            self.assertNotEqual(h, wintypes.HANDLE(-1).value)
            threading.Timer(0.15, k32.CloseHandle, (h,)).start()
            start = time.time()
            self.assertEqual(cent10_monitor.read_json(f), {"b": 2})
            self.assertGreaterEqual(time.time() - start, 0.1)
    def test_csv_is_parsed_after_the_file_is_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "e.csv"; f.write_text("event_id;x;END\r\na;1;END\r\n", encoding="utf8")
            rows = cent10_monitor.read_csv(f, "event_id")
            os.replace(Path(tmp) / "e.csv", Path(tmp) / "moved.csv")  # nothing holds the file any more
            self.assertEqual(rows, [{"event_id": "a", "x": "1", "END": "END"}])


if __name__ == "__main__":
    unittest.main(verbosity=2)
