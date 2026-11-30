#ifndef WAVE3_TAGS_MQH
#define WAVE3_TAGS_MQH
#include "Series.mqh"
void W3Tags(W3Signal &s,W3Series &series)
  {
   s.pullback_ratio=EMPTY_VALUE; s.breakout_ratio=EMPTY_VALUE; s.b2=false; s.v2=false;
   s.pullback_status="NOT_BUY"; s.volume_status="NOT_BUY";
   if(s.side<0) return;
   s.pullback_status="INVALID_STRUCTURE"; s.volume_status="MISSING_BREAKOUT";
   if(!s.h1.valid || !s.h2.valid || !s.l1.valid || !s.l2.valid) return;
   double extension=s.h2.price-s.h1.price,depth=s.h2.price-s.l2.price;
   if(extension>0) s.pullback_ratio=depth/extension;
   if(extension>0 && depth>0 && s.l2.index>s.h2.index)
     { s.pullback_status="NORMAL"; s.b2=s.pullback_ratio>=.50 && s.pullback_ratio<1.00; }
   int start=s.l1.index+1;
   while(start<ArraySize(series.m5) && series.m5[start].b.t<s.h1.known-300) start++;
   for(int i=start;i<=s.h2.index;i++)
     {
      W3Bar b=series.m5[i].b;
      if(b.t+300>s.known || b.t+300<s.h1.known || b.h<=s.h1.price) continue;
      s.volume_status="MISSING_VOLUME";
      if(i>=20)
        {
         double total=0; bool valid=MathIsValidNumber(b.volume);
         for(int j=i-20;j<i;j++)
           { total+=series.m5[j].b.volume; valid=valid && MathIsValidNumber(series.m5[j].b.volume); }
         if(valid && total>0)
           { s.breakout_ratio=b.volume/(total/20.0); s.volume_status="PRESENT"; s.v2=s.breakout_ratio>=.75 && s.breakout_ratio<1.25; }
        }
      return;
     }
  }
#endif
