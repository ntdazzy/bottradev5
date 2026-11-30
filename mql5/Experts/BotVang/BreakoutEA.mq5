// BreakoutEA 1.00 (20/10/2026): hai kiểu phá vỡ (breakout) có hồ sơ tốt nhất trong nghiên cứu docs/research/150, dựng lại theo luật dự án.
// Kiểu tín hiệu InpSignal:
//  0 = phá kênh Donchian khung InpTf (mặc định H4) kiểu Rùa (Turtle): nến ĐÃ ĐÓNG đóng cửa vượt đỉnh (đáy) của InpEntryBars nến trước, và nến
//      trước nó chưa vượt; vào lệnh thị trường ở tick đầu nến kế. Cùng luật với mã nguồn mở MQL5 code 77691 (GoldBreakoutEA, Ali Rajput),
//      bản dự án viết lại: thêm sổ lệnh, khóa chỉ demo, lot theo % số dư, chờ lại khi sàn từ chối.
//  1 = phá đỉnh/đáy ngày hôm trước (cách bot Gold Trade Pro mô tả): theo tick, Ask vượt đỉnh hôm qua + InpBreakBuffer → mua; Bid thủng đáy hôm
//      qua − InpBreakBuffer → bán; mỗi ngày mỗi chiều tối đa 1 lệnh; tùy chọn đóng cuối ngày.
// Chung: lọc xu hướng EMA(InpTrendEma) khung InpTf (mua chỉ khi nến tín hiệu đóng trên EMA); mặc định CHỈ MUA (bán phá vỡ vàng 2020–26 lỗ);
// dừng lỗ ban đầu = InpStopAtr × ATR(InpAtrPeriod) khung InpTf; thoát InpExitMode: 0 dừng bám theo ATR (cách giá tốt nhất InpTrailAtr × ATR),
// 1 kênh thoát Turtle (đáy InpExitBars nến), 2 chốt cố định InpTargetR × R; một lệnh một lúc; lot = InpRiskPct % số dư mất khi chạm dừng
// (tính bằng OrderCalcProfit vì tick value vàng sai ở vài sàn); bỏ lệnh nếu chênh lệch mua/bán > InpMaxSpreadToRisk × khoảng dừng.
// Sổ lệnh Common\Files\<InpFolder>\opens.csv, trades.csv; dòng [BREAKOUT] SUMMARY. Chỉ chạy demo / máy thử.
#property strict
#property version     "1.00"
#property description "BreakoutEA 1.00: phá kênh Donchian H4 (Turtle) hoặc phá đỉnh/đáy ngày hôm trước, lọc EMA200, dừng theo ATR, lot theo % số dư. Chỉ demo/máy thử."
#include <Trade/Trade.mqh>

