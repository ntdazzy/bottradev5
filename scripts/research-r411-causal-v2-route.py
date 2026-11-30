#!/usr/bin/env python3
"""R411 causal-v2 route: re-test of the M15 core with a fully causal pipeline.

SPEC R411 sections 8, 9, 12, 13, 14, 31, 35, 43; audit doc 36. Offline research only, never sends orders.
Rule: every datum used for a decision at time T has known_at <= T.
  - T = open time of the entry M1 bar m (touch minute of B).
  - zones: known_at <= T; cluster lineage -> latest version with known_at <= T; role/fresh from
    zone_events with time (= close of the zone-TF bar) <= T.  Variant PT adds touches from M1 bars of
    the running zone-TF bar that closed by T (never flips roles).
  - ATR / burst / approach use M5 bars that closed by T (ATR5[i-1]); open5[i] is known at its open.
  - roadblock uses H1/H4/D1 bars with close <= T.
  - through of a kept setup enters the risk window only after its M5 bar i closed.
The benchmark outcome (fill at B, SL/TP = 1R/2R, ATR5[i-1]) is a research measure, not a TP rule.

Usage:
  python -B scripts/research-r411-causal-v2-route.py [--export DIR] [--out DIR] [--common DIR]
         [--ref-sample N] [--seed S] [--examples "SETUP_ID|..."]  (examples separated by ' ;; ')
"""
from __future__ import annotations

import argparse
import calendar
import csv
import math
import os
import random
import sys
import time as _time
from bisect import bisect_left, bisect_right
from collections import deque
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
COMMON = Path(os.environ.get("APPDATA", "")) / "MetaQuotes" / "Terminal" / "Common" / "Files"
DEFAULT_EXPORT = COMMON / "R411" / "m1_parity_v3"
DEFAULT_OUT = ROOT / "local" / "r411-causal-v2-route" / "run1"
M1_FILES = ("bars_XAUUSDm_M1_20230102.csv", "bars_XAUUSDm_M1_20260105.csv")
PERIOD = {"M1": 60, "M5": 300, "M15": 900, "M30": 1800, "H1": 3600, "H4": 14400, "D1": 86400}
CAND_TFS = ("M15", "M30", "H1")
ZONE_TFS = {"M15": ("M30", "H1", "H4", "D1"), "M30": ("M30", "H1", "H4", "D1"), "H1": ("H1", "H4", "D1")}
ALL_ZONE_TFS = ("M30", "H1", "H4", "D1")
HIGHER_TFS = ("H4", "D1")
ROAD_TFS = ("H1", "H4", "D1")
STRUCT_FAM = ("SWING_HIGH", "SWING_LOW", "CLUSTER_HIGH", "CLUSTER_LOW")
RARE_FAM = ("CLASSIC_V", "CLASSIC_A", "GAP_BULL", "GAP_BEAR", "DOJI_BULL", "DOJI_BEAR")
RARE_MIN_STRENGTH = 0.70
PAD_ATR = 0.08
BURST_MIN = 0.90
BURST_WARMUP = 300          # need i-1 >= 300
DEDUP_S = 3600
TIMEOUT_S = 240 * 60
ROAD_LOOK = 120
PIV_N = 3
RG_WINDOW, RG_MIN = 20, 10
YEARS = (2023, 2024, 2025, 2026)
GATES = ("grade", "approach", "burst", "roadblock", "dedup")


# ---------------------------------------------------------------- time helpers
_DAY: dict[str, int] = {}


def pt(s: str) -> int:
    """'YYYY.MM.DD HH:MM:SS' (server time) -> epoch seconds."""
    d = _DAY.get(s[:10])
    if d is None:
        d = calendar.timegm((int(s[0:4]), int(s[5:7]), int(s[8:10]), 0, 0, 0))
        _DAY[s[:10]] = d
    return d + int(s[11:13]) * 3600 + int(s[14:16]) * 60 + int(s[17:19])


def ft(t) -> str:
    if t is None:
        return ""
    return _time.strftime("%Y.%m.%d %H:%M:%S", _time.gmtime(int(t)))


def year_of(t: int) -> int:
    return _time.gmtime(int(t)).tm_year


# ---------------------------------------------------------------- data
class Bars:
    def __init__(self, tf, t, o, h, l, c, sp=None):
        self.tf, self.period = tf, PERIOD[tf]
        self.t, self.o, self.h, self.l, self.c, self.sp = t, o, h, l, c, sp
        self.ct = t + self.period          # close time = known_at
        self.n = len(t)


def _read(path: Path):
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        head = f.readline().strip().split(";")
        rows = [ln.split(";") for ln in f.read().splitlines() if ln.strip()]
    return head, rows


def _epoch_arr(strs) -> np.ndarray:
    iso = [s[0:4] + "-" + s[5:7] + "-" + s[8:10] + "T" + s[11:19] for s in strs]
    return np.array(iso, dtype="datetime64[s]").astype(np.int64)


def load_m1(common: Path) -> Bars:
    parts = []
    for name in M1_FILES:
        head, rows = _read(common / "BotVang" / name)
        ix = {k: i for i, k in enumerate(head)}
        cols = list(zip(*rows))
        del rows
        t = _epoch_arr(cols[ix["time"]])
        arr = [np.array(cols[ix[k]], dtype=np.float64) for k in ("open", "high", "low", "close", "spread_price")]
        del cols
        parts.append([t] + arr)
    t = np.concatenate([p[0] for p in parts])
    order = np.argsort(t, kind="stable")
    ts = t[order]
    keep = np.r_[True, ts[1:] != ts[:-1]]           # join by time, drop duplicate times (keep first file)
    sel = order[keep]
    cat = [np.concatenate([p[k] for p in parts])[sel] for k in range(1, 6)]
    m1 = Bars("M1", t[sel], *cat[:4], sp=cat[4])
    assert np.all(m1.t % 60 == 0) and np.all(np.diff(m1.t) > 0)
    return m1


def research_atr(h, l, c) -> np.ndarray:
    """Research ATR: TR[0]=h-l; i<14 mean(TR[0..i]); else (ATR[i-1]*13+TR[i])/14."""
    hl, hh, ll, cc = (h - l).tolist(), h.tolist(), l.tolist(), c.tolist()
    out = [0.0] * len(hl)
    s = prev = 0.0
    for i in range(len(hl)):
        tr = hl[i] if i == 0 else max(hl[i], abs(hh[i] - cc[i - 1]), abs(ll[i] - cc[i - 1]))
        if i < 14:
            s += tr
            prev = s / (i + 1)
        else:
            prev = (prev * 13 + tr) / 14
        out[i] = prev
    return np.array(out)


def build_m5(m1: Bars) -> Bars:
    b = m1.t - m1.t % 300
    starts = np.flatnonzero(np.r_[True, b[1:] != b[:-1]])
    ends = np.r_[starts[1:], m1.n]
    m5 = Bars("M5", b[starts], m1.o[starts], np.maximum.reduceat(m1.h, starts),
              np.minimum.reduceat(m1.l, starts), m1.c[ends - 1])
    m5.atr = research_atr(m5.h, m5.l, m5.c)
    return m5


def load_htf(common: Path, tf: str) -> Bars:
    head, rows = _read(common / "R411" / f"candles_XAUUSDm_{tf}.csv")
    rows = rows[:-1]                                      # last row = forming bar
    ix = {k: i for i, k in enumerate(head)}
    cols = list(zip(*rows))
    s = Bars(tf, _epoch_arr(cols[ix["time"]]), *[np.array(cols[ix[k]], dtype=np.float64)
                                                  for k in ("open", "high", "low", "close")])
    set_pivots(s)
    return s


def set_pivots(s: Bars) -> None:
    """pivot(3) flags over the whole array; a pivot p is only used when bar p+3 has closed (checked by caller)."""
    n, h, l = s.n, s.h, s.l
    ph = np.zeros(n, bool)
    pl = np.zeros(n, bool)
    if n > 2 * PIV_N:
        core = slice(PIV_N, n - PIV_N)
        ph[core] = True
        pl[core] = True
        for k in range(1, PIV_N + 1):
            ph[core] &= (h[PIV_N:n - PIV_N] >= h[PIV_N - k:n - PIV_N - k]) & (h[PIV_N:n - PIV_N] > h[PIV_N + k:n - PIV_N + k])
            pl[core] &= (l[PIV_N:n - PIV_N] <= l[PIV_N - k:n - PIV_N - k]) & (l[PIV_N:n - PIV_N] < l[PIV_N + k:n - PIV_N + k])
    s.ph_idx, s.pl_idx = np.flatnonzero(ph), np.flatnonzero(pl)


