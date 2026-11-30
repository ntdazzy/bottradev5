# BotVang 3 chiến lược — Báo cáo mốc M0 (đọc mã + bảng thiếu hụt)

> Cập nhật sau M0, 05/10/2026: chủ dự án chốt S1 **H50 / DEMO-4-H50,
> EA 1.03**, dừng tối ưu S1 và cho tiếp tục mốc M1 theo mục 11.
> Mọi tên DEMO-3/H70, mức lot và số kiểm bên dưới là ảnh chụp thời điểm M0,
> không được dùng ghi đè bản S1 hiện hành. Mốc M1 dùng mã băm vòng 57.
> S2/S3 chỉ quan sát. Câu hỏi về video/luật S2/S3 được giữ tới mốc cần luật đó;
> không tự coi chúng là đã chốt. Không commit/push.

Ngày: 04/10/2026. Trạng thái: **CHỈ ĐỌC — chưa sửa mã, chưa biên dịch, chưa đụng bot đang chạy.**
Nguồn thiết kế: `docs/BOTVANG_3_STRATEGY_MASTER_SPEC.md`, **trừ §2.1–2.2 (đã cũ) và §8 (trái với yêu cầu mới về cách 3)** — xem Q1.
Luật cách 1: `docs/WAVE3_MASTER_SPEC.md`.

> Quy ước trong báo cáo: **mốc M1…M8** là các bước công việc. Khi nói khung thời gian luôn viết "nến M1", "khung M5".
> "Bộ lọc M4" là bộ lọc RSI/EMA/Bollinger của S1. Mã nguy cơ viết **N1…N17**. Chữ **R** chỉ dùng cho đơn vị lời/lỗ.

## 0. Tóm tắt

1. **Cách 1 (S1)** có đủ mã và đang bật trên demo (bản DEMO-3).
   - Phần tìm tín hiệu đã bị khóa bằng "dấu vân tay" file (mã băm), sửa là biết ngay.
   - Kết quả tính ra giống hệt bản Python. "Giống hệt" chỉ có nghĩa là bot làm đúng luật đã viết.
   - **S1 chưa được chứng minh có lời.** Đây vẫn là ứng viên, chưa có lệnh demo mới nào.
2. Hệ thống 3 chiến lược **chưa có gì trong mã**: chưa có mã chiến lược, bộ định tuyến, bộ phân xử, S2, S3.
3. **S2 khác S1 ở đâu:**
   - S1 giữ nguyên luật cũ.
   - S2 thêm: đếm sóng 1-2-3, nhận biết thị trường đang có xu hướng hay đi ngang, xét cản và khoảng trống tới cản, chấm chất lượng điểm vào, xem nhiều khung, quản lý lệnh linh hoạt.
4. Lớp gửi lệnh/đối chiếu/khôi phục của S1 là tài sản tốt, nhưng chưa dùng chung ngay được:
   - luật riêng của S1 nằm lẫn bên trong;
   - nó chặn mọi lệnh vàng không phải của nó.
5. Đề xuất cách làm:
   - **Không sửa các file đang khóa.**
   - Hệ thống mới viết ở file mới, trong **thư mục làm việc riêng**, chạy bằng **EA giả lập riêng không có mã gửi lệnh**.
   - DEMO-3 vẫn giao dịch S1 như cũ.
   - Chỉ ghép thành 1 EA ở mốc M7–M8, sau khi chứng minh S1 giống hệt.
6. Mã cũ (R411, lab nến trong backup, Scp/Sig) **chỉ dùng lại kỹ thuật**: cách đo, cách kiểm, cách làm nhóm đối chứng. Không dùng luật vào lệnh hay con số lời/lỗ của chúng.
7. **Vận hành:** với số dư demo hiện tại, S1 **bỏ toàn bộ tín hiệu vàng**. Năm 2026 có 140/140 lệnh bị bỏ vì không đủ khối lượng chia đúng 70/30 (mục 1).
8. **Anh/chị cần làm bây giờ:** trả lời các câu ở mục 13 nhóm "Cần trước mốc M1" (Q0–Q7). Chưa có trả lời thì tôi chưa bắt đầu mốc M1.

Sáu nội dung anh/chị yêu cầu nằm ở:

| Nội dung | Mục |
|---|---|
| (1) Bảng thiếu hụt | 4 |
| (2) Kiến trúc | 5 |
| (3) Dùng lại | 6 |
| (4) Viết mới | 7 |
| (5) Nguy cơ lệch S1 | 8 |
| (6) Kế hoạch M1→M8 | 11 |

### Từ cần biết

- **R**: đơn vị lời/lỗ. 1R = số tiền mất nếu chạm dừng lỗ ban đầu; +2R = lời gấp đôi mức đó.
- **H70**: cách chốt của S1: 70% khối lượng chốt ở +2R, 30% để chạy theo đỉnh/đáy mới.
- **known_at / known_time**: lúc dữ liệu thật sự được biết, tức là nến đã đóng. Không được dùng dữ liệu biết sau lúc quyết định.
- **Nhìn trước tương lai (lookahead)**: dùng dữ liệu chưa có lúc quyết định, làm kết quả đẹp giả.
- **Giả lập (SHADOW)**: bot ghi lại sẽ vào lệnh thế nào và tự tính lời/lỗ bằng giá thật, nhưng **không đặt lệnh**.
- **Bộ bọc (adapter)**: lớp vỏ gọi lõi S1 nguyên vẹn để nối vào hệ 3 chiến lược; không đổi luật S1.
- **Giỏ**: nhóm vị thế của một tín hiệu.
  - Giỏ mô phỏng: giỏ S1 tự tính bên trong bot.
  - Giỏ ảo: giỏ giả lập riêng của S2/S3.
- **So khớp (parity)**: chạy 2 bản trên cùng dữ liệu, so từng tín hiệu/kết quả xem có giống hệt không.
- **Mã băm (hash)**: "dấu vân tay" của file. Sửa 1 ký tự là mã đổi.
- **Kiểm cắt dữ liệu (prefix test)**: chạy với dữ liệu chỉ tới lúc T, rồi so với lần chạy đủ dữ liệu. Khác nhau tức là có nhìn trước.
- **Đầu độc tương lai**: cố tình làm sai dữ liệu sau T. Tín hiệu tại T mà đổi theo thì có nhìn trước.
- **seed_m1.bin**: file nến M1 quá khứ để khởi động chỉ báo của S1.
- **quotes.bin**: file DEMO-3 lưu mọi báo giá đã nhận, dùng để chạy lại y hệt.
- **MFE / MAE**: lời lớn nhất / lỗ lớn nhất mà lệnh từng đi qua trước khi đóng.
- **Ngoài mẫu / forward**: dữ liệu chưa dùng khi xây luật. Forward = dữ liệu từ hôm nay trở đi.
- **Nhóm đối chứng**: nhóm vào lệnh "không có mẫu" hoặc "thời điểm ngẫu nhiên" để so, xem mẫu có hơn vào bừa không.
- **MT5 riêng (portable)**: một bản MT5 thứ hai cài riêng, không phải MT5 đang chạy DEMO-3.

---

## 1. Vận hành (OPERATIONS) — ghi riêng, không đổi kiến trúc

- **Bot đang chạy:** `WAVE3-SETUP1-DEMO-3`, EA 1.02.
  - Bật DEMO_AUTO lúc 20:57:18 ngày 04/10 (giờ VN), do Codex làm theo yêu cầu của anh/chị.
  - Nhịp báo sống bình thường: lần cuối tôi xem là 22:04. Kết nối tốt, không bị chặn, không có vị thế. Vàng đóng cửa cuối tuần.
- **Tài khoản demo quá nhỏ cho luật chia 70/30:**
  - Mỗi lệnh S1 chỉ được lỗ tối đa 0,25% số dư = 25,74 USD. Số dư demo khoảng 10.296 USD, ghi hôm nay trong `btc56_v1/plan_sell.json`.
  - Sàn cho lot bước 0,01. Muốn chia đúng 70% + 30% thì lot nhỏ nhất là 0,10 (= 0,07 + 0,03).
  - 1 lot XAUUSDm = 100 USD cho mỗi 1 giá vàng. Ở 0,10 lot, giá chạy 1 giá là 10 USD tiền. Bằng chứng từ máy thử: 44,417 giá × 0,50 lot = 2.220,85 USD.
  - Khoảng từ điểm vào tới dừng lỗ của 140 lệnh S1 năm 2026: nhỏ nhất 13,95; giữa 33; 90% dưới 73; lớn nhất 195 (giá).
  - Vậy ở 0,10 lot, một lệnh lỗ từ 140 USD (nhỏ nhất) đến 330 USD (mức giữa), có lệnh tới khoảng 1.950 USD. Tất cả đều vượt xa 25,74 USD.
  - **Kết quả:** với số dư hiện tại, **cả 140/140 lệnh năm 2026 đều bị bỏ**, lý do `H70_VOLUME_UNAVAILABLE`. Đây là bot làm đúng luật, không phải lỗi. Hệ quả: DEMO-3 bật nhưng gần như sẽ không có lệnh thật, nên không có mẫu để đánh giá S1.
  - Số dư (tiền ảo) cần có:

    | Số dư | Số lệnh 2026 vào được |
    |---|---|
    | 60.000 USD | 1/140 |
    | 130.000 USD | 70/140 |
    | 300.000 USD | 128/140 |

    Không nên tăng % rủi ro hoặc bỏ luật 70/30 để ép có lệnh (Q14).
- **Codex vẫn đang mở trên máy.** Nó vừa sửa `CODEX_HANDOFF.md`, `TOOLS.md` và viết báo cáo 56 lúc 21:00. Tôi không đụng vào việc của nó.
- `local/wave3-demo-55/terminal/config/accounts.dat` là bản sao dữ liệu đăng nhập MT5. Git bỏ qua file này, nhưng nó vẫn nhạy cảm. Anh/chị tự quyết có xóa hay không.

---

## 2. Bản nào đang ở đâu, file nào thuộc nhóm nào

| Bản | Ở đâu | Trạng thái |
|---|---|---|
| **DEMO-3** (EA 1.02) | Thư mục mã chính `mql5/` + MT5 chính | **Đang chạy DEMO_AUTO.** Khóa theo `docs/research/56-wave3-demo-build.json`; công cụ khởi động đọc bản giống hệt `lab/wave3_demo_auto_v3.json` |
| DEMO-3 bản gốc vòng 55 | `local/wave3-demo-55/workspace/`, `wave3-demo-3-reviewed-v2.zip` | Giống hệt mã chính |
| **DEMO-2** (EA 1.01) | `local/wave3-demo-56/demo2-rollback.zip` (34 file, đã kiểm mã băm) | Đã dừng 20:51 ngày 04/10. Giữ để quay lại |
| Observer FWD-2 (chỉ quan sát) | `Wave3Observer.mq5` + `Wave3/` | Dừng có chủ ý, giữ để quay lại. Có khóa riêng (xem dưới) |
| Bản tham chiếu Python của S1 | `scripts/wave3_clean_signals.py`, `wave3_clean_engine.py`, `research-wave3-clean.py` | Khóa theo báo cáo 50; mã băm vẫn khớp |

Mã băm nguồn: DEMO-3 `d567db18…` (EX5 `eeac0791…`); DEMO-2 `b874d9f1…`.

