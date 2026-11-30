# Đo lại DCA sau khi sửa lỗi bỏ sót dừng lỗ trong chính nến M5 chạm B.
import importlib.util,sys
from datetime import timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(name,file):
 s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
IB=imod('dcib',ROOT/'scripts/research-r411-direct-intrabar.py')
DCA=imod('dcb',ROOT/'scripts/research-r411-dca.py')

def cr(m5,atr,s):
 if s['tf']=='H1': return s['r']
 return IB.direct2(m5,s['k'],{'B':s['signal'],'side':s['side']},atr)
def alive_corrected(m5,a,b):
 if a['tf']!='H1':
  target=a['entry']+a['side']*2*abs(a['entry']-a['stop'])
  loss,_=DCA.EX.hit_levels(m5[a['k']],a['side'],a['stop'],target)
  if loss: return False
 return DCA.alive_to(m5,a,b)

def main():
 m5,times,atr,sig=DCA.signals(); pairs=[]
 for n,a in enumerate(sig):
  bsel=None
  for b in sig[n+1:]:
   if b['time']-a['time']>timedelta(minutes=60): break
   if b['time']<=a['time'] or b['side']!=a['side']: continue
   better=b['entry']<a['entry'] if a['side']>0 else b['entry']>a['entry']
   if better and alive_corrected(m5,a,b): bsel=b; break
  if bsel:
   ar,br=cr(m5,atr,a),cr(m5,atr,bsel); pairs.append((a,bsel,ar,br,.5*ar+.5*br))
 for y in (2025,2026):
  x=[p for p in pairs if p[0]['time'].year==y]
  if not x: continue
  print(y,'n',len(x),'firstR',round(sum(p[2] for p in x)/len(x),3),'secondR',round(sum(p[3] for p in x)/len(x),3),
        'basketR',round(sum(p[4] for p in x)/len(x),3),'basket_pos%',round(100*sum(p[4]>0 for p in x)/len(x),1))
if __name__=='__main__': main()
