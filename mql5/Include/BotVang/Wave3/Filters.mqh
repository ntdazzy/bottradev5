#ifndef WAVE3_FILTERS_MQH
#define WAVE3_FILTERS_MQH
#include "Types.mqh"
void W3Filters(W3Signal &s,const W3M5 &bar)
  {
   s.v=bar.v; s.sl=s.anchor.valid?s.anchor.price-s.side*.1*s.v.atr:EMPTY_VALUE;
   s.directional_rsi=s.v.ready?(s.side>0?s.v.rsi:100.0-s.v.rsi):EMPTY_VALUE;
   s.directional_bb=s.v.ready?(s.side>0?s.v.bb_pos:1.0-s.v.bb_pos):EMPTY_VALUE;
   s.rsi_pass=s.v.ready && s.directional_rsi>=65;
   s.ema_pass=s.v.ready && (s.side>0?(bar.b.c>s.v.ema20 && s.v.ema20>s.v.ema50):(bar.b.c<s.v.ema20 && s.v.ema20<s.v.ema50));
   s.bb_pass=s.v.ready && s.directional_bb>=.80;
   s.width_pass=s.v.ready && s.v.bb_width/MathMax(s.v.atr,1e-9)>=4.50;
  }
string W3Reject(const W3Signal &s)
  {
   if(!s.family_b) return "NO_STRUCTURE";
   if(!s.v.ready) return "MISSING_DATA";
   string reason="";
   if(!s.rsi_pass) reason+="RSI_LOW|";
   if(!s.ema_pass) reason+="EMA_NOT_ALIGNED|";
   if(!s.bb_pass) reason+="BB_POSITION_LOW|";
   if(!s.width_pass) reason+="BB_WIDTH_LOW|";
   if(reason!="") reason=StringSubstr(reason,0,StringLen(reason)-1);
   return reason;
  }
#endif
