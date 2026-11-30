// Gửi lệnh của GridStop và đọc ảnh chụp lệnh của bot. Chỉ đụng lệnh đúng Magic + mã. Lỗi trả về dạng chữ để ghi nhật ký.
// Mọi lệnh gửi KHÔNG chờ sàn trả lời (đặt/dời/xóa lệnh chờ, sửa dừng lỗ, đóng vị thế đi cùng lúc, nhanh nhất có thể);
// yêu cầu đang chờ sàn được nhớ 3 giây để không gửi trùng; sàn từ chối thì nghỉ rồi mới gửi lại, mỗi lần bị từ chối liên tiếp
// thì nghỉ lâu gấp đôi (không bao giờ gửi dồn mỗi nhịp giá).
// Mọi yêu cầu gửi sàn đều được ghi mốc thời gian để bộ hãm đếm số yêu cầu trong 60 giây / 30 phút gần nhất.
#ifndef BOTVANG_GRIDSTOP_BROKER_MQH
#define BOTVANG_GRIDSTOP_BROKER_MQH

#include <Trade/Trade.mqh>
#include <BotVang/GridStop/Types.mqh>

enum GsReqKind { GS_REQ_SL, GS_REQ_MOVE, GS_REQ_CLOSE, GS_REQ_DELETE };

