#ifndef WAVE3_SERIES_MQH
#define WAVE3_SERIES_MQH
#include "Indicators.mqh"

class W3Series
  {
public:
   W3Bar m1[];
   W3M5 m5[];
   int cursor;
   bool pending;
   W3M5 current;
   void Reset() { ArrayResize(m5,0); cursor=0; pending=false; ZeroMemory(current); }
   bool Load(const string path,const bool append=false)
     {
      int f=FileOpen(path,FILE_READ|FILE_BIN|FILE_COMMON|FILE_SHARE_READ);
      if(f==INVALID_HANDLE){ W3Error("Series","OPEN_FAILED",path); return false; }
      ulong size=FileSize(f);
      if(size%56!=0 || size/56>2147483647){ FileClose(f); W3Error("Series","INVALID_BINARY",path); return false; }
      int n=(int)(size/56),old=append?ArraySize(m1):0;
      ArrayResize(m1,old+n,4096);
      uint read=n>0?FileReadArray(f,m1,old,n):0; FileClose(f);
      if(read!=(uint)n){ W3Error("Series","SHORT_READ",path); return false; }
      for(int i=old;i<old+n;i++)
        {
         if(m1[i].t%60!=0 || m1[i].l<=0 || m1[i].h<m1[i].l || !MathIsValidNumber(m1[i].c) ||
            (i>0 && m1[i].t<=m1[i-1].t))
           { W3Error("Series","INVALID_BAR",(string)i); return false; }
        }
      return true;
     }
   void Add(const W3Bar &bar) { int n=ArraySize(m1); ArrayResize(m1,n+1,4096); m1[n]=bar; }
   // Complete bars only. Returns one completed M5 at a time to preserve event order.
   bool Advance(const long time_ms,int &closed_index)
     {
      closed_index=-1;
      while(cursor<ArraySize(m1) && (m1[cursor].t+60)*1000<=time_ms)
        {
         W3Bar b=m1[cursor]; long bucket=(b.t/300)*300;
         if(pending && bucket!=current.b.t) { closed_index=Complete(); return true; }
         if(!pending)
           { ZeroMemory(current); current.b=b; current.b.t=bucket; current.first=cursor; current.last=cursor; pending=true; }
         else
           { current.b.h=MathMax(current.b.h,b.h); current.b.l=MathMin(current.b.l,b.l); current.b.c=b.c;
             current.b.volume+=b.volume; current.b.spread=b.spread; current.last=cursor; }
         cursor++;
        }
      if(pending && (current.b.t+300)*1000<=time_ms) { closed_index=Complete(); return true; }
      return false;
     }
   int Complete()
     {
      int n=ArraySize(m5); ArrayResize(m5,n+1,4096); m5[n]=current; pending=false;
      W3Indicators(m5,n); return n;
     }
   int FirstM1(const long seconds)
     {
      int lo=0,hi=ArraySize(m1);
      while(lo<hi) { int mid=(lo+hi)/2; if(m1[mid].t<seconds) lo=mid+1; else hi=mid; }
      return lo;
     }
  };
#endif
