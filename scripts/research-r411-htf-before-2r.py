# M30/H1 xác nhận trong lúc lệnh M15 đang chạy, trước khi đạt 2R.
# Dùng xác nhận đó để đánh giá khả năng tiếp diễn sau 2R.
import importlib.util,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(name,p):
 s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m
D=imod('db2',ROOT/'scripts/research-r411-dca-full.py')

def hit2(b,a,h=96):
 for j in range(a['k'],min(len(b),a['k']+h)):
  hi=b[j][2]+(b[j][5] if a['side']<0 else 0.0);lo=b[j][3]+(b[j][5] if a['side']<0 else 0.0)
  if (lo<=a['stop'] if a['side']>0 else hi>=a['stop']):return -1
  if (hi>=a['target'] if a['side']>0 else lo<=a['target']):return j
 return -1

def post2(b,a,k2,target,h=288):
 e=a['entry'];R=a['risk'];side=a['side'];t=e+side*target*R
 for j in range(k2+1,min(len(b),a['k']+h)):
  hi=b[j][2]+(b[j][5] if side<0 else 0.0);lo=b[j][3]+(b[j][5] if side<0 else 0.0)
  if (lo<=e if side>0 else hi>=e):return 0.0
  if (hi>=t if side>0 else lo<=t):return float(target)
 x=b[min(len(b)-1,a['k']+h)];p=x[4]+(x[5] if side<0 else 0.0)
 return max(0.0,side*(p-e)/R)

b,core,allsig=D.build(); rows=[]
for a in core:
 if a['r']!=2.0:continue
 k2=hit2(b,a)
 if k2<0:continue
 t2=b[k2][0]
 conf=[]
 for s in allsig:
  if s['time']<=a['time']:continue
  if s['time']>t2:break
  if s['tf'] in ('M30','H1') and s['side']==a['side']:conf.append(s)
 rows.append((a,k2,conf))
print('base2',len(rows),'confirmed',sum(bool(c) for a,k,c in rows))
for y in (2023,2024,2025,2026):
 z=[x for x in rows if x[0]['time'].year==y]
 print('\nYEAR',y,'wins',len(z))
 for label,fn in [
  ('NO_HTF',lambda c:not c),
  ('ANY_HTF',lambda c:bool(c)),
  ('M30',lambda c:any(s['tf']=='M30' for s in c)),
  ('H1',lambda c:any(s['tf']=='H1' for s in c))]:
  q=[x for x in z if fn(x[2])]
  if not q:continue
  print(label,'n',len(q),end=' ')
  for target in (3,5,8,10):
   vals=[post2(b,a,k,target) for a,k,c in q]
   hit=sum(v==float(target) for v in vals)
   print('T'+str(target),round(100*hit/len(vals),1),end='% ')
  print()
print('\nHYBRID 75/25 target8')
for y in (2023,2024,2025,2026):
 for label,fn in [('ANY',lambda c:bool(c)),('M30',lambda c:any(s['tf']=='M30' for s in c)),('H1',lambda c:any(s['tf']=='H1' for s in c))]:
  vals=[]
  for a,k,c in rows:
   if a['time'].year!=y:continue
   v=2.0
   if fn(c):v=1.5+.25*post2(b,a,k,8)
   vals.append(v)
  print(y,label,round(sum(vals)/len(vals),3),end=' | ')
 print()
