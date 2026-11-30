"""Pool frozen119 records with the checked118 valuation, including immediate stops."""
import hashlib
import json
import runpy
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
BASE = REPO / "local/luxalgo-research-20261009/exit-transfer-v1"
BOOK = REPO / "local/luxalgo-research-20261010/focused-candidates-v1/result.json"
OUT = REPO / "local/author-demo-20261010/portfolio-v2"
GIMMEE = REPO / "local/luxalgo-research-20261010/classic-bar-setups-v1"


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    assert digest(BOOK) == "c35a7006e32513b128c4d960476907fb5428bbfa05d5890ba27027476005c9dc"
    assert digest(BASE / "measure.py") == "31eecb46e7ab71dae5b7f4d5703969fcfcf1d5d9ffa7523086ff0370e3fd0bbf"
    assert digest(BASE / "verify-money.py") == "38b3b1e738eef7043ee14e29d47333873d055b3b17aa923bf62183ee6d3133ab"
    assert digest(BASE / "data/receipt.json") == "82db243867a2c6d763b5afe21f7f557a048c510dbf08e896ba8f9dc686259c6b"
    assert not OUT.exists(), "Do not overwrite evidence"
    core = runpy.run_path(str(BASE / "measure.py"), run_name="frozen_money")
    assert digest(GIMMEE / "measure-gimmee.py") == "d4aa5f1cc231439955528ddd7deffe75b3b1e14b837d8c9ede55d620b0d977ca"
    assert digest(GIMMEE / "verify-money-gimmee.py") == "2af8624b023ea952dfd7f31c69c652f5ca4fffe9beecd18360bfc072538528e5"
    valuation = runpy.run_path(str(GIMMEE / "measure-gimmee.py"), run_name="checked_pending_money")
    checker = runpy.run_path(str(GIMMEE / "verify-money-gimmee.py"), run_name="independent_pending_money")
    lock = json.loads((REPO / "docs/research/97-exit-transfer-lock.json").read_text())
    book = json.loads(BOOK.read_text())
    receipt = json.loads((BASE / "data/receipt.json").read_text())
    membership = [{"id": c["id"], "symbol": c["symbol"], "minutes": c["minutes"], "template": c["template"]} for c in book["candidates"]]
    OUT.mkdir(parents=True)
    (OUT / "membership-before-joint.json").write_text(json.dumps({"members": membership, "joint_results_opened": False,
        "individual_results_already_known": True, "is_blind_validation": False}, indent=2), encoding="utf-8")
    results = []
    for symbol in ("XAUUSDm", "BTCUSDm"):
        market = next(r for r in receipt["datasets"] if r["symbol"] == symbol)
        assert digest(market["quote_path"]) == market["quotes_sha256"]
        data = np.load(market["quote_path"], mmap_mode="r", allow_pickle=False)
        quotes = core["Quotes"](data)
        for phase in ("training", "validation"):
            trades, inputs = [], []
            for candidate in book["candidates"]:
                if candidate["symbol"] != symbol:
                    continue
                source = next(p for p in candidate["phases"] if p["phase"] == phase)
                assert digest(source["file"]) == source["file_sha256"]
                detail = json.loads(Path(source["file"]).read_text())
                trades.extend({**t, "method": candidate["id"]} for t in detail["trades"])
                inputs.append(source)
            trades.sort(key=lambda t: (t["entry_index"], t["method"]))
            start, stop = (core["ms"](lock[f"{phase}_{suffix}"]) for suffix in ("from_local", "to_exclusive_local"))
            money = valuation["ledger"](quotes, trades, start, stop, market["spec"], [.01])
            evidence = {"symbol": symbol, "phase": phase, "trades": trades, "money": money,
                        "inputs": inputs, "members": [r for r in membership if r["symbol"] == symbol]}
            checker["check_cash"](data, evidence, start, stop, market["spec"])
            assert abs(money[0]["equity_change_usd"] - sum(p["profit_usd"] for p in inputs)) < 1e-7
            path = OUT / f"{symbol}_{phase}.json"
            path.write_text(json.dumps(evidence, indent=2, allow_nan=False), encoding="utf-8")
            row = {"symbol": symbol, "phase": phase, **{k: v for k, v in money[0].items() if k != "daily"},
                   "file_sha256": digest(path), "independent_checked_counts": [len(trades), len(money)]}
            results.append(row)
            print(json.dumps(row), flush=True)
    result = {"status": "FOCUSED_PORTFOLIO_VALUATION_INDEPENDENTLY_CHECKED", "results": results,
              "input_book_sha256": digest(BOOK), "script_sha256": digest(__file__), "capital_per_asset_usd": 200,
              "is_blind_validation": False, "actual_broker_execution_verified": False, "no_new_trades_or_changed_exits": True}
    (OUT / "verification.json").write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")


if __name__ == "__main__":
    main()
