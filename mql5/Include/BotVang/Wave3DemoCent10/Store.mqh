#ifndef WAVE3_DEMO_CENT10_STORE_MQH
#define WAVE3_DEMO_CENT10_STORE_MQH
#include "Journal.mqh"

string W3DemoRead(const string path)
  {
   int f=FileOpen(path,FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,0,CP_UTF8);
   if(f==INVALID_HANDLE) return "";string result="";while(!FileIsEnding(f)) result+=FileReadString(f);FileClose(f);return result;
  }
// Live JSON files (state, health, metadata) are replaced as write-tmp + FileMove. Windows
// refuses to replace a file that another process (a monitor, a launcher) has open at that
// moment, so the move is retried before the caller is marked unhealthy. Worst case
// (W3_DEMO_MOVE_TRIES-1) x W3_DEMO_MOVE_WAIT_MS of waiting; tries = moves made.
const int W3_DEMO_MOVE_TRIES=5;
const int W3_DEMO_MOVE_WAIT_MS=100;
#ifdef W3_DEMO_TEST
int w3_test_replace_calls=0; // tests check that every live JSON writer goes through W3DemoReplaceFile
#endif
bool W3DemoReplaceFile(const string tmp,const string target,int &tries)
  {
#ifdef W3_DEMO_TEST
   w3_test_replace_calls++;
#endif
   int error=0;
   for(tries=1;tries<=W3_DEMO_MOVE_TRIES;tries++)
     {
      if(tries>1) Sleep(W3_DEMO_MOVE_WAIT_MS);
      ResetLastError();
      if(FileMove(tmp,FILE_COMMON,target,FILE_COMMON|FILE_REWRITE))
        {
         if(tries>1) PrintFormat("[WAVE3_DEMO][FILE_REPLACE_RETRY] %s replaced on try %d (error before: %d)",target,tries,error);
         return true;
        }
      error=GetLastError();
     }
   tries=W3_DEMO_MOVE_TRIES;
   PrintFormat("[WAVE3_DEMO][FILE_REPLACE_FAILED] %s error=%d tries=%d",target,error,tries);
   return false;
  }
string W3DemoString(const string key,const string value)
  { string text=value;StringReplace(text,"\\","\\\\");StringReplace(text,"\"","\\\"");return ",\""+key+"\":\""+text+"\""; }
string W3DemoNumber(const string key,const double value) { return ",\""+key+"\":"+W3N(value); }
string W3DemoLong(const string key,const long value) { return ",\""+key+"\":"+(string)value; }

