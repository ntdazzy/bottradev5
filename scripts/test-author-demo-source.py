"""Detect missing, extra, mistimed and mispriced archived source signals."""
import copy
import runpy
import unittest
from pathlib import Path

MODULE = runpy.run_path(str(Path(__file__).with_name("check-author-demo-source.py")), run_name="source_tests")
DEF = {"id": 8, "name": "sample", "stop_mode": 0, "target_mode": 2}
REFERENCE = [{"closeTime": 100, "seq": 1500, "buy": 1, "sell": 0,
              "entry": 101, "atr14": 2, "stop": 98, "target": 105}]
EVENT = {"event": "SOURCE_SIGNAL", "provider": "sample", "known_ms": "100", "side": "1",
         "seq": "1500", "source_entry": "101", "atr": "2", "stop": "98", "target": "105", "quote_ms": "101"}


class SourceTest(unittest.TestCase):
    def test_exact_matches(self):
        self.assertEqual(MODULE["compare_logged"]([EVENT], DEF, REFERENCE, 99), (1, []))

    def test_bad_fields_detected(self):
        for key in ("seq", "source_entry", "atr", "stop", "target"):
            event = dict(EVENT); event[key] = "999"
            self.assertTrue(MODULE["compare_logged"]([event], DEF, REFERENCE, 99)[1], key)

    def test_before_known_detected(self):
        self.assertEqual(MODULE["compare_logged"]([{**EVENT, "quote_ms": "99"}], DEF, REFERENCE, 99)[1][0]["field"], "before_known")

    def test_missing_extra_duplicate(self):
        for events in ([], [EVENT, EVENT], [{**EVENT, "known_ms": "101"}]):
            self.assertTrue(MODULE["compare_logged"](events, DEF, REFERENCE, 99)[1])

    def test_warmup_markers_not_counted_as_live(self):
        self.assertEqual(MODULE["compare_logged"]([], DEF, REFERENCE, 100), (0, []))

    def test_source_does_not_get_mutated(self):
        before = copy.deepcopy((EVENT, REFERENCE))
        MODULE["compare_logged"]([EVENT], DEF, REFERENCE, 99)
        self.assertEqual((EVENT, REFERENCE), before)

    def test_nan_not_equal_to_real_price(self):
        self.assertTrue(MODULE["same"]("", None))
        self.assertFalse(MODULE["same"]("", 100))
        self.assertFalse(MODULE["same"](float("inf"), float("inf")))


if __name__ == "__main__":
    unittest.main()
