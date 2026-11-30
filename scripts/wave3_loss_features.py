"""Entry-time measurements only. This module never reads trade outcomes."""
import calendar
import csv
from bisect import bisect_left,bisect_right
from datetime import datetime,timezone
import numpy as np
import wave3_clean_signals as S
from wave3_entry_timing import Structure

TF={'M15':900,'M30':1800,'H1':3600,'H4':14400}


def sunday(year,month,n):
    days=[week[calendar.SUNDAY] for week in calendar.monthcalendar(year,month) if week[calendar.SUNDAY]]
    return days[n] if n>=0 else days[-1]


def session(epoch):
    dt=datetime.fromtimestamp(int(epoch),timezone.utc);y=dt.year
    stamp=lambda m,d,h:calendar.timegm(datetime(y,m,d,h).timetuple())
    uk=stamp(3,sunday(y,3,-1),1)<=epoch<stamp(10,sunday(y,10,-1),1)
    us=stamp(3,sunday(y,3,1),7)<=epoch<stamp(11,sunday(y,11,0),6)
    hour=dt.hour+dt.minute/60+dt.second/3600
    london=(hour+int(uk))%24;ny=(hour+(-4 if us else -5))%24
    lo=8<=london<17;no=8<=ny<17;roll=17<=ny<19
    label='ROLLOVER' if roll else 'OVERLAP' if lo and no else 'LONDON' if lo else 'NEW_YORK' if no else 'ASIA' if hour<8 else 'OTHER'
    return dict(hour_utc=dt.hour,session=label,london_active=int(lo),new_york_active=int(no),
                london_utc_offset=int(uk),new_york_utc_offset=-4 if us else -5)


def load_volumes(times):
    values={}
    for path in (S.F1,S.F2):
        with open(path,encoding='utf-8-sig',newline='') as f:
            for row in csv.DictReader(f,delimiter=';'):
                value=row.get('tick_volume','')
                values[S.pt(row['time'])]=float(value) if value else np.nan
    return np.array([values.get(t,np.nan) for t in times],float)


def volume_m5(m5,volumes):
    sums=np.concatenate(([0.],np.cumsum(np.nan_to_num(volumes))))
    missing=np.concatenate(([0],np.cumsum(~np.isfinite(volumes))))
    return np.array([sums[b[7]+1]-sums[b[6]] if missing[b[7]+1]==missing[b[6]] else np.nan for b in m5])


def snapshots(m1,m5,needed):
    state=Structure();out={}
    events,_=S.events_m5(m5,m1)
    for ev in events:
        known,rank,idx,side,price=ev
        if not state.accept(ev):continue
        direction='BUY' if side=='L' else 'SELL'
        ident=f'{direction}|{S.ft(m5[idx][0])}|{S.ft(known)}'
        if ident not in needed:continue
        same,opp=(state.lows,state.highs) if side=='L' else (state.highs,state.lows)
        if len(same)<2 or len(opp)<2:raise AssertionError(('Missing frozen structure',ident))
        out[ident]=(same[-2],same[-1],opp[-2],opp[-1])
    return out


def flag_at(b,idx,k):
    if idx<3:return False,False
    high,low=b[idx][2:4]
    return (all(high>=b[idx-j][2] for j in (1,2,3)) and all(high>b[idx+j][2] for j in (1,2,3)),
            all(low<=b[idx-j][3] for j in (1,2,3)) and all(low<b[idx+j][3] for j in (1,2,3)))


