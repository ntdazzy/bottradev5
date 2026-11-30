# Test: scalp chốt 75% ở 2R, giữ 25% runner tới 3R nếu phía trước còn >=3R.
import importlib.util,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(name,file):
 s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
R=imod('runnerbase',ROOT/'scripts/research-r411-runner.py'); RB=R.RB; EX=R.EX

def scalp_runner(m5,s,horizon=72):
 entry=s['entry']; stop=s['stop']; side=s['side']; risk=abs(entry-stop)
 t2=entry+side*2*risk; t3=entry+side*3*risk; partial=False
 for j in range(s['k']+1,min(len(m5),s['k']+1+horizon)):
  curstop=entry if partial else stop
  loss,win3=EX.hit_levels(m5[j],side,curstop,t3)
  if loss: return 1.5 if partial else -1.0
  if not partial:
   _,win2=EX.hit_levels(m5[j],side,stop,t2)
   if win2: partial=True; continue
  elif win3: return 2.25
 x=m5[min(len(m5)-1,s['k']+horizon)]; exitp=x[4] if side>0 else x[4]+x[5]
 return (1.5+.25*side*(exitp-entry)/risk) if partial else side*(exitp-entry)/risk

def main():
 m5,times,atr,sig=RB.DCA.signals(); htf=RB.load_htf(); rows=[]
 for s in sig:
  rb=RB.road_for(s,htf); risk=abs(s['entry']-s['stop']); rr=rb[0]/risk if rb and risk else 99
  if rr<3: continue
  rows.append((s,scalp_runner(m5,s)))
 for tf in ('M15','M30','H1'):
  print('\n'+tf)
  for y in (2025,2026):
   x=[q for q in rows if q[0]['tf']==tf and q[0]['time'].year==y]
   if not x: continue
   r2=[q[0]['r'] for q in x]; sr=[q[1] for q in x]
   print(y,'n',len(x),'full2',round(sum(r2)/len(r2),3),'75%@2R+25%@3R',round(sum(sr)/len(sr),3))
if __name__=='__main__': main()
