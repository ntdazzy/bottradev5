# H1 storyline mở rộng: có setup H1 cùng chiều đã biết TRƯỚC entry M15 gần đây.
# Causal: chỉ nhìn setup H1 có time <= M15 time.
import importlib.util,sys
from pathlib import Path
from datetime import timedelta
ROOT=Path(__file__).resolve().parents[1]
def imod(name,p):
 s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m
LW=imod('lwh1recent',ROOT/'scripts/research-r411-longwave.py')
D=imod('dh1recent',ROOT/'scripts/research-r411-dca-full.py')
SW=imod('swh1recent',ROOT/'scripts/research-r411-swing-upgrade.py')
b,atr,core=LW.build_core();bd,dc,allsig=D.build()
h1=[s for s in allsig if s['tf']=='H1']
base={id(q):LW.FR.sim_direct(b,atr,q['i'],q['B'],q['side']) for q in core}

def recent(q,hours):
 lo=q['time']-timedelta(hours=hours)
 z=[s for s in h1 if lo<=s['time']<=q['time'] and s['side']==q['side']]
 return z[-1] if z else None

def dd(vals):
 e=p=m=0.0
 for v in vals:e+=v;p=max(p,e);m=max(m,p-e)
 return m

for hours in (2,4,8,12,24):
 print('\nLOOKBACK',hours,'H')
 for y in (2023,2024,2025,2026):
  vals=[];rs=[];nwin=0
  for q in core:
   if q['year']!=y:continue
   v=base[id(q)]
   if v==2.0 and recent(q,hours):
    z=SW.runner(b,atr,q,3,4,.25,576)
    if z:
     rr=z[0];v=.75*2+.25*rr;rs.append(rr);nwin+=1
   vals.append(v)
  print(y,'avg',round(sum(vals)/len(vals),3),'DD',round(dd(vals),1),'runner',nwin,
        'runAvg',round(sum(rs)/len(rs),3) if rs else 0,'best',round(max(rs),2) if rs else 0)
