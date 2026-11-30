# Test quản lý khi giá chạm roadblock thật: giữ nếu phá có lực, thoát nếu bị từ chối.
# Tất cả điều kiện chỉ dùng dữ liệu đã xuất hiện tại thời điểm quyết định.
import importlib.util, sys
from datetime import timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def imod(name,file):
    s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s)
    sys.modules[name]=m; s.loader.exec_module(m); return m
RB=imod('rbrx',ROOT/'scripts/research-r411-roadblock.py')
EX=RB.DCA.EX

def px_close(x,side): return x[4] if side>0 else x[4]+x[5]
def hit_stop(x,side,stop):
    hi=x[2]+(x[5] if side<0 else 0.0); lo=x[3]
    return lo<=stop if side>0 else hi>=stop

def hit_target(x,side,target):
    hi=x[2]; lo=x[3]+(x[5] if side<0 else 0.0)
    return hi>=target if side>0 else lo<=target

def baseline2(m5,s,horizon=48):
    entry,stop,side=s['entry'],s['stop'],s['side']; R=abs(entry-stop); tgt=entry+side*2*R
    for j in range(s['k']+1,min(len(m5),s['k']+1+horizon)):
        if hit_stop(m5[j],side,stop): return -1.0
        if hit_target(m5[j],side,tgt): return 2.0
    return side*(px_close(m5[min(len(m5)-1,s['k']+horizon)],side)-entry)/R

def adaptive(m5,s,rb,mode,horizon=48):
    entry,stop,side=s['entry'],s['stop'],s['side']; R=abs(entry-stop); level=rb[2]
    tgt=entry+side*2*R; touch=-1
    end=min(len(m5),s['k']+1+horizon)
    for j in range(s['k']+1,end):
        x=m5[j]
        if hit_stop(x,side,stop): return -1.0,'STOP'
        if hit_target(x,side,tgt): return 2.0,'TP2'
        touched=x[2]>=level if side>0 else x[3]<=level
        if touched:
            touch=j; break
    if touch<0:
        x=m5[end-1]; return side*(px_close(x,side)-entry)/R,'NO_RB'
    x=m5[touch]; close_through=side*(px_close(x,side)-level)/R
    body=side*(x[4]-x[1])/R
    if mode=='CLOSE05': strong=close_through>=.05
    elif mode=='BODY10': strong=close_through>=.03 and body>=.10
    else: strong=False
    if mode in ('CLOSE05','BODY10'):
        if not strong: return side*(px_close(x,side)-entry)/R,'REJECT_EXIT'
        start=touch+1
    else:
        start=touch+1
        strong=False
        for j in range(touch,min(end,touch+3)):
            x=m5[j]; ct=side*(px_close(x,side)-level)/R
            if ct>=.05: strong=True; start=j+1; break
        if not strong:
            x=m5[min(end-1,touch+2)]; return side*(px_close(x,side)-entry)/R,'WAIT_EXIT'
    for j in range(start,end):
        x=m5[j]
        if hit_stop(x,side,stop): return -1.0,'POST_STOP'
        if hit_target(x,side,tgt): return 2.0,'POST_TP2'
    x=m5[end-1]; return side*(px_close(x,side)-entry)/R,'TIME'

def main():
    m5,times,atr,sig=RB.DCA.signals(); htf=RB.load_htf(); rows=[]
    for s in sig:
        rb=RB.road_for(s,htf)
        if not rb: continue
        R=abs(s['entry']-s['stop']); rr=rb[0]/R if R else 99
        if not (.7<=rr<2.2): continue
        base=baseline2(m5,s)
        for mode in ('CLOSE05','BODY10','WAIT2'):
            r,why=adaptive(m5,s,rb,mode)
            rows.append((s,rr,base,mode,r,why))
    for tf in ('M15','M30','H1'):
        print('\n'+tf)
        for y in (2025,2026):
            z=[q for q in rows if q[0]['tf']==tf and q[0]['time'].year==y]
            if not z: continue
            print('YEAR',y,'n',len(z)//3,'BASE',round(sum(q[2] for q in z[::3])/max(1,len(z)//3),3))
            for mode in ('CLOSE05','BODY10','WAIT2'):
                x=[q[4] for q in z if q[3]==mode]
                print(mode,'avgR',round(sum(x)/len(x),3),'pos%',round(100*sum(v>0 for v in x)/len(x),1))
if __name__=='__main__': main()
