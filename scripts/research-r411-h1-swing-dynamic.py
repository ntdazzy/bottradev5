# Chỉ nâng M15 scalp thành swing nếu H1 cùng chiều xuất hiện trước khi đạt 2R.
import importlib.util,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(name,p):
 s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m
LW=imod('lwh1dyn',ROOT/'scripts/research-r411-longwave.py')
SW=imod('swh1dyn',ROOT/'scripts/research-r411-swing-upgrade.py')
D=imod('dh1dyn',ROOT/'scripts/research-r411-dca-full.py')
b,atr,core=LW.build_core(); bd,dc,allsig=D.build()

def h1_before(q,k2):
 t0=q['time']; t2=b[k2][0]
 for s in allsig:
  if s['time']<=t0:continue
  if s['time']>t2:break
  if s['tf']=='H1' and s['side']==q['side']:return True
 return False

base={id(q):LW.FR.sim_direct(b,atr,q['i'],q['B'],q['side']) for q in core}
cache={}
for q in core:
 k=LW.first2_alive(b,q,48); z=None
 if k>=0 and h1_before(q,k): z=SW.runner(b,atr,q,3,4,.25,576)
 cache[id(q)]=(k,z)
for frac in (.10,.15,.20,.25):
 print('\nFRAC',frac)
 for y in (2023,2024,2025,2026):
  vals=[]; rs=[]
  for q in core:
   if q['year']!=y:continue
   v=base[id(q)]; k,z=cache[id(q)]
   if v==2.0 and z is not None:
    rr=z[0];v=(1-frac)*2+frac*rr;rs.append(rr)
   vals.append(v)
  print(y,'n',len(vals),'avg',round(sum(vals)/len(vals),3),'DD',round(LW.maxdd(vals),1),
        'h1run',len(rs),'runAvg',round(sum(rs)/len(rs),3) if rs else 0,
        'best',round(max(rs),2) if rs else 0)
