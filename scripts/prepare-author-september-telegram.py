"""Short September portfolio reports from checked evidence; never sends messages."""
import argparse
import hashlib
import json
import math
import re
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "local/author-portfolio-20261011/september141"
LOCK = ROOT / "docs/research/141-september-validation-lock.json"
FORMAT = runpy.run_path(str(ROOT / "scripts/prepare-research-telegram.py"), run_name="existing_report_labels")
read, sha, require = FORMAT["read"], FORMAT["sha"], FORMAT["require"]


def render(portfolio, training):
    money, counts = portfolio["money"], portfolio["counts"]
    require(money["capital_usd"] == 200 and money["lot"] == .01 and len(money["daily"]) == 16, "WRONG_STUDY_CAPITAL_OR_PERIOD")
    require(counts["closed"] == money["closed_trades"] and counts["open"] == money["open_trades"], "COUNT_MISMATCH")
    require(math.isclose(counts["total_usd"], money["equity_change_usd"], abs_tol=1e-6), "TOTAL_MISMATCH")
    rate = "-" if not counts["closed"] else f"{100*counts['wins']/counts['closed']:.1f}%"
    label = FORMAT["assessment"](money, training)
    metrics = [("Đánh giá", label), ("Tỷ lệ thắng", rate),
               ("Tổng 16 ngày", f"{money['equity_change_usd']:+.2f} USD"),
               ("TB mỗi ngày", f"{money['average_calendar_day_usd']:+.2f} USD"),
               ("Sụt từ đỉnh", f"{money['max_drawdown_usd']:.2f} USD")]
    widths = [max(len(r[i]) for r in metrics) for i in (0, 1)]
    border = lambda left, middle, right: left + middle.join("─"*w for w in widths) + right
    box = [border("┌", "┬", "┐")]
    box += ["│"+key.ljust(widths[0])+"│"+value.rjust(widths[1])+"│" for key,value in metrics]
    box.append(border("└", "┴", "┘"))
    market, members = ("BTC", 8) if portfolio["symbol"] == "BTCUSDm" else ("VÀNG", 18)
    lines = [f"📊 <b>{market} · Bộ {members} cấu hình</b>", "15–30/09/2026 · Vốn 200 USD · 0,01 lot",
             "<pre>" + "\n".join(box) + "</pre>",
             f"Đã chốt {money['realized_pnl_usd']:+.2f}; đang mở {money['open_pnl_usd']:+.2f} USD.",
             "Gồm chênh giá; chưa phí khác/trượt thêm.",
             "Có dừng/chốt thử; đây không phải tiền demo.",
             "Không dùng để dự đoán thu nhập."]
    text = "\n".join(lines)
    require(len(text.splitlines()) <= 15 and max(map(len, box)) <= 42 and len(text) <= 4096, "REPORT_TOO_LARGE")
    return {"market": "BTC" if market == "BTC" else "Vang", "text": text, "parse_mode": "HTML"}


def create(run):
    require(re.fullmatch(r"portfolio141_[a-z0-9_]+", run) is not None, "INVALID_RUN")
    require(sha(LOCK) == "f69099283a81cb790f43178a3c10418d105379046eb9276cd159b0bb50b53bad", "STUDY_LOCK_CHANGED")
    folder = STUDY / run
    summary_path = folder / "verification.json"
    summary = read(summary_path)
    require(summary["status"] == "FROZEN26_SEPTEMBER_MODEL_INDEPENDENTLY_CHECKED", "UNVERIFIED_MONEY")
    require(summary["evaluation_days"] == 16 and not summary["full_month"] and summary["additional_fees_zero"], "UNKNOWN_STUDY_MODEL")
    require(summary["lock_sha256"] == sha(LOCK) and len(summary["results"]) == 26 and len(summary["portfolios"]) == 2, "INCOMPLETE_STUDY")
    require(sha(folder / "before-money.json") == summary["before_money_sha256"], "MONEY_DEFINITION_CHANGED")
    for path, digest in summary["helper_hashes"].items():
        require(sha(Path(path)) == digest, "CHECKED_CODE_CHANGED")
    files = {"before-money.json": summary["before_money_sha256"], "verification.json": sha(summary_path)}
    for r in summary["results"]:
        files[f"provider_{r['provider']}.json"] = r["file_sha256"]
    portfolios = {}
    for r in summary["portfolios"]:
        name = r["symbol"] + "_combined.json"
        files[name] = r["file_sha256"]
        p = read(folder / name)
        require(p["symbol"] == r["symbol"] and p["money"] == r["money"], "PORTFOLIO_SUMMARY_MISMATCH")
        won,lost,flat = FORMAT["wins"](p, p["money"], 1 if p["symbol"] == "BTCUSDm" else 100)
        require((won,lost,flat) == (p["counts"]["wins"],p["counts"]["losses"],p["counts"]["flat"]), "WIN_RATE_MISMATCH")
        portfolios[p["symbol"]] = p
    for name,digest in files.items():
        require(sha(folder / name) == digest, "CASE_EVIDENCE_CHANGED")
    baseline = ROOT / "local/author-portfolio-20261011/shared-results-v1/verification.json"
    require(sha(baseline) == "2cd17c74d87d987d0e0519ac02c6348acd8243d78440d4522a8c086a0ae1094e", "BASELINE_CHANGED")
    old = read(baseline)["results"]
    messages = [render(portfolios[s], next(r for r in old if r["symbol"] == s and r["phase"] == "training"))
                for s in ("BTCUSDm", "XAUUSDm")]
    audit_path = folder / "telegram-evidence.json"
    audit = {"status": "INTEGRITY_WRAPPER_FOR_VERIFIED_STUDY", "files_sha256": files, "new_money_computation": False}
    encoded_audit = json.dumps(audit, indent=2) + "\n"
    if audit_path.exists():
        require(audit_path.read_text(encoding="utf-8") == encoded_audit, "EXISTING_AUDIT_DIFFERENT")
    else:
        with audit_path.open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(encoded_audit)
    payload = {"schema": "botvang.research.telegram.1", "indicator_name": "Bộ26 kiểm riêng tháng9",
               "summary": str(summary_path), "summary_sha256": sha(summary_path),
               "audit": str(audit_path), "audit_sha256": sha(audit_path),
               "selection": str(LOCK), "selection_sha256": sha(LOCK), "messages": messages}
    encoded = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    key = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
    outbox = ROOT / "local/research-telegram/outbox/september141"
    outbox.mkdir(parents=True, exist_ok=True)
    path = outbox / (key + ".json")
    if path.exists():
        require(path.read_text(encoding="utf-8") == encoded, "EXISTING_REPORT_DIFFERENT")
    else:
        with path.open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(encoded)
    print(json.dumps({"status": "PREPARED_NOT_SENT", "path": str(path), "messages": 2}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(); parser.add_argument("--run", required=True); args = parser.parse_args()
    create(args.run)
