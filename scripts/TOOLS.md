# Công cụ của dự án BotVang

Đọc file này trước khi gõ lệnh mới. Có công cụ phù hợp thì dùng công cụ đó.

Danh mục này mô tả công cụ đang có. Nguồn luật hiện hành là `docs/WAVE3_MASTER_SPEC.md`
và các yêu cầu sửa cơ học được khóa tại `docs/research/43-wave3-clean-lock.json`.
Các mục SCP/R411 bên dưới chỉ giữ để truy vết; không dùng làm luật Wave3.

## Dự án dịch ngược đã chuyển, 21/10/2026

Mã, công cụ và bằng chứng dịch ngược hiện nằm ở dự án riêng
`C:\Users\NTD\Desktop\Bot Market Demo`. Mở `README.md` ở đó; hướng dẫn
công cụ ở `dich-nguoc/tools/README.md`. Hai script đọc/chụp EX5 cũ đã được
chuyển khỏi `scripts/` của BotTradeEA. Không chép nguồn BotVang vào dự án mới.

## Dời Dừng Và Chốt Một Phần, Lượt144

- `PortfolioProtectedDemo` biên dịch riêng bản1.03, có phần Giữ tiền lời
  trong thuộc tính EA. Mặc định1R dời dừng về giá khớp và chốt50%; chọn
  0/30/50/70%. Làm tròn phần chốt xuống, không tăng lot. 0,01không chia
  được;0,03chốt50% thành0,01, giữ0,02. Nguồn không có dừng giá thì không
  tự tạoR. `PortfolioMultiDemo`1.02 vẫn giữ bộ nhớ12601; bản mới dùng
  bộ nhớ14401/khoportfolio144riêng, chưa được công cụ bật demo chấp nhận.
- Build bằng `build.ps1` trong `local/author-portfolio-20261011/compile-terminal`
  và MetaEditor riêng như126. Thêm `run-author-portfolio-check.ps1 -Mode
  Protection -RunName <mới>`:94ca sàn giả/lưu trạng thái/hình, không gửi lệnh.
- `run-author-demo-tester.ps1 -Portfolio -Protection144 -Lot 0.03 -Deposit
  800 -RunName <mới> -From 2026.05.15 -To 2026.05.19`: chỉ máy thử vàng trong
  phạm vi5–6cũ. `verify-author-profit-execution.py <run> [--full-run <dài>]`
  kiểm dời dừng/chốt0,03xuống0,02và bỏ tương lai. Không phải bật demo.
- `measure-author-profit-protection.py --run portfolio144_<mới>`:80bản so
  gốc/dời dừng/chốt30/50/70trên hai kỳ đã xem; giữ nguyên toàn bộ điểm vào.
  `test-author-profit-protection.py`:8ca giá/thứ tự/bước lot. Đọc khóa144;
  không chọn tỷ lệ thắng nhất rồi tự áp dụng. `prepare-author-protection-telegram.py
  --run <tiền>` tạo2tin từ bản đã kiểm, gửi bằng công cụ Telegram hiện hành.

## Đường Giá Lệnh Demo, Lượt145

- `run-author-demo-terminal.ps1 -Portfolio -RecoveryInstance -Asset Btc
  -Mode PriceAudit -RunName <mới> -ConfirmedAccountLast4 6616
  -ConfirmedAccountKey <mã liên kết đã đọc> -Symbol BTCUSD`: chỉ đọc,
  tắt gửi lệnh; dùng `AuthorPortfolioExecutionAudit` với `InpPricePath=true`.
  Xuất giá mua/bán48giờ gần nhất theo từng giờ, lệnh còn mở, nến đóng,
  giao dịch và thông số. Không xin tháng7, không mở lại EA đang dừng.
- `audit-author-price-path.py --price-run <PriceAudit> --probe-run <Probe>
  --run <mới>`: ghép nhật ký với sàn, đo đường giá từng vị thế đóng, tách
  vị thế còn mở; xem khóa145. Cần Matplotlib cho hình, phụ thuộc đồ thị
  cục bộ ở `local/author-portfolio-20261011/analysis-libs`; đặt `PYTHONPATH`
  trỏ rõ thư mục đó khi chạy. Không thay NumPy đã kiểm. `test-author-price-path.py`
  kiểm7ca giá mua/bán, nến chưa đóng, giá sau thoát, thời gian trùng và nhiễu.
- `check-author-current-day-sources.py prepare --run portfolio145_<mới>
  --snapshot <events-snapshot.csv> --snapshot-sha256 <đã kiểm>` dùng chính
  phần tính/đối chiếu140với tệp chụp mới được khóa rõ; bắt buộc các tệp
  tính tín hiệu vẫn khớp nguồn1.02đã chạy. Sau đó `SourceAudit` như140,
  cùngtên và chỉ đọc; `verify --run <tên>` kiểm đủ tám nguồn và dấu mới.
  Không dùng mã gửi lệnh mới thay cho mã tính tín hiệu đang đối chiếu.
- `prepare-author-price-path-telegram.py --run <đường giá đã kiểm>
  --source-run <nguồn đã kiểm> --gold-probe <lượt đọc vàng>` chuẩn bị
  tin demo riêng, không gọi tiền mô phỏng là tiền thật hoặc tự tạo tỷ lệ
  thắng cho vàng chưa có lệnh. Gửi đúng thư mụcoutbox/demo145đã xem mẫu.
- `render-author-demo-trades.py --diagnosis <bản đường giá đã kiểm>
  --run <mới>` tạo hình cho TẤT CẢ lệnh đóng, cả thắng và thua, cùng
  bảng `CAC_LENH_DA_DONG.md` để mở từng hình; tách lệnh mở. Chỉ vẽ lại
  số đã kiểm, không tính tiền hoặc chọn riêng vài lệnh đẹp. Dùng thư viện
  Matplotlib cục bộ như phần đường giá ở trên.

## Biểu Đồ Liên Tục, Lượt147

- Yêu cầu12/10 được sửa thành xem cả giá trước khi bot chạy đến mới nhất.
  Đọc `147-full-chart-scope.md`. Chỉ đọc, không đổi/bật EA. Tháng7vẫn
  khóa khi chưa có đồng ý riêng; hiện lịch sử từ01/08. Không gọi đó là
  toàn bộ lịch sử sàn từ trước mọi năm.
- Build `Scripts/BotVang/AuthorPortfolioChartExport.mq5` bằng `build.ps1`
  trong compile-terminal riêng như126. `run-author-demo-terminal.ps1
  -Portfolio -RecoveryInstance -Asset Btc -Mode ChartAudit -RunName <mới>
  -ConfirmedAccountLast4 6616 -ConfirmedAccountKey <đã đọc> -Symbol BTCUSD`
  đọc nến một phút/một giờ trực tiếp, ghi phạm vi/số nến, giao dịch tắt.
  Cấu hình MaxBars600000 chỉ ở bản MT5 đọc riêng, không sửa EA đang chạy.
  Không dùng `-ChartIncludeJuly2026` nếu người dùng chưa cho phép hiển thị.
- Sau ChartAudit, chạy PriceAudit như145 để cập nhật giá mua/bán/lệnh.
  Chờ đúngPID tự đóng và cómeta complete. Không khởi động lại bot.
- `extend-author-trade-review.py --base-run portfolio146_review_v3
  --chart-run <ChartAudit> --price-run <PriceAudit> --run <mới>` ghép
  nến dài và giá mới với hồ sơ đã kiểm. So toàn bộ đoạn giá trùng, nến
  trùng, giao dịch và tiền; lưu bản chụp nhật ký. Từ chối bỏ sót dấu khớp
  mới chưa qua đối chiếu nguồn. Không tự coi lệnh mở cũ vẫn còn mở.
- Server nhận thêm `/api/chart`: toàn bộ nến/giá/dấu lệnh trong hồ sơ;
  `/api/trade/<id>` vẫn giữ đoạn nhỏ để xem riêng. Trang mặc định toàn
  biểu đồ, có chọn ngày, tới cuối và chọn xem quanh lệnh. Không làm giả
  đường giá trong nến ở giai đoạn chỉ có nến đã đóng.
- `benchmark-author-trade-review.mjs <archive.json> <kết quả mới.json>`
  đo tính khung hình trước/sau; không ghi đè hồ sơ. Kiểm giá/nến bằng
  `test-author-trade-review.mjs`, HTTP thật bằng `test-author-trade-review.py`,
  giao diện thật bằng `test-author-trade-review-ui.mjs` như146.
- Bản đang dùng `portfolio147_review_v3`, khởi chạy bằng
  `start-author-trade-review.ps1 -Run portfolio147_review_v3 -Port 8766`.
  104.733nến từ01/08đến01:17ngày13/10; không phải toàn bộ lịch sử
  sàn hoặc giá trực tiếp. Kiểm cuối:10ca tính/1.160đoạn cắt/7caHTTP/
  13nhómEdge. Đọc kết quả147trước khi mở rộng phạm vi dữ liệu.

## Trang Xem Lại Lệnh, Lượt146

- Theo yêu cầu12/10, `dashboard/trade-review/` là trang CHỈ XEM, không
  phải trang điều khiển EA đã bỏ ở133. Không có chức năng đặt/đóng lệnh.
  Dùng hồ sơ145 đã kiểm, giữ16lệnh đóng/1lệnh còn mở theo lần lưu15:30.
- Phụ thuộc cục bộ, không cần mạng khi xem: chạy `npm install --prefix
  local/author-portfolio-20261011/trade-review-vendor --save-exact
  --ignore-scripts --no-audit --no-fund lightweight-charts@5.2.1 lucide@1.55.0`.
  Giấy phép đi kèm gói; trang giữ tên/liên kết TradingView.
- `prepare-author-trade-review.py --diagnosis portfolio145_diagnosis_v4
  --run <mới>`: kiểm mã băm, dùng bản chụp nhật ký thay file đang tăng;
  ghép đúng giao dịch sàn, nến và mọi giá mua/bán. Không sửa dữ liệu cũ.
- `powershell -NoProfile -File scripts/start-author-trade-review.ps1
  -Run portfolio146_review_v3 -Port 8766`: mở server ẩn chỉ tại127.0.0.1.
  Nếu cổng bận, chọn cổng khác. Đầu ra là PID/URL; không mở MT5 hoặc EA.
- `test-author-trade-review.py --url http://127.0.0.1:8766 --run
  portfolio146_review_v3`:6ca HTTP thật, toàn bộ17hồ sơ/giá/tiền, chặn
  sửa, đường dẫn tùy ý và nơi gọi ngoài máy. `test-author-trade-review.mjs
  local/author-portfolio-20261011/portfolio146_review_v3/archive.json`:
  8ca tính và1.088đoạn cắt dữ liệu phía sau.
- `node scripts/test-author-trade-review-ui.mjs http://127.0.0.1:8766
  <lượt ảnh mới>`: Edge có cửa sổ, kiểm các nút/tốc độ,17lệnh, lỗi mạng,
  trạng thái tải/trống, máy tính và điện thoại. Dùng Node/Playwright/Sharp
  đã có trong runtime Codex. Báo cáo/hình chỉ ởlocal, không đưa dữ liệu lên mạng.
- x1 chạy theo thời gian thật; x2/x5/x10 tăng đúng tốc độ đồng hồ. Nhảy
  từng nến hoặc kéo thanh để xem nhanh. Nến một phút đóng từMT5; nến
  đang chạy chỉ dùng giá đã tới; nến lớn ghép từ một phút, có ghi rõ.
  Tiền đóng lấy từ sàn; tiền đang chạy tính lại, không gọi là số dư mới.
  Vàng chưa có hồ sơ tương ứng thì báo trống. Chi tiết/giới hạn ở146.

## Telegram — Báo Kết Quả Sau Mỗi Chỉ Báo

Theo yêu cầu 09/10/2026; hướng dẫn và giới hạn ở
`docs/research/102-telegram-research-notifications.md`. Chỉ gửi báo cáo, không
gửi lệnh giao dịch. Đã cấu hình mã hóa, gửi/đổi mẫu thật thành công ngày
09/10/2026; lịch dự phòng đã tắt ngày 10/10/2026 theo yêu cầu, không báo
lại các tin đã xác nhận. Gửi trực tiếp sau mỗi bản đã kiểm vẫn giữ nguyên.

- `scripts/prepare-research-telegram.py --summary <summary.json> --audit
  <independent-money-verification.json> --name "<tên chỉ báo>" [--indicator
  <id nguồn>]`: đọc định dạng các lượt 97/98/99/101/103/104/105/107/108/109/111/112/113/115/117/118/120 cùng thời gian/vốn đã khóa;
  kiểm toàn bộ mã băm, lựa chọn trước tháng 6, số tiền và số lệnh, tạo hai
  tin riêng BTC/vàng trong `local/research-telegram/outbox`. Không gọi mạng.
  Các lượt nhiều nguồn cần `--indicator`, ví dụ `supertrend`, `rsi-failure`,
  `false-breakout`, `rubber-band`. Không tự lấy bản thắng tháng 6 để gửi.
- `powershell -NoProfile -File scripts/research-telegram.ps1 -Mode Preview`:
  xem đúng nội dung sắp gửi, kiểm bằng chứng lần nữa, chưa gửi thật.
- `-Mode Setup`: người dùng nhập ẩn mã bot và nơi nhận trên máy, xác nhận
  tên bot/nơi nhận; lưu cả hai được Windows mã hóa trong `local/`. Không
  truyền mã bí mật qua tham số dòng lệnh/chat. Không ghi đè cấu hình cũ.
- `-Mode Check`: kiểm kết nối/đúng bot và nơi nhận, không gửi tin.
  `-Mode Send`: gửi các báo cáo đã chuẩn bị, chỉ ghi `SENT` khi Telegram
  xác nhận đúng nơi nhận và mã tin. Bản đã gửi không gửi lại; sau lỗi chưa
  rõ đã nhận chưa thì dừng để kiểm, không tự thử lại gây trùng.
- `-Mode Update -UpdateReport <bản mới> -PreviousReport <bản cũ đã gửi>`:
  chỉ đổi hình thức hai tin cũ bằng `editMessageText`, không gửi thêm tin.
  Bắt buộc giữ cùng chỉ báo, mã băm kết quả/kiểm/lựa chọn và thứ tự BTC/vàng;
  cần biên nhận cũ, chỉ nhận khi Telegram xác nhận đúng mã tin đã sửa.
  Mẫu mới là bảng có khung/icon, tối đa 15 dòng mỗi mã; không đổi số đo.
  Theo yêu cầu10/10 thêm hàng đánh giá từng khung ở bảng; nhãn dựa trên
  tiền, mức sụt/vốn và hai kỳ đã đo theo báo cáo102, không thêm lọc lệnh.
  Tin có chữ/định dạng giống hệt dùng lại xác nhận đã nhận của tin cũ,
  không gọi sửa/gửi lại. Nếu đã có biên nhận chưa rõ cho đúng nội dung
  không đổi, lưu bản cũ trước khi dùng xác nhận cũ; nội dung thay đổi
  chưa rõ nhận vẫn bị chặn, không tự gửi lại. Có ca kiểm riêng hành vi này.
- `python -B -X utf8 scripts/test-prepare-research-telegram.py`: kiểm số
  thắng/thua/hòa, loại lệnh mở khỏi tỷ lệ thắng, giữ kết quả âm, kỳ đo,
  tiền còn mở, chặn bằng chứng sai/đã thay đổi. Có ca đọc kết quả thật 101.
- `powershell -NoProfile -File scripts/test-research-telegram.ps1`: kiểm
  mã hóa, không lộ mã khi lỗi, không gửi trùng và không tự gửi lại khi
  chưa rõ kết quả. Mọi gọi mạng là giả; không phải kiểm nhận tin thực tế.

Sau mỗi chỉ báo hoàn tất: chuẩn bị, xem mẫu, rồi `-Mode Send` nếu đã có
cấu hình. Thiếu cấu hình thì giữ báo cáo chờ và nói rõ chưa gửi. Lịch
heartbeat `g-i-k-t-qu-ch-b-o-qua-telegram` chỉ gửi phần chờ, không tự nghiên
cứu; hiện PAUSED theo yêu cầu 10/10/2026. Không tự bật lại hoặc sửa tệp lịch bằng
tay hoặc đặt thêm lịch trùng. Bộ hiện tại chỉ nhận định dạng đã kiểm trên;
định dạng/thời gian khác phải được kiểm riêng, không đoán hoặc ép thành đạt.

## Hai Bản Ghi Tín Hiệu Tác Giả, Lượt122

- `ResearchGoldObserver`/`ResearchBtcObserver` chỉ ghi, không gửi lệnh;
  nguồn GimmeeM5/Ba nếnM15/ChannelM1 tách riêng, mốc thử có cờ rõ.
  Không gắn demo/thật khi chưa được yêu cầu; đọc122-author-observer-report.
- Build bằng `scripts/build.ps1` với `-DataDir` trỏ rõ
  `local/author-observer-20261010/compile-terminal`, `-MetaEditor` là
  `local/wave3-demo-55/terminal/metaeditor64.exe`. Target là hai EA và
  `Scripts/BotVang/AuthorObserverExport.mq5`, `AuthorObserverSelfTest.mq5`.
  Không dùng mặc định trỏ MT5 chính hoặc chạy `run-script.ps1` chính.
- `prepare-author-observer-check.py --run <mới>` kiểm nguồn/kho97 đã
  khóa, tạo nến thô và bảng đối chiếu từ nguồn đã kiểm, không tính tiền.
  `run-author-observer-check.ps1 -RunName <mới> -Mode Source|Unit`
  chỉ chạy công cụ dữ liệu trong MT5 riêng, giao dịch tắt. Không chạy
  khi terminal riêng còn bận; không ghi đè hồ sơ. Chờ đúngPID kết thúc.
- `verify-author-observer-check.py --run <lượt>` kiểm tất cả cột,
  tín hiệu và ba đoạn cắt; `check-author-observer-safety.py` kiểm
  đường include/không gửi lệnh và đọc riêng các mốc trong nhật ký dựng.
  V2 khớp24 trường hợp/564.669 lượt nến,23/23 ca giá dựng. Không coi
  ca dựng hoặc bản dịch MQL5 là tiền sàn/giao dịch mới/Pine gốc đã chạy.

## Bot Tác Giả Demo, Lượt123

Đọc `docs/research/123-author-demo-contract.md`. Yêu cầu10/10 cho làm
bot giao dịch và thử demo riêng, không sửa/bật lại S1 hoặc tài khoản thật.

- `AuthorDemoAccountProbe`: đọc kết nối/demo/4 số cuối/vốn/mã, không
  đọc mã bí mật hoặc gửi lệnh. Build bằng `scripts/build.ps1`, DataDir
  riêng `local/author-observer-20261010/compile-terminal`, MetaEditor
  `local/wave3-demo-55/terminal/metaeditor64.exe`.
- `run-author-demo-probe.ps1 -Terminal live|live2 -RunName <mới>`:
  chạy công cụ đọc trong bản MT5 GridStop riêng đang tắt, giao dịch tắt.
  Không đóng tiến trình đang chạy/đổi tài khoản/xóa biểu đồ; kết thúc
  đúng tiến trình rồi đọc đầu ra `ResearchSignals/demo123/probes/`.
  Không tự dùng4 số cuối vừa đọc làm quyền triển khai tài khoản.
  Người dùng đã cho dùng hai demo có sẵn/số dư hiện có trong lượt123:
  6162 vàng,6616 BTC, giữ0,01. Không ép vốn demo về200; phải đọc lại.
- `check-author-demo-portfolio.py`: ghép đúng ba bản119, dùng nguyên
  bộ tính118 hỗ trợ lệnh chờ/lỗ ngay cùng báo giá và kiểm độc lập118.
  Giữ lỗi v1 do bộ kiểm97 chỉ nhận vào ngay. V2 có4 hồ sơ vàng/BTC,
  200 vốn mỗi mã/0,01; không đổi giá vào/thoát hoặc gọi là tiền demo.
- `ResearchMultiDemo` là EA mới; BTC6616 đã bật theo yêu cầu dùng demo
  có sẵn, vàng6162 chưa bật vì10018/thị trường đóng. Build với DataDir/
  MetaEditor riêng như trên. `AuthorDemoSelfTest` kiểm các hàm và tệp
  trạng thái thật, không gửi lệnh. `run-author-demo-unit.ps1 -RunName
  <mới>` chạy công cụ này trong MT5 kiểm riêng, giao dịch tắt; chờ đúng
  PID kết thúc, không coi ca dựng thành sàn đã khớp hoặc có lợi nhuận.
- `run-author-demo-tester.ps1 -RunName <mới> -Asset Gold|Btc`: chạy
  `ResearchMultiDemo` trên máy thử MT5 riêng, báo giá thật, vốn200/
  lot0,01, kỳ giới hạn tháng5–6. `InpTesterRun` tách tệp khỏi demo;
  chỉ chế độ máy thử bỏ quyền bật giao dịch của terminal đang tắt.
  Không đổi kiểm demo/tài khoản/vị thế riêng hoặc coi máy thử là sàn.
  BTC hiện bị chặn: lượt v1 tự tải tháng ngoài phạm vi, gồm tháng7,
  rồi báo thiếu lịch sử. Không chạy lại hoặc mở/sao chép/dùng các kho đó.
- `AuthorDemoBrokerProbe` chỉ thử một vị thế0,01 và đóng đúng vị thế đó
  trong demo đã xác nhận. Mặc định không cho gửi; không có quyền gọi
  trên thật, không gọi là tín hiệu tác giả hoặc lợi nhuận phương pháp.
  BTC đã khớp/đóng0,01, phí0,09 đọc lại từ sàn. Vàng không khớp vì đóng
  cửa; cần biên nhận sau kiểm trước khi nhận để bật lâu.
- `prepare-author-demo-terminal.ps1 -Asset Gold|Btc -SourceProfile
  live|live2 -ConfirmedAccountLast4 <đã chốt>` dựng MT5 riêng, chỉ sao
  chương trình/cấu hình đăng nhập mã hóa trên máy; không đọc/in mật
  khẩu, không sao biểu đồ/EA cũ hoặc kho giá. Không mở terminal/bật lệnh.
- `verify-author-demo-tester.py <run> --symbol XAUUSDm|BTCUSDm
  [--prefix-run <run cũ>]`: đọc chỉ báo cáo đã kết thúc và nhật ký riêng;
  kiểm lúc biết/khớp, không gửi trùng, mốc gốc/thử và so trước thời điểm
  cắt. Không tính đóng ép cuối máy thử thành thoát theo phương pháp.
- `run-author-demo-terminal.ps1 -Asset Gold|Btc -Mode Probe|Smoke|Start
  -RunName <mới> -ConfirmedAccountLast4 <đã chốt>` chỉ mở MT5 riêng đã
  dựng. Smoke/Start cần thêm `-ConfirmedAccountKey <từ bản đọc đúng
  tài khoản>` và `-Symbol <mã đúng>`. Vốn đầu mặc định200, lot0,01.
  Không đổi đăng nhập/xóa biểu đồ/đóng MT5 đang chạy. Start bị chặn
  khi chưa có đúng biên nhận `qualification-<asset>.json` còn đúng băm.
- `qualify-author-demo.py --asset Gold|Btc --probe-run <bản đọc>
  --smoke-run <ca sàn> --confirmed-last4 <đã chốt> --symbol <mã>`:
  chỉ nhận demo/USD/đúng số dư đã cho phép, kiểm khớp/đóng thật0,01 và tài khoản trống,
  rồi so mã đã rà. Chưa đủ bằng chứng thì không viết biên nhận/cho bật.
  Bản đọc phải sau ca sàn, có lịch sử deal riêng để đối chiếu khối lượng,
  lúc khớp/đóng và toàn bộ phí. Vốn có thể là số dư thực đã được cho phép.
- `check-author-demo-review.py`: giữ nguồn122, kiểm riêng đường gửi,
  bốn build/56 ca hàm-tệp/lượt vàng đã kết thúc và mã băm hiện hành;
  lưu các phần chưa kiểm, không gọi đó là review độc lập hoặc lãi đã
  chứng minh. Không thay biên nhận sàn/không tự bật bot.

## Nguồn Cho Bản Ghép Đầy Đủ, Lượt124

Đọc `docs/research/124-combination-scope.md`. `AuthorCandidates/` chỉ
tính nguồn mới, không gửi lệnh; không sửa/copy EX5 đè bản BTC123 đang
chạy. Build ở `local/author-candidates-20261010/compile-terminal`,
MetaEditor của MT5 kiểm riêng. Chỉ so nến/đầu ra đã băm tháng5–6.
- `prepare-author-candidate-check.py --run <mới>` tạo80ca cho10phần
  nguồn1-2-3/3-Step/SuperTrend/FVG/RSI/Rubber/Retest/Reclaimed/Swing
  và80đoạn cắt từ nguồn đã kiểm, thêm80%Rule. V8khớp1.882.230
  lượt nến; giữ lỗi định dạngV4/getter vùng xóaV6. Đọc125-progress.
- `run-author-candidate-check.ps1 -RunName <mới>` chạy dữ liệu trong
  `wave3-demo-55/terminal`, giao dịch tắt, không đụng BTC đang chạy.
  Chờ đúngPID kết thúc; không chạy lại vào đầu ra đã tồn tại.
- `verify-author-candidate-check.py --run <lượt>` so từng cột, mọi
  nến và đoạn cắt; sai thì ghi lỗi và thoát1, không gắn nguồn vào bot.
- `freeze-author-portfolio.py` khóa danh sách bản ghép trước tiền chung
  mới: giữ cặp chính đã lời/đủ vốn; nếu không có thì một cặp đã giữ và
  lời, xếp theo tháng5. Không ghép nhiều mức chốt của cùng dấu. Ghi rõ
  lựa chọn sau khi biết tháng6, không gọi là mù/tối đa lãi. Demo dùng
  vốn thực đã cho phép, bảng quá khứ vẫn giữ200; không đụng bản123.
- `check-author-full-portfolio.py`: dùng nguyên26thành viên đã khóa
  và giá vào/thoát đã kiểm, tính lại một vốn200 mỗi mã ở0,01 bằng
  bộ tiền118 và kiểm riêng. Không đóng cuối kỳ/loại tín hiệu trùng,
  không thay vốn demo thực, không đọc tháng7 hoặc gọi là tiền sàn.
- `prepare-author-portfolio-code.py`: tách máy gửi123đã kiểm thành
  `AuthorPortfolio/` và danh mục26cấu hình đúng khóa. Đây là sao/tạo
  máy móc trước chỉnh tích hợp, chưa có quyền bật. Từ chối thư mục đã
  có/nguồn123đã đổi; không sửa nguồn/EX5 BTC đang chạy. Chỉnh tay tiếp
  theo vẫn dùngapply_patch, kiểm và build riêng trước triển khai.

## Kiểm Bản Ghép26, Lượt126

- `build.ps1` ghi thêm `.build.json` cho từng chương trình, gồm mã băm
  đúng tệp nguồn và các tệp được nhập khi biên dịch. Các công cụ chạy
  bản ghép gọi `check-author-build.ps1 -BuildBase <đường dẫn không đuôi>`
  để chặn dùng chương trình cũ sau khi mã nguồn đã sửa. Cần biên dịch
  lại đúng chương trình khi thiếu biên nhận hoặc nguồn đã thay đổi.
  `test-author-launch.ps1 -RunName <mới>` kiểm biên nhận bằng tệp dựng,
  gồm nguồn/chương trình bị đổi và thiếu biên nhận; kiểm thêm số dư
  khởi đầu/khôi phục sau lãi lỗ. Không khởi động MT5.
- `AuthorPortfolioCheck` kiểm quyền demo,26cấu hình, mốc giá, tệp trạng
  thái và đường tính nguồn. Không gửi lệnh; không sửa bản BTC123 đang chạy.
  Build bằng `build.ps1`, DataDir `local/author-portfolio-20261011/compile-terminal`,
  MetaEditor `local/wave3-demo-55/terminal/metaeditor64.exe`.
- `check-author-portfolio-integration.py prepare --run <mới>` chỉ lấy
  nguồn/nến tháng5–6 đã kiểm124V8/122V2, danh sách26đã khóa. Tạo giá
  dừng/chốt kỳ vọng bằng số thập phân riêng, không tính lợi nhuận mới.
- `run-author-portfolio-check.ps1 -RunName <mới>` chạy phép kiểm trong
  MT5 riêng đã tắt giao dịch; giữ tệp mới, chờ đúngPID kết thúc.
  Thêm `-Mode Broker` để chạy `AuthorPortfolioBrokerCheck`: giữ nguyên
  thân mã gửi/đối chiếu và thay API sàn bằng ca dựng trong bài kiểm.
  Kiểm phản hồi chậm, khớp thiếu, đổi ghi chú, đóng lệnh còn chờ xử lý;
  không gửi lệnh thật. Kết quả phải đọc cả `result.csv` và `cases.csv`.
  `check-author-portfolio-integration.py verify --run <lượt>` so mọi
  nến, cắt khoảnghai phần ba phía sau và so việc sao/khôi phục phần tính.
  Chưa đạt thì không triển khai; phép này không thay ca khớp sàn thật.
- `run-author-demo-tester.ps1 -Portfolio -RunName <mới> -Asset Gold
  -Deposit 809`: mở EA26trên máy thử vàng tháng5–6, giữ riêng hồ sơ126.
  Vốn máy thử ghi rõ, không sửa số dư demo. Không dùng vớiBTC vì tải
  trước lịch sử ngoài phạm vi đã bị chặn. Kiểm cảluồng lệnh/giá khớp,
  không coi đóng ép cuối máy thử hoặc số dương là tiền demo.
  V1 bị chặn đúng: máy thử tự cắt809,66về809,00, còn EA yêu cầu809,66.
  Công cụ từchối vốn lẻ;V2 dùng809,00công khai cho kiểm, demo giữ809,66.
  `-Control126` chỉ dùng với `-Portfolio`: chạy đúng chương trình126
  đã lưu trước lượt rà128, so băm với biên nhận cũ. Dùng làm đối chứng
  trong máy thử cùng thời điểm, không thay chương trình ở tài khoản demo.
- `verify-author-demo-tester.py <run> --symbol XAUUSDm --portfolio`
  chỉ nhận báo cáo máy thử đã kết thúc; kiểm26định nghĩa, không gửi
  lặp dấu, dừng/chốt theo giá khớp, hạn chờ và cảnh báo đúng dấu/khung.
  Không nhận tiền đóng ép cuối kỳ thành lợi nhuận theo phương pháp.
  `--compare-full-run <lượt dài>` so lượt ngắn với phần đầu của lượt
  dài đã có, để chứng minh bỏgiá tương lai không đổi quyết định trước đó.
- `prepare-author-demo-terminal.ps1 -Portfolio ...` dựng terminal126
  riêng như123, không đóng/sửa bảnBTCđang chạy. `run-author-demo-terminal.ps1
  -Portfolio -Mode Probe|Smoke|Start ...` dùng mã126và kho riêng.
  Probe chỉ đọc;Smoke thửba ca0,01: mốc theo giá khớp, dừng gốc và
  không thêm dừng giá; phải xác nhận đúng demo/khóa/số dư thực/tài khoản
  trống. Mỗi ca đóng đúng vị thế của nó, không phải dấu tác giả/lợi nhuận.
  Start vẫn chặn khi chưa có biên nhận126đủ kiểm mã và khớp sàn thật.
- `check-author-portfolio-review.py`: ghi rà soát tay126với bốn build,
  26nguồn/770giá/tệp đã kiểm, giá MT5vàng và đoạn cắt đã kết thúc;
  giữ giới hạn chưa ép mất mạng/khớp thiếu/chưa khớp demo vàng. Khóa
  toàn bộ nguồn/binary, không ghi là agent rà độc lập hoặc đủ bật demo.
  Các đối số `--review/--unit-run/--native-run/--prefix-run` giữ lượt
  mới sau thay đổi; không ghi đè bản rà cũ. Lịch sử khởi động demo126
  giới hạn từ01/08/2026, không xin/đọc tháng7đã khóa. Các nguồn khác
  giữ tối đa1500nến đã đóng;80%Rule đọc đủ phiên trước trong phạm vi
  được phép để không tính vùng từ một ngày bị cắt mất buổi đầu.
  Từ lượt rà128, cần `--broker-run <lượt kiểm API>`; bản rà kiểm thêm
  các ca phản hồi sàn và đúng chương trình đã dùng ở từng lượt kiểm.
