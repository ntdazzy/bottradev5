# Roadblock 1-2R: kiểm tra có nên chỉ giữ cơ hội khi xuất hiện setup 411 thứ hai đẹp hơn.
import importlib.util,sys
from datetime import timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(name,file):
 s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
RB=imod('rbsecond',ROOT/'scripts/research-r411-roadblock.py'); D=RB.DCA

def main():
 m5,times,atr,sig=D.signals(); htf=RB.load_htf(); rows=[]
 for n,a in enumerate(sig):
  rb=RB.road_for(a,htf); R=abs(a['entry']-a['stop']); rr=rb[0]/R if rb and R else 99
  if not (1<=rr<2): continue
  bsel=None
  for b in sig[n+1:]:
   if b['time']-a['time']>timedelta(minutes=60): break
   if b['side']!=a['side'] or not D.alive_to(m5,a,b): continue
   better=b['entry']<a['entry'] if a['side']>0 else b['entry']>a['entry']
   if better: bsel=b; break
  if bsel: rows.append((a,bsel,.5*a['r']+.5*bsel['r']))
 for y in (2025,2026):
  x=[q for q in rows if q[0]['time'].year==y]
  if not x: continue
  f=[q[0]['r'] for q in x]; s=[q[1]['r'] for q in x]; b=[q[2] for q in x]
  print(y,'n',len(x),'FIRST',round(sum(f)/len(f),3),'SECOND',round(sum(s)/len(s),3),'BASKET',round(sum(b)/len(b),3),'pos%',round(100*sum(v>0 for v in b)/len(b),1))
if __name__=='__main__': main()