class W3DemoStore
  {
private:
   int m_lock;
public:
   string folder;
   bool healthy,restored;
   W3DemoStore(){m_lock=INVALID_HANDLE;healthy=true;restored=false;}
   bool Open(const string path,const string account_key,W3DemoState &s)
     {
      folder=path;healthy=true;FolderCreate(folder,FILE_COMMON);
      m_lock=FileOpen(folder+"\\execution.lock",FILE_READ|FILE_WRITE|FILE_BIN|FILE_COMMON);
      if(m_lock==INVALID_HANDLE){healthy=false;return false;}
      bool exists=FileIsExist(folder+"\\execution_state.json",FILE_COMMON);
      if(!exists)
        {
         if(FileIsExist(folder+"\\execution.csv",FILE_COMMON)){healthy=false;return false;}
         W3DemoReset(s);s.account_key=account_key;restored=false;return Save(s);
        }
      string json=W3DemoRead(folder+"\\execution_state.json");
      int digest_at=StringFind(json,",\"payload_sha256\":");
      if(digest_at<0 || W3JsonField(json,"payload_sha256")!=W3HashText(StringSubstr(json,0,digest_at)))
        {healthy=false;Print("[WAVE3_DEMO][STATE_CHECKSUM_FAILED]");return false;}
      if(W3JsonField(json,"version")!=W3_DEMO_VERSION || W3JsonField(json,"complete")!="true" || W3JsonField(json,"account_key")!=account_key || W3JsonField(json,"symbol")!=W3_DEMO_SYMBOL)
        {healthy=false;return false;}
      W3DemoReset(s);s.account_key=account_key;
      s.signal_id=W3JsonField(json,"signal_id");s.token=W3JsonField(json,"token");s.status=W3JsonField(json,"status");s.blocked_reason=W3JsonField(json,"blocked_reason");s.last_signal_id=W3JsonField(json,"last_signal_id");s.last_pivot_id=W3JsonField(json,"last_pivot_id");
       s.execution_issue=W3JsonField(json,"execution_issue");
      s.active=W3JsonField(json,"active")=="1";s.partial_done=W3JsonField(json,"partial_done")=="1";s.blocked=W3JsonField(json,"blocked")=="1";
      s.side=(int)StringToInteger(W3JsonField(json,"side"));s.partial_attempts=(int)StringToInteger(W3JsonField(json,"partial_attempts"));s.stop_attempts=(int)StringToInteger(W3JsonField(json,"stop_attempts"));s.exit_attempts=(int)StringToInteger(W3JsonField(json,"exit_attempts"));
      s.position_id=(ulong)StringToInteger(W3JsonField(json,"position_id"));s.position_ticket=(ulong)StringToInteger(W3JsonField(json,"position_ticket"));s.entry_order=(ulong)StringToInteger(W3JsonField(json,"entry_order"));s.last_deal=(ulong)StringToInteger(W3JsonField(json,"last_deal"));s.action_order=(ulong)StringToInteger(W3JsonField(json,"action_order"));
      s.fill_ms=StringToInteger(W3JsonField(json,"fill_ms"));s.deadline_ms=StringToInteger(W3JsonField(json,"deadline_ms"));s.hit1_ms=StringToInteger(W3JsonField(json,"hit1_ms"));s.hit2_ms=StringToInteger(W3JsonField(json,"hit2_ms"));s.runner_ms=StringToInteger(W3JsonField(json,"runner_ms"));s.release_ms=StringToInteger(W3JsonField(json,"release_ms"));s.next_retry_ms=StringToInteger(W3JsonField(json,"next_retry_ms"));
      s.fill_complete_ms=StringToInteger(W3JsonField(json,"fill_complete_ms"));
      s.first_timeout_quote_ms=StringToInteger(W3JsonField(json,"first_timeout_quote_ms"));
      s.entry=StringToDouble(W3JsonField(json,"entry"));s.initial_sl=StringToDouble(W3JsonField(json,"initial_sl"));s.broker_sl=StringToDouble(W3JsonField(json,"broker_sl"));s.desired_sl=StringToDouble(W3JsonField(json,"desired_sl"));s.risk_price=StringToDouble(W3JsonField(json,"risk_price"));
      s.initial_volume=StringToDouble(W3JsonField(json,"initial_volume"));s.runner_volume=StringToDouble(W3JsonField(json,"runner_volume"));s.risk_money=StringToDouble(W3JsonField(json,"risk_money"));s.requested_entry=StringToDouble(W3JsonField(json,"requested_entry"));
      s.pending=(W3ActionKind)StringToInteger(W3JsonField(json,"pending"));s.pending_ms=StringToInteger(W3JsonField(json,"pending_ms"));s.pending_volume=StringToDouble(W3JsonField(json,"pending_volume"));s.pending_sl=StringToDouble(W3JsonField(json,"pending_sl"));s.before_volume=StringToDouble(W3JsonField(json,"before_volume"));
      s.pending_reason=W3JsonField(json,"pending_reason");s.action_sequence=StringToInteger(W3JsonField(json,"action_sequence"));
      s.pending_price=StringToDouble(W3JsonField(json,"pending_price"));
       for(int i=0;i<3;i++)
         {s.partial_orders[i]=(ulong)StringToInteger(W3JsonField(json,"partial_order_"+(string)i));s.partial_request_prices[i]=StringToDouble(W3JsonField(json,"partial_request_price_"+(string)i));}
      for(int i=0;i<3;i++) s.exit_orders[i]=(ulong)StringToInteger(W3JsonField(json,"exit_order_"+(string)i));
      if(s.active && (s.position_id==0 || s.fill_ms<=0 || s.deadline_ms!=s.fill_ms+86400000 || (s.risk_price<=0 && s.status!="CRITICAL_PROTECTION") || s.initial_volume<=0)){healthy=false;return false;}
      // Management mode is explicit: a WHOLE position never has a runner or a partial;
      // an H50 runner is exactly half of the fill (protective fills keep runner 0).
      string whole=W3JsonField(json,"whole"),target=W3JsonField(json,"target_attempts");
      s.whole=whole=="1";s.target_attempts=(int)StringToInteger(target);
      if((whole!="0" && whole!="1") || target=="" || s.target_attempts<0 || s.target_attempts>W3_DEMO_MAX_RETRIES || (!s.whole && s.target_attempts!=0) ||
         (s.active && s.whole && (s.runner_volume!=0 || s.partial_done)) ||
         (s.active && !s.whole && s.runner_volume>0 && MathAbs(2*s.runner_volume-s.initial_volume)>1e-8))
        {healthy=false;Print("[WAVE3_DEMO][STATE_MANAGEMENT_INVALID] whole=",whole," target_attempts=",target);return false;}
      restored=true;return true;
     }
   bool Save(const W3DemoState &s)
     {
      string body="{\"version\":\""+W3_DEMO_VERSION+"\"";
      body+=W3DemoString("symbol",W3_DEMO_SYMBOL);
      body+=W3DemoString("account_key",s.account_key)+W3DemoString("signal_id",s.signal_id)+W3DemoString("token",s.token)+W3DemoString("status",s.status)+W3DemoString("blocked_reason",s.blocked_reason)+W3DemoString("last_signal_id",s.last_signal_id)+W3DemoString("last_pivot_id",s.last_pivot_id);
       body+=W3DemoString("execution_issue",s.execution_issue);
      body+=W3DemoLong("active",(int)s.active)+W3DemoLong("partial_done",(int)s.partial_done)+W3DemoLong("blocked",(int)s.blocked)+W3DemoLong("side",s.side);
      body+=W3DemoLong("partial_attempts",s.partial_attempts)+W3DemoLong("stop_attempts",s.stop_attempts)+W3DemoLong("exit_attempts",s.exit_attempts);
      body+=W3DemoLong("whole",(int)s.whole)+W3DemoLong("target_attempts",s.target_attempts);
      body+=W3DemoLong("position_id",(long)s.position_id)+W3DemoLong("position_ticket",(long)s.position_ticket)+W3DemoLong("entry_order",(long)s.entry_order)+W3DemoLong("last_deal",(long)s.last_deal)+W3DemoLong("action_order",(long)s.action_order);
      body+=W3DemoLong("fill_ms",s.fill_ms)+W3DemoLong("deadline_ms",s.deadline_ms)+W3DemoLong("hit1_ms",s.hit1_ms)+W3DemoLong("hit2_ms",s.hit2_ms)+W3DemoLong("runner_ms",s.runner_ms)+W3DemoLong("release_ms",s.release_ms)+W3DemoLong("next_retry_ms",s.next_retry_ms);
      body+=W3DemoLong("fill_complete_ms",s.fill_complete_ms);
      body+=W3DemoLong("first_timeout_quote_ms",s.first_timeout_quote_ms);
      body+=W3DemoNumber("entry",s.entry)+W3DemoNumber("initial_sl",s.initial_sl)+W3DemoNumber("broker_sl",s.broker_sl)+W3DemoNumber("desired_sl",s.desired_sl)+W3DemoNumber("risk_price",s.risk_price);
      body+=W3DemoNumber("initial_volume",s.initial_volume)+W3DemoNumber("runner_volume",s.runner_volume)+W3DemoNumber("risk_money",s.risk_money)+W3DemoNumber("requested_entry",s.requested_entry);
      body+=W3DemoLong("pending",(int)s.pending)+W3DemoLong("pending_ms",s.pending_ms)+W3DemoNumber("pending_volume",s.pending_volume)+W3DemoNumber("pending_sl",s.pending_sl)+W3DemoNumber("before_volume",s.before_volume);
      body+=W3DemoString("pending_reason",s.pending_reason)+W3DemoLong("action_sequence",s.action_sequence)+W3DemoNumber("pending_price",s.pending_price);
       for(int i=0;i<3;i++) body+=W3DemoLong("partial_order_"+(string)i,(long)s.partial_orders[i])+W3DemoNumber("partial_request_price_"+(string)i,s.partial_request_prices[i])+W3DemoLong("exit_order_"+(string)i,(long)s.exit_orders[i]);
      body+=W3DemoString("payload_sha256",W3HashText(body))+",\"complete\":true}";
      string tmp=folder+"\\execution_state.tmp.json";ResetLastError();
      int f=FileOpen(tmp,FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
      if(f==INVALID_HANDLE){healthy=false;return false;}
      uint count=FileWriteString(f,body+"\r\n");FileFlush(f);int error=GetLastError();FileClose(f);
      int tries=0;
      healthy=count>0 && error==0 && W3DemoReplaceFile(tmp,folder+"\\execution_state.json",tries);
      if(!healthy) Print("[WAVE3_DEMO][STATE_WRITE_FAILED]");return healthy;
     }
   void Close(){if(m_lock!=INVALID_HANDLE) FileClose(m_lock);m_lock=INVALID_HANDLE;}
  };
#endif
