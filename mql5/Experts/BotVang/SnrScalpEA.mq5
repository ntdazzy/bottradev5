// SnrScalp: lướt sóng ở mức cản (hỗ trợ/kháng cự, SNR) — yêu cầu chủ bot 19/10/2026: lệnh thị trường, ăn 5–10 giá, có bám dừng.
// 1) Mức cản: mỗi đỉnh/đáy (pivot n nến mỗi bên) của khung lớn ĐÃ ĐÓNG → vùng [P−w, P+w], w = InpZoneAtr×ATR(14) khung lớn (ít nhất
//    InpZoneMin giá). Đỉnh/đáy mới trùng vùng cũ cùng phía → gộp vào vùng cũ, tăng số lần xác nhận (tests), làm mới tuổi.
//    Vùng sống InpZoneLifeH giờ. Nến khung nhỏ ĐÓNG xuyên qua mép xa = vùng hỏng, bỏ. Chỉ vào ở vùng có tests ≥ InpMinTests.
// 2) Lần chạm: giá phải rời vùng ≥ InpArmAtr×ATR rồi quay lại chạm mới tính 1 lần chạm; chỉ vào ở lần chạm 1..InpMaxTouch (quá thì bỏ
//    vùng); mỗi lần chạm tối đa 1 cơ hội vào lệnh.
// 3) Tín hiệu (InpEntryMode):
//    0 = nến khung nhỏ ĐÃ ĐÓNG chạm vùng, râu phía vùng ≥ InpWickMin cả nến, đóng cửa ra ngoài vùng (InpCloseOut) → lệnh thị trường ở
//        tick đầu sau khi nến đóng (chỉ xét 5 nến râu ≥30% đầu tiên của lần chạm);
//    1 = theo tick: giá vào vùng, không xuyên quá mép xa hơn InpPierceAtr×ATR, rồi bật lại ≥ InpBounce giá từ điểm xa nhất → vào ngay.
// 4) Dừng lỗ: InpSlMode 0 = cố định InpSl giá; 1 = ngoài mép xa vùng + InpSlBuffer, kẹp [InpSlMin, InpSlMax] (xa hơn InpSlMax thì bỏ).
//    Chốt lời InpTp giá (0 = không đặt). Bám dừng: lãi ≥ InpTrailStart thì dừng lỗ = giá hiện tại ∓ InpTrailDist, chỉ dời khi tốt hơn
//    ≥ InpTrailStep. Quá InpMaxHoldMin phút thì đóng. Lot cố định. Khởi động lại thì dựng lại vùng + lần chạm từ lịch sử nến.
//    Sổ lệnh Common\Files\<InpFolder>\opens.csv (mỗi lần vào) và trades.csv (mỗi lệnh đã đóng). Chỉ chạy demo / máy thử.
// 5) 1.10 — bộ lọc bối cảnh (từ nghiên cứu local/snr-reaction-20261019: mức thật ≈ mức giả, lợi thế nằm ở bối cảnh lúc chạm):
//    chỉ mua khi giá đóng nến tín hiệu trên EMA(InpTrendEma) H1, chỉ bán khi dưới; giá cách EMA trong [InpEmaDistMin, InpEmaDistMax] × ATR14(H1);
//    15 phút trước tín hiệu giá không chạy quá InpApproachMax × ATR14(H1) (không lao nhanh vào mức). EMA/ATR lấy ở nến H1 đã đóng.
// 6) 1.20 — lot theo % số dư (InpRiskPct, làm tròn xuống bước lot; dưới lot tối thiểu thì bỏ) và nhồi lệnh (DCA, InpDcaAdds > 0, chỉ khi
//    InpMaxPositions = 1): giá đi ngược InpDcaStep giá so với lần vào gần nhất thì vào thêm một lệnh cùng chiều, cùng lot, cùng dừng lỗ và
//    cùng mức chốt lời của lệnh đầu; mỗi lệnh vẫn bám dừng riêng. Thua cả rổ = (1 + số lệnh nhồi) × rủi ro một lệnh.
#property strict
#property version     "1.20"
#property description "SnrScalp 1.20: phản ứng giá ở mức cản (SNR), lọc bối cảnh tùy chọn, lot theo % số dư, nhồi lệnh tùy chọn; lệnh thị trường, chốt 10, bám dừng. Chỉ demo/máy thử."
#include <Trade/Trade.mqh>

