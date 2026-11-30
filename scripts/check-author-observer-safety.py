"""Read-only source graph and independently inspected synthetic journal checks."""
import csv
import hashlib
import json
import os
import re
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT/"local/author-observer-20261010"
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def main():
    files=list((ROOT/"mql5/Include/BotVang/AuthorObserver").glob("*.mqh"))
    files.extend(ROOT/p for p in ("mql5/Experts/BotVang/ResearchGoldObserver.mq5","mql5/Experts/BotVang/ResearchBtcObserver.mq5",
                                 "mql5/Scripts/BotVang/AuthorObserverExport.mq5","mql5/Scripts/BotVang/AuthorObserverSelfTest.mq5"))
    assert len(files)==11
    for file in files:
        text=file.read_text(encoding="utf-8")
        assert not re.search(r'\b(?:OrderSend|OrderSendAsync|OrderCheck|PositionClose|WebRequest)\s*\(|\bCTrade\b|^\s*#import',text,re.M),file
        for include in re.findall(r'^\s*#include\s*<([^>]+)>',text,re.M):
            assert include.startswith("BotVang/AuthorObserver/") and (ROOT/"mql5/Include"/include).is_file(),(file,include)
    common=Path(os.environ["APPDATA"])/"MetaQuotes/Terminal/Common/Files"
    journal=common/"ResearchSignals/observer/observer_unit_v1_SYNTHETIC_FIXTURE.csv"
    with journal.open(newline="",encoding="utf-8-sig") as f:records=list(csv.DictReader(f))
    assert records and all(r["authority"]=="OBSERVE_ONLY" and r["symbol"]=="FIXTURE" for r in records)
    def by(seq,event):
        result=[r for r in records if int(r["source_seq"])==seq and r["event"]==event]
        assert len(result)==1,(seq,event,len(result));return result[0]
    def number(r,key,want):assert abs(float(r[key])-want)<1e-9,(key,r[key],want)
    first=by(0,"OBSERVED_ENTRY");number(first,"observed_entry",105);number(first,"stop",95);number(first,"target",111)
    assert first["stop_trial"]=="false" and first["target_trial"]=="true"
    loss=by(1,"OBSERVED_STOP");number(loss,"observed_entry",105);number(loss,"bid",94)
    assert loss["observed_ms"]==by(1,"OBSERVED_ENTRY")["observed_ms"]
    assert not any(r["event"]=="OBSERVED_ENTRY" and int(r["source_seq"])==2 for r in records)
    assert by(2,"PENDING_EXPIRED")["observed_ms"]=="300000"
    gap=by(3,"OBSERVED_ENTRY");assert gap["observed_ms"]=="1000001"
    channel=by(4,"OBSERVED_ENTRY");assert channel["stop"]=="" and channel["stop_trial"]==channel["target_trial"]=="false"
    assert by(4,"OBSERVED_SOURCE_WARNING_EXIT")["observed_ms"]=="1"
    assert by(5,"OBSERVED_TARGET")["observed_ms"]=="1" and not any(r["event"]=="OBSERVED_SOURCE_WARNING_EXIT" and int(r["source_seq"])==5 for r in records)
    sell=by(6,"OBSERVED_ENTRY");number(sell,"observed_entry",95);number(sell,"stop",105);number(sell,"target",89)
    assert by(6,"OBSERVED_TARGET")["ask"]=="89.000000000000"
    three=by(7,"OBSERVED_ENTRY");number(three,"stop",98);number(three,"target",107)
    assert three["stop_trial"]==three["target_trial"]=="true"
    by(8,"PENDING_NOT_POSTABLE");by(9,"TARGET_ALREADY_CROSSED")
    assert not any(r["event"]=="OBSERVED_ENTRY" and int(r["source_seq"]) in (8,9) for r in records)
    for r in records:
        if r["event"].startswith("OBSERVED_"):assert int(r["observed_ms"])>=int(r["known_ms"])
    build=WORK/"compile-terminal/MQL5";binaries={}
    for name in ("Experts/BotVang/ResearchGoldObserver","Experts/BotVang/ResearchBtcObserver","Scripts/BotVang/AuthorObserverExport","Scripts/BotVang/AuthorObserverSelfTest"):
        log=(build/(name+".log")).read_text(encoding="utf-16")
        assert "Result: 0 errors, 0 warnings," in log,name
        binaries[name]={"sha256":sha(build/(name+".ex5")),"clean_compile":True}
    result={"status":"NO_ORDER_PATH_AND_SYNTHETIC_JOURNAL_CHECKED","sources_sha256":{str(p.relative_to(ROOT)):sha(p) for p in files},
            "binaries":binaries,"synthetic_journal_sha256":sha(journal),"synthetic_rows":len(records),"native_unit_cases":23,
            "real_account_orders_or_profit_claimed":False,"activated_on_demo_or_live":False}
    output=WORK/"checks/safety-v1.json"
    with output.open("x") as f:json.dump(result,f,indent=2,allow_nan=False)
    print(json.dumps({k:v for k,v in result.items() if k not in ("sources_sha256","binaries")}),flush=True)

if __name__=="__main__":main()
