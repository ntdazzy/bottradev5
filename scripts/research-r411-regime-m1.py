# Kiem tra route M15/M30 va trang thai thi truong bang M1.
# 2025 chi la du lieu nen M1; 2026 doi chieu voi tick that rieng.
import csv, importlib.util, sys, statistics
from bisect import bisect_left
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
COMMON=Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411"
BOTVANG=Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/BotVang"
def imod(name,file):
    s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s)
    sys.modules[name]=m; s.loader.exec_module(m); return m
V3=imod('regv3',ROOT/'scripts/research-r411-route-v3.py'); RB=V3.RB

def load_m1():
    out=[]
    for name in ('bars_XAUUSDm_M1_20250101.csv','bars_XAUUSDm_M1_20260105.csv'):
        with open(BOTVANG/name,encoding='utf-8-sig',newline='') as f:
            for r in csv.DictReader(f,delimiter=';'):
                out.append((datetime.strptime(r['time'],'%Y.%m.%d %H:%M:%S'),float(r['open']),float(r['high']),float(r['low']),float(r['close']),float(r['spread_price'])))
    out.sort(key=lambda x:x[0])
    return out

def first_cross(m1,times,s):
    i=bisect_left(times,s['time']); end=s['time'].timestamp()+5*60
    while i<len(m1) and m1[i][0].timestamp()<end:
        if m1[i][3]<=s['signal']<=m1[i][2]: return i
        i+=1
    return -1
def simulate(m1,i,s,atr,tp,be_at=0.0,horizon=240):
    side=s['side']; spread=m1[i][5]; entry=s['signal']+(spread if side>0 else 0.0)
    risk=max(atr,1e-9); stop=entry-side*risk; target=entry+side*tp*risk; be=False
    for j in range(i,min(len(m1),i+horizon)):
        hi=m1[j][2]+(m1[j][5] if side<0 else 0.0); lo=m1[j][3]+(m1[j][5] if side<0 else 0.0)
        hit_stop=(lo<= (entry if be else stop)) if side>0 else (hi>= (entry if be else stop))
        hit_tp=(hi>=target) if side>0 else (lo<=target)
        hit_be=(hi>=entry+side*be_at*risk) if side>0 else (lo<=entry+side*be_at*risk)
        if hit_stop: return 0.0 if be else -1.0
        if hit_tp: return tp
        if be_at>0 and not be and hit_be: be=True
    x=m1[min(len(m1)-1,i+horizon-1)]; px=x[4]+(x[5] if side<0 else 0.0)
    return side*(px-entry)/risk

def simulate_recovery(m1,i,s,atr,arm=.4,horizon=240):
    side=s['side']; spread=m1[i][5]; entry=s['signal']+(spread if side>0 else 0.0); risk=max(atr,1e-9)
    stop=entry-side*risk; target=entry+side*2*risk; armed=False
    for j in range(i,min(len(m1),i+horizon)):
        hi=m1[j][2]+(m1[j][5] if side<0 else 0.0); lo=m1[j][3]+(m1[j][5] if side<0 else 0.0)
        loss=lo<=stop if side>0 else hi>=stop; win=hi>=target if side>0 else lo<=target
        if loss: return -1.0
        if win: return 2.0
        recovered=hi>=entry if side>0 else lo<=entry
        if armed and recovered: return 0.0
        adverse=(entry-lo)/risk if side>0 else (hi-entry)/risk
        if adverse>=arm: armed=True
    x=m1[min(len(m1)-1,i+horizon-1)]; px=x[4]+(x[5] if side<0 else 0.0)
    return side*(px-entry)/risk

def features(m5,atr,k,side):
    q=k-1
    if q<300: return None
    closes=[x[4] for x in m5]
    dif=[abs(closes[z]-closes[z-1]) for z in range(q-23,q+1)]
    eff=abs(closes[q]-closes[q-24])/max(sum(dif),1e-9)
    rel=atr[q]/max(statistics.median(atr[q-288:q]),1e-9)
    trend=side*(closes[q]-closes[q-24])/max(atr[q],1e-9)
    r6=sum(m5[z][2]-m5[z][3] for z in range(q-5,q+1))/6
    r24=sum(m5[z][2]-m5[z][3] for z in range(q-23,q+1))/24
    return eff,rel,trend,r6/max(r24,1e-9)