def load_setups(export: Path, info: dict) -> list[dict]:
    head, rows = _read(export / "setups.csv")
    ix = {k: i for i, k in enumerate(head)}
    out = []
    excl = {}
    for r in rows:
        r = [x.strip() for x in r]
        tf = r[ix["tf"]]
        if tf not in CAND_TFS:
            continue
        if r[ix["state"]] != "USED":
            continue
        if r[ix["order_flag"]] != "0" or r[ix["ambiguous_reason"]] != "":
            excl[tf] = excl.get(tf, 0) + 1
            continue
        g = lambda k: r[ix[k]]
        out.append({
            "setup_id": g("setup_id"), "tf": tf, "side_s": g("side"), "side": 1 if g("side") == "BUY" else -1,
            "A": float(g("A")), "B": float(g("B")), "ready_at": pt(g("ready_at")),
            "fresh_at": pt(g("fresh_at")) if g("fresh_at") else None,
            "touch_bar": pt(g("touch_bar")), "touch_m1": pt(g("touch_m1")) if g("touch_m1") else None,
        })
    info["setups_used_excluded_flag_or_ambiguous"] = excl
    return out


class Zones:
    """Zones that can matter: structural SWING_/CLUSTER_ (any strength) + rare with strength >= 0.70,
    on M30/H1/H4/D1. superseded_at = known_at of the next version of the same cluster lineage."""

    def __init__(self, export: Path):
        head, rows = _read(export / "zones.csv")
        ix = {k: i for i, k in enumerate(head)}
        keep = []
        for r in rows:
            r = [x.strip() for x in r]
            tf, fam = r[ix["tf"]], r[ix["family"]]
            if tf not in ALL_ZONE_TFS:
                continue
            if fam in STRUCT_FAM or (fam in RARE_FAM and float(r[ix["strength"]]) >= RARE_MIN_STRENGTH):
                keep.append(r)
        n = len(keep)
        g = lambda k: [r[ix[k]] for r in keep]
        self.n = n
        self.zid = g("zone_id")
        self.tf = g("tf")
        self.fam = g("family")
        self.tf_arr = np.array(self.tf)
        self.is_struct = np.array([f in STRUCT_FAM for f in self.fam])
        self.role0 = np.array([1 if x == "SUP" else -1 for x in g("role0")], dtype=np.int8)
        self.bottom = np.array(g("bottom"), dtype=np.float64)
        self.top = np.array(g("top"), dtype=np.float64)
        self.level = np.array(g("level"), dtype=np.float64)
        self.atr = np.array(g("atr"), dtype=np.float64)
        self.strength = np.array(g("strength"), dtype=np.float64)
        self.known = np.array([pt(x) for x in g("known_at")], dtype=np.int64)
        self.version = np.array([int(x) for x in g("version")], dtype=np.int64)
        self.pad = PAD_ATR * self.atr
        self.lo = self.bottom - self.pad
        self.hi = self.top + self.pad
        sup = np.full(n, np.iinfo(np.int64).max, dtype=np.int64)
        lineage: dict[str, list[int]] = {}
        for k, z in enumerate(self.zid):
            if self.fam[k].startswith("CLUSTER_"):
                lineage.setdefault(z.rsplit("|", 1)[0], []).append(k)
        for ks in lineage.values():
            ks.sort(key=lambda k: self.version[k])
            for a, b in zip(ks, ks[1:]):
                assert self.version[b] == self.version[a] + 1 and self.known[b] > self.known[a]
                sup[a] = self.known[b]
        self.sup = sup
        self.tfmask = {ctf: np.isin(self.tf_arr, ZONE_TFS[ctf]) for ctf in CAND_TFS}
        self.index = {z: k for k, z in enumerate(self.zid)}

    def price_match(self, ctf: str, T: int, B: float) -> np.ndarray:
        m = self.tfmask[ctf] & (self.known <= T) & (T < self.sup) & \
            (((self.lo <= B) & (B <= self.hi)) | (np.abs(B - self.level) <= self.pad))
        return np.flatnonzero(m)


def load_events(export: Path, need: set[str], zones: Zones) -> dict[int, tuple]:
    """Stream zone_events.csv; keep FLIP / TOUCH_FIRST of needed zones only."""
    ev: dict[int, tuple] = {}
    with open(export / "zone_events.csv", "r", encoding="utf-8-sig", newline="", buffering=1 << 24) as f:
        head = f.readline().strip().split(";")
        assert head == ["zone_id", "time", "event", "epoch", "role", "state"], head
        for line in f:
            k = line.find(";")
            zid = line[:k]
            if zid not in need:
                continue
            p = line.rstrip("\r\n").split(";")
            zi = zones.index[zid]
            rec = ev.get(zi)
            if rec is None:
                rec = ev[zi] = ([], [], [], {})
            t, e, epoch = pt(p[1]), p[2], int(p[3])
            if e == "FLIP":
                assert not rec[0] or t >= rec[0][-1]
                rec[0].append(t)
                rec[1].append(epoch)
                rec[2].append(1 if p[4] == "SUP" else -1)
            elif e == "TOUCH_FIRST":
                assert epoch not in rec[3], (zid, epoch)
                rec[3][epoch] = t
    return ev


