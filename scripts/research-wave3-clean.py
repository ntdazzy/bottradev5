"""Reproducible clean study. Entry points: m1, ticks, prefix; no trading API."""
import argparse
import csv
import hashlib
import json
import os
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import wave3_clean_signals as S
import wave3_clean_engine as E

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "docs/research/43-wave3-clean-lock.json"
LOCK_SHA = "1e14be34526797e2851573381eef806c4608e87df32e007e6b43d35dbdcd3e09"
COMMON = Path(os.environ["APPDATA"]) / "MetaQuotes/Terminal/Common/Files/Wave3/clean_20261002_v1"
DTYPE = np.dtype([("t", "<i8"), ("bid", "<f8"), ("ask", "<f8")])


def read(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "x", encoding="utf-8", newline="") as f:
        if rows:
            w = csv.DictWriter(f, fieldnames=list(rows[0]), delimiter=";")
            w.writeheader()
            w.writerows(rows)


def save_json(path, value):
    with open(path, "x", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False)


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def load_source():
    if sha(LOCK) != LOCK_SHA:
        raise RuntimeError("CLEAN definition lock changed")
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    for p, expected in zip((S.F1, S.F2), lock["m1_sha256"]):
        if sha(p) != expected:
            raise RuntimeError(f"Original source changed: {p}")
    S.check_lock()
    bars = S.load_m1()
    times = [r[0] for r in bars]
    m5 = S.resample(bars, 300)
    sig, ambiguous = S.build_signals(bars, m5)
    for s in sig:
        s["entry_epoch"] = S.pt(s["entry_time"])
    pivots = S.trail_events(m5, bars)
    return bars, times, m5, sig, pivots, ambiguous


def compare_signals(actual, expected):
    a = {r["signal_id"]: r for r in actual}
    b = {r["signal_id"]: r for r in expected}
    if set(a) != set(b):
        raise AssertionError(f"signal IDs changed: {len(set(a)^set(b))}")
    checked = 0
    for key in b:
        for col, value in b[key].items():
            if col not in a[key]:
                continue
            av = a[key][col]
            try:
                x, y = float(av), float(value)
                if not (np.isnan(x) and np.isnan(y)) and not np.isclose(x, y, rtol=0, atol=1e-9):
                    raise AssertionError((key, col, x, y))
            except ValueError:
                if str(av) != str(value):
                    raise AssertionError((key, col, av, value))
            checked += 1
    return checked


def stats(rows):
    vals = [float(r["R"]) for r in rows if r["R"] != ""]
    eq = peak = dd = 0.
    for x in vals:
        eq += x
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
    return dict(n=len(rows), resolved=len(vals), mean_R=sum(vals)/len(vals) if vals else None,
                sum_R=sum(vals), closed_trade_DD_R=dd, statuses=dict(Counter(r["status"] for r in rows)))


def summary(rows, sm):
    selected, blocked = E.select_baskets(rows, sm)
    out = {"raw": stats(rows), "one_basket": stats(selected), "blocked": len(blocked)}
    out["years"] = {y: stats([r for r in selected if r["year"] == y]) for y in sorted({r["year"] for r in rows})}
    out["months"] = {m: stats([r for r in selected if r["month"] == m]) for m in sorted({r["month"] for r in rows})}
    out["sides"] = {}
    for side in ("BUY", "SELL"):
        side_rows = [r for r in selected if r["side"] == side]
        out["sides"][side] = {"all": stats(side_rows),
            "years": {y: stats([r for r in side_rows if r["year"] == y]) for y in out["years"]},
            "months": {m: stats([r for r in side_rows if r["month"] == m]) for m in out["months"]}}
    return out, {r["signal_id"] for r in selected}


