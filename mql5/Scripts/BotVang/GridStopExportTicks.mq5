// Xuất tick thật (giờ ms, giá bán, giá mua) của một mã ra tệp nhị phân theo từng tháng để nghiên cứu GridStop ngoài MT5.
// Mỗi tick 16 byte: int64 time_msc, int32 bid*1000, int32 ask*1000 (vàng 3 chữ số lẻ). Ghi vào Common\Files\GridStop\ticks\.
// Chỉ đọc dữ liệu, không gửi lệnh.
#property script_show_inputs
#property strict

input string   InpSymbol = "XAUUSDm";
input datetime InpFrom = D'2026.06.01';
input datetime InpTo = D'2026.10.01';
input bool     InpCloseTerminal = true;

void OnStart()
  {
   SymbolSelect(InpSymbol, true);
   MqlDateTime d;
   TimeToStruct(InpFrom, d);
   d.day = 1;
   d.hour = 0;
   d.min = 0;
   d.sec = 0;
   for(datetime month = StructToTime(d); month < InpTo;)
     {
      MqlDateTime n;
      TimeToStruct(month, n);
      n.mon++;
      if(n.mon > 12)
        {
         n.mon = 1;
         n.year++;
        }
      datetime next = StructToTime(n);
      string name = StringFormat("GridStop\\ticks\\%s_%04d%02d.bin", InpSymbol, n.mon == 1 ? n.year - 1 : n.year, n.mon == 1 ? 12 : n.mon - 1);
      int h = FileOpen(name, FILE_WRITE | FILE_BIN | FILE_COMMON);
      if(h == INVALID_HANDLE)
        {
         PrintFormat("[GRIDSTOP_TICKS] OPEN_FAILED %s error=%d", name, GetLastError());
         break;
        }
      long total = 0;
      for(datetime day = month; day < next && day < InpTo; day += 86400)
        {
         MqlTick t[];
         int got = -1;
         for(int attempt = 0; attempt < 30 && got < 0; attempt++)
           {
            got = CopyTicksRange(InpSymbol, t, COPY_TICKS_ALL, (ulong)day * 1000, (ulong)(day + 86400) * 1000 - 1);
            if(got < 0)
               Sleep(1000);
           }
         if(got < 0)
           {
            PrintFormat("[GRIDSTOP_TICKS] COPY_FAILED %s error=%d", TimeToString(day), GetLastError());
            continue;
           }
         for(int i = 0; i < got; i++)
           {
            if(t[i].bid <= 0 || t[i].ask <= 0)
               continue;
            FileWriteLong(h, t[i].time_msc);
            FileWriteInteger(h, (int)MathRound(t[i].bid * 1000), INT_VALUE);
            FileWriteInteger(h, (int)MathRound(t[i].ask * 1000), INT_VALUE);
            total++;
           }
        }
      FileClose(h);
      PrintFormat("[GRIDSTOP_TICKS] DONE %s ticks=%I64d", name, total);
      month = next;
     }
   if(InpCloseTerminal)
      TerminalClose(0);
  }
