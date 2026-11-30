// FlipTrail: dựng lại bot mẫu trong video TikTok @baftradingsystems (đọc từng khung hình ngày 11/10/2026).
// Luật (số đo từ video; mọi khoảng cách tính theo giá USD):
//  1. Mỗi lúc chỉ giữ một vị thế, lot cố định, không chốt lời cố định. Lệnh nào cũng có dừng lỗ ban đầu cách giá lệnh
//     sl (1,50).
//  2. Khóa lời theo bậc: lời lock_start (1,00) thì dừng lỗ về điểm vào ± lock_first (0,50); mỗi lần giá chạy thêm
//     lock_step (0,50) thì dừng lỗ dời thêm 0,50. Dừng lỗ chỉ tiến; khi đã khóa thì luôn cách giá 0,5–1,0.
//  3. Luôn có một lệnh chờ ngược chiều cùng lot (đang bán thì có Buy Stop): lần đầu đặt cách điểm vào rev_first (1,25),
//     sau đó đi theo giá cả lên lẫn xuống: Buy Stop = Bid + rev_dist (1,00), Sell Stop = Ask − rev_dist; chỉ dời khi lệch
//     từ rev_min_move (0,30) và cách lần dời trước ít nhất rev_gap_ms (1,5 giây). Vì lệnh chờ đi theo giá nên giá đi
//     chậm thì không khớp; chỉ cú giật nhanh khoảng 1 USD trong 1–2 giây mới khớp.
//  4. Lệnh chờ ngược khớp mà vị thế cũ chưa chạm dừng lỗ thì đóng ngay vị thế cũ (đảo chiều).
//  5. Giả định (video không cho thấy): lúc không có vị thế thì giữ hai lệnh chờ hai đầu theo luật 3; lệnh nào khớp
//     trước thì lệnh còn lại trở thành lệnh chờ ngược.
// Không nhồi lệnh cùng chiều, không gấp lot. Trạng thái đọc lại từ lệnh trên sàn mỗi nhịp nên tắt/bật lại bot vẫn chạy tiếp.
#ifndef BOTVANG_FLIPTRAIL_FLIP_MQH
#define BOTVANG_FLIPTRAIL_FLIP_MQH

#include <Trade/Trade.mqh>
#include <BotVang/FlipTrail/Journal.mqh>

#define FT_VERSION "1.00"
#define FT_ROWS    16     // số vị thế/lệnh chờ của bot đọc mỗi nhịp (bình thường chỉ 1–2)
#define FT_KEYS    32     // số mục nhớ tạm theo mã lệnh (chờ sàn trả lời, mốc dời lệnh)
#define FT_SENT    512    // số mốc gửi yêu cầu giữ lại để đếm theo phút

struct FtConfig
  {
   string            symbol;
   double            lot;
   double            sl;            // dừng lỗ ban đầu cách giá lệnh
   double            lock_start;    // lời bấy nhiêu thì bắt đầu khóa lời
   double            lock_first;    // lần khóa đầu giữ bấy nhiêu lời
   double            lock_step;     // mỗi bậc giá chạy thêm / dừng lỗ dời thêm
   double            rev_first;     // lệnh chờ ngược đặt lần đầu cách điểm vào
   double            rev_dist;      // lệnh chờ đi theo giá, cách giá
   double            rev_min_move;  // lệch từ bấy nhiêu mới dời lệnh chờ
   int               rev_gap_ms;    // hai lần dời cùng một lệnh chờ cách nhau ít nhất
   double            max_spread;    // chênh lệch từ mức này thì không đặt/dời lệnh chờ (0 = tắt)
   int               max_req_1m;    // bộ hãm: tối đa yêu cầu đặt/dời lệnh chờ trong 60 giây
   long              magic;
  };

// Vị thế đang mở: thông tin lúc vào để ghi nhật ký khi đóng
struct FtOpen
  {
   long              id;            // POSITION_IDENTIFIER
   int               side;          // 0 = mua, 1 = bán
   datetime          time;
   double            order_price;   // giá của lệnh chờ đã khớp
   double            price;         // giá khớp thật
   double            slip;          // trượt giá lúc vào (dương = xấu)
   double            comm;          // phí lúc vào
   double            best;          // giá chạy đúng chiều xa nhất
   double            sl;            // dừng lỗ gần nhất đã thấy trên sàn
  };

