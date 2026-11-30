# Test quản lý khi lệnh đi ngược rồi hồi về entry.
# Đây là giả thuyết quản lý lệnh, không phải luật gốc của tài liệu 411.
import importlib.util, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def imod(name,file):
    s=importlib.util.spec_from_file_location(name,file)
    m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
DCA=imod('rdcarec',ROOT/'scripts/research-r411-dca.py')
EX=DCA.EX

def px_hi_lo_close(x,side):
    # SELL dùng giá đã cộng spread như các test trước.
    if side>0: return x[2],x[3],x[4]
    return x[2]+x[5],x[3]+x[5],x[4]+x[5]

def baseline2(m5,s,horizon=48):
    entry,stop,side=s['entry'],s['stop'],s['side']; R=abs(entry-stop); target=entry+side*2*R
    for j in range(s['k']+1,min(len(m5),s['k']+1+horizon)):
        hi,lo,cl=px_hi_lo_close(m5[j],side)
        loss=lo<=stop if side>0 else hi>=stop; win=hi>=target if side>0 else lo<=target
        if loss: return -1.0,'SL',j
        if win: return 2.0,'TP2',j
    j=min(len(m5)-1,s['k']+horizon); _,_,cl=px_hi_lo_close(m5[j],side)
    return side*(cl-entry)/R,'TIME',j

def recovery_rule(m5,s,adverse_r=.5,confirm_bars=0,horizon=48):
    entry,stop,side=s['entry'],s['stop'],s['side']; R=abs(entry-stop); target=entry+side*2*R
    adverse_seen=False; recover_j=-1
    for j in range(s['k']+1,min(len(m5),s['k']+1+horizon)):
        hi,lo,cl=px_hi_lo_close(m5[j],side)
        loss=lo<=stop if side>0 else hi>=stop; win=hi>=target if side>0 else lo<=target
        if loss: return -1.0,'SL',j
        if win: return 2.0,'TP2',j
        adv=(entry-lo)/R if side>0 else (hi-entry)/R
        if adv>=adverse_r: adverse_seen=True
        recovered=(hi>=entry if side>0 else lo<=entry)
        if adverse_seen and recover_j<0 and recovered:
            if confirm_bars==0: return 0.0,'BE_RECOVER',j
            recover_j=j
        if recover_j>=0 and j>=recover_j+confirm_bars:
            # Sau khi hồi về hòa vốn nhưng không tạo được +0.5R và đóng lại phía xấu -> thoát sớm.
            seg=m5[recover_j:j+1]
            fav=max((x[2]-entry)/R for x in seg) if side>0 else max((entry-(x[3]+x[5]))/R for x in seg)
            _,_,cur=px_hi_lo_close(m5[j],side); cur_r=side*(cur-entry)/R
            if fav<.5 and cur_r<0: return cur_r,'WEAK_RECOVER',j
            recover_j=-1; adverse_seen=False
    j=min(len(m5)-1,s['k']+horizon); _,_,cl=px_hi_lo_close(m5[j],side)
    return side*(cl-entry)/R,'TIME',j

def main():
    m5,times,atr,sig=DCA.signals()
    rules=[('BASE',None,0),('BE40',.4,0),('BE50',.5,0),('BE60',.6,0),('BE75',.75,0),
           ('WEAK50_2',.5,2),('WEAK50_3',.5,3)]
    rows=[]
    for s in sig:
        if s['time'].year not in (2025,2026): continue
        for name,a,c in rules:
            r,why,j=baseline2(m5,s) if name=='BASE' else recovery_rule(m5,s,a,c)
            rows.append((s,name,r,why))
    for tf in ('M15','M30','H1'):
        print('\n'+tf)
        for y in (2025,2026):
            base=[q for q in rows if q[0]['tf']==tf and q[0]['time'].year==y and q[1]=='BASE']
            if not base: continue
            print('YEAR',y,'n',len(base))
            for name,_,__ in rules:
                x=[q for q in rows if q[0]['tf']==tf and q[0]['time'].year==y and q[1]==name]
                vals=[q[2] for q in x]; reasons={}
                for q in x: reasons[q[3]]=reasons.get(q[3],0)+1
                print(name,'avgR',round(sum(vals)/len(vals),3),'pos%',round(100*sum(v>0 for v in vals)/len(vals),1),'early',reasons.get('BE_RECOVER',0)+reasons.get('WEAK_RECOVER',0))
    # Đếm trade mà thoát BE/weak đã cứu loser hoặc cắt mất winner so với baseline.
    bykey={}
    for s,name,r,why in rows:
        key=(s['time'],s['tf'],s['side'],round(s['entry'],3))
        bykey.setdefault(key,{})[name]=(r,why)
    for name in ('BE50','BE75','WEAK50_2','WEAK50_3'):
        rescued=cut=early=0
        for d in bykey.values():
            if 'BASE' not in d or name not in d: continue
            br=d['BASE'][0]; rr,why=d[name]
            if why not in ('BE_RECOVER','WEAK_RECOVER'): continue
            early+=1
            if br<0 and rr>br: rescued+=1
            if br>0 and rr<br: cut+=1
        print('TRADEOFF',name,'early',early,'rescued_losers',rescued,'cut_winners',cut)

if __name__=='__main__': main()
