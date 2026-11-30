// Biến lần phá cấu trúc thành kèo và lệnh chờ trên sàn: một kèo/một vị thế mỗi lúc, lệnh chờ giới hạn (Buy Limit /
// Sell Limit) tại mức, dừng lỗ ngoài gốc chân sóng, chốt lời theo R hoặc ở đỉnh/đáy cũ. Ghi kết quả từng lệnh theo R.
#ifndef BOTVANG_SMCBOT_TRADER_MQH
#define BOTVANG_SMCBOT_TRADER_MQH

#include <Trade/Trade.mqh>
#include <BotVang/SmcBot/Types.mqh>
#include <BotVang/SmcBot/Series.mqh>
#include <BotVang/SmcBot/Levels.mqh>
#include <BotVang/SmcBot/Journal.mqh>

// Lệnh đã khớp: kế hoạch lúc đặt để tính R khi đóng
struct SbOpen
  {
   long              id;
   int               dir;
   int               level_type;
   datetime          made;
   datetime          time;
   double            entry_plan;
   double            entry;
   double            sl;
   double            tp;
   double            comm;
   double            risk;          // rủi ro kế hoạch (giá đặt − dừng lỗ)
   double            vol0;          // khối lượng lúc khớp
   double            rsum;          // R đã thực hiện (cộng dồn các lần đóng một phần)
   double            profit, swap, commsum;
   bool              managed;       // đã dời dừng lỗ về điểm vào / chốt một phần
   bool              counter;
  };

