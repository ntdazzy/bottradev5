// Kiểu dữ liệu chung của bot lưới GridStop: cấu hình, trạng thái vòng, ảnh chụp lệnh của bot.
#ifndef BOTVANG_GRIDSTOP_TYPES_MQH
#define BOTVANG_GRIDSTOP_TYPES_MQH

#define GS_NAME    "GridStop"
#define GS_VERSION "3.20"
#define GS_MAX_ROWS 256    // giới hạn mảng ảnh chụp (vị thế/lệnh chờ của bot)

// Mốc thời gian (ms): máy thử dùng giờ giả lập, chạy thật dùng đồng hồ máy
ulong GsNowMs() { return MQLInfoInteger(MQL_TESTER) ? (ulong)TimeCurrent() * 1000 : GetTickCount64(); }

enum GsMode
  {
   GS_MODE_RESEED = 0,   // kiểu 1: dừng lỗ chung, chạm là đóng hết, xóa sạch, rải lại lưới mới
   GS_MODE_CLIP = 1      // kiểu 2 (giống clip): mỗi lệnh dừng lỗ riêng, chỉ đóng lệnh chạm, giữ lệnh lời, lưới bám giá
  };

enum GsSideState
  {
   GS_SIDE_RUN = 0,       // phía đang chạy
   GS_SIDE_CLOSING = 1,   // phía đã chạm dừng lỗ/chốt lời, đang đóng các vị thế của phía đó
   GS_SIDE_WAIT = 2       // phía đã đóng hết, chờ rải lại
  };

enum GsPhase
  {
   GS_IDLE,     // chưa có vòng: chờ rải lưới mới
   GS_RUNNING,  // đang chạy vòng: kéo dừng lỗ chung, đổi lệnh chờ phía ngược khi giá chạy một chiều
   GS_CLOSING   // đã chạm dừng lỗ/chốt lời: đóng hết vị thế
  };

struct GsConfig
  {
   string            symbol;
   int               mode;          // GsMode
   bool              side_close;    // kiểu 1: chạm SL phía nào chỉ đóng phía đó, rải lại riêng phía đó (false = đóng hết 2 phía)
   double            lot;
   double            first_offset;  // lệnh chờ gần nhất cách giá bao nhiêu (theo giá)
   double            step;          // khoảng cách các lệnh chờ sau đó
   double            trail;         // dừng lỗ chung luôn cách giá tốt nhất bao nhiêu
   double            be_trigger;    // giá vượt điểm vào lệnh mới nhất bao nhiêu thì kéo dừng lỗ chung về hòa lệnh đó (0 = tắt)
   int               max_orders;    // kiểu 1: tổng vị thế + lệnh chờ tối đa; kiểu 2: số lệnh chờ hai đầu (mỗi phía một nửa)
   int               max_positions; // kiểu 2: số vị thế mở tối đa
   double            lock_start;    // khóa lời: lệnh (kiểu 1: lệnh mới nhất) lời từ bấy nhiêu (theo giá) thì khóa lời (0 = tắt)
   double            lock_keep;     // khóa lời: dừng lỗ ít nhất ở điểm vào + bấy nhiêu (giữ sẵn một khoản lời)
   double            lock_trail;    // khóa lời: dừng lỗ bám cách giá tốt nhất bấy nhiêu
   double            basket_lock;   // kiểu 1: cả rổ lời (USD, sau phí) từ bấy nhiêu thì canh chốt (0 = tắt)
   double            basket_keep;   // kiểu 1: lời rổ tụt còn bấy nhiêu phần so với lúc cao nhất thì chốt hết (0,5 = một nửa)
   bool              use_tp;        // chốt lời toàn bộ ở cản gần nhất
   int               pivot_wing;    // số nến mỗi bên để nhận đỉnh/đáy sóng
   int               pivot_lookback;// số nến đã đóng xét mỗi khung
   double            tp_min_dist;   // cản phải cách lệnh chờ đầu tiên ít nhất bao nhiêu
   double            max_spread;    // chênh lệch mua-bán từ mức này thì rút lệnh chờ, chờ ổn định (0 = bằng trail)
   double            sl_push_step;  // đẩy dừng lỗ chung lên sàn khi nó đã đi thêm ít nhất bao nhiêu
   int               max_req_1m;    // bộ hãm: tối đa yêu cầu gửi sàn trong 60 giây
   int               max_req_30m;   // bộ hãm: tối đa yêu cầu gửi sàn trong 30 phút
   int               seed_reserve;  // số yêu cầu dành cho một lần rải lại lưới
   long              magic;
  };

// Ảnh chụp lệnh của bot (đúng magic + mã) tại một thời điểm
struct GsBook
  {
   int               buys;
   int               sells;
   ulong             buy_ticket[GS_MAX_ROWS];
   double            buy_sl[GS_MAX_ROWS];          // dừng lỗ (lấy mức đang gửi sửa nếu sàn chưa xác nhận)
   double            buy_sl_server[GS_MAX_ROWS];   // dừng lỗ thật đang nằm trên sàn
   double            buy_tp[GS_MAX_ROWS];
   double            buy_open[GS_MAX_ROWS];        // giá vào lệnh
   ulong             sell_ticket[GS_MAX_ROWS];
   double            sell_sl[GS_MAX_ROWS];
   double            sell_sl_server[GS_MAX_ROWS];
   double            sell_tp[GS_MAX_ROWS];
   double            sell_open[GS_MAX_ROWS];
   double            top_buy;       // điểm vào cao nhất của vị thế mua (0 nếu không có)
   double            low_sell;      // điểm vào thấp nhất của vị thế bán (0 nếu không có)
   int               buy_stops;
   int               sell_stops;
   ulong             buy_stop_ticket[GS_MAX_ROWS];
   double            buy_stop_price[GS_MAX_ROWS];   // giá đích nếu lệnh đang được dời
   double            buy_stop_tp[GS_MAX_ROWS];      // chốt lời của lệnh chờ (đích nếu đang dời)
   ulong             sell_stop_ticket[GS_MAX_ROWS];
   double            sell_stop_price[GS_MAX_ROWS];
   double            sell_stop_tp[GS_MAX_ROWS];
   int               others;        // lệnh chờ khác loại của bot (không dùng ở bản 3): xóa
   ulong             other_ticket[GS_MAX_ROWS];
   double            float_pnl;     // lời/lỗ đang mở (gồm phí qua đêm)
  };

#endif
