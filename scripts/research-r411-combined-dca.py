import importlib.util,sys
from collections import deque
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(name,p):
 s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m
R=imod('rlcd',ROOT/'scripts/research-r411-longwave.py'); D=imod('rdcd',ROOT/'scripts/research-r411-dca-full.py')
b,atr,core=R.build_core(); bd,dc,allsig=D.build(); pairs=D.find_adds(bd,dc,allsig,60,('M30',))
pmap={(a['touch'],a['side'],round(a['B'],3)):s for a,s in pairs}; hist=deque(maxlen=20); rows=[]
for q in core:
 base=R.FR.sim_direct(b,atr,q['i'],q['B'],q['side']);k=R.first2_alive(b,q,48);raw=base
 if k>=0 and q['road_r']>=3 and q['burst']>=1.3:raw=.75*2+.25*R.runner_fixed(b,q,8,288)
 cautious=len(hist)>=10 and sum(hist)/len(hist)>=.50; key=(q['time'],q['side'],round(q['B'],3)); add=pmap.get(key)
 total=raw*(.5 if cautious else 1.0)+(.25*add['r'] if add and not cautious else 0.0)
 rows.append((q['year'],total,add is not None and not cautious,cautious));hist.append(1 if q['through'] else 0)
for y in (2023,2024,2025,2026):
 z=[r for yy,r,a,c in rows if yy==y];eq=pk=dd=0
 for v in z:eq+=v;pk=max(pk,eq);dd=max(dd,pk-eq)
 print(y,'n',len(z),'avg',round(eq/len(z),3),'DD',round(dd,1),'DCA',sum(a for yy,r,a,c in rows if yy==y))
