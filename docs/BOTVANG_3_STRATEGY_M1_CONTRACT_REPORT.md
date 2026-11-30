# BotVang 3 chiến lược — M1: dữ liệu chung và công cụ kiểm riêng

Ngày 05/10/2026. **M1 đã kiểm đạt.** Phiên bản phần chung:
`BOTVANG-MULTI-M1-1`.

S1 vẫn là **`WAVE3-SETUP1-DEMO-4-H50` / EA 1.03**.
Chủ dự án đã chốt H50 là baseline demo, dừng tối ưu S1, giữ nguyên tín hiệu,
điểm vào và dừng lỗ để tiếp tục thu mẫu. Không tăng số phiên bản S1,
không đặt lại mốc bắt đầu hoặc bộ đếm mẫu chỉ vì cập nhật tài liệu.

## 1. Phạm vi mốc này

M1 là **mốc công việc** ở M0 mục 11, không phải đổi S1 sang nến M1.
Người dùng cần các phần mới được tách rõ và không làm lệch bot đang chạy.

Đã làm:

- Mã chiến lược `S1_WAVE3_FROZEN`, `S2_WAVE3_NEXT`, `S3_CANDLE_VIDEO`.
- Kiểu dữ liệu ý định giao dịch, bằng chứng thời điểm biết, giỏ giả lập,
  đỉnh/đáy S1 đã xác nhận và mã lý do.
- Kiểm thời gian theo mili giây UTC; dữ liệu chưa biết hoặc thiếu bằng chứng
  bị chặn bằng `BLOCK_LOOKAHEAD`.
- Kiểm đỉnh/đáy cần đủ ba mốc đóng nến bên phải. Tại mốc thứ ba được phép;
  sớm hơn một mili giây, thiếu nến hoặc ghi lùi thời điểm biết bị chặn.
- Mã tín hiệu S1 giữ nguyên bên trong `setup_id = 'S1|' + signal_id`.
- Giỏ giả lập riêng theo chiến lược; không nhận mã vị thế sàn, không tăng
  khối lượng/rủi ro qua bước cập nhật.
- Công cụ kiểm mã mới không có đường gửi lệnh, không kéo thư viện gửi lệnh,
  không ghi đè tên/hằng của phần đã khóa.
- Công cụ biên dịch/chạy MQL5 có chặn thư mục MT5 chính; kiểm toàn vẹn S1
  trước và sau.

Chưa làm: bộ bọc S1, EA giả lập mới, bộ tìm tín hiệu S2/S3, bộ đọc nhiều
khung, bộ phân xử hoặc phần thực thi chung. Đó là các mốc sau.
S2/S3 **chỉ có hợp đồng ở chế độ quan sát**; chưa tuyên bố đang sinh mẫu
forward. Mã mới cũng không cho S1 gửi lệnh; EA S1 cũ vẫn là nơi giao dịch.

## 2. File đã tạo

Mã MQL5 nằm riêng tại `local/botvang3-m1/workspace/`:

| File | Mục đích |
|---|---|
| `mql5/Include/BotVang/Multi/Types.mqh` | Kiểu dữ liệu và kiểm hợp lệ; tiền tố `Bv3` / `BV3_` |
| `mql5/Scripts/BotVang/MultiSelfTest.mq5` | Ca kiểm chạy trên terminal riêng, tắt giao dịch |
| `scripts/build.ps1` | Bản sao nguyên công cụ biên dịch đã có |

Công cụ ở kho chính:

| File | Mục đích |
|---|---|
| `scripts/check-s1-integrity.py` | So nguồn, EX5, cấu hình, biên nhận, dữ liệu khởi tạo và bản sao S1 |
| `scripts/check-no-order-path.py` | Đọc chuỗi include của mã mới, chặn gửi lệnh và phụ thuộc ngoài phạm vi |
| `scripts/test-botvang3-m1-tools.py` | Cài lỗi vào ca kiểm để chứng minh công cụ phát hiện được |
| `scripts/build-botvang3-isolated.ps1` | Chỉ biên dịch vào terminal kiểm; ghi mã băm nguồn/EX5 |
| `scripts/run-botvang3-isolated.ps1` | Chỉ chạy script kiểm riêng với giao dịch tắt; từ chối EX5/nguồn đã đổi |

