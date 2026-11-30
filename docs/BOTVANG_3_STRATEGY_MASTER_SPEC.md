# BotVang — MASTER SPEC 3 CHIẾN LƯỢC

Status: **M1 ĐÃ KIỂM; M2 ĐÃ KHỚP PHẦN TÍNH; S1 H50 KHÓA; S2/S3 CHỈ QUAN SÁT**  
Ngày: 2026-10-04 (Asia/Ho_Chi_Minh)  
Cập nhật 05/10/2026: chủ dự án cho tiếp tục **mốc M1 — hợp đồng chung**
theo `BOTVANG_3_STRATEGY_M0_GAP_REPORT.md` mục 11. M1 ở đây là mốc công
việc, không phải đổi khung nến S1. Các mốc sau thực hiện riêng theo kế hoạch.
S1 khóa H50; S2/S3 chỉ quan sát, không gửi lệnh. Phần luật S2 và SPEC video
S3 không được tự lấy ngưỡng/mô hình cũ làm lời dạy của video.
Đã có `BOTVANG_3_STRATEGY_M2_S1_SHADOW_REPORT.md`; bộ mới chưa triển khai,
các ca API chưa đủ được ghi riêng. `S3_CANDLE_VIDEO_SPEC.md` hiện là bản
đối chiếu nguồn, không phải luật giao dịch của video. Yêu cầu hoàn thành toàn bộ
không làm thay đổi ràng buộc S1 giữ nguyên và S2/S3 không gửi lệnh.
Đã khóa **giả định nghiên cứu v1** trước kết quả theo yêu cầu làm toàn bộ:
`S2_WAVE3_RESEARCH_V1_SPEC.md`, `S3_CANDLE_RESEARCH_V1_SPEC.md` và các
khóa 60/61. Đây là lựa chọn nghiên cứu của tác giả, chưa được chứng minh;
không dùng chúng để thay S1 hoặc mở quyền giao dịch. Phần §8 cũ bên dưới
vẫn chỉ là lịch sử; bộ giả định mới không lấy R1–R4/411 làm danh sách S3.
Mục tiêu: xây một hệ thống MQL5 có 3 cách giao dịch độc lập, dùng chung lớp an toàn/rủi ro/thực thi/khôi phục nhưng không trộn logic tín hiệu.

> Quy tắc số 1: bản Wave3 demo đang chạy phải được giữ nguyên cho tới khi có quyết định nâng phiên bản riêng. Không sửa trực tiếp source/EX5 đang treo demo chỉ để triển khai SPEC này.

## 0. Tóm tắt mục tiêu của chủ dự án

Một EA/hệ thống cuối cùng phải hỗ trợ 3 chiến lược:

1. **S1 — WAVE3_FROZEN**: đúng bot hiện tại đang chạy demo ở local/MT5.
2. **S2 — WAVE3_NEXT_ADAPTIVE**: hướng nâng cấp mới — sóng 3 + cấu trúc giá + SNR + nhận biết trạng thái thị trường + quản trị rủi ro thích nghi.
3. **S3 — CANDLE_REACTION_VIDEO**: giao dịch theo mô hình nến/phản ứng giá, được tách thành chiến lược riêng và phải kiểm chứng độc lập.

Ba chiến lược KHÔNG được coi là ba biến thể của cùng một tín hiệu. Mỗi chiến lược có `strategy_id`, phiên bản, setup id, lý do vào/bỏ và thống kê riêng.

## 1. Nguồn luật và thứ tự ưu tiên

Khi có mâu thuẫn, dùng thứ tự sau:

1. `docs/BOTVANG_3_STRATEGY_MASTER_SPEC.md` — kiến trúc 3 chiến lược và luật tích hợp.
2. Với S1: `docs/WAVE3_MASTER_SPEC.md` — nguồn luật đóng băng của Setup 1.
3. `docs/CODEX_HANDOFF.md` — trạng thái vận hành/bản đang chạy.
4. `docs/RESEARCH_LESSONS.md` — lỗi nhìn trước tương lai và bài học bắt buộc.
5. Báo cáo nghiên cứu có definition lock/hash tương ứng.
6. Ba PDF gốc — nguồn phương pháp, KHÔNG tự biến ví dụ thành ngưỡng số.
7. Code cũ/backup — chỉ tham khảo triển khai; không được tự trở thành luật.

Nguồn PDF:
- `Secret Of 411-1`: Breakout → Pullback → Entry, Fresh/Non-Fresh, ISL/HSL, 5 Engulfing, đa khung, roadblock.
- `Secret Of 411-2`: Trendline, hooking, hợp lưu SNR + trendline, 6 dạng trendline.
- `Rare SnR`: Classic/GAP/Doji SNR, Fresh, SBR/RBS, Flipzone, HTF momentum → LTF GAP, hidden/internal GAP.

## 2. Audit source hiện tại — chốt trước khi thiết kế

### 2.1 S1 đang chạy

Bản hiện hành theo handoff:
- `WAVE3-SETUP1-DEMO-4-H50`, EA 1.03, bắt đầu 00:17:58 ngày 05/10/2026.
- XAUUSDm/M5.
- DEMO_AUTO trên tài khoản demo.
- Rủi ro yêu cầu 0,25%.
- Một basket tại một thời điểm.
- Tối đa 5 basket mới/ngày UTC.
- Chia chính xác 50%/50%; tổng tối thiểu 0,02, làm tròn xuống số chẵn bước
  lot của sàn. Không nâng tổng lot để ép chia.
- DCA OFF.

Các file chính:
- `mql5/Experts/BotVang/Wave3DemoExecutor.mq5`
- `mql5/Include/BotVang/Wave3/*`
- `mql5/Include/BotVang/Wave3Demo/*`

### 2.2 Bản đối chứng và phiên thu hiện hành