def bucket(rows,key,cuts):
    print('\n'+key)
    lo=-1e99
    for hi in cuts+[1e99]:
        x=[r for r in rows if lo<=r[key]<hi]
        if x: print(round(lo,3),round(hi,3),'n',len(x),'avg',round(sum(r['r'] for r in x)/len(x),3),'2025',round(sum(r['r'] for r in x if r['year']==2025)/max(1,sum(r['year']==2025 for r in x)),3),'2026',round(sum(r['r'] for r in x if r['year']==2026)/max(1,sum(r['year']==2026 for r in x)),3))
        lo=hi

def main():
    m5,times5,atr,sig=RB.DCA.signals(); htf=RB.load_htf(); m1=load_m1(); times1=[x[0] for x in m1]; rows=[]
    for s in sig:
        if s['tf'] not in ('M15','M30') or s['time'].year not in (2025,2026) or not V3.standard(m5,s): continue
        rb=RB.road_for(s,htf); risk0=abs(s['entry']-s['stop']); rr=rb[0]/risk0 if rb and risk0 else 99
        if 1<=rr<2: continue
        i=first_cross(m1,times1,s)
        if i<0: continue
        f=features(m5,atr,s['k'],s['side'])
        if not f: continue
        tp,be=(2.0,0.0) if s['tf']=='M15' else (3.0,2.0)
        r2=simulate(m1,i,s,atr[s['k']],2.0,0.0)
        r=simulate(m1,i,s,atr[s['k']],tp,be)
        rrec40=simulate_recovery(m1,i,s,atr[s['k']],.4)
        sd=dict(s); sd['signal']=s['signal']-s['side']*.30*atr[s['k']]
        idp=first_cross(m1,times1,sd); rdeep=simulate(m1,idp,sd,atr[s['k']],2.0,0.0) if idp>=0 else ''
        through=1 if s['side']*(m5[s['k']][4]-s['signal'])<0 else 0
        rows.append({'time':s['time'].isoformat(),'year':s['time'].year,'month':s['time'].month,'tf':s['tf'],'side':s['side'],'r':r,'r2':r2,'rrec40':rrec40,'rdeep':rdeep,'through':through,'eff':f[0],'atrrel':f[1],'trend':f[2],'burst':f[3]})
    with open(ROOT/'local/r411-regime-m1.csv','w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    for y in (2025,2026):
        x=[r for r in rows if r['year']==y]
        print('YEAR',y,'n',len(x),'runner',round(sum(r['r'] for r in x)/len(x),3),'base2',round(sum(r['r2'] for r in x)/len(x),3))
        for tf in ('M15','M30'):
            z=[r for r in x if r['tf']==tf]; print(tf,len(z),'runner',round(sum(r['r'] for r in z)/len(z),3),'base2',round(sum(r['r2'] for r in z)/len(z),3))
        for m in sorted(set(r['month'] for r in x)):
            z=[r for r in x if r['month']==m]; print('M',m,len(z),round(sum(r['r'] for r in z)/len(z),3))
    bucket(rows,'eff',[.10,.20,.30,.45,.60])
    bucket(rows,'atrrel',[.75,.90,1.0,1.10,1.30])
    bucket(rows,'trend',[-2,-1,0,1,2])
    bucket(rows,'burst',[.70,.90,1.10,1.30])
    print('\nM30 runner delta by burst')
    for lo,hi in ((0,.9),(.9,1.1),(1.1,1.3),(1.3,99)):
        for y in (2025,2026):
            z=[r for r in rows if r['tf']=='M30' and r['year']==y and lo<=r['burst']<hi]
            if z: print(lo,hi,y,'n',len(z),'runner',round(sum(r['r'] for r in z)/len(z),3),'base2',round(sum(r['r2'] for r in z)/len(z),3),'delta',round(sum(r['r']-r['r2'] for r in z)/len(z),3))
if __name__=='__main__': main()
