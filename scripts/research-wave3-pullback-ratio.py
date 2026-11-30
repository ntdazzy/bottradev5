"""Round 48 source reconstruction, unchanged baseline execution and causal audit."""
import argparse
from bisect import bisect_right
from datetime import datetime,timezone
import importlib.util
import json
from pathlib import Path
import time
import numpy as np
import wave3_clean_engine as E
import wave3_clean_signals as S
import wave3_loss_paths as L
import wave3_pullback_ratio as F

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('clean',ROOT/'scripts/research-wave3-clean.py')
D=importlib.util.module_from_spec(spec);spec.loader.exec_module(D)
OLD=ROOT/'local/wave3-clean-20261002-final'
DISC=ROOT/'local/wave3-loss-20261003'
LOCK=ROOT/'docs/research/48-wave3-buy-pullback-ratio-lock.json'
SHA='1257b2cc32c88d9d84c0e348d61ce2e6e7f57351fc76bf7f30e1ec1d95b79dc1'


def load(out):
    assert D.sha(LOCK)==SHA,'Round 48 definition changed'
    evidence=json.loads((DISC/'final_verification.json').read_text(encoding='utf-8'))
    for name in ('scripts/wave3_loss_features.py','scripts/wave3_loss_paths.py','docs/research/46-wave3-loss-root-cause-lock.json'):
        assert D.sha(ROOT/name)==evidence['source_sha256'][name],name
    for name in ('features_m1.csv','outcomes_m1.csv','features_tick.csv'):
        assert D.sha(DISC/name)==evidence['evidence_sha256'][name],name
    parents=json.loads((OLD/'final_verification.json').read_text(encoding='utf-8'))
    for name in ('scripts/wave3_clean_signals.py','scripts/wave3_clean_engine.py','scripts/research-wave3-clean.py'):
        assert D.sha(ROOT/name)==parents['current_source_sha256'][name],name
    for name in ('m1_results.csv','tick_results.csv','signals.csv'):
        assert D.sha(OLD/name)==parents['evidence_sha256'][name],name
    bars,times,m5,signals,pivots,_=D.load_source()
    signal_fields=D.compare_signals(signals,D.read(OLD/'signals.csv'))
    cand=[s for s in signals if s['family_B'] and S.m4(s)]
    files=[Path(__file__),ROOT/'scripts/wave3_pullback_ratio.py',ROOT/'scripts/wave3_clean_engine.py',
           ROOT/'scripts/wave3_clean_signals.py',ROOT/'scripts/wave3_entry_timing.py',
           ROOT/'scripts/wave3_loss_features.py',ROOT/'scripts/wave3_loss_paths.py',LOCK,ROOT/'docs/WAVE3_MASTER_SPEC.md']
    manifest=dict(source={str(p.relative_to(ROOT)):D.sha(p) for p in files},
        inputs={str(p):D.sha(p) for p in (S.F1,S.F2)},signal_count=len(signals),signal_fields_exact=signal_fields)
    if (out/'manifest.json').exists():assert json.loads((out/'manifest.json').read_text(encoding='utf-8'))==manifest,'Run source changed'
    else:D.save_json(out/'manifest.json',manifest)
    return bars,times,m5,signals,cand,pivots


def feature_parity(features):
    fm={f['signal_id']:f for f in features};fields=0
    for filename in ('features_m1.csv','features_tick.csv'):
        for old in D.read(DISC/filename):
            if old['side']!='BUY':continue
            f=fm[old['signal_id']]
            for a,b in [('H1','opp_old'),('H2','opp_new'),('L1','same_old'),('L2','same_new'),
                        ('extension','break_extension_price'),('depth','pullback_price'),('ratio','pullback_extension_fraction'),
                        ('pullback_bars','pullback_bars'),('feature_known_time','structure_known_time')]:
                assert abs(float(f[a])-float(old[b]))<1e-9,(old['signal_id'],a,f[a],old[b]);fields+=1
            assert (f['bin']!='INVALID')==(old['pullback_state']=='NORMAL')
    return fields


def parity(r,old):
    for key in ('entry_ms','entry','status','R','exit_ms','release_ms','deadline_ms','hit2','trail_updates','rejected_pre_entry'):
        a,b=r[key],old[key]
        if str(a)==str(b):continue
        if key=='status' or a=='' or b=='':raise AssertionError((r['signal_id'],key,a,b))
        assert abs(float(a)-float(b))<1e-8,(r['signal_id'],key,a,b)


