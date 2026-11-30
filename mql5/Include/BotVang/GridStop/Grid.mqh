// Luật vận hành GridStop bản 3.1 (chủ bot chốt 08/10/2026 tối). Hai kiểu chạy, chọn bằng InpMode, để thử xem kiểu nào tốt hơn.
//
// Chung cho cả hai kiểu:
// - Lưới lệnh chờ thật trên sàn hai đầu: BUY STOP từ giá mua + first_offset (0,10) rồi mỗi step (0,30) lên trên; SELL STOP từ
//   giá bán - first_offset rồi mỗi step xuống dưới. Mỗi lệnh chờ mang sẵn dừng lỗ trail (0,30) trên sàn.
// - Bot kiểm từng nhịp giá; mọi lệnh gửi sàn không chờ trả lời; bộ hãm đếm yêu cầu để sàn không khóa tự động giao dịch
//   (Exness khóa sau ~2.500 yêu cầu/30 phút). Đóng lệnh không bao giờ bị bộ hãm chặn.
//
// Kiểu 1 (GS_MODE_RESEED, chủ bot chọn làm chính): "chạm dừng lỗ thì đóng hết, xóa sạch, rải lại từ đầu"
// 1. Rải lưới: đủ max_orders/2 lệnh mỗi phía (mặc định 10 mua + 10 bán) quanh giá, tổng vị thế + lệnh chờ <= max_orders.
// 2. Một lệnh mua khớp: đổi lệnh SELL STOP xa nhất thành BUY STOP ở bậc kế tiếp phía trên (tổng không đổi); bán ngược lại.
//    Giá chạy một chiều thì có lúc 100% là lệnh mua (hoặc bán).
// 3. Dừng lỗ chung mỗi phía (trailing stop chung), chỉ kéo theo chiều có lợi, lấy mức có lợi nhất của:
//    a) giá tốt nhất từ lệnh đầu tiên của phía đó - trail; b) giá vượt điểm vào lệnh mới nhất >= be_trigger: đúng điểm vào lệnh
//    mới nhất (hòa lệnh đó); c) khóa lời: giá vượt lệnh mới nhất >= lock_start thì dừng lỗ ít nhất ở lệnh mới nhất + lock_keep
//    và bám cách giá tốt nhất lock_trail (đang lời mà giá quay lại thì chốt có lời, không để về hòa/lỗ); d) dừng lỗ có sẵn trên
//    sàn của vị thế. Dừng lỗ trên sàn được đẩy theo khi còn hạn mức.
//    Khóa lời cả rổ: lời cả vòng (USD, đã trừ phí) từng đạt >= basket_lock mà tụt còn <= basket_keep phần mức cao nhất: chốt hết.
// 4. Chốt lời toàn bộ ở cản gần nhất M15/M30/H1/H4 (nếu bật use_tp).
// 5. Giá chạm dừng lỗ chung / chốt lời của một phía, hoặc sàn tự đóng một vị thế của phía đó:
//    - side_close = true (chủ bot chốt 08/10 tối): chỉ đóng các vị thế của phía đó, rồi rải lại riêng phía đó quanh giá mới
//      (dời lệnh chờ cũ của phía đó); phía kia giữ nguyên vị thế, dừng lỗ chung và lệnh chờ, chạy tiếp. Phía rải lại được tối
//      đa max_orders/2 lệnh chờ nhưng tổng vị thế + lệnh chờ hai phía vẫn <= max_orders.
//    - side_close = false: đóng hết hai phía; xong là rải lại ngay đủ lưới mới quanh giá mới.
// 6. Không đủ hạn mức yêu cầu để rải lại đủ lưới: XÓA SẠCH lệnh chờ và tạm nghỉ (không có lệnh nào trên sàn) tới khi đủ hạn
//    mức rồi rải lại từ đầu. Không bao giờ chạy tiếp trên lưới cũ; lệnh cũ lỡ khớp lúc nghỉ thì đóng ngay.
//
// Kiểu 2 (GS_MODE_CLIP, giống clip): "mỗi lệnh dừng lỗ riêng, giữ lệnh lời"
// 1. Lưới cố định theo giá lúc bắt đầu; luôn giữ max_orders/2 lệnh chờ mỗi phía ở các bậc gần giá nhất (lưới bám giá: giá đi
//    lên thì lệnh bán xa nhất được dời lên sát giá, và ngược lại). Bậc đang có vị thế cùng phía thì không đặt thêm.
// 2. Mỗi vị thế có dừng lỗ riêng: ban đầu cách điểm vào trail (0,30); lời >= be_trigger (nếu bật) thì về hòa; lời >= lock_start
//    thì khóa lời: dừng lỗ ít nhất ở điểm vào + lock_keep và cách giá tốt nhất của chính nó lock_trail. Chạm thì chỉ đóng vị thế
//    đó, các vị thế khác giữ nguyên.
// 3. Tối đa max_positions vị thế; đủ thì bớt lệnh chờ.
//
// Tốc độ: mỗi nhịp chỉ đọc lệnh của bot và so trong bộ nhớ; ghi đĩa, đọc nến tìm cản và vẽ biểu đồ dồn về bộ hẹn giờ.
#ifndef BOTVANG_GRIDSTOP_GRID_MQH
#define BOTVANG_GRIDSTOP_GRID_MQH

#include <BotVang/GridStop/Broker.mqh>
#include <BotVang/GridStop/Levels.mqh>
#include <BotVang/GridStop/Journal.mqh>

