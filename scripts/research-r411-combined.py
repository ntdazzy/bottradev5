import importlib.util,sys
from collections import deque
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
s=importlib.util.spec_from_file_location('rlcomb',ROOT/'scripts/research-r411-longwave.py');R=importlib.util.module_from_spec(s);sys.modules['rlcomb']=R;s.loader.exec_module(R)
b,atr,core=R.build_core(); hist=deque(maxlen=20); rows=[]
for q in core:
    base=R.FR.sim_direct(b,atr,q['i'],q['B'],q['side']); k=R.first2_alive(b,q,48); raw=base
    long_ok=k>=0 and q['road_r']>=3 and q['burst']>=1.3
    if long_ok: raw=.75*2+.25*R.runner_fixed(b,q,8,288)
    cautious=len(hist)>=10 and sum(hist)/len(hist)>=.50
    rows.append((q['year'],raw*(.5 if cautious else 1),long_ok,cautious))
    hist.append(1 if q['through'] else 0)
for y in (2023,2024,2025,2026):
    z=[r for yy,r,l,c in rows if yy==y]; eq=pk=dd=0.0
    for v in z:eq+=v;pk=max(pk,eq);dd=max(dd,pk-eq)
    print(y,'n',len(z),'avg',round(eq/len(z),3),'DD',round(dd,1),
          'runner_n',sum(l for yy,r,l,c in rows if yy==y),'caut_n',sum(c for yy,r,l,c in rows if yy==y))