def compare_old(rows, sm, out):
    old = {r["signal_id"]: r for r in read(ROOT / "local/wave3-v2c/results_corrected.csv")
           if r["variant"] == "H70_STRUCT"}
    old_selected, free = set(), -1
    for s in sorted(sm.values(), key=lambda r: (r["entry_epoch"], r["signal_id"])):
        if int(s["m1_entry_idx"]) > free:
            old_selected.add(s["signal_id"])
            free = int(old[s["signal_id"]]["end_idx"])
    new_selected, _ = E.select_baskets(rows, sm)
    new_ids = {r["signal_id"] for r in new_selected}
    changes = []
    for r in rows:
        before = old[r["signal_id"]]
        delta = float(r["R"]) - float(before["R"]) if r["R"] != "" else ""
        reasons = []
        if r["status"] in ("AMBIGUOUS", "OUTCOME_INCOMPLETE"):
            reasons.append(r["status"])
        if delta != "" and abs(delta) > 1e-9:
            if r["status"] == "GAP_STOP": reasons.append("EXECUTABLE_GAP_PRICE")
            elif r["runner_R_changed"]: reasons.append("RUNNER_FORMED_BEFORE_ENTRY")
            elif r["status"].startswith("TIMEOUT"): reasons.append("TIMEOUT_FIRST_QUOTE")
            else: reasons.append("CAUSAL_EVENT_ORDER")
        was, now = r["signal_id"] in old_selected, r["signal_id"] in new_ids
        if was != now: reasons.append("ONE_BASKET_SELECTION")
        changes.append(dict(signal_id=r["signal_id"], side=r["side"], old_R=before["R"],
            new_R=r["R"], delta_R=delta, old_exit=before["exit"], new_exit=r["status"],
            old_selected=int(was), new_selected=int(now), reasons="|".join(reasons)))
    write(out / "old_vs_clean.csv", changes)
    return {"old_selected":len(old_selected), "new_selected":len(new_ids),
        "added":len(new_ids-old_selected), "removed":len(old_selected-new_ids),
        "raw_R_changed":sum(r["delta_R"] != "" and abs(r["delta_R"])>1e-9 for r in changes),
        "old_selected_R_changed":sum(r["old_selected"] and r["delta_R"] != "" and abs(r["delta_R"])>1e-9 for r in changes),
        "reason_counts":dict(Counter(reason for r in changes for reason in r["reasons"].split("|") if reason))}