class CGsBroker
  {
private:
   CTrade            m_trade;
   GsConfig          m_cfg;
   double            m_tick;
   int               m_digits;
   ENUM_ORDER_TYPE_TIME m_time;
   // yêu cầu gửi không chờ mà sàn chưa xác nhận (theo số lệnh)
   ulong             m_reqTicket[];
   int               m_reqKind[];
   double            m_reqValue[];
   double            m_reqTp[];       // chốt lời gửi kèm (lệnh dời)
   ulong             m_reqMs[];
   bool              m_reqDead[];     // sàn đã từ chối: chỉ chặn gửi lại tới hết thời gian nghỉ, không coi là đang có hiệu lực
   ulong             m_reqNext[];     // không gửi lại yêu cầu loại này cho số lệnh này trước mốc này (nghỉ sau khi bị từ chối)
   int               m_reqFails[];    // số lần bị từ chối liên tiếp
   // lệnh chờ mới đang đặt (chưa có số lệnh): phía, giá, mốc gửi
   bool              m_plBuy[];
   double            m_plPrice[];
   ulong             m_plMs[];
   // mốc thời gian các yêu cầu đã gửi trong 30 phút gần nhất (theo thứ tự)
   ulong             m_sent[];

   string            Fail() { retcode = m_trade.ResultRetcode(); return IntegerToString(retcode) + " " + m_trade.ResultRetcodeDescription(); }

   int               FindReq(const ulong ticket, const GsReqKind kind) const
     {
      for(int i = 0; i < ArraySize(m_reqTicket); i++)
         if(m_reqTicket[i] == ticket && m_reqKind[i] == kind)
            return i;
      return -1;
     }

   // Đã gửi đúng yêu cầu này trong 3 giây qua (sàn chưa từ chối), hoặc đang nghỉ sau khi bị từ chối?
   bool              InFlight(const ulong ticket, const GsReqKind kind, const double value) const
     {
      int i = FindReq(ticket, kind);
      if(i < 0)
         return false;
      ulong now = GsNowMs();
      if(now < m_reqNext[i])
         return true;
      return !m_reqDead[i] && MathAbs(m_reqValue[i] - value) < m_tick / 2 && now - m_reqMs[i] < 3000;
     }

   // Yêu cầu đang chờ sàn (chưa bị từ chối, trong 3 giây): chỉ số trong sổ, -1 nếu không có
   int               Live(const ulong ticket, const GsReqKind kind) const
     {
      int i = FindReq(ticket, kind);
      return i >= 0 && !m_reqDead[i] && GsNowMs() - m_reqMs[i] < 3000 ? i : -1;
     }

   void              Remember(const ulong ticket, const GsReqKind kind, const double value, const double tp = 0.0)
     {
      int i = FindReq(ticket, kind);
      if(i < 0)
        {
         i = ArraySize(m_reqTicket);
         ArrayResize(m_reqTicket, i + 1, 64);
         ArrayResize(m_reqKind, i + 1, 64);
         ArrayResize(m_reqValue, i + 1, 64);
         ArrayResize(m_reqTp, i + 1, 64);
         ArrayResize(m_reqMs, i + 1, 64);
         ArrayResize(m_reqDead, i + 1, 64);
         ArrayResize(m_reqNext, i + 1, 64);
         ArrayResize(m_reqFails, i + 1, 64);
         m_reqTicket[i] = ticket;
         m_reqKind[i] = kind;
         m_reqNext[i] = 0;
         m_reqFails[i] = 0;
        }
      m_reqValue[i] = value;
      m_reqTp[i] = tp;
      m_reqMs[i] = GsNowMs();
      m_reqDead[i] = false;
     }

   // Ghi một yêu cầu sắp gửi sàn; bỏ các mốc cũ hơn 30 phút
   void              Count()
     {
      ulong now = GsNowMs();
      int n = ArraySize(m_sent);
      int drop = 0;
      while(drop < n && now - m_sent[drop] > 1800000)
         drop++;
      if(drop > 0)
        {
         for(int i = 0; i < n - drop; i++)
            m_sent[i] = m_sent[i + drop];
         n -= drop;
        }
      ArrayResize(m_sent, n + 1, 512);
      m_sent[n] = now;
      requests++;
      peak_1m = MathMax(peak_1m, RequestsSince(60000));
      peak_30m = MathMax(peak_30m, n + 1);
     }

public:
   string            error;
   uint              retcode;          // mã sàn trả về của lần gửi lỗi gần nhất
   long              requests;         // số yêu cầu đã gửi lên sàn từ lúc bật
   int               peak_1m;          // nhiều nhất trong 60 giây liền nhau từ lúc bật
   int               peak_30m;         // nhiều nhất trong 30 phút liền nhau từ lúc bật

   bool              Init(const GsConfig &cfg)
     {
      m_cfg = cfg;
      error = "";
      requests = 0;
      peak_1m = 0;
      peak_30m = 0;
      m_tick = SymbolInfoDouble(cfg.symbol, SYMBOL_TRADE_TICK_SIZE);
      m_digits = (int)SymbolInfoInteger(cfg.symbol, SYMBOL_DIGITS);
      if(m_tick <= 0)
        {
         error = "tick size = 0";
         return false;
        }
      m_time = (SymbolInfoInteger(cfg.symbol, SYMBOL_EXPIRATION_MODE) & SYMBOL_EXPIRATION_GTC) != 0 ? ORDER_TIME_GTC : ORDER_TIME_DAY;
      m_trade.SetExpertMagicNumber((ulong)cfg.magic);
      m_trade.SetDeviationInPoints(1000);
      m_trade.LogLevel(LOG_LEVEL_NO);
      if(!m_trade.SetTypeFillingBySymbol(cfg.symbol))
        {
         error = "không chọn được kiểu khớp lệnh";
         return false;
        }
      m_trade.SetAsyncMode(true);
      return true;
     }

   double            Norm(const double price) const { return NormalizeDouble(MathRound(price / m_tick) * m_tick, m_digits); }
   double            Tick() const { return m_tick; }

   // Khoảng tối thiểu sàn yêu cầu giữa giá hiện tại và lệnh chờ/dừng lỗ
   double            MinDistance() const
     {
      long lv = MathMax(SymbolInfoInteger(m_cfg.symbol, SYMBOL_TRADE_STOPS_LEVEL), SymbolInfoInteger(m_cfg.symbol, SYMBOL_TRADE_FREEZE_LEVEL));
      return lv * SymbolInfoDouble(m_cfg.symbol, SYMBOL_POINT) + m_tick;
     }

   // Nạp sẵn count yêu cầu đã gửi cách đây ageMs (bot khởi động lại: sàn vẫn đếm các yêu cầu trước đó)
   void              Preload(const int count, const ulong ageMs)
     {
      ulong now = GsNowMs();
      ulong at = now > ageMs ? now - ageMs : 0;
      int n = ArraySize(m_sent);
      ArrayResize(m_sent, n + count, 512);
      for(int i = n + count - 1; i >= count; i--)   // giữ thứ tự thời gian: mốc nạp sẵn đứng trước
         m_sent[i] = m_sent[i - count];
      for(int i = 0; i < count; i++)
         m_sent[i] = at;
     }

   // Số yêu cầu đã gửi theo từng phút trong 30 phút qua: out[b] = số yêu cầu gửi cách đây b..b+1 phút (để lưu lại khi tắt bot)
   void              MinuteBuckets(int &out[]) const
     {
      ArrayResize(out, 30);
      ArrayInitialize(out, 0);
      ulong now = GsNowMs();
      for(int i = ArraySize(m_sent) - 1; i >= 0; i--)
        {
         ulong age = now - m_sent[i];
         if(age >= 1800000)
            break;
         out[(int)(age / 60000)]++;
        }
     }

   // Còn bao lâu (ms) thì gửi thêm được need yêu cầu mà số trong cửa sổ window vẫn <= cap
   ulong             WaitMs(const int need, const ulong window, const int cap) const
     {
      int c = RequestsSince(window);
      int excess = c + need - cap;
      if(excess <= 0)
         return 0;
      if(need > cap || excess > c)
         return window;
      int idx = ArraySize(m_sent) - c + excess - 1;   // mốc này rời cửa sổ thì vừa đủ chỗ
      ulong now = GsNowMs(), t = m_sent[idx] + window;
      return t > now ? t - now : 0;
     }

   // Số yêu cầu đã gửi sàn trong khoảng agoMs gần nhất (tối đa 30 phút)
   int               RequestsSince(const ulong agoMs) const
     {
      ulong now = GsNowMs();
      int c = 0;
      for(int i = ArraySize(m_sent) - 1; i >= 0 && now - m_sent[i] <= agoMs; i--)
         c++;
      return c;
     }

   // Có lệnh chờ mới cùng phía đang được đặt ở đúng giá này (gửi trong 3 giây qua, sàn chưa báo về)?
   bool              Placing(const bool buy, const double price) const
     {
      ulong now = GsNowMs();
      for(int i = 0; i < ArraySize(m_plBuy); i++)
         if(m_plBuy[i] == buy && MathAbs(m_plPrice[i] - price) < m_tick / 2 && now - m_plMs[i] < 3000)
            return true;
      return false;
     }

   // Đặt lệnh chờ mới kèm dừng lỗ và chốt lời (tp = 0: không chốt lời)
   bool              PlaceStopAsync(const bool buy, const double price, const double sl, const double tp, const string comment)
     {
      double p = Norm(price);
      if(Placing(buy, p))
         return true;
      Count();
      double t = tp > 0 ? Norm(tp) : 0.0;
      bool ok = buy ? m_trade.BuyStop(m_cfg.lot, p, m_cfg.symbol, Norm(sl), t, m_time, 0, comment)
                    : m_trade.SellStop(m_cfg.lot, p, m_cfg.symbol, Norm(sl), t, m_time, 0, comment);
      if(!ok)
        {
         error = Fail();
         return false;
        }
      int i = ArraySize(m_plBuy);
      ArrayResize(m_plBuy, i + 1, 64);
      ArrayResize(m_plPrice, i + 1, 64);
      ArrayResize(m_plMs, i + 1, 64);
      m_plBuy[i] = buy;
      m_plPrice[i] = p;
      m_plMs[i] = GsNowMs();
      return true;
     }

   // Dời lệnh chờ sang giá mới (kèm dừng lỗ, chốt lời mới)
   bool              MoveAsync(const ulong ticket, const double price, const double sl, const double tp)
     {
      double target = Norm(price);
      if(InFlight(ticket, GS_REQ_MOVE, target) || !OrderSelect(ticket))   // lệnh vừa khớp/đã mất: không còn gì để dời
         return true;
      Count();
      double t = tp > 0 ? Norm(tp) : 0.0;
      if(!m_trade.OrderModify(ticket, target, Norm(sl), t, m_time, 0, 0.0))
        {
         error = Fail();
         Remember(ticket, GS_REQ_MOVE, target, t);
         Rejected(ticket, GS_REQ_MOVE, BlockedCode(retcode) ? 2900 : 300);
         return false;
        }
      Remember(ticket, GS_REQ_MOVE, target, t);
      return true;
     }

   // Sửa dừng lỗ của vị thế, giữ chốt lời đưa vào
   bool              SetSlAsync(const ulong ticket, const double sl, const double tp)
     {
      double target = Norm(sl);
      if(InFlight(ticket, GS_REQ_SL, target) || !PositionSelectByTicket(ticket))
         return true;
      Count();
      if(!m_trade.PositionModify(ticket, target, tp > 0 ? Norm(tp) : 0.0))
        {
         error = Fail();
         Remember(ticket, GS_REQ_SL, target);
         Rejected(ticket, GS_REQ_SL, BlockedCode(retcode) ? 2900 : 300);
         return false;
        }
      Remember(ticket, GS_REQ_SL, target);
      return true;
     }

   bool              CloseAsync(const ulong ticket)
     {
      if(InFlight(ticket, GS_REQ_CLOSE, 0.0) || !PositionSelectByTicket(ticket))   // sàn đã đóng (chạm dừng lỗ/chốt lời)
         return true;
      Count();
      if(!m_trade.PositionClose(ticket))
        {
         error = Fail();
         if(retcode == TRADE_RETCODE_POSITION_CLOSED)   // sàn vừa tự đóng (chạm dừng lỗ): không phải lỗi
            return true;
         Remember(ticket, GS_REQ_CLOSE, 0.0);   // nghỉ rồi mới gửi lại, không gửi dồn mỗi nhịp giá
         Rejected(ticket, GS_REQ_CLOSE, BlockedCode(retcode) ? 2900 : 400);
         return false;
        }
      Remember(ticket, GS_REQ_CLOSE, 0.0);
      return true;
     }

   bool              DeleteAsync(const ulong ticket)
     {
      if(InFlight(ticket, GS_REQ_DELETE, 0.0) || !OrderSelect(ticket))
         return true;
      Count();
      if(!m_trade.OrderDelete(ticket))
        {
         error = Fail();
         Remember(ticket, GS_REQ_DELETE, 0.0);
         Rejected(ticket, GS_REQ_DELETE, BlockedCode(retcode) ? 2900 : 1000);
         return false;
        }
      Remember(ticket, GS_REQ_DELETE, 0.0);
      return true;
     }

   // Mã trả về cho biết sàn đang chặn (quá nhiều yêu cầu, tắt giao dịch tự động, đóng cửa, hết tiền)
   static bool       BlockedCode(const uint rc)
     {
      return rc == TRADE_RETCODE_TOO_MANY_REQUESTS || rc == TRADE_RETCODE_SERVER_DISABLES_AT || rc == TRADE_RETCODE_CLIENT_DISABLES_AT ||
             rc == TRADE_RETCODE_MARKET_CLOSED || rc == TRADE_RETCODE_LIMIT_ORDERS || rc == TRADE_RETCODE_NO_MONEY;
     }

   // Sàn từ chối một yêu cầu: nghỉ baseMs rồi mới gửi lại; bị từ chối liên tiếp thì nghỉ gấp đôi mỗi lần (tối đa 30 giây)
   void              Rejected(const ulong ticket, const GsReqKind kind, const ulong baseMs)
     {
      int i = FindReq(ticket, kind);
      if(i < 0)
        {
         Remember(ticket, kind, 0.0);
         i = FindReq(ticket, kind);
        }
      m_reqDead[i] = true;
      m_reqFails[i] = MathMin(m_reqFails[i] + 1, 10);
      ulong wait = MathMin(baseMs << (ulong)MathMin(m_reqFails[i] - 1, 6), (ulong)30000);
      m_reqNext[i] = GsNowMs() + wait;
     }

   // Sàn nhận yêu cầu: xóa đếm từ chối
   void              Succeeded(const ulong ticket, const GsReqKind kind)
     {
      int i = FindReq(ticket, kind);
      if(i >= 0)
        {
         m_reqFails[i] = 0;
         m_reqNext[i] = 0;
        }
     }

   // Đã gửi sửa dừng lỗ đúng mức này cho vị thế (đang chờ sàn) hoặc đang nghỉ sau khi bị từ chối?
   bool              SlPending(const ulong ticket, const double sl) const { return InFlight(ticket, GS_REQ_SL, Norm(sl)); }

   // Đang xóa lệnh chờ này (gửi trong 3 giây qua, sàn chưa từ chối)?
   bool              Deleting(const ulong ticket) const { return Live(ticket, GS_REQ_DELETE) >= 0; }

   // Sàn từ chối một lệnh chờ mới: quên để có thể đặt lại
   void              PlaceRejected(const bool buy, const double price)
     {
      for(int i = 0; i < ArraySize(m_plBuy); i++)
         if(m_plBuy[i] == buy && MathAbs(m_plPrice[i] - Norm(price)) < m_tick / 2)
            m_plMs[i] = 0;
     }

   // Bỏ các yêu cầu đã quá 3 giây (sàn đã trả lời từ lâu) để mảng luôn nhỏ, dò nhanh. Gọi mỗi lần chạy.
   void              Prune()
     {
      ulong now = GsNowMs();
      int n = ArraySize(m_reqTicket), k = 0;
      for(int i = 0; i < n; i++)
         if(now - m_reqMs[i] < 3000 || now < m_reqNext[i] || (m_reqFails[i] > 0 && now - m_reqNext[i] < 60000))
           {
            m_reqTicket[k] = m_reqTicket[i];
            m_reqKind[k] = m_reqKind[i];
            m_reqValue[k] = m_reqValue[i];
            m_reqTp[k] = m_reqTp[i];
            m_reqMs[k] = m_reqMs[i];
            m_reqDead[k] = m_reqDead[i];
            m_reqNext[k] = m_reqNext[i];
            m_reqFails[k] = m_reqFails[i];
            k++;
           }
      if(k < n)
        {
         ArrayResize(m_reqTicket, k, 64);
         ArrayResize(m_reqKind, k, 64);
         ArrayResize(m_reqValue, k, 64);
         ArrayResize(m_reqTp, k, 64);
         ArrayResize(m_reqMs, k, 64);
         ArrayResize(m_reqDead, k, 64);
         ArrayResize(m_reqNext, k, 64);
         ArrayResize(m_reqFails, k, 64);
        }
      n = ArraySize(m_plBuy);
      k = 0;
      for(int i = 0; i < n; i++)
         if(now - m_plMs[i] < 3000)
           {
            m_plBuy[k] = m_plBuy[i];
            m_plPrice[k] = m_plPrice[i];
            m_plMs[k] = m_plMs[i];
            k++;
           }
      if(k < n)
        {
         ArrayResize(m_plBuy, k, 64);
         ArrayResize(m_plPrice, k, 64);
         ArrayResize(m_plMs, k, 64);
        }
     }

   // Đọc vị thế và lệnh chờ của bot. Lệnh chờ đang được dời thì lấy giá đích. Trả về false nếu số dòng vượt giới hạn mảng.
   bool              Snapshot(GsBook &b) const
     {
      b.buys = 0;
      b.sells = 0;
      b.buy_stops = 0;
      b.sell_stops = 0;
      b.others = 0;
      b.top_buy = 0.0;
      b.low_sell = 0.0;
      b.float_pnl = 0.0;
      for(int i = PositionsTotal() - 1; i >= 0; i--)
        {
         ulong t = PositionGetTicket(i);
         if(t == 0 || PositionGetString(POSITION_SYMBOL) != m_cfg.symbol || PositionGetInteger(POSITION_MAGIC) != m_cfg.magic)
            continue;
         double open = PositionGetDouble(POSITION_PRICE_OPEN);
         b.float_pnl += PositionGetDouble(POSITION_PROFIT) + PositionGetDouble(POSITION_SWAP);
         if(PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY)
           {
            if(b.buys >= GS_MAX_ROWS)
               return false;
            b.buy_ticket[b.buys] = t;
            b.buy_sl_server[b.buys] = PositionGetDouble(POSITION_SL);
            int r = Live(t, GS_REQ_SL);
            b.buy_sl[b.buys] = r >= 0 ? m_reqValue[r] : b.buy_sl_server[b.buys];
            b.buy_tp[b.buys] = PositionGetDouble(POSITION_TP);
            b.buy_open[b.buys] = open;
            b.buys++;
            if(open > b.top_buy)
               b.top_buy = open;
           }
         else
           {
            if(b.sells >= GS_MAX_ROWS)
               return false;
            b.sell_ticket[b.sells] = t;
            b.sell_sl_server[b.sells] = PositionGetDouble(POSITION_SL);
            int r = Live(t, GS_REQ_SL);
            b.sell_sl[b.sells] = r >= 0 ? m_reqValue[r] : b.sell_sl_server[b.sells];
            b.sell_tp[b.sells] = PositionGetDouble(POSITION_TP);
            b.sell_open[b.sells] = open;
            b.sells++;
            if(b.low_sell == 0.0 || open < b.low_sell)
               b.low_sell = open;
           }
        }
      for(int i = OrdersTotal() - 1; i >= 0; i--)
        {
         ulong t = OrderGetTicket(i);
         if(t == 0 || OrderGetString(ORDER_SYMBOL) != m_cfg.symbol || OrderGetInteger(ORDER_MAGIC) != m_cfg.magic)
            continue;
         ENUM_ORDER_TYPE type = (ENUM_ORDER_TYPE)OrderGetInteger(ORDER_TYPE);
         if(type == ORDER_TYPE_BUY || type == ORDER_TYPE_SELL)   // lệnh thị trường đang khớp dở (đóng vị thế)
            continue;
         if(Live(t, GS_REQ_DELETE) >= 0)   // đang xóa (sàn chưa từ chối): coi như đã mất, không chọn đổi/dời lại lần nữa
            continue;
         double price = OrderGetDouble(ORDER_PRICE_OPEN), tp = OrderGetDouble(ORDER_TP);
         int r = Live(t, GS_REQ_MOVE);
         if(r >= 0)
           {
            price = m_reqValue[r];
            tp = m_reqTp[r];
           }
         if(type == ORDER_TYPE_BUY_STOP && b.buy_stops < GS_MAX_ROWS)
           {
            b.buy_stop_ticket[b.buy_stops] = t;
            b.buy_stop_tp[b.buy_stops] = tp;
            b.buy_stop_price[b.buy_stops++] = price;
           }
         else
            if(type == ORDER_TYPE_SELL_STOP && b.sell_stops < GS_MAX_ROWS)
              {
               b.sell_stop_ticket[b.sell_stops] = t;
               b.sell_stop_tp[b.sell_stops] = tp;
               b.sell_stop_price[b.sell_stops++] = price;
              }
            else
               if(b.others < GS_MAX_ROWS)
                  b.other_ticket[b.others++] = t;
        }
      return true;
     }
  };

#endif
