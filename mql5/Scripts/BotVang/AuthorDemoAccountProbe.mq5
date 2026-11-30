#property strict
#include <BotVang/AuthorDemo/Contract.mqh>
input string InpRun="";
input bool InpCloseTerminal=true;

void OnStart(void)
{
   if(InpRun=="" || StringFind(InpRun,"..")>=0 || StringFind(InpRun,"\\")>=0 || StringFind(InpRun,"/")>=0) return;
   for(int i=0;i<120 && (!TerminalInfoInteger(TERMINAL_CONNECTED)||AccountInfoDouble(ACCOUNT_BALANCE)<=0);i++) Sleep(500);
   SymbolSelect("BTCUSD",true); SymbolSelect("XAUUSD",true);
   for(int i=0;i<120;i++)
   {
      MqlTick warm; ZeroMemory(warm);
      if(SymbolInfoTick("BTCUSD",warm)&&warm.bid>0&&warm.ask>=warm.bid&&warm.time_msc>0) break;
      Sleep(500);
   }
   string path="ResearchSignals\\demo123\\probes\\"+InpRun+".csv";
   if(FileIsExist(path,FILE_COMMON)) { Print("[AUTHOR_DEMO_PROBE] event=FAILED type=output_exists"); if(InpCloseTerminal) TerminalClose(1); return; }
   int file=FileOpen(path,FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8);
   if(file==INVALID_HANDLE) { PrintFormat("[AUTHOR_DEMO_PROBE] event=FAILED type=file code=%d",GetLastError()); if(InpCloseTerminal) TerminalClose(1); return; }
   FileWrite(file,"key","value");
   FileWrite(file,"connected",TerminalInfoInteger(TERMINAL_CONNECTED));
   FileWrite(file,"account_last4",StringFormat("%04d",(int)(AccountInfoInteger(ACCOUNT_LOGIN)%10000)));
   FileWrite(file,"account_key",DHash((string)AccountInfoInteger(ACCOUNT_LOGIN)+"|"+AccountInfoString(ACCOUNT_SERVER)));
   FileWrite(file,"demo",AccountInfoInteger(ACCOUNT_TRADE_MODE)==ACCOUNT_TRADE_MODE_DEMO);
   FileWrite(file,"hedging",AccountInfoInteger(ACCOUNT_MARGIN_MODE)==ACCOUNT_MARGIN_MODE_RETAIL_HEDGING);
   FileWrite(file,"server",AccountInfoString(ACCOUNT_SERVER));
   FileWrite(file,"company",AccountInfoString(ACCOUNT_COMPANY));
   FileWrite(file,"currency",AccountInfoString(ACCOUNT_CURRENCY));
   FileWrite(file,"balance",DoubleToString(AccountInfoDouble(ACCOUNT_BALANCE),2));
   FileWrite(file,"equity",DoubleToString(AccountInfoDouble(ACCOUNT_EQUITY),2));
   FileWrite(file,"leverage",AccountInfoInteger(ACCOUNT_LEVERAGE));
   FileWrite(file,"trade_allowed",AccountInfoInteger(ACCOUNT_TRADE_ALLOWED));
   FileWrite(file,"trade_expert",AccountInfoInteger(ACCOUNT_TRADE_EXPERT));
   FileWrite(file,"positions",PositionsTotal()); FileWrite(file,"orders",OrdersTotal());
   FileWrite(file,"broker_time",TimeCurrent());
   if(HistorySelect(TimeCurrent()-86400,TimeCurrent()+1))
   {
      for(int i=0;i<HistoryDealsTotal();i++)
      {
         ulong deal=HistoryDealGetTicket(i),magic=(ulong)HistoryDealGetInteger(deal,DEAL_MAGIC);
         if(magic<DMagic(1)||magic>DMagic(3)) continue;
         string detail=StringFormat("{\"deal\":%I64u,\"position\":%I64d,\"time_ms\":%I64d,\"symbol\":\"%s\",\"entry\":%I64d,\"volume\":%.8f,\"price\":%.8f,\"profit\":%.8f,\"commission\":%.8f,\"swap\":%.8f,\"fee\":%.8f}",
            deal,HistoryDealGetInteger(deal,DEAL_POSITION_ID),HistoryDealGetInteger(deal,DEAL_TIME_MSC),HistoryDealGetString(deal,DEAL_SYMBOL),
            HistoryDealGetInteger(deal,DEAL_ENTRY),HistoryDealGetDouble(deal,DEAL_VOLUME),HistoryDealGetDouble(deal,DEAL_PRICE),
            HistoryDealGetDouble(deal,DEAL_PROFIT),HistoryDealGetDouble(deal,DEAL_COMMISSION),HistoryDealGetDouble(deal,DEAL_SWAP),HistoryDealGetDouble(deal,DEAL_FEE));
         uchar data[],key[],encoded[];
         int bytes=StringToCharArray(detail,data,0,WHOLE_ARRAY,CP_UTF8); if(bytes>0) ArrayResize(data,bytes-1);
         if(CryptEncode(CRYPT_BASE64,data,key,encoded)>0)
            FileWrite(file,"owned_deal_b64",CharArrayToString(encoded,0,WHOLE_ARRAY,CP_UTF8));
         else PrintFormat("[AUTHOR_DEMO_PROBE] event=HISTORY_EXPORT_FAILED type=encode code=%d",GetLastError());
      }
   }
   for(int i=0;i<SymbolsTotal(false);i++)
   {
      string symbol=SymbolName(i,false);
      if(StringFind(symbol,"XAUUSD")!=0 && StringFind(symbol,"BTCUSD")!=0) continue;
      SymbolSelect(symbol,true); MqlTick q; ZeroMemory(q); SymbolInfoTick(symbol,q);
      FileWrite(file,"symbol",symbol);
      FileWrite(file,symbol+".quote_ms",q.time_msc); FileWrite(file,symbol+".bid",DoubleToString(q.bid,8));
      FileWrite(file,symbol+".ask",DoubleToString(q.ask,8));
      FileWrite(file,symbol+".min_lot",SymbolInfoDouble(symbol,SYMBOL_VOLUME_MIN));
      FileWrite(file,symbol+".step_lot",SymbolInfoDouble(symbol,SYMBOL_VOLUME_STEP));
      FileWrite(file,symbol+".tick_size",SymbolInfoDouble(symbol,SYMBOL_TRADE_TICK_SIZE));
      FileWrite(file,symbol+".stops_points",SymbolInfoInteger(symbol,SYMBOL_TRADE_STOPS_LEVEL));
      FileWrite(file,symbol+".trade_mode",SymbolInfoInteger(symbol,SYMBOL_TRADE_MODE));
   }
   FileFlush(file); FileClose(file);
   PrintFormat("[AUTHOR_DEMO_PROBE] event=DONE authority=READ_ONLY output=%s",path);
   if(InpCloseTerminal) TerminalClose(0);
}