- `qualify-author-demo.py --portfolio ... --review review-current-v2`
  yêu cầu cảba ca khớp/dừng-chốt/đóng0,01và đọc lại từng deal từ sàn,
  đúng tài khoản trống/số dư thực sau thử/nguồn và binary đã kiểm.
  Thiếu vàng khớp thật thì không ghi biên nhận vàng; không dùng vốn200
  hoặc máy thử dương để vượt kiểm. Biên nhận mới không ghi đè123/126cũ.
  Khi nâng bản, dùng `--qualification-name <tên mới>` và
  `--previous-qualification <tên cũ>` (không đuôi). Vẫn cần ba ca sàn
  mới và đọc lại giao dịch đúng chương trình. Vốn đầu phiên được giữ
  từ biên nhận cũ; số dư hiện tại sau thử được ghi riêng. Chặn nếu
  định dạng trạng thái, danh sách hoặc công thức nguồn đã đổi.
  `test-author-qualification.py` kiểm các điều kiện này, không bật MT5.
- `stop-author-demo-flat.ps1 -Asset Btc -ProbeRun <đọc mới> -RunName
  <mới> -ConfirmedAccountLast4 <đã chốt> -ConfirmedAccountKey <đã đọc>`
  chỉ dừng đúng terminal123đã xác nhận khi sàn trống, bot khỏe và không
  có dấu/lệnh đang chờ đối chiếu. Giữ bằng chứng trước dừng, không xóa
  tệp/biểu đồ hoặc đóng vị thế. Bắt buộc đọc lại sàn sau dừng trước bật126.
  Start126 cần `-FlatProbeRun <đọc sau dừng>` mới trong120giây, đúng
  demo/số dư và trống; bản123còn chạy thì chặn. JSONgiờ dùngDateTimeOffset
  để giữ UTC, không đổi hạn vì lỗi đọc múi giờ.
  Khi đã có trạng thái để khôi phục, số dư hiện tại được phép thay đổi
  do lãi/lỗ; vốn đầu phiên vẫn giữ đúng biên nhận và tệp trạng thái.
  Lần bật mới chưa có trạng thái vẫn cần đúng số dư đã xác nhận.
  Nhật ký đang ghi được
  chụp qua quyền chia sẻ đọc rồi kiểm/băm trên cùng bản, không khóa ghi.
  `stop-author-demo-flat.ps1 -Portfolio ...` chọn bản126 đang chạy để
  kiểm khởi động lại; bản đọc mới lấy bằng Probe123 trong terminal123
  đã tắt giao dịch. Chỉ dừng khi trống và không có yêu cầu chưa rõ;
  không sửa luật/binary/trạng thái, phải đọc sàn lại trước Start126.
  Khi terminal123 đang tự cập nhật, dùng `run-author-demo-probe.ps1`
  với `live2` choBTC hoặc `live` cho vàng để đọc riêng, giao dịch tắt.
  Stop126 chỉ nhận đúng công cụ đọc đã băm/đúng demo/khóa/số dư và
  không có lệnh. Không coi tiến trình cập nhật là bot đã dừng/mới chạy.
  `prepare-author-demo-terminal.ps1 -Portfolio -RecoveryInstance ...`
  dựng một phiên khôi phục riêng khi phiên chính đang cập nhật;
  `run-author-demo-terminal.ps1 -Portfolio -RecoveryInstance ...` vẫn
  dùng đúng nguồn/binary/biên nhận và kho trạng thái126. Chặn nếu bản
  chính còn chạy; không xóa thư mục, kho giá hoặc đổi đăng nhập.
  Công cụ Start và Stop nhận `-QualificationName <tên không đuôi>`
  để chọn đúng biên nhận của bản đang dùng. Stop thêm `-RecoveryInstance`
  khi chọn phiên khôi phục; vẫn bắt buộc tài khoản trống và không có
  yêu cầu chưa rõ trước khi dừng đúng tiến trình đó.

## Menu Và Bảng MT5, Lượt133

- `PortfolioMultiDemo` bản nguồn1.02 có bảng trên biểu đồ, nút Cài đặt,
  lot0,01–0,05 và chọn đúng18cấu hình vàng/8BTC. Giữ mọi mức dừng/chốt.
  Đọc `docs/research/133-mt5-settings-scope.md`. Không có giao diện web.
- Các mục Inputs của EA có nhãn tiếng Việt. Bảng trên biểu đồ là nơi
  xem cài đặt thực đang dùng; giá trị Inputs không tự đổi theo menu.
- `settings.csv` là yêu cầu do menu ghi; `settings.applied.csv` là bản
  có hiệu lực có mã kiểm tra. Cả hai ở thư mục tài khoản/mã hiện hành.
  `state.bin` giữ nguyên định dạng12601, lot trong đầu tệp vẫn là lot
  gốc0,01 của phiên; lot từng dấu/vị thế vẫn được lưu trong từng bản ghi.
  Không sửa/xóa các tệp cài đặt bằng tay để ép mở lệnh.
- Đổi cài đặt lúc đang có dấu/lệnh thì chờ chúng kết thúc; không nhận
  dấu mới trong lúc chờ. Nguồn vẫn chạy để quản lý cảnh báo thoát cũ.
- Biên dịch thêm `Scripts/BotVang/AuthorPortfolioControlCheck.mq5`
  trong thư mục kiểm riêng như126. Chạy `run-author-portfolio-check.ps1
  -Mode Control -RunName <mới>`. Không gửi lệnh; kiểm tệp thật, lỗi
  cấu hình và thao tác menu. Ảnh `<lượt>_panel.png`/`_settings.png` ở
  `local/wave3-demo-55/terminal/MQL5/Files/`; số trên ảnh là ca dựng,
  được ghi rõ "Mẫu kiểm tra", không phải tiền demo của phương pháp.
- `check-author-portfolio-review.py` nhận thêm `--control-run <lượt>`.
  Với mã có Control, bắt buộc cung cấp lượt menu; kiểm đủ ca thành công,
  đúng nguồn và đúng chương trình đã chạy. Hồ sơ1.02 hiện hành là
  `review-current-v4-ui.json`, không thay cho ca khớp demo mới.
- Phần web làm dư đã dừng, mã web và công cụ mở web đã bỏ. Không bật
  lại server hay dùng việc có giao diện làm quyền thay EA đang giữ lệnh.
- Lượt135 đã bật BTC1.02 trong `btc-recovery-terminal`, biên nhận
  `qualification-btc-ui-v1.json`; dùng tên này với Start/Stop và
  `-Portfolio -RecoveryInstance`. Vàng chưa được cấp quyền chạy mới.
  Ba ca thử BTC-0,24USD nằm riêng trong `portfolio135_btc_smoke_v1`,
  không cộng chúng vào kết quả chiến lược. Đọc cuối tài liệu133.

## Điều Tra Lệnh Demo, Lượt136

- Không sửaEA đang chạy để đo nguyên nhân lỗ. Đọc
  `docs/research/136-demo-loss-diagnosis.md`; không ghép tiền thử hệ
  thống vào kết quả phương pháp hoặc tự đổi luật theo12lệnh.
- `AuthorPortfolioExecutionAudit.mq5`: chỉ đọc giao dịch của vị thế
  bot, lý do/mốc dừng/chốt do sàn lưu và nến1phút đã đóng trong48giờ.
  Chặn sai demo/tài khoản/mã, không xin trước01/08/2026. Build riêng
  như126, không biên dịch đè chương trình tài khoản đang giao dịch.
- `run-author-demo-terminal.ps1 -Portfolio -Asset Btc -Mode Audit
  -RunName <mới> -ConfirmedAccountLast4 <đã xác nhận>
  -ConfirmedAccountKey <từ hồ sơ> -Symbol BTCUSD`: dùng terminal
  riêng đang tắt; Enabled=0/AllowLiveTrading=0. Không dùng RecoveryInstance
  nếu đó là terminalEAđang chạy. Chờ đúng tiến trình công cụ kết thúc.
- `audit-author-demo-losses.py --snapshot-run <lượt Stop>
  --probe-run <lượt Probe> --execution-run <lượt Audit>
  --output-run <mới>`: kiểm mã băm, tài khoản, tiền/thời điểm/khối lượng/
  mức dừng/chốt; xuất bảng12lệnh và phân bổ nguyên nhân. Phép bỏ lệnh
  chồng chỉ là cộng sổ, không phải đo lại chiến lược hoặc quyền áp dụng.
- `test-author-demo-losses.py`:11ca dựa trên bản chụp12lệnh thật và
  các bản cố ý làm sai trong bộ nhớ. Không sửa bằng chứng hoặc gửi lệnh.

## Kiểm Lệnh Chung Mức Dừng, Lượt138

- `measure-author-stop-overlap.py --run portfolio138_<tên mới>`: phép thử
  riêng theo `docs/research/138-overlap-study-lock.json`. Chỉ bỏ lệnh
  sau khi có vị thế cùng hướng, mức dừng cách không quá một bước giá.
  Dùng nguyên danh sách và giá đã kiểm của26cấu hình trong tháng5–6;
  không tính lại tín hiệu hay đổi luật demo. Giữ lệnh bị bỏ trong
  luồng tính giả của nguồn, không tạo tín hiệu thay thế.
- So cả lệnh thắng/lỗ bị bỏ, tiền đã đóng/còn mở, từng ngày và sụt
  từ đỉnh. Tính tiền bằng công cụ118không đổi, kiểm bằng cách riêng;
  cắt dữ liệu tương lai tại từng thời điểm vào để so quyết định.
  Hai bản đều vốn200USD/0,01lot/phí bổ sung0 như nghiên cứu cũ, không
  giả thành số tài khoản hiện tại. Không đọc hoặc tải dữ liệu tháng7.
- `test-author-stop-overlap.py`:14ca kiểm thứ tự giá, mức dừng, lệnh
  bị bỏ, dữ liệu tương lai và cách đếm thắng/thua; không gửi lệnh.

## Thử Giới Hạn Lệnh Đồng Thời, Lượt139

- `measure-author-position-limit.py --run portfolio139_<tên mới>`:
  đúng hai cách đã khóa trong `docs/research/139-position-limit-lock.json`:
  một vị thế mỗi họ phương pháp, hoặc một vị thế mỗi mã. Không đổi
  tín hiệu, mức dừng/chốt, hướng hoặc lot; không tự áp dụng vào demo.
  Dùng lại danh sách/giá/cách tính tiền đã kiểm của138, báo mọi kết quả
  kể cả cách làm giảm lãi. Tách phép cộng sổ12lệnh demo có phí thực
  khỏi phép đo quá khứ phí bổ sung0; không biến cộng sổ thành chạyEA.
- `test-author-position-limit.py`:11ca kiểm quyết định, thứ tự vào/
  thoát, lệnh đã bỏ, cắt tương lai và tiêu chí so sánh. Phép chạy thật
  còn đối chiếu tiền riêng và cắt tại từng thời điểm vào. Không dùng
  kết quả trên hai kỳ đã xem để tuyên bố đã chứng minh lời về sau.

## Đối Chiếu Tín Hiệu Ngày Demo, Lượt140

- `check-author-demo-source.py prepare --run portfolio140_<tên mới>`:
  lấy đúng mốc khởi tạo8nguồnBTC từ bản chụp135, giữ mã băm nguồn/
  dữ liệu/cách tính độc lập. Không đọc trạng thái nhị phân đang được
  EAghi và không gửi lệnh. Mốc đầu>=01/08/2026, không xin tháng7.
- Biên dịch `Scripts/BotVang/AuthorPortfolioSourceAudit.mq5` riêng
  bằng `build.ps1` như126. Chạy `run-author-demo-terminal.ps1
  -Portfolio -Asset Btc -Mode SourceAudit -RunName <cùng tên>
  -ConfirmedAccountLast4 6616 -ConfirmedAccountKey <từ biên nhận>
  -Symbol BTCUSD` trong terminalchính đã tắt, không chọn phiên phục
  hồi đang chạy. Quyền giao dịch luôn tắt; chương trình chỉ gọi
  CopyRates và tính nguồn, không nhập phần gửi lệnh.
- Chờ công cụ tự đóng rồi chạy `check-author-demo-source.py verify
  --run <tên>`. So từng nến/điểm vào/dừng gốc/chốt gốc/cảnh báo và
  mọi tín hiệu đã ghi, gồm cả dấu bị từ chối. Kiểm cắt tương lai.
  Đây là giá lịch sử đọc lại và cách tính độc lập, chưa phải chạy
  mã Pine gốc trực tiếp trên TradingView trong ngày demo.
- `test-author-demo-source.py`:7ca cố ý làm sai số/thời điểm/dấu.
  `test-author-launch.ps1` nay kiểm thêm3chế độ chỉ đọc đều tắt
  quyền giao dịch, tổng16ca. Không dùng đạt kiểm mã để nói đã có lãi.

## Nhóm Bốn Cấu Hình, Lượt142–143

- Đọc khóa142và143. Người dùng đồng ý giữ BTC6/8, vàng17/18 để
  kiểm tiếp và đã chọn01–10/10/2026. Chưa cho đổi cài đặt demo.
- Tải bằng công cụ hiện có, cờ riêng `--nghien-cuu portfolio-oct-20261012`,
  đúng hai mã XAUUSDm/BTCUSDm và `--tu 2026-10 --den 2026-10`;
  `--giu-nguon` phải là đường dẫn tuyệt đối tới thư mục mới
  `local/author-portfolio-20261011/october143/raw/<mã>`.
  Kho cung cấp gói theo tháng; khi đọc chỉ trích giá trước17:00UTC
  ngày10/10 (00:00VNngày11/10). Không dùng các giá về sau để đo.
  Giữ nguyên khóa mặc định từ tháng7; cờtháng9không mở được tháng10
  và ngược lại. Không mở/tải tháng7, không đưa giá này vào khoS1.
- `research-author-october.py data`: giữ nguyên các bộ tính141,
  đọc giá tháng10đúng mốc khóa143 và ghép dữ liệu9đã kiểm để khởi
  tạo nguồn. Phần gói tháng10về sau chỉ kiểm thời gian/độ nguyên vẹn,
  không trích giá ra dữ liệu đo. Từ chối ghi đè.
- `research-author-october.py sources --run portfolio143_<tên mới>`:
  chuẩn bị26nguồn để dùng nguyên công cụMT5 `run-author-portfolio-check.ps1`
  và `check-author-portfolio-integration.py verify`. Cắt dữ liệu tại
  06/10để kiểm đoạn đã ra quyết định không đổi khi bỏ tương lai.
- `research-author-october.py money --run portfolio143_<tiền mới>
  --source-run <nguồn đã đạt>`: kiểm26cấu hình riêng, rồi so hai
  nhóm chung vốn mỗi mã: bộ cũ và nhóm4đã khóa. Không đổi thành viên
  sau đo hoặc thay dừng/chốt. `test-author-october.py` kiểm5nhóm:
  mốc thời gian, giữ giá gốc, khóa tháng/mã và đúng bốn định nghĩa.

## Kiểm Riêng Tháng9 Được Cho Phép, Lượt141

- Đọc `docs/research/141-september-validation-lock.json` và mã băm.
  Chỉ bộ26cấu hình đã chọn;1–14/9khởi tạo,15–30/9tính tiền, không
  gọi16ngày là một tháng. Không tự đổi nguồn hoặc dừng/chốt theo kết quả.
- `prepare-author-september-data.py`: kiểmZIPgốc hai mã trong kho141,
  chỉ nhận tháng9UTC, giữ đúng thứ tự cả báo giá trùng mili giây và
  giá mua/bán gốc. Tạo8bộ nến1/5/15/60phút, so lại từng nến và mã băm.
  Không dùng định dạng10byte bị chặn biên chênh giá. Từ chối ghi đè.
  `test-author-september-data.py` có5ca, gồm giá xa nhau, thời gian
  sai tháng, sai thứ tự và nến có khoảng nghỉ.
- `prepare-author-september-sources.py --run portfolio141_<tên mới>`:
  chuẩn bị đúng26đường nguồn bằng các cách tính độc lập đã kiểm,
  thêm đoạn cắt và bản sao trạng thái. Chạy bằng công cụ có sẵn
  `run-author-portfolio-check.ps1 -RunName <tên>`, rồi đối chiếu bằng
  `check-author-portfolio-integration.py verify --run <tên>`.
  Chưa khớp nguồn thì không được chấm lợi nhuận hoặc triển khai.
- `measure-author-september.py --source-run <lượt nguồn đã đạt>
  --run portfolio141_<lượt tiền mới>`: giữ26cấu hình/0,01lot/vốn200mỗi
  mã. Tái dùng nguyên các bộ tiền đã kiểm97/101/115/118/120, so lần
  chạm đầu tiên từng báo giá, tiền bằng cách riêng và cắt ở23/9.
  Giữ cả lệnh không khớp/lệnh mở, không đóng ép cuối kỳ hoặc tự lọc
  nguồn xấu. `test-author-september-model.py` kiểm4nhóm và chạy lại
  59nhóm ca dựng từ các bộ nguồn/khớp lệnh cũ, không mở tiền tháng9.
  Nguồn dùng lượt141v4: v1 thiếu đường dẫn trong hồ sơ; v2 chọn
  nhầm họTrap, v3 chọn bản tham chiếuTrap cũ trước sửa khởi tạo.
  V4dùng đúng bản109v2 đã khóa và giữ mọi nến đầu, không nới sai số.
- `prepare-author-september-telegram.py --run <lượt tiền>`: kiểm đủ
 26kết quả vàhai bộ ghép, mã băm, tỷ lệ thắng và16ngày; tạo đúng2tin
  trong `local/research-telegram/outbox/september141`. Đây là định
  dạng riêng đã kiểm3ca bằng `test-author-september-telegram.py`;
  không ép vào báo cáo tháng6. Dùng công cụ gửi có sẵn `research-telegram.ps1
  -Mode Preview` rồi `-Mode Send`, đều thêm `-Outbox local/research-telegram/outbox/september141`.
  Giữ cấu hình mã hóa/nơi nhận/cách chống gửi trùng, không bật lịch.

## GridStop — bot lưới lệnh chờ hai đầu (nhánh mới 08/10/2026)

Mã: `mql5/Experts/BotVang/GridStopEA.mq5`, `mql5/Include/BotVang/GridStop/`. Luật ở đầu `Grid.mqh`.
MT5 riêng: `local/grid-stop-20261008/terminal` (bản sao terminal cent10, /portable). Không đụng MT5 chính hay H50.

- `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build-grid-stop.ps1 [-Target <đường dẫn trong MQL5>]`:
  chép nguồn GridStop sang MT5 riêng (UTF-16) và biên dịch; lỗi hoặc cảnh báo là thoát mã 1.