# ---------------------------------------------------------------- route engine
class Route:
    def __init__(self, common: Path, export: Path, log):
        self.log = log
        t0 = _time.time()
        self.info: dict = {}
        self.m1 = load_m1(common)
        self.m5 = build_m5(self.m1)
        self.htf = {tf: load_htf(common, tf) for tf in ("M30", "H1", "H4", "D1")}
        log(f"load bars: M1={self.m1.n} M5={self.m5.n} " + " ".join(f"{k}={v.n}" for k, v in self.htf.items())
            + f" ({_time.time() - t0:.1f}s)")
        t0 = _time.time()
        self.setups = load_setups(export, self.info)
        self.zones = Zones(export)
        log(f"load setups={len(self.setups)} zones(kept)={self.zones.n} ({_time.time() - t0:.1f}s)")
        self.export = export
        self.checks = {"zone_known": 0, "zone_event": 0, "htf_close": 0, "atr_prev": 0, "m5_prev_closed": 0,
                       "pt_m1": 0, "through_push": 0, "burst_bars": 0}
        self.pt_agg_disagree = 0
        self._run_cache: dict = {}

    # ---- entry minute
    def entry_minute(self, s: dict):
        m1 = self.m1
        B, side = s["B"], s["side"]
        if s["touch_m1"] is not None:
            k = int(np.searchsorted(m1.t, s["touch_m1"]))
            assert k < m1.n and m1.t[k] == s["touch_m1"], s["setup_id"]
            ok = (m1.l[k] <= B) if side > 0 else (m1.h[k] >= B)
            return k, ("touch_m1" if ok else "touch_m1_NO_TOUCH")
        a = int(np.searchsorted(m1.t, s["touch_bar"]))
        b = int(np.searchsorted(m1.t, s["touch_bar"] + PERIOD[s["tf"]]))
        hit = (m1.l[a:b] <= B) if side > 0 else (m1.h[a:b] >= B)
        if not hit.any():
            return None, "NO_M1_TOUCH"
        return a + int(np.argmax(hit)), "scan"

    # ---- running zone-TF bar at T (only its open time is used)
    def running(self, tf: str, T: int):
        key = (tf, T)
        r = self._run_cache.get(key)
        if r is None:
            s = self.htf[tf]
            j = int(np.searchsorted(s.t, T, side="right")) - 1
            if j < 0 or s.t[j] + s.period <= T:
                r = (None, 0, 0)
            else:
                a = int(np.searchsorted(self.m1.t, s.t[j], side="left"))
                b = int(np.searchsorted(self.m1.t, T, side="left"))     # M1 open < T  <=> open + 60 <= T
                r = (int(s.t[j]), a, b)
            self._run_cache[key] = r
        return r

    def zone_state(self, zi: int, T: int):
        z = self.zones
        rec = self.ev.get(zi)
        role, epoch, fresh, last_t = int(z.role0[zi]), 0, True, None
        if rec is not None:
            k = bisect_right(rec[0], T)
            if k:
                role, epoch, last_t = rec[2][k - 1], rec[1][k - 1], rec[0][k - 1]
            tt = rec[3].get(epoch)
            if tt is not None and tt <= T:
                fresh = False
                last_t = max(last_t or 0, tt)
        if last_t is not None:
            assert last_t <= T
            self.checks["zone_event"] += 1
        return role, epoch, fresh

    def pt_touched(self, zi: int, T: int) -> bool:
        z, m1 = self.zones, self.m1
        t_run, a, b = self.running(z.tf[zi], T)
        if t_run is None or b <= a:
            return False
        assert m1.t[b - 1] + 60 <= T and m1.t[a] >= t_run
        self.checks["pt_m1"] += 1
        hs, ls = m1.h[a:b], m1.l[a:b]
        per_bar = bool(np.any((hs >= z.bottom[zi]) & (ls <= z.top[zi])))
        agg = bool(hs.max() >= z.bottom[zi] and ls.min() <= z.top[zi])
        if per_bar != agg:
            self.pt_agg_disagree += 1
        return per_bar

    def zone_flags(self, c: dict):
        z = self.zones
        T, B, side, ctf = c["T"], c["B"], c["side"], c["tf"]
        f = {"struct": 0, "struct_fresh": 0, "rare_fresh": 0, "higher": 0,
             "pt_struct_fresh": 0, "pt_rare_fresh": 0, "pt_higher": 0}
        names, pt_names = [], []
        for zi in c["_pm"]:
            assert z.known[zi] <= T < z.sup[zi]
            self.checks["zone_known"] += 1
            role, epoch, fresh = self.zone_state(zi, T)
            if role != side:
                continue
            ptf = fresh and not self.pt_touched(zi, T)
            st, hi_tf = bool(z.is_struct[zi]), z.tf[zi] in HIGHER_TFS
            if st:
                f["struct"] = 1
                f["struct_fresh"] |= int(fresh)
                f["pt_struct_fresh"] |= int(ptf)
            else:
                f["rare_fresh"] |= int(fresh)
                f["pt_rare_fresh"] |= int(ptf)
            if hi_tf and (st or fresh):
                f["higher"] = 1
            if hi_tf and (st or ptf):
                f["pt_higher"] = 1
            names.append(f"{z.zid[zi]}:{'F' if fresh else 'U'}{epoch}")
            if fresh and not ptf:
                pt_names.append(z.zid[zi])
        c.update(f)
        c["zones_cb"] = "+".join(names)
        c["pt_touched_zones"] = "+".join(pt_names)
        c["n_zones"] = len(names)

    def roadblock(self, T: int, B: float, side: int):
        best = None
        for tf in ROAD_TFS:
            s = self.htf[tf]
            e = int(np.searchsorted(s.ct, T, side="right"))          # closed bars: close <= T
            if e:
                assert s.ct[e - 1] <= T and (e == s.n or s.ct[e] > T)
                self.checks["htf_close"] += 1
            lo_p, hi_p = max(PIV_N, e - ROAD_LOOK), e - PIV_N
            if hi_p <= lo_p:
                continue
            piv = s.ph_idx if side > 0 else s.pl_idx
            for p in piv[np.searchsorted(piv, lo_p):np.searchsorted(piv, hi_p)]:
                p = int(p)
                known = p + PIV_N
                assert known < e and s.ct[known] <= T
                lvl = float(s.h[p]) if side > 0 else float(s.l[p])
                if (side > 0 and not lvl > B) or (side < 0 and not lvl < B):
                    continue
                if known + 1 < e:
                    seg = s.c[known + 1:e]
                    if (side > 0 and seg.max() > lvl) or (side < 0 and seg.min() < lvl):
                        continue
                dist = abs(lvl - B)
                if best is None or dist < best[0]:
                    best = (dist, tf, lvl, int(s.t[p]))
        return best

    def outcome(self, m: int, side: int, B: float, risk: float) -> dict:
        m1 = self.m1
        T, spm = int(m1.t[m]), float(m1.sp[m])
        fill = B + spm if side > 0 else B
        sl, tp = fill - side * risk, fill + side * 2 * risk
        out = {"fill": fill, "sl": sl, "tp": tp}
        e = int(np.searchsorted(m1.t, T + TIMEOUT_S, side="left"))       # minutes with open < T + 240 min
        adv_m = (fill - m1.l[m]) / risk if side > 0 else (m1.h[m] + spm - fill) / risk
        if (m1.l[m] <= sl) if side > 0 else (m1.h[m] + spm >= sl):
            out.update(result_R=-1.0, exit_kind="SL", xk=m, mfe_R=0.0, mae_R=float(adv_m))
            return out
        a = m + 1
        if e <= a:
            xk = m
            px = m1.c[m] + (spm if side < 0 else 0.0)
            out.update(result_R=float(side * (px - fill) / risk), exit_kind="TIMEOUT", xk=xk,
                       mfe_R=0.0, mae_R=float(adv_m))
            return out
        sp = m1.sp[a:e]
        hi = m1.h[a:e] + (sp if side < 0 else 0.0)
        lo = m1.l[a:e] + (sp if side < 0 else 0.0)
        if side > 0:
            loss, win = lo <= sl, hi >= tp
            fav, adv = (hi - fill) / risk, (fill - lo) / risk
        else:
            loss, win = hi >= sl, lo <= tp
            fav, adv = (fill - lo) / risk, (hi - fill) / risk
        evm = loss | win
        if evm.any():
            q = int(np.argmax(evm))
            kind = "SL" if loss[q] else "TP"
            res = -1.0 if kind == "SL" else 2.0
        else:
            q = e - 1 - a
            kind = "TIMEOUT"
            px = m1.c[e - 1] + (m1.sp[e - 1] if side < 0 else 0.0)
            res = float(side * (px - fill) / risk)
        mae = max(float(adv_m), float(adv[:q + 1].max()))
        fav_upto = q if kind == "SL" else q + 1
        mfe = float(fav[:fav_upto].max()) if fav_upto > 0 else 0.0
        out.update(result_R=res, exit_kind=kind, xk=a + q, mfe_R=mfe, mae_R=mae)
        return out

    # ---- per-candidate decision inputs (everything a gate uses; only data known by T)
    def decision_features(self, c: dict):
        m1, m5 = self.m1, self.m5
        T, B, side, i = c["T"], c["B"], c["side"], c["i"]
        self.zone_flags(c)
        if i < 1:
            c["atr_prev"] = None
            return
        assert m5.ct[i - 1] <= T
        self.checks["atr_prev"] += 1
        self.checks["m5_prev_closed"] += 1
        atr = float(m5.atr[i - 1])
        c["atr_prev"] = atr
        c["close5_prev"], c["open5_i"] = float(m5.c[i - 1]), float(m5.o[i])
        assert m1.t[np.searchsorted(m1.t, m5.t[i])] <= T         # open5[i] is the open of a minute <= T
        c["approach"] = int((m5.c[i - 1] >= B and m5.o[i] >= B) if side > 0 else (m5.c[i - 1] <= B and m5.o[i] <= B))
        if i - 1 >= BURST_WARMUP:
            rng = m5.h[i - 24:i] - m5.l[i - 24:i]
            self.checks["burst_bars"] += 1
            r6, r24 = float(rng[-6:].mean()), float(rng.mean())
            c["r6"], c["r24"], c["burst"] = r6, r24, r6 / max(r24, 1e-9)
        else:
            c["r6"] = c["r24"] = c["burst"] = None
        rb = self.roadblock(T, B, side)
        if rb:
            c["road_dist"], c["road_tf"], c["road_level"], c["road_pivot_t"] = rb
            c["road_r"] = rb[0] / max(atr, 1e-9)
        else:
            c["road_dist"] = c["road_tf"] = c["road_level"] = c["road_pivot_t"] = None
            c["road_r"] = 99.0

    def build(self):
        t0 = _time.time()
        m1, m5, z = self.m1, self.m5, self.zones
        cands = []
        for s in self.setups:
            c = dict(s)
            k, how = self.entry_minute(s)
            c["entry_how"] = how
            if k is None:
                c["T"] = None
                cands.append(c)
                continue
            T = int(m1.t[k])
            assert s["ready_at"] <= T, s["setup_id"]            # the setup is known (ready) by T
            self.checks["setup_ready"] = self.checks.get("setup_ready", 0) + 1
            c["m"], c["T"], c["year"] = k, T, year_of(T)
            c["fresh_after_T"] = int(s["fresh_at"] is not None and s["fresh_at"] > T)
            bucket = T - T % 300
            i = int(np.searchsorted(m5.t, bucket))
            assert m5.t[i] == bucket
            c["i"] = i
            c["_pm"] = z.price_match(c["tf"], T, c["B"])
            cands.append(c)
        need = {z.zid[zi] for c in cands if c.get("T") is not None for zi in c["_pm"]}
        self.log(f"entry minutes + price match: {len(cands)} cands, {len(need)} zones need events ({_time.time() - t0:.1f}s)")
        t0 = _time.time()
        self.ev = load_events(self.export, need, z)
        self.log(f"zone events loaded for {len(self.ev)} zones ({_time.time() - t0:.1f}s)")
        t0 = _time.time()
        for c in cands:
            if c.get("T") is None:
                continue
            T, B, side, i, m = c["T"], c["B"], c["side"], c["i"], c["m"]
            self.decision_features(c)
            if c["atr_prev"] is None:
                continue
            atr = c["atr_prev"]
            c["spread"] = float(m1.sp[m])
            c["spread_R"] = c["spread"] / max(atr, 1e-9)
            c["through"] = int((m5.c[i] < B) if side > 0 else (m5.c[i] > B))
            c["through_known"] = int(m5.ct[i])
            c.update(self.outcome(m, side, B, max(atr, 1e-9)))
            c["t_exit"] = int(m1.t[c["xk"]])
            c["t_2r"] = c["t_exit"] if c["exit_kind"] == "TP" else None
        self.log(f"features + outcomes ({_time.time() - t0:.1f}s)")
        for c in cands:
            c.pop("_pm", None)
            c["ok"] = c.get("T") is not None and c.get("atr_prev") is not None
            c["grade_cb"] = int(c["ok"] and grade(c, ""))
            c["grade_pt"] = int(c["ok"] and grade(c, "pt_"))
            c["fail_pre_cb"] = pre_fail(c, "") if c["ok"] else "NO_ENTRY"
            c["fail_pre_pt"] = pre_fail(c, "pt_") if c["ok"] else "NO_ENTRY"
        cands.sort(key=lambda c: (c["T"] if c["T"] is not None else 0, c["setup_id"]))
        self.cands = cands
        return cands


