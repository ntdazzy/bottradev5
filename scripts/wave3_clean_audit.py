"""Whole-prefix signal/indicator/pivot and every-candidate management audit."""
import importlib.util
from bisect import bisect_left, bisect_right
from datetime import datetime, timezone
from pathlib import Path
import time
import numpy as np
import wave3_clean_signals as S
import wave3_clean_engine as E


class Prefix:
    """Read barrier: the simulator cannot access any suffix values."""
    def __init__(self, values, length):
        self.values, self.length = values, length
    def __len__(self):
        return self.length
    def __getitem__(self, index):
        if index < 0: index += self.length
        if not 0 <= index < self.length: raise IndexError(index)
        return self.values[index]


def run_prefix(out):
    spec=importlib.util.spec_from_file_location("clean_driver",Path(__file__).with_name("research-wave3-clean.py"))
    D=importlib.util.module_from_spec(spec); spec.loader.exec_module(D)
    if (out/"prefix_audit.json").exists(): raise RuntimeError("Prefix evidence already exists")
    started=time.perf_counter()
    bars,times,m5,signals,pivots,_=D.load_source()
    full_state=S.indicator_state(m5)
    full_events,_=S.events_m5(m5,bars)
    cuts=[]
    for year in range(2023,2027):
        for month in range(1,13):
            t=int(datetime(year,month,1,tzinfo=timezone.utc).timestamp())
            if times[0]<t<times[-1]: cuts.append(t)
    # Include non-boundary cuts, the full-history end, and every historical year-end.
    cuts += [S.pt(t) for t in ("2023.06.01 12:02:00","2024.06.01 12:04:00",
                              "2025.06.02 12:03:00","2026.06.01 12:01:00")]
    cuts=sorted(set(cuts+[times[-1]]))
    evidence=[]; total_fields=0; state_rows=0; pivot_rows=0
    for cut in cuts:
        pre=bars[:bisect_right(times,cut)]
        pm5=[b for b in S.resample(pre,300) if b[0]+300<=cut]
        ps,_=S.build_signals(pre,pm5)
        expected=[s for s in signals if S.pt(s["known_time"])<=cut and s["entry_epoch"]<=cut]
        n=D.compare_signals(ps,expected)
        indicators=S.indicator_state(pm5)
        np.testing.assert_allclose(indicators,full_state[:len(pm5)],rtol=0,atol=1e-9,equal_nan=True)
        pe,_=S.events_m5(pm5,pre)
        fe=[e for e in full_events if e[0]<=cut]
        if pe!=fe: raise AssertionError(("pivot prefix",S.ft(cut)))
        pp=S.trail_events(pm5,pre)
        if pp!=[p for p in pivots if p.known<=cut]: raise AssertionError(("accepted pivot state",S.ft(cut)))
        total_fields+=n; state_rows+=len(pm5); pivot_rows+=len(pe)
        evidence.append({"cut":S.ft(cut),"signals":len(ps),"indicator_rows":len(pm5),"pivots":len(pe),"pass":True})
        print("prefix",S.ft(cut),"all signals",len(ps),"state rows",len(pm5),"PASS",flush=True)
    candidates=[s for s in signals if s["family_B"] and S.m4(s)]
    kt=[p.known for p in pivots]
    management_runs=management_states=0
    for ix,s in enumerate(candidates):
        trail=E.local_pivots(pivots,kt,s["entry_epoch"],s["entry_epoch"]+5*86400)
        _,full=E.simulate_m1(s,bars,times,trail,trace=True)
        indexes={1,len(full)//3,2*len(full)//3,len(full)}
        # Explicitly cut around every partial and runner stop update as well.
        for j in range(1,len(full)):
            if any(full[j][1][key]!=full[j-1][1][key] for key in ("hit2_ms","stop","status")):
                indexes.update((j,j+1))
        for n in sorted(i for i in indexes if 0<i<=len(full)):
            cut=full[n-1][0]//1000
            end=bisect_left(times,cut)
            limited=[p for p in trail if p.known<cut]
            _,pre=E.simulate_m1(s,Prefix(bars,end),Prefix(times,end),limited,trace=True)
            if pre!=full[:n]: raise AssertionError(("management prefix",s["signal_id"],cut))
            # Every persistent field must survive restart without loss of state.
            for _,snapshot in pre:
                if E.Position(**snapshot).snapshot()!=snapshot: raise AssertionError("restart snapshot")
            management_runs+=1; management_states+=len(pre)
        if (ix+1)%200==0: print("management prefix candidates",ix+1,"PASS",flush=True)
    rows=D.read(out/"m1_results.csv")
    for r in rows:
        r["release_ms"]=int(r["release_ms"]); r["exit_ms"]=int(r["exit_ms"])
    sm={s["signal_id"]:s for s in candidates}
    chosen,_=E.select_baskets(rows,sm)
    for cut in cuts:
        prefix=[]
        for r in rows:
            if sm[r["signal_id"]]["entry_epoch"]>=cut: continue
            q=dict(r)
            if q["exit_ms"]>cut*1000 or q["status"] in ("AMBIGUOUS","OUTCOME_INCOMPLETE"):
                q["release_ms"]=max(cut*1000+1,q["release_ms"])
            prefix.append(q)
        sel,_=E.select_baskets(prefix,sm)
        expected=[r["signal_id"] for r in chosen if sm[r["signal_id"]]["entry_epoch"]<cut]
        if [r["signal_id"] for r in sel]!=expected: raise AssertionError(("portfolio prefix",cut))
    report={"pass":True,"cuts":evidence,"signal_fields_compared":total_fields,
            "indicator_state_rows_compared":state_rows,"raw_pivot_rows_compared":pivot_rows,
            "management_candidates":len(candidates),"management_prefix_runs":management_runs,
            "management_state_snapshots_compared":management_states,"portfolio_prefix_cuts":len(cuts),
            "seconds":time.perf_counter()-started,
            "scope":"All signals and indicator/pivot state at every listed cutoff; every M4 candidate management history at prefix cuts and each management transition. Not every mathematically possible cutoff."}
    D.save_json(out/"prefix_audit.json",report)
    print("PREFIX_ALL_PASS",len(cuts),"signal cuts",management_runs,"management cuts",flush=True)


def run_tick_prefix(out,tickdir):
    spec=importlib.util.spec_from_file_location("clean_driver",Path(__file__).with_name("research-wave3-clean.py"))
    D=importlib.util.module_from_spec(spec); spec.loader.exec_module(D)
    if (out/"tick_prefix_audit.json").exists(): raise RuntimeError("Tick prefix evidence already exists")
    started=time.perf_counter()
    bars,times,m5,signals,pivots,_=D.load_source()
    candidates=[s for s in signals if s["family_B"] and S.m4(s) and s["year"]=="2026"]
    kt=[p.known for p in pivots]; cutoff=(times[-1]+60)*1000-1
    comparisons=0
    for ix,s in enumerate(candidates):
        begin=s["entry_epoch"]*1000
        quotes,_=D.tick_window(tickdir,begin,min(begin+5*86400000,cutoff))
        if not len(quotes): raise AssertionError(("No ticks for prefix audit",s["signal_id"]))
        trail=E.local_pivots(pivots,kt,begin//1000,int(quotes["t"][-1])//1000)
        for stress in (E.STRESSES[0],E.STRESSES[-1]):
            full,_=E.simulate_ticks(s,quotes,trail,stress)
            if full is None: raise AssertionError(("Invalid tick prefix entry",s["signal_id"]))
            finish=full.exit_ms if full.exit_ms else int(quotes["t"][-1])
            cuts={full.entry_ms,full.entry_ms+(finish-full.entry_ms)//2,finish}
            if full.hit2_ms>=0: cuts.update((full.hit2_ms,full.hit2_ms+1))
            for cut in sorted(cuts):
                limited_quotes=quotes[:np.searchsorted(quotes["t"],cut,side="right")]
                limited_pivots=[p for p in trail if p.known*1000<=cut]
                a,_=E.simulate_ticks(s,quotes,trail,stress,until_ms=cut)
                b,_=E.simulate_ticks(s,limited_quotes,limited_pivots,stress)
                if a.snapshot()!=b.snapshot(): raise AssertionError(("Tick prefix state",s["signal_id"],stress.name,cut))
                if E.Position(**b.snapshot()).snapshot()!=b.snapshot(): raise AssertionError("tick state restart")
                comparisons+=1
        if (ix+1)%40==0: print("tick prefix",ix+1,"/",len(candidates),"PASS",flush=True)
    D.save_json(out/"tick_prefix_audit.json",dict(passed=True,candidates=len(candidates),
        scenarios=[E.STRESSES[0].name,E.STRESSES[-1].name],state_comparisons=comparisons,
        seconds=time.perf_counter()-started,
        scope="Physical quote/pivot prefixes versus bounded full arrays; all Position fields; entry, midpoint, hit2 and exit for every 2026 candidate, base and combined stress"))
    print("TICK_PREFIX_ALL_PASS",len(candidates),"candidates",comparisons,"states",flush=True)
