# Wave3 Bot — MASTER SPEC

Status: **Setup 1 H50 / P0 — DEMO FORWARD VALIDATION**.
Baseline demo được chủ dự án chốt ngày 05/10/2026:
**`WAVE3-SETUP1-DEMO-4-H50` / EA 1.03**.
H50 là bản chuẩn thu mẫu mới; H70 chỉ giữ làm đối chứng lịch sử.
**Dừng tối ưu S1 lúc này:** không đổi tín hiệu, điểm vào, dừng lỗ hoặc
quản lý để cải thiện các lệnh vừa xuất hiện. Tiếp tục thu mẫu riêng MUA/BÁN.
Ngày khóa đối chứng H70: **2026-10-03** (Asia/Saigon).
Cập nhật theo yêu cầu chủ dự án: **2026-10-05**, chuyển sang chốt 50% / giữ 50%.
Hướng chính: E3 + M4 + dừng cấu trúc + H50/P0. Không tối ưu lại tín hiệu.
Mục tiêu: bot XAUUSDm bắt nhịp tiếp diễn từ sóng 3 trở đi bằng cấu trúc giá causal, không nhìn tương lai.

## 1. Mục tiêu nghiệp vụ
- BUY khi cấu trúc cho thấy đáy sau cao hơn đáy trước và phía đối diện cũng xác nhận tăng.
- SELL khi đỉnh sau thấp hơn đỉnh trước và phía đối diện cũng xác nhận giảm.
- Tập trung bắt phần tiếp diễn sau sóng 2, không cố bắt đáy/đỉnh tuyệt đối.
- Có thể giữ lệnh dài nếu cấu trúc tiếp tục khỏe; không ép TP cố định theo số R.
- DCA chỉ là nhánh nghiên cứu, không phải mặc định.

## 2. Baseline demo S1 đang được khóa
- Symbol chính: XAUUSDm.
- Signal timeframe: M5.
- Pivot: n=3; pivot chỉ tồn tại sau khi 3 nến bên phải đóng.
- BUY Family B: higher low + higher high liên quan (HL + HH).
- SELL Family B: lower high + lower low liên quan (LH + LL).
- Entry: M1 tradable đầu tiên tại/sau `known_time` của signal.
- SL: ngoài pivot cùng phía trước đó + buffer 0.10 ATR14 M5.
- Một basket XAU hoạt động tại một thời điểm.
- Timeout: 24 giờ thực.

## 3. M4 gate đang khóa
Tất cả điều kiện tính trên dữ liệu đã đóng tại `known_time`:
- RSI14 theo hướng >= 65.
- SELL tương đương RSI gốc <=35; BUY RSI gốc >=65.
- EMA: BUY `close > EMA20 > EMA50`; SELL đối xứng.
- Bollinger %B theo hướng >= 0.80.
- Bollinger(20,2) width / ATR14 >= 4.50.
- SELL directional %B >=0,80 tương đương %B gốc <=0,20.

Không được thay ngưỡng trong candidate này chỉ để làm kết quả đẹp hơn.
## 4. Quản lý lệnh
- Quản lý hiện hành H50: chốt 50% ở +2R, giữ 50% theo sóng.
- Tổng lot do phần tính rủi ro xác định. Làm tròn XUỐNG thành số chẵn bước
  lot của sàn để chia đôi chính xác. Không tăng lot để ép chia.
- Tổng sau làm tròn phải >=0,02; mỗi nửa phải hợp lệ theo mức tối thiểu và
  bước lot của sàn. Không đạt thì bỏ lệnh.
- Với bước 0,01: 0,02→0,01/0,01; 0,03→0,02→0,01/0,01;
  0,04→0,02/0,02; 0,05→0,04→0,02/0,02; 0,06→0,03/0,03.
- Khối lượng ĐÃ KHỚP bị lẻ do khớp thiếu không được tự ghi giảm như chưa
  từng khớp; tiếp tục nhánh đóng bảo vệ, ghi đúng bằng chứng và tiền lời/lỗ.
