# Trang thai thi truong = ty le cac setup gan day dong xuyen vung.
# Chi dung thong tin setup truoc do; 2026 dung ket qua tick that.
import csv
from collections import deque
from datetime import datetime
from pathlib import Path
COMMON=Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411"
def dt(s): return datetime.strptime(s,'%Y.%m.%d %H:%M:%S')
def load(name):
    with open(COMMON/name,encoding='utf-8-sig',newline='') as f: return {r['id']:r for r in csv.DictReader(f,delimiter=';')}
def main():
    base=load('diag_followthrough.csv'); deep=load('diag_depth030.csv'); rec40=load('diag_rec040.csv')
    bars={}
    with open(COMMON/'candles_XAUUSDm_M5.csv',encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f,delimiter=';'): bars[dt(r['time'])]=float(r['close'])
    seq=[]
    for rid,r in base.items():
        if r['status'] in ('missing','no_trigger'): continue
        t=dt(r['bar_time']); close=bars.get(t)
        if close is None: continue
        side=int(r['dir']); level=float(r['level']); through=side*(close-level)<0
        seq.append((t,rid,through,float(r['tick_r'])))
    seq.sort(); print('n',len(seq))
    for n in (10,20,30):
        for th in (.45,.50,.55,.60):
            hist=deque(maxlen=n); vals=[]; cautious=[]; normal=[]; may_c=0; may_n=0; hybrid=[]; rec_hybrid=[]; half=[]
            for t,rid,through,res in seq:
                rate=sum(hist)/len(hist) if len(hist)>=max(5,n//2) else None
                is_c=(rate is not None and rate>=th)
                (cautious if is_c else normal).append(res)
                if t.month==5:
                    if is_c: may_c+=1
                    else: may_n+=1
                d=deep.get(rid); dr=None
                if d and d['status'] not in ('missing','no_trigger'): dr=float(d['tick_r'])
                hybrid.append((dr if dr is not None else 0.0) if is_c else res)
                rr=rec40.get(rid); rec_r=float(rr['tick_r']) if rr and rr['status'] not in ('missing','no_trigger') else res
                rec_hybrid.append(rec_r if is_c else res)
                half.append(res*.5 if is_c else res)
                hist.append(1 if through else 0)
            ca=sum(cautious)/len(cautious) if cautious else 0; no=sum(normal)/len(normal) if normal else 0
            print('n',n,'th',th,'caut',len(cautious),round(ca,3),'normal',len(normal),round(no,3),
                  'maycov',round(may_c/max(1,may_c+may_n),2),'deepHybrid',round(sum(hybrid)/len(hybrid),3),
                  'rec40Hybrid',round(sum(rec_hybrid)/len(rec_hybrid),3),'halfRisk',round(sum(half)/len(half),3))
if __name__=='__main__': main()
