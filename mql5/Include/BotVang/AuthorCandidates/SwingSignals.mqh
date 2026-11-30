#ifndef BOTVANG_CANDIDATE_SWING_SIGNALS
#define BOTVANG_CANDIDATE_SWING_SIGNALS
#include <BotVang/AuthorObserver/Contract.mqh>

// RSI Failure Swing, LuxAlgo CC BY-NC-SA4.0; defaults14/70/30/3/strict.
class CRsiFailure
{
private:
   RAtr14 m_atr;
   double m_values[8],m_close,m_gain,m_loss;
   int m_count;
   double At(const int n) const { return n<0||n>=m_count?EMPTY_VALUE:m_values[n%8]; }
public:
   double value,ph,pl,hi,lo,bull_low,bull_fail,bull_hl,bear_high,bear_fail,bear_lh;
   int bull_stage,bear_stage;
   bool bull_left,bear_left;
   void Reset(void)
   {
      m_atr.Reset(); m_count=0; m_close=EMPTY_VALUE; m_gain=m_loss=0;
      ArrayInitialize(m_values,EMPTY_VALUE); value=ph=pl=hi=lo=bull_low=bull_fail=bull_hl=bear_high=bear_fail=bear_lh=EMPTY_VALUE;
      bull_stage=bear_stage=0; bull_left=bear_left=false;
   }
   void Step(const RBar &b,RSample &s)
   {
      RClear(s); int n=m_count; s.seq=n; s.known=b.known; s.atr=m_atr.Step(b); value=EMPTY_VALUE;
      if(n>0)
      {
         double change=b.c-m_close,up=MathMax(0,change),down=MathMax(0,-change);
         if(n<=14) { m_gain+=up/14.0; m_loss+=down/14.0; }
         else { m_gain=(m_gain*13+up)/14.0; m_loss=(m_loss*13+down)/14.0; }
         if(n>=14) value=m_loss==0?100:m_gain==0?0:100-100/(1+m_gain/m_loss);
      }
      m_values[n%8]=value; m_count++; m_close=b.c; hi=lo=ph=pl=EMPTY_VALUE;
      for(int i=MathMax(0,n-2);i<=n;i++)
      {
         double v=At(i); if(!RValid(v)) continue;
         hi=RValid(hi)?MathMax(hi,v):v; lo=RValid(lo)?MathMin(lo,v):v;
      }
      if(n>=3&&RValid(At(n-3)))
      {
         double center=At(n-3); bool high=true,low=true;
         for(int i=MathMax(0,n-6);i<=n;i++)
         {
            if(i==n-3||!RValid(At(i))) continue; double v=At(i);
            high=high&&(i<n-3?center>=v:center>v); low=low&&(i<n-3?center<=v:center<v);
         }
         if(high) ph=center; if(low) pl=center;
      }
      if(RValid(pl))
      {
         if(bull_stage>=2&&pl>bull_low&&pl<bull_fail&&(bull_stage==2||pl<bull_hl)&&pl>30)
         { bull_hl=pl; if(bull_stage==2) bull_stage=3; }
         else if(pl<30&&bull_stage<=1)
         {
            if(bull_stage==1&&!bull_left) { if(pl<bull_low) bull_low=pl; }
            else { bull_stage=1; bull_low=pl; bull_left=RValid(hi)&&hi>30; }
         }
         if(bear_stage==1&&pl<70&&RValid(hi)&&hi<=70) { bear_stage=2; bear_fail=pl; }
         else if(bear_stage==2&&pl<bear_fail) bear_fail=pl;
      }
      if(RValid(ph))
      {
         if(bear_stage>=2&&ph<bear_high&&ph>bear_fail&&(bear_stage==2||ph>bear_lh)&&ph<70)
         { bear_lh=ph; if(bear_stage==2) bear_stage=3; }
         else if(ph>70&&bear_stage<=1)
         {
            if(bear_stage==1&&!bear_left) { if(ph>bear_high) bear_high=ph; }
            else { bear_stage=1; bear_high=ph; bear_left=RValid(lo)&&lo<70; }
         }
         if(bull_stage==1&&ph>30&&RValid(lo)&&lo>=30) { bull_stage=2; bull_fail=ph; }
         else if(bull_stage==2&&ph>bull_fail) bull_fail=ph;
      }
      if(bull_stage==1&&RValid(value)&&value>30) bull_left=true;
      if(bear_stage==1&&RValid(value)&&value<70) bear_left=true;
      if(bull_stage>=2&&RValid(value)&&(value<bull_low||value<30)) bull_stage=0;
      if(bear_stage>=2&&RValid(value)&&(value>bear_high||value>70)) bear_stage=0;
      if(bull_stage==3&&RValid(value)&&value>bull_fail) { s.buy=1; bull_stage=0; }
      if(bear_stage==3&&RValid(value)&&value<bear_fail) { s.sell=1; bear_stage=0; }
      if(s.buy||s.sell) s.entry=b.c;
   }
};
// Rubber Band Liquidity Signals, LuxAlgo MPL2.0; defaults20/2/10/3.5/50.
class CRubberBand
{
private:
   RWindow m_bars;
   RAtr14 m_atr;
   double m_units[64];
   bool m_bull_trend[64],m_bear_trend[64];
public:
   int state,started,swept;
   double active_high,active_low,move,range_high,range_low;
   bool bull_condition,bear_condition;
   void Reset(void)
   {
      m_bars.Reset(); m_atr.Reset(); ArrayInitialize(m_units,EMPTY_VALUE);
      ArrayInitialize(m_bull_trend,false); ArrayInitialize(m_bear_trend,false);
      state=0; started=swept=-1; active_high=active_low=move=range_high=range_low=EMPTY_VALUE; bull_condition=bear_condition=false;
   }
   void Step(const RBar &b,RSample &s)
   {
      RClear(s); int n=m_bars.Size(); s.seq=n; s.known=b.known; s.atr=m_atr.Step(b); move=EMPTY_VALUE;
      bool bull=false,bear=false;
      if(n>=20)
      {
         RBar prior; m_bars.At(n-20,prior); move=b.c-prior.c; double unit=m_units[(n-20)%64];
         if(RValid(unit)) { bull=move>2*unit; bear=move< -2*unit; }
      }
      m_units[n%64]=s.atr; m_bull_trend[n%64]=bull; m_bear_trend[n%64]=bear;
      m_bars.Push(b); range_high=range_low=EMPTY_VALUE;
      if(n>=9)
      {
         for(int i=n-9;i<=n;i++)
         {
            RBar row; m_bars.At(i,row);
            range_high=RValid(range_high)?MathMax(range_high,row.h):row.h;
            range_low=RValid(range_low)?MathMin(range_low,row.l):row.l;
         }
      }
      bool consolidating=RValid(s.atr)&&RValid(range_high)&&range_high-range_low<3.5*s.atr;
      bull_condition=n>=10&&m_bull_trend[(n-10)%64]&&consolidating;
      bear_condition=n>=10&&m_bear_trend[(n-10)%64]&&consolidating;
      if(state==0&&(bull_condition||bear_condition))
      { state=bull_condition?1:-1; active_high=range_high; active_low=range_low; started=n-10; }
      if(state==1)
      {
         if(b.l<active_low&&b.c>active_low) { state=2; swept=n; }
         else if(b.c<active_low||b.c>active_high) state=0;
      }
      else if(state==-1)
      {
         if(b.h>active_high&&b.c<active_high) { state=-2; swept=n; }
         else if(b.c>active_high||b.c<active_low) state=0;
      }
      else if(state==2)
      {
         if(b.c>active_high) { s.buy=1; state=0; }
         else if(b.c<active_low) state=0;
      }
      else if(state==-2)
      {
         if(b.c<active_low) { s.sell=1; state=0; }
         else if(b.c>active_high) state=0;
      }
      if(state!=0&&n-started>50) state=0;
      if(s.buy||s.sell) s.entry=b.c; s.state=state;
   }
};
#endif
