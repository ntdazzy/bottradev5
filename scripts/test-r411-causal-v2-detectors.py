#!/usr/bin/env python3
"""Kiểm tra oracle R411 causal-v2 (SPEC mục 43): fixture viết tay + dữ liệu thật.

Usage:
  python -B scripts/test-r411-causal-v2-detectors.py [--fixtures-only] [--scratch DIR]
In PASS/FAIL từng test và dòng cuối 'TOTAL n | PASS a | FAIL b'; thoát mã 1 nếu có FAIL.
Chỉ ghi file tạm vào --scratch (mặc định thư mục tạm của hệ thống), không ghi vào repo.
"""
from __future__ import annotations

import argparse
import copy
import importlib.util
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

sys.dont_write_bytecode = True
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
LIB_PATH = ROOT / "scripts/research-r411-causal-v2-detectors.py"
_spec = importlib.util.spec_from_file_location("r411cv2", LIB_PATH)
L = importlib.util.module_from_spec(_spec)
sys.modules["r411cv2"] = L
_spec.loader.exec_module(L)

RESULTS: list[tuple[str, bool, str]] = []
SCRATCH = [tempfile.gettempdir()]
INFO: list[str] = []


def check(name: str, fn):
    try:
        fn()
        RESULTS.append((name, True, ""))
        print(f"PASS {name}", flush=True)
    except Exception as e:  # noqa: BLE001 — test runner phải ghi mọi lỗi
        msg = f"{type(e).__name__}: {e}"
        RESULTS.append((name, False, msg))
        print(f"FAIL {name}: {msg}", flush=True)
        traceback.print_exc(limit=3)


def eq(a, b, what=""):
    assert a == b, f"{what} expected {b!r} got {a!r}"


# ---------------------------------------------------------------- fixture builders
T0 = L.parse_time("2026.01.05 00:00:00")


def build(specs, tf="M15", t0=T0):
    """specs: mỗi phần tử là (o,h,l,c) (một nến M1 trùng nến khung), list các nến M1 (nến khung = gộp),
    hoặc ('NOM1', (o,h,l,c)) (nến khung không có M1)."""
    P = L.PERIOD[tf]
    t, o, h, l, c = [], [], [], [], []
    mt, mo, mh, ml, mc = [], [], [], [], []
    for i, sp in enumerate(specs):
        ti = t0 + i * P
        if isinstance(sp, tuple) and sp and sp[0] == "NOM1":
            bo, bh, bl, bc = sp[1]
            mins = []
        else:
            mins = sp if isinstance(sp, list) else [sp]
            bo, bh, bl, bc = mins[0][0], max(x[1] for x in mins), min(x[2] for x in mins), mins[-1][3]
        assert len(mins) * 60 <= P
        for k, (a, b, cc, d) in enumerate(mins):
            mt.append(ti + 60 * k); mo.append(a); mh.append(b); ml.append(cc); mc.append(d)
        t.append(ti); o.append(bo); h.append(bh); l.append(bl); c.append(bc)
    arr = lambda x: np.array(x, dtype=np.float64)
    s = L.Series(tf, P, np.array(t, np.int64), arr(o), arr(h), arr(l), arr(c))
    m1 = L.Series("M1", 60, np.array(mt, np.int64), arr(mo), arr(mh), arr(ml), arr(mc))
    return s, m1


def neg_spec(sp):
    f = lambda x: (-x[0], -x[2], -x[1], -x[3])
    if isinstance(sp, tuple) and sp and sp[0] == "NOM1":
        return ("NOM1", f(sp[1]))
    if isinstance(sp, list):
        return [f(x) for x in sp]
    return f(sp)


def tstr(s, i):
    return L.fmt_time(int(s.t[i]))


def find_setup(setups, sid):
    for su in setups:
        if su.sid == sid:
            return su
    raise AssertionError(f"setup not found: {sid}; have {[x.sid for x in setups]}")


def sid_of(s, side, idxs):
    return "|".join([s.tf, side] + [tstr(s, i) for i in idxs])


# SELL chuẩn: A=đáy 100 (bar 3), p1=đỉnh 120 (bar 6), B=đáy 105 (bar 9), p2=đỉnh 118 (bar 12), ready = bar 15
BASE = [
    (110, 111, 109, 110), (110, 110.5, 106, 106.5), (106.5, 107, 103, 103.5), (103.5, 104, 100, 101),
    (101, 106, 101, 105.5), (105.5, 112, 105, 111.5), (111.5, 120, 111, 119), (119, 119.5, 113, 113.5),
    (113.5, 114, 108, 108.5), (108.5, 109, 105, 106), (106, 111, 105.5, 110.5), (110.5, 115, 110, 114.5),
    (114.5, 118, 114, 117.5), (117.5, 117.8, 112, 112.5), (112.5, 113, 108, 108.5), (108.5, 109, 106, 106.5),
]
PIV = (3, 6, 9, 12)
FILL = [(103.5, 104, 102, 102.5), (102.5, 103, 101.5, 102), (102, 102.5, 101.2, 101.5)]


def run_fixture(specs, tf="M15"):
    s, m1 = build(specs, tf)
    piv, setups = L.run_411(s, m1)
    return s, m1, piv, setups


def sel(specs):
    s, m1, piv, setups = run_fixture(specs)
    return s, m1, find_setup(setups, sid_of(s, "SELL", PIV))


def fields(s, m1, su):
    ln = L.setup_line(s, m1, su).split(";")
    names = L.HEADERS["setups.csv"].split(";")
    return dict(zip(names, ln))


# ---------------------------------------------------------------- fixture tests
def t_atr():
    h = [10 + (i % 5) + 0.5 * i for i in range(20)]
    l = [x - 1 - 0.1 * (i % 3) for i, x in enumerate(h)]
    c = [lo + 0.3 * (hi - lo) for hi, lo in zip(h, l)]
    tr = [h[0] - l[0]] + [max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(1, 20)]
    a = L.compute_atr(h, l, c)
    for i in range(14):
        s = 0.0
        for x in tr[:i + 1]:
            s += x
        assert abs(a[i] - s / (i + 1)) < 1e-12, i
    s13 = 0.0
    for x in tr[:14]:
        s13 += x
    eq(a[14], s13 / 14, "ATR[14]=mean(TR[0..13])")
    eq(a[14], a[13], "ATR[14]==ATR[13]")
    assert tr[14] != a[13], "fixture must make TR[14] matter"
    eq(a[15], (a[14] * 13 + tr[15]) / 14, "ATR[15]")
    eq(a[19], (a[18] * 13 + tr[19]) / 14, "ATR[19]")
    eq(a[0], h[0] - l[0], "ATR[0]")


def t_pivot_equality():
    ph, pl = L.pivot_high, L.pivot_low
    assert ph([1, 2, 3, 5, 4, 3, 2], 3, 3)
    assert ph([5, 5, 5, 5, 4, 3, 2], 3, 3), "equal on left allowed"
    assert not ph([1, 2, 3, 5, 5, 3, 2], 3, 3), "equal on right rejected"
    assert not ph([1, 2, 3, 5, 4, 3, 5], 3, 3), "equal at p+3 rejected"
    assert ph([1, 2, 3, 5, 5, 3, 2, 1], 4, 3), "second of equal pair is pivot"
    assert not ph([6, 2, 3, 5, 4, 3, 2], 3, 3), "higher on left rejected"
    assert not ph([5, 4, 3, 2], 2, 3), "p < n"
    assert not ph([1, 2, 3, 5, 4, 3], 3, 3), "needs n bars on right"
    assert pl([5, 4, 3, 1, 2, 3, 4], 3, 3)
    assert pl([1, 1, 1, 1, 2, 3, 4], 3, 3), "equal on left allowed (low)"
    assert not pl([5, 4, 3, 1, 1, 3, 4], 3, 3), "equal on right rejected (low)"


