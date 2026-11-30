// Initial detection expressions, LuxAlgo Three Bar Reversal, CC BY-NC-SA4.0.
#ifndef BOTVANG_AUTHOR_OBSERVER_THREE_BAR
#define BOTVANG_AUTHOR_OBSERVER_THREE_BAR
#include <BotVang/AuthorObserver/Contract.mqh>

class RThreeBar
{
private:
   RWindow m_bars;
   RAtr14 m_atr;
public:
   void Reset(void) { m_bars.Reset(); m_atr.Reset(); }
   void Step(const RBar &b,RSample &s)
   {
      RClear(s); int n=m_bars.Size(); s.seq=n; s.known=b.known; s.atr=m_atr.Step(b);
      RBar one,two;
      if(m_bars.At(n-1,one)&&m_bars.At(n-2,two))
      {
         s.buy=RLt(two.c,two.o)&&RLt(one.l,two.l)&&RLt(one.h,two.h)&&RLt(one.c,one.o)&&RGt(b.c,b.o)&&RGt(b.h,two.h);
         s.sell=RGt(two.c,two.o)&&RGt(one.h,two.h)&&RGt(one.l,two.l)&&RGt(one.c,one.o)&&RLt(b.c,b.o)&&RLt(b.l,two.l);
         if(s.buy||s.sell) { s.direction=s.buy?1:-1; s.entry=b.c; }
      }
      m_bars.Push(b);
   }
};
#endif
