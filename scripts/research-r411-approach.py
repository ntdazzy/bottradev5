# Nghiên cứu cách giá đi vào vùng 411 và trigger scalp M1/M5.
# Không gửi lệnh. Chỉ dùng dữ liệu đã biết tại thời điểm entry.
import csv
from bisect import bisect_left
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
COMMON=Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411"
SETUPS=ROOT/"local/r411-doublebreak-v2/setups.csv"
OUT=ROOT/"local/r411-approach-v1"; OUT.mkdir(parents=True,exist_ok=True)

def dt(s): return datetime.strptime(s,"%Y.%m.%d %H:%M:%S")
def load(tf):
    out=[]
    with open(COMMON/f"candles_XAUUSDm_{tf}.csv",encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f,delimiter=';'):
            out.append((dt(r['time']),float(r['open']),float(r['high']),float(r['low']),float(r['close'])))
    return out
def atr14(b):
    tr=[]; out=[]
    for i,x in enumerate(b):
        prev=b[i-1][4] if i else x[4]
        tr.append(max(x[2]-x[3],abs(x[2]-prev),abs(x[3]-prev)))
        if i<14: out.append(sum(tr)/len(tr))
        else: out.append((out[-1]*13+tr[-1])/14)
    return out

def load_setups():
    out=[]
    with open(SETUPS,encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f):
            if r['tf'] not in ('M30','H1') or r['state']!='USED' or not r['touch']: continue
            out.append({'tf':r['tf'],'side':r['side'],'dir':1 if r['side']=='BUY' else -1,
                        'B':float(r['B']),'touch':datetime.strptime(r['touch'],'%Y-%m-%d %H:%M:%S'),
                        'ab':float(r['ab_atr']),'leg':float(r['p1p2_atr'])})
    return out

def first_touch(b,times,s,minutes):
    i=bisect_left(times,s['touch']); end=s['touch']+timedelta(minutes=minutes)
    while i<len(b) and b[i][0]<end:
        if b[i][2]>=s['B']>=b[i][3]: return i
        i+=1
    return -1
def approach_ok(b,i,side,lookback=6):
    if i<lookback+1: return False
    delta=b[i-1][4]-b[i-lookback][4]
    return delta<0 if side>0 else delta>0

def trigger(b,i,side,level,mode):
    if mode=='DIRECT': return i
    if mode=='REJECT':
        x=b[i]
        ok=x[4]>level if side>0 else x[4]<level
        return i if ok else -1
    if mode=='BREAK_TOUCH':
        ref=b[i][2] if side>0 else b[i][3]
        for j in range(i+1,min(len(b),i+7)):
            if (b[j][4]>ref if side>0 else b[j][4]<ref): return j
        return -1
    if mode=='REJECT_BREAK':
        x=b[i]
        if not (x[4]>level if side>0 else x[4]<level): return -1
        ref=x[2] if side>0 else x[3]
        for j in range(i+1,min(len(b),i+7)):
            if (b[j][4]>ref if side>0 else b[j][4]<ref): return j
        return -1
    return -1

def outcome(m5,times5,atr5,t,entry,side,horizon=12):
    i=bisect_left(times5,t)
    if i>=len(m5): return None
    a=max(atr5[i],1e-9); hi=entry; lo=entry
    for j in range(i,min(len(m5),i+horizon)):
        hi=max(hi,m5[j][2]); lo=min(lo,m5[j][3])
    mfe=(hi-entry)/a if side>0 else (entry-lo)/a
    mae=(entry-lo)/a if side>0 else (hi-entry)/a
    return mfe,mae
def main():
    m1=load('M1'); m5=load('M5'); t1=[x[0] for x in m1]; t5=[x[0] for x in m5]; a5=atr14(m5)
    stats=defaultdict(list); rows=[]
    for s in load_setups():
        span=30 if s['tf']=='M30' else 60
        i5=first_touch(m5,t5,s,span); i1=first_touch(m1,t1,s,span)
        if i5<0 or i1<0: continue
        app=approach_ok(m5,i5,s['dir'])
        for base,b,ii in [('M5',m5,i5),('M1',m1,i1)]:
            for mode in ('DIRECT','REJECT','BREAK_TOUCH','REJECT_BREAK'):
                k=trigger(b,ii,s['dir'],s['B'],mode)
                if k<0: continue
                entry=s['B'] if mode=='DIRECT' else b[k][4]
                o=outcome(m5,t5,a5,b[k][0],entry,s['dir'])
                if not o: continue
                mfe,mae=o; key=(s['tf'],base,mode,'APP_OK' if app else 'APP_BAD')
                stats[key].append((mfe,mae,b[k][0]))
                rows.append({'tf':s['tf'],'base':base,'mode':mode,'approach_ok':int(app),
                             'side':s['side'],'entry_time':b[k][0],'entry':round(entry,3),
                             'mfe':round(mfe,3),'mae':round(mae,3),'ab_atr':s['ab'],'leg_atr':s['leg']})
    with open(OUT/'events.csv','w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    summary=[]
    for key,x in sorted(stats.items()):
        tf,base,mode,app=key
        days=max(1,(max(v[2] for v in x)-min(v[2] for v in x)).days+1)
        summary.append({'tf':tf,'base':base,'mode':mode,'approach':app,'n':len(x),
                        'per_day':round(len(x)/days,2),
                        'mfe1_pct':round(100*sum(v[0]>=1 for v in x)/len(x),1),
                        'mfe1_5_pct':round(100*sum(v[0]>=1.5 for v in x)/len(x),1),
                        'mae_le1_pct':round(100*sum(v[1]<=1 for v in x)/len(x),1)})
    with open(OUT/'summary.csv','w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(summary[0].keys())); w.writeheader(); w.writerows(summary)
    for r in summary:
        if r['mode'] in ('DIRECT','REJECT','BREAK_TOUCH'):
            print(r)

if __name__=='__main__': main()
