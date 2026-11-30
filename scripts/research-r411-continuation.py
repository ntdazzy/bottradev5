# Test giữ runner khi roadblock đã bị phá và xuất hiện setup 411 chất lượng cao tiếp diễn.
import importlib.util,sys
from datetime import timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(name,file):
 s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
RX=imod('rrxcont',ROOT/'scripts/research-r411-roadblock-reaction.py'); RB=RX.RB; EX=RX.EX

def hit2_index(m5,s,horizon=72):
 entry,stop,side=s['entry'],s['stop'],s['side']; R=abs(entry-stop); t2=entry+side*2*R
 for j in range(s['k']+1,min(len(m5),s['k']+1+horizon)):
  if RX.hit_stop(m5[j],side,stop): return j,'L'
  if RX.hit_target(m5[j],side,t2): return j,'W'
 return min(len(m5)-1,s['k']+horizon),'T'

def first_rb_touch(m5,s,level,end):
 for j in range(s['k']+1,end+1):
  if (m5[j][2]>=level if s['side']>0 else m5[j][3]<=level): return j
 return -1

def close_broke(m5,a,b,side,level,R):
 return any(side*(RX.px_close(m5[j],side)-level)>=.03*R for j in range(a,b+1))

def runner(m5,s,target_r,part=False,horizon=96):
 entry,stop,side=s['entry'],s['stop'],s['side']; R=abs(entry-stop)
 t2=entry+side*2*R; tgt=entry+side*target_r*R; partial=False
 end=min(len(m5),s['k']+1+horizon)
 for j in range(s['k']+1,end):
  curstop=entry if partial else stop
  if RX.hit_stop(m5[j],side,curstop): return 1.5 if partial else -1.0
  if part and not partial and RX.hit_target(m5[j],side,t2): partial=True; continue
  if RX.hit_target(m5[j],side,tgt): return (1.5+.25*target_r) if part else target_r
 x=m5[end-1]; floating=side*(RX.px_close(x,side)-entry)/R
 return (1.5+.25*floating) if partial else floating

def main():
 m5,times,atr,sig=RB.DCA.signals(); htf=RB.load_htf(); cases=[]
 for n,s in enumerate(sig):
  rb=RB.road_for(s,htf)
  if not rb: continue
  R=abs(s['entry']-s['stop']); rr=rb[0]/R if R else 99
  if not (.7<=rr<2.2): continue
  end,state=hit2_index(m5,s)
  touch=first_rb_touch(m5,s,rb[2],end)
  if touch<0 or state=='L': continue
  cont=None
  for q in sig[n+1:]:
   if q['time']-m5[touch][0]>timedelta(minutes=60): break
   if q['k']<=touch or q['k']>=end or q['side']!=s['side']: continue
   if close_broke(m5,touch,q['k'],s['side'],rb[2],R): cont=q; break
  if cont:
   cases.append((s,rr,runner(m5,s,3,False),runner(m5,s,3,True),runner(m5,s,4,True)))
 for tf in ('M15','M30','H1'):
  print('\n'+tf)
  for y in (2025,2026):
   x=[q for q in cases if q[0]['tf']==tf and q[0]['time'].year==y]
   if not x: continue
   b=[RX.baseline2(m5,q[0]) for q in x]; f3=[q[2] for q in x]; p3=[q[3] for q in x]; p4=[q[4] for q in x]
   print(y,'n',len(x),'FULL2',round(sum(b)/len(b),3),'FULL3',round(sum(f3)/len(f3),3),
         '75%@2+25%@3',round(sum(p3)/len(p3),3),'75%@2+25%@4',round(sum(p4)/len(p4),3))
 print('cases',sum(1 for q in cases if q[0]['tf']==tf))
if __name__=='__main__': main()
