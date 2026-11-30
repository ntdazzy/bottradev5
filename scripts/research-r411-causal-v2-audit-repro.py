#!/usr/bin/env python3
"""Tái hiện bảng mục 4 của docs/research/36-r411-oracle-lookahead-audit.md (3 dòng đầu).

Dựng lại cờ vùng của oracle cũ (research-r411-map.py) cho mọi setup M15 trong
local/r411-confluence-full-m5/events.csv theo hai cách:
- ORIG: như script cũ, vùng thấy khi nến known đã MỞ trước lúc chạm, trạng thái tính tới nến đang chạy (nhìn tương lai);
- CAUSAL_FLAGS: chỉ nến khung lớn đã ĐÓNG trước lúc chạm.
Rồi chạy lõi M15 của research-r411-full-route.py (grade, tiếp cận, burst >= 0,9, roadblock 1-2R, lọc trùng 60 phút),
với roadblock gốc hoặc roadblock chỉ dùng nến đã đóng (CAUSAL_FLAGS+RB).
Chỉ import script cũ để đọc logic; không sửa chúng. Không ghi file. Chạy: python -B scripts/research-r411-causal-v2-audit-repro.py
"""
from __future__ import annotations

import bisect
import csv
import importlib.util
import sys
from bisect import bisect_left, bisect_right
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
COMMON = Path.home() / "AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411"
EVENTS = ROOT / "local/r411-confluence-full-m5/events.csv"


