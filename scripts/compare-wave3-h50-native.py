"""Verify H50 versus H70 from native MT5 streams; keep sizing and payout separate."""
import argparse
import csv
import importlib.util
import json
from pathlib import Path

SPEC=importlib.util.spec_from_file_location('payout',Path(__file__).with_name('compare-wave3-h50-history.py'))
P=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(P)

def read(path):
    with path.open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f,delimiter=';'))
    assert all(None not in r and r.get('END','END')=='END' for r in rows),path
    return rows

def run(old,new,out):
    old_signals=read(old/'simulation/signals.csv');new_signals=read(new/'simulation/signals.csv')
    assert old_signals==new_signals,'signal or indicator changed'
    a=read(old/'simulation/baskets.csv');b=read(new/'simulation/baskets.csv')
    assert [r['signal_id'] for r in a]==[r['signal_id'] for r in b]
    for before,after in zip(a,b):
        for field,value in before.items():
            if field in ['R','remaining','realized']:continue
            assert value==after[field],(before['signal_id'],field)
        expected=P.payout(float(before['R']),int(before['hit2_ms'])>=0)
        assert abs(float(after['R'])-expected)<1e-10
    old_events=read(old/'simulation/events.csv');new_events=read(new/'simulation/events.csv')
    assert len(old_events)==len(new_events)
    for before,after in zip(old_events,new_events):
        for field,value in before.items():
            if field in ['remaining','realized','R']:continue
            assert value==after[field],('event trigger changed',before['event_id'],field)
        if before['R']:
            assert abs(float(after['R'])-P.payout(float(before['R']),float(before['realized'])>0))<1e-10
    aa={r['signal_id']:r for r in read(old/'broker/actual_baskets.csv')}
    bb={r['signal_id']:r for r in read(new/'broker/actual_baskets.csv')}
    assert aa.keys()==bb.keys(),'actual admission differs; report separately instead of hiding missing trades'
    events=read(new/'broker/execution.csv');pairs=[]
    for ident,before in aa.items():
        after=bb[ident]
        for field in ['side','entry','initial_sl','risk_price','fill_ms','deadline_ms','exit_ms','exit_price','status','hit1_ms','hit2_ms','runner_ms']:
            assert before[field]==after[field],(ident,field,before[field],after[field])
        lot=float(after['initial_volume']);units=round(lot/.01)
        assert lot>=.02-1e-10 and units%2==0
        partials=[e for e in events if e['signal_id']==ident and e['event']=='REAL_PARTIAL']
        if int(after['hit2_ms'])>=0:
            assert len(partials)==1 and abs(float(partials[0]['volume'])-.5*lot)<1e-10
        else:assert not partials
        pairs.append(dict(signal_id=ident,side=after['side'],lot_H70=float(before['initial_volume']),lot_H50=lot,
                          price_R_H70=float(before['price_R']),price_R_H50=float(after['price_R']),
                          net_R_H70=float(before['net_R']),net_R_H50=float(after['net_R']),
                          net_money_H70=float(before['net_money']),net_money_H50=float(after['net_money']),exit_ms=int(after['exit_ms'])))
    def stats(rows,key):
        equity=peak=dd=0.
        for r in sorted(rows,key=lambda r:r['exit_ms']):equity+=r[key];peak=max(peak,equity);dd=max(dd,peak-equity)
        return dict(N=len(rows),total=equity,mean=equity/len(rows) if rows else None,drawdown=dd)
    result={'signals_exact':len(old_signals),'simulation_baskets_with_exact_h50_formula':len(a),'actual_same_entry_exit_paths':len(pairs),
            'by_side':{side:{key:stats([r for r in pairs if side=='ALL' or r['side']==side],key) for key in ['net_R_H70','net_R_H50','net_money_H70','net_money_H50']} for side in ['ALL','BUY','SELL']}}
    out.mkdir(parents=True,exist_ok=True)
    with (out/'paired-trades.csv').open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(pairs[0]),delimiter=';');w.writeheader();w.writerows(pairs)
    (out/'summary.json').write_text(json.dumps(result,indent=2),encoding='utf8')
    print(json.dumps(result,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--old',type=Path,required=True);p.add_argument('--new',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();run(a.old,a.new,a.out)
