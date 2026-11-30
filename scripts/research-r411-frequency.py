# Tần suất sau khi gộp tín hiệu cùng chiều trong 60 phút, tránh đếm trùng scalp.
import importlib.util,sys
from datetime import timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def imod(name,file):
 s=importlib.util.spec_from_file_location(name,file); m=importlib.util.module_from_spec(s); sys.modules[name]=m; s.loader.exec_module(m); return m
G=imod('gfreq',ROOT/'scripts/research-r411-gating.py'); RB=G.RB

def ncluster(xs):
 last={}; n=0
 for q in sorted(xs,key=lambda z:z[0]['time']):
  side=q[0]['side']; t=q[0]['time']
  if side not in last or t-last[side]>timedelta(minutes=60): n+=1
  last[side]=t
 return n

def main():
 m5,times,atr,sig=RB.DCA.signals(); htf=RB.load_htf(); rows=[]
 for s in sig:
  if s['time'].year!=2026: continue
  rb=RB.road_for(s,htf); R=abs(s['entry']-s['stop']); rr=rb[0]/R if rb and R else 99
  rows.append((s,1<=rr<2))
 days=len(set(x[0].date() for x in m5 if x[0].year==2026))
 for name,x in [('ALL',rows),('NO_1-2',[q for q in rows if not q[1]])]:
  c=ncluster(x); print(name,'raw',len(x),'clusters',c,'days',days,'clusters_per_day',round(c/days,2))
if __name__=='__main__': main()
