#!/usr/bin/env python3
"""R411 vòng 41 — kiểm độc lập cho phản biện trước khóa lần 2. KHÔNG đọc kết quả lệnh.

Viết lại detector vùng Engulf từ CHỮ của spec_engulf.md (bản nháp 2), không chép code của script vùng.
So với engulf_zones_v2.csv / engulf_flags_v2.csv; tính lại mã băm; đếm mô tả (độ tập trung vùng,
độ trễ known_at -> ready_at, nến Chủ nhật). Chỉ đọc: nến D1/H4/H1 (bỏ dòng cuối), 9 cột được phép
của candidates.csv, hai file vùng/cờ bản nháp 2 (cột nhận dạng, giờ, giá).
Chạy: python -B scripts/research-r411-causal-v2-r41-prelock2-check.py
Ghi: local/r411-causal-v2-r41/prelock2_check.txt
"""
from __future__ import annotations

import calendar
import csv
import hashlib
import os
import random
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "local/r411-causal-v2-r41"
COMMON = Path(os.environ["APPDATA"]) / "MetaQuotes/Terminal/Common/Files/R411"
CANDS = ROOT / "local/r411-causal-v2-route/run2/candidates.csv"
ALLOWED = ("setup_id", "tf", "side", "A", "B", "T", "year", "ready_at", "fresh_after_T")
PER = {"D1": 86400, "H4": 14400, "H1": 3600}
RANK = {"D1": 3, "H4": 2, "H1": 1}
WIN, NEED = 180, 2


def pt(s: str) -> int:
    return calendar.timegm(time.strptime(s.strip(), "%Y.%m.%d %H:%M:%S"))


def ft(t: int) -> str:
    return time.strftime("%Y.%m.%d %H:%M:%S", time.gmtime(t))


def load(tf):
    with open(COMMON / f"candles_XAUUSDm_{tf}.csv", encoding="utf-8-sig") as f:
        rows = [ln.strip().split(";") for ln in f if ln.strip()]
    head, rows = rows[0], rows[1:-1]                      # bỏ dòng cuối = nến đang chạy
    ix = {k: i for i, k in enumerate(head)}
    t = [pt(r[ix["time"]]) for r in rows]
    o, h, l, c = ([float(r[ix[k]]) for r in rows] for k in ("open", "high", "low", "close"))
    return {"t": t, "o": o, "h": h, "l": l, "c": c, "P": PER[tf], "tf": tf}


def cut(s, until):
    k = sum(1 for x in s["t"] if x + s["P"] <= until)
    return {**{key: s[key][:k] for key in ("t", "o", "h", "l", "c")}, "P": s["P"], "tf": s["tf"]}


def zones_of(s):
    """Luật (2)-(9) đọc từ chữ đặc tả. Trả dict (side, t_m) -> bộ thông tin."""
    t, o, h, l, c, P = s["t"], s["o"], s["h"], s["l"], s["c"], s["P"]
    n = len(t)
    out = {}
    for m in range(3, n - 1):
        for side in ("SELL", "BUY"):
            if side == "SELL":
                ok = (l[m - 3] <= l[m - 2] <= l[m - 1]) and l[m] < l[m - 1] and h[m] >= l[m - 1] \
                    and c[m + 1] < l[m] and h[m + 1] >= l[m]
            else:
                ok = (h[m - 3] >= h[m - 2] >= h[m - 1]) and h[m] > h[m - 1] and l[m] <= h[m - 1] \
                    and c[m + 1] > h[m] and l[m + 1] <= h[m]
            if not ok:
                continue
            lo, hi = l[m], h[m]
            cnt = 0
            for k in range(max(0, m - WIN), m - 1):
                bl, bu = min(o[k], c[k]), max(o[k], c[k])
                if (lo <= h[k] <= hi and bl < lo) or (lo <= l[k] <= hi and bu > hi):
                    cnt += 1
            if cnt < NEED:
                continue
            dead = touched = None
            for j in range(m + 2, n):
                if side == "SELL":
                    if touched is None and h[j] >= lo:
                        touched = t[j] + P
                    if c[j] > hi:
                        dead = t[j] + P
                        break
                else:
                    if touched is None and l[j] <= hi:
                        touched = t[j] + P
                    if c[j] < lo:
                        dead = t[j] + P
                        break
            if side == "SELL":
                isl, lab = l[m - 1], ("PERFECT" if min(o[m], c[m]) >= l[m - 1] else "DOMINANT")
            else:
                isl, lab = h[m - 1], ("PERFECT" if max(o[m], c[m]) <= h[m - 1] else "DOMINANT")
            out[(side, t[m])] = {"m": m, "lo": lo, "hi": hi, "isl": isl, "hsl": cnt, "known": t[m + 1] + P,
                                 "dead": dead, "touched": touched, "lab": lab, "tf": s["tf"]}
    return out


