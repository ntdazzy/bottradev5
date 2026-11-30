import argparse
import json
from pathlib import Path
from wave3_demo_monitor import load, summarize

p=argparse.ArgumentParser()
p.add_argument("--root",type=Path,required=True)
p.add_argument("--out",type=Path,required=True)
p.add_argument("--allow-test",action="store_true")
a=p.parse_args()
r=summarize(load(a.root,a.allow_test))
fmt=lambda v:"CHƯA CÓ MẪU" if v is None else f"{v:.4f}"
lines=["# Wave3 — báo cáo demo","",f"Loại dữ liệu: **{r['dataset_kind']}**. Kết luận: **{r['conclusion']}**.","",
       "Tất cả lệnh đã đóng, gồm cả lệnh gặp lỗi thực thi:","",
       "| Hướng | N có R | Tổng R | Giảm lớn nhất | Tiền sau phí |","|---|---:|---:|---:|---:|"]
for side,m in r["all_execution_by_side"].items():
    lines.append(f"| {side} | {m['N']} | {fmt(m['total_R'])} | {fmt(m['DD'])} | {fmt(r['cash_by_side'][side])} |")
lines += ["", "Lệnh không có lỗi thực thi được ghi nhận:","",
       "| Hướng | N | Thắng | Thua | Tổng R | R/lệnh | Giảm lớn nhất |","|---|---:|---:|---:|---:|---:|---:|"]
for side,m in r["by_side"].items():
    lines.append(f"| {side} | {m['N']} | {m['wins']} | {m['losses']} | {fmt(m['total_R'])} | {fmt(m['mean_R'])} | {fmt(m['DD'])} |")
lines += ["",f"- Lệch R sau phí so mô phỏng: {fmt(r['mean_sim_real_delta'])}; {r['sim_real_pairs']} cặp.",
          f"- Trượt giá bình quân: {fmt(r['average_slippage_price'])}; chênh lệch mua bán: {fmt(r['average_spread'])}.",
          f"- Đang mở: {int(r['active'])}; bản ghi bị loại: {len(r['excluded'])}.",
          f"- Tổng tiền sau phí, gồm cả lệnh gặp lỗi thực thi: {fmt(r['cash_net_money'])}; {r['completed_including_execution_issues']} lệnh có bằng chứng mở/đóng.",
          f"- Lệnh gặp lỗi thực thi: {len(r['execution_issues'])}, tách khỏi bảng chiến lược nhưng giữ đầy đủ tiền lời/lỗ.",
          "", "| Sự kiện | Số |","|---|---:|"]
for name,count in r["errors"].items(): lines.append(f"| {name} | {count} |")
if r["execution_issues"]:
    lines += ["", "| Mã tín hiệu | Hướng | Lỗi thực thi | Tiền sau phí | R sau phí |", "|---|---|---|---:|---:|"]
    for item in r["execution_issues"]:
        ident=item["signal_id"].replace("|"," / ")
        lines.append(f"| {ident} | {item['side']} | {item['issue']} | {item['net_money']} | {item['net_R']} |")
lines += ["","| Ngày UTC mở lệnh | Hướng | N | Tổng R | R/lệnh | Giảm lớn nhất |","|---|---|---:|---:|---:|---:|"]
for day,groups in r["daily"].items():
    for side,m in groups.items(): lines.append(f"| {day} | {side} | {m['N']} | {fmt(m['total_R'])} | {fmt(m['mean_R'])} | {fmt(m['DD'])} |")
lines += ["","25 lệnh: kiểm kỹ thuật. 50: kiểm kỹ thuật và khớp lệnh. 100: bắt đầu đánh giá; không tự sửa luật.","Dữ liệu kiểm không được tính vào các mốc này."]
a.out.parent.mkdir(parents=True,exist_ok=True)
a.out.write_text("\n".join(lines)+"\n",encoding="utf8")
a.out.with_suffix(".json").write_text(json.dumps(r,indent=2),encoding="utf8")
print(a.out)
