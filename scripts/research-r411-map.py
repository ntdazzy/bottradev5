# Nghiên cứu bản đồ vùng theo Secret Of 411 + Rare SnR.
# Chỉ đọc CSV nến đã xuất từ MT5, không gửi lệnh và không sửa bot sản xuất.
from __future__ import annotations
import argparse, csv, json, math
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path

TF_ORDER = ["M30", "H1", "H4", "D1"]
TF_WEIGHT = {"M30": 1, "H1": 2, "H4": 3, "D1": 4}

@dataclass
class Bar:
    t: datetime
    o: float
    h: float
    l: float
    c: float

@dataclass
class Zone:
    tf: str
    family: str
    role: int              # +1 hỗ trợ/BẬT BUY, -1 kháng cự/BẬT SELL
    bottom: float
    top: float
    level: float
    origin: int
    known: int
    atr: float
    strength: float = 0.0
    important: bool = False
    fresh: bool = True
    touches: int = 0
    flips: int = 0
    last_event: int = -1
def load_bars(path: Path, max_bars: int) -> list[Bar]:
    rows: list[Bar] = []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            rows.append(Bar(datetime.strptime(r["time"], "%Y.%m.%d %H:%M:%S"),
                            float(r["open"]), float(r["high"]),
                            float(r["low"]), float(r["close"])))
    return rows[-max_bars:] if max_bars > 0 else rows

def wilder_atr(b: list[Bar], n: int = 14) -> list[float]:
    tr = [0.0] * len(b)
    for i, x in enumerate(b):
        prev = b[i-1].c if i else x.c
        tr[i] = max(x.h-x.l, abs(x.h-prev), abs(x.l-prev))
    out = [0.0] * len(b)
    if not b:
        return out
    seed = sum(tr[:min(n, len(tr))]) / min(n, len(tr))
    for i in range(len(b)):
        if i < n:
            out[i] = sum(tr[:i+1]) / (i+1)
        elif i == n:
            out[i] = seed
        else:
            out[i] = (out[i-1] * (n-1) + tr[i]) / n
    return out

def bull(x: Bar) -> bool: return x.c > x.o
def bear(x: Bar) -> bool: return x.c < x.o

def pivot_high(b: list[Bar], p: int, n: int) -> bool:
    return all(b[p].h >= b[p-k].h and b[p].h > b[p+k].h for k in range(1, n+1))

def pivot_low(b: list[Bar], p: int, n: int) -> bool:
    return all(b[p].l <= b[p-k].l and b[p].l < b[p+k].l for k in range(1, n+1))
def detect_swings(tf: str, b: list[Bar], atr: list[float], n: int, major_n: int, min_depart: float) -> list[Zone]:
    out: list[Zone] = []
    m = max(n, major_n)
    for p in range(m, len(b)-m):
        known = p + m
        a = max(atr[p], 1e-9)
        if pivot_high(b, p, m):
            depart = (b[p].h - min(x.l for x in b[p+1:known+1])) / a
            if depart >= min_depart:
                body_hi = max(b[p].o, b[p].c)
                out.append(Zone(tf, "SWING_HIGH", -1, body_hi, b[p].h, b[p].h,
                                p, known, a, depart, True))
        if pivot_low(b, p, m):
            depart = (max(x.h for x in b[p+1:known+1]) - b[p].l) / a
            if depart >= min_depart:
                body_lo = min(b[p].o, b[p].c)
                out.append(Zone(tf, "SWING_LOW", +1, b[p].l, body_lo, b[p].l,
                                p, known, a, depart, True))
    return out

