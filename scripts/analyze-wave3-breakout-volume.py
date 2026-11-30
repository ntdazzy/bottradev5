"""Round 49 fixed comparisons and explanatory shape tables; no strategy filter."""
import argparse
import importlib.util
import json
from pathlib import Path
import numpy as np
import wave3_breakout_volume as F

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('fixed_statistics',ROOT/'scripts/analyze-wave3-pullback-ratio.py')
A=importlib.util.module_from_spec(spec);spec.loader.exec_module(A);D=A.D
LABELS=(*F.BINS,'LOW_V0_V1','HIGH_V3_V4','VALID_NON_V2','ALL_BUY')
REFS=('LOW_V0_V1','HIGH_V3_V4','VALID_NON_V2','ALL_BUY')


def group(rows,label):
    if label=='ALL_BUY':return rows
    bins={'LOW_V0_V1':('V0','V1'),'HIGH_V3_V4':('V3','V4'),'VALID_NON_V2':('V0','V1','V3','V4')}.get(label,(label,))
    return [r for r in rows if r['bin'] in bins]


def contrast(rows,model,stress,kind,period,uncertainty=False):
    a=group(rows,'V2');sa=A.stats(a);out=[]
    for ref in REFS:
        b=group(rows,ref);sb=A.stats(b)
        diff=lambda key:sa[key]-sb[key] if sa[key] is not None and sb[key] is not None else None
        row=dict(model=model,stress=stress,period_kind=kind,period=period,comparison=ref,
            N_V2=sa['resolved'],N_other=sb['resolved'],V2_mean=sa['mean_R'],other_mean=sb['mean_R'],delta_mean=diff('mean_R'),
            V2_median=sa['median_R'],other_median=sb['median_R'],delta_median=diff('median_R'),
            delta_stop_rate=diff('initial_stop_rate'),delta_hit2_rate=diff('hit2_rate'),
            delta_partial_R=diff('mean_partial_R'),delta_runner_R=diff('mean_runner_R'),
            delta_initial_stop_R=diff('mean_nonpartial_stop_R'),delta_pre2_timeout_R=diff('mean_nonpartial_timeout_R'),
            delta_without_top5=diff('mean_without_top5'),delta_without_bottom5=diff('mean_without_bottom5'),
            delta_without_both5=diff('mean_without_both5'),ci_low=None,ci_high=None,valid_draws=0)
        if uncertainty and a and b:row.update(A.bootstrap(a,b))
        out.append(row)
    return out


def shape_stats(rows,feature):
    values=np.array([float(r[feature]) for r in rows if r[feature]!='' and np.isfinite(float(r[feature]))])
    return dict(n=len(rows),valid=len(values),missing=len(rows)-len(values),
        mean=float(np.mean(values)) if len(values) else None,median=float(np.median(values)) if len(values) else None,
        q25=float(np.percentile(values,25)) if len(values) else None,q75=float(np.percentile(values,75)) if len(values) else None,
        variance=float(np.var(values,ddof=1)) if len(values)>1 else None)