**DEMO-2 và DEMO-3 khác nhau thế nào:**
- Giống hệt nhau: 15 file `Wave3/`, cùng `Wave3Demo/Reconcile.mqh` và `Risk.mqh`.
- Khác nhau: file EA (1.01 → 1.02) và 7 file `Wave3Demo/` còn lại.
- DEMO-3 chỉ biên dịch 12 trong 15 file `Wave3/`. `Session.mqh`, `Panel.mqh`, `ForwardHealth.mqh` là của observer FWD-2.
- Lõi tìm tín hiệu thật sự là 9 file: Types, Series, Indicators, Pivot, Structure, Filters, Tags, Engine, Management.

**Git:**
- **Toàn bộ mã Wave3 và 3 file Python tham chiếu chưa nằm trong Git** (trạng thái `??`). Thư mục `local/` thì Git bỏ qua.
- Mã bot đang chạy hiện chỉ được bảo vệ bằng file mã băm và các file zip trên một ổ đĩa (Q6).
- Git đang thấy 47 file tài liệu cũ bị xóa trong thư mục làm việc (docs/research 01–15, docs/SPEC.md, HANDOFF.md, AC-MAP.md, backup/docs…). Theo `CODEX_HANDOFF.md`, chúng đã được dời sang `BotTradeEA-docs-archive-20261002`. Việc xóa chưa được commit.
- **Không được dùng `git add -A`**, vì lệnh đó sẽ ghi luôn việc xóa.

### Phân loại file

| Nhóm | File | Quy tắc |
|---|---|---|
| **ĐÓNG BĂNG — khóa DEMO-3** | `Wave3/*.mqh` (15), `Wave3Demo/*.mqh` (9), `Experts/BotVang/Wave3DemoExecutor.mq5`. Kèm: EX5 trong MT5 chính, `lab/wave3_demo_auto_v3.json`, biên nhận khôi phục + file bằng chứng, `Common/Files/Wave3/observer/seed_m1.bin` | Không sửa, không biên dịch lại tại chỗ |
| **ĐÓNG BĂNG — khóa FWD-2** (`docs/research/51-wave3-forward-build-v2.json`, kiểm bằng `scripts/freeze-wave3-forward.py verify`) | `Wave3Observer.mq5`; **mọi** `.mqh` trong `Wave3/`; 14 script: `freeze-wave3-forward.py`, `start-wave3-forward.ps1`, `wave3_forward_logs.py`, `analyze-wave3-forward.py`, `check-wave3-forward-health.py`, `check-wave3-forward-parity.py`, `prepare-wave3-observer.py`, `compare-wave3-mql5-python.py`, `wave3_clean_signals.py`, `wave3_clean_engine.py`, `research-wave3-clean.py`, `wave3_loss_features.py`, `wave3_entry_timing.py`, `wave3_protection.py`; `docs/WAVE3_MASTER_SPEC.md`; `lab/wave3_forward_v2.json`; `Wave3Observer.ex5` | Không sửa. **Không thêm file mới vào `Wave3/`**, vì khóa đếm mọi `.mqh` trong thư mục đó |
| Công cụ kiểm/vận hành S1 khác | `Scripts/BotVang/Wave3*.mq5`, `Wave3DemoRecoveryTest.mq5`, `Wave3DemoHistoryFailureTest.mq5`, các `scripts/*wave3*` ngoài danh sách khóa | Dùng được để đọc. **Nhiều công cụ tắt MT5 chính** (N10) |
| Thử nghiệm cũ trong cây đang dùng | `R411*.mqh` + 6 script R411; `Scp*.mqh`, `BotScpMtf.mq5`, `ScpSignalLab.mq5`, `Sig*.mqh` | Lịch sử nghiên cứu, chỉ lấy kỹ thuật. Không EA Wave3 nào dùng chúng |
| Lưu trữ (backup) | `backup/mql5/*` (PhanUngLab, SmcZones, BotScalpPhanUng, BotFvgNhanChim, BotLuoi…) | Chỉ tham khảo kỹ thuật |
| Dữ liệu gốc của S1 | `Experts/BotVang/ExportBars.mq5` | Không phải mã thừa: nó tạo dữ liệu M1 cho bản Python |

---

## 3. S1 chạy thế nào (đọc trực tiếp từ mã)

```text
Giá thật từng tick + nến M1 ĐÃ ĐÓNG (Wave3Demo/Runtime: RefreshBars, đọc tick)
  → Tự dựng nến M5 từ nến M1 đã đóng (Wave3/Series; không dùng nến M5 hay chỉ báo có sẵn của MT5)
  → Tìm đỉnh/đáy n=3: chỉ "biết" sau khi 3 nến bên phải đóng (Pivot)
  → Cấu trúc: đáy cao hơn + đỉnh cao hơn → MUA; đỉnh thấp hơn + đáy thấp hơn → BÁN (Structure)
  → Bộ lọc M4 (Filters), tính trên nến M5 đã đóng:
       RSI14 ≥ 65;
       giá đóng > EMA20 > EMA50;
       %B ≥ 0,80 (giá ở 20% trên cùng dải Bollinger);
       độ rộng Bollinger/ATR ≥ 4,50
  → Điểm vào: giá Ask (MUA) / Bid (BÁN) của báo giá đầu tiên sau lúc tín hiệu được biết.
     Chỉ 1 giỏ: đang có giỏ MÔ PHỎNG thì bỏ tín hiệu mới (Engine.mqh:54)
  → Quản lý (mô phỏng): chốt 70% ở +2R, 30% chạy theo đỉnh/đáy mới, đóng hết sau 24 giờ
  → Chỉ tín hiệu mà giỏ mô phỏng vừa vào mới được chuyển sang gửi lệnh thật (Runtime.mqh:47, 178)
  → Trước khi gửi: kiểm lại bộ lọc M4, tài khoản không có vị thế, tính lot, ghi "ý định" vào file (Manager.Submit)
  → Gửi lệnh: chỉ 1 chỗ duy nhất gọi OrderSend (Broker.mqh:210)
  → Đối chiếu với sàn (Reconcile): mỗi lần so trạng thái trong bot với sàn; lệch là CHẶN vào lệnh mới
```

**Muốn "bọc" S1 mà không đổi hành vi thì phải giữ toàn bộ cách `W3DemoRuntime` chạy, không chỉ 4 bước lõi:**

1. **Trước khi xử lý mỗi báo giá:**
   - báo giá hợp lệ và không lùi thời gian (Runtime.mqh:37);
   - kiểm thiếu tick, gọi là Coverage (:38);
   - bỏ báo giá trước mốc bắt đầu (:170);
   - ghi `quotes.bin` **trước** khi xử lý (:171);
   - lọc báo giá trùng cùng mili-giây (:157–166);
   - lưu trạng thái mỗi phút (:174).
2. **Lúc khởi động** (:110–130):
   - nạp seed → nạp `bars_m1.bin` → lấy nến tới mốc bắt đầu → làm nóng chỉ báo → phát lại `quotes.bin` → so dấu vân tay trạng thái;
   - giờ máy chủ phải bằng giờ GMT (:105);
   - mã phiên bản và build phải đúng (:107).
3. **Lõi tại mỗi báo giá** (:39–55): `engine.Bars` → chép tín hiệu vừa xác nhận → `engine.Quote` → xem giỏ mô phỏng có vừa vào không.
4. **Kênh cho lệnh thật** (cần khi tới mốc M7):
   - mọi đỉnh/đáy vừa xác nhận đều chuyển cho phần quản lý thật (:46). Đây là nguồn duy nhất để nâng dừng runner, chỉ nằm trong bộ nhớ;
   - mỗi báo giá cập nhật mốc +1R/+2R thật (:56);
   - lệnh vào được xét **cuối lô báo giá** (:175–180);
   - không gửi lại khi đang phát lại dữ liệu (:50).

**Điểm dễ hiểu sai:** S1 chọn tín hiệu nào là phụ thuộc giỏ mô phỏng. Nếu ai đó "đơn giản hóa" thành lấy mọi tín hiệu qua bộ lọc M4, tập lệnh S1 sẽ khác ngay.

---

## 4. BẢNG THIẾU HỤT (GAP REPORT)

Ký hiệu:
- ✅ đã có mã và đã có bài kiểm. **Không** có nghĩa là hết lỗi, cũng **không** có nghĩa là có lời.
- 🟡 có một phần.
- ❌ chưa có.

Lỗi đã biết của S1 xem mục 9.

