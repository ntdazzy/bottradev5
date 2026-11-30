# S3 v1 — giả định nghiên cứu bổ sung cho video

Ngày 05/10/2026. **CHỈ QUAN SÁT. Không gửi lệnh; không sửa S1.**
Đọc `S3_CANDLE_VIDEO_SPEC.md` để phân biệt điều video trình bày với phần
còn thiếu. Mọi tỷ lệ, thời hạn và cách quản lý dưới đây là **giả định
nghiên cứu của tác giả**, không phải con số lấy từ ví dụ trong video.
Chọn trước khi xem lời/lỗ; không dời sang ô có kết quả đẹp hơn.

## Nhận dạng

Khung chính H1 vì phần minh họa chính của video dùng H1. M15 là bảng phụ,
không cộng hai khung thành tăng vị thế. Chỉ dùng nến đã đóng.
Gọi thân = |đóng−mở|; râu trên = cao−max(mở,đóng); râu dưới đối xứng.
Nến biên độ 0 hoặc giá lỗi không được tạo mẫu.

| Mẫu | Quy tắc chính |
|---|---|
| V1 râu dài | Thân >0; râu chính >=2 lần thân; râu kia <=thân. Râu dưới → MUA, râu trên → BÁN. Trước mẫu, đóng nến liền trước thấp/cao hơn đóng bốn nến trước theo hướng hồi tương ứng |
| V2 nhấn chìm | Hai thân trái màu, đều >0; thân mới bao thân cũ, lớn hơn và ít nhất một mép vượt nghiêm ngặt. Bối cảnh trước mẫu tính cùng cách V1, kết thúc trước nến đầu của mẫu |
| V3 nến trong | Biên cao/thấp nến con nằm trong nến mẹ, ít nhất một mép nằm trong nghiêm ngặt. Chờ tối đa 3 nến H1 kế tiếp **đóng** ngoài biên mẹ. MUA chỉ nếu từ khi chờ chưa có low thủng đáy mẹ; BÁN đối xứng. Chọc cả hai phía làm cả hai hướng hết hiệu lực |
| V4 doji | Thân <=0,10 biên độ. Chỉ gắn nhãn lưỡng lự; không sinh ý định MUA/BÁN độc lập vì video không cung cấp hướng |
| V5 ba nến tăng | Ba thân tăng >0, đóng tăng nghiêm ngặt; hai nến sau mở trong thân nến ngay trước; râu trên mỗi nến <=thân. Không bắt buộc vùng hoặc bộ lọc S2 |
| V6 ba nến giảm | Đối xứng V5: ba thân giảm, đóng giảm, mở trong thân trước, râu dưới <=thân |

Tỷ lệ 2 lần là định nghĩa kiểm được của “râu trội”; 0,10 là định nghĩa
kiểm được của “thân nhỏ”. Chưa được coi là ngưỡng tốt. Bối cảnh ba khoảng
đóng được chọn để không suy “sau một đoạn giảm” từ phần giá tương lai.

Trong V3 chỉ giữ một mẫu đang chờ. Mẫu mới khi còn mẫu cũ được ghi bỏ
`PENDING_PATTERN`; không chọn mẫu dựa trên kết quả sau đó. Hết ba nến thì
hủy trước khi nhận mẫu khác. Xác nhận và hết hạn tính theo số nến đóng,
không giả ba nến = đúng ba giờ khi có nghỉ phiên.

## Vào, dừng và chốt

- Biết V1/V2/V5/V6 sau nến cuối đóng; biết V3 sau nến xác nhận đóng.
  Không gắn thời điểm biết vào nến đầu. Mua Ask, bán Bid, báo giá đầu tiên
  có thể giao dịch sau khi biết đủ mẫu.
- Dừng ngoài cực trị toàn mẫu ±0,10 ATR14 H1 đã đóng. V3 dùng cực trị nến
  mẹ; V2 cả hai nến; V5/V6 cả ba. Không đổi dừng sau khi vào.
- Chốt toàn bộ ở +2R; không chốt phần, không giữ theo sóng ở S3 v1.
  **2R chỉ là thước đo nghiên cứu được khóa**, không phải kết luận video,
  không phải chuyển luật H50/H70 sang S3. Giá khớp dùng báo giá thực.
- Hết hạn 24 giờ thực; xử lý nghỉ phiên/nhảy giá/thiếu báo giá như giao kèo
  chung. DCA OFF, một giỏ S3, không tăng khối lượng để gỡ.
- Nhiều mẫu cùng hướng cùng mốc: một ý định, lưu đủ mã mẫu. Hai hướng
  cùng đủ: bỏ cả hai và ghi `CONFLICT_PATTERN`. Không chọn bằng kết quả.
- Khi nhiều mẫu cùng hướng có mức dừng khác nhau, dùng cực trị xa nhất
  của tất cả mẫu đó; tính khối lượng lại trong cùng ngân sách 1R, không
  chọn mẫu có dừng ngắn nhất. Có giỏ đang mở thì mẫu mới chỉ ghi nhật ký;
  khi mở một giỏ, hủy mẫu V3 đang chờ để không vào lại mẫu cũ sau khi đóng.
- Không thêm RSI/EMA/Bollinger hoặc cổng S2 vào bản chính S3.

R/chi phí dùng cùng quy ước tham chiếu của S2 v1 để nhìn thấy chi phí khớp
giá xấu. M1 mơ hồ giữ nhãn và hai biên; không tự chọn chốt lời trước.
Chưa đủ 24 giờ dữ liệu không được coi như đã hết hạn.

## Kiểm, nhóm đối chứng và giới hạn

- Dựng ca MUA/BÁN, ranh giới bằng nhau, thiếu nến, chưa đóng, sai thứ tự.
- Cắt/đổi phần tương lai; khởi động ở hai mốc khác nhau rồi so sau làm nóng.
- Chọn ảnh bằng bộ số cố định, cắt tại giờ biết, không hiện kết quả tương
  lai. Chốt sửa hình học trước khi mở số lời/lỗ, không sửa theo kết quả.
- Tách từng mẫu/hướng/năm/tháng. V4 chỉ có thống kê mẫu, không gọi 0 lệnh
  là bằng chứng có/không có lợi thế. Các nhãn chỉ xuất hiện ở hình giới
  thiệu chưa thành quy tắc nhận dạng của bản chính.
- Đối chứng: bỏ riêng bối cảnh; bối cảnh không cần mẫu; đảo hướng; lịch
  ngẫu nhiên cùng giờ/nhóm biến động với năm bộ số đã khóa. Báo đủ cả dải.
- Stress có 100/250/500 ms, thêm 1/5 giây cho xác nhận nến, spread 1,5/2
  lần, trượt mỗi phía 0,02/0,05R và kết hợp. Không chọn ô đẹp nhất.

Mốc/quy tắc cụ thể được khóa bằng `docs/research/61-s3-v1-lock.json`.
Video chưa cung cấp hệ thống giao dịch đầy đủ; kết quả chỉ đánh giá bản
định lượng này, không chứng minh hay bác bỏ mọi cách hiểu video.
