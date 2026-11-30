# Grid causal cho entry chia 2 phần ở B: phần thăm dò + phần xác nhận.
# Mục tiêu: xem chia vốn có giảm nhiễu mà không mất giá đẹp hay không.
import importlib.util, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def imod(name,p):
 s=importlib.util.spec_from_file_location(name,p); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
P=imod('pgrid',ROOT/'scripts/research-r411-probe.py'); EX=P.EX

def finish_single(m5,start,side,stop,target,entry,risk,horizon,frac):
 for j in range(start,min(len(m5),start+horizon)):
  l,w=P.hit(m5,j,side,stop,target)
  if l and w:return -frac
  if l:return -frac
  if w:return 2.0*frac
 x=m5[min(len(m5)-1,start+horizon-1)]; px=x[4] if side>0 else x[4]+x[5]
 return frac*side*(px-entry)/risk

def sim(m5,atr,s,i,frac=.5,bad='EXIT',max_add=.5,horizon=48):
 side=s['side']; e1=s['B']+(m5[i][5] if side>0 else 0.0)
 a=max(atr[max(0,i-1)],1e-9); stop=e1-side*a; target=e1+side*2*a
 l,w=P.hit(m5,i,side,stop,target)
 if l and w:return -frac,'TOUCH_BOTH'
 if l:return -frac,'TOUCH_STOP'
 if w:return 2*frac,'TOUCH_TP'
 good=side*(m5[i][4]-s['B'])>=0; nxt=i+1
 if nxt>=len(m5):return 0.0,'END'
 if not good:
  if bad=='HOLD': return finish_single(m5,nxt,side,stop,target,e1,a,horizon,frac),'BAD_HOLD'
  px=P.px_exit_open(m5,nxt,side); r=frac*side*(px-e1)/a
  return max(-frac,min(2*frac,r)),'BAD_EXIT'
 e2=P.px_open(m5,nxt,side); dist=side*(e2-e1)/a
 if dist>max_add:
  return finish_single(m5,nxt,side,stop,target,e1,a,horizon,frac),'GOOD_NOADD'
 r2=abs(e2-stop)
 if r2<=1e-9:return finish_single(m5,nxt,side,stop,target,e1,a,horizon,frac),'NOADD'
 if side>0 and e2>=target:return 2*frac,'OPEN_ABOVE_TP'
 if side<0 and e2<=target:return 2*frac,'OPEN_ABOVE_TP'
 if side>0 and e2<=stop:return -frac,'OPEN_BELOW_SL'
 if side<0 and e2>=stop:return -frac,'OPEN_BELOW_SL'
 add=1-frac
 for j in range(nxt,min(len(m5),nxt+horizon)):
  loss,win=P.hit(m5,j,side,stop,target)
  if loss and win:return -1.0,'ADD_BOTH'
  if loss:return -1.0,'ADD_STOP'
  if win:
   radd=side*(target-e2)/r2
   return frac*2.0+add*radd,'ADD_TP'
 x=m5[min(len(m5)-1,nxt+horizon-1)]; px=x[4] if side>0 else x[4]+x[5]
 return frac*side*(px-e1)/a+add*side*(px-e2)/r2,'ADD_TIME'

def main():
 m5=EX.SR.load_m5(); times=[x[0] for x in m5]; atr=EX.SR.atr14(m5); setups=[]
 for s in EX.load_setups():
  if s['tf'] not in ('M15','M30'):continue
  i=EX.first_touch(m5,times,s)
  if i>=0:setups.append((s,i))
 for frac in (.25,.4,.5,.6,.75):
  for bad in ('EXIT','HOLD'):
   for mad in (.25,.5,.75,99):
    print('\nCFG',frac,bad,mad)
    for y in (2025,2026):
     vals=[]; count=0
     for s,i in setups:
      if s['touch'].year!=y:continue
      r,_=sim(m5,atr,s,i,frac,bad,mad); vals.append(r); count+=1
     if vals: print(y,'n',count,'avgR',round(sum(vals)/len(vals),3),'pos%',round(100*sum(v>0 for v in vals)/len(vals),1))

if __name__=='__main__':main()