DEMO-3 / H70 đã triển khai ở vòng 56 và được thay bằng H50 theo yêu cầu
người dùng ở vòng 57. H70 giữ để so lịch sử, không còn là bản chuẩn demo.
H50 đã qua 167 ca MQL5, 34 ca khôi phục và kiểm trực tiếp máy chủ demo.
Nguồn/cấu hình: `docs/research/57-wave3-h50-build.json` và
`lab/wave3_demo_auto_v4_h50.json`. Không đổi source/EX5 S1 trong mốc M1.

### 2.3 Điểm mạnh source hiện tại có thể tái sử dụng

- `Wave3/`: tách Pivot / Structure / Filters / Tags / Management khá rõ.
- `Wave3Demo/Risk.mqh`: tính lot theo ngân sách rủi ro, làm tròn xuống, giữ H50 chính xác.
- `Wave3Demo/Reconcile.mqh`: đối chiếu trạng thái local ↔ broker, chặn vị thế lạ/nhiều vị thế/lệch dừng/lệch khối lượng.
- Cơ chế BUY dùng Ask, SELL dùng Bid; thoát theo phía giá đúng.
- Có log mô phỏng và log thực thi để so lệch.

### 2.4 Phần chưa có trong source active

- Chưa có `StrategyRouter` chung cho 3 chiến lược.
- Chưa có `MarketRegimeEngine` production cho S2.
- Chưa có S3 production riêng.
- Các detector nến/phản ứng hiện chủ yếu nằm trong code cũ/backup và lab nghiên cứu.
- `R411*.mqh` đang có detector causal hữu ích, nhưng route giao dịch R411 cũ **không có lợi thế đã chứng minh** sau audit; chỉ được tái dùng detector/ý tưởng khi phù hợp.

### 2.5 Lỗi phải xử lý trước khi nâng cấp execution chung

Lỗi biến vị thế chưa khởi tạo trong `Wave3DemoLiveProbe.mq5` đã sửa ở vòng
56. Chỉ chấp nhận ảnh chụp vị thế khi kết nối và `snapshot_ok=1`.
Các lỗi còn lại trong M0 được giữ để kiểm ở mốc phù hợp; không sửa S1
trong mốc M1 dưới danh nghĩa xây hệ nhiều chiến lược.

## 3. Kiến trúc mục tiêu

```text
                    MARKET DATA
                         │
                CLOSED / KNOWN DATA
                         │
        ┌────────────────┼────────────────┐
        │                │                │
        ▼                ▼                ▼
   S1 WAVE3          S2 WAVE3 NEXT    S3 CANDLE
   FROZEN            ADAPTIVE         REACTION
        │                │                │
        └──────────┬─────┴─────┬──────────┘
                   ▼           ▼
              SIGNAL INTENTS  SHADOW LOG
                   │
                   ▼
              INTENT ARBITER
                   │
                   ▼
               RISK ENGINE
                   │
                   ▼
            EXECUTION ENGINE
                   │
                   ▼
           POSITION MANAGER
                   │
                   ▼
        BROKER RECONCILE / RECOVERY
                   │
                   ▼
             JOURNAL / REPORT
```

Nguyên tắc:
- Strategy chỉ được phát **ý định giao dịch**; không tự gọi gửi lệnh.
- Lớp rủi ro có quyền `ALLOW`, `REDUCE`, `BLOCK`.
- Lớp thực thi là nơi duy nhất được giao tiếp broker.
- Broker là nguồn sự thật cuối cùng về vị thế/lệnh đang tồn tại.
- Một chiến lược ở chế độ `SHADOW` tuyệt đối không có đường gửi lệnh.

## 4. Chế độ vận hành

Enum dự kiến:

```text
MODE_S1_ONLY
MODE_S2_ONLY
MODE_S3_ONLY
MODE_SHADOW_COMPARE
MODE_AUTO_ROUTER
```

Ý nghĩa:
- `S1_ONLY`: chỉ S1 được phép tạo lệnh; S2/S3 có thể log nếu bật shadow.
- `S2_ONLY`: chỉ S2.
- `S3_ONLY`: chỉ S3.
- `SHADOW_COMPARE`: một chiến lược được phép giao dịch; các chiến lược còn lại chỉ mô phỏng/log.
- `AUTO_ROUTER`: cả 3 được phép đề xuất, bộ phân xử chọn lệnh. **Mặc định OFF cho tới khi từng chiến lược được chứng minh riêng.**

Không dùng `AUTO_ROUTER` để mở ba lệnh cùng lúc chỉ vì ba chiến lược cùng báo MUA/BÁN.

## 5. Hợp đồng dữ liệu chung

Mỗi chiến lược trả về `StrategyIntent` tối thiểu:

```text
strategy_id
strategy_version
setup_id
symbol
side                 // BUY / SELL
timeframe
signal_time
known_at
decision_time
entry_mode            // MARKET / LIMIT / OBSERVE
entry_reference
invalidation_price
proposed_sl
risk_distance
expires_at
confidence            // chỉ là thông tin, không tự quyết định lot
reason_codes[]
source_features[]
```

Mỗi intent phải có `known_at <= decision_time`.
Nếu không chứng minh được điều đó → `BLOCK_LOOKAHEAD`.

Mỗi basket phải lưu:

```text
basket_id
strategy_id
setup_id
position_id
entry_fill
initial_sl
current_sl
initial_volume
current_volume
risk_money
risk_R
partial_state
runner_state
deadline
broker_sync_state
exit_reason
realized_money
realized_R
MFE_R
MAE_R
```

## 6. S1 — WAVE3_FROZEN

S1 là baseline đang chạy. Không “nâng cấp nhẹ” S1 trong lúc dùng nó làm đối chứng.

### 6.1 Tín hiệu đóng băng

- Symbol: XAUUSDm.
- Signal: M5.
- Pivot n=3; chỉ biết pivot khi đủ 3 nến bên phải đã đóng.
- BUY: Family B = Higher Low + Higher High liên quan.
- SELL: Lower High + Lower Low liên quan.
- Điểm vào: M1 tradable đầu tiên tại/sau `known_time`.
- Dừng: ngoài pivot cùng phía trước đó + 0,10 ATR14 M5.
- Một basket toàn cục.
- Timeout 24 giờ từ thời điểm khớp thực.

