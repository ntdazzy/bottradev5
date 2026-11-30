"""Bind the manually reviewed126 source to completed native and independent checks."""
import hashlib
import json
import argparse
import csv
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT/"local/author-portfolio-20261011"
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p): return json.loads(Path(p).read_text(encoding="utf-8-sig"))


def main():
    p=argparse.ArgumentParser(); p.add_argument("--review",default="review-current-v1"); p.add_argument("--unit-run",default="portfolio126_check_v4");
    p.add_argument("--native-run",default="portfolio126_native_gold_v2"); p.add_argument("--prefix-run",default="portfolio126_native_gold_v3_prefix")
    p.add_argument("--broker-run", required=True); p.add_argument("--control-run"); args=p.parse_args()
    assert all(n.replace("_", "").replace("-", "").isalnum() for n in (args.review,args.unit_run,args.native_run,args.prefix_run))
    assert args.broker_run.replace("_", "").isalnum()
    controls_present=(ROOT/"mql5/Include/BotVang/AuthorPortfolio/Control.mqh").is_file()
    assert not controls_present or args.control_run, "Native settings require their own verified control run"
    if args.control_run: assert args.control_run.replace("_", "").isalnum()
    dest=WORK/(args.review+".json"); assert not dest.exists()
    files=[WORK/args.unit_run/"verification.json",WORK/args.native_run/"verification.json",
           WORK/args.prefix_run/"verification.json",WORK/"shared-results-v1/verification.json",
           WORK/"membership-before-joint-results.json",ROOT/"local/author-candidates-20261010/candidate124_v8/verification.json"]
    unit,native,prefix,money,book,source=map(read,files)
    assert unit["status"]=="ALL_PORTFOLIO_INTEGRATION_CHECKS_MATCH" and unit["unit_fail"]==0 and len(unit["sources"])==26 and not unit["price_errors"]
    assert native["status"]==prefix["status"]=="COMPLETED_NATIVE_PRICE_EVENTS_CHECKED_NOT_DEMO_QUALIFIED"
    assert native["fill_derived_levels_independently_checked"]==native["filled_positions"]>0
    assert prefix["exact_prefix"]["exact"] and prefix["exact_prefix"]["current_is_shorter"]
    assert money["status"]=="FROZEN_FULL_MEMBERSHIP_SHARED_CASH_INDEPENDENTLY_CHECKED"
    assert source["status"]=="ALL_CANDIDATE_SOURCE_STATES_MATCH" and len(book["members"])==26
    broker_launch=WORK/args.broker_run/"launch.json"
    broker_record=read(broker_launch)
    assert broker_record["authority"]=="FAKE_BROKER_APIS_NO_REAL_ORDERS"
    for name,expected in broker_record["sources"].items(): assert sha(name)==expected,name
    broker_folder=Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/ResearchSignals/portfolio126/checks"/args.broker_run
    with (broker_folder/"result.csv").open(encoding="utf-8-sig",newline="") as f: broker_result=list(csv.DictReader(f))
    with (broker_folder/"cases.csv").open(encoding="utf-8-sig",newline="") as f: broker_cases=list(csv.DictReader(f))
    assert len(broker_result)==1 and int(broker_result[0]["fail"])==0
    assert broker_cases and all(r["passed"]=="1" for r in broker_cases)
    assert int(broker_result[0]["pass"])==len(broker_cases)
    assert {"known_order_survives_broker_comment_change","partially_filled_close_still_active_not_resubmitted"}<={r["case"] for r in broker_cases}
    files.extend([broker_launch,broker_folder/"result.csv",broker_folder/"cases.csv"])
    control_record=None; control_cases=[]
    if args.control_run:
        control_launch=WORK/args.control_run/"launch.json"; control_record=read(control_launch)
        assert control_record["authority"]=="ISOLATED_SETTINGS_AND_PANEL_NO_ORDERS"
        for name,expected in control_record["sources"].items(): assert sha(name)==expected,name
        control_folder=broker_folder.parent/args.control_run
        with (control_folder/"result.csv").open(encoding="utf-8-sig",newline="") as f: control_result=list(csv.DictReader(f))
        with (control_folder/"cases.csv").open(encoding="utf-8-sig",newline="") as f: control_cases=list(csv.DictReader(f))
        assert len(control_result)==1 and int(control_result[0]["failed"])==0
        assert control_cases and all(r["status"]=="PASS" for r in control_cases)
        assert int(control_result[0]["passed"])==len(control_cases)
        assert {"busy_keeps_original_lot","flat_applies_request","restart_preserves_menu_settings",
                "corrupt_settings_fail_closed","missing_settings_after_use_fail_closed",
                "native_menu_lot_and_method","panel_preserves_other_chart_objects"}<={r["case"] for r in control_cases}
        files.extend([control_launch,control_folder/"result.csv",control_folder/"cases.csv"])
    for result,key in ((unit,"source_hashes"),(native,"source_hashes_at_launch"),(prefix,"source_hashes_at_launch")):
        for name,expected in result[key].items(): assert sha(name)==expected,name
    sources={str(p):sha(p) for folder in ("AuthorObserver","AuthorCandidates","AuthorPortfolio") for p in (ROOT/"mql5/Include/BotVang"/folder).glob("*.mqh")}
    targets=["Experts/BotVang/PortfolioMultiDemo","Scripts/BotVang/AuthorPortfolioCheck",
             "Scripts/BotVang/AuthorPortfolioAccountProbe","Scripts/BotVang/AuthorPortfolioBrokerProbe","Scripts/BotVang/AuthorPortfolioBrokerCheck"]
    if args.control_run: targets.append("Scripts/BotVang/AuthorPortfolioControlCheck")
    binaries={}; builds={}
    for target in targets:
        p=WORK/"compile-terminal/MQL5"/target
        assert "Result: 0 errors, 0 warnings," in p.with_suffix(".log").read_text(encoding="utf-16")
        binaries[target]=sha(p.with_suffix(".ex5")); builds[target]=sha(p.with_suffix(".log"))
        build_receipt=p.with_suffix(".build.json"); binding=read(build_receipt)
        assert binding["binary_sha256"]==binaries[target] and binding["log_sha256"]==builds[target]
        for name,expected in {**binding["sources"],**binding["compiled_inputs"]}.items(): assert sha(name)==expected,name
        files.append(build_receipt)
        sources[str((ROOT/"mql5"/target).with_suffix(".mq5"))]=sha((ROOT/"mql5"/target).with_suffix(".mq5"))
    assert broker_record["binary_sha256"]==binaries["Scripts/BotVang/AuthorPortfolioBrokerCheck"]
    if control_record: assert control_record["binary_sha256"]==binaries["Scripts/BotVang/AuthorPortfolioControlCheck"]
    for run,target in ((args.unit_run,"Scripts/BotVang/AuthorPortfolioCheck"),(args.native_run,targets[0]),(args.prefix_run,targets[0])):
        assert read(WORK/run/"launch.json")["binary_sha256"]==binaries[target],"Current binary was not the one tested"
    for name,expected in read(ROOT/"local/author-demo-20261010/qualification-btc.json")["sources"].items(): assert sha(name)==expected,"V1 changed"
    assert sha(ROOT/"docs/pine/BotVang_MSNR_Zones.pine")=="539b03ffbfaa5ec6bd30aa0795ddc4dfc8439961c1ae662608e445dc636c77ae"
    review=dict(status="CODE_REVIEW_AND_RELEVANT_CHECKS_COMPLETED",scope="Frozen26,18Gold/8BTC. Manual root review, not independent agent review or profitable/demo qualification.",
                sources=sources,binaries=binaries,build_logs=builds,binary_sha256=binaries[targets[0]],
                evidence={str(p):sha(p) for p in files},demo_activation_not_yet_claimed=True,
                broker_api_cases=len(broker_cases),native_settings_cases=len(control_cases),
                reviewed_paths=["original source/defaults and per-asset/timeframe routing","known closed candles and no reconstructed late entries",
                                "original stops/targets versus labelled borrowed exits","fill-derived levels posted only after broker fill",
                                "Bid/Ask exits, source-owned warnings and target priority","demo/account/asset/currency proof; execution baseline0.01",
                                "durable request intent before sole send site, no duplicate entry resend","uncertain and partial fills/close requests reconciliation",
                                "checksum/schema/exclusive owner and replay from exact historical seed","no hot replacement of liveV1 or S1/MSNR edits"],
                remaining_limits=["Gold demo still lacks real fill because market closed; native tester is not a substitute",
                                  "New126 BTC broker mechanics and independent deal readback still required before Start",
                                  "Actual forced network loss and partial server fills have not been induced",
                                  "No full Pine compiler/TradingView parity or unseen profit forecast; membership is retrospective",
                                  "Gimmee trigger and original no-price-stop exits require terminal connection; no added safety stop"],
                current_actual_balances_not_forced_to200=True,july_data_used=False,telegram_schedule_reenabled=False)
    if control_record:
        review["reviewed_paths"].append("MT5 settings: explicit user selection, broker volume validation, deferred until existing plans finish, checksummed settings recovery")
        review["remaining_limits"].append("Changed lot0.02-0.05 and live MT5 panel still need actual demo verification; UI fixture figures are not real trading PnL")
    dest.write_text(json.dumps(review,indent=2,allow_nan=False),encoding="utf-8")
    print(json.dumps(dict(status=review["status"],sources=len(sources),builds=len(binaries),native_fills=native["filled_positions"],native_settings_cases=len(control_cases),activation_claimed=False)),flush=True)


if __name__=="__main__": main()
