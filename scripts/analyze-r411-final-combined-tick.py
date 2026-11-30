# Final tick integration: soft guard + H1-gated runner; DCA reported separately if primary tick exists.
import csv,importlib.util,sys
from collections import deque
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];P=Path.home()/'AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411'
def imod(name,p):
 s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m
LW=imod('lwft',ROOT/'scripts/research-r411-longwave.py')
D=imod('dft',ROOT/'scripts/research-r411-dca-full.py')
b,atr,core=LW.build_core();bd,dc,allsig=D.build();h1=[s for s in allsig if s['tf']=='H1']
q26=[q for q in core if q['year']==2026 and q['time'].date().isoformat()>='2026-01-05'];qm={str(i+1):q for i,q in enumerate(q26)}
# Build causal soft-guard state across full 2023-2026 history.
h=deque(maxlen=20);scale={}
for q in core:
 rate=sum(h)/len(h) if len(h)>=10 else 0.0
 scale[(q['time'],q['side'],round(q['B'],3))]=1.0 if rate<.50 else (.90 if rate<.60 else .80)
 h.append(1 if q['through'] else 0)
def h1_before(q,k):
 return any(q['time']<s['time']<=b[k][0] and s['tf']=='H1' and s['side']==q['side'] for s in h1)
def dd(vals):
 e=p=m=0.0
 for v in vals:e+=v;p=max(p,e);m=max(m,p-e)
 return m
files=['swing_h1stress_base.csv','swing_h1stress_d250.csv','swing_h1stress_d500.csv',
       'swing_h1stress_s002.csv','swing_h1stress_s005.csv','swing_h1stress_d250s002.csv','swing_h1stress_d500s005.csv']
for fn in files:
 with open(P/fn,encoding='utf-8-sig',newline='') as f:rr={r['id']:r for r in csv.DictReader(f,delimiter=';')}
 base=[];final=[];gated=scaled=0
 for i,r in rr.items():
  if r['status']=='missing' or i not in qm:continue
  q=qm[i];br=float(r['base_r']);v=br;sc=scale[(q['time'],q['side'],round(q['B'],3))]
  k=LW.first2_alive(b,q,48)
  if br==2.0 and sc==1.0 and k>=0 and h1_before(q,k):
   v=.75*2+.25*float(r['runner_r']);gated+=1
  base.append(br);final.append(v*sc);scaled+=sc<1.0
 print(fn,'n',len(final),'base',round(sum(base)/len(base),3),'final',round(sum(final)/len(final),3),
       'DD',round(dd(final),1),'scaled',scaled,'H1',gated)