### 6.2 Bộ lọc M4 đóng băng

BUY:
- RSI14 >= 65.
- close > EMA20 > EMA50.
- Bollinger %B >= 0,80.
- BB width / ATR14 >= 4,50.

SELL đối xứng:
- RSI gốc <= 35.
- close < EMA20 < EMA50.
- %B gốc <= 0,20.
- cùng điều kiện width/ATR.

Không đổi các ngưỡng này trong S1 để “cứu” vài lệnh demo.

### 6.3 Quản lý S1

- 50% chốt tại +2R.
- 50% giữ theo pivot M5 causal hình thành sau điểm vào và được xác nhận sau +2R.
- Tổng lot >=0,02 sau làm tròn xuống số chẵn bước lot; mỗi nửa hợp lệ với sàn.
- 0,03→0,02; 0,05→0,04. Không nâng lot. Rủi ro S1 vẫn 0,25%.
- Runner chỉ siết dừng theo hướng có lợi.
- Không TP 5R/8R/10R cố định.
- DCA OFF.

### 6.4 Tiêu chí bảo toàn S1 khi tích hợp

Trước khi cho S1 chạy qua router mới:
- cùng dữ liệu phải cho cùng signal id/timestamp/side/entry/sl;
- cùng tick phải cho cùng partial/runner/timeout;
- không được thay số lệnh vì S2/S3 tồn tại;
- khi S2/S3 tắt, output S1 phải tương đương baseline;
- mọi lệch phải được giải thích trước khi thay bản demo.

## 7. S2 — WAVE3_NEXT_ADAPTIVE

S2 không phải R411 cũ. S2 giữ ý tưởng sóng 3/cấu trúc của Wave3, nhưng thêm lớp nhận biết trạng thái thị trường và lớp rủi ro thích nghi.

Mục tiêu đầu tiên của S2: **lọc bớt lệnh xấu của Wave3 mà không phá lợi thế đang có**. Chưa tự thêm chiến lược sideway trong giai đoạn 1.

### 7.1 Market Regime Engine

Output tối thiểu:

```text
regime_state
regime_direction
regime_confidence
volatility_state
transition_age
reason_mask
known_at
```

`regime_state`:

```text
TREND_UP
TREND_DOWN
RANGE
TRANSITION
EXTREME_VOL
UNKNOWN
```

Quyền giao dịch giai đoạn đầu:
- `TREND_UP` → cho phép nghiên cứu BUY Wave3; SELL bị chặn.
- `TREND_DOWN` → cho phép nghiên cứu SELL Wave3; BUY bị chặn.
- `RANGE` → chưa trade; chỉ log.
- `TRANSITION` → không mở lệnh mới.
- `EXTREME_VOL` → không mở lệnh mới hoặc giảm rủi ro chỉ sau khi có bằng chứng.
- `UNKNOWN` → không trade.

### 7.2 Dữ liệu quyết định trạng thái

Thứ tự ưu tiên:

1. **Cấu trúc giá**: HH/HL/LH/LL, protected high/low, break/retest.
2. **SNR/roadblock**: support/resistance, Fresh/Used/Flip, vùng HTF phía trước.
3. **Sức mạnh xu hướng**: EMA slope/alignment, ADX hoặc feature tương đương.
4. **Biến động tương đối**: ATR percentile, Bollinger width percentile.
5. **RSI/Bollinger vị trí**: chỉ hỗ trợ, không có quyền tự phát BUY/SELL.
6. Hurst/persistence: nghiên cứu phụ, mặc định không gate production.

Không dùng một indicator duy nhất để gắn nhãn trend/range.

### 7.3 Cấu trúc giá chính

BUY trend candidate cần tối thiểu:
- có HL đã xác nhận;
- có HH/break lên phía trên đã xác nhận;
- protected low chưa bị phá bằng điều kiện đã khóa;
- không dùng pivot chưa đủ nến phải;
- mọi HTF dùng nến đã đóng.

SELL đối xứng: LH + LL, protected high chưa bị phá.

Khi trend cũ mất protected level:

```text
TREND_UP -> TRANSITION
TREND_DOWN -> TRANSITION
```

Không đảo chiều ngay trong một tick/nến chỉ vì vừa phá một mốc.
Sau transition phải có cấu trúc phía mới xác nhận rồi mới đổi sang trend ngược.

### 7.4 Hysteresis — chống nhảy trạng thái liên tục

Regime có hai lớp:

```text
candidate_state -> confirmed_state
```

Một candidate chỉ thành confirmed khi đạt điều kiện xác nhận đã khóa trước, ví dụ:
- tồn tại đủ `N` nến đã đóng; hoặc
- confidence vượt ngưỡng mạnh trong số nến tối thiểu.

`N` và ngưỡng confidence là **tham số nghiên cứu phải khóa trước khi mở kết quả**, không được chọn lại sau từng lệnh thua.
Candidate ban đầu để nghiên cứu: 2–3 nến của khung regime, nhưng chưa phải production rule.

### 7.5 Volatility state

Không dùng ATR tuyệt đối cố định.
Tính ATR hiện tại so với phân phối ATR quá khứ chỉ gồm dữ liệu đã đóng:

```text
LOW
NORMAL
HIGH
EXTREME
```

Nên dùng percentile rolling. Cửa sổ/ranh giới phải được khóa trong nghiên cứu.
Mục đích:
- biết khi nào khoảng dừng/biến động đang khác thường;
- tránh dùng cùng một ngưỡng giá cho nhiều thời kỳ giá vàng khác nhau;
- hỗ trợ giảm/tắt risk, không tự phát tín hiệu.

### 7.6 SNR trong S2

Được phép tái dùng detector causal đã có nếu test còn đạt:
- Classical SNR.
- GAP SNR.
- Doji SNR.
- Fresh/Used.
- SBR/RBS Flip.
- HTF → LTF parent/child.

