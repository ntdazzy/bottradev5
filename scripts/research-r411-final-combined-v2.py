# Final stack v2: M15 scalp + 100/85/70 guard + optional M30 DCA + H1 swing gate.
import importlib.util,sys
from collections import deque
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(n,p):
 s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);sys.modules[n]=m;s.loader.exec_module(m);return m
LW=imod('lwf2',ROOT/'scripts/research-r411-longwave.py');D=imod('df2',ROOT/'scripts/research-r411-dca-full.py');SW=imod('swf2',ROOT/'scripts/research-r411-swing-upgrade.py')
b,atr,core=LW.build_core();bd,dc,allsig=D.build();h1=[s for s in allsig if s['tf']=='H1']
pairs=D.find_adds(bd,dc,allsig,60,('M30',));pmap={(a['touch'],a['side'],round(a['B'],3)):s for a,s in pairs}
base={id(q):LW.FR.sim_direct(b,atr,q['i'],q['B'],q['side']) for q in core}
def h1gate(q,k):return any(q['time']<s['time']<=b[k][0] and s['side']==q['side'] for s in h1)
def dd(v):
 e=p=m=0.0
 for x in v:e+=x;p=max(p,e);m=max(m,p-e)
 return m
hist=deque(maxlen=20);rows=[]
for q in core:
 rate=sum(hist)/len(hist) if len(hist)>=10 else 0.0
 sc=1.0 if rate<.50 else (.85 if rate<.60 else .70)
 v=base[id(q)];k=LW.first2_alive(b,q,48);hg=False
 if v==2.0 and sc==1.0 and k>=0 and h1gate(q,k):
  z=SW.runner(b,atr,q,3,4,.25,576)
  if z:v=.75*2+.25*z[0];hg=True
 total=v*sc;add=pmap.get((q['time'],q['side'],round(q['B'],3)));da=False
 if add is not None and sc==1.0:total+=.25*add['r'];da=True
 rows.append((q['year'],total,sc,hg,da));hist.append(1 if q['through'] else 0)
for y in (2023,2024,2025,2026):
 z=[r for yy,r,s,h,d in rows if yy==y]
 print(y,'n',len(z),'avg',round(sum(z)/len(z),3),'DD',round(dd(z),1),
       'scaled%',round(100*sum(s<1 for yy,r,s,h,d in rows if yy==y)/len(z),1),
       'H1',sum(h for yy,r,s,h,d in rows if yy==y),'DCA',sum(d for yy,r,s,h,d in rows if yy==y))
