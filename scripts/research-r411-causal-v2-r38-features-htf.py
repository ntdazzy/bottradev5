#!/usr/bin/env python3
"""R411 r38 / B2: causal feature table #2 for every M15 candidate of the causal-v2 route.

Groups: matched-zone detail + true Fresh, GAP touch-by-line, HTF storyline (H1/H4/D1), HTF 411 setups (H1/H4),
opposing zones in the path (+ M15 structure), hidden GAP. Offline research only, never sends orders.

Inputs (read only): MQL detector export m1_parity_v4 (zones, zone_events, setups, pivots), M1 Bid bars,
HTF candles (last row dropped), local/r411-causal-v2-route/run2/candidates.csv (M15 rows).
Outputs: local/r411-causal-v2-r38/feat_htf.csv and feat_htf_definitions.md.

Causality (known_at <= T). T = open time of the entry M1 minute.
  - bars of every TF (M1, M5 built from M1, M15..D1): usable iff open + period <= T;
  - zones: known_at <= T; cluster lineage: latest version known by T (superseded_at > T is unknown -> INF);
  - zone events: time <= T (time = CLOSE time of the zone-TF bar that caused it);
  - pivots: known_at <= T;  setups (H1/H4): ready_at <= T, each event time + its bar period (M1: +60 s) <= T.
  Columns read after T are labels and start with post_.

API (the verifier depends on it):
  d = load_data();  dT = truncate(d, T)       # NEW object, every array cut to rows known at T
  features_for(cand, dT) == features_for(cand, d)   # decision features, no post_ columns
  labels_for(cand, d)                          # post_ columns
Usage:
  python -B scripts/research-r411-causal-v2-r38-features-htf.py [--limit N] [--out DIR] [--trunc-sample N]
"""
from __future__ import annotations

import argparse
import csv
import ctypes
import importlib.util
import math
import random
import sys
import time as _time
from array import array
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("r411_causal_v2_route", ROOT / "scripts" / "research-r411-causal-v2-route.py")
route = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(route)                      # read-only reuse: load_m1, build_m5, load_htf, Zones, pt, ft

COMMON = route.COMMON
EXPORT = COMMON / "R411" / "m1_parity_v4"
CANDS = ROOT / "local" / "r411-causal-v2-route" / "run2" / "candidates.csv"
OUT = ROOT / "local" / "r411-causal-v2-r38"
P = {"M1": 60, "M5": 300, "M15": 900, "M30": 1800, "H1": 3600, "H4": 14400, "D1": 86400}
BAR_TFS = ("M15", "M30", "H1", "H4", "D1")
ZTFS = route.ALL_ZONE_TFS                             # M30, H1, H4, D1
STORY_TFS = ("H1", "H4", "D1")
SETUP_TFS = ("H1", "H4")
PIV_TFS = ("M15", "H1", "H4", "D1")
INF = np.iinfo(np.int64).max
NAN = float("nan")
MOM_K = 0.60            # momentum body >= 0.60 ATR (same threshold as the DOJI rule, SPEC 43.6)
MOM_LOOK = 20           # closed bars searched for the latest momentum candle
FLIP_LAST = 10          # last N FLIP events for the storyline
PATH_R = 2.0            # path window = 2 * atr_prev (benchmark target)
NEAR_H1_ATR = 1.0       # HTF->LTF refinement distance (H1 ATR)
M15_LOOK = 120          # M15 pivots searched (same 120-bar look as the route roadblock)
EXPIRE_BARS = 900       # SPEC 43.8 / 43.12-3
FAMG = {"SWING_HIGH": 0, "SWING_LOW": 0, "CLUSTER_HIGH": 0, "CLUSTER_LOW": 0, "CLASSIC_V": 1, "CLASSIC_A": 1,
        "GAP_BULL": 2, "GAP_BEAR": 2, "DOJI_BULL": 3, "DOJI_BEAR": 3}
FGN = ("struct", "classic", "gap", "doji")
ST_NAMES = ("SHAPE", "BREAK1", "FRESH", "USED", "EXPIRED", "AMBIGUOUS")
Z_ARRAYS = ("zid", "tf", "fam", "fg", "is_struct", "role0", "bottom", "top", "level", "ul", "ll", "atr", "strength",
            "known", "version", "pad", "lo", "hi", "origin", "true_gap")


class NS:
    """Plain attribute holder."""


class Data(NS):
    """All arrays numpy; times int64 epoch seconds (server time, UTC+0). T_cut = None for full data."""


def _sign(x: float) -> int:
    return 1 if x > 0 else -1 if x < 0 else 0


def atr_spec(h, l, c) -> np.ndarray:
    """SPEC 43.2 (= R411Series.mqh): i<14 mean(TR[0..i]); ATR[14]=ATR[13]; i>14 (ATR[i-1]*13+TR[i])/14."""
    hl, hh, ll, cc = (h - l).tolist(), h.tolist(), l.tolist(), c.tolist()
    out = [0.0] * len(hl)
    s = prev = 0.0
    for i in range(len(hl)):
        tr = hl[i] if i == 0 else max(hl[i], abs(hh[i] - cc[i - 1]), abs(ll[i] - cc[i - 1]))
        if i < 14:
            s += tr
            prev = s / (i + 1)
        elif i > 14:
            prev = (prev * 13 + tr) / 14
        out[i] = prev
    return np.array(out)


def ncl(d: Data, tf: str, T: int) -> int:
    """Number of bars of tf usable at T (open + period <= T). Same rule as truncate()."""
    return int(np.searchsorted(d.bars[tf]["t"], T - P[tf], side="right"))


# ---------------------------------------------------------------- loading
def _read_lines(path: Path):
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        head = f.readline().strip().split(";")
        rows = [ln.rstrip("\r\n").split(";") for ln in f if ln.strip()]
    return head, rows


def _tp(s: str) -> int:
    return route.pt(s) if s else INF


def parse_cand(r: dict) -> dict:
    """One raw candidates.csv row (csv.DictReader, strings) -> parsed candidate."""
    fl = lambda k: float(r[k]) if r[k] != "" else NAN
    return {
        "setup_id": r["setup_id"], "tf": r["tf"], "side_s": r["side"], "side": 1 if r["side"] == "BUY" else -1,
        "A": float(r["A"]), "B": float(r["B"]), "T": route.pt(r["T"]), "year": int(r["year"]),
        "core_cb": int(r["core_cb"]), "grade_cb": int(r["grade_cb"]),
        "route_struct": int(r["struct"]), "route_struct_fresh": int(r["struct_fresh"]),
        "route_rare_fresh": int(r["rare_fresh"]), "route_higher": int(r["higher"]),
        "route_n_zones": int(r["n_zones"]), "route_zones_cb": r["zones_cb"], "route_atr_prev": fl("atr_prev"),
        "result_R": fl("result_R"), "exit_kind": r["exit_kind"], "mfe_R": fl("mfe_R"), "mae_R": fl("mae_R"),
        "through": int(r["through"]) if r["through"] != "" else None,
    }


def as_cand(c: dict) -> dict:
    """Accept a parsed candidate (element of data.cands) or a raw candidates.csv row."""
    return c if isinstance(c.get("T"), (int, np.integer)) and "route_struct" in c else parse_cand(c)


def load_cands(path: Path) -> list[dict]:
    with open(path, "r", encoding="utf-8", newline="") as f:
        return [parse_cand(r) for r in csv.DictReader(f, delimiter=";") if r["tf"] == "M15"]


def load_zones(export: Path) -> NS:
    rz = route.Zones(export)                                   # route set: SWING/CLUSTER any + rare strength >= 0.70
    extra = {}
    head, rows = _read_lines(export / "zones.csv")
    ix = {k: i for i, k in enumerate(head)}
    for p in rows:
        if p[ix["zone_id"]] in rz.index:
            g = lambda k: p[ix[k]].strip()
            extra[p[ix["zone_id"]]] = (float(g("ul")) if g("ul") else NAN, float(g("ll")) if g("ll") else NAN,
                                       route.pt(g("origin_time")), int(g("true_gap")) if g("true_gap") else 0)
    order = np.argsort(rz.known, kind="stable")
    z = NS()
    z.zid = np.array(rz.zid, dtype=object)[order]
    z.tf = rz.tf_arr[order]
    z.fam = np.array(rz.fam, dtype=object)[order]
    z.fg = np.array([FAMG[f] for f in z.fam], dtype=np.int8)
    z.is_struct = rz.is_struct[order]
    for name in ("role0", "bottom", "top", "level", "atr", "strength", "known", "version", "pad", "lo", "hi", "sup"):
        setattr(z, name, getattr(rz, name)[order])
    z.ul = np.array([extra[k][0] for k in z.zid])
    z.ll = np.array([extra[k][1] for k in z.zid])
    z.origin = np.array([extra[k][2] for k in z.zid], dtype=np.int64)
    z.true_gap = np.array([extra[k][3] for k in z.zid], dtype=np.int8)
    z.tfmask = {ctf: np.isin(z.tf, route.ZONE_TFS[ctf]) for ctf in route.CAND_TFS}
    z.index = {k: i for i, k in enumerate(z.zid)}
    return z


def load_events(export: Path, z: NS, log) -> NS:
    """Stream zone_events.csv once; keep TOUCH_FIRST and FLIP of route-set zones (INVALID has the same time as FLIP)."""
    zz, tt, kk, ee, rr = array("i"), array("q"), array("b"), array("i"), array("b")
    index, pt = z.index, route.pt
    n_all = 0
    with open(export / "zone_events.csv", "r", encoding="utf-8-sig", newline="", buffering=1 << 24) as f:
        head = f.readline().strip().split(";")
        assert head == ["zone_id", "time", "event", "epoch", "role", "state"], head
        for line in f:
            n_all += 1
            k = line.find(";")
            zi = index.get(line[:k])
            if zi is None:
                continue
            p = line.split(";")
            e = p[2]
            if e == "INVALID":
                continue
            zz.append(zi)
            tt.append(pt(p[1]))
            kk.append(0 if e == "TOUCH_FIRST" else 2)
            ee.append(int(p[3]))
            rr.append(1 if p[4] == "SUP" else -1)
    ev = NS()
    zarr, tarr = np.frombuffer(zz, dtype=np.int32).copy(), np.frombuffer(tt, dtype=np.int64).copy()
    order = np.lexsort((np.arange(len(zarr)), tarr, zarr))     # zone, time, file order (TOUCH_FIRST before FLIP)
    ev.z, ev.t = zarr[order], tarr[order]
    ev.k = np.frombuffer(kk, dtype=np.int8).copy()[order]
    ev.ep = np.frombuffer(ee, dtype=np.int32).copy()[order]
    ev.r = np.frombuffer(rr, dtype=np.int8).copy()[order]
    ev.off = np.searchsorted(ev.z, np.arange(len(z.zid) + 1), side="left").astype(np.int64)
    log(f"zone_events: {n_all} lines read, kept {len(ev.z)} TOUCH_FIRST/FLIP rows of {len(z.zid)} route-set zones")
    return ev


