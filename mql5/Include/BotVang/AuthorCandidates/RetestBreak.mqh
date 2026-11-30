// Retest & Break Setup, LuxAlgo CC BY-NC-SA4.0; defaults5/20/20/2.
#ifndef BOTVANG_CANDIDATE_RETEST_BREAK
#define BOTVANG_CANDIDATE_RETEST_BREAK
#include <BotVang/AuthorCandidates/Reversal123.mqh>

struct CRetestSide
{
   double current,broken,recent;
   int current_bar,broken_bar,last,count,state,total,completed;
};
class CRetestBreak
{
private:
   RWindow m_bars;
   RAtr14 m_atr;
   void Clear(CRetestSide &p)
   { ZeroMemory(p); p.current=p.broken=p.recent=EMPTY_VALUE; p.current_bar=p.broken_bar=p.last=-1; }
   int Advance(CRetestSide &p,const int side,const double pivot,const RBar &b,const int n)
   {
      if(RValid(pivot)) { p.current=pivot; p.current_bar=n-5; }
      int signal=0;
      if(p.state==0)
      {
         if(RValid(p.current)&&side*(b.c-p.current)>0)
         { p.broken=p.current; p.broken_bar=p.current_bar; p.recent=side==1?b.h:b.l; p.state=1; p.last=p.broken_bar; p.count=0; p.current=EMPTY_VALUE; }
      }
      else if(p.state==1)
      {
         p.recent=side==1?MathMax(p.recent,b.h):MathMin(p.recent,b.l);
         if(n-p.last<=20)
         {
            bool wick=side==1?b.l<=p.broken:b.h>=p.broken;
            double body=side==1?MathMin(b.o,b.c):MathMax(b.o,b.c);
            if(wick&&side*(body-p.broken)>0)
            { p.count++; p.last=n; if(p.count==2) { p.state=2; p.total++; } }
         }
         else { p.state=0; p.broken=p.recent=EMPTY_VALUE; }
      }
      else if(p.state==2)
      {
         if(side*(b.c-p.recent)>0)
         { if(n-p.last<=20) { signal=1; p.completed++; } p.state=0; p.broken=p.recent=EMPTY_VALUE; }
         else if(n-p.last>20) { p.state=0; p.broken=p.recent=EMPTY_VALUE; }
      }
      return signal;
   }
public:
   CRetestSide bull,bear;
   double ph,pl;
   void Reset(void) { m_bars.Reset(); m_atr.Reset(); Clear(bull); Clear(bear); ph=pl=EMPTY_VALUE; }
   void Step(const RBar &b,RSample &s)
   {
      RClear(s); int n=m_bars.Size(); s.seq=n; s.known=b.known; s.atr=m_atr.Step(b);
      m_bars.Push(b); CPivot5(m_bars,n,ph,pl);
      s.buy=Advance(bull,1,ph,b,n); s.sell=Advance(bear,-1,pl,b,n);
      if(s.buy||s.sell) s.entry=b.c;
   }
};
#endif