input ENUM_TIMEFRAMES InpZoneTf = PERIOD_H1;    // Khung tìm đỉnh/đáy (mức cản)
input int      InpPivotN = 3;                    // Đỉnh/đáy: cao/thấp hơn bấy nhiêu nến mỗi bên
input double   InpZoneAtr = 0.15;                // Nửa bề dày vùng (× ATR14 khung lớn)
input double   InpZoneMin = 0.30;                // Nửa bề dày vùng tối thiểu (giá)
input int      InpZoneLifeH = 72;                // Tuổi vùng (giờ); đỉnh/đáy trùng vùng thì làm mới
input int      InpMinTests = 1;                  // Chỉ vào ở vùng có ít nhất bấy nhiêu đỉnh/đáy trùng
input double   InpArmAtr = 0.5;                  // Giá phải rời vùng bao xa (× ATR) mới tính lần chạm mới
input int      InpMaxTouch = 2;                  // Chỉ vào ở lần chạm 1..N; quá N thì bỏ vùng
input ENUM_TIMEFRAMES InpSignalTf = PERIOD_M5;  // Khung nến tín hiệu / xét vùng hỏng
input int      InpEntryMode = 0;                 // 0 = nến đóng rút râu; 1 = theo tick: bật lại khỏi vùng (đo 19/10: lỗ, không dùng)
input double   InpWickMin = 0.4;                 // Chế độ 0: râu phía vùng tối thiểu (tỉ lệ cả nến)
input double   InpMinRange = 0.5;                // Chế độ 0: nến tối thiểu (giá)
input bool     InpCloseOut = true;               // Chế độ 0: nến phải đóng cửa ra ngoài vùng
input double   InpBounce = 1.0;                  // Chế độ 1: bật lại bấy nhiêu giá từ điểm xa nhất thì vào
input double   InpPierceAtr = 0.10;              // Chế độ 1: xuyên quá mép xa hơn bấy nhiêu × ATR thì bỏ lần chạm
input int      InpHourFrom = 0;                  // Giờ sàn bắt đầu được vào lệnh
input int      InpHourTo = 24;                   // Giờ sàn hết được vào lệnh
input double   InpMaxSpread = 1.0;               // Chênh lệch mua/bán lớn hơn thì không vào (0 = tắt)
input int      InpTrendEma = 200;                // Lọc xu hướng: EMA bấy nhiêu nến H1 (0 = tắt); mua chỉ khi giá trên EMA, bán chỉ khi dưới
input double   InpEmaDistMin = 1.0;              // Giá cách EMA ít nhất bấy nhiêu × ATR14(H1) (0 = không xét)
input double   InpEmaDistMax = 3.0;              // Giá cách EMA nhiều nhất bấy nhiêu × ATR14(H1) (0 = không xét)
input double   InpApproachMax = 0.7;             // 15 phút trước tín hiệu giá chạy không quá bấy nhiêu × ATR14(H1) (0 = không xét)
input int      InpSlMode = 0;                    // Dừng lỗ: 0 = cố định; 1 = ngoài mép xa vùng + đệm
input double   InpSl = 10.0;                     // Dừng lỗ cố định (giá)
input double   InpSlBuffer = 1.0;                // Dừng lỗ kiểu 1: đệm ngoài mép xa vùng (giá)
input double   InpSlMin = 3.0;                   // Dừng lỗ kiểu 1: ít nhất (giá)
input double   InpSlMax = 12.0;                  // Dừng lỗ kiểu 1: nhiều nhất (giá); xa hơn thì bỏ cơ hội
input double   InpTp = 10.0;                     // Chốt lời (giá; 0 = không đặt)
input double   InpExitAtr = 0.0;                 // >0: các khoảng dừng/chốt/bám trên là cho ATR14(H1) bằng số này, co giãn theo ATR hiện tại (0 = giá cố định)
input double   InpTrailStart = 5.0;              // Lãi bấy nhiêu giá thì bắt đầu bám dừng (0 = tắt)
input double   InpTrailDist = 3.0;               // Dừng lỗ bám cách giá hiện tại bấy nhiêu
input double   InpTrailStep = 0.5;               // Chỉ dời khi dừng lỗ mới tốt hơn bấy nhiêu
input int      InpMaxHoldMin = 240;              // Giữ lệnh tối đa (phút)
input int      InpMaxPositions = 1;              // Số lệnh mở cùng lúc tối đa
input double   InpLot = 0.01;                    // Lot cố định
input double   InpRiskPct = 0.0;                 // >0: lot = % số dư hiện tại mất khi chạm dừng lỗ ban đầu (làm tròn xuống; thay lot cố định)
input int      InpDcaAdds = 0;                   // Nhồi lệnh: tối đa bấy nhiêu lệnh thêm khi giá đi ngược (0 = tắt; chỉ khi 1 lệnh)
input double   InpDcaStep = 5.0;                 // Nhồi khi giá đi ngược bấy nhiêu giá so với lần vào gần nhất (co giãn theo InpExitAtr)
input long     InpMagic = 20261019;              // Mã nhận diện lệnh
input string   InpFolder = "SnrScalp\\demo\\SNRSCALP-1"; // Thư mục sổ lệnh (Common\Files)
input bool     InpJournal = true;                // Ghi sổ lệnh
input bool     InpDraw = true;                   // Vẽ vùng cản và điểm vào lên biểu đồ (máy thử không hình: bỏ qua)

struct Zone
  {
   double            lo, hi, atr;
   int               side;          // +1 hỗ trợ (mua), -1 kháng cự (bán)
   int               tests;         // số đỉnh/đáy đã gộp vào vùng
   datetime          created, expire;
   int               last;          // trạng thái gần nhất: 0 chưa rõ, 1 đã rời xa, 2 đang chạm
   int               episodes;      // số lần chạm đã bắt đầu
   bool              inEp, used, voided, dead;
   int               cand;          // chế độ 0: số nến râu (≥30%) đã gặp trong lần chạm
   double            ext;           // giá xa nhất trong lần chạm hiện tại
  };

struct Context                      // bối cảnh lúc có tín hiệu (ghi sổ)
  {
   double            emaDist, approach;
  };

struct Plan                         // lệnh vừa gửi, chờ khớp để ghi sổ
  {
   ulong             order;
   int               side, mode, tests, episode;
   double            lo, hi, sl, tp;
  };