def run_m1(out):
    out.mkdir(parents=True, exist_ok=True)
    if (out / "signals.csv").exists():
        raise RuntimeError("Run exists; choose a new --out, never overwrite evidence")
    started = time.perf_counter()
    bars, times, m5, sig, pivots, ambiguous = load_source()
    checked = compare_signals(sig, read(ROOT / "local/wave3-v2/signals.csv"))
    write(out / "signals.csv", sig)
    candidates = [s for s in sig if s["family_B"] and S.m4(s)]
    sm = {s["signal_id"]:s for s in candidates}
    kt = [p.known for p in pivots]
    rows, conservative = [], []
    for s in candidates:
        trail = E.local_pivots(pivots, kt, s["entry_epoch"], s["entry_epoch"]+86400+4*86400)
        p, _ = E.simulate_m1(s, bars, times, trail)
        r = E.result(s, p, times, "M1_APPROX", (times[-1]+60)*1000)
        old_runner, _ = E.simulate_m1(s, bars, times, trail, require_formed=False)
        r["runner_R_changed"] = int(p.r != old_runner.r)
        r["without_formation_guard_R"] = old_runner.r if old_runner.r is not None else ""
        rows.append(r)
        cp, _ = E.simulate_m1(s, bars, times, trail, conservative=True)
        conservative.append(E.result(s, cp, times, "M1_CONSERVATIVE", (times[-1]+60)*1000))
    report, chosen = summary(rows, sm)
    report["old_comparison"] = compare_old(rows, sm, out)
    for r in rows: r["selected"] = int(r["signal_id"] in chosen)
    write(out / "m1_results.csv", rows)
    write(out / "m1_conservative.csv", conservative)
    report["conservative"], _ = summary(conservative, sm)
    report["signal_parity"] = {"signals":len(sig), "fields_compared":checked, "different":0,
        "family_B":sum(s["family_B"] for s in sig), "M4":len(candidates), "dual_pivots_skipped":ambiguous}
    report["runner"] = {"candidates_with_rejected_pre_entry":sum(r["rejected_pre_entry"]>0 for r in rows),
        "outcomes_changed_by_formation_guard":sum(r["runner_R_changed"] for r in rows)}
    report["seconds"] = time.perf_counter()-started
    save_json(out / "m1_summary.json", report)
    provenance = {"lock_sha256":LOCK_SHA, "inputs":{str(p):sha(p) for p in (S.F1,S.F2)},
        "source":{str(p.relative_to(ROOT)):sha(p) for p in [Path(__file__), ROOT/"scripts/wave3_clean_engine.py", ROOT/"scripts/wave3_clean_signals.py"]}}
    save_json(out / "provenance.json", provenance)
    # Export only calendar days needed by frozen 2026 candidates, within the original data cutoff.
    days=set()
    cutoff=times[-1]+60
    for s in candidates:
        if s["year"] != "2026": continue
        a=(s["entry_epoch"]//86400)*86400
        end=min(s["entry_epoch"]+5*86400,cutoff)
        while a<end:
            days.add(datetime.fromtimestamp(a,timezone.utc).strftime("%Y.%m.%d")); a+=86400
    COMMON.mkdir(parents=True,exist_ok=True)
    (COMMON/"tick_days.txt").write_text("\n".join(sorted(days))+"\n",encoding="utf-8")
    print(json.dumps({"m1":report["one_basket"],"parity":report["signal_parity"],
                      "old":report["old_comparison"],"tick_days":len(days),"seconds":report["seconds"]}),flush=True)


def tick_window(folder, begin, end):
    chunks=[]; invalid_days=[]
    day=(begin//86400000)*86400000
    while day<=end:
        name=datetime.fromtimestamp(day/1000,timezone.utc).strftime("%Y%m%d")
        p=folder/(name+".bin")
        if not p.exists() or not (folder/(name+".ok")).exists():
            invalid_days.append(name)
        elif p.stat().st_size % 24:
            raise RuntimeError(f"Invalid binary length: {p}")
        else:
            marker=(folder/(name+".ok")).read_text(encoding="utf-8-sig").strip().split(";")
            if len(marker)!=7 or marker[1]!="OK" or int(marker[2])*24!=p.stat().st_size:
                raise RuntimeError(f"Incomplete/corrupt tick export marker: {p}")
            if p.stat().st_size:
                q=np.memmap(p,dtype=DTYPE,mode="r")
                if int(q["t"][0])!=int(marker[4]) or int(q["t"][-1])!=int(marker[5]):
                    raise RuntimeError(f"Tick export endpoints differ: {p}")
                left=np.searchsorted(q["t"],begin); right=np.searchsorted(q["t"],end,side="right")
                chunks.append(q[left:right])
        day+=86400000
    return np.concatenate(chunks) if chunks else np.empty(0,dtype=DTYPE),invalid_days


def run_ticks(out, tickdir):
    if (out/"tick_summary.json").exists(): raise RuntimeError("Tick results already exist")
    started=time.perf_counter()
    bars,times,m5,sig,pivots,_=load_source()
    cand=[s for s in sig if s["family_B"] and S.m4(s) and s["year"]=="2026"]
    sm={s["signal_id"]:s for s in cand}; kt=[p.known for p in pivots]
    cutoff=(times[-1]+60)*1000-1
    by_stress={s.name:[] for s in E.STRESSES}
    for ix,s in enumerate(cand):
        begin=s["entry_epoch"]*1000
        end=min(begin+5*86400000,cutoff)
        quotes,missing_days=tick_window(tickdir,begin,end)
        if len(quotes) and (np.any(np.diff(quotes["t"])<0) or np.any(quotes["bid"]<=0) or np.any(quotes["ask"]<quotes["bid"])):
            raise RuntimeError(f"Invalid tick ordering/quote {s['signal_id']}")
        present=np.unique(quotes["t"]//60000)
        trail=E.local_pivots(pivots,kt,begin//1000,end//1000)
        for stress in E.STRESSES:
            p,_=E.simulate_ticks(s,quotes,trail,stress)
            r=E.result(s,p,times,"REAL_TICK_"+stress.name,cutoff)
            end_check=p.exit_ms if p and p.status!="ACTIVE" else min(end,p.deadline if p else end)
            missing_minutes=E.missing_tick_minutes(times,present,s["entry_epoch"],end_check)
            bad_day=any(s["entry_time"][:10].replace(".","")<=day<=datetime.fromtimestamp(end_check/1000,timezone.utc).strftime("%Y%m%d") for day in missing_days)
            if len(missing_minutes) or bad_day or p is None:
                r["status"]="MISSING_TICK"; r["R"]=""
                # Reuse the same conservative occupancy policy as unresolved M1 paths.
                unresolved=E.result(s,None,times,r["model"],cutoff)
                r["release_ms"]=unresolved["release_ms"]
            r["missing_minutes"]=len(missing_minutes)
            r["tick_count"]=len(quotes)
            r["fill_delay_ms"]=(p.entry_ms-begin) if p else ""
            by_stress[stress.name].append(r)
        if (ix+1)%20==0: print("tick candidates",ix+1,"/",len(cand),flush=True)
    reports={}; allrows=[]
    for name,rows in by_stress.items():
        reports[name],chosen=summary(rows,sm)
        for r in rows: r["selected"]=int(r["signal_id"] in chosen)
        allrows.extend(rows)
    write(out/"tick_results.csv",allrows)
    m1={r["signal_id"]:r for r in read(out/"m1_results.csv")}
    paired=[]
    for r in by_stress["base"]:
        b=m1[r["signal_id"]]
        paired.append(dict(signal_id=r["signal_id"],side=r["side"],m1_status=b["status"],tick_status=r["status"],
            m1_R=b["R"],tick_R=r["R"],delta_R=float(r["R"])-float(b["R"]) if r["R"]!="" and b["R"]!="" else "",
            m1_selected=b["selected"],tick_selected=r["selected"],
            m1_entry=b["entry"],tick_entry=r["entry"],m1_exit_ms=b["exit_ms"],tick_exit_ms=r["exit_ms"]))
    write(out/"m1_vs_tick.csv",paired)
    reports["seconds"]=time.perf_counter()-started
    reports["stress_definitions"]=[E.asdict(s) for s in E.STRESSES]
    reports["paired"]={"m1_ambiguous_resolved_by_tick":sum(r["m1_status"]=="AMBIGUOUS" and r["tick_R"]!="" for r in paired),
        "R_delta_gt_001":sum(r["delta_R"]!="" and abs(r["delta_R"])>.01 for r in paired),
        "selection_changed":sum(int(r["m1_selected"])!=r["tick_selected"] for r in paired)}
    save_json(out/"tick_summary.json",reports)
    save_json(out/"tick_provenance.json",{"manifest_sha256":sha(tickdir/"tick_manifest.csv"),
        "binaries":{p.name:sha(p) for p in sorted(tickdir.glob("*.bin")) if p.stem.isdigit()},
        "source":{p.name:sha(p) for p in [Path(__file__),ROOT/"scripts/wave3_clean_engine.py"]}})
    print(json.dumps({k:v["one_basket"] for k,v in reports.items() if isinstance(v,dict) and "one_basket" in v}),flush=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("mode",choices=["m1","ticks","prefix","tick-prefix"])
    parser.add_argument("--out",type=Path,default=ROOT/"local/wave3-clean-20261002")
    parser.add_argument("--tick-dir",type=Path,default=COMMON)
    args=parser.parse_args()
    if args.mode=="m1": run_m1(args.out)
    elif args.mode=="ticks": run_ticks(args.out,args.tick_dir)
    elif args.mode=="prefix":
        from wave3_clean_audit import run_prefix
        run_prefix(args.out)
    else:
        from wave3_clean_audit import run_tick_prefix
        run_tick_prefix(args.out,args.tick_dir)


if __name__=="__main__": main()
