# Causal probe-entry: vào 1/2 rủi ro tại B trước khi biết phản ứng.
# Sau khi nến M5 chạm B đóng: đóng sai phía -> thoát; đóng đúng phía -> mới thêm 1/2 ở open nến kế.
import importlib.util, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def imod(name,p):
 s=importlib.util.spec_from_file_location(name,p); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
EX=imod('exprobe',ROOT/'scripts/research-r411-exit.py')

def px_open(m5,i,side): return m5[i][1]+(m5[i][5] if side>0 else 0.0)
def px_exit_open(m5,i,side): return m5[i][1] if side>0 else m5[i][1]+m5[i][5]

def hit(m5,j,side,stop,target):
 return EX.hit_levels(m5[j],side,stop,target)

def probe_one(m5,atr,s,i,horizon=48):
 side=s['side']; spread=m5[i][5]; e1=s['B']+(spread if side>0 else 0.0)
 a=max(atr[max(0,i-1)],1e-9); stop=e1-side*a; r1=abs(e1-stop); target=e1+side*2*r1
 loss,_=hit(m5,i,side,stop,target)
 if loss: return -0.5,'TOUCH_STOP'
 good=side*(m5[i][4]-s['B'])>=0; ebar=i+1
 if ebar>=len(m5): return 0.0,'END'
 if not good:
  p=px_exit_open(m5,ebar,side); return .5*side*(p-e1)/r1,'BAD_EXIT'
 # phản ứng tốt: thêm nửa rủi ro ở open nến kế, dùng cùng stop và mục tiêu của tranche đầu.
 e2=px_open(m5,ebar,side); r2=abs(e2-stop)
 if r2<=1e-9: return .5,'NO_ADD'
 if side>0 and e2>=target: return 1.0,'GAP_TARGET'
 if side<0 and e2<=target: return 1.0,'GAP_TARGET'
 if side>0 and e2<=stop: return -0.5,'GAP_STOP'
 if side<0 and e2>=stop: return -0.5,'GAP_STOP'
 for j in range(ebar,min(len(m5),ebar+horizon)):
  l,w=hit(m5,j,side,stop,target)
  if l and w: return -1.0,'BOTH_LOSS'
  if l: return -1.0,'STOP'
  if w:
   gain2=side*(target-e2)/r2
   return .5*2.0+.5*gain2,'TARGET'
 x=m5[min(len(m5)-1,ebar+horizon-1)]; p=x[4] if side>0 else x[4]+x[5]
 return .5*side*(p-e1)/r1+.5*side*(p-e2)/r2,'TIME'

def direct_causal(m5,atr,s,i,horizon=48):
 side=s['side']; e=s['B']+(m5[i][5] if side>0 else 0.0); a=max(atr[max(0,i-1)],1e-9)
 stop=e-side*a; target=e+side*2*a
 loss,_=hit(m5,i,side,stop,target)
 if loss:return -1.0
 for j in range(i+1,min(len(m5),i+1+horizon)):
  l,w=hit(m5,j,side,stop,target)
  if l and w:return -1.0
  if l:return -1.0
  if w:return 2.0
 x=m5[min(len(m5)-1,i+horizon)]; p=x[4] if side>0 else x[4]+x[5]
 return side*(p-e)/a

def main():
 m5=EX.SR.load_m5(); times=[x[0] for x in m5]; atr=EX.SR.atr14(m5); rows=[]
 for s in EX.load_setups():
  if s['tf'] not in ('M15','M30'): continue
  i=EX.first_touch(m5,times,s)
  if i<0: continue
  base=direct_causal(m5,atr,s,i); pr,mode=probe_one(m5,atr,s,i)
  rows.append((s['tf'],s['touch'].year,base,pr,mode))
 for tf in ('M15','M30'):
  print('\n'+tf)
  for y in (2025,2026):
   z=[q for q in rows if q[0]==tf and q[1]==y]
   if not z: continue
   b=[q[2] for q in z]; p=[q[3] for q in z]
   print(y,'n',len(z),'DIRECT',round(sum(b)/len(b),3),'PROBE',round(sum(p)/len(p),3),
         'probe_pos%',round(100*sum(v>0 for v in p)/len(p),1))
 from collections import Counter
 print('\nMODES',Counter(q[4] for q in rows))

if __name__=='__main__': main()