| # | Phần | Hiện tại (file) | S1 | S2 | S3 | Dùng lại | Cần viết mới | Rủi ro |
|---|---|---|---|---|---|---|---|---|
| 1 | Dữ liệu giá | 🟡 S1: `Wave3Demo/Runtime.mqh` (lấy nến M1 đã đóng, đọc tick, kiểm thiếu tick) + `Wave3/Series.mqh` (dựng M5). `Wave3/Session.mqh` là bản tương đương của observer FWD-2 (không có OrderSend, có cờ tắt khóa toàn máy) | Có, nhưng EA giả lập **không gọi được** `Runtime.mqh` (vì nó kéo theo phần gửi lệnh) → dùng nguyên `W3Session` hoặc chép nguyên văn (mục 5.3) | Cần khung lớn (M15/H1/H4) đã đóng | Cần khung theo SPEC video + nến M1 | Cách chỉ nhận nến đã đóng; cách kiểm thiếu tick | Bộ cấp dữ liệu cho S2/S3 nhiều khung, có `known_at`, cờ thiếu dữ liệu, chặn nến M1 đến trễ | **Cao** với S1: khác seed/cache/thứ tự tick → tín hiệu lệch |
| 2 | Cấu trúc giá | ✅ cho S1: `Pivot.mqh`, `Structure.mqh`. Ý tưởng khác: `ScpSeries.mqh` (đỉnh/đáy được bảo vệ), backup `SmcDetect.mqh` (phá cấu trúc) | ✅ | Dùng **bản riêng**; thêm đỉnh/đáy được bảo vệ, phá/giữ cấu trúc, khung lớn | Chỉ nếu SPEC video cần bối cảnh | Đọc lõi S1 (không sửa); ý tưởng đỉnh/đáy bảo vệ | Đỉnh/đáy được bảo vệ, phá cấu trúc có `known_at` | **Cao** nếu sửa `Structure.mqh` để dùng chung. Cấm sửa |
| 3 | Bộ máy sóng 3 (S1) | ✅ `Wave3/Engine, Filters, Indicators, Management, Tags`, khóa mã băm | ✅ | Có thể chạy **một bản riêng** của lõi để lấy "ứng viên sóng 3", giỏ ảo riêng | Không dùng | 100%, không sửa một ký tự | `StrategyS1/Adapter.mqh` | **Cao**: chọn lệnh phụ thuộc giỏ mô phỏng (Engine.mqh:54) |
| 4 | Tín hiệu S2 | ❌ | — | Xem danh sách chi tiết dưới bảng | — | Lõi Wave3 (bản riêng), bộ nghiên cứu Python của Wave3 | Toàn bộ | Thấp với S1 nếu tách bản và giỏ |
| 5 | Trạng thái thị trường | ❌ Chỉ có nguyên mẫu `ScpSeries` (UP/DOWN/TRANSITION) và chế độ lọc xu hướng H1 trong PhanUngLab | Không dùng | TREND_UP / TREND_DOWN / RANGE / TRANSITION / HIGH_VOLATILITY / UNKNOWN (bất thường); 2 lớp ứng viên → xác nhận | **Không dùng làm luật hay bộ lọc của S3.** Chỉ gắn nhãn vào nhật ký để báo cáo theo trạng thái | Hình dạng máy trạng thái của `ScpSeries` | Toàn bộ, `known_at` tại lúc **xác nhận** | Không ảnh hưởng S1 |
| 6 | Hỗ trợ/kháng cự (SNR) | 🟡 Có **3 bản khác nhau**: `R411SnR/R411Zones` (đã kiểm cắt dữ liệu + khớp Python; còn lỗi ở **loại vùng GAP**, tức vùng khoảng trống giữa 2 nến, không liên quan tên báo cáo; chỉ khung M30 trở lên); `SigLevels.mqh`; `ScpZones.mqh`. Thêm backup `SmcZones` và Python obstacles | Không dùng | Cần **một** bản chuẩn | Chỉ khi SPEC video cần vùng | `R411SnR/Zones` là bản duy nhất đã được kiểm kỹ, cần anh/chị quyết (Q8) | Sửa lỗi loại vùng GAP; thêm M5/M15; thêm hết hạn vùng; giới hạn độ dày vùng | Vùng quá dày nên "đang ở gần vùng" gần như luôn đúng (bài học R411) |
| 7 | Cản phía trước | ❌ trong MQL. Python v1/v2/v5 + báo cáo 46: **luật "cản dưới 1R thì bỏ" không được dữ liệu ủng hộ** | Không dùng | Anh/chị muốn có luật này; đưa vào thành biến thể có khóa định nghĩa, không giả định là tốt (Q10) | Chỉ là một phương án để anh/chị chọn nếu chốt lời còn CHƯA CHỐT | Tìm vùng đối diện gần nhất có lọc `known_at` (`SigLevels.NearestAhead`); Python `measure()` | Khoảng cách tới cản tính theo R, chỉ dùng vùng `known_at ≤ T` | Thấp với S1 |
| 8 | Nhận diện nến (S3) | 🟡 Mã cũ: backup `SmcZones.mqh` (IsR1, IsR2, IsR3, EngulfShape, PinShape), kiểu phản ứng R4 trong `PhanUngLab.mq5`, `ScpReaction.mqh` P1–P5. **Danh sách mẫu của S3 chỉ được chốt ở SPEC video** | Không dùng | Không dùng | **Viết mới theo SPEC video đã duyệt** | Chỉ cách đo thân/râu, quy trình kiểm, nhóm đối chứng | Bộ nhận diện + bộ kiểm cho từng mẫu trong SPEC | Mã cũ: IsR1 để nến doji lọt; PinShape đo khác IsR1. Kết quả cũ không dùng làm bằng chứng |
| 9 | Giao diện chiến lược chung | ❌ Trong mã không có `strategy_id`, `basket_id` | Bọc qua adapter | Dùng | Dùng | — | Ý định giao dịch (`StrategyIntent`), giỏ ảo (`ShadowBasket`), mã lý do, kiểm `known_at ≤ lúc quyết định` → `BLOCK_LOOKAHEAD`; luồng "đỉnh/đáy đã xác nhận" cho S1 | Không, nếu chỉ thêm file mới |
| 10 | Bộ định tuyến | ❌ EA hiện nối cứng S1 → gửi lệnh (Runtime.mqh:176–180) | Quyền giao dịch như hiện tại (ở EA cũ) | SHADOW | SHADOW | — | Bật/tắt từng cách; chế độ EXECUTE/SHADOW/OFF | Giai đoạn đầu EA mới **không có mã gửi lệnh** |
| 11 | Bộ phân xử tín hiệu | ❌ Chỉ có luật 1 giỏ bên trong S1 | Giữ luật riêng | Giỏ ảo riêng | Giỏ ảo riêng | Luật "MUA+BÁN cùng lúc thì bỏ" (ý tưởng PhanUngLab) | Ghi nhãn đồng thuận/xung đột; ý định đến sau ghi nhãn LATE (mục 5.4) | Nếu dùng giỏ chung, kết quả S2/S3 phụ thuộc S1 (Q4) |
| 12 | Quản lý rủi ro | 🟡 `Wave3Demo/Risk.mqh`: lot theo ngân sách; lấy mức lỗ lớn hơn giữa 2 cách tính; làm tròn xuống; chia đúng 70/30; không đủ thì bỏ | ✅ | Cần tham số riêng | Cần tham số riêng | Công thức (chép sang file mới) | Xem "đối chiếu danh sách kiểm" dưới bảng | **Cao** nếu sửa `Risk.mqh`: luật bội số 10 bước khối lượng chính là luật 70/30 của S1 |
| 13 | Nhồi lệnh (DCA) | ❌ Bị chặn có chủ ý (`Broker.mqh:98` coi lệnh vào thứ 2 là lạ) | **Tắt mãi** | Chỉ nghiên cứu khi đã chứng minh; không gấp lot, không thêm vì đang lỗ, setup chết thì cấm thêm | Không | Khung luật trong Python `wave3_staged.py` (1 lần thêm, có trần rủi ro) | Giỏ nhiều chân; kiểm "luận điểm còn sống" đúng lúc thêm | **Cao** nếu mở khóa trong đường đi của S1 |
| 14 | Gửi lệnh | 🟡 `Wave3Demo/Broker.mqh`: kiểm demo/kết nối/phiên/giá/khối lượng/OrderCheck; kiểm lại tài khoản ngay trước OrderSend; ghi ý định trước khi gửi; không gửi lại mù | ✅ | Chưa (SHADOW) | Chưa (SHADOW) | Chuỗi kiểm + cách ghi ý định (chép sang file mới) | Mã chiến lược, mã giỏ, bảng quyền theo chiến lược; mỗi ca có bài kiểm riêng (bị từ chối, quá giờ, khớp một phần, đóng một phần, sửa dừng, gửi trùng, mất mạng, khởi động lại; MUA vào Ask ra Bid, BÁN vào Bid ra Ask) | **Cao.** Có 2 chỗ hở trong `Manager.mqh`: ô kiểm "tín hiệu còn hợp lệ" (`setup_valid`) lúc nào cũng được truyền "đúng" (dòng 241, 266), nên thực tế không kiểm gì; hàm gửi `Dispatch` (dòng 176) để mở, mã khác gọi thẳng được |
| 15 | Chốt 70/30 | ✅ `Risk` + `Reconcile` + `Manager` (thật), `Management.mqh` (mô phỏng ghi đúng 1,4R) | ✅ (còn lỗi mức Cao, mục 9) | Chỉ là **mốc so**; S2 v1 có ít nhất một kiểu chốt theo cấu trúc + runner | Chốt lời theo SPEC video; video không nói thì CHƯA CHỐT. Không dùng H70 của S1 làm luật | Nguyên logic | Tách thành "kế hoạch quản lý" theo chiến lược (bản mới) | **Cao** nếu đổi |
| 16 | Quản lý vị thế | 🟡 `Manager.mqh`: khẩn cấp → đang đóng → dừng → chốt 70% → hết hạn 24h → nâng dừng (dừng chỉ siết). Luật S1 nằm lẫn bên trong | ✅ (còn lỗi mức Cao, mục 9) | Bộ mô phỏng giỏ ảo | Bộ mô phỏng giỏ ảo | Thứ tự xử lý; luật "chỉ siết dừng" | Quản lý chung + kế hoạch do chiến lược đưa vào; bộ mô phỏng giỏ ảo bằng tick thật | **Cao** |
| 17 | Khôi phục sau khởi động lại | 🟡 Lưu trạng thái có mã băm + phát lại tick; 34/34 ca trong máy thử + 4 ca A–D trên demo | ✅ (còn lỗi mức Cao, mục 9) | Cần cho giỏ ảo | Cần cho giỏ ảo | Mẫu lưu file tạm rồi đổi tên; kiểm mã băm khi đọc | Trạng thái nhiều chiến lược/nhiều giỏ; chế độ "chỉ khôi phục" rõ ràng; gỡ khóa có người xác nhận | **Cao** |
| 18 | Đối chiếu với sàn | 🟡 `Reconcile.mqh`: 21 mã lý do. 13 chặn ngay, 2 chặn hoặc chờ tùy trạng thái, 4 chờ xác nhận (quá 3 giây thì khóa), 2 bảo vệ khẩn (đóng vị thế). Còn lỗi ở mục 9 | ✅ (còn lỗi, mục 9) | Chưa | Chưa | Toàn bộ tư tưởng "sàn là sự thật, lệch thì chặn" | Xác định chủ sở hữu theo chiến lược/giỏ | **Hiện chặn mọi vị thế vàng không phải của S1.** S2/S3 không thể giao dịch thật cùng tài khoản nếu chưa có bản mới |
| 19 | Nhật ký | 🟡 Nhật ký mô phỏng `Wave3/Journal.mqh` + `execution.csv` (chống ghi trùng) | ✅ | Cần | Cần | Mẫu chống trùng theo mã | `signals.csv` / `positions.csv` chung theo SPEC §15. `setup_id` duy nhất toàn hệ thống, có tiền tố chiến lược. Thống kê được theo chiến lược / MUA-BÁN / mã / trạng thái thị trường / mẫu nến; có MFE/MAE | Thấp. Bảng chống trùng chứa tối đa 262.144 mã (mô phỏng) và 65.536 mã (gửi lệnh); chạy rất lâu cần kiểm còn chỗ |
| 20 | Sức khỏe/giám sát | 🟡 `Wave3Demo/Health.mqh` (báo sống mỗi 5 giây, điều kiện bật gắn mã băm); probe trước khi bật | ✅ | Cần | Cần | Nhịp báo, khóa bật theo mã băm | Cờ bật/tắt từng chiến lược, trạng thái cầu dao, mốc xử lý từng khung | Thấp |
| 21 | Máy thử / bài kiểm | 🟡 S1 có các bộ tự kiểm (số = số ca kiểm): tự kiểm 115, khởi động lại 34, lỗi đọc lịch sử 10, thị trường đóng 5, observer 52; Python 61 + 21 | ✅ | ❌ | ❌ | Toàn bộ bài kiểm S1 làm thước đo "trước = sau" | Trễ 100/250 ms, trượt giá, khớp một phần, mạng chập chờn cho lớp gửi lệnh; mọi bài kiểm S2/S3; **công cụ chạy kiểm trên MT5 riêng** | **Các công cụ chạy kiểm hiện có đều tắt MT5 chính** (N10) |
| 22 | So khớp | ✅ S1: `compare-wave3-mql5-python.py` | ✅ | Cần Python↔MQL riêng | Cần Python↔MQL riêng | Công cụ so từng trường | Công cụ đã dùng ở vòng 55 để so 719 dòng tín hiệu "trước = sau" không còn trong repo → phải viết lại thành công cụ chính thức | — |
| 23 | Kiểm không nhìn trước | ✅ S1: MQL kiểm cắt dữ liệu ở mọi phút M1; Python kiểm cắt dữ liệu, kiểm cắt tick, đầu độc tương lai | ✅ | ❌ | ❌ | Mẫu bài kiểm R411 (cắt tại `known_at` của chính đặc trưng, soi gương MUA/BÁN, cài lỗi để xem có bắt được không) | Bộ kiểm cho mọi phần mới của S2/S3 và lớp gửi lệnh | — |
| 24 | Báo cáo | 🟡 S1: `analyze-wave3-demo.py`, `check-wave3-demo-health.py` (tách MUA/BÁN) | ✅ | ❌ | ❌ | Bảng theo năm/tháng/MUA/BÁN, lấy mẫu lại theo ngày | Tách S1/S2/S3, theo trạng thái thị trường, theo mẫu nến; đủ bộ số ở mục 11.3 | — |

### S2 cần viết mới (hàng 4, chi tiết theo yêu cầu của anh/chị)

