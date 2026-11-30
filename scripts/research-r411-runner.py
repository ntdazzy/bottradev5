# Test giữ runner khi phía trước còn khoảng trống lớn (roadblock proxy >=3R).
import importlib.util, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def imod(name,file):
    s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s)
    sys.modules[name]=m; s.loader.exec_module(m); return m
RB=imod('rrb',ROOT/'scripts/research-r411-roadblock.py')
EX=RB.DCA.EX

def full3(m5,s,horizon=72):
    entry=s['entry']; stop=s['stop']; side=s['side']; risk=abs(entry-stop); target=entry+side*3*risk
    for j in range(s['k']+1,min(len(m5),s['k']+1+horizon)):
        loss,win=EX.hit_levels(m5[j],side,stop,target)
        if loss: return -1.0
        if win: return 3.0
    x=m5[min(len(m5)-1,s['k']+horizon)]
    exitp=x[4] if side>0 else x[4]+x[5]
    return side*(exitp-entry)/risk

def main():
    m5,times,atr,sig=RB.DCA.signals(); htf=RB.load_htf(); rows=[]
    for s in sig:
        rb=RB.road_for(s,htf); risk=abs(s['entry']-s['stop']); rr=rb[0]/risk if rb and risk else 99
        if rr<3: continue
        signal=s['signal']; part=EX.simulate(m5,s['k'],signal,s['side'],s['stop'],'PART13',72)
        rows.append((s,part,full3(m5,s)))
    for tf in ('M15','M30','H1'):
        print('\n'+tf)
        for y in (2025,2026):
            x=[q for q in rows if q[0]['tf']==tf and q[0]['time'].year==y]
            if not x: continue
            r2=[q[0]['r'] for q in x]; pr=[q[1] for q in x]; r3=[q[2] for q in x]
            print(y,'n',len(x),'full2',round(sum(r2)/len(r2),3),'part1+3',round(sum(pr)/len(pr),3),'full3',round(sum(r3)/len(r3),3))

if __name__=='__main__': main()
