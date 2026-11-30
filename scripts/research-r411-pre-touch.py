# Nghiên cứu tín hiệu có thể biết TRƯỚC khi M5 chạm B.
# Mục tiêu: phát hiện giá lao quá mạnh vào vùng mà không dùng close tương lai.
import importlib.util,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(name,file):
 s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
EX=imod('preex',ROOT/'scripts/research-r411-exit.py')

def features(m5,atr,i,s):
 a=max(atr[i-1],1e-9); side=s['side']; p=m5[i-1]
 pressure=-side*(m5[i-1][4]-m5[max(0,i-4)][4])/a
 body=-side*(p[4]-p[1])/a
 dist=abs(m5[i-1][4]-s['B'])/a
 consec=0
 for j in range(i-1,max(-1,i-5),-1):
  move=-side*(m5[j][4]-m5[j][1])
  if move>0: consec+=1
  else: break
 open_through=(m5[i][1]<s['B'] if side>0 else m5[i][1]>s['B'])
 return pressure,body,dist,consec,open_through

def main():
 m5=EX.SR.load_m5(); times=[x[0] for x in m5]; atr=EX.SR.atr14(m5); rows=[]
 for s in EX.load_setups():
  if s['tf'] not in ('M15','M30'): continue
  i=EX.first_touch(m5,times,s)
  if i<4: continue
  signal=s['B']; entry=signal+m5[i][5] if s['side']>0 else signal
  stop=EX.stop_price(m5,i,i,entry,s['side'],atr,'ATR1')
  r=EX.simulate(m5,i,signal,s['side'],stop,'FULL2')
  rows.append((s,r,*features(m5,atr,i,s)))
 for tf in ('M15','M30'):
  print('\n'+tf)
  for y in (2025,2026):
   z=[q for q in rows if q[0]['tf']==tf and q[0]['touch'].year==y]
   print('YEAR',y,'n',len(z),'base',round(sum(q[1] for q in z)/len(z),3))
   tests=[
    ('PRESS_LT_0.5',lambda q:q[2]<.5),
    ('PRESS_0.5_1',lambda q:.5<=q[2]<1.0),
    ('PRESS_1_1.5',lambda q:1.0<=q[2]<1.5),
    ('PRESS_GE_1.5',lambda q:q[2]>=1.5),
    ('LAST_BODY_GE_0.6',lambda q:q[3]>=.6),
    ('CONSEC_GE_2',lambda q:q[5]>=2),
    ('DIST_GT_0.8',lambda q:q[4]>.8),
    ('OPEN_THROUGH',lambda q:q[6]),
    ('CALM',lambda q:q[2]<1.0 and q[3]<.6 and q[5]<2),
    ('FAST',lambda q:q[2]>=1.0 or q[3]>=.6 or q[5]>=2)]
   for name,cond in tests:
    x=[q[1] for q in z if cond(q)]
    if x: print(name,'n',len(x),'avgR',round(sum(x)/len(x),3),'pos%',round(100*sum(v>0 for v in x)/len(x),1))
if __name__=='__main__': main()
