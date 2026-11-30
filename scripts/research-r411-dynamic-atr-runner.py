# Runner linh dong theo bien dong gia: khong co TP R co dinh.
import importlib.util,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(name,file):
    s=importlib.util.spec_from_file_location(name,file);m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m
LW=imod('lwatr',ROOT/'scripts/research-r411-longwave.py')

def runner(b,atr,q,trail_atr=2.0,activate_r=3.0,h=576):
    side=q['side']; entry=LW.entry_of(b,q); risk=q['atr']; k=LW.first2_alive(b,q,48)
    if k<0:return None
    stop=entry; peak_price=entry+side*2*risk; end=min(len(b),q['i']+h); peak_r=2.0
    for j in range(k+1,end):
        hi=LW.px_hi(b,j,side);lo=LW.px_lo(b,j,side)
        if (lo<=stop if side>0 else hi>=stop): return max(0,side*(stop-entry)/risk),peak_r
        fav=(hi-entry)/risk if side>0 else (entry-lo)/risk; peak_r=max(peak_r,fav)
        if side>0: peak_price=max(peak_price,hi)
        else: peak_price=min(peak_price,lo)
        if peak_r>=activate_r:
            d=trail_atr*atr[j]
            new=peak_price-side*d
            stop=max(stop,new) if side>0 else min(stop,new)
    close=b[end-1][4]+(b[end-1][5] if side<0 else 0);return max(0,side*(close-entry)/risk),peak_r

def dd(v):
    e=p=m=0
    for x in v:e+=x;p=max(p,e);m=max(m,p-e)
    return m
def main():
    b,atr,core=LW.build_core();base={id(q):LW.FR.sim_direct(b,atr,q['i'],q['B'],q['side']) for q in core}
    cond=lambda q:q['road_r']>=3 and q['burst']>=1.3
    for act in (2.5,3.0,4.0):
        for ta in (1.5,2.0,2.5,3.0,4.0):
            print('\nACT',act,'TRAIL_ATR',ta)
            for frac in (.10,.15,.20,.25):
                out=[]
                for y in (2023,2024,2025,2026):
                    vals=[];rs=[];peaks=[]
                    for q in core:
                        if q['year']!=y:continue
                        v=base[id(q)]
                        if v==2.0 and cond(q):
                            z=runner(b,atr,q,ta,act,576)
                            if z:
                                rr,pk=z;v=(1-frac)*2+frac*rr;rs.append(rr);peaks.append(pk)
                        vals.append(v)
                    out.append((y,round(sum(vals)/len(vals),3),round(dd(vals),1),len(rs),round(max(rs) if rs else 0,2)))
                print('F',frac,out)
if __name__=='__main__':main()
