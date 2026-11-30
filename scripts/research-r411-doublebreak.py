# Nghiên cứu 411: phá 2 mốc -> hồi về mốc B -> vùng chờ.
# Chỉ đọc dữ liệu MT5 đã xuất; không gửi lệnh.
from __future__ import annotations
import argparse, csv, importlib.util, sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("r411map", ROOT/"scripts/research-r411-map.py")
M = importlib.util.module_from_spec(SPEC)
sys.modules["r411map"] = M
SPEC.loader.exec_module(M)

# M15 là khung vào lệnh thấp nhất được tài liệu 411 nêu; vùng lớn vẫn lấy M30/H1/H4/D1.
TF_ORDER = ["M15", "M30", "H1", "H4", "D1"]

@dataclass
class Pivot:
    side: int       # +1 high, -1 low
    index: int
    known: int
    price: float

@dataclass
class Setup411:
    tf: str
    direction: int  # +1 BUY, -1 SELL
    a: Pivot
    b: Pivot
    p1: Pivot
    p2: Pivot
    ready: int
    break1: int = -1
    break2: int = -1
    touch: int = -1

def extract_pivots(b, n: int) -> list[Pivot]:
    # Giữ mọi pivot và sắp theo lúc nó thật sự được biết, không sửa lịch sử bằng pivot tương lai.
    raw: list[Pivot] = []
    for i in range(n, len(b)-n):
        if M.pivot_high(b, i, n):
            raw.append(Pivot(+1, i, i+n, b[i].h))
        if M.pivot_low(b, i, n):
            raw.append(Pivot(-1, i, i+n, b[i].l))
    raw.sort(key=lambda p: (p.known, p.index, -p.side))
    return raw

def find_shapes(tf: str, piv: list[Pivot]) -> list[Setup411]:
    # Dựng cấu trúc theo dòng thời gian. Pivot cùng phía mới chỉ thay "đầu mút hiện tại",
    # các setup đã biết trước đó vẫn được giữ nguyên để không repaint.
    out: list[Setup411] = []; view: list[Pivot] = []; emitted=set()
    for p in piv:
        if view and view[-1].side == p.side:
            more = p.price > view[-1].price if p.side > 0 else p.price < view[-1].price
            if not more: continue
            view[-1] = p
        else:
            view.append(p)
            if len(view) > 8: view = view[-8:]
        if len(view) < 4: continue
        q=view[-4:]; sides=[x.side for x in q]
        direction=0
        if sides==[-1,+1,-1,+1] and q[2].price>q[0].price: direction=-1
        elif sides==[+1,-1,+1,-1] and q[2].price<q[0].price: direction=+1
        if not direction: continue
        key=(direction,)+(tuple(x.index for x in q))
        if key in emitted: continue
        emitted.add(key)
        out.append(Setup411(tf,direction,q[0],q[2],q[1],q[3],p.known))
    return out

def advance_setups(b, setups: list[Setup411], max_wait: int) -> None:
    for s in setups:
        end = min(len(b), s.ready + max_wait + 1)
        for j in range(s.ready+1, end):
            x = b[j]
            if s.direction < 0:
                if s.break1 < 0 and x.l < s.b.price:
                    s.break1 = j
                if s.break1 >= 0 and s.break2 < 0 and x.l < s.a.price:
                    s.break2 = j
                    continue
                if s.break2 >= 0 and j > s.break2 and x.h >= s.b.price:
                    s.touch = j
                    break
            else:
                if s.break1 < 0 and x.h > s.b.price:
                    s.break1 = j
                if s.break1 >= 0 and s.break2 < 0 and x.h > s.a.price:
                    s.break2 = j
                    continue
                if s.break2 >= 0 and j > s.break2 and x.l <= s.b.price:
                    s.touch = j
                    break

def reaction_after_touch(b, s: Setup411, atr, horizon: int = 12):
    if s.touch < 0:
        return None
    a = max(atr[s.touch], 1e-9)
    entry = s.b.price
    end = min(len(b), s.touch+horizon+1)
    if s.direction < 0:
        favorable = max((entry-x.l) for x in b[s.touch:end])
        adverse = max((x.h-entry) for x in b[s.touch:end])
    else:
        favorable = max((x.h-entry) for x in b[s.touch:end])
        adverse = max((entry-x.l) for x in b[s.touch:end])
    return favorable/a, adverse/a

def setup_row(b, s: Setup411, atr):
    rr = reaction_after_touch(b,s,atr)
    state = "SHAPE"
    if s.break1 >= 0: state = "BREAK1"
    if s.break2 >= 0: state = "FRESH" if s.touch < 0 else "USED"
    a_atr = max(atr[s.b.index],1e-9)
    span = abs(s.a.price-s.b.price)/a_atr
    peaks = abs(s.p1.price-s.p2.price)/a_atr
    return {
        "tf":s.tf,"side":"BUY" if s.direction>0 else "SELL","state":state,
        "A":round(s.a.price,3),"B":round(s.b.price,3),
        "p1":round(s.p1.price,3),"p2":round(s.p2.price,3),
        "ab_atr":round(span,3),"p1p2_atr":round(peaks,3),
        "shape_known":b[s.ready].t.isoformat(sep=" "),
        "break1":b[s.break1].t.isoformat(sep=" ") if s.break1>=0 else "",
        "break2":b[s.break2].t.isoformat(sep=" ") if s.break2>=0 else "",
        "touch":b[s.touch].t.isoformat(sep=" ") if s.touch>=0 else "",
        "mfe12_atr":round(rr[0],3) if rr else "",
        "mae12_atr":round(rr[1],3) if rr else ""}

def write_csv(path: Path, rows: list[dict]):
    path.parent.mkdir(parents=True,exist_ok=True)
    if not rows:
        path.write_text("",encoding="utf-8"); return
    with path.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)

def main() -> int:
    ap=argparse.ArgumentParser()
    ap.add_argument("--common",default=str(Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411"))
    ap.add_argument("--out",default=str(ROOT/"local/r411-doublebreak"))
    ap.add_argument("--bars",type=int,default=6000)
    ap.add_argument("--pivot",type=int,default=3)
    ap.add_argument("--max-wait",type=int,default=900)
    args=ap.parse_args()
    common,out=Path(args.common),Path(args.out)
    rows=[]; summary=[]
    for tf in TF_ORDER:
        b=M.load_bars(common/f"candles_XAUUSDm_{tf}.csv",args.bars)
        atr=M.wilder_atr(b)
        piv=extract_pivots(b,args.pivot)
        ss=find_shapes(tf,piv)
        advance_setups(b,ss,args.max_wait)
        rr=[setup_row(b,s,atr) for s in ss]
        rows.extend(rr)
        counts={k:sum(1 for r in rr if r['state']==k) for k in ('SHAPE','BREAK1','FRESH','USED')}
        used=[r for r in rr if r['state']=='USED']
        summary.append({"tf":tf,"bars":len(b),"pivots":len(piv),"setups":len(ss),**counts,
                        "react_0.5ATR_pct":round(100*sum(float(r['mfe12_atr'])>=0.5 for r in used)/len(used),1) if used else 0,
                        "react_1ATR_pct":round(100*sum(float(r['mfe12_atr'])>=1.0 for r in used)/len(used),1) if used else 0})
    write_csv(out/"setups.csv",rows)
    write_csv(out/"summary.csv",summary)
    print(f"done setups={len(rows)} out={out}")
    for r in summary: print(r)
    return 0

if __name__=='__main__':
    raise SystemExit(main())
