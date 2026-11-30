// R411CausalTickVerify.mq5 — đo lại điểm vào causal-v2 bằng tick thật MT5, có độ trễ và trượt giá theo R.
// Nguồn: SPEC R411 mục 19, 23, 31. Chỉ đọc tick; không gửi lệnh.
// BUY khớp Ask, thoát Bid; SELL khớp Bid, thoát Ask. Dừng lỗ xét trước chốt lời trên cùng tick. Thiếu tick báo 'missing', không thay bằng OHLC.
// Chạy: powershell -NoProfile -ExecutionPolicy Bypass -File scripts\run-script.ps1 -Script BotVang\R411CausalTickVerify -Params 'InpInput=R411\causal_v2_tick_input_v1.csv;InpOutput=R411\causal_v2_tick_d0_s0.csv' -Period M1 -TimeoutMin 30
#property script_show_inputs

input string InpSymbol        = "XAUUSDm";
input string InpInput         = "R411\\causal_v2_tick_input_v1.csv";
input string InpOutput        = "";        // bắt buộc; file đã có thì từ chối
input int    InpDelayMs       = 0;         // độ trễ khớp sau lúc giá chạm mức
input double InpExtraSlipR    = 0.0;       // trượt giá thêm, tính theo R, luôn bất lợi
input double InpStopAtr       = 1.0;       // mốc đo nghiên cứu, không phải luật chốt
input double InpTargetR       = 2.0;       // mốc đo nghiên cứu, không phải luật chốt
input bool   InpSelfTest      = false;
input bool   InpCloseTerminal = false;

struct R411TickOut
  {
   string            status;
   long              trigger_msc;
   long              fill_msc;
   double            entry;
   double            stop;
   double            target;
   double            r;
   long              exit_msc;
   double            mfe_r;
   double            mae_r;
   double            spread;
  };

bool QuoteOk(const MqlTick &q) { return q.bid > 0.0 && q.ask >= q.bid; }

// Kích hoạt khi Bid cắt mức theo đúng phía (tick đầu chỉ làm mốc so sánh); khớp sau độ trễ; đo tới end_msc.
R411TickOut Simulate(const MqlTick &t[], int dir, double level, double atr, long end_msc)
  {
   R411TickOut z;
   z.status = "no_trigger";
   z.trigger_msc = 0;
   z.fill_msc = 0;
   z.entry = 0;
   z.stop = 0;
   z.target = 0;
   z.r = 0;
   z.exit_msc = 0;
   z.mfe_r = 0;
   z.mae_r = 0;
   z.spread = 0;
   double prev = 0.0;
   int start = -1;
   for(int i = 0; i < ArraySize(t); i++)
     {
      if(!QuoteOk(t[i]))
         continue;
      if(t[i].time_msc > end_msc)
         break;
      if(prev > 0.0 && ((dir > 0 && prev >= level && t[i].bid <= level) || (dir < 0 && prev <= level && t[i].bid >= level)))
        {
         start = i;
         break;
        }
      prev = t[i].bid;
     }
   if(start < 0)
      return z;
   z.trigger_msc = t[start].time_msc;
   int fill = -1;
   long wanted = t[start].time_msc + InpDelayMs;
   for(int i = start; i < ArraySize(t); i++)
      if(QuoteOk(t[i]) && t[i].time_msc >= wanted)
        {
         fill = i;
         break;
        }
   if(fill < 0)
     {
      z.status = "missing";
      return z;
     }
   double risk = atr * InpStopAtr;
   z.fill_msc = t[fill].time_msc;
   z.spread = t[fill].ask - t[fill].bid;
   z.entry = (dir > 0 ? t[fill].ask : t[fill].bid) + dir * InpExtraSlipR * risk;
   z.stop = z.entry - dir * risk;
   z.target = z.entry + dir * InpTargetR * risk;
   for(int i = fill; i < ArraySize(t); i++)
     {
      if(!QuoteOk(t[i]))
         continue;
      double p = dir > 0 ? t[i].bid : t[i].ask;
      double move = dir * (p - z.entry) / risk;
      z.mfe_r = MathMax(z.mfe_r, move);
      z.mae_r = MathMax(z.mae_r, -move);
      if(dir * (p - z.stop) <= 0.0)
        {
         // Dừng lỗ khớp theo giá tick thực (Bid với BUY, Ask với SELL), có thể tệ hơn -1R; chốt lời là lệnh giới hạn nên đúng mức.
         z.status = "stop";
         z.r = move;
         z.exit_msc = t[i].time_msc;
         return z;
        }
      if(dir * (p - z.target) >= 0.0)
        {
         z.status = "target";
         z.r = InpTargetR;
         z.exit_msc = t[i].time_msc;
         return z;
        }
      if(t[i].time_msc >= end_msc)
        {
         z.status = "timeout";
         z.r = move;
         z.exit_msc = t[i].time_msc;
         return z;
        }
     }
   z.status = "missing";   // hết tick trước khi có kết quả: không tự suy từ OHLC
   return z;
  }

