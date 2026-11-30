// Mức hỗ trợ/kháng cự kiểu SNR/MSNR của kênh Trading Miền Trung (Tập 3, khung M30): cặp nến nhấn chìm —
//  - hỗ trợ: nến giảm nhỏ rồi nến tăng mạnh đóng cao hơn giá mở của nến giảm và thân lớn hơn hẳn → mức = giá mở nến giảm;
//  - kháng cự: nến tăng nhỏ rồi nến giảm mạnh đóng thấp hơn giá mở của nến tăng → mức = giá mở nến tăng.
// Mức chỉ dùng được từ sau khi nến thứ hai đóng. Mỗi lần giá quay về chạm là một lần dùng; đóng xuyên qua mức là hỏng.
#ifndef BOTVANG_SMCBOT_KEYLEVELS_MQH
#define BOTVANG_SMCBOT_KEYLEVELS_MQH

#include <BotVang/SmcBot/Series.mqh>

struct SbKey
  {
   int               dir;       // +1 hỗ trợ (chờ mua), −1 kháng cự (chờ bán)
   double            price;
   double            low;       // đáy/đỉnh xa của cặp nến (để đặt dừng lỗ theo cấu trúc)
   int               made;      // chỉ số nến thứ hai của cặp
   int               touches;   // số lần giá đã quay về chạm
   bool              dead;
  };

class CSbKeyLevels
  {
private:
   double            m_dominance;  // thân nến thứ hai phải lớn hơn thân nến thứ nhất bấy nhiêu lần
   int               m_maxAge;     // mức sống tối đa bấy nhiêu nến
   int               m_maxTouches; // dùng tối đa bấy nhiêu lần chạm (1 = chỉ lần đầu)

public:
   SbKey             k[];
   int               n;

   void              Init(const double dominance, const int maxAge, const int maxTouches)
     {
      m_dominance = dominance;
      m_maxAge = maxAge;
      m_maxTouches = maxTouches;
      n = 0;
      ArrayResize(k, 0, 256);
     }

   // Gọi sau khi thêm nến i (đã đóng): cập nhật lần chạm/hỏng của các mức cũ rồi tìm cặp nến mới (i−1, i)
   void              OnBar(const CSbSeries &S, const int i)
     {
      int keep = 0;
      for(int j = 0; j < n; j++)
        {
         if(k[j].made < i)
           {
            bool touched = k[j].dir > 0 ? S.b[i].l <= k[j].price : S.b[i].h >= k[j].price;
            if(touched)
               k[j].touches++;
            if(k[j].dir > 0 ? S.b[i].c < k[j].low : S.b[i].c > k[j].low)
               k[j].dead = true;   // đóng xuyên qua cả cặp nến: mức hỏng
            if(k[j].touches >= m_maxTouches || i - k[j].made > m_maxAge)
               k[j].dead = true;
           }
         if(!k[j].dead)
            k[keep++] = k[j];
        }
      n = keep;
      ArrayResize(k, n, 256);
      if(i < 1)
         return;
      double b1 = MathAbs(S.b[i - 1].c - S.b[i - 1].o), b2 = MathAbs(S.b[i].c - S.b[i].o);
      if(b1 <= 0 || b2 < m_dominance * b1)
         return;
      if(S.b[i - 1].c < S.b[i - 1].o && S.b[i].c > S.b[i].o && S.b[i].c > S.b[i - 1].o)
         Push(1, S.b[i - 1].o, MathMin(S.b[i - 1].l, S.b[i].l), i);
      else
         if(S.b[i - 1].c > S.b[i - 1].o && S.b[i].c < S.b[i].o && S.b[i].c < S.b[i - 1].o)
            Push(-1, S.b[i - 1].o, MathMax(S.b[i - 1].h, S.b[i].h), i);
     }

   void              Push(const int dir, const double price, const double low, const int i)
     {
      ArrayResize(k, n + 1, 256);
      k[n].dir = dir;
      k[n].price = price;
      k[n].low = low;
      k[n].made = i;
      k[n].touches = 0;
      k[n].dead = false;
      n++;
     }

   // Mức còn dùng được gần giá nhất theo chiều dir (0 = cả hai), nằm đúng phía (hỗ trợ dưới Bid, kháng cự trên Ask) và
   // cách giá không quá maxDist; −1 nếu không có
   int               Nearest(const int dir, const double bid, const double ask, const double maxDist) const
     {
      int best = -1;
      double bestD = 0;
      for(int j = 0; j < n; j++)
        {
         if(dir != 0 && k[j].dir != dir)
            continue;
         double d = k[j].dir > 0 ? bid - k[j].price : k[j].price - ask;
         if(d <= 0 || d > maxDist)
            continue;
         if(best < 0 || d < bestD)
           {
            best = j;
            bestD = d;
           }
        }
      return best;
     }
  };

#endif
