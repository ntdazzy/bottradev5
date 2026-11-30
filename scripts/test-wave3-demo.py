"""Static boundary checks supplement the native MQL5 execution tests."""
import hashlib
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]


def code(path):
    text = path.read_text(encoding="utf-8-sig")
    return re.sub(r"//[^\n]*|/\*.*?\*/", "", text, flags=re.S)


class DemoSafety(unittest.TestCase):
    def test_frozen_signal_sources_unchanged(self):
        frozen = json.loads((ROOT / "docs/research/51-wave3-forward-build-v2.json").read_text())
        for name, digest in frozen["source_files"].items():
            if name == "mql5/Include/BotVang/Wave3/Management.mqh":
                continue  # User-authorized H50 payout; default H70 is separately checked in MQL5.
            self.assertEqual(hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), digest, name)

    def test_default_is_observe_and_one_basket(self):
        source = code(ROOT / "mql5/Experts/BotVang/Wave3DemoExecutor.mq5")
        self.assertIn("ExecutionMode=EXEC_OBSERVE_ONLY", source)
        self.assertIn("RiskPercent=0.25", source)
        self.assertIn("MaxConcurrentBasket=1", source)
        self.assertIn("MaxNewBasketPerDay=5", source)
        self.assertIn("MaxConcurrentBasket!=1", source)

    def test_one_send_site_no_async_or_high_level_trade_library(self):
        files = [ROOT / "mql5/Experts/BotVang/Wave3DemoExecutor.mq5", *list((ROOT / "mql5/Include/BotVang/Wave3Demo").glob("*.mqh"))]
        sites = []
        for path in files:
            text = code(path)
            if re.search(r"\bOrderSend\s*\(", text):
                sites.append(path.name)
            self.assertNotRegex(text, r"\bOrderSendAsync\b|\bCTrade\b|#import")
        self.assertEqual(sites, ["Broker.mqh"])

    def test_actual_account_rechecked_at_dispatch_no_tester_bypass(self):
        source = code(ROOT / "mql5/Include/BotVang/Wave3Demo/Broker.mqh")
        send = source.index("OrderSend(request,result)")
        self.assertIn("W3DemoPermission(mode,AccountInfoInteger(ACCOUNT_TRADE_MODE))", source[send - 300:send])
        self.assertNotIn("MQL_TESTER", source)
        types = code(ROOT / "mql5/Include/BotVang/Wave3Demo/Types.mqh")
        self.assertIn("mode==EXEC_DEMO_AUTO && account_mode==ACCOUNT_TRADE_MODE_DEMO", types)

    def test_market_only_with_attached_initial_stop(self):
        source = code(ROOT / "mql5/Include/BotVang/Wave3Demo/Broker.mqh")
        self.assertIn("request.sl=action.sl", source)
        self.assertNotIn("TRADE_ACTION_PENDING", source)
        self.assertIn("SYMBOL_ORDER_SL", source)

    def test_no_strategy_thresholds_reimplemented(self):
        source = "\n".join(code(p) for p in (ROOT / "mql5/Include/BotVang/Wave3Demo").glob("*.mqh"))
        self.assertNotRegex(source, r"\biRSI\s*\(|\biMA\s*\(|\biBands\s*\(")
        runtime = code(ROOT / "mql5/Include/BotVang/Wave3Demo/Runtime.mqh")
        self.assertIn("engine.Bars(q,sim_journal)", runtime)
        self.assertIn("engine.Quote(q,sim_journal)", runtime)


if __name__ == "__main__":
    unittest.main(verbosity=2)
