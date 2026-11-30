"""Freeze a complete researched membership before any new joint-capital outcomes."""
import hashlib
import json
from collections import defaultdict
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT/"local/author-portfolio-20261011"
OVERVIEW=ROOT/"local/luxalgo-research-20261010/candidate-overview-v2/overview-through-study109-v3.json"


def read(p): return json.loads(Path(p).read_text(encoding="utf-8-sig"))
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    dest=WORK/"membership-before-joint-results.json"; assert not dest.exists()
    assert sha(OVERVIEW)=="eb283ed7629d10a58c2ffd65f933d6977fc3e45b155e79c5c229b12384023058"
    overview=read(OVERVIEW); studies={r["study"]:r for r in overview["inputs"]}; candidates=[]; omissions=[]
    groups=defaultdict(list)
    for r in overview["all_exit_both_positive_and_funded_at_001"]:
        if r["source_alerts_inactive"]:
            omissions.append({"source":r["source_key"],"symbol":r["symbol"],"minutes":r["minutes"],"reason":"source_entry_alerts_default_off_not_reinterpreted"}); continue
        groups[r["source_key"],r["symbol"],r["minutes"],r["id"]].append(r)
    for key,rows in sorted(groups.items(),key=lambda p:str(p[0])):
        primary=[r for r in rows if r["frozen_may_primary"]]
        selected=primary[0] if primary else sorted(rows,key=lambda r:(-r["may_change_usd"],r["target"]))[0]
        study=studies[selected["study"]]
        assert sha(Path(study["summary"]))==study["summary_sha256"]
        assert sha(Path(study["audit"]))==study["audit_sha256"]
        inputs=[]
        for phase,name in selected["source_case_files"].items():
            path=Path(study["summary"]).parent/name; assert sha(path)==selected["source_case_hashes"][phase]
            detail=read(path); money=next(m for m in detail["money"] if m["lot"]==.01)
            assert money["equity_change_usd"]>0 and money["fixed_leverage_funding_bound_passed"]
            inputs.append({"phase":phase,"path":str(path),"sha256":sha(path),"money":money})
        candidates.append({"source":key[0],"symbol":key[1],"minutes":key[2],"source_id":key[3],"target":selected["target"],
                           "study":selected["study"],"selection":"original_frozen_primary" if primary else "highest_may_retained_positive_alternate",
                           "selection_is_retrospective":True,"source_records":inputs})
    extra=[("channel",ROOT/"local/luxalgo-research-20261010/channel-continuation-v1/results-v1"),
           ("gimmee",ROOT/"local/luxalgo-research-20261010/classic-bar-setups-v1/results-gimmee-v1"),
           ("eighty",ROOT/"local/luxalgo-research-20261010/eighty-percent-v1/results-v1")]
    for source,folder in extra:
        report=read(folder/"summary.json"); audit=read(folder/"independent-money-verification.json")
        assert audit["status"].startswith("ALL_"),source
        for choice in report["selection"]:
            target=choice["training_selected_template_at_001"]; pair=[]
            for phase in ("training","validation"):
                r=next(r for r in report["results"] if r["id"]==choice["id"] and r["symbol"]==choice["symbol"] and
                       r["minutes"]==choice["minutes"] and r.get("template",r.get("target"))==target and r["lot"]==.01 and r["phase"]==phase)
                file=folder/r["details"]; assert sha(file)==audit["files_sha256"][r["details"]]
                d=read(file); money=next(m for m in d["money"] if m["lot"]==.01)
                pair.append({"phase":phase,"path":str(file),"sha256":sha(file),"money":money})
            if all(p["money"]["equity_change_usd"]>0 and p["money"]["fixed_leverage_funding_bound_passed"] for p in pair):
                candidates.append({"source":source,"symbol":choice["symbol"],"minutes":choice["minutes"],"source_id":choice["id"],"target":target,
                                   "selection":"original_frozen_primary","selection_is_retrospective":True,"source_records":pair})
    identities=[(c["source"],c["symbol"],c["minutes"]) for c in candidates]; assert len(identities)==len(set(identities))
    result={"status":"MEMBERSHIP_FROZEN_BEFORE_NEW_SHARED_RESULTS","members":candidates,"omissions":omissions,
            "selection_policy":"Keep original profitable primary; otherwise one retained profitable alternate ranked by May only. No duplicate exit variants per source/asset/frame. Known June determines eligibility, so never claim blind selection or future profit.",
            "lot":.01,"historical_comparison_start_capital":200,"demo_uses_actual_authorized_balances":True,
            "new_shared_outcomes_opened":False,"entry_filters_or_author_defaults_changed":False,"live_v1_changed":False,
            "source_implementation_needed_for_eighty":True,"original_full_pine_or_account_pnl_claimed":False,"script_sha256":sha(Path(__file__))}
    WORK.mkdir(parents=True,exist_ok=True); dest.write_text(json.dumps(result,indent=2,allow_nan=False),encoding="utf-8")
    (WORK/"membership-before-joint-results.sha256").write_text(sha(dest)+"\n",encoding="ascii")
    print(json.dumps({"status":result["status"],"members":len(candidates),"gold":sum(c["symbol"]=="XAUUSDm" for c in candidates),
                      "btc":sum(c["symbol"]=="BTCUSDm" for c in candidates),"sources":sorted({c["source"] for c in candidates}),"not_blind":True}),flush=True)


if __name__=="__main__": main()
