# BotVang M2 — S1 H50 trong bộ chạy chỉ quan sát riêng

Ngày 05/10/2026. Trạng thái: **đã kiểm khớp phần tính; chưa triển khai bộ mới**.
Không gọi đây là hoàn tất cả hệ ba chiến lược. S2/S3 chưa sinh mẫu mới.

## 1. Phần đã làm

S1 đang chạy vẫn là `WAVE3-SETUP1-DEMO-4-H50` / EA 1.03. Không đổi mã,
EX5, cấu hình, phiên dữ liệu hoặc thời điểm bắt đầu thu mẫu của S1.

Mã mới ở `local/botvang3-m1/workspace/`:

- `StrategyS1/Adapter.mqh`: dùng nguyên `W3Session` đã khóa; bật rõ
  `manager.half_exit=true` trước khởi tạo và khôi phục. Không dùng mặc định H70.
- `Multi/Journal.mqh`: nhật ký chung thêm mã chiến lược, phiên bản và
  `setup_id=S1|<signal_id>`. Giữ nguyên các trường gốc, kể cả tín hiệu bị loại.
- `BotVang3Shadow.mq5`: EA riêng, chỉ quan sát S1. S2/S3 ghi rõ chưa triển khai.
- `MultiS1Test.mq5`: kiểm thời điểm biết, khôi phục, dữ liệu lỗi, cắt lịch sử
  và cố tình sửa phần dữ liệu tương lai.

Bộ bọc không chạm thư mục nhật ký hay khóa sở hữu của S1 đang chạy.
Thư mục mới chỉ được phép dưới `Wave3/shadow/` hoặc `Wave3/shadow_tests/`.
Chạy thật bên ngoài máy thử còn bị giới hạn vào terminal kiểm, giao dịch tắt.
Ngoại lệ cần biết: hàm báo lỗi của thư viện S1 đã khóa vẫn ghi tệp cũ
`Wave3/observer_errors.csv` khi dựng lỗi trong bài kiểm. Không đổi đường
này bằng cách sửa thư viện đang được bảo vệ. Nhật ký/trạng thái demo H50
và khóa chủ sở hữu của S1 không bị mở bởi EA mới.

Ý định S1 dùng đúng giá ở báo giá đã chọn; thời điểm quyết định là mili giây
thực của báo giá. Cột `decision_ms` gốc của S1 vẫn giữ nguyên để so khớp.
Ý định chỉ có hiệu lực tại báo giá đó, `expires_at=decision_time+1 ms`;
đây không phải quyền vào muộn. Bộ bọc kiểm thời gian biết của H1/H2/L1/L2,
đỉnh/đáy dùng dừng lỗ và bộ chỉ báo đã đóng trước khi đưa ra ý định hợp lệ.

Nhật ký chung mở lại tệp nguồn khi có dòng mới; không giữ thông tin kích
thước cũ của bộ đọc MQL5. Khi khôi phục, các dòng đã lưu phải khớp phần
đầu của nguồn. Dòng thiếu hoặc khác bị chặn, không nối tiếp bằng cách đoán.

## 2. So với đúng H50

Cùng terminal riêng, XAUUSDm/M5, dữ liệu 04–23/01/2026, báo giá thật của
máy thử. Đối chứng là nguyên `Wave3DemoExecutor` 1.03, `ExecutionMode=0`.
Đây là so **mô phỏng**, không phải so khớp lệnh với máy chủ demo.

| Hạng mục | H50 đối chứng | Bộ chỉ quan sát | Kết quả |
|---|---:|---:|---|
| Báo giá | 6.714.965 | 6.714.965 | Giống từng byte |
| Dòng tín hiệu, gồm bị loại | 719 | 719 | Giống từng byte |
| Dòng thuộc tập đối chứng cũ | 378 | 378 | Giống |
| Lệnh giả lập | 10 | 10 | Giống từng byte |
| Sự kiện quản lý | 39 | 39 | Giống từng byte |
| Nến M1 đã lưu | Cùng dữ liệu | Cùng dữ liệu | Giống từng byte |
| Trạng thái cuối | — | — | Không khác trường tính toán |
| Nhật ký chung | — | 719 / 10 / 39 dòng | Đủ, không trùng, không mất |

