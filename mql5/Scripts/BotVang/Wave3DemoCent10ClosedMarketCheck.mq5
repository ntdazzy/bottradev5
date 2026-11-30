#property script_show_inputs
#include <BotVang/Wave3DemoCent10/Runtime.mqh>
input string InpFolder="Wave3\\demo_tests\\closed55_v1";
input bool InpCloseTerminal=true;
void OnStart()
  {
   int passed=0,failed=0;W3DemoRuntime runtime;W3Quote q;ZeroMemory(q);
   if(StringFind(InpFolder,"Wave3\\demo_tests\\")!=0 || StringFind(InpFolder,"..")>=0) return;
   ulong until=GetTickCount64()+20000;
   while(!TerminalInfoInteger(TERMINAL_CONNECTED) && GetTickCount64()<until && !IsStopped()) Sleep(250);
   bool closed=TerminalInfoInteger(TERMINAL_CONNECTED) && !W3TradingSession(W3DemoNow()/1000) && W3BrokerQuote(q);
   if(closed) passed++;else failed++;
   bool started=closed && runtime.Start(InpFolder,"Wave3\\observer\\seed_m1.bin",EXEC_OBSERVE_ONLY,10,5);
   if(started) passed++;else failed++;
   if(started)
     {
      bool old_quote=q.t<runtime.sim_state.start_ms;if(old_quote) passed++;else failed++;
      runtime.status="NO_CONNECTION"; // persisted display state from a preceding connection loss
      bool ready=runtime.Pump() && runtime.status=="READY";
      if(ready) passed++;else failed++;
      if(runtime.execution.mode==EXEC_OBSERVE_ONLY && runtime.execution.state.action_sequence==0) passed++;else failed++;
     }
   runtime.Close();string body=StringFormat("{\"passed\":%d,\"failed\":%d,\"observe_only\":true}",passed,failed);
   int f=FileOpen(InpFolder+"\\closed_market_test.json",FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(f!=INVALID_HANDLE){FileWriteString(f,body);FileClose(f);}Print("[WAVE3_CLOSED_TEST] ",body);
   if(InpCloseTerminal) TerminalClose(failed==0?0:1);
  }
