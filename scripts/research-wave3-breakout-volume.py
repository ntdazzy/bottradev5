"""Round 49 source reproduction and causal verification; no trading operations."""
import argparse
from bisect import bisect_right
from datetime import datetime,timezone
import importlib.util
import json
from pathlib import Path
import time
import numpy as np
import wave3_clean_signals as S
import wave3_clean_engine as E
import wave3_loss_paths as L
import wave3_breakout_volume as F

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('round48_execution',ROOT/'scripts/research-wave3-pullback-ratio.py')
R=importlib.util.module_from_spec(spec);spec.loader.exec_module(R);D=R.D
OLD=ROOT/'local/wave3-clean-20261002-final';DISC=ROOT/'local/wave3-loss-20261003'
LOCK=ROOT/'docs/research/49-wave3-buy-breakout-volume-lock.json'
LOCK_SHA='9ab4b59269a475e55bb698315f4f34896f8e1499c12a39902429152301e83c1f'


def load(out):
    assert D.sha(LOCK)==LOCK_SHA,'Round 49 lock changed'
    check=json.loads((DISC/'final_verification.json').read_text(encoding='utf-8'))
    for name in ('scripts/wave3_loss_features.py','scripts/wave3_loss_paths.py'):
        assert D.sha(ROOT/name)==check['source_sha256'][name],name
    for name in ('features_m1.csv','features_tick.csv','outcomes_m1.csv'):
        assert D.sha(DISC/name)==check['evidence_sha256'][name],name
    core=json.loads((OLD/'final_verification.json').read_text(encoding='utf-8'))
    for name in ('scripts/wave3_clean_signals.py','scripts/wave3_clean_engine.py','scripts/research-wave3-clean.py'):
        assert D.sha(ROOT/name)==core['current_source_sha256'][name],name
    for name in ('signals.csv','m1_results.csv','tick_results.csv'):
        assert D.sha(OLD/name)==core['evidence_sha256'][name],name
    bars,times,m5,signals,pivots,_=D.load_source();volumes=F.OLD.load_volumes(times)
    compared=D.compare_signals(signals,D.read(OLD/'signals.csv'))
    files=[Path(__file__),ROOT/'scripts/wave3_breakout_volume.py',ROOT/'scripts/wave3_loss_features.py',
           ROOT/'scripts/wave3_loss_paths.py',ROOT/'scripts/wave3_clean_signals.py',ROOT/'scripts/wave3_clean_engine.py',
           ROOT/'scripts/wave3_entry_timing.py',ROOT/'scripts/research-wave3-pullback-ratio.py',
           ROOT/'docs/WAVE3_MASTER_SPEC.md',LOCK]
    manifest=dict(source={str(p.relative_to(ROOT)):D.sha(p) for p in files},
        inputs={str(p):D.sha(p) for p in (S.F1,S.F2)},signal_count=len(signals),signal_fields_exact=compared,
        source_volume_negative=int(np.sum(volumes<0)),source_volume_nonfinite=int(np.sum(~np.isfinite(volumes))))
    if (out/'manifest.json').exists():assert json.loads((out/'manifest.json').read_text(encoding='utf-8'))==manifest,'Run source changed'
    else:D.save_json(out/'manifest.json',manifest)
    cand=[s for s in signals if s['family_B'] and S.m4(s)]
    return bars,times,m5,volumes,signals,cand,pivots


def feature_parity(features,oldrows):
    fm={r['signal_id']:r for r in features};compared=0
    columns=(*F.SHAPES,'break_time','break_known_time','break_body_price','break_tick_volume',
             'break_tick_volume_ratio','break_state','volume_state','ATR','indicator_known_time','structure_known_time')
    for old in oldrows:
        if old['side']!='BUY':continue
        got=fm[old['signal_id']]
        for key in columns:
            a,b=got[key],old[key]
            if str(a)!=str(b):
                try:assert abs(float(a)-float(b))<1e-9,(old['signal_id'],key,a,b)
                except ValueError:raise AssertionError((old['signal_id'],key,a,b))
            compared+=1
    return compared


