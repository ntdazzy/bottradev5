#!/usr/bin/env python3
"""R411 causal-v2, doc 38 / A2: is 'B does not hold' (post_through / STOP_FAST) predictable at decision time T?

Diagnosis only. No rule change, no threshold tuning, never sends orders. No git, no MT5.
Input : local/r411-causal-v2-r38/joined.csv (verified: 4,897 M15 candidates x 220 columns)
        M1 Bid bars (BotVang, via route.load_m1) for a few extra causal features and post-T diagnostics
        tick 2026 results: Common/Files/R411/causal_v2_tick_v2_d0_s0.csv + local/r411-causal-v2-route/run1/tick_input_map.csv
Output: local/r411-causal-v2-r38/A2-through-predictability.md, A2_results.json, A2_univariate_auc.csv

Causality (decision time T = open time of the entry M1 minute):
  - decision features = joined.csv columns without the post_ prefix (verified known at T, verify_report.md)
    + DERIVED features below, built only from data with known_at <= T:
      M1 bar usable iff open + 60 <= T; a candidate's through is known at post_through_known (M5 close);
      a candidate's exit is known at post_t_exit + 60.
  - labels (post_*) are used ONLY as outcomes.
  - flags: 'artifact' = predicts the label by its construction (not by market); 'borderline' = uses the first
    tick of minute T (open5_i when T opens the M5 bar); 'raw' = price-unit scale (not comparable across years).
    These are reported but never enter the multivariate models.
Split : DISCOVERY 2023+2024, VALIDATION 2025, HOLDOUT 2026 (Jan-Sep) + tick 2026.
Stats : per year n, mean R, win rate, max DD (R, trades in time order), 95% CI by bootstrap over DAYS
        (numpy default_rng(38), 2000 reps). AUC CIs use the same day bootstrap.

Usage: python -B scripts/research-r411-causal-v2-r38-a2-through.py
"""
from __future__ import annotations

import csv
import importlib.util
import json
import os
import sys
import time as _time
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
COMMON = Path(os.environ.get("APPDATA", "")) / "MetaQuotes" / "Terminal" / "Common" / "Files"
OUT = ROOT / "local" / "r411-causal-v2-r38"
JOINED = OUT / "joined.csv"
MD = OUT / "A2-through-predictability.md"
RES_JSON = OUT / "A2_results.json"
AUC_CSV = OUT / "A2_univariate_auc.csv"
TICK = COMMON / "R411" / "causal_v2_tick_v2_d0_s0.csv"
TICK_MAP = ROOT / "local" / "r411-causal-v2-route" / "run1" / "tick_input_map.csv"
YEARS = (2023, 2024, 2025, 2026)
DISC = (2023, 2024)
SEED, REPS = 38, 2000
NULL_PERM = 1000        # univariate max-statistic null (labels shuffled within year)
NULL_MODEL = 300        # full model pipeline null (labels shuffled within year)
K_FEAT = 8              # logistic: at most 8 features, chosen on DISCOVERY only
CORR_MAX = 0.70         # redundancy filter (|Spearman| on DISCOVERY rows)
MIN_CLASS = 30          # AUC needs >= 30 positives and >= 30 negatives in the year
NAN = float("nan")

TESTS: dict[str, int] = {}


def count(key: str, k: int = 1) -> None:
    TESTS[key] = TESTS.get(key, 0) + k


