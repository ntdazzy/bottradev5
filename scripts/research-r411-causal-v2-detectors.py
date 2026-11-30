#!/usr/bin/env python3
"""R411 causal-v2 — oracle Python độc lập cho detector M1 (SPEC R411 mục 43).

Chỉ đọc CSV nến MT5 đã xuất; không gửi lệnh; không import script nghiên cứu cũ.
Mỗi khung xử lý nến j khi nến j đóng, chỉ dùng nến <= j và nến M1 nằm trong nến khung đã đóng,
nên chạy tới T (--until) phải giống chạy toàn bộ rồi cắt tại T.

Usage:
  python -B scripts/research-r411-causal-v2-detectors.py [--out DIR] [--until 'YYYY.MM.DD HH:MM:SS'] [--mirror]
Ghi đúng 5 file của SPEC 43.9: pivots.csv, zones.csv, zone_events.csv, zone_snapshots.csv, setups.csv.
"""
from __future__ import annotations

import argparse
import calendar
import os
import sys
import time as _time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
COMMON = Path(os.environ.get("APPDATA", str(Path.home() / "AppData/Roaming"))) / "MetaQuotes/Terminal/Common/Files"
DEFAULT_OUT = ROOT / "local/r411-causal-v2-m1/py_full"
M1_FILES = ("bars_XAUUSDm_M1_20230102.csv", "bars_XAUUSDm_M1_20260105.csv")

PERIOD = {"M1": 60, "M15": 900, "M30": 1800, "H1": 3600, "H4": 14400, "D1": 86400, "W1": 604800}
ZONE_TFS = ("M30", "H1", "H4", "D1", "W1")      # W1 chỉ bối cảnh
SNAP_TFS = ("M30", "H1", "H4", "D1")
S411_TFS = ("M15", "M30", "H1", "H4", "D1")
LOAD_TFS = ("M15", "M30", "H1", "H4", "D1", "W1")

# Tham số SPEC 43.10
PIVOT_N = 3
SWING_N, SWING_DEPART = 12, 1.5
CL_DEP, CL_TOL, CL_GAP, CL_PAD = 0.6, 0.18, 180, 0.05
CL_NEED = {"M30": 3, "H1": 3, "H4": 2, "D1": 2, "W1": 2}
DOJI_BODY, DOJI_MOM = 0.25, 0.60
EXPIRY = 900
VIEW_MAX, BRANCH_MAX = 8, 8
EPS = 1e-9

SUP, RES = +1, -1
ROLE_NAME = {SUP: "SUP", RES: "RES"}
EV_TOUCH, EV_INVALID, EV_FLIP = 0, 1, 2
EV_NAME = ("TOUCH_FIRST", "INVALID", "FLIP")
EV_STATE = ("USED", "INVALID", "FLIPPED_FRESH")

# Trạng thái setup 411
SHAPE, BREAK1, FRESH, USED, AMB = "SHAPE", "BREAK1", "FRESH", "USED", "AMBIGUOUS"
USED_BK, EXPIRED = "USED_BEFORE_KNOWN", "EXPIRED"
SETUP_STATES = (SHAPE, BREAK1, FRESH, USED, USED_BK, EXPIRED, AMB)

HEADERS = {
    "pivots.csv": "tf;side;bar_time;price;known_at;order",
    "zones.csv": "zone_id;tf;family;role0;bottom;top;level;ul;ll;origin_time;known_at;atr;strength;version;members;aux;true_gap",
    "zone_events.csv": "zone_id;time;event;epoch;role;state",
    "zone_snapshots.csv": "checkpoint;zone_id;epoch;role;state;touch_count",
    "setups.csv": "setup_id;tf;side;A;p1;B;p2;ready_at;state;break1_bar;break2_bar;touch_bar;break1_m1;break2_m1;touch_m1;"
                  "ambiguous_reason;order_flag;pre_break2_touch_bar;p2_exceeded_bar;fresh_at;ambiguous_at",
}


# ---------------------------------------------------------------- thời gian / định dạng
_TCACHE: dict[int, str] = {}


def fmt_time(t: int) -> str:
    s = _TCACHE.get(t)
    if s is None:
        s = _time.strftime("%Y.%m.%d %H:%M:%S", _time.gmtime(int(t)))
        _TCACHE[t] = s
    return s


def parse_time(s: str) -> int:
    return calendar.timegm(_time.strptime(s.strip(), "%Y.%m.%d %H:%M:%S"))


def fp(x) -> str:
    return "" if x is None else f"{x:.3f}"


def f6(x) -> str:
    return f"{x:.6f}"


def checkpoints(until: int | None = None) -> list[int]:
    out = []
    for y in (2023, 2024, 2025, 2026):
        for m in (1, 4, 7, 10):
            if (y, m) < (2023, 4) or (y, m) > (2026, 7):
                continue
            out.append(calendar.timegm((y, m, 1, 0, 0, 0)))
    out.append(calendar.timegm((2026, 9, 25, 0, 0, 0)))
    return [c for c in out if until is None or c <= until]


# ---------------------------------------------------------------- dữ liệu (43.1)
@dataclass
class Series:
    tf: str
    period: int
    t: np.ndarray           # giờ mở nến (giây, giờ máy chủ)
    o: np.ndarray
    h: np.ndarray
    l: np.ndarray
    c: np.ndarray

    def __post_init__(self):
        self.ct = self.t + self.period   # giờ đóng = known_at
        self.n = len(self.t)


def _read_csv(path: Path) -> tuple[list[str], list[list[str]]]:
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        head = f.readline().strip().split(";")
        rows = [ln.split(";") for ln in f.read().splitlines() if ln.strip()]
    return head, rows