class CSbTrader
  {
private:
   SbConfig          m_cfg;
   CTrade            m_trade;
   CSbJournal       *m_log;
   double            m_tick;
   int               m_digits;
   SbSetup           m_setup;
   SbOpen            m_open[];
   int               m_day;          // ngày (giờ sàn) đang đếm số lệnh khớp
   int               m_dayFills;
   // thống kê từ lúc bật
   int               m_n[2];
   int               m_w[2];
   double            m_r[2];
   double            m_usd[2];
   int               m_setups;
   int               m_placed;
   int               m_skip[8];

   string            SideName(const int dir) const { return dir > 0 ? "BUY" : "SELL"; }
   string            LevelName(const int t) const { return t == SB_LEVEL_OB ? "OB" : t == SB_LEVEL_FVG ? "FVG" : t == SB_LEVEL_OTE ? "OTE" : "KEY"; }
   double            Norm(const double p) const { return NormalizeDouble(MathRound(p / m_tick) * m_tick, m_digits); }

   bool              HasPosition() const
     {
      for(int i = PositionsTotal() - 1; i >= 0; i--)
         if(PositionGetTicket(i) > 0 && PositionGetString(POSITION_SYMBOL) == m_cfg.symbol && PositionGetInteger(POSITION_MAGIC) == m_cfg.magic)
            return true;
      return false;
     }

   bool              InHours(const datetime t) const
     {
      if(m_cfg.hour_from == m_cfg.hour_to)
         return true;
      MqlDateTime d;
      TimeToStruct(t, d);
      return m_cfg.hour_from < m_cfg.hour_to ? d.hour >= m_cfg.hour_from && d.hour < m_cfg.hour_to
             : d.hour >= m_cfg.hour_from || d.hour < m_cfg.hour_to;
     }

   int               DayOf(const datetime t) const { return (int)(t / 86400); }

   // Lot theo % vốn (làm tròn XUỐNG theo bước lot); 0 nếu nhỏ hơn lot tối thiểu (bỏ kèo, không nâng lot)
   double            Volume(const double risk) const
     {
      if(m_cfg.risk_pct <= 0)
         return m_cfg.lot;
      double perUnit = SymbolInfoDouble(m_cfg.symbol, SYMBOL_TRADE_TICK_VALUE) / SymbolInfoDouble(m_cfg.symbol, SYMBOL_TRADE_TICK_SIZE);
      double step = SymbolInfoDouble(m_cfg.symbol, SYMBOL_VOLUME_STEP), minLot = SymbolInfoDouble(m_cfg.symbol, SYMBOL_VOLUME_MIN);
      if(perUnit <= 0 || step <= 0 || risk <= 0)
         return 0;
      double lot = MathFloor(AccountInfoDouble(ACCOUNT_EQUITY) * m_cfg.risk_pct / 100.0 / (risk * perUnit) / step + 1e-9) * step;
      lot = MathMin(lot, SymbolInfoDouble(m_cfg.symbol, SYMBOL_VOLUME_MAX));
      return lot + 1e-9 >= minLot ? NormalizeDouble(lot, 2) : 0;
     }

   void              Skip(const int reason, const SbBreak &e, const double entry, const double sl, const double tp, const string why)
     {
      m_skip[reason]++;
      if(m_log != NULL)
         m_log.Setup(SideName(e.dir), e.choch, e.swept, LevelName(m_cfg.level), entry, sl, tp, "SKIP_" + why);
     }

   void              Cancel(const string why)
     {
      if(m_setup.ticket > 0 && OrderSelect(m_setup.ticket))
         m_trade.OrderDelete(m_setup.ticket);
      if(m_log != NULL && m_setup.on)
         m_log.Setup(SideName(m_setup.dir), false, false, LevelName(m_setup.level_type), m_setup.entry, m_setup.sl, m_setup.tp, "CANCEL_" + why);
      m_setup.on = false;
      m_setup.ticket = 0;
     }

public:
   string            status;

                     CSbTrader() : m_log(NULL) {}

   bool              Start(const SbConfig &cfg, CSbJournal *log)
     {
      m_cfg = cfg;
      m_log = log;
      m_tick = SymbolInfoDouble(cfg.symbol, SYMBOL_TRADE_TICK_SIZE);
      m_digits = (int)SymbolInfoInteger(cfg.symbol, SYMBOL_DIGITS);
      if(m_tick <= 0)
        {
         status = "tick size = 0";
         return false;
        }
      m_trade.SetExpertMagicNumber((ulong)cfg.magic);
      m_trade.SetDeviationInPoints(100);
      m_trade.LogLevel(LOG_LEVEL_ERRORS);
      if(!m_trade.SetTypeFillingBySymbol(cfg.symbol))
        {
         status = "không chọn được kiểu khớp lệnh";
         return false;
        }
      m_setup.on = false;
      m_setup.ticket = 0;
      m_day = -1;
      m_dayFills = 0;
      ArrayInitialize(m_n, 0);
      ArrayInitialize(m_w, 0);
      ArrayInitialize(m_r, 0);
      ArrayInitialize(m_usd, 0);
      ArrayInitialize(m_skip, 0);
      m_setups = m_placed = 0;
      status = "chạy";
      return true;
     }

   // Nến khung tf vừa đóng có lần phá cấu trúc: lọc, tính mức, thay kèo đang chờ bằng kèo mới
   void              OnBreak(const CSbSeries &S, const SbBreak &e, const int htfTrend, const bool live)
     {
      if(!e.valid || e.initial)
         return;
      if((m_cfg.event == SB_EVENT_CHOCH && !e.choch) || (m_cfg.event == SB_EVENT_BOS && e.choch))
         return;
      m_setups++;
      if(!live)
         return;   // đang nạp nến lịch sử lúc bật: chỉ dựng cấu trúc
      if(m_cfg.need_sweep && !e.swept)
        {
         Skip(0, e, 0, 0, 0, "NO_SWEEP");
         return;
        }
      if(m_cfg.htf != PERIOD_CURRENT && htfTrend != e.dir)
        {
         Skip(1, e, 0, 0, 0, "HTF");
         return;
        }
      double entry;
      if(!SbLevelPrice(S, e, m_cfg.level, m_cfg.ote, m_cfg.fresh, entry))
        {
         Skip(2, e, 0, 0, 0, "NO_LEVEL");
         return;
        }
      double atr = S.b[e.i].atr;
      double sl = e.origin_price - e.dir * m_cfg.sl_buffer_atr * atr;
      double risk = e.dir * (entry - sl);
      double tp = m_cfg.target == SB_TP_LEG ? e.leg_end : entry + e.dir * m_cfg.tp_r * risk;
      entry = Norm(entry);
      sl = Norm(sl);
      tp = Norm(tp);
      if(risk < m_cfg.min_risk || risk > m_cfg.max_risk)
        {
         Skip(3, e, entry, sl, tp, "RISK");
         return;
        }
      if(m_cfg.target == SB_TP_LEG && e.dir * (tp - entry) < m_cfg.min_tp_r * risk)
        {
         Skip(4, e, entry, sl, tp, "TP_NEAR");
         return;
        }
      if(!InHours(TimeCurrent()))
        {
         Skip(5, e, entry, sl, tp, "HOURS");
         return;
        }
      if(HasPosition())
        {
         Skip(6, e, entry, sl, tp, "IN_POSITION");
         return;
        }
      if(m_setup.on)
         Cancel("REPLACED");
      m_setup.on = true;
      m_setup.dir = e.dir;
      m_setup.level_type = m_cfg.level;
      m_setup.made = TimeCurrent();
      m_setup.expires = S.b[e.i].t + PeriodSeconds(S.Tf()) * (1 + m_cfg.expiry_bars);
      m_setup.entry = entry;
      m_setup.sl = sl;
      m_setup.tp = tp;
      m_setup.leg_end = e.leg_end;
      m_setup.ticket = 0;
      m_setup.cancel_on_tp = true;
      m_setup.cancel_on_sl = false;
      m_setup.counter = false;
      if(m_log != NULL)
         m_log.Setup(SideName(e.dir), e.choch, e.swept, LevelName(m_cfg.level), entry, sl, tp, "SETUP");
     }

   // Chế độ mức SNR: giữ lệnh chờ ở mức còn dùng được gần giá nhất (gọi mỗi khi nến khung tf đóng). Cùng mức thì chỉ gia hạn.
   void              OnLevel(const int dir, const double level, const double sl, const double tp, const datetime expires)
     {
      double entry = Norm(level);
      if(m_setup.on && m_setup.dir == dir && MathAbs(m_setup.entry - entry) < m_tick / 2)
        {
         m_setup.expires = expires;
         return;
        }
      if(HasPosition() || !InHours(TimeCurrent()))
         return;
      double risk = dir * (entry - sl);
      if(risk < m_cfg.min_risk || risk > m_cfg.max_risk)
         return;
      if(m_setup.on)
         Cancel("REPLACED");
      m_setups++;
      m_setup.on = true;
      m_setup.dir = dir;
      m_setup.level_type = m_cfg.level;
      m_setup.made = TimeCurrent();
      m_setup.expires = expires;
      m_setup.entry = entry;
      m_setup.sl = Norm(sl);
      m_setup.tp = Norm(tp);
      m_setup.leg_end = 0;
      m_setup.ticket = 0;
      m_setup.cancel_on_tp = false;
      m_setup.cancel_on_sl = false;
      m_setup.counter = false;
      if(m_log != NULL)
         m_log.Setup(SideName(dir), false, false, "KEY", entry, m_setup.sl, m_setup.tp, "SETUP");
     }

   // Mỗi nhịp giá: đặt lệnh chờ của kèo, hủy khi hết hạn hoặc giá đã chạy tới chốt lời mà chưa khớp
   void              OnTick()
     {
      MqlTick q;
      if(!SymbolInfoTick(m_cfg.symbol, q))
         return;
      Manage(q);
      if(!m_setup.on)
         return;
      datetime now = TimeCurrent();
      if(m_setup.ticket > 0 && !OrderSelect(m_setup.ticket))
        {
         m_setup.on = false;   // lệnh chờ đã khớp (thành vị thế) hoặc sàn đã xóa
         m_setup.ticket = 0;
         return;
        }
      if(now >= m_setup.expires)
        {
         Cancel("EXPIRED");
         return;
        }
      if(m_setup.cancel_on_tp && (m_setup.dir > 0 ? q.bid >= m_setup.tp : q.ask <= m_setup.tp))
        {
         Cancel("MISSED");
         return;
        }
      if(m_setup.cancel_on_sl && m_setup.ticket == 0 && (m_setup.dir > 0 ? q.bid <= m_setup.sl : q.ask >= m_setup.sl))
        {
         Cancel("INVALID");
         return;
        }
      if(m_setup.ticket > 0)
         return;
      int day = DayOf(now);
      if(day != m_day)
        {
         m_day = day;
         m_dayFills = 0;
        }
      if(m_cfg.max_trades_day > 0 && m_dayFills >= m_cfg.max_trades_day)
         return;
      if(m_cfg.max_spread > 0 && q.ask - q.bid > m_cfg.max_spread)
         return;
      if(HasPosition())
         return;
      // lệnh giới hạn phải nằm phía dưới giá mua (mua) / phía trên giá bán (bán); giá đã xuyên mức thì bỏ kèo
      if(m_setup.dir > 0 ? q.ask <= m_setup.entry : q.bid >= m_setup.entry)
        {
         Cancel("THROUGH");
         return;
        }
      double volume = Volume(MathAbs(m_setup.entry - m_setup.sl));
      if(volume <= 0)
        {
         Cancel("LOT_TOO_SMALL");
         return;
        }
      bool ok = m_setup.dir > 0 ? m_trade.BuyLimit(volume, m_setup.entry, m_cfg.symbol, m_setup.sl, m_setup.tp, ORDER_TIME_GTC, 0, "SB")
                : m_trade.SellLimit(volume, m_setup.entry, m_cfg.symbol, m_setup.sl, m_setup.tp, ORDER_TIME_GTC, 0, "SB");
      if(!ok || m_trade.ResultOrder() == 0)
        {
         PrintFormat("[SMCBOT] PLACE_FAILED retcode=%u %s", m_trade.ResultRetcode(), m_trade.ResultRetcodeDescription());
         Cancel("PLACE_FAILED");
         return;
        }
      m_setup.ticket = m_trade.ResultOrder();
      m_placed++;
     }

   // Lời be_r × R: chốt partial_pct % (nếu được) rồi dời dừng lỗ về điểm vào khớp
   void              Manage(const MqlTick &q)
     {
      if(m_cfg.be_r <= 0)
         return;
      for(int i = PositionsTotal() - 1; i >= 0; i--)
        {
         ulong t = PositionGetTicket(i);
         if(t == 0 || PositionGetString(POSITION_SYMBOL) != m_cfg.symbol || PositionGetInteger(POSITION_MAGIC) != m_cfg.magic)
            continue;
         long id = PositionGetInteger(POSITION_IDENTIFIER);
         int k = -1;
         for(int j = ArraySize(m_open) - 1; j >= 0; j--)
            if(m_open[j].id == id)
               k = j;
         if(k < 0 || m_open[k].managed || m_open[k].risk <= 0)
            continue;
         double price = m_open[k].dir > 0 ? q.bid : q.ask;
         if(m_open[k].dir * (price - m_open[k].entry) < m_cfg.be_r * m_open[k].risk)
            continue;
         m_open[k].managed = true;
         double vol = PositionGetDouble(POSITION_VOLUME), tp = PositionGetDouble(POSITION_TP);
         double step = SymbolInfoDouble(m_cfg.symbol, SYMBOL_VOLUME_STEP), minLot = SymbolInfoDouble(m_cfg.symbol, SYMBOL_VOLUME_MIN);
         if(m_cfg.partial_pct > 0 && (!m_cfg.partial_counter_only || m_open[k].counter) && step > 0)
           {
            double part = MathFloor(vol * m_cfg.partial_pct / 100.0 / step + 1e-9) * step;
            if(part + 1e-9 >= minLot && vol - part + 1e-9 >= minLot)
               m_trade.PositionClosePartial(t, NormalizeDouble(part, 2));
           }
         if(PositionSelectByTicket(t))
            m_trade.PositionModify(t, Norm(m_open[k].entry), tp);
        }
     }

   string            SkipWhy(const double tp, const double risk, const double reward, const double minRr) const
     {
      if(tp <= 0)
         return "SKIP_NO_TARGET";
      if(risk < m_cfg.min_risk || risk > m_cfg.max_risk)
         return "SKIP_RISK";
      if(reward < minRr * risk)
         return "SKIP_RR";
      return "";
     }

   // ICT: cấu trúc vừa chuyển sang chiều dir → đóng vị thế ngược chiều đang giữ và hủy kèo chờ ngược chiều
   void              CloseOpposite(const int dir)
     {
      if(m_setup.on && m_setup.dir != dir)
         Cancel("REVERSE");
      for(int i = PositionsTotal() - 1; i >= 0; i--)
        {
         ulong t = PositionGetTicket(i);
         if(t == 0 || PositionGetString(POSITION_SYMBOL) != m_cfg.symbol || PositionGetInteger(POSITION_MAGIC) != m_cfg.magic)
            continue;
         int pdir = PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY ? 1 : -1;
         if(pdir != dir && m_trade.PositionClose(t) && m_log != NULL)
            m_log.Setup(SideName(pdir), false, false, "MSS", 0, 0, 0, "CLOSE_REVERSE");
        }
     }

   // ICT kiểu A: vào ngay giá thị trường lúc nến MSS đóng; bỏ nếu lời tới vùng thanh khoản đối diện < min_rr × rủi ro
   void              OnIctMarket(const int dir, const double sl, const double tp, const double minRr, const bool counter)
     {
      if(HasPosition() || m_setup.on || !InHours(TimeCurrent()))
         return;
      MqlTick q;
      if(!SymbolInfoTick(m_cfg.symbol, q) || (m_cfg.max_spread > 0 && q.ask - q.bid > m_cfg.max_spread))
         return;
      double entry = dir > 0 ? q.ask : q.bid, risk = dir * (entry - sl);
      m_setups++;
      string why = SkipWhy(tp, risk, dir * (tp - entry), minRr);
      if(why != "")
        {
         if(m_log != NULL)
            m_log.Setup(SideName(dir), true, true, "MSS", entry, sl, tp, why);
         return;
        }
      double volume = Volume(risk);
      if(volume <= 0)
         return;
      m_setup.on = true;   // để OnDeal ghi kế hoạch của lệnh này
      m_setup.dir = dir;
      m_setup.level_type = SB_LEVEL_FVG;
      m_setup.made = TimeCurrent();
      m_setup.entry = entry;
      m_setup.sl = Norm(sl);
      m_setup.tp = Norm(tp);
      m_setup.counter = counter;
      m_setup.ticket = 0;
      bool ok = dir > 0 ? m_trade.Buy(volume, m_cfg.symbol, 0, m_setup.sl, m_setup.tp, "SB-MSS")
                : m_trade.Sell(volume, m_cfg.symbol, 0, m_setup.sl, m_setup.tp, "SB-MSS");
      if(m_log != NULL)
         m_log.Setup(SideName(dir), true, true, "MSS", entry, m_setup.sl, m_setup.tp, ok ? "MARKET" : "MARKET_FAILED");
      m_setup.on = false;
      if(ok)
         m_placed++;
     }

   // ICT kiểu B: lệnh chờ giới hạn ở mép FVG, sống tới khi giá chạm chốt lời / chạm dừng lỗ trước khi khớp / hết hạn
   void              OnIctLimit(const int dir, const double entry, const double sl, const double tp, const double minRr, const datetime expires,
                                const bool counter)
     {
      if(HasPosition() || !InHours(TimeCurrent()))
         return;
      double risk = dir * (entry - sl);
      m_setups++;
      string why = SkipWhy(tp, risk, dir * (tp - entry), minRr);
      if(why != "")
        {
         if(m_log != NULL)
            m_log.Setup(SideName(dir), true, true, "FVG", entry, sl, tp, why);
         return;
        }
      if(m_setup.on)
         Cancel("REPLACED");
      m_setup.on = true;
      m_setup.dir = dir;
      m_setup.level_type = SB_LEVEL_FVG;
      m_setup.made = TimeCurrent();
      m_setup.expires = expires;
      m_setup.entry = Norm(entry);
      m_setup.sl = Norm(sl);
      m_setup.tp = Norm(tp);
      m_setup.leg_end = 0;
      m_setup.ticket = 0;
      m_setup.cancel_on_tp = true;
      m_setup.cancel_on_sl = true;
      m_setup.counter = counter;
      if(m_log != NULL)
         m_log.Setup(SideName(dir), true, true, "FVG", m_setup.entry, m_setup.sl, m_setup.tp, "SETUP");
     }

   void              OnDeal(const ulong deal)
     {
      if(!HistoryDealSelect(deal) || HistoryDealGetString(deal, DEAL_SYMBOL) != m_cfg.symbol || HistoryDealGetInteger(deal, DEAL_MAGIC) != m_cfg.magic)
         return;
      long entry = HistoryDealGetInteger(deal, DEAL_ENTRY);
      long id = HistoryDealGetInteger(deal, DEAL_POSITION_ID);
      double price = HistoryDealGetDouble(deal, DEAL_PRICE), comm = HistoryDealGetDouble(deal, DEAL_COMMISSION);
      if(entry == DEAL_ENTRY_IN)
        {
         int k = ArraySize(m_open);
         ArrayResize(m_open, k + 1);
         m_open[k].id = id;
         m_open[k].dir = HistoryDealGetInteger(deal, DEAL_TYPE) == DEAL_TYPE_BUY ? 1 : -1;
         m_open[k].level_type = m_setup.level_type;
         m_open[k].made = m_setup.made;
         m_open[k].time = (datetime)HistoryDealGetInteger(deal, DEAL_TIME);
         m_open[k].entry_plan = m_setup.entry;
         m_open[k].entry = price;
         m_open[k].sl = m_setup.sl;
         m_open[k].tp = m_setup.tp;
         m_open[k].comm = comm;
         m_open[k].risk = MathAbs(m_setup.entry - m_setup.sl);
         m_open[k].vol0 = HistoryDealGetDouble(deal, DEAL_VOLUME);
         m_open[k].rsum = 0;
         m_open[k].profit = m_open[k].swap = 0;
         m_open[k].commsum = comm;
         m_open[k].managed = false;
         m_open[k].counter = m_setup.counter;
         int day = DayOf(TimeCurrent());
         if(day != m_day)
           {
            m_day = day;
            m_dayFills = 0;
           }
         m_dayFills++;
         m_setup.on = false;
         m_setup.ticket = 0;
         return;
        }
      if(entry != DEAL_ENTRY_OUT && entry != DEAL_ENTRY_OUT_BY)
         return;
      int k = -1;
      for(int j = ArraySize(m_open) - 1; j >= 0; j--)
         if(m_open[j].id == id)
            k = j;
      if(k < 0)
         return;   // vị thế có từ trước khi bật bot: không tính
      // R theo rủi ro KẾ HOẠCH (giá đặt − dừng lỗ), là rủi ro dùng để tính lot; khớp lệch giá (nhảy giá qua mức) không làm R phình to.
      // Đóng một phần: cộng dồn R theo tỉ lệ khối lượng, chỉ ghi lệnh khi vị thế đã đóng hết.
      double risk = m_open[k].risk;
      double dv = HistoryDealGetDouble(deal, DEAL_VOLUME);
      m_open[k].rsum += (risk > 0 && m_open[k].vol0 > 0) ? m_open[k].dir * (price - m_open[k].entry) / risk * dv / m_open[k].vol0 : 0;
      m_open[k].profit += HistoryDealGetDouble(deal, DEAL_PROFIT);
      m_open[k].swap += HistoryDealGetDouble(deal, DEAL_SWAP);
      m_open[k].commsum += comm;
      for(int q = PositionsTotal() - 1; q >= 0; q--)
         if(PositionGetTicket(q) > 0 && PositionGetInteger(POSITION_IDENTIFIER) == id)
            return;   // còn khối lượng mở: chờ lần đóng cuối
      double profit = m_open[k].profit, swap = m_open[k].swap, commAll = m_open[k].commsum;
      double r = m_open[k].rsum;
      long reason = HistoryDealGetInteger(deal, DEAL_REASON);
      string why = reason == DEAL_REASON_SL ? "SL" : reason == DEAL_REASON_TP ? "TP" : reason == DEAL_REASON_SO ? "STOPOUT" : "OTHER";
      int s = m_open[k].dir > 0 ? 0 : 1;
      m_n[s]++;
      m_r[s] += r;
      m_usd[s] += profit + swap + commAll;
      if(profit + swap + commAll > 0)
         m_w[s]++;
      if(m_log != NULL)
         m_log.Trade(m_open[k].made, m_open[k].time, SideName(m_open[k].dir), LevelName(m_open[k].level_type), m_open[k].entry_plan,
                     m_open[k].entry, m_open[k].sl, m_open[k].tp, price, why + (m_open[k].managed ? "_BE" : ""), m_open[k].vol0, risk, r, profit,
                     swap, commAll);
      int n = ArraySize(m_open);
      for(int j = k; j < n - 1; j++)
         m_open[j] = m_open[j + 1];
      ArrayResize(m_open, n - 1);
     }

   string            Summary() const
     {
      int n = m_n[0] + m_n[1];
      return StringFormat("breaks=%d placed=%d trades=%d wins=%d r=%.2f r_per_trade=%.3f usd=%.2f buy=%d/%d/%.2fR/%.2fusd sell=%d/%d/%.2fR/%.2fusd "
                          "skip_sweep=%d skip_htf=%d skip_level=%d skip_risk=%d skip_tpnear=%d skip_hours=%d skip_inpos=%d",
                          m_setups, m_placed, n, m_w[0] + m_w[1], m_r[0] + m_r[1], n > 0 ? (m_r[0] + m_r[1]) / n : 0, m_usd[0] + m_usd[1],
                          m_n[0], m_w[0], m_r[0], m_usd[0], m_n[1], m_w[1], m_r[1], m_usd[1],
                          m_skip[0], m_skip[1], m_skip[2], m_skip[3], m_skip[4], m_skip[5], m_skip[6]);
     }

   string            Panel() const
     {
      int n = m_n[0] + m_n[1];
      string st = m_setup.on ? StringFormat("Kèo %s tại %.3f, dừng lỗ %.3f, chốt lời %.3f (%s)", m_setup.dir > 0 ? "MUA" : "BÁN", m_setup.entry,
                                            m_setup.sl, m_setup.tp, m_setup.ticket > 0 ? "đã đặt lệnh chờ" : "chờ đặt") : "Chưa có kèo";
      return StringFormat("%s\nĐã đóng %d lệnh (%d lời) | tổng %.2fR | Mua %.2fR | Bán %.2fR | %.2f USD", st, n, m_w[0] + m_w[1],
                          m_r[0] + m_r[1], m_r[0], m_r[1], m_usd[0] + m_usd[1]);
     }
  };

#endif
