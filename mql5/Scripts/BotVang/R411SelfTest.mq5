// R411SelfTest.mq5 — ca kiểm tra detector M1 của bot R411 (SPEC mục 22, 43.11).
// Ca tự dựng + dữ liệu thật: prefix, restart, soi gương, ca rò rỉ 02/02/2023, vùng H4 hồi quy. Không gửi lệnh.
// Chạy: powershell -NoProfile -ExecutionPolicy Bypass -File scripts\run-script.ps1 -Script BotVang\R411SelfTest -TimeoutMin 60
#property script_show_inputs

#include <BotVang\R411Detector.mqh>

input bool   InpCloseTerminal = false;   // run-script.ps1 tự đặt true
input string InpOnly          = "";      // rỗng = chạy hết; ví dụ "T09" chỉ chạy nhóm đó
input bool   InpVerbose       = false;
input bool   InpRealData      = true;    // tắt để chỉ chạy ca tự dựng

int    g_pass = 0;
int    g_fail = 0;
int    g_run = 0;
string g_failList = "";

void Ac(bool cond, string id, string name, string detail = "")
  {
   if(InpOnly != "" && StringFind(id, InpOnly) != 0)
      return;
   g_run++;
   if(cond)
     {
      g_pass++;
      if(InpVerbose)
         Print("PASS ", id, " — ", name);
     }
   else
     {
      g_fail++;
      g_failList += id + " | " + name + (detail == "" ? "" : " | " + detail) + "\n";
      Print("FAIL ", id, " — ", name, (detail == "" ? "" : " | " + detail));
     }
  }

bool Want(string group) { return InpOnly == "" || StringFind(InpOnly, group) == 0 || StringFind(group, InpOnly) == 0; }

const datetime T0 = D'2024.01.01 00:00:00';

R411Bar Mk(datetime t, double o, double h, double l, double c, int sec)
  {
   R411Bar b;
   b.t = t;
   b.tc = t + sec;
   b.o = o;
   b.h = h;
   b.l = l;
   b.c = c;
   return b;
  }

void Push(R411Bar &arr[], datetime t, double o, double h, double l, double c, int sec)
  {
   int n = ArraySize(arr);
   ArrayResize(arr, n + 1, 256);
   arr[n] = Mk(t, o, h, l, c, sec);
  }

// ---------- Bộ chạy ca tự dựng ----------
class CZoneFx
  {
public:
   CR411Series       s;
   CR411ZoneBook     zb;
   void              Start(int tf) { s.Init(tf); zb.Init(GetPointer(s)); }
   void              Feed(const R411Bar &b)
     {
      if(s.Append(b))
         zb.OnBarClosed(s.Size() - 1);
     }
   bool              Find(string id, R411Zone &z)
     {
      for(int i = 0; i < zb.Count(); i++)
        {
         zb.GetZone(i, z);
         if(z.id == id)
            return true;
        }
      return false;
     }
   int               FindIndex(string id)
     {
      for(int i = 0; i < zb.Count(); i++)
         if(zb.ZoneId(i) == id)
            return i;
      return -1;
     }
   // Chuỗi sự kiện của một vùng dạng "EVENT@time;..."
   string            Events(int zi)
     {
      string out = "";
      R411ZoneEvent e;
      for(int k = 0; k < zb.EventCount(); k++)
        {
         zb.GetEvent(k, e);
         if(e.zone != zi)
            continue;
         out += R411ZoneEventName(e.event) + "@" + R411TimeStr(e.time) + ";";
        }
      return out;
     }
  };

class CSetupFx
  {
public:
   CR411Series       s;
   CR411Intrabar     ib;
   CR411DoubleBreak  db;
   void              Start(int tf)
     {
      s.Init(tf);
      ib.Clear();
      db.Init(GetPointer(s), GetPointer(ib));
     }
   void              M1(datetime t, double o, double h, double l, double c) { ib.Append(Mk(t, o, h, l, c, 60)); }
   void              Feed(const R411Bar &bars[])
     {
      for(int i = 0; i < ArraySize(bars); i++)
         if(s.Append(bars[i]))
            db.OnBarClosed(s.Size() - 1);
     }
   bool              Find(string id, R411Setup &st)
     {
      for(int i = 0; i < db.SetupCount(); i++)
        {
         db.GetSetup(i, st);
         if(st.id == id)
            return true;
        }
      return false;
     }
  };

datetime HT(int i) { return T0 + i * 3600; }

// Hình M chuẩn (SELL): A=100 (nến 3), p1=120 (nến 6), B=105 (nến 9), p2=118 (nến 12), ready ở nến 15.
void BaseM(R411Bar &a[])
  {
   ArrayResize(a, 0);
   double v[16][4] = {{110,111,109,110},{110,111,108,109},{109,110,107,108},{108,109,100,101},
      {101,106,101,105},{105,110,104,109},{109,120,108,118},{118,119,110,111},
      {111,112,106,107},{107,108,105,106},{106,110,106,109},{109,116,108,115},
      {115,118,113,114},{114,115,110,111},{111,112,108,109},{109,110,107,108}};
   for(int i = 0; i < 16; i++)
      Push(a, HT(i), v[i][0], v[i][1], v[i][2], v[i][3], 3600);
  }

string MSellId() { return "H1|SELL|" + R411TimeStr(HT(3)) + "|" + R411TimeStr(HT(6)) + "|" + R411TimeStr(HT(9)) + "|" + R411TimeStr(HT(12)); }

// Mảng gương của một mảng nến (dùng cho ca BUY).
void MirrorBars(const R411Bar &src[], R411Bar &dst[])
  {
   int n = ArraySize(src);
   ArrayResize(dst, n);
   for(int i = 0; i < n; i++)
      dst[i] = Mk(src[i].t, -src[i].o, -src[i].l, -src[i].h, -src[i].c, (int)(src[i].tc - src[i].t));
  }

// ---------- T01–T03: known_at, ATR, pivot ----------
void TestSeriesBasics()
  {
   if(!Want("T01") && !Want("T02") && !Want("T03"))
      return;
   CR411Intrabar ib;
   ib.Clear();
   CR411Detector *det = new CR411Detector();
   det.Init(GetPointer(ib));
   R411Bar h1[];
   Push(h1, HT(10), 100, 101, 99, 100.5, 3600);
   Push(h1, HT(11), 100.5, 102, 100, 101, 3600);
   det.SetInput(R411_TF_H1, h1, 2);
   det.ProcessUntil(HT(11) - 1);
   Ac(det.Series(R411_TF_H1).Size() == 0, "T01a", "nến chưa đóng không được đưa vào", IntegerToString(det.Series(R411_TF_H1).Size()));
   det.ProcessUntil(HT(11));
   Ac(det.Series(R411_TF_H1).Size() == 1, "T01b", "nến 10:00 chỉ có khi tới 11:00 (giờ đóng)");
   Ac(det.Series(R411_TF_H1).Tc(0) == HT(11), "T01c", "known_at = giờ mở + 1 giờ");
   delete det;

   CR411Series s;
   s.Init(R411_TF_M30);
   for(int i = 0; i < 20; i++)
      s.Append(Mk(T0 + i * 1800, 100, 100 + (i + 1), 100, 100, 1800));
   Ac(MathAbs(s.Atr(0) - 1.0) < 1e-12, "T02a", "ATR[0] = TR[0]");
   Ac(MathAbs(s.Atr(13) - 7.5) < 1e-12, "T02b", "ATR[13] = trung bình 14 TR đầu", DoubleToString(s.Atr(13), 8));
   Ac(MathAbs(s.Atr(14) - 7.5) < 1e-12, "T02c", "ATR[14] lặp lại trung bình 14 TR đầu (bỏ TR[14])", DoubleToString(s.Atr(14), 8));
   double e15 = (7.5 * 13 + 16) / 14.0;
   Ac(MathAbs(s.Atr(15) - e15) < 1e-12, "T02d", "ATR[15] làm mượt Wilder", DoubleToString(s.Atr(15), 8));

   CR411Series p;
   p.Init(R411_TF_H1);
   double hs[8] = {1, 2, 3, 3, 2, 1, 1, 1};
   double ls[8] = {-1, -2, -3, -3, -2, -1, -1, -1};
   for(int i = 0; i < 8; i++)
      p.Append(Mk(HT(i), 0, hs[i], ls[i], 0, 3600));
   Ac(p.PivotHigh(3, 2), "T03a", "đỉnh bằng nhau: nến phải nhất là pivot (trái >=)");
   Ac(!p.PivotHigh(2, 2), "T03b", "đỉnh bằng nến bên phải không là pivot (phải >)");
   Ac(p.PivotLow(3, 2) && !p.PivotLow(2, 2), "T03c", "đáy đối xứng");
  }