bool SelfTest()
  {
   MqlTick q[];
   ArrayResize(q, 6);
   for(int i = 0; i < 6; i++)
     {
      ZeroMemory(q[i]);
      q[i].time_msc = 1000 + i * 1000;
      q[i].bid = 101;
      q[i].ask = 101.2;
     }
   q[1].bid = 100.5;
   q[1].ask = 100.7;
   q[2].bid = 99.9;
   q[2].ask = 100.1;
   q[3].bid = 98.8;
   q[3].ask = 99.0;
   R411TickOut a = Simulate(q, 1, 100.0, 1.0, 10000);
   bool ok1 = (a.status == "stop" && MathAbs(a.entry - 100.1) < 1e-9 && MathAbs(a.r + 1.3) < 1e-9);   // Bid 98.8: trượt qua dừng lỗ 99.1
   // SELL: Bid cắt lên 100 → khớp Bid; thoát theo Ask chạm mục tiêu 2R.
   MqlTick s[];
   ArrayResize(s, 4);
   for(int i = 0; i < 4; i++)
     {
      ZeroMemory(s[i]);
      s[i].time_msc = 1000 + i * 1000;
     }
   s[0].bid = 99.5;
   s[0].ask = 99.6;
   s[1].bid = 100.0;
   s[1].ask = 100.1;
   s[2].bid = 99.0;
   s[2].ask = 99.1;
   s[3].bid = 97.8;
   s[3].ask = 97.9;
   R411TickOut b = Simulate(s, -1, 100.0, 1.0, 10000);
   bool ok2 = (b.status == "target" && MathAbs(b.entry - 100.0) < 1e-9 && b.r == 2.0);
   // Hết tick trước kết quả → missing, không fallback.
   MqlTick m[];
   ArrayResize(m, 3);
   for(int i = 0; i < 3; i++)
     {
      ZeroMemory(m[i]);
      m[i].time_msc = 1000 + i * 1000;
      m[i].bid = 100.5 - i * 0.4;
      m[i].ask = m[i].bid + 0.1;
     }
   R411TickOut c = Simulate(m, 1, 100.0, 1.0, 100000);
   bool ok3 = (c.status == "missing");
   PrintFormat("[R411_TICK] self_test buy_stop=%s sell_target=%s missing=%s", ok1 ? "PASS" : "FAIL", ok2 ? "PASS" : "FAIL", ok3 ? "PASS" : "FAIL");
   return ok1 && ok2 && ok3;
  }

void Done(int code)
  {
   if(InpCloseTerminal)
      TerminalClose(code);
  }

