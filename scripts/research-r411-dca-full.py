# Nghien cuu DCA R411 tren M15 core 2023-2026.
# DCA chi khi co setup moi cung chieu, gia tot hon, lenh dau con mo. Khong gui lenh.
import csv, importlib.util, sys
from collections import deque
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(name,file):
    s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s)
    sys.modules[name]=m; s.loader.exec_module(m); return m
FR=imod('frdcafull',ROOT/'scripts/research-r411-full-route.py')
RB=imod('rbdcafull',ROOT/'scripts/research-r411-roadblock.py')

def h1_entry(b,i,side):
    ref=b[i][2] if side>0 else b[i][3]
    for j in range(i,min(len(b),i+4)):
        if side>0 and b[j][4]>ref: return j,b[j][4]
        if side<0 and b[j][4]<ref: return j,b[j][4]
    return None

def make_signal(b,times,atr,r):
    i=FR.first_touch(b,times,r)
    if i<0: return None
    side=1 if r['side']=='BUY' else -1; B=float(r['B']); tf=r['tf']
    if tf in ('M15','M30'):
        if not FR.standard(b,i,B,side): return None
        k=i; signal=B; val=FR.sim_direct(b,atr,i,B,side)
    else:
        z=h1_entry(b,i,side)
        if not z: return None
        k,signal=z; val=FR.sim_h1(b,atr,i,side)
        if val is None: return None
    spread=b[k][5]; entry=signal+(spread if side>0 else 0.0); risk=max(atr[k],1e-9)
    return {'time':b[k][0],'touch':FR.dt(r['touch']),'k':k,'tf':tf,'side':side,
            'B':B,'entry':entry,'stop':entry-side*risk,'target':entry+side*2*risk,
            'risk':risk,'r':val}

def first_alive(b,a,k2):
    for j in range(a['k'],k2+1):
        hi=b[j][2]+(b[j][5] if a['side']<0 else 0.0)
        lo=b[j][3]+(b[j][5] if a['side']<0 else 0.0)
        if (lo<=a['stop'] if a['side']>0 else hi>=a['stop']): return False
        if (hi>=a['target'] if a['side']>0 else lo<=a['target']): return False
    return True

def dedup(sig):
    out=[]; seen=set()
    for s in sorted(sig,key=lambda q:(q['time'],q['tf'],q['side'],q['entry'])):
        key=(s['time'],s['tf'],s['side'])
        if key in seen: continue
        seen.add(key); out.append(s)
    return out

def stats(vals):
    if not vals: return (0,0,0)
    eq=peak=dd=0.0
    for v in vals: eq+=v; peak=max(peak,eq); dd=max(dd,peak-eq)
    return len(vals),eq/len(vals),dd

def build():
    b=FR.load_m5(); times=[x[0] for x in b]; atr=FR.atr14(b); htf=RB.load_htf()
    with open(FR.EVENTS,encoding='utf-8-sig',newline='') as f:
        ev=[r for r in csv.DictReader(f) if r['tp']=='2.0' and FR.grade(r)]
    allsig=[]
    for r in ev:
        s=make_signal(b,times,atr,r)
        if s: allsig.append(s)
    allsig=dedup(allsig)
    core=[]
    for s in allsig:
        if s['tf']!='M15': continue
        feat=FR.feat(b,atr,s['k'],s['side'])
        if not feat or feat[3]<.9: continue
        rb=RB.road_for({'time':s['touch'],'entry':s['B'],'side':s['side']},htf)
        rr=rb[0]/max(atr[s['k']],1e-9) if rb else 99.0
        if 1<=rr<2: continue
        q=dict(s); q['through']=s['side']*(b[s['k']][4]-s['B'])<0; core.append(q)
    core.sort(key=lambda q:q['time']); kept=[]; last=None
    for q in core:
        if last is None or q['side']!=last['side'] or (q['time']-last['time']).total_seconds()>3600:
            kept.append(q); last=q
        else: last=q
    hist=deque(maxlen=20)
    for q in kept:
        q['cautious']=len(hist)>=10 and sum(hist)/len(hist)>=.50
        hist.append(1 if q['through'] else 0)
    return b,kept,allsig

def find_adds(b,core,allsig,window_min=60,allow=('M15',)):
    pairs=[]
    for a in core:
        end=a['time'].timestamp()+window_min*60; sel=None
        for s in allsig:
            if s['time']<=a['time']: continue
            if s['time'].timestamp()>end: break
            if s['tf'] not in allow or s['side']!=a['side']: continue
            better=s['entry']<a['entry'] if a['side']>0 else s['entry']>a['entry']
            if not better or not first_alive(b,a,s['k']): continue
            sel=s; break
        if sel: pairs.append((a,sel))
    return pairs

def report(core,pairs,label):
    print('\n'+label,'pairs',len(pairs),'rate%',round(100*len(pairs)/len(core),1))
    pmap={id(a):s for a,s in pairs}
    for y in (2023,2024,2025,2026):
        py=[(a,s) for a,s in pairs if a['time'].year==y]
        if py:
            r1=[a['r'] for a,s in py]; r2=[s['r'] for a,s in py]
            print(y,'pair_n',len(py),'first',round(sum(r1)/len(r1),3),'second',round(sum(r2)/len(r2),3),
                  'basket50',round(sum(.5*a['r']+.5*s['r'] for a,s in py)/len(py),3),
                  'caut%',round(100*sum(a['cautious'] for a,s in py)/len(py),1))
    for mode in ('BASE','RES75','RES67','ADD25','ADD50','ADD50_NORMAL'):
        print(mode,end=' ')
        for y in (2023,2024,2025,2026):
            vals=[]
            for a in core:
                if a['time'].year!=y: continue
                s=pmap.get(id(a))
                if mode=='BASE': v=a['r']
                elif mode=='RES75': v=.75*a['r']+(.25*s['r'] if s else 0)
                elif mode=='RES67': v=.67*a['r']+(.33*s['r'] if s else 0)
                elif mode=='ADD25': v=a['r']+(.25*s['r'] if s else 0)
                elif mode=='ADD50': v=a['r']+(.5*s['r'] if s else 0)
                else: v=a['r']+(.5*s['r'] if s and not a['cautious'] else 0)
                vals.append(v)
            n,av,dd=stats(vals); print(y,round(av,3),round(dd,1),end=' | ')
        print()

def main():
    b,core,allsig=build()
    print('core',len(core),'all_grade',len(allsig))
    for win in (30,60,120):
        p=find_adds(b,core,allsig,win,('M15',))
        report(core,p,f'M15_ADD_{win}m')
    p=find_adds(b,core,allsig,60,('M15','M30'))
    report(core,p,'M15_M30_ADD_60m')

if __name__=='__main__': main()
