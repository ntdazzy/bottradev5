#!/usr/bin/env python3
import csv, importlib.util, numpy as np
from pathlib import Path
from bisect import bisect_left
ROOT=Path(__file__).resolve().parents[1]
D2=ROOT/'local'/'wave3-v2'; DC=ROOT/'local'/'wave3-v2c'

def read(p):
    with open(p,encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f,delimiter=';'))
def load(name,p):
    sp=importlib.util.spec_from_file_location(name,p); m=importlib.util.module_from_spec(sp); sp.loader.exec_module(m); return m
S=load('S',ROOT/'scripts'/'research-wave3-v2-signals.py'); E=load('E',ROOT/'scripts'/'research-wave3-v2-evaluate.py')
E.CONFIGS['D1']=([0.0,1/3],[0.70,0.30])

def m4(r):
    return float(r['rsi_dir'])>=65 and r['ema_aligned']=='1' and float(r['bb_pos_dir'])>=.8 and float(r['bb_width_atr'])>=4.5

def deadline_end(mt,j):
    dead=mt[j]+24*3600
    k=bisect_left(mt,dead,j)
    return min(k,len(mt)-1),dead
def sim_fixed(r,m1,mt,cfg,mult):
    levels,alloc,qty=E.legs_for(r,cfg); filled=[True]+[False]*(len(levels)-1); active=alloc[0]
    side=r['side']; stop=float(r['stop']); j=int(r['m1_entry_idx']); end,dead=deadline_end(mt,j)
    exit_kind='TIME'; exit_R=None; exit_i=end
    for i in range(j,end+1):
        t,o,h,l,c,spr=m1[i]
        for k in range(1,len(levels)):
            if filled[k]: continue
            touch=(l+spr<=levels[k]) if side=='BUY' else (h>=levels[k])
            if touch: filled[k]=True; active+=alloc[k]
        stop_hit=(l<=stop) if side=='BUY' else (h+spr>=stop)
        if stop_hit:
            exit_kind='SL'; exit_R=E.pnl_at(side,levels,qty,filled,stop); exit_i=i; break
        tp=E.target_price(side,levels,qty,filled,active,mult)
        hit=(h>=tp) if side=='BUY' else (l+spr<=tp)
        if hit:
            exit_kind=f'TP{mult:g}'; exit_R=E.pnl_at(side,levels,qty,filled,tp); exit_i=i; break
        if t>=dead:
            px=o if side=='BUY' else o+spr
            exit_kind='TIME'; exit_R=E.pnl_at(side,levels,qty,filled,px); exit_i=i; break
    if exit_R is None:
        t,o,h,l,c,spr=m1[end]; px=o if side=='BUY' else o+spr
        exit_R=E.pnl_at(side,levels,qty,filled,px)
    return {'R':exit_R,'exit':exit_kind,'fills':sum(filled),'minutes':exit_i-j+1,'end_idx':exit_i}

def maxdd(vals):
    eq=peak=dd=0.0
    for x in vals: eq+=x; peak=max(peak,eq); dd=max(dd,peak-eq)
    return dd
