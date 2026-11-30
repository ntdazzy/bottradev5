// SmcBot: bot vào lệnh theo cấu trúc giá kiểu SNR/SMC/ICT học từ kênh TikTok Trading Miền Trung và qdungtrade
// (yêu cầu chủ bot 11/10/2026). Khung tf: đọc đỉnh/đáy, chờ giá phá cấu trúc (CHoCH/BOS) bằng giá đóng, đặt lệnh chờ
// giới hạn tại mức của chân sóng phá (giá mở cửa nến OB/SNR, FVG hoặc OTE), dừng lỗ ngoài gốc chân sóng, chốt lời theo R
// hoặc ở đỉnh/đáy cũ. Tùy chọn lọc theo xu hướng khung lớn, giờ giao dịch, quét thanh khoản. Chỉ chạy demo hoặc máy thử.
#property strict
#property version     "1.00"
#property description "SmcBot 1.00: phá cấu trúc (CHoCH/BOS) rồi chờ giá hồi về mức OB/FVG/OTE để vào lệnh, dừng lỗ ngoài gốc chân sóng. Chỉ demo."
#include <BotVang/SmcBot/Structure.mqh>
#include <BotVang/SmcBot/Trader.mqh>
#include <BotVang/SmcBot/KeyLevels.mqh>
#include <BotVang/SmcBot/Ict.mqh>
#include <BotVang/SmcBot/News.mqh>

