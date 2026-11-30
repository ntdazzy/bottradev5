// GoldLevels 1.00 (20/10/2026): tái tạo kiểu đánh của Gold Trade Pro (Profalgo) CHỈ từ bằng chứng công khai hợp lệ — mô tả của chính tác giả
// trên trang MQL5 (bình luận, nhật ký cập nhật), hồ sơ lệnh thật Myfxbook / MQL5 signal, đối chiếu giá lệnh chờ người dùng đăng với nến
// (local/ea-research-20261020-breakout/systems/REPORT.md mục A, D, E). KHÔNG dùng mã dịch ngược. Mọi con số dưới đây là giả thuyết.
// 1) Mỗi "chiến lược con" (tối đa 8, InpSets) = (khung, L, P, e, s, t). Mức = đỉnh cao nhất / đáy thấp nhất của L nến khung đó ĐÃ ĐÓNG.
//    Chỉ đặt lệnh chờ khi giá đã lùi xa mức ≥ P × ATR(InpAtrPeriod) của khung đó. Buy stop tại đỉnh + e×ATR, sell stop tại đáy − e×ATR,
//    dừng lỗ s×ATR và chốt lời t×ATR gắn sẵn trên lệnh. Mức lăn sang mức mới (gần hơn) thì dời lệnh chờ; mức mới quá gần giá thì xóa.
//    Mỗi bộ mỗi chiều tối đa 1 lệnh chờ + 1 vị thế; magic = InpMagic + số bộ; cần tài khoản hedging (nhiều bộ có thể khớp cùng lúc).
// 2) Quản lý: lời ≥ InpBeAtr × ATR → dời dừng lỗ về giá vào; lời ≥ InpTrailAtr × ATR → bám dừng theo đáy/đỉnh InpTrailBars nến InpTrailTf
//    đã đóng; nến InpFakeTf chứa lúc khớp đóng ngược chiều so với giá vào → đóng lệnh (lọc phá vỡ giả); giữ tối đa InpMaxHoldH giờ.
// 3) Lọc: chênh lệch mua/bán ≤ InpMaxSpread khi đặt lệnh chờ; tin mạnh trong tệp InpNewsFile: từ InpNewsBefore phút trước tới
//    InpNewsAfter phút sau thì xóa lệnh chờ, không đặt mới; thứ sáu từ giờ InpFridayHour: đóng hết vị thế, xóa lệnh chờ.
// 4) Lot cố định InpLot, hoặc InpRiskPct % số dư mất khi chạm dừng lỗ (OrderCalcProfit, làm tròn xuống; dưới lot tối thiểu thì bỏ).
// Sổ lệnh Common\Files\<InpFolder>\opens.csv, trades.csv; dòng [GOLDLEVELS] SUMMARY. Chỉ chạy demo / máy thử.
#property strict
#property version     "1.00"
#property description "GoldLevels 1.00: tái tạo kiểu Gold Trade Pro từ thông tin công khai — 8 bộ phá vỡ đỉnh/đáy ngày bằng lệnh chờ, dời hòa vốn, bám dừng đỉnh/đáy, lọc phá vỡ giả. Chỉ demo/máy thử."
#include <Trade/Trade.mqh>
#include <BotVang/SmcBot/News.mqh>

