# Route v2 sau review chart: Gold Accurate + conditional M5 confirmation + stop gần cấu trúc M5.
import importlib.util, sys
from datetime import timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def imod(name,p):
 s=importlib.util.spec_from_file_location(name,p); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
Q=imod('qtv2',ROOT/'scripts/research-r411-touch-quality.py')
EX=Q.EX
RB=imod('rbrv2',ROOT/'scripts/research-r411-roadblock.py')

def make_signal(m5,atr,s,i,k,signal,stop_kind):
 entry=signal+m5[k][5] if s['side']>0 else signal
 stop=EX.stop_price(m5,i,k,entry,s['side'],atr,stop_kind)
 if s['side']<0 and stop_kind!='ATR1': stop+=m5[k][5]
 r=EX.simulate(m5,k,signal,s['side'],stop,'FULL2')
 return {'time':m5[k][0],'k':k,'tf':s['tf'],'side':s['side'],'entry':entry,'stop':stop,'r':r,'route':''}

def signals():
 m5=EX.SR.load_m5(); times=[x[0] for x in m5]; atr=EX.SR.atr14(m5); out=[]
 for s in EX.load_setups():
  i=EX.first_touch(m5,times,s)
  if i<0: continue
  if s['tf'] in ('M15','M30'):
   good=s['side']*(m5[i][4]-s['B'])>=0
   if good:
    q=make_signal(m5,atr,s,i,i,s['B'],'RECENT'); q['route']='DIRECT_CLEAN'; out.append(q)
   else:
    k=Q.confirm_after_bad(m5,i,s)
    if k>=0:
     q=make_signal(m5,atr,s,i,k,m5[k][4],'RECENT'); q['route']='CONFIRM_AFTER_BAD'; out.append(q)
  elif s['tf']=='H1':
   k=EX.entry_index(m5,i,s)
   if k>=0:
    q=make_signal(m5,atr,s,i,k,m5[k][4],'ATR1'); q['route']='H1_CONFIRM'; out.append(q)
 return m5,sorted(out,key=lambda x:x['time'])

def cluster_count(sig,year):
 x=[s for s in sig if s['time'].year==year]; clusters=[]
 for s in x:
  if clusters and s['side']==clusters[-1][-1]['side'] and s['time']-clusters[-1][-1]['time']<=timedelta(minutes=60): clusters[-1].append(s)
  else: clusters.append([s])
 days=len(set(s['time'].date() for s in x))
 return len(x),len(clusters),days

def main():
 m5,sig=signals(); htf=RB.load_htf(); rows=[]
 for s in sig:
  rb=RB.road_for(s,htf); risk=abs(s['entry']-s['stop']); rr=rb[0]/risk if rb and risk else 99
  bucket='<1' if rr<1 else '1-2' if rr<2 else '2-3' if rr<3 else '>=3'
  rows.append((s,bucket,rr))
 for y in (2025,2026):
  z=[q for q in rows if q[0]['time'].year==y]
  vals=[q[0]['r'] for q in z]; raw,clu,days=cluster_count(sig,y)
  print('\nYEAR',y,'n',len(vals),'avgR',round(sum(vals)/len(vals),3),'pos%',round(100*sum(v>0 for v in vals)/len(vals),1),
        'raw/day',round(raw/days,2),'cluster/day',round(clu/days,2))
  for tf in ('M15','M30','H1'):
   x=[q[0]['r'] for q in z if q[0]['tf']==tf]
   if x: print(tf,'n',len(x),'avgR',round(sum(x)/len(x),3),'pos%',round(100*sum(v>0 for v in x)/len(x),1))
  for b in ('<1','1-2','2-3','>=3'):
   x=[q[0]['r'] for q in z if q[1]==b]
   if x: print('RB',b,'n',len(x),'avgR',round(sum(x)/len(x),3))
 for route in ('DIRECT_CLEAN','CONFIRM_AFTER_BAD','H1_CONFIRM'):
  x=[s['r'] for s in sig if s['route']==route and s['time'].year in (2025,2026)]
  if x: print('\nROUTE',route,'n',len(x),'avgR',round(sum(x)/len(x),3),'pos%',round(100*sum(v>0 for v in x)/len(x),1))

if __name__=='__main__': main()
