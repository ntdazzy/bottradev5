# Do risk guard cho M15 core tren 2023-2026.
import csv, importlib.util, sys
from collections import deque
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(name,file):
    s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s)
    sys.modules[name]=m; s.loader.exec_module(m); return m
FR=imod('frrisk',ROOT/'scripts/research-r411-full-route.py')
RB=imod('rbrisk',ROOT/'scripts/research-r411-roadblock.py')

def build():
    b=FR.load_m5(); times=[x[0] for x in b]; atr=FR.atr14(b); htf=RB.load_htf(); out=[]
    with open(FR.EVENTS,encoding='utf-8-sig',newline='') as f: ev=[r for r in csv.DictReader(f) if r['tf']=='M15' and r['tp']=='2.0' and FR.grade(r)]
    for r in ev:
        i=FR.first_touch(b,times,r)
        if i<0: continue
        side=1 if r['side']=='BUY' else -1; B=float(r['B'])
        if not FR.standard(b,i,B,side): continue
        feat=FR.feat(b,atr,i,side)
        if not feat or feat[3]<.9: continue
        rb=RB.road_for({'time':FR.dt(r['touch']),'entry':B,'side':side},htf); rr=rb[0]/max(atr[i],1e-9) if rb else 99
        if 1<=rr<2: continue
        through=side*(b[i][4]-B)<0
        out.append({'time':FR.dt(r['touch']),'year':int(r['touch'][:4]),'side':side,
                    'r':FR.sim_direct(b,atr,i,B,side),'through':through})
    out.sort(key=lambda q:q['time']); kept=[]; last=None
    for q in out:
        if last is None or q['side']!=last['side'] or (q['time']-last['time']).total_seconds()>3600: kept.append(q); last=q
        else: last=q
    return kept
def apply(rows,mode):
    taken=[]; day=None; day_r=0.0; losses=0
    for q in rows:
        d=q['time'].date()
        if d!=day: day=d; day_r=0.0; losses=0
        if mode=='DAY_-2R' and day_r<=-2: continue
        if mode=='DAY_2LOSS' and losses>=2: continue
        taken.append(q); day_r+=q['r']
        losses=losses+1 if q['r']<0 else 0
    return taken

def scale_through(rows,n=20,threshold=.50,scale=.50):
    # Giảm rủi ro khi các setup trước đó liên tục đóng xuyên vùng; không bỏ tín hiệu.
    hist=deque(maxlen=n); out=[]
    for q in rows:
        rate=sum(hist)/len(hist) if len(hist)>=max(5,n//2) else None
        z=dict(q)
        if rate is not None and rate>=threshold: z['r']*=scale
        out.append(z); hist.append(1 if q['through'] else 0)
    return out

def stats(rows,y):
    z=[q for q in rows if q['year']==y]; eq=peak=dd=0.0; ls=worst=0
    for q in z:
        eq+=q['r']; peak=max(peak,eq); dd=max(dd,peak-eq)
        ls=ls+1 if q['r']<0 else 0; worst=max(worst,ls)
    return len(z),eq/len(z) if z else 0,dd,worst,eq

def main():
    rows=build()
    for mode in ('BASE','DAY_-2R','DAY_2LOSS','THROUGH20_HALF'):
        if mode=='BASE': x=rows
        elif mode=='THROUGH20_HALF': x=scale_through(rows)
        else: x=apply(rows,mode)
        print('\n'+mode)
        for y in (2023,2024,2025,2026):
            n,a,dd,ls,total=stats(x,y); print(y,'n',n,'avg',round(a,3),'sum',round(total,1),'DD',round(dd,1),'LS',ls)
if __name__=='__main__': main()