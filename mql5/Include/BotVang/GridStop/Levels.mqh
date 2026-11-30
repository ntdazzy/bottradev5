// Cản gần nhất để chốt lời GridStop: đỉnh/đáy sóng đã xác nhận trên M15, M30, H1, H4.
// Đỉnh sóng = nến có giá cao hơn hẳn 'wing' nến mỗi bên; đáy sóng ngược lại. Chỉ dùng nến đã đóng và chỉ nhận đỉnh/đáy khi
// đủ 'wing' nến bên phải đã đóng (không nhìn trước). Xét 'lookback' nến đã đóng gần nhất mỗi khung.
// Danh sách đỉnh/đáy chỉ tính lại khi có nến M15 mới (nến M30/H1/H4 mới luôn trùng lúc có nến M15 mới), nên lúc rải lưới
// bot chỉ dò một mảng nhỏ có sẵn, không phải đọc lại nến.
#ifndef BOTVANG_GRIDSTOP_LEVELS_MQH
#define BOTVANG_GRIDSTOP_LEVELS_MQH

class CGsLevels
  {
private:
   string            m_symbol;
   int               m_wing;
   int               m_lookback;
   datetime          m_bar;      // nến M15 lúc tính danh sách (0 = chưa có / lần trước thiếu dữ liệu)
   double            m_highs[];
   double            m_lows[];

   // Gom đỉnh và đáy sóng của một khung; false nếu chưa đọc được nến
   bool              Collect(const ENUM_TIMEFRAMES tf, double &highs[], double &lows[]) const
     {
      MqlRates r[];
      ArraySetAsSeries(r, true);
      int n = CopyRates(m_symbol, tf, 1, m_lookback + m_wing, r);   // bỏ nến đang chạy
      if(n <= 2 * m_wing)
         return false;
      for(int j = m_wing; j < n - m_wing; j++)
        {
         bool hi = true, lo = true;
         for(int m = 1; m <= m_wing && (hi || lo); m++)
           {
            hi = hi && r[j].high > r[j - m].high && r[j].high > r[j + m].high;
            lo = lo && r[j].low < r[j - m].low && r[j].low < r[j + m].low;
           }
         if(hi)
           {
            int k = ArraySize(highs);
            ArrayResize(highs, k + 1, 64);
            highs[k] = r[j].high;
           }
         if(lo)
           {
            int k = ArraySize(lows);
            ArrayResize(lows, k + 1, 64);
            lows[k] = r[j].low;
           }
        }
      return true;
     }

public:
                     CGsLevels() : m_wing(3), m_lookback(100), m_bar(0) {}

   void              Init(const string symbol, const int wing, const int lookback)
     {
      m_symbol = symbol;
      m_wing = wing;
      m_lookback = lookback;
      m_bar = 0;
     }

   // Tính lại danh sách khi có nến M15 mới (gọi thường xuyên được: không có nến mới thì chỉ đọc giờ nến)
   void              Refresh()
     {
      datetime bar = iTime(m_symbol, PERIOD_M15, 0);
      if(bar != 0 && bar == m_bar)
         return;
      ArrayResize(m_highs, 0);
      ArrayResize(m_lows, 0);
      bool ok = Collect(PERIOD_M15, m_highs, m_lows);
      ok = Collect(PERIOD_M30, m_highs, m_lows) && ok;
      ok = Collect(PERIOD_H1, m_highs, m_lows) && ok;
      ok = Collect(PERIOD_H4, m_highs, m_lows) && ok;
      m_bar = ok ? bar : 0;   // thiếu dữ liệu khung nào thì lần sau đọc lại
     }

   // Đỉnh sóng thấp nhất mà >= from (cản trên gần nhất); 0 = không có. Dùng danh sách có sẵn (Refresh chạy ở bộ hẹn giờ).
   double            NearestAbove(const double from) const
     {
      double best = 0.0;
      for(int i = 0; i < ArraySize(m_highs); i++)
         if(m_highs[i] >= from && (best == 0.0 || m_highs[i] < best))
            best = m_highs[i];
      return best;
     }

   // Đáy sóng cao nhất mà <= from (cản dưới gần nhất); 0 = không có
   double            NearestBelow(const double from) const
     {
      double best = 0.0;
      for(int i = 0; i < ArraySize(m_lows); i++)
         if(m_lows[i] <= from && (best == 0.0 || m_lows[i] > best))
            best = m_lows[i];
      return best;
     }
  };

#endif
