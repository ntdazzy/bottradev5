// Xuất nến XAUUSDm để nghiên cứu 411/Rare SnR. Chỉ đọc dữ liệu, không giao dịch.
#property script_show_inputs

input string InpSymbol = "XAUUSDm";
input datetime InpFrom = D'2023.01.01 00:00:00';
input datetime InpTo = D'2026.12.31 23:59:59';
input bool InpCloseTerminal = false;

string TfName(ENUM_TIMEFRAMES tf)
  {
   if(tf == PERIOD_M1)  return "M1";
   if(tf == PERIOD_M5)  return "M5";
   if(tf == PERIOD_M15) return "M15";
   if(tf == PERIOD_M30) return "M30";
   if(tf == PERIOD_H1)  return "H1";
   if(tf == PERIOD_H4)  return "H4";
   if(tf == PERIOD_D1)  return "D1";
   if(tf == PERIOD_W1)  return "W1";
   return IntegerToString((int)tf);
  }

bool ExportTf(ENUM_TIMEFRAMES tf)
  {
   MqlRates r[];
   ArraySetAsSeries(r, false);
   int n = CopyRates(InpSymbol, tf, InpFrom, InpTo, r);
   if(n <= 0)
     {
      PrintFormat("[R411Export] %s CopyRates lỗi=%d", TfName(tf), GetLastError());
      return false;
     }
   string file = "R411\\candles_" + InpSymbol + "_" + TfName(tf) + ".csv";
   int h = FileOpen(file, FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON, ';', CP_UTF8);
   if(h == INVALID_HANDLE)
     {
      PrintFormat("[R411Export] không mở được %s lỗi=%d", file, GetLastError());
      return false;
     }
   FileWrite(h, "time", "open", "high", "low", "close", "tick_volume", "spread", "real_volume");
   for(int i = 0; i < n; i++)
      FileWrite(h,
                TimeToString(r[i].time, TIME_DATE|TIME_MINUTES|TIME_SECONDS),
                DoubleToString(r[i].open, _Digits),
                DoubleToString(r[i].high, _Digits),
                DoubleToString(r[i].low, _Digits),
                DoubleToString(r[i].close, _Digits),
                (long)r[i].tick_volume,
                r[i].spread,
                (long)r[i].real_volume);
   FileClose(h);
   PrintFormat("[R411Export] %s: %d nến -> Common\\Files\\%s", TfName(tf), n, file);
   return true;
  }

void OnStart()
  {
   if(!SymbolSelect(InpSymbol, true))
     {
      Print("[R411Export] không chọn được symbol ", InpSymbol);
      if(InpCloseTerminal) TerminalClose(1);
      return;
     }
   ENUM_TIMEFRAMES tfs[] = {PERIOD_M1, PERIOD_M5, PERIOD_M15, PERIOD_M30, PERIOD_H1, PERIOD_H4, PERIOD_D1, PERIOD_W1};
   int ok = 0;
   for(int i = 0; i < ArraySize(tfs); i++)
      if(ExportTf(tfs[i])) ok++;
   PrintFormat("[R411Export] hoàn tất %d/%d khung.", ok, ArraySize(tfs));
   if(InpCloseTerminal) TerminalClose(ok == ArraySize(tfs) ? 0 : 2);
  }