input int      InpSignal = 0;                    // 0 = phá kênh Donchian khung InpTf; 1 = phá đỉnh/đáy ngày hôm trước (theo tick); 2 = mô phỏng Gold Trade Pro
// Kiểu 2 (1.10, mô phỏng theo mô tả công khai của Gold Trade Pro — không phải mã gốc): nến InpConfirmTf (H1) ĐÓNG vượt một "mức ngày" →
// lệnh thị trường. Bộ mức (bật/tắt từng loại, mỗi loại = một "chiến lược con", mỗi mức mỗi ngày tối đa 1 lệnh): đỉnh/đáy ngày hôm trước,
// đỉnh/đáy tuần trước, pivot ngày R1/S1, đỉnh/đáy phiên Á (00:00–InpAsiaEnd giờ sàn), giá mở ngày ± InpOpenAtr × ATR(D1).
// Dừng lỗ = InpStopAtr × ATR(InpAtrPeriod) khung InpTf (mặc định H1); chốt InpTargetR × R; bám dừng theo đáy/đỉnh InpHlBars nến InpConfirmTf
// sau khi lời ≥ 1 R (UseHL_TrailingSL); đóng cuối ngày InpEodHour; tối đa InpMaxPos lệnh cùng lúc; cả mua lẫn bán; lọc EMA tùy chọn.
input ENUM_TIMEFRAMES InpConfirmTf = PERIOD_H1; // Kiểu 2: khung nến xác nhận phá mức
input bool     InpLvlPrevDay = true;             // Kiểu 2: mức đỉnh/đáy ngày hôm trước
input bool     InpLvlPrevWeek = true;            // Kiểu 2: mức đỉnh/đáy tuần trước
input bool     InpLvlPivot = true;               // Kiểu 2: mức pivot ngày R1/S1
input bool     InpLvlAsia = true;                // Kiểu 2: mức đỉnh/đáy phiên Á
input int      InpAsiaEnd = 7;                   // Kiểu 2: phiên Á = 00:00 → giờ này (giờ sàn)
input double   InpOpenAtr = 0.0;                 // Kiểu 2: mức giá mở ngày ± bấy nhiêu × ATR(D1) (0 = tắt)
input int      InpHlBars = 3;                    // Kiểu 2: bám dừng theo đáy/đỉnh bấy nhiêu nến xác nhận (0 = tắt)
input int      InpMaxPos = 3;                    // Kiểu 2: số lệnh mở cùng lúc tối đa
input int      InpHourFrom = 0;                  // Kiểu 2: chỉ vào lệnh từ giờ sàn này
input int      InpHourTo = 24;                   // Kiểu 2: tới trước giờ sàn này (0–24 = cả ngày)
input ENUM_TIMEFRAMES InpTf = PERIOD_H4;        // Khung nến tín hiệu, ATR và EMA xu hướng
input int      InpEntryBars = 20;                // Kiểu 0: kênh vào = đỉnh/đáy của bấy nhiêu nến trước
input int      InpAtrPeriod = 20;                // Số nến ATR
input double   InpStopAtr = 2.0;                 // Dừng lỗ ban đầu = bấy nhiêu × ATR
input double   InpBreakBuffer = 0.0;             // Kiểu 1: phải vượt đỉnh/đáy hôm trước thêm bấy nhiêu giá
input bool     InpUseTrend = true;               // Chỉ vào cùng chiều EMA xu hướng
input int      InpTrendEma = 200;                // EMA xu hướng (khung InpTf)
input bool     InpAllowLong = true;              // Cho phép mua
input bool     InpAllowShort = false;            // Cho phép bán (vàng 2020–26: bán phá vỡ lỗ)
input int      InpExitMode = 2;                  // 0 = dừng bám theo ATR; 1 = kênh thoát Turtle; 2 = chốt cố định theo R
input double   InpTargetR = 2.0;                 // Kiểu thoát 2: chốt lời bấy nhiêu R
input double   InpTrailAtr = 3.0;                // Kiểu thoát 0: dừng bám cách giá tốt nhất bấy nhiêu × ATR
input int      InpExitBars = 10;                 // Kiểu thoát 1: kênh thoát bấy nhiêu nến
input bool     InpCloseEod = false;              // Kiểu tín hiệu 1: đóng lệnh cuối ngày
input int      InpEodHour = 20;                  // Giờ sàn đóng cuối ngày (kiểu 1) / đóng trước cuối tuần
input bool     InpCloseFriday = false;           // Đóng lệnh thứ sáu từ giờ InpEodHour
input double   InpRiskPct = 1.0;                 // Lot = % số dư mất khi chạm dừng lỗ ban đầu (0 = lot cố định)
input double   InpLot = 0.01;                    // Lot cố định (khi InpRiskPct = 0)
input double   InpMaxSpreadToRisk = 0.10;        // Bỏ lệnh nếu chênh lệch mua/bán > tỉ lệ này của khoảng dừng
input long     InpMagic = 20261020;              // Mã nhận diện lệnh
input string   InpFolder = "Breakout\\demo\\BREAKOUT-1"; // Thư mục sổ lệnh (Common\Files)
input bool     InpJournal = true;                // Ghi sổ lệnh

struct Plan { ulong order; int side; double sl, tp, risk, atr; };
struct OpenPos { long id; datetime time; int side; double entry, sl0, sl, tp, risk, profit, swap, comm; bool trailed; };

CTrade   trade;
Plan     plans[];
OpenPos  opens[];
int      atrHandle = INVALID_HANDLE, emaHandle = INVALID_HANDLE;
datetime lastBar = 0, manageRetry = 0;
long     posId = 0;              // vị thế đang giữ (0 = không)
double   posEntry = 0, posRisk = 0, posBest = 0;
int      posSide = 0, modFails = 0;
long     lastEntryDay[2];        // kiểu 1: ngày (số) đã vào lệnh theo chiều mua [0] / bán [1]
long     lvlDay[10];             // kiểu 2: ngày đã vào lệnh cho từng mức (5 loại × 2 chiều)
int      atrD1Handle = INVALID_HANDLE;
datetime lastConfirmBar = 0;
int      nOpened = 0, nTrades[2], nWins[2];
double   usd[2];