def match(zsets, side, B, rt, tt):
    hits = []
    for tf, zs in zsets.items():
        for (sd, tm), z in zs.items():
            if sd == side and z["known"] <= rt and (z["dead"] is None or z["dead"] > tt) and z["lo"] <= B <= z["hi"]:
                hits.append((tf, sd, tm))
    return sorted(hits, key=lambda x: (-RANK[x[0]], x[2]))


def zid(h):
    return f"{h[0]}|{h[1]}|{ft(h[2])}|v1"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    L = []
    P = L.append
    P("R411 vong 41 - kiem doc lap truoc khoa lan 2 (prelock2). Chi dem, KHONG co ket qua lenh.")
    P(f"Chay luc {time.strftime('%Y-%m-%d %H:%M:%S')} (gio may).")
    # 0) mã băm
    spec = (OUT / "spec_engulf.md").read_text(encoding="utf-8")
    a = spec.index("<!-- LOCK-BEGIN -->") + len("<!-- LOCK-BEGIN -->")
    lock = hashlib.sha256(spec[a:spec.index("<!-- LOCK-END -->")].encode("utf-8")).hexdigest()
    sh = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    P(f"LOCK hash {lock}")
    P(f"engulf_zones_v2.csv {sh(OUT / 'engulf_zones_v2.csv')}")
    P(f"engulf_flags_v2.csv {sh(OUT / 'engulf_flags_v2.csv')}")
    P(f"script v2 {sh(ROOT / 'scripts/research-r411-causal-v2-r41-engulf-zones-v2.py')}")

    # 1) detector độc lập
    series = {tf: load(tf) for tf in PER}
    mine = {tf: zones_of(series[tf]) for tf in PER}
    with open(OUT / "engulf_zones_v2.csv", encoding="utf-8") as f:
        zrows = list(csv.DictReader(f, delimiter=";"))
    ref = {(r["tf"], r["side"], pt(r["m_open"])): r for r in zrows}
    bad = []
    for tf in PER:
        for (sd, tm), z in mine[tf].items():
            r = ref.get((tf, sd, tm))
            if r is None:
                bad.append(("only_mine", tf, sd, ft(tm)))
                continue
            got = (f"{z['lo']:.3f}", f"{z['hi']:.3f}", f"{z['isl']:.3f}", str(z["hsl"]), ft(z["known"]),
                   ft(z["dead"]) if z["dead"] else "", ft(z["touched"]) if z["touched"] else "", z["lab"], str(z["m"]))
            exp = (r["zone_low"], r["zone_high"], r["isl"], r["hsl_count"], r["known_at"], r["dead_at"], r["touched_at"],
                   r["engulf_type"], r["m_index"])
            if got != exp:
                bad.append(("diff", tf, sd, ft(tm), got, exp))
    only_ref = [k for k in ref if k[2] not in {tm for (sd, tm) in mine[k[0]] if sd == k[1]}]
    P(f"[1] detector doc lap: {', '.join(f'{tf} {len(mine[tf])}' for tf in PER)}; file {len(ref)}; "
      f"khac {len(bad)}; chi co trong file {len(only_ref)} -> {'PASS' if not bad and not only_ref else 'FAIL'}")
    for b in bad[:5]:
        P(f"    {b}")

    # 2) cờ độc lập (9 cột được phép)
    with open(CANDS, encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f, delimiter=";")
        head = next(rd)
        ix = [head.index(k) for k in ALLOWED]
        cands = [dict(zip(ALLOWED, (r[i] for i in ix))) for r in rd if r]
    cands = [c for c in cands if c["tf"] == "M15"]
    best = {}
    for c in cands:
        if c["fresh_after_T"] != "0":
            continue
        k = (c["T"], c["side"], c["B"])
        if k not in best or c["setup_id"] < best[k]["setup_id"]:
            best[k] = c
    base = {c["setup_id"] for c in best.values()}
    with open(OUT / "engulf_flags_v2.csv", encoding="utf-8") as f:
        frows = {r["setup_id"]: r for r in csv.DictReader(f, delimiter=";")}
    hits = {}
    nb = 0
    for c in cands:
        rt, tt, B = pt(c["ready_at"]), pt(c["T"]), float(c["B"])
        hl = match(mine, c["side"], B, rt, tt)
        hits[c["setup_id"]] = hl
        fr = frows[c["setup_id"]]
        inb = c["setup_id"] in base
        new = int(inb and bool(hl))
        if fr["in_base"] != str(int(inb)) or fr["new"] != str(new) or fr["zone_ids"] != ",".join(zid(h) for h in hl):
            nb += 1
    newrows = [c for c in cands if c["setup_id"] in base and hits[c["setup_id"]]]
    cell = Counter((c["year"], c["side"]) for c in newrows)
    P(f"[2] co doc lap: BASE {len(base)}; NEW {len(newrows)}; lech so voi file {nb}/{len(cands)} -> "
      f"{'PASS' if nb == 0 else 'FAIL'}; o nam x chieu {dict(sorted(cell.items()))}")

    # 3) cắt nến tại ready_at và tại T với detector độc lập (mẫu 120 dòng BASE: 60 NEW + 60 REST)
    rnd = random.Random(4102)
    bl = sorted(base)
    nw = [s for s in bl if hits[s]]
    rs = [s for s in bl if not hits[s]]
    samp = rnd.sample(nw, 60) + rnd.sample(rs, 60)
    cmap = {c["setup_id"]: c for c in cands}
    nd = 0
    for sid in samp:
        c = cmap[sid]
        rt, tt, B = pt(c["ready_at"]), pt(c["T"]), float(c["B"])
        zT = {tf: zones_of(cut(series[tf], tt)) for tf in PER}          # chỉ nến đóng <= T
        if match(zT, c["side"], B, rt, tt) != hits[sid]:
            nd += 1
    P(f"[3] cat nen tai T, detector doc lap, 120 dong BASE (60 NEW / 60 REST): khac {nd} -> {'PASS' if nd == 0 else 'FAIL'}")

    # 4) mô tả: độ tập trung theo vùng (chỉ đếm)
    zc = Counter()
    topc = Counter()
    for c in newrows:
        hl = hits[c["setup_id"]]
        for h in hl:
            zc[h] += 1
        topc[hl[0]] += 1
    P("")
    P(f"[4] NEW {len(newrows)} dong dua tren {len(zc)} vung khac nhau (vung top: {len(topc)}).")
    for tf in PER:
        zs = [k for k in topc if k[0] == tf]
        v = sorted((topc[k] for k in zs), reverse=True)
        if v:
            P(f"    top TF {tf}: {len(zs)} vung, {sum(v)} dong; trung vi {statistics.median(v)} dong/vung; "
              f"lon nhat {v[:5]}")
    allv = sorted(topc.values(), reverse=True)
    for k in (1, 5, 10, 20):
        P(f"    {k} vung top lon nhat chiem {sum(allv[:k])}/{len(newrows)} = {sum(allv[:k]) / len(newrows):.1%}")
    for y in ("2023", "2024", "2025", "2026"):
        rows_y = [c for c in newrows if c["year"] == y]
        cy = Counter(hits[c["setup_id"]][0] for c in rows_y)
        vy = sorted(cy.values(), reverse=True)
        P(f"    {y}: {len(rows_y)} dong, {len(cy)} vung top; 3 vung lon nhat {vy[:3]} = {sum(vy[:3]) / len(rows_y):.1%}")
    big = topc.most_common(5)
    for h, n_ in big:
        z = mine[h[0]][(h[1], h[2])]
        P(f"    {zid(h)}: {n_} dong; bien {z['lo']:.3f}-{z['hi']:.3f} (rong {z['hi'] - z['lo']:.1f}); known {ft(z['known'])}; "
          f"dead {ft(z['dead']) if z['dead'] else '-'}")
    days = Counter(time.gmtime(pt(c["T"])).tm_yday + 1000 * time.gmtime(pt(c["T"])).tm_year for c in newrows)
    P(f"    so ngay (UTC cua T) co NEW: {len(days)}; trung binh {len(newrows) / len(days):.2f} dong/ngay")

    # 5) độ trễ ready_at - known_at của vùng top
    P("")
    P("[5] ready_at - known_at cua vung top (gio) theo TF: trung vi / p10 / ty le <= 1 chu ky TF / <= 3 chu ky")
    for tf in PER:
        lags = [(pt(c["ready_at"]) - mine[tf][(hits[c["setup_id"]][0][1], hits[c["setup_id"]][0][2])]["known"]) / 3600
                for c in newrows if hits[c["setup_id"]][0][0] == tf]
        if lags:
            lags.sort()
            p1 = sum(1 for x in lags if x <= PER[tf] / 3600) / len(lags)
            p3 = sum(1 for x in lags if x <= 3 * PER[tf] / 3600) / len(lags)
            P(f"    {tf}: n {len(lags)}; trung vi {statistics.median(lags):.0f}; p10 {lags[len(lags) // 10]:.0f}; "
              f"<=1 chu ky {p1:.1%}; <=3 chu ky {p3:.1%}")
    # vùng có m-candle trùm thời điểm ready_at? (không thể: known <= ready). Đếm vùng hoàn tất ngay trước ready_at.

    # 6) nến Chủ nhật theo vị trí (D1)
    P("")
    P("[6] Nen Chu nhat theo vi tri trong vung (m-1 / m / m+1), moi TF:")
    sund = {}
    for tf in PER:
        s = series[tf]
        sun = [time.gmtime(x).tm_wday == 6 for x in s["t"]]
        pos = Counter()
        flag = {}
        for (sd, tm), z in mine[tf].items():
            m = z["m"]
            f_ = tuple(int(sun[m + d]) for d in (-1, 0, 1))
            for d, v in zip(("m-1", "m", "m+1"), f_):
                pos[d] += v
            flag[(sd, tm)] = any(f_)
        sund[tf] = flag
        base_rate = sum(sun) / len(sun)
        P(f"    {tf}: vung {len(mine[tf])}; CN o m-1 {pos['m-1']}, m {pos['m']}, m+1 {pos['m+1']}; "
          f"ty le nen CN trong file {base_rate:.1%}")
    only_sun = sum(1 for c in newrows if all(sund[h[0]][(h[1], h[2])] for h in hits[c["setup_id"]]))
    P(f"    dong NEW ma MOI vung khop co nen CN o m-1..m+1: {only_sun}/{len(newrows)}")
    only_sun_top = Counter(c["year"] for c in newrows if all(sund[h[0]][(h[1], h[2])] for h in hits[c["setup_id"]]))
    P(f"    theo nam: {dict(sorted(only_sun_top.items()))}")

    (OUT / "prelock2_check.txt").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
