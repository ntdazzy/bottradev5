# Kiểm tra route v4 bằng M1 để giảm mơ hồ thứ tự bên trong nến M5.
# Chỉ khoảng dữ liệu M1 hiện có (2026-06-19 -> hiện tại), có spread từng phút.
import csv, importlib.util, sys
from bisect import bisect_left
from datetime import timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; COMMON=Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411"

def imod(name,p):
 s=importlib.util.spec_from_file_location(name,p); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
V4=imod('v4m1',ROOT/'scripts/research-r411-route-v4-probe.py'); EX=V4.EX

def load_m1():
 out=[]
 with open(COMMON/'candles_XAUUSDm_M1.csv',encoding='utf-8-sig',newline='') as f:
  for r in csv.DictReader(f,delimiter=';'):
   from datetime import datetime
   out.append((datetime.strptime(r['time'],'%Y.%m.%d %H:%M:%S'),float(r['open']),float(r['high']),float(r['low']),float(r['close']),int(r['spread'])*.001))
 return out

def hit(x,side,stop,target):
 hi=x[2]+(x[5] if side<0 else 0); lo=x[3]+(x[5] if side<0 else 0)
 return (lo<=stop if side>0 else hi>=stop),(hi>=target if side>0 else lo<=target)

def sim_probe_m1(m1,t1,m5,atr5,s,i,horizon_min=240):
 start=m5[i][0]; end=start+timedelta(minutes=5); j=bisect_left(t1,start); B=s['B']; side=s['side']; fill=-1
 while j<len(m1) and m1[j][0]<end:
  if m1[j][2]>=B>=m1[j][3]: fill=j; break
  j+=1
 if fill<0:return None
 e1=B+(m1[fill][5] if side>0 else 0); a=max(atr5[max(0,i-1)],1e-9); stop=e1-side*a; target=e1+side*2*a
 good=side*(m5[i][4]-B)>=0; add_time=m5[i+1][0] if good and i+1<len(m5) else None; added=False; e2=r2=None
 for k in range(fill,min(len(m1),fill+horizon_min)):
  if add_time and not added and m1[k][0]>=add_time:
   e2=m1[k][1]+(m1[k][5] if side>0 else 0); r2=abs(e2-stop)
   if (side>0 and e2>=target) or (side<0 and e2<=target): return 1.5,'PRE_ADD_TP'
   if (side>0 and e2<=stop) or (side<0 and e2>=stop): return -.75,'PRE_ADD_SL'
   added=True
  loss,win=hit(m1[k],side,stop,target)
  if loss and win: return (-1.0 if added else -.75),'BOTH'
  if loss: return (-1.0 if added else -.75),'STOP'
  if win:
   if not added:return 1.5,'TP_PROBE'
   return .75*2+.25*(side*(target-e2)/r2),'TP_ADD'
 x=m1[min(len(m1)-1,fill+horizon_min-1)]; px=x[4] if side>0 else x[4]+x[5]
 r=.75*side*(px-e1)/a
 if added:r+=.25*side*(px-e2)/r2
 return r,'TIME'

def sim_h1_m1(m1,t1,m5,t5,atr5,s,horizon_min=240):
 # s là signal causal của V3: entry tại open M5 sau nến xác nhận.
 j=bisect_left(t1,s['time'])
 if j>=len(m1) or t1[j]!=s['time']: return None
 i5=bisect_left(t5,s['time']); trigger=max(0,i5-1); side=s['side']
 entry=m1[j][1]+(m1[j][5] if side>0 else 0); a=max(atr5[trigger],1e-9); stop=entry-side*a; target=entry+side*2*a
 for k in range(j,min(len(m1),j+horizon_min)):
  loss,win=hit(m1[k],side,stop,target)
  if loss and win:return -1.0,'BOTH'
  if loss:return -1.0,'STOP'
  if win:return 2.0,'TP'
 x=m1[min(len(m1)-1,j+horizon_min-1)]; px=x[4] if side>0 else x[4]+x[5]
 return side*(px-entry)/a,'TIME'

def main():
 m1=load_m1(); t1=[x[0] for x in m1]; m5=EX.SR.load_m5(); t5=[x[0] for x in m5]; atr5=EX.SR.atr14(m5)
 start=t1[0]; rows=[]
 for s in EX.load_setups():
  if s['tf'] not in ('M15','M30'):continue
  i=EX.first_touch(m5,t5,s)
  if i<0 or m5[i][0]<start:continue
  q=sim_probe_m1(m1,t1,m5,atr5,s,i)
  if q:rows.append((s['tf'],q[0],q[1],m5[i][0]))
 _,v3sig=V4.V3.signals()
 for s in v3sig:
  if s['tf']!='H1' or s['time']<start:continue
  q=sim_h1_m1(m1,t1,m5,t5,atr5,s)
  if q:rows.append(('H1',q[0],q[1],s['time']))
 print('M1 range',t1[0],t1[-1],'rows',len(rows))
 for tf in ('M15','M30','H1'):
  z=[r for r in rows if r[0]==tf]; vals=[r[1] for r in z]
  if vals: print(tf,'n',len(vals),'avgR',round(sum(vals)/len(vals),3),'pos%',round(100*sum(v>0 for v in vals)/len(vals),1))
 from collections import Counter
 print('MODES',Counter(r[2] for r in rows))
 vals=[r[1] for r in rows]
 if vals: print('ALL n',len(vals),'avgR',round(sum(vals)/len(vals),3),'pos%',round(100*sum(v>0 for v in vals)/len(vals),1))

if __name__=='__main__':main()
