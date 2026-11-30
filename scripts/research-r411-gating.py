# Đo tác động nếu dùng khoảng trống tới roadblock như bộ định tuyến, không phải bộ lọc cứng.
import importlib.util,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(name,file):
 s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
RX=imod('rxgate',ROOT/'scripts/research-r411-roadblock-reaction.py'); RB=RX.RB

def main():
 m5,times,atr,sig=RB.DCA.signals(); htf=RB.load_htf(); rows=[]
 for s in sig:
  rb=RB.road_for(s,htf); R=abs(s['entry']-s['stop']); rr=rb[0]/R if rb and R else 99
  bucket='<1' if rr<1 else '1-2' if rr<2 else '2-3' if rr<3 else '>=3'
  rows.append((s,bucket,RX.baseline2(m5,s)))
 for y in (2025,2026):
  print('\nYEAR',y)
  for tf in ('M15','M30','H1'):
   z=[q for q in rows if q[0]['tf']==tf and q[0]['time'].year==y]
   if not z: continue
   print(tf,'all',len(z),round(sum(q[2] for q in z)/len(z),3))
   for b in ('<1','1-2','2-3','>=3'):
    x=[q[2] for q in z if q[1]==b]
    if x: print(' ',b,'n',len(x),'avgR',round(sum(x)/len(x),3))
  z=[q for q in rows if q[0]['time'].year==y]; clean=[q for q in z if q[1]!='1-2']
  days=len(set(q[0]['time'].date() for q in z))
  print('COMBINED',y,'ALL n',len(z),'avgR',round(sum(q[2] for q in z)/len(z),3),'per_day',round(len(z)/days,2),
        '| NO_1-2 n',len(clean),'avgR',round(sum(q[2] for q in clean)/len(clean),3),'per_day',round(len(clean)/days,2))
if __name__=='__main__': main()
