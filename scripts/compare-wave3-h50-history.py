"""Fixed H50 payout comparison on existing causal H70 paths; no signal search."""
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'local/wave3-clean-20261002-final'
OUT=ROOT/'local/wave3-h50-57/history-comparison'

def payout(r70,hit2,exit_slip=0.):
    if not hit2:return r70
    runner=(r70-.7*(2-exit_slip))/.3
    return .5*(2-exit_slip)+.5*runner

def metrics(rows,key):
    values=[float(r[key]) for r in sorted(rows,key=lambda x:(int(x['exit_ms']),x['signal_id']))]
    equity=peak=dd=0.
    for value in values:
        equity+=value;peak=max(peak,equity);dd=max(dd,peak-equity)
    return dict(N=len(values),total_R=equity,mean_R=equity/len(values) if values else None,drawdown_R=dd,
                wins=sum(v>0 for v in values),losses=sum(v<0 for v in values),
                hit2=sum(r['hit2']=='1' for r in rows))

def run():
    # Known outcomes exercise both signs and show the runner tradeoff explicitly.
    assert payout(-1,False)==-1
    assert abs(payout(1.1,True)-.5)<1e-12  # +2R partial followed by original -1R stop
    assert abs(payout(4.4,True)-6)<1e-12  # runner exits at +10R
    assert abs(payout(1.4,True,0)-1)<1e-12
    assert abs(payout(.7*1.95+.3*4.95,True,.05)-3.45)<1e-12
    OUT.mkdir(parents=True,exist_ok=True)
    all_rows=[];provenance={}
    for name in ['m1_results.csv','tick_results.csv']:
        path=SOURCE/name
        provenance[name]=hashlib.sha256(path.read_bytes()).hexdigest()
        with path.open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f,delimiter=';'))
        for r in rows:
            if r['selected']!='1':continue
            if not r['R']:continue  # no invented ambiguous/incomplete outcome
            exit_slip=.02 if r['model'].endswith('exit002') else .05 if r['model'].endswith(('exit005','combined')) else 0.
            value=payout(float(r['R']),r['hit2']=='1',exit_slip)
            all_rows.append({**r,'R_H70':float(r['R']),'R_H50':value,'delta_R':value-float(r['R'])})
    result={'method':'Algebraic payout comparison on fixed causal H70 paths; does not rerun all bars/ticks or model new lot admission. Entry, stop/trail triggers, timeout and basket release are independent of remaining fraction. Native H50 stream tests validate this separately.',
            'source_sha256':provenance,'models':{}}
    for model in sorted({r['model'] for r in all_rows}):
        rs=[r for r in all_rows if r['model']==model]
        groups={}
        for period in ['ALL',*sorted({r['year'] for r in rs}),*sorted({r['month'] for r in rs})]:
            groups[period]={}
            for side in ['ALL','BUY','SELL']:
                selected=[r for r in rs if (period=='ALL' or period in [r['year'],r['month']]) and (side=='ALL' or r['side']==side)]
                a,b=metrics(selected,'R_H70'),metrics(selected,'R_H50')
                groups[period][side]={'H70':a,'H50':b,'delta_R':b['total_R']-a['total_R'],
                                      'helped':sum(r['delta_R']>1e-10 for r in selected),'hurt':sum(r['delta_R']<-1e-10 for r in selected)}
        result['models'][model]=groups
    assert result['models']['M1_APPROX']['ALL']['ALL']['H70']['N']==685
    assert abs(result['models']['M1_APPROX']['ALL']['ALL']['H70']['total_R']-85.3225)<.001
    assert result['models']['REAL_TICK_base']['ALL']['ALL']['H70']['N']==140
    assert abs(result['models']['REAL_TICK_base']['ALL']['ALL']['H70']['total_R']-29.1857)<.001
    with (OUT/'paired-trades.csv').open('w',encoding='utf8',newline='') as f:
        fields=list(dict.fromkeys(k for r in all_rows for k in r))
        w=csv.DictWriter(f,fieldnames=fields,delimiter=';');w.writeheader();w.writerows(all_rows)
    (OUT/'summary.json').write_text(json.dumps(result,indent=2,allow_nan=False),encoding='utf8')
    print(json.dumps({m:result['models'][m]['ALL'] for m in ['M1_APPROX','REAL_TICK_base','REAL_TICK_combined']},indent=2))

if __name__=='__main__':run()