// ---------- T04: SWING ----------
void TestSwing()
  {
   if(!Want("T04"))
      return;
   CZoneFx fx;
   fx.Start(R411_TF_M30);
   datetime t;
   for(int i = 0; i < 12; i++)
     {
      t = T0 + i * 1800;
      fx.Feed(Mk(t, 100 + i, 101 + i, 99 + i, 100.5 + i, 1800));
     }
   fx.Feed(Mk(T0 + 12 * 1800, 112, 120, 111, 113, 1800));
   for(int k = 1; k <= 11; k++)
      fx.Feed(Mk(T0 + (12 + k) * 1800, 113 - k, 114 - k, 112 - k, 112.5 - k, 1800));
   string id = "M30|SWING_HIGH|" + R411TimeStr(T0 + 12 * 1800) + "|v1";
   R411Zone z;
   Ac(!fx.Find(id, z), "T04a", "SWING chưa có trước khi đủ 12 nến phải");
   fx.Feed(Mk(T0 + 24 * 1800, 101, 102, 100, 100.5, 1800));
   bool ok = fx.Find(id, z);
   Ac(ok, "T04b", "SWING_HIGH xuất hiện khi nến p+12 đóng");
   if(ok)
     {
      Ac(z.bottom == 113 && z.top == 120 && z.level == 120 && z.role0 == R411_RES, "T04c", "biên SWING = thân trên tới râu", R411Px(z.bottom) + "-" + R411Px(z.top));
      Ac(z.known_at == T0 + 25 * 1800, "T04d", "known_at = giờ đóng nến p+12", R411TimeStr(z.known_at));
     }
  }

// ---------- T05: cụm có phiên bản ----------
void TestCluster()
  {
   if(!Want("T05"))
      return;
   CZoneFx fx;
   fx.Start(R411_TF_H4);
   double peaks[3] = {110, 110.5, 109.8};
   int n = 0;
   for(int c = 0; c < 3; c++)
     {
      double pk = peaks[c];
      double v[7][4] = {{100,102,99,101},{101,104,100,103},{103,106,102,105},{105,0,104,106},{106,106.5,101,102},{102,103,99,100},{100,101,98,99.5}};
      v[3][1] = pk;
      for(int k = 0; k < 7; k++)
        {
         fx.Feed(Mk(T0 + n * 14400, v[k][0], v[k][1], v[k][2], v[k][3], 14400));
         n++;
        }
     }
   for(int k = 0; k < 4; k++)
     {
      fx.Feed(Mk(T0 + n * 14400, 100, 101, 99, 100, 14400));
      n++;
     }
   string id1 = "H4|CLUSTER_HIGH|" + R411TimeStr(T0 + 3 * 14400) + "|v1";
   string id2 = "H4|CLUSTER_HIGH|" + R411TimeStr(T0 + 3 * 14400) + "|v2";
   R411Zone z1, z2;
   bool ok1 = fx.Find(id1, z1), ok2 = fx.Find(id2, z2);
   Ac(ok1 && ok2, "T05a", "cụm H4 có v1 (2 đỉnh) và v2 (3 đỉnh)");
   if(ok1 && ok2)
     {
      double a10 = fx.s.AtrD(10), a17 = fx.s.AtrD(17);
      Ac(R411Px(z1.bottom) == R411Px(110 - 0.05 * a10) && z1.top == 110.5 && R411Px(z1.level) == R411Px(110.25), "T05b", "biên v1 đúng", R411Px(z1.bottom) + "-" + R411Px(z1.top));
      Ac(z1.known_at == T0 + 14 * 14400 && z1.members == 2, "T05c", "v1 biết khi đỉnh thứ hai xác nhận", R411TimeStr(z1.known_at));
      Ac(R411Px(z2.bottom) == R411Px(109.8 - 0.05 * a17) && z2.members == 3 && z2.known_at == T0 + 21 * 14400, "T05d", "v2 đúng biên và thời điểm");
      Ac(z1.members == 2 && z1.top == 110.5, "T05e", "v1 không bị pivot sau sửa lại");
     }
  }

