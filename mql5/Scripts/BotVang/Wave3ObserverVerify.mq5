#property script_show_inputs
#include <BotVang/Wave3/Engine.mqh>
input string InpSeed="Wave3\\observer\\seed_m1.bin";
input string InpFolder="Wave3\\observer_parity_v1\\mql_m1";
input bool InpReplayExisting=false;
input string InpMode="M1";
input string InpTickFolder="Wave3\\clean_20261002_v1";
input string InpTickDays="Wave3\\observer\\tick_days.txt";
input datetime InpFrom=D'2026.01.01 00:00:00';
input bool InpCloseTerminal=false;
void OnStart()
  {
   W3Engine engine; W3Journal journal;
   if(!InpReplayExisting && FileIsExist(InpFolder+"\\signals.csv",FILE_COMMON))
     { Print("[WAVE3_VERIFY] FAIL RUN_EXISTS ",InpFolder); if(InpCloseTerminal) TerminalClose(1); return; }
   if(!engine.series.Load(InpSeed) || !journal.Init(InpFolder)) { if(InpCloseTerminal) TerminalClose(1); return; }
   int n=ArraySize(engine.series.m1);
   if(InpMode=="M1") for(int i=0;i<n && !IsStopped();i++)
     {
      W3Bar b=engine.series.m1[i]; W3Quote q; q.t=b.t*1000; q.bid=b.o; q.ask=b.o+b.spread;
      engine.Quote(q,journal,true); engine.manager.FinishM1(b,journal);
      if(!engine.healthy || !journal.healthy) { Print("[WAVE3_VERIFY] FAIL unhealthy"); break; }
     }
   else if(InpMode=="TICK")
     {
      engine.Warm((long)InpFrom*1000,journal);
      int days=FileOpen(InpTickDays,FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
      if(days==INVALID_HANDLE){ engine.healthy=false; Print("[WAVE3_VERIFY] FAIL TICK_DAYS"); }
      else
        {
         long quotes=0,cutoff=(engine.series.m1[n-1].t+60)*1000-1;
         while(!FileIsEnding(days) && engine.healthy && !IsStopped())
           {
            string day=FileReadString(days); if(day=="") continue;
            int f=FileOpen(InpTickFolder+"\\"+day+".bin",FILE_READ|FILE_BIN|FILE_COMMON);
            if(f==INVALID_HANDLE || FileSize(f)%24!=0){ engine.healthy=false; Print("[WAVE3_VERIFY] FAIL TICK_FILE ",day); if(f!=INVALID_HANDLE) FileClose(f); break; }
            W3Quote batch[]; ArrayResize(batch,65536);
            while(!FileIsEnding(f) && engine.healthy && !IsStopped())
              {
               uint count=FileReadArray(f,batch,0,65536);
               for(uint i=0;i<count;i++)
                 { if(batch[i].t<(long)InpFrom*1000 || batch[i].t>cutoff) continue;
                   engine.Quote(batch[i],journal); quotes++; }
              }
            FileClose(f);
           }
         FileClose(days); PrintFormat("[WAVE3_VERIFY] TICKS=%I64d",quotes);
        }
     }
   else engine.healthy=false;
   if(engine.manager.p.active)
     { engine.manager.p.status="OUTCOME_INCOMPLETE"; engine.manager.p.r_valid=false; journal.Basket(engine.manager.p); }
   journal.Close(); PrintFormat("[WAVE3_VERIFY] M1_DONE bars=%d healthy=%s",n,engine.healthy?"PASS":"FAIL");
   if(InpCloseTerminal) TerminalClose(engine.healthy?0:1);
  }
