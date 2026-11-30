"""Requested round-47 fill correction, path cohorts and explicit rescue accounting."""
import argparse
from collections import defaultdict
import importlib.util
import json
from pathlib import Path
import time
import numpy as np
import wave3_clean_signals as S
import wave3_protection_fills as F

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('protection_report',ROOT/'scripts/report-wave3-protection.py')
R=importlib.util.module_from_spec(spec);spec.loader.exec_module(R);D=R.D
LOCK=ROOT/'docs/research/47-wave3-profit-protection-supplement-lock.json'
LOCK_SHA='3461985c2af5080717030f3e3ab0a22e0b245aa297e55511b79e99e25c26521d'
GROUPS=('ALL_REACHED_1R','RETURN_ORIGINAL_STOP_BEFORE_2R','RETURN_ORIGINAL_STOP_ANY_TIME',
        'REACHED_1_5R','REACHED_2R','EXCEEDED_3R','RUNNER_EXIT_PRICE_AT_LEAST_5R')


def initial_stop(r):
    if not R.resolved(r) or r['status'] not in ('STOP','GAP_STOP','RUNNER_EXIT'):return False
    d=1 if r['side']=='BUY' else -1
    return abs(R.num(r,'final_stop')-(R.num(r,'entry')-d*R.num(r,'risk_price')))<1e-8


def new_stop(r,p0):
    return R.resolved(r) and R.resolved(p0) and r['status'] in ('STOP','GAP_STOP','RUNNER_EXIT') and int(r['exit_ms'])<int(p0['exit_ms'])


def extra_stats(rows,p0):
    out=R.stats(rows);ok=[r for r in rows if R.resolved(r)];n=len(ok)
    at_initial=sum(initial_stop(r) for r in ok)
    before2=sum(initial_stop(r) and not R.flag(r,'hit2') for r in ok)
    stops=sum(new_stop(r,p0[r['signal_id']]) for r in ok)
    out.update(win_rate=out['wins']/n if n else None,initial_stop_before2=before2,initial_stop_any=at_initial,
        initial_stop_rate=before2/n if n else None,initial_stop_any_rate=at_initial/n if n else None,
        hit1_rate=out['hit1_definite']/len(rows) if rows else None,
        hit1_possible_rate=out['hit1_possible']/len(rows) if rows else None,new_stop_count=stops)
    return out


def path_groups(a,possible=False):
    if not R.resolved(a):return []
    mfe=R.num(a,'mfe_upper' if possible else 'mfe_lower')
    if mfe<1-1e-9:return []
    groups=['ALL_REACHED_1R']
    if initial_stop(a):
        groups.append('RETURN_ORIGINAL_STOP_ANY_TIME')
        if not R.flag(a,'hit2'):groups.append('RETURN_ORIGINAL_STOP_BEFORE_2R')
    if mfe>=1.5-1e-9:groups.append('REACHED_1_5R')
    if R.flag(a,'hit2'):groups.append('REACHED_2R')
    if mfe>3+1e-9:groups.append('EXCEEDED_3R')
    if R.flag(a,'hit2') and R.num(a,'runner_R')/R.num(a,'remaining')+F.STRESSES[a['stress']].exit_r>=5-1e-9:
        groups.append('RUNNER_EXIT_PRICE_AT_LEAST_5R')
    return groups


def rescue_pairs(rows):
    p0={r['signal_id']:r for r in rows if r['variant']=='P0' and R.flag(r,'selected')}
    out=[]
    for r in rows:
        if r['variant']=='P0' or r['signal_id'] not in p0:continue
        a=p0[r['signal_id']];known=R.resolved(a) and R.resolved(r)
        delta=R.num(r,'R')-R.num(a,'R') if known else ''
        old=R.num(a,'R');loss=known and old< -1e-9;win=known and old>1e-9
        full_stop=known and initial_stop(a) and not R.flag(a,'hit2')
        early=known and int(r['exit_ms'])<int(a['exit_ms'])
        out.append(dict(variant=r['variant'],signal_id=r['signal_id'],side=r['side'],year=r['year'],month=r['month'],
            P0_R=a['R'],variant_R=r['R'],known=int(known),delta_R=delta,
            saved_exact_minus1=int(known and abs(old+1)<1e-8 and delta>1e-8),
            saved_full_stop=int(full_stop and delta>1e-8),new_stops=int(new_stop(r,a)),
            killed_hit2=int(known and R.flag(a,'hit2') and not R.flag(r,'hit2')),
            killed_winner=int(win and early and delta< -1e-8),
            rescued_loss_R=max(delta,0.) if loss else 0.,worsened_loss_R=-min(delta,0.) if loss else 0.,
            lost_winner_R=-min(delta,0.) if win else 0.,lost_winner_early_R=-min(delta,0.) if win and early else 0.,
            improved_winner_R=max(delta,0.) if win else 0.,neutral_delta_R=delta if known and not loss and not win else 0.))
    return out