input ENUM_TIMEFRAMES InpTf = PERIOD_M15;                  // Khung đọc cấu trúc và tìm kèo
input ENUM_TIMEFRAMES InpHtf = PERIOD_H1;                  // Khung lọc xu hướng (Current = tắt lọc)
input int      InpPivot = 3;                               // Đỉnh/đáy: cao/thấp hơn bấy nhiêu nến mỗi bên (khung tf)
input int      InpHtfPivot = 3;                            // Như trên cho khung lọc xu hướng
input SbEvent  InpEvent = SB_EVENT_CHOCH;                  // Lần phá dùng để vào lệnh
input SbLevel  InpLevel = SB_LEVEL_OB;                     // Mức vào lệnh trong chân sóng phá
input double   InpOte = 0.705;                             // Mức hồi OTE (khi chọn OTE)
input bool     InpFresh = false;                           // Mức phải chưa bị giá quay lại chạm từ lúc hình thành tới nến phá
input bool     InpNeedSweep = false;                       // Chân sóng phải quét đáy/đỉnh cũ (thanh khoản) rồi mới phá
input bool     InpSessionSweep = false;                    // Kiểu ICT: chân sóng phải quét đáy/đỉnh phiên Á hoặc của ngày hôm trước rồi mới phá
input int      InpAsiaFrom = 0;                            // Phiên Á từ giờ này (giờ sàn)
input int      InpAsiaTo = 7;                              // tới trước giờ này (giờ sàn); quét phiên Á chỉ tính sau giờ này
input double   InpSlBufferAtr = 0.10;                      // Dừng lỗ cách gốc chân sóng thêm bấy nhiêu ATR(14) khung tf
input bool     InpIct = false;                             // Mô hình ICT của qdungtrade: quét thanh khoản → MSS → vào lệnh → chốt ở thanh khoản đối diện
input int      InpIctEntry = 1;                            // ICT: 0 = vào ngay lúc nến MSS đóng, 1 = lệnh chờ ở mép FVG, 2 = lệnh chờ ở giữa FVG
input int      InpIctSlMode = 0;                           // ICT: 0 = dừng lỗ ngoài cực trị cú quét, 1 = dưới thân nến giữa của FVG
input double   InpIctSlBuffer = 0.5;                       // ICT: dừng lỗ cách thêm bấy nhiêu giá
input double   InpEqTol = 0.5;                             // ICT: hai đỉnh/đáy cách nhau không quá bấy nhiêu giá thì là đỉnh/đáy bằng nhau
input int      InpSwingN = 3;                              // ICT: đỉnh/đáy sóng cũ = pivot bấy nhiêu nến mỗi bên
input double   InpSweepMin = 0.1;                          // ICT: râu phải xuyên qua vùng ít nhất bấy nhiêu giá mới tính là quét
input double   InpDispAtr = 0.8;                           // ICT: thân nến MSS ≥ bấy nhiêu ATR(14)
input int      InpMssWithin = 12;                          // ICT: MSS phải xảy ra trong bấy nhiêu nến sau cú quét
input double   InpMinRr = 2.0;                             // ICT: lời tới vùng thanh khoản đối diện phải ≥ bấy nhiêu lần rủi ro
input bool     InpIctReverse = true;                       // ICT: tín hiệu ngược chiều thì đóng vị thế đang giữ (cấu trúc đã chuyển)
input int      InpLimitBars = 36;                          // ICT: lệnh chờ FVG sống tối đa bấy nhiêu nến
input int      InpKz1From = 7;                             // ICT: khung giờ 1 từ (giờ sàn; London)
input int      InpKz1To = 10;                              // ICT: khung giờ 1 tới trước
input int      InpKz2From = 12;                            // ICT: khung giờ 2 từ (giờ sàn; New York 8–11 giờ Mỹ)
input int      InpKz2To = 15;                              // ICT: khung giờ 2 tới trước
input string   InpNewsFile = "SmcBot\\news.csv";           // Lịch tin mạnh trong Common\Files (rỗng = không lọc tin)
input int      InpNewsBefore = 15;                         // Không vào lệnh từ bấy nhiêu phút trước tin
input int      InpNewsAfter = 15;                          // tới bấy nhiêu phút sau tin
input double   InpBeR = 1.0;                               // Lời bấy nhiêu R thì dời dừng lỗ về điểm vào (0 = tắt)
input double   InpPartialPct = 50;                         // Lúc đó chốt bấy nhiêu % khối lượng (0 = không chốt)
input bool     InpPartialCounterOnly = true;               // Chỉ chốt một phần khi lệnh ngược xu hướng khung lọc
input double   InpKeySl = 6.0;                             // Chế độ mức SNR (Level = KEY): dừng lỗ cách mức bấy nhiêu giá (video: 5–7)
input double   InpKeyDominance = 1.5;                      // Mức SNR: thân nến thứ hai lớn hơn thân nến thứ nhất bấy nhiêu lần
input int      InpKeyMaxTouches = 1;                       // Mức SNR: dùng tối đa bấy nhiêu lần giá quay về (video: 1–2)
input int      InpKeyMaxAge = 200;                         // Mức SNR: sống tối đa bấy nhiêu nến khung tf
input double   InpKeyMaxDist = 20.0;                       // Mức SNR: chỉ đặt lệnh chờ ở mức cách giá không quá bấy nhiêu
input double   InpMinRisk = 1.50;                          // Khoảng dừng lỗ nhỏ nhất (giá); nhỏ hơn thì bỏ kèo
input double   InpMaxRisk = 25.0;                          // Khoảng dừng lỗ lớn nhất (giá); lớn hơn thì bỏ kèo
input SbTarget InpTarget = SB_TP_R;                        // Cách chốt lời
input double   InpTpR = 2.0;                               // Chốt lời bấy nhiêu R (khi chốt theo R)
input double   InpMinTpR = 1.0;                            // Chốt ở đỉnh/đáy cũ: phải xa ít nhất bấy nhiêu R
input int      InpExpiryBars = 12;                         // Lệnh chờ sống tối đa bấy nhiêu nến khung tf
input int      InpHourFrom = 0;                            // Chỉ đặt kèo từ giờ này (giờ sàn)
input int      InpHourTo = 0;                              // Tới trước giờ này (giờ sàn); bằng nhau = cả ngày
input int      InpMaxTradesDay = 0;                        // Tối đa lệnh khớp mỗi ngày (0 = không giới hạn)
input double   InpMaxSpread = 0.0;                         // Chênh lệch lớn hơn thì không đặt lệnh (0 = tắt)
input double   InpLot = 0.01;                              // Lot cố định
input double   InpRiskPct = 0.0;                           // > 0: lot theo % vốn mỗi lệnh (làm tròn xuống), thay lot cố định
input int      InpWarmBars = 2000;                         // Số nến lịch sử nạp lúc bật để dựng cấu trúc
input long     InpMagic = 20261012;                        // Mã nhận diện lệnh của bot (Magic)
input string   InpFolder = "SmcBot\\demo\\SMCBOT-1";       // Thư mục nhật ký trong Common\Files
input bool     InpJournal = true;                          // Ghi nhật ký setups.csv / trades.csv

