"""Compare completed native exports to frozen original-source observations."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
READ=lambda p:json.loads(p.read_text(encoding="utf-8-sig"))
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def rows(p):
    with p.open(newline="",encoding="utf-8-sig") as f:return list(csv.DictReader(f))

def main():
    parser=argparse.ArgumentParser();parser.add_argument("--run",required=True);args=parser.parse_args()
    assert args.run.replace("_","").isalnum()
    folder=ROOT/"local/author-observer-20261010/checks"/args.run
    prepared=READ(folder/"prepared.json");launch=READ(folder/"launch.json")
    for name,expected in launch["sources"].items():assert sha(Path(name))==expected,("source_changed",name)
    assert launch["no_orders"] is True and prepared["new_money"] is False
    assert sha(Path(prepared["manifest"]))==prepared["manifest_sha256"]
    checks=[];problems=[];native_bars=0;signals=0
    integers={"known","seq","buy","sell","false_break","warning_owner","state","direction"}
    for case in prepared["cases"]:
        for key in ("input","reference","expected"):assert sha(Path(case[key]))==case[key+"_sha256"]
        actual=rows(Path(case["output"]));expected=rows(Path(case["expected"]))
        assert len(actual)==len(expected)==case["bars"]
        mismatches=[]
        for n,(got,want) in enumerate(zip(actual,expected,strict=True)):
            assert got.keys()==want.keys()
            for key in got:
                a,b=got[key],want[key]
                good=a==b if a=="" or b=="" else float(a)==float(b) if key in integers else math.isclose(float(a),float(b),rel_tol=0,abs_tol=1e-9)
                if not good and len(mismatches)<15:mismatches.append({"row":n,"field":key,"native":a,"reference":b})
        if mismatches:problems.append({"case":Path(case["output"]).name,"mismatches":mismatches})
        count=sum(int(float(r["buy"]))+int(float(r["sell"])) for r in actual)
        assert count==case["signals"],("signal_count",case["kind"],case["symbol"],case["minutes"],count,case["signals"])
        prefix=True
        if "prefix_output" in case:
            small=rows(Path(case["prefix_output"]));prefix=small==actual[:case["prefix_bars"]]
            assert len(small)==case["prefix_bars"] and prefix
        native_bars+=len(actual);signals+=count
        check={"kind":case["kind"],"symbol":case["symbol"],"minutes":case["minutes"],"bars":len(actual),"signals":count,
               "all_fields_match":not mismatches,"prefix_match":prefix,"output_sha256":sha(Path(case["output"]))}
        checks.append(check);print(json.dumps(check),flush=True)
    result={"status":"ALL_NATIVE_OBSERVER_SOURCE_FIELDS_MATCH" if not problems else "FAILED_NO_DEPLOYMENT",
            "cases":len(checks),"native_bars":native_bars,"signals":signals,"checks":checks,"problems":problems,
            "prepared_sha256":sha(folder/"prepared.json"),"launch_sha256":sha(folder/"launch.json"),"verifier_sha256":sha(Path(__file__)),
            "trade_orders_enabled":False,"new_money_computed":False,"native_tradingview_or_broker_account_parity_claimed":False}
    with (folder/"verification.json").open("x") as f:json.dump(result,f,indent=2,allow_nan=False)
    assert len(checks)==24 and not problems,problems
    print(json.dumps({k:v for k,v in result.items() if k not in ("checks","problems")}),flush=True)

if __name__=="__main__":main()
