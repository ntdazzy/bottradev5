"""Check upgrade identity/state continuity without starting MT5 or creating approvals."""
import copy
import importlib.util
import json
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location("author_qualification", Path(__file__).with_name("qualify-author-demo.py"))
Q = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(Q)


class QualificationTests(unittest.TestCase):
    def setUp(self):
        self.identity = dict(asset="Btc", last4=6616, account_key="fixture", symbol="BTCUSD")
        base = Q.ROOT / "mql5/Include/BotVang"
        self.sources = {str(base/"AuthorPortfolio"/name): name for name in ("Contract.mqh", "Catalogue.mqh", "Sources.mqh")}
        self.sources[str(base/"AuthorCandidates/Reversal123.mqh")] = "unchanged-equations"
        self.previous = dict(status="DEMO_MECHANICS_VERIFIED", **self.identity, lot=.01,
                             start_balance=800.26, sources=copy.deepcopy(self.sources))

    def test_original_session_balance_preserved(self):
        self.assertEqual(Q.continuation_balance(self.previous, self.identity, self.sources), 800.26)

    def test_every_identity_field_required(self):
        for key in self.identity:
            with self.subTest(key=key):
                changed = dict(self.identity, **{key: "different"})
                with self.assertRaises(AssertionError):
                    Q.continuation_balance(self.previous, changed, self.sources)

    def test_wrong_lot_or_unverified_previous_refused(self):
        for field, value in (("lot", .02), ("status", "NOT_VERIFIED")):
            with self.subTest(field=field):
                previous = dict(self.previous, **{field: value})
                with self.assertRaises(AssertionError):
                    Q.continuation_balance(previous, self.identity, self.sources)

    def test_changed_contract_catalogue_routing_and_equations_refused(self):
        for key in self.sources:
            with self.subTest(path=key):
                changed = dict(self.sources, **{key: "changed"})
                with self.assertRaises(AssertionError):
                    Q.continuation_balance(self.previous, self.identity, changed)

    def test_missing_contract_refused(self):
        self.previous["sources"] = {}
        with self.assertRaises(AssertionError):
            Q.continuation_balance(self.previous, self.identity, self.sources)

    def test_invalid_original_balance_refused(self):
        for value in (0, -1, float("nan"), float("inf")):
            with self.subTest(value=value):
                previous = dict(self.previous, start_balance=value)
                with self.assertRaises(AssertionError):
                    Q.continuation_balance(previous, self.identity, self.sources)

    def test_receipt_names_stay_inside_workspace(self):
        self.assertEqual(Q.receipt_path(Q.ROOT, "qualification-btc-v3"), Q.ROOT/"qualification-btc-v3.json")
        for name in ("", "../old", "a/b", "a\\b", "C:old", "a.json", "a"*81):
            with self.subTest(name=name), self.assertRaises(AssertionError):
                Q.receipt_path(Q.ROOT, name)

    def test_actual_review_is_compatible_with_existing_session(self):
        work = Q.ROOT/"local/author-portfolio-20261011"
        previous = json.loads((work/"qualification-btc.json").read_text(encoding="utf-8-sig"))
        reviewed = json.loads((work/"review-current-v3.json").read_text(encoding="utf-8-sig"))
        identity = {key: previous[key] for key in self.identity}
        self.assertEqual(Q.continuation_balance(previous, identity, reviewed["sources"]), previous["start_balance"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