def t_known_at_and_forming_row():
    tmp = Path(tempfile.mkdtemp(prefix="r411cv2_fixture_", dir=SCRATCH[0]))
    (tmp / "R411").mkdir()
    (tmp / "BotVang").mkdir()
    hdr = "time;open;high;low;close;tick_volume;spread;real_volume\n"
    for tf in L.LOAD_TFS:
        P = L.PERIOD[tf]
        rows = [f"{L.fmt_time(T0 + i * P)};100.000;101.000;99.000;100.500;1;1;0" for i in range(5)]
        (tmp / "R411" / f"candles_XAUUSDm_{tf}.csv").write_text(hdr + "\n".join(rows) + "\n", encoding="utf-8")
    mh = "time;open;high;low;close;tick_volume;spread_price\n"
    (tmp / "BotVang" / L.M1_FILES[0]).write_text(mh + f"{L.fmt_time(T0 + 60)};1;2;0.5;1.5;1;0.1\n{L.fmt_time(T0)};1;2;0.5;1.5;1;0.1\n", encoding="utf-8")
    (tmp / "BotVang" / L.M1_FILES[1]).write_text(mh + f"{L.fmt_time(T0 + 60)};9;9;9;9;1;0.1\n{L.fmt_time(T0 + 120)};1;2;0.5;1.5;1;0.1\n", encoding="utf-8")
    data, m1 = L.load_data(tmp)
    for tf in L.LOAD_TFS:
        s = data[tf]
        eq(s.n, 4, f"{tf} forming last row dropped")
        eq(int(s.ct[0] - s.t[0]), L.PERIOD[tf], f"{tf} known_at = open + period")
    eq(m1.n, 3, "M1 concatenated, duplicate time dropped")
    eq(list(m1.t - T0), [0, 60, 120], "M1 sorted by time")
    eq(float(m1.o[1]), 1.0, "duplicate keeps first file row")
    d2, _ = L.load_data(tmp, until=T0 + 2 * L.PERIOD["H1"])
    eq(d2["H1"].n, 2, "until keeps bars with close_time <= until")
    eq(d2["H4"].n, 0, "until drops bar still forming")


def _swing_series(fall_step):
    specs = []
    px = 100.0
    for i in range(12):
        specs.append((px, px + 1.3, px - 0.3, px + 1.0))
        px += 1.0
    specs.append((px, px + 1.3, px - 0.3, px + 1.0))          # đỉnh p=12: h=113.3
    px += 1.0
    for i in range(12):
        specs.append((px, px + 0.05, px - fall_step - 0.05, px - fall_step))
        px -= fall_step
    return build(specs, "H4")[0]


def t_swing():
    s = _swing_series(1.0)
    zs = [z for z in L.detect_zones(s) if z.family == "SWING_HIGH"]
    eq(len(zs), 1, "one SWING_HIGH")
    z = zs[0]
    atr = L.compute_atr(s.h.tolist(), s.l.tolist(), s.c.tolist())
    dep = (s.h[12] - s.l[13:25].min()) / atr[12]
    eq((z.origin, z.known, z.role0), (12, 24, L.RES), "origin/known/role")
    eq((z.bottom, z.top, z.level), (max(s.o[12], s.c[12]), s.h[12], s.h[12]), "bounds")
    eq((z.atr, z.strength), (atr[12], dep), "atr/strength")
    eq(z.zid, f"H4|SWING_HIGH|{tstr(s, 12)}|v1", "zone id")
    s2 = _swing_series(0.05)
    assert L.pivot_high(s2.h.tolist(), 12, 12)
    eq([z for z in L.detect_zones(s2) if z.family == "SWING_HIGH"], [], "depart < 1.5 ATR -> no swing")
    sm = L.mirror_series(s)
    zm = [z for z in L.detect_zones(sm) if z.family == "SWING_LOW"]
    eq(len(zm), 1, "mirror SWING_LOW")
    eq((zm[0].bottom, zm[0].top, zm[0].level, zm[0].role0), (-z.top, -z.bottom, -z.level, L.SUP), "SWING_LOW mirror")


def t_cluster_choice():
    cl = L.ClusterList()
    m1 = cl.add(10, 100.0, 1.0, 20.0)
    m2 = cl.add(20, 105.0, 1.0, 20.0)                      # |105-100|=5 > 3.6 -> cụm mới
    assert m1 is not m2
    m3 = cl.add(30, 101.0, 1.0, 20.0)                      # gần cụm 1 hơn
    assert m3 is m1 and len(m1) == 2
    m4 = cl.add(40, 102.75, 1.0, 20.0)                     # cách đều hai tâm (100.5 và 105) -> cụm có thành viên cuối gần hơn
    assert m4 is m1 and len(m1) == 3, "tie -> most recent last member"
    cl2 = L.ClusterList()
    a = cl2.add(10, 100.0, 1.0, 20.0)
    b = cl2.add(191, 100.0, 1.0, 20.0)                     # 181 > 180 -> không nhận
    assert a is not b and len(a) == 1
    c = cl2.add(371, 100.0, 1.0, 20.0)                     # 371-191 = 180 -> nhận
    assert c is b and len(b) == 2
    cl3 = L.ClusterList()
    eq(0.18 * 50.0, 9.0, "tolerance exact")
    x = cl3.add(10, 100.0, 1.0, 50.0)
    y = cl3.add(11, 109.0, 1.0, 50.0)                      # |109-100| = 9 == 0.18*50 -> nhận (<=)
    assert x is y
    z = cl3.add(12, 113.6, 1.0, 50.0)                      # tâm 104.5 -> 9.1 > 9 -> cụm mới
    assert z is not x


def _wave(peaks, troughs, step=0.5):
    # sóng: đáy -> đỉnh -> đáy..., mỗi nến đi 'step'; h/l = thân +-0.1
    closes = [troughs[0]]
    pts = []
    for pk, tr in zip(peaks, troughs[1:]):
        pts += [pk, tr]
    for target in pts:
        cur = closes[-1]
        n = max(1, int(round(abs(target - cur) / step)))
        for k in range(1, n + 1):
            closes.append(cur + (target - cur) * k / n)
    specs = [(closes[i - 1], max(closes[i - 1], closes[i]) + 0.1, min(closes[i - 1], closes[i]) - 0.1, closes[i])
             for i in range(1, len(closes))]
    return specs


def t_cluster_versioned():
    specs = _wave([110.0, 110.1, 110.05, 115.0], [100.0, 100.5, 101.0, 99.0, 95.0], step=1.0)
    s = build(specs, "H4")[0]
    zs = [z for z in L.detect_zones(s) if z.family == "CLUSTER_HIGH"]
    h = s.h.tolist()
    peaks = [p for p in range(len(h)) if L.pivot_high(h, p, 3)]
    atr = L.compute_atr(s.h.tolist(), s.l.tolist(), s.c.tolist())
    assert len(peaks) >= 3, peaks
    eq([z.version for z in zs], [1, 2], "two versions")
    v1, v2 = zs
    p0, p1, p2 = peaks[:3]
    eq((v1.origin, v1.known, v1.members), (p0, p1 + 3, 2), "v1 origin/known/members")
    eq((v2.origin, v2.known, v2.members), (p0, p2 + 3, 3), "v2 origin/known/members")
    eq(v1.bottom, min(h[p0], h[p1]) - 0.05 * atr[p1], "v1 bottom")
    eq(v1.top, max(h[p0], h[p1]), "v1 top")
    eq(v2.bottom, min(h[p0], h[p1], h[p2]) - 0.05 * atr[p2], "v2 bottom")
    eq(v2.level, (h[p0] + h[p1] + h[p2]) / 3, "v2 level")
    eq(v1.zid, f"H4|CLUSTER_HIGH|{tstr(s, p0)}|v1", "v1 id")
    eq(v2.zid, f"H4|CLUSTER_HIGH|{tstr(s, p0)}|v2", "v2 id")
    # phiên bản cũ không đổi khi chạy thêm dữ liệu
    zs_prefix = [z for z in L.detect_zones(L.cut_series(s, int(s.ct[p1 + 3]))) if z.family == "CLUSTER_HIGH"]
    eq(len(zs_prefix), 1, "prefix sees only v1")
    eq(L.zone_line(_fake_res(s), zs_prefix[0]), L.zone_line(_fake_res(s), v1), "v1 unchanged")
    # H1 cần 3 thành viên
    s1 = build(specs, "H1")[0]
    z1 = [z for z in L.detect_zones(s1) if z.family == "CLUSTER_HIGH"]
    eq([z.version for z in z1], [1], "H1 need=3 -> only v1 from 3 members")
    eq(z1[0].members, 3, "H1 members")


