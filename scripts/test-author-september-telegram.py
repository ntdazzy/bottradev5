import copy
import runpy
import unittest
from pathlib import Path

MODULE = runpy.run_path(str(Path(__file__).with_name("prepare-author-september-telegram.py")), run_name="tests")


class ReportTest(unittest.TestCase):
    def fixture(self):
        return {"symbol": "BTCUSDm", "counts": {"closed": 10, "open": 1, "wins": 6, "total_usd": 5},
                "money": {"capital_usd": 200, "lot": .01, "daily": [{}]*16, "closed_trades": 10, "open_trades": 1,
                          "equity_change_usd": 5, "average_calendar_day_usd": 5/16, "max_drawdown_usd": 10,
                          "minimum_equity_usd": 195, "fixed_leverage_funding_bound_passed": True,
                          "realized_pnl_usd": 7, "open_pnl_usd": -2}}

    def test_partial_period_and_open_money_are_explicit(self):
        p = self.fixture()
        result = MODULE["render"](p, p["money"])["text"]
        self.assertIn("Tổng 16 ngày", result)
        self.assertIn("60.0%", result)
        self.assertIn("đang mở -2.00", result)
        self.assertLessEqual(len(result.splitlines()), 15)
        self.assertIn("Lãi yếu", result)

    def test_negative_result_not_hidden(self):
        p = self.fixture(); p["counts"]["total_usd"] = p["money"]["equity_change_usd"] = -5
        self.assertIn("Lỗ", MODULE["render"](p, p["money"])["text"])

    def test_wrong_period_or_total_refused(self):
        for key,value in (("daily", [{}]*30), ("equity_change_usd", 999), ("closed_trades", 99)):
            p = copy.deepcopy(self.fixture()); p["money"][key] = value
            with self.assertRaises(ValueError):
                MODULE["render"](p, p["money"])


if __name__ == "__main__":
    unittest.main()
