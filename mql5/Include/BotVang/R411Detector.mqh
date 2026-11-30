// R411Detector.mqh — điều phối detector M1 trên nhiều khung theo đúng thứ tự thời gian đóng nến.
// Nến chỉ được đưa vào khi giờ đóng <= T; cùng giờ đóng thì khung lớn trước (SPEC mục 30, 43.1).
// Dùng chung cho R411SelfTest, R411ParityExport và EA sau này. Không gửi lệnh.
#ifndef R411_DETECTOR_MQH
#define R411_DETECTOR_MQH

#include "R411Types.mqh"
#include "R411Series.mqh"
#include "R411Zones.mqh"
#include "R411DoubleBreak.mqh"

class CR411BarBuf
  {
public:
   R411Bar           b[];
   int               n;
                     CR411BarBuf() { n = 0; }
  };

class CR411Detector
  {
private:
   CR411BarBuf       m_in[R411_TF_COUNT];
   int               m_cur[R411_TF_COUNT];
   CR411Series       m_ser[R411_TF_COUNT];
   CR411ZoneBook     m_zb[R411_TF_COUNT];
   CR411DoubleBreak  m_db[R411_TF_COUNT];
   const CR411Intrabar *m_ib;

public:
   static bool       IsZoneTf(int tf) { return tf == R411_TF_M30 || tf == R411_TF_H1 || tf == R411_TF_H4 || tf == R411_TF_D1 || tf == R411_TF_W1; }
   static bool       Is411Tf(int tf) { return tf == R411_TF_M15 || tf == R411_TF_M30 || tf == R411_TF_H1 || tf == R411_TF_H4 || tf == R411_TF_D1; }

   void              Init(const CR411Intrabar *ib)
     {
      m_ib = ib;
      for(int tf = R411_TF_M15; tf < R411_TF_COUNT; tf++)
        {
         m_cur[tf] = 0;
         m_in[tf].n = 0;
         ArrayResize(m_in[tf].b, 0);
         m_ser[tf].Init(tf);
         if(IsZoneTf(tf))
            m_zb[tf].Init(GetPointer(m_ser[tf]));
         if(Is411Tf(tf))
            m_db[tf].Init(GetPointer(m_ser[tf]), ib);
        }
     }

   // Nạp nến đầu vào của một khung (đã sắp theo giờ). Detector chỉ đọc tới đâu ProcessUntil cho phép.
   void              SetInput(int tf, const R411Bar &bars[], int n)
     {
      m_in[tf].n = n;
      ArrayResize(m_in[tf].b, n);
      for(int i = 0; i < n; i++)
         m_in[tf].b[i] = bars[i];
      m_cur[tf] = 0;
     }

   // Đưa mọi nến có giờ đóng <= T vào detector theo thứ tự giờ đóng; trả số nến đã xử lý.
   int               ProcessUntil(datetime T)
     {
      int done = 0;
      while(true)
        {
         datetime next = 0;
         for(int tf = R411_TF_M15; tf < R411_TF_COUNT; tf++)
            if(m_cur[tf] < m_in[tf].n)
              {
               datetime tc = m_in[tf].b[m_cur[tf]].t + R411TfSeconds(tf);
               if(tc <= T && (next == 0 || tc < next))
                  next = tc;
              }
         if(next == 0)
            break;
         for(int tf = R411_TF_COUNT - 1; tf >= R411_TF_M15; tf--)
           {
            if(m_cur[tf] >= m_in[tf].n)
               continue;
            if(m_in[tf].b[m_cur[tf]].t + R411TfSeconds(tf) != next)
               continue;
            if(!m_ser[tf].Append(m_in[tf].b[m_cur[tf]]))
              {
               m_cur[tf]++;
               continue;
              }
            m_cur[tf]++;
            int j = m_ser[tf].Size() - 1;
            if(IsZoneTf(tf))
               m_zb[tf].OnBarClosed(j);
            if(Is411Tf(tf))
               m_db[tf].OnBarClosed(j);
            done++;
           }
        }
      return done;
     }

   CR411Series      *Series(int tf) { return GetPointer(m_ser[tf]); }
   CR411ZoneBook    *Zones(int tf) { return GetPointer(m_zb[tf]); }
   CR411DoubleBreak *Setups(int tf) { return GetPointer(m_db[tf]); }
  };

#endif
