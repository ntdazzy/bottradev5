// R411Series.mqh — chuỗi nến đã đóng, ATR nghiên cứu, pivot causal và kho M1 phân giải trong nến.
// Nguồn luật: SPEC R411 mục 43.1–43.4. Chỉ đọc dữ liệu; không gửi lệnh.
#ifndef R411_SERIES_MQH
#define R411_SERIES_MQH

#include "R411Types.mqh"

// Chuỗi nến đã đóng của một khung. Detector chỉ đọc qua chuỗi này nên không thấy nến tương lai.
class CR411Series
  {
private:
   int               m_tf;
   int               m_sec;
   R411Bar           m_b[];
   double            m_atr[];
   double            m_trsum;
   int               m_n;

public:
                     CR411Series() { m_tf = -1; m_sec = 0; m_n = 0; m_trsum = 0.0; }
   void              Init(int tf)
     {
      m_tf = tf;
      m_sec = R411TfSeconds(tf);
      m_n = 0;
      m_trsum = 0.0;
      ArrayResize(m_b, 0, 4096);
      ArrayResize(m_atr, 0, 4096);
     }
   int               Tf() const { return m_tf; }
   int               Seconds() const { return m_sec; }
   int               Size() const { return m_n; }
   datetime          T(int i) const { return m_b[i].t; }
   datetime          Tc(int i) const { return m_b[i].tc; }
   double            O(int i) const { return m_b[i].o; }
   double            H(int i) const { return m_b[i].h; }
   double            L(int i) const { return m_b[i].l; }
   double            C(int i) const { return m_b[i].c; }
   double            Atr(int i) const { return m_atr[i]; }
   // ATR dùng làm mẫu số: max(ATR, 1e-9) (SPEC 43.2).
   double            AtrD(int i) const { return MathMax(m_atr[i], 1e-9); }

   // Thêm một nến đã đóng. Từ chối nến sai thứ tự hoặc sai hình học.
   bool              Append(const R411Bar &bar)
     {
      if(m_n > 0 && bar.t <= m_b[m_n - 1].t)
        {
         PrintFormat("[R411][SERIES] %s nến sai thứ tự t=%s", R411TfName(m_tf), R411TimeStr(bar.t));
         return false;
        }
      if(bar.h < MathMax(bar.o, bar.c) || bar.l > MathMin(bar.o, bar.c) || bar.h < bar.l)
        {
         PrintFormat("[R411][SERIES] %s nến sai OHLC t=%s", R411TfName(m_tf), R411TimeStr(bar.t));
         return false;
        }
      ArrayResize(m_b, m_n + 1, 4096);
      ArrayResize(m_atr, m_n + 1, 4096);
      m_b[m_n] = bar;
      m_b[m_n].tc = bar.t + m_sec;
      double tr = bar.h - bar.l;
      if(m_n > 0)
        {
         double pc = m_b[m_n - 1].c;
         tr = MathMax(tr, MathMax(MathAbs(bar.h - pc), MathAbs(bar.l - pc)));
        }
      // Công thức nghiên cứu: trung bình cộng dồn tới 14 nến, nến thứ 15 lặp lại trung bình 14 nến đầu,
      // sau đó làm mượt Wilder. Không phải iATR của MT5.
      if(m_n < R411_ATR_N)
        {
         m_trsum += tr;
         m_atr[m_n] = m_trsum / (m_n + 1);
        }
      else
         if(m_n == R411_ATR_N)
            m_atr[m_n] = m_atr[m_n - 1];
         else
            m_atr[m_n] = (m_atr[m_n - 1] * (R411_ATR_N - 1) + tr) / R411_ATR_N;
      m_n++;
      return true;
     }

   // Pivot đỉnh tại p với n nến mỗi bên: trái >=, phải > (SPEC 43.3). Cần p+n < Size().
   bool              PivotHigh(int p, int n) const
     {
      if(p < n || p + n >= m_n)
         return false;
      double hp = m_b[p].h;
      for(int k = 1; k <= n; k++)
         if(!(hp >= m_b[p - k].h && hp > m_b[p + k].h))
            return false;
      return true;
     }
   bool              PivotLow(int p, int n) const
     {
      if(p < n || p + n >= m_n)
         return false;
      double lp = m_b[p].l;
      for(int k = 1; k <= n; k++)
         if(!(lp <= m_b[p - k].l && lp < m_b[p + k].l))
            return false;
      return true;
     }
   double            MinLow(int from, int to) const
     {
      double v = m_b[from].l;
      for(int i = from + 1; i <= to; i++)
         v = MathMin(v, m_b[i].l);
      return v;
     }
   double            MaxHigh(int from, int to) const
     {
      double v = m_b[from].h;
      for(int i = from + 1; i <= to; i++)
         v = MathMax(v, m_b[i].h);
      return v;
     }
  };

