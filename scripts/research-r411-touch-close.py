# Cat som neu nen M5 dau tien cham vung dong xuyen vung.
# Dung ket qua tick that 2026; chi quyet dinh sau khi nen M5 da dong.
import csv
from datetime import datetime, timezone, timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
COMMON=Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411"
def dt(s): return datetime.strptime(s,'%Y.%m.%d %H:%M:%S')

def load_m5():
    out={}
    with open(COMMON/'candles_XAUUSDm_M5.csv',encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f,delimiter=';'):
            t=dt(r['time']); out[t]=(float(r['close']),int(r['spread'])*.001)
    return out

def main():
    m5=load_m5(); rows=[]
    with open(COMMON/'diag_followthrough.csv',encoding='utf-8-sig',newline='') as f:
        src=[r for r in csv.DictReader(f,delimiter=';') if r['status'] not in ('missing','no_trigger')]
    for r in src:
        t=dt(r['bar_time']); bar=m5.get(t)
        if not bar: continue
        side=int(r['dir']); entry=float(r['entry']); stop=float(r['stop']); risk=abs(entry-stop)
        close,spread=bar; px=close if side>0 else close+spread
        close_r=side*(px-entry)/risk; hold_r=side*(close-float(r['level']))/risk
        close_msc=int((t+timedelta(minutes=5)).replace(tzinfo=timezone.utc).timestamp()*1000)
        rows.append((r,t,close_r,hold_r,close_msc))
    print('n',len(rows))
    base=sum(float(r[0]['tick_r']) for r in rows)/len(rows)
    print('baseline',round(base,3))
    for th in (0.0,-.05,-.10,-.20,-.30):
        vals=[]; cuts=[]
        for r,t,close_r,hold_r,close_msc in rows:
            final=float(r['tick_r']); exit_msc=int(r['exit_msc'] or 0)
            cut=(hold_r<=th and (exit_msc==0 or exit_msc>=close_msc))
            vals.append(close_r if cut else final)
            if cut: cuts.append((t.month,close_r,final))
        may=[v for v,(r,t,cr,hr,cm) in zip(vals,rows) if t.month==5]
        print('th',th,'avg',round(sum(vals)/len(vals),3),'may',round(sum(may)/len(may),3),'cuts',len(cuts),
              'saved',round(sum(f-c for _,c,f in cuts)/len(cuts),3) if cuts else 0)
    print('through by month')
    for m in range(1,10):
        x=[q for q in rows if q[1].month==m]
        if x: print(m,len(x),round(100*sum(q[3]<0 for q in x)/len(x),1),round(sum(float(q[0]['tick_r']) for q in x)/len(x),3))
if __name__=='__main__': main()
