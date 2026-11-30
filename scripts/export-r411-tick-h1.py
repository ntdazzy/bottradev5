# Xuất H1 route: vào ở tick đầu sau khi nến M5 xác nhận đã đóng.
import csv,importlib.util,sys
from datetime import timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; COMMON=Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411"
def imod(name,file):
 s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
DCA=imod('h1dca',ROOT/'scripts/research-r411-dca.py')
m5,times,atr,sig=DCA.signals(); rows=[]
for s in sig:
 if s['tf']!='H1' or s['time'].year!=2026: continue
 order_time=m5[s['k']][0]+timedelta(minutes=5); end_i=min(len(m5)-1,s['k']+48); end_time=m5[end_i][0]+timedelta(minutes=5)
 rows.append({'id':len(rows)+1,'tf':'H1','bar_time':order_time.strftime('%Y.%m.%d %H:%M:%S'),
  'end_time':end_time.strftime('%Y.%m.%d %H:%M:%S'),'dir':s['side'],'level':'0',
  'atr':f"{atr[s['k']]:.6f}",'ohlc_r':f"{s['r']:.6f}",'road_r':'99'})
out=COMMON/'tick_verify_h1_input_v1.csv'
with open(out,'w',encoding='utf-8',newline='') as f:
 w=csv.DictWriter(f,fieldnames=rows[0].keys(),delimiter=';'); w.writeheader(); w.writerows(rows)
print('rows',len(rows),'out',out)