def hybrid(r,m1,mt,trail,tt,be):
    side=r['side']; d=1 if side=='BUY' else -1
    entry=float(r['entry']); stop=float(r['stop']); risk=abs(entry-stop); j=int(r['m1_entry_idx']); end,dead=deadline_end(mt,j)
    target=entry+d*2*risk; hit2=False; realized=0.0; run_stop=stop; out=None; kind='TIME'; exit_i=end
    ep=bisect_left(tt,S.pt(r['known_time'])+1); runner_start=None
    for i in range(j,end+1):
        t,o,h,l,c,spr=m1[i]; px_open=o if d>0 else o+spr
        if not hit2:
            stop_hit=(l<=stop) if d>0 else (h+spr>=stop)
            if stop_hit: out=-1.0; kind='SL'; exit_i=i; break
            targ=(h>=target) if d>0 else (l+spr<=target)
            if targ:
                hit2=True; realized=1.4; runner_start=t; run_stop=entry if be else stop
                if be and ((d>0 and l<=entry) or (d<0 and h+spr>=entry)):
                    out=realized; kind='PARTIAL2_BE'; exit_i=i; break
                continue
        else:
            while ep<len(trail) and trail[ep][0]<=t:
                kt,ps,pv,buf=trail[ep]; ep+=1
                if kt<=runner_start: continue
                if d>0 and ps=='L': run_stop=max(run_stop,pv-buf)
                elif d<0 and ps=='H': run_stop=min(run_stop,pv+buf)
            if (d>0 and px_open<=run_stop) or (d<0 and px_open>=run_stop):
                out=realized+0.3*d*(px_open-entry)/risk; kind='RUN_GAP'; exit_i=i; break
            hit=(l<=run_stop) if d>0 else (h+spr>=run_stop)
            if hit:
                out=realized+0.3*d*(run_stop-entry)/risk; kind='RUN_SL'; exit_i=i; break
        if t>=dead:
            if hit2: out=realized+0.3*d*(px_open-entry)/risk
            else: out=d*(px_open-entry)/risk
            kind='TIME'; exit_i=i; break
    if out is None:
        t,o,h,l,c,spr=m1[end]; px=o if d>0 else o+spr
        out=realized+0.3*d*(px-entry)/risk if hit2 else d*(px-entry)/risk
    return {'R':out,'exit':kind,'fills':1,'minutes':exit_i-j+1,'end_idx':exit_i,'hit2':int(hit2)}

def seq(rows,sm):
    rows=sorted(rows,key=lambda r:(int(sm[r['signal_id']]['m1_entry_idx']),r['signal_id']))
    free=-1; out=[]
    for r in rows:
        idx=int(sm[r['signal_id']]['m1_entry_idx'])
        if idx<=free: continue
        out.append(r); free=int(r['end_idx'])
    return out
def report(name,rows,sm):
    for gate in ('ALL','M4'):
        a=[r for r in rows if gate=='ALL' or m4(sm[r['signal_id']])]
        k=seq(a,sm); vals=[float(r['R']) for r in k]
        yrs=[]
        for y in ('2023','2024','2025','2026'):
            q=[float(r['R']) for r in k if sm[r['signal_id']]['year']==y]
            yrs.append(float(np.mean(q)) if q else float('nan'))
        print(name,gate,'rawN',len(a),'seqN',len(k),'R',round(float(np.mean(vals)),4),'DD',round(maxdd(vals),2),'years',[round(x,4) for x in yrs])

def main():
    sig=read(D2/'signals_features.csv'); sm={r['signal_id']:r for r in sig}; base=[r for r in sig if r['family_B']=='1']
    m1=S.load_m1(); mt=[x[0] for x in m1]; m5=S.resample(m1,300); trail=E.build_trail_events(m5,m1); tt=[x[0] for x in trail]
    rows=[]
    for ix,r in enumerate(base):
        for cfg in ('D0','D1','D2','D3'):
            for mult in (2.0,3.0):
                z=sim_fixed(r,m1,mt,cfg,mult); rows.append({'signal_id':r['signal_id'],'variant':f'{cfg}_TP{int(mult)}',**z})
        for be,name in ((False,'H70_STRUCT'),(True,'H70_BE')):
            z=hybrid(r,m1,mt,trail,tt,be); rows.append({'signal_id':r['signal_id'],'variant':name,**z})
        if (ix+1)%2000==0: print('processed',ix+1,'/',len(base),flush=True)
    DC.mkdir(parents=True,exist_ok=True); out=DC/'results_corrected.csv'
    with open(out,'w',encoding='utf-8',newline='') as f:
        fields=['signal_id','variant','R','exit','fills','minutes','end_idx','hit2']; w=csv.DictWriter(f,fieldnames=fields,delimiter=';'); w.writeheader()
        for r in rows:w.writerow({k:r.get(k,'') for k in fields})
    print('wrote',len(rows),out)
    for v in ('D0_TP2','D0_TP3','D1_TP2','D1_TP3','D2_TP2','D2_TP3','D3_TP2','D3_TP3','H70_STRUCT','H70_BE'):
        report(v,[r for r in rows if r['variant']==v],sm)
if __name__=='__main__': main()