CSbSeries    ltf, htf;
CSbStructure ltfSt, htfSt;
CSbTrader    trader;
CSbKeyLevels keys;
CSbIct       ict;
CSbNews      news;
SbIctSignal  pendSig;           // tín hiệu MSS chờ nến sau để xác định FVG
bool         pendOn = false;
bool         keyMode = false;
CSbJournal   journal;
bool         useHtf = false;
bool         warmed = false;
ulong        lastFlushMs = 0;

int OnInit()
  {
   bool tester = (bool)MQLInfoInteger(MQL_TESTER);
   if(!tester && AccountInfoInteger(ACCOUNT_TRADE_MODE) != ACCOUNT_TRADE_MODE_DEMO)
     {
      Print("[SMCBOT] REFUSED: không phải tài khoản demo — bot không chạy");
      return INIT_FAILED;
     }
   double minLot = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN), lotStep = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   useHtf = InpHtf != PERIOD_CURRENT;
   keyMode = InpLevel == SB_LEVEL_KEY;
   if(InpLot < minLot || lotStep <= 0 || MathAbs(InpLot / lotStep - MathRound(InpLot / lotStep)) > 1e-6 || InpPivot < 1 || InpHtfPivot < 1 ||
      InpOte <= 0 || InpOte >= 1 || InpSlBufferAtr < 0 || InpMinRisk <= 0 || InpMaxRisk <= InpMinRisk || InpTpR <= 0 || InpMinTpR < 0 ||
      InpExpiryBars < 1 || InpHourFrom < 0 || InpHourFrom > 23 || InpHourTo < 0 || InpHourTo > 23 || InpMaxTradesDay < 0 || InpMaxSpread < 0 ||
      InpRiskPct < 0 || InpRiskPct > 10 || InpWarmBars < 100 || (useHtf && PeriodSeconds(InpHtf) <= PeriodSeconds(InpTf)) ||
      InpKeySl <= 0 || InpKeyDominance < 1 || InpKeyMaxTouches < 1 || InpKeyMaxAge < 1 || InpKeyMaxDist <= 0 ||
      InpAsiaFrom < 0 || InpAsiaFrom > 23 || InpAsiaTo < 1 || InpAsiaTo > 24 || InpAsiaFrom >= InpAsiaTo ||
      InpIctEntry < 0 || InpIctEntry > 2 || InpIctSlMode < 0 || InpIctSlMode > 1 || InpIctSlBuffer < 0 || InpEqTol <= 0 || InpSwingN < 1 || InpSweepMin < 0 ||
      InpDispAtr < 0 || InpMssWithin < 1 || InpMinRr <= 0 || InpLimitBars < 1 || InpBeR < 0 || InpPartialPct < 0 || InpPartialPct >= 100)
     {
      Print("[SMCBOT] INPUT_INVALID — kiểm tra lại tham số (khung lọc phải lớn hơn khung tf)");
      return INIT_PARAMETERS_INCORRECT;
     }
   if(InpJournal && !journal.Open(InpFolder))
     {
      Print("[SMCBOT] JOURNAL_OPEN_FAILED folder=", InpFolder, " error=", GetLastError());
      return INIT_FAILED;
     }
   SbConfig cfg;
   cfg.symbol = _Symbol;
   cfg.tf = InpTf;
   cfg.htf = InpHtf;
   cfg.pivot = InpPivot;
   cfg.htf_pivot = InpHtfPivot;
   cfg.event = InpEvent;
   cfg.level = InpLevel;
   cfg.ote = InpOte;
   cfg.fresh = InpFresh;
   cfg.need_sweep = InpNeedSweep;
   cfg.sl_buffer_atr = InpSlBufferAtr;
   cfg.min_risk = InpMinRisk;
   cfg.max_risk = InpMaxRisk;
   cfg.target = InpTarget;
   cfg.tp_r = InpTpR;
   cfg.min_tp_r = InpMinTpR;
   cfg.expiry_bars = InpExpiryBars;
   cfg.hour_from = InpHourFrom;
   cfg.hour_to = InpHourTo;
   cfg.max_trades_day = InpMaxTradesDay;
   cfg.max_spread = InpMaxSpread;
   cfg.lot = InpLot;
   cfg.risk_pct = InpRiskPct;
   cfg.be_r = InpBeR;
   cfg.partial_pct = InpPartialPct;
   cfg.partial_counter_only = InpPartialCounterOnly;
   cfg.magic = InpMagic;
   CSbJournal *log = NULL;
   if(InpJournal)
      log = GetPointer(journal);
   if(!trader.Start(cfg, log))
     {
      Print("[SMCBOT] START_FAILED ", trader.status);
      journal.Close();
      return INIT_FAILED;
     }
   ltf.Init(_Symbol, InpTf);
   htf.Init(_Symbol, useHtf ? InpHtf : InpTf);
   ltfSt.Init(InpPivot);
   keys.Init(InpKeyDominance, InpKeyMaxAge, InpKeyMaxTouches);
   ict.Init(InpAsiaFrom, InpAsiaTo, InpEqTol, InpSweepMin, InpDispAtr, InpMssWithin, InpSwingN);
   if(InpNewsFile != "")
     {
      int got = news.Load(InpNewsFile);
      PrintFormat("[SMCBOT] NEWS %s: %d tin", InpNewsFile, got);
      if(got < 0)
         Print("[SMCBOT] NEWS_FILE_MISSING — không lọc được tin");
     }
   htfSt.Init(InpHtfPivot);
   PrintFormat("[SMCBOT] START v%s %s tf=%s htf=%s pivot=%d event=%d level=%d sweep=%d tp=%d/%.2fR expiry=%d hours=%d-%d lot=%.2f risk=%.2f%% tester=%d",
               SB_VERSION, _Symbol, EnumToString(InpTf), useHtf ? EnumToString(InpHtf) : "off", InpPivot, (int)InpEvent, (int)InpLevel, (int)InpNeedSweep,
               (int)InpTarget, InpTpR, InpExpiryBars, InpHourFrom, InpHourTo, InpLot, InpRiskPct, (int)tester);
   EventSetTimer(1);
   return INIT_SUCCEEDED;
  }