Metadata tên bản chạy khác nhau có chủ ý; thời gian bắt đầu, dữ liệu
khởi tạo, bộ đếm, trạng thái nhóm vị thế và dấu vân tay tính toán đều khớp.
Chạy lại EA mới lần thứ hai sau kiểm khôi phục vẫn khớp đối chứng.

| Hướng | Số lệnh | Tổng R | R/lệnh | Mức giảm lớn nhất |
|---|---:|---:|---:|---:|
| MUA | 8 | +6,019743 | +0,752468 | 2,001816R |
| BÁN | 2 | −0,496878 | −0,248439 | 1,000903R |
| Chung | 10 | +5,522864 | +0,552286 | 2,001816R |

Hai bên có cùng các số trên. Mẫu này chỉ để phát hiện lệch mã. Không dùng
để kết luận lợi nhuận, không trộn với tiền/lệnh khớp máy chủ của báo cáo 57.
Vòng này không đo lại toàn kỳ M1 hoặc tối ưu tham số.

Lượt đối chứng mất 99,317 giây, lượt bộ bọc đầu 96,582 giây; cả hai máy thử
báo khoảng 422 MB. Đây là số của cả máy thử, không phải độ trễ gửi lệnh hay
RAM riêng của EA. Lượt lặp có công việc xử lý âm thanh chạy cùng nên không
dùng để kết luận tốc độ. Không sửa S1 để tối ưu.

## 3. Kiểm chứng

| Kiểm | Kết quả |
|---|---|
| Ba đầu vào biên dịch | 0 lỗi, 0 cảnh báo |
| MQL5 `M2_unit_v5` | 106 đạt, 0 lỗi |
| Chạy lại `M2_unit_v6` | 106 đạt; JSON giống từng byte |
| Khôi phục | 4 lần; có ca đã lưu báo giá nhưng chưa lưu mốc trạng thái |
| Dữ liệu sau khôi phục | 8 tệp gốc/chung giống lượt chạy liền |
| Cắt lịch sử H50 | 1.323.036 trạng thái nến M1 khớp |
| Cố tình sửa giá/khối lượng/spread tương lai | 227.492 trạng thái báo giá trước đó khớp |
| Công cụ M1 | 10/10 đạt |
| Công cụ so M2 | 9/9 đạt |
| Kiểm Python lõi sạch cũ | 21/21 đạt; đây vẫn là đối chứng lịch sử H70 |
| Kiểm Python bộ quan sát cũ | 11/11 đạt |
| Chuỗi phụ thuộc EA/script mới | 19 tệp; không có đường gửi lệnh |
| Toàn vẹn S1 | 35 tệp gốc + 25 bản sao không đổi |

Các ca đã chạy: nhiều báo giá cùng mili giây chia hai lần đọc, đọc lại không
nhân đôi, lịch sử báo giá bị đổi, thiếu báo giá trong phút có nến, Ask thấp
hơn Bid, báo giá trước mốc bắt đầu, báo giá/nến lùi giờ, dữ liệu khởi tạo
không đọc được, tệp báo giá bị cắt, dòng nhật ký bị thiếu, hai bộ cùng giữ
khóa, dữ liệu chưa được biết, và chưa có nến đóng phù hợp trong lịch sử sàn.

Trong ca chưa có nến đóng phù hợp, `W3Session` chờ và giữ nguyên trạng thái.
**Chưa ép trực tiếp được lỗi trả về của `CopyTicksRange` trong terminal**;
chưa dựng đầy đủ trường hợp sàn chỉ trả đúng một nến đang chạy để so cả hai
bộ từ cùng đầu vào. Không ghi các mục này thành PASS.

## 4. Khác biệt đường đọc dữ liệu phải giữ rõ

Chọn phương án A của M0: dùng nguyên `W3Session`. Không chép hoặc sửa
`Wave3Demo/Runtime.mqh` vào đường chạy không gửi lệnh.

