"""Validate live recovery evidence and bind the demo-only launch to tested source/config."""
import argparse
import hashlib
import json
import os
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
COMMON=Path(os.environ["APPDATA"])/"MetaQuotes/Terminal/Common/Files"
VERSION="WAVE3-SETUP1-DEMO-4-H50"
SAME=["position_id","deal_id","entry_order","side","volume","entry","initial_sl","sl","desired_sl",
      "fill_ms","deadline_ms","hit1_ms","hit2_ms","partial_done","runner_ms","runner_volume","action_sequence","broker_id","broker_sl"]

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))

def verify(evidence, expected_source=None):
    loaded={}
    def proof(name):
        p=evidence/(name+".json")
        d=read(p)
        assert d.get("version")==VERSION, (name,"wrong version")
        if expected_source is not None:
            assert d.get("source_hash")==expected_source, (name,"wrong source")
        assert d["passed"] is True and d["tester"]==0 and d["account_demo"]==1, name
        assert d["dataset_kind"]=="LIVE_DEMO_TEST" and d["symbol"] in ["XAUUSDm","BTCUSDm"],name
        loaded[p.name]=d
        return d
    a=proof("A_before")
    comparisons={}
    for case in "ABCD":
        before,after=proof(case+"_before"),proof(case+"_after")
        assert before["active"]==after["active"]==1 and after["broker_exists"]==1,case
        assert before["account_key"]==after["account_key"]==a["account_key"],case
        diffs=[k for k in SAME if before[k]!=after[k]]
        assert not diffs,(case,diffs)
        assert before["deadline_ms"]==before["fill_ms"]+86400000,case
        comparisons[case]=dict(passed=True,compared_fields=len(SAME),differences=diffs)
    assert loaded["A_before.json"]["hit1_ms"]<0
    assert loaded["B_before.json"]["hit1_ms"]>=0 and loaded["B_before.json"]["hit2_ms"]<0
    assert loaded["C_before.json"]["partial_done"]==1 and abs(loaded["C_before.json"]["volume"]/a["volume"]-.5)<1e-8
    assert a["side"]*(loaded["D_before.json"]["sl"]-a["initial_sl"])>0
    offline,reconnect=proof("offline_retry"),proof("reconnected")
    assert offline["connected"]==0 and offline["active"]==1 and offline["synchronized"]==0
    assert reconnect["connected"]==1 and reconnect["synchronized"]==1 and reconnect["active"]==1
    assert all(reconnect[k]==loaded["D_after.json"][k] for k in SAME)
    for k in ["position_id","fill_ms","deadline_ms","sl","hit1_ms","hit2_ms","partial_done","runner_ms","action_sequence"]:
        assert offline[k]==reconnect[k],k
    for name in ["mismatch_local_full","mismatch_volume_full","mismatch_sl_full","mismatch_closed_full"]:
        d=proof(name)
        assert d["fault_blocked"] and d["state_restored"] and d["no_new_requests"],name
    assert proof("cleanup")["active"]==0
    assert all(d["account_key"]==a["account_key"] and d["symbol"]==a["symbol"] for d in loaded.values())
    return a,comparisons,{name:sha(evidence/name) for name in loaded}

def prepare(evidence,unit):
    candidate=read(ROOT/"local/wave3-h50-57/candidate-build.json")
    assert candidate["version"]==VERSION
    a,comparisons,proof_hashes=verify(evidence,candidate["source_hash"])
    tests=read(unit)
    assert tests["failed"]==0 and tests["passed"]>=167,"fresh MQL5 guard/qualification tests required"
    sources=[ROOT/"mql5/Experts/BotVang/Wave3DemoExecutor.mq5",
             *sorted((ROOT/"mql5/Include/BotVang/Wave3Demo").glob("*.mqh")),
             *sorted((ROOT/"mql5/Include/BotVang/Wave3").glob("*.mqh"))]
    hashes={p.relative_to(ROOT).as_posix():sha(p) for p in sources}
    source_hash=hashlib.sha256(json.dumps(hashes,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    assert source_hash==candidate["source_hash"] and hashes==candidate["source_files"],"installed source differs from tested candidate"
    config=dict(version=VERSION,symbol="XAUUSDm",period="M5",mode="DEMO_AUTO",risk_percent=.25,
                max_baskets=1,max_per_day=5,management="H50",partial_fraction=.5,runner_fraction=.5,min_total_lot=.02,odd_volume_policy="ROUND_TOTAL_DOWN_TO_EVEN_STEPS",folder=f"Wave3/demo/{VERSION}",seed="Wave3/observer/seed_m1.bin",
                account_key=a["account_key"],source_hash=source_hash,
                qualification=f"Wave3/demo/{VERSION}/qualification.json")
    config_hash=hashlib.sha256(json.dumps(config,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    receipt=dict(version=VERSION,dataset_kind="LIVE_DEMO_TEST",account_key=a["account_key"],
                 source_hash=source_hash,symbol=a["symbol"],target_symbol="XAUUSDm",
                 user_authorized_btc_mechanical_test=a["symbol"]=="BTCUSDm",passed=True,
                 restart_A=True,restart_B=True,restart_C=True,restart_D=True,reconnect=True,
                 missing_local=True,missing_broker=True,volume_mismatch=True,sl_mismatch=True,real_guard=True,
                 evidence_directory=str(evidence),evidence_sha256=proof_hashes,unit_sha256=sha(unit),
                 comparisons=comparisons,scope="Controlled real demo positions; target states are fixtures, not natural +1R/+2R or BTC strategy evidence.")
    folder=COMMON/config["folder"]
    assert not (folder/"demo_metadata.json").exists(),"existing forward dataset must not be overwritten"
    folder.mkdir(parents=True,exist_ok=True)
    (folder/"qualification.json").write_text(json.dumps(receipt,indent=2,separators=(",",":")),encoding="utf8")
    binary=Path(os.environ["APPDATA"])/"MetaQuotes/Terminal/D0E8209F77C8CF37AD8BF550E51FF075/MQL5/Experts/BotVang/Wave3DemoExecutor.ex5"
    assert sha(binary)==candidate["binaries"]["Experts/BotVang/Wave3DemoExecutor.ex5"],"installed binary differs from tested candidate"
    bundle=dict(config=config,config_hash=config_hash,source_files=hashes,binary_sha256=sha(binary))
    (ROOT/"lab/wave3_demo_auto_v4_h50.json").write_text(json.dumps(bundle,indent=2),encoding="utf8")
    (ROOT/"local/wave3-h50-57/live-recovery-verification.json").write_text(json.dumps(receipt,indent=2),encoding="utf8")
    print(json.dumps(dict(passed=True,tested_symbol=a["symbol"],target_symbol=config["symbol"],source_hash=source_hash,config_hash=config_hash),indent=2))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--evidence",type=Path,required=True)
    p.add_argument("--unit",type=Path,required=True)
    args=p.parse_args();prepare(args.evidence,args.unit)
