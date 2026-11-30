"""Fixed-bin round-48 diagnostics; no feature fitting or strategy filtering."""
import argparse
import importlib.util
import json
from pathlib import Path
import statistics
import numpy as np
import wave3_pullback_ratio as F

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('clean',ROOT/'scripts/research-wave3-clean.py')
D=importlib.util.module_from_spec(spec);spec.loader.exec_module(D)
LABELS=(*F.BINS,'LOW_B0_B1','HIGH_B3_B4','VALID_NON_B2','ALL_BUY')
REFERENCES=('LOW_B0_B1','HIGH_B3_B4','VALID_NON_B2','ALL_BUY')


def group(rows,label):
    if label=='ALL_BUY':return rows
    members={'LOW_B0_B1':('B0','B1'),'HIGH_B3_B4':('B3','B4'),'VALID_NON_B2':('B0','B1','B3','B4')}.get(label,(label,))
    return [r for r in rows if r['bin'] in members]


def stats(rows):
    rows=sorted(rows,key=lambda r:(int(r['entry_ms']),r['signal_id']))
    ok=[r for r in rows if r['R']!=''];values=[float(r['R']) for r in ok];n=len(ok)
    total=lambda k:sum(float(r[k]) for r in ok)
    mean=lambda k:total(k)/n if n else None
    out=D.stats(rows);out.pop('statuses')
    vals=sorted(values);avg=lambda v:statistics.mean(v) if v else None
    out.update(median_R=statistics.median(values) if n else None,
        win_rate=sum(x>1e-9 for x in values)/n if n else None,
        initial_stop_rate=mean('initial_stop'),hit1_rate=mean('hit1_definite'),hit1_possible_rate=mean('hit1_possible'),hit2_rate=mean('hit2'),
        mean_MFE=mean('mfe_lower'),mean_MFE_possible=mean('mfe_upper'),mean_MAE=mean('mae_lower'),mean_MAE_possible=mean('mae_upper'),
        hit2_count=sum(int(r['hit2']) for r in ok),initial_stop_count=sum(int(r['initial_stop']) for r in ok),
        ambiguous=sum(r['status']=='AMBIGUOUS' for r in rows),missing=sum(r['status']=='MISSING_TICK' for r in rows),
        incomplete=sum(r['status']=='OUTCOME_INCOMPLETE' for r in rows),
        gross_winning_R=sum(x for x in values if x>0),gross_losing_R=-sum(x for x in values if x<0),
        mean_without_top5=avg(vals[:-5]) if n>5 else None,
        mean_without_bottom5=avg(vals[5:]) if n>5 else None,
        mean_without_both5=avg(vals[5:-5]) if n>10 else None,
        trim_removed_each_tail=5 if n>10 else None)
    for key in ('partial_R','runner_R','nonpartial_stop_R','nonpartial_timeout_R','timeout_R'):
        out[key]=total(key);out['mean_'+key]=mean(key)
    hits=[r for r in ok if int(r['hit2'])]
    out['runner_R_per_hit2']=sum(float(r['runner_R']) for r in hits)/len(hits) if hits else None
    out['partial_plus_runner_per_hit2']=sum(float(r['partial_R'])+float(r['runner_R']) for r in hits)/len(hits) if hits else None
    assert abs(out['partial_R']+out['runner_R']+out['nonpartial_stop_R']+out['nonpartial_timeout_R']-out['sum_R'])<1e-8
    return out


