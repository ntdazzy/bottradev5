# Research Lessons — bắt buộc đọc trước khi sửa bot

## 1. Bài học lớn từ R411
R411 từng cho backtest rất đẹp nhưng audit phát hiện dữ liệu tương lai bị dùng trong cờ vùng, roadblock và ATR.
Khi sửa về causal, lõi M15 âm cả 4 năm và tick 2026 cũng âm.
Kết luận: tuyệt đối không tin kết quả nếu chưa audit `known_at`, prefix và intrabar order.

## 2. Các lỗi đã từng xảy ra
- Dùng nến HTF đang chạy như đã đóng.
- Dùng giờ mở thay cho giờ biết thật.
- ATR của nến đang chạy.
- Spread lấy từ phần tương lai của nến.
- Pivot cùng bar xử lý theo thứ tự cố định thay vì dùng M1/tick.
- DCA kiểm trạng thái lệnh bằng dữ liệu sau thời điểm add.
- Risk window chứa outcome của chính setup hiện tại.
- Test prefix có lỗi nhưng script vẫn exit code 0.

Codex phải xem những lỗi trên là regression blockers.

## 3. Bài học từ Wave3
- Cấu trúc Family B tốt hơn Family A thô.
- Raw Family B gần hòa vốn/âm nhẹ; lợi thế chỉ xuất hiện sau M4 gate.
- RSI/EMA/Bollinger ở đây là bộ lọc đã khám phá từ lịch sử, không phải chân lý phổ quát.
- BUY XAU mạnh hơn SELL đáng kể.
- DCA sâu làm xấu kết quả.
- Runner từ đầu không tốt; runner chỉ đáng thử sau khi lệnh đã đi thuận.
- Một basket tại một thời điểm giúp tránh chồng tín hiệu và phản ánh execution thực tế hơn.

## 4. Trick / nguyên tắc nghiên cứu
- Khóa định nghĩa trước khi mở outcome mới.
- Mỗi vòng nghiên cứu mới phải ghi definition lock + hash.
- Luôn có bảng theo năm, BUY/SELL, số lệnh, expectancy, DD.
- Backtest đẹp nhưng không chuyển sang asset khác là cảnh báo overfit.
- Unseen sample nhỏ không đủ kết luận; chỉ dùng để chống tự tin quá mức.
- Không thay threshold sau mỗi trade thua.
