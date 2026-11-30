# Kiểm tra 15 candidate hiện tại có nằm trong chuỗi flip nhanh/chop hay không.
import csv, importlib.util, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
COMMON=Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411"
CANDS=ROOT/'local/r411-map-v7/candidates.csv'

def imod(name,p):
 s=importlib.util.spec_from_file_location(name,p); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
M=imod('mapcs',ROOT/'scripts/research-r411-map.py')

def flips_for(z,b):
 role=z.role; out=[]
 for j in range(z.known+1,len(b)):
  c=b[j].c
  if role>0 and c<z.level: role=-1; out.append(j)
  elif role<0 and c>z.level: role=1; out.append(j)
 return out

def main():
 c=list(csv.DictReader(open(CANDS,encoding='utf-8-sig',newline=''))); cache={}
 for r in c:
  tf=r['tf']
  if tf not in cache:
   b=M.load_bars(COMMON/f'candles_XAUUSDm_{tf}.csv',6000); a=M.wilder_atr(b)
   zs=M.detect_swings(tf,b,a,3,12,1.5)+M.detect_clusters(tf,b,a,3)+M.detect_rare(tf,b,a,.25,.60); cache[tf]=(b,zs)
  b,zs=cache[tf]; level=float(r['level']); origin=r['origin_time']
  m=[z for z in zs if z.family==r['family'] and b[z.origin].t.isoformat(sep=' ')==origin and abs(z.level-level)<.02]
  if not m: print('NO_MATCH',tf,r['family'],level,origin); continue
  z=m[0]; f=flips_for(z,b); gap=(f[-1]-f[-2]) if len(f)>=2 else 9999
  age=(len(b)-1-f[-1]) if f else 9999
  rapid=(len(f)>=2 and gap<=5)
  print(tf,r['family'],r['side'],'level',round(level,2),'score',r['score'],'flips',len(f),
        'last_gap',gap,'bars_since_last',age,'RAPID' if rapid else 'STABLE')

if __name__=='__main__':main()
