// FlipTrail: dựng lại bot mẫu trong video TikTok @baftradingsystems theo yêu cầu chủ bot 11/10/2026. Mỗi lúc một vị thế,
// dừng lỗ 1,50, khóa lời theo bậc 0,50 từ lời 1,00, không chốt lời cố định; luôn có một lệnh chờ ngược chiều đi theo giá
// cách 1,00 để đảo chiều khi giá giật ngược. Chỉ chạy trên demo hoặc máy thử. Luật chi tiết ở đầu file
// Include/BotVang/FlipTrail/Flip.mqh. Nhật ký ở Common\Files\<InpFolder>.
#property strict
#property version     "1.00"
#property description "FlipTrail 1.00: một vị thế + một lệnh chờ ngược chiều đi theo giá; dừng lỗ 1,50, khóa lời theo bậc 0,50 từ lời 1,00, không chốt lời cố định. Dựng lại từ video mẫu. Chỉ demo."
#include <BotVang/FlipTrail/Flip.mqh>

input double   InpLot = 0.03;                             // Lot mỗi lệnh (video: 1,00 lot trên ~32.400 USD ≈ 0,03 cho 1.000 USD)
input double   InpSl = 1.50;                              // Dừng lỗ ban đầu cách giá lệnh
input double   InpLockStart = 1.00;                       // Lời bấy nhiêu thì bắt đầu khóa lời
input double   InpLockFirst = 0.50;                       // Lần khóa đầu giữ bấy nhiêu lời
input double   InpLockStep = 0.50;                        // Giá chạy thêm bấy nhiêu thì dừng lỗ dời thêm bấy nhiêu
input double   InpRevFirst = 1.25;                        // Lệnh chờ ngược đặt lần đầu cách điểm vào
input double   InpRevDist = 1.00;                         // Lệnh chờ đi theo giá, cách giá (Buy Stop = Bid + x, Sell Stop = Ask − x)
input double   InpRevMinMove = 0.30;                      // Lệch từ bấy nhiêu mới dời lệnh chờ
input int      InpRevGapMs = 1500;                        // Hai lần dời cùng một lệnh chờ cách nhau ít nhất (ms)
input double   InpMaxSpread = 0.0;                        // Chênh lệch từ mức này thì không đặt/dời lệnh chờ (0 = tắt)
input int      InpMaxReq1m = 90;                          // Bộ hãm: tối đa yêu cầu đặt/dời lệnh chờ trong 60 giây (Exness khóa ~170/phút)
input long     InpMagic = 20261011;                       // Mã nhận diện lệnh của bot (Magic)
input string   InpFolder = "FlipTrail\\demo\\FLIPTRAIL-1"; // Thư mục nhật ký trong Common\Files
input bool     InpJournal = true;                         // Ghi nhật ký events.csv / trades.csv
input datetime InpOnFrom = 0;                             // Chỉ chạy từ lúc này (giờ sàn; 0 = luôn chạy)
input datetime InpOnTo = 0;                               // Tới lúc này thì đóng hết và dừng (giờ sàn; 0 = không dừng)

CFtBot     bot;
CFtJournal journal;
double     instanceToken = 0;   // khóa chống chạy hai bot cùng Magic trong một MT5
ulong      lastFlushMs = 0;

string LockKey() { return StringFormat("FlipTrail.%I64d.owner", InpMagic); }
string BeatKey() { return StringFormat("FlipTrail.%I64d.beat", InpMagic); }

