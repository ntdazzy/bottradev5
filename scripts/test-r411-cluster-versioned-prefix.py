# Prefix test cho detector cluster versioned mới.
import importlib.util,sys
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; COMMON=Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411"

def imod(name,p):
 s=importlib.util.spec_from_file_location(name,p); m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m
M=imod('mapcvp',ROOT/'scripts/research-r411-map.py')

def key(z):return (z.family,z.role,z.origin,z.known,round(z.bottom,4),round(z.top,4),round(z.level,4))
def main():
 fail=0
 for tf in ('H1','H4'):
  b=M.load_bars(COMMON/f'candles_XAUUSDm_{tf}.csv',6000); a=M.wilder_atr(b); full=M.detect_clusters_versioned(tf,b,a,3)
  for T in (1200,2400,3600,4800,5500):
   if T>=len(b):continue
   bp=b[:T]; ap=M.wilder_atr(bp); pre=M.detect_clusters_versioned(tf,bp,ap,3)
   A=Counter(key(z) for z in pre if z.known<T);B=Counter(key(z) for z in full if z.known<T)
   n=sum((A-B).values())+sum((B-A).values()); fail+=n
   print(tf,'T',T,'versions',len(A),'mismatch',n)
 print('VERSIONED_PREFIX_FAIL',fail)
if __name__=='__main__':main()
