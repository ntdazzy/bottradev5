import csv
from datetime import datetime,timedelta
from pathlib import Path
P=Path.home()/'AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411'
src=P/'runner_tick_input_2026_4h.csv'
out=P/'runner_tick_input_2026_24h.csv'
with open(src,encoding='utf-8-sig',newline='') as f:
    rows=list(csv.reader(f,delimiter=';'))
for r in rows[1:]:
    t=datetime.strptime(r[2],'%Y.%m.%d %H:%M:%S')
    r[3]=(t+timedelta(hours=24)).strftime('%Y.%m.%d %H:%M:%S')
with open(out,'w',encoding='utf-8',newline='') as f:
    csv.writer(f,delimiter=';',lineterminator='\n').writerows(rows)
print(out,'rows',len(rows)-1)
