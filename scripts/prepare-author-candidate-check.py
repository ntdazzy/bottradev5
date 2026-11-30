"""Use only frozen97 bars and checked101/109 source tapes for pure MQL5 comparison."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "local/author-candidates-20261010"
BASE = ROOT / "local/luxalgo-research-20261009/exit-transfer-v1"
READ = lambda p: json.loads(p.read_text(encoding="utf-8"))


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(); p.add_argument("--run", required=True); args = p.parse_args()
    assert args.run.replace("_", "").isalnum()
    assert sha(BASE/"data/receipt.json") == "82db243867a2c6d763b5afe21f7f557a048c510dbf08e896ba8f9dc686259c6b"
    sources = [("reversal123", ROOT/"docs/pine/luxalgo-library-20261007/all-sources/1-2-3-reversal.pine",
                "89e2b4ca522d7a796cc18ced1b9319428eaa6e710a8c2f663dcc41571ce33e45",
                ROOT/"local/luxalgo-research-20261009/reversal123-stop-v1/signals-export-v2"),
               ("trap", ROOT/"docs/pine/luxalgo-library-20261007/all-sources/3-step-institutional-trap.pine",
                "2e3f2e80877f6b9252ae19457002701b83304cf27eb23a26e854c77876f5c402",
                ROOT/"local/luxalgo-research-20261010/institutional-trap-v1/signals-export-v1"),
               ("supertrend",ROOT/"docs/pine/luxalgo-library-20261007/all-sources/supertrend.pine",
                "cc17a3bd95bd1da4487207ec3019bea9f8d283422552282ffc79712c9304bc82",
                ROOT/"local/luxalgo-research-20261009/exit-transfer-batch-v2/signals-export-v1"),
               ("fvg",ROOT/"docs/pine/luxalgo-library-20261007/all-sources/fvg-instantaneous-mitigation-signals.pine",
                "a0a347174dde0bcdb237cd4f2785f08e7d58601b1d0e8b8d356e48a47553ca78",BASE/"signals-export-v1"),
               ("rsi",ROOT/"docs/pine/luxalgo-library-20261007/all-sources/rsi-failure-swing.pine",
                "e6c4f434fc32b424ca6a96101b19bff51fd81f3dce1ae0b7094dc2617caf43fb",ROOT/"local/luxalgo-research-20261009/exit-transfer-batch-v2/signals-export-v1"),
               ("rubber",ROOT/"docs/pine/luxalgo-library-20261007/all-sources/rubber-band-liquidity-signals.pine",
                "63dd63049a5c5c819861da0a5699f788ca7047d2fdfd350b01b33999663f9565",ROOT/"local/luxalgo-research-20261009/exit-transfer-batch-v3/signals-export-v1"),
               ("retest",ROOT/"docs/pine/luxalgo-library-20261007/all-sources/retest-break-setup.pine",
                "5b2d935753c0b14ceb8dfbdb8fb1942b1844addcfd72f84b86a5991d9c9aa1ea",ROOT/"local/luxalgo-research-20261010/retest-break-v1/signals-export-v1"),
               ("reclaim",ROOT/"docs/pine/luxalgo-library-20261007/all-sources/reclaimed-order-block.pine",
                "2c9b1689c1d30cbfba9f6c07fa1333a1041ff9150f868a87a6750b3f364a8f3f",ROOT/"local/luxalgo-research-20261009/reclaimed-ob-v1/signals-export-v1"),
               ("swingtest",ROOT/"docs/pine/luxalgo-library-20261007/all-sources/breakouts-with-tests-retests.pine",
                "6237fad5ad6ae5c721fdf55a56a92e2371ba12671696a7fe899984bb61d68c74",ROOT/"local/luxalgo-research-20261010/swings-modes-v1/signals-export-v1"),
               ("eighty",ROOT/"docs/pine/luxalgo-library-20261007/all-sources/80-percent-rule.pine",
                "25b20c97beb5cb8dc20249fedca16c5dc41e0a8bdc8ad08c761e82d3c85306c8",ROOT/"local/luxalgo-research-20261010/eighty-percent-v1/signals-full-v1")]
    folder = WORK/args.run; assert not folder.exists(); folder.mkdir(parents=True)
    common = Path(os.environ["APPDATA"])/"MetaQuotes/Terminal/Common/Files"
    native = common/"ResearchSignals/candidate_checks"/args.run; assert not native.exists(); native.mkdir(parents=True)
    manifest, cases = [], []
    for market in READ(BASE/"data/receipt.json")["datasets"]:
        input_path = Path(market["path"]); assert sha(input_path) == market["sha256"]
        bars = READ(input_path); stem = f"{market['symbol']}_m{market['minutes']}"
        raw = native/(stem+".csv")
        with raw.open("x", newline="") as f:
            w=csv.DictWriter(f,fieldnames=["openTime","closeTime","open","high","low","close","volume"]); w.writeheader(); w.writerows(bars)
        for kind,source,expected,reference_dir in sources:
            assert sha(source) == expected
            receipt = READ(reference_dir/"receipt.json")
            source_id={"supertrend":"supertrend","rsi":"rsi-failure","rubber":"rubber-band","retest":"retest-break-setup","swingtest":"swings-test"}.get(kind)
            reference = next(d for d in receipt["datasets"] if d["symbol"]==market["symbol"] and d["minutes"]==market["minutes"] and
                             (source_id is None or d.get("id")==source_id))
            tape = Path(reference["path"]); assert sha(tape) == reference["output_sha256"]
            out = native/f"{kind}_{stem}.csv"
            limit = min(len(bars)-1,max(80,len(bars)//3))
            prefix = native/f"{kind}_{stem}_prefix.csv"
            relative = lambda file: str(file.relative_to(common)).replace("/","\\")
            manifest += [[kind,relative(raw),relative(out),market["minutes"],0], [kind,relative(raw),relative(prefix),market["minutes"],limit]]
            cases.append({"kind":kind,"symbol":market["symbol"],"minutes":market["minutes"],"bars":len(bars),"input":str(raw),"input_sha256":sha(raw),
                          "source":str(source),"source_sha256":expected,"reference":str(tape),"reference_sha256":sha(tape),
                          "output":str(out),"prefix_output":str(prefix),"prefix_bars":limit})
    schedule = native/"manifest.csv"
    with schedule.open("x",newline="") as f:
        w=csv.writer(f); w.writerow(["case","input","output","minutes","limit"]); w.writerows(manifest)
    result={"run":args.run,"authority":"FROZEN_BAR_DATA_ONLY_NO_MONEY_NO_ORDERS","manifest":str(schedule),"manifest_sha256":sha(schedule),
            "manifest_relative":str(schedule.relative_to(common)).replace("/","\\"),"cases":cases,"runs":len(manifest)}
    (folder/"prepared.json").write_text(json.dumps(result,indent=2,allow_nan=False),encoding="utf-8")
    print(json.dumps({"status":"PREPARED","cases":len(cases),"native_runs":len(manifest),"authority":result["authority"]}),flush=True)


if __name__ == "__main__": main()
