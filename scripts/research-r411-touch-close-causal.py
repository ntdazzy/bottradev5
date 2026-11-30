# Causal: chỉ biết nến M5 có giữ B sau khi nó đóng; entry tại close, không giả định vào B trước đó.
import importlib.util,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(name,file):
 s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
EX=imod('ccex',ROOT/'scripts/research-r411-exit.py')

def main():
 m5=EX.SR.load_m5(); times=[x[0] for x in m5]; atr=EX.SR.atr14(m5); rows=[]
 for s in EX.load_setups():
  if s['tf'] not in ('M15','M30'): continue
  i=EX.first_touch(m5,times,s)
  if i<0: continue
  holds=(m5[i][4]>=s['B'] if s['side']>0 else m5[i][4]<=s['B'])
  if not holds: continue
  sig=m5[i][4]; entry=sig+m5[i][5] if s['side']>0 else sig
  for sk in ('ATR1','TOUCH','RECENT'):
   stop=EX.stop_price(m5,i,i,entry,s['side'],atr,sk)
   if s['side']<0 and sk!='ATR1': stop+=m5[i][5]
   r=EX.simulate(m5,i,sig,s['side'],stop,'FULL2')
   rows.append((s,m5[i][0],sk,r))
 for tf in ('M15','M30'):
  print('\n'+tf)
  for y in (2025,2026):
   z=[q for q in rows if q[0]['tf']==tf and q[1].year==y]
   for sk in ('ATR1','TOUCH','RECENT'):
    x=[q[3] for q in z if q[2]==sk]
    if x: print(y,sk,'n',len(x),'avgR',round(sum(x)/len(x),3),'pos%',round(100*sum(v>0 for v in x)/len(x),1))
if __name__=='__main__': main()
