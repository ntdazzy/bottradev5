# Tick input v2: kết thúc sau 48 nến M5 giao dịch, không dùng 4 giờ đồng hồ tuyệt đối.
import csv,importlib.util,sys
from datetime import timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; COMMON=Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411"
def imod(name,file):
 s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
V3=imod('tickv32',ROOT/'scripts/research-r411-route-v3.py'); RB=V3.RB
m5,times,atr,sig=RB.DCA.signals(); htf=RB.load_htf(); rows=[]
for s in sig:
 if s['time'].year!=2026 or s['tf'] not in ('M15','M30') or not V3.standard(m5,s): continue
 rb=RB.road_for(s,htf); risk=abs(s['entry']-s['stop']); rr=rb[0]/risk if rb and risk else 99
 if 1<=rr<2: continue
 end_i=min(len(m5)-1,s['k']+48); end_time=m5[end_i][0]+timedelta(minutes=5)
 rows.append({'id':len(rows)+1,'tf':s['tf'],'bar_time':s['time'].strftime('%Y.%m.%d %H:%M:%S'),
  'end_time':end_time.strftime('%Y.%m.%d %H:%M:%S'),'dir':s['side'],'level':f"{s['signal']:.3f}",
  'atr':f"{atr[s['k']]:.6f}",'ohlc_r':f"{V3.result(m5,atr,s):.6f}",'road_r':f"{rr:.6f}"})
out=COMMON/'tick_verify_input_v2.csv'
with open(out,'w',encoding='utf-8',newline='') as f:
 w=csv.DictWriter(f,fieldnames=rows[0].keys(),delimiter=';'); w.writeheader(); w.writerows(rows)
print('rows',len(rows),'out',out)
