// Mô hình ICT "A+" của kênh qdungtrade (đối chiếu video bởi Fable và lệnh mẫu 18/9, 23/9/2026), chỉ dùng nến đã đóng:
//  1. Vùng thanh khoản:
//     - đỉnh/đáy bằng nhau: hai nến trong 24 nến gần nhất có đỉnh (đáy) cách nhau không quá eq_tol giá và không nến nào ở giữa
//       vượt qua (ví dụ 18/9: đáy 14:20 = 4343,29 và 14:25 = 4342,93);
//     - đỉnh/đáy sóng cũ (pivot swing_n nến mỗi bên), đỉnh/đáy ngày hôm trước, đỉnh/đáy phiên Á (giờ sàn asia_from..asia_to).
//  2. Quét: râu nến xuyên qua vùng ít nhất sweep_min giá rồi đóng ngược lại bên trong (hoặc đóng lại trong 3 nến).
//  3. Chuyển cấu trúc (MSS): trong vòng mss_within nến sau cú quét, một nến đóng vượt GIÁ MỞ CỬA của chuỗi nến ngược màu liền
//     trước ("đóng phá qua chuỗi nến giảm"), thân nến ≥ disp_atr × ATR(14) (ví dụ 18/9: chuỗi nến giảm 14:25 mở 4352,44 →
//     nến 14:35 đóng 4353,00).
//  4. Tín hiệu: chiều, giá đóng nến MSS, cực trị cú quét (dừng lỗ). Chốt lời = vùng thanh khoản đối diện gần nhất mà vẫn
//     cách điểm vào ít nhất min_rr × rủi ro (do bộ đặt lệnh chọn bằng Target()).
#ifndef BOTVANG_SMCBOT_ICT_MQH
#define BOTVANG_SMCBOT_ICT_MQH

#include <BotVang/SmcBot/Series.mqh>

struct SbPool
  {
   double            price;
   int               side;      // +1 đỉnh (thanh khoản phía mua), −1 đáy (phía bán)
   int               kind;      // 0 ngày trước, 1 phiên Á, 2 đỉnh/đáy bằng nhau, 3 đỉnh/đáy sóng cũ
   int               made;      // chỉ số nến lúc vùng có hiệu lực
   bool              taken;
  };

struct SbIctSignal
  {
   bool              valid;
   int               dir;       // +1 mua (đã quét đáy), −1 bán
   int               i;         // nến MSS
   double            close;
   double            sweep_ext;
   int               pool_kind;
  };