Nhưng KHÔNG được lấy route lợi nhuận R411 cũ làm luật S2 vì causal audit đã cho kết quả âm.
SNR ở S2 dùng để:
- xác định vị trí entry có hợp lý không;
- tìm cản phía trước;
- phát hiện flip/transition;
- hỗ trợ dừng cấu trúc.

### 7.7 Logic tín hiệu S2 giai đoạn 1

```text
Wave3 candidate hiện tại
        ↓
Regime đã xác nhận?
        ↓
Đúng chiều trend?
        ↓
Cấu trúc còn sống?
        ↓
Không đâm thẳng vào cản mạnh gần?
        ↓
Risk Engine cho phép?
        ↓
S2 INTENT
```

S2 không được tự thêm BUY/Sell ở `RANGE` trong milestone đầu.

### 7.8 DCA S2

Mặc định đầu tiên: OFF.

Chỉ mở nhánh nghiên cứu DCA khi:
- basket hiện tại còn luận điểm ban đầu;
- xuất hiện setup mới độc lập cùng chiều;
- giá mới tốt hơn giá đầu;
- regime vẫn cùng chiều;
- protected level chưa hỏng;
- tổng rủi ro basket sau add không vượt ngân sách đã khóa;
- tối đa 1 add nông ở bản đầu nghiên cứu.

Cấm:
- add chỉ vì lệnh âm;
- nhân lot kiểu martingale;
- add sau khi cấu trúc đã invalid;
- nới dừng để “cứu” basket.

### 7.9 Quản lý lệnh S2

Đối chứng hiện tại là H50 của S1, theo quyết định 05/10/2026:
- 50% ở +2R.
- 50% giữ theo cấu trúc.

S2 v1 dùng mốc chốt theo cấu trúc trong khóa 60, không tự thay giá mục
tiêu bằng 2R. H70 chỉ giữ làm đối chứng lịch sử, không trộn với H50.

Các ý tưởng như giữ runner nhiều hơn khi trend mạnh, chốt sớm hơn khi transition chỉ được log/mô phỏng trước. Không được thay quản lý thật trước khi chứng minh tốt hơn baseline ngoài mẫu.

## 8. S3 — CANDLE_REACTION_VIDEO

**Chưa chốt để triển khai.** Theo M0 và yêu cầu tiếp tục M1, phần mô tả dưới
đây chỉ là bản nháp cũ. Trước mốc M4 phải có `S3_CANDLE_VIDEO_SPEC.md` được
duyệt; không dùng danh sách mẫu cũ làm luật S3 hoặc tự thêm luật từ S1/S2.

S3 là chiến lược mô hình nến độc lập. Không được gắn vài mẫu nến vào S1 rồi gọi đó là S3.

### 8.1 Nền source đã có

Repo cũ đã có lab nghiên cứu phản ứng nến:
- `backup/mql5/Experts/BotVang/PhanUngLab.mq5`
- `backup/mql5/Include/BotVang/SmcZones.mqh`
- `backup/mql5/Experts/BotVang/BotFvgNhanChim.mq5`
- `backup/mql5/Experts/BotVang/BotScalpPhanUng.mq5`

Đây là tài sản nghiên cứu có thể tái dùng, nhưng KHÔNG phải source production hiện hành.
Mọi luật lấy từ backup phải qua audit causal và kiểm lại kết quả trước khi bật.

### 8.2 Bốn nhóm phản ứng đã có detector

**R1 — rút râu / pin reaction**
- nến chạm vùng;
- râu phía phản ứng >= 2 × thân;
- nến đóng quay ra khỏi vùng.

Hàm legacy: `IsR1()`.
Mẫu pin không cần vùng legacy: `PinShape()` với râu >= 2 × thân và màu/đóng theo chiều phản ứng.
Ngưỡng 2× là luật nghiên cứu cũ, không mặc định coi là chân lý của video; phải tái kiểm.

**R2 — nhấn chìm / engulfing**
Legacy `EngulfShape()`:
- BUY: nến trước giảm, nến hiện tại tăng;
- thân nến hiện tại bao thân nến trước;
- ít nhất một cạnh bao vượt thật;
- thân nến hiện tại lớn hơn thân nến trước.
SELL đối xứng.

Ở vùng, `IsR2()` còn yêu cầu nến mới không đóng xuyên mép xa của vùng.

**R3 — đóng quay ra / reclaim**
- nến chạm vùng;
- support: đóng trên mép trên của vùng;
- resistance: đóng dưới mép dưới của vùng.

**R4 — thay đổi cấu trúc M1 sau chạm vùng**
- dùng khi entry frame M5;
- sau nến M1 chạm vùng, chờ CHoCH M1 trong cửa sổ nghiên cứu;
- đóng qua mép xa vùng thì hủy;
- chỉ dùng dữ liệu M1 đã đóng.

R4 là pattern cấu trúc xác nhận, không phải một cây nến đơn lẻ, nhưng vẫn nằm trong S3 vì nó là cách xác nhận phản ứng sau mô hình nến/vùng.

### 8.3 Năm loại Engulfing từ tài liệu 411

S3 detector phải có khả năng gắn tag, chưa cần trade tất cả ngay:

```text
ENGULF_PERFECT
ENGULF_QM
ENGULF_DOMINANT
ENGULF_HIDDEN_STRUCTURE
ENGULF_GAP
```

Theo Secret Of 411-1 trang 8–9, ISL/HSL là phần quan trọng của cách phân loại. Vì hình học nguồn chưa đủ định lượng cho mọi trường hợp, milestone đầu:
- detect/tag candidate;
- lưu ISL/HSL reference;
- vẽ/log;
- chưa cho 5 tag này tự động trở thành cổng production nếu chưa có fixture + kiểm tay + thống kê.

### 8.4 Vị trí của mô hình nến

S3 phải đo tách ít nhất bốn nhóm để biết lợi thế đến từ đâu:

```text
A. pattern tại vùng
B. pattern ngoài vùng
C. chạm vùng nhưng không cần pattern
D. thời điểm đối chứng cùng điều kiện biến động/giờ
```