input string   InpSets = "1440,15,1.0,0,0.4,0.6;1440,20,1.5,0,0.5,0.7;1440,30,2.0,0,0.5,0.8;1440,40,2.0,0.05,0.6,0.8;1440,50,2.5,0,0.4,0.6;1440,10,1.0,0.05,0.3,0.5;1440,25,1.0,0,0.7,0.8;240,30,1.0,0,0.25,0.4"; // Bộ: khung(phút),L,P,e,s,t ; ...
input string   InpEnabled = "11111111";          // Bật/tắt từng bộ theo thứ tự (1 = bật)
input int      InpAtrPeriod = 14;                // Số nến ATR (khung của từng bộ)
input double   InpBeAtr = 0.25;                  // Lời ≥ bấy nhiêu × ATR thì dời dừng lỗ về giá vào (0 = tắt)
input double   InpTrailAtr = 0.40;               // Lời ≥ bấy nhiêu × ATR thì bám dừng theo đáy/đỉnh (0 = tắt)
input ENUM_TIMEFRAMES InpTrailTf = PERIOD_H1;   // Khung nến bám dừng
input int      InpTrailBars = 3;                 // Bám theo đáy/đỉnh của bấy nhiêu nến đã đóng
input bool     InpFakeExit = true;               // Lọc phá vỡ giả: nến chứa lúc khớp đóng ngược chiều thì đóng lệnh
input ENUM_TIMEFRAMES InpFakeTf = PERIOD_M30;   // Khung nến lọc phá vỡ giả
input int      InpMaxHoldH = 48;                 // Giữ lệnh tối đa (giờ; 0 = không giới hạn)
input double   InpMaxSpread = 1.0;               // Chênh lệch mua/bán tối đa khi đặt lệnh chờ (giá)
input string   InpNewsFile = "SmcBot\\news.csv"; // Lịch tin mạnh trong Common\Files ("" = tắt)
input int      InpNewsBefore = 10;               // Phút trước tin
input int      InpNewsAfter = 240;               // Phút sau tin
input bool     InpUseCalendar = true;            // Chạy thật: thêm lịch kinh tế MT5 (mọi tin USD mức quan trọng cao); máy thử bỏ qua
input int      InpFridayHour = 22;               // Thứ sáu từ giờ sàn này: đóng hết, xóa lệnh chờ (24 = tắt)
input double   InpLevelShiftAtr = 0.0;           // KIỂM CHỨNG: dời mức vào trong biên bấy nhiêu × ATR (mức giả; 0 = mức thật)
input double   InpLot = 0.01;                    // Lot cố định mỗi lệnh
input double   InpRiskPct = 0.0;                 // > 0: lot = % số dư mất khi chạm dừng lỗ (thay lot cố định)
input int      InpMaxPositions = 16;             // Tổng số vị thế mở tối đa
input long     InpMagic = 20261100;              // Magic gốc (bộ k dùng InpMagic + k)
input string   InpFolder = "GoldLevels\\demo\\GOLDLEVELS-1"; // Thư mục sổ lệnh (Common\Files)
input bool     InpJournal = true;                // Ghi sổ lệnh

#define MAXSETS 8

struct SetCfg { ENUM_TIMEFRAMES tf; int L, atrH; double P, e, s, t; bool on; };
struct Plan   { ulong order; int set, side; double level, atr; };
struct Pos    { long id; int set, side; datetime time; double entry, sl0, tp0, atr, lot, profit, swap, comm; bool fakeDone, be, trailed; string why; };

CTrade   trade;
CSbNews  news;
SetCfg   sets[];
Plan     plans[];
Pos      poss[];
int      nSets = 0, nPlaced = 0;
bool     newsOn = false;
datetime lastCheck = 0, retryAt = 0;
int      nTrades[2], nWins[2], setN[MAXSETS];
double   usd[2], setUsd[MAXSETS];

int ParseSets()
  {
   string parts[];
   int n = StringSplit(InpSets, ';', parts);
   ArrayResize(sets, 0);
   for(int i = 0; i < n && i < MAXSETS; i++)
     {
      string f[];
      if(StringSplit(parts[i], ',', f) != 6)
         return -1;
      int mins = (int)StringToInteger(f[0]), L = (int)StringToInteger(f[1]);
      ENUM_TIMEFRAMES tf = mins == 10080 ? PERIOD_W1 : mins == 1440 ? PERIOD_D1 : mins == 240 ? PERIOD_H4 : mins == 60 ? PERIOD_H1 : PERIOD_CURRENT;
      if(tf == PERIOD_CURRENT || L < 2)
         return -1;
      int k = ArraySize(sets);
      ArrayResize(sets, k + 1);
      sets[k].tf = tf; sets[k].L = L;
      sets[k].P = StringToDouble(f[2]); sets[k].e = StringToDouble(f[3]); sets[k].s = StringToDouble(f[4]); sets[k].t = StringToDouble(f[5]);
      if(sets[k].P < 0 || sets[k].s <= 0 || sets[k].t <= 0)
         return -1;
      sets[k].on = StringLen(InpEnabled) > i && StringSubstr(InpEnabled, i, 1) == "1";
      sets[k].atrH = iATR(_Symbol, tf, InpAtrPeriod);
      if(sets[k].atrH == INVALID_HANDLE)
         return -1;
     }
   nSets = ArraySize(sets);
   return nSets;
  }