// Nạp nến đã đóng mới của khung lọc trước (để xu hướng khung lớn chỉ dùng nến đã đóng), rồi khung tf; mỗi lần phá ở khung tf
// đưa sang bộ đặt lệnh. Lượt nạp đầu (nến lịch sử) chỉ dựng cấu trúc.
void Feed()
  {
   if(useHtf)
     {
      int before = htf.n, added = htf.Sync(InpWarmBars);
      for(int i = before; added > 0 && i < htf.n; i++)
        {
         SbBreak e;
         htfSt.OnBar(htf, i, e);
        }
     }
   int before = ltf.n, added = ltf.Sync(InpWarmBars);
   if(added <= 0)
      return;
   for(int i = before; i < ltf.n; i++)
     {
      SbBreak e;
      ltfSt.OnBar(ltf, i, e);
      if(InpIct)
        {
         SbIctSignal sig;
         ict.OnBar(ltf, i, sig);
         if(warmed && i == ltf.n - 1)
            IctBar(i, sig);
        }
      else
         if(keyMode)
            keys.OnBar(ltf, i);
         else
         if(e.valid && ltf.Ready())
           {
            if(InpSessionSweep && !e.initial)
               e.swept = SessionSwept(e);
            trader.OnBreak(ltf, e, useHtf ? htfSt.trend : 0, warmed && i == ltf.n - 1);
           }
     }
   if(keyMode && warmed)
      ArmKeyLevel();
   warmed = true;
  }

