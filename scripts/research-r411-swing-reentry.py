# Sau scalp 2R, đóng lệnh chính; chỉ mở lại một vị thế swing nhỏ khi M5 xác nhận tiếp diễn.
# Nghiên cứu offline, causal theo nến M5 đã đóng; không gửi lệnh.
import importlib.util,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(name,p):
    s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m
LW=imod('lwre',ROOT/'scripts/research-r411-longwave.py')
SS=imod('ssre',ROOT/'scripts/research-r411-swing-state.py')

def reentry(b,atr,q,n=3,pre=4,buf=.25,h=576):
    side=q['side']; k=LW.first2_alive(b,q,48)
    if k<0:return None
    end=min(len(b)-1,q['i']+h); pending=None
    for j in range(k+1,end-1):
        p=j-n
        if p>k and SS.confirmed_pivot(b,p,n,side):
            a=max(k+1,p-pre)
            if a<p:
                gate=max(b[z][2] for z in range(a,p)) if side>0 else min(b[z][3] for z in range(a,p))
                pending=(p,gate)
        if pending:
            p,gate=pending; close=b[j][4]
            if (close>gate if side>0 else close<gate):
                e=j+1; spr=b[e][5]
                entry=b[e][1]+(spr if side>0 else 0.0)
                stop=b[p][3]-buf*atr[e] if side>0 else b[p][2]+buf*atr[e]
                risk=side*(entry-stop)
                if risk<=0:return None
                peak=0.0; updates=0
                for x in range(e,end):
                    hi=LW.px_hi(b,x,side); lo=LW.px_lo(b,x,side)
                    if (lo<=stop if side>0 else hi>=stop):
                        return side*(stop-entry)/risk,peak,updates,e
                    fav=(hi-entry)/risk if side>0 else (entry-lo)/risk
                    peak=max(peak,fav)
                    pp=x-n
                    if pp>p and SS.confirmed_pivot(b,pp,n,side):
                        raw=b[pp][3]-buf*atr[x] if side>0 else b[pp][2]+buf*atr[x]
                        new=max(stop,raw) if side>0 else min(stop,raw)
                        if new!=stop: stop=new;updates+=1
                close=b[end-1][4]+(b[end-1][5] if side<0 else 0.0)
                return side*(close-entry)/risk,peak,updates,e
    return None

def dd(vals):
    eq=pk=m=0.0
    for v in vals:
        eq+=v;pk=max(pk,eq);m=max(m,pk-eq)
    return m

def main():
    b,atr,core=LW.build_core()
    base={id(q):LW.FR.sim_direct(b,atr,q['i'],q['B'],q['side']) for q in core}
    cond=lambda q:q['road_r']>=3 and q['burst']>=1.3
    cache={}
    for q in core:
        z=None
        if base[id(q)]==2.0 and cond(q): z=reentry(b,atr,q,3,4,.25,576)
        cache[id(q)]=z
    for addrisk in (.10,.15,.20,.25):
        print('\nRISK',addrisk)
        for y in (2023,2024,2025,2026):
            vals=[]; rs=[]; peaks=[]
            for q in core:
                if q['year']!=y:continue
                v=base[id(q)]; z=cache[id(q)]
                if z is not None:
                    rr,pk,up,e=z; v+=addrisk*rr; rs.append(rr);peaks.append(pk)
                vals.append(v)
            print(y,'n',len(vals),'avg',round(sum(vals)/len(vals),3),'DD',round(dd(vals),1),
                  're',len(rs),'reAvg',round(sum(rs)/len(rs),3) if rs else 0,
                  'best',round(max(rs),2) if rs else 0,'peak',round(max(peaks),2) if peaks else 0)
if __name__=='__main__':main()
