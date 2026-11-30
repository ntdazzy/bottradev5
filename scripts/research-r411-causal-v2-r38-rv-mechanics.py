#!/usr/bin/env python3
"""R411 r38 — adversarial MECHANICS / LEAKAGE review of the doc-38 synthesis (reviewer checks only).

Research only. Reads joined.csv, M1 bars, D1 candles, A4 tick results. No orders, no MT5, no git.
No rule is selected here. Every check is listed in CHECKS and counted.
Writes local/r411-causal-v2-r38/rv_mechanics_log.txt.

Stats per cell (same as A4/S): n, mean R, win% (R>0), max DD (R, trades in time order),
95% CI bootstrap resampling DAYS (numpy seed 38, 2000 reps, new rng per cell).

Checks:
  M01 baseline recompute (CORE / ALL / ALLX) from joined
  M02 independent V0 re-simulation (net, gross sp=0) vs post_result_R; gross mirror symmetry of the sim
  M03 side cells CORE/GRADED/ALL net + gross; spread cost by side
  M04 entry-minute mechanics: entry_how, minute-T touch, minute T opened beyond B (gap) + limit-at-open alternative
  M05 approach=0: where price was before T (fill-at-B attainability)
  M06 fresh_after_T: membership needs the A-break inside minute T (post-T)
  M07 duplicate trades in ALL (same T, side, B)
  M08 session re-open (M1 gap >= 30 min): trades in first 15 / 60 min; hours 21-23 composition
  M09 post-T tautology control: level L = open of minute T (same side and flipped side), same benchmark,
      grouped by the SAME post-T labels (H1 close-through, minute-T close, ACCURATE-like depth)
  M10 H2 premise: minute T closes on trade side -> market entry at open of T+1 (vs fill at B)
  M11 H2 rule exactly as written in the synthesis (M1 confirm, cancel far wick, 60 min, next-minute open)
  M12 H3: gold yearly change (D1), through by side, held-B by side, tick 2026 by side
  M13 H5 node recompute; H4 'higher' share by path class
  M14 same B and T, flipped side (stop order through B): at-T directional test + post-T label lift
  M15 BUY-SELL gross gap inside vs outside the grade gate
"""
from __future__ import annotations

import csv
import importlib.util
import os
import sys
import time as _time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUTD = ROOT / "local" / "r411-causal-v2-r38"
COMMON = Path(os.environ.get("APPDATA", "")) / "MetaQuotes" / "Terminal" / "Common" / "Files"
YEARS = (2023, 2024, 2025, 2026)
SEED, REPS = 38, 2000
H240, W60 = 240 * 60, 60 * 60
LOG: list[str] = []
CHECKS: list[str] = []


def out(s=""):
    LOG.append(s)
    print(s, flush=True)


def load_route():
    spec = importlib.util.spec_from_file_location("r411route", ROOT / "scripts" / "research-r411-causal-v2-route.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def fnum(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return float("nan")


def maxdd(v):
    if len(v) == 0:
        return 0.0
    cum = np.concatenate([[0.0], np.cumsum(v)])
    return float(np.max(np.maximum.accumulate(cum) - cum))


def boot(v, days):
    if len(v) < 2:
        return float("nan"), float("nan")
    u, inv = np.unique(days, return_inverse=True)
    S = np.bincount(inv, weights=v)
    C = np.bincount(inv).astype(float)
    rng = np.random.default_rng(SEED)
    idx = rng.integers(0, len(u), size=(REPS, len(u)))
    m = S[idx].sum(1) / C[idx].sum(1)
    return float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))