// ---------- T07–T08: Classic/GAP/Doji và luật hết hiệu lực riêng ----------
void TestRareFamilies()
  {
   if(!Want("T07") && !Want("T08"))
      return;
   CZoneFx fx;
   fx.Start(R411_TF_M30);
   int n = 0;
   // Classic V: mức 100.
   double cv[4][4] = {{105,105.5,99.5,100},{100.5,103.5,100.2,103},{103,103.2,99.8,100.3},{100.3,100.6,99.5,99.8}};
   for(int k = 0; k < 4; k++)
     {
      fx.Feed(Mk(T0 + n * 1800, cv[k][0], cv[k][1], cv[k][2], cv[k][3], 1800));
      n++;
     }
   string idv = "M30|CLASSIC_V|" + R411TimeStr(T0) + "|v1";
   R411Zone z;
   bool ok = fx.Find(idv, z);
   Ac(ok && z.level == 100 && z.aux == 100.5 && z.role0 == R411_SUP, "T07a", "CLASSIC_V mức = giá đóng nến 1, aux = giá mở nến 2");
   int zi = fx.FindIndex(idv);
   string ev = zi >= 0 ? fx.Events(zi) : "";
   string expv = "TOUCH_FIRST@" + R411TimeStr(T0 + 3 * 1800) + ";INVALID@" + R411TimeStr(T0 + 4 * 1800) + ";FLIP@" + R411TimeStr(T0 + 4 * 1800) + ";";
   Ac(ev == expv, "T08a", "râu xuyên rồi đóng lại = chỉ chạm; đóng dưới mức = INVALID rồi FLIP", ev);
   if(ok)
     {
      fx.Find(idv, z);
      Ac(z.role == R411_RES && z.epoch == 1 && z.state == R411_ZS_FLIPPED_FRESH && z.touches == 0, "T08b", "sau FLIP: vai kháng cự, kỳ 1, FLIPPED_FRESH, 0 lần chạm");
     }
   // GAP giảm: UL=108 (râu trên nến 2), LL=106 (râu dưới nến 1), đường nối 107.
   datetime g0 = T0 + n * 1800;
   double gb[4][4] = {{110,110.5,106,107},{107,108,103,104},{104,107.6,103.8,107.5},{107.5,108.8,107.2,108.5}};
   for(int k = 0; k < 4; k++)
     {
      fx.Feed(Mk(T0 + n * 1800, gb[k][0], gb[k][1], gb[k][2], gb[k][3], 1800));
      n++;
     }
   string idg = "M30|GAP_BEAR|" + R411TimeStr(g0) + "|v1";
   ok = fx.Find(idg, z);
   Ac(ok && z.ul == 108 && z.ll == 106 && z.bottom == 106 && z.top == 108 && z.level == 107, "T07b", "GAP_BEAR: UL/LL theo PDF tr.8");
   zi = fx.FindIndex(idg);
   ev = zi >= 0 ? fx.Events(zi) : "";
   string expg = "TOUCH_FIRST@" + R411TimeStr(g0 + 3 * 1800) + ";INVALID@" + R411TimeStr(g0 + 4 * 1800) + ";FLIP@" + R411TimeStr(g0 + 4 * 1800) + ";";
   Ac(ev == expg, "T07c", "GAP: đóng qua đường nối nhưng trong dải chỉ là chạm; đóng trên UL mới hết hiệu lực", ev);
   // GAP tăng có khoảng trống thật (râu dưới nến 2 cao hơn râu trên nến 1): hết hiệu lực khi đóng dưới LL = đáy nến 2.
   datetime t0g = T0 + n * 1800;
   double tg[4][4] = {{120,121,119.5,120.8},{122,124,121.5,123.5},{123.5,123.8,121.2,121.3},{121.3,121.4,120.5,121.0}};
   for(int k = 0; k < 4; k++)
     {
      fx.Feed(Mk(T0 + n * 1800, tg[k][0], tg[k][1], tg[k][2], tg[k][3], 1800));
      n++;
     }
   string idt = "M30|GAP_BULL|" + R411TimeStr(t0g) + "|v1";
   ok = fx.Find(idt, z);
   Ac(ok && z.true_gap && z.ul == 121 && z.ll == 121.5 && z.bottom == 121 && z.top == 121.5, "T07f", "GAP có khoảng trống thật: UL=121 (râu trên nến 1) < LL=121.5 (râu dưới nến 2)");
   zi = fx.FindIndex(idt);
   ev = zi >= 0 ? fx.Events(zi) : "";
   string expt = "TOUCH_FIRST@" + R411TimeStr(t0g + 3 * 1800) + ";INVALID@" + R411TimeStr(t0g + 3 * 1800) + ";FLIP@" + R411TimeStr(t0g + 3 * 1800) + ";";
   Ac(StringFind(ev, expt) == 0, "T07g", "GAP hỗ trợ hết hiệu lực khi đóng dưới LL (121.3 < 121.5) dù chưa đóng dưới biên dưới dải", ev);
   // Doji tăng: dựng chuỗi mới để ATR ổn định.
   CZoneFx fd;
   fd.Start(R411_TF_M30);
   int m = 0;
   for(int k = 0; k < 6; k++)
     {
      fd.Feed(Mk(T0 + m * 1800, 200, 201.5, 198.5, 200.2, 1800));
      m++;
     }
   datetime d1t = T0 + (m + 1) * 1800;
   double dj[5][4] = {{200,206.2,199.8,206},{206,207,205,206.1},{206.2,212.5,206,212},{212,212.5,205.8,206.0},{206,208,204.5,204.8}};
   for(int k = 0; k < 5; k++)
     {
      fd.Feed(Mk(T0 + m * 1800, dj[k][0], dj[k][1], dj[k][2], dj[k][3], 1800));
      m++;
     }
   string idd = "M30|DOJI_BULL|" + R411TimeStr(d1t) + "|v1";
   ok = fd.Find(idd, z);
   Ac(ok && z.bottom == 205 && z.top == 207 && z.level == 206.2 && z.aux == 212, "T07d", "DOJI_BULL: biên = cây doji, mức = giá mở nến 3, aux = giá đóng phá");
   zi = fd.FindIndex(idd);
   ev = zi >= 0 ? fd.Events(zi) : "";
   datetime d3 = d1t + 2 * 1800, d4 = d1t + 3 * 1800;
   string expd = "TOUCH_FIRST@" + R411TimeStr(d3 + 1800) + ";INVALID@" + R411TimeStr(d4 + 1800) + ";FLIP@" + R411TimeStr(d4 + 1800) + ";";
   Ac(ev == expd, "T07e", "Doji: đóng dưới mức giá mở nến 3 nhưng trên đáy doji chưa hết hiệu lực", ev);
   if(ok)
     {
      fd.Find(idd, z);
      Ac(z.state == R411_ZS_FLIPPED_FRESH && z.touches == 0 && z.role == R411_RES, "T08c", "cùng nến chạm + hết hiệu lực: kỳ mới vẫn FLIPPED_FRESH");
     }
  }

// ---------- T09–T15: 411 ----------
// Nến H1 0..26, nến 10/14/18/22 vừa đỉnh vừa đáy, không có M1 (NO_DATA → tách nhánh).
// Trả chuỗi các nhánh còn giữ theo thứ tự trong detector; set[] = các nhánh, phía đã đổi lại về dữ liệu gốc nếu mirror.
string BranchFork(bool mirror, string &set[])
  {
   R411Bar a[];
   for(int i = 0; i < 27; i++)
     {
      double hi = 101, lo = 99;
      if(i >= 10 && i <= 22 && (i - 10) % 4 == 0)
        {
         hi = 110 + (i - 10) / 2;
         lo = 90 - (i - 10) / 2;
        }
      if(mirror)
         Push(a, HT(i), -100, -lo, -hi, -100, 3600);
      else
         Push(a, HT(i), 100, hi, lo, 100, 3600);
     }
   CSetupFx fb;
   fb.Start(R411_TF_H1);
   fb.Feed(a);
   R411View v;
   string fp = "";
   int sg = mirror ? -1 : 1;
   ArrayResize(set, fb.db.BranchCount());
   for(int b = 0; b < fb.db.BranchCount(); b++)
     {
      fb.db.GetBranch(b, v);
      string s = "", s2 = "";
      for(int k = 0; k < v.n; k++)
        {
         s += (k > 0 ? "," : "") + IntegerToString(v.v[k].index) + ":" + (v.v[k].side > 0 ? "H" : "L");
         s2 += (k > 0 ? "," : "") + IntegerToString(v.v[k].index) + ":" + (v.v[k].side * sg > 0 ? "H" : "L");
        }
      fp += (b > 0 ? "/" : "") + s;
      set[b] = s2;
     }
   return fp;
  }