int OnInit()
  {
   if(!MQLInfoInteger(MQL_TESTER) && AccountInfoInteger(ACCOUNT_TRADE_MODE) != ACCOUNT_TRADE_MODE_DEMO)
     {
      Print("[GOLDLEVELS] REFUSED: không phải tài khoản demo — bot không chạy");
      return INIT_FAILED;
     }
   if(AccountInfoInteger(ACCOUNT_MARGIN_MODE) != ACCOUNT_MARGIN_MODE_RETAIL_HEDGING)
     {
      Print("[GOLDLEVELS] REFUSED: cần tài khoản hedging (nhiều bộ có thể giữ vị thế cùng lúc)");
      return INIT_FAILED;
     }
   if(InpAtrPeriod < 1 || InpTrailBars < 1 || InpLot <= 0 || InpRiskPct < 0 || InpMaxPositions < 1 || InpFridayHour < 0 || InpFridayHour > 24 ||
      InpBeAtr < 0 || InpTrailAtr < 0 || InpMaxHoldH < 0)
      return INIT_PARAMETERS_INCORRECT;
   if(ParseSets() <= 0)
     {
      Print("[GOLDLEVELS] REFUSED: InpSets sai định dạng (khung,L,P,e,s,t;...)");
      return INIT_PARAMETERS_INCORRECT;
     }
   ArrayInitialize(nTrades, 0); ArrayInitialize(nWins, 0); ArrayInitialize(usd, 0); ArrayInitialize(setN, 0); ArrayInitialize(setUsd, 0);
   if(InpNewsFile != "")
     {
      int n = news.Load(InpNewsFile);
      newsOn = n > 0;
      PrintFormat("[GOLDLEVELS] NEWS %d tin từ %s", n, InpNewsFile);
     }
   trade.SetDeviationInPoints(100);
   trade.SetTypeFillingBySymbol(_Symbol);
   string on = "";
   for(int k = 0; k < nSets; k++)
      on += StringFormat(" S%d:%s/L%d/P%.2f/e%.2f/s%.2f/t%.2f%s", k + 1, EnumToString(sets[k].tf), sets[k].L, sets[k].P, sets[k].e, sets[k].s,
                         sets[k].t, sets[k].on ? "" : "(tắt)");
   PrintFormat("[GOLDLEVELS] START 1.00 %s atr=%d be=%.2f trail=%.2f/%s/%d fake=%d/%s hold=%dh spread<=%.2f news=%d(-%d/+%d) fri=%d shift=%.2f lot=%.2f risk=%.2f%% maxpos=%d%s",
               _Symbol, InpAtrPeriod, InpBeAtr, InpTrailAtr, EnumToString(InpTrailTf), InpTrailBars, (int)InpFakeExit, EnumToString(InpFakeTf),
               InpMaxHoldH, InpMaxSpread, (int)newsOn, InpNewsBefore, InpNewsAfter, InpFridayHour, InpLevelShiftAtr, InpLot, InpRiskPct,
               InpMaxPositions, on);
   return INIT_SUCCEEDED;
  }

void OnDeinit(const int reason)
  {
   for(int k = 0; k < nSets; k++)
      IndicatorRelease(sets[k].atrH);
   string per = "";
   for(int k = 0; k < nSets; k++)
      per += StringFormat(" S%d=%d/%.2f", k + 1, setN[k], setUsd[k]);
   PrintFormat("[GOLDLEVELS] SUMMARY trades=%d net=%.2f BUY=%d/%.2f(win %d) SELL=%d/%.2f(win %d) placed=%d%s",
               nTrades[0] + nTrades[1], usd[0] + usd[1], nTrades[0], usd[0], nWins[0], nTrades[1], usd[1], nWins[1], nPlaced, per);
  }