def result(s,p,times,model,cutoff,bounds):
    r=E.result(s,p,times,model,cutoff)
    r.update(initial_stop=0,partial_R='',runner_R='',nonpartial_stop_R='',nonpartial_timeout_R='',timeout_R='',
             hit1_definite=0,hit1_possible=0,mfe_lower='',mfe_upper='',mae_lower='',mae_upper='')
    if r['R']!='':
        hit=p.hit2_ms>=0;initial=not hit and p.status in ('STOP','GAP_STOP');timeout=p.status.startswith('TIMEOUT')
        lower=max(bounds['mfe_definite'],2. if hit else 0.)
        r.update(initial_stop=int(initial),partial_R=p.realized,runner_R=p.r-p.realized if hit else 0.,
            nonpartial_stop_R=p.r if initial else 0.,nonpartial_timeout_R=p.r if timeout and not hit else 0.,
            timeout_R=p.r if timeout else 0.,hit1_definite=int(lower>=1-1e-10),
            hit1_possible=int(max(lower,bounds['mfe_possible'])>=1-1e-10),mfe_lower=lower,mfe_upper=max(lower,bounds['mfe_possible']),
            mae_lower=bounds['mae_definite'],mae_upper=bounds['mae_possible'])
        assert abs(r['partial_R']+r['runner_R']+r['nonpartial_stop_R']+r['nonpartial_timeout_R']-p.r)<1e-8
    return r


def select(rows,cand,expected):
    sm={s['signal_id']:s for s in cand};chosen,_=E.select_baskets(rows,sm);ids={r['signal_id'] for r in chosen}
    assert ids=={r['signal_id'] for r in expected if r['selected']=='1'},'Global basket selection changed'
    for r in rows:r['selected']=int(r['signal_id'] in ids)