void TestDoubleBreak()
  {
   if(!Want("T09") && !Want("T10") && !Want("T11") && !Want("T12") && !Want("T13") && !Want("T14") && !Want("T15"))
      return;
   R411Bar a[];
   R411Setup st;
   string id = MSellId();
   // T09 SELL chuẩn.
     {
      CSetupFx fx;
      fx.Start(R411_TF_H1);
      BaseM(a);
      Push(a, HT(16), 108, 109, 104, 105, 3600);
      Push(a, HT(17), 104.5, 104.8, 99, 100, 3600);
      Push(a, HT(18), 100, 103, 98, 102, 3600);
      Push(a, HT(19), 102, 106, 101, 105, 3600);
      for(int i = 20; i < 24; i++)
         Push(a, HT(i), 105, 106, 104, 105, 3600);
      fx.Feed(a);
      bool ok = fx.Find(id, st);
      Ac(ok && st.ready == 15 && st.a.price == 100 && st.b.price == 105, "T09a", "SELL: A=100 phá sau, B=105 phá trước, ready ở nến p2+3");
      Ac(ok && st.break1 == 16 && st.break2 == 17 && st.touch == 19 && st.state == R411_SS_USED, "T09b", "SELL: phá B (16) → phá A (17) → hồi B (19) = USED",
         ok ? StringFormat("%d %d %d %s", st.break1, st.break2, st.touch, R411SetupStateName(st.state)) : "không thấy");
      // BUY = gương của SELL.
      CSetupFx fb;
      fb.Start(R411_TF_H1);
      R411Bar m[];
      MirrorBars(a, m);
      fb.Feed(m);
      string idb = "H1|BUY|" + R411TimeStr(HT(3)) + "|" + R411TimeStr(HT(6)) + "|" + R411TimeStr(HT(9)) + "|" + R411TimeStr(HT(12));
      ok = fb.Find(idb, st);
      Ac(ok && st.break1 == 16 && st.break2 == 17 && st.touch == 19 && st.state == R411_SS_USED && st.b.price == -105, "T09c", "BUY gương cho kết quả đối xứng");
     }
   // T10 chỉ phá B.
     {
      CSetupFx fx;
      fx.Start(R411_TF_H1);
      BaseM(a);
      Push(a, HT(16), 108, 109, 104, 105, 3600);
      for(int i = 17; i < 23; i++)
         Push(a, HT(i), 105, 106, 102, 104, 3600);
      fx.Feed(a);
      bool ok = fx.Find(id, st);
      Ac(ok && st.state == R411_SS_BREAK1 && st.break2 < 0 && st.touch < 0, "T10", "chỉ phá B → không có điểm vào (BREAK1)");
     }
   // T11 MISS: chạm B khi chưa phá A không tính.
     {
      CSetupFx fx;
      fx.Start(R411_TF_H1);
      BaseM(a);
      Push(a, HT(16), 108, 109, 104, 105, 3600);
      Push(a, HT(17), 105, 106, 101, 103, 3600);
      Push(a, HT(18), 103, 103.5, 99, 100, 3600);
      Push(a, HT(19), 100, 105.5, 99.5, 105, 3600);
      for(int i = 20; i < 24; i++)
         Push(a, HT(i), 105, 106, 104, 105, 3600);
      fx.Feed(a);
      bool ok = fx.Find(id, st);
      Ac(ok && st.break1 == 16 && st.break2 == 18 && st.touch == 19 && st.state == R411_SS_USED, "T11a", "chạm B trước khi phá A bị bỏ qua");
      Ac(ok && st.pre_touch == 17 && st.fresh_at == HT(19), "T11b", "ghi lại nến chạm trước khi phá A (17) và lúc biết FRESH (đóng nến 18)",
         ok ? IntegerToString(st.pre_touch) + " " + R411TimeStr(st.fresh_at) : "");
     }
   // T12 một nến phá cả hai mốc.
     {
      CSetupFx fx;
      fx.Start(R411_TF_H1);
      fx.M1(HT(16), 108, 109, 106, 106.5);
      fx.M1(HT(16) + 60, 106.5, 107, 103, 104);
      fx.M1(HT(16) + 120, 104, 104.5, 99, 100);
      BaseM(a);
      Push(a, HT(16), 108, 109, 99, 100, 3600);
      Push(a, HT(17), 100, 103, 98.5, 102, 3600);
      Push(a, HT(18), 102, 105.2, 101, 104, 3600);
      for(int i = 19; i < 23; i++)
         Push(a, HT(i), 104, 105.5, 103, 104.5, 3600);
      fx.Feed(a);
      bool ok = fx.Find(id, st);
      Ac(ok && st.break1 == 16 && st.break2 == 16 && st.break1_m1 == HT(16) + 60 && st.break2_m1 == HT(16) + 120 && st.touch == 18 && st.state == R411_SS_USED,
         "T12a", "một nến phá cả hai: M1 xác định B trước A → chấp nhận");
      CSetupFx fg;
      fg.Start(R411_TF_H1);
      fg.M1(HT(16), 99.5, 101, 99, 100);
      BaseM(a);
      Push(a, HT(16), 99.5, 101, 99, 100, 3600);
      for(int i = 17; i < 21; i++)
         Push(a, HT(i), 100, 101, 99.5, 100.5, 3600);
      fg.Feed(a);
      ok = fg.Find(id, st);
      Ac(ok && st.state == R411_SS_AMBIGUOUS && st.amb == R411_AMB_GAP_BOTH, "T12b", "giá mở vượt cả hai mốc (gap) → AMBIGUOUS GAP_BOTH");
      CSetupFx fn;
      fn.Start(R411_TF_H1);
      BaseM(a);
      Push(a, HT(16), 108, 109, 99, 100, 3600);
      for(int i = 17; i < 21; i++)
         Push(a, HT(i), 100, 101, 99.5, 100.5, 3600);
      fn.Feed(a);
      ok = fn.Find(id, st);
      Ac(ok && st.state == R411_SS_AMBIGUOUS && st.amb == R411_AMB_NO_M1, "T12c", "không có M1 thì không đoán → AMBIGUOUS NO_M1");
     }
   // T13 chạm cùng phút phá A.
     {
      CSetupFx fx;
      fx.Start(R411_TF_H1);
      fx.M1(HT(17), 104.5, 105.5, 99, 100);
      BaseM(a);
      Push(a, HT(16), 108, 109, 104, 105, 3600);
      Push(a, HT(17), 104.5, 105.5, 99, 100, 3600);
      for(int i = 18; i < 22; i++)
         Push(a, HT(i), 100, 101, 99.5, 100.5, 3600);
      fx.Feed(a);
      bool ok = fx.Find(id, st);
      Ac(ok && st.state == R411_SS_AMBIGUOUS && st.amb == R411_AMB_TOUCH_SAME_M1, "T13a", "phá A và chạm B cùng phút, đóng dưới B → AMBIGUOUS");
      CSetupFx fy;
      fy.Start(R411_TF_H1);
      fy.M1(HT(17), 104.5, 105.5, 99, 105.2);
      BaseM(a);
      Push(a, HT(16), 108, 109, 104, 105, 3600);
      Push(a, HT(17), 104.5, 105.5, 99, 105.2, 3600);
      for(int i = 18; i < 22; i++)
         Push(a, HT(i), 105, 106, 104, 105, 3600);
      fy.Feed(a);
      ok = fy.Find(id, st);
      Ac(ok && st.state == R411_SS_USED && st.touch == 17 && st.touch_m1 == HT(17), "T13b", "phá A rồi đóng trên B trong cùng phút → chắc chắn đã hồi → USED");
     }
   // T15 USED_BEFORE_KNOWN và EXPIRED.
     {
      CSetupFx fx;
      fx.Start(R411_TF_H1);
      fx.M1(HT(14), 105, 106, 104.5, 104.8);
      fx.M1(HT(14) + 60, 104.8, 104.9, 99, 100);
      BaseM(a);
      a[13] = Mk(HT(13), 114, 115, 104, 105, 3600);
      a[14] = Mk(HT(14), 105, 106, 99, 100, 3600);
      a[15] = Mk(HT(15), 100, 106, 99.5, 105, 3600);
      for(int i = 16; i < 20; i++)
         Push(a, HT(i), 105, 106, 104, 105, 3600);
      fx.Feed(a);
      bool ok = fx.Find(id, st);
      Ac(ok && st.state == R411_SS_USED_BEFORE_KNOWN && st.touch == 15 && st.break2_m1 == HT(14) + 60, "T15a", "phá và hồi xong trước khi setup được biết → USED_BEFORE_KNOWN",
         ok ? R411SetupStateName(st.state) : "không thấy");
      CSetupFx fe;
      fe.Start(R411_TF_H1);
      BaseM(a);
      Push(a, HT(16), 108, 109, 104, 105, 3600);
      Push(a, HT(17), 104.5, 104.8, 99, 100, 3600);
      for(int i = 18; i <= 914; i++)
         Push(a, HT(i), 96, 97, 95, 96, 3600);
      fe.Feed(a);
      ok = fe.Find(id, st);
      Ac(ok && st.state == R411_SS_FRESH, "T15b", "trước nến ready+900 vẫn FRESH");
      R411Bar last[];
      Push(last, HT(915), 96, 97, 95, 96, 3600);
      fe.Feed(last);
      ok = fe.Find(id, st);
      Ac(ok && st.state == R411_SS_EXPIRED, "T15c", "hết nến ready+900 chưa hồi → EXPIRED");
     }
   // P2 bar: đáy của nến p2 đã xuyên B.
     {
      double v[18][4] = {{110,111,109,110},{110,111,108,109},{109,110,107,108},{108,109,100,101},
         {101,106,101,105},{105,110,104,109},{109,120,108,118},{118,119,110,111},
         {111,112,106,107},{107,108,105,106},{106,110,106,109},{109,113,108,112},
         {112,115,111,114},{114,116,113,115},{115,118,104,106},{106,108,103,104},
         {104,107,102,103},{103,106,101,102}};
      string idp = "H1|SELL|" + R411TimeStr(HT(3)) + "|" + R411TimeStr(HT(6)) + "|" + R411TimeStr(HT(9)) + "|" + R411TimeStr(HT(14));
      CSetupFx fx;
      fx.Start(R411_TF_H1);
      fx.M1(HT(14), 115, 118, 114, 115);
      fx.M1(HT(14) + 60, 115, 115.5, 104, 106);
      ArrayResize(a, 0);
      for(int i = 0; i < 18; i++)
         Push(a, HT(i), v[i][0], v[i][1], v[i][2], v[i][3], 3600);
      fx.Feed(a);
      bool ok = fx.Find(idp, st);
      Ac(ok && st.break1 == 14 && st.break1_m1 == HT(14) + 60 && st.state == R411_SS_BREAK1, "T15d", "phá B trong nến p2 sau đỉnh (M1 xác định) được tính");
      CSetupFx fz;
      fz.Start(R411_TF_H1);
      fz.M1(HT(14), 115, 118, 104, 106);
      fz.Feed(a);
      ok = fz.Find(idp, st);
      Ac(ok && st.state == R411_SS_AMBIGUOUS && st.amb == R411_AMB_P2_BAR, "T15e", "đỉnh p2 và phá B cùng phút → AMBIGUOUS P2_BAR");
     }
   // T14 nến vừa đỉnh vừa đáy.
     {
      double v[9][4] = {{100,101,99,100},{100,101.5,99.5,101},{101,102,100,101.5},{101.5,102,100.5,101},{101,101.5,100,100.5},
         {100.5,110,90,95},{95,100,94,99},{99,101,95,100},{100,102,96,101}};
      CSetupFx fx;
      fx.Start(R411_TF_H1);
      fx.M1(HT(5), 100.5, 110, 100, 105);
      fx.M1(HT(5) + 60, 105, 106, 90, 95);
      ArrayResize(a, 0);
      for(int i = 0; i < 9; i++)
         Push(a, HT(i), v[i][0], v[i][1], v[i][2], v[i][3], 3600);
      fx.Feed(a);
      R411PivotRow r;
      int ord = -1;
      for(int i = 0; i < fx.db.PivotCount(); i++)
        {
         fx.db.GetPivot(i, r);
         if(r.index == 5)
            ord = r.order;
        }
      Ac(ord == R411_ORD_HIGH_FIRST && fx.db.BranchCount() == 1, "T14a", "M1 xác định đỉnh trước đáy → không tách nhánh");
      CSetupFx fu;
      fu.Start(R411_TF_H1);
      fu.M1(HT(5), 100.5, 110, 90, 95);
      fu.Feed(a);
      ord = -1;
      for(int i = 0; i < fu.db.PivotCount(); i++)
        {
         fu.db.GetPivot(i, r);
         if(r.index == 5)
            ord = r.order;
        }
      Ac(ord == R411_ORD_UNRESOLVED && fu.db.BranchCount() == 2, "T14b", "đỉnh và đáy cùng một phút → UNRESOLVED, tách 2 nhánh", IntegerToString(fu.db.BranchCount()));
     }
   // T14d 4 nến hai pivot liên tiếp không có M1 (16 nhánh) → giữ 8 theo khóa gương; cùng chuỗi với Python T14d.
     {
      string want = "10:L,14:H,18:L,22:H,22:L/10:H,14:L,18:H,22:L,22:H/10:L,10:H,14:L,18:H,22:L,22:H/10:H,10:L,14:H,18:L,22:H,22:L/"
                    "10:L,14:H,14:L,18:H,22:L,22:H/10:H,14:L,14:H,18:L,22:H,22:L/10:L,14:H,18:L,18:H,22:L,22:H/10:H,14:L,18:H,18:L,22:H,22:L";
      string set0[], set1[], first;
      string fp0 = BranchFork(false, set0);
      BranchFork(true, set1);
      Ac(fp0 == want, "T14d", "quá 8 nhánh: giữ 8 nhánh theo khóa không đổi khi soi gương, khớp Python", fp0);
      SortStrings(set0);
      SortStrings(set1);
      Ac(ArraySize(set0) == 8 && CompareDumps(set0, set1, first) == 0, "T14e", "soi gương giữ đúng các nhánh soi gương", first);
     }
  }

