#property strict
#include <BotVang/AuthorPortfolio/Contract.mqh>
#include <BotVang/AuthorPortfolio/Sources.mqh>
input string InpRun="";
input string InpSymbol="";
input int InpAccountLast4=0;
input string InpAccountKey="";
input bool InpCloseTerminal=true;
void Finish(const bool ok,const string why)
{
   PrintFormat("[PORTFOLIO_SOURCE_AUDIT] module=SourceAudit event=%s type=%s code=%d no_orders=true",ok?"DONE":"FAILED",why,GetLastError());
   if(InpCloseTerminal) TerminalClose(ok?0:1);
}
void OnStart(void)
{
   if(!DSafeName(InpRun)||InpSymbol!="BTCUSD"||MQLInfoInteger(MQL_TESTER)) { Finish(false,"invalid_scope"); return; }
   for(int i=0;i<120&&!TerminalInfoInteger(TERMINAL_CONNECTED);i++) Sleep(500);
   string key=DHash((string)AccountInfoInteger(ACCOUNT_LOGIN)+"|"+AccountInfoString(ACCOUNT_SERVER));
   if(!TerminalInfoInteger(TERMINAL_CONNECTED)||AccountInfoInteger(ACCOUNT_TRADE_MODE)!=ACCOUNT_TRADE_MODE_DEMO||
      AccountInfoInteger(ACCOUNT_LOGIN)%10000!=InpAccountLast4||key!=InpAccountKey||_Symbol!=InpSymbol)
   { Finish(false,"unconfirmed_demo"); return; }
   PInitCatalogue(); SymbolSelect(InpSymbol,true);
   double tick=SymbolInfoDouble(InpSymbol,SYMBOL_TRADE_TICK_SIZE);
   if(tick<=0) { Finish(false,"missing_tick_size"); return; }
   string input_path="ResearchSignals\\portfolio126\\source-inputs\\"+InpRun+"\\seeds.csv";
   string folder="ResearchSignals\\portfolio126\\source-audits\\"+InpRun;
   if(FileIsExist(folder+"\\samples.csv",FILE_COMMON)) { Finish(false,"output_exists"); return; }
   int seeds=FileOpen(input_path,FILE_READ|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8);
   if(seeds==INVALID_HANDLE) { Finish(false,"seed_input_missing"); return; }
   for(int i=0;i<4;i++) FileReadString(seeds);
   int file=FileOpen(folder+"\\samples.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8);
   if(file==INVALID_HANDLE) { FileClose(seeds); Finish(false,"output_open"); return; }
   bool ok=FileWrite(file,"provider","openTime","closeTime","open","high","low","close","volume","seq","buy","sell",
                     "atr14","entry","stop","target","false_break","warning_owner","state","direction")>0;
   int frames=0,total=0; string reason="source_frames_complete"; bool seen[26]; ArrayInitialize(seen,false);
   while(!FileIsEnding(seeds)&&ok)
   {
      string id_text=FileReadString(seeds); if(id_text==""&&FileIsEnding(seeds)) break;
      int id=(int)StringToInteger(id_text);
      long first=StringToInteger(FileReadString(seeds)),warm=StringToInteger(FileReadString(seeds)),until=StringToInteger(FileReadString(seeds));
      if(id<1||id>26||seen[id-1]||PDefinitions[id-1].mode!=1||first<1785542400000||first>=warm||warm>until||
         until>(long)TimeCurrent()*1000)
      { ok=false; reason="seed_scope_or_time"; break; }
      seen[id-1]=true;
      PFrame frame; frame.Init(PDefinitions[id-1]); MqlRates bars[]; ArraySetAsSeries(bars,false); int count=-1;
      for(int attempt=0;attempt<30;attempt++)
      {
         ResetLastError(); count=CopyRates(InpSymbol,frame.tf,(datetime)(first/1000),(datetime)(until/1000),bars);
         if(count>0) break; Sleep(500);
      }
      if(count<1||(long)bars[0].time*1000!=first) { ok=false; reason="seed_history_missing"; break; }
      int warmed=0,used=0;
      for(int j=0;j<count&&ok;j++)
      {
         RBar b; b.opened=(long)bars[j].time*1000; b.known=b.opened+(long)PeriodSeconds(frame.tf)*1000;
         if(b.known>until) break;
         b.o=bars[j].open; b.h=bars[j].high; b.l=bars[j].low; b.c=bars[j].close; b.volume=(double)bars[j].tick_volume;
         if(b.known<=warm) warmed++;
         RSample s; frame.Step(b,tick,s);
         ok=FileWrite(file,id,b.opened,b.known,RNumber(b.o),RNumber(b.h),RNumber(b.l),RNumber(b.c),RNumber(b.volume),
                      s.seq,s.buy,s.sell,RNumber(s.atr),RNumber(s.entry),RNumber(s.stop),RNumber(s.target),
                      s.false_break,s.warning_owner,s.state,s.direction)>0;
         used++; total++;
      }
      if(!ok) { reason="sample_write"; break; }
      if(warmed!=1500||used<1500) { ok=false; reason="warm_seed_count_changed"; break; }
      frames++;
   }
   FileFlush(file); FileClose(file); FileClose(seeds);
   if(!ok||frames!=8) { Finish(false,ok?"frame_count":reason); return; }
   file=FileOpen(folder+"\\meta.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8);
   if(file==INVALID_HANDLE) { Finish(false,"meta_open"); return; }
   ok=FileWrite(file,"key","value")>0;
   ok=FileWrite(file,"authority","READ_ONLY_SOURCE_CALCULATION_NO_ORDERS")>0&&ok;
   ok=FileWrite(file,"account_key",key)>0&&ok; ok=FileWrite(file,"last4",InpAccountLast4)>0&&ok;
   ok=FileWrite(file,"symbol",InpSymbol)>0&&ok; ok=FileWrite(file,"tick_size",RNumber(tick))>0&&ok;
   ok=FileWrite(file,"frames",frames)>0&&ok; ok=FileWrite(file,"samples",total)>0&&ok;
   ok=FileWrite(file,"complete",true)>0&&ok;
   FileFlush(file); FileClose(file); Finish(ok,ok?reason:"meta_write");
}
