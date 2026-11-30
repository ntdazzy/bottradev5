#ifndef WAVE3_DEMO_CENT10_RECONCILE_MQH
#define WAVE3_DEMO_CENT10_RECONCILE_MQH
#include "Risk.mqh"

enum W3ReconcileStatus { REC_OK=0, REC_WAIT=1, REC_BLOCK=2, REC_FILL=3, REC_PARTIAL=4, REC_CLOSED=5, REC_PROTECTION=6 };
W3ReconcileStatus W3Reconcile(W3DemoState &s,const W3DemoPosition &p,const W3DemoSpec &spec,string &reason)
  {
   reason="PASS";double eps=spec.volume_step*.1;
   if(p.foreign_deal || p.owned_positions>1 || p.xau_positions>1){reason="FOREIGN_OR_MULTIPLE_POSITIONS";return REC_BLOCK;}
   if(p.xau_orders>0){reason="PENDING_ORDER_RECONCILIATION";return s.pending!=ACT_NONE?REC_WAIT:REC_BLOCK;}
   if(!p.history_ok){reason="HISTORY_NOT_SYNCHRONIZED";return s.pending!=ACT_NONE?REC_WAIT:REC_BLOCK;}
   if(s.pending==ACT_ENTRY && p.entry_volume>0 && p.identifier>0)
     {
      bool bound=(s.action_order>0 && p.entry_order==s.action_order) || (s.token!="" && StringFind(p.comment,s.token)==0);
      if(!bound || p.side!=s.side || p.entry_volume>s.pending_volume+eps){reason="ENTRY_IDENTITY_MISMATCH";return REC_BLOCK;}
      s.position_id=p.identifier;s.position_ticket=p.ticket;s.entry_order=p.entry_order;s.last_deal=p.last_deal;
      s.entry=p.entry;s.fill_ms=p.fill_ms;s.deadline_ms=p.fill_ms+86400000;s.initial_volume=p.entry_volume;
      s.fill_complete_ms=MathMax(p.fill_ms,p.last_entry_ms);
      s.risk_price=s.side*(s.entry-s.initial_sl);s.broker_sl=p.sl;s.desired_sl=s.initial_sl;s.active=true;s.status="OPEN";
      s.pending=ACT_NONE;s.action_order=0;s.blocked=false;s.blocked_reason="";
      double partial,runner;
      if(s.risk_price<=0){s.status="CRITICAL_PROTECTION";reason="INVALID_FILLED_RISK_OR_H50";return REC_PROTECTION;}
      if(s.whole)
        {
         // A WHOLE intent is one broker step; anything else is closed protectively.
         if(MathAbs(s.initial_volume-spec.volume_step)>eps || !W3ValidVolume(s.initial_volume,spec))
           {s.status="CRITICAL_PROTECTION";reason="INVALID_FILLED_WHOLE";return REC_PROTECTION;}
         s.runner_volume=0;return REC_FILL;
        }
      if(!W3H50Volumes(s.initial_volume,spec,partial,runner))
        {s.status="CRITICAL_PROTECTION";reason="INVALID_FILLED_RISK_OR_H50";return REC_PROTECTION;}
      s.runner_volume=runner;return REC_FILL;
     }
   if(!s.active)
     {
      if(p.exists || p.xau_positions>0 || p.xau_orders>0){reason="BROKER_POSITION_WITHOUT_LOCAL_STATE";return REC_BLOCK;}
      if(s.pending!=ACT_NONE){reason="UNCONFIRMED_INTENT";return REC_WAIT;}
      return REC_OK;
     }
   if(p.identifier!=s.position_id || p.side!=s.side || p.entry_order!=s.entry_order){reason="POSITION_IDENTITY_MISMATCH";return REC_BLOCK;}
   if(MathAbs(p.entry_volume-s.initial_volume)>eps || MathAbs(p.entry-s.entry)>spec.tick_size*.1 || p.fill_ms!=s.fill_ms)
     {reason="ENTRY_OR_VOLUME_CHANGED";return REC_BLOCK;}
   // A WHOLE fill that is not one step (INVALID_FILLED_WHOLE) is closed protectively. Its
   // CLOSING state (pending reason CRITICAL_UNPROTECTED) must still reconcile so the
   // broker close is recorded; only a normally managed WHOLE state must be one step.
   bool protective=s.status=="CRITICAL_PROTECTION" || (s.status=="CLOSING" && s.pending_reason=="CRITICAL_UNPROTECTED");
   if(s.whole && !protective && (MathAbs(s.initial_volume-spec.volume_step)>eps || s.runner_volume!=0 || s.partial_done))
     {reason="WHOLE_STATE_INVALID";return REC_BLOCK;}
   if(!p.exists)
     {
      if(MathAbs(p.exit_volume-s.initial_volume)>eps || p.last_exit_ms<=0){reason="POSITION_MISSING_WITHOUT_EXIT_DEALS";return REC_BLOCK;}
      if(p.last_exit_reason!=DEAL_REASON_SL && s.pending!=ACT_EXIT && s.status!="CLOSING")
        {reason="UNEXPECTED_BROKER_CLOSE";return REC_BLOCK;}
      s.active=false;s.pending=ACT_NONE;s.status="CLOSED";s.release_ms=p.last_exit_ms;s.last_deal=p.last_deal;s.position_ticket=0;
      return REC_CLOSED;
     }
   s.position_ticket=p.ticket;
   if(p.sl<=0){reason="CRITICAL_UNPROTECTED_POSITION";return REC_PROTECTION;}
   if(p.tp!=0){reason="UNEXPECTED_BROKER_TP";return REC_BLOCK;}
   if(s.pending==ACT_STOP)
     {
      if(MathAbs(p.sl-s.pending_sl)<=spec.tick_size*.1)
        {s.broker_sl=p.sl;s.pending=ACT_NONE;s.action_order=0;}
      else if(MathAbs(p.sl-s.broker_sl)>spec.tick_size*.1){reason="STOP_CHANGED_OUTSIDE_INTENT";return REC_BLOCK;}
      else {reason="STOP_CONFIRMATION_PENDING";return REC_WAIT;}
     }
   else if(MathAbs(p.sl-s.broker_sl)>spec.tick_size*.1){reason="BROKER_STOP_MISMATCH";return REC_BLOCK;}
   if(s.pending==ACT_EXIT)
     {
      if(p.volume<s.before_volume-eps && MathAbs(p.exit_volume-p.partial_volume-p.managed_exit_volume)<=eps)
        {s.pending=ACT_NONE;s.action_order=0;return REC_OK;} // retry only the broker-confirmed remainder
      reason="EXIT_CONFIRMATION_PENDING";return REC_WAIT;
     }
   if(s.status=="CLOSING")
     {
      if(MathAbs(p.exit_volume-p.partial_volume-p.managed_exit_volume)>eps){reason="UNEXPECTED_EXIT_DEAL";return REC_BLOCK;}
      return REC_OK;
     }
   double goal=s.initial_volume-s.runner_volume;
   if(!s.partial_done && p.exit_volume>eps)
     {
      if(s.hit2_ms<0 || MathAbs(p.exit_volume-p.partial_volume)>eps || p.exit_volume>goal+eps)
        {reason="UNEXPECTED_PARTIAL_CLOSE";return REC_BLOCK;}
      if(MathAbs(p.volume-s.runner_volume)<=eps)
        {
         s.partial_done=true;s.runner_ms=p.last_exit_ms;s.pending=ACT_NONE;s.action_order=0;s.status="RUNNER";
         s.last_deal=p.last_deal;return REC_PARTIAL;
        }
      if(s.pending==ACT_PARTIAL && p.volume<s.before_volume-eps)
        {s.pending=ACT_NONE;s.action_order=0;return REC_OK;} // confirmed smaller fill; retry only residual
     }
   if(s.partial_done && MathAbs(p.volume-s.runner_volume)>eps){reason="RUNNER_VOLUME_CHANGED";return REC_BLOCK;}
   if(s.pending==ACT_PARTIAL){reason="PARTIAL_CONFIRMATION_PENDING";return REC_WAIT;}
   return REC_OK;
  }
#endif