class Obstacles:
    """Confirmed horizontal levels; advancement consumes closed bars only."""
    def __init__(self,m1,seconds):
        self.bars=S.resample(m1,seconds);self.seconds=seconds;self.index=0
        self.atr=S.indicators(self.bars)[3];self.res=[];self.sup=[]

    def advance(self,cut):
        b=self.bars
        while self.index<len(b) and b[self.index][0]+self.seconds<=cut:
            k=self.index;bar=b[k];known=bar[0]+self.seconds
            for side,levels in (('H',self.res),('L',self.sup)):
                active=[]
                for x in levels:
                    if (bar[4]>x['level'] if side=='H' else bar[4]<x['level']):continue
                    touch=bar[3]<=x['level']<=bar[2]
                    if touch and not x['touching']:x['touches']+=1
                    if touch:x['last_touch_known']=known
                    x['touching']=touch;active.append(x)
                if side=='H':self.res=active
                else:self.sup=active
            idx=k-3
            if idx>=3:
                ph,pl=flag_at(b,idx,k)
                for side,exists in (('H',ph),('L',pl)):
                    if exists:
                        level=b[idx][2] if side=='H' else b[idx][3]
                        (self.res if side=='H' else self.sup).append(dict(level=level,known=known,formed=b[idx][0],
                            touches=0,touching=False,last_touch_known=0,atr=float(self.atr[k])))
            self.index+=1

    def measure(self,cut,side,entry,risk,atr):
        self.advance(cut);buy=side=='BUY'
        levels=[x for x in (self.res if buy else self.sup) if x['level']>entry] if buy else [x for x in self.sup if x['level']<entry]
        known=self.bars[self.index-1][0]+self.seconds if self.index else 0
        if not levels:
            return dict(state='NONE',type='NONE',level='',distance_price='',distance_ATR='',distance_R='',distance_native_ATR='',
                confirmed_age_hours='',formed_age_hours='',touches='',level_known=0,last_touch_known=0,series_known=known,closed_bars=self.index)
        x=min(levels,key=lambda x:abs(x['level']-entry));distance=abs(x['level']-entry)
        return dict(state='PRESENT',type='CONFIRMED_PIVOT_HIGH' if buy else 'CONFIRMED_PIVOT_LOW',level=x['level'],
            distance_price=distance,distance_ATR=distance/atr,distance_R=distance/risk,
            distance_native_ATR=distance/x['atr'],confirmed_age_hours=(cut-x['known'])/3600,
            formed_age_hours=(cut-x['formed'])/3600,touches=x['touches'],level_known=x['known'],
            last_touch_known=x['last_touch_known'],series_known=known,closed_bars=self.index)