Nhóm vùng nghiên cứu có thể gồm:
- FVG.
- OB.
- SNR.
- MSNR.
- EMA dynamic zone.
- Rare SNR: Classic/GAP/Doji/Flip nếu detector được tái kiểm.

Không được kết luận “engulf tốt” nếu pattern ngoài vùng cũng cho kết quả tương tự.
Không được kết luận “vùng tốt” nếu chạm vùng không cần pattern đã đủ như nhau.

### 8.5 Cách vào S3

Milestone đầu chỉ dùng **confirmed close**:
- pattern phải hoàn tất và nến xác nhận đã đóng;
- entry tại tick tradable đầu tiên sau `known_at`;
- không vào giữa nến dựa trên hình dạng chưa hoàn tất.

`EARLY_WICK`/vào khi râu đang rút là nhánh nghiên cứu riêng, mặc định OFF.
Nếu sau này bật intrabar:
- phải dùng tick thật;
- log thời điểm biết;
- không được dùng OHLC cuối nến để giả rằng giữa nến ta đã biết hình dạng cuối.

### 8.6 Dừng lỗ S3

Phải so ít nhất hai kiểu độc lập:

```text
SL_REACTION:
  ngoài cực trị nến phản ứng / cụm engulf + buffer biến động

SL_STRUCTURE:
  ngoài swing/zone invalidation gần nhất + buffer
```

Không nới dừng sau entry.
Không chọn kiểu dừng chỉ vì toàn lịch sử cho số đẹp nhất; phải khóa trước holdout.

### 8.7 Chốt lời S3

Giai đoạn nghiên cứu đo chuẩn để so:
- 1R.
- 1,5R.
- 2R.
- H70: 70% tại mốc đã khóa + 30% runner.

Đây là benchmark nghiên cứu, không phải tuyên bố TP tối ưu.
Nếu S3 dùng cản đối diện làm TP thì phải log khoảng cách cản theo R và kiểm riêng.

### 8.8 Bộ lọc hướng cho S3

Phải đo riêng:

```text
PATTERN_ONLY
PATTERN + HTF_STRUCTURE
PATTERN + REGIME_S2
```

Không mặc định ép S3 theo EMA/RSI vì như vậy sẽ không biết mô hình nến có giá trị riêng hay không.

### 8.9 Chống trùng tín hiệu S3

- cùng pattern id + cùng zone + cùng nến → chỉ một intent;
- BUY và SELL cùng lúc ở cùng logic → `CONFLICT_PATTERN`, bỏ cả hai ở bản đầu;
- vùng đã dùng phải tuân thủ lifecycle của detector, không phát lệnh lặp vô hạn ở mỗi tick.

### 8.10 Điều kiện để S3 được phép lên demo execution

Phải có bằng chứng rằng ít nhất một family pattern:
- có kết quả dương ngoài phần dữ liệu dùng để chọn;
- không thua nhóm pattern ngoài vùng và nhóm chạm vùng một cách vô nghĩa;
- giữ được dấu/kỳ vọng hợp lý khi tính spread/trượt/độ trễ;
- BUY/SELL được báo riêng;
- không phụ thuộc một tháng/ngày đặc biệt;
- không có lookahead.

Nếu không đạt, S3 vẫn giữ ở observe/shadow, không ép thành chiến lược production.

## 9. Intent Arbiter — xử lý khi nhiều chiến lược cùng báo

Mục tiêu: ngăn việc “3 chiến lược = 3 lần rủi ro”.

### 9.1 Luật mặc định an toàn

Toàn hệ thống ban đầu vẫn giữ:
- tối đa 1 basket XAU đang hoạt động;
- không hedge BUY/SELL giữa các strategy trên cùng symbol;
- không cộng lot chỉ vì nhiều strategy đồng thuận.

### 9.2 Hai intent cùng chiều

Nếu S1/S2/S3 cùng chiều và thời gian/entry đủ gần để xem là cùng một cơ hội:
- ghi `CONFLUENCE` để nghiên cứu;
- chỉ một intent được quyền execution;
- tổng risk không tăng;
- strategy được chọn phải theo policy đã khóa trước, không chọn strategy có backtest đẹp hơn sau khi đã nhìn outcome.

Giai đoạn shadow: S1 vẫn là executor; S2/S3 chỉ gắn nhãn đồng thuận.

### 9.3 Hai intent ngược chiều

Bản đầu:

```text
BUY intent + SELL intent cùng lúc
=> BLOCK_NEW_ENTRY: STRATEGY_CONFLICT
```

Không dùng confidence để tự chọn phe cho tới khi conflict policy có dữ liệu riêng.

### 9.4 Intent khi đã có basket

- basket S1 đang mở → S2/S3 không được mở thêm; chỉ log `BLOCK_ACTIVE_BASKET`.
- basket S2/S3 tương tự.
- intent mới cùng chiều có thể được ghi là `ADD_CANDIDATE`, nhưng chỉ module DCA được quyền xét add nếu chiến lược đó cho phép.
- intent ngược chiều không tự đảo vị thế; log để nghiên cứu khả năng exit sớm sau này.

## 10. Shared Risk Engine

Strategy không quyết lot.

Input:
- balance/equity;
- proposed entry/SL;
- symbol tick size/value;
- spread;
- volume min/max/step/limit;
- exposure đang mở;
- daily/global state;
- strategy id;
- regime/volatility nếu policy có dùng.

Output:

```text
ALLOW(volume)
REDUCE(volume, reason)
BLOCK(reason)
```

### 10.1 Luật bắt buộc

- Không vượt ngân sách rủi ro sau làm tròn lot.
- Làm tròn lot xuống, không làm tròn lên để đủ lệnh.
- Nếu policy dùng H70, volume phải chia chính xác 70/30 theo step broker.
- Không đủ volume tối thiểu → bỏ lệnh.
- Không thu hẹp SL để ép volume.
- Không tăng RiskPercent để ép có lệnh.
- Tính cả lỗi conversion/tick value theo hướng bảo thủ như `Wave3Demo/Risk.mqh` hiện tại.

### 10.2 Circuit breaker

Trạng thái dùng chung:

