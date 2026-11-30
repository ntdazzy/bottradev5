// Dãy nến ĐÃ ĐÓNG của một khung, chỉ số tuyệt đối từ 0 (cũ → mới), kèm ATR(14) Wilder tính tới hết từng nến.
// Chỉ nhận nến đã đóng nên mọi thứ tính từ đây không nhìn trước.
#ifndef BOTVANG_SMCBOT_SERIES_MQH
#define BOTVANG_SMCBOT_SERIES_MQH

struct SbBar
  {
   datetime          t;
   double            o, h, l, c;
   double            atr;
  };

class CSbSeries
  {
private:
   string            m_symbol;
   ENUM_TIMEFRAMES   m_tf;
   double            m_sum;
   int               m_cnt;

   void              Add(const MqlRates &r)
     {
      double tr = r.high - r.low;
      if(n > 0)
         tr = MathMax(tr, MathMax(MathAbs(r.high - b[n - 1].c), MathAbs(r.low - b[n - 1].c)));
      double atr;
      if(m_cnt < 14)
        {
         m_sum += tr;
         m_cnt++;
         atr = m_sum / m_cnt;
        }
      else
         atr = (b[n - 1].atr * 13.0 + tr) / 14.0;
      ArrayResize(b, n + 1, 4096);
      b[n].t = r.time;
      b[n].o = r.open;
      b[n].h = r.high;
      b[n].l = r.low;
      b[n].c = r.close;
      b[n].atr = atr;
      n++;
     }

public:
   SbBar             b[];
   int               n;

   void              Init(const string symbol, const ENUM_TIMEFRAMES tf)
     {
      m_symbol = symbol;
      m_tf = tf;
      m_sum = 0;
      m_cnt = 0;
      n = 0;
      ArrayResize(b, 0, 4096);
     }

   ENUM_TIMEFRAMES   Tf() const { return m_tf; }
   bool              Ready() const { return m_cnt >= 14; }
   datetime          LastTime() const { return n > 0 ? b[n - 1].t : 0; }

   // Nạp các nến đã đóng mới (cũ → mới). Lần đầu nạp tối đa warm nến. Trả về số nến mới; −1 nếu dữ liệu chưa sẵn.
   int               Sync(const int warm)
     {
      datetime closed = iTime(m_symbol, m_tf, 1);
      if(closed <= 0)
         return -1;
      if(n > 0 && closed <= b[n - 1].t)
         return 0;
      MqlRates r[];
      int got;
      if(n == 0)
         got = CopyRates(m_symbol, m_tf, 1, warm, r);
      else
         got = CopyRates(m_symbol, m_tf, b[n - 1].t + PeriodSeconds(m_tf), closed, r);
      if(got <= 0)
         return -1;
      int added = 0;
      for(int k = 0; k < got; k++)
         if(n == 0 || r[k].time > b[n - 1].t)
           {
            Add(r[k]);
            added++;
           }
      return added;
     }
  };

#endif
