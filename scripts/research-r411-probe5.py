# Chat luong phan ung sau 5 phut, dung tick that 2026.
import csv
from pathlib import Path
from datetime import datetime
COMMON=Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411"
def dt(s): return datetime.strptime(s,'%Y.%m.%d %H:%M:%S')
def main():
    with open(COMMON/'diag_probe5.csv',encoding='utf-8-sig',newline='') as f:
        rows=[r for r in csv.DictReader(f,delimiter=';') if r['status'] not in ('missing','no_trigger')]
    for r in rows:
        for k in ('tick_r','r_at_probe','mfe_at_probe','mae_at_probe'): r[k]=float(r[k] or 0)
        r['month']=dt(r['bar_time']).month; r['probe']=int(r['probe_msc'] or 0)>0
    print('all',len(rows),round(sum(r['tick_r'] for r in rows)/len(rows),3),'probe',sum(r['probe'] for r in rows))
    p=[r for r in rows if r['probe']]
    for key,cuts in [('r_at_probe',[-.5,-.25,0,.25,.5,1]),('mfe_at_probe',[.1,.25,.5,.75,1]),('mae_at_probe',[.1,.25,.5,.75,1])]:
        print('\n'+key); lo=-99
        for hi in cuts+[99]:
            z=[r for r in p if lo<=r[key]<hi]
            if z: print(lo,hi,'n',len(z),'final',round(sum(r['tick_r'] for r in z)/len(z),3),'target%',round(100*sum(r['status']=='target' for r in z)/len(z),1))
            lo=hi
    tests=[
      ('neg+weak',lambda r:r['r_at_probe']<0 and r['mfe_at_probe']<.25),
      ('deep_neg',lambda r:r['r_at_probe']<-.25),
      ('weak_only',lambda r:r['mfe_at_probe']<.25),
      ('neg+mae50',lambda r:r['r_at_probe']<0 and r['mae_at_probe']>.5),
      ('neg+weak+mae25',lambda r:r['r_at_probe']<0 and r['mfe_at_probe']<.25 and r['mae_at_probe']>.25),
    ]
    print('\nmanagement at 5m close')
    for name,fn in tests:
        vals=[]; cut=[]
        for r in rows:
            c=r['probe'] and fn(r); vals.append(r['r_at_probe'] if c else r['tick_r'])
            if c: cut.append(r)
        may=[v for v,r in zip(vals,rows) if r['month']==5]
        print(name,'cut',len(cut),'avg',round(sum(vals)/len(vals),3),'may',round(sum(may)/len(may),3),
              'cut_final',round(sum(r['tick_r'] for r in cut)/len(cut),3) if cut else 0,
              'cut_now',round(sum(r['r_at_probe'] for r in cut)/len(cut),3) if cut else 0)
if __name__=='__main__': main()
