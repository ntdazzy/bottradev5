"""Prepare immutable raw-bar inputs and original-source observations, no new PnL."""
import argparse
import csv
import hashlib
import json
import os
import runpy
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/"local/luxalgo-research-20261009/exit-transfer-v1"
WORK=ROOT/"local/author-observer-20261010"
LOCK=ROOT/"docs/research/122-author-observer-lock.json"
READ=lambda p:json.loads(p.read_text(encoding="utf-8"))
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def main():
    parser=argparse.ArgumentParser();parser.add_argument("--run",required=True);args=parser.parse_args()
    assert args.run.replace("_","").isalnum() and len(args.run)<64
    assert sha(LOCK)==LOCK.with_suffix(".sha256").read_text().strip()
    assert sha(BASE/"data/receipt.json")=="82db243867a2c6d763b5afe21f7f557a048c510dbf08e896ba8f9dc686259c6b"
    for source in READ(LOCK)["sources"]:assert sha(ROOT/source["path"])==source["sha256"]
    core=runpy.run_path(str(BASE/"measure.py"),run_name="observer_atr_reference")
    assert sha(BASE/"measure.py")=="31eecb46e7ab71dae5b7f4d5703969fcfcf1d5d9ffa7523086ff0370e3fd0bbf"
    folders={"gimmee":ROOT/"local/luxalgo-research-20261010/classic-bar-setups-v1/signals-export-v2",
             "threebar":ROOT/"local/luxalgo-research-20261009/exit-transfer-batch-v4/signals-export-v1",
             "channel":ROOT/"local/luxalgo-research-20261010/channel-continuation-v1/signals-export-v1"}
    records=WORK/"checks"/args.run;assert not records.exists();records.mkdir(parents=True)
    common=Path(os.environ["APPDATA"])/"MetaQuotes/Terminal/Common/Files"
    native=common/"ResearchSignals/checks"/args.run;assert not native.exists();native.mkdir(parents=True)
    fields=["known","seq","buy","sell","false_break","warning_owner","state","direction","atr14","entry","stop","target","basis","deviation","adx"]
    manifest=[];receipts=[]
    for market in READ(BASE/"data/receipt.json")["datasets"]:
        bars_path=Path(market["path"]);assert sha(bars_path)==market["sha256"]
        bars=READ(bars_path);atr=core["atr14"](bars);stem=f"{market['symbol']}_m{market['minutes']}"
        input=native/(stem+".csv")
        with input.open("x",newline="") as f:
            writer=csv.DictWriter(f,fieldnames=["openTime","closeTime","open","high","low","close","volume"]);writer.writeheader();writer.writerows(bars)
        for kind,folder in folders.items():
            receipt=READ(folder/"receipt.json")
            if kind=="threebar":item=next(x for x in receipt["datasets"] if x.get("id")=="three-bar-reversal" and x["symbol"]==market["symbol"] and x["minutes"]==market["minutes"])
            else:item=next(x for x in receipt["datasets"] if x["symbol"]==market["symbol"] and x["minutes"]==market["minutes"])
            tape=Path(item["path"]);assert sha(tape)==item["output_sha256"]
            with tape.open(newline="") as f:rows=list(csv.DictReader(f))
            assert len(rows)==len(bars)
            expected=records/f"{kind}_{stem}_expected.csv";first=-1;signals=0
            with expected.open("x",newline="") as f:
                writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader()
                for n,r in enumerate(rows):
                    buy=int(float(r["gimmeeBullSetup"] if kind=="gimmee" else r["buy"]));sell=int(float(r["gimmeeBearSetup"] if kind=="gimmee" else r["sell"]))
                    if buy or sell:
                        signals+=1
                        if first<0:first=n
                    row={k:"" for k in fields};row.update(known=bars[n]["closeTime"],seq=n,buy=buy,sell=sell,false_break=0,warning_owner=-1,state=0,direction=1 if buy else -1 if sell else 0,atr14="" if n<13 else float(atr[n]))
                    if kind=="gimmee":
                        row.update(basis=r["bbBasis"],deviation=r["bbDev"],adx=r["adx"])
                        if buy or sell:row.update(entry=r["gimmeeBullEntry" if buy else "gimmeeBearEntry"],stop=r["gimmeeBullStop" if buy else "gimmeeBearStop"])
                    elif kind=="threebar":
                        if buy or sell:row["entry"]=bars[n]["close"]
                    else:
                        row.update(state=r["state"],direction=r["direction"],false_break=r["false_break"])
                        if int(float(r["false_break"])):row["warning_owner"]=r["break_bar"]
                        if buy or sell:row.update(entry=r["source_close"],target=r["move_target_y1"])
                    writer.writerow(row)
            output=native/f"{kind}_{stem}.csv"
            relative=lambda p:str(p.relative_to(common)).replace("/","\\")
            manifest.append([kind,market["symbol"],market["minutes"],market["spec"]["tick_size"],relative(input),relative(output),0])
            receipts.append({"kind":kind,"symbol":market["symbol"],"minutes":market["minutes"],"bars":len(bars),"signals":signals,
                             "input":str(input),"input_sha256":sha(input),"reference":str(tape),"reference_sha256":sha(tape),"expected":str(expected),"expected_sha256":sha(expected),"output":str(output)})
            if (kind,market["symbol"],market["minutes"]) in (("gimmee","XAUUSDm",5),("threebar","XAUUSDm",15),("channel","BTCUSDm",1)):
                limit=min(len(bars)-1,max(1000,first+10));partial=native/f"{kind}_{stem}_prefix.csv"
                manifest.append([kind,market["symbol"],market["minutes"],market["spec"]["tick_size"],relative(input),relative(partial),limit])
                receipts[-1].update(prefix_output=str(partial),prefix_bars=limit)
    schedule=native/"manifest.csv"
    with schedule.open("x",newline="") as f:
        writer=csv.writer(f);writer.writerow(["case","symbol","minutes","tick","input","output","limit"]);writer.writerows(manifest)
    report={"run":args.run,"rows":len(manifest),"cases":receipts,"manifest":str(schedule),"manifest_relative":str(schedule.relative_to(common)).replace("/","\\"),"manifest_sha256":sha(schedule),"lock_sha256":sha(LOCK),"new_money":False}
    with (records/"prepared.json").open("x") as f:json.dump(report,f,indent=2,allow_nan=False)
    print(json.dumps({"status":"PREPARED_NO_ORDERS","cases":len(receipts),"native_runs":len(manifest),"receipt":str(records/"prepared.json")}),flush=True)

if __name__=="__main__":main()