def _fake_res(s):
    r = L.Result({s.tf: s}, None, None)
    return r


def t_rare_detection():
    s = build([(100, 103, 99.5, 102.5), (102.5, 103, 101, 101.2), (101.2, 101.5, 99, 99.5),
               (99.5, 101, 99.4, 100.8), (101.2, 102, 101.1, 101.9), (101.9, 101.9, 101.3, 101.9)], "H1")[0]
    zs = {(z.family, z.origin): z for z in L.detect_zones(s)}
    atr = L.compute_atr(s.h.tolist(), s.l.tolist(), s.c.tolist())
    z = zs[("CLASSIC_A", 0)]
    eq((z.role0, z.bottom, z.top, z.level, z.aux, z.known), (L.RES, 102.5, 102.5, 102.5, 102.5, 1), "CLASSIC_A")
    eq((z.atr, z.strength), (atr[0], max(2.5, 1.3) / atr[0]), "CLASSIC_A atr/strength")
    z = zs[("GAP_BEAR", 1)]
    eq((z.role0, z.ul, z.ll, z.bottom, z.top, z.level, z.true_gap), (L.RES, 101.5, 101.0, 101.0, 101.5, 101.2, 0), "GAP_BEAR")
    z = zs[("CLASSIC_V", 2)]
    eq((z.role0, z.level, z.aux), (L.SUP, 99.5, 99.5), "CLASSIC_V")
    z = zs[("GAP_BULL", 3)]
    eq((z.role0, z.ul, z.ll, z.bottom, z.top, z.level, z.true_gap), (L.SUP, 101.0, 101.1, 101.0, 101.1, 100.8, 1), "GAP_BULL true gap")
    assert not any(k[1] == 4 and k[0].startswith(("CLASSIC", "GAP")) for k in zs), "c==o has no color -> no pair"
    # Doji
    d = build([(100, 100.5, 99.5, 100), (100, 104, 99.8, 103.8), (103.8, 104.2, 103.6, 103.9), (103.9, 107, 103.8, 106.8)], "H1")[0]
    atr = L.compute_atr(d.h.tolist(), d.l.tolist(), d.c.tolist())
    dz = [z for z in L.detect_zones(d) if z.family.startswith("DOJI")]
    eq(len(dz), 1, "one doji")
    z = dz[0]
    eq((z.family, z.role0, z.bottom, z.top, z.level, z.aux, z.origin, z.known), ("DOJI_BULL", L.SUP, 103.6, 104.2, 103.9, 106.8, 2, 3), "DOJI_BULL")
    eq((z.atr, z.strength), (atr[2], (106.8 - 103.9) / atr[3]), "DOJI atr/strength")
    dm = [z for z in L.detect_zones(L.mirror_series(d)) if z.family.startswith("DOJI")]
    eq((dm[0].family, dm[0].bottom, dm[0].top, dm[0].level, dm[0].aux), ("DOJI_BEAR", -104.2, -103.6, -103.9, -106.8), "DOJI_BEAR mirror")
    # q không đóng qua đỉnh doji -> không có vùng
    d3 = build([(100, 100.5, 99.5, 100), (100, 104, 99.8, 103.8), (103.8, 104.2, 103.6, 103.9), (103.9, 104.2, 101.0, 101.2)], "H1")[0]
    eq([z for z in L.detect_zones(d3) if z.family.startswith("DOJI")], [], "no breakout close -> no doji zone")


def _events(z, s):
    lf = L.zone_life(z, s)
    idx, code, ep, rl = L.zone_events(z, lf, s)
    order = np.lexsort((code, idx))
    return [(int(idx[k]), L.EV_NAME[code[k]], int(ep[k]), L.ROLE_NAME[int(rl[k])]) for k in order], lf


def t_lifecycle_classic():
    s = build([(100, 102.6, 99.9, 102), (102, 102.2, 100.9, 101), (101, 101.5, 100.5, 101),
               (101, 102.5, 100.8, 101.2), (101.2, 102.8, 101, 102.5), (102.5, 103, 102.2, 102.8),
               (102.8, 103, 101.9, 102.3), (102.3, 102.4, 101, 101.5), (101.5, 102.1, 101.2, 101.6)], "H4")[0]
    z = next(z for z in L.detect_zones(s) if z.family == "CLASSIC_A" and z.origin == 0)
    eq(z.level, 102.0, "level=a.c")
    ev, lf = _events(z, s)
    eq(ev, [(3, "TOUCH_FIRST", 0, "RES"), (4, "INVALID", 0, "RES"), (4, "FLIP", 1, "SUP"),
            (6, "TOUCH_FIRST", 1, "SUP"), (7, "INVALID", 1, "SUP"), (7, "FLIP", 2, "RES"), (8, "TOUCH_FIRST", 2, "RES")], "events")
    eq(L.zone_state_at(z, lf, 1), (0, L.RES, "FRESH", 0), "state at known")
    eq(L.zone_state_at(z, lf, 2), (0, L.RES, "FRESH", 0), "no touch")
    eq(L.zone_state_at(z, lf, 3), (0, L.RES, "USED", 1), "wick through, close back = touch only")
    eq(L.zone_state_at(z, lf, 4), (1, L.SUP, "FLIPPED_FRESH", 0), "same-bar touch belongs to old epoch")
    eq(L.zone_state_at(z, lf, 5), (1, L.SUP, "FLIPPED_FRESH", 0), "no touch after flip")
    eq(L.zone_state_at(z, lf, 6), (1, L.SUP, "USED", 1), "touch in new epoch")
    eq(L.zone_state_at(z, lf, 7), (2, L.RES, "FLIPPED_FRESH", 0), "second flip")
    eq(L.zone_state_at(z, lf, 8), (2, L.RES, "USED", 1), "second flip then touch")


def t_lifecycle_same_bar_first_touch_invalid():
    z = L.Zone("H4", "CLASSIC_V", L.SUP, 100.0, 100.0, 100.0, 0, 1, 1.0, 1.0)
    s = build([(101, 101, 99, 100), (100.5, 102, 100.5, 101), (101, 101.5, 99.5, 99.8), (99.8, 99.9, 99, 99.5)], "H4")[0]
    ev, lf = _events(z, s)
    eq(ev, [(2, "TOUCH_FIRST", 0, "SUP"), (2, "INVALID", 0, "SUP"), (2, "FLIP", 1, "RES")], "fresh zone touched+invalidated same bar")
    eq(L.zone_state_at(z, lf, 3), (1, L.RES, "FLIPPED_FRESH", 0), "new epoch untouched")
    # nến gap qua mức mà không chạm: đổi vai không có TOUCH_FIRST
    s2 = build([(101, 101, 99, 100), (100.5, 102, 100.5, 101), (99, 99.5, 98, 98.5)], "H4")[0]
    ev2, _ = _events(z, s2)
    eq(ev2, [(2, "INVALID", 0, "SUP"), (2, "FLIP", 1, "RES")], "flip without touch")
    # biên chạm tính cả dấu bằng: high == bottom và low == top
    r = L.Zone("H4", "CLASSIC_A", L.RES, 102.0, 102.0, 102.0, 0, 1, 1.0, 1.0)
    s3 = build([(100, 102.6, 99.9, 102), (102, 102.2, 100.9, 101), (101, 102.0, 100.5, 102.0)], "H4")[0]
    eq(_events(r, s3)[0], [(2, "TOUCH_FIRST", 0, "RES")], "high == bottom is a touch; close == level keeps RES")
    s4 = build([(101, 101, 99, 100), (100.5, 102, 100.5, 101), (101, 101.5, 100.0, 100.0)], "H4")[0]
    eq(_events(z, s4)[0], [(2, "TOUCH_FIRST", 0, "SUP")], "low == top is a touch; close == level keeps role")


