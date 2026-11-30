# Nghiên cứu trigger entry M5 cho các setup 411 M30/H1 đã hoàn tất.
# Chỉ đo phản ứng; chưa coi là luật giao dịch hay lợi nhuận.
import csv
from bisect import bisect_left
from collections import defaultdict
from datetime import datetime
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
COMMON=Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411"
SETUPS=ROOT/"local/r411-doublebreak-v2/setups.csv"
OUT=ROOT/"local/r411-entry-v1"
OUT.mkdir(parents=True,exist_ok=True)

def dt(s,fmt="%Y.%m.%d %H:%M:%S"):
    return datetime.strptime(s,fmt)

def load_m5():
    out=[]
    with open(COMMON/"candles_XAUUSDm_M5.csv",encoding="utf-8-sig",newline="") as f:
        for r in csv.DictReader(f,delimiter=';'):
            out.append((dt(r['time']),float(r['open']),float(r['high']),float(r['low']),float(r['close'])))
    return out

def atr14(b):
    tr=[]; a=[]
    for i,x in enumerate(b):
        prev=b[i-1][4] if i else x[4]
        tr.append(max(x[2]-x[3],abs(x[2]-prev),abs(x[3]-prev)))
        if i<14: a.append(sum(tr)/len(tr))
        else: a.append((a[-1]*13+tr[-1])/14)
    return a
def load_setups():
    out=[]
    with open(SETUPS,encoding="utf-8-sig",newline="") as f:
        for r in csv.DictReader(f):
            if r['tf'] not in ('M30','H1') or r['state']!='USED' or not r['touch']:
                continue
            out.append({
                'tf':r['tf'],'side':r['side'],'dir':1 if r['side']=='BUY' else -1,
                'B':float(r['B']),
                'touch':datetime.strptime(r['touch'],"%Y-%m-%d %H:%M:%S"),
                'ab_atr':float(r['ab_atr']), 'p1p2_atr':float(r['p1p2_atr'])})
    return out

def first_touch_m5(b,times,s):
    span=30 if s['tf']=='M30' else 60
    i=bisect_left(times,s['touch'])
    end=s['touch'].timestamp()+span*60
    while i<len(b) and b[i][0].timestamp()<end:
        x=b[i]
        if x[2]>=s['B']>=x[3]: return i
        i+=1
    return -1

def outcome(b,atr,entry_i,entry,side,horizon=12):
    if entry_i<0 or entry_i+1>=len(b): return None
    a=max(atr[entry_i],1e-9); hi=entry; lo=entry
    for j in range(entry_i+1,min(len(b),entry_i+1+horizon)):
        hi=max(hi,b[j][2]); lo=min(lo,b[j][3])
    mfe=(hi-entry)/a if side>0 else (entry-lo)/a
    mae=(entry-lo)/a if side>0 else (hi-entry)/a
    return mfe,mae

def find_trigger(b,i,side,level,mode):
    x=b[i]
    reject_close=(x[4]>x[1] if side>0 else x[4]<x[1])
    reject_level=(x[4]>level if side>0 else x[4]<level)
    if mode=='DIRECT': return i
    if mode=='REJECT_BODY': return i if reject_close else -1
    if mode=='REJECT_LEVEL': return i if reject_level else -1
    if mode in ('BREAK3','REJECT_BREAK'):
        if mode=='REJECT_BREAK' and not reject_level: return -1
        ref=x[2] if side>0 else x[3]
        for j in range(i+1,min(len(b),i+4)):
            ok=b[j][4]>ref if side>0 else b[j][4]<ref
            if ok: return j
        return -1
    return -1

def main():
    b=load_m5(); times=[x[0] for x in b]; atr=atr14(b)
    setups=load_setups(); modes=['DIRECT','REJECT_LEVEL','REJECT_BODY','BREAK3','REJECT_BREAK']
    stats=defaultdict(list); rows=[]
    for s in setups:
        i=first_touch_m5(b,times,s)
        if i<0: continue
        for mode in modes:
            k=find_trigger(b,i,s['dir'],s['B'],mode)
            if k<0: continue
            entry=s['B'] if mode=='DIRECT' else b[k][4]
            o=outcome(b,atr,k,entry,s['dir'])
            if not o: continue
            mfe,mae=o; key=(s['tf'],mode)
            stats[key].append((mfe,mae,b[k][0]))
            rows.append({'tf':s['tf'],'mode':mode,'side':s['side'],'touch':s['touch'],
                         'entry_time':b[k][0],'entry':round(entry,3),'mfe12_m5atr':round(mfe,3),
                         'mae12_m5atr':round(mae,3),'ab_atr':s['ab_atr'],'p1p2_atr':s['p1p2_atr']})
    with open(OUT/'events.csv','w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    summary=[]
    for (tf,mode),x in sorted(stats.items()):
        days=max(1,(max(v[2] for v in x)-min(v[2] for v in x)).days+1)
        summary.append({'tf':tf,'mode':mode,'n':len(x),'per_day':round(len(x)/days,2),
                        'mfe_0.5_pct':round(100*sum(v[0]>=.5 for v in x)/len(x),1),
                        'mfe_1_pct':round(100*sum(v[0]>=1 for v in x)/len(x),1),
                        'mfe_1.5_pct':round(100*sum(v[0]>=1.5 for v in x)/len(x),1),
                        'mae_le_0.75_pct':round(100*sum(v[1]<=.75 for v in x)/len(x),1)})
    with open(OUT/'summary.csv','w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(summary[0].keys())); w.writeheader(); w.writerows(summary)
    for r in summary: print(r)

if __name__=='__main__':
    main()
