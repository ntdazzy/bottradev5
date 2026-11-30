#property strict
#property version "1.00"
#property description "Tester-only injection of history errors while an actual tester position is open."
#include <BotVang/Wave3DemoCent10/Runtime.mqh>
input string InpFolder="Wave3\\demo_tests\\history55_v1";
input string InpSeed="Wave3\\observer\\seed_m1_pre20260104.bin";
input double InpRiskPercent=10;
class W3HistoryFailureRuntime : public W3DemoRuntime
  {
public:
   bool fail_bars,fail_ticks;
   W3HistoryFailureRuntime(){fail_bars=false;fail_ticks=false;}
   virtual bool RefreshBars(const long through)
     {if(fail_bars){status="WAITING_HISTORY";return false;}return W3DemoRuntime::RefreshBars(through);}
   virtual int ReadTicks(MqlTick &ticks[],const long begin,const long end)
     {if(fail_ticks) return -1;return W3DemoRuntime::ReadTicks(ticks,begin,end);}
  };
W3HistoryFailureRuntime runtime;
int passed=0,failed=0,stage=0;
bool processing=false;
string last_test_signal="";
void Check(const bool ok,const string name)
  {if(ok) passed++;else{failed++;Print("[WAVE3_HISTORY_TEST] FAIL ",name);}}
int OnInit()
  {
   if(!MQLInfoInteger(MQL_TESTER)) return INIT_FAILED;
   if(!runtime.Start(InpFolder,InpSeed,EXEC_DEMO_AUTO,InpRiskPercent,5)) return INIT_FAILED;
   EventSetTimer(1);return INIT_SUCCEEDED;
  }
void Run()
  {
   if(processing || failed>0) return;processing=true;
   W3Quote q;if(!W3BrokerQuote(q)){processing=false;return;}
   W3DemoState s=runtime.execution.state;
   // Use the unmodified real deadline. The failure is injected only on the
   // first available quote at/after it, with no synthetic clock or price.
   bool inject=stage<2 && s.active && s.pending==ACT_NONE && q.t>=s.deadline_ms && s.signal_id!=last_test_signal;
   if(inject)
     {
      last_test_signal=s.signal_id;runtime.fail_bars=stage==0;runtime.fail_ticks=stage==1;
      long requests=s.action_sequence;
      runtime.Pump();
      Check(runtime.execution.state.action_sequence>requests,"timeout dispatch continues when history read fails");
      Check(runtime.execution.state.pending_reason=="TIMEOUT" || runtime.execution.state.pending_reason=="H50" || runtime.execution.state.pending_reason=="TARGET_2R_WHOLE" || runtime.execution.state.pending_reason=="STOP" || runtime.execution.state.pending_reason=="RUNNER_EXIT","only existing management action is sent");
      Check(runtime.execution.state.signal_id==s.signal_id,"history failure never creates another entry");
      Check(runtime.status==(stage==0?"WAITING_HISTORY":"WAITING_TICKS"),"history error remains visible");
      runtime.fail_bars=false;runtime.fail_ticks=false;stage++;
     }
   else runtime.Pump();
   processing=false;if(stage==2) ExpertRemove();
  }
void OnTick(){Run();}
void OnTimer(){Run();}
void OnDeinit(const int reason)
  {
   EventKillTimer();Check(stage==2,"both bar and tick history errors exercised");
   Check(!runtime.execution.state.active && !runtime.execution.state.blocked,"both timed-out positions fully closed");runtime.Close();
   string body=StringFormat("{\"passed\":%d,\"failed\":%d,\"stages\":%d}",passed,failed,stage);
   int f=FileOpen(InpFolder+"\\history_failure_test.json",FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(f!=INVALID_HANDLE){FileWriteString(f,body);FileClose(f);}Print("[WAVE3_HISTORY_TEST] ",body);
  }