def grade(c: dict, pre: str) -> bool:
    tf = c["tf"]
    sf, rf, hi = c[pre + "struct_fresh"], c[pre + "rare_fresh"], c[pre + "higher"]
    if tf == "M15":
        return bool(sf and rf and hi)
    if tf == "M30":
        return bool(c["struct"] and rf and hi)
    return bool(sf and rf)


def pre_fail(c: dict, pre: str) -> str:
    """First failing gate before dedup (SPEC 32 order inside the grade)."""
    tf = c["tf"]
    if tf == "M30":
        if not c["struct"]:
            return "NO_STRUCTURE"
    elif not c[pre + "struct_fresh"]:
        return "NOT_FRESH_STRUCTURE"
    if not c[pre + "rare_fresh"]:
        return "NOT_FRESH_RARE_SNR"
    if tf in ("M15", "M30") and not c[pre + "higher"]:
        return "NO_HTF_CONFLUENCE"
    if not c["approach"]:
        return "WRONG_APPROACH"
    if c["burst"] is None:
        return "WARMUP"
    if c["burst"] < BURST_MIN:
        return "BURST_LOW"
    if 1.0 <= c["road_r"] < 2.0:
        return "ROADBLOCK_1_2R"
    return ""


def sequence(cands: list[dict], passes, mode: str = "spec", use_rg: bool = True, checks: dict | None = None):
    """Dedup + risk governor over time-ordered candidates. Returns {setup_id: (scale, count, rate)} for kept,
    and {setup_id: kept_flag} for every candidate that reached the dedup stage."""
    kept, reached = {}, {}
    last_kept_T = {1: None, -1: None}
    last_any = None
    pending: deque = deque()
    window: deque = deque(maxlen=RG_WINDOW)
    for c in cands:
        if not passes(c):
            continue
        T, side = c["T"], c["side"]
        if mode == "spec":
            lk = last_kept_T[side]
            dup = lk is not None and lk > T - DEDUP_S
        else:
            dup = not (last_any is None or side != last_any["side"] or (T - last_any["T"]) > DEDUP_S)
            last_any = c
        reached[c["setup_id"]] = int(not dup)
        if dup:
            continue
        while pending and pending[0][0] <= T:
            ct, th = pending.popleft()
            assert ct <= T
            if checks is not None:
                checks["through_push"] += 1
            window.append(th)
        cnt = len(window)
        rate = sum(window) / cnt if cnt else None
        if not use_rg or cnt < RG_MIN:
            scale = 1.0
        else:
            scale = 1.0 if rate < 0.50 else 0.85 if rate < 0.60 else 0.70
        kept[c["setup_id"]] = (scale, cnt, rate)
        last_kept_T[side] = T
        pending.append((c["through_known"], c["through"]))
    return kept, reached


# ---------------------------------------------------------------- summary
def maxdd(vals) -> float:
    eq = peak = dd = 0.0
    for v in vals:
        eq += v
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
    return dd


def stat_line(label, rows, months):
    n = len(rows)
    if n == 0:
        return f"{label:<6} n=0"
    r = [x[0] for x in rows]
    rs = [x[0] * x[1] for x in rows]
    kinds = [x[2] for x in rows]
    win = sum(v > 0 for v in r) / n
    tp, sl, to = (kinds.count(k) / n for k in ("TP", "SL", "TIMEOUT"))
    return (f"{label:<6} n={n:<5} avgR={sum(r) / n:+.3f} avgR_scaled={sum(rs) / n:+.3f} win={100 * win:5.1f}% "
            f"TP/SL/TO={100 * tp:4.1f}/{100 * sl:4.1f}/{100 * to:4.1f}% sumR={sum(r):+8.1f} maxDD_R={maxdd(r):6.1f} "
            f"maxDD_scaled={maxdd(rs):6.1f} trades/month={n / months:5.1f}")


def variant_block(title, trades, months_by_year):
    """trades: time-ordered list of (year, R, scale, kind)."""
    out = [f"-- {title}"]
    for y in YEARS:
        rows = [(r, s, k) for (yy, r, s, k) in trades if yy == y]
        out.append("  " + stat_line(str(y), rows, months_by_year[y]))
    out.append("  " + stat_line("ALL", [(r, s, k) for (_, r, s, k) in trades], sum(months_by_year.values())))
    return out


def summarize(route: Route, out_dir: Path, variants: dict, t_start: float) -> list[str]:
    m1 = route.m1
    ym = np.unique(m1.t.astype("datetime64[s]").astype("datetime64[M]"))
    months_by_year = {y: sum(1 for x in ym if int(str(x)[:4]) == y) for y in YEARS}
    L = ["R411 causal-v2 route - core summary (research benchmark: fill at B, SL=1 ATR5[i-1], TP=2R, "
         "timeout 240 min; R per trade, risk-scaled = R * risk_scale)",
         f"months with data per year: {months_by_year}", ""]
    m15 = [c for c in route.cands if c["tf"] == "M15" and c["ok"]]
    for title, (trades, note) in variants.items():
        L += variant_block(f"{title}  [{note}]", trades, months_by_year)
        L.append("")
    # funnel (CB main and PT)
    for pre, label in (("", "CB main"), ("pt_", "PT")):
        L.append(f"-- Gate funnel M15, {label}: n / avgR remaining after each gate; rejected-at-gate n / avgR")
        key = "fail_pre_" + ("cb" if pre == "" else "pt")
        kept_key = "core_cb" if pre == "" else "core_pt"
        for y in YEARS + ("ALL",):
            rows = [c for c in m15 if y == "ALL" or c["year"] == y]
            stage = rows
            parts = [f"start {len(stage)}/{_avg(stage):+.3f}"]
            rej_parts = []
            gate_reasons = {"grade": ("NOT_FRESH_STRUCTURE", "NOT_FRESH_RARE_SNR", "NO_HTF_CONFLUENCE"),
                            "approach": ("WRONG_APPROACH",), "burst": ("WARMUP", "BURST_LOW"),
                            "roadblock": ("ROADBLOCK_1_2R",)}
            for g in ("grade", "approach", "burst", "roadblock"):
                rej = [c for c in stage if c[key] in gate_reasons[g]]
                stage = [c for c in stage if c[key] not in gate_reasons[g]]
                parts.append(f"{g} {len(stage)}/{_avg(stage):+.3f}")
                rej_parts.append(f"{g} {len(rej)}/{_avg(rej):+.3f}")
            rej = [c for c in stage if not c[kept_key]]
            stage = [c for c in stage if c[kept_key]]
            parts.append(f"dedup {len(stage)}/{_avg(stage):+.3f}")
            rej_parts.append(f"dedup {len(rej)}/{_avg(rej):+.3f}")
            L.append(f"  {y}: " + " -> ".join(parts))
            L.append(f"  {'':4}  rejected: " + ", ".join(rej_parts))
        L.append("")
    L.append("-- M15 CORE CB MAIN by side / cost context (spread_R = spread(m) / ATR5[i-1]; both sides pay it once "
             "in this benchmark: BUY fills at Ask and exits at Bid, SELL fills at Bid and exits at Ask)")
    core = [c for c in m15 if c["core_cb"]]
    for side, name in ((1, "BUY"), (-1, "SELL")):
        L.append("  " + stat_line(name, [(c["result_R"], c["risk_scale"], c["exit_kind"]) for c in core if c["side"] == side],
                                  sum(months_by_year.values())))
    for y in YEARS:
        rows = [c for c in core if c["year"] == y]
        allr = [c for c in m15 if c["year"] == y]
        if rows:
            L.append(f"  {y}: core mean spread_R={sum(c['spread_R'] for c in rows) / len(rows):.3f} "
                     f"mean ATR5[i-1]={sum(c['atr_prev'] for c in rows) / len(rows):.3f} | all M15 mean spread_R="
                     f"{sum(c['spread_R'] for c in allr) / len(allr):.3f}")
    L.append("")
    L.append("-- first_fail_reason (CB main) per year, M15")
    reasons = ("NOT_FRESH_STRUCTURE", "NOT_FRESH_RARE_SNR", "NO_HTF_CONFLUENCE", "WRONG_APPROACH", "WARMUP",
               "BURST_LOW", "ROADBLOCK_1_2R", "DEDUP_60M", "", "NO_ENTRY")
    allm15 = [c for c in route.cands if c["tf"] == "M15"]
    for y in YEARS:
        rows = [c for c in allm15 if c.get("year") == y]
        L.append(f"  {y}: " + ", ".join(f"{r or 'KEPT'}={sum(1 for c in rows if c['first_fail_reason'] == r)}" for r in reasons))
    L.append("")
    L.append(f"candidates: total={len(route.cands)} " + " ".join(
        f"{tf}={sum(1 for c in route.cands if c['tf'] == tf)}(ok={sum(1 for c in route.cands if c['tf'] == tf and c['ok'])})"
        for tf in CAND_TFS))
    L.append(f"USED setups excluded (order_flag!=0 or ambiguous): {route.info['setups_used_excluded_flag_or_ambiguous']}")
    L.append(f"entry minute source: " + str({h: sum(1 for c in route.cands if c['entry_how'] == h)
                                            for h in sorted({c['entry_how'] for c in route.cands})}))
    L.append(f"M15 candidates with fresh_at > T (break A and touch in the same M1): "
             f"{sum(1 for c in m15 if c['fresh_after_T'])}; in CB core: {sum(1 for c in m15 if c['fresh_after_T'] and c['core_cb'])}")
    L.append(f"PT: per-M1-bar overlap vs reconstructed running bar (max h / min l) disagreements: {route.pt_agg_disagree}")
    L.append("lookahead assertion counts: " + str(route.checks))
    L.append(f"runtime so far: {_time.time() - t_start:.1f}s")
    return L


