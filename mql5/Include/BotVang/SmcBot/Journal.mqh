// Nhật ký SmcBot trong Common\Files\<thư mục>: setups.csv (mỗi kèo: đặt lệnh hay bỏ, lý do) và trades.csv (mỗi lệnh đã
// đóng một dòng, có kết quả theo R). Không ghi số tài khoản hay dữ liệu đăng nhập.
#ifndef BOTVANG_SMCBOT_JOURNAL_MQH
#define BOTVANG_SMCBOT_JOURNAL_MQH

class CSbJournal
  {
private:
   int               m_setups;
   int               m_trades;
   bool              m_dirty;

   int               OpenCsv(const string path, const string header)
     {
      int h = FileOpen(path, FILE_READ | FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON | FILE_SHARE_READ);
      if(h == INVALID_HANDLE)
         return h;
      if(FileSize(h) == 0)
         FileWriteString(h, header + "\r\n");
      FileSeek(h, 0, SEEK_END);
      return h;
     }

   void              Line(const int h, const string text)
     {
      if(h == INVALID_HANDLE)
         return;
      FileWriteString(h, text + "\r\n");
      m_dirty = true;
     }

public:
                     CSbJournal() : m_setups(INVALID_HANDLE), m_trades(INVALID_HANDLE), m_dirty(false) {}

   bool              Open(const string folder)
     {
      m_setups = OpenCsv(folder + "\\setups.csv", "time;side;choch;swept;level;entry;sl;tp;risk;status");
      m_trades = OpenCsv(folder + "\\trades.csv", "made;open_time;close_time;side;level;entry_plan;entry;sl;tp;exit;reason;volume;"
                         "risk;r;profit;swap;commission;net;hold_s;balance");
      return m_setups != INVALID_HANDLE && m_trades != INVALID_HANDLE;
     }

   void              Close()
     {
      if(m_setups != INVALID_HANDLE)
         FileClose(m_setups);
      if(m_trades != INVALID_HANDLE)
         FileClose(m_trades);
      m_setups = INVALID_HANDLE;
      m_trades = INVALID_HANDLE;
     }

   // Ghi các dòng mới xuống đĩa; bot gọi mỗi giây từ bộ hẹn giờ
   void              Flush()
     {
      if(!m_dirty)
         return;
      if(m_setups != INVALID_HANDLE)
         FileFlush(m_setups);
      if(m_trades != INVALID_HANDLE)
         FileFlush(m_trades);
      m_dirty = false;
     }

   void              Setup(const string side, const bool choch, const bool swept, const string level, const double entry, const double sl,
                           const double tp, const string status)
     {
      Line(m_setups, StringFormat("%s;%s;%d;%d;%s;%.3f;%.3f;%.3f;%.3f;%s", TimeToString(TimeCurrent(), TIME_DATE | TIME_SECONDS), side,
                                  (int)choch, (int)swept, level, entry, sl, tp, MathAbs(entry - sl), status));
     }

   void              Trade(const datetime made, const datetime openTime, const string side, const string level, const double entryPlan,
                           const double entry, const double sl, const double tp, const double exitPrice, const string reason,
                           const double volume, const double risk, const double r, const double profit, const double swap,
                           const double commission)
     {
      datetime now = TimeCurrent();
      Line(m_trades, StringFormat("%s;%s;%s;%s;%s;%.3f;%.3f;%.3f;%.3f;%.3f;%s;%.2f;%.3f;%.3f;%.2f;%.2f;%.2f;%.2f;%I64d;%.2f",
                                  TimeToString(made, TIME_DATE | TIME_SECONDS), TimeToString(openTime, TIME_DATE | TIME_SECONDS),
                                  TimeToString(now, TIME_DATE | TIME_SECONDS), side, level, entryPlan, entry, sl, tp, exitPrice, reason, volume,
                                  risk, r, profit, swap, commission, profit + swap + commission, (long)(now - openTime),
                                  AccountInfoDouble(ACCOUNT_BALANCE)));
     }
  };

#endif
