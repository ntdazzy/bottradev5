import runpy
import unittest
from pathlib import Path

MODULE = runpy.run_path(str(Path(__file__).with_name("prepare-author-september-data.py")), run_name="fixtures")


class SeptemberDataTest(unittest.TestCase):
    def row(self, **changes):
        fields = {"brand": "exness", "symbol": "BTCUSDm", "time": "2026-09-01 00:00:00.123Z", "bid": "83000.123", "ask": "83099.987"}
        fields.update(changes)
        return list(fields.values())

    def test_original_prices_and_wide_spread_preserved(self):
        value = MODULE["parse_quote"](self.row(), "BTCUSDm", -1)
        self.assertEqual(value[1:], (83000.123, 83099.987))

    def test_duplicate_milliseconds_allowed(self):
        value = MODULE["parse_quote"](self.row(), "BTCUSDm", -1)
        self.assertEqual(MODULE["parse_quote"](self.row(), "BTCUSDm", value[0]), value)
        with self.assertRaises(AssertionError):
            MODULE["parse_quote"](self.row(), "BTCUSDm", value[0]+1)

    def test_other_months_and_symbols_refused(self):
        for values in ({"time": "2026-07-01 00:00:00Z"}, {"time": "2026-08-31 23:59:59Z"},
                       {"time": "2026-10-01 00:00:00Z"}, {"symbol": "BTCUSD"}):
            with self.assertRaises(AssertionError):
                MODULE["parse_quote"](self.row(**values), "BTCUSDm", -1)

    def test_invalid_prices_and_time_refused(self):
        for values in ({"bid": "NaN"}, {"bid": "0"}, {"ask": "1"}, {"ask": "Infinity"},
                       {"time": "2026-09-01T00:00:00.123456Z"}, {"time": "2026-09-01T00:00:00+07:00"}):
            with self.assertRaises(AssertionError):
                MODULE["parse_quote"](self.row(**values), "BTCUSDm", -1)

    def test_candles_preserve_duplicate_order_and_gaps(self):
        np = MODULE["np"]
        data = np.array([(0, 100, 101), (0, 102, 103), (59000, 99, 100), (120000, 105, 106)], dtype=MODULE["DTYPE"])
        bars = MODULE["candles"](data, 1)
        self.assertEqual(bars, [
            {"openTime": 0, "closeTime": 60000, "open": 100, "high": 102, "low": 99, "close": 99, "volume": 3},
            {"openTime": 120000, "closeTime": 180000, "open": 105, "high": 105, "low": 105, "close": 105, "volume": 1}])


if __name__ == "__main__":
    unittest.main()
