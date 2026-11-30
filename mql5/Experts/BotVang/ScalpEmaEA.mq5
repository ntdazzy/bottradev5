// ScalpEma: bot scalp vàng chốt lời/dừng lỗ cố định theo giá (nghiên cứu theo yêu cầu chủ bot 12/10/2026 — "bot kiếm lời
// mỗi ngày, chốt 5 hoặc 10 giá"). Tín hiệu trên nến M5 ĐÃ ĐÓNG: xu hướng = EMA50 trên/dưới EMA200; nến vừa đóng chạm EMA50
// rồi đóng lại đúng phía xu hướng → vào lệnh thị trường. Một lệnh mỗi lúc, quá max_hold giờ thì đóng. Chỉ chạy demo/máy thử.
#property strict
#property version     "1.00"
#property description "ScalpEma 1.00: scalp vàng hồi về EMA50 theo xu hướng EMA50/EMA200 khung M5, chốt lời/dừng lỗ cố định. Chỉ demo/máy thử."
#include <Trade/Trade.mqh>

input double   InpTp = 10.0;                    // Chốt lời cách điểm vào (giá)
input double   InpSl = 10.0;                    // Dừng lỗ cách điểm vào (giá)
input int      InpFast = 50;                    // EMA nhanh (khung M5)
input int      InpSlow = 200;                   // EMA chậm (khung M5)
input int      InpMaxHoldMin = 240;             // Giữ lệnh tối đa bấy nhiêu phút rồi đóng
input int      InpHourFrom = 1;                 // Chỉ vào lệnh từ giờ này (giờ sàn)
input int      InpHourTo = 21;                  // tới trước giờ này
input int      InpSide = 0;                     // 0 = cả hai chiều, 1 = chỉ Mua, −1 = chỉ Bán
input double   InpLot = 0.01;                   // Lot cố định
input long     InpMagic = 20261013;             // Mã nhận diện lệnh của bot

CTrade   trade;
int      hFast = INVALID_HANDLE, hSlow = INVALID_HANDLE;
datetime lastBar = 0;

int OnInit()
  {
   if(!MQLInfoInteger(MQL_TESTER) && AccountInfoInteger(ACCOUNT_TRADE_MODE) != ACCOUNT_TRADE_MODE_DEMO)
     {
      Print("[SCALPEMA] REFUSED: không phải tài khoản demo — bot không chạy");
      return INIT_FAILED;
     }
   if(InpTp <= 0 || InpSl <= 0 || InpFast < 2 || InpSlow <= InpFast || InpMaxHoldMin < 1 || InpSide < -1 || InpSide > 1)
      return INIT_PARAMETERS_INCORRECT;
   hFast = iMA(_Symbol, PERIOD_M5, InpFast, 0, MODE_EMA, PRICE_CLOSE);
   hSlow = iMA(_Symbol, PERIOD_M5, InpSlow, 0, MODE_EMA, PRICE_CLOSE);
   if(hFast == INVALID_HANDLE || hSlow == INVALID_HANDLE)
      return INIT_FAILED;
   trade.SetExpertMagicNumber((ulong)InpMagic);
   trade.SetDeviationInPoints(100);
   trade.SetTypeFillingBySymbol(_Symbol);
   PrintFormat("[SCALPEMA] START %s tp=%.2f sl=%.2f ema=%d/%d hold=%d hours=%d-%d side=%d lot=%.2f", _Symbol, InpTp, InpSl, InpFast, InpSlow,
               InpMaxHoldMin, InpHourFrom, InpHourTo, InpSide, InpLot);
   return INIT_SUCCEEDED;
  }

void OnDeinit(const int reason)
  {
   IndicatorRelease(hFast);
   IndicatorRelease(hSlow);
  }

// Vị thế của bot (0 nếu không có)
ulong MyPosition()
  {
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      ulong t = PositionGetTicket(i);
      if(t > 0 && PositionGetString(POSITION_SYMBOL) == _Symbol && PositionGetInteger(POSITION_MAGIC) == InpMagic)
         return t;
     }
   return 0;
  }

void OnTick()
  {
   ulong pos = MyPosition();
   if(pos > 0 && PositionSelectByTicket(pos) && TimeCurrent() - (datetime)PositionGetInteger(POSITION_TIME) >= InpMaxHoldMin * 60)
      trade.PositionClose(pos);
   datetime bar = iTime(_Symbol, PERIOD_M5, 0);
   if(bar == lastBar)
      return;
   lastBar = bar;
   if(MyPosition() > 0)
      return;
   MqlDateTime d;
   TimeToStruct(TimeCurrent(), d);
   if(d.day_of_week < 1 || d.day_of_week > 5 || d.hour < InpHourFrom || d.hour >= InpHourTo)
      return;
   double f[1], s[1];
   if(CopyBuffer(hFast, 0, 1, 1, f) < 1 || CopyBuffer(hSlow, 0, 1, 1, s) < 1)
      return;
   double lo = iLow(_Symbol, PERIOD_M5, 1), hi = iHigh(_Symbol, PERIOD_M5, 1), cl = iClose(_Symbol, PERIOD_M5, 1);
   int dir = 0;
   if(f[0] > s[0] && lo <= f[0] && cl > f[0])
      dir = 1;
   if(f[0] < s[0] && hi >= f[0] && cl < f[0])
      dir = -1;
   if(dir == 0 || (InpSide != 0 && dir != InpSide))
      return;
   MqlTick q;
   if(!SymbolInfoTick(_Symbol, q))
      return;
   double price = dir > 0 ? q.ask : q.bid;
   double sl = NormalizeDouble(price - dir * InpSl, _Digits), tp = NormalizeDouble(price + dir * InpTp, _Digits);
   if(dir > 0)
      trade.Buy(InpLot, _Symbol, 0, sl, tp, "SCALPEMA");
   else
      trade.Sell(InpLot, _Symbol, 0, sl, tp, "SCALPEMA");
  }