def _to_epoch(strs) -> np.ndarray:
    iso = [s[0:4] + "-" + s[5:7] + "-" + s[8:10] + "T" + s[11:19] for s in strs]
    return np.array(iso, dtype="datetime64[s]").astype(np.int64)


def _series_from_rows(tf: str, period: int, head: list[str], rows: list[list[str]]) -> Series:
    ix = {k: i for i, k in enumerate(head)}
    cols = list(zip(*rows)) if rows else [[] for _ in head]
    t = _to_epoch(cols[ix["time"]]) if rows else np.zeros(0, np.int64)
    get = lambda k: np.array(cols[ix[k]], dtype=np.float64) if rows else np.zeros(0)
    return Series(tf, period, t, get("open"), get("high"), get("low"), get("close"))


def cut_series(s: Series, until: int | None) -> Series:
    if until is None:
        return s
    k = int(np.searchsorted(s.ct, until, side="right"))   # chỉ nến có close_time <= until
    return Series(s.tf, s.period, s.t[:k], s.o[:k], s.h[:k], s.l[:k], s.c[:k])


def mirror_series(s: Series) -> Series:
    # Soi gương: o'=-o, h'=-l, l'=-h, c'=-c (phép đổi dấu là chính xác trên double).
    return Series(s.tf, s.period, s.t, -s.o, -s.l, -s.h, -s.c)


def load_data(common: Path = COMMON, until: int | None = None, mirror: bool = False):
    data = {}
    for tf in LOAD_TFS:
        head, rows = _read_csv(common / "R411" / f"candles_XAUUSDm_{tf}.csv")
        rows = rows[:-1]                                  # dòng cuối là nến đang chạy
        data[tf] = _series_from_rows(tf, PERIOD[tf], head, rows)
    m1_rows, head = [], None
    for name in M1_FILES:
        head, rows = _read_csv(common / "BotVang" / name)
        m1_rows.extend(rows)
    m1 = _series_from_rows("M1", 60, head, m1_rows)
    order = np.argsort(m1.t, kind="stable")
    t_sorted = m1.t[order]
    keep = np.ones(len(order), bool)
    keep[1:] = t_sorted[1:] != t_sorted[:-1]                # bỏ trùng giờ, giữ dòng đầu tiên
    sel = order[keep]
    m1 = Series("M1", 60, m1.t[sel], m1.o[sel], m1.h[sel], m1.l[sel], m1.c[sel])
    return prepare(data, m1, until, mirror)


def prepare(data: dict, m1: Series, until: int | None = None, mirror: bool = False):
    data = {tf: cut_series(s, until) for tf, s in data.items()}
    m1 = cut_series(m1, until)
    if mirror:
        data = {tf: mirror_series(s) for tf, s in data.items()}
        m1 = mirror_series(m1)
    return data, m1


# ---------------------------------------------------------------- ATR (43.2) và pivot (43.3)
def compute_atr(h, l, c) -> list[float]:
    n = len(h)
    out = [0.0] * n
    s = 0.0
    prev = 0.0
    for i in range(n):
        hi, lo = h[i], l[i]
        if i == 0:
            tr = hi - lo
        else:
            pc = c[i - 1]
            tr = max(hi - lo, abs(hi - pc), abs(lo - pc))
        if i < 14:
            s += tr                      # cộng tuần tự trái sang phải
            prev = s / (i + 1)
        elif i == 14:
            prev = s / 14                # ATR[14] = mean(TR[0..13]) (bỏ qua TR[14])
        else:
            prev = (prev * 13 + tr) / 14
        out[i] = prev
    return out


def pivot_high(h, p: int, n: int) -> bool:
    if p < n or p + n >= len(h):
        return False
    hp = h[p]
    for k in range(1, n + 1):
        if not (hp >= h[p - k] and hp > h[p + k]):
            return False
    return True


def pivot_low(l, p: int, n: int) -> bool:
    if p < n or p + n >= len(l):
        return False
    lp = l[p]
    for k in range(1, n + 1):
        if not (lp <= l[p - k] and lp < l[p + k]):
            return False
    return True


# ---------------------------------------------------------------- phân giải trong nến bằng M1 (43.4)
def m1_range(s: Series, i: int, m1: Series) -> tuple[int, int]:
    t0 = int(s.t[i])
    a = int(np.searchsorted(m1.t, t0, side="left"))
    b = int(np.searchsorted(m1.t, t0 + s.period, side="left"))
    return a, b


def resolve_bar(s: Series, i: int, m1: Series):
    """Trả (order, a, b, kH, kL); kH/kL là chỉ số M1 toàn cục, -1 nếu NO_DATA."""
    a, b = m1_range(s, i, m1)
    if a >= b:
        return "NO_DATA", a, b, -1, -1
    sh, sl = m1.h[a:b], m1.l[a:b]
    H, L = s.h[i], s.l[i]
    if sh.max() != H or sl.min() != L:
        return "NO_DATA", a, b, -1, -1
    kH = a + int(np.argmax(sh >= H))
    kL = a + int(np.argmax(sl <= L))
    order = "HIGH_FIRST" if kH < kL else ("LOW_FIRST" if kL < kH else "UNRESOLVED")
    return order, a, b, kH, kL


# ---------------------------------------------------------------- vùng (43.5, 43.6)
@dataclass
class Zone:
    tf: str
    family: str
    role0: int
    bottom: float
    top: float
    level: float
    origin: int
    known: int
    atr: float
    strength: float
    ul: float | None = None
    ll: float | None = None
    version: int = 1
    members: int | None = None
    aux: float | None = None
    true_gap: int | None = None
    zid: str = ""