def detect_clusters(tf: str, b: list[Bar], atr: list[float], n: int = 3,
                    lookback: int = 180, tol_atr: float = 0.18) -> list[Zone]:
    # Cụm nhiều đỉnh/đáy ngang nhau: dùng để bắt các vùng kiểu "3 đỉnh H4" mà một pivot lớn đơn lẻ có thể bỏ sót.
    piv = {+1: [], -1: []}
    for p in range(n, len(b)-n):
        a = max(atr[p], 1e-9)
        if pivot_high(b,p,n):
            dep = (b[p].h-min(x.l for x in b[p+1:p+n+1]))/a
            if dep >= 0.6: piv[-1].append((p,b[p].h,max(b[p].o,b[p].c),dep))
        if pivot_low(b,p,n):
            dep = (max(x.h for x in b[p+1:p+n+1])-b[p].l)/a
            if dep >= 0.6: piv[+1].append((p,b[p].l,min(b[p].o,b[p].c),dep))
    out=[]
    for role, pts in piv.items():
        clusters=[]
        for pt in pts:
            p,price,body,dep=pt; hit=None
            for c in reversed(clusters):
                if p-c[-1][0] > lookback: break
                center=sum(x[1] for x in c)/len(c)
                if abs(price-center) <= tol_atr*max(atr[p],1e-9): hit=c; break
            if hit is None: clusters.append([pt])
            else: hit.append(pt)
        need = 2 if tf in ("H4","D1") else 3
        for c in clusters:
            if len(c) < need: continue
            p0,pn=c[0][0],c[-1][0]; known=pn+n
            if known>=len(b): continue
            level=sum(x[1] for x in c)/len(c)
            a_now=max(atr[pn],1e-9)
            prices=[x[1] for x in c]
            # Cụm đỉnh/đáy là vùng quanh các cực trị lặp lại, không lấy cả thân nến vì sẽ thành dải quá rộng.
            if role<0:
                bottom=min(prices)-0.05*a_now; top=max(prices); fam="CLUSTER_HIGH"
            else:
                bottom=min(prices); top=max(prices)+0.05*a_now; fam="CLUSTER_LOW"
            strength=len(c)+sum(x[3] for x in c)/len(c)
            out.append(Zone(tf,fam,role,bottom,top,level,p0,known,a_now,strength,True))
    return out

def detect_clusters_versioned(tf: str, b: list[Bar], atr: list[float], n: int = 3,
                              lookback: int = 180, tol_atr: float = 0.18) -> list[Zone]:
    # Bản live/prefix-safe: mỗi pivot mới làm cụm đủ chuẩn sẽ tạo một phiên bản mới.
    # Không dùng pivot tương lai để sửa lại phiên bản đã từng biết.
    piv={+1:[],-1:[]}
    for p in range(n,len(b)-n):
        a=max(atr[p],1e-9)
        if pivot_high(b,p,n):
            dep=(b[p].h-min(x.l for x in b[p+1:p+n+1]))/a
            if dep>=0.6: piv[-1].append((p,b[p].h,max(b[p].o,b[p].c),dep))
        if pivot_low(b,p,n):
            dep=(max(x.h for x in b[p+1:p+n+1])-b[p].l)/a
            if dep>=0.6: piv[+1].append((p,b[p].l,min(b[p].o,b[p].c),dep))
    out=[]
    for role,pts in piv.items():
        clusters=[]; need=2 if tf in ("H4","D1") else 3
        for pt in pts:
            p,price,body,dep=pt; eligible=[]
            for c in clusters:
                if p-c[-1][0]>lookback: continue
                center=sum(x[1] for x in c)/len(c)
                if abs(price-center)<=tol_atr*max(atr[p],1e-9): eligible.append((abs(price-center),-c[-1][0],c))
            if eligible: hit=min(eligible,key=lambda x:(x[0],x[1]))[2]; hit.append(pt)
            else: hit=[pt]; clusters.append(hit)
            if len(hit)<need: continue
            c=hit; p0,pn=c[0][0],c[-1][0]; known=pn+n
            if known>=len(b): continue
            prices=[x[1] for x in c]; level=sum(prices)/len(prices); a_now=max(atr[pn],1e-9)
            bottom=min(prices)-0.05*a_now if role<0 else min(prices)
            top=max(prices) if role<0 else max(prices)+0.05*a_now
            fam="CLUSTER_HIGH" if role<0 else "CLUSTER_LOW"
            strength=len(c)+sum(x[3] for x in c)/len(c)
            out.append(Zone(tf,fam,role,bottom,top,level,p0,known,a_now,strength,True))
    return out

