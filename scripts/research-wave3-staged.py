"""Locked S0/S20/S30/S40/S50 study; no live trading or strategy retuning."""
import argparse
import importlib.util
import json
import math
import os
import time
from bisect import bisect_left
from collections import Counter
from pathlib import Path
import numpy as np
import wave3_clean_signals as S
import wave3_clean_engine as E
import wave3_entry_timing as T
import wave3_staged as B

ROOT=Path(__file__).resolve().parents[1]
sp=importlib.util.spec_from_file_location('timing',ROOT/'scripts/research-wave3-entry-timing.py')
P=importlib.util.module_from_spec(sp);sp.loader.exec_module(P);D=P.D
LOCK=ROOT/'docs/research/45-wave3-staged-entry-lock.json'
LOCK_SHA='c94c3126c9565ca17a1a17549c63848e79293946a7d1db5dbbe2e0b453220946'
OUT=ROOT/'local/wave3-staged-20261002'
PREVIOUS=ROOT/'local/wave3-entry-timing-20261002-final'
CONFIGS={'S0':0.,'S20':.2,'S30':.3,'S40':.4,'S50':.5}


def load():
    if D.sha(LOCK)!=LOCK_SHA:raise RuntimeError('Staged lock changed')
    return P.load()


def read_signals(out):
    return P.normalized_signals(out)


def stamp(out):
    paths=[Path(__file__),ROOT/'scripts/wave3_staged.py',ROOT/'scripts/wave3_clean_engine.py',LOCK,out/'signals.csv']
    return {str(p.resolve().relative_to(ROOT)):D.sha(p) for p in paths}


def checkpoint(path,payload):
    # Atomic per-candidate evidence; completed checkpoints are never overwritten.
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(payload,ensure_ascii=False,allow_nan=False),encoding='utf-8')
    os.replace(tmp,path)


def prepare(out):
    if out.exists():raise RuntimeError('Choose a new run directory')
    m1,times,m5,_,pivots,_=load();signals=[s for s in T.build(m1,m5) if s['variant'] in ('E2','E3')]
    old=[s for s in P.normalized_signals(PREVIOUS) if s['variant'] in ('E2','E3')]
    checked=sum(P.compare_prefix_signals([s for s in signals if s['variant']==v],[s for s in old if s['variant']==v]) for v in ('E2','E3'))
    out.mkdir(parents=True)
    D.write(out/'signals.csv',signals)
    manifest={'lock_sha256':LOCK_SHA,'source_sha256':stamp(out),'signal_fields_exact':checked,
        'candidates':dict(Counter(s['variant'] for s in T.candidates(signals))),
        'master_sha256':D.sha(ROOT/'docs/WAVE3_MASTER_SPEC.md')}
    D.save_json(out/'definition_manifest.json',manifest)
    print('PREPARE_PASS',checked,'fields',manifest['candidates'],flush=True)


def diagnostic(row,basket,s,e3_all,m5,last_ms):
    events=[] if not basket else [dict(e,setup_id=s['setup_id'],variant=row['variant']) for e in basket.events]
    if s['variant']=='E2':
        pi=s['m5_pivot_idx'];confirm_ms=(m5[pi+3][0]+300)*1000 if pi+3<len(m5) else last_ms+1
        e3=e3_all.get(s['setup_id'])
        row['e2_failed_before_e3']=int(row['R']!='' and row['initial_stop'] and row['exit_ms']<confirm_ms)
        if row['e2_failed_before_e3']:
            events.append(dict(time_ms=row['exit_ms'],code='E2_FAILED_BEFORE_E3',setup_id=s['setup_id'],variant=row['variant']))
        if confirm_ms>last_ms:code='E3_CONFIRMATION_INCOMPLETE'
        elif not e3 or not e3['family_B']:code='E3_NEVER_CONFIRMED'
        elif not S.m4(e3):code='SKIP_E3_M4'
        elif basket and basket.pos.status not in ('ACTIVE','AMBIGUOUS') and not basket.add_attempted:
            code='SKIP_E3_BASKET_CLOSED'
        else:code=''
        if code:events.append(dict(time_ms=confirm_ms,code=code,setup_id=s['setup_id'],variant=row['variant']))
    else:row['e2_failed_before_e3']=0
    row['event_codes']='|'.join(e['code'] for e in events)
    return events