class ClusterList:
    """Một danh sách điểm cụm (ĐỈNH hoặc ĐÁY) của một khung; cụm cũ quá 180 nến bị loại vĩnh viễn."""

    def __init__(self):
        self.active: list[list] = []     # mỗi cụm: [members(list of (p, price, dep)), price_sum]

    def add(self, p: int, price: float, dep: float, atr_p: float) -> list:
        best = None
        alive = []
        for cl in self.active:
            mem = cl[0]
            last = mem[-1][0]
            if p - last > CL_GAP:
                continue                      # p chỉ tăng nên cụm này không bao giờ hợp lệ lại
            alive.append(cl)
            center = cl[1] / len(mem)
            d = abs(price - center)
            if d <= CL_TOL * atr_p:
                if best is None or d < best[0] or (d == best[0] and last > best[1]):
                    best = (d, last, cl)
        self.active = alive
        if best is None:
            cl = [[(p, price, dep)], price]
            self.active.append(cl)
        else:
            cl = best[2]
            cl[0].append((p, price, dep))
            cl[1] += price                   # tổng cộng tuần tự theo thứ tự thành viên
        return cl[0]


def detect_zones(s: Series) -> list[Zone]:
    tf = s.tf
    o, h, l, c = s.o.tolist(), s.h.tolist(), s.l.tolist(), s.c.tolist()
    atr = compute_atr(h, l, c)
    need = CL_NEED[tf]
    highs, lows = ClusterList(), ClusterList()
    out: list[Zone] = []
    for j in range(s.n):
        # SWING: pivot(12), rời >= 1.5 ATR
        p = j - SWING_N
        if p >= SWING_N:
            a = max(atr[p], EPS)
            if pivot_high(h, p, SWING_N):
                dep = (h[p] - min(l[p + 1:j + 1])) / a
                if dep >= SWING_DEPART:
                    out.append(Zone(tf, "SWING_HIGH", RES, max(o[p], c[p]), h[p], h[p], p, j, atr[p], dep))
            if pivot_low(l, p, SWING_N):
                dep = (max(h[p + 1:j + 1]) - l[p]) / a
                if dep >= SWING_DEPART:
                    out.append(Zone(tf, "SWING_LOW", SUP, l[p], min(o[p], c[p]), l[p], p, j, atr[p], dep))
        # CLUSTER có phiên bản: pivot(3), dep >= 0.6 ATR
        p = j - PIVOT_N
        if p >= PIVOT_N:
            a = max(atr[p], EPS)
            if pivot_high(h, p, PIVOT_N):
                dep = (h[p] - min(l[p + 1:j + 1])) / a
                if dep >= CL_DEP:
                    mem = highs.add(p, h[p], dep, atr[p])
                    if len(mem) >= need:
                        out.append(_cluster_zone(tf, "CLUSTER_HIGH", RES, mem, need, atr[p], j))
            if pivot_low(l, p, PIVOT_N):
                dep = (max(h[p + 1:j + 1]) - l[p]) / a
                if dep >= CL_DEP:
                    mem = lows.add(p, l[p], dep, atr[p])
                    if len(mem) >= need:
                        out.append(_cluster_zone(tf, "CLUSTER_LOW", SUP, mem, need, atr[p], j))
        # Cặp nến Classic / GAP
        if j >= 1:
            i = j - 1
            ao, ah, al, ac = o[i], h[i], l[i], c[i]
            zo, zh, zl, zc = o[j], h[j], l[j], c[j]
            aa = atr[i]
            st = max(abs(ac - ao), abs(zc - zo)) / max(aa, EPS)
            a_bull, a_bear, z_bull, z_bear = ac > ao, ac < ao, zc > zo, zc < zo
            if a_bear and z_bull:
                out.append(Zone(tf, "CLASSIC_V", SUP, ac, ac, ac, i, j, aa, st, aux=zo))
            elif a_bull and z_bear:
                out.append(Zone(tf, "CLASSIC_A", RES, ac, ac, ac, i, j, aa, st, aux=zo))
            elif a_bull and z_bull:
                ul, ll = ah, zl
                out.append(Zone(tf, "GAP_BULL", SUP, min(ul, ll), max(ul, ll), ac, i, j, aa, st,
                                ul=ul, ll=ll, true_gap=1 if ll > ul else 0))
            elif a_bear and z_bear:
                ul, ll = zh, al
                out.append(Zone(tf, "GAP_BEAR", RES, min(ul, ll), max(ul, ll), ac, i, j, aa, st,
                                ul=ul, ll=ll, true_gap=1 if ul < ll else 0))
        # Doji giữa hai nến động lực
        if j >= 2:
            pi, di = j - 2, j - 1
            po, pc = o[pi], c[pi]
            do_, dh, dl, dc = o[di], h[di], l[di], c[di]
            qo, qc = o[j], c[j]
            is_doji = abs(dc - do_) <= DOJI_BODY * max(dh - dl, EPS)
            if is_doji and abs(pc - po) >= DOJI_MOM * atr[pi] and abs(qc - qo) >= DOJI_MOM * atr[j]:
                st = abs(qc - qo) / max(atr[j], EPS)
                if pc > po and qc > qo and qc > dh:
                    out.append(Zone(tf, "DOJI_BULL", SUP, dl, dh, qo, di, j, atr[di], st, aux=qc))
                if pc < po and qc < qo and qc < dl:
                    out.append(Zone(tf, "DOJI_BEAR", RES, dl, dh, qo, di, j, atr[di], st, aux=qc))
    for z in out:
        z.zid = f"{tf}|{z.family}|{fmt_time(int(s.t[z.origin]))}|v{z.version}"
    return out