def build_flips(z: NS, ev: NS) -> tuple[dict, dict]:
    """FLIP events per zone TF sorted by time: (a) all route-set zones, (b) without true_gap GAP zones."""
    fl_all, fl_ng = {}, {}
    isflip = ev.k == 2
    for tf in ZTFS:
        m = isflip & (z.tf[ev.z] == tf)
        o = np.argsort(ev.t[m], kind="stable")
        t, r, zi = ev.t[m][o], ev.r[m][o], ev.z[m][o]
        fl_all[tf] = {"t": t, "r": r, "z": zi}
        ng = z.true_gap[zi] == 0
        fl_ng[tf] = {"t": t[ng], "r": r[ng], "z": zi[ng]}
    return fl_all, fl_ng


def load_pivots(export: Path) -> dict:
    head, rows = _read_lines(export / "pivots.csv")
    ix = {k: i for i, k in enumerate(head)}
    out = {}
    for tf in PIV_TFS:
        out[tf] = {}
        for sd in ("H", "L"):
            sel = [r for r in rows if r[ix["tf"]] == tf and r[ix["side"]] == sd]
            t = np.array([route.pt(r[ix["bar_time"]]) for r in sel], dtype=np.int64)
            p = np.array([float(r[ix["price"]]) for r in sel])
            kn = np.array([route.pt(r[ix["known_at"]]) for r in sel], dtype=np.int64)
            o = np.lexsort((t, kn))
            assert np.all(np.diff(t[o]) > 0), (tf, sd)       # known order == bar order
            out[tf][sd] = {"t": t[o], "p": p[o], "known": kn[o]}
    return out


def load_setups(export: Path) -> tuple[dict, dict]:
    """H1/H4 setups. Event known times: M1 time + 60 if M1-resolved else bar open + period; never before ready_at."""
    head, rows = _read_lines(export / "setups.csv")
    ix = {k: i for i, k in enumerate(head)}
    out, final = {}, {}
    for tf in SETUP_TFS:
        sel = [[x.strip() for x in r] for r in rows if r[ix["tf"]].strip() == tf]
        g = lambda r, k: r[ix[k]]
        ready = np.array([route.pt(g(r, "ready_at")) for r in sel], dtype=np.int64)

        def known(r, bar, m1):
            if g(r, m1):
                return route.pt(g(r, m1)) + 60
            if g(r, bar):
                return route.pt(g(r, bar)) + P[tf]
            return INF
        b1k = np.array([known(r, "break1_bar", "break1_m1") for r in sel], dtype=np.int64)
        frk = np.array([_tp(g(r, "fresh_at")) for r in sel], dtype=np.int64)
        tok = np.array([known(r, "touch_bar", "touch_m1") for r in sel], dtype=np.int64)
        amk = np.array([_tp(g(r, "ambiguous_at")) for r in sel], dtype=np.int64)
        b1k, frk, tok = (np.where(a == INF, INF, np.maximum(a, ready)) for a in (b1k, frk, tok))
        amk = np.where(amk == INF, INF, np.maximum(amk, ready))
        o = np.argsort(ready, kind="stable")
        out[tf] = {"ready": ready[o], "b1k": b1k[o], "frk": frk[o], "tok": tok[o], "amk": amk[o],
                   "side": np.array([1 if g(r, "side") == "BUY" else -1 for r in sel], dtype=np.int8)[o],
                   "A": np.array([float(g(r, "A")) for r in sel])[o], "B": np.array([float(g(r, "B")) for r in sel])[o],
                   "flag": np.array([int(g(r, "order_flag")) for r in sel], dtype=np.int8)[o],
                   "sid": np.array([g(r, "setup_id") for r in sel], dtype=object)[o]}
        final[tf] = np.array([g(r, "state") for r in sel], dtype=object)[o]
    return out, final


def load_data(common: Path = COMMON, export: Path = EXPORT, cands_path: Path = CANDS, log=print) -> Data:
    t0 = _time.time()
    d = Data()
    d.T_cut = None
    m1 = route.load_m1(common)
    m5 = route.build_m5(m1)
    d.bars = {"M1": {"t": m1.t, "o": m1.o, "h": m1.h, "l": m1.l, "c": m1.c, "sp": m1.sp},
              "M5": {"t": m5.t, "o": m5.o, "h": m5.h, "l": m5.l, "c": m5.c, "atr": m5.atr}}
    del m1, m5
    for tf in BAR_TFS:
        s = route.load_htf(common, tf)
        d.bars[tf] = {"t": s.t, "o": s.o, "h": s.h, "l": s.l, "c": s.c, "atr": atr_spec(s.h, s.l, s.c)}
    log(f"bars loaded: " + " ".join(f"{k}={len(v['t'])}" for k, v in d.bars.items()) + f" ({_time.time() - t0:.1f}s)")
    d.z = load_zones(export)
    d.ev = load_events(export, d.z, log)
    d.fla, d.flng = build_flips(d.z, d.ev)
    d.piv = load_pivots(export)
    d.st, d.st_final = load_setups(export)
    d.cands = load_cands(cands_path)
    log(f"load_data done: zones={len(d.z.zid)} events={len(d.ev.z)} cands(M15)={len(d.cands)} ({_time.time() - t0:.1f}s)")
    return d


# ---------------------------------------------------------------- truncation (known_at <= T)
def truncate(d: Data, T: int) -> Data:
    """NEW Data with every array cut to rows known at T (see module doc). Cheap: searchsorted + slicing.
    T: epoch seconds or 'YYYY.MM.DD HH:MM:SS' (server time)."""
    T = route.pt(T) if isinstance(T, str) else int(T)
    n = Data()
    n.T_cut = T
    n.bars = {}
    for tf, b in d.bars.items():
        e = int(np.searchsorted(b["t"], T - P[tf], side="right"))
        n.bars[tf] = {k: v[:e] for k, v in b.items()}
    z, zt = d.z, NS()
    nz = int(np.searchsorted(z.known, T, side="right"))
    for name in Z_ARRAYS:
        setattr(zt, name, getattr(z, name)[:nz])
    zt.sup = np.where(z.sup[:nz] > T, INF, z.sup[:nz])        # a later lineage version not yet known
    zt.tfmask = {k: v[:nz] for k, v in z.tfmask.items()}
    zt.index = None
    n.z = zt
    ev, e2 = d.ev, NS()
    keep = (ev.t <= T) & (ev.z < nz)
    for name in ("z", "t", "k", "ep", "r"):
        setattr(e2, name, getattr(ev, name)[keep])
    e2.off = np.searchsorted(e2.z, np.arange(nz + 1), side="left").astype(np.int64)
    n.ev = e2
    for attr in ("fla", "flng"):
        src, dst = getattr(d, attr), {}
        for tf, f in src.items():
            k = int(np.searchsorted(f["t"], T, side="right"))
            dst[tf] = {kk: v[:k] for kk, v in f.items()}
        setattr(n, attr, dst)
    n.piv = {}
    for tf, sides in d.piv.items():
        n.piv[tf] = {}
        for sd, a in sides.items():
            k = int(np.searchsorted(a["known"], T, side="right"))
            n.piv[tf][sd] = {kk: v[:k] for kk, v in a.items()}
    n.st = {}
    for tf, s in d.st.items():
        k = int(np.searchsorted(s["ready"], T, side="right"))
        cut = {kk: v[:k] for kk, v in s.items()}
        for kk in ("b1k", "frk", "tok", "amk"):
            cut[kk] = np.where(cut[kk] > T, INF, cut[kk])
        n.st[tf] = cut
    n.st_final = None
    n.cands = d.cands
    return n


# ---------------------------------------------------------------- zone state helpers
def zstate(d: Data, zi: int, T: int):
    """Route convention: role = role of last FLIP with time <= T else role0; fresh = no TOUCH_FIRST of the current
    epoch with time <= T. Returns (role, epoch, fresh, n_flips, last_flip_time|None, touched_ever)."""
    ev = d.ev
    s, e = int(ev.off[zi]), int(ev.off[zi + 1])
    k = s + int(np.searchsorted(ev.t[s:e], T, side="right"))
    kinds = ev.k[s:k]
    fl = np.flatnonzero(kinds == 2)
    if len(fl):
        j = s + int(fl[-1])
        role, epoch, last_flip = int(ev.r[j]), int(ev.ep[j]), int(ev.t[j])
    else:
        role, epoch, last_flip = int(d.z.role0[zi]), 0, None
    tf_ep = ev.ep[s:k][kinds == 0]
    fresh = not bool(np.any(tf_ep == epoch))
    return role, epoch, fresh, len(fl), last_flip, len(tf_ep) > 0


