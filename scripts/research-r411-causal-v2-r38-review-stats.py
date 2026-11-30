"""R411 r38 review C-stats: adversarial recompute of the doc 38 draft numbers (statistics lens).

Research only. No orders, no MT5, no git. Reads (read-only):
  local/r411-causal-v2-r38/joined.csv, local/r411-causal-v2-r38/a4/trades.csv, A1_smd.csv,
  M1 Bid bars via scripts/research-r411-causal-v2-route.py (importlib, load_m1).
Writes local/r411-causal-v2-r38/review_stats_numbers.txt.

Stats per cell: n, mean R, win% (R>0), max DD (R, trades in T order), 95% CI = bootstrap resampling DAYS
(numpy seed 38, 2000 reps). Differences: both groups resampled jointly by day.
Decision inputs are columns without post_ prefix (known at T). post_* = labels only.

Reviewer checks that need M1 bars (each is ONE pre-specified computation, no tuning):
  R1  benchmark replication on M1 (sanity of the simulator below).
  R2  H2 first-minute leg: rows whose minute T closes not beyond B (the draft's +0.104 group), but
      entered at the real price: market at the open of the next M1 minute (BUY at Ask), same 1*atr_prev
      stop, 2R, 240 min, fill minute checks only SL (benchmark convention). Decision at T+60 (causal).
  R3  level signature inside each candidate: within 60 min from T, does Bid pass B by one B-candle height
      on the losing side (= far wick) vs on the winning side (mirror distance)? Same time, same approach.
"""
import csv
import importlib.util
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "local", "r411-causal-v2-r38")
SEED, REPS = 38, 2000
YEARS = ["2023", "2024", "2025", "2026"]
OUT = []


def w(s=""):
    OUT.append(s)
    print(s)


def fnum(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return float("nan")


def ep(strs):
    iso = [s[0:4] + "-" + s[5:7] + "-" + s[8:10] + "T" + s[11:19] for s in strs]
    return np.array(iso, dtype="datetime64[s]").astype(np.int64)


def load_joined():
    with open(os.path.join(D, "joined.csv"), newline="", encoding="utf-8") as f:
        rd = csv.reader(f, delimiter=";")
        head = next(rd)
        rows = list(rd)
    cols = {h: [r[i] for r in rows] for i, h in enumerate(head)}
    return cols, len(rows)


def maxdd(v):
    if len(v) == 0:
        return 0.0
    cum = np.concatenate([[0.0], np.cumsum(v)])
    return float(np.max(np.maximum.accumulate(cum) - cum))


def boot_mean(v, days):
    if len(v) < 2:
        return float("nan"), float("nan")
    u, inv = np.unique(days, return_inverse=True)
    S = np.bincount(inv, weights=v)
    C = np.bincount(inv).astype(float)
    rng = np.random.default_rng(SEED)
    idx = rng.integers(0, len(u), size=(REPS, len(u)))
    m = S[idx].sum(1) / C[idx].sum(1)
    return float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))


def boot_diff(v, days, g):
    """mean(v[g]) - mean(v[~g]); days resampled jointly. Returns (diff, lo, hi, share_of_reps>0)."""
    if g.sum() < 2 or (~g).sum() < 2:
        return float("nan"), float("nan"), float("nan"), float("nan")
    u, inv = np.unique(days, return_inverse=True)
    S1 = np.bincount(inv, weights=v * g, minlength=len(u))
    C1 = np.bincount(inv, weights=g.astype(float), minlength=len(u))
    S0 = np.bincount(inv, weights=v * (~g), minlength=len(u))
    C0 = np.bincount(inv, weights=(~g).astype(float), minlength=len(u))
    rng = np.random.default_rng(SEED)
    idx = rng.integers(0, len(u), size=(REPS, len(u)))
    with np.errstate(invalid="ignore", divide="ignore"):
        d = S1[idx].sum(1) / C1[idx].sum(1) - S0[idx].sum(1) / C0[idx].sum(1)
    d = d[np.isfinite(d)]
    est = v[g].mean() - v[~g].mean()
    return float(est), float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5)), float((d > 0).mean())


