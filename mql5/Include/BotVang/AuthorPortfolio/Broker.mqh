#ifndef BOTVANG_AUTHOR_PORTFOLIO_BROKER
#define BOTVANG_AUTHOR_PORTFOLIO_BROKER
#include <BotVang/AuthorPortfolio/Contract.mqh>
#ifdef BOTVANG_AUTHOR_PROTECTION
#include <BotVang/AuthorPortfolio/Protection.mqh>
bool DEntryStillActive(const DPlan &p)
{
   for(int i=OrdersTotal()-1;i>=0;i--)
   {
      ulong at=OrderGetTicket(i);
      if(at>0&&(ulong)OrderGetInteger(ORDER_MAGIC)==DMagic(p.provider)&&
         ((p.entry_order>0&&at==p.entry_order)||OrderGetString(ORDER_COMMENT)==DToken(p))) return true;
   }
   return false;
}
#endif

bool DReadSpec(const string symbol,DSpec &s)
{
   ZeroMemory(s); s.tick=SymbolInfoDouble(symbol,SYMBOL_TRADE_TICK_SIZE); s.point=SymbolInfoDouble(symbol,SYMBOL_POINT);
   s.min_volume=SymbolInfoDouble(symbol,SYMBOL_VOLUME_MIN); s.max_volume=SymbolInfoDouble(symbol,SYMBOL_VOLUME_MAX);
   s.step=SymbolInfoDouble(symbol,SYMBOL_VOLUME_STEP); s.digits=(int)SymbolInfoInteger(symbol,SYMBOL_DIGITS);
   s.stop_distance=SymbolInfoInteger(symbol,SYMBOL_TRADE_STOPS_LEVEL)*s.point;
   s.filling=SymbolInfoInteger(symbol,SYMBOL_FILLING_MODE); s.execution=SymbolInfoInteger(symbol,SYMBOL_TRADE_EXEMODE);
   s.trade_mode=SymbolInfoInteger(symbol,SYMBOL_TRADE_MODE); s.order_flags=SymbolInfoInteger(symbol,SYMBOL_ORDER_MODE);
   return s.tick>0&&s.point>0&&s.min_volume>0&&s.max_volume>=s.min_volume&&s.step>0;
}
bool DVolume(const double lot,const DSpec &s)
{
   return MathIsValidNumber(lot)&&lot>=s.min_volume-1e-10&&lot<=s.max_volume+1e-10&&
          MathAbs(lot/s.step-MathRound(lot/s.step))<1e-8;
}
bool DPriceGrid(const double price,const DSpec &s)
{ return RValid(price)&&price>0&&MathAbs(price/s.tick-MathRound(price/s.tick))<1e-6; }
bool DPostable(const DPlan &p,const MqlTick &q,const DSpec &s,string &reason)
{
   if(p.provider<1||p.provider>26||p.side*p.side!=1) { reason="INVALID_PROVIDER_OR_SIDE"; return false; }
   double exit_price=p.side==1?q.bid:q.ask;
   if(q.bid<=0||q.ask<q.bid) { reason="INVALID_QUOTE"; return false; }
   if(!RValid(p.target)||p.side*(p.target-exit_price)<=0) { reason="TARGET_ALREADY_CROSSED"; return false; }
   if(PDefinitions[p.provider-1].stop_mode==2) return true;
   if(!DPriceGrid(p.stop,s)||!DPriceGrid(p.target,s)) { reason="SOURCE_PRICE_NOT_ON_BROKER_GRID"; return false; }
   if(p.side*(exit_price-p.stop)<=0||p.side*(exit_price-p.stop)<s.stop_distance-1e-10||
      p.side*(p.target-exit_price)<s.stop_distance-1e-10)
   { reason="ORIGINAL_LEVELS_NOT_POSTABLE"; return false; }
   return true;
}
bool DRejected(const uint code)
{
   return code==TRADE_RETCODE_REQUOTE||code==TRADE_RETCODE_REJECT||code==TRADE_RETCODE_CANCEL||code==TRADE_RETCODE_INVALID||
      code==TRADE_RETCODE_INVALID_VOLUME||code==TRADE_RETCODE_INVALID_PRICE||code==TRADE_RETCODE_INVALID_STOPS||
      code==TRADE_RETCODE_TRADE_DISABLED||code==TRADE_RETCODE_MARKET_CLOSED||code==TRADE_RETCODE_NO_MONEY||
      code==TRADE_RETCODE_PRICE_CHANGED||code==TRADE_RETCODE_PRICE_OFF||code==TRADE_RETCODE_INVALID_FILL||
      code==TRADE_RETCODE_FROZEN||code==TRADE_RETCODE_CLIENT_DISABLES_AT||code==TRADE_RETCODE_SERVER_DISABLES_AT||
      code==TRADE_RETCODE_TOO_MANY_REQUESTS||code==TRADE_RETCODE_LIMIT_ORDERS||code==TRADE_RETCODE_LIMIT_VOLUME||
      code==TRADE_RETCODE_LIMIT_POSITIONS||code==TRADE_RETCODE_INVALID_ORDER;
}
DReply DClassify(const bool api,const uint code)
{
   if(api&&(code==TRADE_RETCODE_DONE||code==TRADE_RETCODE_DONE_PARTIAL||code==TRADE_RETCODE_PLACED||code==TRADE_RETCODE_NO_CHANGES)) return D_ACCEPTED;
   if(DRejected(code)) return D_NO_SEND;
   return D_UNCERTAIN;
}