def replay(d: Data, zi: int, T: int, ev_role: int, ev_last_flip) -> dict:
    """Bar-level detail of a zone on closed zone-TF bars with open >= known_at and close <= T (SPEC 43.7).
    (a) Independent lifecycle replay (invalidation per family, flip -> new epoch) used ONLY as a check of the event
        stream: zones.csv prints level/bottom/top with 3 decimals, while the detector compares with the unrounded
        cluster mean, so a close equal to the printed level can flip in the detector and not here.
    (b) Touch counts by band (detector) and by level line (GAP variant) in the CURRENT epoch, whose start is taken
        from the event stream (bars opening at or after the last FLIP time; a touch on the flip bar belongs to the
        old epoch), and the flip bar of the last FLIP (from the event stream)."""
    z = d.z
    tf = z.tf[zi]
    b, Pz = d.bars[tf], P[tf]
    a = int(np.searchsorted(b["t"], z.known[zi], side="left"))
    e = int(np.searchsorted(b["t"], T - Pz, side="right"))
    role = int(z.role0[zi])
    flips: list[int] = []
    round_risk = False
    if e > a:
        c = b["c"][a:e]
        g = int(z.fg[zi])
        if g == 2:
            dn, up = z.ll[zi], z.ul[zi]
        elif g == 3:
            dn, up = z.bottom[zi], z.top[zi]
        else:
            dn = up = z.level[zi]
        below, above = np.flatnonzero(c < dn), np.flatnonzero(c > up)
        cur = -1
        while True:
            arr = below if role > 0 else above
            k = int(np.searchsorted(arr, cur, side="right"))
            if k >= len(arr):
                break
            cur = int(arr[k])
            flips.append(cur)
            role = -role
        h, l = b["h"][a:e], b["l"][a:e]
        tb = (h >= z.bottom[zi]) & (l <= z.top[zi])
        tl = (h >= z.level[zi]) & (l <= z.level[zi])
        if z.fam[zi].startswith("CLUSTER_"):
            round_risk = bool(np.any(np.abs(c - z.level[zi]) <= 6e-4) or np.any(np.abs(h - z.bottom[zi]) <= 6e-4)
                              or np.any(np.abs(l - z.top[zi]) <= 6e-4))
    else:
        tb = tl = np.zeros(0, dtype=bool)
    s0 = 0 if ev_last_flip is None else int(np.searchsorted(b["t"][a:e], ev_last_flip, side="left"))
    episodes = int(tb[0]) + int(np.count_nonzero(tb[1:] & ~tb[:-1])) if len(tb) else 0
    last_touch = bool(tb[-1]) if len(tb) else False
    te = tb[s0:]
    ep_ep = int(te[0]) + int(np.count_nonzero(te[1:] & ~te[:-1])) if len(te) else 0
    r = {"role": role, "n_flips": len(flips), "a": a, "e": e, "round_risk": round_risk,
         "last_flip": int(b["t"][a + flips[-1]]) + Pz if flips else None,
         "touch_epoch": int(np.count_nonzero(tb[s0:])), "touch_total": int(np.count_nonzero(tb)),
         "episodes": episodes, "touch_no": episodes + (0 if last_touch else 1),
         "touch_no_ep": ep_ep + (0 if (len(te) and bool(te[-1])) else 1),
         "line_epoch": int(np.count_nonzero(tl[s0:])), "flip_body": None, "flip_mom": None}
    if ev_last_flip is not None:
        fb = int(np.searchsorted(b["t"], ev_last_flip - Pz, side="left"))
        assert fb < e and int(b["t"][fb]) + Pz == ev_last_flip, (z.zid[zi], ev_last_flip)
        o, cc = float(b["o"][fb]), float(b["c"][fb])
        lo_b, hi_b = min(o, cc), max(o, cc)
        if ev_role > 0:         # now SUP: broke upward
            r["flip_body"] = int(lo_b <= z.bottom[zi] and hi_b >= z.top[zi])
        else:
            r["flip_body"] = int(hi_b >= z.top[zi] and lo_b <= z.bottom[zi])
        r["flip_mom"] = int(abs(cc - o) >= MOM_K * max(float(b["atr"][fb]), 1e-9))
        r["flip_bar"] = fb
    return r


# ---------------------------------------------------------------- features
def _zone_block(c: dict, d: Data, f: dict, chk: dict):
    z = d.z
    T, B, side, ctf = c["T"], c["B"], c["side"], c["tf"]
    pm = route.Zones.price_match(z, ctf, T, B)                 # route code, duck-typed zone table
    flags = {"struct": 0, "struct_fresh": 0, "rare_fresh": 0, "higher": 0, "rare_fresh_line": 0, "higher_line": 0}
    cnt = {f"{p}_{k}": 0 for p in ("ss", "op") for k in ("n",) + FGN + ("m30", "h1", "h4", "d1", "fresh_n")}
    same = []
    replay_ok = 1
    gap_band = gap_line = 0
    hidden = [0, 0]
    for zi in pm:
        zi = int(zi)
        role, epoch, fresh, nfl, last_flip, touched = zstate(d, zi, T)
        rp = replay(d, zi, T, role, last_flip)
        ok = (rp["role"] == role and rp["n_flips"] == nfl == epoch and rp["last_flip"] == last_flip
              and (rp["touch_epoch"] == 0) == fresh)
        if not ok:
            replay_ok = 0
            chk["replay_mismatch"] += 1
            chk["replay_mismatch_round"] += int(rp["round_risk"])
        chk["replay_zones"] += 1
        pre = "ss" if role == side else "op"
        cnt[pre + "_n"] += 1
        cnt[f"{pre}_{FGN[int(z.fg[zi])]}"] += 1
        cnt[f"{pre}_{z.tf[zi].lower()}"] += 1
        cnt[pre + "_fresh_n"] += int(fresh)
        g = int(z.fg[zi])
        if g == 2 and z.tf[zi] in ("M30", "H1"):
            h = _hidden_gap(d, zi, T)
            if h:
                hidden[0 if role == side else 1] += 1
        if role != side:
            continue
        st, hi_tf = bool(z.is_struct[zi]), z.tf[zi] in route.HIGHER_TFS
        fresh_line = (rp["line_epoch"] == 0) if g == 2 else fresh
        if st:
            flags["struct"] = 1
            flags["struct_fresh"] |= int(fresh)
        else:
            flags["rare_fresh"] |= int(fresh)
            flags["rare_fresh_line"] |= int(fresh_line)
        if hi_tf and (st or fresh):
            flags["higher"] = 1
        if hi_tf and (st or fresh_line):
            flags["higher_line"] = 1
        if g == 2:
            gap_band |= int(fresh)
            gap_line |= int(fresh_line)
        same.append({"zi": zi, "st": st, "fresh": fresh, "nfl": nfl, "last_flip": last_flip,
                     "never": int(epoch == 0 and fresh), "rp": rp})
    f.update(flags)
    f["n_zones"] = len(same)
    f["chk_replay_ok"] = replay_ok
    f.update(cnt)
    if same:
        f["ss_flips_min"] = min(s["nfl"] for s in same)
        f["ss_flips_max"] = max(s["nfl"] for s in same)
        lf = [s for s in same if s["last_flip"] is not None]
        f["ss_since_flip_min_m"] = min((T - s["last_flip"]) / 60.0 for s in lf) if lf else NAN
        f["ss_never_touched_any"] = int(any(s["never"] for s in same))
        f["ss_never_touched_struct"] = int(any(s["never"] for s in same if s["st"]))
        f["ss_never_touched_rare"] = int(any(s["never"] for s in same if not s["st"]))
        f["ss_touch_epoch_min"] = min(s["rp"]["touch_epoch"] for s in same)
        f["ss_touch_total_min"] = min(s["rp"]["touch_total"] for s in same)
        f["ss_touch_no_min"] = min(s["rp"]["touch_no"] for s in same)
        f["ss_le3_any"] = int(any(s["rp"]["touch_no"] <= 3 for s in same))
        f["ss_le3_struct"] = int(any(s["rp"]["touch_no"] <= 3 for s in same if s["st"]))
        f["ss_le3_rare"] = int(any(s["rp"]["touch_no"] <= 3 for s in same if not s["st"]))
        f["ss_touch_no_ep_min"] = min(s["rp"]["touch_no_ep"] for s in same)
        f["ss_le3_ep_any"] = int(any(s["rp"]["touch_no_ep"] <= 3 for s in same))
        if lf:
            last = max(lf, key=lambda s: s["last_flip"])        # ties: first in known order (max keeps first)
            f["ss_lastflip_body"], f["ss_lastflip_mom"] = last["rp"]["flip_body"], last["rp"]["flip_mom"]
        else:
            f["ss_lastflip_body"] = f["ss_lastflip_mom"] = NAN
        f["ss_flip_body_n"] = sum(1 for s in lf if s["rp"]["flip_body"])
        f["ss_flip_mom_n"] = sum(1 for s in lf if s["rp"]["flip_mom"])
    else:
        for k in ("ss_flips_min", "ss_flips_max", "ss_since_flip_min_m", "ss_touch_epoch_min", "ss_touch_total_min",
                  "ss_touch_no_min", "ss_touch_no_ep_min", "ss_lastflip_body", "ss_lastflip_mom"):
            f[k] = NAN
        for k in ("ss_never_touched_any", "ss_never_touched_struct", "ss_never_touched_rare", "ss_le3_any",
                  "ss_le3_struct", "ss_le3_rare", "ss_le3_ep_any", "ss_flip_body_n", "ss_flip_mom_n"):
            f[k] = 0
    f["gap_fresh_band"] = gap_band
    f["gap_fresh_line"] = gap_line
    f["grade_cb_line"] = int(flags["struct_fresh"] and flags["rare_fresh_line"] and flags["higher_line"])
    f["hidden_gap_n"] = hidden[0] + hidden[1]
    f["hidden_gap_same"] = hidden[0]
    f["hidden_gap_opp"] = hidden[1]


def _hidden_gap(d: Data, zi: int, T: int) -> bool:
    """Rare p21: M30/H1 GAP whose two source candles [origin, known_at) sit inside one H4 bar that is a momentum
    candle in the GAP direction and closed by flipping an H4 zone to the same side; everything known by T."""
    z = d.z
    b = d.bars["H4"]
    e = ncl(d, "H4", T)
    j = int(np.searchsorted(b["t"][:e], z.origin[zi], side="right")) - 1
    if j < 0 or z.known[zi] > b["t"][j] + P["H4"]:
        return False
    o, c = float(b["o"][j]), float(b["c"][j])
    dirn = int(z.role0[zi])                                  # GAP_BULL SUP=+1, GAP_BEAR RES=-1
    if _sign(c - o) != dirn or abs(c - o) < MOM_K * max(float(b["atr"][j]), 1e-9):
        return False
    fl = d.fla["H4"]
    ct = int(b["t"][j]) + P["H4"]
    a1, a2 = int(np.searchsorted(fl["t"], ct, side="left")), int(np.searchsorted(fl["t"], ct, side="right"))
    return bool(np.any(fl["r"][a1:a2] == dirn))