```text
NORMAL
REDUCED
HALTED
RECOVERY_ONLY
```

`HALTED`/`RECOVERY_ONLY` phải chặn entry mới nhưng vẫn quản lý vị thế đang có.

Các nguyên nhân kỹ thuật có thể HALT ngay:
- broker/local state lệch chưa giải quyết;
- nhiều vị thế/lệnh không thuộc ownership dự kiến;
- tài khoản không phải demo trong bản demo;
- history chưa đồng bộ khi cần xác nhận ownership;
- lỗi dữ liệu causal/quote order;
- protection vị thế bị mất mà chưa khôi phục được.

Các ngưỡng lỗ ngày/tuần, chuỗi thua hay biến động cao không được tự bịa. Nếu bổ sung phải có policy riêng được chủ dự án chốt.

## 11. Execution Engine

Chỉ một module được phép gọi trade API.

Luật giá:
- BUY market vào Ask.
- SELL market vào Bid.
- BUY thoát/dừng theo Bid.
- SELL thoát/dừng theo Ask.
- spread lấy tại thời điểm thật sự quyết định/gửi, không dùng tương lai của bar.

Mỗi request phải có:

```text
strategy_id
basket_id
setup_id
action_token
magic/comment ownership
requested_price
requested_volume
requested_sl
created_ms
```

Sau request:
- không giả định thành công chỉ vì hàm gửi trả về;
- đợi transaction/history/broker snapshot xác nhận;
- timeout/network error phải vào trạng thái `PENDING_RECONCILE`, không gửi lại mù.

## 12. Position Manager

Mỗi basket chỉ có một owner strategy.

Manager chung chịu trách nhiệm:
- bảo vệ dừng lỗ;
- partial close;
- runner;
- timeout;
- trailing đã được strategy/policy cho phép;
- không mở tín hiệu mới.

Strategy có thể đề xuất `ManagementPlan`, nhưng manager phải kiểm:
- stop chỉ siết, không nới;
- volume còn lại đúng broker;
- partial không vượt phần còn lại;
- deadline dựa thời gian khớp thực;
- broker min/freeze/stops level.

## 13. Recovery / Reconcile

Broker là nguồn sự thật về lệnh/vị thế.

Khi restart/reconnect:

```text
load local state
      +
read broker positions/orders/history
      ↓
match ownership + identity
      ↓
REC_OK / WAIT / BLOCK / PROTECTION
```

Bắt buộc giữ các lớp chặn đã có trong `Wave3Demo/Reconcile.mqh`:
- broker có vị thế nhưng local không biết;
- local nghĩ còn vị thế nhưng broker đã đóng bất thường;
- khác position id/order id;
- khác volume/entry/fill time;
- SL broker khác SL đã lưu;
- có TP broker bất ngờ;
- pending order không giải thích được;
- foreign/multiple positions.

Nếu không reconcile được:
- không mở lệnh mới;
- không đoán strategy/setup từ giá hiện tại;
- chuyển `RECOVERY_ONLY/HALTED`;
- ghi lý do rõ.

## 14. Ownership / Magic

Không dùng một magic mơ hồ cho mọi strategy nếu làm mất khả năng truy vết.

Yêu cầu:
- magic namespace chung của BotVang;
- strategy id nằm trong state/comment/token;
- `basket_id` duy nhất;
- restart phải xác định chắc vị thế thuộc strategy nào.

Không thay magic của bản S1 đang chạy giữa phiên.

## 15. Journal chung

Mỗi run/phiên có version và hash cấu hình.

`signals.csv` tối thiểu:

```text
event_id;strategy_id;strategy_version;setup_id;symbol;side;
signal_time;known_at;decision_time;selected;reject_reason;
regime;regime_confidence;pattern;zone_id;zone_type;zone_state;
entry_ref;sl_ref;risk_distance;spread
```

`execution.csv`:

```text
basket_id;strategy_id;action;request_ms;confirm_ms;side;
requested_price;fill_price;requested_volume;fill_volume;
sl;retcode;slippage;broker_order;broker_deal;status
```

`positions.csv`:

```text
basket_id;strategy_id;entry;initial_sl;current_sl;initial_volume;
current_volume;risk_money;partial_done;runner_state;deadline;
MFE_R;MAE_R;exit_reason;realized_money;realized_R
```

`health.json`/state phải lưu:
- build/version/hash;
- mode;
- strategy enable/shadow flags;
- last processed timestamp từng TF;
- active basket;
- pending broker intent;
- last successful reconciliation;
- circuit breaker state.

Không ghi password/token/login đầy đủ vào log.

## 16. Luật chống nhìn trước tương lai — áp dụng cho cả 3 chiến lược

Đây là blocker tuyệt đối.

- Mọi dữ liệu dùng tại T phải có `known_at <= T`.
- Pivot chỉ dùng sau khi đủ nến bên phải.
- Nến HTF đang chạy không được dùng OHLC cuối cùng như nến đã đóng.
- ATR/RSI/EMA/Bollinger dùng nến đã đóng nếu quyết định được định nghĩa theo close.
- Pattern nến confirmed chỉ tồn tại sau khi nến xác nhận đóng.
- Pattern intrabar chỉ dùng phần tick đã thật sự xuất hiện tới T.
- Không lấy spread max/min của cả phút để quyết định ở đầu phút.
- Nếu cùng bar có dừng/chốt mà không biết thứ tự → dùng tick; thiếu tick → `AMBIGUOUS/MISSING_TICK`.
- Không xem full history để chọn trendline/pivot rồi quay ngược lại quá khứ.
- Không dùng outcome hiện tại trong risk window của chính lệnh đó.

Prefix test bắt buộc:

```text
run(data <= T) == state_at_T_of(run(full_data))
```

Phải so cả signal, regime, zone state, pattern, risk state và basket state; không chỉ so giá cuối.

## 17. Bộ kiểm tự động bắt buộc

### 17.1 Core chung

