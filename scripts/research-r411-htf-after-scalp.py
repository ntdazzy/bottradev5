# Nghiên cứu M30/H1 continuation sau khi M15 core đã đạt 2R.
# Chỉ dùng setup xuất hiện sau thời điểm đạt 2R; không nhìn trước.
import importlib.util,sys
from pathlib import Path
from datetime import timedelta
ROOT=Path(__file__).resolve().parents[1]
def imod(name,p):
    s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m
D=imod('dhtf',ROOT/'scripts/research-r411-dca-full.py')

def hit2_index(b,a,h=96):
    side=a['side']; entry=a['entry']; stop=a['stop']; tgt=a['target']
    for j in range(a['k'],min(len(b),a['k']+h)):
        hi=b[j][2]+(b[j][5] if side<0 else 0.0)
        lo=b[j][3]+(b[j][5] if side<0 else 0.0)
        if (lo<=stop if side>0 else hi>=stop): return -1
        if (hi>=tgt if side>0 else lo<=tgt): return j
    return -1

def find_next(core,b,allsig,win_min,tfs):
    out=[]
    for a in core:
        if a['r']!=2.0: continue
        k2=hit2_index(b,a)
        if k2<0: continue
        t2=b[k2][0]+timedelta(minutes=5)
        end=t2+timedelta(minutes=win_min)
        same=None; opp=None
        for s in allsig:
            if s['time']<=t2: continue
            if s['time']>end: break
            if s['tf'] not in tfs: continue
            if s['side']==a['side'] and same is None: same=s
            if s['side']!=a['side'] and opp is None: opp=s
            if same and opp: break
        out.append((a,t2,same,opp))
    return out
def report(rows,label):
    print('\n'+label,'basewins',len(rows))
    for y in (2023,2024,2025,2026):
        z=[x for x in rows if x[0]['time'].year==y]
        if not z: continue
        same=[x for x in z if x[2] is not None]
        opp=[x for x in z if x[3] is not None]
        sr=[x[2]['r'] for x in same]
        print(y,'wins',len(z),'same',len(same),round(100*len(same)/len(z),1),'opp',len(opp),
              'sameAvg',round(sum(sr)/len(sr),3) if sr else 0,
              'sameWin%',round(100*sum(r==2.0 for r in sr)/len(sr),1) if sr else 0)
        for tf in ('M30','H1'):
            q=[x[2] for x in same if x[2]['tf']==tf]
            if q:
                print(' ',tf,'n',len(q),'avg',round(sum(s['r'] for s in q)/len(q),3),
                      'win%',round(100*sum(s['r']==2.0 for s in q)/len(q),1))
def main():
    b,core,allsig=D.build()
    print('core',len(core),'allsig',len(allsig),'base2',sum(q['r']==2.0 for q in core))
    for win in (120,240,480,720):
        report(find_next(core,b,allsig,win,('M30','H1')),f'HTF_AFTER_2R_{win}m')
if __name__=='__main__':main()