def _storyline(c: dict, d: Data, f: dict):
    T, side = c["T"], c["side"]
    for tf in STORY_TFS:
        p = tf.lower()
        b = d.bars[tf]
        e = ncl(d, tf, T)
        j = e - 1
        body = b["c"][max(0, e - MOM_LOOK):e] - b["o"][max(0, e - MOM_LOOK):e]
        f[f"{p}_last_dir_al"] = _sign(float(body[-1])) * side
        f[f"{p}_last_body_atr"] = abs(float(body[-1])) / max(float(b["atr"][j]), 1e-9)
        mom = np.flatnonzero(np.abs(body) >= MOM_K * np.maximum(b["atr"][max(0, e - MOM_LOOK):e], 1e-9))
        if len(mom):
            f[f"{p}_mom_al"] = _sign(float(body[mom[-1]])) * side
            f[f"{p}_mom_age"] = len(body) - 1 - int(mom[-1])
        else:
            f[f"{p}_mom_al"] = 0
            f[f"{p}_mom_age"] = NAN
        hs, ls = d.piv[tf]["H"], d.piv[tf]["L"]
        kh = int(np.searchsorted(hs["known"], T, side="right"))
        kl = int(np.searchsorted(ls["known"], T, side="right"))
        if kh >= 2 and kl >= 2:
            dh, dl = hs["p"][kh - 1] - hs["p"][kh - 2], ls["p"][kl - 1] - ls["p"][kl - 2]
            trend = "UP" if (dh > 0 and dl > 0) else "DOWN" if (dh < 0 and dl < 0) else "MIXED"
        else:
            trend = ""
        f[f"{p}_trend"] = trend
        f[f"{p}_trend_al"] = (side if trend == "UP" else -side if trend == "DOWN" else 0) if trend else NAN
        fl = d.flng[tf]
        k = int(np.searchsorted(fl["t"], T, side="right"))
        if k:
            r = fl["r"][max(0, k - FLIP_LAST):k]
            net = int(np.count_nonzero(r == 1)) - int(np.count_nonzero(r == -1))
            f[f"{p}_flipnet10"] = net
            f[f"{p}_flipnet10_al"] = _sign(net) * side
            f[f"{p}_lastflip_al"] = int(fl["r"][k - 1]) * side
            f[f"{p}_lastflip_age_h"] = (T - int(fl["t"][k - 1])) / 3600.0
        else:
            f[f"{p}_flipnet10"] = f[f"{p}_flipnet10_al"] = f[f"{p}_lastflip_al"] = f[f"{p}_lastflip_age_h"] = NAN


def setup_states(d: Data, tf: str, T: int):
    """State at T of every H1/H4 setup with ready_at <= T (index 0..k-1). Codes index ST_NAMES."""
    s = d.st[tf]
    k = int(np.searchsorted(s["ready"], T, side="right"))
    b = d.bars[tf]
    e = ncl(d, tf, T)
    ready = s["ready"][:k]
    jr = np.searchsorted(b["t"][:e], ready - P[tf], side="left")     # ready bar: open + P == ready_at
    expired = (jr + EXPIRE_BARS) < e                                    # bar ready+900 closed by T
    amb = (s["amk"][:k] <= T) | (s["flag"][:k] != 0)
    used = s["tok"][:k] <= T
    fresh = s["frk"][:k] <= T
    b1 = s["b1k"][:k] <= T
    st = np.where(amb, 5, np.where(used, 3, np.where(expired, 4, np.where(fresh, 2, np.where(b1, 1, 0)))))
    # real-time refinement: a FRESH setup already touched by a closed M1 bar after fresh_at is USED
    m1 = d.bars["M1"]
    e1 = ncl(d, "M1", T)
    for i in np.flatnonzero(st == 2):
        a = int(np.searchsorted(m1["t"][:e1], s["frk"][i], side="left"))
        if a < e1:
            hit = (m1["l"][a:e1] <= s["B"][i]) if s["side"][i] > 0 else (m1["h"][a:e1] >= s["B"][i])
            if hit.any():
                st[i] = 3
    return k, st


def _htf411(c: dict, d: Data, f: dict):
    T, B, side = c["T"], c["B"], c["side"]
    bh = d.bars["H1"]
    atr_h1 = max(float(bh["atr"][ncl(d, "H1", T) - 1]), 1e-9)
    f["atr_h1"] = atr_h1
    near = {1: [], -1: []}
    for tf in SETUP_TFS:
        p = tf.lower()
        s = d.st[tf]
        k, st = setup_states(d, tf, T)
        if k:
            f[f"{p}_411_last_al"] = int(s["side"][k - 1]) * side
            f[f"{p}_411_last_state"] = ST_NAMES[int(st[k - 1])]
            f[f"{p}_411_last_age_h"] = (T - int(s["ready"][k - 1])) / 3600.0
        else:
            f[f"{p}_411_last_al"] = f[f"{p}_411_last_age_h"] = NAN
            f[f"{p}_411_last_state"] = ""
        fr = st == 2
        sd = s["side"][:k]
        f[f"{p}_411_fresh_same"] = int(np.count_nonzero(fr & (sd == side)))
        f[f"{p}_411_fresh_opp"] = int(np.count_nonzero(fr & (sd == -side)))
        for i in np.flatnonzero(fr):
            near[1 if sd[i] == side else -1].append(abs(float(s["B"][i]) - B) / atr_h1)
    for key, name in ((1, "same"), (-1, "opp")):
        dist = min(near[key]) if near[key] else NAN
        f[f"htf411_{name}_near"] = int(bool(near[key]) and dist <= NEAR_H1_ATR)
        f[f"htf411_{name}_near_dist"] = dist


def _path(c: dict, d: Data, f: dict, atr: float, fill: float):
    T, side = c["T"], c["side"]
    z = d.z
    nz = int(np.searchsorted(z.known, T, side="right"))
    lim = fill + side * PATH_R * atr
    if side > 0:
        m = (z.top[:nz] > fill) & (z.bottom[:nz] <= lim)
    else:
        m = (z.bottom[:nz] < fill) & (z.top[:nz] >= lim)
    m &= z.sup[:nz] > T
    cnt = {"n": 0, "m30": 0, "h1": 0, "h4": 0, "d1": 0, "fresh": 0, "gap": 0}
    best = None
    for zi in np.flatnonzero(m):
        zi = int(zi)
        role, _, fresh, _, _, _ = zstate(d, zi, T)
        if role != -side:
            continue
        cnt["n"] += 1
        cnt[z.tf[zi].lower()] += 1
        cnt["fresh"] += int(fresh)
        cnt["gap"] += int(z.fg[zi] == 2)
        dist = max(0.0, (z.bottom[zi] - fill) if side > 0 else (fill - z.top[zi])) / max(atr, 1e-9)
        if best is None or dist < best[0]:
            best = (dist, z.tf[zi])
    for k, v in cnt.items():
        f[f"path_opp_{k}"] = v
    f["path_opp_near_R"] = best[0] if best else NAN
    f["path_opp_near_tf"] = best[1] if best else ""
    # M15 structure (one TF below the zone TFs, 411 p15): unbroken pivot(3) of M15 in the path
    b = d.bars["M15"]
    e = ncl(d, "M15", T)
    pv = d.piv["M15"]["H" if side > 0 else "L"]
    k = int(np.searchsorted(pv["known"], T, side="right"))
    t0 = int(b["t"][max(0, e - M15_LOOK)])
    a = int(np.searchsorted(pv["t"][:k], t0, side="left"))
    n15, near15 = 0, None
    for q in range(a, k):
        price = float(pv["p"][q])
        if not ((fill < price <= lim) if side > 0 else (lim <= price < fill)):
            continue
        j = int(np.searchsorted(b["t"], pv["t"][q], side="left"))
        seg = b["c"][j + 1:e]
        if len(seg) and ((seg.max() > price) if side > 0 else (seg.min() < price)):
            continue
        n15 += 1
        dist = abs(price - fill) / max(atr, 1e-9)
        near15 = dist if near15 is None else min(near15, dist)
    f["path_m15_n"] = n15
    f["path_m15_near_R"] = near15 if near15 is not None else NAN


def features_for(c: dict, d: Data, chk: dict | None = None) -> dict:
    """Decision features at T = c['T']. Reads from c only setup_id/tf/side/B/T and the route's copied flags."""
    if chk is None:
        chk = {"replay_mismatch": 0, "replay_mismatch_round": 0, "replay_zones": 0}
    c = as_cand(c)
    T, B, side = c["T"], c["B"], c["side"]
    f = {k: c[k] for k in ("route_struct", "route_struct_fresh", "route_rare_fresh", "route_higher", "route_n_zones")}
    m5 = d.bars["M5"]
    atr = float(m5["atr"][ncl(d, "M5", T) - 1])              # ATR5 of the last closed M5 bar (route atr_prev)
    sp_prev = float(d.bars["M1"]["sp"][ncl(d, "M1", T) - 1])  # spread of the last closed M1 bar
    fill = B + sp_prev if side > 0 else B
    f["atr_prev"], f["sp_prev"], f["fill_proxy"] = atr, sp_prev, fill
    _zone_block(c, d, f, chk)
    _storyline(c, d, f)
    _htf411(c, d, f)
    _path(c, d, f, atr, fill)
    return f


def labels_for(c: dict, d: Data) -> dict:
    """Outcome columns (after T). Uses full data."""
    c = as_cand(c)
    T, B, side = c["T"], c["B"], c["side"]
    out = {"post_result_R": c["result_R"], "post_exit_kind": c["exit_kind"], "post_mfe_R": c["mfe_R"],
           "post_mae_R": c["mae_R"], "post_through": c["through"] if c["through"] is not None else NAN}
    for tf, name in (("M15", "post_m15_close_through"), ("H1", "post_h1_close_through")):
        b = d.bars[tf]
        j = int(np.searchsorted(b["t"], T, side="right")) - 1
        if j < 0 or b["t"][j] + P[tf] <= T:
            out[name] = NAN
        else:
            out[name] = int(b["c"][j] < B) if side > 0 else int(b["c"][j] > B)
    z, ev = d.z, d.ev
    flip = 0
    for zi in route.Zones.price_match(z, c["tf"], T, B):
        zi = int(zi)
        role = zstate(d, zi, T)[0]
        if role != side:
            continue
        s, e = int(ev.off[zi]), int(ev.off[zi + 1])
        tt, kk = ev.t[s:e], ev.k[s:e]
        if np.any((kk == 2) & (tt > T) & (tt <= T + 4 * 3600)):
            flip = 1
            break
    out["post_ss_flip_4h"] = flip
    return out


