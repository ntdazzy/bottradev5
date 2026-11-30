#ifndef BOTVANG_AUTHOR_PORTFOLIO_PROTECTION
#define BOTVANG_AUTHOR_PORTFOLIO_PROTECTION
#include <BotVang/AuthorPortfolio/Contract.mqh>

bool DProfitSettings(const DConfig &c)
{
   return MathIsValidNumber(c.breakeven_r)&&c.breakeven_r>0&&MathIsValidNumber(c.partial_r)&&c.partial_r>0&&
      (c.partial_percent==0||c.partial_percent==30||c.partial_percent==50||c.partial_percent==70);
}
double DPartialVolume(const double initial,const double remaining,const int percent,const DSpec &s)
{
   if(percent<=0||percent>=100||s.step<=0||s.min_volume<=0||!MathIsValidNumber(initial)||!MathIsValidNumber(remaining)) return 0;
   double volume=NormalizeDouble(MathFloor(initial*percent/100.0/s.step+1e-8)*s.step,8);
   double left=remaining-volume;
   if(volume<s.min_volume-1e-10||left<s.min_volume-1e-10||volume>s.max_volume+1e-10||
      MathAbs(left/s.step-MathRound(left/s.step))>1e-8) return 0;
   return volume;
}
bool DProfitReached(const DPlan &p,const MqlTick &q,const double trigger_r)
{
   if(!p.risk_ready||p.status!=D_OPEN||q.time_msc<p.known||q.bid<=0||q.ask<q.bid) return false;
   double risk=p.side*(p.fill-p.initial_stop),price=p.side==1?q.bid:q.ask;
   return risk>0&&p.side*(price-p.fill)>=risk*trigger_r-1e-10;
}
bool DBreakevenDue(const DConfig &c,const DPlan &p,const MqlTick &q,const bool reconciled=true)
{ return reconciled&&c.use_breakeven&&!p.breakeven_armed&&DPriceExit(p,q)==D_NONE&&DProfitReached(p,q,c.breakeven_r); }
bool DPartialDue(const DConfig &c,const DPlan &p,const MqlTick &q,const bool reconciled=true)
{
   return reconciled&&c.partial_percent>0&&!p.partial_done&&DPriceExit(p,q)==D_NONE&&DProfitReached(p,q,c.partial_r)&&
      (!c.use_breakeven||(p.breakeven_armed&&p.protection_ready));
}
#endif
