# DCA v4: chỉ thêm khi có setup chất lượng cao thứ 2 cùng chiều, giá tốt hơn, lệnh đầu chưa sai.
# Mỗi setup dùng 50% ngân sách rủi ro của basket; không martingale.
import importlib.util, sys
from datetime import timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def imod(name,p):
 s=importlib.util.spec_from_file_location(name,p); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
V4=imod('v4dca',ROOT/'scripts/research-r411-route-v4-probe.py')

def alive(m5,a,b):
 for j in range(a['k'],min(len(m5),b['k']+1)):
  hi=m5[j][2]+(m5[j][5] if a['side']<0 else 0); lo=m5[j][3]+(m5[j][5] if a['side']<0 else 0)
  if a['side']>0 and lo<=a['stop']:return False
  if a['side']<0 and hi>=a['stop']:return False
 return True

def pairs():
 m5,sig=V4.signals(); out=[]; used=set()
 for i,a in enumerate(sig):
  if i in used:continue
  for j in range(i+1,len(sig)):
   b=sig[j]
   if b['time']-a['time']>timedelta(minutes=60):break
   if b['side']!=a['side']:continue
   better=b['entry']<a['entry'] if a['side']>0 else b['entry']>a['entry']
   if better and alive(m5,a,b):
    out.append((a,b,.5*a['r']+.5*b['r'])); used.add(i); used.add(j); break
 return out

def main():
 ps=pairs()
 for y in (2025,2026):
  z=[p for p in ps if p[0]['time'].year==y]
  if not z:continue
  a=[p[0]['r'] for p in z]; b=[p[1]['r'] for p in z]; basket=[p[2] for p in z]
  print(y,'n',len(z),'first',round(sum(a)/len(a),3),'second',round(sum(b)/len(b),3),
        'basket',round(sum(basket)/len(basket),3),'basket_pos%',round(100*sum(v>0 for v in basket)/len(basket),1))
  from collections import Counter
  print(' pairs',Counter((p[0]['tf'],p[1]['tf']) for p in z).most_common())
 print('ALL',len(ps))

if __name__=='__main__':main()
