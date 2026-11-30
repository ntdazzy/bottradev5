// R411SnR.mqh — phát hiện Rare SnR (Classic, GAP, Doji) và luật hết hiệu lực riêng của từng họ.
// Nguồn: Rare SnR tr.1-3 (Classic), tr.8-9 (GAP UL/LL), tr.19 (Doji); SPEC R411 mục 7, 43.6, 43.7.
// Chỉ đọc chuỗi nến đã đóng; không gửi lệnh.
#ifndef R411_SNR_MQH
#define R411_SNR_MQH

#include "R411Types.mqh"
#include "R411Series.mqh"

bool R411Bull(double o, double c) { return c > o; }
bool R411Bear(double o, double c) { return c < o; }

// Khởi tạo vùng mới với giá trị mặc định (không dùng ZeroMemory vì cấu trúc có chuỗi).
void R411ZoneInit(R411Zone &z, int tf, int family, int role, int origin, datetime origin_time, int known, datetime known_at)
  {
   z.tf = tf;
   z.family = family;
   z.role0 = role;
   z.role = role;
   z.bottom = 0.0;
   z.top = 0.0;
   z.level = 0.0;
   z.ul = 0.0;
   z.ll = 0.0;
   z.aux = 0.0;
   z.has_ul = false;
   z.has_aux = false;
   z.true_gap = false;
   z.origin = origin;
   z.origin_time = origin_time;
   z.known = known;
   z.known_at = known_at;
   z.atr = 0.0;
   z.strength = 0.0;
   z.version = 1;
   z.members = 0;
   z.epoch = 0;
   z.state = R411_ZS_FRESH;
   z.touches = 0;
   z.stamp = -1;
   z.id = "";
  }

void R411ZoneMakeId(R411Zone &z)
  {
   z.id = R411TfName(z.tf) + "|" + R411FamilyName(z.family) + "|" + R411TimeStr(z.origin_time) + "|v" + IntegerToString(z.version);
  }

// Cặp nến (j-1, j): Classic V/A hoặc GAP tăng/giảm (SPEC 43.6). Trả true nếu tạo vùng.
bool R411DetectRarePair(const CR411Series &s, int j, R411Zone &z)
  {
   if(j < 1)
      return false;
   int i = j - 1;
   double ao = s.O(i), ac = s.C(i), zo = s.O(j), zc = s.C(j);
   int fam = -1, role = 0;
   if(R411Bear(ao, ac) && R411Bull(zo, zc))
     {
      fam = R411_FAM_CLASSIC_V;
      role = R411_SUP;
     }
   else
      if(R411Bull(ao, ac) && R411Bear(zo, zc))
        {
         fam = R411_FAM_CLASSIC_A;
         role = R411_RES;
        }
      else
         if(R411Bull(ao, ac) && R411Bull(zo, zc))
           {
            fam = R411_FAM_GAP_BULL;
            role = R411_SUP;
           }
         else
            if(R411Bear(ao, ac) && R411Bear(zo, zc))
              {
               fam = R411_FAM_GAP_BEAR;
               role = R411_RES;
              }
   if(fam < 0)
      return false;
   R411ZoneInit(z, s.Tf(), fam, role, i, s.T(i), j, s.Tc(j));
   z.atr = s.AtrD(i);
   z.strength = MathMax(MathAbs(ac - ao), MathAbs(zc - zo)) / s.AtrD(i);
   z.level = ac;
   if(fam == R411_FAM_CLASSIC_V || fam == R411_FAM_CLASSIC_A)
     {
      // Classic: mức = giá đóng nến 1, kéo qua giá mở nến 2 (Rare tr.1-2).
      z.bottom = ac;
      z.top = ac;
      z.aux = zo;
      z.has_aux = true;
     }
   else
     {
      // GAP: UL/LL theo hình vẽ Rare tr.8-9. Tăng: UL = râu trên nến 1, LL = râu dưới nến 2.
      // Giảm: UL = râu trên nến 2, LL = râu dưới nến 1.
      if(fam == R411_FAM_GAP_BULL)
        {
         z.ul = s.H(i);
         z.ll = s.L(j);
         z.true_gap = (z.ll > z.ul);
        }
      else
        {
         z.ul = s.H(j);
         z.ll = s.L(i);
         z.true_gap = (z.ul < z.ll);
        }
      z.has_ul = true;
      z.bottom = MathMin(z.ul, z.ll);
      z.top = MathMax(z.ul, z.ll);
     }
   R411ZoneMakeId(z);
   return true;
  }

// Doji SnR: nến động lực – doji – nến động lực đóng vượt doji (Rare tr.19). Nến j là nến thứ ba.
bool R411DetectDoji(const CR411Series &s, int j, R411Zone &z)
  {
   if(j < 2)
      return false;
   int p = j - 2, d = j - 1, q = j;
   double rng = MathMax(s.H(d) - s.L(d), 1e-9);
   if(!(MathAbs(s.C(d) - s.O(d)) <= R411_DOJI_BODY * rng))
      return false;
   if(!(MathAbs(s.C(p) - s.O(p)) >= R411_DOJI_MOMENTUM * s.AtrD(p)))
      return false;
   if(!(MathAbs(s.C(q) - s.O(q)) >= R411_DOJI_MOMENTUM * s.AtrD(q)))
      return false;
   int fam = -1, role = 0;
   if(R411Bull(s.O(p), s.C(p)) && R411Bull(s.O(q), s.C(q)) && s.C(q) > s.H(d))
     {
      fam = R411_FAM_DOJI_BULL;
      role = R411_SUP;
     }
   else
      if(R411Bear(s.O(p), s.C(p)) && R411Bear(s.O(q), s.C(q)) && s.C(q) < s.L(d))
        {
         fam = R411_FAM_DOJI_BEAR;
         role = R411_RES;
        }
   if(fam < 0)
      return false;
   R411ZoneInit(z, s.Tf(), fam, role, d, s.T(d), j, s.Tc(j));
   z.bottom = s.L(d);
   z.top = s.H(d);
   z.level = s.O(q);
   z.aux = s.C(q);
   z.has_aux = true;
   z.atr = s.AtrD(d);
   z.strength = MathAbs(s.C(q) - s.O(q)) / s.AtrD(q);
   R411ZoneMakeId(z);
   return true;
  }

// Luật hết hiệu lực của họ Rare cho vai hiện tại, xét bằng giá đóng của nến khung vùng (SPEC 43.7).
bool R411RareInvalid(const R411Zone &z, double close)
  {
   switch(z.family)
     {
      case R411_FAM_CLASSIC_V:
      case R411_FAM_CLASSIC_A:
         // SOURCE_RARE_SNR tr.4-5: đóng qua mức là phá.
         return (z.role > 0) ? (close < z.level) : (close > z.level);
      case R411_FAM_GAP_BULL:
      case R411_FAM_GAP_BEAR:
         // SOURCE_RARE_SNR tr.8-9 (chủ bot chốt 2026-10-01): SELL hết hiệu lực khi đóng trên UL; BUY hết hiệu lực khi đóng dưới LL.
         // So thẳng với UL/LL, không với biên dải, để đúng cả khi hai râu không chồng nhau (khoảng trống giá thật).
         return (z.role > 0) ? (close < z.ll) : (close > z.ul);
      case R411_FAM_DOJI_BULL:
      case R411_FAM_DOJI_BEAR:
         // AMBIGUOUS_SOURCE: PDF không nêu; lựa chọn tạm là đóng ra ngoài biên cây doji.
         return (z.role > 0) ? (close < z.bottom) : (close > z.top);
     }
   return false;
  }

#endif