def imod(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


MAP = imod("rmap", ROOT / "scripts/research-r411-map.py")
FR = imod("fr", ROOT / "scripts/research-r411-full-route.py")
PER = {"M30": 30, "H1": 60, "H4": 240, "D1": 1440}


def load_zone_tfs() -> dict:
    out = {}
    for tf in ("M30", "H1", "H4", "D1"):
        b = MAP.load_bars(COMMON / f"candles_XAUUSDm_{tf}.csv", 0)
        a = MAP.wilder_atr(b)
        zs = MAP.detect_swings(tf, b, a, 3, 12, 1.5) + MAP.detect_clusters(tf, b, a, 3) + MAP.detect_rare(tf, b, a, .25, .60)
        zs = [z for z in zs if z.known < len(b)]
        arr = dict(kt=np.array([b[z.known].t.timestamp() for z in zs]), bot=np.array([z.bottom for z in zs]),
                   top=np.array([z.top for z in zs]), lvl=np.array([z.level for z in zs]), pad=np.array([.08 * z.atr for z in zs]))
        out[tf] = dict(b=b, ts=np.array([x.t.timestamp() for x in b]), H=np.array([x.h for x in b]), L=np.array([x.l for x in b]),
                       C=np.array([x.c for x in b]), zs=zs, arr=arr, cache={})
    return out


T = load_zone_tfs()


def zinfo(tf: str, k: int):
    # Như oracle cũ: đổi vai khi close qua mức (bỏ qua close == mức), chạm = râu vào dải.
    d = T[tf]
    if k in d["cache"]:
        return d["cache"][k]
    z = d["zs"][k]
    s0 = z.known + 1
    h, l, cc = d["H"][s0:], d["L"][s0:], d["C"][s0:]
    touched = (h >= z.bottom) & (l <= z.top)
    s = np.sign(cc - z.level).astype(np.int8)
    n = len(s)
    idx = np.where(s != 0, np.arange(n), -1)
    idx = np.maximum.accumulate(idx) if n else idx
    ra = np.where(idx >= 0, s[np.maximum(idx, 0)], z.role) if n else s
    rb = np.concatenate([[z.role], ra[:-1]]) if n else ra
    flip = (s != 0) & (s != rb)
    d["cache"][k] = (np.nonzero(flip)[0], np.nonzero(touched)[0])
    return d["cache"][k]


def state(tf: str, k: int, cnt: int):
    z = T[tf]["zs"][k]
    if cnt <= 0:
        return z.role, True
    flips, touches = zinfo(tf, k)
    nf = bisect.bisect_left(flips, cnt)
    role = z.role * (-1 if nf % 2 else 1)
    lf = flips[nf - 1] if nf else -1
    i = bisect.bisect_right(touches, lf)
    return role, not (i < len(touches) and touches[i] < cnt)


def flags(side: int, B: float, touch: datetime, causal: bool) -> dict:
    f = {"struct": 0, "struct_fresh": 0, "rare_fresh": 0, "higher": 0, "parent": 0}
    parent = ("H1", "H4", "D1")
    tt = touch.timestamp()
    for tf in ("M30", "H1", "H4", "D1"):
        if MAP.TF_WEIGHT[tf] < 1:
            continue
        d = T[tf]
        a = d["arr"]
        per = PER[tf] * 60
        if causal:   # nến known đã đóng; trạng thái tính tới nến đã đóng cuối cùng
            m = a["kt"] + per <= tt
            end = bisect.bisect_right(d["ts"], tt - per)
        else:        # oracle cũ: nến known chỉ cần đã mở; trạng thái gồm cả nến đang chạy
            m = a["kt"] < tt
            end = bisect.bisect_left(d["ts"], tt)
        m &= ((a["bot"] - a["pad"] <= B) & (B <= a["top"] + a["pad"])) | (np.abs(B - a["lvl"]) <= a["pad"])
        for k in np.nonzero(m)[0]:
            z = d["zs"][k]
            role, fresh = state(tf, k, end - z.known - 1)
            if role != side:
                continue
            fam = z.family
            if fam.startswith(("SWING_", "CLUSTER_")):
                f["struct"] = 1
                f["struct_fresh"] |= int(fresh)
                f["higher"] |= int(tf in ("H4", "D1"))
                f["parent"] |= int(tf in parent)
            elif fresh and z.strength >= .70 and fam.startswith(("GAP_", "DOJI_", "CLASSIC_")):
                f["rare_fresh"] = 1
                f["higher"] |= int(tf in ("H4", "D1"))
                f["parent"] |= int(tf in parent)
    return f


HTF = {tf: (b, [x.t for x in b]) for tf in ("H1", "H4", "D1") for b in [MAP.load_bars(COMMON / f"candles_XAUUSDm_{tf}.csv", 0)]}


def road_for(time: datetime, entry: float, side: int, causal: bool, n: int = 3, look: int = 120):
    # Bản sao research-r411-roadblock.road_for; causal = chỉ nến đã đóng trước lúc chạm.
    best = None
    for tf, (b, times) in HTF.items():
        end = bisect_right(times, time - timedelta(minutes=PER[tf])) if causal else bisect_left(times, time)
        start = max(n, end - look)
        for p in range(start, max(start, end - n)):
            known = p + n
            if known >= end:
                continue
            if side > 0 and MAP.pivot_high(b, p, n) and b[p].h > entry:
                level = b[p].h
                if any(x.c > level for x in b[known + 1:end]):
                    continue
            elif side < 0 and MAP.pivot_low(b, p, n) and b[p].l < entry:
                level = b[p].l
                if any(x.c < level for x in b[known + 1:end]):
                    continue
            else:
                continue
            dist = abs(level - entry)
            if best is None or dist < best[0]:
                best = (dist, tf, level)
    return best


M5 = FR.load_m5()
M5T = [x[0] for x in M5]
ATR5 = FR.atr14(M5)


def core(rows: list, causal_rb: bool) -> list:
    out = []
    for r in rows:
        if not FR.grade(r):
            continue
        i = FR.first_touch(M5, M5T, r)
        if i < 0:
            continue
        side = 1 if r["side"] == "BUY" else -1
        B = float(r["B"])
        if not FR.standard(M5, i, B, side):
            continue
        ft = FR.feat(M5, ATR5, i, side)
        if not ft or ft[3] < .9:
            continue
        rb = road_for(FR.dt(r["touch"]), B, side, causal_rb)
        rr = rb[0] / max(ATR5[i], 1e-9) if rb else 99
        if 1 <= rr < 2:
            continue
        out.append({"time": FR.dt(r["touch"]), "year": int(r["touch"][:4]), "side": side, "B": B, "r": FR.sim_direct(M5, ATR5, i, B, side)})
    out.sort(key=lambda q: q["time"])
    kept, last = [], None
    for q in out:   # lọc trùng 60 phút theo chuỗi, như script cũ
        if last is None or q["side"] != last["side"] or (q["time"] - last["time"]).total_seconds() > 3600:
            kept.append(q)
        last = q
    return kept


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    with open(EVENTS, encoding="utf-8-sig", newline="") as fh:
        ev = [r for r in csv.DictReader(fh) if r["tf"] == "M15" and r["tp"] == "2.0"]
    keys = ["struct", "struct_fresh", "rare_fresh", "higher", "parent"]
    mism, pairs = 0, []
    for r in ev:
        touch = datetime.strptime(r["touch"], "%Y-%m-%d %H:%M:%S")
        side = 1 if r["side"] == "BUY" else -1
        B = float(r["B"])
        fo, fc = flags(side, B, touch, False), flags(side, B, touch, True)
        mism += any(str(fo[k]) != r[k] for k in keys)
        rc = dict(r)
        rc.update({k: str(v) for k, v in fc.items()})
        pairs.append((r, rc))
    print(f"setup M15: {len(ev)}; bản sao cờ cũ lệch events.csv: {mism}")
    g0 = sum(FR.grade(r) for r, _ in pairs)
    g1 = sum(FR.grade(rc) for _, rc in pairs)
    print(f"grade cũ {g0}, grade chỉ nến đã đóng {g1}; đổi higher {sum(r['higher'] != rc['higher'] for r, rc in pairs)}, "
          f"đổi rare_fresh {sum(r['rare_fresh'] != rc['rare_fresh'] for r, rc in pairs)}, "
          f"đổi struct_fresh {sum(r['struct_fresh'] != rc['struct_fresh'] for r, rc in pairs)}")
    res = {}
    for name, rows, crb in (("ORIG (nhìn tương lai)", [p[0] for p in pairs], False),
                            ("CAUSAL_FLAGS", [p[1] for p in pairs], False),
                            ("CAUSAL_FLAGS+RB", [p[1] for p in pairs], True)):
        k = core(rows, crb)
        res[name] = k
        years = " ".join(f"{y}:n{len(z)} {sum(z) / len(z):+.3f}" for y in (2023, 2024, 2025, 2026)
                         for z in [[q["r"] for q in k if q["year"] == y]] if z)
        print(f"{name:<22} n={len(k):<5} {years}")
    ko = {(q["time"], q["side"], q["B"]) for q in res["ORIG (nhìn tương lai)"]}
    for name in ("CAUSAL_FLAGS", "CAUSAL_FLAGS+RB"):
        kc = {(q["time"], q["side"], q["B"]) for q in res[name]}
        print(f"{name} trùng lõi cũ: {len(ko & kc)}/{len(ko)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
