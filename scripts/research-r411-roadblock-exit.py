# Test: thay vì bỏ lệnh khi cản gần, chốt trước cản; cản xa vẫn TP 2R.
import importlib.util, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def imod(name,file):
    s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s)
    sys.modules[name]=m; s.loader.exec_module(m); return m
RB=imod('rbrx',ROOT/'scripts/research-r411-roadblock.py'); EX=RB.DCA.EX

def sim(m5,s,target_r,horizon=48):
    entry,stop,side=s['entry'],s['stop'],s['side']; risk=abs(entry-stop)
    target=entry+side*target_r*risk
    for j in range(s['k']+1,min(len(m5),s['k']+1+horizon)):
        loss,win=EX.hit_levels(m5[j],side,stop,target)
        if loss and win:return -1.0
        if loss:return -1.0
        if win:return target_r
    x=m5[min(len(m5)-1,s['k']+horizon)]
    exitp=x[4] if side>0 else x[4]+x[5]
    return side*(exitp-entry)/risk

def main():
    m5,times,atr,sig=RB.DCA.signals(); htf=RB.load_htf()
    configs=[('RB80',.8),('RB90',.9),('RB95',.95)]
    rows=[]
    for s in sig:
        rb=RB.road_for(s,htf); risk=abs(s['entry']-s['stop'])
        rr=rb[0]/risk if rb and risk else 99.0
        for name,f in configs:
            # Nếu cản nằm trong 0.5R..2R thì chốt trước cản; quá gần vẫn giữ TP 1R tối thiểu.
            tr=2.0
            if rr<2.0: tr=max(1.0, rr*f)
            rows.append((s,name,tr,sim(m5,s,tr),rr))
    for tf in ('M15','M30','H1'):
        print('\n'+tf)
        for y in (2025,2026):
            base=[q for q in sig if q['tf']==tf and q['time'].year==y]
            if not base: continue
            print('YEAR',y,'n',len(base),'FULL2',round(sum(q['r'] for q in base)/len(base),3))
            for name,_ in configs:
                x=[r for s,n,tr,r,rr in rows if s['tf']==tf and s['time'].year==y and n==name]
                print(name,'avgR',round(sum(x)/len(x),3),'pos%',round(100*sum(v>0 for v in x)/len(x),1))
    for name,_ in configs:
        x=[(s,r,rr,tr) for s,n,tr,r,rr in rows if n==name and rr<2 and s['time'].year in (2025,2026)]
        if x:
            print('NEAR',name,'n',len(x),'base',round(sum(s['r'] for s,r,rr,tr in x)/len(x),3),
                  'adapt',round(sum(r for s,r,rr,tr in x)/len(x),3),'avgTPR',round(sum(tr for s,r,rr,tr in x)/len(x),2))

if __name__=='__main__': main()