bool Mine(long magic) { return magic >= InpMagic && magic < InpMagic + nSets; }

double Atr(int k)
  {
   double a[1];
   if(CopyBuffer(sets[k].atrH, 0, 1, 1, a) != 1 || a[0] <= 0)
      return 0;
   return a[0];
  }

bool Extremes(int k, double &hh, double &ll)
  {
   double h[], l[];
   int L = sets[k].L;
   if(CopyHigh(_Symbol, sets[k].tf, 1, L, h) != L || CopyLow(_Symbol, sets[k].tf, 1, L, l) != L)
      return false;
   hh = h[ArrayMaximum(h)];
   ll = l[ArrayMinimum(l)];
   return hh > 0 && ll > 0;
  }

ulong FindPending(long magic, ENUM_ORDER_TYPE type)
  {
   for(int i = OrdersTotal() - 1; i >= 0; i--)
     {
      ulong t = OrderGetTicket(i);
      if(t > 0 && OrderGetString(ORDER_SYMBOL) == _Symbol && OrderGetInteger(ORDER_MAGIC) == magic && OrderGetInteger(ORDER_TYPE) == type)
         return t;
     }
   return 0;
  }

bool HasPosition(long magic, int side)
  {
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      ulong t = PositionGetTicket(i);
      if(t > 0 && PositionGetString(POSITION_SYMBOL) == _Symbol && PositionGetInteger(POSITION_MAGIC) == magic &&
         (PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY ? 1 : -1) == side)
         return true;
     }
   return false;
  }

int MyPositions()
  {
   int c = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      ulong t = PositionGetTicket(i);
      if(t > 0 && PositionGetString(POSITION_SYMBOL) == _Symbol && Mine(PositionGetInteger(POSITION_MAGIC)))
         c++;
     }
   return c;
  }

bool SessionOpen()
  {
   MqlDateTime d;
   TimeToStruct(TimeCurrent(), d);
   int now = d.hour * 3600 + d.min * 60 + d.sec;
   datetime from, to;
   for(uint i = 0; SymbolInfoSessionTrade(_Symbol, (ENUM_DAY_OF_WEEK)d.day_of_week, i, from, to); i++)
      if(now >= (int)from && now < (int)to - 900)
         return true;
   return false;
  }

bool FridayBlocked()
  {
   if(InpFridayHour >= 24)
      return false;
   MqlDateTime d;
   TimeToStruct(TimeCurrent(), d);
   return d.day_of_week == 5 && d.hour >= InpFridayHour;
  }

// Chạy thật: tin USD quan trọng cao trong lịch kinh tế MT5 (giờ sàn). Máy thử không có lịch nên chỉ dùng tệp InpNewsFile.
bool CalendarBlocked()
  {
   if(!InpUseCalendar || MQLInfoInteger(MQL_TESTER))
      return false;
   datetime now = TimeTradeServer();
   MqlCalendarValue v[];
   if(CalendarValueHistory(v, now - InpNewsAfter * 60, now + InpNewsBefore * 60, NULL, "USD") <= 0)
      return false;
   for(int i = 0; i < ArraySize(v); i++)
     {
      MqlCalendarEvent e;
      if(CalendarEventById(v[i].event_id, e) && e.importance == CALENDAR_IMPORTANCE_HIGH)
         return true;
     }
   return false;
  }

bool NewsBlocked() { return (newsOn && news.Blocked(TimeCurrent(), InpNewsBefore, InpNewsAfter)) || CalendarBlocked(); }

double LotFor(double slDist)
  {
   if(InpRiskPct <= 0)
      return InpLot;
   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK), step = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP), pnl = 0;
   if(ask <= 0 || step <= 0 || slDist <= 0)
      return 0;
   if(!OrderCalcProfit(ORDER_TYPE_BUY, _Symbol, 1.0, ask, ask - slDist, pnl) || pnl >= 0)
      return 0;
   double lot = MathFloor(AccountInfoDouble(ACCOUNT_BALANCE) * InpRiskPct / 100.0 / (-pnl) / step) * step;
   lot = MathMin(lot, SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX));
   if(lot < SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN))
      return 0;
   return NormalizeDouble(lot, 2);
  }

