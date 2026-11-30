// GridStop bản 3: lưới lệnh chờ thật hai đầu theo yêu cầu chủ bot 08/10/2026 tối. Lệnh gần nhất cách giá 0,10, các lệnh sau
// cách nhau 0,30; dừng lỗ chung (trailing stop chung) cách giá tốt nhất 0,30, giá vượt lệnh mới nhất 0,10 thì về hòa lệnh đó;
// chốt lời toàn bộ ở cản gần nhất M15/M30/H1/H4; chạm dừng lỗ/chốt lời thì đóng hết, rải lại 20 lệnh. Chỉ chạy trên demo hoặc
// máy thử. Luật chi tiết ở đầu file Include/BotVang/GridStop/Grid.mqh. Nhật ký ở Common\Files\<InpFolder>.
#property strict
#property version     "3.20"
#property description "GridStop 3.1: lưới lệnh chờ thật hai đầu (gần nhất cách giá 0,10, sau đó mỗi 0,30). Kiểu 1: dừng lỗ chung, chạm là đóng hết, xóa sạch, rải lại đủ lưới. Kiểu 2 (giống clip): mỗi lệnh dừng lỗ riêng, giữ lệnh lời. Chỉ demo."
#include <BotVang/GridStop/Grid.mqh>

input int      InpMode = 0;                             // Kiểu chạy: 0 = đóng hết rải lại, 1 = giống clip (mỗi lệnh dừng lỗ riêng)
input bool     InpSideClose = true;                     // Kiểu 1: chạm SL phía nào chỉ đóng phía đó, rải lại riêng phía đó (false = đóng hết 2 phía)
input double   InpLot = 0.03;                           // Lot mỗi lệnh (cố định, không tăng)
input double   InpFirstOffset = 0.10;                   // Lệnh chờ gần nhất cách giá bao nhiêu
input double   InpStep = 0.30;                          // Khoảng cách các lệnh chờ sau đó
input double   InpTrail = 0.30;                         // Dừng lỗ chung luôn cách giá tốt nhất bao nhiêu
input double   InpBeTrigger = 0.01;                     // Giá vượt điểm vào lệnh mới nhất bấy nhiêu thì dừng lỗ chung về đúng điểm vào đó (0 = tắt)
input int      InpMaxOrders = 20;                       // Tổng vị thế + lệnh chờ tối đa (mỗi phía một nửa lúc rải)
input int      InpMaxPositions = 20;                    // Kiểu 2: số vị thế mở tối đa
input double   InpLockStart = 0.0;                      // Khóa lời: lệnh lời từ bấy nhiêu thì khóa lời (0 = tắt)
input double   InpLockKeep = 0.0;                       // Khóa lời: dừng lỗ ít nhất ở điểm vào + bấy nhiêu
input double   InpLockTrail = 1.00;                     // Khóa lời: dừng lỗ bám cách giá tốt nhất bấy nhiêu
input double   InpBasketLock = 0.0;                     // Kiểu 1: cả rổ lời (USD, sau phí) từ bấy nhiêu thì canh chốt (0 = tắt)
input double   InpBasketKeep = 0.5;                     // Kiểu 1: lời rổ tụt còn bấy nhiêu phần mức cao nhất thì chốt hết
input bool     InpUseTp = true;                         // Chốt lời toàn bộ ở cản gần nhất (M15/M30/H1/H4)
input int      InpPivotWing = 3;                        // Đỉnh/đáy sóng: cao/thấp hơn bao nhiêu nến mỗi bên
input int      InpPivotLookback = 100;                  // Xét bao nhiêu nến đã đóng mỗi khung
input double   InpTpMinDist = 0.30;                     // Cản phải cách lệnh chờ đầu tiên ít nhất bao nhiêu
input double   InpMaxSpread = 0.0;                      // Chênh lệch từ mức này thì rút lệnh chờ chờ ổn định (0 = bằng InpTrail)
input double   InpSlPushStep = 0.10;                    // Đẩy dừng lỗ chung lên sàn khi nó đi thêm ít nhất bao nhiêu
input int      InpMaxReq1m = 90;                        // Bộ hãm: tối đa yêu cầu gửi sàn trong 60 giây (Exness khóa ở ~170/phút)
input int      InpMaxReq30m = 1500;                     // Bộ hãm: tối đa yêu cầu gửi sàn trong 30 phút
input int      InpSeedReserve = 12;                     // Bộ hãm: còn ít nhất bấy nhiêu yêu cầu mới rải lưới mới (lệnh gần giá đi trước)
input long     InpMagic = 20261008;                     // Mã nhận diện lệnh của bot (Magic)
input string   InpFolder = "GridStop\\demo\\GRIDSTOP-3";  // Thư mục nhật ký trong Common\Files
input bool     InpJournal = true;                       // Ghi nhật ký events.csv / cycles.csv
input datetime InpOnFrom = 0;                           // Chỉ chạy từ lúc này (giờ sàn; 0 = luôn chạy)
input datetime InpOnTo = 0;                             // Tới lúc này thì đóng hết và dừng (giờ sàn; 0 = không dừng)

