#property strict
#property description "Round 65e test tool: how MT5 FileMove(FILE_REWRITE) behaves while ANOTHER process holds the target open (replace_probe_holder.py), and whether W3DemoReplaceFile recovers. File calls only; no trading call."
#include <BotVang/Wave3DemoCent10/Store.mqh>
input string InpFolder="Wave3\\demo_tests\\replace_probe_v1";
input bool InpCloseTerminal=false;
input int InpWaitMs=60000;
string cases_json="";
string Path(const string name){return InpFolder+"\\"+name;}
bool WriteText(const string path,const string text)
  {int f=FileOpen(path,FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);if(f==INVALID_HANDLE) return false;FileWriteString(f,text);FileClose(f);return true;}
void Flag(const string name){WriteText(Path(name),"1");}
bool WaitFlag(const string name)
  {uint start=GetTickCount();while(!FileIsExist(Path(name),FILE_COMMON)){if(GetTickCount()-start>(uint)InpWaitMs) return false;Sleep(5);}return true;}
void Record(const string name,const bool moved,const int error,const int tries,const uint elapsed)
  {
   string row=StringFormat("{\"case\":\"%s\",\"moved\":%d,\"error\":%d,\"tries\":%d,\"elapsed_ms\":%u,\"target\":\"%s\",\"tmp_left\":%d}",
                           name,(int)moved,error,tries,elapsed,W3DemoRead(Path("live.json")),(int)FileIsExist(Path("live.json.tmp"),FILE_COMMON));
   cases_json+=(cases_json==""?"":",")+row;Print("[WAVE3_REPLACE_PROBE] ",row);
  }
// One plain FileMove, exactly what round 65 did (no retry).
void Plain(const string name,const string text)
  {
   WriteText(Path("live.json.tmp"),text);ResetLastError();uint start=GetTickCount();
   bool moved=FileMove(Path("live.json.tmp"),FILE_COMMON,Path("live.json"),FILE_COMMON|FILE_REWRITE);
   int error=GetLastError();Record(name,moved,error,1,GetTickCount()-start);
  }
// The round-65e helper used by Store.Save and the health writer.
void Retry(const string name,const string text)
  {
   WriteText(Path("live.json.tmp"),text);int tries=0;ResetLastError();uint start=GetTickCount();
   bool moved=W3DemoReplaceFile(Path("live.json.tmp"),Path("live.json"),tries);
   Record(name,moved,GetLastError(),tries,GetTickCount()-start);
  }
void OnStart()
  {
   FolderCreate(InpFolder,FILE_COMMON);
   bool ok=WriteText(Path("live.json"),"v0");Flag("ready.flag");
   // 1) Holder: Python open(path,'rb') = share read|write, no delete (the CENT10 monitor before 65e).
   if(ok && WaitFlag("held1.flag"))
     {
      Plain("A1_plain_move_python_reader","a1");
      Retry("B1_retry_while_python_reader_holds","b1");
      Flag("release1.flag"); // the holder closes about 150 ms later
      Retry("C1_retry_reader_closes_after_150ms","c1");
      WaitFlag("released1.flag");
     }
   else ok=false;
   // 2) Holder: CreateFileW share read|write|delete (the 65d launcher Read-SharedJson).
   Flag("start2.flag");
   if(ok && WaitFlag("held2.flag"))
     {
      Plain("A2_plain_move_share_delete_reader","a2");
      Flag("release2.flag");WaitFlag("released2.flag");
     }
   else ok=false;
   // 3) The reader is this MQL5 program itself.
   int h=FileOpen(Path("live.json"),FILE_READ|FILE_BIN|FILE_COMMON|FILE_SHARE_READ|FILE_SHARE_WRITE);
   Plain("A3_plain_move_mql5_reader","a3");
   if(h!=INVALID_HANDLE) FileClose(h);
   // 4) No reader.
   Retry("D4_retry_no_reader","d4");
   string text="{\"complete\":"+(ok?"true":"false")+",\"move_tries\":"+(string)W3_DEMO_MOVE_TRIES+",\"move_wait_ms\":"+(string)W3_DEMO_MOVE_WAIT_MS+",\"cases\":["+cases_json+"]}";
   WriteText(Path("replace_probe.json"),text);Print("[WAVE3_REPLACE_PROBE] ",text);
   if(InpCloseTerminal) TerminalClose(ok?0:1);
  }
