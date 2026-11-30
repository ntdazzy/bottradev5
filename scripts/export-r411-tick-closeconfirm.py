# Xuất route: chờ nến M5 chạm B đóng vẫn giữ vùng, rồi vào ở tick đầu nến kế.
import csv,importlib.util,sys
from datetime import timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
COMMON=Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411"
def imod(name,file):
 s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s)
 sys.modules[name]=m; s.loader.exec_module(m); return m
V3=imod('ccv3',ROOT/'scripts/research-r411-route-v3.py'); RB=V3.RB
m5,times,atr,sig=RB.DCA.signals(); htf=RB.load_htf(); rows=[]
for s in sig:
 if s['time'].year!=2026 or s['tf'] not in ('M15','M30') or not V3.standard(m5,s): continue
 rb=RB.road_for(s,htf); risk=abs(s['entry']-s['stop']); rr=rb[0]/risk if rb and risk else 99
 if 1<=rr<2 or s['k']+1>=len(m5): continue
 k=s['k']; holds=m5[k][4]>=s['signal'] if s['side']>0 else m5[k][4]<=s['signal']
 if not holds: continue
 start=k+1; end_i=min(len(m5)-1,start+48); end_time=m5[end_i][0]+timedelta(minutes=5)
 rows.append({'id':len(rows)+1,'tf':s['tf'],'bar_time':m5[start][0].strftime('%Y.%m.%d %H:%M:%S'),
  'end_time':end_time.strftime('%Y.%m.%d %H:%M:%S'),'dir':s['side'],'level':'0',
  'atr':f"{atr[k]:.6f}",'ohlc_r':f"{V3.result(m5,atr,s):.6f}",'road_r':f"{rr:.6f}"})
out=COMMON/'tick_verify_closeconfirm_v1.csv'
with open(out,'w',encoding='utf-8',newline='') as f:
 w=csv.DictWriter(f,fieldnames=rows[0].keys(),delimiter=';'); w.writeheader(); w.writerows(rows)
print('rows',len(rows),'out',out)