# ---------------------------------------------------------------- output columns
KEY_COLS = ["setup_id", "tf", "side", "T", "year", "core_cb", "grade_cb"]
FEAT_COLS = (
    ["route_struct", "route_struct_fresh", "route_rare_fresh", "route_higher", "route_n_zones",
     "struct", "struct_fresh", "rare_fresh", "higher", "n_zones", "atr_prev", "sp_prev", "fill_proxy", "chk_replay_ok"]
    + [f"{p}_{k}" for p in ("ss", "op") for k in ("n",) + FGN + ("m30", "h1", "h4", "d1", "fresh_n")]
    + ["ss_flips_min", "ss_flips_max", "ss_since_flip_min_m", "ss_never_touched_any", "ss_never_touched_struct",
       "ss_never_touched_rare", "ss_touch_epoch_min", "ss_touch_total_min", "ss_touch_no_min", "ss_le3_any",
       "ss_le3_struct", "ss_le3_rare", "ss_touch_no_ep_min", "ss_le3_ep_any", "ss_lastflip_body", "ss_lastflip_mom",
       "ss_flip_body_n", "ss_flip_mom_n"]
    + ["gap_fresh_band", "gap_fresh_line", "rare_fresh_line", "higher_line", "grade_cb_line"]
    + [f"{tf.lower()}_{k}" for tf in STORY_TFS for k in ("last_dir_al", "last_body_atr", "mom_al", "mom_age", "trend",
                                                          "trend_al", "flipnet10", "flipnet10_al", "lastflip_al",
                                                          "lastflip_age_h")]
    + ["atr_h1"] + [f"{tf.lower()}_411_{k}" for tf in SETUP_TFS for k in ("last_al", "last_state", "last_age_h")]
    + [f"{tf.lower()}_411_fresh_{k}" for tf in SETUP_TFS for k in ("same", "opp")]
    + ["htf411_same_near", "htf411_same_near_dist", "htf411_opp_near", "htf411_opp_near_dist"]
    + ["path_opp_n", "path_opp_m30", "path_opp_h1", "path_opp_h4", "path_opp_d1", "path_opp_fresh", "path_opp_gap",
       "path_opp_near_R", "path_opp_near_tf", "path_m15_n", "path_m15_near_R"]
    + ["hidden_gap_n", "hidden_gap_same", "hidden_gap_opp"])
LABEL_COLS = ["post_result_R", "post_exit_kind", "post_mfe_R", "post_mae_R", "post_through", "post_m15_close_through",
              "post_h1_close_through", "post_ss_flip_4h"]
COLS = KEY_COLS + FEAT_COLS + LABEL_COLS


def fmt(v) -> str:
    if v is None:
        return ""
    if isinstance(v, (float, np.floating)):
        return "" if math.isnan(v) else f"{float(v):.6f}"
    if isinstance(v, (bool, np.bool_)):
        return str(int(v))
    return str(v)


def same_val(a, b) -> bool:
    if isinstance(a, float) and isinstance(b, float):
        return (math.isnan(a) and math.isnan(b)) or a == b
    return a == b


def peak_mem_mb():
    try:
        class PMC(ctypes.Structure):
            _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong),
                        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
        k32, psapi = ctypes.windll.kernel32, ctypes.windll.psapi
        k32.GetCurrentProcess.restype = ctypes.c_void_p
        psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(PMC), ctypes.c_ulong]
        pmc = PMC()
        pmc.cb = ctypes.sizeof(PMC)
        if psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
            return pmc.PeakWorkingSetSize / 2 ** 20
    except Exception:
        pass
    return None


# ---------------------------------------------------------------- validation helpers
def check_atr_vs_zones(d: Data) -> str:
    """zones.csv atr = ATR[origin] of the zone TF for SWING/CLASSIC/GAP/DOJI (SPEC 43.5/43.6)."""
    z = d.z
    worst, n = 0.0, 0
    for tf in ZTFS:
        b = d.bars[tf]
        m = (z.tf == tf) & (z.fg != 0) | ((z.tf == tf) & np.array([f.startswith("SWING") for f in z.fam]))
        idx = np.flatnonzero(m)
        j = np.searchsorted(b["t"], z.origin[idx])
        ok = (j < len(b["t"]))
        j, idx = j[ok], idx[ok]
        assert np.all(b["t"][j] == z.origin[idx])
        rel = np.abs(b["atr"][j] - z.atr[idx]) / np.maximum(np.abs(z.atr[idx]), 1e-9)
        worst = max(worst, float(rel.max()) if len(rel) else 0.0)
        n += len(idx)
    return f"ATR (SPEC 43.2) so với cột atr của zones.csv tại nến gốc: {n} vùng, sai lệch tương đối lớn nhất {worst:.2e} (do file in 6 số lẻ)"


def check_setup_final(d: Data) -> str:
    """State at the end of data (no M1 refinement) vs setups.csv final state."""
    out = []
    for tf in SETUP_TFS:
        s = d.st[tf]
        T = int(d.bars[tf]["t"][-1]) + P[tf]
        k, st = setup_states(d, tf, T)
        mine = [ST_NAMES[int(x)] for x in st[:k]]
        fin = ["USED" if x == "USED_BEFORE_KNOWN" else x for x in d.st_final[tf][:k]]
        bad = sum(1 for a, b in zip(mine, fin) if a != b)
        out.append(f"{tf}: {k} setup, {bad} lệch")
    return "trạng thái setup tính lại tại cuối dữ liệu so với cột state của setups.csv (USED_BEFORE_KNOWN tính là USED): " + "; ".join(out)


# ---------------------------------------------------------------- spot check (raw text, plain loops)
class Raw:
    def __init__(self, export: Path, common: Path):
        self.zone_lines, self.zones = {}, []
        head, rows = _read_lines(export / "zones.csv")
        ix = {k: i for i, k in enumerate(head)}
        for p in rows:
            self.zone_lines[p[0]] = ";".join(p)
            if p[ix["tf"]] in ZTFS:
                self.zones.append({"zid": p[0], "tf": p[ix["tf"]], "fam": p[ix["family"]], "role0": p[ix["role0"]],
                                   "bottom": float(p[ix["bottom"]]), "top": float(p[ix["top"]]),
                                   "level": float(p[ix["level"]]), "atr": float(p[ix["atr"]]),
                                   "strength": float(p[ix["strength"]]), "known": route.pt(p[ix["known_at"]]),
                                   "version": int(p[ix["version"]]), "lineage": p[0].rsplit("|", 1)[0]})
        self.candles = {}
        for tf in BAR_TFS:
            with open(common / "R411" / f"candles_XAUUSDm_{tf}.csv", "r", encoding="utf-8-sig") as f:
                f.readline()
                rows = [ln.rstrip("\r\n").split(";") for ln in f if ln.strip()][:-1]
            self.candles[tf] = [(route.pt(r[0]), float(r[1]), float(r[2]), float(r[3]), float(r[4])) for r in rows]
        with open(export / "pivots.csv", "r", encoding="utf-8-sig") as f:
            f.readline()
            self.pivots = [ln.rstrip("\r\n") for ln in f if ln.strip()]
        with open(export / "setups.csv", "r", encoding="utf-8-sig") as f:
            self.setup_head = f.readline().strip().split(";")
            self.setups = [ln.rstrip("\r\n").split(";") for ln in f if ln.strip()]
        self.export = export
        self.events: dict[str, list] = {}

    def load_events(self, need: set):
        with open(self.export / "zone_events.csv", "r", encoding="utf-8-sig", buffering=1 << 24) as f:
            f.readline()
            for line in f:
                if line[:line.find(";")] in need:
                    p = line.rstrip("\r\n").split(";")
                    self.events.setdefault(p[0], []).append((route.pt(p[1]), p[2], int(p[3]), p[4], line.rstrip("\r\n")))

    def visible(self, T: int) -> list[dict]:
        latest = {}
        for zd in self.zones:
            if zd["known"] <= T and zd["fam"].startswith("CLUSTER_"):
                cur = latest.get(zd["lineage"])
                if cur is None or zd["version"] > cur["version"]:
                    latest[zd["lineage"]] = zd
        out = []
        for zd in self.zones:
            if zd["known"] > T:
                continue
            if zd["fam"].startswith("CLUSTER_") and latest[zd["lineage"]] is not zd:
                continue
            if not (zd["fam"] in route.STRUCT_FAM or (zd["fam"] in route.RARE_FAM and zd["strength"] >= 0.70)):
                continue
            out.append(zd)
        return out

    def state(self, zid: str, role0: str, T: int):
        role, epoch, fresh = (1 if role0 == "SUP" else -1), 0, True
        start = None
        for (t, e, ep, r, _) in self.events.get(zid, []):
            if t > T:
                break
            if e == "TOUCH_FIRST" and ep == epoch:
                fresh = False
            elif e == "FLIP":
                role, epoch, fresh, start = (1 if r == "SUP" else -1), ep, True, t
        return role, epoch, fresh, start