def _cluster_zone(tf, family, role, mem, need, atr_pn, j) -> Zone:
    n = len(mem)
    ps = 0.0
    ds = 0.0
    for m in mem:
        ps += m[1]
        ds += m[2]
    prices = [m[1] for m in mem]
    if role == RES:
        bottom, top = min(prices) - CL_PAD * atr_pn, max(prices)
    else:
        bottom, top = min(prices), max(prices) + CL_PAD * atr_pn
    return Zone(tf, family, role, bottom, top, ps / n, mem[0][0], j, atr_pn, n + ds / n,
                version=n - need + 1, members=n)


# ---------------------------------------------------------------- vòng đời vùng theo kỳ vai (43.7)
_EMPTY = np.zeros(0, np.int64)


@dataclass
class Life:
    s: int                 # chỉ số nến đầu tiên được xét (known + 1)
    flips: np.ndarray      # chỉ số nến gây INVALID+FLIP, tăng dần
    touch: np.ndarray      # mọi chỉ số nến chạm (h>=bottom và l<=top), tăng dần


def zone_life(z: Zone, s: Series) -> Life:
    st = z.known + 1
    if st >= s.n:
        return Life(st, _EMPTY, _EMPTY)
    cc = s.c[st:]
    if z.family.startswith("GAP_"):
        inv_s, inv_r = cc < z.ll, cc > z.ul          # GAP: SUP hết khi c<LL, RES hết khi c>UL (kể cả true_gap)
    elif z.family.startswith("DOJI_"):
        inv_s, inv_r = cc < z.bottom, cc > z.top     # DOJI: đóng ra ngoài biên cây doji
    else:
        inv_s, inv_r = cc < z.level, cc > z.level    # SWING/CLUSTER/CLASSIC: đóng qua level
    both = inv_s & inv_r
    if not both.any():
        # Hai điều kiện rời nhau: vai hiện tại = dấu khác 0 gần nhất (SUP=+1, RES=-1).
        sg = inv_r.view(np.int8) - inv_s.view(np.int8)
        nz = np.flatnonzero(sg)
        if nz.size:
            v = sg[nz]
            prev = np.empty_like(v)
            prev[0] = z.role0
            prev[1:] = v[:-1]
            flips = (nz[v != prev] + st).astype(np.int64)
        else:
            flips = _EMPTY
    else:
        # GAP true_gap (UL < LL): đóng giữa UL và LL làm hết hiệu lực cả hai vai -> đổi vai mỗi nến.
        role, out = z.role0, []
        for i, (a, b) in enumerate(zip(inv_s.tolist(), inv_r.tolist())):
            if (a if role == SUP else b):
                out.append(i + st)
                role = -role
        flips = np.array(out, dtype=np.int64)
    touch = (np.flatnonzero((s.h[st:] >= z.bottom) & (s.l[st:] <= z.top)) + st).astype(np.int64)
    return Life(st, flips, touch)


def zone_state_at(z: Zone, life: Life, idx: int):
    """Trạng thái sau khi xử lý mọi nến <= idx: (epoch, role, state, touch_count)."""
    e = int(np.searchsorted(life.flips, idx, side="right"))
    start = life.s if e == 0 else int(life.flips[e - 1]) + 1
    cnt = int(np.searchsorted(life.touch, idx, side="right") - np.searchsorted(life.touch, start, side="left"))
    cnt = max(cnt, 0)
    role = z.role0 if e % 2 == 0 else -z.role0
    state = "USED" if cnt > 0 else ("FRESH" if e == 0 else "FLIPPED_FRESH")
    return e, role, state, cnt


def zone_events(z: Zone, life: Life, s: Series):
    """Trả (idx, code, epoch, role) — numpy arrays."""
    f, tch = life.flips, life.touch
    nf = len(f)
    starts = np.empty(nf + 1, np.int64)
    starts[0] = life.s
    starts[1:] = f + 1
    ends = np.empty(nf + 1, np.int64)
    ends[:nf] = f
    ends[nf] = s.n - 1
    ep = np.arange(nf + 1, dtype=np.int64)
    role = np.where(ep % 2 == 0, z.role0, -z.role0).astype(np.int64)
    if len(tch):
        pos = np.searchsorted(tch, starts, side="left")
        ok = pos < len(tch)
        first = np.full(nf + 1, -1, np.int64)
        first[ok] = tch[pos[ok]]
        ok &= first <= ends
    else:
        ok = np.zeros(nf + 1, bool)
        first = np.full(nf + 1, -1, np.int64)
    idx = np.concatenate([first[ok], f, f])
    code = np.concatenate([np.full(int(ok.sum()), EV_TOUCH), np.full(nf, EV_INVALID), np.full(nf, EV_FLIP)])
    epoch = np.concatenate([ep[ok], ep[:nf], ep[1:]])
    rl = np.concatenate([role[ok], role[:nf], role[1:]])
    return idx, code, epoch, rl


# ---------------------------------------------------------------- 411 phá 2 mốc (43.8)
@dataclass
class Setup:
    tf: str
    direction: int          # +1 BUY, -1 SELL
    A: tuple                # (idx, side, price); side +1 đỉnh, -1 đáy
    p1: tuple
    B: tuple
    p2: tuple
    ready: int
    flag: int
    state: str = SHAPE
    break1: tuple = (-1, -1)    # (chỉ số nến khung, chỉ số M1 hoặc -1)
    break2: tuple = (-1, -1)
    touch: tuple = (-1, -1)
    reason: str = ""
    amb_bar: int = -1           # nến khung nơi phát hiện AMBIGUOUS (ambiguous_at = giờ đóng của nó)
    pre_touch: int = -1         # 43.12.5: nến khung đầu tiên chạm B khi đã phá B, chưa phá A
    p2x: int = -1               # 43.12.5: nến khung đầu tiên vượt p2 khi chưa phá A
    sid: str = ""


