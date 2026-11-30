#!/usr/bin/env python3
import csv,calendar,importlib.util,numpy as np
from pathlib import Path
from bisect import bisect_left
from datetime import datetime
ROOT=Path(__file__).resolve().parents[1]; D2=ROOT/'local'/'wave3-v2'; D4=ROOT/'local'/'wave3-v4'; F='%Y.%m.%d %H:%M:%S'
def loadmod(name,p):
 sp=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(sp);sp.loader.exec_module(m);return m
S=loadmod('w3s',ROOT/'scripts'/'research-wave3-v2-signals.py'); E=loadmod('w3e',ROOT/'scripts'/'research-wave3-v2-evaluate.py')
def read(p):
 with open(p,encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f,delimiter=';'))
def pt(s):return calendar.timegm(datetime.strptime(s,F).timetuple())
def m4(r):return float(r['rsi_dir'])>=65 and r['ema_aligned']=='1' and float(r['bb_pos_dir'])>=.8 and float(r['bb_width_atr'])>=4.5
def maxdd(v):
 eq=peak=dd=0
 for x in v:eq+=x;peak=max(peak,eq);dd=max(dd,peak-eq)
 return dd
def sim(r,m1,times,trail,tt):
 side=r['side'];d=1 if side=='BUY' else -1;entry=float(r['entry']);stop=float(r['stop']);risk=abs(entry-stop);j=int(r['m1_entry_idx']);t0=times[j]
 i24=min(bisect_left(times,t0+24*3600,lo=j),len(times)-1);i72=min(bisect_left(times,t0+72*3600,lo=j),len(times)-1)
 target=entry+d*2*risk;hit2=False;real=0.0;rs=stop;ep=bisect_left(tt,pt(r['known_time'])+1);hit_t=None;out=None;kind='';exit_i=i72
 for i in range(j,i72+1):
  t,o,h,l,c,spr=m1[i];pxo=o if d>0 else o+spr
  if not hit2 and i>=i24:
   if (d>0 and pxo<=stop) or (d<0 and pxo>=stop):out=d*(pxo-entry)/risk;kind='SL_GAP24'
   elif (d>0 and pxo>=target) or (d<0 and pxo<=target):out=1.4+0.3*d*(pxo-entry)/risk;kind='TP2_AT24'
   else:out=d*(pxo-entry)/risk;kind='TIME24'
   exit_i=i;break
  if hit2 and i>=i72:
   out=real+0.3*d*(pxo-entry)/risk;kind='TIME72';exit_i=i;break
  if not hit2:
   if (l<=stop) if d>0 else (h+spr>=stop):out=-1.0;kind='SL';exit_i=i;break
   if (h>=target) if d>0 else (l+spr<=target):hit2=True;real=1.4;hit_t=t;continue
  else:
   while ep<len(trail) and trail[ep][0]<=t:
    kt,ps,pv,buf=trail[ep];ep+=1
    if kt<=hit_t:continue
    if d>0 and ps=='L':rs=max(rs,pv-buf)
    elif d<0 and ps=='H':rs=min(rs,pv+buf)
   if (d>0 and pxo<=rs) or (d<0 and pxo>=rs):out=real+0.3*d*(pxo-entry)/risk;kind='RUN_GAP';exit_i=i;break
   if (l<=rs) if d>0 else (h+spr>=rs):out=real+0.3*d*(rs-entry)/risk;kind='RUN_SL';exit_i=i;break
 if out is None:
  t,o,h,l,c,spr=m1[i72];px=o if d>0 else o+spr
  out=(real+0.3*d*(px-entry)/risk) if hit2 else d*(px-entry)/risk;kind='TIME72' if hit2 else 'TIME24';exit_i=i72
 return {'signal_id':r['signal_id'],'R':out,'exit':kind,'hit2':int(hit2),'elapsed_sec':m1[exit_i][0]-t0,
         'runner_equiv_R':((out-1.4)/.3 if hit2 else float('nan'))}

def seq(rows,sm):
 rows=sorted(rows,key=lambda r:(pt(sm[r['signal_id']]['entry_time']),r['signal_id']));free=-1;out=[]
 for r in rows:
  st=pt(sm[r['signal_id']]['entry_time'])
  if st<=free:continue
  out.append(r);free=st+int(r['elapsed_sec'])
 return out

def main():
 sig=read(D2/'signals_features.csv');sm={r['signal_id']:r for r in sig};base=[r for r in sig if r['family_B']=='1' and m4(r)]
 m1=S.load_m1();times=[x[0] for x in m1];m5=S.resample(m1,300);trail=E.build_trail_events(m5,m1);tt=[x[0] for x in trail]
 rows=[]
 for i,r in enumerate(base):
  rows.append(sim(r,m1,times,trail,tt))
  if (i+1)%200==0:print('processed',i+1,'/',len(base),flush=True)
 D4.mkdir(parents=True,exist_ok=True);outp=D4/'runner72_results.csv'
 with open(outp,'w',encoding='utf-8',newline='') as f:
  w=csv.DictWriter(f,fieldnames=['signal_id','R','exit','hit2','elapsed_sec','runner_equiv_R'],delimiter=';');w.writeheader();w.writerows(rows)
 k=seq(rows,sm);vals=[float(r['R']) for r in k]
 print('SEQ',len(k),'R',round(float(np.mean(vals)),4),'DD',round(maxdd(vals),2))
 for y in ('2023','2024','2025','2026'):
  q=[float(r['R']) for r in k if sm[r['signal_id']]['year']==y];print(y,len(q),round(float(np.mean(q)),4))
 h=[r for r in k if r['hit2']==1];eq=[float(r['runner_equiv_R']) for r in h]
 print('hit2',len(h),round(len(h)/len(k),3),'runner mean/med/max',round(float(np.mean(eq)),2),round(float(np.median(eq)),2),round(max(eq),2))
 for x in (3,5,8,10):print('runner >=',x,sum(v>=x for v in eq))
 print('saved',outp)
if __name__=='__main__':main()
