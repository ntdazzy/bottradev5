# Route v3: direct chỉ khi tiếp cận B đúng phía; roadblock 1-2R chuyển WAIT.
# H1 giữ cách xác nhận M5 hiện tại. Kết quả M15/M30 đã tính stop ngay nến chạm.
import importlib.util,sys
from datetime import timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(name,file):
 s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
IB=imod('rv3ib',ROOT/'scripts/research-r411-direct-intrabar.py')
RB=imod('rv3rb',ROOT/'scripts/research-r411-roadblock.py')

def result(m5,atr,s):
 if s['tf']=='H1': return s['r']
 return IB.direct2(m5,s['k'],{'B':s['signal'],'side':s['side']},atr)
def standard(m5,s):
 if s['tf']=='H1': return True
 return IB.standard_approach(m5,s['k'],{'B':s['signal'],'side':s['side']})
def ncluster(xs):
 last={}; n=0
 for s,_,_,_ in sorted(xs,key=lambda q:q[0]['time']):
  if s['side'] not in last or s['time']-last[s['side']]>timedelta(minutes=60): n+=1
  last[s['side']]=s['time']
 return n

def main():
 m5,times,atr,sig=RB.DCA.signals(); htf=RB.load_htf(); rows=[]
 for s in sig:
  rb=RB.road_for(s,htf); risk=abs(s['entry']-s['stop']); rr=rb[0]/risk if rb and risk else 99
  hard=(s['tf'] in ('M15','M30') and 1<=rr<2)
  take=standard(m5,s) and not hard
  rows.append((s,result(m5,atr,s),take,rr))
 for y in (2025,2026):
  z=[q for q in rows if q[0]['time'].year==y]; take=[q for q in z if q[2]]; wait=[q for q in z if not q[2]]
  print('\nYEAR',y,'ALL',len(z),round(sum(q[1] for q in z)/len(z),3),
        'TAKE',len(take),round(sum(q[1] for q in take)/len(take),3),
        'WAIT',len(wait),round(sum(q[1] for q in wait)/len(wait),3))
  for tf in ('M15','M30','H1'):
   x=[q for q in take if q[0]['tf']==tf]
   if x: print(tf,'TAKE n',len(x),'avgR',round(sum(q[1] for q in x)/len(x),3))
  days=len(set(x[0].date() for x in m5 if x[0].year==y)); c=ncluster(take)
  print('TAKE clusters',c,'market_days',days,'per_day',round(c/days,2))
if __name__=='__main__': main()
