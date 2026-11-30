#!/usr/bin/env python3
import csv, os, calendar, hashlib
from pathlib import Path
from datetime import datetime
ROOT=Path(__file__).resolve().parents[1]
BASE=Path(os.environ['APPDATA'])/'MetaQuotes'/'Terminal'/'Common'/'Files'/'BotVang'
F1=BASE/'bars_XAUUSDm_M1_20230102.csv'; F2=BASE/'bars_XAUUSDm_M1_20260105.csv'
D=ROOT/'local'/'wave3-v1'; IN=D/'signals.csv'; OUT=D/'signals_features.csv'
LOCK=D/'definition_lock.txt'; LOCK_SHA='18af15a3364e63961279186b6f764b2bbef91401236a0e038a8b285caa2e5743'
FMT='%Y.%m.%d %H:%M:%S'
def pt(s): return calendar.timegm(datetime.strptime(s,FMT).timetuple())
def check():
    if hashlib.sha256(LOCK.read_bytes()).hexdigest()!=LOCK_SHA: raise SystemExit('LOCK CHANGED')
def load_m1():
    d={}
    for p in (F1,F2):
        with open(p,encoding='utf-8-sig',newline='') as f:
            for r in csv.DictReader(f,delimiter=';'):
                d[pt(r['time'])]=(float(r['open']),float(r['high']),float(r['low']),float(r['close']))
    return [(t,*d[t]) for t in sorted(d)]

def resample(a,sec):
    out=[]; cur=None; b=[]
    for row in a:
        k=(row[0]//sec)*sec
        if cur is None: cur=k
        if k!=cur:
            out.append((cur,b[0][1],max(x[2] for x in b),min(x[3] for x in b),b[-1][4])); cur=k; b=[]
        b.append(row)
    if b: out.append((cur,b[0][1],max(x[2] for x in b),min(x[3] for x in b),b[-1][4]))
    return out

def piv(b,i,n=3):
    if i<n or i+n>=len(b): return (False,False)
    h=b[i][2]; l=b[i][3]
    ph=all(h>=b[i-k][2] for k in range(1,n+1)) and all(h>b[i+k][2] for k in range(1,n+1))
    pl=all(l<=b[i-k][3] for k in range(1,n+1)) and all(l<b[i+k][3] for k in range(1,n+1))
    return ph,pl

class ActiveTF:
    def __init__(self,bars,sec,name): self.b=bars; self.sec=sec; self.name=name; self.j=0; self.res=[]; self.sup=[]
    def advance(self,T):
        while self.j<len(self.b) and self.b[self.j][0]+self.sec<=T:
            close=self.b[self.j][4]
            self.res=[x for x in self.res if close<=x]
            self.sup=[x for x in self.sup if close>=x]
            p=self.j-3
            if p>=3:
                ph,pl=piv(self.b,p,3)
                if ph and close<=self.b[p][2]: self.res.append(self.b[p][2])
                if pl and close>=self.b[p][3]: self.sup.append(self.b[p][3])
            self.j+=1

def main():
    check(); m1=load_m1(); tfs=[ActiveTF(resample(m1,1800),1800,'M30'),ActiveTF(resample(m1,3600),3600,'H1')]
    with open(IN,encoding='utf-8-sig',newline='') as f: sig=list(csv.DictReader(f,delimiter=';'))
    sig.sort(key=lambda r:(r['known_time'],r['signal_id']))
    for r in sig:
        T=pt(r['known_time']); entry=float(r['entry']); risk=float(r['risk_price']); side=r['side']
        best=None
        for tf in tfs:
            tf.advance(T)
            if side=='BUY':
                vals=[x for x in tf.res if x>entry]
                if vals:
                    lv=min(vals); dist=lv-entry
                    if best is None or dist<best[0]: best=(dist,tf.name,lv)
            else:
                vals=[x for x in tf.sup if x<entry]
                if vals:
                    lv=max(vals); dist=entry-lv
                    if best is None or dist<best[0]: best=(dist,tf.name,lv)
        r['obstacle_R']=999.0 if best is None else best[0]/risk
        r['obstacle_tf']='' if best is None else best[1]
        r['obstacle_level']='' if best is None else best[2]
    with open(OUT,'w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(sig[0].keys()),delimiter=';'); w.writeheader(); w.writerows(sig)
    from collections import Counter
    bins=Counter('<1' if float(r['obstacle_R'])<1 else '1-2' if float(r['obstacle_R'])<2 else '2-3' if float(r['obstacle_R'])<3 else '>=3/none' for r in sig)
    print('signals',len(sig),'obstacle bins',bins,'->',OUT)
if __name__=='__main__': main()