def _avg(rows) -> float:
    return sum(c["result_R"] for c in rows) / len(rows) if rows else float("nan")


# ---------------------------------------------------------------- CSV output
COLS = ["setup_id", "tf", "side", "A", "B", "ready_at", "fresh_at", "fresh_after_T", "touch_bar", "touch_m1",
        "entry_how", "T", "year", "m5_i_time", "struct", "struct_fresh", "rare_fresh", "higher", "n_zones", "zones_cb",
        "pt_struct_fresh", "pt_rare_fresh", "pt_higher", "pt_touched_zones", "grade_cb", "grade_pt",
        "approach", "close5_prev", "open5_i", "burst", "r6", "r24", "road_r", "road_tf", "road_level", "road_pivot_t",
        "road_dist", "atr_prev", "spread", "spread_R", "fail_pre_cb", "fail_pre_pt", "dedup_spec_kept", "dedup_chain_kept",
        "first_fail_reason", "core_cb", "core_pt", "core_chain", "risk_scale", "rg_count", "rg_rate", "through",
        "through_known", "fill", "sl", "tp", "result_R", "mfe_R", "mae_R", "t_2r", "t_exit", "exit_kind"]
TIME_COLS = {"ready_at", "fresh_at", "touch_bar", "touch_m1", "T", "t_2r", "t_exit", "through_known", "road_pivot_t", "m5_i_time"}
PRICE_COLS = {"A", "B", "close5_prev", "open5_i", "road_level", "fill", "sl", "tp", "spread"}


def fmt(k, v):
    if v is None or v == "":
        return ""
    if k in TIME_COLS:
        return ft(v)
    if k in PRICE_COLS:
        return f"{v:.3f}"
    if isinstance(v, float):
        return f"{v:.6f}"
    return str(v)


def write_csv(path: Path, cands: list[dict], m5: Bars):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(COLS)
        for c in cands:
            row = dict(c)
            row["side"] = c["side_s"]
            if c.get("i") is not None:
                row["m5_i_time"] = int(m5.t[c["i"]])
            w.writerow([fmt(k, row.get(k)) for k in COLS])


