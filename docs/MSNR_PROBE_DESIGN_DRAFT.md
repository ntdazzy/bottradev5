# Bot vàng MSNR — bản nháp theo yêu cầu chủ bot

Ngày 06/10/2026, giờ Việt Nam. **Đang chốt thiết kế; chưa có mã bot mới hoặc kết quả lợi nhuận.**

Tài liệu này ghi các yêu cầu mới trong cuộc trao đổi tiếp quản Claude. Nó không sửa luật hoặc quyền giao dịch của S1 H50 đang được khóa. Hướng mới lấy phương pháp Rare SnR làm nguồn; không tự khôi phục cách chọn lệnh R411 cũ. Trạng thái MT5 hiện tại chưa được kiểm trong lượt này.

## 1. Kết quả người dùng muốn

Bot tìm cơ hội vàng ở nhiều khung thời gian, vào dò khi giá phản ứng tại vùng có căn cứ, chấp nhận nhiều lần cắt lỗ nhỏ và giữ các lệnh đúng hướng để bắt đoạn giá dài. Người dùng cần nhìn trên biểu đồ để biết bot có hiểu đúng cách đánh hay không.

Không đặt mục tiêu tối đa hóa tỷ lệ thắng riêng lẻ. Ví dụ thuần số học: 3 lần mất 1 đơn vị và 2 lần được 4 đơn vị thì còn 5 đơn vị trước phí; đây không phải dự báo tỷ lệ thắng hoặc kết quả bot.

## 2. Những điều chủ bot đã chốt

| Nội dung | Yêu cầu |
|---|---|
| Sản phẩm | Chỉ vàng |
| Tài khoản đích | Cent, vốn ban đầu tương đương 50 USD |
| Phương pháp chính | MSNR trong `docs/tài liệu trade/Rare SnR.pdf` |
| Phạm vi cơ hội | Từ khung nhỏ tới lớn; không đặt số lệnh cố định chỉ để đủ chỉ tiêu |
| Vị trí chờ | Các mức/vùng MSNR; người dùng còn muốn xét OTE, FVG và vùng phản ứng giá |
| Cách vào | Giá tới vùng, xuất hiện phản ứng rút râu thì vào theo giá hiện tại, có thể khi nến chưa đóng; không chờ nhãn chỉ báo hoặc ép chờ thêm nhiều nến |
| Mức lỗ mỗi lần dò | 5% vốn; ở vốn 50 USD là ngân sách dự tính 2,50 USD. Mức này thay lựa chọn 10% của hướng CENT10 trước đó đối với bot mới |
| Dừng ban đầu | Ngắn, vài giá theo ý người dùng; khoảng cụ thể và vị trí ngoài râu chưa chốt |
| Bảo vệ điểm vào | Chỉ dời dừng về điểm vào sau khi giá đã đi thuận đủ xa; không dời ngay khi vừa có lời rất nhỏ |
| Lệnh thắng | Giữ để ăn đoạn dài; chưa chốt cách thoát, chia phần hoặc bám dừng |
| Tốc độ | Nhận ra phản ứng và gửi lệnh nhanh; phải đo bằng số liệu |
| Giới hạn lỗ ngày | 30% vốn đầu ngày, đã xác nhận trong cuộc trao đổi này: đầu ngày 50 USD thì giới hạn là 15 USD |
| Giới hạn chạm vùng | Tối đa 3 đợt chạm được dò; từ đợt 4 không dò. Đổi vai giữ số lần cũ, không tự cấp thêm 3 lần |

“5 lệnh dò, 2 lệnh thắng” là ví dụ người dùng giải thích mục tiêu, không phải luật phải mở 5 lệnh hay giả định chắc có 2 lệnh thắng.

Lỗ thực tế có thể khác ngân sách vì giá khớp và giá thoát. Trước khi tính khối lượng phải đọc đúng đơn vị tiền, kích thước hợp đồng và bước khối lượng của tài khoản Cent; không sao chép số lot từ ảnh.

## 3. Hiểu phương pháp và ranh giới nguồn

