// Default Channel Continuation equations, LuxAlgo, CC BY-NC-SA4.0.
#ifndef BOTVANG_AUTHOR_OBSERVER_CHANNEL
#define BOTVANG_AUTHOR_OBSERVER_CHANNEL
#include <BotVang/AuthorObserver/Contract.mqh>

class RChannel
{
private:
   RWindow m_bars;
   RAtr14 m_atr;
   int m_hx[8],m_lx[8],m_nh,m_nl,m_state,m_start,m_dir,m_break;
   double m_hy[8],m_ly[8],m_us,m_ub,m_ls,m_lb,m_imp,m_height,m_width,m_min,m_max,m_start_close,m_target;
   void PushPivot(int &xs[],double &ys[],int &count,const int at,const double price)
   {
      if(count==8) { for(int k=1;k<8;k++) { xs[k-1]=xs[k]; ys[k-1]=ys[k]; } count--; }
      xs[count]=at; ys[count]=price; count++;
   }
   void Fit(const int &xs[],const double &ys[],const int count,const int use,const int start,double &slope,double &base)
   {
      double sx=0,sy=0,sxy=0,sxx=0;
      for(int k=count-use;k<count;k++)
      {
         double x=xs[k]-start,y=ys[k]; sx=RP(sx+x); sy=RP(sy+y); sxy=RP(sxy+x*y); sxx=RP(sxx+x*x);
      }
      double den=use*sxx-sx*sx; slope=den==0?0:(use*sxy-sx*sy)/den; base=(sy-slope*sx)/use;
   }
public:
   void Reset(void)
   {
      m_bars.Reset(); m_atr.Reset(); m_nh=m_nl=m_state=0; m_start=m_break=-1; m_dir=0;
      m_us=m_ub=m_ls=m_lb=m_imp=m_height=m_width=m_min=m_max=m_start_close=m_target=EMPTY_VALUE;
   }
   void Step(const RBar &b,RSample &s)
   {
      RClear(s); int n=m_bars.Size(); s.seq=n; s.known=b.known; s.atr=m_atr.Step(b); m_bars.Push(b);
      bool pivot=false;
      if(n>=10)
      {
         RBar center,other; m_bars.At(n-5,center); bool high=true,low=true;
         for(int j=n-10;j<=n;j++)
         {
            if(j==n-5) continue;
            m_bars.At(j,other);
            if(j<n-5) { high=high&&center.h>=other.h; low=low&&center.l<=other.l; }
            else { high=high&&center.h>other.h; low=low&&center.l<other.l; }
         }
         if(high) { PushPivot(m_hx,m_hy,m_nh,n-5,center.h); pivot=true; }
         if(low) { PushPivot(m_lx,m_ly,m_nl,n-5,center.l); pivot=true; }
      }
      bool expire=false,resolve=false;
      if(m_state==1)
      {
         int span=n-m_start; double up=m_ub+m_us*span,lo=m_lb+m_ls*span;
         m_min=RP(MathMin(m_min,b.c)); m_max=RP(MathMax(m_max,b.c));
         double retr=m_dir==1?(m_start_close-m_min)/m_imp:(m_max-m_start_close)/(-m_imp);
         bool bull=b.c>up+0.05*m_width,bear=b.c<lo-0.05*m_width;
         if(span>80||span>50||retr>0.8) expire=true;
         else if(m_dir==1?bull:bear)
         {
            m_state=2; m_break=n; m_target=(m_dir==1?up:lo)+m_dir*m_height;
            s.buy=m_dir==1; s.sell=m_dir==-1; s.entry=b.c; s.target=m_target;
         }
         else if(m_dir==1?bear:bull) resolve=true;
      }
      if(m_state==2)
      {
         double bound=m_dir==1?m_ub+m_us*(n-m_start):m_lb+m_ls*(n-m_start);
         if(m_dir==1?b.c<bound:b.c>bound) { s.false_break=1; s.warning_owner=m_break; resolve=true; m_target=EMPTY_VALUE; }
         else if(n-m_break>=8) resolve=true;
      }
      if(expire) m_state=0;
      if(resolve) { m_nh=m_nl=0; m_state=0; }
      if(m_state==0&&pivot&&RValid(s.atr)&&s.atr>0&&m_nh>=2&&m_nl>=2)
      {
         double best=-1,bus=0,bub=0,bls=0,blb=0,bimp=0,bw=0,bmin=0,bmax=0,bclose=0;
         int bstart=-1,bdir=0;
         for(int hn=2;hn<=MathMin(4,m_nh);hn++) for(int ln=2;ln<=MathMin(4,m_nl);ln++)
         {
            int firsth=m_hx[m_nh-hn],firstl=m_lx[m_nl-ln],start=MathMin(firsth,firstl),span=n-start;
            if(span<15||span>80||span>50||MathMax(firsth,firstl)>=MathMin(m_hx[m_nh-1],m_lx[m_nl-1])) continue;
            RBar first,impstart; if(!m_bars.At(start,first)||!m_bars.At(start-20,impstart)) continue;
            double imp=first.c-impstart.c; if(MathAbs(imp)<3*s.atr) continue; int dir=imp>0?1:-1;
            double us,ub,ls,lb; Fit(m_hx,m_hy,m_nh,hn,start,us,ub); Fit(m_lx,m_ly,m_nl,ln,start,ls,lb);
            double ws=ub-lb,we=ub+us*span-(lb+ls*span),avg=(ws+we)/2.0,slope=(us+ls)/2.0;
            if(ws<=0||we<=0||avg<0.25*s.atr||MathAbs(us-ls)*span>0.25*avg||MathAbs(slope)*span<s.atr||slope*dir>=0) continue;
            double tol=0.15*avg; bool ok=true;
            for(int k=m_nh-hn;k<m_nh;k++) if(MathAbs(m_hy[k]-(ub+us*(m_hx[k]-start)))>tol) ok=false;
            for(int k=m_nl-ln;k<m_nl;k++) if(MathAbs(m_ly[k]-(lb+ls*(m_lx[k]-start)))>tol) ok=false;
            if(!ok) continue;
            double mn=b.c,mx=b.c;
            for(int index=n;index>=start;index--)
            {
               RBar current; m_bars.At(index,current);
               if(current.c>ub+us*(index-start)+tol||current.c<lb+ls*(index-start)-tol) { ok=false; break; }
               mn=RP(MathMin(mn,current.c)); mx=RP(MathMax(mx,current.c));
            }
            if(!ok) continue;
            double retr=dir==1?(first.c-mn)/imp:(mx-first.c)/(-imp);
            if(retr>0.8) continue;
            double score=(hn+ln)*10000+span;
            if(score>best) { best=score; bus=us; bub=ub; bls=ls; blb=lb; bstart=start; bdir=dir; bimp=imp; bw=avg; bmin=mn; bmax=mx; bclose=first.c; }
         }
         if(best>0)
         {
            m_state=1; m_start=bstart; m_dir=bdir; m_us=RP(bus); m_ub=RP(bub); m_ls=RP(bls); m_lb=RP(blb);
            m_imp=RP(bimp); m_height=RP(MathAbs(bimp)); m_width=RP(bw); m_min=RP(bmin); m_max=RP(bmax); m_start_close=RP(bclose);
         }
      }
      s.state=m_state; s.direction=m_dir;
   }
};
#endif
