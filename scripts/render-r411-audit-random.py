# Replay trực quan detector vùng R411/Rare SnR, mẫu ngẫu nhiên cố định.
# Không giao dịch; chỉ tạo ảnh để review hình học và độ nhiễu.
import csv, html, random, subprocess
from bisect import bisect_left
from datetime import datetime
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
COMMON=Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411"
ZONES=ROOT/"local/r411-map-v7/zones.csv"
OUT=ROOT/"local/r411-visual-audit-v1"; OUT.mkdir(parents=True,exist_ok=True)
EDGE=Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
SEED=411

def load_bars(tf):
    out=[]
    with open(COMMON/f"candles_XAUUSDm_{tf}.csv",encoding="utf-8-sig",newline="") as f:
        for r in csv.DictReader(f,delimiter=';'):
            out.append((datetime.strptime(r['time'],'%Y.%m.%d %H:%M:%S'),
                        float(r['open']),float(r['high']),float(r['low']),float(r['close'])))
    return out

def base_role(fam):
    return -1 if fam.endswith(('HIGH','A','BEAR')) else +1

def choose_samples(rows):
    rnd=random.Random(SEED); groups=[]
    specs=[('SWING',lambda r:r['family'].startswith('SWING_') and r['important']=='1'),
           ('CLUSTER',lambda r:r['family'].startswith('CLUSTER_')),
           ('DOJI',lambda r:r['family'].startswith('DOJI_') and float(r['strength'])>=.7),
           ('GAP',lambda r:r['family'].startswith('GAP_') and float(r['strength'])>=.7),
           ('CLASSIC',lambda r:r['family'].startswith('CLASSIC_') and float(r['strength'])>=.7)]
    for name,fn in specs:
        pool=[r for r in rows if r['tf'] in ('M30','H1','H4') and fn(r)
              and r['known_time']>='2025-01-01' and r['known_time']<'2026-09-01']
        rnd.shuffle(pool); groups += [(name,x) for x in pool[:2]]
    high=[r for r in rows if int(r['flips'])>=4 and r['important']=='1'
          and r['tf'] in ('H1','H4') and r['known_time']>='2025-01-01']
    rnd.shuffle(high); groups += [('HIGH_FLIP',x) for x in high[:2]]
    return groups

def flip_events(bars,z,known_idx,limit_idx):
    role=base_role(z['family']); lev=float(z['level']); ev=[]
    for j in range(known_idx+1,min(len(bars),limit_idx+1)):
        c=bars[j][4]
        if role>0 and c<lev: role=-1; ev.append((j,'SBR'))
        elif role<0 and c>lev: role=+1; ev.append((j,'RBS'))
    return ev