def _feed(view: list, pv: tuple, em: dict) -> None:
    if view and view[-1][1] == pv[1]:
        last = view[-1]
        more = pv[2] > last[2] if pv[1] > 0 else pv[2] < last[2]
        if not more:
            return
        view[-1] = pv
    else:
        view.append(pv)
        if len(view) > VIEW_MAX:
            del view[0]
    if len(view) < 4:
        return
    q = view[-4:]
    sides = (q[0][1], q[1][1], q[2][1], q[3][1])
    if sides == (-1, 1, -1, 1) and q[2][2] > q[0][2]:
        d = -1
    elif sides == (1, -1, 1, -1) and q[2][2] < q[0][2]:
        d = +1
    else:
        return
    em[(d, q[0][0], q[1][0], q[2][0], q[3][0])] = (d, q[0], q[1], q[2], q[3])


def _mirror_key(view: tuple):
    # Không đổi khi soi gương: phía tính tương đối với phần tử đầu của khung nhìn.
    s0 = view[0][1] if view else 1
    return (len(view), tuple((pv[0], pv[1] * s0) for pv in view))


def _prune_branches(uniq: list) -> list:
    """Quá BRANCH_MAX nhánh: sắp theo _mirror_key; nhánh cùng khóa (chỉ khác phía tuyệt đối) giữ/bỏ cùng nhau."""
    uniq = sorted(uniq, key=lambda v: (_mirror_key(v), tuple(pv[1] for pv in v)))
    keep, i = [], 0
    while i < len(uniq):
        k = i
        while k < len(uniq) and _mirror_key(uniq[k]) == _mirror_key(uniq[i]):
            k += 1
        if len(keep) + (k - i) > BRANCH_MAX:
            break
        keep.extend(uniq[i:k])
        i = k
    return keep


def run_411(s: Series, m1: Series):
    h, l = s.h.tolist(), s.l.tolist()
    pivots = []          # (bar_idx, 'H'/'L', price, known_idx, order)
    setups: dict = {}
    branches = [()]
    overflow = False
    neg = (-s.h, -s.l)   # dùng cho BUY: low' = -high, high' = -low
    for j in range(s.n):
        p = j - PIVOT_N
        if p < PIVOT_N:
            continue
        ph, pl = pivot_high(h, p, PIVOT_N), pivot_low(l, p, PIVOT_N)
        if not (ph or pl):
            continue
        PH, PL = (p, 1, h[p]), (p, -1, l[p])
        if ph and pl:
            order = resolve_bar(s, p, m1)[0]
            pivots.append((p, "H", h[p], j, order))
            pivots.append((p, "L", l[p], j, order))
            if order == "HIGH_FIRST":
                seqs = [(PH, PL)]
            elif order == "LOW_FIRST":
                seqs = [(PL, PH)]
            else:
                seqs = [(PH, PL), (PL, PH)]          # UNRESOLVED/NO_DATA: tách nhánh
        else:
            pv = PH if ph else PL
            pivots.append((p, "H" if ph else "L", pv[2], j, "SINGLE"))
            seqs = [(pv,)]
        kids, ems = [], []
        for br in branches:
            for seq in seqs:
                view = list(br)
                em: dict = {}
                for pv in seq:
                    _feed(view, pv, em)
                kids.append(tuple(view))
                ems.append(em)
        found: dict = {}
        for em in ems:
            for k, v in em.items():
                found.setdefault(k, v)
        for key in sorted(found):
            if key in setups:
                continue                              # mỗi khóa chỉ phát một lần
            flag = 0 if (not overflow and all(key in em for em in ems)) else 1
            d, q0, q1, q2, q3 = found[key]
            st = Setup(s.tf, d, q0, q1, q2, q3, j, flag)
            st.sid = "|".join([s.tf, "BUY" if d > 0 else "SELL"] + [fmt_time(int(s.t[x[0]])) for x in (q0, q1, q2, q3)])
            scan_setup(st, s, m1, neg)
            setups[key] = st
        uniq = list(dict.fromkeys(kids))              # nhánh giống hệt nhau thì gộp
        if len(uniq) > BRANCH_MAX:
            uniq = _prune_branches(uniq)
            overflow = True
        if len(uniq) == 1:
            overflow = False
        branches = uniq
    return pivots, list(setups.values())


def _m1_bars(m1: Series, a: int, b: int, sell: bool):
    if sell:
        return zip(range(a, b), m1.o[a:b].tolist(), m1.h[a:b].tolist(), m1.l[a:b].tolist(), m1.c[a:b].tolist())
    return zip(range(a, b), (-m1.o[a:b]).tolist(), (-m1.l[a:b]).tolist(), (-m1.h[a:b]).tolist(), (-m1.c[a:b]).tolist())


