"""Tests for prepare-wave3-demo-enable-cent10.py with synthetic evidence in a temp folder.

No MT5 process is started and nothing is written outside the temp folder. check_build() reads the real
repo template/sources and the tested EX5 in local/wave3-cent10-65/terminal (read-only).
Run: python -B -X utf8 scripts/test-wave3-demo-qualification-cent10.py
"""
import copy
import importlib.util
import json
import re
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("qualify_cent10", ROOT / "scripts/prepare-wave3-demo-enable-cent10.py")
Q = importlib.util.module_from_spec(spec)
spec.loader.exec_module(Q)
SRC = Q.read(ROOT / "local/wave3-cent10-65/candidate-build.json")["source_hash"]
KEY = "a" * 64
STEP = 0.01
FLAGS = ["passed", "restart_A", "restart_B", "restart_C", "restart_D", "restart_W", "whole_target", "reconnect",
         "missing_local", "missing_broker", "volume_mismatch", "sl_mismatch", "real_guard", "user_authorized_btc_mechanical_test"]


def preflight():
    return dict(schema="WAVE3-DEMO-PREFLIGHT-1", utc_ms=1, tester=0, version=Q.VERSION, source_hash=SRC, account_demo=1,
                account_masked="***0000", account_key=KEY, symbol="BTCUSDm", other_experts=0, all_positions=0, connected=1,
                market_open=1, snapshot_ok=1, volume_step=STEP, xau_positions=0, xau_orders=0, complete=True)


def case(action, **changes):
    d = dict(version=Q.VERSION, dataset_kind="LIVE_DEMO_TEST", tester=0, source_hash=SRC, account_demo=1, account_key=KEY,
             utc_ms=1, symbol="BTCUSDm", connected=1, fault_blocked=False, state_restored=False, no_new_requests=False,
             action=action, passed=True, reason="CONTROLLED_CONDITION_NOT_FORWARD", risk_budget=1.0, loss_per_lot=1.0,
             minimum_volume=STEP, risk_at_minimum=0.01, risk_percent=10.0, unit_cap=0, management="H50", whole=0,
             status="OPEN", target_attempts=0, initial_volume=0.02, synchronized=1, blocked=0, active=1, position_id=7,
             deal_id=8, entry_order=7, side=1, volume=0.02, entry=100.0, initial_sl=90.0, sl=90.0, desired_sl=90.0,
             fill_ms=1000, deadline_ms=1000 + Q.DAY_MS, hit1_ms=-1, hit2_ms=-1, partial_done=0, runner_ms=-1,
             runner_volume=0.01, action_sequence=1, broker_id=7, broker_sl=90.0, broker_exists=1, complete=True)
    d.update(changes)
    return d


def h50_files():
    b = dict(hit1_ms=2000)
    c = dict(b, hit2_ms=3000, partial_done=1, volume=0.01, runner_ms=3000, action_sequence=2)
    dd = dict(c, sl=95.0, desired_sl=95.0, broker_sl=95.0, action_sequence=3)
    fault = dict(fault_blocked=True, state_restored=True, no_new_requests=True)
    return {"preflight": preflight(),
            "plan": case("PLAN", unit_cap=2, reason="SIZE_AVAILABLE H50 raw_units=9", active=0, broker_exists=0, position_id=0, volume=0),
            "A_before": case("OPEN", unit_cap=2), "A_after": case("SNAPSHOT"),
            "B_before": case("HIT1", **b), "B_after": case("SNAPSHOT", **b),
            "C_before": case("PARTIAL", **c), "C_after": case("SNAPSHOT", **c),
            "D_before": case("TRAIL", **dd), "D_after": case("SNAPSHOT", **dd),
            "offline_retry": case("OFFLINE", **dict(dd, connected=0, synchronized=0, volume=0, broker_id=0, broker_exists=0)),
            "reconnected": case("RECONNECT", **dd),
            "mismatch_local_full": case("MISMATCH_LOCAL", **dict(dd, **fault)),
            "mismatch_volume_full": case("MISMATCH_VOLUME", **dict(dd, **fault)),
            "mismatch_sl_full": case("MISMATCH_SL", **dict(dd, **fault)),
            "cleanup": case("CLOSE", active=0, broker_exists=0, status="CONTROLLED_TEST_CLEANUP"),
            "mismatch_closed_full": case("MISMATCH_CLOSED", active=0, broker_exists=0, **fault)}


