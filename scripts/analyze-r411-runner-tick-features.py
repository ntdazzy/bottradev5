import csv,importlib.util,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; P=Path.home()/'AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411'
s=importlib.util.spec_from_file_location('rlongtf',ROOT/'scripts/research-r411-longwave.py'); R=importlib.util.module_from_spec(s); sys.modules['rlongtf']=R; s.loader.exec_module(R)
def load(name):
    with open(P/name,encoding='utf-8-sig',newline='') as f:return {r['id']:r for r in csv.DictReader(f,delimiter=';')}
base=load('runner_tick_result_2026_4h.csv'); run=load('runner_tick_result_2026.csv'); b,atr,core=R.build_core()
q26=[q for q in core if q['year']==2026 and q['time'].date().isoformat()>='2026-01-05']; qmap={str(i+1):q for i,q in enumerate(q26)}
conds=[('ALL',lambda q:1),('ROAD>=3',lambda q:q['road_r']>=3),('ROAD>=5',lambda q:q['road_r']>=5),('ROAD>=8',lambda q:q['road_r']>=8),
       ('B>=1.3',lambda q:q['burst']>=1.3),('B>=1.6',lambda q:q['burst']>=1.6),('ROAD3+B13',lambda q:q['road_r']>=3 and q['burst']>=1.3),
       ('TREND>=0',lambda q:q['trend']>=0),('ROAD3+TREND0',lambda q:q['road_r']>=3 and q['trend']>=0)]
for name,cond in conds:
    vals=[]; eligible=hit8=0
    for i,a in base.items():
        r=run.get(i); q=qmap.get(i)
        if not q or not r or a['status'] in ('missing','no_trigger') or r['status'] in ('missing','no_trigger'):continue
        br=float(a['tick_r']); v=br
        if a['status']=='target' and cond(q):
            eligible+=1; hit8+=r['status']=='target'; v=1.8+.1*float(r['tick_r'])
        vals.append(v)
    print(name,'avg',round(sum(vals)/len(vals),3),'runner_n',eligible,'hit8%',round(100*hit8/max(1,eligible),1))
    if name=='ROAD3+B13':
        for frac in (.10,.15,.20,.25):
            vv=[]
            for i,a in base.items():
                r=run.get(i); q=qmap.get(i)
                if not q or not r or a['status'] in ('missing','no_trigger') or r['status'] in ('missing','no_trigger'): continue
                br=float(a['tick_r']); x=br
                if a['status']=='target' and cond(q): x=(1-frac)*2+frac*float(r['tick_r'])
                vv.append(x)
            print('  frac',frac,'avg',round(sum(vv)/len(vv),3))