def t_invalidation_per_family():
    # GAP_BEAR: a giảm (110,111,104,105), z giảm (105,106,99,100) -> UL=z.h=106, LL=a.l=104, nối thân=105
    s = build([(110, 111, 104, 105), (105, 106, 99, 100), (100, 105.5, 99.5, 105.3), (105.3, 106.5, 105, 106.2),
               (106.2, 106.3, 104.5, 104.8), (104.8, 105, 103, 103.5)], "H4")[0]
    zs = L.detect_zones(s)
    g = next(z for z in zs if z.family == "GAP_BEAR" and z.origin == 0)
    eq((g.ul, g.ll, g.bottom, g.top, g.level), (106.0, 104.0, 104.0, 106.0, 105.0), "GAP_BEAR bounds")
    ev, _ = _events(g, s)
    eq(ev, [(2, "TOUCH_FIRST", 0, "RES"), (3, "INVALID", 0, "RES"), (3, "FLIP", 1, "SUP"),
            (4, "TOUCH_FIRST", 1, "SUP"), (5, "INVALID", 1, "SUP"), (5, "FLIP", 2, "RES")],
       "GAP: close over junction inside band = touch; close > UL invalidates RES; close < LL invalidates SUP")
    # Cùng dữ liệu nhưng luật CLASSIC (theo level=105) sẽ đổi vai ngay ở nến 2
    c = L.Zone("H4", "CLASSIC_A", L.RES, 105.0, 105.0, 105.0, 0, 1, 1.0, 1.0)
    evc, _ = _events(c, s)
    eq(evc[:3], [(2, "TOUCH_FIRST", 0, "RES"), (2, "INVALID", 0, "RES"), (2, "FLIP", 1, "SUP")], "CLASSIC flips at level")
    # DOJI_BULL: SUP hết khi c < đáy doji (103.6), không phải c < level (q.o=103.9)
    d = build([(100, 100.5, 99.5, 100), (100, 104, 99.8, 103.8), (103.8, 104.2, 103.6, 103.9), (103.9, 107, 103.8, 106.8),
               (106.8, 106.9, 103.7, 103.8), (103.8, 103.9, 103, 103.2)], "H4")[0]
    dz = next(z for z in L.detect_zones(d) if z.family == "DOJI_BULL")
    evd, _ = _events(dz, d)
    eq(evd, [(4, "TOUCH_FIRST", 0, "SUP"), (5, "INVALID", 0, "SUP"), (5, "FLIP", 1, "RES")], "DOJI invalid below doji low")
    # GAP true_gap: so thẳng với UL/LL (SUP hết khi c<LL, RES hết khi c>UL); đóng trong khoảng trống đổi vai mỗi nến
    tg = build([(100, 101, 99.5, 100.8), (101.5, 103, 101.2, 102.8), (102.8, 102.9, 101.3, 102.5), (102.5, 102.6, 101.05, 101.1),
                (101.1, 101.15, 101.02, 101.1), (101.1, 101.3, 100.5, 100.7), (100.7, 100.8, 100.4, 100.5)], "H4")[0]
    gz = next(z for z in L.detect_zones(tg) if z.family == "GAP_BULL" and z.origin == 0)
    eq((gz.ul, gz.ll, gz.bottom, gz.top, gz.true_gap), (101.0, 101.2, 101.0, 101.2, 1), "GAP_BULL true gap bounds")
    evg, _ = _events(gz, tg)
    eq(evg, [(3, "TOUCH_FIRST", 0, "SUP"), (3, "INVALID", 0, "SUP"), (3, "FLIP", 1, "RES"),
             (4, "TOUCH_FIRST", 1, "RES"), (4, "INVALID", 1, "RES"), (4, "FLIP", 2, "SUP"),
             (5, "TOUCH_FIRST", 2, "SUP"), (5, "INVALID", 2, "SUP"), (5, "FLIP", 3, "RES")], "true gap: close<LL / close>UL")
    # SWING/CLUSTER dùng level
    sw = L.Zone("H4", "SWING_HIGH", L.RES, 104.0, 106.0, 106.0, 0, 1, 1.0, 1.0)
    evs, _ = _events(sw, s)
    eq([e for e in evs if e[1] != "TOUCH_FIRST"][:2], [(3, "INVALID", 0, "RES"), (3, "FLIP", 1, "SUP")], "SWING RES invalid c > level")


# ---- 411
def t_411_sell_standard():
    specs = BASE + [(106.5, 107, 104, 104.5), (104.5, 104.8, 99, 99.5), (99.5, 103, 99, 102.5), (102.5, 105.5, 102, 105)] + FILL
    s, m1, su = sel(specs)
    f = fields(s, m1, su)
    eq(f["ready_at"], L.fmt_time(int(s.ct[15])), "ready_at = close(p2+3)")
    eq((f["A"], f["p1"], f["B"], f["p2"]), ("100.000", "120.000", "105.000", "118.000"), "A/p1/B/p2")
    eq((f["state"], f["break1_bar"], f["break2_bar"], f["touch_bar"]), ("USED", tstr(s, 16), tstr(s, 17), tstr(s, 19)), "flow")
    eq((f["break1_m1"], f["break2_m1"], f["touch_m1"], f["ambiguous_reason"], f["order_flag"]), ("", "", "", "", "0"), "no M1 needed")


def t_411_buy_standard():
    specs = BASE + [(106.5, 107, 104, 104.5), (104.5, 104.8, 99, 99.5), (99.5, 103, 99, 102.5), (102.5, 105.5, 102, 105)] + FILL
    s, m1, piv, setups = run_fixture([neg_spec(x) for x in specs])
    su = find_setup(setups, sid_of(s, "BUY", PIV))
    f = fields(s, m1, su)
    eq((f["A"], f["p1"], f["B"], f["p2"]), ("-100.000", "-120.000", "-105.000", "-118.000"), "BUY A/p1/B/p2")
    eq((f["state"], f["break1_bar"], f["break2_bar"], f["touch_bar"]), ("USED", tstr(s, 16), tstr(s, 17), tstr(s, 19)), "BUY flow")


def t_411_only_b():
    specs = BASE + [(106.5, 107, 104, 104.5), (104.5, 106, 101, 105), (105, 106, 102, 103)] + FILL
    s, m1, su = sel(specs)
    eq((su.state, su.break1[0], su.break2[0], su.touch[0]), ("BREAK1", 16, -1, -1), "only B broken")


def t_411_miss():
    specs = BASE + [(106.5, 107, 104, 104.5), (104.5, 105.5, 101, 105), (104.9, 104.9, 99, 99.5), (99.5, 105.5, 99.2, 105)] + FILL
    s, m1, su = sel(specs)
    eq((su.state, su.break1[0], su.break2[0], su.touch[0]), ("USED", 16, 18, 19), "touch while BREAK1 is MISS")


def t_411_same_bar_double_break():
    tail = [(99.5, 103, 99.2, 102.5), (102.5, 105.5, 102, 105)] + FILL
    # m0 không phá, m1 mở giữa A và B rồi phá A -> chấp nhận
    s, m1, su = sel(BASE + [[(106.5, 107, 106, 106.2), (103, 104, 99, 99.5)]] + tail)
    f = fields(s, m1, su)
    eq((f["state"], f["break1_bar"], f["break2_bar"], f["touch_bar"]), ("USED", tstr(s, 16), tstr(s, 16), tstr(s, 18)), "open in [A,B)")
    eq((f["break1_m1"], f["break2_m1"], f["touch_m1"]), (L.fmt_time(int(s.t[16]) + 60),) * 2 + ("",), "m1 times")
    # B ở m0, A ở m1
    s, m1, su = sel(BASE + [[(106.5, 107, 104, 104.5), (104.5, 104.8, 99, 99.5)]] + tail)
    f = fields(s, m1, su)
    eq((f["break1_m1"], f["break2_m1"]), (L.fmt_time(int(s.t[16])), L.fmt_time(int(s.t[16]) + 60)), "B then A in two minutes")
    # một nến M1 mở trên B, phá cả hai, đóng trên B -> USED ngay trong phút đó
    s, m1, su = sel(BASE + [[(106.5, 107, 99, 105.5)]] + tail)
    eq((su.state, su.break1, su.break2, su.touch), ("USED", (16, su.break1[1]), (16, su.break1[1]), (16, su.break1[1])), "open>=B close>=B")