- `scripts\run-grid-stop-tester.ps1 -RunName <mới> -From yyyy.MM.dd -To yyyy.MM.dd -Deposit 500 -Params "InpStep=1.0;InpOnFrom=<giây>;InpOnTo=<giây>"`:
  máy thử giá thật (Model=4) trong MT5 riêng, Enabled=0/AllowLiveTrading=0. Nhật ký ở
  `Common\Files\GridStop\tests\<RunName>\events.csv|cycles.csv`, báo cáo ở `terminal\reports\`. Từ chối tên lượt đã có.
  `InpOnFrom/InpOnTo` là giờ sàn dạng số giây (0 = luôn chạy).
- `mql5/Scripts/BotVang/GridStopMakeZeroSpread.mq5`: tạo mã giả `XAUUSDm_Z0` (chênh lệch kiểu tài khoản Zero) từ tick
  thật để đo trên máy thử. Mã giả chỉ có dữ liệu từ ngày bắt đầu tạo; máy thử bỏ qua ngày đầu tiên.
- Bản 2 (08/10): không đặt lệnh chờ trên sàn, bộ hãm yêu cầu (`InpMaxReq1m`/`InpMaxReq30m`, mặc định 40/1.200), tách lời/lỗ
  do giá / phí / trượt giá / chênh lệch trong `cycles.csv` và bảng trên biểu đồ. Exness đã khóa bot bản 1 sau ~2.560 yêu
  cầu/30 phút. Thêm `-Instance 2` (terminal2) hoặc `3` (live) cho `build-grid-stop.ps1`; `-Instance 2 -Symbol XAUUSDm_Z0`
  cho `run-grid-stop-tester.ps1`.
- Chạy demo (bản 3.1, hai bot song song): `scripts\start-grid-stop-demo.ps1 -Terminal live|live2 -Mode 0|1 [-Step 0.30
  -Trail 0.30 -BeTrigger <mặc định: kiểu 0 là 0,10, kiểu 1 là 0> -MaxOrders 20 -MaxPositions 20 -LockStart 1 -LockTrail 1
  -MaxReq1m 40 -MaxReq30m 1000]`. `-Mode 0` = đóng hết rải lại (dừng lỗ chung), `-Mode 1` = giống clip (mỗi lệnh dừng lỗ
  riêng, giữ lệnh lời). `live` = acc ***6162, `live2` = acc ***6616 (đăng nhập đã lưu của từng bản MT5 riêng). Xóa biểu đồ
  đã lưu để không chạy hai bot, gắn bot vào `XAUUSD` M1. Nhật ký `Common\Files\GridStop\demo\GRIDSTOP-31-RESEED` / `-CLIP`.
  `-Flatten`: bot đóng hết, xóa hết lệnh chờ rồi đứng yên. `-OpenOnly`: mở MT5 không gắn bot (để chủ bot đăng nhập acc mới).
  `-CheckOnly` chỉ in cấu hình. `build-grid-stop.ps1 -Instance 3` biên dịch vào `live`, `-Instance 4` vào `live2`; MT5 phải
  khởi động lại mới nạp bản biên dịch mới.
- `mql5/Scripts/BotVang/GridStopAccountProbe.mq5`: chỉ đọc tài khoản (demo?, quyền bot `trade_expert`, số dư, lệnh, chênh
  lệch, phí các deal gần nhất) ra `Common\Files\GridStop\probe.txt`; chạy bằng `live\probe.ini` khi MT5 riêng đang tắt.
- Nghiên cứu: `local/grid-stop-20261008/research/gridstop_sim.py` (khớp máy thử MT5 trong ~0,1%), tick xuất bằng
  `GridStopExportTicks.mq5` vào `Common\Files\GridStop\ticks\`.
- FlipTrail (11/10/2026, dựng lại bot mẫu video TikTok @baftradingsystems): `mql5/Experts/BotVang/FlipTrailEA.mq5`,
  `mql5/Include/BotVang/FlipTrail/` (luật ở đầu `Flip.mqh`). Dùng chung hai công cụ trên:
  `build-grid-stop.ps1 -Target 'Experts\BotVang\FlipTrailEA.mq5' [-Instance 1|2]` và
  `run-grid-stop-tester.ps1 -Expert FlipTrailEA -RunName <mới> ...`; nhật ký `Common\Files\FlipTrail\tests\<RunName>\events.csv|trades.csv`,
  dòng `[FLIPTRAIL] SUMMARY` trong log máy thử. Chưa có công cụ chạy demo.
- SmcBot (11/10/2026, cách vào lệnh SNR/SMC/ICT học từ kênh TikTok Trading Miền Trung và qdungtrade):
  `mql5/Experts/BotVang/SmcBotEA.mq5`, `mql5/Include/BotVang/SmcBot/`. Biên dịch `build-grid-stop.ps1 -Target 'Experts\BotVang\SmcBotEA.mq5'`;
  máy thử `run-grid-stop-tester.ps1 -Expert SmcBotEA -RunName <mới> [-Model 1]` (`-Model 1` = nến M1 cho năm chưa có tick thật).
  Nhật ký `Common\Files\SmcBot\tests\<RunName>\setups.csv|trades.csv` (R theo rủi ro kế hoạch), dòng `[SMCBOT] SUMMARY`.
  Lịch tin cho bộ lọc tin: `Common\Files\SmcBot\news.csv` (NFP/CPI/FOMC 2023–09/2026, giờ sàn). Kết quả:
  `docs/research/smcbot-tiktok-channels-20261011.md`.
- SnrScalp (19/10/2026, bot ăn phản ứng giá ở mức cản SNR theo yêu cầu chủ bot): `mql5/Experts/BotVang/SnrScalpEA.mq5`
  (luật ở đầu file: vùng ±0,15 ATR quanh đỉnh/đáy H1 đã đóng, gộp đỉnh/đáy trùng, lần chạm 1–2, vào lệnh thị trường khi nến M5
  rút râu (chế độ 0) hoặc giá bật lại theo tick (chế độ 1), dừng lỗ 10 / chốt 10 / bám dừng 5–3; bản 1.10 thêm lọc bối cảnh:
  cùng chiều EMA200 H1, cách EMA 1–3 ATR, 15 phút trước không chạy quá 0,7 ATR; `InpExitAtr` co giãn dừng/chốt theo ATR;
  bản 1.20 thêm `InpRiskPct` lot theo % số dư và `InpDcaAdds/InpDcaStep` nhồi lệnh). Biên dịch
  `build-grid-stop.ps1 -Target 'Experts\BotVang\SnrScalpEA.mq5' [-Instance 1|2|3|4]`; máy thử
  `run-grid-stop-tester.ps1 -Expert SnrScalpEA -RunName <mới> [-Model 1]`; nhật ký `Common\Files\SnrScalp\tests\<RunName>\opens.csv|trades.csv`,
  dòng `[SNRSCALP] SUMMARY` trong log máy thử. Demo (chỉ khi chủ bot yêu cầu): `start-snrscalp-demo.ps1 -Terminal live|live2
  [-Symbol XAUUSD -Lot 0.01 -RiskPct 0 -Filters full|trend|none -DcaAdds 0 -DcaStep 5 -MaxPositions 1 -EntryMode 0 -HourFrom 0
  -HourTo 24 -Version SNRSCALP-1-DEMO] [-CheckOnly]` (giả lập Cent 50 đô: demo Standard vốn 5.000 USD, `-RiskPct 5`) (xóa biểu đồ
  đã lưu của bản MT5 đó, nên bot cũ như ZoneWick không chạy lại). Kết quả đo: `docs/research/148-snr-scalp.md`. Nghiên cứu phản ứng giá tại mức cản thật/giả (nến M1 2023–26, numpy):
  `python -I -X utf8 local/snr-reaction-20261019/study.py <thư mục ra>` rồi `charts.py <thư mục ra>` vẽ PNG; không chạy MT5, không tính lời bot.
- BreakoutEA (20/10/2026, hai kiểu phá vỡ có hồ sơ tốt nhất trong `docs/research/150`): `mql5/Experts/BotVang/BreakoutEA.mq5`
  (`InpSignal` 0 = phá kênh Donchian 20 nến H4 kiểu Rùa + lọc EMA200, chỉ mua, dừng 2×ATR, chốt 2R — viết lại từ MQL5 code 77691;
  1 = phá đỉnh/đáy ngày hôm trước theo tick; 2 = mô phỏng Gold Trade Pro từ mô tả công khai: nến H1 đóng vượt mức ngày, dừng k×ATR(D1),
  chốt 1,1 R, bám dừng đáy/đỉnh 3 nến, đóng 20:00, tối đa 3 lệnh — bản khớp nhất là v4 trong báo cáo 151; lot = `InpRiskPct` % số dư tính bằng
  OrderCalcProfit). Biên dịch
  `build-grid-stop.ps1 -Target 'Experts\BotVang\BreakoutEA.mq5' [-Instance 1|2|3|4]`; máy thử `run-grid-stop-tester.ps1 -Expert BreakoutEA
  -RunName <mới> -Period H4 [-Model 1]`; nhật ký `Common\Files\Breakout	ests\<RunName>\opens.csv|trades.csv`, dòng `[BREAKOUT] SUMMARY`.
  Demo (chỉ khi chủ bot yêu cầu): `start-breakout-demo.ps1 -Terminal live|live2 [-Signal 0|1 -RiskPct 2 -Exit 2 -AllowShort -CloseEod
  -Version BREAKOUT-1-DEMO] [-CheckOnly]`. Kết quả đo: `docs/research/151-breakout-bot.md`.
- GoldLevelsEA (20/10/2026, tái tạo hợp lệ kiểu Gold Trade Pro từ bằng chứng công khai, không dùng mã dịch ngược):
  `mql5/Experts/BotVang/GoldLevelsEA.mq5` (8 bộ `InpSets` khung,L,P,e,s,t: lệnh chờ ở đỉnh/đáy L nến đã đóng khi giá lùi ≥ P×ATR, SL/TP
  theo ATR, hòa vốn 0,25 ATR, bám đáy/đỉnh 3 nến H1, thoát khi nến M30 lúc khớp đóng ngược chiều, lọc tin tệp + lịch MT5 khi chạy thật,
  đóng thứ sáu 22:00; `InpLevelShiftAtr` chỉ để kiểm mức giả; cần tài khoản hedging). Biên dịch `build-grid-stop.ps1 -Target
  'Experts\BotVang\GoldLevelsEA.mq5' [-Instance 1|2|3|4]`; máy thử `run-grid-stop-tester.ps1 -Expert GoldLevelsEA -RunName <mới> -Period M15
  [-Model 1] [-Params "InpFakeExit=false"]` (luôn truyền ít nhất một tham số, chuỗi rỗng bị PowerShell từ chối); nhật ký
  `Common\Files\GoldLevels\tests\<RunName>\opens.csv|trades.csv`; tổng hợp `python -I -X utf8 local/ea-research-20261020-breakout/gl_report.py
  GoldLevels <lượt>...`. Demo (chỉ khi chủ bot đồng ý, MT5 đích phải tắt trước): `start-goldlevels-demo.ps1 -Terminal live|live2 [-Lot 0.01
  -RiskPct 0 -NoFakeExit -Version GOLDLEVELS-1-DEMO] [-CheckOnly]`. Kết quả: `docs/research/152-goldlevels-reconstruction.md`.

## Wave3 65 — bản CENT10 (10% số dư), chưa triển khai

> Chỉ báo MSNR mới (06/10): nguồn và hướng dẫn ở `docs/pine/USAGE.md`,
> rà mã tham khảo ở `docs/pine/SOURCE_AUDIT.md`. Đây là nhánh nghiên cứu riêng.
> `& ./scripts/check-msnr-pine.ps1` kiểm hợp đồng dữ liệu và tạo bài kiểm
> Pine từ đúng thân hàm chỉ báo. Chạy tệp tạo ra trong Pine Editor rồi đọc
> bảng `44 / 44 PASS`; lệnh PowerShell không tự chạy Pine. Không gọi MT5.
> Công cụ còn tạo `BotVang_MSNR_Lifecycle_Check.pine` (55 ca tạo/hủy/khôi phục vùng).
> Thêm `-FixtureCsv local/msnr-indicator-20261006/history-v3/pine_fixture.csv`
> để tạo `BotVang_MSNR_RealPrice_Check.pine` (5.746 phép trên mẫu nến thật).
> Ba bài đều cần biên dịch/chạy riêng trong Pine Editor; không tạo lệnh.
> Phần vẽ bản 2 còn có `BotVang_MSNR_Display_Check.pine`: 17 ca chọn vùng/
> tên khung. Có ảnh đạt ở `local/msnr-indicator-20261006/evidence/`.
> Khi có `before-visual-v2.pine`, công cụ kiểm công thức và đếm nến đóng
> không đổi; tạo vùng/khởi đầu quan sát đã được sửa có chủ đích.
> Không gọi kiểm PowerShell là đã chạy Pine.
> `BotVang_MSNR_Expectation_Check.pine` kiểm lại các lỗi theo yêu cầu:
> cùng vùng tạo lại sau 3 đợt, nến mới nạp, vùng chồng nối chuỗi và giữ 8 vùng.
> Dùng đúng thân mã với đầu vào từng bước giá giả lập được ghi rõ; chạy trong
> Pine rồi đọc số thực tế. Ba lỗi có điều kiện phải đạt; vùng chồng nối chuỗi
> giữ quyền dò riêng theo quyết định chủ bot. Không gọi đây là đo lời/lỗ.
> `python -B -X utf8 scripts/audit-msnr-zone-visibility.py --out local/<thư mục mới>`:
> bốn mốc cố định tháng 3/9 năm 2025/2026, Classic H1/H4 chưa chạm/phá
> trong nến đã xuất. Tạo ảnh tham chiếu và bốn bài Pine theo ngày dùng đúng
> Với bản 7, dùng `--pine-source local/msnr-indicator-20261006/context-seed-v1/before.pine`
> để tái lập bài nạp ban đầu. Mặc định nguồn mới: bài kiểm RIÊNG phần
> khôi phục Classic, tập ban đầu đã xác nhận được cấp như đầu vào;
> không chạy lại toàn cửa sổ M5. Chạy riêng từng bài trong Pine Editor;
> không gọi là đo lợi nhuận/kiểm toàn chỉ báo. Từ chối ghi đè/nguồn khác mã khóa.
>
> `audit-msnr-history.py --bars <CSV M1 có sẵn> <CSV M1 kế tiếp> --out local/<thư mục mới>`
> đọc nến vàng đã xuất, đo vùng M5/H1/H4 và phản ứng cuối nến năm 2025/2026.
> Khóa mã Pine/tham số, kiểm cắt dữ liệu tại ba mốc; không chạy MT5, không
> tính lời/lỗ. Phải đối chiếu mẫu với Pine trước khi gọi số đo là kết quả
> chỉ báo. Python có pandas/numpy đi kèm ứng dụng dùng được cho công cụ này.
> Đo lại bản trước giới hạn 3: thêm
> `--pine-source local/msnr-indicator-20261006/history-v3/indicator_source.pine`;
> không sửa mã băm để gọi kết quả cũ thành kết quả luật mới.
> Thêm `--render-existing` với `--out` là thư mục lượt đã hoàn tất để vẽ
> bốn ví dụ râu/phá vùng bằng dữ liệu gốc; không chạy lại phép đo hoặc đổi luật.

Báo cáo `docs/research/65-wave3-cent10.md`, khóa `65-wave3-cent10-lock.json`.
Mã và máy thử riêng ở `local/wave3-cent10-65/` (terminal là bản sao của
`wave3-demo-55`). Chỉ dùng công cụ trong `local/wave3-cent10-65/workspace/scripts/`:

- `build.ps1`: biên dịch chỉ trong terminal cent10 (/portable), lỗi hoặc cảnh báo là dừng.
- `run-wave3-isolated.ps1 -Mode Tester -RunName <mới> -From .. -To .. -Deposit 5000 -RiskPercent 10`:
  luôn ghi Enabled=0, AllowLiveTrading=0; từ chối thư mục chạy đã có.
  Vòng 65e thêm: `-PartialRefusals N` / `-StopRefusals N` (RecoveryTest, đường H50: giả lập sàn từ chối
  chốt 50% / nâng dừng lỗ trước khi gửi) và `-Mode Probe` (script `Wave3DemoCent10ReplaceProbe`, chạy cùng
  `local/wave3-cent10-65/scripts/replace_probe_holder.py --run <RunName>` khởi động trước: đo FileMove của MT5
  khi chương trình khác đang mở tệp).
- `local/wave3-cent10-65/scripts/run_r65e_tester.py --set quick|full_a|full_b --log <jsonl>`: chạy lần lượt các ca
  máy thử vòng 65e, chờ theo PID, không mở tệp của lượt đang chạy.
- Không mở tệp của lượt đang chạy (gây lỗi lưu 5004); chỉ xem kích thước tệp.
- Các bản sao start/recovery/prepare cũ trong workspace KHÔNG dùng.

## Wave3 65 — CENT10 launcher (bật, kiểm thật, sức khỏe, quay lại H50)

Chưa triển khai. Thiếu kiểm thật trên demo nên bộ bật hiện dừng ở "thiếu biên nhận".
Mỗi bước có đổi vị thế hoặc đổi MT5 chính cần chủ dự án đồng ý riêng.

**PowerShell 5.1 và BOM.** Máy này chỉ có Windows PowerShell 5.1 (bảng mã 1252).
Mọi `.ps1` mới phải lưu UTF-8 **có BOM** (hoặc chỉ ký tự ASCII), và
`[System.Management.Automation.Language.Parser]::ParseFile` phải báo 0 lỗi.
`scripts/start-wave3-demo.ps1` (H50) không có BOM: chạy thẳng bằng 5.1 sẽ lỗi cú pháp.
Muốn chạy nó thì dùng bộ quay lại bên dưới (đọc UTF-8 rồi mới chạy).

Tệp:

- Mẫu cấu hình `lab/wave3_demo_auto_v5_cent10.json` (account_key = `PENDING_ENABLE`).
  Bản ghi build `docs/research/65-wave3-cent10-build.json` (nguồn, EX5, công cụ, khóa 65).
- Mã CENT10 đã chép vào `mql5/` với tên mới (`Wave3DemoCent10*`, `Include/BotVang/Wave3DemoCent10/`).
  Không đụng 25 tệp H50.

Các bước:

1. Kiểm thật (terminal riêng cent10, chỉ BTCUSDm, cần đồng ý riêng):
   `scripts/run-wave3-demo-recovery-cent10.ps1`.
   - Thư mục H50 `Wave3\demo_live_tests\cent10_65_v1`, giới hạn 2 bước lot:
     `PREFLIGHT`; `PLAN -Label plan -UnitCap 2`;
     `OPEN -Label A_before -UnitCap 2 -ControlledOrders`; `SNAPSHOT -Label A_after`;
     `HIT1`/`PARTIAL`/`TRAIL` (B/C/D `_before`, kèm `-ControlledOrders`), mỗi bước có `SNAPSHOT` `_after`;
     `OFFLINE -Label offline_retry`; `RECONNECT -Label reconnected`;
     `MISMATCH_LOCAL`/`_VOLUME`/`_SL` (`mismatch_*_full`);
     `CLOSE -Label cleanup -ControlledOrders`; `MISMATCH_CLOSED -Label mismatch_closed_full`.
   - Thư mục lệnh nguyên `Wave3\demo_live_tests\cent10_65_w1`, giới hạn 1 bước:
     `PREFLIGHT`; `PLAN -Label W_plan -UnitCap 1`;
     `OPEN -Label W_before -UnitCap 1 -ControlledOrders`; `SNAPSHOT -Label W_after`;
     `TARGET -Label whole_target -ControlledOrders`.
   - Mọi bước trừ PREFLIGHT cần `-AccountKey <account_key trong preflight.json>`.
     OPEN cần PLAN cùng giới hạn trong 10 phút. Preflight chỉ dùng được 30 phút.
   - PREFLIGHT báo `risk_budget`/`balance` dạng `***`; `-ShowMoney` chỉ in ra màn hình.
     Không dùng `-ShowMoney` khi đang ghi nhật ký.
2. `python -B -X utf8 scripts/prepare-wave3-demo-enable-cent10.py --evidence <...\cent10_65_v1> --whole-evidence <...\cent10_65_w1> --unit <selftest.json> [--dry-run]`:
   - ghi biên nhận ở `Common\Files\Wave3\demo\WAVE3-SETUP1-DEMO-5-CENT10\qualification.json`;
   - ghi `lab/wave3_demo_auto_v5_cent10_ready.json` và bản sao biên nhận trong `local/wave3-cent10-65/`;
   - từ chối ghi đè; không đụng tệp v4/H50.
3. `scripts/start-wave3-demo-cent10.ps1`:
   - `-CheckOnly`: chỉ kiểm mã băm/biên nhận, không ghi gì, không chạm MT5 chính.
   - `-PrepareOnly`: chỉ ghi preset/ini vào `local/wave3-cent10-65/deploy/`.
     Preset trong `MQL5\Presets` của MT5 chính chỉ ghi ở chế độ triển khai, sau khi MT5 chính đã dừng.
   - Không công tắc = triển khai: từ chối khi H50 còn lệnh, có lệnh chờ XAU, hoặc có vị thế XAU
     không phải của CENT10. PREFLIGHT chạy PLAN ngân sách trước, ảnh chụp vị thế sau cùng.
     Dừng MT5 chính rồi ĐỌC LẠI trạng thái H50: H50 vừa vào lệnh thì không mở CENT10 và báo
     chạy ngay bộ quay lại H50. Sau đó chép `Wave3DemoCent10Executor.ex5` (EX5 H50 giữ nguyên),
     mở lại, chờ tối đa 60 giây (kiểm mỗi 5 giây) cho sức khỏe OK. Lỗi thì dừng và in cách quay lại.
   - Vòng 65e: CENT10 đang chạy và đang giữ lệnh mà sức khỏe lỗi → KHÔNG dừng MT5 chính, thoát mã 3.
     Bản CENT10 vừa mở giữ lệnh mà chưa khỏe sau 60 giây → để chạy tiếp, in lỗi. Đã phải dừng mà trạng thái
     CENT10 vẫn giữ lệnh → in "CHÚ Ý: CENT10 đang giữ lệnh" và lệnh chạy lại bộ bật (không in cách quay lại H50).
4. Sức khỏe: `python -B -X utf8 scripts/check-wave3-demo-health-cent10.py`
   (mặc định thư mục CENT10). Có thêm các kiểm:
   - lệnh nguyên phải đúng 1 bước, không phần giữ, không chốt phần;
   - báo `TARGET_RETRY_LIMIT`;
   - chấp nhận giờ giá sàn đi trước giờ máy tối đa 5 giây;
   - vòng 65e: đọc mỗi tệp một lần thật nhanh rồi đóng (thử lại khi gặp lỗi chia sẻ); khi EA đang chạy
     (nhịp tim < 30 giây, alive=1) không mở `execution_state.json`, lấy trạng thái từ `demo_health.json`
     (`state_source` trong kết quả).

**Tệp đang chạy (vòng 65e).** EA thay `demo_health.json`, `demo_metadata.json`, `execution_state.json`
bằng ghi tạm + FileMove. Đo trong terminal riêng: chỉ cần một chương trình khác đang mở tệp (kể cả mở chia sẻ
đọc/ghi/xóa) là FileMove lỗi 5004. CENT10 thử lại 5 lần × 100 ms; H50 (mã khóa) không thử lại. Không mở các tệp
này bằng Notepad/Excel khi EA đang chạy; công cụ chỉ đọc nhịp tim khi EA chạy, tệp trạng thái sau khi MT5 dừng.
Kiểm H50 còn sống mà không mở tệp: `python -B -X utf8 local/wave3-cent10-65/scripts/h50_liveness_noopen.py --out <json>`.
5. Quay lại H50 (khi CENT10 không còn lệnh):
   `powershell -NoProfile -ExecutionPolicy Bypass -File local\wave3-cent10-65\rollback\run-h50-rollback.ps1 -CheckOnly`,
   rồi bỏ `-CheckOnly`. Gói `h50-rollback.zip` có EX5 H50 đang cài (`1f82cc73…`); đọc README trong gói.
   - Bộ quay lại tự dừng MT5 chính TRƯỚC, đọc lại trạng thái CENT10, rồi mới chạy bộ mở H50.
   - Lệnh CENT10 đã đóng tay hoặc chạm dừng lỗ lúc MT5 tắt (trạng thái vẫn `active=1`): thêm
     `-AcceptFlatBrokerAfterManualClose`. Bộ này kiểm sàn bằng PREFLIGHT ở terminal riêng cent10
     (không lệnh) trước và sau khi dừng; chỉ nhận khi không còn vị thế/lệnh chờ XAU; ghi
     `Common\Files\Wave3\demo_live_tests\rollback65_<ms>\rollback_decision.json`.

Kiểm:

- `python -B -X utf8 scripts/test-wave3-demo-monitor-cent10.py` (43 ca).
- `python -B -X utf8 scripts/test-wave3-demo-qualification-cent10.py` (27 ca; tự kiểm MQL5 phải đạt ≥ 410).
- `python -B -X utf8 local/wave3-cent10-65/scripts/sandbox_launcher_check.py --out <thư_mục_mới>`:
  chạy prepare và bộ bật trong thư mục giả; chỉ dùng `-CheckOnly`/`-PrepareOnly`.
- `python -B -X utf8 local/wave3-cent10-65/scripts/sandbox_toctou_check.py --out <thư_mục_mới> [--previous <thư_mục_bản_cũ>]`
  (~3 phút): chạy bộ bật (chế độ triển khai), công cụ kiểm và bộ quay lại THẬT trong thư mục giả;
  `mt5-main.ps1`, `terminal64.exe` và bộ mở H50 là bản giả (`scripts/sandbox_stub/`), không chạm
  terminal thật. 14 ca: H50/CENT10 vào lệnh trong lúc dừng, đóng tay, sàn còn lệnh, thứ tự PREFLIGHT.
  Vòng 65e thêm 5 ca (~6 phút tổng): K0 CENT10 chạy khỏe trong khi tệp trạng thái bị khóa hẳn; K1 CENT10 đang chạy
  giữ lệnh nguyên `target_attempts=3`; K2/K3 bản vừa mở giữ lệnh có/không ghi nhịp tim; R7 bộ quay lại khi CENT10
  đang chạy và tệp trạng thái bị khóa tới lúc dừng.
- `python -B -X utf8 local/wave3-cent10-65/scripts/mutation_check.py --prefix <mới> --out <json> [--only ...]`:
  đưa lại từng lỗi cũ vào workspace, tự kiểm phải bắt được, rồi khôi phục đúng từng byte (sau đó biên dịch lại hết).
- `python -B -X utf8 local/wave3-cent10-65/scripts/sync_repo_cent10.py --out <json>`: chép mã CENT10 đã kiểm từ
  workspace vào `mql5/` của repo (chỉ tệp tên `Cent10`; lõi `Wave3` phải giống hệt, không chép).
- `python -B -X utf8 local/wave3-cent10-65/scripts/write_candidate_build.py` rồi `write_build_65e.py`: ghi
  `candidate-build.json`, `test-tools-build.json`, mẫu `lab/wave3_demo_auto_v5_cent10.json` và bản ghi build.

## Wave3 62 — thử dừng lỗ ngắn (V0–V3), chỉ nghiên cứu

Khóa: `docs/research/62-wave3-short-stop-lock.json`. Báo cáo:
`docs/research/62-wave3-short-stop.md`. Dùng lại mã đã khóa, không sửa.

- `python -B -X utf8 scripts/test-wave3-shortstop.py`: 19 ca kiểm, có kiểm
  đầu độc dữ liệu tương lai (~4–5 phút).
- `python -B -X utf8 scripts/research-wave3-shortstop.py m1 --out <thư_mục_mới>`:
  chạy 2023–2026 trên nến M1; tự dừng nếu V0 không khớp vòng 57.
- `python -B -X utf8 scripts/research-wave3-shortstop.py ticks --out <cùng_thư_mục>`:
  chạy giá thật 2026 từ `Wave3/clean_20261002_v1`. Không ghi đè lượt cũ.

## Ba chiến lược — mốc M1 đã kiểm riêng

S1 khóa H50, dừng tối ưu; S2/S3 chỉ quan sát. M1 là hợp đồng dữ liệu,
không phải chuyển S1 sang nến M1. Báo cáo:
`docs/BOTVANG_3_STRATEGY_M1_CONTRACT_REPORT.md`.

- `python -B -X utf8 scripts/check-s1-integrity.py`: chỉ đọc 35 tệp khóa và
  25 bản sao, không mở nhật ký đang được S1 ghi.
- `python -B -X utf8 scripts/check-no-order-path.py`: kiểm phụ thuộc mã mới.
- `python -B -X utf8 scripts/test-botvang3-m1-tools.py`: 10 ca kiểm công cụ.
- `& ./scripts/build-botvang3-isolated.ps1`: chặn MT5 chính, biên dịch trong
  terminal kiểm; không dùng `build.ps1` mặc định ở kho chính.
- `& ./scripts/run-botvang3-isolated.ps1 -RunName M1_<ten_moi>`: chạy bài
  kiểm với giao dịch tắt, ghi vào `Wave3/shadow_tests/`. Không ghi đè lượt cũ.

Mã mới ở `local/botvang3-m1/workspace/`. Chưa có EA S2/S3 sinh tín hiệu.
S1 tiếp tục chạy phiên H50 hiện tại; không làm lại mốc thu hoặc bộ đếm.

### M2 — S1 trong bộ chỉ quan sát riêng

`docs/BOTVANG_3_STRATEGY_M2_S1_SHADOW_REPORT.md` ghi kết quả và các ca API
còn thiếu. Không dùng kết quả mô phỏng này để thay EA S1 đang chạy.

- `build-botvang3-isolated.ps1 -Milestone M2`: biên dịch EA mới, bài kiểm
  và đúng bản đối chứng H50 vào terminal riêng; ghi nguồn/EX5 vào biên nhận.
- `run-botvang3-isolated.ps1 -Mode M2Unit -RunName M2_<ten_moi>`: kiểm MQL5.
- `-Mode M2Baseline` hoặc `-Mode M2Shadow`: chạy cùng đoạn báo giá thật
  04–23/01/2026. Đối chứng ở chế độ quan sát, không gửi lệnh demo.
- `compare-s1-shadow-parity.py --baseline <thu_muc_doi_chung> --shadow <thu_muc_moi> --out <json>`:
  so dữ liệu mô phỏng và nhật ký chung. Chặn khi terminal kiểm còn chạy.
- `test-s1-shadow-parity.py`: 9 ca kiểm công cụ so, gồm dữ liệu thiếu,
  nhật ký trùng, sai chiến lược và cố so khi máy thử chưa kết thúc.

Tất cả `RunName` phải mới. Không ghi đè lượt kiểm cũ. Công cụ chạy M2 lưu
thêm cấu hình/mã băm tại `local/botvang3-m1/runs/`. S2/S3 chưa triển khai.

### Kiểm API M2 và phần dữ liệu/trạng thái M3

- `prepare-botvang3-api-probes.py`: tạo bản kiểm từ thân mã S1 nguyên vẹn;
  chỉ đổi tên lớp và chỗ gọi API. `--check` từ chối bản đã sửa thủ công.
  Không được nhập `Multi/Test/` từ EA; công cụ kiểm phụ thuộc sẽ chặn.
- `test-botvang3-api-probes.py`: 6 ca kiểm thân mã và ranh giới script/EA.
- `build-botvang3-isolated.ps1 -Milestone M2Api`, rồi
  `run-botvang3-isolated.ps1 -Mode M2Api -RunName M2_api_<ten_moi>`.
  Đây là dựng trả về API trong MQL5, không phải cắt mạng máy chủ thật.
- `check-botvang3-research-locks.py`: kiểm khóa 60/61, SPEC tương ứng và
  hai nguồn M1. Không mở kết quả chiến lược.
- `build-botvang3-isolated.ps1 -Milestone M3Market`, rồi
  `run-botvang3-isolated.ps1 -Mode M3Market -RunName M3_market_<ten_moi>`.
- `compare-botvang3-market.py --folder <ket_qua_M3Market> --out <json>`:
  so nến/chỉ báo/đỉnh đáy/trạng thái M15 với Python, chỉ dùng dữ liệu dựng.
  Chạy sau khi terminal kiểm kết thúc. `wave3_next_regime.py` là tham
  chiếu nghiên cứu, không phải chuyển bot sang Python.

## Wave3 57 — S1 50/50 đang chạy

Hiện hành: `WAVE3-SETUP1-DEMO-4-H50`, EA 1.03. Đã bật 00:17:58 ngày
05/10/2026 theo yêu cầu đổi quản lý. Tổng lot làm tròn xuống số chẵn bước
lot, tối thiểu 0,02; hai nửa phải hợp lệ. Chốt 50% tại +2R, giữ 50%.

`python -B -X utf8 scripts/check-wave3-demo-health.py --root "$env:APPDATA\MetaQuotes\Terminal\Common\Files\Wave3\demo\WAVE3-SETUP1-DEMO-4-H50"`

`python -B -X utf8 scripts/analyze-wave3-demo.py --root "$env:APPDATA\MetaQuotes\Terminal\Common\Files\Wave3\demo\WAVE3-SETUP1-DEMO-4-H50" --out docs/research/demo/latest-summary.md`

`& ./scripts/start-wave3-demo.ps1` mở đúng H50; nếu đang khỏe thì không mở
thêm. Cấu hình `lab/wave3_demo_auto_v4_h50.json`, mã băm ở báo cáo 57.
Không tự chạy kiểm có thay đổi vị thế trong lúc bot thu dữ liệu.

- `compare-wave3-h50-history.py` tính riêng tác động tỷ lệ trên đường giá
  H70 đã có, không giả là chạy lại toàn bộ báo giá.
- `compare-wave3-h50-native.py` so tín hiệu, thời điểm quản lý và công thức
  chốt phần giữa hai lượt MT5; báo riêng R và tiền do khối lượng khác.
- Mã/bài kiểm riêng ở `local/wave3-h50-57/workspace`; máy thử tái sử dụng
  terminal riêng `local/wave3-demo-55/terminal`, không đóng MT5 chính.
- `run-wave3-demo-recovery.ps1` nhận `-CandidateManifest` và
  `-TestToolsManifest` để khóa đúng nguồn/EX5 kiểm. Không dùng mặc định cũ
  để kiểm bản H50. Các ca đã có kết quả không được ghi đè.
- `prepare-wave3-demo-enable.py` hiện chỉ tạo H50 với bằng chứng đúng bản;
  từ chối ghi đè phiên đã chạy.
- Công cụ quan sát H70 cũ giữ để truy vết. `freeze-wave3-forward.py verify`
  sẽ từ chối nguồn quản lý/MASTER mới theo thiết kế; không sửa manifest cũ.
  Launcher H50 dùng đọc tài khoản riêng và không tự chuyển về observer cũ.

## Wave3 56 — lịch sử bản demo 3

Ở vòng 56: `WAVE3-SETUP1-DEMO-3`, XAUUSDm/M5, rủi ro 0,25%.
Đã bật lúc 20:57:18 ngày 04/10/2026 theo yêu cầu deploy, sau kiểm khôi phục
BTC trực tiếp. Lõi/MASTER giữ nguyên.

`python -B -X utf8 scripts/check-wave3-demo-health.py --root "$env:APPDATA\MetaQuotes\Terminal\Common\Files\Wave3\demo\WAVE3-SETUP1-DEMO-3"`

`python -B -X utf8 scripts/analyze-wave3-demo.py --root "$env:APPDATA\MetaQuotes\Terminal\Common\Files\Wave3\demo\WAVE3-SETUP1-DEMO-3" --out docs/research/demo/latest-summary.md`

`& ./scripts/start-wave3-demo.ps1` mở đúng bản 3; đang khỏe thì không mở thêm.
Cấu hình `lab/wave3_demo_auto_v3.json`. Không đổi mã nguồn/EX5 đã khóa.

- `run-wave3-demo-recovery.ps1` dùng terminal riêng cho kiểm có kiểm soát,
  đọc phiên bản/mã băm, tài khoản demo, vị thế và thời gian bằng chứng.
  `-ControlledOrders` chỉ dành cho kiểm đã được yêu cầu. Không tự chạy lại
  trong lúc bot thu dữ liệu; BTC không phải chiến lược tự chạy.
- `test-wave3-demo-qualification.py` có 7 ca từ chối bằng chứng sai.
  `prepare-wave3-demo-enable.py` hiện tạo bản 3 và từ chối ghi đè phiên đã chạy.
- Bản 2 và dữ liệu cũ được giữ; gói quay lui
  `local/wave3-demo-56/demo2-rollback.zip`. Báo cáo và mã băm ở vòng 56.
- Không chạy `start-wave3-forward.ps1` hoặc bộ kiểm 50–53 lên MT5 chính
  khi đang thu demo: chúng có thể đóng bot và tắt giao dịch.

## Wave3 55 — lịch sử kiểm bản sửa trước triển khai

Mã và bài kiểm ở `local/wave3-demo-55/workspace/`. Xem báo cáo 55 và
`local/wave3-demo-55/candidate-build.json`. Không chép đè bản đang cài.
Chạy từ thư mục `workspace` này: `scripts/build.ps1 -DataDir` phải trỏ tới
`C:\Users\NTD\Desktop\BotTradeEA\local\wave3-demo-55\terminal`.
`scripts/run-wave3-isolated.ps1` trong bản sửa chỉ chạy terminal riêng,
không đóng MT5 chính. Dùng tên lượt mới, đọc kết quả JSON/CSV sau chạy.
Giữ gói `wave3-demo-3-reviewed-v2.zip`; trước bật bản 3 phải có bằng chứng
khôi phục trên máy chủ demo tương ứng. Không dùng dữ liệu máy thử để bật.

## Wave3 53 — lịch sử demo 2 và kiểm khôi phục

Ở vòng 53: `WAVE3-SETUP1-DEMO-2`, XAUUSDm/M5, rủi ro 0,25%.
Đã bật theo yêu cầu Phase 53 sau kiểm máy chủ demo bằng BTC.
Không chạy công cụ vòng 50–52 có đóng MT5 khi đang thu demo.

```powershell
python -B -X utf8 scripts/check-wave3-demo-health.py --root "$env:APPDATA\MetaQuotes\Terminal\Common\Files\Wave3\demo\WAVE3-SETUP1-DEMO-2"
python -B -X utf8 scripts/analyze-wave3-demo.py --root "$env:APPDATA\MetaQuotes\Terminal\Common\Files\Wave3\demo\WAVE3-SETUP1-DEMO-2" --out docs/research/demo/latest-summary.md
& ./scripts/start-wave3-demo.ps1
```

- Công cụ mở kiểm mã nguồn/EX5, bằng chứng khôi phục, tài khoản demo và
  vị thế đúng chủ. Đang chạy khỏe thì không khởi động thêm; `-Restart` mới
  chủ động khởi động lại. Không tự xóa trạng thái có vị thế.
- `prepare-wave3-demo-enable.py --evidence <thư mục ca kiểm> --unit <selftest.json>`
  so từng trường/băm bằng chứng và tạo cấu hình. Từ chối ghi đè tập demo đã chạy.
- `probe-wave3-demo.ps1 -Symbol BTCUSDm` đọc demo; **có đóng/mở MT5**.
  `test-wave3-demo-live.ps1` dùng hồ sơ riêng, kiểm máy chủ, khôi phục observer
  và tắt giao dịch sau mỗi ca; không dùng lúc đang thu demo mới.
- Script kiểm có `PREFLIGHT/PLAN/OPEN/HIT1/PARTIAL/TRAIL/SNAPSHOT/OFFLINE/RECONNECT`
  và `MISMATCH_*`, `CLOSE`. Phải có `-ControlledOrders` cho thao tác vị thế.
  BTC chỉ được chọn trong script này, không mở chiến lược BTC trong EA.
- Ca dựng +1R/+2R và dừng mới chỉ kiểm nhớ trạng thái. Nhãn `LIVE_DEMO_TEST`
  không được tính vào mốc 25/50/100 mẫu mới.
- Kiểm mã/bộ đọc: `test-wave3-demo.py`, `test-wave3-demo-monitor.py`.
  `test-wave3-demo-monitor.ps1` có đổi phiên MT5, chỉ dùng trong bảo trì đã định.
- Báo cáo: `docs/research/53-wave3-demo-recovery-and-enable.md`.

## Wave3 52 — phần gửi lệnh demo ban đầu

Mã mới nằm riêng ở `Wave3Demo/`; không sửa bản quan sát đã khóa.
Mặc định chỉ quan sát. Không dùng preset máy thử trên biểu đồ tài khoản.

```powershell
& ./scripts/build.ps1 -Target @('Experts\BotVang\Wave3DemoExecutor.mq5','Experts\BotVang\Wave3DemoRecoveryTest.mq5','Scripts\BotVang\Wave3DemoSelfTest.mq5')
python -B -X utf8 scripts/test-wave3-demo.py
& ./scripts/test-wave3-demo.ps1 -Mode Unit -Folder 'Wave3\demo_tests\unit52_v3'
& ./scripts/test-wave3-demo.ps1 -Mode Tester -SetFile lab/wave3_demo_tester_auto.set -From 2026.01.04 -To 2026.01.24
& ./scripts/test-wave3-demo.ps1 -Mode Tester -Expert Wave3DemoRecoveryTest -SetFile lab/wave3_demo_tester_recovery.set
& ./scripts/test-wave3-demo.ps1 -Mode Tester -SetFile lab/wave3_demo_tester_observe.set -To 2026.01.09
& ./scripts/test-wave3-demo.ps1 -Mode Tester -SetFile lab/wave3_demo_tester_delay.set -DelayMs 500
& ./scripts/test-wave3-demo.ps1 -Mode Tester -SetFile lab/wave3_demo_tester_small.set -Deposit 10000 -ExpectedSkipReason H70_VOLUME_UNAVAILABLE
```

Bài kiểm dùng công cụ MT5 đã có và khôi phục observer trong `finally`.
Tên thư mục đã dùng là bằng chứng, đổi tên khi chạy lượt mới.
Không có lệnh bật DEMO_AUTO cho tài khoản kết nối trong phase này.

- Các tên trên là lượt đã dùng: đổi `InpFolder` trong bản sao preset trước
  khi chạy lại. Công cụ từ chối ghi đè thư mục máy thử.
- Chốt 70/30 chính xác; nếu rủi ro 0,25% không đủ khối lượng thì bỏ lệnh.
- Kết quả máy thử phải qua đọc nhật ký/trạng thái, không chỉ có mã thoát 0.
- `compare-wave3-demo.py --root <thư mục lượt kiểm> --out <thư mục kết quả>`
  xuất bảng ghép từng tín hiệu: giá mở/đóng, chênh lệch, trượt giá, độ trễ,
  R theo giá và R sau phí, BUY/SELL riêng.
- Khôi phục trong máy thử dựng lại toàn bộ phần xử lý từ file, giữ vị thế
  của máy thử. Không gọi đây là đã tắt/mở MT5 với vị thế ở sàn demo.
- Báo cáo: `docs/research/52-wave3-demo-execution.md`.

## Wave3 51 — bản chỉ quan sát đã khóa và dữ liệu mới

Cấu hình đang dùng: `lab/wave3_forward_v2.json`. Bản: `WAVE3-SETUP1-FWD-2`.
Bản 1 được giữ nguyên để truy vết lỗi 51-001 về nút giao dịch tự động.
`prepare` chỉ dùng trước khi khóa, `seal` chỉ dùng sau kiểm chứng. Sau khi có
`docs/research/51-wave3-forward-build-v2.json`, công cụ từ chối thay mã/bản nhị phân.
Không biên dịch lại hoặc sửa source sau khi khóa; sửa lỗi phải ghi vấn đề và đổi bản.

```powershell
python -B -X utf8 scripts/test-wave3-forward.py
python -B -X utf8 scripts/test-wave3-observer.py
python -B -X utf8 scripts/freeze-wave3-forward.py prepare
& ./scripts/build.ps1 -Target @('Experts\BotVang\Wave3Observer.mq5','Scripts\BotVang\Wave3ForwardVerify.mq5')
& ./scripts/test-wave3-forward-mt5.ps1 -Root 'Wave3\forward_tests\restart51_v2'
& ./scripts/test-wave3-forward-connection.ps1 -Root 'Wave3\forward_tests\connection51_v1'
python -B -X utf8 scripts/freeze-wave3-forward.py seal
python -B -X utf8 scripts/freeze-wave3-forward.py verify
& ./scripts/start-wave3-forward.ps1
python -B -X utf8 scripts/check-wave3-forward-health.py
python -B -X utf8 scripts/analyze-wave3-forward.py
python -B -X utf8 scripts/check-wave3-forward-parity.py
```

- Không chạy lại tên thư mục TEST đã dùng. Các bài kiểm dùng dữ liệu ghi rõ
  `TEST`; mặc định công cụ không cho tính chúng thành kết quả mới.
- `start-wave3-forward.ps1` kiểm bản khóa, gắn EA bằng cấu hình khởi động
  chính thức của MT5, XAUUSDm/M5, giao dịch tự động tắt. `-Restart` thử mở lại;
  `-PrepareOnly` chỉ tạo cấu hình. Không gắn thêm nếu đúng bản đang hoạt động.
- Phải dùng lại lệnh khởi động trên sau khi đóng MT5/khởi động máy.
  Biểu đồ mở qua `StartUp` không được MT5 tự lưu như biểu đồ thông thường.
  Không tạo tác vụ chạy cùng Windows trong phase này.
- Nhật ký mới: `Common\Files\Wave3\forward\WAVE3-SETUP1-FWD-2`.
  Nhịp báo hoạt động 300 giây; không có tùy chọn bật lệnh.
- Kiểm sức khỏe trả mã 0/1/2 tương ứng OK/WARNING/ERROR; dùng `--json-out`
  để lưu bằng chứng. Kết nối đã phục hồi không bị giữ cảnh báo cũ vô thời hạn.
  Bản 2 kiểm trạng thái nút giao dịch tự động thật; `Enabled=0` được kiểm trên MT5.
- Phân tích xuất `docs/research/forward/latest-summary.md` và JSON.
  Không có mẫu thì R/lệnh ghi chưa có mẫu. Mốc 25/50 chỉ kiểm kỹ thuật;
  100 mới bắt đầu xem xét chiến lược, không tự sửa luật.
- Kiểm từng tín hiệu dùng seed + nến/báo giá đã ghi, cùng Python tham chiếu.
  Chờ M1 chứa giá vào đóng; mỗi lần giữ một thư mục bằng chứng riêng, kết quả
  mới nhất ở `local/wave3-forward-51/parity-latest/summary.json`.
- `--allow-test --root <thư mục TEST> --out <đường dẫn riêng>` chỉ dùng kiểm
  công cụ. TEST không được đạt các mốc đánh giá forward.
- Bài kiểm kết nối dùng proxy tạm không có dịch vụ, chỉ tác động MT5 chính,
  rồi khôi phục kết nối trực tiếp trong `finally`; không đổi card mạng/tường lửa.
- Không chạy các bài kiểm MT5 khi đang treo thu trừ một lần kiểm được chủ động
  lên kế hoạch: chúng đóng/mở terminal. Health/analyzer/parity chỉ đọc dữ liệu.
- Hướng dẫn và kết quả: `docs/research/51-wave3-forward-observer-deployment.md`.

## Wave3 50 — EA chỉ quan sát, so Python/MQL5

Khóa: `docs/research/50-wave3-setup1-freeze-lock.json`.
Không có tham số bật giao dịch. Không dùng `.set` máy thử khi thu dữ liệu mới.

```powershell
python -B -X utf8 scripts/test-wave3-observer.py
python -B -X utf8 scripts/test-wave3-clean.py
python -B -X utf8 scripts/prepare-wave3-observer.py --out local/wave3-observer-50/python_m1
python -B -X utf8 scripts/prepare-wave3-observer.py --ticks --out local/wave3-observer-50/python_tick
python -B -X utf8 scripts/prepare-wave3-observer.py --fixtures --out local/wave3-observer-50
& ./scripts/build.ps1 -Target @('Experts\BotVang\Wave3Observer.mq5','Scripts\BotVang\Wave3ObserverVerify.mq5','Scripts\BotVang\Wave3ObserverSelfTest.mq5','Scripts\BotVang\Wave3ObserverRestartVerify.mq5')
& ./scripts/run-script.ps1 -Script 'BotVang\Wave3ObserverVerify' -Period M1 -Params 'InpFolder=Wave3\observer_parity_v2\mql_m1;InpMode=M1'
& ./scripts/run-script.ps1 -Script 'BotVang\Wave3ObserverVerify' -Period M1 -Params 'InpFolder=Wave3\observer_parity_v2\mql_tick;InpMode=TICK'
$wave3Common = Join-Path $env:APPDATA 'MetaQuotes\Terminal\Common\Files'
python -B -X utf8 scripts/compare-wave3-mql5-python.py --python local/wave3-observer-50/python_m1 --mql5 "$wave3Common\Wave3\observer_parity_v2\mql_m1" --out local/wave3-observer-50/parity_m1_v2
python -B -X utf8 scripts/compare-wave3-mql5-python.py --python local/wave3-observer-50/python_tick --mql5 "$wave3Common\Wave3\observer_parity_v2\mql_tick" --out local/wave3-observer-50/parity_tick_v2
& ./scripts/run-script.ps1 -Script 'BotVang\Wave3ObserverSelfTest' -Params 'InpFolder=Wave3\observer_tests_v4;InpPrefix=true'
```

- Đổi tên thư mục cho lượt mới; bộ xuất đối chứng không ghi đè kết quả cũ.
  Các tên trên là bằng chứng đã có, không chạy đè.
- `prepare` tạo `Common\Files\Wave3\observer\seed_m1.bin`; seed bất biến
  gồm M1 + tick_volume. `--ticks` tạo danh sách các ngày báo giá thật.
  `--fixtures` tạo đoạn giá kiểm khởi động lại và seed chỉ đến trước 04/01/2026.
- `SelfTest` so toàn bộ trạng thái ở 1.323.036 mốc M1 với bản chỉ có dữ liệu
  tới từng mốc; thử dừng/chốt/hết hạn, lỗi dữ liệu, khóa tệp và khóa phiên.
- `RestartVerify`: cùng `InpRoot`, chạy `InpMode=BASE;InpStage=4`, rồi
  `InpMode=RESTART;InpStage=1`, `2`, `3`, `4` bằng các lần gọi riêng.
  Mỗi lần MT5 đóng/mở; đổi `-Period M1/M5` giữa các lần.
  `InpMode=CRASH;InpStage=4` thử nhật ký báo giá đi trước JSON.
  `InpCapturePanel=true` chụp bảng thông tin để kiểm bằng mắt (chỉ trong script thử).
- Chạy chính EA: dùng `scripts/run-tester.ps1` với
  `lab/wave3_observer_smoke.set`, ngày 04–07/01/2026, `-Model 4 -Period M1`;
  giữ nguyên thư mục, tiếp ngày 06–08/01 với M5, rồi 08–09/01 với M5.
  Đây là kiểm khôi phục và nạp nến mới, không phải giao dịch tài khoản.
- Sau máy thử:
  `prepare-wave3-observer.py --native-window <thư mục kết quả> --out <thư mục mới>`
  tạo đối chứng theo mốc bắt đầu quan sát; `scope.json` nêu rõ tín hiệu/sự kiện
  trước lúc mở EA bị loại khỏi phép so này. Sau đó dùng công cụ diff như trên.
- Bằng chứng: `local/wave3-observer-50/`; báo cáo/hướng dẫn chạy theo giá mới:
  `docs/research/50-wave3-setup1-freeze-and-ea-observer.md`.

## Wave3 49 — kiểm tra hoạt động báo giá ở nến phá đỉnh BUY

Khóa: `docs/research/49-wave3-buy-breakout-volume-lock.json`.
Giữ nguyên Setup 1 / E3 / P0, không loại nhóm hồi B2. Công thức và nến phá
khớp `wave3_loss_features.py`: volume bar M5 / trung bình 20 bar M5 trước đó,
không gồm chính nến phá và không thay bằng số báo giá thô.

```powershell
python -B -X utf8 scripts/test-wave3-breakout-volume.py
python -B -X utf8 -u scripts/research-wave3-breakout-volume.py run --out local/wave3-breakout-volume-20261003-final
python -B -X utf8 -u scripts/research-wave3-breakout-volume.py audit --out local/wave3-breakout-volume-20261003-final
python -B -X utf8 scripts/analyze-wave3-breakout-volume.py --run local/wave3-breakout-volume-20261003-final
python -B -X utf8 -u scripts/research-wave3-breakout-volume.py run --out local/wave3-breakout-volume-20261003-reproduce
python -B -X utf8 scripts/analyze-wave3-breakout-volume.py --run local/wave3-breakout-volume-20261003-reproduce
python -B -X utf8 scripts/report-wave3-breakout-volume.py --run local/wave3-breakout-volume-20261003-final
```

- Chạy lại phải dùng thư mục mới. Trước phân tích, `discovery_gate.json` phải đạt:
  189 BUY V2, 103 dừng gốc, cùng danh sách và kết quả vòng 46; sai thì dừng.
- `wave3_breakout_volume.py` chỉ đọc dữ liệu đã biết. Nhóm V0–V4 khóa tại
  0,50 / 0,75 / 1,25 / 1,50. `MISSING` vẫn nằm trong toàn bộ BUY.
- Dùng lại hàm tính kết quả/tổng hợp đã kiểm từ vòng 48, không sửa các file cũ.
  Chọn 140 lệnh năm 2026 trên cả mua/bán rồi lấy 74 BUY, ở mức cơ bản và chi phí nặng.
- `bin_metrics.csv`, `contrasts.csv`, `leave_one_year_out.csv` chứa toàn bộ
  nhóm/năm/tháng, trung vị, bỏ lệnh lớn và độ bất định. `breakout_shape_comparison.csv`
  so chín đặc điểm hình nến sẵn có, không thêm ngưỡng hoặc bộ lọc.
- `what_if_remove_V2.csv` chỉ bỏ khỏi danh sách cũ, không có lệnh thay thế:
  ghi `WHAT_IF_ONLY`. `M1_tick_BUY_parity.csv` ghi từng chênh lệch M1/tick.
- Hai lượt phải khớp từng byte ở 12 CSV chính. Báo cáo:
  `docs/research/49-wave3-buy-breakout-volume-validation.md`.
  Sau vòng này dừng tối ưu lịch sử Setup 1; chưa sửa MASTER SPEC hoặc viết EA trong vòng 49.

## Wave3 48 — kiểm tra tỷ lệ hồi BUY, không thêm bộ lọc

Khóa: `docs/research/48-wave3-buy-pullback-ratio-lock.json`.
Giữ E3/P0/H70 sạch để khớp phát hiện vòng 46. Tỷ lệ `(H2-L2)/(H2-H1)`
được chia B0–B4 tại 0,25 / 0,50 / 1,00 / 1,50. Giữ nguyên cách vòng 46
đánh dấu cấu trúc không phải nhịp hồi hợp lệ; lưu riêng `INVALID`, không xóa lệnh gốc.

```powershell
python -B -X utf8 scripts/test-wave3-pullback-ratio.py
python -B -X utf8 -u scripts/research-wave3-pullback-ratio.py run --out local/wave3-pullback-ratio-20261003
python -B -X utf8 -u scripts/research-wave3-pullback-ratio.py audit --out local/wave3-pullback-ratio-20261003
python -B -X utf8 scripts/analyze-wave3-pullback-ratio.py --run local/wave3-pullback-ratio-20261003
python -B -X utf8 -u scripts/research-wave3-pullback-ratio.py run --out local/wave3-pullback-ratio-20261003-reproduce
python -B -X utf8 scripts/analyze-wave3-pullback-ratio.py --run local/wave3-pullback-ratio-20261003-reproduce
python -B -X utf8 scripts/report-wave3-pullback-ratio.py --run local/wave3-pullback-ratio-20261003
```

- `run` dùng thư mục mới, tái tạo tín hiệu và kết quả từ dữ liệu gốc có mã băm;
  kiểm khớp P0 trước khi phân tích. Tick tái chạy 235 tín hiệu mua/bán ở mức cơ bản
  và chi phí kết hợp, chọn theo một nhóm toàn cục rồi tách BUY.
- `wave3_pullback_ratio.py` không đọc kết quả lệnh. `audit` kiểm từng thời điểm
  xác nhận BUY, cắt vật lý cả chuỗi tại 24 mốc và thay giá tương lai để tìm sai lệch.
- `bin_metrics.csv` đủ nhóm/năm/tháng; `contrasts.csv` gồm đối chiếu, trung vị,
  bỏ lệnh cực đoan và độ bất định; `leave_one_year_out.csv` bỏ lần lượt từng năm.
- `what_if_remove_B2.csv` chỉ bỏ lệnh khỏi danh sách đã chọn, không cho tín hiệu
  khác vào thay; tách riêng BUY và toàn danh mục. Không phải bộ lọc mới trong bot.
- `actual_partial_quote_sensitivity.csv` kiểm riêng cách chốt giá thực đã duyệt
  ở vòng 47; không trộn vào kết quả WAVE3-CLEAN chính.
- Báo cáo: `docs/research/48-wave3-buy-pullback-ratio-validation.md`.
  Dữ liệu lịch sử đã dùng phát hiện giả thuyết; không gọi là mẫu độc lập chưa xem.

## Wave3 47 — bảo vệ sau +1R, giữ E3 làm đối chứng

Khóa trước khi chạy: `docs/research/47-wave3-profit-protection-lock.json`.
P0 giữ nguyên; P1 dừng hòa giá vào; P2 giữ +0,25R; P3 chốt 25% tại +1R,
52,5% vị thế gốc tại +2R, còn 22,5% chạy theo sóng. Không sửa mã gốc hoặc MASTER SPEC.

```powershell
python -B -X utf8 scripts/test-wave3-protection.py
python -B -X utf8 -u scripts/research-wave3-protection.py m1 --out local/wave3-protection-20261003-final
python -B -X utf8 -u scripts/research-wave3-protection.py tick --out local/wave3-protection-20261003-final
python -B -X utf8 -u scripts/research-wave3-protection.py audit --out local/wave3-protection-20261003-final
python -B -X utf8 scripts/report-wave3-protection.py --run local/wave3-protection-20261003-final
```

- Chạy lại dùng tên thư mục mới. Tick và kiểm cắt dữ liệu lưu từng tín hiệu;
  chỉ tiếp tục lượt bị ngắt khi mã băm mã/dữ liệu vẫn khớp.
- `wave3_protection.py` mở rộng quản lý H70 sạch; tín hiệu và dừng ban đầu dùng nguyên vòng 43.
  Mọi P0 phải khớp từng lệnh với bản sạch; sai thì dừng. Không có phần gửi lệnh.
- Giá thật 2026 dùng dữ liệu đã xuất đủ, kiểm cả 11 mức độ trễ/chi phí.
  M1 chưa rõ thứ tự giữ `AMBIGUOUS`, loại R khỏi bảng chính và giữ chỗ tới hạn.
- `all_metrics_by_period.csv` đủ năm/tháng/mua/bán/mức chi phí; `paired_P0.csv`
  giải thích từng lệnh được cứu hoặc mất lãi; `m1_vs_tick.csv` ghi từng chênh lệch.
- Báo cáo: `docs/research/47-wave3-profit-protection-after-1R.md`.

Bổ sung theo yêu cầu chi tiết: giữ nguyên P0 cũ để kiểm khớp, rồi so P0–P3
với giá chốt phần thực có thể khớp. Khóa bổ sung ở
`docs/research/47-wave3-profit-protection-supplement-lock.json`.

```powershell
python -B -X utf8 scripts/test-wave3-protection-fills.py
python -B -X utf8 -u scripts/supplement-wave3-protection.py --out local/wave3-protection-20261003-supplement
python -B -X utf8 -u scripts/supplement-wave3-protection.py --out local/wave3-protection-20261003-supplement-reproduce
python -B -X utf8 scripts/report-wave3-protection-supplement.py --run local/wave3-protection-20261003-supplement --base-report local/wave3-protection-20261003-supplement/base_report.md --report docs/research/47-wave3-profit-protection-after-1R.md
```

- Hai lệnh tính lại dùng thư mục mới; không ghi đè dữ liệu cũ. `base_report.md`
  là bản báo cáo trước khi nối phần bổ sung, đã lưu để tái lập.
- `wave3_protection_fills.py` tính lại đúng khoản chốt tại thời điểm sự kiện đã
  được mô phỏng causal. Dùng Bid/Ask thật cho tick; M1 chỉ sửa giá mở phút,
  chốt bên trong phút vẫn ghi rõ là xấp xỉ. Đường dừng và danh sách lệnh không đổi.
- `supplement_metrics.csv`: đủ tỷ lệ thắng/dừng gốc/+1R, năm/tháng/mua/bán/chi phí.
  `path_groups.csv`: nhóm đường giá P0 sau +1R. `rescue_metrics.csv`: R cứu, R mất,
  chênh ròng và dừng mới; `actual_partial_fills.csv`: từng báo giá chốt được dùng.
- So mã băm mọi CSV do hai lượt tạo trước khi kết luận; trạng thái vòng 47 ghi
  cuối báo cáo là `KEEP_P0`. Không cập nhật MASTER SPEC hoặc tạo EA.

## Wave3 46 — tìm liên hệ với lệnh E3 thua, không thêm bộ lọc

Khóa: `docs/research/46-wave3-loss-root-cause-lock.json`. Dùng đúng 685 lệnh E3 được chọn,
giữ nguyên tín hiệu/M4/dừng/H70/thời hạn/một nhóm vị thế. Feature lúc vào và đường giá sau lệnh lưu riêng.

```powershell
python -B -X utf8 scripts/test-wave3-loss.py
python -B -X utf8 -u scripts/research-wave3-loss.py prepare --out local/wave3-loss-20261003
python -B -X utf8 -u scripts/research-wave3-loss.py tick --out local/wave3-loss-20261003
python -B -X utf8 -u scripts/research-wave3-loss.py audit --out local/wave3-loss-20261003
python -B -X utf8 -u scripts/research-wave3-loss.py prepare --out local/wave3-loss-20261003-reproduce
python -B -X utf8 scripts/analyze-wave3-loss.py --run local/wave3-loss-20261003
python -B -X utf8 scripts/report-wave3-loss.py --run local/wave3-loss-20261003
```

- Khi chạy lại, chọn thư mục mới; các kết quả chính từ chối ghi đè. `audit` lưu mốc đạt với mã băm
  trong `feature_prefix/`; lượt bị ngắt có thể tiếp tục nếu mã/dữ liệu không đổi.
- `wave3_loss_features.py` chỉ đọc giá/đỉnh đáy/volume đã biết tại điểm vào; không đọc kết quả lệnh.
  Đo cản ngang đã xác nhận M15/M30/H1/H4, nhịp phá/hồi, khoảng dừng và giờ phiên.
- Hình học lịch sử dùng Bid mở phút (`BID_OPEN_PROXY`), tránh coi spread cả phút là dữ liệu đã biết;
  riêng tick 2026 dùng giá Ask/Bid khớp thật. Kết quả R gốc giữ nguyên, không trộn hai loại feature.
- `wave3_loss_paths.py` đo MFE/MAE sau lệnh: M1 có cận chắc chắn/có thể khi thứ tự phút thoát chưa rõ;
  tick đo tới đúng báo giá thoát. Hết hạn ở đầu phút không được đọc cao/thấp cả phút đó.
- `analyze-wave3-loss.py` chỉ ghép feature với outcome ở bước báo cáo. Xuất mọi nhóm đã khóa,
  riêng mua/bán/năm, lấy mẫu lại theo ngày để mô tả độ bất định. Không tự biến liên hệ thành luật.
- Dữ liệu kiểm múi giờ Windows ở `timezone_reference.csv`/`timezone_validation.json`; báo cáo kiểm tệp này.
  Hai lượt `prepare` phải có các CSV khớp từng byte. Báo cáo cuối:
  `docs/research/46-wave3-loss-root-cause.md`; tối đa ba giả thuyết cho vòng sau, chưa sửa MASTER SPEC.

## Wave3 S20/S30/S40/S50 — vào từng phần E2 rồi E3

Luật khóa trước kết quả: `docs/research/45-wave3-staged-entry-lock.json`. Chủ dự án đã xác nhận
bỏ thêm khi E3 xấu hơn E2 quá 0,5 khoảng dừng ban đầu; nếu không vào E2, E3 đạt vẫn được xét vào đủ.
S0 giữ nguyên E3. Không thay MASTER SPEC, M4 hoặc mã quản lý của vòng 43–44.

```powershell
python -B -X utf8 scripts/test-wave3-staged.py
python -B -X utf8 -u scripts/research-wave3-staged.py prepare --out local/<ten-luot-moi>
python -B -X utf8 -u scripts/research-wave3-staged.py m1 --out local/<ten-luot-moi>
python -B -X utf8 -u scripts/research-wave3-staged.py tick --out local/<ten-luot-moi>
python -B -X utf8 -u scripts/research-wave3-staged.py audit --out local/<ten-luot-moi>
python -B -X utf8 scripts/report-wave3-staged.py --run local/<ten-luot-moi>
```

- Thay `<ten-luot-moi>` bằng tên thực chưa tồn tại. Lượt hiện tại: `local/wave3-staged-20261002`.
- Dùng dữ liệu tick đã xuất đủ ở vòng 44, qua `Wave3ExportCleanTicks`; không gửi lệnh.
- `wave3_staged.py` giữ một nhóm H70 với tối đa hai phần; khối lượng từng phần tính từ phần rủi ro
  được cấp và khoảng giá khớp thực tới dừng gốc chung. Không cấp mỗi phần 1R.
- Kết quả luôn theo ngân sách nhóm 1R: chỉ vào E2 với 20% rồi dừng đúng mức là −0,20R.
  Lỗ vượt do nhảy giá/trượt thoát ghi đúng, không cắt về −1R.
- Mỗi tín hiệu có file kết quả và mã băm ở `m1_checkpoints/` hoặc `tick_checkpoints/`.
  Lượt bị ngắt có thể chạy lại cùng lệnh; từ chối sử dụng kết quả cũ khi mã/dữ liệu đổi.
- `*_results.csv` ghi từng nhóm và đóng góp E2/E3; `*_events.csv` ghi thêm/bỏ thêm;
  `*_paired_S0.csv` so cùng điểm hồi; `all_metrics_by_period.csv` tách năm/tháng/mua/bán/chi phí.
- Báo cáo: `docs/research/45-wave3-staged-entry-e2-e3.md`. Chưa chọn cấu hình nào thay bản chính.

## Wave3 E1/E2/E3 — nghiên cứu thời điểm vào

Giữ E3 là bản đối chứng. E1/E2 chỉ dùng điểm hồi dự kiến, không sửa sổ đỉnh/đáy
đã xác nhận, không nhìn các nến bên phải chưa đóng. Luật được khóa ở
`docs/research/44-wave3-entry-timing-lock.json`; không thay MASTER SPEC.

```powershell
python -B -X utf8 scripts/test-wave3-entry-timing.py
python -B -X utf8 -u scripts/research-wave3-entry-timing.py prepare --out local/<ten-luot-moi>
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/run-script.ps1 -Script 'BotVang\Wave3ExportCleanTicks' -Period M1 -Params 'InpFolder=Wave3\clean_20261002_v1' -TimeoutMin 10
python -B -X utf8 -u scripts/research-wave3-entry-timing.py m1 --out local/<ten-luot-moi>
python -B -X utf8 -u scripts/research-wave3-entry-timing.py ticks --out local/<ten-luot-moi>
python -B -X utf8 -u scripts/research-wave3-entry-timing.py prefix --out local/<ten-luot-moi>
python -B -X utf8 scripts/report-wave3-entry-timing.py
```

- Chọn tên thư mục thực thay `<ten-luot-moi>`; `prepare` từ chối thư mục đã tồn tại.
  Công cụ xuất tick đã được biên dịch ở vòng sạch 43; nếu đổi máy, biên dịch bằng `build.ps1` trước.
- `wave3_entry_timing.py` là bộ nhận diện mới; dùng nguyên chỉ báo và bộ quản lý H70 của vòng 43.
  E3 bắt buộc khớp tín hiệu/kết quả vòng 43; sai thì dừng.
- `prepare` xác định đủ ngày tick cần thiết. Script MT5 bỏ qua file ngày đã xuất đủ,
  chỉ bổ sung ngày còn thiếu. Giữ bản `tick_manifest.csv` cũ nếu cần truy vết lần xuất trước.
- `prefix` lưu từng mốc đạt trong `prefix_checkpoints/`, gắn mã băm mã nguồn và dữ liệu.
  Nếu lượt dài bị ngắt, chạy lại cùng lệnh để tiếp tục; không bỏ qua mốc khi mã băm đã khác.
- Mỗi E có quy tắc một nhóm vị thế riêng; M1 và tick tách bảng. M4/ATR lấy tại thời điểm của từng E.
- Kết quả cuối: `local/wave3-entry-timing-20261002-final/`. Bảng `all_metrics_by_period.csv`
  chứa đầy đủ số đo theo năm/tháng/chiều/mức thử. Các bảng `*_paired_*` so cùng điểm hồi,
  `*_missed_by_e3_*` giải thích vì sao E3 bỏ qua. Chỉ dùng những bảng cặp này để phân tích sau lệnh.
- Báo cáo: `docs/research/44-wave3-entry-timing-e1-e2-e3.md`. Không tự chọn E mới làm luật chính.

## Wave3 clean — đo lại bộ luật đã khóa, không gửi lệnh

Mã tín hiệu: `wave3_clean_signals.py`; quản lý H70 dùng chung cho M1/tick:
`wave3_clean_engine.py`; lệnh chạy: `research-wave3-clean.py`; kiểm cắt dữ liệu:
`wave3_clean_audit.py`. Các file nghiên cứu v1–v5 cũ giữ nguyên để đối chiếu.

```powershell
python -B -X utf8 scripts/test-wave3-clean.py
python -B -X utf8 -u scripts/research-wave3-clean.py m1 --out local/wave3-clean-20261002-final
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/build.ps1 -Target 'Scripts\BotVang\Wave3ExportCleanTicks.mq5'
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/run-script.ps1 -Script 'BotVang\Wave3ExportCleanTicks' -Period M1 -Params 'InpSelfTest=true;InpFolder=Wave3\clean_20261002_v1'
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/run-script.ps1 -Script 'BotVang\Wave3ExportCleanTicks' -Period M1 -Params 'InpFolder=Wave3\clean_20261002_v1' -TimeoutMin 45
python -B -X utf8 -u scripts/research-wave3-clean.py ticks --out local/wave3-clean-20261002-final
python -B -X utf8 -u scripts/research-wave3-clean.py prefix --out local/wave3-clean-20261002-final
python -B -X utf8 -u scripts/research-wave3-clean.py tick-prefix --out local/wave3-clean-20261002-final
python -B -X utf8 scripts/report-wave3-clean.py
```

- Chọn `--out` mới khi chạy lại; không ghi đè kết quả đã có. M1 kiểm mã băm hai file nguồn,
  bản luật và so toàn bộ tín hiệu với V2 trước khi chấm kết quả.
- `Wave3ExportCleanTicks` chỉ đọc tick thật qua `CopyTicksRange`. Dữ liệu ở
  `Common/Files/Wave3/clean_20261002_v1`: mỗi bản ghi 24 byte gồm thời gian mili giây,
  Bid, Ask. File `.ok` xác nhận ghi đủ; `tick_manifest.csv` ghi số báo giá và lỗi từng ngày.
  Có thể chạy lại để tiếp tục ngày còn thiếu. Không tự thay tick thiếu bằng nến.
- `m1_results.csv` là ước lượng bằng nến; `m1_conservative.csv` là đối chứng chọn dừng lỗ trước;
  `tick_results.csv` là kết quả Bid/Ask thật, có đủ các tình huống chậm/trượt/chênh giá.
  Không trộn các bảng này. Mỗi bảng có cột `selected` hoặc bảng tổng kết chọn một nhóm vị thế.
- `old_vs_clean.csv` so từng tín hiệu với kết quả cũ. `m1_vs_tick.csv` ghi giá vào,
  giờ thoát và chênh kết quả. Các file `*_summary.json` có bảng năm/tháng và mua/bán riêng.
- `AMBIGUOUS`, `OUTCOME_INCOMPLETE`, `MISSING_TICK` không có R trong kết luận chính;
  trường hợp chưa biết kết quả không được làm trống nhóm vị thế sớm để nhận tín hiệu mới.
- `prefix_audit.json` ghi toàn bộ các mốc cắt và số trạng thái đã so; lỗi phải thoát mã khác 0.
- Báo cáo sạch ngày 02/10/2026: `docs/research/43-wave3-clean-rebaseline.md`. Bảng tháng
  cho M1 và từng mức thử tick nằm trong phụ lục; không dùng bộ số MASTER cũ thay số sạch.
- Đây là công cụ nghiên cứu. Chưa có EA Wave3, không bật giao dịch demo/thật.

Máy khác có thể đặt `$env:BOTVANG_MT5_DATA` (thư mục `File → Open Data Folder`) và
`$env:BOTVANG_MT5_INSTALL` (thư mục chứa terminal/MetaEditor). `build.ps1` và các công cụ chạy MT5 dùng chung hai biến này.
Không đặt thì giữ đường dẫn mặc định của máy phát triển. Không đưa thông tin đăng nhập vào biến này hoặc Git.

## `scripts/git-commit-files.ps1` — lưu đúng các file đã chọn

```powershell
& .\scripts\git-commit-files.ps1 -Message 'docs: update guide' -Files 'README.md','docs/SPEC.md'
```

Chỉ nhận đường dẫn file nằm trong dự án; từ chối thư mục hoặc danh sách đã stage từ trước. Không tự push.

## `scripts/tai-nen-dukascopy.mjs` và `scripts/tai-tick-exness.mjs` — tải dữ liệu giá để nghiên cứu ngoài MT5

```bash
npm install --no-save dukascopy-node@1.50.0          # một lần, chỉ cần cho tai-nen-dukascopy.mjs
node scripts/tai-nen-dukascopy.mjs m1   --tu 2015-01-01 --den 2026-07-01   # nến M1 vàng (bid, UTC)
node scripts/tai-nen-dukascopy.mjs h1   --ma xagusd --tu 2003-01-01        # nến H1 một mã, mỗi năm một file
node scripts/tai-nen-dukascopy.mjs tick --tu 2025-03-01 --den 2026-07-01   # tick Dukascopy có bid và ask
node scripts/tai-tick-exness.mjs --ma XAUUSDm --tu 2023-01 --den 2026-06   # tick thật của Exness (kho công khai), cần curl và unzip
```

- Lưu vào `data/dukascopy/<mã>/{m1,h1,tick}/` và `data/exness/<mã>/tick/`; `data/` không đưa lên Git. Chạy lại bỏ qua file đã có.
- M1: `t,o,h,l,c,v` mỗi dòng, `t` là mili giây UTC lúc mở nến. H1: `t,o,h,l,c`.
  Tick (cả hai nguồn): 10 byte mỗi tick = Int32LE mili giây trong ngày, Int32LE bid×1000, Int16LE (ask−bid)×1000.
- Từ chối `--den` sau 2026-07-01 (tháng 07/2026 với Exness): 07–09/2026 là dữ liệu khóa theo SPEC 24.6.
- Ngoại lệ hẹp do người dùng xác nhận12/10/2026: thêm
  `--nghien-cuu portfolio-sep-20261012` chỉ nhận `--tu 2026-09 --den 2026-09`
  và XAUUSDm/BTCUSDm. Bắt buộc `--giu-nguon` trỏ đúng thư mục mới
  `local/author-portfolio-20261011/september141/raw/<mã>` bằng đường dẫn tuyệt đối.
  Kiểm mã băm khóa141, giữ riêngZIPgốc; không tạo giá10byte, không ghi
  vào khoS1. Nhánh này dùngtarđể kiểm đúng tênCSVtrongZIP trênWindows.
  Không có cờ này vẫn chặn từ tháng7; có cờ cũng không được tải tháng7/8/10.
- Dukascopy hay giới hạn tần suất (lỗi 429): script báo `loi_tai`, không ghi file thiếu và thoát mã 2; chạy lại sau vài phút để tải tiếp.
  Ngày tick thiếu giờ nào trong 00–20h UTC thì báo `canh_bao_thieu_gio`.
- Kho Exness chỉ có mã thường (`XAUUSDm`, `XAUUSD`…), không có `XAUUSD247m`; chênh giá trong kho có thể đã làm tròn, không phải chênh thật của tài khoản.
- Thêm `--giu-nguon <thư mục mới>` để giữ ZIP gốc trước khi đổi định dạng;
  từ chối ghi đè. ZIP chỉ được giải nén nếu chứa đúng một CSV dự kiến.
  Thư mục tạm có dữ liệu/liên kết bị từ chối; chỉ dọn thư mục rỗng, không
  xóa đệ quy. Không gọi file 10 byte là bản lưu Ask nguyên vẹn: chênh giá
  bị chặn ở 32,767. Với kiểm tiền phải đối chiếu lại ZIP/CSV gốc.
- Thời gian tải ước tính: nến M1 10 năm ~1–2 giờ, tick Dukascopy 16 tháng ~2 giờ (tải chậm để tránh 429), tick Exness 3,5 năm ~30 phút; tổng ~4 GB.

## `scripts/build.ps1` — chép và biên dịch code MQL5

Việc làm:
1. Chép mọi file `.mq5`/`.mqh` trong `mql5/` sang `MQL5/` của thư mục dữ liệu MT5
   (`%APPDATA%\MetaQuotes\Terminal\D0E8209F77C8CF37AD8BF550E51FF075`), lưu dạng UTF-16 để MetaEditor đọc đúng tiếng Việt.
2. Biên dịch từng file trong `-Target` (đường dẫn tính từ thư mục `MQL5/`) bằng `MetaEditor64.exe /compile`.
3. In các dòng lỗi/cảnh báo và dòng `Result`. Có lỗi thì thoát mã 1.

Chạy:
```
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1 -Target Experts\BotVang\BotScpMtf.mq5
```

Lưu ý:
- Luôn sửa code trong `mql5/` của dự án, không sửa bản chép trong thư mục dữ liệu MT5 (lần build sau sẽ bị ghi đè).
- MetaEditor luôn trả mã thoát 0, nên script đọc kết quả từ file `.log` cạnh file `.mq5` trong thư mục dữ liệu.
- File `.ps1` phải lưu UTF-8 có BOM, nếu không Windows PowerShell 5.1 in sai chữ Việt.
- Không sửa file `.md`/`.ps1` bằng chuỗi Python có dấu `\` (dễ biến `\b`, `\r`, `\n` thành ký tự điều khiển).

## `scripts/mt5-main.ps1` — hàm dùng chung để chạy MT5 chính tự động

Không chạy trực tiếp; các script dưới đây nạp nó. MT5 chỉ cho 1 phiên trên một thư mục dữ liệu, nên hàm
`Stop-MainTerminal` đóng MT5 chính **đúng cách** (không ép tắt), `Invoke-MainTerminal` chạy MT5 với file cấu hình và
chờ nó tự tắt (kể cả khi MT5 tự cập nhật rồi khởi động lại), `Start-MainTerminal` mở lại MT5 như trước.
Không đụng các bản MT5 portable của dự án khác. Không dùng mật khẩu: MT5 chính tự đăng nhập bằng tài khoản đã lưu.
(Bản MT5 portable không đăng nhập thì Strategy Tester báo "account is not specified" và không chạy.)

## `scripts/run-tester.ps1` — chạy Strategy Tester bằng dòng lệnh

```
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\run-tester.ps1 -Expert BotVang\ScpSignalLab.ex5 -SetFile lab\siglab_2026h1.set -From 2026.01.05 -To 2026.07.01
```
- Mặc định: `XAUUSDm`, M5, mọi tick theo tick thật (`-Model 4`), nạp 10.000 USD. Thêm `-Visual` để chạy trực quan,
  `-DelayMs 250` để khớp lệnh trễ cố định (thử chịu trượt giá).
- `-SetFile`: file tham số (UTF-8, dạng `Ten=giatri`), được chép vào `MQL5\Profiles\Tester`.
- In log của lần chạy (thư mục agent: `%APPDATA%\MetaQuotes\Tester\D0E8…\Agent-127.0.0.1-3000\logs`).
- File do EA ghi bằng `FILE_COMMON` nằm ở `%APPDATA%\MetaQuotes\Terminal\Common\Files`.
- Tick thật có sẵn: `XAUUSDm` từ 05/01/2026 (sàn không cho tải cũ hơn; trước mốc này tester tự sinh tick giả);
  tester tự nạp thêm nến 1 năm trước ngày bắt đầu.

## `scripts/run-script.ps1` — chạy một script MQL5 trên MT5 chính

```
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1 -Target Scripts\BotVang\ExportNews.mq5
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\run-script.ps1 -Script BotVang\ExportNews
```
- Script phải có input `InpCloseTerminal` (tự đóng MT5 khi xong); `-Params` là các cặp `Ten=giatri` ngăn nhau bằng `;`.
- `-Period M1` chạy script trên biểu đồ một phút; mặc định vẫn M5 cho các script cũ.
- In log của script (`MQL5\Logs`) rồi mở lại MT5.
- `ExportNews`: ghi lịch tin mạnh USD vào `Common\Files\BotVang\news_usd.csv` (giờ sàn = GMT+0;
  cột `time_server;event_id;event_code;name`) cho Strategy Tester.

## `ScpVerify` + `BotScpMtf` — bot SCP-MTF-1.3 (thiết kế mới)

- Hồ sơ `lab/scp_price_exit.set` kiểm bản `SCP-MTF-1.1-price-exit`: không đóng theo tuổi lệnh,
  tối thiểu 1,5 lời/lỗ sau tính cả phần chốt; chốt phần tại 3 giá, bảo vệ giá vào 2,5 giá cho vị thế không chia được.
  Chỉ dùng máy thử; thay `InpRunName` trước mỗi lượt để không ghi đè. `InpPartialAtPrice=0` chỉ để đối chứng tắt chốt phần.
- `ScpPriceManageVerify.mq5` kiểm trọn chuỗi bán 0,02 → thuận 3 giá → chốt 0,01 → dừng giá vào → giá quay lại.
  Chỉ chạy máy thử XAUUSDm từ 2026.09.02 tới trước 2026.09.03. Kiểm `[SCP_PRICE_TEST] TOTAL ... FAIL 0`.
  Đây là vị thế dựng để kiểm quản lý, không phải bằng chứng hiệu quả chọn điểm vào.

- `ScpExecVerify.mq5` là EA kiểm gửi/đóng/khôi phục, chỉ khởi động trong máy thử, mã nhận diện riêng 779991.
  Biên dịch bằng `build.ps1 -Target 'Experts\BotVang\ScpExecVerify.mq5'`, rồi dùng
  `run-tester.ps1 -Expert 'BotVang\ScpExecVerify.ex5' -From 2026.09.01 -To 2026.09.02 -Period M1`.
  Chỉ chấp nhận log có `[SCP_EXEC_TEST] TOTAL` và `FAIL 0`; không coi mã thoát công cụ là kết quả ca.

```
powershell -NoProfile -ExecutionPolicy Bypass -Command "& '.\scripts\build.ps1' -Target 'Experts\BotVang\BotScpMtf.mq5','Scripts\BotVang\ScpVerify.mq5'"
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\run-script.ps1 -Script BotVang\ScpVerify -Period M1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\run-tester.ps1 -Expert BotVang\BotScpMtf.ex5 -SetFile lab\scp_observe.set -Symbol XAUUSDm -Period M1 -From 2026.09.01 -To 2026.09.08
```

- `ScpVerify` chạy các ca AC của SPEC mới, in `PASS`/`FAIL` và tổng kết ra log; log cuối có dòng `Tổng: N ca | PASS .. | FAIL ..`.
  Ca lỗi phải bằng 0 trước khi báo cáo tiến độ. Thêm `-Params 'InpOnly=AC16'` để chạy một nhóm.
- `BotScpMtf` mặc định **chỉ quan sát**; có phần gửi nhưng từng nhánh mặc định tắt. Ghi `quyet_dinh.csv`, `ke_hoach.csv`, `vung.csv`, `tong_ket.txt`
  vào `Common\Files\BotScp\<InpRunName>\`. Dòng `[SCP]` cuối log tổng kết số chạm vùng/đề nghị/kế hoạch/bỏ.
- `lab/scp_observe.set`: tham số chạy máy thử (`InpEnabled`, `InpRunName`, `InpRiskPct`, `InpMinRR`).
  Máy thử từ chối tên `InpRunName` đã tồn tại; dùng tên mới, không xóa bằng chứng để chạy đè.
- `lab/scp_review_observe.set`: lượt quan sát kiểm sửa; `lab/scp_review_send.set`: chỉ gửi trong máy thử,
  giả định phí khứ hồi 0 và vẫn có đệm trượt 0,5 giá/chặng. Không nạp hồ sơ này lên demo/thật.
- Chạy dài hơn: đổi `-From`/`-To`. Một tuần M1 mất khoảng 4 phút, một tháng khoảng 15 phút trên máy này.

## `ExportBars` — xuất nến M1 dài hạn để nghiên cứu ngoài MT5

MT5 chính giới hạn số nến nên script `CopyRates` theo khoảng dài báo lỗi 4401. EA chỉ-máy-thử này ghi từng nến M1 (Bid):

```
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1 -Target 'Experts\BotVang\ExportBars.mq5'
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\run-tester.ps1 -Expert BotVang\ExportBars.ex5 -Symbol XAUUSDm -Period M1 -Model 1 -From 2023.01.02 -To 2026.01.05
```

- File ra: `Common\Files\BotVang\bars_XAUUSDm_M1_<ngày đầu>.csv`, cột `time;open;high;low;close;tick_volume;spread_price`.
- Máy thử có lịch sử M1 từ 2022; mất khoảng 2 giây cho 3 năm. `spread_price` là spread lưu trong nến, không thay spread khớp thật.
- Đã xuất 28/09/2026: 2023-01-02..2026-01-04, 1.061.044 nến. Dùng làm dữ liệu kiểm tra độc lập, không dùng để chọn luật.

## `scripts/tai-pine-tradingview.ps1` — tải mã Pine công khai từ TradingView

```
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\tai-pine-tradingview.ps1
```
- Đọc `docs\pine\tradingview\danh_sach.csv` (dấu `;`, cột `nhom;ten;tac_gia;url`), lấy mã script `PUB;...` trên trang rồi tải mã
  nguồn từ `https://pine-facade.tradingview.com/pine-facade/get/PUB;<mã>/last` (giữ nguyên dấu `;`, không mã hóa). Không đăng nhập.
