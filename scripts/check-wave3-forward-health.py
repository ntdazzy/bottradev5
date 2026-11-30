"""One-shot health report. No scheduling, messaging or trading."""
import argparse
import json
import importlib.util
from pathlib import Path
import sys
from wave3_forward_logs import DEFAULT_ROOT, ROOT, read_dataset, health


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--allow-test", action="store_true")
    parser.add_argument("--json-out", type=Path)
    args = parser.parse_args()
    try:
        data = read_dataset(args.root, args.allow_test)
        result = health(data)
        if data["metadata"]["dataset_kind"] == "FORWARD":
            try:
                spec = importlib.util.spec_from_file_location("forward_build_verification", ROOT / "scripts/freeze-wave3-forward.py")
                build = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(build)
                frozen = build.verify()
                if frozen["build_id"] != data["metadata"]["build_id"]:
                    raise ValueError("Running log build differs from sealed build")
            except (OSError, ValueError, RuntimeError, AssertionError) as exc:
                result["status"] = "ERROR"
                result["issues"].append(dict(level="ERROR", code="FROZEN_BUILD_CHECK_FAILED", detail=str(exc)))
    except (OSError, ValueError) as exc:
        result = dict(status="ERROR", issues=[dict(level="ERROR", code="DATASET_UNAVAILABLE", detail=str(exc))])
    print("STATUS:", result["status"])
    labels = {"heartbeat_fresh": "Nhịp báo hoạt động còn mới", "last_tick_age_seconds": "Tuổi báo giá cuối (giây)",
              "last_m5_age_seconds": "Tuổi M5 đã đóng (giây)", "active_basket": "Có lệnh mô phỏng đang mở",
              "log_writable": "Ghi tệp được", "connected": "Kết nối MT5", "market_open": "Phiên giá đang mở (1/0/-1 chưa biết)",
              "data_gap_records": "Số ghi nhận gián đoạn", "duplicate_ids": "Mã bị trùng",
              "timestamp_regressions": "Thời gian đi lùi", "missing_state": "Thiếu trạng thái", "parse_errors": "Lỗi đọc bản ghi",
              "terminal_trade_allowed": "Nút giao dịch tự động đang bật"}
    for key, label in labels.items():
        print(f"- {label}: {result.get(key, 'CHƯA BIẾT')}")
    for issue in result["issues"]:
        print(f'- {issue["level"]} {issue["code"]}: {issue["detail"]}')
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(result, indent=2), encoding="utf8")
    return 2 if result["status"] == "ERROR" else 1 if result["status"] == "WARNING" else 0


if __name__ == "__main__":
    sys.exit(main())