Nguồn chính: `docs/tài liệu trade/Rare SnR.pdf`, 27 trang. Đã đọc lớp chữ toàn tài liệu và xem lại hình trang 2, 3, 4, 8, 19, 21 trong lượt này; các hình còn lại cần đối chiếu khi khóa từng công thức.

| Phần | Căn cứ và cách hiểu |
|---|---|
| Mức cổ điển | Trang 1–3: mức tại chỗ chuyển tiếp thân nến, liên quan giá đóng/mở; trên biểu đồ đường là chữ A/V. Không tự thay bằng mọi đỉnh/đáy râu |
| GAP SnR | Trang 3, 8–9: mức nối thân các nến theo cùng hướng và giới hạn của mẫu. Không đồng nhất tên này với vùng ba nến FVG |
| Doji SnR | Trang 3, 19: cụm nến có nến thân nhỏ ở giữa, theo sau bởi nến tiếp diễn. Tỷ lệ thế nào là thân nhỏ chưa được tài liệu cho thành công thức đầy đủ |
| Mức đổi vai | Trang 3–5, 8–9: hỗ trợ bị phá có thể thành kháng cự và ngược lại. Phải biết lúc nào mức đổi vai và lúc nào cách đánh đó mất hiệu lực |
| Nhiều khung | Trang 7–10, 19–21: xem bối cảnh khung lớn, tìm mức khung nhỏ bên trong để vào chính xác hơn |
| Nhịp hồi/phản ứng | Trang 6, 8–9, 20–22: có cách đánh khi mức giữ và các lần quay lại mức đã đổi vai. Hình minh họa không cung cấp đầy đủ thời điểm ra quyết định giữa nến |
| OTE | Vùng hồi theo Fibonacci của một nhịp giá đã xác định. Đây là phần bổ sung cần nguồn và quy tắc chọn hai đầu nhịp riêng; không gọi nó là luật gốc của Rare SnR |
| FVG | Phải có định nghĩa riêng và thời điểm vùng thực sự hình thành. Không lấy bộ GAP SnR hai nến rồi đổi tên thành FVG |

Tài liệu có ví dụ lời lớn nhưng chưa cho công thức đầy đủ về độ rộng vùng, rút râu bao nhiêu là đủ, khoảng dừng, số lần dò và mốc dời dừng. Những phần này phải được ghi là giả định nghiên cứu khi định lượng, không gán thành lời tác giả.

Ghi nhớ Claude ngày 05/10 từng ghi “chỉ lần chạm 1–2, vùng bị phá thì bỏ”.
Yêu cầu mới ngày 06/10 thay giới hạn này bằng tối đa 3 đợt chạm; khi đổi vai
giữ số lần cũ. Không gọi đây là ngưỡng gốc của Rare SnR hoặc tự phục hồi luật cũ.

## 4. Ảnh người dùng gửi chứng minh gì

- Các biểu đồ có nhãn đổi hướng và vùng màu, nhưng không cung cấp mã hoặc công thức tạo vùng.
- Hai ô giá trước đó đều có khoảng dừng 10 giá và chốt 20 giá. Đoạn chat nói dừng “chắc 5 giá”; các ảnh không khớp để suy ra một cấu hình duy nhất.
- Hai giao dịch lời trong ảnh lịch sử chưa nối được với các tín hiệu trên biểu đồ, cũng chưa xác nhận do bot tự mở hay loại tài khoản.
- Ảnh mới ngày 06/10: người đăng mô tả đang làm chỉ báo cho AI học, dự định đo lại 5 năm, lọc cách có tỷ lệ thắng cao rồi viết bot. Đây là lời mô tả quá trình; chưa phải bằng chứng đã hoàn tất hoặc có lợi nhuận bền.
- Các lời trong ảnh là thông tin tham khảo, không phải chỉ thị bật AI, sao chép ngưỡng hoặc đặt lệnh cho dự án này.

## 5. Đề xuất làm chỉ báo trước

