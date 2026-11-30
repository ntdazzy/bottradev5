# Kiểm chứng chất lượng vùng R411/Rare: đo phản ứng sau lần chạm đầu, không gửi lệnh.
import csv, importlib.util, sys
from collections import defaultdict
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("r411", ROOT/"scripts/research-r411-map.py")
m=importlib.util.module_from_spec(spec); sys.modules['r411']=m; spec.loader.exec_module(m)
COMMON=Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411"
OUT=ROOT/"local/r411-validate"; OUT.mkdir(parents=True,exist_ok=True)

def first_touch_result(b,z,max_wait=500,horizon=12):
    end=min(len(b),z.known+max_wait+1)
    touch=-1
    for j in range(z.known+1,end):
        x=b[j]
        if x.h>=z.bottom and x.l<=z.top:
            touch=j; break
    if touch<0: return None
    a=max(z.atr,1e-9); mfe=0.0; invalid=False
    for j in range(touch,min(len(b),touch+horizon+1)):
        x=b[j]
        fav=(x.h-z.level) if z.role>0 else (z.level-x.l)
        mfe=max(mfe,fav/a)
        if (z.role>0 and x.c<z.bottom) or (z.role<0 and x.c>z.top):
            invalid=True; break
    return touch,mfe,invalid

def overlap(a,z,pad=0.0):
    return a.top+pad>=z.bottom and z.top+pad>=a.bottom
def add_stat(stat,key,res):
    if res is None: return
    _,mfe,invalid=res
    s=stat[key]; s['n']+=1; s['mfe']+=mfe; s['inv']+=int(invalid)
    s['r05']+=int(mfe>=0.5); s['r10']+=int(mfe>=1.0); s['r15']+=int(mfe>=1.5)

def main():
    stat=defaultdict(lambda:{'n':0,'mfe':0.0,'inv':0,'r05':0,'r10':0,'r15':0})
    for tf in m.TF_ORDER:
        b=m.load_bars(COMMON/f"candles_XAUUSDm_{tf}.csv",6000)
        atr=m.wilder_atr(b)
        structural=m.detect_swings(tf,b,atr,3,12,1.5)+m.detect_clusters(tf,b,atr,3)
        rare=m.detect_rare(tf,b,atr,0.25,0.60)
        for z in structural:
            add_stat(stat,(tf,z.family,'STRUCT'),first_touch_result(b,z))
        # Rare thô: đo để biết mức nhiễu gốc.
        for z in rare:
            add_stat(stat,(tf,z.family,'RAW'),first_touch_result(b,z))
        # Rare lọc: có lực và trùng vùng cấu trúc cùng khung đã được biết trước.
        for z in rare:
            if z.strength<0.70: continue
            ok=False
            for s in structural:
                if s.role!=z.role or s.known>z.known: continue
                if overlap(s,z,0.05*min(s.atr,z.atr)):
                    ok=True; break
            if ok: add_stat(stat,(tf,z.family,'FILTERED'),first_touch_result(b,z))

    rows=[]
    for (tf,fam,group),s in sorted(stat.items()):
        n=s['n']
        if not n: continue
        rows.append({'tf':tf,'family':fam,'group':group,'n':n,
                     'react_0.5ATR_pct':round(100*s['r05']/n,1),
                     'react_1ATR_pct':round(100*s['r10']/n,1),
                     'react_1.5ATR_pct':round(100*s['r15']/n,1),
                     'avg_MFE_ATR':round(s['mfe']/n,3),
                     'invalid_pct':round(100*s['inv']/n,1)})
    with open(OUT/'summary.csv','w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys()); w.writeheader(); w.writerows(rows)
    print('rows',len(rows),'->',OUT/'summary.csv')

if __name__=='__main__': main()
