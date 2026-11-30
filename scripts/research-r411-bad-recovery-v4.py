# Với touch M5 đóng sai phía B: không add. Thử thoát hòa khi đã đi ngược sâu rồi hồi về entry.
# Causal: chỉ cho thoát hòa từ nến sau khi điều kiện "đã đi ngược đủ sâu" được biết.
import importlib.util, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def imod(name,p):
 s=importlib.util.spec_from_file_location(name,p); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
P=imod('pbadrec',ROOT/'scripts/research-r411-probe.py'); EX=P.EX

def sim_bad(m5,atr,s,i,thr=None,horizon=48):
 side=s['side']; e=s['B']+(m5[i][5] if side>0 else 0); a=max(atr[max(0,i-1)],1e-9); stop=e-side*a; target=e+side*2*a; frac=.75
 l,w=P.hit(m5,i,side,stop,target)
 if l and w:return -frac
 if l:return -frac
 if w:return 2*frac
 # touch bar đóng sai phía đã được xác nhận ở close i.
 adverse=((e-m5[i][3])/a if side>0 else (m5[i][2]-e)/a)
 armed=(thr is not None and adverse>=thr)
 for j in range(i+1,min(len(m5),i+1+horizon)):
  l,w=P.hit(m5,j,side,stop,target)
  if l and w:return -frac
  if l:return -frac
  if w:return 2*frac
  if armed:
   back=(m5[j][2]>=e if side>0 else m5[j][3]<=e)
   if back:return 0.0
  if thr is not None:
   adv=((e-m5[j][3])/a if side>0 else (m5[j][2]-e)/a)
   if adv>=thr:armed=True
 x=m5[min(len(m5)-1,i+horizon)]; px=x[4] if side>0 else x[4]+x[5]
 return frac*side*(px-e)/a

def main():
 m5=EX.SR.load_m5(); times=[x[0] for x in m5]; atr=EX.SR.atr14(m5); bad=[]
 for s in EX.load_setups():
  if s['tf'] not in ('M15','M30'):continue
  i=EX.first_touch(m5,times,s)
  if i<0:continue
  if s['side']*(m5[i][4]-s['B'])<0:bad.append((s,i))
 for tf in ('M15','M30'):
  print('\n'+tf)
  for y in (2025,2026):
   z=[q for q in bad if q[0]['tf']==tf and q[0]['touch'].year==y]
   if not z:continue
   for thr in (None,.4,.5,.6,.75):
    x=[sim_bad(m5,atr,s,i,thr) for s,i in z]
    name='HOLD' if thr is None else 'BE'+str(thr)
    print(y,name,'n',len(x),'avgR',round(sum(x)/len(x),3),'nonloss%',round(100*sum(v>=0 for v in x)/len(x),1))

if __name__=='__main__':main()
