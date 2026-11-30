# BotTradeEA

Bot MQL5 cho MT5. Công việc hiện tại là kiểm và chạy thử bot ghép chỉ báo
trên hai tài khoản demo riêng: vàng và BTC, mỗi lệnh 0,01 lot.

## Bản Đang Kiểm

`PortfolioMultiDemo` có 26 cấu hình: 18 cho vàng, 8 cho BTC, từ 13 nhóm
chỉ báo đã nghiên cứu. Mỗi cách giữ luật tín hiệu riêng. Phần dừng/chốt
bổ sung cho chỉ báo thiếu mốc được ghi rõ trong kết quả kiểm.

- Luật và phạm vi: [mục tiêu nghiên cứu](docs/research/INDICATOR_RESEARCH_GOAL.md).
- Bản ghép và kết quả kiểm: [báo cáo 126](docs/research/126-full-bot-demo-review.md).
- Rà lỗi và bản sửa 1.01: [báo cáo 128](docs/research/128-portfolio-code-review.md).
- Khôi phục demo: [báo cáo 127](docs/research/127-demo-recovery-progress.md).
- Trạng thái bàn giao: [CODEX_HANDOFF](docs/CODEX_HANDOFF.md).
- Lệnh biên dịch, kiểm và vận hành: [TOOLS](scripts/TOOLS.md).
- Quy tắc sửa mã: [AGENTS](AGENTS.md).

BTC đã chạy demo. Vàng còn cần kiểm khớp lệnh khi thị trường mở.
Đọc trạng thái mới trước khi vận hành; bản sửa đang kiểm chưa tự thay
bản đang chạy. Kết quả quá khứ không chứng minh tỷ lệ thắng trên giá mới.

## Mã Nguồn

| Phần | Vị trí |
|---|---|
| Bot ghép | `mql5/Experts/BotVang/PortfolioMultiDemo.mq5` |
| Xử lý lệnh, lưu và khôi phục | `mql5/Include/BotVang/AuthorPortfolio/` |
| Công thức chỉ báo | `mql5/Include/BotVang/AuthorCandidates/`, `AuthorObserver/` |
| Bài kiểm MQL5 | `mql5/Scripts/BotVang/AuthorPortfolio*.mq5` |
| Công cụ chạy và đối chiếu | `scripts/` |
| Kết quả, dữ liệu và chương trình MT5 riêng | `local/`, không đưa vào Git |

S1/Wave3 H50 và MSNR là các nhánh riêng đã khóa. Luật S1 ở
[WAVE3_MASTER_SPEC](docs/WAVE3_MASTER_SPEC.md). Mã R411/SCP cũ cùng các
hồ sơ nghiên cứu còn được giữ để tái lập và đối chiếu, không phải luật
của bot ghép hiện tại.

## Kiểm Và Vận Hành

Đọc `scripts/TOOLS.md` trước khi chạy. Biên dịch vào thư mục kiểm riêng;
không chép đè chương trình đang quản lý vị thế. Chỉ dùng nến đã đóng,
đối chiếu giá khớp thực tế và kiểm việc khởi động lại trước khi thay bản.
Giữ bí mật và cấu hình đăng nhập ngoài mã nguồn.
