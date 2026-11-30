// R411Zones.mqh — vùng cấu trúc (SWING, cụm có phiên bản) và vòng đời vùng theo kỳ vai.
// Nguồn luật: SPEC R411 mục 5, 18, 43.5, 43.7. Chỉ đọc chuỗi nến đã đóng; không gửi lệnh.
#ifndef R411_ZONES_MQH
#define R411_ZONES_MQH

#include "R411Types.mqh"
#include "R411Series.mqh"
#include "R411SnR.mqh"

class CR411IntList
  {
public:
   int               a[];
   int               n;
                     CR411IntList() { n = 0; }
   void              Add(int v)
     {
      ArrayResize(a, n + 1, 32);
      a[n++] = v;
     }
  };

// Một cụm đỉnh (hoặc đáy) gần nhau; mỗi lần nhận thành viên mới khi đủ số lượng sẽ phát một phiên bản vùng.
class CR411Cluster
  {
public:
   int               p[];
   double            price[];
   int               n;
   double            sum;
   double            depsum;
                     CR411Cluster() { n = 0; sum = 0.0; depsum = 0.0; }
   void              Add(int pp, double pr, double dep)
     {
      ArrayResize(p, n + 1, 8);
      ArrayResize(price, n + 1, 8);
      p[n] = pp;
      price[n] = pr;
      n++;
      sum += pr;
      depsum += dep;
     }
   int               Last() const { return p[n - 1]; }
   double            Center() const { return sum / n; }
  };