def latest_cluster_versions(zones: list[Zone]) -> list[Zone]:
    latest={}
    for z in zones:
        key=(z.tf,z.family,z.origin,z.role)
        if key not in latest or z.known>latest[key].known: latest[key]=z
    return list(latest.values())

def detect_rare(tf: str, b: list[Bar], atr: list[float], doji_frac: float,
                momentum_atr: float) -> list[Zone]:
    out: list[Zone] = []
    for i in range(1, len(b)):
        a, z = b[i-1], b[i]
        aa = max(atr[i-1], 1e-9)
        pair_strength = max(abs(a.c-a.o), abs(z.c-z.o)) / aa
        if bear(a) and bull(z):
            out.append(Zone(tf, "CLASSIC_V", +1, a.c, a.c, a.c, i-1, i, aa, pair_strength))
        elif bull(a) and bear(z):
            out.append(Zone(tf, "CLASSIC_A", -1, a.c, a.c, a.c, i-1, i, aa, pair_strength))
        elif bull(a) and bull(z):
            lo, hi = sorted((z.l, a.h))
            out.append(Zone(tf, "GAP_BULL", +1, lo, hi, a.c, i-1, i, aa, pair_strength))
        elif bear(a) and bear(z):
            lo, hi = sorted((a.l, z.h))
            out.append(Zone(tf, "GAP_BEAR", -1, lo, hi, a.c, i-1, i, aa, pair_strength))
    for i in range(1, len(b)-1):
        p, d, q = b[i-1], b[i], b[i+1]
        rng = max(d.h-d.l, 1e-9)
        is_doji = abs(d.c-d.o) <= doji_frac * rng
        pa = max(atr[i-1], 1e-9)
        qa = max(atr[i+1], 1e-9)
        p_mom = abs(p.c-p.o) >= momentum_atr * pa
        q_mom = abs(q.c-q.o) >= momentum_atr * qa
        if is_doji and p_mom and q_mom and bull(p) and bull(q) and q.c > d.h:
            out.append(Zone(tf, "DOJI_BULL", +1, d.l, d.h, q.o,
                            i, i+1, max(atr[i], 1e-9), abs(q.c-q.o)/qa))
        if is_doji and p_mom and q_mom and bear(p) and bear(q) and q.c < d.l:
            out.append(Zone(tf, "DOJI_BEAR", -1, d.l, d.h, q.o,
                            i, i+1, max(atr[i], 1e-9), abs(q.c-q.o)/qa))
    return out

def intersects(a: Zone, z: Zone, pad: float = 0.0) -> bool:
    return a.top + pad >= z.bottom and z.top + pad >= a.bottom

def lifecycle(b: list[Bar], zones: list[Zone], max_age: int) -> None:
    # Theo Rare SnR: râu chạm làm mất fresh; thân đóng qua mức thì đổi vai.
    for z in zones:
        stop = min(len(b), z.known + max_age + 1)
        last_side = z.role
        for j in range(z.known + 1, stop):
            x = b[j]
            touched = x.h >= z.bottom and x.l <= z.top
            if touched:
                z.touches += 1
                z.fresh = False
                z.last_event = j
            if last_side > 0 and x.c < z.level:
                last_side = -1; z.role = -1; z.flips += 1; z.fresh = True; z.touches = 0; z.last_event = j
            elif last_side < 0 and x.c > z.level:
                last_side = +1; z.role = +1; z.flips += 1; z.fresh = True; z.touches = 0; z.last_event = j
