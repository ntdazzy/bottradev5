# R411 vòng 3: chất lượng breakout/Engulf, ISL-HSL proxy, roadblock và SL cấu trúc.
# Đây là nghiên cứu; các proxy được ghi rõ, không coi là định nghĩa nguyên bản của tài liệu.
import csv, importlib.util, sys
from bisect import bisect_left
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
COMMON=Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411"
SETUPS=ROOT/"local/r411-doublebreak-v3/setups.csv"
CONF=ROOT/"local/r411-confluence-v2/events.csv"
OUT=ROOT/"local/r411-structure-v1"; OUT.mkdir(parents=True,exist_ok=True)

def imod(name,file):
    s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s)
    sys.modules[name]=m; s.loader.exec_module(m); return m
MAP=imod('rmap_s',ROOT/'scripts/research-r411-map.py')
SR=imod('sr_s',ROOT/'scripts/research-r411-scalp-r.py')
CF=imod('cf_s',ROOT/'scripts/research-r411-confluence-v2.py')

def dt(s): return datetime.strptime(s,'%Y-%m-%d %H:%M:%S')
def load_setups():
    out={}
    with open(SETUPS,encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f):
            if r['tf'] not in ('M15','M30','H1') or r['state']!='USED' or not r['touch']: continue
            k=(r['tf'],r['side'],r['touch'],round(float(r['B']),3)); out[k]=r
    return out

def load_conf():
    out=[]; seen=set()
    with open(CONF,encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f):
            if r['tp']!='2.0': continue
            k=(r['tf'],r['side'],r['touch'],round(float(r['B']),3))
            if k in seen: continue
            seen.add(k); r['_key']=k; out.append(r)
    return out

def grade_a(r):
    if r['tf']=='M15': return r['struct_fresh']=='1' and r['rare_fresh']=='1' and r['higher']=='1'
    if r['tf']=='M30': return r['struct']=='1' and r['rare_fresh']=='1' and r['parent']=='1'
    if r['tf']=='H1': return r['struct_fresh']=='1' and r['rare_fresh']=='1'
    return False

def load_native(tf):
    b=MAP.load_bars(COMMON/f'candles_XAUUSDm_{tf}.csv',0)
    return b,[x.t for x in b],MAP.wilder_atr(b)

def break_features(s,b,times,atr):
    t=dt(s['break2']); i=bisect_left(times,t)
    if i>=len(b): return None
    x=b[i]; A=float(s['A']); side=1 if s['side']=='BUY' else -1
    body_break=(x.c>A) if side>0 else (x.c<A)
    wick_break=(x.h>A) if side>0 else (x.l<A)
    body=abs(x.c-x.o)/max(atr[i],1e-9)
    return i,int(body_break),int(wick_break and not body_break),body

def level_history(B,touch,b,times,atr):
    i=bisect_left(times,touch)
    if i<=5: return 0,0,0
    a=max(atr[min(i,len(atr)-1)],1e-9); tol=.12*a
    start=max(0,i-240); hits=[]; in_hit=False
    for j in range(start,i-2):
        hit=b[j].h>=B-tol and b[j].l<=B+tol
        if hit and not in_hit: hits.append(j)
        in_hit=hit
    recent=sum(j>=i-48 for j in hits)
    old=sum(j<i-48 for j in hits)
    # Proxy: ISL = có tương tác gần đây; HSL = level đã có >=2 cụm tương tác độc lập và có lịch sử cũ.
    return len(hits),int(recent>=1),int(len(hits)>=2 and old>=1)

def build_all_zones():
    out={}; hist={}; times={}
    for tf in ('M15','M30','H1','H4','D1'):
        b,a=load_native(tf); hist[tf]=(b,a); times[tf]=[x.t for x in b]
        out[tf]=CF.build_zones(tf,b,a)
    return hist,times,out

def roadblock(side,B,touch,hist,times,zones,m5atr):
    best=None
    for tf,zs in zones.items():
        b,_=hist[tf]
        for z in zs:
            st=CF.state_before(z,b,times[tf],touch)
            if not st or st[0]==side: continue
            if side>0:
                px=z.bottom if z.bottom>B else z.level
                if px<=B: continue
            else:
                px=z.top if z.top<B else z.level
                if px>=B: continue
            d=abs(px-B)/max(m5atr,1e-9)
            if d<.15: continue
            cand=(d,tf,z.family,px,st[1])
            if best is None or cand[0]<best[0]: best=cand
    return best

def m5_struct_stop(m5,i,side,a5,look=3):
    lo=min(x[3] for x in m5[max(0,i-look+1):i+1])
    hi=max(x[2] for x in m5[max(0,i-look+1):i+1])
    buf=.08*max(a5[i],1e-9)
    return lo-buf if side>0 else hi+buf

def hit_trade(m5,i,side,B,stop,tp_r=None,target_price=None,horizon=24):
    spread=m5[i][5]
    if side>0:
        entry=B+spread; risk=entry-stop
        if risk<=0: return None
        target=entry+tp_r*risk if target_price is None else target_price
        for j in range(i+1,min(len(m5),i+1+horizon)):
            win=m5[j][2]>=target; loss=m5[j][3]<=stop
            if win and loss:return 'AMB',risk,(target-entry)/risk
            if loss:return 'L',risk,(target-entry)/risk
            if win:return 'W',risk,(target-entry)/risk
    else:
        entry=B; risk=(stop+spread)-entry
        if risk<=0: return None
        target=entry-tp_r*risk-spread if target_price is None else target_price
        stop_bid=stop-spread
        for j in range(i+1,min(len(m5),i+1+horizon)):
            win=m5[j][3]<=target; loss=m5[j][2]>=stop_bid
            if win and loss:return 'AMB',risk,(entry-target-spread)/risk
            if loss:return 'L',risk,(entry-target-spread)/risk
            if win:return 'W',risk,(entry-target-spread)/risk
    rr=((target-entry)/risk if side>0 else (entry-target-spread)/risk)
    return 'T',risk,rr

def exp_stats(rows):
    if not rows:return (0,0,0,0)
    w=sum(r[0]=='W' for r in rows); l=sum(r[0] in ('L','AMB') for r in rows)
    exp=sum((r[2] if r[0]=='W' else -1 if r[0] in ('L','AMB') else 0) for r in rows)/len(rows)
    return len(rows),100*w/len(rows),100*l/len(rows),exp
