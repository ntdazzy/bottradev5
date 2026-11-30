"""Clean E1/E2/E3 comparison using the unchanged H70 execution engine."""
import argparse
import importlib.util
import json
import math
import time
from bisect import bisect_left, bisect_right
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
import numpy as np
import wave3_clean_engine as E
import wave3_clean_signals as S
import wave3_entry_timing as T

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("clean_driver",ROOT/"scripts/research-wave3-clean.py")
D=importlib.util.module_from_spec(spec);spec.loader.exec_module(D)
LOCK=ROOT/"docs/research/44-wave3-entry-timing-lock.json"
LOCK_SHA="99b89d774492e11b8b4b7e7695b6cd0582bead75f5bd63774d6a95e3387e834a"
OUT=ROOT/"local/wave3-entry-timing-20261002"
OLD=ROOT/"local/wave3-clean-20261002-final"
VARIANTS=("E1","E2","E3")


def load():
    if D.sha(LOCK)!=LOCK_SHA:raise RuntimeError("Entry timing lock changed")
    return D.load_source()


def stats(rows):
    out=D.stats(rows)
    good=[r for r in rows if r['R']!=''];v=np.array([float(r['R']) for r in good])
    n=len(good)
    mean=lambda key:float(np.mean([float(r[key]) for r in good])) if n else None
    med=lambda key:float(np.median([float(r[key]) for r in good])) if n else None
    total=lambda key:float(sum(float(r[key]) for r in good))
    out.update(wins=int(sum(v>1e-9)),losses=int(sum(v< -1e-9)),zero=int(sum(abs(v)<=1e-9)),
        median_R=float(np.median(v)) if n else None,win_rate=float(np.mean(v>1e-9)) if n else None,
        hit2_count=sum(r['hit2'] for r in good),hit2_rate=mean('hit2'),
        stop_count=sum(r['initial_stop'] for r in good),stop_rate=mean('initial_stop'),
        mfe_mean=mean('mfe'),mfe_median=med('mfe'),mae_mean=mean('mae'),mae_median=med('mae'),
        risk_price_mean=mean('risk_price'),risk_price_median=med('risk_price'),risk_atr_mean=mean('risk_atr'),
        stop_before_e3=sum(r['stop_before_e3'] for r in good),break_structure=sum(r['break_structure'] for r in good),
        break_before_e3=sum(r['break_before_e3'] for r in good),partial_sum_R=total('partial_R'),
        runner_sum_R=total('runner_R'),timeout_count=sum(r['status'].startswith('TIMEOUT') for r in good),
        timeout_sum_R=sum(float(r['R']) for r in good if r['status'].startswith('TIMEOUT')),
        max_R=float(np.max(v)) if n else None,top5_gross_profit_share=None)
    profits=sorted([x for x in v if x>0],reverse=True)
    if profits:out['top5_gross_profit_share']=float(sum(profits[:5])/sum(profits))
    ordered=sorted(v,reverse=True)
    for k,label in ((1,'without_best1'),(5,'without_best5'),(max(1,math.ceil(n*.01)),'without_top1pct')):
        removed=sum(1 for x in ordered[:k] if x>0)
        remainder=ordered[removed:]
        out[label]=dict(removed=removed,mean_R=float(np.mean(remainder)) if remainder else None,sum_R=float(sum(remainder)))
    return out


def summary(rows,sm):
    selected,blocked=E.select_baskets(rows,sm)
    chosen={r['signal_id'] for r in selected}
    out={'raw':stats(rows),'one_basket':stats(selected),'blocked':len(blocked),'years':{},'months':{},'sides':{}}
    for period,key in (('years','year'),('months','month')):
        out[period]={p:stats([r for r in selected if r[key]==p]) for p in sorted({r[key] for r in rows})}
    for side in ('BUY','SELL'):
        a=[r for r in selected if r['side']==side]
        out['sides'][side]={'all':stats(a)}
        for period,key in (('years','year'),('months','month')):
            out['sides'][side][period]={p:stats([r for r in a if r[key]==p]) for p in out[period]}
    for r in rows:r['selected']=int(r['signal_id'] in chosen)
    return out


