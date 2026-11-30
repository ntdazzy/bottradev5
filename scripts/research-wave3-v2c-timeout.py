#!/usr/bin/env python3
import csv, hashlib, importlib.util, math
from pathlib import Path
from bisect import bisect_left
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
D2=ROOT/'local'/'wave3-v2'; DC=ROOT/'local'/'wave3-v2c'
LOCK=DC/'timeout_correction_lock.txt'
SIG=D2/'signals_features.csv'; OUT=DC/'trades_corrected.csv'

def loadmod(name,path):
    sp=importlib.util.spec_from_file_location(name,path); m=importlib.util.module_from_spec(sp); sp.loader.exec_module(m); return m
S=loadmod('w3s',ROOT/'scripts'/'research-wave3-v2-signals.py')
E=loadmod('w3e',ROOT/'scripts'/'research-wave3-v2-evaluate.py')
CONFIGS={k:E.CONFIGS[k] for k in ('D0','D2','D3')}

def read(p):
    with open(p,encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f,delimiter=';'))

def timeout_index(times,j):
    deadline=times[j]+24*3600
    k=bisect_left(times,deadline,lo=j)
    return min(k,len(times)-1),deadline

def simulate_fixed(r,m1,times,cfg,mult):
    levels,alloc,qty=E.legs_for(r,cfg); filled=[True]+[False]*(len(levels)-1); active=alloc[0]
    side=r['side']; stop=float(r['stop']); j=int(r['m1_entry_idx']); end,deadline=timeout_index(times,j)
    mfe=-1e99; mae=1e99; exit_kind='TIME'; exit_R=None; exit_i=end
    for i in range(j,end):
        t,o,h,l,c,spr=m1[i]
        for k in range(1,len(levels)):
            if filled[k]: continue
            touch=(l+spr<=levels[k]) if side=='BUY' else (h>=levels[k])
            if touch: filled[k]=True; active+=alloc[k]
        stop_hit=(l<=stop) if side=='BUY' else (h+spr>=stop)
        fav=h if side=='BUY' else l+spr; adv=l if side=='BUY' else h+spr
        mfe=max(mfe,E.pnl_at(side,levels,qty,filled,fav)); mae=min(mae,E.pnl_at(side,levels,qty,filled,adv))
        if stop_hit:
            exit_kind='SL'; exit_R=E.pnl_at(side,levels,qty,filled,stop); exit_i=i; break
        tp=E.target_price(side,levels,qty,filled,active,mult)
        if (h>=tp) if side=='BUY' else (l+spr<=tp):
            exit_kind=f'TP{mult:g}'; exit_R=E.pnl_at(side,levels,qty,filled,tp); exit_i=i; break
    if exit_R is None:
        t,o,h,l,c,spr=m1[end]; px=o if side=='BUY' else o+spr
        # First tradable quote at/after 24h. Conservative pending-fill handling.
        for k in range(1,len(levels)):
            if filled[k]: continue
            crossed=(px<=levels[k]) if side=='BUY' else (px>=levels[k])
            if crossed: filled[k]=True; active+=alloc[k]
        stop_gap=(px<=stop) if side=='BUY' else (px>=stop)
        tp=E.target_price(side,levels,qty,filled,active,mult)
        tp_gap=(px>=tp) if side=='BUY' else (px<=tp)
        if stop_gap:
            exit_kind='SL_GAP'; exit_R=E.pnl_at(side,levels,qty,filled,px)
        elif tp_gap:
            exit_kind=f'TP{mult:g}_GAP'; exit_R=E.pnl_at(side,levels,qty,filled,tp)
        else:
            exit_kind='TIME'; exit_R=E.pnl_at(side,levels,qty,filled,px)
        exit_i=end
    return {'R':exit_R,'exit':exit_kind,'fills':sum(filled),'active_risk':active,
            'mfe':mfe,'mae':mae,'minutes':max(1,round((m1[exit_i][0]-m1[j][0])/60)+1),
            'elapsed_sec':m1[exit_i][0]-m1[j][0]}

def maxdd(vals):
    eq=peak=dd=0.0
    for x in vals: eq+=x; peak=max(peak,eq); dd=max(dd,peak-eq)
    return dd

def seq(rows,sm):
    rows=sorted(rows,key=lambda r:(S.pt(sm[r['signal_id']]['entry_time']),r['signal_id']))
    free_t=-1; out=[]
    for r in rows:
        st=S.pt(sm[r['signal_id']]['entry_time'])
        if st<=free_t: continue
        out.append(r); free_t=st+int(r['elapsed_sec'])
    return out

def m4(r):
    return float(r['rsi_dir'])>=65 and r['ema_aligned']=='1' and float(r['bb_pos_dir'])>=.8 and float(r['bb_width_atr'])>=4.5

def report(name,rows,sm):
    for gate in ('ALL','M4'):
        a=[r for r in rows if gate=='ALL' or m4(sm[r['signal_id']])]
        k=seq(a,sm); vals=[float(r['R']) for r in k]
        yrs=[]
        for y in ('2023','2024','2025','2026'):
            q=[float(r['R']) for r in k if sm[r['signal_id']]['year']==y]; yrs.append(float(np.mean(q)) if q else np.nan)
        print(name,gate,'rawN',len(a),'seqN',len(k),'R',round(float(np.mean(vals)),4),'DD',round(maxdd(vals),2),
              'years',[round(x,4) for x in yrs])

def main():
    sig=read(SIG); sm={r['signal_id']:r for r in sig}; base=[r for r in sig if r['family_B']=='1']
    m1=S.load_m1(); times=[x[0] for x in m1]; rows=[]
    for ix,r in enumerate(base):
        for cfg in CONFIGS:
            for mult in (2.0,3.0):
                z=simulate_fixed(r,m1,times,cfg,mult); rows.append({'signal_id':r['signal_id'],'dca':cfg,'mode':f'TP{int(mult)}',**z})
        if (ix+1)%2000==0: print('processed',ix+1,'/',len(base),flush=True)
    OUT.parent.mkdir(parents=True,exist_ok=True)
    fields=['signal_id','dca','mode','R','exit','fills','active_risk','mfe','mae','minutes','elapsed_sec']
    with open(OUT,'w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,delimiter=';'); w.writeheader(); w.writerows(rows)
    print('wrote',len(rows),OUT)
    for cfg in CONFIGS:
        for mode in ('TP2','TP3'):
            report(f'{cfg}_{mode}',[r for r in rows if r['dca']==cfg and r['mode']==mode],sm)

if __name__=='__main__': main()
