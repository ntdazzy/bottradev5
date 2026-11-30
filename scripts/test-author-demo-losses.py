"""Regression checks against the captured real twelve-trade case, never live orders."""
import base64
import copy
import importlib.util
import json
import unittest
from decimal import Decimal
from pathlib import Path

spec = importlib.util.spec_from_file_location("loss_audit", Path(__file__).with_name("audit-author-demo-losses.py"))
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


class LossAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.events = audit.csv_rows(audit.WORK / "portfolio135_btc_stop_v1/old-events-snapshot.csv")
        rows = audit.csv_rows(audit.COMMON / "probes/portfolio136_btc_audit_v1.csv")
        cls.deals = [json.loads(base64.b64decode(r["value"]), parse_float=Decimal) for r in rows if r["key"] == "owned_deal_b64"]
        cls.definitions = {d["id"]: d for d in audit.read_json(audit.WORK / "code-isolation.json")["catalogue"]}
        folder = audit.COMMON / "audits/portfolio136_execution_v1"
        cls.details, cls.bars = audit.csv_rows(folder / "deals.csv"), audit.csv_rows(folder / "bars.csv")
        cls.meta = {r["key"]: r["value"] for r in audit.csv_rows(folder / "meta.csv")}

    def result(self, events=None, deals=None):
        return audit.audit(events if events is not None else self.events, deals if deals is not None else self.deals,
                           self.definitions, Decimal(".01"))

    def test_real_money_and_overlap(self):
        result = self.result()
        self.assertEqual(result["total"]["net"], Decimal("-5.72"))
        self.assertEqual(result["total"]["costs"], Decimal("-1.05"))
        self.assertEqual(result["by_side"]["sell"]["net"], Decimal("-14.31"))
        self.assertEqual(result["by_side"]["buy"]["net"], Decimal("8.59"))
        self.assertEqual(len(result["near_stop_overlaps"]), 1)
        self.assertEqual(result["ledger_only_probe"]["kept"]["net"], Decimal("-3.19"))

    def test_server_exit_not_mislabeled_as_expert_slippage(self):
        result = self.result()
        audit.execution_details(result, self.details, self.bars, self.meta)
        self.assertEqual(result["execution_checks"]["server_stop_exits"], 7)
        self.assertEqual(result["execution_checks"]["server_target_exits"], 3)
        self.assertEqual(result["execution_checks"]["expert_exits"], 2)
        self.assertEqual(result["execution_checks"]["adverse_stop_fills"], 2)
        self.assertLess(abs(result["execution_checks"]["adverse_stop_fill_cost_usd"] - Decimal(".4521")), audit.EPS)
        for trade in result["trades"]:
            if trade["broker_exit_reason"] != "DEAL_REASON_EXPERT":
                self.assertIsNone(trade["expert_close_adverse_price_vs_logged_quote"])

    def test_wrong_stop_and_target_refused(self):
        for key in ("stop", "target"):
            changed = copy.deepcopy(self.events)
            row = next(r for r in changed if r["event"] == "BROKER_FILLED" and r["stop"])
            row[key] = str(Decimal(row[key]) + 1)
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.result(events=changed)

    def test_wrong_broker_net_refused(self):
        changed = copy.deepcopy(self.deals)
        position = self.result()["trades"][0]["position"]
        row = next(d for d in changed if str(d["position"]) == position)
        row["commission"] -= 1
        with self.assertRaises(ValueError):
            self.result(deals=changed)

    def test_duplicate_deal_or_request_refused(self):
        with self.assertRaises(ValueError):
            self.result(deals=self.deals + [self.deals[0]])
        row = next(r for r in self.events if r["event"] == "REQUEST_INTENT" and r["action"] == "0")
        with self.assertRaises(ValueError):
            self.result(events=self.events + [row])

    def test_request_before_knowledge_refused(self):
        changed = copy.deepcopy(self.events)
        row = next(r for r in changed if r["event"] == "REQUEST_INTENT" and r["action"] == "0")
        row["quote_ms"] = str(int(row["known_ms"]) - 1)
        with self.assertRaises(ValueError):
            self.result(events=changed)

    def test_server_stop_difference_refused(self):
        changed = copy.deepcopy(self.details)
        row = next(d for d in changed if d["reason"] == "DEAL_REASON_SL")
        row["sl"] = str(Decimal(row["sl"]) + 1)
        with self.assertRaises(ValueError):
            audit.execution_details(self.result(), changed, self.bars, self.meta)

    def test_bid_candles_not_used_as_exact_ask_profit(self):
        result = self.result()
        audit.execution_details(result, self.details, self.bars, self.meta)
        self.assertTrue(all(t["whole_m1_complete"] for t in result["trades"]))
        with self.assertRaises(ValueError):
            audit.execution_details(self.result(), self.details, self.bars, {**self.meta, "chart_mode": "SYMBOL_CHART_MODE_LAST"})

    def test_partial_minutes_not_included(self):
        result = self.result()
        first = result["trades"][0]
        changed = copy.deepcopy(self.bars)
        row = next(b for b in changed if int(b["opened_ms"]) <= first["opened_ms"] < int(b["known_ms"]))
        row["high"] = "1000000"
        audit.execution_details(result, self.details, changed, self.meta)
        original = self.result()
        audit.execution_details(original, self.details, self.bars, self.meta)
        self.assertEqual(result["trades"][0]["max_favorable_bid_only"], original["trades"][0]["max_favorable_bid_only"])

    def test_missing_inside_bar_is_not_full_path(self):
        result = self.result()
        first = result["trades"][0]
        remove = next(b for b in self.bars if first["opened_ms"] < int(b["opened_ms"]) < int(b["known_ms"]) < first["closed_ms"])
        audit.execution_details(result, self.details, [b for b in self.bars if b is not remove], self.meta)
        self.assertFalse(first["whole_m1_complete"])
        self.assertIsNone(first["max_favorable_bid_only"])

    def test_overlap_does_not_select_by_losing_outcome(self):
        changed_events, changed_deals = copy.deepcopy(self.events), copy.deepcopy(self.deals)
        result = self.result()
        dropped = result["ledger_only_probe"]["dropped"][0]
        trade = next(t for t in result["trades"] if t["token"] == dropped)
        row = next(r for r in changed_events if r["token"] == dropped and r["event"] == "BROKER_SETTLED")
        own = [d for d in changed_deals if str(d["position"]) == trade["position"]]
        own[0]["commission"] += Decimal("10")
        row["detail"] = "net_including_broker_costs=" + str(trade["net"] + 10)
        self.assertEqual(self.result(changed_events, changed_deals)["ledger_only_probe"]["dropped"], [dropped])


if __name__ == "__main__":
    unittest.main(verbosity=2)