CGsGrid    grid;
CGsJournal journal;
double     instanceToken = 0;   // khóa chống chạy hai bot cùng Magic trong một MT5
ulong      lastFlushMs = 0;

string LockKey() { return StringFormat("GridStop.%I64d.owner", InpMagic); }
string BeatKey() { return StringFormat("GridStop.%I64d.beat", InpMagic); }

int OnInit()
  {
   bool tester = (bool)MQLInfoInteger(MQL_TESTER);
   if(!tester && AccountInfoInteger(ACCOUNT_TRADE_MODE) != ACCOUNT_TRADE_MODE_DEMO)
     {
      Print("[GRIDSTOP] REFUSED: không phải tài khoản demo — bot không chạy");
      return INIT_FAILED;
     }
   if(AccountInfoInteger(ACCOUNT_MARGIN_MODE) != ACCOUNT_MARGIN_MODE_RETAIL_HEDGING)
     {
      Print("[GRIDSTOP] REFUSED: tài khoản không phải kiểu hedging (cần giữ nhiều vị thế cùng lúc)");
      return INIT_FAILED;
     }
   double minLot = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN), lotStep = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   if(InpLot < minLot || lotStep <= 0 || MathAbs(InpLot / lotStep - MathRound(InpLot / lotStep)) > 1e-6 || InpFirstOffset <= 0 || InpStep <= 0 ||
      InpTrail <= 0 || InpBeTrigger < 0 || InpMode < 0 || InpMode > 1 || InpMaxPositions < 1 || InpMaxPositions > 200 ||
      InpLockStart < 0 || (InpLockStart > 0 && InpLockTrail <= 0) || InpLockKeep < 0 || InpMaxSpread < 0 || InpBasketLock < 0 || InpBasketKeep < 0 || InpBasketKeep >= 1 || 2 * InpMaxOrders + InpSeedReserve > InpMaxReq1m || InpMaxOrders < 2 || InpMaxOrders > 100 || InpPivotWing < 1 || InpPivotLookback < 10 ||
      InpSlPushStep < 0 || InpSeedReserve < 1 || InpSeedReserve >= InpMaxReq1m || InpMaxReq1m > InpMaxReq30m)
     {
      PrintFormat("[GRIDSTOP] INPUT_INVALID lot=%.2f (min %.2f, step %.2f) offset=%.3f step=%.3f trail=%.3f be=%.3f max=%d reserve=%d req1m=%d req30m=%d",
                  InpLot, minLot, lotStep, InpFirstOffset, InpStep, InpTrail, InpBeTrigger, InpMaxOrders, InpSeedReserve, InpMaxReq1m, InpMaxReq30m);
      return INIT_PARAMETERS_INCORRECT;
     }
   if(!tester)
     {
      if(GlobalVariableCheck(LockKey()) && GlobalVariableCheck(BeatKey()) && TimeLocal() - (datetime)GlobalVariableGet(BeatKey()) < 15)
        {
         Print("[GRIDSTOP] REFUSED: đã có một bot GridStop cùng Magic đang chạy trong MT5 này");
         return INIT_FAILED;
        }
      instanceToken = (double)(GetMicrosecondCount() % 1000000000 + 1);
      GlobalVariableSet(LockKey(), instanceToken);
      GlobalVariableSet(BeatKey(), (double)TimeLocal());
     }
   if(InpJournal && !journal.Open(InpFolder))
     {
      Print("[GRIDSTOP] JOURNAL_OPEN_FAILED folder=", InpFolder, " error=", GetLastError());
      return INIT_FAILED;
     }
   GsConfig cfg;
   cfg.symbol = _Symbol;
   cfg.mode = InpMode;
   cfg.side_close = InpSideClose;
   cfg.max_positions = InpMaxPositions;
   cfg.lock_start = InpLockStart;
   cfg.lock_trail = InpLockTrail;
   cfg.lock_keep = InpLockKeep;
   cfg.basket_lock = InpBasketLock;
   cfg.basket_keep = InpBasketKeep;
   cfg.lot = InpLot;
   cfg.first_offset = InpFirstOffset;
   cfg.step = InpStep;
   cfg.trail = InpTrail;
   cfg.be_trigger = InpBeTrigger;
   cfg.max_orders = InpMaxOrders;
   cfg.use_tp = InpUseTp;
   cfg.pivot_wing = InpPivotWing;
   cfg.pivot_lookback = InpPivotLookback;
   cfg.tp_min_dist = InpTpMinDist;
   cfg.sl_push_step = InpSlPushStep;
   cfg.max_spread = InpMaxSpread;
   cfg.max_req_1m = InpMaxReq1m;
   cfg.max_req_30m = InpMaxReq30m;
   cfg.seed_reserve = InpSeedReserve;
   cfg.magic = InpMagic;
   if(!grid.Start(cfg, GetPointer(journal)))
     {
      Print("[GRIDSTOP] START_FAILED ", grid.status);
      journal.Close();
      return INIT_FAILED;
     }
   PrintFormat("[GRIDSTOP] START v%s mode=%d %s lot=%.2f offset=%.2f step=%.2f trail=%.2f be=%.2f max=%d tp=%d req1m=%d req30m=%d reserve=%d demo=%d tester=%d",
               GS_VERSION, InpMode, _Symbol, InpLot, InpFirstOffset, InpStep, InpTrail, InpBeTrigger, InpMaxOrders, (int)InpUseTp, InpMaxReq1m, InpMaxReq30m,
               InpSeedReserve, (int)(AccountInfoInteger(ACCOUNT_TRADE_MODE) == ACCOUNT_TRADE_MODE_DEMO), (int)tester);
   grid.Housekeep();   // đọc sẵn đỉnh/đáy sóng trước lần rải lưới đầu
   EventSetMillisecondTimer(250);
   return INIT_SUCCEEDED;
  }

