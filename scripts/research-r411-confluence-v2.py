# Đo 411 khi B trùng vùng cấu trúc/SnR đã biết trước thời điểm chạm.
# Mục tiêu: tìm lọc mềm để giảm nhiễu mà không làm bot đói lệnh.
import argparse, csv, importlib.util, sys
from bisect import bisect_left
from datetime import datetime, timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
COMMON=Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411"
DEFAULT_SETUPS=ROOT/"local/r411-doublebreak-v3/setups.csv"
DEFAULT_OUT=ROOT/"local/r411-confluence-v2"

def imod(name,file):
    s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
MAP=imod('rmap',ROOT/'scripts/research-r411-map.py')
SR=imod('sr',ROOT/'scripts/research-r411-scalp-r.py')

def load_tf(tf):
    b=MAP.load_bars(COMMON/f'candles_XAUUSDm_{tf}.csv',0); return b,MAP.wilder_atr(b)

def build_zones(tf,b,atr):
    z=MAP.detect_swings(tf,b,atr,3,12,1.5)
    z+=MAP.detect_clusters(tf,b,atr,3)
    z+=MAP.detect_rare(tf,b,atr,.25,.60)
    return z

def load_m5(path=None):
    if not path: return SR.load_m5()
    out=[]
    with open(path,encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f,delimiter=';'):
            spread=float(r['spread_price']) if r.get('spread_price') not in (None,'') else int(r['spread'])*.001
            out.append((datetime.strptime(r['time'],'%Y.%m.%d %H:%M:%S'),float(r['open']),float(r['high']),float(r['low']),float(r['close']),spread))
    return out
def state_before(z,b,times,touch):
    if z.known>=len(b) or b[z.known].t>=touch: return None
    role=z.role; fresh=True; last=z.known
    end=bisect_left(times,touch)
    for j in range(z.known+1,end):
        x=b[j]
        touched=x.h>=z.bottom and x.l<=z.top
        if touched: fresh=False
        if role>0 and x.c<z.level:
            role=-1; fresh=True; last=j
        elif role<0 and x.c>z.level:
            role=+1; fresh=True; last=j
    return role,fresh,last

def setup_rows(setups=DEFAULT_SETUPS):
    out=[]
    with open(setups,encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f):
            if r['tf'] not in ('M15','M30','H1') or r['state']!='USED' or not r['touch']: continue
            out.append({'tf':r['tf'],'side':1 if r['side']=='BUY' else -1,'side_name':r['side'],
                        'B':float(r['B']),'touch':datetime.strptime(r['touch'],'%Y-%m-%d %H:%M:%S'),
                        'ab':float(r['ab_atr']),'leg':float(r['p1p2_atr'])})
    return out

def first_touch_m5(m5,times,s):
    span={'M15':15,'M30':30,'H1':60}[s['tf']]; i=bisect_left(times,s['touch']); end=s['touch']+timedelta(minutes=span)
    while i<len(m5) and m5[i][0]<end:
        if m5[i][2]>=s['B']>=m5[i][3]: return i
        i+=1
    return -1
def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--setups',default=str(DEFAULT_SETUPS)); ap.add_argument('--out',default=str(DEFAULT_OUT)); ap.add_argument('--m5',default=''); args=ap.parse_args()
    setups=Path(args.setups); outdir=Path(args.out); outdir.mkdir(parents=True,exist_ok=True)
    hist={}; zones={}; times={}
    for tf in ('M30','H1','H4','D1'):
        b,a=load_tf(tf); hist[tf]=(b,a); times[tf]=[x.t for x in b]; zones[tf]=build_zones(tf,b,a)
    m5=load_m5(args.m5 or None); t5=[x[0] for x in m5]; a5=SR.atr14(m5)
    rows=[]
    for s in setup_rows(setups):
        i5=first_touch_m5(m5,t5,s)
        if i5<0: continue
        flags={'struct':0,'struct_fresh':0,'rare_fresh':0,'higher':0,'parent':0}; matched=[]
        minw={'M15':1,'M30':1,'H1':2}[s['tf']]
        parent_tfs={'M15':('H1','H4','D1'),'M30':('H4','D1'),'H1':('H4','D1')}[s['tf']]
        for tf in ('M30','H1','H4','D1'):
            if MAP.TF_WEIGHT[tf]<minw: continue
            b,_=hist[tf]
            for z in zones[tf]:
                if z.known>=len(b) or b[z.known].t>=s['touch']: continue
                pad=.08*z.atr
                if not (z.bottom-pad<=s['B']<=z.top+pad or abs(s['B']-z.level)<=pad): continue
                st=state_before(z,b,times[tf],s['touch'])
                if not st or st[0]!=s['side']: continue
                fam=z.family; fresh=st[1]
                if fam.startswith(('SWING_','CLUSTER_')):
                    flags['struct']=1; flags['struct_fresh']|=int(fresh)
                    if tf in ('H4','D1'): flags['higher']=1
                    if tf in parent_tfs: flags['parent']=1
                    matched.append(tf+':'+fam+('F' if fresh else ''))
                elif fresh and z.strength>=.70 and fam.startswith(('GAP_','DOJI_','CLASSIC_')):
                    flags['rare_fresh']=1
                    if tf in ('H4','D1'): flags['higher']=1
                    if tf in parent_tfs: flags['parent']=1
                    matched.append(tf+':'+fam+'F')
        e={'time':m5[i5][0],'entry':s['B'],'side':s['side']}
        for tp in (1.0,1.5,2.0):
            r=SR.first_hit(m5,t5,a5,e,tp)
            rows.append({'tf':s['tf'],'side':s['side_name'],'touch':s['touch'],'B':s['B'],'ab':s['ab'],'leg':s['leg'],
                         **flags,'tp':tp,'result':r,'matches':'|'.join(matched[:12])})
    with open(outdir/'events.csv','w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    for tf in ('M15','M30','H1'):
        print('\n'+tf)
        for name,cond in [('ALL',lambda r:1),('STRUCT',lambda r:r['struct']),('STRUCT_FRESH',lambda r:r['struct_fresh']),
                          ('RARE_FRESH',lambda r:r['rare_fresh']),('ANY_CONF',lambda r:r['struct'] or r['rare_fresh']),
                          ('PARENT_CONF',lambda r:r['parent']),('HIGHER_CONF',lambda r:r['higher'])]:
            x=[r for r in rows if r['tf']==tf and r['tp']==2.0 and cond(r)]
            if not x: continue
            w=sum(r['result']=='W' for r in x); l=sum(r['result'] in ('L','AMB') for r in x)
            print(name,'n',len(x),'win2R',round(100*w/len(x),1),'expR',round((2*w-l)/len(x),3))

if __name__=='__main__': main()
