#ifndef WAVE3_DEMO_CENT10_BROKER_MQH
#define WAVE3_DEMO_CENT10_BROKER_MQH
#include "Risk.mqh"
#include "Store.mqh"

// SEND_REFUSED: a terminal/broker check failed before OrderSend, so nothing reached the broker.
// SEND_REJECTED: OrderSend was called and the broker returned a known rejection.
enum W3SendStatus { SEND_REJECTED=0, SEND_ACCEPTED=1, SEND_UNCERTAIN=2, SEND_REFUSED=3 };
#ifdef W3_DEMO_TEST
// Test builds only: refuse the next N +2R WHOLE closes / H50 50% closes / runner-stop raises
// before any terminal call, and stop the process right after OrderSend of a +2R WHOLE close
// (crash fixture).
int w3_test_target_refusals=0;
int w3_test_partial_refusals=0;
int w3_test_stop_refusals=0;
string w3_test_refusal_reason="MARKET_CLOSED";
bool w3_test_crash_after_target_send=false;
#endif

bool W3BrokerSpec(W3DemoSpec &s)
  {
   ZeroMemory(s);
   s.point=SymbolInfoDouble(W3_DEMO_SYMBOL,SYMBOL_POINT);s.tick_size=SymbolInfoDouble(W3_DEMO_SYMBOL,SYMBOL_TRADE_TICK_SIZE);
   s.tick_value_loss=SymbolInfoDouble(W3_DEMO_SYMBOL,SYMBOL_TRADE_TICK_VALUE_LOSS);
   s.min_volume=SymbolInfoDouble(W3_DEMO_SYMBOL,SYMBOL_VOLUME_MIN);s.max_volume=SymbolInfoDouble(W3_DEMO_SYMBOL,SYMBOL_VOLUME_MAX);
   s.volume_step=SymbolInfoDouble(W3_DEMO_SYMBOL,SYMBOL_VOLUME_STEP);s.volume_limit=SymbolInfoDouble(W3_DEMO_SYMBOL,SYMBOL_VOLUME_LIMIT);
   s.digits=(int)SymbolInfoInteger(W3_DEMO_SYMBOL,SYMBOL_DIGITS);s.stops_level=(int)SymbolInfoInteger(W3_DEMO_SYMBOL,SYMBOL_TRADE_STOPS_LEVEL);s.freeze_level=(int)SymbolInfoInteger(W3_DEMO_SYMBOL,SYMBOL_TRADE_FREEZE_LEVEL);
   s.trade_mode=SymbolInfoInteger(W3_DEMO_SYMBOL,SYMBOL_TRADE_MODE);s.execution_mode=SymbolInfoInteger(W3_DEMO_SYMBOL,SYMBOL_TRADE_EXEMODE);
   s.filling_flags=SymbolInfoInteger(W3_DEMO_SYMBOL,SYMBOL_FILLING_MODE);s.order_flags=SymbolInfoInteger(W3_DEMO_SYMBOL,SYMBOL_ORDER_MODE);
   return W3ValidSpec(s);
  }
bool W3BrokerQuote(W3Quote &q)
  { MqlTick tick;ZeroMemory(tick);if(!SymbolInfoTick(W3_DEMO_SYMBOL,tick)) return false;q.t=tick.time_msc;q.bid=tick.bid;q.ask=tick.ask;return W3ValidQuote(q); }
bool W3TradingSession(const long seconds)
  {
   MqlDateTime now;TimeToStruct((datetime)seconds,now);long clock=now.hour*3600+now.min*60+now.sec;
   for(int offset=0;offset<2;offset++) for(uint i=0;i<16;i++)
     {
      datetime from,to;int day=(now.day_of_week-offset+7)%7;
      if(!SymbolInfoSessionTrade(W3_DEMO_SYMBOL,(ENUM_DAY_OF_WEEK)day,i,from,to)) break;
      long end=(long)to;if(end<=(long)from) end+=86400;
      long at=clock+offset*86400;if(at>=(long)from && at<end) return true;
     }
   return false;
  }
