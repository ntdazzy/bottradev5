#!/usr/bin/env python3
"""R411 r40: cá» NESTED_HTF, KHÃ”NG Ä‘á»c káº¿t quáº£ lá»‡nh.
Giáº£ thuyáº¿t: 411 M15 chá»‰ Ä‘Ã¡ng xÃ©t khi nhá»‹p B->p2 náº±m trá»n trong má»™t vÃ¹ng cáº¥u trÃºc H4/D1
(SWING/CLUSTER) cÃ¹ng vai, vÃ¹ng Ä‘Ã£ biáº¿t vÃ  chÆ°a bá»‹ close phÃ¡ á»Ÿ khung cá»§a chÃ­nh nÃ³ táº¡i ready_at.
ÄÃ¢y lÃ  giáº£ thuyáº¿t nghiÃªn cá»©u MTF, KHÃ”NG pháº£i luáº­t PDF nguyÃªn vÄƒn.
"""
import csv, os
from pathlib import Path
from datetime import datetime, timedelta
ROOT=Path(__file__).resolve().parents[1]
LOC=ROOT/'local'; COMMON=Path(os.environ['APPDATA'])/'MetaQuotes/Terminal/Common/Files'
C=LOC/'r411-causal-v2-route/run2/candidates.csv'
S=LOC/'r411-causal-v2-m1/py_full_v2/setups.csv'
Z=LOC/'r411-causal-v2-m1/py_full_v2/zones.csv'
OUT=LOC/'r411-causal-v2-r40/nested_htf_flags_v2.csv'
def dt(s): return datetime.strptime(s,'%Y.%m.%d %H:%M:%S')
def rows(p):
    with open(p,encoding='utf-8-sig',newline='') as f: return list(csv.DictReader(f,delimiter=';'))
setups={r['setup_id']:r for r in rows(S) if r['tf']=='M15'}
PER={'H4':14400,'D1':86400}
series={}
for tf in PER:
    rr=rows(COMMON/f'R411/candles_XAUUSDm_{tf}.csv')[:-1]
    series[tf]=[(dt(r['time'])+timedelta(seconds=PER[tf]),float(r['close'])) for r in rr]
zones=[]
for z in rows(Z):
    if z['tf'] not in PER or z['family'] not in ('SWING_HIGH','SWING_LOW','CLUSTER_HIGH','CLUSTER_LOW'): continue
    z['_known']=dt(z['known_at']); z['_lo']=float(z['bottom']); z['_hi']=float(z['top']); z['_level']=float(z['level']); z['_ver']=int(z['version']); z['_ck']=(z['tf'],z['family'],z['origin_time'])
    inv=None
    for ct,cl in series[z['tf']]:
        if ct<=z['_known']: continue
        bad=(z['role0']=='SUP' and cl<z['_level']) or (z['role0']=='RES' and cl>z['_level'])
        if bad: inv=ct; break
    z['_inv']=inv; zones.append(z)
print('zones',len(zones))
out=[]; counts={str(y):0 for y in range(2023,2027)}; sides={'BUY':0,'SELL':0}
for c in rows(C):
    if c['tf']!='M15': continue
    s=setups[c['setup_id']]; t=dt(c['ready_at']); want='SUP' if c['side']=='BUY' else 'RES'
    B=float(c['B']); p2=float(s['p2']); hit=''; htf=''
    latest={}; eligible=[]
    for z in zones:
        if z['_known']>t: continue
        if z['family'].startswith('CLUSTER_'):
            q=latest.get(z['_ck'])
            if q is None or z['_ver']>q['_ver']: latest[z['_ck']]=z
        else: eligible.append(z)
    eligible.extend(latest.values())
    for z in eligible:
        if z['role0']!=want or (z['_inv'] is not None and z['_inv']<=t): continue
        if z['_lo']<=B<=z['_hi']:
            hit=z['zone_id']; htf=z['tf']; break
    flag=int(bool(hit))
    if flag and c['fresh_after_T']=='0': counts[c['year']]+=1; sides[c['side']]+=1
    out.append({'setup_id':c['setup_id'],'side':c['side'],'T':c['T'],'year':c['year'],
                'fresh_after_T':c['fresh_after_T'],'nested_htf':flag,'zone_id':hit,'zone_tf':htf})
OUT.parent.mkdir(parents=True,exist_ok=True)
with open(OUT,'w',encoding='utf-8',newline='') as f:
    w=csv.DictWriter(f,fieldnames=out[0].keys(),delimiter=';'); w.writeheader(); w.writerows(out)
print('flagged pre-dedup excluding fresh_after_T',sum(counts.values()),counts,sides)
print(OUT)


