# Đo xử lý nến M5 đầu tiên sau khi chạm vùng, trên M15 core 2023-2026.
# Chỉ dùng thông tin có thật tại lúc nến M5 đóng; không gửi lệnh.
import csv, importlib.util, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(name,file):
    s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s)
    sys.modules[name]=m; s.loader.exec_module(m); return m
FR=imod('frtm',ROOT/'scripts/research-r411-full-route.py')
RB=imod('rbtm',ROOT/'scripts/research-r411-roadblock.py')

def simulate_after(b,atr,i,entry,side,h=48):
    risk=max(atr[i],1e-9); stop=entry-side*risk; target=entry+side*2*risk
    for j in range(i+1,min(len(b),i+1+h)):
        hi=b[j][2]+(b[j][5] if side<0 else 0); lo=b[j][3]+(b[j][5] if side<0 else 0)
        if (lo<=stop if side>0 else hi>=stop): return -1.0
        if (hi>=target if side>0 else lo<=target): return 2.0
    x=b[min(len(b)-1,i+h)]; px=x[4]+(x[5] if side<0 else 0)
    return side*(px-entry)/risk

def manage_touch_close(b,atr,i,B,side):
    entry=B+(b[i][5] if side>0 else 0); risk=max(atr[i],1e-9)
    stop=entry-side*risk; target=entry+side*2*risk
    hi=b[i][2]+(b[i][5] if side<0 else 0); lo=b[i][3]+(b[i][5] if side<0 else 0)
    if (lo<=stop if side>0 else hi>=stop): return -1.0
    if (hi>=target if side>0 else lo<=target): return 2.0
    if side*(b[i][4]-B)<0:
        px=b[i][4]+(b[i][5] if side<0 else 0); return side*(px-entry)/risk
    return simulate_after(b,atr,i,entry,side)
def build():
    b=FR.load_m5(); times=[x[0] for x in b]; atr=FR.atr14(b); htf=RB.load_htf(); out=[]
    with open(FR.EVENTS,encoding='utf-8-sig',newline='') as f:
        ev=[r for r in csv.DictReader(f) if r['tf']=='M15' and r['tp']=='2.0' and FR.grade(r)]
    for r in ev:
        i=FR.first_touch(b,times,r)
        if i<0: continue
        side=1 if r['side']=='BUY' else -1; B=float(r['B'])
        if not FR.standard(b,i,B,side): continue
        feat=FR.feat(b,atr,i,side)
        if not feat or feat[3]<.9: continue
        rb=RB.road_for({'time':FR.dt(r['touch']),'entry':B,'side':side},htf)
        rr=rb[0]/max(atr[i],1e-9) if rb else 99
        if 1<=rr<2: continue
        direct=FR.sim_direct(b,atr,i,B,side)
        managed=manage_touch_close(b,atr,i,B,side)
        hold=side*(b[i][4]-B)>=0
        wait=None
        if hold:
            entry=b[i][4]+(b[i][5] if side>0 else 0)
            wait=simulate_after(b,atr,i,entry,side)
        out.append({'time':FR.dt(r['touch']),'year':int(r['touch'][:4]),'side':side,
                    'direct':direct,'managed':managed,'wait':wait,'hold':hold})
    out.sort(key=lambda q:q['time']); kept=[]; last=None
    for q in out:
        if last is None or q['side']!=last['side'] or (q['time']-last['time']).total_seconds()>3600:
            kept.append(q); last=q
        else: last=q
    return kept
def main():
    rows=build()
    for y in (2023,2024,2025,2026):
        z=[q for q in rows if q['year']==y]
        d=[q['direct'] for q in z]; m=[q['managed'] for q in z]
        w=[q['wait'] for q in z if q['wait'] is not None]
        print(y,'n',len(z),'direct',round(sum(d)/len(d),3),
              'manageClose',round(sum(m)/len(m),3),
              'waitClose',round(sum(w)/len(w),3),'wait_n',len(w),
              'hold_pct',round(100*len(w)/len(z),1))
    # Đo riêng đúng cửa sổ sụt mạnh nhất đã xác định ở 2023.
    a=FR.dt('2023-07-13 01:45:00'); e=FR.dt('2023-10-03 14:00:00')
    z=[q for q in rows if a<q['time']<=e]
    print('DD23 n',len(z),'direct',round(sum(q['direct'] for q in z)/len(z),3),
          'manageClose',round(sum(q['managed'] for q in z)/len(z),3),
          'hold_pct',round(100*sum(q['hold'] for q in z)/len(z),1))
if __name__=='__main__': main()