- Sóng 1 → hồi sóng 2 → vào từ sóng 3 trở đi.
- Đỉnh/đáy cao dần (MUA) hoặc thấp dần (BÁN).
- Đa khung: khung lớn định hướng, khung nhỏ vào lệnh.
- Khoảng trống tới cản kế tiếp, tính theo R.
- SNR / hỗ trợ / kháng cự.
- Chấm chất lượng điểm vào. Bỏ lệnh khi:
  - vào quá sớm (sóng 2 chưa xác nhận);
  - dừng lỗ quá xa điểm vào;
  - MUA ngay dưới kháng cự mạnh / BÁN ngay trên hỗ trợ mạnh.
- Nhận biết trạng thái thị trường trước khi chọn setup. Bản đầu **chưa vào lệnh khi đi ngang**.
- EMA/RSI/Bollinger/ADX/ATR chỉ là dữ liệu hỗ trợ. Chỉ giữ khi so A/B chứng minh có ích. **Không trạng thái nào dựa vào một chỉ báo duy nhất.**
- Chốt lời linh hoạt + runner dài. Không dùng một mức R cố định cho mọi thị trường. Rủi ro riêng.
- DCA theo cấu trúc chỉ khi sau này chứng minh được. **Không martingale.**

### Đối chiếu danh sách kiểm rủi ro/gửi lệnh của anh/chị

| | Nội dung |
|---|---|
| **ĐÃ CÓ (cho S1)** | Kiểm tài khoản demo (chặn thật/cuộc thi/không rõ); rủi ro mỗi lệnh; khối lượng nhỏ nhất/lớn nhất/bước; stops level, freeze level; ký quỹ qua OrderCheck; đối chiếu sàn; tối đa 1 giỏ; tối đa 5 lệnh/ngày; MUA vào Ask ra Bid, BÁN vào Bid ra Ask; ghi ý định trước khi gửi; "gửi thành công" ≠ "xong", phải đối chiếu |
| **CHƯA CÓ** | Kết quả ALLOW/REDUCE/BLOCK kèm mã lý do; trần spread; giới hạn lỗ ngày; cầu dao khi lỗi vận hành liên tiếp; tổng rủi ro mở của nhiều chiến lược; kiểm xung đột chiến lược; trạng thái NORMAL/REDUCED/HALTED/RECOVERY_ONLY; giới hạn độ trễ giữa lúc quyết định và lúc gửi |

### Bài kiểm cần có theo phần

| Phần | Bài kiểm bắt buộc |
|---|---|
| Dữ liệu | Chỉ nhận nến đã đóng; nến M1 đến trễ; thiếu tick → ghi MISSING; báo giá lùi thời gian → lỗi |
| Cấu trúc | Đỉnh/đáy chỉ tồn tại sau khi đủ n nến phải đóng; soi gương MUA/BÁN |
| Bộ bọc S1 | Mục 8.2 (đủ cả phần 1b) |
| S2 tín hiệu | Cắt dữ liệu tại T == chạy đủ rồi cắt tại T, so tín hiệu, trạng thái thị trường, vùng, cản, giỏ ảo. Đầu độc dữ liệu sau T thì quyết định ≤ T không đổi. **Tắt mọi cổng S2 → tập ứng viên giống hệt lõi S1.** Bật cổng chỉ đổi quyết định kèm mã lý do đã định nghĩa. Dữ liệu dựng sẵn sóng 1-2-3 cho các ca bỏ (vào sớm, dừng xa, sát cản) |
| Trạng thái thị trường | Không nhảy TREND→RANGE→TREND liên tục; ghi theo lúc **xác nhận**; phân vị chỉ dùng quá khứ; chưa đủ dữ liệu → UNKNOWN |
| SNR/cản | So **trạng thái** vùng tại T (biên, mới/đã dùng/đổi vai, đã bị phá), không chỉ kiểm vùng có tồn tại hay không; soi gương; cài lỗi |
| Nến S3 | Dữ liệu dựng sẵn cho từng mẫu MUA/BÁN; mẫu chưa đóng thì không được tồn tại; cắt dữ liệu + đầu độc tương lai; khởi động EA ở 2 thời điểm khác nhau → sau giai đoạn làm nóng ra cùng tín hiệu; MUA+BÁN cùng lúc → bỏ; thiếu tick → không đoán |
| Bộ định tuyến | Cách đang SHADOW **không thể** tạo lệnh; kiểm tĩnh không có `OrderSend`/`CTrade`/`Wave3Demo` trong mã S2/S3/chung |
| Bộ phân xử | Nhãn đồng thuận/xung đột không làm đổi quyết định của S1 |
| Rủi ro | Làm tròn xuống; 70/30 chính xác; nhiều chiến lược không cộng rủi ro |
| DCA (nếu sau này có) | Không thêm khi đang lỗ hoặc setup đã chết; lot chân sau ≤ chân đầu (kiểm tĩnh); tổng rủi ro ≤ trần ban đầu |
| Quản lý vị thế / 70-30 | Dừng chỉ siết; 24h tính từ lúc khớp thật; 70% tại +2R đúng khối lượng |
| Đối chiếu | Mỗi mã trong 21 mã lý do có một ca thử |
| Gửi lệnh / khôi phục | Toàn bộ 115/34/10 ca của S1, ánh xạ 1:1 sang lớp mới; trễ 100/250/500 ms; trượt giá; khớp một phần; ý định treo; mất mạng |
| Nhật ký | `setup_id` duy nhất; ghi **trước** khi biết kết quả; khởi động lại không trùng, không mất |
| Báo cáo / so khớp | Chạy 2 lần cùng dữ liệu ra cùng kết quả; so Python↔MQL từng trường; bài kiểm lỗi hoặc so 0 dòng → **FAIL** (không được thoát "thành công") |

---

## 5. Kiến trúc đề xuất

### 5.1 Hai giai đoạn để không làm hỏng bot đang chạy (cần anh/chị duyệt, Q7)

```text
GIAI ĐOẠN 1 (mốc M1–M6): 2 EA tách nhau
  EA cũ  Wave3DemoExecutor (DEMO-3) → vẫn giao dịch S1 như hiện tại, KHÔNG ĐỤNG
  EA mới BotVang3Shadow              → chỉ GHI GIẢ LẬP S1 + S2 + S3, KHÔNG có mã gửi lệnh,
                                       chạy trên MT5 riêng (portable)

GIAI ĐOẠN 2 (mốc M7–M8):
  EA mới thêm lớp gửi lệnh chung (file mới, tổng quát hóa từ Wave3Demo)
  S1 chạy qua lớp mới TRONG MÁY THỬ, phải giống hệt DEMO-3
  → anh/chị duyệt → bản DEMO-4 thay DEMO-3, giữ DEMO-3 để quay lại
  → S2/S3 chỉ được gửi lệnh khi có bằng chứng (mốc M8)
```

Cuối cùng vẫn là **một EA**, nhưng chỉ ghép sau khi đã chứng minh S1 không đổi. Đây là thay đổi so với "1 EA ngay từ đầu", nên cần anh/chị đồng ý.

### 5.2 Luồng dữ liệu (đúng sơ đồ anh/chị chốt)

```text
Dữ liệu giá → Bối cảnh chung (cấu trúc, khung lớn)
  → Bộ định tuyến ─┬─ S1 WAVE3_FROZEN (lõi S1 nguyên vẹn, giỏ mô phỏng riêng)
                   ├─ S2 WAVE3_NEXT   (bản lõi riêng + trạng thái thị trường + SNR/cản, giỏ ảo riêng) — SHADOW
                   └─ S3 CANDLE_VIDEO (mẫu nến theo SPEC video, giỏ ảo riêng)                      — SHADOW
  → Kênh ý định giao dịch → Bộ phân xử (giai đoạn 1: chỉ ghi nhãn)
  → [Giai đoạn 2] Rủi ro → Gửi lệnh → Quản lý vị thế → Đối chiếu/Khôi phục
  → Nhật ký / Báo cáo (tách S1/S2/S3, MUA/BÁN)
```

### 5.3 Cây file — đặt ở THƯ MỤC LÀM VIỆC RIÊNG

Vì sao phải dùng thư mục riêng:
- `build.ps1` mặc định chép **toàn bộ** `mql5/` vào MT5 đang chạy DEMO-3 rồi mới biên dịch.
- Mã Wave3 chưa nằm trong Git, nên một nhánh/worktree Git mới sẽ **không có** các file cần dùng.

Cách làm:
- Làm ở thư mục riêng (vd. `local/botvang3-ws/`), có bản chép các file khóa đã kiểm mã băm.
- Chỉ đưa vào `mql5/` chính khi anh/chị duyệt.
- Mỗi file chỉ tạo khi mốc cần tới, không tạo file rỗng.

```text
Wave3/*, Wave3Demo/*                        giữ nguyên, chỉ include. KHÔNG thêm file vào Wave3/
Multi/Types.mqh        mốc M1  ý định giao dịch, giỏ ảo, mã lý do, mã chiến lược, chế độ
Multi/Journal.mqh      mốc M2  signals.csv / positions.csv có strategy_id
StrategyS1/Adapter.mqh mốc M2  đổi nhật ký/sự kiện của lõi S1 thành ý định chung (không sửa lõi)
Multi/Feed.mqh         mốc M3  dữ liệu nhiều khung cho S2/S3 (KHÔNG dùng cho S1)
Multi/ShadowSim.mqh    mốc M3  mô phỏng giỏ ảo bằng tick thật: Bid/Ask đúng phía, MISSING/AMBIGUOUS
StrategyS2/Regime.mqh, Levels.mqh, Signal.mqh   mốc M3
StrategyS3/Patterns.mqh, Signal.mqh             mốc M4 (sau khi duyệt SPEC video)
Multi/Router.mqh, Arbiter.mqh                   mốc M5
Multi/Risk.mqh, Execution.mqh, Reconcile.mqh, Store.mqh, Manager.mqh   mốc M7 (file mới)
Experts/BotVang/BotVang3Shadow.mq5              mốc M2 (thành BotVang3Strategy.mq5 ở mốc M7)
Scripts/BotVang/MultiSelfTest.mq5               mốc M1 trở đi
scripts/check-no-order-path.py                  mốc M1  kiểm tĩnh (luật 5.4.1, 5.4.6, 5.4.7)
scripts/check-s1-integrity.py                   mốc M1  kiểm toàn vẹn S1 (N1, N16)
scripts/run-botvang3-isolated.ps1               mốc M1  chạy kiểm trên MT5 riêng (N10)
scripts/compare-s1-shadow-parity.py             mốc M2  so S1 mới với bản cũ
scripts/research-s2-*.py, research-s3-*.py      mốc M3/M4 (file mới, chỉ import file Python khóa)
docs/S3_CANDLE_VIDEO_SPEC.md                    trước mốc M4
```

**S1 trong EA giả lập lấy dữ liệu bằng cách nào** (chọn 1, đều phải qua mục 8.2):

| Phương án | Mô tả | Đánh giá |
|---|---|---|
| **(A) Đề xuất** | Dùng nguyên `W3Session` đã khóa: đây là bộ chạy của observer FWD-2, đã chạy thật, không có OrderSend, gọi với `global_owner=false`. Bộ bọc chỉ đọc sự kiện/nhật ký S1 của chính nó để đổi thành ý định chung | Không có mã dữ liệu mới cho S1. Phải đo và ghi rõ chỗ `W3Session` khác `Runtime` ở ca lỗi dữ liệu |
| (B) | Chép **nguyên văn** đường dữ liệu của `W3DemoRuntime` sang `StrategyS1/Feed.mqh`, khóa mã băm, không bao giờ sửa vì nhu cầu S2/S3 | Giống DEMO-3 hơn ở ca lỗi, nhưng thêm một bản chép phải giữ |

