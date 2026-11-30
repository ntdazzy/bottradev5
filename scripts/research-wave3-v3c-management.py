#!/usr/bin/env python3
import csv, importlib.util, numpy as np
from pathlib import Path
from bisect import bisect_left
ROOT=Path(__file__).resolve().parents[1]
D2=ROOT/'local'/'wave3-v2'; D3=ROOT/'local'/'wave3-v3c'

def loadmod(name,path):
    sp=importlib.util.spec_from_file_location(name,path); m=importlib.util.module_from_spec(sp); sp.loader.exec_module(m); return m
S=loadmod('w3s',ROOT/'scripts'/'research-wave3-v2-signals.py')
C=loadmod('w3c',ROOT/'scripts'/'research-wave3-v2c-timeout.py')
E=C.E; E.CONFIGS['D1']=([0.0,1/3],[0.70,0.30])

def read(p):
    with open(p,encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f,delimiter=';'))

def m4(r):
    return float(r['rsi_dir'])>=65 and r['ema_aligned']=='1' and float(r['bb_pos_dir'])>=.8 and float(r['bb_width_atr'])>=4.5

def hybrid(r,m1,times,trail,trail_times,be):
    side=r['side']; d=1 if side=='BUY' else -1; entry=float(r['entry']); stop=float(r['stop']); risk=abs(entry-stop)
    j=int(r['m1_entry_idx']); end,deadline=C.timeout_index(times,j); target=entry+d*2*risk
    hit2=False; realized=0.0; run_stop=stop; out=None; exit_kind='TIME'; exit_i=end; runner_start_t=None
    ep=bisect_left(trail_times,S.pt(r['known_time'])+1)
    for i in range(j,end):
        t,o,h,l,c,spr=m1[i]; px_open=o if d>0 else o+spr
        if not hit2:
            stop_hit=(l<=stop) if d>0 else (h+spr>=stop)
            if stop_hit: out=-1.0; exit_kind='SL'; exit_i=i; break
            target_hit=(h>=target) if d>0 else (l+spr<=target)
            if target_hit:
                hit2=True; realized=1.4; runner_start_t=t; run_stop=entry if be else stop
                if be and ((d>0 and l<=entry) or (d<0 and h+spr>=entry)):
                    out=realized; exit_kind='PARTIAL2_BE'; exit_i=i; break
                continue
        else:
            while ep<len(trail) and trail[ep][0]<=t:
                kt,ps,pv,buf=trail[ep]; ep+=1
                if runner_start_t is not None and kt<=runner_start_t: continue
                if d>0 and ps=='L': run_stop=max(run_stop,pv-buf)
                elif d<0 and ps=='H': run_stop=min(run_stop,pv+buf)
            if (d>0 and px_open<=run_stop) or (d<0 and px_open>=run_stop):
                out=realized+0.3*d*(px_open-entry)/risk; exit_kind='RUN_GAP'; exit_i=i; break
            hit=(l<=run_stop) if d>0 else (h+spr>=run_stop)
            if hit:
                out=realized+0.3*d*(run_stop-entry)/risk; exit_kind='RUN_SL'; exit_i=i; break
    if out is None:
        t,o,h,l,c,spr=m1[end]; px=o if d>0 else o+spr
        if not hit2:
            if (d>0 and px<=stop) or (d<0 and px>=stop):
                out=d*(px-entry)/risk; exit_kind='SL_GAP'
            elif (d>0 and px>=target) or (d<0 and px<=target):
                # 70% target fires; remaining 30% exits immediately at timeout quote.
                out=1.4+0.3*d*(px-entry)/risk; exit_kind='PARTIAL2_TIMEOUT'
            else:
                out=d*(px-entry)/risk; exit_kind='TIME'
        else:
            if (d>0 and px<=run_stop) or (d<0 and px>=run_stop):
                out=realized+0.3*d*(px-entry)/risk; exit_kind='RUN_GAP'
            else:
                out=realized+0.3*d*(px-entry)/risk; exit_kind='TIME_RUN'
        exit_i=end
    elapsed=m1[exit_i][0]-m1[j][0]
    return {'R':out,'exit':exit_kind,'minutes':max(1,round(elapsed/60)+1),'elapsed_sec':elapsed,'hit2':int(hit2)}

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

def report(name,rows,sm):
    for gate in ('ALL','M4'):
        a=[r for r in rows if gate=='ALL' or m4(sm[r['signal_id']])]; k=seq(a,sm); vals=[float(r['R']) for r in k]
        yrs=[]
        for y in ('2023','2024','2025','2026'):
            q=[float(r['R']) for r in k if sm[r['signal_id']]['year']==y]; yrs.append(float(np.mean(q)) if q else np.nan)
        print(name,gate,'rawN',len(a),'seqN',len(k),'R',round(float(np.mean(vals)),4),'DD',round(maxdd(vals),2),
              'years',[round(x,4) for x in yrs])

def main():
    sig=read(D2/'signals_features.csv'); sm={r['signal_id']:r for r in sig}; base=[r for r in sig if r['family_B']=='1']
    m1=S.load_m1(); times=[x[0] for x in m1]; m5=S.resample(m1,300); trail=E.build_trail_events(m5,m1); tt=[x[0] for x in trail]
    rows=[]
    for ix,r in enumerate(base):
        for mult in (2.0,3.0):
            z=C.simulate_fixed(r,m1,times,'D1',mult); rows.append({'signal_id':r['signal_id'],'variant':f'D1_TP{int(mult)}',**z})
        for be,name in ((False,'H70_STRUCT'),(True,'H70_BE')):
            z=hybrid(r,m1,times,trail,tt,be); rows.append({'signal_id':r['signal_id'],'variant':name,**z})
        if (ix+1)%2000==0: print('processed',ix+1,'/',len(base),flush=True)
    D3.mkdir(parents=True,exist_ok=True); out=D3/'management_corrected.csv'
    fields=['signal_id','variant','R','exit','minutes','elapsed_sec','fills','active_risk','mfe','mae','hit2']
    with open(out,'w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,delimiter=';'); w.writeheader()
        for r in rows:w.writerow({k:r.get(k,'') for k in fields})
    print('wrote',len(rows),out)
    for v in ('D1_TP2','D1_TP3','H70_STRUCT','H70_BE'):
        report(v,[r for r in rows if r['variant']==v],sm)

if __name__=='__main__': main()
