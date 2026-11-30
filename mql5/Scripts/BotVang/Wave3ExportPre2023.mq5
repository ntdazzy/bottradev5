// Export XAUUSDm M1 2020-2022 to Common Files for true pre-2023 holdout validation.
#property script_show_inputs
input string InpSymbol="XAUUSDm";
input string InpOutput="Wave3\\wave3_pre2023_m1.csv";
input int InpStartYear=2020;
input int InpEndYear=2022;
input bool InpCloseTerminal=true;

void Done(int code){ if(InpCloseTerminal) TerminalClose(code); }

void OnStart()
  {
   if(!SymbolSelect(InpSymbol,true)){ Print("[W3_EXPORT] SymbolSelect fail"); Done(1); return; }
   if(FileIsExist(InpOutput,FILE_COMMON)){ Print("[W3_EXPORT] output exists: ",InpOutput); Done(1); return; }
   int fh=FileOpen(InpOutput,FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,';',CP_UTF8);
   if(fh==INVALID_HANDLE){ Print("[W3_EXPORT] FileOpen fail ",GetLastError()); Done(1); return; }
   FileWrite(fh,"time","open","high","low","close","spread_price");
   long total=0; int bad=0;
   for(int y=InpStartYear;y<=InpEndYear;y++)
     {
      string a=StringFormat("%04d.01.01 00:00:00",y);
      string b=StringFormat("%04d.12.31 23:59:59",y);
      datetime from=StringToTime(a),to=StringToTime(b);
      MqlRates r[]; int n=-1;
      for(int k=0;k<20;k++)
        {
         ResetLastError(); n=CopyRates(InpSymbol,PERIOD_M1,from,to,r);
         if(n>1000) break;
         PrintFormat("[W3_EXPORT] retry year=%d n=%d err=%d",y,n,GetLastError());
         Sleep(1500);
        }
      if(n<=0){ bad++; PrintFormat("[W3_EXPORT] no data year=%d err=%d",y,GetLastError()); continue; }
      ArraySetAsSeries(r,false);
      double point=SymbolInfoDouble(InpSymbol,SYMBOL_POINT);
      for(int i=0;i<n;i++)
        FileWrite(fh,TimeToString(r[i].time,TIME_DATE|TIME_SECONDS),DoubleToString(r[i].open,6),DoubleToString(r[i].high,6),DoubleToString(r[i].low,6),DoubleToString(r[i].close,6),DoubleToString((double)r[i].spread*point,6));
      total+=n; PrintFormat("[W3_EXPORT] year=%d bars=%d first=%s last=%s",y,n,TimeToString(r[0].time),TimeToString(r[n-1].time));
      FileFlush(fh);
     }
   FileClose(fh);
   PrintFormat("[W3_EXPORT] total=%I64d badYears=%d output=%s",total,bad,InpOutput);
   Done(bad==0?0:2);
  }
