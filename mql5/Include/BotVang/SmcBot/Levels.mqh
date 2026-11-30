// Mức vào lệnh của một lần phá cấu trúc (chỉ dùng nến đã đóng tới nến phá):
//  - OB: giá mở cửa cây nến ngược màu cuối cùng tại/trước gốc chân sóng (phá lên: nến giảm cuối cùng → giá mở = đỉnh thân).
//    Đây là "giá mở cửa của cây nến" trong cách vào lệnh SNR/MSNR của kênh Trading Miền Trung.
//  - FVG: mép gần của khoảng trống giá cuối cùng trong chân sóng (phá lên: đáy nến 3 > đỉnh nến 1).
//  - OTE: mức hồi Fibonacci của chân sóng (0,705 = hồi 70,5% từ giá xa nhất về gốc).
// fresh = true: mức phải còn "mới" — từ sau khi hình thành tới nến phá, giá chưa quay lại chạm mức. Sau nến phá, lệnh
// chờ chỉ đặt khi giá còn ở phía bên kia mức (lần quay về đầu tiên mới khớp).
#ifndef BOTVANG_SMCBOT_LEVELS_MQH
#define BOTVANG_SMCBOT_LEVELS_MQH

#include <BotVang/SmcBot/Types.mqh>
#include <BotVang/SmcBot/Series.mqh>

// Giá chưa quay lại chạm mức trong các nến from..to (phá lên: đáy các nến đều cao hơn mức)
bool SbFresh(const CSbSeries &S, const int dir, const double level, const int from, const int to)
  {
   for(int j = from; j <= to; j++)
      if(dir > 0 ? S.b[j].l <= level : S.b[j].h >= level)
         return false;
   return true;
  }

// Trả về true và giá mức nếu tìm được mức hợp lệ cho lần phá e
bool SbLevelPrice(const CSbSeries &S, const SbBreak &e, const int type, const double ote, const bool fresh, double &level)
  {
   int dir = e.dir;
   if(type == SB_LEVEL_OB)
     {
      for(int j = e.origin; j > e.pivot && j >= e.origin - 5; j--)
         if(dir > 0 ? S.b[j].c < S.b[j].o : S.b[j].c > S.b[j].o)
           {
            level = S.b[j].o;
            return !fresh || SbFresh(S, dir, level, e.origin + 1, e.i);
           }
      return false;
     }
   if(type == SB_LEVEL_FVG)
     {
      for(int j = e.i; j >= e.origin + 2; j--)
        {
         double gap = dir > 0 ? S.b[j].l - S.b[j - 2].h : S.b[j - 2].l - S.b[j].h;
         if(gap <= 0.1 * S.b[j].atr)
            continue;
         level = dir > 0 ? S.b[j].l : S.b[j].h;
         return !fresh || j + 1 > e.i || SbFresh(S, dir, level, j + 1, e.i);
        }
      return false;
     }
   if(type == SB_LEVEL_OTE)
     {
      level = e.leg_end - dir * ote * MathAbs(e.leg_end - e.origin_price);
      int endIdx = e.origin;
      for(int j = e.origin; j <= e.i; j++)
         if(dir > 0 ? S.b[j].h >= e.leg_end : S.b[j].l <= e.leg_end)
            endIdx = j;
      return !fresh || endIdx + 1 > e.i || SbFresh(S, dir, level, endIdx + 1, e.i);
     }
   return false;
  }

#endif
