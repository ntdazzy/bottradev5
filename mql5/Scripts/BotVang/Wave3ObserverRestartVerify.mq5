#property script_show_inputs
#include <BotVang/Wave3/Panel.mqh>
input string InpSeed="Wave3\\observer\\seed_m1.bin";
input string InpQuotes="Wave3\\observer\\restart_quotes.bin";
input string InpRoot="Wave3\\observer_restart_v1";
input string InpMode="BASE";
input int InpStage=4;
input bool InpCapturePanel=false;
input bool InpCloseTerminal=false;

bool Run()
  {
   string folder=InpRoot+"\\"+(InpMode=="BASE"?"base":InpMode=="CRASH"?"crash":"restart");
   W3Quote quotes[];int f=FileOpen(InpQuotes,FILE_READ|FILE_BIN|FILE_COMMON);
   if(f==INVALID_HANDLE || FileSize(f)%24!=0) return false;
   int n=(int)(FileSize(f)/24);ArrayResize(quotes,n);uint read=FileReadArray(f,quotes);FileClose(f);if(read!=(uint)n || n==0) return false;
   W3Session session;long start=(long)D'2026.01.04 23:40:00'*1000;
   if(!session.Start(folder,InpSeed,start,false,false)){session.Close();return false;}
   long from=session.state.processed;bool recovered=false;
   for(int i=(int)from;i<n && !IsStopped();i++)
     {
      if(!session.Feed(quotes[i])){session.Close();return false;}
      if(InpMode=="CRASH" && i==5000 && !session.state.Save(session.engine)) return false;
      if(InpMode=="CRASH" && i==5100)
        {
         string before=W3Fingerprint(session.engine);session.healthy=false;session.Close();
         if(!session.Start(folder,InpSeed,start,false,false)) return false;
         recovered=session.state.processed==5101 && W3Fingerprint(session.engine)==before;
         if(!recovered) return false;
        }
      if(InpMode=="RESTART")
        {
         W3Basket p=session.engine.manager.p;
         if(InpStage==1 && p.active) break;
         if(InpStage==2 && p.active && p.hit2_ms>=0) break;
         if(InpStage==3 && p.active && p.trail_updates>0) break;
        }
     }
   // Reconnection queries include the last millisecond again. Re-reading it is idempotent.
   long processed=session.state.processed,last=session.state.last_raw_ms;
   int first=(int)processed-1;while(first>0 && quotes[first-1].t==last) first--;
   W3Quote overlap[];ArrayResize(overlap,(int)processed-first);
   for(int i=first;i<(int)processed;i++) overlap[i-first]=quotes[i];
   bool overlap_ok=session.Ingest(overlap,last) && session.state.processed==processed;
   W3Basket result_basket=session.engine.manager.p;
   if(InpCapturePanel)
     {
      W3Panel(session);ChartRedraw();
      if(!ChartScreenShot(0,"Wave3Observer_stage"+(string)InpStage+".png",1100,720,ALIGN_LEFT)) return false;
     }
   session.Close();
   bool same=true;
   if(InpMode!="BASE" && InpStage==4)
     {
      string files[]={"signals.csv","baskets.csv","events.csv","quotes.bin","state.json"};
      for(int i=0;i<ArraySize(files);i++)
        { string a=W3FileHash(InpRoot+"\\base\\"+files[i]),b=W3FileHash(folder+"\\"+files[i]);
          if(a=="" || a!=b){same=false;Print("[WAVE3_RESTART] HASH_MISMATCH ",files[i]);} }
     }
   bool good=!IsStopped() && overlap_ok && same && (InpMode!="CRASH" || recovered);
   string result="{\"mode\":\""+InpMode+"\",\"stage\":"+(string)InpStage+",\"processed\":"+(string)processed;
   result+=",\"active\":"+(result_basket.active?"true":"false")+",\"hit2_ms\":"+(string)result_basket.hit2_ms+",\"trail_updates\":"+(string)result_basket.trail_updates;
   result+=",\"R\":"+(result_basket.r_valid?W3N(result_basket.r):"null")+",\"overlap_ok\":"+(overlap_ok?"true":"false")+",\"same_files\":"+(same?"true":"false")+",\"passed\":"+(good?"true":"false")+"}";
   f=FileOpen(InpRoot+"\\"+InpMode+"_"+(string)InpStage+".json",FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(f!=INVALID_HANDLE){FileWriteString(f,result);FileClose(f);}
   Print("[WAVE3_RESTART] ",result);return good;
  }
void OnStart()
  { bool good=Run();Print("[WAVE3_RESTART] ",good?"PASS":"FAIL");if(InpCloseTerminal) TerminalClose(good?0:1); }