struct Basket                       // rổ lệnh hiện tại (lệnh đầu + các lệnh nhồi)
  {
   bool              on;
   int               side, adds;
   double            lot, sl, tp, lastFill;
  };

struct OpenPos                      // vị thế đang mở (ghi trades.csv khi đóng hết)
  {
   long              id;
   datetime          time;
   int               side, mode, tests, episode;
   double            entry, sl0, sl, tp, lo, hi, profit, swap, comm;
   bool              trailed;
  };

CTrade   trade;
Zone     zones[];
Plan     plans[];
OpenPos  opens[];
Basket   basket;
double   zoneAtr = 0;
bool     ready = false;
datetime lastZoneBar = 0, lastSigBar = 0, manageRetry = 0;
bool     drawOn = false;
int      emaHandle = INVALID_HANDLE, atrHandle = INVALID_HANDLE;
int      nOpened = 0, nFiltered = 0;
int      nTrades[2], nWins[2];      // [0] mua, [1] bán
double   usd[2];

int OnInit()
  {
   if(!MQLInfoInteger(MQL_TESTER) && AccountInfoInteger(ACCOUNT_TRADE_MODE) != ACCOUNT_TRADE_MODE_DEMO)
     {
      Print("[SNRSCALP] REFUSED: không phải tài khoản demo — bot không chạy");
      return INIT_FAILED;
     }
   if(InpPivotN < 1 || InpMaxTouch < 1 || InpMinTests < 1 || InpEntryMode < 0 || InpEntryMode > 1 || InpSlMode < 0 || InpSlMode > 1 ||
      InpSl <= 0 || InpSlMin <= 0 || InpSlMax < InpSlMin || InpTp < 0 || InpBounce <= 0 || InpTrailStart < 0 || InpTrailDist <= 0 ||
      InpTrailStep <= 0 || InpHourFrom < 0 || InpHourTo > 24 || InpLot <= 0 || PeriodSeconds(InpSignalTf) >= PeriodSeconds(InpZoneTf) ||
      InpRiskPct < 0 || InpDcaAdds < 0 || (InpDcaAdds > 0 && (InpMaxPositions != 1 || InpDcaStep <= 0)))
      return INIT_PARAMETERS_INCORRECT;
   basket.on = false;
   ArrayInitialize(nTrades, 0);
   ArrayInitialize(nWins, 0);
   ArrayInitialize(usd, 0);
   drawOn = InpDraw && (!MQLInfoInteger(MQL_TESTER) || MQLInfoInteger(MQL_VISUAL_MODE));
   if(InpTrendEma > 0)
     {
      emaHandle = iMA(_Symbol, PERIOD_H1, InpTrendEma, 0, MODE_EMA, PRICE_CLOSE);
      if(emaHandle == INVALID_HANDLE)
         return INIT_FAILED;
     }
   if(InpTrendEma > 0 || InpApproachMax > 0 || InpExitAtr > 0)
     {
      atrHandle = iATR(_Symbol, PERIOD_H1, 14);
      if(atrHandle == INVALID_HANDLE)
         return INIT_FAILED;
     }
   trade.SetExpertMagicNumber((ulong)InpMagic);
   trade.SetDeviationInPoints(100);
   trade.SetTypeFillingBySymbol(_Symbol);
   PrintFormat("[SNRSCALP] START 1.20 %s zone=%s n=%d w=%.2fatr(min %.2f) life=%dh tests>=%d arm=%.2f touch<=%d sig=%s mode=%d wick>=%.2f bounce=%.2f pierce=%.2f hours=%d-%d ema=%d dist=%.2f..%.2f approach<=%.2f sl=%d/%.2f(%.2f..%.2f+%.2f) tp=%.2f exitatr=%.1f trail=%.2f/%.2f/%.2f hold=%dm pos<=%d lot=%.2f risk=%.1f%% dca=%d/%.2f",
               _Symbol, EnumToString(InpZoneTf), InpPivotN, InpZoneAtr, InpZoneMin, InpZoneLifeH, InpMinTests, InpArmAtr, InpMaxTouch,
               EnumToString(InpSignalTf), InpEntryMode, InpWickMin, InpBounce, InpPierceAtr, InpHourFrom, InpHourTo, InpTrendEma, InpEmaDistMin,
               InpEmaDistMax, InpApproachMax, InpSlMode, InpSl, InpSlMin, InpSlMax, InpSlBuffer, InpTp, InpExitAtr, InpTrailStart, InpTrailDist,
               InpTrailStep, InpMaxHoldMin, InpMaxPositions, InpLot, InpRiskPct, InpDcaAdds, InpDcaStep);
   return INIT_SUCCEEDED;
  }

// Lot cho khoảng dừng lỗ slDist: cố định, hoặc % số dư hiện tại (làm tròn xuống bước lot; 0 = không đủ lot tối thiểu)
double LotFor(double slDist)
  {
   if(InpRiskPct <= 0)
      return InpLot;
   double tv = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE), ts = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_SIZE);
   double step = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP), lotMin = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN), lotMax = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX);
   if(tv <= 0 || ts <= 0 || step <= 0 || slDist <= 0)
      return 0;
   double lossPerLot = slDist / ts * tv;
   double lot = MathFloor(AccountInfoDouble(ACCOUNT_BALANCE) * InpRiskPct / 100.0 / lossPerLot / step) * step;
   if(lot < lotMin)
      return 0;
   return MathMin(lot, lotMax);
  }

