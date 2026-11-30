import csv, html
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
COMMON=Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411"
OUT=ROOT/"local/r411-map-v6"
bars=list(csv.DictReader(open(COMMON/"candles_XAUUSDm_H4.csv",encoding="utf-8-sig"),delimiter=";"))[-220:]
start=bars[0]['time']
start_iso=start.replace('.', '-').replace(' ', ' ', 1)
allz=list(csv.DictReader(open(OUT/"zones.csv",encoding="utf-8-sig")))
zones=[z for z in allz if z['tf']=='H4' and z['family'] in ('CLUSTER_HIGH','CLUSTER_LOW','SWING_HIGH','SWING_LOW') and z['known_time']>=start_iso and z['fresh']=='1']
W,H=1600,900; L,R,T,B=80,280,40,70; PW,PH=W-L-R,H-T-B
vals=[]
for b in bars: vals += [float(b['high']),float(b['low'])]
for z in zones: vals += [float(z['bottom']),float(z['top'])]
ymin,ymax=min(vals),max(vals); pad=(ymax-ymin)*.03; ymin-=pad; ymax+=pad
def y(v): return T+(ymax-v)/(ymax-ymin)*PH
def x(i): return L+(i+.5)/len(bars)*PW
p=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}"><rect width="100%" height="100%" fill="white"/>']
for k in range(9):
 v=ymax-(ymax-ymin)*k/8; yy=y(v); p.append(f'<line x1="{L}" y1="{yy}" x2="{W-R}" y2="{yy}" stroke="#ddd"/><text x="10" y="{yy+5}" font-size="14">{v:.1f}</text>')
for z in zones:
 lo,hi=float(z['bottom']),float(z['top']); yy1,yy2=y(hi),y(lo); sell=z['role']=='SELL'
 fill='rgba(220,80,80,.14)' if sell else 'rgba(80,180,100,.16)'; stroke='#b33a3a' if sell else '#3a8f4c'
 p.append(f'<rect x="{L}" y="{yy1}" width="{PW}" height="{max(1,yy2-yy1)}" fill="{fill}" stroke="{stroke}"/>')
cw=max(1,PW/len(bars)*.65)
for i,b in enumerate(bars):
 o,h,l,c=map(float,(b['open'],b['high'],b['low'],b['close'])); xx=x(i); up=c>=o; col='#222' if up else '#777'
 p.append(f'<line x1="{xx}" y1="{y(h)}" x2="{xx}" y2="{y(l)}" stroke="{col}"/>')
 yy=min(y(o),y(c)); hh=max(1,abs(y(o)-y(c))); fill='white' if up else '#777'
 p.append(f'<rect x="{xx-cw/2}" y="{yy}" width="{cw}" height="{hh}" fill="{fill}" stroke="{col}"/>')
last_y=-999
for z in sorted(zones,key=lambda z:float(z['level']),reverse=True):
 yy=y(float(z['level'])); yy=max(yy,last_y+18); last_y=yy
 col='#a52d2d' if z['role']=='SELL' else '#237a39'; txt=f"{z['role']} {z['family']} {float(z['bottom']):.1f}-{float(z['top']):.1f} level={float(z['level']):.1f}"
 p.append(f'<text x="{W-R+15}" y="{yy+5}" font-size="12" fill="{col}">{html.escape(txt)}</text>')
p.append(f'<text x="{L}" y="25" font-size="18" font-weight="bold">H4 fresh structural zones - {start} to {bars[-1]["time"]}</text></svg>')
(OUT/'map_h4.html').write_text('<html><body style="margin:0">'+''.join(p)+'</body></html>',encoding='utf-8')
print(OUT/'map_h4.html')
