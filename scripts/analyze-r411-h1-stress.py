import csv,importlib.util,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
P=Path.home()/'AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411'
def imod(name,p):
 s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m
LW=imod('lwh1stress',ROOT/'scripts/research-r411-longwave.py')
D=imod('dh1stress',ROOT/'scripts/research-r411-dca-full.py')
b,atr,core=LW.build_core();bd,dc,allsig=D.build()
q26=[q for q in core if q['year']==2026 and q['time'].date().isoformat()>='2026-01-05']
qm={str(i+1):q for i,q in enumerate(q26)}
def h1_before(q,k):
 for s in allsig:
  if s['time']<=q['time']:continue
  if s['time']>b[k][0]:break
  if s['tf']=='H1' and s['side']==q['side']:return True
 return False
files=['base','d250','d500','s002','s005','d250s002','d500s005']
for tag in files:
 fn=P/f'swing_h1stress_{tag}.csv'
 with open(fn,encoding='utf-8-sig',newline='') as f: rr={r['id']:r for r in csv.DictReader(f,delimiter=';')}
 vals=[];g=[];basevals=[]
 for i,r in rr.items():
  if r['status'] in ('missing','missing_bars') or i not in qm:continue
  q=qm[i];base=float(r['base_r']);basevals.append(base);v=base
  k=LW.first2_alive(b,q,48)
  if base==2.0 and k>=0 and h1_before(q,k):
   v=.75*2+.25*float(r['runner_r'])
   g.append((i,float(r['runner_r']),float(r['peak_r'])))
  vals.append(v)
 print(tag,'n',len(vals),'base',round(sum(basevals)/len(basevals),3),'system',round(sum(vals)/len(vals),3),'gated',len(g),'runners',g)
