// ZoneWick: vào lệnh khi giá RÚT RÂU ở đỉnh/đáy cũ khung lớn (cách trade chủ bot mô tả 12/10/2026, nghiên cứu trên tick thật).
// 1) Vùng: mỗi đỉnh/đáy (pivot n nến mỗi bên) của khung lớn ĐÃ ĐÓNG. Vùng đỉnh = [thân trên, đầu râu], vùng đáy = [đầu râu, thân dưới],
//    dày tối đa InpZoneCapAtr×ATR (ít nhất 0,2 giá). Sống InpZoneLifeH giờ. Nến khung nhỏ đóng xuyên qua mép xa = vùng hỏng, bỏ.
// 2) Lần chạm: giá phải rời vùng ≥ InpArmAtr×ATR rồi quay lại chạm mới tính 1 lần chạm; chỉ dùng lần chạm 1..InpMaxTouch (tối đa 2).
// 3) Tín hiệu: nến khung nhỏ ĐÃ ĐÓNG chạm vùng, râu phía vùng ≥ InpWickMin cả nến, đóng cửa ra ngoài vùng (InpCloseOut),
//    trong giờ sàn [InpHourFrom, InpHourTo). Mỗi lần chạm vào tối đa 1 lệnh (chỉ xét 5 nến râu đầu tiên của lần chạm).
// 4) Lệnh thị trường ngay tick đầu sau khi nến đóng. Chốt lời/dừng lỗ cố định (giá) hoặc theo ATR khung lớn; lãi đủ InpBe thì kéo
//    dừng lỗ về giá vào; quá InpMaxHoldMin phút thì đóng. Chỉ chạy demo / máy thử.
// 1.01: khởi động (hoặc khởi động lại MT5) thì dựng lại vùng + trạng thái lần chạm từ lịch sử nến (tín hiệu cũ coi như đã dùng,
//       không vào lệnh trễ); ghi sổ lệnh vào Common\Files\<InpFolder>\opens.csv.
#property strict
#property version     "1.01"
#property description "ZoneWick 1.01: rút râu ở đỉnh/đáy cũ khung lớn, chốt lời/dừng lỗ ngắn, kéo hòa vốn. Chỉ demo/máy thử."
#include <Trade/Trade.mqh>

input ENUM_TIMEFRAMES InpZoneTf = PERIOD_H1;    // Khung đỉnh/đáy cũ
input int      InpPivotN = 3;                    // Đỉnh/đáy: số nến mỗi bên
input double   InpZoneCapAtr = 0.3;              // Độ dày vùng tối đa (× ATR khung lớn)
input int      InpZoneLifeH = 72;                // Tuổi vùng (giờ)
input double   InpArmAtr = 0.5;                  // Giá phải rời vùng bao xa (× ATR khung lớn) mới tính lần chạm mới
input int      InpMaxTouch = 2;                  // Chỉ vào lệnh ở lần chạm 1..N (tối đa 2)
input ENUM_TIMEFRAMES InpSignalTf = PERIOD_M5;  // Khung nến rút râu
input double   InpWickMin = 0.4;                 // Râu tối thiểu (tỉ lệ cả nến)
input double   InpMinRange = 0.5;                // Nến tối thiểu (giá)
input bool     InpCloseOut = true;               // Nến phải đóng cửa ra ngoài vùng
input int      InpHourFrom = 7;                  // Giờ sàn bắt đầu được vào lệnh
input int      InpHourTo = 17;                   // Giờ sàn hết được vào lệnh
input int      InpExitMode = 0;                  // 0 = chốt lời/dừng lỗ/hòa vốn tính bằng giá; 1 = × ATR khung lớn
input double   InpTp = 10.0;                     // Chốt lời
input double   InpSl = 10.0;                     // Dừng lỗ
input double   InpBe = 5.0;                      // Lãi bấy nhiêu thì kéo dừng lỗ về giá vào (<=0: không kéo)
input int      InpMaxHoldMin = 240;              // Giữ lệnh tối đa (phút)
input int      InpMaxPositions = 5;              // Số lệnh mở cùng lúc tối đa
input double   InpLot = 0.01;                    // Lot cố định
input long     InpMagic = 20261014;              // Mã nhận diện lệnh
input string   InpFolder = "ZoneWick\\demo\\ZONEWICK-1"; // Thư mục sổ lệnh (Common\Files)
input bool     InpJournal = true;                // Ghi sổ lệnh vào

struct Zone
  {
   double            lo, hi, atr;
   int               side;          // +1 vùng đỡ (mua), -1 vùng cản (bán)
   datetime          created, expire;
   int               last;          // trạng thái gần nhất: 0 chưa có, 1 đã rời vùng, 2 đang chạm
   int               episodes;      // số lần chạm đã bắt đầu
   bool              inEp, used, dead;
   int               cand;          // số nến râu (≥30%) đã gặp trong lần chạm hiện tại
  };