int OnInit()
  {
   if(!MQLInfoInteger(MQL_TESTER) && AccountInfoInteger(ACCOUNT_TRADE_MODE) != ACCOUNT_TRADE_MODE_DEMO)
     {
      Print("[BREAKOUT] REFUSED: không phải tài khoản demo — bot không chạy");
      return INIT_FAILED;
     }
   if(InpSignal < 0 || InpSignal > 2 || InpEntryBars < 2 || InpExitBars < 2 || InpAtrPeriod < 1 || InpStopAtr <= 0 || InpExitMode < 0 ||
      InpExitMode > 2 || InpTargetR <= 0 || InpTrailAtr <= 0 || InpRiskPct < 0 || InpLot <= 0 || InpEodHour < 0 || InpEodHour > 23 ||
      InpMaxPos < 1 || InpHlBars < 0 || InpAsiaEnd < 1 || InpAsiaEnd > 23 || InpOpenAtr < 0)
      return INIT_PARAMETERS_INCORRECT;
   ArrayInitialize(nTrades, 0); ArrayInitialize(nWins, 0); ArrayInitialize(usd, 0); ArrayInitialize(lastEntryDay, 0); ArrayInitialize(lvlDay, 0);
   if(InpSignal == 2 && InpOpenAtr > 0)
     {
      atrD1Handle = iATR(_Symbol, PERIOD_D1, 14);
      if(atrD1Handle == INVALID_HANDLE)
         return INIT_FAILED;
     }
   lastConfirmBar = iTime(_Symbol, InpConfirmTf, 0);
   trade.SetExpertMagicNumber((ulong)InpMagic);
   trade.SetDeviationInPoints(100);
   trade.SetTypeFillingBySymbol(_Symbol);
   atrHandle = iATR(_Symbol, InpTf, InpAtrPeriod);
   if(atrHandle == INVALID_HANDLE)
      return INIT_FAILED;
   if(InpUseTrend)
     {
      emaHandle = iMA(_Symbol, InpTf, InpTrendEma, 0, MODE_EMA, PRICE_CLOSE);
      if(emaHandle == INVALID_HANDLE)
         return INIT_FAILED;
     }
   // nhận lại vị thế còn mở sau khi khởi động lại
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      ulong t = PositionGetTicket(i);
      if(t > 0 && PositionGetString(POSITION_SYMBOL) == _Symbol && PositionGetInteger(POSITION_MAGIC) == InpMagic)
        {
         posId = PositionGetInteger(POSITION_IDENTIFIER);
         posEntry = PositionGetDouble(POSITION_PRICE_OPEN);
         posRisk = MathAbs(posEntry - PositionGetDouble(POSITION_SL));
         posSide = PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY ? 1 : -1;
         posBest = posEntry;
        }
     }
   lastBar = iTime(_Symbol, InpTf, 0);
   PrintFormat("[BREAKOUT] START 1.00 %s signal=%d tf=%s entry=%d atr=%d stop=%.2f buffer=%.2f ema=%d long=%d short=%d exit=%d targetR=%.2f trail=%.2f exitbars=%d eod=%d/%d fri=%d risk=%.2f%% lot=%.2f",
               _Symbol, InpSignal, EnumToString(InpTf), InpEntryBars, InpAtrPeriod, InpStopAtr, InpBreakBuffer, InpUseTrend ? InpTrendEma : 0,
               (int)InpAllowLong, (int)InpAllowShort, InpExitMode, InpTargetR, InpTrailAtr, InpExitBars, (int)InpCloseEod, InpEodHour,
               (int)InpCloseFriday, InpRiskPct, InpLot);
   return INIT_SUCCEEDED;
  }

void OnDeinit(const int reason)
  {
   if(atrHandle != INVALID_HANDLE)
      IndicatorRelease(atrHandle);
   if(emaHandle != INVALID_HANDLE)
      IndicatorRelease(emaHandle);
   if(atrD1Handle != INVALID_HANDLE)
      IndicatorRelease(atrD1Handle);
   PrintFormat("[BREAKOUT] SUMMARY trades=%d net=%.2f BUY=%d/%.2f(win %d) SELL=%d/%.2f(win %d) opened=%d",
               nTrades[0] + nTrades[1], usd[0] + usd[1], nTrades[0], usd[0], nWins[0], nTrades[1], usd[1], nWins[1], nOpened);
  }

double Atr()
  {
   double a[1];
   if(CopyBuffer(atrHandle, 0, 1, 1, a) != 1 || a[0] <= 0)
      return 0;
   return a[0];
  }

