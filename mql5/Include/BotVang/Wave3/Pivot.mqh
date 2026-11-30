#ifndef WAVE3_PIVOT_MQH
#define WAVE3_PIVOT_MQH
#include "Series.mqh"

int W3Confirm(W3Series &s,const int closed,W3Pivot &events[],bool &ambiguous)
  {
   ArrayResize(events,0); ambiguous=false; int i=closed-3;
   if(i<3) return 0;
   double high=s.m5[i].b.h,low=s.m5[i].b.l; bool ph=true,pl=true;
   for(int k=1;k<=3;k++)
     {
      ph=ph && high>=s.m5[i-k].b.h && high>s.m5[i+k].b.h;
      pl=pl && low<=s.m5[i-k].b.l && low<s.m5[i+k].b.l;
     }
   if(!ph && !pl) return 0;
   int first_kind=ph?1:-1;
   if(ph && pl)
     {
      int ih=-1,il=-1;
      for(int j=s.m5[i].first;j<=s.m5[i].last;j++)
        { if(ih<0 && s.m1[j].h>=high) ih=j; if(il<0 && s.m1[j].l<=low) il=j; }
      if(ih<0 || il<0 || ih==il) { ambiguous=true; return 0; }
      first_kind=ih<il?1:-1;
     }
   int count=ph && pl?2:1; ArrayResize(events,count);
   for(int rank=0;rank<count;rank++)
     {
      W3Pivot p; ZeroMemory(p); p.valid=true; p.index=i; p.rank=rank;
      p.kind=rank==0?first_kind:-first_kind; p.formed=s.m5[i].b.t;
      p.known=s.m5[closed].b.t+300; p.price=p.kind>0?high:low;
      p.buffer=.1*s.m5[closed].v.atr; events[rank]=p;
     }
   return count;
  }
#endif