def rescue_stats(rows):
    names=('saved_exact_minus1','saved_full_stop','new_stops','killed_hit2','killed_winner',
           'rescued_loss_R','worsened_loss_R','lost_winner_R','lost_winner_early_R','improved_winner_R','neutral_delta_R')
    out={k:sum(r[k] for r in rows) for k in names}
    out.update(n=len(rows),resolved=sum(r['known'] for r in rows),unknown=sum(not r['known'] for r in rows),
               paired_delta_R=sum(r['delta_R'] for r in rows if r['known']))
    out['net_rescue_minus_winners_R']=out['rescued_loss_R']-out['lost_winner_R']
    total=out['net_rescue_minus_winners_R']-out['worsened_loss_R']+out['improved_winner_R']+out['neutral_delta_R']
    assert abs(total-out['paired_delta_R'])<1e-8
    return out


def tables(legacy,actual,out):
    metrics=[];groups=[];paired=[];pair_metrics=[];members=[]
    for basis,source in (('LEGACY',legacy),('ACTUAL_QUOTES',actual)):
        for model in ('M1_APPROX','REAL_TICK'):
            for stress in sorted({r['stress'] for r in source if r['model']==model}):
                rows=[r for r in source if r['model']==model and r['stress']==stress]
                bases={r['signal_id']:r for r in rows if r['variant']=='P0'}
                metadata=dict(basis=basis,model=model,stress=stress)
                for variant in R.VARIANTS:
                    chosen=[r for r in rows if r['variant']==variant and R.flag(r,'selected')]
                    periods=[('all','ALL')]+[('year',y) for y in sorted({r['year'] for r in chosen})]+[('month',m) for m in sorted({r['month'] for r in chosen})]
                    for kind,period in periods:
                        for side in ('ALL','BUY','SELL'):
                            g=[r for r in chosen if (kind=='all' or r[kind]==period) and (side=='ALL' or r['side']==side)]
                            metrics.append(dict(**metadata,variant=variant,period_kind=kind,period=period,side=side,**extra_stats(g,bases)))
                pr=rescue_pairs(rows)
                paired.extend(dict(**metadata,**r) for r in pr)
                for variant in R.VARIANTS[1:]:
                    for year in ['ALL']+sorted({r['year'] for r in pr}):
                        for side in ('ALL','BUY','SELL'):
                            g=[r for r in pr if r['variant']==variant and (year=='ALL' or r['year']==year) and (side=='ALL' or r['side']==side)]
                            pair_metrics.append(dict(**metadata,variant=variant,year=year,side=side,**rescue_stats(g)))
                # Path grouping is defined on P0, not on a censored protected exit.
                if stress!='base':continue
                p0=[r for r in rows if r['variant']=='P0' and R.flag(r,'selected')]
                for a in p0:
                    certain=path_groups(a);possible=path_groups(a,True)
                    for group in possible:
                        members.append(dict(**metadata,signal_id=a['signal_id'],side=a['side'],year=a['year'],group=group,certain=int(group in certain)))
                for group in GROUPS:
                    ids={a['signal_id'] for a in p0 if group in path_groups(a)}
                    possible_ids={a['signal_id'] for a in p0 if group in path_groups(a,True)}
                    for year in ['ALL']+sorted({a['year'] for a in p0}):
                        for side in ('ALL','BUY','SELL'):
                            for variant in R.VARIANTS:
                                scope=[r for r in rows if r['variant']==variant and (year=='ALL' or r['year']==year) and (side=='ALL' or r['side']==side)]
                                g=[r for r in scope if r['signal_id'] in ids]
                                s=R.stats(g)
                                groups.append(dict(**metadata,group=group,year=year,side=side,variant=variant,
                                    certain_P0_samples=len(g),possible_P0_samples=sum(r['signal_id'] in possible_ids for r in scope),
                                    resolved=s['resolved'],ambiguous=s['ambiguous'],mean_R=s['mean_R'],sum_R=s['sum_R'],
                                    mean_MFE=s['mean_mfe_lower'],mean_MAE=s['mean_mae_lower']))
    for name,rows in (('supplement_metrics.csv',metrics),('path_groups.csv',groups),('path_members.csv',members),
                      ('rescue_pairs.csv',paired),('rescue_metrics.csv',pair_metrics)):
        D.write(out/name,rows)
    return metrics,groups,pair_metrics