// true nếu chiều dir hợp xu hướng (hoặc không lọc); price = giá so với EMA (giá đóng nến tín hiệu)
bool TrendOk(int dir, double price)
  {
   if(!InpUseTrend)
      return true;
   double e[1];
   if(CopyBuffer(emaHandle, 0, 1, 1, e) != 1 || e[0] <= 0)
      return false;
   return dir * (price - e[0]) > 0;
  }

// Kiểu 0: +1 mua, −1 bán, 0 không — cho nến vừa đóng (shift 1), như mã tham khảo
int ChannelBreakout()
  {
   int need = InpEntryBars + 3;
   double h[], l[], c[];
   ArraySetAsSeries(h, true); ArraySetAsSeries(l, true); ArraySetAsSeries(c, true);
   if(CopyHigh(_Symbol, InpTf, 0, need, h) < need || CopyLow(_Symbol, InpTf, 0, need, l) < need || CopyClose(_Symbol, InpTf, 0, need, c) < need)
      return 0;
   double up = h[2], dn = l[2], upPrev = h[3], dnPrev = l[3];
   for(int k = 2; k < 2 + InpEntryBars; k++) { up = MathMax(up, h[k]); dn = MathMin(dn, l[k]); }
   for(int k = 3; k < 3 + InpEntryBars; k++) { upPrev = MathMax(upPrev, h[k]); dnPrev = MathMin(dnPrev, l[k]); }
   int dir = 0;
   if(c[1] > up && c[2] <= upPrev) dir = 1;
   if(c[1] < dn && c[2] >= dnPrev) dir = -1;
   if(dir == 0 || (dir > 0 && !InpAllowLong) || (dir < 0 && !InpAllowShort) || !TrendOk(dir, c[1]))
      return 0;
   return dir;
  }

// Lot mất InpRiskPct % số dư trên khoảng dừng riskDist (hỏi sàn bằng OrderCalcProfit); 0 = không đủ lot tối thiểu
double LotFor(double riskDist)
  {
   if(InpRiskPct <= 0)
      return InpLot;
   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK), step = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP), pnl = 0;
   if(ask <= 0 || step <= 0 || riskDist <= 0)
      return 0;
   if(!OrderCalcProfit(ORDER_TYPE_BUY, _Symbol, 1.0, ask, ask - riskDist, pnl) || pnl >= 0)
      return 0;
   double lot = MathFloor(AccountInfoDouble(ACCOUNT_BALANCE) * InpRiskPct / 100.0 / (-pnl) / step) * step;
   lot = MathMin(lot, SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX));
   if(lot < SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN))
      return 0;
   return NormalizeDouble(lot, 2);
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

void Open(int dir)
  {
   if(!SessionOpen())
      return;
   double atr = Atr();
   if(atr <= 0)
      return;
   double riskDist = InpStopAtr * atr;
   MqlTick q;
   if(!SymbolInfoTick(_Symbol, q))
      return;
   double spread = q.ask - q.bid;
   if(spread > InpMaxSpreadToRisk * riskDist)
     {
      PrintFormat("[BREAKOUT] SKIP_SPREAD %.2f > %.2f", spread, InpMaxSpreadToRisk * riskDist);
      return;
     }
   double lot = LotFor(riskDist);
   if(lot <= 0)
     {
      PrintFormat("[BREAKOUT] SKIP_LOT risk=%.2f balance=%.2f: không đủ lot tối thiểu", riskDist, AccountInfoDouble(ACCOUNT_BALANCE));
      return;
     }
   double price = dir > 0 ? q.ask : q.bid;
   double minGap = (SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL) + 5) * _Point;
   double r = MathMax(riskDist, minGap);
   double sl = NormalizeDouble(price - dir * r, _Digits);
   double tp = InpExitMode == 2 ? NormalizeDouble(price + dir * InpTargetR * r, _Digits) : 0;
   bool ok = dir > 0 ? trade.Buy(lot, _Symbol, 0, sl, tp, "BREAKOUT") : trade.Sell(lot, _Symbol, 0, sl, tp, "BREAKOUT");
   uint rc = trade.ResultRetcode();
   if(!ok || (rc != TRADE_RETCODE_DONE && rc != TRADE_RETCODE_PLACED))
     {
      PrintFormat("[BREAKOUT] OPEN_FAILED dir=%d retcode=%u %s", dir, rc, trade.ResultRetcodeDescription());
      return;
     }
   nOpened++;
   double fill = trade.ResultPrice() > 0 ? trade.ResultPrice() : price;
   posId = 0;
   if(HistoryDealSelect(trade.ResultDeal()))
      posId = HistoryDealGetInteger(trade.ResultDeal(), DEAL_POSITION_ID);
   posEntry = fill; posRisk = r; posBest = fill; posSide = dir; modFails = 0;
   int k = ArraySize(plans);
   ArrayResize(plans, k + 1);
   plans[k].order = trade.ResultOrder(); plans[k].side = dir; plans[k].sl = sl; plans[k].tp = tp; plans[k].risk = r; plans[k].atr = atr;
   Journal("opens.csv", "time,side,signal,fill,price,sl,tp,risk,atr,spread,lot,balance,order",
           StringFormat("%s,%s,%d,%.3f,%.3f,%.3f,%.3f,%.2f,%.2f,%.3f,%.2f,%.2f,%I64u", TimeToString(TimeCurrent(), TIME_DATE | TIME_SECONDS),
                        dir > 0 ? "BUY" : "SELL", InpSignal, fill, price, sl, tp, r, atr, spread, lot, AccountInfoDouble(ACCOUNT_BALANCE), trade.ResultOrder()));
  }

