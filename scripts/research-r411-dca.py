# Kiểm tra DCA chỉ khi xuất hiện setup 411 chất lượng cao lần 2 cùng chiều.
# Mỗi tranche dùng 0.5 ngân sách rủi ro; không martingale.
import importlib.util, sys
from datetime import timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def imod(name,file):
    s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s)
    sys.modules[name]=m; s.loader.exec_module(m); return m
EX=imod('rex',ROOT/'scripts/research-r411-exit.py')

def signals():
    m5=EX.SR.load_m5(); times=[x[0] for x in m5]; atr=EX.SR.atr14(m5); out=[]
    for s in EX.load_setups():
        i=EX.first_touch(m5,times,s)
        if i<0: continue
        k=EX.entry_index(m5,i,s)
        if k<0: continue
        signal=s['B'] if s['tf']!='H1' else m5[k][4]
        entry=signal+m5[k][5] if s['side']>0 else signal
        stop=EX.stop_price(m5,i,k,entry,s['side'],atr,'ATR1')
        r=EX.simulate(m5,k,signal,s['side'],stop,'FULL2')
        out.append({'time':m5[k][0],'k':k,'tf':s['tf'],'side':s['side'],'signal':signal,'entry':entry,'stop':stop,'r':r})
    return m5,times,atr,sorted(out,key=lambda x:x['time'])

def alive_to(m5,a,b):
    for j in range(a['k']+1,b['k']+1):
        hi=m5[j][2]+(m5[j][5] if a['side']<0 else 0.0)
        lo=m5[j][3]+(m5[j][5] if a['side']<0 else 0.0)
        if a['side']>0 and lo<=a['stop']: return False
        if a['side']<0 and hi>=a['stop']: return False
    return True

def main():
    m5,times,atr,sig=signals(); pairs=[]
    for n,a in enumerate(sig):
        bsel=None
        for b in sig[n+1:]:
            if b['time']-a['time']>timedelta(minutes=60): break
            if b['time']<=a['time'] or b['side']!=a['side']: continue
            better=b['entry']<a['entry'] if a['side']>0 else b['entry']>a['entry']
            if better and alive_to(m5,a,b): bsel=b; break
        if not bsel: continue
        basket=.5*a['r']+.5*bsel['r']
        pairs.append((a,bsel,basket))
    for year in (2025,2026):
        x=[p for p in pairs if p[0]['time'].year==year]
        if not x: continue
        f=[p[0]['r'] for p in x]; s=[p[1]['r'] for p in x]; b=[p[2] for p in x]
        print(year,'n',len(x),'firstR',round(sum(f)/len(f),3),'secondR',round(sum(s)/len(s),3),
              'basketR',round(sum(b)/len(b),3),'basket_pos%',round(100*sum(v>0 for v in b)/len(b),1))
    allb=[p[2] for p in pairs]
    print('ALL','n',len(pairs),'basketR',round(sum(allb)/len(allb),3) if allb else 0)

if __name__=='__main__': main()
