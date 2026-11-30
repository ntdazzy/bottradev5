# Kiểm tra chất lượng nến chạm: xuyên vùng mạnh có nên cấm direct không.
import importlib.util,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(name,file):
 s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
EX=imod('tqex',ROOT/'scripts/research-r411-exit.py')

def main():
 m5=EX.SR.load_m5(); times=[x[0] for x in m5]; atr=EX.SR.atr14(m5); rows=[]
 for s in EX.load_setups():
  i=EX.first_touch(m5,times,s)
  if i<0: continue
  k=EX.entry_index(m5,i,s)
  if k<0: continue
  signal=s['B'] if s['tf']!='H1' else m5[k][4]
  entry=signal+m5[k][5] if s['side']>0 else signal
  stop=EX.stop_price(m5,i,k,entry,s['side'],atr,'ATR1')
  r=EX.simulate(m5,k,signal,s['side'],stop,'FULL2')
  a=max(atr[i],1e-9); x=m5[i]
  close_through=(x[4]<s['B'] if s['side']>0 else x[4]>s['B'])
  through=abs(x[4]-s['B'])/a if close_through else 0.0
  body=abs(x[4]-x[1])/a
  prev3=abs(m5[i-1][4]-m5[max(0,i-4)][4])/a
  incoming_wrong=(m5[i-1][4]<m5[max(0,i-4)][4] if s['side']>0 else m5[i-1][4]>m5[max(0,i-4)][4])
  rows.append((s,r,close_through,through,body,prev3,incoming_wrong))
 for tf in ('M15','M30','H1'):
  print('\n'+tf)
  for y in (2025,2026):
   z=[q for q in rows if q[0]['tf']==tf and q[0]['touch'].year==y]
   if not z: continue
   print('YEAR',y,'n',len(z),'base',round(sum(q[1] for q in z)/len(z),3))
   for name,cond in [
    ('CLOSE_OK',lambda q:not q[2]),
    ('THROUGH',lambda q:q[2]),
    ('THROUGH_GT_0.2',lambda q:q[2] and q[3]>.2),
    ('BODY_GT_0.8',lambda q:q[4]>.8),
    ('INCOMING_WRONG_GT1',lambda q:q[6] and q[5]>1.0),
    ('SAFE_DIRECT',lambda q:(not q[2]) and not(q[6] and q[5]>1.0))]:
    x=[q[1] for q in z if cond(q)]
    if x: print(name,'n',len(x),'avgR',round(sum(x)/len(x),3),'pos%',round(100*sum(v>0 for v in x)/len(x),1))
if __name__=='__main__': main()