// Nhồi lệnh: giá đi ngược đủ InpDcaStep so với lần vào gần nhất → thêm lệnh cùng chiều, cùng lot, dừng lỗ và chốt lời của lệnh đầu
void DcaAdd(const MqlTick &q)
  {
   if(InpDcaAdds <= 0 || !basket.on || basket.adds >= InpDcaAdds)
      return;
   double price = basket.side > 0 ? q.ask : q.bid;
   double adverse = basket.side > 0 ? basket.lastFill - price : price - basket.lastFill;
   if(adverse < InpDcaStep * ExitScale())
      return;
   bool ok = basket.side > 0 ? trade.Buy(basket.lot, _Symbol, 0, basket.sl, basket.tp, "SNRSCALP-DCA")
             : trade.Sell(basket.lot, _Symbol, 0, basket.sl, basket.tp, "SNRSCALP-DCA");
   uint rc = trade.ResultRetcode();
   if(!ok || (rc != TRADE_RETCODE_DONE && rc != TRADE_RETCODE_PLACED))
     {
      Backoff("DCA", 0);
      return;
     }
   basket.adds++;
   basket.lastFill = trade.ResultPrice() > 0 ? trade.ResultPrice() : price;
   nOpened++;
   DrawEntry(basket.side, TimeCurrent(), basket.lastFill);
   int kp = ArraySize(plans);
   ArrayResize(plans, kp + 1);
   plans[kp].order = trade.ResultOrder(); plans[kp].side = basket.side; plans[kp].mode = 2; plans[kp].tests = 0; plans[kp].episode = basket.adds;
   plans[kp].lo = 0; plans[kp].hi = 0; plans[kp].sl = basket.sl; plans[kp].tp = basket.tp;
   Journal("opens.csv", "time,side,mode,fill,price,sl,tp,zone_lo,zone_hi,zone_tests,touch,metric,spread,zone_atr,ema_dist,approach,lot,order",
           StringFormat("%s,%s,2,%.3f,%.3f,%.3f,%.3f,0,0,0,%d,%.2f,%.3f,0,0,0,%.2f,%I64u", TimeToString(TimeCurrent(), TIME_DATE | TIME_SECONDS),
                        basket.side > 0 ? "BUY" : "SELL", basket.lastFill, price, basket.sl, basket.tp, basket.adds, adverse, q.ask - q.bid, basket.lot,
                        trade.ResultOrder()));
  }

void OnDeinit(const int reason)
  {
   if(drawOn)
      ObjectsDeleteAll(0, "SNR_");
   if(emaHandle != INVALID_HANDLE)
      IndicatorRelease(emaHandle);
   if(atrHandle != INVALID_HANDLE)
      IndicatorRelease(atrHandle);
   PrintFormat("[SNRSCALP] SUMMARY trades=%d net=%.2f BUY=%d/%.2f(win %d) SELL=%d/%.2f(win %d) opened=%d filtered=%d zones_left=%d",
               nTrades[0] + nTrades[1], usd[0] + usd[1], nTrades[0], usd[0], nWins[0], nTrades[1], usd[1], nWins[1], nOpened, nFiltered, ArraySize(zones));
  }

// Hệ số co giãn khoảng dừng/chốt/bám theo ATR14(H1) nến đã đóng (1.0 khi InpExitAtr = 0 hoặc thiếu dữ liệu)
double ExitScale()
  {
   if(InpExitAtr <= 0 || atrHandle == INVALID_HANDLE)
      return 1.0;
   double a[1];
   if(CopyBuffer(atrHandle, 0, 1, 1, a) != 1 || a[0] <= 0)
      return 1.0;
   return a[0] / InpExitAtr;
  }

// Bộ lọc bối cảnh 1.10 tại giá đóng nến tín hiệu (EMA/ATR của nến H1 đã đóng). Trả về false nếu thiếu dữ liệu hoặc không đạt.
bool ContextOk(int side, double price, Context &cx)
  {
   cx.emaDist = 0; cx.approach = 0;
   double atr = 0;
   if(atrHandle != INVALID_HANDLE)
     {
      double a[1];
      if(CopyBuffer(atrHandle, 0, 1, 1, a) != 1 || a[0] <= 0)
         return false;
      atr = a[0];
     }
   if(InpTrendEma > 0)
     {
      double e[1];
      if(CopyBuffer(emaHandle, 0, 1, 1, e) != 1 || e[0] <= 0)
         return false;
      if(side * (price - e[0]) <= 0)
         return false;
      cx.emaDist = MathAbs(price - e[0]) / atr;
      if((InpEmaDistMin > 0 && cx.emaDist < InpEmaDistMin) || (InpEmaDistMax > 0 && cx.emaDist > InpEmaDistMax))
         return false;
     }
   if(InpApproachMax > 0)
     {
      int back = MathMax(1, 900 / PeriodSeconds(InpSignalTf));   // số nến tín hiệu ứng với 15 phút
      double c1 = iClose(_Symbol, InpSignalTf, 1), c0 = iClose(_Symbol, InpSignalTf, 1 + back);
      if(c1 <= 0 || c0 <= 0)
         return false;
      cx.approach = MathAbs(c1 - c0) / atr;
      if(cx.approach > InpApproachMax)
         return false;
     }
   return true;
  }

