#ifndef WAVE3_ENGINE_MQH
#define WAVE3_ENGINE_MQH
#include "Pivot.mqh"
#include "Structure.mqh"
#include "Filters.mqh"
#include "Tags.mqh"
#include "Management.mqh"

class W3Engine
  {
public:
   W3Series series;
   W3Structure structure;
   W3Manager manager;
   W3Signal pending[],last_signal;
   long last_ms;
   bool healthy;
   W3Engine() { Reset(); }
   void Reset()
     { series.Reset(); structure.Reset(); manager.Reset(); ArrayResize(pending,0); ZeroMemory(last_signal); last_ms=0; healthy=true; }
   void Bars(const W3Quote &q,W3Journal &log,const bool warm=false)
     {
      int closed;
      while(series.Advance(q.t,closed))
        {
         W3Pivot events[]; bool ambiguous=false; int count=W3Confirm(series,closed,events,ambiguous);
         for(int i=0;i<count;i++)
           {
            if(!structure.Accept(events[i])) continue;
            if(!warm) manager.Trail(events[i],q,log);
            W3Signal s; structure.Snapshot(events[i],s); W3Filters(s,series.m5[closed]); W3Tags(s,series);
            if(!warm) { int n=ArraySize(pending); ArrayResize(pending,n+1); pending[n]=s; }
           }
        }
     }
   void Warm(const long through_ms,W3Journal &log)
     { W3Quote q; q.t=through_ms; q.bid=0; q.ask=0; Bars(q,log,true); ArrayResize(pending,0); last_ms=through_ms; }
   void Quote(const W3Quote &q,W3Journal &log,const bool m1_mode=false)
     {
      if(!OBSERVE_ONLY || WAVE3_OBSERVE_ONLY!=1 || !healthy || !W3ValidQuote(q)) return;
      if(last_ms>q.t){ healthy=false; W3Error("Engine","QUOTE_ORDER",(string)q.t); return; }
      Bars(q,log); manager.Reserve(q,log); manager.Quote(q,log,m1_mode);
      int count=ArraySize(pending);
      for(int i=1;i<count;i++)
        { W3Signal item=pending[i]; int j=i-1;
          while(j>=0 && StringCompare(pending[j].id,item.id)>0){ pending[j+1]=pending[j]; j--; } pending[j+1]=item; }
      for(int i=0;i<count;i++)
        {
         W3Signal s=pending[i]; double entry=s.side>0?q.ask:q.bid;
         double risk=s.side*(entry-s.sl); bool valid=s.anchor.valid && risk>MathMax(1e-9,.25*(q.ask-q.bid));
         bool canonical=s.family_a && s.v.ready && valid;
         string reason=W3Reject(s); if(reason=="" && !valid) reason="INVALID_RISK";
         long decision=(q.t/60000)*60000;
         if(reason=="" && (manager.p.active || manager.p.unresolved || decision<=manager.p.release_ms)) reason="ACTIVE_BASKET";
         bool selected=reason=="";
         log.Signal(s,q,decision,selected,selected?"PASS":reason,canonical); last_signal=s;
         if(selected) { manager.Enter(s,q,log); manager.Quote(q,log,m1_mode); }
        }
      ArrayResize(pending,0); last_ms=q.t; healthy=healthy && log.healthy;
     }
  };
#endif
