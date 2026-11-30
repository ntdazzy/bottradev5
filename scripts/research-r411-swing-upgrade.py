# Nang cap scalp -> swing bang cau truc M5 da xac nhan, khong TP R co dinh.
import importlib.util,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(name,p):
    s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m
LW=imod('lwup',ROOT/'scripts/research-r411-longwave.py')
SS=imod('ssup',ROOT/'scripts/research-r411-swing-state.py')

def runner(b,atr,q,n=2,pre=6,buf=.25,h=576):
    side=q['side'];entry=LW.entry_of(b,q);risk=q['atr'];k=LW.first2_alive(b,q,48)
    if k<0:return None
    stop=entry;end=min(len(b),q['i']+h);peak=2.0;pending=None;updates=0;upgraded=False
    for j in range(k+1,end):
        hi=LW.px_hi(b,j,side);lo=LW.px_lo(b,j,side)
        if (lo<=stop if side>0 else hi>=stop):return max(0.0,side*(stop-entry)/risk),peak,updates,upgraded
        fav=(hi-entry)/risk if side>0 else (entry-lo)/risk;peak=max(peak,fav)
        p=j-n
        if p>k and SS.confirmed_pivot(b,p,n,side):
            a=max(k,p-pre)
            gate=max(b[z][2] for z in range(a,p)) if side>0 else min(b[z][3] for z in range(a,p))
            pending=(p,gate)
        if pending:
            p,gate=pending;close=b[j][4]
            broke=close>gate if side>0 else close<gate
            if broke:
                raw=(b[p][3]-buf*atr[j]) if side>0 else (b[p][2]+buf*atr[j])
                new=max(stop,raw) if side>0 else min(stop,raw)
                if new!=stop:stop=new;updates+=1;upgraded=True
                pending=None
    close=b[end-1][4]+(b[end-1][5] if side<0 else 0.0)
    return max(0.0,side*(close-entry)/risk),peak,updates,upgraded

def dd(vals):
    e=p=m=0.0
    for x in vals:e+=x;p=max(p,e);m=max(m,p-e)
    return m

def main():
    b,atr,core=LW.build_core();base={id(q):LW.FR.sim_direct(b,atr,q['i'],q['B'],q['side']) for q in core}
    cond=lambda q:q['road_r']>=3 and q['burst']>=1.3
    for n in (1,2,3):
        for pre in (4,6,10):
            print('\nN',n,'PRE',pre)
            for frac in (.10,.15,.20,.25):
                line=[]
                for y in (2023,2024,2025,2026):
                    vals=[];runs=[];ups=0
                    for q in core:
                        if q['year']!=y:continue
                        v=base[id(q)]
                        if v==2.0 and cond(q):
                            z=runner(b,atr,q,n,pre,.25,576)
                            if z:
                                rr,pk,u,up=z;v=(1-frac)*2+frac*rr;runs.append(rr);ups+=up
                        vals.append(v)
                    line.append((y,round(sum(vals)/len(vals),3),round(dd(vals),1),len(runs),ups,round(max(runs) if runs else 0,2)))
                print('F',frac,line)
if __name__=='__main__':main()
