"""CENT10 (WAVE3-SETUP1-DEMO-5-CENT10): check live recovery evidence and bind the demo launch to tested source/config.

Separate copy of prepare-wave3-demo-enable.py (H50, unchanged). It never reads or writes the H50/v4 files.
Writes three NEW files and refuses to overwrite any of them (nor an existing CENT10 dataset):
  - Common/Files/Wave3/demo/WAVE3-SETUP1-DEMO-5-CENT10/qualification.json  (the receipt the EA checks)
  - lab/wave3_demo_auto_v5_cent10_ready.json  (template + the tested account_key + config_hash)
  - local/wave3-cent10-65/live-recovery-verification.json  (copy of the receipt)
The template lab/wave3_demo_auto_v5_cent10.json stays unchanged (account_key PENDING_ENABLE).

Evidence (controlled cases, BTCUSDm only, made with run-wave3-demo-recovery-cent10.ps1):
  --evidence        H50 path, -UnitCap 2: preflight, A..D before/after, offline_retry, reconnected,
                    mismatch_local_full, mismatch_volume_full, mismatch_sl_full, cleanup, mismatch_closed_full
  --whole-evidence  WHOLE path, -UnitCap 1: preflight, W_before (OPEN), W_after (SNAPSHOT), whole_target (TARGET)
  --unit            selftest.json of the CENT10 MQL5 self-test (failed 0, passed >= 410)
"""
import argparse
import hashlib
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMMON = Path(os.environ.get("APPDATA", "")) / "MetaQuotes/Terminal/Common/Files"
VERSION = "WAVE3-SETUP1-DEMO-5-CENT10"
BASE_REL = "local/wave3-cent10-65"
TEMPLATE_REL = "lab/wave3_demo_auto_v5_cent10.json"
READY_REL = "lab/wave3_demo_auto_v5_cent10_ready.json"
RECEIPT_COPY_REL = BASE_REL + "/live-recovery-verification.json"
ISOLATED_EX5_REL = BASE_REL + "/terminal/MQL5/Experts/BotVang/Wave3DemoCent10Executor.ex5"
EXECUTOR = "Experts/BotVang/Wave3DemoCent10Executor.ex5"
PENDING = "PENDING_ENABLE"
RISK = 10.0
UNIT_MIN = 410
DAY_MS = 86400000
SAME = ["position_id", "deal_id", "entry_order", "side", "volume", "entry", "initial_sl", "sl", "desired_sl",
        "fill_ms", "deadline_ms", "hit1_ms", "hit2_ms", "partial_done", "runner_ms", "runner_volume", "action_sequence",
        "broker_id", "broker_sl", "whole", "management", "initial_volume", "target_attempts"]
H50_FILES = ["plan", "A_before", "A_after", "B_before", "B_after", "C_before", "C_after", "D_before", "D_after",
             "offline_retry", "reconnected", "mismatch_local_full", "mismatch_volume_full", "mismatch_sl_full",
             "cleanup", "mismatch_closed_full"]
WHOLE_FILES = ["W_before", "W_after", "whole_target"]


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def read(p):
    return json.loads(Path(p).read_text(encoding="utf-8-sig"))


def close(a, b):
    return abs(float(a) - float(b)) < 1e-9


def check_preflight(folder, expected_source):
    d = read(folder / "preflight.json")
    assert d.get("schema") == "WAVE3-DEMO-PREFLIGHT-1" and d.get("version") == VERSION, (folder.name, "preflight version")
    if expected_source is not None:
        assert d.get("source_hash") == expected_source, (folder.name, "preflight source")
    assert d["tester"] == 0 and d["account_demo"] == 1 and d["connected"] == 1 and d["snapshot_ok"] == 1, (folder.name, "preflight state")
    assert d["symbol"] == "BTCUSDm" and d["other_experts"] == 0 and d["all_positions"] == 0, (folder.name, "preflight must be BTC, flat, no expert")
    assert float(d["volume_step"]) > 0, (folder.name, "volume step")
    return d


