# Prefix test detector vùng: chạy tới thời điểm T phải giống phần lịch sử của chạy toàn bộ.
# Mismatch = detector có hành vi "viết lại lịch sử" và không phù hợp live/backtest.
import importlib.util, sys
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; COMMON=Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411"

def imod(name,p):
 s=importlib.util.spec_from_file_location(name,p); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
M=imod('mapprefix',ROOT/'scripts/research-r411-map.py')

def zones(tf,b):
 a=M.wilder_atr(b)
 return M.detect_swings(tf,b,a,3,12,1.5)+M.detect_clusters(tf,b,a,3)+M.detect_rare(tf,b,a,.25,.60)

def key(z):
 return (z.family,z.role,z.origin,z.known,round(z.bottom,4),round(z.top,4),round(z.level,4))

def test(tf):
 b=M.load_bars(COMMON/f'candles_XAUUSDm_{tf}.csv',6000); full=zones(tf,b); failed=0
 checks=sorted(set(x for x in (1200,2400,3600,4800,5500) if x<len(b)))
 for T in checks:
  pre=zones(tf,b[:T]); A=Counter(key(z) for z in pre if z.known<T); B=Counter(key(z) for z in full if z.known<T)
  miss=A-B; extra=B-A; nmiss=sum(miss.values()); nextra=sum(extra.values())
  fam=Counter(k[0] for k,v in miss.items() for _ in range(v))
  print(tf,'T',T,'prefix',len(A),'full-known',len(B),'missing',nmiss,'extra',nextra,'missing_by_family',dict(fam))
  if nmiss or nextra: print('  sample_missing',list(miss.elements())[:2],'sample_extra',list(extra.elements())[:2])
  failed+=nmiss+nextra
 return failed

def main():
 fail=sum(test(tf) for tf in ('H1','H4'))
 print('PREFIX_FAIL_COUNT',fail)
if __name__=='__main__':main()
