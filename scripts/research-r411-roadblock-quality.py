# Phân tích roadblock gần theo khung và số lần đã bị test trước entry.
import importlib.util,sys
from bisect import bisect_left
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(name,file):
 s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
RX=imod('rxrbq',ROOT/'scripts/research-r411-roadblock-reaction.py'); RB=RX.RB; MAP=RB.MAP

def detail(sig,htf,n=3,look=120):
 best=None
 for tf,(b,times) in htf.items():
  end=bisect_left(times,sig['time']); start=max(n,end-look)
  for p in range(start,max(start,end-n)):
   known=p+n
   if known>=end: continue
   if sig['side']>0 and MAP.pivot_high(b,p,n) and b[p].h>sig['entry']: level=b[p].h
   elif sig['side']<0 and MAP.pivot_low(b,p,n) and b[p].l<sig['entry']: level=b[p].l
   else: continue
   if any((x.c>level if sig['side']>0 else x.c<level) for x in b[known+1:end]): continue
   touches=sum(1 for x in b[known+1:end] if x.h>=level>=x.l)
   q=(abs(level-sig['entry']),tf,level,touches,end-known)
   if best is None or q[0]<best[0]: best=q
 return best

def main():
 m5,times,atr,sig=RB.DCA.signals(); htf=RB.load_htf(); rows=[]
 for s in sig:
  d=detail(s,htf); R=abs(s['entry']-s['stop']); rr=d[0]/R if d and R else 99
  if not d or rr>=2: continue
  fresh='UNTESTED' if d[3]==0 else 'TESTED'
  rows.append((s,rr,d[1],fresh,RX.baseline2(m5,s)))
 for y in (2025,2026):
  print('\nYEAR',y)
  for bucket,cond in [('<1',lambda q:q[1]<1),('1-2',lambda q:1<=q[1]<2)]:
   z=[q for q in rows if q[0]['time'].year==y and cond(q)]
   if not z: continue
   print(bucket,'n',len(z),'avgR',round(sum(q[4] for q in z)/len(z),3))
   for tf in ('H1','H4','D1'):
    for fr in ('UNTESTED','TESTED'):
     x=[q[4] for q in z if q[2]==tf and q[3]==fr]
     if x: print(' ',tf,fr,'n',len(x),'avgR',round(sum(x)/len(x),3))
if __name__=='__main__': main()
