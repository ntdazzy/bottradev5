# Route mới: M15/M30 direct chỉ khi M5 chạm KHÔNG đóng xuyên B; xuyên thì thử reclaim 2 nến.
import importlib.util,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(name,file):
 s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
EX=imod('trex',ROOT/'scripts/research-r411-exit.py')

def main():
 m5=EX.SR.load_m5(); times=[x[0] for x in m5]; atr=EX.SR.atr14(m5); rows=[]
 for s in EX.load_setups():
  i=EX.first_touch(m5,times,s)
  if i<0: continue
  if s['tf']=='H1':
   k=EX.entry_index(m5,i,s)
   if k<0: continue
   sig=m5[k][4]; entry=sig+m5[k][5] if s['side']>0 else sig
   stop=EX.stop_price(m5,i,k,entry,s['side'],atr,'ATR1'); r=EX.simulate(m5,k,sig,s['side'],stop,'FULL2'); route='H1_CONFIRM'
  else:
   through=(m5[i][4]<s['B'] if s['side']>0 else m5[i][4]>s['B'])
   if not through:
    k=i; sig=s['B']; entry=sig+m5[k][5] if s['side']>0 else sig; stop=EX.stop_price(m5,i,k,entry,s['side'],atr,'ATR1'); r=EX.simulate(m5,k,sig,s['side'],stop,'FULL2'); route='DIRECT_OK'
   else:
    k=-1
    for j in range(i+1,min(len(m5),i+3)):
     if (m5[j][4]>s['B'] if s['side']>0 else m5[j][4]<s['B']): k=j; break
    if k<0: continue
    sig=m5[k][4]; entry=sig+m5[k][5] if s['side']>0 else sig; stop=EX.stop_price(m5,i,k,entry,s['side'],atr,'RECENT');
    if s['side']<0: stop+=m5[k][5]
    r=EX.simulate(m5,k,sig,s['side'],stop,'FULL2'); route='RECLAIM2'
  rows.append((s,m5[k][0],r,route))
 for y in (2025,2026):
  z=[q for q in rows if q[1].year==y]
  print('\nYEAR',y,'n',len(z),'avgR',round(sum(q[2] for q in z)/len(z),3))
  for tf in ('M15','M30','H1'):
   x=[q for q in z if q[0]['tf']==tf]
   if x: print(tf,'n',len(x),'avgR',round(sum(q[2] for q in x)/len(x),3))
  for route in ('DIRECT_OK','RECLAIM2','H1_CONFIRM'):
   x=[q for q in z if q[3]==route]
   if x: print(route,'n',len(x),'avgR',round(sum(q[2] for q in x)/len(x),3))
if __name__=='__main__': main()
