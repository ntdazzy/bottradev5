"""Report verified demo diagnosis and a separately read flat gold account."""
import argparse
import hashlib
import json
import runpy
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT/"local/author-portfolio-20261011"
H=runpy.run_path(str(ROOT/"scripts/check-author-demo-source.py"),run_name="diagnosis_report_io")
read,write,sha,rows=H["read"],H["write"],H["sha"],H["rows"]


def table(pairs):
    widths=[max(len(r[i]) for r in pairs) for i in range(2)]
    edge=lambda a,b,c:a+b.join("─"*w for w in widths)+c
    return [edge("┌","┬","┐")]+["│"+r[0].ljust(widths[0])+"│"+r[1].rjust(widths[1])+"│" for r in pairs]+[edge("└","┴","┘")]


def main(run,source_run,gold_probe):
    folder=WORK/run;summary_path=folder/"verification.json";v=read(summary_path)
    assert v["status"]=="ACTUAL_DEMO_PRICE_PATHS_AND_EXECUTION_CHECKED"
    for path,digest in v["inputs_sha256"].items():
        assert sha(path)==digest,path
    source_path=WORK/source_run/"source-verification.json";source=read(source_path)
    assert source["status"]=="LIVE_DAY_SOURCE_AND_JOURNAL_MATCH" and not source["failures"]
    assert sum(r["logged_signals"] for r in source["checks"])==17
    gold_launch=read(WORK/gold_probe/"launch.json")
    gold={r["key"]:r["value"] for r in rows(gold_launch["output"]) if r["key"]!="owned_deal_b64"}
    assert gold["demo"]=="true" and gold["connected"]=="1" and gold["account_last4"]=="6162" and gold["positions"]=="0"
    total=v["closed_summary"];n=total["closed"];rate=100*total["wins"]/n
    fixed=[t for t in v["trades"] if float(t["net"])<0 and t["path"]["risk_price"] is not None]
    reached=sum(t["path"]["max_favorable_r"]>=1 for t in fixed)
    assert n==len(v["trades"]) and len(v["open_positions"])==1
    net=float(total["net"]);floating=v["open_positions"][0]["net"]
    btc=["📉 <b>BTC · demo đang lỗ</b>","11–12/10/2026 · Lot 0,01–0,03", "Lệnh mở: lần đọc 15:30 ngày 12/10.",
         "<pre>"+"\n".join(table([["Đã đóng",str(n)],["Thắng",f"{rate:.1f}%"],["Đã chốt",f"{net:+.2f} USD"],
               ["Còn mở",f"{floating:+.2f} USD*"],["Sụt từ đỉnh","chưa đo"]]))+"</pre>",
         f"{reached}/{len(fixed)} lệnh thua có dừng từng lời 1R.","EA đã dừng từ 13:02; chưa bật lại.",
         "Tiền đóng gồm phí; *mở trước phí mở.","17 dấu khớp nguồn; đã xem đường giá."]
    gold_text=["🔎 <b>VÀNG · hiện không có lệnh</b>","Demo 6162 · Lần đọc ngày 12/10/2026",
               "<pre>"+"\n".join(table([["Vị thế mở","0"],["Số dư",gold["balance"]+" USD"],["Bot chỉ báo mới","chưa bật"]]))+"</pre>",
               "Chưa có tỷ lệ thắng/lãi demo để báo.","Máy thử và kết quả cũ được báo riêng."]
    assert len(btc and "\n".join(btc).splitlines())<=15 and len("\n".join(gold_text).splitlines())<=15
    evidence={"verification.json":sha(summary_path),"events-snapshot.csv":sha(folder/"events-snapshot.csv")}
    audit_path=folder/"telegram-demo-evidence.json"
    write(audit_path,{"status":"ACTUAL_DEMO_REPORT_CHECKED","files_sha256":evidence,
                     "source_check_path":str(source_path),"source_check_sha256":sha(source_path),
                     "gold_probe_path":gold_launch["output"],"gold_probe_sha256":sha(gold_launch["output"])})
    lock=ROOT/"docs/research/145-live-price-path-lock.json"
    payload={"schema":"botvang.research.telegram.1","indicator_name":"Đường giá lệnh demo11-12/10",
             "summary":str(summary_path),"summary_sha256":sha(summary_path),"audit":str(audit_path),"audit_sha256":sha(audit_path),
             "selection":str(lock),"selection_sha256":sha(lock),"messages":[
                 {"market":"BTC","text":"\n".join(btc),"parse_mode":"HTML"},
                 {"market":"Vang","text":"\n".join(gold_text),"parse_mode":"HTML"}]}
    text=json.dumps(payload,ensure_ascii=False,indent=2)+"\n"
    out=ROOT/"local/research-telegram/outbox/demo145";out.mkdir(exist_ok=True,parents=True)
    path=out/(hashlib.sha256(text.encode()).hexdigest()+".json")
    with path.open("x",encoding="utf-8",newline="\n") as handle:handle.write(text)
    print({"status":"PREPARED_NOT_SENT","messages":2,"path":str(path)})


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--run",required=True);p.add_argument("--source-run",required=True);p.add_argument("--gold-probe",required=True)
    a=p.parse_args();main(a.run,a.source_run,a.gold_probe)