def _load_route():
    spec = importlib.util.spec_from_file_location("r411_route_v2", ROOT / "scripts" / "research-r411-causal-v2-route.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


RT = _load_route()


# ---------------------------------------------------------------- data
EXCLUDE = {  # identifiers, times, strings, population/sequence bookkeeping, QA flags, duplicates
    "setup_id", "tf", "side", "A", "B", "ready_at", "touch_bar", "touch_m1", "entry_how", "T", "year", "m5_i_time",
    "zones_cb", "pt_touched_zones", "road_tf", "road_level", "road_pivot_t", "close5_prev", "open5_i",
    "fail_pre_cb", "fail_pre_pt", "first_fail_reason", "dedup_spec_kept", "dedup_chain_kept", "core_chain",
    "risk_scale", "rg_count", "rg_rate", "chk_replay_ok", "warmup_short", "zone_far_atr", "ext_since_Abreak",
    "fill_proxy", "session", "h1_trend", "h4_trend", "d1_trend", "h1_411_last_state", "h4_411_last_state",
    "path_opp_near_tf", "fresh_after_T",
}
RAW = {"atr_prev", "sp_prev", "atr_h1", "r6", "r24", "road_dist"}
NON_MONO = {"hour", "dow"}
BORDERLINE = {"approach"}


def load_joined():
    with open(JOINED, encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f, delimiter=";")
        head = next(rd)
        rows = list(rd)
    T = [RT.pt(r[head.index("T")]) for r in rows]
    sid = [r[head.index("setup_id")] for r in rows]
    order = sorted(range(len(rows)), key=lambda i: (T[i], sid[i]))     # time order for DD
    rows = [rows[i] for i in order]
    cols = {h: [r[i] for r in rows] for i, h in enumerate(head)}
    return head, cols


def to_num(vals):
    out = np.empty(len(vals))
    for i, v in enumerate(vals):
        out[i] = float(v) if v != "" else NAN
    return out


def is_numeric(vals) -> bool:
    for v in vals:
        if v == "":
            continue
        try:
            float(v)
        except ValueError:
            return False
    return True


class D:
    pass


def build():
    t0 = _time.time()
    head, cols = load_joined()
    d = D()
    n = len(cols["setup_id"])
    d.n = n
    d.sid = np.array(cols["setup_id"])
    d.T = np.array([RT.pt(s) for s in cols["T"]], dtype=np.int64)
    d.year = to_num(cols["year"]).astype(int)
    d.day = d.T // 86400
    d.side = np.where(np.array(cols["side"]) == "BUY", 1, -1)
    d.B = to_num(cols["B"])
    d.atr = to_num(cols["atr_prev"])
    d.R = to_num(cols["post_result_R"])
    d.through = to_num(cols["post_through"])
    d.path = np.array(cols["post_path"])
    d.stop_fast = (d.path == "STOP_FAST").astype(float)
    d.core = to_num(cols["core_cb"]) == 1
    d.graded = to_num(cols["grade_cb"]) == 1
    d.fat = to_num(cols["fresh_after_T"]) == 1
    d.allc = ~d.fat
    d.through_known = np.array([RT.pt(s) for s in cols["post_through_known"]], dtype=np.int64)
    d.t_exit = np.array([RT.pt(s) for s in cols["post_t_exit"]], dtype=np.int64)
    assert np.all(d.through_known > d.T) and np.all(d.t_exit >= d.T)

    feats: dict[str, np.ndarray] = {}
    flag: dict[str, str] = {}
    for h in head:
        if h.startswith("post_") or h in EXCLUDE:
            continue
        if not is_numeric(cols[h]):
            raise SystemExit(f"unexpected non-numeric decision column {h}")
        feats[h] = to_num(cols[h])
        flag[h] = "raw" if h in RAW else "nonmono" if h in NON_MONO else "borderline" if h in BORDERLINE else "joined"

    def onehot(col, prefix, levels=None):
        v = np.array(cols[col])
        for lv in (levels or sorted(set(v) - {""})):
            name = f"{prefix}_{lv}"
            feats[name] = np.where(v == "", NAN, (v == lv).astype(float))
            flag[name] = "onehot"

    feats["side_buy"] = (d.side > 0).astype(float)
    flag["side_buy"] = "onehot"
    feats["entry_touch_m1"] = (np.array(cols["entry_how"]) == "touch_m1").astype(float)
    flag["entry_touch_m1"] = "onehot"
    onehot("session", "sess")
    onehot("h1_411_last_state", "h1st")
    onehot("h4_411_last_state", "h4st")
    onehot("path_opp_near_tf", "pathtf")
    onehot("road_tf", "roadtf")
    hour = feats["hour"]
    feats["h_rollover"] = ((hour >= 21) & (hour <= 23)).astype(float)
    feats["h_asia_open"] = (hour <= 1).astype(float)
    flag["h_rollover"] = flag["h_asia_open"] = "derived"

    # ---- derived from joined columns known at T
    c5 = to_num(cols["close5_prev"])
    o5 = to_num(cols["open5_i"])
    m5t = np.array([RT.pt(s) for s in cols["m5_i_time"]], dtype=np.int64)
    feats["c5prev_dist_atr"] = d.side * (c5 - d.B) / d.atr                      # last CLOSED M5 close vs B
    od = d.side * (o5 - d.B) / d.atr
    od[m5t == d.T] = NAN                                                         # open5 = first tick of minute T -> not used
    feats["open5_dist_atr"] = od
    feats["min_in_m5"] = (d.T - m5t) / 60.0                                      # minute of T inside its M5 bar
    flag["c5prev_dist_atr"] = flag["open5_dist_atr"] = "derived"
    flag["min_in_m5"] = "artifact"

    # ---- rolling 'regime' of earlier candidates, only outcomes already known at T
    def rolling(known_t, val, k):
        o = np.argsort(known_t, kind="stable")
        kt, cs = known_t[o], np.r_[0.0, np.cumsum(val[o])]
        m = np.searchsorted(kt, d.T, side="right")                               # outcomes known at or before T
        out = np.full(n, NAN)
        ok = m >= k
        out[ok] = (cs[m[ok]] - cs[m[ok] - k]) / k
        return out, int(m.max())
    feats["rt_through20"], _ = rolling(d.through_known, d.through, 20)
    feats["rt_through50"], _ = rolling(d.through_known, d.through, 50)
    feats["rt_stopfast20"], _ = rolling(d.t_exit + 60, d.stop_fast, 20)
    for k in ("rt_through20", "rt_through50", "rt_stopfast20"):
        flag[k] = "derived"
    # causality self-check: no candidate's own outcome can be inside its window
    assert np.all(d.through_known > d.T) and np.all(d.t_exit + 60 > d.T)

    # ---- M1-based features (strict: bar with open + 60 <= T) and post-T diagnostics
    m1 = RT.load_m1(COMMON)
    kT = np.searchsorted(m1.t, d.T)
    assert np.all(m1.t[kT] == d.T)
    kp = kT - 1
    assert np.all(m1.t[kp] + 60 <= d.T)
    feats["c1prev_dist_atr"] = d.side * (m1.c[kp] - d.B) / d.atr
    feats["m1_prev_range_atr"] = (m1.h[kp] - m1.l[kp]) / d.atr
    feats["m1_gap_before_T"] = (d.T - m1.t[kp] > 60).astype(float)
    for k in ("c1prev_dist_atr", "m1_prev_range_atr", "m1_gap_before_T"):
        flag[k] = "derived"
    d.post_open_beyond = (d.side * (d.B - m1.o[kT]) > 0).astype(float)          # minute T opened beyond B (label only)
    k5 = np.searchsorted(m1.t, d.T + 240, side="right") - 1                      # last minute with open <= T+4 min
    assert np.all(k5 >= kT)
    d.through_fix5 = (d.side * (d.B - m1.c[k5]) > 0).astype(float)              # close 5 min after T beyond B (label)
    d.post_m1T_close_beyond = (d.side * (d.B - m1.c[kT]) > 0).astype(float)      # minute T itself closed beyond B
    del m1

    d.feats, d.flag = feats, flag
    d.fnames = list(feats.keys())
    d.X = np.column_stack([feats[f] for f in d.fnames])
    d.build_s = _time.time() - t0
    return d


# ---------------------------------------------------------------- statistics
def avg_rank(x):
    o = np.argsort(x, kind="mergesort")
    xs = x[o]
    b = np.r_[True, xs[1:] != xs[:-1]]
    gid = np.cumsum(b) - 1
    st = np.flatnonzero(b)
    en = np.r_[st[1:], len(xs)]
    r = np.empty(len(x))
    r[o] = ((st + en - 1) / 2.0 + 1.0)[gid]
    return r


def auc(x, y):
    v = ~np.isnan(x)
    x, y = x[v], y[v]
    n1 = y.sum()
    n0 = len(y) - n1
    if n1 < 1 or n0 < 1:
        return NAN
    r = avg_rank(x)
    return float((r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def boot_w(day, seed=SEED, reps=REPS):
    u, inv = np.unique(day, return_inverse=True)
    rng = np.random.default_rng(seed)
    cnt = rng.multinomial(len(u), np.full(len(u), 1.0 / len(u)), size=reps)
    return cnt[:, inv].astype(np.float64)


def auc_ci(x, y, day):
    v = ~np.isnan(x)
    x, y, day = x[v], y[v], day[v]
    if y.sum() < 1 or (1 - y).sum() < 1:
        return NAN, NAN
    W = boot_w(day)
    o = np.argsort(x, kind="mergesort")
    xs, ys, W = x[o], y[o], W[:, o]
    st = np.flatnonzero(np.r_[True, xs[1:] != xs[:-1]])
    P = np.add.reduceat(W * ys, st, axis=1)
    N = np.add.reduceat(W * (1 - ys), st, axis=1)
    cumN = np.cumsum(N, axis=1) - N
    den = P.sum(1) * N.sum(1)
    a = (P * (cumN + 0.5 * N)).sum(1) / np.where(den > 0, den, NAN)
    lo, hi = np.nanpercentile(a, [2.5, 97.5])
    return float(lo), float(hi)


def maxdd(r):
    eq = np.cumsum(r)
    peak = np.maximum.accumulate(np.r_[0.0, eq])[1:]
    return float(max(0.0, (peak - eq).max())) if len(r) else 0.0


def rstats(R, day, extra=None):
    n = len(R)
    if n == 0:
        return {"n": 0}
    W = boot_w(day)
    m = (W @ R) / W.sum(1)
    lo, hi = np.percentile(m, [2.5, 97.5])
    out = {"n": int(n), "mean": float(R.mean()), "win": float((R > 0).mean()), "dd": maxdd(R),
           "lo": float(lo), "hi": float(hi)}
    if extra:
        out.update(extra)
    return out


def pop_stats(d, mask, label=None):
    """Per year + all-years stats of benchmark R for rows in mask (time order kept)."""
    res = {}
    for y in YEARS + ("all",):
        mm = mask if y == "all" else mask & (d.year == y)
        ex = {}
        if mm.any():
            ex = {"through": float(d.through[mm].mean()), "stop_fast": float(d.stop_fast[mm].mean())}
        res[str(y)] = rstats(d.R[mm], d.day[mm], ex)
    count("money_groups", 4)
    return res


# ---------------------------------------------------------------- univariate AUC
def rank_mats(d, mask):
    """Per year: (rows idx, rank matrix with NaN) on population mask. Ranks don't depend on labels."""
    out = {}
    for y in YEARS:
        idx = np.flatnonzero(mask & (d.year == y))
        Xy = d.X[idx]
        Rm = np.full(Xy.shape, NAN)
        for j in range(Xy.shape[1]):
            v = ~np.isnan(Xy[:, j])
            if v.sum() > 1:
                Rm[v, j] = avg_rank(Xy[v, j])
        out[y] = (idx, Rm)
    return out


def aucs_from_ranks(Rm, y):
    V = ~np.isnan(Rm)
    Rz = np.where(V, Rm, 0.0)
    n1 = V.T @ y
    nv = V.sum(0)
    n0 = nv - n1
    S = Rz.T @ y
    with np.errstate(invalid="ignore", divide="ignore"):
        a = (S - n1 * (n1 + 1) / 2) / (n1 * n0)
    a[(n1 < MIN_CLASS) | (n0 < MIN_CLASS)] = NAN
    return a


def stab_score(A):
    """A: (n_years, F) AUCs. min |AUC-0.5| over years if every year has the same sign, else 0 (NaN if missing)."""
    dlt = A - 0.5
    same = (np.all(dlt > 0, axis=0) | np.all(dlt < 0, axis=0))
    s = np.where(same, np.abs(dlt).min(axis=0), 0.0)
    s[np.any(np.isnan(A), axis=0)] = NAN
    return s


def univariate(d, mask, label, rm, rng, nperm=NULL_PERM):
    A = np.vstack([aucs_from_ranks(rm[y][1], label[rm[y][0]]) for y in YEARS])
    count("univariate_auc", int(np.isfinite(A).sum()))
    s_all = stab_score(A)
    s_disc = stab_score(A[:2])
    # null: shuffle labels within year, recompute every feature, keep the best score
    null_max, null_max_disc, null_consist = [], [], []
    for _ in range(nperm):
        Ap = np.vstack([aucs_from_ranks(rm[y][1], rng.permutation(label[rm[y][0]])) for y in YEARS])
        sp = stab_score(Ap)
        null_max.append(np.nanmax(sp))
        null_max_disc.append(np.nanmax(stab_score(Ap[:2])))
        null_consist.append(int(np.nansum(sp > 0)))
    return {"A": A, "s_all": s_all, "s_disc": s_disc,
            "null_max_p95": float(np.percentile(null_max, 95)), "null_max_med": float(np.median(null_max)),
            "null_max_disc_p95": float(np.percentile(null_max_disc, 95)),
            "null_consist_mean": float(np.mean(null_consist)), "null_consist_p95": float(np.percentile(null_consist, 95)),
            "null_consist_p05": float(np.percentile(null_consist, 5)),
            "n_consist": int(np.nansum(s_all > 0)), "n_valid": int(np.isfinite(s_all).sum())}


# ---------------------------------------------------------------- models
def model_eligible(d, disc_mask):
    el = []
    for j, f in enumerate(d.fnames):
        if d.flag[f] in ("raw", "nonmono", "borderline", "artifact"):
            continue
        x = d.X[disc_mask, j]
        v = ~np.isnan(x)
        if v.mean() < 0.80:
            continue
        u = np.unique(x[v])
        if len(u) < 2:
            continue
        if len(u) == 2 and min((x[v] == u[0]).mean(), (x[v] == u[1]).mean()) < 0.02:
            continue
        el.append(j)
    return np.array(el)


class Prep:
    """Clip at DISCOVERY p1/p99, z-score with DISCOVERY mean/sd, NaN -> 0 (= discovery mean)."""
    def __init__(self, X):
        self.lo = np.nanpercentile(X, 1, axis=0)
        self.hi = np.nanpercentile(X, 99, axis=0)
        Xc = np.clip(X, self.lo, self.hi)
        self.mu = np.nanmean(Xc, axis=0)
        self.sd = np.nanstd(Xc, axis=0)
        self.sd[~(self.sd > 0)] = 1.0

    def __call__(self, X):
        Z = (np.clip(X, self.lo, self.hi) - self.mu) / self.sd
        return np.where(np.isnan(Z), 0.0, Z)


def fit_logit(Z, y, l2=1e-3, iters=100):
    Xd = np.c_[np.ones(len(Z)), Z]
    beta = np.zeros(Xd.shape[1])
    pen = np.full(Xd.shape[1], l2)
    pen[0] = 0.0
    for _ in range(iters):
        p = 1.0 / (1.0 + np.exp(-(Xd @ beta)))
        w = p * (1 - p)
        H = Xd.T @ (Xd * w[:, None]) + np.diag(pen)
        g = Xd.T @ (y - p) - pen * beta
        step = np.linalg.solve(H, g)
        beta += step
        if np.abs(step).max() < 1e-8:
            break
    return beta


def predict_logit(beta, Z):
    return 1.0 / (1.0 + np.exp(-(np.c_[np.ones(len(Z)), Z] @ beta)))


def spearman_matrix(X):
    Xm = np.where(np.isnan(X), np.nanmedian(X, axis=0), X)
    Rk = np.column_stack([avg_rank(Xm[:, j]) for j in range(Xm.shape[1])])
    return np.corrcoef(Rk, rowvar=False)


def select(score_disc, el, C):
    """Greedy: best DISCOVERY score first, skip |Spearman| > CORR_MAX with already chosen. score 0 = sign flips."""
    order = sorted([j for j in el if np.isfinite(score_disc[j]) and score_disc[j] > 0], key=lambda j: -score_disc[j])
    pos = {j: k for k, j in enumerate(el)}
    chosen = []
    for j in order:
        if all(abs(C[pos[j], pos[c]]) <= CORR_MAX for c in chosen):
            chosen.append(j)
        if len(chosen) == K_FEAT:
            break
    return chosen


def gini(p):
    return 2 * p * (1 - p)


def best_split(Xi, y, cuts, min_leaf):
    """Xi: (n, F) imputed; cuts: list of arrays. Returns (gain, f, cut)."""
    n = len(y)
    p0 = y.mean()
    best = (0.0, None, None)
    for f in range(Xi.shape[1]):
        c = cuts[f]
        if len(c) == 0:
            continue
        L = Xi[:, f][:, None] <= c[None, :]
        nl = L.sum(0)
        nr = n - nl
        ok = (nl >= min_leaf) & (nr >= min_leaf)
        if not ok.any():
            continue
        yl = (L * y[:, None]).sum(0)
        pl = yl / np.maximum(nl, 1)
        pr = (y.sum() - yl) / np.maximum(nr, 1)
        gain = gini(p0) - (nl * gini(pl) + nr * gini(pr)) / n
        gain[~ok] = -1
        k = int(np.argmax(gain))
        if gain[k] > best[0]:
            best = (float(gain[k]), f, float(c[k]))
    return best


def fit_tree(Xi, y, cuts):
    n = len(y)
    g, f, c = best_split(Xi, y, cuts, int(0.10 * n))
    if f is None:
        return {"root": None, "p": float(y.mean())}
    L = Xi[:, f] <= c
    kids = []
    for m in (L, ~L):
        g2, f2, c2 = best_split(Xi[m], y[m], cuts, int(0.05 * n))
        if f2 is None:
            kids.append({"f": None, "p": float(y[m].mean()), "n": int(m.sum())})
        else:
            m2 = Xi[m][:, f2] <= c2
            kids.append({"f": f2, "c": c2, "pl": float(y[m][m2].mean()), "pr": float(y[m][~m2].mean()),
                         "nl": int(m2.sum()), "nr": int((~m2).sum())})
    return {"root": (f, c), "kids": kids, "p": float(y.mean())}


def predict_tree(t, Xi):
    if t["root"] is None:
        return np.full(len(Xi), t["p"])
    f, c = t["root"]
    out = np.empty(len(Xi))
    L = Xi[:, f] <= c
    for m, k in ((L, t["kids"][0]), (~L, t["kids"][1])):
        if k["f"] is None:
            out[m] = k["p"]
        else:
            m2 = Xi[:, k["f"]] <= k["c"]
            out[m & m2] = k["pl"]
            out[m & ~m2] = k["pr"]
    return out


class Pipeline:
    """Everything that is fixed on DISCOVERY rows of the training population (ALLC)."""
    def __init__(self, d, train_mask):
        self.d = d
        self.disc = train_mask & np.isin(d.year, DISC)
        self.el = model_eligible(d, self.disc)
        Xe = d.X[:, self.el]
        self.prep = Prep(Xe[self.disc])
        self.Z = self.prep(Xe)
        self.C = spearman_matrix(Xe[self.disc])
        med = np.nanmedian(Xe[self.disc], axis=0)
        self.Xi = np.where(np.isnan(Xe), med, Xe)
        q = np.nanquantile(self.Xi[self.disc], np.linspace(0.1, 0.9, 9), axis=0)
        self.cuts = [np.unique(q[:, j]) for j in range(len(self.el))]
        self.cuts = [c[c < self.Xi[self.disc, j].max()] for j, c in enumerate(self.cuts)]
        self.rm = {y: rank_mats_sub(d, train_mask, y, self.el) for y in DISC}

    def disc_scores(self, y):
        A = np.vstack([aucs_from_ranks(self.rm[yr][1], y[self.rm[yr][0]]) for yr in DISC])
        return stab_score(A), A

    def run(self, y):
        """Select on DISCOVERY, fit logistic + depth-2 tree on DISCOVERY. Returns scores for every row."""
        s_disc, A = self.disc_scores(y)
        full = np.full(len(self.d.fnames), NAN)
        full[self.el] = s_disc
        chosen_pos = select(s_disc, list(range(len(self.el))), self.C)
        beta = fit_logit(self.Z[self.disc][:, chosen_pos], y[self.disc]) if chosen_pos else None
        p_log = predict_logit(beta, self.Z[:, chosen_pos]) if chosen_pos else np.full(self.d.n, y[self.disc].mean())
        tree = fit_tree(self.Xi[self.disc], y[self.disc], self.cuts)
        p_tree = predict_tree(tree, self.Xi)
        return {"chosen": [int(self.el[k]) for k in chosen_pos], "chosen_pos": chosen_pos, "beta": beta,
                "p_log": p_log, "tree": tree, "p_tree": p_tree, "A_disc": A}


def rank_mats_sub(d, mask, y, el):
    idx = np.flatnonzero(mask & (d.year == y))
    Xy = d.X[idx][:, el]
    Rm = np.full(Xy.shape, NAN)
    for j in range(Xy.shape[1]):
        v = ~np.isnan(Xy[:, j])
        if v.sum() > 1:
            Rm[v, j] = avg_rank(Xy[v, j])
    return idx, Rm


def perm_within_year(d, y, rng):
    out = y.copy()
    for yr in YEARS:
        idx = np.flatnonzero(d.year == yr)
        out[idx] = y[rng.permutation(idx)]
    return out


def eval_auc(d, score, y, mask, ci=True):
    res = {}
    for yr in YEARS:
        m = mask & (d.year == yr)
        a = auc(score[m], y[m])
        lo, hi = auc_ci(score[m], y[m], d.day[m]) if ci else (NAN, NAN)
        res[str(yr)] = {"n": int(m.sum()), "rate": float(y[m].mean()), "auc": a, "lo": lo, "hi": hi}
    count("model_auc", len(YEARS))
    return res


# ---------------------------------------------------------------- tick 2026
def load_tick(d):
    if not TICK.exists() or not TICK_MAP.exists():
        return None
    with open(TICK_MAP, encoding="utf-8-sig", newline="") as f:
        mp = {r["id"]: r for r in csv.DictReader(f, delimiter=";")}
    with open(TICK, encoding="utf-8-sig", newline="") as f:
        res = list(csv.DictReader(f, delimiter=";"))
    pos = {s: i for i, s in enumerate(d.sid)}
    tick = np.full(d.n, NAN)
    matched = missing = unmatched = 0
    for r in res:
        m = mp.get(r["id"])
        if m is None or m["setup_id"] not in pos:
            unmatched += 1
            continue
        i = pos[m["setup_id"]]
        assert RT.pt(m["T"]) == d.T[i] and abs(float(m["level"]) - d.B[i]) < 1e-6
        if r["status"] == "missing":
            missing += 1
            continue
        tick[i] = float(r["tick_r"])
        matched += 1
    return {"tick": tick, "matched": matched, "missing": missing, "unmatched": unmatched}


# ---------------------------------------------------------------- formatting
def vn(x, nd=3, sign=True):
    if x is None or (isinstance(x, float) and not np.isfinite(x)):
        return "–"
    s = f"{x:+.{nd}f}" if sign else f"{x:.{nd}f}"
    return s.replace("-", "−").replace(".", ",")


def pct(x, nd=1):
    if x is None or not np.isfinite(x):
        return "–"
    return f"{100 * x:.{nd}f}%".replace(".", ",")


def yl(y):
    return "cả kỳ" if str(y) == "all" else str(y)


def a3(x):
    return vn(x, 3, sign=False)


def stat_row(label, s):
    if s.get("n", 0) == 0:
        return f"| {label} | 0 | – | – | – | – |"
    return (f"| {label} | {s['n']} | {vn(s['mean'])} | {pct(s['win'])} | {vn(s['dd'], 1, False)} | "
            f"[{vn(s['lo'])}; {vn(s['hi'])}] |")


def stat_table(title_rows):
    lines = ["| Nhóm / năm | n | R TB | Thắng | Sụt vốn (R) | KTC 95% |", "|---|---|---|---|---|---|"]
    for label, s in title_rows:
        lines.append(stat_row(label, s))
    return lines


# ---------------------------------------------------------------- main
def main() -> int:
    t_start = _time.time()
    d = build()
    print(f"build {d.build_s:.1f}s, features={len(d.fnames)}, rows={d.n}")
    rng = np.random.default_rng(SEED)
    pops = {"ALLC": d.allc, "CORE": d.core, "GRADED": d.graded, "ALL": np.ones(d.n, bool)}
    labels = {"through": d.through, "stop_fast": d.stop_fast, "through_fix5": d.through_fix5}
    R = {"n_features": len(d.fnames), "flags": d.flag}

    # ---- 0. baseline per population
    R["baseline"] = {p: pop_stats(d, m) for p, m in pops.items()}
    R["baseline_fat"] = pop_stats(d, d.fat)

    # ---- 1. univariate AUC on ALLC (and CORE for the reported features)
    rm_allc = rank_mats(d, d.allc)
    rm_core = rank_mats(d, d.core)
    uni = {}
    for ln in ("through", "stop_fast", "through_fix5"):
        uni[ln] = univariate(d, d.allc, labels[ln], rm_allc, rng)
        uni[ln]["A_core"] = np.vstack([aucs_from_ranks(rm_core[y][1], labels[ln][rm_core[y][0]]) for y in YEARS])
        count("univariate_auc_core", int(np.isfinite(uni[ln]["A_core"]).sum()))
        print(f"univariate {ln}: consistent 4/4 = {uni[ln]['n_consist']} of {uni[ln]['n_valid']} "
              f"(null mean {uni[ln]['null_consist_mean']:.1f}, p95 {uni[ln]['null_consist_p95']:.0f}); "
              f"null max score p95 = {uni[ln]['null_max_p95']:.4f}")
    # csv with everything
    with open(AUC_CSV, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";")
        hdr = ["feature", "flag", "coverage_allc"]
        for ln in uni:
            hdr += [f"{ln}_auc_{y}" for y in YEARS] + [f"{ln}_core_auc_{y}" for y in YEARS] + \
                   [f"{ln}_score_all", f"{ln}_score_disc"]
        w.writerow(hdr)
        for j, fn in enumerate(d.fnames):
            row = [fn, d.flag[fn], f"{np.isfinite(d.X[d.allc, j]).mean():.3f}"]
            for ln, u in uni.items():
                row += [f"{u['A'][k, j]:.4f}" for k in range(4)] + [f"{u['A_core'][k, j]:.4f}" for k in range(4)]
                row += [f"{u['s_all'][j]:.4f}", f"{u['s_disc'][j]:.4f}"]
            w.writerow(row)

    def top_by(u, key, k):
        s = np.where(np.isfinite(u[key]), u[key], -1)
        return [int(j) for j in np.argsort(-s, kind="stable")[:k] if s[j] > 0]

    R["univariate"] = {}
    for ln, u in uni.items():
        top_all = top_by(u, "s_all", 15)
        top_disc = top_by(u, "s_disc", 10)
        rows = {}
        for j in sorted(set(top_all) | set(top_disc)):
            fn = d.fnames[j]
            per = {}
            for k, y in enumerate(YEARS):
                m = d.allc & (d.year == y)
                lo, hi = auc_ci(d.X[m, j], labels[ln][m], d.day[m])
                per[str(y)] = {"auc": float(u["A"][k, j]), "lo": lo, "hi": hi, "core": float(u["A_core"][k, j])}
            rows[fn] = {"flag": d.flag[fn], "s_all": float(u["s_all"][j]), "s_disc": float(u["s_disc"][j]),
                        "per": per}
        R["univariate"][ln] = {"top_all": [d.fnames[j] for j in top_all], "top_disc": [d.fnames[j] for j in top_disc],
                               "rows": rows, "n_consist": u["n_consist"], "n_valid": u["n_valid"],
                               "null_consist_mean": u["null_consist_mean"], "null_consist_p95": u["null_consist_p95"],
                               "null_consist_p05": u["null_consist_p05"],
                               "null_max_p95": u["null_max_p95"], "null_max_med": u["null_max_med"],
                               "null_max_disc_p95": u["null_max_disc_p95"],
                               "n_above_null": int(np.nansum(u["s_all"] > u["null_max_p95"])),
                               "n_disc_above_null": int(np.nansum(u["s_disc"] > u["null_max_disc_p95"]))}
    # sign-agreement of DISCOVERY-chosen features in VALIDATION / HOLDOUT (all features with s_disc > 0)
    for ln, u in uni.items():
        js = [j for j in range(len(d.fnames)) if np.isfinite(u["s_disc"][j]) and u["s_disc"][j] > 0]
        sgn = np.sign(u["A"][0, js] - 0.5)
        agree25 = float(np.mean(np.sign(u["A"][2, js] - 0.5) == sgn)) if js else NAN
        agree26 = float(np.mean(np.sign(u["A"][3, js] - 0.5) == sgn)) if js else NAN
        R["univariate"][ln]["disc_consistent_n"] = len(js)
        R["univariate"][ln]["disc_sign_agree_2025"] = agree25
        R["univariate"][ln]["disc_sign_agree_2026"] = agree26
        # same for top 10 discovery
        jt = top_by(u, "s_disc", 10)
        if jt:
            sg = np.sign(u["A"][0, jt] - 0.5)
            R["univariate"][ln]["top10_agree_2025"] = int(np.sum(np.sign(u["A"][2, jt] - 0.5) == sg))
            R["univariate"][ln]["top10_agree_2026"] = int(np.sum(np.sign(u["A"][3, jt] - 0.5) == sg))
            R["univariate"][ln]["top10_mean_dist_disc"] = float(np.mean(np.abs(u["A"][:2, jt] - 0.5)))
            R["univariate"][ln]["top10_mean_signed_2025"] = float(np.mean((u["A"][2, jt] - 0.5) * sg))
            R["univariate"][ln]["top10_mean_signed_2026"] = float(np.mean((u["A"][3, jt] - 0.5) * sg))
    print(f"univariate done ({_time.time() - t_start:.0f}s)")

    # ---- 2. models (train on ALLC DISCOVERY), evaluate per year on ALLC / CORE / GRADED
    pipe = Pipeline(d, d.allc)
    R["model_eligible"] = [d.fnames[j] for j in pipe.el]
    models = {}
    for ln in ("through", "stop_fast", "through_fix5"):
        y = labels[ln]
        out = pipe.run(y)
        count("models_fitted", 2)
        ev = {}
        for kind in ("p_log", "p_tree"):
            ev[kind] = {p: eval_auc(d, out[kind], y, pops[p]) for p in ("ALLC", "CORE", "GRADED")}
        # null: shuffle labels within year (all years), redo selection + fit, evaluate on ALLC
        nl = {"p_log": {str(yr): [] for yr in ("disc",) + YEARS[2:]}, "p_tree": {str(yr): [] for yr in ("disc",) + YEARS[2:]}}
        rngm = np.random.default_rng(SEED)
        for _ in range(NULL_MODEL):
            yp = perm_within_year(d, y, rngm)
            o2 = pipe.run(yp)
            for kind in ("p_log", "p_tree"):
                md = pipe.disc
                nl[kind]["disc"].append(auc(o2[kind][md], yp[md]))
                for yr in YEARS[2:]:
                    m = d.allc & (d.year == yr)
                    nl[kind][str(yr)].append(auc(o2[kind][m], yp[m]))
        null = {k: {yr: {"mean": float(np.nanmean(v)), "p95": float(np.nanpercentile(v, 95)),
                         "p05": float(np.nanpercentile(v, 5))} for yr, v in nl[k].items()} for k in nl}
        insample = {k: auc(out[k][pipe.disc], y[pipe.disc]) for k in ("p_log", "p_tree")}
        t = out["tree"]
        tree_desc = None
        if t["root"] is not None:
            f0, c0 = t["root"]
            tree_desc = {"root": [d.fnames[pipe.el[f0]], c0],
                         "kids": [({"f": d.fnames[pipe.el[k["f"]]], "c": k["c"], "pl": k["pl"], "pr": k["pr"],
                                    "nl": k["nl"], "nr": k["nr"]} if k["f"] is not None else k) for k in t["kids"]]}
        coef = None
        if out["beta"] is not None:
            coef = [{"feature": d.fnames[j], "beta": float(b),
                     "auc_2023": float(out["A_disc"][0, pos]), "auc_2024": float(out["A_disc"][1, pos])}
                    for j, b, pos in zip(out["chosen"], out["beta"][1:], out["chosen_pos"])]
        models[ln] = {"eval": ev, "null": null, "insample_disc": insample, "coef": coef,
                      "intercept": float(out["beta"][0]) if out["beta"] is not None else None,
                      "tree": tree_desc, "_scores": out}
        print(f"model {ln}: log AUC 2025 {ev['p_log']['ALLC']['2025']['auc']:.3f} 2026 {ev['p_log']['ALLC']['2026']['auc']:.3f}"
              f" | null p95 2025 {null['p_log']['2025']['p95']:.3f} | tree 2025 {ev['p_tree']['ALLC']['2025']['auc']:.3f}"
              f" 2026 {ev['p_tree']['ALLC']['2026']['auc']:.3f} ({_time.time() - t_start:.0f}s)")
    count("null_model_runs", NULL_MODEL * 3)

    # ---- 3. money (diagnosis only): skip top-predicted through-risk, thresholds fixed on DISCOVERY of each population
    tk = load_tick(d)
    money = {}
    for mname in ("through", "stop_fast"):
        sc = models[mname]["_scores"]["p_log"]
        money[mname] = {}
        pops_m = ("CORE", "GRADED", "ALLC") if mname == "through" else ("CORE", "ALLC")
        for p in pops_m:
            pm = pops[p]
            disc = pm & np.isin(d.year, DISC)
            money[mname][p] = {"base": pop_stats(d, pm)}
            for skip in (0.2, 0.4):
                thr = float(np.quantile(sc[disc], 1 - skip))
                kept = pm & (sc <= thr)
                skipped = pm & (sc > thr)
                ent = {"thr": thr, "kept": pop_stats(d, kept), "skipped": pop_stats(d, skipped)}
                if tk is not None and p == "CORE":
                    tt = tk["tick"]
                    for nm, mm in (("kept", kept), ("skipped", skipped), ("base", pm)):
                        m26 = mm & (d.year == 2026) & np.isfinite(tt)
                        ent[f"tick_{nm}"] = rstats(tt[m26], d.day[m26])
                        count("money_groups_tick")
                money[mname][p][f"skip{int(skip * 100)}"] = ent
        if tk is not None:
            m26 = d.core & (d.year == 2026) & np.isfinite(tk["tick"])
            money[mname]["CORE"]["tick_base"] = rstats(tk["tick"][m26], d.day[m26])
    # reference only: the post-T 'oracle' (through known), impossible at T
    money["oracle_post_T"] = {"through0": pop_stats(d, d.core & (d.through == 0)),
                              "through1": pop_stats(d, d.core & (d.through == 1))}
    R["tick"] = None if tk is None else {k: v for k, v in tk.items() if k != "tick"}
    # calibration: quintiles of through-model score (cut points from DISCOVERY of the population)
    def quintiles(score, pm):
        q = np.quantile(score[pm & np.isin(d.year, DISC) & np.isfinite(score)], [0.2, 0.4, 0.6, 0.8])
        b = np.searchsorted(q, score, side="right")
        out = {"cuts": q.tolist(), "bins": {}}
        for k in range(5):
            out["bins"][str(k + 1)] = pop_stats(d, pm & (b == k) & np.isfinite(score))
        return out

    cal = {mname: {p: quintiles(models[mname]["_scores"]["p_log"], pops[p]) for p in ("ALLC", "CORE")}
           for mname in ("through", "stop_fast")}
    R["money"] = money
    R["calibration"] = cal
    # mechanism: the three DISCOVERY-chosen STOP_FAST drivers (approach speed, cost, stop size vs recent ATR)
    R["mechanism"] = {f: quintiles(d.feats[f], d.allc) for f in ("c1prev_dist_atr", "spread_prev_R", "atr5_rel")}
    # path x through cross-tab (descriptive)
    xt = {}
    for p in ("ALLC", "CORE"):
        xt[p] = {}
        for y in YEARS + ("all",):
            m = pops[p] & ((d.year == y) if y != "all" else True)
            cell = {}
            for pth in ("WIN", "STOP_FAST", "STOP_REACT", "STOP_SLOW", "TIMEOUT"):
                for th in (0, 1):
                    cell[f"{pth}|{th}"] = int((m & (d.path == pth) & (d.through == th)).sum())
            xt[p][str(y)] = cell
            count("crosstab_cells", 10)
    R["crosstab"] = xt
    print(f"money done ({_time.time() - t_start:.0f}s)")

    # ---- 4. mechanical artifacts
    art = {}
    art["fat"] = {"ALL": pop_stats(d, d.fat)}
    mm5 = d.feats["min_in_m5"]
    art["min_in_m5"] = {}
    for k in range(5):
        m = d.allc & (mm5 == k)
        art["min_in_m5"][str(k)] = {str(y): {"n": int((m & (d.year == y)).sum()),
                                             "through": float(d.through[m & (d.year == y)].mean()),
                                             "fix5": float(d.through_fix5[m & (d.year == y)].mean()),
                                             "stop_fast": float(d.stop_fast[m & (d.year == y)].mean()),
                                             "mean": float(d.R[m & (d.year == y)].mean())} for y in YEARS}
        count("artifact_groups", 4)
    art["open_beyond"] = {p: {"yes": pop_stats(d, pops[p] & (d.post_open_beyond == 1)),
                              "no": pop_stats(d, pops[p] & (d.post_open_beyond == 0))} for p in ("ALLC", "CORE")}
    art["m1T_close_beyond"] = {p: {"yes": pop_stats(d, pops[p] & (d.post_m1T_close_beyond == 1)),
                                   "no": pop_stats(d, pops[p] & (d.post_m1T_close_beyond == 0))} for p in ("ALLC", "CORE")}
    # through_fix5 vs through agreement
    art["fix5_vs_through"] = {str(y): float((d.through_fix5 == d.through)[d.allc & (d.year == y)].mean()) for y in YEARS}
    art["gap_before_T"] = {p: {"yes": pop_stats(d, pops[p] & (d.feats["m1_gap_before_T"] == 1)),
                               "no": pop_stats(d, pops[p] & (d.feats["m1_gap_before_T"] == 0))} for p in ("ALLC", "CORE")}
    spr = d.feats["spread_prev_R"]
    q90 = float(np.quantile(spr[d.allc & np.isin(d.year, DISC)], 0.9))
    art["spread_top10"] = {"thr": q90, **{p: {"yes": pop_stats(d, pops[p] & (spr > q90)),
                                              "no": pop_stats(d, pops[p] & (spr <= q90))} for p in ("ALLC", "CORE")}}
    art["breakA_le1"] = {p: {"yes": pop_stats(d, pops[p] & (d.feats["min_breakA_to_T"] <= 1)),
                             "no": pop_stats(d, pops[p] & (d.feats["min_breakA_to_T"] > 1))} for p in ("ALLC", "CORE")}
    R["artifacts"] = art
    R["tests"] = TESTS
    R["n_tests_total"] = int(sum(TESTS.values()))
    R["runtime_s"] = _time.time() - t_start

    js = {k: v for k, v in R.items()}
    js["models"] = {k: {kk: vv for kk, vv in v.items() if kk != "_scores"} for k, v in models.items()}
    with open(RES_JSON, "w", encoding="utf-8") as f:
        json.dump(js, f, ensure_ascii=False, indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
    write_md(d, R, models)
    print(f"tests: {TESTS} total={R['n_tests_total']}  runtime {R['runtime_s']:.0f}s")
    return 0


# ---------------------------------------------------------------- markdown
FEAT_VN = {
    "c5prev_dist_atr": "khoảng từ giá đóng nến M5 đã đóng cuối tới B (ATR5)",
    "c1prev_dist_atr": "khoảng từ giá đóng phút M1 trước T tới B (ATR5)",
    "m1_prev_range_atr": "biên độ phút M1 trước T (ATR5)",
    "open5_dist_atr": "khoảng từ giá mở nến M5 chứa T tới B (bỏ khi T là phút đầu nến M5)",
    "min_in_m5": "T là phút thứ mấy trong nến M5 (0–4)",
    "rt_through20": "tỷ lệ xuyên B của 20 ứng viên trước đã biết kết quả",
    "rt_through50": "tỷ lệ xuyên B của 50 ứng viên trước đã biết kết quả",
    "rt_stopfast20": "tỷ lệ STOP_FAST của 20 ứng viên trước đã đóng lệnh",
    "m1_gap_before_T": "phút trước T bị thiếu (mở phiên sau khoảng trống)",
    "h_rollover": "giờ 21–23",
    "h_asia_open": "giờ 0–1",
}


def write_md(d, R, models):
    L = []
    w = L.append
    w("# A2 — \"Xuyên B\" có đoán trước được tại T không?")
    w("")
    w("Doc 38, phần A2. Chỉ chẩn đoán. Không đổi luật vào lệnh. Không chọn ngưỡng để làm số dương.")
    w(f"Script: `scripts/research-r411-causal-v2-r38-a2-through.py` (chạy {R['runtime_s']:.0f} giây). "
      "Số máy: `A2_results.json`. AUC từng đặc trưng: `A2_univariate_auc.csv`.")
    w("")
    w("{{SUMMARY}}")
    w("")
    w("## 1. Dữ liệu, nhãn và luật thời gian")
    w("")
    w("- Đầu vào: `joined.csv` (4.897 ứng viên M15, đã kiểm nhân quả). Thêm vài đặc trưng tự dựng, đều chỉ dùng dữ liệu biết tại T.")
    w("- Tập chính để đo AUC: **ALLC** = mọi ứng viên M15 bỏ 268 dòng `fresh_after_T` = 1 (phá A và chạm B cùng phút, bot thật chưa thấy setup) → 4.629 dòng.")
    w("- Báo thêm: **CORE** (lõi 1.067 lệnh) và **GRADED** (2.063 ứng viên có grade).")
    w("- Nhãn (chỉ dùng làm kết quả, không bao giờ làm đầu vào):")
    w("  - `through` = nến M5 chứa T đóng xuyên B (`post_through`).")
    w("  - `STOP_FAST` = dính dừng lỗ trong < 5 phút, chưa từng lời 0,5R (`post_path`).")
    w("  - `through_fix5` = giá đóng 5 phút sau T (phút T+4) nằm bên kia B. Nhãn kiểm chứng: không phụ thuộc T rơi vào phút nào của nến M5.")
    w("- Đặc trưng tự dựng (biết tại T):")
    for k, v in FEAT_VN.items():
        w(f"  - `{k}`: {v}.")
    w("  - Mã hóa 0/1 cho `side`, `session`, `entry_how`, trạng thái setup H1/H4, khung cản gần nhất, khung roadblock.")
    w("- Cờ loại khỏi mô hình (vẫn báo AUC riêng): `min_in_m5` (giả tạo do định nghĩa nhãn), `approach` (dùng tick đầu của phút T ở 1.160 dòng), "
      "cột đơn vị giá (`atr_prev`, `sp_prev`, `atr_h1`, `r6`, `r24`, `road_dist`), `hour`/`dow` (không đơn điệu).")
    w(f"- Tổng số đặc trưng xét: {R['n_features']}. Đủ điều kiện vào mô hình: {len(R['model_eligible'])}.")
    w("- Khoảng tin cậy (KTC) 95%: bootstrap theo ngày, seed 38, 2.000 lần. Sụt vốn: R cộng dồn theo thứ tự thời gian.")
    w("")
    w("### Mốc so sánh")
    w("")
    w("| Nhóm | Năm | n | Tỷ lệ xuyên B | STOP_FAST | R TB | Thắng | Sụt vốn (R) | KTC 95% |")
    w("|---|---|---|---|---|---|---|---|---|")
    for p in ("ALL", "ALLC", "GRADED", "CORE"):
        for y in YEARS:
            s = R["baseline"][p][str(y)]
            w(f"| {p} | {y} | {s['n']} | {pct(s['through'])} | {pct(s['stop_fast'])} | {vn(s['mean'])} | {pct(s['win'])} | "
              f"{vn(s['dd'], 1, False)} | [{vn(s['lo'])}; {vn(s['hi'])}] |")
    w("")
    w("{{BASELINE_NOTE}}")
    w("")

    # ---- section 2 univariate
    w("## 2. AUC từng đặc trưng (một biến)")
    w("")
    w("- AUC > 0,5: giá trị đặc trưng lớn hơn → dễ xuyên B (hoặc STOP_FAST) hơn. AUC < 0,5: ngược lại. 0,5 = tung đồng xu.")
    w("- Điểm ổn định = khoảng cách nhỏ nhất tới 0,5 qua 4 năm, chỉ tính khi cả 4 năm cùng phía; khác phía = 0.")
    w("- Ngưỡng nhiễu: xáo nhãn trong từng năm 1.000 lần, mỗi lần tính lại mọi đặc trưng và giữ điểm cao nhất. Ghi phân vị 95% của điểm cao nhất đó.")
    w("- Bảng: AUC theo năm trên ALLC, trong ngoặc là KTC 95% theo ngày; dòng CORE là AUC trên lõi (mẫu nhỏ, không có KTC).")
    w("")
    for ln, title in (("through", "Nhãn `through` (nến M5 chạm đóng xuyên B)"),
                      ("stop_fast", "Nhãn `STOP_FAST`"), ("through_fix5", "Nhãn kiểm chứng `through_fix5`")):
        u = R["univariate"][ln]
        w(f"### {title}")
        w("")
        w(f"- Đặc trưng cùng phía cả 4 năm: {u['n_consist']}/{u['n_valid']}. Nếu chỉ là nhiễu thì trung bình {vn(u['null_consist_mean'], 1, False)} "
          f"(khoảng 90% của nhiễu: {vn(u['null_consist_p05'], 0, False)}–{vn(u['null_consist_p95'], 0, False)}).")
        w(f"- Ngưỡng nhiễu của điểm ổn định (đặc trưng tốt nhất khi nhãn bị xáo): trung vị {a3(u['null_max_med'])}, phân vị 95% {a3(u['null_max_p95'])}. "
          f"Số đặc trưng vượt ngưỡng: **{u['n_above_null']}**.")
        w("")
        w("| # | Đặc trưng | Cờ | Điểm | 2023 | 2024 | 2025 | 2026 | CORE 23/24/25/26 |")
        w("|---|---|---|---|---|---|---|---|---|")
        for i, fn in enumerate(u["top_all"], 1):
            r = u["rows"][fn]
            cells = [f"{a3(r['per'][str(y)]['auc'])} [{a3(r['per'][str(y)]['lo'])}; {a3(r['per'][str(y)]['hi'])}]" for y in YEARS]
            core = "/".join(a3(r["per"][str(y)]["core"]) for y in YEARS)
            w(f"| {i} | `{fn}` | {r['flag']} | {a3(r['s_all'])} | " + " | ".join(cells) + f" | {core} |")
        w("")
        w(f"**Chọn trên KHÁM PHÁ (2023–24), xem lại ở KIỂM CHỨNG 2025 và GIỮ LẠI 2026** — 10 đặc trưng có điểm 2023–24 cao nhất:")
        w("")
        w("| # | Đặc trưng | Cờ | 2023 | 2024 | 2025 | 2026 | Giữ hướng 2025? | Giữ hướng 2026? |")
        w("|---|---|---|---|---|---|---|---|---|")
        for i, fn in enumerate(u["top_disc"], 1):
            r = u["rows"][fn]
            a = [r["per"][str(y)]["auc"] for y in YEARS]
            sg = np.sign(a[0] - 0.5)
            k25 = "có" if np.sign(a[2] - 0.5) == sg else "**không**"
            k26 = "có" if np.sign(a[3] - 0.5) == sg else "**không**"
            w(f"| {i} | `{fn}` | {r['flag']} | {a3(a[0])} | {a3(a[1])} | {a3(a[2])} | {a3(a[3])} | {k25} | {k26} |")
        w("")
        if "top10_agree_2025" in u:
            w(f"- 10 đặc trưng này: giữ hướng {u['top10_agree_2025']}/10 ở 2025, {u['top10_agree_2026']}/10 ở 2026. "
              f"Khoảng cách TB tới 0,5 ở 2023–24: {a3(u['top10_mean_dist_disc'])}; theo hướng đã chọn ở 2025: {vn(u['top10_mean_signed_2025'])}, 2026: {vn(u['top10_mean_signed_2026'])}.")
        w(f"- Mọi đặc trưng cùng phía 2023 và 2024 ({u['disc_consistent_n']} cái): giữ hướng {pct(u['disc_sign_agree_2025'], 0)} ở 2025, "
          f"{pct(u['disc_sign_agree_2026'], 0)} ở 2026 (nhiễu thuần ≈ 50%).")
        w("")
    w("{{UNI_NOTE}}")
    w("")

    # ---- section 3 models
    w("## 3. Mô hình nhỏ: hồi quy logistic và cây độ sâu 2")
    w("")
    w(f"- Huấn luyện trên ALLC 2023–24. Chọn tối đa {K_FEAT} đặc trưng theo điểm ổn định của **riêng 2023–24**, bỏ đặc trưng tương quan hạng > {vn(CORR_MAX, 2, False)} với cái đã chọn.")
    w("- Logistic: IRLS bằng numpy, chuẩn hóa theo 2023–24 (cắt phân vị 1–99), ô trống = trung bình. Cây: chia theo Gini, ngưỡng là các thập phân vị 2023–24, lá ≥ 10% (tầng 1) / 5% (tầng 2).")
    w(f"- Ngưỡng nhiễu: xáo nhãn trong từng năm {NULL_MODEL} lần, chạy lại cả quy trình (chọn đặc trưng + huấn luyện), đo AUC. Ghi trung bình và phân vị 95%.")
    w("")
    for ln, title in (("through", "`through`"), ("stop_fast", "`STOP_FAST`"), ("through_fix5", "`through_fix5`")):
        m = models[ln]
        w(f"### Mô hình cho {title}")
        w("")
        if m["coef"]:
            w("| Đặc trưng chọn (theo thứ tự) | Hệ số (chuẩn hóa) | AUC 2023 | AUC 2024 |")
            w("|---|---|---|---|")
            for c in m["coef"]:
                w(f"| `{c['feature']}` | {vn(c['beta'])} | {a3(c['auc_2023'])} | {a3(c['auc_2024'])} |")
            w("")
        if m["tree"]:
            t = m["tree"]
            w(f"- Cây: gốc `{t['root'][0]}` ≤ {vn(t['root'][1], 3, False)}.")
            for side_name, k in zip(("trái (≤)", "phải (>)"), t["kids"]):
                if k.get("f"):
                    w(f"  - Nhánh {side_name}: `{k['f']}` ≤ {vn(k['c'], 3, False)} → tỷ lệ {pct(k['pl'])} (n={k['nl']}); > → {pct(k['pr'])} (n={k['nr']}).")
                else:
                    w(f"  - Nhánh {side_name}: lá, tỷ lệ {pct(k['p'])}.")
        w("")
        w("| Mô hình | Tập | 2023 | 2024 | 2025 | 2026 |")
        w("|---|---|---|---|---|---|")
        for kind, kn in (("p_log", "Logistic"), ("p_tree", "Cây")):
            for p in ("ALLC", "CORE", "GRADED"):
                e = m["eval"][kind][p]
                cells = [f"{a3(e[str(y)]['auc'])} [{a3(e[str(y)]['lo'])}; {a3(e[str(y)]['hi'])}]" for y in YEARS]
                w(f"| {kn} | {p} | " + " | ".join(cells) + " |")
            nl = m["null"][kind]
            w(f"| {kn} — nhiễu (xáo nhãn) | ALLC | trong mẫu 2023–24: TB {a3(nl['disc']['mean'])}, p95 {a3(nl['disc']['p95'])} | | "
              f"TB {a3(nl['2025']['mean'])}, p95 {a3(nl['2025']['p95'])} | TB {a3(nl['2026']['mean'])}, p95 {a3(nl['2026']['p95'])} |")
        w("")
        w(f"- AUC trong mẫu 2023–24 (gộp): logistic {a3(m['insample_disc']['p_log'])}, cây {a3(m['insample_disc']['p_tree'])}.")
        w("")
    w("{{MODEL_NOTE}}")
    w("")

    # ---- section 4 money
    w("## 4. Đổi ra tiền (chỉ để chẩn đoán, không phải luật)")
    w("")
    w("- Bỏ 20% / 40% ứng viên có điểm rủi ro xuyên B cao nhất. Ngưỡng cố định từ phân vị của **chính nhóm đó năm 2023–24**, rồi áp nguyên cho mọi năm.")
    w("- Không chạy lại lọc trùng và phanh rủi ro sau khi bỏ lệnh. Đây chỉ là phép đo xem điểm rủi ro có đổi được ra R hay không.")
    w("- Kết quả benchmark: khớp B, dừng lỗ 1 ATR5, chốt lời 2R, 240 phút. Tick 2026 = `causal_v2_tick_v2_d0_s0.csv` (lõi).")
    w("")
    mo = R["money"]
    for mname, mt in (("through", "điểm từ mô hình `through`"), ("stop_fast", "điểm từ mô hình `STOP_FAST`")):
        for p, ent in mo[mname].items():
            w(f"### {p}, {mt}")
            w("")
            rows = []
            for y in YEARS + ("all",):
                rows.append((f"Gốc {yl(y)}", ent["base"][str(y)]))
            for sk in ("skip20", "skip40"):
                e = ent[sk]
                for y in YEARS + ("all",):
                    rows.append((f"Bỏ {sk[4:]}% — giữ lại {yl(y)}", e["kept"][str(y)]))
                for y in YEARS + ("all",):
                    rows.append((f"Bỏ {sk[4:]}% — phần bị bỏ {yl(y)}", e["skipped"][str(y)]))
            w("| Nhóm / năm | n | Tỷ lệ xuyên B | R TB | Thắng | Sụt vốn (R) | KTC 95% |")
            w("|---|---|---|---|---|---|---|")
            for label, s in rows:
                if s.get("n", 0) == 0:
                    w(f"| {label} | 0 | – | – | – | – | – |")
                    continue
                w(f"| {label} | {s['n']} | {pct(s['through'])} | {vn(s['mean'])} | {pct(s['win'])} | {vn(s['dd'], 1, False)} | "
                  f"[{vn(s['lo'])}; {vn(s['hi'])}] |")
            if p == "CORE" and "tick_kept" in ent.get("skip20", {}):
                w("")
                w("Tick thật 2026 (lõi):")
                w("")
                w("| Nhóm | n | R TB | Thắng | Sụt vốn (R) | KTC 95% |")
                w("|---|---|---|---|---|---|")
                w(stat_row("Gốc tick 2026", ent["skip20"]["tick_base"]))
                for sk in ("skip20", "skip40"):
                    w(stat_row(f"Bỏ {sk[4:]}% — giữ lại", ent[sk]["tick_kept"]))
                    w(stat_row(f"Bỏ {sk[4:]}% — phần bị bỏ", ent[sk]["tick_skipped"]))
            w("")
    o = mo["oracle_post_T"]
    w("### Mốc không làm được tại T (biết `through` sau khi nến M5 đóng), lõi")
    w("")
    w("| Nhóm / năm | n | Tỷ lệ xuyên B | R TB | Thắng | Sụt vốn (R) | KTC 95% |")
    w("|---|---|---|---|---|---|---|")
    for nm, lab in (("through0", "Giữ B (through=0)"), ("through1", "Xuyên B (through=1)")):
        for y in YEARS:
            s = o[nm][str(y)]
            w(f"| {lab} {y} | {s['n']} | {pct(s['through'])} | {vn(s['mean'])} | {pct(s['win'])} | {vn(s['dd'], 1, False)} | [{vn(s['lo'])}; {vn(s['hi'])}] |")
    w("")
    def quint_table(c, first_label):
        w("| Nhóm | 2023 | 2024 | 2025 | 2026 |")
        w("|---|---|---|---|---|")
        for k in range(1, 6):
            b = c["bins"][str(k)]
            cells = []
            for y in YEARS:
                s = b[str(y)]
                cells.append("–" if s.get("n", 0) == 0 else
                             f"{pct(s['through'], 0)} / {pct(s['stop_fast'], 0)} / {vn(s['mean'], 2)} [{vn(s['lo'], 2)}; {vn(s['hi'], 2)}] ({s['n']})")
            w(f"| {k}{first_label if k == 1 else ''} | " + " | ".join(cells) + " |")
        w("")

    for mname, title in (("through", "`through`"), ("stop_fast", "`STOP_FAST`")):
        w(f"### Hiệu chỉnh: 5 nhóm điểm của mô hình {title} (cắt theo phân vị 2023–24)")
        w("")
        w("Ô: tỷ lệ xuyên B / tỷ lệ STOP_FAST / R TB [KTC 95%] (n). Nhóm 1 = điểm thấp nhất.")
        w("")
        for p in ("ALLC", "CORE"):
            w(f"**{p}**")
            w("")
            quint_table(R["calibration"][mname][p], "")
    w("{{MONEY_NOTE}}")
    w("")

    # ---- section 4b mechanism
    w("## 4b. Cơ chế: cái gì đoán được STOP_FAST mà không đoán được xuyên B")
    w("")
    w("Ba đặc trưng được mô hình STOP_FAST chọn trên 2023–24. Chia 5 nhóm theo phân vị 2023–24 của ALLC. "
      "Ô: tỷ lệ xuyên B / tỷ lệ STOP_FAST / R TB [KTC 95%] (n).")
    w("")
    for f, title in (("c1prev_dist_atr", "`c1prev_dist_atr` — giá cách B bao xa ở phút trước (lớn = lao tới B rất nhanh)"),
                     ("spread_prev_R", "`spread_prev_R` — spread phút trước so với dừng lỗ"),
                     ("atr5_rel", "`atr5_rel` — ATR5 hiện tại so với trung vị 5 ngày (nhỏ = dừng lỗ hẹp so với thường ngày)")):
        c = R["mechanism"][f]
        w(f"### {title}")
        w("")
        w("Ngưỡng nhóm: " + "; ".join(vn(x, 3, False) for x in c["cuts"]) + ".")
        w("")
        quint_table(c, "")
    w("### Đường đi của lệnh theo `through` (đếm lệnh)")
    w("")
    w("| Tập | Năm | WIN giữ B | WIN xuyên B | STOP_FAST giữ B | STOP_FAST xuyên B | STOP_REACT giữ B | STOP_REACT xuyên B | STOP_SLOW giữ B | STOP_SLOW xuyên B |")
    w("|---|---|---|---|---|---|---|---|---|---|")
    for p in ("ALLC", "CORE"):
        for y in YEARS + ("all",):
            c = R["crosstab"][p][str(y)]
            cells = [str(c[f"{pth}|{th}"]) for pth in ("WIN", "STOP_FAST", "STOP_REACT", "STOP_SLOW") for th in (0, 1)]
            w(f"| {p} | {yl(y)} | " + " | ".join(cells) + " |")
    w("")
    w("{{MECH_NOTE}}")
    w("")

    # ---- section 5 artifacts
    w("## 5. Kiểm tra giả tạo cơ học")
    w("")
    a = R["artifacts"]
    w("### 5.1 T rơi vào phút thứ mấy của nến M5 (`min_in_m5`, ALLC)")
    w("")
    w("Nhãn `through` dùng giá đóng của nến M5 chứa T. Nếu T là phút cuối nến M5 thì chỉ còn 1 phút để giá quay lại. Ô: tỷ lệ through / through_fix5 / STOP_FAST (n).")
    w("")
    w("| Phút | 2023 | 2024 | 2025 | 2026 |")
    w("|---|---|---|---|---|")
    for k in range(5):
        cells = []
        for y in YEARS:
            s = a["min_in_m5"][str(k)][str(y)]
            cells.append(f"{pct(s['through'], 0)} / {pct(s['fix5'], 0)} / {pct(s['stop_fast'], 0)} ({s['n']})")
        w(f"| {k} | " + " | ".join(cells) + " |")
    w("")
    w(f"- `through_fix5` trùng `through` ở: " + ", ".join(f"{y}: {pct(a['fix5_vs_through'][str(y)], 0)}" for y in YEARS) + ".")
    w("")
    for key, title, note in (
            ("open_beyond", "5.2 Phút T mở cửa đã ở bên kia B (nhãn sau T)", "Khớp tại B là giả định có lợi khi giá mở phút đã vượt B."),
            ("m1T_close_beyond", "5.3 Chính phút T đóng bên kia B (nhãn sau T)", "Cho thấy phần lớn \"xuyên B\" đã rõ ngay trong phút vào lệnh."),
            ("gap_before_T", "5.4 Phút trước T bị thiếu (mở phiên sau khoảng trống, biết tại T)", ""),
            ("spread_top10", "5.5 Spread phút trước T thuộc 10% cao nhất của 2023–24 (biết tại T)", ""),
            ("breakA_le1", "5.6 Phá A chỉ ≤ 1 phút trước T (biết tại T)", "Gần với ca phá A và chạm B cùng phút.")):
        w(f"### {title}")
        w("")
        if note:
            w(note)
            w("")
        w("| Tập | Có? | Năm | n | Tỷ lệ xuyên B | STOP_FAST | R TB | Thắng | Sụt vốn (R) | KTC 95% |")
        w("|---|---|---|---|---|---|---|---|---|---|")
        for p in ("ALLC", "CORE"):
            for yn in ("yes", "no"):
                for y in YEARS:
                    s = a[key][p][yn][str(y)]
                    if s.get("n", 0) == 0:
                        w(f"| {p} | {'có' if yn == 'yes' else 'không'} | {y} | 0 | – | – | – | – | – | – |")
                        continue
                    w(f"| {p} | {'có' if yn == 'yes' else 'không'} | {y} | {s['n']} | {pct(s['through'])} | {pct(s['stop_fast'])} | "
                      f"{vn(s['mean'])} | {pct(s['win'])} | {vn(s['dd'], 1, False)} | [{vn(s['lo'])}; {vn(s['hi'])}] |")
        w("")
    w("### 5.7 268 dòng phá A và chạm B cùng phút (`fresh_after_T` = 1, đã bỏ khỏi ALLC)")
    w("")
    w("| Năm | n | Tỷ lệ xuyên B | STOP_FAST | R TB | Thắng | Sụt vốn (R) | KTC 95% |")
    w("|---|---|---|---|---|---|---|---|")
    for y in YEARS:
        s = a["fat"]["ALL"][str(y)]
        w(f"| {y} | {s['n']} | {pct(s['through'])} | {pct(s['stop_fast'])} | {vn(s['mean'])} | {pct(s['win'])} | {vn(s['dd'], 1, False)} | [{vn(s['lo'])}; {vn(s['hi'])}] |")
    w("")
    w("{{ARTIFACT_NOTE}}")
    w("")
    w("## 6. Kết luận")
    w("")
    w("{{CONCLUSION}}")
    w("")
    w("## 7. Số phép thử đã xem")
    w("")
    tt = R["tests"]
    w(f"- AUC một biến trên ALLC (đặc trưng × nhãn × năm): {tt.get('univariate_auc', 0)}. Trên CORE: {tt.get('univariate_auc_core', 0)}.")
    w(f"- Mô hình thật đã huấn luyện: {tt.get('models_fitted', 0)} (3 nhãn × logistic + cây). AUC mô hình theo năm/tập: {tt.get('model_auc', 0)}.")
    w(f"- Lần chạy nhiễu (xáo nhãn) của cả quy trình mô hình: {tt.get('null_model_runs', 0)}; xáo nhãn một biến: {NULL_PERM} × 3 nhãn.")
    w(f"- Nhóm có kết quả tiền (năm × nhóm, gồm mốc, bỏ 20/40%, hiệu chỉnh, cơ chế, giả tạo): {tt.get('money_groups', 0)}; nhóm tick 2026: {tt.get('money_groups_tick', 0)}; "
      f"ô giả tạo `min_in_m5`: {tt.get('artifact_groups', 0)}; ô bảng chéo đường đi × through: {tt.get('crosstab_cells', 0)}.")
    w(f"- Tổng (không tính lần chạy nhiễu): {R['n_tests_total'] - tt.get('null_model_runs', 0)}.")
    w("- Không chọn ngưỡng nào để làm số đẹp. Ngưỡng 20%/40% do yêu cầu đề bài, cố định từ 2023–24.")
    w("")
    text = "\n".join(L) + "\n"
    notes = NOTES_FILE.read_text(encoding="utf-8") if NOTES_FILE.exists() else ""
    blocks = {}
    cur = None
    for line in notes.splitlines():
        if line.startswith("@@"):
            cur = line[2:].strip()
            blocks[cur] = []
        elif cur:
            blocks[cur].append(line)
    for key in ("SUMMARY", "BASELINE_NOTE", "UNI_NOTE", "MODEL_NOTE", "MONEY_NOTE", "MECH_NOTE", "ARTIFACT_NOTE", "CONCLUSION"):
        text = text.replace("{{" + key + "}}", "\n".join(blocks.get(key, ["(chưa viết)"])).strip())
    MD.write_text(text, encoding="utf-8")


NOTES_FILE = OUT / "A2_notes.txt"     # narrative written after reading the numbers (kept separate from code)

if __name__ == "__main__":
    sys.exit(main())