// ---------- Dữ liệu thật ----------
CR411Intrabar g_m1;
CR411Intrabar g_m1x;
CR411Detector g_full;
CR411Detector g_part;

class CBarSet
  {
public:
   R411Bar           b[];
   int               n;
  };
CBarSet g_in[R411_TF_COUNT];

string ZoneLine(const R411Zone &z, bool mirror)
  {
   int fam = z.family;
   double bottom = z.bottom, top = z.top, level = z.level, ul = z.ul, ll = z.ll, aux = z.aux;
   int role0 = z.role0, role = z.role;
   if(mirror)
     {
      fam = (fam % 2 == 0) ? fam + 1 : fam - 1;
      bottom = -z.top;
      top = -z.bottom;
      level = -z.level;
      ul = -z.ll;
      ll = -z.ul;
      aux = -z.aux;
      role0 = -role0;
      role = -role;
     }
   string id = R411TfName(z.tf) + "|" + R411FamilyName(fam) + "|" + R411TimeStr(z.origin_time) + "|v" + IntegerToString(z.version);
   return id + ";" + R411RoleName(role0) + ";" + R411Px(bottom) + ";" + R411Px(top) + ";" + R411Px(level) + ";"
          + (z.has_ul ? R411Px(ul) + ";" + R411Px(ll) + ";" + (z.true_gap ? "1" : "0") : ";;") + ";" + (z.has_aux ? R411Px(aux) : "") + ";"
          + R411TimeStr(z.known_at) + ";" + R411Num6(z.atr) + ";" + R411Num6(z.strength) + ";" + IntegerToString(z.members) + ";"
          + R411RoleName(role) + ";" + IntegerToString(z.epoch) + ";" + R411ZoneStateName(z.state) + ";" + IntegerToString(z.touches);
  }

