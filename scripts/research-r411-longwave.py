# Nghiên cứu giữ một phần lệnh M15 core để bắt sóng dài.
# Chỉ nghiên cứu offline; không gửi lệnh, không sửa luật production.
import importlib.util, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(name,file):
    s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s)
    sys.modules[name]=m; s.loader.exec_module(m); return m
RG=imod('rglong',ROOT/'scripts/research-r411-risk-guard.py')
FR=RG.FR; RB=RG.RB

def build_core():
    b=FR.load_m5(); times=[x[0] for x in b]; atr=FR.atr14(b); htf=RB.load_htf(); out=[]
    import csv
    with open(FR.EVENTS,encoding='utf-8-sig',newline='') as f:
        ev=[r for r in csv.DictReader(f) if r['tf']=='M15' and r['tp']=='2.0' and FR.grade(r)]
    for r in ev:
        i=FR.first_touch(b,times,r)
        if i<0: continue
        side=1 if r['side']=='BUY' else -1; B=float(r['B'])
        if not FR.standard(b,i,B,side): continue
        ft=FR.feat(b,atr,i,side)
        if not ft or ft[3]<.9: continue
        rb=RB.road_for({'time':FR.dt(r['touch']),'entry':B,'side':side},htf)
        rr=rb[0]/max(atr[i],1e-9) if rb else 99
        if 1<=rr<2: continue
        through=side*(b[i][4]-B)<0
        out.append({'time':FR.dt(r['touch']),'year':int(r['touch'][:4]),'side':side,'B':B,'i':i,'atr':atr[i],
                    'through':through,'road_r':rr,'eff':ft[0],'atrrel':ft[1],'trend':ft[2],'burst':ft[3]})
    out.sort(key=lambda q:q['time']); kept=[]; last=None
    for q in out:
        if last is None or q['side']!=last['side'] or (q['time']-last['time']).total_seconds()>3600:
            kept.append(q)
        last=q
    return b,atr,kept

def px_hi(b,j,side): return b[j][2]+(b[j][5] if side<0 else 0.0)
def px_lo(b,j,side): return b[j][3]+(b[j][5] if side<0 else 0.0)
def entry_of(b,q): return q['B']+(b[q['i']][5] if q['side']>0 else 0.0)

def first2_alive(b,q,h=48):
    side=q['side']; entry=entry_of(b,q); risk=q['atr']; i=q['i']; end=min(len(b),i+h)
    stop=entry-side*risk; tgt=entry+side*2*risk
    for j in range(i,end):
        hi=px_hi(b,j,side); lo=px_lo(b,j,side)
        if (lo<=stop if side>0 else hi>=stop): return -1
        if (hi>=tgt if side>0 else lo<=tgt): return j
    return -1

def runner_fixed(b,q,target,h=288):
    side=q['side']; entry=entry_of(b,q); risk=q['atr']; k=first2_alive(b,q,48)
    if k<0: return None
    end=min(len(b),q['i']+h); tgt=entry+side*target*risk
    # Dừng hòa vốn chỉ bắt đầu từ nến kế tiếp để tránh đoán thứ tự trong cùng nến chạm 2R.
    for j in range(k+1,end):
        hi=px_hi(b,j,side); lo=px_lo(b,j,side)
        if (lo<=entry if side>0 else hi>=entry): return 0.0
        if (hi>=tgt if side>0 else lo<=tgt): return float(target)
    close=b[end-1][4]+(b[end-1][5] if side<0 else 0.0)
    return max(0.0,side*(close-entry)/risk)
def maxdd(vals):
    eq=peak=dd=0.0
    for v in vals:
        eq+=v; peak=max(peak,eq); dd=max(dd,peak-eq)
    return dd

def main():
    b,atr,core=build_core(); print('core',len(core))
    enriched=[]
    for q in core:
        base=FR.sim_direct(b,atr,q['i'],q['B'],q['side'])
        k2=first2_alive(b,q,48)
        enriched.append((q,base,k2))
    for y in (2023,2024,2025,2026):
        z=[x for x in enriched if x[0]['year']==y]; wins=[x for x in z if x[2]>=0]
        print('\nYEAR',y,'n',len(z),'base',round(sum(x[1] for x in z)/len(z),3),'DD',round(maxdd([x[1] for x in z]),1))
        if wins:
            cont=[]
            for target in (3,5,8,10):
                hit=sum(runner_fixed(b,x[0],target,288)==float(target) for x in wins)
                cont.append(round(100*hit/len(wins),1))
            print('  hit2',len(wins),'pct',round(100*len(wins)/len(z),1),'runner_hit3/5/8/10%',*cont)
    for frac in (.10,.20,.25):
        for target in (3,5,8,10):
            print('\nHYBRID frac',frac,'target',target)
            for y in (2023,2024,2025,2026):
                vals=[]
                for q,base,k2 in enriched:
                    if q['year']!=y: continue
                    if k2<0: vals.append(base); continue
                    rr=runner_fixed(b,q,target,288)
                    vals.append((1-frac)*2+frac*rr)
                print(y,'n',len(vals),'avg',round(sum(vals)/len(vals),3),'DD',round(maxdd(vals),1))

if __name__=='__main__': main()

# Ghi chú: phần dưới được gọi riêng khi import để ghép phanh an toàn + runner.
def guarded_runner_rows(b,atr,core,frac=.10,target=8):
    from collections import deque
    hist=deque(maxlen=20); out=[]
    for q in core:
        base=FR.sim_direct(b,atr,q['i'],q['B'],q['side']); k=first2_alive(b,q,48)
        raw=base if k<0 else (1-frac)*2+frac*runner_fixed(b,q,target,288)
        cautious=len(hist)>=10 and sum(hist)/len(hist)>=.50
        out.append((q['year'],raw*(.5 if cautious else 1.0),cautious))
        hist.append(1 if q['through'] else 0)
    return out