def whole_files():
    w = dict(whole=1, management="WHOLE", volume=STEP, initial_volume=STEP, runner_volume=0.0, position_id=9, broker_id=9, entry_order=9, deal_id=10)
    return {"preflight": preflight(), "W_before": case("OPEN", unit_cap=1, **w), "W_after": case("SNAPSHOT", **w),
            "whole_target": case("TARGET", **dict(w, active=0, broker_exists=0, status="TARGET_2R_WHOLE", hit2_ms=5000, target_attempts=1, volume=0))}


def w3_json_field(text, key):
    """Python copy of W3JsonField (Wave3/State.mqh): first '"key":' wins."""
    p = text.find('"' + key + '":')
    if p < 0:
        return ""
    p += len(key) + 3
    while p < len(text) and text[p] == " ":
        p += 1
    if text[p] == '"':
        end = text.find('"', p + 1)
        return text[p + 1:end]
    end = p
    while end < len(text) and text[end] not in ",}":
        end += 1
    return text[p:end]


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name) / "demo_live_tests"
        self.h50, self.whole = base / "cent10_fixture_v1", base / "cent10_fixture_w1"
        for folder, files in [(self.h50, h50_files()), (self.whole, whole_files())]:
            folder.mkdir(parents=True)
            for name, data in files.items():
                (folder / (name + ".json")).write_text(json.dumps(data), encoding="utf8")
        self.unit = Path(self.tmp.name) / "selftest.json"
        self.unit.write_text(json.dumps(dict(passed=410, failed=0, version=Q.VERSION)), encoding="utf8")

    def tearDown(self):
        self.tmp.cleanup()

    def edit(self, folder, name, **changes):
        p = folder / (name + ".json")
        d = json.loads(p.read_text(encoding="utf8"))
        d.update(changes)
        p.write_text(json.dumps(d), encoding="utf8")

    def rejects(self, folder, name, **changes):
        self.edit(folder, name, **changes)
        with self.assertRaises(AssertionError):
            Q.verify(self.h50, self.whole, SRC)


class VerifyTest(Fixture):
    def test_exact_evidence_passes(self):
        a, w, comparisons, hashes = Q.verify(self.h50, self.whole, SRC)
        self.assertEqual(sorted(comparisons), ["A", "B", "C", "D", "W"])
        self.assertEqual(len(hashes), 2 + 16 + 3)
        self.assertIn("cent10_fixture_w1/whole_target.json", hashes)
        self.assertEqual((a["management"], w["management"]), ("H50", "WHOLE"))

    def test_old_version_rejected(self):
        self.rejects(self.h50, "A_before", version="WAVE3-SETUP1-DEMO-4-H50")
    def test_wrong_source_rejected(self):
        self.rejects(self.h50, "C_after", source_hash="0" * 64)
    def test_xau_controlled_case_rejected(self):
        self.rejects(self.h50, "B_before", symbol="XAUUSDm")
    def test_h50_risk_rejected(self):
        self.rejects(self.whole, "W_after", risk_percent=0.25)
    def test_tester_is_not_live(self):
        self.rejects(self.h50, "A_after", tester=1)
    def test_failed_cleanup_rejected(self):
        self.rejects(self.h50, "cleanup", passed=False)
    def test_wrong_account_rejected(self):
        self.rejects(self.whole, "W_after", account_key="b" * 64)
    def test_changed_volume_after_restart_rejected(self):
        self.rejects(self.h50, "D_after", volume=0.07)
    def test_h50_case_must_not_be_whole(self):
        self.rejects(self.h50, "A_before", whole=1, management="WHOLE")
    def test_h50_case_over_two_steps_rejected(self):
        self.rejects(self.h50, "A_before", volume=0.04, initial_volume=0.04, runner_volume=0.02)
    def test_whole_more_than_one_step_rejected(self):
        self.rejects(self.whole, "W_before", volume=0.02, initial_volume=0.02)
    def test_whole_runner_rejected(self):
        self.rejects(self.whole, "W_before", runner_volume=0.01)
    def test_whole_restart_lost_mode_rejected(self):
        self.rejects(self.whole, "W_after", whole=0, management="H50")
    def test_whole_target_must_close_as_target(self):
        self.rejects(self.whole, "whole_target", status="TIMEOUT")
    def test_whole_target_must_close_everything(self):
        self.rejects(self.whole, "whole_target", active=1, broker_exists=1)
    def test_preflight_with_open_positions_rejected(self):
        self.rejects(self.whole, "preflight", all_positions=1)
    def test_missing_target_file_rejected(self):
        (self.whole / "whole_target.json").unlink()
        with self.assertRaises(FileNotFoundError):
            Q.verify(self.h50, self.whole, SRC)
    def test_same_folder_twice_rejected(self):
        with self.assertRaises(AssertionError):
            Q.verify(self.h50, self.h50, SRC)

    def test_unit_rules(self):
        self.assertEqual(Q.check_unit(self.unit)["passed"], 410)
        for bad in [dict(passed=409, failed=0, version=Q.VERSION), dict(passed=410, failed=1, version=Q.VERSION),
                    dict(passed=400, failed=0, version="WAVE3-SETUP1-DEMO-4-H50")]:
            self.unit.write_text(json.dumps(bad), encoding="utf8")
            with self.assertRaises(AssertionError):
                Q.check_unit(self.unit)


