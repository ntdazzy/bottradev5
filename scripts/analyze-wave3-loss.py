"""Join entry-only features to outcomes for descriptive, never prescriptive, diagnostics."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
LOCK=ROOT/'docs/research/46-wave3-loss-root-cause-lock.json'
SHA='76aec9f2b9d0c988a14650eed61eab5d8ad305fbb9e12c7639ea4ca9f76c1bcc'
THRESHOLDS=(.25,.5,.75,1.,1.5,2.)
FEATURES={
    'nearest_R':('obstacle','obstacle_R'),
    'M15_distance_R':('obstacle','obstacle_R'),'M30_distance_R':('obstacle','obstacle_R'),
    'H1_distance_R':('obstacle','obstacle_R'),'H4_distance_R':('obstacle','obstacle_R'),
    'break_extension_ATR':('breakout','break_extension_ATR'),
    'break_body_ratio':('breakout','break_body_ratio'),'break_forward_wick_ratio':('breakout','break_wick_ratio'),
    'break_tick_volume_ratio':('volume','break_tick_volume_ratio'),
    'pullback_impulse_fraction':('pullback','pullback_impulse_fraction'),
    'pullback_extension_fraction':('pullback','pullback_extension_fraction'),'pullback_bars':('pullback','pullback_bars'),
    'entry_bounce_ATR':('entry','entry_bounce_ATR'),
    'entry_bounce_pullback_fraction':('entry','entry_bounce_pullback_fraction'),
    'risk_ATR':('risk','risk_ATR'),'ATR_rank':('volatility','ATR_causal_rank'),
    'session':('session',None),'break_closed_outside':('breakout',None),'entry_beyond_opposite':('entry',None)
}


def read(path):
    with open(path,encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f,delimiter=';'))


def write(path,rows):
    with open(path,'x',encoding='utf-8',newline='') as f:
        if rows:
            keys=list(dict.fromkeys(k for r in rows for k in r))
            w=csv.DictWriter(f,fieldnames=keys,delimiter=';');w.writeheader();w.writerows(rows)


def save(path,data):
    with open(path,'x',encoding='utf-8') as f:json.dump(data,f,ensure_ascii=False,indent=2,allow_nan=False)


def num(row,key):
    x=row.get(key,'')
    return float(x) if x!='' and x is not None else None


def stats(rows):
    rows=sorted(rows,key=lambda r:(int(r['entry_ms']),r['signal_id']))
    values=[float(r['R']) for r in rows];n=len(rows);eq=peak=dd=0.
    for x in values:eq+=x;peak=max(peak,eq);dd=max(dd,peak-eq)
    total=lambda key:sum(float(r[key]) for r in rows)
    out=dict(n=n,mean_R=sum(values)/n if n else None,sum_R=sum(values),DD_R=dd,
        wins=sum(x>1e-9 for x in values),losses=sum(x< -1e-9 for x in values),
        loss_rate=sum(x< -1e-9 for x in values)/n if n else None,
        stop_rate=sum(int(r['initial_stop']) for r in rows)/n if n else None,
        timeout_rate=sum(r['exit_type'].startswith('TIMEOUT') for r in rows)/n if n else None,
        hit2_rate=sum(int(r['hit2']) for r in rows)/n if n else None,
        partial_R=total('partial_R'),runner_R=total('runner_R'),nonpartial_stop_R=total('nonpartial_stop_R'),
        nonpartial_timeout_R=total('nonpartial_timeout_R'),timeout_R=total('timeout_R'))
    assert abs(out['partial_R']+out['runner_R']+out['nonpartial_stop_R']+out['nonpartial_timeout_R']-out['sum_R'])<1e-8
    return out


def join(features,outcomes):
    fm={r['signal_id']:r for r in features}
    if set(fm)!={r['signal_id'] for r in outcomes}:raise AssertionError('Feature/outcome IDs differ')
    out=[]
    for r in outcomes:
        f=fm[r['signal_id']]
        # Preserve both normalization distances; pre-entry proxy never overwrites actual execution risk.
        row=dict(f);row['feature_risk_price']=row.pop('risk_price')
        row.update(r);out.append(row)
    return out


def bin_label(r,key,bins):
    if key=='session':return r[key]
    value=num(r,key)
    if value is None:return 'NONE' if 'distance_R' in key or key=='nearest_R' else 'MISSING'
    if key.startswith('pullback_') and r['pullback_state']!='NORMAL':return 'NON_STANDARD_STRUCTURE'
    if key=='entry_bounce_pullback_fraction' and num(r,'pullback_price')<=0:return 'NON_STANDARD_STRUCTURE'
    if key in ('break_closed_outside','entry_beyond_opposite'):return 'YES' if value else 'NO'
    cutoffs=bins[FEATURES[key][1]]
    for i,cut in enumerate(cutoffs):
        if value<cut:return f'<{cut:g}' if i==0 else f'{cutoffs[i-1]:g}..<{cut:g}'
    return f'>={cutoffs[-1]:g}'


def standardized(group,rest):
    years=[]
    for y in sorted({r['year'] for r in group}):
        a=[float(r['R']) for r in group if r['year']==y];b=[float(r['R']) for r in rest if r['year']==y]
        if a and b:years.append(dict(year=y,n_group=len(a),n_rest=len(b),group_mean=float(np.mean(a)),rest_mean=float(np.mean(b)),delta=float(np.mean(a)-np.mean(b))))
    n=sum(x['n_group'] for x in years)
    return sum(x['n_group']*x['delta'] for x in years)/n if n else None,years


def bootstrap(group,rest,draws=2000):
    rng=np.random.default_rng(20261003);parts=[];weights=[]
    for y in sorted({r['year'] for r in group}):
        a=[r for r in group if r['year']==y];b=[r for r in rest if r['year']==y]
        if not a or not b:continue
        dates=sorted({r['entry_time'][:10] for r in a+b});ids={d:i for i,d in enumerate(dates)}
        data=np.zeros((len(dates),4))
        for side,rows in enumerate((a,b)):
            for r in rows:
                i=ids[r['entry_time'][:10]];data[i,side*2]+=float(r['R']);data[i,side*2+1]+=1
        sampled=data[rng.integers(0,len(dates),(draws,len(dates)))].sum(axis=1)
        valid=(sampled[:,1]>0)&(sampled[:,3]>0)
        delta=np.full(draws,np.nan);delta[valid]=sampled[valid,0]/sampled[valid,1]-sampled[valid,2]/sampled[valid,3]
        parts.append(delta);weights.append(len(a))
    if not parts:return dict(ci_low=None,ci_high=None,valid_draws=0)
    values=np.average(np.stack(parts),axis=0,weights=weights);values=values[np.isfinite(values)]
    lo,hi=np.percentile(values,[2.5,97.5])
    return dict(ci_low=float(lo),ci_high=float(hi),valid_draws=len(values))


def associations(rows,bins):
    groups=[];contrasts=[]
    for key,(family,_) in FEATURES.items():
        for r in rows:r['bin_'+key]=bin_label(r,key,bins)
        for side in ('BUY','SELL'):
            eligible=[r for r in rows if r['side']==side]
            labels=sorted({r['bin_'+key] for r in eligible})
            for label in labels:
                a=[r for r in eligible if r['bin_'+key]==label]
                for y in ('ALL',*sorted({r['year'] for r in eligible})):
                    subset=a if y=='ALL' else [r for r in a if r['year']==y]
                    groups.append(dict(feature=key,family=family,group=label,side=side,year=y,**stats(subset)))
                b=[r for r in eligible if r['bin_'+key]!=label and r['bin_'+key] not in ('MISSING','NON_STANDARD_STRUCTURE')]
                delta,years=standardized(a,b)
                sa,sb=stats(a),stats(b)
                rankable=len(a)>=25 and len(b)>=25 and label not in ('MISSING','NON_STANDARD_STRUCTURE')
                contrasts.append(dict(feature=key,family=family,group=label,side=side,n=len(a),rest_n=len(b),
                    mean_R=sa['mean_R'],rest_R=sb['mean_R'],sum_R=sa['sum_R'],loss_rate=sa['loss_rate'],rest_loss_rate=sb['loss_rate'],
                    stop_rate=sa['stop_rate'],rest_stop_rate=sb['stop_rate'],DD_R=sa['DD_R'],adjusted_delta=delta,
                    negative_years=sum(x['delta']<0 for x in years),supported_years=len(years),rankable=rankable,
                    years=years,ci_low=None,ci_high=None))
    top={}
    for side in ('BUY','SELL'):
        candidates=sorted([r for r in contrasts if r['side']==side and r['rankable'] and r['adjusted_delta'] is not None and r['adjusted_delta']<0],key=lambda r:r['adjusted_delta'])
        chosen=[];families=set()
        for r in candidates:
            if r['family'] in families:continue
            families.add(r['family']);chosen.append(r)
            if len(chosen)==5:break
        for r in chosen:
            a=[x for x in rows if x['side']==side and x['bin_'+r['feature']]==r['group']]
            b=[x for x in rows if x['side']==side and x['bin_'+r['feature']]!=r['group'] and x['bin_'+r['feature']] not in ('MISSING','NON_STANDARD_STRUCTURE')]
            r.update(bootstrap(a,b))
        top[side]=chosen
    return groups,contrasts,top


def loss_paths(rows):
    out=[]
    for side in ('BUY','SELL','ALL'):
        for y in ('ALL',*sorted({r['year'] for r in rows})):
            a=[r for r in rows if (side=='ALL' or r['side']==side) and (y=='ALL' or r['year']==y) and r['pnl_label']=='LOSS']
            for x in THRESHOLDS:
                key=str(x).replace('.','p');yes=[r for r in a if r['hit_'+key+'_definite']=='1']
                possible=[r for r in a if r['hit_'+key+'_possible']=='1']
                out.append(dict(side=side,year=y,threshold_R=x,losses=len(a),definite=len(yes),possible=len(possible),
                    ambiguous=len(possible)-len(yes),fraction=len(yes)/len(a) if a else None,**{'hitloss_'+k:v for k,v in stats(yes).items()}))
    return out


def run(path):
    if hashlib.sha256(LOCK.read_bytes()).hexdigest()!=SHA:raise RuntimeError('Definition changed')
    if (path/'analysis.json').exists():raise RuntimeError('Analysis already exists')
    bins=json.loads(LOCK.read_text())['bins'];m1=join(read(path/'features_m1.csv'),read(path/'outcomes_m1.csv'))
    tick=join(read(path/'features_tick.csv'),read(path/'outcomes_tick.csv'))
    model_results={}
    for model,rows in (('M1',m1),('TICK2026',tick)):
        summary={'all':stats(rows),'sides':{},'years':{},'pnl_labels':{},'exit_types':{},'runner':{}}
        for side in ('BUY','SELL'):
            a=[r for r in rows if r['side']==side]
            summary['sides'][side]={'all':stats(a),'years':{y:stats([r for r in a if r['year']==y]) for y in sorted({r['year'] for r in rows})}}
            hit=[r for r in a if r['hit2']=='1'];giveback=[r for r in hit if float(r['R'])<2]
            summary['runner'][side]=dict(hit2=len(hit),below_full_2R=len(giveback),delta_from_full_2R=sum(float(r['R'])-2 for r in hit),
                final_runner_negative=sum(float(r['runner_R'])<0 for r in hit),runner_sum_R=sum(float(r['runner_R']) for r in hit),
                full_stop_after_reaching_1R=sum(r['initial_stop']=='1' and r['hit_1p0_definite']=='1' for r in a))
        for y in sorted({r['year'] for r in rows}):summary['years'][y]=stats([r for r in rows if r['year']==y])
        for label in ('WIN','LOSS','ZERO'):summary['pnl_labels'][label]=stats([r for r in rows if r['pnl_label']==label])
        for kind in sorted({r['exit_type'] for r in rows}):summary['exit_types'][kind]=stats([r for r in rows if r['exit_type']==kind])
        groups,contrasts,top=associations(rows,bins)
        model_results[model]=dict(summary=summary,top=top,loss_paths=loss_paths(rows),contrasts=contrasts)
        write(path/f'{model.lower()}_groups.csv',groups)
        write(path/f'{model.lower()}_contrasts.csv',[dict(r,years=json.dumps(r['years'])) for r in contrasts])
        write(path/f'{model.lower()}_loss_paths.csv',model_results[model]['loss_paths'])
        write(path/f'{model.lower()}_joined.csv',rows)
        sessions=[]
        for side in ('ALL','BUY','SELL'):
            for y in ('ALL',*sorted({r['year'] for r in rows})):
                for hour in range(24):
                    a=[r for r in rows if int(r['hour_utc'])==hour and (side=='ALL' or r['side']==side) and (y=='ALL' or r['year']==y)]
                    sessions.append(dict(side=side,year=y,hour_utc=hour,**stats(a)))
        write(path/f'{model.lower()}_hours.csv',sessions)
    numeric=['ATR','ATR_pct','ATR_rank','BB_width','BB_width_pct','BB_width_ATR','break_extension_ATR','break_body_ratio',
        'break_tick_volume_ratio','pullback_impulse_fraction','pullback_extension_fraction','pullback_ATR','pullback_bars',
        'entry_bounce_ATR','entry_bounce_R','risk_ATR','nearest_R']
    distributions=[]
    for side in ('ALL','BUY','SELL'):
        for y in ('ALL','2023','2024','2025','2026'):
            a=[r for r in m1 if (side=='ALL' or r['side']==side) and (y=='ALL' or r['year']==y)]
            for label in ('ALL','WIN','LOSS'):
                subset=a if label=='ALL' else [r for r in a if r['pnl_label']==label]
                for key in numeric:
                    values=[num(r,key) for r in subset if num(r,key) is not None]
                    distributions.append(dict(side=side,year=y,pnl=label,feature=key,n=len(values),missing=len(subset)-len(values),
                        mean=float(np.mean(values)) if values else None,median=float(np.median(values)) if values else None,
                        p25=float(np.percentile(values,25)) if values else None,p75=float(np.percentile(values,75)) if values else None))
    write(path/'feature_distributions.csv',distributions)
    missing={key:sum(r[key]=='' for r in m1) for key in read(path/'features_m1.csv')[0] if any(r[key]=='' for r in m1)}
    model_results['missing_features']=missing
    # 2023 side-mix standardized at the same total BUY share (descriptive composition only).
    buy_fraction=sum(r['side']=='BUY' for r in m1)/len(m1);standardized_years={}
    for y in ('2023','2024','2025','2026'):
        sb=model_results['M1']['summary']['sides']['BUY']['years'][y]['mean_R'];ss=model_results['M1']['summary']['sides']['SELL']['years'][y]['mean_R']
        standardized_years[y]=buy_fraction*sb+(1-buy_fraction)*ss
    model_results['side_mix_standardized_years']=standardized_years
    save(path/'analysis.json',model_results)
    print('ANALYSIS_DONE')
    for side in ('BUY','SELL'):
        print(side,[(r['feature'],r['group'],r['n'],round(r['mean_R'],4),round(r['adjusted_delta'],4),r['negative_years'],r['ci_low'],r['ci_high']) for r in model_results['M1']['top'][side]])


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,default=ROOT/'local/wave3-loss-20261003');run(p.parse_args().run)