- `Session.RefreshBars` chờ khi không tìm được nến đã đóng trong kết quả
  gần nhất. `Runtime.RefreshBars` có nhánh trả về thành công khi mốc nến
  khả dụng bằng 0. Đây là khác biệt thực trong mã, chưa được chứng minh
  tương đương ở mọi lỗi của API sàn.
- Khi đọc lịch sử lỗi, bộ quan sát chờ dữ liệu. Runtime demo còn tiếp tục
  bảo vệ vị thế thật bằng phần thực thi. EA mới không có vị thế thật nên
  không thể coi hai đường xử lý này là cùng một hành vi.
- Mã lỗi thiếu báo giá của hai lớp khác nhau: `MISSING_TICK` và
  `DATA_UNCERTAIN`. Cả hai chặn tính tiếp khi phát hiện thiếu dữ liệu.

Vì vậy, kết quả giống trên đoạn báo giá đầy đủ **chưa cho phép thay EA S1
đang chạy**, cũng chưa hoàn tất cổng thực thi M7. Còn cần kiểm các lỗi API
trên đường chạy phù hợp và đối chiếu bản sao nhật ký H50 có mẫu mới.
Chưa tuyên bố đã so lệnh vàng mới của demo; lúc kiểm, phiên vàng đang đóng
và S1 không có vị thế. Không dùng các lệnh BTC dựng để thay bằng chứng này.

## 5. Lỗi bắt được trong phần mới

Lượt `M2_unit_v1` không đạt vì bộ đọc MQL5 giữ kích thước tệp cũ, làm nhật
ký chung chưa thấy dòng mới; đồng thời phần ánh xạ đã đọc mã đỉnh/đáy như
giá. Đã sửa mở lại bộ đọc khi nguồn ghi và lấy giá từ đúng H1/L1 của schema
đã khóa. Ca kiểm hiện yêu cầu nhìn thấy dòng mới trước khi đóng chương trình.

Một lần chạy công cụ so khi máy thử chưa kết thúc tạo bản báo chênh tạm
`m2-native-parity-v2.json`. Không dùng nó làm kết luận về chiến lược.
Đã thêm chặn khi terminal kiểm còn chạy và kiểm tệp báo giá đủ so với bộ
đếm. Bản kết luận là `m2-native-parity-final.json`, chạy sau khi máy thử dừng.

Kiểm mã cuối còn bổ sung cổng chặn lỗi nhật ký **trước** khi nhận báo giá
mới. Nếu nhật ký chung lỗi, bộ bọc dừng tính tiếp và giữ đúng lý do lỗi;
không tiếp tục tăng bộ đếm hoặc ghi đè lý do thành trạng thái đang quan sát.
Ba ca thêm trong v5 kiểm đúng các tình huống này.

## 6. Bằng chứng và bước tiếp

Trong `local/botvang3-m1/`:

- `m2-build-receipt.json`, `evidence/m2-native-build-receipt.json`;
- `runs/M2_shadow_v3.json`, `runs/M2_unit_v5.json`, `runs/M2_unit_v6.json`;
- `m2-native-parity-final.json`, `m2-integrity-final.json`,
  `m2-s1-health-final.json`;
- `docs/research/59-botvang3-m2-build.json`: phiên bản và giới hạn kiểm chứng;
- dữ liệu gốc dưới `Common/Files/Wave3/shadow_tests/M2_*`.

Tiếp theo: hoàn tất các ca API còn thiếu; khóa rõ luật nghiên cứu S2 và
SPEC video S3 trước kết quả; chỉ xây bộ quan sát riêng. S1 giữ H50.
Không commit/push, không bật S2/S3, không khởi động lại S1 trong vòng này.

Công cụ trích video/chép lời tải riêng cho bước S3 đã dừng. Đã xác minh
thư mục tạm và lưu mã băm; việc dọn 281.154.018 byte bị bộ kiểm duyệt tự
động chặn cả khi dùng đường dẫn trực tiếp. Chưa xóa, không thử đường vòng.
Không có dịch vụ hay tác vụ Windows mới được cài. Ảnh/video gốc và bản
chép lời được giữ để truy vết.
