import runpy
import unittest
from pathlib import Path
import numpy as np

M=runpy.run_path(str(Path(__file__).with_name("audit-author-price-path.py")),run_name="test_price_path")


class PricePathTests(unittest.TestCase):
    def trade(self,side=1,stop=98):
        return dict(side=side,entry=100,volume=.01,stop=stop,opened_ms=1000,closed_ms=4000)

    def data(self,rows):
        return np.array(rows,dtype=[("ms","<i8"),("bid","<f8"),("ask","<f8")])

    def test_buy_uses_bid(self):
        d=self.data([(1000,99.9,100),(2000,101,102.5),(4000,98,98.1)])
        p=M["path_metrics"](d,self.trade(),1)
        self.assertAlmostEqual(p["max_favorable_r"],.5)
        self.assertIsNone(p["first_one_r_vn"])

    def test_sell_uses_ask(self):
        d=self.data([(1000,100,100.1),(2000,97.5,99),(4000,101.9,102)])
        p=M["path_metrics"](d,self.trade(-1,102),1)
        self.assertAlmostEqual(p["max_favorable_r"],.5)
        self.assertIsNone(p["first_one_r_vn"])

    def test_after_exit_cannot_change_maximum(self):
        d=self.data([(1000,99.9,100),(2000,101,101.1),(4000,98,98.1),(5000,110,110.1)])
        p=M["path_metrics"](d,self.trade(),1)
        self.assertEqual(p["quotes"],3)
        self.assertAlmostEqual(p["max_favorable_price"],1)

    def test_duplicate_times_preserve_extremes(self):
        d=self.data([(1000,100,100.1),(2000,102,102.1),(2000,97,97.1),(4000,99,99.1)])
        p=M["path_metrics"](d,self.trade(),1)
        self.assertEqual(p["quotes"],4)
        self.assertEqual(p["max_adverse_price"],3)
        self.assertIsNotNone(p["first_one_r_vn"])

    def test_no_fixed_stop_no_invented_r(self):
        d=self.data([(1000,100,100.1),(4000,104,104.1)])
        p=M["path_metrics"](d,self.trade(stop=None),1)
        self.assertIsNone(p["risk_price"])
        self.assertIsNone(p["near_entry_quote_share_percent"])

    def test_context_never_reads_forming_candle(self):
        bars=[dict(known_ms=t,open=100,close=c,high=max(100,c),low=min(100,c)) for t,c in ((60000,101),(120000,90))]
        p=M["context"](bars,90000,1)
        self.assertTrue(p["available"])
        self.assertEqual(p["last_close"],101)

    def test_gap_and_entry_alternations(self):
        d=self.data([(1000,100,100.1),(2000,100.3,100.4),(3000,99.7,99.8),(4000,100.4,100.5)])
        p=M["path_metrics"](d,self.trade(),1)
        self.assertEqual(p["entry_side_alternations"],2)
        self.assertEqual(p["largest_received_gap_ms"],1000)
        self.assertEqual(p["near_entry_quote_share_percent"],100)


if __name__ == "__main__":
    unittest.main()
