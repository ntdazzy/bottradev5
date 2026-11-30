# Route v3b: direct sạch; tiếp cận sai phía thì chỉ vào sau khi M5 đóng giữ lại B.
# Roadblock 1-2R vẫn WAIT, không cố cứu bằng xác nhận đơn giản.
import importlib.util,sys
from datetime import timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(name,file):
 s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
V3=imod('v3base',ROOT/'scripts/research-r411-route-v3.py'); IB=V3.IB; RB=V3.RB
EX=RB.DCA.EX

def confirm_after_close(m5,atr,s):
 i=s['k']; side=s['side']; level=s['signal']
 holds=m5[i][4]>=level if side>0 else m5[i][4]<=level
 if not holds: return None
 signal=m5[i][4]; entry=signal+m5[i][5] if side>0 else signal
 stop=EX.stop_price(m5,i,i,entry,side,atr,'ATR1')
 return EX.simulate(m5,i,signal,side,stop,'FULL2')
def ncluster(rows):
 last={}; n=0
 for s,_,_ in sorted(rows,key=lambda q:q[0]['time']):
  if s['side'] not in last or s['time']-last[s['side']]>timedelta(minutes=60): n+=1
  last[s['side']]=s['time']
 return n

def main():
 m5,times,atr,sig=RB.DCA.signals(); htf=RB.load_htf(); rows=[]
 for s in sig:
  rb=RB.road_for(s,htf); risk=abs(s['entry']-s['stop']); rr=rb[0]/risk if rb and risk else 99
  hard=s['tf'] in ('M15','M30') and 1<=rr<2
  clean=V3.standard(m5,s)
  if s['tf']=='H1': rows.append((s,s['r'],'H1_CONFIRM')); continue
  if clean and not hard: rows.append((s,V3.result(m5,atr,s),'DIRECT')); continue
  if not hard:
   r=confirm_after_close(m5,atr,s)
   if r is not None: rows.append((s,r,'CLOSE_CONFIRM'))
 for y in (2025,2026):
  z=[q for q in rows if q[0]['time'].year==y]
  print('\nYEAR',y,'n',len(z),'avgR',round(sum(q[1] for q in z)/len(z),3))
  for route in ('DIRECT','CLOSE_CONFIRM','H1_CONFIRM'):
   x=[q for q in z if q[2]==route]
   if x: print(route,'n',len(x),'avgR',round(sum(q[1] for q in x)/len(x),3))
   for tf in ('M15','M30','H1'):
    a=[q for q in x if q[0]['tf']==tf]
    if a: print(' ',tf,'n',len(a),'avgR',round(sum(q[1] for q in a)/len(a),3))
  days=len(set(x[0].date() for x in m5 if x[0].year==y)); c=ncluster(z)
  print('clusters',c,'market_days',days,'per_day',round(c/days,2))
if __name__=='__main__': main()
