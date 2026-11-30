"""Range and frozen membership checks, without opening profit outcomes."""
import runpy
import unittest
from datetime import datetime
from pathlib import Path

M = runpy.run_path(str(Path(__file__).with_name("research-author-october.py")), run_name="fixtures")
STOP = int(datetime.fromisoformat("2026-10-10T17:00:00+00:00").timestamp()*1000)


class OctoberTest(unittest.TestCase):
    def row(self, stamp="2026-10-01T00:00:00.123Z", bid="100.123", ask="150.456", symbol="BTCUSDm"):
        return ["exness", symbol, stamp, bid, ask]

    def test_keeps_full_spread_and_duplicate_order(self):
        ms, quote = M["october_quote"](self.row(), "BTCUSDm", -1, STOP)
        self.assertEqual(quote, (ms, 100.123, 150.456))
        self.assertEqual(M["october_quote"](self.row(), "BTCUSDm", ms, STOP)[1], quote)
        with self.assertRaises(AssertionError):
            M["october_quote"](self.row(), "BTCUSDm", ms+1, STOP)

    def test_cutoff_is_exclusive_and_later_prices_not_parsed(self):
        for time in ("2026-10-10T17:00:00Z", "2026-10-11T00:00:00Z"):
            ms, quote = M["october_quote"](self.row(time, "NOT_A_PRICE", "NOT_A_PRICE"), "BTCUSDm", -1, STOP)
            self.assertGreaterEqual(ms, STOP)
            self.assertIsNone(quote)

    def test_other_month_timezone_and_instrument_refused(self):
        for row in (self.row("2026-07-01T00:00:00Z"), self.row("2026-09-30T23:59:59Z"),
                    self.row("2026-11-01T00:00:00Z"), self.row("2026-10-01T00:00:00+07:00"),
                    self.row(symbol="BTCUSD")):
            with self.assertRaises(AssertionError):
                M["october_quote"](row, "BTCUSDm", -1, STOP)

    def test_bad_prices_inside_period_refused(self):
        for bid, ask in (("NaN","1"), ("0","1"), ("2","1"), ("1","Infinity")):
            with self.assertRaises(AssertionError):
                M["october_quote"](self.row(bid=bid, ask=ask), "BTCUSDm", -1, STOP)

    def test_exact_four_definitions_match_existing_catalogue(self):
        lock,candidate,old,members,catalogue,reuse = M["load"]()
        self.assertEqual([r["id"] for r in candidate["members"]], [6,8,17,18])
        self.assertEqual(lock["evaluation_calendar_days"],10)
        self.assertEqual(sum(r["mode"]==1 for r in candidate["members"]),2)
        self.assertEqual(sum(r["mode"]==0 for r in candidate["members"]),2)
        self.assertEqual(len(members),26)


if __name__ == "__main__":
    unittest.main()