def spot_check(c: dict, d: Data, f: dict, raw: Raw) -> list[str]:
    T, B, side = c["T"], c["B"], c["side"]
    L = [f"### {c['setup_id']}", "",
         f"side={c['side_s']} B={B:.3f} T={route.ft(T)} year={c['year']} core_cb={c['core_cb']} grade_cb={c['grade_cb']}", "",
         "```"]
    vis = raw.visible(T)
    matched = [zd for zd in vis if (zd["bottom"] - 0.08 * zd["atr"] <= B <= zd["top"] + 0.08 * zd["atr"])
               or abs(B - zd["level"]) <= 0.08 * zd["atr"]]
    L.append(f"atr_prev = {f['atr_prev']:.6f} (ATR5 of last closed M5 bar), sp_prev = {f['sp_prev']:.3f}, "
             f"fill_proxy = {f['fill_proxy']:.3f}")
    L.append(f"matched zones (raw zones.csv, route-set filter, known_at <= T, latest cluster version, pad 0.08*atr): {len(matched)}")
    ss = 0
    flags = {"struct": 0, "struct_fresh": 0, "rare_fresh": 0, "higher": 0}
    for zd in matched:
        role, epoch, fresh, start = raw.state(zd["zid"], zd["role0"], T)
        L.append(f"  zone {raw.zone_lines[zd['zid']]}")
        evs = [e for e in raw.events.get(zd["zid"], []) if e[0] <= T]
        L.append(f"    events <= T: {len(evs)}; last 3: " + (" | ".join(e[4] for e in evs[-3:]) if evs else "none"))
        L.append(f"    state at T: role={'SUP' if role > 0 else 'RES'} epoch={epoch} fresh={fresh} -> "
                 f"{'SAME role as trade' if role == side else 'OPPOSITE role'}")
        if role != side:
            continue
        ss += 1
        st = zd["fam"] in route.STRUCT_FAM
        if st:
            flags["struct"] = 1
            flags["struct_fresh"] |= int(fresh)
        else:
            flags["rare_fresh"] |= int(fresh)
        if zd["tf"] in ("H4", "D1") and (st or fresh):
            flags["higher"] = 1
        # touches in the current epoch from raw candles (plain loop)
        Pz = P[zd["tf"]]
        ep_start = start if start is not None else zd["known"]
        touch_rows = [r for r in raw.candles[zd["tf"]] if r[0] >= ep_start and r[0] + Pz <= T
                      and r[2] >= zd["bottom"] and r[3] <= zd["top"]]
        line_rows = [r for r in raw.candles[zd["tf"]] if r[0] >= ep_start and r[0] + Pz <= T
                     and r[2] >= zd["level"] and r[3] <= zd["level"]]
        rp = replay(d, d.z.index[zd["zid"]], T, role, start)
        L.append(f"    epoch start {route.ft(ep_start)}; closed {zd['tf']} bars touching band [{zd['bottom']:.3f},{zd['top']:.3f}] "
                 f"in epoch: raw {len(touch_rows)} / script {rp['touch_epoch']}; crossing line {zd['level']:.3f}: raw "
                 f"{len(line_rows)} / script {rp['line_epoch']}; script touch_no={rp['touch_no']} touch_no_ep={rp['touch_no_ep']}"
                 + (" e.g. " + "; ".join(f"{route.ft(r[0])} o={r[1]:.3f} h={r[2]:.3f} l={r[3]:.3f} c={r[4]:.3f}"
                                          for r in touch_rows[:3]) if touch_rows else ""))
        if len(touch_rows) != rp["touch_epoch"] or len(line_rows) != rp["line_epoch"]:
            L.append("    -> TOUCH COUNT MISMATCH")
        if start is not None:
            fb = [r for r in raw.candles[zd["tf"]] if r[0] + Pz == start]
            if fb:
                r = fb[0]
                L.append(f"    flip bar {route.ft(r[0])} o={r[1]:.3f} h={r[2]:.3f} l={r[3]:.3f} c={r[4]:.3f} "
                         f"body={abs(r[4] - r[1]):.3f} -> script flip_body={rp['flip_body']} flip_mom={rp['flip_mom']} "
                         f"(ATR {zd['tf']} at flip bar {float(d.bars[zd['tf']]['atr'][rp['flip_bar']]):.3f})")
    L.append(f"  raw recompute: n_zones={ss} {flags}")
    mine = {k: f[k] for k in ("n_zones", "struct", "struct_fresh", "rare_fresh", "higher")}
    L.append(f"  script       : {mine}  route: struct={c['route_struct']} struct_fresh={c['route_struct_fresh']} "
             f"rare_fresh={c['route_rare_fresh']} higher={c['route_higher']} n_zones={c['route_n_zones']}")
    ok = ss == f["n_zones"] and all(flags[k] == f[k] for k in flags)
    L.append(f"  -> {'MATCH' if ok else 'MISMATCH'}; ss_touch_epoch_min={f['ss_touch_epoch_min']} "
             f"ss_flips_min={f['ss_flips_min']} ss_lastflip_body={f['ss_lastflip_body']} ss_lastflip_mom={f['ss_lastflip_mom']}")
    # storyline raw
    for tf in STORY_TFS:
        rows = [r for r in raw.candles[tf] if r[0] + P[tf] <= T]
        r = rows[-1]
        dir_al = _sign(r[4] - r[1]) * side
        pv = [ln.split(";") for ln in raw.pivots if ln.startswith(tf + ";") and route.pt(ln.split(";")[4]) <= T]
        hs = [p for p in pv if p[1] == "H"][-2:]
        ls = [p for p in pv if p[1] == "L"][-2:]
        L.append(f"{tf}: last closed bar {route.ft(r[0])} o={r[1]:.3f} h={r[2]:.3f} l={r[3]:.3f} c={r[4]:.3f} -> "
                 f"last_dir_al raw={dir_al} script={f[tf.lower() + '_last_dir_al']}")
        L.append(f"    last 2 pivot highs: {[';'.join(p) for p in hs]}")
        L.append(f"    last 2 pivot lows : {[';'.join(p) for p in ls]}")
        if len(hs) == 2 and len(ls) == 2:
            dh, dl = float(hs[1][3]) - float(hs[0][3]), float(ls[1][3]) - float(ls[0][3])
            tr = "UP" if dh > 0 and dl > 0 else "DOWN" if dh < 0 and dl < 0 else "MIXED"
            L.append(f"    trend raw={tr} script={f[tf.lower() + '_trend']}; mom_al={f[tf.lower() + '_mom_al']} "
                     f"mom_age={f[tf.lower() + '_mom_age']} flipnet10={f[tf.lower() + '_flipnet10']}")
    # latest H1/H4 setup raw
    ix = {k: i for i, k in enumerate(raw.setup_head)}
    for tf in SETUP_TFS:
        rows = [r for r in raw.setups if r[ix["tf"]] == tf and route.pt(r[ix["ready_at"]]) <= T]
        if rows:
            r = sorted(rows, key=lambda r: route.pt(r[ix["ready_at"]]))[-1]
            L.append(f"latest {tf} setup (ready_at <= T): {';'.join(r)}")
            L.append(f"    script state at T = {f[tf.lower() + '_411_last_state']}, age_h={f[tf.lower() + '_411_last_age_h']:.2f}")
    # path raw
    fill, atr = f["fill_proxy"], f["atr_prev"]
    lim = fill + side * PATH_R * atr
    opp = []
    for zd in vis:
        inb = (zd["top"] > fill and zd["bottom"] <= lim) if side > 0 else (zd["bottom"] < fill and zd["top"] >= lim)
        if not inb:
            continue
        role, _, fresh, _ = raw.state(zd["zid"], zd["role0"], T)
        if role == -side:
            opp.append((zd["zid"], fresh, max(0.0, (zd["bottom"] - fill) if side > 0 else (fill - zd["top"])) / atr))
    L.append(f"path ({fill:.3f} -> {lim:.3f}): opposite-role zones raw={len(opp)} script={f['path_opp_n']}; nearest raw="
             f"{min((o[2] for o in opp), default=float('nan')):.4f} script={f['path_opp_near_R']:.4f}" if opp else
             f"path ({fill:.3f} -> {lim:.3f}): opposite-role zones raw=0 script={f['path_opp_n']}")
    for o in opp[:6]:
        L.append(f"    {o[0]} fresh={o[1]} dist_R={o[2]:.4f}")
    L.append("```")
    L.append("")
    return L


def spot_need(c: dict, raw: Raw, f: dict) -> set:
    T, B, side = c["T"], c["B"], c["side"]
    fill, atr = f["fill_proxy"], f["atr_prev"]
    lim = fill + side * PATH_R * atr
    need = set()
    for zd in raw.visible(T):
        pad = 0.08 * zd["atr"]
        if (zd["bottom"] - pad <= B <= zd["top"] + pad) or abs(B - zd["level"]) <= pad:
            need.add(zd["zid"])
        if (zd["top"] > fill and zd["bottom"] <= lim) if side > 0 else (zd["bottom"] < fill and zd["top"] >= lim):
            need.add(zd["zid"])
    return need


# ---------------------------------------------------------------- main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--limit", type=int, default=0, help="debug: only the first N candidates")
    ap.add_argument("--trunc-sample", type=int, default=300, help="candidates re-run on truncate(data, T)")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    a.out.mkdir(parents=True, exist_ok=True)
    t_start = _time.time()
    logs: list[str] = []

    def log(msg):
        print(msg, flush=True)
        logs.append(msg)

    d = load_data(log=log)
    t_load = _time.time() - t_start
    vlines = [check_atr_vs_zones(d), check_setup_final(d)]
    for v in vlines:
        log(v)
    cands = d.cands[:a.limit] if a.limit else d.cands
    chk = {"replay_mismatch": 0, "replay_mismatch_round": 0, "replay_zones": 0}
    rows, feats = [], {}
    t0 = _time.time()
    for n, c in enumerate(cands):
        f = features_for(c, d, chk)
        lab = labels_for(c, d)
        feats[c["setup_id"]] = f
        row = {"setup_id": c["setup_id"], "tf": c["tf"], "side": c["side_s"], "T": route.ft(c["T"]),
               "year": c["year"], "core_cb": c["core_cb"], "grade_cb": c["grade_cb"]}
        row.update(f)
        row.update(lab)
        rows.append(row)
        if (n + 1) % 1000 == 0:
            log(f"  {n + 1} candidates ({_time.time() - t0:.1f}s)")
    t_feat = _time.time() - t0
    log(f"features + labels: {len(rows)} rows ({t_feat:.1f}s); replay vs events: {chk['replay_mismatch']} mismatching "
        f"zone-states of {chk['replay_zones']} ({chk['replay_mismatch_round']} are CLUSTER zones with a close/high/low "
        f"within 0.0006 of the 3-decimal printed level/edge)")
    # cross-check vs route
    xc = {}
    for k in ("struct", "struct_fresh", "rare_fresh", "higher", "n_zones"):
        xc[k] = sum(1 for c in cands if feats[c["setup_id"]][k] == c["route_" + k])
    xc["atr_prev"] = sum(1 for c in cands if abs(feats[c["setup_id"]]["atr_prev"] - c["route_atr_prev"]) <= 1e-6)
    xc["grade_cb"] = sum(1 for c in cands if int(feats[c["setup_id"]]["struct_fresh"] and feats[c["setup_id"]]["rare_fresh"]
                                                 and feats[c["setup_id"]]["higher"]) == c["grade_cb"])
    log("cross-check vs candidates.csv (match count / rows): " + ", ".join(f"{k}={v}/{len(cands)}" for k, v in xc.items()))
    for k in ("struct", "struct_fresh", "rare_fresh", "higher", "n_zones", "atr_prev", "grade_cb"):
        assert xc[k] == len(cands), (k, xc[k])
    # truncation invariance
    rnd = random.Random(38)
    samp = rnd.sample(cands, min(a.trunc_sample, len(cands)))
    t0 = _time.time()
    tbad = []
    for c in samp:
        dT = truncate(d, c["T"])
        f2 = features_for(c, dT)
        diff = [k for k in FEAT_COLS if not same_val(feats[c["setup_id"]][k], f2[k])]
        if diff:
            tbad.append(f"{c['setup_id']}: " + ", ".join(f"{k} full={feats[c['setup_id']][k]!r} trunc={f2[k]!r}" for k in diff[:6]))
    t_trunc = _time.time() - t0
    log(f"truncate(data, T) invariance: {len(samp)} candidates (seed 38), {len(tbad)} with any different feature "
        f"({t_trunc:.1f}s, {t_trunc / max(len(samp), 1):.3f}s each)")
    for x in tbad[:10]:
        log("  " + x)
    # write CSV
    with open(a.out / "feat_htf.csv", "w", encoding="utf-8", newline="") as fo:
        w = csv.writer(fo, delimiter=";")
        w.writerow(COLS)
        for r in rows:
            w.writerow([fmt(r.get(k)) for k in COLS])
    log(f"feat_htf.csv written: {len(rows)} rows x {len(COLS)} columns")
    # spot checks
    pick = []
    core_buy = [c for c in cands if c["core_cb"] and c["side"] > 0 and feats[c["setup_id"]]["ss_flips_min"] == feats[c["setup_id"]]["ss_flips_min"]]
    core_sell = [c for c in cands if c["core_cb"] and c["side"] < 0]
    gapdiff = [c for c in cands if feats[c["setup_id"]]["gap_fresh_band"] != feats[c["setup_id"]]["gap_fresh_line"]]
    for grp in (core_buy, core_sell, gapdiff):
        if grp:
            pick.append(rnd.choice(grp))
    raw = Raw(EXPORT, COMMON)
    need = set()
    for c in pick:
        need |= spot_need(c, raw, feats[c["setup_id"]])
    raw.load_events(need)
    spot = []
    for c in pick:
        spot += spot_check(c, d, feats[c["setup_id"]], raw)
    # coverage per year (no outcome analysis here)
    cov = coverage(rows, cands)
    runtime = _time.time() - t_start
    mem = peak_mem_mb()
    log(f"runtime total {runtime:.1f}s (load {t_load:.1f}s, features {t_feat:.1f}s); peak working set "
        + (f"{mem:.0f} MB" if mem else "n/a"))
    stats = {"rows": len(rows), "cols": len(COLS), "runtime": runtime, "t_load": t_load, "t_feat": t_feat, "mem": mem,
             "xc": xc, "replay": chk, "trunc_n": len(samp), "trunc_bad": len(tbad), "trunc_s": t_trunc,
             "vlines": vlines, "n_events": len(d.ev.z), "n_zones": len(d.z.zid)}
    (a.out / "feat_htf_definitions.md").write_text(definitions_md(stats, cov, spot), encoding="utf-8")
    (a.out / "feat_htf_run_log.txt").write_text("\n".join(logs) + "\n", encoding="utf-8")
    log("definitions written")
    return 0


