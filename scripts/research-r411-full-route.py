# Kiem route grade R411 tren M5 day du 2023-2026.
# M15/M30 vao B neu tiep can dung phia; H1 doi pha cuc tri nen cham.
import csv, importlib.util, sys, statistics
from bisect import bisect_left
from datetime import datetime, timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
EVENTS=ROOT/'local/r411-confluence-full-m5/events.csv'
M5=ROOT/'local/candles_XAUUSDm_M5_full.csv'
def dt(s): return datetime.strptime(s,'%Y.%m.%d %H:%M:%S') if '.' in s[:10] else datetime.fromisoformat(s)
def grade(r):
    if r['tf']=='M15': return r['struct_fresh']=='1' and r['rare_fresh']=='1' and r['higher']=='1'
    if r['tf']=='M30': return r['struct']=='1' and r['rare_fresh']=='1' and r['higher']=='1'
    if r['tf']=='H1': return r['struct_fresh']=='1' and r['rare_fresh']=='1'
    return False

def load_m5():
    out=[]
    with open(M5,encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f,delimiter=';'):
            out.append((dt(r['time']),float(r['open']),float(r['high']),float(r['low']),float(r['close']),float(r['spread_price'])))
    return out
def atr14(b):
    tr=[]; out=[]
    for i,x in enumerate(b):
        prev=b[i-1][4] if i else x[4]; v=max(x[2]-x[3],abs(x[2]-prev),abs(x[3]-prev)); tr.append(v)
        out.append(sum(tr)/len(tr) if i<14 else (out[-1]*13+v)/14)
    return out
def first_touch(b,times,r):
    t=dt(r['touch']); span={'M15':15,'M30':30,'H1':60}[r['tf']]; i=bisect_left(times,t); end=t+timedelta(minutes=span); B=float(r['B'])
    while i<len(b) and b[i][0]<end:
        if b[i][3]<=B<=b[i][2]: return i
        i+=1
    return -1
def standard(b,i,B,side):
    if i<1: return False
    return b[i-1][4]>=B and b[i][1]>=B if side>0 else b[i-1][4]<=B and b[i][1]<=B
def sim_direct(b,atr,i,B,side,h=48):
    entry=B+(b[i][5] if side>0 else 0); risk=max(atr[i],1e-9); stop=entry-side*risk; target=entry+side*2*risk
    hi=b[i][2]+(b[i][5] if side<0 else 0); lo=b[i][3]+(b[i][5] if side<0 else 0)
    if (lo<=stop if side>0 else hi>=stop): return -1.0
    for j in range(i+1,min(len(b),i+1+h)):
        hi=b[j][2]+(b[j][5] if side<0 else 0); lo=b[j][3]+(b[j][5] if side<0 else 0)
        loss=lo<=stop if side>0 else hi>=stop; win=hi>=target if side>0 else lo<=target
        if loss: return -1.0
        if win: return 2.0
    x=b[min(len(b)-1,i+h)]; px=x[4]+(x[5] if side<0 else 0); return side*(px-entry)/risk
def feat(b,atr,i,side):
    q=i-1
    if q<300: return None
    dif=[abs(b[z][4]-b[z-1][4]) for z in range(q-23,q+1)]
    eff=abs(b[q][4]-b[q-24][4])/max(sum(dif),1e-9)
    atrrel=atr[q]/max(statistics.median(atr[q-288:q]),1e-9)
    trend=side*(b[q][4]-b[q-24][4])/max(atr[q],1e-9)
    r6=sum(b[z][2]-b[z][3] for z in range(q-5,q+1))/6
    r24=sum(b[z][2]-b[z][3] for z in range(q-23,q+1))/24
    return eff,atrrel,trend,r6/max(r24,1e-9)

def sim_h1(b,atr,i,side,h=48):
    ref=b[i][2] if side>0 else b[i][3]; k=-1
    for j in range(i,min(len(b),i+4)):
        if side>0 and b[j][4]>ref: k=j; break
        if side<0 and b[j][4]<ref: k=j; break
    if k<0: return None
    signal=b[k][4]; entry=signal+(b[k][5] if side>0 else 0); risk=max(atr[k],1e-9); stop=entry-side*risk; target=entry+side*2*risk
    for j in range(k+1,min(len(b),k+1+h)):
        hi=b[j][2]+(b[j][5] if side<0 else 0); lo=b[j][3]+(b[j][5] if side<0 else 0)
        loss=lo<=stop if side>0 else hi>=stop; win=hi>=target if side>0 else lo<=target
        if loss: return -1.0
        if win: return 2.0
    x=b[min(len(b)-1,k+h)]; px=x[4]+(x[5] if side<0 else 0); return side*(px-entry)/risk

def main():
    b=load_m5(); times=[x[0] for x in b]; atr=atr14(b); rows=[]
    with open(EVENTS,encoding='utf-8-sig',newline='') as f:
        ev=[r for r in csv.DictReader(f) if r['tp']=='2.0' and grade(r)]
    for r in ev:
        i=first_touch(b,times,r)
        if i<0: continue
        side=1 if r['side']=='BUY' else -1; B=float(r['B'])
        if r['tf'] in ('M15','M30'):
            if not standard(b,i,B,side): continue
            val=sim_direct(b,atr,i,B,side)
        else: val=sim_h1(b,atr,i,side)
        f=feat(b,atr,i,side)
        if val is not None and f:
            through=1 if side*(b[i][4]-B)<0 else 0
            rows.append({'time':r['touch'],'year':int(r['touch'][:4]),'tf':r['tf'],'side':side,'B':B,'r':val,'through':through,
                         'eff':f[0],'atrrel':f[1],'trend':f[2],'burst':f[3]})
    with open(ROOT/'local/r411-full-route.csv','w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    for y in (2023,2024,2025,2026):
        print('\nYEAR',y)
        for tf in ('M15','M30','H1'):
            z=[q['r'] for q in rows if q['tf']==tf and q['year']==y]
            if z: print(tf,'n',len(z),'avgR',round(sum(z)/len(z),3),'pos%',round(100*sum(v>0 for v in z)/len(z),1))
if __name__=='__main__': main()
