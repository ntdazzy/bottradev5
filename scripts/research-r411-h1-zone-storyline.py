# H1 storyline bằng vùng H1 đã tồn tại tại setup M15 ban đầu.
import csv,importlib.util,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(name,p):
 s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m
LW=imod('lwh1zone',ROOT/'scripts/research-r411-longwave.py')
EV=ROOT/'local/r411-confluence-full-m5/events.csv'

def post2(b,q,k,target=8,h=288):
 e=LW.entry_of(b,q);R=q['atr'];side=q['side'];t=e+side*target*R
 for j in range(k+1,min(len(b),q['i']+h)):
  hi=LW.px_hi(b,j,side);lo=LW.px_lo(b,j,side)
  if (lo<=e if side>0 else hi>=e):return 0.0
  if (hi>=t if side>0 else lo<=t):return float(target)
 x=b[min(len(b)-1,q['i']+h)];p=x[4]+(x[5] if side<0 else 0.0)
 return max(0.0,side*(p-e)/R)

emap={}
with open(EV,encoding='utf-8-sig',newline='') as f:
 for r in csv.DictReader(f):
  if r['tf']!='M15' or r['tp']!='2.0':continue
  side=1 if r['side']=='BUY' else -1
  emap[(LW.FR.dt(r['touch']),side,round(float(r['B']),3))]=r

b,atr,core=LW.build_core();rows=[];miss=0
for q in core:
 k=LW.first2_alive(b,q,48)
 if k<0:continue
 r=emap.get((q['time'],q['side'],round(q['B'],3)))
 if not r:miss+=1;continue
 m=r['matches'].split('|') if r['matches'] else []
 rows.append({'q':q,'y':q['year'],'r8':post2(b,q,k,8),'m':m})
print('rows',len(rows),'miss',miss)
conds=[
 ('H1_ANY',lambda x:any(s.startswith('H1:') for s in x['m'])),
 ('H1_STRUCT',lambda x:any(s.startswith(('H1:SWING_','H1:CLUSTER_')) for s in x['m'])),
 ('H1_RARE',lambda x:any(s.startswith(('H1:GAP_','H1:DOJI_','H1:CLASSIC_')) for s in x['m'])),
 ('H1_PLUS_H4',lambda x:any(s.startswith('H1:') for s in x['m']) and any(s.startswith('H4:') for s in x['m'])),
 ('H1_PLUS_D1',lambda x:any(s.startswith('H1:') for s in x['m']) and any(s.startswith('D1:') for s in x['m'])),
 ('H1_MULTI',lambda x:sum(s.startswith('H1:') for s in x['m'])>=2),
]
for name,fn in conds:
 print('\n'+name)
 for y in (2023,2024,2025,2026):
  z=[r for r in rows if r['y']==y and fn(r)]
  if not z:print(y,'n 0');continue
  hit=sum(r['r8']==8 for r in z);avg=sum(r['r8'] for r in z)/len(z)
  print(y,'n',len(z),'hit8%',round(100*hit/len(z),1),'avgR8',round(avg,3))