class DBroker
{
private:
   long m_next_request;
public:
   DBroker(void) { m_next_request=0; }
   bool Allowed(const DConfig &c,string &reason)
   {
      string key=DHash((string)AccountInfoInteger(ACCOUNT_LOGIN)+"|"+AccountInfoString(ACCOUNT_SERVER));
      if(!DPermission(c,AccountInfoInteger(ACCOUNT_TRADE_MODE),AccountInfoInteger(ACCOUNT_LOGIN),AccountInfoInteger(ACCOUNT_MARGIN_MODE),key))
      { reason="NOT_AUTHORIZED_DEMO_ACCOUNT"; return false; }
      if(_Symbol!=c.symbol) { reason="WRONG_CHART"; return false; }
      bool tester=(bool)MQLInfoInteger(MQL_TESTER);
      if(!tester&&!TerminalInfoInteger(TERMINAL_CONNECTED)) { reason="NO_CONNECTION"; return false; }
      if((!tester&&!TerminalInfoInteger(TERMINAL_TRADE_ALLOWED))||!MQLInfoInteger(MQL_TRADE_ALLOWED)||
         !AccountInfoInteger(ACCOUNT_TRADE_ALLOWED)||(!tester&&!AccountInfoInteger(ACCOUNT_TRADE_EXPERT)))
      { reason="TRADE_DISABLED"; return false; }
      return true;
   }
   DReply Send(const DConfig &c,DPlan &p,const int action,const MqlTick &q,MqlTradeResult &result,string &reason)
   {
      ZeroMemory(result); reason=""; if(!Allowed(c,reason)) return D_NO_SEND;
      if(!DProviderAllowed(c,p)) { reason="PROVIDER_NOT_ALLOWED_FOR_ASSET"; return D_NO_SEND; }
      if(q.time_msc<m_next_request) { reason="REQUEST_BACKOFF"; return D_NO_SEND; }
      DSpec spec; if(!DReadSpec(c.symbol,spec)) { reason="INVALID_SPEC"; return D_NO_SEND; }
      MqlTradeRequest r; ZeroMemory(r); r.symbol=c.symbol; r.magic=DMagic(p.provider); r.comment=action==2?DCloseToken(p):DToken(p);
      r.deviation=0; r.type_time=ORDER_TIME_GTC;
#ifdef BOTVANG_AUTHOR_PROTECTION
      if(action==3) r.comment=DCloseToken(p);
#endif
      if(action==0)
      {
         if(p.status!=D_ENTERING||p.known>q.time_msc||!DValidPlan(p)||!DVolume(c.lot,spec)) { reason="INVALID_ENTRY"; return D_NO_SEND; }
         if((spec.order_flags&SYMBOL_ORDER_MARKET)==0||spec.trade_mode==SYMBOL_TRADE_MODE_DISABLED||spec.trade_mode==SYMBOL_TRADE_MODE_CLOSEONLY||
            (p.side==1&&spec.trade_mode==SYMBOL_TRADE_MODE_SHORTONLY)||(p.side==-1&&spec.trade_mode==SYMBOL_TRADE_MODE_LONGONLY))
         { reason="SYMBOL_DIRECTION_DISABLED"; return D_NO_SEND; }
         if(!DPostable(p,q,spec,reason)) return D_NO_SEND;
         r.action=TRADE_ACTION_DEAL; r.type=p.side==1?ORDER_TYPE_BUY:ORDER_TYPE_SELL; r.volume=c.lot; r.price=p.side==1?q.ask:q.bid;
         if(PDefinitions[p.provider-1].stop_mode!=2)
         {
            if((spec.order_flags&SYMBOL_ORDER_SL)==0||(spec.order_flags&SYMBOL_ORDER_TP)==0) { reason="SERVER_LEVELS_UNSUPPORTED"; return D_NO_SEND; }
            // Fill-derived levels are posted only after the actual broker fill is reconciled.
            if(PDefinitions[p.provider-1].stop_mode==0) r.sl=NormalizeDouble(p.stop,spec.digits);
         }
      }
      else
      {
         if(!PositionSelectByTicket(p.ticket)||(ulong)PositionGetInteger(POSITION_IDENTIFIER)!=p.position_id||
            (ulong)PositionGetInteger(POSITION_MAGIC)!=DMagic(p.provider)||PositionGetString(POSITION_SYMBOL)!=c.symbol)
         { reason="POSITION_NOT_OWNED"; return D_NO_SEND; }
         r.position=p.ticket;
         if(action==1)
         {
#ifdef BOTVANG_AUTHOR_PROTECTION
            double server_stop=PositionGetDouble(POSITION_SL);
            if(p.breakeven_armed&&RValid(server_stop)&&server_stop>0&&p.side*(server_stop-p.stop)>spec.tick*.1)
               p.stop=server_stop;
#endif
            if(PDefinitions[p.provider-1].stop_mode==2||!DPostable(p,q,spec,reason)) return D_NO_SEND;
            r.action=TRADE_ACTION_SLTP; r.sl=NormalizeDouble(p.stop,spec.digits); r.tp=NormalizeDouble(p.target,spec.digits);
         }
         else if(action==2)
         {
            r.action=TRADE_ACTION_DEAL; r.type=p.side==1?ORDER_TYPE_SELL:ORDER_TYPE_BUY;
            r.volume=PositionGetDouble(POSITION_VOLUME); r.price=p.side==1?q.bid:q.ask;
            if(!MathIsValidNumber(r.volume)||r.volume<=0) { reason="INVALID_REMAINING_VOLUME"; return D_NO_SEND; }
         }
#ifdef BOTVANG_AUTHOR_PROTECTION
         else if(action==3)
         {
            double remaining=PositionGetDouble(POSITION_VOLUME);
            if(!DProfitSettings(c)||c.partial_percent<=0||p.status!=D_EXITING||p.last_action!=3||p.partial_done||!p.risk_ready||DEntryStillActive(p)||
               (c.use_breakeven&&(!p.breakeven_armed||!p.protection_ready))||
               MathAbs(p.partial_volume-DPartialVolume(p.initial_volume,remaining,c.partial_percent,spec))>1e-8||
               !DVolume(p.partial_volume,spec)||!DVolume(remaining-p.partial_volume,spec)||
               MathAbs(remaining-p.exit_sent_volume)>1e-8||DPriceExit(p,q)!=D_NONE||
               p.side*((p.side==1?q.bid:q.ask)-p.fill)<p.side*(p.fill-p.initial_stop)*c.partial_r-1e-10)
            { reason="PARTIAL_NOT_VALID_OR_NO_LONGER_DUE"; return D_NO_SEND; }
            r.action=TRADE_ACTION_DEAL; r.type=p.side==1?ORDER_TYPE_SELL:ORDER_TYPE_BUY;
            r.volume=p.partial_volume; r.price=p.side==1?q.bid:q.ask;
         }
#endif
         else { reason="INVALID_ACTION"; return D_NO_SEND; }
      }
      if((spec.filling&SYMBOL_FILLING_FOK)!=0) r.type_filling=ORDER_FILLING_FOK;
      else if((spec.filling&SYMBOL_FILLING_IOC)!=0) r.type_filling=ORDER_FILLING_IOC;
      else if(spec.execution!=SYMBOL_TRADE_EXECUTION_MARKET) r.type_filling=ORDER_FILLING_RETURN;
      else { reason="FILLING_UNAVAILABLE"; return D_NO_SEND; }
      MqlTradeCheckResult checked; ZeroMemory(checked); ResetLastError();
      if(!OrderCheck(r,checked)) { result.retcode=checked.retcode; reason="ORDER_CHECK_REJECTED_"+(string)checked.retcode; return D_NO_SEND; }
      // State must have been flushed by the caller before reaching this sole send site.
      bool api=OrderSend(r,result); DReply reply=DClassify(api,result.retcode);
      m_next_request=q.time_msc+(reply==D_NO_SEND?5000:0);
      reason=reply==D_UNCERTAIN?"BROKER_RESULT_UNCERTAIN_NO_RESEND":reply==D_NO_SEND?"BROKER_REJECTED":"BROKER_ACCEPTED_NOT_YET_A_FILL";
      return reply;
   }
   bool Snapshot(const DConfig &c,DPlan &p,bool &changed,bool &settled,double &net,string &reason)
   {
      changed=false; settled=false; net=0; reason="";
      if(!MQLInfoInteger(MQL_TESTER)&&!TerminalInfoInteger(TERMINAL_CONNECTED)) { reason="NO_CONNECTION"; return false; }
      // The confirmed order links to a position even if the broker changes its comment.
      if(p.position_id==0&&p.entry_order>0&&HistoryOrderSelect(p.entry_order))
      {
         if(HistoryOrderGetString(p.entry_order,ORDER_SYMBOL)!=c.symbol||
            (ulong)HistoryOrderGetInteger(p.entry_order,ORDER_MAGIC)!=DMagic(p.provider))
         { reason="FOREIGN_ENTRY_ORDER"; return false; }
         p.position_id=(ulong)HistoryOrderGetInteger(p.entry_order,ORDER_POSITION_ID);
      }
      int found=0; ulong ticket=0;
      for(int i=PositionsTotal()-1;i>=0;i--)
      {
         ulong at=PositionGetTicket(i); if(at==0||PositionGetString(POSITION_SYMBOL)!=c.symbol) continue;
         ulong id=(ulong)PositionGetInteger(POSITION_IDENTIFIER);
         bool identity=p.position_id!=0&&id==p.position_id;
         bool token=(ulong)PositionGetInteger(POSITION_MAGIC)==DMagic(p.provider)&&PositionGetString(POSITION_COMMENT)==DToken(p);
         if(!identity&&!token) continue;
         if((ulong)PositionGetInteger(POSITION_MAGIC)!=DMagic(p.provider)) { reason="FOREIGN_POSITION"; return false; }
         ticket=at; found++;
      }
      if(found>1) { reason="DUPLICATE_BROKER_POSITIONS"; return false; }
      if(found==1)
      {
         if(!PositionSelectByTicket(ticket)) { reason="POSITION_SNAPSHOT_CHANGED"; return false; }
         if((PositionGetInteger(POSITION_TYPE)==POSITION_TYPE_BUY?1:-1)!=p.side) { reason="POSITION_SIDE_CHANGED"; return false; }
         double volume=PositionGetDouble(POSITION_VOLUME),fill=PositionGetDouble(POSITION_PRICE_OPEN);
         ulong id=(ulong)PositionGetInteger(POSITION_IDENTIFIER);
         changed=p.status!=D_OPEN||p.volume!=volume||p.fill!=fill||p.ticket!=ticket||p.position_id!=id;
         if(p.status==D_ENTERING) p.protection_ready=false;
         if(p.status==D_EXITING)
         {
            for(int i=OrdersTotal()-1;i>=0;i--)
            {
               ulong order=OrderGetTicket(i);
               if(order==0||OrderGetString(ORDER_SYMBOL)!=c.symbol||(ulong)OrderGetInteger(ORDER_MAGIC)!=DMagic(p.provider)) continue;
               if((p.action_order>0&&order==p.action_order)||OrderGetString(ORDER_COMMENT)==DCloseToken(p))
               { reason="CLOSE_ORDER_STILL_ACTIVE"; return false; }
            }
            // Do not resend against a stale position snapshot, even after a DONE reply.
            if(!HistorySelectByPosition(id)) { reason="CLOSE_HISTORY_UNAVAILABLE"; return false; }
            double executed=0;
            for(int i=0;i<HistoryDealsTotal();i++)
            {
               ulong deal=HistoryDealGetTicket(i);
               ulong order=(ulong)HistoryDealGetInteger(deal,DEAL_ORDER);
               if((p.action_order>0&&order==p.action_order)||(p.action_deal>0&&deal==p.action_deal)||
                  (HistoryOrderGetString(order,ORDER_COMMENT)==DCloseToken(p)&&HistoryDealGetInteger(deal,DEAL_TIME_MSC)>=p.request_ms))
                  if(HistoryDealGetInteger(deal,DEAL_ENTRY)==DEAL_ENTRY_OUT) executed+=HistoryDealGetDouble(deal,DEAL_VOLUME);
            }
            if(executed<=0||volume>p.exit_sent_volume-executed+1e-8) { reason="CLOSE_STILL_UNCERTAIN"; return false; }
#ifdef BOTVANG_AUTHOR_PROTECTION
            if(p.last_action==3)
            {
               if(executed>p.partial_volume+1e-8) { reason="PARTIAL_EXECUTED_VOLUME_EXCEEDS_INTENT"; return false; }
               p.partial_done=true;
               reason=executed<p.partial_volume-1e-8?"PARTIAL_FILL_CONFIRMED_NO_TOP_UP":"PARTIAL_CLOSE_CONFIRMED";
            }
#endif
         }
#ifdef BOTVANG_AUTHOR_PROTECTION
         if(p.risk_ready&&(p.breakeven_armed||p.partial_done)&&MathAbs(fill-p.fill)>1e-8)
         { reason="FILL_CHANGED_AFTER_PROFIT_MANAGEMENT"; return false; }
         if(p.risk_ready&&p.status==D_OPEN&&volume<p.volume-1e-8)
         { p.partial_done=true; reason="EXTERNAL_PARTIAL_OBSERVED_NO_ADDITIONAL_PARTIAL"; changed=true; }
#endif
         bool previous_protection=p.protection_ready;
         p.status=D_OPEN; p.ticket=ticket; p.position_id=id; p.volume=volume; DSpec spec;
         if(!DReadSpec(c.symbol,spec)) { reason="INVALID_SPEC"; return false; }
         DLevels(p,fill,spec.tick);
#ifdef BOTVANG_AUTHOR_PROTECTION
         double server_stop=PositionGetDouble(POSITION_SL);
         if(p.breakeven_armed&&RValid(server_stop)&&server_stop>0&&p.side*(server_stop-p.stop)>spec.tick*.1)
         { p.stop=server_stop; changed=true; }
         if(!p.breakeven_armed&&!p.partial_done&&PDefinitions[p.provider-1].stop_mode!=2)
         {
            changed=changed||!p.risk_ready||p.initial_volume!=volume||p.initial_stop!=p.stop||p.initial_target!=p.target;
            p.initial_stop=p.stop; p.initial_target=p.target; p.initial_volume=volume;
            p.risk_ready=RValid(p.stop)&&p.side*(fill-p.stop)>0;
         }
         if(!HistorySelectByPosition(id)) { reason="PROFIT_HISTORY_UNAVAILABLE"; return false; }
         for(int i=0;i<HistoryDealsTotal();i++)
         {
            ulong deal=HistoryDealGetTicket(i);
            net+=HistoryDealGetDouble(deal,DEAL_PROFIT)+HistoryDealGetDouble(deal,DEAL_COMMISSION)+
               HistoryDealGetDouble(deal,DEAL_SWAP)+HistoryDealGetDouble(deal,DEAL_FEE);
         }
         changed=changed||p.closed_net!=net; p.closed_net=net;
#endif
         p.protection_ready=PDefinitions[p.provider-1].stop_mode==2||
            (MathAbs(PositionGetDouble(POSITION_SL)-p.stop)<spec.tick*.1&&MathAbs(PositionGetDouble(POSITION_TP)-p.target)<spec.tick*.1);
         changed=changed||previous_protection!=p.protection_ready;
         return true;
      }
      if(!HistorySelect((datetime)(p.known/1000),(datetime)(TimeCurrent()+1))) { reason="HISTORY_UNAVAILABLE"; return false; }
      ulong matched=p.entry_order;
      for(int i=HistoryOrdersTotal()-1;i>=0;i--)
      {
         ulong at=HistoryOrderGetTicket(i);
         if(HistoryOrderGetString(at,ORDER_SYMBOL)!=c.symbol||(ulong)HistoryOrderGetInteger(at,ORDER_MAGIC)!=DMagic(p.provider)) continue;
         if((matched>0&&at==matched)||HistoryOrderGetString(at,ORDER_COMMENT)==DToken(p))
         { matched=at; p.entry_order=at; p.position_id=(ulong)HistoryOrderGetInteger(at,ORDER_POSITION_ID); break; }
      }
      if(p.position_id==0)
      {
         if(matched>0&&HistoryOrderSelect(matched))
         {
            long state=HistoryOrderGetInteger(matched,ORDER_STATE);
            if(state==ORDER_STATE_CANCELED||state==ORDER_STATE_REJECTED||state==ORDER_STATE_EXPIRED)
            { p.status=D_REJECTED; changed=true; settled=true; return true; }
         }
         reason="ENTRY_NOT_RECONCILED_NO_RESEND"; return false;
      }
      if(!HistorySelectByPosition(p.position_id)) { reason="POSITION_HISTORY_UNAVAILABLE"; return false; }
      double entered=0,exited=0,weighted=0;
      for(int i=0;i<HistoryDealsTotal();i++)
      {
         ulong deal=HistoryDealGetTicket(i); long type=HistoryDealGetInteger(deal,DEAL_TYPE);
         net+=HistoryDealGetDouble(deal,DEAL_PROFIT)+HistoryDealGetDouble(deal,DEAL_COMMISSION)+HistoryDealGetDouble(deal,DEAL_SWAP)+HistoryDealGetDouble(deal,DEAL_FEE);
         if(type!=DEAL_TYPE_BUY&&type!=DEAL_TYPE_SELL) continue;
         long entry=HistoryDealGetInteger(deal,DEAL_ENTRY); double volume=HistoryDealGetDouble(deal,DEAL_VOLUME);
         if(entry==DEAL_ENTRY_IN)
         {
            if((ulong)HistoryDealGetInteger(deal,DEAL_MAGIC)!=DMagic(p.provider)) { reason="FOREIGN_ENTRY_DEAL"; return false; }
            entered+=volume; weighted+=volume*HistoryDealGetDouble(deal,DEAL_PRICE);
         }
         else if(entry==DEAL_ENTRY_OUT||entry==DEAL_ENTRY_OUT_BY)
         {
            exited+=volume;
            long reason_code=HistoryDealGetInteger(deal,DEAL_REASON);
            if(reason_code==DEAL_REASON_SL) p.exit_reason=D_STOP;
            else if(reason_code==DEAL_REASON_TP) p.exit_reason=D_TARGET;
         }
         else { reason="UNEXPECTED_REVERSAL_DEAL"; return false; }
      }
      if(entered<=0||MathAbs(entered-exited)>1e-8) { reason="HISTORY_NOT_YET_SETTLED"; return false; }
      p.fill=weighted/entered; p.volume=0; p.closed_net=net; p.status=D_DONE; changed=true; settled=true; return true;
   }
};
#endif
