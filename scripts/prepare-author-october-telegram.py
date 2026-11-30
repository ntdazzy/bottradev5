"""Verify the locked4-vs26 comparison and prepare two short reports, no network."""
import argparse
import hashlib
import json
import math
import re
import runpy
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "local/author-portfolio-20261011"
STUDY = WORK / "october143"
LOCK = ROOT / "docs/research/143-october-cross-check-lock.json"
CANDIDATE = ROOT / "docs/research/142-four-source-candidate-lock.json"
FMT = runpy.run_path(str(ROOT / "scripts/prepare-research-telegram.py"), run_name="verified_format_helpers")
read, sha, require = FMT["read"], FMT["sha"], FMT["require"]


def check_result(detail, contract):
    money, counts = detail["money"], detail["counts"]
    require(money["capital_usd"] == 200 and money["lot"] == .01, "WRONG_CAPITAL_OR_LOT")
    dates = [(date(2026, 10, 1) + timedelta(days=i)).isoformat() for i in range(10)]
    require([r["date"] for r in money["daily"]] == dates, "WRONG_PERIOD")
    won, lost, flat = FMT["wins"](detail, money, contract)
    require((won, lost, flat) == (counts["wins"], counts["losses"], counts["flat"]), "WIN_COUNT_CHANGED")
    require(counts["closed"] == money["closed_trades"] and counts["open"] == money["open_trades"], "COUNT_CHANGED")
    rate = 100*won/counts["closed"] if counts["closed"] else None
    require(counts["win_rate_percent"] == rate, "WIN_RATE_CHANGED")
    for key, other in (("realized_usd", "realized_pnl_usd"), ("open_usd", "open_pnl_usd"), ("total_usd", "equity_change_usd")):
        require(math.isclose(counts[key], money[other], abs_tol=1e-7), "CASH_COUNT_MISMATCH")
    require(math.isclose(money["average_calendar_day_usd"]*10, money["equity_change_usd"], abs_tol=1e-7), "DAILY_AVERAGE_CHANGED")
    require(math.isclose(sum(r["equity_change_usd"] for r in money["daily"]), money["equity_change_usd"], abs_tol=1e-7), "DAILY_SUM_CHANGED")
    require(math.isclose(money["realized_pnl_usd"]+money["open_pnl_usd"], money["equity_change_usd"], abs_tol=1e-7), "OPEN_CASH_MISMATCH")
    funded = money["minimum_equity_usd"] > 0 and money["conservative_entry_capital_bound_usd"] < 200
    require(money["fixed_leverage_funding_bound_passed"] == funded, "FUNDING_FLAG_CHANGED")


def verdict(base, chosen):
    if not chosen["fixed_leverage_funding_bound_passed"]:
        return "Mới: thiếu vốn"
    if chosen["equity_change_usd"] < 0:
        return "Mới: lỗ"
    if chosen["equity_change_usd"] < base["equity_change_usd"]-1e-7:
        return "Mới: lãi giảm"
    if chosen["max_drawdown_usd"] > base["max_drawdown_usd"]+1e-7:
        return "Mới: sụt tăng"
    return "Mới: cải thiện kỳ này"


