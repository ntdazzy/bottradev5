// Nhật ký FlipTrail trong Common\Files\<thư mục>: events.csv (lệnh khớp, đóng, khóa lời, lỗi sàn) và trades.csv (mỗi
// vị thế đã đóng một dòng). Việc dời lệnh chờ diễn ra liên tục nên chỉ đếm, không ghi từng dòng. Không ghi số tài khoản.
#ifndef BOTVANG_FLIPTRAIL_JOURNAL_MQH
#define BOTVANG_FLIPTRAIL_JOURNAL_MQH

class CFtJournal
  {
private:
   int               m_events;
   int               m_trades;
   bool              m_dirty;     // có dòng mới chưa ghi xuống đĩa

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
                     CFtJournal() : m_events(INVALID_HANDLE), m_trades(INVALID_HANDLE), m_dirty(false) {}

   bool              Open(const string folder)
     {
      m_events = OpenCsv(folder + "\\events.csv", "time;event;side;ticket;price;sl;profit;bid;ask;note");
      m_trades = OpenCsv(folder + "\\trades.csv", "open_time;close_time;side;order_price;entry;exit;sl_at_exit;reason;volume;"
                         "profit;swap;commission;net;slip_in;slip_out;mfe;hold_s;balance");
      return m_events != INVALID_HANDLE && m_trades != INVALID_HANDLE;
     }

   void              Close()
     {
      if(m_events != INVALID_HANDLE)
         FileClose(m_events);
      if(m_trades != INVALID_HANDLE)
         FileClose(m_trades);
      m_events = INVALID_HANDLE;
      m_trades = INVALID_HANDLE;
     }

   // Ghi các dòng mới xuống đĩa. Bot gọi mỗi giây từ bộ hẹn giờ, không ghi đĩa ngay trong lúc xử lý giá/lệnh.
   void              Flush()
     {
      if(!m_dirty)
         return;
      if(m_events != INVALID_HANDLE)
         FileFlush(m_events);
      if(m_trades != INVALID_HANDLE)
         FileFlush(m_trades);
      m_dirty = false;
     }

   void              Event(const string event, const string side, const ulong ticket, const double price, const double sl,
                           const double profit, const double bid, const double ask, const string note)
     {
      Line(m_events, StringFormat("%s;%s;%s;%I64u;%.3f;%.3f;%.2f;%.3f;%.3f;%s", TimeToString(TimeCurrent(), TIME_DATE | TIME_SECONDS),
                                  event, side, ticket, price, sl, profit, bid, ask, note));
     }

   void              Trade(const datetime openTime, const string side, const double orderPrice, const double entry, const double exitPrice,
                           const double slAtExit, const string reason, const double volume, const double profit, const double swap,
                           const double commission, const double slipIn, const double slipOut, const double mfe)
     {
      datetime now = TimeCurrent();
      Line(m_trades, StringFormat("%s;%s;%s;%.3f;%.3f;%.3f;%.3f;%s;%.2f;%.2f;%.2f;%.2f;%.2f;%.3f;%.3f;%.3f;%I64d;%.2f",
                                  TimeToString(openTime, TIME_DATE | TIME_SECONDS), TimeToString(now, TIME_DATE | TIME_SECONDS), side,
                                  orderPrice, entry, exitPrice, slAtExit, reason, volume, profit, swap, commission, profit + swap + commission,
                                  slipIn, slipOut, mfe, (long)(now - openTime), AccountInfoDouble(ACCOUNT_BALANCE)));
     }
  };

#endif