- Runner bám cấu trúc M5 được xác nhận sau entry.
- Pivot runner phải **hình thành sau giá khớp mô phỏng**, đồng thời được xác nhận **sau thời điểm đạt +2R**. Hai điều kiện đều nghiêm ngặt (`>`).
- Không dùng TP 5R/8R/10R cố định làm luật production.
- R chỉ là đơn vị đo rủi ro/kết quả.
- Stop runner chỉ được siết theo hướng có lợi, không nới ngược.
- Có thể nghiên cứu M15/M30/H1 xác nhận thêm để giữ sóng dài hơn, nhưng phải causal.
- Không thêm luật giữ sóng mới trong bản freeze này. Timeout = thời điểm khớp thực (mili giây) + 86.400 giây; dùng báo giá đầu tiên tới/sau hạn.
- Thứ tự trên một báo giá: dừng hiện có → chốt phần +2R → đóng phần còn lại nếu hết hạn. Không cập nhật dừng từ pivot mới tại/sau hạn.
- Mô phỏng H50 ghi 50% tại đúng +2R, tức +1R cho toàn nhóm; giữ 50% tới
  khi phần giữ theo sóng đóng. Thực thi demo ghi giá khớp thật, phí và trượt
  giá riêng. Dừng bị xuyên mức dùng giá thực có thể khớp.
- `wave3_clean_engine.py` và dữ liệu lịch sử H70 vẫn là đối chứng lưu nguyên;
  không gọi kết quả H70 là kết quả H50. So sánh và kiểm chuyển đổi ở báo cáo 57.

## 5. DCA
- Core hiện tại = D0, không DCA.
- D2/D3 lịch sử làm kết quả xấu hơn; khi các leg sâu đều fill thì xác suất stop tăng mạnh.
- Diễn giải hiện tại: pullback sâu thường là dấu hiệu cấu trúc đang hỏng, không phải cơ hội bình quân giá mặc định.
- Nếu nghiên cứu DCA tiếp: chỉ tối đa 1 add nông, phải có setup mới độc lập cùng chiều, giá tốt hơn, tổng risk vẫn bị chặn.
- Tuyệt đối không martingale và không add chỉ vì lệnh đang âm.

## 6. Causality — luật tuyệt đối
- Mọi dữ liệu quyết định tại T phải có `known_at <= T`.
- Không dùng pivot trước khi đủ nến bên phải.
- Không dùng OHLC cuối của nến HTF/M5 đang chạy.
- Không dùng ATR, RSI, EMA, Bollinger của nến chưa đóng.
- Nếu cùng bar có SL và TP mà không biết thứ tự, dùng tick; thiếu tick phải ghi `MISSING/AMBIGUOUS`, không chọn kết quả có lợi.
- Prefix test: chạy dữ liệu tới T phải cho cùng signal/indicator/state như full-run cắt tại T.
- Không retune sau từng lệnh forward.

## 7. Execution model
- BUY market khớp Ask; thoát theo Bid.
- SELL market khớp Bid; thoát theo Ask.
- Spread lấy đúng tại thời điểm khớp, không lấy dữ liệu sau quyết định.
- Tester cuối phải có delay/slippage stress.
- Tick verifier phải báo thiếu tick, không silent fallback sang OHLC.
## 8. Kết quả hiện tại — chỉ để định hướng
ĐỐI CHỨNG H70: WAVE3-CLEAN / E3 / P0 từ vòng 43, được MQL5 tái tạo ở vòng 50
(M1 là xấp xỉ lịch sử; xem báo cáo 50 để biết kiểm chứng):
- 2023: +0.0084R/trade.
- 2024: +0.2056R/trade.
- 2025: +0.0983R/lệnh.
- 2026 tới 29/09: +0.2101R/lệnh.
- Gộp: 685 lệnh, +85.3225R, +0.1246R/lệnh; mức giảm lớn nhất 17.2837R.
- BUY: 371 lệnh, +0.1998R/lệnh. SELL: 314 lệnh, +0.0356R/lệnh; SELL năm 2025 âm.
- Báo giá thật 2026, tách riêng: 140 lệnh, +29.1857R, +0.2085R/lệnh;
  BUY +0.0798R/lệnh, SELL +0.3528R/lệnh. Không trộn với bảng M1.

Các con số trên là nghiên cứu cùng mẫu lịch sử, chưa phải bằng chứng độc lập về lợi thế.
Cross-asset BTC với nguyên ngưỡng XAU không chuyển giao tốt: kết quả âm nhẹ.
Micro-holdout XAU 30/09–02/10 mới có quá ít mẫu; lệnh unseen tradable đầu tiên bị -1R.
Trạng thái đúng: `PROMISING_BUT_NOT_INDEPENDENTLY_PROVEN`.

## 9. Việc Codex phải làm tiếp
1. Giữ tín hiệu E3/M4 đúng nguồn tham chiếu; H70 giữ riêng làm đối chứng.
2. Bản demo hiện hành `WAVE3-SETUP1-DEMO-4-H50`, EA 1.03, đã qua kiểm
   rủi ro/chốt phần/khôi phục và kiểm trực tiếp máy chủ theo yêu cầu người dùng.