void Backoff(string what, ulong t)
  {
   retryAt = TimeCurrent() + 60;
   PrintFormat("[GOLDLEVELS] %s_FAILED ticket=%I64u retcode=%u %s (chờ 60 s)", what, t, trade.ResultRetcode(), trade.ResultRetcodeDescription());
  }

void Journal(string file, string header, string line)
  {
   if(!InpJournal)
      return;
   string path = InpFolder + "\\" + file;
   bool fresh = !FileIsExist(path, FILE_COMMON);
   int h = FileOpen(path, FILE_READ | FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON);
   if(h == INVALID_HANDLE)
      return;
   FileSeek(h, 0, SEEK_END);
   if(fresh)
      FileWriteString(h, header + "\r\n");
   FileWriteString(h, line + "\r\n");
   FileClose(h);
  }

void LogOrder(string kind, int k, int side, double price, double sl, double tp, double level, double atr, double lot, ulong order)
  {
   MqlTick q;
   SymbolInfoTick(_Symbol, q);
   Journal("opens.csv", "time,kind,set,side,price,sl,tp,level,atr,lot,spread,order",
           StringFormat("%s,%s,%d,%s,%.3f,%.3f,%.3f,%.3f,%.2f,%.2f,%.3f,%I64u", TimeToString(TimeCurrent(), TIME_DATE | TIME_SECONDS), kind, k + 1,
                        side > 0 ? "BUY" : "SELL", price, sl, tp, level, atr, lot, q.ask - q.bid, order));
  }

void DeletePendings()
  {
   for(int i = OrdersTotal() - 1; i >= 0; i--)
     {
      ulong t = OrderGetTicket(i);
      if(t > 0 && OrderGetString(ORDER_SYMBOL) == _Symbol && Mine(OrderGetInteger(ORDER_MAGIC)) && !trade.OrderDelete(t))
        {
         Backoff("DELETE", t);
         return;
        }
     }
  }

int FindPos(long id)
  {
   for(int j = 0; j < ArraySize(poss); j++)
      if(poss[j].id == id)
         return j;
   return -1;
  }

int FindPlan(ulong order)
  {
   for(int j = 0; j < ArraySize(plans); j++)
      if(plans[j].order == order)
         return j;
   return -1;
  }

void SetPlan(ulong order, int k, int side, double level, double atr)
  {
   int j = FindPlan(order);
   if(j < 0)
     {
      j = ArraySize(plans);
      ArrayResize(plans, j + 1);
     }
   plans[j].order = order; plans[j].set = k; plans[j].side = side; plans[j].level = level; plans[j].atr = atr;
  }

// Ghi nhận vị thế mới (khi khớp, hoặc nhận lại sau khởi động lại); ATR lấy từ kế hoạch lệnh chờ nếu có
int AddPos(long id, int k, int side, double entry, datetime time, double sl, double tp, double lot)
  {
   int j = FindPos(id);
   if(j >= 0)
      return j;
   j = ArraySize(poss);
   ArrayResize(poss, j + 1);
   poss[j].id = id; poss[j].set = k; poss[j].side = side; poss[j].entry = entry; poss[j].time = time; poss[j].sl0 = sl; poss[j].tp0 = tp;
   poss[j].lot = lot; poss[j].profit = 0; poss[j].swap = 0; poss[j].comm = 0; poss[j].be = false; poss[j].trailed = false; poss[j].why = "";
   int p = FindPlan((ulong)id);
   poss[j].atr = p >= 0 ? plans[p].atr : Atr(k);
   poss[j].fakeDone = p < 0 && TimeCurrent() - time > PeriodSeconds(InpFakeTf);
   if(p >= 0)
     {
      int n = ArraySize(plans);
      for(int i = p; i < n - 1; i++)
         plans[i] = plans[i + 1];
      ArrayResize(plans, n - 1);
     }
   return j;
  }