- Lưu nguyên văn vào `docs\pine\tradingview\<nhóm>\<tên>.pine`, ghi `ket_qua_tai.csv` và mục lục `README.md` (tác giả, giấy phép, link).
- Chỉ báo khóa mã hoặc đã gỡ thì ghi trạng thái, không tải được. Thêm chỉ báo mới: thêm dòng vào CSV rồi chạy lại.

## `ScpSignalLab` + `SigVerify` — đo tín hiệu HTF-ZONE (SPEC mục 22–23)

EA chỉ chạy trong máy thử, **không có lệnh gửi**. Đợt 1: cản khung lớn M15–W1 (đỉnh/đáy râu, Classic A/V, Gap SnR, Doji SnR,
OB, FVG, đỉnh/đáy ngày-tuần trước, số tròn, cản tạm M5), kịch bản K1/K2/K5, vào thị trường sau phản ứng M1/M5.
Đợt 2: vùng Z của 411 (K2b) và Unicorn (K3) (SPEC 23.6); sức mạnh cản và phản ứng tại cản (SPEC 24);
vùng H4/D1/W1 tinh chỉnh xuống khung nhỏ, tuổi cản theo thời gian (SPEC 24.5).
Mỗi tín hiệu được theo dõi trên tick thật và so với đánh ngược, vào ngẫu nhiên cùng giờ 1–10 ngày sau, và cản giả.

