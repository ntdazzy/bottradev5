#ifndef WAVE3_DEMO_CENT10_RISK_MQH
#define WAVE3_DEMO_CENT10_RISK_MQH
#include "Types.mqh"

bool W3ValidSpec(const W3DemoSpec &s)
  {
   return MathIsValidNumber(s.tick_size) && s.tick_size>0 && MathIsValidNumber(s.tick_value_loss) && s.tick_value_loss>0 &&
          MathIsValidNumber(s.volume_step) && s.volume_step>0 && s.min_volume>0 && s.max_volume>=s.min_volume && s.point>0;
  }
double W3RoundStop(const int side,const double price,const W3DemoSpec &s)
  {
   if(s.tick_size<=0 || price<=0 || !MathIsValidNumber(price)) return 0;
   double units=price/s.tick_size;
   return NormalizeDouble((side>0?MathFloor(units+1e-9):MathCeil(units-1e-9))*s.tick_size,s.digits);
  }
bool W3ValidVolume(const double volume,const W3DemoSpec &s)
  {
   if(!MathIsValidNumber(volume) || s.volume_step<=0 || volume<s.min_volume-1e-10 || volume>s.max_volume+1e-10) return false;
   return MathAbs(volume/s.volume_step-MathRound(volume/s.volume_step))<=1e-7;
  }
bool W3H50Volumes(const double initial,const W3DemoSpec &s,double &partial,double &runner)
  {
   partial=0;runner=0;if(!W3ValidVolume(initial,s)) return false;
   long units=(long)MathRound(initial/s.volume_step);
   if(units<2 || units%2!=0) return false;
   partial=NormalizeDouble((units/2)*s.volume_step,8);runner=partial;
   return W3ValidVolume(partial,s) && W3ValidVolume(runner,s);
  }
// Loss of 1 lot from entry to stop; 0 when either estimate is unusable.
double W3LossPerLot(const double entry,const double stop,const W3DemoSpec &s,const double broker_loss_per_lot)
  {
   double formula_loss=MathAbs(entry-stop)/s.tick_size*s.tick_value_loss;
   if(!MathIsValidNumber(broker_loss_per_lot) || broker_loss_per_lot<=0 || formula_loss<=0) return 0;
   // Both figures must be valid; take the larger loss so currency conversion
   // or a differing loss tick value cannot silently increase estimated risk.
   return MathMax(formula_loss,broker_loss_per_lot);
  }
// raw_units = budget floored to broker steps (never rounded up); -1 when not reached.
// >=2: even count, exact H50 halves. ==1: one step held WHOLE. 0: skip.
double W3RiskLots(const double balance,const double percent,const double entry,const double stop,const W3DemoSpec &s,const double broker_loss_per_lot,string &reason,bool &whole,long &raw_units)
  {
   reason="INVALID_VOLUME";whole=false;raw_units=-1;
   if(!W3ValidSpec(s) || !MathIsValidNumber(balance) || balance<=0 || !MathIsValidNumber(percent) || percent<=0 || percent>W3_DEMO_MAX_RISK_PERCENT ||
      !MathIsValidNumber(entry) || !MathIsValidNumber(stop) || entry<=0 || stop<=0 || entry==stop) return 0;
   double loss=W3LossPerLot(entry,stop,s,broker_loss_per_lot);
   if(loss<=0){reason="RISK_CALC_FAILED";return 0;}
   double budget=balance*percent/100.0;
   double maximum=MathMin(s.max_volume,budget/loss);
   if(s.volume_limit>0) maximum=MathMin(maximum,s.volume_limit);
   raw_units=(long)MathFloor(maximum/s.volume_step+1e-9);
   if(raw_units<=0){raw_units=0;reason="LOT_BELOW_ONE_STEP";return 0;}
   double volume,partial,runner;
   if(raw_units==1)
     {
      volume=NormalizeDouble(s.volume_step,8);
      if(!W3ValidVolume(volume,s)){reason="WHOLE_VOLUME_UNAVAILABLE";return 0;}
     }
   else
     {
      long units=raw_units-raw_units%2; // exact 50/50; odd units round DOWN, never raise risk
      volume=NormalizeDouble(units*s.volume_step,8);
      if(!W3H50Volumes(volume,s,partial,runner)){reason="H50_VOLUME_UNAVAILABLE";return 0;}
     }
   if(volume*loss>budget+1e-7){reason="RISK_BUDGET_EXCEEDED";return 0;}
   whole=raw_units==1;reason="PASS";return volume;
  }
bool W3ValidStop(const int side,const double stop,const W3Quote &quote,const W3DemoSpec &spec,const bool modify,string &reason)
  {
   reason="INVALID_STOP";
   if(!W3ValidQuote(quote) || !W3ValidSpec(spec) || !MathIsValidNumber(stop) || stop<=0) return false;
   if(MathAbs(stop/spec.tick_size-MathRound(stop/spec.tick_size))>1e-6) return false;
   double exit_price=side>0?quote.bid:quote.ask,distance=side*(exit_price-stop);
   if(distance<=0 || distance+1e-10<spec.stops_level*spec.point) return false;
   if(modify && distance<=spec.freeze_level*spec.point+1e-10){reason="FREEZE_LEVEL";return false;}
   reason="PASS";return true;
  }
#endif
