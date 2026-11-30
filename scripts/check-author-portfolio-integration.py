"""Prepare or verify the frozen26 native source/price/file checks. Never send orders."""
import argparse
import csv
import hashlib
import json
import math
import os
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "local/author-portfolio-20261011"
CANDIDATE = ROOT / "local/author-candidates-20261010/candidate124_v8"
OBSERVER = ROOT / "local/author-observer-20261010/checks/observer_native_v2"
KINDS = {1:"fvg",2:"trap",3:"reclaim",4:"retest",5:"reversal123",6:"rsi",7:"rubber",
         8:"supertrend",9:"swingtest",10:"threebar",11:"channel",12:"gimmee",13:"eighty"}
FIELDS = ["known","seq","buy","sell","atr14","entry","stop","target","false_break","warning_owner"]


def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p): return json.loads(Path(p).read_text(encoding="utf-8-sig"))
def rows(p):
    with Path(p).open(encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)
def write(p, fields, values):
    with Path(p).open("x", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(values)
def equal(a,b):
    if a=="" or b=="": return a==b
    return math.isfinite(float(a)) and math.isfinite(float(b)) and abs(float(a)-float(b))<=1e-9


def prepare(run):
    assert run.replace("_", "").isalnum() and len(run)<64
    membership = WORK/"membership-before-joint-results.json"
    assert sha(membership)=="676d5dd032982443fc7e40d891d58f38bd36ef4f7b8e464976a547611dfd9c00"
    catalogue = read(WORK/"code-isolation.json")
    assert sha(ROOT/"mql5/Include/BotVang/AuthorPortfolio/Catalogue.mqh")==catalogue["catalogue_sha256"]
    assert read(CANDIDATE/"verification.json")["status"]=="ALL_CANDIDATE_SOURCE_STATES_MATCH"
    assert read(OBSERVER/"verification.json")["status"]=="ALL_NATIVE_OBSERVER_SOURCE_FIELDS_MATCH"
    candidate = read(CANDIDATE/"prepared.json")["cases"]
    observer = read(OBSERVER/"prepared.json")["cases"]
    market_receipt=ROOT/"local/luxalgo-research-20261009/exit-transfer-v1/data/receipt.json"
    assert sha(market_receipt)=="82db243867a2c6d763b5afe21f7f557a048c510dbf08e896ba8f9dc686259c6b"
    ticks={m["symbol"]:Decimal(str(m["spec"]["tick_size"])) for m in read(market_receipt)["datasets"]}
    for name, expected in read(ROOT/"local/author-demo-20261010/qualification-btc.json")["sources"].items():
        assert sha(name)==expected, name
    folder = WORK/run; assert not folder.exists(); folder.mkdir()
    common = Path(os.environ["APPDATA"])/"MetaQuotes/Terminal/Common/Files"
    native = common/"ResearchSignals/portfolio126/checks"/run; assert not native.exists(); native.mkdir(parents=True)
    relative = lambda p: str(p.relative_to(common)).replace("/", "\\")
    cases, manifest, levels = [], [], []
    for d, member in zip(catalogue["catalogue"], read(membership)["members"]):
        kind = KINDS[d["source"]]; source = observer if d["source"] in (10,11,12) else candidate
        tick=ticks[member["symbol"]]
        case = next(c for c in source if c["kind"]==kind and c["symbol"]==member["symbol"] and c["minutes"]==d["minutes"])
        for key in ("input","reference"):
            assert sha(case[key])==case[key+"_sha256"]
        reference = case["expected"] if d["source"] in (10,11,12) else case["reference"]
        if d["source"] in (10,11,12): assert sha(reference)==case["expected_sha256"]
        expected = folder/f"expected_{d['id']}.csv"; count=0; sample=[]
        def normalized():
            nonlocal count, sample
            prior=None; total=0.; atr=None; owner=-1
            for n,(bar,r) in enumerate(zip(rows(case["input"]), rows(reference), strict=True)):
                close=float(bar["close"]); high=float(bar["high"]); low=float(bar["low"])
                tr=max(high-low, abs(high-(close if prior is None else prior)), abs(low-(close if prior is None else prior)))
                total+=tr
                if n==13: atr=total/14
                elif n>13: atr=(atr*13+tr)/14
                prior=close
                buy=int(float(r.get("buy",r.get("bull",0)))); sell=int(float(r.get("sell",r.get("bear",0))))
                value={k:"" for k in FIELDS}
                value.update(known=bar["closeTime"],seq=n,buy=buy,sell=sell,atr14="" if atr is None else repr(atr),false_break=0,warning_owner=-1)
                if d["source"] in (10,11,12):
                    value.update({k:r[k] for k in FIELDS})
                elif d["source"]==13:
                    if int(r["newSession"]): owner=-1
                    if int(r["stopOut"]): value.update(false_break=1,warning_owner=owner)
                    if buy or sell:
                        value.update(entry=bar["close"],target=r["priorHigh"] if buy else r["priorLow"]); owner=n
                elif buy or sell:
                    value["entry"]=bar["close"]
                    if d["source"]==5: value["stop"]=r["author_stop"]
                if atr is not None and n%max(1,case["bars"]//12)==0:
                    sample.append((Decimal(bar["close"]),Decimal(repr(atr))))
                count+=1
                yield value
        write(expected, FIELDS, normalized()); assert count==case["bars"]
        output=native/f"source_{d['id']}.csv"; prefix=native/f"source_{d['id']}_prefix.csv"; copied=native/f"source_{d['id']}_copy.csv"
        limit=max(80,count//3)
        for dest, cap, copy in ((output,0,0),(prefix,limit,0),(copied,0,1)):
            manifest.append(dict(provider=d["id"],tick=str(tick),input=relative(Path(case["input"])),output=relative(dest),limit=cap,copied=copy))
        cases.append(dict(provider=d["id"],name=d["name"],symbol=member["symbol"],bars=count,input=case["input"],input_sha256=sha(case["input"]),
                          reference=reference,reference_sha256=sha(reference),expected=str(expected),expected_sha256=sha(expected),
                          output=str(output),prefix_output=str(prefix),copied_output=str(copied),prefix_bars=limit))
        # Decimal inputs are written verbatim; expectations do not use the MQL rounding helper.
        for side in (1,-1):
            for fill,atr in sample+[(Decimal("100.01"),Decimal("0.1")),(Decimal("100.01"),Decimal("0.2")),(Decimal("100.01"),Decimal("0.3333333333"))]:
                stop=fill-side*(atr*2+tick); target=fill+side*(atr*3+Decimal("0.001234"))
                if d["stop_mode"]==2: stop=None
                round_price=lambda p,up: (p/tick).to_integral_value(rounding=ROUND_CEILING if up else ROUND_FLOOR)*tick
                wanted_stop=round_price(fill-side*Decimal(str(d["stop_ratio"]))*atr, side==-1) if d["stop_mode"]==1 else stop
                wanted_target=round_price(fill+side*Decimal(str(d["target_ratio"]))*atr,side==1) if d["target_mode"]==0 else target
                if d["target_mode"]==1: wanted_target=round_price(fill+side*abs(fill-stop)*Decimal(str(d["target_ratio"])),side==1)
                levels.append(dict(provider=d["id"],side=side,atr=str(atr),fill=str(fill),tick=str(tick),stop="" if stop is None else str(stop),
                                   target=str(target),expected_stop="" if wanted_stop is None else str(wanted_stop),expected_target=str(wanted_target)))
    schedule=native/"manifest.csv"; write(schedule,["provider","tick","input","output","limit","copied"],manifest)
    price_file=native/"levels.csv"; write(price_file,list(levels[0]),levels)
    sources={str(p):sha(p) for directory in ("AuthorObserver","AuthorCandidates","AuthorPortfolio")
             for p in (ROOT/"mql5/Include/BotVang"/directory).glob("*.mqh")}
    sources[str(ROOT/"mql5/Scripts/BotVang/AuthorPortfolioCheck.mq5")]=sha(ROOT/"mql5/Scripts/BotVang/AuthorPortfolioCheck.mq5")
    result=dict(run=run,authority="FROZEN_BAR_AND_DECIMAL_FILES_NO_ORDERS",cases=cases,runs=len(manifest),
                native=str(native),manifest=str(schedule),manifest_relative=relative(schedule),manifest_sha256=sha(schedule),
                levels=str(price_file),levels_relative=relative(price_file),levels_sha256=sha(price_file),level_cases=len(levels),sources=sources,
                upstream_checks={str(p):sha(p) for p in (CANDIDATE/"verification.json",OBSERVER/"verification.json",membership,market_receipt)})
    (folder/"prepared.json").write_text(json.dumps(result,indent=2,allow_nan=False),encoding="utf-8")
    print(json.dumps({"status":"PREPARED_NO_ORDERS","sources":len(cases),"price_cases":len(levels),"native_runs":len(manifest)}),flush=True)


def verify(run):
    folder=WORK/run; prepared=read(folder/"prepared.json"); dest=folder/"verification.json"; assert not dest.exists()
    for key in ("manifest","levels"): assert sha(prepared[key])==prepared[key+"_sha256"]
    for name, expected in {**prepared["sources"],**prepared["upstream_checks"]}.items(): assert sha(name)==expected,name
    native=Path(prepared["native"]); unit=list(rows(native/"result.csv")); assert len(unit)==1
    failures=[r for r in rows(native/"cases.csv") if r["passed"]!="1"]; results=[]; ok=not failures and unit[0]["fail"]=="0"
    for c in prepared["cases"]:
        for key in ("input","reference","expected"): assert sha(c[key])==c[key+"_sha256"]
        actual=list(rows(c["output"])); expected=list(rows(c["expected"])); prefix=list(rows(c["prefix_output"])); copied=list(rows(c["copied_output"]))
        problems=[]
        if not len(actual)==len(expected)==len(copied)==c["bars"]: problems.append("bar_count")
        if len(prefix)!=c["prefix_bars"] or prefix!=actual[:len(prefix)]: problems.append("earlier_output_changed_when_future_removed")
        if copied!=actual: problems.append("frame_copy_changed_source_state")
        for field in FIELDS:
            bad=[i for i,(a,b) in enumerate(zip(actual,expected)) if not equal(a[field],b[field])]
            if bad: problems.append(dict(field=field,count=len(bad),first=bad[:10]))
        row=dict(provider=c["provider"],name=c["name"],bars=len(actual),matched=not problems,problems=problems,
                 signals=sum(int(r["buy"])+int(r["sell"]) for r in actual),warnings=sum(int(r["false_break"]) for r in actual),
                 output_sha256=sha(c["output"]),copy_sha256=sha(c["copied_output"]),prefix_exact=prefix==actual[:len(prefix)])
        results.append(row); ok &= not problems; print(json.dumps(row),flush=True)
    price_actual=list(rows(native/"levels_actual.csv")); wanted=list(rows(prepared["levels"])); price_errors=[]
    assert len(price_actual)==len(wanted)==prepared["level_cases"]
    for n,(a,b) in enumerate(zip(price_actual,wanted)):
        if not equal(a["stop"],b["expected_stop"]) or not equal(a["target"],b["expected_target"]): price_errors.append(n)
    ok &= not price_errors
    result=dict(status="ALL_PORTFOLIO_INTEGRATION_CHECKS_MATCH" if ok else "FAILED_NO_DEPLOYMENT",sources=results,
                bars_evaluated=sum(r["bars"] for r in results),unit_pass=int(unit[0]["pass"]),unit_fail=int(unit[0]["fail"]),
                failed_cases=failures,price_cases=len(wanted),price_errors=price_errors,prepared_sha256=sha(folder/"prepared.json"),
                source_hashes=prepared["sources"],broker_or_live_result_claimed=False,july_data_used=False)
    dest.write_text(json.dumps(result,indent=2,allow_nan=False),encoding="utf-8")
    print(json.dumps({"status":result["status"],"unit_pass":result["unit_pass"],"unit_fail":result["unit_fail"],"price_errors":len(price_errors)}),flush=True)
    if not ok: raise SystemExit(1)


if __name__=="__main__":
    p=argparse.ArgumentParser(); p.add_argument("mode",choices=("prepare","verify")); p.add_argument("--run",required=True); a=p.parse_args()
    (prepare if a.mode=="prepare" else verify)(a.run)
