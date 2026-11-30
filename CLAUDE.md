# BotTradeEA — hướng chính Wave3

Khi tiếp quản dự án, đọc theo thứ tự:
1. `AGENTS.md`
2. `docs/WAVE3_MASTER_SPEC.md`
3. `docs/CODEX_HANDOFF.md`
4. `docs/RESEARCH_LESSONS.md`
5. `docs/research/wave3-v1-causal-study.md`
6. `docs/research/wave3-v2-wave2-entry-study.md`
7. `docs/research/42-wave3-candidate-freeze-validation.md`

Với công việc ba chiến lược, đọc thêm `docs/BOTVANG_3_STRATEGY_MASTER_SPEC.md`
và M0 mục 11. Chủ dự án đã chốt H50 là baseline demo S1, dừng tối ưu S1,
cho làm mốc M1 rồi tiếp tục hệ ba chiến lược. M1 đã kiểm; M2 đã khớp phần
tính S1, đọc `docs/BOTVANG_3_STRATEGY_M2_S1_SHADOW_REPORT.md` để biết các
ca còn thiếu. S2/S3 chỉ quan sát; đã có khóa giả định nghiên cứu 60/61
và SPEC v1 riêng, chưa có lợi nhuận được kiểm hoặc mẫu chạy mới.
Không đổi tín hiệu/điểm vào/dừng lỗ S1 để triển khai các mốc này.

R411 / Rare SnR không còn là hướng chính. Audit causal cho thấy lõi M15 cũ không có lợi thế đã chứng minh. Không quay lại tối ưu R411, không dùng DCA/swing để cứu lõi R411 âm, trừ khi người dùng yêu cầu rõ.

Wave3 hiện chạy demo theo yêu cầu chủ dự án: `WAVE3-SETUP1-DEMO-4-H50` / EA 1.03,
XAUUSDm/M5, rủi ro 0,25%, chốt 50% tại +2R và giữ 50%. Tổng lot làm tròn
xuống số chẵn bước lot, tối thiểu 0,02; không nâng lot. Đọc báo cáo 57 và CODEX_HANDOFF trước vận hành;
mở lại bằng `scripts/start-wave3-demo.ps1`, không dùng công cụ quan sát cũ
để khởi động. Lõi tín hiệu giữ M5 pivot n=3, Family B, E3/M4/P0, một nhóm vị thế,
24 giờ thực, DCA OFF. Chưa có đủ mẫu mới để chứng minh lợi nhuận.

Quy tắc tuyệt đối:
- chỉ dùng dữ liệu đã biết tại thời điểm quyết định;
- không repaint/lookahead;
- không đổi threshold sau từng lệnh thua;
- thiếu tick/intrabar order thì ghi thiếu/mơ hồ;
- không tự bật demo/live;
- báo riêng BUY và SELL;
- mọi kết luận lợi thế phải dựa trên test tái lập và forward sample đủ lớn.

Giữ MQL5. Trước khi sửa code phải đọc `AGENTS.md` và kiểm `git status`.