int OnInit()
  {
   bool tester = (bool)MQLInfoInteger(MQL_TESTER);
   if(!tester && AccountInfoInteger(ACCOUNT_TRADE_MODE) != ACCOUNT_TRADE_MODE_DEMO)
     {
      Print("[FLIPTRAIL] REFUSED: không phải tài khoản demo — bot không chạy");
      return INIT_FAILED;
     }
   if(AccountInfoInteger(ACCOUNT_MARGIN_MODE) != ACCOUNT_MARGIN_MODE_RETAIL_HEDGING)
     {
      Print("[FLIPTRAIL] REFUSED: tài khoản không phải kiểu hedging (lúc đảo chiều có thể giữ hai vị thế ngược nhau)");
      return INIT_FAILED;
     }
   double minLot = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN), lotStep = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   if(InpLot < minLot || lotStep <= 0 || MathAbs(InpLot / lotStep - MathRound(InpLot / lotStep)) > 1e-6 || InpSl <= 0 ||
      InpLockStart <= 0 || InpLockFirst <= 0 || InpLockFirst >= InpLockStart || InpLockStep <= 0 || InpRevFirst <= 0 || InpRevDist <= 0 ||
      InpRevMinMove <= 0 || InpRevGapMs < 0 || InpMaxSpread < 0 || InpMaxReq1m < 3 || InpMaxReq1m > 150)
     {
      PrintFormat("[FLIPTRAIL] INPUT_INVALID lot=%.2f (min %.2f, step %.2f) sl=%.2f lock=%.2f/%.2f/%.2f rev=%.2f/%.2f/%.2f gap=%d spread=%.2f req1m=%d",
                  InpLot, minLot, lotStep, InpSl, InpLockStart, InpLockFirst, InpLockStep, InpRevFirst, InpRevDist, InpRevMinMove, InpRevGapMs,
                  InpMaxSpread, InpMaxReq1m);
      return INIT_PARAMETERS_INCORRECT;
     }
   if(!tester)
     {
      if(GlobalVariableCheck(LockKey()) && GlobalVariableCheck(BeatKey()) && TimeLocal() - (datetime)GlobalVariableGet(BeatKey()) < 15)
        {
         Print("[FLIPTRAIL] REFUSED: đã có một bot FlipTrail cùng Magic đang chạy trong MT5 này");
         return INIT_FAILED;
        }
      instanceToken = (double)(GetMicrosecondCount() % 1000000000 + 1);
      GlobalVariableSet(LockKey(), instanceToken);
      GlobalVariableSet(BeatKey(), (double)TimeLocal());
     }
   if(InpJournal && !journal.Open(InpFolder))
     {
      Print("[FLIPTRAIL] JOURNAL_OPEN_FAILED folder=", InpFolder, " error=", GetLastError());
      return INIT_FAILED;
     }
   FtConfig cfg;
   cfg.symbol = _Symbol;
   cfg.lot = InpLot;
   cfg.sl = InpSl;
   cfg.lock_start = InpLockStart;
   cfg.lock_first = InpLockFirst;
   cfg.lock_step = InpLockStep;
   cfg.rev_first = InpRevFirst;
   cfg.rev_dist = InpRevDist;
   cfg.rev_min_move = InpRevMinMove;
   cfg.rev_gap_ms = InpRevGapMs;
   cfg.max_spread = InpMaxSpread;
   cfg.max_req_1m = InpMaxReq1m;
   cfg.magic = InpMagic;
   CFtJournal *log = NULL;
   if(InpJournal)
      log = GetPointer(journal);
   if(!bot.Start(cfg, log))
     {
      Print("[FLIPTRAIL] START_FAILED ", bot.status);
      journal.Close();
      return INIT_FAILED;
     }
   PrintFormat("[FLIPTRAIL] START v%s %s lot=%.2f sl=%.2f lock=%.2f/%.2f/%.2f rev=%.2f/%.2f/%.2f gap=%d spread=%.2f req1m=%d demo=%d tester=%d",
               FT_VERSION, _Symbol, InpLot, InpSl, InpLockStart, InpLockFirst, InpLockStep, InpRevFirst, InpRevDist, InpRevMinMove, InpRevGapMs,
               InpMaxSpread, InpMaxReq1m, (int)(AccountInfoInteger(ACCOUNT_TRADE_MODE) == ACCOUNT_TRADE_MODE_DEMO), (int)tester);
   EventSetMillisecondTimer(250);
   return INIT_SUCCEEDED;
  }

// Xử lý giao dịch: chạy ở mỗi nhịp giá, mỗi lệnh khớp/đóng và mỗi nhịp hẹn giờ. Không vẽ, không ghi đĩa ở đây.
void Trade()
  {
   datetime now = TimeCurrent();
   bool ended = InpOnTo > 0 && now >= InpOnTo;
   bot.Run(!ended && (InpOnFrom == 0 || now >= InpOnFrom), ended);
  }

// Việc chậm (ghi nhật ký xuống đĩa, bảng thông tin) gom về bộ hẹn giờ 0,25 giây
void Housekeep()
  {
   if(GetTickCount64() - lastFlushMs >= 1000)
     {
      journal.Flush();
      lastFlushMs = GetTickCount64();
     }
   if(MQLInfoInteger(MQL_TESTER) && !MQLInfoInteger(MQL_VISUAL_MODE))
      return;
   if(instanceToken > 0 && GlobalVariableGet(LockKey()) == instanceToken)
      GlobalVariableSet(BeatKey(), (double)TimeLocal());
   MqlTick q;
   SymbolInfoTick(_Symbol, q);
   Comment(StringFormat("FLIPTRAIL v%s — %s | lot %.2f | dừng lỗ %.2f | khóa lời từ %.2f giữ %.2f, bậc %.2f | lệnh chờ ngược cách giá %.2f\n"
                        "Tài khoản demo: %s | Chênh lệch giá: %.2f\n",
                        FT_VERSION, _Symbol, InpLot, InpSl, InpLockStart, InpLockFirst, InpLockStep, InpRevDist,
                        AccountInfoInteger(ACCOUNT_TRADE_MODE) == ACCOUNT_TRADE_MODE_DEMO ? "CÓ" : "KHÔNG", q.ask - q.bid) + bot.Panel());
  }

void OnTick() { Trade(); }

void OnTimer()
  {
   Trade();
   Housekeep();
  }

void OnTradeTransaction(const MqlTradeTransaction &trans, const MqlTradeRequest &request, const MqlTradeResult &result)
  {
   if(trans.type == TRADE_TRANSACTION_DEAL_ADD)
     {
      bot.OnDeal(trans.deal);
      Trade();   // phản ứng ngay khi có lệnh khớp/đóng, không chờ giá nhảy tiếp
     }
   else
      if(trans.type == TRADE_TRANSACTION_REQUEST)
         bot.OnRequest(request, result);
  }

void OnDeinit(const int reason)
  {
   EventKillTimer();
   if(instanceToken > 0 && GlobalVariableCheck(LockKey()) && GlobalVariableGet(LockKey()) == instanceToken)
     {
      GlobalVariableDel(LockKey());
      GlobalVariableDel(BeatKey());
     }
   Print("[FLIPTRAIL] SUMMARY ", bot.Summary());
   journal.Close();
   Comment("");
   PrintFormat("[FLIPTRAIL] STOP reason=%d (vị thế và lệnh chờ giữ nguyên trên sàn kèm dừng lỗ; bật lại bot sẽ chạy tiếp)", reason);
  }