def render(comparison):
    old, new = (comparison["groups"][k] for k in ("control26", "candidate4"))
    a, b = old["money"], new["money"]
    symbol = comparison["symbol"]
    title = "BTC" if symbol == "BTCUSDm" else "VÀNG"
    cash = lambda x: f"{x:+.2f}"
    rate = lambda d: "-" if d["counts"]["win_rate_percent"] is None else f"{d['counts']['win_rate_percent']:.1f}%"
    rows = [["", "Bộ cũ", "Nhóm mới"],
            ["Thắng", rate(old), rate(new)],
            ["10 ngày", cash(a["equity_change_usd"]), cash(b["equity_change_usd"])],
            ["TB ngày", cash(a["average_calendar_day_usd"]), cash(b["average_calendar_day_usd"])],
            ["Sụt USD", f"{a['max_drawdown_usd']:.2f}", f"{b['max_drawdown_usd']:.2f}"],
            ["Đủ vốn?", "Có" if a["fixed_leverage_funding_bound_passed"] else "Không",
                        "Có" if b["fixed_leverage_funding_bound_passed"] else "Không"]]
    widths = [max(len(r[i]) for r in rows) for i in range(3)]
    border = lambda l, m, r: l+m.join("─"*w for w in widths)+r
    table = [border("┌","┬","┐")]
    table += ["│"+"│".join(v.ljust(widths[i]) if i==0 else v.rjust(widths[i]) for i,v in enumerate(row))+"│" for row in rows]
    table.append(border("└","┴","┘"))
    assessment = verdict(a, b)
    if not a["fixed_leverage_funding_bound_passed"]:
        note = "⚠️ Bộ cũ không đủ vốn để chạy hết kỳ."
    else:
        note = "⚠️ Nhóm mới chưa hơn bộ cũ."
    lines = [f"📊 <b>{title} · {assessment}</b>",
             "01–10/10/2026 · Vốn 200 USD · 0,01 lot",
             "<pre>"+"\n".join(table)+"</pre>",
             f"Mới sụt {b['max_drawdown_percent']:.1f}%; {new['counts']['closed']} lệnh đóng.",
             note,
             "Tiền gồm lệnh mở; chênh giá đã tính.",
             "Chưa phí khác/trượt thêm. Chưa đổi demo.",
             "Dừng/chốt giữ bản thử; không dự báo."]
    text = "\n".join(lines)
    require(len(text.splitlines()) <= 15 and max(map(len,table)) <= 42, "REPORT_TOO_LARGE")
    require(len(text.encode("utf-16-le"))//2 <= 4096, "TELEGRAM_TOO_LONG")
    return {"market": "BTC" if symbol=="BTCUSDm" else "Vang", "text": text, "parse_mode": "HTML"}


def prepare(run):
    require(re.fullmatch(r"portfolio143_[a-z0-9_]+", run) is not None, "INVALID_RUN")
    require(sha(LOCK) == "e4566c73556f738979ead94995b825e2b4baa7501b57d8acae582aa126a9e9c5", "STUDY_LOCK_CHANGED")
    require(sha(CANDIDATE) == "b4c1de400fab7df99bff8426b5af26cce3669abc228a653289ab20e7b3ee9485", "CANDIDATE_CHANGED")
    summary_path = STUDY/run/"verification.json"; folder = summary_path.parent
    summary = read(summary_path)
    require(summary["status"] == "LOCKED4_VS26_OCTOBER_CHECKED" and summary["evaluation_days"] == 10, "UNVERIFIED_STUDY")
    require(summary["additional_fees_zero"] and not summary["live_changes"] and summary["retrospective_not_forward"], "WRONG_MODEL")
    require(summary["lock_sha256"] == sha(LOCK) and summary["candidate_lock_sha256"] == sha(CANDIDATE), "DEFINITION_CHANGED")
    for path,digest in summary["helper_hashes"].items():
        require(sha(Path(path)) == digest, "MONEY_CODE_CHANGED")
    before = folder/"before-money.json"
    require(sha(before) == summary["before_money_sha256"], "MONEY_INPUT_CHANGED")
    inputs = read(before)
    source_dir = WORK/"portfolio143_sources_v1"
    require(sha(source_dir/"verification.json") == inputs["source_gate_sha256"], "SOURCE_GATE_CHANGED")
    require(sha(STUDY/"data/receipt.json") == inputs["data_receipt_sha256"], "DATA_RECEIPT_CHANGED")
    source_gate = read(source_dir/"verification.json")
    prepared = read(source_dir/"prepared.json")
    require(source_gate["status"] == "ALL_PORTFOLIO_INTEGRATION_CHECKS_MATCH" and source_gate["prepared_sha256"] == sha(source_dir/"prepared.json"), "SOURCE_NOT_CHECKED")
    for path,digest in {**prepared["sources"], **prepared["upstream_checks"]}.items():
        require(sha(Path(path)) == digest, "CHECKED_SOURCE_CHANGED")
    files = {"verification.json": sha(summary_path), "before-money.json": sha(before)}
    members = {r["id"] for r in read(CANDIDATE)["members"]}
    require(members == {6,8,17,18} and len(summary["results"]) == 26, "WRONG_MEMBERS")
    cases = {}
    for r in summary["results"]:
        name = f"provider_{r['provider']}.json"; path = folder/name
        require(sha(path) == r["file_sha256"], "CASE_CHANGED")
        d = read(path); contract = 1 if d["symbol"]=="BTCUSDm" else 100
        require(d["provider"] not in cases, "DUPLICATE_MEMBER")
        require(d["selected"] == (d["provider"] in members), "SELECTION_CHANGED")
        require(all(d[k] == r[k] for k in ("provider","name","symbol","selected","counts","money","by_side")), "CASE_SUMMARY_CHANGED")
        check_result(d, contract); cases[d["provider"]] = d
        files[name] = r["file_sha256"]
    require(set(cases) == set(range(1,27)), "MEMBER_MISSING")
    require({r["symbol"] for r in summary["comparisons"]} == {"XAUUSDm","BTCUSDm"} and len(summary["comparisons"])==2, "MARKET_MISSING")
    comparisons = {}
    for comparison in summary["comparisons"]:
        symbol = comparison["symbol"]
        for label,g in comparison["groups"].items():
            require(label in ("control26","candidate4"), "UNKNOWN_GROUP")
            name = f"{symbol}_{label}.json"; path = folder/name
            require(sha(path) == g["file_sha256"], "COMBINED_CHANGED")
            d = read(path); check_result(d, 1 if symbol=="BTCUSDm" else 100)
            require(all(d[k] == g[k] for k in ("symbol","group","money","counts","by_side")), "COMBINED_SUMMARY_CHANGED")
            wanted = [{**t,"provider":c["provider"],"method":c["name"]} for c in cases.values()
                      if c["symbol"]==symbol and (label=="control26" or c["provider"] in members) for t in c["trades"]]
            wanted.sort(key=lambda t:(t["entry_index"],t["method"]))
            require(d["trades"] == wanted, "COMBINED_MEMBERSHIP_DIFFERS")
            files[name] = g["file_sha256"]
        require(set(comparison["groups"]) == {"control26","candidate4"}, "GROUP_MISSING")
        a,b = (comparison["groups"][k]["money"] for k in ("control26","candidate4"))
        require(math.isclose(b["equity_change_usd"]-a["equity_change_usd"], comparison["profit_change_usd"], abs_tol=1e-7), "WRONG_COMPARISON")
        require(math.isclose(b["max_drawdown_usd"]-a["max_drawdown_usd"], comparison["drawdown_change_usd"], abs_tol=1e-7), "WRONG_DRAWDOWN_COMPARISON")
        comparisons[symbol] = comparison
    audit = {"status":"OCTOBER_REPORT_FIELDS_AND_MEMBERSHIP_CHECKED", "files_sha256":files, "new_money_computation":False}
    audit_path = folder/"telegram-evidence.json"
    def save_once(path, text):
        if path.exists():
            require(path.read_text(encoding="utf-8") == text, "EXISTING_OUTPUT_DIFFERS")
        else:
            with path.open("x",encoding="utf-8",newline="\n") as handle: handle.write(text)
    save_once(audit_path, json.dumps(audit,indent=2)+"\n")
    payload = {"schema":"botvang.research.telegram.1","indicator_name":"So nhóm4 với bộ26:01-10/10",
               "summary":str(summary_path),"summary_sha256":sha(summary_path),
               "audit":str(audit_path),"audit_sha256":sha(audit_path),
               "selection":str(CANDIDATE),"selection_sha256":sha(CANDIDATE),
               "messages":[render(comparisons[s]) for s in ("BTCUSDm","XAUUSDm")]}
    encoded = json.dumps(payload,ensure_ascii=False,indent=2)+"\n"
    outbox = ROOT/"local/research-telegram/outbox/october143"; outbox.mkdir(parents=True,exist_ok=True)
    path = outbox/(hashlib.sha256(encoded.encode("utf-8")).hexdigest()+".json")
    save_once(path, encoded)
    print(json.dumps({"status":"PREPARED_NOT_SENT","path":str(path),"messages":2,"result_files_checked":len(files)}))


if __name__ == "__main__":
    parser=argparse.ArgumentParser(); parser.add_argument("--run",required=True); args=parser.parse_args()
    prepare(args.run)
