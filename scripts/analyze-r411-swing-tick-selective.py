import csv, importlib.util, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
P=Path.home()/'AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411'
s=importlib.util.spec_from_file_location('lwsel',ROOT/'scripts/research-r411-longwave.py')
R=importlib.util.module_from_spec(s); sys.modules['lwsel']=R; s.loader.exec_module(R)
b,atr,core=R.build_core()
q26=[q for q in core if q['year']==2026 and q['time'].date().isoformat()>='2026-01-05']
qmap={str(i+1):q for i,q in enumerate(q26)}
with open(P/'swing_tick_result_2026_p3b025_v2.csv',encoding='utf-8-sig',newline='') as f:
    rows={r['id']:r for r in csv.DictReader(f,delimiter=';')}
conds=[
 ('ALL',lambda q,r: True),
 ('ROAD3',lambda q,r:q['road_r']>=3),
 ('ROAD3_B13',lambda q,r:q['road_r']>=3 and q['burst']>=1.3),
 ('ROAD5_B13',lambda q,r:q['road_r']>=5 and q['burst']>=1.3),
]
for name,cond in conds:
    for frac in (.10,.15,.20,.25):
        vals=[]; nrun=0; basewins=0
        for i,r in rows.items():
            if r['status']=='missing': continue
            q=qmap.get(i)
            if not q: continue
            base=float(r['base_r']); v=base
            if base==2.0: basewins+=1
            if base==2.0 and cond(q,r):
                v=(1-frac)*2+frac*float(r['runner_r']); nrun+=1
            vals.append(v)
        print(name,'f',frac,'avg',round(sum(vals)/len(vals),3),'n',len(vals),'runner',nrun,'basewins',basewins)
print('peaks')
for name,cond in conds:
    z=[float(r['peak_r']) for i,r in rows.items() if r['status']!='missing' and qmap.get(i) and float(r['base_r'])==2.0 and cond(qmap[i],r)]
    if z: print(name,'n',len(z),'p50',round(sorted(z)[len(z)//2],2),'max',round(max(z),2))
print('runner floors')
cond=dict(conds)['ROAD3_B13']
for floor in (0.0,.5,1.0,1.5):
    for frac in (.10,.15,.20,.25):
        vals=[]; nrun=0
        for i,r in rows.items():
            if r['status']=='missing' or not qmap.get(i): continue
            q=qmap[i]; base=float(r['base_r']); v=base
            if base==2.0 and cond(q,r):
                rr=max(floor,float(r['runner_r']))
                v=(1-frac)*2+frac*rr; nrun+=1
            vals.append(v)
        print('floor',floor,'f',frac,'avg',round(sum(vals)/len(vals),3),'runner',nrun)
