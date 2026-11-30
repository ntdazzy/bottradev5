#property strict
#include <BotVang/AuthorPortfolio/Contract.mqh>
input string InpRun="";
input string InpSymbol="";
input int InpAccountLast4=0;
input string InpAccountKey="";
input bool InpCloseTerminal=true;
input bool InpIncludeJuly2026=false;

void Finish(const bool ok,const string why)
{
   PrintFormat("[PORTFOLIO_CHART] module=ChartExport event=%s type=%s code=%d no_orders=true",ok?"DONE":"FAILED",why,GetLastError());
   if(InpCloseTerminal) TerminalClose(ok?0:1);
}

bool ExportBars(const string folder,const ENUM_TIMEFRAMES tf,const datetime from,const datetime until,int &total,long &first,long &last)
{
   string name=tf==PERIOD_M1?"m1":"h1";
   int file=FileOpen(folder+"\\"+name+".csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8);
   if(file==INVALID_HANDLE) return false;
   bool ok=FileWrite(file,"opened_ms","known_ms","open","high","low","close","tick_volume")>0;
   total=0; first=last=0; int seconds=PeriodSeconds(tf);
   for(datetime a=from;a<until&&ok;a+=86400*30)
   {
      datetime b=(datetime)MathMin((long)a+86400*30-1,(long)until); MqlRates bars[]; ArraySetAsSeries(bars,false);
      ResetLastError(); int count=CopyRates(InpSymbol,tf,a,b,bars);
      for(int retry=0;count<0&&retry<30&&!IsStopped();retry++) { Sleep(500); ResetLastError(); count=CopyRates(InpSymbol,tf,a,b,bars); }
      if(count<0) { ok=false; break; }
      for(int i=0;i<count&&ok;i++)
      {
         MqlRates r=bars[i]; long opened=(long)r.time*1000,known=opened+(long)seconds*1000;
         if(r.time<a||r.time>b) { ok=false; break; }
         if(!InpIncludeJuly2026&&r.time>=D'2026.07.01'&&r.time<D'2026.08.01') { ok=false; break; }
         if(r.time+seconds>until) continue;
         if(opened<=last&&total>0) { ok=false; break; }
         if(r.open<=0||r.low>MathMin(r.open,r.close)||r.high<MathMax(r.open,r.close)) { ok=false; break; }
         ok=FileWrite(file,opened,known,DoubleToString(r.open,12),DoubleToString(r.high,12),DoubleToString(r.low,12),DoubleToString(r.close,12),r.tick_volume)>0;
         if(total==0) first=opened; last=opened; total++;
      }
   }
   FileFlush(file); FileClose(file); return ok&&total>0;
}

void OnStart(void)
{
   if(!DSafeName(InpRun)||InpSymbol!="BTCUSD"||MQLInfoInteger(MQL_TESTER)) { Finish(false,"invalid_scope"); return; }
   for(int i=0;i<120&&!TerminalInfoInteger(TERMINAL_CONNECTED);i++) Sleep(500);
   string key=DHash((string)AccountInfoInteger(ACCOUNT_LOGIN)+"|"+AccountInfoString(ACCOUNT_SERVER));
   if(!TerminalInfoInteger(TERMINAL_CONNECTED)||AccountInfoInteger(ACCOUNT_TRADE_MODE)!=ACCOUNT_TRADE_MODE_DEMO||
      AccountInfoInteger(ACCOUNT_LOGIN)%10000!=InpAccountLast4||key!=InpAccountKey||_Symbol!=InpSymbol)
   { Finish(false,"unconfirmed_demo"); return; }
   SymbolSelect(InpSymbol,true); MqlTick quote; ZeroMemory(quote);
   for(int i=0;i<120;i++) { if(SymbolInfoTick(InpSymbol,quote)&&quote.time_msc>0&&quote.bid>0) break; Sleep(500); }
   datetime until=(datetime)(quote.time_msc/1000);
   // Keep the prior July restriction unless separately authorized for chart display.
   datetime from=InpIncludeJuly2026?D'2026.01.01':D'2026.08.01';
   if(until<=from||until>TimeTradeServer()+60||SymbolInfoInteger(InpSymbol,SYMBOL_CHART_MODE)!=SYMBOL_CHART_MODE_BID)
   { Finish(false,"unsupported_time_or_chart_basis"); return; }
   string folder="ResearchSignals\\portfolio126\\chart-audits\\"+InpRun;
   if(FileIsExist(folder+"\\m1.csv",FILE_COMMON)||FileIsExist(folder+"\\meta.csv",FILE_COMMON)) { Finish(false,"output_exists"); return; }
   int m1_count=0,h1_count=0; long m1_first=0,m1_last=0,h1_first=0,h1_last=0;
   if(!ExportBars(folder,PERIOD_M1,from,until,m1_count,m1_first,m1_last)||
      !ExportBars(folder,PERIOD_H1,from,until,h1_count,h1_first,h1_last))
   { Finish(false,"native_history_export_failed"); return; }
   int file=FileOpen(folder+"\\meta.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8);
   if(file==INVALID_HANDLE) { Finish(false,"meta_file"); return; }
   FileWrite(file,"key","value"); FileWrite(file,"authority","READ_ONLY_NATIVE_CHART_NO_ORDERS");
   FileWrite(file,"symbol",InpSymbol); FileWrite(file,"account_key",key); FileWrite(file,"last4",InpAccountLast4);
   FileWrite(file,"from_ms",(long)from*1000); FileWrite(file,"through_ms",quote.time_msc);
   FileWrite(file,"include_july_2026",InpIncludeJuly2026); FileWrite(file,"m1_count",m1_count); FileWrite(file,"h1_count",h1_count);
   FileWrite(file,"m1_first_ms",m1_first); FileWrite(file,"m1_last_ms",m1_last);
   FileWrite(file,"h1_first_ms",h1_first); FileWrite(file,"h1_last_ms",h1_last);
   FileWrite(file,"bid",DoubleToString(quote.bid,12)); FileWrite(file,"ask",DoubleToString(quote.ask,12));
   FileWrite(file,"complete",true); FileFlush(file); FileClose(file); Finish(true,"native_chart_history_exported");
}