// Đặt / dời / xóa lệnh chờ của mọi bộ — chạy mỗi nến M15 mới
void Maintain()
  {
   if(FridayBlocked())
     {
      DeletePendings();
      for(int i = PositionsTotal() - 1; i >= 0; i--)
        {
         ulong t = PositionGetTicket(i);
         if(t == 0 || PositionGetString(POSITION_SYMBOL) != _Symbol || !Mine(PositionGetInteger(POSITION_MAGIC)))
            continue;
         int j = FindPos(PositionGetInteger(POSITION_IDENTIFIER));
         if(j >= 0)
            poss[j].why = "FRIDAY";
         if(!trade.PositionClose(t))
           {
            Backoff("CLOSE", t);
            return;
           }
        }
      return;
     }
   if(NewsBlocked())
     {
      DeletePendings();
      return;
     }
   if(!SessionOpen())
      return;
   MqlTick q;
   if(!SymbolInfoTick(_Symbol, q))
      return;
   double spread = q.ask - q.bid, minGap = (SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL) + 5) * _Point;
   for(int k = 0; k < nSets; k++)
     {
      if(!sets[k].on)
         continue;
      double atr = Atr(k), hh, ll;
      if(atr <= 0 || !Extremes(k, hh, ll))
         continue;
      long magic = InpMagic + k;
      for(int side = 1; side >= -1; side -= 2)
        {
         ENUM_ORDER_TYPE type = side > 0 ? ORDER_TYPE_BUY_STOP : ORDER_TYPE_SELL_STOP;
         double level = side > 0 ? hh - InpLevelShiftAtr * atr : ll + InpLevelShiftAtr * atr;
         double price = NormalizeDouble(level + side * sets[k].e * atr, _Digits);
         double sl = NormalizeDouble(price - side * sets[k].s * atr, _Digits), tp = NormalizeDouble(price + side * sets[k].t * atr, _Digits);
         bool pulled = (side > 0 ? level - q.bid : q.ask - level) >= sets[k].P * atr;
         bool room = side > 0 ? price - q.ask > minGap : q.bid - price > minGap;
         ulong pend = FindPending(magic, type);
         if(pend > 0)
           {
            if(!OrderSelect(pend) || MathAbs(OrderGetDouble(ORDER_PRICE_OPEN) - price) < 10 * _Point)
               continue;
            if(!pulled || !room)
              {
               if(!trade.OrderDelete(pend))
                  Backoff("DELETE", pend);
               continue;
              }
            if(trade.OrderModify(pend, price, sl, tp, ORDER_TIME_GTC, 0))
              {
               SetPlan(pend, k, side, level, atr);
               LogOrder("MOVE", k, side, price, sl, tp, level, atr, OrderGetDouble(ORDER_VOLUME_CURRENT), pend);
              }
            else
               Backoff("MODIFY", pend);
            continue;
           }
         if(!pulled || !room || HasPosition(magic, side) || spread > InpMaxSpread || MyPositions() >= InpMaxPositions)
            continue;
         double lot = LotFor(sets[k].s * atr);
         if(lot <= 0)
            continue;
         trade.SetExpertMagicNumber((ulong)magic);
         string cm = StringFormat("GL%d", k + 1);
         bool ok = side > 0 ? trade.BuyStop(lot, price, _Symbol, sl, tp, ORDER_TIME_GTC, 0, cm)
                   : trade.SellStop(lot, price, _Symbol, sl, tp, ORDER_TIME_GTC, 0, cm);
         if(ok && trade.ResultOrder() > 0)
           {
            nPlaced++;
            SetPlan(trade.ResultOrder(), k, side, level, atr);
            LogOrder("PLACE", k, side, price, sl, tp, level, atr, lot, trade.ResultOrder());
           }
         else
           {
            Backoff("PLACE", 0);
            return;
           }
        }
     }
  }