`Multi/Feed.mqh` chỉ phục vụ S2/S3.

### 5.4 Luật kiến trúc

1. Mã S2, S3 và mã chung giai đoạn 1 **không được include** `Wave3Demo/` hay bất kỳ file nào có `OrderSend`/`CTrade`. Bài kiểm tĩnh chạy mỗi lần biên dịch.
2. Mỗi chiến lược có **giỏ ảo riêng** để đo lời/lỗ độc lập. Báo cáo thêm một góc nhìn phụ: "nếu áp luật 1 giỏ chung thì sao".
3. Không giữ khóa toàn máy `Wave3\forward\XAUUSDm.owner` (State.mqh:56). Thay bằng khóa riêng `Wave3\shadow\BotVang3.lock`, để chặn chạy 2 bản giả lập cùng lúc.
4. **MT5 riêng không tách được file chung:** mọi MT5 trên máy dùng chung thư mục `Common\Files`. Vì vậy:
   - EA giả lập ghi vào thư mục riêng `Wave3\shadow\…`;
   - EA giả lập **không mở** thư mục của DEMO-3 (N14);
   - MT5 giả lập tắt nút giao dịch tự động; nếu dùng cùng tài khoản thì đăng nhập bằng mật khẩu chỉ xem;
   - phải cùng máy chủ và cùng mã XAUUSDm để tick giống DEMO-3.
5. Không sửa, không ghi đè file Python khóa; chỉ import.
6. **Cấm martingale ở mọi chiến lược:**
   - không tăng lot sau lệnh thua;
   - không thêm lệnh vì đang lỗ;
   - không lưới, không lệnh khóa ngược chiều (hedge).

   Nếu DCA cấu trúc được duyệt sau này: lot chân sau ≤ chân đầu; tổng rủi ro giỏ ≤ trần ban đầu; chỉ thêm khi setup còn sống. Có kiểm tĩnh và kiểm khi chạy.
7. File mới dùng tên chặn include (include guard) và tiền tố mới; không dùng lại `WAVE3_*` / `W3*`. EA mới include file khóa **trước tiên** và không `#define` gì trước đó (N16).
8. **Bộ phân xử:** nhãn đồng thuận/xung đột chỉ dùng ý định có `known_at` ≤ `known_at` của ý định đang xét. Ý định đến sau ghi nhãn LATE, không tính là đồng thuận.

---

## 6. Dùng lại được gì

| Nguồn | Dùng lại luật vào lệnh? | Dùng lại kỹ thuật |
|---|---|---|
| Lõi S1 `Wave3/` | **Có, nguyên vẹn cho S1** | Bọc lại; S2 chạy một bản riêng của lõi để lấy ứng viên sóng 3 |
| Lớp gửi lệnh `Wave3Demo/` | **Có cho S1** (giữ nguyên ở EA cũ) | Chép sang file mới rồi tổng quát hóa: rủi ro, kiểm dừng/khối lượng, lưu trạng thái, nhật ký, chuỗi kiểm trước khi gửi, đối chiếu |
| Python tham chiếu S1 | Có cho so khớp S1 | Bộ mô phỏng tick đúng Bid/Ask, các mức stress (trễ/trượt/spread), kiểm cắt dữ liệu, lấy mẫu lại theo ngày |
| R411 (`R411*.mqh`, tài liệu lưu trữ) | **Không.** Lõi đã thất bại sau khi sửa lỗi nhìn trước | Định nghĩa SNR Classic/GAP/Doji, vòng đời mới/đã dùng/đổi vai, thứ tự trong nến M1, bộ kiểm (cắt dữ liệu, soi gương, cài lỗi), quy trình khóa định nghĩa |
| Lab nến cũ (backup PhanUngLab, SmcZones, BotScalpPhanUng, BotFvgNhanChim) | **Không** | Công thức đo thân/râu, vòng đời vùng, cách theo dõi kiểu phản ứng R4 (đổi cấu trúc trên nến M1 sau khi chạm vùng), nhóm đối chứng thời điểm ngẫu nhiên / chạm không mẫu, bộ mô phỏng tick MarketSim |
| Scp/Sig (`ScpReaction`, `SigLevels`, `ScpSeries`) | **Không** | Nguyên mẫu máy trạng thái thị trường, tìm vùng đối diện có lọc `known_at`, khung nhóm đối chứng của Signal Lab |

Kết quả cũ chỉ để biết, **không phải bằng chứng cho hay chống S3**:
- PhanUngLab chỉ có 1/315 ô "đạt", và ô đó mất khi đổi bộ số ngẫu nhiên.
- BotScalpPhanUng: cả 8 chế độ âm sau trượt giá.
- Các con số lời của R411 đã bị vô hiệu vì nhìn trước tương lai.

---

## 7. Phải viết mới

- Hợp đồng chung: ý định giao dịch, giỏ ảo, mã lý do, kiểm `known_at`.
- Bộ bọc S1.
- Nhật ký chung có `strategy_id` / `setup_id`.
- EA giả lập.
- Bộ dữ liệu nhiều khung cho S2/S3.
- Bộ mô phỏng giỏ ảo bằng tick thật.
- Toàn bộ S2 (danh sách ở mục 4).
- Toàn bộ S3 theo SPEC video.
- Bộ định tuyến, bộ phân xử.
- Ở mốc M7: lớp rủi ro / gửi lệnh / đối chiếu / lưu trạng thái / quản lý nhiều chiến lược (file mới), cùng các phần "CHƯA CÓ" ở mục 4.
- Báo cáo tách 3 cách.
- Công cụ so "trước = sau" chính thức cho S1.
- Công cụ chạy kiểm trên MT5 riêng.
- Công cụ kiểm toàn vẹn S1.
- Bộ kiểm không nhìn trước cho mọi phần mới.
- Sổ ghi lần thử (mục 11.1).

---

## 8. Những chỗ có nguy cơ làm lệch S1

### 8.1 Danh sách

| Mã | Nguy cơ | Hậu quả | Cách chặn |
|---|---|---|---|
| N1 | Sửa / biên dịch lại file khóa DEMO-3 hoặc FWD-2, hay **thêm file vào `Wave3/`** | DEMO-3 hoặc observer từ chối khởi động lại; mất đường quay về | Không sửa. Mỗi mốc chạy `check-s1-integrity.py` + `freeze-wave3-forward.py verify` trước và sau |
| N2 | `build.ps1` chép toàn bộ `mql5/` và biên dịch vào MT5 chính | Có thể đổi file đang chạy | Bản build riêng ở thư mục làm việc, **dừng ngay** nếu đích là MT5 chính |
| N3 | Bộ bọc bỏ qua giỏ mô phỏng khi chọn tín hiệu | Tập lệnh S1 khác | Giữ đúng cách chạy ở mục 3; so từng tín hiệu |
| N4 | Dữ liệu khác: seed, cache nến M1, thứ tự tick | Chỉ báo bộ lọc M4 lệch (Bollinger tính từ đầu seed), tín hiệu lệch | Dùng đúng `seed_m1.bin`; xem N15 |
| N5 | Khóa toàn máy `XAUUSDm.owner` | Bên mở sau không khởi động được | `global_owner=false` + khóa riêng (luật 5.4.3). File lỗi `Wave3\observer_errors.csv` bị ghi cứng trong file khóa nên EA mới vẫn ghi chung; không gây chặn, chỉ lẫn dòng lỗi. Khi đọc phải lọc theo giờ |
| N6 | S2/S3 dùng chung giỏ với S1 | S1 bị bỏ lệnh vì S2/S3 | Giỏ ảo riêng; giai đoạn 1 không có lệnh thật |
| N7 | S2/S3 mở vị thế vàng thật cùng tài khoản | Đối chiếu S1 chặn vĩnh viễn (`FOREIGN_OR_MULTIPLE_POSITIONS`, `BROKER_POSITION_WITHOUT_LOCAL_STATE`) | Cấm tới mốc M8; khi đó dùng tài khoản riêng hoặc bản đối chiếu mới |
| N8 | "Tiện tay" sửa lỗi nhỏ trong lõi (vd. chặn nến M1 đến trễ) | Đổi hành vi S1 | Chỉ ghi lại. Muốn sửa phải là bản S1 mới, có duyệt riêng |
| N9 | Tổng quát hóa `Risk/Reconcile/Manager` tại chỗ | Luật 70/30, 24h, runner của S1 bị đổi | Làm bản mới ở file mới; chứng minh giống hệt trong máy thử trước khi thay |
| N10 | Chạy công cụ kiểm hiện có | `run-script.ps1`, `run-tester.ps1` tắt MT5 chính; `test-wave3-demo.ps1` còn gắn lại observer với giao dịch tự động TẮT → DEMO-3 bị gỡ | Mốc M1–M8 **cấm**: `run-script.ps1`, `run-tester.ps1`, `test-wave3-demo.ps1`, `start-wave3-forward.ps1`, `test-wave3-demo-live.ps1`, `probe-wave3-demo.ps1`. Chỉ dùng công cụ mới chạy trên MT5 riêng (`/portable`, từ chối nếu trỏ vào MT5 chính), làm theo mẫu `local/wave3-demo-55/workspace/scripts/run-wave3-isolated.ps1` |
| N11 | Chạy `Wave3DemoLiveCase` trên XAUUSDm | Lệnh thật cùng magic 520301 làm DEMO-3 bị chặn | Không chạy trên vàng |
| N12 | Lẫn nền so sánh: "mô phỏng" hay "thực thi" | Kết luận sai về "giống nhau" | Báo 2 loại so khớp riêng (Q2) |
| N13 | Tưởng MT5 riêng là đã tách hết | Ghi nhầm vào thư mục DEMO-3 | Luật 5.4.4 |
| N14 | **Mở/đọc file đang chạy của DEMO-3** (`demo_health.json`, `execution_state.json`, `bars_m1.bin`) đúng lúc DEMO-3 ghi đè | Nhiều khả năng DEMO-3 ghi lỗi → chuyển "không khỏe" và **không tự hồi** tới khi khởi động lại. Giả thuyết, chưa kiểm | EA giả lập không mở thư mục DEMO-3. Công cụ so chỉ đọc bản sao chép lúc thị trường đóng. Kiểm giả thuyết trên MT5 riêng; nếu đúng thì đưa vào mục 9 (kể cả với công cụ theo dõi hiện có) |
| N15 | S1 giả lập khởi động riêng | Lệch DEMO-3 dù mã giống hệt: mốc bắt đầu khác, giỏ rỗng sau làm nóng, nến/tick riêng | Khởi tạo S1 giả lập từ **bản sao** thư mục mô phỏng của DEMO-3, chép lúc thị trường đóng (cuối tuần). Chỉ chép `state.json` + `bars_m1.bin` + `quotes.bin`, không chép CSV. Chỗ lệch chia 2 loại: "do dữ liệu" và "do mã" |
| N16 | Mã giống từng byte nhưng biên dịch ra hành vi khác (macro trước include, trùng tên chặn include) | So "cũ với mới" thành so bản chép với chính nó | Luật 5.4.7; cùng một MetaEditor, cùng MT5 riêng. Kiểm toàn vẹn gồm cả EX5, file cấu hình, biên nhận khôi phục, seed |
| N17 | Đổi DEMO-3 → DEMO-4 khi còn vị thế/ý định treo/giỏ mô phỏng đang mở | Đối chiếu chặn vĩnh viễn hoặc không khởi động được | Chỉ đổi khi phẳng hoàn toàn và đã qua thời điểm giải phóng giỏ, làm cuối tuần; diễn tập quay lại DEMO-3 trước |