bool W3IsPartialOrder(const W3DemoState &state,const ulong order,const string order_comment,const string deal_comment)
  {
   if(order>0)
     {
      if(state.pending==ACT_PARTIAL && state.action_order==order) return true;
      for(int i=0;i<3;i++) if(state.partial_orders[i]==order) return true;
     }
   return state.token!="" && (StringFind(order_comment,state.token+"-P")==0 || StringFind(deal_comment,state.token+"-P")==0);
  }
void W3RecordPartialFill(const W3DemoState &state,W3DemoPosition &p,const ulong order,const double volume)
  {
   p.partial_volume+=volume;
   for(int i=0;i<3;i++) if(order>0 && state.partial_orders[i]==order && state.partial_request_prices[i]>0)
     {p.partial_request_weighted+=volume*state.partial_request_prices[i];return;}
   p.partial_request_known=false;
  }
bool W3BrokerSnapshot(const W3DemoState &state,W3DemoPosition &p,const W3DemoSpec &spec)
  {
   ZeroMemory(p);p.history_ok=true;p.partial_request_known=true;
   for(int i=PositionsTotal()-1;i>=0;i--)
     {
      ulong ticket=PositionGetTicket(i);if(ticket==0 || PositionGetString(POSITION_SYMBOL)!=W3_DEMO_SYMBOL) continue;
      p.xau_positions++;bool owned=(ulong)PositionGetInteger(POSITION_MAGIC)==W3_DEMO_MAGIC;
      if(owned) p.owned_positions++;
      ulong ident=(ulong)PositionGetInteger(POSITION_IDENTIFIER);
      if(!owned && ident!=state.position_id) continue;
      if(p.exists){p.foreign_deal=true;continue;}
      p.exists=true;p.ticket=ticket;p.identifier=ident;p.comment=PositionGetString(POSITION_COMMENT);
      p.side=PositionGetInteger(POSITION_TYPE)==POSITION_TYPE_BUY?1:-1;
      p.entry=PositionGetDouble(POSITION_PRICE_OPEN);p.sl=PositionGetDouble(POSITION_SL);p.tp=PositionGetDouble(POSITION_TP);
      p.volume=PositionGetDouble(POSITION_VOLUME);p.fill_ms=PositionGetInteger(POSITION_TIME_MSC);
      if(!owned) p.foreign_deal=true;
     }
   for(int i=OrdersTotal()-1;i>=0;i--)
     {
      if(OrderGetTicket(i)==0 || OrderGetString(ORDER_SYMBOL)!=W3_DEMO_SYMBOL) continue;
      p.xau_orders++;
      if((ulong)OrderGetInteger(ORDER_MAGIC)!=W3_DEMO_MAGIC || (state.token!="" && StringFind(OrderGetString(ORDER_COMMENT),state.token)!=0)) p.foreign_deal=true;
     }
   ulong id=p.exists?p.identifier:(state.active || state.pending!=ACT_NONE?state.position_id:0);
   if(id==0 && state.last_deal>0 && HistoryDealSelect(state.last_deal))
      if(HistoryDealGetString(state.last_deal,DEAL_SYMBOL)==W3_DEMO_SYMBOL && (ulong)HistoryDealGetInteger(state.last_deal,DEAL_MAGIC)==W3_DEMO_MAGIC)
         id=(ulong)HistoryDealGetInteger(state.last_deal,DEAL_POSITION_ID);
   if(id==0 && state.action_order>0 && HistoryOrderSelect(state.action_order))
      if(HistoryOrderGetString(state.action_order,ORDER_SYMBOL)==W3_DEMO_SYMBOL && (ulong)HistoryOrderGetInteger(state.action_order,ORDER_MAGIC)==W3_DEMO_MAGIC)
         id=(ulong)HistoryOrderGetInteger(state.action_order,ORDER_POSITION_ID);
   if(id==0) return true;
   p.identifier=id;
   if(!HistorySelectByPosition(id)){p.history_ok=false;return false;}
   long first=LONG_MAX;double weighted_entry=0;
   for(int i=0;i<HistoryDealsTotal();i++)
     {
      ulong deal=HistoryDealGetTicket(i);if(deal==0) continue;
      if(HistoryDealGetString(deal,DEAL_SYMBOL)!=W3_DEMO_SYMBOL){p.foreign_deal=true;continue;}
      long kind=HistoryDealGetInteger(deal,DEAL_TYPE),entry=HistoryDealGetInteger(deal,DEAL_ENTRY),reason=HistoryDealGetInteger(deal,DEAL_REASON);
      p.net_money+=HistoryDealGetDouble(deal,DEAL_PROFIT)+HistoryDealGetDouble(deal,DEAL_COMMISSION)+HistoryDealGetDouble(deal,DEAL_SWAP)+HistoryDealGetDouble(deal,DEAL_FEE);
      if(kind!=DEAL_TYPE_BUY && kind!=DEAL_TYPE_SELL) continue;
      bool ours=(ulong)HistoryDealGetInteger(deal,DEAL_MAGIC)==W3_DEMO_MAGIC;
      if(!ours && reason!=DEAL_REASON_SL && reason!=DEAL_REASON_TP) p.foreign_deal=true;
      double volume=HistoryDealGetDouble(deal,DEAL_VOLUME),price=HistoryDealGetDouble(deal,DEAL_PRICE);
      long ms=HistoryDealGetInteger(deal,DEAL_TIME_MSC);p.last_deal=deal;
      if(entry==DEAL_ENTRY_IN)
        {
         ulong order=(ulong)HistoryDealGetInteger(deal,DEAL_ORDER);
         if(p.entry_order!=0 && p.entry_order!=order) p.foreign_deal=true; // no scale-in / DCA
         p.entry_order=order;p.entry_volume+=volume;weighted_entry+=volume*price;
         p.entry_deal=deal;
         p.last_entry_ms=MathMax(p.last_entry_ms,ms);
         if(ms<first){first=ms;p.side=kind==DEAL_TYPE_BUY?1:-1;}
        }
      else if(entry==DEAL_ENTRY_OUT || entry==DEAL_ENTRY_OUT_BY)
        {
         p.exit_volume+=volume;p.exit_price_weighted+=volume*price;
         ulong order=(ulong)HistoryDealGetInteger(deal,DEAL_ORDER);
         string comment=HistoryOrderGetString(order,ORDER_COMMENT);
          if(ours && W3IsPartialOrder(state,order,comment,HistoryDealGetString(deal,DEAL_COMMENT)))
             W3RecordPartialFill(state,p,order,volume);
         bool closing=state.pending==ACT_EXIT && state.action_order>0 && state.action_order==order;
         for(int j=0;j<3;j++) if(state.exit_orders[j]>0 && state.exit_orders[j]==order) closing=true;
         if(state.token!="" && (StringFind(comment,state.token+"-X")==0 || StringFind(HistoryDealGetString(deal,DEAL_COMMENT),state.token+"-X")==0)) closing=true;
         if(ours && closing) p.managed_exit_volume+=volume;
          if(ms>=p.last_exit_ms){p.last_exit_ms=ms;p.last_exit_price=price;p.last_exit_volume=volume;p.last_exit_reason=reason;p.last_exit_order=order;p.last_exit_managed=ours && closing;}
        }
      else p.foreign_deal=true; // unexpected reversal
     }
   p.history_ok=p.entry_volume>0 && MathAbs(p.entry_volume-p.exit_volume-p.volume)<=spec.volume_step*.1;
   if(p.entry_volume>0){p.entry=weighted_entry/p.entry_volume;p.fill_ms=first;}
   if(p.comment=="" && p.entry_order>0) p.comment=HistoryOrderGetString(p.entry_order,ORDER_COMMENT);
   return p.history_ok;
  }
