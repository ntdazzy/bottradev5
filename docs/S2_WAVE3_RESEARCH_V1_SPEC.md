# S2 v1 — luật nghiên cứu được chọn trước kết quả

Ngày 05/10/2026. **CHỈ NGHIÊN CỨU/QUAN SÁT. KHÔNG GỬI LỆNH.**
Đây là một giả thuyết cụ thể để kiểm, không phải luật đã chứng minh có lời.
Theo yêu cầu tiếp tục toàn bộ, tác giả chọn một bộ số có lý do hình học/
đo lường dưới đây, không chọn bằng lời/lỗ. Không sửa S1 H50.

## 1. Tín hiệu gốc và dữ liệu

- XAUUSDm, M5, Family B, đỉnh/đáy ba nến mỗi phía, E3; M4 giữ RSI 65,
  EMA20/50, Bollinger 20/2, vị trí 0,80 và độ mở/ATR 4,50.
- Lấy mọi ứng viên đạt M4 **trước** luật một giỏ của S1. Giỏ S2 độc lập.
- Điểm vào đầu tiên có thể giao dịch tại/sau thời điểm thực sự biết đủ
  dữ liệu. Ghi cả giờ xác nhận danh nghĩa và giờ nhận dữ liệu. Không lùi
  điểm vào về giá trước khi dữ liệu đến.
- Dừng ban đầu giữ ngoài đỉnh/đáy cùng phía trước đó ±0,10 ATR14 M5.
  MUA còn phải có Bid trên đáy bảo vệ cũ; BÁN có Ask dưới đỉnh bảo vệ cũ.
- M15/H1 chỉ dùng nến đã đóng; chỉ báo khởi tạo như tham chiếu Wave3 đã
  khóa. Tách M1 gần đúng và báo giá thật; không gộp kết quả.

## 2. Trạng thái thị trường M15

Chọn M15 vì nó gồm ba khoảng M5 và là khung gần hơn H1 trong hai phương án
M0. Đây là lựa chọn thiết kế, chưa có bằng chứng rằng tốt hơn H1.

- Xác nhận đỉnh/đáy M15 n=3, cùng quy tắc bằng nhau phía trái/nghiêm ngặt
  phía phải như Wave3. Nếu cùng nến có đỉnh và đáy, dùng thứ tự M1; nếu
  cùng M1 thì ghi mơ hồ, không tự chọn thứ tự.
- Giữ cấu trúc luân phiên như S1: điểm cùng loại chỉ thay điểm trước khi
  cực trị ít nhất bằng điểm trước. Dùng hai đỉnh và hai đáy gần nhất đã biết.
- Tăng: hai đỉnh tăng và hai đáy tăng. Giảm đối xứng. Thiếu hai cặp: UNKNOWN.
  Có đủ nhưng không cùng hướng: RANGE/TRANSITION, không có lệnh mới.
- Cần **hai** nến M15 đã đóng liên tiếp ủng hộ cùng trạng thái. Hai là
  mức nhiều nến nhỏ nhất, được chọn trước; không phải xác suất thắng.
- Khi đang tăng, đóng M15 dưới đáy được bảo vệ → TRANSITION ngay. Giảm
  đối xứng. Đáy/đỉnh bảo vệ là L2/H2 khi trạng thái được xác nhận và chỉ
  nâng/siết khi có điểm cùng phía thuận hơn được xác nhận.
- Cấu trúc đã bị phá không được dùng lại để xác nhận xu hướng. Phải có
  điểm cấu trúc mới biết sau lần phá, rồi đủ hai nến xác nhận. Không đảo
  chiều ngay tại nến phá.
- `confidence` chỉ là số nến xác nhận/2, giới hạn 0–1; không phải xác suất.
  Xuất trạng thái, hướng, mốc bảo vệ, tuổi chuyển trạng thái, lý do, giờ biết.

## 3. Biến động tương đối

Đo `ATR14_M15 / close_M15`. Xếp hạng giá trị hiện tại trong **960** nến
M15 đã đóng trước nó; tuyệt đối loại chính nến đang chấm khỏi cửa sổ.
960 = 10 × 96 khoảng M15; do nghỉ phiên, không gọi đây là đúng 10 ngày thực.

`percentile = (số nhỏ hơn + 0,5 × số bằng nhau) / 960`.
Thiếu lịch sử/giá không hợp lệ → UNKNOWN. Toàn bộ bằng nhau → 0,5.

- LOW: <0,25; NORMAL: 0,25–<0,75; HIGH: 0,75–<0,95;
  EXTREME: >=0,95.
- Chỉ EXTREME chặn lệnh mới. LOW/HIGH là nhãn; không tự tăng/giảm lot.
- Các ranh giới là tứ phân vị và phần 5% cao nhất, không phải ngưỡng
  vàng đã được chứng minh. S1 không nhận bộ lọc này.

## 4. Vùng và khoảng trống phía trước

Viết mới từ đỉnh/đáy M15 và H1 đã xác nhận, không nhập lõi R411.
Đây là vùng quanh cực trị giá, **không gọi là bộ Classic/GAP/Doji của PDF**.