def verify(evidence, whole_evidence, expected_source=None):
    """Return (A_before, whole W_before, comparisons, {file: sha}) or raise AssertionError."""
    evidence, whole_evidence = Path(evidence).resolve(), Path(whole_evidence).resolve()
    # Hash keys are "<folder>/<file>" under one shared parent (Common/Files/Wave3/demo_live_tests).
    assert evidence != whole_evidence and evidence.parent == whole_evidence.parent, "H50 and WHOLE evidence need two sibling folders"
    loaded = {}

    def proof(folder, name):
        p = folder / (name + ".json")
        d = read(p)
        assert d.get("version") == VERSION, (name, "wrong version")
        if expected_source is not None:
            assert d.get("source_hash") == expected_source, (name, "wrong source")
        assert d["passed"] is True and d["tester"] == 0 and d["account_demo"] == 1, name
        assert d["dataset_kind"] == "LIVE_DEMO_TEST" and d["symbol"] == "BTCUSDm", (name, "controlled cases run on BTCUSDm only")
        assert close(d["risk_percent"], RISK), (name, "risk percent")
        loaded[str(p)] = d
        return d

    pre = check_preflight(evidence, expected_source)
    pre_w = check_preflight(whole_evidence, expected_source)
    loaded[str(evidence / "preflight.json")] = pre
    loaded[str(whole_evidence / "preflight.json")] = pre_w
    step = float(pre["volume_step"])
    assert close(step, pre_w["volume_step"]), "volume step changed between the two folders"
    plan = proof(evidence, "plan")
    assert plan["action"] == "PLAN" and plan["unit_cap"] == 2 and str(plan["reason"]).startswith("SIZE_AVAILABLE H50"), "plan must allow a 0.01/0.01 H50 test"
    a = proof(evidence, "A_before")
    assert a["action"] == "OPEN" and a["unit_cap"] == 2, "A_before must be OPEN with -UnitCap 2"
    assert a["whole"] == 0 and a["management"] == "H50", "A_before must be an H50 split"
    assert close(a["volume"], 2 * step) and close(a["runner_volume"], step), "A_before must be exactly two steps (0.01/0.01)"
    comparisons = {}
    for case in "ABCD":
        before, after = proof(evidence, case + "_before"), proof(evidence, case + "_after")
        assert before["active"] == after["active"] == 1 and after["broker_exists"] == 1, case
        assert before["account_key"] == after["account_key"] == a["account_key"], case
        diffs = [k for k in SAME if before[k] != after[k]]
        assert not diffs, (case, diffs)
        assert before["deadline_ms"] == before["fill_ms"] + DAY_MS, case
        comparisons[case] = dict(passed=True, compared_fields=len(SAME), differences=diffs)
    b, c, dd = (loaded[str(evidence / (n + ".json"))] for n in ["B_before", "C_before", "D_before"])
    assert a["hit1_ms"] < 0, "A must be before +1R"
    assert b["hit1_ms"] >= 0 and b["hit2_ms"] < 0, "B must be +1R, not +2R"
    assert c["partial_done"] == 1 and abs(c["volume"] / a["volume"] - .5) < 1e-8, "C must hold exactly the 50% runner"
    assert a["side"] * (dd["sl"] - a["initial_sl"]) > 0, "D must have tightened the runner stop"
    offline, reconnect = proof(evidence, "offline_retry"), proof(evidence, "reconnected")
    assert offline["connected"] == 0 and offline["active"] == 1 and offline["synchronized"] == 0
    assert reconnect["connected"] == 1 and reconnect["synchronized"] == 1 and reconnect["active"] == 1
    d_after = loaded[str(evidence / "D_after.json")]
    assert all(reconnect[k] == d_after[k] for k in SAME), "reconnect differs from D_after"
    for k in ["position_id", "fill_ms", "deadline_ms", "sl", "hit1_ms", "hit2_ms", "partial_done", "runner_ms", "action_sequence"]:
        assert offline[k] == reconnect[k], k
    for name in ["mismatch_local_full", "mismatch_volume_full", "mismatch_sl_full", "mismatch_closed_full"]:
        d = proof(evidence, name)
        assert d["fault_blocked"] is True and d["state_restored"] is True and d["no_new_requests"] is True, name
    cleanup = proof(evidence, "cleanup")
    assert cleanup["active"] == 0 and cleanup["broker_exists"] == 0, "cleanup must leave no position"
    # WHOLE path: one step, restart keeps the WHOLE state, the +2R close takes 100% (TARGET_2R_WHOLE).
    w = proof(whole_evidence, "W_before")
    assert w["action"] == "OPEN" and w["unit_cap"] == 1, "W_before must be OPEN with -UnitCap 1"
    assert w["whole"] == 1 and w["management"] == "WHOLE" and w["active"] == 1 and w["broker_exists"] == 1, "W_before must be a WHOLE position"
    assert close(w["volume"], step) and close(w["initial_volume"], step) and close(w["runner_volume"], 0), "W_before must be one step, no runner"
    assert w["partial_done"] == 0 and w["hit1_ms"] < 0 and w["hit2_ms"] < 0 and w["target_attempts"] == 0, "W_before must start untouched"
    assert w["deadline_ms"] == w["fill_ms"] + DAY_MS, "W deadline"
    w_after = proof(whole_evidence, "W_after")
    assert w_after["active"] == 1 and w_after["broker_exists"] == 1, "W_after must still hold the position"
    diffs = [k for k in SAME if w[k] != w_after[k]]
    assert not diffs, ("W", diffs)
    comparisons["W"] = dict(passed=True, compared_fields=len(SAME), differences=diffs)
    target = proof(whole_evidence, "whole_target")
    assert target["action"] == "TARGET" and target["status"] == "TARGET_2R_WHOLE", "whole_target must close as TARGET_2R_WHOLE"
    assert target["active"] == 0 and target["broker_exists"] == 0, "whole_target must close 100%"
    assert target["position_id"] in (0, w["position_id"]), "whole_target closed another position"
    keys = {d["account_key"] for d in loaded.values()}
    assert len(keys) == 1, "evidence from more than one account"
    hashes = {Path(p).parent.name + "/" + Path(p).name: sha(p) for p in loaded}
    return a, w, comparisons, hashes


