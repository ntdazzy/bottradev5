// R411DoubleBreak.mqh — 411 phá 2 mốc causal: B (ENTRY) bị phá trước, A (HINT) bị phá sau, rồi hồi về B.
// Nguồn: Secret Of 411-1 tr.4-5, 10-12, 16; SPEC R411 mục 6, 43.8. Chỉ đọc nến đã đóng và M1; không gửi lệnh.
#ifndef R411_DOUBLEBREAK_MQH
#define R411_DOUBLEBREAK_MQH

#include "R411Types.mqh"
#include "R411Series.mqh"

struct R411View
  {
   R411Pivot         v[R411_VIEW_MAX];
   int               n;
  };

struct R411Cand
  {
   int               dir;
   R411Pivot         a;
   R411Pivot         p1;
   R411Pivot         b;
   R411Pivot         p2;
  };

struct R411PivotRow
  {
   int               side;
   int               index;
   double            price;
   datetime          known_at;
   int               order;
  };

class CR411DoubleBreak
  {
private:
   CR411Series      *m_s;
   const CR411Intrabar *m_ib;
   int               m_tf;
   R411View          m_br[];
   int               m_nbr;
   bool              m_overflow;
   R411Setup         m_st[];
   int               m_nst;
   int               m_act[];
   int               m_nact;
   R411PivotRow      m_pv[];
   int               m_npv;

   // Điều kiện phá/chạm theo hướng setup. SELL: phá = low thấp hơn hẳn mốc, chạm = high >= B. BUY đối xứng.
   bool              Cross(int dir, double h, double l, double level) const { return dir < 0 ? (l < level) : (h > level); }
   bool              Touch(int dir, double h, double l, double b) const { return dir < 0 ? (h >= b) : (l <= b); }
   bool              OpenOk(int dir, double o, double a) const { return dir < 0 ? (o >= a) : (o <= a); }
   bool              CloseOk(int dir, double c, double b) const { return dir < 0 ? (c >= b) : (c <= b); }

   void              SetAmb(R411Setup &s, int reason, int jj)
     {
      s.state = R411_SS_AMBIGUOUS;
      s.amb = reason;
      s.amb_at = m_s.Tc(jj);
     }

   // Ghi lúc biết FRESH: không sớm hơn lúc setup được biết.
   void              MarkFresh(R411Setup &s, datetime known)
     {
      s.fresh_at = MathMax(s.ready_at, known);
     }

   // Chạy máy trạng thái trên các nến M1 [from, to) thuộc nến khung jj (SPEC 43.8, xét M1).
   void              DrillSubs(R411Setup &s, int jj, int from, int to)
     {
      double A = s.a.price, B = s.b.price;
      for(int m = from; m < to; m++)
        {
         double mo = m_ib.O(m), mh = m_ib.H(m), ml = m_ib.L(m), mc = m_ib.C(m);
         datetime mt = m_ib.T(m);
         // Cột nghiên cứu: chỉ phút M1 không phá A (chắc chắn xảy ra trước lúc phá A).
         if((s.state == R411_SS_SHAPE || s.state == R411_SS_BREAK1) && !Cross(s.dir, mh, ml, A) && s.p2_exceeded < 0
            && (s.dir < 0 ? mh > s.p2.price : ml < s.p2.price))
            s.p2_exceeded = jj;
         if(s.state == R411_SS_SHAPE)
           {
            if(!Cross(s.dir, mh, ml, B))
               continue;
            if(Cross(s.dir, mh, ml, A))
              {
               // Một nến M1 phá cả B và A: chỉ nhận khi giá mở chưa vượt A (thứ tự B trước A xác định được).
               if(!OpenOk(s.dir, mo, A))
                 {
                  SetAmb(s, R411_AMB_GAP_BOTH, jj);
                  return;
                 }
               s.break1 = jj;
               s.break1_m1 = mt;
               s.break2 = jj;
               s.break2_m1 = mt;
               s.state = R411_SS_FRESH;
               MarkFresh(s, mt + 60);
               if(Touch(s.dir, mh, ml, B))
                 {
                  if(CloseOk(s.dir, mc, B))
                    {
                     s.touch = jj;
                     s.touch_m1 = mt;
                     s.state = R411_SS_USED;
                    }
                  else
                     SetAmb(s, R411_AMB_TOUCH_SAME_M1, jj);
                  return;
                 }
               continue;
              }
            s.break1 = jj;
            s.break1_m1 = mt;
            s.state = R411_SS_BREAK1;
            continue;
           }
         if(s.state == R411_SS_BREAK1)
           {
            // Chạm B khi chưa phá A không tính (chỉ ghi lại để nghiên cứu).
            if(!Cross(s.dir, mh, ml, A))
              {
               if(s.pre_touch < 0 && Touch(s.dir, mh, ml, B))
                  s.pre_touch = jj;
               continue;
              }
            s.break2 = jj;
            s.break2_m1 = mt;
            s.state = R411_SS_FRESH;
            MarkFresh(s, mt + 60);
            if(Touch(s.dir, mh, ml, B))
              {
               if(CloseOk(s.dir, mc, B))
                 {
                  s.touch = jj;
                  s.touch_m1 = mt;
                  s.state = R411_SS_USED;
                 }
               else
                  SetAmb(s, R411_AMB_TOUCH_SAME_M1, jj);
               return;
              }
            continue;
           }
         if(s.state == R411_SS_FRESH)
           {
            if(Touch(s.dir, mh, ml, B))
              {
               s.touch = jj;
               s.touch_m1 = mt;
               s.state = R411_SS_USED;
               return;
              }
           }
        }
     }

   void              Drill(R411Setup &s, int jj)
     {
      int from, to;
      if(!m_ib.Range(m_s.T(jj), m_s.Tc(jj), m_s.H(jj), m_s.L(jj), from, to))
        {
         SetAmb(s, R411_AMB_NO_M1, jj);
         return;
        }
      DrillSubs(s, jj, from, to);
     }

   // Xử lý một nến khung jj; chỉ xét M1 khi trong nến có thể có từ hai sự kiện trở lên.
   void              ProcessBar(R411Setup &s, int jj)
     {
      double h = m_s.H(jj), l = m_s.L(jj);
      double A = s.a.price, B = s.b.price;
      // Cột nghiên cứu p2_exceeded: chỉ tính nến không chứa lần phá A; nến có phá A thì xét từng phút M1 trong Drill.
      bool beyond = (s.dir < 0 ? h > s.p2.price : l < s.p2.price);
      if(s.state == R411_SS_SHAPE)
        {
         if(Cross(s.dir, h, l, A))
           {
            Drill(s, jj);
            return;
           }
         if(beyond && s.p2_exceeded < 0)
            s.p2_exceeded = jj;
         if(!Cross(s.dir, h, l, B))
            return;
         s.break1 = jj;
         s.state = R411_SS_BREAK1;
         return;
        }
      if(s.state == R411_SS_BREAK1)
        {
         if(!Cross(s.dir, h, l, A))
           {
            if(beyond && s.p2_exceeded < 0)
               s.p2_exceeded = jj;
            if(s.pre_touch < 0 && Touch(s.dir, h, l, B))
               s.pre_touch = jj;
            return;
           }
         if(Touch(s.dir, h, l, B))
           {
            Drill(s, jj);
            return;
           }
         s.break2 = jj;
         s.state = R411_SS_FRESH;
         MarkFresh(s, m_s.Tc(jj));
         return;
        }
      if(s.state == R411_SS_FRESH)
         if(Touch(s.dir, h, l, B))
           {
            s.touch = jj;
            s.state = R411_SS_USED;
           }
     }

   bool              Final(int st) const
     {
      return st == R411_SS_USED || st == R411_SS_USED_BEFORE_KNOWN || st == R411_SS_EXPIRED || st == R411_SS_AMBIGUOUS;
     }

   // Quét hồi tố từ ngay sau đỉnh/đáy p2 tới nến ready (đều đã đóng lúc setup được biết).
   void              RetroScan(R411Setup &s, int j)
     {
      int p2 = s.p2.index;
      int start = p2 + 1;
      bool breakable = (s.dir < 0) ? (m_s.L(p2) < s.b.price) : (m_s.H(p2) > s.b.price);
      if(breakable)
        {
         int from, to;
         if(!m_ib.Range(m_s.T(p2), m_s.Tc(p2), m_s.H(p2), m_s.L(p2), from, to))
           {
            SetAmb(s, R411_AMB_P2_BAR, p2);
            return;
           }
         int k = -1;
         for(int m = from; m < to; m++)
            if((s.dir < 0 && m_ib.H(m) >= m_s.H(p2)) || (s.dir > 0 && m_ib.L(m) <= m_s.L(p2)))
              {
               k = m;
               break;
              }
         if(k < 0 || Cross(s.dir, m_ib.H(k), m_ib.L(k), s.b.price))
           {
            SetAmb(s, R411_AMB_P2_BAR, p2);
            return;
           }
         DrillSubs(s, p2, k + 1, to);
         if(Final(s.state))
           {
            if(s.state == R411_SS_USED)
               s.state = R411_SS_USED_BEFORE_KNOWN;
            return;
           }
        }
      for(int jj = start; jj <= j; jj++)
        {
         ProcessBar(s, jj);
         if(Final(s.state))
            break;
        }
      if(s.state == R411_SS_USED)
         s.state = R411_SS_USED_BEFORE_KNOWN;
     }

   // Áp một pivot vào khung nhìn (giống quy tắc nghiên cứu); trả true nếu tạo hình 411.
   bool              ApplyPivot(R411View &vw, const R411Pivot &p, R411Cand &cand) const
     {
      if(vw.n > 0 && vw.v[vw.n - 1].side == p.side)
        {
         double last = vw.v[vw.n - 1].price;
         bool more = (p.side > 0) ? (p.price > last) : (p.price < last);
         if(!more)
            return false;
         vw.v[vw.n - 1] = p;
        }
      else
        {
         if(vw.n == R411_VIEW_MAX)
           {
            for(int i = 1; i < R411_VIEW_MAX; i++)
               vw.v[i - 1] = vw.v[i];
            vw.n--;
           }
         vw.v[vw.n++] = p;
        }
      if(vw.n < 4)
         return false;
      int b0 = vw.n - 4;
      int s0 = vw.v[b0].side, s1 = vw.v[b0 + 1].side, s2 = vw.v[b0 + 2].side, s3 = vw.v[b0 + 3].side;
      int dir = 0;
      if(s0 == -1 && s1 == 1 && s2 == -1 && s3 == 1 && vw.v[b0 + 2].price > vw.v[b0].price)
         dir = R411_SELL;
      else
         if(s0 == 1 && s1 == -1 && s2 == 1 && s3 == -1 && vw.v[b0 + 2].price < vw.v[b0].price)
            dir = R411_BUY;
      if(dir == 0)
         return false;
      cand.dir = dir;
      cand.a = vw.v[b0];
      cand.p1 = vw.v[b0 + 1];
      cand.b = vw.v[b0 + 2];
      cand.p2 = vw.v[b0 + 3];
      return true;
     }

   bool              SameCand(const R411Cand &x, const R411Cand &y) const
     {
      return x.dir == y.dir && x.a.index == y.a.index && x.p1.index == y.p1.index && x.b.index == y.b.index && x.p2.index == y.p2.index;
     }

   // Khóa không đổi khi soi gương: số phần tử, rồi (chỉ số nến, phía tương đối với phần tử đầu).
   int               CmpMirrorKey(const R411View &x, const R411View &y) const
     {
      if(x.n != y.n)
         return x.n < y.n ? -1 : 1;
      int sx = x.n > 0 ? x.v[0].side : 1, sy = y.n > 0 ? y.v[0].side : 1;
      for(int i = 0; i < x.n; i++)
        {
         if(x.v[i].index != y.v[i].index)
            return x.v[i].index < y.v[i].index ? -1 : 1;
         if(x.v[i].side * sx != y.v[i].side * sy)
            return x.v[i].side * sx < y.v[i].side * sy ? -1 : 1;
        }
      return 0;
     }

   // Thứ tự đầy đủ để gộp nhánh trùng: khóa gương, rồi phía tuyệt đối.
   int               CmpView(const R411View &x, const R411View &y) const
     {
      int c = CmpMirrorKey(x, y);
      if(c != 0)
         return c;
      for(int i = 0; i < x.n; i++)
         if(x.v[i].side != y.v[i].side)
            return x.v[i].side < y.v[i].side ? -1 : 1;
      return 0;
     }

   void              AddPivotRow(int side, int index, datetime known_at, int order)
     {
      ArrayResize(m_pv, m_npv + 1, 1024);
      m_pv[m_npv].side = side;
      m_pv[m_npv].index = index;
      m_pv[m_npv].price = side > 0 ? m_s.H(index) : m_s.L(index);
      m_pv[m_npv].known_at = known_at;
      m_pv[m_npv].order = order;
      m_npv++;
     }

   void              CreateSetup(const R411Cand &c, bool flag, int j)
     {
      for(int i = m_nst - 1; i >= 0 && m_st[i].ready == j; i--)
         if(m_st[i].dir == c.dir && m_st[i].a.index == c.a.index && m_st[i].p1.index == c.p1.index
            && m_st[i].b.index == c.b.index && m_st[i].p2.index == c.p2.index)
            return;
      ArrayResize(m_st, m_nst + 1, 1024);
      R411Setup s;
      s.tf = m_tf;
      s.dir = c.dir;
      s.a = c.a;
      s.p1 = c.p1;
      s.b = c.b;
      s.p2 = c.p2;
      s.ready = j;
      s.ready_at = m_s.Tc(j);
      s.state = R411_SS_SHAPE;
      s.amb = R411_AMB_NONE;
      s.order_flag = flag;
      s.break1 = -1;
      s.break2 = -1;
      s.touch = -1;
      s.break1_m1 = 0;
      s.break2_m1 = 0;
      s.touch_m1 = 0;
      s.pre_touch = -1;
      s.p2_exceeded = -1;
      s.fresh_at = 0;
      s.amb_at = 0;
      s.id = R411TfName(m_tf) + "|" + (c.dir > 0 ? "BUY" : "SELL") + "|" + R411TimeStr(m_s.T(c.a.index)) + "|"
             + R411TimeStr(m_s.T(c.p1.index)) + "|" + R411TimeStr(m_s.T(c.b.index)) + "|" + R411TimeStr(m_s.T(c.p2.index));
      RetroScan(s, j);
      m_st[m_nst] = s;
      if(!Final(s.state))
        {
         ArrayResize(m_act, m_nact + 1, 256);
         m_act[m_nact++] = m_nst;
        }
      m_nst++;
     }

   void              AdvanceActive(int j)
     {
      int keep = 0;
      for(int k = 0; k < m_nact; k++)
        {
         int i = m_act[k];
         ProcessBar(m_st[i], j);
         if(!Final(m_st[i].state) && j >= m_st[i].ready + R411_SETUP_MAX_WAIT)
            m_st[i].state = R411_SS_EXPIRED;
         if(!Final(m_st[i].state))
            m_act[keep++] = i;
        }
      m_nact = keep;
     }

   // Xử lý pivot của nến p (xác nhận ở nến j) trên mọi nhánh; tách nhánh nếu thứ tự đỉnh/đáy không xác định.
   void              ProcessPivots(int p, int j)
     {
      bool isH = m_s.PivotHigh(p, R411_PIVOT_N);
      bool isL = m_s.PivotLow(p, R411_PIVOT_N);
      if(!isH && !isL)
         return;
      R411Pivot ph, pl;
      ph.side = 1;
      ph.index = p;
      ph.price = m_s.H(p);
      pl.side = -1;
      pl.index = p;
      pl.price = m_s.L(p);
      int order = R411_ORD_SINGLE;
      if(isH && isL)
         order = m_ib.Order(m_s.T(p), m_s.Tc(p), m_s.H(p), m_s.L(p));
      datetime ka = m_s.Tc(j);
      if(isH)
         AddPivotRow(1, p, ka, order);
      if(isL)
         AddPivotRow(-1, p, ka, order);
      bool fork = (isH && isL && (order == R411_ORD_UNRESOLVED || order == R411_ORD_NO_DATA));
      // Dựng danh sách nhánh sau khi áp pivot và ứng viên setup của từng nhánh.
      int nb = fork ? m_nbr * 2 : m_nbr;
      R411View nv[];
      ArrayResize(nv, nb);
      R411Cand cands[];
      int cbranch[];
      int ncand = 0;
      for(int b = 0; b < nb; b++)
        {
         nv[b] = m_br[fork ? b / 2 : b];
         // Thứ tự áp: đỉnh trước khi HIGH_FIRST hoặc nhánh chẵn khi tách; đáy trước khi LOW_FIRST hoặc nhánh lẻ.
         bool highFirst = true;
         if(isH && isL)
           {
            if(fork)
               highFirst = (b % 2 == 0);
            else
               highFirst = (order == R411_ORD_HIGH_FIRST);
           }
         R411Pivot seq[2];
         int ns = 0;
         if(isH && isL)
           {
            seq[0] = highFirst ? ph : pl;
            seq[1] = highFirst ? pl : ph;
            ns = 2;
           }
         else
            seq[ns++] = isH ? ph : pl;
         for(int k = 0; k < ns; k++)
           {
            R411Cand c;
            if(ApplyPivot(nv[b], seq[k], c))
              {
               ArrayResize(cands, ncand + 1, 16);
               ArrayResize(cbranch, ncand + 1, 16);
               cands[ncand] = c;
               cbranch[ncand] = b;
               ncand++;
              }
           }
        }
      // Setup phát ở mọi nhánh là bình thường; chỉ ở một số nhánh thì gắn cờ mơ hồ thứ tự.
      for(int i = 0; i < ncand; i++)
        {
         bool seen = false;
         for(int k = 0; k < i; k++)
            if(SameCand(cands[k], cands[i]))
              {
               seen = true;
               break;
              }
         if(seen)
            continue;
         int inBranches = 0;
         for(int b = 0; b < nb; b++)
           {
            for(int k = 0; k < ncand; k++)
               if(cbranch[k] == b && SameCand(cands[k], cands[i]))
                 {
                  inBranches++;
                  break;
                 }
           }
         bool flag = m_overflow || (inBranches < nb);
         CreateSetup(cands[i], flag, j);
        }
      // Gộp nhánh trùng nội dung, sắp theo nội dung, giữ tối đa R411_MAX_BRANCHES.
      for(int x = 1; x < nb; x++)
        {
         R411View key = nv[x];
         int y = x - 1;
         while(y >= 0 && CmpView(nv[y], key) > 0)
           {
            nv[y + 1] = nv[y];
            y--;
           }
         nv[y + 1] = key;
        }
      int u = 0;
      for(int x = 0; x < nb; x++)
         if(u == 0 || CmpView(nv[u - 1], nv[x]) != 0)
            nv[u++] = nv[x];
      if(u > R411_MAX_BRANCHES)
        {
         // Nhánh cùng khóa gương (chỉ khác phía tuyệt đối) giữ hoặc bỏ cùng nhau.
         int keep = 0, g = 0;
         while(g < u)
           {
            int k = g + 1;
            while(k < u && CmpMirrorKey(nv[g], nv[k]) == 0)
               k++;
            if(keep + (k - g) > R411_MAX_BRANCHES)
               break;
            keep += k - g;
            g = k;
           }
         u = keep;
         m_overflow = true;
        }
      if(u == 1)
         m_overflow = false;
      ArrayResize(m_br, u);
      for(int x = 0; x < u; x++)
         m_br[x] = nv[x];
      m_nbr = u;
     }

public:
                     CR411DoubleBreak() { m_s = NULL; m_ib = NULL; m_nbr = 0; m_nst = 0; m_nact = 0; m_npv = 0; m_overflow = false; }
   void              Init(CR411Series *s, const CR411Intrabar *ib)
     {
      m_s = s;
      m_ib = ib;
      m_tf = s.Tf();
      m_nbr = 1;
      ArrayResize(m_br, 1);
      m_br[0].n = 0;
      m_overflow = false;
      m_nst = 0;
      m_nact = 0;
      m_npv = 0;
      ArrayResize(m_st, 0, 1024);
      ArrayResize(m_act, 0, 256);
      ArrayResize(m_pv, 0, 1024);
     }

   // Gọi ngay sau khi nến j được thêm vào chuỗi: cập nhật setup cũ bằng nến j rồi xét pivot mới (p = j-3).
   void              OnBarClosed(int j)
     {
      AdvanceActive(j);
      int p = j - R411_PIVOT_N;
      if(p >= R411_PIVOT_N)
         ProcessPivots(p, j);
     }

   int               Tf() const { return m_tf; }
   int               SetupCount() const { return m_nst; }
   void              GetSetup(int i, R411Setup &s) const { s = m_st[i]; }
   int               PivotCount() const { return m_npv; }
   void              GetPivot(int i, R411PivotRow &r) const { r = m_pv[i]; }
   int               BranchCount() const { return m_nbr; }
   void              GetBranch(int i, R411View &v) const { v = m_br[i]; }
  };

#endif