# ---------------------------------------------------------------- independent reference (raw text, truncated at T)
class Raw:
    """Second implementation from raw text lines, used on a sample: every decision input is rebuilt only from
    data with known_at <= T (M1 with open < T plus the open of minute T; HTF with close <= T; zones known_at <= T;
    events time <= T)."""

    def __init__(self, common: Path, export: Path, log):
        t0 = _time.time()
        d: dict[int, tuple] = {}
        self.m1_lines: dict[int, str] = {}
        for name in M1_FILES:
            with open(common / "BotVang" / name, "r", encoding="utf-8-sig") as f:
                f.readline()
                for line in f:
                    if not line.strip():
                        continue
                    p = line.rstrip("\r\n").split(";")
                    t = pt(p[0])
                    if t in d:
                        continue
                    d[t] = (float(p[1]), float(p[2]), float(p[3]), float(p[4]), float(p[6]))
        self.t = sorted(d)
        self.o = [d[t][0] for t in self.t]
        self.h = [d[t][1] for t in self.t]
        self.l = [d[t][2] for t in self.t]
        self.c = [d[t][3] for t in self.t]
        self.sp = [d[t][4] for t in self.t]
        del d
        # M5 (pure python)
        b5, o5, h5, l5, c5 = [], [], [], [], []
        for k, t in enumerate(self.t):
            b = t - t % 300
            if not b5 or b5[-1] != b:
                b5.append(b); o5.append(self.o[k]); h5.append(self.h[k]); l5.append(self.l[k]); c5.append(self.c[k])
            else:
                h5[-1] = max(h5[-1], self.h[k]); l5[-1] = min(l5[-1], self.l[k]); c5[-1] = self.c[k]
        self.b5, self.o5, self.h5, self.l5, self.c5 = b5, o5, h5, l5, c5
        self.close5 = [b + 300 for b in b5]
        atr, trs = [], []
        for k in range(len(b5)):
            tr = h5[k] - l5[k] if k == 0 else max(h5[k] - l5[k], abs(h5[k] - c5[k - 1]), abs(l5[k] - c5[k - 1]))
            trs.append(tr)
            atr.append(sum(trs) / len(trs) if k < 14 else (atr[-1] * 13 + tr) / 14)
        self.atr5, self.tr5 = atr, trs
        # HTF
        self.htf = {}
        for tf in ("M30", "H1", "H4", "D1"):
            with open(common / "R411" / f"candles_XAUUSDm_{tf}.csv", "r", encoding="utf-8-sig") as f:
                f.readline()
                rows = [ln.rstrip("\r\n").split(";") for ln in f if ln.strip()][:-1]
            bars = [(pt(r[0]), float(r[1]), float(r[2]), float(r[3]), float(r[4])) for r in rows]
            self.htf[tf] = (bars, [b[0] + PERIOD[tf] for b in bars], [b[0] for b in bars])
        # zones (all rows, unfiltered)
        self.zone_lines: dict[str, str] = {}
        self.zones_by_tf: dict[str, list] = {tf: [] for tf in ALL_ZONE_TFS}
        with open(export / "zones.csv", "r", encoding="utf-8-sig") as f:
            head = f.readline().strip().split(";")
            ix = {k: i for i, k in enumerate(head)}
            for line in f:
                p = line.rstrip("\r\n").split(";")
                tf = p[ix["tf"]]
                if tf not in self.zones_by_tf:
                    continue
                zd = {"zid": p[ix["zone_id"]], "tf": tf, "fam": p[ix["family"]], "role0": p[ix["role0"]],
                      "bottom": float(p[ix["bottom"]]), "top": float(p[ix["top"]]), "level": float(p[ix["level"]]),
                      "atr": float(p[ix["atr"]]), "strength": float(p[ix["strength"]]), "known": pt(p[ix["known_at"]]),
                      "version": int(p[ix["version"]]), "lineage": (tf, p[ix["family"]], p[ix["origin_time"]])}
                self.zones_by_tf[tf].append(zd)
                self.zone_lines[zd["zid"]] = line.rstrip("\r\n")
        self.zones_sorted = {}
        for tf, zl in self.zones_by_tf.items():
            zl = sorted(zl, key=lambda z: z["known"])
            self.zones_sorted[tf] = (zl, [z["known"] for z in zl])
        self._mz: dict = {}
        self.setup_lines: dict[str, str] = {}
        with open(export / "setups.csv", "r", encoding="utf-8-sig") as f:
            self.setup_head = f.readline().strip().split(";")
            for line in f:
                self.setup_lines[line.split(";", 1)[0]] = line.rstrip("\r\n")
        self.export = export
        self.events: dict[str, list] = {}
        log(f"reference raw load ({_time.time() - t0:.1f}s)")

    def load_events(self, need: set[str]):
        with open(self.export / "zone_events.csv", "r", encoding="utf-8-sig", buffering=1 << 24) as f:
            f.readline()
            for line in f:
                k = line.find(";")
                if line[:k] in need:
                    p = line.rstrip("\r\n").split(";")
                    self.events.setdefault(p[0], []).append((pt(p[1]), p[2], int(p[3]), p[4], line.rstrip("\r\n")))

    # -- setup + entry minute
    def setup(self, sid: str) -> dict:
        p = self.setup_lines[sid].split(";")
        ix = {k: i for i, k in enumerate(self.setup_head)}
        g = lambda k: p[ix[k]].strip()
        return {"sid": sid, "tf": g("tf"), "side": 1 if g("side") == "BUY" else -1, "B": float(g("B")),
                "touch_bar": pt(g("touch_bar")), "touch_m1": pt(g("touch_m1")) if g("touch_m1") else None}

    def entry(self, s: dict, log=None):
        if s["touch_m1"] is not None:
            k = bisect_left(self.t, s["touch_m1"])
            if log:
                log(f"  entry: touch_m1 set -> m = {ft(self.t[k])}")
            return k
        a, b = bisect_left(self.t, s["touch_bar"]), bisect_left(self.t, s["touch_bar"] + PERIOD[s["tf"]])
        for k in range(a, b):
            hit = self.l[k] <= s["B"] if s["side"] > 0 else self.h[k] >= s["B"]
            if log:
                log(f"  scan M1 {ft(self.t[k])} o={self.o[k]:.3f} h={self.h[k]:.3f} l={self.l[k]:.3f} c={self.c[k]:.3f} "
                    f"touch={'Y' if hit else 'n'}")
            if hit:
                return k
        return None

    def matching_zones(self, ctf: str, T: int, B: float) -> list[dict]:
        """Zones known by T, latest lineage version known by T, family filter, price match (role-agnostic)."""
        key = (ctf, T, B)
        if key in self._mz:
            return self._mz[key]
        out = []
        for tf in ZONE_TFS[ctf]:
            zl, kn = self.zones_sorted[tf]
            known_by_T = zl[:bisect_right(kn, T)]              # truncated: only zones with known_at <= T
            latest: dict = {}
            for zd in known_by_T:
                if zd["fam"].startswith("CLUSTER_"):
                    cur = latest.get(zd["lineage"])
                    if cur is None or zd["version"] > cur["version"]:
                        latest[zd["lineage"]] = zd
            for zd in known_by_T:
                assert zd["known"] <= T
                if zd["fam"].startswith("CLUSTER_") and latest[zd["lineage"]] is not zd:
                    continue
                if not (zd["fam"] in STRUCT_FAM or (zd["fam"] in RARE_FAM and zd["strength"] >= RARE_MIN_STRENGTH)):
                    continue
                pad = PAD_ATR * zd["atr"]
                if (zd["bottom"] - pad <= B <= zd["top"] + pad) or abs(B - zd["level"]) <= pad:
                    out.append(zd)
        self._mz[key] = out
        return out

    def state(self, zd: dict, T: int):
        role, epoch, fresh = (1 if zd["role0"] == "SUP" else -1), 0, True
        for (t, e, ep, r, _) in self.events.get(zd["zid"], []):
            if t > T:
                break
            if e == "TOUCH_FIRST":
                assert ep == epoch
                fresh = False
            elif e == "FLIP":
                role, epoch, fresh = (1 if r == "SUP" else -1), ep, True
        return role, epoch, fresh

    def pt_touch(self, zd: dict, T: int, log=None) -> bool:
        bars, closes, opens = self.htf[zd["tf"]]
        j = bisect_right(opens, T) - 1
        if j < 0 or opens[j] + PERIOD[zd["tf"]] <= T:
            return False
        a, b = bisect_left(self.t, opens[j]), bisect_left(self.t, T)
        hit = any(self.h[k] >= zd["bottom"] and self.l[k] <= zd["top"] for k in range(a, b))
        if log:
            log(f"      PT: running {zd['tf']} bar open {ft(opens[j])}, closed M1 in it before T: {b - a}, "
                f"overlap [{zd['bottom']:.3f},{zd['top']:.3f}] -> {hit}")
        return hit

    def road(self, T: int, B: float, side: int, atr: float, log=None):
        best = None
        for tf in ROAD_TFS:
            bars, closes, _ = self.htf[tf]
            e = bisect_right(closes, T)
            closed = bars[:e]                                  # truncated: only bars with close <= T
            if log and e:
                log(f"    {tf}: {e} closed bars, last closed {ft(closed[-1][0])} (close {ft(closes[e - 1])})")
            for p in range(max(PIV_N, e - ROAD_LOOK), e - PIV_N):
                if side > 0:
                    lv = closed[p][2]
                    ok = all(lv >= closed[p - k][2] for k in range(1, 4)) and all(lv > closed[p + k][2] for k in range(1, 4))
                    if not ok or not lv > B:
                        continue
                    broken = [closed[x][0] for x in range(p + 4, e) if closed[x][4] > lv]
                else:
                    lv = closed[p][3]
                    ok = all(lv <= closed[p - k][3] for k in range(1, 4)) and all(lv < closed[p + k][3] for k in range(1, 4))
                    if not ok or not lv < B:
                        continue
                    broken = [closed[x][0] for x in range(p + 4, e) if closed[x][4] < lv]
                if log:
                    log(f"      pivot {tf} {ft(closed[p][0])} level={lv:.3f} dist={abs(lv - B):.3f} "
                        f"({abs(lv - B) / atr:.3f}R) " + (f"BROKEN by close at {ft(broken[0])}" if broken else "valid"))
                if broken:
                    continue
                if best is None or abs(lv - B) < best[0]:
                    best = (abs(lv - B), tf, lv)
        return best

    def candidate(self, sid: str, log=None) -> dict:
        s = self.setup(sid)
        k = self.entry(s, log)
        T, B, side, ctf = self.t[k], s["B"], s["side"], s["tf"]
        r = {"T": T}
        # M5 truncated at T: closed bars have close <= T; the running bar is built from M1 open < T + open of m
        q = bisect_right(self.close5, T) - 1                   # last closed M5 bar
        bucket = T - T % 300
        a = bisect_left(self.t, bucket)
        run_open = self.o[a]                                   # first M1 of the running M5 bar (open time <= T)
        assert self.t[a] <= T and self.b5[q] + 300 <= T
        r["atr_prev"] = self.atr5[q]
        r["approach"] = int((self.c5[q] >= B and run_open >= B) if side > 0 else (self.c5[q] <= B and run_open <= B))
        if q >= BURST_WARMUP:
            rng = [self.h5[x] - self.l5[x] for x in range(q - 23, q + 1)]
            r["burst"] = (sum(rng[-6:]) / 6) / max(sum(rng) / 24, 1e-9)
        else:
            r["burst"] = None
        if log:
            log(f"  T = {ft(T)}; M1 m: o={self.o[k]:.3f} h={self.h[k]:.3f} l={self.l[k]:.3f} c={self.c[k]:.3f} spread={self.sp[k]:.3f}")
            k0 = bisect_left(self.t, self.b5[q])
            log(f"  last closed M5 bar i-1 = {ft(self.b5[q])} (closes {ft(self.b5[q] + 300)} <= T). Its M1 rows:")
            for x in range(k0, bisect_left(self.t, self.b5[q] + 300)):
                log(f"      {ft(self.t[x])} o={self.o[x]:.3f} h={self.h[x]:.3f} l={self.l[x]:.3f} c={self.c[x]:.3f}")
            log(f"    -> o={self.o5[q]:.3f} h={self.h5[q]:.3f} l={self.l5[q]:.3f} c={self.c5[q]:.3f}; "
                f"TR={self.tr5[q]:.3f}; ATR[i-2]={self.atr5[q - 1]:.6f}; ATR[i-1]=(ATR[i-2]*13+TR)/14={self.atr5[q]:.6f}")
            log(f"  running M5 bar i opens {ft(bucket)}: first M1 {ft(self.t[a])} open={run_open:.3f}")
            log(f"  approach ({'BUY: close5[i-1]>=B and open5[i]>=B' if side > 0 else 'SELL: close5[i-1]<=B and open5[i]<=B'}): "
                f"{self.c5[q]:.3f}, {run_open:.3f} vs B={B:.3f} -> {r['approach']}")
            if r["burst"] is not None:
                rng = [self.h5[x] - self.l5[x] for x in range(q - 23, q + 1)]
                log(f"  burst: last6 ranges {[round(v, 3) for v in rng[-6:]]} mean={sum(rng[-6:]) / 6:.4f}; "
                    f"last24 mean={sum(rng) / 24:.4f} -> {r['burst']:.4f} (>= {BURST_MIN}? {r['burst'] >= BURST_MIN})")
        # zones
        f = dict.fromkeys(("struct", "struct_fresh", "rare_fresh", "higher", "pt_struct_fresh", "pt_rare_fresh", "pt_higher"), 0)
        for zd in self.matching_zones(ctf, T, B):
            role, epoch, fresh = self.state(zd, T)
            if log:
                evs = [e for e in self.events.get(zd["zid"], []) if e[0] <= T]
                log(f"    zone {self.zone_lines[zd['zid']]}")
                log(f"      events <= T: {len(evs)}; last: " + (" | ".join(e[4] for e in evs[-3:]) if evs else "none"))
                log(f"      state at T: role={'SUP' if role > 0 else 'RES'} epoch={epoch} fresh={fresh} "
                    f"-> {'counts' if role == side else 'role != side, ignored'}")
            if role != side:
                continue
            ptf = fresh and not self.pt_touch(zd, T, log if (log and fresh) else None)
            st, hi_tf = zd["fam"] in STRUCT_FAM, zd["tf"] in HIGHER_TFS
            if st:
                f["struct"] = 1
                f["struct_fresh"] |= int(fresh)
                f["pt_struct_fresh"] |= int(ptf)
            else:
                f["rare_fresh"] |= int(fresh)
                f["pt_rare_fresh"] |= int(ptf)
            if hi_tf and (st or fresh):
                f["higher"] = 1
            if hi_tf and (st or ptf):
                f["pt_higher"] = 1
        r.update(f)
        if log:
            log(f"  flags CB: struct={f['struct']} struct_fresh={f['struct_fresh']} rare_fresh={f['rare_fresh']} higher={f['higher']}; "
                f"PT: struct_fresh={f['pt_struct_fresh']} rare_fresh={f['pt_rare_fresh']} higher={f['pt_higher']}")
            log("  roadblock (H1/H4/D1, closed bars only):")
        rb = self.road(T, B, side, r["atr_prev"], log)
        r["road_r"] = rb[0] / max(r["atr_prev"], 1e-9) if rb else 99.0
        if log:
            log(f"    nearest: {rb} -> road_r={r['road_r']:.4f} (skip if 1<=road_r<2)")
        # through (known when M5 bar i closes) and outcome (future, benchmark only)
        full_i = q + 1
        assert self.b5[full_i] == bucket
        r["through"] = int((self.c5[full_i] < B) if side > 0 else (self.c5[full_i] > B))
        risk = max(r["atr_prev"], 1e-9)
        fill = B + self.sp[k] if side > 0 else B
        sl, tp = fill - side * risk, fill + side * 2 * risk
        res, kind, xk = None, None, None
        if (self.l[k] <= sl) if side > 0 else (self.h[k] + self.sp[k] >= sl):
            res, kind, xk = -1.0, "SL", k
        else:
            x = k + 1
            last = k
            while x < len(self.t) and self.t[x] < T + TIMEOUT_S:
                spx = self.sp[x] if side < 0 else 0.0
                hi, lo = self.h[x] + spx, self.l[x] + spx
                if (lo <= sl) if side > 0 else (hi >= sl):
                    res, kind, xk = -1.0, "SL", x
                    break
                if (hi >= tp) if side > 0 else (lo <= tp):
                    res, kind, xk = 2.0, "TP", x
                    break
                last = x
                x += 1
            if res is None:
                xk = last
                px = self.c[xk] + (self.sp[xk] if side < 0 else 0.0)
                res, kind = side * (px - fill) / risk, "TIMEOUT"
        r.update(result_R=res, exit_kind=kind, t_exit=self.t[xk], fill=fill)
        if log:
            log(f"  through: M5 bar i close={self.c5[full_i]:.3f} vs B -> {r['through']} (known at {ft(bucket + 300)})")
            log(f"  outcome: fill={fill:.3f} risk={risk:.6f} SL={sl:.3f} TP={tp:.3f}; exit {kind} at M1 {ft(self.t[xk])} "
                f"(o={self.o[xk]:.3f} h={self.h[xk]:.3f} l={self.l[xk]:.3f} c={self.c[xk]:.3f} sp={self.sp[xk]:.3f}) -> R={res:+.4f}")
        return r