ulong Ticket()
  {
   if(posId == 0)
      return 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      ulong t = PositionGetTicket(i);
      if(t > 0 && PositionGetInteger(POSITION_IDENTIFIER) == posId)
         return t;
     }
   return 0;
  }

void Backoff(string what, ulong t)
  {
   manageRetry = TimeCurrent() + 60;
   PrintFormat("[BREAKOUT] %s_FAILED ticket=%I64u retcode=%u %s (chờ 60 s)", what, t, trade.ResultRetcode(), trade.ResultRetcodeDescription());
  }

// Quản lý vị thế: đóng cuối ngày / thứ sáu; dời dừng theo kiểu thoát 0/1 khi có nến mới (newBar)
void Manage(bool newBar)
  {
   ulong t = Ticket();
   if(t == 0)
     {
      posId = 0;
      return;
     }
   if(TimeCurrent() < manageRetry || !PositionSelectByTicket(t))
      return;
   MqlDateTime d;
   TimeToStruct(TimeCurrent(), d);
   bool eod = (InpSignal == 1 && InpCloseEod && d.hour >= InpEodHour) || (InpCloseFriday && d.day_of_week == 5 && d.hour >= InpEodHour);
   if(eod)
     {
      if(!trade.PositionClose(t))
         Backoff("CLOSE", t);
      return;
     }
   if(InpExitMode == 2 || !newBar)
      return;
   double curSl = PositionGetDouble(POSITION_SL), tp = PositionGetDouble(POSITION_TP), newSl = curSl;
   double hi1 = iHigh(_Symbol, InpTf, 1), lo1 = iLow(_Symbol, InpTf, 1);
   posBest = posSide > 0 ? MathMax(posBest, hi1) : MathMin(posBest, lo1);
   if(InpExitMode == 0)
     {
      double atr = Atr();
      if(atr <= 0)
         return;
      newSl = posSide > 0 ? posBest - InpTrailAtr * atr : posBest + InpTrailAtr * atr;
     }
   else
     {
      double ch[];
      ArraySetAsSeries(ch, true);
      if((posSide > 0 ? CopyLow(_Symbol, InpTf, 1, InpExitBars, ch) : CopyHigh(_Symbol, InpTf, 1, InpExitBars, ch)) < InpExitBars)
         return;
      newSl = posSide > 0 ? ch[ArrayMinimum(ch)] : ch[ArrayMaximum(ch)];
     }
   newSl = NormalizeDouble(newSl, _Digits);
   MqlTick q;
   if(!SymbolInfoTick(_Symbol, q))
      return;
   double minGap = (SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL) + 5) * _Point;
   bool better = posSide > 0 ? newSl > curSl + _Point : newSl < curSl - _Point;
   bool room = posSide > 0 ? q.bid - newSl > minGap : newSl - q.ask > minGap;
   if(!better || !room || modFails >= 3)
      return;
   if(trade.PositionModify(t, newSl, tp))
     {
      modFails = 0;
      for(int j = 0; j < ArraySize(opens); j++)
         if(opens[j].id == posId) { opens[j].trailed = true; opens[j].sl = newSl; }
     }
   else
     {
      modFails++;
      Backoff("TRAIL", t);
     }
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