### 8.2 Cách chứng minh "trước = sau" cho S1

Mọi số mốc phải **chạy lại** bằng `Wave3DemoExecutor` 1.02 trên **cùng MT5 riêng, cùng đợt** với bản mới. Không so với số của vòng trước.

1. **Lõi tín hiệu + mô phỏng:**
   - toàn lịch sử nến M1: 24.304 tín hiệu / 685 giỏ / 2.389 sự kiện;
   - tick thật 2026: 4.773 tín hiệu / 140 giỏ / 511 sự kiện;
   - đoạn máy thử 04–23/01/2026: 378 tín hiệu / 10 giỏ / 39 sự kiện; file tín hiệu 719 dòng.

   Phần này chỉ kiểm lại lõi đã khóa, **chưa phải bằng chứng cho bộ bọc**.

   **1b. So khớp ở mức bộ bọc** (cổng bắt buộc của mốc M2):
   - (a) Chạy EA giả lập (chỉ S1) và `Wave3DemoExecutor` 1.02 ở chế độ chỉ quan sát trong cùng máy thử riêng, cùng đoạn 04–23/01/2026. Nhật ký tín hiệu/sự kiện/giỏ phải giống từng dòng, dấu vân tay trạng thái cuối phải giống.
   - (b) Hủy và dựng lại giữa chừng 4 lần, như bài khởi động lại hiện có: trước = sau.
   - (c) Bộ ca lỗi chỉ có khi chạy thật:
     - tick cùng mili-giây chia qua 2 lần xử lý;
     - phút có nến mà không có tick;
     - sàn chỉ trả nến đang chạy;
     - tick Ask < Bid;
     - tick trước mốc bắt đầu;
     - nến lùi thời gian;
     - lỗi đọc tick/nến.

     Bơm cùng chuỗi vào bản cũ và bản mới, rồi so.
2. **Phát lại dữ liệu thật của DEMO-3** (bản sao, N15): sự kiện mô phỏng giống DEMO-3 từng trường. "S1 thật" lấy thẳng từ nhật ký gửi lệnh của DEMO-3, không mô phỏng lại.
3. **Thực thi** (từ mốc M7):
   - Kết quả lệnh của đoạn máy thử 10/10 giống DEMO-3.
   - 115/34/10 ca kiểm cũ được **ánh xạ 1:1** sang ca mới (cùng đầu vào, cùng kỳ vọng).
   - Thêm bài so song song: lớp cũ và lớp mới nhận cùng ảnh chụp sàn giả và cùng chuỗi tick, so từng bước chuyển trạng thái.
   - Chạy trễ 100/250/500 ms, trượt giá, mất mạng.
   - 10 ca kiểm trực tiếp mà điều kiện bật demo đòi, chạy trên BTC ở MT5 riêng.
4. **Không nhìn trước:** chạy lại kiểm cắt dữ liệu MQL và Python.
5. **Toàn vẹn:** khóa DEMO-3 + khóa FWD-2 + EX5 + cấu hình + biên nhận + seed + 3 file Python, tất cả không đổi.

Lệch bất kỳ trường nào phải giải thích được. Không giải thích được thì **không ghép**.

---

## 9. Lỗi đã biết trong lớp gửi lệnh của S1 (không sửa ở mốc M0)

Đã kiểm chéo với mã. Mỗi lỗi chỉ sửa ở **một bản S1 mới, có duyệt riêng**, không trộn với việc làm 3 chiến lược.

| Mức | Lỗi | Chỗ |
|---|---|---|
| **Cao** | Bot gửi lệnh mà sàn không trả lời rõ (vd. mất mạng đúng lúc gửi), trong khi thật ra sàn chưa làm lệnh đó. Bot sẽ **chờ mãi, không tự gỡ**. Trong lúc chờ: không chốt 70%, không dời dừng lỗ, không đóng khi hết 24 giờ; vị thế chỉ còn dừng lỗ đặt sẵn trên sàn bảo vệ. Nếu đó là lệnh vào thì S1 bị khóa, không vào lệnh mới cho tới khi có người gỡ | `Manager.mqh` 93, 202, 248; `Reconcile.mqh` 29, 51, 58, 79 |
| Trung bình | Đóng lệnh thất bại 3 lần (kể cả bị từ chối vì "thị trường đóng") thì bot **bỏ luôn** việc đóng do hết hạn và đóng khẩn cấp. Khóa này không tự gỡ, kể cả khi vị thế đã đóng | `Manager.mqh` 184, 263 |
| Trung bình | Sau khi dữ liệu bị chậm, lệnh thật có thể gửi trễ so với lúc mô phỏng quyết định; không có giới hạn độ trễ | `Runtime.mqh` 168–180 |
| Trung bình | Lệnh thật chỉ được vào khi giỏ mô phỏng vào. Nếu lệnh thật bị bỏ (vd. thiếu khối lượng như mục 1), giỏ mô phỏng vẫn chặn các tín hiệu sau. Báo cáo 54 §3 đã nêu, đang chờ anh/chị quyết (Q16) | `Engine.mqh` 54; `Runtime.mqh` 47, 178 |
| Thấp (hiếm, nhưng nặng) | Đang chờ sàn xác nhận chốt/đóng mà sàn **còn hiện lệnh chờ XAU quá 3 giây** → khóa `PENDING_ORDER_RECONCILIATION`. Khóa này không tự gỡ dù sàn đã xong, nên S1 bị chặn vào lệnh mới. Các khóa "chờ xác nhận" thông thường thì **tự gỡ** khi sàn xác nhận | `Manager.mqh` 93, 117–119; `Reconcile.mqh` 10 |
| Thấp | Probe: khi đọc sàn thất bại vẫn in số 0, dễ hiểu nhầm là "không có vị thế". Bản quay về DEMO-2 vẫn còn lỗi biến chưa khởi tạo. `test-wave3-demo-live.ps1` không kiểm `snapshot_ok`. Probe nằm trong cổng bật DEMO-3, nên sửa là một vòng bảo trì riêng có hẹn khởi động lại | `Wave3DemoLiveProbe.mq5` 12–29 |
| Cần kiểm | Đọc file đang chạy của DEMO-3 có thể làm DEMO-3 ghi lỗi và "không khỏe" luôn (N14) | `Health.mqh` 21; `Store.mqh` 82; `Runtime.mqh` 90 |

---

## 10. Lỗi nhìn trước tương lai nguy hiểm nhất của dự án cũ → luật cho S2/S3

Nguồn: `BotTradeEA-docs-archive-20261002/research/36-r411-oracle-lookahead-audit.md` (mã C01–C05) và `docs/RESEARCH_LESSONS.md` §2.

1. Dùng giá cuối của **nến khung lớn đang chạy** để quyết vùng mới/cũ và đổi vai (C01). Đây là lỗi làm hỏng toàn bộ kết quả R411.
2. Ghi `known_at` bằng **giờ mở nến** thay vì giờ đóng nến (C02).
3. Vùng gộp cụm phụ thuộc đỉnh/đáy **tương lai** (C03).
4. Cản phía trước dùng nến khung lớn đang chạy (C04).
5. ATR của **nến chưa đóng** dùng cho dừng lỗ (C05).
6. Spread lấy **lớn nhất của cả nến**, gồm cả phần sau thời điểm quyết định.
7. DCA kiểm "lệnh mẹ còn sống" bằng dữ liệu sau thời điểm thêm lệnh.
8. Cửa sổ rủi ro chứa kết quả của chính setup đang xét.
9. Đỉnh/đáy trong cùng nến xử lý theo thứ tự cố định thay vì xem nến M1/tick.
10. Dùng **kết quả sau T** làm bộ lọc ("đã xuyên qua", "nến H1 không đóng qua").
11. Bài kiểm cắt dữ liệu báo lỗi mà vẫn thoát "thành công".
12. Với S1: bản lịch sử M1 dùng spread cả phút tại đầu phút. Đây là xấp xỉ đã ghi rõ, chỉ ở phần nghiên cứu, không có trong đường chạy thật.

**Luật cho S2/S3:** toàn bộ MASTER_SPEC 3 chiến lược §16 (lỗi chặn) + RESEARCH_LESSONS §2, và cụ thể:

- **Trạng thái thị trường:** chỉ trạng thái **đã xác nhận**, có thời điểm xác nhận ≤ T, mới được dùng để chặn hoặc cho phép. Trạng thái ứng viên chỉ ghi log. Báo cáo gán lệnh theo trạng thái **lúc vào**, không theo nhãn gán sau.
- **Phân vị / ATR / ADX / EMA:** chỉ dùng nến đã đóng ≤ T. Cửa sổ chưa đủ dài → UNKNOWN (không giao dịch). Ngưỡng phân vị là phân vị lăn của quá khứ, không lấy từ toàn lịch sử.
- **Vùng / cản:** mọi thuộc tính (biên, độ dày, số lần chạm, mới/đã dùng/đổi vai, đã bị phá) là giá trị **tại T**. Cấm lọc "vùng còn hiệu lực" bằng trạng thái cuối. Gộp cụm không được dời biên của vùng đã công bố trước T.
- **Mẫu nến / bối cảnh:** đoạn bối cảnh chỉ gồm nến đã đóng ≤ nến cuối của mẫu. `known_at` = giờ mở + độ dài nến của **nến cuối**. Mẫu khung H1/M15 chỉ biết khi nến đó đóng. Mẫu nhiều nến chỉ biết khi nến cuối đóng.
- **Nến cuối phiên:** chỉ "biết" ở báo giá đầu phiên sau. Khóa trước độ trễ tối đa từ `known_at` tới lúc vào; quá hạn thì bỏ, mã STALE, báo riêng.
- **Spread để quyết định:** lấy Bid/Ask tại T. Lịch sử M1 không có tick thì ghi SPREAD_PROXY, không dùng spread cả phút để lọc tín hiệu.
- **ATR làm đệm dừng lỗ:** ATR của nến đã đóng cuối cùng.
- **Hai sự kiện cùng một nến** mà thứ tự quyết định kết quả (chạm vùng / phá vùng; đỉnh mới / phá mốc bảo vệ; dừng / chốt): xét bằng nến M1/tick. Không đủ dữ liệu → AMBIGUOUS.
- **Lệnh chờ** (nếu SPEC chọn):
  - MUA kích hoạt khi Ask ≥ mức, BÁN khi Bid ≤ mức;
  - khớp tại giá của báo giá kích hoạt (nhảy giá thì giá xấu hơn) + trượt stress;
  - khóa trước hạn lệnh chờ và luật hủy khi mẫu bị vô hiệu.

  Lịch sử 2023–2025 không có tick, nên mọi lần khớp lệnh chờ trong giai đoạn đó ghi AMBIGUOUS_FILL. Mẫu lịch sử dùng được gần như chỉ còn 9 tháng năm 2026.
- **Cửa sổ rủi ro / cầu dao / rủi ro thích nghi:** chỉ dùng lệnh đã đóng trước T, không dùng kết quả của chính setup.
- **DCA:** mọi điều kiện thêm lệnh kiểm bằng dữ liệu ≤ giờ thêm.
- **Nhóm đối chứng:**
  1. dùng đúng bộ vào lệnh/dừng/chốt/quản lý/spread như lệnh thật;
  2. điều kiện ghép (giờ, ATR) tính bằng dữ liệu đã biết tại thời điểm đối chứng;
  3. nằm cùng phần dữ liệu, không vượt qua mốc khóa;
  4. không loại đối chứng dựa trên điều xảy ra sau lúc vào;
  5. bộ số ngẫu nhiên khóa trước, chạy ít nhất 5 bộ số, báo cả dải;
  6. trong giả lập forward, lịch đối chứng sinh trước từ bộ số đã khóa.
