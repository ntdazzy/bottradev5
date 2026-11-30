# Ghep phanh thi truong xau + runner linh dong, khong TP R co dinh.
import importlib.util,sys
from collections import deque
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(n,f):
 s=importlib.util.spec_from_file_location(n,f);m=importlib.util.module_from_spec(s);sys.modules[n]=m;s.loader.exec_module(m);return m
LW=imod('lwgd',ROOT/'scripts/research-r411-longwave.py');AR=imod('argd',ROOT/'scripts/research-r411-dynamic-atr-runner.py')
b,atr,core=LW.build_core();base={id(q):LW.FR.sim_direct(b,atr,q['i'],q['B'],q['side']) for q in core}
h=deque(maxlen=20); vals={y:[] for y in (2023,2024,2025,2026)}
for q in core:
 rate=sum(h)/len(h) if len(h)>=10 else None; cautious=rate is not None and rate>=.5; scale=.5 if cautious else 1.0
 v=base[id(q)]; cond=q['road_r']>=3 and q['burst']>=1.3
 if v==2.0 and cond:
  z=AR.runner(b,atr,q,4.0,2.5,576)
  if z:v=.9*2+.1*z[0]
 vals[q['year']].append(v*scale); h.append(1 if q['through'] else 0)
for y,z in vals.items():print(y,'n',len(z),'avg',round(sum(z)/len(z),3),'DD',round(AR.dd(z),1))
