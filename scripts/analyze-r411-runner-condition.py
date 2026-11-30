import csv
from pathlib import Path
P=Path.home()/'AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411'
def load(name):
    with open(P/name,encoding='utf-8-sig',newline='') as f: return {r['id']:r for r in csv.DictReader(f,delimiter=';')}
base=load('runner_tick_result_2026_4h.csv'); run=load('runner_tick_result_2026.csv')
rows=[]
for i,a in base.items():
    b=run.get(i)
    if not b or a['status'] in ('missing','no_trigger') or b['status'] in ('missing','no_trigger'): continue
    hit=a['status']=='target'; br=float(a['tick_r']); rr=float(b['tick_r'])
    speed=(int(a['exit_msc'])-int(a['trigger_msc']))/60000 if hit else 9999
    speed05=(int(a['exit_msc'])-int(a['hit05_msc']))/60000 if hit and int(a['hit05_msc'])>0 else 9999
    rows.append({'base':br,'runner':rr,'hit2':hit,'hit8':b['status']=='target','speed':speed,
                 'speed05':speed05,'mae':float(a['mae_r']),'month':int(a['bar_time'][5:7])})
print('rows',len(rows),'base',round(sum(r['base'] for r in rows)/len(rows),3))
conds=[]
for x in (5,10,15,30,60,120): conds.append((f'speed<={x}',lambda r,x=x:r['speed']<=x))
for x in (.1,.25,.5,.75): conds.append((f'mae<={x}',lambda r,x=x:r['mae']<=x))
for x in (5,10,15,30,60): conds.append((f'0.5to2<={x}',lambda r,x=x:r['speed05']<=x))
for name,cond in conds:
    q=[r for r in rows if r['hit2'] and cond(r)]
    if len(q)<10: continue
    hit8=sum(r['hit8'] for r in q)/len(q)
    vals=[]
    for r in rows:
        vals.append(1.8+.1*r['runner'] if r['hit2'] and cond(r) else r['base'])
    print(name,'n',len(q),'hit8%',round(100*hit8,1),'system',round(sum(vals)/len(vals),3))
