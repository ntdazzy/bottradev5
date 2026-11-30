# Route v4 causal: M15/M30 vào thăm dò 75% tại B, xác nhận mới thêm 25%; H1 chờ M5 xác nhận.
import importlib.util, sys
from datetime import timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def imod(name,p):
 s=importlib.util.spec_from_file_location(name,p); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
PG=imod('pgv4',ROOT/'scripts/research-r411-probe-grid.py'); EX=PG.EX
V3=imod('v3v4',ROOT/'scripts/research-r411-route-v3-causal.py'); RB=V3.RB

def signals():
 m5=EX.SR.load_m5(); times=[x[0] for x in m5]; atr=EX.SR.atr14(m5); out=[]
 for s in EX.load_setups():
  if s['tf'] not in ('M15','M30'):continue
  i=EX.first_touch(m5,times,s)
  if i<0:continue
  r,mode=PG.sim(m5,atr,s,i,.75,'HOLD',99)
  side=s['side']; entry=s['B']+(m5[i][5] if side>0 else 0.0); a=max(atr[max(0,i-1)],1e-9); stop=entry-side*a
  out.append({'time':m5[i][0],'k':i,'tf':s['tf'],'side':side,'entry':entry,'stop':stop,'r':r,'route':'PROBE75_'+mode})
 _,h1all=V3.signals(); out.extend(s for s in h1all if s['tf']=='H1')
 return m5,sorted(out,key=lambda x:x['time'])

def cluster(sig,year):
 x=[s for s in sig if s['time'].year==year]; c=[]
 for s in x:
  if c and s['side']==c[-1][-1]['side'] and s['time']-c[-1][-1]['time']<=timedelta(minutes=60):c[-1].append(s)
  else:c.append([s])
 days=len(set(s['time'].date() for s in x)); return len(x),len(c),days

def main():
 m5,sig=signals(); htf=RB.load_htf(); rows=[]
 for s in sig:
  rb=RB.road_for(s,htf); risk=abs(s['entry']-s['stop']); rr=rb[0]/risk if rb and risk else 99
  b='<1' if rr<1 else '1-2' if rr<2 else '2-3' if rr<3 else '>=3'
  rows.append((s,b,rr,rb))
 for y in (2025,2026):
  z=[q for q in rows if q[0]['time'].year==y]; vals=[q[0]['r'] for q in z]; raw,clu,days=cluster(sig,y)
  print('\nYEAR',y,'n',len(vals),'avgR',round(sum(vals)/len(vals),3),'pos%',round(100*sum(v>0 for v in vals)/len(vals),1),
        'raw/day',round(raw/days,2),'cluster/day',round(clu/days,2))
  for tf in ('M15','M30','H1'):
   x=[q[0]['r'] for q in z if q[0]['tf']==tf]
   if x:print(tf,'n',len(x),'avgR',round(sum(x)/len(x),3),'pos%',round(100*sum(v>0 for v in x)/len(x),1))
  for b in ('<1','1-2','2-3','>=3'):
   x=[q[0]['r'] for q in z if q[1]==b]
   if x:print('RB',b,'n',len(x),'avgR',round(sum(x)/len(x),3))
 from collections import Counter
 print('\nROUTES')
 for k,n in Counter(s['route'] for s in sig if s['time'].year in (2025,2026)).most_common():
  x=[s['r'] for s in sig if s['route']==k and s['time'].year in (2025,2026)]
  print(k,'n',n,'avgR',round(sum(x)/len(x),3))

if __name__=='__main__':main()