CTrade   trade;
Zone     zones[];
double   zoneAtr = 0;
bool     ready = false;
datetime lastZoneBar = 0, lastSigBar = 0;
int      nOpened = 0;

int OnInit()
  {
   if(!MQLInfoInteger(MQL_TESTER) && AccountInfoInteger(ACCOUNT_TRADE_MODE) != ACCOUNT_TRADE_MODE_DEMO)
     {
      Print("[ZONEWICK] REFUSED: không phải tài khoản demo — bot không chạy");
      return INIT_FAILED;
     }
   if(InpPivotN < 1 || InpMaxTouch < 1 || InpMaxTouch > 2 || InpTp <= 0 || InpSl <= 0 || InpHourFrom < 0 || InpHourTo > 24 ||
      InpExitMode < 0 || InpExitMode > 1 || PeriodSeconds(InpSignalTf) >= PeriodSeconds(InpZoneTf))
      return INIT_PARAMETERS_INCORRECT;
   trade.SetExpertMagicNumber((ulong)InpMagic);
   trade.SetDeviationInPoints(100);
   trade.SetTypeFillingBySymbol(_Symbol);
   PrintFormat("[ZONEWICK] START 1.01 %s zone=%s n=%d cap=%.2f life=%dh arm=%.2f touch<=%d sig=%s wick>=%.2f out=%d hours=%d-%d exit=%d tp=%.2f sl=%.2f be=%.2f lot=%.2f",
               _Symbol, EnumToString(InpZoneTf), InpPivotN, InpZoneCapAtr, InpZoneLifeH, InpArmAtr, InpMaxTouch, EnumToString(InpSignalTf),
               InpWickMin, (int)InpCloseOut, InpHourFrom, InpHourTo, InpExitMode, InpTp, InpSl, InpBe, InpLot);
   return INIT_SUCCEEDED;
  }

void OnDeinit(const int reason)
  {
   PrintFormat("[ZONEWICK] SUMMARY opened=%d zones_left=%d", nOpened, ArraySize(zones));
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
   double cap = InpZoneCapAtr * zoneAtr;
   if(isHigh)
     {
      double top = hi, bot = MathMax(a[i].open, a[i].close);
      bot = MathMin(MathMax(bot, top - cap), top - 0.2);
      AddZone(bot, top, -1, created);
     }
   if(isLow)
     {
      double bot = lo, top = MathMin(a[i].open, a[i].close);
      top = MathMax(MathMin(top, bot + cap), bot + 0.2);
      AddZone(bot, top, 1, created);
     }
  }