def stats(rows):
    out=D.stats(rows);good=[r for r in rows if r['R']!=''];n=len(good)
    values=[float(r['R']) for r in good]
    mean=lambda key:float(np.mean([float(r[key]) for r in good])) if n else None
    total=lambda key:float(sum(float(r[key]) for r in good))
    improvements=[float(r['entry_improvement']) for r in good if r['entry_improvement']!='']
    funded=total('allocated_risk')
    out.update(wins=sum(x>1e-9 for x in values),losses=sum(x< -1e-9 for x in values),
        median_R=float(np.median(values)) if n else None,stop_rate=mean('initial_stop'),hit2_rate=mean('hit2'),
        mfe_mean=mean('mfe'),mae_mean=mean('mae'),e2_sum_R=total('e2_R'),e3_sum_R=total('e3_R'),
        added=sum(int(r['added']) for r in good),e2_started=sum(r['start_stage']=='E2' for r in rows),
        e3_full=sum(r['start_stage']=='E3' for r in rows),e2_failed_before_e3=sum(int(r['e2_failed_before_e3']) for r in rows),
        avg_entry_improvement=float(np.mean(improvements)) if improvements else None,
        mean_funded_risk=mean('allocated_risk'),sum_funded_risk=funded,
        R_per_funded_risk=sum(values)/funded if funded else None,risk_hours=total('risk_hours'),
        average_funded_risk=mean('average_funded_risk'),max_planned_risk=max((r['max_planned_risk'] for r in rows),default=0),
        gap_loss_over_1R=sum(r['R']!='' and float(r['R'])< -1.0000001 for r in rows),
        partial_sum_R=total('partial_R'),runner_sum_R=total('runner_R'),
        timeout_sum_R=sum(float(r['R']) for r in good if r['status'].startswith('TIMEOUT')),
        events=dict(Counter(code for r in rows for code in r['event_codes'].split('|') if code)))
    for count,label in ((1,'without_best1'),(5,'without_best5'),(max(1,math.ceil(n*.01)),'without_top1pct')):
        ordered=sorted(values,reverse=True);remove=sum(x>0 for x in ordered[:count]);remaining=ordered[remove:]
        out[label]=float(np.mean(remaining)) if remaining else None
    return out


def summary(rows,sm):
    selected,blocked=B.select(rows,sm);ids={(r['start_stage'],r['signal_id']) for r in selected}
    out={'raw':stats(rows),'one_basket':stats(selected),'blocked':dict(Counter(e['code'] for e in blocked))}
    for period,key in (('years','year'),('months','month')):
        out[period]={p:stats([r for r in selected if r[key]==p]) for p in sorted({r[key] for r in rows})}
    out['sides']={}
    for side in ('BUY','SELL'):
        q=[r for r in selected if r['side']==side];out['sides'][side]={'all':stats(q)}
        for period,key in (('years','year'),('months','month')):
            out['sides'][side][period]={p:stats([r for r in q if r[key]==p]) for p in out[period]}
    for r in rows:r['selected']=int((r['start_stage'],r['signal_id']) in ids)
    return out,blocked


def pairing(rows):
    byv={v:{r['setup_id']:r for r in rows if r['variant']==v and r['selected']} for v in CONFIGS}
    report={};pairs=[]
    for v in CONFIGS:
        if v=='S0':continue
        a,b=byv[v],byv['S0'];common=set(a)&set(b)
        q=[(a[k],b[k]) for k in common if a[k]['R']!='' and b[k]['R']!='']
        extra=[a[k] for k in set(a)-set(b)];lost=[b[k] for k in set(b)-set(a)]
        matched_added=[(x,y) for x,y in q if x['added']]
        report[v]={'common':len(q),'staged_common_R':sum(x['R'] for x,y in q),'S0_common_R':sum(y['R'] for x,y in q),
            'added_common':len(matched_added),'delta_R_added_common':float(np.mean([x['R']-y['R'] for x,y in matched_added])) if matched_added else None,
            'extra':len(extra),'extra_R':sum(x['R'] for x in extra if x['R']!=''),
            'missed_S0':len(lost),'missed_S0_R':sum(x['R'] for x in lost if x['R']!='')}
        for x,y in q:pairs.append(dict(variant=v,setup_id=x['setup_id'],side=x['side'],staged_R=x['R'],S0_R=y['R'],
            delta_R=x['R']-y['R'],added=x['added'],funded_risk=x['allocated_risk'],entry_improvement=x['entry_improvement'],
            e2_R=x['e2_R'],e3_R=x['e3_R']))
    return report,pairs


def verify_s0(rows,model):
    if model=='m1':old={r['signal_id']:r for r in D.read(PREVIOUS/'m1_results.csv') if r['variant']=='E3'}
    else:old={(r['stress'],r['signal_id']):r for r in D.read(PREVIOUS/'tick_results.csv') if r['variant']=='E3'}
    n=0
    for r in rows:
        if r['variant']!='S0':continue
        before=old[r['signal_id'] if model=='m1' else (r['stress'],r['signal_id'])]
        assert r['status']==before['status'] and r['selected']==int(before['selected'])
        assert (r['R']=='' and before['R']=='') or abs(r['R']-float(before['R']))<1e-9
        assert r['exit_ms']==int(before['exit_ms']);n+=1
    return n