// Mỗi tick: hòa vốn, bám dừng theo đáy/đỉnh, lọc phá vỡ giả, giữ quá giờ
void Manage()
  {
   if(TimeCurrent() < retryAt)
      return;
   MqlTick q;
   if(!SymbolInfoTick(_Symbol, q))
      return;
   double minGap = (SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL) + 5) * _Point;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      ulong t = PositionGetTicket(i);
      if(t == 0 || PositionGetString(POSITION_SYMBOL) != _Symbol || !Mine(PositionGetInteger(POSITION_MAGIC)))
         continue;
      int side = PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY ? 1 : -1;
      int j = AddPos(PositionGetInteger(POSITION_IDENTIFIER), (int)(PositionGetInteger(POSITION_MAGIC) - InpMagic), side,
                     PositionGetDouble(POSITION_PRICE_OPEN), (datetime)PositionGetInteger(POSITION_TIME), PositionGetDouble(POSITION_SL),
                     PositionGetDouble(POSITION_TP), PositionGetDouble(POSITION_VOLUME));
      double entry = poss[j].entry, atr = poss[j].atr, curSl = PositionGetDouble(POSITION_SL), tp = PositionGetDouble(POSITION_TP);
      double cur = side > 0 ? q.bid : q.ask, prof = side * (cur - entry);
      if(InpMaxHoldH > 0 && TimeCurrent() - poss[j].time >= InpMaxHoldH * 3600)
        {
         poss[j].why = "TIME";
         if(!trade.PositionClose(t))
            Backoff("CLOSE", t);
         continue;
        }
      if(InpFakeExit && !poss[j].fakeDone)
        {
         int sh = iBarShift(_Symbol, InpFakeTf, poss[j].time, false);
         datetime entryBar = sh >= 0 ? iTime(_Symbol, InpFakeTf, sh) : 0;
         if(entryBar > 0 && iTime(_Symbol, InpFakeTf, 0) > entryBar)
           {
            poss[j].fakeDone = true;
            double c = iClose(_Symbol, InpFakeTf, iBarShift(_Symbol, InpFakeTf, entryBar, true));
            if(c > 0 && side * (c - entry) < 0)
              {
               poss[j].why = "FAKE";
               if(!trade.PositionClose(t))
                  Backoff("CLOSE", t);
               continue;
              }
           }
        }
      if(atr <= 0)
         continue;
      double newSl = curSl;
      if(InpBeAtr > 0 && prof >= InpBeAtr * atr && side * (curSl - entry) < 0)
         newSl = entry;
      if(InpTrailAtr > 0 && prof >= InpTrailAtr * atr)
        {
         double ch[];
         if((side > 0 ? CopyLow(_Symbol, InpTrailTf, 1, InpTrailBars, ch) : CopyHigh(_Symbol, InpTrailTf, 1, InpTrailBars, ch)) == InpTrailBars)
           {
            double hl = side > 0 ? ch[ArrayMinimum(ch)] : ch[ArrayMaximum(ch)];
            if(side * (hl - newSl) > 0)
               newSl = hl;
           }
        }
      newSl = NormalizeDouble(newSl, _Digits);
      bool better = side * (newSl - curSl) >= 0.02 * atr || (curSl == 0 && newSl > 0);
      bool fits = side > 0 ? q.bid - newSl > minGap : newSl - q.ask > minGap;
      if(!better || !fits)
         continue;
      if(trade.PositionModify(t, newSl, tp))
        {
         if(MathAbs(newSl - entry) < _Point)
            poss[j].be = true;
         else
            poss[j].trailed = true;
        }
      else
         Backoff("TRAIL", t);
     }
  }

