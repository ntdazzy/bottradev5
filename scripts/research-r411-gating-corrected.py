# Đo lại roadblock sau khi sửa direct: tính dừng lỗ ngay trong nến M5 chạm B.
import importlib.util,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(name,file):
 s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
IB=imod('gcib',ROOT/'scripts/research-r411-direct-intrabar.py')
RB=imod('gcrb',ROOT/'scripts/research-r411-roadblock.py')

def corrected(m5,atr,s):
 if s['tf']=='H1': return s['r']
 pseudo={'B':s['signal'],'side':s['side']}
 return IB.direct2(m5,s['k'],pseudo,atr)

def main():
 m5,times,atr,sig=RB.DCA.signals(); htf=RB.load_htf(); rows=[]
 for s in sig:
  rb=RB.road_for(s,htf); risk=abs(s['entry']-s['stop']); rr=rb[0]/risk if rb and risk else 99
  bucket='<1' if rr<1 else '1-2' if rr<2 else '2-3' if rr<3 else '>=3'
  rows.append((s,bucket,corrected(m5,atr,s)))
 for y in (2025,2026):
  print('\nYEAR',y)
  z=[q for q in rows if q[0]['time'].year==y]
  for tf in ('M15','M30','H1'):
   a=[q for q in z if q[0]['tf']==tf]
   print(tf,'n',len(a),'avgR',round(sum(q[2] for q in a)/len(a),3))
   for b in ('<1','1-2','2-3','>=3'):
    x=[q[2] for q in a if q[1]==b]
    if x: print(' ',b,'n',len(x),'avgR',round(sum(x)/len(x),3))
  clean=[q for q in z if q[1]!='1-2']
  print('COMBINED ALL n',len(z),'avgR',round(sum(q[2] for q in z)/len(z),3),
        '| NO_1-2 n',len(clean),'avgR',round(sum(q[2] for q in clean)/len(clean),3))
if __name__=='__main__': main()
