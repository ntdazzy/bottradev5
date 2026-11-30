import csv, importlib.util, sys
from datetime import timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
COMMON=Path.home()/'AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411'
s=importlib.util.spec_from_file_location('rlong',ROOT/'scripts/research-r411-longwave.py')
RL=importlib.util.module_from_spec(s); sys.modules['rlong']=RL; s.loader.exec_module(RL)
b,atr,core=RL.build_core()
rows=[]
for q in core:
    if q['year']!=2026 or q['time'].date().isoformat()<'2026-01-05': continue
    base=RL.FR.sim_direct(b,atr,q['i'],q['B'],q['side'])
    rows.append([len(rows)+1,'M15',q['time'].strftime('%Y.%m.%d %H:%M:%S'),
                 (q['time']+timedelta(hours=24)).strftime('%Y.%m.%d %H:%M:%S'),q['side'],
                 f"{q['B']:.3f}",f"{q['atr']:.6f}",f"{base:.6f}",'99.000000'])
out=COMMON/'runner_tick_input_2026.csv'
with open(out,'w',encoding='utf-8',newline='') as f:
    w=csv.writer(f,delimiter=';',lineterminator='\n')
    w.writerow(['id','tf','bar_time','end_time','dir','level','atr','ohlc_r','road_r']); w.writerows(rows)
print(out,'rows',len(rows))