CMP_KEYS = ("T", "atr_prev", "approach", "burst", "struct", "struct_fresh", "rare_fresh", "higher",
            "pt_struct_fresh", "pt_rare_fresh", "pt_higher", "road_r", "through", "result_R", "exit_kind", "t_exit", "fill")


def compare(main: dict, ref: dict) -> list[str]:
    bad = []
    for k in CMP_KEYS:
        a, b = main.get(k), ref.get(k)
        if isinstance(a, float) or isinstance(b, float):
            if a is None or b is None:
                if a is not b:
                    bad.append(f"{k}: main={a} ref={b}")
            elif abs(a - b) > 1e-9 * max(1.0, abs(a)):
                bad.append(f"{k}: main={a} ref={b}")
        elif a != b:
            bad.append(f"{k}: main={a} ref={b}")
    return bad


def ref_sequence_check(cands: list[dict]) -> list[str]:
    """Independent O(n^2) dedup + risk governor for the CB main M15 core and the chained dedup."""
    errs = []
    rows = [c for c in cands if c["tf"] == "M15" and c["ok"]]
    kept = []
    for c in rows:
        if c["fail_pre_cb"]:
            continue
        if any(k["side"] == c["side"] and k["T"] > c["T"] - DEDUP_S for k in kept):
            if c["core_cb"]:
                errs.append(f"{c['setup_id']}: ref dedups, main keeps")
            continue
        win = [k["through"] for k in kept if k["through_known"] <= c["T"]][-RG_WINDOW:]
        scale = 1.0 if len(win) < RG_MIN else (1.0 if sum(win) / len(win) < .5 else .85 if sum(win) / len(win) < .6 else .7)
        if not c["core_cb"]:
            errs.append(f"{c['setup_id']}: ref keeps, main dedups")
        elif abs(scale - c["risk_scale"]) > 1e-12:
            errs.append(f"{c['setup_id']}: scale ref={scale} main={c['risk_scale']}")
        kept.append(c)
    last = None
    for c in rows:
        if c["fail_pre_cb"]:
            continue
        keep = last is None or c["side"] != last["side"] or (c["T"] - last["T"]) > DEDUP_S
        last = c
        if keep != bool(c["core_chain"]):
            errs.append(f"{c['setup_id']}: chain ref={keep} main={c['core_chain']}")
    return errs


PERTURB_KEYS = ("struct", "struct_fresh", "rare_fresh", "higher", "pt_struct_fresh", "pt_rare_fresh", "pt_higher",
                "zones_cb", "pt_touched_zones", "atr_prev", "close5_prev", "open5_i", "approach", "burst", "road_r",
                "road_tf", "road_level")


def perturb_check(route: Route, sample: list[dict]) -> list[str]:
    """Destroy every datum not known at T (M1 after the open of minute m, M5 bar i except its open and later bars,
    HTF bars with close > T, geometry of zones known after T, zone events after T) and recompute the decision
    inputs with the SAME code path. Any difference means the main pipeline read future data."""
    import copy
    errs = []
    nan = np.nan
    big = np.iinfo(np.int64).max
    for c0 in sample:
        T, m, i = c0["T"], c0["m"], c0["i"]
        r = copy.copy(route)
        r.checks, r._run_cache = dict(route.checks), {}
        b = route.m1
        m1 = Bars("M1", b.t, b.o.copy(), b.h.copy(), b.l.copy(), b.c.copy(), sp=b.sp.copy())
        m1.o[m + 1:] = nan
        for arr in (m1.h, m1.l, m1.c, m1.sp):
            arr[m:] = nan
        b5 = route.m5
        m5 = Bars("M5", b5.t, b5.o.copy(), b5.h.copy(), b5.l.copy(), b5.c.copy())
        m5.o[i + 1:] = nan
        for arr in (m5.h, m5.l, m5.c):
            arr[i:] = nan
        m5.atr = b5.atr.copy()
        m5.atr[i:] = nan
        htf = {}
        for tf, s in route.htf.items():
            e = int(np.searchsorted(s.ct, T, side="right"))
            s2 = Bars(tf, s.t, s.o.copy(), s.h.copy(), s.l.copy(), s.c.copy())
            for arr in (s2.o, s2.h, s2.l, s2.c):
                arr[e:] = nan
            set_pivots(s2)
            htf[tf] = s2
        z = copy.copy(route.zones)
        fut = z.known > T
        for name in ("bottom", "top", "level", "lo", "hi", "pad", "atr"):
            arr = getattr(z, name).copy()
            arr[fut] = nan
            setattr(z, name, arr)
        sup = z.sup.copy()
        sup[sup > T] = big                   # a later version not yet known = no later version
        z.sup = sup
        r.m1, r.m5, r.htf, r.zones = m1, m5, htf, z
        c = {k: c0[k] for k in ("setup_id", "tf", "side", "B", "T", "i", "m")}
        c["_pm"] = z.price_match(c["tf"], T, c["B"])
        r.ev = {}
        for zi in c["_pm"]:
            rec = route.ev.get(int(zi))
            if rec:
                k = bisect_right(rec[0], T)
                r.ev[int(zi)] = (rec[0][:k], rec[1][:k], rec[2][:k], {ep: t for ep, t in rec[3].items() if t <= T})
        r.decision_features(c)
        bad = [f"{k}: full={c0.get(k)!r} truncated={c.get(k)!r}" for k in PERTURB_KEYS if c0.get(k) != c.get(k)]
        if bad:
            errs.append(f"{c0['setup_id']}: " + "; ".join(bad))
    return errs


