#ifndef WAVE3_INDICATORS_MQH
#define WAVE3_INDICATORS_MQH
#include "Types.mqh"

// Exact clean-reference initialization; no platform indicator handles.
void W3Indicators(W3M5 &bars[],const int i)
  {
   W3Values v; ZeroMemory(v);
   W3Bar b=bars[i].b;
   double tr=b.h-b.l;
   if(i==0)
     { v.atr=tr; v.ema20=b.c; v.ema50=b.c; v.sum=b.c; v.sum2=b.c*b.c; }
   else
     {
      W3Values prev=bars[i-1].v;
      double previous_close=bars[i-1].b.c;
      tr=MathMax(tr,MathMax(MathAbs(b.h-previous_close),MathAbs(b.l-previous_close)));
      v.atr=i<14?(prev.atr*i+tr)/(i+1):(prev.atr*13.0+tr)/14.0;
      v.ema20=(2.0/21.0)*b.c+(1.0-2.0/21.0)*prev.ema20;
      v.ema50=(2.0/51.0)*b.c+(1.0-2.0/51.0)*prev.ema50;
      double change=b.c-previous_close,u=MathMax(change,0.0),d=MathMax(-change,0.0);
      if(i<=14) { v.up=prev.up+u; v.down=prev.down+d; if(i==14){ v.up/=14.0; v.down/=14.0; } }
      else { v.up=(prev.up*13.0+u)/14.0; v.down=(prev.down*13.0+d)/14.0; }
      v.sum=prev.sum+b.c; v.sum2=prev.sum2+b.c*b.c;
     }
   v.rsi=i<14?EMPTY_VALUE:(v.down==0?100.0:100.0-100.0/(1.0+v.up/v.down));
   v.bb_low=EMPTY_VALUE; v.bb_high=EMPTY_VALUE; v.bb_width=EMPTY_VALUE; v.bb_pos=EMPTY_VALUE;
   if(i>=19)
     {
      double sum=v.sum-(i>=20?bars[i-20].v.sum:0.0);
      double sum2=v.sum2-(i>=20?bars[i-20].v.sum2:0.0);
      double mean=sum/20.0,variance=MathMax(0.0,sum2/20.0-mean*mean),deviation=2.0*MathSqrt(variance);
      v.bb_low=mean-deviation; v.bb_high=mean+deviation; v.bb_width=v.bb_high-v.bb_low;
      v.bb_pos=(b.c-v.bb_low)/MathMax(v.bb_width,1e-9); v.ready=true;
     }
   bars[i].v=v;
  }
#endif