def _m1_machine(su: Setup, st: str, j: int, m1: Series, a: int, b: int, sell: bool, A: float, B: float, P: float) -> str:
    """Máy trạng thái trên từng nến M1 (viết cho SELL; BUY dùng giá đổi dấu). P = giá p2."""
    for k, mo, mh, ml, mc in _m1_bars(m1, a, b, sell):
        if st in (SHAPE, BREAK1) and ml >= A:
            # Cột nghiên cứu: chỉ nến M1 không phá A (chắc chắn xảy ra trước lúc phá A)
            if su.p2x < 0 and mh > P:
                su.p2x = j
            if st == BREAK1 and su.pre_touch < 0 and mh >= B:
                su.pre_touch = j
        if st == SHAPE:
            if ml < B:
                if ml >= A:
                    su.break1 = (j, k)
                    st = BREAK1
                else:
                    if mo < A:                        # khoảng trống qua cả hai mốc
                        su.reason, su.amb_bar = "GAP_BOTH", j
                        return AMB
                    su.break1 = su.break2 = (j, k)    # giá mở >= A: B phá trước, A phá sau
                    st = FRESH
                    if mh >= B:                       # 43.12.1: xét tiếp bước chạm
                        if mc >= B:
                            su.touch = (j, k)
                            return USED
                        su.reason, su.amb_bar = "TOUCH_SAME_M1", j
                        return AMB
        elif st == BREAK1:
            if ml < A:
                su.break2 = (j, k)
                if mh >= B:
                    if mc >= B:
                        su.touch = (j, k)
                        return USED
                    su.reason, su.amb_bar = "TOUCH_SAME_M1", j
                    return AMB
                st = FRESH
            # chạm B khi đang BREAK1 không đổi trạng thái (ghi pre_break2_touch_bar ở trên)
        elif st == FRESH:
            if mh >= B:
                su.touch = (j, k)
                return USED
    return st


def _first(mask: np.ndarray) -> int:
    if not mask.size:
        return -1
    i = int(np.argmax(mask))
    return i if mask[i] else -1


def scan_setup(su: Setup, s: Series, m1: Series, neg=None) -> None:
    sell = su.direction < 0
    if neg is None:
        neg = (-s.h, -s.l)
    Lx = s.l if sell else neg[0]
    Hx = s.h if sell else neg[1]
    A = su.A[2] if sell else -su.A[2]
    B = su.B[2] if sell else -su.B[2]
    P = su.p2[2] if sell else -su.p2[2]
    r = su.ready
    end = min(r + EXPIRY, s.n - 1)
    p2 = su.p2[0]
    st = SHAPE
    # Điểm bắt đầu quét: ngay sau cực trị p2
    if Lx[p2] < B:
        order, a, b, kH, kL = resolve_bar(s, p2, m1)
        k = kH if sell else kL
        m_low = (m1.l[k] if sell else -m1.h[k]) if k >= 0 else 0.0
        if order == "NO_DATA" or m_low < B:
            su.state, su.reason, su.amb_bar = AMB, "P2_BAR", p2
            return
        st = _m1_machine(su, st, p2, m1, k + 1, b, sell, A, B, P)
    j = p2 + 1
    while st in (SHAPE, BREAK1, FRESH) and j <= end:
        if st == SHAPE:
            i = _first(Lx[j:end + 1] < B)
            k = j + i if i >= 0 else end + 1
            _note(su, Hx, j, k, P, None)                  # nến [j, k) chưa phá B
            if i < 0:
                break
            if Lx[k] >= A:
                if su.p2x < 0 and Hx[k] > P:              # nến phá B nhưng không phá A
                    su.p2x = k
                su.break1 = (k, -1)
                st = BREAK1
            else:
                st = _drill(su, st, k, s, m1, sell, A, B, P)
            j = k + 1
        elif st == BREAK1:
            i = _first(Lx[j:end + 1] < A)
            k = j + i if i >= 0 else end + 1
            _note(su, Hx, j, k, P, B)                     # nến [j, k) đã phá B, chưa phá A
            if i < 0:
                break
            if Hx[k] < B:
                su.break2 = (k, -1)
                st = FRESH
            else:
                st = _drill(su, st, k, s, m1, sell, A, B, P)
            j = k + 1
        else:
            i = _first(Hx[j:end + 1] >= B)
            if i < 0:
                break
            su.touch = (j + i, -1)
            st = USED
    if st == USED and su.touch[0] <= r:
        st = USED_BK                                   # chạm trước/trong nến ready
    elif st in (SHAPE, BREAK1, FRESH) and r + EXPIRY <= s.n - 1:
        st = EXPIRED
    su.state = st


def _note(su: Setup, Hx: np.ndarray, j: int, k: int, P: float, B: float | None) -> None:
    """Cột nghiên cứu 43.12.5 trên các nến khung [j, k) không chứa lần phá A."""
    if k <= j:
        return
    if su.p2x < 0:
        i = _first(Hx[j:k] > P)
        if i >= 0:
            su.p2x = j + i
    if B is not None and su.pre_touch < 0:
        i = _first(Hx[j:k] >= B)
        if i >= 0:
            su.pre_touch = j + i


def _drill(su: Setup, st: str, k: int, s: Series, m1: Series, sell: bool, A: float, B: float, P: float) -> str:
    order, a, b, _, _ = resolve_bar(s, k, m1)
    if order == "NO_DATA":
        su.reason, su.amb_bar = "NO_M1", k
        return AMB
    return _m1_machine(su, st, k, m1, a, b, sell, A, B, P)


# ---------------------------------------------------------------- chạy toàn bộ
@dataclass
class Result:
    data: dict
    m1: Series
    until: int | None
    zones: list = field(default_factory=list)       # sắp theo (tf, known_at, zone_id)
    lives: list = field(default_factory=list)
    pivots: dict = field(default_factory=dict)
    setups: dict = field(default_factory=dict)
    ev: dict = field(default_factory=dict)          # numpy arrays: time, zi, code, epoch, role
    snaps: list = field(default_factory=list)       # (cp, zi, epoch, role, state, count)
    cps: list = field(default_factory=list)
    timing: dict = field(default_factory=dict)


