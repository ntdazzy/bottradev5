#property script_show_inputs
#include <BotVang/Wave3/ForwardHealth.mqh>
input string InpRoot="Wave3\\forward_tests\\restart51_v1";
input string InpMode="BASE";
input int InpStage=5;
input bool InpCloseTerminal=false;

bool Runtime()
  {
   W3Session session;W3ForwardHealth health;
   string folder=InpRoot+"\\runtime";
   if(!health.Start(session,folder,"Wave3\\observer\\seed_m1.bin",true,W3ObservedMillis(),true,true)){session.Close();return false;}
   ulong until=GetTickCount64()+30000;
   while(GetTickCount64()<until && !IsStopped()){session.Pump();health.Poll(session);Sleep(250);}
   bool ok=session.healthy && session.journal.healthy;
   PrintFormat("[WAVE3_RUNTIME_TEST] healthy=%d connected=%d restored=%d quotes=%I64d",(int)ok,(int)TerminalInfoInteger(TERMINAL_CONNECTED),(int)session.state.restored,session.state.processed);
   health.Stop(session,0);session.Close();return ok;
  }
bool Run()
  {
   if(InpMode=="RUNTIME") return Runtime();
   string folder=InpRoot+"\\"+(InpMode=="BASE"?"base":"restart");
   string seed="Wave3\\observer\\seed_m1.bin";
   W3Quote quotes[];int f=FileOpen("Wave3\\observer\\restart_quotes.bin",FILE_READ|FILE_BIN|FILE_COMMON);
   if(f==INVALID_HANDLE || FileSize(f)%24!=0) return false;
   int n=(int)(FileSize(f)/24);ArrayResize(quotes,n);uint read=FileReadArray(f,quotes);FileClose(f);
   if(read!=(uint)n) return false;
   W3Session session;W3ForwardHealth health;long start=(long)D'2026.01.04 23:40:00'*1000;
   if(!health.Start(session,folder,seed,true,start,false,false)){session.Close();return false;}
   session.journal.Operation("TEST_TRANSITION","fixture only; physical connection unchanged");
   health.Connection(session,false);health.Connection(session,true);
   long from=session.state.processed;
   if(InpMode=="BASE" || InpStage>0) for(int i=(int)from;i<n && !IsStopped();i++)
     {
      if(!session.Feed(quotes[i])){health.Stop(session,1);session.Close();return false;}
      if(InpMode=="RESTART")
        {
         W3Basket p=session.engine.manager.p;
         if(InpStage==1 && p.active) break;
         if(InpStage==2 && p.active && p.hit1_ms>=0) break;
         if(InpStage==3 && p.active && p.hit2_ms>=0) break;
         if(InpStage==4 && p.active && p.trail_updates>0) break;
        }
     }
   W3Basket p=session.engine.manager.p;long count=session.state.processed;
   string fingerprint=W3Fingerprint(session.engine);
   bool healthy=session.healthy && session.journal.healthy;
   health.Stop(session,0);session.Close();
   bool equal=true;
   if(InpMode=="RESTART" && InpStage==5)
     {
      string base=W3ReadText(InpRoot+"\\base\\state.json");
      equal=W3JsonField(base,"fingerprint")==fingerprint && StringToInteger(W3JsonField(base,"processed_quotes"))==count;
     }
   string result="{\"mode\":\""+InpMode+"\",\"stage\":"+(string)InpStage+",\"processed\":"+(string)count+",\"active\":"+(p.active?"true":"false");
   result+=",\"hit1_ms\":"+(string)p.hit1_ms+",\"hit2_ms\":"+(string)p.hit2_ms+",\"stop\":"+W3N(p.stop)+",\"deadline_ms\":"+(string)p.deadline_ms+",\"trail_updates\":"+(string)p.trail_updates+",\"R\":"+(p.r_valid?W3N(p.r):"null")+",\"equal_state\":"+(equal?"true":"false")+",\"passed\":"+(healthy && equal?"true":"false")+"}";
   f=FileOpen(InpRoot+"\\"+InpMode+"_"+(string)InpStage+".json",FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(f==INVALID_HANDLE) return false;FileWriteString(f,result);FileClose(f);
   Print("[WAVE3_FORWARD_TEST] ",result);return healthy && equal && !IsStopped();
  }
void OnStart()
  { bool good=Run();Print("[WAVE3_FORWARD_TEST] ",good?"PASS":"FAIL");if(InpCloseTerminal) TerminalClose(good?0:1); }
