// Cấu trúc giá một khung: đỉnh/đáy pivot N/N (chỉ biết sau khi đủ N nến bên phải đóng), zigzag (đỉnh liền đỉnh giữ cái
// cao hơn, đáy liền đáy giữ cái thấp hơn), phá cấu trúc bằng GIÁ ĐÓNG: BOS = cùng xu hướng, CHoCH = đổi xu hướng.
// Mỗi lần phá ghi lại chân sóng: cực trị (gốc) giữa đỉnh/đáy bị phá và nến phá, giá xa nhất tới nến phá.
#ifndef BOTVANG_SMCBOT_STRUCTURE_MQH
#define BOTVANG_SMCBOT_STRUCTURE_MQH

#include <BotVang/SmcBot/Types.mqh>
#include <BotVang/SmcBot/Series.mqh>

class CSbStructure
  {
private:
   int               m_n;
   int               m_last;          // loại swing cuối trong zigzag: 1 đỉnh, −1 đáy, 0 chưa có
   bool              m_hOk, m_hBroken;
   int               m_hIdx;
   double            m_hPrice;
   bool              m_lOk, m_lBroken;
   int               m_lIdx;
   double            m_lPrice;
   double            m_prevHigh;      // đỉnh xác nhận trước đỉnh hiện tại (để biết chân sóng có quét đỉnh cũ không)
   double            m_prevLow;

   bool              PivotHigh(const CSbSeries &S, const int p) const
     {
      for(int k = 1; k <= m_n; k++)
         if(S.b[p].h < S.b[p - k].h || S.b[p].h <= S.b[p + k].h)
            return false;
      return true;
     }

   bool              PivotLow(const CSbSeries &S, const int p) const
     {
      for(int k = 1; k <= m_n; k++)
         if(S.b[p].l > S.b[p - k].l || S.b[p].l >= S.b[p + k].l)
            return false;
      return true;
     }

   void              AddHigh(const CSbSeries &S, const int p)
     {
      if(m_last == 1 && S.b[p].h <= m_hPrice)
         return;   // đỉnh liền đỉnh: giữ cái cao hơn
      if(m_last != 1 && m_hOk)
         m_prevHigh = m_hPrice;
      m_hOk = true;
      m_hIdx = p;
      m_hPrice = S.b[p].h;
      m_hBroken = false;
      m_last = 1;
     }

   void              AddLow(const CSbSeries &S, const int p)
     {
      if(m_last == -1 && S.b[p].l >= m_lPrice)
         return;
      if(m_last != -1 && m_lOk)
         m_prevLow = m_lPrice;
      m_lOk = true;
      m_lIdx = p;
      m_lPrice = S.b[p].l;
      m_lBroken = false;
      m_last = -1;
     }

   // Chân sóng của lần phá: gốc = cực trị giữa đỉnh/đáy bị phá và nến phá; giá xa nhất = từ gốc tới nến phá
   void              Leg(const CSbSeries &S, SbBreak &e) const
     {
      int from = e.pivot + 1, to = e.i;
      int k = from;
      for(int j = from + 1; j <= to; j++)
         if(e.dir > 0 ? S.b[j].l < S.b[k].l : S.b[j].h > S.b[k].h)
            k = j;
      e.origin = k;
      e.origin_price = e.dir > 0 ? S.b[k].l : S.b[k].h;
      double end = e.dir > 0 ? S.b[k].h : S.b[k].l;
      for(int j = k; j <= to; j++)
         end = e.dir > 0 ? MathMax(end, S.b[j].h) : MathMin(end, S.b[j].l);
      e.leg_end = end;
      // quét thanh khoản: phá lên mà gốc thấp hơn đáy xác nhận trước đó (phá xuống: gốc cao hơn đỉnh trước đó)
      e.swept = e.dir > 0 ? (m_lOk && e.origin_price < m_lPrice) || (m_prevLow > 0 && e.origin_price < m_prevLow)
                : (m_hOk && e.origin_price > m_hPrice) || (m_prevHigh > 0 && e.origin_price > m_prevHigh);
     }

public:
   int               trend;   // 1 tăng, −1 giảm, 0 chưa có

   void              Init(const int n)
     {
      m_n = n;
      m_last = 0;
      m_hOk = m_lOk = false;
      m_hBroken = m_lBroken = false;
      m_prevHigh = m_prevLow = 0;
      trend = 0;
     }

   // Gọi sau khi thêm nến i (đã đóng). Trả về lần phá ở nến này (nếu có) trong e.
   void              OnBar(const CSbSeries &S, const int i, SbBreak &e)
     {
      e.valid = false;
      int p = i - m_n;
      if(p - m_n >= 0)
        {
         bool ph = PivotHigh(S, p), pl = PivotLow(S, p);
         if(ph && pl)
           {
            if(m_last == 1)
              {
               AddLow(S, p);
               AddHigh(S, p);
              }
            else
              {
               AddHigh(S, p);
               AddLow(S, p);
              }
           }
         else
            if(ph)
               AddHigh(S, p);
            else
               if(pl)
                  AddLow(S, p);
        }
      if(m_hOk && !m_hBroken && S.b[i].c > m_hPrice)
        {
         m_hBroken = true;
         e.valid = true;
         e.dir = 1;
         e.initial = trend == 0;
         e.choch = trend == -1;
         e.i = i;
         e.pivot = m_hIdx;
         Leg(S, e);
         trend = 1;
        }
      else
         if(m_lOk && !m_lBroken && S.b[i].c < m_lPrice)
           {
            m_lBroken = true;
            e.valid = true;
            e.dir = -1;
            e.initial = trend == 0;
            e.choch = trend == 1;
            e.i = i;
            e.pivot = m_lIdx;
            Leg(S, e);
            trend = -1;
           }
     }
  };

#endif