void AddZone(double lo, double hi, int side, datetime created)
  {
   int k = ArraySize(zones);
   ArrayResize(zones, k + 1);
   zones[k].lo = lo; zones[k].hi = hi; zones[k].side = side; zones[k].atr = zoneAtr;
   zones[k].created = created; zones[k].expire = created + InpZoneLifeH * 3600;
   zones[k].last = 0; zones[k].episodes = 0; zones[k].inEp = false; zones[k].used = false; zones[k].dead = false; zones[k].cand = 0;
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
   PrintFormat("[ZONEWICK] WARMUP zones=%d atr=%.2f", ArraySize(zones), zoneAtr);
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
      PrintFormat("[ZONEWICK] HOUR zones=%d atr=%.2f positions=%d", ArraySize(zones), zoneAtr, MyPositions());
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

// Một nến khung nhỏ đã đóng: cập nhật mọi vùng; live=true thì được vào lệnh, false (dựng lại) thì tín hiệu chỉ đánh dấu đã dùng
void ProcessSignalBar(const MqlRates &bar, bool live)
  {
   datetime t1 = bar.time;
   datetime closeTime = t1 + PeriodSeconds(InpSignalTf);
   MqlDateTime d;
   TimeToStruct(closeTime, d);
   bool hourOk = d.hour >= InpHourFrom && d.hour < InpHourTo;
   bool fresh = TimeCurrent() - closeTime <= 120;
   double rng = bar.high - bar.low;
   int w = 0;
   for(int i = 0; i < ArraySize(zones); i++)
      if(!zones[i].dead && t1 < zones[i].expire)
         zones[w++] = zones[i];
   ArrayResize(zones, w);
   for(int i = 0; i < ArraySize(zones); i++)
     {
      if(t1 < zones[i].created)
         continue;
      double zlo = zones[i].lo, zhi = zones[i].hi, arm = InpArmAtr * zones[i].atr;
      bool away, touch, broken, ok;
      double wick, cout;
      if(zones[i].side > 0)
        {
         away = bar.low > zhi + arm; touch = bar.low <= zhi; broken = bar.close < zlo;
         wick = MathMin(bar.open, bar.close) - bar.low; ok = bar.low <= zhi && bar.close > zlo; cout = bar.close - zhi;
        }
      else
        {
         away = bar.high < zlo - arm; touch = bar.high >= zlo; broken = bar.close > zhi;
         wick = bar.high - MathMax(bar.open, bar.close); ok = bar.high >= zlo && bar.close < zhi; cout = zlo - bar.close;
        }
      if(broken)
        {
         zones[i].dead = true;
         continue;
        }
      int v = away ? 1 : (touch ? 2 : 0);
      if(v == 1)
        {
         zones[i].inEp = false;
         zones[i].last = 1;
        }
      else
         if(v == 2)
           {
            if(zones[i].last == 1)
              {
               zones[i].episodes++;
               if(zones[i].episodes > 2)
                 {
                  zones[i].dead = true;
                  continue;
                 }
               zones[i].inEp = true; zones[i].used = false; zones[i].cand = 0;
              }
            zones[i].last = 2;
           }
      if(!zones[i].inEp || zones[i].used || zones[i].episodes > InpMaxTouch)
         continue;
      double ratio = rng > 0 ? wick / rng : 0;
      if(!(ok && ratio >= 0.3 && rng >= InpMinRange))
         continue;
      int order = zones[i].cand++;
      if(order >= 5)
         continue;
      if(ratio < InpWickMin || (InpCloseOut && cout <= 0) || !hourOk)
         continue;
      if(!live)
        {
         zones[i].used = true;
         continue;
        }
      if(!fresh || MyPositions() >= InpMaxPositions)
         continue;
      if(Open(zones[i], ratio))
         zones[i].used = true;
     }
  }

bool Open(const Zone &z, double ratio)
  {
   MqlTick q;
   if(!SymbolInfoTick(_Symbol, q))
      return false;
   int side = z.side;
   double k = InpExitMode == 1 ? z.atr : 1.0;
   double price = side > 0 ? q.ask : q.bid;
   double sl = NormalizeDouble(price - side * InpSl * k, _Digits), tp = NormalizeDouble(price + side * InpTp * k, _Digits);
   bool ok = side > 0 ? trade.Buy(InpLot, _Symbol, 0, sl, tp, "ZONEWICK") : trade.Sell(InpLot, _Symbol, 0, sl, tp, "ZONEWICK");
   uint rc = trade.ResultRetcode();
   if(ok && (rc == TRADE_RETCODE_DONE || rc == TRADE_RETCODE_PLACED))
     {
      nOpened++;
      Journal(StringFormat("%s,%s,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%s,%d,%.2f,%.3f,%.2f,%I64u",
                           TimeToString(TimeCurrent(), TIME_DATE | TIME_SECONDS), side > 0 ? "BUY" : "SELL", trade.ResultPrice(),
                           price, sl, tp, z.lo, z.hi, TimeToString(z.created, TIME_DATE | TIME_MINUTES), z.episodes, ratio,
                           q.ask - q.bid, z.atr, trade.ResultOrder()));
      return true;
     }
   PrintFormat("[ZONEWICK] OPEN_FAILED side=%d retcode=%u %s", side, rc, trade.ResultRetcodeDescription());
   return false;
  }

void Journal(string line)
  {
   if(!InpJournal)
      return;
   string path = InpFolder + "\\opens.csv";
   bool fresh = !FileIsExist(path, FILE_COMMON);
   int h = FileOpen(path, FILE_READ | FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON);
   if(h == INVALID_HANDLE)
      return;
   FileSeek(h, 0, SEEK_END);
   if(fresh)
      FileWriteString(h, "time,side,fill,price,sl,tp,zone_lo,zone_hi,zone_created,touch,wick_ratio,spread,zone_atr,order\r\n");
   FileWriteString(h, line + "\r\n");
   FileClose(h);
  }

// kéo hòa vốn + đóng lệnh quá giờ
void Manage()
  {
   MqlTick q;
   if(!SymbolInfoTick(_Symbol, q))
      return;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      ulong t = PositionGetTicket(i);
      if(t == 0 || PositionGetString(POSITION_SYMBOL) != _Symbol || PositionGetInteger(POSITION_MAGIC) != InpMagic)
         continue;
      double open = PositionGetDouble(POSITION_PRICE_OPEN), sl = PositionGetDouble(POSITION_SL), tp = PositionGetDouble(POSITION_TP);
      long type = PositionGetInteger(POSITION_TYPE);
      if(TimeCurrent() - (datetime)PositionGetInteger(POSITION_TIME) >= InpMaxHoldMin * 60)
        {
         trade.PositionClose(t);
         continue;
        }
      if(InpBe <= 0)
         continue;
      double be = InpBe;
      if(InpExitMode == 1)
         be = InpBe * MathAbs(tp - open) / InpTp;   // tp cách giá vào = InpTp × ATR lúc vào lệnh
      if(type == POSITION_TYPE_BUY && q.bid - open >= be && sl < open)
         trade.PositionModify(t, NormalizeDouble(open, _Digits), tp);
      if(type == POSITION_TYPE_SELL && open - q.ask >= be && (sl > open || sl == 0))
         trade.PositionModify(t, NormalizeDouble(open, _Digits), tp);
     }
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
  }