- Tâm vùng = giá cực trị; nửa độ dày = 0,10 ATR14 của khung đó tại lúc
  xác nhận. Độ dày cố định theo từng phiên bản vùng, không tính lại bằng ATR tương lai.
- Đáy tạo hỗ trợ, đỉnh tạo kháng cự. Chỉ bắt đầu theo dõi chạm sau giờ biết.
- Chạm đầu tiên sau xác nhận làm vùng USED. Tick dùng Bid thực; M1 chỉ
  biết chạm từ high/low khi M1 đó đã đóng. Ghi khác biệt độ phân giải này.
- Đóng nến của khung vùng vượt mép xa → đổi vai; tạo phiên bản vùng mới
  với giờ biết bằng giờ xác nhận đổi vai, trạng thái FRESH. Không sửa bản cũ.
- Hết hạn sau 960 nến của chính khung vùng. Không hiểu thành 960 phút.
- Cản = vùng FRESH ngược phía gần nhất phía trước giá khớp tham chiếu.
  MUA dùng mép dưới kháng cự; BÁN dùng mép trên hỗ trợ.
- Nếu khoảng tới cản < **1 lần khoảng dừng ban đầu**, bỏ ứng viên. Không
  có cản đã biết → ghi NONE, không bịa mức giá và không tự loại.

Mốc 1R thể hiện khoảng phía trước ít hơn khoảng đang chịu rủi ro. Báo cáo
46 không ủng hộ việc coi mốc này là lợi thế. S2 v1 vẫn kiểm giả thuyết này
đúng một lần; kết quả không tốt không được đổi mốc để cứu. Phải báo cặp
nhóm bị loại/giữ lại và một bảng phụ bỏ riêng cổng cản, không chọn lại bản chính.

## 5. Chốt theo cấu trúc, giữ theo sóng

Đối chứng là S1 **H50** hiện hành; H70 chỉ là lịch sử. Bản chính S2:

- Chốt 50% khi tới mép gần của cản đã biết lúc vào; mức này phải ở phía
  có lời và cách điểm vào ít nhất 1R theo điều kiện trên.
- Nếu chưa có cản: chưa đặt mốc chốt. Chọn **một lần**, tại điểm đối diện
  M15/H1 đầu tiên hình thành sau điểm vào, đã xác nhận, còn phía có lời
  và cách điểm vào ít nhất 1R. Hai điểm cùng biết: chọn mức gần hơn; hòa
  thì M15 trước H1. Sau khi chọn không đẩy mốc ra xa để kéo dài lệnh.
- Không có mức đạt điều kiện thì giữ theo dừng ban đầu tới hết hạn; không
  tự thêm mốc 2R. Giá chốt là báo giá thực có thể khớp khi điều kiện đạt.
- Sau chốt một nửa, nửa còn lại theo cấu trúc M5: điểm phải hình thành sau
  điểm vào, biết sau lần chốt; dừng chỉ siết, đệm 0,10 ATR tại lúc biết điểm.
- Không hòa vốn tự động ở +1R, không DCA, không thêm vị thế.
- Một giỏ S2; sau đóng giữ quy tắc giải phóng ở phút tiếp theo như đối chứng.
- Hết hạn đúng 86.400.000 ms sau giá khớp; khi nghỉ phiên dùng báo giá đầu
  tiên sau hạn. Trên một báo giá: dừng hiện có → chốt phần → hết hạn.

## 6. Đo kết quả và chi phí

R tham chiếu = khoảng từ báo giá dùng lập kế hoạch tới dừng ban đầu.
Khối lượng giả lập = 1/R tham chiếu; không tăng khi bị khớp giá xấu.
Ghi riêng rủi ro theo giá khớp. Khoảng nhảy qua dừng có thể làm mất hơn 1R;
không làm tròn kết quả về −1R. Đây là giới hạn dự kiến, không bảo đảm mức lỗ.

Tick: Bid/Ask thực. Độ trễ đẩy thời điểm khớp; trượt giá tính theo R tham
chiếu, thu cả lúc vào và ra. M1: chỉ gần đúng spread, không gọi là giá khớp
thật. Phí không có nguồn phải ghi MISSING, không tự gọi kết quả đã trừ đủ phí.
Thiếu dữ liệu/hết dữ liệu: ghi thiếu/chưa hoàn tất, không giả thành hết hạn.
Mơ hồ M1: giữ nhãn, báo cả biên xấu/tốt; bảng bảo thủ dùng biên xấu theo M0.

Lịch sử 2023–29/09/2026 là dữ liệu đã dùng để khám phá, không phải độc lập.
Chỉ một bản chính. Các bảng phụ loại từng cổng, H50 trên cùng ứng viên và
xê dịch từng tham số mới là mô tả, không được dùng chọn lại bản chính.
Không xê dịch M4/E3/dừng ban đầu của S1.

Luật số đầy đủ và hàm băm nằm trong `docs/research/60-s2-v1-lock.json`.
Chưa mở bất kỳ số lời/lỗ S2 v1 nào khi viết bản luật này.
