"""Prepare short reports from independently checked exit-transfer studies. No network."""

import argparse
from datetime import date, timedelta
import hashlib
from html import escape
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE_LOCK = ROOT / "docs/research/97-exit-transfer-lock.json"
BASE_SHA = "5a1c0f6ac2b8fe183fd7306e9f5f6f49bf4a7828175473ddff0ed0c030a448a8"
CHANNEL_LOCK = ROOT / "docs/research/115-channel-continuation-lock.json"
CHANNEL_SHA = "a312c146e2466f466773f6aa0703327b45dd0744886fb123a7d2ef9e2ddf22c0"
FLAG_LOCK = ROOT / "docs/research/117-bull-bear-flag-execution-scope-lock.json"
FLAG_SHA = "edba41081c344bd53eb357437ca70fcbc5a55e92d4f001098dce1e9338652c2f"
GIMMEE_LOCK = ROOT / "docs/research/118-gimmee-pending-target-lock.json"
GIMMEE_SHA = "ef60477f5cefa1fb20ebe6efc5d849351ef67849690a562ecd3a0a217b291ebe"
EIGHTY_LOCK = ROOT / "docs/research/120-eighty-percent-execution-lock.json"
EIGHTY_SHA = "70ca29aa635a8d136ef9e3d89d9bb42043f69d53542ffd8c2b30d4094306ca99"
PASSED = {
    "ALL_EXPERIMENT_CASES_MATCH_INDEPENDENT_QUOTE_VALUATION",
    "ALL_NEW_SOURCE_CASES_MATCH_INDEPENDENT_QUOTE_VALUATION",
    "ALL_AUTHORED_P1_TARGET_PRICE_AND_MONEY_CHECKS_MATCH",
    "ALL_AUTHORED_LEVELS_QUOTE_AND_MONEY_CHECKS_MATCH",
    "ALL_CHANNEL_MONEY_DETAILS_MATCH_INDEPENDENT_QUOTES",
    "ALL_FLAG_TARGET_TRACKER_AND_MONEY_DETAILS_MATCH",
    "ALL_GIMMEE_PENDING_ENTRIES_STOPS_TARGETS_CASH_MATCH",
    "ALL_EIGHTY_BOUNDARIES_OWNED_WARNINGS_QUOTES_CASH_MATCH",
}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def checked_file(folder, name, expected):
    require(Path(name).name == name, "EVIDENCE_PATH_NOT_A_FILENAME")
    path = folder / name
    require(expected is not None and sha(path) == expected, "EVIDENCE_HASH_MISMATCH: " + name)
    return path


def cash(value):
    require(math.isfinite(value), "NONFINITE_MONEY")
    return f"{value:+.2f}"


def wins(case, money, contract):
    closed = [t for t in case["trades"] if t["exit_index"] is not None]
    pnl = [t["side"] * (t["exit_price"] - t["entry_price"]) * contract * money["lot"] for t in closed]
    require(len(closed) == money["closed_trades"], "CLOSED_COUNT_MISMATCH")
    require(len(case["trades"]) - len(closed) == money["open_trades"], "OPEN_COUNT_MISMATCH")
    require(math.isclose(sum(pnl), money["realized_pnl_usd"], abs_tol=1e-6), "CLOSED_CASH_MISMATCH")
    won = sum(p > 1e-9 for p in pnl)
    lost = sum(p < -1e-9 for p in pnl)
    return won, lost, len(pnl) - won - lost


def assessment(money, training):
    total, capital = money["equity_change_usd"], money["capital_usd"]
    if money["closed_trades"] + money["open_trades"] == 0:
        return "Trống"
    if total <= -capital:
        return "Lỗ lớn"
    if money["minimum_equity_usd"] < capital * .1 or money["max_drawdown_usd"] >= capital:
        return "Sụt lớn"
    if total < 0:
        return "Lỗ"
    if total == 0:
        return "Hòa"
    if not money["fixed_leverage_funding_bound_passed"]:
        return "Thiếu"
    if training["equity_change_usd"] <= 0 or not training["fixed_leverage_funding_bound_passed"]:
        return "Chưa rõ"
    return "Khá" if total > money["max_drawdown_usd"] else "Lãi yếu"


