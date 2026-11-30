# Stress test chi phí thêm cho route v4 ngoài spread đã có trong dữ liệu.
# extra = bội số spread tại lúc vào, quy đổi sang R; không thay thế test real-tick.
import importlib.util, sys
from bisect import bisect_left
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def imod(name,p):
 s=importlib.util.spec_from_file_location(name,p); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
V4=imod('v4cost',ROOT/'scripts/research-r411-route-v4-probe.py')

def main():
 m5,sig=V4.signals(); times=[x[0] for x in m5]; rows=[]
 for s in sig:
  i=bisect_left(times,s['time']); spread=m5[min(i,len(m5)-1)][5]; risk=max(abs(s['entry']-s['stop']),1e-9)
  rows.append((s,spread/risk))
 for y in (2025,2026):
  z=[q for q in rows if q[0]['time'].year==y]
  print('\nYEAR',y,'n',len(z),'avg spread/R',round(sum(q[1] for q in z)/len(z),4))
  for mult in (0,.25,.5,1,2):
   x=[q[0]['r']-mult*q[1] for q in z]
   print('extra',mult,'xspread avgR',round(sum(x)/len(x),3),'pos%',round(100*sum(v>0 for v in x)/len(x),1))

if __name__=='__main__':main()
