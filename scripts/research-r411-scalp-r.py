# Kiểm tra scalp theo R cho các trigger R411, có tính spread M5.
# Bắt đầu xét từ nến sau entry để tránh đo sai thứ tự trong chính nến entry.
import csv
from bisect import bisect_left
from collections import defaultdict
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
COMMON=Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411"
EVENTS=ROOT/"local/r411-approach-v1/events.csv"
OUT=ROOT/"local/r411-scalp-r-v1"; OUT.mkdir(parents=True,exist_ok=True)

def dt(s): return datetime.strptime(s,'%Y.%m.%d %H:%M:%S')
def load_m5():
    out=[]
    with open(COMMON/'candles_XAUUSDm_M5.csv',encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f,delimiter=';'):
            out.append((dt(r['time']),float(r['open']),float(r['high']),float(r['low']),float(r['close']),int(r['spread'])*0.001))
    return out

def atr14(b):
    tr=[]; out=[]
    for i,x in enumerate(b):
        prev=b[i-1][4] if i else x[4]; tr.append(max(x[2]-x[3],abs(x[2]-prev),abs(x[3]-prev)))
        out.append(sum(tr)/len(tr) if i<14 else (out[-1]*13+tr[-1])/14)
    return out
def load_events():
    out=[]
    with open(EVENTS,encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f):
            out.append({'tf':r['tf'],'base':r['base'],'mode':r['mode'],'approach':r['approach_ok'],
                        'side':1 if r['side']=='BUY' else -1,
                        'time':datetime.fromisoformat(r['entry_time']),'entry':float(r['entry'])})
    return out

def first_hit(b,times,atr,e,tp_r,stop_r=1.0,horizon=12):
    i=bisect_left(times,e['time'])
    if i>=len(b): return None
    R=max(atr[i],1e-9); spread=b[i][5]; p=e['entry']; side=e['side']
    if side>0:
        target=p+spread+tp_r*R; stop=p+spread-stop_r*R
    else:
        target=p-tp_r*R-spread; stop=p+stop_r*R-spread
    for j in range(i+1,min(len(b),i+1+horizon)):
        hi,lo=b[j][2],b[j][3]
        win = hi>=target if side>0 else lo<=target
        loss= lo<=stop if side>0 else hi>=stop
        if win and loss: return 'AMB'
        if loss: return 'L'
        if win: return 'W'
    return 'T'

def main():
    b=load_m5(); times=[x[0] for x in b]; atr=atr14(b); ev=load_events()
    rows=[]
    for tf in ('M30','H1'):
        for base in ('M1','M5'):
            for mode in ('DIRECT','REJECT','BREAK_TOUCH','REJECT_BREAK'):
                for app in ('0','1','ALL'):
                    x=[e for e in ev if e['tf']==tf and e['base']==base and e['mode']==mode and (app=='ALL' or e['approach']==app)]
                    if not x: continue
                    for tp in (1.0,1.5,2.0):
                        res=[first_hit(b,times,atr,e,tp) for e in x]; res=[r for r in res if r]
                        w=res.count('W'); l=res.count('L')+res.count('AMB'); t=res.count('T')
                        rows.append({'tf':tf,'base':base,'mode':mode,'approach':app,'tp_r':tp,'n':len(res),
                                     'win_pct':round(100*w/len(res),1),'loss_pct':round(100*l/len(res),1),
                                     'timeout_pct':round(100*t/len(res),1),
                                     'expect_r':round((w*tp-l)/len(res),3)})
    with open(OUT/'summary.csv','w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    for r in rows:
        if r['approach']=='ALL' and r['mode'] in ('DIRECT','REJECT','BREAK_TOUCH'):
            print(r)

if __name__=='__main__': main()
