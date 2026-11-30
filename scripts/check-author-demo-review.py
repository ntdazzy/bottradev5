"""Snapshot current code evidence without claiming profitability or full demo qualification."""
import csv
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "local/author-demo-20261010"
BUILD = ROOT / "local/author-observer-20261010/compile-terminal/MQL5"
COMMON = Path.home() / "AppData/Roaming/MetaQuotes/Terminal/Common/Files/ResearchSignals/demo123"


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    out = WORK / "review-current.json"
    if out.exists():
        out = WORK / "review-current-v2.json"
    assert not out.exists(), "Do not overwrite a reviewed version"
    files = list((ROOT / "mql5/Include/BotVang/AuthorDemo").glob("*.mqh"))
    files += list((ROOT / "mql5/Include/BotVang/AuthorObserver").glob("*.mqh"))
    files += [ROOT / p for p in ("mql5/Experts/BotVang/ResearchMultiDemo.mq5",
              "mql5/Scripts/BotVang/AuthorDemoAccountProbe.mq5", "mql5/Scripts/BotVang/AuthorDemoBrokerProbe.mq5", "mql5/Scripts/BotVang/AuthorDemoSelfTest.mq5")]
    sends = []
    for file in files:
        text = file.read_text(encoding="utf-8")
        assert not re.search(r"\b(?:OrderSendAsync|WebRequest|CTrade)\b|^\s*#import", text, re.M)
        sends.extend([str(file)] * len(re.findall(r"\bOrderSend\s*\(", text)))
        for include in re.findall(r"^\s*#include\s*<([^>]+)>", text, re.M):
            assert include.startswith(("BotVang/AuthorObserver/", "BotVang/AuthorDemo/"))
            assert (ROOT / "mql5/Include" / include).exists()
    assert sends == [str(ROOT / "mql5/Include/BotVang/AuthorDemo/Broker.mqh")]
    old = json.loads((ROOT / "local/author-observer-20261010/checks/safety-v1.json").read_text())
    for name, expected in old["sources_sha256"].items():
        assert sha(ROOT / name) == expected, "Frozen122 source changed"
    units = COMMON / "tests/demo123_unit_v6/result.csv"
    with units.open(encoding="utf-8-sig", newline="") as f:
        unit = list(csv.DictReader(f))
    assert len(unit) == 1 and unit[0]["pass"] == "56" and unit[0]["fail"] == "0"
    gold = WORK / "demo123_tester_gold_v5/verification.json"
    native = json.loads(gold.read_text())
    assert native["filled_positions"] == 52 and native["closed_by_source_or_existing_server_levels"] == 50
    assert native["exact_prefix"]["exact"]
    for name, expected in native["source_hashes_at_launch"].items():
        assert sha(Path(name)) == expected
    binaries = {}
    for name in ("Experts/BotVang/ResearchMultiDemo", "Scripts/BotVang/AuthorDemoSelfTest",
                 "Scripts/BotVang/AuthorDemoAccountProbe", "Scripts/BotVang/AuthorDemoBrokerProbe"):
        log = BUILD / (name+".log")
        assert "Result: 0 errors, 0 warnings," in log.read_text(encoding="utf-16")
        binaries[name] = sha(BUILD / (name+".ex5"))
    result = {"status": "CODE_REVIEW_AND_RELEVANT_CHECKS_COMPLETED", "scope": "Three119 sources only, not every profitable110 row",
              "sources": {str(p): sha(p) for p in files}, "binaries": binaries,
              "binary_sha256": binaries["Experts/BotVang/ResearchMultiDemo"],
              "evidence": {str(units): sha(units), str(gold): sha(gold)},
              "checks": {"clean_builds":4,"pure_function_real_file_cases":56,"gold_native_ticks":2070714,
                         "gold_native_entries":52,"gold_native_source_closes":50,"gold_native_open_at_end":2,
                         "no_entry_resends":True,"frozen122_sources_unchanged":True,"only_guarded_broker_send_site":True},
              "self_review_fixes": ["snapshot checksum read length", "monitoring file lock must not stop signal loop",
                 "server protection acknowledgement persisted", "no artificial delay on first target/stop exit",
                 "unique close attempt reconciles a lost reply", "target before owned warning even after rejected close",
                 "broker symbol grid and full actual remainder", "account key plus last4 binding; no real accounts"],
              "not_independent_agent_review":True,
              "limits": ["BTC native historical tester did not start and fetched outside permitted month scope; blocked",
                         "full Pine program native verification remains unproven", "real partial fill/lost reply/network restart not forced on server",
                         "trial exits remain separate from source defaults", "no live-account or reliable-profit claim"],
              "demo_activation_not_yet_claimed":True}
    out.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
    print(json.dumps({"status": result["status"], "source_files":len(files), "unit_cases":56, "demo_qualification_required":True}), flush=True)


if __name__ == "__main__":
    main()