def cell(v, days, tkey):
    if len(v) == 0:
        return "n0"
    o = np.argsort(tkey, kind="stable")
    v, days = v[o], days[o]
    lo, hi = boot_mean(v, days)
    return f"{v.mean():+.3f} [{lo:+.2f};{hi:+.2f}] n{len(v)} win{(v > 0).mean() * 100:.1f}% dd{maxdd(v):.1f} sum{v.sum():+.1f}"


def auc(x, y):
    """P(x of y=1 > x of y=0), ties 0.5. NaN dropped."""
    ok = np.isfinite(x)
    x, y = x[ok], y[ok]
    n1, n0 = int(y.sum()), int((1 - y).sum())
    if n1 == 0 or n0 == 0:
        return float("nan")
    o = np.argsort(x, kind="mergesort")
    xs = x[o]
    r = np.empty(len(x))
    i = 0
    while i < len(xs):
        j = i
        while j + 1 < len(xs) and xs[j + 1] == xs[i]:
            j += 1
        r[o[i:j + 1]] = (i + j) / 2.0 + 1
        i = j + 1
    return float((r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def main():
    J, N = load_joined()
    side = np.array([1 if s == "BUY" else -1 for s in J["side"]])
    year = np.array(J["year"])
    T = ep(J["T"])
    day = np.array([t[:10] for t in J["T"]])
    R = np.array([fnum(x) for x in J["post_result_R"]])
    spR = np.array([fnum(x) for x in J["post_spread_R"]])
    core = np.array([x == "1" for x in J["core_cb"]])
    graded = np.array([x == "1" for x in J["grade_cb"]])
    fat = np.array([x == "1" for x in J["fresh_after_T"]])
    appr = np.array([x == "1" for x in J["approach"]])
    allx = ~fat
    thr = np.array([fnum(x) for x in J["post_through"]])
    path = np.array(J["post_path"])
    h1ct = np.array([fnum(x) for x in J["post_h1_close_through"]])
    B = np.array([fnum(x) for x in J["B"]])
    atr = np.array([fnum(x) for x in J["atr_prev"]])
    texit = ep([x if x else J["T"][i] for i, x in enumerate(J["post_t_exit"])])
    pops = {"CORE": core, "GRADED": graded, "ALL": np.ones(N, bool), "ALLX": allx}

    def table(title, mask_fn, popnames=("CORE", "GRADED", "ALL", "ALLX"), vals=None):
        vv = R if vals is None else vals
        w(f"## {title}")
        for p in popnames:
            m0 = pops[p] & mask_fn
            parts = []
            for y in YEARS:
                m = m0 & (year == y) & np.isfinite(vv)
                parts.append(f"{y}: {cell(vv[m], day[m], T[m])}")
            m = m0 & np.isfinite(vv)
            parts.append(f"TOT: {cell(vv[m], day[m], T[m])}")
            w(f"{p}: " + " | ".join(parts))
        w()

    def diff(title, base_mask, g, popnames=("CORE", "GRADED", "ALL"), vals=None):
        vv = R if vals is None else vals
        w(f"## DIFF {title}")
        for p in popnames:
            parts = []
            for y in YEARS + ["DISC", "TOT"]:
                ym = (year == y) if y in YEARS else (np.isin(year, ["2023", "2024"]) if y == "DISC" else np.ones(N, bool))
                m = pops[p] & base_mask & ym & np.isfinite(vv)
                est, lo, hi, pp = boot_diff(vv[m], day[m], g[m])
                parts.append(f"{y}: {est:+.3f} [{lo:+.2f};{hi:+.2f}] (n{int(g[m].sum())}/{int((~g[m]).sum())})")
            w(f"{p}: " + " | ".join(parts))
        w()

    w(f"rows {N}; CORE {core.sum()} GRADED {graded.sum()} ALLX {allx.sum()}")
    w()
    # 0. baseline
    table("baseline", np.ones(N, bool))

    # 1. biggest losing group: SELL
    table("SELL", side < 0)
    table("BUY", side > 0)
    for p in ("CORE", "ALL"):
        tot = R[pops[p]].sum()
        s = R[pops[p] & (side < 0)].sum()
        w(f"{p}: total {tot:+.1f}; SELL {s:+.1f} ({100 * s / tot:.1f}% of net); SELL share of trades "
          f"{100 * (pops[p] & (side < 0)).sum() / pops[p].sum():.1f}%; "
          f"gross-loss share SELL {100 * -np.minimum(R[pops[p] & (side < 0)], 0).sum() / -np.minimum(R[pops[p]], 0).sum():.1f}%")
    w()
    diff("BUY minus SELL", np.ones(N, bool), side > 0, popnames=("CORE", "GRADED", "ALL", "ALLX"))
    # crude gross: R + spread_R (one spread per trade; not a re-simulation)
    Rg = R + spR
    diff("BUY minus SELL, crude gross R+spread_R", np.ones(N, bool), side > 0, popnames=("CORE", "ALL"), vals=Rg)
    table("SELL crude gross R+spread_R", side < 0, popnames=("CORE",), vals=Rg)
    table("BUY crude gross R+spread_R", side > 0, popnames=("CORE",), vals=Rg)

    # through rate by side
    w("## post_through rate by side (BUY / SELL), diff CI (day bootstrap)")
    for p in ("CORE", "ALL"):
        parts = []
        for y in YEARS:
            m = pops[p] & (year == y) & np.isfinite(thr)
            est, lo, hi, _ = boot_diff(thr[m], day[m], side[m] < 0)
            parts.append(f"{y}: BUY {100 * thr[m & (side > 0)].mean():.1f}% SELL {100 * thr[m & (side < 0)].mean():.1f}% "
                         f"SELL-BUY {100 * est:+.1f}pp [{100 * lo:+.1f};{100 * hi:+.1f}]")
        w(f"{p}: " + " | ".join(parts))
    w()
    # when B holds (through=0): SELL vs BUY
    diff("BUY minus SELL given post_through=0 (label)", thr == 0, side > 0, popnames=("CORE", "ALL"))

    # 2. path classes, CORE: share of gross loss by year + bootstrap CI of STOP_FAST share
    w("## path classes CORE: n / share of gross loss R")
    for p in ("CORE", "ALLX"):
        for y in YEARS:
            m = pops[p] & (year == y)
            loss = -np.minimum(R[m], 0).sum()
            s = []
            for k in ("WIN", "STOP_FAST", "STOP_REACT", "STOP_SLOW", "TIMEOUT"):
                mk = m & (path == k)
                s.append(f"{k} n{mk.sum()} loss{100 * -np.minimum(R[mk], 0).sum() / loss:.1f}%")
            # bootstrap CI for FAST - REACT share of loss
            u, inv = np.unique(day[m], return_inverse=True)
            lf = np.bincount(inv, weights=(-np.minimum(R[m], 0)) * (path[m] == "STOP_FAST"), minlength=len(u))
            lr = np.bincount(inv, weights=(-np.minimum(R[m], 0)) * (path[m] == "STOP_REACT"), minlength=len(u))
            lt = np.bincount(inv, weights=-np.minimum(R[m], 0), minlength=len(u))
            rng = np.random.default_rng(SEED)
            idx = rng.integers(0, len(u), size=(REPS, len(u)))
            dfr = (lf[idx].sum(1) - lr[idx].sum(1)) / lt[idx].sum(1)
            w(f"{p} {y}: " + "; ".join(s) + f" | FAST-REACT share {100 * np.percentile(dfr, 2.5):+.1f}..{100 * np.percentile(dfr, 97.5):+.1f}pp")
    w()

    # 3. post-T best group: H1 close not through; overlap of label window with trade life
    table("post_h1_close_through=0 (label)", h1ct == 0, popnames=("CORE", "ALLX"))
    h1close = (T // 3600) * 3600 + 3600
    for p in ("CORE", "ALLX"):
        m = pops[p] & np.isfinite(h1ct)
        ex_before = texit <= h1close
        w(f"{p}: trades whose exit <= close of the H1 bar containing T: {100 * ex_before[m].mean():.1f}%; "
          f"among SL exits: {100 * ex_before[m & (np.array(J['post_exit_kind']) == 'SL')].mean():.1f}%; "
          f"P(h1 through | SL before H1 close) {100 * h1ct[m & ex_before & (np.array(J['post_exit_kind']) == 'SL')].mean():.1f}%; "
          f"P(h1 through | TP before H1 close) {100 * h1ct[m & ex_before & (np.array(J['post_exit_kind']) == 'TP')].mean():.1f}%")
    w()

    # 4. D1 trend
    d1 = np.array([fnum(x) for x in J["d1_trend_al"]])
    for v in (-1, 0, 1):
        table(f"d1_trend_al={v}", d1 == v, popnames=("CORE", "ALLX"))
    diff("CORE d1 with(+1) minus against(-1), restricted to d1 in {-1,+1}", np.isin(d1, [-1, 1]), d1 == 1,
         popnames=("CORE", "ALLX"))
    diff("CORE BUY: d1 neutral minus non-neutral", (side > 0) & np.isfinite(d1), d1 == 0, popnames=("CORE", "ALLX"))

    # 5. H5: A1 node split
    h4f = np.array([fnum(x) for x in J["h4_411_fresh_same"]])
    mba = np.array([fnum(x) for x in J["min_breakA_to_T"]])
    mrt = np.array([fnum(x) for x in J["min_ready_to_T"]])
    node = h4f > 4
    table("node h4_411_fresh_same>4 & breakA>311", node & (mba > 311), popnames=("CORE", "ALLX"))
    table("node h4_411_fresh_same>4 & breakA<=311", node & (mba <= 311), popnames=("CORE", "ALLX"))
    diff("node: breakA<=311 minus >311", node & np.isfinite(mba), mba <= 311, popnames=("CORE", "ALLX"))
    # outcome-free cut: discovery median of min_breakA_to_T in ALLX (computed before looking at R)
    disc = np.isin(year, ["2023", "2024"])
    med = float(np.median(mba[allx & disc & np.isfinite(mba)]))
    w(f"discovery median min_breakA_to_T (ALLX) = {med:.1f} min")
    diff(f"whole pop: breakA<= {med:.0f} minus >", np.isfinite(mba), mba <= med, popnames=("CORE", "ALLX"))
    q1, q2 = np.percentile(mrt[allx & disc & np.isfinite(mrt)], [100 / 3, 200 / 3])
    w(f"discovery terciles min_ready_to_T (ALLX) = {q1:.0f} / {q2:.0f}")
    diff("min_ready_to_T bottom tercile minus top tercile", np.isfinite(mrt) & ((mrt <= q1) | (mrt > q2)), mrt <= q1,
         popnames=("CORE", "ALLX"))

    # 6. H4: higher rate WIN vs STOP_FAST ; NO_HTF_CONFLUENCE first-fail group
    hig = np.array([fnum(x) for x in J["higher"]])
    w("## higher=1 rate by path class (ALLX)")
    for y in YEARS:
        m = allx & (year == y)
        w(f"{y}: " + " ".join(f"{k} {100 * hig[m & (path == k)].mean():.1f}%" for k in ("WIN", "STOP_FAST", "STOP_REACT", "STOP_SLOW")))
    w()
    nohtf = np.array([x == "NO_HTF_CONFLUENCE" for x in J["first_fail_reason"]])
    table("first_fail_reason=NO_HTF_CONFLUENCE (fails only/first at higher)", nohtf, popnames=("ALL",))
    diff("higher=1 minus higher=0 (ALLX)", np.isfinite(hig), hig == 1, popnames=("ALLX",))

    # 7. AUC of coded concepts vs post_through (ALLX) + SE
    w("## AUC post_through (ALLX) for coded concepts; SE approx")
    for c in ("struct_fresh", "higher", "grade_cb", "b2_engulf", "b2_body_break", "ss_le3_any", "d1_trend_al", "hidden_gap_same"):
        x = np.array([fnum(v) for v in J[c]])
        parts = []
        for y in YEARS:
            m = allx & (year == y) & np.isfinite(thr)
            a = auc(x[m], thr[m].astype(int))
            n1 = int(thr[m].sum()); n0 = int(m.sum() - n1)
            parts.append(f"{y} {a:.3f}")
        w(f"{c}: " + " ".join(parts) + f" | null SE (continuous) ~ {np.sqrt((n1 + n0 + 1) / (12 * n1 * n0)):.3f}")
    w()
    # power of a 500 vs 500 split for through rate
    p0 = 0.47
    se = np.sqrt(2 * p0 * (1 - p0) / 500)
    w(f"through-rate diff, 500 vs 500, p=0.47: SE {100 * se:.1f}pp; 95% half-width {196 * se:.1f}pp; MDE(80% power) {100 * 2.8 * se:.1f}pp")
    rt0 = R[allx & (thr == 0)].mean(); rt1 = R[allx & (thr == 1)].mean()
    w(f"ALLX mean R through=0 {rt0:+.3f}, through=1 {rt1:+.3f}; 1pp of through ~ {(rt0 - rt1) / 100:.4f}R; "
      f"through shift needed to lift ALLX mean ({R[allx].mean():+.3f}) to 0: {100 * -R[allx].mean() / (rt0 - rt1):.1f}pp")
    w()

    # 8. overlap of CORE trades
    for p in ("CORE", "GRADED"):
        m = np.flatnonzero(pops[p])
        o = m[np.argsort(T[m], kind="stable")]
        tt, xx = T[o], texit[o]
        open_max = np.maximum.accumulate(xx)
        ov = np.r_[False, tt[1:] < open_max[:-1]]
        w(f"{p}: trades opened while an earlier trade of the same set was still open: {ov.sum()} / {len(o)} ({100 * ov.mean():.1f}%)")
    w()

    # 9. A1 SMD sign-stability vs chance
    w("## A1 SMD: features with same sign 4/4 years vs chance (1/8 of features)")
    with open(os.path.join(D, "A1_smd.csv"), encoding="utf-8") as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    from collections import Counter
    tot, st, big = Counter(), Counter(), Counter()
    for r in rows:
        k = (r["pop"], r["pair"])
        tot[k] += 1
        v = [fnum(r["smd_" + y]) for y in YEARS]
        if any(not np.isfinite(x) for x in v):
            continue
        if all(x > 0 for x in v) or all(x < 0 for x in v):
            st[k] += 1
            if min(abs(x) for x in v) >= 0.1:
                big[k] += 1
    for k in tot:
        w(f"{k}: {tot[k]} features, 4/4 same sign {st[k]} (chance ~{tot[k] / 8:.1f}), 4/4 and min|SMD|>=0.1: {big[k]}")
    w()

    # 10. A4 V1 vs V0 (CORE) paired, from a4/trades.csv
    with open(os.path.join(D, "a4", "trades.csv"), encoding="utf-8") as f:
        tr = list(csv.DictReader(f, delimiter=";"))
    v0 = {r["setup_id"]: r for r in tr if r["variant"] == "V0"}
    v1 = {r["setup_id"]: r for r in tr if r["variant"] == "V1"}
    w("## A4 V1 vs V0 (CORE): V1 net per year, and difference V1(all CORE, skipped=0R) - V0 with CI")
    sid = J["setup_id"]
    v1R = np.array([fnum(v1[s]["R"]) if v1[s]["status"] == "entry" else np.nan for s in sid])
    v1R0 = np.where(np.isfinite(v1R), v1R, 0.0)
    for p in ("CORE", "GRADED", "ALL"):
        parts = []
        for y in YEARS:
            m = pops[p] & (year == y)
            mm = m & np.isfinite(v1R)
            # paired per-candidate difference (skip = 0R) : sum-level comparison V1 total - V0 total, per candidate
            dd = v1R0[m] - R[m]
            lo, hi = boot_mean(dd, day[m])
            parts.append(f"{y}: V1 {cell(v1R[mm], day[mm], T[mm])} || per-cand (V1 w/ skip=0) - V0 {dd.mean():+.3f} [{lo:+.2f};{hi:+.2f}]")
        w(f"{p}: " + " | ".join(parts))
    w()
    # ACCURATE group (V3 no_fill) under V2: tautology check
    v2 = {r["setup_id"]: r for r in tr if r["variant"] == "V2"}
    v3 = {r["setup_id"]: r for r in tr if r["variant"] == "V3"}
    acc = [s for s in sid if v3[s]["status"] == "no_fill" and v2[s]["status"] == "entry"]
    ex = Counter(v2[s]["exit"] for s in acc)
    early_sl = 0
    for s in acc:
        if v2[s]["exit"] == "SL":
            dt = (ep([v2[s]["exit_t"]])[0] - ep([v2[s]["T"]])[0]) / 60
            if dt < 60:
                early_sl += 1
    w(f"ACCURATE (V3 no_fill, V2 entry) n={len(acc)} exits {dict(ex)}; V2 SL within 60 min of T: {early_sl}")
    w()

    # ---------------- M1-based reviewer checks
    spec = importlib.util.spec_from_file_location("route", os.path.join(ROOT, "scripts", "research-r411-causal-v2-route.py"))
    route = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(route)
    m1 = route.load_m1(route.COMMON)
    w(f"M1 bars {m1.n}")

    def sim(k, sd, fill, risk, first_min_win):
        T0 = int(m1.t[k])
        e = int(np.searchsorted(m1.t, T0 + 240 * 60, side="left"))
        sl, tp = fill - sd * risk, fill + sd * 2 * risk
        sp = m1.sp[k:e]
        hi = m1.h[k:e] + (sp if sd < 0 else 0.0)
        lo = m1.l[k:e] + (sp if sd < 0 else 0.0)
        if sd > 0:
            loss, win = lo <= sl, hi >= tp
        else:
            loss, win = hi >= sl, lo <= tp
        if not first_min_win:
            win = win.copy()
            win[0] = False
        ev = loss | win
        if ev.any():
            q = int(np.argmax(ev))
            return -1.0 if loss[q] else 2.0
        px = m1.c[e - 1] + (m1.sp[e - 1] if sd < 0 else 0.0)
        return float(sd * (px - fill) / risk)

    kT = np.searchsorted(m1.t, T)
    assert np.all(m1.t[kT] == T)
    # R1 replication
    rep = np.array([sim(int(kT[i]), side[i], B[i] + (m1.sp[kT[i]] if side[i] > 0 else 0.0), atr[i], False) for i in range(N)])
    w(f"R1 benchmark replication: |diff|<=1e-6 in {(np.abs(rep - R) <= 1e-6).sum()} / {N}")

    # R2 H2 first-minute leg
    cT = m1.c[kT]
    notbeyond = side * (B - cT) <= 0          # minute T closed not beyond B (label known at T+60)
    k1 = kT + 1
    gap = (m1.t[k1] - T) != 60
    fillM = np.where(side > 0, m1.o[k1] + m1.sp[k1], m1.o[k1])
    R2 = np.full(N, np.nan)
    for i in np.flatnonzero(notbeyond):
        R2[i] = sim(int(k1[i]), side[i], float(fillM[i]), atr[i], False)
    disp = side * (fillM - (B + np.where(side > 0, m1.sp[kT], 0.0))) / atr     # vs benchmark fill, ATR5 units
    w(f"R2 rows minute-T not beyond B: ALLX {(notbeyond & allx).sum()}, CORE {(notbeyond & core).sum()}; next minute not T+60: {(gap & notbeyond).sum()}")
    for p in ("ALLX", "CORE"):
        parts = []
        for y in YEARS:
            m = pops[p] & notbeyond & (year == y)
            dd = R2[m] - R[m]
            lo, hi = boot_mean(dd, day[m])
            crude_g = R2[m] + m1.sp[k1[m]] / atr[m]          # crude gross: add back one entry spread (not a re-sim)
            parts.append(f"{y}: B-fill {R[m].mean():+.3f} | real next-open {cell(R2[m], day[m], T[m])} | paired {dd.mean():+.3f} [{lo:+.2f};{hi:+.2f}] | "
                         f"fill worse by median {np.median(disp[m]):.2f} ATR5 | crude gross {crude_g.mean():+.3f}")
        w(f"{p}: " + " || ".join(parts))
    w()

    # R3 level signature inside each candidate (60 min, Bid), losing side = far wick; winning side = mirror
    v0far = {r["setup_id"]: fnum(r["far"]) for r in tr if r["variant"] == "V0"}
    far = np.array([v0far[s] for s in sid])
    h = np.abs(B - far)
    e60 = np.searchsorted(m1.t, T + 3600, side="left")
    # Variant a: losing side counts minute T (moves after the touch), winning side only from T+1
    #   (minute T high/low on the winning side may have printed BEFORE the touch) -> conservative for "B holds".
    # Variant b: both sides only from T+1.  Variant 0: both include minute T (biased toward winning side).
    def r3(variant):
        dn = np.zeros(N, bool)
        up = np.zeros(N, bool)
        fl = np.full(N, np.nan)
        for i in range(N):
            a, e = int(kT[i]), int(e60[i])
            lo, hi = m1.l[a:e], m1.h[a:e]
            if side[i] > 0:
                L, W = lo <= B[i] - h[i], hi >= B[i] + h[i]
            else:
                L, W = hi >= B[i] + h[i], lo <= B[i] - h[i]
            L, W = L.copy(), W.copy()
            if variant in ("a", "b"):
                W[0] = False
            if variant == "b":
                L[0] = False
            dn[i], up[i] = L.any(), W.any()
            if L.any() or W.any():
                qL = int(np.argmax(L)) if L.any() else 10 ** 9
                qW = int(np.argmax(W)) if W.any() else 10 ** 9
                fl[i] = 1.0 if qL < qW else (0.0 if qW < qL else 1.0)   # same minute -> count as losing (pessimistic)
        return dn, up, fl

    for variant in ("0", "a", "b"):
        dn, up, first_loss = r3(variant)
        w(f"## R3[{variant}] within 60 min from T: P(Bid passes far wick, losing side) vs P(passes B by same height, winning side); "
          f"first-hit losing share with day-bootstrap CI")
        for p in ("CORE", "ALL"):
            parts = []
            for y in YEARS + ["TOT"]:
                m = pops[p] & ((year == y) if y in YEARS else np.ones(N, bool))
                fl = first_loss[m]
                ok = np.isfinite(fl)
                l2, h2 = boot_mean(fl[ok], day[m][ok])
                parts.append(f"{y}: lose {100 * dn[m].mean():.1f}% win {100 * up[m].mean():.1f}% "
                             f"first-lose {100 * fl[ok].mean():.1f}% [{100 * l2:.1f};{100 * h2:.1f}] (n{ok.sum()})")
            w(f"{p}: " + " | ".join(parts))
        for sname, sv in (("BUY", 1), ("SELL", -1)):
            parts = []
            for y in YEARS:
                m = pops["ALL"] & (year == y) & (side == sv)
                fl = first_loss[m]
                fl = fl[np.isfinite(fl)]
                parts.append(f"{y}: lose {100 * dn[m].mean():.1f}% win {100 * up[m].mean():.1f}% first-lose {100 * fl.mean():.1f}%")
            w(f"ALL {sname}: " + " | ".join(parts))
        w()

    with open(os.path.join(D, "review_stats_numbers.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(OUT) + "\n")


if __name__ == "__main__":
    main()
