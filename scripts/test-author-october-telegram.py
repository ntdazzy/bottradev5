import copy
import runpy
import unittest
from pathlib import Path

M = runpy.run_path(str(Path(__file__).with_name("prepare-author-october-telegram.py")),run_name="fixtures")


class OctoberReportTest(unittest.TestCase):
    def fixture(self):
        money = {"equity_change_usd":100,"average_calendar_day_usd":10,"max_drawdown_usd":40,
                 "max_drawdown_percent":20,"fixed_leverage_funding_bound_passed":True}
        old = {"money":money,"counts":{"win_rate_percent":50,"closed":30}}
        new = copy.deepcopy(old); new["money"].update(equity_change_usd=40,average_calendar_day_usd=4,max_drawdown_usd=35)
        return {"symbol":"BTCUSDm","groups":{"control26":old,"candidate4":new}}

    def test_less_profit_not_called_improvement(self):
        c=self.fixture(); text=M["render"](c)["text"]
        self.assertIn("lãi giảm",text)
        self.assertIn("10 ngày",text)
        self.assertIn("Chưa đổi demo",text)
        self.assertLessEqual(len(text.splitlines()),15)

    def test_unfunded_control_is_visible(self):
        c=self.fixture(); c["symbol"]="XAUUSDm"
        c["groups"]["control26"]["money"]["fixed_leverage_funding_bound_passed"]=False
        text=M["render"](c)["text"]
        self.assertIn("không đủ vốn",text)
        self.assertIn("Không",text)

    def test_negative_and_unfunded_candidate(self):
        c=self.fixture(); a,b=[c["groups"][k]["money"] for k in ("control26","candidate4")]
        b["equity_change_usd"]=-2
        self.assertEqual(M["verdict"](a,b),"Mới: lỗ")
        b["fixed_leverage_funding_bound_passed"]=False
        self.assertEqual(M["verdict"](a,b),"Mới: thiếu vốn")

    def test_drawdown_increase_is_not_improvement(self):
        c=self.fixture(); a,b=[c["groups"][k]["money"] for k in ("control26","candidate4")]
        b.update(equity_change_usd=110,max_drawdown_usd=50)
        self.assertEqual(M["verdict"](a,b),"Mới: sụt tăng")


if __name__ == "__main__":
    unittest.main()
