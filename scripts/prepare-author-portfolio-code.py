"""Mechanically isolate the reviewed123 engine and compile-time26-strategy catalogue."""
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT/"local/author-portfolio-20261011"
TARGET=ROOT/"mql5/Include/BotVang/AuthorPortfolio"
KINDS={"fvg-instantaneous":1,"institutional-trap":2,"reclaimed-order-block":3,"retest-break-setup":4,
       "reversal123":5,"rsi-failure":6,"rubber-band":7,"supertrend":8,"swing-breakouts":9,
       "three-bar-reversal":10,"channel":11,"gimmee":12,"eighty":13}


def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    member=WORK/"membership-before-joint-results.json"
    assert sha(member)==(WORK/"membership-before-joint-results.sha256").read_text().strip()
    book=json.loads(member.read_text()); assert len(book["members"])==26
    qualifier=json.loads((ROOT/"local/author-demo-20261010/qualification-btc.json").read_text())
    for name,expected in qualifier["sources"].items(): assert sha(Path(name))==expected
    assert not TARGET.exists(); TARGET.mkdir(parents=True)
    copies={}
    for name in ("Contract.mqh","Store.mqh","Broker.mqh","Runtime.mqh"):
        original=ROOT/"mql5/Include/BotVang/AuthorDemo"/name
        text=original.read_text(encoding="utf-8")
        text=text.replace("BOTVANG_AUTHOR_DEMO_","BOTVANG_AUTHOR_PORTFOLIO_").replace("BotVang/AuthorDemo/","BotVang/AuthorPortfolio/")
        (TARGET/name).write_text(text,encoding="utf-8")
        copies[name]={"original_sha256":sha(original),"isolated_sha256_before_manual_edits":sha(TARGET/name)}
    lines=['#ifndef BOTVANG_AUTHOR_PORTFOLIO_CATALOGUE','#define BOTVANG_AUTHOR_PORTFOLIO_CATALOGUE',
           'struct PDefinition { int id,source,mode,minutes,stop_mode,target_mode; double stop_ratio,target_ratio; string name; };',
           'PDefinition PDefinitions[26];','void PInitCatalogue(void)','{']
    catalogue=[]
    for n,m in enumerate(book["members"]):
        source=KINDS[m["source"]]; mode=0 if m["symbol"]=="XAUUSDm" else 1; target=m["target"]
        stop_mode=0 if source in (5,12) else 2 if source in (11,13) else 1
        target_mode=1 if source==5 else 2 if source in (11,13) else 0
        stop_ratio=1.5 if target=="PDH_2R" else 1.
        target_ratio=3. if target=="PDH_2R" else float(target[-1]) if target.startswith(("GOLD_TP","P1_R")) else 0.
        identity=f"{m['source']}_M{m['minutes']}_{target}"
        row={"id":n+1,"source":source,"mode":mode,"minutes":m["minutes"],"stop_mode":stop_mode,"target_mode":target_mode,
             "stop_ratio":stop_ratio,"target_ratio":target_ratio,"name":identity}
        catalogue.append(row)
        for key,value in row.items():
            literal=json.dumps(value) if isinstance(value,str) else str(value)
            lines.append(f'   PDefinitions[{n}].{key}={literal};')
    lines+=['}','#endif','']; (TARGET/"Catalogue.mqh").write_text('\n'.join(lines),encoding="ascii")
    receipt={"scope":"Mechanical isolation only; manual adaptation/tests still required before any deployment","membership_sha256":sha(member),
             "original_v1_preserved":True,"copies":copies,"catalogue":catalogue,"catalogue_sha256":sha(TARGET/"Catalogue.mqh")}
    (WORK/"code-isolation.json").write_text(json.dumps(receipt,indent=2,allow_nan=False),encoding="utf-8")
    print(json.dumps({"status":"ISOLATED_NOT_DEPLOYED","members":len(catalogue),"v1_unchanged":True}),flush=True)


if __name__=="__main__": main()
