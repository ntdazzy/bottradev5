// Swing Breakouts Tests & Retests, LuxAlgo CC BY-NC-SA4.0; unchanged defaults.
#ifndef BOTVANG_CANDIDATE_SWING_TESTS
#define BOTVANG_CANDIDATE_SWING_TESTS
#include <BotVang/AuthorCandidates/TrendSignals.mqh>
#include <BotVang/AuthorCandidates/InstitutionalTrap.mqh>

struct CSwingSide
{
   int state,left,right,lab1_count,lab1_latest,lab2_count,lab2_latest;
   double price,top,bottom;
   bool has_box;
};
class CSwingTests
{
private:
   RWindow m_bars;
   RAtr14 m_atr;
   CSourceAtr m_width;
   double m_sum;
   void Clear(CSwingSide &p)
   { ZeroMemory(p); p.price=p.top=p.bottom=EMPTY_VALUE; p.left=p.right=p.lab1_latest=p.lab2_latest=-1; }
   int Advance(CSwingSide &p,CSwingSide &before,const int side,const double pivot,const RBar &b,const int n)
   {
      before=p; int phase=p.state,event=0;
      if(phase==0)
      {
         if(RValid(pivot))
         { p.state=1; p.price=pivot; p.has_box=true; p.left=n-1; p.right=n; p.top=side==1?pivot+width:pivot; p.bottom=side==1?pivot:pivot-width; p.lab1_count=p.lab2_count=0; p.lab1_latest=p.lab2_latest=-1; }
      }
      else if(before.right-before.left>=500)
      {
         int count=phase==1?p.lab1_count:p.lab2_count;
         if(count>0) p.right=phase==1?p.lab1_latest:p.lab2_latest;
         else { p.has_box=false; p.left=p.right=-1; p.top=p.bottom=EMPTY_VALUE; }
         p.state=0;
      }
      else
      {
         p.right=n;
         if(phase==1)
         {
            bool broken=side==1?CTrapLt(b.c,before.bottom):CTrapGt(b.c,before.top);
            if(broken) { p.state=2; p.left=p.right=n; p.price=side==1?before.top:before.bottom; }
            bool crossing=side==1?(CTrapGt(b.c,before.top)&&CTrapLt(b.o,before.top)):(CTrapLt(b.c,before.bottom)&&CTrapGt(b.o,before.bottom));
            if(crossing&&(p.lab1_count==0||n-p.lab1_latest>0)) { p.lab1_count++; p.lab1_latest=n; event=side; }
         }
         else
         {
            if(side==1?CTrapGt(b.c,before.top):CTrapLt(b.c,before.bottom)) p.state=0;
            bool crossing=side==1?(CTrapLt(b.c,before.bottom)&&CTrapGt(b.o,before.bottom)):(CTrapGt(b.c,before.top)&&CTrapLt(b.o,before.top));
            if(crossing&&(p.lab2_count==0||n-p.lab2_latest>0)) { p.lab2_count++; p.lab2_latest=n; event=side==1?-2:2; }
         }
      }
      return event;
   }
public:
   CSwingSide bull,bear,before_bull,before_bear;
   double ph,pl,width;
   int retest_buy,retest_sell;
   void Reset(void)
   { m_bars.Reset(); m_atr.Reset(); m_width.Reset(200); m_sum=0; Clear(bull); Clear(bear); Clear(before_bull); Clear(before_bear); ph=pl=EMPTY_VALUE; width=0; retest_buy=retest_sell=0; }
   void Step(const RBar &b,RSample &s)
   {
      RClear(s); int n=m_bars.Size(); s.seq=n; s.known=b.known; s.atr=m_atr.Step(b); m_bars.Push(b);
      m_sum+=b.h-b.l; double atr200=m_width.Step(b); width=RValid(atr200)?atr200:m_sum/(n+1);
      ph=pl=EMPTY_VALUE;
      if(n>=11)
      {
         RBar center,row; m_bars.At(n-1,center); bool hi=true,lo=true;
         for(int i=n-11;i<=n;i++)
         {
            if(i==n-1) continue; m_bars.At(i,row);
            hi=hi&&(i<n-1?!CTrapLt(center.h,row.h):CTrapGt(center.h,row.h));
            lo=lo&&(i<n-1?!CTrapGt(center.l,row.l):CTrapLt(center.l,row.l));
         }
         if(hi) ph=center.h; if(lo) pl=center.l;
      }
      int up=Advance(bull,before_bull,1,pl,b,n),down=Advance(bear,before_bear,-1,ph,b,n);
      s.buy=up==1; s.sell=down==-1; retest_buy=down==2; retest_sell=up==-2;
      if(s.buy||s.sell) s.entry=b.c;
   }
};
#endif
