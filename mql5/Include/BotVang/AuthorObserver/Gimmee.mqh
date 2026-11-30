// Closed-candle equations from Classic Bar Setups, LuxAlgo, CC BY-NC-SA4.0.
#ifndef BOTVANG_AUTHOR_OBSERVER_GIMMEE
#define BOTVANG_AUTHOR_OBSERVER_GIMMEE
#include <BotVang/AuthorObserver/Contract.mqh>

class RGimmee
{
private:
   RWindow m_bars;
   RAtr14 m_atr;
   double m_closes[20],m_total,m_sums[3],m_smooth[3],m_dx_sum,m_adx;
   int m_dm_count,m_dx_count;
public:
   void Reset(void)
   {
      m_bars.Reset(); m_atr.Reset(); m_total=0;
      ArrayInitialize(m_closes,0); ArrayInitialize(m_sums,0); ArrayInitialize(m_smooth,0);
      m_dm_count=m_dx_count=0; m_dx_sum=0; m_adx=EMPTY_VALUE;
   }
   void Step(const RBar &b,const double tick,RSample &s)
   {
      RClear(s); int n=m_bars.Size(); s.seq=n; s.known=b.known; s.atr=m_atr.Step(b);
      RBar prev; bool has=m_bars.At(n-1,prev);
      m_total+=b.c;
      if(n>=20) m_total-=m_closes[n%20];
      m_closes[n%20]=b.c;
      if(n>=19)
      {
         double mean=m_total/20.0, squares=0;
         for(int j=0;j<20;j++) { double d=m_closes[(n-j)%20]-mean; squares+=d*d; }
         s.basis=RP(mean); s.deviation=2.0*RP(MathSqrt(squares/20.0));
      }
      if(has)
      {
         double up=b.h-prev.h, down=prev.l-b.l;
         double values[3]; values[0]=MathMax(b.h-b.l,MathMax(MathAbs(b.h-prev.c),MathAbs(b.l-prev.c)));
         values[1]=(up>down&&up>0)?up:0; values[2]=(down>up&&down>0)?down:0;
         m_dm_count++;
         for(int j=0;j<3;j++)
         {
            if(m_dm_count<=14) { m_sums[j]+=values[j]; if(m_dm_count==14) m_smooth[j]=m_sums[j]/14.0; }
            else m_smooth[j]=values[j]/14.0+(1.0-1.0/14.0)*m_smooth[j];
         }
         if(m_dm_count>=14)
         {
            double plus=m_smooth[0]==0?0:100.0*m_smooth[1]/m_smooth[0];
            double minus=m_smooth[0]==0?0:100.0*m_smooth[2]/m_smooth[0];
            double dx=plus+minus==0?0:100.0*MathAbs(plus-minus)/(plus+minus);
            m_dx_count++;
            if(m_dx_count<=14) { m_dx_sum+=dx; if(m_dx_count==14) m_adx=m_dx_sum/14.0; }
            else m_adx=dx/14.0+(1.0-1.0/14.0)*m_adx;
         }
      }
      s.adx=RP(m_adx);
      if(has && RLt(s.adx,20) && RValid(s.basis))
      {
         s.buy=(RLe(b.l,s.basis-s.deviation)&&RLt(b.l,prev.l)&&RGt(b.c,b.o));
         s.sell=(RGe(b.h,s.basis+s.deviation)&&RGt(b.h,prev.h)&&RLt(b.c,b.o));
         if(s.buy||s.sell)
         {
            s.direction=s.buy?1:-1;
            s.entry=s.buy?b.h+tick:b.l-tick; s.stop=s.buy?b.l-tick:b.h+tick;
         }
      }
      m_bars.Push(b);
   }
};
#endif
