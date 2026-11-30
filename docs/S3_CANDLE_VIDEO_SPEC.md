# S3 — đối chiếu nguồn video và các định nghĩa còn thiếu

Ngày 05/10/2026. **DRAFT_SOURCE_AUDIT — CHƯA KHÓA LUẬT GIAO DỊCH.**
Tài liệu này chưa cho phép triển khai nhận lệnh S3, chưa thay luật S1.

## Nguồn

Chỉ dùng `docs/video/Download (1).mp4`, 108 giây, SHA-256:
`9ccbac4ba6cd68617878f24eb071e6ef2f54107a8be6d4a7aa14d66a4d3d8648`.
Video số 2 không được dùng.

Đã lấy khung hình mỗi 4 giây, lấy thêm khung đúng 8/18/32/43/67/74/79/91
giây, và xem các khung liên quan. Đã tạo bản chép lời tự động trên máy bằng
[whisper.cpp](https://github.com/ggml-org/whisper.cpp/releases/tag/v1.8.4),
bản `base` tiếng Việt. Bản chép có lỗi nhận chữ; không coi là bản nghe chép
đã được con người xác nhận, không trích nguyên văn các từ bị sai.

Bằng chứng nằm tại `local/botvang3-m1/video-review/`: ảnh `at-XXs.jpg`,
`frame-XX.jpg`, `audio.wav`, `transcript-base.srt`, `extraction.json`.
Các mốc lời nói dưới đây là xấp xỉ theo bản chép, phải đối chiếu lại khi
khóa luật. Không có số lời/lỗ S3 nào được mở trong bước này.

## Danh sách được trình bày

| Mã | Nội dung | Khoảng giây | Bằng chứng và giới hạn |
|---|---|---:|---|
| V1 | Nến râu dài, thân ngắn (pin bar), hai hướng | 6–30 | Khung 8 giây ghi rõ hai loại. Ví dụ sau một đoạn giảm; chưa có tỷ lệ số cho thân/râu |
| V2 | Nến nhấn chìm (engulfing), hai hướng | 30–66 | Ví dụ khung 32/43 giây. Chưa chốt bao phủ thân hay toàn bộ biên độ, dung sai và yêu cầu khoảng trống |
| V3 | Nến nằm trong nến trước (inside bar) | 66–74 | Bản chép nhắc chờ thoát một hướng. Chưa chốt phá râu hay đóng nến vượt, cách xử lý phá cả hai phía |
| V4 | Nến thân rất nhỏ (doji) | 74–77 | Chỉ nói trạng thái lưỡng lự; không đủ điều kiện MUA/BÁN độc lập |
| V5 | Ba nến tăng liên tiếp (three white soldiers) | 77–96 | Bản chép nhắc chuỗi tăng và liên hệ khung lớn; chưa chốt độ dài thân/vị trí mở/đóng |
| V6 | Ba nến giảm liên tiếp (three black crows) | 77–96 | Đối xứng trong phần trình bày; chưa có luật quản lý riêng |

Các nhận định về lực mua/bán trong video là cách giải thích hình giá;
không chứng minh được khối lượng lệnh thật. Bot không được ghi đó là dữ
liệu dòng tiền đã đo.

Hình giới thiệu còn liệt kê: bearish/bullish engulfing, bearish/bullish
tweezers, dojis, evening star, hammer, inverted hammer, morning star,
shooting star, spinning tops, three black crows, three inside down,
three inside up và three white soldiers. Những mục chỉ nằm trên hình
giới thiệu **không tự trở thành setup được giao dịch**. Không đưa R1–R4
cũ hoặc năm mẫu 411 vào để lấp phần thiếu.

## Các điểm chưa được video xác định thành thuật toán

| Nội dung | Trạng thái cần chốt trước khi xem kết quả |
|---|---|
| Khung chính | Có hình H1 và M15; video không khóa một khung chạy bot |
| Hình học V1 | Tỷ lệ thân/râu/biên độ, râu còn lại, thân bằng 0 |
| Hình học V2 | Bao phủ thân hay râu; màu nến, bằng nhau và khoảng trống |
| Hình học V3 | Biên nến mẹ/con, nhiều nến con, hai hướng cùng đủ |
| Hình học V4 | Ngưỡng thân nhỏ; chỉ gắn nhãn hay phải có nến xác nhận sau |
| Hình học V5/V6 | Ba thân/đóng cửa tăng giảm như thế nào, râu và khoảng trống |
| Bối cảnh | Cách đo đoạn tăng/giảm trước mẫu; có bắt buộc vùng hay không |
| Điểm vào | Sau nến đóng hay chờ giá phá mức; dùng báo giá nào |
| Vô hiệu/hết hạn | Giá làm hỏng mẫu và số nến tối đa còn chờ |
| Dừng lỗ | Cực trị mẫu nào và khoảng đệm; không lấy SL S1 làm mặc định |
| Chốt/giữ theo sóng | Video chưa định nghĩa; không dùng H50/H70/2R của S1 làm luật video |

Mỗi số được đề xuất sau đây phải mang nhãn **giả định nghiên cứu**, có lý
do và mã băm khóa trước lần chạy. Không mô tả số đó là lời dạy của video.

## Điều đã khóa chung cho bước triển khai sau

- S3 chỉ quan sát, giỏ giả lập và thống kê riêng; không dựa vào lệnh S1.
- Mẫu chỉ biết sau khi tất cả nến cần thiết đã đóng. Hình nhiều nến không
  được gắn thời điểm biết vào nến đầu.
- Nếu chờ xác nhận hoặc phá mức: thời điểm biết ý định phải cập nhật tới
  mốc xác nhận thật. Không mua/bán tại giá đã xuất hiện trước mốc đó.
- Không tự chọn hướng có lãi khi một phút phá cả hai phía; cần báo giá
  thật, thiếu thì ghi thiếu/mơ hồ.
- MUA/BÁN, từng mẫu, từng khung và nhóm đối chứng phải báo riêng.
- Kiểm hình phải che phần tương lai; sửa cách nhận hình xong mới mở
  kết quả. Lần sửa sau kết quả là phiên bản nghiên cứu khác.

Đây mới là hồ sơ nguồn để chốt luật. **Chưa có triển khai S3 hoặc bằng
chứng rằng bất kỳ mẫu nào có lợi nhuận trên dữ liệu của dự án.**
