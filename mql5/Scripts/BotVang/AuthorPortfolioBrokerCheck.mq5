#property strict
#include <BotVang/AuthorPortfolio/Contract.mqh>
input string InpRun="";
input bool InpCloseTerminal=true;

// Only this script replaces terminal APIs. The production broker body is included unchanged.
struct TestPosition { ulong ticket,id,magic; int side; double volume,price,sl,tp; string comment; };
struct TestOrder { ulong ticket,position,magic; int state; string comment; };
struct TestDeal { ulong ticket,position,order,magic; int type,entry,reason; long at; double volume,price,profit,commission,swap,fee; };
TestPosition positions[3]; TestOrder history_orders[4],active_orders[4]; TestDeal deals[8];
int position_count=0,position_selected=-1,history_order_count=0,active_order_count=0,active_selected=-1,deal_count=0;
bool connected=true,history_ok=true,position_history_ok=true,check_ok=true,send_ok=true;
uint send_code=TRADE_RETCODE_DONE,check_code=0;
int sends=0,checks=0,passed=0,failed=0,output=INVALID_HANDLE;
MqlTradeRequest last_request;
const long fixture_time=1791676800000;

long TestTerminalInfoInteger(const ENUM_TERMINAL_INFO_INTEGER key)
{
#ifdef BOTVANG_AUTHOR_PROTECTION
   if(key==TERMINAL_SCREEN_DPI) return TerminalInfoInteger(key);
#endif
   return key==TERMINAL_CONNECTED?(long)connected:1;
}
int TestMQLInfoInteger(const ENUM_MQL_INFO_INTEGER key) { return key==MQL_TESTER?0:1; }
long TestAccountInfoInteger(const ENUM_ACCOUNT_INFO_INTEGER key)
{
   if(key==ACCOUNT_LOGIN) return 12346162;
   if(key==ACCOUNT_TRADE_MODE) return ACCOUNT_TRADE_MODE_DEMO;
   if(key==ACCOUNT_MARGIN_MODE) return ACCOUNT_MARGIN_MODE_RETAIL_HEDGING;
   return 1;
}
string TestAccountInfoString(const ENUM_ACCOUNT_INFO_STRING key) { return "TEST_SERVER"; }
double TestSymbolInfoDouble(const string symbol,const ENUM_SYMBOL_INFO_DOUBLE key)
{
   if(key==SYMBOL_VOLUME_MAX) return 100;
   if(key==SYMBOL_VOLUME_STEP||key==SYMBOL_VOLUME_MIN) return .001;
   return .01;
}
long TestSymbolInfoInteger(const string symbol,const ENUM_SYMBOL_INFO_INTEGER key)
{
   if(key==SYMBOL_DIGITS) return 2;
   if(key==SYMBOL_TRADE_STOPS_LEVEL) return 0;
   if(key==SYMBOL_FILLING_MODE) return SYMBOL_FILLING_FOK;
   if(key==SYMBOL_TRADE_EXEMODE) return SYMBOL_TRADE_EXECUTION_MARKET;
   if(key==SYMBOL_TRADE_MODE) return SYMBOL_TRADE_MODE_FULL;
   if(key==SYMBOL_ORDER_MODE) return SYMBOL_ORDER_MARKET|SYMBOL_ORDER_SL|SYMBOL_ORDER_TP;
   return 0;
}
int TestPositionsTotal(void) { return position_count; }
ulong TestPositionGetTicket(const int i)
{ position_selected=i>=0&&i<position_count?i:-1; return position_selected>=0?positions[i].ticket:0; }
bool TestPositionSelectByTicket(const ulong ticket)
{ for(int i=0;i<position_count;i++) if(positions[i].ticket==ticket) { position_selected=i; return true; } return false; }
long TestPositionGetInteger(const ENUM_POSITION_PROPERTY_INTEGER key)
{
   if(position_selected<0) return 0; TestPosition p=positions[position_selected];
   if(key==POSITION_IDENTIFIER) return (long)p.id;
   if(key==POSITION_MAGIC) return (long)p.magic;
   return p.side==1?POSITION_TYPE_BUY:POSITION_TYPE_SELL;
}
double TestPositionGetDouble(const ENUM_POSITION_PROPERTY_DOUBLE key)
{
   if(position_selected<0) return 0; TestPosition p=positions[position_selected];
   if(key==POSITION_VOLUME) return p.volume;
   if(key==POSITION_PRICE_OPEN) return p.price;
   if(key==POSITION_SL) return p.sl;
   if(key==POSITION_TP) return p.tp;
   return 0;
}
string TestPositionGetString(const ENUM_POSITION_PROPERTY_STRING key)
{ return key==POSITION_SYMBOL?_Symbol:position_selected>=0?positions[position_selected].comment:""; }
int TestOrdersTotal(void) { return active_order_count; }
ulong TestOrderGetTicket(const int i)
{ active_selected=i>=0&&i<active_order_count?i:-1; return active_selected>=0?active_orders[i].ticket:0; }
long TestOrderGetInteger(const ENUM_ORDER_PROPERTY_INTEGER key)
{
   if(active_selected<0) return 0; TestOrder o=active_orders[active_selected];
   if(key==ORDER_MAGIC) return (long)o.magic;
   if(key==ORDER_POSITION_ID) return (long)o.position;
   return o.state;
}
string TestOrderGetString(const ENUM_ORDER_PROPERTY_STRING key)
{ return key==ORDER_SYMBOL?_Symbol:active_selected>=0?active_orders[active_selected].comment:""; }
bool TestHistorySelect(const datetime from,const datetime to) { return history_ok; }
bool TestHistorySelectByPosition(const ulong id) { return position_history_ok; }
int TestHistoryOrdersTotal(void) { return history_order_count; }
ulong TestHistoryOrderGetTicket(const int i) { return i>=0&&i<history_order_count?history_orders[i].ticket:0; }
bool TestHistoryOrderSelect(const ulong ticket)
{ for(int i=0;i<history_order_count;i++) if(history_orders[i].ticket==ticket) return true; return false; }
long TestHistoryOrderGetInteger(const ulong ticket,const ENUM_ORDER_PROPERTY_INTEGER key)
{
   for(int i=0;i<history_order_count;i++) if(history_orders[i].ticket==ticket)
   {
      if(key==ORDER_MAGIC) return (long)history_orders[i].magic;
      if(key==ORDER_POSITION_ID) return (long)history_orders[i].position;
      return history_orders[i].state;
   }
   return 0;
}
string TestHistoryOrderGetString(const ulong ticket,const ENUM_ORDER_PROPERTY_STRING key)
{
   for(int i=0;i<history_order_count;i++) if(history_orders[i].ticket==ticket)
      return key==ORDER_SYMBOL?_Symbol:history_orders[i].comment;
   return "";
}
int TestHistoryDealsTotal(void) { return deal_count; }
ulong TestHistoryDealGetTicket(const int i) { return i>=0&&i<deal_count?deals[i].ticket:0; }
long TestHistoryDealGetInteger(const ulong ticket,const ENUM_DEAL_PROPERTY_INTEGER key)
{
   for(int i=0;i<deal_count;i++) if(deals[i].ticket==ticket)
   {
      TestDeal d=deals[i];
      if(key==DEAL_ORDER) return (long)d.order;
      if(key==DEAL_MAGIC) return (long)d.magic;
      if(key==DEAL_TIME_MSC) return d.at;
      if(key==DEAL_ENTRY) return d.entry;
      if(key==DEAL_TYPE) return d.type;
      if(key==DEAL_REASON) return d.reason;
   }
   return 0;
}
double TestHistoryDealGetDouble(const ulong ticket,const ENUM_DEAL_PROPERTY_DOUBLE key)
{
   for(int i=0;i<deal_count;i++) if(deals[i].ticket==ticket)
   {
      TestDeal d=deals[i];
      if(key==DEAL_VOLUME) return d.volume;
      if(key==DEAL_PRICE) return d.price;
      if(key==DEAL_PROFIT) return d.profit;
      if(key==DEAL_COMMISSION) return d.commission;
      if(key==DEAL_SWAP) return d.swap;
      if(key==DEAL_FEE) return d.fee;
   }
   return 0;
}
datetime TestTimeCurrent(void) { return (datetime)(fixture_time/1000+60); }
bool TestOrderCheck(const MqlTradeRequest &request,MqlTradeCheckResult &result)
{ checks++; ZeroMemory(result); result.retcode=check_code; return check_ok; }
bool TestOrderSend(const MqlTradeRequest &request,MqlTradeResult &result)
{ sends++; last_request=request; ZeroMemory(result); result.retcode=send_code; result.order=501; result.deal=701; return send_ok; }

