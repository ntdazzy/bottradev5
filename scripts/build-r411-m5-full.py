# Gom du lieu M1 may thu thanh M5 de nghien cuu lich su 2023-2026.
# Khong sua file R411 goc.
import csv
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
BOTVANG=Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/BotVang"
R411=Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411"
OUT=ROOT/'local/candles_XAUUSDm_M5_full.csv'
def dt(s): return datetime.strptime(s,'%Y.%m.%d %H:%M:%S')
def floor5(t): return t.replace(minute=(t.minute//5)*5,second=0)
def load_m1():
    rows={}
    for name in ('bars_XAUUSDm_M1_20230102.csv','bars_XAUUSDm_M1_20260105.csv'):
        with open(BOTVANG/name,encoding='utf-8-sig',newline='') as f:
            for r in csv.DictReader(f,delimiter=';'):
                t=dt(r['time']); rows[t]=(float(r['open']),float(r['high']),float(r['low']),float(r['close']),int(r['tick_volume']),float(r['spread_price']))
    return sorted(rows.items())
def main():
    groups={}
    for t,x in load_m1(): groups.setdefault(floor5(t),[]).append((t,x))
    rows=[]
    for t,g in sorted(groups.items()):
        g.sort(); xs=[x for _,x in g]
        rows.append({'time':t.strftime('%Y.%m.%d %H:%M:%S'),'open':xs[0][0],'high':max(x[1] for x in xs),
                     'low':min(x[2] for x in xs),'close':xs[-1][3],'tick_volume':sum(x[4] for x in xs),
                     'spread_price':max(x[5] for x in xs),'m1_count':len(xs)})
    with open(OUT,'w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0].keys()),delimiter=';'); w.writeheader(); w.writerows(rows)
    print('out',OUT,'rows',len(rows),'first',rows[0]['time'],'last',rows[-1]['time'])
    # Doi chieu OHLC voi file M5 goc tren phan giao nhau.
    agg={r['time']:r for r in rows}; total=match=0; maxdiff=0.0
    with open(R411/'candles_XAUUSDm_M5.csv',encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f,delimiter=';'):
            a=agg.get(r['time'])
            if not a: continue
            total+=1; d=max(abs(float(r[k])-float(a[k])) for k in ('open','high','low','close')); maxdiff=max(maxdiff,d)
            if d<.0011: match+=1
    print('overlap',total,'ohlc_match_pct',round(100*match/max(1,total),2),'maxdiff',round(maxdiff,4))
if __name__=='__main__': main()
