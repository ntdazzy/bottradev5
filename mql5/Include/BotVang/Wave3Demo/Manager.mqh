#ifndef WAVE3_DEMO_MANAGER_MQH
#define WAVE3_DEMO_MANAGER_MQH
#include "Broker.mqh"
#include "Reconcile.mqh"

string W3DemoManagementIssue(const W3DemoState &s,const W3DemoSpec &spec)
  {
   if(!s.active || s.pending!=ACT_NONE) return "";
   if(!s.partial_done && s.hit2_ms>=0 && s.partial_attempts>=W3_DEMO_MAX_RETRIES) return "PARTIAL_RETRY_LIMIT";
   if(s.partial_done && s.side*(s.desired_sl-s.broker_sl)>spec.tick_size*.1 && s.stop_attempts>=W3_DEMO_MAX_RETRIES) return "STOP_RETRY_LIMIT";
   return "";
  }
double W3DemoRunnerStop(const W3DemoState &s,const W3Pivot &p,const W3Quote &q,const W3DemoSpec &spec)
  {
   if(!s.partial_done || s.blocked || q.t>=s.deadline_ms || p.kind!=(s.side>0?-1:1) ||
      p.formed*1000<=s.fill_ms || p.known*1000<=s.hit2_ms || p.known*1000>q.t) return s.desired_sl;
   double level=W3RoundStop(s.side,p.price-s.side*p.buffer,spec);
   return s.side*(level-s.desired_sl)>spec.tick_size*.1?level:s.desired_sl;
  }
void W3DemoPlanAction(const W3DemoState &s,const W3DemoPosition &p,const W3Quote &q,const W3DemoSpec &spec,const bool critical,W3DemoAction &a)
  {
   W3NoAction(a);if(!s.active || s.pending!=ACT_NONE) return;
   a.signal_id=s.signal_id;a.side=s.side;a.price=s.side>0?q.bid:q.ask;a.trigger_ms=q.t;
   if(critical || s.status=="CRITICAL_PROTECTION" || p.sl<=0){a.kind=ACT_EXIT;a.reason="CRITICAL_UNPROTECTED";}
   else if(s.status=="CLOSING"){a.kind=ACT_EXIT;a.reason=s.pending_reason;}
   else if(s.side*(a.price-s.desired_sl)<=0){a.kind=ACT_EXIT;a.reason=s.partial_done?"RUNNER_EXIT":"STOP";}
   else if(!s.partial_done && s.hit2_ms>=0 && s.partial_attempts<W3_DEMO_MAX_RETRIES && !s.blocked)
     {a.kind=ACT_PARTIAL;a.reason="H50";a.volume=NormalizeDouble(p.volume-s.runner_volume,8);}
   else if(q.t>=s.deadline_ms){a.kind=ACT_EXIT;a.reason="TIMEOUT";}
   else if(s.partial_done && s.side*(s.desired_sl-s.broker_sl)>spec.tick_size*.1 && s.stop_attempts<W3_DEMO_MAX_RETRIES && !s.blocked)
     {a.kind=ACT_STOP;a.reason=s.last_pivot_id;a.sl=s.desired_sl;}
   if(a.kind==ACT_EXIT) a.volume=p.volume;
  }

