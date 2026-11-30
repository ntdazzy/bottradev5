"""Prepare concise protection comparisons from verified records only."""
import argparse
import hashlib
import json
import math
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
H = runpy.run_path(str(ROOT/"scripts/check-author-demo-source.py"), run_name="report_io")
read, write, sha = H["read"], H["write"], H["sha"]
WORK = ROOT/"local/author-portfolio-20261011"
LOCK = ROOT/"docs/research/144-profit-protection-lock.json"


def render(symbol, records):
    get = lambda period, policy: next(r for r in records if r["period"] == period and r["symbol"] == symbol and
                                     r["group"] == "candidate4" and r["lot"] == .03 and r["policy"] == policy)
    gold = symbol == "XAUUSDm"
    chosen = [get(p, "partial50") for p in ("september", "october")]
    rows = [["Kỳ", "Cũ USD", "Mới USD", "Sụt mới"]]
    for period, label, new in zip(("september", "october"), ("15-30/9", "1-10/10"), chosen):
        old = get(period, "original")["money"]
        rows.append([label, f"{old['equity_change_usd']:+.2f}" if old["fixed_leverage_funding_bound_passed"] else "Thiếu vốn",
                     f"{new['money']['equity_change_usd']:+.2f}", f"{new['money']['max_drawdown_percent']:.1f}%"])
    widths = [max(len(r[i]) for r in rows) for i in range(4)]
    edge = lambda a,b,c: a+b.join("─"*w for w in widths)+c
    table = [edge("┌", "┬", "┐")]+["│"+"│".join(v.rjust(widths[i]) for i,v in enumerate(row))+"│" for row in rows]+[edge("└", "┴", "┘")]
    title = "VÀNG · sụt giảm, lãi giảm" if gold else "BTC · chưa cải thiện"
    lines = ["📊 <b>"+title+"</b>", "Nhóm đề xuất · Vốn 200 USD · 0,03 lot", "<pre>"+"\n".join(table)+"</pre>",
             "Thắng mới: "+" | ".join(f"{r['win_rate_percent']:.1f}%" for r in chosen),
             "TB ngày USD: "+" | ".join(f"{r['money']['average_calendar_day_usd']:+.2f}" for r in chosen),
             "⚠️ Vẫn sụt rất lớn." if gold else "⚠️ Mức sụt tăng ở cả hai kỳ.",
             "Đạt 1R: dời dừng về giá vào.",
             "Chọn 50%; sàn cho chốt 0,01/0,03 lot.",
             "Chênh giá đã tính; phí bổ sung 0.",
             "Mô phỏng giá; chưa tính độ trễ xử lý.",
             "Tiền gồm lệnh mở. Chưa đổi bot demo."]
    text = "\n".join(lines)
    assert len(text.splitlines()) <= 15
    return {"market": "Vang" if gold else "BTC", "text": text, "parse_mode": "HTML"}


def prepare(run):
    folder = WORK/run
    summary_path = folder/"verification.json"
    v = read(summary_path)
    assert v["status"] == "PROFIT_PROTECTION_RETROSPECTIVE_CHECKED" and len(v["results"]) == 80
    assert v["lock_sha256"] == sha(LOCK) and v["prefix_checks"] == 5050
    for path, digest in v["files_sha256"].items():
        assert sha(path) == digest, path
    files = {"verification.json": sha(summary_path), "before-money.json": v["before_money_sha256"],
             "loss-direction-diagnostic.json": v["diagnostic_sha256"]}
    for r in v["results"]:
        path = Path(r["path"])
        assert path.parent == folder and sha(path) == r["sha256"]
        d = read(path)
        assert all(d[k] == value for k, value in r.items() if k not in ("path", "sha256"))
        assert math.isclose(sum(p["net_usd"] for p in d["positions"]), d["money"]["equity_change_usd"], abs_tol=1e-7)
        assert d["closed_positions"] == sum(p["closed"] for p in d["positions"])
        if r["lot"] == .01:
            assert r["partial_closed"] == 0
        files[path.name] = r["sha256"]
    audit_path = folder/"telegram-evidence.json"
    write(audit_path, {"status": "PROTECTION_REPORT_FIELDS_CHECKED", "files_sha256": files})
    payload = {"schema": "botvang.research.telegram.1", "indicator_name": "Dời dừng và chốt một phần 1R",
               "summary": str(summary_path), "summary_sha256": sha(summary_path), "audit": str(audit_path),
               "audit_sha256": sha(audit_path), "selection": str(LOCK), "selection_sha256": sha(LOCK),
               "messages": [render(s, v["results"]) for s in ("BTCUSDm", "XAUUSDm")]}
    text = json.dumps(payload, ensure_ascii=False, indent=2)+"\n"
    outbox = ROOT/"local/research-telegram/outbox/protection144"
    outbox.mkdir(exist_ok=True, parents=True)
    path = outbox/(hashlib.sha256(text.encode()).hexdigest()+".json")
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    print({"status": "PREPARED_NOT_SENT", "messages": 2, "path": str(path)})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True)
    prepare(parser.parse_args().run)
