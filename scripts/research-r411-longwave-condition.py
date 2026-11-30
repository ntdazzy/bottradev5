import importlib.util,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
s=importlib.util.spec_from_file_location('rlongc',ROOT/'scripts/research-r411-longwave.py')
R=importlib.util.module_from_spec(s); sys.modules['rlongc']=R; s.loader.exec_module(R)
b,atr,core=R.build_core()
def system(cond,frac=.10,target=8):
    out=[]
    for q in core:
        base=R.FR.sim_direct(b,atr,q['i'],q['B'],q['side']); k=R.first2_alive(b,q,48)
        v=base
        if k>=0 and cond(q): v=(1-frac)*2+frac*R.runner_fixed(b,q,target,288)
        out.append((q['year'],v,cond(q) and k>=0))
    return out
def show(name,cond):
    rows=system(cond); print('\n'+name)
    for y in (2023,2024,2025,2026):
        z=[r for yy,r,on in rows if yy==y]; n=sum(on for yy,r,on in rows if yy==y)
        print(y,'avg',round(sum(z)/len(z),3),'runner_n',n)
conds=[('ALL',lambda q:True),('ROAD>=3',lambda q:q['road_r']>=3),('ROAD>=5',lambda q:q['road_r']>=5),
       ('ROAD>=8',lambda q:q['road_r']>=8),('BURST>=1.3',lambda q:q['burst']>=1.3),('BURST>=1.6',lambda q:q['burst']>=1.6),
       ('ROAD3+B13',lambda q:q['road_r']>=3 and q['burst']>=1.3),('ROAD5+B13',lambda q:q['road_r']>=5 and q['burst']>=1.3),
       ('TREND>=0',lambda q:q['trend']>=0),('ROAD3+TREND0',lambda q:q['road_r']>=3 and q['trend']>=0)]
for name,c in conds: show(name,c)
