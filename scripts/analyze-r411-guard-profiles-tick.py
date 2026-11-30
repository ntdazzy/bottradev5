# Tick comparison of soft guard profiles on 2026 M15 core.
import csv,importlib.util,sys
from collections import deque
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];P=Path.home()/'AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411'
def imod(n,p):
 s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);sys.modules[n]=m;s.loader.exec_module(m);return m
LW=imod('lwgt',ROOT/'scripts/research-r411-longwave.py')
b,atr,core=LW.build_core();q26=[q for q in core if q['year']==2026 and q['time'].date().isoformat()>='2026-01-05'];qm={str(i+1):q for i,q in enumerate(q26)}
def dd(v):
 e=p=m=0.0
 for x in v:e+=x;p=max(p,e);m=max(m,p-e)
 return m
def scales(mid,hi):
 h=deque(maxlen=20);m={}
 for q in core:
  r=sum(h)/len(h) if len(h)>=10 else 0;sc=1 if r<.5 else (mid if r<.6 else hi)
  m[(q['time'],q['side'],round(q['B'],3))]=sc;h.append(1 if q['through'] else 0)
 return m
profiles={'90/80':scales(.9,.8),'85/70':scales(.85,.7),'80/60':scales(.8,.6)}
for fn in ('swing_h1stress_base.csv','swing_h1stress_d500s005.csv'):
 with open(P/fn,encoding='utf-8-sig',newline='') as f:rr={r['id']:r for r in csv.DictReader(f,delimiter=';')}
 base=[float(r['base_r']) for i,r in rr.items() if r['status']!='missing' and i in qm]
 print('\n',fn,'BASE',round(sum(base)/len(base),3),round(dd(base),1))
 for name,sm in profiles.items():
  vals=[]
  for i,r in rr.items():
   if r['status']=='missing' or i not in qm:continue
   q=qm[i];sc=sm[(q['time'],q['side'],round(q['B'],3))]
   vals.append(float(r['base_r'])*sc)
  print(name,round(sum(vals)/len(vals),3),round(dd(vals),1))
