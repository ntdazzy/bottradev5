# Nghiên cứu lực tiếp diễn M5 sau khi lệnh R411 đã đạt +0.5R.
# Chỉ dùng nến đã đóng tại thời điểm quyết định; không gửi lệnh.
import csv
from bisect import bisect_right
from datetime import datetime, timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
COMMON=Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411"

def dt(s): return datetime.strptime(s,'%Y.%m.%d %H:%M:%S')
def load_m5():
    out=[]
    with open(COMMON/'candles_XAUUSDm_M5.csv',encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f,delimiter=';'):
            out.append((dt(r['time']),float(r['open']),float(r['high']),float(r['low']),float(r['close']),int(r['spread'])*.001))
    return out

def load_rows():
    p=COMMON/'diag_followthrough.csv'
    with open(p,encoding='utf-8-sig',newline='') as f:
        return [r for r in csv.DictReader(f,delimiter=';') if r['status'] not in ('missing','no_trigger') and int(r['hit05_msc'] or 0)>0]

def exit_r(bar,side,entry,risk):
    px=bar[4] if side>0 else bar[4]+bar[5]
    return side*(px-entry)/risk
def main():
    m5=load_m5(); times=[x[0] for x in m5]; rows=[]
    for r in load_rows():
        side=int(r['dir']); entry=float(r['entry']); risk=abs(entry-float(r['stop']))
        hit=datetime.fromtimestamp(int(r['hit05_msc'])/1000,timezone.utc).replace(tzinfo=None)
        i=max(0,bisect_right(times,hit)-1)
        # Quyết định ở lúc đóng nến M5 chứa mốc +0.5R.
        b=m5[i]; prev=m5[max(0,i-1)]; close_r=exit_r(b,side,entry,risk)
        body=side*(b[4]-b[1])/risk
        hold=side*(b[4]-float(r['level']))/risk
        broke=1 if (b[4]>prev[2] if side>0 else b[4]<prev[3]) else 0
        rows.append({'tf':r['tf'],'month':dt(r['bar_time']).month,'status':r['status'],
                     'final_r':float(r['tick_r']),'close_r':close_r,'body_r':body,
                     'hold_r':hold,'broke':broke})
    print('n',len(rows))
    def show(name,cond):
        x=[q for q in rows if cond(q)]
        if not x: return
        win=sum(q['status']=='target' for q in x)/len(x)
        avg=sum(q['final_r'] for q in x)/len(x)
        ex=sum(q['close_r'] for q in x)/len(x)
        print(name,'n',len(x),'target%',round(100*win,1),'final',round(avg,3),'exit_now',round(ex,3))
    for c in (-.25,0,.25,.5,.75):
        show(f'closeR<={c}',lambda q,c=c:q['close_r']<=c)
    show('break_prev',lambda q:q['broke']==1); show('no_break',lambda q:q['broke']==0)
    show('body_against',lambda q:q['body_r']<0); show('body_with',lambda q:q['body_r']>=0)
    show('zone_lost',lambda q:q['hold_r']<0); show('zone_held',lambda q:q['hold_r']>=0)
    print('--- composite ---')
    show('weak: close<=0.25 + against',lambda q:q['close_r']<=.25 and q['body_r']<0)
    show('weak: lost zone',lambda q:q['hold_r']<0)
    show('strong: close>=0.5 + break',lambda q:q['close_r']>=.5 and q['broke']==1)
    # Nếu thoát ngay nhóm yếu, còn nhóm khác giữ kế hoạch gốc.
    for label,weak in [
        ('close<=0.0',lambda q:q['close_r']<=0),
        ('close<=0.25',lambda q:q['close_r']<=.25),
        ('close<=0.25+against',lambda q:q['close_r']<=.25 and q['body_r']<0),
        ('zone_lost',lambda q:q['hold_r']<0)]:
        vals=[q['close_r'] if weak(q) else q['final_r'] for q in rows]
        may=[q['close_r'] if weak(q) else q['final_r'] for q in rows if q['month']==5]
        print('route',label,'avg',round(sum(vals)/len(vals),3),'may',round(sum(may)/len(may),3),'exit_n',sum(weak(q) for q in rows))
    out=ROOT/'local/r411-followthrough-v1'; out.mkdir(parents=True,exist_ok=True)
    with open(out/'events.csv','w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
if __name__=='__main__': main()