def bootstrap(a,b):
    rng=np.random.default_rng(20261003);draws=2000;totals=np.zeros((draws,4))
    for year in sorted({r['year'] for r in a+b}):
        aa=[r for r in a if r['year']==year and r['R']!=''];bb=[r for r in b if r['year']==year and r['R']!='']
        days=sorted({int(r['entry_ms'])//86400000 for r in aa+bb})
        if not days:continue
        index={d:i for i,d in enumerate(days)};data=np.zeros((len(days),4))
        for side,rows in enumerate((aa,bb)):
            for r in rows:
                i=index[int(r['entry_ms'])//86400000];data[i,side*2]+=float(r['R']);data[i,side*2+1]+=1
        totals+=data[rng.integers(0,len(days),(draws,len(days)))].sum(axis=1)
    valid=(totals[:,1]>0)&(totals[:,3]>0)
    values=totals[valid,0]/totals[valid,1]-totals[valid,2]/totals[valid,3]
    lo,hi=np.percentile(values,[2.5,97.5]) if len(values) else (None,None)
    return dict(ci_low=float(lo) if lo is not None else None,ci_high=float(hi) if hi is not None else None,valid_draws=len(values))


def contrasts(rows,model,stress,kind,period,with_bootstrap=False):
    a=group(rows,'B2');sa=stats(a);out=[]
    for ref in REFERENCES:
        b=group(rows,ref);sb=stats(b)
        diff=lambda key:sa[key]-sb[key] if sa[key] is not None and sb[key] is not None else None
        item=dict(model=model,stress=stress,period_kind=kind,period=period,comparison=ref,
            N_B2=sa['resolved'],N_other=sb['resolved'],B2_mean=sa['mean_R'],other_mean=sb['mean_R'],delta_mean=diff('mean_R'),
            B2_median=sa['median_R'],other_median=sb['median_R'],delta_median=diff('median_R'),
            delta_stop_rate=diff('initial_stop_rate'),delta_hit2_rate=diff('hit2_rate'),
            delta_partial_R=diff('mean_partial_R'),delta_runner_R=diff('mean_runner_R'),
            delta_initial_stop_R=diff('mean_nonpartial_stop_R'),delta_pre2_timeout_R=diff('mean_nonpartial_timeout_R'),
            delta_without_top5=diff('mean_without_top5'),delta_without_bottom5=diff('mean_without_bottom5'),
            delta_without_both5=diff('mean_without_both5'),ci_low=None,ci_high=None,valid_draws=0)
        if with_bootstrap and a and b:item.update(bootstrap(a,b))
        out.append(item)
    return out


def run(path):
    if (path/'bin_metrics.csv').exists():raise RuntimeError('Analysis exists; use fresh run')
    fm={r['signal_id']:r for r in D.read(path/'features.csv')}
    m1=D.read(path/'m1_results.csv');ticks=D.read(path/'tick_results.csv')
    allrows=m1+ticks;buys=[]
    for r in allrows:
        r.setdefault('missing_minutes',0)
        if r['side']!='BUY' or r['selected']!='1':continue
        f=fm[r['signal_id']];assert int(f['feature_known_time'])*1000<=int(r['entry_ms'])
        buys.append(dict(r,ratio=f['ratio'],bin=f['bin'],invalid_reason=f['invalid_reason']))
    D.write(path/'selected_BUY_joined.csv',buys)
    D.write(path/'invalid_features.csv',[r for r in fm.values() if r['bin']=='INVALID'])
    metrics=[];comparison=[];whatif=[];loyo=[]
    for model,stress in (('M1_APPROX','base'),('REAL_TICK','base'),('REAL_TICK','combined')):
        rows=[r for r in buys if r['model']==model and r['stress']==stress]
        periods=[('all','ALL')]+[('year',y) for y in sorted({r['year'] for r in rows})]+[('month',m) for m in sorted({r['month'] for r in rows})]
        for kind,period in periods:
            sample=[r for r in rows if kind=='all' or r[kind]==period]
            for label in LABELS:metrics.append(dict(model=model,stress=stress,period_kind=kind,period=period,bin=label,**stats(group(sample,label))))
            comparison.extend(contrasts(sample,model,stress,kind,period,with_bootstrap=kind=='all'))
        if model=='M1_APPROX':
            for excluded in ('2023','2024','2025','2026'):
                sample=[r for r in rows if r['year']!=excluded]
                for label in LABELS:loyo.append(dict(excluded_year=excluded,bin=label,**stats(group(sample,label))))
                comparison.extend(contrasts(sample,model,stress,'leave_one_year_out',excluded))
        global_rows=[r for r in allrows if r['model']==model and r['stress']==stress and r['selected']=='1']
        for year in ['ALL']+sorted({r['year'] for r in global_rows}):
            for scope in ('BUY_ONLY','GLOBAL_BUY_SELL'):
                before=[r for r in global_rows if (year=='ALL' or r['year']==year) and (scope=='GLOBAL_BUY_SELL' or r['side']=='BUY')]
                removed=[r for r in before if r['side']=='BUY' and fm[r['signal_id']]['bin']=='B2']
                ids={r['signal_id'] for r in removed};after=[r for r in before if r['signal_id'] not in ids]
                a,b=stats(before),stats(after);winning=sum(max(0,float(r['R'])) for r in removed if r['R']!='')
                avoided=-sum(min(0,float(r['R'])) for r in removed if r['R']!='')
                assert abs(b['sum_R']-a['sum_R']-(avoided-winning))<1e-8
                whatif.append(dict(model=model,stress=stress,year=year,scope=scope,removed=len(removed),
                    lost_winning_R=winning,avoided_losing_R=avoided,net_historical_delta=avoided-winning,
                    before_N=a['n'],after_N=b['n'],before_sum_R=a['sum_R'],after_sum_R=b['sum_R'],
                    before_mean_R=a['mean_R'],after_mean_R=b['mean_R'],before_DD_R=a['closed_trade_DD_R'],
                    after_DD_R=b['closed_trade_DD_R'],DD_delta_R=b['closed_trade_DD_R']-a['closed_trade_DD_R'],
                    method='REMOVE_FROM_EXISTING_SELECTED_LIST_NO_REPLACEMENT_TRADES'))
    for name,data in [('bin_metrics.csv',metrics),('contrasts.csv',comparison),('leave_one_year_out.csv',loyo),('what_if_remove_B2.csv',whatif)]:D.write(path/name,data)
    base=[r for r in buys if r['model']=='M1_APPROX'];mmap={r['signal_id']:r for r in base};paired=[]
    for t in [r for r in buys if r['model']=='REAL_TICK']:
        m=mmap.get(t['signal_id']);f=fm[t['signal_id']]
        assert t['bin']==f['bin'] and t['ratio']==f['ratio']
        paired.append(dict(signal_id=t['signal_id'],stress=t['stress'],bin=t['bin'],ratio=t['ratio'],
            selected_in_M1=int(m is not None),m1_R=m['R'] if m else '',tick_R=t['R'],
            delta_R=float(t['R'])-float(m['R']) if m and m['R']!='' and t['R']!='' else '',
            m1_status=m['status'] if m else '',tick_status=t['status'],m1_hit2=m['hit2'] if m else '',tick_hit2=t['hit2']))
    D.write(path/'M1_tick_BUY_parity.csv',paired)
    # Approved quote-fill sensitivity stays explicitly separate from CLEAN.
    sensitivity=[]
    supplementary=ROOT/'local/wave3-protection-20261003-supplement'
    validation=json.loads((supplementary/'supplement_manifest.json').read_text(encoding='utf-8'))
    assert D.sha(supplementary/'actual_tick_results.csv')==validation['output_hashes']['actual_tick_results.csv']
    source=D.read(supplementary/'actual_tick_results.csv')
    for stress in ('base','combined'):
        actual={r['signal_id']:r for r in source if r['variant']=='P0' and r['stress']==stress}
        clean=[r for r in buys if r['model']=='REAL_TICK' and r['stress']==stress];sample=[]
        for r in clean:
            a=actual[r['signal_id']];assert r['selected']==a['selected'] and r['entry_ms']==a['entry_ms'] and r['exit_ms']==a['exit_ms']
            sample.append({**r,'R':a['R'],'partial_R':float(a['partial1_R'])+float(a['partial2_R']),'timeout_R':a['timeout_R']})
        for label in LABELS:sensitivity.append(dict(model='ACTUAL_PARTIAL_QUOTE_SENSITIVITY',stress=stress,bin=label,**stats(group(sample,label))))
    D.write(path/'actual_partial_quote_sensitivity.csv',sensitivity)
    discovery=stats(group(base,'B2'))
    assert discovery['n']==168 and abs(discovery['mean_R']-.02241)<.000005 and abs(discovery['initial_stop_rate']-93/168)<1e-12
    D.save_json(path/'analysis_validation.json',dict(passed=True,discovery_B2_N=discovery['n'],discovery_B2_mean_R=discovery['mean_R'],
        discovery_B2_initial_stops=discovery['initial_stop_count'],BUY_M1_N=len(base),tick_bin_assignment_differences=0,
        tick_selected_BUY_cases=len(paired),bin_count=5,invalid_separate=True,filter_applied=False,
        outputs={p.name:D.sha(p) for p in sorted(path.glob('*.csv'))}))
    print('ANALYSIS_DONE',len(metrics),len(comparison),'B2',discovery['n'],discovery['mean_R'],flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--run',type=Path,required=True);run(parser.parse_args().run)
