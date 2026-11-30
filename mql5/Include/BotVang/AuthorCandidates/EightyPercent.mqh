// 80% Rule, LuxAlgo CC BY-NC-SA4.0; full UTC day,25rows/70%/Volume/60minutes.
#ifndef BOTVANG_CANDIDATE_EIGHTY
#define BOTVANG_CANDIDATE_EIGHTY
#include <BotVang/AuthorObserver/Contract.mqh>

class CEightyPercent
{
private:
   RBar m_session[];
   long m_day;
   int m_count,m_owner;
   RAtr14 m_atr;
   void Profile(void)
   {
      prior_high=prior_poc=prior_low=EMPTY_VALUE; int size=ArraySize(m_session); if(size==0) return;
      double high=m_session[0].h,low=m_session[0].l;
      for(int i=1;i<size;i++) { high=MathMax(high,m_session[i].h); low=MathMin(low,m_session[i].l); }
      if(!RGt(high,low)) return; double step=(high-low)/25.0; double weights[25]; ArrayInitialize(weights,0);
      for(int i=0;i<size;i++)
      {
         RBar b=m_session[i]; int lo=(int)MathMax(0,MathMin(24,MathFloor((b.l-low)/step)));
         int hi=(int)MathMax(0,MathMin(24,MathFloor((b.h-low)/step)));
         for(int j=lo;j<=hi;j++)
         {
            double top=low+(j+1)*step,bottom=low+j*step;
            double overlap=MathMin(b.h,top)-MathMax(b.l,bottom);
            double add=RP(RGt(b.h,b.l)?b.volume*MathMax(overlap,0)/(b.h-b.l):b.volume);
            weights[j]=RP(weights[j]+add);
         }
      }
      double total=0; for(int j=0;j<25;j++) total+=weights[j]; total=RP(total); if(!RGt(total,0)) return;
      int poc=0; double weight=weights[0];
      for(int j=1;j<25;j++)
         if(RGt(weights[j],weight)||(MathAbs(weights[j]-weight)<1e-10&&MathAbs(j-12)<MathAbs(poc-12))) { poc=j; weight=RP(weights[j]); }
      double target=total*.7,accum=weight; int up=poc+1,down=poc-1;
      while(accum<target&&(up<25||down>=0))
      {
         double above=(up<25?weights[up]:0)+(up+1<25?weights[up+1]:0);
         double below=(down>=0?weights[down]:0)+(down-1>=0?weights[down-1]:0);
         if(up>=25||(down>=0&&RGt(below,above))) { accum=RP(accum+below); down-=2; }
         else { accum=RP(accum+above); up+=2; }
      }
      int hi=(int)MathMin(up-1,24),lo=(int)MathMax(down+1,0);
      prior_high=RP(low+(hi+1)*step); prior_low=RP(low+lo*step); prior_poc=RP(low+(poc+.5)*step);
   }
public:
   double prior_high,prior_low,prior_poc,acceptance,session_high,session_low,session_volume;
   int state,direction,days,opened_above,opened_below,reentry,poc_touch,rotation,rejection,stop_out;
   bool day_change,new_session,poc_reached,has_area,trigger_now;
   void Reset(void)
   {
      m_atr.Reset(); ArrayResize(m_session,0); m_day=-1; m_count=0; m_owner=-1;
      state=direction=days=opened_above=opened_below=reentry=poc_touch=rotation=rejection=stop_out=0;
      prior_high=prior_low=prior_poc=session_high=session_low=EMPTY_VALUE; acceptance=session_volume=0;
      day_change=new_session=poc_reached=has_area=trigger_now=false;
   }
   int SessionCount(void) const { return ArraySize(m_session); }
   void Step(const RBar &b,const int minutes,RSample &s)
   {
      RClear(s); s.seq=m_count++; s.known=b.known; s.atr=m_atr.Step(b);
      opened_above=opened_below=reentry=poc_touch=rotation=rejection=stop_out=0; trigger_now=false;
      long day=b.opened/86400000; day_change=m_day>=0&&day!=m_day; new_session=m_day<0||day_change;
      if(day_change) days++;
      if(new_session)
      {
         Profile(); ArrayResize(m_session,0); state=direction=0; acceptance=0; poc_reached=false; m_owner=-1;
         session_high=session_low=EMPTY_VALUE; session_volume=0;
         if(RValid(prior_high)&&RValid(prior_low)&&RValid(prior_poc))
         {
            if(RGt(b.o,prior_high)) { state=1; direction=-1; opened_above=1; }
            else if(RLt(b.o,prior_low)) { state=1; direction=1; opened_below=1; }
         }
      }
      int size=ArraySize(m_session); ArrayResize(m_session,size+1); m_session[size]=b;
      session_high=RValid(session_high)?MathMax(session_high,b.h):b.h; session_low=RValid(session_low)?MathMin(session_low,b.l):b.l;
      session_volume=RP(session_volume+b.volume);
      has_area=RValid(prior_high)&&RValid(prior_low)&&RValid(prior_poc);
      if(has_area)
      {
         bool inside=RLe(b.c,prior_high)&&RGe(b.c,prior_low);
         if(state==1&&inside) { state=2; acceptance=minutes; reentry=1; trigger_now=RGe(acceptance,60); }
         else if(state==2)
         {
            if(inside) { acceptance=RP(acceptance+minutes); trigger_now=RGe(acceptance,60); }
            else if((direction==-1&&RGt(b.c,prior_high))||(direction==1&&RLt(b.c,prior_low))) { state=1; acceptance=0; rejection=1; }
            else state=4;
         }
         else if(state==3)
         {
            bool target=direction==1?RGe(b.h,prior_high):RLe(b.l,prior_low);
            bool touch=direction==1?RGe(b.h,prior_poc):RLe(b.l,prior_poc);
            if(touch&&!poc_reached) { poc_reached=true; poc_touch=1; }
            if(target) { state=4; rotation=1; }
            else if((direction==1&&RLt(b.c,prior_low))||(direction==-1&&RGt(b.c,prior_high)))
            { state=4; stop_out=1; s.false_break=1; s.warning_owner=m_owner; }
         }
      }
      if(trigger_now)
      { state=3; s.buy=direction==1; s.sell=direction==-1; s.entry=b.c; s.target=direction==1?prior_high:prior_low; m_owner=s.seq; }
      s.state=state; s.direction=direction; m_day=day;
   }
};
#endif
