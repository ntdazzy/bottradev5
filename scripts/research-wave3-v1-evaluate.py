#!/usr/bin/env python3
from __future__ import annotations
import csv, hashlib, importlib.util, math
from pathlib import Path
from bisect import bisect_left
import numpy as np
ROOT=Path(__file__).resolve().parents[1]; D=ROOT/'local'/'wave3-v1'
LOCK=D/'definition_lock.txt'; SHA='18af15a3364e63961279186b6f764b2bbef91401236a0e038a8b285caa2e5743'
SIG=D/'signals_features.csv'; OUT=D/'trades.csv'; SUMMARY=D/'summary.txt'
spec=importlib.util.spec_from_file_location('w3sig',ROOT/'scripts'/'research-wave3-v1-signals.py')
S=importlib.util.module_from_spec(spec); spec.loader.exec_module(S)
CONFIGS={
 'D0':([0.0],[1.0]),
 'D2':([0.0,1/3,2/3],[0.50,0.30,0.20]),
 'D3':([0.0,0.25,0.50,0.75],[0.40,0.25,0.20,0.15]),
}
TARGETS=(1.0,2.0,3.0); HORIZON=24*60

def check():
    if hashlib.sha256(LOCK.read_bytes()).hexdigest()!=SHA: raise SystemExit('LOCK CHANGED')
def read(path):
    with open(path,encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f,delimiter=';'))

def legs_for(r,cfg):
    entry=float(r['entry']); stop=float(r['stop']); side=r['side']; fr,al=CONFIGS[cfg]
    levels=[entry-f*(entry-stop) if side=='BUY' else entry+f*(stop-entry) for f in fr]
    qty=[a/max(abs(lv-stop),1e-12) for lv,a in zip(levels,al)]
    return levels,al,qty

def pnl_at(side,levels,qty,filled,px):
    if side=='BUY': return sum(q*(px-lv) for lv,q,f in zip(levels,qty,filled) if f)
    return sum(q*(lv-px) for lv,q,f in zip(levels,qty,filled) if f)

def target_price(side,levels,qty,filled,active_risk,mult):
    q=sum(x for x,f in zip(qty,filled) if f); base=sum(x*lv for lv,x,f in zip(levels,qty,filled) if f)
    want=mult*active_risk
    return (base+want)/q if side=='BUY' else (base-want)/q

def simulate_fixed(r,m1,cfg,mult):
    levels,alloc,qty=legs_for(r,cfg); filled=[True]+[False]*(len(levels)-1); active=alloc[0]
    side=r['side']; stop=float(r['stop']); j=int(r['m1_entry_idx']); end=min(len(m1)-1,j+HORIZON-1)
    mfe=-1e99; mae=1e99; exit_kind='TIME'; exit_R=None; exit_i=end
    for i in range(j,end+1):
        t,o,h,l,c,spr=m1[i]
        # adverse pending orders first: conservative when multiple events share the same M1 bar
        for k in range(1,len(levels)):
            if filled[k]: continue
            touch=(l+spr<=levels[k]) if side=='BUY' else (h>=levels[k])
            if touch: filled[k]=True; active+=alloc[k]
        stop_hit=(l<=stop) if side=='BUY' else (h+spr>=stop)
        fav_px=h if side=='BUY' else l+spr; adv_px=l if side=='BUY' else h+spr
        mfe=max(mfe,pnl_at(side,levels,qty,filled,fav_px)); mae=min(mae,pnl_at(side,levels,qty,filled,adv_px))
        if stop_hit:
            exit_kind='SL'; exit_R=pnl_at(side,levels,qty,filled,stop); exit_i=i; break
        tp=target_price(side,levels,qty,filled,active,mult)
        hit=(h>=tp) if side=='BUY' else (l+spr<=tp)
        if hit:
            exit_kind=f'TP{mult:g}'; exit_R=pnl_at(side,levels,qty,filled,tp); exit_i=i; break
    if exit_R is None:
        px=m1[end][4] if side=='BUY' else m1[end][4]+m1[end][5]
        exit_R=pnl_at(side,levels,qty,filled,px)
    return {'R':exit_R,'exit':exit_kind,'fills':sum(filled),'active_risk':active,'mfe':mfe,'mae':mae,'minutes':exit_i-j+1}