#define TerminalInfoInteger TestTerminalInfoInteger
#define MQLInfoInteger TestMQLInfoInteger
#define AccountInfoInteger TestAccountInfoInteger
#define AccountInfoString TestAccountInfoString
#define SymbolInfoDouble TestSymbolInfoDouble
#define SymbolInfoInteger TestSymbolInfoInteger
#define PositionsTotal TestPositionsTotal
#define PositionGetTicket TestPositionGetTicket
#define PositionSelectByTicket TestPositionSelectByTicket
#define PositionGetInteger TestPositionGetInteger
#define PositionGetDouble TestPositionGetDouble
#define PositionGetString TestPositionGetString
#define OrdersTotal TestOrdersTotal
#define OrderGetTicket TestOrderGetTicket
#define OrderGetInteger TestOrderGetInteger
#define OrderGetString TestOrderGetString
#define HistorySelect TestHistorySelect
#define HistorySelectByPosition TestHistorySelectByPosition
#define HistoryOrdersTotal TestHistoryOrdersTotal
#define HistoryOrderGetTicket TestHistoryOrderGetTicket
#define HistoryOrderSelect TestHistoryOrderSelect
#define HistoryOrderGetInteger TestHistoryOrderGetInteger
#define HistoryOrderGetString TestHistoryOrderGetString
#define HistoryDealsTotal TestHistoryDealsTotal
#define HistoryDealGetTicket TestHistoryDealGetTicket
#define HistoryDealGetInteger TestHistoryDealGetInteger
#define HistoryDealGetDouble TestHistoryDealGetDouble
#define TimeCurrent TestTimeCurrent
#define OrderCheck TestOrderCheck
#define OrderSend TestOrderSend
#include <BotVang/AuthorPortfolio/Broker.mqh>

