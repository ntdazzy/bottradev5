"""Post-trade path measurements only; never imported by entry feature builder."""
from bisect import bisect_right
import numpy as np

THRESHOLDS=(.25,.5,.75,1.,1.5,2.)


def m1_bounds(signal,pos,bars,times):
    d=pos.direction;risk=pos.risk;j=int(signal['m1_entry_idx'])
    end=int(pos.exit_ms//1000);i=max(j,bisect_right(times,end)-1)
    full=bars[j:i];points=[]
    for t,o,h,l,c,spread in full:
        points.extend((h if d>0 else l+spread,l if d>0 else h+spread))
    t,o,h,l,c,spread=bars[i];opening=o if d>0 else o+spread
    points.append(opening)
    # Reconstruct the baseline's realized final quote for a single position.
    exit_price=pos.entry+d*risk*((pos.r-pos.realized)/pos.remaining)
    points.append(exit_price)
    movement=[d*(price-pos.entry)/risk for price in points]
    lower=max(0.,*movement);mae_lower=max(0.,*(-x for x in movement))
    at_open=pos.exit_ms==times[i]*1000
    upper=lower;mae_upper=mae_lower
    if not at_open:
        favored=h if d>0 else l+spread;adverse=l if d>0 else h+spread
        upper=max(lower,d*(favored-pos.entry)/risk)
        mae_upper=max(mae_lower,-d*(adverse-pos.entry)/risk)
    return dict(mfe_definite=lower,mfe_possible=upper,mae_definite=mae_lower,mae_possible=mae_upper,
        exit_minute_order_unknown=int(not at_open),exit_quote=exit_price)


def tick_path(pos,quotes):
    t=quotes['t'];start=int(np.searchsorted(t,pos.entry_ms,side='left'))
    left=int(np.searchsorted(t,pos.exit_ms,side='left'));right=int(np.searchsorted(t,pos.exit_ms,side='right'))
    prices=quotes['bid'] if pos.direction>0 else quotes['ask']
    end=left
    if pos.status in ('STOP','GAP_STOP','RUNNER_EXIT'):
        matches=np.flatnonzero(pos.direction*(prices[left:right]-pos.stop)<=0)
        if not len(matches):raise AssertionError('No matching tick stop in exit timestamp')
        end=left+int(matches[0])
    move=pos.direction*(prices[start:end+1]-pos.entry)/pos.risk
    mfe=max(0.,float(np.max(move)));mae=max(0.,float(-np.min(move)))
    # Cross-check exact path to the unchanged tick engine, including tied timestamps.
    assert abs(mfe-pos.mfe)<1e-8 and abs(mae-pos.mae)<1e-8,(mfe,pos.mfe,mae,pos.mae)
    return dict(mfe_definite=mfe,mfe_possible=mfe,mae_definite=mae,mae_possible=mae,
        exit_minute_order_unknown=0,exit_quote=float(prices[end]))


def outcome(signal,pos,bounds,model):
    pnl='WIN' if pos.r>1e-9 else 'LOSS' if pos.r< -1e-9 else 'ZERO'
    hit=pos.hit2_ms>=0;timeout=pos.status.startswith('TIMEOUT');initial_stop=not hit and pos.status in ('STOP','GAP_STOP')
    row=dict(signal_id=signal['signal_id'],side=signal['side'],year=signal['year'],entry_time=signal['entry_time'],
        model=model,R=pos.r,pnl_label=pnl,exit_type=pos.status,entry_ms=pos.entry_ms,exit_ms=pos.exit_ms,
        elapsed_hours=(pos.exit_ms-pos.entry_ms)/3600000,entry_price=pos.entry,initial_stop_price=pos.initial_stop,
        risk_price=pos.risk,hit2=int(hit),hit2_ms=pos.hit2_ms,initial_stop=int(initial_stop),
        partial_R=pos.realized,runner_R=pos.r-pos.realized if hit else 0.,
        nonpartial_stop_R=pos.r if initial_stop else 0.,nonpartial_timeout_R=pos.r if timeout and not hit else 0.,
        timeout_R=pos.r if timeout else 0.,runner_delta_from_2R=pos.r-2 if hit else '',
        runner_price_R=(pos.r-pos.realized)/.3 if hit else '',**bounds)
    assert abs(row['partial_R']+row['runner_R']+row['nonpartial_stop_R']+row['nonpartial_timeout_R']-pos.r)<1e-8
    for level in THRESHOLDS:
        key=str(level).replace('.','p')
        row['hit_'+key+'_definite']=int(bounds['mfe_definite']>=level-1e-10)
        row['hit_'+key+'_possible']=int(bounds['mfe_possible']>=level-1e-10)
    return row