- **Nhật ký:** mọi ý định giả lập phải ghi **trước** khi biết kết quả.
- **Bài kiểm:** có lỗi hoặc so 0 dòng thì phải thoát với mã lỗi và tính FAIL.

---

## 11. Kế hoạch mốc M1 → M8

Sau mỗi mốc tôi gửi báo cáo ngắn: đã làm gì, PASS/FAIL, lỗi, có nhìn trước không, việc tiếp theo. **Anh/chị duyệt mới sang mốc sau.**

| Mốc | Làm gì | Không làm | Điều kiện qua |
|---|---|---|---|
| **M1 — Hợp đồng chung** | Dựng thư mục làm việc + MT5 riêng + công cụ chạy kiểm riêng + build có chặn MT5 chính. `Multi/Types.mqh`: mã chiến lược `S1_WAVE3_FROZEN` / `S2_WAVE3_NEXT` / `S3_CANDLE_VIDEO`, ý định giao dịch (SPEC §5), giỏ ảo, mã lý do, kiểm `known_at ≤ lúc quyết định` → `BLOCK_LOOKAHEAD`, luồng "đỉnh/đáy đã xác nhận" cho S1, `setup_id = 'S1\|' + mã tín hiệu`. `MultiSelfTest.mq5`. Kiểm tĩnh không có đường gửi lệnh / không martingale / không trùng tên chặn include. `check-s1-integrity.py` | Không đụng file khóa; không chạy EA mới trên MT5 chính | Biên dịch 0 lỗi 0 cảnh báo; tự kiểm đạt; kiểm toàn vẹn S1 (mục 8.2 phần 5) đạt trước và sau; DEMO-3 vẫn khỏe |
| **M2 — Bọc S1** | Bộ bọc S1 (phương án A hoặc B, mục 5.3), nhật ký chung, EA giả lập (chỉ S1), công cụ so. Khởi tạo từ bản sao dữ liệu DEMO-3 chép cuối tuần (N15) | Không gửi lệnh; không thay EA đang chạy | Đạt mục 8.2 phần 1, **1b**, 2, 4, 5 |
| **M3 — S2 giả lập** | (1) Viết **file khóa định nghĩa S2 v1**, anh/chị duyệt **trước khi mở bất kỳ kết quả nào** (mục 11.1). Gồm: khung trạng thái thị trường, số nến xác nhận, cửa sổ phân vị, định nghĩa sóng/cản/khoảng trống/chất lượng điểm vào, ít nhất một kiểu chốt theo cấu trúc + runner, H70 chỉ là mốc so. (2) Chạy lịch sử **một lần** cho bản chính; các biến thể phụ (trạng thái thị trường / SNR-cản / biến động) chỉ để mô tả. (3) Viết bản MQL + so Python↔MQL | Bản đầu chưa vào lệnh khi đi ngang; không DCA; không dùng lại cách vào lệnh của R411 | Bộ kiểm không nhìn trước đạt; khớp Python↔MQL; báo đủ bộ số 11.3; độ bền tham số 11.4; báo trung thực, kể cả âm |
| **Bước riêng — SPEC cách 3** | Bóc toàn bộ setup trong video mô hình nến thành bản luật (mục 12). Chỗ video không nói ghi **CHƯA CHỐT**. Phương án cho chỗ CHƯA CHỐT gửi anh/chị chọn **không kèm bất kỳ số lời/lỗ nào** | Không viết mã | **Anh/chị duyệt SPEC** |
| **M4 — S3 giả lập** | `StrategyS3/*` theo SPEC đã duyệt; dữ liệu dựng sẵn để kiểm từng mẫu MUA/BÁN; nhóm đối chứng; file khóa định nghĩa trước khi xem kết quả | Không thêm mẫu ngoài SPEC; không dùng luật/kết quả lab cũ | Bộ kiểm đạt. Kiểm tay: chọn mẫu ngẫu nhiên theo bộ số khóa trước; ảnh cắt tại `known_at`, không hiện phần sau; chỉ chấm "khớp/không khớp SPEC". Mọi sửa hình học xong trước khi mở kết quả và tính là phiên bản mới |
| **M5 — Chạy song song** | Bộ định tuyến + bộ phân xử (chỉ ghi nhãn). EA giả lập chạy S1+S2+S3 trên MT5 riêng bằng tick thật | DEMO-3 vẫn là nơi duy nhất gửi lệnh | Chạy ổn, nhật ký đủ, khởi động lại không mất/không trùng |
| **M6 — So sánh** | Báo cáo S1/S2/S3, MUA/BÁN, theo trạng thái thị trường, theo mẫu nến. S2 so cặp với S1 cùng kỳ. So S1 giả lập với S1 thật của DEMO-3 (lệch do dữ liệu / do mã). Đủ 25 lệnh giả lập: chỉ kiểm bot chạy đúng. Đủ 50: xem ổn định. Đủ 100: mới bắt đầu xem lời/lỗ, **chưa phải kết luận** (11.2) | Không đổi ngưỡng theo vài lệnh | Báo cáo tái lập được, đủ bộ số 11.3 |
| **M7 — Stress** | (1) Theo đúng định nghĩa của anh/chị, cho **cả S1/S2/S3**: spread ×1,5 và ×2, trượt giá, trễ 100/250/500 ms (và 1–5 giây sau khi đóng nến cho S3), khởi động lại, mất kết nối, đối chiếu; chạy lại bộ kiểm không nhìn trước. (2) **Phần tôi đề xuất thêm (cần duyệt):** tổng quát hóa Wave3Demo thành lớp gửi lệnh chung (file mới) có mã chiến lược/mã giỏ/bảng quyền; S1 qua lớp mới phải đạt mục 8.2 phần 3. Các lỗi ở mục 9 sửa riêng từng cái, có duyệt | Không thay DEMO-3 khi chưa duyệt | Giống hệt DEMO-3 ở mọi ca, hoặc lệch đã giải thích và được duyệt |
| **M8 — Cho phép gửi lệnh** | Chỉ khi S2 hoặc S3 đạt luật bằng chứng 11.2. Cho riêng S2 hoặc riêng S3 gửi lệnh trên demo (nên dùng tài khoản demo khác); mỗi cách có mã nhận diện lệnh (magic) riêng; rủi ro do anh/chị chốt. DEMO-4 thay DEMO-3 chỉ khi anh/chị duyệt; đổi lúc phẳng hoàn toàn (N17); giữ DEMO-3 để quay lại. Chế độ để bot tự chọn chiến lược (AUTO_ROUTER) làm sau cùng | Không bật tiền thật | Kết quả tốt trên dữ liệu chưa dùng để xây luật **và** đủ lệnh forward theo 11.2, tách MUA/BÁN |

### 11.1 Khóa trước và sổ ghi lần thử (áp dụng mốc M3, bước SPEC cách 3, M4, M6)

1. **Trước khi mở bất kỳ số lời/lỗ nào**, ghi file khóa `docs/research/NN-<tên>-lock.json` kèm mã băm. File gồm:
   - luật và mọi tham số;
   - khoảng dữ liệu;
   - **một** biến thể chính và danh sách biến thể phụ (chỉ để mô tả);
   - chỉ số chính;
   - tiêu chí ĐẠT/KHÔNG ĐẠT;
   - số lần thử đã dùng.
2. **Sổ ghi lần thử** `docs/research/TRIAL_LEDGER.md`:
   - Mỗi biến thể được mở kết quả trên vàng 2023–2026 tính là 1 lần thử.
   - Ghi cả các lần thử cũ trên cùng dữ liệu: Wave3 vòng 43–49 (gồm DCA, cản và biến động ở vòng 46), R411 vòng 37–41, PhanUngLab 315 ô, BotScalpPhanUng 8 chế độ.
   - S2/S3 **không bắt đầu đếm từ 0**.
3. **S3:** mỗi mẫu chốt trước đúng 1 kiểu dừng + 1 kiểu chốt làm biến thể chính. Các bảng so khác chỉ để mô tả, không được chọn ô đẹp nhất làm luật.
4. **S2:** chỉ đo **một** bản S2 v1 trên lịch sử. Cản và biến động đã được xem trên đúng 685 lệnh này ở vòng 46, nên kết quả lịch sử của S2 **không phải bằng chứng**. Nếu v1 không đạt: không chỉnh rồi chạy lại trên cùng lịch sử. Bản v2 phải khóa mới và đi thẳng vào giả lập forward.
5. **Tiêu chí ĐẠT lịch sử** phải chặt vì đã thử nhiều lần:
   - cận dưới khoảng tin cậy 95% (lấy mẫu lại theo ngày) > 0 sau chi phí;
   - cùng dấu ít nhất 3/4 năm;
   - MUA và BÁN báo riêng;
   - hiệu chỉnh theo số lần thử trong sổ.

   Không đạt thì ghi là **KHÁM PHÁ**, không phải bằng chứng.

### 11.2 Luật bằng chứng forward (khóa trước mốc M5, Q11)

- Mốc bắt đầu forward của mỗi chiến lược = lúc ghi mã băm khóa định nghĩa của phiên bản đó. Dữ liệu trước mốc này (kể cả 30/09–04/10) không tính.
- Đơn vị đếm = **lệnh giả lập đã đóng** của giỏ ảo riêng, tách MUA/BÁN. Đổi bất kỳ luật hay tham số nào = phiên bản mới, bộ đếm về 0.
- 25/50/100 chỉ là mốc kiểm kỹ thuật và ổn định. Độ lệch kết quả của S1 khoảng 1,3R mỗi lệnh, nên ở 100 lệnh sai số còn khoảng ±0,13R, **lớn hơn cả lợi thế lịch sử của S1 (+0,125R)**.
- Điều kiện tối thiểu để xét mốc M8:
  - khoảng **300 lệnh** mỗi chiến lược (khoảng 120 cho riêng MUA nếu lợi thế cỡ +0,2R);
  - **và** cận dưới khoảng tin cậy 90% của R/lệnh sau chi phí > 0;
  - báo riêng MUA/BÁN.
- S2 phải so cặp với S1 cùng kỳ: nhóm lệnh S2 **loại bỏ** phải tệ hơn nhóm S2 **giữ lại**. Chỉ "S2 dương" là chưa đủ.
- **Báo trước:** S1 có khoảng 15 lệnh/tháng, nên đủ mức này cần khoảng **1,5–2 năm** giả lập forward. S2 là tập con nên còn lâu hơn.

### 11.3 Bộ kiểm chứng và số đo bắt buộc (mọi báo cáo S1/S2/S3)

- **Kiểm chứng:**
  - toàn lịch sử; theo năm và theo quý; MUA/BÁN riêng; theo chiến lược;
  - ngoài mẫu (ngày chia khóa trước);
  - đi tiếp theo thời gian (walk-forward): luật đã khóa nên ở đây là R/lệnh theo từng quý và cửa sổ lăn 6 tháng, báo % cửa sổ dương;
  - stress spread ×1,5 và ×2; trễ 100/250/500 ms; trượt giá; báo riêng lệnh vào lúc đổi phiên và giờ tin;
  - xê dịch tham số (11.4); kiểm cắt dữ liệu; kiểm bằng tick thật (chỉ có từ 2026);
  - Monte Carlo: lấy mẫu lại theo khối ngày 10.000 lần → phân phối sụt vốn và chuỗi thua, báo mức 95%;
  - kiểm chéo tài sản: chạy nguyên luật trên tài sản khác, không chuyển giao được thì cảnh báo quá khớp.