def t_411_gap_both():
    s, m1, su = sel(BASE + [[(106.5, 107, 106, 106.2), (99.8, 99.9, 99, 99.5)], (99.5, 105.5, 99.2, 105)] + FILL)
    f = fields(s, m1, su)
    eq((f["state"], f["ambiguous_reason"], f["break1_bar"], f["break2_bar"], f["touch_bar"]), ("AMBIGUOUS", "GAP_BOTH", "", "", ""), "gap through both")
    eq(su.amb_bar, 16, "ambiguous at bar 16")
    eq((f["ambiguous_at"], f["fresh_at"]), (L.fmt_time(int(s.ct[16])), ""), "ambiguous_at = close of the TF bar")


def t_411_touch_same_m1():
    s, m1, su = sel(BASE + [(106.5, 107, 104, 104.5), [(104.5, 105.5, 99, 99.5)], (99.5, 105.5, 99.2, 105)] + FILL)
    f = fields(s, m1, su)
    m = L.fmt_time(int(s.t[17]))
    eq((f["state"], f["ambiguous_reason"], f["break1_bar"], f["break2_bar"], f["break2_m1"], f["touch_bar"], f["ambiguous_at"]),
       ("AMBIGUOUS", "TOUCH_SAME_M1", tstr(s, 16), tstr(s, 17), m, "", L.fmt_time(int(s.ct[17]))),
       "close < B: A-break recorded (certain), touch unknown")
    # SHAPE: một phút mở trên B, phá cả B và A, đóng dưới B -> ghi phá B+A ở m rồi mơ hồ ở bước chạm
    s, m1, su = sel(BASE + [[(106.5, 107, 99, 99.5)], (99.5, 105.5, 99.2, 105)] + FILL)
    f = fields(s, m1, su)
    m = L.fmt_time(int(s.t[16]))
    eq((f["state"], f["ambiguous_reason"], f["break1_bar"], f["break2_bar"], f["break1_m1"], f["break2_m1"], f["touch_bar"]),
       ("AMBIGUOUS", "TOUCH_SAME_M1", tstr(s, 16), tstr(s, 16), m, m, ""), "open>=B, both broken, close<B")
    s, m1, su = sel(BASE + [(106.5, 107, 104, 104.5), [(104.5, 105.5, 99, 105.2)], (105.2, 106, 104, 104.5)] + FILL)
    f = fields(s, m1, su)
    m = L.fmt_time(int(s.t[17]))
    eq((f["state"], f["break2_bar"], f["touch_bar"], f["break2_m1"], f["touch_m1"], f["ambiguous_reason"]),
       ("USED", tstr(s, 17), tstr(s, 17), m, m, ""), "close >= B resolves touch")
    # TF: phá A và h>=B ở nến 17, nhưng M1 cho thấy chạm (MISS) trước, phá A sau, rồi mới chạm B
    s, m1, su = sel(BASE + [(106.5, 107, 104, 104.5), [(104.5, 105.5, 104, 104.2), (104.2, 104.3, 99, 99.5), (99.5, 105.1, 99.4, 104.9)]] + FILL)
    eq((su.state, su.break2, su.touch), ("USED", (17, su.break2[1]), (17, su.touch[1])), "MISS then A then touch inside one bar")
    eq((int(m1.t[su.break2[1]] - s.t[17]), int(m1.t[su.touch[1]] - s.t[17])), (60, 120), "M1 order")


def t_411_used_before_known_and_expired():
    specs = BASE[:13] + [(117.5, 117.8, 104, 104.5), (104.5, 104.8, 99, 99.5), (99.5, 106, 99.2, 105.5)] + FILL
    s, m1, su = sel(specs)
    eq((su.state, su.break1[0], su.break2[0], su.touch[0], su.ready), ("USED_BEFORE_KNOWN", 13, 14, 15, 15), "touch in ready bar")
    flat = (99.5, 99.5, 99.5, 99.5)
    base = BASE + [(106.5, 107, 104, 104.5), (104.5, 104.8, 99, 99.5)]
    s, m1, su = sel(base + [flat] * (15 + 900 - 17))           # bar cuối = 915 = ready+900
    eq((s.n - 1, su.state, su.break2[0]), (915, "EXPIRED", 17), "expired after ready+900")
    s, m1, su = sel(base + [flat] * (15 + 900 - 18))
    eq((s.n - 1, su.state), (914, "FRESH"), "not yet expired at ready+899")
    s, m1, su = sel(base + [flat] * (15 + 900 - 17) + [(99.5, 106, 99, 105)])
    eq(su.state, "EXPIRED", "touch at ready+901 is too late")


def t_411_p2_bar():
    pre = BASE[:10] + [(106, 111, 105.5, 110.5), (110.5, 113, 110, 112.5), (112.5, 115, 112, 114.5)]
    post = [(105, 105.5, 103, 103.5), (103.5, 104, 101, 101.5), (101.5, 102, 100.5, 101), (101, 101.5, 99, 99.5),
            (99.5, 105.2, 99.4, 105)] + FILL
    piv = (3, 6, 9, 13)
    s, m1, piv_rows, setups = run_fixture(pre + [[(114.5, 118, 114, 117.5), (117.5, 117.6, 104.5, 105)]] + post)
    su = find_setup(setups, sid_of(s, "SELL", piv))
    f = fields(s, m1, su)
    eq((f["state"], f["break1_bar"], f["break1_m1"], f["break2_bar"], f["touch_bar"]),
       ("USED", tstr(s, 13), L.fmt_time(int(s.t[13]) + 60), tstr(s, 17), tstr(s, 18)), "break inside p2 bar after the high")
    s, m1, piv_rows, setups = run_fixture(pre + [[(114.5, 118, 104.5, 105)]] + post)
    su = find_setup(setups, sid_of(s, "SELL", piv))
    eq((su.state, su.reason, su.break1[0]), ("AMBIGUOUS", "P2_BAR", -1), "low<B in the M1 of the high")
    s, m1, piv_rows, setups = run_fixture(pre + [("NOM1", (114.5, 118, 104.5, 105))] + post)
    su = find_setup(setups, sid_of(s, "SELL", piv))
    eq((su.state, su.reason), ("AMBIGUOUS", "P2_BAR"), "no M1 for p2 bar")
    # NO_M1 khi phải xét M1 ở nến sau
    s, m1, su = sel(BASE + [("NOM1", (106.5, 107, 99, 99.5)), (99.5, 105.5, 99.2, 105)] + FILL)
    eq((su.state, su.reason, su.amb_bar), ("AMBIGUOUS", "NO_M1", 16), "NO_M1")


DUAL_PRE = BASE[:10] + [(106, 111, 105.5, 110.5), (110.5, 113, 110, 112.5), (112.5, 115, 112, 114.5)]
DUAL_POST = [(110, 112, 108, 109), (109, 111, 107, 108), (108, 110, 106, 107), (107, 108, 106.5, 107.5)]


def _dual(bar13):
    s, m1, piv, setups = run_fixture(DUAL_PRE + [bar13] + DUAL_POST)
    orders = [r for r in piv if r[0] == 13]
    return s, m1, orders, {x.sid: x for x in setups}


def t_411_dual_pivot_ordered():
    s, m1, orders, st = _dual([(114.5, 118, 114, 117), (117, 117.2, 104, 106)])
    eq([(r[1], r[4]) for r in orders], [("H", "HIGH_FIRST"), ("L", "HIGH_FIRST")], "HIGH_FIRST pivots")
    sell_b9 = sid_of(s, "SELL", (3, 6, 9, 13))
    buy = sid_of(s, "BUY", (6, 9, 13, 13))
    sell_b13 = sid_of(s, "SELL", (3, 6, 13, 13))
    assert sell_b9 in st and buy in st and sell_b13 not in st, sorted(st)
    eq((st[sell_b9].flag, st[buy].flag), (0, 0), "resolved order -> no flag")
    s, m1, orders, st = _dual([(114.5, 114.6, 104, 105), (105, 118, 104.8, 117)])
    eq([r[4] for r in orders], ["LOW_FIRST", "LOW_FIRST"], "LOW_FIRST pivots")
    assert sell_b13 in st and sell_b9 not in st and buy not in st, sorted(st)
    eq(st[sell_b13].flag, 0, "LOW_FIRST no flag")


