// Unchanged default1-2-3 equations, LuxAlgo, CC BY-NC-SA4.0. Data only.
#ifndef BOTVANG_CANDIDATE_REVERSAL123
#define BOTVANG_CANDIDATE_REVERSAL123
#include <BotVang/AuthorObserver/Contract.mqh>

void CPivot5(const RWindow &bars,const int n,double &ph,double &pl)
{
   ph=pl=EMPTY_VALUE; if(n<10) return;
   RBar center,other; if(!bars.At(n-5,center)) return; bool hi=true,lo=true;
   for(int i=n-10;i<=n;i++)
   {
      if(i==n-5) continue; bars.At(i,other);
      hi=hi&&(i<n-5?center.h>=other.h:center.h>other.h);
      lo=lo&&(i<n-5?center.l<=other.l:center.l<other.l);
   }
   if(hi) ph=center.h; if(lo) pl=center.l;
}
class CReversal123
{
private:
   RWindow m_bars;
   RAtr14 m_atr;
   void Drop(void) { live=false; stage=side=0; p1=p2=p3=EMPTY_VALUE; b1=b2=b3=-1; }
   void Point1(const int at,const double price) { p1=price; b1=at; }
   void Point2(const int at,const double price) { p2=price; b2=at; }
   void Point3(const int at,const double price) { p3=price; b3=at; }
public:
   int trend,stage,side,b1,b2,b3,formed_buy,formed_sell,invalid_buy,invalid_sell,stop_bar;
   double extreme,last_high,last_low,p1,p2,p3,ph,pl,trigger;
   bool live;
   void Reset(void)
   {
      m_bars.Reset(); m_atr.Reset(); trend=formed_buy=formed_sell=invalid_buy=invalid_sell=0;
      extreme=last_high=last_low=ph=pl=trigger=EMPTY_VALUE; stop_bar=-1; Drop();
   }
   void Step(const RBar &bar,RSample &s)
   {
      RClear(s); int n=m_bars.Size(); s.seq=n; s.known=bar.known; s.atr=m_atr.Step(bar);
      m_bars.Push(bar); CPivot5(m_bars,n,ph,pl);
      formed_buy=formed_sell=invalid_buy=invalid_sell=0; trigger=EMPTY_VALUE; stop_bar=-1;
      if(trend==1) extreme=MathMax(RValid(extreme)?extreme:bar.h,bar.h);
      else if(trend==-1) extreme=MathMin(RValid(extreme)?extreme:bar.l,bar.l);
      if(trend==0)
      {
         if(RValid(ph)) last_high=ph; if(RValid(pl)) last_low=pl;
         if(RValid(last_high)&&bar.c>last_high) { trend=1; extreme=bar.h; }
         else if(RValid(last_low)&&bar.c<last_low) { trend=-1; extreme=bar.l; }
      }
      int setup=-trend,at=n-5;
      if(setup!=0)
      {
         double ep=setup==1?pl:ph,cp=setup==1?ph:pl;
         if(RValid(ep))
         {
            extreme=setup==1?MathMin(extreme,ep):MathMax(extreme,ep);
            bool is_extreme=setup*(extreme-ep)>=0;
            if(!live) { if(is_extreme) { live=true; stage=1; side=setup; Point1(at,ep); } }
            else if(stage==1) { if(is_extreme) Point1(at,ep); }
            else if(stage==2)
            {
               if(setup*(ep-p1)>0)
               { Point3(at,ep); stage=3; formed_buy=setup==1; formed_sell=setup==-1; }
               else { p2=p3=EMPTY_VALUE; b2=b3=-1; stage=1; Point1(at,ep); }
            }
            else if(stage==3&&setup*(ep-p1)>0&&setup*(p3-ep)>0) Point3(at,ep);
         }
         if(RValid(cp)&&live)
         {
            if(stage==1) { if(at>b1) { Point2(at,cp); stage=2; } }
            else if(stage==2&&setup*(cp-p2)>0) Point2(at,cp);
         }
         if(live&&stage>=2)
         {
            double breach=setup==1?bar.l:bar.h;
            if(setup*(p1-breach)>0)
            { if(stage==3) { invalid_buy=setup==1; invalid_sell=setup==-1; } Drop(); }
            else if(stage==3&&setup*(bar.c-p2)>0)
            {
               s.buy=setup==1; s.sell=setup==-1; s.entry=bar.c; s.stop=p1; stop_bar=b1; trigger=p2;
               Drop(); trend=setup; extreme=setup==1?bar.h:bar.l;
            }
         }
      }
      s.direction=trend; s.state=stage;
   }
};
#endif
