"""Report post-freeze observations; never proposes automatic strategy changes."""
import argparse
import json
from pathlib import Path
from wave3_forward_logs import DEFAULT_ROOT, ROOT, read_dataset, summarize, health, utc, now_ms


def fmt(value):
    return "CHƯA CÓ MẪU" if value is None else f"{value:.4f}"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--out", type=Path, default=ROOT / "docs/research/forward/latest-summary.md")
    parser.add_argument("--allow-test", action="store_true")
    args = parser.parse_args()
    data = read_dataset(args.root, args.allow_test)
    current = now_ms()
    result = summarize(data, current)
    status = health(data, current, probe=False)
    lines = ["# Wave3 — dữ liệu quan sát mới", "", f"Cập nhật: {utc(current)}.",
             f"Bản: {result['version']}; mã bản: {result['build_id']}.",
             f"Bắt đầu: {result['forward_start_utc']}. Loại dữ liệu: **{result['dataset_kind']}**.",
             f"Tình trạng: **{status['status']}**.", ""]
    if args.allow_test:
        lines += ["**DỮ LIỆU KIỂM — không phải bằng chứng giá mới độc lập.**", ""]
    lines += [f"- Đã qua: {result['elapsed_days']:.2f} ngày; ngày có báo giá sau lúc bắt đầu: {result['valid_trading_days']}.",
              f"- Cấu trúc ghi nhận: {result['raw_signals']}; Family B + M4 đạt: {result['m4_pass']}.",
              f"- Nhóm vị thế được chọn: {result['selected_baskets']}; đã đóng: {result['completed_baskets']}; đang mở: {result['active_baskets']}.",
              f"- Đủ dữ liệu để tính kết quả: {result['performance_baskets']}; chưa rõ/thiếu dữ liệu bị loại: {result['uncertain_or_incomplete_excluded']}.",
              f"- Tín hiệu trước mốc bắt đầu bị loại: {result['historical_excluded']}; ghi lại sau gián đoạn: {result['recovered_signals']}.", "",
              "| Hướng | N | R/lệnh | Tổng R | Giảm lớn nhất | Dừng gốc | Đạt +1R | Đạt +2R | Phần giữ theo sóng | Đóng vì hết hạn |",
              "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for side, m in result["performance"].items():
        lines.append(f"| {side} | {m['N']} | {fmt(m['mean_R'])} | {fmt(m['total_R'])} | {fmt(m['DD'])} | {m['stop_count']} | {m['hit1_count']} | {m['hit2_count']} | {fmt(m['runner_contribution'])} | {fmt(m['timeout_contribution'])} |")
    lines += ["", "R của phần giữ theo sóng = R cuối trừ phần đã chốt, chỉ với lệnh đã +2R. Đóng vì hết hạn chỉ tính phần vị thế còn lại; hai cột có thể giao nhau, không cộng chúng thành tổng R.", "",
              "**B2/V2 = observation only — chỉ quan sát, không lọc.**", "",
              "| Nhóm BUY | N | R/lệnh |", "|---|---:|---:|"]
    for name, m in result["tags"].items():
        lines.append(f"| {name} | {m['N']} | {fmt(m['mean_R'])} |")
    lines += ["", "Nhóm không hợp lệ/thiếu dữ liệu tách riêng, không bị gộp thành non-B2/non-V2.", "",
              "| Mốc lệnh có kết quả hợp lệ | Đã đạt | Mục đích |", "|---|---|---|"]
    for n, done in result["checkpoints"].items():
        lines.append(f"| {n} | {'Có' if done else 'Chưa'} | {'Bắt đầu đánh giá, không tự đổi luật' if n=='100' else 'Chỉ kiểm kỹ thuật và nhật ký'} |")
    lines += ["", f"Kết luận: **{result['conclusion']}**.",
              "Không giảm chuẩn 100 lệnh, không sửa M4, E3, H70 hoặc B2/V2 theo kết quả hiện tại.",
              "Mức giảm và các cột dừng/+1R/+2R tính trên lệnh đã đóng hợp lệ, chưa gồm lệnh đang mở.",
              "Ngày có báo giá chỉ đo thời gian đã quan sát, không khẳng định đã đủ dữ liệu trọn ngày.", ""]
    if status["issues"]:
        lines += ["Các điểm cần kiểm:"] + [f"- {x['level']} {x['code']}: {x['detail']}" for x in status["issues"]]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(lines) + "\n", encoding="utf8")
    args.out.with_suffix(".json").write_text(json.dumps(dict(summary=result, health=status), indent=2), encoding="utf8")
    print(args.out)


if __name__ == "__main__":
    main()
