import importlib.util,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
s=importlib.util.spec_from_file_location('rlong',ROOT/'scripts/research-r411-longwave.py')
RL=importlib.util.module_from_spec(s); sys.modules['rlong']=RL; s.loader.exec_module(RL)
b,atr,core=RL.build_core()
for frac,target in ((.10,8),(.20,5),(.25,8)):
    rows=RL.guarded_runner_rows(b,atr,core,frac,target)
    print('\nGUARD+RUNNER',frac,target)
    for y in (2023,2024,2025,2026):
        vals=[r for yy,r,c in rows if yy==y]; eq=pk=dd=0.0
        for v in vals:
            eq+=v; pk=max(pk,eq); dd=max(dd,pk-eq)
        caut=sum(c for yy,r,c in rows if yy==y)
        print(y,'n',len(vals),'avg',round(eq/len(vals),3),'DD',round(dd,1),'caut%',round(100*caut/len(vals),1))