def t_411_dual_pivot_fork():
    for bar13, want in (([(114.5, 118, 104, 106)], "UNRESOLVED"), (("NOM1", (114.5, 118, 104, 106)), "NO_DATA")):
        s, m1, orders, st = _dual(bar13)
        eq([r[4] for r in orders], [want, want], f"{want} pivots")
        keys = [sid_of(s, "SELL", (3, 6, 9, 13)), sid_of(s, "BUY", (6, 9, 13, 13)), sid_of(s, "SELL", (3, 6, 13, 13))]
        for k in keys:
            assert k in st, (k, sorted(st))
            eq(st[k].flag, 1, f"{want}: setup only in one branch -> AMBIGUOUS_ORDER")
        eq(st[keys[0]].ready, 16, "ready at p+3")


def t_411_fork_common_key_not_flagged():
    # Nến 16 vừa đỉnh vừa đáy, cùng một phút (UNRESOLVED). Đỉnh 117.9 không vượt H12=118 nên nhánh
    # "đỉnh trước" bỏ qua đỉnh; cả hai nhánh cùng nối đáy 103 -> BUY (6,9,12,16) phát ở mọi nhánh -> cờ 0.
    specs = BASE + [[(106.5, 117.9, 103, 107)], (104, 108, 103.5, 107), (107, 109, 104, 108), (108, 110, 105, 109)] + FILL
    s, m1, piv, setups = run_fixture(specs)
    eq([r[4] for r in piv if r[0] == 16], ["UNRESOLVED", "UNRESOLVED"], "dual bar 16 unresolved")
    su = find_setup(setups, sid_of(s, "BUY", (6, 9, 12, 16)))
    eq((su.flag, su.ready), (0, 19), "key emitted in every branch -> order_flag 0")


BRANCH_FP = ("10:L,14:H,18:L,22:H,22:L/10:H,14:L,18:H,22:L,22:H/10:L,10:H,14:L,18:H,22:L,22:H/10:H,10:L,14:H,18:L,22:H,22:L/"
             "10:L,14:H,14:L,18:H,22:L,22:H/10:H,14:L,14:H,18:L,22:H,22:L/10:L,14:H,18:L,18:H,22:L,22:H/10:H,14:L,18:H,18:L,22:H,22:L")


def _fork_branches(duals):
    # Lặp lại vòng tách nhánh của run_411 cho các nến vừa đỉnh vừa đáy không phân giải được.
    branches = [()]
    for p, hp, lp in duals:
        kids = []
        for br in branches:
            for seq in (((p, 1, hp), (p, -1, lp)), ((p, -1, lp), (p, 1, hp))):
                v, em = list(br), {}
                for pv in seq:
                    L._feed(v, pv, em)
                kids.append(tuple(v))
        uniq = list(dict.fromkeys(kids))
        branches = L._prune_branches(uniq) if len(uniq) > L.BRANCH_MAX else uniq
    return branches


def t_411_branch_prune():
    # 4 nến hai pivot liên tiếp (16 nhánh) -> giữ 8 theo khóa không đổi khi soi gương; MQL T14d dùng cùng chuỗi.
    duals = [(10, 110, 90), (14, 112, 88), (18, 114, 86), (22, 116, 84)]
    br = _fork_branches(duals)
    order = sorted(br, key=lambda v: (L._mirror_key(v), tuple(pv[1] for pv in v)))
    got = "/".join(",".join(f"{pv[0]}:{'H' if pv[1] > 0 else 'L'}" for pv in v) for v in order)
    eq(got, BRANCH_FP, "kept branches")
    mir = _fork_branches([(p, -lo, -hi) for p, hi, lo in duals])
    eq(set(mir), {tuple((pv[0], -pv[1], -pv[2]) for pv in v) for v in br}, "mirror keeps the mirrored branches")


def t_411_research_columns():
    # p2 bị vượt khi chưa phá B (nến 16), phá B (17), chạm B khi chưa phá A (18), phá A bằng M1 (19), chạm (20)
    specs = BASE + [(106.5, 119, 106, 118), (118, 118.2, 104, 104.5), (104.5, 105.5, 104.2, 105),
                    [(105, 105.2, 104.5, 104.6), (104.6, 104.8, 99, 99.5)], (99.5, 105.5, 99.2, 105)] + FILL
    s, m1, su = sel(specs)
    f = fields(s, m1, su)
    eq((f["state"], f["break1_bar"], f["break2_bar"], f["touch_bar"]), ("USED", tstr(s, 17), tstr(s, 19), tstr(s, 20)), "flow")
    eq((f["p2_exceeded_bar"], f["pre_break2_touch_bar"]), (tstr(s, 16), tstr(s, 18)), "research columns")
    eq(f["fresh_at"], L.fmt_time(int(s.t[19]) + 120), "fresh_at = close of the M1 bar breaking A")
    eq(f["ambiguous_at"], "", "no ambiguity")
    # vượt p2 và chạm B trong phút trước phút phá A (cùng một nến khung)
    specs = BASE + [(106.5, 107, 104, 104.5), [(104.5, 119, 104.2, 118.5), (118.5, 118.6, 104.5, 104.6), (104.6, 104.8, 99, 99.5)],
                    (99.5, 105.5, 99.2, 105)] + FILL
    s, m1, su = sel(specs)
    f = fields(s, m1, su)
    eq((f["p2_exceeded_bar"], f["pre_break2_touch_bar"], f["break2_m1"]), (tstr(s, 17), tstr(s, 17), L.fmt_time(int(s.t[17]) + 120)),
       "research columns from M1 before the A-break minute")
    # chạm đúng bằng p2 (high == p2) không phải "vượt" (ở cả nến khung và nến M1)
    specs = BASE + [(106.5, 118, 106, 117), (117, 117.2, 104, 104.5),
                    [(104.5, 118, 104.2, 117.5), (117.5, 117.6, 104.5, 104.6), (104.6, 104.8, 99, 99.5)], (99.5, 105.5, 99.2, 105)] + FILL
    s, m1, su = sel(specs)
    f = fields(s, m1, su)
    eq((f["state"], f["p2_exceeded_bar"], f["pre_break2_touch_bar"], f["break2_bar"]), ("USED", "", tstr(s, 18), tstr(s, 18)),
       "high == p2 is not an exceed")
    # phá A trước ready -> fresh_at = ready_at
    specs = BASE[:13] + [(117.5, 117.8, 104, 104.5), (104.5, 104.8, 99, 99.5), (99.5, 103, 99.2, 102.5)] + FILL + [(102, 105.5, 101.9, 105)]
    s, m1, su = sel(specs)
    f = fields(s, m1, su)
    eq((f["state"], f["fresh_at"], f["ready_at"]), ("USED", f["ready_at"], L.fmt_time(int(s.ct[15]))), "fresh_at = max(ready_at, ...)")


# ---------------------------------------------------------------- dữ liệu thật
REAL = {}


def real():
    if "full" not in REAL:
        t = time.time()
        data, m1 = L.load_data()
        REAL["raw"] = (data, m1)
        REAL["full"] = L.run_all(data, m1)
        INFO.append(f"full in-process run {time.time() - t:.1f}s")
    return REAL["full"]


def cut_setup_line(res, su, T):
    s = res.data[su.tf]
    vis = lambda ev: ev[0] >= 0 and int(s.ct[ev[0]]) <= T
    c = copy.copy(su)
    for name in ("break1", "break2", "touch"):
        if not vis(getattr(su, name)):
            setattr(c, name, (-1, -1))
    c.reason = ""
    for name in ("pre_touch", "p2x"):
        v = getattr(su, name)
        if v >= 0 and int(s.ct[v]) > T:
            setattr(c, name, -1)
    if su.state == L.AMB and int(s.ct[su.amb_bar]) <= T:
        c.state, c.reason = L.AMB, su.reason
    elif c.touch[0] >= 0:
        c.state = L.USED_BK if su.touch[0] <= su.ready else L.USED
    elif su.state == L.EXPIRED and int(s.ct[su.ready + L.EXPIRY]) <= T:
        c.state = L.EXPIRED
    elif c.break2[0] >= 0:
        c.state = L.FRESH
    elif c.break1[0] >= 0:
        c.state = L.BREAK1
    else:
        c.state = L.SHAPE
    return L.setup_line(s, res.m1, c)