void OnTradeTransaction(const MqlTradeTransaction &trans, const MqlTradeRequest &request, const MqlTradeResult &result)
  {
   if(trans.type != TRADE_TRANSACTION_DEAL_ADD)
      return;
   ulong deal = trans.deal;
   if(!HistoryDealSelect(deal) || HistoryDealGetString(deal, DEAL_SYMBOL) != _Symbol || HistoryDealGetInteger(deal, DEAL_MAGIC) != InpMagic)
      return;
   long entry = HistoryDealGetInteger(deal, DEAL_ENTRY);
   long id = HistoryDealGetInteger(deal, DEAL_POSITION_ID);
   double price = HistoryDealGetDouble(deal, DEAL_PRICE);
   if(entry == DEAL_ENTRY_IN)
     {
      ulong order = (ulong)HistoryDealGetInteger(deal, DEAL_ORDER);
      int p = -1;
      for(int j = 0; j < ArraySize(plans); j++)
         if(plans[j].order == order)
            p = j;
      if(p < 0)
         return;
      int k = ArraySize(opens);
      ArrayResize(opens, k + 1);
      opens[k].id = id; opens[k].time = (datetime)HistoryDealGetInteger(deal, DEAL_TIME); opens[k].side = plans[p].side;
      opens[k].entry = price; opens[k].sl0 = plans[p].sl; opens[k].sl = plans[p].sl; opens[k].tp = plans[p].tp; opens[k].risk = plans[p].risk;
      opens[k].profit = 0; opens[k].swap = 0; opens[k].comm = HistoryDealGetDouble(deal, DEAL_COMMISSION); opens[k].trailed = false;
      int n = ArraySize(plans);
      for(int j = p; j < n - 1; j++)
         plans[j] = plans[j + 1];
      ArrayResize(plans, n - 1);
      return;
     }
   if(entry != DEAL_ENTRY_OUT && entry != DEAL_ENTRY_OUT_BY)
      return;
   int k = -1;
   for(int j = 0; j < ArraySize(opens); j++)
      if(opens[j].id == id)
         k = j;
   if(k < 0)
      return;
   opens[k].profit += HistoryDealGetDouble(deal, DEAL_PROFIT);
   opens[k].swap += HistoryDealGetDouble(deal, DEAL_SWAP);
   opens[k].comm += HistoryDealGetDouble(deal, DEAL_COMMISSION);
   for(int q = PositionsTotal() - 1; q >= 0; q--)
      if(PositionGetTicket(q) > 0 && PositionGetInteger(POSITION_IDENTIFIER) == id)
         return;
   long reason = HistoryDealGetInteger(deal, DEAL_REASON);
   string why = reason == DEAL_REASON_SL ? (opens[k].trailed ? "TRAIL" : "SL") : reason == DEAL_REASON_TP ? "TP" : reason == DEAL_REASON_EXPERT ? "TIME" : "OTHER";
   double net = opens[k].profit + opens[k].swap + opens[k].comm;
   double rr = opens[k].risk > 0 ? opens[k].side * (price - opens[k].entry) / opens[k].risk : 0;
   int s = opens[k].side > 0 ? 0 : 1;
   nTrades[s]++;
   usd[s] += net;
   if(net > 0)
      nWins[s]++;
   datetime now = (datetime)HistoryDealGetInteger(deal, DEAL_TIME);
   Journal("trades.csv", "open_time,close_time,side,entry,exit,sl0,sl,tp,reason,r,profit,swap,commission,net,hold_s,volume,balance",
           StringFormat("%s,%s,%s,%.3f,%.3f,%.3f,%.3f,%.3f,%s,%.2f,%.2f,%.2f,%.2f,%.2f,%I64d,%.2f,%.2f",
                        TimeToString(opens[k].time, TIME_DATE | TIME_SECONDS), TimeToString(now, TIME_DATE | TIME_SECONDS),
                        opens[k].side > 0 ? "BUY" : "SELL", opens[k].entry, price, opens[k].sl0, opens[k].sl, opens[k].tp, why, rr,
                        opens[k].profit, opens[k].swap, opens[k].comm, net, (long)(now - opens[k].time), HistoryDealGetDouble(deal, DEAL_VOLUME),
                        AccountInfoDouble(ACCOUNT_BALANCE)));
   int n = ArraySize(opens);
   for(int j = k; j < n - 1; j++)
      opens[j] = opens[j + 1];
   ArrayResize(opens, n - 1);
  }

int MyPositions()
  {
   int c = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      ulong t = PositionGetTicket(i);
      if(t > 0 && PositionGetString(POSITION_SYMBOL) == _Symbol && PositionGetInteger(POSITION_MAGIC) == InpMagic)
         c++;
     }
   return c;
  }