string SetupLine(CR411Series *ser, const R411Setup &s, bool mirror)
  {
   int dir = mirror ? -s.dir : s.dir;
   double sg = mirror ? -1.0 : 1.0;
   string id = R411TfName(s.tf) + "|" + (dir > 0 ? "BUY" : "SELL") + "|" + R411TimeStr(ser.T(s.a.index)) + "|" + R411TimeStr(ser.T(s.p1.index)) + "|"
               + R411TimeStr(ser.T(s.b.index)) + "|" + R411TimeStr(ser.T(s.p2.index));
   return id + ";" + R411Px(sg * s.a.price) + ";" + R411Px(sg * s.b.price) + ";" + R411TimeStr(s.ready_at) + ";" + R411SetupStateName(s.state) + ";"
          + IntegerToString(s.break1) + ";" + IntegerToString(s.break2) + ";" + IntegerToString(s.touch) + ";"
          + IntegerToString((long)s.break1_m1) + ";" + IntegerToString((long)s.break2_m1) + ";" + IntegerToString((long)s.touch_m1) + ";"
          + R411AmbName(s.amb) + ";" + (s.order_flag ? "1" : "0") + ";" + IntegerToString(s.pre_touch) + ";" + IntegerToString(s.p2_exceeded) + ";"
          + IntegerToString((long)s.fresh_at) + ";" + IntegerToString((long)s.amb_at);
  }

// Như SetupLine nhưng ghi nến bằng giờ mở, để so hai lượt có điểm bắt đầu dữ liệu khác nhau.
string BarTime(CR411Series *ser, int idx)
  {
   return idx >= 0 ? R411TimeStr(ser.T(idx)) : "-";
  }

string SetupLineT(CR411Series *ser, const R411Setup &s)
  {
   string id = R411TfName(s.tf) + "|" + (s.dir > 0 ? "BUY" : "SELL") + "|" + BarTime(ser, s.a.index) + "|" + BarTime(ser, s.p1.index) + "|"
               + BarTime(ser, s.b.index) + "|" + BarTime(ser, s.p2.index);
   return id + ";" + R411Px(s.a.price) + ";" + R411Px(s.b.price) + ";" + R411TimeStr(s.ready_at) + ";" + R411SetupStateName(s.state) + ";"
          + BarTime(ser, s.break1) + ";" + BarTime(ser, s.break2) + ";" + BarTime(ser, s.touch) + ";"
          + IntegerToString((long)s.break1_m1) + ";" + IntegerToString((long)s.break2_m1) + ";" + IntegerToString((long)s.touch_m1) + ";"
          + R411AmbName(s.amb) + ";" + (s.order_flag ? "1" : "0") + ";" + BarTime(ser, s.pre_touch) + ";" + BarTime(ser, s.p2_exceeded) + ";"
          + IntegerToString((long)s.fresh_at) + ";" + IntegerToString((long)s.amb_at);
  }

// Vùng có known_at >= cut và setup có ready_at >= cut của các khung tfLo..tfHi.
int LateDump(CR411Detector *det, datetime cut, int tfLo, int tfHi, string &out[])
  {
   ArrayResize(out, 0, 1 << 14);
   int n = 0;
   R411Zone z;
   R411Setup s;
   for(int tf = tfLo; tf <= tfHi; tf++)
     {
      if(CR411Detector::IsZoneTf(tf))
        {
         CR411ZoneBook *zb = det.Zones(tf);
         for(int i = 0; i < zb.Count(); i++)
           {
            zb.GetZone(i, z);
            if(z.known_at < cut)
               continue;
            ArrayResize(out, n + 1, 1 << 14);
            out[n++] = "Z;" + ZoneLine(z, false);
           }
        }
      if(CR411Detector::Is411Tf(tf))
        {
         CR411Series *ser = det.Series(tf);
         CR411DoubleBreak *db = det.Setups(tf);
         for(int i = 0; i < db.SetupCount(); i++)
           {
            db.GetSetup(i, s);
            if(s.ready_at < cut)
               continue;
            ArrayResize(out, n + 1, 1 << 14);
            out[n++] = "S;" + SetupLineT(ser, s);
           }
        }
     }
   SortStrings(out);
   return n;
  }

string PivotLine(CR411Series *ser, int tf, const R411PivotRow &r, bool mirror)
  {
   int side = mirror ? -r.side : r.side;
   int ord = r.order;
   if(mirror && ord == R411_ORD_HIGH_FIRST)
      ord = R411_ORD_LOW_FIRST;
   else
      if(mirror && ord == R411_ORD_LOW_FIRST)
         ord = R411_ORD_HIGH_FIRST;
   return R411TfName(tf) + ";" + (side > 0 ? "H" : "L") + ";" + R411TimeStr(ser.T(r.index)) + ";" + R411Px(mirror ? -r.price : r.price) + ";"
          + R411TimeStr(r.known_at) + ";" + R411OrderName(ord);
  }

ulong Mix64(ulong x)
  {
   x ^= x >> 30;
   x *= 0xbf58476d1ce4e5b9;
   x ^= x >> 27;
   x *= 0x94d049bb133111eb;
   x ^= x >> 31;
   return x;
  }

ulong HashStr(string s)
  {
   ulong h = 1469598103934665603;
   int n = StringLen(s);
   for(int i = 0; i < n; i++)
     {
      h ^= (ulong)StringGetCharacter(s, i);
      h *= 1099511628211;
     }
   return h;
  }

// Dump trạng thái detector thành các dòng văn bản (vùng + trạng thái, pivot, setup) để so sánh.
// Sự kiện vùng có hàng triệu dòng nên chỉ so bằng tổng băm không phụ thuộc thứ tự và số lượng.
int Dump(CR411Detector *det, bool mirror, string &out[], ulong &evHash, long &evCount)
  {
   ArrayResize(out, 0, 1 << 17);
   int n = 0;
   evHash = 0;
   evCount = 0;
   R411Zone z;
   R411ZoneEvent e;
   R411Setup s;
   R411PivotRow r;
   ulong zh[];
   for(int tf = R411_TF_M15; tf < R411_TF_COUNT; tf++)
     {
      CR411Series *ser = det.Series(tf);
      if(CR411Detector::IsZoneTf(tf))
        {
         CR411ZoneBook *zb = det.Zones(tf);
         ArrayResize(zh, zb.Count());
         for(int i = 0; i < zb.Count(); i++)
           {
            zb.GetZone(i, z);
            string zl = ZoneLine(z, mirror);
            zh[i] = HashStr(StringSubstr(zl, 0, StringFind(zl, ";")));
            ArrayResize(out, n + 1, 1 << 17);
            out[n++] = "Z;" + zl;
           }
         for(int k = 0; k < zb.EventCount(); k++)
           {
            zb.GetEvent(k, e);
            int role = mirror ? -e.role : e.role;
            ulong h = Mix64(zh[e.zone] ^ Mix64((ulong)e.time));
            h = Mix64(h ^ (ulong)(e.event * 1000003 + e.epoch * 17 + (role + 1) * 5 + e.state));
            evHash += h;
            evCount++;
           }
        }
      if(CR411Detector::Is411Tf(tf))
        {
         CR411DoubleBreak *db = det.Setups(tf);
         for(int i = 0; i < db.PivotCount(); i++)
           {
            db.GetPivot(i, r);
            ArrayResize(out, n + 1, 1 << 17);
            out[n++] = "P;" + PivotLine(ser, tf, r, mirror);
           }
         for(int i = 0; i < db.SetupCount(); i++)
           {
            db.GetSetup(i, s);
            ArrayResize(out, n + 1, 1 << 17);
            out[n++] = "S;" + SetupLine(ser, s, mirror);
           }
        }
     }
   return n;
  }

