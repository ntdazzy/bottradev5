# Xuất các setup high-grade đã chọn sang FILE_COMMON để replay bằng MT5 real ticks.
# activation = break2 đã biết; expected_touch chỉ để audit, EA không được dùng làm trigger tương lai.
import csv, importlib.util, sys
from datetime import datetime, timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
COMMON=Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411"
DB=ROOT/'local/r411-doublebreak-v3/setups.csv'

def imod(name,p):
 s=importlib.util.spec_from_file_location(name,p); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
V4=imod('v4export',ROOT/'scripts/research-r411-route-v4-probe.py'); EX=V4.EX

def main():
 idx={}
 with open(DB,encoding='utf-8-sig',newline='') as f:
  for r in csv.DictReader(f):
   if r['state']!='USED' or not r['break2'] or not r['touch']:continue
   k=(r['tf'],r['side'],r['touch'],round(float(r['B']),3)); idx[k]=r
 m5=EX.SR.load_m5(); t5=[x[0] for x in m5]
 rows=[]; miss=0; skipped=0
 for n,s in enumerate(EX.load_setups(),1):
  i5=EX.first_touch(m5,t5,s)
  if i5<0: skipped+=1; continue
  if s['tf']=='H1' and EX.entry_index(m5,i5,s)<0: skipped+=1; continue
  side='BUY' if s['side']>0 else 'SELL'; key=(s['tf'],side,s['touch'].strftime('%Y-%m-%d %H:%M:%S'),round(s['B'],3)); d=idx.get(key)
  if not d: miss+=1; continue
  act=datetime.strptime(d['break2'],'%Y-%m-%d %H:%M:%S')
  # break2 lưu theo giờ mở nến TF; chỉ arm sau khi nến break2 đã đóng để không nhìn trước thứ tự intrabar.
  act += timedelta(minutes={'M15':15,'M30':30,'H1':60}[s['tf']])
  if not (datetime(2026,1,5)<=s['touch']<datetime(2026,9,30)):continue
  rows.append({'id':len(rows)+1,'tf':s['tf'],'side':side,'B':f"{s['B']:.3f}",'activate':act.strftime('%Y.%m.%d %H:%M:%S'),
               'expected_touch':s['touch'].strftime('%Y.%m.%d %H:%M:%S')})
 out=COMMON/'realtick_signals_v1.csv'
 with open(out,'w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=rows[0].keys(),delimiter=';');w.writeheader();w.writerows(rows)
 print('signals',len(rows),'miss',miss,'skipped',skipped,'out',out,'first',rows[0],'last',rows[-1])
if __name__=='__main__':main()