- **Số đo:** số lệnh; R/lệnh; tổng R; sụt vốn lớn nhất (R); tỷ lệ thắng; lời trung bình; lỗ trung bình; hệ số lợi nhuận (PF); chuỗi thua dài nhất; lệnh xấu nhất; MFE/MAE; số lệnh thiếu tick (MISSING) và mơ hồ (AMBIGUOUS); số tín hiệu bị bỏ (khối lượng/70-30, spread, trùng); kết quả nhóm đối chứng.
- **Lệnh AMBIGUOUS không bị bỏ khỏi thống kê:** số chính tính theo cách xấu (coi như chạm dừng trước), báo thêm cách tốt.

### 11.4 Độ bền tham số ("không có con số thần")

- Mỗi tham số số (số nến xác nhận, cửa sổ phân vị, tỷ lệ râu/thân, đệm dừng, ngưỡng cản theo R, hết hạn…) có:
  - giá trị chính chọn trước bằng lý do (video hoặc khái niệm), là số tròn;
  - lưới xê dịch khóa trước: ×0,8 / ×0,9 / ×1,1 / ×1,2, hoặc ±1 bước với số nguyên.
- Báo toàn bộ lưới, MUA/BÁN riêng, theo năm.
- **ĐẠT** khi ≥ 80% ô lân cận cùng dấu với ô chính **và** ô chính không phải đỉnh đơn lẻ.
- Không được dời giá trị chính sang ô đẹp nhất sau khi xem lưới. Muốn dời = phiên bản mới, +1 lần thử, bộ đếm forward về 0.

---

## 12. Bước riêng: SPEC cách 3 từ video (trước mốc M4)

- **Nguồn duy nhất:** `docs/video/Download (1).mp4` (108 giây, video dạy mô hình nến trên biểu đồ vàng).
- **Không dùng:**
  - `docs/video/Download (2).mp4`: video quảng cáo EA có lưới / "DCA thông minh" kèm gấp lot nhẹ và lệnh khóa;
  - các clip bot lưới cũ trong `BotTradeEA-docs-archive-20261002/video/`.

  Các nguồn này **không thuộc cách 3** và không được đưa vào hệ thống (anh/chị xác nhận ở Q0).
- Nội dung video chỉ được chốt khi làm SPEC. Mỗi ý sẽ ghi kèm phút/giây trong video để anh/chị kiểm.

Bản SPEC sẽ theo đúng thứ tự anh/chị yêu cầu, cho **từng** setup/mẫu nến:

| Mục | Nội dung |
|---|---|
| Danh sách setup | Liệt kê **tất cả** mẫu/setup trong video, mỗi mẫu một mã (V1, V2…) kèm giây trong video. Mẫu chỉ được nhắc qua thì ghi "chỉ nhắc — CHƯA CHỐT có giao dịch hay không" |
| Video nói gì | Ý chính (không chép nguyên văn), khung hình minh họa |
| Điều kiện hình học | Chỉ ghi số khi video nói; không có thì **CHƯA CHỐT** + phương án để anh/chị chọn (không kèm kết quả lời/lỗ) |
| Bối cảnh | Vd. "sau một đoạn giảm" — cách đo bằng dữ liệu đã đóng |
| Vị trí xuất hiện | Video có/không nhắc vùng |
| Khung thời gian | Khung nhận mẫu, khung vào lệnh. Video không nói → CHƯA CHỐT |
| Thời điểm biết (`known_at`) / lúc quyết định | Cho từng mẫu (mục 10) |
| Xác nhận | Vd. nến đóng; phá đỉnh/đáy nến mẹ… |
| Điểm vào | **CHƯA CHỐT:** (a) vào khi nến xác nhận đóng; (b) lệnh chờ phá đỉnh/đáy. Anh/chị chọn |
| Vô hiệu | Mẫu hỏng trước khi vào khi nào (vd. giá vượt cực trị mẫu trước lúc xác nhận). Video không nói → CHƯA CHỐT |
| Dừng lỗ | Video không nói → CHƯA CHỐT |
| Chốt lời | Video không nói → **CHƯA CHỐT**. 1R / 1,5R / 2R chỉ là thước đo so sánh nếu anh/chị cho phép, không phải luật |
| Hết hạn | Mẫu còn hiệu lực bao nhiêu nến. Video không nói → CHƯA CHỐT |
| Khi nào bỏ | Tách riêng điều video nói với luật an toàn chung (thiếu tick, MUA+BÁN cùng lúc, spread cao) |
| Quản lý lệnh | Video không nói → CHƯA CHỐT |
| Nhóm đối chứng | Mẫu không có bối cảnh; bối cảnh không có mẫu; thời điểm ngẫu nhiên; đảo chiều |

---

## 13. Câu hỏi cần anh/chị quyết

**Cần trước mốc M1:**

- **Q0.** Video mô hình nến đúng là `docs/video/Download (1).mp4`? `Download (2).mp4` loại hẳn khỏi hệ thống?
- **Q1. Tài liệu nào là luật?**
  - `BOTVANG_3_STRATEGY_MASTER_SPEC` tự xếp mình cao nhất, nhưng `AGENTS.md` / `CLAUDE.md` / `CODEX_HANDOFF.md` chưa nhắc tới nó.
  - `WAVE3_MASTER_SPEC` §11 cấm nến pin bar, Setup 2 và DCA.
  - **Lưu ý:** MASTER_SPEC §8 (S3) đang dựa trên R1–R4 của lab cũ, 5 kiểu nhấn chìm 411, vùng FVG/OB/SNR, chốt H70 và lọc trạng thái thị trường của S2. Như vậy là trái với yêu cầu mới của anh/chị. §2.1–2.2 còn ghi DEMO-2.
  - **Đề xuất:** SPEC 3 chiến lược là luật kiến trúc. WAVE3_MASTER_SPEC chỉ là luật của S1. `docs/S3_CANDLE_VIDEO_SPEC.md` (sau khi duyệt) thay toàn bộ §8. §2.1–2.2 sửa thành DEMO-3. Cập nhật `AGENTS.md` / `CLAUDE.md`. Tôi chưa sửa file nào cho tới khi anh/chị đồng ý.
- **Q2. Mốc so cho S1:** so theo mô phỏng (Python/observer), hay theo hành vi thực thi DEMO-3 (khớp thật, 5 lệnh/ngày, bỏ khi không chia được 70/30)?
  - Đề xuất: **cả hai, báo riêng**.
- **Q3.** Đồng ý làm ở thư mục làm việc riêng + MT5 riêng, cấm các công cụ ở N10, không biên dịch vào MT5 chính?
- **Q4.** Mỗi cách một giỏ ảo riêng để đo độc lập, cộng thêm báo cáo phụ "nếu dùng 1 giỏ chung"?
  - Đề xuất: **có**.
- **Q5.** S2 dùng bản lõi Wave3 riêng (lấy ứng viên sóng 3 trước luật 1 giỏ của S1) và có giỏ riêng?
  - Đề xuất: **có**. Như vậy S2 có thể lấy cơ hội mà S1 bỏ vì đang bận.
- **Q6. Git:** mã bot đang chạy chưa nằm trong Git. Anh/chị muốn commit 25 + 3 file khóa, hay sao lưu ra ngoài máy? Tôi sẽ không tự commit.
- **Q7.** Đồng ý chạy 2 EA ở mốc M1–M6 (DEMO-3 vẫn gửi lệnh S1, EA giả lập mới không gửi lệnh), chỉ ghép thành 1 EA ở mốc M7–M8?

**Cần trước mốc M3 (S2):**

- **Q8. Dùng lại mã SNR của R411?**
  - `CODEX_HANDOFF` cấm dùng mã R411 làm nền; SPEC 3 chiến lược cho phép dùng detector.
  - Đề xuất: cho dùng `R411SnR/R411Zones` như **thư viện đo vùng** (sau khi sửa lỗi loại vùng GAP), không dùng cách vào lệnh R411. Tính là một lần thử mới.
- **Q9.** Khung trạng thái thị trường (M15 hay H1), số nến xác nhận (2 hay 3), cửa sổ phân vị. Phải khóa trước khi xem kết quả.
- **Q10. Luật cản:** anh/chị muốn S2 không MUA sát kháng cự / không BÁN sát hỗ trợ, nhưng báo cáo 46 đo thấy luật "cản dưới 1R thì bỏ" không được dữ liệu ủng hộ.
  - Đề xuất: đưa vào S2 v1 như một biến thể có khóa định nghĩa, không bật mặc định.
- **Q11.** Đồng ý luật bằng chứng forward ở mục 11.2? Đơn vị đếm là lệnh giả lập đã đóng, không cộng dồn qua phiên bản, cần khoảng 300 lệnh, nghĩa là cần nhiều thời gian.

**Cần trước mốc M8:**

- **Q12.** Rủi ro %, số lệnh tối đa/ngày, giới hạn lỗ ngày cho S2/S3; giới hạn chung hay theo từng cách?
- **Q13.** S2/S3 giao dịch thật trên tài khoản demo riêng (đề xuất), hay cùng tài khoản với bản đối chiếu mới?

**Vận hành:**

- **Q14.** Nạp thêm tiền ảo vào demo để S1 có lệnh thật (mục 1)?
- **Q15.** Có muốn tôi kiểm giả thuyết N14 (đọc file đang chạy làm DEMO-3 "không khỏe") trên MT5 riêng?
- **Q16.** Luật "lệnh thật chỉ vào khi giỏ mô phỏng vào" (báo cáo 54 §3): giữ nguyên hay đổi? Nếu đổi thì đó là bản S1 mới.

---

### Phụ lục — nguồn bằng chứng

- **Đọc trực tiếp:**
  - `Wave3DemoExecutor.mq5`;
  - `Wave3/Engine.mqh`, `Wave3/Management.mqh`, `Wave3/Types.mqh`;
  - `Wave3Demo/Runtime.mqh`, `Wave3Demo/Risk.mqh`, `Wave3Demo/Reconcile.mqh`, `Wave3Demo/Manager.mqh`, `Wave3Demo/Types.mqh`, `Wave3Demo/Broker.mqh`, `Wave3Demo/Store.mqh`;
  - `scripts/build.ps1`, `scripts/freeze-wave3-forward.py`.
- **Kiểm toán chỉ đọc:** tôi chia việc đọc thành 9 phần, mỗi phần có một lượt đọc khác kiểm lại. Sau đó 5 lượt soát độc lập kiểm tra bản nháp báo cáo này (đúng với mã, an toàn cho S1, đủ yêu cầu, không nhìn trước, dễ đọc). Mọi lỗi ở mục 9 đều đã đối chiếu với mã.
- **Số liệu tài khoản:** `btc56_v1/plan_sell.json` (ngân sách 25,74), `preflight56_xau/preflight.json` (bước lot 0,01), `local/wave3-clean-20261002-final/{tick_results,signals,m1_results}.csv` (khoảng dừng lỗ; độ lệch 1,30R; 685 lệnh trong 45 tháng).
- **Trạng thái MT5:** đọc từ `Common/Files/Wave3/demo/*/demo_health.json`, `demo_metadata.json` (chỉ đọc).
- **Video:** đã nghe lại, chép lời và xem khung hình 2 giây/lần. Chi tiết dành cho bước SPEC cách 3.
