"""Selection fixtures and future-data truncation; no market data or orders."""
import copy
import runpy
import unittest
from pathlib import Path

MODULE = runpy.run_path(str(Path(__file__).with_name("measure-author-stop-overlap.py")), run_name="overlap_tests")
select = MODULE["select_trades"]


def trade(at, end=None, side=1, stop=99.0, method="a"):
    return {"entry_index": at, "entry_ms": at, "known": at, "exit_index": end,
            "side": side, "stop": stop, "method": method}


def kept(rows, tick=.01, cutoff=None):
    return [r["trade_index"] for r in select(rows, tick, cutoff) if r["kept"]]


class OverlapTest(unittest.TestCase):
    def test_one_tick_inclusive_no_float_drift(self):
        self.assertEqual(kept([trade(0), trade(1, stop=99.01), trade(2, stop=99.01000001)]), [0, 2])

    def test_opposite_side_not_blocked(self):
        self.assertEqual(kept([trade(0), trade(1, side=-1)]), [0, 1])

    def test_missing_stop_never_invented(self):
        for value in (None, 0):
            self.assertEqual(kept([trade(0, stop=value), trade(1, stop=value), trade(2)]), [0, 1, 2])

    def test_old_close_precedes_new_entry_same_quote(self):
        self.assertEqual(kept([trade(0, 1), trade(1)]), [0, 1])

    def test_same_quote_entries_precede_immediate_close(self):
        rows = [trade(0, 0, method="a"), trade(0, 0, method="b"), trade(1, method="c")]
        self.assertEqual(kept(rows), [0, 2])

    def test_same_quote_method_tie_not_profit_choice(self):
        self.assertEqual(kept([trade(0, method="z"), trade(0, method="a")]), [1])

    def test_blocked_trade_never_blocks_later_trade(self):
        rows = [trade(0, 2), trade(1, 4), trade(3)]
        self.assertEqual(kept(rows), [0, 2])

    def test_quote_order_not_equal_timestamp(self):
        rows = [trade(0, 1), trade(2)]
        for t in rows:
            t["entry_ms"] = t["known"] = 100
        self.assertEqual(kept(rows), [0, 1])

    def test_future_prices_results_never_read(self):
        rows = [trade(0, 10), trade(1, 20)]
        expected = select(rows, .01, 2)
        for t in rows:
            t.update(exit_price=-99999999, reason="FUTURE_WIN", profit=99999999)
        rows[0]["exit_index"] = 10000
        self.assertEqual(select(rows, .01, 2), expected)
        self.assertEqual(select(rows + [trade(3)], .01, 2), expected)

    def test_all_entry_prefixes_and_independent_definition(self):
        rows = [trade(0, 3), trade(1, 4), trade(3, 3), trade(5, side=-1), trade(6)]
        before = copy.deepcopy(rows)
        count = MODULE["check_selection"](rows, .01, select(rows, .01))
        self.assertEqual(count, 5)
        self.assertEqual(rows, before)

    def test_future_known_or_reversed_exit_is_invalid(self):
        for t in ({**trade(0), "known": 1}, trade(2, 1)):
            with self.assertRaises(AssertionError):
                select([t], .01)

    def test_bad_tick_or_stop_is_invalid(self):
        for tick in (0, -1, float("nan")):
            with self.assertRaises(AssertionError):
                select([trade(0)], tick)
        for stop in (float("nan"), float("inf"), -1):
            with self.assertRaises(AssertionError):
                select([trade(0, stop=stop)], .01)

    def test_empty_stream(self):
        self.assertEqual(select([], .01), [])

    def test_closed_win_rate_excludes_open_trades(self):
        rows = [{**trade(0, 1), "entry_price": 100, "exit_price": 101},
                {**trade(0, 2), "entry_price": 100, "exit_price": 98},
                {**trade(0), "entry_price": 100}]
        result = MODULE["outcome"](rows, .01, 105, 106)
        self.assertEqual((result["wins"], result["losses"], result["open"]), (1, 1, 1))
        self.assertEqual(result["win_rate_percent"], 50)
        self.assertAlmostEqual(result["total_usd"], .04)


if __name__ == "__main__":
    unittest.main()
