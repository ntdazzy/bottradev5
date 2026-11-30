#!/usr/bin/env python3
"""Frozen V2 signal formulas. Independent of all legacy outcome modules."""
from __future__ import annotations
import csv, os, calendar, hashlib, math
from pathlib import Path
from datetime import datetime
from bisect import bisect_left
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
BASE=Path(os.environ['APPDATA'])/'MetaQuotes'/'Terminal'/'Common'/'Files'/'BotVang'
F1=BASE/'bars_XAUUSDm_M1_20230102.csv'
F2=BASE/'bars_XAUUSDm_M1_20260105.csv'
OUTD=ROOT/'local'/'wave3-v2'
LOCK=OUTD/'definition_lock.txt'; LOCK_SHA='f9404750047241d72b6a8858292db120e50c7c59fe1033e1e82e463aa9d17f5f'
FMT='%Y.%m.%d %H:%M:%S'

def pt(s): return calendar.timegm(datetime.strptime(s,FMT).timetuple())
def ft(t): return datetime.utcfromtimestamp(int(t)).strftime(FMT)

def check_lock():
    h=hashlib.sha256(LOCK.read_bytes()).hexdigest()
    if h!=LOCK_SHA: raise SystemExit(f'LOCK CHANGED {h}')

def load_m1():
    d={}
    for p in (F1,F2):
        with open(p,encoding='utf-8-sig',newline='') as f:
            for r in csv.DictReader(f,delimiter=';'):
                d[pt(r['time'])]=(float(r['open']),float(r['high']),float(r['low']),float(r['close']),float(r.get('spread_price') or 0.0))
    return [(t,*d[t]) for t in sorted(d)]

