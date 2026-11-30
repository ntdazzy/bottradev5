# Nếu nến M5 chạm đóng xuyên B: bỏ direct hay chờ reclaim B rồi vào?
import importlib.util,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(name,file):
 s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
EX=imod('rcex',ROOT/'scripts/research-r411-exit.py')

def main():
 m5=EX.SR.load_m5(); times=[x[0] for x in m5]; atr=EX.SR.atr14(m5); rows=[]
 for s in EX.load_setups():
  if s['tf'] not in ('M15','M30'): continue
  i=EX.first_touch(m5,times,s)
  if i<0: continue
  close_through=(m5[i][4]<s['B'] if s['side']>0 else m5[i][4]>s['B'])
  if not close_through: continue
  direct_signal=s['B']; de=direct_signal+m5[i][5] if s['side']>0 else direct_signal
  ds=EX.stop_price(m5,i,i,de,s['side'],atr,'ATR1'); dr=EX.simulate(m5,i,direct_signal,s['side'],ds,'FULL2')
  for wait in (2,3,4,6):
   k=-1
   for j in range(i+1,min(len(m5),i+1+wait)):
    reclaim=(m5[j][4]>s['B'] if s['side']>0 else m5[j][4]<s['B'])
    if reclaim: k=j; break
   if k<0: rows.append((s,wait,dr,None)); continue
   sig=m5[k][4]; entry=sig+m5[k][5] if s['side']>0 else sig
   stop=EX.stop_price(m5,i,k,entry,s['side'],atr,'RECENT')
   if s['side']<0: stop+=m5[k][5]
   rr=EX.simulate(m5,k,sig,s['side'],stop,'FULL2')
   rows.append((s,wait,dr,rr))
 for tf in ('M15','M30'):
  print('\n'+tf)
  for y in (2025,2026):
   z=[q for q in rows if q[0]['tf']==tf and q[0]['touch'].year==y]
   if not z: continue
   base=[q[2] for q in z if q[1]==2]
   print('YEAR',y,'through_n',len(base),'DIRECT',round(sum(base)/len(base),3))
   for wait in (2,3,4,6):
    q=[x for x in z if x[1]==wait]; taken=[x[3] for x in q if x[3] is not None]
    if taken:
     print('RECLAIM',wait,'taken',len(taken),'take%',round(100*len(taken)/len(q),1),'avgR',round(sum(taken)/len(taken),3),'per_all',round(sum(taken)/len(q),3))
if __name__=='__main__': main()