def check_unit(unit):
    tests = read(unit)
    assert tests.get("version") == VERSION, "unit result of another version"
    assert tests["failed"] == 0 and tests["passed"] >= UNIT_MIN, "fresh CENT10 MQL5 self-test required (failed 0, passed >= 410)"
    return tests


def check_build(root):
    """Template, repo sources and the tested EX5 must equal the round-65 candidate."""
    candidate = read(root / BASE_REL / "candidate-build.json")
    assert candidate["version"] == VERSION, "candidate is not CENT10"
    template = read(root / TEMPLATE_REL)
    proposed = dict(candidate["proposed_config"])
    assert template["config"]["account_key"] == PENDING and template["config_hash"] == PENDING, "template must keep the placeholder"
    assert {k: v for k, v in template["config"].items() if k != "account_key"} == {k: v for k, v in proposed.items() if k != "account_key"}, "template differs from the tested proposed config"
    assert template["source_files"] == candidate["source_files"], "template source list differs from the candidate"
    assert template["binary_sha256"] == candidate["binaries"][EXECUTOR], "template EX5 differs from the candidate"
    hashes = {rel: sha(root / rel) for rel in template["source_files"]}
    source_hash = hashlib.sha256(json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    assert hashes == candidate["source_files"] and source_hash == candidate["source_hash"] == template["config"]["source_hash"], "repo source differs from the tested candidate"
    assert sha(root / ISOLATED_EX5_REL) == template["binary_sha256"], "tested EX5 in the cent10 terminal changed"
    return candidate, template, source_hash


def outputs(root, common, config):
    folder = common / config["folder"]
    return dict(dataset=folder / "demo_metadata.json", receipt=common / config["qualification"],
                ready=root / READY_REL, copy=root / RECEIPT_COPY_REL)


def write_outputs(paths, receipt, bundle):
    """Exclusive create only: any existing output (or CENT10 dataset) stops before the first write."""
    assert not paths["dataset"].exists(), "existing CENT10 forward dataset must not be overwritten"
    for key in ["receipt", "ready", "copy"]:
        assert not paths[key].exists(), "refusing to overwrite " + str(paths[key])
    paths["receipt"].parent.mkdir(parents=True, exist_ok=True)
    receipt_text = json.dumps(receipt, indent=2, separators=(",", ":"))
    with open(paths["receipt"], "x", encoding="utf8") as f:
        f.write(receipt_text)
    bundle = dict(bundle, receipt_sha256=sha(paths["receipt"]))
    with open(paths["ready"], "x", encoding="utf8") as f:
        f.write(json.dumps(bundle, indent=2))
    with open(paths["copy"], "x", encoding="utf8") as f:
        f.write(json.dumps(receipt, indent=2))
    return bundle


def make_receipt(account_key, source_hash, tests, evidence, whole_evidence, proof_hashes, comparisons, unit_sha256):
    # Key order matters: the EA reads the FIRST "passed"/"symbol"/... (W3JsonField), so the flags come
    # before the nested comparisons (which also hold "passed").
    return dict(version=VERSION, dataset_kind="LIVE_DEMO_TEST", account_key=account_key, source_hash=source_hash,
                symbol="BTCUSDm", target_symbol="XAUUSDm", user_authorized_btc_mechanical_test=True, passed=True,
                restart_A=True, restart_B=True, restart_C=True, restart_D=True, restart_W=True, whole_target=True,
                reconnect=True, missing_local=True, missing_broker=True, volume_mismatch=True, sl_mismatch=True, real_guard=True,
                risk_percent=RISK, unit_passed=tests["passed"], unit_failed=tests["failed"],
                evidence_root=str(Path(evidence).resolve().parent),
                evidence_directory=str(Path(evidence).resolve()), whole_evidence_directory=str(Path(whole_evidence).resolve()),
                evidence_sha256=proof_hashes, unit_sha256=unit_sha256, comparisons=comparisons,
                scope="Controlled real demo positions on BTCUSDm (unit cap 2 for H50, 1 for WHOLE); +1R/+2R states are fixtures, not natural targets or BTC strategy evidence.")


def prepare(evidence, whole_evidence, unit, root=ROOT, common=COMMON, dry_run=False):
    candidate, template, source_hash = check_build(root)
    a, w, comparisons, proof_hashes = verify(evidence, whole_evidence, candidate["source_hash"])
    tests = check_unit(unit)
    config = dict(template["config"], account_key=a["account_key"])
    assert list(config) == list(template["config"])
    config_hash = hashlib.sha256(json.dumps(config, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    receipt = make_receipt(a["account_key"], source_hash, tests, evidence, whole_evidence, proof_hashes, comparisons, sha(unit))
    bundle = dict(config=config, config_hash=config_hash, source_files=template["source_files"],
                  binary_sha256=template["binary_sha256"], template_sha256=sha(root / TEMPLATE_REL))
    paths = outputs(root, common, config)
    if dry_run:
        print(json.dumps(dict(passed=True, dry_run=True, would_write={k: str(v) for k, v in paths.items() if k != "dataset"},
                              config_hash=config_hash, source_hash=source_hash), indent=2))
        return None
    bundle = write_outputs(paths, receipt, bundle)
    print(json.dumps(dict(passed=True, tested_symbol="BTCUSDm", target_symbol=config["symbol"], source_hash=source_hash,
                          config_hash=config_hash, ready=str(paths["ready"]), receipt=str(paths["receipt"])), indent=2))
    return bundle


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--evidence", type=Path, required=True)
    p.add_argument("--whole-evidence", type=Path, required=True)
    p.add_argument("--unit", type=Path, required=True)
    p.add_argument("--dry-run", action="store_true", help="check everything, write nothing")
    args = p.parse_args()
    prepare(args.evidence, args.whole_evidence, args.unit, dry_run=args.dry_run)
