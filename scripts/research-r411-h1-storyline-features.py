# Mở rộng H1 storyline bằng dữ liệu H1 đã đóng trước thời điểm M15 entry.
# Mục tiêu: tìm gate causal cho khả năng tiếp diễn sau khi M15 đã đạt 2R.
import csv,importlib.util,sys,statistics
from bisect import bisect_right
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
COMMON=Path.home()/'AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411'
def imod(name,p):
 s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m
LW=imod('lwh1sf',ROOT/'scripts/research-r411-longwave.py')

def load(tf):
 out=[]
 with open(COMMON/f'candles_XAUUSDm_{tf}.csv',encoding='utf-8-sig',newline='') as f:
  for r in csv.DictReader(f,delimiter=';'):
   out.append((LW.FR.dt(r['time']),float(r['open']),float(r['high']),float(r['low']),float(r['close'])))
 return out

def atr14(b):
 out=[];tr=[]
 for i,x in enumerate(b):
  p=b[i-1][4] if i else x[4];v=max(x[2]-x[3],abs(x[2]-p),abs(x[3]-p));tr.append(v)
  out.append(sum(tr)/len(tr) if i<14 else (out[-1]*13+v)/14)
 return out

def h1feat(h1,times,atr,t,side):
 # dùng cây H1 đã đóng trước thời điểm t
 i=bisect_right(times,t)-2
 if i<24:return None
 dif=sum(abs(h1[z][4]-h1[z-1][4]) for z in range(i-5,i+1))
 mom6=side*(h1[i][4]-h1[i-6][4])/max(atr[i],1e-9)
 mom12=side*(h1[i][4]-h1[i-12][4])/max(atr[i],1e-9)
 eff6=abs(h1[i][4]-h1[i-6][4])/max(dif,1e-9)
 closepos=(h1[i][4]-h1[i][3])/max(h1[i][2]-h1[i][3],1e-9)
 closepos=closepos if side>0 else 1-closepos
 hh=side*(h1[i][2]-max(x[2] for x in h1[i-6:i]))/max(atr[i],1e-9)
 ll=side*(h1[i][3]-min(x[3] for x in h1[i-6:i]))/max(atr[i],1e-9)
 return mom6,mom12,eff6,closepos,hh,ll

def post2(b,q,k2,target=8,h=288):
 e=LW.entry_of(b,q);R=q['atr'];side=q['side'];t=e+side*target*R
 for j in range(k2+1,min(len(b),q['i']+h)):
  hi=LW.px_hi(b,j,side);lo=LW.px_lo(b,j,side)
  if (lo<=e if side>0 else hi>=e):return 0.0
  if (hi>=t if side>0 else lo<=t):return float(target)
 x=b[min(len(b)-1,q['i']+h)];p=x[4]+(x[5] if side<0 else 0.0)
 return max(0.0,side*(p-e)/R)
def main():
 b,atr,core=LW.build_core();h1=load('H1');ht=[x[0] for x in h1];ha=atr14(h1);rows=[]
 for q in core:
  k=LW.first2_alive(b,q,48)
  if k<0:continue
  f=h1feat(h1,ht,ha,q['time'],q['side'])
  if not f:continue
  rows.append({'q':q,'y':q['year'],'r8':post2(b,q,k,8),'f':f})
 print('rows',len(rows))
 conds=[
  ('M6>0',lambda r:r['f'][0]>0),('M6>.5',lambda r:r['f'][0]>.5),('M6>1',lambda r:r['f'][0]>1),
  ('M12>0',lambda r:r['f'][1]>0),('M12>.5',lambda r:r['f'][1]>.5),('M12>1',lambda r:r['f'][1]>1),
  ('M6+M12',lambda r:r['f'][0]>0 and r['f'][1]>0),
  ('EFF>.35',lambda r:r['f'][2]>.35),('CLOSE>.6',lambda r:r['f'][3]>.6),
  ('M6+EFF',lambda r:r['f'][0]>0 and r['f'][2]>.35),
  ('M6+M12+EFF',lambda r:r['f'][0]>0 and r['f'][1]>0 and r['f'][2]>.35),
  ('M6+M12+CLOSE',lambda r:r['f'][0]>0 and r['f'][1]>0 and r['f'][3]>.6),
 ]
 for name,fn in conds:
  print('\n'+name)
  for y in (2023,2024,2025,2026):
   z=[r for r in rows if r['y']==y and fn(r)]
   if not z: print(y,'n 0');continue
   hit=sum(r['r8']==8.0 for r in z)
   avg=sum(r['r8'] for r in z)/len(z)
   print(y,'n',len(z),'hit8%',round(100*hit/len(z),1),'avgR8',round(avg,3))
if __name__=='__main__':main()
