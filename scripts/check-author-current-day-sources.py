"""Bind the existing source verifier to an explicit immutable newer snapshot."""
import argparse
import csv
import json
import re
import runpy
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
H=runpy.run_path(str(ROOT/"scripts/check-author-demo-source.py"),run_name="unchanged_source_verifier")
read,write,sha,rows=H["read"],H["write"],H["sha"],H["rows"]
WORK=H["WORK"]


def prepare(run,snapshot,expected_hash):
    assert sha(snapshot)==expected_hash
    catalogue=read(WORK/"code-isolation.json")
    assert sha(ROOT/"mql5/Include/BotVang/AuthorPortfolio/Catalogue.mqh")==catalogue["catalogue_sha256"]
    definitions=[d for d in catalogue["catalogue"] if d["mode"]==1]
    events=rows(snapshot)
    warmed=[e for e in events if e["event"]=="SOURCE_WARMED"]
    assert len(warmed)==len(definitions)==8
    until=max(int(e["quote_ms"]) for e in events)
    seeds=[]
    for d in definitions:
        event=next(e for e in warmed if e["provider"]==d["name"])
        first,warm=int(event["known_ms"]),int(event["quote_ms"])
        assert 1785542400000<=first<warm<=until
        seeds.append(dict(provider=d["id"],seed_ms=first,warm_ms=warm,until_ms=until))
    # Only unchanged signal calculators are shared with the deployed 1.02 build.
    old=read(WORK/"review-current-v4-ui.json")["sources"]
    sources={p:h for p,h in old.items() if any(part in p.replace('\\','/') for part in
             ('/AuthorObserver/','/AuthorCandidates/','/AuthorPortfolio/Catalogue.mqh','/AuthorPortfolio/Sources.mqh'))}
    assert len(sources)>=15
    for path,digest in sources.items():
        assert sha(path)==digest,path
    for path in [ROOT/p for p in H["REFERENCES"].values()]+[H["CORE"],ROOT/"scripts/check-author-demo-source.py",Path(__file__),
                 ROOT/"mql5/Scripts/BotVang/AuthorPortfolioSourceAudit.mq5",ROOT/"scripts/run-author-demo-terminal.ps1"]:
        sources[str(path)]=sha(path)
    target=H["COMMON"]/"source-inputs"/run/"seeds.csv"
    target.parent.mkdir(parents=True,exist_ok=False)
    with target.open("x",newline="",encoding="utf-8") as handle:
        writer=csv.DictWriter(handle,fieldnames=list(seeds[0]));writer.writeheader();writer.writerows(seeds)
    write(WORK/"source-inputs"/(run+".json"),dict(run=run,seed_path=str(target),seed_sha256=sha(target),
          snapshot=str(snapshot),snapshot_sha256=expected_hash,definitions=definitions,seeds=seeds,sources=sources,
          authority="READ_ONLY_NO_ORDERS",price_tolerance=1e-8,
          limits="Explicit newer demo snapshot. Signal calculator files match deployed1.02; shared execution/UI additions are not substituted for the deployed code. Broker candles read now, not archived bytes. Existing independent verifier unchanged. No trading or profit improvement claimed."))
    print(json.dumps(dict(status="NEWER_SNAPSHOT_PREPARED_READ_ONLY",frames=8,snapshot_sha256=expected_hash)))


if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("mode",choices=("prepare","verify"));parser.add_argument("--run",required=True)
    parser.add_argument("--snapshot",type=Path);parser.add_argument("--snapshot-sha256")
    args=parser.parse_args();assert re.fullmatch(r"portfolio145_[a-z0-9_]+",args.run)
    if args.mode=="prepare":
        assert args.snapshot and args.snapshot_sha256
        prepare(args.run,args.snapshot.resolve(),args.snapshot_sha256)
    else:
        record=read(WORK/"source-inputs"/(args.run+".json"))
        # The verifier's snapshot binding changes; equations and all hash checks remain intact.
        H["verify"].__globals__["SNAPSHOT"]=Path(record["snapshot"])
        H["verify"](args.run)
