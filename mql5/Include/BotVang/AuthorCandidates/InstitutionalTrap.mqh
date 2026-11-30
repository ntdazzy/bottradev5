// Unchanged default3-Step equations, LuxAlgo, MPL2.0. Data only.
#ifndef BOTVANG_CANDIDATE_TRAP
#define BOTVANG_CANDIDATE_TRAP
#include <BotVang/AuthorObserver/Contract.mqh>

struct CTrapSide
{
   int step,timer;
   double level,trigger,call_close,call_trigger;
};
double COperand9(const double value) { return MathRound(value*1e9)/1e9; }
bool CTrapGt(const double a,const double b) { return RValid(a)&&RValid(b)&&COperand9(a)>COperand9(b); }
bool CTrapLt(const double a,const double b) { return CTrapGt(b,a); }
class CInstitutionalTrap
{
private:
   RWindow m_bars;
   RAtr14 m_atr;
   void Clear(CTrapSide &state)
   { state.step=state.timer=0; state.level=state.trigger=state.call_close=state.call_trigger=EMPTY_VALUE; }
   int Advance(CTrapSide &state,const int side,const double level,const RBar &bar)
   {
      bool sweep=side==1?CTrapLt(bar.l,level):CTrapGt(bar.h,level);
      if(sweep&&state.step==0) { state.step=1; state.level=level; state.timer=3; }
      if(state.step==1&&state.timer>0)
      {
         bool reject=side==1?CTrapGt(bar.c,state.level):CTrapLt(bar.c,state.level);
         double value=side==1?bar.h:bar.l;
         if(reject) { state.step=2; state.timer=10; state.trigger=value; }
         else
         {
            double prior=RValid(state.trigger)?state.trigger:side==1?0:1e10;
            state.trigger=side==1?MathMax(prior,value):MathMin(prior,value);
         }
      }
      bool signal=false;
      if(state.step==2&&state.timer>0)
      {
         bool previous=RValid(state.call_close)&&RValid(state.call_trigger)&&
            (side==1?COperand9(state.call_close)<=COperand9(state.call_trigger):COperand9(state.call_close)>=COperand9(state.call_trigger));
         signal=previous&&(side==1?CTrapGt(bar.c,state.trigger):CTrapLt(bar.c,state.trigger));
         state.call_close=bar.c; state.call_trigger=state.trigger;
         if(signal) { state.step=0; state.timer=0; }
      }
      state.timer=state.timer>0?state.timer-1:0; if(state.timer==0) state.step=0;
      return signal?1:0;
   }
public:
   CTrapSide bull,bear;
   double recent_high,recent_low;
   int bull_step1,bull_step2,bear_step1,bear_step2;
   void Reset(void)
   { m_bars.Reset(); m_atr.Reset(); Clear(bull); Clear(bear); recent_high=recent_low=EMPTY_VALUE; bull_step1=bull_step2=bear_step1=bear_step2=0; }
   void Step(const RBar &bar,RSample &s)
   {
      RClear(s); int n=m_bars.Size(); s.seq=n; s.known=bar.known; s.atr=m_atr.Step(bar);
      recent_high=recent_low=EMPTY_VALUE;
      if(n>=19)
      {
         for(int i=MathMax(0,n-20);i<n;i++)
         {
            RBar prior; m_bars.At(i,prior);
            recent_high=RValid(recent_high)?MathMax(recent_high,prior.h):prior.h;
            recent_low=RValid(recent_low)?MathMin(recent_low,prior.l):prior.l;
         }
      }
      int prior_bull=bull.step,prior_bear=bear.step;
      s.buy=Advance(bull,1,recent_low,bar); s.sell=Advance(bear,-1,recent_high,bar);
      if(s.buy||s.sell) s.entry=bar.c;
      bull_step1=bull.step==1&&prior_bull==0; bull_step2=bull.step==2&&prior_bull==1;
      bear_step1=bear.step==1&&prior_bear==0; bear_step2=bear.step==2&&prior_bear==1;
      m_bars.Push(bar);
   }
};
#endif