```
powershell -NoProfile -ExecutionPolicy Bypass -Command "& '.\scripts\build.ps1' -Target 'Experts\BotVang\ScpSignalLab.mq5','Scripts\BotVang\SigVerify.mq5'"
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\run-script.ps1 -Script BotVang\SigVerify -Period M1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\run-tester.ps1 -Expert BotVang\ScpSignalLab.ex5 -SetFile lab\siglab_2026h1.set -Symbol XAUUSDm -Period M1 -From 2026.01.05 -To 2026.07.01
```

- `SigVerify`: log phải có `[SIG_VERIFY] TOTAL 58 | PASS 58 | FAIL 0` (đã chạy đạt 29/09 trên MT5 build 6231).
- Có thêm "lệnh chờ trên giấy" tại mốc chạm (nhóm `CHO_GIAY` trong báo cáo): khớp khi Bid tới đúng mốc, không chờ phản ứng;
  chỉ để so với cách vào của bot, bot không dùng lệnh chờ (SPEC 23.1). Lệnh chờ hết khi lần chạm kết thúc.
- Cần lịch tin `Common\Files\BotVang\news_usd.csv` (chạy `ExportNews` trước); thiếu lịch thì tín hiệu ghi `tin=thieu_lich`.
- Mỗi lượt cần `InpRunName` mới (hồ sơ 1 tuần `siglab_2026h1_v7`, hồ sơ đủ 01–06 `siglab_2026h1_full_v6`); tên đã có thì công cụ dừng và không ghi gì.
- Lượt đủ 01–06: dùng hồ sơ riêng `lab\siglab_2026h1_full.set` (`-From 2026.01.05 -To 2026.07.01`). Lượt 1 tuần trên máy chủ bot (i7-1355U) mất 2 phút 48 giây.
- Nên chạy thử 1 tuần trước (`-From 2026.01.05 -To 2026.01.12`) để đo thời gian, rồi mới chạy 01–06.
  **Không chạy 07–09 cho tới khi chốt tối đa 3 tổ hợp** (SPEC 23.5).