def event_keys(res, zid_to_full):
    ev = res.ev
    zi = np.array([zid_to_full[z.zid] for z in res.zones], np.int64)[ev["zi"]] if len(ev["zi"]) else np.zeros(0, np.int64)
    return np.stack([ev["time"], zi, ev["code"], ev["epoch"], ev["role"]], axis=1) if len(zi) else np.zeros((0, 5), np.int64)


def sort_rows(a):
    if not len(a):
        return a
    return a[np.lexsort(a.T[::-1])]


def compare_prefix(full, pre, T, label):
    mism = {}
    Ts = L.fmt_time(T)
    fp = [ln for ln in L.pivot_lines(full) if ln.split(";")[4] <= Ts]
    mism["pivots"] = _diff(fp, L.pivot_lines(pre))
    fz = [L.zone_line(full, z) for z in full.zones if int(full.data[z.tf].ct[z.known]) <= T]
    mism["zones"] = _diff(fz, L.zone_lines(pre))
    zid_full = {z.zid: i for i, z in enumerate(full.zones)}
    missing = [z.zid for z in pre.zones if z.zid not in zid_full]
    mism["zones_missing_in_full"] = len(missing)
    ef = event_keys(full, zid_full)
    ef = ef[ef[:, 0] <= T]
    ep = event_keys(pre, zid_full)
    ef, ep = sort_rows(ef), sort_rows(ep)
    mism["events"] = 0 if (ef.shape == ep.shape and np.array_equal(ef, ep)) else max(1, abs(len(ef) - len(ep)))
    # trạng thái vùng tại T
    bad = 0
    for z, lf in zip(pre.zones, pre.lives):
        fi = zid_full[z.zid]
        s_full = full.data[z.tf]
        idx_full = int(np.searchsorted(s_full.ct, T, side="right")) - 1
        a = L.zone_state_at(full.zones[fi], full.lives[fi], idx_full)
        b = L.zone_state_at(z, lf, pre.data[z.tf].n - 1)
        bad += a != b
    mism["zone_state_at_T"] = bad
    fs = [ln for ln in L.snapshot_lines(full) if ln[:19] <= Ts]
    mism["snapshots"] = _diff(fs, L.snapshot_lines(pre))
    fsu = []
    for tf in L.S411_TFS:
        s = full.data[tf]
        for su in sorted(full.setups[tf], key=lambda x: (x.ready, x.sid)):
            if int(s.ct[su.ready]) <= T:
                fsu.append(cut_setup_line(full, su, T))
    mism["setups"] = _diff(fsu, L.setup_lines(pre))
    counts = f"pivots={len(fp)} zones={len(fz)} events={len(ep)} snaps={len(fs)} setups={len(fsu)}"
    INFO.append(f"prefix {label}: {counts} mismatches={mism}")
    return mism


def _diff(a, b):
    if a == b:
        return 0
    sa, sb = set(a), set(b)
    n = len(sa ^ sb) + abs(len(a) - len(b)) * (sa == sb)
    ex = sorted(sa - sb)[:3], sorted(sb - sa)[:3]
    INFO.append(f"  diff example full-only={ex[0]} prefix-only={ex[1]}")
    return max(n, 1)


PREFIX_TS = ["2023.02.02 13:30:00", "2023.06.13 14:37:00", "2024.03.07 13:37:00", "2025.01.15 00:00:00",
             "2025.11.20 16:45:00", "2026.09.25 00:00:00"]


def t_prefix_real():
    full = real()
    data, m1 = REAL["raw"]
    total = {}
    for ts in PREFIX_TS:
        T = L.parse_time(ts)
        d2, m2 = L.prepare(data, m1, T)
        pre = L.run_all(d2, m2, T)
        REAL[f"pre:{ts}"] = pre
        mm = compare_prefix(full, pre, T, ts)
        for k, v in mm.items():
            total[k] = total.get(k, 0) + v
    eq(sum(total.values()), 0, f"prefix mismatches {total}")


def t_prefix_cli(scratch: Path):
    real()
    ts = "2024.03.07 13:37:00"
    out = scratch / "cli_prefix_2024-03-07"
    if out.exists() and any(out.iterdir()):
        out = Path(tempfile.mkdtemp(prefix="cli_prefix_", dir=scratch))
    cmd = [sys.executable, "-B", str(LIB_PATH), "--out", str(out), "--until", ts]
    r = subprocess.run(cmd, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]
    pre = REAL.get(f"pre:{ts}")
    if pre is None:
        data, m1 = REAL["raw"]
        T = L.parse_time(ts)
        pre = L.run_all(*L.prepare(data, m1, T), T)
    want = {"pivots.csv": L.pivot_lines(pre), "zones.csv": L.zone_lines(pre), "zone_snapshots.csv": L.snapshot_lines(pre),
            "setups.csv": L.setup_lines(pre), "zone_events.csv": list(L.event_lines(pre))}
    for name, lines in want.items():
        raw = (out / name).read_bytes()
        assert not raw.startswith(b"\xef\xbb\xbf"), f"{name} has BOM"
        got = raw.decode("utf-8").split("\n")
        eq(got[0], L.HEADERS[name], f"{name} header")
        eq(got[1:-1], lines, f"{name} rows")
        eq(got[-1], "", f"{name} ends with newline")
    r2 = subprocess.run(cmd, capture_output=True, text=True)
    eq(r2.returncode, 2, "refuse to overwrite non-empty --out")
    INFO.append(f"CLI --until {ts} -> {out} identical to in-process prefix run")


M_FAM = {"SWING_HIGH": "SWING_LOW", "SWING_LOW": "SWING_HIGH", "CLUSTER_HIGH": "CLUSTER_LOW", "CLUSTER_LOW": "CLUSTER_HIGH",
         "CLASSIC_V": "CLASSIC_A", "CLASSIC_A": "CLASSIC_V", "GAP_BULL": "GAP_BEAR", "GAP_BEAR": "GAP_BULL",
         "DOJI_BULL": "DOJI_BEAR", "DOJI_BEAR": "DOJI_BULL"}
M_ROLE = {"SUP": "RES", "RES": "SUP"}
M_SIDE = {"H": "L", "L": "H", "BUY": "SELL", "SELL": "BUY"}
M_ORDER = {"HIGH_FIRST": "LOW_FIRST", "LOW_FIRST": "HIGH_FIRST"}


def neg(x: str) -> str:
    return "" if x == "" else (x[1:] if x.startswith("-") else "-" + x)


def m_zid(zid: str) -> str:
    tf, fam, t, v = zid.split("|")
    return "|".join([tf, M_FAM[fam], t, v])


def mirror_zone_line(ln):
    f = ln.split(";")
    zid, tf, fam, role, bot, top, lev, ul, ll, ot, ka, atr, st, ver, mem, aux, tg = f
    return ";".join([m_zid(zid), tf, M_FAM[fam], M_ROLE[role], neg(top), neg(bot), neg(lev), neg(ll), neg(ul),
                     ot, ka, atr, st, ver, mem, neg(aux), tg])


def mirror_pivot_line(ln):
    tf, side, bt, price, ka, order = ln.split(";")
    return ";".join([tf, M_SIDE[side], bt, neg(price), ka, M_ORDER.get(order, order)])


def mirror_snap_line(ln):
    cp, zid, e, role, st, cnt = ln.split(";")
    return ";".join([cp, m_zid(zid), e, M_ROLE[role], st, cnt])


def mirror_setup_line(ln):
    f = ln.split(";")
    sid = f[0].split("|")
    sid[1] = M_SIDE[sid[1]]
    f[0] = "|".join(sid)
    f[2] = M_SIDE[f[2]]
    for i in (3, 4, 5, 6):
        f[i] = neg(f[i])
    return ";".join(f)