TF_RANK = {tf: i for i, tf in enumerate(LOAD_TFS)}


def run_all(data: dict, m1: Series, until: int | None = None, verbose: bool = False) -> Result:
    res = Result(data, m1, until)
    t0 = _time.time()
    zones = []
    for tf in ZONE_TFS:
        zones.extend(detect_zones(data[tf]))
    zones.sort(key=lambda z: (TF_RANK[z.tf], int(data[z.tf].ct[z.known]), z.zid))
    res.zones = zones
    res.timing["detect"] = _time.time() - t0
    t0 = _time.time()
    res.lives = [zone_life(z, data[z.tf]) for z in zones]
    res.timing["life"] = _time.time() - t0
    t0 = _time.time()
    _build_events(res)
    _build_snaps(res)
    res.timing["events"] = _time.time() - t0
    t0 = _time.time()
    for tf in S411_TFS:
        res.pivots[tf], res.setups[tf] = run_411(data[tf], m1)
    res.timing["411"] = _time.time() - t0
    if verbose:
        print("timing " + " ".join(f"{k}={v:.1f}s" for k, v in res.timing.items()), flush=True)
    return res


def _build_events(res: Result) -> None:
    parts = {"time": [], "zi": [], "code": [], "epoch": [], "role": []}
    for zi, (z, lf) in enumerate(zip(res.zones, res.lives)):
        idx, code, epoch, role = zone_events(z, lf, res.data[z.tf])
        if not len(idx):
            continue
        parts["time"].append(res.data[z.tf].ct[idx])
        parts["zi"].append(np.full(len(idx), zi, np.int64))
        parts["code"].append(code.astype(np.int64))
        parts["epoch"].append(epoch)
        parts["role"].append(role)
    ev = {k: (np.concatenate(v) if v else np.zeros(0, np.int64)) for k, v in parts.items()}
    rank = np.empty(len(res.zones), np.int64)
    rank[sorted(range(len(res.zones)), key=lambda i: res.zones[i].zid)] = np.arange(len(res.zones))
    if len(ev["time"]):
        order = np.lexsort((ev["code"], rank[ev["zi"]], ev["time"]))
        ev = {k: v[order] for k, v in ev.items()}
    res.ev = ev
    res.zone_rank = rank


def _build_snaps(res: Result) -> None:
    res.cps = checkpoints(res.until)
    cp_idx = {}
    for tf in SNAP_TFS:
        ct = res.data[tf].ct
        cp_idx[tf] = [int(np.searchsorted(ct, cp, side="right")) - 1 for cp in res.cps]
    rows = []
    for zi, (z, lf) in enumerate(zip(res.zones, res.lives)):
        if z.tf not in cp_idx:
            continue
        known_at = int(res.data[z.tf].ct[z.known])
        for ci, cp in enumerate(res.cps):
            if known_at > cp:
                continue
            e, role, state, cnt = zone_state_at(z, lf, cp_idx[z.tf][ci])
            rows.append((cp, zi, e, role, state, cnt))
    rows.sort(key=lambda r: (r[0], res.zones[r[1]].zid))
    res.snaps = rows


# ---------------------------------------------------------------- dòng CSV
def pivot_lines(res: Result) -> list[str]:
    out = []
    for tf in S411_TFS:
        s = res.data[tf]
        rows = sorted(res.pivots[tf], key=lambda r: (r[0], 0 if r[1] == "H" else 1))
        for p, side, price, j, order in rows:
            out.append(f"{tf};{side};{fmt_time(int(s.t[p]))};{fp(price)};{fmt_time(int(s.ct[j]))};{order}")
    return out


def zone_line(res: Result, z: Zone) -> str:
    s = res.data[z.tf]
    return ";".join([
        z.zid, z.tf, z.family, ROLE_NAME[z.role0], fp(z.bottom), fp(z.top), fp(z.level), fp(z.ul), fp(z.ll),
        fmt_time(int(s.t[z.origin])), fmt_time(int(s.ct[z.known])), f6(z.atr), f6(z.strength), str(z.version),
        "" if z.members is None else str(z.members), fp(z.aux), "" if z.true_gap is None else str(z.true_gap)])


def zone_lines(res: Result) -> list[str]:
    return [zone_line(res, z) for z in res.zones]


def event_lines(res: Result):
    ev = res.ev
    zid = [z.zid for z in res.zones]
    for t, zi, code, e, r in zip(ev["time"].tolist(), ev["zi"].tolist(), ev["code"].tolist(),
                                 ev["epoch"].tolist(), ev["role"].tolist()):
        yield f"{zid[zi]};{fmt_time(t)};{EV_NAME[code]};{e};{ROLE_NAME[r]};{EV_STATE[code]}"


def snapshot_lines(res: Result) -> list[str]:
    return [f"{fmt_time(cp)};{res.zones[zi].zid};{e};{ROLE_NAME[r]};{st};{cnt}" for cp, zi, e, r, st, cnt in res.snaps]