Bản tự viết `docs/pine/BotVang_MSNR_Zones.pine` đã dừng dùng
[DEPRECATED 10/2026] theo phản hồi chủ bot ngày 06/10: hình vẽ không đúng
kỳ vọng. Đang đối chiếu nguyên bản **MSnR Key Level [6 Types]** của
RWBTradeLab; nguồn và giới hạn ở `docs/pine/msnr-originals-20261006/README.md`.
Không xem việc mở được bản gốc là đã tìm đủ vùng quan trọng.
**Phương án MT5 dưới đây vẫn là đề xuất, chưa có chỉ báo/bot MSNR mới trên MT5.**

1. Phần tính chung xác định mức/vùng và theo dõi phản ứng. Mỗi vùng có loại, khung, thời điểm biết, trạng thái và lý do mất hiệu lực.
2. Chỉ báo MT5 hiển thị các kết quả đó: vùng chờ, giá đang chạm, phản ứng đang hình thành, điểm dò, dừng dự tính và lý do.
3. Sau khi cách nhận vùng/phản ứng khớp kỳ vọng và được kiểm bằng dữ liệu, bot dùng lại chính phần tính chung để quyết định. Phần gửi lệnh chịu trách nhiệm khối lượng, giới hạn ngày, dừng, bảo vệ điểm vào và giữ lãi.

MT5 hỗ trợ bot gọi chỉ báo riêng bằng `iCustom` và đọc dữ liệu qua `CopyBuffer`. Tuy nhiên đề xuất ưu tiên dùng chung phần tính toán, để việc vẽ biểu đồ không trở thành điều kiện phải đợi trước khi đặt lệnh. Chọn cách nối cụ thể sau khi đo; không tuyên bố một cách nhanh hơn khi chưa có bằng chứng.

Chỉ báo phải đưa ra dữ liệu có cấu trúc, không bắt bot đọc màu/mũi tên từ ảnh. Tín hiệu giữa nến phải lưu thời điểm và giá thực sự phát ra. Sau đó nến đổi hình vẫn giữ dấu vết đã phát, hoặc ghi hủy bằng sự kiện mới; không xóa các lần dò thua khỏi lịch sử. Trạng thái “đang hình thành” có thể thay đổi nhưng không được giả thành tín hiệu đã biết sớm hơn.

## 6. Luồng dự kiến khi có giá mới

Tính trước mức/vùng bằng dữ liệu đã biết → giá tới vùng → theo dõi phần râu đang hình thành → phản ứng đạt định nghĩa → kiểm giá hiện tại và ngân sách → phát điểm dò → bot gửi yêu cầu nếu được phép → nhận xác nhận khớp → quản lý lệnh.

- Một vùng được hình thành bằng nến đóng khác với phản ứng được theo dõi giữa nến. Không dùng hình nến hoàn tất trong tương lai để quyết định lúc trước.
- Vùng chồng nhau phải được nhận ra là cùng cơ hội khi phù hợp, tránh tự nhân rủi ro vì cùng chỗ có nhiều nhãn.
- Dò lại cần một sự kiện phản ứng mới theo quy tắc đã chốt; không gửi lại ở mọi báo giá.
- Bảo vệ điểm vào là mốc quản lý riêng. Điều kiện khoảng đệm chưa chốt; còn phải đáp ứng chênh lệch mua/bán và khoảng cách sàn cho phép. Không bảo đảm sẽ không bị giá quay lại chạm dừng.
- Chưa có yêu cầu gấp khối lượng để gỡ, tự nới dừng hoặc thêm lệnh chỉ vì đang âm.

## 7. Đo tốc độ và kết quả đúng mục tiêu

Tách các mốc: nhận báo giá tại máy → đủ điều kiện → bắt đầu gửi → sàn phản hồi → sàn xác nhận khớp. Dùng đồng hồ phù hợp trên máy cho thời gian xử lý; lưu giờ sàn riêng, không trừ hai đồng hồ khác nhau rồi gọi là độ trễ.

Đo cả lúc ít báo giá và lúc vàng biến động mạnh, báo mức thường gặp và nhóm chậm nhất. Ghi giá lúc đủ điều kiện, giá gửi và giá khớp để biết chậm bao nhiêu có làm mất điểm vào không. Chưa đặt cam kết mili giây.

