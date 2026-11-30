// Kiểm tài khoản trước khi bật GridStop: demo hay thật, kiểu hedging, mã vàng, chênh lệch giá, phí mỗi lot (đọc từ
// các deal gần nhất). Chỉ đọc, không gửi lệnh. Không in số tài khoản. Ghi ra Common\Files\GridStop\probe.txt.
#property script_show_inputs
#property strict

input string InpSymbol = "XAUUSD";
input int    InpSampleMinutes = 60;
input bool   InpCloseTerminal = true;

void OnStart()
  {
   // MT5 vừa mở chưa đồng bộ tài khoản (số dư 0, chưa thấy lệnh): chờ tối đa 60 giây
   for(int i = 0; i < 120 && (!TerminalInfoInteger(TERMINAL_CONNECTED) || AccountInfoDouble(ACCOUNT_BALANCE) <= 0); i++)
      Sleep(500);
   Sleep(2000);
   int h = FileOpen("GridStop\\probe.txt", FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON);
   Out(h, StringFormat("server=%s company=%s demo=%d margin_mode=%d currency=%s leverage=%d",
                       AccountInfoString(ACCOUNT_SERVER), AccountInfoString(ACCOUNT_COMPANY),
                       (int)(AccountInfoInteger(ACCOUNT_TRADE_MODE) == ACCOUNT_TRADE_MODE_DEMO), (int)AccountInfoInteger(ACCOUNT_MARGIN_MODE),
                       AccountInfoString(ACCOUNT_CURRENCY), (int)AccountInfoInteger(ACCOUNT_LEVERAGE)));
   Out(h, StringFormat("trade_allowed=%d trade_expert=%d", (int)AccountInfoInteger(ACCOUNT_TRADE_ALLOWED), (int)AccountInfoInteger(ACCOUNT_TRADE_EXPERT)));
   Out(h, StringFormat("balance=%.2f equity=%.2f limit_orders=%d orders=%d positions=%d", AccountInfoDouble(ACCOUNT_BALANCE), AccountInfoDouble(ACCOUNT_EQUITY),
                       (int)AccountInfoInteger(ACCOUNT_LIMIT_ORDERS), OrdersTotal(), PositionsTotal()));
   for(int i = 0; i < OrdersTotal(); i++)
     {
      ulong t = OrderGetTicket(i);
      Out(h, StringFormat("order %s type=%d price=%.3f sl=%.3f magic=%I64d", OrderGetString(ORDER_SYMBOL), (int)OrderGetInteger(ORDER_TYPE),
                          OrderGetDouble(ORDER_PRICE_OPEN), OrderGetDouble(ORDER_SL), OrderGetInteger(ORDER_MAGIC)));
     }
   for(int i = 0; i < SymbolsTotal(false); i++)
     {
      string s = SymbolName(i, false);
      if(StringFind(s, "XAUUSD") == 0)
         Out(h, "symbol_available=" + s);
     }
   if(!SymbolSelect(InpSymbol, true))
     {
      Out(h, "SYMBOL_NOT_FOUND " + InpSymbol);
      Finish(h);
      return;
     }
   Out(h, StringFormat("%s digits=%d contract=%.2f vol_min=%.2f vol_step=%.2f stops_level=%d freeze_level=%d trade_mode=%d exec_mode=%d filling=%d expiration=%d swap_long=%.2f swap_short=%.2f",
                       InpSymbol, (int)SymbolInfoInteger(InpSymbol, SYMBOL_DIGITS), SymbolInfoDouble(InpSymbol, SYMBOL_TRADE_CONTRACT_SIZE),
                       SymbolInfoDouble(InpSymbol, SYMBOL_VOLUME_MIN), SymbolInfoDouble(InpSymbol, SYMBOL_VOLUME_STEP),
                       (int)SymbolInfoInteger(InpSymbol, SYMBOL_TRADE_STOPS_LEVEL), (int)SymbolInfoInteger(InpSymbol, SYMBOL_TRADE_FREEZE_LEVEL),
                       (int)SymbolInfoInteger(InpSymbol, SYMBOL_TRADE_MODE), (int)SymbolInfoInteger(InpSymbol, SYMBOL_TRADE_EXEMODE),
                       (int)SymbolInfoInteger(InpSymbol, SYMBOL_FILLING_MODE), (int)SymbolInfoInteger(InpSymbol, SYMBOL_EXPIRATION_MODE),
                       SymbolInfoDouble(InpSymbol, SYMBOL_SWAP_LONG), SymbolInfoDouble(InpSymbol, SYMBOL_SWAP_SHORT)));
   // chênh lệch giá trong InpSampleMinutes phút gần nhất (tick thật)
   MqlTick ticks[];
   ulong to = (ulong)TimeCurrent() * 1000;
   int n = CopyTicksRange(InpSymbol, ticks, COPY_TICKS_ALL, to - (ulong)InpSampleMinutes * 60 * 1000, to);
   if(n > 0)
     {
      double sp[];
      ArrayResize(sp, n);
      for(int i = 0; i < n; i++)
         sp[i] = ticks[i].ask - ticks[i].bid;
      ArraySort(sp);
      Out(h, StringFormat("spread_last_%dmin ticks=%d min=%.3f p50=%.3f p90=%.3f max=%.3f", InpSampleMinutes, n, sp[0], sp[n / 2], sp[(int)(n * 0.9)], sp[n - 1]));
     }
   else
      Out(h, "spread_sample_failed error=" + (string)GetLastError());
   // phí của các deal gần nhất (7 ngày)
   HistorySelect(TimeCurrent() - 7 * 86400, TimeCurrent() + 60);
   int deals = HistoryDealsTotal();
   Out(h, StringFormat("deals_7d=%d (last 6 shown)", deals));
   for(int i = MathMax(0, deals - 6); i < deals; i++)
     {
      ulong d = HistoryDealGetTicket(i);
      if(HistoryDealGetString(d, DEAL_SYMBOL) == "")
         continue;
      Out(h, StringFormat("deal %s %s entry=%d vol=%.2f price=%.3f profit=%.2f commission=%.2f fee=%.2f swap=%.2f",
                          TimeToString((datetime)HistoryDealGetInteger(d, DEAL_TIME), TIME_DATE | TIME_SECONDS), HistoryDealGetString(d, DEAL_SYMBOL),
                          (int)HistoryDealGetInteger(d, DEAL_ENTRY), HistoryDealGetDouble(d, DEAL_VOLUME), HistoryDealGetDouble(d, DEAL_PRICE),
                          HistoryDealGetDouble(d, DEAL_PROFIT), HistoryDealGetDouble(d, DEAL_COMMISSION), HistoryDealGetDouble(d, DEAL_FEE),
                          HistoryDealGetDouble(d, DEAL_SWAP)));
     }
   Finish(h);
  }

void Out(const int h, const string line)
  {
   Print("[GRIDSTOP_PROBE] ", line);
   if(h != INVALID_HANDLE)
      FileWriteString(h, line + "\r\n");
  }

void Finish(const int h)
  {
   if(h != INVALID_HANDLE)
      FileClose(h);
   if(InpCloseTerminal)
      TerminalClose(0);
  }