def run(out,mode):
    if (out/f'{mode}_summary.json').exists():raise RuntimeError('Results already exist')
    started=time.perf_counter();m1,times,m5,_,pivots,_=load();signals=read_signals(out)
    manifest=json.loads((out/'definition_manifest.json').read_text(encoding='utf-8'))
    assert manifest['lock_sha256']==LOCK_SHA
    e3_all={s['setup_id']:s for s in signals if s['variant']=='E3'}
    cand=T.candidates(signals)
    if mode=='tick':cand=[s for s in cand if s['year']=='2026']
    sm={(s['variant'],s['signal_id']):s for s in cand}
    kt=[p.known for p in pivots];last_ms=(times[-1]+60)*1000-1
    rows=[];events=[];prefix_checks=0
    directory=out/(mode+'_checkpoints');directory.mkdir(exist_ok=True);signature=stamp(out)
    for ix,s in enumerate(cand):
        path=directory/f'{ix:05d}.json'
        if path.exists():
            saved=json.loads(path.read_text(encoding='utf-8'))
            if saved['signature']!=signature or saved['signal_id']!=s['signal_id']:raise RuntimeError('Checkpoint inputs changed')
            rows.extend(saved['rows']);events.extend(saved['events']);prefix_checks+=saved['prefix_checks'];continue
        begin=s['entry_epoch']*1000;end=min(begin+5*86400000,last_ms)
        trail=E.local_pivots(pivots,kt,begin//1000,end//1000)
        add=e3_all.get(s['setup_id']) if s['variant']=='E2' else None
        if add and not (add['family_B'] and S.m4(add)):add=None
        configs=[(v,f) for v,f in CONFIGS.items() if v!='S0'] if s['variant']=='E2' else [('S0',1.)]
        cases=E.STRESSES if mode=='tick' else [E.Stress()]
        batch=[];ev=[];checks=0
        if mode=='tick':
            q,missing_days=D.tick_window(D.COMMON,begin,end);present=np.unique(q['t']//60000)
            if len(q) and (np.any(np.diff(q['t'])<0) or np.any(q['ask']<q['bid'])):raise RuntimeError('Invalid quotes')
        for stress in cases:
            for v,f in configs:
                if mode=='m1':basket,_=B.simulate_m1(s,m1,times,trail,f,add)
                else:basket,_=B.simulate_ticks(s,q,trail,f,add,stress)
                r=B.result(s,basket,times,'M1_APPROX' if mode=='m1' else 'REAL_TICK_'+stress.name,last_ms,v)
                r['stress']=stress.name;r['missing_minutes']=0
                if mode=='tick':
                    check_end=basket.pos.exit_ms if basket and basket.pos.exit_ms else min(end,basket.pos.deadline if basket else end)
                    missing=E.missing_tick_minutes(times,present,s['entry_epoch'],check_end)
                    day=S.ft(check_end//1000)[:10].replace('.','')
                    bad=any(s['entry_time'][:10].replace('.','')<=x<=day for x in missing_days)
                    if len(missing) or bad or not basket:
                        r['status']='MISSING_TICK';r['R']='';r['e2_R']='';r['e3_R']=''
                        r['release_ms']=E.result(s,None,times,'TICK',last_ms)['release_ms']
                    r['missing_minutes']=len(missing)
                    if basket and stress.name=='base' and v in ('S30','S0'):
                        cut=(add['entry_epoch']*1000-1) if add else begin+120000
                        cut=max(cut,basket.pos.entry_ms)
                        a,_=B.simulate_ticks(s,q,trail,f,add,stress,until_ms=cut)
                        limited=q[:np.searchsorted(q['t'],cut,side='right')]
                        b,_=B.simulate_ticks(s,limited,[p for p in trail if p.known*1000<=cut],f,
                            add if add and add['entry_epoch']*1000<=cut else None,stress)
                        assert a.snapshot()==b.snapshot(),('staged prefix',s['signal_id']);checks+=1
                codes=diagnostic(r,basket,s,e3_all,m5,last_ms)
                for code in codes:code['signal_id']=s['signal_id'];code['stress']=stress.name
                batch.append(r);ev.extend(codes)
                if s['variant']=='E3':
                    for name in CONFIGS:
                        if name=='S0':continue
                        clone=dict(r,variant=name);batch.append(clone)
                        ev.extend([dict(e,variant=name) for e in codes])
        checkpoint(path,dict(signature=signature,signal_id=s['signal_id'],rows=batch,events=ev,prefix_checks=checks))
        rows.extend(batch);events.extend(ev);prefix_checks+=checks
        if (ix+1)%50==0:print(mode,ix+1,'/',len(cand),'seconds',round(time.perf_counter()-started),flush=True)
    report={};selection_events=[]
    for v in CONFIGS:
        report[v]={}
        for stress in (E.STRESSES if mode=='tick' else [E.Stress()]):
            a=[r for r in rows if r['variant']==v and r['stress']==stress.name]
            report[v][stress.name],blocked=summary(a,sm)
            selection_events.extend([dict(e,variant=v,stress=stress.name) for e in blocked])
    parity=verify_s0(rows,mode)
    selected_ids={(r['variant'],r['stress'],r['signal_id']) for r in rows if r['selected']}
    for e in events:e['selected']=int((e['variant'],e['stress'],e['signal_id']) in selected_ids)
    for e in selection_events:e['setup_id']='';e['selected']=0
    # Exact output columns for simulation and selection events are identical.
    fields=('time_ms','code','setup_id','variant','signal_id','stress','selected')
    D.write(out/f'{mode}_events.csv',[{k:e[k] for k in fields} for e in events+selection_events])
    D.write(out/f'{mode}_results.csv',rows)
    report['paired'],pairs=pairing([r for r in rows if r['stress']=='base'])
    D.write(out/f'{mode}_paired_S0.csv',pairs)
    report['S0_exact_rows']=parity;report['prefix_state_checks']=prefix_checks;report['seconds']=time.perf_counter()-started
    D.save_json(out/f'{mode}_summary.json',report)
    print('DONE',mode,json.dumps({v:{k:report[v]['base']['one_basket'][k] for k in ('n','mean_R','sum_R','closed_trade_DD_R','added','max_planned_risk')} for v in CONFIGS}),flush=True)


def audit(out):
    if (out/'audit.json').exists():raise RuntimeError('Audit already exists')
    from wave3_clean_audit import Prefix
    m1,times,m5,_,pivots,_=load();signals=read_signals(out);cand=T.candidates(signals)
    e3={s['setup_id']:s for s in cand if s['variant']=='E3'};kt=[p.known for p in pivots];count=0
    for ix,s in enumerate([s for s in cand if s['variant']=='E2']):
        add=e3.get(s['setup_id']);trail=E.local_pivots(pivots,kt,s['entry_epoch'],s['entry_epoch']+5*86400)
        _,full=B.simulate_m1(s,m1,times,trail,.3,add,trace=True)
        for n in {1,min(6,len(full)),max(1,len(full)//2),len(full)}:
            cut=full[n-1][0]//1000;end=bisect_left(times,cut)
            _,pre=B.simulate_m1(s,Prefix(m1,end),Prefix(times,end),[p for p in trail if p.known<cut],.3,
                add if add and add['entry_epoch']<cut else None,trace=True)
            assert pre==full[:n],('M1 staged prefix',s['signal_id'],cut);count+=1
        if (ix+1)%200==0:print('AUDIT_E2',ix+1,'PASS',flush=True)
    rows=D.read(out/'m1_results.csv');sm={(s['variant'],s['signal_id']):s for s in cand}
    cuts=[S.pt(f'{year}.{month:02d}.01 00:00:00') for year in range(2023,2027) for month in range(1,13) if (year,month)<=(2026,9)]
    for v in CONFIGS:
        a=[r for r in rows if r['variant']==v]
        for r in a:r['release_ms']=int(r['release_ms'])
        chosen,_=B.select(a,sm)
        for cut in cuts:
            pre=[]
            for r in a:
                if sm[(r['start_stage'],r['signal_id'])]['entry_epoch']>=cut:continue
                z=dict(r);z['release_ms']=min(z['release_ms'],cut*1000+1);pre.append(z)
            got,_=B.select(pre,sm)
            expected=[r for r in chosen if sm[(r['start_stage'],r['signal_id'])]['entry_epoch']<cut]
            assert [r['signal_id'] for r in got]==[r['signal_id'] for r in expected],('portfolio prefix',v,cut)
    D.save_json(out/'audit.json',dict(passed=True,m1_state_prefixes=count,e2_candidates=1014,portfolio_prefixes=len(cuts)*len(CONFIGS),
        parent_signal_prefix='Report 44: same signal source and exact fresh E2/E3 signal parity'))
    print('AUDIT_PASS',count,'state prefixes',flush=True)


def main():
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['prepare','m1','tick','audit']);p.add_argument('--out',type=Path,default=OUT)
    a=p.parse_args()
    if a.mode=='prepare':prepare(a.out)
    elif a.mode=='audit':audit(a.out)
    else:run(a.out,a.mode)


if __name__=='__main__':main()
