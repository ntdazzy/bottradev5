# Doi chieu trang thai 'nhieu vung bi xuyen' tren du lieu M1 2025-2026.
import csv
from collections import deque
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def main():
    with open(ROOT/'local/r411-regime-m1.csv',encoding='utf-8-sig',newline='') as f: rows=list(csv.DictReader(f))
    rows.sort(key=lambda r:r['time'])
    for n in (10,20,30):
        for th in (.45,.50,.55,.60):
            hist=deque(maxlen=n); rec=[]
            for r in rows:
                rate=sum(hist)/len(hist) if len(hist)>=max(5,n//2) else None
                c=rate is not None and rate>=th
                base=float(r['r2']); deep=float(r['rdeep']) if r['rdeep']!='' else None; rec40=float(r['rrec40'])
                hybrid=(deep if deep is not None else 0.0) if c else base
                recHybrid=rec40 if c else base
                rec.append((int(r['year']),c,base,hybrid,recHybrid,int(r['month'])))
                hist.append(int(r['through']))
            print('\nn',n,'th',th)
            for y in (2025,2026):
                z=[q for q in rec if q[0]==y]; c=[q for q in z if q[1]]; normal=[q for q in z if not q[1]]
                may=[q for q in z if q[5]==5]
                print(y,'base',round(sum(q[2] for q in z)/len(z),3),'deepHybrid',round(sum(q[3] for q in z)/len(z),3),
                      'rec40Hybrid',round(sum(q[4] for q in z)/len(z),3),'caut',len(c),round(sum(q[2] for q in c)/len(c),3) if c else 0,
                      'normal',round(sum(q[2] for q in normal)/len(normal),3) if normal else 0,
                      'maycov',round(sum(q[1] for q in may)/len(may),2) if may else 0)
if __name__=='__main__': main()
