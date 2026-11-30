"""Position-limit decisions must not depend on unobserved outcomes."""
import copy
import runpy
import unittest
from pathlib import Path

MODULE = runpy.run_path(str(Path(__file__).with_name("measure-author-position-limit.py")), run_name="tests")
FAMILIES = {"a_m1": "a", "a_m5": "a", "b_m1": "b"}


def trade(at, end=None, method="a_m1", side=1):
    return {"entry_index": at, "entry_ms": at, "known": at, "exit_index": end, "method": method, "side": side}


def kept(rows, mode="ONE_PER_SOURCE", cutoff=None):
    return [d["trade_index"] for d in MODULE["select"](rows, FAMILIES, mode, cutoff) if d["kept"]]


class LimitTest(unittest.TestCase):
    def test_same_family_other_timeframe_and_side_blocked(self):
        self.assertEqual(kept([trade(0), trade(1, method="a_m5", side=-1)]), [0])

    def test_other_family_allowed_only_in_source_mode(self):
        rows = [trade(0), trade(1, method="b_m1")]
        self.assertEqual(kept(rows), [0, 1])
        self.assertEqual(kept(rows, "ONE_PER_ASSET"), [0])

    def test_close_allows_entry_at_same_quote(self):
        self.assertEqual(kept([trade(0, 1), trade(1)]), [0, 1])

    def test_rejected_exit_cannot_remove_accepted_owner(self):
        rows = [trade(0, 2), trade(1, 4), trade(3, 6), trade(5)]
        self.assertEqual(kept(rows), [0, 2])

    def test_same_quote_immediate_exit_is_after_entry_group(self):
        self.assertEqual(kept([trade(0, 0), trade(0, 0, "a_m5"), trade(1)]), [0, 2])

    def test_unobserved_exit_and_pnl_cannot_choose_winner(self):
        rows = [trade(0, 8), trade(1, 20)]
        before = MODULE["select"](rows, FAMILIES, "ONE_PER_ASSET", 2)
        for row in rows:
            row.update(exit_price=999999, reason="WIN", profit=-999999)
        rows[0]["exit_index"] = 9000
        self.assertEqual(MODULE["select"](rows + [trade(3)], FAMILIES, "ONE_PER_ASSET", 2), before)

    def test_original_quote_index_not_timestamp(self):
        rows = [trade(0, 1), trade(2)]
        for row in rows:
            row["entry_ms"] = row["known"] = 100
        self.assertEqual(kept(rows), [0, 1])

    def test_independent_check_and_all_prefixes_both_modes(self):
        rows = [trade(0, 3), trade(1, 8, "b_m1"), trade(2, 8, "a_m5"), trade(3), trade(9, method="b_m1")]
        original = copy.deepcopy(rows)
        for mode in ("ONE_PER_SOURCE", "ONE_PER_ASSET"):
            decisions = MODULE["select"](rows, FAMILIES, mode)
            self.assertEqual(MODULE["verify_selection"](rows, FAMILIES, mode, decisions), 5)
        self.assertEqual(rows, original)

    def test_missing_family_or_future_signal_fails(self):
        with self.assertRaises(KeyError):
            kept([trade(0, method="unknown")])
        with self.assertRaises(AssertionError):
            kept([{**trade(0), "known": 1}])

    def test_empty(self):
        self.assertEqual(kept([]), [])

    def test_tradeoff_is_not_called_improvement(self):
        good = {"profit_change_usd": 1, "drawdown_change_usd": -1, "funding_passed": True}
        judge = MODULE["improves_both_periods"]
        self.assertTrue(judge([good, good]))
        self.assertFalse(judge([good, {**good, "profit_change_usd": -1}]))
        self.assertFalse(judge([good, {**good, "drawdown_change_usd": 1}]))
        self.assertFalse(judge([good, {**good, "funding_passed": False}]))
        self.assertFalse(judge([{**good, "profit_change_usd": 0, "drawdown_change_usd": 0}] * 2))


if __name__ == "__main__":
    unittest.main()
