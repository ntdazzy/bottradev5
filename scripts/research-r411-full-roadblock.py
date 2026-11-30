# Kiem roadblock tren route R411 day du 2023-2026.
# Chi nghien cuu offline; khong gui lenh.
import csv, importlib.util, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(name,file):
    s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s)
    sys.modules[name]=m; s.loader.exec_module(m); return m
FR=imod('frfullrb',ROOT/'scripts/research-r411-full-route.py')
RB=imod('rbfullrb',ROOT/'scripts/research-r411-roadblock.py')

def main():
    b=FR.load_m5(); times=[x[0] for x in b]; atr=FR.atr14(b); htf=RB.load_htf(); rows=[]
    with open(FR.EVENTS,encoding='utf-8-sig',newline='') as f:
        ev=[r for r in csv.DictReader(f) if r['tp']=='2.0' and FR.grade(r)]
    for r in ev:
        i=FR.first_touch(b,times,r)
        if i<0: continue
        side=1 if r['side']=='BUY' else -1; B=float(r['B'])
        if r['tf'] in ('M15','M30'):
            if not FR.standard(b,i,B,side): continue
            val=FR.sim_direct(b,atr,i,B,side)
        else: val=FR.sim_h1(b,atr,i,side)
        if val is None: continue
        rb=RB.road_for({'time':FR.dt(r['touch']),'entry':B,'side':side},htf)
        road_r=rb[0]/max(atr[i],1e-9) if rb else 99.0
        feat=FR.feat(b,atr,i,side)
        if feat: rows.append({'time':FR.dt(r['touch']),'year':int(r['touch'][:4]),'tf':r['tf'],'side':side,'r':val,'road_r':road_r,'burst':feat[3]})
    for label,cond in [('ALL',lambda q:True),('NO_1_2R',lambda q:not (1<=q['road_r']<2))]:
        print('\n'+label)
        for y in (2023,2024,2025,2026):
            for tf in ('M15','M30','H1'):
                z=[q['r'] for q in rows if q['year']==y and q['tf']==tf and cond(q)]
                if z: print(y,tf,'n',len(z),'avg',round(sum(z)/len(z),3))
    print('\nM15 core: roadblock + burst>=0.9 + bo lap 60m')
    z=[q for q in rows if q['tf']=='M15' and q['burst']>=.9 and not (1<=q['road_r']<2)]
    z.sort(key=lambda q:q['time']); kept=[]; last=None
    for q in z:
        if last is None or q['side']!=last['side'] or (q['time']-last['time']).total_seconds()>3600:
            kept.append(q); last=q
        else:
            last=q
    for y in (2023,2024,2025,2026):
        a=[q['r'] for q in kept if q['year']==y]
        eq=peak=dd=0.0
        for v in a:
            eq+=v; peak=max(peak,eq); dd=max(dd,peak-eq)
        print(y,'n',len(a),'avg',round(eq/len(a),3) if a else 0,'maxDD',round(dd,1))

if __name__=='__main__': main()