- Kết quả `Common\Files\BotScp\SignalLab\<InpRunName>\`:
  `tong_ket.txt` (mỗi biến thể một dòng), `nhom.csv` (mọi nhóm × cách tính), `tin_hieu.csv` (từng bản ghi thật/đối chứng;
  chỉ ghi khi `InpWriteSignals=true`, ~80 MB mỗi tuần — hồ sơ 1 tuần bật, hồ sơ 01–06 tắt),
  `phan_ung_can.csv` (SPEC 24.3: giá bật bao xa tại cản theo từng đặc điểm sức mạnh, so cản giả; `cham_can.csv` từng lần chạm khi bật `InpWriteSignals`),
  `vung_htf.csv` (sổ cản: khung, loại, biên, lúc biết, lúc hết và lý do). Từ chối tên lượt đã có.
- Chạy máy thử có hình (`-Visual`) thì vẽ cản theo màu khung (M15 xanh nhạt → W1 tím; nét đứt = cản đã đổi vai) và mũi tên tín hiệu.
- R tính sau spread (mua thoát Bid, bán thoát Ask) và trừ `InpSlipPerLeg`×2. Khoảng ±95% coi các bản ghi độc lập nên hẹp hơn thật.
  Đây là số đo trên giấy, chồng lấn nhau, không phải tiền của một EA.

## R411 causal-v2 — detector M1, parity, đo lại lõi M15 (bot R411, luật ở `docs/R411_BOT_SPEC_FINAL.md` mục 43)

Chỉ đọc dữ liệu, không gửi lệnh. Các lệnh `run-script.ps1` sẽ tắt rồi mở lại MT5 chính.

```
powershell -NoProfile -ExecutionPolicy Bypass -Command "& '.\scripts\build.ps1' -Target 'Scripts\BotVang\R411SelfTest.mq5','Scripts\BotVang\R411ParityExport.mq5','Scripts\BotVang\R411CausalTickVerify.mq5'"
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\run-script.ps1 -Script BotVang\R411SelfTest -TimeoutMin 30
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\run-script.ps1 -Script BotVang\R411ParityExport -Params 'InpRunName=m1_parity_v5' -TimeoutMin 20
python -B scripts\research-r411-causal-v2-detectors.py --out local\r411-causal-v2-m1\py_full_v3
python -B scripts\research-r411-causal-v2-m1-parity.py --a "%APPDATA%\MetaQuotes\Terminal\Common\Files\R411\m1_parity_v5" --b local\r411-causal-v2-m1\py_full_v3 --label-a MQL --label-b PY
powershell -NoProfile -Command "Select-String -Path mql5\Include\BotVang\R411*.mqh,mql5\Scripts\BotVang\R411*.mq5 -Pattern 'Trade.mqh|CTrade|OrderSend|PositionOpen' | Measure-Object | Select-Object -ExpandProperty Count"
```

- `m1_parity_v5` và `py_full_v3` ở trên là tên cho lượt chạy mới (export từ chối ghi đè). Lượt đã kiểm gần nhất: `m1_parity_v4` so với `local\r411-causal-v2-m1\py_full_v2` → `PARITY_EXACT yes` (`local\r411-causal-v2-m1\parity_mql_v4_vs_py_v2.txt`).
- Lệnh cuối là T20 (không có mã gửi lệnh): phải in `0`.
- `R411SelfTest`: log phải có `[R411_SELFTEST] TOTAL 64 | PASS 64 | FAIL 0`. Chạy dữ liệu thật mất khoảng 1 phút.
  - Dùng `InpRealData=false` để chỉ chạy ca tự dựng; `InpOnly=T12` để chạy một nhóm.
  - Dữ liệu thật: `Common\Files\R411\candles_XAUUSDm_*.csv` (từ `R411Export`) và M1 `Common\Files\BotVang\bars_XAUUSDm_M1_{20230102,20260105}.csv` (từ `ExportBars`).
- `R411ParityExport`: ghi `pivots/zones/zone_events/zone_snapshots/setups.csv` và `summary.txt` vào `Common\Files\R411\<InpRunName>\`. Từ chối ghi đè lượt đã có. Mất khoảng 30 giây; `zone_events.csv` khoảng 490 MB.
- Oracle Python độc lập: `research-r411-causal-v2-detectors.py` (khoảng 30 giây) và test `test-r411-causal-v2-detectors.py` (29 ca).
  - So parity bằng `research-r411-causal-v2-m1-parity.py`. Đạt khi có `PARITY_EXACT yes`; công cụ luôn thoát mã 0, nên phải đọc dòng này.
  - Thống kê một export: `research-r411-causal-v2-m1-stats.py`.
- Đo lại lõi M15 causal-v2: `python -B scripts\research-r411-causal-v2-route.py --export <thư mục export> --out local\r411-causal-v2-route\<run>`. Mất khoảng 40 giây, bộ nhớ đỉnh ước khoảng 1,2 GB (chưa đo chính xác). Phân tích nguyên nhân: `research-r411-causal-v2-a1-funnel-controls.py` … `-a5-dca-h1.py`. Đầu vào tick: `-a6-tick-input.py`.
- Tick thật 2026: `run-script.ps1 -Script BotVang\R411CausalTickVerify -Period M1 -Params 'InpInput=R411\causal_v2_tick_input_v1.csv;InpOutput=R411\<tên mới>.csv;InpDelayMs=250;InpExtraSlipR=0.05'`.
  - BUY khớp Ask, SELL khớp Bid; dừng lỗ được xét trước chốt lời. Dừng lỗ ghi theo giá tick thực (có thể tệ hơn −1R); chốt lời ghi đúng mức.
  - Thiếu tick thì báo `missing`, không thay bằng nến.
  - Tự kiểm: `-Params 'InpSelfTest=true'` → `[R411_TICK] TOTAL 3 | PASS 3 | FAIL 0`.
  - Tổng hợp: `python -B scripts\research-r411-causal-v2-tick-summary.py` (đọc các file `causal_v2_tick_v2_*.csv`; file v1 cũ ghi dừng lỗ đúng −1R).
- Vòng nguyên nhân thua (doc 38): `research-r411-causal-v2-r38-features-path.py` và `-features-htf.py` (bảng đặc trưng causal, ~30 giây mỗi script) → `-verify.py` (kiểm cắt tại T, tạo `local/r411-causal-v2-r38/joined.csv`) → các phân tích `-a1-anatomy.py`, `-a2-through.py`, `-a3-pdf-concepts.py`, `-a4-entry-sl.py`, `-a5-regimes.py`, `-a5-report.py`; tính lại và phản biện: `-s-recheck.py`, `-review-stats.py`, `-rv-mechanics.py`. Chỉ đọc dữ liệu; chỉ `-a4-entry-sl.py` tạo file đầu vào tick `Common/Files/R411/r38_tick_*`.
- Vòng định nghĩa lại mức (doc 39): `python -B scripts\research-r411-causal-v2-r39-nmb-level.py` (cờ NM-B, kiểm cắt tại T và B+3, khoảng 3 phút) rồi `python -B scripts\research-r411-causal-v2-r39-evaluate.py` (phép đo đã khóa; tự kiểm mã băm định nghĩa trong doc 39, khác thì dừng). Kết quả ở `local/r411-causal-v2-r39/eval/`.
- Vòng vùng H4/D1 (doc 40, phiên khác): `research-r411-causal-v2-r40-nested-htf-v2.py` rồi `-r40-evaluate.py`; khóa ở `local/r411-causal-v2-r40/definition_lock.txt`.
- Vòng vùng Engulf ISL + HSL (doc 41): `python -B scripts\research-r411-causal-v2-r41-engulf-zones-v2.py` (vùng D1/H4/H1 + cờ M15 + kiểm cắt tại T) rồi `python -B scripts\research-r411-causal-v2-r41-evaluate.py` (phép đo đã khóa; tự kiểm 4 mã băm trong `local/r411-causal-v2-r41/definition_lock.txt`, khác thì dừng mã 2; đã chạy rồi thì từ chối chạy lại, mã 3). `--hashes` in mã băm, `--selftest` tự kiểm. Kết quả ở `local/r411-causal-v2-r41/eval/`. Bản nháp 1 `-r41-engulf-zones.py` không dùng để đo.
- Kết quả và báo cáo: `docs/research/36-r411-oracle-lookahead-audit.md`, `docs/research/37-r411-causal-v2-rebaseline.md`, `docs/research/38-r411-causal-entry-root-cause.md`, `docs/research/39-r411-pdf-level-redefinition.md` (+ `39b-r411-true-gap-correction.md`), `docs/research/40-r411-nested-htf-zone-test.md`, `docs/research/41-r411-engulf-isl-hsl-htf-test.md`. Các số R411 cũ trước 2026-10-01 là `INVALIDATED_BY_LOOKAHEAD`.

## LuxAlgo: công cụ nghiên cứu riêng, ngày 07/10/2026

- Mã tham khảo và trạng thái: `docs/pine/luxalgo-library-20261007/README.md`.
  Không thay S1 H50 hoặc `BotVang_MSNR_Zones.pine` đã ngừng phát triển.
- Công cụ chỉ ở `local/luxalgo-research-20261007/`, chưa đóng gói để
  dùng chung: `prepare-data.py`, `prepare-timeframes.py`,
  `runtime/check-probes.mjs`, `runtime/check-pagination.mjs`,
  `runtime/export-signals.mjs`, `runtime/freeze-study.mjs`.
- Chạy Node bằng `C:\Program Files\nodejs\node.exe`; cần gói PineTS
  0.11.0 trong `runtime/`. Python cần numpy/pandas. Không tải lại dữ
  liệu hoặc thay phiên bản rồi dùng khóa cũ.
- `workspace/scripts/build.ps1` là bản sao công cụ biên dịch dự án,
  chỉ thay cách mở cửa sổ ẩn. Bắt buộc truyền `-DataDir` và
  `-MetaEditor` thuộc `local/wave3-demo-55/terminal`; không dùng mặc
  định của công cụ gốc vì nó chép mã vào MT5 chính.
- `workspace/scripts/run-research.ps1` khóa đường dẫn máy thử riêng,
  chỉ nhận tín hiệu trong `signals/`, kiểm mã băm đầu vào và từ chối
  ghi đè kết quả. `-RunName`, `-Signals`, `-From`, `-To`,
  `-Model 1/4`, `-DelayMs 0/250`, `-WindowEntry` nếu đã ghi trong khóa.
  Công cụ trả mã tiến trình ngay; phải đợi máy thử kết thúc, kiểm
  `summary.csv`, `deals.csv` và nhật ký, không coi mã thoát là đạt.
- Kết quả ở `Common/Files/Wave3/luxalgo_research_20261007/runs/`;
  biên nhận ở `local/luxalgo-research-20261007/runs/`. Model 1 chỉ
  xấp xỉ nến M1. Model 4 trước 2026 không được gọi là giá thật.
- Lượt kiểm đầu còn 86 yêu cầu bị từ chối do thị trường đóng cửa.
  Chưa xác nhận bộ đo đủ đúng để xếp hạng; không dùng các công cụ
  nghiên cứu này để bật bot trên tài khoản demo/thật.

### LuxAlgo: lượt tiếp tục V3, ngày 07/10/2026

- Đọc `local/luxalgo-research-20261007/execution-v3-lock.json` và `.sha256`
  trước khi chạy. Các khóa cũ và kết quả lỗi giữ nguyên, không ghi đè.
- `runtime/export-matrix.mjs`: chạy từng phép tính, chỉ bỏ đầu ra vẽ
  đã xuất, không xóa trạng thái tính. Cửa sổ đỉnh/đáy ở
  `runtime/pivot-window.mjs` dùng nguyên hàm PineTS và đã so 16 cột
  trên 86.579 nến. Không sửa thư viện trong `node_modules`.
- `run-matrix.py`: dùng đúng `workspace/scripts/run-research.ps1`,
  chỉ máy thử riêng; chờ tiến trình kết thúc trước khi mở kết quả.
  `resume-missing.py` bổ sung các ô có đầu vào chưa xong ở lượt đầu;
  không ghi đè kết quả đã đo. Cả hai dùng Python có sẵn của ứng dụng.
- `verify-donchian.py`: tính độc lập kênh 20/10 và trạng thái trên
  toàn bộ M1/M5/M15/H1 rồi so với đầu ra PineTS, không mở lời/lỗ mới.
- `audit-results.py`: chỉ đọc lượt đã kết thúc, tính lại tiền theo vị
  thế, năm/tháng/hướng, đối chiếu giá từng lần khớp với kho báo giá.
  `audited-results.json` có thể là bản giữa quá trình; chỉ dùng bản cuối
  sau khi `matrix-results-complete.json` tồn tại và mọi tiến trình đã dừng.
- Năm ô chưa đo đủ do giới hạn bộ nhớ: SuperTrend M1/M5/M15 và VWAP
  M1 theo hướng/quay về trung bình. Xem `export-deferred.json`.
- Bộ đo V3 đã giữ yêu cầu thoát qua thời gian nghỉ phiên. Không tự
  coi giờ giao dịch/thông số sàn hiện tại là đúng mọi năm lịch sử.
  Không coi nến M1 xấp xỉ là báo giá thật, hoặc kết quả thử là quyền bật bot.
- Thử cặp VWAP theo hướng M5 + Sweep M5: `pair-lock.json`, EA riêng
  `LuxResearchPair.mq5`, công cụ `workspace/scripts/run-pair.ps1`.
  Chỉ chạy bằng PowerShell mới có sẵn của ứng dụng; một vị thế,
  không cộng tiền của hai tài khoản riêng. Phải qua ca xung đột,
  ưu tiên nguồn và thoát lúc nghỉ phiên trước khi mở kết quả thật.

### LuxAlgo: hoàn tất phần thiếu bằng MQL5

- Bộ tính chỉ tín hiệu: `workspace/mql5/Include/BotVang/LuxResearch/Native*.mqh`,
  EA `LuxNativeSignalExport.mq5`. Không có đường gửi lệnh; chỉ chạy máy thử.
- `prepare-native-bars.py` đổi đúng nến JSON đã khóa sang CSV, kiểm mã băm;
  không tạo lại giá hoặc lấy thêm dữ liệu. Từ chối ghi đè.
- `workspace/scripts/run-native-export.ps1 -RunName <mới> -Case supertrend|vwapTrend|vwapRevert -Minutes 1|5|15|60 -Limit <số nến>`:
  chỉ terminal riêng `wave3-demo-55`, không mở MT5 chính. Sau khi tiến trình
  kết thúc mới đọc CSV và đối chiếu 16 cột với PineTS. `Limit=0` chạy đủ.
- Đây là chuyển mã giữ nguyên luật nghiên cứu của đợt 66, không phải
  tối ưu lợi nhuận. Phải đạt kiểm đối chiếu/cắt tương lai trước khi đo tiền.
- `native-export-study.py`: chạy xuất riêng, đợi tiến trình dừng rồi
  kiểm 16 cột và lưu `native-parity-summary.json`; không đo tiền.
- `runtime/freeze-native-study.mjs`: chỉ khóa sau 15 nhóm kiểm đạt,
  kiểm mã băm nguồn và đầu vào; từ chối thay khóa đã có.
- `run-native-missing.py`: gọi nguyên máy thử/EA đã khóa của lượt 66,
  chạy đúng 5 ô x 4 phép kiểm, giữ mọi kết quả lỗ. Biên nhận đầu vào
  ở `native-exports/`, tiền ở `native-missing-results.json`; không
  coi mã thoát công cụ là kết quả kiểm đúng.
- `audit-native-missing.py`: dùng phép tính lại tiền/giá đã có,
  chỉ đọc khi đủ 20 lượt kết thúc. Lưu `native-audited-results.json`
  riêng, không thay kết quả cũ. Dùng bản sao Core01 trong nhật ký
  `terminal/Tester/logs/` khi nhật ký agent không còn giữ lượt đầu.
  Bảy lượt nến cũ đã được kiểm bằng bản sao đầy đủ này.

### LuxAlgo: đọc nguyên mã tác giả, không dùng bộ luật thử 66/67

- Báo cáo 68; yêu cầu ở `local/luxalgo-research-20261007/author-request.json`.
- `runtime/check-author-sources.mjs`: bảy bản x bốn khung, nối đầu ra
  chỉ đọc, so tại hai mốc cắt. Lỗi công cụ không tự coi là lỗi tác giả.
- `prepare-author-data.py`: chỉ đọc nến BTC/vàng đã có, tạo
  `author-data-v1/`; không tải lại, không ghi đè, không mở MT5.
- `runtime/export-author-amd.mjs`, `runtime/export-author-donchian.mjs`:
  giữ đúng mã băm nguồn, không dùng `probeSource()`/luật thử cũ.
  Donchian dùng đúng Close 20/10, không thêm dừng theo râu hoặc chốt cố định.
- `verify-author-amd.py`, `audit-author-donchian.py`: so tính toán độc lập
  trên đủ tám bộ dữ liệu; chưa thay cho đối chiếu TradingView.
- `audit-author-amd-execution.py`: xác định dừng/chốt bằng giá sau tín hiệu.
  Vàng dùng báo giá đã xuất; BTC chỉ báo kết quả rõ thứ tự theo M1,
  trùng hai mức thì ghi thiếu, không tự chọn thắng.
- `price-outcomes-cent-scenarios.py`: 80 quy đổi riêng theo lot Cent
  USC giả định trên giá Standard. Không gọi là đã đo tài khoản Cent,
  không tự đổi tài khoản/tỷ giá của vốn 5 triệu đồng.
- Tất cả công cụ chỉ ở thư mục nghiên cứu, từ chối ghi đè. Dùng Node/Python
  đã có; không dùng launcher MT5 chính, không sửa S1 hoặc MSNR.

### LuxAlgo: sửa dữ liệu nến khung lớn bằng bản gốc MT5

- `compare-native-author-bars.py`: so bộ ghép với nến vàng MT5 đã xuất,
  lưu khác biệt vào `author-native-gold-data-v2/`; không sửa dữ liệu cũ.
- `workspace/mql5/Experts/BotVang/LuxAuthorBarsExport.mq5`: chỉ đọc nến,
  không có phần gửi lệnh. Biên dịch bằng bản `workspace/scripts/build.ps1`
  với đường dẫn máy thử riêng đã ghi ở trên, không dùng mặc định.
- `workspace/scripts/run-author-bars.ps1 -RunName <tên_mới> -Symbol BTCUSDm|XAUUSDm`:
  chỉ terminal `wave3-demo-55`, cửa sổ ẩn, giao dịch tắt. Xuất M5/M15/H1 từ
  01/11/2025 tới 29/09/2026 23:00 UTC. Phải đợi tiến trình dừng, kiểm
  `completed.csv` và nhật ký; 10.000 USD trong máy thử chỉ để xuất nến,
  không phải vốn phép đo lợi nhuận. Không dùng Model 1 này làm bằng chứng giá thật.
- `prepare-native-author-data-v3.py`: giữ M1 cũ, dùng bản khung lớn MT5,
  kiểm giá/khối lượng trên toàn bộ nến trùng nhau; kết quả ở
  `author-data-native-v3/`. Từ chối ghi đè.
- Thêm đối số `native-v3` cho `runtime/export-author-amd.mjs`,
  `runtime/export-author-donchian.mjs`, `verify-author-amd.py`,
  `audit-author-amd-execution.py`, `audit-author-donchian.py` và
  `price-outcomes-cent-scenarios.py`. Kết quả riêng có hậu tố `native-v3`;
  không thay luật tác giả hoặc ghi đè các phép đo trước. Báo cáo 68 dùng số mới.

### LuxAlgo: đo từng kịch bản CRT nguyên bản

- Báo cáo 69. `runtime/export-author-crt.mjs check` giữ thân mã gốc và mặc định,
  so 25 trường khi chạy liền/từng phần và tại mốc cắt 750/1.500, trên tám
  mẫu 2.000 nến. `export` chỉ chạy khi kiểm đạt, xuất đủ tám bộ nến đã khóa.
- PineTS cần thông số sàn qua API dữ liệu: chỉ truyền mảng nến thì thiếu
  `syminfo.mintick`. Dùng bước giá MT5 gốc, kiểm mã băm `symbol.csv`,
  thời điểm kết thúc dữ liệu được truyền rõ để không bật chế độ giá mới.
  Không sửa `node_modules` hoặc điều kiện chỉ báo.
- `author-crt-checks-native-v3.json` là phép kiểm đầu thiếu thông số;
  không dùng kết luận không có tín hiệu. Kiểm đúng có hậu tố `symbols-v1`.
- `verify-author-crt.py` so tính độc lập 25 trường trên toàn bộ dữ liệu,
  gồm đỉnh/đáy đã xác nhận và vùng 60 phút trước đối chiếu MT5.
- `audit-author-crt-plans.py --self-test`: bảy ca kiểm thứ tự. Không có đối số:
  đo từng bộ mức giá tác giả vẽ, dùng giá sau thời điểm biết. Giữ cả cảnh báo
  không có bộ mức giá và kịch bản mở; không tự bù mức hoặc đóng cuối mẫu.
- Kết quả ở `author-crt-plan-outcomes-native-v3/`; quy đổi năm lot Cent riêng,
  nhưng không gọi tổng kịch bản chồng nhau là tiền lời một tài khoản.
  Tất cả chỉ trong thư mục nghiên cứu; không sửa S1 hoặc mở MT5 chính.

### LuxAlgo: xuất nguyên bản Asia Sweep Reversals

- `runtime/export-author-asia.mjs check`: giữ toàn bộ mặc định tác giả,
  cấp bước giá MT5 đã khóa như CRT, so 34 trường tại mốc cắt 750/1.500
  và khi chạy từng phần, trên tám mẫu 2.000 nến.
- `export`: chỉ sau kiểm đạt, xuất đủ tám bộ vào
  `author-signals-asia-native-v3/`, từ chối ghi đè và kiểm mã băm nguồn/dữ liệu.
- Giữ GMT-5, phiên 19:00-04:00, xác nhận giá đóng, đỉnh/đáy hai nến mỗi phía,
  EMA 200, bộ lọc bật, dừng gốc và chốt gấp hai khoảng dừng.
- Xuất cả sự kiện dừng/chốt và trạng thái bị xóa ở phiên mới. Mã không ghi
  giá đóng khi xóa ở phiên mới; không tự bù giá hoặc tính đó là kết quả lãi.
  Đây là đầu ra tín hiệu, chưa hoàn thành kiểm tính độc lập hoặc đo tiền.

### LuxAlgo: Asia sau khi sửa phép khởi tạo EMA của công cụ

- Báo cáo 70. `runtime/native-ema.mjs` dùng phép khởi tạo từ giá trị đầu
  trong ví dụ tài liệu Pine v6; chỉ áp cho giá đóng hữu hạn theo thứ tự.
  `runtime/check-native-ema.mjs` giữ bằng chứng ca 100/0/0/0 và cách chạy
  mã đã biên dịch khớp cách thường. Không sửa `node_modules` hoặc mã tác giả.
- `runtime/export-author-asia.mjs check-native` kiểm cách chạy, cắt dữ liệu
  và cửa sổ đỉnh/đáy; `export-native` dùng đúng thân mã và tham số, xuất
  riêng `author-signals-asia-native-v3-ema-v2/`. Kiểm mã băm hàm EMA trước xuất.
  Lệnh `check/export` và kết quả cũ giữ để đối chiếu, không dùng làm kiểm
  công thức EMA gốc đầy đủ. Không ghi đè kết quả đã có.
- `verify-author-asia.py`: so 34 trường trên toàn bộ tám bộ nến, gồm EMA
  từ giá đầu, giờ phiên GMT-5 và thứ tự các sự kiện. Chưa thay kiểm TradingView.
- `audit-author-asia-execution.py --self-test` kiểm giá sau tín hiệu và
  ranh giới hủy; không đối số đo dừng/chốt. Ghi riêng giá theo hình vẽ và
  thứ tự giá đã quan sát; hủy ở phiên mới vẫn thiếu giá đóng, không tự bù.
- Kết quả ở `author-asia-outcomes-native-v3-ema-v2/`. Bảng tháng giữ cả
  tháng không lệnh; bình quân ngày chia cả 272 ngày. Không báo bình quân
  cả chuỗi nếu còn kịch bản thiếu giá đóng. Quy đổi vẫn chưa là tiền tài khoản Cent.

### LuxAlgo: kiểm đầu ra nguyên bản CBC Flip

- `runtime/export-author-cbc.mjs check`: giữ toàn bộ thân mã/mặc định,
  chỉ nối 24 đầu ra đọc. So chạy liền/từng phần và mốc cắt 750/1.500 trên
  tám mẫu 2.000 nến. Nến đóng phải có cờ xác nhận, không tạo tín hiệu lùi.
- `export`: xuất tám bộ giá BTC/vàng đã khóa vào
  `author-signals-cbc-native-v3/`, kiểm mã băm nguồn/dữ liệu và từ chối ghi đè.
  ATR 30, chốt 1 ATR, dừng 0,5 ATR, dừng theo chạm, không bật lọc VWAP.
- `verify-author-cbc.py`: tính riêng đủ 24 trường trên toàn bộ dữ liệu,
  cả tín hiệu, dừng/chốt, trạng thái và 50 kết quả gần nhất của bảng tác giả.
- Giữ trạng thái `retiredOutcome=0` khi đổi hướng mà kịch bản cũ chưa
  đạt dừng/chốt. Nguồn không ghi giá đóng của trường hợp này, không tự
  bù giá hoặc gọi bảng tỷ lệ thắng là tiền lời. Chưa hoàn thành đo tiền.

- `audit-author-cbc-execution.py --self-test`: 13 ca kiểm, gồm nến vào
  bị loại, nến kết thúc được tính và giá về sau không được tính. Không đối số:
  đọc bộ tín hiệu đã khóa, ghi `author-cbc-outcomes-native-v4/`, không ghi đè.
  Mỗi kịch bản chỉ được xét tới sự kiện kết thúc/bỏ của tác giả; thiếu giá
  đóng, mở hoặc chưa rõ thứ tự giữ riêng, không báo bình quân chuỗi đầy đủ.
- V4 tách `native_outcome`/`drawn_outcome` khỏi `first_hit_minute_outcome`:
  chỉ so kết quả nguồn dừng/chốt với kết quả quan sát dừng/chốt. V3 giữ
  riêng vì nhãn đếm khác biệt đã sai; tiền/trạng thái của tám nhóm không đổi.
  Báo cáo 71. Bảng quy đổi vẫn chỉ là phần xác định được, không phải tiền tài khoản.

### LuxAlgo: Signal Forge nguyên mặc định

- `runtime/export-author-forge.mjs check`: giữ nguyên toàn bộ mã tác giả,
  chỉ nối 23 đầu ra đọc. Kiểm tám mẫu BTC/vàng, 1/5/15/60 phút, cắt ở
  750/1.500 nến và so chạy liền/từng phần; kiểm cờ mặc định ở mỗi nến.
- `export`: chỉ sau tám kiểm đạt, xuất `author-signals-forge-native-v3/`.
  Chỉ đo nhánh kết hợp mặc định SMA 10/20; không bật thêm bộ lọc,
  dừng/chốt hoặc dời dừng. Không đo 11 nhánh riêng rồi chọn lại cài đặt.
- `audit-author-forge.py --self-test`: năm ca kiểm giá đóng, đổi hướng,
  giá bằng nhau, khởi tạo và không tự đóng lệnh cuối mẫu. Không đối số:
  tính độc lập đủ 23 trường; chỉ mở kết quả sau khi cả tám bộ khớp.
- Chỉ quy đổi năm lot Cent giả định sau khi đủ tám kiểm đạt; hiện chưa mở tiền.
  Khi đo, chia đủ 272 ngày/chín phần tháng;
  không gọi đó là tiền tài khoản Cent đã xác minh. Không đo vốn/tỷ giá
  5 triệu đồng, không khởi động MT5 hoặc sửa S1/MSNR.
- `audit-author-forge.py --diagnose`: so đủ tám bộ mà không mở tiền,
  ghi `author-forge-math-diagnostic-native-v3.json`; trả lỗi 1 nếu còn lệch.
  Không coi khác số thập phân là bằng chứng lỗi tác giả. Bản kiểm riêng
  `runtime/forge-sma-tie-fixture.pine` dùng ba bộ 20 giá BTC đã lưu,
  chỉ kiểm SMA, không phải luật giao dịch. Chưa chạy bản này trên TradingView.
- Đã chạy bản kiểm v1/v2 trên TradingView sau khi chủ bot cho phép gỡ
  tạm AMD; đã khôi phục đúng. V2 ghi cùng 2.000 bước/100 vòng/mốc 0,
  vẫn khác SMA. Phép so hằng số cho cùng kết quả hai nơi, không tự
  thêm làm tròn để ép khớp. Biên nhận `author-forge-native-fixture-v2.json`.
- `audit-author-forge-tie-sensitivity-v2.py --self-test`: năm ca riêng;
  không đối số xét đủ ba hướng tại mỗi nến có SMA bằng nhau theo đơn
  vị giá đã lưu. Chỉ đo chênh lệch, không công bố lợi nhuận cả chuỗi.
  Giữ giá/thời điểm vào-ra và lệnh mở giống đầu ra gốc trước khi xét.
- Kết quả mới ở `author-forge-tie-sensitivity-v2/`: từng cách tính,
  chênh lệch tổng/ngày/tháng; từ chối ghi đè. V1 được giữ đối chiếu,
  nhưng cách ghép lệnh theo số thứ tự không hợp lệ khi số lệnh đổi;
  không dùng các trường `closed_point_delta_*` của V1. Không sửa hàm
  SMA hoặc luật tác giả để chọn một khả năng làm kết quả tốt hơn.

### LuxAlgo: bảng so kết quả nguyên bản hiện có

- `local/luxalgo-research-20261007/compare-author-results.py` chỉ đọc
  các kết quả cuối 68-73 và kiểm tổng tháng/quy đổi, không chạy lại
  chiến lược, gọi MT5 hoặc mở phần tiền của Signal Forge còn lỗi.
- Tạo `author-comparison-v1/summary.json` và `comparison.csv`, từ chối
  ghi đè. 240 dòng là sáu bản × hai mã × bốn khung × năm lot riêng.
- Chỉ xếp phần lệnh đã đóng không thiếu giá của 13 nhóm có kết quả.
  CRT/CBC/Asia còn thiếu và Signal Forge chưa qua kiểm được giữ riêng,
  không chia tổng khuyết thành bình quân ngày/tháng.
- `verified_account_or_native_strategy_winner` phải còn thiếu: chưa
  có đối chiếu nền tảng/tiền Cent. Báo cáo 74, không phải chọn triển khai bot.

### LuxAlgo: Stop-and-reverse nguyên mặc định

- `runtime/export-author-sar.mjs check`: nguyên thân mã, chỉ nối 17
  đầu ra đọc; tám mẫu 2.000 nến, cắt 750/1.500 và so chạy từng phần.
  `export` chỉ sau kiểm đạt, ghi `author-signals-sar-native-v3/` riêng.
- `audit-author-sar.py --self-test`: năm ca về khởi tạo, chạm mức, nhảy
  giá, giá về sau và đối xứng hai hướng. Không đối số: so tính độc lập
  toàn bộ tám bộ trước khi mở kết quả giá ở `author-sar-outcomes-native-v3/`.
- Giữ 0,02/0,02/0,2, mỗi nến một lần đổi hướng; không bật lọc theo
  cảnh báo đi ngang, thêm chốt cố định hoặc suy giá vào ở bước khởi tạo.
  Giá khớp lý tưởng đúng phép min/max của nguồn, không phải báo giá thật.
- Giữ khoảng thời gian nến chứa điểm chạm, không bịa thời điểm từng
  báo giá. Kiểm khoảng đó không cắt qua hai ngày Việt Nam trước cộng ngày.
  Quy đổi năm lot Cent vẫn có điều kiện, chưa đo vốn/ký quỹ hoặc xác minh
  nền tảng nguồn. Không mở MT5, sửa S1/MSNR hoặc chọn bản này thay ICT.
- `verify-author-sar.py` kiểm riêng giá từng lệnh từ hai lần đổi hướng
  kế tiếp, số lệnh, tổng ngày/tháng và 40 quy đổi; ghi
  `author-sar-results-audit-v1.json`. Ghi thêm mức giảm chỉ lúc đóng và
  phần lệnh vào từ ngày UTC trọn vẹn sau ngày công bố; không gọi đó là
  bằng chứng độc lập về tương lai hoặc tài khoản đủ tiền.
- `compare-author-results.py --include-sar` ghi bảng V2 280 dòng vào
  `author-comparison-v2/`. Không đối số vẫn là V1; không ghi đè V1.
  Giữ 240 dòng cũ, phần thiếu không bù, bản thắng đã xác minh vẫn null.

### LuxAlgo: PDH/L FVG Và Nến Ngày Gốc

- `workspace/scripts/run-author-bars.ps1 ... -DailyOnly` chỉ dùng máy
  thử riêng với bộ xuất 1.01. Mặc định không có cờ vẫn là M5/M15/H1.
  D1 lấy tới 30/09/2026 00:00 UTC; chỉ báo chỉ được dùng high[1]/low[1].
  Phải đợi đúng tiến trình kết thúc, kiểm completed.csv/log orders=0;
  không coi 10.000 USD ảo là vốn chấm tiền, không mở MT5 chính.
- `prepare-author-daily-data.py` đối chiếu giá/khối lượng ngày trọn
  với M1 đã khóa, ghi `author-data-daily-v1/`, không đổi native-v3.
- `runtime/export-author-pdh.mjs check`: nguyên mã/mặc định, nối 33
  đầu ra chỉ đọc; tám mẫu 2.000 nến, cắt 750/1.500 và đổi mạnh ngày
  chưa biết. Mỗi nến phải nhận đúng ngày trước đã đóng. `export` chỉ
  sau kiểm đạt, ghi `author-signals-pdh-native-v1/`, không ghi đè.
- `verify-author-pdh.py --self-test`: sáu ca; không đối số so đủ 33
  trường trên tám bộ rồi ghi `author-pdh-lifecycles-native-v1/`.
  Chưa coi cờ dừng/chốt của nguồn là giá thoát hợp lệ sau điểm vào.
- `audit-author-pdh-entry-exits.py --self-test`: bốn ca; không đối số
  xem riêng nến vào/thoát cùng nến bằng M1, ghi
  `author-pdh-entry-exit-audit-v1/`. Không suy đường giá trong phút,
  mở tiền, bỏ trường hợp lỗi hoặc sửa luật tác giả.
- `audit-author-pdh-price-order.py --self-test`: sáu ca; không đối số
  kiểm cả cửa sổ của 1.344 thiết lập bằng M1, đối chiếu đủ nến với M1,
  ghi `author-pdh-price-order-v1/`. Chỉ định giá nếu toàn bộ nhóm hết
  thiếu thứ tự giá/mức chờ; không mở tổng tiền của nhóm còn thiếu.
- `audit-author-pdh-xau-quotes.py --self-test`: sáu ca; không đối số
  dùng bộ đọc giá cập nhật có sẵn ở `audit-results.py`, chỉ cho vàng.
  Bảy trường hợp được đối chiếu M1 và xét đúng cửa sổ tác giả; ghi
  `author-pdh-price-order-quotes-v2/`, giữ V1. Giá vẫn định tại mức gốc
  theo giả định trượt giá 0, không gọi là giá khớp thật/tài khoản Zero.
- `compare-author-results.py --include-pdh` tạo bảng V3 320 dòng,
  gồm SAR và PDH; giữ nguyên 280 dòng V2. Hai nhóm PDH đủ giá được
  thêm, sáu nhóm khác để thiếu, bản thắng đã xác minh vẫn null.

### Nguồn Chiến Lược Có Sẵn Lệnh Và Kiểm Bộ Khớp

- Nguồn ngoài LuxAlgo ở `author-public-strategies-v1/`; lưu nguyên
  byte từ API GitHub theo commit, có mã băm trong source-receipt.json.
  Không coi bản thử chỉ số là đã được xác nhận cho BTC/vàng.
- `runtime/check-authored-strategy.mjs fixtures`: ba ca thị trường/
  lệnh chờ, ghi `author-strategy-fixtures-check-v1.json`. `source` bị
  chặn nếu các ca chưa đạt; không tự mở lợi nhuận mã tác giả.
- `runtime/check-strategy-brackets-v1.mjs`: hai ca lệnh chờ với đầy
  đủ thông số mã, ghi `author-strategy-bracket-regression-v1.json`.
  Hiện cả hai sai và trả lỗi 1; không ghi đè bằng ca khác để ép đạt.
- Chưa dùng phần strategy.* PineTS 0.11.0 để xếp hạng nguồn mới;
  cần đối chiếu nền tảng gốc. Không sửa node_modules hoặc luật tác giả.

### Đối Chiếu SAR Trên TradingView

- `local/luxalgo-research-20261007/prepare-author-sar-native-fixture.py --inputs`:
  tạo bài Pine V3 và 16 ô dữ liệu; giữ nguyên thân tính của nguồn,
  500 nến x tám bộ x chín trường. Không gọi MT5 hoặc đặt lệnh.
- Không đối số/`--grouped` tái tạo V1/V2, bị giới hạn độ dài mã ở
  TradingView. Tất cả từ chối ghi đè; không coi tạo tệp là đã chạy Pine.
- V3 đã chạy trên TradingView: 32.000 trường giá/trạng thái khớp,
  hai chênh lệch trường hiển thị `openR` vẫn giữ nguyên, không nới sai số.
  Bằng chứng ở báo cáo 79 và `author-sar-native-engine-observation-v3.json`.

### SAR: Đối Chiếu Giá Cập Nhật Và Zero Demo

- `local/luxalgo-research-20261007/audit-author-sar-xau-quotes.py --self-test`:
  mười ca kiểm giá chạm/thứ tự; không đối số đối chiếu toàn bộ bốn
  khung vàng với bộ đọc `quoteday` có sẵn, giữ mức nguồn riêng với
  báo giá đầu tiên vượt mức. Chỉ đọc dữ liệu, không gọi MT5/gửi lệnh.
- Kết quả `author-sar-xau-quote-crossings-v1/`: 338.059 nến khớp,
  30.610 lần đổi hướng đúng thứ tự. Không tính lại giá khớp/tổng tiền.
- `verify-author-sar-xau-quotes.py --self-test`: sáu ca riêng; không
  đối số kiểm từng chạm và ngày/tháng độc lập. Đã đạt đủ 30.610 chạm,
  30.606 đường đóng/bốn đường mở và tổng ngày/tháng; giữ mức khớp gốc.
  Lượt đầu dừng không có lỗi chi tiết; lượt có tiến độ/bắt lỗi kết thúc
  mã 0, không đổi phép kiểm. Biên nhận có hậu tố `verification-v1.json`.
- `author-request-zero-demo-20261008.json` giữ yêu cầu loại tài khoản
  tại thời điểm đo báo cáo 80. Zero demo, lot thường, khi đó số dư còn chờ;
  không lấy vốn 5.000 USC hoặc bảng Cent cũ thay cho kết quả Zero.

### SAR: Vốn Lot Thường, Không Đổi Lệnh Nguồn

- `local/luxalgo-research-20261007/measure-author-sar-funding.py --self-test`:
  12 ca. Không đối số đo 80 trường hợp (tám nhóm x năm lot x hai mức
  bẩy giả định). Vàng dùng thứ tự báo giá, BTC dùng biên nến M1 và
  phút chạm đầu tiên. Giữ nguyên giá/lệnh; không chọn bỏ để vừa số dư.
- Kết quả ở `author-sar-zero-funding-v1/`. Vốn đầu vào vẫn null;
  tiền chỉ là quy đổi lot thường trên giá Standard theo giả định 0 phí,
  0 chênh lệch/trượt giá. Không phải đã đo tài khoản Zero thật.
- `verify-author-sar-funding.py --self-test`: 2.583 đường giá dựng
  x năm mức bẩy. Không đối số kiểm lại bằng từng khoảng giữ lệnh,
  khớp tám nhóm/80 trường hợp; biên nhận `author-sar-zero-funding-audit-v1.json`.
  Mọi công cụ từ chối ghi đè, không mở MT5/gửi lệnh hoặc sửa S1/MSNR.
- Báo cáo 81 nêu cách hiểu mốc vốn và phần còn thiếu; không coi số
  vốn vượt qua mẫu cũ là vốn khuyến nghị hay lời tương lai.

### Donchian: Giá Đóng Và Giá Cập Nhật Kế Tiếp

- `local/luxalgo-research-20261007/audit-author-donchian-close-prices.py --self-test`:
  bảy ca; không đối số đối chiếu mọi nến chuyển trạng thái Close 20/10
  với giá đầu tiên sau xác nhận. Vàng dùng báo giá, BTC dùng giá mở
  phút kế tiếp và không ghi giây khớp giả. Không tính lại tiền/lệnh.
- Kết quả `author-donchian-close-price-audit-v1/`; giá đóng trước
  đó là giả định quy đổi, không phải lệnh khớp được chỉ báo định nghĩa.
- `verify-donchian-close-prices.py`: đủ 45.284 nến/tám nhóm khớp;
  kiểm danh mục 231 ngày, phân biệt 228 ngày thực cần đọc. Biên nhận
  `author-donchian-close-price-verification-v1.json`. Từ chối ghi đè.
- Báo cáo 82 giữ rõ các cách hiểu thời điểm đóng/cập nhật mới, không
  tự chọn một cách để làm đẹp kết quả, sửa nguồn, gửi lệnh hoặc bật bot.

### Vốn 200 USD: Phân Loại Trên Kết Quả Đã Lưu

- Yêu cầu hiện hành `author-request-zero-demo-200usd-20261008.json`:
  Zero demo 200 USD, giữ năm lot thường và nguyên luật. Không sửa bản
  yêu cầu còn chờ vốn đã được mã băm của báo cáo 81 tham chiếu.
- `local/luxalgo-research-20261007/classify-author-200-usd.py --self-test`:
  bảy ca biên; không đối số kiểm tổng tám nhóm rồi phân loại 80 trường
  hợp SAR và 40 kiểm phụ tiền sau đóng Donchian. Không chạy lệnh mới.
- `author-balance-200usd-v1/` từ chối ghi đè; SAR có 34 đủ vốn theo mô
  hình, 46 không đủ. Donchian chưa hết tiền sau đóng không được gọi đủ
  vốn. Báo cáo 83 giữ giả định giá khớp, kỳ chia ngày/tháng và phần lỗ.
- Không sửa nguồn/S1/MSNR, loại lệnh để vừa vốn hoặc gọi đây là lời
  Zero đã xác minh. Không mở MT5, tạo cảnh báo hoặc bật giao dịch.

### ICT Nguyên Bản: Kiểm Trên TradingView Với 200 USD

- Nguồn guillemustafa-ux của báo cáo 78 chạy nguyên, đối chiếu mã băm
  và nội dung chép; đầu vào dùng trước giá ngày chưa biết phải tắt.
- Báo cáo 84 lưu hai lượt vàng 1/5 phút, vốn 200 USD, khối lượng biểu
  đồ 1, bẩy 1:2000, phí/trượt giá 0. Không coi đó là Exness hoặc đủ tháng.
- Với ô số có định dạng, nhập nhanh đã nối chữ. Phải chọn hết, xóa,
  gõ lại bằng bàn phím, chuyển ô và đọc giá trị nhận thật trước nhận kết quả.
- `author-ict-native-200usd-v1/` giữ thống kê, năm dòng lệnh 5 phút,
  cài đặt/ảnh và phần cài đặt sai đã bị bác. Chưa đo BTC/lot khác ở lượt này.
- Tự lưu tắt trong lúc thay AMD tạm theo quyền đã có; sau kiểm trả
  lại bố cục gốc MSNR/AMD và bật tự lưu như ban đầu. Không tạo cảnh báo,
  gửi lệnh, sửa S1/MSNR hoặc dùng bộ khớp PineTS đang sai để mở tiền.

### ICT BTC: Cài Đặt Phải Được Nhận Trước Khi Báo Tiền

- Báo cáo 85, `author-ict-native-btc-200usd-v1/`: BTC 15 phút đã xác
  nhận vốn 200/khối lượng 0,05/bẩy 400x/phí 0; giữ nguyên nguồn.
- Lượt 5 phút mới hiện vốn 25.000: giữ ngoài kết quả 200 USD. Không
  nhân/chia đơn giản vì giới hạn lỗ ngày gốc phụ thuộc tiền.
- Danh sách mã tìm kiếm thay đổi khi đang tải; không giữ số thứ tự
  dòng để nhấn về sau. Đợi hết tải, chọn đúng nhãn BTCUSD và kiểm mã
  biểu đồ đầy đủ, không lẫn BTCCAD hoặc BTCUSDT trước khi đo.
- Lỗi điều khiển không đồng nghĩa lượt tính đã kết thúc. Kiểm đúng
  tab/tiến độ trước hành động tiếp; tab mới mở dù lời gọi hết hạn thì
  lấy tab đã có, không mở thêm bản trùng. Dùng quản lý tab để đóng bản tạm.
- Người dùng đang mở kết nối Edge/Chrome. Lượt 85 đã kiểm tab 6 và
  trả tự lưu về bật, có bằng chứng mới. Cột mã thoát của bảng kiểm
  còn bật tạm; không dùng ảnh cũ hoặc ghi đè thay đổi mới của người dùng.

### ICT BTC 5 Phút: Năm Mức Khối Lượng Đo Riêng

- Báo cáo 86, `author-ict-native-btc-200usd-v2/`: giữ mã gốc/28 đầu vào,
  chạy riêng vốn 200 USD với 0,01-0,05, bẩy giả định 400x, phí/trượt giá 0.
- Bảng hiện 21/09-08/10, không phải chín tháng Exness. Đọc đủ 22 lệnh
  mỗi mức qua các trang bảng; 110 dòng không phải 110 mẫu độc lập.
- Cùng 16 lệnh vào/thoát trong nến chưa có thứ tự báo giá thật. Không
  gọi số dương là đã đạt kiểm không biết trước đường giá hoặc chọn bot.
- Khi bước chuẩn bị phần tử hết hạn nhưng chưa gửi phím, đọc lại nơi
  đang được chọn. Chỉ khi đúng mới dùng `pressKey(null, ...)`; không gửi
  phím khi chưa biết nơi nhận. Với tab thống kê/lệnh, thao tác nhấn chuột
  đã đổi tab khi phím chỉ chọn tab mà chưa mở. Luôn kiểm trạng thái sau đó.
- Chỉ đọc các dòng bảng nhìn thấy; không né giới hạn tải CSV trả phí.
  Lưu kết quả từng mức để tiếp tục từ đúng bước nếu thao tác bị ngắt.
- Lượt 86 đã trả cột mã thoát về tắt, đóng tab thử 7 và khôi phục tự lưu
  bật trên bố cục MSNR/AMD gốc. Không sửa S1/MSNR, tạo cảnh báo hay gửi lệnh.

### BTC Trading Robot: Kiểm Năm Dòng Tiền Gốc

- `local/luxalgo-research-20261007/runtime/btc-robot-money-check-v1.pine`
  giữ nguyên phần mã giao dịch của bản BTC 2.0 sau thống nhất xuống dòng;
  chỉ thêm bảng đọc `strategy.closedtrades.*` cho số 53/430/634/741/872.
- Chạy riêng trong Pine trên tab thử BTC B2PRIME 1 phút, vốn 200 USD,
  khối lượng 0,05, bẩy 400x, phí/trượt giá 0; giữ chín đầu vào tác giả.
  Không gắn cảnh báo hoặc tài khoản giao dịch. Không sửa tệp nguồn gốc.
- `author-btc-robot-money-check-v1/` giữ định nghĩa và kiểm phần nguồn
  giống hệt. Phải đối chiếu thời gian/giá của năm lệnh với báo cáo 88;
  bảng có số khác do cửa sổ giá đổi không được coi đạt.
- Đây là kiểm giá/tiền gốc của nền tảng, không phải thêm luật dừng/chốt,
  né tải CSV trả phí hoặc chứng minh thứ tự từng báo giá thật.

### Nguồn ICT MQL5 Nguyên Bản: Kiểm Biên Dịch Riêng

- `local/luxalgo-research-20261007/author-mql5-ict-native-v1/workspace/scripts/build.ps1`
  là bản sao không đổi của công cụ build hiện có. Truyền `-DataDir`
  là `author-mql5-ict-native-v1/compile-terminal` và `-MetaEditor` là
  chương trình trong `local/wave3-demo-55/terminal`. Không dùng mặc định
  của `scripts/build.ps1` vì mặc định trỏ MT5 chính.
- Ba `-Target` đã kiểm: `Experts\AuthorICT\ICT_EA.mq5`,
  `Experts\DarulaICT\ICT_EA.mq5`, `Experts\CodeBase59714\Bias Ea.mq5`.
  Hai bản cuối 0 lỗi/0 cảnh báo; bản đầu lỗi, không tự sửa nguồn.
- Mã/ZIP và các phép so nằm trong thư mục nghiên cứu riêng, báo cáo 90.
  Bước này chỉ biên dịch, chưa có công cụ chạy tiền nguyên bản hoặc bật
  bot. Không dùng `run-tester.ps1` của kho chính cho các nguồn này.

### Máy Thử Riêng Cho Nguồn ICT CodeBase 59714

- Thư mục công cụ:
  `local/luxalgo-research-20261007/author-mql5-ict-native-v1/workspace/`.
  `scripts/run-native-author.ps1 -Mode PrepareData -RunName <mới>` nhập
  báo giá 24 byte đã đóng băng vào mã giả riêng, giữ thứ tự và đọc lại
  từng báo giá/nến M1. Thêm `-CheckOnly` chỉ kiểm, không mở MT5.
- `mql5/Scripts/AuthorResearch/PrepareNativeTicks.mq5` chỉ xử lý giá,
  không gửi lệnh. Từ chối chạy ngoài `local/wave3-demo-55/terminal`,
  không ghi đè mã giả hoặc biên nhận đã có. Giá mua bằng giá bán và
  phí giữ qua đêm tắt là mô hình trước chi phí, không phải lịch sử Zero.
- `scripts/run-native-author.ps1 -Mode Test -RunName <mới> -DataRun <lượt
  nhập đã đạt> -Period M1|M5|M15|H1 -Lot 0.01|0.02|0.03|0.04|0.05`
  dùng nguyên EX5 tự biên dịch của tác giả, vốn 200 USD, tháng 2/2026,
  giá từng lần cập nhật thật. Chỉ đổi chế độ/khối lượng theo đầu vào
  nguồn có sẵn; phải đối chiếu toàn bộ đầu vào thực nhận trong báo cáo.
- Luôn tắt gửi lệnh ngoài máy thử, DLL/máy tính từ xa/đám mây; không
  dừng terminal đang bận hoặc MT5 chính. Công cụ chờ đúng tiến trình;
  thiếu báo cáo/biên nhận thì không nhận kết quả tiền.

### Kiểm Giá Và Lịch Giờ Của Máy Thử Tác Giả

- Công cụ nghiên cứu trên có thêm `-Mode VerifyData` để chỉ đọc thông
  số mã sau khởi động và `-Mode AuditTicks` để kiểm từng giá thực nhận
  trong máy thử; bắt buộc chỉ rõ `-DataRun`, `-VerifyRun` phù hợp.
- `-Mode Test` cần thêm `-AuditRun` đã đạt. `quarantine.json` chặn mã
  bị phát hiện sai giờ/đơn vị tiền; không đổi tên rồi bỏ qua nguyên nhân.
- `workspace/scripts/audit-native-author.py --output <tệp mới>` đọc
  báo cáo bằng bộ đọc HTML, kiểm đầu vào gốc, sổ tiền và lần chạm dừng/
  chốt đầu tiên trên giá đã lưu. Không ghi đè bằng chứng cũ.
- Báo cáo 91 đã loại cả 20 lượt tháng 2 vì lịch mùa hè sao chép sai;
  cần kiểm lịch mùa đông, khoảng chỉ đóng lệnh và thông số Zero trước đo lại.
  Giá mua bằng giá bán vẫn chỉ là mô hình trước chi phí từ Standard.

### Kiểm Phần Tính Gốc Trước Mốc Dừng

- `run-native-author.ps1 -Mode AuditTicks -Until 2026.02.03` chỉ đọc
  giá/phần tính; dừng bằng đồng hồ trước khi xử lý giá đầu tiên từ mốc.
  `-Until 2026.03.01` kiểm đủ tháng. Không dùng mốc ngắn cho `-Mode Test`.
- `workspace/scripts/check-native-prefix.py --prefix <thư mục lượt ngắn>
  --full <thư mục lượt đủ> --output <tệp mới>` so từng dòng phần tính gốc,
  ATR, giờ biết; kiểm báo cáo không có lệnh và tám nguồn tác giả không đổi.
- `-ProbeTradeMode` chỉ kiểm khả năng đổi thông số trong lượt không đặt
  lệnh. Kết quả hiện tại là 4014/không đổi; không dùng nó như bộ mô phỏng
  khoảng chỉ được đóng hoặc bỏ chặn `quarantine.json`.
- Lượt mới lưu riêng nguồn được biên dịch, EX5 và nhật ký biên dịch
  ngay trước chạy. Giữ các bản cũ và mã băm, không ghi đè bằng chứng.
- Báo cáo 92: phần tính đã so được, toàn bộ khớp lệnh/vốn/chọn phương
  pháp tốt nhất chưa đạt. Không gọi kiểm phần tính là kết quả lợi nhuận.

### Ca Kiểm Giờ Nhận Giá Và Giờ Giao Dịch Của MT5

- `run-native-author.ps1 -Mode PrepareFixture -RunName <mới> -Symbol
  XAUUSD_FIX_<tên mới> -FixtureKind TP|SL|SO [-QuotesDuringBreak]` chỉ
  tạo bảy giá giả và lịch giờ riêng; không nhập giá thị trường hoặc gửi lệnh.
- `-Mode TestFixture -DataRun <lượt tạo> -RunName <mới> -Symbol <đúng mã>
  -FixtureKind <đúng ca> [-QuotesDuringBreak] -Period M1|M5|M15|H1`
  chỉ đặt lệnh trong máy thử để kiểm dừng/chốt/hết vốn và yêu cầu mở
  trong giờ nghỉ. EA từ chối chạy nếu không ở máy thử hoặc sai tiền tố mã.
- Mọi kết quả có nhãn `SYNTHETIC_BROKER_FIXTURE_NOT_STRATEGY_PROFIT`;
  không nhập vào bảng lời của tác giả, bỏ chặn mã sai lịch, bật giao dịch
  ngoài máy thử hoặc đổi luật S1/MSNR. Định nghĩa ca khóa trước khi chạy
  trong `author-mql5-ict-native-v1/broker-fixture-definition-v1.json`.

- `-FullTrading` chỉ dành cho ca giả `SO` có nhận giá liên tục để kiểm
  riêng xử lý hết vốn; không dùng cho lượt đo tác giả hoặc né giờ thị trường.
- `workspace/scripts/check-broker-fixtures.py --output <tệp mới>` kiểm
  nguồn/EX5 đúng lượt, lệnh thực sự khớp trong máy thử, giá/thời điểm đóng
  và mã từ chối. Ca không phát giá/không mở được lệnh đầu không được nhận.
- Báo cáo 93: tách giờ không đáp ứng dừng/chốt trong khoảng chỉ được đóng;
  các ca hết vốn cũng có độ trễ. `native-execution-gate.json` chặn thêm
  tiền của mô hình tác giả hiện tại, kể cả đổi tên mã. Không bỏ chặn để
  chạy lại cùng cách đo sai. Các ca giả không được xếp hạng lợi nhuận.

### Đối Chiếu Nguồn Giá BTC/Vàng Cùng Tháng 6

- `scripts/tai-tick-exness.mjs --ma BTCUSDm --tu 2026-06 --den 2026-06
  --giu-nguon <thư mục mới>` giữ ZIP gốc; không ghi đè nguồn đã lưu hoặc
  xóa thư mục tạm có dữ liệu. Cần `curl` và `unzip` trong PATH. Vẫn giữ
  chặn dữ liệu từ 07/2026 và định dạng 10 byte cũ, không dùng riêng dấu
  `.xong_YYYY-MM` làm bằng chứng kho có dữ liệu.
- `local/luxalgo-research-20261007/common-june-quotes-v1/audit-common-quotes.py
  --btc-zip <ZIP gốc> --derived <thư mục BTC 10 byte/ngày> --gold <thư mục
  vàng 24 byte/ngày> --out <thư mục mới>` so từng dòng nguồn, thứ tự và
  giá, lưu BTC 24 byte không cắt chênh lệch, kiểm vàng mà không sửa nguồn.
- Thêm `--readback-only` với cùng `--out` để đọc lại toàn bộ BTC 24 byte
  và so CSV gốc. Từ chối ghi đè biên nhận; không chạy lại vào đầu ra đã có.
- Báo cáo 94 chỉ nhận kiểm dữ liệu. Chưa có phần BTC chuẩn bị trước
  tháng được kiểm, lịch sử Zero hoặc kết quả tiền mới; không bỏ chặn
  `native-execution-gate.json` hoặc sửa luật tác giả từ bước này.

- Báo cáo 95 bổ sung `--month 2026-05` cho công cụ kiểm trên; mặc
  định vẫn tháng 6. Đầu ra tháng 5 phải ở thư mục mới, không ghi đè
  `verified-v1` tháng 6. Kho tải hiện có cũng nhận tháng 5 và giữ ZIP.
- Với một thư mục đã kiểm, thêm `--compare-native-only --native-bars-dir
  <author-data-native-v3>` để so BTC bốn khung theo cùng giờ mở và ghi
  `native-bar-comparison.json` mới. Giá và số lần cập nhật được kiểm
  riêng; khác biệt làm lệnh thoát khác 0. Không ép khớp bằng dịch giờ/
  giá hoặc dùng nến cũ để lấp phút không có báo giá.
- Hai nguồn BTC tháng 5/6 không khớp. Đọc cảnh báo
  `common-june-quotes-v1/btc-native-price-compatibility.json` trước khi
  chuẩn bị bộ giá mới. Đây là cảnh báo bằng chứng, không phải cổng
  đã được gọi trong phần gửi lệnh. Đủ số nến trước tháng không chứng
  minh máy thử đã bắt đầu đúng ngày hoặc đã đo được tiền.

### BTC Tháng 6: Kiểm Phần Tính Trong MT5 Riêng

- `author-mql5-ict-native-v1/workspace/scripts/run-native-author.ps1`
  thêm `-StudyProfile BTC_JUNE -Symbol BTCUSD_AN_202606_V1`, chỉ cho
  `PrepareData`, `VerifyData`, `AuditTicks`; không cho chạy tiền/ca lệnh.
- Dùng dữ liệu 24 byte đã kiểm tại Common
  `Wave3\author_native_20261008\btc_public_20260506_v1`, gồm tháng 5/6.
  `PrepareNativeTicks.mq5` giữ hai giá gốc khi `InpZeroCost=false`;
  `VerifyNativeSequence.mq5` so cả giá mua/bán, đọc phần tính nguyên bản
  trên bốn khung, không đặt lệnh. Không dùng nguồn này làm lịch sử Zero.
- Mốc `-Until 2026.06.03` đối chiếu đầu tháng; `2026.07.01` kiểm đủ
  tháng. Máy thử BTC mở cửa sổ thêm một ngày, dừng tính trước mốc bằng
  đồng hồ để không bỏ giá giây cuối; không cần dữ liệu tháng 7.
- `check-native-prefix.py` so hai lượt BTC, không áp lịch mùa đông
  của vàng vào BTC. Cấu hình mặc định `GOLD_FEB` vẫn giữ phạm vi cũ.
  Báo cáo 96 chỉ đạt phần tính/giá, không mở cổng tiền của báo cáo 93.

### Thử Ghép Dừng/Chốt Theo Yêu Cầu Mới

- Khóa `docs/research/97-exit-transfer-lock.json` và phần bổ sung ghi
  quyền người dùng cho thử ghép dừng/chốt. Đây không còn là kết quả
  nguyên bản tác giả; không sửa các tệp Pine gốc hoặc mở cổng tiền cũ.
- `local/luxalgo-research-20261009/exit-transfer-v1/prepare-data.py`
  kiểm mã băm giá tháng 5/6 và tạo bộ nến/giá thống nhất BTC/vàng.
- `local/luxalgo-research-20261007/runtime/export-exit-transfer-entry.mjs
  probe|export` chỉ nối đầu ra đọc vào mã gốc FVG Instantaneous Mitigation;
  so toàn bộ điều kiện mua/bán độc lập, kiểm cắt dữ liệu ở `probe`.
  Probe v2 dùng mốc ngắn thật trên cả H1; giữ v1, không coi H1 v1 là
  phép cắt có ý nghĩa. Chưa gọi phần khớp `strategy.*` đang không đạt.
- Vốn 200 USD riêng mỗi mã; bốn khoảng dừng/chốt, bốn khung, năm lot.
  Chọn khoảng dừng/chốt bằng nửa cuối tháng 5; tháng 6 theo lịch Việt
  Nam là phần kiểm sau. Không cộng ba mốc chốt thành tổng lời 6R.

- `exit-transfer-v1/measure.py --self-test`: 12 ca khớp quote và tiền;
  `--check-signals`: tám bộ nến/ATR độc lập, chưa mở tiền. Không đối số
  đo training trước rồi khóa lựa chọn vào `selection-before-june.json`
  trước validation. Không gọi phần khớp `strategy.*` PineTS hoặc MT5.
- `exit-transfer-v1/verify-money.py` so 64 trường hợp/320 dòng tiền
  độc lập bằng cộng từng vị thế trên toàn đường giá, bảng ngày, mức
  giảm và chặn vốn. Không ghi đè bằng chứng; không dùng kiểm toán học
  để khẳng định đúng toàn bộ khớp lệnh Exness thực.
- Giữ `signals-probe-v1` như bằng chứng mốc H1 ban đầu không ngắn;
  v2 có mốc ngắn thật. Bốn mức thoát cùng một tín hiệu không được
  coi là bốn phương pháp độc lập để gom lãi. Báo cáo 97 nêu số dương,
  phần lệnh mở và các giới hạn lịch giờ/đòn bẩy/đóng hết vốn còn thiếu.

### Mở Rộng Chỉ Báo Điểm Vào, Lượt 98

- Khóa `98-entry-indicator-batch-lock.json`/`.sha256` và phần bổ sung:
  MACD hai cảnh báo, SuperTrend, RSI Failure Swing. Không sửa nguồn
  hoặc dữ liệu/luật tiền của lượt 97; chưa gọi các kiểu cảnh báo là
  các chỉ báo độc lập để cộng lãi.
- `runtime/export-entry-batch-v2.mjs probe|export` trong nghiên cứu
  07/10 giữ nguyên thân nguồn, chỉ nối trường đọc; mẫu cắt ngắn thật
  trên cả H1. `exit-transfer-batch-v2/verify-signals.py probe|export`
  so số, trạng thái, tín hiệu độc lập và giữ mọi khác biệt.
- MACD chưa đạt vì khác giả thuyết khởi tạo EMA; chưa biết bên nào
  khớp nền tảng gốc, không bỏ dòng đầu hoặc nới phép kiểm để chạy tiền.
  `measure-batch.py` chỉ nhận nguồn đạt trên cả mẫu và toàn dữ liệu.
- `measure-batch.py` và `verify-money-batch.py` gọi lại nguyên hàm
  đã kiểm ở lượt 97; từ chối nếu mã băm khác. Chọn tháng 5 trước khi
  mở tiền tháng 6. Chỉ kiểm mô hình nghiên cứu, không gửi lệnh/đổi S1.
- Lượt đầy đủ: SuperTrend/RSI khớp 376.446 quan sát; 128 trường hợp/
  640 dòng tiền được kiểm độc lập. MACD vẫn bị loại khỏi đo tiền.
  Đọc `98-entry-indicator-batch-results.md`; không chạy lại vào thư
  mục đã có hoặc dùng tháng 6 để sửa lựa chọn rồi gọi kiểm độc lập.

### Phá Cản Thất Bại Và Tiếp Diễn Sau Quét Giá, Lượt 99

- Khóa `99-entry-sweep-continuation-lock.json`/`.sha256` trước đo.
  `runtime/export-entry-batch-v3.mjs probe|export` giữ thân nguồn,
  đọc đúng cảnh báo False Breakout và dấu B của Rubber Band; không
  dùng cảnh báo Sweep sớm như điểm vào tiếp diễn.
- `exit-transfer-batch-v3/verify-signals.py probe|export` kiểm số,
  tín hiệu, trạng thái và mốc biết. Một nguồn lỗi được giữ hồ sơ,
  không làm nguồn đã kiểm được tự mất hoặc được tính tiền khi chưa đạt.
- Dấu cấu trúc không mặc nhiên là điểm mua/bán. 1-2-3 có mốc dừng
  điểm 1 phải giữ riêng; không thay bằng ATR rồi gọi đúng tác giả.
  Chưa đổi cổng dữ liệu tháng 7, nguồn gốc, S1 hoặc bật giao dịch.
- Phép đối chiếu ban đầu lấy cửa sổ thiếu nến; giữ nguyên tệp v1 và
  báo cáo lỗi. Dùng `verify-signals-v2.py probe|export`: đủ nến hai
  phía của đỉnh/đáy, đủ 10 nến vùng; so cả giá trị chưa có, không bỏ
  dòng đầu. Khóa sửa ở phần bổ sung, không sửa chỉ báo hoặc bộ chạy.
- `measure-batch.py` / `verify-money-batch.py` giữ hàm tiền lượt 97.
  Nếu có hai hướng trên cùng nến, giữ cả hai quan sát riêng tại
  cùng giờ; không ngầm chọn mua. Ca dựng kiểm riêng giữ hai hướng,
  không phải kết quả tiền của tác giả. Chưa đo khi kiểm đầy đủ chưa đạt.
- `summarize-selected.py` chỉ chia mua/bán của cặp đã khóa ở 0,01,
  kiểm từng phần độc lập và cộng lại đúng tổng tiền. Không lọc bỏ
  hướng thua, thêm tài khoản/vốn, hoặc cộng các mức giảm riêng để
  gọi là mức giảm chung. Chỉ có kỳ 15-31/05 và tháng 6, không cả năm.
- Lượt 99 đã kiểm 128 trường hợp/640 dòng tiền và 64 phần mua/bán.
  Đọc `99-entry-sweep-continuation-results.md`; chưa thêm bản dương
  cả hai kỳ. Thư mục đầu ra đã có bằng chứng, không chạy đè.

### Ghép Chung Vốn 200 USD Mỗi Mã, Lượt 100

- Khóa `100-shared-capital-lock.json`/`.sha256`: hai cách lấy thành
  viên, theo số tháng 5 và theo số tháng 6 đã xem. Cách sau chỉ kiểm
  vốn khi nhìn lại; cách đầu cũng không được gọi là kiểm mù mới vì
  đã biết kết quả từng bản trước khi đặt luật ghép.
- `shared-capital-v1/measure-portfolio.py self-test|freeze|measure`
  trong nghiên cứu 09/10: kiểm mã băm ba lượt nguồn, giữ một cặp đã
  chọn mỗi chỉ báo/mã/khung, khóa thành viên trước khi tính chung.
- Giữ nguyên từng lệnh, dừng/chốt, tín hiệu trùng/đối hướng và hồ sơ
  từ chối. Không thêm chặn lệnh để cứu vốn. Tính lại tiền và mức
  giảm chung trên đường giá; không cộng các mức giảm hoặc vốn 200
  riêng của từng bản. Tháng 7 và S1 vẫn giữ khóa, không gửi lệnh.
- `shared-capital-v1/verify-portfolio.py` dựng lại đúng từng lệnh và
  hồ sơ từ chối từ nguồn đã khóa, kiểm tiền trên từng báo giá, tiền
  đóng mỗi ngày và mua/bán riêng. Bộ lấy bằng tháng 6 không chạy
  lùi sang tháng 5; dự kiến sáu trường hợp/30 dòng tiền, 12 phần
  mua/bán, chỉ là kiểm vốn lịch sử, không phải kiểm tháng mới chưa xem.
- Sáu trường hợp/30 dòng và 12 phần đã khớp; đọc báo cáo 100.
  Bộ lấy theo tháng 5 sang tháng 6 không cho tổng dương ở 0,01,
  các lot cao hơn không qua vốn. Không chạy đè thư mục bằng chứng
  hoặc coi bộ giữ người thắng tháng 6 là đo không biết tương lai.

### 1-2-3: Giữ Mốc Dừng Điểm 1, Lượt 101

- Khóa `101-reversal123-stop-lock.json`/`.sha256`. Giữ nguyên nguồn,
  đầu vào và hai cảnh báo Trigger; không dùng Formed/Invalidated
  hoặc vị trí nhãn quá khứ làm điểm vào. Mốc điểm 1 không đổi thành
  ATR, điểm 3, thêm đệm hoặc siết để kết quả đẹp hơn.
- `runtime/export-reversal123.mjs probe|export` trong nghiên cứu
  07/10 chỉ nối đầu ra đọc. Đọc điểm 1 của đối tượng trước nến
  hoàn thành; mọi Trigger phải lấy được mốc nguồn, không đoán bù.
- `reversal123-stop-v1/verify-signals.py probe|export` trong nghiên
  cứu 09/10 so cả trạng thái, cảnh báo, đỉnh/đáy và mốc điểm 1/2,
  cùng mẫu cắt ngắn thật ở mọi khung, trước khi được mở tiền.
- Chốt 1/2/3 lần khoảng giá vào đến điểm 1 là phần thử còn thiếu,
  không phải bộ lệnh tài khoản nguyên bản. Không mở tháng 7 hoặc S1.
- Mẫu đọc ban đầu chưa qua cắt dữ liệu; giữ CSV/biên nhận lỗi.
  `reversal123-stop-v1/inspect-probe.py` chỉ kiểm khác biệt, không
  mở tiền. `runtime/reversal123-observer-fixture.mjs` kiểm việc đọc
  trường số sau khi xóa giá trị; số dựng không phải lời tác giả.
- Ca dựng tái hiện cột tên chỉ có 25/30 nến. Dùng
  `runtime/verify-reversal123-observer-fixture.mjs` để khẳng định
  lỗi, rồi `export-reversal123-v2.mjs` / `verify-signals-v2.py`:
  đọc số tại nến, buộc mọi cột đủ dòng và cùng giờ. Không bù dòng,
  bỏ trường lệch, sửa nguồn hoặc bộ chạy; không dùng CSV v1 đo tiền.
- `reversal123-stop-v1/measure.py --self-test` kiểm mức điểm 1 và
  chốt theo khoảng từ giá khớp; không dùng ATR thay dừng. Không đối
  số đo ba mức chốt, khóa lựa chọn tháng 5 trước tiền tháng 6.
  `verify-money.py` so lại mốc nguồn, mức chốt, tiền và từng ngày
  độc lập; dự kiến 48 trường hợp/240 dòng, không gửi lệnh tài khoản.
- Đã khớp 48 trường hợp/240 dòng và 4.374 bản ghi lệnh lặp qua mức
  chốt. `summarize-selected.py` phân rã 32 phần mua/bán của lựa chọn
  đã khóa, kiểm tiền từng báo giá và cộng đúng bản chung, không lọc
  hướng thua hoặc thêm vốn. Đọc `101-reversal123-results.md`; không
  chạy đè bằng chứng. Vàng 15 phút từng xuống 1,93 ở kỳ chọn dù kết
  thúc có lời; không gọi số dương hai kỳ là đủ ổn định.

### Halftrend Và Đảo Chiều Ba Nến, Lượt 103

- Khóa `103-halftrend-threebar-lock.json`/`.sha256` và khóa phần đọc
  riêng trước mẫu. Ba họ tín hiệu trên hai tệp gốc: Halftrend đổi hướng,
  Halftrend bật khỏi kênh, dấu tam giác phát hiện Three Bar Reversal.
  Không gọi hai cảnh báo Halftrend là hai chỉ báo độc lập để cộng lãi.
- `runtime/export-entry-batch-v4.mjs probe|export` ở nghiên cứu 07/10
  giữ nguyên thân nguồn/mặc định, nối số chỉ đọc; buộc mọi cột đủ nến,
  đúng giờ và mẫu cắt ngắn thật trên cả H1. Không dùng dấu xác nhận đặt
  lùi của mẫu ba nến, thay mặc định hoặc giả đường giá giữa nến đã mất.
- `exit-transfer-batch-v4/verify-signals.py self-test|probe|export`
  trong nghiên cứu 09/10 so độc lập tín hiệu, trạng thái, các mức nguồn
  và ATR dùng thử. Bốn ca dựng kiểm khởi đầu/đổi hướng/giữ đường trên
  nến đổi hướng và vòng đời mẫu tăng/giảm; chưa phải lợi nhuận.
- Chỉ mở tiền cho họ đã khớp cả mẫu và toàn dữ liệu. Bốn cặp dừng/chốt
  lượt 97 là phần thử thêm; không phải dừng theo mép kênh/mẫu của tác giả.
  Nguồn cần kiểm lại phiên bản giữ riêng, không sửa nguồn để chạy được.
  Dữ liệu tháng 7, bộ tiền cũ, S1/MSNR và giao dịch vẫn giữ nguyên.
- `exit-transfer-batch-v4/measure-batch.py` tái dùng nguyên bộ giá/tiền
  lượt 97, khóa lựa chọn tháng 5 trước tiền tháng 6. `verify-money-batch.py`
  dựng lại độc lập từng sự kiện, mốc dừng/chốt, báo giá chạm đầu tiên,
  hồ sơ từ chối và tiền đóng từng ngày trước khi nhận số lời/lỗ.
- `exit-transfer-batch-v4/summarize-selected.py` tái dùng cách phân rã
  mua/bán đã kiểm của lượt 99, chỉ đổi khóa sang 103; không thêm lọc.
  `inspect-sma.py` chỉ ghi chẩn đoán khác biệt số của Halftrend, không
  mở tiền hoặc sửa nguồn/thư viện/nới phép so; giữ cả chẩn đoán v1 lỗi
  ghi kiểu dữ liệu. Kết quả chẩn đoán không phải xác nhận nền tảng gốc.
- Đã kiểm tiền riêng mẫu ba nến: 64 trường hợp/320 dòng, 20.121 bản ghi
  lệnh lặp qua cặp thoát và 32 phần mua/bán khớp độc lập. Hai họ Halftrend
  bị loại khỏi tiền vì lượt đủ không khớp, dù mẫu ngắn đã qua. Không sửa
  nguồn hoặc nới phép so để đưa chúng vào bảng lời. Đọc báo cáo 103.

### Quét Phiên: Đọc Đúng Mốc Dừng/Chốt Gốc, Lượt 104

- Khóa `104-session-authored-levels-lock.json`/`.sha256` và phần đọc
  trước mẫu. Session Sweep & iFVG RR mặc định London 08-16 UTC,
  dừng iFVG/fallback ATR và chốt hai ATR như mã gốc, không đổi thành 2R.
- Cờ cảnh báo hoàn thành và bộ đếm số mẫu trong nguồn luôn tắt/0;
  giữ nguyên, không thêm cảnh báo hoặc giới hạn hai lệnh. Chỉ đọc
  mẫu vẽ gốc đã xác nhận và các mức của chính hai khung lời/lỗ đó.
- `runtime/export-session-levels.mjs probe|export` ở nghiên cứu 07/10
  nối số chỉ đọc; mỗi lần xử lý một nến để bắt đúng khung vừa được vẽ,
  không lấy ảnh cuối nhiều nến để đoán điểm quá khứ. Giá/mốc biết không
  đặt lùi. Bề rộng vẽ mười nến không phải hạn đóng lệnh.
- `session-authored-levels-v1/verify-signals.py self-test|probe|export`
  trong nghiên cứu 09/10 so độc lập giờ UTC, phiên/vùng/quét/đường,
  mẫu vẽ và giá dừng/chốt. Sáu ca dựng kiểm tăng/giảm, cùng nến, giữ
  điểm bằng nhau, trạng thái thiếu đường và dừng theo gap gốc.
- Chưa mở tiền nếu mẫu/toàn dữ liệu chưa khớp. Chưa gọi đây là kết
  quả chiến lược tài khoản hoàn chỉnh của tác giả, không đổi S1/MSNR,
  bộ tiền cũ, dữ liệu tháng 7 hoặc bật giao dịch. Bản FVG+Sweep+CISD
  dùng khung lớn chưa đóng ở M1/M5 giữ ngoài đo tiền lịch sử; không
  tự dịch trường dữ liệu để sửa nguồn. TradingView hiện tải lỗi nên
  chưa có đối chiếu phép tính trên nền tảng gốc mới.
- `session-authored-levels-v1/audit-candidate-causality.py` giữ mã
  FVG+Sweep+CISD, so giá 15 phút cuối cùng với giá thực sự biết ở nến
  đầu 1/5 phút. Chỉ là kiểm đầu vào/thời điểm, không chạy toàn chỉ báo
  hoặc tính lợi nhuận của nguồn bị chặn.
- `session-authored-levels-v1/measure.py --self-test` kiểm năm ca
  giá gốc/nhảy giá/không đóng cuối kỳ, kể cả chốt theo mốc gốc vẫn lỗ
  vì chênh mua/bán. Không loại trường hợp này để làm đẹp tỷ lệ thắng.
  Không đối số đo đúng một bộ mốc mặc định, không chọn lại theo tiền
  tháng 5/6. Dùng lại nguyên sổ tiền lượt 97; không làm tròn/dời mốc
  gốc hoặc coi khoảng vẽ mười nến là hạn giữ lệnh.
- `session-authored-levels-v1/verify-money.py` dựng lại mọi mẫu từ
  tệp đọc gốc, giữ đúng giá dừng/chốt, kiểm cập nhật vào/đóng đầu tiên,
  hồ sơ từ chối và tiền đóng từng ngày. Tái dùng bộ kiểm tiền độc lập
  của lượt 97; không nhận số trước khi phép kiểm này đạt.
- `session-authored-levels-v1/summarize-selected.py` phân rã mua/bán
  của đúng bộ mặc định, so lại từng phần và tổng. Không chọn lại theo
  lãi/lỗ, thêm vốn hoặc coi các phần là hai tài khoản riêng đủ vốn.
- Đã khớp 16 trường hợp/80 dòng tiền/258 lệnh và 32 phần mua/bán.
  Đọc `104-session-authored-levels-results.md`. Bộ mặc định đa phần âm;
  vàng H1 dương ít nhưng sụt lớn, không dùng số cuối kỳ để gọi là ổn.
  Telegram xác nhận hai tin 6/7. Không chạy đè bằng chứng hoặc coi
  cờ cảnh báo đang tắt là tín hiệu chạy bot được ngay.

### Reclaimed Order Block, Lượt 105

- Khóa `105-reclaimed-ob-lock.json`/`.sha256` và phần đọc trước mẫu.
  Giữ toàn bộ mặc định, chỉ lấy cảnh báo Reclaim, không biến Candidate
  hoặc Retired thành điểm vào. Nếu hai hướng gốc cùng báo thì giữ cả hai.
- `runtime/export-reclaimed-ob.mjs probe|export` ở nghiên cứu 07/10
  chạy ba lượt đọc độc lập: giá/nguồn/trạng thái, số đếm/thời điểm,
  cờ đang thăm/vi phạm/râu. Mỗi lượt không quá 63 phép vẽ kể cả sáu
  cảnh báo gốc; ghép chỉ khi mọi trường chung/giờ/nến giống hệt.
  Không thay từng vùng bằng tổng có thể trùng hoặc sửa mã nguồn.
- `reclaimed-ob-v1/verify-signals.py self-test|probe|export` trong
  nghiên cứu 09/10 so từng trường của từng vị trí vùng, cả rỗng. Chín
  nhóm ca dựng kiểm Candidate/Reclaim, lần thứ ba cùng bỏ vùng, hồi
  từ vi phạm, hết hạn, chạm một phía, thứ tự giới hạn và vùng giảm.
- Giữ phép chạm một phía, cách đếm ba nến kể từ lần trước, mức bỏ
  vùng/giới hạn của nguồn. Không thêm nến rời vùng thật sự, giữ lượt
  chạm giữa những lần tạo lại hoặc loại tín hiệu cuối cùng lúc bỏ vùng.
  Bốn cặp dừng/chốt lượt 97 chỉ là phần thử thêm, không dừng gốc của
  vùng. Chưa mở tiền khi mẫu/toàn dữ liệu chưa khớp; không đổi S1/MSNR,
  cổng tiền nguyên bản cũ hoặc dữ liệu tháng 7, không bật giao dịch.
- `reclaimed-ob-v1/measure-batch.py`, `verify-money-batch.py` và
  `summarize-selected.py` tái dùng nguyên cách đo/kiểm/phân rã của
  lượt 103, chỉ trỏ khóa/phần đọc 105. Chỉ chạy tiền cho nguồn khớp
  đủ tám bộ ở cả mẫu và toàn dữ liệu; chọn cặp tháng 5 trước tiền tháng 6.
- Kiểm đầy đủ v1 phát hiện cờ râu BTC 1 phút lệch năm nến, chưa mở tiền.
  `reclaimed-ob-v1/inspect-wick.py` lưu truy vết số tại nến đầu lệch;
  hai vế cùng 18,88 nhưng phép so Python chưa làm tròn như Pine.
  Giữ v1 và lỗi; khóa bổ sung `105-reclaimed-ob-verification-supplement.json`.
  `verify-signals-v2.py self-test|probe|export` áp dụng quy tắc chín chữ
  số sau dấu phẩy của tài liệu TradingView vào phép so số của bài kiểm.
  Không nới sai số kết quả, bỏ nến/trường hoặc sửa nguồn/thư viện.
  Bản đo tiền chỉ nhận kiểm v2 trên cả mẫu và toàn dữ liệu.
- V2 đã khớp 188.223 nến; 64 trường hợp/320 dòng tiền/2.134 bản ghi
  lệnh lặp và 32 phần mua/bán được kiểm độc lập. Báo cáo 105 giữ cả
  số thua; chưa thêm bản đã chọn dương hai kỳ. Telegram xác nhận hai
  tin 8/9. Không chạy đè bằng chứng hoặc coi bản thử là tiền sàn thật.
  Cặp khác GOLD_TP1 vàng 1 phút dương hai kỳ được ghi riêng sau khi
  xem tháng 6; không đổi lựa chọn trước. Tin vàng 9 được sửa thêm một
  dòng, BTC 8 không đổi; 20 ca gửi giả đã kiểm việc cập nhật một mã.
- `candidate-overview-v1/summarize.py` trong nghiên cứu 09/10 chỉ
  so sánh các bộ đã đo/kiểm xong cùng tháng 5/6. Kiểm lại mã băm,
  giữ cặp đã khóa và vốn 200 từng lượt, tách lệnh mở/mẫu ít/vốn yếu.
  Đây là xếp số đã biết, không phải đo kỳ mới hoặc lợi nhuận ghép;
  bảng v1 chụp trước lượt 105, không chọn lại cặp theo tháng 6.
- `candidate-overview-v1/verify.py` so độc lập 320 tổ hợp, cờ vốn/
  mẫu ít/lệnh mở và số xếp cao nhất với đúng trường hợp đã khóa.
  Không chạy tiền mới; bảng người dùng ở `LUXALGO_VERIFIED_OVERVIEW.md`.

### SFP: Dấu Ban Đầu Và Xác Nhận, Lượt 106

- Khóa `106-sfp-modes-lock.json`/`.sha256` trước mẫu và tiền. Hai cách
  vào được trang tác giả nêu, cùng một nguồn/mặc định; không coi là
  hai chỉ báo độc lập để cộng lãi. Dấu ban đầu và dấu tam giác xác
  nhận được đọc tại nến đóng thật, không kéo điểm vào lùi về nhãn cũ.
- `runtime/export-sfp-modes.mjs probe|export` giữ nguyên thân nguồn,
  xử lý từng nến, lưu nhãn gốc theo giờ/vị trí/chữ/kiểu cùng trạng thái
  số. Mẫu cắt ngắn thật kiểm ở cả bốn khung. Không dựng dấu từ bộ
  đối chiếu hoặc chỉ nhìn ảnh cuối. Bộ lọc khối lượng mặc định None
  giữ nguyên, không tự bật hoặc giả dữ liệu khối lượng khung nhỏ.
- `sfp-modes-v1/verify-signals.py self-test|probe|export` so độc lập
  đỉnh/đáy, vùng, cờ và nhãn của mỗi cách. Ca dựng kiểm chờ/xác nhận
  cùng nến, tạo lại cùng đỉnh, mốc bằng nhau, hủy vùng và xác nhận
  ở nến hết tuổi. Không nới phép so, chặn bớt lịch sử hoặc sửa nguồn.
- Chỉ mở tiền sau khi mẫu/toàn dữ liệu khớp. Dừng/chốt thử lượt 97
  vẫn là phần thử thêm. Giữ mọi cặp tháng 5 có lời/qua vốn trước tháng
  6, đồng thời giữ cặp cao nhất tháng 5 để so bảng ngắn như các lượt
  trước. Không chọn lại bằng tháng 6 hoặc cộng các lượt vốn riêng.
  Giữ tháng 7, S1/MSNR và cổng tiền cũ, không gửi lệnh giao dịch.
- Mẫu v1 không qua đối chiếu, chưa mở tiền. Công cụ
  `runtime/check-sfp-method-return.mjs` chỉ kiểm hàm bool sao đúng
  từ nguồn với số dựng và so nến đã lưu: tách hàm khai báo/biểu thức,
  có/không biến trùng tên. Lưu mã đã chuyển để truy vết, không sửa
  phương pháp/thư viện hoặc dùng số dựng gọi là lợi nhuận.
- `runtime/check-sfp-method-context.mjs` kiểm khác biệt theo thứ tự
  khai báo/tên kiểu/dữ liệu khung nhỏ, rồi chạy thân nguồn nguyên vẹn
  không nối đầu ra và chỉ nối đọc. Chỉ chẩn đoán, chưa mở tiền; giữ
  cả giả thuyết bị bác bỏ, không sửa hàm nguồn để đạt bài kiểm.
- `sfp-modes-v1/verify-diagnostics.py` xác nhận từ hồ sơ đã lưu: chỉ
  khi tên đầu vào trùng tên kiểu, bộ dịch dùng nhầm kiểu chung thay
  vì đầu vào. Mẫu thân nguyên không nối đọc cũng có 0 nhãn, không
  phải lỗi riêng phần lấy hình. `Research_SFP_Scope_Check.pine` là
  ba ca ngôn ngữ để chạy riêng trên Pine gốc; chưa được chạy tại đây.
  Chưa có tiền SFP, không đổi nguồn/thư viện hoặc báo 0 dấu là vô dụng.

### Swing Breakouts Tests & Retests, Lượt 107

- Khóa `107-swings-test-retest-lock.json`/`.sha256` trước mẫu/tiền.
  Hai cách dùng cùng một nguồn: tam giác đặc chạm vùng còn giữ và
  tam giác rỗng sau đổi vai. Giữ mọi mặc định, không coi là hai chỉ
  báo độc lập hoặc tự thêm yêu cầu mở nằm hẳn trong vùng.
- `runtime/export-swings-modes.mjs probe|export` giữ nguyên thân,
  đọc hình từng nến và lưu chữ/kiểu/giá/giờ gốc. Đọc cả biên hộp
  được nhớ trước xử lý và biên sau cập nhật, cờ, giá, số nhãn/mốc mới
  nhất. Không lấy việc kéo hộp lùi làm giờ vào hoặc bỏ dấu cũ bị xóa.
- `swings-modes-v1/verify-signals.py self-test|probe|export` trong
  nghiên cứu 10/10 kiểm độc lập ATR200/fallback, đỉnh/đáy, hai nhánh
  trạng thái, hộp và dấu. Ca dựng giữ thứ tự sinh/đổi/hủy, khoảng cách
  nhãn nghiêm ngặt và điều kiện mở một phía. Không mở tiền khi chưa
  khớp mẫu/toàn dữ liệu; không đổi nguồn/thư viện, S1/MSNR/tháng 7.
- Mẫu v1 chỉ lệch biên hộp đã xóa; nguồn thư viện trả trống nhưng bài
  đối chiếu còn giữ tọa độ. Giữ bằng chứng lỗi v1, khóa bổ sung
  `107-swings-verification-supplement.json`; `verify-signals-v2.py`
  chỉ sửa cách đọc hộp đã xóa và thêm ca kiểm. Không nới sai số,
  bỏ trường/nến, đổi dấu hoặc sửa nguồn/thư viện để đạt bài kiểm.
- `swings-modes-v1/measure-batch.py`, `verify-money-batch.py` và
  `summarize-selected.py` dùng nguyên phần tính tiền lượt 97; khóa
  `107-swings-money-code-lock.json` trước tiền. Lưu mọi cặp tháng 5
  dương/qua vốn bên cạnh cặp cao nhất tháng 5 trước khi tính tháng 6.
  Kiểm lại danh sách này và tách mua/bán cho mọi cặp đã giữ. Cặp không
  đủ vốn được ghi rõ, không tự thêm bộ lọc hoặc đóng lệnh để sửa số.
- Đã kiểm 188.223 nến, 128 trường hợp/640 dòng tiền/13.944 bản ghi
  lệnh lặp và 104 phần mua/bán. Chỉ vàng vùng giữ H1/PDH_2R dương
  hai kỳ, nhưng ít lệnh/sụt lớn; vàng đổi vai 5 phút không qua vốn ở
  0,01. Đọc báo cáo 107; Telegram xác nhận bốn tin 10/11/12/13.
  Đây vẫn là phần dừng/chốt thử, chưa toàn nguồn TradingView/sàn thật.

### Retest & Break Setup, Lượt 108

- Khóa `108-retest-break-lock.json`/`.sha256` trước mẫu/tiền. Giữ
  mặc định 5 nến xác nhận mỗi phía, 2 lần quay lại và cửa sổ 20 nến.
  Chỉ nhãn Break mới là dấu đo; R1/R2 và hộp đặt lùi không phải giờ vào.
  Bảng tỷ lệ của nguồn chỉ xét giá sau 20 nến, không phải lãi dừng/chốt.
- `runtime/export-retest-break.mjs probe|export` ở nghiên cứu 07/10
  chạy nguyên nguồn hai lượt đọc 61/41 phép vẽ. So mọi trường chung,
  lưu nhãn gốc từng nến, trạng thái, nhãn quay lại, tọa độ đường và
  mọi kết quả đang chờ. Giới hạn 10 phần chờ được chứng minh từ
  bốn bước riêng mỗi hướng và hạn 20; vượt thì báo lỗi, không cắt dữ liệu.
- `retest-break-v1/verify-signals.py self-test|probe|export` trong
  nghiên cứu 10/10 kiểm độc lập toàn bộ các trường và nhãn. Giữ mốc
  thời gian gốc từ đỉnh/đáy, cực trị có nến quay lại thứ hai, nhánh phá
  quá hạn khác nhánh chỉ hết thời gian, và thứ tự đánh giá phần chờ.
  Không mở tiền khi chưa khớp đủ mẫu/toàn dữ liệu hoặc sửa mã tác giả.
- Dừng/chốt thử vẫn theo quyền lượt 97; chọn bằng tháng 5 trước tiền
  tháng 6. Nguồn công bố 19/06/2026 nên dữ liệu trước đó là đo lại quá
  khứ, không gọi là kiểm tương lai. Giữ tháng 7, S1/MSNR/cổng tiền cũ.
- Bộ `measure-batch.py`, `verify-money-batch.py`, `summarize-selected.py`
  trong `retest-break-v1/` sao phần bọc lượt 107, chỉ đổi đường nguồn/
  khóa và tên bài kiểm tín hiệu v1. Khóa mã tiền 108 trước tiền;
  không dùng bảng tỷ lệ sau 20 nến hoặc hạn của hình vẽ làm lệnh thoát.
- Đã khớp 188.223 nến, 64 trường hợp/320 dòng tiền/3.496 bản ghi
  lệnh lặp và 56 phần mua/bán. Vàng H1/GOLD_TP1 và ba cặp BTC
  15 phút dương hai kỳ; không cộng ba cặp cùng nguồn. Đọc báo cáo 108.
  Telegram xác nhận hai tin 14/15; 13 ca chuẩn bị/20 ca gửi giả đạt.
  Tin BTC giữ bảng cặp chính và ghi riêng GOLD_TP3 đã giữ tháng 5,
  không thay lựa chọn trước. Chưa nguồn trực tiếp/sàn thật; giữ các khóa.

### 3-Step Institutional Trap, Lượt 109

- Khóa `109-institutional-trap-lock.json`/`.sha256` trước mẫu/tiền.
  Giữ mặc định 20 nến cũ, hạn quay lại 3 và hạn phá mốc 10. Chỉ
  Trap Buy/Trap Sell cuối là dấu đo, không lấy các bước 1/2 làm lệnh.
- `runtime/export-institutional-trap.mjs probe|export` ở nghiên cứu
  07/10 chạy nguyên nguồn, nối 20 phép vẽ chỉ đọc và lưu đủ mười
  phép vẽ gốc. Dấu gốc phải trùng cờ nguồn; lưu giờ/giá trị/kiểu/vị
  trí thật của dấu cuối. Mẫu cắt ngắn thật ở đủ bốn khung.
- `institutional-trap-v1/verify-signals.py self-test|probe|export`
  trong nghiên cứu 10/10 so độc lập mọi trạng thái, bộ đếm, mức và
  hình gốc. 14 nhóm ca kiểm thứ tự các if cùng nến, biên thời hạn,
  điều kiện chạm/cắt, mốc từ nến quay lại và mức cũ không tự xóa.
  Không sửa lệnh cắt giá đang nằm trong if hoặc lấy mốc từ nến
  xuyên sâu nhất theo lời mô tả rồi gọi là đúng thân mã.
- Chỉ tính tiền sau khi mẫu/toàn dữ liệu khớp; dừng/chốt thử theo
  quyền lượt 97. Nguồn ra 08/06/2026, kỳ cũ không phải kiểm tương lai.
  Giữ tháng 7, S1/MSNR/cổng tiền cũ, không khởi động giao dịch.
- Mẫu v1 lệch đầu dữ liệu do bài đối chiếu tính cửa sổ chưa đủ 20
  nến, khác quy tắc 19 nến đầu chưa có kết quả trong tài liệu TradingView.
  Giữ v1/lỗi; khóa bổ sung `109-institutional-trap-verification-supplement.json`.
  `verify-signals-v2.py` chỉ sửa thời điểm bắt đầu tính của bài kiểm,
  vẫn so mọi nến đầu, không sửa nguồn/thư viện hoặc nới sai số.
- Bộ `measure-batch.py`, `verify-money-batch.py`, `summarize-selected.py`
  trong `institutional-trap-v1/` giữ phần tiền lượt 97 và phần bọc lượt
  108, chỉ trỏ nguồn/khóa 109 và kiểm v2. Khóa mã trước tiền; giữ
  mọi cặp tháng 5 dương/qua vốn trước tháng 6 và tách mua/bán từng cặp.
  Hạn 3/10 nến của chỉ báo không tự biến thành luật đóng một lệnh.
- Đã khớp 188.223 nến ở v2, 64 trường hợp/320 dòng tiền/23.828 bản
  ghi lệnh lặp và 40 phần mua/bán. Giữ vàng 5 phút/PDH_2R và H1/
  GOLD_TP1 dương hai kỳ; cặp 5 phút chỉ 0,01 qua vốn hai kỳ.
  Đọc báo cáo 109, không lấy số cuối kỳ để gọi lot thiếu vốn là đủ.
  Telegram xác nhận tin 16/17; 14 ca tin/20 ca gửi giả đạt, không gửi trùng.

### Tổng Hợp Đủ Cặp Đã Kiểm, Lượt 110

- `candidate-overview-v2/summarize.py` trong nghiên cứu 10/10 đọc
  hồ sơ khóa của mười lượt 97-109 đã có kiểm tiền. Khóa đầu vào/mã
  ở `110-verified-comparison-lock.json` và `110-verified-comparison-code-lock.json`.
  Giữ đủ cặp lỗ/thiếu vốn, không chạy tiền mới hoặc cộng lãi các lượt.
- Tách cặp chính đã ghi trước tháng 6, cặp khác có danh sách giữ
  thật trước tiền tháng 6, và cặp chỉ được dựng lại tiêu chí tháng 5
  khi tổng hợp. Không gọi loại cuối là đã chọn từ trước hoặc thay
  cặp chính bằng người thắng tháng 6. Bản v1 trước lượt 105 giữ nguyên.
- `candidate-overview-v2/verify.py` kiểm riêng đủ mọi cặp/lot/hồ sơ,
  tỷ lệ lệnh có lời, tiền còn mở, thiếu vốn/mẫu ít và thứ hạng số đã
  biết. Chưa kiểm kỳ mới, nguồn trực tiếp hoặc tài khoản ghép/sàn thật.
- Bài kiểm đầu v2 lệch thứ tự danh sách họ chỉ báo, không lệch nội
  dung 104 lựa chọn. Giữ bản lỗi/khóa mã, khóa bổ sung kiểm v3;
  `verify-v3.py` so theo danh tính đầy đủ và chặn trùng, vẫn kiểm
  mọi trường/số/nguồn/thứ hạng, không sửa kết quả để đạt kiểm.
- Kiểm v3 phát hiện phần tổng hợp bỏ sót BTC ở hai bảng con do
  đọc hết danh sách một lượt khi xử lý vàng. Giữ các bản lỗi; khóa
  sửa phần tổng hợp, `summarize-v3.py` giữ danh sách dùng cho cả
  hai mã, có ca danh sách/dữ liệu đọc một lần/rỗng. `verify-v4.py`
  yêu cầu mọi dòng/lựa chọn/đầu vào y hệt bản cũ, rồi so lại thứ hạng.
  Không sửa tiền gốc hoặc nới điều kiện để đạt kiểm.
- Bản hiện hành `overview-through-study109-v3.json` được kiểm bằng
  `verify-v4.py`: đủ 1.920 tổ hợp, 520 cặp chính/lot, 768 trường hợp
  giá/3.840 dòng tiền. Có 34 cặp 0,01 dương/qua vốn hai kỳ, 15 cặp
  chính. Bảng đủ 34 được so lại từng số; đọc báo cáo 110 và tổng quan.
  Bản v1 và các bản lỗi v2/v3 giữ nguyên; không gửi lại Telegram cũ.

### NR4/NR7 Vùng Ngày Và Dấu Phá, Lượt 111

- Khóa `111-nr4-nr7-lock.json`/`.sha256` trước dữ liệu/tiền. Giữ
  mặc định D/NR4+NR7, chỉ dấu phá cuối; không chọn khung ngày khác.
- `nr4-nr7-v1/prepare-daily.py` trong nghiên cứu 10/10 tạo nến ngày
  UTC từ đúng nến 1 phút lượt 97, kiểm riêng mọi giá/khối lượng với
  báo giá nguồn gốc. Không lấy nến ngày/BTC native cũ hoặc chèn ngày
  không có giá; không mở kho tháng 7, đổi nguồn hay phần tính tiền.
- `runtime/export-nr4-nr7.mjs probe|export` chạy nguyên nguồn và
  nối 48 phép vẽ chỉ đọc, gồm giờ của nến ngày nguồn. Mỗi bản cắt
  xây lại ngày đang chạy chỉ tới đúng giờ cắt; so dòng/nhãn/hộp với
  bản đầy đủ. Không dùng ngày tương lai dù nguồn xin nến trước.
- `nr4-nr7-v1/verify-signals.py self-test|probe|export` so riêng
  mọi mức/cờ/bộ đếm/đường/hộp/nhãn và nến ngày đã đóng. Giữ NR7
  ưu tiên khi bằng nhau, vùng cũ qua ngày không có NR, cắt do đổi
  biên vùng, quay lại bằng giá đóng qua giữa vùng và thứ tự hộp cũ/mới.
  Chưa mở tiền khi mẫu/toàn dữ liệu chưa khớp hoặc sửa nguồn để đạt kiểm.
- Mẫu v1 khớp nhưng 3.500 nến M1 chỉ có 3/4 ngày và chưa có NR,
  nên giữ riêng, chưa dùng làm đủ kiểm M1. Khóa phủ mẫu v2; công cụ
  `export-nr4-nr7-v2.mjs` và `verify-signals-v2.py` chỉ tăng mẫu M1
  lên 30.000/cắt 20.000, cả hai phải có dấu phá gốc. Không đổi khung
  ngày, tham số, luật, sai số hoặc bỏ nến; đầu ra ở `signals-*-v2`.
- Bộ tiền trong `nr4-nr7-v1/` sao phần bọc lượt 109, chỉ trỏ khóa
  111 và thư mục kiểm v2; khóa mã trước tiền. Giữ nguyên cách khớp/
  dừng-chốt thử/vốn/ngày và mọi cặp tháng 5 dương đã giữ trước tháng 6.
  Đổi ngày hoặc vùng hết vẽ không phải lý do tự đóng một lệnh.
- Đã khớp 188.223 nến, 64 trường hợp/320 dòng tiền/976 bản ghi lệnh
  lặp và 40 phần mua/bán. Có vàng M1/GOLD_TP1 và BTC M5/PDH_2R
  dương hai kỳ; giữ cả các cặp H1, không cộng cặp/vốn riêng. Đọc
  báo cáo 111. Telegram xác nhận tin 18/19; 15 ca tin/20 ca gửi giả đạt.
  Đây vẫn là dừng/chốt thử và ngày UTC nguồn, chưa nguồn trực tiếp/sàn thật.

### HTF Sweep Signals, Lượt 112

- Khóa `112-htf-sweep-lock.json`/`.sha256` trước mẫu/tiền. Giữ
  khung nguồn 240, bộ lọc xu hướng tắt và toàn bộ mã tác giả.
- `htf-sweep-v1/prepare-h4.py` trong nghiên cứu 10/10 tạo nến 4 giờ
  UTC từ đúng nến 1 phút lượt 97, so mọi giá/khối lượng với báo giá.
  Không trộn nến BTC cũ, chèn kỳ trống hoặc mở kho tháng 7.
- `runtime/export-htf-sweep.mjs probe|export` ở nghiên cứu 07/10
  nối 31 phép đọc, giữ hai dấu gốc và hộp/đường/nhãn nguồn. Dấu
  chỉ dùng hai nến 4 giờ đã đóng, biết ở đầu nến khung nhỏ đầu tiên;
  dừng/chốt thử dùng độ dao động nến trước đã đóng, không nến hiện tại.
- `htf-sweep-v1/verify-signals.py self-test|probe|export` so riêng
  mọi trường/hình, khung nguồn cắt thật và thử đổi giá nến hiện tại
  ở cả tám tập. Chưa được tính tiền khi nguồn/mẫu chưa khớp.
  Nguồn công bố 03/07/2026, tháng 5/6 chỉ là đo lại quá khứ.
- Mẫu v1 dừng do phần đọc yêu cầu dấu trống ban đầu phải bằng 0,
  trong khi cả dấu gốc và phép đọc thẳng đều chưa có giá trị. Giữ
  bản lỗi/ca chẩn đoán; khóa bổ sung, bản xuất/kiểm `*-v2` lưu cả
  hai giá trị dấu gốc cạnh 31 trường, so trống ban đầu đúng vị trí.
  Không bỏ nến, nới sai số hoặc sửa mã tác giả/thư viện để đạt kiểm.
- Kiểm v2 chỉ lệch giá trị dấu trống ở kỳ 4 giờ thứ hai; mọi giá/dấu
  có hướng/giờ/hình khớp. Ca đọc thẳng mở rộng chứng minh hai kỳ
  chưa đủ hai nến nguồn cũ. Giữ v2/lỗi, khóa kiểm v3 so từng giá trị
  trống đúng kỳ và cả màu/kiểu hình gốc; không bỏ đoạn đầu.
- Ba phần bọc tiền `*-v2.py` chỉ chuyển cổng kiểm nguồn sang v3 và
  tên khóa, đã khóa trước tiền. Giữ phần tiền lượt 97 và mọi cặp
  tháng 5 dương trước tháng 6; chưa gọi bản thử là tài khoản nguyên bản.
- Bản hiện hành: `export-htf-sweep-v2.mjs`, `verify-signals-v3.py`,
  `measure-batch-v2.py`, `verify-money-batch-v2.py`, `summarize-selected-v2.py`.
  Mẫu/toàn nguồn khớp 188.223 nến; 64 trường hợp/320 dòng tiền/
  2.032 bản ghi lệnh lặp/56 phần mua-bán được kiểm độc lập.
  Vàng H1 hai cặp dương hai kỳ, BTC mọi cặp tháng 6 âm; đọc báo cáo
  112, giữ mọi số âm/thiếu vốn. Telegram xác nhận tin 20/21;
  16 ca tin/20 ca gửi giả đạt. Chưa nguồn trực tiếp/sàn thật.
- `htf-sweep-v1/verify-cross-frame-clock.py` so cùng dấu nguồn và
  báo giá đầu tiên ở bốn khung, không chỉ so giờ ghi làm tròn trên nến.
  Ba dấu vàng lệch giờ ghi khi đầu kỳ thiếu giá; tất cả 72 dấu vàng/
  99 dấu BTC khớp hướng/nguồn/báo giá vào. Không sửa nguồn/tiền.

### Market Structure & Fibonacci Zones + RR, Lượt 113

- Khóa `113-structure-fib-authored-lock.json`/`.sha256` trước mẫu/tiền.
  Giữ Mid/10 nến mỗi phía, Show Only Valid tắt, tỷ lệ gốc 2,0.
  Mốc dừng/chốt gốc, không lấy ATR của bản khác để thay.
- `runtime/export-structure-fib.mjs probe|export` ở nghiên cứu 07/10
  giữ nguyên nguồn, nối 45 phép đọc và giữ hai dấu đỉnh/đáy gốc.
  Chỉ cặp hộp dừng/chốt mới của nguồn là điểm đo cuối nến; nhãn BOS
  đặt lùi không phải giờ vào. Ghi cả cặp hộp dù nguồn ngừng vẽ ngay.
- `structure-fib-v1/verify-signals.py self-test|probe|export` ở nghiên
  cứu 10/10 kiểm riêng đỉnh/đáy, thứ tự hai BOS, vùng mua có biên
  đặt ngược, bước chạm rồi xác nhận sau và mốc giá/đồ họa gốc.
  Không sửa nguồn/biên vùng hoặc bật bộ lọc để đạt kiểm.
- Bài 72 vẫn đúng về giới hạn vòng đời gốc; chưa mở cổng tiền nguyên
  bản. Chỉ được mô phỏng khớp mức gốc theo bộ đã khai báo lượt 104
  khi mẫu/toàn nguồn đã khớp. Không dùng râu nến tạo điểm vào hoặc
  cờ reset khi mẫu mới làm giá đóng tài khoản. Không mở kho tháng 7.
- `structure-fib-v1/measure.py`, `verify-money.py`, `summarize-selected.py`
  giữ bộ mức gốc lượt 104 và phần tiền lượt 97; chỉ đổi đường dẫn/
  danh tính/khóa mã trước tiền. Có 5 ca giá gốc và 12 ca tiền.
  Một mức chốt mặc định, không chọn theo tiền tháng 5/6. Mốc nguồn
  giữ nguyên sau khi khớp, kể cả khoảng chốt thực khác tỷ lệ vẽ 2,0.
- `structure-fib-v1/audit-source-lifecycle.py` kiểm riêng các hộp đã
  ngừng vẽ ngay lúc tạo: 73 lượt thử/40 từ chối ở hai kỳ. Không lọc
  các điểm này hay biến cờ ngừng vẽ thành giá thoát tài khoản; bài 72
  và cổng tiền nguyên bản vẫn giữ nguyên.
- Đã khớp mẫu/toàn nguồn 188.223 nến, 13 nhóm ca; 16 trường hợp/
  80 dòng tiền/1.015 lượt thử/40 từ chối/32 phần mua-bán được kiểm.
  Vàng 15 phút/H1 và BTC 15 phút dương hai kỳ nhưng mẫu ít; BTC M1
  chỉ dương tháng 6. Đọc báo cáo 113, đây không phải tiền tài khoản
  nguyên bản. Telegram xác nhận 22/23; 17 ca tin/20 ca gửi giả đạt.

### Rà Soát Phạm Vi Kết Quả Nguyên Bản, Lượt 114

- `local/native-result-audit-114/audit.py` đọc các hồ sơ khóa lượt110
  và bổ sung111-113, kiểm mã băm từng trường hợp tiền, đếm nguồn/
  cách lấy dấu và giữ loại mô hình. Không tính thêm giao dịch/tiền.
- `result.json` xác nhận 13 hồ sơ, 15 tệp nguồn/16 cách lấy dấu,
  912 trường hợp/4.560 dòng tiền, chưa đủ kết quả tài khoản nguyên
  bản theo yêu cầu. Không dùng báo cáo thử cao nhất để tự gỡ cổng.
- Báo cáo114/ảnh thật ghi editor không có lệnh compile riêng, biểu
  đồ cũ/giới hạn Basic, PineTS vẫn0.11.0 và các ca MT5 cũ đã bác
  cách đo. Không chạy lặp, sửa thư viện/mã, đổi dữ liệu hoặc gửi tin
  nghiên cứu lợi nhuận mới từ bước chỉ rà soát này.

### Lọc Nguồn Và Mục Tiêu Mới, Lượt 115/116

- Phạm vi hiện hành: `docs/research/INDICATOR_RESEARCH_GOAL.md`. Lọc luật
  đáng kiểm trước, không chạy cả 800 hoặc chặn mọi nguồn vì một nguồn lỗi.
- `runtime/export-channel-continuation.mjs probe|export` trong runtime07
  giữ toàn bộ nguồn/mặc định và 53 phép đọc, hai mức chốt/cảnh báo phá giả.
  Kết quả riêng `local/luxalgo-research-20261010/channel-continuation-v1/`;
  khóa115 và biên nhận97 bắt buộc, từ chối ghi đè. Node/PineTS0.11.0 cũ.
- `channel-continuation-v1/verify-signals-v6.py self-test|probe|export`
  khớp mẫu/toàn tám tập, đủ188.223 nến/53 trường/hình. Giữ v1-v5/lỗi,
  chứng cứ trực tiếp phép gán/khởi tạo/mảng và ngưỡng làm tròn; không
  nới1e-9 hoặc sửa nguồn/thư viện. Chưa toàn mã trên TradingView.
- `channel-continuation-v1/measure.py --self-test`/không tham số giữ
  chốt gốc và thoát phá giả, bốn bản dừng thêm tách riêng; từ chối ghi đè.
  `verify-money-v4.py self-test|check` dò giá/tính tiền riêng, đủ96 trường
  hợp/480 dòng tiền/441 bản ghi lệnh lặp/ba từ chối. Khóa mã trước tiền
  giữ v3 lỗi thiếu MONEY, khóa bổ sung v4 không sửa số đo. Đọc báo cáo115.
- Đã gửi/sửa Telegram24/25 để thêm đánh giá từng khung; 21 ca tin/20 ca
  gửi giả đạt. Lịch dự phòngPAUSED, không bật lại. Không cộng dấu/vốn riêng.
- `runtime/export-entry-next-116.mjs` và khóa116 giữ SMA5/35 làm đối chứng.
  Mới chạy/cắt ngắn tám tập; chưa đối chiếu độc lập đầy đủ hoặc đo tiền.
  Không coi là thuật toán tốt nhất hoặc gửi báo cáo lãi khi chưa kiểm.

### Bull/bear Flag, Lượt117

- `runtime/export-bull-bear-flag-v4.mjs probe|export` giữ toàn bộ nguồn,
  đọc trực tiếp sáu dấu gốc/time/options, 22 thuộc tính thô bổ sung và
  mọi cập nhật/xóa hình/link. Khóa observer-v4 trước mẫu, không ghi đè.
- `bull-bear-flag-v1/verify-signals-v8.py self-test|probe|export` kiểm
  71 cột, dấu gốc và hình sống từng nến; mẫu23.447 nến/tám tập đã khớp,
  11 nhóm ca thật đạt. Full export chỉ mở sau mẫu đạt/đúng mã băm.
- Giữ v1-v7/lỗi/chứng cứ đọc trực tiếp phép gán, phép so sánh và hình;
  không nới1e-9, đổi nguồn/thư viện hoặc gọi là kiểm TradingView/sàn.
  Bộ chạy và tài liệu TradingView có khác cách so số, nêu rõ báo cáo117.
- Khóa cách khớp `117-bull-bear-flag-execution-scope-lock.json` giữ
  chốt/thoát hỏng gốc; không hardstop ATR/râu hoặc mọi dấu hỏng làm
  lệnh thoát cũ. Nguồn v8 đã khớp toàn188.223 nến, không chỉ mẫu.
- `measure-v3.py --self-test`/không tham số và `verify-money-v3.py
  --self-test`/không tham số trong117 đã khóa trước tiền,12 nhóm ca
  mỗi bên; giữ các nháp lỗi. Đủ16 trường hợp/80 dòng tiền/1.154 bản
  ghi lệnh/0 từ chối. Đọc báo cáo117; Telegram26/27 nhận,23 ca chuẩn
  bị/20 ca gửi giả đạt. Giữ số âm/lệnh mở/thiếu vốn, chưa tài khoản
  nguyên bản hoặc sàn thật; lịchPAUSED, tháng7/S1/MSNR không đổi.
- Rà ứng viên tiếp theo ở báo cáo118: Gimmee có mốc vào chờ/dừng biết
  trước; Oops/80-20 còn chỗ dùng râu toàn nến, không khớp lùi để đo tiền.

### Classic Bar Setups, Lượt118

- `runtime/export-classic-bar-setups-probe.mjs` ở runtime07 giữ nguồn/
  mặc định/sáu lời gọi, đọc44 cột và5 dấu/đường gốc với giờ/kiểu/màu
  từng nến; lưu mọi cập nhật/xóa hình, mã riêng mỗi lượt, cắt thật.
  Khóa118-probe/observer trước chạy, không ghi đè dữ liệu bằng chứng.
- Mẫu tám tập23.447 nến và các đoạn cắt đã khớp khi chạy nguồn. Chưa
  đối chiếu độc lập đủ nguồn/hình hoặc mở tiền. Bài kiểm v1/v2 là
  nháp có lỗi đọc đường dẫn/trạng thái/làm tròn/thiếu dấu, không dùng
  chúng làm cổng đạt. Đọc báo cáo118 về phần còn thiếu.
- Bổ sung: `classic-bar-setups-v1/inspect-runtime.mjs` lưu cách tính
  thật/giữ thô-gán số/hình; `verify-signals-v3.py self-test|probe|export`
  khớp cả mẫu/toàn188.223 nến/44 cột/năm dấu-đường/mọi thay đổi hình,
  14 nhóm ca. `runtime/export-classic-bar-setups-v2.mjs export` chỉ mở
  sau v3-probe đạt, nguồn/defaults/thư viện không đổi, không ghi đè.
- `measure-gimmee.py --self-test`/không tham số và `verify-money-gimmee.py
  --self-test`/không tham số giữ lệnh chờ/dừng gốc, chốt thử1/2/3 ATR,
  ghi lệnh không đặt được/hết hạn/chờ cuối kỳ. Khóa trước tiền,11/8
  nhóm ca, kiểm riêng lỗ ngay báo giá khớp/vốn tạm/biên kỳ không bao gồm.
- Đủ48 trường hợp/240 dòng tiền/4.053 bản ghi lệnh lặp và4.059 mẫu
  không khớp/từ chối. Đọc `118-gimmee-results.md`: vàng5 phút dương
  hai kỳ, khung1 phút cả hai mã âm. Telegram28/29 nhận,25 ca tin/20 ca
  gửi giả đạt; chưa tài khoản tác giả đầy đủ/sàn thật. LịchPAUSED,
  helper97/S1/MSNR/kho tháng7 không đổi, Oops/80-20 chưa mở tiền.

### Rà Ba Ứng Viên Để Kiểm Tiếp, Lượt119

- `focused-candidates-v1/audit.py` trong nghiên cứu10/10 dùng bộ kiểm
  báo cáo đã có để so lại ba bản103/115/118, nguồn/lựa chọn/mã băm/
  sáu hồ sơ tiền. Chỉ đọc số đã kiểm, không chạy giao dịch/định giá mới,
  không gửi Telegram. Đầu ra riêng không ghi đè, không xếp bảng cao nhất.
- Đọc `119-focused-candidates.md`: Ba nến vàng15 phút có dừng/chốt
  thử, Gimmee vàng5 phút dừng gốc/chốt thử, Channel BTC1 phút có
  cảnh báo thoát nhưng không dừng giá cố định. Chưa sàn/giá mới;
  đang hỏi kỳ tiếp theo, không tự mở tháng7 hoặc gỡ cổng native cũ.

### Rà Nguồn 80% Rule, Lượt120

- `eighty-percent-v1/probe-source.mjs` trong nghiên cứu10/10 chạy
  nguyên nguồn trên72 nến dựng để kiểm khả năng chạy, giữ đầu ra
  riêng và lỗi rõ. Không dùng ca dựng làm tiền/độ chính xác chiến lược.
- Nguồn vừa lấy từ thư viện được lưu riêng, cùng mã băm bản gốc;
  không vá mã hoặc đổi mặc định Volume/25hàng/70%/60phút. Chưa
  có cổng đầy đủ/tiền/Telegram. Đọc `120-eighty-percent-screening.md`
  về trọng số/múi giờ/đồng hồ/kiểu dữ liệu và quyền thoát của từng ngày.
- Bổ sung: `runtime/export-eighty-percent-probe.mjs` và
  `eighty-percent-v1/verify-source.py self-test|probe` khớp mẫu45.247
  nến/tám tập/41 cột/từng hàng trọng số/dấu/hình; giữ các đoạn cắt
  thật, kiểm riêng bảng/cờ nến cuối lượt. Không chạy đè đầu ra.
- `runtime/export-eighty-percent-full.mjs` chỉ mở sau cổng mẫu;
  `eighty-percent-v1/verify-source-full.py self-test|full` khớp toàn
  188.223 nến/tám tập, chín nhóm ca. Khóa mã mỗi bước trước chạy.
  Chưa tiền/TradingView/sàn; trọng số là số cập nhật báo giá, không
  khối lượng giao dịch sàn. Không gửi Telegram từ kiểm nguồn đơn thuần.
- `eighty-percent-v1/measure-money.py --self-test`/không tham số và
  `verify-money.py --self-test`/không tham số dùng khóa120-execution/
  money-code trước tiền; giữ đích gốc, cảnh báo đúng chủ của ngày,
  không chốt POC/thêm dừng theo râu/đóng lệnh cũ khi đổi ngày.13/12
  nhóm ca đã đạt trước tiền. Tính tiền dùng hàm chung118 không đổi,
  bài kiểm dựng lại chủ cảnh báo/giá độc lập. Chỉ quan sát nến đóng,
  chưa khẳng định cách chạy giữa nến/tài khoản nguyên bản hoặc sàn.
- Đã khớp16 trường hợp/80 dòng tiền/48 lệnh/0 từ chối. Đọc
  `120-eighty-percent-results.md`: vàng ba khung nhỏ dương hai kỳ
  nhưng chỉ3–4 lệnh tháng6; BTC mọi khung âm.29 ca tin/20 ca gửi
  giả đạt, Telegram30/31 nhận, giữ số âm/mẫu ít/nến đóng/chưa sàn.
  LịchPAUSED, kho tháng7/S1/MSNR/helper97/118 và nguồn không đổi.
