#property strict
#include <BotVang/AuthorPortfolio/Contract.mqh>
input string InpRun="";
input string InpSymbol="";
input int InpAccountLast4=0;
input string InpAccountKey="";
input bool InpCloseTerminal=true;
input bool InpPricePath=false;
bool Contains(const ulong &ids[],const ulong value)
{ for(int i=0;i<ArraySize(ids);i++) if(ids[i]==value) return true; return false; }
void Finish(const bool ok,const string why)
{
   PrintFormat("[PORTFOLIO_AUDIT] module=ExecutionAudit event=%s type=%s code=%d no_orders=true",ok?"DONE":"FAILED",why,GetLastError());
   if(InpCloseTerminal) TerminalClose(ok?0:1);
}
bool PricePath(const string folder,const long from_ms,const long until_ms,int &count)
{
   int file=FileOpen(folder+"\\quotes.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8);
   if(file==INVALID_HANDLE) return false;
   bool ok=FileWrite(file,"time_ms","bid","ask","flags")>0;
   long previous=-1; count=0;
   for(long from=from_ms;from<=until_ms&&ok;from+=3600000)
   {
      long until=MathMin(from+3599999,until_ms); MqlTick ticks[];
      ResetLastError(); int n=CopyTicksRange(InpSymbol,ticks,COPY_TICKS_INFO,(ulong)from,(ulong)until);
      if(n<0||n>2000000) { ok=false; break; }
      for(int i=0;i<n&&ok;i++)
      {
         MqlTick q=ticks[i];
         if(q.time_msc<from||q.time_msc>until||q.time_msc<previous||q.bid<=0||q.ask<q.bid) { ok=false; break; }
         ok=FileWrite(file,q.time_msc,DoubleToString(q.bid,12),DoubleToString(q.ask,12),q.flags)>0;
         previous=q.time_msc; count++;
      }
   }
   FileFlush(file); FileClose(file); if(!ok||count==0) return false;
   file=FileOpen(folder+"\\positions.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8);
   if(file==INVALID_HANDLE) return false;
   ok=FileWrite(file,"ticket","position","provider","side","opened_ms","volume","fill","stop","target","profit","swap")>0;
   for(int i=PositionsTotal()-1;i>=0&&ok;i--)
   {
      ulong ticket=PositionGetTicket(i),magic=(ulong)PositionGetInteger(POSITION_MAGIC);
      if(ticket==0||PositionGetString(POSITION_SYMBOL)!=InpSymbol||magic<DMagic(1)||magic>DMagic(26)) continue;
      ok=FileWrite(file,ticket,PositionGetInteger(POSITION_IDENTIFIER),(int)(magic-DMagic(1)+1),
         PositionGetInteger(POSITION_TYPE)==POSITION_TYPE_BUY?1:-1,PositionGetInteger(POSITION_TIME_MSC),
         DoubleToString(PositionGetDouble(POSITION_VOLUME),8),DoubleToString(PositionGetDouble(POSITION_PRICE_OPEN),12),
         DoubleToString(PositionGetDouble(POSITION_SL),12),DoubleToString(PositionGetDouble(POSITION_TP),12),
         DoubleToString(PositionGetDouble(POSITION_PROFIT),8),DoubleToString(PositionGetDouble(POSITION_SWAP),8))>0;
   }
   FileFlush(file); FileClose(file); return ok;
}
void OnStart(void)
{
   if(!DSafeName(InpRun)||!DSafeName(InpSymbol)||MQLInfoInteger(MQL_TESTER)) { Finish(false,"invalid_input"); return; }
   for(int i=0;i<120&&!TerminalInfoInteger(TERMINAL_CONNECTED);i++) Sleep(500);
   string key=DHash((string)AccountInfoInteger(ACCOUNT_LOGIN)+"|"+AccountInfoString(ACCOUNT_SERVER));
   if(!TerminalInfoInteger(TERMINAL_CONNECTED)||AccountInfoInteger(ACCOUNT_TRADE_MODE)!=ACCOUNT_TRADE_MODE_DEMO||
      AccountInfoInteger(ACCOUNT_LOGIN)%10000!=InpAccountLast4||key!=InpAccountKey||_Symbol!=InpSymbol)
   { Finish(false,"unconfirmed_demo"); return; }
   SymbolSelect(InpSymbol,true); MqlTick quote; ZeroMemory(quote);
   for(int i=0;i<120;i++) { if(SymbolInfoTick(InpSymbol,quote)&&quote.time_msc>0&&quote.bid>0) break; Sleep(500); }
   datetime until=(datetime)(quote.time_msc/1000),from=until-172800;
   if(from<D'2026.08.01'||until<=from||!HistorySelect(from,until+1)) { Finish(false,"history_unavailable_or_disallowed"); return; }
   string folder="ResearchSignals\\portfolio126\\audits\\"+InpRun;
   if(FileIsExist(folder+"\\deals.csv",FILE_COMMON)) { Finish(false,"output_exists"); return; }
   ulong owned[];
   int total=HistoryDealsTotal();
   for(int i=0;i<total;i++)
   {
      ulong deal=HistoryDealGetTicket(i),magic=(ulong)HistoryDealGetInteger(deal,DEAL_MAGIC);
      if(HistoryDealGetString(deal,DEAL_SYMBOL)!=InpSymbol||magic<DMagic(1)||magic>DMagic(26)) continue;
      ulong position=(ulong)HistoryDealGetInteger(deal,DEAL_POSITION_ID);
      if(!Contains(owned,position)) { int n=ArraySize(owned); ArrayResize(owned,n+1); owned[n]=position; }
   }
   int file=FileOpen(folder+"\\deals.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8);
   if(file==INVALID_HANDLE) { Finish(false,"deal_file"); return; }
   bool ok=FileWrite(file,"deal","order","position","time_ms","symbol","type","entry","reason","volume","price","profit","commission","swap","fee","sl","tp")>0;
   for(int i=0;i<total&&ok;i++)
   {
      ulong deal=HistoryDealGetTicket(i),position=(ulong)HistoryDealGetInteger(deal,DEAL_POSITION_ID);
      if(!Contains(owned,position)||HistoryDealGetString(deal,DEAL_SYMBOL)!=InpSymbol) continue;
      ok=FileWrite(file,deal,HistoryDealGetInteger(deal,DEAL_ORDER),position,HistoryDealGetInteger(deal,DEAL_TIME_MSC),InpSymbol,
         EnumToString((ENUM_DEAL_TYPE)HistoryDealGetInteger(deal,DEAL_TYPE)),HistoryDealGetInteger(deal,DEAL_ENTRY),
         EnumToString((ENUM_DEAL_REASON)HistoryDealGetInteger(deal,DEAL_REASON)),
         DoubleToString(HistoryDealGetDouble(deal,DEAL_VOLUME),8),DoubleToString(HistoryDealGetDouble(deal,DEAL_PRICE),12),
         DoubleToString(HistoryDealGetDouble(deal,DEAL_PROFIT),8),DoubleToString(HistoryDealGetDouble(deal,DEAL_COMMISSION),8),
         DoubleToString(HistoryDealGetDouble(deal,DEAL_SWAP),8),DoubleToString(HistoryDealGetDouble(deal,DEAL_FEE),8),
         DoubleToString(HistoryDealGetDouble(deal,DEAL_SL),12),DoubleToString(HistoryDealGetDouble(deal,DEAL_TP),12))>0;
   }
   FileFlush(file); FileClose(file);
   if(!ok) { Finish(false,"deal_write"); return; }
   MqlRates bars[]; ArraySetAsSeries(bars,false); int count=CopyRates(InpSymbol,PERIOD_M1,from,until,bars);
   if(count<1) { Finish(false,"bar_history_missing"); return; }
   file=FileOpen(folder+"\\bars.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8);
   if(file==INVALID_HANDLE) { Finish(false,"bar_file"); return; }
   ok=FileWrite(file,"opened_ms","known_ms","open","high","low","close","tick_volume")>0;
   for(int i=0;i<count&&ok;i++)
   {
      if(bars[i].time+60>until) continue;
      ok=FileWrite(file,(long)bars[i].time*1000,(long)(bars[i].time+60)*1000,DoubleToString(bars[i].open,12),
         DoubleToString(bars[i].high,12),DoubleToString(bars[i].low,12),DoubleToString(bars[i].close,12),bars[i].tick_volume)>0;
   }
   FileFlush(file); FileClose(file);
   if(!ok) { Finish(false,"bar_write"); return; }
   int quotes=0;
   if(InpPricePath&&!PricePath(folder,(long)from*1000,quote.time_msc,quotes)) { Finish(false,"bounded_quote_or_position_export_failed"); return; }
   file=FileOpen(folder+"\\meta.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8);
   if(file==INVALID_HANDLE) { Finish(false,"meta_file"); return; }
   FileWrite(file,"key","value"); FileWrite(file,"authority","READ_ONLY_NO_ORDERS");
   FileWrite(file,"account_key",key); FileWrite(file,"last4",InpAccountLast4); FileWrite(file,"symbol",InpSymbol);
   FileWrite(file,"from_ms",(long)from*1000); FileWrite(file,"until_ms",(long)until*1000);
   FileWrite(file,"tick_size",DoubleToString(SymbolInfoDouble(InpSymbol,SYMBOL_TRADE_TICK_SIZE),12));
   FileWrite(file,"contract_size",DoubleToString(SymbolInfoDouble(InpSymbol,SYMBOL_TRADE_CONTRACT_SIZE),8));
   FileWrite(file,"profit_currency",SymbolInfoString(InpSymbol,SYMBOL_CURRENCY_PROFIT));
   FileWrite(file,"calc_mode",EnumToString((ENUM_SYMBOL_CALC_MODE)SymbolInfoInteger(InpSymbol,SYMBOL_TRADE_CALC_MODE)));
   FileWrite(file,"chart_mode",EnumToString((ENUM_SYMBOL_CHART_MODE)SymbolInfoInteger(InpSymbol,SYMBOL_CHART_MODE)));
   if(InpPricePath) { FileWrite(file,"price_path",true); FileWrite(file,"quote_count",quotes); FileWrite(file,"quotes_until_ms",quote.time_msc); }
   FileWrite(file,"complete",true); FileFlush(file); FileClose(file); Finish(true,"deals_and_closed_m1");
}