class ReceiptAndWriteTest(Fixture):
    def receipt(self):
        a, w, comparisons, hashes = Q.verify(self.h50, self.whole, SRC)
        return Q.make_receipt(a["account_key"], SRC, Q.check_unit(self.unit), self.h50, self.whole, hashes, comparisons, Q.sha(self.unit))

    def test_ea_reads_every_flag_true(self):
        text = json.dumps(self.receipt(), indent=2, separators=(",", ":"))
        joined = "".join(text.splitlines())  # W3DemoRead joins the text lines
        for body in (text, joined):
            for flag in FLAGS:
                self.assertEqual(w3_json_field(body, flag), "true", flag)
            self.assertEqual(w3_json_field(body, "symbol"), "BTCUSDm")
            self.assertEqual(w3_json_field(body, "target_symbol"), "XAUUSDm")
            self.assertEqual(w3_json_field(body, "version"), Q.VERSION)
            self.assertEqual(w3_json_field(body, "dataset_kind"), "LIVE_DEMO_TEST")

    def paths(self):
        out = Path(self.tmp.name) / "out"
        return dict(dataset=out / "demo/demo_metadata.json", receipt=out / "demo/qualification.json",
                    ready=out / "lab/ready.json", copy=out / "local/copy.json")

    def test_writes_three_new_files_then_refuses(self):
        paths = self.paths()
        for k in ["ready", "copy"]:
            paths[k].parent.mkdir(parents=True)
        bundle = Q.write_outputs(paths, self.receipt(), dict(config={}, config_hash="c" * 64))
        self.assertEqual(bundle["receipt_sha256"], Q.sha(paths["receipt"]))
        before = {k: Q.sha(paths[k]) for k in ["receipt", "ready", "copy"]}
        with self.assertRaises(AssertionError):
            Q.write_outputs(paths, self.receipt(), dict(config={}, config_hash="d" * 64))
        self.assertEqual(before, {k: Q.sha(paths[k]) for k in ["receipt", "ready", "copy"]})

    def test_existing_dataset_blocks_every_write(self):
        paths = self.paths()
        paths["dataset"].parent.mkdir(parents=True)
        paths["dataset"].write_text("{}", encoding="utf8")
        with self.assertRaises(AssertionError):
            Q.write_outputs(paths, self.receipt(), {})
        self.assertFalse(paths["receipt"].exists() or paths["ready"].exists() or paths["copy"].exists())

    def test_any_existing_output_blocks_before_first_write(self):
        paths = self.paths()
        paths["copy"].parent.mkdir(parents=True)
        paths["copy"].write_text("old", encoding="utf8")
        with self.assertRaises(AssertionError):
            Q.write_outputs(paths, self.receipt(), {})
        self.assertFalse(paths["receipt"].exists() or paths["ready"].exists())
        self.assertEqual(paths["copy"].read_text(encoding="utf8"), "old")


class BuildTest(Fixture):
    def test_repo_template_sources_and_tested_ex5_match_candidate(self):
        candidate, template, source_hash = Q.check_build(ROOT)
        self.assertEqual(source_hash, candidate["source_hash"])
        self.assertEqual(template["config"]["account_key"], Q.PENDING)

    def test_dry_run_with_fixture_evidence_writes_nothing(self):
        common = Path(self.tmp.name) / "common"
        self.assertIsNone(Q.prepare(self.h50, self.whole, self.unit, root=ROOT, common=common, dry_run=True))
        self.assertFalse(common.exists())
        self.assertFalse((ROOT / Q.READY_REL).exists())

    def test_bound_config_hash_matches_round65_proposal_for_the_tested_account(self):
        candidate, template, _ = Q.check_build(ROOT)
        config = dict(template["config"], account_key=candidate["proposed_config"]["account_key"])
        digest = Q.hashlib.sha256(json.dumps(config, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        self.assertEqual(digest, candidate["proposed_config_hash"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