class W3DemoManager
  {
private:
   W3DemoBroker m_broker;
   W3Pivot m_pivots[];
   bool m_critical;
   string Id(const string suffix) { return state.signal_id+"|"+suffix; }
   bool Save() { return store.Save(state); }
    bool Note(const string id,const string event,const W3Quote &q,const string detail)
      {W3DemoAction a;W3NoAction(a);return journal.Event(id,event,state,a,q,EMPTY_VALUE,0,0,0,detail);}
   void Block(const string reason,const W3Quote &q)
     {
      if(state.blocked && state.blocked_reason==reason) return;
      state.blocked=true;state.blocked_reason=reason;
      string detail=reason+" exit_volume="+W3D(position.exit_volume)+" partial_volume="+W3D(position.partial_volume)+" exit_order="+(string)position.last_exit_order+" intent_order="+(string)state.action_order;
      if(position.last_exit_order>0) detail+=" order_comment="+HistoryOrderGetString(position.last_exit_order,ORDER_COMMENT);
      if(position.last_deal>0) detail+=" deal_comment="+HistoryDealGetString(position.last_deal,DEAL_COMMENT);
      Note(Id("BLOCK|"+reason),"RECONCILIATION_REQUIRED",q,detail);Save();
     }
public:
   W3DemoState state;
   W3DemoStore store;
   W3DemoJournal journal;
   W3DemoSpec spec;
   W3DemoPosition position;
   W3ExecutionMode mode;
   double risk_percent;
   int daily_limit;
   bool healthy,synchronized;
   long last_reconcile_ms;
   W3DemoManager(){W3DemoReset(state);mode=EXEC_OBSERVE_ONLY;risk_percent=.25;daily_limit=5;healthy=true;synchronized=false;m_critical=false;}
   bool Start(const string folder,const W3ExecutionMode selected_mode,const double risk,const int maximum_per_day)
     {
      mode=selected_mode;risk_percent=risk;daily_limit=maximum_per_day;m_critical=false;ArrayResize(m_pivots,0);
      last_reconcile_ms=0;
      if(mode==EXEC_DEMO_AUTO && W3DemoAccountReason(AccountInfoInteger(ACCOUNT_TRADE_MODE))!="")
        {Print("[WAVE3_DEMO][ACCOUNT_NOT_DEMO] automatic execution refused");healthy=false;return false;}
      if(risk<=0 || risk>100 || !MathIsValidNumber(risk) || daily_limit<1) return false;
      if(!store.Open(folder,W3AccountKey(),state) || !journal.Open(folder))
        {Print("[WAVE3_DEMO][RECONCILIATION_REQUIRED] local state or journal unavailable");healthy=false;return false;}
      W3Quote q;ZeroMemory(q);W3BrokerQuote(q);
      Note("STARTUP|"+(string)W3DemoNow()+"|"+(string)GetTickCount64(),"STARTUP",q,W3ModeName(mode));
      if(mode==EXEC_DEMO_AUTO && AccountInfoInteger(ACCOUNT_TRADE_MODE)!=ACCOUNT_TRADE_MODE_DEMO)
        {Note("ACCOUNT_GUARD","ACCOUNT_NOT_DEMO",q,"REAL/CONTEST/unknown accounts are blocked");healthy=false;return false;}
      if(!W3BrokerSpec(spec)){healthy=false;return false;}
      Reconcile(q);
      return healthy;
     }
    // Apply only a broker snapshot already checked by W3BrokerSnapshot.
    // The native tests use this same transition with controlled snapshots.
    bool ReconcileSnapshot(const W3Quote &q)
      {
          W3DemoState before=state;
         W3ActionKind before_pending=state.pending;ulong before_ticket=state.position_ticket;
         string reason;W3ReconcileStatus result=W3Reconcile(state,position,spec,reason);
          if(result==REC_BLOCK){Block(reason,q);return false;}
         if(result==REC_WAIT)
           {
            if(state.pending!=ACT_NONE && W3DemoNow()-state.pending_ms>3000) Block(reason,q);
             return false;
           }
         synchronized=true;
         last_reconcile_ms=W3DemoNow();
          // Every actual fill is evidence, including a fill that must be closed
          // immediately because its volume cannot be divided into exact H50.
          if(before_pending==ACT_ENTRY && state.active && state.position_id>0)
            {
             double money=0;if(OrderCalcProfit(state.side>0?ORDER_TYPE_BUY:ORDER_TYPE_SELL,W3_DEMO_SYMBOL,state.initial_volume,state.entry,state.initial_sl,money) && MathIsValidNumber(money) && MathAbs(money)>0) state.risk_money=MathAbs(money);
             else state.risk_money=MathAbs(state.risk_price)/spec.tick_size*spec.tick_value_loss*state.initial_volume;
             W3DemoAction a;W3NoAction(a);a.kind=ACT_ENTRY;a.price=state.requested_entry;a.volume=state.initial_volume;a.sl=state.initial_sl;
             if(!journal.Event(Id("REAL_ENTRY"),"REAL_ENTRY",state,a,q,state.entry,state.entry_order,position.entry_deal,0,"fill_ms="+(string)state.fill_ms+" risk_price="+W3D(state.risk_price)+" risk_money="+W3D(state.risk_money)+" reconcile="+reason))
               {state=before;healthy=false;synchronized=false;return false;}
            }
         if(result==REC_PROTECTION)
           {
            m_critical=true;state.blocked=true;state.blocked_reason=reason;
            state.execution_issue=reason;
            if(state.pending==ACT_STOP){state.pending=ACT_NONE;state.action_order=0;}
             if(!Note(Id("CRITICAL_PROTECTION"),"CRITICAL",q,reason))
               {state=before;healthy=false;synchronized=false;return false;}
             healthy=Save();return false;
           }
         bool resolved=state.pending==ACT_NONE && state.blocked &&
            (state.blocked_reason=="UNCERTAIN_REQUEST" || state.blocked_reason=="UNCONFIRMED_INTENT" || StringFind(state.blocked_reason,"CONFIRMATION_PENDING")>=0);
         if(resolved){state.blocked=false;state.blocked_reason="";}
         if(result==REC_FILL)
           {
             healthy=Save();return healthy; // an entry can already have been stopped by the broker
           }
         if(result==REC_PARTIAL)
           {
             W3DemoAction a;W3NoAction(a);a.kind=ACT_PARTIAL;a.price=position.partial_request_known && position.partial_volume>0?position.partial_request_weighted/position.partial_volume:EMPTY_VALUE;a.volume=state.initial_volume-state.runner_volume;a.sl=state.broker_sl;
             if(!journal.Event(Id("REAL_PARTIAL"),"REAL_PARTIAL",state,a,q,position.exit_volume>0?position.exit_price_weighted/position.exit_volume:EMPTY_VALUE,position.last_exit_order,position.last_deal,0,a.price==EMPTY_VALUE?"MISSING_REQUEST_PRICE":""))
               {state=before;healthy=false;synchronized=false;return false;}
             if(!Note(Id("RUNNER_ACTIVE"),"RUNNER_ACTIVATE",q,"broker volume confirms exact 50% remainder"))
               {state=before;healthy=false;synchronized=false;return false;}
             healthy=Save();
           }
         else if(result==REC_CLOSED)
           {
            bool requested=state.action_order>0 && state.action_order==position.last_exit_order;
            state.status=requested?state.pending_reason:position.last_exit_reason==DEAL_REASON_SL?(state.partial_done?"RUNNER_EXIT":"STOP"):"BROKER_EXIT";
             W3DemoAction a;W3NoAction(a);a.kind=ACT_EXIT;a.price=requested?state.pending_price:state.broker_sl;a.volume=position.last_exit_volume;a.sl=state.broker_sl;
             if(!journal.Event(Id("REAL_EXIT"),"REAL_EXIT",state,a,q,position.last_exit_price,position.last_exit_order,position.last_deal,0,state.status) || !journal.Basket(state,position))
               {state=before;healthy=false;synchronized=false;return false;}
             healthy=Save();ArrayResize(m_pivots,0);m_critical=false;
           }
         else if(before_pending!=state.pending || before_ticket!=state.position_ticket || resolved)
           {if(before_pending==ACT_STOP) Note(Id("STOP_CONFIRMED|"+state.last_pivot_id),"REAL_STOP_MODIFIED",q,W3D(state.broker_sl));Save();}
          return false;
      }
    void Reconcile(const W3Quote &q)
      {
       if(!healthy || !store.healthy || !journal.healthy) return;
       synchronized=false;
       if(!TerminalInfoInteger(TERMINAL_CONNECTED)) return;
       for(int pass=0;pass<2;pass++)
         {
          if(!W3BrokerSnapshot(state,position,spec)){Note(Id("HISTORY_WAIT"),"RECONCILIATION_REQUIRED",q,"history not synchronized; no request");return;}
          if(!ReconcileSnapshot(q)) return;
        }
     }
   void AddPivot(const W3Pivot &p)
     {
      if(!state.active || p.formed*1000<=state.fill_ms) return;
      string id=W3PivotId(p);for(int i=0;i<ArraySize(m_pivots);i++) if(W3PivotId(m_pivots[i])==id) return;
      int n=ArraySize(m_pivots);ArrayResize(m_pivots,n+1);m_pivots[n]=p;
     }
   void Touch(const W3Quote &q)
     {
      if(!state.active || state.risk_price<=0 || q.t<state.fill_complete_ms) return;
      bool changed=false;
      if(q.t>=state.deadline_ms && state.first_timeout_quote_ms==0){state.first_timeout_quote_ms=q.t;changed=true;}
      if(state.first_timeout_quote_ms>0 && q.t>state.first_timeout_quote_ms) return;
      double price=state.side>0?q.bid:q.ask;
      if(state.hit1_ms<0 && state.side*(price-(state.entry+state.side*state.risk_price))>=0)
        {state.hit1_ms=q.t;Note(Id("REAL_HIT1"),"REAL_HIT_1R",q,"observation only; initial stop unchanged");changed=true;}
      if(state.hit2_ms<0 && state.side*(price-(state.entry+state.side*2*state.risk_price))>=0)
        {state.hit2_ms=q.t;Note(Id("REAL_HIT2"),"REAL_HIT_2R",q,"request partial at current executable quote");changed=true;}
      if(changed) Save();
     }
   bool Dispatch(W3DemoAction &action,const W3Quote &trigger,const bool setup_valid)
     {
      if(mode!=EXEC_DEMO_AUTO || !healthy || !store.healthy || !journal.healthy || state.pending!=ACT_NONE) return false;
      state.action_sequence++;state.pending=action.kind;state.pending_ms=W3DemoNow();state.pending_volume=action.volume;state.pending_sl=action.sl;
      state.pending_price=action.price;
      state.before_volume=position.volume;state.pending_reason=action.reason;state.action_order=0;
       if(action.kind==ACT_PARTIAL){state.partial_attempts++;if(state.partial_attempts<=3) state.partial_request_prices[state.partial_attempts-1]=action.price;}
      if(action.kind==ACT_STOP) state.stop_attempts++;
      if(action.kind==ACT_EXIT){state.exit_attempts++;state.status="CLOSING";}
      string id=Id("A"+(string)state.action_sequence);
      if(!Save() || !journal.Event(id+"|INTENT","INTENT",state,action,trigger,EMPTY_VALUE,0,0,0,action.reason)){healthy=false;return false;}
      MqlTradeResult result;string reason;W3Quote quote;ZeroMemory(quote);ulong start=GetTickCount64();
      W3SendStatus sent=m_broker.Send(mode,action,state,store.healthy,journal.healthy,setup_valid,daily_limit,risk_percent,result,reason,quote);
      state.action_order=result.order;if(result.deal>0) state.last_deal=result.deal;
      if(action.kind==ACT_PARTIAL && result.order>0 && state.partial_attempts<=3) state.partial_orders[state.partial_attempts-1]=result.order;
      if(action.kind==ACT_EXIT && result.order>0 && state.exit_attempts<=3) state.exit_orders[state.exit_attempts-1]=result.order;
      journal.Event(id+"|RESPONSE",sent==SEND_REJECTED?"ORDER_REJECT":"REQUEST_SENT",state,action,quote,EMPTY_VALUE,result.order,result.deal,result.retcode,reason+" roundtrip_ms="+(string)(GetTickCount64()-start));
      if(sent==SEND_REJECTED)
        {
         state.pending=ACT_NONE;state.action_order=0;state.next_retry_ms=W3DemoNow()+1000;
         if(action.kind==ACT_ENTRY) state.status="ENTRY_REJECTED";
         string failure=action.kind==ACT_PARTIAL?"PARTIAL_CLOSE_FAIL":action.kind==ACT_STOP?"STOP_MODIFY_FAIL":action.kind==ACT_EXIT?"EXIT_FAIL":"ORDER_REJECT";
         Note(id+"|FAIL",failure,quote,reason);
         string issue=W3DemoManagementIssue(state,spec);
         if(issue!="") state.execution_issue=issue;
        }
      else if(sent==SEND_UNCERTAIN){state.blocked=true;state.blocked_reason="UNCERTAIN_REQUEST";Note(id+"|UNCERTAIN","RECONCILIATION_REQUIRED",quote,reason);}
      Save();Reconcile(quote);return sent!=SEND_REJECTED;
     }
   void Submit(const W3Signal &signal,const W3Quote &q,const bool data_healthy,const long admit_from)
     {
      if(journal.Has("SIGNAL|"+signal.id)) return;
      W3DemoState view=state;view.signal_id=signal.id;view.side=signal.side;
      W3DemoAction action;W3NoAction(action);action.kind=ACT_ENTRY;action.signal_id=signal.id;action.side=signal.side;action.trigger_ms=q.t;
      string reason="";
      bool valid=signal.family_b && signal.rsi_pass && signal.ema_pass && signal.bb_pass && signal.width_pass && signal.anchor.valid && signal.known*1000<=q.t;
      if(mode!=EXEC_DEMO_AUTO) reason="OBSERVE_ONLY";
      else if(!valid) reason="INVALID_SETUP";
      else if(!data_healthy) reason="DATA_UNCERTAIN";
      else if(signal.known*1000<admit_from) reason="SIGNAL_BEFORE_ACTIVATION_OR_RECONNECT";
      else if(!W3DemoPermission(mode,AccountInfoInteger(ACCOUNT_TRADE_MODE))) reason="ACCOUNT_NOT_DEMO";
      else
        {
         Reconcile(q);
         if(!synchronized || state.blocked || state.pending!=ACT_NONE) reason="RECONCILIATION_REQUIRED";
         else if(state.active || position.xau_positions>0 || position.xau_orders>0 || (q.t/60000)*60000<=state.release_ms) reason="ACTIVE_BASKET";
        }
      W3Quote live;ZeroMemory(live);
      if(reason=="" && !W3BrokerQuote(live)) reason="NO_PRICE";
      if(reason=="" && !W3BrokerSpec(spec)) reason="INVALID_SYMBOL_SPEC";
      if(reason=="")
        {
         action.price=signal.side>0?live.ask:live.bid;action.sl=W3RoundStop(signal.side,signal.sl,spec);
         double money;
         if(!W3ValidStop(signal.side,action.sl,live,spec,false,reason)) {}
         else if(!OrderCalcProfit(signal.side>0?ORDER_TYPE_BUY:ORDER_TYPE_SELL,W3_DEMO_SYMBOL,1,action.price,action.sl,money)) reason="RISK_CALC_FAILED";
         else {action.volume=W3RiskLots(AccountInfoDouble(ACCOUNT_BALANCE),risk_percent,action.price,action.sl,spec,MathAbs(money),reason);if(reason=="PASS") reason="";}
        }
      if(reason!=""){journal.Event("SIGNAL|"+signal.id,"SIGNAL_REJECTED",view,action,q,EMPTY_VALUE,0,0,0,reason);return;}
      long release=state.release_ms,sequence=state.action_sequence;string account=state.account_key;
      W3DemoReset(state);state.account_key=account;state.release_ms=release;state.action_sequence=sequence;
      state.signal_id=signal.id;state.last_signal_id=signal.id;state.side=signal.side;state.token="W3D1"+StringSubstr(W3HashText(signal.id),0,16);
      state.initial_sl=action.sl;state.broker_sl=action.sl;state.desired_sl=action.sl;state.requested_entry=action.price;state.status="ENTRY_READY";
      action.reason="E3_FAMILY_B_M4";ArrayResize(m_pivots,0);
      if(!Save() || !journal.Event("SIGNAL|"+signal.id,"SIGNAL_ACCEPTED",state,action,live)){healthy=false;return;}
      Dispatch(action,live,true);
     }
    void Process(const bool structure_ready=true)
     {
      if(!healthy || !store.healthy || !journal.healthy) return;
      W3Quote q;if(!W3BrokerQuote(q)) return;
      Reconcile(q);
      if(!synchronized || !state.active || state.pending!=ACT_NONE || mode!=EXEC_DEMO_AUTO || W3DemoNow()<state.next_retry_ms) return;
      Touch(q);
       if(structure_ready && state.partial_done && q.t<state.deadline_ms && !state.blocked)
        {
         for(int i=0;i<ArraySize(m_pivots);i++)
           {
            W3Pivot p=m_pivots[i];
            double level=W3DemoRunnerStop(state,p,q,spec);
            if(state.side*(level-state.desired_sl)>spec.tick_size*.1){state.desired_sl=level;state.last_pivot_id=W3PivotId(p);state.stop_attempts=0;Save();}
           }
        }
      W3DemoAction action;W3DemoPlanAction(state,position,q,spec,m_critical,action);
      if(action.kind==ACT_NONE) return;
      if(action.kind==ACT_EXIT)
        {
         if(state.exit_attempts>=W3_DEMO_MAX_RETRIES){Block("EXIT_RETRY_LIMIT",q);return;}
         action.volume=position.volume;
        }
      Dispatch(action,q,true);
     }
   void Close(){if(store.healthy && store.folder!="") Save();journal.Close();store.Close();}
  };
#endif