def score_candidates(all_by_tf: dict[str, list[Zone]], bars_by_tf: dict[str, list[Bar]], max_age: int) -> list[dict]:
    active: list[Zone] = []
    for tf, zones in all_by_tf.items():
        last = len(bars_by_tf[tf]) - 1
        active.extend(z for z in zones if z.fresh and last - z.known <= max_age)
    swings = [z for z in active if z.important]

    def near_swing(z: Zone) -> bool:
        for s in swings:
            if s is z or s.role != z.role:
                continue
            # Chỉ cho vùng cùng khung hoặc khung lớn hơn xác nhận vùng nhỏ hơn.
            if TF_WEIGHT[s.tf] < TF_WEIGHT[z.tf]:
                continue
            pad = 0.05 * min(z.atr, s.atr)
            if intersects(z, s, pad):
                return True
        return False

    core: list[Zone] = []
    for z in active:
        if z.important:
            core.append(z); continue
        if z.flips > 6:
            continue
        near = near_swing(z)
        # Classic/GAP thô xuất hiện rất nhiều. Chỉ nâng thành vùng chờ khi có lực đủ và trùng vùng lớn.
        if near and z.strength >= 0.70:
            core.append(z); continue
        # GAP/Doji H4-D1 có thể tự đứng nếu chính mẫu có lực rất rõ.
        if z.tf in ("H4", "D1") and z.strength >= 1.20 and (z.family.startswith("GAP_") or z.family.startswith("DOJI_")):
            core.append(z)

    raw: list[dict] = []
    current = bars_by_tf["H1"][-1].c
    h1_atr = wilder_atr(bars_by_tf["H1"])[-1]
    for z in core:
        # Bản đồ chờ hiện tại: hỗ trợ nên ở dưới/đang chứa giá, kháng cự ở trên/đang chứa giá.
        if z.role > 0 and z.level > current + 0.5*h1_atr:
            continue
        if z.role < 0 and z.level < current - 0.5*h1_atr:
            continue
        if abs(current-z.level) > 12.0*h1_atr:
            continue
        near = near_swing(z)
        if z.family.startswith("CLUSTER_"): base = 5.5
        elif z.family.startswith("SWING_"): base = 5.0
        elif z.family.startswith("DOJI_"): base = 3.5
        elif z.family.startswith("GAP_"): base = 3.0
        else: base = 2.0
        score = base + TF_WEIGHT[z.tf] + 2.0
        reasons = [z.family, z.tf, "fresh"]
        if z.important: reasons.append("đỉnh/đáy quan trọng")
        if near and not z.important:
            score += 2.0; reasons.append("trùng đỉnh/đáy quan trọng")
        if z.strength >= 1.5:
            score += 1.0; reasons.append("phản ứng mạnh")
        if z.flips > 0:
            score += 1.5; reasons.append("RBS" if z.role > 0 else "SBR")
        if z.flips > 3:
            score -= min(3.0, 0.35*(z.flips-3))
            reasons.append(f"qua_nhieu_flip={z.flips}")
        conf_tfs = set()
        for q in core:
            if q is z or q.role != z.role or q.tf == z.tf:
                continue
            pad = 0.10 * min(z.atr, q.atr)
            if intersects(z, q, pad): conf_tfs.add(q.tf)
        if conf_tfs:
            score += min(2.4, 1.2 * len(conf_tfs))
            reasons.append("trùng khung " + "/".join(sorted(conf_tfs)))
        effective=("RBS" if z.role>0 else "SBR") if z.flips>0 else ("SUPPORT" if z.role>0 else "RESISTANCE")
        raw.append({"tf":z.tf,"family":z.family,"effective_type":effective,"side":"BUY" if z.role>0 else "SELL",
                    "bottom":z.bottom,"top":z.top,"level":z.level,"score":round(score,2),
                    "fresh":1,"touches":z.touches,"flips":z.flips,
                    "distance_price":round(abs(current-z.level),3),"reason":" | ".join(reasons),
                    "origin_time":bars_by_tf[z.tf][z.origin].t.isoformat(sep=" "),
                    "known_time":bars_by_tf[z.tf][z.known].t.isoformat(sep=" "),"_atr":z.atr})

    raw.sort(key=lambda r:(-r["score"], r["distance_price"]))
    kept: list[dict] = []
    for r in raw:
        duplicate = False
        for k in kept:
            if k["side"] != r["side"]: continue
            tol = 0.75 * h1_atr
            if max(r["bottom"], k["bottom"]) <= min(r["top"], k["top"]) + tol or abs(r["level"]-k["level"]) <= tol:
                duplicate = True; break
        if not duplicate:
            kept.append(r)
    for r in kept:
        r.pop("_atr", None)
    return kept