string ZoneName(const Zone &z)
  {
   return StringFormat("SNR_%s_%I64d_%s", z.side > 0 ? "S" : "R", (long)z.created, DoubleToString(z.lo, _Digits));
  }

// Hình chữ nhật vùng cản: xanh = hỗ trợ, đỏ = kháng cự; kéo dài tới lúc hết tuổi; chú thích số lần xác nhận
void DrawZone(const Zone &z)
  {
   if(!drawOn)
      return;
   string n = ZoneName(z);
   if(ObjectFind(0, n) < 0)
     {
      ObjectCreate(0, n, OBJ_RECTANGLE, 0, z.created, z.lo, z.expire, z.hi);
      ObjectSetInteger(0, n, OBJPROP_COLOR, z.side > 0 ? clrMediumSeaGreen : clrIndianRed);
      ObjectSetInteger(0, n, OBJPROP_FILL, true);
      ObjectSetInteger(0, n, OBJPROP_BACK, true);
      ObjectSetInteger(0, n, OBJPROP_SELECTABLE, false);
     }
   else
      ObjectSetInteger(0, n, OBJPROP_TIME, 1, z.expire);
   ObjectSetString(0, n, OBJPROP_TOOLTIP, StringFormat("%s: %d dinh/day trung", z.side > 0 ? "Ho tro" : "Khang cu", z.tests));
  }

void DrawEntry(int side, datetime t, double price)
  {
   if(!drawOn)
      return;
   string n = StringFormat("SNR_in_%s_%I64d", side > 0 ? "B" : "S", (long)t);
   ObjectCreate(0, n, side > 0 ? OBJ_ARROW_BUY : OBJ_ARROW_SELL, 0, t, price);
   ObjectSetInteger(0, n, OBJPROP_COLOR, side > 0 ? clrDodgerBlue : clrOrangeRed);
  }

double TrueRange(const MqlRates &cur, const MqlRates &prev)
  {
   return MathMax(cur.high - cur.low, MathMax(MathAbs(cur.high - prev.close), MathAbs(cur.low - prev.close)));
  }

// a[] tăng dần theo thời gian; i = nến đỉnh/đáy, cần đủ n nến trước và n nến sau (đều đã đóng)
void ZoneFromPivot(const MqlRates &a[], int i, int n, datetime created)
  {
   double hi = a[i].high, lo = a[i].low;
   bool isHigh = true, isLow = true;
   for(int k = i - n; k < i; k++)
     {
      if(a[k].high >= hi) isHigh = false;
      if(a[k].low <= lo) isLow = false;
     }
   for(int k = i + 1; k <= i + n; k++)
     {
      if(a[k].high > hi) isHigh = false;
      if(a[k].low < lo) isLow = false;
     }
   double w = MathMax(InpZoneAtr * zoneAtr, InpZoneMin);
   if(isHigh)
      AddZone(hi - w, hi + w, -1, created);
   if(isLow)
      AddZone(lo - w, lo + w, 1, created);
  }

// Trùng vùng cũ cùng phía → gộp (tests+1, làm mới tuổi); không thì tạo vùng mới
void AddZone(double lo, double hi, int side, datetime created)
  {
   for(int i = 0; i < ArraySize(zones); i++)
      if(!zones[i].dead && zones[i].side == side && lo <= zones[i].hi && hi >= zones[i].lo)
        {
         zones[i].tests++;
         zones[i].expire = created + InpZoneLifeH * 3600;
         DrawZone(zones[i]);
         return;
        }
   int k = ArraySize(zones);
   ArrayResize(zones, k + 1);
   zones[k].lo = lo; zones[k].hi = hi; zones[k].side = side; zones[k].atr = zoneAtr; zones[k].tests = 1;
   zones[k].created = created; zones[k].expire = created + InpZoneLifeH * 3600;
   zones[k].last = 0; zones[k].episodes = 0; zones[k].inEp = false; zones[k].used = false; zones[k].voided = false; zones[k].dead = false;
   zones[k].cand = 0; zones[k].ext = 0;
   DrawZone(zones[k]);
  }

// Dựng lại ATR + vùng từ lịch sử khung lớn, rồi chạy lại các nến khung nhỏ đã đóng để có đúng trạng thái lần chạm (không vào lệnh)
bool WarmUp()
  {
   int n = InpPivotN, zsec = PeriodSeconds(InpZoneTf);
   MqlRates a[];
   ArraySetAsSeries(a, false);
   int got = CopyRates(_Symbol, InpZoneTf, 1, 600, a);
   if(got < 2 * n + 40)
      return false;
   ArrayResize(zones, 0);
   zoneAtr = a[0].high - a[0].low;
   datetime now = TimeCurrent();
   for(int k = 1; k < got; k++)
     {
      zoneAtr = (zoneAtr * 13.0 + TrueRange(a[k], a[k - 1])) / 14.0;
      if(k >= 2 * n && a[k].time + zsec + InpZoneLifeH * 3600 > now)
         ZoneFromPivot(a, k - n, n, a[k].time + zsec);
     }
   datetime first = now;
   for(int i = 0; i < ArraySize(zones); i++)
      first = MathMin(first, zones[i].created);
   datetime curSig = iTime(_Symbol, InpSignalTf, 0);
   if(ArraySize(zones) > 0 && first < curSig)
     {
      MqlRates b[];
      ArraySetAsSeries(b, false);
      int nb = CopyRates(_Symbol, InpSignalTf, first, curSig - 1, b);
      if(nb < 0)
         return false;
      for(int j = 0; j < nb; j++)
         if(b[j].time < curSig)
            ProcessSignalBar(b[j], false);
     }
   lastZoneBar = iTime(_Symbol, InpZoneTf, 0);
   lastSigBar = curSig;
   PrintFormat("[SNRSCALP] WARMUP zones=%d atr=%.2f", ArraySize(zones), zoneAtr);
   return lastZoneBar > 0 && lastSigBar > 0;
  }

