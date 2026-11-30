"""Round 49 entry-known BUY breakout measurements, matching round 46 exactly."""
from bisect import bisect_left,bisect_right
import math
import numpy as np
import wave3_clean_signals as S
import wave3_loss_features as OLD

EDGES=(.50,.75,1.25,1.50)
BINS=('V0','V1','V2','V3','V4','MISSING')
SHAPES=('break_body_ratio','break_body_ATR','break_forward_wick_ratio','break_back_wick_ratio',
        'break_close_penetration_ATR','break_closed_outside','break_extension_ATR','break_bars','break_seconds')


def label(value):
    return 'MISSING' if value=='' or not math.isfinite(value) else 'V'+str(bisect_right(EDGES,value))


def volume_ratio(vol,k):
    before=vol[k-20:k] if k>=20 else np.array([])
    mean=float(np.mean(before)) if len(before)==20 and np.isfinite(before).all() else None
    reason=''
    if len(before)!=20:reason='FEWER_THAN_20_REFERENCE_BARS'
    elif not np.isfinite(before).all():reason='MISSING_REFERENCE_VOLUME'
    elif mean<=0:reason='NONPOSITIVE_REFERENCE_MEAN'
    elif not np.isfinite(vol[k]):reason='MISSING_BREAKOUT_VOLUME'
    ratio=float(vol[k]/mean) if not reason else ''
    return dict(break_tick_volume=float(vol[k]) if np.isfinite(vol[k]) else '',
        reference_count=len(before),reference_mean=mean if mean is not None else '',
        break_tick_volume_ratio=ratio,bin=label(ratio),missing_reason=reason,
        volume_state='PRESENT' if ratio!='' else 'MISSING')


def breakout_index(m5,times,old_same,old_opp,new_opp,T):
    start=max(old_same[2]+1,bisect_left(times,old_opp[0]-300))
    return next((i for i in range(start,new_opp[2]+1)
        if times[i]+300<=T and times[i]+300>=old_opp[0] and m5[i][2]>old_opp[4]),None)


def from_anchors(s,m5,vol,atr,anchors):
    if s['side']!='BUY':raise ValueError('Round 49 is BUY only')
    times=[b[0] for b in m5];T=int(s['entry_epoch']);ci=bisect_right(times,T-300)-1
    l1,l2,h1,h2=anchors;known=max(x[0] for x in anchors)
    assert known<=S.pt(s['known_time'])<=T and ci>=19,'Unknown pivot or insufficient closed ATR history'
    extension=h2[4]-h1[4]
    row=dict(signal_id=s['signal_id'],side='BUY',year=s['year'],entry_time=s['entry_time'],entry_epoch=T,
        feature_known_time=max(known,times[ci]+300),structure_known_time=known,indicator_known_time=times[ci]+300,
        L1=l1[4],L2=l2[4],H1=h1[4],H2=h2[4],H1_known=h1[0],H2_known=h2[0],L2_known=l2[0],
        ATR=float(atr[ci]),break_extension_ATR=extension/atr[ci],break_index='',
        break_time='',break_known_time='',break_bars='',break_seconds='',break_body_price='',break_body_ATR='',
        break_body_ratio='',break_forward_wick_ratio='',break_back_wick_ratio='',break_close_penetration_ATR='',
        break_closed_outside='',break_tick_volume='',reference_count=0,reference_mean='',
        reference_first_open='',reference_last_close='',break_tick_volume_ratio='',bin='MISSING',
        break_state='MISSING_BREAKOUT',volume_state='MISSING',missing_reason='MISSING_BREAKOUT')
    k=breakout_index(m5,times,l1,h1,h2,T)
    if k is None:return row
    bar=m5[k];span=bar[2]-bar[3];body=bar[4]-bar[1]
    forward=bar[2]-max(bar[1],bar[4]);back=min(bar[1],bar[4])-bar[3]
    row.update(break_state='OBSERVED',break_index=k,break_time=S.ft(times[k]),break_known_time=times[k]+300,
        break_bars=k-l1[2],break_seconds=times[k]-times[l1[2]],break_body_price=body,break_body_ATR=body/atr[ci],
        break_body_ratio=abs(body)/span if span>0 else '',break_forward_wick_ratio=forward/span if span>0 else '',
        break_back_wick_ratio=back/span if span>0 else '',break_close_penetration_ATR=(bar[4]-h1[4])/atr[ci],
        break_closed_outside=int(bar[4]>h1[4]),**volume_ratio(vol,k))
    if k>=20:
        row['reference_first_open']=times[k-20];row['reference_last_close']=times[k-1]+300
        assert row['reference_last_close']<=times[k]
    row['feature_known_time']=max(row['feature_known_time'],times[k]+300)
    assert row['break_known_time']<=T and row['feature_known_time']<=T
    return row


def build(m1,m5,volumes,signals):
    anchors=OLD.snapshots(m1,m5,{s['signal_id'] for s in signals})
    vol=OLD.volume_m5(m5,volumes);atr=S.indicators(m5)[3]
    return [from_anchors(s,m5,vol,atr,anchors[s['signal_id']]) for s in signals]
