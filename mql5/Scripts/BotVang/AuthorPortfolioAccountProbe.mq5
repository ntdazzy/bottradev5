#property strict
#include <BotVang/AuthorPortfolio/Contract.mqh>
input string InpRun="";
input bool InpCloseTerminal=true;
void OnStart(void)
{
   if(!DSafeName(InpRun)) return;
   for(int i=0;i<120&&(!TerminalInfoInteger(TERMINAL_CONNECTED)||AccountInfoDouble(ACCOUNT_BALANCE)<=0);i++) Sleep(500);
   SymbolSelect("BTCUSD",true); SymbolSelect("XAUUSD",true);
   for(int i=0;i<120;i++)
   {
      MqlTick q; ZeroMemory(q); if(SymbolInfoTick("BTCUSD",q)&&q.bid>0&&q.ask>=q.bid&&q.time_msc>0) break; Sleep(500);
   }
   string path="ResearchSignals\\portfolio126\\probes\\"+InpRun+".csv";
   if(FileIsExist(path,FILE_COMMON)) { if(InpCloseTerminal) TerminalClose(1); return; }
   int f=FileOpen(path,FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8);
   if(f==INVALID_HANDLE) { PrintFormat("[PORTFOLIO_PROBE] event=FAILED type=file code=%d",GetLastError()); if(InpCloseTerminal) TerminalClose(1); return; }
   FileWrite(f,"key","value"); FileWrite(f,"connected",TerminalInfoInteger(TERMINAL_CONNECTED));
   FileWrite(f,"account_last4",StringFormat("%04d",(int)(AccountInfoInteger(ACCOUNT_LOGIN)%10000)));
   FileWrite(f,"account_key",DHash((string)AccountInfoInteger(ACCOUNT_LOGIN)+"|"+AccountInfoString(ACCOUNT_SERVER)));
   FileWrite(f,"demo",AccountInfoInteger(ACCOUNT_TRADE_MODE)==ACCOUNT_TRADE_MODE_DEMO);
   FileWrite(f,"hedging",AccountInfoInteger(ACCOUNT_MARGIN_MODE)==ACCOUNT_MARGIN_MODE_RETAIL_HEDGING);
   FileWrite(f,"server",AccountInfoString(ACCOUNT_SERVER)); FileWrite(f,"currency",AccountInfoString(ACCOUNT_CURRENCY));
   FileWrite(f,"balance",DoubleToString(AccountInfoDouble(ACCOUNT_BALANCE),2)); FileWrite(f,"equity",DoubleToString(AccountInfoDouble(ACCOUNT_EQUITY),2));
   FileWrite(f,"trade_allowed",AccountInfoInteger(ACCOUNT_TRADE_ALLOWED)); FileWrite(f,"trade_expert",AccountInfoInteger(ACCOUNT_TRADE_EXPERT));
   FileWrite(f,"positions",PositionsTotal()); FileWrite(f,"orders",OrdersTotal()); FileWrite(f,"broker_time",TimeCurrent());
   if(HistorySelect(TimeCurrent()-86400,TimeCurrent()+1))
   {
      for(int i=0;i<HistoryDealsTotal();i++)
      {
         ulong deal=HistoryDealGetTicket(i),magic=(ulong)HistoryDealGetInteger(deal,DEAL_MAGIC); if(magic<DMagic(1)||magic>DMagic(26)) continue;
         string detail=StringFormat("{\"deal\":%I64u,\"position\":%I64d,\"time_ms\":%I64d,\"symbol\":\"%s\",\"entry\":%I64d,\"volume\":%.8f,\"price\":%.8f,\"profit\":%.8f,\"commission\":%.8f,\"swap\":%.8f,\"fee\":%.8f}",
            deal,HistoryDealGetInteger(deal,DEAL_POSITION_ID),HistoryDealGetInteger(deal,DEAL_TIME_MSC),HistoryDealGetString(deal,DEAL_SYMBOL),
            HistoryDealGetInteger(deal,DEAL_ENTRY),HistoryDealGetDouble(deal,DEAL_VOLUME),HistoryDealGetDouble(deal,DEAL_PRICE),
            HistoryDealGetDouble(deal,DEAL_PROFIT),HistoryDealGetDouble(deal,DEAL_COMMISSION),HistoryDealGetDouble(deal,DEAL_SWAP),HistoryDealGetDouble(deal,DEAL_FEE));
         uchar data[],key[],encoded[]; int n=StringToCharArray(detail,data,0,WHOLE_ARRAY,CP_UTF8); if(n>0) ArrayResize(data,n-1);
         if(CryptEncode(CRYPT_BASE64,data,key,encoded)>0) FileWrite(f,"owned_deal_b64",CharArrayToString(encoded,0,WHOLE_ARRAY,CP_UTF8));
         else PrintFormat("[PORTFOLIO_PROBE] event=FAILED type=encode code=%d",GetLastError());
      }
   }
   else PrintFormat("[PORTFOLIO_PROBE] event=FAILED type=history code=%d",GetLastError());
   for(int i=0;i<SymbolsTotal(false);i++)
   {
      string symbol=SymbolName(i,false); if(StringFind(symbol,"XAUUSD")!=0&&StringFind(symbol,"BTCUSD")!=0) continue;
      SymbolSelect(symbol,true); MqlTick q; ZeroMemory(q); SymbolInfoTick(symbol,q);
      FileWrite(f,"symbol",symbol); FileWrite(f,symbol+".quote_ms",q.time_msc); FileWrite(f,symbol+".bid",DoubleToString(q.bid,8));
      FileWrite(f,symbol+".ask",DoubleToString(q.ask,8)); FileWrite(f,symbol+".min_lot",SymbolInfoDouble(symbol,SYMBOL_VOLUME_MIN));
      FileWrite(f,symbol+".step_lot",SymbolInfoDouble(symbol,SYMBOL_VOLUME_STEP)); FileWrite(f,symbol+".tick_size",SymbolInfoDouble(symbol,SYMBOL_TRADE_TICK_SIZE));
   }
   FileFlush(f); FileClose(f); Print("[PORTFOLIO_PROBE] event=DONE authority=READ_ONLY"); if(InpCloseTerminal) TerminalClose(0);
}
