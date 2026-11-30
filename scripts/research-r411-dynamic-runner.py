# Nghien cuu runner linh dong: khong dat TP R co dinh.
# Sau 2R, runner bao ve hoa von va bam theo bien dong M5 da dong.
import importlib.util, sys, statistics
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(name,file):
    s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s)
    sys.modules[name]=m; s.loader.exec_module(m); return m
LW=imod('lwdyn',ROOT/'scripts/research-r411-longwave.py')

def trail_runner(b,q,lookback=8,buffer_r=.2,h=576):
    side=q['side']; entry=LW.entry_of(b,q); risk=q['atr']; k=LW.first2_alive(b,q,48)
    if k<0: return None
    stop=entry; peak_r=2.0; end=min(len(b),q['i']+h)
    for j in range(k+1,end):
        hi=LW.px_hi(b,j,side); lo=LW.px_lo(b,j,side)
        if (lo<=stop if side>0 else hi>=stop):
            return max(0.0,side*(stop-entry)/risk),peak_r
        fav=(hi-entry)/risk if side>0 else (entry-lo)/risk
        peak_r=max(peak_r,fav)
        a=max(k+1,j-lookback+1)
        if j>=a:
            if side>0:
                new=min(LW.px_lo(b,z,side) for z in range(a,j+1))-buffer_r*risk
                stop=max(stop,new)
            else:
                new=max(LW.px_hi(b,z,side) for z in range(a,j+1))+buffer_r*risk
                stop=min(stop,new)
    close=b[end-1][4]+(b[end-1][5] if side<0 else 0.0)
    return max(0.0,side*(close-entry)/risk),peak_r
def maxdd(vals):
    eq=peak=dd=0.0
    for v in vals:
        eq+=v; peak=max(peak,eq); dd=max(dd,peak-eq)
    return dd

def main():
    b,atr,core=LW.build_core(); print('core',len(core))
    base={id(q):LW.FR.sim_direct(b,atr,q['i'],q['B'],q['side']) for q in core}
    cond=lambda q:q['road_r']>=3 and q['burst']>=1.3
    for look in (3,5,8,12):
        for buf in (0.0,.2,.4):
            print('\nLOOK',look,'BUF',buf)
            for frac in (.10,.15,.20,.25):
                line=[]
                for y in (2023,2024,2025,2026):
                    vals=[]; rr=[]; peaks=[]
                    for q in core:
                        if q['year']!=y: continue
                        v=base[id(q)]
                        if v==2.0 and cond(q):
                            z=trail_runner(b,q,look,buf,576)
                            if z is not None:
                                rrun,p=z; v=(1-frac)*2+frac*rrun; rr.append(rrun); peaks.append(p)
                        vals.append(v)
                    tail=max(rr) if rr else 0.0
                    med=statistics.median(rr) if rr else 0.0
                    line.append((y,round(sum(vals)/len(vals),3),round(maxdd(vals),1),len(rr),round(med,2),round(tail,2)))
                print('F',frac,line)
if __name__=='__main__': main()
