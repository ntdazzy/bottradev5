#property strict
#property version "1.00"
#property description "Tester only: destroy/rebuild runtime from disk while tester broker keeps its position."
#include <BotVang/Wave3Demo/Runtime.mqh>
input string InpFolder="Wave3\\demo_tests\\recovery52_v1";
input string InpSeed="Wave3\\observer\\seed_m1_pre20260104.bin";
W3DemoRuntime *runtime=NULL;
bool processing=false,done[4];
int passed=0,failed=0;
void Check(const bool ok,const string label)
  {if(ok) passed++;else {failed++;Print("[WAVE3_RECOVERY] FAIL ",label);}}
int OnInit()
  {
   if(!MQLInfoInteger(MQL_TESTER)) return INIT_FAILED;
   runtime=new W3DemoRuntime;
   if(!runtime.Start(InpFolder,InpSeed,EXEC_DEMO_AUTO,.25,5)) return INIT_FAILED;
   EventSetTimer(1);return INIT_SUCCEEDED;
  }
void Restore(const int stage)
  {
   done[stage]=true;
   W3DemoState before=runtime.execution.state;
   double volume=runtime.execution.position.volume;
   string fingerprint=W3Fingerprint(runtime.engine);
   runtime.Close();delete runtime;runtime=new W3DemoRuntime;
   bool started=runtime.Start(InpFolder,InpSeed,EXEC_DEMO_AUTO,.25,5);
   Check(started,"start from disk stage "+(string)stage);
   if(!started) return;
   W3DemoState after=runtime.execution.state;
   Check(after.active && !after.blocked && runtime.execution.synchronized,"owned broker position recovered "+(string)stage);
   Check(after.position_id==before.position_id && after.entry_order==before.entry_order && after.entry==before.entry && after.initial_volume==before.initial_volume,"identity and fill unchanged "+(string)stage);
   Check(after.fill_ms==before.fill_ms && after.deadline_ms==before.deadline_ms && after.risk_price==before.risk_price,"risk and deadline unchanged "+(string)stage);
   Check(after.hit1_ms==before.hit1_ms && after.hit2_ms==before.hit2_ms && after.partial_done==before.partial_done && after.broker_sl==before.broker_sl && after.desired_sl==before.desired_sl,"management unchanged "+(string)stage);
   Check(after.action_sequence==before.action_sequence && MathAbs(runtime.execution.position.volume-volume)<1e-8,"no new request or duplicate close "+(string)stage);
   Check(W3Fingerprint(runtime.engine)==fingerprint,"frozen simulation restored exactly "+(string)stage);
   Print("[WAVE3_RECOVERY] stage=",stage," pass=",passed," fail=",failed);
  }
void Run()
  {
   if(processing || runtime==NULL || failed>0) return;processing=true;
   runtime.Pump();W3DemoState s=runtime.execution.state;
   if(s.active && s.pending==ACT_NONE)
     {
      if(!done[0]) Restore(0);
      else if(!done[1] && s.hit1_ms>=0 && s.hit2_ms<0) Restore(1);
      else if(!done[2] && s.partial_done) Restore(2);
      else if(!done[3] && s.partial_done && s.side*(s.broker_sl-s.initial_sl)>0) Restore(3);
     }
   processing=false;
  }
void OnTick(){Run();}
void OnTimer(){Run();}
void OnTradeTransaction(const MqlTradeTransaction &transaction,const MqlTradeRequest &request,const MqlTradeResult &result)
  {
   if(processing || runtime==NULL || transaction.symbol!=W3_SYMBOL) return;
   W3Quote q;if(W3BrokerQuote(q)) runtime.execution.Reconcile(q);
  }
void OnDeinit(const int reason)
  {
   EventKillTimer();
   for(int i=0;i<4;i++) Check(done[i],"stage reached "+(string)i);
   if(runtime!=NULL)
     {
      Check(!runtime.execution.state.active && !runtime.execution.state.blocked,"position fully closed after recoveries");
      Check(W3EntriesToday(W3DemoNow())<=5,"daily count reads broker history");
      runtime.Close();delete runtime;runtime=NULL;
     }
   int f=FileOpen(InpFolder+"\\recovery_test.json",FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   string report=StringFormat("{\"passed\":%d,\"failed\":%d,\"stages\":4}",passed,failed);
   if(f!=INVALID_HANDLE){FileWriteString(f,report);FileClose(f);}
   Print("[WAVE3_RECOVERY] ",report);
  }
