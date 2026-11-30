# Final research integration: M15 scalp + soft guard + M30 DCA + H1 swing gate.
# Research only. No orders, no production rule changes.
import importlib.util,sys
from collections import deque
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(name,p):
 s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m
LW=imod('lwfinal',ROOT/'scripts/research-r411-longwave.py')
D=imod('dfinal',ROOT/'scripts/research-r411-dca-full.py')
SW=imod('swfinal',ROOT/'scripts/research-r411-swing-upgrade.py')
b,atr,core=LW.build_core();bd,dc,allsig=D.build()
h1=[s for s in allsig if s['tf']=='H1']
pairs=D.find_adds(bd,dc,allsig,60,('M30',))
pmap={(a['touch'],a['side'],round(a['B'],3)):s for a,s in pairs}
base={id(q):LW.FR.sim_direct(b,atr,q['i'],q['B'],q['side']) for q in core}
def h1_before_2r(q,k2):
 t0=q['time'];t2=b[k2][0]
 return any(t0<s['time']<=t2 and s['side']==q['side'] for s in h1)
def dd(vals):
 e=p=m=0.0
 for v in vals:e+=v;p=max(p,e);m=max(m,p-e)
 return m
def run(h1_normal_only=True,dca=True):
 hist=deque(maxlen=20);rows=[];ngate=ndca=0
 for q in core:
  rate=sum(hist)/len(hist) if len(hist)>=10 else 0.0
  scale=1.0 if rate<.50 else (.90 if rate<.60 else .80)
  v=base[id(q)];k2=LW.first2_alive(b,q,48)
  gate=False
  if v==2.0 and k2>=0 and h1_before_2r(q,k2):
   gate=(scale==1.0) if h1_normal_only else True
  if gate:
   z=SW.runner(b,atr,q,3,4,.25,576)
   if z:v=.75*2+.25*z[0];ngate+=1
  total=v*scale
  key=(q['time'],q['side'],round(q['B'],3));add=pmap.get(key)
  if dca and add is not None and scale==1.0:
   total+=.25*add['r'];ndca+=1
  rows.append((q['year'],total,scale,gate,add is not None and scale==1.0))
  hist.append(1 if q['through'] else 0)
 return rows,ngate,ndca
for normal_only in (True,False):
 rows,ng,nd=run(normal_only,True)
 print('\nH1_NORMAL_ONLY',normal_only,'h1gate',ng,'dca',nd)
 for y in (2023,2024,2025,2026):
  z=[r for yy,r,s,g,a in rows if yy==y]
  print(y,'n',len(z),'avg',round(sum(z)/len(z),3),'DD',round(dd(z),1),
        'scaled%',round(100*sum(s<1 for yy,r,s,g,a in rows if yy==y)/len(z),1),
        'H1',sum(g for yy,r,s,g,a in rows if yy==y),'DCA',sum(a for yy,r,s,g,a in rows if yy==y))
