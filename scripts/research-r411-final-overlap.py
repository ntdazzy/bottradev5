# Test one-core-trade-at-a-time on M15 final core.
import importlib.util,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(n,p):
 s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);sys.modules[n]=m;s.loader.exec_module(m);return m
LW=imod('lwover',ROOT/'scripts/research-r411-longwave.py')
b,atr,core=LW.build_core()
def exit_i(q,h=48):
 side=q['side'];entry=LW.entry_of(b,q);risk=q['atr'];stop=entry-side*risk;tgt=entry+side*2*risk
 for j in range(q['i'],min(len(b),q['i']+1+h)):
  hi=LW.px_hi(b,j,side);lo=LW.px_lo(b,j,side)
  if (lo<=stop if side>0 else hi>=stop):return j,-1.0
  if j>q['i'] and (hi>=tgt if side>0 else lo<=tgt):return j,2.0
 j=min(len(b)-1,q['i']+h);px=b[j][4]+(b[j][5] if side<0 else 0)
 return j,side*(px-entry)/risk
def dd(v):
 e=p=m=0.0
 for x in v:e+=x;p=max(p,e);m=max(m,p-e)
 return m
for y in (2023,2024,2025,2026):
 z=[q for q in core if q['year']==y]
 allv=[exit_i(q)[1] for q in z]
 kept=[];last_exit=-1
 for q in z:
  if q['i']<=last_exit:continue
  e,v=exit_i(q);kept.append(v);last_exit=e
 print(y,'ALL',len(allv),round(sum(allv)/len(allv),3),round(dd(allv),1),
       'ONE',len(kept),round(sum(kept)/len(kept),3),round(dd(kept),1))