def run(out):
    if out.exists():raise RuntimeError('Output exists; choose a fresh run')
    out.mkdir(parents=True);started=time.perf_counter()
    bars,times,m5,volumes,signals,cand,pivots=load(out)
    buys=[s for s in cand if s['side']=='BUY'];features=F.build(bars,m5,volumes,buys);fm={r['signal_id']:r for r in features}
    compared=feature_parity(features,D.read(DISC/'features_m1.csv'))
    D.write(out/'features.csv',features)
    kt=[p.known for p in pivots];expected=D.read(OLD/'m1_results.csv');old={r['signal_id']:r for r in expected};rows=[]
    for s in cand:
        trail=E.local_pivots(pivots,kt,s['entry_epoch'],s['entry_epoch']+5*86400)
        p,_=E.simulate_m1(s,bars,times,trail)
        bounds=L.m1_bounds(s,p,bars,times) if p.r is not None else {}
        r=R.result(s,p,times,'M1_APPROX',(times[-1]+60)*1000,bounds);r['stress']='base'
        R.parity(r,old[s['signal_id']]);rows.append(r)
    R.select(rows,cand,expected)
    target=[r for r in rows if r['side']=='BUY' and r['selected'] and fm[r['signal_id']]['bin']=='V2']
    oldfeatures={r['signal_id']:r for r in D.read(DISC/'features_m1.csv')}
    discovery=[r for r in D.read(DISC/'outcomes_m1.csv') if r['side']=='BUY' and
        oldfeatures[r['signal_id']]['break_tick_volume_ratio']!='' and .75<=float(oldfeatures[r['signal_id']]['break_tick_volume_ratio'])<1.25]
    assert {r['signal_id'] for r in target}=={r['signal_id'] for r in discovery}
    mean=sum(r['R'] for r in target)/len(target);stops=sum(r['initial_stop'] for r in target)
    assert len(target)==189 and stops==103 and round(mean,4)==.0530,(len(target),stops,mean)
    assert abs(mean-sum(float(r['R']) for r in discovery)/len(discovery))<1e-12
    D.save_json(out/'discovery_gate.json',dict(passed=True,N=189,mean_R=mean,initial_stops=stops,
        initial_stop_rate=stops/189,exact_discovery_ids=True,feature_fields=compared))
    D.write(out/'m1_results.csv',rows)
    print('DISCOVERY_GATE_PASS',len(target),mean,stops,'M1_PARITY',len(rows),flush=True)
    hashes=json.loads((ROOT/'local/wave3-protection-20261003-final/tick_sources.json').read_text(encoding='utf-8'))
    for name,h in hashes.items():assert D.sha(D.COMMON/name)==h,name
    D.save_json(out/'tick_source_hashes.json',hashes)
    tc=[s for s in cand if s['year']=='2026'];oldtick=D.read(OLD/'tick_results.csv')
    lookup={(r['signal_id'],r['model'].removeprefix('REAL_TICK_')):r for r in oldtick}
    scenarios=(E.STRESSES[0],E.STRESSES[-1]);grouped={s.name:[] for s in scenarios};cutoff=(times[-1]+60)*1000-1
    actual_specs={s.name:[] for s in scenarios}
    for ix,s in enumerate(tc):
        begin=s['entry_epoch']*1000;end=min(begin+5*86400000,cutoff)
        q,bad_days=D.tick_window(D.COMMON,begin,end)
        assert not len(q) or (not np.any(np.diff(q['t'])<0) and np.all(q['bid']>0) and np.all(q['ask']>=q['bid']))
        trail=E.local_pivots(pivots,kt,begin//1000,end//1000)
        for stress in scenarios:
            p,_=E.simulate_ticks(s,q,trail,stress)
            bounds=dict(mfe_definite=p.mfe,mfe_possible=p.mfe,mae_definite=p.mae,mae_possible=p.mae) if p and p.r is not None else {}
            r=R.result(s,p,times,'REAL_TICK',cutoff,bounds);r['stress']=stress.name
            end_check=p.exit_ms if p and p.status!='ACTIVE' else min(end,p.deadline if p else end)
            missing=E.missing_tick_minutes(times,np.unique(q['t']//60000),s['entry_epoch'],end_check)
            lastday=datetime.fromtimestamp(end_check/1000,timezone.utc).strftime('%Y%m%d')
            bad=any(s['entry_time'][:10].replace('.','')<=d<=lastday for d in bad_days)
            if len(missing) or bad or p is None:
                r['status']='MISSING_TICK';r['R']='';r['release_ms']=E.result(s,None,times,'REAL_TICK',cutoff)['release_ms']
            r['missing_minutes']=len(missing);R.parity(r,lookup[(s['signal_id'],stress.name)]);grouped[stress.name].append(r)
            if s['side']=='BUY' and p:
                actual_specs[stress.name].append(dict(s,entry_epoch=p.entry_ms//1000))
        if (ix+1)%40==0:print('TICK_PARITY',ix+1,'/',len(tc),flush=True)
    ticks=[];tick_features=[];assignment=0
    for stress,group in grouped.items():
        R.select(group,tc,[r for r in oldtick if r['model']=='REAL_TICK_'+stress])
        assert sum(r['selected'] for r in group)==140 and sum(r['selected'] and r['side']=='BUY' for r in group)==74
        ticks.extend(group)
        fs=F.build(bars,m5,volumes,actual_specs[stress])
        for f in fs:
            a=fm[f['signal_id']]
            for key in ('bin','break_tick_volume_ratio','break_tick_volume','reference_mean','break_time'):
                assert f[key]==a[key],('TICK_FEATURE_ASSIGNMENT',f['signal_id'],key)
            assignment+=1
            tick_features.append(dict(f,stress=stress))
        if stress=='base':compared+=feature_parity(fs,D.read(DISC/'features_tick.csv'))
    D.write(out/'tick_results.csv',ticks);D.write(out/'features_tick.csv',tick_features)
    D.save_json(out/'run_validation.json',dict(passed=True,M1_parent_cases=len(rows),tick_parent_cases=len(ticks),
        global_positions_per_scenario=140,BUY_positions_per_scenario=74,BUY_features=len(features),
        discovery_feature_fields_exact=compared,tick_feature_assignment_cases=assignment,tick_assignment_differences=0,
        global_selection_exact=True,seconds=time.perf_counter()-started))
    print('RUN_DONE',len(rows),len(ticks),assignment,flush=True)


def audit(out):
    if (out/'prefix_audit.json').exists():raise RuntimeError('Audit exists')
    started=time.perf_counter();bars,times,m5,volumes,signals,cand,_=load(out)
    buys=[s for s in cand if s['side']=='BUY'];full=F.build(bars,m5,volumes,buys)
    vol=F.OLD.volume_m5(m5,volumes);individual=0
    for f in full:
        assert f['feature_known_time']<=f['entry_epoch']
        if f['break_index']!='':
            k=f['break_index'];assert f['break_known_time']<=f['entry_epoch']
            assert F.volume_ratio(vol[:k+1],k)==F.volume_ratio(vol,k)
            if f['reference_count']==20:assert f['reference_last_close']<=S.pt(f['break_time'])
        individual+=1
    cuts=[int(datetime(y,m,1,tzinfo=timezone.utc).timestamp()) for y in range(2023,2027) for m in (1,4,7,10)]
    cuts=[t for t in cuts if times[0]<t<times[-1]]
    cuts += [s['entry_epoch'] for s in buys[::max(1,len(buys)//8)]][:8]+[times[-1]]
    cuts=sorted(set(cuts));evidence=[];fields=0
    folder=out/'prefix_checkpoints';folder.mkdir(exist_ok=True);signature=D.sha(out/'manifest.json')
    for cut in cuts:
        path=folder/f'{cut}.json'
        if path.exists():
            old=json.loads(path.read_text(encoding='utf-8'));assert old['signature']==signature
            evidence.append(old['result']);fields+=old['result']['fields'];continue
        stop=bisect_right(times,cut);pre=bars[:stop]
        pm5=[b for b in S.resample(pre,300) if b[0]+300<=cut]
        needed=[s for s in buys if s['entry_epoch']<=cut]
        got=F.build(pre,pm5,volumes[:stop],needed);expected=[f for f in full if f['entry_epoch']<=cut]
        assert got==expected,('PHYSICAL_PREFIX',S.ft(cut))
        record=dict(cut=S.ft(cut),features=len(got),fields=sum(len(r) for r in got),passed=True)
        fields+=record['fields'];evidence.append(record)
        D.save_json(path,dict(signature=signature,result=record));print('PREFIX',S.ft(cut),len(got),'PASS',flush=True)
    poison=0
    for cut in cuts[3::max(1,len(cuts)//4)]:
        n=bisect_right(times,cut-1);suffix=bars[n:n+80]
        changed=bars[:n]+[(b[0],b[1]*3,b[2]*4,b[3]*.1,b[4]*3,b[5]*10) for b in suffix]
        vv=np.concatenate((volumes[:n],np.full(len(suffix),1e9)))
        needed=[s for s in buys if s['entry_epoch']<=cut]
        assert F.build(changed,S.resample(changed,300),vv,needed)==[r for r in full if r['entry_epoch']<=cut]
        poison+=1
    D.save_json(out/'prefix_audit.json',dict(passed=True,individual_known_and_volume_checks=individual,
        physical_cuts=evidence,feature_fields_compared=fields,future_OHLC_volume_poison_cuts=poison,
        scope='Every BUY feature checks known times; full feature prefix at each listed physical OHLC/volume cutoff. No claim of checking every possible cutoff.',seconds=time.perf_counter()-started))
    print('AUDIT_DONE',individual,len(cuts),fields,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=['run','audit']);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();{'run':run,'audit':audit}[args.mode](args.out)