def cell(R, T):
    """R, T arrays (T epoch of entry) -> formatted cell."""
    R, T = np.asarray(R, float), np.asarray(T, np.int64)
    ok = ~np.isnan(R)
    R, T = R[ok], T[ok]
    if len(R) == 0:
        return "n0"
    o = np.argsort(T, kind="stable")
    R, T = R[o], T[o]
    lo, hi = boot(R, T // 86400)
    return f"{R.mean():+.3f} [{lo:+.2f};{hi:+.2f}] n{len(R)} w{(R > 0).mean() * 100:.1f}% dd{maxdd(R):.1f}"


def yrow(label, R, T, Y, mask):
    cells = [cell(R[mask & (Y == y)], T[mask & (Y == y)]) for y in YEARS]
    out(f"  {label}: " + " | ".join(f"{y}: {c}" for y, c in zip(YEARS, cells)))


def ymeans(R, Y, mask):
    return "/".join(f"{np.nanmean(R[mask & (Y == y)]):+.3f}" if (mask & (Y == y)).any() else "nan" for y in YEARS)


# ---------------------------------------------------------------- simulator (mirror of route.outcome)
class Sim:
    def __init__(self, t, o, h, l, c, sp):
        self.t, self.o, self.h, self.l, self.c, self.sp = t, o, h, l, c, sp

    def scan(self, a, e, side, fill, sl, tp, risk, sp):
        s = sp[a:e]
        hi = self.h[a:e] + (s if side < 0 else 0.0)
        lo = self.l[a:e] + (s if side < 0 else 0.0)
        if side > 0:
            loss, win = lo <= sl, hi >= tp
        else:
            loss, win = hi >= sl, lo <= tp
        ev = loss | win
        if ev.any():
            q = int(np.argmax(ev))
            return (-1.0 if loss[q] else 2.0), a + q
        px = self.c[e - 1] + (sp[e - 1] if side < 0 else 0.0)
        return float(side * (px - fill) / risk), e - 1

    def touch(self, k, side, fill, risk, sp):
        """Fill inside minute k at a level (route.outcome): loss checked in minute k first."""
        sl, tp = fill - side * risk, fill + side * 2 * risk
        e = int(np.searchsorted(self.t, self.t[k] + H240, side="left"))
        if (self.l[k] <= sl) if side > 0 else (self.h[k] + sp[k] >= sl):
            return -1.0, k
        if e <= k + 1:
            px = self.c[k] + (sp[k] if side < 0 else 0.0)
            return float(side * (px - fill) / risk), k
        return self.scan(k + 1, e, side, fill, sl, tp, risk, sp)

    def at_open(self, k, side, risk, sp):
        """Market entry at the OPEN of minute k (BUY at Ask = open + spread of minute k). Minute k fully after entry."""
        fill = self.o[k] + (sp[k] if side > 0 else 0.0)
        sl, tp = fill - side * risk, fill + side * 2 * risk
        e = int(np.searchsorted(self.t, self.t[k] + H240, side="left"))
        return self.scan(k, max(e, k + 1), side, fill, sl, tp, risk, sp), fill


def main():
    t0 = _time.time()
    RT = load_route()
    m1 = RT.load_m1(COMMON)
    m5 = RT.build_m5(m1)
    out(f"M1 {m1.n} bars, M5 {m5.n} bars ({_time.time() - t0:.0f}s)")
    sp0 = np.zeros_like(m1.sp)
    sim = Sim(m1.t, m1.o, m1.h, m1.l, m1.c, m1.sp)

    with open(OUTD / "joined.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    n = len(rows)
    g = lambda k: np.array([r[k] for r in rows])
    gf = lambda k: np.array([fnum(r[k]) for r in rows])
    sid = g("setup_id")
    side = np.where(g("side") == "BUY", 1, -1)
    B, atr = gf("B"), gf("atr_prev")
    T = np.array([RT.pt(s) for s in g("T")], dtype=np.int64)
    Y = gf("year").astype(int)
    core = g("core_cb") == "1"
    graded = g("grade_cb") == "1"
    fat = g("fresh_after_T") == "1"
    appr = g("approach") == "1"
    allm = np.ones(n, bool)
    allx = ~fat
    R0 = gf("post_result_R")
    path = g("post_path")
    k = np.searchsorted(m1.t, T)
    assert np.all(m1.t[k] == T)
    far = B - side * gf("b_range_atr") * atr
    pops = {"CORE": core, "GRADED": graded, "ALL": allm, "ALLX": allx}

    # ---------------- M01
    CHECKS.append("M01 baseline recompute")
    out("\n== M01 baseline (post_result_R from joined)")
    for p, msk in pops.items():
        yrow(p, R0, T, Y, msk)

    # ---------------- M02 independent re-sim
    CHECKS.append("M02 independent V0 re-sim net/gross + gross mirror symmetry")
    out("\n== M02 independent V0 re-sim")
    Rn, Rg = np.zeros(n), np.zeros(n)
    for i in range(n):
        s = int(side[i])
        fill = B[i] + (m1.sp[k[i]] if s > 0 else 0.0)
        Rn[i] = sim.touch(k[i], s, fill, atr[i], m1.sp)[0]
        Rg[i] = sim.touch(k[i], s, B[i], atr[i], sp0)[0]
    out(f"  net re-sim == post_result_R (|d|<=1e-6): {(np.abs(Rn - R0) <= 1e-6).sum()}/{n}")
    # mirror symmetry of the gross sim: prices -> -prices, side -> -side
    msim = Sim(m1.t, -m1.o, -m1.l, -m1.h, -m1.c, sp0)
    Rm = np.array([msim.touch(k[i], -int(side[i]), -B[i], atr[i], sp0)[0] for i in range(n)])
    out(f"  gross mirror (price->-price, side flip) equal: {(np.abs(Rm - Rg) <= 1e-9).sum()}/{n}")
    sc = Rn - Rg
    for p in ("CORE", "ALL"):
        for sd, nm in ((1, "BUY"), (-1, "SELL")):
            msk = pops[p] & (side == sd)
            out(f"  {p} {nm} spread cost (net-gross) by year: {ymeans(sc, Y, msk)}")

    # ---------------- M03 side cells
    CHECKS.append("M03 side cells net+gross")
    out("\n== M03 side cells (net, then gross sp=0)")
    for p in ("CORE", "GRADED", "ALL"):
        for sd, nm in ((1, "BUY"), (-1, "SELL")):
            msk = pops[p] & (side == sd)
            yrow(f"{p} {nm} net", R0, T, Y, msk)
            out(f"    gross means: {ymeans(Rg, Y, msk)}")
    for p in ("CORE", "ALL"):
        tot, ssell = R0[pops[p]].sum(), R0[pops[p] & (side < 0)].sum()
        out(f"  {p}: total {tot:+.1f}R, SELL {ssell:+.1f}R ({100 * ssell / tot:.1f}%), SELL share of trades "
            f"{100 * (pops[p] & (side < 0)).sum() / pops[p].sum():.1f}%")

    # ---------------- M04 entry-minute mechanics
    CHECKS.append("M04 entry-minute mechanics (entry_how, touch, gap-open, limit-at-open alternative)")
    out("\n== M04 entry minute")
    eh = g("entry_how")
    for v in sorted(set(eh)):
        out(f"  entry_how={v}: ALL {(eh == v).sum()}, CORE {(core & (eh == v)).sum()}")
    o, h, l, c = m1.o[k], m1.h[k], m1.l[k], m1.c[k]
    touch_ok = np.where(side > 0, l <= B + 1e-9, h >= B - 1e-9)
    out(f"  minute T touches B (Bid): {touch_ok.sum()}/{n}; CORE {(touch_ok & core).sum()}/{core.sum()}")
    gap = np.where(side > 0, o < B, o > B)
    out(f"  minute T OPENED beyond B: ALL {gap.sum()} ({100 * gap.mean():.1f}%), CORE {(gap & core).sum()}, "
        f"in fresh_after_T {(gap & fat).sum()}, approach=0 {(gap & ~appr).sum()}")
    yrow("ALL gap-open rows, V0", R0, T, Y, gap)
    yrow("CORE gap-open rows, V0", R0, T, Y, gap & core)
    # alternative for gap rows: pending BUY limit at Ask B+sp(prev minute) with fixed SL/TP prices; fills at open.
    alt = R0.copy()
    for i in np.flatnonzero(gap):
        s, kk = int(side[i]), int(k[i])
        sp = m1.sp
        lim = B[i] + (sp[kk - 1] if s > 0 else 0.0)      # order price known before T
        risk = atr[i]
        sl, tp = lim - s * risk, lim + s * 2 * risk
        fill = m1.o[kk] + (sp[kk] if s > 0 else 0.0)        # better than the limit
        bid_now = m1.o[kk]
        ask_now = m1.o[kk] + sp[kk]
        if (s > 0 and bid_now <= sl) or (s < 0 and ask_now >= sl):
            px = bid_now if s > 0 else ask_now                 # SL already crossed: closed at once
            alt[i] = s * (px - fill) / risk
            continue
        e = int(np.searchsorted(m1.t, m1.t[kk] + H240, side="left"))
        rr, q = sim.scan(kk, max(e, kk + 1), s, fill, sl, tp, risk, sp)
        if rr == -1.0:
            rr = s * (sl - fill) / risk                       # fixed SL price, better fill
        elif rr == 2.0:
            rr = s * (tp - fill) / risk
        else:                                                  # timeout: recompute vs the real fill
            px = m1.c[q] + (sp[q] if s < 0 else 0.0)
            rr = s * (px - fill) / risk
        alt[i] = rr
    yrow("ALL gap-open rows, limit-fills-at-open alternative", alt, T, Y, gap)
    out(f"  ALL mean V0 {ymeans(R0, Y, allm)} -> with alternative on gap rows {ymeans(alt, Y, allm)}")
    out(f"  CORE mean V0 {ymeans(R0, Y, core)} -> with alternative {ymeans(alt, Y, core)}")
    stop0 = (path == "STOP_FAST") & (gf("post_minutes_to_exit") == 0)
    out(f"  stopped in entry minute: ALL {stop0.sum()}, of which gap-open {(stop0 & gap).sum()}")

    # ---------------- M05 approach=0
    CHECKS.append("M05 approach=0 location")
    out("\n== M05 approach=0")
    c5p, o5 = gf("close5_prev"), gf("open5_i")
    wrong_c5 = np.where(side > 0, c5p < B, c5p > B)
    wrong_o5 = np.where(side > 0, o5 < B, o5 > B)
    prevc = m1.c[k - 1]
    wrong_prev = np.where(side > 0, prevc < B, prevc > B)
    a0 = ~appr
    out(f"  approach=0 ALL {a0.sum()}, CORE {(a0 & core).sum()}; close5_prev already beyond B {(a0 & wrong_c5).sum()}; "
        f"open5_i beyond B {(a0 & wrong_o5).sum()}; last closed M1 beyond B {(a0 & wrong_prev).sum()}; "
        f"minute T opened beyond B {(a0 & gap).sum()}")
    yrow("approach=0 V0", R0, T, Y, a0)
    yrow("approach=0 & last closed M1 already beyond B", R0, T, Y, a0 & wrong_prev)
    yrow("approach=1 & last closed M1 already beyond B (ALL)", R0, T, Y, appr & wrong_prev)
    out(f"  approach=1 & last closed M1 beyond B: ALL {(appr & wrong_prev).sum()}, CORE {(core & wrong_prev).sum()}")

    # ---------------- M06 fresh_after_T
    CHECKS.append("M06 fresh_after_T membership timing")
    out("\n== M06 fresh_after_T")
    pfa = np.array([RT.pt(s) if s else 0 for s in g("post_fresh_at")], dtype=np.int64)
    d = (pfa - T)[fat]
    out(f"  fresh_after_T rows {fat.sum()} (CORE {(fat & core).sum()}); fresh_at - T seconds: "
        f"min {d.min()}, median {np.median(d):.0f}, max {d.max()}; share ==60s {(d == 60).mean() * 100:.1f}%")
    yrow("fresh_after_T=1 V0", R0, T, Y, fat)

    # ---------------- M07 duplicates
    CHECKS.append("M07 duplicate trades in ALL")
    out("\n== M07 duplicates (same T, side, B)")
    key = np.array([f"{T[i]}|{side[i]}|{B[i]:.3f}" for i in range(n)])
    u, inv, cnt = np.unique(key, return_inverse=True, return_counts=True)
    dupm = cnt[inv] > 1
    first = np.zeros(n, bool)
    seen = set()
    for i in np.argsort(T, kind="stable"):
        if key[i] not in seen:
            first[i] = True
            seen.add(key[i])
    out(f"  ALL rows {n}, unique trades {len(u)}, rows in a duplicate group {dupm.sum()}; CORE rows sharing a key "
        f"with any row {(core & dupm).sum()}; CORE unique keys {len(set(key[core]))}/{core.sum()}; "
        f"GRADED unique keys {len(set(key[graded]))}/{graded.sum()}; max group {cnt.max()}")
    yrow("ALL deduplicated (first of each identical trade)", R0, T, Y, first)
    yrow("ALLX deduplicated", R0, T, Y, first & allx)

    # ---------------- M08 session re-open
    CHECKS.append("M08 session re-open / hours 21-23")
    out("\n== M08 session re-open (M1 gap >= 30 min)")
    gaps = np.flatnonzero(np.diff(m1.t) >= 1800) + 1          # index of first minute after a gap
    reopen_t = m1.t[gaps]
    j = np.searchsorted(reopen_t, T, side="right") - 1
    since = np.where(j >= 0, (T - reopen_t[np.maximum(j, 0)]) / 60.0, 1e9)
    hr = gf("hour").astype(int)
    spR = gf("post_spread_R")
    spp = gf("spread_prev_R")
    for lim in (15, 60):
        msk = since < lim
        out(f"  T within {lim} min after re-open: ALL {msk.sum()}, CORE {(msk & core).sum()}")
        yrow(f"ALL within {lim} min", R0, T, Y, msk)
    h2123 = hr >= 21
    out(f"  hours 21-23 ALL {h2123.sum()}: within 60 min of re-open {(h2123 & (since < 60)).sum()}, "
        f"within 120 {(h2123 & (since < 120)).sum()}; CORE {(h2123 & core).sum()}")
    out(f"  mean spread_R minute T: hours 21-23 {np.nanmean(spR[h2123]):.3f} vs other {np.nanmean(spR[~h2123]):.3f}; "
        f"spread_prev_R {np.nanmean(spp[h2123]):.3f} vs {np.nanmean(spp[~h2123]):.3f}")
    yrow("ALL hours 21-23 gross", Rg, T, Y, h2123)
    yrow("ALL hours 21-23 net", R0, T, Y, h2123)
    reo = np.unique(np.array([RT.ft(x)[11:16] for x in reopen_t]), return_counts=True)
    top = sorted(zip(reo[1], reo[0]), reverse=True)[:6]
    out(f"  most common re-open clock times: {top}")

    # ---------------- M09 post-T tautology control
    CHECKS.append("M09 post-T label control: L = open of minute T, same side + flipped side")
    out("\n== M09 post-T tautology control (level L = open of minute T)")
    h1b = (T - T % 3600)
    h1_end = np.searchsorted(m1.t, h1b + 3600, side="left") - 1          # last M1 of the H1 bar containing T
    h1c = m1.c[h1_end]
    lab_h1_B = np.where(side > 0, h1c < B, h1c > B).astype(int)
    pj = g("post_h1_close_through")
    okc = pj != ""
    out(f"  my H1-close-through label == post_h1_close_through: {(lab_h1_B[okc] == pj[okc].astype(float).astype(int)).sum()}/{okc.sum()}")
    e60 = np.searchsorted(m1.t, T + W60, side="left")
    hgt = gf("b_range_atr") * atr
    for nm, sgn in (("same side", 1), ("flipped side", -1)):
        s_ = side * sgn
        L = o.copy()
        Rc = np.zeros(n)
        for i in range(n):
            s = int(s_[i])
            fill = L[i] + (m1.sp[k[i]] if s > 0 else 0.0)
            Rc[i] = sim.touch(k[i], s, fill, atr[i], m1.sp)[0]
        thr = np.where(s_ > 0, h1c < L, h1c > L)
        mT = np.where(s_ > 0, c < L, c > L)
        yrow(f"CONTROL {nm}: all ALLX", Rc, T, Y, allx)
        yrow(f"CONTROL {nm}: H1 bar does NOT close through L", Rc, T, Y, allx & ~thr)
        yrow(f"CONTROL {nm}: minute T closes NOT beyond L", Rc, T, Y, allx & ~mT)
        # ACCURATE-like: V2-style stop beyond L by the B-candle height; never reaches L -/+ 0.5 height in 60 min
        Ra = np.full(n, np.nan)
        acc = np.zeros(n, bool)
        spv = m1.sp[k - 1]
        for i in range(n):
            s, kk = int(s_[i]), int(k[i])
            fl = L[i] - s * hgt[i]
            stop = fl - s * (spv[i] + 0.10 * atr[i])
            fill = L[i] + (m1.sp[kk] if s > 0 else 0.0)
            rk = s * (fill - stop)
            if not (0.3 * atr[i] <= rk <= 4 * atr[i]):
                continue
            mid = L[i] - s * 0.5 * hgt[i]
            seg = (m1.l[kk:e60[i]] <= mid) if s > 0 else (m1.h[kk:e60[i]] >= mid)
            acc[i] = not seg.any()
            sl, tp = stop, fill + s * 2 * rk
            if (m1.l[kk] <= sl) if s > 0 else (m1.h[kk] + m1.sp[kk] >= sl):
                Ra[i] = -1.0
                continue
            ee = int(np.searchsorted(m1.t, m1.t[kk] + H240, side="left"))
            Ra[i] = sim.scan(kk + 1, max(ee, kk + 2), s, fill, sl, tp, rk, m1.sp)[0]
        yrow(f"CONTROL {nm}: ACCURATE-like (never reaches mid of a B-height band below L in 60 min)", Ra, T, Y,
             allm & acc)
        out(f"    share ACCURATE-like: {100 * (acc & ~np.isnan(Ra)).sum() / (~np.isnan(Ra)).sum():.1f}%")
    yrow("REAL B: H1 bar does NOT close through B (ALLX)", R0, T, Y, allx & (lab_h1_B == 0))
    mTB = np.where(side > 0, c < B, c > B)
    yrow("REAL B: minute T closes NOT beyond B (ALLX)", R0, T, Y, allx & ~mTB)

    # ---------------- M10 H2 premise: minute-T confirmation, enter at open of T+1
    CHECKS.append("M10 H2 premise: minute T close on trade side -> enter at T+1 open")
    out("\n== M10 H2 premise (confirm on minute T only; market entry at open of T+1)")
    R10 = np.full(n, np.nan)
    R10g = np.full(n, np.nan)
    cost10 = np.full(n, np.nan)
    for i in np.flatnonzero(~mTB):
        s, kk = int(side[i]), int(k[i]) + 1
        if kk >= m1.n:
            continue
        ib = int(np.searchsorted(m5.t, m1.t[kk] - m1.t[kk] % 300))
        risk = max(float(m5.atr[ib - 1]), 1e-9)
        (R10[i], _), fill = sim.at_open(kk, s, risk, m1.sp)
        (R10g[i], _), _ = sim.at_open(kk, s, risk, sp0)
        cost10[i] = s * (m1.o[kk] - B[i]) / atr[i]
    for p in ("ALLX", "CORE"):
        msk = pops[p] & ~mTB
        yrow(f"{p} minute-T-held: V0 fill at B", R0, T, Y, msk)
        yrow(f"{p} minute-T-held: market at T+1 open", R10, T + 60, Y, msk)
        out(f"    gross at T+1 open: {ymeans(R10g, Y, msk)}; entry cost vs B (ATR5) median "
            + "/".join(f"{np.nanmedian(cost10[msk & (Y == y)]):.2f}" for y in YEARS))

    # ---------------- M11 H2 rule as written
    CHECKS.append("M11 H2 rule as written (M1 confirm / cancel far wick / 60 min / next open)")
    out("\n== M11 H2 rule exactly as written in the synthesis")
    R11 = np.full(n, np.nan)
    R11g = np.full(n, np.nan)
    T11 = np.zeros(n, np.int64)
    st11 = np.array([""] * n, dtype=object)
    for i in range(n):
        s, kk = int(side[i]), int(k[i])
        status = "no_confirm"
        kc = None
        while kk < m1.n and m1.t[kk] < T[i] + W60:
            cc = m1.c[kk]
            if (cc < far[i]) if s > 0 else (cc > far[i]):
                status = "cancel_far"
                break
            if (cc > B[i]) if s > 0 else (cc < B[i]):
                status, kc = "entry", kk
                break
            kk += 1
        st11[i] = status
        if kc is None or kc + 1 >= m1.n:
            continue
        ke = kc + 1
        ib = int(np.searchsorted(m5.t, m1.t[ke] - m1.t[ke] % 300))
        risk = max(float(m5.atr[ib - 1]), 1e-9)
        (R11[i], _), _ = sim.at_open(ke, s, risk, m1.sp)
        (R11g[i], _), _ = sim.at_open(ke, s, risk, sp0)
        T11[i] = m1.t[ke]
    for v in ("entry", "cancel_far", "no_confirm"):
        out(f"  status {v}: ALL {(st11 == v).sum()}, CORE {((st11 == v) & core).sum()}")
    for p in ("ALL", "ALLX", "CORE", "GRADED"):
        msk = pops[p] & (st11 == "entry")
        yrow(f"{p} H2-M1 net", R11, T11, Y, msk)
        out(f"    gross: {ymeans(R11g, Y, msk)}; V0 on same rows: {ymeans(R0, Y, msk)}; "
            f"paired H2-V0: {ymeans(R11 - R0, Y, msk)}")
        per_cand = np.where(st11 == "entry", R11, 0.0)
        out(f"    per candidate (no entry = 0R): {ymeans(per_cand, Y, pops[p])} vs V0 {ymeans(R0, Y, pops[p])}")

    # ---------------- M12 H3
    CHECKS.append("M12 H3 side: gold yearly change, through/held by side, tick by side")
    out("\n== M12 H3")
    head, drows = RT._read(COMMON / "R411" / "candles_XAUUSDm_D1.csv")
    drows = drows[:-1]
    ix = {kk: ii for ii, kk in enumerate(head)}
    for y in YEARS:
        yr = [r for r in drows if r[ix["time"]].startswith(str(y))]
        o1, c1 = float(yr[0][ix["open"]]), float(yr[-1][ix["close"]])
        ups = sum(float(r[ix["close"]]) > float(r[ix["open"]]) for r in yr)
        out(f"  {y}: D1 {yr[0][ix['time']][:10]} open {o1:.1f} -> {yr[-1][ix['time']][:10]} close {c1:.1f} "
            f"= {100 * (c1 / o1 - 1):+.1f}%; up days {ups}/{len(yr)}")
    thr = g("post_through") == "1"
    for p in ("CORE", "ALL"):
        for sd, nm in ((1, "BUY"), (-1, "SELL")):
            msk = pops[p] & (side == sd)
            out(f"  {p} {nm} through rate: " + "/".join(f"{100 * thr[msk & (Y == y)].mean():.1f}%" for y in YEARS)
                + f"; held-B (through=0) mean R: {ymeans(R0, Y, msk & ~thr)}")
    # tick 2026 V0 by side
    tk = TICK = COMMON / "R411" / "r38_tick_V0_d0_s0.csv"
    mp = OUTD / "a4" / "tick_map_V0.csv"
    with open(tk, encoding="utf-8-sig") as f:
        tr = {r["id"]: r for r in csv.DictReader(f, delimiter=";")}
    with open(mp, encoding="utf-8-sig") as f:
        mrows = list(csv.DictReader(f, delimiter=";"))
    pos = {s_: i for i, s_ in enumerate(sid)}
    for p in ("CORE", "GRADED", "ALL"):
        for sd, nm in ((1, "BUY"), (-1, "SELL")):
            tv, cv = [], []
            for r in mrows:
                i = pos[r["setup_id"]]
                if not pops[p][i] or side[i] != sd:
                    continue
                x = tr.get(r["id"])
                if x is None or x["status"] in ("", "no_ticks", "missing"):
                    continue
                try:
                    tv.append(float(x["tick_r"]))
                    cv.append(R0[i])
                except ValueError:
                    pass
            out(f"  tick 2026 {p} {nm}: n {len(tv)} tick {np.mean(tv):+.3f} vs candle same trades {np.mean(cv):+.3f}")
    stt = sorted(set(x["status"] for x in tr.values()))
    out(f"  tick status values: {stt}")

    # ---------------- M13 H5 / H4
    CHECKS.append("M13 H5 node + H4 higher by path")
    out("\n== M13 H5 node and H4 'higher' by path class")
    h4f, mb = gf("h4_411_fresh_same"), gf("min_breakA_to_T")
    for p in ("ALLX", "CORE"):
        yrow(f"{p} h4_411_fresh_same>4 & breakA>311", R0, T, Y, pops[p] & (h4f > 4) & (mb > 311))
        yrow(f"{p} h4_411_fresh_same>4 & breakA<=311", R0, T, Y, pops[p] & (h4f > 4) & (mb <= 311))
    hi = g("higher") == "1"
    for cl in ("WIN", "STOP_FAST", "STOP_REACT", "STOP_SLOW"):
        msk = allx & (path == cl)
        out(f"  ALLX {cl}: higher share " + "/".join(f"{100 * hi[msk & (Y == y)].mean():.0f}%" for y in YEARS))
    d1 = gf("d1_trend_al")
    yrow("CORE BUY & d1_trend_al=0", R0, T, Y, core & (side > 0) & (d1 == 0))

    # ---------------- M14 flipped side at the same B and T (clean at-T directional test + post-T label lift)
    CHECKS.append("M14 same B, same T, flipped side (fill-minute: close-only for both sides)")
    out("\n== M14 flipped side at B (stop order through B), fill-minute rule = close only, both sides")

    def touch_close_only(kk, s, fill, risk, sp):
        sl, tp = fill - s * risk, fill + s * 2 * risk
        e = int(np.searchsorted(m1.t, m1.t[kk] + H240, side="left"))
        if (m1.c[kk] <= sl) if s > 0 else (m1.c[kk] + sp[kk] >= sl):
            return -1.0
        if e <= kk + 1:
            px = m1.c[kk] + (sp[kk] if s < 0 else 0.0)
            return float(s * (px - fill) / risk)
        return sim.scan(kk + 1, e, s, fill, sl, tp, risk, sp)[0]

    res = {}
    for nm, sgn in (("orig", 1), ("flip", -1)):
        for spn, spa in (("net", m1.sp), ("gross", sp0)):
            Rx = np.zeros(n)
            for i in range(n):
                s = int(side[i]) * sgn
                fill = B[i] + (spa[k[i]] if s > 0 else 0.0)
                Rx[i] = touch_close_only(int(k[i]), s, fill, atr[i], spa)
            res[(nm, spn)] = Rx
    held_o = lab_h1_B == 0
    held_f = np.where(-side > 0, h1c < B, h1c > B) == 0
    for p in ("ALLX", "CORE"):
        msk = pops[p]
        for nm in ("orig", "flip"):
            yrow(f"{p} {nm} net", res[(nm, 'net')], T, Y, msk)
            out(f"    gross: {ymeans(res[(nm, 'gross')], Y, msk)}")
        yrow(f"{p} orig net | H1 holds for orig", res[("orig", "net")], T, Y, msk & held_o)
        yrow(f"{p} flip net | H1 holds for flip", res[("flip", "net")], T, Y, msk & held_f)
        mT_o = np.where(side > 0, c >= B, c <= B)          # minute T closes on the orig trade side (not beyond B)
        mT_f = np.where(side > 0, c <= B, c >= B)          # ... on the flipped trade side
        yrow(f"{p} orig net | minute T close on orig side", res[("orig", "net")], T, Y, msk & mT_o)
        yrow(f"{p} flip net | minute T close on flip side", res[("flip", "net")], T, Y, msk & mT_f)
    out(f"  benchmark vs close-only rule (orig, net, ALL): {ymeans(R0, Y, allm)} vs {ymeans(res[('orig', 'net')], Y, allm)}")

    # ---------------- M15 side gap inside / outside the grade gate (gross)
    CHECKS.append("M15 BUY-SELL gross gap: graded vs not graded")
    out("\n== M15 BUY - SELL gap (gross, benchmark sim) by grade")
    for nm, msk in (("GRADED", graded), ("NOT GRADED", ~graded), ("CORE", core), ("ALLX & approach=1", allx & appr)):
        gb = [np.mean(Rg[msk & (side > 0) & (Y == y)]) for y in YEARS]
        gs = [np.mean(Rg[msk & (side < 0) & (Y == y)]) for y in YEARS]
        nb = [int((msk & (side > 0) & (Y == y)).sum()) for y in YEARS]
        ns = [int((msk & (side < 0) & (Y == y)).sum()) for y in YEARS]
        out(f"  {nm}: BUY gross " + "/".join(f"{x:+.3f}" for x in gb) + " ; SELL gross "
            + "/".join(f"{x:+.3f}" for x in gs) + " ; gap " + "/".join(f"{a - b:+.3f}" for a, b in zip(gb, gs))
            + f" ; n BUY {nb} SELL {ns}")

    # ---------------- M16 grade components x side (gross), ALLX & approach=1
    CHECKS.append("M16 grade components x side (gross)")
    out("\n== M16 grade component x side, gross mean R (ALLX & approach=1)")
    base = allx & appr
    for comp in ("struct_fresh", "rare_fresh", "higher"):
        cv = g(comp) == "1"
        for sd, nm in ((1, "BUY"), (-1, "SELL")):
            for val in (True, False):
                msk = base & (side == sd) & (cv == val)
                out(f"  {comp}={int(val)} {nm}: gross {ymeans(Rg, Y, msk)} n "
                    + "/".join(str(int((msk & (Y == y)).sum())) for y in YEARS))

    # ---------------- M17 tick vs candle on gap-open rows (2026)
    CHECKS.append("M17 tick vs candle on 2026 gap-open rows")
    out("\n== M17 tick 2026 vs candle on gap-open rows (ALL)")
    tv, cv, av = [], [], []
    for r in mrows:
        i = pos[r["setup_id"]]
        if not gap[i]:
            continue
        x = tr.get(r["id"])
        if x is None or x["status"] in ("", "missing"):
            continue
        tv.append(float(x["tick_r"]))
        cv.append(R0[i])
        av.append(alt[i])
    if tv:
        out(f"  n {len(tv)}: tick {np.mean(tv):+.3f}, candle V0 {np.mean(cv):+.3f}, limit-at-open alternative {np.mean(av):+.3f}")

    out(f"\nchecks run: {len(CHECKS)}")
    for x in CHECKS:
        out("  " + x)
    with open(OUTD / "rv_mechanics_log.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(LOG) + "\n")
    out(f"done ({_time.time() - t0:.0f}s)")


if __name__ == "__main__":
    sys.exit(main())