def t_mirror_real():
    full = real()
    data, m1 = REAL["raw"]
    t = time.time()
    mir = L.run_all(*L.prepare(data, m1, None, mirror=True))
    INFO.append(f"mirror in-process run {time.time() - t:.1f}s")
    mism = {}
    mism["pivots"] = _diff(sorted(mirror_pivot_line(x) for x in L.pivot_lines(full)), sorted(L.pivot_lines(mir)))
    mism["zones"] = _diff(sorted(mirror_zone_line(x) for x in L.zone_lines(full)), sorted(L.zone_lines(mir)))
    mism["snapshots"] = _diff(sorted(mirror_snap_line(x) for x in L.snapshot_lines(full)), sorted(L.snapshot_lines(mir)))
    mism["setups"] = _diff(sorted(mirror_setup_line(x) for x in L.setup_lines(full)), sorted(L.setup_lines(mir)))
    zid_full = {m_zid(z.zid): i for i, z in enumerate(full.zones)}
    ef = event_keys(full, {z.zid: i for i, z in enumerate(full.zones)})
    ef[:, 4] = -ef[:, 4]
    em = event_keys(mir, zid_full)
    ef, em = sort_rows(ef), sort_rows(em)
    mism["events"] = 0 if (ef.shape == em.shape and np.array_equal(ef, em)) else max(1, abs(len(ef) - len(em)))
    n = {"pivots": sum(len(v) for v in full.pivots.values()), "zones": len(full.zones), "events": len(ef),
         "snapshots": len(full.snaps), "setups": sum(len(v) for v in full.setups.values())}
    INFO.append(f"mirror compared {n} mismatches={mism}")
    eq(sum(mism.values()), 0, f"mirror mismatches {mism}")


def t_leak_case():
    full = real()
    T = L.parse_time("2023.02.02 13:30:00")
    pre = REAL.get("pre:2023.02.02 13:30:00")
    if pre is None:
        data, m1 = REAL["raw"]
        pre = L.run_all(*L.prepare(data, m1, T), T)
    byid = {z.zid: (z, lf) for z, lf in zip(full.zones, full.lives)}
    pre_ids = {z.zid for z in pre.zones}
    for zid in ("H1|GAP_BEAR|2023.02.02 12:00:00|v1", "H4|GAP_BEAR|2023.02.02 08:00:00|v1", "D1|CLASSIC_A|2023.02.01 00:00:00|v1"):
        assert zid in byid, f"{zid} should exist in the full run"
        z = byid[zid][0]
        ka = int(full.data[z.tf].ct[z.known])
        assert ka > T, f"{zid} known_at {L.fmt_time(ka)} must be > T"
        assert zid not in pre_ids, f"{zid} must not be known at T"
        INFO.append(f"leak: {zid} known_at={L.fmt_time(ka)} (> T) level={z.level:.3f} -> not known at 13:30")
    zid = "H4|CLASSIC_A|2023.02.01 20:00:00|v1"
    z, lf = byid[zid]
    eq(f"{z.level:.3f}", "1953.043", "H4 CLASSIC_A level")
    s = full.data["H4"]
    idx = int(np.searchsorted(s.ct, T, side="right")) - 1
    st = L.zone_state_at(z, lf, idx)
    k = next(i for i, x in enumerate(pre.zones) if x.zid == zid)
    pz, plf = pre.zones[k], pre.lives[k]
    st_pre = L.zone_state_at(pz, plf, pre.data["H4"].n - 1)
    eq(st, st_pre, "prefix and full agree")
    evs = [(L.fmt_time(int(s.ct[i])), L.EV_NAME[c], int(e), L.ROLE_NAME[int(r)])
           for i, c, e, r in zip(*L.zone_events(z, lf, s)) if int(s.ct[i]) <= T]
    evs.sort()
    closes = [(L.fmt_time(int(s.t[k])), f"{s.c[k]:.3f}") for k in range(z.known, idx + 1)]
    INFO.append(f"leak: {zid} known_at={L.fmt_time(int(s.ct[z.known]))} closed bars used={closes} "
                f"events<=T={evs} state@T epoch={st[0]} role={L.ROLE_NAME[st[1]]} state={st[2]} touches={st[3]}")
    eq(L.ROLE_NAME[st[1]], "SUP", "H4 CLASSIC_A must already be support at 13:30 from closed bars")


def t_h4_cluster_regression():
    full = real()
    vs = [z for z in full.zones if z.tf == "H4" and z.family == "CLUSTER_HIGH" and z.zid.split("|")[2] == "2026.08.07 12:00:00"]
    s = full.data["H4"]
    desc = [(z.zid, f"{z.bottom:.3f}", f"{z.top:.3f}", f"{z.level:.3f}", L.fmt_time(int(s.ct[z.known])), z.members) for z in vs]
    INFO.append(f"H4 regression cluster versions: {desc}")
    got = {z.version: z for z in vs}
    assert 1 in got and 2 in got, desc
    v1, v2 = got[1], got[2]
    eq((f"{v1.bottom:.3f}", f"{v1.top:.3f}", L.fmt_time(int(s.ct[v1.known])), v1.members),
       ("4366.121", "4371.969", "2026.09.17 08:00:00", 2), "v1")
    eq((f"{v2.bottom:.3f}", f"{v2.top:.3f}", f"{v2.level:.3f}", L.fmt_time(int(s.ct[v2.known])), v2.members),
       ("4366.378", "4371.969", "4370.435", "2026.09.23 08:00:00", 3), "v2")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixtures-only", action="store_true")
    ap.add_argument("--scratch", default=tempfile.gettempdir())
    args = ap.parse_args()
    t0 = time.time()
    SCRATCH[0] = args.scratch
    Path(args.scratch).mkdir(parents=True, exist_ok=True)
    fixtures = [
        ("T01 known_at=close, forming row dropped, M1 concat", t_known_at_and_forming_row),
        ("T02 ATR formula incl i==14", t_atr),
        ("T03 pivot equality edges", t_pivot_equality),
        ("T04 SWING", t_swing),
        ("T05a cluster choice (nearest centre, tie, 180 bars, tolerance)", t_cluster_choice),
        ("T05b cluster versions (old version unchanged)", t_cluster_versioned),
        ("T07a Classic/GAP/Doji detection", t_rare_detection),
        ("T07b invalidation rules per family", t_invalidation_per_family),
        ("T08a lifecycle FRESH->USED->INVALID->FLIPPED_FRESH", t_lifecycle_classic),
        ("T08b same-bar first touch + invalidate, flip without touch", t_lifecycle_same_bar_first_touch_invalid),
        ("T09a 411 SELL standard", t_411_sell_standard),
        ("T09b 411 BUY standard (mirror fixture)", t_411_buy_standard),
        ("T10 411 only B broken", t_411_only_b),
        ("T11 411 MISS touch ignored", t_411_miss),
        ("T12a 411 same-bar double break via M1", t_411_same_bar_double_break),
        ("T12b 411 GAP_BOTH", t_411_gap_both),
        ("T13 411 TOUCH_SAME_M1 vs close>=B", t_411_touch_same_m1),
        ("T15 411 USED_BEFORE_KNOWN, EXPIRED", t_411_used_before_known_and_expired),
        ("T15b 411 P2_BAR / NO_M1", t_411_p2_bar),
        ("T14a dual pivot ordered by M1", t_411_dual_pivot_ordered),
        ("T14b dual pivot UNRESOLVED/NO_DATA -> fork + AMBIGUOUS_ORDER", t_411_dual_pivot_fork),
        ("T14c fork: key emitted in all branches keeps order_flag 0", t_411_fork_common_key_not_flagged),
        ("T14d >8 branches: mirror-invariant prune, same as MQL", t_411_branch_prune),
        ("T21 411 research columns (43.12.5) + fresh_at/ambiguous_at", t_411_research_columns),
    ]
    for name, fn in fixtures:
        check(name, fn)
    if not args.fixtures_only:
        scratch = Path(args.scratch)
        scratch.mkdir(parents=True, exist_ok=True)
        check("T16 prefix real data (6 cut points)", t_prefix_real)
        check("T16b CLI --until files == in-process prefix; refuse overwrite", lambda: t_prefix_cli(scratch))
        check("T18 mirror real data incl M1", t_mirror_real)
        check("T19 leak case 2023-02-02 13:30", t_leak_case)
        check("T06 H4 cluster regression ~4366-4372", t_h4_cluster_regression)
    print("---- info")
    for x in INFO:
        print(x)
    n = len(RESULTS)
    a = sum(1 for r in RESULTS if r[1])
    print(f"elapsed {time.time() - t0:.1f}s")
    print(f"TOTAL {n} | PASS {a} | FAIL {n - a}")
    return 0 if a == n else 1


if __name__ == "__main__":
    raise SystemExit(main())
