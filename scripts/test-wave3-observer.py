"""Tests of the parity checker and the observe-only executable's source closure."""
import hashlib
import importlib.util
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("observer_compare", ROOT / "scripts/compare-wave3-mql5-python.py")
C = importlib.util.module_from_spec(spec)
spec.loader.exec_module(C)


class ComparatorTests(unittest.TestCase):
    def row(self, **fields):
        return dict(signal_id="BUY|2026.01.01|2026.01.02", entry="4400.0", entry_ms="1767225600000", **fields)

    def test_equal_and_float_roundoff(self):
        a = self.row()
        b = dict(a, entry="4400.0000000001")
        self.assertEqual(C.compare([a], [b], ["signal_id"])["matched"], 1)

    def test_price_mismatch(self):
        a = self.row()
        result = C.compare([a], [dict(a, entry="4400.01")], ["signal_id"])
        self.assertEqual(result["mismatched"], 1)
        self.assertEqual(result["field_differences"][0]["field"], "entry")

    def test_one_millisecond_is_not_roundoff(self):
        a = self.row()
        result = C.compare([a], [dict(a, entry_ms="1767225600001")], ["signal_id"])
        self.assertEqual(result["mismatched"], 1)

    def test_discrete_gate_is_exact(self):
        a = self.row(rsi_pass="1")
        self.assertEqual(C.compare([a], [dict(a, rsi_pass="1.00000000001")], ["signal_id"])["mismatched"], 1)

    def test_missing_field(self):
        a = self.row()
        b = dict(a)
        del b["entry_ms"]
        result = C.compare([a], [b], ["signal_id"])
        self.assertEqual(result["field_differences"][0]["mql5"], "<MISSING_FIELD>")

    def test_missing_each_side(self):
        a = self.row()
        b = dict(a, signal_id="SELL|other")
        result = C.compare([a], [b], ["signal_id"])
        self.assertEqual(len(result["missing_python"]), 1)
        self.assertEqual(len(result["missing_mql5"]), 1)

    def test_duplicate_is_exposed(self):
        a = self.row()
        self.assertEqual(len(C.compare([a], [a, a], ["signal_id"])["duplicates"]), 1)

    def test_nan_is_not_equal_to_a_finite_number(self):
        a = self.row()
        self.assertEqual(C.compare([a], [dict(a, entry="nan")], ["signal_id"])["mismatched"], 1)


def observer_sources():
    pending = [ROOT / "mql5/Experts/BotVang/Wave3Observer.mq5"]
    seen = {}
    while pending:
        path = pending.pop().resolve()
        if path in seen:
            continue
        text = path.read_text(encoding="utf-8-sig")
        seen[path] = text
        for bracket, name in re.findall(r'#include\s*([<"])([^>"]+)[>"]', text):
            target = ROOT / "mql5/Include" / name if bracket == "<" else path.parent / name
            pending.append(target)
    return seen


class FreezeTests(unittest.TestCase):
    def test_python_reference_unchanged(self):
        expected = {
            "scripts/wave3_clean_signals.py": "fe42a0420aceedce2bf61acae003d460b531aaf44bf26a954cf36008fd9da06f",
            "scripts/wave3_clean_engine.py": "a0e37bb5b56e2f9196ac1ea7c8311912a7a31608f84102b44000bbb69c80542a",
            "scripts/research-wave3-clean.py": "ad5ada41249a1157b0288583c57d45678a12ee178a0bf461ab36acc2754ef4b4",
        }
        for name, digest in expected.items():
            self.assertEqual(hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), digest, name)

    def test_no_execution_path_or_external_execution(self):
        sources = observer_sources()
        self.assertGreater(len(sources), 10)
        forbidden = re.compile(r"\b(?:OrderSend(?:Async)?|CTrade|PositionOpen|PositionClose|PositionModify|OrderOpen|OrderModify|OrderDelete|WebRequest|ShellExecute\w*)\b|#import")
        for path, text in sources.items():
            code = re.sub(r"//[^\n]*|/\*.*?\*/", "", text, flags=re.S)
            self.assertIsNone(forbidden.search(code), str(path))
        types = (ROOT / "mql5/Include/BotVang/Wave3/Types.mqh").read_text()
        self.assertIn("const bool OBSERVE_ONLY=true;", types)
        self.assertIn("#define WAVE3_OBSERVE_ONLY 1", types)
        ea = (ROOT / "mql5/Experts/BotVang/Wave3Observer.mq5").read_text()
        self.assertNotRegex(ea, r"input\s+(?:bool|int|double)\s+")

    def test_tags_cannot_reject(self):
        filters = (ROOT / "mql5/Include/BotVang/Wave3/Filters.mqh").read_text()
        engine = (ROOT / "mql5/Include/BotVang/Wave3/Engine.mqh").read_text()
        self.assertNotRegex(filters + engine, r"\.(?:b2|v2|pullback_ratio|breakout_ratio)\b")


if __name__ == "__main__":
    unittest.main(verbosity=2)
