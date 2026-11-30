"""Every exported state/trigger/stop is checked against frozen original-source observations."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "local/author-candidates-20261010"


def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def read_csv(p):
    with p.open(encoding="utf-8-sig", newline="") as f: return list(csv.DictReader(f))
def equal(a,b):
    a=float(a) if a else math.nan; b=float(b) if b else math.nan
    return (math.isnan(a) and math.isnan(b)) or (math.isfinite(a) and math.isfinite(b) and abs(a-b)<=1e-9)


def main():
    p=argparse.ArgumentParser(); p.add_argument("--run",required=True); args=p.parse_args()
    folder=WORK/args.run; output=folder/"verification.json"; assert not output.exists()
    prepared=json.loads((folder/"prepared.json").read_text()); results=[]; all_pass=True
    for case in prepared["cases"]:
        reference=Path(case["reference"]); raw=Path(case["input"]); out=Path(case["output"]); prefix=Path(case["prefix_output"])
        assert sha(reference)==case["reference_sha256"] and sha(raw)==case["input_sha256"]
        actual,expected,partial=read_csv(out),read_csv(reference),read_csv(prefix)
        assert len(actual)==len(expected)==case["bars"] and len(partial)==case["prefix_bars"]
        assert 30<len(partial)<len(actual)*.5,"A prefix must remove a substantial later period"
        problems=[]
        for field in actual[0]:
            bad=[i for i,(a,b) in enumerate(zip(actual,expected)) if field not in b or not equal(a[field],b[field])]
            if bad: problems.append({"field":field,"count":len(bad),"first":bad[:10]})
        assert partial==actual[:len(partial)],"A shorter run changed earlier values"
        row={"kind":case["kind"],"symbol":case["symbol"],"minutes":case["minutes"],"bars":len(actual),"columns":len(actual[0]),
             "signals":sum(int(r.get("buy",r.get("bull","0")))+int(r.get("sell",r.get("bear","0"))) for r in actual),"prefix_bars":len(partial),"prefix_exact":True,
             "matched":not problems,"problems":problems,"output_sha256":sha(out),"reference_sha256":sha(reference)}
        results.append(row); all_pass &= not problems; print(json.dumps(row),flush=True)
    result={"status":"ALL_CANDIDATE_SOURCE_STATES_MATCH" if all_pass else "FAILED_NO_INTEGRATION", "cases":results,
            "bars_evaluated":sum(r["bars"] for r in results),"prepared_sha256":sha(folder/"prepared.json"),
            "new_profit_or_live_trading_claimed":False,"sources_changed":False,"july_data_used":False}
    output.write_text(json.dumps(result,indent=2,allow_nan=False),encoding="utf-8")
    if not all_pass: raise SystemExit(1)


if __name__ == "__main__": main()
