// Tạo mã giả <nguồn>_Z0 có chênh lệch giá kiểu tài khoản Zero để đo GridStop trên máy thử.
// Chép thông số mã gốc, lấy tick thật của mã gốc; giá mua = giá bán + max(InpMinSpread, chênh lệch gốc - InpMarkup).
// Mặc định 0,04 và 0,22: Zero demo đo 08/10 luôn 0,04 khi Standard (XAUUSDm) thường 0,26; lúc tin chênh lệch Zero nở theo.
// Chỉ dùng cho máy thử; không gửi lệnh. Ghi kết quả ra nhật ký Experts.
#property script_show_inputs
#property strict

input string   InpSource = "XAUUSDm";
input datetime InpFrom = D'2026.09.01';
input datetime InpTo = D'2026.10.01';
input double   InpMinSpread = 0.04;
input double   InpMarkup = 0.22;
input bool     InpCloseTerminal = true;

void OnStart()
  {
   string name = InpSource + "_Z0";
   bool exists = false;
   SymbolExist(name, exists);
   if(!exists && !CustomSymbolCreate(name, "BotVang", InpSource))
     {
      PrintFormat("[GRIDSTOP_Z0] CREATE_FAILED %s error=%d", name, GetLastError());
      Finish();
      return;
     }
   CustomSymbolSetInteger(name, SYMBOL_SPREAD_FLOAT, false);
   CustomSymbolSetInteger(name, SYMBOL_SPREAD, 0);
   SymbolSelect(InpSource, true);
   long total = 0;
   // tải theo từng ngày để không vượt giới hạn bộ nhớ; chờ máy chủ đồng bộ tick
   for(datetime day = InpFrom; day < InpTo; day += 86400)
     {
      MqlTick ticks[];
      datetime end = day + 86400 < InpTo ? day + 86400 : InpTo;
      ulong a = (ulong)day * 1000, b = (ulong)end * 1000 - 1;
      int n = -1;
      for(int attempt = 0; attempt < 30 && n < 0; attempt++)
        {
         n = CopyTicksRange(InpSource, ticks, COPY_TICKS_ALL, a, b);
         if(n < 0)
            Sleep(1000);
        }
      if(n < 0)
        {
         PrintFormat("[GRIDSTOP_Z0] COPY_FAILED %s error=%d", TimeToString(day), GetLastError());
         Finish();
         return;
        }
      int kept = 0;
      for(int i = 0; i < n; i++)
        {
         if(ticks[i].bid <= 0)
            continue;
         ticks[kept] = ticks[i];
         ticks[kept].ask = ticks[kept].bid + MathMax(InpMinSpread, ticks[i].ask - ticks[i].bid - InpMarkup);
         ticks[kept].flags = TICK_FLAG_BID | TICK_FLAG_ASK;
         kept++;
        }
      ArrayResize(ticks, kept);
      if(kept > 0 && CustomTicksReplace(name, (long)a, (long)b, ticks) < 0)
        {
         PrintFormat("[GRIDSTOP_Z0] REPLACE_FAILED %s error=%d", TimeToString(day), GetLastError());
         Finish();
         return;
        }
      total += kept;
     }
   PrintFormat("[GRIDSTOP_Z0] DONE %s ticks=%I64d from=%s to=%s", name, total, TimeToString(InpFrom), TimeToString(InpTo));
   Finish();
  }

void Finish()
  {
   if(InpCloseTerminal)
      TerminalClose(0);
  }