void Check(const bool ok,const string name)
{
   if(ok) passed++; else { failed++; PrintFormat("[PORTFOLIO_BROKER_CHECK] event=FAIL case=%s",name); }
   FileWrite(output,name,(int)ok);
}
bool Near(const double a,const double b) { return MathAbs(a-b)<1e-9; }
void ResetFixture(void)
{
   ZeroMemory(positions); ZeroMemory(history_orders); ZeroMemory(active_orders); ZeroMemory(deals); ZeroMemory(last_request);
   position_count=history_order_count=active_order_count=deal_count=sends=checks=0; position_selected=active_selected=-1;
   connected=history_ok=position_history_ok=check_ok=send_ok=true; send_code=TRADE_RETCODE_DONE; check_code=0;
}
DConfig Config(void)
{
   DConfig c; ZeroMemory(c); c.mode=0; c.symbol=_Symbol; c.last4=6162; c.lot=.01; c.start_balance=809.66;
   c.account_key=DHash("12346162|TEST_SERVER"); c.enabled=true; return c;
}
DPlan Plan(const int provider=1,const int side=1)
{
   DPlan p; ZeroMemory(p); p.provider=provider; p.side=side; p.status=D_ENTERING; p.known=fixture_time;
   p.request_ms=fixture_time; p.volume=.01; p.source_entry=100; p.atr=2; p.fill=EMPTY_VALUE;
   p.stop=PDefinitions[provider-1].stop_mode==2?EMPTY_VALUE:side==1?95:105; p.target=side==1?110:90;
   DLevels(p,side==1?101:100,.01); p.fill=EMPTY_VALUE; return p;
}
MqlTick Quote(void)
{ MqlTick q; ZeroMemory(q); q.time_msc=fixture_time; q.bid=100; q.ask=101; return q; }
void Position(const DPlan &p,const double volume=.01)
{
   position_count=1; positions[0].ticket=900; positions[0].id=777; positions[0].magic=DMagic(p.provider);
   positions[0].side=p.side; positions[0].volume=volume; positions[0].price=101.37; positions[0].comment=DToken(p);
}
void History(const DPlan &p,const bool closed=false)
{
   history_order_count=1; history_orders[0].ticket=501; history_orders[0].position=777;
   history_orders[0].magic=DMagic(p.provider); history_orders[0].state=ORDER_STATE_FILLED; history_orders[0].comment=DToken(p);
   deal_count=closed?2:1;
   deals[0].ticket=701; deals[0].position=777; deals[0].order=501; deals[0].magic=DMagic(p.provider);
   deals[0].type=DEAL_TYPE_BUY; deals[0].entry=DEAL_ENTRY_IN; deals[0].at=fixture_time;
   deals[0].volume=.01; deals[0].price=101.37; deals[0].commission=-.07;
   if(closed)
   {
      deals[1]=deals[0]; deals[1].ticket=702; deals[1].order=502; deals[1].type=DEAL_TYPE_SELL;
      deals[1].entry=DEAL_ENTRY_OUT; deals[1].at=fixture_time+1000; deals[1].price=104;
      deals[1].profit=2.5; deals[1].commission=-.08; deals[1].swap=-.02; deals[1].fee=-.01; deals[1].reason=DEAL_REASON_TP;
   }
}
void Sending(void)
{
   ResetFixture(); DBroker broker; DConfig c=Config(); DPlan p=Plan(); MqlTick q=Quote(); MqlTradeResult r; string why;
   Check(broker.Send(c,p,0,q,r,why)==D_ACCEPTED&&sends==1,"entry_submits_once");
   Check(last_request.type==ORDER_TYPE_BUY&&Near(last_request.price,q.ask)&&Near(last_request.volume,.01),"buy_ask_fixed_lot");
   Check(last_request.sl==0&&last_request.tp==0,"fill_derived_levels_not_posted_before_fill");
   p=Plan(9,-1); Check(broker.Send(c,p,0,q,r,why)==D_ACCEPTED,"sell_original_stop_entry");
   Check(last_request.type==ORDER_TYPE_SELL&&Near(last_request.price,q.bid)&&Near(last_request.sl,105)&&last_request.tp==0,"sell_bid_authored_stop_preserved");
   p=Plan(19); Check(broker.Send(c,p,0,q,r,why)==D_ACCEPTED&&last_request.sl==0&&last_request.tp==0,"no_stop_source_no_invented_levels");
   c.enabled=false; int before=sends; Check(broker.Send(c,p,0,q,r,why)==D_NO_SEND&&sends==before,"disabled_never_calls_send"); c.enabled=true;
   c.last4=6616; Check(broker.Send(c,p,0,q,r,why)==D_NO_SEND&&sends==before,"wrong_account_never_calls_send"); c.last4=6162;
   p=Plan(6); Check(broker.Send(c,p,0,q,r,why)==D_NO_SEND&&sends==before,"wrong_asset_provider_never_calls_send");
   p=Plan(); p.known=q.time_msc+1; Check(broker.Send(c,p,0,q,r,why)==D_NO_SEND&&sends==before,"future_signal_never_calls_send");
   p=Plan(); q.bid=110; q.ask=111; Check(broker.Send(c,p,0,q,r,why)==D_NO_SEND&&sends==before,"crossed_target_never_calls_send"); q=Quote();
   p.status=D_OPEN; p.ticket=900; p.position_id=777; Position(p,.004);
   Check(broker.Send(c,p,2,q,r,why)==D_ACCEPTED&&Near(last_request.volume,.004)&&last_request.position==900,"close_exact_remaining_owned_volume");
   Check(last_request.type==ORDER_TYPE_SELL&&Near(last_request.price,q.bid),"buy_exit_at_bid");
   positions[0].magic=1; before=sends;
   Check(broker.Send(c,p,2,q,r,why)==D_NO_SEND&&sends==before,"foreign_position_never_closed");
   ResetFixture(); DBroker rejected; p=Plan(); check_ok=false; check_code=TRADE_RETCODE_NO_MONEY;
   Check(rejected.Send(c,p,0,q,r,why)==D_NO_SEND&&sends==0&&r.retcode==TRADE_RETCODE_NO_MONEY,"failed_order_check_never_sends");
   ResetFixture(); DBroker uncertain; send_ok=false; send_code=TRADE_RETCODE_TIMEOUT;
   Check(uncertain.Send(c,p,0,q,r,why)==D_UNCERTAIN&&sends==1,"timeout_reported_uncertain_not_filled");
   ResetFixture(); DBroker partial; send_code=TRADE_RETCODE_DONE_PARTIAL;
   Check(partial.Send(c,p,0,q,r,why)==D_ACCEPTED&&p.fill==EMPTY_VALUE&&p.status==D_ENTERING,"partial_reply_is_not_assumed_position");
}
void Reconciliation(void)
{
   ResetFixture(); DBroker broker; DConfig c=Config(); DPlan p=Plan(); bool changed,settled; double net; string why;
   Position(p,.004);
   Check(broker.Snapshot(c,p,changed,settled,net,why)&&changed&&!settled&&p.status==D_OPEN&&Near(p.volume,.004),"partial_entry_tracks_actual_volume");
   Check(Near(p.fill,101.37)&&Near(p.stop,99.37)&&Near(p.target,107.37)&&!p.protection_ready,"levels_recomputed_from_actual_fill");
   positions[0].sl=99.37; positions[0].tp=107.37;
   Check(broker.Snapshot(c,p,changed,settled,net,why)&&changed&&p.protection_ready,"protection_confirmed_from_position");
   Check(broker.Snapshot(c,p,changed,settled,net,why)&&!changed,"unchanged_position_no_state_change");
   positions[0].sl=0;
   Check(broker.Snapshot(c,p,changed,settled,net,why)&&changed&&!p.protection_ready,"removed_server_stop_detected");
   connected=false; Check(!broker.Snapshot(c,p,changed,settled,net,why)&&why=="NO_CONNECTION","disconnect_not_flat_account"); connected=true;
   positions[0].side=-1; Check(!broker.Snapshot(c,p,changed,settled,net,why)&&why=="POSITION_SIDE_CHANGED","wrong_side_refused");
   positions[0].side=1; positions[0].magic=1;
   Check(!broker.Snapshot(c,p,changed,settled,net,why)&&why=="FOREIGN_POSITION","owned_id_with_foreign_magic_refused");
   ResetFixture(); p=Plan(); Position(p); positions[1]=positions[0]; positions[1].ticket=901; position_count=2;
   Check(!broker.Snapshot(c,p,changed,settled,net,why)&&why=="DUPLICATE_BROKER_POSITIONS","duplicate_token_positions_refused");
   ResetFixture(); p=Plan(); p.entry_order=501; History(p,true);
   Check(broker.Snapshot(c,p,changed,settled,net,why)&&settled&&p.status==D_DONE&&Near(net,2.32)&&Near(p.closed_net,2.32),"settlement_includes_all_broker_costs");
   Check(p.exit_reason==D_TARGET&&Near(p.fill,101.37)&&p.volume==0,"closed_target_reason_and_fill_preserved");
   ResetFixture(); p=Plan(); p.entry_order=501; History(p); history_ok=false;
   Check(!broker.Snapshot(c,p,changed,settled,net,why)&&p.status==D_ENTERING,"unavailable_history_not_fake_settlement");
   ResetFixture(); p=Plan(); p.entry_order=501; Position(p); History(p); positions[0].comment="broker adjusted comment";
   Check(broker.Snapshot(c,p,changed,settled,net,why)&&p.status==D_OPEN&&p.position_id==777,"known_order_survives_broker_comment_change");
   ResetFixture(); p=Plan(); p.entry_order=501; Position(p); History(p); positions[0].comment="broker adjusted comment"; history_orders[0].magic=1;
   Check(!broker.Snapshot(c,p,changed,settled,net,why),"foreign_known_order_cannot_bind_position");
   ResetFixture(); p=Plan(); p.status=D_EXITING; p.position_id=777; p.ticket=900; p.fill=101.37;
   p.exit_sent_volume=.01; p.action_order=502; p.action_number=1; Position(p,.006); History(p,true); deals[1].volume=.004;
   active_order_count=1; active_orders[0].ticket=502; active_orders[0].position=777; active_orders[0].magic=DMagic(p.provider);
   active_orders[0].state=ORDER_STATE_PARTIAL; active_orders[0].comment=DCloseToken(p);
   Check(!broker.Snapshot(c,p,changed,settled,net,why)&&p.status==D_EXITING,"partially_filled_close_still_active_not_resubmitted");
   p.action_order=0; p.action_deal=702;
   Check(!broker.Snapshot(c,p,changed,settled,net,why)&&p.status==D_EXITING,"active_close_found_by_unique_token_when_order_reply_missing");
   p.action_order=502; active_orders[0].comment="broker adjusted close comment";
   Check(!broker.Snapshot(c,p,changed,settled,net,why)&&p.status==D_EXITING,"active_close_found_by_order_when_comment_changed");
   active_order_count=0;
   Check(broker.Snapshot(c,p,changed,settled,net,why)&&p.status==D_OPEN&&Near(p.volume,.006),"terminal_partial_close_reconciles_remaining_volume");
   ResetFixture(); p=Plan(); p.status=D_EXITING; p.position_id=777; p.ticket=900; p.fill=101.37; p.exit_sent_volume=.01; p.action_order=502;
   Position(p); History(p,true);
   Check(!broker.Snapshot(c,p,changed,settled,net,why)&&p.status==D_EXITING,"stale_position_after_close_not_resubmitted");
   ResetFixture(); p=Plan(); Position(p); p.status=D_OPEN; p.position_id=777; p.ticket=900; p.fill=101.37;
   positions[0].ticket=901;
   Check(broker.Snapshot(c,p,changed,settled,net,why)&&changed&&p.ticket==901&&p.position_id==777,"changed_position_ticket_keeps_permanent_identity");
   ResetFixture(); p=Plan(); p.entry_order=501; History(p,true); deals[1].reason=DEAL_REASON_SL;
   Check(broker.Snapshot(c,p,changed,settled,net,why)&&settled&&p.exit_reason==D_STOP,"server_stop_reason_preserved");
   ResetFixture(); p=Plan(); p.entry_order=501; History(p,true); deals[1].entry=DEAL_ENTRY_OUT_BY;
   Check(broker.Snapshot(c,p,changed,settled,net,why)&&settled&&p.status==D_DONE,"close_by_settles_owned_position");
   ResetFixture(); p=Plan(); p.entry_order=501; History(p,true); deals[1].volume=.005;
   Check(!broker.Snapshot(c,p,changed,settled,net,why)&&!settled,"incomplete_deal_history_not_counted_closed");
   ResetFixture(); p=Plan(); p.entry_order=501; History(p,true); deals[0].magic=1;
   Check(!broker.Snapshot(c,p,changed,settled,net,why)&&why=="FOREIGN_ENTRY_DEAL","foreign_entry_deal_refused");
   ResetFixture(); p=Plan(); p.entry_order=501; History(p); history_orders[0].position=0; history_orders[0].state=ORDER_STATE_REJECTED; deal_count=0;
   Check(broker.Snapshot(c,p,changed,settled,net,why)&&p.status==D_REJECTED,"server_rejected_entry_never_resent");
   Check(sends==0,"snapshots_never_submit_orders");
}
void OnStart(void)
{
   if(!DSafeName(InpRun)) { if(InpCloseTerminal) TerminalClose(1); return; }
   string root="ResearchSignals\\portfolio126\\checks\\"+InpRun+"\\";
   if(FileIsExist(root+"result.csv",FILE_COMMON)) { if(InpCloseTerminal) TerminalClose(1); return; }
   output=FileOpen(root+"cases.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8);
   if(output==INVALID_HANDLE) { if(InpCloseTerminal) TerminalClose(1); return; }
   FileWrite(output,"case","passed"); PInitCatalogue(); Sending(); Reconciliation(); FileFlush(output); FileClose(output);
   int f=FileOpen(root+"result.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8);
   if(f!=INVALID_HANDLE) { FileWrite(f,"pass","fail","authority"); FileWrite(f,passed,failed,"FAKE_BROKER_APIS_NO_REAL_ORDERS"); FileFlush(f); FileClose(f); }
   else failed++;
   PrintFormat("[PORTFOLIO_BROKER_CHECK] event=TOTAL pass=%d fail=%d",passed,failed);
   if(InpCloseTerminal) TerminalClose(failed==0?0:1);
}
