# Đo mức SnR sau khi flip: flip nhanh liên tiếp có phải nhiễu hơn flip ổn định không.
# Offline, không giao dịch. Phân loại chỉ dùng dữ liệu đã biết tại thời điểm flip.
import importlib.util, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
COMMON=Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411"

def imod(name,p):
 s=importlib.util.spec_from_file_location(name,p); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
M=imod('mapflip',ROOT/'scripts/research-r411-map.py')

def zones_for(tf,b,atr):
 z=M.detect_swings(tf,b,atr,3,12,1.5)
 z+=M.detect_clusters(tf,b,atr,3)
 z+=M.detect_rare(tf,b,atr,.25,.60)
 return z

def touch(z,x): return x.h>=z.bottom and x.l<=z.top

def outcome(b,atr,z,touch_i,role,horizon=12):
 a=max(atr[max(0,touch_i-1)],1e-9); e=z.level; stop=e-role*a; target=e+role*2*a
 for j in range(touch_i,min(len(b),touch_i+horizon)):
  x=b[j]; loss=(x.l<=stop if role>0 else x.h>=stop); win=(x.h>=target if role>0 else x.l<=target)
  if loss and win:return -1.0
  if loss:return -1.0
  if win:return 2.0
 return 0.0

def collect(tf,b,atr,zs,max_age=1200):
 rows=[]
 for z in zs:
  role=z.role; flips=[]; stop=min(len(b),z.known+max_age+1)
  pending=None
  for j in range(z.known+1,stop):
   x=b[j]
   crossed=(role>0 and x.c<z.level) or (role<0 and x.c>z.level)
   if crossed:
    role=-role; prev_gap=(j-flips[-1]) if flips else 9999
    recent6=sum(1 for q in flips if j-q<=6); recent12=sum(1 for q in flips if j-q<=12)
    flips.append(j); pending=(j,role,prev_gap,recent6,recent12)
    continue
   if pending and j>pending[0] and touch(z,x):
    fi,rr,gap,r6,r12=pending; val=outcome(b,atr,z,j,rr)
    rows.append({'tf':tf,'family':z.family,'flip':fi,'touch':j,'gap':gap,'r6':r6,'r12':r12,'r':val})
    pending=None
 return rows

def bucket(g):
 if g<=2:return '<=2'
 if g<=5:return '3-5'
 if g<=12:return '6-12'
 if g<=30:return '13-30'
 return '>30/first'

def report(rows):
 for tf in ('M30','H1','H4','D1'):
  z=[r for r in rows if r['tf']==tf]
  if not z:continue
  print('\n'+tf,'n',len(z))
  for k in ('<=2','3-5','6-12','13-30','>30/first'):
   x=[r['r'] for r in z if bucket(r['gap'])==k]
   if x: print(k,'n',len(x),'avgR',round(sum(x)/len(x),3),'win2R%',round(100*sum(v==2 for v in x)/len(x),1))
 print('\nALL rapid-vs-stable')
 for name,fn in [('RAPID',lambda r:r['gap']<=5 or r['r6']>=1),('STABLE',lambda r:r['gap']>12 and r['r6']==0)]:
  x=[r['r'] for r in rows if fn(r)]
  if x:print(name,'n',len(x),'avgR',round(sum(x)/len(x),3),'win2R%',round(100*sum(v==2 for v in x)/len(x),1))
 for fam in ('SWING','CLUSTER','CLASSIC','GAP','DOJI'):
  x=[r['r'] for r in rows if r['family'].startswith(fam)]
  if x:print(fam,'n',len(x),'avgR',round(sum(x)/len(x),3))

def main():
 rows=[]
 for tf in ('M30','H1','H4','D1'):
  b=M.load_bars(COMMON/f'candles_XAUUSDm_{tf}.csv',6000); atr=M.wilder_atr(b); zs=zones_for(tf,b,atr)
  q=collect(tf,b,atr,zs); rows+=q; print('done',tf,len(q))
 report(rows)

if __name__=='__main__':main()
