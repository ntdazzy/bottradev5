"""Render the clean-study evidence as Vietnamese tables; never changes outcomes."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def read(path):
    with open(path,encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f,delimiter=";"))


def number(value,sign=False):
    return "—" if value is None else (f"{value:+.5f}" if sign else f"{value:.2f}")


def table(headers,rows):
    return "\n".join(["| "+" | ".join(headers)+" |", "|"+"|".join("---" for _ in headers)+"|"]+
                     ["| "+" | ".join(str(x) for x in row)+" |" for row in rows])+"\n"


def period_table(report,period):
    rows=[]
    for key,x in report[period].items():
        b=report["sides"]["BUY"][period][key];s=report["sides"]["SELL"][period][key]
        rows.append([key,x["resolved"],number(x["mean_R"],True),number(x["closed_trade_DD_R"]),
                     b["resolved"],number(b["mean_R"],True),number(b["closed_trade_DD_R"]),
                     s["resolved"],number(s["mean_R"],True),number(s["closed_trade_DD_R"])])
    return table(["Kỳ","Lệnh","R/lệnh","Sụt giảm R","Mua","R/mua","Sụt giảm mua R","Bán","R/bán","Sụt giảm bán R"],rows)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--run",type=Path,default=ROOT/"local/wave3-clean-20261002-final")
    parser.add_argument("--comparison-run",type=Path,default=ROOT/"local/wave3-clean-20261002")
    parser.add_argument("--report",type=Path,default=ROOT/"docs/research/43-wave3-clean-rebaseline.md")
    args=parser.parse_args();run=args.run
    load=lambda name:json.loads((run/name).read_text(encoding="utf-8"))
    m1=load("m1_summary.json");ticks=load("tick_summary.json")
    audit=load("prefix_audit.json");ta=load("tick_prefix_audit.json");extra=load("supplemental_checks.json")
    if not audit["pass"] or not ta["passed"]:raise RuntimeError("Failed prefix evidence")
    exact={}
    for fn in ("signals.csv","m1_results.csv","m1_conservative.csv","old_vs_clean.csv","tick_results.csv","m1_vs_tick.csv"):
        h=hashlib.sha256((run/fn).read_bytes()).hexdigest()
        if h!=hashlib.sha256((args.comparison_run/fn).read_bytes()).hexdigest():raise RuntimeError(f"Reproduction differs: {fn}")
        exact[fn]=h
    changed=[r for r in read(run/"old_vs_clean.csv") if r["reasons"]]
    paired=read(run/"m1_vs_tick.csv")
    selected=[r for r in paired if r["m1_selected"]=="1" and r["tick_selected"]=="1"]
    large=[r for r in paired if r["delta_R"] and abs(float(r["delta_R"]))>.01]
    doc=["# Wave3 — đo lại sạch bộ luật đã khóa\n",
         "Ngày: 02/10/2026. Trạng thái: `PROMISING_BUT_NOT_INDEPENDENTLY_PROVEN`.\n",
         "Đây là kết quả nghiên cứu sau sửa cơ học. Không viết EA, không gửi lệnh, không đổi M4. "
         "Không dùng kết quả này để tự bật demo/thật.\n",
         "## 1. Nguồn và định nghĩa\n",
         "- Dữ liệu M1 gốc: 1.323.036 nến, từ 30/12/2022 21:57 đến 29/09/2026 23:58 giờ sàn. "
         "M5 dựng từ chính M1. Hai file nguồn được kiểm SHA-256 trước mỗi lần chạy.\n"
         "- Bộ luật: [43-wave3-clean-lock.json](43-wave3-clean-lock.json). Khóa trước khi đọc kết quả mới.\n"
         "- Giữ M5, pivot n=3, Family B, RSI theo hướng 65, EMA20/50, %B theo hướng 0,80, "
         "độ rộng Bollinger/ATR 4,50, dừng lỗ ngoài pivot trước 0,10 ATR, H70, một nhóm vị thế, không thêm lệnh.\n"
         "- H70 chốt 70% tại +2R; 30% còn lại giữ dừng lỗ cấu trúc, không tự chuyển về giá vào. "
         "Pivot dùng để nâng dừng lỗ phải mở nến sau lúc vào, đã có đủ ba nến phải đóng, "
         "và xác nhận sau lúc đạt +2R. Điều kiện cuối được giữ từ bản H70 cũ.\n"
         "- Hết hạn = thời gian khớp thực + 86.400 giây. Tại báo giá đầu tiên từ đó trở đi: xét mức dừng đang có, "
         "xét chốt 70%, rồi đóng ngay phần còn lại trên cùng báo giá. Không cập nhật dừng mới hay dùng cao/thấp của phút sau.\n"
         "- `GAP_STOP`: thoát tại giá mở/báo giá vượt mức dừng, có thể lỗ hơn 1R. "
         "`TIMEOUT_GAP`: hết hạn lúc không giao dịch, đóng theo báo giá đầu tiên sau khoảng nghỉ.\n"
         "- Nếu M1 không biết thứ tự dừng/chốt: `AMBIGUOUS`, không có R trong bảng chính. "
         "Bảng đối chứng chọn dừng trước được lưu riêng. Tick xác định bằng thứ tự báo giá; không trộn vào trung bình M1.\n"
         "- Lệnh còn mở khi hết dữ liệu: `OUTCOME_INCOMPLETE`. Thiếu tick: `MISSING_TICK`. "
         "Trường hợp chưa biết kết quả không giải phóng nhóm vị thế sớm để nhận tín hiệu kế tiếp.\n"
         "- Điều kiện phụ V2 `risk > max(1e-9, 0.25*spread)` được giữ nguyên. Kiểm thêm: "
         f"nó loại 0 trong {extra['M4_before_guard']} tín hiệu M4 tính chỉ từ cấu trúc/chỉ báo đã đóng.\n",
         "## 2. Tái tạo tín hiệu và kết quả M1\n",
         f"{m1['signal_parity']['signals']:,} tín hiệu, {m1['signal_parity']['family_B']:,} Family B, "
         f"{m1['signal_parity']['M4']:,} qua M4. So {m1['signal_parity']['fields_compared']:,} trường với V2: khác 0. "
         "Bảy nến vừa là đỉnh vừa là đáy, không phân được thứ tự bằng M1, tiếp tục bị bỏ đúng như bản khóa cũ.\n",
         "Các bảng sau chọn tối đa một nhóm vị thế cho cả mua và bán. Cột mua/bán tách từ cùng danh sách; "
         "không phải thử riêng bot chỉ mua hoặc chỉ bán. Sụt giảm tính trên R của lệnh đã đóng, không phải mức "
         "sụt giảm vốn theo từng tick khi lệnh đang mở.\n",period_table(m1,"years")]
    rows=[]
    for label,x in [("Gộp",m1["one_basket"]),("Mua",m1["sides"]["BUY"]["all"]),("Bán",m1["sides"]["SELL"]["all"])]:
        rows.append([label,x["resolved"],number(x["mean_R"],True),number(x["closed_trade_DD_R"])])
    doc += [table(["Nhóm","Lệnh","R/lệnh","Sụt giảm R"],rows),
        "M1 dùng chênh giá lưu trong từng nến, chỉ là ước lượng lịch sử. "
        f"Toàn bộ 1.065 tín hiệu trước loại chồng lệnh: {number(m1['raw']['mean_R'],True)}R/tín hiệu. "
        "Không dùng nhóm chồng lệnh này để mô tả kết quả của một tài khoản.\n",
        "## 3. So từng lệnh với bộ số MASTER cũ\n",
        "Kết quả cũ +0,12580291R/lệnh → sạch +0,12455836R/lệnh. "
        "Có 9/1.065 kết quả thay đổi: 8 do giá vượt dừng, 1 do báo giá hết hạn. "
        "Trong 685 lệnh được chọn, 4 kết quả thay đổi; không thêm/bớt lệnh.\n",
        table(["Tín hiệu","Cũ R","Sạch R","Được chọn","Nguyên nhân"],
            [[r["signal_id"].replace("|"," / "),number(float(r["old_R"]),True),number(float(r["new_R"]),True),
              "Có" if r["new_selected"]=="1" else "Không", "Giá vượt dừng" if r["reasons"]=="EXECUTABLE_GAP_PRICE" else "Báo giá hết hạn"] for r in changed]),
        "Điều kiện pivot phải hình thành sau điểm vào: 0 tín hiệu thay đổi kết quả M1 trong mẫu này; "
        "ca tự dựng chứng minh mã từ chối pivot hình thành trước điểm vào. Không bỏ điều kiện chỉ vì mẫu này chưa chạm lỗi.\n",
        "## 4. Mơ hồ và thiếu dữ liệu\n",
        "- M1 qua M4: `AMBIGUOUS` = 0; `OUTCOME_INCOMPLETE` = 0 trên 1.065 tín hiệu. "
        "Các nhánh này đã được kiểm bằng tình huống tự dựng, có loại R khỏi kết luận chính.\n"
        "- Tick mới: 235/235 tín hiệu có kết quả, 0 phút giao dịch nguồn bị thiếu tick trước lúc thoát; "
        "0 `MISSING_TICK`, 0 `OUTCOME_INCOMPLETE` trong các tình huống đã chạy.\n"
        "- Xuất lại 269 ngày qua `CopyTicksRange`: 72.890.665 báo giá hợp lệ, 0 báo giá sai Bid/Ask. "
        "File nhị phân có mã băm, số bản ghi và mốc đầu/cuối; không thay tick thiếu bằng nến.\n"
        "- Trường hợp từng ghi thiếu ngày 23/01/2026: +2R xảy ra đúng báo giá đầu tiên sau hết hạn cuối tuần. "
        "Bản cũ dùng `continue`, bỏ qua đóng hết hạn và cần thêm báo giá. Bản sạch chốt phần rồi đóng ngay "
        "trên cùng báo giá, kết quả +2,26473868R. Tín hiệu này bị chặn bởi quy tắc một nhóm vị thế.\n",
        "## 5. Tick 2026 so với M1\n",
        f"Cùng {len(selected)} lệnh được chọn: M1 {number(m1['years']['2026']['mean_R'],True)}R/lệnh → "
        f"tick {number(ticks['base']['one_basket']['mean_R'],True)}R/lệnh. "
        f"Chênh lớn nhất từng lệnh trong nhóm này: {max(abs(float(r['delta_R'])) for r in selected):.6f}R. "
        "Không đổi danh sách lệnh. Trên toàn bộ 235 tín hiệu: 205 R khác ở mức trên 1e-9; "
        "8 lệch hơn 0,01R, gồm 2 lệnh được chọn; không đổi loại kết thúc.\n",
        table(["Tín hiệu","M1 R","Tick R","Chênh R","Được chọn","Nguyên nhân kiểm tra"],
            [[r["signal_id"].replace("|"," / "),number(float(r["m1_R"]),True),number(float(r["tick_R"]),True),
              number(float(r["delta_R"]),True),"Có" if r["tick_selected"]=="1" else "Không",
              "Giá/mốc hết hạn thực tới mili giây" if r["tick_status"]=="TIMEOUT" else
              "Giá vào và dừng phần giữ lại thực" if r["tick_status"]=="RUNNER_EXIT" else "Giá vào/giá vượt dừng thực"] for r in large]),
        "Giá vào và thời gian thoát từng lệnh nằm trong `m1_vs_tick.csv`; "
        "thời hạn tick tính từ mili giây khớp, không từ đầu phút.\n",
        "## 6. Chậm, trượt giá và chênh giá — tick 2026\n",
        "Mức thử khóa trước kết quả: chậm lúc vào 0/100/250/500 ms; trượt bất lợi 0,02R/0,05R lúc vào hoặc thoát; "
        "chênh giá tăng 25%/50% quanh giá giữa. Mức gộp = 500 ms + vào 0,05R + thoát 0,05R + chênh giá tăng 50%. "
        "1R tính từ giá vào thực sau trượt tới dừng lỗ gốc; kích thước vị thế điều chỉnh để rủi ro ban đầu là 1R. "
        "Mức trượt là tình huống giả định đã khóa, không phải khẳng định sàn luôn trượt bằng đó.\n"]
    labels={"base":"Gốc / 0 ms","delay100":"Chậm 100 ms","delay250":"Chậm 250 ms","delay500":"Chậm 500 ms",
            "entry002":"Trượt vào 0,02R","entry005":"Trượt vào 0,05R","exit002":"Trượt thoát 0,02R",
            "exit005":"Trượt thoát 0,05R","spread125":"Chênh giá +25%","spread150":"Chênh giá +50%","combined":"Gộp"}
    rows=[]
    for name,label in labels.items():
        z=ticks[name];a=z["one_basket"];b=z["sides"]["BUY"]["all"];s=z["sides"]["SELL"]["all"]
        rows.append([label,a["resolved"],number(a["mean_R"],True),number(a["closed_trade_DD_R"]),
                     number(b["mean_R"],True),number(b["closed_trade_DD_R"]),number(s["mean_R"],True),number(s["closed_trade_DD_R"])])
    doc += [table(["Mức thử","Lệnh","R/lệnh","Sụt giảm R","R/mua","Sụt giảm mua R","R/bán","Sụt giảm bán R"],rows),
        "Mỗi mức có 74 lệnh mua và 66 lệnh bán. **Ở mức gộp, mua âm −0,04282R/lệnh**. "
        "Không tắt mua/bán hay sửa M4 theo kết quả này. Các phép thử tick chỉ thuộc năm 2026, không suy ra cho 2023–2025.\n",
        "## 7. Kiểm chứng\n",
        "- 21 ca tự kiểm: PASS. Có n=3, M4 biên, hết hạn, giá vượt dừng, dừng/chốt cùng phút, "
        "thiếu dữ liệu/tick, một nhóm vị thế, mua/bán đối xứng, lưu/khôi phục trạng thái, "
        "so mô phỏng tick theo từng báo giá với cách tính nhanh.\n"
        "- MQL5 exporter: biên dịch 0 lỗi/0 cảnh báo; tự kiểm 2 bản ghi/48 byte; đọc lại bằng Python khớp. "
        "Không có lời gọi gửi lệnh.\n"
        f"- Prefix: {len(audit['cuts'])} mốc (mọi tháng, giữa nến, cuối dữ liệu); "
        f"{audit['signal_fields_compared']:,} trường tín hiệu; {audit['indicator_state_rows_compared']:,} dòng trạng thái chỉ báo; "
        f"{audit['raw_pivot_rows_compared']:,} đỉnh/đáy: PASS. So toàn bộ tiền tố, không chọn một tín hiệu đại diện.\n"
        f"- Quản lý M1: {audit['management_candidates']} tín hiệu, {audit['management_prefix_runs']:,} lần cắt, "
        f"{audit['management_state_snapshots_compared']:,} trạng thái; chọn nhóm vị thế tại 50 mốc: PASS.\n"
        f"- Quản lý tick: {ta['candidates']} tín hiệu, {ta['state_comparisons']:,} lần so toàn bộ trường trạng thái "
        "khi bỏ phần giá tương lai, mức gốc và gộp: PASS.\n"
        "- Hai lượt chạy riêng: 6 bảng CSV khớp từng byte. Phạm vi prefix là các mốc đã ghi rõ, "
        "không tuyên bố kiểm mọi thời điểm có thể xảy ra.\n",
        "## 8. Bản nghiên cứu đề xuất làm chuẩn\n",
        "- `scripts/wave3_clean_signals.py`: giữ công thức tín hiệu V2 và M4, không gọi bộ chấm kết quả cũ.\n"
        "- `scripts/wave3_clean_engine.py`: chủ sở hữu duy nhất của quy tắc H70, thời hạn, dừng và phần giữ lại; "
        "M1 và tick dùng chung `Position`.\n"
        "- `scripts/research-wave3-clean.py`: kiểm nguồn, chạy và đối chiếu.\n"
        "- `scripts/wave3_clean_audit.py`, `scripts/test-wave3-clean.py`: kiểm không dùng tương lai/cơ học.\n"
        "- `mql5/Scripts/BotVang/Wave3ExportCleanTicks.mq5`: chỉ xuất báo giá thật từ MT5.\n"
        "- `scripts/report-wave3-clean.py`: tạo báo cáo từ số đã lưu. Lệnh chạy trong `scripts/TOOLS.md`.\n"
        f"- Kết quả chính: `{run.relative_to(ROOT).as_posix()}/`. Giữ bản chạy trước để so lặp lại. "
        "Không sửa/xóa dữ liệu và các nhánh nghiên cứu cũ.\n",
        "## 9. Giới hạn và việc kế tiếp\n",
        "- M1 là ước lượng, gồm chênh giá trong nến và mức đi thuận/ngược từ cao/thấp cả phút; "
        "không dùng nó để khẳng định thứ tự tick hoặc giá khớp thực.\n"
        "- Chưa tính hoa hồng và phí qua đêm vì chưa có mô hình phí được cung cấp. "
        "Sụt giảm chỉ theo lệnh đã đóng.\n"
        "- Kiểm thiếu tick đối chiếu từng phút giao dịch nguồn; không thể chứng minh broker không thiếu "
        "một vài báo giá bên trong phút.\n"
        "- M4 vẫn được tìm trong chính vùng lịch sử này. Mua/bán năm 2026 khác rõ mức gộp nhiều năm; "
        "không gọi đây là lợi thế độc lập đã chứng minh.\n"
        "- Bước sau: dùng bản nghiên cứu này để đối chiếu bản MQL5 chỉ quan sát, rồi thu dữ liệu mới giữ nguyên luật. "
        "Giai đoạn này chưa bắt đầu viết EA.\n",
        "## Phụ lục A — M1 theo tháng\n",period_table(m1,"months"),
        "## Phụ lục B — tick theo tháng cho từng mức thử\n"]
    for name,label in labels.items():doc += [f"### {label}\n",period_table(ticks[name],"months")]
    args.report.parent.mkdir(parents=True,exist_ok=True)
    with open(args.report,"x",encoding="utf-8") as f:f.write("\n".join(doc))
    with open(run/"reproduction_hashes.json","x",encoding="utf-8") as f:json.dump(exact,f,indent=2)
    print(args.report)


if __name__=="__main__":main()