def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)

def zone_rows(tf: str, b: list[Bar], zones: list[Zone]) -> list[dict]:
    out = []
    for z in zones:
        effective=("RBS" if z.role>0 else "SBR") if z.flips>0 else ("SUPPORT" if z.role>0 else "RESISTANCE")
        out.append({"tf":tf,"family":z.family,"effective_type":effective,"role":"BUY" if z.role>0 else "SELL",
                    "bottom":round(z.bottom,3),"top":round(z.top,3),"level":round(z.level,3),
                    "origin_time":b[z.origin].t.isoformat(sep=" "),
                    "known_time":b[z.known].t.isoformat(sep=" "),
                    "fresh":int(z.fresh),"touches":z.touches,"flips":z.flips,
                    "important":int(z.important),"strength":round(z.strength,3)})
    return out

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--common", default=str(Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411"))
    ap.add_argument("--out", default=str(Path(__file__).resolve().parents[1]/"local/r411-map"))
    ap.add_argument("--bars", type=int, default=6000)
    ap.add_argument("--pivot", type=int, default=3)
    ap.add_argument("--major-pivot", type=int, default=12)
    ap.add_argument("--depart", type=float, default=1.5)
    ap.add_argument("--doji-frac", type=float, default=0.25)
    ap.add_argument("--momentum-atr", type=float, default=0.60)
    ap.add_argument("--max-age", type=int, default=1200)
    ap.add_argument("--min-score", type=float, default=7.0)
    args = ap.parse_args()
    common, outdir = Path(args.common), Path(args.out)
    bars_by_tf: dict[str,list[Bar]] = {}; all_by_tf: dict[str,list[Zone]] = {}
    summary = {"params":vars(args),"timeframes":{}}
    all_rows: list[dict] = []
    for tf in TF_ORDER:
        src = common/f"candles_XAUUSDm_{tf}.csv"
        b = load_bars(src, args.bars)
        atr = wilder_atr(b)
        zones = detect_swings(tf,b,atr,args.pivot,args.major_pivot,args.depart)
        # Cụm đỉnh/đáy dùng phiên bản live-safe; snapshot hiện tại chỉ giữ version mới nhất.
        cluster_versions = detect_clusters_versioned(tf,b,atr,args.pivot)
        zones += latest_cluster_versions(cluster_versions)
        zones += detect_rare(tf,b,atr,args.doji_frac,args.momentum_atr)
        lifecycle(b,zones,args.max_age)
        bars_by_tf[tf] = b; all_by_tf[tf] = zones
        zr = zone_rows(tf,b,zones); all_rows += zr
        fam = {}
        for z in zones: fam[z.family] = fam.get(z.family,0)+1
        summary["timeframes"][tf] = {
            "bars":len(b),"from":b[0].t.isoformat(sep=" "),"to":b[-1].t.isoformat(sep=" "),
            "zones":len(zones),"families":fam,
            "fresh_now":sum(1 for z in zones if z.fresh and len(b)-1-z.known<=args.max_age),
            "flipped":sum(1 for z in zones if z.flips>0)}
    candidates = score_candidates(all_by_tf,bars_by_tf,args.max_age)
    candidates = [r for r in candidates if r["score"] >= args.min_score]
    actionable=[]
    for side in ("BUY","SELL"):
        xs=sorted((r for r in candidates if r["side"]==side),key=lambda r:r["distance_price"])
        actionable.extend(xs[:3])
    actionable.sort(key=lambda r:r["distance_price"])
    write_csv(outdir/"zones.csv", all_rows)
    write_csv(outdir/"candidates.csv", candidates)
    write_csv(outdir/"actionable.csv", actionable)
    summary["candidate_count"] = len(candidates)
    summary["actionable"] = actionable
    summary["top_candidates"] = candidates[:30]
    outdir.mkdir(parents=True, exist_ok=True)
    (outdir/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    print(f"done candidates={len(candidates)} out={outdir}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
