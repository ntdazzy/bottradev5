import csv
from collections import defaultdict
from pathlib import Path
P=Path.home()/'AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411'
def load(name):
    with open(P/name,encoding='utf-8-sig',newline='') as f: return {r['id']:r for r in csv.DictReader(f,delimiter=';')}
base=load('runner_tick_result_2026_4h.csv'); run=load('runner_tick_result_2026.csv')
rows=[]
for i,a in base.items():
    b=run.get(i)
    if not b or a['status'] in ('missing','no_trigger') or b['status'] in ('missing','no_trigger'): continue
    br=float(a['tick_r']); rr=float(b['tick_r']); hit2=a['status']=='target'
    if hit2 and float(b['mfe_r'])<1.99: continue
    hybrid=1.8+.1*rr if hit2 else br
    month=int(a['bar_time'][5:7]); rows.append((month,br,hybrid,hit2,rr,b['status']))
print('common',len(rows),'base',round(sum(x[1] for x in rows)/len(rows),3),'hybrid10x8',round(sum(x[2] for x in rows)/len(rows),3))
print('hit2',sum(x[3] for x in rows),'runner8',sum(x[3] and x[5]=='target' for x in rows))
for m in sorted(set(x[0] for x in rows)):
    z=[x for x in rows if x[0]==m]
    print('M',m,'n',len(z),'base',round(sum(x[1] for x in z)/len(z),3),'hybrid',round(sum(x[2] for x in z)/len(z),3))
