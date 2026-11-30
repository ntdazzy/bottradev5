# Nghiên cứu quản lý lệnh 411: ISL/HSL nhỏ, SL theo vùng sai, roadblock.
# Đây là phép thử mô hình hóa từ tài liệu; chưa phải luật EA cuối.
import csv, importlib.util, sys
from bisect import bisect_left
from datetime import datetime, timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
COMMON=Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411"
SRC=ROOT/"local/r411-confluence-v2/events.csv"
OUT=ROOT/"local/r411-management-v1"; OUT.mkdir(parents=True,exist_ok=True)

def imod(name,file):
    s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
MAP=imod('rmapmg',ROOT/'scripts/research-r411-map.py')
CF=imod('rcfmg',ROOT/'scripts/research-r411-confluence-v2.py')
SR=imod('rsrmg',ROOT/'scripts/research-r411-scalp-r.py')

def grade_ok(r):
    if r['tf']=='M15': return r['struct_fresh']=='1' and r['rare_fresh']=='1' and r['higher']=='1'
    if r['tf']=='M30': return r['struct']=='1' and r['rare_fresh']=='1' and r['higher']=='1'
    if r['tf']=='H1': return r['struct_fresh']=='1' and r['rare_fresh']=='1'
    return False
def load_setups():
    out=[]; seen=set()
    with open(SRC,encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f):
            if r['tp']!='2.0' or not grade_ok(r): continue
            k=(r['tf'],r['side'],r['touch'],r['B'])
            if k in seen: continue
            seen.add(k)
            out.append({'tf':r['tf'],'side':1 if r['side']=='BUY' else -1,'side_name':r['side'],
                        'touch':datetime.fromisoformat(r['touch']),'B':float(r['B'])})
    return out

def first_touch(m5,times,s):
    span={'M15':15,'M30':30,'H1':60}[s['tf']]
    i=bisect_left(times,s['touch']); end=s['touch']+timedelta(minutes=span)
    while i<len(m5) and m5[i][0]<end:
        if m5[i][2]>=s['B']>=m5[i][3]: return i
        i+=1
    return -1

def pivots_before(m5,i,side,look=18,n=2):
    a=max(n,i-look); pts=[]
    for j in range(a+n,i-n):
        if side>0 and all(m5[j][2]>=m5[j-k][2] and m5[j][2]>m5[j+k][2] for k in range(1,n+1)): pts.append(m5[j][2])
        if side<0 and all(m5[j][3]<=m5[j-k][3] and m5[j][3]<m5[j+k][3] for k in range(1,n+1)): pts.append(m5[j][3])
    return pts
def entry_index(m5,i,side,mode):
    if mode=='DIRECT': return i
    ref=m5[i][2] if side>0 else m5[i][3]
    if mode=='ENGULF_ISL':
        pts=pivots_before(m5,i,side)
        if not pts: return -1
        ref=pts[-1]
    limit=4 if mode=='ENGULF_TOUCH' else 7
    for j in range(i,min(len(m5),i+limit)):
        if side>0 and m5[j][4]>ref: return j
        if side<0 and m5[j][4]<ref: return j
    return -1

def load_zone_map():
    hist={}; zones={}; times={}
    for tf in ('M30','H1','H4','D1'):
        b,a=CF.load_tf(tf); hist[tf]=(b,a); zones[tf]=CF.build_zones(tf,b,a); times[tf]=[x.t for x in b]
    return hist,zones,times

def active_zones_at(hist,zones,times,t):
    out=[]
    for tf,zs in zones.items():
        b,_=hist[tf]
        for z in zs:
            st=CF.state_before(z,b,times[tf],t)
            if st: out.append((tf,z,st[0],st[1]))
    return out
def boundaries(active,s,entry,a5):
    same=[]; opp=[]
    for tf,z,role,fresh in active:
        pad=.08*z.atr
        if role==s['side'] and (z.bottom-pad<=s['B']<=z.top+pad or abs(s['B']-z.level)<=pad):
            same.append((MAP.TF_WEIGHT.get(tf,0),fresh,z))
        if role==-s['side']:
            if s['side']>0 and z.level>entry: opp.append((z.level-entry,tf,z))
            if s['side']<0 and z.level<entry: opp.append((entry-z.level,tf,z))
    if same:
        same.sort(key=lambda x:(x[0],x[1],x[2].strength),reverse=True); z=same[0][2]
        stop=z.bottom if s['side']>0 else z.top
    else:
        stop=entry-s['side']*a5
    minrisk=.30*a5
    if s['side']>0: stop=min(stop,entry-minrisk)
    else: stop=max(stop,entry+minrisk)
    road=min(opp,key=lambda x:x[0]) if opp else None
    target=road[2].level if road else entry+s['side']*2.0*abs(entry-stop)
    return stop,target,(road[1]+':'+road[2].family if road else '2R_FALLBACK')

def outcome(m5,start,entry,side,stop,target,horizon=36):
    for j in range(start+1,min(len(m5),start+1+horizon)):
        hi,lo=m5[j][2],m5[j][3]
        w=hi>=target if side>0 else lo<=target
        l=lo<=stop if side>0 else hi>=stop
        if w and l:return 'AMB',j
        if l:return 'L',j
        if w:return 'W',j
    return 'T',min(len(m5)-1,start+horizon)
def main():
    setups=load_setups(); m5=SR.load_m5(); t5=[x[0] for x in m5]; a5=SR.atr14(m5)
    hist,zones,times=load_zone_map(); rows=[]
    for s in setups:
        i=first_touch(m5,t5,s)
        if i<0: continue
        active=active_zones_at(hist,zones,times,m5[i][0])
        for mode in ('DIRECT','ENGULF_TOUCH','ENGULF_ISL'):
            k=entry_index(m5,i,s['side'],mode)
            if k<0: continue
            entry=s['B'] if mode=='DIRECT' else m5[k][4]
            stop,target,road=boundaries(active,s,entry,a5[k])
            risk=abs(entry-stop)
            if risk<=1e-9: continue
            rr=abs(target-entry)/risk
            res,end=outcome(m5,k,entry,s['side'],stop,target)
            rows.append({'tf':s['tf'],'mode':mode,'side':s['side_name'],'touch':s['touch'],'entry_time':m5[k][0],
                         'entry':round(entry,3),'stop':round(stop,3),'target':round(target,3),'roadblock':road,
                         'rr_to_road':round(rr,2),'result':res,'bars_held':end-k})
    with open(OUT/'events.csv','w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    summary=[]
    for tf in ('M15','M30','H1'):
        for mode in ('DIRECT','ENGULF_TOUCH','ENGULF_ISL'):
            x=[r for r in rows if r['tf']==tf and r['mode']==mode]
            if not x: continue
            w=sum(r['result']=='W' for r in x); l=sum(r['result'] in ('L','AMB') for r in x); t=sum(r['result']=='T' for r in x)
            avg_rr=sum(r['rr_to_road'] for r in x)/len(x)
            exp=sum((r['rr_to_road'] if r['result']=='W' else -1 if r['result'] in ('L','AMB') else 0) for r in x)/len(x)
            summary.append({'tf':tf,'mode':mode,'n':len(x),'win_pct':round(100*w/len(x),1),'loss_pct':round(100*l/len(x),1),
                            'timeout_pct':round(100*t/len(x),1),'avg_rr_to_road':round(avg_rr,2),'expect_r':round(exp,3)})
    with open(OUT/'summary.csv','w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(summary[0].keys())); w.writeheader(); w.writerows(summary)
    for r in summary: print(r)

if __name__=='__main__': main()