class CSbIct
  {
private:
   int               m_asiaFrom, m_asiaTo, m_swingN, m_mssWithin;
   double            m_eqTol, m_dispAtr, m_sweepMin;
   SbPool            m_p[];
   int               m_np;
   bool              m_sw[2];        // [0] đã quét đáy (chờ mua), [1] đã quét đỉnh (chờ bán)
   int               m_swBar[2];
   double            m_swExt[2];
   int               m_swKind[2];
   bool              m_pend[2];      // râu xuyên nhưng đóng ngoài: chờ đóng lại bên trong trong 3 nến
   int               m_pendBar[2];
   double            m_pendLevel[2];
   double            m_pendExt[2];
   int               m_pendKind[2];
   datetime          m_day;
   double            m_dayHi, m_dayLo;
   bool              m_asiaDone;
   double            m_asiaHi, m_asiaLo;

   void              Add(const double price, const int side, const int kind, const int i)
     {
      for(int k = 0; k < m_np; k++)   // trùng vùng cùng phía còn hiệu lực: bỏ
         if(!m_p[k].taken && m_p[k].side == side && MathAbs(m_p[k].price - price) <= m_eqTol)
            return;
      if(m_np >= 300)
        {
         for(int k = 1; k < m_np; k++)
            m_p[k - 1] = m_p[k];
         m_np--;
        }
      ArrayResize(m_p, m_np + 1, 64);
      m_p[m_np].price = price;
      m_p[m_np].side = side;
      m_p[m_np].kind = kind;
      m_p[m_np].made = i;
      m_p[m_np].taken = false;
      m_np++;
     }

   void              DropKind(const int kind)
     {
      int keep = 0;
      for(int k = 0; k < m_np; k++)
         if(m_p[k].kind != kind)
            m_p[keep++] = m_p[k];
      m_np = keep;
      ArrayResize(m_p, m_np, 64);
     }

   // Đỉnh/đáy bằng nhau giữa nến i và một nến j trong 24 nến trước, không nến nào ở giữa vượt qua
   void              EqualLevels(const CSbSeries &S, const int i)
     {
      double hiBetween = 0, loBetween = 0;
      for(int j = i - 1; j >= 1 && j >= i - 24; j--)
        {
         if(j < i - 1)
           {
            hiBetween = hiBetween == 0 ? S.b[j + 1].h : MathMax(hiBetween, S.b[j + 1].h);
            loBetween = loBetween == 0 ? S.b[j + 1].l : MathMin(loBetween, S.b[j + 1].l);
           }
         double top = MathMax(S.b[i].h, S.b[j].h), bot = MathMin(S.b[i].l, S.b[j].l);
         if(MathAbs(S.b[i].h - S.b[j].h) <= m_eqTol && (j == i - 1 || hiBetween <= top))
            Add(top, 1, 2, i);
         if(MathAbs(S.b[i].l - S.b[j].l) <= m_eqTol && (j == i - 1 || loBetween >= bot))
            Add(bot, -1, 2, i);
        }
     }

   // Đỉnh/đáy sóng cũ: pivot m_swingN nến mỗi bên ở nến p = i − m_swingN
   void              Swings(const CSbSeries &S, const int i)
     {
      int p = i - m_swingN;
      if(p - m_swingN < 0)
         return;
      bool ph = true, pl = true;
      for(int k = 1; k <= m_swingN; k++)
        {
         if(S.b[p].h < S.b[p - k].h || S.b[p].h <= S.b[p + k].h)
            ph = false;
         if(S.b[p].l > S.b[p - k].l || S.b[p].l >= S.b[p + k].l)
            pl = false;
        }
      if(ph)
         Add(S.b[p].h, 1, 3, i);
      if(pl)
         Add(S.b[p].l, -1, 3, i);
     }

   void              Sessions(const CSbSeries &S, const int i)
     {
      datetime t = S.b[i].t, day = t - t % 86400;
      if(day != m_day)
        {
         if(m_day > 0 && m_dayHi > 0)
           {
            DropKind(0);
            Add(m_dayHi, 1, 0, i);
            Add(m_dayLo, -1, 0, i);
           }
         m_day = day;
         m_dayHi = m_dayLo = 0;
         m_asiaDone = false;
         m_asiaHi = m_asiaLo = 0;
        }
      int hour = (int)((t - day) / 3600);
      if(hour >= m_asiaFrom && hour < m_asiaTo)
        {
         m_asiaHi = m_asiaHi == 0 ? S.b[i].h : MathMax(m_asiaHi, S.b[i].h);
         m_asiaLo = m_asiaLo == 0 ? S.b[i].l : MathMin(m_asiaLo, S.b[i].l);
        }
      else
         if(hour >= m_asiaTo && !m_asiaDone && m_asiaHi > 0)
           {
            DropKind(1);
            Add(m_asiaHi, 1, 1, i);
            Add(m_asiaLo, -1, 1, i);
            m_asiaDone = true;
           }
     }

   void              Swept(const int d, const int i, const double ext, const int kind)
     {
      if(m_sw[d] && i - m_swBar[d] <= m_mssWithin)
        {
         m_swExt[d] = d == 0 ? MathMin(m_swExt[d], ext) : MathMax(m_swExt[d], ext);
         m_swBar[d] = i;
         return;
        }
      m_sw[d] = true;
      m_swBar[d] = i;
      m_swExt[d] = ext;
      m_swKind[d] = kind;
     }

   void              Sweeps(const CSbSeries &S, const int i)
     {
      for(int k = 0; k < m_np; k++)
        {
         if(m_p[k].taken || m_p[k].made >= i)
            continue;
         int d = m_p[k].side < 0 ? 0 : 1;
         bool pierce = m_p[k].side < 0 ? S.b[i].l < m_p[k].price : S.b[i].h > m_p[k].price;
         if(!pierce)
            continue;
         m_p[k].taken = true;
         double depth = m_p[k].side < 0 ? m_p[k].price - S.b[i].l : S.b[i].h - m_p[k].price;
         if(depth < m_sweepMin)
            continue;
         double ext = m_p[k].side < 0 ? S.b[i].l : S.b[i].h;
         bool back = m_p[k].side < 0 ? S.b[i].c > m_p[k].price : S.b[i].c < m_p[k].price;
         if(back)
            Swept(d, i, ext, m_p[k].kind);
         else
           {
            m_pend[d] = true;
            m_pendBar[d] = i;
            m_pendLevel[d] = m_p[k].price;
            m_pendExt[d] = ext;
            m_pendKind[d] = m_p[k].kind;
           }
        }
      for(int d = 0; d < 2; d++)
        {
         if(!m_pend[d] || m_pendBar[d] >= i)
            continue;
         m_pendExt[d] = d == 0 ? MathMin(m_pendExt[d], S.b[i].l) : MathMax(m_pendExt[d], S.b[i].h);
         if(d == 0 ? S.b[i].c > m_pendLevel[d] : S.b[i].c < m_pendLevel[d])
           {
            Swept(d, i, m_pendExt[d], m_pendKind[d]);
            m_pend[d] = false;
           }
         else
            if(i - m_pendBar[d] >= 3)
               m_pend[d] = false;
        }
     }

   // Giá mở cửa của chuỗi nến ngược màu liền trước nến i (mua: chuỗi nến giảm → giá mở của nến giảm đầu chuỗi); 0 nếu không có
   double            SeriesOpen(const CSbSeries &S, const int i, const int dir) const
     {
      int k = i - 1;
      while(k >= 0 && !(dir > 0 ? S.b[k].c < S.b[k].o : S.b[k].c > S.b[k].o) && k > i - 12)
         k--;   // bỏ qua các nến cùng màu nằm giữa
      if(k < 0 || k <= i - 12)
         return 0;
      double lvl = S.b[k].o;
      while(k - 1 >= 0 && (dir > 0 ? S.b[k - 1].c < S.b[k - 1].o : S.b[k - 1].c > S.b[k - 1].o))
        {
         k--;
         lvl = dir > 0 ? MathMax(lvl, S.b[k].o) : MathMin(lvl, S.b[k].o);
        }
      return lvl;
     }

public:
   void              Init(const int asiaFrom, const int asiaTo, const double eqTol, const double sweepMin, const double dispAtr, const int mssWithin,
                          const int swingN)
     {
      m_asiaFrom = asiaFrom;
      m_asiaTo = asiaTo;
      m_eqTol = eqTol;
      m_sweepMin = sweepMin;
      m_dispAtr = dispAtr;
      m_mssWithin = mssWithin;
      m_swingN = swingN;
      m_np = 0;
      ArrayResize(m_p, 0, 64);
      for(int d = 0; d < 2; d++)
        {
         m_sw[d] = false;
         m_pend[d] = false;
        }
      m_day = 0;
      m_dayHi = m_dayLo = 0;
      m_asiaDone = false;
      m_asiaHi = m_asiaLo = 0;
     }

   // Vùng thanh khoản đối diện gần nhất chưa bị lấy, cách giá ít nhất minDist: mua → đỉnh trên giá; bán → đáy dưới giá
   double            Target(const int dir, const double price, const double minDist) const
     {
      double best = 0;
      for(int k = 0; k < m_np; k++)
        {
         if(m_p[k].taken || m_p[k].side != dir)
            continue;
         double d = dir * (m_p[k].price - price);
         if(d < minDist)
            continue;
         if(best == 0 || d < dir * (best - price))
            best = m_p[k].price;
        }
      return best;
     }

   // Gọi sau khi thêm nến i (đã đóng). Trả về tín hiệu MSS (nếu có) trong sig.
   void              OnBar(const CSbSeries &S, const int i, SbIctSignal &sig)
     {
      sig.valid = false;
      Sessions(S, i);
      Sweeps(S, i);
      EqualLevels(S, i);
      Swings(S, i);
      m_dayHi = m_dayHi == 0 ? S.b[i].h : MathMax(m_dayHi, S.b[i].h);
      m_dayLo = m_dayLo == 0 ? S.b[i].l : MathMin(m_dayLo, S.b[i].l);
      for(int d = 0; d < 2; d++)
        {
         if(!m_sw[d])
            continue;
         if(i - m_swBar[d] > m_mssWithin)
           {
            m_sw[d] = false;
            continue;
           }
         int dir = d == 0 ? 1 : -1;
         if(m_swBar[d] < i && (dir > 0 ? S.b[i].c < m_swExt[d] : S.b[i].c > m_swExt[d]))
           {
            m_sw[d] = false;   // đóng vượt cực trị cú quét: cú quét hỏng
            continue;
           }
         if(dir * (S.b[i].c - S.b[i].o) < m_dispAtr * S.b[i].atr)
            continue;
         double lvl = SeriesOpen(S, i, dir);
         if(lvl <= 0 || (dir > 0 ? S.b[i].c <= lvl : S.b[i].c >= lvl))
            continue;
         sig.valid = true;
         sig.dir = dir;
         sig.i = i;
         sig.close = S.b[i].c;
         sig.sweep_ext = m_swExt[d];
         sig.pool_kind = m_swKind[d];
         m_sw[d] = false;
         m_sw[1 - d] = false;
         return;
        }
     }
  };

#endif
