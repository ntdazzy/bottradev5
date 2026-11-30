# Tìm bộ lọc causal cho M30 continuation sau M15 scalp thắng.
import importlib.util,sys
from pathlib import Path
from datetime import timedelta
ROOT=Path(__file__).resolve().parents[1]
def imod(name,p):
 s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m
D=imod('dcf',ROOT/'scripts/research-r411-dca-full.py')

def hit2(b,a,h=96):
 for j in range(a['k'],min(len(b),a['k']+h)):
  hi=b[j][2]+(b[j][5] if a['side']<0 else 0.0); lo=b[j][3]+(b[j][5] if a['side']<0 else 0.0)
  if (lo<=a['stop'] if a['side']>0 else hi>=a['stop']): return -1
  if (hi>=a['target'] if a['side']>0 else lo<=a['target']): return j
 return -1

b,core,allsig=D.build(); times=[x[0] for x in b]; atr=D.FR.atr14(b); htf=D.RB.load_htf()
rows=[]
for a in core:
 if a['r']!=2.0: continue
 k2=hit2(b,a)
 if k2<0: continue
 t2=b[k2][0]+timedelta(minutes=5); end=t2+timedelta(hours=8)
 cand=[]
 for s in allsig:
  if s['time']<=t2: continue
  if s['time']>end: break
  if s['tf'] not in ('M30','H1'): continue
  cand.append(s)
 first=cand[0] if cand else None
 same=next((s for s in cand if s['side']==a['side'] and s['tf']=='M30'),None)
 if not same: continue
 feat=D.FR.feat(b,atr,same['k'],same['side'])
 rb=D.RB.road_for({'time':same['touch'],'entry':same['B'],'side':same['side']},htf)
 rr=rb[0]/max(atr[same['k']],1e-9) if rb else 99.0
 pull=a['side']*(a['target']-same['entry'])/max(a['risk'],1e-9)
 rows.append({'y':a['time'].year,'a':a,'s':same,'firstsame':bool(first and first is same),
              'pull':pull,'burst':feat[3] if feat else 0,'road':rr,'dt':(same['time']-t2).total_seconds()/60})
print('rows',len(rows))
conds=[
 ('ALL',lambda x:True),
 ('FIRST_SAME',lambda x:x['firstsame']),
 ('PULL25',lambda x:x['pull']>=.25),
 ('PULL50',lambda x:x['pull']>=.50),
 ('PULL75',lambda x:x['pull']>=.75),
 ('BURST11',lambda x:x['burst']>=1.1),
 ('BURST13',lambda x:x['burst']>=1.3),
 ('ROAD3',lambda x:x['road']>=3),
 ('FIRST+P50',lambda x:x['firstsame'] and x['pull']>=.5),
 ('FIRST+B11',lambda x:x['firstsame'] and x['burst']>=1.1),
 ('P50+B11',lambda x:x['pull']>=.5 and x['burst']>=1.1),
 ('P50+R3',lambda x:x['pull']>=.5 and x['road']>=3),
 ('FIRST+P50+R3',lambda x:x['firstsame'] and x['pull']>=.5 and x['road']>=3),
 ('FIRST+P50+B11',lambda x:x['firstsame'] and x['pull']>=.5 and x['burst']>=1.1),
]
for name,fn in conds:
 print('\n'+name)
 ok=True
 for y in (2023,2024,2025,2026):
  z=[x for x in rows if x['y']==y and fn(x)]; rs=[x['s']['r'] for x in z]
  print(y,'n',len(z),'avg',round(sum(rs)/len(rs),3) if rs else 0,
        'win%',round(100*sum(r==2.0 for r in rs)/len(rs),1) if rs else 0,
        'pull',round(sum(x['pull'] for x in z)/len(z),2) if z else 0)
