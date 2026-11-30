"""Render every verified historical position without recalculating its outcome."""
import argparse
import json
import runpy
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT/"local/author-portfolio-20261011"
H=runpy.run_path(str(ROOT/"scripts/audit-author-price-path.py"),run_name="verified_price_chart")
read,write,sha=H["read"],H["write"],H["sha"]


def main(diagnosis,run):
    source=WORK/diagnosis/"verification.json";record=read(source)
    assert record["status"]=="ACTUAL_DEMO_PRICE_PATHS_AND_EXECUTION_CHECKED"
    for path,digest in record["inputs_sha256"].items():
        assert sha(path)==digest,path
    quote_path=next(Path(p) for p in record["inputs_sha256"] if Path(p).name=="quotes.csv")
    values=np.loadtxt(quote_path,delimiter=",",skiprows=1,dtype=[("ms","<i8"),("bid","<f8"),("ask","<f8"),("flags","<u4")])
    out=WORK/run;out.mkdir(exist_ok=False)
    names={4:"Phá vùng, kiểm tra lại",5:"Đảo chiều 1-2-3",7:"Co hẹp rồi bật lại",10:"Ba nến đảo chiều",11:"Tiếp diễn kênh giá",12:"Vượt nến phản ứng"}
    definitions={d["id"]:d for d in read(WORK/"code-isolation.json")["catalogue"]}
    lines=["# Các Lệnh BTC Đã Đóng", "", "16 lệnh đã kiểm từ sàn: 4 thắng, 12 thua, tổng -47,00 USD đã gồm phí.",
           "Mỗi hình có giá vào, dừng/chốt đã dùng và giá ra. Phần xám là sau khi đã đóng, chỉ để xem lại.", "",
           "| Giờ vào (Việt Nam) | Phương pháp | Hướng | Lot | Lãi/lỗ USD | Đường giá |",
           "|---|---|---|---:|---:|---|"]
    figures=[]
    for i,t in enumerate(record["trades"],1):
        image=out/f"trade_{i:02d}.png"
        H["chart"](values,t,image)
        label=names.get(definitions[t["provider"]]["source"],t["method"])+f" / {t['minutes']} phút"
        lines.append(f"| {t['entry_time_vn'][8:10]}/{t['entry_time_vn'][5:7]} {t['entry_time_vn'][11:16]} | {label} | {'MUA' if t['side']==1 else 'BÁN'} | {float(t['volume']):.2f} | {float(t['net']):+.2f} | [Lệnh {i}]({image.as_posix()}) |")
        figures.append({"token":t["token"],"path":str(image),"sha256":sha(image)})
    lines.extend(["", "## Vị Thế Chưa Đóng", "", "Tách riêng, không tính vào tỷ lệ thắng của 16 lệnh trên."])
    for i,t in enumerate(record["open_positions"],1):
        image=out/f"still_open_{i}.png"
        H["chart"](values,t,image)
        lines.append(f"\n[Giá quanh lệnh đang mở theo lần đọc 15:30 ngày 12/10]({image.as_posix()})")
        figures.append({"token":t["token"],"path":str(image),"sha256":sha(image)})
    index=out/"CAC_LENH_DA_DONG.md"
    with index.open("x",encoding="utf-8",newline="\n") as handle:handle.write("\n".join(lines)+"\n")
    write(out/"verification.json",{"status":"ALL_VERIFIED_CLOSED_TRADES_RENDERED","closed":len(record["trades"]),
          "open":len(record["open_positions"]),"source":str(source),"source_sha256":sha(source),
          "renderer_sha256":sha(Path(__file__)),"figures":figures,"index":str(index),"index_sha256":sha(index),
          "new_money_computation":False})
    print({"closed_charts":len(record["trades"]),"open_charts":len(record["open_positions"]),"index":str(index)})


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--diagnosis",required=True);p.add_argument("--run",required=True)
    a=p.parse_args();main(a.diagnosis,a.run)
