# Runner swing linh dong: sau khi scalp dat 2R, phan con lai bam swing M5 da xac nhan.
# Khong co TP R co dinh; chi dung du lieu da dong tai thoi diem quyet dinh.
import importlib.util,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(name,p):
    s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m
LW=imod('lwswing',ROOT/'scripts/research-r411-longwave.py')

def confirmed_pivot(b,p,n,side):
    if p-n<0 or p+n>=len(b):return False
    if side>0:
        v=b[p][3];return all(v<b[z][3] for z in range(p-n,p)) and all(v<=b[z][3] for z in range(p+1,p+n+1))
    v=b[p][2];return all(v>b[z][2] for z in range(p-n,p)) and all(v>=b[z][2] for z in range(p+1,p+n+1))

def runner(b,atr,q,n=2,buf_atr=.25,h=576):
    side=q['side'];entry=LW.entry_of(b,q);risk=q['atr'];k=LW.first2_alive(b,q,48)
    if k<0:return None
    stop=entry;end=min(len(b),q['i']+h);peak_r=2.0;updates=0
    for j in range(k+1,end):
        hi=LW.px_hi(b,j,side);lo=LW.px_lo(b,j,side)
        if (lo<=stop if side>0 else hi>=stop):return max(0.0,side*(stop-entry)/risk),peak_r,updates
        fav=(hi-entry)/risk if side>0 else (entry-lo)/risk;peak_r=max(peak_r,fav)
        p=j-n
        if p>k and confirmed_pivot(b,p,n,side):
            raw=(b[p][3]-buf_atr*atr[j]) if side>0 else (b[p][2]+buf_atr*atr[j])
            new=max(stop,raw) if side>0 else min(stop,raw)
            if new!=stop:stop=new;updates+=1
    close=b[end-1][4]+(b[end-1][5] if side<0 else 0.0)
    return max(0.0,side*(close-entry)/risk),peak_r,updates

def dd(vals):
    e=p=m=0.0
    for x in vals:e+=x;p=max(p,e);m=max(m,p-e)
    return m

def main():
    b,atr,core=LW.build_core();base={id(q):LW.FR.sim_direct(b,atr,q['i'],q['B'],q['side']) for q in core}
    cond=lambda q:q['road_r']>=3 and q['burst']>=1.3
    for n in (1,2,3):
        for buf in (0.0,.25,.5):
            print('\nPIVOT',n,'BUF',buf)
            for frac in (.10,.15,.20,.25):
                out=[]
                for y in (2023,2024,2025,2026):
                    vals=[];rs=[];pks=[];ups=[]
                    for q in core:
                        if q['year']!=y:continue
                        v=base[id(q)]
                        if v==2.0 and cond(q):
                            z=runner(b,atr,q,n,buf,576)
                            if z:
                                rr,pk,up=z;v=(1-frac)*2+frac*rr;rs.append(rr);pks.append(pk);ups.append(up)
                        vals.append(v)
                    out.append((y,round(sum(vals)/len(vals),3),round(dd(vals),1),len(rs),round(max(rs) if rs else 0,2),round(sum(ups)/len(ups),2) if ups else 0))
                print('F',frac,out)
if __name__=='__main__':main()