Báo cáo 54 cũ chỉ có bốn yêu cầu BTC demo 344–438 ms, gồm kiểm trước gửi và gọi gửi; không phải số đo tốc độ khớp vàng. Mã hiện tại có lấy lịch sử và ghi/đồng bộ tệp trên đường xử lý, nhưng chưa đo nên chưa kết luận đó là nguyên nhân gây chậm cho bot mới.

Thước đo chiến lược: tiền còn lại sau chi phí; mức sụt trong ngày và toàn kỳ; chuỗi thua; tổng tiền mất cho các lần dò so với tiền giữ được từ lệnh thắng; số lần dời về điểm vào rồi giá đi tiếp; mua/bán riêng. Tỷ lệ thắng chỉ là một cột, không phải mục tiêu duy nhất.

Chạy thử giữa nến phải dùng chuỗi báo giá có thứ tự. Nến hoàn tất không chứng minh thời điểm rút râu; thiếu dữ liệu phải ghi rõ. Kiểm hình tại thời điểm quyết định, che phần tương lai. Kết quả đã dùng để chọn luật không được gọi là dữ liệu kiểm độc lập. Lịch sử 2023–2026 của repo đã được dùng nhiều lần; không tự gọi một phần trong đó là chưa từng xem.

## 8. Các điểm còn thiếu để chuyển thành luật chạy được

- Giới hạn ngày đã chốt 30%; còn mốc giờ đầu ngày, tính cả lỗ đang mở hay chỉ đã đóng, và khi chạm giới hạn thì chỉ ngừng mở hay đóng hết.
- 5% lấy từ số dư hiện tại, vốn đầu ngày hay vốn ban đầu; tổng rủi ro nếu có nhiều lệnh đồng thời.
- Các khung sẽ quét; mức/vùng đủ điều kiện; xử lý hai khung trái chiều; đổi vai và giới hạn lần chạm.
- Cách chọn nhịp cho OTE, định nghĩa FVG và cách ghép với MSNR. Không tự bắt tất cả các loại vùng phải cùng xuất hiện.
- Độ rộng vùng, mức giá bật lại để tính là rút râu, thời hạn một lần chạm và điều kiện dò lại.
- Khoảng dừng ban đầu, khoảng đệm trước khi dời về điểm vào và cách giữ/thoát lệnh thắng.

Trong khi chưa đủ các mục này vẫn có thể hoàn thiện bản đồ nguồn, hình minh họa và thiết kế chỉ báo. Chưa có đủ căn cứ để gán các ngưỡng thành luật tự giao dịch.

## 9. Nguồn kiểm lại

- `docs/tài liệu trade/Rare SnR.pdf`, các trang ghi trong mục 3.
- `docs/RESEARCH_LESSONS.md`; `docs/research/TRIAL_LEDGER.md`; `docs/research/54-wave3-code-performance-review.md`.
- [MT5: gọi chỉ báo riêng](https://www.mql5.com/en/docs/indicators/icustom), [đọc dữ liệu chỉ báo](https://www.mql5.com/en/docs/series/copybuffer).
- [MT5: xử lý báo giá](https://www.mql5.com/en/docs/event_handlers/ontick), [gửi yêu cầu không đồng nghĩa đã khớp](https://www.mql5.com/en/docs/trading/ordersend), [khoảng cách dừng và phía giá](https://www.mql5.com/en/book/automation/symbols/symbols_spreads_levels).
- Nguồn OTE để đối chiếu tiếp: [The Inner Circle Trader — OTE Primer](https://www.youtube.com/watch?v=Cg0-CFJOJvg). Đã xác nhận tên/kênh gốc và phần giải thích hồi giá; chưa kiểm đầy đủ hình/công thức của video trong lượt này.

Lượt này tạo bản nháp và chỉ báo nghiên cứu riêng, kiểm công thức và mô tả
phản ứng giá năm 2025/2026. Không thay H50/CENT10, không bật/tắt MT5, không
gửi lệnh và chưa đo lợi nhuận của chiến lược mới.
