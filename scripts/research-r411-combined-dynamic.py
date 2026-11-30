# Ghep route M15 + phanh thi truong + runner swing linh dong + DCA M30.
import importlib.util,sys
from collections import deque
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(name,p):
 s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m
LW=imod('lwcombo2',ROOT/'scripts/research-r411-longwave.py')
SW=imod('swcombo2',ROOT/'scripts/research-r411-swing-upgrade.py')
D=imod('dcombo2',ROOT/'scripts/research-r411-dca-full.py')
b,atr,core=LW.build_core();bd,dc,allsig=D.build();pairs=D.find_adds(bd,dc,allsig,60,('M30',))
pmap={(a['touch'],a['side'],round(a['B'],3)):s for a,s in pairs}
hist=deque(maxlen=20);rows=[]
for q in core:
 base=LW.FR.sim_direct(b,atr,q['i'],q['B'],q['side']);raw=base
 if base==2.0 and q['road_r']>=3 and q['burst']>=1.3:
  z=SW.runner(b,atr,q,3,4,.25,576)
  if z: raw=.75*2+.25*z[0]
 cautious=len(hist)>=10 and sum(hist)/len(hist)>=.50
 key=(q['time'],q['side'],round(q['B'],3));add=pmap.get(key)
 total=raw*(.5 if cautious else 1.0)+(.25*add['r'] if add and not cautious else 0.0)
 rows.append((q['year'],total,cautious,add is not None and not cautious))
 hist.append(1 if q['through'] else 0)
for y in (2023,2024,2025,2026):
 z=[r for yy,r,c,a in rows if yy==y];eq=pk=dd=0.0
 for v in z:eq+=v;pk=max(pk,eq);dd=max(dd,pk-eq)
 print(y,'n',len(z),'avg',round(eq/len(z),3),'DD',round(dd,1),'caut',sum(c for yy,r,c,a in rows if yy==y),'DCA',sum(a for yy,r,c,a in rows if yy==y))
