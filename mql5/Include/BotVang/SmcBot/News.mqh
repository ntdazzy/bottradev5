// Lịch tin mạnh (NFP, CPI, FOMC) đọc từ Common\Files\<tệp>, mỗi dòng "YYYY.MM.DD HH:MM" theo giờ sàn (UTC+0).
// Dùng để không vào lệnh trong khoảng trước/sau giờ ra tin. Máy thử MT5 không dùng được lịch kinh tế nên phải đọc từ tệp.
#ifndef BOTVANG_SMCBOT_NEWS_MQH
#define BOTVANG_SMCBOT_NEWS_MQH

class CSbNews
  {
private:
   datetime          m_t[];
   int               m_n;

public:
   // Trả về số tin đọc được; −1 nếu không mở được tệp
   int               Load(const string path)
     {
      m_n = 0;
      ArrayResize(m_t, 0, 256);
      int h = FileOpen(path, FILE_READ | FILE_TXT | FILE_ANSI | FILE_COMMON | FILE_SHARE_READ);
      if(h == INVALID_HANDLE)
         return -1;
      while(!FileIsEnding(h))
        {
         string line = FileReadString(h);
         StringTrimLeft(line);
         StringTrimRight(line);
         if(StringLen(line) < 16)
            continue;
         datetime t = StringToTime(line);
         if(t <= 0)
            continue;
         ArrayResize(m_t, m_n + 1, 256);
         m_t[m_n++] = t;
        }
      FileClose(h);
      return m_n;
     }

   // Có tin trong khoảng [t − afterMin, t + beforeMin] (tức là t nằm từ beforeMin phút trước tin tới afterMin phút sau tin)
   bool              Blocked(const datetime t, const int beforeMin, const int afterMin) const
     {
      for(int k = 0; k < m_n; k++)
         if(t >= m_t[k] - beforeMin * 60 && t <= m_t[k] + afterMin * 60)
            return true;
      return false;
     }
  };

#endif
