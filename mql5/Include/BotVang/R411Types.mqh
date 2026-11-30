// R411Types.mqh — kiểu dữ liệu, hằng số và tên gọi của bot R411 (SPEC mục 4, 18, 43).
// Chỉ khai báo và hàm đổi tên; không chứa detector. Không gửi lệnh.
#ifndef R411_TYPES_MQH
#define R411_TYPES_MQH

#define R411_SPEC_VERSION "R411-CAUSAL-V2-M1"

// Khung thời gian dùng trong bot (chỉ số mảng).
#define R411_TF_M1   0
#define R411_TF_M15  1
#define R411_TF_M30  2
#define R411_TF_H1   3
#define R411_TF_H4   4
#define R411_TF_D1   5
#define R411_TF_W1   6
#define R411_TF_COUNT 7

// Vai vùng và hướng setup.
#define R411_SUP   1
#define R411_RES  -1
#define R411_BUY   1
#define R411_SELL -1

// Tham số M1 (SPEC 43.10). Nhãn nguồn ghi cạnh từng tham số.
#define R411_ATR_N            14     // RESEARCH_VALIDATED
#define R411_PIVOT_N          3      // RESEARCH_VALIDATED: pivot 411 và cụm
#define R411_SWING_N          12     // RESEARCH_VALIDATED
#define R411_SWING_DEPART     1.5    // RESEARCH_VALIDATED
#define R411_CLUSTER_DEP      0.6    // RESEARCH_VALIDATED
#define R411_CLUSTER_TOL      0.18   // RESEARCH_VALIDATED
#define R411_CLUSTER_LOOKBACK 180    // RESEARCH_VALIDATED
#define R411_CLUSTER_PAD      0.05   // RESEARCH_VALIDATED
#define R411_DOJI_BODY        0.25   // RESEARCH (PDF không cho số)
#define R411_DOJI_MOMENTUM    0.60   // RESEARCH (PDF không cho số)
#define R411_SETUP_MAX_WAIT   900    // RESEARCH_VALIDATED
#define R411_MAX_BRANCHES     8      // ENGINEERING_SAFETY
#define R411_VIEW_MAX         8

// Họ vùng.
#define R411_FAM_SWING_HIGH    0
#define R411_FAM_SWING_LOW     1
#define R411_FAM_CLUSTER_HIGH  2
#define R411_FAM_CLUSTER_LOW   3
#define R411_FAM_CLASSIC_V     4
#define R411_FAM_CLASSIC_A     5
#define R411_FAM_GAP_BULL      6
#define R411_FAM_GAP_BEAR      7
#define R411_FAM_DOJI_BULL     8
#define R411_FAM_DOJI_BEAR     9

// Trạng thái vùng theo kỳ vai (SPEC 43.7). INVALID chỉ là sự kiện, vùng lập tức sang kỳ mới.
#define R411_ZS_FRESH          0
#define R411_ZS_USED           1
#define R411_ZS_INVALID        2
#define R411_ZS_FLIPPED_FRESH  3

// Sự kiện vùng.
#define R411_ZE_TOUCH_FIRST 0
#define R411_ZE_INVALID     1
#define R411_ZE_FLIP        2

// Thứ tự đỉnh/đáy trong một nến (SPEC 43.4).
#define R411_ORD_SINGLE      0
#define R411_ORD_HIGH_FIRST  1
#define R411_ORD_LOW_FIRST   2
#define R411_ORD_UNRESOLVED  3
#define R411_ORD_NO_DATA     4

// Trạng thái setup 411 (SPEC 43.8).
#define R411_SS_SHAPE             0
#define R411_SS_BREAK1            1
#define R411_SS_FRESH             2
#define R411_SS_USED              3
#define R411_SS_USED_BEFORE_KNOWN 4
#define R411_SS_EXPIRED           5
#define R411_SS_AMBIGUOUS         6

// Lý do mơ hồ của setup.
#define R411_AMB_NONE          0
#define R411_AMB_P2_BAR        1
#define R411_AMB_NO_M1         2
#define R411_AMB_GAP_BOTH      3
#define R411_AMB_TOUCH_SAME_M1 4

// Nến đã đóng. t = giờ mở, tc = giờ đóng = known_at của nến.
struct R411Bar
  {
   datetime          t;
   datetime          tc;
   double            o;
   double            h;
   double            l;
   double            c;
  };

// Pivot: side +1 đỉnh, -1 đáy; index là chỉ số nến trong chuỗi của khung.
struct R411Pivot
  {
   int               side;
   int               index;
   double            price;
  };

// Vùng hỗ trợ/kháng cự và trạng thái vòng đời hiện tại.
struct R411Zone
  {
   string            id;
   int               tf;
   int               family;
   int               role0;
   double            bottom;
   double            top;
   double            level;
   double            ul;
   double            ll;
   double            aux;
   bool              has_ul;
   bool              has_aux;
   bool              true_gap;
   int               origin;
   datetime          origin_time;
   int               known;
   datetime          known_at;
   double            atr;
   double            strength;
   int               version;
   int               members;
   int               role;
   int               epoch;
   int               state;
   int               touches;
   int               stamp;
  };

struct R411ZoneEvent
  {
   int               zone;
   datetime          time;
   int               event;
   int               epoch;
   int               role;
   int               state;
  };

