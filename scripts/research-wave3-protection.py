"""Round 47 reproducible runs and full-candidate causal state checks; no orders."""
import argparse
from bisect import bisect_left
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import time
import numpy as np
import wave3_clean_signals as S
import wave3_clean_engine as E
from wave3_clean_audit import Prefix
import wave3_protection as P

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('clean_driver', ROOT/'scripts/research-wave3-clean.py')
D = importlib.util.module_from_spec(spec); spec.loader.exec_module(D)
LOCK = ROOT/'docs/research/47-wave3-profit-protection-lock.json'
LOCK_SHA = '66da42cbf4b5aaaf4e80f1381f037182a0ba4b0f951fffd6965414cafdb4bc8b'
PARENT = ROOT/'local/wave3-clean-20261002-final'


def load(out):
    if D.sha(LOCK) != LOCK_SHA: raise RuntimeError('Round 47 lock changed')
    out.mkdir(parents=True, exist_ok=True)
    paths = [Path(__file__), ROOT/'scripts/wave3_protection.py', ROOT/'scripts/wave3_clean_engine.py',
             ROOT/'scripts/wave3_clean_signals.py', ROOT/'scripts/wave3_loss_paths.py', LOCK,
             ROOT/'scripts/research-wave3-clean.py', ROOT/'docs/WAVE3_MASTER_SPEC.md']
    manifest = dict(files={str(p.relative_to(ROOT)):D.sha(p) for p in paths},
                    inputs={str(p):D.sha(p) for p in (S.F1,S.F2)})
    path = out/'manifest.json'
    if path.exists():
        if json.loads(path.read_text(encoding='utf-8')) != manifest: raise RuntimeError('Run source changed; choose new output directory')
    else: D.save_json(path,manifest)
    bars,times,m5,signals,pivots,_ = D.load_source()
    checked = D.compare_signals(signals,D.read(PARENT/'signals.csv'))
    if not (out/'signal_parity.json').exists():
        D.save_json(out/'signal_parity.json',dict(signals=len(signals),fields=checked,different=0))
    candidates = [s for s in signals if s['family_B'] and S.m4(s)]
    signature = hashlib.sha256(json.dumps(manifest,sort_keys=True).encode()).hexdigest()
    return bars,times,candidates,pivots,signature


def compare_parent(row, old):
    for key in ('entry_ms','entry','status','R','exit_ms','release_ms','deadline_ms','hit2',
                'mfe','mae','trail_updates','rejected_pre_entry'):
        a,b = row[key],old[key]
        if key=='status' or a=='' or b=='':
            assert str(a)==str(b),(row['signal_id'],key,a,b)
        else: assert abs(float(a)-float(b))<1e-8,(row['signal_id'],key,a,b)


def finish(out,mode,rows,signals):
    sm = {s['signal_id']:s for s in signals}
    summaries = {}
    for v in P.VARIANTS:
        stresses = sorted({r['stress'] for r in rows if r['variant']==v})
        for stress in stresses:
            group = [r for r in rows if r['variant']==v and r['stress']==stress]
            summary,chosen = D.summary(group,sm)
            for r in group: r['selected']=int(r['signal_id'] in chosen)
            summaries[v+'_'+stress]=summary
    D.write(out/(mode+'_results.csv'),rows)
    D.save_json(out/(mode+'_summary.json'),summaries)


def portfolio_prefix(rows, signals, cut):
    prefix=[]
    for r in rows:
        if signals[r['signal_id']]['entry_epoch']*1000>cut:continue
        a=dict(r)
        # Ambiguity reserves through its deadline only, not indefinitely.
        if a['release_ms']>cut:a['release_ms']=cut+1
        prefix.append(a)
    return E.select_baskets(prefix,signals)[0]


def run_m1(out):
    if (out/'m1_results.csv').exists(): raise RuntimeError('M1 results exist; use a new output directory')
    started=time.perf_counter(); bars,times,cand,pivots,signature=load(out)
    old={r['signal_id']:r for r in D.read(PARENT/'m1_results.csv')}
    kt=[p.known for p in pivots]; rows=[]
    for ix,s in enumerate(cand):
        trail=E.local_pivots(pivots,kt,s['entry_epoch'],s['entry_epoch']+5*86400)
        for v in P.VARIANTS:
            p,_=P.simulate_m1(s,bars,times,trail,v)
            r=P.row(s,p,times,'M1_APPROX',(times[-1]+60)*1000,v,bars)
            r['stress']='base'; rows.append(r)
            if v=='P0': compare_parent(r,old[s['signal_id']])
        if (ix+1)%200==0: print('M1',ix+1,'/',len(cand),flush=True)
    finish(out,'m1',rows,cand)
    D.save_json(out/'m1_validation.json',dict(P0_parent_candidates=len(cand),different=0,seconds=time.perf_counter()-started))
    print('M1_DONE',len(rows),flush=True)


