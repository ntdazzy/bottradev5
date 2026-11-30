// Xuất nến M1 (giá Bid) kèm số tick và spread trong MÁY THỬ MT5 ra Common\Files\<InpFolder>\<mã>_<năm>.bin để nghiên cứu ngoài MT5
// (cùng dữ liệu máy thử dùng cho các năm không có tick thật). Mỗi nến 32 byte: int64 time (giây), int32 open/high/low/close ×1000,
// int32 tick_volume, int32 spread (point). Chạy với -Period M1. Không gửi lệnh.
#property strict
#property version     "1.00"
#property description "Xuất nến M1 + số tick + spread ra tệp nhị phân (chỉ máy thử, không gửi lệnh)."

input string   InpFolder = "GridStop\\m1";      // Thư mục trong Common\Files (công cụ máy thử đặt)
input bool     InpJournal = false;               // (không dùng)

datetime lastBar = 0;
int      fh = INVALID_HANDLE;
int      curYear = 0;
long     nBars = 0;

int OnInit()
  {
   if(!MQLInfoInteger(MQL_TESTER))
      return INIT_FAILED;
   return INIT_SUCCEEDED;
  }

void OnTick()
  {
   datetime t = iTime(_Symbol, PERIOD_M1, 0);
   if(t == lastBar)
      return;
   lastBar = t;
   MqlRates r[];
   if(CopyRates(_Symbol, PERIOD_M1, 1, 1, r) != 1)
      return;
   MqlDateTime d;
   TimeToStruct(r[0].time, d);
   if(d.year != curYear)
     {
      if(fh != INVALID_HANDLE)
         FileClose(fh);
      curYear = d.year;
      fh = FileOpen(StringFormat("%s\\%s_%04d.bin", InpFolder, _Symbol, curYear), FILE_WRITE | FILE_BIN | FILE_COMMON);
     }
   if(fh == INVALID_HANDLE)
      return;
   FileWriteLong(fh, (long)r[0].time);
   FileWriteInteger(fh, (int)MathRound(r[0].open * 1000));
   FileWriteInteger(fh, (int)MathRound(r[0].high * 1000));
   FileWriteInteger(fh, (int)MathRound(r[0].low * 1000));
   FileWriteInteger(fh, (int)MathRound(r[0].close * 1000));
   FileWriteInteger(fh, (int)r[0].tick_volume);
   FileWriteInteger(fh, r[0].spread);
   nBars++;
  }

void OnDeinit(const int reason)
  {
   if(fh != INVALID_HANDLE)
      FileClose(fh);
   PrintFormat("[BAREXPORT] DONE bars=%I64d", nBars);
  }