class CGsGrid
  {
private:
   GsConfig          m_cfg;
   CGsBroker         m_broker;
   CGsLevels         m_levels;
   CGsJournal       *m_journal;
   GsBook            m_book;
   GsPhase           m_phase;
   // vòng đang chạy
   long              m_cycle;
   datetime          m_start;
   double            m_startBalance;
   double            m_anchorAsk, m_anchorBid;   // giá lúc rải lưới (gốc của các bậc)
   double            m_tpBuy, m_tpSell;          // chốt lời chung mỗi phía (0 = không có)
   double            m_bestBid, m_bestAsk;       // kiểu 1: giá tốt nhất từ lệnh đầu tiên mỗi phía (0 = chưa có lệnh)
   double            m_slBuy, m_slSell;          // kiểu 1: dừng lỗ chung mỗi phía (0 = chưa có)
   int               m_wantB, m_wantS;           // kiểu 1: số lệnh chờ mong muốn mỗi phía trong vòng này
   int               m_prevBuys, m_prevSells;
   int               m_convertBuy, m_convertSell;// kiểu 1: số lệnh vừa khớp chưa đổi lệnh chờ phía ngược
   int               m_buyFills, m_sellFills, m_maxOpen;
   double            m_worstFloat;
   double            m_basketPeak;               // kiểu 1: lời cao nhất của cả vòng (USD, sau phí)
   string            m_reason;
   bool              m_closedOutside;            // kiểu 1: sàn tự đóng một vị thế của vòng này
   // kiểu 1, đóng từng phía (side_close): trạng thái riêng mỗi phía, [0] = mua, [1] = bán
   int               m_sideState[2];             // 0 = đang chạy, 1 = đang đóng, 2 = chờ rải lại
   string            m_sideReason[2];
   ulong             m_sideClosingMs[2];
   datetime          m_sideStart[2];
   double            m_sidePnl[2];               // lời/lỗ (gồm phí) các lệnh của phía này từ lúc rải lại
   double            m_sideComm[2];
   int               m_sideFills[2];
   bool              m_sideOutside[2];           // sàn tự đóng một vị thế của phía này
   long              m_sideReq[2];
   long              m_sideCycle[2];
   bool              m_sidePaused[2];
   ulong             m_sideParkMs[2];
   ulong             m_sidePosB[];               // vị thế mua thuộc vòng hiện tại của phía mua (theo số vị thế)
   ulong             m_sidePosS[];               // vị thế bán thuộc vòng hiện tại của phía bán
   bool              m_wipe;                     // đang đóng và xóa luôn lệnh chờ
   bool              m_paused;                   // kiểu 1: thiếu hạn mức rải lại đủ lưới, đã xóa sạch lệnh chờ, đang chờ
   ulong             m_pauseWaitMs;              // ước lượng còn phải chờ (hiển thị)
   ulong             m_parkMs;                   // kiểu 1: lần xóa lưới cũ gần nhất lúc nghỉ (không gửi xóa dồn)
   bool              m_spreadHold;               // chênh lệch giá giãn: rút hết lệnh chờ, chờ chênh lệch ổn định lại
   ulong             m_spreadOkMs;               // chênh lệch đã về mức thường từ lúc này
   bool              m_stateDirty;
   bool              m_flushPending;
   ulong             m_guardMs;                  // lệnh chờ vừa biến mất mà chưa thấy vị thế: chưa sửa lưới tới lúc này
   ulong             m_prevStops[];
   ulong             m_closingMs;
   ulong             m_retryMs;                  // sàn từ chối: tạm dừng gửi lệnh mới tới lúc này
   ulong             m_limitMs;                  // sàn báo quá giới hạn: tạm dừng lệnh mới/sửa dừng lỗ tới lúc này
   ulong             m_saveMs;
   long              m_reqAtStart;
   ulong             m_cyclePos[];
   ulong             m_seenDeals[64];
   int               m_seenNext;
   // kiểu 2: dừng lỗ riêng từng vị thế (bot giữ, sàn giữ bản dự phòng)
   ulong             m_lpTicket[];
   double            m_lpBest[];
   double            m_lpSl[];
   long              m_exitsSl, m_exitsLock;
   // lời/lỗ tách theo nguồn: do giá, phí; trượt giá và chênh lệch lúc khớp nằm trong "do giá"
   double            m_cycPrice, m_cycComm, m_cycSlip, m_cycSpread;
   double            m_sumPrice, m_sumComm, m_sumSlip, m_sumSpread;
   long              m_cycles, m_wins;
   double            m_sumPnl;
   long              m_fills;
   bool              m_begun;

   bool              Clip() const { return m_cfg.mode == GS_MODE_CLIP; }
   string            GvKey(const string name) const { return StringFormat("GridStop3.%I64d.%s", m_cfg.magic, name); }

   void              SaveState(const bool flush)
     {
      m_stateDirty = false;
      m_saveMs = GsNowMs();
      if(MQLInfoInteger(MQL_TESTER))
         return;
      GlobalVariableSet(GvKey("mode"), (double)m_cfg.mode);
      GlobalVariableSet(GvKey("cycle"), (double)m_cycle);
      GlobalVariableSet(GvKey("step"), m_cfg.step);
      GlobalVariableSet(GvKey("anchor_ask"), m_anchorAsk);
      GlobalVariableSet(GvKey("anchor_bid"), m_anchorBid);
      GlobalVariableSet(GvKey("tp_buy"), m_tpBuy);
      GlobalVariableSet(GvKey("tp_sell"), m_tpSell);
      GlobalVariableSet(GvKey("best_bid"), m_bestBid);
      GlobalVariableSet(GvKey("best_ask"), m_bestAsk);
      GlobalVariableSet(GvKey("sl_buy"), m_slBuy);
      GlobalVariableSet(GvKey("sl_sell"), m_slSell);
      GlobalVariableSet(GvKey("start"), (double)m_start);
      GlobalVariableSet(GvKey("start_balance"), m_startBalance);
      GlobalVariableSet(GvKey("phase"), (double)m_phase);
      GlobalVariableSet(GvKey("want_b"), (double)m_wantB);
      GlobalVariableSet(GvKey("want_s"), (double)m_wantS);
      for(int s = 0; s < 2; s++)
        {
         GlobalVariableSet(GvKey(StringFormat("side_state%d", s)), (double)m_sideState[s]);
         GlobalVariableSet(GvKey(StringFormat("side_start%d", s)), (double)m_sideStart[s]);
        }
      m_flushPending = m_flushPending || flush;
     }

   bool              LoadState()
     {
      if(MQLInfoInteger(MQL_TESTER) || !GlobalVariableCheck(GvKey("anchor_ask")) || !GlobalVariableCheck(GvKey("step")) ||
         !GlobalVariableCheck(GvKey("mode")) || (int)GlobalVariableGet(GvKey("mode")) != m_cfg.mode)
         return false;
      if(MathAbs(GlobalVariableGet(GvKey("step")) - m_cfg.step) > m_broker.Tick() / 2)
         return false;
      m_anchorAsk = GlobalVariableGet(GvKey("anchor_ask"));
      m_anchorBid = GlobalVariableGet(GvKey("anchor_bid"));
      m_tpBuy = GlobalVariableGet(GvKey("tp_buy"));
      m_tpSell = GlobalVariableGet(GvKey("tp_sell"));
      m_bestBid = GlobalVariableGet(GvKey("best_bid"));
      m_bestAsk = GlobalVariableGet(GvKey("best_ask"));
      m_slBuy = GlobalVariableGet(GvKey("sl_buy"));
      m_slSell = GlobalVariableGet(GvKey("sl_sell"));
      m_start = (datetime)GlobalVariableGet(GvKey("start"));
      m_startBalance = GlobalVariableGet(GvKey("start_balance"));
      return m_anchorAsk > 0 && m_anchorBid > 0;
     }

   // Vị thế nào của vòng hiện tại đã đóng (ví dụ chạm dừng lỗ lúc bot đang tắt)?
   bool              ClosedSinceStart() const
     {
      if(!HistorySelect(m_start, TimeCurrent() + 60))
         return false;
      for(int i = HistoryDealsTotal() - 1; i >= 0; i--)
        {
         ulong d = HistoryDealGetTicket(i);
         if(HistoryDealGetString(d, DEAL_SYMBOL) != m_cfg.symbol || HistoryDealGetInteger(d, DEAL_MAGIC) != m_cfg.magic ||
            HistoryDealGetInteger(d, DEAL_ENTRY) != DEAL_ENTRY_IN)
            continue;
         if(!PositionSelectByTicket((ulong)HistoryDealGetInteger(d, DEAL_POSITION_ID)))
            return true;
        }
      return false;
     }

   void              Log(const string event, const string side, const ulong ticket, const double price, const double sl, const string note)
     {
      m_journal.Event(m_cycle, event, side, ticket, price, sl, m_cfg.lot, 0.0, note);
     }

   bool              Limited() const { return GsNowMs() < m_limitMs; }
   bool              Throttled() const { ulong now = GsNowMs(); return now < m_retryMs || now < m_limitMs; }

   // Sàn từ chối ngay lúc gửi: giới hạn sàn thì nghỉ 30 giây; giá vừa chạy qua thì thử lại sau 0,3 giây; lỗi khác 2 giây
   void              Refused(const string event, const string side, const double price, const double sl)
     {
      Log(event, side, 0, price, sl, m_broker.error);
      PrintFormat("[GRIDSTOP][%s] side=%s price=%.3f sl=%.3f error=%s", event, side, price, sl, m_broker.error);
      uint rc = m_broker.retcode;
      bool limit = rc == TRADE_RETCODE_LIMIT_ORDERS || rc == TRADE_RETCODE_TOO_MANY_REQUESTS || rc == TRADE_RETCODE_MARKET_CLOSED ||
                   rc == TRADE_RETCODE_SERVER_DISABLES_AT || rc == TRADE_RETCODE_CLIENT_DISABLES_AT || rc == TRADE_RETCODE_NO_MONEY;
      bool race = rc == TRADE_RETCODE_FROZEN || rc == TRADE_RETCODE_INVALID || rc == TRADE_RETCODE_INVALID_PRICE ||
                  rc == TRADE_RETCODE_INVALID_STOPS || rc == TRADE_RETCODE_POSITION_CLOSED || rc == TRADE_RETCODE_PRICE_CHANGED ||
                  rc == TRADE_RETCODE_REQUOTE || rc == TRADE_RETCODE_PRICE_OFF;
      if(limit)
         m_limitMs = GsNowMs() + 30000;
      else
         m_retryMs = GsNowMs() + (race ? 300 : 2000);
     }

   bool              BudgetOk(const int reserve) const
     {
      return m_broker.RequestsSince(60000) + reserve <= m_cfg.max_req_1m && m_broker.RequestsSince(1800000) + reserve <= m_cfg.max_req_30m;
     }

   ulong             BudgetWaitMs(const int need) const
     {
      return MathMax(m_broker.WaitMs(need, 60000, m_cfg.max_req_1m), m_broker.WaitMs(need, 1800000, m_cfg.max_req_30m));
     }

   // Bậc thứ k của mỗi phía tính từ giá lúc rải lưới (k = 1 là bậc gần giá lúc rải; kiểu 2 dùng cả k <= 0 khi giá đã chạy)
   double            BuyLevel(const int k) const { return m_broker.Norm(m_anchorAsk + m_cfg.first_offset + (k - 1) * m_cfg.step); }
   double            SellLevel(const int k) const { return m_broker.Norm(m_anchorBid - m_cfg.first_offset - (k - 1) * m_cfg.step); }
   // Bậc của một vị thế đã khớp (giá khớp có thể trượt xa hơn bậc tới ~0,2)
   int               PosK(const bool buy, const double open) const
     {
      double x = buy ? (open - m_anchorAsk - m_cfg.first_offset) / m_cfg.step : (m_anchorBid - m_cfg.first_offset - open) / m_cfg.step;
      return (int)MathFloor(x + 0.3) + 1;
     }
   // Bậc đầu tiên nằm xa hơn giá hiện tại (chưa trừ khoảng tối thiểu của sàn)
   int               PriceK(const bool buy, const MqlTick &q) const
     {
      double x = buy ? (q.ask - m_anchorAsk - m_cfg.first_offset) / m_cfg.step : (m_anchorBid - m_cfg.first_offset - q.bid) / m_cfg.step;
      return (int)MathFloor(x) + 2;
     }

   // Chốt lời gắn trên sàn cho lệnh chờ ở bậc này: chốt lời chung của phía nếu nằm đúng phía của lệnh (mua: cao hơn giá đặt,
   // bán: thấp hơn), không thì 0 (lệnh nằm sau cản; bot vẫn tự đóng hết khi giá chạm cản)
   double            OrderTp(const bool buy, const double level) const
     {
      if(Clip())
         return 0.0;
      double tp = buy ? m_tpBuy : m_tpSell, gap = m_broker.MinDistance();
      if(tp <= 0.0)
         return 0.0;
      return buy ? (tp > level + gap ? tp : 0.0) : (tp < level - gap ? tp : 0.0);
     }

   // Kiểu 1: bậc xa nhất đã có vị thế của một phía + 1 (bậc đầu tiên còn có thể đặt lệnh chờ)
   int               FrontK(const bool buy) const
     {
      if(buy)
         return m_book.buys > 0 ? MathMax(1, PosK(true, m_book.top_buy) + 1) : 1;
      return m_book.sells > 0 ? MathMax(1, PosK(false, m_book.low_sell) + 1) : 1;
     }

   // Kiểu 2: bậc k đang có vị thế cùng phía?
   bool              HasPositionAt(const bool buy, const int k) const
     {
      if(buy)
        {
         for(int i = 0; i < m_book.buys; i++)
            if(PosK(true, m_book.buy_open[i]) == k)
               return true;
        }
      else
         for(int i = 0; i < m_book.sells; i++)
            if(PosK(false, m_book.sell_open[i]) == k)
               return true;
      return false;
     }

   // Kiểu 2: số lệnh chờ của một phía. Tổng lệnh chờ hai phía không vượt số vị thế còn được mở (max_positions - đang mở),
   // chia đều hai phía, phần lẻ cho phía mua; mỗi phía tối đa max_orders/2.
   int               ClipWant(const bool buy) const
     {
      int half = m_cfg.max_orders / 2;
      int room = MathMax(0, m_cfg.max_positions - (m_book.buys + m_book.sells));
      if(room >= 2 * half)
         return half;
      int b = (room + 1) / 2, sl = room / 2;
      return MathMin(half, buy ? b : sl);
     }

   // Kiểu 1, lệnh vừa khớp (luật 2): phía ngược còn lệnh chờ thì chuyển một lệnh chờ từ phía ngược sang phía này (tổng không
   // đổi); không thì phía này bớt một lệnh chờ (lệnh vừa khớp thành vị thế, tổng vẫn không đổi).
   void              ApplyFills()
     {
      for(int pass = 0; pass < 2; pass++)
        {
         bool buy = pass == 0;
         while((buy ? m_convertBuy : m_convertSell) > 0)
           {
            if(buy)
               m_convertBuy--;
            else
               m_convertSell--;
            int other = buy ? m_wantS : m_wantB, mine = buy ? m_wantB : m_wantS;
            if(SideMode() && m_sideState[buy ? 0 : 1] != GS_SIDE_RUN)
               continue;   // lệnh cũ của phía đang đóng/chờ lỡ khớp: không đổi lệnh chờ của phía kia
            // phía kia đang đóng/chờ (lệnh chờ của nó không còn được quản): không lấy lệnh của nó, phía này bớt một lệnh chờ
            bool convert = other > 0 && (!SideMode() || m_sideState[buy ? 1 : 0] == GS_SIDE_RUN);
            if(convert)
               other--;
            else
               mine = MathMax(0, mine - 1);
            m_wantB = buy ? mine : other;
            m_wantS = buy ? other : mine;
            Log("CONVERT", buy ? "SELL->BUY" : "BUY->SELL", 0, 0, 0, convert ? StringFormat("đổi 1 lệnh chờ phía ngược sang phía này: mua %d, bán %d lệnh chờ", m_wantB, m_wantS) :
                StringFormat("phía ngược hết lệnh chờ: mua %d, bán %d lệnh chờ", m_wantB, m_wantS));
           }
        }
     }

   // Lập kế hoạch một phía. Bậc mong muốn: kiểu 1 là m_want bậc liền nhau từ FrontK; kiểu 2 là ClipWant() bậc gần giá nhất
   // phía trước giá, bỏ bậc đang có vị thế. Bậc đã có lệnh chờ đúng giá + đúng chốt lời (kể cả đang dời tới / đang đặt) là
   // xong; bậc trống mà giá đã chạy qua thì bỏ qua; còn lại là bậc thiếu (gần giá trước). Lệnh chờ không nằm trên bậc mong
   // muốn là lệnh thừa, xếp gần giá trước.
   void              Plan(const bool buy, const MqlTick &q, double &miss[], int &spare[]) const
     {
      ArrayResize(miss, 0, 32);
      ArrayResize(spare, 0, 32);
      if(SideMode() && m_sideState[buy ? 0 : 1] != GS_SIDE_RUN)
         return;   // phía đang đóng / chờ rải lại: không đụng lưới phía này
      int stops = buy ? m_book.buy_stops : m_book.sell_stops;
      bool used[];
      ArrayResize(used, stops);
      if(stops > 0)
         ArrayInitialize(used, false);
      double minDist = m_broker.MinDistance(), half = m_broker.Tick() / 2;
      // lệnh chờ trùng bậc với vị thế cùng phía (kiểu 1: ở/sau vị thế xa nhất) là lệnh vừa khớp mà sàn chưa xóa: bỏ qua
      for(int i = 0; i < stops; i++)
        {
         double p = buy ? m_book.buy_stop_price[i] : m_book.sell_stop_price[i];
         if(Clip() ? HasPositionAt(buy, PosK(buy, p)) :
            (buy ? m_book.buys > 0 && p <= m_book.top_buy + half : m_book.sells > 0 && p >= m_book.low_sell - half))
            used[i] = true;
        }
      int want = Clip() ? ClipWant(buy) : buy ? m_wantB : m_wantS;
      int k = Clip() ? PriceK(buy, q) : FrontK(buy);
      for(int n = 0, guard = 0; n < want && guard < 4000; k++, guard++)
        {
         if(Clip() && HasPositionAt(buy, k))
            continue;
         double level = buy ? BuyLevel(k) : SellLevel(k);
         int hit = -1;
         for(int i = 0; i < stops && hit < 0; i++)
            if(!used[i] && MathAbs((buy ? m_book.buy_stop_price[i] : m_book.sell_stop_price[i]) - level) < half &&
               MathAbs((buy ? m_book.buy_stop_tp[i] : m_book.sell_stop_tp[i]) - OrderTp(buy, level)) < half)
               hit = i;
         if(hit >= 0)
           {
            used[hit] = true;
            n++;
            continue;
           }
         if(m_broker.Placing(buy, level))
           {
            n++;
            continue;
           }
         if(buy ? level <= q.ask + minDist : level >= q.bid - minDist)
            continue;   // bậc trống mà giá đã chạy qua / sát giá quá: không đặt được
         int m = ArraySize(miss);
         ArrayResize(miss, m + 1, 32);
         miss[m] = level;
         n++;
        }
      double ref = buy ? q.ask : q.bid;
      for(int i = 0; i < stops; i++)
        {
         if(used[i])
            continue;
         double d = MathAbs((buy ? m_book.buy_stop_price[i] : m_book.sell_stop_price[i]) - ref);
         int m = ArraySize(spare);
         ArrayResize(spare, m + 1, 32);
         int j = m;
         while(j > 0 && MathAbs((buy ? m_book.buy_stop_price[spare[j - 1]] : m_book.sell_stop_price[spare[j - 1]]) - ref) > d)
           {
            spare[j] = spare[j - 1];
            j--;
           }
         spare[j] = i;
        }
     }

   // Số yêu cầu cần để đưa lưới trên sàn về đúng lưới mong muốn
   int               PlanCost(const MqlTick &q) const
     {
      double missB[], missS[];
      int spareB[], spareS[];
      Plan(true, q, missB, spareB);
      Plan(false, q, missS, spareS);
      int nb = ArraySize(missB), ns = ArraySize(missS);
      return nb + ns + MathMax(0, ArraySize(spareB) - nb) + MathMax(0, ArraySize(spareS) - ns);
     }

   // Đưa lưới trên sàn về đúng lưới mong muốn bằng ít yêu cầu nhất, gần giá làm trước: bậc thiếu thì dời lệnh thừa cùng phía
   // gần giá nhất tới (một yêu cầu), hết lệnh thừa thì đặt mới; lệnh thừa còn lại thì xóa (chỉ khi cả hai phía đã đủ bậc, để
   // lưới không teo dần lúc hạn mức chật). seeding = true: rải lưới mới, đã kiểm hạn mức cho cả lượt nên gửi hết một lần.
   void              Maintain(const MqlTick &q, const bool seeding)
     {
      if(!CanTrade() || Throttled() || GsNowMs() < m_guardMs || m_spreadHold || !MoneyOk(q))
         return;
      int open = m_book.buys + m_book.sells;
      double missB[], missS[];
      int spareB[], spareS[];
      Plan(true, q, missB, spareB);
      Plan(false, q, missS, spareS);
      int nb = ArraySize(missB), ns = ArraySize(missS), ub = 0, us = 0, moves = 0, places = 0, deletes = 0, doneB = 0, doneS = 0;
      int endB = ArraySize(spareB), endS = ArraySize(spareS);   // lệnh thừa đã xóa trước được cắt khỏi đuôi
      bool stop = false;
      // Kiểu 1, đổi lệnh chờ phía ngược sang phía thuận (luật 2): xóa lệnh thừa xa nhất phía ngược TRƯỚC rồi mới đặt lệnh mới,
      // để tổng vị thế + lệnh chờ không lúc nào vượt max_orders. Cả cặp phải đủ hạn mức, không thì để nhịp sau.
      if(!Clip() && !seeding)
         for(int side = 0; side < 2 && !stop; side++)
           {
            bool buy = side == 0;
            int place = MathMax(0, (buy ? nb : ns) - (buy ? endB : endS));   // bậc thiếu phía này mà không có lệnh để dời
            int surplus = buy ? MathMax(0, endS - ns) : MathMax(0, endB - nb);   // lệnh thừa phía kia
            for(int k = 0; k < MathMin(place, surplus) && !stop; k++)
              {
               if(Throttled() || !BudgetOk(open + 2))
                 {
                  stop = true;
                  break;
                 }
               int i = buy ? spareS[endS - 1] : spareB[endB - 1];
               if(!m_broker.DeleteAsync(buy ? m_book.sell_stop_ticket[i] : m_book.buy_stop_ticket[i]))
                 {
                  Refused("DELETE_FAIL", buy ? "SELL" : "BUY", buy ? m_book.sell_stop_price[i] : m_book.buy_stop_price[i], 0);
                  stop = true;
                  break;
                 }
               if(buy)
                  endS--;
               else
                  endB--;
               deletes++;
              }
           }
      for(int j = 0; j < MathMax(nb, ns) && !stop; j++)
         for(int side = 0; side < 2 && !stop; side++)
           {
            bool buy = side == 0;
            if(j >= (buy ? nb : ns))
               continue;
            if(Throttled() || (!seeding && !BudgetOk(open + 1)))
              {
               stop = true;
               break;
              }
            double level = buy ? missB[j] : missS[j];
            double sl = buy ? level - m_cfg.trail : level + m_cfg.trail;
            double tp = OrderTp(buy, level);
            if(buy ? ub < endB : us < endS)
              {
               int i = buy ? spareB[ub++] : spareS[us++];
               if(!m_broker.MoveAsync(buy ? m_book.buy_stop_ticket[i] : m_book.sell_stop_ticket[i], level, sl, tp))
                 {
                  Refused("MOVE_FAIL", buy ? "BUY" : "SELL", level, sl);
                  stop = true;
                  break;
                 }
               moves++;
              }
            else
              {
               if(!m_broker.PlaceStopAsync(buy, level, sl, tp, StringFormat("GS3 c%I64d %s%d", m_cycle, buy ? "B" : "S", PosK(buy, level))))
                 {
                  Refused("PLACE_FAIL", buy ? "BUY" : "SELL", level, sl);
                  stop = true;
                  break;
                 }
               places++;
              }
            if(buy)
               doneB++;
            else
               doneS++;
           }
      if(!stop && doneB == nb && doneS == ns)
         for(int side = 0; side < 2 && !stop; side++)
           {
            bool buy = side == 0;
            for(int x = buy ? ub : us; x < (buy ? endB : endS) && !stop; x++)
              {
               if(Throttled() || (!seeding && !BudgetOk(open + 1)))
                 {
                  stop = true;
                  break;
                 }
               int i = buy ? spareB[x] : spareS[x];
               if(!m_broker.DeleteAsync(buy ? m_book.buy_stop_ticket[i] : m_book.sell_stop_ticket[i]))
                 {
                  Refused("DELETE_FAIL", buy ? "BUY" : "SELL", buy ? m_book.buy_stop_price[i] : m_book.sell_stop_price[i], 0);
                  stop = true;
                  break;
                 }
               deletes++;
              }
           }
      if(moves + places + deletes > 0)
         Log("LADDER", "", 0, q.bid, 0, StringFormat("dời %d, đặt %d, xóa %d | thiếu mua %d bán %d | yêu cầu 60s=%d 30p=%d",
                                                    moves, places, deletes, nb, ns, m_broker.RequestsSince(60000), m_broker.RequestsSince(1800000)));
     }

   // Xóa mọi lệnh chờ của bot (không qua bộ hãm: xóa là để an toàn, như đóng lệnh). Sàn đang báo giới hạn thì chờ; lệnh nào
   // bị từ chối thì tự nghỉ rồi mới gửi lại (CGsBroker), không gửi dồn mỗi nhịp.
   void              WipeStops()
     {
      if(!CanTrade() || Limited())
         return;
      for(int i = 0; i < m_book.buy_stops; i++)
         if(!m_broker.DeleteAsync(m_book.buy_stop_ticket[i]))
           {
            Refused("DELETE_FAIL", "BUY", m_book.buy_stop_price[i], 0);
            return;
           }
      for(int i = 0; i < m_book.sell_stops; i++)
         if(!m_broker.DeleteAsync(m_book.sell_stop_ticket[i]))
           {
            Refused("DELETE_FAIL", "SELL", m_book.sell_stop_price[i], 0);
            return;
           }
     }

   // Kiểu 1, đang đóng hết: xóa ngay các lệnh chờ cũ sát giá (trong một bậc), vì giá lắc trong lúc chờ đóng có thể khớp chúng
   // thành vị thế lỗ; lệnh xa hơn để dời sang lưới mới
   void              FenceStops(const MqlTick &q)
     {
      if(!CanTrade() || Limited())
         return;
      double reach = m_cfg.step + m_broker.MinDistance();
      for(int i = 0; i < m_book.buy_stops; i++)
         if(m_book.buy_stop_price[i] <= q.ask + reach && !m_broker.DeleteAsync(m_book.buy_stop_ticket[i]))
            return;
      for(int i = 0; i < m_book.sell_stops; i++)
         if(m_book.sell_stop_price[i] >= q.bid - reach && !m_broker.DeleteAsync(m_book.sell_stop_ticket[i]))
            return;
     }

   // Kiểu 1: không rải lại đủ lưới được (chênh lệch giãn, thiếu ký quỹ, thiếu hạn mức, sàn báo giới hạn): xóa sạch lưới cũ và
   // nghỉ phẳng, không để lưới cũ nằm chờ khớp
   void              Park(const MqlTick &q, const string why)
     {
      if(!m_paused)
         Log("PAUSE", "", 0, q.bid, 0, why + ": xóa sạch lệnh chờ cũ, nghỉ");
      m_paused = true;
      m_pauseWaitMs = BudgetWaitMs(m_cfg.max_orders);
      if(m_book.buy_stops + m_book.sell_stops > 0 && GsNowMs() >= m_parkMs)
        {
         WipeStops();
         m_parkMs = GsNowMs() + (Limited() ? 10000 : 2000);
        }
     }

   // Lệnh chờ của bot biến mất mà bot không xóa: thường là vừa khớp nhưng vị thế chưa hiện. Chưa sửa lưới 0,5 giây (hoặc tới
   // khi thấy lệnh khớp) để khỏi đặt lại đúng bậc vừa khớp.
   void              DetectVanished()
     {
      int n = ArraySize(m_prevStops);
      for(int j = 0; j < n; j++)
        {
         bool seen = false;
         for(int i = 0; i < m_book.buy_stops && !seen; i++)
            seen = m_book.buy_stop_ticket[i] == m_prevStops[j];
         for(int i = 0; i < m_book.sell_stops && !seen; i++)
            seen = m_book.sell_stop_ticket[i] == m_prevStops[j];
         for(int i = 0; i < m_book.buys && !seen; i++)   // đã thành vị thế (số vị thế = số lệnh chờ đã khớp): không cần chờ
            seen = m_book.buy_ticket[i] == m_prevStops[j];
         for(int i = 0; i < m_book.sells && !seen; i++)
            seen = m_book.sell_ticket[i] == m_prevStops[j];
         if(!seen && !m_broker.Deleting(m_prevStops[j]))
           {
            m_guardMs = GsNowMs() + 500;
            break;
           }
        }
      ArrayResize(m_prevStops, m_book.buy_stops + m_book.sell_stops, 32);
      for(int i = 0; i < m_book.buy_stops; i++)
         m_prevStops[i] = m_book.buy_stop_ticket[i];
      for(int i = 0; i < m_book.sell_stops; i++)
         m_prevStops[m_book.buy_stops + i] = m_book.sell_stop_ticket[i];
     }

   // Đủ tiền ký quỹ cho thêm vị thế không (giữ dư gấp 3 lần ký quỹ một lệnh)? Hết tiền thì thôi đặt lệnh mới, không gửi lặp.
   bool              MoneyOk(const MqlTick &q) const
     {
      double margin = 0.0;
      if(!OrderCalcMargin(ORDER_TYPE_BUY, m_cfg.symbol, m_cfg.lot, q.ask, margin))
         return true;
      return AccountInfoDouble(ACCOUNT_MARGIN_FREE) > 3.0 * margin && AccountInfoDouble(ACCOUNT_EQUITY) > 0.0;
     }

   // Chênh lệch mua-bán rộng bằng khoảng dừng lỗ (giờ chuyển ngày, tin lớn): lệnh vừa khớp sẽ dính dừng lỗ ngay, không rải/sửa lưới
   double            SpreadLimit() const { return m_cfg.max_spread > 0 ? m_cfg.max_spread : m_cfg.trail; }
   bool              SpreadWide(const MqlTick &q) const { return q.ask - q.bid >= SpreadLimit() - m_broker.Tick() / 2; }

   // Chênh lệch giãn tới mức dừng lỗ: rút hết lệnh chờ (khớp lúc này là dính dừng lỗ ngay) và chỉ đặt lại khi chênh lệch đã về
   // dưới 3/4 mức đó liền 2 giây (không đặt/xóa lặp lại lúc chênh lệch nhấp nhô)
   void              UpdateSpreadHold(const MqlTick &q)
     {
      ulong now = GsNowMs();
      if(SpreadWide(q))
        {
         if(!m_spreadHold)
            Log("SPREAD_HOLD", "", 0, q.bid, 0, StringFormat("chênh lệch %.3f: rút hết lệnh chờ, chờ ổn định", q.ask - q.bid));
         m_spreadHold = true;
         m_spreadOkMs = 0;
        }
      else
         if(m_spreadHold)
           {
            if(q.ask - q.bid <= SpreadLimit() * 0.75)
              {
               if(m_spreadOkMs == 0)
                  m_spreadOkMs = now;
               if(now - m_spreadOkMs >= 2000)
                 {
                  m_spreadHold = false;
                  Log("SPREAD_OK", "", 0, q.bid, 0, "chênh lệch đã ổn định: đặt lại lệnh chờ");
                 }
              }
            else
               m_spreadOkMs = 0;
           }
      if(m_spreadHold && m_book.buy_stops + m_book.sell_stops > 0 && now >= m_parkMs)
        {
         WipeStops();
         m_parkMs = now + (Limited() ? 10000 : 2000);
        }
     }

   // Đặt lại các số liệu riêng của một vòng
   void              StartCycleState()
     {
      m_start = TimeCurrent();
      m_startBalance = AccountInfoDouble(ACCOUNT_BALANCE);
      m_bestBid = 0.0;
      m_bestAsk = 0.0;
      m_slBuy = 0.0;
      m_slSell = 0.0;
      m_prevBuys = m_book.buys;
      m_prevSells = m_book.sells;
      m_convertBuy = 0;
      m_convertSell = 0;
      m_buyFills = 0;
      m_sellFills = 0;
      m_maxOpen = 0;
      m_worstFloat = 0.0;
      m_basketPeak = 0.0;
      m_reason = "";
      m_closedOutside = false;
      m_wipe = false;
      m_cycPrice = 0.0;
      m_cycComm = 0.0;
      m_cycSlip = 0.0;
      m_cycSpread = 0.0;
      m_reqAtStart = m_broker.requests;
      ArrayResize(m_cyclePos, 0);
     }

   // Rải lưới vòng mới quanh giá hiện tại. Kiểu 1: chỉ khi đủ hạn mức dời/đặt cả lưới trong một lượt; không đủ thì xóa sạch
   // lệnh chờ và nghỉ. Kiểu 2: đặt gốc lưới, phần còn lại do Maintain làm dần.
   void              Seed(const MqlTick &q)
     {
      if(m_spreadHold || !MoneyOk(q))
        {
         if(!Clip())
            Park(q, m_spreadHold ? "chênh lệch giá giãn" : "thiếu ký quỹ");
         return;
        }
      m_anchorAsk = q.ask;
      m_anchorBid = q.bid;
      m_tpBuy = 0.0;
      m_tpSell = 0.0;
      if(!Clip() && m_cfg.use_tp)
        {
         m_tpBuy = m_levels.NearestAbove(BuyLevel(1) + m_cfg.tp_min_dist);
         m_tpSell = m_levels.NearestBelow(SellLevel(1) - m_cfg.tp_min_dist);
        }
      m_wantB = m_cfg.max_orders / 2;
      m_wantS = m_cfg.max_orders / 2;
      if(!Clip())
        {
         int cost = PlanCost(q);
         bool ok = m_broker.RequestsSince(60000) + cost <= m_cfg.max_req_1m &&
                   m_broker.RequestsSince(1800000) + cost + m_cfg.seed_reserve <= m_cfg.max_req_30m;
         if(!ok)
           {
            Park(q, StringFormat("thiếu hạn mức rải lại đủ lưới (cần %d yêu cầu, đã gửi 60s=%d 30p=%d)",
                                 cost, m_broker.RequestsSince(60000), m_broker.RequestsSince(1800000)));
            return;
           }
        }
      m_paused = false;
      m_cycle++;
      StartCycleState();
      m_phase = GS_RUNNING;
      for(int s = 0; s < 2; s++)
        {
         m_sideState[s] = GS_SIDE_RUN;
         m_sideCycle[s] = m_cycle;
         SideReset(s);
        }
      SaveState(true);
      Log("CYCLE_START", "", 0, q.bid, 0, StringFormat("ask=%.3f mua %d lệnh từ %.3f, bán %d lệnh từ %.3f, chốt lời mua %s bán %s, yêu cầu 60s=%d 30p=%d",
                                                     q.ask, m_wantB, BuyLevel(1), m_wantS, SellLevel(1), m_tpBuy > 0 ? DoubleToString(m_tpBuy, 3) : "-",
                                                     m_tpSell > 0 ? DoubleToString(m_tpSell, 3) : "-", m_broker.RequestsSince(60000), m_broker.RequestsSince(1800000)));
      Maintain(q, !Clip());
     }

   // Số lệnh chờ mong muốn khi nhận lại lệnh đang có lúc khởi động lại: giữ nguyên số lệnh chờ mỗi phía, không vượt max_orders
   void              WantFromBook()
     {
      m_wantB = m_book.buy_stops;
      m_wantS = m_book.sell_stops;
      int over = m_book.buys + m_book.sells + m_wantB + m_wantS - m_cfg.max_orders;
      while(over > 0 && (m_wantB > 0 || m_wantS > 0))
        {
         if(m_wantB >= m_wantS)
            m_wantB--;
         else
            m_wantS--;
         over--;
        }
     }

   // Kiểu 1: đẩy dừng lỗ chung lên sàn cho mọi lệnh cùng phía khi nó đã đi thêm >= sl_push_step và còn hạn mức
   void              PushSl(const MqlTick &q)
     {
      double minDist = m_broker.MinDistance();
      double half = m_broker.Tick() / 2;
      int open = m_book.buys + m_book.sells;
      bool pushBuy = false, pushSell = false;
      int need = 0;
      for(int i = 0; i < m_book.buys && (!SideMode() || m_sideState[0] == GS_SIDE_RUN); i++)
         if(m_slBuy > 0 && m_book.buy_sl[i] < m_slBuy - m_cfg.sl_push_step + half && m_slBuy < q.bid - minDist)
            pushBuy = true;
      for(int i = 0; i < m_book.sells && (!SideMode() || m_sideState[1] == GS_SIDE_RUN); i++)
         if(m_slSell > 0 && (m_book.sell_sl[i] == 0.0 || m_book.sell_sl[i] > m_slSell + m_cfg.sl_push_step - half) && m_slSell > q.ask + minDist)
            pushSell = true;
      if(pushBuy)
         for(int i = 0; i < m_book.buys; i++)
            if(m_book.buy_sl[i] < m_slBuy - half)
               need++;
      if(pushSell)
         for(int i = 0; i < m_book.sells; i++)
            if(m_book.sell_sl[i] == 0.0 || m_book.sell_sl[i] > m_slSell + half)
               need++;
      if(need == 0 || !BudgetOk(need + open + 2))
         return;
      if(pushBuy)
         for(int i = 0; i < m_book.buys; i++)
            if(m_book.buy_sl[i] < m_slBuy - half && !m_broker.SetSlAsync(m_book.buy_ticket[i], m_slBuy, m_book.buy_tp[i]))
               Log("SL_MODIFY_FAIL", "BUY", m_book.buy_ticket[i], 0, m_slBuy, m_broker.error);
      if(pushSell)
         for(int i = 0; i < m_book.sells; i++)
            if((m_book.sell_sl[i] == 0.0 || m_book.sell_sl[i] > m_slSell + half) &&
               !m_broker.SetSlAsync(m_book.sell_ticket[i], m_slSell, m_book.sell_tp[i]))
               Log("SL_MODIFY_FAIL", "SELL", m_book.sell_ticket[i], 0, m_slSell, m_broker.error);
     }

   // Kiểu 1: khóa lời cả rổ (nếu bật): lời cả vòng tụt quá mức thì chốt hết
   bool              BasketHit(const MqlTick &q)
     {
      if(m_cfg.basket_lock > 0 && !SideMode() && m_book.buys + m_book.sells > 0)
        {
         double now = m_book.float_pnl + m_cycPrice + m_cycComm;   // lời/lỗ cả vòng tới lúc này, đã trừ phí
         if(now > m_basketPeak)
            m_basketPeak = now;
         if(m_basketPeak >= m_cfg.basket_lock && now <= m_basketPeak * m_cfg.basket_keep)
           {
            m_reason = "CHOT_LOI_RO";
            Log("BASKET_LOCK", "", 0, q.bid, 0, StringFormat("lời cả rổ cao nhất %.2f, còn %.2f: chốt hết", m_basketPeak, now));
            return true;
           }
        }
      return false;
     }

   // Kiểu 1: kéo dừng lỗ chung (luật 3) của một phía; true nếu giá chạm dừng lỗ hoặc chốt lời của phía đó (m_reason ghi lý do)
   bool              Trail(const MqlTick &q) { return BasketHit(q) || TrailSide(true, q) || TrailSide(false, q); }

   bool              TrailSide(const bool buy, const MqlTick &q)
     {
      double half = m_broker.Tick() / 2;
      if(buy && m_book.buys > 0)
        {
         m_bestBid = m_bestBid == 0.0 ? q.bid : MathMax(m_bestBid, q.bid);
         double t = m_broker.Norm(m_bestBid - m_cfg.trail);
         string why = "cách giá tốt nhất";
         if(m_cfg.be_trigger > 0 && q.bid >= m_book.top_buy + m_cfg.be_trigger - half && m_broker.Norm(m_book.top_buy) > t + half)
           {
            t = m_broker.Norm(m_book.top_buy);
            why = "hòa lệnh mới nhất";
           }
         if(m_cfg.lock_start > 0 && m_bestBid >= m_book.top_buy + m_cfg.lock_start - half)
           {
            double lk = m_broker.Norm(MathMax(m_book.top_buy + m_cfg.lock_keep, m_bestBid - m_cfg.lock_trail));
            if(lk > t + half)
              {
               t = lk;
               why = "khóa lời lệnh mới nhất";
              }
           }
         for(int i = 0; i < m_book.buys; i++)
            if(m_book.buy_sl[i] > t + half)
              {
               t = m_book.buy_sl[i];
               why = "theo dừng lỗ lệnh vừa khớp";
              }
         if(t > m_slBuy + half)
           {
            if(m_slBuy == 0.0 || t >= m_slBuy + m_cfg.sl_push_step - half)
               Log("SL_MOVE", "BUY", 0, q.bid, t, StringFormat("%s; positions=%d top=%.3f", why, m_book.buys, m_book.top_buy));
            m_slBuy = t;
            m_stateDirty = true;
           }
         if(q.bid <= m_slBuy)
           {
            m_reason = "SL_MUA";
            return true;
           }
         if(m_tpBuy > 0.0 && q.bid >= m_tpBuy)
           {
            m_reason = "TP_MUA";
            return true;
           }
        }
      if(!buy && m_book.sells > 0)
        {
         m_bestAsk = m_bestAsk == 0.0 ? q.ask : MathMin(m_bestAsk, q.ask);
         double t = m_broker.Norm(m_bestAsk + m_cfg.trail);
         string why = "cách giá tốt nhất";
         if(m_cfg.be_trigger > 0 && q.ask <= m_book.low_sell - m_cfg.be_trigger + half && m_broker.Norm(m_book.low_sell) < t - half)
           {
            t = m_broker.Norm(m_book.low_sell);
            why = "hòa lệnh mới nhất";
           }
         if(m_cfg.lock_start > 0 && m_bestAsk <= m_book.low_sell - m_cfg.lock_start + half)
           {
            double lk = m_broker.Norm(MathMin(m_book.low_sell - m_cfg.lock_keep, m_bestAsk + m_cfg.lock_trail));
            if(lk < t - half)
              {
               t = lk;
               why = "khóa lời lệnh mới nhất";
              }
           }
         for(int i = 0; i < m_book.sells; i++)
            if(m_book.sell_sl[i] > 0.0 && m_book.sell_sl[i] < t - half)
              {
               t = m_book.sell_sl[i];
               why = "theo dừng lỗ lệnh vừa khớp";
              }
         if(m_slSell == 0.0 || t < m_slSell - half)
           {
            if(m_slSell == 0.0 || t <= m_slSell - m_cfg.sl_push_step + half)
               Log("SL_MOVE", "SELL", 0, q.ask, t, StringFormat("%s; positions=%d low=%.3f", why, m_book.sells, m_book.low_sell));
            m_slSell = t;
            m_stateDirty = true;
           }
         if(q.ask >= m_slSell)
           {
            m_reason = "SL_BAN";
            return true;
           }
         if(m_tpSell > 0.0 && q.ask <= m_tpSell)
           {
            m_reason = "TP_BAN";
            return true;
           }
        }
      return false;
     }

   // Kiểu 2: dừng lỗ riêng từng vị thế (luật 2): bot kéo trong bộ nhớ, chạm thì đóng riêng vị thế đó; đẩy bản dự phòng lên sàn
   // khi lệch >= sl_push_step và còn hạn mức
   void              ClipManage(const MqlTick &q)
     {
      double half = m_broker.Tick() / 2, minDist = m_broker.MinDistance();
      int open = m_book.buys + m_book.sells;
      ulong tk[];
      double bs[], sl[];
      ArrayResize(tk, open);
      ArrayResize(bs, open);
      ArrayResize(sl, open);
      int need = 0;
      for(int j = 0; j < open; j++)
        {
         bool buy = j < m_book.buys;
         int i = buy ? j : j - m_book.buys;
         ulong t = buy ? m_book.buy_ticket[i] : m_book.sell_ticket[i];
         double entry = buy ? m_book.buy_open[i] : m_book.sell_open[i];
         double px = buy ? q.bid : q.ask;
         int at = -1;
         for(int x = 0; x < ArraySize(m_lpTicket) && at < 0; x++)
            if(m_lpTicket[x] == t)
               at = x;
         double best = at >= 0 ? m_lpBest[at] : px;
         double stop = at >= 0 ? m_lpSl[at] : 0.0;
         best = buy ? MathMax(best, px) : MathMin(best, px);
         double c = buy ? entry - m_cfg.trail : entry + m_cfg.trail;
         double gain = buy ? best - entry : entry - best;
         if(m_cfg.be_trigger > 0 && gain >= m_cfg.be_trigger - half)
            c = entry;
         if(m_cfg.lock_start > 0 && gain >= m_cfg.lock_start - half)
            c = buy ? MathMax(c, MathMax(entry + m_cfg.lock_keep, best - m_cfg.lock_trail)) :
                MathMin(c, MathMin(entry - m_cfg.lock_keep, best + m_cfg.lock_trail));
         double server = buy ? m_book.buy_sl[i] : m_book.sell_sl[i];
         if(server > 0)
            c = buy ? MathMax(c, server) : MathMin(c, server);
         c = m_broker.Norm(c);
         stop = stop == 0.0 ? c : buy ? MathMax(stop, c) : MathMin(stop, c);
         tk[j] = t;
         bs[j] = best;
         sl[j] = stop;
         if(buy ? q.bid <= stop : q.ask >= stop)
           {
            double raw = buy ? m_book.buy_sl_server[i] : m_book.sell_sl_server[i];
            bool serverHit = raw > 0 && (buy ? q.bid <= raw : q.ask >= raw);
            if(!serverHit && CanTrade())   // sàn chưa tự đóng: bot đóng ngay vị thế này
               if(!m_broker.CloseAsync(t))
                  Refused("CLOSE_FAIL", buy ? "BUY" : "SELL", 0, stop);
            continue;
           }
         if((buy ? stop - server : server - stop) >= m_cfg.sl_push_step - half && (buy ? stop < q.bid - minDist : stop > q.ask + minDist))
            need++;
        }
      ArraySwap(m_lpTicket, tk);
      ArraySwap(m_lpBest, bs);
      ArraySwap(m_lpSl, sl);
      if(need == 0 || !CanTrade() || Limited())
         return;
      // đẩy dần trong hạn mức (chừa đủ để đóng hết), lệnh lệch nhiều nhất trước; không đẩy kiểu "đủ hết hoặc không gì cả"
      int allow = MathMin(m_cfg.max_req_1m - m_broker.RequestsSince(60000), m_cfg.max_req_30m - m_broker.RequestsSince(1800000)) - open - 2;
      allow = MathMin(allow, m_cfg.max_req_1m / 2);
      for(int sent = 0; sent < allow; sent++)
        {
         int pick = -1;
         double lagMax = 0.0;
         for(int j = 0; j < open; j++)
           {
            bool buy = j < m_book.buys;
            int i = buy ? j : j - m_book.buys;
            double server = buy ? m_book.buy_sl[i] : m_book.sell_sl[i];
            double stop = m_lpSl[j];
            double lag = buy ? stop - server : server - stop;
            if(server == 0.0)
               lag = 1.0e6;
            if(lag >= m_cfg.sl_push_step - half && (buy ? stop < q.bid - minDist : stop > q.ask + minDist) && lag > lagMax &&
               !m_broker.SlPending(m_lpTicket[j], stop))
              {
               lagMax = lag;
               pick = j;
              }
           }
         if(pick < 0)
            break;
         bool buy = pick < m_book.buys;
         if(!m_broker.SetSlAsync(m_lpTicket[pick], m_lpSl[pick], 0.0))
           {
            Log("SL_MODIFY_FAIL", buy ? "BUY" : "SELL", m_lpTicket[pick], 0, m_lpSl[pick], m_broker.error);
            break;
           }
         int i = buy ? pick : pick - m_book.buys;   // coi như đã lên sàn trong lượt này để chọn lệnh kế tiếp
         if(buy)
            m_book.buy_sl[i] = m_lpSl[pick];
         else
            m_book.sell_sl[i] = m_lpSl[pick];
        }
     }

   void              StartClosing(const string reason, const bool wipe)
     {
      if(m_reason == "")
         m_reason = reason;
      m_wipe = m_wipe || wipe;
      if(m_phase != GS_CLOSING)
         m_closingMs = GsNowMs();
      m_phase = GS_CLOSING;
      Log("CLOSE_ALL", "", 0, 0, 0, StringFormat("reason=%s buys=%d sells=%d stops=%d sl_mua=%.3f sl_ban=%.3f", m_reason, m_book.buys, m_book.sells,
                                                 m_book.buy_stops + m_book.sell_stops, m_slBuy, m_slSell));
     }

   // Bắt đầu một vòng "dọn dẹp" khi đang nghỉ mà có vị thế (lệnh cũ lỡ khớp) hoặc hết giờ: đóng hết, có thể xóa luôn lệnh chờ
   void              Cleanup(const string reason, const bool wipe)
     {
      m_cycle++;
      StartCycleState();
      StartClosing(reason, wipe);
     }

   // ===== Kiểu 1, đóng từng phía (side_close) =====
   bool              SideMode() const { return !Clip() && m_cfg.side_close; }

   int               SidePosCount(const int s) const { return s == 0 ? ArraySize(m_sidePosB) : ArraySize(m_sidePosS); }
   bool              SidePosHas(const int s, const ulong pos) const
     {
      int n = SidePosCount(s);
      for(int i = 0; i < n; i++)
         if((s == 0 ? m_sidePosB[i] : m_sidePosS[i]) == pos)
            return true;
      return false;
     }
   void              SidePosAdd(const int s, const ulong pos)
     {
      if(SidePosHas(s, pos))
         return;
      if(s == 0)
        {
         int n = ArraySize(m_sidePosB);
         ArrayResize(m_sidePosB, n + 1, 32);
         m_sidePosB[n] = pos;
        }
      else
        {
         int n = ArraySize(m_sidePosS);
         ArrayResize(m_sidePosS, n + 1, 32);
         m_sidePosS[n] = pos;
        }
     }
   // bỏ một vị thế khỏi tập; true nếu nó có trong tập
   bool              SidePosRemove(const int s, const ulong pos)
     {
      int n = SidePosCount(s);
      for(int i = 0; i < n; i++)
         if((s == 0 ? m_sidePosB[i] : m_sidePosS[i]) == pos)
           {
            if(s == 0)
              {
               m_sidePosB[i] = m_sidePosB[n - 1];
               ArrayResize(m_sidePosB, n - 1, 32);
              }
            else
              {
               m_sidePosS[i] = m_sidePosS[n - 1];
               ArrayResize(m_sidePosS, n - 1, 32);
              }
            return true;
           }
      return false;
     }
   void              SidePosClear(const int s)
     {
      if(s == 0)
         ArrayResize(m_sidePosB, 0, 32);
      else
         ArrayResize(m_sidePosS, 0, 32);
     }
   void              SidePosFromBook()
     {
      SidePosClear(0);
      SidePosClear(1);
      for(int i = 0; i < m_book.buys; i++)
         SidePosAdd(0, m_book.buy_ticket[i]);
      for(int i = 0; i < m_book.sells; i++)
         SidePosAdd(1, m_book.sell_ticket[i]);
     }

   // Kiểu 1 đóng từng phía, khởi động lại: vị thế của phía này đã đóng lúc bot tắt?
   bool              ClosedSinceSide(const int s) const
     {
      if(!HistorySelect(m_sideStart[s], TimeCurrent() + 60))
         return false;
      for(int i = HistoryDealsTotal() - 1; i >= 0; i--)
        {
         ulong d = HistoryDealGetTicket(i);
         if(HistoryDealGetString(d, DEAL_SYMBOL) != m_cfg.symbol || HistoryDealGetInteger(d, DEAL_MAGIC) != m_cfg.magic ||
            HistoryDealGetInteger(d, DEAL_ENTRY) != DEAL_ENTRY_IN || (HistoryDealGetInteger(d, DEAL_TYPE) == DEAL_TYPE_BUY) != (s == 0))
            continue;
         if(!PositionSelectByTicket((ulong)HistoryDealGetInteger(d, DEAL_POSITION_ID)))
            return true;
        }
      return false;
     }

   void              SideReset(const int s)
     {
      m_sideStart[s] = TimeCurrent();
      m_sideReason[s] = "";
      m_sidePnl[s] = 0.0;
      m_sideComm[s] = 0.0;
      m_sideFills[s] = 0;
      m_sideOutside[s] = false;
      m_sideReq[s] = m_broker.requests;
      m_sidePaused[s] = false;
     }

   void              StartSideClosing(const int s, const string reason)
     {
      m_stateDirty = true;
      m_sideState[s] = GS_SIDE_CLOSING;
      m_sideReason[s] = reason;
      m_sideClosingMs[s] = GsNowMs();
      Log("CLOSE_SIDE", s == 0 ? "BUY" : "SELL", 0, 0, s == 0 ? m_slBuy : m_slSell,
          StringFormat("reason=%s positions=%d stops=%d | phía kia giữ nguyên: %d vị thế", reason, s == 0 ? m_book.buys : m_book.sells,
                       s == 0 ? m_book.buy_stops : m_book.sell_stops, s == 0 ? m_book.sells : m_book.buys));
     }

   // Đóng các vị thế của một phía; vị thế đã chạm dừng lỗ/chốt lời của chính nó trên sàn thì để sàn đóng trong 0,8 giây đầu.
   // Xóa luôn lệnh chờ cùng phía sát giá (trong một bậc) để giá lắc lúc đang đóng không khớp thêm lệnh lỗ.
   void              CloseSide(const bool buy, const MqlTick &q)
     {
      int s = buy ? 0 : 1;
      bool wait = GsNowMs() - m_sideClosingMs[s] < 800;
      int n = buy ? m_book.buys : m_book.sells;
      for(int i = 0; i < n; i++)
        {
         double slr = buy ? m_book.buy_sl_server[i] : m_book.sell_sl_server[i];
         double tpr = buy ? m_book.buy_tp[i] : m_book.sell_tp[i];
         bool server = buy ? ((slr > 0 && q.bid <= slr) || (tpr > 0 && q.bid >= tpr)) : ((slr > 0 && q.ask >= slr) || (tpr > 0 && q.ask <= tpr));
         if(!(wait && server) && !m_broker.CloseAsync(buy ? m_book.buy_ticket[i] : m_book.sell_ticket[i]))
            Refused("CLOSE_FAIL", buy ? "BUY" : "SELL", 0, 0);
        }
      if(!CanTrade() || Limited())
         return;
      double reach = m_cfg.step + m_broker.MinDistance();
      int k = buy ? m_book.buy_stops : m_book.sell_stops;
      for(int i = 0; i < k; i++)
        {
         double p = buy ? m_book.buy_stop_price[i] : m_book.sell_stop_price[i];
         if((buy ? p <= q.ask + reach : p >= q.bid - reach) && !m_broker.DeleteAsync(buy ? m_book.buy_stop_ticket[i] : m_book.sell_stop_ticket[i]))
            return;
        }
     }

   // Một phía đã đóng hết: ghi nhật ký vòng của phía đó, chờ rải lại
   void              FinishSide(const int s)
     {
      double pnl = m_sidePnl[s];
      long req = m_broker.requests - m_sideReq[s];
      m_cycles++;
      if(pnl > 0)
         m_wins++;
      m_sumPnl += pnl;
      m_journal.Cycle(m_sideCycle[s], m_sideStart[s], s == 0 ? m_anchorAsk : 0.0, s == 1 ? m_anchorBid : 0.0, m_cfg.step, (s == 0 ? "MUA:" : "BAN:") + m_sideReason[s],
                      s == 0 ? m_sideFills[s] : 0, s == 1 ? m_sideFills[s] : 0, 0, 0.0, pnl, req, pnl - m_sideComm[s], m_sideComm[s], 0.0, 0.0);
      Log("CYCLE_END", s == 0 ? "BUY" : "SELL", 0, 0, 0, StringFormat("reason=%s pnl=%.2f do_gia=%.2f phi=%.2f requests=%I64d (chỉ phía %s)", m_sideReason[s], pnl,
                                                                     pnl - m_sideComm[s], m_sideComm[s], req, s == 0 ? "mua" : "bán"));
      m_sideState[s] = GS_SIDE_WAIT;
      // mở cửa sổ đếm mới cho phía này (lệnh cũ lỡ khớp lúc chờ sẽ thành một vòng riêng, không cộng lại vòng vừa ghi)
      m_sidePnl[s] = 0.0;
      m_sideComm[s] = 0.0;
      m_sideFills[s] = 0;
      m_sideOutside[s] = false;
      m_sideReq[s] = m_broker.requests;
      m_sideStart[s] = TimeCurrent();
      if(s == 0)
        {
         m_bestBid = 0.0;
         m_slBuy = 0.0;
        }
      else
        {
         m_bestAsk = 0.0;
         m_slSell = 0.0;
        }
      m_stateDirty = true;
     }

   // Không rải lại được một phía (chênh lệch giãn, thiếu ký quỹ, thiếu hạn mức): xóa sạch lệnh chờ của phía đó, chờ
   void              ParkSide(const bool buy, const MqlTick &q, const string why)
     {
      int s = buy ? 0 : 1;
      if(!m_sidePaused[s])
         Log("PAUSE", buy ? "BUY" : "SELL", 0, q.bid, 0, why + StringFormat(": xóa lệnh chờ phía %s, chờ rải lại", buy ? "mua" : "bán"));
      m_sidePaused[s] = true;
      if(GsNowMs() < m_sideParkMs[s] || !CanTrade() || Limited())
         return;
      int k = buy ? m_book.buy_stops : m_book.sell_stops;
      for(int i = 0; i < k; i++)
         if(!m_broker.DeleteAsync(buy ? m_book.buy_stop_ticket[i] : m_book.sell_stop_ticket[i]))
            break;
      m_sideParkMs[s] = GsNowMs() + 2000;
     }

   // Rải lại riêng một phía quanh giá hiện tại (dời lệnh chờ cũ của phía đó về lưới mới); phía kia không đổi
   void              ReseedSide(const bool buy, const MqlTick &q)
     {
      int s = buy ? 0 : 1;
      if(m_spreadHold || !MoneyOk(q))
        {
         ParkSide(buy, q, m_spreadHold ? "chênh lệch giá giãn" : "thiếu ký quỹ");
         return;
        }
      int half = m_cfg.max_orders / 2;
      int otherTotal = buy ? m_book.sells + MathMax(m_wantS, m_book.sell_stops) : m_book.buys + MathMax(m_wantB, m_book.buy_stops);
      int want = MathMax(0, MathMin(half, m_cfg.max_orders - otherTotal));
      double oldAnchor = buy ? m_anchorAsk : m_anchorBid, oldTp = buy ? m_tpBuy : m_tpSell;
      int oldWant = buy ? m_wantB : m_wantS;
      if(buy)
        {
         m_anchorAsk = q.ask;
         m_tpBuy = m_cfg.use_tp ? m_levels.NearestAbove(BuyLevel(1) + m_cfg.tp_min_dist) : 0.0;
         m_wantB = want;
        }
      else
        {
         m_anchorBid = q.bid;
         m_tpSell = m_cfg.use_tp ? m_levels.NearestBelow(SellLevel(1) - m_cfg.tp_min_dist) : 0.0;
         m_wantS = want;
        }
      m_sideState[s] = GS_SIDE_RUN;   // tạm bật để tính số yêu cầu cần dời/đặt cho phía này
      int cost = PlanCost(q);
      bool ok = m_broker.RequestsSince(60000) + cost <= m_cfg.max_req_1m && m_broker.RequestsSince(1800000) + cost + m_cfg.seed_reserve <= m_cfg.max_req_30m;
      if(!ok)
        {
         m_sideState[s] = GS_SIDE_WAIT;
         if(buy)
           {
            m_anchorAsk = oldAnchor;
            m_tpBuy = oldTp;
            m_wantB = oldWant;
           }
         else
           {
            m_anchorBid = oldAnchor;
            m_tpSell = oldTp;
            m_wantS = oldWant;
           }
         ParkSide(buy, q, StringFormat("thiếu hạn mức rải lại phía %s (cần %d yêu cầu, đã gửi 60s=%d 30p=%d)", buy ? "mua" : "bán", cost,
                                       m_broker.RequestsSince(60000), m_broker.RequestsSince(1800000)));
         return;
        }
      m_cycle++;
      m_sideCycle[s] = m_cycle;
      SideReset(s);
      SaveState(true);
      Log("CYCLE_START", buy ? "BUY" : "SELL", 0, buy ? q.ask : q.bid, 0,
          StringFormat("rải lại phía %s: %d lệnh từ %.3f, chốt lời %s | phía kia giữ %d vị thế, %d lệnh chờ", buy ? "mua" : "bán", want,
                       buy ? BuyLevel(1) : SellLevel(1), (buy ? m_tpBuy : m_tpSell) > 0 ? DoubleToString(buy ? m_tpBuy : m_tpSell, 3) : "-",
                       buy ? m_book.sells : m_book.buys, buy ? m_book.sell_stops : m_book.buy_stops));
      Maintain(q, true);
     }

   // Một nhịp của kiểu 1 đóng từng phía
   void              RunSides(const MqlTick &q)
     {
      for(int s = 0; s < 2; s++)
        {
         bool buy = s == 0;
         int pos = buy ? m_book.buys : m_book.sells;
         int prev = buy ? m_prevBuys : m_prevSells;
         if(m_sideState[s] == GS_SIDE_RUN)
           {
            m_reason = "";
            if(m_sideOutside[s] || pos < prev)
               StartSideClosing(s, "VI_THE_DONG");
            else
               if(TrailSide(buy, q))
                  StartSideClosing(s, m_reason);
            m_reason = "";
           }
         else
            if(m_sideState[s] == GS_SIDE_WAIT && pos > 0)
               StartSideClosing(s, "LENH_CU_KHOP_KHI_CHO");
         if(m_sideState[s] == GS_SIDE_CLOSING)
           {
            // đợi báo đóng (deal) của mọi vị thế phía này về rồi mới chốt sổ; mất báo thì sau 3 giây vẫn chốt
            if(pos == 0 && (SidePosCount(s) == 0 || GsNowMs() - m_sideClosingMs[s] > 3000))
              {
               SidePosClear(s);
               FinishSide(s);
              }
            else
               if(CanTrade())
                  CloseSide(buy, q);
           }
        }
      // Phía đang chạy mà không còn vị thế, và tổng 20 lệnh còn chỗ cho phía này nhiều hơn số lệnh chờ nó đang có (lệnh chờ đã bị
      // đổi sang phía kia khi giá chạy một chiều): rải lại phía này quanh giá hiện tại, không để phía này "chết"
      int half = m_cfg.max_orders / 2;
      for(int s = 0; s < 2; s++)
        {
         bool buy = s == 0;
         if(m_sideState[s] != GS_SIDE_RUN || (buy ? m_book.buys : m_book.sells) > 0)
            continue;
         int otherTotal = buy ? m_book.sells + MathMax(m_wantS, m_book.sell_stops) : m_book.buys + MathMax(m_wantB, m_book.buy_stops);
         int room = MathMax(0, MathMin(half, m_cfg.max_orders - otherTotal));
         if(room > (buy ? m_wantB : m_wantS))
           {
            m_sideState[s] = GS_SIDE_WAIT;
            Log("REFILL_SIDE", buy ? "BUY" : "SELL", 0, buy ? q.ask : q.bid, 0, StringFormat("phía %s không còn vị thế, còn chỗ %d lệnh (đang có %d): rải lại quanh giá",
                                                                                           buy ? "mua" : "bán", room, buy ? m_wantB : m_wantS));
           }
        }
      for(int s = 0; s < 2; s++)
         if(m_sideState[s] == GS_SIDE_WAIT && CanTrade() && !Throttled() && GsNowMs() >= m_guardMs)
            ReseedSide(s == 0, q);
      ApplyFills();
      Maintain(q, false);
      if(CanTrade() && !Limited())
         PushSl(q);
     }

   // Gửi đóng mọi vị thế cùng lúc; vị thế mà giá đã chạm dừng lỗ/chốt lời của chính nó trên sàn thì để sàn tự đóng trong
   // 0,8 giây đầu (khỏi gửi trùng), quá thời gian đó bot tự đóng
   void              CloseAll(const MqlTick &q)
     {
      bool wait = GsNowMs() - m_closingMs < 800;
      for(int i = 0; i < m_book.buys; i++)
        {
         bool server = (m_book.buy_sl_server[i] > 0 && q.bid <= m_book.buy_sl_server[i]) || (m_book.buy_tp[i] > 0 && q.bid >= m_book.buy_tp[i]);
         if(!(wait && server) && !m_broker.CloseAsync(m_book.buy_ticket[i]))
            Refused("CLOSE_FAIL", "BUY", 0, 0);
        }
      for(int i = 0; i < m_book.sells; i++)
        {
         bool server = (m_book.sell_sl_server[i] > 0 && q.ask >= m_book.sell_sl_server[i]) || (m_book.sell_tp[i] > 0 && q.ask <= m_book.sell_tp[i]);
         if(!(wait && server) && !m_broker.CloseAsync(m_book.sell_ticket[i]))
            Refused("CLOSE_FAIL", "SELL", 0, 0);
        }
      if(m_wipe)
         WipeStops();
      else
         if(!Clip())
            FenceStops(q);
     }

   void              FinishCycle()
     {
      double pnl = SideMode() ? m_sidePnl[0] + m_sidePnl[1] : AccountInfoDouble(ACCOUNT_BALANCE) - m_startBalance;
      if(SideMode())
         for(int s = 0; s < 2; s++)
           {
            m_sidePnl[s] = 0.0;
            m_sideComm[s] = 0.0;
            SidePosClear(s);
           }
      long req = m_broker.requests - m_reqAtStart;
      m_cycles++;
      if(pnl > 0)
         m_wins++;
      m_sumPnl += pnl;
      m_sumSlip += m_cycSlip;
      m_sumSpread += m_cycSpread;
      m_journal.Cycle(m_cycle, m_start, m_anchorAsk, m_anchorBid, m_cfg.step, m_reason, m_buyFills, m_sellFills, m_maxOpen, m_worstFloat, pnl, req,
                      m_cycPrice, m_cycComm, m_cycSlip, m_cycSpread);
      Log("CYCLE_END", "", 0, 0, 0, StringFormat("reason=%s pnl=%.2f do_gia=%.2f phi=%.2f requests=%I64d", m_reason, pnl, m_cycPrice, m_cycComm, req));
      m_phase = GS_IDLE;
      m_reason = "";
      m_wipe = false;
      SaveState(false);
     }

   bool              CanTrade() const
     {
      if(!TerminalInfoInteger(TERMINAL_CONNECTED) || !TerminalInfoInteger(TERMINAL_TRADE_ALLOWED) || !MQLInfoInteger(MQL_TRADE_ALLOWED) ||
         AccountInfoDouble(ACCOUNT_BALANCE) <= 0)   // số dư 0 = tài khoản chưa đồng bộ xong
         return false;
      // sàn đã tắt quyền giao dịch tự động (gửi quá nhiều): không gửi gì nữa, gửi thêm chỉ làm khóa lâu hơn
      if(!MQLInfoInteger(MQL_TESTER) && !AccountInfoInteger(ACCOUNT_TRADE_EXPERT))
         return false;
      return SymbolInfoInteger(m_cfg.symbol, SYMBOL_TRADE_MODE) == SYMBOL_TRADE_MODE_FULL;
     }

   // Quyết định chạy tiếp hay dọn sạch, dựa trên lệnh đang có trên sàn. Chỉ gọi khi tài khoản đã đồng bộ.
   void              Begin()
     {
      m_begun = true;
      // Sàn đếm cả yêu cầu gửi trước khi bot khởi động lại: nạp lại số đã lưu theo từng phút, đúng tuổi của từng phút. Chưa có số
      // lưu thì ước lượng từ lịch sử lệnh của bot trong 30 phút qua (mỗi lệnh ~2 yêu cầu: đặt/dời + sửa/xóa/đóng).
      if(!MQLInfoInteger(MQL_TESTER))
        {
         int pre = 0;
         if(GlobalVariableCheck(GvKey("req_b00")) && GlobalVariableCheck(GvKey("req_time")))
           {
            // số đã lưu theo từng phút: nạp đúng tuổi của từng phút, phút đã quá 30 phút thì bỏ (không đẩy lùi giờ hết hạn)
            long elapsed = (long)(TimeLocal() - (datetime)GlobalVariableGet(GvKey("req_time")));
            for(int b = 0; b < 30 && elapsed >= 0; b++)
              {
               long ageMs = elapsed * 1000 + b * 60000 + 30000;
               int c = GlobalVariableCheck(GvKey(StringFormat("req_b%02d", b))) ? (int)GlobalVariableGet(GvKey(StringFormat("req_b%02d", b))) : 0;
               if(c > 0 && ageMs < 1800000)
                 {
                  m_broker.Preload(c, (ulong)ageMs);
                  pre += c;
                 }
              }
           }
         else
           {
            if(HistorySelect(TimeCurrent() - 1800, TimeCurrent() + 60))
              {
               for(int i = HistoryOrdersTotal() - 1; i >= 0; i--)
                 {
                  ulong o = HistoryOrderGetTicket(i);
                  if(HistoryOrderGetInteger(o, ORDER_MAGIC) == m_cfg.magic)
                     pre += 2;
                 }
               pre += 2 * (m_book.buy_stops + m_book.sell_stops + m_book.buys + m_book.sells);
              }
            if(pre > 0)
               m_broker.Preload(pre, 61000);
           }
         Log("GOVERNOR", "", 0, 0, 0, StringFormat("nạp sẵn %d yêu cầu đã gửi trong 30 phút qua (60 giây qua: %d)", pre, m_broker.RequestsSince(60000)));
        }
      if(!MQLInfoInteger(MQL_TESTER) && GlobalVariableCheck(GvKey("cycle")))
         m_cycle = (long)GlobalVariableGet(GvKey("cycle"));
      bool state = LoadState();
      bool finished = !MQLInfoInteger(MQL_TESTER) && GlobalVariableCheck(GvKey("phase")) && (int)GlobalVariableGet(GvKey("phase")) == GS_IDLE;
      if(Clip())
        {
         if(state && !finished)
           {
            m_phase = GS_RUNNING;   // kiểu 2 chạy liên tục: giữ gốc lưới cũ, quản lại vị thế đang mở
            Log("RESUME", "", 0, m_anchorAsk, 0, StringFormat("kiểu 2: buys=%d sells=%d stops=%d", m_book.buys, m_book.sells, m_book.buy_stops + m_book.sell_stops));
           }
         return;   // chưa có gốc lưới: Run rải lưới mới, lệnh chờ cũ được dời về, vị thế đang mở được quản như thường
        }
      if(m_book.buys + m_book.sells == 0)
         return;   // không có vị thế: rải lại lưới mới (dời lệnh chờ cũ) khi đủ hạn mức
      if(state && !finished)
        {
         m_phase = GS_RUNNING;
         m_prevBuys = m_book.buys;
         m_prevSells = m_book.sells;
         WantFromBook();
         Log("RESUME", "", 0, m_anchorAsk, 0, StringFormat("buys=%d sells=%d stops=%d", m_book.buys, m_book.sells, m_book.buy_stops + m_book.sell_stops));
         if(SideMode())
           {
            if(GlobalVariableCheck(GvKey("want_b")) && GlobalVariableCheck(GvKey("want_s")))
              {
               m_wantB = (int)GlobalVariableGet(GvKey("want_b"));
               m_wantS = (int)GlobalVariableGet(GvKey("want_s"));
               int over = m_book.buys + m_book.sells + m_wantB + m_wantS - m_cfg.max_orders;
               while(over > 0 && (m_wantB > 0 || m_wantS > 0))
                 {
                  if(m_wantB >= m_wantS)
                     m_wantB--;
                  else
                     m_wantS--;
                  over--;
                 }
              }
            SidePosFromBook();
            for(int s = 0; s < 2; s++)
              {
               m_sideCycle[s] = m_cycle;
               SideReset(s);
               string ks = GvKey(StringFormat("side_state%d", s)), kt = GvKey(StringFormat("side_start%d", s));
               m_sideState[s] = GlobalVariableCheck(ks) ? (int)GlobalVariableGet(ks) : GS_SIDE_RUN;
               m_sideStart[s] = GlobalVariableCheck(kt) ? (datetime)GlobalVariableGet(kt) : m_start;
               m_sideClosingMs[s] = GsNowMs();
               if(m_sideState[s] == GS_SIDE_RUN && (s == 0 ? m_book.buys : m_book.sells) > 0 && ClosedSinceSide(s))
                  StartSideClosing(s, "VI_THE_DONG_KHI_TAT_BOT");
              }
           }
         else
            if(ClosedSinceStart())
               StartClosing("VI_THE_DONG_KHI_TAT_BOT", false);
        }
      else
         Cleanup("KHOI_DONG_LAI_KHONG_RO_VONG", false);
     }

public:
   string            status;

                     CGsGrid() : m_journal(NULL), m_phase(GS_IDLE), m_cycle(0), m_start(0), m_startBalance(0), m_anchorAsk(0), m_anchorBid(0),
                     m_tpBuy(0), m_tpSell(0), m_bestBid(0), m_bestAsk(0), m_slBuy(0), m_slSell(0), m_wantB(0), m_wantS(0), m_prevBuys(0), m_prevSells(0),
                     m_convertBuy(0), m_convertSell(0), m_buyFills(0), m_sellFills(0), m_maxOpen(0), m_worstFloat(0), m_basketPeak(0), m_closedOutside(false),
                     m_wipe(false), m_paused(false), m_pauseWaitMs(0), m_parkMs(0), m_spreadHold(false), m_spreadOkMs(0), m_stateDirty(false), m_flushPending(false), m_guardMs(0), m_closingMs(0),
                     m_retryMs(0), m_limitMs(0), m_saveMs(0), m_reqAtStart(0), m_seenNext(0), m_exitsSl(0), m_exitsLock(0), m_cycPrice(0),
                     m_cycComm(0), m_cycSlip(0), m_cycSpread(0), m_sumPrice(0), m_sumComm(0), m_sumSlip(0), m_sumSpread(0), m_cycles(0), m_wins(0),
                     m_sumPnl(0), m_fills(0), m_begun(false)
     {
      ArrayInitialize(m_seenDeals, 0);
      m_reason = "";
      status = "";
      for(int s = 0; s < 2; s++)
        {
         m_sideState[s] = GS_SIDE_RUN;
         m_sideReason[s] = "";
         m_sideClosingMs[s] = 0;
         m_sideStart[s] = 0;
         m_sidePnl[s] = 0.0;
         m_sideComm[s] = 0.0;
         m_sideFills[s] = 0;
         m_sideOutside[s] = false;
         m_sideReq[s] = 0;
         m_sideCycle[s] = 0;
         m_sidePaused[s] = false;
         m_sideParkMs[s] = 0;
        }
     }

   bool              Start(const GsConfig &cfg, CGsJournal *log)
     {
      m_cfg = cfg;
      m_journal = log;
      m_levels.Init(cfg.symbol, cfg.pivot_wing, cfg.pivot_lookback);
      if(!m_broker.Init(cfg))
        {
         status = m_broker.error;
         return false;
        }
      return true;
     }

   // Gọi từ OnTradeTransaction: một vị thế của bot vừa khớp hoặc vừa đóng
   void              OnDeal(const ulong deal)
     {
      for(int i = 0; i < 64; i++)
         if(m_seenDeals[i] == deal)
            return;
      m_seenDeals[m_seenNext] = deal;
      m_seenNext = (m_seenNext + 1) % 64;
      if(!HistoryDealSelect(deal) || HistoryDealGetString(deal, DEAL_SYMBOL) != m_cfg.symbol)
         return;
      long entry = HistoryDealGetInteger(deal, DEAL_ENTRY);
      long type = HistoryDealGetInteger(deal, DEAL_TYPE);
      ulong pos = (ulong)HistoryDealGetInteger(deal, DEAL_POSITION_ID);
      bool current = false;
      for(int i = 0; i < ArraySize(m_cyclePos) && !current; i++)
         current = m_cyclePos[i] == pos;
      for(int i = 0; i < m_book.buys && !current; i++)
         current = m_book.buy_ticket[i] == pos;
      for(int i = 0; i < m_book.sells && !current; i++)
         current = m_book.sell_ticket[i] == pos;
      if(!current && HistoryDealGetInteger(deal, DEAL_MAGIC) != m_cfg.magic)
         return;
      string side = (type == DEAL_TYPE_BUY) == (entry == DEAL_ENTRY_IN) ? "BUY" : "SELL";
      long reason = HistoryDealGetInteger(deal, DEAL_REASON);
      double price = HistoryDealGetDouble(deal, DEAL_PRICE);
      double profit = HistoryDealGetDouble(deal, DEAL_PROFIT);
      double fees = HistoryDealGetDouble(deal, DEAL_COMMISSION) + HistoryDealGetDouble(deal, DEAL_FEE) + HistoryDealGetDouble(deal, DEAL_SWAP);
      m_sumPrice += profit;
      m_sumComm += fees;
      int ps = side == "BUY" ? 0 : 1;   // phía của vị thế
      bool late = false;   // báo đóng của vị thế thuộc vòng đã chốt sổ của phía này (tới trễ)
      if(entry == DEAL_ENTRY_IN)
        {
         if(SideMode())
            SidePosAdd(ps, pos);
         m_sidePnl[ps] += profit + fees;
         m_sideComm[ps] += fees;
         m_sideFills[ps]++;
        }
      else
         if(!SideMode() || SidePosRemove(ps, pos))
           {
            m_sidePnl[ps] += profit + fees;
            m_sideComm[ps] += fees;
            if(SideMode() && m_phase == GS_RUNNING && m_sideState[ps] == GS_SIDE_RUN && reason != DEAL_REASON_EXPERT)
               m_sideOutside[ps] = true;
           }
         else
           {
            late = true;
            m_sumPnl += profit + fees;   // đã ra khỏi vòng của phía: cộng thẳng vào tổng, không đụng vòng mới
           }
      if(current || entry == DEAL_ENTRY_IN)
        {
         m_cycPrice += profit;
         m_cycComm += fees;
        }
      if(entry == DEAL_ENTRY_IN)
        {
         int n = ArraySize(m_cyclePos);
         ArrayResize(m_cyclePos, n + 1, 64);
         m_cyclePos[n] = pos;
         // trượt giá so với giá đặt lệnh chờ
         ulong order = (ulong)HistoryDealGetInteger(deal, DEAL_ORDER);
         double slip = 0.0;
         if(HistoryOrderSelect(order))
           {
            double want = HistoryOrderGetDouble(order, ORDER_PRICE_OPEN);
            slip = (type == DEAL_TYPE_BUY ? price - want : want - price) * 100.0 * m_cfg.lot;
           }
         MqlTick q;
         double spread = 0.0;
         if(SymbolInfoTick(m_cfg.symbol, q))
            spread = (q.ask - q.bid) * 100.0 * m_cfg.lot;
         m_cycSpread += spread;
         m_cycSlip += slip;
         if(Clip())
           {
            m_sumSlip += slip;
            m_sumSpread += spread;
           }
         m_fills++;
         m_guardMs = 0;   // đã thấy lệnh khớp: sửa lưới được ngay
         bool countIt = !SideMode() || m_sideState[ps] == GS_SIDE_RUN;
         if(type == DEAL_TYPE_BUY)
           {
            m_buyFills++;
            if(countIt)
               m_convertBuy++;
           }
         else
           {
            m_sellFills++;
            if(countIt)
               m_convertSell++;
           }
         m_journal.Event(m_cycle, "FILL", side, pos, price, 0, HistoryDealGetDouble(deal, DEAL_VOLUME), profit + fees, StringFormat("trượt=%.2f USD", slip));
         return;
        }
      string why = reason == DEAL_REASON_SL ? "SL" : reason == DEAL_REASON_TP ? "TP" : reason == DEAL_REASON_SO ? "STOP_OUT" : reason == DEAL_REASON_EXPERT ? "EA" : "OTHER";
      m_journal.Event(m_cycle, "EXIT", side, pos, price, 0, HistoryDealGetDouble(deal, DEAL_VOLUME), profit + fees, late ? why + " (tới trễ)" : why);
      if(Clip())
        {
         if(profit + fees > 0)
            m_exitsLock++;
         else
            m_exitsSl++;
         return;
        }
      if(m_phase == GS_RUNNING && current && reason != DEAL_REASON_EXPERT)
        {
         m_closedOutside = true;
         if(m_reason == "")
            m_reason = "VI_THE_DONG_" + why;
        }
     }

   // Sàn trả lời một yêu cầu gửi không chờ: bị từ chối thì ghi lại và cho gửi lại ở lần chạy sau
   void              OnRequest(const MqlTradeRequest &request, const MqlTradeResult &result)
     {
      if(request.magic != (ulong)m_cfg.magic)
         return;
      if(result.retcode == TRADE_RETCODE_DONE || result.retcode == TRADE_RETCODE_PLACED || result.retcode == TRADE_RETCODE_DONE_PARTIAL)
        {
         if(request.action == TRADE_ACTION_SLTP)
            m_broker.Succeeded(request.position, GS_REQ_SL);
         if(request.action == TRADE_ACTION_MODIFY)
            m_broker.Succeeded(request.order, GS_REQ_MOVE);
         if(request.action == TRADE_ACTION_REMOVE)
            m_broker.Succeeded(request.order, GS_REQ_DELETE);
         if(request.action == TRADE_ACTION_DEAL && request.position > 0)
            m_broker.Succeeded(request.position, GS_REQ_CLOSE);
         return;
        }
      // đóng/xóa/sửa trúng lúc sàn đang tự đóng, hoặc lệnh đã không còn: không phải lỗi
      if((request.action == TRADE_ACTION_DEAL || request.action == TRADE_ACTION_REMOVE || request.action == TRADE_ACTION_SLTP ||
          request.action == TRADE_ACTION_MODIFY) &&
         (result.retcode == TRADE_RETCODE_FROZEN || result.retcode == TRADE_RETCODE_POSITION_CLOSED || result.retcode == TRADE_RETCODE_INVALID))
         return;
      string what = "";
      ulong ticket = request.position;
      bool blocked = CGsBroker::BlockedCode(result.retcode);
      if(request.action == TRADE_ACTION_SLTP)
        {
         m_broker.Rejected(request.position, GS_REQ_SL, blocked ? 2900 : 300);
         what = "SL_MODIFY_FAIL";
        }
      if(request.action == TRADE_ACTION_MODIFY)
        {
         m_broker.Rejected(request.order, GS_REQ_MOVE, blocked ? 2900 : 300);
         what = "MOVE_FAIL";
         ticket = request.order;
        }
      if(request.action == TRADE_ACTION_REMOVE)
        {
         m_broker.Rejected(request.order, GS_REQ_DELETE, blocked ? 2900 : 1000);
         what = "DELETE_FAIL";
         ticket = request.order;
        }
      if(request.action == TRADE_ACTION_PENDING)
        {
         m_broker.PlaceRejected(request.type == ORDER_TYPE_BUY_STOP, request.price);
         what = "PLACE_FAIL";
        }
      if(request.action == TRADE_ACTION_DEAL && request.position > 0)
        {
         m_broker.Rejected(request.position, GS_REQ_CLOSE, blocked ? 2900 : 400);   // đóng lại sau 0,4 giây, rồi lâu dần nếu vẫn bị từ chối
         what = "CLOSE_FAIL";
        }
      if(what != "")
        {
         Log(what, "", ticket, request.price, request.sl, IntegerToString(result.retcode) + " " + result.comment);
         m_broker.retcode = result.retcode;
         m_broker.error = IntegerToString(result.retcode) + " " + result.comment;
         if(blocked)
            m_limitMs = GsNowMs() + 30000;   // nghỉ gửi lệnh mới/sửa dừng lỗ/xóa; đóng lệnh vẫn gửi (nghỉ theo từng lệnh)
         else
            if(request.action == TRADE_ACTION_MODIFY || request.action == TRADE_ACTION_PENDING)
               m_retryMs = MathMax(m_retryMs, GsNowMs() + 300);   // giá vừa chạy qua bậc: lập lại lưới sau 0,3 giây
        }
     }

   // Xử lý một nhịp (giá mới, lệnh khớp/đóng, hoặc bộ hẹn giờ). active = false: ngoài giờ chạy (đóng hết, xóa lệnh chờ).
   void              Run(const bool active)
     {
      MqlTick q;
      if(!SymbolInfoTick(m_cfg.symbol, q) || q.bid <= 0 || q.ask <= 0)
        {
         status = "Chưa có giá";
         return;
        }
      m_broker.Prune();
      if(!m_broker.Snapshot(m_book))
        {
         status = "LỖI: quá nhiều lệnh, không đọc hết";
         return;
        }
      DetectVanished();
      if(!m_begun)
        {
         if(!CanTrade())
           {
            status = "CHỜ MT5 ĐỒNG BỘ TÀI KHOẢN";
            return;
           }
         Begin();
        }
      for(int i = 0; i < m_book.others && CanTrade() && !Limited(); i++)   // lệnh chờ loại khác (bản cũ để lại)
         if(!m_broker.DeleteAsync(m_book.other_ticket[i]))
            break;
      UpdateSpreadHold(q);
      int open = m_book.buys + m_book.sells;
      // đang nghỉ / chưa có vòng mà có vị thế (lệnh cũ lỡ khớp) hoặc hết giờ còn lệnh: dọn sạch, không chạy trên lưới cũ
      if(m_phase == GS_IDLE && (open > 0 || (!active && m_book.buy_stops + m_book.sell_stops > 0)))
        {
         if(!active)
            Cleanup("HET_GIO", true);
         else
            if(!Clip())
               Cleanup("LENH_CU_KHOP_KHI_NGHI", true);
        }
      if(m_phase == GS_RUNNING)
        {
         m_maxOpen = MathMax(m_maxOpen, open);
         m_worstFloat = MathMin(m_worstFloat, m_book.float_pnl);
         if(!active)
            StartClosing("HET_GIO", true);
         else
            if(Clip())
              {
               ClipManage(q);
               Maintain(q, false);
              }
            else
               if(SideMode())
                 {
                  if(BasketHit(q))
                     StartClosing(m_reason, false);
                  else
                     RunSides(q);
                 }
               else
               if(m_closedOutside || m_book.buys < m_prevBuys || m_book.sells < m_prevSells)
                  StartClosing("VI_THE_DONG", false);
               else
                  if(Trail(q))
                     StartClosing(m_reason, false);
                  else
                    {
                     ApplyFills();
                     Maintain(q, false);
                     if(CanTrade() && !Limited())
                        PushSl(q);
                    }
         m_prevBuys = m_book.buys;
         m_prevSells = m_book.sells;
        }
      if(m_phase == GS_CLOSING)
        {
         if(open == 0 && (!m_wipe || m_book.buy_stops + m_book.sell_stops == 0))
            FinishCycle();
         else
            if(CanTrade())   // đóng lệnh không chờ bộ hãm; lệnh bị từ chối tự nghỉ ngắn rồi gửi lại
               CloseAll(q);
        }
      if(m_phase == GS_IDLE && active && CanTrade() && !Clip() && Limited() && m_book.buy_stops + m_book.sell_stops > 0)
         Park(q, "sàn báo giới hạn");
      if(m_phase == GS_IDLE && active && CanTrade() && !Throttled() && GsNowMs() >= m_guardMs)
         Seed(q);
      if(m_stateDirty && GsNowMs() - m_saveMs >= 1000)
         SaveState(false);
      if(m_paused && m_phase == GS_IDLE)
         m_pauseWaitMs = BudgetWaitMs(m_cfg.max_orders);
      string sideTxt = "";
      if(SideMode() && m_phase == GS_RUNNING)
         for(int s = 0; s < 2; s++)
            sideTxt += StringFormat(" | phía %s: %s", s == 0 ? "mua" : "bán",
                                    m_sideState[s] == GS_SIDE_RUN ? "đang chạy" : m_sideState[s] == GS_SIDE_CLOSING ? "đang đóng (" + m_sideReason[s] + ")" :
                                    m_sidePaused[s] ? "tạm nghỉ, chờ rải lại" : "chờ rải lại");
      status = m_phase == GS_RUNNING ? (Clip() ? "ĐANG CHẠY (kiểu 2: giống clip)" : SideMode() ? "ĐANG CHẠY (đóng từng phía)" + sideTxt : "ĐANG CHẠY VÒNG") :
               m_phase == GS_CLOSING ? "ĐANG ĐÓNG HẾT (" + m_reason + ")" :
               !MQLInfoInteger(MQL_TESTER) && !AccountInfoInteger(ACCOUNT_TRADE_EXPERT) ? "SÀN ĐÃ TẮT QUYỀN GIAO DỊCH TỰ ĐỘNG: bot ngừng gửi lệnh, tự chạy lại khi sàn mở" :
               !active ? "NGOÀI GIỜ CHẠY" : m_spreadHold ? "CHÊNH LỆCH GIÁ GIÃN: đã rút lệnh chờ, chờ ổn định" : !MoneyOk(q) ? "KHÔNG ĐỦ TIỀN KÝ QUỸ, NGỪNG ĐẶT LỆNH" :
               m_paused ? StringFormat("TẠM NGHỈ: gần giới hạn yêu cầu gửi sàn, đã xóa sạch lệnh chờ, rải lại sau ~%d giây", (int)(m_pauseWaitMs / 1000) + 1) :
               Throttled() ? "SÀN TỪ CHỐI, CHỜ THỬ LẠI" : "CHỜ RẢI LƯỚI (sàn chưa cho giao dịch)";
     }

   // Bộ hẹn giờ: việc chậm (đọc nến tìm cản, lưu trạng thái) làm ở đây, ngoài lúc xử lý giá
   void              Housekeep()
     {
      m_levels.Refresh();
      if(m_stateDirty)
         SaveState(false);
      if(MQLInfoInteger(MQL_TESTER) || !m_begun)   // chưa đọc số đếm đã lưu thì không được ghi đè
         return;
      int buckets[];
      m_broker.MinuteBuckets(buckets);
      for(int b = 0; b < 30; b++)
         GlobalVariableSet(GvKey(StringFormat("req_b%02d", b)), (double)buckets[b]);
      GlobalVariableSet(GvKey("req_time"), (double)TimeLocal());
      if(m_flushPending)
        {
         GlobalVariablesFlush();
         m_flushPending = false;
        }
     }

   // Đường kẻ trên biểu đồ (0 = không vẽ)
   double            SharedSl(const bool buy) const { return m_phase == GS_IDLE || Clip() ? 0.0 : buy ? m_slBuy : m_slSell; }
   double            TakeProfit(const bool buy) const { return m_phase == GS_IDLE || Clip() ? 0.0 : buy ? m_tpBuy : m_tpSell; }

   // Một dòng tổng kết để in ra nhật ký khi tắt bot / hết lượt máy thử
   string            Summary() const
     {
      return StringFormat("mode=%d cycles=%I64d wins=%I64d fills=%I64d exits_loss=%I64d exits_win=%I64d pnl=%.2f price=%.2f fees=%.2f slip=%.2f spread=%.2f "
                          "requests=%I64d peak_1m=%d peak_30m=%d",
                          m_cfg.mode, m_cycles, m_wins, m_fills, m_exitsSl, m_exitsLock, Clip() ? m_sumPrice + m_sumComm : m_sumPnl, m_sumPrice, m_sumComm,
                          m_sumSlip, m_sumSpread, m_broker.requests, m_broker.peak_1m, m_broker.peak_30m);
     }

   string            Panel() const
     {
      string head = Clip() ? StringFormat("Kiểu 2 (giống clip) — %s\nĐang mở: %d mua, %d bán (tối đa %d) | lệnh chờ: %d mua, %d bán\n"
                                          "Mỗi lệnh dừng lỗ riêng %.2f%s%s\n",
                                          status, m_book.buys, m_book.sells, m_cfg.max_positions, m_book.buy_stops, m_book.sell_stops, m_cfg.trail,
                                          m_cfg.be_trigger > 0 ? StringFormat(", về hòa khi lời %.2f", m_cfg.be_trigger) : "",
                                          m_cfg.lock_start > 0 ? StringFormat(", lời %.2f thì khóa lời (giữ ít nhất %.2f, bám cách giá %.2f)", m_cfg.lock_start, m_cfg.lock_keep, m_cfg.lock_trail) : "")
                    : StringFormat("Kiểu 1 (đóng hết, rải lại) — Vòng #%I64d — %s\nĐang mở: %d mua, %d bán | lệnh chờ: %d mua, %d bán (tổng tối đa %d)\n"
                                   "Dừng lỗ chung: mua %s | bán %s   Chốt lời: mua %s | bán %s\n",
                                   m_cycle, status, m_book.buys, m_book.sells, m_book.buy_stops, m_book.sell_stops, m_cfg.max_orders,
                                   m_slBuy > 0 ? DoubleToString(m_slBuy, 3) : "—", m_slSell > 0 ? DoubleToString(m_slSell, 3) : "—",
                                   m_tpBuy > 0 ? DoubleToString(m_tpBuy, 3) : "—", m_tpSell > 0 ? DoubleToString(m_tpSell, 3) : "—");
      return head + StringFormat("Yêu cầu gửi sàn: %d trong 60 giây (giới hạn %d, cao nhất %d) | %d trong 30 phút (giới hạn %d, cao nhất %d)\n"
                                 "Lời/lỗ đang mở: %.2f\n"
                                 "Từ lúc bật: %I64d lệnh khớp, %s tổng %.2f USD = do giá %.2f + phí %.2f (trong 'do giá': trượt giá %.2f, chênh lệch %.2f)",
                                 m_broker.RequestsSince(60000), m_cfg.max_req_1m, m_broker.peak_1m, m_broker.RequestsSince(1800000), m_cfg.max_req_30m, m_broker.peak_30m,
                                 m_book.float_pnl, m_fills, Clip() ? "" : StringFormat("%I64d vòng (%I64d vòng lời),", m_cycles, m_wins),
                                 m_sumPrice + m_sumComm, m_sumPrice, m_sumComm, -m_sumSlip, -m_sumSpread);
     }
  };

#endif
