"""Actual partial prices at causal round-47 events; decisions and stop fills unchanged."""
from bisect import bisect_left
import numpy as np
import wave3_clean_engine as E

STRESSES={s.name:s for s in E.STRESSES}


def partial_events(row):
    events=[]
    if row['variant']=='P3' and int(row['hit1_ms'])>=0:
        events.append((1,int(row['hit1_ms']),.25))
    if int(row['hit2_ms'])>=0:
        events.append((2,int(row['hit2_ms']),.525 if row['variant']=='P3' else .7))
    return events


def tick_price(row,level,ms,quotes):
    d=1 if row['side']=='BUY' else -1
    left=int(np.searchsorted(quotes['t'],ms,side='left'))
    right=int(np.searchsorted(quotes['t'],ms,side='right'))
    q=quotes[left:right]
    stress=STRESSES[row['stress']]
    # Base uses the original Bid/Ask directly. Only the requested spread stress
    # widens quotes symmetrically, without replacing them by a midpoint fill.
    raw=q['bid'] if d>0 else q['ask']
    prices=raw-d*(q['ask']-q['bid'])*(stress.spread_factor-1)/2
    target=float(row['entry'])+d*level*float(row['risk_price'])
    hits=np.flatnonzero(d*(prices-target)>=-1e-10)
    if not len(hits):raise AssertionError(('NO_EXECUTABLE_PARTIAL_QUOTE',row['signal_id'],level,ms))
    return float(prices[hits[0]]),'REAL_BID_ASK' if stress.spread_factor==1 else 'STRESSED_BID_ASK'


def m1_price(row,level,ms,bars,times):
    d=1 if row['side']=='BUY' else -1
    if ms%60000==0:
        j=bisect_left(times,ms//1000)
        if j>=len(times) or times[j]!=ms//1000:raise AssertionError('Missing partial opening bar')
        b=bars[j];price=b[1] if d>0 else b[1]+b[5]
        target=float(row['entry'])+d*level*float(row['risk_price'])
        if d*(price-target)<-1e-8:raise AssertionError('Opening quote does not reach partial target')
        return price,'M1_OPEN_APPROX_SPREAD'
    if ms%60000!=59999:raise AssertionError('Unknown M1 event timestamp')
    return float(row['entry'])+d*level*float(row['risk_price']),'M1_INTRAMINUTE_APPROX'


def reprice(row,price_at_event):
    out=dict(row);out['fill_model']='ACTUAL_QUOTE_PARTIALS' if row['model']=='REAL_TICK' else 'M1_OPEN_GAP_PARTIALS'
    out['legacy_R']=row['R'];out['partial_fill_delta_R']='';events=[]
    for level in (1,2):out[f'fill{level}_price']='';out[f'fill{level}_kind']=''
    if row['R']=='':return out,events
    d=1 if row['side']=='BUY' else -1;risk=float(row['risk_price']);entry=float(row['entry'])
    stress=STRESSES[row['stress']];delta=0.
    for level,ms,fraction in partial_events(row):
        assert int(row['entry_ms'])<=ms<=int(row['exit_ms'])
        price,kind=price_at_event(level,ms)
        target=entry+d*level*risk
        old=float(row[f'partial{level}_R'])
        new=fraction*(d*(price-entry)/risk-stress.exit_r)
        change=new-old;delta+=change
        out[f'partial{level}_R']=new;out[f'fill{level}_price']=price;out[f'fill{level}_kind']=kind
        events.append(dict(signal_id=row['signal_id'],variant=row['variant'],model=row['model'],stress=row['stress'],
            side=row['side'],selected=row['selected'],level=level,time_ms=ms,target=target,fill_price=price,
            fill_kind=kind,fraction=fraction,partial_R_before=old,partial_R_after=new,delta_R=change))
    out['R']=float(row['R'])+delta;out['partial_fill_delta_R']=delta
    out['timeout_R']=out['R'] if row['status'].startswith('TIMEOUT') else 0.
    # Final stop/timeout leg is already at its actual executable quote. It must
    # not be repriced or charged again when earlier realized partials change.
    assert abs(out['R']-float(out['partial1_R'])-float(out['partial2_R'])-float(row['final_leg_R']))<1e-8
    return out,events