1. BUY/SELL soi gương phải đối xứng khi logic được thiết kế đối xứng.
2. Quote đi lùi thời gian → lỗi, không tiếp tục im lặng.
3. Duplicate event/setup → không gửi lại.
4. Một basket toàn cục đúng luật.
5. Exact risk/volume rounding.
6. S1 H50 50/50 chính xác; H70 chỉ dùng cho đối chứng lịch sử.
7. Stop/freeze level broker.
8. Trade account guard: thật/cuộc thi/không rõ phải bị chặn ở bản demo.
9. Disconnect/reconnect.
10. Restart ở trước entry confirm, đang mở, sau partial, runner, đang đóng.
11. Broker/local mismatch từng nhóm.
12. Missing tick không fallback đẹp.
13. Delay 100/250/500 ms.
14. Slippage stress.
15. Partial fill/reject/retry.

### 17.2 S1

- parity với frozen Python/MQL reference;
- 378/378 đoạn kiểm hiện hành không được tự nhiên lệch sau refactor;
- 10/10 kết quả và 39/39 event đoạn kiểm phải được dùng như regression fixture, không phải bằng chứng lợi nhuận.

### 17.3 S2

- state machine regime deterministic;
- transition không đảo trực tiếp UP→DOWN nếu luật yêu cầu transition;
- hysteresis không repaint;
- ATR percentile chỉ dùng cửa sổ quá khứ;
- S1 signal khi regime gate OFF phải giữ nguyên;
- bật regime chỉ được thay decision đúng reason code đã định nghĩa;
- DCA OFF không thay baseline;
- DCA ON tối đa một add và không vượt risk basket.

### 17.4 S3

Fixture riêng cho:
- pin/rút râu BUY/SELL;
- engulf BUY/SELL;
- close-back/reclaim;
- M1 CHoCH sau touch;
- pattern ngoài zone;
- zone touch không pattern;
- conflict BUY+SELL;
- pattern chưa đóng → chưa được tồn tại;
- gap/mất tick trong pattern intrabar → không đoán;
- 5 engulf 411 tag/ISL/HSL khi detector được triển khai.

## 18. Kế hoạch kiểm chứng chiến lược

Không đi thẳng từ code → demo trade.

### Phase A — Definition lock

Trước mỗi nghiên cứu:
- ghi rule chính xác;
- ghi data range;
- ghi threshold;
- ghi hash source/config;
- không thay rule sau khi mở outcome của phần holdout.

### Phase B — Historical causal

Tối thiểu báo:
- số lệnh;
- tổng R;
- R/lệnh;
- giảm lớn nhất;
- BUY riêng;
- SELL riêng;
- theo năm/tháng;
- MFE/MAE;
- spread/slippage;
- missing/ambiguous.

Không chấp nhận chỉ báo winrate.

### Phase C — A/B và ablation

S2:

```text
S1 baseline
S1 + structure regime
S1 + structure regime + SNR
S1 + structure regime + SNR + volatility
```

Chỉ giữ thành phần nào cải thiện ổn định ngoài mẫu.

S3:

```text
pattern tại vùng
pattern ngoài vùng
chạm vùng không pattern
đối chứng thời điểm
đảo chiều tín hiệu
```

Mục tiêu là biết chính xác edge đến từ pattern, vùng hay thời điểm.

### Phase D — Walk-forward / unseen

- chia phần khám phá và phần chưa mở kết quả;
- chạy walk-forward nhiều cửa sổ;
- kiểm độ ổn định khi tham số xê dịch nhẹ;
- không chọn một “điểm thần” hẹp.

### Phase E — Tick & stress

- tick thật khi có;
- Bid/Ask đúng phía;
- delay 100/250/500 ms;
- thêm slippage;
- spread cao;
- thiếu tick;
- restart/disconnect.

### Phase F — Forward shadow

Khuyến nghị thứ tự an toàn:

```text
S1 = executor hiện tại
S2 = SHADOW
S3 = SHADOW
```

Như vậy bot demo hiện tại tiếp tục thu mẫu, trong khi hai chiến lược mới ghi tín hiệu thật cùng thời gian mà không ảnh hưởng tài khoản.

Mốc theo dõi:
- 25 tín hiệu: kiểm kỹ thuật/log.
- 50: kiểm ổn định khớp/parity.
- 100: mới bắt đầu đánh giá chất lượng; không coi 100 là bằng chứng cuối cùng.

### Phase G — Demo execution riêng

Sau shadow đạt:
- chạy S2_ONLY hoặc S3_ONLY riêng;
- không bật AUTO ngay;
- mỗi bản có version/hash/recovery proof riêng.

### Phase H — AUTO_ROUTER

Chỉ xem xét sau khi S1/S2/S3 đã có bằng chứng riêng đủ tốt và conflict/confluence policy đã được đo.

## 19. Tiêu chí đánh giá chiến lược

Không tối ưu theo một con số duy nhất.

Bắt buộc xem:
- expectancy R/lệnh;
- max drawdown;
- longest losing streak;
- tail loss / lệnh xấu nhất;
- sample size;
- ổn định theo năm/tháng;
- BUY/SELL;
- chi phí thực thi;
- số lệnh bị bỏ vì không đủ lot/tỷ lệ chia (S1 hiện dùng H50);
- độ nhạy threshold;
- hiệu quả trên holdout/forward.

Winrate cao nhưng tail loss lớn không được gọi là tốt.

## 20. File/module plan — chưa code cho tới khi SPEC được duyệt

Đề xuất chỉ tạo khi milestone cần:

```text
mql5/Include/BotVang/MultiStrategy/Types.mqh
mql5/Include/BotVang/MultiStrategy/Router.mqh
mql5/Include/BotVang/MultiStrategy/Arbiter.mqh
mql5/Include/BotVang/MultiStrategy/Risk.mqh
mql5/Include/BotVang/MultiStrategy/Execution.mqh
mql5/Include/BotVang/MultiStrategy/Reconcile.mqh
mql5/Include/BotVang/MultiStrategy/Journal.mqh

mql5/Include/BotVang/StrategyS1/Adapter.mqh
mql5/Include/BotVang/StrategyS2/Regime.mqh
mql5/Include/BotVang/StrategyS2/Signal.mqh
mql5/Include/BotVang/StrategyS2/Dca.mqh
mql5/Include/BotVang/StrategyS3/Patterns.mqh
mql5/Include/BotVang/StrategyS3/Zones.mqh
mql5/Include/BotVang/StrategyS3/Signal.mqh

mql5/Experts/BotVang/BotVang3Strategy.mq5
```

