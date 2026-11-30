# Test SL/TP/partial cho các setup 411 chất lượng cao.
# Chỉ nghiên cứu offline, không gửi lệnh.
import csv, importlib.util, sys
from bisect import bisect_left
from datetime import datetime, timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT/'local/r411-confluence-v2/events.csv'
OUT=ROOT/'local/r411-exit-v1'; OUT.mkdir(parents=True,exist_ok=True)

def imod(name,file):
    s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s)
    sys.modules[name]=m; s.loader.exec_module(m); return m
SR=imod('rsrexit',ROOT/'scripts/research-r411-scalp-r.py')

def grade_ok(r):
    if r['tf']=='M15': return r['struct_fresh']=='1' and r['rare_fresh']=='1' and r['higher']=='1'
    if r['tf']=='M30': return r['struct']=='1' and r['rare_fresh']=='1' and r['higher']=='1'
    if r['tf']=='H1': return r['struct_fresh']=='1' and r['rare_fresh']=='1'
    return False

def load_setups():
    out=[]; seen=set()
    with open(SRC,encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f):
            if r['tp']!='2.0' or not grade_ok(r): continue
            k=(r['tf'],r['side'],r['touch'],r['B'])
            if k in seen: continue
            seen.add(k)
            out.append({'tf':r['tf'],'side':1 if r['side']=='BUY' else -1,'touch':datetime.fromisoformat(r['touch']),'B':float(r['B'])})
    return out

def first_touch(m5,times,s):
    span={'M15':15,'M30':30,'H1':60}[s['tf']]
    i=bisect_left(times,s['touch']); end=s['touch']+timedelta(minutes=span)
    while i<len(m5) and m5[i][0]<end:
        if m5[i][2]>=s['B']>=m5[i][3]: return i
        i+=1
    return -1

def entry_index(m5,i,s):
    if s['tf']!='H1': return i
    ref=m5[i][2] if s['side']>0 else m5[i][3]
    for j in range(i,min(len(m5),i+4)):
        if s['side']>0 and m5[j][4]>ref: return j
        if s['side']<0 and m5[j][4]<ref: return j
    return -1

def stop_price(m5,i,k,entry,side,atr,kind):
    a=max(atr[k],1e-9)
    if kind=='ATR1': return entry-side*a
    if kind=='TOUCH':
        ext=m5[i][3] if side>0 else m5[i][2]
    else:
        lo=max(0,i-3); hi=k+1
        ext=min(x[3] for x in m5[lo:hi]) if side>0 else max(x[2] for x in m5[lo:hi])
    stop=ext-side*.10*a
    risk=abs(entry-stop)
    if risk<.30*a: stop=entry-side*.30*a
    if risk>2.00*a: stop=entry-side*2.00*a
    return stop

def hit_levels(x,side,stop,target):
    hi=x[2]+(x[5] if side<0 else 0.0)
    lo=x[3]+(x[5] if side<0 else 0.0)
    loss=lo<=stop if side>0 else hi>=stop
    win=hi>=target if side>0 else lo<=target
    return loss,win

def simulate(m5,k,signal,side,stop,plan,horizon=48):
    spread=m5[k][5]
    entry=signal+spread if side>0 else signal
    risk=abs(entry-stop)
    if risk<=1e-9: return None
    partial=False; realized=0.0; cur_stop=stop
    runner={'FULL1':1.0,'FULL15':1.5,'FULL2':2.0,'PART12':2.0,'PART13':3.0}[plan]
    part=plan.startswith('PART')
    t1=entry+side*risk; target=entry+side*runner*risk
    for j in range(k+1,min(len(m5),k+1+horizon)):
        loss,win=hit_levels(m5[j],side,cur_stop,target)
        if loss: return realized+(-1.0 if not partial else 0.0)
        if not part:
            if win: return runner
            continue
        if not partial:
            _,hit1=hit_levels(m5[j],side,cur_stop,t1)
            if hit1:
                realized=.5; partial=True; cur_stop=entry
                continue
        elif win:
            return realized+.5*runner
    x=m5[min(len(m5)-1,k+horizon)]
    exitp=x[4] if side>0 else x[4]+x[5]
    open_frac=.5 if partial else 1.0
    floating=side*(exitp-entry)/risk*open_frac
    return realized+floating

def main():
    m5=SR.load_m5(); times=[x[0] for x in m5]; atr=SR.atr14(m5)
    rows=[]
    for s in load_setups():
        i=first_touch(m5,times,s)
        if i<0: continue
        k=entry_index(m5,i,s)
        if k<0: continue
        signal=s['B'] if s['tf']!='H1' else m5[k][4]
        for sk in ('ATR1','TOUCH','RECENT'):
            entry=signal+m5[k][5] if s['side']>0 else signal
            stop=stop_price(m5,i,k,entry,s['side'],atr,sk)
            if s['side']<0 and sk!='ATR1': stop+=m5[k][5]
            for plan in ('FULL1','FULL15','FULL2','PART12','PART13'):
                r=simulate(m5,k,signal,s['side'],stop,plan)
                if r is None: continue
                rows.append({'tf':s['tf'],'year':m5[k][0].year,'stop':sk,'plan':plan,'time':m5[k][0],'r':round(r,4)})
    with open(OUT/'events.csv','w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    for tf in ('M15','M30','H1'):
        print('\n'+tf)
        for sk in ('ATR1','TOUCH','RECENT'):
            for plan in ('FULL1','FULL15','FULL2','PART12','PART13'):
                x=[q['r'] for q in rows if q['tf']==tf and q['stop']==sk and q['plan']==plan and q['year'] in (2025,2026)]
                if x: print(sk,plan,'n',len(x),'avgR',round(sum(x)/len(x),3),'pos%',round(100*sum(v>0 for v in x)/len(x),1))

if __name__=='__main__': main()
