# Proxy roadblock: đỉnh/đáy cấu trúc H1/H4/D1 đã được xác nhận trước entry.
# Dùng để đo ảnh hưởng của cản phía trước; chưa phải định nghĩa roadblock cuối.
import importlib.util, sys
from bisect import bisect_left
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def imod(name,file):
    s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s)
    sys.modules[name]=m; s.loader.exec_module(m); return m
DCA=imod('rdcarb',ROOT/'scripts/research-r411-dca.py')
MAP=imod('rmaprb',ROOT/'scripts/research-r411-map.py')
COMMON=Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411"

def load_htf():
    out={}
    for tf in ('H1','H4','D1'):
        b=MAP.load_bars(COMMON/f'candles_XAUUSDm_{tf}.csv',0)
        out[tf]=(b,[x.t for x in b])
    return out

def road_for(sig,htf,n=3,look=120):
    entry=sig['entry']; side=sig['side']; best=None
    for tf,(b,times) in htf.items():
        end=bisect_left(times,sig['time']); start=max(n,end-look)
        for p in range(start,max(start,end-n)):
            known=p+n
            if known>=end: continue
            if side>0 and MAP.pivot_high(b,p,n) and b[p].h>entry:
                level=b[p].h
                if any(x.c>level for x in b[known+1:end]): continue
            elif side<0 and MAP.pivot_low(b,p,n) and b[p].l<entry:
                level=b[p].l
                if any(x.c<level for x in b[known+1:end]): continue
            else: continue
            dist=abs(level-entry)
            if best is None or dist<best[0]: best=(dist,tf,level)
    return best

def main():
    m5,times,atr,sig=DCA.signals(); htf=load_htf(); rows=[]
    for s in sig:
        rb=road_for(s,htf)
        risk=abs(s['entry']-s['stop'])
        rr=rb[0]/risk if rb and risk>0 else 99.0
        bucket='<1R' if rr<1 else '1-2R' if rr<2 else '2-3R' if rr<3 else '>=3R'
        rows.append((s,rr,bucket,rb))
    for tf in ('M15','M30','H1'):
        print('\n'+tf)
        for bucket in ('<1R','1-2R','2-3R','>=3R'):
            x=[q[0]['r'] for q in rows if q[0]['tf']==tf and q[2]==bucket and q[0]['time'].year in (2025,2026)]
            if x:
                print(bucket,'n',len(x),'avgR',round(sum(x)/len(x),3),'pos%',round(100*sum(v>0 for v in x)/len(x),1))
    for y in (2025,2026):
        print('\nYEAR',y)
        for bucket in ('<1R','1-2R','2-3R','>=3R'):
            x=[q[0]['r'] for q in rows if q[2]==bucket and q[0]['time'].year==y]
            if x: print(bucket,'n',len(x),'avgR',round(sum(x)/len(x),3))

if __name__=='__main__': main()