// Kẻ một đường ngang trên biểu đồ của bot (price = 0 thì xóa)
void DrawLine(const string name, const double price, const color clr, const string text)
  {
   if(price <= 0)
     {
      ObjectDelete(0, name);
      return;
     }
   if(ObjectFind(0, name) < 0)
     {
      ObjectCreate(0, name, OBJ_HLINE, 0, 0, price);
      ObjectSetInteger(0, name, OBJPROP_COLOR, clr);
      ObjectSetInteger(0, name, OBJPROP_STYLE, STYLE_DASH);
      ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
      ObjectSetString(0, name, OBJPROP_TEXT, text);
     }
   ObjectSetDouble(0, name, OBJPROP_PRICE, price);
  }

// Xử lý giao dịch: chạy ở mỗi nhịp giá, mỗi lệnh khớp/đóng và mỗi nhịp hẹn giờ. Không vẽ, không ghi đĩa ở đây.
void Trade()
  {
   datetime now = TimeCurrent();
   grid.Run((InpOnFrom == 0 || now >= InpOnFrom) && (InpOnTo == 0 || now < InpOnTo));
  }

// Việc chậm (đọc nến tìm cản, lưu trạng thái, ghi nhật ký xuống đĩa, vẽ biểu đồ, bảng thông tin) gom về bộ hẹn giờ 0,25 giây
void Housekeep()
  {
   grid.Housekeep();
   if(GetTickCount64() - lastFlushMs >= 1000)
     {
      journal.Flush();
      lastFlushMs = GetTickCount64();
     }
   if(MQLInfoInteger(MQL_TESTER) && !MQLInfoInteger(MQL_VISUAL_MODE))
      return;
   if(instanceToken > 0 && GlobalVariableGet(LockKey()) == instanceToken)
      GlobalVariableSet(BeatKey(), (double)TimeLocal());
   DrawLine("GS_SL_BUY", grid.SharedSl(true), clrBlue, "Dừng lỗ chung lệnh mua");
   DrawLine("GS_SL_SELL", grid.SharedSl(false), clrRed, "Dừng lỗ chung lệnh bán");
   DrawLine("GS_TP_BUY", grid.TakeProfit(true), clrSeaGreen, "Chốt lời lệnh mua (cản)");
   DrawLine("GS_TP_SELL", grid.TakeProfit(false), clrSeaGreen, "Chốt lời lệnh bán (cản)");
   MqlTick q;
   SymbolInfoTick(_Symbol, q);
   Comment(StringFormat("GRIDSTOP v%s — %s | lot %.2f | lệnh gần nhất cách %.2f, sau đó mỗi %.2f | dừng lỗ cách giá %.2f, về hòa khi lời %.2f\n"
                        "Tài khoản demo: %s | Chênh lệch giá: %.2f\n",
                        GS_VERSION, _Symbol, InpLot, InpFirstOffset, InpStep, InpTrail, InpBeTrigger,
                        AccountInfoInteger(ACCOUNT_TRADE_MODE) == ACCOUNT_TRADE_MODE_DEMO ? "CÓ" : "KHÔNG", q.ask - q.bid) + grid.Panel());
   ChartRedraw();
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
      grid.OnDeal(trans.deal);
      Trade();   // phản ứng ngay khi có lệnh khớp/đóng, không chờ giá nhảy tiếp
     }
   else
      if(trans.type == TRADE_TRANSACTION_REQUEST)
         grid.OnRequest(request, result);
  }

void OnDeinit(const int reason)
  {
   EventKillTimer();
   if(instanceToken > 0 && GlobalVariableCheck(LockKey()) && GlobalVariableGet(LockKey()) == instanceToken)
     {
      GlobalVariableDel(LockKey());
      GlobalVariableDel(BeatKey());
     }
   grid.Housekeep();   // lưu trạng thái lần cuối
   ObjectsDeleteAll(0, "GS_");
   Print("[GRIDSTOP] SUMMARY ", grid.Summary());
   journal.Close();
   Comment("");
   PrintFormat("[GRIDSTOP] STOP reason=%d (vị thế và lệnh chờ giữ nguyên trên sàn kèm dừng lỗ/chốt lời; bật lại bot sẽ chạy tiếp)", reason);
  }