void OnTradeTransaction(const MqlTradeTransaction &trans, const MqlTradeRequest &request, const MqlTradeResult &result)
  {
   if(trans.type != TRADE_TRANSACTION_DEAL_ADD)
      return;
   ulong deal = trans.deal;
   if(!HistoryDealSelect(deal) || HistoryDealGetString(deal, DEAL_SYMBOL) != _Symbol || !Mine(HistoryDealGetInteger(deal, DEAL_MAGIC)))
      return;
   long entry = HistoryDealGetInteger(deal, DEAL_ENTRY), id = HistoryDealGetInteger(deal, DEAL_POSITION_ID);
   int k = (int)(HistoryDealGetInteger(deal, DEAL_MAGIC) - InpMagic);
   double price = HistoryDealGetDouble(deal, DEAL_PRICE);
   if(entry == DEAL_ENTRY_IN)
     {
      int side = HistoryDealGetInteger(deal, DEAL_TYPE) == DEAL_TYPE_BUY ? 1 : -1;
      double sl = 0, tp = 0;
      if(PositionSelectByTicket((ulong)id))
        {
         sl = PositionGetDouble(POSITION_SL);
         tp = PositionGetDouble(POSITION_TP);
        }
      int j = AddPos(id, k, side, price, (datetime)HistoryDealGetInteger(deal, DEAL_TIME), sl, tp, HistoryDealGetDouble(deal, DEAL_VOLUME));
      poss[j].comm += HistoryDealGetDouble(deal, DEAL_COMMISSION);
      LogOrder("FILL", k, side, price, sl, tp, 0, poss[j].atr, HistoryDealGetDouble(deal, DEAL_VOLUME), (ulong)id);
      return;
     }
   if(entry != DEAL_ENTRY_OUT && entry != DEAL_ENTRY_OUT_BY)
      return;
   int j = FindPos(id);
   if(j < 0)
      return;
   poss[j].profit += HistoryDealGetDouble(deal, DEAL_PROFIT);
   poss[j].swap += HistoryDealGetDouble(deal, DEAL_SWAP);
   poss[j].comm += HistoryDealGetDouble(deal, DEAL_COMMISSION);
   if(PositionSelectByTicket((ulong)id))
      return;   // còn khối lượng mở
   long reason = HistoryDealGetInteger(deal, DEAL_REASON);
   string why = reason == DEAL_REASON_SL ? (poss[j].trailed ? "TRAIL" : poss[j].be ? "BE" : "SL") : reason == DEAL_REASON_TP ? "TP" :
                reason == DEAL_REASON_EXPERT ? (poss[j].why != "" ? poss[j].why : "EA") : "OTHER";
   double net = poss[j].profit + poss[j].swap + poss[j].comm, risk = MathAbs(poss[j].entry - poss[j].sl0);
   double rr = risk > 0 ? poss[j].side * (price - poss[j].entry) / risk : 0;
   int s = poss[j].side > 0 ? 0 : 1;
   nTrades[s]++;
   usd[s] += net;
   if(net > 0)
      nWins[s]++;
   if(poss[j].set >= 0 && poss[j].set < MAXSETS)
     {
      setN[poss[j].set]++;
      setUsd[poss[j].set] += net;
     }
   datetime now = (datetime)HistoryDealGetInteger(deal, DEAL_TIME);
   Journal("trades.csv", "open_time,close_time,set,side,entry,exit,sl0,tp0,reason,r,profit,swap,commission,net,hold_s,volume,atr,balance",
           StringFormat("%s,%s,%d,%s,%.3f,%.3f,%.3f,%.3f,%s,%.2f,%.2f,%.2f,%.2f,%.2f,%I64d,%.2f,%.2f,%.2f",
                        TimeToString(poss[j].time, TIME_DATE | TIME_SECONDS), TimeToString(now, TIME_DATE | TIME_SECONDS), poss[j].set + 1,
                        poss[j].side > 0 ? "BUY" : "SELL", poss[j].entry, price, poss[j].sl0, poss[j].tp0, why, rr, poss[j].profit, poss[j].swap,
                        poss[j].comm, net, (long)(now - poss[j].time), poss[j].lot, poss[j].atr, AccountInfoDouble(ACCOUNT_BALANCE)));
   int n = ArraySize(poss);
   for(int i = j; i < n - 1; i++)
      poss[i] = poss[i + 1];
   ArrayResize(poss, n - 1);
  }

void OnTick()
  {
   Manage();
   datetime b = iTime(_Symbol, PERIOD_M15, 0);
   if(b == lastCheck || TimeCurrent() < retryAt)
      return;
   lastCheck = b;
   Maintain();
  }