int W3EntriesToday(const long now)
  {
   if(!HistorySelect((datetime)((now/86400000)*86400),(datetime)(now/1000+1))) return -1;
   ulong ids[];int count=0;
   for(int i=0;i<HistoryDealsTotal();i++)
     {
      ulong deal=HistoryDealGetTicket(i);if(deal==0 || HistoryDealGetString(deal,DEAL_SYMBOL)!=W3_DEMO_SYMBOL || (ulong)HistoryDealGetInteger(deal,DEAL_MAGIC)!=W3_DEMO_MAGIC || HistoryDealGetInteger(deal,DEAL_ENTRY)!=DEAL_ENTRY_IN) continue;
      ulong id=(ulong)HistoryDealGetInteger(deal,DEAL_POSITION_ID);bool found=false;
      for(int j=0;j<count;j++) if(ids[j]==id){found=true;break;}
      if(!found){ArrayResize(ids,count+1);ids[count++]=id;}
     }
   return count;
  }
bool W3KnownRejection(const uint code)
  {
   return code==TRADE_RETCODE_REQUOTE || code==TRADE_RETCODE_REJECT || code==TRADE_RETCODE_CANCEL || code==TRADE_RETCODE_INVALID ||
          code==TRADE_RETCODE_INVALID_VOLUME || code==TRADE_RETCODE_INVALID_PRICE || code==TRADE_RETCODE_INVALID_STOPS ||
          code==TRADE_RETCODE_TRADE_DISABLED || code==TRADE_RETCODE_MARKET_CLOSED || code==TRADE_RETCODE_NO_MONEY ||
          code==TRADE_RETCODE_PRICE_CHANGED || code==TRADE_RETCODE_PRICE_OFF || code==TRADE_RETCODE_INVALID_FILL ||
          code==TRADE_RETCODE_FROZEN || code==TRADE_RETCODE_CLIENT_DISABLES_AT || code==TRADE_RETCODE_SERVER_DISABLES_AT;
  }