// Setup 411. break1 = phá B, break2 = phá A, touch = hồi về B. Chỉ số nến khung, -1 nếu chưa có.
struct R411Setup
  {
   string            id;
   int               tf;
   int               dir;
   R411Pivot         a;
   R411Pivot         p1;
   R411Pivot         b;
   R411Pivot         p2;
   int               ready;
   datetime          ready_at;
   int               state;
   int               amb;
   bool              order_flag;
   int               break1;
   int               break2;
   int               touch;
   datetime          break1_m1;
   datetime          break2_m1;
   datetime          touch_m1;
   // Thông tin thêm để nghiên cứu, không đổi trạng thái (chờ chủ bot quyết luật vô hiệu cấu trúc):
   int               pre_touch;     // nến khung đầu tiên chạm B khi đã phá B nhưng chưa phá A (-1 nếu không)
   int               p2_exceeded;   // nến khung đầu tiên vượt đỉnh/đáy p2 trước khi phá A (-1 nếu không)
   datetime          fresh_at;      // lúc biết setup FRESH = max(ready_at, giờ đóng nến M1/khung phá A)
   datetime          amb_at;        // lúc phát hiện mơ hồ (giờ đóng nến khung)
  };

string R411TfName(int tf)
  {
   switch(tf)
     {
      case R411_TF_M1:  return "M1";
      case R411_TF_M15: return "M15";
      case R411_TF_M30: return "M30";
      case R411_TF_H1:  return "H1";
      case R411_TF_H4:  return "H4";
      case R411_TF_D1:  return "D1";
      case R411_TF_W1:  return "W1";
     }
   return "TF?";
  }

int R411TfSeconds(int tf)
  {
   switch(tf)
     {
      case R411_TF_M1:  return 60;
      case R411_TF_M15: return 900;
      case R411_TF_M30: return 1800;
      case R411_TF_H1:  return 3600;
      case R411_TF_H4:  return 14400;
      case R411_TF_D1:  return 86400;
      case R411_TF_W1:  return 604800;
     }
   return 0;
  }

string R411FamilyName(int f)
  {
   switch(f)
     {
      case R411_FAM_SWING_HIGH:   return "SWING_HIGH";
      case R411_FAM_SWING_LOW:    return "SWING_LOW";
      case R411_FAM_CLUSTER_HIGH: return "CLUSTER_HIGH";
      case R411_FAM_CLUSTER_LOW:  return "CLUSTER_LOW";
      case R411_FAM_CLASSIC_V:    return "CLASSIC_V";
      case R411_FAM_CLASSIC_A:    return "CLASSIC_A";
      case R411_FAM_GAP_BULL:     return "GAP_BULL";
      case R411_FAM_GAP_BEAR:     return "GAP_BEAR";
      case R411_FAM_DOJI_BULL:    return "DOJI_BULL";
      case R411_FAM_DOJI_BEAR:    return "DOJI_BEAR";
     }
   return "FAM?";
  }

string R411RoleName(int role) { return role > 0 ? "SUP" : "RES"; }

string R411ZoneStateName(int s)
  {
   switch(s)
     {
      case R411_ZS_FRESH:         return "FRESH";
      case R411_ZS_USED:          return "USED";
      case R411_ZS_INVALID:       return "INVALID";
      case R411_ZS_FLIPPED_FRESH: return "FLIPPED_FRESH";
     }
   return "ZS?";
  }

string R411ZoneEventName(int e)
  {
   switch(e)
     {
      case R411_ZE_TOUCH_FIRST: return "TOUCH_FIRST";
      case R411_ZE_INVALID:     return "INVALID";
      case R411_ZE_FLIP:        return "FLIP";
     }
   return "ZE?";
  }

string R411OrderName(int o)
  {
   switch(o)
     {
      case R411_ORD_SINGLE:     return "SINGLE";
      case R411_ORD_HIGH_FIRST: return "HIGH_FIRST";
      case R411_ORD_LOW_FIRST:  return "LOW_FIRST";
      case R411_ORD_UNRESOLVED: return "UNRESOLVED";
      case R411_ORD_NO_DATA:    return "NO_DATA";
     }
   return "ORD?";
  }

string R411SetupStateName(int s)
  {
   switch(s)
     {
      case R411_SS_SHAPE:             return "SHAPE";
      case R411_SS_BREAK1:            return "BREAK1";
      case R411_SS_FRESH:             return "FRESH";
      case R411_SS_USED:              return "USED";
      case R411_SS_USED_BEFORE_KNOWN: return "USED_BEFORE_KNOWN";
      case R411_SS_EXPIRED:           return "EXPIRED";
      case R411_SS_AMBIGUOUS:         return "AMBIGUOUS";
     }
   return "SS?";
  }

string R411AmbName(int a)
  {
   switch(a)
     {
      case R411_AMB_NONE:          return "";
      case R411_AMB_P2_BAR:        return "P2_BAR";
      case R411_AMB_NO_M1:         return "NO_M1";
      case R411_AMB_GAP_BOTH:      return "GAP_BOTH";
      case R411_AMB_TOUCH_SAME_M1: return "TOUCH_SAME_M1";
     }
   return "AMB?";
  }

// Giờ máy chủ dạng 'YYYY.MM.DD HH:MM:SS' (SPEC 36, 43.9).
string R411TimeStr(datetime t) { return TimeToString(t, TIME_DATE|TIME_SECONDS); }
string R411Px(double v)        { return DoubleToString(v, 3); }
string R411Num6(double v)      { return DoubleToString(v, 6); }

#endif
