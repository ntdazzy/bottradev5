#ifndef WAVE3_DEMO_CENT10_TYPES_MQH
#define WAVE3_DEMO_CENT10_TYPES_MQH
#include <BotVang/Wave3/State.mqh>

#define W3_DEMO_VERSION "WAVE3-SETUP1-DEMO-5-CENT10"
// Side by side with DEMO-4-H50 (Include/BotVang/Wave3Demo, Wave3DemoExecutor) in one MT5
// data folder: own names, own data folder Wave3\demo\<version>, own execution.lock.
// Both runtimes take the same global lock Wave3\forward\XAUUSDm.owner (Wave3/State.mqh),
// so H50 and CENT10 can never run at the same time.
// Owner cap: RiskPercent above this is rejected everywhere it is used.
const double W3_DEMO_MAX_RISK_PERCENT=10.0;
const ulong W3_DEMO_MAGIC=520301;
const int W3_DEMO_MAX_RETRIES=3;
// Production stays XAUUSDm. Only the explicitly controlled SCRIPT can select BTC.
string W3_DEMO_SYMBOL=W3_SYMBOL;
bool W3DemoSelectTestSymbol(const string symbol)
  {
   if(symbol==W3_SYMBOL){W3_DEMO_SYMBOL=symbol;return true;}
   string name=MQLInfoString(MQL_PROGRAM_NAME);
   if(symbol!="BTCUSDm" || MQLInfoInteger(MQL_PROGRAM_TYPE)!=PROGRAM_SCRIPT ||
      (name!="Wave3DemoCent10LiveCase" && name!="Wave3DemoCent10LiveProbe")) return false;
   W3_DEMO_SYMBOL=symbol;return true;
  }
bool W3DemoSymbolAllowed()
  { return W3_DEMO_SYMBOL==W3_SYMBOL || (W3_DEMO_SYMBOL=="BTCUSDm" && MQLInfoInteger(MQL_PROGRAM_TYPE)==PROGRAM_SCRIPT && MQLInfoString(MQL_PROGRAM_NAME)=="Wave3DemoCent10LiveCase"); }
enum W3ExecutionMode { EXEC_OBSERVE_ONLY=0, EXEC_DEMO_AUTO=1 };
enum W3ActionKind { ACT_NONE=0, ACT_ENTRY=1, ACT_PARTIAL=2, ACT_STOP=3, ACT_EXIT=4 };

struct W3DemoSpec
  {
   double point,tick_size,tick_value_loss,min_volume,max_volume,volume_step,volume_limit;
   int digits,stops_level,freeze_level;
   long trade_mode,execution_mode,filling_flags,order_flags;
  };
struct W3DemoPosition
  {
   bool exists,history_ok,foreign_deal;
   ulong ticket,identifier,entry_order,entry_deal,last_deal,last_exit_order;
   int side,xau_positions,xau_orders,owned_positions;
   long fill_ms,last_entry_ms,last_exit_ms,last_exit_reason;
   double entry,sl,tp,volume,entry_volume,exit_volume,partial_volume,managed_exit_volume,exit_price_weighted,last_exit_price,last_exit_volume,net_money;
   double partial_request_weighted;
   bool partial_request_known;
   bool last_exit_managed; // the latest exit deal is ours and is a managed close (token-X comment or a recorded exit order)
   string comment;
  };
struct W3DemoState
  {
   string account_key,signal_id,token,status,blocked_reason,last_signal_id,last_pivot_id,execution_issue;
   bool active,partial_done,blocked;
   bool whole; // false = H50 split; true = one broker step closed 100% at +2R
   int side,partial_attempts,stop_attempts,exit_attempts,target_attempts;
   ulong position_id,position_ticket,entry_order,last_deal,action_order;
   ulong partial_orders[3];
   double partial_request_prices[3];
   ulong exit_orders[3];
   long fill_ms,fill_complete_ms,deadline_ms,first_timeout_quote_ms,hit1_ms,hit2_ms,runner_ms,release_ms,next_retry_ms;
   double entry,initial_sl,broker_sl,desired_sl,risk_price,initial_volume,runner_volume,risk_money,requested_entry;
   W3ActionKind pending;
   long pending_ms;
   double pending_volume,pending_price,pending_sl,before_volume;
   string pending_reason;
   long action_sequence;
  };
struct W3DemoAction
  {
   W3ActionKind kind;
   string reason,signal_id;
   int side;
   double volume,price,sl;
   long trigger_ms;
  };

void W3DemoReset(W3DemoState &state)
  { ZeroMemory(state);state.status="FLAT";state.hit1_ms=-1;state.hit2_ms=-1;state.runner_ms=-1;state.release_ms=-1;state.pending=ACT_NONE; }
void W3NoAction(W3DemoAction &action) { ZeroMemory(action);action.kind=ACT_NONE; }
string W3ModeName(const W3ExecutionMode mode) { return mode==EXEC_DEMO_AUTO?"DEMO_AUTO":"OBSERVE_ONLY"; }
string W3ActionName(const W3ActionKind kind)
  { return kind==ACT_ENTRY?"ENTRY":kind==ACT_PARTIAL?"PARTIAL":kind==ACT_STOP?"STOP_MODIFY":kind==ACT_EXIT?"EXIT":"NONE"; }
string W3HashText(const string value)
  {
   uchar bytes[],key[],digest[];StringToCharArray(value,bytes,0,WHOLE_ARRAY,CP_UTF8);
   if(ArraySize(bytes)>0) ArrayResize(bytes,ArraySize(bytes)-1);
   if(CryptEncode(CRYPT_HASH_SHA256,bytes,key,digest)<=0) return "";
   string hash="";for(int i=0;i<ArraySize(digest);i++) hash+=StringFormat("%02x",(int)digest[i]);return hash;
  }
string W3AccountKey()
  {
   // Raw account login is never persisted or logged.
   return W3HashText((string)AccountInfoInteger(ACCOUNT_LOGIN)+"|"+AccountInfoString(ACCOUNT_SERVER));
  }
bool W3DemoPermission(const W3ExecutionMode mode,const long account_mode)
  { return mode==EXEC_DEMO_AUTO && account_mode==ACCOUNT_TRADE_MODE_DEMO; }
string W3DemoAccountReason(const long account_mode)
  { return account_mode==ACCOUNT_TRADE_MODE_DEMO?"":"ACCOUNT_NOT_DEMO"; }
long W3DemoNow() { return (long)(MQLInfoInteger(MQL_TESTER)?TimeCurrent():TimeGMT())*1000; }
#endif