// Kiểu ICT: gốc chân sóng (đáy khi phá lên) có xuyên qua đáy phiên Á của ngày (phiên đã kết thúc) hoặc đáy ngày hôm trước
// không. Chỉ dùng nến đã đóng tới nến phá.
bool SessionSwept(const SbBreak &e)
  {
   datetime t = ltf.b[e.i].t, day = t - t % 86400, asiaEnd = day + InpAsiaTo * 3600, asiaStart = day + InpAsiaFrom * 3600;
   double asiaHi = 0, asiaLo = 0, pdHi = 0, pdLo = 0;
   for(int j = e.i; j >= 0 && ltf.b[j].t >= day - 86400; j--)
     {
      datetime bt = ltf.b[j].t;
      if(bt >= asiaStart && bt < asiaEnd && t >= asiaEnd)
        {
         asiaHi = asiaHi == 0 ? ltf.b[j].h : MathMax(asiaHi, ltf.b[j].h);
         asiaLo = asiaLo == 0 ? ltf.b[j].l : MathMin(asiaLo, ltf.b[j].l);
        }
      if(bt < day)
        {
         pdHi = pdHi == 0 ? ltf.b[j].h : MathMax(pdHi, ltf.b[j].h);
         pdLo = pdLo == 0 ? ltf.b[j].l : MathMin(pdLo, ltf.b[j].l);
        }
     }
   if(e.dir > 0)
      return (asiaLo > 0 && e.origin_price < asiaLo) || (pdLo > 0 && e.origin_price < pdLo);
   return (asiaHi > 0 && e.origin_price > asiaHi) || (pdHi > 0 && e.origin_price > pdHi);
  }

// Giờ vào lệnh ICT (giờ sàn của nến vừa đóng) và lọc tin
bool IctTime(const datetime t)
  {
   MqlDateTime d;
   TimeToStruct(t, d);
   bool kz = (d.hour >= InpKz1From && d.hour < InpKz1To) || (d.hour >= InpKz2From && d.hour < InpKz2To);
   return kz && !news.Blocked(t, InpNewsBefore, InpNewsAfter);
  }

// Mép FVG của cú dịch chuyển: nến MSS là nến thứ 3 (biết ngay) hoặc nến giữa (biết ở nến sau). Trả về false nếu không có.
bool IctFvg(const int dir, const int c3, double &edge, double &mid, double &body2)
  {
   if(c3 < 2)
      return false;
   double gap = dir > 0 ? ltf.b[c3].l - ltf.b[c3 - 2].h : ltf.b[c3 - 2].l - ltf.b[c3].h;
   if(gap <= 0)
      return false;
   edge = dir > 0 ? ltf.b[c3].l : ltf.b[c3].h;
   mid = dir > 0 ? (ltf.b[c3].l + ltf.b[c3 - 2].h) / 2 : (ltf.b[c3].h + ltf.b[c3 - 2].l) / 2;
   body2 = dir > 0 ? MathMin(ltf.b[c3 - 1].o, ltf.b[c3 - 1].c) : MathMax(ltf.b[c3 - 1].o, ltf.b[c3 - 1].c);
   return true;
  }

void IctLimit(const SbIctSignal &sig, const double edge, const double mid, const double body2, const bool counter)
  {
   double entry = InpIctEntry == 2 ? mid : edge;
   double sl = InpIctSlMode == 1 ? body2 - sig.dir * InpIctSlBuffer : sig.sweep_ext - sig.dir * InpIctSlBuffer;
   double tp = ict.Target(sig.dir, entry, InpMinRr * sig.dir * (entry - sl));
   trader.OnIctLimit(sig.dir, entry, sl, tp, InpMinRr, TimeCurrent() + InpLimitBars * PeriodSeconds(InpTf), counter);
  }