def run(source,out):
    started=time.perf_counter();out.mkdir(parents=True,exist_ok=True)
    if (out/'actual_tick_results.csv').exists():raise RuntimeError('Choose a fresh output directory')
    assert D.sha(LOCK)==LOCK_SHA,'Supplement lock changed'
    manifest=json.loads((source/'manifest.json').read_text(encoding='utf-8'))
    for name,h in manifest['files'].items():assert D.sha(ROOT/name)==h,name
    for name,h in manifest['inputs'].items():assert D.sha(Path(name))==h,name
    hashes=json.loads((source/'tick_sources.json').read_text(encoding='utf-8'))
    for name,h in hashes.items():assert D.sha(D.COMMON/name)==h,name
    m1=D.read(source/'m1_results.csv');ticks=D.read(source/'tick_results.csv')
    parity=0
    for population,name in ((m1,'m1'),(ticks,'tick')):
        old=D.read(ROOT/f'local/wave3-clean-20261002-final/{name}_results.csv')
        sm={(r['signal_id'],r['model'].removeprefix('REAL_TICK_') if name=='tick' else 'base'):r for r in old}
        for r in population:
            if r['variant']!='P0':continue
            a=sm[(r['signal_id'],r['stress'])]
            for key in ('R','entry','entry_ms','exit_ms','status','selected','hit2'):
                if r[key]==a[key]:continue
                assert abs(float(r[key])-float(a[key]))<1e-8,(r['signal_id'],key)
            parity+=1
    bars=S.load_m1();times=[b[0] for b in bars];new_m1=[];events=[];prefix=0
    for r in m1:
        new,ev=F.reprice(r,lambda level,ms:F.m1_price(r,level,ms,bars,times))
        for e in ev:
            end=int(np.searchsorted(times,e['time_ms']//1000,side='right'))
            assert F.m1_price(r,e['level'],e['time_ms'],bars[:end],times[:end])==F.m1_price(r,e['level'],e['time_ms'],bars,times)
            prefix+=1
        new_m1.append(new);events.extend(ev)
    by_id=defaultdict(list)
    for r in ticks:by_id[r['signal_id']].append(r)
    new_ticks=[]
    for ix,(signal_id,rows) in enumerate(by_id.items()):
        event_times=[ms for r in rows if R.resolved(r) for level,ms,fraction in F.partial_events(r)]
        if event_times:q,missing=D.tick_window(D.COMMON,min(event_times),max(event_times))
        else:q=np.empty(0,dtype=D.DTYPE);missing=[]
        assert not missing,(signal_id,missing)
        for r in rows:
            new,ev=F.reprice(r,lambda level,ms:F.tick_price(r,level,ms,q))
            for e in ev:
                limited=q[:np.searchsorted(q['t'],e['time_ms'],side='right')]
                assert F.tick_price(r,e['level'],e['time_ms'],limited)==F.tick_price(r,e['level'],e['time_ms'],q)
                prefix+=1
            new_ticks.append(new);events.extend(ev)
        if (ix+1)%50==0:print('ACTUAL_QUOTE',ix+1,'/',len(by_id),flush=True)
    # Restore source row order to make direct comparison and reruns deterministic.
    lookup={(r['signal_id'],r['variant'],r['stress']):r for r in new_ticks}
    new_ticks=[lookup[(r['signal_id'],r['variant'],r['stress'])] for r in ticks]
    for old,new in zip(m1+ticks,new_m1+new_ticks):
        for key in ('entry_ms','entry','risk_price','exit_ms','release_ms','deadline_ms','hit1_ms','hit2_ms','final_stop','status','selected','runner_R','final_leg_R'):
            assert old[key]==new[key],key
    D.write(out/'actual_m1_results.csv',new_m1);D.write(out/'actual_tick_results.csv',new_ticks);D.write(out/'actual_partial_fills.csv',events)
    tables(m1+ticks,new_m1+new_ticks,out)
    D.save_json(out/'supplement_validation.json',dict(passed=True,P0_legacy_parity_cases=parity,
        outcome_rows=len(new_m1)+len(new_ticks),partial_events=len(events),partial_price_prefix_checks=prefix,
        all_decision_and_stop_fields_unchanged=True,seconds=time.perf_counter()-started,
        accounting_note='Only earlier realized partial PnL repriced. Quantity, risk, entry, stop and timeout decisions do not read realized PnL, so event path and selection are unchanged.'))
    paths=[Path(__file__),ROOT/'scripts/wave3_protection_fills.py',ROOT/'scripts/report-wave3-protection.py',LOCK]
    D.save_json(out/'supplement_manifest.json',dict(source={str(p.relative_to(ROOT)):D.sha(p) for p in paths},
        original_results={p.name:D.sha(p) for p in (source/'m1_results.csv',source/'tick_results.csv')},
        data_manifest=D.sha(source/'manifest.json'),tick_sources=D.sha(source/'tick_sources.json'),
        output_hashes={p.name:D.sha(p) for p in sorted(out.glob('*.csv'))}))
    print('SUPPLEMENT_DONE',len(new_m1)+len(new_ticks),'prefix',prefix,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--source',type=Path,default=ROOT/'local/wave3-protection-20261003-final')
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();run(args.source,args.out)
