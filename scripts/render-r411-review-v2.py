# Render 60 setup ngẫu nhiên + contact sheet để review nhanh bằng mắt.
import csv,random,importlib.util,sys
from pathlib import Path
from datetime import datetime
from PIL import Image,ImageDraw
ROOT=Path(__file__).resolve().parents[1]
COMMON=Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411"
SRC=ROOT/'local/r411-confluence-v2/events.csv'; OUT=ROOT/'local/r411-visual-review-v2'; OUT.mkdir(parents=True,exist_ok=True)
def dt(s): return datetime.strptime(s,'%Y.%m.%d %H:%M:%S')
def ok(r):
 if r['tf']=='M15': return r['struct_fresh']=='1' and r['rare_fresh']=='1' and r['higher']=='1'
 if r['tf']=='M30': return r['struct']=='1' and r['rare_fresh']=='1' and r['higher']=='1'
 if r['tf']=='H1': return r['struct_fresh']=='1' and r['rare_fresh']=='1'
 return False
def load(tf):
 out=[]
 with open(COMMON/f'candles_XAUUSDm_{tf}.csv',encoding='utf-8-sig',newline='') as f:
  for r in csv.DictReader(f,delimiter=';'): out.append((dt(r['time']),float(r['open']),float(r['high']),float(r['low']),float(r['close'])))
 return out
rows=[]; seen=set()
with open(SRC,encoding='utf-8-sig',newline='') as f:
 for r in csv.DictReader(f):
  if r['tp']!='2.0' or not ok(r) or datetime.fromisoformat(r['touch']).year not in (2025,2026): continue
  k=(r['tf'],r['side'],r['touch'],r['B'])
  if k in seen: continue
  seen.add(k); rows.append(r)
rng=random.Random(41120); sel=[]
for tf in ('M15','M30','H1'):
 xs=[r for r in rows if r['tf']==tf]; rng.shuffle(xs); sel+=xs[:20]
cache={tf:load(tf) for tf in ('M15','M30','H1')}
def render(r,n):
 tf=r['tf']; b=cache[tf]; t=datetime.fromisoformat(r['touch']); level=float(r['B']); side=r['side']
 idx=min(range(len(b)),key=lambda i:abs((b[i][0]-t).total_seconds())); lo=max(0,idx-38); hi=min(len(b),idx+29); win=b[lo:hi]
 W,H=1050,520; L,R,T,BOT=62,20,42,40; PW,PH=W-L-R,H-T-BOT
 vals=[v for x in win for v in (x[2],x[3])]+[level]; ymin,ymax=min(vals),max(vals); pad=max((ymax-ymin)*.04,.1); ymin-=pad; ymax+=pad
 def py(v): return int(T+(ymax-v)/(ymax-ymin)*PH)
 im=Image.new('RGB',(W,H),'white'); d=ImageDraw.Draw(im)
 for k in range(5):
  yy=T+int(PH*k/4); d.line((L,yy,W-R,yy),fill=(230,230,230)); d.text((4,yy-6),f'{ymax-(ymax-ymin)*k/4:.1f}',fill='black')
 step=PW/max(1,len(win)); cw=max(2,int(step*.55))
 for j,x in enumerate(win):
  _,o,h,l,c=x; xx=int(L+(j+.5)*step); col=(45,45,45) if c>=o else (125,125,125)
  d.line((xx,py(h),xx,py(l)),fill=col); y1,y2=py(max(o,c)),max(py(min(o,c)),py(max(o,c))+1)
  d.rectangle((xx-cw//2,y1,xx+cw//2,y2),outline=col,fill=None if c>=o else col)
 d.line((L,py(level),W-R,py(level)),fill=(20,125,35) if side=='BUY' else (185,40,40),width=2)
 tx=int(L+(idx-lo+.5)*step); d.line((tx,T,tx,H-BOT),fill=(60,80,200))
 title=f'{n:02d} {tf} {side} {t:%Y-%m-%d %H:%M} B={level:.1f} 2R={r["result"]}'
 d.text((L,12),title,fill='black'); d.text((L,H-24),r['matches'][:145],fill='black')
 p=OUT/f'{n:02d}_{tf}_{side}.png'; im.save(p); return p
imgs=[render(r,i+1) for i,r in enumerate(sel)]
meta=[]
for i,r in enumerate(sel,1): meta.append({'id':i,'tf':r['tf'],'side':r['side'],'touch':r['touch'],'B':r['B'],'result2R':r['result'],'matches':r['matches']})
with open(OUT/'index.csv','w',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,fieldnames=meta[0].keys()); w.writeheader(); w.writerows(meta)
for g in range(6):
 group=imgs[g*10:(g+1)*10]; thumbs=[]
 for p in group:
  im=Image.open(p).convert('RGB'); im.thumbnail((520,258)); thumbs.append(im.copy())
 sheet=Image.new('RGB',(1040,1290),'white')
 for j,im in enumerate(thumbs): sheet.paste(im,((j%2)*520,(j//2)*258))
 sheet.save(OUT/f'sheet_{g+1}.jpg',quality=88)
print('rendered',len(imgs),'sheets',6,OUT)