def tick_sources(out,tickdir):
    files=sorted(tickdir.glob('*.bin'))+sorted(tickdir.glob('*.ok'))
    hashes={p.name:D.sha(p) for p in files}
    path=out/'tick_sources.json'
    if path.exists():
        assert json.loads(path.read_text(encoding='utf-8'))==hashes,'Tick source changed'
    else: D.save_json(path,hashes)
    return D.sha(path)


def run_ticks(out,tickdir):
    if (out/'tick_results.csv').exists(): raise RuntimeError('Tick results exist; use a new output directory')
    started=time.perf_counter(); bars,times,cand,pivots,signature=load(out)
    signature += tick_sources(out,tickdir)
    cand=[s for s in cand if s['year']=='2026']; kt=[p.known for p in pivots]
    cutoff=(times[-1]+60)*1000-1
    old={(r['signal_id'],r['model'].removeprefix('REAL_TICK_')):r for r in D.read(PARENT/'tick_results.csv')}
    cp=out/'tick_checkpoints'; cp.mkdir(exist_ok=True); allrows=[]; prefix_checks=0
    for ix,s in enumerate(cand):
        path=cp/(str(ix).zfill(4)+'.json')
        if path.exists():
            saved=json.loads(path.read_text(encoding='utf-8'))
            assert saved['signature']==signature and saved['signal_id']==s['signal_id']
            allrows.extend(saved['rows']); prefix_checks+=saved['prefix_checks']; continue
        begin=s['entry_epoch']*1000; end=min(begin+5*86400000,cutoff)
        q,missing_days=D.tick_window(tickdir,begin,end)
        assert not len(q) or (not np.any(np.diff(q['t'])<0) and np.all(q['bid']>0) and np.all(q['ask']>=q['bid']))
        present=np.unique(q['t']//60000); trail=E.local_pivots(pivots,kt,begin//1000,end//1000)
        rows=[]; checks=0
        for stress in E.STRESSES:
            for v in P.VARIANTS:
                p,_=P.simulate_ticks(s,q,trail,v,stress)
                r=P.row(s,p,times,'REAL_TICK',cutoff,v); r['stress']=stress.name
                end_check=p.exit_ms if p and p.status!='ACTIVE' else min(end,p.deadline if p else end)
                missing=E.missing_tick_minutes(times,present,s['entry_epoch'],end_check)
                end_day=datetime.fromtimestamp(end_check/1000,timezone.utc).strftime('%Y%m%d')
                bad_day=any(s['entry_time'][:10].replace('.','')<=day<=end_day for day in missing_days)
                if len(missing) or bad_day or p is None:
                    r['status']='MISSING_TICK';r['R']=''
                    r['release_ms']=E.result(s,None,times,'REAL_TICK',cutoff)['release_ms']
                r['missing_minutes']=len(missing);r['tick_count']=len(q)
                r['fill_delay_ms']=p.entry_ms-begin if p else ''
                rows.append(r)
                if v=='P0': compare_parent(r,old[(s['signal_id'],stress.name)])
                if p and stress.name in ('base','combined'):
                    finish_ms=p.exit_ms if p.exit_ms else int(q['t'][-1])
                    cuts={p.entry_ms,p.entry_ms+(finish_ms-p.entry_ms)//2,finish_ms}
                    for t in (p.hit1_ms,p.hit2_ms):
                        if t>=p.entry_ms: cuts.update((t-1,t,t+1))
                    for cut in sorted(c for c in cuts if c>=p.entry_ms):
                        limited=q[:np.searchsorted(q['t'],cut,side='right')]
                        a,_=P.simulate_ticks(s,q,trail,v,stress,until_ms=cut)
                        b,_=P.simulate_ticks(s,limited,[x for x in trail if x.known*1000<=cut],v,stress)
                        assert a.snapshot()==b.snapshot(),('TICK_PREFIX',s['signal_id'],v,stress.name,cut)
                        assert P.Position(**json.loads(json.dumps(b.snapshot()))).snapshot()==b.snapshot()
                        checks+=1
        D.save_json(path,dict(signature=signature,signal_id=s['signal_id'],rows=rows,prefix_checks=checks))
        allrows.extend(rows);prefix_checks+=checks
        if (ix+1)%10==0: print('TICK',ix+1,'/',len(cand),'seconds',round(time.perf_counter()-started),flush=True)
    finish(out,'tick',allrows,cand)
    D.save_json(out/'tick_validation.json',dict(P0_parent_cases=len(cand)*len(E.STRESSES),different=0,
        prefix_state_checks=prefix_checks,prefix_scenarios=['base','combined'],candidates=len(cand),
        seconds=time.perf_counter()-started))
    print('TICK_DONE',len(allrows),'prefix',prefix_checks,flush=True)


def run_audit(out):
    if (out/'management_audit.json').exists(): raise RuntimeError('Audit exists')
    bars,times,cand,pivots,signature=load(out);kt=[p.known for p in pivots]
    folder=out/'audit_checkpoints';folder.mkdir(exist_ok=True)
    runs=states=0
    for ix,s in enumerate(cand):
        path=folder/(str(ix).zfill(4)+'.json')
        if path.exists():
            saved=json.loads(path.read_text(encoding='utf-8'));assert saved['signature']==signature
            runs+=saved['runs'];states+=saved['states'];continue
        trail=E.local_pivots(pivots,kt,s['entry_epoch'],s['entry_epoch']+5*86400)
        nr=ns=0
        for v in P.VARIANTS:
            _,full=P.simulate_m1(s,bars,times,trail,v,trace=True)
            cuts={1,len(full)//2,len(full)}
            for j in range(1,len(full)):
                if any(full[j][1][key]!=full[j-1][1][key] for key in ('hit1_ms','hit2_ms','stop','status')):
                    cuts.update((j,j+1))
            for n in sorted(x for x in cuts if 0<x<=len(full)):
                cut=full[n-1][0]//1000;end=bisect_left(times,cut)
                _,pre=P.simulate_m1(s,Prefix(bars,end),Prefix(times,end),[p for p in trail if p.known<cut],v,trace=True)
                assert pre==full[:n],('M1_PREFIX',s['signal_id'],v,cut)
                restored=P.Position(**json.loads(json.dumps(pre[-1][1])))
                assert restored.snapshot()==pre[-1][1]
                nr+=1;ns+=len(pre)
        D.save_json(path,dict(signature=signature,runs=nr,states=ns));runs+=nr;states+=ns
        if (ix+1)%100==0:print('AUDIT',ix+1,'/',len(cand),flush=True)
    # One-basket decisions at every candidate time: unknown future exits stay occupied.
    rows=D.read(out/'m1_results.csv');sm={s['signal_id']:s for s in cand};portfolio=0
    for v in P.VARIANTS:
        group=[{**r,'release_ms':int(r['release_ms']),'exit_ms':int(r['exit_ms'])} for r in rows if r['variant']==v]
        chosen,_=E.select_baskets(group,sm)
        for s in cand:
            cut=s['entry_epoch']*1000
            selected=portfolio_prefix(group,sm,cut)
            assert [r['signal_id'] for r in selected]==[r['signal_id'] for r in chosen if sm[r['signal_id']]['entry_epoch']*1000<=cut]
            portfolio+=1
    D.save_json(out/'management_audit.json',dict(passed=True,candidates=len(cand),variants=list(P.VARIANTS),
        prefix_runs=runs,state_snapshots=states,portfolio_prefixes=portfolio,
        scope='Every candidate/variant: full state history at first/middle/last minute and both sides of every +1/+2/stop/status change. Not all mathematically possible cuts.'))
    print('AUDIT_DONE',runs,states,portfolio,flush=True)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=['m1','tick','audit'])
    parser.add_argument('--out',type=Path,required=True);parser.add_argument('--tick-dir',type=Path,default=D.COMMON)
    args=parser.parse_args()
    if args.mode=='m1':run_m1(args.out)
    elif args.mode=='tick':run_ticks(args.out,args.tick_dir)
    else:run_audit(args.out)


if __name__=='__main__':main()