// Kiểu 2: quản lý mọi vị thế của bot — đóng cuối ngày / thứ sáu; bám dừng theo đáy/đỉnh InpHlBars nến xác nhận khi đã lời ≥ 1 R
void Manage2(bool newConfirmBar)
  {
   if(TimeCurrent() < manageRetry)
      return;
   MqlDateTime d;
   TimeToStruct(TimeCurrent(), d);
   bool eod = (InpCloseEod && d.hour >= InpEodHour) || (InpCloseFriday && d.day_of_week == 5 && d.hour >= InpEodHour);
   MqlTick q;
   if(!SymbolInfoTick(_Symbol, q))
      return;
   double minGap = (SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL) + 5) * _Point;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      ulong t = PositionGetTicket(i);
      if(t == 0 || PositionGetString(POSITION_SYMBOL) != _Symbol || PositionGetInteger(POSITION_MAGIC) != InpMagic)
         continue;
      if(eod)
        {
         if(!trade.PositionClose(t))
            Backoff("CLOSE", t);
         continue;
        }
      if(InpHlBars <= 0 || !newConfirmBar)
         continue;
      long id = PositionGetInteger(POSITION_IDENTIFIER);
      int side = PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY ? 1 : -1;
      double open = PositionGetDouble(POSITION_PRICE_OPEN), curSl = PositionGetDouble(POSITION_SL), tp = PositionGetDouble(POSITION_TP);
      double risk = MathAbs(open - curSl);
      int rec = -1;
      for(int j = 0; j < ArraySize(opens); j++)
         if(opens[j].id == id)
            rec = j;
      if(rec >= 0)
         risk = opens[rec].risk;
      double cur = side > 0 ? q.bid : q.ask;
      if(risk <= 0 || side * (cur - open) < risk)
         continue;   // chưa lời đủ 1 R: giữ dừng ban đầu
      double ch[];
      ArraySetAsSeries(ch, true);
      if((side > 0 ? CopyLow(_Symbol, InpConfirmTf, 1, InpHlBars, ch) : CopyHigh(_Symbol, InpConfirmTf, 1, InpHlBars, ch)) < InpHlBars)
         continue;
      double newSl = NormalizeDouble(side > 0 ? ch[ArrayMinimum(ch)] : ch[ArrayMaximum(ch)], _Digits);
      bool better = side > 0 ? newSl > curSl + _Point : newSl < curSl - _Point;
      bool room = side > 0 ? q.bid - newSl > minGap : newSl - q.ask > minGap;
      if(!better || !room)
         continue;
      if(trade.PositionModify(t, newSl, tp))
        {
         if(rec >= 0) { opens[rec].trailed = true; opens[rec].sl = newSl; }
        }
      else
         Backoff("TRAIL", t);
     }
  }

// Kiểu 2: các mức ngày; trả về số mức, mảng giá và mã loại (0 ngày trước, 1 tuần trước, 2 pivot, 3 phiên Á, 4 giá mở ± ATR), chiều kỳ vọng
int DayLevels(double &lv[], int &kind[], int &dir[])
  {
   int n = 0;
   ArrayResize(lv, 12); ArrayResize(kind, 12); ArrayResize(dir, 12);
   double pdh = iHigh(_Symbol, PERIOD_D1, 1), pdl = iLow(_Symbol, PERIOD_D1, 1), pdc = iClose(_Symbol, PERIOD_D1, 1);
   if(InpLvlPrevDay && pdh > 0 && pdl > 0)
     {
      lv[n] = pdh; kind[n] = 0; dir[n++] = 1;
      lv[n] = pdl; kind[n] = 0; dir[n++] = -1;
     }
   double pwh = iHigh(_Symbol, PERIOD_W1, 1), pwl = iLow(_Symbol, PERIOD_W1, 1);
   if(InpLvlPrevWeek && pwh > 0 && pwl > 0)
     {
      lv[n] = pwh; kind[n] = 1; dir[n++] = 1;
      lv[n] = pwl; kind[n] = 1; dir[n++] = -1;
     }
   if(InpLvlPivot && pdh > 0 && pdl > 0 && pdc > 0)
     {
      double pp = (pdh + pdl + pdc) / 3.0;
      lv[n] = 2 * pp - pdl; kind[n] = 2; dir[n++] = 1;
      lv[n] = 2 * pp - pdh; kind[n] = 2; dir[n++] = -1;
     }
   if(InpLvlAsia)
     {
      MqlDateTime d;
      TimeToStruct(TimeCurrent(), d);
      if(d.hour >= InpAsiaEnd)
        {
         datetime dayStart = TimeCurrent() - (TimeCurrent() % 86400);
         MqlRates r[];
         ArraySetAsSeries(r, false);
         int got = CopyRates(_Symbol, InpConfirmTf, dayStart, dayStart + InpAsiaEnd * 3600 - 1, r);
         if(got > 0)
           {
            double ah = r[0].high, al = r[0].low;
            for(int k = 1; k < got; k++) { ah = MathMax(ah, r[k].high); al = MathMin(al, r[k].low); }
            lv[n] = ah; kind[n] = 3; dir[n++] = 1;
            lv[n] = al; kind[n] = 3; dir[n++] = -1;
           }
        }
     }
   if(InpOpenAtr > 0 && atrD1Handle != INVALID_HANDLE)
     {
      double a[1];
      double o = iOpen(_Symbol, PERIOD_D1, 0);
      if(CopyBuffer(atrD1Handle, 0, 1, 1, a) == 1 && a[0] > 0 && o > 0)
        {
         lv[n] = o + InpOpenAtr * a[0]; kind[n] = 4; dir[n++] = 1;
         lv[n] = o - InpOpenAtr * a[0]; kind[n] = 4; dir[n++] = -1;
        }
     }
   return n;
  }