def table(rows):
    require(all(len(row) == 6 for row in rows), "MISSING_FRAME_ASSESSMENT")
    headers = ["Khung"] + [row[0] for row in rows]
    metrics = [(5, "Kết quả"), (1, "Thắng"), (2, "Tháng"), (3, "Ngày"), (4, "Sụt")]
    body = [headers] + [[label] + [row[i] for row in rows] for i, label in metrics]
    widths = [max(len(row[i]) for row in body) for i in range(len(headers))]
    border = lambda left, middle, right: left + middle.join("─" * width for width in widths) + right
    line = lambda row: "│" + "│".join(value.ljust(widths[i]) if i == 0 else value.rjust(widths[i]) for i, value in enumerate(row)) + "│"
    result = [border("┌", "┬", "┐")]
    result.extend(line(row) for row in body)
    result.append(border("└", "┴", "┘"))
    require(max(map(len, result)) <= 42, "TABLE_TOO_WIDE_FOR_PHONE")
    return "\n".join(result)


def prepare(summary_path, audit_path, name, indicator=None):
    require(sha(BASE_LOCK) == BASE_SHA, "BASE_LOCK_CHANGED")
    base, summary, audit = read(BASE_LOCK), read(summary_path), read(audit_path)
    require(audit["status"] in PASSED, "MONEY_NOT_INDEPENDENTLY_VERIFIED")
    require(audit_path.parent.resolve() == summary_path.parent.resolve(), "AUDIT_FROM_ANOTHER_DIRECTORY")
    channel = indicator == "channel-continuation"
    flag = indicator == "bull-bear-flag"
    gimmee = indicator == "gimmee-original-stop"
    eighty = indicator == "eighty-percent-rule"
    require(channel or audit["status"] != "ALL_CHANNEL_MONEY_DETAILS_MATCH_INDEPENDENT_QUOTES", "CHANNEL_INDICATOR_MISMATCH")
    if channel:
        require(audit["status"] == "ALL_CHANNEL_MONEY_DETAILS_MATCH_INDEPENDENT_QUOTES"
                and audit.get("original_target_and_false_break_exit_preserved") is True
                and summary["status"] == "AUTHORED_TARGET_FALSE_BREAK_QUOTE_TRIALS_NOT_FULL_ORIGINAL_ACCOUNT_PNL"
                and summary.get("source_price_targets_preserved") is True
                and summary.get("source_false_break_exit_preserved") is True, "CHANNEL_EXIT_POLICY_NOT_VERIFIED")
        require(sha(CHANNEL_LOCK) == CHANNEL_SHA == summary["lock_sha256"], "CHANNEL_LOCK_CHANGED")
        require(sha(summary_path) == audit["producer_summary_sha256"], "CHANNEL_SUMMARY_CHANGED")
        channel_lock = read(CHANNEL_LOCK)
    require(flag or audit["status"] != "ALL_FLAG_TARGET_TRACKER_AND_MONEY_DETAILS_MATCH", "FLAG_INDICATOR_MISMATCH")
    if flag:
        require(audit["status"] == "ALL_FLAG_TARGET_TRACKER_AND_MONEY_DETAILS_MATCH"
                and audit.get("original_price_and_tracker_policy") is True
                and summary["status"] == "AUTHORED_TARGET_TRACKER_FAILURE_QUOTE_TRIAL_NOT_FULL_ACCOUNT_PNL"
                and summary.get("source_targets_and_tracker_failure_preserved") is True
                and summary.get("additional_stop_or_target") is False, "FLAG_EXIT_POLICY_NOT_VERIFIED")
        require(sha(FLAG_LOCK) == FLAG_SHA == summary["lock_sha256"], "FLAG_LOCK_CHANGED")
        require(sha(summary_path) == audit["producer_summary_sha256"], "FLAG_SUMMARY_CHANGED")
        flag_lock = read(FLAG_LOCK)
    require(gimmee or audit["status"] != "ALL_GIMMEE_PENDING_ENTRIES_STOPS_TARGETS_CASH_MATCH", "GIMMEE_INDICATOR_MISMATCH")
    if gimmee:
        require(audit["status"] == "ALL_GIMMEE_PENDING_ENTRIES_STOPS_TARGETS_CASH_MATCH"
                and audit.get("source_entry_and_stop_preserved") is True and audit.get("borrowed_targets") is True
                and audit.get("same_quote_losses_and_funding_checked") is True
                and summary["status"] == "AUTHORED_PENDING_ENTRY_STOP_BORROWED_TARGET_QUOTE_TRIAL_NOT_FULL_ACCOUNT_PNL"
                and summary.get("source_entry_and_stop_preserved") is True and summary.get("borrowed_targets") is True, "GIMMEE_POLICY_NOT_VERIFIED")
        require(sha(GIMMEE_LOCK) == GIMMEE_SHA == summary["lock_sha256"], "GIMMEE_LOCK_CHANGED")
        require(sha(summary_path) == audit["producer_summary_sha256"], "GIMMEE_SUMMARY_CHANGED")
        gimmee_lock = read(GIMMEE_LOCK)
    require(eighty or audit["status"] != "ALL_EIGHTY_BOUNDARIES_OWNED_WARNINGS_QUOTES_CASH_MATCH", "EIGHTY_INDICATOR_MISMATCH")
    if eighty:
        require(audit["status"] == "ALL_EIGHTY_BOUNDARIES_OWNED_WARNINGS_QUOTES_CASH_MATCH"
                and audit.get("original_target_and_owned_warning_preserved") is True
                and audit.get("closed_bar_observation_trial") is True and audit.get("daily_cash_and_funding_checked") is True
                and summary["status"] == "AUTHORED_BOUNDARY_WARNING_CLOSED_OBSERVATION_TRIAL_NOT_FULL_ACCOUNT_PNL"
                and summary.get("original_target_and_owned_warning_preserved") is True
                and summary.get("closed_bar_observation_trial") is True and summary.get("additional_stop_or_target") is False,
                "EIGHTY_POLICY_NOT_VERIFIED")
        require(sha(EIGHTY_LOCK) == EIGHTY_SHA == summary["lock_sha256"], "EIGHTY_LOCK_CHANGED")
        require(sha(summary_path) == audit["producer_summary_sha256"], "EIGHTY_SUMMARY_CHANGED")
        eighty_lock = read(EIGHTY_LOCK)
    files = audit["files_sha256"]
    require(len(files) == audit["cases"] and len(files) > 0, "INCOMPLETE_AUDIT")
    for filename, digest in files.items():
        checked_file(summary_path.parent, filename, digest)
    selection_path = checked_file(summary_path.parent, "selection-before-june.json", summary["selection_before_june_sha256"])
    selected = read(selection_path)["selection"]
    ids = {r.get("id") for r in selected}
    require(indicator in ids, "SELECT_ONE_INDICATOR_ID: " + str(sorted(str(i) for i in ids)))
    selected = [r for r in selected if r.get("id") == indicator]
    require({(r["symbol"], r["minutes"]) for r in selected} == {
        (s, m) for s in base["instrument_model"] for m in base["minutes"]
    } and len(selected) == 8, "INCOMPLETE_MARKETS_OR_TIMEFRAMES")
    start = date.fromisoformat(base["validation_from_local"][:10])
    end = date.fromisoformat(base["validation_to_exclusive_local"][:10])
    days = (end - start).days
    expected_dates = [(start + timedelta(days=i)).isoformat() for i in range(days)]
    messages = []
    for symbol, market in (("BTCUSDm", "BTC"), ("XAUUSDm", "Vàng")):
        icon = "🟠" if market == "BTC" else "🟡"
        lines = [
            f"<b>{icon} {market} | {escape(name)}</b>",
            f"📅 {start:%m/%Y} · 💵 200 USD · 0,01 lot",
        ]
        table_rows, warnings, small, unfunded, added_stops = [], [], [], [], []
        for choice in sorted((r for r in selected if r["symbol"] == symbol), key=lambda r: r["minutes"]):
            target = choice.get("training_selected_target_at_001", choice.get("training_selected_template_at_001"))
            minutes = choice["minutes"]
            frame = "1giờ" if minutes == 60 else f"{minutes}ph"
            if target is None:
                table_rows.append([frame, "-", "-", "-", "-", "Chờ"])
                unfunded.append(frame)
                continue
            rows = [r for r in summary["results"] if r.get("id") == indicator and r["symbol"] == symbol
                    and r["minutes"] == minutes and r["phase"] == "validation"
                    and r.get("target", r.get("template")) == target and r["lot"] == .01]
            require(len(rows) == 1, "MISSING_OR_DUPLICATE_SELECTED_RESULT")
            row = rows[0]
            case_path = checked_file(summary_path.parent, row["details"], files.get(row["details"]))
            case = read(case_path)
            require(case["symbol"] == symbol and case["minutes"] == minutes and case["phase"] == "validation", "CASE_IDENTITY_MISMATCH")
            require(case.get("id") == indicator, "CASE_INDICATOR_MISMATCH")
            money = [m for m in case["money"] if m["lot"] == .01]
            require(len(money) == 1, "MISSING_OR_DUPLICATE_MONEY_ROW")
            money = money[0]
            for key, value in money.items():
                if key != "daily":
                    require(row.get(key) == value, "SUMMARY_MONEY_MISMATCH: " + key)
            require(money["capital_usd"] == 200, "CAPITAL_CHANGED")
            require([d["date"] for d in money["daily"]] == expected_dates, "PERIOD_MISMATCH")
            total = money["equity_change_usd"]
            require(math.isclose(money["realized_pnl_usd"] + money["open_pnl_usd"], total, abs_tol=1e-6), "TOTAL_MISMATCH")
            require(math.isclose(total / days, money["average_calendar_day_usd"], abs_tol=1e-6), "DAILY_AVERAGE_MISMATCH")
            won, lost, flat = wins(case, money, base["instrument_model"][symbol]["contract_size"])
            count = won + lost + flat
            rate = f"{won / count * 100:.1f}%" if count else "-"
            variant = case.get("target", case.get("template"))
            variant_id = variant["id"] if isinstance(variant, dict) else variant
            require(variant_id == target, "CASE_TARGET_MISMATCH")
            if channel:
                definitions = [t for t in channel_lock["templates"] if t["id"] == variant_id]
                require(len(definitions) == 1 and case.get("original_target_and_false_break_exit_preserved") is True
                        and case.get("source_sha256") == channel_lock["source"]["sha256"], "CHANNEL_CASE_POLICY_MISMATCH")
                definition = definitions[0]
                require(case.get("extra_stop") == definition["sl_atr"], "CHANNEL_EXTRA_STOP_MISMATCH")
                require(all(t["author_target_kind"] == definition["target"]
                            and (t["stop"] is None) == (definition["sl_atr"] is None)
                            for t in case["trades"]), "CHANNEL_TARGET_OR_STOP_MISMATCH")
                if definition["sl_atr"] is not None:
                    added_stops.append(frame)
            elif flag:
                require(variant_id == flag_lock["template"]
                        and case.get("original_target_and_tracker_failure_preserved") is True
                        and case.get("additional_stop_or_target") is False
                        and case.get("source_sha256") == flag_lock["source_sha256"], "FLAG_CASE_POLICY_MISMATCH")
            elif gimmee:
                require(variant_id in {t["id"] for t in gimmee_lock["targets"]}
                        and case.get("original_entry_and_stop_preserved") is True and case.get("borrowed_target_only") is True
                        and case.get("source_sha256") == gimmee_lock["source_sha256"], "GIMMEE_CASE_POLICY_MISMATCH")
                multiple = next(t["tp_atr"] for t in gimmee_lock["targets"] if t["id"] == variant_id)
                require(all(t["target_atr_multiple"] == multiple and t["posted_index"] <= t["entry_index"]
                            and t["entry_ms"] >= t["known"] for t in case["trades"]), "GIMMEE_ENTRY_OR_TARGET_MISMATCH")
            elif eighty:
                require(variant_id == eighty_lock["template"]
                        and case.get("original_target_and_owned_warning_preserved") is True
                        and case.get("closed_bar_observation_trial") is True and case.get("additional_stop_or_target") is False
                        and case.get("source_sha256") == eighty_lock["source_sha256"], "EIGHTY_CASE_POLICY_MISMATCH")
                require(all(t["stop"] is None and t["entry_ms"] >= t["known"] for t in case["trades"]), "EIGHTY_ADDED_PRICE_STOP")
            elif case.get("author_levels_preserved"):
                require(summary["status"] == "AUTHORED_LEVELS_TRIAL_EXECUTION_NOT_FULL_ORIGINAL_ACCOUNT_PNL" and audit.get("original_price_levels_preserved") is True and variant_id == "AUTHOR_DEFAULT", "AUTHOR_LEVEL_POLICY_NOT_VERIFIED")
            else:
                definition = variant if isinstance(variant, dict) else next(t for t in base["exit_templates"] if t["id"] == variant)
                ratio = definition.get("ratio", definition.get("tp_atr", 0) / definition.get("sl_atr", 1))
                require(ratio > 0, "UNKNOWN_TARGET_RATIO")
            training = [r for r in summary["results"] if r.get("id") == indicator and r["symbol"] == symbol
                        and r["minutes"] == minutes and r["phase"] == "training"
                        and r.get("target", r.get("template")) == target and r["lot"] == .01]
            require(len(training) == 1, "MISSING_SELECTED_TRAINING_RESULT")
            training_case = read(checked_file(summary_path.parent, training[0]["details"], files.get(training[0]["details"])))
            training_money = next(m for m in training_case["money"] if m["lot"] == .01)
            require(training[0]["equity_change_usd"] == training_money["equity_change_usd"], "TRAINING_SUMMARY_MISMATCH")
            table_rows.append([frame, rate, cash(total), cash(total / days), f"{money['max_drawdown_usd']:.2f}", assessment(money, training_money)])
            if not money["fixed_leverage_funding_bound_passed"]:
                unfunded.append(frame)
            if count < 20:
                small.append(f"{frame}: {count} lệnh")
            if training_money["minimum_equity_usd"] < training_money["capital_usd"] * .1:
                warnings.append(f"⚠️ Kỳ trước {frame} từng còn {training_money['minimum_equity_usd']:.2f} USD.")
        trial_note = "🧪 Có thêm chốt thử, chưa phải kết quả tài khoản thật." if summary["status"].startswith("AUTHORED_P1_") else "🧪 Dừng/chốt thử; chưa giao dịch thật."
        if summary.get("source_price_levels_preserved"):
            trial_note = "🧪 Mốc giá gốc; giả lập khớp lệnh."
        if channel:
            trial_note = "🧪 Chốt/thoát gốc; " + (", ".join(added_stops) + " thêm dừng thử." if added_stops else "không thêm dừng lỗ.")
        if flag:
            trial_note = "🧪 Mốc gốc; dừng theo cảnh báo nến đóng."
        if gimmee:
            trial_note = "🧪 Lệnh chờ/dừng gốc; chốt thử."
        if eighty:
            trial_note = "🧪 Đích gốc; thoát theo cảnh báo nến đóng."
        lines.extend(["<pre>" + escape(table(table_rows)) + "</pre>", "📌 Tiền USD; gồm lệnh mở. Sụt tính từ đỉnh.", trial_note])
        if audit.get("inactive_alerts_not_repaired"):
            lines.append("⚠️ Cờ báo điểm vào gốc luôn tắt.")
        if small:
            lines.append("⚠️ Ít lệnh ở cả 4 khung." if eighty and len(small) == 4 else "⚠️ Ít lệnh: " + "; ".join(small) + ".")
        if unfunded:
            lines.append("⛔ Không đủ vốn: " + ", ".join(unfunded) + ".")
        lines.extend(warnings)
        if indicator == "reclaimed-order-block" and symbol == "XAUUSDm":
            # This alternative was noticed after June; it never replaces the frozen table.
            alternative = []
            for phase in ("training", "validation"):
                filename = f"reclaimed-order-block_XAUUSDm_m1_GOLD_TP1_{phase}.json"
                case = read(checked_file(summary_path.parent, filename, files.get(filename)))
                require(case["id"] == indicator and case["symbol"] == symbol and case["minutes"] == 1
                        and case["template"] == "GOLD_TP1" and case["phase"] == phase, "ALTERNATIVE_CASE_IDENTITY_MISMATCH")
                money = [m for m in case["money"] if m["lot"] == .01]
                require(len(money) == 1 and money[0]["capital_usd"] == 200, "ALTERNATIVE_CAPITAL_MISMATCH")
                alternative.append(money[0])
            if all(m["equity_change_usd"] > 0 and m["fixed_leverage_funding_bound_passed"] for m in alternative):
                lines.append("🔎 Dừng/chốt khác 1ph: " + cash(alternative[1]["equity_change_usd"]) + "/tháng; chọn sau đo.")
        if indicator == "retest-break-setup":
            if symbol == "BTCUSDm":
                retained = next(r for r in selected if r["symbol"] == symbol and r["minutes"] == 15)
                if "GOLD_TP3" in retained["funded_may_positive_templates_at_001"]:
                    alternative = []
                    for phase in ("training", "validation"):
                        filename = f"retest-break-setup_BTCUSDm_m15_GOLD_TP3_{phase}.json"
                        case = read(checked_file(summary_path.parent, filename, files.get(filename)))
                        require(case["id"] == indicator and case["symbol"] == symbol and case["minutes"] == 15
                                and case["template"] == "GOLD_TP3" and case["phase"] == phase, "RETAINED_CASE_IDENTITY_MISMATCH")
                        money = [m for m in case["money"] if m["lot"] == .01]
                        require(len(money) == 1 and money[0]["capital_usd"] == 200, "RETAINED_CAPITAL_MISMATCH")
                        alternative.append(money[0])
                    if all(m["equity_change_usd"] > 0 and m["fixed_leverage_funding_bound_passed"] for m in alternative):
                        lines.append("🔎 15ph chốt 3×dừng: " + cash(alternative[1]["equity_change_usd"]) + "/tháng (giữ 05).")
            lines.append("📚 Nguồn ra 19/06; đo lại kỳ cũ.")
        if indicator == "htf-sweep":
            lines.append("📚 Nguồn ra 03/07; đo lại kỳ cũ.")
        if indicator == "structure-fib-rr":
            lines.append("📚 Nguồn ra 06/07; đo lại kỳ cũ.")
            lines.append("⚠️ Chưa phải kết quả tài khoản gốc.")
        if channel:
            lines.append("📚 Nguồn ra 24/07; đo lại kỳ cũ.")
            lines.append("⚠️ Chưa phải kết quả tài khoản gốc.")
        if flag:
            lines.append("📚 Nguồn14/06; đo cũ, chưa phải kết quả tài khoản gốc.")
        if gimmee:
            lines.append("📚 Nguồn24/05; đo cũ, chưa kiểm sàn.")
        if eighty:
            lines.append("⚠️ Chỉ đo dấu nến đóng; chưa kiểm giữa nến.")
            lines.append("⚠️ Chưa kiểm sàn; trọng số là số báo giá.")
        text = "\n".join(lines)
        require(len(text.splitlines()) <= 15, "REPORT_TOO_MANY_LINES")
        require(len(text.encode("utf-16-le")) // 2 <= 4096, "TELEGRAM_MESSAGE_TOO_LONG")
        messages.append({"market": market, "text": text, "parse_mode": "HTML"})
    return {"schema": "botvang.research.telegram.1", "indicator_name": name,
            "summary": str(summary_path.resolve()), "summary_sha256": sha(summary_path),
            "audit": str(audit_path.resolve()), "audit_sha256": sha(audit_path),
            "selection": str(selection_path.resolve()), "selection_sha256": sha(selection_path),
            "messages": messages}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summary", type=Path, required=True)
    parser.add_argument("--audit", type=Path, required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--indicator")
    parser.add_argument("--out", type=Path, default=ROOT / "local/research-telegram/outbox")
    args = parser.parse_args()
    payload = prepare(args.summary, args.audit, args.name, args.indicator)
    encoded = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    key = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / (key + ".json")
    if path.exists():
        require(path.read_text(encoding="utf-8") == encoded, "EXISTING_REPORT_DIFFERENT")
    else:
        with path.open("x", encoding="utf-8", newline="\n") as output:
            output.write(encoded)
    print(json.dumps({"status": "PREPARED_NOT_SENT", "path": str(path), "messages": len(payload["messages"])}, ensure_ascii=False))


if __name__ == "__main__":
    main()