Không tạo file rỗng để “đủ kiến trúc”. Theo `AGENTS.md`, chỉ gom helper chung khi đã có ít nhất hai nơi dùng thật.

## 21. Kế hoạch triển khai không làm hỏng bot đang chạy

Kế hoạch thực hiện hiện hành là **M1–M8 tại báo cáo M0, mục 11**; không
dùng danh sách sơ bộ cũ dưới đây để đổi thứ tự mốc. M1 chỉ làm kiểu dữ liệu,
kiểm thời điểm biết, bảo vệ nguồn S1 và công cụ kiểm riêng; chưa có EA
giao dịch mới. S1 chuẩn là DEMO-4-H50, S2/S3 chỉ quan sát.

Milestone 0 — **chỉ SPEC/audit**
- không sửa DEMO-2;
- không deploy;
- không commit/push nếu chưa được yêu cầu.

Milestone 1 — S2/S3 research offline
- tận dụng detector causal hiện có;
- tái kiểm code backup trước khi dùng;
- viết test độc lập;
- chưa có trade API.

Milestone 2 — Shadow EA mới
- EA mới riêng;
- đọc market data, sinh S1/S2/S3 intents;
- chỉ log;
- S1 parity với bot hiện tại.

Milestone 3 — Shared safety/execution
- dựa trên bài học `Wave3Demo` và bản sửa DEMO-3;
- kiểm đầy đủ recovery/reconcile;
- vẫn không thay bot đang treo cho tới khi có migration plan.

Milestone 4 — Demo một strategy/lần
- được chủ dự án xác nhận riêng;
- build/hash/qualification riêng.

Milestone 5 — Router tự động
- cuối cùng mới mở.

## 22. No-go

Không được:
- chỉnh S1 trong lúc gọi nó là baseline;
- dùng R411 old PnL đã invalidated làm bằng chứng;
- martingale/grid cứu lỗ;
- DCA vì giá đang âm;
- dùng nến chưa đóng như đã biết kết quả;
- ép mọi pattern nến thành tín hiệu trade;
- dùng AI/HMM live trước khi rule-based baseline được chứng minh;
- tăng risk vì 2–3 strategy cùng chiều;
- mở lệnh ngược chiều chỉ để hedge conflict;
- tự bật tài khoản thật;
- deploy DEMO-3 bằng proof của DEMO-2;
- commit/push hoặc xóa artifact nghiên cứu chưa hiểu;
- retune threshold sau từng lệnh forward.

## 23. Definition of Done tổng thể

Hệ 3 chiến lược chỉ được gọi là hoàn thành khi:

1. S1 chạy qua kiến trúc mới nhưng parity với frozen baseline trong phạm vi đã khóa.
2. S2 có Regime Engine causal, test prefix, A/B và forward shadow đủ dữ liệu.
3. S3 có detector pattern rõ, control groups và bằng chứng ngoài mẫu; không chỉ chọn ảnh đẹp.
4. Router xử lý same-side/opposite-side conflict đúng.
5. Risk Engine chặn tổng rủi ro, exact volume/H70 theo policy.
6. Execution không gửi trùng và dùng Bid/Ask đúng.
7. Restart/disconnect/reconcile đạt trên máy thử và máy chủ demo cho build chính xác.
8. Shadow strategy không có đường gửi lệnh.
9. Demo/live guard đạt.
10. Báo cáo tách S1/S2/S3, BUY/SELL, mô phỏng/thực thi.
11. Không có lookahead/repaint blocker.
12. Có rollback về bản S1 demo hiện tại.

## 24. Quyết định thiết kế hiện tại

- **S1:** giữ nguyên và tiếp tục forward demo.
- **S2:** xây mới quanh Wave3 + Regime; chưa trade sideway ở phase đầu.
- **S3:** tái sử dụng nghiên cứu pattern/reaction cũ làm điểm xuất phát, nhưng revalidate từ đầu theo chuẩn causal hiện tại.
- **AUTO:** chưa bật.
- **DCA:** OFF mặc định; S2 chỉ nghiên cứu một add có setup mới và giới hạn risk.
- **Tài khoản thật:** cấm.

## 25. Việc tiếp theo ngay sau khi chủ dự án duyệt SPEC

1. Đóng băng file SPEC bằng version/hash.
2. Viết `GAP REPORT` mapping từng module hiện tại → S1/S2/S3/shared.
3. Không đụng DEMO-2; dựng workspace/branch mới cho research.
4. Tách và kiểm lại detector R1/R2/R3/R4 từ backup cho S3.
5. Thiết kế Regime v1 rule-based cho S2 + fixture causal.
6. Viết Shadow Comparator để S1/S2/S3 cùng quan sát giá thật nhưng chỉ S1 được phép execution.
7. Chỉ sau parity + forward shadow mới xem xét tích hợp execution chung.

---

### Ghi chú nguồn phương pháp

- Secret Of 411-1, tr.4–5: Breakout → Pullback → Entry, Fresh/Non-Fresh.
- Secret Of 411-1, tr.6–9: ISL/HSL và 5 Engulfing.
- Secret Of 411-1, tr.14–16: đa khung, roadblock, các kiểu retest.
- Secret Of 411-2, tr.2–8: trendline/hooking/SNR confluence và các dạng trendline.
- Rare SnR, tr.1–10: Classic/GAP/Doji, Fresh, SBR/RBS, Flipzone, HTF→LTF.
- Rare SnR, tr.19–21: Doji SNR và hidden/internal GAP.

Các ví dụ R:R lớn trong PDF là minh họa; không phải mục tiêu/luật chốt lời của bot.
