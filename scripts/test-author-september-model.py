"""Narrow source/exit wiring regressions; no September profit outcomes."""
import runpy
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
S = runpy.run_path(str(ROOT / "scripts/prepare-author-september-sources.py"), run_name="source_fixture")
M = runpy.run_path(str(ROOT / "scripts/measure-author-september.py"), run_name="money_fixture")


class ModelTest(unittest.TestCase):
    def test_institutional_trap_is_not_liquidity_trap(self):
        path = ROOT / S["EXTRA"][2]
        self.assertEqual(path.parent.name, "institutional-trap-v1")
        proof = S["read"](ROOT / "docs/research/109-institutional-trap-verification-supplement.json")
        self.assertEqual(S["sha"](path), proof["signal_verifier_sha256"])
        module = runpy.run_path(str(path), run_name="original_three_step_fixtures")
        module["self_tests"]()
        bars = [{"openTime": i*60000, "closeTime": (i+1)*60000, "open": 100., "high": 101.,
                 "low": 99., "close": 100., "volume": 1} for i in range(30)]
        actual = S["raw_reference"](2, bars, 1, .01, {2: module})
        expected = module["reference"](bars)
        self.assertEqual(len(actual), len(expected))
        self.assertTrue(all(a.keys() == b.keys() and all(S["HELP"]["same"](a[k], b[k]) for k in a)
                            for a, b in zip(actual, expected)))

    def test_fvg_original_four_bar_condition_and_prefix(self):
        bars = [{"open": o, "high": h, "low": l, "close": c} for o,h,l,c in
                ((11,12,10,11), (11,12,8,9), (8,9,6,7), (10,12,9,11))]
        expected = [{"buy": 0, "sell": 0}] * 3 + [{"buy": 1, "sell": 0}]
        self.assertEqual(S["raw_reference"](1, bars, 1, .01, {}), expected)
        self.assertEqual(S["raw_reference"](1, bars[:3], 1, .01, {}), expected[:3])
        mirror = [{"open":20-b["open"], "high":20-b["low"], "low":20-b["high"], "close":20-b["close"]} for b in bars]
        self.assertEqual(S["raw_reference"](1, mirror, 1, .01, {})[-1], {"buy": 0, "sell": 1})

    def test_pending_and_warning_exit_helpers_keep_their_fixtures(self):
        for name, function in (("cash", "self_tests"), ("channel", "self_tests"),
                               ("eighty", "self_tests"), ("eighty_check", "self_tests")):
            module = runpy.run_path(str(ROOT / M["HELPERS"][name]), run_name="synthetic_only")
            module[function]()

    def test_ambiguous_generic_side_is_not_silently_chosen(self):
        with self.assertRaises(AssertionError):
            M["plans"]({}, {"source": 1, "stop_mode": 1, "target_mode": 0},
                       None, [{}], [{"known": 0, "seq": 0, "atr14": 1, "buy": 1, "sell": 1}], 0, 1, {})


if __name__ == "__main__":
    unittest.main()