// Kho nến M1 dùng để xác định thứ tự sự kiện bên trong một nến khung lớn (SPEC 43.4).
// Truy vấn chỉ lấy các nến M1 nằm trong một nến khung đã đóng nên không nhìn tương lai.
class CR411Intrabar
  {
private:
   datetime          m_t[];
   double            m_o[];
   double            m_h[];
   double            m_l[];
   double            m_c[];
   int               m_n;

   int               LowerBound(datetime t) const
     {
      int lo = 0, hi = m_n;
      while(lo < hi)
        {
         int mid = (lo + hi) >> 1;
         if(m_t[mid] < t)
            lo = mid + 1;
         else
            hi = mid;
        }
      return lo;
     }

public:
                     CR411Intrabar() { m_n = 0; }
   void              Clear()
     {
      m_n = 0;
      ArrayResize(m_t, 0, 1 << 20);
      ArrayResize(m_o, 0, 1 << 20);
      ArrayResize(m_h, 0, 1 << 20);
      ArrayResize(m_l, 0, 1 << 20);
      ArrayResize(m_c, 0, 1 << 20);
     }
   int               Size() const { return m_n; }
   // Thêm M1 theo thứ tự giờ; giờ trùng hoặc lùi bị bỏ qua.
   bool              Append(const R411Bar &b)
     {
      if(m_n > 0 && b.t <= m_t[m_n - 1])
         return false;
      ArrayResize(m_t, m_n + 1, 1 << 20);
      ArrayResize(m_o, m_n + 1, 1 << 20);
      ArrayResize(m_h, m_n + 1, 1 << 20);
      ArrayResize(m_l, m_n + 1, 1 << 20);
      ArrayResize(m_c, m_n + 1, 1 << 20);
      m_t[m_n] = b.t;
      m_o[m_n] = b.o;
      m_h[m_n] = b.h;
      m_l[m_n] = b.l;
      m_c[m_n] = b.c;
      m_n++;
      return true;
     }
   datetime          T(int i) const { return m_t[i]; }
   double            O(int i) const { return m_o[i]; }
   double            H(int i) const { return m_h[i]; }
   double            L(int i) const { return m_l[i]; }
   double            C(int i) const { return m_c[i]; }

   // Lấy dải M1 [from, to) của nến có giờ [t0, t1) và kiểm dữ liệu khớp đỉnh/đáy của nến đó.
   // Trả false = NO_DATA (thiếu M1 hoặc lệch đỉnh/đáy).
   bool              Range(datetime t0, datetime t1, double bar_h, double bar_l, int &from, int &to) const
     {
      from = LowerBound(t0);
      to = LowerBound(t1);
      if(to <= from)
         return false;
      double mh = m_h[from], ml = m_l[from];
      for(int i = from + 1; i < to; i++)
        {
         mh = MathMax(mh, m_h[i]);
         ml = MathMin(ml, m_l[i]);
        }
      return (mh == bar_h && ml == bar_l);
     }

   // Thứ tự đỉnh/đáy của một nến (SPEC 43.4). Không đoán theo màu nến.
   int               Order(datetime t0, datetime t1, double bar_h, double bar_l) const
     {
      int from, to;
      if(!Range(t0, t1, bar_h, bar_l, from, to))
         return R411_ORD_NO_DATA;
      int kh = -1, kl = -1;
      for(int i = from; i < to && (kh < 0 || kl < 0); i++)
        {
         if(kh < 0 && m_h[i] >= bar_h)
            kh = i;
         if(kl < 0 && m_l[i] <= bar_l)
            kl = i;
        }
      if(kh < kl)
         return R411_ORD_HIGH_FIRST;
      if(kl < kh)
         return R411_ORD_LOW_FIRST;
      return R411_ORD_UNRESOLVED;
     }
  };

// Nạp nến từ CSV 'time;open;high;low;close;...' (giờ mở máy chủ). drop_last bỏ dòng cuối (nến đang chạy).
// until > 0: chỉ giữ nến có giờ đóng <= until. mirror: đảo dấu giá (o'=-o, h'=-l, l'=-h, c'=-c) để thử đối xứng.
int R411LoadCsvBars(string path, bool common, int tf_sec, bool drop_last, datetime until, bool mirror, R411Bar &out[])
  {
   ArrayResize(out, 0, 1 << 16);
   int flags = FILE_READ|FILE_TXT|FILE_ANSI|FILE_SHARE_READ;
   if(common)
      flags |= FILE_COMMON;
   int h = FileOpen(path, flags, 0, CP_UTF8);
   if(h == INVALID_HANDLE)
     {
      PrintFormat("[R411][CSV] không mở được %s lỗi=%d", path, GetLastError());
      return -1;
     }
   int n = 0;
   bool header = true;
   string parts[];
   while(!FileIsEnding(h))
     {
      string line = FileReadString(h);
      if(header)
        {
         header = false;
         continue;
        }
      if(StringLen(line) < 10)
         continue;
      if(StringSplit(line, ';', parts) < 5)
         continue;
      R411Bar b;
      b.t = StringToTime(parts[0]);
      b.tc = b.t + tf_sec;
      double o = StringToDouble(parts[1]), hi = StringToDouble(parts[2]);
      double lo = StringToDouble(parts[3]), c = StringToDouble(parts[4]);
      if(mirror)
        {
         b.o = -o;
         b.h = -lo;
         b.l = -hi;
         b.c = -c;
        }
      else
        {
         b.o = o;
         b.h = hi;
         b.l = lo;
         b.c = c;
        }
      ArrayResize(out, n + 1, 1 << 16);
      out[n++] = b;
     }
   FileClose(h);
   if(drop_last && n > 0)
      n--;
   if(until > 0)
      while(n > 0 && out[n - 1].tc > until)
         n--;
   ArrayResize(out, n);
   return n;
  }

#endif