Tái sử dụng terminal kiểm đã có tại `local/wave3-demo-55/terminal`,
không tạo thêm bản sao lớn của lịch sử giá hoặc cài dịch vụ nền.
Mã mới không được chép vào `mql5/` chính hoặc MT5 đang chạy S1.
Các tệp S1 được chép vào workspace chỉ để tham chiếu và kiểm nguyên vẹn.

## 3. Kết quả kiểm

| Kiểm | Kết quả |
|---|---|
| Biên dịch `MultiSelfTest.mq5` | 0 lỗi, 0 cảnh báo |
| Ca MQL5, lượt `M1_contract_v1` | **62 đạt, 0 lỗi** |
| Chạy lại `M1_contract_v2` | **62 đạt, 0 lỗi; JSON kết quả giống từng byte** |
| Ca Python kiểm công cụ | **10 đạt, 0 lỗi** |
| Quét chuỗi include mới | 2 file, không có đường gửi lệnh hoặc phụ thuộc thực thi |
| Thử biên dịch nhắm thư mục MT5 chính | Bị chặn trước khi chép/biên dịch |
| Toàn vẹn S1 trước/sau | **35 tệp gốc + 25 bản sao khớp** |
| Demo H50 sau kiểm | **OK**, kết nối được, không vị thế; phiên vàng đóng |

Ca MQL5 kiểm MUA/BÁN của cả ba mã chiến lược; mốc thời gian đúng bằng lúc
quyết định; dữ liệu tương lai một mili giây; nến chưa đóng; thiếu bằng chứng;
hết hạn; giá/dừng/rủi ro sai; đỉnh/đáy chưa đủ ba nến; khoảng nghỉ phiên;
nhầm mã chiến lược; tăng khối lượng/rủi ro; giả nhận vị thế sàn.

Ca công cụ có cố tình thêm lệnh gửi, bí danh che lệnh gửi, thư viện thực
thi, mã chạy ngoài, tên hằng trùng S1, include không tồn tại, tên chặn include
trùng và tệp S1 bị đổi. Các lỗi này đều làm kiểm thất bại.

Bằng chứng:

- `local/botvang3-m1/s1-integrity-lock.json`;
- `docs/research/58-botvang3-m1-build.json`: phiên bản phần chung và mốc S1 H50;
- `integrity-before-build.json`, `integrity-after-build.json`,
  `integrity-after-test.json`, `no-order-path.json`, `build-receipt.json`,
  `s1-health-after.json` trong cùng thư mục;
- `Common/Files/Wave3/shadow_tests/M1_contract_v1/selftest.json` và
  `M1_contract_v2/selftest.json`.

## 4. Giới hạn kiểm chứng

M1 chỉ kiểm hợp đồng và đường phụ thuộc. Từ chối mốc thời gian tương lai
không tự chứng minh bộ tìm tín hiệu sau này hoàn toàn không nhìn trước.
M2–M4 vẫn phải kiểm cắt lịch sử/đầu độc tương lai trên dữ liệu và trạng thái
thực của từng phần. M1 chưa chạy lại đo lợi nhuận hoặc tối ưu S1.

Không có lệnh MUA/BÁN mới từ S2/S3 để báo R, mức giảm hoặc chênh M1/tick.
Không điền 0R như thể đã chứng minh hai chiến lược không lời/lỗ.
Các ca M1 đều ghi `execution_available=false`.

M0 là báo cáo ảnh chụp trước H50 nên còn tên DEMO-3/H70 và các số kiểm cũ.
Đã thêm chú thích chuyển mốc đối chứng sang H50; không sửa kết quả lịch sử.
Luật S2 và SPEC S3 từ video chưa được coi là đã duyệt.

## 5. Việc tiếp theo — M2

- Bọc S1 nguyên luật để xuất ý định/nhật ký chung và làm EA chỉ quan sát riêng.
- Dùng đúng H50 đã khóa; không dùng nhầm mặc định H70 của bộ quan sát cũ.
- So cả tín hiệu, chốt phần, giữ theo sóng, hạn đóng và trạng thái cuối;
  tách mô phỏng với thực thi máy chủ.
- Kiểm khởi động lại và các ca thiếu/lệch dữ liệu trên terminal riêng.
- Chưa triển khai EA mới lên MT5 chính, chưa xây luật S2/S3 trong mốc M1.

M1 dừng ở đây theo kế hoạch báo cáo từng mốc. Không commit/push,
không sửa/khởi động lại S1 để làm M1.