def build_trail_events(m5,m1):
    raw,_=S.events_m5(m5,m1); _,_,_,atr,_,_,_=S.indicators(m5)
    view=[]; ev=[]
    for known,rank,pidx,side,price in raw:
        x=(known,rank,pidx,side,price); accepted=False
        if not view or view[-1][3]!=side: view.append(x); accepted=True
        else:
            better=(side=='H' and price>=view[-1][4]) or (side=='L' and price<=view[-1][4])
            if better: view[-1]=x; accepted=True
        if accepted and pidx+3<len(atr): ev.append((known,side,price,0.10*float(atr[pidx+3])))
    return ev

def simulate_runner(r,m1,cfg,trail,trail_times):
    levels,alloc,qty=legs_for(r,cfg); filled=[True]+[False]*(len(levels)-1); canceled=[False]*len(levels)
    side=r['side']; stop=float(r['stop']); j=int(r['m1_entry_idx']); end=min(len(m1)-1,j+HORIZON-1)
    known=S.pt(r['known_time']); ep=bisect_left(trail_times,known+1); mfe=-1e99; mae=1e99; exit_R=None; exit_kind='TIME'; exit_i=end
    for i in range(j,end+1):
        t,o,h,l,c,spr=m1[i]
        while ep<len(trail) and trail[ep][0]<=t:
            _,ps,pv,buf=trail[ep]; ep+=1
            if side=='BUY' and ps=='L': stop=max(stop,pv-buf)
            elif side=='SELL' and ps=='H': stop=min(stop,pv+buf)
        for k in range(1,len(levels)):
            if filled[k] or canceled[k]: continue
            if (side=='BUY' and levels[k]<=stop) or (side=='SELL' and levels[k]>=stop): canceled[k]=True; continue
            touch=(l+spr<=levels[k]) if side=='BUY' else (h>=levels[k])
            if touch: filled[k]=True
        # if a newly tightened stop is already behind market, close at market open rather than granting stop price
        if (side=='BUY' and o<=stop) or (side=='SELL' and o+spr>=stop):
            px=o if side=='BUY' else o+spr; exit_R=pnl_at(side,levels,qty,filled,px); exit_kind='TRAIL_MARKET'; exit_i=i; break
        fav_px=h if side=='BUY' else l+spr; adv_px=l if side=='BUY' else h+spr
        mfe=max(mfe,pnl_at(side,levels,qty,filled,fav_px)); mae=min(mae,pnl_at(side,levels,qty,filled,adv_px))
        hit=(l<=stop) if side=='BUY' else (h+spr>=stop)
        if hit: exit_R=pnl_at(side,levels,qty,filled,stop); exit_kind='TRAIL_SL'; exit_i=i; break
    if exit_R is None:
        px=m1[end][4] if side=='BUY' else m1[end][4]+m1[end][5]; exit_R=pnl_at(side,levels,qty,filled,px)
    return {'R':exit_R,'exit':exit_kind,'fills':sum(filled),'active_risk':sum(a for a,f in zip(alloc,filled) if f),'mfe':mfe,'mae':mae,'minutes':exit_i-j+1}

def main():
    check(); sig=read(SIG); m1=S.load_m1(); m5=S.resample(m1,300); trail=build_trail_events(m5,m1); tt=[x[0] for x in trail]
    fields=['signal_id','year','side','family_B','wave_count','opp_wave_count','obstacle_R','rsi_dir','ema_aligned','ema_stretch_atr','bb_pos_dir','bb_width_atr','entry_gap_sec','dca','mode','R','exit','fills','active_risk','mfe','mae','minutes']
    OUT.parent.mkdir(parents=True,exist_ok=True)
    n=0
    with open(OUT,'w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,delimiter=';'); w.writeheader()
        for ix,r in enumerate(sig):
            base={k:r[k] for k in fields[:13]}
            for cfg in CONFIGS:
                for mult in TARGETS:
                    z=simulate_fixed(r,m1,cfg,mult); row={**base,'dca':cfg,'mode':f'TP{mult:g}',**z}; w.writerow({k:row[k] for k in fields}); n+=1
                z=simulate_runner(r,m1,cfg,trail,tt); row={**base,'dca':cfg,'mode':'RUNNER',**z}; w.writerow({k:row[k] for k in fields}); n+=1
            if (ix+1)%1000==0: print('processed',ix+1,'/',len(sig),flush=True)
    print('wrote',n,'rows ->',OUT)

if __name__=='__main__': main()