def run(path):
    if (path/'bin_metrics.csv').exists():raise RuntimeError('Analysis exists; use a fresh run')
    gate=json.loads((path/'discovery_gate.json').read_text(encoding='utf-8'))
    assert gate['passed'] and gate['N']==189 and gate['initial_stops']==103
    fm={r['signal_id']:r for r in D.read(path/'features.csv')}
    allrows=D.read(path/'m1_results.csv')+D.read(path/'tick_results.csv');buys=[]
    for r in allrows:
        r.setdefault('missing_minutes',0)
        if r['side']!='BUY' or r['selected']!='1':continue
        f=fm[r['signal_id']];assert int(f['feature_known_time'])*1000<=int(r['entry_ms'])
        buys.append(dict(r,bin=f['bin'],volume_ratio=f['break_tick_volume_ratio'],missing_reason=f['missing_reason'],
                         **{k:f[k] for k in F.SHAPES}))
    base=[r for r in buys if r['model']=='M1_APPROX'];v=A.stats(group(base,'V2'))
    assert v['n']==189 and v['initial_stop_count']==103 and abs(v['mean_R']-gate['mean_R'])<1e-12
    D.write(path/'selected_BUY_joined.csv',buys)
    D.write(path/'missing_features.csv',[r for r in fm.values() if r['bin']=='MISSING'])
    metrics=[];contrasts=[];leave=[];whatif=[];shapes=[]
    for model,stress in (('M1_APPROX','base'),('REAL_TICK','base'),('REAL_TICK','combined')):
        rows=[r for r in buys if r['model']==model and r['stress']==stress]
        periods=[('all','ALL')]+[('year',y) for y in sorted({r['year'] for r in rows})]+[('month',m) for m in sorted({r['month'] for r in rows})]
        for kind,period in periods:
            sample=[r for r in rows if kind=='all' or r[kind]==period]
            for label in LABELS:metrics.append(dict(model=model,stress=stress,period_kind=kind,period=period,bin=label,**A.stats(group(sample,label))))
            contrasts.extend(contrast(sample,model,stress,kind,period,uncertainty=kind=='all'))
        if model=='M1_APPROX':
            for year in ('2023','2024','2025','2026'):
                sample=[r for r in rows if r['year']!=year]
                for label in LABELS:leave.append(dict(excluded_year=year,bin=label,**A.stats(group(sample,label))))
                contrasts.extend(contrast(sample,model,stress,'leave_one_year_out',year))
        if stress=='base':
            for year in ['ALL']+sorted({r['year'] for r in rows}):
                sample=[r for r in rows if year=='ALL' or r['year']==year]
                for feature in F.SHAPES:
                    a=shape_stats(group(sample,'V2'),feature);b=shape_stats(group(sample,'VALID_NON_V2'),feature)
                    diff=a['mean']-b['mean'] if a['mean'] is not None and b['mean'] is not None else None
                    pooled=np.sqrt(((a['valid']-1)*a['variance']+(b['valid']-1)*b['variance'])/(a['valid']+b['valid']-2)) if a['variance'] is not None and b['variance'] is not None else None
                    shapes.append(dict(model=model,year=year,feature=feature,
                        **{'V2_'+k:v for k,v in a.items()},**{'other_'+k:v for k,v in b.items()},
                        mean_difference=diff,standardized_mean_difference=float(diff/pooled) if pooled and diff is not None else None))
        global_rows=[r for r in allrows if r['model']==model and r['stress']==stress and r['selected']=='1']
        for year in ['ALL']+sorted({r['year'] for r in global_rows}):
            for scope in ('BUY_ONLY','GLOBAL_BUY_SELL'):
                before=[r for r in global_rows if (year=='ALL' or r['year']==year) and (scope=='GLOBAL_BUY_SELL' or r['side']=='BUY')]
                removed=[r for r in before if r['side']=='BUY' and fm[r['signal_id']]['bin']=='V2']
                ids={r['signal_id'] for r in removed};after=[r for r in before if r['signal_id'] not in ids]
                a,b=A.stats(before),A.stats(after)
                lost=sum(max(0,float(r['R'])) for r in removed if r['R']!='');avoided=-sum(min(0,float(r['R'])) for r in removed if r['R']!='')
                assert abs(b['sum_R']-a['sum_R']-(avoided-lost))<1e-8
                whatif.append(dict(model=model,stress=stress,year=year,scope=scope,removed=len(removed),
                    lost_winning_R=lost,avoided_losing_R=avoided,net_historical_delta=avoided-lost,
                    before_N=a['n'],after_N=b['n'],before_sum_R=a['sum_R'],after_sum_R=b['sum_R'],
                    before_mean_R=a['mean_R'],after_mean_R=b['mean_R'],before_DD_R=a['closed_trade_DD_R'],
                    after_DD_R=b['closed_trade_DD_R'],DD_delta_R=b['closed_trade_DD_R']-a['closed_trade_DD_R'],
                    method='WHAT_IF_ONLY_NO_REPLACEMENT_TRADES'))
    for name,rows in (('bin_metrics.csv',metrics),('contrasts.csv',contrasts),('leave_one_year_out.csv',leave),
                      ('what_if_remove_V2.csv',whatif),('breakout_shape_comparison.csv',shapes)):
        D.write(path/name,rows)
    mmap={r['signal_id']:r for r in base};paired=[]
    tick_features={(r['signal_id'],r['stress']):r for r in D.read(path/'features_tick.csv')}
    for t in [r for r in buys if r['model']=='REAL_TICK']:
        m=mmap.get(t['signal_id']);f=tick_features[(t['signal_id'],t['stress'])]
        assert f['bin']==t['bin'] and f['break_tick_volume_ratio']==t['volume_ratio']
        paired.append(dict(signal_id=t['signal_id'],stress=t['stress'],bin=t['bin'],volume_ratio=t['volume_ratio'],
            tick_bin=f['bin'],selected_in_M1=int(m is not None),m1_R=m['R'] if m else '',tick_R=t['R'],
            delta_R=float(t['R'])-float(m['R']) if m and m['R']!='' and t['R']!='' else '',
            m1_status=m['status'] if m else '',tick_status=t['status'],m1_hit2=m['hit2'] if m else '',tick_hit2=t['hit2']))
    D.write(path/'M1_tick_BUY_parity.csv',paired)
    D.save_json(path/'analysis_validation.json',dict(passed=True,discovery_V2_N=v['n'],discovery_V2_mean_R=v['mean_R'],
        discovery_V2_initial_stops=v['initial_stop_count'],BUY_M1_N=len(base),tick_assignment_differences=0,
        tick_selected_BUY_cases=len(paired),shape_thresholds_fitted=0,filter_applied=False,
        analysis_source_sha256=D.sha(Path(__file__)),shared_stats_sha256=D.sha(ROOT/'scripts/analyze-wave3-pullback-ratio.py'),
        outputs={p.name:D.sha(p) for p in sorted(path.glob('*.csv'))}))
    print('ANALYSIS_DONE',len(metrics),len(contrasts),len(shapes),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--run',type=Path,required=True);run(parser.parse_args().run)
