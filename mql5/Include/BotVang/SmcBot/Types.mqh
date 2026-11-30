// Kiểu dữ liệu chung của SmcBot: cấu hình, lần phá cấu trúc, kèo vào lệnh.
#ifndef BOTVANG_SMCBOT_TYPES_MQH
#define BOTVANG_SMCBOT_TYPES_MQH

#define SB_NAME    "SmcBot"
#define SB_VERSION "1.00"

enum SbLevel
  {
   SB_LEVEL_OB = 0,    // giá mở cửa cây nến ngược màu cuối cùng ở chân sóng (mức SNR/MSNR, khối OB)
   SB_LEVEL_FVG = 1,   // mép gần của khoảng trống giá (FVG) trong chân sóng phá cấu trúc
   SB_LEVEL_OTE = 2,   // vùng hồi Fibonacci (OTE) của chân sóng
   SB_LEVEL_KEY = 3    // chế độ mức SNR: giá mở cửa nến đầu của cặp nến nhấn chìm (không cần phá cấu trúc)
  };

enum SbEvent
  {
   SB_EVENT_CHOCH = 0, // chỉ lần phá đổi xu hướng (CHoCH)
   SB_EVENT_BOS = 1,   // chỉ lần phá cùng xu hướng (BOS)
   SB_EVENT_ANY = 2    // cả hai
  };

enum SbTarget
  {
   SB_TP_R = 0,        // chốt lời = số lần R
   SB_TP_LEG = 1       // chốt lời ở đỉnh/đáy chân sóng vừa phá ("ngay trên đỉnh cũ")
  };

struct SbConfig
  {
   string            symbol;
   ENUM_TIMEFRAMES   tf;            // khung đọc cấu trúc và tìm kèo
   ENUM_TIMEFRAMES   htf;           // khung lọc xu hướng (PERIOD_CURRENT = tắt)
   int               pivot;         // đỉnh/đáy: cao/thấp hơn bấy nhiêu nến mỗi bên
   int               htf_pivot;
   int               event;         // SbEvent
   int               level;         // SbLevel
   double            ote;           // mức hồi OTE (0,705 = hồi 70,5% chân sóng)
   bool              fresh;         // mức phải chưa bị giá quay lại chạm từ lúc hình thành tới nến phá
   bool              need_sweep;    // chân sóng phải quét đáy/đỉnh trước đó (thanh khoản) rồi mới phá
   double            sl_buffer_atr; // dừng lỗ cách cực trị chân sóng thêm bấy nhiêu ATR
   double            min_risk;      // khoảng dừng lỗ nhỏ nhất (giá) — nhỏ hơn thì bỏ kèo
   double            max_risk;      // khoảng dừng lỗ lớn nhất (giá) — lớn hơn thì bỏ kèo
   int               target;        // SbTarget
   double            tp_r;          // chốt lời bấy nhiêu R (SB_TP_R)
   double            min_tp_r;      // chốt ở đỉnh cũ: phải xa ít nhất bấy nhiêu R mới vào
   int               expiry_bars;   // lệnh chờ sống tối đa bấy nhiêu nến khung tf
   int               hour_from;     // chỉ đặt lệnh từ giờ này (giờ sàn)
   int               hour_to;       // tới trước giờ này (giờ sàn); from == to = cả ngày
   int               max_trades_day;// tối đa số lệnh khớp mỗi ngày (giờ sàn)
   double            max_spread;    // chênh lệch lớn hơn thì không đặt lệnh (0 = tắt)
   double            lot;           // lot cố định
   double            risk_pct;      // > 0: lot theo % vốn mỗi lệnh (làm tròn xuống), thay cho lot cố định
   double            be_r;          // lời bấy nhiêu R thì dời dừng lỗ về điểm vào (0 = tắt)
   double            partial_pct;   // lúc đó chốt bấy nhiêu % khối lượng (0 = không chốt một phần)
   bool              partial_counter_only; // chỉ chốt một phần khi lệnh ngược xu hướng khung lớn
   long              magic;
  };

// Một lần phá cấu trúc trên khung tf và các mức của chân sóng phá
struct SbBreak
  {
   bool              valid;
   int               dir;           // +1 phá lên, −1 phá xuống
   bool              choch;         // phá ngược xu hướng trước đó
   bool              initial;       // lần phá đầu tiên (chưa có xu hướng): bỏ
   int               i;             // nến phá (đã đóng)
   int               pivot;         // nến đỉnh/đáy bị phá
   int               origin;        // nến cực trị của chân sóng (đáy thấp nhất giữa đỉnh bị phá và nến phá, khi phá lên)
   double            origin_price;  // giá cực trị đó
   double            leg_end;       // giá xa nhất của chân sóng tính tới nến phá
   bool              swept;         // cực trị chân sóng vượt qua đáy/đỉnh xác nhận trước đó (quét thanh khoản)
  };

// Kèo đang chờ khớp
struct SbSetup
  {
   bool              on;
   int               dir;
   int               level_type;
   datetime          made;          // lúc tạo (đóng nến phá)
   datetime          expires;
   double            entry;
   double            sl;
   double            tp;
   double            leg_end;
   ulong             ticket;        // lệnh chờ trên sàn (0 = chưa đặt)
   bool              cancel_on_tp;  // giá chạy tới chốt lời trước khi khớp thì hủy kèo (kiểu phá cấu trúc)
   bool              cancel_on_sl;  // giá chạm mức dừng lỗ trước khi khớp thì hủy kèo (kèo hỏng)
   bool              counter;       // lệnh ngược xu hướng khung lớn
  };

#endif
