import csv
from datetime import datetime,timedelta
from pathlib import Path
p=Path.home()/'AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411/runner_tick_input_2026.csv'
o=p.with_name('runner_tick_input_2026_4h.csv')
with open(p,encoding='utf-8',newline='') as f: rows=list(csv.reader(f,delimiter=';'))
for r in rows[1:]:
    t=datetime.strptime(r[2],'%Y.%m.%d %H:%M:%S')
    r[3]=(t+timedelta(hours=4)).strftime('%Y.%m.%d %H:%M:%S')
with open(o,'w',encoding='utf-8',newline='') as f: csv.writer(f,delimiter=';',lineterminator='\n').writerows(rows)
print(o,'rows',len(rows)-1)
