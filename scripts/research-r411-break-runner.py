# Test runner: chỉ giữ phần swing nếu cản HTF gần nhất đã bị M5 đóng cửa phá thật.
# So với scalp chốt toàn bộ ở 2R. Nghiên cứu offline, không gửi lệnh.
import importlib.util, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def imod(name,file):
    s=importlib.util.spec_from_file_location(name,file)
    m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
RB=imod('rbbr',ROOT/'scripts/research-r411-roadblock.py')
EX=RB.DCA.EX

def closed_beyond(x,side,level,buffer=0.0):
    return x[4] > level+buffer if side>0 else x[4] < level-buffer

def dynamic(m5,s,rb,confirm_closes=1,buffer_r=0.0,horizon=72):
    entry,stop,side=s['entry'],s['stop'],s['side']; risk=abs(entry-stop)
    if risk<=1e-9: return None
    t2=entry+side*2*risk; t3=entry+side*3*risk
    level=rb[2] if rb else None; rr=rb[0]/risk if rb else 99.0
    broken=0; runner=False
    for j in range(s['k']+1,min(len(m5),s['k']+1+horizon)):
        x=m5[j]; curstop=entry if runner else stop
        loss,hit3=EX.hit_levels(x,side,curstop,t3)
        if loss: return 1.5 if runner else -1.0
        if level is not None and rr<=2.0:
            if closed_beyond(x,side,level,buffer_r*risk): broken+=1
            else: broken=0
        if runner:
            if hit3: return 2.25
            continue
        _,hit2=EX.hit_levels(x,side,stop,t2)
        if hit2:
            # Chỉ giữ 25% nếu cản gần (<=2R) đã bị đóng cửa phá đủ số nến.
            if level is not None and rr<=2.0 and broken>=confirm_closes:
                runner=True
                continue
            return 2.0
    x=m5[min(len(m5)-1,s['k']+horizon)]
    exitp=x[4] if side>0 else x[4]+x[5]
    if runner: return 1.5+.25*side*(exitp-entry)/risk
    return side*(exitp-entry)/risk

def main():
    m5,times,atr,sig=RB.DCA.signals(); htf=RB.load_htf()
    configs=[('C1',1,0.0),('C2',2,0.0),('C1B',1,.05)]
    rows=[]
    for s in sig:
        rb=RB.road_for(s,htf)
        for name,nc,buf in configs:
            r=dynamic(m5,s,rb,nc,buf)
            if r is None: continue
            risk=abs(s['entry']-s['stop']); rr=rb[0]/risk if rb and risk else 99.0
            rows.append((s,name,r,rr))
    for tf in ('M15','M30','H1'):
        print('\n'+tf)
        for y in (2025,2026):
            base=[q for q in sig if q['tf']==tf and q['time'].year==y]
            if not base: continue
            print('YEAR',y,'n',len(base),'FULL2',round(sum(q['r'] for q in base)/len(base),3))
            for name,_,_ in configs:
                x=[r for s,n,r,rr in rows if s['tf']==tf and s['time'].year==y and n==name]
                if x: print(name,'avgR',round(sum(x)/len(x),3),'pos%',round(100*sum(v>0 for v in x)/len(x),1))
    # Riêng nhóm có cản <=2R: đây là nơi rule phá cản thực sự có ý nghĩa.
    for name,_,_ in configs:
        x=[(s,r) for s,n,r,rr in rows if n==name and rr<=2 and s['time'].year in (2025,2026)]
        if x:
            print('NEAR_RB',name,'n',len(x),'base',round(sum(s['r'] for s,r in x)/len(x),3),'dyn',round(sum(r for s,r in x)/len(x),3))

if __name__=='__main__': main()