def setup_line(s: Series, m1: Series, su: Setup) -> str:
    def bar(ev):
        return fmt_time(int(s.t[ev[0]])) if ev[0] >= 0 else ""

    def mm(ev):
        return fmt_time(int(m1.t[ev[1]])) if ev[0] >= 0 and ev[1] >= 0 else ""

    fresh_at = ""
    if su.break2[0] >= 0:
        b2_close = int(m1.t[su.break2[1]]) + 60 if su.break2[1] >= 0 else int(s.ct[su.break2[0]])
        fresh_at = fmt_time(max(int(s.ct[su.ready]), b2_close))
    return ";".join([
        su.sid, su.tf, "BUY" if su.direction > 0 else "SELL", fp(su.A[2]), fp(su.p1[2]), fp(su.B[2]), fp(su.p2[2]),
        fmt_time(int(s.ct[su.ready])), su.state, bar(su.break1), bar(su.break2), bar(su.touch),
        mm(su.break1), mm(su.break2), mm(su.touch), su.reason, str(su.flag),
        fmt_time(int(s.t[su.pre_touch])) if su.pre_touch >= 0 else "",
        fmt_time(int(s.t[su.p2x])) if su.p2x >= 0 else "",
        fresh_at,
        fmt_time(int(s.ct[su.amb_bar])) if su.state == AMB else ""])


def setup_lines(res: Result) -> list[str]:
    out = []
    for tf in S411_TFS:
        s = res.data[tf]
        for su in sorted(res.setups[tf], key=lambda x: (x.ready, x.sid)):
            out.append(setup_line(s, res.m1, su))
    return out


def write_outputs(res: Result, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    blocks = {
        "pivots.csv": pivot_lines(res),
        "zones.csv": zone_lines(res),
        "zone_snapshots.csv": snapshot_lines(res),
        "setups.csv": setup_lines(res),
    }
    for name, lines in blocks.items():
        with open(out / name, "w", encoding="utf-8", newline="\n") as f:
            f.write(HEADERS[name] + "\n")
            if lines:
                f.write("\n".join(lines) + "\n")
    with open(out / "zone_events.csv", "w", encoding="utf-8", newline="\n") as f:
        f.write(HEADERS["zone_events.csv"] + "\n")
        buf = []
        for ln in event_lines(res):
            buf.append(ln)
            if len(buf) >= 200000:
                f.write("\n".join(buf) + "\n")
                buf = []
        if buf:
            f.write("\n".join(buf) + "\n")


# ---------------------------------------------------------------- tóm tắt
def summary(res: Result) -> str:
    lines = []
    lines.append("pivots per TF (H/L) and dual bars by order:")
    for tf in S411_TFS:
        pv = res.pivots[tf]
        side = Counter(r[1] for r in pv)
        dual = Counter(r[4] for r in pv if r[4] != "SINGLE" and r[1] == "H")
        lines.append(f"  {tf}: pivots={len(pv)} H={side['H']} L={side['L']} dual={dict(sorted(dual.items()))}")
    lines.append("zones per TF/family:")
    for tf in ZONE_TFS:
        fam = Counter(z.family for z in res.zones if z.tf == tf)
        lines.append(f"  {tf}: total={sum(fam.values())} " + " ".join(f"{k}={v}" for k, v in sorted(fam.items())))
    codes = Counter(res.ev["code"].tolist()) if len(res.ev["code"]) else Counter()
    lines.append("zone events: total=%d " % len(res.ev["code"]) + " ".join(f"{EV_NAME[k]}={codes.get(k, 0)}" for k in range(3)))
    zt = np.array([TF_RANK[z.tf] for z in res.zones], np.int64)
    if len(res.ev["zi"]):
        per = Counter(zt[res.ev["zi"]].tolist())
        lines.append("  events per zone TF: " + " ".join(f"{LOAD_TFS[k]}={v}" for k, v in sorted(per.items())))
    lines.append(f"zone snapshots: rows={len(res.snaps)} checkpoints={len(res.cps)}")
    lines.append("setups per TF/state:")
    for tf in S411_TFS:
        ss = res.setups[tf]
        stc = Counter(x.state for x in ss)
        rc = Counter(x.reason for x in ss if x.reason)
        side = Counter("BUY" if x.direction > 0 else "SELL" for x in ss)
        fl = sum(x.flag for x in ss)
        lines.append(f"  {tf}: total={len(ss)} BUY={side['BUY']} SELL={side['SELL']} "
                     + " ".join(f"{k}={stc.get(k, 0)}" for k in SETUP_STATES)
                     + f" | ambiguous_reason={dict(sorted(rc.items()))} order_flag=1:{fl}"
                     + f" | pre_break2_touch={sum(x.pre_touch >= 0 for x in ss)} p2_exceeded={sum(x.p2x >= 0 for x in ss)}")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="R411 causal-v2 M1 detectors (SPEC 43)")
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--until", default=None, help="'YYYY.MM.DD HH:MM:SS' — chỉ dùng nến có close_time <= until")
    ap.add_argument("--mirror", action="store_true", help="đổi dấu mọi giá (kể cả M1) trước khi chạy")
    ap.add_argument("--common", default=str(COMMON), help="thư mục Common\\Files của MT5")
    args = ap.parse_args(argv)
    out = Path(args.out)
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        print(f"ERROR out dir exists and is not empty: {out}", file=sys.stderr)
        return 2
    until = parse_time(args.until) if args.until else None
    t0 = _time.time()
    data, m1 = load_data(Path(args.common), until, args.mirror)
    t1 = _time.time()
    print(f"loaded in {t1 - t0:.1f}s: " + " ".join(f"{tf}={s.n}" for tf, s in data.items()) + f" M1={m1.n}"
          + (f" until={fmt_time(until)}" if until else "") + (" MIRROR" if args.mirror else ""), flush=True)
    res = run_all(data, m1, until, verbose=True)
    t2 = _time.time()
    write_outputs(res, out)
    t3 = _time.time()
    print(summary(res))
    print(f"run={t2 - t1:.1f}s write={t3 - t2:.1f}s total={t3 - t0:.1f}s out={out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
