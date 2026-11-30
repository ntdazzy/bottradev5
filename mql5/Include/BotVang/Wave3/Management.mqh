#ifndef WAVE3_MANAGEMENT_MQH
#define WAVE3_MANAGEMENT_MQH
#include "Journal.mqh"
class W3Manager
  {
public:
   W3Basket p;
   bool half_exit;
   W3Manager() { half_exit=false; W3EmptyBasket(p); }
   void Reset() { W3EmptyBasket(p); }
   void Observe(const double low,const double high)
     { double a=p.side*(low-p.entry)/p.risk,b=p.side*(high-p.entry)/p.risk;
       p.mfe=MathMax(p.mfe,MathMax(a,b)); p.mae=MathMax(p.mae,MathMax(-a,-b)); }
   void Enter(const W3Signal &s,const W3Quote &q,W3Journal &log)
     {
      W3EmptyBasket(p); p.signal_id=s.id; p.side=s.side; p.entry_ms=q.t;
      p.entry=s.side>0?q.ask:q.bid; p.initial_stop=s.sl; p.stop=s.sl; p.risk=p.side*(p.entry-p.initial_stop);
      p.deadline_ms=q.t+86400000; p.remaining=1.0; p.active=true; p.status="ACTIVE"; p.last_quote_ms=q.t;
      log.Event(p,"ENTRY",q.t,p.entry,q);
     }
   void Trail(const W3Pivot &pivot,const W3Quote &q,W3Journal &log)
     {
      if(!p.active || q.t>=p.deadline_ms || p.hit2_ms<0 || pivot.known*1000<=p.hit2_ms) return;
      if(pivot.kind!=(p.side>0?-1:1)) return;
      if(pivot.formed*1000<=p.entry_ms) { p.rejected_pre_entry++; return; }
      double stop=pivot.price-p.side*pivot.buffer;
      if(p.side*(stop-p.stop)>0)
        { p.stop=stop; p.trail_updates++; log.Event(p,"RUNNER_STOP",q.t,stop,q,W3PivotId(pivot)); }
     }
   void Hit1(const long ms,const W3Quote &q,W3Journal &log)
     { if(p.hit1_ms<0){ p.hit1_ms=ms; log.Event(p,"HIT1",ms,p.entry+p.side*p.risk,q); } }
   void Partial(const long ms,const W3Quote &q,W3Journal &log)
     { p.realized=half_exit?1.0:1.4; p.remaining=half_exit?.5:.3; p.hit2_ms=ms;
       log.Event(p,"TP2",ms,p.entry+p.side*2*p.risk,q); log.Event(p,"RUNNER_ACTIVE",ms,p.entry+p.side*2*p.risk,q); }
   void Close(const long ms,const double price,const string reason,const W3Quote &q,W3Journal &log)
     { p.r=p.realized+p.remaining*(p.side*(price-p.entry)/p.risk); p.r_valid=true;
       p.status=reason; p.exit_ms=ms; p.release_ms=ms; p.active=false;
       log.Event(p,"EXIT",ms,price,q); log.Basket(p); }
   void Quote(const W3Quote &q,W3Journal &log,const bool m1_mode=false)
     {
      if(!p.active) return;
      double price=p.side>0?q.bid:q.ask; bool expired=q.t>=p.deadline_ms;
      bool gap=(q.t-p.last_quote_ms>60000) || (expired && q.t-p.deadline_ms>60000);
      if(m1_mode) gap=gap || (expired && q.t>p.deadline_ms) || p.side*(price-p.stop)<-1e-10;
      p.last_quote_ms=q.t; Observe(price,price);
      if(p.side*(price-p.stop)<=0)
        { bool crossed=p.side*(price-p.stop)<-1e-10;
          Close(q.t,price,crossed && gap?"GAP_STOP":p.hit2_ms>=0?"RUNNER_EXIT":"STOP",q,log); return; }
      if(p.side*(price-(p.entry+p.side*p.risk))>=0) Hit1(q.t,q,log);
      if(p.hit2_ms<0 && p.side*(price-(p.entry+p.side*2*p.risk))>=0) Partial(q.t,q,log);
      if(expired) Close(q.t,price,gap?"TIMEOUT_GAP":"TIMEOUT",q,log);
     }
   void Unknown(const long ms,const string reason,const W3Quote &q,W3Journal &log)
     { if(!p.active) return; p.status=reason; p.r_valid=false; p.r=EMPTY_VALUE; p.exit_ms=ms;
       p.active=false; p.unresolved=true; p.release_ms=LONG_MAX;
       log.Event(p,reason,ms,EMPTY_VALUE,q); }
   void Reserve(const W3Quote &q,W3Journal &log)
     {
      long minute=(q.t/60000)*60000,needed=((p.deadline_ms+999)/1000)*1000;
      if(p.unresolved && minute>=needed)
        { p.release_ms=minute+59999; p.unresolved=false; log.Basket(p); }
     }
   void FinishM1(const W3Bar &bar,W3Journal &log)
     {
      if(!p.active) return;
      double low=bar.l+(p.side<0?bar.spread:0),high=bar.h+(p.side<0?bar.spread:0);
      double favored=p.side>0?high:low,adverse=p.side>0?low:high;
      bool stop=p.side*(adverse-p.stop)<=0,tp2=p.hit2_ms<0 && p.side*(favored-(p.entry+p.side*2*p.risk))>=0;
      long ms=bar.t*1000+59999; W3Quote q; q.t=ms; q.bid=bar.c; q.ask=bar.c+bar.spread;
      Observe(low,high);
      if(stop && tp2) { Unknown(ms,"AMBIGUOUS",q,log); return; }
      if(stop) { Close(ms,p.stop,p.hit2_ms>=0?"RUNNER_EXIT":"STOP",q,log); return; }
      if(p.side*(favored-(p.entry+p.side*p.risk))>=0) Hit1(ms,q,log);
      if(tp2) Partial(ms,q,log);
     }
  };
#endif