// Kiểu 2: nến xác nhận vừa đóng vượt mức lần đầu (nến trước chưa vượt) → vào lệnh; mỗi mức mỗi ngày 1 lệnh
void DayBreakouts()
  {
   double c1 = iClose(_Symbol, InpConfirmTf, 1), c2 = iClose(_Symbol, InpConfirmTf, 2);
   if(c1 <= 0 || c2 <= 0)
      return;
   long today = (long)(TimeCurrent() / 86400);
   MqlDateTime d;
   TimeToStruct(TimeCurrent(), d);
   if(d.hour < InpHourFrom || d.hour >= InpHourTo)
      return;
   double lv[]; int kind[], dir[];
   int n = DayLevels(lv, kind, dir);
   for(int i = 0; i < n; i++)
     {
      int side = dir[i];
      if((side > 0 && !InpAllowLong) || (side < 0 && !InpAllowShort))
         continue;
      // phá vỡ: nến đóng vượt mức + đệm (lọc phá vỡ giả), nến trước chưa vượt mức
      bool crossed = side > 0 ? (c1 > lv[i] + InpBreakBuffer && c2 <= lv[i]) : (c1 < lv[i] - InpBreakBuffer && c2 >= lv[i]);
      if(!crossed)
         continue;
      int slot = kind[i] * 2 + (side > 0 ? 0 : 1);
      if(lvlDay[slot] == today || !TrendOk(side, c1))
         continue;
      if(MyPositions() >= InpMaxPos)
         return;
      lvlDay[slot] = today;
      Open(side);
     }
  }

void OnTick()
  {
   datetime b = iTime(_Symbol, InpTf, 0);
   bool newBar = b != lastBar;
   if(newBar)
      lastBar = b;
   if(InpSignal == 2)
     {
      datetime cb = iTime(_Symbol, InpConfirmTf, 0);
      bool newConfirm = cb != lastConfirmBar;
      if(newConfirm)
         lastConfirmBar = cb;
      Manage2(newConfirm);
      if(newConfirm && MyPositions() < InpMaxPos)
         DayBreakouts();
      return;
     }
   Manage(newBar);
   if(Ticket() != 0)
      return;
   if(InpSignal == 0)
     {
      if(!newBar)
         return;
      int dir = ChannelBreakout();
      if(dir != 0)
         Open(dir);
      return;
     }
   // kiểu 1: phá đỉnh/đáy ngày hôm trước theo tick, mỗi ngày mỗi chiều tối đa 1 lệnh
   MqlTick q;
   if(!SymbolInfoTick(_Symbol, q))
      return;
   long today = (long)(TimeCurrent() / 86400);
   double pdh = iHigh(_Symbol, PERIOD_D1, 1), pdl = iLow(_Symbol, PERIOD_D1, 1), c1 = iClose(_Symbol, InpTf, 1);
   if(pdh <= 0 || pdl <= 0 || c1 <= 0)
      return;
   if(InpAllowLong && lastEntryDay[0] != today && q.ask > pdh + InpBreakBuffer && TrendOk(1, c1))
     {
      lastEntryDay[0] = today;
      Open(1);
      return;
     }
   if(InpAllowShort && lastEntryDay[1] != today && q.bid < pdl - InpBreakBuffer && TrendOk(-1, c1))
     {
      lastEntryDay[1] = today;
      Open(-1);
     }
  }