void OnNewZoneBar()
  {
   int n = InpPivotN;
   MqlRates a[];
   ArraySetAsSeries(a, false);
   if(CopyRates(_Symbol, InpZoneTf, 1, 2 * n + 2, a) < 2 * n + 2)
      return;
   int last = 2 * n + 1;
   zoneAtr = (zoneAtr * 13.0 + TrueRange(a[last], a[last - 1])) / 14.0;
   ZoneFromPivot(a, last - n, n, iTime(_Symbol, InpZoneTf, 0));
   if(!MQLInfoInteger(MQL_TESTER))
      PrintFormat("[SNRSCALP] BAR zones=%d atr=%.2f positions=%d", ArraySize(zones), zoneAtr, MyPositions());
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

// Cập nhật trạng thái lần chạm của một vùng (away = giá đã rời xa, touch = giá đang trong vùng, extreme = giá xa nhất lúc này).
// Trả về true khi vùng đang trong một lần chạm còn được phép vào lệnh.
bool Episode(Zone &z, bool away, bool touch, double extreme)
  {
   if(away)
     {
      z.inEp = false;
      z.last = 1;
      return false;
     }
   if(touch)
     {
      if(z.last == 1)
        {
         z.episodes++;
         if(z.episodes > InpMaxTouch)
           {
            z.dead = true;
            return false;
           }
         z.inEp = true; z.used = false; z.voided = false; z.cand = 0; z.ext = extreme;
        }
      z.last = 2;
      if(z.inEp)
         z.ext = z.side > 0 ? MathMin(z.ext, extreme) : MathMax(z.ext, extreme);
     }
   return z.inEp && !z.used && !z.voided && z.tests >= InpMinTests;
  }

// Một nến khung nhỏ đã đóng: bỏ vùng hết tuổi/hỏng. Lần chạm xét theo nến ở chế độ 0 và khi dựng lại; chế độ 0 xét tín hiệu rút râu.
// live=false (dựng lại): tín hiệu cũ chỉ đánh dấu đã dùng, không vào lệnh trễ.
void ProcessSignalBar(const MqlRates &bar, bool live)
  {
   datetime t1 = bar.time, closeTime = t1 + PeriodSeconds(InpSignalTf);
   int w = 0;
   for(int i = 0; i < ArraySize(zones); i++)
     {
      if(!zones[i].dead && t1 < zones[i].expire)
         zones[w++] = zones[i];
      else
         if(drawOn)
            ObjectDelete(0, ZoneName(zones[i]));
     }
   ArrayResize(zones, w);
   bool byBar = !live || InpEntryMode == 0;
   MqlDateTime d;
   TimeToStruct(closeTime, d);
   bool hourOk = d.hour >= InpHourFrom && d.hour < InpHourTo;
   double rng = bar.high - bar.low;
   for(int i = 0; i < ArraySize(zones); i++)
     {
      if(t1 < zones[i].created)
         continue;
      int side = zones[i].side;
      double zlo = zones[i].lo, zhi = zones[i].hi;
      if(side > 0 ? bar.close < zlo : bar.close > zhi)
        {
         zones[i].dead = true;
         continue;
        }
      if(!byBar)
         continue;
      double arm = InpArmAtr * zones[i].atr;
      bool away = side > 0 ? bar.low > zhi + arm : bar.high < zlo - arm;
      bool touch = side > 0 ? bar.low <= zhi : bar.high >= zlo;
      if(!Episode(zones[i], away, touch, side > 0 ? bar.low : bar.high) || InpEntryMode != 0)
         continue;
      double wick = side > 0 ? MathMin(bar.open, bar.close) - bar.low : bar.high - MathMax(bar.open, bar.close);
      double cout = side > 0 ? bar.close - zhi : zlo - bar.close;
      double ratio = rng > 0 ? wick / rng : 0;
      if(!(ratio >= 0.3 && rng >= InpMinRange))
         continue;
      int order = zones[i].cand++;
      if(order >= 5)
         continue;
      if(ratio < InpWickMin || (InpCloseOut && cout <= 0) || !hourOk)
         continue;
      zones[i].used = true;
      if(!live || TimeCurrent() - closeTime > 120)
         continue;
      Context cx;
      if(ContextOk(side, bar.close, cx))
         Open(zones[i], 0, ratio, cx);
      else
         nFiltered++;
     }
  }

// Chế độ 1: mỗi tick cập nhật lần chạm theo giá Bid; bật lại đủ InpBounce từ điểm xa nhất (chưa xuyên quá sâu) thì vào lệnh
void ProcessTick(const MqlTick &q)
  {
   MqlDateTime d;
   TimeToStruct(q.time, d);
   bool hourOk = d.hour >= InpHourFrom && d.hour < InpHourTo;
   double p = q.bid;
   for(int i = 0; i < ArraySize(zones); i++)
     {
      if(zones[i].dead || q.time < zones[i].created)
         continue;
      int side = zones[i].side;
      double arm = InpArmAtr * zones[i].atr;
      bool away = side > 0 ? p > zones[i].hi + arm : p < zones[i].lo - arm;
      bool touch = side > 0 ? p <= zones[i].hi : p >= zones[i].lo;
      if(!Episode(zones[i], away, touch, p))
         continue;
      double pierce = InpPierceAtr * zones[i].atr;
      if(side > 0 ? zones[i].ext < zones[i].lo - pierce : zones[i].ext > zones[i].hi + pierce)
        {
         zones[i].voided = true;
         continue;
        }
      double rebound = side > 0 ? p - zones[i].ext : zones[i].ext - p;
      if(rebound < InpBounce || !hourOk)
         continue;
      zones[i].used = true;
      Context cx;
      if(ContextOk(side, p, cx))
         Open(zones[i], 1, rebound, cx);
      else
         nFiltered++;
     }
  }

// Lệnh thị trường; metric = tỉ lệ râu (chế độ 0) hoặc mức bật lại (chế độ 1). Mỗi cơ hội chỉ thử một lần.
bool Open(const Zone &z, int mode, double metric, const Context &cx)
  {
   MqlTick q;
   if(!SymbolInfoTick(_Symbol, q))
      return false;
   if(MyPositions() >= InpMaxPositions)
      return false;
   double spread = q.ask - q.bid;
   if(InpMaxSpread > 0 && spread > InpMaxSpread)
      return false;
   int side = z.side;
   double price = side > 0 ? q.ask : q.bid;
   double k = ExitScale();
   double dist = InpSl * k;
   if(InpSlMode == 1)
     {
      dist = side > 0 ? price - (z.lo - InpSlBuffer) : (z.hi + InpSlBuffer) - price;
      if(dist > InpSlMax * k)
        {
         PrintFormat("[SNRSCALP] SKIP side=%d sl=%.2f > max %.2f", side, dist, InpSlMax * k);
         return false;
        }
      dist = MathMax(dist, InpSlMin * k);
     }
   double sl = NormalizeDouble(price - side * dist, _Digits);
   double tp = InpTp > 0 ? NormalizeDouble(price + side * InpTp * k, _Digits) : 0;
   double lot = LotFor(dist);
   if(lot <= 0)
     {
      PrintFormat("[SNRSCALP] SKIP_LOT side=%d sl=%.2f balance=%.2f: không đủ lot tối thiểu", side, dist, AccountInfoDouble(ACCOUNT_BALANCE));
      return false;
     }
   bool ok = side > 0 ? trade.Buy(lot, _Symbol, 0, sl, tp, "SNRSCALP") : trade.Sell(lot, _Symbol, 0, sl, tp, "SNRSCALP");
   uint rc = trade.ResultRetcode();
   if(!ok || (rc != TRADE_RETCODE_DONE && rc != TRADE_RETCODE_PLACED))
     {
      PrintFormat("[SNRSCALP] OPEN_FAILED side=%d retcode=%u %s", side, rc, trade.ResultRetcodeDescription());
      return false;
     }
   nOpened++;
   double fill = trade.ResultPrice() > 0 ? trade.ResultPrice() : price;
   DrawEntry(side, TimeCurrent(), fill);
   basket.on = true; basket.side = side; basket.adds = 0; basket.lot = lot; basket.sl = sl; basket.tp = tp; basket.lastFill = fill;
   int kp = ArraySize(plans);
   ArrayResize(plans, kp + 1);
   plans[kp].order = trade.ResultOrder(); plans[kp].side = side; plans[kp].mode = mode; plans[kp].tests = z.tests; plans[kp].episode = z.episodes;
   plans[kp].lo = z.lo; plans[kp].hi = z.hi; plans[kp].sl = sl; plans[kp].tp = tp;
   Journal("opens.csv", "time,side,mode,fill,price,sl,tp,zone_lo,zone_hi,zone_tests,touch,metric,spread,zone_atr,ema_dist,approach,lot,order",
           StringFormat("%s,%s,%d,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%d,%d,%.2f,%.3f,%.2f,%.2f,%.2f,%.2f,%I64u", TimeToString(TimeCurrent(), TIME_DATE | TIME_SECONDS),
                        side > 0 ? "BUY" : "SELL", mode, fill, price, sl, tp, z.lo, z.hi, z.tests, z.episodes, metric, spread, z.atr,
                        cx.emaDist, cx.approach, lot, trade.ResultOrder()));
   return true;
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

void MarkTrailed(long id, double sl)
  {
   for(int j = 0; j < ArraySize(opens); j++)
      if(opens[j].id == id)
        {
         opens[j].trailed = true;
         opens[j].sl = sl;
        }
  }

// Sàn từ chối dời dừng/đóng lệnh (ví dụ đang đóng cửa): ghi một dòng rồi chờ 60 s mới thử lại, không lặp mỗi tick
void Backoff(string what, ulong t)
  {
   manageRetry = TimeCurrent() + 60;
   PrintFormat("[SNRSCALP] %s_FAILED ticket=%I64u retcode=%u %s (chờ 60 s)", what, t, trade.ResultRetcode(), trade.ResultRetcodeDescription());
  }

// Bám dừng + đóng lệnh quá giờ
void Manage()
  {
   MqlTick q;
   if(TimeCurrent() < manageRetry || !SymbolInfoTick(_Symbol, q))
      return;
   if(basket.on && MyPositions() == 0)
      basket.on = false;
   DcaAdd(q);
   double k = ExitScale(), start = InpTrailStart * k, dist = InpTrailDist * k, step = InpTrailStep * k;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      ulong t = PositionGetTicket(i);
      if(t == 0 || PositionGetString(POSITION_SYMBOL) != _Symbol || PositionGetInteger(POSITION_MAGIC) != InpMagic)
         continue;
      if(TimeCurrent() - (datetime)PositionGetInteger(POSITION_TIME) >= InpMaxHoldMin * 60)
        {
         if(!trade.PositionClose(t))
            Backoff("CLOSE", t);
         continue;
        }
      if(InpTrailStart <= 0)
         continue;
      double open = PositionGetDouble(POSITION_PRICE_OPEN), sl = PositionGetDouble(POSITION_SL), tp = PositionGetDouble(POSITION_TP);
      double newSl;
      if(PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY)
        {
         if(q.bid - open < start)
            continue;
         newSl = NormalizeDouble(q.bid - dist, _Digits);
         if(sl != 0 && newSl < sl + step)
            continue;
        }
      else
        {
         if(open - q.ask < start)
            continue;
         newSl = NormalizeDouble(q.ask + dist, _Digits);
         if(sl != 0 && newSl > sl - step)
            continue;
        }
      if(trade.PositionModify(t, newSl, tp))
         MarkTrailed(PositionGetInteger(POSITION_IDENTIFIER), newSl);
      else
         Backoff("TRAIL", t);
     }
  }

// Khớp vào: nhớ vị thế theo kế hoạch đã gửi; đóng hết: ghi trades.csv và cộng tổng mua/bán riêng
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
         return;   // không phải lệnh bot vừa gửi (ví dụ vị thế có từ trước khi bật lại): không ghi
      int k = ArraySize(opens);
      ArrayResize(opens, k + 1);
      opens[k].id = id; opens[k].time = (datetime)HistoryDealGetInteger(deal, DEAL_TIME);
      opens[k].side = plans[p].side; opens[k].mode = plans[p].mode; opens[k].tests = plans[p].tests; opens[k].episode = plans[p].episode;
      opens[k].entry = price; opens[k].sl0 = plans[p].sl; opens[k].sl = plans[p].sl; opens[k].tp = plans[p].tp;
      opens[k].lo = plans[p].lo; opens[k].hi = plans[p].hi;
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
         return;   // còn khối lượng mở: chờ lần đóng cuối
   long reason = HistoryDealGetInteger(deal, DEAL_REASON);
   string why = reason == DEAL_REASON_SL ? (opens[k].trailed ? "TRAIL" : "SL") : reason == DEAL_REASON_TP ? "TP" :
                reason == DEAL_REASON_EXPERT ? "TIME" : "OTHER";
   double net = opens[k].profit + opens[k].swap + opens[k].comm;
   int s = opens[k].side > 0 ? 0 : 1;
   nTrades[s]++;
   usd[s] += net;
   if(net > 0)
      nWins[s]++;
   datetime now = (datetime)HistoryDealGetInteger(deal, DEAL_TIME);
   Journal("trades.csv", "open_time,close_time,side,mode,entry,exit,sl0,sl,tp,reason,profit,swap,commission,net,hold_s,zone_lo,zone_hi,zone_tests,touch,balance,volume",
           StringFormat("%s,%s,%s,%d,%.3f,%.3f,%.3f,%.3f,%.3f,%s,%.2f,%.2f,%.2f,%.2f,%I64d,%.3f,%.3f,%d,%d,%.2f,%.2f",
                        TimeToString(opens[k].time, TIME_DATE | TIME_SECONDS), TimeToString(now, TIME_DATE | TIME_SECONDS),
                        opens[k].side > 0 ? "BUY" : "SELL", opens[k].mode, opens[k].entry, price, opens[k].sl0, opens[k].sl, opens[k].tp, why,
                        opens[k].profit, opens[k].swap, opens[k].comm, net, (long)(now - opens[k].time), opens[k].lo, opens[k].hi, opens[k].tests,
                        opens[k].episode, AccountInfoDouble(ACCOUNT_BALANCE), HistoryDealGetDouble(deal, DEAL_VOLUME)));
   int n = ArraySize(opens);
   for(int j = k; j < n - 1; j++)
      opens[j] = opens[j + 1];
   ArrayResize(opens, n - 1);
  }

void OnTick()
  {
   Manage();
   if(!ready)
     {
      ready = WarmUp();
      return;
     }
   datetime zb = iTime(_Symbol, InpZoneTf, 0);
   if(zb != lastZoneBar)
     {
      lastZoneBar = zb;
      OnNewZoneBar();
     }
   datetime sb = iTime(_Symbol, InpSignalTf, 0);
   if(sb != lastSigBar)
     {
      lastSigBar = sb;
      MqlRates b[];
      ArraySetAsSeries(b, true);
      if(CopyRates(_Symbol, InpSignalTf, 1, 1, b) == 1)
         ProcessSignalBar(b[0], true);
     }
   if(InpEntryMode == 1)
     {
      MqlTick q;
      if(SymbolInfoTick(_Symbol, q))
         ProcessTick(q);
     }
  }
