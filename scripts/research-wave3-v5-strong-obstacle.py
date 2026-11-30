#!/usr/bin/env python3
import csv,calendar,importlib.util,numpy as np
from pathlib import Path
from datetime import datetime
ROOT=Path(__file__).resolve().parents[1]; D2=ROOT/'local'/'wave3-v2'; D3=ROOT/'local'/'wave3-v3c'; D5=ROOT/'local'/'wave3-v5'; F='%Y.%m.%d %H:%M:%S'
def loadmod(name,p):
 sp=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(sp);sp.loader.exec_module(m);return m
S=loadmod('w3s',ROOT/'scripts'/'research-wave3-v2-signals.py')
def read(p):
 with open(p,encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f,delimiter=';'))
def pt(s):return calendar.timegm(datetime.strptime(s,F).timetuple())
def m4(r):return float(r['rsi_dir'])>=65 and r['ema_aligned']=='1' and float(r['bb_pos_dir'])>=.8 and float(r['bb_width_atr'])>=4.5

def add_level(levels,price,tol):
 candidates=[(abs(price-(x['lo']+x['hi'])/2),i) for i,x in enumerate(levels) if price>=x['lo']-tol and price<=x['hi']+tol]
 if not candidates: levels.append({'lo':price,'hi':price,'n':1});return
 _,i=min(candidates);x=levels[i];x['lo']=min(x['lo'],price);x['hi']=max(x['hi'],price);x['n']+=1
def features_tf(m1,signals,sec):
 b=S.resample(m1,sec);ph,pl=S.pivot_flags(b,3);_,_,_,atr,_,_,_=S.indicators(b)
 sigs=sorted(signals,key=lambda r:pt(r['known_time'])); out={}; R=[];U=[];k=0
 for s in sigs:
  st=pt(s['known_time'])
  while k<len(b) and b[k][0]+sec<=st:
   close=b[k][4]
   R=[x for x in R if close<=x['hi']]
   U=[x for x in U if close>=x['lo']]
   i=k-3
   if i>=3 and i<len(b)-3 and np.isfinite(atr[k]):
    tol=.25*float(atr[k])
    if ph[i] and close<=b[i][2]: add_level(R,b[i][2],tol)
    if pl[i] and close>=b[i][3]: add_level(U,b[i][3],tol)
   k+=1
  entry=float(s['entry']);risk=float(s['risk_price']);side=s['side']; ds=[]
  levels=R if side=='BUY' else U
  for x in levels:
   if x['n']<2:continue
   if side=='BUY' and x['hi']>=entry: ds.append(max(0.0,x['lo']-entry)/risk)
   if side=='SELL' and x['lo']<=entry: ds.append(max(0.0,entry-x['hi'])/risk)
  out[s['signal_id']]=min(ds) if ds else float('inf')
 return out

def binr(x):
 if not np.isfinite(x):return 'NONE'
 if x<1:return '<1'
 if x<2:return '1-2'
 if x<3:return '2-3'
 return '>=3'
def main():
 sig=read(D2/'signals_features.csv');sm={r['signal_id']:r for r in sig};cand=[r for r in sig if r['family_B']=='1' and m4(r)]
 m1=S.load_m1(); print('candidates',len(cand),flush=True)
 f30=features_tf(m1,cand,1800);print('M30 done',flush=True);f60=features_tf(m1,cand,3600);print('H1 done',flush=True)
 feat={r['signal_id']:min(f30[r['signal_id']],f60[r['signal_id']]) for r in cand}
 D5.mkdir(parents=True,exist_ok=True)
 with open(D5/'strong_obstacle_features.csv','w',encoding='utf-8',newline='') as f:
  w=csv.writer(f,delimiter=';');w.writerow(['signal_id','m30_R','h1_R','nearest_R','bin'])
  for r in cand:w.writerow([r['signal_id'],f30[r['signal_id']],f60[r['signal_id']],feat[r['signal_id']],binr(feat[r['signal_id']])])
 mg=read(D3/'management_corrected.csv'); rows=[r for r in mg if r['variant']=='H70_STRUCT' and r['signal_id'] in feat]
 rows.sort(key=lambda r:(pt(sm[r['signal_id']]['entry_time']),r['signal_id']));free=-1;k=[]
 for r in rows:
  st=pt(sm[r['signal_id']]['entry_time'])
  if st<=free:continue
  k.append(r);free=st+int(float(r['elapsed_sec']))
 print('baseline sequential',len(k))
 for bname in ('<1','1-2','2-3','>=3','NONE'):
  a=[r for r in k if binr(feat[r['signal_id']])==bname]
  if not a:continue
  yrs=[]
  for y in ('2023','2024','2025','2026'):
   q=[float(r['R']) for r in a if sm[r['signal_id']]['year']==y];yrs.append(round(float(np.mean(q)),3) if q else None)
  print(bname,'n',len(a),'R',round(float(np.mean([float(r['R']) for r in a])),4),'years',yrs)
if __name__=='__main__':main()