// Sổ vùng của một khung: phát hiện vùng mới khi nến đóng và cập nhật vòng đời bằng nến đã đóng của chính khung đó.
class CR411ZoneBook
  {
private:
   CR411Series      *m_s;
   int               m_tf;
   double            m_bw;
   int               m_need;
   R411Zone          m_z[];
   int               m_nz;
   R411ZoneEvent     m_ev[];
   int               m_nev;
   CR411IntList     *m_bk[];
   int               m_bbase;
   int               m_nb;
   int               m_new[];
   int               m_nnew;
   CR411Cluster     *m_clh[];
   int               m_nclh;
   CR411Cluster     *m_cll[];
   int               m_ncll;

   int               Key(double price) const { return (int)MathFloor(price / m_bw); }

   void              EnsureBuckets(int kmin, int kmax)
     {
      if(m_nb == 0)
        {
         m_bbase = kmin - 256;
         m_nb = kmax - kmin + 513;
         ArrayResize(m_bk, m_nb);
         for(int i = 0; i < m_nb; i++)
            m_bk[i] = new CR411IntList();
         return;
        }
      if(kmin < m_bbase)
        {
         int add = (m_bbase - kmin) + 256;
         ArrayResize(m_bk, m_nb + add);
         for(int i = m_nb - 1; i >= 0; i--)
            m_bk[i + add] = m_bk[i];
         for(int i = 0; i < add; i++)
            m_bk[i] = new CR411IntList();
         m_bbase -= add;
         m_nb += add;
        }
      if(kmax >= m_bbase + m_nb)
        {
         int add = kmax - (m_bbase + m_nb) + 257;
         ArrayResize(m_bk, m_nb + add);
         for(int i = m_nb; i < m_nb + add; i++)
            m_bk[i] = new CR411IntList();
         m_nb += add;
        }
     }

   void              Register(int zi)
     {
      int k0 = Key(m_z[zi].bottom), k1 = Key(m_z[zi].top);
      EnsureBuckets(k0, k1);
      for(int k = k0; k <= k1; k++)
         m_bk[k - m_bbase].Add(zi);
     }

   void              AddEvent(int zi, datetime t, int ev, int epoch, int role, int state)
     {
      ArrayResize(m_ev, m_nev + 1, 4096);
      m_ev[m_nev].zone = zi;
      m_ev[m_nev].time = t;
      m_ev[m_nev].event = ev;
      m_ev[m_nev].epoch = epoch;
      m_ev[m_nev].role = role;
      m_ev[m_nev].state = state;
      m_nev++;
     }

   int               AddZone(R411Zone &z)
     {
      ArrayResize(m_z, m_nz + 1, 4096);
      m_z[m_nz] = z;
      Register(m_nz);
      ArrayResize(m_new, m_nnew + 1, 64);
      m_new[m_nnew++] = m_nz;
      return m_nz++;
     }

   // Luật hết hiệu lực theo họ vùng và vai hiện tại (SPEC 43.7).
   bool              Invalid(const R411Zone &z, double close) const
     {
      if(z.family <= R411_FAM_CLUSTER_LOW)
         return (z.role > 0) ? (close < z.level) : (close > z.level);   // RESEARCH_VALIDATED
      return R411RareInvalid(z, close);
     }

   // Cập nhật một vùng bằng nến j của khung vùng: chạm trước, rồi xét hết hiệu lực bằng giá đóng.
   void              ProcessZone(int zi, int j)
     {
      m_z[zi].stamp = j;
      datetime tc = m_s.Tc(j);
      if(m_s.H(j) >= m_z[zi].bottom && m_s.L(j) <= m_z[zi].top)
        {
         m_z[zi].touches++;
         if(m_z[zi].state == R411_ZS_FRESH || m_z[zi].state == R411_ZS_FLIPPED_FRESH)
           {
            m_z[zi].state = R411_ZS_USED;
            AddEvent(zi, tc, R411_ZE_TOUCH_FIRST, m_z[zi].epoch, m_z[zi].role, R411_ZS_USED);
           }
        }
      if(Invalid(m_z[zi], m_s.C(j)))
        {
         AddEvent(zi, tc, R411_ZE_INVALID, m_z[zi].epoch, m_z[zi].role, R411_ZS_INVALID);
         m_z[zi].epoch++;
         m_z[zi].role = -m_z[zi].role;
         m_z[zi].state = R411_ZS_FLIPPED_FRESH;
         m_z[zi].touches = 0;
         AddEvent(zi, tc, R411_ZE_FLIP, m_z[zi].epoch, m_z[zi].role, R411_ZS_FLIPPED_FRESH);
        }
     }

   void              DetectSwings(int j)
     {
      int p = j - R411_SWING_N;
      if(p < R411_SWING_N)
         return;
      double a = m_s.AtrD(p);
      if(m_s.PivotHigh(p, R411_SWING_N))
        {
         double depart = (m_s.H(p) - m_s.MinLow(p + 1, j)) / a;
         if(depart >= R411_SWING_DEPART)
           {
            R411Zone z;
            R411ZoneInit(z, m_tf, R411_FAM_SWING_HIGH, R411_RES, p, m_s.T(p), j, m_s.Tc(j));
            z.bottom = MathMax(m_s.O(p), m_s.C(p));
            z.top = m_s.H(p);
            z.level = m_s.H(p);
            z.atr = a;
            z.strength = depart;
            R411ZoneMakeId(z);
            AddZone(z);
           }
        }
      if(m_s.PivotLow(p, R411_SWING_N))
        {
         double depart = (m_s.MaxHigh(p + 1, j) - m_s.L(p)) / a;
         if(depart >= R411_SWING_DEPART)
           {
            R411Zone z;
            R411ZoneInit(z, m_tf, R411_FAM_SWING_LOW, R411_SUP, p, m_s.T(p), j, m_s.Tc(j));
            z.bottom = m_s.L(p);
            z.top = MathMin(m_s.O(p), m_s.C(p));
            z.level = m_s.L(p);
            z.atr = a;
            z.strength = depart;
            R411ZoneMakeId(z);
            AddZone(z);
           }
        }
     }

   // Gán điểm cụm mới vào cụm có tâm gần nhất (hòa thì cụm có thành viên cuối gần nhất); đủ số lượng thì phát phiên bản.
   void              AddClusterPoint(bool high, int p, double price, double dep, int j)
     {
      int nc = high ? m_nclh : m_ncll;
      double tol = R411_CLUSTER_TOL * m_s.AtrD(p);
      int best = -1;
      double bestd = 0.0;
      int bestlast = 0;
      for(int i = 0; i < nc; i++)
        {
         CR411Cluster *c = high ? m_clh[i] : m_cll[i];
         if(p - c.Last() > R411_CLUSTER_LOOKBACK)
            continue;
         double d = MathAbs(price - c.Center());
         if(d > tol)
            continue;
         if(best < 0 || d < bestd || (d == bestd && c.Last() > bestlast))
           {
            best = i;
            bestd = d;
            bestlast = c.Last();
           }
        }
      CR411Cluster *hit;
      if(best >= 0)
        {
         hit = high ? m_clh[best] : m_cll[best];
         hit.Add(p, price, dep);
        }
      else
        {
         hit = new CR411Cluster();
         hit.Add(p, price, dep);
         if(high)
           {
            ArrayResize(m_clh, m_nclh + 1, 256);
            m_clh[m_nclh++] = hit;
           }
         else
           {
            ArrayResize(m_cll, m_ncll + 1, 256);
            m_cll[m_ncll++] = hit;
           }
        }
      if(hit.n < m_need)
         return;
      double mn = hit.price[0], mx = hit.price[0];
      for(int k = 1; k < hit.n; k++)
        {
         mn = MathMin(mn, hit.price[k]);
         mx = MathMax(mx, hit.price[k]);
        }
      double a = m_s.AtrD(p);
      R411Zone z;
      R411ZoneInit(z, m_tf, high ? R411_FAM_CLUSTER_HIGH : R411_FAM_CLUSTER_LOW, high ? R411_RES : R411_SUP,
                   hit.p[0], m_s.T(hit.p[0]), j, m_s.Tc(j));
      if(high)
        {
         z.bottom = mn - R411_CLUSTER_PAD * a;
         z.top = mx;
        }
      else
        {
         z.bottom = mn;
         z.top = mx + R411_CLUSTER_PAD * a;
        }
      z.level = hit.sum / hit.n;
      z.atr = a;
      z.strength = hit.n + hit.depsum / hit.n;
      z.version = hit.n - m_need + 1;
      z.members = hit.n;
      R411ZoneMakeId(z);
      AddZone(z);
     }

   void              DetectClusters(int j)
     {
      int p = j - R411_PIVOT_N;
      if(p < R411_PIVOT_N)
         return;
      double a = m_s.AtrD(p);
      if(m_s.PivotHigh(p, R411_PIVOT_N))
        {
         double dep = (m_s.H(p) - m_s.MinLow(p + 1, j)) / a;
         if(dep >= R411_CLUSTER_DEP)
            AddClusterPoint(true, p, m_s.H(p), dep, j);
        }
      if(m_s.PivotLow(p, R411_PIVOT_N))
        {
         double dep = (m_s.MaxHigh(p + 1, j) - m_s.L(p)) / a;
         if(dep >= R411_CLUSTER_DEP)
            AddClusterPoint(false, p, m_s.L(p), dep, j);
        }
     }

public:
                     CR411ZoneBook() { m_s = NULL; m_nz = 0; m_nev = 0; m_nb = 0; m_bbase = 0; m_nnew = 0; m_nclh = 0; m_ncll = 0; }
                    ~CR411ZoneBook() { Free(); }
   void              Free()
     {
      for(int i = 0; i < m_nb; i++)
         if(CheckPointer(m_bk[i]) == POINTER_DYNAMIC)
            delete m_bk[i];
      for(int i = 0; i < m_nclh; i++)
         if(CheckPointer(m_clh[i]) == POINTER_DYNAMIC)
            delete m_clh[i];
      for(int i = 0; i < m_ncll; i++)
         if(CheckPointer(m_cll[i]) == POINTER_DYNAMIC)
            delete m_cll[i];
      m_nb = 0;
      m_nclh = 0;
      m_ncll = 0;
      m_nz = 0;
      m_nev = 0;
      m_nnew = 0;
      ArrayResize(m_bk, 0);
      ArrayResize(m_clh, 0);
      ArrayResize(m_cll, 0);
      ArrayResize(m_z, 0);
      ArrayResize(m_ev, 0);
     }
   void              Init(CR411Series *s)
     {
      Free();
      m_s = s;
      m_tf = s.Tf();
      m_need = (m_tf == R411_TF_M30 || m_tf == R411_TF_H1) ? 3 : 2;
      m_bw = 1.0;
      if(m_tf == R411_TF_H4)
         m_bw = 2.0;
      if(m_tf == R411_TF_D1)
         m_bw = 5.0;
      if(m_tf == R411_TF_W1)
         m_bw = 10.0;
     }

   // Gọi ngay sau khi nến j được thêm vào chuỗi. Vùng tạo ở nến j chỉ bắt đầu vòng đời từ nến j+1.
   void              OnBarClosed(int j)
     {
      if(j >= 1)
        {
         double pc = m_s.C(j - 1);
         double lo = MathMin(m_s.L(j), pc), hi = MathMax(m_s.H(j), pc);
         // Vùng vừa tạo ở nến trước luôn được xét (giá đóng lúc tạo có thể đã ở phía hết hiệu lực).
         for(int k = 0; k < m_nnew; k++)
            ProcessZone(m_new[k], j);
         // Vùng có thể đổi trạng thái ở nến j phải giao với [min(low, close trước), max(high, close trước)].
         if(m_nb > 0)
           {
            int k0 = MathMax(Key(lo), m_bbase), k1 = MathMin(Key(hi), m_bbase + m_nb - 1);
            for(int k = k0; k <= k1; k++)
              {
               CR411IntList *lst = m_bk[k - m_bbase];
               for(int q = 0; q < lst.n; q++)
                 {
                  int zi = lst.a[q];
                  if(m_z[zi].stamp == j || m_z[zi].known >= j)
                     continue;
                  ProcessZone(zi, j);
                 }
              }
           }
        }
      m_nnew = 0;
      DetectSwings(j);
      DetectClusters(j);
      R411Zone z;
      if(R411DetectRarePair(m_s, j, z))
         AddZone(z);
      if(R411DetectDoji(m_s, j, z))
         AddZone(z);
     }

   int               Tf() const { return m_tf; }
   int               Count() const { return m_nz; }
   void              GetZone(int i, R411Zone &z) const { z = m_z[i]; }
   string            ZoneId(int i) const { return m_z[i].id; }
   int               EventCount() const { return m_nev; }
   void              GetEvent(int i, R411ZoneEvent &e) const { e = m_ev[i]; }
  };

#endif