def augment(s,pos,times,m5,model,bars=None,quotes=None,missing=False):
    r=E.result(s,pos,times,model,(times[-1]+60)*1000-1)
    if missing:
        r['status']='MISSING_TICK';r['R']=''
        r['release_ms']=E.result(s,None,times,model,(times[-1]+60)*1000-1)['release_ms']
    pi=int(s['m5_pivot_idx'])
    hypothetical=(m5[pi+3][0]+300)*1000 if pi+3<len(m5) else 0
    end=pos.exit_ms if pos and pos.exit_ms else (times[-1]+60)*1000-1
    d=1 if s['side']=='BUY' else -1
    ref=float(s['prev_same_pivot'])
    first_break=None
    if quotes is not None and pos is not None:
        q=quotes[(quotes['t']>=pos.entry_ms)&(quotes['t']<=end)]
        hit=np.flatnonzero(d*(q['bid']-ref)<0)
        if len(hit):first_break=int(q['t'][int(hit[0])])
    elif bars is not None:
        start=int(s['m1_entry_idx']);finish=bisect_right(times,end//1000)
        for t,o,h,l,c,spread in bars[start:finish]:
            # A timeout/gap exit at minute open cannot inspect the rest of that minute.
            price=o if t*1000==end else l if d>0 else h
            if d*(price-ref)<0:
                first_break=t*1000 if t*1000==end else t*1000+59999
                break
    resolved=r['R']!=''
    partial=pos.realized if resolved and pos is not None else 0.
    runner=(float(r['R'])-partial) if resolved and pos.hit2_ms>=0 else 0.
    risk=pos.risk if pos else float(s['risk_price'])
    initial_stop=int(resolved and r['status'] in ('STOP','GAP_STOP') and not r['hit2'])
    r.update(variant=s['variant'],setup_id=s['setup_id'],candidate_status=s['candidate_status'],
        risk_price=risk,risk_atr=risk/float(s['atr14']),initial_stop=initial_stop,
        hit2_ms=pos.hit2_ms if pos else -1,hypothetical_e3_ms=hypothetical,
        stop_before_e3=int(bool(hypothetical) and initial_stop and end<hypothetical),
        break_structure=int(first_break is not None),break_before_e3=int(first_break is not None and hypothetical>first_break),
        first_break_ms=first_break or 0,partial_R=partial,runner_R=runner,
        timeout_R=float(r['R']) if resolved and r['status'].startswith('TIMEOUT') else 0.)
    return r


def comparisons(rows,signals,m5,m1):
    byv={v:{r['setup_id']:r for r in rows if r['variant']==v} for v in VARIANTS}
    sm={v:{s['setup_id']:s for s in signals if s['variant']==v} for v in VARIANTS}
    final_pivots={(i,side) for _,_,i,side,_ in S.events_m5(m5,m1)[0]}
    results={}
    for variant in ('E1','E2'):
        pairs=[];early_only=[]
        for key,a in byv[variant].items():
            b=byv['E3'].get(key);sa=sm[variant][key];sb=sm['E3'].get(key)
            if b and a['R']!='' and b['R']!='' and sa['prior_same_time']==sb['prior_same_time'] and abs(float(sa['prev_same_pivot'])-float(sb['prev_same_pivot']))<1e-9:
                d=1 if a['side']=='BUY' else -1
                pairs.append(dict(setup_id=key,variant=variant,side=a['side'],early_R=a['R'],e3_R=b['R'],
                    delta_R=float(a['R'])-float(b['R']),entry_improvement=d*(float(b['entry'])-float(a['entry'])),
                    risk_shorter=float(b['risk_price'])-float(a['risk_price']),risk_shorter_pct=1-float(a['risk_price'])/float(b['risk_price']),
                    stop_change=d*(float(sb['stop'])-float(sa['stop'])),early_stop=a['initial_stop'],e3_stop=b['initial_stop'],
                    early_selected=a['selected'],e3_selected=b['selected']))
            if a['selected'] and (not b or not b['selected']):
                geometry=(int(sa['m5_pivot_idx']),'L' if a['side']=='BUY' else 'H') in final_pivots
                reason='NO_FINAL_PIVOT' if not geometry else 'NO_E3_FAMILY_B' if not sb or not int(sb['family_B']) else 'E3_M4_FAIL' if not S.m4(sb) else 'E3_ACTIVE_BASKET'
                early_only.append(dict(variant=variant,setup_id=key,side=a['side'],R=a['R'],status=a['status'],reason=reason,hit2=a['hit2']))
        def pair_stats(a):
            return {'n':len(a),**{field:float(np.mean([float(r[field]) for r in a])) if a else None for field in
                ('early_R','e3_R','delta_R','entry_improvement','risk_shorter','risk_shorter_pct','stop_change','early_stop','e3_stop')}}
        results[variant]={'matched_same_anchor':pair_stats(pairs),'matched_selected_both':pair_stats([r for r in pairs if r['early_selected'] and r['e3_selected']]),
            'matched_sides':{side:pair_stats([r for r in pairs if r['side']==side]) for side in ('BUY','SELL')},
            'early_only':{'n':len(early_only),'reasons':dict(Counter(r['reason'] for r in early_only)),
                'wins':sum(r['R']!='' and float(r['R'])>0 for r in early_only),
                'sum_R':sum(float(r['R']) for r in early_only if r['R']!='')},'pair_rows':pairs,'early_only_rows':early_only}
    return results


def prepare(out):
    if out.exists():raise RuntimeError('Choose new output; never overwrite study evidence')
    out.mkdir(parents=True)
    started=time.perf_counter();m1,times,m5,baseline,pivots,_=load()
    rows=T.build(m1,m5)
    e3=[r for r in rows if r['variant']=='E3']
    checked=D.compare_signals(e3,baseline)
    assert all(s['prior_same_known']<=s['decision_epoch'] and s['prior_opposite_known']<=s['decision_epoch'] and s['prior_opposite_prev_known']<=s['decision_epoch'] for s in rows)
    D.write(out/'signals.csv',rows)
    candidates=T.candidates(rows)
    D.save_json(out/'definition_manifest.json',{'lock_sha256':LOCK_SHA,'parent_lock_sha256':D.LOCK_SHA,
        'parent_sources':{name:D.sha(ROOT/'scripts'/name) for name in ('wave3_clean_signals.py','wave3_clean_engine.py')},
        'E3_signal_parity_fields':checked,'all_signals':dict(Counter(s['variant'] for s in rows)),
        'M4_candidates':dict(Counter(s['variant'] for s in candidates)),'seconds':time.perf_counter()-started})
    # Extend the existing real-tick cache only for newly required calendar days.
    days=set();cutoff=times[-1]+60
    for s in candidates:
        if s['year']!='2026':continue
        day=s['entry_epoch']//86400*86400
        while day<min(s['entry_epoch']+5*86400,cutoff):
            days.add(datetime.fromtimestamp(day,timezone.utc).strftime('%Y.%m.%d'));day+=86400
    missing=[d for d in sorted(days) if not (D.COMMON/(d.replace('.','')+'.ok')).exists()]
    (D.COMMON/'tick_days.txt').write_text('\n'.join(sorted(days))+'\n',encoding='utf-8')
    D.save_json(out/'tick_days.json',{'required':len(days),'new_days':missing})
    print('PREPARE_PASS',len(rows),'E3 exact fields',checked,'M4',dict(Counter(s['variant'] for s in candidates)),'missing tick days',missing,flush=True)


def normalized_signals(out):
    rows=D.read(out/'signals.csv')
    ints=('entry_epoch','decision_epoch','m1_entry_idx','m5_pivot_idx','m5_confirm_idx','family_B')
    for r in rows:
        for k in ints:r[k]=int(r[k])
    return rows


def compare_prefix_signals(actual,expected):
    """Same 1e-9 numeric tolerance as clean audit, scalar comparisons without NumPy overhead."""
    a={r['signal_id']:r for r in actual};b={r['signal_id']:r for r in expected}
    if len(a)!=len(actual) or len(b)!=len(expected) or set(a)!=set(b):
        raise AssertionError('Prefix signal identity/duplicates')
    checked=0
    for key,row in b.items():
        for col,value in row.items():
            av=a[key][col]
            try:
                x,y=float(av),float(value)
                equal=(math.isnan(x) and math.isnan(y)) or math.isclose(x,y,rel_tol=0,abs_tol=1e-9)
            except (ValueError,TypeError):
                equal=str(av)==str(value)
            if not equal:raise AssertionError((key,col,av,value))
            checked+=1
    return checked


def select_prefix_baskets(rows,signals,cut):
    visible=[]
    for r in rows:
        if signals[r['signal_id']]['entry_epoch']>=cut:continue
        z=dict(r)
        # Once its reserved deadline has passed, AMBIGUOUS must not stay active forever.
        if z['release_ms']>cut*1000:z['release_ms']=cut*1000+1
        visible.append(z)
    return E.select_baskets(visible,signals)[0]


def run_m1(out):
    if (out/'m1_summary.json').exists():raise RuntimeError('M1 evidence already exists')
    started=time.perf_counter();m1,times,m5,_,pivots,_=load()
    signals=normalized_signals(out);cand=T.candidates(signals);kt=[p.known for p in pivots];rows=[]
    for ix,s in enumerate(cand):
        trail=E.local_pivots(pivots,kt,s['entry_epoch'],s['entry_epoch']+5*86400)
        p,_=E.simulate_m1(s,m1,times,trail)
        rows.append(augment(s,p,times,m5,'M1_APPROX',bars=m1))
        if (ix+1)%500==0:print('M1',ix+1,'/',len(cand),flush=True)
    report={}
    for v in VARIANTS:
        report[v]=summary([r for r in rows if r['variant']==v],{s['signal_id']:s for s in cand if s['variant']==v})
    old={r['signal_id']:r for r in D.read(OLD/'m1_results.csv')}
    for r in rows:
        if r['variant']=='E3':
            a=old[r['signal_id']]
            assert r['status']==a['status'] and r['selected']==int(a['selected']) and abs(float(r['R'])-float(a['R']))<1e-12
    D.write(out/'m1_results.csv',rows)
    comp=comparisons(rows,signals,m5,m1)
    for v,x in comp.items():
        D.write(out/f'{v.lower()}_paired_m1.csv',x.pop('pair_rows'))
        D.write(out/f'{v.lower()}_missed_by_e3_m1.csv',x.pop('early_only_rows'))
    report['comparisons']=comp;report['seconds']=time.perf_counter()-started
    D.save_json(out/'m1_summary.json',report)
    print(json.dumps({v:report[v]['one_basket'] for v in VARIANTS}),flush=True)


def run_ticks(out):
    if (out/'tick_summary.json').exists():raise RuntimeError('Tick evidence already exists')
    started=time.perf_counter();m1,times,m5,_,pivots,_=load()
    signals=normalized_signals(out);cand=[s for s in T.candidates(signals) if s['year']=='2026']
    kt=[p.known for p in pivots];cutoff=(times[-1]+60)*1000-1;rows=[]
    checks=[]
    for ix,s in enumerate(cand):
        begin=s['entry_epoch']*1000;end=min(begin+5*86400000,cutoff)
        q,missing_days=D.tick_window(D.COMMON,begin,end)
        if len(q) and (np.any(np.diff(q['t'])<0) or np.any(q['bid']<=0) or np.any(q['ask']<q['bid'])):
            raise RuntimeError(('Invalid quote sequence',s['signal_id']))
        present=np.unique(q['t']//60000)
        trail=E.local_pivots(pivots,kt,begin//1000,end//1000)
        for stress in E.STRESSES:
            p,_=E.simulate_ticks(s,q,trail,stress)
            check_end=p.exit_ms if p and p.status!='ACTIVE' else min(end,p.deadline if p else end)
            missing_minutes=E.missing_tick_minutes(times,present,s['entry_epoch'],check_end)
            bad_day=any(s['entry_time'][:10].replace('.','')<=d<=datetime.fromtimestamp(check_end/1000,timezone.utc).strftime('%Y%m%d') for d in missing_days)
            missing=bool(len(missing_minutes) or bad_day or p is None)
            r=augment(s,p,times,m5,'REAL_TICK_'+stress.name,quotes=q,missing=missing)
            r['stress']=stress.name;r['missing_minutes']=len(missing_minutes)
            rows.append(r)
            if p and not missing and stress.name in ('base','combined'):
                # Full arrays bounded at T must match physically truncated quote/pivot arrays.
                cut=p.entry_ms+((p.exit_ms or end)-p.entry_ms)//2
                limited=q[:np.searchsorted(q['t'],cut,side='right')]
                a,_=E.simulate_ticks(s,q,trail,stress,until_ms=cut)
                b,_=E.simulate_ticks(s,limited,[x for x in trail if x.known*1000<=cut],stress)
                if a.snapshot()!=b.snapshot():raise AssertionError(('Tick prefix',s['variant'],s['signal_id'],stress.name))
                checks.append((s['variant'],s['signal_id'],stress.name,cut))
        if (ix+1)%25==0:print('TICK',ix+1,'/',len(cand),'seconds',round(time.perf_counter()-started),flush=True)
    report={}
    for v in VARIANTS:
        report[v]={}
        for stress in E.STRESSES:
            report[v][stress.name]=summary([r for r in rows if r['variant']==v and r['stress']==stress.name],
                {s['signal_id']:s for s in cand if s['variant']==v})
    old={(r['model'],r['signal_id']):r for r in D.read(OLD/'tick_results.csv')}
    parity=0
    for r in rows:
        if r['variant']!='E3':continue
        a=old[(r['model'],r['signal_id'])]
        assert r['status']==a['status'] and r['selected']==int(a['selected']) and abs(float(r['R'])-float(a['R']))<1e-12
        parity+=1
    D.write(out/'tick_results.csv',rows)
    comp=comparisons([r for r in rows if r['stress']=='base'],signals,m5,m1)
    for v,x in comp.items():
        D.write(out/f'{v.lower()}_paired_tick.csv',x.pop('pair_rows'))
        D.write(out/f'{v.lower()}_missed_by_e3_tick.csv',x.pop('early_only_rows'))
    report['comparisons']=comp;report['E3_exact_results']=parity
    report['prefix_comparisons']=len(checks);report['seconds']=time.perf_counter()-started
    D.save_json(out/'tick_summary.json',report)
    m1_results={(r['variant'],r['signal_id']):r for r in D.read(out/'m1_results.csv')}
    paired=[]
    for r in rows:
        if r['stress']!='base':continue
        a=m1_results[(r['variant'],r['signal_id'])]
        paired.append(dict(variant=r['variant'],signal_id=r['signal_id'],side=r['side'],
            m1_selected=a['selected'],tick_selected=r['selected'],m1_status=a['status'],tick_status=r['status'],
            m1_R=a['R'],tick_R=r['R'],delta_R=float(r['R'])-float(a['R']) if r['R']!='' and a['R']!='' else '',
            m1_entry=a['entry'],tick_entry=r['entry'],m1_exit_ms=a['exit_ms'],tick_exit_ms=r['exit_ms']))
    D.write(out/'m1_vs_tick.csv',paired)
    print('TICK_DONE',json.dumps({v:{k:report[v][k]['one_basket']['mean_R'] for k in ('base','combined')} for v in VARIANTS}),flush=True)


def run_prefix(out):
    if (out/'prefix_audit.json').exists():raise RuntimeError('Prefix evidence already exists')
    started=time.perf_counter();m1,times,m5,_,pivots,_=load()
    full=T.build(m1,m5)
    cuts=[]
    for year in range(2023,2027):
        for month in range(1,13):
            t=int(datetime(year,month,1,tzinfo=timezone.utc).timestamp())
            if times[0]<t<times[-1]:cuts.append(t)
    cuts+= [S.pt(x) for x in ('2023.06.01 12:02:00','2024.06.03 12:04:00','2025.06.02 12:03:00','2026.06.01 12:01:00')]
    cuts=sorted(set(cuts+[times[-1]]));evidence=[];fields=0
    signature={str(p.resolve().relative_to(ROOT)):D.sha(p) for p in
        (Path(__file__),ROOT/'scripts/wave3_entry_timing.py',ROOT/'scripts/wave3_clean_signals.py',
         ROOT/'scripts/wave3_clean_engine.py',LOCK,out/'signals.csv',out/'m1_results.csv')}
    checkpoints=out/'prefix_checkpoints';checkpoints.mkdir(exist_ok=True)
    for cut in cuts:
        checkpoint=checkpoints/f'{cut}.json'
        if checkpoint.exists():
            saved=json.loads(checkpoint.read_text(encoding='utf-8'))
            if saved['signature']!=signature:raise RuntimeError('Prefix checkpoint source differs; choose a new output')
            evidence.append(saved['evidence']);fields+=saved['fields']
            print('PREFIX_REUSED',S.ft(cut),'PASS',flush=True)
            continue
        pre=m1[:bisect_right(times,cut)]
        b=[x for x in S.resample(pre,300) if x[0]+300<=cut]
        actual=T.build(pre,b)
        expected=[r for r in full if r['decision_epoch']<=cut and r['entry_epoch']<=cut]
        # Include every feature and causal anchor; compare variants separately.
        cut_fields=0
        for v in VARIANTS:cut_fields+=compare_prefix_signals([r for r in actual if r['variant']==v],[r for r in expected if r['variant']==v])
        if len(actual)!=len(expected):raise AssertionError(('Prefix count',cut))
        row={'cut':S.ft(cut),'signals':len(actual),'pass':True}
        fields+=cut_fields;evidence.append(row)
        D.save_json(checkpoint,{'signature':signature,'evidence':row,'fields':cut_fields})
        print('PREFIX',S.ft(cut),'all signals',len(actual),'PASS',flush=True)
    # Counterfactual future candles: after the cut, even a huge collapse/rally cannot change earlier candidates.
    for cut in (cuts[15],cuts[30],cuts[-5]):
        checkpoint=checkpoints/f'mutation-{cut}.json'
        if checkpoint.exists():
            saved=json.loads(checkpoint.read_text(encoding='utf-8'))
            if saved['signature']!=signature:raise RuntimeError('Mutation checkpoint source differs')
            continue
        k=bisect_left(times,cut)
        altered=m1[:k]+[(r[0],r[1]*2,r[2]*2,r[3]*.5,r[4]*.5,r[5]) for r in m1[k:k+120]]
        result=T.build(altered,S.resample(altered,300))
        for v in VARIANTS:
            compare_prefix_signals([r for r in result if r['variant']==v and r['decision_epoch']<=cut and r['entry_epoch']<cut],
                              [r for r in full if r['variant']==v and r['decision_epoch']<=cut and r['entry_epoch']<cut])
        D.save_json(checkpoint,{'signature':signature,'pass':True})
    # Prefix one-basket selection: future outcomes cannot free capacity before the cut.
    baskets={};sm={s['signal_id']:s for s in full}
    for v in VARIANTS:
        a=[r for r in D.read(out/'m1_results.csv') if r['variant']==v]
        for r in a:r['release_ms']=int(r['release_ms']);r['exit_ms']=int(r['exit_ms'])
        chosen,_=E.select_baskets(a,sm)
        for cut in cuts:
            selected=select_prefix_baskets(a,sm,cut)
            assert [r['signal_id'] for r in selected]==[r['signal_id'] for r in chosen if sm[r['signal_id']]['entry_epoch']<cut]
        baskets[v]=len(cuts)
    D.save_json(out/'prefix_audit.json',{'pass':True,'cuts':evidence,'fields_compared':fields,
        'future_mutation_cuts':3,'one_basket_cuts':baskets,'seconds':time.perf_counter()-started})
    print('PREFIX_ALL_PASS',len(cuts),fields,flush=True)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=['prepare','m1','ticks','prefix'])
    parser.add_argument('--out',type=Path,default=OUT);args=parser.parse_args()
    if args.mode=='prepare':prepare(args.out)
    elif args.mode=='m1':run_m1(args.out)
    elif args.mode=='ticks':run_ticks(args.out)
    else:run_prefix(args.out)


if __name__=='__main__':main()
