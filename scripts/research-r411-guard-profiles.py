# Compare soft risk guard profiles on unchanged M15 core.
import importlib.util,sys
from collections import deque
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(n,p):
 s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);sys.modules[n]=m;s.loader.exec_module(m);return m
LW=imod('lwgp',ROOT/'scripts/research-r411-longwave.py')
b,atr,core=LW.build_core();base={id(q):LW.FR.sim_direct(b,atr,q['i'],q['B'],q['side']) for q in core}
def dd(v):
 e=p=m=0.0
 for x in v:e+=x;p=max(p,e);m=max(m,p-e)
 return m
profiles={'100/90/80':(.9,.8),'100/85/70':(.85,.7),'100/80/60':(.8,.6),'100/95/85':(.95,.85)}
for name,(mid,hi) in profiles.items():
 h=deque(maxlen=20);vals={y:[] for y in (2023,2024,2025,2026)}
 for q in core:
  rate=sum(h)/len(h) if len(h)>=10 else 0
  sc=1 if rate<.5 else (mid if rate<.6 else hi)
  vals[q['year']].append(base[id(q)]*sc);h.append(1 if q['through'] else 0)
 print('\n',name)
 for y,z in vals.items():print(y,round(sum(z)/len(z),3),round(dd(z),1))
