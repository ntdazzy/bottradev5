"""Edge cases for the retrospective exit comparison, no result selection."""
import runpy
import unittest
from pathlib import Path
import numpy as np

M = runpy.run_path(str(Path(__file__).with_name("measure-author-profit-protection.py")), run_name="test_protection")


class ProtectionTests(unittest.TestCase):
    def tape(self, rows):
        data = np.array(rows, dtype=[("ms", "<i8"), ("bid", "<f8"), ("ask", "<f8")])
        return data, M["CORE"]["Quotes"](data)

    def trade(self, side=1, **updates):
        t = dict(known=0, side=side, entry_index=0, entry_ms=0, entry_price=100.,
                 stop=98. if side == 1 else 102., target=104. if side == 1 else 96.,
                 exit_index=None, exit_ms=None, exit_price=None, reason="OPEN_AT_END")
        t.update(updates)
        return t

    def check_paths(self, t, rows, percent=50, lot=.03, end=None):
        data, q = self.tape(rows)
        end = len(data) if end is None else end
        legs, info = M["protected_trade"](t, q, end, lot, True, percent, .01)
        self.assertEqual(M["visible"](legs), M["visible"](M["direct_trade"](t, data, end, lot, True, percent, .01)))
        return legs, info

    def test_broker_minimum(self):
        self.assertEqual([M["partial_units"](.03, p) for p in (0,30,50,70)], [0,0,1,2])
        self.assertEqual(M["partial_units"](.01, 70), 0)
        self.assertEqual(M["partial_units"](.05, 70), 3)

    def test_buy_loss_saved_and_gap_at_breakeven(self):
        legs, info = self.check_paths(self.trade(exit_index=3,exit_ms=3,exit_price=97.,reason="STOP"),
                                     [(0,99.9,100),(1,102,102.1),(2,99.8,99.9),(3,97,97.1)])
        self.assertEqual([t["exit_index"] for t in legs], [1,2,2])
        self.assertEqual(legs[1]["exit_price"], 99.8)
        self.assertEqual(info["partial_units"], 1)

    def test_sell_ask_crossing(self):
        legs, _ = self.check_paths(self.trade(-1), [(0,100,100.1),(1,97.8,98),(2,100,100.2)])
        self.assertEqual([t["exit_index"] for t in legs], [1,2,2])

    def test_original_target_priority(self):
        legs, info = self.check_paths(self.trade(exit_index=1,exit_ms=1,exit_price=105.,reason="TARGET"),
                                     [(0,99.9,100),(1,105,105.1)])
        self.assertIsNone(info["trigger_index"])
        self.assertTrue(all(t["reason"] == "TARGET" for t in legs))

    def test_no_lookahead_duplicate_time(self):
        t = self.trade(exit_index=3,exit_ms=2,exit_price=104.,reason="TARGET")
        rows = [(0,99.9,100),(1,101,101.1),(1,102,102.1),(2,104,104.1)]
        legs, info = self.check_paths(t, rows, end=2)
        self.assertIsNone(info["trigger_index"])
        self.assertTrue(all(t["exit_index"] is None for t in legs))
        _, info = self.check_paths(t, rows)
        self.assertEqual(info["trigger_index"], 2)

    def test_winning_trade_reduced(self):
        legs, _ = self.check_paths(self.trade(exit_index=2,exit_ms=2,exit_price=104.,reason="TARGET"),
                                  [(0,99.9,100),(1,102,102.1),(2,104,104.1)])
        self.assertEqual([t["exit_price"] for t in legs], [102,104,104])

    def test_sources_without_stop_and_invalid_risk(self):
        for stop in (None,100.,101.):
            legs, info = self.check_paths(self.trade(stop=stop), [(0,99.9,100),(1,102,102.1),(2,99,99.1)])
            self.assertFalse(info["eligible"])
            self.assertTrue(all(t["exit_index"] is None for t in legs))

    def test_001_partial_skipped_breakeven_still_works(self):
        legs, info = self.check_paths(self.trade(), [(0,99.9,100),(1,102,102.1),(2,99.9,100)],lot=.01)
        self.assertTrue(info["partial_skipped"])
        self.assertEqual(legs[0]["reason"], "BREAKEVEN_STOP")


if __name__ == "__main__":
    unittest.main()
