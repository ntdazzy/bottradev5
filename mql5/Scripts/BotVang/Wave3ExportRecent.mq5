// Export recent XAUUSDm M1 unseen by Wave3 research dataset.
#property script_show_inputs
input string InpSymbol="XAUUSDm";
input string InpOutput="Wave3\\wave3_xau_recent_20260930.csv";
input string InpFrom="2026.09.30 00:00:00";
input string InpTo="2026.10.02 23:59:59";
input bool InpCloseTerminal=true;
void Done(int code){ if(InpCloseTerminal) TerminalClose(code); }
void OnStart()
  {
   if(!SymbolSelect(InpSymbol,true)){ Print("[W3_RECENT] symbol fail"); Done(1); return; }
   if(FileIsExist(InpOutput,FILE_COMMON)){ Print("[W3_RECENT] output exists"); Done(1); return; }
   datetime from=StringToTime(InpFrom),to=StringToTime(InpTo);
   MqlRates r[]; int n=-1;
   for(int k=0;k<20;k++)
     {
      ResetLastError(); n=CopyRates(InpSymbol,PERIOD_M1,from,to,r);
      if(n>10) break;
      PrintFormat("[W3_RECENT] retry n=%d err=%d",n,GetLastError()); Sleep(1000);
     }
   if(n<=0){ PrintFormat("[W3_RECENT] no data err=%d",GetLastError()); Done(2); return; }
   ArraySetAsSeries(r,false);
   int fh=FileOpen(InpOutput,FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,';',CP_UTF8);
   if(fh==INVALID_HANDLE){ Print("[W3_RECENT] file fail"); Done(3); return; }
   FileWrite(fh,"time","open","high","low","close","spread_price");
   double point=SymbolInfoDouble(InpSymbol,SYMBOL_POINT);
   for(int i=0;i<n;i++)
      FileWrite(fh,TimeToString(r[i].time,TIME_DATE|TIME_SECONDS),
         DoubleToString(r[i].open,6),DoubleToString(r[i].high,6),
         DoubleToString(r[i].low,6),DoubleToString(r[i].close,6),
         DoubleToString((double)r[i].spread*point,6));
   FileClose(fh);
   PrintFormat("[W3_RECENT] bars=%d first=%s last=%s output=%s",n,
      TimeToString(r[0].time),TimeToString(r[n-1].time),InpOutput);
   Done(0);
  }
