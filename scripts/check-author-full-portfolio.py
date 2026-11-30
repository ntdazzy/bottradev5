"""Remeasure frozen source records under one historical200USD capital per asset."""
import hashlib
import json
import runpy
from pathlib import Path

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT/"local/author-portfolio-20261011"
BASE=ROOT/"local/luxalgo-research-20261009/exit-transfer-v1"
GIMMEE=ROOT/"local/luxalgo-research-20261010/classic-bar-setups-v1"


def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p): return json.loads(Path(p).read_text(encoding="utf-8-sig"))


def main():
    frozen=WORK/"membership-before-joint-results.json"
    assert sha(frozen)==(WORK/"membership-before-joint-results.sha256").read_text().strip()
    membership=read(frozen); assert not membership["new_shared_outcomes_opened"]
    assert sha(BASE/"measure.py")=="31eecb46e7ab71dae5b7f4d5703969fcfcf1d5d9ffa7523086ff0370e3fd0bbf"
    assert sha(GIMMEE/"measure-gimmee.py")=="d4aa5f1cc231439955528ddd7deffe75b3b1e14b837d8c9ede55d620b0d977ca"
    assert sha(GIMMEE/"verify-money-gimmee.py")=="2af8624b023ea952dfd7f31c69c652f5ca4fffe9beecd18360bfc072538528e5"
    core=runpy.run_path(str(BASE/"measure.py"),run_name="frozen_quotes")
    cash=runpy.run_path(str(GIMMEE/"measure-gimmee.py"),run_name="unchanged_generic_cash")
    audit=runpy.run_path(str(GIMMEE/"verify-money-gimmee.py"),run_name="independent_generic_cash")
    output=WORK/"shared-results-v1"; assert not output.exists(); output.mkdir()
    market_receipt=read(BASE/"data/receipt.json"); lock=read(ROOT/"docs/research/97-exit-transfer-lock.json"); results=[]
    for symbol in ("XAUUSDm","BTCUSDm"):
        market=next(m for m in market_receipt["datasets"] if m["symbol"]==symbol)
        assert sha(market["quote_path"])==market["quotes_sha256"]
        values=np.load(market["quote_path"],mmap_mode="r",allow_pickle=False); q=core["Quotes"](values)
        members=[m for m in membership["members"] if m["symbol"]==symbol]
        for phase in ("training","validation"):
            trades=[]; inputs=[]
            for m in members:
                s=next(r for r in m["source_records"] if r["phase"]==phase)
                assert sha(s["path"])==s["sha256"]
                d=read(s["path"]); name=f"{m['source']}:m{m['minutes']}:{m['target']}"
                trades.extend({**t,"method":name} for t in d["trades"]); inputs.append(s)
            trades.sort(key=lambda t:(t["entry_index"],t["method"]))
            start=core["ms"](lock[f"{phase}_from_local"]); stop=core["ms"](lock[f"{phase}_to_exclusive_local"])
            money=cash["ledger"](q,trades,start,stop,market["spec"],[.01])
            detail={"symbol":symbol,"phase":phase,"trades":trades,"money":money,"members":[(m["source"],m["minutes"],m["target"]) for m in members],"inputs":inputs}
            audit["check_cash"](values,detail,start,stop,market["spec"])
            assert abs(money[0]["equity_change_usd"]-sum(s["money"]["equity_change_usd"] for s in inputs))<1e-7
            file=output/f"{symbol}_{phase}.json"; file.write_text(json.dumps(detail,indent=2,allow_nan=False),encoding="utf-8")
            r={"symbol":symbol,"phase":phase,"members":len(members),"file_sha256":sha(file),**{k:v for k,v in money[0].items() if k!="daily"}}
            results.append(r); print(json.dumps(r),flush=True)
    result={"status":"FROZEN_FULL_MEMBERSHIP_SHARED_CASH_INDEPENDENTLY_CHECKED","results":results,"membership_sha256":sha(frozen),
            "script_sha256":sha(Path(__file__)),"source_entry_exit_prices_unchanged":True,"no_profit_forecast_or_demo_result":True,
            "capital_per_asset_usd":200,"current_demo_capital_not_replaced_with200":True,"new_broker_execution_verified":False}
    (output/"verification.json").write_text(json.dumps(result,indent=2,allow_nan=False),encoding="utf-8")


if __name__=="__main__": main()