void OnStart()
  {
   if(InpSelfTest)
     {
      bool ok = SelfTest();
      PrintFormat("[R411_TICK] TOTAL 3 | %s", ok ? "PASS 3 | FAIL 0" : "FAIL");
      Done(ok ? 0 : 1);
      return;
     }
   if(InpOutput == "" || FileIsExist(InpOutput, FILE_COMMON))
     {
      Print("[R411_TICK] thiếu InpOutput hoặc file đã tồn tại: ", InpOutput);
      Done(1);
      return;
     }
   if(!SymbolSelect(InpSymbol, true))
     {
      Print("[R411_TICK] không chọn được symbol ", InpSymbol);
      Done(1);
      return;
     }
   int rd = FileOpen(InpInput, FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON, 0, CP_UTF8);
   if(rd == INVALID_HANDLE)
     {
      Print("[R411_TICK] không mở được input lỗi=", GetLastError());
      Done(1);
      return;
     }
   string header = FileReadString(rd);
   if(header != "id;tf;bar_time;end_time;dir;level;atr;ohlc_r;road_r")
     {
      FileClose(rd);
      Print("[R411_TICK] header sai: ", header);
      Done(1);
      return;
     }
   int wr = FileOpen(InpOutput, FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON, 0, CP_UTF8);
   if(wr == INVALID_HANDLE)
     {
      FileClose(rd);
      Print("[R411_TICK] không mở được output lỗi=", GetLastError());
      Done(1);
      return;
     }
   FileWriteString(wr, "id;tf;bar_time;dir;level;atr;ohlc_r;status;ticks;trigger_msc;fill_msc;entry;stop;target;tick_r;exit_msc;mfe_r;mae_r;spread\r\n");
   int checked = 0, missing = 0, notrig = 0, invalid = 0, errs = 0;
   double sum = 0;
   while(!FileIsEnding(rd))
     {
      string line = FileReadString(rd);
      if(line == "")
         continue;
      string f[];
      if(StringSplit(line, ';', f) != 9)
        {
         invalid++;
         continue;
        }
      datetime bt = StringToTime(f[2]), et = StringToTime(f[3]);
      int dir = (int)StringToInteger(f[4]);
      double level = StringToDouble(f[5]), atr = StringToDouble(f[6]);
      if(bt <= 0 || et <= bt || (dir != 1 && dir != -1) || level <= 0 || atr <= 0)
        {
         invalid++;
         continue;
        }
      long s_msc = (long)bt * 1000, e_msc = (long)et * 1000;
      MqlTick t[];
      int n = 0, err = 0;
      for(int attempt = 0; attempt < 10; attempt++)   // lịch sử tick đang nạp thì chờ rồi lấy lại
        {
         ResetLastError();
         n = CopyTicksRange(InpSymbol, t, COPY_TICKS_ALL, (ulong)s_msc, (ulong)(e_msc + 5000));
         err = GetLastError();
         if(err == 0)
            break;
         Sleep(1000);
        }
      if(err != 0)   // vẫn lỗi sau khi chờ: coi là thiếu, không dùng phần đã có
        {
         PrintFormat("[R411_TICK] id=%s CopyTicksRange lỗi=%d n=%d", f[0], err, n);
         errs++;
        }
      R411TickOut z;
      if(n <= 0 || err != 0)
        {
         z.status = "missing";
         z.trigger_msc = 0;
         z.fill_msc = 0;
         z.entry = 0;
         z.stop = 0;
         z.target = 0;
         z.r = 0;
         z.exit_msc = 0;
         z.mfe_r = 0;
         z.mae_r = 0;
         z.spread = 0;
        }
      else
        {
         int first = -1;
         for(int i = 0; i < n && first < 0; i++)
            if(QuoteOk(t[i]))
               first = i;
         if(first < 0 || t[first].time_msc - s_msc > 60000)
           {
            z = Simulate(t, dir, level, atr, -1);
            z.status = "missing";
           }
         else
            z = Simulate(t, dir, level, atr, e_msc);
        }
      if(z.status == "missing")
         missing++;
      else
         if(z.status == "no_trigger")
            notrig++;
         else
           {
            checked++;
            sum += z.r;
           }
      FileWriteString(wr, StringFormat("%s;%s;%s;%d;%.3f;%.6f;%s;%s;%d;%I64d;%I64d;%.3f;%.3f;%.3f;%.6f;%I64d;%.6f;%.6f;%.3f\r\n",
                                       f[0], f[1], f[2], dir, level, atr, f[7], z.status, n, z.trigger_msc, z.fill_msc, z.entry, z.stop, z.target,
                                       z.r, z.exit_msc, z.mfe_r, z.mae_r, z.spread));
     }
   FileClose(rd);
   FileClose(wr);
   PrintFormat("[R411_TICK] %s delay=%dms slip=%.3fR checked=%d avgR=%.4f no_trigger=%d missing=%d (lỗi tải tick %d) invalid=%d",
               InpOutput, InpDelayMs, InpExtraSlipR, checked, checked > 0 ? sum / checked : 0.0, notrig, missing, errs, invalid);
   Done(invalid > 0 ? 1 : 0);
  }