// Sắp xếp mảng chuỗi (merge sort) để so tập hợp không phụ thuộc thứ tự tạo.
void SortStrings(string &a[])
  {
   int n = ArraySize(a);
   string tmp[];
   ArrayResize(tmp, n);
   for(int width = 1; width < n; width *= 2)
     {
      for(int i = 0; i < n; i += 2 * width)
        {
         int mid = MathMin(i + width, n), hi = MathMin(i + 2 * width, n);
         int x = i, y = mid, k = i;
         while(x < mid && y < hi)
            tmp[k++] = (StringCompare(a[x], a[y]) <= 0) ? a[x++] : a[y++];
         while(x < mid)
            tmp[k++] = a[x++];
         while(y < hi)
            tmp[k++] = a[y++];
        }
      for(int i = 0; i < n; i++)
         a[i] = tmp[i];
     }
  }

// So hai dump; trả số dòng lệch và dòng lệch đầu tiên.
int CompareDumps(const string &x[], const string &y[], string &first)
  {
   int nx = ArraySize(x), ny = ArraySize(y), bad = 0;
   first = "";
   int n = MathMin(nx, ny);
   for(int i = 0; i < n; i++)
      if(x[i] != y[i])
        {
         if(bad == 0)
            first = "A: " + x[i] + " || B: " + y[i];
         bad++;
        }
   bad += MathAbs(nx - ny);
   if(first == "" && nx != ny)
      first = StringFormat("số dòng %d vs %d", nx, ny);
   return bad;
  }

bool LoadReal(bool mirror, CR411Intrabar &m1)
  {
   R411Bar bars[];
   string m1files[] = {"BotVang\\bars_XAUUSDm_M1_20230102.csv", "BotVang\\bars_XAUUSDm_M1_20260105.csv"};
   m1.Clear();
   for(int f = 0; f < ArraySize(m1files); f++)
     {
      int n = R411LoadCsvBars(m1files[f], true, 60, false, 0, mirror, bars);
      if(n <= 0)
         return false;
      for(int i = 0; i < n; i++)
         m1.Append(bars[i]);
     }
   for(int tf = R411_TF_M15; tf < R411_TF_COUNT; tf++)
     {
      int n = R411LoadCsvBars("R411\\candles_XAUUSDm_" + R411TfName(tf) + ".csv", true, R411TfSeconds(tf), true, 0, mirror, bars);
      if(n <= 0)
         return false;
      g_in[tf].n = n;
      ArrayResize(g_in[tf].b, n);
      for(int i = 0; i < n; i++)
         g_in[tf].b[i] = bars[i];
     }
   return true;
  }

// Detector chỉ nhận dữ liệu có giờ đóng <= T (prefix); M1 cũng cắt tại T.
// from > 0: bỏ các nến mở trước from (khởi động muộn).
void SetupDetector(CR411Detector &det, const CR411Intrabar &m1, datetime until, datetime from = 0)
  {
   det.Init(GetPointer(m1));
   R411Bar tmp[];
   for(int tf = R411_TF_M15; tf < R411_TF_COUNT; tf++)
     {
      int n = g_in[tf].n;
      if(until > 0)
         while(n > 0 && g_in[tf].b[n - 1].t + R411TfSeconds(tf) > until)
            n--;
      int k = 0;
      while(k < n && g_in[tf].b[k].t < from)
         k++;
      ArrayResize(tmp, n - k);
      for(int i = k; i < n; i++)
         tmp[i - k] = g_in[tf].b[i];
      det.SetInput(tf, tmp, n - k);
     }
  }

void SliceM1(const CR411Intrabar &src, CR411Intrabar &dst, datetime from)
  {
   dst.Clear();
   R411Bar b;
   for(int i = 0; i < src.Size(); i++)
     {
      if(src.T(i) < from)
         continue;
      b.t = src.T(i);
      b.tc = b.t + 60;
      b.o = src.O(i);
      b.h = src.H(i);
      b.l = src.L(i);
      b.c = src.C(i);
      dst.Append(b);
     }
  }

void TruncM1(const CR411Intrabar &src, CR411Intrabar &dst, datetime until)
  {
   dst.Clear();
   R411Bar b;
   for(int i = 0; i < src.Size(); i++)
     {
      if(src.T(i) + 60 > until)
         break;
      b.t = src.T(i);
      b.tc = b.t + 60;
      b.o = src.O(i);
      b.h = src.H(i);
      b.l = src.L(i);
      b.c = src.C(i);
      dst.Append(b);
     }
  }

bool FindZone(CR411Detector *det, int tf, string id, R411Zone &z)
  {
   CR411ZoneBook *zb = det.Zones(tf);
   for(int i = 0; i < zb.Count(); i++)
     {
      zb.GetZone(i, z);
      if(z.id == id)
         return true;
     }
   return false;
  }