def build(m1,m5,volumes,specs):
    times=[b[0] for b in m5];h,l,c,atr,e20,e50,rsi=S.indicators(m5);_,bbhi,bblo=S.bb20(c)
    atrpct=100*atr/c;vol=volume_m5(m5,volumes)
    anchors=snapshots(m1,m5,{s['signal_id'] for s in specs})
    obstacles={name:Obstacles(m1,seconds) for name,seconds in TF.items()}
    out=[]
    for s in sorted(specs,key=lambda x:(x['entry_epoch'],x['signal_id'])):
        T=int(s['entry_epoch']);ci=bisect_right(times,T-300)-1
        if ci<19 or s['signal_id'] not in anchors:raise AssertionError(('Missing known feature history',s['signal_id']))
        old_same,new_same,old_opp,new_opp=anchors[s['signal_id']]
        assert max(x[0] for x in (old_same,new_same,old_opp,new_opp))<=T
        d=1 if s['side']=='BUY' else -1;entry=float(s['feature_entry_price']);stop=float(s['stop']);risk=d*(entry-stop)
        if risk<=0:raise AssertionError(('Nonpositive causal quote risk',s['signal_id']))
        extension=d*(new_opp[4]-old_opp[4]);depth=d*(new_opp[4]-new_same[4]);impulse=d*(new_opp[4]-old_same[4])
        bars_pull=new_same[2]-new_opp[2];seconds_pull=times[new_same[2]]-times[new_opp[2]]
        bounce=d*(entry-new_same[4])
        hist=atrpct[max(0,ci-2000):ci]
        rank=float(np.mean(hist<=atrpct[ci])) if len(hist)>=200 else ''
        f=dict(signal_id=s['signal_id'],side=s['side'],year=S.ft(T)[:4],entry_time=S.ft(T),entry_epoch=T,
            quote_model=s['quote_model'],feature_entry_price=entry,stop=stop,risk_price=risk,risk_ATR=risk/atr[ci],
            feature_known_time=T,indicator_known_time=times[ci]+300,structure_known_time=max(x[0] for x in anchors[s['signal_id']]),
            same_old=old_same[4],same_new=new_same[4],opp_old=old_opp[4],opp_new=new_opp[4],
            same_old_time=S.ft(times[old_same[2]]),same_new_time=S.ft(times[new_same[2]]),opp_old_time=S.ft(times[old_opp[2]]),opp_new_time=S.ft(times[new_opp[2]]),
            ATR=float(atr[ci]),ATR_pct=float(atrpct[ci]),ATR_rank=rank,BB_width=float(bbhi[ci]-bblo[ci]),
            BB_width_pct=float(100*(bbhi[ci]-bblo[ci])/c[ci]),BB_width_ATR=float((bbhi[ci]-bblo[ci])/atr[ci]),
            RSI_directional=float(rsi[ci] if d>0 else 100-rsi[ci]),EMA20=float(e20[ci]),EMA50=float(e50[ci]),
            break_extension_price=extension,break_extension_ATR=extension/atr[ci],break_extension_R=extension/risk,
            pullback_price=depth,pullback_ATR=depth/atr[ci],pullback_R=depth/risk,
            pullback_extension_fraction=depth/extension if extension>0 else '',pullback_impulse_fraction=depth/impulse if impulse>0 else '',
            pullback_seconds=seconds_pull,pullback_bars=bars_pull,pullback_slope_price=depth/bars_pull if bars_pull>0 else '',
            pullback_slope_ATR=depth/(bars_pull*atr[ci]) if bars_pull>0 else '',
            pullback_state='NORMAL' if depth>0 and bars_pull>0 else 'NON_POSITIVE_DEPTH_OR_DURATION',
            entry_bounce_price=bounce,entry_bounce_ATR=bounce/atr[ci],entry_bounce_R=bounce/risk,
            entry_bounce_pullback_fraction=bounce/depth if depth>0 else '',entry_beyond_opposite=int(d*(entry-new_opp[4])>0),
            entry_gap_sec=T-int(s['signal_known_epoch']),**session(T))
        start=max(old_same[2]+1,bisect_left(times,old_opp[0]-300))
        candidates=[i for i in range(start,new_opp[2]+1) if times[i]+300<=T and times[i]+300>=old_opp[0]
                    and (h[i]>old_opp[4] if d>0 else l[i]<old_opp[4])]
        for key in ('break_time','break_known_time','break_bars','break_seconds','break_body_price','break_body_ATR',
                    'break_body_ratio','break_forward_wick_ratio','break_back_wick_ratio','break_close_penetration_ATR',
                    'break_closed_outside','break_tick_volume','break_tick_volume_ratio'):
            f[key]=''
        f['break_state']='MISSING_BREAKOUT';f['volume_state']='MISSING'
        if candidates:
            k=candidates[0];bar=m5[k];span=h[k]-l[k];body=d*(bar[4]-bar[1])
            forward=h[k]-max(bar[1],bar[4]) if d>0 else min(bar[1],bar[4])-l[k]
            back=min(bar[1],bar[4])-l[k] if d>0 else h[k]-max(bar[1],bar[4])
            before=vol[k-20:k] if k>=20 else np.array([])
            vr=float(vol[k]/np.mean(before)) if len(before)==20 and np.isfinite(before).all() and np.mean(before)>0 and np.isfinite(vol[k]) else ''
            f.update(break_state='OBSERVED',break_time=S.ft(times[k]),break_known_time=times[k]+300,
                break_bars=k-old_same[2],break_seconds=times[k]-times[old_same[2]],break_body_price=body,break_body_ATR=body/atr[ci],
                break_body_ratio=abs(body)/span if span>0 else '',break_forward_wick_ratio=forward/span if span>0 else '',
                break_back_wick_ratio=back/span if span>0 else '',break_close_penetration_ATR=d*(bar[4]-old_opp[4])/atr[ci],
                break_closed_outside=int(d*(bar[4]-old_opp[4])>0),break_tick_volume=float(vol[k]) if np.isfinite(vol[k]) else '',
                break_tick_volume_ratio=vr,volume_state='PRESENT' if vr!='' else 'MISSING')
        nearest=[]
        for name,obstacle in obstacles.items():
            data=obstacle.measure(T,s['side'],entry,risk,float(atr[ci]))
            for key,value in data.items():f[name+'_'+key]=value
            if data['state']=='PRESENT':nearest.append((data['distance_R'],name,data))
        if nearest:
            _,name,data=min(nearest,key=lambda x:(x[0],x[1]))
            f.update(nearest_tf=name,nearest_R=data['distance_R'],nearest_ATR=data['distance_ATR'],nearest_price=data['distance_price'],
                nearest_touches=data['touches'],nearest_age_hours=data['confirmed_age_hours'])
        else:f.update(nearest_tf='NONE',nearest_R='',nearest_ATR='',nearest_price='',nearest_touches='',nearest_age_hours='')
        assert f['indicator_known_time']<=T and all(f[name+'_series_known']<=T and f[name+'_level_known']<=T and f[name+'_last_touch_known']<=T for name in TF)
        out.append(f)
    return out