# ---------------------------------------------------------------- main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--export", type=Path, default=DEFAULT_EXPORT)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--common", type=Path, default=COMMON)
    ap.add_argument("--ref-sample", type=int, default=400, help="candidates re-derived by the raw reference (0 = off)")
    ap.add_argument("--seed", type=int, default=411)
    ap.add_argument("--examples", default="", help="setup ids for worked examples, separated by ' ;; '")
    a = ap.parse_args(argv)
    out: Path = a.out
    if out.exists() and any(out.iterdir()):
        print(f"refuse: output dir {out} is not empty", file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    t_start = _time.time()
    logf = open(out / "run_log.txt", "w", encoding="utf-8")

    def log(msg):
        print(msg, flush=True)
        logf.write(msg + "\n")
        logf.flush()

    log(f"argv: {' '.join(sys.argv)}")
    route = Route(a.common, a.export, log)
    cands = route.build()
    ok = lambda c: c["ok"]

    # sequences
    def run(tf, passes, mode, use_rg=True, checks=None):
        rows = [c for c in cands if c["tf"] == tf and c["ok"]]
        return sequence(rows, passes, mode, use_rg, checks)

    for c in cands:
        c.update(dedup_spec_kept=None, dedup_chain_kept=None, core_cb=0, core_pt=0, core_chain=0,
                 risk_scale=None, rg_count=None, rg_rate=None)
    by_id = {c["setup_id"]: c for c in cands}
    for tf in CAND_TFS:
        kept, reached = run(tf, lambda c: c["fail_pre_cb"] == "", "spec", True, route.checks if tf == "M15" else None)
        for sid, v in reached.items():
            by_id[sid]["dedup_spec_kept"] = v
        _, reached_c = run(tf, lambda c: c["fail_pre_cb"] == "", "chain", True)
        for sid, v in reached_c.items():
            by_id[sid]["dedup_chain_kept"] = v
        if tf == "M15":
            for sid, (scale, cnt, rate) in kept.items():
                by_id[sid].update(core_cb=1, risk_scale=scale, rg_count=cnt, rg_rate=rate)
            for sid, v in reached_c.items():
                by_id[sid]["core_chain"] = v
            kept_pt, _ = run(tf, lambda c: c["fail_pre_pt"] == "", "spec", True)
            for sid in kept_pt:
                by_id[sid]["core_pt"] = 1
    for c in cands:
        if not c["ok"]:
            c["first_fail_reason"] = "NO_ENTRY"
        elif c["fail_pre_cb"]:
            c["first_fail_reason"] = c["fail_pre_cb"]
        else:
            c["first_fail_reason"] = "" if c["dedup_spec_kept"] else "DEDUP_60M"

    # variants (M15)
    m15 = [c for c in cands if c["tf"] == "M15" and c["ok"]]

    def trades_of(kept: dict):
        return [(c["year"], c["result_R"], kept[c["setup_id"]][0], c["exit_kind"]) for c in m15 if c["setup_id"] in kept]

    variants = {}
    k_main, _ = run("M15", lambda c: c["fail_pre_cb"] == "", "spec")
    variants["M15 CORE CB MAIN"] = (trades_of(k_main), "closed-bar zone flags, SPEC dedup, risk governor 100/85/70")
    k_pt, _ = run("M15", lambda c: c["fail_pre_pt"] == "", "spec")
    variants["M15 CORE PT"] = (trades_of(k_pt), "CB + running zone-TF bar touches from closed M1")
    k_ch, _ = run("M15", lambda c: c["fail_pre_cb"] == "", "chain")
    variants["M15 CORE CB CHAINED DEDUP"] = (trades_of(k_ch), "old dedup: previous candidate of either side, strict > 3600 s")
    k_norg, _ = run("M15", lambda c: c["fail_pre_cb"] == "", "spec", False)
    variants["M15 CORE CB NO RISK GOVERNOR"] = (trades_of(k_norg), "same trades as main, scale 1.0")
    k_nf, _ = run("M15", lambda c: c["fail_pre_cb"] == "" and not c["fresh_after_T"], "spec")
    variants["M15 CORE CB excl. fresh_at>T"] = (trades_of(k_nf), "sensitivity: drop setups whose break-A M1 == touch M1")
    variants["ALL M15 CANDIDATES NO GATES"] = ([(c["year"], c["result_R"], 1.0, c["exit_kind"]) for c in m15],
                                               "every M15 candidate, no gate, no dedup")
    for tf in ("M30", "H1"):
        rows = [c for c in cands if c["tf"] == tf and c["ok"]]
        variants[f"info: {tf} grade+gates (tf-specific grade, same approach/burst/roadblock, SPEC dedup per tf)"] = (
            [(c["year"], c["result_R"], 1.0, c["exit_kind"]) for c in rows if c["dedup_spec_kept"] == 1], "not core")
    assert len(k_main) == sum(c["core_cb"] for c in cands)

    write_csv(out / "candidates.csv", cands, route.m5)
    log(f"candidates.csv written: {len(cands)} rows")

    # validation: independent raw reference on a sample, truncated at T
    vlines = []
    rnd_p = random.Random(a.seed + 1)
    pool_core = [c for c in cands if c["core_cb"]]
    pool_other = [c for c in cands if c["ok"] and not c["core_cb"]]
    psample = rnd_p.sample(pool_core, min(100, len(pool_core))) + rnd_p.sample(pool_other, min(100, len(pool_other)))
    t0 = _time.time()
    p_errs = perturb_check(route, psample)
    vlines.append(f"future-destroyed recompute (same code, all data not known at T set to NaN/removed) on {len(psample)} "
                  f"candidates: {len(p_errs)} differences ({_time.time() - t0:.1f}s)")
    vlines += ["  " + e for e in p_errs[:20]]
    seq_errs = ref_sequence_check(cands)
    vlines.append(f"independent dedup/risk-governor recompute (CB main + chained): {len(seq_errs)} mismatches")
    vlines += ["  " + e for e in seq_errs[:20]]
    ex_ids = [x.strip() for x in a.examples.split(";;") if x.strip()]
    if not ex_ids:
        # doc 36 leak site: M15 SELL touching 2023-02-02 13:30 (the B=1953.679 setup is AMBIGUOUS in the new export)
        leak = sorted([c for c in cands if c["tf"] == "M15" and c["side"] < 0 and c["ok"] and c["T"] == pt("2023.02.02 13:30:00")],
                      key=lambda c: abs(c["B"] - 1953.679))
        buy_tp = [c for c in cands if c["core_cb"] and c["side"] > 0 and c["exit_kind"] == "TP"]
        road = [c for c in cands if c["tf"] == "M15" and c["first_fail_reason"] == "ROADBLOCK_1_2R"]
        for grp in (leak, buy_tp, road):
            if grp:
                ex_ids.append(grp[0]["setup_id"])
    if a.ref_sample > 0 or ex_ids:
        raw = Raw(a.common, a.export, log)
        rnd = random.Random(a.seed)
        pool_core = [c for c in cands if c["core_cb"]]
        pool_other = [c for c in cands if c["ok"] and not c["core_cb"]]
        n_core = min(len(pool_core), a.ref_sample // 2)
        sample = rnd.sample(pool_core, n_core) + rnd.sample(pool_other, min(len(pool_other), a.ref_sample - n_core))
        sample_ids = [c["setup_id"] for c in sample]
        for sid in ex_ids:
            if sid not in sample_ids:
                sample_ids.append(sid)
        t0 = _time.time()
        need = set()
        for sid in sample_ids:
            c = by_id[sid]
            for zd in raw.matching_zones(c["tf"], c["T"], c["B"]):
                need.add(zd["zid"])
        raw.load_events(need)
        mism = 0
        for sid in sample_ids:
            bad = compare(by_id[sid], raw.candidate(sid))
            if bad:
                mism += 1
                vlines.append(f"  MISMATCH {sid}: " + "; ".join(bad))
        vlines.insert(0, f"raw reference (truncated at T) on {len(sample_ids)} candidates "
                         f"({n_core} CB core, rest random incl. M30/H1): {mism} mismatching candidates; "
                         f"compared {', '.join(CMP_KEYS)} ({_time.time() - t0:.1f}s)")
        # worked examples
        ex = []
        for n, sid in enumerate(ex_ids, 1):
            c = by_id[sid]
            ex.append(f"=== Worked example {n}: {sid}")
            ex.append(f"  raw setups.csv: {raw.setup_lines[sid]}")
            raw.candidate(sid, ex.append)
            ex.append(f"  main row: T={ft(c['T'])} atr_prev={c['atr_prev']:.6f} approach={c['approach']} burst="
                      f"{'' if c['burst'] is None else round(c['burst'], 6)} road_r={c['road_r']:.4f} road_tf={c['road_tf']} "
                      f"grade_cb={c['grade_cb']} grade_pt={c['grade_pt']} first_fail_reason={c['first_fail_reason'] or 'KEPT'} "
                      f"core_cb={c['core_cb']} risk_scale={c['risk_scale']} (window n={c['rg_count']}, rate={c['rg_rate']}) "
                      f"through={c['through']} result_R={c['result_R']:+.4f} exit={c['exit_kind']} mfe={c['mfe_R']:.3f} mae={c['mae_R']:.3f}")
            ex.append(f"  zones (role==side) main: {c['zones_cb'] or 'none'}")
            same = [k for k in cands if k["tf"] == "M15" and k["core_cb"] and k["side"] == c["side"] and k["T"] < c["T"]]
            if c["tf"] == "M15":
                ex.append(f"  dedup: last kept same-side M15 before T: {ft(same[-1]['T']) if same else 'none'}"
                          + (f" (gap {(c['T'] - same[-1]['T']) / 60:.0f} min)" if same else ""))
            bad = compare(c, raw.candidate(sid))
            ex.append(f"  main vs raw reference: {'IDENTICAL' if not bad else 'MISMATCH ' + '; '.join(bad)}")
            ex.append("")
        (out / "worked_examples.txt").write_text("\n".join(ex), encoding="utf-8")
        log(f"worked_examples.txt written ({len(ex_ids)} examples)")
    L = summarize(route, out, variants, t_start)
    L += ["", "-- validation"] + vlines
    L.append(f"total runtime: {_time.time() - t_start:.1f}s")
    (out / "core_summary.txt").write_text("\n".join(L) + "\n", encoding="utf-8")
    for line in L:
        log(line)
    logf.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