class W3DemoBroker
  {
public:
   // Every check that can refuse a request before OrderSend, ending with OrderCheck.
   // SEND_ACCEPTED means the request is ready; nothing is sent here.
   W3SendStatus Prepare(const W3ExecutionMode mode,const W3DemoAction &action,const W3DemoState &state,const bool state_healthy,const bool log_writable,const bool setup_valid,const int daily_limit,const double risk_percent,MqlTradeRequest &request,MqlTradeResult &result,string &reason,W3Quote &quote)
     {
      ZeroMemory(result);ZeroMemory(request);reason="";
#ifdef W3_DEMO_TEST
      if(w3_test_target_refusals>0 && action.kind==ACT_EXIT && action.reason=="TARGET_2R_WHOLE"){w3_test_target_refusals--;reason=w3_test_refusal_reason;return SEND_REFUSED;}
      if(w3_test_partial_refusals>0 && action.kind==ACT_PARTIAL){w3_test_partial_refusals--;reason=w3_test_refusal_reason;return SEND_REFUSED;}
      if(w3_test_stop_refusals>0 && action.kind==ACT_STOP){w3_test_stop_refusals--;reason=w3_test_refusal_reason;return SEND_REFUSED;}
#endif
      if(!W3DemoPermission(mode,AccountInfoInteger(ACCOUNT_TRADE_MODE))){reason="ACCOUNT_NOT_DEMO";return SEND_REFUSED;}
      if(_Symbol!=W3_DEMO_SYMBOL || !W3DemoSymbolAllowed()){reason="WRONG_SYMBOL";return SEND_REFUSED;}
      if(!TerminalInfoInteger(TERMINAL_CONNECTED)){reason="NO_CONNECTION";return SEND_REFUSED;}
      if(!TerminalInfoInteger(TERMINAL_TRADE_ALLOWED) || !MQLInfoInteger(MQL_TRADE_ALLOWED) || !AccountInfoInteger(ACCOUNT_TRADE_ALLOWED) || !AccountInfoInteger(ACCOUNT_TRADE_EXPERT)){reason="TRADE_DISABLED";return SEND_REFUSED;}
      if(!state_healthy || !log_writable || state.account_key!=W3AccountKey()){reason="UNHEALTHY_STATE_OR_LOG";return SEND_REFUSED;}
      if(!W3BrokerQuote(quote)){reason="NO_PRICE";return SEND_REFUSED;}
      W3DemoSpec spec;if(!W3BrokerSpec(spec)){reason="INVALID_SYMBOL_SPEC";return SEND_REFUSED;}
      if(!W3TradingSession(W3DemoNow()/1000) || spec.trade_mode==SYMBOL_TRADE_MODE_DISABLED){reason="MARKET_CLOSED";return SEND_REFUSED;}
      W3DemoPosition p;if(!W3BrokerSnapshot(state,p,spec)){reason="RECONCILIATION_REQUIRED";return SEND_REFUSED;}
      if(!W3ValidVolume(action.volume,spec) && action.kind!=ACT_STOP){reason="INVALID_VOLUME";return SEND_REFUSED;}
      request.symbol=W3_DEMO_SYMBOL;request.magic=W3_DEMO_MAGIC;request.comment=state.token+"-"+StringSubstr(W3ActionName(action.kind),0,1);
      if(action.kind==ACT_EXIT) request.comment=state.token+"-X";
      request.deviation=0;request.type_time=ORDER_TIME_GTC;
      if(action.kind==ACT_ENTRY)
        {
         if(!setup_valid || state.blocked || state.active || state.signal_id!=action.signal_id || state.token!="W3D1"+StringSubstr(W3HashText(state.signal_id),0,16)){reason="INVALID_SETUP";return SEND_REFUSED;}
         if(p.xau_positions!=0 || p.xau_orders!=0){reason="ACTIVE_BASKET";return SEND_REFUSED;}
         int today=W3EntriesToday(quote.t);if(today<0){reason="RECONCILIATION_REQUIRED";return SEND_REFUSED;}if(today>=daily_limit){reason="DAILY_LIMIT";return SEND_REFUSED;}
         if(spec.trade_mode==SYMBOL_TRADE_MODE_CLOSEONLY || (action.side>0 && spec.trade_mode==SYMBOL_TRADE_MODE_SHORTONLY) || (action.side<0 && spec.trade_mode==SYMBOL_TRADE_MODE_LONGONLY)){reason="TRADE_DISABLED";return SEND_REFUSED;}
         if((spec.order_flags&SYMBOL_ORDER_MARKET)==0 || (spec.order_flags&SYMBOL_ORDER_SL)==0){reason="INITIAL_SL_UNSUPPORTED";return SEND_REFUSED;}
         if(!W3ValidStop(action.side,action.sl,quote,spec,false,reason)) return SEND_REFUSED;
         double price=action.side>0?MathMax(action.price,quote.ask):MathMin(action.price,quote.bid),loss;
         if(!OrderCalcProfit(action.side>0?ORDER_TYPE_BUY:ORDER_TYPE_SELL,W3_DEMO_SYMBOL,1.0,price,action.sl,loss)){reason="RISK_CALC_FAILED";return SEND_REFUSED;}
         // Same sizing rule as Submit. A smaller allowed size never converts an H50 plan to WHOLE.
         string sizing;bool whole_allowed;long raw_units;
         double allowed=W3RiskLots(AccountInfoDouble(ACCOUNT_BALANCE),risk_percent,price,action.sl,spec,MathAbs(loss),sizing,whole_allowed,raw_units);
         if(action.volume>allowed+spec.volume_step*.1){reason="RISK_BUDGET_CHANGED";return SEND_REFUSED;}
         request.action=TRADE_ACTION_DEAL;request.type=action.side>0?ORDER_TYPE_BUY:ORDER_TYPE_SELL;request.price=action.price;request.volume=action.volume;request.sl=action.sl;
        }
      else
        {
         if(!p.exists || p.foreign_deal || p.owned_positions!=1 || p.xau_positions!=1 || p.identifier!=state.position_id || p.side!=state.side || p.xau_orders!=0){reason="RECONCILIATION_REQUIRED";return SEND_REFUSED;}
         request.position=p.ticket;
         if(action.kind==ACT_STOP)
           {
            if(!W3ValidStop(state.side,action.sl,quote,spec,true,reason)) return SEND_REFUSED;
            if(state.side*(action.sl-p.sl)<=spec.tick_size*.1){reason="STOP_NOT_TIGHTER";return SEND_REFUSED;}
            request.action=TRADE_ACTION_SLTP;request.sl=action.sl;request.tp=p.tp;
           }
         else
           {
            if(action.kind!=ACT_PARTIAL && action.kind!=ACT_EXIT){reason="INVALID_ACTION";return SEND_REFUSED;}
            if(action.volume>p.volume+spec.volume_step*.1){reason="INVALID_VOLUME";return SEND_REFUSED;}
            if(action.kind==ACT_PARTIAL && p.volume-action.volume<spec.min_volume-spec.volume_step*.1){reason="INVALID_VOLUME";return SEND_REFUSED;}
            request.action=TRADE_ACTION_DEAL;request.type=state.side>0?ORDER_TYPE_SELL:ORDER_TYPE_BUY;request.price=action.price;request.volume=action.volume;
           }
        }
      if(request.action==TRADE_ACTION_DEAL)
        {
         if((spec.filling_flags&SYMBOL_FILLING_FOK)!=0) request.type_filling=ORDER_FILLING_FOK;
         else if((spec.filling_flags&SYMBOL_FILLING_IOC)!=0) request.type_filling=ORDER_FILLING_IOC;
         else if(spec.execution_mode!=SYMBOL_TRADE_EXECUTION_MARKET) request.type_filling=ORDER_FILLING_RETURN;
         else {reason="INVALID_FILLING_MODE";return SEND_REFUSED;}
        }
      MqlTradeCheckResult check;ZeroMemory(check);
      if(!OrderCheck(request,check) || (check.retcode!=0 && check.retcode!=TRADE_RETCODE_DONE)){result.retcode=check.retcode;reason="ORDER_CHECK_REJECT";return SEND_REFUSED;}
      return SEND_ACCEPTED;
     }
   // This is the only OrderSend call site in the demo implementation.
   W3SendStatus Send(const W3ExecutionMode mode,const W3DemoAction &action,const W3DemoState &state,const bool state_healthy,const bool log_writable,const bool setup_valid,const int daily_limit,const double risk_percent,MqlTradeResult &result,string &reason,W3Quote &quote)
     {
      MqlTradeRequest request;
      W3SendStatus ready=Prepare(mode,action,state,state_healthy,log_writable,setup_valid,daily_limit,risk_percent,request,result,reason,quote);
      if(ready!=SEND_ACCEPTED) return ready;
      // Recheck the real account immediately before dispatch, including closes and modifications.
      // No MQL_TESTER exception is allowed here.
      if(!W3DemoPermission(mode,AccountInfoInteger(ACCOUNT_TRADE_MODE))){reason="ACCOUNT_NOT_DEMO";return SEND_REFUSED;}
#ifdef W3_DEMO_TEST
      // A test build may place orders only inside the Strategy Tester.
      if(!MQLInfoInteger(MQL_TESTER)){reason="TEST_BUILD_NO_ORDER";return SEND_REFUSED;}
#endif
      bool accepted=OrderSend(request,result);
      if(accepted && (result.retcode==TRADE_RETCODE_DONE || result.retcode==TRADE_RETCODE_DONE_PARTIAL || result.retcode==TRADE_RETCODE_PLACED || result.retcode==TRADE_RETCODE_NO_CHANGES))
        {reason="ACCEPTED_RECONCILE_FILL";return SEND_ACCEPTED;}
      reason=W3KnownRejection(result.retcode)?"ORDER_REJECT":"RECONCILIATION_REQUIRED";
      return W3KnownRejection(result.retcode)?SEND_REJECTED:SEND_UNCERTAIN;
     }
  };
#endif
