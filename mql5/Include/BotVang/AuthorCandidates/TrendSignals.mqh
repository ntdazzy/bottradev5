#ifndef BOTVANG_CANDIDATE_TREND_SIGNALS
#define BOTVANG_CANDIDATE_TREND_SIGNALS
#include <BotVang/AuthorObserver/Contract.mqh>

class CSourceAtr
{
private:
   int m_period,m_count;
   double m_sum,m_value,m_close;
public:
   void Reset(const int period) { m_period=period; m_count=0; m_sum=0; m_value=m_close=EMPTY_VALUE; }
   double Step(const RBar &b)
   {
      double previous=m_count==0?b.c:m_close;
      double tr=MathMax(b.h-b.l,MathMax(MathAbs(b.h-previous),MathAbs(b.l-previous)));
      m_close=b.c; m_count++;
      if(m_count<=m_period) { m_sum+=tr; if(m_count==m_period) m_value=m_sum/m_period; }
      else m_value=(m_value*(m_period-1)+tr)/m_period;
      return m_value;
   }
};
// Original defaults: ATR10, factor3, band-ratchet and direction-flip alerts.
class CSuperTrend
{
private:
   CSourceAtr m_source_atr;
   RAtr14 m_trial_atr;
   double m_close;
   int m_count;
public:
   double atr_value,upper,lower;
   int trend;
   void Reset(void)
   { m_source_atr.Reset(10); m_trial_atr.Reset(); m_count=0; m_close=atr_value=upper=lower=EMPTY_VALUE; trend=-1; }
   void Step(const RBar &b,RSample &s)
   {
      RClear(s); s.seq=m_count++; s.known=b.known; s.atr=m_trial_atr.Step(b); atr_value=m_source_atr.Step(b);
      int previous_trend=trend;
      if(RValid(atr_value))
      {
         double mid=(b.h+b.l)/2.0,basic_up=mid+3*atr_value,basic_low=mid-3*atr_value;
         double previous_up=RValid(upper)?upper:basic_up,previous_low=RValid(lower)?lower:basic_low;
         double close=RValid(m_close)?m_close:b.c;
         upper=RP(close<=previous_up?MathMin(basic_up,previous_up):basic_up);
         lower=RP(close>=previous_low?MathMax(basic_low,previous_low):basic_low);
         if(b.c>upper) trend=1; else if(b.c<lower) trend=-1;
      }
      s.buy=trend==1&&previous_trend==-1; s.sell=trend==-1&&previous_trend==1; s.state=trend;
      if(s.buy||s.sell) s.entry=b.c; m_close=b.c;
   }
};
// FVG Instantaneous Mitigation, LuxAlgo CC BY-NC-SA4.0. Width0, both sides on.
class CInstantFvg
{
private:
   RWindow m_bars;
   RAtr14 m_atr;
public:
   void Reset(void) { m_bars.Reset(); m_atr.Reset(); }
   void Step(const RBar &b,RSample &s)
   {
      RClear(s); int n=m_bars.Size(); s.seq=n; s.known=b.known; s.atr=m_atr.Step(b);
      if(n>=3)
      {
         RBar one,two,three; m_bars.At(n-1,one); m_bars.At(n-2,two); m_bars.At(n-3,three);
         s.buy=three.l>one.h&&two.c<three.l&&b.c>three.l;
         s.sell=one.l>three.h&&two.c>three.h&&b.c<three.h;
         if(s.buy||s.sell) s.entry=b.c;
      }
      m_bars.Push(b);
   }
};
#endif