def render_one(idx,kind,z,bars):
    times=[x[0] for x in bars]; origin=datetime.fromisoformat(z['origin_time']); known=datetime.fromisoformat(z['known_time'])
    oi=bisect_left(times,origin); ki=bisect_left(times,known)
    start=max(0,oi-35); end=min(len(bars)-1,ki+65); view=bars[start:end+1]
    flips=flip_events(bars,z,ki,end)
    W,H=1600,900; L,R,T,B=90,300,55,75; PW,PH=W-L-R,H-T-B
    lo=float(z['bottom']); hi=float(z['top']); lev=float(z['level'])
    vals=[v for x in view for v in (x[2],x[3])] + [lo,hi]
    ymin,ymax=min(vals),max(vals); pad=max((ymax-ymin)*.05,1e-6); ymin-=pad; ymax+=pad
    def yy(v): return T+(ymax-v)/(ymax-ymin)*PH
    def xx(k): return L+(k+.5)/len(view)*PW
    p=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}">',
       '<rect width="100%" height="100%" fill="white"/>']
    for n in range(9):
        v=ymax-(ymax-ymin)*n/8; y=yy(v)
        p.append(f'<line x1="{L}" y1="{y:.1f}" x2="{W-R}" y2="{y:.1f}" stroke="#e3e3e3"/>')
        p.append(f'<text x="12" y="{y+5:.1f}" font-size="14">{v:.1f}</text>')
    fill='#dff2df' if base_role(z['family'])>0 else '#f7dddd'; stroke='#338844' if base_role(z['family'])>0 else '#b43c3c'
    p.append(f'<rect x="{L}" y="{yy(hi):.1f}" width="{PW}" height="{max(2,yy(lo)-yy(hi)):.1f}" fill="{fill}" stroke="{stroke}"/>')
    cw=max(1,PW/len(view)*.62)
    for k,x in enumerate(view):
        _,o,h,l,c=x; xpos=xx(k); up=c>=o; col='#222' if up else '#777'
        p.append(f'<line x1="{xpos:.1f}" y1="{yy(h):.1f}" x2="{xpos:.1f}" y2="{yy(l):.1f}" stroke="{col}"/>')
        y0=min(yy(o),yy(c)); hh=max(1,abs(yy(o)-yy(c))); body='white' if up else '#777'
        p.append(f'<rect x="{xpos-cw/2:.1f}" y="{y0:.1f}" width="{cw:.1f}" height="{hh:.1f}" fill="{body}" stroke="{col}"/>')
    for bar_i,label,col in [(oi,'ORIGIN','#3957a5'),(ki,'KNOWN','#7b3ca5')]:
        if start<=bar_i<=end:
            xline=xx(bar_i-start); p.append(f'<line x1="{xline:.1f}" y1="{T}" x2="{xline:.1f}" y2="{H-B}" stroke="{col}" stroke-width="2"/>')
            p.append(f'<text x="{xline+4:.1f}" y="{T+18}" font-size="13" fill="{col}">{label}</text>')
    for n,(bar_i,label) in enumerate(flips[:5],1):
        xline=xx(bar_i-start); p.append(f'<line x1="{xline:.1f}" y1="{T}" x2="{xline:.1f}" y2="{H-B}" stroke="#d47a00" stroke-dasharray="5,4"/>')
        p.append(f'<text x="{xline+3:.1f}" y="{T+35+15*n}" font-size="12" fill="#b46600">F{n}:{label}</text>')
    title=f"#{idx:02d} {kind} {z['tf']} {z['family']}  zone {lo:.2f}-{hi:.2f}  strength={z['strength']} finalFlips={z['flips']}"
    p.append(f'<text x="{L}" y="28" font-size="19" font-weight="bold">{html.escape(title)}</text>')
    meta=f"origin {z['origin_time']} | known {z['known_time']} | final role {z['role']} | fresh={z['fresh']} touches={z['touches']}"
    p.append(f'<text x="{L}" y="48" font-size="13">{html.escape(meta)}</text>')
    for n in range(0,len(view),max(1,len(view)//8)):
        p.append(f'<text x="{xx(n)-25:.1f}" y="{H-30}" font-size="11" transform="rotate(35 {xx(n)-25:.1f},{H-30})">{view[n][0].strftime("%m-%d %H:%M")}</text>')
    p.append('</svg>')
    hpath=OUT/f'audit_{idx:02d}.html'; png=OUT/f'audit_{idx:02d}.png'
    hpath.write_text('<html><body style="margin:0">'+''.join(p)+'</body></html>',encoding='utf-8')
    if EDGE.exists():
        subprocess.run([str(EDGE),'--headless','--disable-gpu','--hide-scrollbars',f'--screenshot={png}','--window-size=1600,900',hpath.as_uri()],
                       stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=20)
    return {'id':idx,'kind':kind,'tf':z['tf'],'family':z['family'],'origin':z['origin_time'],
            'known':z['known_time'],'strength':z['strength'],'final_flips':z['flips'],'png':png.name}

def main():
    rows=list(csv.DictReader(open(ZONES,encoding='utf-8-sig',newline='')))
    samples=choose_samples(rows); cache={}; manifest=[]
    for idx,(kind,z) in enumerate(samples,1):
        tf=z['tf']; cache.setdefault(tf,load_bars(tf))
        manifest.append(render_one(idx,kind,z,cache[tf]))
    with open(OUT/'manifest.csv','w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(manifest[0].keys())); w.writeheader(); w.writerows(manifest)
    print('audit images',len(manifest),'out',OUT)
    for r in manifest: print(r)

if __name__=='__main__': main()
