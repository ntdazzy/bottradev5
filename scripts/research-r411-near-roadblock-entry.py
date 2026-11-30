# Với roadblock 1-2R: thử chờ M5 xác nhận thay vì bỏ setup hoặc vào direct.
import importlib.util,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(name,file):
 s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
MG=imod('mgnear',ROOT/'scripts/research-r411-management.py'); RB=imod('rbnear',ROOT/'scripts/research-r411-roadblock.py')
RX=imod('rxnear',ROOT/'scripts/research-r411-roadblock-reaction.py'); EX=MG.SR and MG

def sim2(m5,k,signal,side,stop):
 return MG.SR.first_hit(m5,[x[0] for x in m5],MG.SR.atr14(m5),{'time':m5[k][0],'entry':signal,'side':side},2.0)

def main():
 m5=MG.SR.load_m5(); times=[x[0] for x in m5]; atr=MG.SR.atr14(m5); htf=RB.load_htf(); rows=[]
 for s in MG.load_setups():
  if s['tf'] not in ('M15','M30'): continue
  i=MG.first_touch(m5,times,s)
  if i<0: continue
  signal=s['B']; entry=signal+m5[i][5] if s['side']>0 else signal
  stop=RB.DCA.EX.stop_price(m5,i,i,entry,s['side'],atr,'ATR1')
  direct={'time':m5[i][0],'k':i,'tf':s['tf'],'side':s['side'],'signal':signal,'entry':entry,'stop':stop}
  rb=RB.road_for(direct,htf); R=abs(entry-stop); rr=rb[0]/R if rb and R else 99
  if not (1<=rr<2): continue
  dr=RB.DCA.EX.simulate(m5,i,signal,s['side'],stop,'FULL2')
  k=MG.entry_index(m5,i,s['side'],'ENGULF_TOUCH')
  if k<0: rows.append((s['tf'],m5[i][0].year,dr,None)); continue
  cs=m5[k][4]; centry=cs+m5[k][5] if s['side']>0 else cs
  cstop=RB.DCA.EX.stop_price(m5,i,k,centry,s['side'],atr,'ATR1')
  cr=RB.DCA.EX.simulate(m5,k,cs,s['side'],cstop,'FULL2')
  rows.append((s['tf'],m5[i][0].year,dr,cr))
 for tf in ('M15','M30'):
  print('\n'+tf)
  for y in (2025,2026):
   z=[q for q in rows if q[0]==tf and q[1]==y]
   if not z: continue
   d=[q[2] for q in z]; c=[q[3] for q in z if q[3] is not None]
   print(y,'opp',len(z),'DIRECT',round(sum(d)/len(d),3),
         'CONF_TAKEN',len(c),'take%',round(100*len(c)/len(z),1),
         'CONF_avg_taken',round(sum(c)/len(c),3) if c else 0,
         'CONF_per_opp',round(sum(c)/len(z),3) if z else 0)
if __name__=='__main__': main()