def coverage(rows: list[dict], cands: list[dict]) -> list[str]:
    """Share non-empty and mean per year for numeric features (descriptive only, no outcome)."""
    years = (2023, 2024, 2025, 2026)
    L = ["| cột | " + " | ".join(f"{y} có/TB" for y in years) + " |", "|---|" + "---|" * len(years)]
    for k in FEAT_COLS:
        cells = []
        for y in years:
            vals = [r[k] for r in rows if r["year"] == y]
            num = [float(v) for v in vals if isinstance(v, (int, float, np.integer, np.floating)) and not
                   (isinstance(v, float) and math.isnan(v))]
            if num:
                cells.append(f"{100 * len(num) / len(vals):.0f}% / {sum(num) / len(num):.3f}")
            else:
                txt = [v for v in vals if isinstance(v, str) and v]
                top = max(set(txt), key=txt.count) if txt else ""
                cells.append(f"{100 * len(txt) / max(len(vals), 1):.0f}% / {top}")
        L.append(f"| {k} | " + " | ".join(cells) + " |")
    return L


def definitions_md(st: dict, cov: list[str], spot: list[str]) -> str:
    xc = ", ".join(f"{k} {v}/{st['rows']}" for k, v in st["xc"].items())
    mem = f"{st['mem']:.0f} MB" if st["mem"] else "không đo được"
    head = f"""# feat_htf.csv — bảng đặc trưng causal #2 (vùng khớp, Fresh thật, cốt truyện HTF, 411 HTF, cản trên đường đi)

Script: `scripts/research-r411-causal-v2-r38-features-htf.py`. Kết quả: `local/r411-causal-v2-r38/feat_htf.csv`.
Mỗi dòng là một ứng viên M15 của `local/r411-causal-v2-route/run2/candidates.csv` ({st['rows']} dòng, {st['cols']} cột).
Dấu `;`. Ô trống = không có giá trị (NaN). Số thực 6 chữ số lẻ. Giờ `YYYY.MM.DD HH:MM:SS` giờ máy chủ (UTC+0).

Đây là bảng đo, không phải luật vào lệnh. Không có phân tích kết quả lệnh trong file này (0 nhóm kết quả được so).

## 1. Quy ước thời gian (causal)

- T = giờ MỞ phút M1 vào lệnh (cột `T` của candidates.csv).
- Nến mọi khung (M1, M5 dựng từ M1, M15, M30, H1, H4, D1) chỉ dùng khi `giờ mở + chu kỳ <= T` (nến đã đóng).
- Vùng thấy được khi `known_at <= T`. Cụm: chỉ phiên bản mới nhất có `known_at <= T`.
- Sự kiện vùng (`zone_events.csv`) dùng khi `time <= T`; `time` là giờ ĐÓNG nến gây sự kiện (đã kiểm: lần phát lại từ nến cho cùng giờ đổi vai).
- Pivot (`pivots.csv`) dùng khi `known_at <= T`.
- Setup H1/H4 (`setups.csv`): dùng khi `ready_at <= T`. Mỗi sự kiện của setup biết lúc: giờ M1 + 60 giây nếu có cột `_m1`, nếu không thì giờ mở nến khung + chu kỳ; không sớm hơn `ready_at`. Không dùng cột `state` cuối cùng của file.
- Cột bắt đầu bằng `post_` là kết quả sau T, chỉ để làm nhãn.
- Kiểm bằng code: hàm `truncate(data, T)` cắt mọi mảng về phần biết tại T; `features_for` trên dữ liệu cắt cho kết quả giống hệt dữ liệu đầy đủ (mục 4).

## 2. Nguồn dữ liệu

- Export detector MQL `m1_parity_v4`: zones.csv, zone_events.csv (đọc một lần, giữ TOUCH_FIRST và FLIP của {st['n_zones']} vùng thuộc tập route = {st['n_events']} dòng), setups.csv, pivots.csv.
- Nến M1 Bid (2 file BotVang), M5 dựng từ M1 (hàm route `build_m5`), nến HTF `candles_XAUUSDm_<TF>.csv` bỏ dòng cuối.
- Tập vùng = tập của route: SWING/CLUSTER mọi độ mạnh + CLASSIC/GAP/DOJI có strength >= 0,70; khung M30, H1, H4, D1.
- ATR khung HTF = công thức SPEC 43.2 (giống `R411Series.mqh`, ATR[14] = ATR[13]). ATR5 = công thức route.

## 3. Danh sách cột

Ký hiệu: `side` = +1 BUY, −1 SELL. "Cùng vai" = vai của vùng tại T trùng hướng lệnh (BUY ↔ SUP, SELL ↔ RES). "al" = cùng hướng lệnh (+1), ngược (−1), trung tính (0).

### 3.1 Khóa
| cột | ý nghĩa | biết lúc |
|---|---|---|
| setup_id, tf, side, T, year | từ candidates.csv | T |
| core_cb | 1 = thuộc lõi M15 1.067 lệnh của route | T (cổng + lọc trùng chỉ dùng dữ liệu trước T) |
| grade_cb | struct_fresh và rare_fresh và higher (route) | T |

### 3.2 Đối chiếu route
| cột | công thức | dữ liệu | biết lúc |
|---|---|---|---|
| route_struct, route_struct_fresh, route_rare_fresh, route_higher, route_n_zones | chép từ candidates.csv | route | T |
| struct, struct_fresh, rare_fresh, higher, n_zones | tính lại bằng `route.Zones.price_match` + quy ước vai/Fresh của route | zones + events | T |
| atr_prev | ATR5 của nến M5 cuối đã đóng (= atr_prev route) | M1→M5 | T |
| sp_prev | spread_price của nến M1 cuối đã đóng (phút trước T) | M1 | T |
| fill_proxy | BUY: B + sp_prev; SELL: B. Dùng spread phút trước vì spread của phút T chỉ biết khi phút đóng | M1 | T |
| chk_replay_ok | 1 nếu phát lại vòng đời từ nến (SPEC 43.7) cho đúng vai, số lần đổi vai, giờ đổi vai cuối và Fresh như zone_events cho mọi vùng khớp. 0 chỉ là cờ kiểm tra; mọi cột vẫn lấy vai/kỳ/giờ đổi vai từ zone_events | nến khung vùng + events | T |

### 3.3 Nhóm 1 — vùng khớp B (pad 0,08 × atr vùng, khung M30/H1/H4/D1)
| cột | công thức | trang PDF |
|---|---|---|
| ss_n, op_n | số vùng khớp cùng vai / ngược vai | Rare tr.3-6 |
| ss_struct/classic/gap/doji, op_… | đếm theo nhóm họ (struct = SWING+CLUSTER) | Rare tr.1-9 |
| ss_m30/h1/h4/d1, op_… | đếm theo khung vùng | 411 tr.14 (MTF) |
| ss_fresh_n, op_fresh_n | số vùng còn Fresh (chưa TOUCH_FIRST trong kỳ hiện tại) | 411 tr.5 |
| ss_flips_min / ss_flips_max | ít nhất / nhiều nhất số lần đổi vai trước T (= số kỳ) của vùng cùng vai | Rare tr.7 |
| ss_since_flip_min_m | số phút từ lần đổi vai cuối gần nhất (vùng chưa đổi vai thì bỏ qua) | Rare tr.4 |
| ss_never_touched_any/_struct/_rare | có vùng cùng vai ở kỳ 0 và chưa từng TOUCH_FIRST tới T ("Fresh thật") | 411 tr.5, Rare tr.4 |
| ss_touch_epoch_min | ít nhất số nến khung vùng (đã đóng) chạm dải trong kỳ hiện tại; 0 ⇔ Fresh | 43.7 |
| ss_touch_total_min | ít nhất số nến đã đóng chạm dải từ known_at | 411 tr.14 |
| ss_touch_no_min | lần chạm thứ mấy tại T = số đợt chạm (chuỗi nến chạm liền nhau tính 1) + 1 nếu nến đã đóng cuối không chạm | 411 tr.14 |
| ss_le3_any/_struct/_rare | có vùng cùng vai mà touch_no <= 3 ("tối đa 3 lần chạm"), đếm từ known_at | 411 tr.14 |
| ss_touch_no_ep_min, ss_le3_ep_any | như trên nhưng chỉ đếm trong kỳ hiện tại (sau lần đổi vai cuối, vì vùng đổi vai được coi là mới — Rare tr.4) | 411 tr.14, Rare tr.4 |
| ss_lastflip_body | vùng cùng vai đổi vai gần nhất: nến gây đổi vai có THÂN phủ trọn dải vùng (lên: min(o,c) <= bottom và max(o,c) >= top; xuống đối xứng) | Rare tr.5 |
| ss_lastflip_mom | nến đó có thân >= 0,60 × ATR khung (ATR tại chính nến đó) | Rare tr.7, tr.21 |
| ss_flip_body_n, ss_flip_mom_n | số vùng cùng vai có lần đổi vai cuối do thân / nến động lực | Rare tr.5 |

Ghi chú: một nến nằm trong dải nhiều nến liền nhau được đếm mỗi nến một lần ở `touch_*`; `touch_no` gộp chúng thành một đợt.

### 3.4 Nhóm 2 — GAP chạm theo đường (biến thể chủ bot yêu cầu)
| cột | công thức |
|---|---|
| gap_fresh_band | có vùng GAP cùng vai còn Fresh theo dải UL–LL (detector) |
| gap_fresh_line | có vùng GAP cùng vai chưa có nến đã đóng nào cắt ĐƯỜNG level (h >= level và l <= level) từ đầu kỳ hiện tại. Hết hiệu lực và đổi vai giữ như detector (SUP: đóng < LL; RES: đóng > UL) |
| rare_fresh_line | rare_fresh tính lại với Fresh của GAP theo đường (CLASSIC/DOJI giữ nguyên) |
| higher_line | higher tính lại với Fresh theo đường |
| grade_cb_line | struct_fresh và rare_fresh_line và higher_line |
Nguồn: Rare tr.8-9 (đường nối thân là FRESH), SPEC 43.12 mục 9.

### 3.5 Nhóm 3 — cốt truyện HTF từ nến đã đóng (h1_, h4_, d1_)
| cột | công thức | trang PDF |
|---|---|---|
| X_last_dir_al | màu nến đã đóng cuối × side (0 nếu c = o) | Rare tr.11 |
| X_last_body_atr | abs(c − o) / ATR của nến đó | Rare tr.7 |
| X_mom_al, X_mom_age | nến động lực gần nhất (thân >= 0,60 ATR) trong 20 nến đã đóng cuối: hướng × side; tuổi tính bằng nến (0 = nến cuối). Không có → al = 0, age trống | Rare tr.7, tr.10 |
| X_trend, X_trend_al | pivot(3) của khung X trong pivots.csv đã biết: 2 đỉnh cuối và 2 đáy cuối. Đỉnh và đáy đều cao lên = UP, đều thấp xuống = DOWN, còn lại MIXED | 411 tr.14 (theo hướng HTF) |
| X_flipnet10, X_flipnet10_al | 10 sự kiện FLIP cuối (time <= T) của các vùng khung X (tập route, bỏ GAP khoảng trống thật vì đổi vai liên tục — SPEC 43.12 mục 11): số lần sang SUP − số lần sang RES; al = dấu × side | Rare tr.7 (SBR/RBS) |
| X_lastflip_al, X_lastflip_age_h | vai mới của FLIP cuối × side; số giờ từ đó | Rare tr.7 |

### 3.6 Nhóm 4 — setup 411 khung H1/H4
Trạng thái tại T tính lại từ giờ sự kiện (không dùng cột `state`): AMBIGUOUS nếu max(ready_at, ambiguous_at) <= T hoặc order_flag ≠ 0; USED nếu chạm đã biết; EXPIRED nếu nến ready+900 đã đóng; FRESH nếu fresh_at <= T; BREAK1 nếu phá B đã biết; còn lại SHAPE. Thêm bước thời gian thực: setup FRESH mà có nến M1 đã đóng sau fresh_at chạm B (BUY low <= B, SELL high >= B) → USED.
| cột | công thức | trang PDF |
|---|---|---|
| atr_h1 | ATR của nến H1 đã đóng cuối | |
| h1_411_last_al / h4_… | setup có ready_at mới nhất <= T: hướng × side | 411 tr.4-5 |
| h1_411_last_state / h4_… | trạng thái tại T của setup đó | 411 tr.4-5 |
| h1_411_last_age_h / h4_… | số giờ từ ready_at | |
| h1_411_fresh_same/opp, h4_… | số setup cùng/ngược hướng đang FRESH tại T | 411 tr.5 |
| htf411_same_near, _dist | có setup H1/H4 cùng hướng đang FRESH mà abs(B_htf − B) <= 1,0 × atr_h1; khoảng cách nhỏ nhất theo atr_h1 | Rare tr.11 (HTF → LTF) |
| htf411_opp_near, _dist | như trên cho setup ngược hướng | |

### 3.7 Nhóm 5 — vùng ngược vai trên đường đi (cản, GAP nội bộ)
Đường đi: BUY (fill_proxy, fill_proxy + 2 × atr_prev]; SELL [fill_proxy − 2 × atr_prev, fill_proxy).
| cột | công thức | trang PDF |
|---|---|---|
| path_opp_n, path_opp_m30/h1/h4/d1 | số vùng thấy được tại T, vai ngược lệnh, dải [bottom, top] cắt đường đi | Rare tr.14, 411 tr.15 |
| path_opp_fresh | trong đó còn Fresh | |
| path_opp_gap | trong đó là GAP (GAP nội bộ) | Rare tr.14, tr.21 |
| path_opp_near_R, path_opp_near_tf | khoảng cách gần nhất từ fill_proxy tới mép dải (0 nếu dải chứa fill), chia atr_prev; khung của vùng đó | |
| path_m15_n, path_m15_near_R | pivot(3) M15 (pivots.csv, known_at <= T, nằm trong 120 nến M15 đã đóng cuối) trên đường đi, chưa bị nến M15 đã đóng nào đóng vượt qua: số lượng và khoảng cách gần nhất (R) | 411 tr.15 (cản ở khung thấp hơn 1 cấp) |

### 3.8 Nhóm 6 — GAP ẩn (Rare tr.21)
| cột | công thức |
|---|---|
| hidden_gap_n | số vùng GAP M30/H1 khớp B mà hai nến nguồn [origin, known_at) nằm trọn trong một nến H4 đã đóng, nến H4 đó là nến động lực (thân >= 0,60 ATR H4) cùng hướng GAP và khi đóng đã làm một vùng H4 đổi vai sang cùng hướng (FLIP có time = giờ đóng nến H4) |
| hidden_gap_same / hidden_gap_opp | trong đó vai tại T cùng / ngược hướng lệnh |

### 3.9 Nhãn (sau T)
| cột | công thức |
|---|---|
| post_result_R, post_exit_kind, post_mfe_R, post_mae_R, post_through | chép từ candidates.csv (benchmark route: khớp B, dừng lỗ 1 ATR5, chốt lời 2R, 240 phút) |
| post_m15_close_through | nến M15 chứa T đóng qua B ngược lệnh (BUY c < B) |
| post_h1_close_through | nến H1 chứa T đóng qua B ngược lệnh |
| post_ss_flip_4h | có vùng khớp cùng vai bị đổi vai (FLIP) trong (T, T + 4 giờ] |

## 4. Kiểm tra đã chạy

- Đối chiếu với candidates.csv (số dòng khớp): {xc}.
- Phát lại vòng đời vùng từ nến so với zone_events: {st['replay']['replay_mismatch']} trạng thái lệch trên {st['replay']['replay_zones']} lượt vùng khớp; {st['replay']['replay_mismatch_round']} ca là vùng CLUSTER có giá đóng/đỉnh/đáy cách mức in 3 số lẻ không quá 0,0006 (detector so với trung bình chưa làm tròn nên đổi vai, bản phát lại dùng số đã làm tròn thì không). Vì vậy vai, kỳ, giờ đổi vai và Fresh luôn lấy từ zone_events; bản phát lại chỉ dùng để kiểm và để đếm chạm theo đường của GAP (GAP dùng UL/LL/level là giá gốc, không làm tròn).
- `truncate(data, T)`: {st['trunc_n']} ứng viên ngẫu nhiên (seed 38), {st['trunc_bad']} ứng viên có đặc trưng khác ({st['trunc_s']:.1f} giây).
- {st['vlines'][0]}.
- {st['vlines'][1]}.
- Thời gian chạy: {st['runtime']:.0f} giây (nạp {st['t_load']:.0f} giây, đặc trưng {st['t_feat']:.0f} giây). Bộ nhớ đỉnh: {mem}.

## 5. Giới hạn

- Tập vùng giới hạn theo route (rare strength >= 0,70). Vùng rare yếu không vào đếm.
- `touch_*` đếm theo nến khung vùng đã đóng; nến khung vùng đang chạy tại T không được tính (giống CB của route).
- Định nghĩa "phá bằng thân", "lần chạm thứ mấy", "xu hướng từ 2 pivot", cửa sổ 20 nến, 10 FLIP, 120 nến M15, 2R, 1 ATR H1 là lựa chọn nghiên cứu, chưa phải luật. PDF không cho số.
- Nhóm 6 (GAP ẩn) chỉ xét GAP thuộc tập route và vùng H4 thuộc tập route. Đo trên toàn bộ nến H4: 27,8% là nến động lực và 25,5% vừa là nến động lực vừa làm một vùng H4 đổi vai cùng hướng (bỏ GAP khoảng trống thật thì vẫn 25,5%). Tức là điều kiện "phá một vùng H4" gần như luôn đúng khi có nến động lực, vì vùng H4 rất dày; cột này chủ yếu đo "GAP nằm trong nến động lực H4 cùng hướng".

## 6. Phân bố cột theo năm (tỷ lệ có giá trị / trung bình; cột chữ: giá trị hay gặp nhất). Không có kết quả lệnh.

"""
    return head + "\n".join(cov) + "\n\n## Phụ lục — kiểm tay 3 ứng viên (dữ liệu thô từ file CSV, vòng lặp đơn giản)\n\n" + "\n".join(spot) + "\n"


if __name__ == "__main__":
    sys.exit(main())
