import csv, html
from pathlib import Path
from datetime import datetime

ROOT=Path(__file__).resolve().parents[1]
COMMON=Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411"
OUT=ROOT/"local/r411-map-v5"

bars=list(csv.DictReader(open(COMMON/"candles_XAUUSDm_H1.csv",encoding="utf-8-sig"),delimiter=";"))[-320:]
zones=list(csv.DictReader(open(OUT/"candidates.csv",encoding="utf-8-sig")))

W,H=1600,900
L,R,T,B=80,250,40,70
PW,PH=W-L-R,H-T-B
vals=[]
for x in bars:
    vals.extend([float(x['high']),float(x['low'])])
for z in zones:
    vals.extend([float(z['bottom']),float(z['top'])])
ymin,ymax=min(vals),max(vals)
pad=(ymax-ymin)*0.03
ymin-=pad; ymax+=pad

def y(v): return T+(ymax-v)/(ymax-ymin)*PH
def x(i): return L+(i+0.5)/len(bars)*PW
parts=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
       '<rect width="100%" height="100%" fill="white"/>']
# lưới giá
for k in range(9):
    v=ymax-(ymax-ymin)*k/8
    yy=y(v)
    parts.append(f'<line x1="{L}" y1="{yy:.1f}" x2="{W-R}" y2="{yy:.1f}" stroke="#ddd"/>')
    parts.append(f'<text x="10" y="{yy+5:.1f}" font-size="14">{v:.1f}</text>')

# vùng ứng viên
for z in zones:
    lo,hi=float(z['bottom']),float(z['top'])
    yy1,yy2=y(hi),y(lo)
    side=z['side']
    fill='rgba(80,180,100,0.16)' if side=='BUY' else 'rgba(220,80,80,0.14)'
    stroke='#3a8f4c' if side=='BUY' else '#b33a3a'
    parts.append(f'<rect x="{L}" y="{yy1:.1f}" width="{PW}" height="{max(1,yy2-yy1):.1f}" fill="{fill}" stroke="{stroke}" stroke-width="1"/>')

# nến H1
cw=max(1.0,PW/len(bars)*0.65)
for i,b in enumerate(bars):
    o,h,l,c=map(float,(b['open'],b['high'],b['low'],b['close']))
    xx=x(i); up=c>=o; col='#222' if up else '#777'
    parts.append(f'<line x1="{xx:.1f}" y1="{y(h):.1f}" x2="{xx:.1f}" y2="{y(l):.1f}" stroke="{col}"/>')
    yy=min(y(o),y(c)); hh=max(1,abs(y(o)-y(c)))
    fill='white' if up else '#777'
    parts.append(f'<rect x="{xx-cw/2:.1f}" y="{yy:.1f}" width="{cw:.1f}" height="{hh:.1f}" fill="{fill}" stroke="{col}"/>')
# nhãn vùng bên phải
zones2=sorted(zones,key=lambda z:float(z['level']),reverse=True)
last_y=-999
for z in zones2:
    yy=y(float(z['level']))
    if yy-last_y<18: yy=last_y+18
    last_y=yy
    side=z['side']; col='#237a39' if side=='BUY' else '#a52d2d'
    txt=f"{side} {z['tf']} {z['family']} {float(z['level']):.1f} s={z['score']} f={z['flips']}"
    parts.append(f'<line x1="{W-R}" y1="{y(float(z["level"])):.1f}" x2="{W-R+18}" y2="{yy:.1f}" stroke="{col}"/>')
    parts.append(f'<text x="{W-R+22}" y="{yy+5:.1f}" font-size="12" fill="{col}">{html.escape(txt)}</text>')

last=bars[-1]
parts.append(f'<text x="{L}" y="25" font-size="18" font-weight="bold">R411 map H1 - last {len(bars)} bars - close {last["close"]}</text>')
parts.append('</svg>')
body=''.join(parts)
page=f'<!doctype html><html><body style="margin:0">{body}</body></html>'
(OUT/'map_h1.html').write_text(page,encoding='utf-8')
print(OUT/'map_h1.html')
