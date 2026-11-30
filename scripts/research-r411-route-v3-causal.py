# Route v3: causal. Mọi điều kiện dựa trên close chỉ được vào ở OPEN nến M5 kế tiếp.
# Dùng OHLC M5; nếu cùng nến entry chạm cả SL/TP thì tính thua bảo thủ.
import importlib.util, sys
from datetime import timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def imod(name,p):
 s=importlib.util.spec_from_file_location(name,p); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
Q=imod('qv3',ROOT/'scripts/research-r411-touch-quality.py'); EX=Q.EX
RB=imod('rbv3',ROOT/'scripts/research-r411-roadblock.py')

def stop_recent(m5,atr,i,trigger,entry,side,kind):
 a=max(atr[trigger],1e-9)
 if kind=='ATR1': return entry-side*a
 lo=max(0,i-3); hi=trigger+1
 if kind=='TOUCH': ext=m5[i][3] if side>0 else m5[i][2]
 else: ext=min(x[3] for x in m5[lo:hi]) if side>0 else max(x[2] for x in m5[lo:hi])
 stop=ext-side*.10*a; risk=abs(entry-stop)
 if risk<.30*a: stop=entry-side*.30*a
 if risk>2*a: stop=entry-side*2*a
 return stop

def simulate_open(m5,e,entry,side,stop,horizon=48):
 risk=abs(entry-stop); target=entry+side*2*risk
 if risk<=1e-9:return None
 for j in range(e,min(len(m5),e+horizon)):
  loss,win=EX.hit_levels(m5[j],side,stop,target)
  if loss and win:return -1.0
  if loss:return -1.0
  if win:return 2.0
 x=m5[min(len(m5)-1,e+horizon-1)]; exitp=x[4] if side>0 else x[4]+x[5]
 return side*(exitp-entry)/risk

def make(m5,atr,s,i,trigger,kind,route):
 e=trigger+1
 if e>=len(m5):return None
 signal=m5[e][1]; entry=signal+m5[e][5] if s['side']>0 else signal
 stop=stop_recent(m5,atr,i,trigger,entry,s['side'],kind)
 if s['side']<0 and kind!='ATR1': stop+=m5[e][5]
 r=simulate_open(m5,e,entry,s['side'],stop)
 return {'time':m5[e][0],'k':e,'tf':s['tf'],'side':s['side'],'entry':entry,'stop':stop,'r':r,'route':route}

def signals():
 m5=EX.SR.load_m5(); times=[x[0] for x in m5]; atr=EX.SR.atr14(m5); out=[]
 for s in EX.load_setups():
  i=EX.first_touch(m5,times,s)
  if i<0:continue
  if s['tf'] in ('M15','M30'):
   good=s['side']*(m5[i][4]-s['B'])>=0
   trigger=i if good else Q.confirm_after_bad(m5,i,s)
   if trigger<0: continue
   q=make(m5,atr,s,i,trigger,'RECENT','CLOSE_OK' if good else 'CONFIRM_BAD')
   if q: out.append(q)
  elif s['tf']=='H1':
   trigger=EX.entry_index(m5,i,s)
   if trigger<0: continue
   q=make(m5,atr,s,i,trigger,'ATR1','H1_CONFIRM')
   if q: out.append(q)
 return m5,sorted(out,key=lambda x:x['time'])

def cluster(sig,year):
 x=[s for s in sig if s['time'].year==year]; c=[]
 for s in x:
  if c and s['side']==c[-1][-1]['side'] and s['time']-c[-1][-1]['time']<=timedelta(minutes=60): c[-1].append(s)
  else:c.append([s])
 days=len(set(s['time'].date() for s in x)); return len(x),len(c),days

def main():
 m5,sig=signals(); htf=RB.load_htf(); rows=[]
 for s in sig:
  rb=RB.road_for(s,htf); risk=abs(s['entry']-s['stop']); rr=rb[0]/risk if rb and risk else 99
  b='<1' if rr<1 else '1-2' if rr<2 else '2-3' if rr<3 else '>=3'
  rows.append((s,b))
 for y in (2025,2026):
  z=[q for q in rows if q[0]['time'].year==y]; vals=[q[0]['r'] for q in z]
  raw,clu,days=cluster(sig,y)
  print('\nYEAR',y,'n',len(vals),'avgR',round(sum(vals)/len(vals),3),'pos%',round(100*sum(v>0 for v in vals)/len(vals),1),
        'raw/day',round(raw/days,2),'cluster/day',round(clu/days,2))
  for tf in ('M15','M30','H1'):
   x=[q[0]['r'] for q in z if q[0]['tf']==tf]
   if x: print(tf,'n',len(x),'avgR',round(sum(x)/len(x),3),'pos%',round(100*sum(v>0 for v in x)/len(x),1))
  for b in ('<1','1-2','2-3','>=3'):
   x=[q[0]['r'] for q in z if q[1]==b]
   if x: print('RB',b,'n',len(x),'avgR',round(sum(x)/len(x),3))
 for route in ('CLOSE_OK','CONFIRM_BAD','H1_CONFIRM'):
  x=[s['r'] for s in sig if s['route']==route and s['time'].year in (2025,2026)]
  if x: print('\nROUTE',route,'n',len(x),'avgR',round(sum(x)/len(x),3),'pos%',round(100*sum(v>0 for v in x)/len(x),1))

if __name__=='__main__': main()
