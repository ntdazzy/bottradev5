import importlib.util,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
s=importlib.util.spec_from_file_location('rlsize',ROOT/'scripts/research-r411-longwave.py'); R=importlib.util.module_from_spec(s);sys.modules['rlsize']=R;s.loader.exec_module(R)
b,atr,core=R.build_core(); cond=lambda q:q['road_r']>=3 and q['burst']>=1.3
def dd(vals):
    e=p=d=0.0
    for v in vals:e+=v;p=max(p,e);d=max(d,p-e)
    return d
for target in (5,8,10):
    for frac in (.10,.15,.20,.25):
        print('\nT',target,'F',frac)
        for y in (2023,2024,2025,2026):
            vals=[]; n=0
            for q in core:
                if q['year']!=y:continue
                base=R.FR.sim_direct(b,atr,q['i'],q['B'],q['side']); k=R.first2_alive(b,q,48); v=base
                if k>=0 and cond(q): v=(1-frac)*2+frac*R.runner_fixed(b,q,target,288); n+=1
                vals.append(v)
            print(y,'avg',round(sum(vals)/len(vals),3),'DD',round(dd(vals),1),'runner_n',n)
