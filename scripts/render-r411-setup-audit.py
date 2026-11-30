# Replay trực quan các setup đã qua lớp lọc hiện tại: thắng/thua ngẫu nhiên.
import csv, html, importlib.util, random, subprocess, sys
from bisect import bisect_left
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
COMMON=Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411"
OUT=ROOT/'local/r411-setup-audit-v1'; OUT.mkdir(parents=True,exist_ok=True)
EDGE=Path(r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe')

def imod(name,p):
 s=importlib.util.spec_from_file_location(name,p); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
EX=imod('exaudit',ROOT/'scripts/research-r411-exit.py')
CONF=ROOT/'local/r411-confluence-v2/events.csv'

def bars(tf):
 out=[]
 with open(COMMON/f'candles_XAUUSDm_{tf}.csv',encoding='utf-8-sig',newline='') as f:
  for r in csv.DictReader(f,delimiter=';'):
   out.append((datetime.strptime(r['time'],'%Y.%m.%d %H:%M:%S'),float(r['open']),float(r['high']),float(r['low']),float(r['close'])))
 return out

def build_cases():
 m5=EX.SR.load_m5(); t5=[x[0] for x in m5]; atr=EX.SR.atr14(m5); cases=[]
 match={}
 with open(CONF,encoding='utf-8-sig',newline='') as f:
  for r in csv.DictReader(f):
   if r['tp']!='2.0': continue
   match[(r['tf'],r['side'],r['touch'],round(float(r['B']),3))]=r['matches']
 for s in EX.load_setups():
  i=EX.first_touch(m5,t5,s)
  if i<0: continue
  k=EX.entry_index(m5,i,s)
  if k<0: continue
  signal=s['B'] if s['tf']!='H1' else m5[k][4]
  entry=signal+m5[k][5] if s['side']>0 else signal
  stop=EX.stop_price(m5,i,k,entry,s['side'],atr,'ATR1')
  r=EX.simulate(m5,k,signal,s['side'],stop,'FULL2')
  key=(s['tf'],'BUY' if s['side']>0 else 'SELL',s['touch'].isoformat(sep=' '),round(s['B'],3))
  cases.append({**s,'entry_time':m5[k][0],'entry':entry,'stop':stop,'r':r,'matches':match.get(key,'')})
 return m5,cases

def choose(cases):
 rnd=random.Random(411); out=[]
 for tf in ('M15','M30','H1'):
  for label,fn in [('WIN',lambda x:x['r']==2.0),('LOSS',lambda x:x['r']==-1.0)]:
   pool=[x for x in cases if x['tf']==tf and x['touch'].year in (2025,2026) and fn(x)]
   rnd.shuffle(pool); out += [(label,x) for x in pool[:2]]
 return out

def panel(parts,b,center_t,y0,hgt,title,lines,mark=None):
 times=[x[0] for x in b]; ci=bisect_left(times,center_t); start=max(0,ci-42); end=min(len(b)-1,ci+55); v=b[start:end+1]
 L,R=90,300; W=1600; PW=W-L-R; T=y0+36; B=y0+hgt-45; PH=B-T
 vals=[q for x in v for q in (x[2],x[3])] + lines
 ymin,ymax=min(vals),max(vals); pad=max((ymax-ymin)*.06,1e-6); ymin-=pad; ymax+=pad
 yy=lambda q:T+(ymax-q)/(ymax-ymin)*PH; xx=lambda n:L+(n+.5)/len(v)*PW
 parts.append(f'<text x="{L}" y="{y0+20}" font-size="17" font-weight="bold">{html.escape(title)}</text>')
 for n in range(6):
  q=ymax-(ymax-ymin)*n/5; y=yy(q); parts.append(f'<line x1="{L}" y1="{y:.1f}" x2="{W-R}" y2="{y:.1f}" stroke="#e6e6e6"/><text x="10" y="{y+5:.1f}" font-size="12">{q:.1f}</text>')
 cw=max(1,PW/len(v)*.62)
 for n,x in enumerate(v):
  _,o,hi,lo,c=x[:5]; xpos=xx(n); up=c>=o; col='#222' if up else '#777'
  parts.append(f'<line x1="{xpos:.1f}" y1="{yy(hi):.1f}" x2="{xpos:.1f}" y2="{yy(lo):.1f}" stroke="{col}"/>')
  yb=min(yy(o),yy(c)); bh=max(1,abs(yy(o)-yy(c))); fill='white' if up else '#777'
  parts.append(f'<rect x="{xpos-cw/2:.1f}" y="{yb:.1f}" width="{cw:.1f}" height="{bh:.1f}" fill="{fill}" stroke="{col}"/>')
 cols=['#3465a4','#b33a3a','#2e8b57']
 for n,q in enumerate(lines): parts.append(f'<line x1="{L}" y1="{yy(q):.1f}" x2="{W-R}" y2="{yy(q):.1f}" stroke="{cols[n%3]}" stroke-width="2"/>')
 if mark:
  mi=bisect_left(times,mark)
  if start<=mi<=end:
   xpos=xx(mi-start); parts.append(f'<line x1="{xpos:.1f}" y1="{T}" x2="{xpos:.1f}" y2="{B}" stroke="#7b3ca5" stroke-width="2"/>')
 return start,end

def render(idx,label,s,cache,m5):
 W,H=1600,1000; parts=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}"><rect width="100%" height="100%" fill="white"/>']
 side='BUY' if s['side']>0 else 'SELL'; target=s['entry']+s['side']*2*abs(s['entry']-s['stop'])
 head=f"#{idx:02d} {label} {s['tf']} {side} touch={s['touch']} B={s['B']:.2f} r={s['r']}"
 parts.append(f'<text x="90" y="24" font-size="20" font-weight="bold">{html.escape(head)}</text>')
 src=cache.setdefault(s['tf'],bars(s['tf']))
 panel(parts,src,s['touch'],35,455,f"{s['tf']} quanh lúc chạm B",[s['B']],s['touch'])
 panel(parts,m5,s['entry_time'],505,440,"M5 entry / SL / 2R",[s['entry'],s['stop'],target],s['entry_time'])
 txt=s['matches'][:180]
 parts.append(f'<text x="90" y="975" font-size="12">{html.escape(txt)}</text></svg>')
 hp=OUT/f'setup_{idx:02d}.html'; pp=OUT/f'setup_{idx:02d}.png'; hp.write_text('<html><body style="margin:0">'+''.join(parts)+'</body></html>',encoding='utf-8')
 subprocess.run([str(EDGE),'--headless','--disable-gpu','--hide-scrollbars',f'--screenshot={pp}','--window-size=1600,1000',hp.as_uri()],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=20)
 return {'id':idx,'label':label,'tf':s['tf'],'side':side,'touch':s['touch'],'B':round(s['B'],3),'r':s['r'],'png':pp.name}

def main():
 m5,cases=build_cases(); picked=choose(cases); cache={}; out=[]
 for i,(label,s) in enumerate(picked,1): out.append(render(i,label,s,cache,m5))
 with open(OUT/'manifest.csv','w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)
 print('setup audit',len(out),OUT)
 for x in out: print(x)
if __name__=='__main__': main()