void TestRealData()
  {
   if(!InpRealData)
      return;
   if(!Want("T06") && !Want("T16") && !Want("T17") && !Want("T18") && !Want("T19"))
      return;
   ulong t0 = GetMicrosecondCount();
   if(!LoadReal(false, g_m1))
     {
      Ac(false, "T16", "nạp dữ liệu thật", "lỗi đọc CSV");
      return;
     }
   PrintFormat("[R411_SELFTEST] nạp dữ liệu %.1fs, M1=%d", (GetMicrosecondCount() - t0) / 1e6, g_m1.Size());
   datetime leakT = D'2023.02.02 13:30:00';
   datetime stops[5] = {D'2023.02.02 13:30:00', D'2023.07.03 10:00:00', D'2024.03.15 14:20:00', D'2025.01.10 09:35:00', D'2026.05.20 16:45:00'};
   SetupDetector(g_full, g_m1, 0);
   for(int si = 0; si < 5; si++)
     {
      g_full.ProcessUntil(stops[si]);
      if(si == 0 && Want("T19"))
        {
         R411Zone z;
         Ac(!FindZone(GetPointer(g_full), R411_TF_H1, "H1|GAP_BEAR|2023.02.02 12:00:00|v1", z), "T19a", "H1 GAP_BEAR nến 2 = 13:00 chưa đóng → chưa tồn tại lúc 13:30");
         Ac(!FindZone(GetPointer(g_full), R411_TF_H4, "H4|GAP_BEAR|2023.02.02 08:00:00|v1", z), "T19b", "H4 GAP_BEAR nến 2 = 12:00 chưa đóng → chưa tồn tại");
         Ac(!FindZone(GetPointer(g_full), R411_TF_D1, "D1|CLASSIC_A|2023.02.01 00:00:00|v1", z), "T19c", "D1 CLASSIC_A nến 2 = 02/02 chưa đóng → chưa tồn tại");
         bool ok = FindZone(GetPointer(g_full), R411_TF_H4, "H4|CLASSIC_A|2023.02.01 20:00:00|v1", z);
         Ac(ok && R411Px(z.level) == "1953.043", "T19d", "H4 CLASSIC_A (nến 2 = 02/02 00:00) có mặt, mức 1953.043", ok ? R411Px(z.level) : "không thấy");
         Ac(ok && z.role == R411_SUP && z.epoch >= 1, "T19e", "vai tính bằng nến đã đóng: đã đổi thành hỗ trợ, không phải kháng cự",
            ok ? R411RoleName(z.role) + " kỳ " + IntegerToString(z.epoch) : "");
         Ac(g_full.Series(R411_TF_H4).Size() > 0 && g_full.Series(R411_TF_H4).Tc(g_full.Series(R411_TF_H4).Size() - 1) <= leakT, "T19f", "nến H4 cuối đã xử lý đóng trước 13:30");
        }
      if(si >= 1 && Want("T16"))
        {
         string a[], b[], first;
         ulong ha, hb;
         long ca, cb;
         Dump(GetPointer(g_full), false, a, ha, ca);
         TruncM1(g_m1, g_m1x, stops[si]);
         SetupDetector(g_part, g_m1x, stops[si]);
         g_part.ProcessUntil(D'2030.01.01');
         Dump(GetPointer(g_part), false, b, hb, cb);
         int bad = CompareDumps(a, b, first);
         Ac(bad == 0 && ha == hb && ca == cb, "T16" + IntegerToString(si), "prefix tới " + R411TimeStr(stops[si]) + " = chạy đủ dữ liệu cắt tại T ("
            + IntegerToString(ArraySize(a)) + " dòng, " + IntegerToString(ca) + " sự kiện)", IntegerToString(bad) + " lệch; sự kiện " + IntegerToString(ca) + "/" + IntegerToString(cb) + "; " + first);
        }
     }
   g_full.ProcessUntil(D'2030.01.01');
   PrintFormat("[R411_SELFTEST] chạy đủ dữ liệu xong %.1fs", (GetMicrosecondCount() - t0) / 1e6);
   string finalDump[];
   ulong fh;
   long fc;
   Dump(GetPointer(g_full), false, finalDump, fh, fc);
   if(Want("T06"))
     {
      R411Zone z;
      bool ok1 = FindZone(GetPointer(g_full), R411_TF_H4, "H4|CLUSTER_HIGH|2026.08.07 12:00:00|v1", z);
      Ac(ok1 && R411Px(z.bottom) == "4366.121" && R411Px(z.top) == "4371.969" && z.known_at == D'2026.09.17 08:00:00', "T06a", "vùng H4 ~4366–4372 bản 1",
         ok1 ? R411Px(z.bottom) + "-" + R411Px(z.top) + " @" + R411TimeStr(z.known_at) : "không thấy");
      bool ok2 = FindZone(GetPointer(g_full), R411_TF_H4, "H4|CLUSTER_HIGH|2026.08.07 12:00:00|v2", z);
      Ac(ok2 && R411Px(z.bottom) == "4366.378" && R411Px(z.top) == "4371.969" && R411Px(z.level) == "4370.435" && z.known_at == D'2026.09.23 08:00:00',
         "T06b", "vùng H4 ~4366–4372 bản 2", ok2 ? R411Px(z.bottom) + "-" + R411Px(z.top) + " lv " + R411Px(z.level) + " @" + R411TimeStr(z.known_at) : "không thấy");
     }
   if(Want("T17"))
     {
      // Khởi động lại: detector mới chạy lại từ đầu trong một lần phải ra đúng như chạy nhiều chặng.
      SetupDetector(g_part, g_m1, 0);
      g_part.ProcessUntil(D'2030.01.01');
      string b[], first;
      ulong hb;
      long cb;
      Dump(GetPointer(g_part), false, b, hb, cb);
      int bad = CompareDumps(finalDump, b, first);
      Ac(bad == 0 && fh == hb && fc == cb, "T17", "chạy lại từ đầu (restart) cho kết quả y hệt (" + IntegerToString(ArraySize(b)) + " dòng, " + IntegerToString(cb) + " sự kiện)",
         IntegerToString(bad) + " lệch; " + first);
      // Khởi động muộn: dữ liệu bắt đầu 2024.01.01; sau 6 tháng khởi động phải ra cùng vùng M30/H1 và setup M15/M30/H1.
      datetime from = D'2024.01.01 00:00:00', cut = D'2024.07.01 00:00:00';
      SliceM1(g_m1, g_m1x, from);
      SetupDetector(g_part, g_m1x, 0, from);
      g_part.ProcessUntil(D'2030.01.01');
      string x[], y[];
      LateDump(GetPointer(g_full), cut, R411_TF_M15, R411_TF_H1, x);
      LateDump(GetPointer(g_part), cut, R411_TF_M15, R411_TF_H1, y);
      bad = CompareDumps(x, y, first);
      Ac(bad == 0 && ArraySize(x) > 0, "T17b", "khởi động muộn (dữ liệu từ 2024.01.01): vùng M30/H1 và setup M15/M30/H1 biết từ 2024.07.01 giống chạy đủ ("
         + IntegerToString(ArraySize(x)) + " dòng)", IntegerToString(bad) + " lệch; " + IntegerToString(ArraySize(x)) + "/" + IntegerToString(ArraySize(y)) + "; " + first);
      LateDump(GetPointer(g_full), cut, R411_TF_H4, R411_TF_W1, x);
      LateDump(GetPointer(g_part), cut, R411_TF_H4, R411_TF_W1, y);
      bad = CompareDumps(x, y, first);
      PrintFormat("[R411_SELFTEST] tham khảo T17b H4/D1/W1 (khởi động 6 tháng có thể chưa đủ cho cụm/ATR khung lớn): %d lệch / %d vs %d dòng; %s",
                  bad, ArraySize(x), ArraySize(y), first);
     }
   if(Want("T18"))
     {
      string exp[];
      ulong he, hg;
      long ce, cg;
      Dump(GetPointer(g_full), true, exp, he, ce);
      if(!LoadReal(true, g_m1x))
        {
         Ac(false, "T18", "nạp dữ liệu gương", "lỗi đọc CSV");
         return;
        }
      SetupDetector(g_part, g_m1x, 0);
      g_part.ProcessUntil(D'2030.01.01');
      string got[], first;
      Dump(GetPointer(g_part), false, got, hg, cg);
      SortStrings(exp);
      SortStrings(got);
      int bad = CompareDumps(exp, got, first);
      Ac(bad == 0 && he == hg && ce == cg, "T18", "soi gương dữ liệu thật (đảo dấu mọi giá kể cả M1): BUY/SELL đối xứng (" + IntegerToString(ArraySize(got)) + " dòng, "
         + IntegerToString(cg) + " sự kiện)", IntegerToString(bad) + " lệch; sự kiện " + IntegerToString(ce) + "/" + IntegerToString(cg) + "; " + first);
     }
   // Thống kê tham khảo.
   R411Setup s;
   for(int tf = R411_TF_M15; tf <= R411_TF_D1; tf++)
     {
      CR411DoubleBreak *db = g_full.Setups(tf);
      int cnt[7] = {0, 0, 0, 0, 0, 0, 0}, amb[5] = {0, 0, 0, 0, 0}, flag = 0;
      for(int i = 0; i < db.SetupCount(); i++)
        {
         db.GetSetup(i, s);
         cnt[s.state]++;
         amb[s.amb]++;
         if(s.order_flag)
            flag++;
        }
      PrintFormat("[R411_SELFTEST] %s setups=%d SHAPE=%d BREAK1=%d FRESH=%d USED=%d USED_BEFORE_KNOWN=%d EXPIRED=%d AMB=%d (P2=%d NO_M1=%d GAP=%d TOUCH=%d) order_flag=%d",
                  R411TfName(tf), db.SetupCount(), cnt[0], cnt[1], cnt[2], cnt[3], cnt[4], cnt[5], cnt[6], amb[1], amb[2], amb[3], amb[4], flag);
     }
   PrintFormat("[R411_SELFTEST] dữ liệu thật xong %.1fs", (GetMicrosecondCount() - t0) / 1e6);
  }

void OnStart()
  {
   ulong t0 = GetMicrosecondCount();
   TestSeriesBasics();
   TestSwing();
   TestCluster();
   TestRareFamilies();
   TestDoubleBreak();
   TestRealData();
   PrintFormat("[R411_SELFTEST] TOTAL %d | PASS %d | FAIL %d | %.1fs", g_run, g_pass, g_fail, (GetMicrosecondCount() - t0) / 1e6);
   if(g_fail > 0)
      Print("CA LỖI:\n", g_failList);
   if(InpCloseTerminal)
      TerminalClose(g_fail == 0 ? 0 : 1);
  }