3. Thu mẫu mới trong phiên H50 riêng; không trộn với demo H70 hoặc ca kiểm BTC.
4. Giữ kiểm không lặp tín hiệu/yêu cầu, chỉ dùng nến đã biết, 24 giờ thực.
5. Báo MUA/BÁN riêng. Không retune theo từng lệnh hoặc coi mẫu nhỏ là lợi thế.
6. Mở lại bằng `scripts/start-wave3-demo.ps1`; xem báo cáo 57 và CODEX_HANDOFF.

## 10. No-go
- Không dùng lookahead/repaint.
- Không grid-search tiếp để cứu candidate đang âm.
- Không biến diagnostic thành rule production khi chưa khóa trước.
- Không DCA sâu.
- Không tự bật live/demo.
- Không xóa dữ liệu gốc hay script nghiên cứu cần tái lập.
- Không tuyên bố profitable/validated chỉ vì một backtest đẹp.

## 11. Các nhánh đã chốt không dùng trong Setup 1

- Không E1/E2, không vào từng phần E2→E3.
- Giữ P0 theo vòng 47: không dời hòa vốn ở +1R, không khóa +0,25R, không chốt 25% tại +1R.
- Không lọc B2 hồi giá (vòng 48: `WEAK_DIAGNOSTIC_ONLY`).
- Không lọc V2 hoạt động nến phá (vòng 49: `PROMISING_CANDIDATE_FOR_FORWARD_VALIDATION`, chỉ theo dõi mới).
- Không thêm Setup 2, pin bar, AI, Telegram, bảng điều khiển lớn hoặc DCA.

Các giới hạn mục này áp dụng cho **S1**. Kế hoạch ba chiến lược nằm tại
`BOTVANG_3_STRATEGY_MASTER_SPEC.md` và bảng mốc M1–M8 ở báo cáo M0.
S2/S3 chỉ là nhánh quan sát riêng; không được sửa hoặc gửi lệnh qua S1.

## 12. Hai nhãn chỉ để ghi nhận

- BUY_PULLBACK_B2: `(H2-L2)/(H2-H1)` trong `[0,50;1,00)`. Giữ cách xác định hợp lệ của vòng 46/48; số không hợp lệ ghi lý do, nhãn false. Không loại tín hiệu.
- BUY_BREAKOUT_VOLUME_V2: tick_volume bar M5 phá / trung bình 20 bar M5 trước nó trong `[0,75;1,25)`. Giữ đúng cách chọn nến phá vòng 46/49; không dùng số báo giá thô thay tick_volume bar, không lấy volume tương lai. Không loại tín hiệu.
- SELL không áp hai nhãn BUY này. Cả mua/bán vẫn có cùng luật chọn một nhóm vị thế toàn cục.

## 13. Hợp đồng quan sát gốc và lưu dữ liệu

- Trong lõi quan sát, `OBSERVE_ONLY=true` vẫn là hằng; nó không gửi lệnh.
  Phần `Wave3Demo/` riêng chỉ gửi khi tài khoản demo và có bằng chứng kiểm
  đúng bản. Bản H50 đã được áp dụng theo yêu cầu đổi cơ chế của chủ dự án.
- Log CSV có mã tín hiệu/sự kiện duy nhất; thời gian epoch UTC và chữ UTC; ghi cấu trúc, chỉ báo, từng điều kiện, quote, giá mô phỏng, lý do loại và kết quả.
- `state.json` lưu phiên bản luật, điểm bắt đầu thu, tiến độ đọc dữ liệu và trạng thái nhóm vị thế. Báo giá được ghi trước quyết định; JSON cập nhật mỗi phút có báo giá, khi có sự kiện nhật ký và khi đóng EA. Khi khởi động lại, đọc phần báo giá đã lưu để tái tạo trạng thái và kiểm dấu vết đối chiếu; log chống ghi trùng.
- Mất/không đủ dữ liệu phải được ghi rõ; không tự suy giá khớp trong đoạn thiếu. Hai trường hợp dừng/chốt cùng M1 không rõ thứ tự ghi AMBIGUOUS; không chọn kết quả đẹp.
- M1 chỉ là mô phỏng lịch sử xấp xỉ. Luồng mới dùng Bid/Ask đang có tại thời điểm quyết định; không lấy spread hoàn tất cả phút làm thông tin đầu phút.
- Lần bắt đầu một phiên thu mới phải ghi mốc rõ ràng; dữ liệu dùng khởi tạo chỉ báo không được giả thành tín hiệu mới vừa quan sát.
- Không commit/push hoặc bật giao dịch demo/thật khi chưa có yêu cầu riêng.
