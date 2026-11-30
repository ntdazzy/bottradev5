import csv,importlib.util,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; P=Path.home()/'AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411'
def load(name):
    with open(P/name,encoding='utf-8-sig',newline='') as f:return {r['id']:r for r in csv.DictReader(f,delimiter=';')}
s=importlib.util.spec_from_file_location('rltarget',ROOT/'scripts/research-r411-longwave.py');R=importlib.util.module_from_spec(s);sys.modules['rltarget']=R;s.loader.exec_module(R)
b,atr,core=R.build_core(); q26=[q for q in core if q['year']==2026 and q['time'].date().isoformat()>='2026-01-05']; qm={str(i+1):q for i,q in enumerate(q26)}
base=load('runner_tick_result_2026_4h.csv'); cond=lambda q:q['road_r']>=3 and q['burst']>=1.3
for target,name in ((5,'runner_tick_result_2026_t5.csv'),(8,'runner_tick_result_2026.csv'),(10,'runner_tick_result_2026_t10.csv')):
    run=load(name); common=[]
    for i,a in base.items():
        r=run.get(i);q=qm.get(i)
        if not q or not r or a['status'] in ('missing','no_trigger') or r['status'] in ('missing','no_trigger'):continue
        common.append((a,r,q))
    elig=[x for x in common if x[0]['status']=='target' and cond(x[2])]
    baseavg=sum(float(x[0]['tick_r']) for x in common)/len(common)
    print('\nTARGET',target,'common',len(common),'base',round(baseavg,3),'eligible',len(elig),'hit%',round(100*sum(x[1]['status']=='target' for x in elig)/max(1,len(elig)),1))
    for frac in (.10,.15,.20,.25):
        vals=[]
        for a,r,q in common:
            br=float(a['tick_r']);v=br
            if a['status']=='target' and cond(q):v=(1-frac)*2+frac*float(r['tick_r'])
            vals.append(v)
        print('frac',frac,'avg',round(sum(vals)/len(vals),3))