def run(out):
    if out.exists():raise RuntimeError('Output exists; use a fresh directory')
    out.mkdir(parents=True);started=time.perf_counter()
    bars,times,m5,signals,cand,pivots=load(out)
    buys=[s for s in cand if s['side']=='BUY'];features=F.build(bars,m5,buys)
    fields=feature_parity(features)
    # Persist entry-known features before loading outcomes into analysis.
    D.write(out/'features.csv',features);kt=[p.known for p in pivots]
    expected=D.read(OLD/'m1_results.csv');om={r['signal_id']:r for r in expected};rows=[]
    for s in cand:
        trail=E.local_pivots(pivots,kt,s['entry_epoch'],s['entry_epoch']+5*86400)
        p,_=E.simulate_m1(s,bars,times,trail)
        bounds=L.m1_bounds(s,p,bars,times) if p.r is not None else {}
        r=result(s,p,times,'M1_APPROX',(times[-1]+60)*1000,bounds);r['stress']='base'
        parity(r,om[s['signal_id']]);rows.append(r)
    select(rows,cand,expected);D.write(out/'m1_results.csv',rows)
    print('M1_PARITY',len(rows),'features',len(features),'feature_fields',fields,flush=True)
    hashes=json.loads((ROOT/'local/wave3-protection-20261003-final/tick_sources.json').read_text(encoding='utf-8'))
    for name,h in hashes.items():assert D.sha(D.COMMON/name)==h,name
    D.save_json(out/'tick_source_hashes.json',hashes)
    tc=[s for s in cand if s['year']=='2026'];oldtick=D.read(OLD/'tick_results.csv')
    lookup={(r['signal_id'],r['model'].removeprefix('REAL_TICK_')):r for r in oldtick}
    scenarios=(E.STRESSES[0],E.STRESSES[-1]);by_stress={x.name:[] for x in scenarios};cutoff=(times[-1]+60)*1000-1
    for ix,s in enumerate(tc):
        begin=s['entry_epoch']*1000;end=min(begin+5*86400000,cutoff)
        q,bad_days=D.tick_window(D.COMMON,begin,end)
        assert not len(q) or (not np.any(np.diff(q['t'])<0) and np.all(q['bid']>0) and np.all(q['ask']>=q['bid']))
        trail=E.local_pivots(pivots,kt,begin//1000,end//1000)
        for stress in scenarios:
            p,_=E.simulate_ticks(s,q,trail,stress)
            bounds=dict(mfe_definite=p.mfe,mfe_possible=p.mfe,mae_definite=p.mae,mae_possible=p.mae) if p and p.r is not None else {}
            r=result(s,p,times,'REAL_TICK',cutoff,bounds);r['stress']=stress.name
            end_check=p.exit_ms if p and p.status!='ACTIVE' else min(end,p.deadline if p else end)
            missing=E.missing_tick_minutes(times,np.unique(q['t']//60000),s['entry_epoch'],end_check)
            day=datetime.fromtimestamp(end_check/1000,timezone.utc).strftime('%Y%m%d')
            invalid=any(s['entry_time'][:10].replace('.','')<=d<=day for d in bad_days)
            if len(missing) or invalid or p is None:
                r['status']='MISSING_TICK';r['R']='';r['release_ms']=E.result(s,None,times,'REAL_TICK',cutoff)['release_ms']
            r['missing_minutes']=len(missing);parity(r,lookup[(s['signal_id'],stress.name)])
            by_stress[stress.name].append(r)
        if (ix+1)%40==0:print('TICK_PARITY',ix+1,'/',len(tc),flush=True)
    ticks=[]
    for stress,group in by_stress.items():
        select(group,tc,[r for r in oldtick if r['model']=='REAL_TICK_'+stress]);ticks.extend(group)
    D.write(out/'tick_results.csv',ticks)
    D.save_json(out/'run_validation.json',dict(passed=True,M1_parent_cases=len(rows),tick_parent_cases=len(ticks),
        features=len(features),discovery_feature_fields_exact=fields,global_selection_exact=True,seconds=time.perf_counter()-started))
    print('RUN_DONE',len(rows),len(ticks),flush=True)


def audit(out):
    if (out/'prefix_audit.json').exists():raise RuntimeError('Audit exists')
    started=time.perf_counter();bars,times,m5,signals,cand,pivots=load(out)
    buys=[s for s in cand if s['side']=='BUY'];full=F.build(bars,m5,buys);fm={r['signal_id']:r for r in full}
    events,_=S.events_m5(m5,bars);known=[e[0] for e in events];individual=0
    for s in buys:
        cut=S.pt(s['known_time']);ev=events[:bisect_right(known,cut)]
        got=F.from_events(ev,m5,[s])[0];assert got==fm[s['signal_id']]
        individual+=1
    print('EVERY_BUY_EVENT_PREFIX',individual,flush=True)
    cuts=[int(datetime(y,m,1,tzinfo=timezone.utc).timestamp()) for y in range(2023,2027) for m in (1,4,7,10)]
    cuts=[x for x in cuts if times[0]<x<times[-1]]
    cuts += [s['entry_epoch'] for s in buys[::max(1,len(buys)//8)]][:8]+[times[-1]]
    cuts=sorted(set(cuts));indicator=S.indicator_state(m5);evidence=[];nfields=0
    directory=out/'prefix_checkpoints';directory.mkdir(exist_ok=True)
    signature=D.sha(out/'manifest.json')
    for cut in cuts:
        path=directory/f'{cut}.json'
        if path.exists():
            record=json.loads(path.read_text(encoding='utf-8'));assert record['signature']==signature
            evidence.append(record['result']);nfields+=record['result']['signal_fields'];continue
        n=bisect_right(times,cut);pre=bars[:n];pm5=[b for b in S.resample(pre,300) if b[0]+300<=cut]
        ps,_=S.build_signals(pre,pm5)
        expected=[s for s in signals if S.pt(s['known_time'])<=cut and s['entry_epoch']<=cut]
        fields=D.compare_signals(ps,expected);nfields+=fields
        np.testing.assert_allclose(S.indicator_state(pm5),indicator[:len(pm5)],rtol=0,atol=1e-9,equal_nan=True)
        pe,_=S.events_m5(pm5,pre);assert pe==[e for e in events if e[0]<=cut]
        needed=[s for s in buys if s['entry_epoch']<=cut]
        assert F.build(pre,pm5,needed)==[r for r in full if r['entry_epoch']<=cut]
        record=dict(cut=S.ft(cut),BUY_features=len(needed),signal_fields=fields,indicator_rows=len(pm5),passed=True)
        D.save_json(path,dict(signature=signature,result=record));evidence.append(record)
        print('PREFIX',S.ft(cut),len(needed),'PASS',flush=True)
    poison=0
    for cut in cuts[3::max(1,len(cuts)//4)]:
        n=bisect_right(times,cut-1)
        changed=bars[:n]+[(b[0],b[1]*3,b[2]*4,b[3]*.1,b[4]*3,b[5]*10) for b in bars[n:n+80]]
        needed=[s for s in buys if s['entry_epoch']<=cut]
        assert F.build(changed,S.resample(changed,300),needed)==[r for r in full if r['entry_epoch']<=cut]
        poison+=1
    D.save_json(out/'prefix_audit.json',dict(passed=True,individual_BUY_event_prefixes=individual,physical_cuts=evidence,
        signal_fields=nfields,future_poison_cuts=poison,seconds=time.perf_counter()-started))
    print('AUDIT_DONE',individual,len(cuts),poison,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=['run','audit']);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();{'run':run,'audit':audit}[args.mode](args.out)