// Mỗi nến tf vừa đóng ở chế độ ICT: xử lý tín hiệu chờ FVG của nến trước, rồi tín hiệu MSS mới
void IctBar(const int i, const SbIctSignal &sig)
  {
   if(pendOn)
     {
      pendOn = false;
      double edge, mid, body2;
      if(IctFvg(pendSig.dir, i, edge, mid, body2))
         IctLimit(pendSig, edge, mid, body2, useHtf && htfSt.trend != 0 && htfSt.trend != pendSig.dir);
     }
   if(!sig.valid || !IctTime(ltf.b[i].t + PeriodSeconds(InpTf) - 1))
      return;
   bool counter = useHtf && htfSt.trend != 0 && htfSt.trend != sig.dir;
   if(InpIctReverse)
      trader.CloseOpposite(sig.dir);
   if(InpIctEntry == 0)
     {
      MqlTick q;
      SymbolInfoTick(_Symbol, q);
      double sl = sig.sweep_ext - sig.dir * InpIctSlBuffer, entry = sig.dir > 0 ? q.ask : q.bid;
      trader.OnIctMarket(sig.dir, sl, ict.Target(sig.dir, entry, InpMinRr * sig.dir * (entry - sl)), InpMinRr, counter);
      return;
     }
   double edge, mid, body2;
   if(IctFvg(sig.dir, i, edge, mid, body2))
      IctLimit(sig, edge, mid, body2, counter);
   else
     {
      pendSig = sig;
      pendOn = true;
     }
  }

// Chế độ mức SNR: lệnh chờ ở mức còn dùng được gần giá nhất (lọc xu hướng khung lớn thì chỉ theo chiều xu hướng)
void ArmKeyLevel()
  {
   int dir = useHtf ? htfSt.trend : 0;
   if(useHtf && dir == 0)
      return;
   MqlTick q;
   if(!SymbolInfoTick(_Symbol, q))
      return;
   int j = keys.Nearest(dir, q.bid, q.ask, InpKeyMaxDist);
   if(j < 0)
      return;
   int d = keys.k[j].dir;
   double sl = keys.k[j].price - d * InpKeySl;
   trader.OnLevel(d, keys.k[j].price, sl, keys.k[j].price + d * InpTpR * InpKeySl, TimeCurrent() + 2 * PeriodSeconds(InpTf));
  }

void OnTick()
  {
   Feed();
   trader.OnTick();
  }

void OnTimer()
  {
   if(GetTickCount64() - lastFlushMs >= 1000)
     {
      journal.Flush();
      lastFlushMs = GetTickCount64();
     }
   if(MQLInfoInteger(MQL_TESTER) && !MQLInfoInteger(MQL_VISUAL_MODE))
      return;
   Comment(StringFormat("SMCBOT v%s — %s | khung %s, lọc %s | mức %s, phá %s | chốt %s\n", SB_VERSION, _Symbol, EnumToString(InpTf),
                        useHtf ? EnumToString(InpHtf) : "tắt", EnumToString(InpLevel), EnumToString(InpEvent),
                        InpTarget == SB_TP_R ? DoubleToString(InpTpR, 1) + "R" : "đỉnh/đáy cũ") + trader.Panel());
  }

void OnTradeTransaction(const MqlTradeTransaction &trans, const MqlTradeRequest &request, const MqlTradeResult &result)
  {
   if(trans.type == TRADE_TRANSACTION_DEAL_ADD)
      trader.OnDeal(trans.deal);
  }

void OnDeinit(const int reason)
  {
   EventKillTimer();
   Print("[SMCBOT] SUMMARY ", trader.Summary());
   journal.Close();
   Comment("");
  }