class CFtBot
  {
private:
   FtConfig          m_cfg;
   CTrade            m_trade;
   CFtJournal       *m_log;
   double            m_tick;
   int               m_digits;
   ENUM_ORDER_TYPE_TIME m_time;
   bool              m_tester;
   MqlTick           m_q;
   ulong             m_now;          // mốc ms: máy thử dùng giờ của nhịp giá, chạy thật dùng đồng hồ máy
   ulong             m_pauseUntil;   // sàn báo gửi quá dày / tắt giao dịch tự động: ngừng gửi tới mốc này
   // ảnh chụp lệnh của bot ở nhịp hiện tại
   int               m_np;
   ulong             m_pTicket[FT_ROWS];
   int               m_pSide[FT_ROWS];
   double            m_pOpen[FT_ROWS];
   double            m_pSl[FT_ROWS];
   long              m_pMsc[FT_ROWS];
   int               m_no;
   ulong             m_oTicket[FT_ROWS];
   int               m_oSide[FT_ROWS];
   double            m_oPrice[FT_ROWS];
   // nhớ tạm theo mã lệnh (đặt lệnh chờ mới: mã 1 = mua, 2 = bán)
   ulong             m_busyKey[FT_KEYS];   // đang chờ sàn trả lời / chờ thử lại tới mốc
   ulong             m_busyVal[FT_KEYS];
   ulong             m_moveKey[FT_KEYS];   // lần dời lệnh chờ gần nhất
   ulong             m_moveVal[FT_KEYS];
   ulong             m_sent[FT_SENT];
   int               m_sentHead;
   int               m_sentN;
   FtOpen            m_open[];
   // thống kê từ lúc bật
   int               m_trades[2];
   int               m_wins[2];
   double            m_net[2];
   double            m_grossWin;
   double            m_grossLoss;
   double            m_sumSlipIn;
   double            m_sumSlipOut;
   double            m_sumComm;
   int               m_fills;
   int               m_flips;
   int               m_locks;
   int               m_places;
   int               m_moves;
   int               m_deletes;
   int               m_rejects;
   double            m_peakEq;
   double            m_maxDd;

   string            SideName(const int s) const { return s == 0 ? "BUY" : "SELL"; }
   double            Norm(const double p) const { return NormalizeDouble(MathRound(p / m_tick) * m_tick, m_digits); }
   bool              SpreadWide() const { return m_cfg.max_spread > 0 && m_q.ask - m_q.bid > m_cfg.max_spread; }

   // Khoảng tối thiểu sàn yêu cầu giữa giá hiện tại và lệnh chờ/dừng lỗ
   double            MinDist() const
     {
      return SymbolInfoInteger(m_cfg.symbol, SYMBOL_TRADE_STOPS_LEVEL) * SymbolInfoDouble(m_cfg.symbol, SYMBOL_POINT) + m_tick;
     }

   double            FreezeDist() const
     {
      return SymbolInfoInteger(m_cfg.symbol, SYMBOL_TRADE_FREEZE_LEVEL) * SymbolInfoDouble(m_cfg.symbol, SYMBOL_POINT);
     }

   // Giá lệnh chờ đi theo giá (luật 3) và giới hạn để lệnh chờ hợp lệ (Buy Stop trên Ask, Sell Stop dưới Bid)
   double            Target(const int s) const { return s == 0 ? m_q.bid + m_cfg.rev_dist : m_q.ask - m_cfg.rev_dist; }
   double            Valid(const int s, const double p) const { return s == 0 ? MathMax(p, m_q.ask + MinDist()) : MathMin(p, m_q.bid - MinDist()); }

   ulong             Get(const ulong &keys[], const ulong &vals[], const ulong key) const
     {
      for(int i = 0; i < FT_KEYS; i++)
         if(keys[i] == key)
            return vals[i];
      return 0;
     }

   void              Put(ulong &keys[], ulong &vals[], const ulong key, const ulong val)
     {
      int slot = -1;
      for(int i = 0; i < FT_KEYS; i++)
        {
         if(keys[i] == key)
           {
            vals[i] = val;
            return;
           }
         if(slot < 0 && keys[i] == 0)
            slot = i;
        }
      if(slot < 0)   // đầy: thay mục có mốc cũ nhất
        {
         slot = 0;
         for(int i = 1; i < FT_KEYS; i++)
            if(vals[i] < vals[slot])
               slot = i;
        }
      keys[slot] = key;
      vals[slot] = val;
     }

   bool              Busy(const ulong key) const { return Get(m_busyKey, m_busyVal, key) > m_now; }

   int               Recent(const ulong window) const
     {
      int c = 0;
      for(int i = 0; i < m_sentN; i++)
        {
         if(m_now - m_sent[(m_sentHead - 1 - i + FT_SENT) % FT_SENT] >= window)
            break;
         c++;
        }
      return c;
     }

   void              Sent()
     {
      m_sent[m_sentHead] = m_now;
      m_sentHead = (m_sentHead + 1) % FT_SENT;
      if(m_sentN < FT_SENT)
         m_sentN++;
      requests++;
      peak_1m = MathMax(peak_1m, Recent(60000));
     }

   // Đóng vị thế, xóa lệnh và dời dừng lỗ (essential) không bị bộ hãm chặn; đặt/dời lệnh chờ thì bị chặn khi đủ số trong 60 giây
   bool              CanSend(const bool essential) const
     {
      if(!m_tester && (!TerminalInfoInteger(TERMINAL_TRADE_ALLOWED) || !MQLInfoInteger(MQL_TRADE_ALLOWED) ||
                       !AccountInfoInteger(ACCOUNT_TRADE_EXPERT)))
         return false;
      if(m_now < m_pauseUntil)
         return false;
      return essential || Recent(60000) < m_cfg.max_req_1m;
     }

   void              Log(const string event, const int side, const ulong ticket, const double price, const double sl, const double profit,
                         const string note)
     {
      if(m_log != NULL)
         m_log.Event(event, side >= 0 ? SideName(side) : "", ticket, price, sl, profit, m_q.bid, m_q.ask, note);
     }

   void              Fail(const ulong key, const string what, const uint code, const int side, const ulong ticket)
     {
      m_rejects++;
      Put(m_busyKey, m_busyVal, key, m_now + 1000);   // thử lại sau 1 giây
      if(code == TRADE_RETCODE_TOO_MANY_REQUESTS)
         m_pauseUntil = m_now + 10000;
      if(code == TRADE_RETCODE_SERVER_DISABLES_AT || code == TRADE_RETCODE_CLIENT_DISABLES_AT)
         m_pauseUntil = m_now + 60000;
      Log("REJECT", side, ticket, 0, 0, 0, StringFormat("%s retcode=%u", what, code));
     }

   // Sàn đã nhận yêu cầu (máy thử có lúc trả false kèm mã DONE; đóng vị thế đã bị dừng lỗ đóng trước thì coi như xong)
   bool              Accepted(const uint code) const
     {
      return code == TRADE_RETCODE_DONE || code == TRADE_RETCODE_PLACED || code == TRADE_RETCODE_DONE_PARTIAL ||
             code == TRADE_RETCODE_NO_CHANGES || code == TRADE_RETCODE_POSITION_CLOSED;
     }

   int               OpenIndex(const long id) const
     {
      for(int k = ArraySize(m_open) - 1; k >= 0; k--)
         if(m_open[k].id == id)
            return k;
      return -1;
     }

   void              Snapshot()
     {
      m_np = 0;
      for(int i = PositionsTotal() - 1; i >= 0 && m_np < FT_ROWS; i--)
        {
         ulong t = PositionGetTicket(i);
         if(t == 0 || PositionGetString(POSITION_SYMBOL) != m_cfg.symbol || PositionGetInteger(POSITION_MAGIC) != m_cfg.magic)
            continue;
         int s = PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY ? 0 : 1;
         m_pTicket[m_np] = t;
         m_pSide[m_np] = s;
         m_pOpen[m_np] = PositionGetDouble(POSITION_PRICE_OPEN);
         m_pSl[m_np] = PositionGetDouble(POSITION_SL);
         m_pMsc[m_np] = PositionGetInteger(POSITION_TIME_MSC);
         long id = PositionGetInteger(POSITION_IDENTIFIER);
         int k = OpenIndex(id);
         if(k < 0)   // vị thế có sẵn lúc bật bot: nhận lại, không biết giá lệnh chờ và phí lúc vào
           {
            k = ArraySize(m_open);
            ArrayResize(m_open, k + 1);
            m_open[k].id = id;
            m_open[k].side = s;
            m_open[k].time = (datetime)PositionGetInteger(POSITION_TIME);
            m_open[k].order_price = m_pOpen[m_np];
            m_open[k].price = m_pOpen[m_np];
            m_open[k].slip = 0;
            m_open[k].comm = 0;
            m_open[k].best = m_pOpen[m_np];
           }
         m_open[k].sl = m_pSl[m_np];
         m_open[k].best = s == 0 ? MathMax(m_open[k].best, m_q.bid) : MathMin(m_open[k].best, m_q.ask);
         m_np++;
        }
      m_no = 0;
      for(int i = OrdersTotal() - 1; i >= 0 && m_no < FT_ROWS; i--)
        {
         ulong t = OrderGetTicket(i);
         if(t == 0 || OrderGetString(ORDER_SYMBOL) != m_cfg.symbol || OrderGetInteger(ORDER_MAGIC) != m_cfg.magic)
            continue;
         ENUM_ORDER_TYPE type = (ENUM_ORDER_TYPE)OrderGetInteger(ORDER_TYPE);
         if(type != ORDER_TYPE_BUY_STOP && type != ORDER_TYPE_SELL_STOP)
            continue;   // lệnh thị trường đang khớp (đóng vị thế) — không phải lệnh chờ của bot
         m_oTicket[m_no] = t;
         m_oSide[m_no] = type == ORDER_TYPE_BUY_STOP ? 0 : 1;
         m_oPrice[m_no] = OrderGetDouble(ORDER_PRICE_OPEN);
         m_no++;
        }
     }

   void              ClosePos(const int i, const string reason)
     {
      ulong t = m_pTicket[i];
      if(Busy(t) || !CanSend(true))
         return;
      double profit = PositionSelectByTicket(t) ? PositionGetDouble(POSITION_PROFIT) : 0;
      bool ok = m_trade.PositionClose(t);
      Sent();
      if(!ok && !Accepted(m_trade.ResultRetcode()))
        {
         Fail(t, "CLOSE", m_trade.ResultRetcode(), m_pSide[i], t);
         return;
        }
      if(ok)   // gửi không chờ: đợi sàn trả lời; máy thử báo xong ngay thì không cần đợi
         Put(m_busyKey, m_busyVal, t, m_now + 3000);
      if(reason == "FLIP")
         m_flips++;
      Log("CLOSE_" + reason, m_pSide[i], t, m_pOpen[i], m_pSl[i], profit, "");
     }

   void              DeleteOrd(const int j, const string reason)
     {
      ulong t = m_oTicket[j];
      if(Busy(t) || !CanSend(true))
         return;
      bool ok = m_trade.OrderDelete(t);
      Sent();
      if(!ok && !Accepted(m_trade.ResultRetcode()))
        {
         Fail(t, "DELETE", m_trade.ResultRetcode(), m_oSide[j], t);
         return;
        }
      if(ok)   // gửi không chờ: đợi sàn trả lời; máy thử báo xong ngay thì không cần đợi
         Put(m_busyKey, m_busyVal, t, m_now + 3000);
      m_deletes++;
      if(reason != "END")
         Log("DELETE_" + reason, m_oSide[j], t, m_oPrice[j], 0, 0, "");
     }

   void              Place(const int s, const double want)
     {
      ulong key = (ulong)s + 1;
      if(Busy(key) || SpreadWide() || !CanSend(false))
         return;
      double price = Norm(Valid(s, want));
      double sl = Norm(s == 0 ? price - m_cfg.sl : price + m_cfg.sl);
      bool ok = s == 0 ? m_trade.BuyStop(m_cfg.lot, price, m_cfg.symbol, sl, 0, m_time, 0, "FT")
                : m_trade.SellStop(m_cfg.lot, price, m_cfg.symbol, sl, 0, m_time, 0, "FT");
      Sent();
      if(!ok && !Accepted(m_trade.ResultRetcode()))
        {
         Fail(key, "PLACE", m_trade.ResultRetcode(), s, 0);
         return;
        }
      if(ok)   // gửi không chờ: đợi sàn trả lời; máy thử báo xong ngay thì không cần đợi
         Put(m_busyKey, m_busyVal, key, m_now + 3000);
      if(m_trade.ResultOrder() > 0)   // đã biết mã lệnh mới: lần dời đầu cũng cách ít nhất rev_gap_ms
         Put(m_moveKey, m_moveVal, m_trade.ResultOrder(), m_now);
      m_places++;
     }

   // Luật 3: lệnh chờ đi theo giá, lệch từ rev_min_move và cách lần dời trước ít nhất rev_gap_ms mới dời
   void              Trail(const int j)
     {
      ulong t = m_oTicket[j];
      int s = m_oSide[j];
      if(Busy(t) || SpreadWide())
         return;
      double price = Norm(Valid(s, Target(s)));
      if(MathAbs(price - m_oPrice[j]) < m_cfg.rev_min_move - m_tick / 2)
         return;
      ulong last = Get(m_moveKey, m_moveVal, t);
      if(last > 0 && m_now - last < (ulong)m_cfg.rev_gap_ms)
         return;
      double freeze = FreezeDist();
      if(freeze > 0 && (s == 0 ? m_oPrice[j] - m_q.ask : m_q.bid - m_oPrice[j]) <= freeze)
         return;   // sàn không cho sửa lệnh chờ đã nằm sát giá
      if(!CanSend(false))
         return;
      double sl = Norm(s == 0 ? price - m_cfg.sl : price + m_cfg.sl);
      bool ok = m_trade.OrderModify(t, price, sl, 0, m_time, 0);
      Sent();
      if(!ok && !Accepted(m_trade.ResultRetcode()))
        {
         Fail(t, "MOVE", m_trade.ResultRetcode(), s, t);
         return;
        }
      if(ok)   // gửi không chờ: đợi sàn trả lời; máy thử báo xong ngay thì không cần đợi
         Put(m_busyKey, m_busyVal, t, m_now + 3000);
      Put(m_moveKey, m_moveVal, t, m_now);
      m_moves++;
     }

   // Luật 2: khóa lời theo bậc, dừng lỗ chỉ tiến
   void              LockSl(const int i)
     {
      ulong t = m_pTicket[i];
      if(Busy(t))
         return;
      int s = m_pSide[i];
      double open = m_pOpen[i], cur = m_pSl[i];
      double move = s == 0 ? m_q.bid - open : open - m_q.ask;
      double want = 0;
      if(move >= m_cfg.lock_start - 1e-9)
        {
         double lock = m_cfg.lock_first + m_cfg.lock_step * MathFloor((move - m_cfg.lock_start) / m_cfg.lock_step + 1e-9);
         want = s == 0 ? open + lock : open - lock;
        }
      else
         if(cur <= 0)
            want = s == 0 ? open - m_cfg.sl : open + m_cfg.sl;   // vị thế thiếu dừng lỗ (hiếm): đặt lại dừng lỗ ban đầu
      if(want <= 0)
         return;
      want = Norm(want);
      if(cur > 0 && (s == 0 ? want <= cur + m_tick / 2 : want >= cur - m_tick / 2))
         return;
      double minDist = MinDist();
      if(s == 0 ? want > m_q.bid - minDist : want < m_q.ask + minDist)
         return;   // quá sát giá, chờ nhịp sau
      if(!CanSend(true))
         return;
      bool ok = m_trade.PositionModify(t, want, 0);
      Sent();
      if(!ok && !Accepted(m_trade.ResultRetcode()))
        {
         Fail(t, "SL", m_trade.ResultRetcode(), s, t);
         return;
        }
      if(ok)   // gửi không chờ: đợi sàn trả lời; máy thử báo xong ngay thì không cần đợi
         Put(m_busyKey, m_busyVal, t, m_now + 3000);
      m_locks++;
      Log("SL_LOCK", s, t, open, want, 0, StringFormat("move=%.2f", move));
     }

   // Không có vị thế (luật 5): giữ một Buy Stop và một Sell Stop đi theo giá
   void              Straddle()
     {
      int have[2] = {-1, -1};
      for(int j = 0; j < m_no; j++)
        {
         int s = m_oSide[j];
         if(have[s] < 0)
            have[s] = j;
         else
            DeleteOrd(j, "EXTRA");
        }
      for(int s = 0; s < 2; s++)
         if(have[s] < 0)
            Place(s, Target(s));
         else
            Trail(have[s]);
     }

public:
   string            status;
   long              requests;      // số yêu cầu đã gửi sàn từ lúc bật
   int               peak_1m;       // nhiều nhất trong 60 giây liền nhau

                     CFtBot() : m_log(NULL), requests(0), peak_1m(0) {}

   bool              Start(const FtConfig &cfg, CFtJournal *log)
     {
      m_cfg = cfg;
      m_log = log;
      m_tester = (bool)MQLInfoInteger(MQL_TESTER);
      m_tick = SymbolInfoDouble(cfg.symbol, SYMBOL_TRADE_TICK_SIZE);
      m_digits = (int)SymbolInfoInteger(cfg.symbol, SYMBOL_DIGITS);
      if(m_tick <= 0)
        {
         status = "tick size = 0";
         return false;
        }
      m_time = (SymbolInfoInteger(cfg.symbol, SYMBOL_EXPIRATION_MODE) & SYMBOL_EXPIRATION_GTC) != 0 ? ORDER_TIME_GTC : ORDER_TIME_DAY;
      m_trade.SetExpertMagicNumber((ulong)cfg.magic);
      m_trade.SetDeviationInPoints(1000);
      m_trade.LogLevel(LOG_LEVEL_NO);
      if(!m_trade.SetTypeFillingBySymbol(cfg.symbol))
        {
         status = "không chọn được kiểu khớp lệnh";
         return false;
        }
      m_trade.SetAsyncMode(true);
      ArrayInitialize(m_busyKey, 0);
      ArrayInitialize(m_busyVal, 0);
      ArrayInitialize(m_moveKey, 0);
      ArrayInitialize(m_moveVal, 0);
      ArrayInitialize(m_trades, 0);
      ArrayInitialize(m_wins, 0);
      ArrayInitialize(m_net, 0);
      m_sentHead = m_sentN = 0;
      m_np = m_no = 0;
      m_pauseUntil = 0;
      m_grossWin = m_grossLoss = m_sumSlipIn = m_sumSlipOut = m_sumComm = 0;
      m_fills = m_flips = m_locks = m_places = m_moves = m_deletes = m_rejects = 0;
      m_peakEq = AccountInfoDouble(ACCOUNT_EQUITY);
      m_maxDd = 0;
      status = "chạy";
      return true;
     }

   // Mỗi nhịp giá, mỗi lệnh khớp/đóng và mỗi nhịp hẹn giờ. active = trong khung giờ chạy; flatten = hết giờ: đóng hết, xóa hết.
   void              Run(const bool active, const bool flatten)
     {
      if(!SymbolInfoTick(m_cfg.symbol, m_q) || m_q.bid <= 0 || m_q.ask <= 0)
         return;
      m_now = m_tester ? (ulong)m_q.time_msc : GetTickCount64();
      Snapshot();
      double eq = AccountInfoDouble(ACCOUNT_EQUITY);
      m_peakEq = MathMax(m_peakEq, eq);
      m_maxDd = MathMax(m_maxDd, m_peakEq - eq);
      if(flatten)
        {
         for(int i = 0; i < m_np; i++)
            ClosePos(i, "END");
         for(int j = 0; j < m_no; j++)
            DeleteOrd(j, "END");
         return;
        }
      if(!active)
         return;
      int newest = -1;
      for(int i = 0; i < m_np; i++)
         if(newest < 0 || m_pMsc[i] > m_pMsc[newest])
            newest = i;
      if(newest < 0)
        {
         Straddle();
         return;
        }
      int side = m_pSide[newest];
      for(int i = 0; i < m_np; i++)
         if(m_pSide[i] != side)
            ClosePos(i, "FLIP");   // luật 4
         else
            LockSl(i);
      int keep = -1;
      for(int j = 0; j < m_no; j++)
         if(m_oSide[j] == side || keep >= 0)
            DeleteOrd(j, m_oSide[j] == side ? "SAME_SIDE" : "EXTRA");   // không nhồi lệnh cùng chiều, chỉ giữ một lệnh ngược
         else
            keep = j;
      if(keep >= 0)
        {
         Trail(keep);
         return;
        }
      // Lệnh chờ ngược đặt lần đầu cách điểm vào rev_first; nếu thiếu lâu sau đó (bị từ chối) thì đặt ở vị trí đi theo giá
      bool fresh = (long)TimeCurrent() * 1000 - m_pMsc[newest] < 5000;
      int opp = 1 - side;
      Place(opp, fresh ? (side == 0 ? m_pOpen[newest] - m_cfg.rev_first : m_pOpen[newest] + m_cfg.rev_first) : Target(opp));
     }

   // Kết quả sàn trả về cho yêu cầu gửi không chờ (async)
   void              OnRequest(const MqlTradeRequest &rq, const MqlTradeResult &rs)
     {
      ulong key = 0;
      if(rq.action == TRADE_ACTION_PENDING)
         key = rq.type == ORDER_TYPE_BUY_STOP ? 1 : 2;
      else
         if(rq.action == TRADE_ACTION_MODIFY || rq.action == TRADE_ACTION_REMOVE)
            key = rq.order;
         else
            if(rq.action == TRADE_ACTION_SLTP || rq.action == TRADE_ACTION_DEAL)
               key = rq.position;
      if(key == 0 || Get(m_busyKey, m_busyVal, key) == 0)
         return;   // không phải yêu cầu bot đang theo dõi
      if(Accepted(rs.retcode))
        {
         Put(m_busyKey, m_busyVal, key, 0);
         if(rq.action == TRADE_ACTION_PENDING && rs.order > 0)
            Put(m_moveKey, m_moveVal, rs.order, m_now);   // lệnh chờ mới: lần dời đầu cũng cách ít nhất rev_gap_ms
         return;
        }
      int side = (rq.type == ORDER_TYPE_BUY_STOP || rq.type == ORDER_TYPE_BUY) ? 0 : 1;
      Fail(key, EnumToString(rq.action), rs.retcode, side, rq.order > 0 ? rq.order : rq.position);
     }

   void              OnDeal(const ulong deal)
     {
      if(!HistoryDealSelect(deal) || HistoryDealGetString(deal, DEAL_SYMBOL) != m_cfg.symbol ||
         HistoryDealGetInteger(deal, DEAL_MAGIC) != m_cfg.magic)
         return;
      long entry = HistoryDealGetInteger(deal, DEAL_ENTRY);
      long id = HistoryDealGetInteger(deal, DEAL_POSITION_ID);
      double price = HistoryDealGetDouble(deal, DEAL_PRICE);
      double comm = HistoryDealGetDouble(deal, DEAL_COMMISSION);
      int dealSide = HistoryDealGetInteger(deal, DEAL_TYPE) == DEAL_TYPE_BUY ? 0 : 1;
      if(entry == DEAL_ENTRY_IN)
        {
         ulong ord = (ulong)HistoryDealGetInteger(deal, DEAL_ORDER);
         double orderPrice = 0;
         for(int j = 0; j < m_no; j++)
            if(m_oTicket[j] == ord)
               orderPrice = m_oPrice[j];
         if(orderPrice <= 0 && HistoryOrderSelect(ord))
            orderPrice = HistoryOrderGetDouble(ord, ORDER_PRICE_OPEN);
         if(orderPrice <= 0)
            orderPrice = price;
         int k = OpenIndex(id);
         if(k < 0)
           {
            k = ArraySize(m_open);
            ArrayResize(m_open, k + 1);
            m_open[k].id = id;
            m_open[k].sl = 0;
           }
         m_open[k].side = dealSide;
         m_open[k].time = (datetime)HistoryDealGetInteger(deal, DEAL_TIME);
         m_open[k].order_price = orderPrice;
         m_open[k].price = price;
         m_open[k].slip = dealSide == 0 ? price - orderPrice : orderPrice - price;
         m_open[k].comm = comm;
         m_open[k].best = price;
         m_fills++;
         m_sumSlipIn += m_open[k].slip;
         Log("FILL", dealSide, (ulong)id, price, 0, comm, StringFormat("order=%.3f slip=%.3f", orderPrice, m_open[k].slip));
         return;
        }
      if(entry != DEAL_ENTRY_OUT && entry != DEAL_ENTRY_OUT_BY)
         return;
      int k = OpenIndex(id);
      int s = k >= 0 ? m_open[k].side : 1 - dealSide;
      double profit = HistoryDealGetDouble(deal, DEAL_PROFIT), swap = HistoryDealGetDouble(deal, DEAL_SWAP);
      double commAll = comm + (k >= 0 ? m_open[k].comm : 0);
      double net = profit + swap + commAll;
      long reason = HistoryDealGetInteger(deal, DEAL_REASON);
      string why = reason == DEAL_REASON_SL ? "SL" : reason == DEAL_REASON_TP ? "TP" : reason == DEAL_REASON_EXPERT ? "BOT" :
                   reason == DEAL_REASON_SO ? "STOPOUT" : "OTHER";
      double slAt = k >= 0 ? m_open[k].sl : 0;
      double slipOut = (reason == DEAL_REASON_SL && slAt > 0) ? (s == 0 ? slAt - price : price - slAt) : 0;
      double mfe = k >= 0 ? (s == 0 ? m_open[k].best - m_open[k].price : m_open[k].price - m_open[k].best) : 0;
      m_trades[s]++;
      m_net[s] += net;
      if(net > 0)
        {
         m_wins[s]++;
         m_grossWin += net;
        }
      else
         m_grossLoss -= net;
      m_sumSlipOut += slipOut;
      m_sumComm += commAll;
      if(m_log != NULL)
         m_log.Trade(k >= 0 ? m_open[k].time : 0, SideName(s), k >= 0 ? m_open[k].order_price : 0, k >= 0 ? m_open[k].price : 0, price,
                     slAt, why, HistoryDealGetDouble(deal, DEAL_VOLUME), profit, swap, commAll, k >= 0 ? m_open[k].slip : 0, slipOut, mfe);
      Log("EXIT_" + why, s, (ulong)id, price, slAt, net, "");
      if(k >= 0)
        {
         int n = ArraySize(m_open);
         for(int i = k; i < n - 1; i++)
            m_open[i] = m_open[i + 1];
         ArrayResize(m_open, n - 1);
        }
     }

   string            Summary() const
     {
      int n = m_trades[0] + m_trades[1], w = m_wins[0] + m_wins[1];
      return StringFormat("trades=%d wins=%d net=%.2f pf=%.2f buy=%d/%d/%.2f sell=%d/%d/%.2f avg_win=%.2f avg_loss=%.2f "
                          "slip_in=%.2f slip_out=%.2f comm=%.2f fills=%d flips=%d locks=%d places=%d moves=%d deletes=%d rejects=%d "
                          "requests=%I64d peak_1m=%d max_dd=%.2f",
                          n, w, m_net[0] + m_net[1], m_grossLoss > 0 ? m_grossWin / m_grossLoss : 0, m_trades[0], m_wins[0], m_net[0],
                          m_trades[1], m_wins[1], m_net[1], w > 0 ? m_grossWin / w : 0, n > w ? -m_grossLoss / (n - w) : 0,
                          m_sumSlipIn, m_sumSlipOut, m_sumComm, m_fills, m_flips, m_locks, m_places, m_moves, m_deletes, m_rejects,
                          requests, peak_1m, m_maxDd);
     }

   string            Panel() const
     {
      string pos = "không có";
      for(int i = 0; i < m_np; i++)
         pos = StringFormat("%s %.2f lot vào %.3f, dừng lỗ %.3f", m_pSide[i] == 0 ? "MUA" : "BÁN", m_cfg.lot, m_pOpen[i], m_pSl[i]);
      string ords = "";
      for(int j = 0; j < m_no; j++)
         ords += StringFormat("%s%s %.3f", ords == "" ? "" : " | ", m_oSide[j] == 0 ? "Buy Stop" : "Sell Stop", m_oPrice[j]);
      int n = m_trades[0] + m_trades[1];
      return StringFormat("Vị thế: %s\nLệnh chờ: %s\nYêu cầu gửi sàn: %d trong 60 giây (giới hạn %d, cao nhất %d)\n"
                          "Từ lúc bật: %d lệnh đã đóng (%d lời) | Mua %.2f USD | Bán %.2f USD | Tổng %.2f USD",
                          pos, ords == "" ? "không có" : ords, Recent(60000), m_cfg.max_req_1m, peak_1m,
                          n, m_wins[0] + m_wins[1], m_net[0], m_net[1], m_net[0] + m_net[1]);
     }
  };

#endif
