# Thử cơ chế route entry: vùng mạnh vào sớm, vùng yếu hơn chờ M5 xác nhận.
import csv, importlib.util, sys
from bisect import bisect_left
from datetime import datetime, timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
COMMON=Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411"
SRC=ROOT/"local/r411-confluence-v1/events.csv"

def imod(name,file):
    s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
SR=imod('srroute',ROOT/'scripts/research-r411-scalp-r.py')

def unique_setups():
    out=[]; seen=set()
    with open(SRC,encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f):
            if r['tp']!='2.0': continue
            k=(r['tf'],r['side'],r['touch'],r['B'])
            if k in seen: continue
            seen.add(k); out.append(r)
    return out

def first_touch(m5,times,r):
    t=datetime.fromisoformat(r['touch']); span=30 if r['tf']=='M30' else 60
    i=bisect_left(times,t); end=t+timedelta(minutes=span); B=float(r['B'])
    while i<len(m5) and m5[i][0]<end:
        if m5[i][2]>=B>=m5[i][3]: return i
        i+=1
    return -1
def trigger(m5,i,side,B,mode):
    if i<0: return -1,None
    x=m5[i]
    if mode=='DIRECT': return i,B
    if mode=='REJECT':
        ok=x[4]>B if side>0 else x[4]<B
        return (i,x[4]) if ok else (-1,None)
    if mode=='BREAK_TOUCH':
        ref=x[2] if side>0 else x[3]
        for j in range(i+1,min(len(m5),i+7)):
            ok=m5[j][4]>ref if side>0 else m5[j][4]<ref
            if ok: return j,m5[j][4]
        return -1,None
    if mode=='REJECT_BREAK':
        reject=x[4]>B if side>0 else x[4]<B
        if not reject: return -1,None
        ref=x[2] if side>0 else x[3]
        for j in range(i+1,min(len(m5),i+7)):
            ok=m5[j][4]>ref if side>0 else m5[j][4]<ref
            if ok: return j,m5[j][4]
        return -1,None
    return -1,None

def grade(r):
    if r['tf']=='M30' and r['higher']=='1': return 'A'
    if r['tf']=='H1' and r['struct_fresh']=='1': return 'A'
    if r['struct']=='1' or r['rare_fresh']=='1': return 'B'
    return 'C'
ROUTES={
 'R1':{'A':('DIRECT',2.0),'B':('REJECT',1.5),'C':('BREAK_TOUCH',1.0)},
 'R2':{'A':('DIRECT',2.0),'B':('BREAK_TOUCH',1.5),'C':('BREAK_TOUCH',1.0)},
 'R3':{'A':('DIRECT',2.0),'B':('REJECT',1.5),'C':None},
 'R4':{'A':('DIRECT',2.0),'B':('BREAK_TOUCH',1.5),'C':None},
}

def eval_trade(m5,times,atr,r,rule):
    if rule is None: return None
    mode,tp=rule; side=1 if r['side']=='BUY' else -1; B=float(r['B'])
    i=first_touch(m5,times,r); k,entry=trigger(m5,i,side,B,mode)
    if k<0: return None
    e={'time':m5[k][0],'entry':entry,'side':side}
    return SR.first_hit(m5,times,atr,e,tp),tp,m5[k][0],mode,entry

def summarize(trades):
    if not trades: return {'n':0,'per_day':0,'win_pct':0,'loss_pct':0,'timeout_pct':0,'expect_r':0}
    ts=[x['time'] for x in trades]; days=max(1,(max(ts)-min(ts)).days+1)
    w=sum(x['result']=='W' for x in trades); l=sum(x['result'] in ('L','AMB') for x in trades); t=sum(x['result']=='T' for x in trades)
    er=sum((x['tp'] if x['result']=='W' else -1 if x['result'] in ('L','AMB') else 0) for x in trades)/len(trades)
    return {'n':len(trades),'per_day':round(len(trades)/days,2),'win_pct':round(100*w/len(trades),1),
            'loss_pct':round(100*l/len(trades),1),'timeout_pct':round(100*t/len(trades),1),'expect_r':round(er,3)}
def main():
    m5=SR.load_m5(); times=[x[0] for x in m5]; atr=SR.atr14(m5); setups=unique_setups()
    alltr=[]; summary=[]
    for rn,route in ROUTES.items():
        trades=[]
        for r in setups:
            g=grade(r); ev=eval_trade(m5,times,atr,r,route[g])
            if not ev: continue
            result,tp,t,mode,entry=ev
            q={'route':rn,'tf':r['tf'],'grade':g,'side':r['side'],'time':t,'mode':mode,'tp':tp,'result':result,
               'entry':round(entry,3),'B':r['B'],'struct':r['struct'],'struct_fresh':r['struct_fresh'],
               'rare_fresh':r['rare_fresh'],'higher':r['higher'],'ab':r['ab'],'leg':r['leg']}
            trades.append(q); alltr.append(q)
        for scope,xx in [('ALL',trades),('M30',[x for x in trades if x['tf']=='M30']),('H1',[x for x in trades if x['tf']=='H1'])]:
            z=summarize(xx); z.update({'route':rn,'scope':scope}); summary.append(z)
        for g in ('A','B','C'):
            z=summarize([x for x in trades if x['grade']==g]); z.update({'route':rn,'scope':'GRADE_'+g}); summary.append(z)
    out=ROOT/'local/r411-routing-v1'; out.mkdir(parents=True,exist_ok=True)
    with open(out/'trades.csv','w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(alltr[0].keys())); w.writeheader(); w.writerows(alltr)
    with open(out/'summary.csv','w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(summary[0].keys())); w.writeheader(); w.writerows(summary)
    for r in summary:
        if r['scope'] in ('ALL','M30','H1'): print(r)

if __name__=='__main__': main()
