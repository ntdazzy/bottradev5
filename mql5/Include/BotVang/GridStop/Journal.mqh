// Nhật ký GridStop: events.csv (từng sự kiện) và cycles.csv (mỗi vòng một dòng) trong Common\Files\<thư mục>.
// Không ghi số tài khoản hay dữ liệu đăng nhập.
#ifndef BOTVANG_GRIDSTOP_JOURNAL_MQH
#define BOTVANG_GRIDSTOP_JOURNAL_MQH

class CGsJournal
  {
private:
   int               m_events;
   int               m_cycles;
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
                     CGsJournal() : m_events(INVALID_HANDLE), m_cycles(INVALID_HANDLE), m_dirty(false) {}

   // Ghi các dòng mới xuống đĩa. Bot gọi mỗi giây từ bộ hẹn giờ, không ghi đĩa ngay trong lúc xử lý giá/lệnh.
   void              Flush()
     {
      if(!m_dirty)
         return;
      if(m_events != INVALID_HANDLE)
         FileFlush(m_events);
      if(m_cycles != INVALID_HANDLE)
         FileFlush(m_cycles);
      m_dirty = false;
     }

   bool              Open(const string folder)
     {
      m_events = OpenCsv(folder + "\\events.csv", "time;cycle;event;side;ticket;price;sl;volume;profit;bid;ask;balance;equity;note");
      m_cycles = OpenCsv(folder + "\\cycles.csv", "cycle;start;end;anchor_ask;anchor_bid;step;reason;buy_fills;sell_fills;max_open;worst_float;pnl;balance;requests;price_pnl;commission;entry_slip;entry_spread");
      return m_events != INVALID_HANDLE && m_cycles != INVALID_HANDLE;
     }

   void              Close()
     {
      if(m_events != INVALID_HANDLE)
         FileClose(m_events);
      if(m_cycles != INVALID_HANDLE)
         FileClose(m_cycles);
      m_events = INVALID_HANDLE;
      m_cycles = INVALID_HANDLE;
     }

   void              Event(const long cycle, const string event, const string side, const ulong ticket, const double price,
                           const double sl, const double volume, const double profit, const string note)
     {
      MqlTick q;
      SymbolInfoTick(_Symbol, q);
      Line(m_events, StringFormat("%s;%I64d;%s;%s;%I64u;%.3f;%.3f;%.2f;%.2f;%.3f;%.3f;%.2f;%.2f;%s",
                                  TimeToString(TimeCurrent(), TIME_DATE | TIME_SECONDS), cycle, event, side, ticket, price, sl, volume, profit,
                                  q.bid, q.ask, AccountInfoDouble(ACCOUNT_BALANCE), AccountInfoDouble(ACCOUNT_EQUITY), note));
     }

   void              Cycle(const long cycle, const datetime start, const double anchorAsk, const double anchorBid, const double step,
                           const string reason, const int buyFills, const int sellFills, const int maxOpen, const double worstFloat, const double pnl,
                           const long requests, const double pricePnl, const double commission, const double entrySlip, const double entrySpread)
     {
      Line(m_cycles, StringFormat("%I64d;%s;%s;%.3f;%.3f;%.3f;%s;%d;%d;%d;%.2f;%.2f;%.2f;%I64d;%.2f;%.2f;%.2f;%.2f",
                                  cycle, TimeToString(start, TIME_DATE | TIME_SECONDS), TimeToString(TimeCurrent(), TIME_DATE | TIME_SECONDS),
                                  anchorAsk, anchorBid, step, reason, buyFills, sellFills, maxOpen, worstFloat, pnl, AccountInfoDouble(ACCOUNT_BALANCE), requests,
                                  pricePnl, commission, entrySlip, entrySpread));
     }
  };

#endif
