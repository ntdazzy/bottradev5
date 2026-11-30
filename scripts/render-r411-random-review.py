# Render ngẫu nhiên setup R411 để review trực quan detector.
import csv, random
from pathlib import Path
from datetime import datetime
from PIL import Image, ImageDraw
ROOT=Path(__file__).resolve().parents[1]
COMMON=Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411"
SRC=ROOT/'local/r411-confluence-v2/events.csv'
OUT=ROOT/'local/r411-visual-review'; OUT.mkdir(parents=True,exist_ok=True)

def dt(s): return datetime.strptime(s,'%Y.%m.%d %H:%M:%S')
def load(tf):
 p=COMMON/f'candles_XAUUSDm_{tf}.csv'; out=[]
 with open(p,encoding='utf-8-sig',newline='') as f:
  for r in csv.DictReader(f,delimiter=';'):
   out.append((dt(r['time']),float(r['open']),float(r['high']),float(r['low']),float(r['close'])))
 return out

def ok(r):
 if r['tf']=='M15': return r['struct_fresh']=='1' and r['rare_fresh']=='1' and r['higher']=='1'
 if r['tf']=='M30': return r['struct']=='1' and r['rare_fresh']=='1' and r['higher']=='1'
 if r['tf']=='H1': return r['struct_fresh']=='1' and r['rare_fresh']=='1'
 return False
rows=[]; seen=set()
with open(SRC,encoding='utf-8-sig',newline='') as f:
 for r in csv.DictReader(f):
  if r['tp']!='2.0' or not ok(r): continue
  k=(r['tf'],r['side'],r['touch'],r['B'])
  if k in seen: continue
  seen.add(k); rows.append(r)
random.Random(411).shuffle(rows)
sel=[]
for tf in ('M15','M30','H1'):
 xs=[r for r in rows if r['tf']==tf and datetime.fromisoformat(r['touch']).year in (2025,2026)]
 sel += xs[:8]
cache={tf:load(tf) for tf in ('M15','M30','H1')}

def render(r,n):
 tf=r['tf']; b=cache[tf]; t=datetime.fromisoformat(r['touch']); B=float(r['B']); side=r['side']
 idx=min(range(len(b)),key=lambda i:abs((b[i][0]-t).total_seconds()))
 lo=max(0,idx-45); hi=min(len(b),idx+36); w=b[lo:hi]
 W,H=1400,720; L,R,T,BOT=80,30,55,55; PW,PH=W-L-R,H-T-BOT
 vals=[v for x in w for v in (x[2],x[3])] + [B]; ymin,ymax=min(vals),max(vals); pad=max((ymax-ymin)*.05,.1); ymin-=pad; ymax+=pad
 def py(v): return int(T+(ymax-v)/(ymax-ymin)*PH)
 im=Image.new('RGB',(W,H),'white'); d=ImageDraw.Draw(im)
 for k in range(7):
  yy=T+int(PH*k/6); d.line((L,yy,W-R,yy),fill=(225,225,225)); val=ymax-(ymax-ymin)*k/6; d.text((8,yy-7),f'{val:.1f}',fill='black')
 step=PW/max(1,len(w)); cw=max(2,int(step*.55))
 for j,x in enumerate(w):
  _,o,h,l,c=x; xx=int(L+(j+.5)*step); col=(35,35,35) if c>=o else (120,120,120)
  d.line((xx,py(h),xx,py(l)),fill=col,width=1); y1,y2=py(max(o,c)),py(min(o,c)); y2=max(y2,y1+1)
  d.rectangle((xx-cw//2,y1,xx+cw//2,y2),outline=col,fill=None if c>=o else col)
 d.line((L,py(B),W-R,py(B)),fill=(30,120,30) if side=='BUY' else (180,45,45),width=2)
 tx=int(L+(idx-lo+.5)*step); d.line((tx,T,tx,H-BOT),fill=(60,80,200),width=1)
 title=f'{n:02d} {tf} {side} touch={t} B={B:.2f} structF={r["struct_fresh"]} rareF={r["rare_fresh"]} higher={r["higher"]}'
 d.text((L,15),title,fill='black'); d.text((L,H-30),r['matches'][:180],fill='black')
 im.save(OUT/f'{n:02d}_{tf}_{side}.png')
 return {'id':n,'tf':tf,'side':side,'touch':r['touch'],'B':r['B'],'matches':r['matches']}
meta=[render(r,i+1) for i,r in enumerate(sel)]
with open(OUT/'index.csv','w',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,fieldnames=meta[0].keys()); w.writeheader(); w.writerows(meta)
print('rendered',len(meta),OUT)
