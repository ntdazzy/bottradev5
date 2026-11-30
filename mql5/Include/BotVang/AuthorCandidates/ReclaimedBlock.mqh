// Reclaimed Order Block, LuxAlgo CC BY-NC-SA4.0. Unchanged defaults, data only.
#ifndef BOTVANG_CANDIDATE_RECLAIMED_BLOCK
#define BOTVANG_CANDIDATE_RECLAIMED_BLOCK
#include <BotVang/AuthorCandidates/InstitutionalTrap.mqh>

struct CBlock
{
   double top,bottom;
   int origin,state,tests,viol_count,start,exited;
   bool violated,in_test,wick;
};
class CReclaimedBlock
{
private:
   RWindow m_bars;
   RAtr14 m_atr;
   bool GE(const double a,const double b) { return RValid(a)&&RValid(b)&&COperand9(a)>=COperand9(b); }
   bool LE(const double a,const double b) { return RValid(a)&&RValid(b)&&COperand9(a)<=COperand9(b); }
   void Pivot(const int n)
   {
      ph=pl=EMPTY_VALUE; if(n<20) return;
      RBar center,row; m_bars.At(n-10,center); bool high=true,low=true;
      for(int i=n-20;i<=n;i++)
      {
         if(i==n-10) continue; m_bars.At(i,row);
         high=high&&(i<n-10?GE(center.h,row.h):CTrapGt(center.h,row.h));
         low=low&&(i<n-10?LE(center.l,row.l):CTrapLt(center.l,row.l));
      }
      if(high) ph=center.h; if(low) pl=center.l;
   }
   void Form(CBlock &zones[],int &count,const int side,const RBar &b,const double atr,const int n)
   {
      int opposing=-1;
      for(int age=1;age<=20&&age<=n;age++)
      {
         RBar old; m_bars.At(n-age,old);
         if(side==1?CTrapLt(old.c,old.o):CTrapGt(old.c,old.o)) { opposing=n-age; break; }
      }
      if(opposing<0||!RValid(atr)) return;
      RBar prior; m_bars.At(opposing,prior); double body=side*(b.c-b.o);
      if(!CTrapGt(body,0)||!GE(body,1.5*atr)||!(side==1?CTrapGt(b.c,prior.h):CTrapLt(b.c,prior.l))) return;
      for(int i=0;i<count;i++) if(zones[i].origin==opposing) return;
      CBlock fresh; ZeroMemory(fresh); fresh.top=prior.h; fresh.bottom=prior.l; fresh.origin=opposing; fresh.exited=n;
      zones[count++]=fresh;
   }
   void Process(CBlock &zones[],int &count,const int side,const RBar &b,const double atr,const int n,int &reclaim,int &candidate,int &retired)
   {
      reclaim=candidate=retired=0; int kept=0;
      for(int i=0;i<count;i++)
      {
         CBlock z=zones[i]; bool accepted=side==1?CTrapLt(b.c,z.bottom):CTrapGt(b.c,z.top);
         if(accepted) { z.viol_count++; z.violated=true; if(z.viol_count>=2) { z.state=2; retired=1; } }
         else z.viol_count=0;
         if(z.state!=2)
         {
            bool touching=side==1?LE(b.l,z.top):GE(b.h,z.bottom);
            if(!z.in_test&&touching&&n-z.exited>=3) { z.in_test=true; z.start=n; z.wick=false; z.violated=accepted; }
            if(z.in_test)
            {
               double range=b.h-b.l;
               bool wick=CTrapGt(range,0)&&(side==1?(LE(b.l,z.top)&&GE(MathMin(b.o,b.c)-b.l,.5*range)):
                  (GE(b.h,z.bottom)&&GE(b.h-MathMax(b.o,b.c),.5*range)));
               z.wick=z.wick||wick;
               bool defended=side==1?CTrapGt(b.c,z.top):CTrapLt(b.c,z.bottom);
               if(defended)
               {
                  bool first=z.tests==0,was_violated=z.violated;
                  bool displacement=RValid(atr)&&CTrapGt(side*(b.c-b.o),0)&&GE(side*(b.c-b.o),1.5*atr);
                  bool allowed=n-z.start<=10&&(z.wick||displacement)&&(side==1?bias>=0:bias<=0)&&(was_violated||!first);
                  z.tests++; z.in_test=false; z.exited=n; z.violated=false; z.state=1;
                  if(allowed) reclaim=1; else if(first) candidate=1;
                  if(z.tests>=3) { z.state=2; retired=1; }
               }
            }
         }
         if(z.state!=2) zones[kept++]=z;
      }
      count=kept;
      if(count>5) { for(int i=1;i<count;i++) zones[i-1]=zones[i]; count--; }
   }
public:
   CBlock bulls[6],bears[6];
   int bull_count,bear_count,bias,candidate_buy,candidate_sell,retired_buy,retired_sell;
   double last_high,last_low,ph,pl;
   void Reset(void)
   {
      m_bars.Reset(); m_atr.Reset(); bull_count=bear_count=bias=candidate_buy=candidate_sell=retired_buy=retired_sell=0;
      last_high=last_low=ph=pl=EMPTY_VALUE;
   }
   void Step(const RBar &b,RSample &s)
   {
      RClear(s); int n=m_bars.Size(); s.seq=n; s.known=b.known; s.atr=m_atr.Step(b); m_bars.Push(b); Pivot(n);
      if(RValid(ph)) last_high=ph; if(RValid(pl)) last_low=pl;
      if(CTrapGt(b.c,last_high)) bias=1; if(CTrapLt(b.c,last_low)) bias=-1;
      Form(bulls,bull_count,1,b,s.atr,n); Form(bears,bear_count,-1,b,s.atr,n);
      Process(bulls,bull_count,1,b,s.atr,n,s.buy,candidate_buy,retired_buy);
      Process(bears,bear_count,-1,b,s.atr,n,s.sell,candidate_sell,retired_sell);
      if(s.buy||s.sell) s.entry=b.c;
   }
};
#endif