def resample(a,sec):
    out=[]; cur=None; b=[]; si=0
    for idx,row in enumerate(a):
        k=(row[0]//sec)*sec
        if cur is None: cur=k; si=idx
        if k!=cur:
            out.append((cur,b[0][1],max(x[2] for x in b),min(x[3] for x in b),b[-1][4],b[-1][5],si,idx-1))
            cur=k; b=[]; si=idx
        b.append(row)
    if b: out.append((cur,b[0][1],max(x[2] for x in b),min(x[3] for x in b),b[-1][4],b[-1][5],si,len(a)-1))
    return out

def indicators(b):
    h=np.array([x[2] for x in b]); l=np.array([x[3] for x in b]); c=np.array([x[4] for x in b]); n=len(b)
    tr=np.empty(n); tr[0]=h[0]-l[0]
    tr[1:]=np.maximum(h[1:]-l[1:],np.maximum(np.abs(h[1:]-c[:-1]),np.abs(l[1:]-c[:-1])))
    atr=np.full(n,np.nan); avg=0.0
    for i,x in enumerate(tr):
        avg=(avg*i+x)/(i+1) if i<14 else (avg*13+x)/14
        atr[i]=avg
    def ema(period):
        out=np.empty(n); out[0]=c[0]; a=2/(period+1)
        for i in range(1,n): out[i]=a*c[i]+(1-a)*out[i-1]
        return out
    e20,e50=ema(20),ema(50)
    rsi=np.full(n,np.nan); gains=np.maximum(np.diff(c),0); losses=np.maximum(-np.diff(c),0)
    if n>14:
        ag=float(gains[:14].mean()); al=float(losses[:14].mean()); rsi[14]=100 if al==0 else 100-100/(1+ag/al)
        for i in range(15,n):
            ag=(ag*13+gains[i-1])/14; al=(al*13+losses[i-1])/14
            rsi[i]=100 if al==0 else 100-100/(1+ag/al)
    return h,l,c,atr,e20,e50,rsi

def bb20(c):
    n=len(c); mid=np.full(n,np.nan); sd=np.full(n,np.nan)
    s=np.concatenate(([0.0],np.cumsum(c))); s2=np.concatenate(([0.0],np.cumsum(c*c)))
    for i in range(19,n):
        sm=s[i+1]-s[i-19]; sm2=s2[i+1]-s2[i-19]; m=sm/20
        v=max(0.0,sm2/20-m*m); mid[i]=m; sd[i]=math.sqrt(v)
    return mid,mid+2*sd,mid-2*sd

def pivot_flags(b,n=3):
    N=len(b); ph=np.zeros(N,bool); pl=np.zeros(N,bool)
    h=np.array([x[2] for x in b]); l=np.array([x[3] for x in b])
    for i in range(n,N-n):
        ph[i]=all(h[i]>=h[i-k] for k in range(1,n+1)) and all(h[i]>h[i+k] for k in range(1,n+1))
        pl[i]=all(l[i]<=l[i-k] for k in range(1,n+1)) and all(l[i]<l[i+k] for k in range(1,n+1))
    return ph,pl

def both_order(bar,m1):
    s,e=bar[6],bar[7]; sub=m1[s:e+1]
    H=bar[2]; L=bar[3]
    ih=next((i for i,x in enumerate(sub) if x[2]>=H),None)
    il=next((i for i,x in enumerate(sub) if x[3]<=L),None)
    if ih is None or il is None or ih==il: return None
    return ('H','L') if ih<il else ('L','H')

def events_m5(m5,m1):
    ph,pl=pivot_flags(m5,3); ev=[]; ambiguous=0
    for i in range(3,len(m5)-3):
        known=m5[i+3][0]+300
        if ph[i] and pl[i]:
            order=both_order(m5[i],m1)
            if order is None: ambiguous+=1; continue
            for rank,side in enumerate(order): ev.append((known,rank,i,side,m5[i][2] if side=='H' else m5[i][3]))
        elif ph[i]: ev.append((known,0,i,'H',m5[i][2]))
        elif pl[i]: ev.append((known,0,i,'L',m5[i][3]))
    return sorted(ev),ambiguous

def mono_count(vals,up):
    if not vals: return 0
    k=1
    for i in range(len(vals)-1,0,-1):
        ok=vals[i][4]>vals[i-1][4] if up else vals[i][4]<vals[i-1][4]
        if not ok: break
        k+=1
    return k

def build_signals(m1,m5):
    h,l,c,atr,e20,e50,rsi=indicators(m5); mid,bbU,bbL=bb20(c)
    ev,amb=events_m5(m5,m1); mt=[x[0] for x in m1]; view=[]; hs=[]; ls=[]; out=[]
    for known,rank,pidx,side,price in ev:
        x=(known,rank,pidx,side,price); accepted=False
        if not view or view[-1][3]!=side:
            view.append(x); (hs if side=='H' else ls).append(x); accepted=True
        else:
            better=(side=='H' and price>=view[-1][4]) or (side=='L' and price<=view[-1][4])
            if better:
                view[-1]=x; arr=hs if side=='H' else ls; arr[-1]=x; accepted=True
        if not accepted: continue
        isbuy=(side=='L'); same=ls if isbuy else hs; opp=hs if isbuy else ls
        sc=mono_count(same,True if isbuy else False)
        if sc<2: continue
        oc=mono_count(opp,True if isbuy else False)
        ci=pidx+3
        if ci>=len(m5) or not np.isfinite(rsi[ci]) or not np.isfinite(bbU[ci]): continue
        j=bisect_left(mt,known)
        if j>=len(m1): continue
        direction='BUY' if isbuy else 'SELL'; spr=m1[j][5]
        entry=m1[j][1]+spr if isbuy else m1[j][1]
        ref=same[-2][4]; stop=ref-0.10*atr[ci] if isbuy else ref+0.10*atr[ci]
        risk=entry-stop if isbuy else stop-entry
        if risk<=max(1e-9,spr*0.25): continue
        old_opp=opp[-1][4] if opp else float('nan')
        pct=(c[ci]-bbL[ci])/max(bbU[ci]-bbL[ci],1e-9)
        dpct=pct if isbuy else 1-pct
        stretch=(c[ci]-e20[ci])/atr[ci] if isbuy else (e20[ci]-c[ci])/atr[ci]
        align=(c[ci]>e20[ci]>e50[ci]) if isbuy else (c[ci]<e20[ci]<e50[ci])
        rr={
            'signal_id':f"{direction}|{ft(m5[pidx][0])}|{ft(known)}",'known_time':ft(known),'entry_time':ft(m1[j][0]),
            'year':str(datetime.utcfromtimestamp(known).year),'side':direction,'pivot_time':ft(m5[pidx][0]),
            'wave_count':sc,'opp_wave_count':oc,'family_A':1,'family_B':int(oc>=2),
            'entry':entry,'stop':stop,'risk_price':risk,'spread':spr,'atr14':atr[ci],
            'last_pivot':price,'prev_same_pivot':ref,'prior_opposite':old_opp,
            'rsi_dir':rsi[ci] if isbuy else 100-rsi[ci],'ema_aligned':int(align),'ema_stretch_atr':stretch,
            'bb_pos_dir':dpct,'bb_width_atr':(bbU[ci]-bbL[ci])/max(atr[ci],1e-9),
            'm5_confirm_time':ft(m5[ci][0]+300),'m1_entry_idx':j,'entry_gap_sec':m1[j][0]-known,
            'm5_pivot_idx':pidx,'m5_confirm_idx':ci,
        }
        out.append(rr)
    return out,amb

def m4(r):
    return (float(r['rsi_dir']) >= 65 and int(r['ema_aligned']) == 1
            and float(r['bb_pos_dir']) >= .80 and float(r['bb_width_atr']) >= 4.50)


def trail_events(m5, m1):
    from wave3_clean_engine import Pivot
    raw, _ = events_m5(m5, m1)
    atr = indicators(m5)[3]
    view, out = [], []
    for known, rank, pidx, side, price in raw:
        x = (known, rank, pidx, side, price)
        accepted = False
        if not view or view[-1][3] != side:
            view.append(x)
            accepted = True
        elif ((side == 'H' and price >= view[-1][4])
              or (side == 'L' and price <= view[-1][4])):
            view[-1] = x
            accepted = True
        if accepted:
            out.append(Pivot(known, m5[pidx][0], side, price, .10 * float(atr[pidx+3])))
    return out


def indicator_state(m5):
    h, l, c, atr, e20, e50, rsi = indicators(m5)
    mid, upper, lower = bb20(c)
    return np.column_stack((h, l, c, atr, e20, e50, rsi, mid, upper, lower))
