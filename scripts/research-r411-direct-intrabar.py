# Sửa phép thử direct tại B: tính cả dừng lỗ ngay trong nến M5 đầu tiên chạm B.
# Với tiếp cận chuẩn, nếu cực trị nến chạm vượt dừng lỗ thì lệnh chắc chắn đã thua sau khi chạm B.
import importlib.util,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(name,file):
 s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
EX=imod('ibex',ROOT/'scripts/research-r411-exit.py')

def standard_approach(m5,i,s):
 if i<1: return False
 if s['side']>0: return m5[i-1][4]>=s['B'] and m5[i][1]>=s['B']
 return m5[i-1][4]<=s['B'] and m5[i][1]<=s['B']

def direct2(m5,i,s,atr,horizon=48):
 signal=s['B']; side=s['side']; entry=signal+m5[i][5] if side>0 else signal
 stop=EX.stop_price(m5,i,i,entry,side,atr,'ATR1'); risk=abs(entry-stop); target=entry+side*2*risk
 # Chỉ tính stop trong nến chạm; target trong cùng nến không biết xảy ra trước hay sau lúc chạm.
 loss,_=EX.hit_levels(m5[i],side,stop,target)
 if loss: return -1.0
 for j in range(i+1,min(len(m5),i+1+horizon)):
  loss,win=EX.hit_levels(m5[j],side,stop,target)
  if loss and win: return -1.0
  if loss: return -1.0
  if win: return 2.0
 x=m5[min(len(m5)-1,i+horizon)]; exitp=x[4] if side>0 else x[4]+x[5]
 return side*(exitp-entry)/risk
def main():
 m5=EX.SR.load_m5(); times=[x[0] for x in m5]; atr=EX.SR.atr14(m5); rows=[]
 for s in EX.load_setups():
  if s['tf'] not in ('M15','M30'): continue
  i=EX.first_touch(m5,times,s)
  if i<0: continue
  old_signal=s['B']; entry=old_signal+m5[i][5] if s['side']>0 else old_signal
  old_stop=EX.stop_price(m5,i,i,entry,s['side'],atr,'ATR1')
  old=EX.simulate(m5,i,old_signal,s['side'],old_stop,'FULL2')
  rows.append((s,standard_approach(m5,i,s),old,direct2(m5,i,s,atr),i))
 for tf in ('M15','M30'):
  print('\n'+tf)
  for y in (2025,2026):
   z=[q for q in rows if q[0]['tf']==tf and q[0]['touch'].year==y]
   for name,cond in [('ALL',lambda q:True),('STANDARD',lambda q:q[1]),('NONSTANDARD',lambda q:not q[1])]:
    x=[q for q in z if cond(q)]
    if not x: continue
    old=sum(q[2] for q in x)/len(x); new=sum(q[3] for q in x)/len(x)
    samebar=sum(q[3]==-1 and q[2]!=-1 for q in x)
    print(y,name,'n',len(x),'old',round(old,3),'corrected',round(new,3),'samebar_new_losses',samebar)
if __name__=='__main__': main()
